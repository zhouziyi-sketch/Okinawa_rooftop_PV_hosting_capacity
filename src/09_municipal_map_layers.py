"""Municipal geometry and joins. Coordinates in JGD2011, Japan Plane Rectangular CS XV."""
import pandas as pd
import config as cfg

def boundaries(path):
    import geopandas as gp
    import shapely
    land=gp.read_file(path,columns=['N03_007']).to_crs(6683)
    land['jcode']=land.N03_007.astype(int)
    subset=land[land.jcode.isin(pd.read_csv(cfg.DATA/'municipal_demand_and_pv_feed_in.csv').jcode)]
    series=subset.dissolve(by='jcode').geometry
    assert len(series)==41 and series.is_valid.all()
    return pd.DataFrame({'jcode':series.index,'boundary_wkt':shapely.to_wkt(series.values,rounding_precision=5)})

def layers():
    land=pd.read_csv(cfg.DATA/'okinawa_municipal_boundaries_epsg6683.csv')
    q=pd.read_csv(cfg.OUT/'F2bc.csv')
    a=pd.read_csv(cfg.OUT/'F4a.csv').pivot(index='jcode',columns='year',values='R')
    d=pd.read_csv(cfg.OUT/'F2e.csv')
    layer=land.merge(q[['jcode','municipality','R']],on='jcode',validate='1:1').merge(a.add_prefix('R_'),on='jcode',validate='1:1')
    assert len(layer)==31
    layer['card']=layer.jcode.isin(d.jcode)
    layer.to_csv(cfg.OUT/'municipal_layers.csv',index=False)

