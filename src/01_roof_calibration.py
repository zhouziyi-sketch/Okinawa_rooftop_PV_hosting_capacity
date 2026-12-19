import math
from collections import Counter
import numpy as np
import pandas as pd
import shapely
from lxml import etree as ET
from pyproj import Transformer
from shapely.geometry import Polygon
import config as cfg
G="{http://www.opengis.net/gml}"
B="{http://www.opengis.net/citygml/building/2.0}"
XY=Transformer.from_crs(6697,6683,always_xy=True)
LL=Transformer.from_crs(6683,4326,always_xy=True)
FORMS=list("FSGHCU")
SLOPE_COLS=["slope_0_5_share","slope_5_10_share","slope_10_20_share","slope_20_35_share","slope_35_60_share"]
SECTOR_COLS=["sector_axis_forward_share","sector_axis_right_share","sector_axis_reverse_share","sector_axis_left_share"]
FACETS=["facet_area3d_m2","facet_horizontal_m2","facet_slope_deg","facet_downhill_deg"]
EPS=1e-6


def read_ring(boundary):
    pos=boundary.find(".//"+G+"posList")
    if pos is not None:
        if pos.get("srsDimension","3")!="3":
            raise ValueError("Expected 3D CityGML ring")
        a=np.fromstring(pos.text,sep=" ").reshape(-1,3)
    else:
        a=np.array([list(map(float,p.text.split())) for p in boundary.iter(G+"pos")])
    if len(a)<4 or not np.array_equal(a[0],a[-1]) or not np.isfinite(a).all():
        raise ValueError("Open or malformed CityGML ring")
    return a[:-1]

def project(a):
    x,y=XY.transform(a[:,1],a[:,0],errcheck=True)
    return np.column_stack((x,y,a[:,2]))

def polygonal(g):
    if g.geom_type in ("Polygon","MultiPolygon"): return g
    if g.geom_type=="GeometryCollection":
        return shapely.union_all([polygonal(x) for x in g.geoms])
    return Polygon()

def footprint(b,stats):
    node=b.find(B+"lod0FootPrint")
    tag="lod0FootPrint"
    if node is None:
        node=b.find(B+"lod0RoofEdge");tag="lod0RoofEdge"
    if node is None: raise ValueError("Building has no LOD0 footprint or roof edge")
    polys=[]
    for p in node.iter(G+"Polygon"):
        exterior=project(read_ring(p.find(G+"exterior")))[:,:2]
        holes=[project(read_ring(h))[:,:2] for h in p.iterfind(G+"interior")]
        stats["footprint_holes"]+=len(holes)
        geom=Polygon(exterior,holes)
        if not geom.is_valid:
            stats["repaired_footprint_polygons"]+=1
            geom=polygonal(shapely.make_valid(geom))
        polys.append(geom)
    if not polys: raise ValueError("LOD0 without polygon")
    geom=polys[0] if len(polys)==1 else shapely.union_all(polys)
    if not math.isfinite(geom.area) or geom.area<=0: raise ValueError("Invalid LOD0 area")
    return geom,tag

def axis_bearing(g):
    pts=np.array(g.minimum_rotated_rectangle.exterior.coords)
    edges=np.diff(pts,axis=0)
    lengths=np.linalg.norm(edges,axis=1)
    bearings=np.degrees(np.arctan2(edges[:,0],edges[:,1]))%180
    # Opposite edges are equivalent; choose the lower azimuth for a numerically square footprint.
    return float(bearings[np.isclose(lengths,lengths.max(),rtol=1e-12,atol=1e-10)].min())

def triangulate(rings):
    # For a general planar face (including vertical faces), drop the axis with largest normal component.
    outer=rings[0]-rings[0][0]
    normal=np.cross(outer,np.roll(outer,-1,axis=0)).sum(axis=0)
    dims=np.delete(np.arange(3),np.argmax(np.abs(normal)))
    xy=[r[:,dims] for r in rings]
    flat=Polygon(xy[0],xy[1:])
    if not flat.is_valid or flat.area<=0: raise ValueError("Invalid non-triangular roof face")
    vertices={tuple(pt):v for ring,original in zip(xy,rings) for pt,v in zip(ring,original)}
    tris=shapely.constrained_delaunay_triangles(flat)
    if not math.isclose(sum(p.area for p in tris.geoms),flat.area,rel_tol=1e-8,abs_tol=1e-8):
        raise ValueError("Triangulation changed roof-face area")
    return [np.array([vertices[tuple(c)] for c in tr.exterior.coords[:-1]]) for tr in tris.geoms]

def roof_triangles(surfaces,stats):
    simple=[];other=[]
    for surf in surfaces:
        for p in surf.iter(G+"Polygon"):
            raw=read_ring(p.find(G+"exterior")); holes=list(p.iterfind(G+"interior"))
            stats["source_roof_polygons"]+=1
            if len(raw)==3 and not holes:
                simple.append(raw)
            else:
                stats["source_nontriangles"]+=1
                other.extend(triangulate([project(raw),*[project(read_ring(h)) for h in holes]]))
    parts=[]
    if simple: parts.append(project(np.array(simple).reshape(-1,3)).reshape(-1,3,3))
    if other: parts.append(np.array(other))
    return np.concatenate(parts) if parts else np.empty((0,3,3))

