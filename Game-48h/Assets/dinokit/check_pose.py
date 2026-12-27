"""Measure skin distortion with actual Unreal animation transforms.

python Assets/dinokit/check_pose.py deinonychus Deinonychus05 threat:100 run:241
Use -PoseFrames in DinoBodyTest. --base recomputes weights on a new sculpt
before its UV layout and texture baking. --out keeps diagnostic renders under
_scratch/animals. No model or game file is modified.
"""
import argparse
import importlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"Assets"))
from dinokit import mesh as M, look, rig


def read(dump,action,names):
    order = json.loads((dump/"rig.json").read_text(encoding="utf-8-sig"))["names"]
    n = len(order)
    a = np.fromfile(dump/(action+".skin"),"<f4").reshape(-1,n,7)
    if not np.all(np.isfinite(a)) or np.max(np.abs(np.linalg.norm(a[...,:4],axis=-1)-1))>.0005:
        raise ValueError(f"{action} transforms invalid")
    return a[:,[order.index(name) for name in names]]


def transform(frame):
    r = Rotation.from_quat(frame[:,:4]).as_matrix()
    g = np.empty((len(frame),3,4),np.float32)
    g[:,:,:3] = r * rig.F[None,None,:] * rig.F[None,:,None]
    g[:,:,3] = frame[:,4:]*.01*rig.F
    return g


def audit(sp,folder,tests,out=None,base=False,view=(32.,5.),details=4):
    R = importlib.import_module("dinos."+sp+".rig")
    S = importlib.import_module("dinos."+sp+".sculpt")
    sk = rig.Skeleton(R.BONES)
    work = ROOT/"Assets/build/dinos"/sp/"work/adult"
    stage = "base" if base else "final"
    with np.load(work/(stage+".npz")) as f:
        v,t = f["v"],f["t"]
        if base:
            tr = S.build()
            W,meta = R.weights(tr,sk,v)
            W = R.relax(tr,sk,v,t,M.adjacency(len(v),t),W,meta["rigid"])
            i,w = rig.limit(W,8)
        else:
            i,w = f["idx"],f["w"]
    if base and not tests:
        from dinokit.export import save_mesh
        dest = ROOT/"_scratch/motion"/folder
        assert dest.resolve().is_relative_to((ROOT/"_scratch/motion").resolve())
        dest.mkdir(parents=True,exist_ok=True)
        save_mesh(dest/"bind.dmesh",sk,v,M.vertex_normals(v,t),np.zeros((len(v),2)),
                  t,np.zeros(len(t)),["skin"],i,w)
        print(dest/"bind.dmesh",len(sk.names),"bones")
        return
    e = np.sort(np.vstack([t[:,[0,1]],t[:,[0,2]],t[:,[1,2]]]),1).astype(np.int64)
    key = np.unique(e[:,0]*len(v)+e[:,1])
    a,b = key//len(v), key%len(v)
    length = lambda x:np.linalg.norm(x[a]-x[b],axis=1)
    orig = length(v)
    dump = ROOT/"_scratch/motion"/folder
    if out:
        dest = ROOT/"_scratch/animals"/out
        assert dest.resolve().is_relative_to((ROOT/"_scratch/animals").resolve())
        dest.mkdir(parents=True,exist_ok=True)
    for item in tests:
        action,ids = item.split(":")
        data = read(dump,action,sk.names)
        for k in map(int,ids.split(",")):
            G = transform(data[k])
            posed = rig.skin(v,i,w,G)
            new = length(posed)
            ratio = new/np.maximum(orig,.001)
            delta = (new-orig)*100
            print(f"{action}:{k} length gain cm 99.9% {np.percentile(delta,99.9):.2f}, "
                  f"max {delta.max():.2f}, stretched >3x {sum(ratio>3)}, >5cm {sum(delta>5)}")
            for it in np.argsort(delta)[-1:-1-details:-1]:
                j,h = a[it],b[it]
                pos = .5*(v[j]+v[h])
                pix = [float(x) for x in S.D.pixels(pos)] if hasattr(S,"D") else []
                def influences(idx):
                    return " ".join(f"{sk.names[bone]} {weight:.2f}" for bone,weight in zip(i[idx],w[idx]) if weight>.13)
                print("  +%.1f cm"%delta[it],np.round(pix,1),"side %.1f cm"%(pos[1]*100),
                      influences(j),"|",influences(h))
            if out:
                distortion = np.zeros(len(v),np.float32)
                np.maximum.at(distortion,a,ratio)
                np.maximum.at(distortion,b,ratio)
                u = np.clip((distortion-1.6)/2,0.,1.)
                col = .59+(np.array([.41,-.49,-.53])*u[:,None])
                im = look.shade(posed,t,view,1280,720,color=col,ss=1)[0]
                look.save(dest/(action+str(k)+".jpg"),im)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("species")
    p.add_argument("folder")
    p.add_argument("tests",nargs="*")
    p.add_argument("--out")
    p.add_argument("--base",action="store_true")
    p.add_argument("--view",nargs=2,type=float,default=(32.,5.))
    p.add_argument("--details",type=int,default=3)
    a = p.parse_args()
    audit(a.species.lower(),a.folder,a.tests,a.out,a.base,a.view,a.details)
