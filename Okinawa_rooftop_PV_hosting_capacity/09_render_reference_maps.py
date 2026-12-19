"""Render reference layers. Do not distribute maps built from restricted sources."""
import sys,argparse
sys.dont_write_bytecode=True
import config as cfg
import numpy as np
import pandas as pd
from PIL import Image,ImageDraw
import shapely
import geopandas as gp

CAP=['#103579','#1E71A5','#70CFFF','#B3CFEA','#FFECA7','#FFC549','#F26B33','#5A112C']
R=['#F26B33','#FF9D84','#FAC9B5','#B3CFEA','#1E71A5','#103579']
TIER=['#5A112C','#F26B33','#1E71A5','#D2D2D7']
def draw(v,folder,land,private):
    W,H=v.width_px,v.height_px
    image=Image.new('RGB',(W,H),'white')
    g=ImageDraw.Draw(image)
    def xy(coords):
        return [((x-v.xmin)*W/(v.xmax-v.xmin),(v.ymax-y)*H/(v.ymax-v.ymin)) for x,y in coords]
    def paint(shape,fill,line=None,size=1):
        for part in shape.geoms if hasattr(shape,'geoms') else [shape]:
            if part.geom_type!='Polygon':continue
            path=xy(part.exterior.coords)
            g.polygon(path,fill=fill)
            if line:g.line(path,fill=line,width=size)
            for ring in part.interiors:g.polygon(xy(ring.coords),fill='white',outline=line)
    bounds=(v.xmin,v.ymin,v.xmax,v.ymax)
    clip=shapely.box(*bounds)
    card=v.panel.startswith('e_map_')
    if card:land=land[land.municipality==v.panel[6:]]
    for z in land.itertuples():
        if v.figure in [2,4] and pd.isna(z.R):continue
        geo=shapely.from_wkt(z.boundary_wkt)
        if not clip.intersects(geo):continue
        if v.figure in [2,4]:
            value=getattr(z,'R_'+v.panel[-4:]) if v.figure==4 else z.R
            k=np.searchsorted([.5,.75,1,1.5,2],value,side='right')
            before=np.searchsorted([.5,.75,1,1.5,2],z.R_2025,side='right')
            paint(geo,R[k],'#1D1D1F',7 if v.figure==4 and k!=before else 2)
        else:paint(geo,'#D2D2D7' if v.panel=='locator' else '#F5F5F7','#6E6E73')
    if private and (v.figure==5 or (v.figure==1 and v.panel!='locator')):
        field='tier' if v.figure==5 else 'capacity_kW'
        name=v.panel[11:].capitalize() if v.panel.startswith('island_map_') else 'Okinawa_Island'
        t=gp.read_file(cfg.STOCK/(field+'_'+name+'.gpkg'),bbox=bounds,columns=[field])
        for val,geom in zip(t[field],t.geometry):
            color=TIER[int(val)-1] if v.figure==5 else CAP[np.searchsorted([2,5,10,20,50,100,200],val,side='right')]
            paint(geom,color)
    image.save(folder/(v.panel+'.png'))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--private',action='store_true')
    private=cli.parse_args().private
    base=cfg.STOCK/'results' if private else cfg.OUT
    folder=base/'maps'
    folder.mkdir(exist_ok=True,parents=True)
    a=pd.read_csv(cfg.DATA/'okinawa_municipal_boundaries_epsg6683.csv')
    b=pd.read_csv(base/'municipal_layers.csv').drop(columns='boundary_wkt')
    land=a.merge(b,on='jcode',how='left',validate='1:1')
    for v in pd.read_csv(cfg.DATA/'map_extents_and_image_dimensions.csv').itertuples():
        if private or v.figure in (2,4) or v.panel=='locator':
            draw(v,folder,land,private)

