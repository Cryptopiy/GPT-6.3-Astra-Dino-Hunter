"""Fit stance width and joint flexion on level and inclined ground.
Numerical previews use the same C++ as the game. Results are proposals for review.
"""
import numpy as np,sys,json,argparse
from pathlib import Path
import run,measure,sheet
from trial_body import trial
from gait_fit import load_test

def search(sp,n,tag,tr=True,seed=421):
    load_test()
    mesh=trial(sp) if tr else None
    scenes=run.SC()
    checks=["across","run","walk","down"]
    def evaluate(parameters):
        out={}
        cost=0.
        for key in checks:
            sc=dict(scenes[key],seconds=5.1)
            d=run.run(sp,sc,"quadfit",parameters,trial_body=mesh)
            m=sheet.metrics(d)
            knee=np.stack([leg["knee"] for leg in d.leg[:4]])
            dknee=np.abs(np.diff(knee,axis=1))
            jitter=np.abs(np.diff(knee,n=2,axis=1))
            angle=max(m["knee_kink_deg"])
            turn=m["max_turn_deg_frame"][0]
            maxSpeed=float(dknee.max())
            high=float(np.percentile(jitter,98))
            stretch=max(m["stretch_max"])
            slip=max(m["slip_cm"])
            pen=max(m["penetration_cm"])
            pace=sum(e['type']==0 for e in d.events)/sc["seconds"]
            # Keep reserve extension on both axle pairs before reducing imperfections.
            cost+=(max(0.,stretch-.985)*531+max(0.,stretch-1)*1404+
                   max(0.,slip-.24)*2.8+max(0.,pen-.81)*2.65+
                   high*1.35+angle*.78+turn*.47+maxSpeed*.34+
                   max(0.,pace-(7.8 if key=='run' else 4.8))*3.08+
                   max(0.,19-knee.min())*.23+max(0.,knee.max()-117)*.14)
            out[key]=[round(v,3) for v in (stretch,slip,angle,turn,maxSpeed,high,pace)]
        return (round(cost,3),out)
    low=dict(slope_roll=.49,crouch_walk=.032,crouch_run=.058,scap_slide=.07,
             reach=.743,fmt_flex=.344,mt_flex=.44,mt_follow=.46,track_walk=.791,
             track_fore=.76,stride_k=1.84,stride_run=.747,lift_run=.076,
             fold_fore=17,fold_run=22,toe_off=15,roll=1.1,tsw_run=.219,tsw_walk=.334)
    high=dict(slope_roll=1.06,crouch_walk=.122,crouch_run=.169,scap_slide=.223,
              reach=1.028,fmt_flex=1.361,mt_flex=1.385,mt_follow=.926,track_walk=1.,
              track_fore=1.,stride_k=2.39,stride_run=.98,lift_run=.159,
              fold_fore=51,fold_run=56,toe_off=32,roll=3.2,tsw_run=.338,tsw_walk=.483)
    keys=list(low)
    lo=np.array(list(low.values()));hi=np.array(list(high.values()))
    gen=np.random.default_rng(seed)
    solutions=[]
    out=run.W/"results"/(tag+".json")
    orig=evaluate({})
    print("base",orig,flush=True)
    for i in range(n):
        if i==0: v=(lo+hi)*.5
        elif i<n*.26 or gen.random()<.1: v=gen.uniform(lo,hi)
        else:
            top=solutions[int(gen.random()**1.65*min(11,len(solutions)))][1]
            v=np.clip(top+(hi-lo)*gen.normal(0.,gen.uniform(.018,.244),len(lo)),lo,hi)
        opt=dict(zip(keys,v.round(4).tolist()))
        val,res=evaluate(opt)
        if not solutions or val<solutions[0][0]:
            print(i,val,res,flush=True)
            out.write_text(json.dumps(dict(params=opt,score=val,data=res,base=orig),indent=2))
        solutions.append((val,v))
        solutions.sort(key=lambda t:t[0])
    print("finished",out)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("sp");p.add_argument("tag")
    p.add_argument("--rounds",type=int,default=173)
    p.add_argument("--final",action="store_true")
    a=p.parse_args()
    search(a.sp,a.rounds,a.tag,not a.final)

