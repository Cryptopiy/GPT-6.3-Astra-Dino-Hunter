"""Check the real low skin against water and the reach of a lunging animal.
Usage: python Scripts/dinoanim/muzzle_test.py trex
"""
import sys,json,numpy as np
from pathlib import Path
import run,measure,sheet
import dmesh

def pos(d,sp,k='mouth',bone='head'):
    mk=json.loads((measure.folder(sp)/'rig.json').read_text())['markers']
    i=d.names.index(bone)
    offset=np.array(mk[k])*[100,-100,100]-d.bp[i]
    return np.matmul(d.X[:,i,:,:3],offset)+d.X[:,i,:,3]

def chin(d,sp,frames):
    m=dmesh.load(str(measure.folder(sp)/'body.dmesh'))
    bones=np.array(m['BI']);weights=np.array(m['BW']).astype(float)
    head=np.array([d.names.index(n) for n in ('jaw','head')])
    mask=np.isin(bones[np.arange(len(bones)),weights.argmax(1)],head)
    # Only the small supporting subset of the full mesh can be lowest.
    # Preserve seams with different weights.
    P=m['P'][mask]*[100,-100,100]
    f=np.arange(len(P))
    gn=np.radians(np.arange(-15.,94.,1.))
    dirs=np.vstack([np.column_stack((np.sin(gn),np.full(len(gn),s),-np.cos(gn))) for s in (-.35,-.1,0.,.1,.35)])
    ids=[]
    for b in head:
        r=f[np.isin(bones[mask],b).any(1)]
        if len(r):
            for chunk in np.array_split(dirs,10):
                ids.append(r[(P[r]@chunk.T).argmax(0)])
    ix=np.unique(np.concatenate(ids))
    joints=bones[mask][ix]; w=weights[mask][ix]
    R=P[ix,None]-d.bp[joints]
    out=[]
    for t in frames:
        A=d.X[t,joints]
        q=((np.einsum("nkij,nkj->nki", A[..., :3], R) + A[..., 3])*w[...,None]).sum(1)
        out.append(np.min(q[:,2]-d.ground(q[:,0],q[:,1])))
    return np.array(out)

def drink(sp,depth=.04,profile=None):
    sc=run.action_scenario('drink');sc['ground']['depth']=depth
    d=run.run(sp,sc,'live_drink',trial_motion=profile)
    ids=np.flatnonzero((np.arange(d.n)*d.dt>=3)&(np.arange(d.n)*d.dt<8))
    floor=chin(d,sp,ids);nose=pos(d,sp,'nostril')[ids,2]
    return {k:round(float(v),3) for k,v in dict(depth_cm=100*depth,chin_min_cm=floor.min(),chin_max_cm=floor.max(),nose_min_cm=nose.min(),wet=(floor<100*depth).mean()).items()}

def bite(sp,v=1.,profile=None,name='live_bite'):
    sc=dict(seconds=5.1,script=[dict(t=.2,max=v,urgency=1),dict(t=3,act='bite',time=.01,side=1)])
    d=run.run(sp,sc,name,trial_motion=profile)
    ts=np.arange(d.n)*d.dt;ids=np.flatnonzero((ts>=3)&(ts<=4.2))
    lips=pos(d,sp);jaws=pos(d,sp,bone='jaw')
    j=np.argmin(lips[ids,2]);i=ids[j]
    x0=d.X[round(3/d.dt),d.names.index("hips"),0,3]
    row=dict(velocity_cm_s=(lips[round(2.98/d.dt),0]-lips[round(2.68/d.dt),0])/.3,
         low_lip_cm=lips[i,2],low_jaw_cm=jaws[ids,2].min(),max_gape_cm=np.linalg.norm(lips[ids]-jaws[ids],axis=1).max(),
         delay_s=ts[i]-3,reach_m=(lips[i,0]-x0)/100,miss_cm=d.c['reachErr'][i],acc=sheet.metrics(d)['head_acc_max_m_s2'])
    return {k:round(float(v),3) for k,v in row.items()}
if __name__=='__main__':
    for sp in sys.argv[1:]:
        data={'shallow':drink(sp),'deep':drink(sp,.32)}
        if sp in ['trex','deinonychus']:data['strike']=bite(sp)
        print(sp,json.dumps(data),flush=True)
        (run.W/'results'/(sp+'_muzzle.json')).write_text(json.dumps(data,indent=2))

