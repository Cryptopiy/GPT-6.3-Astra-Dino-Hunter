"""Reproduce the geometry of the autumn contest with solver output, centimetres.
No actor animation is baked. Compare the two independently weighted bodies.
"""
import math,json,sys,argparse
from pathlib import Path
import numpy as np
import run,measure,sheet
from trial_body import trial
sys.path.insert(0,str(run.ROOT/'Scripts/fp'))
import dmesh
from surface import Surface
name="pachycephalosaurus"

def sample(geom=None,side=1,*,full=False,action=None,cm=94.4,angle=59.,fps=60):
    sc=run.action_scenario('flank_butt')
    sc['script'][0]['side']=side
    sc['fps']=fps
    a=run.run(name,sc,'contact_spar',trial_motion=action,trial_body=geom)
    if full:
        m=dmesh.load(str((geom or measure.folder(name))/'body.dmesh'))
        a.P=m["P"]*[100,-100,100];a.T=m["T"].astype(int)[:,::-1];a.M=m["MAT"]
        a.BI=m["BI"].astype(int);a.BW=m["BW"].astype(float)
        a.R=a.P[:,None]-a.bp[a.BI]
    v=math.radians(angle)
    offset=np.array([cm*math.cos(v),side*cm*math.sin(v),0])
    # The second male approaches from opposite yaw with his own inside flank.
    result=[]
    times=list(np.arange(.20,1.52,.04 if not full else .06))
    for phase in times:
        k=int(round((.5+phase)/a.dt))
        x=a.skin(k)
        y=x*[-1.,-1.,1.]+offset
        i=np.flatnonzero(side*(y[:,1]-offset[1]*.5)<16.)
        if not len(i):continue
        g=Surface(x[a.T]).gap(y[i],limit=20.,verify=2)
        b=np.argmin(g[:,0]); d=g[b,0]
        worst=y[i[b]]
        result.append([round(phase,3),round(float(d),3),int(np.sum(g[:,0]<-.5)),*np.round(worst,2)])
    return np.array(result)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('--trial',action='store_true');p.add_argument('--full',action='store_true')
    p.add_argument('--side',type=int,default=1);p.add_argument('--cm',type=float,default=94.4)
    p.add_argument('--angle',type=float,default=59.)
    o=p.parse_args()
    t=sample(trial(name) if o.trial else None,o.side,full=o.full,cm=o.cm,angle=o.angle)
    print("phase, min clearance cm, depth > 5 mm count, xyz nearest vertex")
    print(t[t[:,1].argmin()])
    print("all gaps",t[:,1].tolist())
    np.savetxt(run.W/"results"/("contact_spar"+("_trial" if o.trial else "")+str(o.side)+".csv"),t,fmt="%.3f",delimiter=",")
