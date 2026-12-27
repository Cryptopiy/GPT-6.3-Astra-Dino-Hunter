"""Audit tail-club speed, timing, ground clearance and rigid distal bones in real poses."""
from pathlib import Path
import numpy as np
import run, measure, sheet, sys, json, argparse
from trial_body import trial

def test(preview=False,params=None,trace=False):
    sp="ankylosaurus"
    rig_dir=trial(sp) if preview else measure.folder(sp)
    sign=np.array([100.,-100.,100.])
    ref=np.array(json.loads((rig_dir/'rig.json').read_bytes())['markers']['club'])*sign
    results=[]
    for fps,slope,angle in [(60,0,0),(20,0,0),(90,0,0),(60,14,0),(60,-14,0),(60,16,90),(60,-16,90)]:
        sc=run.action_scenario("tail_swing")
        sc.update(dt=1./fps,ground={"type":"slope","dir":angle,"deg":slope})
        d=run.run(sp,sc,'club_qa',params,trial_body=rig_dir if preview else None)
        assert abs(d.dt-1./fps)<5.1e-7  # dump stores six decimals
        ix=d.names.index('tail_10')
        X=d.X[:,ix]
        pos=(X[:,:,:3]@(ref-d.bp[ix]))+X[:,:,3]
        vel=np.gradient(pos,axis=0)/d.dt/100.
        tt=np.arange(d.n)*d.dt-.5
        speed=np.linalg.norm(vel,axis=1)
        k=int(speed.argmax())
        # Distance between the channel of the swing and the player's centre
        # line as the knob crosses it. Action starts 0.5 s into the test.
        window=np.where((tt>.8)&(tt<1.6))[0]
        cross=window[np.argmin(np.abs(pos[window,1]))]
        err=np.abs(d.X[:,d.names.index('tail_06'):ix,:,:3]-X[:,None,:,:3]).max()
        v=d.P[d.P[:,0]<-323]-d.bp[ix]
        w=v@X[:,:,:3].transpose(0,2,1)+X[:,None,:,3]
        clearance=(w[:,:,2]-d.ground(w[:,:,0],w[:,:,1])).min(axis=1)
        result={"fps":fps,"slope":slope,"dir":angle,"peak_m_s":float(speed[k]),
                "peak_t":float(tt[k]),"strike_t":float(tt[cross]),"strike_m_s":float(speed[cross]),
                "strike_pos":np.round(pos[cross],1).tolist(),"min_clearance":float(clearance.min()),
                "rigid":float(err),"max_kink":float(max(sheet.metrics(d)["knee_kink_deg"]))}
        print(f"{fps}fps, {slope:+3}/{angle} deg, max {speed[k]:.1f}m/s @{tt[k]:.3f}, centre {speed[cross]:.1f}m/s @{tt[cross]:.3f} {result['strike_pos']}, above ground {clearance.min():.2f}, joint drift {err:.6f}, knees {result['max_kink']:.1f}")
        if trace and not results:
            for j in np.arange(30,min(d.n,180),6):
                print(round(float(tt[j]),2),pos[j].round(1),round(float(speed[j]),1))
        results.append(result)
    (run.W/"results"/("club_trial.json" if preview else "club.json")).write_text(json.dumps(results,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--trial",action="store_true")
    p.add_argument("--trace",action="store_true")
    p.add_argument("--kv",default="{}")
    a=p.parse_args()
    test(a.trial,json.loads(a.kv),a.trace)

