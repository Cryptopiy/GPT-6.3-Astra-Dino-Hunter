"""Articulation of a broad weight-bearing pad.
The distal bone stays fixed during stance, while the metatarsal inclines.
A heel connected directly to the metatarsal can describe a 15 cm arc below
the plane. Transfer its most distal influence to the sole over a soft gradient.
"""

import numpy as np
def distribute(P,W,bones,pads):
    names=[b["name"] for b in bones]
    result=W.copy()
    for hand,(a,b) in pads.items():
        parent,child=("hand","finger") if hand=="fore" else ("foot","toes")
        for side in ("_l","_r"):
            j=names.index(parent+side)
            k=names.index(child+side)
            h=np.clip((P[:,2]-a)/(b-a),0,1)
            w=(1-h*h*(3-2*h))*result[:,j]
            result[:,k]+=w
            result[:,j]-=w
    return result

def trial(mesh,pads):
    w=np.zeros((len(mesh["P"]),len(mesh["bones"])),np.float32)
    np.add.at(w,(np.arange(len(w))[:,None],mesh["BI"]),mesh["BW"])
    w=distribute(mesh["P"],w,mesh["bones"],pads)
    ix=np.argsort(-w,axis=1)[:,:8]; val=np.take_along_axis(w,ix,axis=1)
    val[val<.0005]=0
    val/=val.sum(axis=1,keepdims=True)
    mesh["BI"]=ix
    mesh["BW"]=val
