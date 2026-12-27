"""Minimum height, in centimetres, of the exported LOD on flat-ground tests.
Example after DinoBodyTest -PoseFrames
    python Assets/dinokit/check_ground.py pachycephalosaurus Pachycephalosaurus04 lie:90:390:20
Frame ranges follow Python's start:stop:step indexing. Groups are assigned
by the largest influence on each vertex, including any attached geometry.
"""
import argparse
import importlib
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import csr_matrix

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"Assets"),str(ROOT/"Tools")]
from dinokit import check_pose, rig, species_name
import dmesh

PARTS = {
    "muzzle": ("jaw","head","tongue","tooth","beak"),
    "neck": ("neck","throat"),
    "arms": ("forearm","humerus","scapula","bulge_triceps","bulge_deltoid"),
    "palms": ("hand","finger","digit"),
    "legs": ("meta","shin","thigh","bulge_ham","bulge_thigh","bulge_calf"),
    "feet": ("foot","toe","claw"),
    "tail": ("tail","club"),
    "trunk": ("",),
}


def bind(v,i,w,n):
    # Precompute the linear part once. The result multiplies the z-row of
    # every skinning transform for a batch of frames, including translation.
    unit = np.column_stack((v,np.ones(len(v),np.float32)))
    row,k = np.where(w>0)
    idx = (4*i[row,k].astype(np.int32)[:,None]+np.arange(4,dtype=np.int32)).ravel()
    ptr = np.r_[0,np.cumsum(np.bincount(row,minlength=len(v))*4)].astype(np.int32)
    values = (unit[row]*w[row,k,None]).ravel()
    return csr_matrix((values,idx,ptr),shape=(len(v),4*n))


def sample(sp,folder,tests,age="",lod=0,summary=False):
    bones = rig.Skeleton(importlib.import_module("dinos."+sp+".rig").BONES).names
    path = ROOT/"Assets/build/dinos"/sp/f"SK_{species_name(sp)}{age}_LOD{lod}.dmesh"
    _,a = dmesh.load(path)
    v = (a["pos"] * np.array([.01,-.01,.01])).astype(np.float32)
    i,w = a["bone_idx"],a["bone_w"]
    groups = np.array([next(j for j,p in enumerate(PARTS.values()) if name.startswith(p)) for name in bones])
    labels = groups[i[np.arange(len(i)),np.argmax(w,1)]]
    masks = [np.flatnonzero(labels==j) for j in range(len(PARTS))]
    operator = bind(v,i,w,len(bones))
    print("action  frame   "+"".join(f"{p:>9}" for p in PARTS)+"   below -2cm")
    for test in tests:
        key,frames = test.split(":",1)
        data = check_pose.read(ROOT/"_scratch/motion"/folder,key,bones)
        if ":" in frames:
            idx = range(len(data))[slice(*[int(s) if s else None for s in frames.split(":")])]
        else:
            idx = [int(s) for s in frames.split(",")]
        floor = []
        below = []
        for off in range(0,len(idx),24):
            block = idx[off:off+24]
            G = np.stack([check_pose.transform(data[k]) for k in block])
            rhs = np.ascontiguousarray(G[:,:,2,:].reshape(len(block),-1).T)
            z = operator@rhs * 100
            assert np.isfinite(z).all()
            if off==0:
                slow = rig.skin(v,i,w,G[0])[:,2]*100
                assert np.max(np.abs(slow-z[:,0])) < .01
            floor.extend(np.stack([z[m].min(0) if len(m) else np.full(len(block),np.nan) for m in masks],1))
            below.extend(np.sum(z < -2,axis=0))
        def emit(k,lo,count):
            print(f"{key:8}{k:5}   "+"".join(f"{x:9.2f}" for x in lo)+f"{count:9}")
        if summary:
            emit("min",np.min(floor,0),max(below))
            print("  frames",len(idx),"minimum at",dict(zip(PARTS,(idx[j] for j in np.argmin(floor,0)))))
        else:
            for k,lo,count in zip(idx,floor,below):
                emit(k,lo,count)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sp",type=str.lower)
    cli.add_argument("folder")
    cli.add_argument("tests",nargs="+")
    cli.add_argument("--age",default="")
    cli.add_argument("--summary",action="store_true")
    cli.add_argument("--lod",type=int,choices=[0,1,2],default=0)
    sample(**vars(cli.parse_args()))
