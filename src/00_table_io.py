"""Stable table keys and private-run overrides."""
import csv
import numpy as np
import pandas as pd
import config as cfg

def init():
    with (cfg.DATA/'parameters.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            key=row['parameter']
            s=row['value']
            try:cfg.VALUES[key]=float(s)
            except ValueError:cfg.VALUES[key]=s

def read(key,folder=None):
    if key=='study_parameters':return pd.DataFrame([cfg.VALUES])
    if key=='grid_weights':
        return pd.DataFrame([(k[7:].replace('_',' '),v)for k,v in cfg.VALUES.items() if k.startswith('weight_')],columns=['grid','weight'])
    if folder is not None:
        path=folder/(key+'.csv')
    elif key in cfg.REBUILT:
        path=cfg.STOCK/(('rooftop_totals' if key=='town_roofs' else key)+'.csv')
    elif key in cfg.NEW:path=cfg.NEW[key]
    else:path=cfg.DATA/(cfg.TABLES[key]+'.csv')
    df=pd.read_csv(path,float_precision='round_trip')
    if key in cfg.REBUILT:
        if key in ('rooftop_totals','town_roofs'):
            df['capacity_MW']=df[['flat_kW','gable_kW','hip_kW','complex_kW']].sum(axis=1)/1000
        return df
    if key in ('municipal_tiers','window_tiers'):
        axis,col=('jcode','capacity_MW') if key=='municipal_tiers' else ('window','share_pct')
        z=df.melt(id_vars=[axis],var_name='tier',value_name=col)
        z['tier']=z.tier.str.split('_').str[1].astype(int)
        return z.sort_values([axis,'tier']).reset_index(drop=True)
    return df

def save(frame,name):
    frame.to_csv(cfg.OUT/(name+'.csv'),index=False,lineterminator='\n')
    return frame
init()

