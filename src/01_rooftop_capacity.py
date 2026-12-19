"""Reconstruct aggregates from a locally licensed edition. Private columns stay in memory."""
import gc, io, hashlib
import numpy as np
import pandas as pd
import pyogrio, shapely
from PIL import Image
from pyproj import Transformer
from geometries import by_priority, near_duplicates
from datum import ParameterGrid,three_param
from solar import spacing
from tables_io import read
from generation import yields
import config as cfg

class Memory:
    def __truediv__(self, key):
        return io.BytesIO()

def stock(sheets,parameters):
    grid=ParameterGrid(parameters)
    pieces=[]
    for path in sorted(sheets):
        tile=path.parent.name
        frame=pyogrio.read_dataframe(path,encoding="cp932",where="LAYERCD IN (82,83)",
            columns=['TPOLYCD','ATTRCD','JCODE','LAYERCD','Shape_Area','ATYPE'])
        epsg=frame.crs.to_epsg()
        if epsg not in (30175,30176,30177):raise ValueError('Check the Tokyo datum map zone')
        raw=frame.geometry.to_numpy()
        xy=shapely.get_coordinates(raw)
        lon,lat=Transformer.from_crs(epsg,4301,always_xy=True).transform(*xy.T,errcheck=True)
        old=shapely.set_coordinates(raw.copy(),three_param(lon,lat))
        wkb=shapely.to_wkb(old)
        lon2,lat2,dist=grid.convert(lon,lat)
        corr=np.column_stack(Transformer.from_crs(6668,6683,always_xy=True).transform(lon2,lat2,errcheck=True))
        fixed=shapely.set_coordinates(raw.copy(),corr)
        center=shapely.get_coordinates(shapely.centroid(fixed))
        east,north=Transformer.from_crs(6683,6668,always_xy=True).transform(*center.T)
        pieces.append(pd.DataFrame(dict(source_tile=tile,building_id=tile+':'+frame.TPOLYCD+':'+frame.ATTRCD,
                         jcode=frame.JCODE,code=frame.ATYPE,footprint_m2=frame.Shape_Area,
                         geom_hash=[hashlib.sha256(v).digest() for v in wkb],wkb=wkb,
                         corrected=fixed,new_longitude=east,new_latitude=north)))
    df=pd.concat(pieces,ignore_index=True)
    del pieces
    assert df.building_id.is_unique
    rank=by_priority(df[['building_id','jcode','source_tile','geom_hash']])
    representatives=rank.drop_duplicates('geom_hash').set_index('geom_hash').building_id
    df['a_id']=df.geom_hash.map(representatives)
    near_duplicates(df,Memory(),[])
    counts=[len(df),len(representatives),int(df.keep.sum())]
    b=df[df.keep.eq(1)].drop(columns=['geom_hash','wkb','a_id','kept_building_id','dup_group_id','dedup_stage','dup_group_size','keep']).copy()
    del df,rank,representatives
    gc.collect()
    return b,counts

