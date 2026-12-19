"""Optional checks on land uses and image interpretation. No point records written."""
import numpy as np
import pandas as pd
import config as cfg

def checks(b,t,folder):
    path=cfg.LICENSED/'opendata_7063.zip'
    missing=cfg.LICENSED/'unresolved.csv'
    masks={}
    if path.exists():
        import geopandas as gp
        import shapely as sh
        polygons=gp.read_file(path,columns=[],encoding='cp932')
        assert polygons.crs is None or polygons.crs.to_epsg()==6668
        tree=sh.STRtree(sh.points(b.new_longitude,b.new_latitude))
        mask=np.zeros(len(b),dtype=bool)
        for geom in polygons.geometry:
            if not geom.is_valid:geom=sh.make_valid(geom)
            mask[tree.query(geom,predicate='contains')]=True
        masks['military']=mask
    if missing.exists():
        ids=pd.read_csv(missing,usecols=['building_id']).building_id
        masks['unresolved']=b.building_id.isin(ids).to_numpy()
        assert sum(masks['unresolved'])==len(ids)
    if not masks:return
    groups=np.zeros(len(b),dtype=int)
    groups[t.index]=t.tier
    rows=[]
    for key,mask in masks.items():
        for i in range(5):
            q=b.loc[mask if i==0 else mask&(groups==i)]
            rows.append([key,i,len(q),q.capacity_kW.sum()/1000,q.generation_MWh.sum()/1000])
    pd.DataFrame(rows,columns=['test','tier_or_zero_for_prefecture','buildings','capacity_MW','generation_GWh']).to_csv(folder/'review_totals.csv',index=False)