def classify(flat,sectors,threshold):
    if not math.isfinite(flat): return "U"
    if flat>=threshold: return "F"
    if flat>.4: return "C"
    if max(sectors)>=.8: return "S"
    for i in (0,1):
        a,b=sectors[i],sectors[i+2]
        if a+b>=.85 and min(a,b)>=.15: return "G"
    return "H" if min(sectors)>=.08 else "C"

def shares_for_threshold(slope,hproj,aspect,axis,flat_limit):
    total=hproj.sum()
    if total==0: return np.nan,np.full(4,np.nan)
    flat=slope<flat_limit
    f=hproj[flat].sum()/total
    if not (~flat).any(): return f,np.full(4,np.nan)
    idx=np.floor(((aspect[~flat]-axis+45)%360)/90).astype(int)%4
    sums=np.bincount(idx,weights=hproj[~flat],minlength=4)
    return f,sums/sums.sum()

def metrics(tri,g,gid):
    cross=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    area=np.linalg.norm(cross,axis=1)*.5
    keep=area>=EPS; area=area[keep];cross=cross[keep]
    cross[cross[:,2]<0]*=-1
    horiz=cross[:,2]*.5
    lateral=np.hypot(cross[:,0],cross[:,1])
    slope=np.degrees(np.arctan2(lateral,cross[:,2]))
    aspect=np.degrees(np.arctan2(cross[:,0],cross[:,1]))%360
    aspect[lateral==0]=np.nan
    steps=slope>=60; roof=~steps
    a3=area[roof].sum(); ah=horiz[roof].sum(); axis=axis_bearing(g)
    slope_shares=np.histogram(slope[roof],bins=[0,5,10,20,35,60],weights=horiz[roof])[0]/ah if ah>0 else [np.nan]*5
    scenario_forms={}
    for angle in (5,10,15):
        f,sec=shares_for_threshold(slope[roof],horiz[roof],aspect[roof],axis,angle)
        for t in (.5,.6,.7): scenario_forms[angle,t]=classify(f,sec,t)
        if angle==10: mainflat,mainsec=f,sec
    return dict(gml_id=gid,triangle_count_input=len(tri),triangle_count_small_dropped=int((~keep).sum()),
                triangle_count_retained=len(area),roof_triangle_count=int(roof.sum()),step_triangle_count=int(steps.sum()),
                roof_area3d_m2=a3,roof_horizontal_m2=ah,step_area3d_m2=area[steps].sum(),step_horizontal_m2=horiz[steps].sum(),
                step_area3d_share=area[steps].sum()/area.sum() if area.sum() else np.nan,
                step_horizontal_share=horiz[steps].sum()/horiz.sum() if horiz.sum() else np.nan,
                **dict(zip(SLOPE_COLS,slope_shares)),flat_horizontal_share=mainflat,axis_deg=axis,
                **dict(zip(SECTOR_COLS,mainsec)),roof_form=scenario_forms[10,.6],area3d_to_footprint=a3/g.area,
                horizontal_to_footprint=ah/g.area,**dict(zip(FACETS,[area,horiz,slope,aspect]))),scenario_forms

def naha(folder):
    stats=Counter()
    values=[]
    for path in sorted(folder.glob('*.gml')):
        for _,b in ET.iterparse(str(path),events=('end',),tag=B+'Building',no_network=True,load_dtd=False):
            surfaces=list(b.iter(B+'RoofSurface'))
            if surfaces:
                g,_=footprint(b,stats)
                met,_=metrics(roof_triangles(surfaces,stats),g,None)
                values.append((g.area,met['roof_form']))
            b.clear()
            while b.getprevious() is not None:del b.getparent()[0]
    t=pd.DataFrame(values,columns=['area','form'])
    t=t.loc[t.form.ne('U')].copy()
    t['form']=t.form.replace('S','G')
    t['lower_m2']=pd.cut(t.area,[0,30,100,500,2000,np.inf],labels=[0,30,100,500,2000],right=False)
    w=t.groupby(['lower_m2','form'],observed=False).area.sum().unstack(fill_value=0)[list('FGHC')]
    s=w.div(w.sum(axis=1),axis=0).round(6)
    s.columns=['flat','gable','hip','complex']
    s['naha_count']=t.groupby('lower_m2',observed=False).size()
    return s.reset_index()

def tokyo(path):
    t=pd.read_parquet(path,columns=['area_bin','footprint_m2','capacity_source','A_eligible','eligible_share_flat_lt3'])
    t=t[(t.capacity_source=='measured') & (t.A_eligible>0)].copy()
    t['lower_m2']=t.area_bin.map({'<30':0,'30-100':30,'100-500':100,'500-2000':500,'2000-5000':2000,'>5000':2000})
    def ratio(q):
        g=q.groupby('lower_m2',observed=True)
        return g.A_eligible.sum()/g.footprint_m2.sum()
    return pd.DataFrame(dict(available_flat=ratio(t[t.eligible_share_flat_lt3>=.6]),available_pitched=ratio(t[t.eligible_share_flat_lt3<=.2]))).reset_index()
