"""Measure edge growth on the full-resolution mesh under the game solver.
Unlike the generic joint limit poses in dinokit/audit.py, these transforms
come from the species' locomotion, resting and falling simulations.
"""
import json,argparse
import numpy as np
from scipy.sparse import coo_matrix
from trial_body import trial,dmesh
import run,measure

def lattice(mesh):
    p=mesh['P']
    tri=mesh['T']
    if 'materials' in mesh and len(mesh['materials'])>1:
        ext=[i for i,n in enumerate(mesh['materials']) if n in ("Body","Head","Rear","Horn")]
        if ext: tri=tri[np.isin(mesh['MAT'],ext)]
    edges=np.unique(np.sort(np.vstack((tri[:,[0,1]],tri[:,[1,2]],tri[:,[0,2]])),axis=1),axis=0)
    # Skin once per vertex for multiple frames in one sparse matrix product.
    weights=mesh["BW"]
    bi=mesh["BI"].astype(int)
    origin=np.array([b["pos"] for b in mesh["bones"]])
    v,t=np.where(weights>0)
    b=bi[v,t]
    rel=(p[v]-origin[b])*[100.,-100.,100.]
    data=(np.c_[rel,np.ones(len(rel))]*weights[v,t,None]).astype(np.float32)
    matrix=coo_matrix((data.ravel(),(np.repeat(v,4),(b[:,None]*4+np.arange(4)[None,:]).ravel())),shape=(len(p),4*len(origin))).tocsr()
    base=np.linalg.norm(p[edges[:,0]]-p[edges[:,1]],axis=1)*100
    return matrix,edges,base

def test(sp,checks,preview,rate,params):
    geom=trial(sp) if preview else measure.folder(sp)
    mesh=dmesh.load(str(geom/"body.dmesh"))
    W,edges,base=lattice(mesh)
    i,j=edges.T
    scenes=run.SC()
    result={}
    for key in checks:
        sc=scenes[key] if key in scenes else run.action_scenario(key[4:])
        d=run.run(sp,sc,"strain",params,trial_body=geom if preview else None)
        assert np.isfinite(d.X).all(),key
        rise=np.zeros(len(edges),np.float32)
        frames=np.unique(np.r_[np.arange(0,d.n,max(1,round(1./(rate*d.dt)))),d.n-1])
        peak=-1
        for seq in range(0,len(frames),5):
            idx=frames[seq:seq+5]
            mat=d.X[idx].transpose((1,3,0,2)).reshape((W.shape[1],-1))
            posed=(W@mat).reshape((W.shape[0],len(idx),3))
            dif=posed[i]-posed[j]
            delta=np.sqrt(np.einsum("ijk,ijk->ij",dif,dif))-base[:,None]
            best,f=np.unravel_index(delta.argmax(),delta.shape)
            if delta[best,f]>peak:
                peak=float(delta[best,f])
                time=float(idx[f]*d.dt)
            np.maximum(rise,delta.max(1),out=rise)
        e=int(rise.argmax())
        def influences(a):
            return {d.names[int(b)]:round(float(w),3) for b,w in zip(mesh["BI"][a],mesh["BW"][a]) if w>.01}
        result[key]=dict(peak_cm=round(peak,3),start_cm=round(float(base[e]),3),time=round(time,3),frames=len(frames),
            p999_cm=round(float(np.quantile(rise,.999)),3),over16cm=int((rise>16).sum()),
            where=mesh["P"][edges[e]].astype(float).round(3).tolist(),weights=[influences(v) for v in edges[e]])
        row=result[key]
        print(key,"frames",len(frames),"growth p99.9",row["p999_cm"],"cm / worst",row["peak_cm"],"cm at",row["time"],row["where"][0],"over16",row["over16cm"],flush=True)
    (run.W/"results"/(sp+("_trial" if preview else "")+"_strain.json")).write_text(json.dumps(result,indent=2))

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("sp")
    ap.add_argument("tests",nargs="*")
    ap.add_argument("--trial",action="store_true")
    ap.add_argument("--hz",type=float,default=5)
    ap.add_argument("--kv",default='{}')
    a=ap.parse_args()
    test(a.sp,a.tests or ['walk','run','getup','dieslope','dierun'],a.trial,a.hz,json.loads(a.kv))