def aggregate_licensed(sheets,parameters,excluded,raster,folder,private_maps=False):
    folder.mkdir(exist_ok=True,parents=True)
    b,counts=stock(sheets,parameters)
    print('Original, distinct and retained counts:',counts,flush=True)
    drops=pd.read_csv(excluded,usecols=['building_id'],dtype='string').building_id
    assert drops.is_unique and drops.isin(b.building_id).all()
    b=b[~b.building_id.isin(drops)].reset_index(drop=True)
    missing=b.jcode.eq(0)
    assigned=np.searchsorted([126,127.6],b.loc[missing,'new_longitude'],side='right')
    b.loc[missing,'jcode']=np.asarray([47381,47353,47311])[assigned]
    b['grid']=b.jcode.map(read('municipal_controls').set_index('jcode').grid)
    inside=b.jcode.eq(47381)&b.new_longitude.between(123.74,123.83)&b.new_latitude.between(24.02,24.09)
    b.loc[inside,'grid']='Hateruma'
    b['building_type']=b.code.map({1364:'House',1363:'Named building',1365:'Business',1200:'Public and landmark',
            **dict.fromkeys([2090,2091,2092,2290,2291,2292],'Unnamed building')}).fillna('Other')
    assert b.grid.notna().all() and b.footprint_m2.gt(0).all()
    params=read('roof_parameters')
    area=b.footprint_m2.to_numpy()
    ix=np.searchsorted(params.lower_m2,area,side='right')-1
    weights=params[['flat','gable','hip','complex']].to_numpy()
    eligible=params[['available_flat']+['available_pitched']*3].to_numpy()
    usable=area[:,None]*(weights*eligible)[ix]
    s=read('study_parameters').iloc[0]
    latitude=read('solar_latitudes').set_index('jcode').reference_lat_deg
    cities=pd.Index(np.sort(b.jcode.unique().astype(int)))
    city_i=cities.get_indexer(b.jcode)
    with Image.open(raster) as im:
        x0,y0=im.tag_v2[33922][3:5]
        assert tuple(im.tag_v2[33550][:2])==(100.,100.)
        ar=np.array(im)
    trans=Transformer.from_crs(6668,32652,always_xy=True)
    east,north=trans.transform(b.new_longitude.to_numpy(),b.new_latitude.to_numpy(),errcheck=True)
    row=np.floor((y0-north)/100.).astype(int)
    col=np.floor((east-x0)/100.).astype(int)
    assert row.min()>=0 and col.min()>=0 and row.max()<len(ar) and col.max()<ar.shape[1]
    cell=ar[row,col].astype('float64')
    mean=b.jcode.map(read('annual_sun').set_index('jcode').annual_ghi_kwh_m2_year).to_numpy()
    factor=cell/mean
    assert np.isfinite(factor).all() and (factor>0).all()
    source=yields()
    per_kw=source[source.scenario.eq('mid')].pivot(index='jcode',columns='roof_form',values='annual_yield_pr0845_kwh_per_kw').loc[cities,list('FGHC')].to_numpy()
    tilt_runs=[]
    for tilt in [8,15,10]:
        pitch=spacing(latitude.loc[cities].to_numpy(),tilt,s)
        cap=usable*s.efficiency*s.power_density
        cap[:,0]*=pitch[city_i]
        kw=cap.sum(axis=1)
        if tilt!=10:tilt_runs.append([kw.sum()/1000,tilt])
    b['capacity_kW']=kw
    b[['flat_kW','gable_kW','hip_kW','complex_kW']]=cap
    b['generation_MWh']=(cap*per_kw[city_i]).sum(axis=1)*factor/1000
    agg=b.groupby(['jcode','grid']).agg(buildings=('jcode','size'),area_m2=('footprint_m2','sum'),
        flat_kW=('flat_kW','sum'),gable_kW=('gable_kW','sum'),hip_kW=('hip_kW','sum'),complex_kW=('complex_kW','sum'),
        generation_MWh=('generation_MWh','sum')).reset_index()
    agg.to_csv(folder/'rooftop_totals.csv',index=False)
    pd.DataFrame(tilt_runs,columns=['capacity_MW','tilt_deg']).to_csv(folder/'tilt_runs.csv',index=False)
    h=read('threshold_runs')
    cuts=h[h.limit.eq(.05)].hosting_MW.to_numpy()[[0,4,6]]
    t=b[b.grid.eq('Okinawa Island')].sort_values(['capacity_kW','building_id'],ascending=[False,True]).copy()
    t['cum_MW']=t.capacity_kW.cumsum()/1000
    t['tier']=np.searchsorted(cuts,t.cum_MW,side='left')+1
    for key,file in [('jcode','municipal_tiers'),('building_type','type_tiers')]:
        v=t.groupby([key,'tier']).capacity_kW.agg(buildings='size',capacity_MW=lambda s:s.sum()/1000).reset_index()
        v=v.set_index([key,"tier"]).reindex(pd.MultiIndex.from_product([sorted(t[key].unique()),range(1,5)],names=[key,"tier"]),fill_value=0).reset_index()
        v.rename(columns={'building_type':'type_name'}).to_csv(folder/(file+'.csv'),index=False)
    wins=[]
    for rec in read('windows').itertuples():
        sub=t[shapely.intersects(t.corrected.values,shapely.box(rec.xmin,rec.ymin,rec.xmax,rec.ymax))]
        for i in range(1,5):
            d=sub.loc[sub.tier.eq(i),'capacity_kW']
            wins.append([rec.window,i,len(d),d.sum()/1000])
    pd.DataFrame(wins,columns=['window','tier','buildings','capacity_MW']).to_csv(folder/'window_tiers.csv',index=False)
    supporting(b,t,folder)
    from audit_land import checks
    checks(b,t,folder)
    if private_maps:
        import geopandas as gp
        for frame,title in [(b,'capacity_kW'),(t,'tier')]:
            for key,v in frame.groupby('grid'):
                gp.GeoDataFrame(frame.loc[v.index,[title]],geometry=v.corrected.values,crs=6683).to_file(
                    folder/(title+'_'+key.replace(' ','_')+'.gpkg'),driver='GPKG')
    print('Retained after review:',len(b),'Capacity MW:',kw.sum()/1000,'Energy MWh:',b.generation_MWh.sum())
    return counts


