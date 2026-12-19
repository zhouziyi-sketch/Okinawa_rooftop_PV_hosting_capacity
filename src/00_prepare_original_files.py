"""Read user-held source files. No retrieval, interpolation or fallback to a different edition."""
import calendar,csv,hashlib,io,re,zipfile
from datetime import datetime
from html.parser import HTMLParser
import config as cfg
import openpyxl
import pandas as pd
import numpy as np
from PIL import Image
from tables_io import read,save

def output(df,key):
    cfg.REPLAY.mkdir(parents=True,exist_ok=True)
    df.to_csv(cfg.REPLAY/(key+'.csv'),index=False)
    cfg.NEW[key]=cfg.REPLAY/(key+'.csv')
    return df

def validate():
    with (cfg.DATA/'official_download_manifest.csv').open(encoding='utf-8-sig') as f:
        for x in csv.DictReader(f):
            if x['purpose']=='check':continue
            p=cfg.RAW/x['filename']
            if not p.is_file():raise FileNotFoundError('Missing original. See README: '+p.name)
            with p.open('rb')as src:h=hashlib.file_digest(src,'sha256').hexdigest()
            if h!=x['archive_sha256']:raise ValueError('Source edition differs: '+p.name)

class Sales(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_table=False
        self.tables=[]
    def handle_starttag(self,tag,attrs):
        if tag=='table':
            self.in_table=True
            self.tables.append([])
    def handle_endtag(self,tag):
        if tag=='table':self.in_table=False
    def handle_data(self,s):
        if self.in_table and s.strip():self.tables[-1].append(s.strip())

def sales():
    parser=Sales()
    parser.feed((cfg.RAW/'sales_2025.html').read_text(encoding='utf-8-sig'))
    assert len(parser.tables)==4
    samples=[]
    for t,n in zip(parser.tables,[4,2,4,2]):
        z=[]
        for label in ('\u96fb\u706f','\u96fb\u529b'):
            a=t.index(label)
            amounts=[int(s.replace(',','')) for s in t[a+1:] if re.fullmatch(r'[\d,]+',s)][:n]
            assert len(amounts)==n
            z.append(amounts)
        samples.extend(zip(*z))
    t=pd.DataFrame(samples,columns=['lighting_pct','power_pct'])
    v=read('monthly_structure')
    v[t.columns]=t.div(t.sum(axis=1),axis=0)*100
    w=read('annual_structure')
    z=pd.DataFrame({'group':'Sales segment','item':['Lighting','Power'],'pct':(100*t.sum()/t.sum().sum()).values})
    output(v,'monthly_structure')
    output(pd.concat([w,z],ignore_index=True),'annual_structure')

def connections():
    rows=[]
    for k in (1,2):
        w=openpyxl.load_workbook(cfg.RAW/f'situation-0{k}.xlsx',data_only=True)
        for s in w.worksheets:
            if not hasattr(s.cell(4,6).value,'strftime'):continue
            if s.cell(4,6).value.strftime('%Y-%m')!='2025-04':continue
            for j in range(6,18):
                rows.append([s.cell(4,j).value.strftime('%Y-%m'),10*s.cell(11,j).value])
        w.close()
    assert len(rows)==132
    z=pd.DataFrame(rows,columns=['month','MW'])
    a=z.iloc[:12].copy()
    a['island_fraction']=a.MW/z.groupby('month').MW.sum().values
    output(a[['month','island_fraction']],'connection_shares')
    cfg.VALUES['reported_connection_MW']=a.MW.iloc[-1]

def events():
    import pymupdf
    moments=[]
    with pymupdf.open(cfg.RAW/'necessity.pdf')as doc:
        table=doc[0].find_tables().tables[0].extract()
        for row,indices in [(1,range(4,11)),(16,range(4,6))]:
            for j in indices:
                text=table[row][j].replace('\n','')
                q=re.match(r'(\d+)\D(\d+)\D\([^)]+\)\s*(\d+)\D(30\D)?',text)
                if not q:raise ValueError('Cannot read the interval heading')
                month,day,hour,half=q.groups()
                date=datetime(2025+(int(month)<4),int(month),int(day),int(hour),30 if half else 0)
                moments.append(date.strftime('%Y-%m-%d %H:%M'))
    assert len(set(moments))==9
    output(pd.DataFrame({'start_jst':moments}),'listed_times')

def supply():
    from dispatch import series
    validate()
    obs=series(cfg.inputs(),2025,set())
    assert len(obs)==17520 and obs.dt.eq(.5).all()
    cfg.VALUES['demand_MWh']=float((obs.d*obs.dt).sum())
    connections()
    events()
    sales()

def solar_inputs():
    from solar import erbs
    p=cfg.RAW/'Okinawa_SWR_2025FY_Municipalities.csv'
    if p.exists():
        z=pd.read_csv(p,encoding='utf-8-sig').set_index('Municipality_Code',verify_integrity=True)
        loc=read('solar_latitudes').set_index('jcode').reference_lat_deg
        assert len(z)==41 and set(loc.index)==set(z.index)
        rows=[]
        for j in loc.index:
            for i,tag in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()):
                y=2026 if i<3 else 2025
                g=float(z.at[j,'SWR_'+tag+'_Daily'])
                rows.append([j,y,i+1,calendar.monthrange(y,i+1)[1],g,erbs(loc[j],i,g)[0]])
        output(pd.DataFrame(rows,columns=['jcode','year','month','days','GHI_day','DHI_day']),'monthly_sun')
        output(pd.DataFrame({'jcode':z.index,'annual_ghi_kwh_m2_year':z.SWR_Annual_Mean.values}),'annual_sun')

def station_results(offline):
    q=read('station_observations')
    q['anomaly_pct']=100*(q.observed_kWh_m2/q.normal_kWh_m2-1)
    path=cfg.RAW/'Okinawa_SWR_2025FY.tif'
    if not offline and path.is_file():
        with Image.open(path)as im:
            x0,y0=im.tag_v2[33922][3:5]
            dx,dy=im.tag_v2[33550][:2]
            assert np.allclose([dx,dy],[.01,.01],atol=1e-8)
            a=np.asarray(im)
        ii=np.floor((y0-q.station_latitude)/dy).astype(int)
        jj=np.floor((q.station_longitude-x0)/dx).astype(int)
        assert min(ii)>=0 and min(jj)>=0
        q['satellite_kWh_m2']=a[ii,jj].astype(float)
        assert q.satellite_kWh_m2.gt(0).all()
        q['bias_pct']=100*(q.satellite_kWh_m2/q.observed_kWh_m2-1)
    else:
        q['satellite_kWh_m2']=np.nan
        q['bias_pct']=np.nan
    save(q[['station','observed_kWh_m2','satellite_kWh_m2','bias_pct','normal_kWh_m2','anomaly_pct']],'S4')

