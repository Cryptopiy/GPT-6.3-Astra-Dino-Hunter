"""Temporary skinned body for evaluating motion during multi-view texturing.
No game data is replaced by the trial rig or the untextured mesh.
"""
from pathlib import Path
import numpy as np
import run, measure, sys, json, shutil
sys.path.insert(0,str(run.ROOT/'Tools'))
import dmesh

def trial(sp):
    p=run.ROOT/"Work/dinos"/sp
    d=p/"trial"
    d.mkdir(exist_ok=True)
    r=run.ROOT/"Source_Assets/dinos"/sp/"rig.json"
    kit=run.ROOT/"Scripts/dinokit"
    artist=kit/"species"/(sp+".py")
    sys.path[:0]=[str(kit),str(artist.parent)]
    f=d/"body.dmesh"
    if f.exists() and (d/'rig.json').exists() and f.stat().st_mtime>max(r.stat().st_mtime,(p/"parts.npz").stat().st_mtime,Path(measure.__file__).stat().st_mtime,
        Path(__file__).stat().st_mtime,artist.stat().st_mtime):
        return d
    shutil.copy2(r,d/"rig.json")
    rig=json.loads(r.read_bytes())
    g=np.load(p/"parts.npz")
    w=g['W']
    # Use the same weight transfer as bake.py. A stance comparison on the
    # raw retopology misses the final separation of sole and metatarsal.
    import pads, importlib
    pg=getattr(importlib.import_module(sp),"PADS",{})
    if pg:
        w=pads.distribute(g['P'],w,rig["bones"],pg)
    bi=np.argsort(-w,axis=1)[:,:8]
    bw=np.take_along_axis(w,bi,axis=1)
    bw/=bw.sum(axis=1,keepdims=True)
    dmesh.save(str(f),g['P'],g['T'],bones=rig["bones"],BI=bi,BW=bw,name="Study_"+sp)
    measure.main(sp,d,d/(sp+"_rig.json"))
    return d

if __name__=="__main__":
    print(trial(sys.argv[1]))
