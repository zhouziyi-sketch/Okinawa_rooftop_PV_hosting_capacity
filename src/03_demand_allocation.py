import numpy as np
import pandas as pd
import config as cfg
from tables_io import read,save
def aggregate():
    t=read('rooftop_totals')
    p=read('study_parameters').iloc[0]
    town=read('town_roofs')
    fields=['buildings','area_m2','capacity_MW','generation_MWh']
    g=read('grid_weights').set_index('grid').join(t.groupby('grid')[fields].sum(),validate='1:1')
    g['demand_MWh']=g.weight*p.demand_MWh
    g=g.sort_values('capacity_MW',ascending=False)
    g['mean_footprint_m2']=g.area_m2/g.buildings
    g['mean_annual_PV_MWh']=g.generation_MWh/g.buildings
    def rates(q):
        q['R']=q.generation_MWh/q.demand_MWh
        return q
    m=read('municipal_controls').set_index('jcode').join(town.groupby('jcode')[fields].sum(),validate='1:1')
    stats=m.stat_demand_MWh
    m['demand_MWh']=stats/stats.groupby(m.grid).transform('sum')*m.grid.map(g.demand_MWh)
    m.loc[int(p.split_code),'demand_MWh']+=g.at[p.split_grid,'demand_MWh']
    assert abs(m.demand_MWh.sum()-g.demand_MWh.sum())<1.e-7
    m['feed_ratio']=m.reverse_MWh/stats
    m['mean_footprint_m2']=m.area_m2/m.buildings
    g=rates(g);m=rates(m)
    save(g.reset_index(),'grid_balance');save(m.reset_index(),'city_balance')
    allgrid=g[fields+['demand_MWh']].copy()
    allgrid.loc['Prefecture total']=allgrid.sum()
    rates(allgrid)
    for k in ['buildings','capacity_MW','demand_MWh']:
        allgrid[k+'_pct']=100*allgrid[k]/allgrid[k].iloc[-1]
    save(allgrid.reset_index(),'S1')
    main=m[m.grid.eq('Okinawa Island')].sort_values('R',ascending=False)
    save(main.reset_index().assign(log2_R=np.log2(main.R.values)),'F2bc')
    cards=read('card_counts').set_index('jcode')
    e=main.loc[cards.index].copy()
    if 'card_counts' in cfg.REBUILT:
        assert cards.sum(axis=1).eq(e.buildings).all()
        for col in cards:e['pct_'+col[2:]]=100*cards[col]/e.buildings
    else:
        assert np.allclose(cards.sum(axis=1),100)
        e=e.join(cards)
    save(e.reset_index(),'F2e')
    save(g.sort_values('R',ascending=False).reset_index(),'F2d')
    return g.reset_index(),m.reset_index()