from scipy.special import ndtr
CFG = {'kde': {'lower': -1, 'upper': 3, 'points': 81, 'bandwidth': 0.15, 'old_bins': 55}}

def smooth(en, values, log):
    k = CFG["kde"]
    v = values[values>0]
    u = np.log10(v)
    if not len(v):
        raise ValueError(f"No positive capacity in {en}")
    h = k["bandwidth"]
    x = np.linspace(k["lower"],k["upper"],k["points"])
    z = (x[:,None]-u[None,:])/h
    density = np.exp(-0.5*z*z).mean(axis=1)/(h*np.sqrt(2*np.pi))
    pdf = density*(k["upper"]-k["lower"])/k["old_bins"]*100
    cdf = ndtr(z).mean(axis=1)*100
    # Evaluate the discrete integral as a numerical diagnostic.
    fine = np.arange(-3,4.5+1e-9,0.01)
    curve = np.zeros_like(fine)
    for start in range(0,len(u),2000):
        shifted = (fine[:,None]-u[None,start:start+2000])/h
        curve += np.exp(-0.5*shifted**2).sum(axis=1)
    old = np.cumsum(curve/(len(u)*h*np.sqrt(2*np.pi)))*0.01
    log["cdf_10"][en] = float(np.interp(1,fine,old/old[-1])*100)
    return pd.DataFrame({"grid":en,"log10_kW":x.round(10),"capacity_kW":10**x,
                         "PDF_pct":pdf,"CDF_pct":cdf,"building_count":len(v),
                         "median_kW":np.median(v),"bandwidth_decades":h})

def supporting(b,t,folder):
    area=b.footprint_m2.to_numpy()
    p=read('study_parameters').iloc[0]
    alt=np.where(area<p.small_lower_m2,0,np.where(area<p.large_lower_m2,area*p.small_fraction*p.small_density,area*p.large_fraction*p.large_density))
    tests=b.assign(alternative=alt,area_class=np.where(area<100,'under_100','at_least_100')).groupby('area_class')
    tests.agg(buildings=('jcode','size'),baseline_kW=('capacity_kW','sum'),alternative_kW=('alternative','sum')).reset_index().to_csv(folder/'footprint_groups.csv',index=False)
    n=len(t)
    ends=np.cumsum(np.bincount(t.tier)[1:])
    ranks=np.unique(np.r_[np.round(np.logspace(0,np.log10(n),260)).astype(int),ends,ends[:-1]+1,1,n])
    u=t.iloc[ranks-1][['tier','cum_MW']].copy()
    u['position']=ranks
    u.to_csv(folder/'full_curve.csv',index=False)
    prior=0
    parts=[]
    for i in u.itertuples():
        if i.position-prior<10 or any(0<e-i.position<10 for e in ends):
            continue
        parts.append([i.tier,i.position-prior,i.cum_MW])
        prior=i.position
    blocks=pd.DataFrame(parts,columns=['tier','buildings','capacity_MW'])
    blocks.capacity_MW=blocks.capacity_MW.diff().fillna(blocks.capacity_MW)
    blocks.to_csv(folder/'rank_blocks.csv',index=False)
    hist=[]
    densities=[]
    bounds=[2,5,10,20,50,100,200]
    classes=read('island_counts').capacity_class.unique()
    for key,z in b.groupby('grid'):
        if key=='Okinawa Island':continue
        v=z.capacity_kW.to_numpy()
        bins=np.searchsorted(bounds,v,side='right')
        for i,label in enumerate(classes):
            hist.append([key,label,int(sum(bins==i)),v[bins==i].sum()/1000])
        densities.append(smooth(key,v,{'cdf_10':{}}))
    pd.DataFrame(hist,columns=['grid','capacity_class','building_count','capacity_MW']).to_csv(folder/'island_counts.csv',index=False)
    pd.concat(densities,ignore_index=True).drop(columns='building_count').to_csv(folder/'island_density.csv',index=False)
    cards=read('card_counts').rename(columns=lambda c:c.replace('pct_','n_'))
    counts=[np.bincount(np.searchsorted(bounds,t.loc[t.jcode.eq(j),'capacity_kW'],side='right'),minlength=8) for j in cards.jcode]
    pd.DataFrame(counts,index=cards.jcode,columns=cards.columns[1:]).to_csv(folder/'card_counts.csv')
