import math
import numpy as np

C = {'day': [17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344], 'days_per_year': 365, 'declination_deg': 23.45, 'phase_days': 284, 'solar_kW_m2': 1.367, 'orbital': 0.033, 'short': [1.391, -3.56, 4.189, -2.137], 'long': [1.311, -3.022, 3.427, -1.821], 'threshold_deg': 81.4}

def erbs(lat,i,g):
    n=C['day'][i]
    rad=math.radians
    phi=rad(lat)
    angle=2*math.pi/C['days_per_year']
    de=rad(C['declination_deg']*math.sin(angle*(C['phase_days']+n)))
    w=math.acos(-math.tan(phi)*math.tan(de))
    h0=(24/math.pi)*C['solar_kW_m2']*(1+C['orbital']*math.cos(angle*n))*(math.cos(phi)*math.cos(de)*math.sin(w)+w*math.sin(phi)*math.sin(de))
    kt=g/h0
    a,b,c,d=C['short' if math.degrees(w)<=C['threshold_deg'] else 'long']
    ratio=a+b*kt+c*kt**2+d*kt**3
    return g*ratio,kt,h0,math.degrees(w),ratio

def irradiance_factor(roof_form: str, scenario: str, gcr: float) -> tuple[float, str, str]:
    if roof_form == "F":
        tilt = {"low": 8, "mid": 10, "high": 15}[scenario]
        azimuth_factor = 0.99
        return tilt, "south-biased rack on flat roof", azimuth_factor
    if roof_form == "G":
        tilt = {"low": 15, "mid": 25, "high": 35}[scenario]
        return tilt, "uniform paired roof faces; north-facing face retained with low yield", 0.86
    if roof_form == "H":
        tilt = {"low": 10, "mid": 22, "high": 35}[scenario]
        return tilt, "uniform four-way hip faces; north-facing faces retained with low yield", 0.82
    tilt = {"low": 10, "mid": 25, "high": 40}[scenario]
    return tilt, "mixed complex roof orientations; north-facing fractions retained with low yield", 0.78

def monthly_poa_kwh_per_kw(ghi: float, dhi: float, lat: float, month_index: int, tilt_deg: float, azimuth_factor: float, pr: float) -> float:
    beta = math.radians(tilt_deg)
    lat_rad = math.radians(lat)
    day = int([15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349][month_index])
    decl = math.radians(23.45 * math.sin(math.radians(360 * (284 + day) / 365)))
    ws = math.acos(max(-1, min(1, -math.tan(lat_rad) * math.tan(decl))))
    rb_num = math.cos(lat_rad - beta) * math.cos(decl) * math.sin(ws) + ws * math.sin(lat_rad - beta) * math.sin(decl)
    rb_den = math.cos(lat_rad) * math.cos(decl) * math.sin(ws) + ws * math.sin(lat_rad) * math.sin(decl)
    rb = max(0.15, rb_num / rb_den) if rb_den else 1.0
    beam = max(0.0, ghi - dhi)
    poa = beam * rb * azimuth_factor + dhi * (1 + math.cos(beta)) / 2 + ghi * 0.2 * (1 - math.cos(beta)) / 2
    return poa * pr

def spacing(latitudes, tilt, layout):
    phi = np.deg2rad(latitudes)
    beta, delta, omega = np.deg2rad([tilt,layout["declination_deg"],layout["hour_angle_deg"]])
    sin_h = np.sin(phi)*np.sin(delta) + np.cos(phi)*np.cos(delta)*np.cos(omega)
    h = np.arcsin(sin_h)
    sin_a = np.cos(delta)*np.sin(omega)/np.cos(h)
    k = np.sqrt(1 - sin_a**2)/np.tan(h)
    ratio = 1/(np.cos(beta)+k*np.sin(beta))
    if not np.isfinite(ratio).all() or (ratio<=0).any() or (ratio>1).any():
        raise ValueError("Row spacing outside range")
    return ratio
