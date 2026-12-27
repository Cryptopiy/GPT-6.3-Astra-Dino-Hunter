"""Exercise the actual core source after measuring a new body. Never touch old benchmark outputs."""
import json,sys,os
from pathlib import Path
import numpy as np
import run,measure,sheet
ROOT=run.ROOT
def check(sp,scenes=None):
    if not scenes: scenes=['walk','run','up','down','across','water','act_drink','die','dieslope','sink']
    r={}; scenarios=run.SC()
    assert measure.folder(sp).is_relative_to(ROOT/'Source_Assets/dinos')
    folder=ROOT/'Work/anim/results'
    folder.mkdir(exist_ok=True,parents=True)
    for n in scenes:
        sc=scenarios[n] if n in scenarios else run.action_scenario(n[4:])
        # Give the body enough time to settle on inclined or wet terrain.
        # A slow collapse starts with up to 4.2 s of active muscle tone,
        # followed by up to 14 s of free settling.
        hits=[q["t"] for q in sc.get("script",[]) if "die" in q]
        if hits:
            delay=4.2 if any(q.get("mode")=="sink" for q in sc["script"]) else 0.
            sc=dict(sc,seconds=max(sc["seconds"],max(hits)+15+delay))
        d=run.run(sp,sc,'live_'+n)
        m=sheet.metrics(d)
        assert np.isfinite(d.X).all(),(sp,n,'NaNs')
        m['duration']=d.n*d.dt
        dead=d.c["dead"]>0
        if dead.any():
            pos=d.X[:,:,:,3]
            done=np.flatnonzero(d.c["dead"]>=2)
            m['settle_after_death_s']=float((done[0]-np.flatnonzero(dead)[0])*d.dt) if len(done) else None
            m['rest_cm_s']=float(np.max(np.linalg.norm(pos[-1]-pos[-min(d.n,1+round(.5/d.dt))],axis=1))/.5)
        r[n]=m
        print(sp,n,'slip',max(m['slip_cm']),'cm, depth',max(m['penetration_cm']),'cm, stretch',max(m['stretch_max']),'knee jerk',max(m['knee_kink_deg']),'rest',round(m.get('rest_cm_s',0),2),'settled',round(m.get('settle_after_death_s') or 0,2),flush=True)
    dest=folder/(sp+'.json')
    dest.write_text(json.dumps(r,indent=2,default=lambda v:v.item()))
    print(dest.relative_to(ROOT))
if __name__=='__main__':check(sys.argv[1],sys.argv[2:])

