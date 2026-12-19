import numpy as np
from scipy.spatial import cKDTree
from pyproj import Geod, Transformer
from geometries import require
BESSEL = Geod(ellps="bessel")
KEY_STRIDE = 10000
def bessel_xyz(lon, lat):
    lam, phi = np.radians(lon), np.radians(lat)
    n = BESSEL.a / np.sqrt(1-BESSEL.es*np.sin(phi)**2)
    return np.column_stack((n*np.cos(phi)*np.cos(lam), n*np.cos(phi)*np.sin(lam),
                            n*(1-BESSEL.es)*np.sin(phi)))

def three_param(lon, lat):
    # Old geographic coordinates in degrees. Apply the specified translations explicitly.
    tr = Transformer.from_pipeline(
        "+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad "
        "+step +proj=cart +ellps=bessel +step +proj=helmert +x=-146.414 +y=507.337 +z=680.507 "
        "+step +inv +proj=cart +ellps=GRS80 "
        "+step +proj=tmerc +lat_0=26 +lon_0=127.5 +k=0.9999 +x_0=0 +y_0=0 +ellps=GRS80")
    x,y,_ = tr.transform(lon,lat,np.zeros_like(lon),errcheck=True)
    return np.column_stack((x,y))

class ParameterGrid:
    def __init__(self, path):
        numbers = np.loadtxt(path, skiprows=2)
        code = numbers[:,0].astype(np.int64)
        iy = code//1000000*80 + (code//1000%10)*10 + code//10%10
        ix = (code//10000%100)*80 + (code//100%10)*10 + code%10
        key = iy*KEY_STRIDE+ix
        order = key.argsort()
        self.keys = key[order]
        require(np.all(np.diff(self.keys)>0), "Duplicated grid node")
        self.shifts = numbers[order,1:3]
        self.lon, self.lat = (100+ix/80)[order], (iy/120)[order]
        self.tree = None

    def nearest(self, lon, lat):
        # The ECEF chord is a lower bound on surface distance. Refine candidates
        # until the closest possible unseen node cannot beat the geodesic minimum.
        if self.tree is None:
            self.tree = cKDTree(bessel_xyz(self.lon,self.lat))
        xyz = bessel_xyz(lon,lat)
        left = np.arange(len(lon))
        winners = np.empty(len(lon),dtype=int)
        distances = np.empty(len(lon))
        k = min(4,len(self.keys))
        while len(left):
            chord, idx = self.tree.query(xyz[left], k=k)
            point_lon = np.broadcast_to(lon[left,None],idx.shape)
            point_lat = np.broadcast_to(lat[left,None],idx.shape)
            _,_,length = BESSEL.inv(point_lon,point_lat,self.lon[idx],self.lat[idx])
            row = np.arange(len(left))
            best = length.argmin(axis=1)
            winners[left],distances[left] = idx[row,best],length[row,best]
            if k==len(self.keys):
                break
            left = left[chord[:,-1] <= distances[left]+1e-6]
            k = min(k*2,len(self.keys))
        return self.shifts[winners],distances

    def convert(self, lon, lat):
        lon,lat = np.asarray(lon,dtype=float),np.asarray(lat,dtype=float)
        px,py = (lon-100)*80,lat*120
        ix,iy = np.floor(px).astype(np.int64),np.floor(py).astype(np.int64)
        x,y = px-ix,py-iy
        base = iy*KEY_STRIDE+ix
        complete = np.ones(len(base),dtype=bool)
        offsets = np.zeros((len(base),2))
        for add,weight in [(0,(1-x)*(1-y)), (1,x*(1-y)), (KEY_STRIDE,(1-x)*y), (KEY_STRIDE+1,x*y)]:
            key = base+add
            pos = np.minimum(np.searchsorted(self.keys,key),len(self.keys)-1)
            complete &= self.keys[pos]==key
            offsets += self.shifts[pos]*weight[:,None]
        missing = ~complete
        distance = np.full(len(base),np.nan)
        if missing.any():
            offsets[missing],distance[missing] = self.nearest(lon[missing],lat[missing])
        return lon+offsets[:,1]/3600, lat+offsets[:,0]/3600, distance


