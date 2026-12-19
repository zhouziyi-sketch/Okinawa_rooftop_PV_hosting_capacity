import numpy as np
import pandas as pd
import config as cfg
from tables_io import read,save
def groups():
    a=read('municipal_tiers')
    t=read('tier_audit')
    if 'municipal_tiers' in cfg.REBUILT:
        t=a.groupby('tier',as_index=False)[['buildings','capacity_MW']].sum().merge(t.drop(columns=['buildings','capacity_MW']),on='tier')
    else:
        assert np.allclose(a.groupby('tier').capacity_MW.sum(),t.capacity_MW)
    for name in ['buildings','capacity_MW']:
        t[name+'_pct']=100*t[name]/t[name].sum()
        t['cum_'+name]=t[name].cumsum()
    t['cum_pct']=t.cum_capacity_MW/t.capacity_MW.sum()*100
    save(t,'S2')
    b=read('rank_blocks')
    b['cumulative_count']=b.buildings.cumsum()
    b['cumulative_MW']=b.capacity_MW.cumsum()
    save(b,'F5c_blocks')
    for key,group,f in [('type_tiers','type_name','F5d'),('window_tiers','window','F5b'),('municipal_tiers','jcode','F5e')]:
        v=read(key)
        if key=='window_tiers' and key not in cfg.REBUILT:
            save(v,f)
            continue
        v['share_pct']=100*v.capacity_MW/v.groupby(group).capacity_MW.transform('sum')
        v['cum_pct']=100*v.groupby(group).capacity_MW.cumsum()/v.groupby(group).capacity_MW.transform('sum')
        save(v,f)

