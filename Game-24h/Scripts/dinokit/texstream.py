"""High to game bake. Scan visible UV samples in bounded batches.
Only the position and smooth normal buffers are projected at full length.
No full-resolution arrays of neighbour faces or inverse matrices.
"""
import numpy as np
from pathlib import Path
import cv2, time

def maps(sp,w,out,name,n,G,g,hi,cam,gain,tree):
    import raster as R, project as PJ, torch, bake
    t=time.perf_counter()
    pos,nor,uv,tg,sg,tri,_=G
    F=tri[g["slot"]==bake.SL.index(name)]
    q=np.stack([uv[:,0]*n,(1-uv[:,1])*n,np.zeros(len(uv))],1)
    ids,bc,_=R.raster(q,F,n,n,chunk=2_400_000)
    mask=(ids>=0).cpu().numpy()
    ids=ids.cpu().numpy()[mask].astype(np.int32)
    bc=bc.cpu().numpy()[mask]
    count=len(ids)
    torch.cuda.empty_cache()
    print(name,n,count,"samples",flush=True)
    split=np.concatenate((pos,nor,tg,sg.reshape(-1,1)),axis=1).astype(np.float32)
    def row(slice_):
        b=bc[slice_]; p=F[ids[slice_]]
        return (split[p[:,0]]*b[:,:1]+split[p[:,1]]*b[:,1:2]+split[p[:,2]]*b[:,2:3])
    def normalise(x):
        return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1.e-10)
    # First six channels are needed for projections. Other channels can use half precision.
    points=np.empty((count,3),np.float32)
    guides=np.empty_like(points)
    extra=np.empty((count,hi.shape[1]-6),np.float16)
    def blocks(size=310000):
        for j in range(0,count,size): yield slice(j,min(j+size,count))
    for k in blocks():
        a=row(k)
        dist,idx=tree.query(np.c_[a[:,:3],normalise(a[:,3:6])*.02],k=4,workers=4)
        wt=1/np.maximum(dist,5e-4)**2
        wt=(wt/wt.sum(1,keepdims=True)).astype(np.float32)
        h=sum(hi[idx[:,i]]*wt[:,i:i+1] for i in range(4))
        points[k]=h[:,:3]; guides[k]=normalise(h[:,3:6])
        extra[k]=np.clip(h[:,6:],-65504,65504)
    print("  surface lookup",round(time.perf_counter()-t,1),flush=True)
    sample=None
    if name=="Head" and hasattr(sp,"orbit_registration"):
        sample=points.copy()
        for k in blocks():sample[k]=sp.orbit_registration(points[k],row(k)[:,:3])
        sample=torch.from_numpy(sample)
    color,conf,delta=PJ.project(cam,torch.from_numpy(points),torch.from_numpy(guides),gain,chunk=550000,sample_points=sample)
    del sample
    color,conf,delta=color.numpy(),conf.numpy(),delta.numpy()
    del guides
    print("  projected",round(time.perf_counter()-t,1),flush=True)
    col=np.empty((count,3),np.uint8)
    nt=np.empty_like(col); orm=np.empty_like(col); height=np.empty(count,np.uint16)
    rh=np.array(sp.ROUGH,np.float32)
    luma=np.array([.3,.59,.11],np.float32)
    for k in blocks():
        a=row(k); p=a[:,:3]; nom=normalise(a[:,3:6]); tan=a[:,6:9]
        h=extra[k].astype(np.float32)
        hn,ao,ao2,cu,fb,lo,hard=h[:,:3],h[:,3],h[:,4],h[:,5],h[:,6:9],h[:,9:12],h[:,12:17]
        mix=np.clip((conf[k]-.008)/.03,0,1)[:,None]
        al=color[k]*mix+fb*(1-mix)
        nw=normalise(normalise(hn)+delta[k]*mix*getattr(sp,'FINE_GAIN',1.))
        cav=np.clip(1-ao2,0,1)
        al=np.clip(al*(1+sp.DELIGHT*cav)[:,None],0,1)
        # Re-orthogonalise interpolated normals & tangents before projection.
        tan=normalise(tan-nom*(tan*nom).sum(1,keepdims=True))
        bit=np.cross(nom,tan)*np.sign(a[:,9:])
        xy=normalise(np.stack([(nw*tan).sum(1),(nw*bit).sum(1),np.maximum((nw*nom).sum(1),.02)],1))
        detail=np.clip(al@luma/np.maximum(lo@luma,.01)-1,-1,1)
        cu_=np.clip(cu/60,-1,1)
        ro=.74+.07*cu_+.06*detail-.10*cav
        hard=np.clip(hard,0,1)
        ro=np.clip(ro*(1-hard.sum(1).clip(0,1))+(hard*(rh[None]+.10*detail[:,None])).sum(1),.12,.98)
        ao=np.clip(ao,0,1)**.9*(1-.35*np.clip(-cu_,0,1))
        hb=np.clip(.5+((points[k]-p)*nom).sum(1)/.03,0,1)
        col[k]=(bake.srgb(al)*255+.5).astype(np.uint8)
        nt[k]=np.clip(xy*127.5+128,0,255).astype(np.uint8)
        orm[k]=(np.stack((ao,ro,hb),1)*255+.5).astype(np.uint8)
        height[k]=(hb*65535+.5).astype(np.uint16)
    coverage=float((conf>.01).mean())
    del points,extra,ids,bc,color,conf,delta
    _,lab=cv2.distanceTransformWithLabels((~mask).astype(np.uint8),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    lookup=np.zeros(lab.max()+1,np.int32); lookup[lab[mask]]=np.arange(count,dtype=np.int32)
    idx=lookup[lab]
    for suffix,data in (("C",col),("N",nt),("ORM",orm),("H",height)):
        f=Path(out)/f"T_{sp.NAME}_{name}_{suffix}.png"
        picture=data[idx]
        if data.ndim>1:picture=picture[...,::-1]
        temp=f.with_suffix(".partial.png")
        if not cv2.imwrite(str(temp),picture,[cv2.IMWRITE_PNG_COMPRESSION,3]):raise RuntimeError(f)
        temp.replace(f)
    print(" ",name,"done",f"seen {coverage:.3f}",round(time.perf_counter()-t,1),"s",flush=True)

def pack(points,detail,smooth,vd,hard):
    return np.column_stack((points,smooth,detail,vd["ao"],vd["ao2"],vd["cu"],vd["al"],vd["lo"],hard)).astype(np.float32)

