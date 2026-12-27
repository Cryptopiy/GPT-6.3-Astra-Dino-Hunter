"""Survey uphill paths on the existing aspen ridge. Nothing is cleared."""
import json,sys,math
from pathlib import Path
import numpy as np
from scipy import ndimage,spatial
from types_ import T,NAMES
A=Path("Source_Assets/world"); H=np.load(A/"height.npy",mmap_mode="r")
def height(p):
    coords=(np.asarray(p).T+1512)/.75
    return ndimage.map_coordinates(H,coords,order=1,mode='nearest')
def cluster(f):
    a=np.load(A/"scatter"/(f+".npz"))
    t=a["type"];s=a["scale"]
    x,y,z=a["pos"].T
    r=np.array([T[k]['h'] for k in NAMES])[t]*s
    ok=(abs(x-850)<430)&(abs(y+50)<420)&(r>1.0 if f!='shrub' else r>1.4)
    return np.stack((x[ok],y[ok]),1)
def sites():
    thick=spatial.cKDTree(np.concatenate([cluster(f) for f in ('tree','rock','log','shrub')]))
    xx,yy=np.mgrid[650:1094:3,-330:180:3]
    p=np.stack((xx.ravel(),yy.ravel()),1)
    g=np.stack([(height(p+d)-height(p-d))/6 for d in np.eye(2)*3],1)
    a=np.linalg.norm(g,axis=1)
    flat=(a>.21)&(a<.425)
    z=height(p);ok=flat&(z>29)&(thick.query(p)[0]>4.85)
    if not ok.any():return
    fwd=g[ok]/a[ok,None];p=p[ok];z=z[ok];a=a[ok]
    rt=fwd[:,::-1]*[-1,1]
    obs=np.ones(len(p))*999; err=np.zeros(len(p))
    for u in (-4,-2,0,2,4,6,8):
        for v in (0,2,4,6,8,10,12,14):
            q=p+fwd*u+rt*v
            z1=height(q)
            obs=np.minimum(obs,thick.query(q)[0])
            err=np.maximum(err,abs(z1-z-u*a)*(1 if v<4 else .18))
    score=obs*.36-err*1.1 + np.minimum(.34,a)*2-abs(a-.335)*3
    for i in np.argsort(-score)[:6]:
        yaw=np.degrees(np.arctan2(fwd[i,1],fwd[i,0]))
        print('stage',list(map(float,p[i])),round(yaw,1),'height %.1f angle %.1fdeg obstruction %.2fm roughness %.2fm score %.2f'%(z[i],math.degrees(math.atan(a[i])),obs[i],err[i],score[i]))
if __name__=="__main__":sites()

