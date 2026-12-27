"""Audit shape, skin and UVs before importing. Run on a test or the final mesh:
python Scripts/dinokit/audit.py parasaurolophus [--mesh game] [--poses step,graze]
"""
from pathlib import Path
import numpy as np
import sys,json,argparse
HERE=Path(__file__).absolute().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(HERE),str(HERE/"species"),str(ROOT/"Tools")]
import skin

def verify(species,src="parts",poses=()):
    work=ROOT/"Work/dinos"/species
    d=np.load(work/(src+".npz"))
    rig=json.load(open(ROOT/"Source_Assets/dinos"/species/"rig.json"))
    names=[b["name"] for b in rig["bones"]]
    spec=json.load(open(ROOT/"Content/Data/dinos"/(species+".json")))
    P,F,W=d["P"],d["T"],d["W"]
    result=dict(species=species,mesh=src,verts=len(P),faces=len(F),
        extent=np.round(np.ptp(P,axis=0),4).tolist(),
        weight_error=float(np.abs(1-W.sum(1)).max()),max_influences=int(np.max(np.count_nonzero(W,axis=1))),
        finite=bool(np.all(np.isfinite(P)) and np.all(np.isfinite(W))),feet={},poses={})
    assert result["weight_error"]<.0001 and result["finite"] and W.min()>=-.00001
    dist=lambda p: np.linalg.norm(p,axis=-1)
    sides=np.sign(P[:,1])
    tips=["toes"]+(["finger"] if spec["quadruped"] else [])
    feet=np.stack([next(b["pos"] for b in rig["bones"] if b["name"]==name+"_l") for name in tips])
    P2=P.copy();P2[:,1]=abs(P[:,1])
    choice=np.argmin(dist(P2[:,None,:]-feet[None,:,:]),axis=1)
    support=P[:,2]<np.min(P[:,2])+.02*spec["hip_m"]
    for i,tip in enumerate(tips):
        prefix=("foot","toes","shin","thigh","sickle") if i==0 else ("finger","hand","lowerarm","upperarm")
        for sign,suffix in [(1,"_l"),(-1,"_r")]:
            idx=support&(choice==i)&(sides==sign)
            cols=[j for j,n in enumerate(names) if n.startswith(prefix) and n.endswith(suffix)]
            leakage=np.maximum(0,1-W[idx][:,cols].sum(1))
            result["feet"][tip+suffix]=dict(n=int(idx.sum()),wrong_chain_max=float(leakage.max(initial=0)),
               wrong_chain_average=float(leakage.mean()) if len(leakage) else 0.,incorrect=int((leakage>.05).sum()))
    if "cuv" in d.files:
        uv=d["cuv"]
        a,b=uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
        area=a[:,0]*b[:,1]-a[:,1]*b[:,0]
        result["uv"]={str(sl):dict(faces=int(m.sum()),zero=int((np.abs(area[m])<1e-14).sum()),
            folded=int(np.sum(area[m]<0)),outside=int(np.sum(((uv[m]<-.0001)|(uv[m]>1.0001)).any(axis=(1,2)))),
            coverage=round(float(np.abs(area[m]).sum()*.5),5)) for sl in np.unique(d["slot"]) if (m:=d["slot"]==sl).any()}
    if poses:
        from posetest import poses as movement
        library=movement(rig)
        # Exclude artificial tongue/palate closures and the inner eye shell.
        tri=F[d["tag"]==0]
        edges=np.unique(np.sort(np.vstack((tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]])),axis=1),axis=0)
        a,b=edges.T
        base=dist(P[a]-P[b])
        label=[str(x) for x in d["names"]]
        for k in poses:
            Q,_,_=skin.pose(P,W,rig,library[k])
            delta=dist(Q[a]-Q[b])-base
            bad=np.argmax(delta)
            result["poses"][k]={"p999_mm":round(float(np.quantile(delta,.999)*1000),2),
             "max_mm":round(float(delta[bad]*1000),2),"long_edges":int((delta>.16).sum()),
             "where":np.round(P[a[bad]],3).tolist(),"parts":[label[d["L"][i]] for i in edges[bad]]}
    dest=work/("audit_"+src+".json")
    dest.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(dest.relative_to(ROOT),len(P),len(F),result["extent"])
    print("incorrect leg assignment",{k:v["incorrect"] for k,v in result["feet"].items()})
    for k,v in result["poses"].items():print(k,*v.values())
    if "uv" in result: print("uv",result["uv"])
    return result

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("species")
    ap.add_argument("--mesh",default="parts")
    ap.add_argument("--poses",default="")
    a=ap.parse_args()
    verify(a.species,a.mesh,[k for k in a.poses.split(",") if k])

