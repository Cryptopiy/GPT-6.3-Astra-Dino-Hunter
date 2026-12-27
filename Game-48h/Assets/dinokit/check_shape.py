"""Check the closed sculpture against each orthographic reference before UVs."""
import sys
import importlib
import argparse
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT / "Assets"))
from dinokit import look, mesh, sheet_mask

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("species")
    parser.add_argument("--out", default="_scratch/review")
    parser.add_argument("--stage", default="base")
    parser.add_argument("--variant")
    args = parser.parse_args()
    species = args.species.lower()
    from dinokit.build import Job
    j = Job(species,args.variant or "adult")
    d = np.load(j.adult/f"{args.stage}.npz")
    v,t = d["v"],d["t"]
    refs = importlib.import_module(f"dinos.{species}.refs")
    model = importlib.import_module(f"dinos.{species}.sculpt")
    out = ROOT/args.out
    out.mkdir(exist_ok=True,parents=True)
    print("surface",mesh.check(v,t))
    print("bounds", *[q.round(3) for q in (v.min(0),v.max(0))])
    views = refs.VIEWS
    if args.variant:
        var = importlib.import_module(f"dinos.{species}.variants").VARIANTS[args.variant]
        v = j.shape(v)
        side = var["side"]
        views = {side["sheet"]:("side",side["scale"],side["origin"])}
        if "unit" in var:
            e = np.linalg.norm(v[t[:,0]]-v[t[:,1]],axis=1)
            print("variant",mesh.check(v,t), "worst edge", e.max().round(4), "m")
    for key,(cam,s,o) in views.items():
        ref = sheet_mask.load(ROOT/f"References/dinos/{species}/{key}.png")
        h,w = ref.shape[:2]
        picture, m = look.shade(v,t,cam,w,h,s,o,ss=1)
        overlay,score = look.overlay(ref, sheet_mask.mask(ref), picture, m)
        print(f"{key} overlap {score:.1%}")
        y,x = np.where(m)
        xl,xr = max(x.min()-60,0),min(x.max()+60,w)
        yt,yb = max(y.min()-60,0),min(y.max()+60,h)
        look.save(out/f"{species}_base_{key}.jpg",overlay[yt:yb,xl:xr])
    for name,cam,p,width in [("face",(52,5),model.EYE,model.EYE_R*25),("three",(38,4),None,None)]:
        m = look.camera(cam)
        if p is not None:
            if args.variant:
                p = j.shape(np.atleast_2d(p),False)[0]
                width *= var["unit"]
            s = width/1200
            xy = m@np.array(p)
            o = (600-xy[0]/s,390+xy[1]/s)
        else:
            s = None
        if args.variant:
            name = args.variant + "_" + name
        look.save(out/f"{species}_base_{name}.jpg",look.shade(v,t,m,1200,780,s,o,ss=2)[0])

if __name__=="__main__":
    main()
