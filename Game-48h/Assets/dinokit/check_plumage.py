"""Preview alternate geometry without changing any source mesh.
python Assets/dinokit/check_plumage.py deinonychus tag side top head34 flank
"""
import sys
import importlib
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"Assets"))
from dinokit import look,rig,species_name

sp,tag = sys.argv[1:3]
out = ROOT/"_scratch/animals"/tag
assert out.resolve().is_relative_to((ROOT/"_scratch/animals").resolve())
out.mkdir(parents=True,exist_ok=True)
R = importlib.import_module("dinos."+sp+".refs")
B = importlib.import_module("dinos."+sp+".rig")
C = importlib.import_module("dinos."+sp+".plumage")
sk = rig.Skeleton(B.BONES)
a = look.Animal(ROOT/"Assets/build/dinos"/sp,species_name(sp))
n = int(a.t[a.mat<3].max())+1
m = int(a.t[a.mat<4].max())+1
skin = (a.v[:n],a.n[:n],a.uv[:n]*[1,-1]+[0,1],a.t[a.mat<3],a.mat[a.mat<3],a.idx[:n],a.w[:n])
parts = C.plumage(None,sk,skin,0)
t,mat = [a.t[a.mat<4]],[a.mat[a.mat<4]]
v,normal,tex,aux = [a.v[:m]],[a.n[:m]],[a.uv[:m]],[a.flow[:m]]
for p,b,uv,tri,slot,idx,w,attr in parts:
    t.append(tri+m)
    mat.append(np.full(len(tri),slot))
    v.append(p)
    normal.append(b)
    tex.append(uv*[1,-1]+[0,1])
    aux.append(attr)
    m += len(p)
a.t,a.mat,a.v,a.n,a.uv,a.flow = [np.concatenate(d) for d in (t,mat,v,normal,tex,aux)]
a.prepare_mask(ROOT,sp)
for name in sys.argv[3:]:
    if name in R.VIEWS:
        cam,s,o = R.VIEWS[name]
        im,_ = a.shot(cam,1672,942,s,o,ss=1.15)
    else:
        cam,p,w = R.CLOSE[name]
        im,_ = a.shot(cam,960,540,center=p,width=w,ss=1.2)
    look.save(out/(name+".jpg"),im)
