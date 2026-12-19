from pathlib import Path
import subprocess, json
import numpy as np
import pandas as pd

def series(c,y,used):
    d=Path(c['regional'])
    start=pd.Period(f"{y}-{c['fiscal_start_month']:02}",'M')
    end=min(start+11,pd.Period(c['last_month'],'M'))
    cutoff=pd.Period(c['first_half_hour'],'M')
    files=[]
    if start<cutoff:
        p=(Path(c['old_dir']) if y>=c['fy_start'] else d)/f'{y}.csv'
        files.append((p,True,start.start_time,min(end+1,cutoff).start_time))
    for m in pd.period_range(max(start,cutoff),end,freq='M'):
        files.append((d/f"eria_jukyu_{m.strftime('%Y%m')}_10.csv",False,m.start_time,(m+1).start_time))
    frames=[]
    for p,old,beg,fin in files:
        used.add(p)
        # Match rows by timestamp, so multiline Japanese column headings never consume data.
        lines=p.read_text(encoding=c['encoding']).splitlines()
        first=next(i for i,z in enumerate(lines) if z.startswith(str(beg.year)+'/'))
        from io import StringIO
        t=pd.read_csv(StringIO('\n'.join(lines[first:])),header=None).dropna(how='all')
        if not (('\u592a\u967d\u5149' in ''.join(lines[:first])) and ('\u51fa\u529b\u5236\u5fa1\u91cf' in ''.join(lines[:first]))):raise ValueError(p)
        dt=1. if old else .5
        times=pd.DatetimeIndex(pd.to_datetime(t[0]+' '+t[1],format='mixed'))
        expected=pd.date_range(beg,fin,freq=f'{int(dt*60)}min',inclusive='left')
        partial=end==pd.Period(c['last_month'],'M') and fin==(end+1).start_time
        if not times.equals(expected[:len(times)] if partial else expected):raise ValueError(f'Discontinuous or duplicate time {p}')
        t.index=times.tz_localize(c['timezone'])
        col={'d':2,'th':4,'bio':6,'pv':7,'ct':8} if old else {'d':2,'lng':4,'coal':5,'oil':6,'other':7,'bio':10,'pv':11,'ct':12}
        x=t[list(col.values())].copy()
        x.columns=list(col)
        if not np.isfinite(x.to_numpy()).all() or (x<0).any().any():raise ValueError(f'Invalid number {p}')
        if not old:x['th']=x[['lng','coal','oil','other']].sum(axis=1)
        else:x[['lng','coal','oil','other']]=np.nan
        x['dt']=dt
        frames.append(x)
    f=pd.concat(frames)
    f['available']=f.pv+f.ct
    f['day']=f.index.tz_localize(None).strftime('%Y-%m-%d')
    f['month']=f.day.str[:7]
    if f.index.has_duplicates or not f.index.is_monotonic_increasing:raise ValueError('Invalid annual time axis')
    return f

def cut(f,F):
    return np.maximum(0,f.available.to_numpy()-np.maximum(0,f.d.to_numpy()-F))

def fit(y,f,c):
    target=(f.ct*f.dt).sum()
    def energy(F):return (cut(f,F)*f.dt.to_numpy()).sum()
    lo,hi=0.,f.d.max()
    if not energy(lo)<target<energy(hi):raise ValueError(f'FY{y} No identifiable floor')
    while hi-lo>c['solve_tol_MW']:
        m=(lo+hi)/2
        if energy(m)<target:lo=m
        else:hi=m
    F=lo+(hi-lo)*(target-energy(lo))/(energy(hi)-energy(lo))
    v=cut(f,F)>0
    assert abs(energy(F)-target)<1e-6
    return {'fiscal_year':y,'F_MW':F,'floor_fraction':F/f.d.max(),'predicted_intervals':v.sum(),'observed_intervals':(f.ct>0).sum(),
            'predicted_days':f.day[v].nunique(),'observed_days':f.day[f.ct>0].nunique(),'estimated_MWh':energy(F),'observed_MWh':target}

def run(c,f,annual_mwh,Y,specs,caps,limits,day=''):
    raw=(f.d*f.dt).to_numpy()
    pv=(f.available*f.dt).to_numpy()
    j=dict(eta=c['eta'],dt=f.dt.to_list(),load=(raw/raw.sum()*annual_mwh).tolist(),unit=(pv/pv.sum()*Y).tolist(),
           days=f.day.eq(day).to_list(),specs=specs,capacities=caps,limits=limits,tol=c['solve_tol_MW'])
    p=subprocess.run(['node',str(Path(__file__).with_name('04_dispatch_solver.js'))],input=json.dumps(j,allow_nan=False).encode(),stdout=subprocess.PIPE,check=True)
    a=json.loads(p.stdout)
    assert max(a['audit'][x] for x in ['maxover','maxfloor','maxzero','caperr'])<1e-8
    return a
