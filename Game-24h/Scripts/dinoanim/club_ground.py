"""Minimum clearance of the tail knob, using the full weighted skin."""
import json,sys,numpy as np
import run,measure,sheet
from trial_body import trial,dmesh
from edge_strain import lattice
def main():
    sp='ankylosaurus'
    folder=measure.folder(sp)
    m=dmesh.load(str(folder/'body.dmesh'))
    W,edges,base=lattice(m)
    W=W[m['P'][:,0]<-3.23]
    result={}
    cases={k:run.SC()[k] for k in ('walk','run','up','down','across','hills')}
    for k in ('hunker','drink','tail_swing'):
        cases[k]=run.action_scenario(k)
    for deg in (14,19,23):
        for az in (135,180,225):
            sc=run.action_scenario("tail_swing")
            sc.update(ground={"type":"slope","dir":az,"deg":deg})
            cases["swing_%d_%d"%(deg,az)]=sc
    for name,sc in cases.items():
        d=run.run(sp,sc,"club_ground")
        clear=[]
        for start in range(0,d.n,32):
            a=d.X[start:start+32]
            posed=(W@a.transpose((1,3,0,2)).reshape((W.shape[1],-1))).reshape((W.shape[0],len(a),3))
            gap=posed[:,:,2]-d.ground(posed[:,:,0],posed[:,:,1])
            clear.extend(gap.min(0))
        result[name]=np.percentile(clear,[0,50,100]).round(2).tolist()
        print(name,*result[name])
    (run.W/"results"/"club_ground.json").write_text(json.dumps(result,indent=2))
if __name__=="__main__":main()
