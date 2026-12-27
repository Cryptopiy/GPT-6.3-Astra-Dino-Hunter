"""Regress post-impact support of the detailed skinned mesh against sloped ground."""
import argparse,json
import numpy as np
from trial_body import trial,dmesh
from edge_strain import lattice
import run,measure

BASIC=[(0,0,1),(0,21,1),(0,14,-1),(90,19,-1),(90,-19,1),(180,16,1)]

def test(sp,grid,preview,fps,seconds):
    root=trial(sp) if preview else measure.folder(sp)
    m=dmesh.load(str(root/"body.dmesh"))
    W,edges,base=lattice(m)
    where=np.unique(edges.ravel())
    W=W[where]
    report=[]
    for angle,slope,side in (BASIC if not grid else
            BASIC+[(32,19,-1)]+[(a,s,c) for a in range(0,360,45) for s in (11,21) for c in (-1,1) if (a,s,c) not in BASIC]):
        sc={"seconds":seconds,"dt":1./fps,"ground":{"type":"slope","dir":angle,"deg":slope},"script":[{"t":.5,"die":[0,side]}]}
        d=run.run(sp,sc,"fall_grid",trial_body=root if preview else None)
        assert np.isfinite(d.X).all() and abs(d.dt-1./fps)<5.1e-7
        def skin(frame):return W@d.X[frame].transpose(0,2,1).reshape(-1,3)
        p=skin(-1)
        dz=p[:,2]-d.ground(p[:,0],p[:,1])
        ix=where[dz.argmin()]
        shift=np.linalg.norm(p-skin(-1-round(.3*fps)),axis=1)
        q=np.round(np.percentile(dz,[0,.1,1]),2)
        report.append(dict(az=angle,grade=slope,side=side,q_cm=q.tolist(),below2cm=int((dz<-2).sum()),p=m["P"][ix].astype(float).round(3).tolist(),
            owner=d.names[int(m["BI"][ix,m["BW"][ix].argmax()])],drift_cm=float(shift.max())))
    path=run.W/"results"/(sp+("_trial" if preview else "")+"_grid"+str(fps)+("_settled" if seconds>15 else "")+".json")
    path.write_text(json.dumps(report,indent=2))
    print(len(report),"scenarios at",fps,"fps. Depth at worst vertex cm 50/95/100%",np.percentile([-r["q_cm"][0] for r in report],[50,95,100]).round(2),
        "drift",round(max(r["drift_cm"] for r in report),2))
    for r in sorted(report,key=lambda r:r["q_cm"][0])[:5]:
        print(*(r[k] for k in ("az","grade","side","q_cm","below2cm","owner","p")))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("sp")
    p.add_argument("--all",action="store_true")
    p.add_argument("--trial",action="store_true")
    p.add_argument("--fps",type=int,default=60)
    p.add_argument("--seconds",type=float,default=8.4)
    a=p.parse_args()
    test(a.sp,a.all,a.trial,a.fps,a.seconds)
