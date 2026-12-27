"""Measure ground contact on a weighted mesh, beyond the IK marker.

Read completed fieldtest traces. Units in centimetres. The support
vertex can change while a foot rolls. Measure horizontal motion only
while the *same* piece of sole remains within a few mm of its lowest point.
Do not count swing, an impact after death, or a heel moving through the air.
"""
from pathlib import Path
import numpy as np
import sys,json
import run,measure,sheet
ROOT=run.ROOT
sys.path.insert(0,str(ROOT/"Tools"))
import dmesh

def sole_vertices(mesh,leg):
    names=np.array([b["name"] for b in mesh["bones"]])
    segment=("toes","foot") if leg<2 else ("finger","hand")
    track=[n+"_"+"lr"[leg%2] for n in segment]
    selected=np.isin(names[mesh["BI"]],track)
    attached=(mesh["BW"]*selected).sum(axis=1)>.55
    p=mesh["P"]
    threshold=np.percentile(p[attached,2],.1)
    height=max(.045,min(.255,np.ptp(p[:,0])*.028))
    m=attached&(p[:,2]<threshold+height)
    keep=np.where(m)[0]
    keep=keep[np.unique(np.round(p[keep],5),axis=0,return_index=True)[1]]
    # Sparse linear blend skinning. The bone-relative offsets are
    # transformed into engine coordinates before accumulating the rows.
    origin=np.array([b["pos"] for b in mesh["bones"]])
    w=np.zeros((len(keep),len(origin),4),np.float32)
    idx,j=np.where(mesh["BW"][keep]>.0001)
    bi=mesh["BI"][keep][idx,j]
    rel=(p[keep[idx]]-origin[bi])*[100.,-100.,100.]
    np.add.at(w,(idx,bi),np.c_[rel,np.ones(len(rel))]*mesh["BW"][keep][idx,j,None])
    return w

def metric(verts,d,leg):
    mask=(d.leg[leg]["st"]==0)&(d.c["dead"]==0)
    if not mask.any():return {"samples":0}
    used=np.flatnonzero(np.any(verts!=0,axis=(0,2)))
    a=verts[:,used].reshape(len(verts),-1)
    frames=d.X[mask][:,used].transpose(0,2,1,3)
    x,y,z=(frames.reshape(-1,len(used)*4)@a.T).reshape(len(frames),3,-1).transpose(1,0,2)
    height=z-d.ground(x,y)
    low=height.min(axis=1)
    contacts=height<low[:,None]+.32
    # When a toe first makes contact, start a new measurement at that vertex.
    # Hard cap the batch size to keep the matrix test small even on a long run.
    dt=np.diff(np.flatnonzero(mask))
    prev=(contacts[1:]&contacts[:-1])&(dt==1)[:,None]
    dv2=(np.diff(x,axis=0)**2+np.diff(y,axis=0)**2)
    speed=np.sqrt(dv2[prev])/d.dt
    shift=np.zeros_like(x[0]);maxshift=0.;q95=[]
    for i,c in enumerate(prev):
        shift=np.where(c,shift+np.sqrt(dv2[i]),0.)
        if c.any():
            maxshift=max(maxshift,float(shift.max()))
            q95.append(float(np.median(shift[c])))
    pct=lambda a,q:round(float(np.percentile(a,q)),3) if len(a) else 0.
    return dict(samples=int(mask.sum()),vertices=len(verts),min_cm=round(float(low.min()),3),
                supported_p50_cm=pct(low,50),supported_p95_cm=pct(low,95),max_cm=round(float(low.max()),3),
                planted_path_p95_cm=pct(q95,95),planted_path_max_cm=round(maxshift,3),
                planted_speed_p95_cm_s=pct(speed,95))

def main(sp,scenes=None):
    if not scenes:scenes=["walk","run","up","down","across","water"]
    fd=measure.folder(sp)
    assert fd.is_relative_to(ROOT/"Source_Assets/dinos")
    m=dmesh.load(str(fd/"body.dmesh"));out={};cache={}
    import os
    pads=os.environ.get("DINO_PAD_TRIAL")
    if pads:
        sys.path.insert(0,str(ROOT/"Scripts/dinokit"))
        from pads import trial
        trial(m,json.loads(pads))
    for sc in scenes:
        path=ROOT/"Work/anim/out"/f"{sp}_live_{sc}.pose"
        recorded=path.stat().st_mtime if path.exists() else json.loads(path.with_name("prior_trials.index.json").read_bytes())[path.name]["mtime"]/1.e9
        assert recorded>=(fd/"body.dmesh").stat().st_mtime-1., "Run fieldtest on the current mesh first"
        meta=json.loads(path.with_suffix(".json").read_bytes())
        d=sheet.Dump(path,ground=run.ground_fn(meta.get("ground")))
        row=[]
        for k in range(d.nl):
            if k not in cache:cache[k]=sole_vertices(m,k)
            row.append(metric(cache[k],d,k))
        out[sc]=row
        print(sc,"lowest / high95 / path95 / longest planted contact (cm)",[
           [r.get(k,0) for k in ("min_cm","supported_p95_cm","planted_path_p95_cm","planted_path_max_cm")] for r in row],flush=True)
    (ROOT/"Work/anim/results"/(sp+("_proposed_soles.json" if pads else "_soles.json"))).write_text(json.dumps(out,indent=2))
if __name__=="__main__":main(sys.argv[1],sys.argv[2:])

