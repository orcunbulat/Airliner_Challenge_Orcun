import sys; sys.path.insert(0,'systems')
import numpy as np
from aircraft import Aircraft
from catalog import Catalog
from engine import World, zone_union, H
from scipy.ndimage import label
ac=Aircraft(); cat=Catalog(ac); R={r['name']:r for r in cat.size()}
w=World(ac, log=lambda *a: None)
sp=R['ECS-L-FWD']; need=sp['dia']/2+9.5
Q=w.q[()]; c=w.centers(np.arange(w.N))
eff=np.minimum(Q['geom'], zone_union(ac, sp['zones'], c[:,0],c[:,1],c[:,2],Q['F'],Q['wle'],Q['wte']))
ok=eff>=need
grid=np.zeros(w.shape,bool); grid[tuple(w.ijk[ok].T)]=True
lab,n=label(grid, structure=np.ones((3,3,3)))
for nm,p in [('start',sp['waypoints'][0][1]+sp['waypoints'][0][2]*150),('end',sp['waypoints'][-1][1]+sp['waypoints'][-1][2]*200)]:
    ijk=np.rint((p-w.o)/H).astype(int)
    d=np.linalg.norm(c[ok]-p,axis=1); k=np.argmin(d); kk=w.ijk[np.nonzero(ok)[0][k]]
    print(nm, np.round(p), 'nearest ok', round(d[k]), 'label', lab[tuple(kk)])
# sizes of comps with labels
import collections
L=lab[grid]; cnt=collections.Counter(L.tolist()); print(cnt.most_common(6))
# per zone region counts in fwd svc
for zn in sp['zones']:
    v=zone_union(ac,[zn],c[:,0],c[:,1],c[:,2],Q['F'],Q['wle'],Q['wte'])
    m=(np.minimum(Q['geom'],v)>=need)
    print(zn, m.sum(), 'in x<6300 & y<0:', (m & (c[:,0]<6300)&(c[:,1]<0)).sum())
# riser: x-z occupancy at y<0 x 5400..6300
m=(np.minimum(Q['geom'],zone_union(ac,['RISER'],c[:,0],c[:,1],c[:,2],Q['F'],Q['wle'],Q['wte']))>=need)&(c[:,1]<0)&(c[:,0]<6400)
print('riser ok z values', np.unique(np.round(c[m,2])) , np.unique(np.round(c[m,0])))
