import numpy as np
import pandas as pd
import config as cfg
from tables_io import read,save
from solar import erbs,irradiance_factor,monthly_poa_kwh_per_kw
def yields():
    loc=read('solar_latitudes').set_index('jcode').reference_lat_deg
    values=[]
    for j,g in read('monthly_sun').sort_values('month').groupby('jcode'):
        lat=loc[j]
        dhi=[erbs(lat,i,z)[0] for i,z in enumerate(g.GHI_day)]
        assert np.allclose(dhi,g.DHI_day,atol=1e-12,rtol=0)
        for form in 'FGHC':
            for scenario in ['low','mid','high']:
                tilt,_,az=irradiance_factor(form,scenario,0.5)
                parts=[monthly_poa_kwh_per_kw(v,d,lat,i,tilt,az,1.0)*days for i,(v,d,days) in enumerate(zip(g.GHI_day,dhi,g.days))]
                values.append([j,form,scenario,tilt,az,sum(parts)*.845])
    return save(pd.DataFrame(values,columns=['jcode','roof_form','scenario','tilt_deg','azimuth_yield_factor','annual_yield_pr0845_kwh_per_kw']),'specific_yield')

