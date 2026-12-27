"""Evaluate skinned support and adduction on the settling body, in hip coordinates."""
import sys,json,cv2,os,argparse
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
import run,measure,sheet
from trial_body import trial

def test(sp,tag,preview=False,kv=None):
    rows=[];report=[]
    geom=trial(sp) if preview else None
    for angle,slope,side in [(0,0,1),(0,21,1),(0,14,-1),(90,19,-1),(90,-19,1),(180,16,1)]:
        sc={"seconds":6.2,"dt":1./60,"ground":{"type":"slope","dir":angle,"deg":slope},"script":[{"t":.5,"die":[0,side]}]}
        d=run.run(sp,sc,"fall_fit",kv,trial_body=geom)
        data=[angle,slope,side]
        k=d.n-1
        H=d.X[k,d.names.index("hips")]
        ix=[d.names.index(n+lr) for lr in ("_l","_r") for n in ("thigh","shin","foot","toes")]
        V=d.X[k,ix,:,:3];P=(d.X[k,ix,:,3]-H[:,3])@H[:,:3]
        a=Rotation.from_matrix(H[:,:3].T@V[[0,4]]).as_rotvec(degrees=True)
        a[:,0]*=[-1,1]
        data.extend(np.round(a.ravel()).astype(int).tolist())
        data.extend(np.round(P[[1,2,3,5,6,7],1]).astype(int).tolist())
        diff=d.skin(k)
        dz=diff[:,2]-d.ground(diff[:,0],diff[:,1])
        data.append(round(float(dz.min()),1))
        report.append(data)
        c=d.skin(k);ctr=(np.percentile(c,2,axis=0)+np.percentile(c,98,axis=0))/2
        kw=dict(size=(373,218),center=ctr,zoom=1.018)
        rows.append(np.hstack([sheet.render(d,k,view=v,**kw) for v in ['side','top','qb']]))
        print(*data)
    folder=run.W/"results"
    (folder/(tag+".json")).write_text(json.dumps(report))
    cv2.imwrite(str(folder/(tag+".jpg")),np.vstack(rows))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("sp");p.add_argument("tag");p.add_argument("--trial",action="store_true");p.add_argument("--kv",default='{}')
    a=p.parse_args()
    test(a.sp,a.tag,a.trial,json.loads(a.kv))

