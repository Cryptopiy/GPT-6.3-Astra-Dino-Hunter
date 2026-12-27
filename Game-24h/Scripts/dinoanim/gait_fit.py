"""Repeatable local search for smooth hind-leg motion.
Scores real C++ solver poses. Does not change the supplied animal's settings.
"""
import contextlib, ctypes, json, os, sys
from pathlib import Path
import numpy as np
import run, sheet
root=run.ROOT

def load_test():
    from build import build
    rc, dll = build("main",dll=True)
    if rc:sys.exit(rc)
    d=ctypes.CDLL(str(dll))
    d.dino_run.argtypes=[ctypes.c_char_p]
    d.dino_run.restype=ctypes.c_int
    run.DLL[:]=[d]

def rate(sp,sc,p):
    d=run.run(sp,sc,"gait_fit",p)
    m=sheet.metrics(d)
    R = np.stack([l["knee"] for l in d.leg[:2]])
    a=np.abs(np.diff(R,2))
    peak=float(np.max(a)); tail=float(np.percentile(a,97)); vel=float(np.abs(np.diff(R)).max())
    jump=m["max_turn_deg_frame"][0]
    cost=peak*.34+tail+.50*jump+.2*vel+max(0.,max(m["stretch_max"])-.99)*900+max(0.,max(m["slip_cm"])-.75)*12
    cost+=max(0.,24-np.min(R))*.5+max(0.,np.max(R)-140)*.55
    return float(cost),[round(x,2) for x in (peak,tail,vel,jump,max(m["stretch_max"]),max(m["slip_cm"]),float(R.min()),float(R.max()))]

def fit(sp,n,scale):
    load_test()
    gen=np.random.default_rng(13431)
    names="tsw_run duty_min fold_run mt_flex mt_follow lift_run push toe_off droop stride_run".split()
    low=np.array([.26*scale,.125,31,1.05,.59,.131,11,26,26,.76])
    high=np.array([.335*scale,.23,68,2.7,.98,.238,35,54,46,1.06])
    warm=[np.array([.31*scale,.155,49,1.66,.86,.166,19,40,33,.88]),np.array([.283*scale,.145,49,1.61,.78,.149,20,37,35,.90])]
    scenes=run.SC()
    base=rate(sp,scenes["run"],{})
    print("Default",base,file=sys.stderr,flush=True)
    results=[]
    for i in range(n):
        if i<len(warm):x=warm[i]
        elif i<n*.33 or gen.random()<.14:x=gen.uniform(low,high)
        else:
            top=results[int(gen.random()**1.8*min(8,len(results)))][1]
            x=np.clip(top+(high-low)*gen.normal(0.,gen.uniform(.015,.23),len(names)),low,high)
        p=dict(zip(names,x.round(4).tolist()))
        val,s=rate(sp,scenes["run"],p)
        if not results or val<results[0][0]:
            print(i,round(val,2),s,p,file=sys.stderr,flush=True)
        results.append((val,x,p,s))
        results.sort(key=lambda j:j[0])
    tested=[]
    for val,x,p,s in results[:12]:
        walk=rate(sp,scenes["walk"],p)
        turn=rate(sp,scenes["across"],p)
        trot=rate(sp,{"seconds":8,"script":[{"t":.3,"max":.635,"urgency":.8}]},p)
        rating=val+.23*walk[0]+.2*turn[0]+.27*trot[0]
        tested.append(dict(rating=round(rating,3),params=p,run=s,walk=walk[1],across=turn[1],trot=trot[1]))
    tested.sort(key=lambda j:j['rating'])
    fn=root/'Work/anim/results'/(sp+'_gait_search.json')
    fn.write_text(json.dumps(dict(baseline=base,best=tested,trials=n),indent=2))
    print("Best",tested[0],file=sys.stderr,flush=True)
if __name__=="__main__":
    fit(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 158,float(sys.argv[3]) if len(sys.argv)>3 else 1.)

