import numpy as np
import pandas as pd
import config as cfg
from tables_io import read,save
def projections(g,m):
    p=read('study_parameters').iloc[0]
    pop=read('ssp_population').merge(m[['jcode','grid']],on='jcode',validate='m:1')
    def project(x,by,base):
        keys=['ssp',by]
        z=x.merge(x[x.year.eq(2025)][keys+['population']].rename(columns={'population':'base_population'}),on=keys,validate='m:1')
        z['population_ratio']=z.population/z.base_population
        z=z.merge(base[[by,'generation_MWh','demand_MWh']],on=by,validate='m:1')
        z['demand_MWh']*=z.population_ratio
        z['R']=z.generation_MWh/z.demand_MWh
        z['R_class']=np.searchsorted([.5,.75,1.,1.5,2.],z.R,side='right')+1
        return z
    town=project(pop,'jcode',m)
    save(town,'city_projections')
    v=town[town.ssp.eq('SSP2') & town.grid.eq('Okinawa Island')].copy()
    v['changed']=v.R_class.ne(v.jcode.map(v[v.year.eq(2025)].set_index('jcode').R_class))
    save(v,'F4a')
    totals=pop.groupby(['grid','ssp','year'],as_index=False).population.sum()
    proxy=pop[pop.jcode.eq(p.split_code)][['grid','ssp','year','population']].assign(grid=p.split_grid)
    return project(pd.concat([totals,proxy],ignore_index=True),'grid',g)

