"""Sample existing slopes for an offscreen camera. No placement edits."""
import numpy as np
from scipy import spatial
from slope_stage import A,H,height,cluster
import json
from pathlib import Path
M=np.load(A/"maps.npz"); L=np.load(A/"layers.npy",mmap_mode="r")
trees=np.load(A/"scatter"/"tree.npz")
asp=spatial.cKDTree(trees["pos"][np.isin(trees["type"],[13,14,15,16]),:2])
thick=spatial.cKDTree(np.concatenate([cluster(f) for f in ('tree','rock','log','shrub')]))
xx,yy=np.mgrid[570:1160:2,-410:348:2]
p=np.stack((xx.ravel(),yy.ravel()),1)
g=np.stack([(height(p+d)-height(p-d))/6 for d in np.eye(2)*3],1)
a=np.linalg.norm(g,axis=1); z=height(p)
ij=np.rint((p+1512)/1.5).T.astype(int)
texture=L[3,ij[0]*2,ij[1]*2].astype(float)/255.
ok=(a>.115)&(a<.337)&(z>30)&(thick.query(p)[0]>3.6)&(texture>.18)&(M["z_aspen"][tuple(ij)]>.5)
fwd=g[ok]/a[ok,None];p=p[ok];z=z[ok];a=a[ok];ij=ij[:,ok];texture=texture[ok]
rt=fwd[:,::-1]*[-1,1]
results=[]
for side in [-1,1]:
    obs=np.ones(len(p))*999; err=np.zeros(len(p))
    for u in (-2,0,2,4,6,8):
        for v in (0,1.8,3.8,5.8):
            q=p+fwd*u+rt*v*side
            z1=height(q)
            obs=np.minimum(obs,thick.query(q)[0])
            err=np.maximum(err,abs(z1-z-u*a)*(1 if v<2 else .25))
    bg=p-rt*side*15
    asp_n=asp.query_ball_point(bg,13,return_length=True)
    view=height(p-rt*side*42)-z
    score=np.minimum(obs,3.)*.52-err*1.6+np.minimum(a,.22)*1.6+texture*.84+np.minimum(asp_n,17)*.085-.10*np.clip(view,-5,5)
    score-=np.maximum(1.7-obs,0)*.8
    for i in np.argsort(-score)[:280]:
        yaw=np.degrees(np.arctan2(fwd[i,1],fwd[i,0]))
        cam=p[i]+rt[i]*side*5.6+fwd[i]*1.3
        v0=p[i]-cam
        pit=np.degrees(np.arctan2(z[i]-height(cam[None])[0]-.23,np.linalg.norm(v0)))
        results.append((round(score[i],3),[int(p[i][0]),int(p[i][1]),round(float(yaw),1)],side,round(obs[i],1),int(asp_n[i]),round(float(np.degrees(np.arctan(a[i]))),1), [round(float(cam[0]),2),round(float(cam[1]),2),125,round(float(pit),2),round(float(np.degrees(np.arctan2(v0[1],v0[0]))),1),57]))
chosen=[]
for r in sorted(results,reverse=True):
    if all(np.linalg.norm(np.subtract(r[1][:2],b[1][:2]))>26 for b in chosen):
        chosen.append(r)
        if len(chosen)>=18:break
for i,r in enumerate(chosen): print(i,r[1],r[2],*map(float,r[3:6]))
Path("Work/shots/aspen_options.json").write_text(json.dumps(chosen))

