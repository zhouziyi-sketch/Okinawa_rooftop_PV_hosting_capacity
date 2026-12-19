import numpy as np
import pandas as pd
import config as cfg
from tables_io import read,save
def dispatch_tables(g,future,folder):
    def q(x):return read(x,folder)
    p=read('study_parameters').iloc[0]
    main=g.set_index('grid').loc['Okinawa Island']
    y=main.generation_MWh/main.capacity_MW
    totals=g.generation_MWh.sum()
    if folder is not None:
        month=q('monthly_runs')
        month['other_GWh']=month.demand_GWh-month.direct_GWh-month.sent_GWh
        save(month,'F3b')
        m=month[month['case'].eq('observed')].copy()
        m['rooftop_GWh']=m.available_GWh/m.available_GWh.sum()*totals/1000
        m['deficit_GWh']=m.demand_GWh-m.rooftop_GWh
        save(m[['month','demand_GWh','rooftop_GWh','deficit_GWh']],'F2a_month')
        daily=q('mean_profiles')
        daily['rooftop_MW']=daily['shape']*totals
        save(daily.drop(columns='shape'),'F2a_day')
    cc=q('threshold_runs')
    cc['share_pct']=100*cc.hosting_MW/main.capacity_MW
    save(cc,'S5')
    save(cc[cc.limit.eq(.05)],'F3c')
    growth=q('deployment_runs')
    growth['capacity_MW']=growth.fraction*main.capacity_MW
    for k in ['direct','sent','spill','generation','loss','final']:
        growth[k+'_pct']=100*growth[k+'_MWh']/main.demand_MWh
    save(growth,'F3d')
    f=q('floor_history')
    a=q('calibration')
    if folder is not None:
        peak=main.demand_MWh/g.demand_MWh.sum()*f.iloc[-1].regional_peak_MW
        f['scaled_MW']=f.regional_floor_MW*peak/f.regional_peak_MW
        monthly=m.merge(read('connection_shares'),on='month')
        installed=(monthly.available_GWh*monthly.island_fraction).sum()*1000
        assert abs(installed-a.iloc[0].island_existing_MWh)<1e-6
        a['observed_GWh']=m.direct_GWh.sum()
        a['curtailed_MWh']=m.spill_GWh.sum()*1000
        a['demand_GWh']=m.demand_GWh.sum()
    else:
        peak=f.iloc[-1].floor_MW/f.iloc[-1].peak_fraction
        f['scaled_MW']=f.peak_fraction*peak
        a['observed_GWh']=p.observed_GWh
        a['curtailed_MWh']=p.curtailed_MWh
        a['demand_GWh']=p.demand_MWh/1000
    save(f,'historical')
    a['equivalent_MW']=a.island_existing_MWh/y
    a['yield_kWh_kW']=y
    a['peak_MW']=peak
    a['reported_connection_MW']=p.reported_connection_MW
    a['floor_base_MW']=p.floor_base_MW
    a['floor_low_MW']=p.floor_low_MW
    for i in range(3):a['floor_'+str(2022+i)+'_MW']=f.scaled_MW.iloc[i]
    save(a,'S6')
    cases=q('existing_runs')
    cases['share_pct']=100*cases.hosting_MW/main.capacity_MW
    cases['occupied_pct']=100*cases.method.map(a.set_index('method').equivalent_MW)/cases.hosting_MW
    save(cases.iloc[[0,1,2,3,16,17,18,19,20,4,5,6,7,8,9,10,11,21,12,13,14,15]],'S7')
    v=q('fixed_runs')
    z=future.merge(v,on=['grid','ssp','year'],how='left',validate='1:1',suffixes=('','_fixed'))
    z['fixed_MW']=z.groupby('grid').fixed_MW.transform('max')
    z['cur_pct']=np.where(z.year.eq(2025),5.,100*(1-z.delivered_MWh/z.generation_MWh_fixed))
    z['R_pct']=z.R*100
    assert z.cur_pct.notna().all()
    save(z.drop(columns=['generation_MWh_fixed','delivered_MWh']),'grid_projections')
    rows=[]
    for (grid,year),v in z.groupby(['grid','year']):
        mid=v[v.ssp.eq('SSP2')].iloc[0]
        rows.append([grid,year,mid.R_pct,v.R_pct.min(),v.R_pct.max(),mid.cur_pct,v.cur_pct.min(),v.cur_pct.max(),mid.fixed_MW])
    t=pd.DataFrame(rows,columns=['grid','year','R_SSP2','R_min','R_max','cur_SSP2','cur_min','cur_max','fixed_MW'])
    save(t,'F4bc');save(t[t.year.eq(2050)],'S8')
    p=read('study_parameters').iloc[0]
    total=g.capacity_MW.sum()
    r=100*totals/p.demand_MWh
    size=read('footprint_groups').set_index('area_class').loc[['under_100','at_least_100']]
    vals=[total,*read('tilt_runs').capacity_MW,total*(p.efficiency+.1)/p.efficiency,total*(p.efficiency-.1)/p.efficiency,
          size.alternative_kW.sum()/1000,*(size.baseline_kW/1000),*(size.alternative_kW/1000),r,100*(totals-p.review_GWh*1000)/p.demand_MWh]
    scales=[1.10,1.15]
    vals += [r/b for b in scales]+[(g.R/b>1).sum() for b in scales]+[cases.iloc[0].hosting_MW*b for b in scales]+[cases.iloc[0].occupied_pct]*2
    save(pd.DataFrame({'row':range(1,len(vals)+1),'value':vals,'unit':['MW']*10+['percent']*4+['grids']*2+['MW']*2+['percent']*2}),'S3')


def outputs(originals,licensed):
    from maps import layers
    for key,target in [('island_counts','F1d_bins'),('island_density','F1d_distribution'),('monthly_structure','F2a_structure'),('annual_structure','F2a_annual')]:
        save(read(key),target)
    layers()
    def result(k):return pd.read_csv(cfg.OUT/(k+'.csv'),float_precision='round_trip')
    save(result('S2')[['tier','capacity_MW_pct','buildings_pct']],'F5a')
    save(result('grid_balance'),'F1c')
    if originals:
        obs=read('observed_day_private',cfg.REPLAY)
        obs['other_MW']=obs.d-obs.pv
        save(obs,'F3a_observed')
        typ=read('model_day',cfg.REPLAY)
        for name in ['other','direct','charge','sent','spill','generation']:
            typ[name+'_MW']=2*typ[name+'_MWh']
        save(typ,'F3a_model')
    if licensed:
        save(read('full_curve',cfg.STOCK),'F5c_full')
    cover=[]
    def line(item,ok,fallback):
        cover.append([item,'available' if ok else 'partial or omitted','' if ok else fallback])
    line('S1 S2 S3 S5 S6 S7 S8',True,'')
    line('S4 satellite cells and relative bias',result('S4').satellite_kWh_m2.notna().all(),'Use original annual geographic raster.')
    line('F1a F1b F1d and F5 maps',licensed,'Building maps require licensed inputs. Municipality layers and locator remain available.')
    line('F1d binned MW',licensed,'Nine suppressed cells. Empty values do not mean zero.')
    line('F2a power profiles and sales shares',originals,'Original utility files required. Voltage shares are provided.')
    line('F3a and F3b',originals,'Use original utility files for observed and simulated daily and monthly charts.')
    line('F5b inset percentages and F5c curve',licensed,'Published display percentages and grouped curve only.')
    line('S5 S7 S8 chronological solve',originals,'Aggregate model results are used offline.')
    save(pd.DataFrame(cover,columns=['item','status','scope']),'coverage')

