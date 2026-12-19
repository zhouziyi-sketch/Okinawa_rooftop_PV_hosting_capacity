"""Recompute dispatch from the utility's own files. Requires Node.js."""
import sys,json,subprocess
from pathlib import Path
import numpy as np
import pandas as pd
import config as cfg
from dispatch import series,fit,run,cut

from tables_io import read

def simulate(c,dest,grids,future):
    dest.mkdir(parents=True,exist_ok=True)
    def save(t,key):
        t.to_csv(dest/(key+'.csv'),index=False)
    stock=grids.set_index('grid')
    s=stock.loc['Okinawa Island']
    annual,C=s.demand_MWh,s.capacity_MW
    Y=s.generation_MWh/C
    used=set()
    f=series(c,2025,used)
    assert len(f)==17520 and f.dt.eq(.5).all()
    D=(f.d*f.dt).to_numpy()
    L=D*(annual/D.sum())
    peak=annual/D.sum()*f.d.max()
    dates=read('listed_times').start_jst
    listed=f.index.strftime('%Y-%m-%d %H:%M').isin(dates)
    assert listed.sum()==len(dates)==9
    share=read('connection_shares').set_index('month').island_fraction
    dist=f.month.map(share).to_numpy()
    assert np.isfinite(dist).all()
    history=[]
    for y in range(2022,2026):
        temp=f if y==2025 else series(c,y,used)
        v=fit(y,temp,c)['F_MW']
        history.append([y,v,temp.d.max(),v*peak/temp.d.max()])
    save(pd.DataFrame(history,columns=['fy','regional_floor_MW','regional_peak_MW','floor_MW']),'floor_history')
    main=history[-1][3]
    par=read('study_parameters').iloc[0]
    assert abs(D.sum()-par.demand_MWh)<1e-6
    floors=[main,par.floor_base_MW,par.floor_low_MW,0]
    ks=json.loads(par.k_values)
    def spec(v,k,trace=False):
        return dict(F=float(v),k=int(k),P=None,E=None,profile=trace)
    def result(j,t=.05):
        return next(x['left'] for x in j['host'] if x['field']=='rate' and x['t']==t)
    scenarios=[];cases=[];monthly=[]
    for method,mask in [('primary',False),('listed',listed),('extended',f.ct>0)]:
        g=f.copy()
        g['available']+=np.where(mask,g.ct,0.)
        floor=fit(2025,g,c)['F_MW']
        F=floor*peak/g.d.max()
        V=(g.available*g.dt).to_numpy()
        U=V/V.sum()*Y
        old=V*dist
        eq=old.sum()/Y
        actual=g.ct.to_numpy()>0
        sim=cut(g,floor)>0
        scenarios.append([method,F,V.sum(),old.sum(),int(sim.sum()),int(actual.sum()),int((actual&sim).sum()),len(set(g.day[actual])),len(set(g.day[actual])&set(g.day[sim]))])
        pairs=([(v,k) for v in floors for k in ks]+[(v[3],0) for v in history[:3]] if method=='primary' else [(F,0)]+([(285.,2)] if method=='extended' else []))
        jobs=run(c,g,annual,Y,[spec(*v) for v in pairs],[0,C],[.05])['jobs']
        def rate(room,v,x,k):
            solar=old+U*x
            if not k:return np.maximum(solar-room,0).sum()/solar.sum()
            cap=(eq+x)*k;soc=lost=0.;eta=c['eta']
            for flow in (solar-room).tolist():
                if flow>0:
                    charged=min(flow,cap-soc);soc+=charged;lost+=flow-charged
                else:soc-=min(soc,-flow/eta)
            return lost/solar.sum()
        for (v,k),job in zip(pairs,jobs):
            eq=old.sum()/Y
            # Published extended-storage calculation uses four decimals for installed capacity.
            if method=='extended' and k==2:
                eq=round(eq,4)
            h=result(job)['mw']
            room=np.maximum(0,L-v*.5)
            lo=0.;hi=(round(C,6) if method=='extended' and k==2 else C)-eq
            assert rate(room,v,lo,k)<.05
            if rate(room,v,hi,k)<=.05:
                assert h==C and v==0 and k==4
                lo=hi;additional=C-round(eq,1)
            else:
                assert h<C
                while hi-lo>c['solve_tol_MW']:
                    mid=(lo+hi)/2
                    if rate(room,v,mid,k)>.05:hi=mid
                    else:lo=mid
                additional=lo
            assert rate(room,v,lo,k)<=.05 and (h==C or rate(room,v,hi,k)>.05)
            cases.append([method,v,k,h,additional,job['grid'][-1]['rate']])
    save(pd.DataFrame(scenarios,columns=['method','floor_MW','available_MWh','island_existing_MWh','simulated_intervals','observed_intervals','common_intervals','observed_days','common_days']),'calibration')
    save(pd.DataFrame(cases,columns=['method','floor_MW','k','hosting_MW','additional_MW','full_spill']),'existing_runs')
    selections=[(v,k) for v in [main,285.,0.] for k in ks]
    levels=json.loads(par.limits)
    grid=np.arange(0,C,c['step_MW']).tolist()+[C]
    jobs=run(c,f,annual,Y,[spec(*v) for v in selections],grid,levels)['jobs']
    sensitivity=[]
    for (v,k),job in zip(selections,jobs):
        for limit in levels:
            h=result(job,limit)
            sensitivity.append([limit,v,k,h['mw'],h['rate'],job['grid'][-1]['rate']])
    save(pd.DataFrame(sensitivity,columns=['limit','floor_MW','k','hosting_MW','spill','full_spill']),'threshold_runs')
    cases=[(main,0),(285.,0),(285.,2)]
    ratios=[i/50 for i in range(51)]
    growth=run(c,f,annual,Y,[spec(*x) for x in cases],[C*q for q in ratios],[])
    rows=[]
    for label,job in zip(['current','lower','storage'],growth['jobs']):
        for q,v in zip(ratios,job['grid']):
            rows.append([label,q]+[v[k] for k in ['direct','sent','spill','gen','loss','soc']])
    save(pd.DataFrame(rows,columns=['case','fraction','direct_MWh','sent_MWh','spill_MWh','generation_MWh','loss_MWh','final_MWh']),'deployment_runs')
    trace=run(c,f.assign(day='FY2025'),annual,Y,[spec(*cases[i],trace=True) for i in (0,2)],[C],[],day='FY2025')
    zero=np.zeros(len(D))
    parts=[np.column_stack((D,f.pv*f.dt,zero,f.ct*f.dt,f.available*f.dt,zero))]
    ix=f.day.eq('2026-03-11').to_numpy()
    day=[]
    for label,job in zip(['current','storage'],trace['jobs']):
        detail=np.asarray(job['grid'][0]['detail'])
        non,direct,charge,sent,spill,soc,solar=detail.T
        parts.append(np.column_stack((D/D.sum()*annual,direct,sent,spill,solar,charge)))
        for i,row in enumerate(detail[ix]):day.append([label,i,*row])
    save(pd.DataFrame(day,columns=['case','slot','other_MWh','direct_MWh','charge_MWh','sent_MWh','spill_MWh','soc_MWh','generation_MWh']),'model_day')
    ref=f.loc[ix,['d','th','bio','pv','ct','available']]
    ref.to_csv(dest/'observed_day_private.csv',index=False)
    for label,mat in zip(['observed','current','storage'],parts):
        months=pd.DataFrame(mat,index=f.index).groupby(f.month).sum()/1000
        for m,line in zip(months.index,months.to_numpy()):monthly.append([label,m,*line])
    save(pd.DataFrame(monthly,columns=['case','month','demand_GWh','direct_GWh','sent_GWh','spill_GWh','available_GWh','charge_GWh']),'monthly_runs')
    V=(f.available*f.dt).to_numpy()
    power=pd.DataFrame({'demand_MW':f.d,'shape':V/V.sum()/.5})
    days=[]
    for title,month in [('Annual mean',None),('April',4),('August',8)]:
        sample=power if month is None else power[power.index.month==month]
        day=sample.groupby(sample.index.strftime('%H:%M')).mean().rename_axis('start').reset_index()
        day.insert(0,'period',title);days.append(day)
    save(pd.concat(days,ignore_index=True),'mean_profiles')
    # Fixed installations in all grids, using the annual peak-scaled solver.
    ratio=history[-1][1]/history[-1][2]
    load=D/D.sum()
    settings=dict(efficiency=.9,slots=48,peak_per_MWh=load.max()/.5,capacity_tolerance=1e-9,k_tolerance=1e-6,maximum_k=24,initial_bracket_peaks=1,max_iterations=100)
    def batch(mode,items):
        job=dict(load=load.tolist(),pv=(V/V.sum()).tolist(),settings=settings,mode=mode,daily=False,items=items)
        v=subprocess.run(['node',str(cfg.CODE/'05_fixed_capacity_solver.js')],input=json.dumps(job,allow_nan=False).encode(),stdout=subprocess.PIPE,check=True)
        return json.loads(v.stdout)['rows']
    base={i:t.generation_MWh/t.capacity_MW for i,t in stock.iterrows()}
    hosts=batch('host',[[t.demand_MWh,base[i],0,.05,0,ratio] for i,t in stock.iterrows()])
    fixed={i:v[0] for i,v in zip(stock.index,hosts)}
    demand=future[future.year.ne(2025)].copy()
    result=batch('simulate',[[t.demand_MWh,base[t.grid],0,.05,fixed[t.grid],ratio] for t in demand.itertuples()])
    tab=demand[['grid','ssp','year']].copy()
    tab['fixed_MW']=tab.grid.map(fixed)
    tab['generation_MWh']=[v[2] for v in result]
    tab['delivered_MWh']=[v[3] for v in result]
    save(tab,'fixed_runs')
    return used

