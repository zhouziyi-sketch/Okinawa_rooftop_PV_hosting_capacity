"""Optional source verification. Supply only data you have permission to use."""
import sys, csv, hashlib, argparse
sys.dont_write_bytecode=True
import config as cfg
import numpy as np
import pandas as pd
from openpyxl import load_workbook
cfg.modules('tables_io calibration maps')
from tables_io import read
from calibration import naha,tokyo
from maps import boundaries

def sales(folder):
    z=read('source_rows')
    target=read('municipal_controls').set_index('jcode').loc[z.jcode]
    for k,key,idx,ref in [(1,'demand_row',5,'stat_demand_MWh'),(2,'feed_row',8,'reverse_MWh')]:
        w=load_workbook(folder/f'6-{k}-2025.xlsx',data_only=True,read_only=True)
        rows=list(w['2025\u5e74\u5ea6'].values)
        w.close()
        raw=[rows[i-1][idx] for i in z[key]]
        if k==2:
            assert np.array_equal([str(v).strip().startswith('\u03b1') for v in raw],target.below_reporting_limit)
        v=[0. if str(a).strip().startswith('\u03b1') else float(a) for a in raw]
        np.testing.assert_allclose(target[ref],v,atol=0,rtol=0)

def population(folder):
    expected=read('ssp_population').set_index(['ssp','year','jcode'])
    obs=[]
    codes=set(read('municipal_controls').jcode)
    for i in range(1,6):
        tag='SSP'+str(i)
        w=load_workbook(folder/('JPN'+tag+'.xlsx'),read_only=True,data_only=True)
        values=w['Pop_region_total'].values
        h=list(map(str,next(values)))
        assert h.index('2025')==3
        for row in values:
            if not str(row[0]).isdigit() or int(row[0]) not in codes:continue
            for year in (2025,2030,2040,2050):
                obs.append([tag,year,int(row[0]),float(row[h.index(str(year))])])
        w.close()
    v=pd.DataFrame(obs,columns=['ssp','year','jcode','population']).set_index(['ssp','year','jcode'])
    assert len(v)==len(expected)==820 and v.index.is_unique
    np.testing.assert_allclose(v.loc[expected.index],expected,atol=1e-9,rtol=0)

def check_roofs(t):
    model=read('roof_parameters').set_index('lower_m2')
    z=t.set_index('lower_m2')
    np.testing.assert_allclose(z,model.loc[z.index,z.columns],atol=1e-12,rtol=0)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('task',choices=['sales','population','naha','tokyo','boundaries'])
    task=cli.parse_args().task
    src=cfg.RAW
    if task=='sales':sales(src)
    if task=='population':population(src)
    if task=='naha':check_roofs(naha(cfg.LICENSED/'citygml_bldg'))
    if task=='tokyo':check_roofs(tokyo(cfg.LICENSED/'tokyo_per_building_pixelwise.parquet'))
    if task=='boundaries':
        a=boundaries(src/'N03-20250101_47.shp')
        assert a.reset_index(drop=True).equals(read('boundaries'))
    print('Completed:',task)

