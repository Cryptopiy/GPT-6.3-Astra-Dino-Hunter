"""An interlocking dental arcade. Tooth profiles come from the side
and three-quarter open-mouth plates. Positions are given for one
side. Height and root depth are evaluated on the *actual* palate.
The crown is translucent honey towards its tip with a dark gum line.
"""
from pathlib import Path
import numpy as np
import cv2

def crowns(sp,g,rig):
    from scipy.interpolate import LinearNDInterpolator,NearestNDInterpolator
    bones={b["name"]:i for i,b in enumerate(rig["bones"])}
    # geometry of the two pocket surfaces from game.mouth in model space
    surface=g["P"][g["kind"]==1][:884].reshape(2,34*13,3)
    v=[]; indices=[]; attrs=[]; joints=[]; groups=[]
    n=int(getattr(sp,"TOOTH_SEGMENTS",12))
    theta=np.arange(n)*np.pi*2/n
    scale=np.array([.78,1.,.945,.764,.46,.201,.057])
    t=np.array([0.,.236,.369,.588,.813,.947,.995])
    grinding=getattr(sp,"TOOTH_PROFILE","")=="cheek"
    if grinding:
        # Blunt cheek crowns from the open jaw plate. The upper and lower
        # cutting faces meet to the side of the tongue, behind the beak.
        t=np.array([0.,.236,.474,.687,.838,.947,.996])
        scale=np.array([.717,.905,1.,.959,.83,.641,.294])
    for row,(name,sgn) in enumerate([("head",-1),("jaw",1)]):
        shell=surface[row]
        interp=LinearNDInterpolator(shell[:,:2],shell[:,2])
        other=NearestNDInterpolator(shell[:,:2],shell[:,2])
        profile=np.asarray(sp.DENTITION[name])
        for side in (-1,1):
            pairs=np.stack([sp.S(profile[:,0]),side*profile[:,1]],1)
            forward=np.gradient(pairs,axis=0)
            forward=forward/np.linalg.norm(forward,axis=1,keepdims=True)
            side_vec=forward[:,::-1]*[-1,1]
            for i,(xy,(px,y,r,length),a,b) in enumerate(zip(pairs,profile,forward,side_vec)):
                z=interp(xy[None])[0]
                if not np.isfinite(z): z=other(xy[None])[0]
                group=len(groups)
                total=length+1.57*r
                bend=.146*total*t**2.05
                drift=side*(.04*r*np.sin(3.21*i+.4)-.209*r*t)
                if grinding:
                    bend*=.15
                    drift=side*(.064*r*np.sin(i*3.48)+.09*r*t*(1 if row else -1))
                center=xy+np.stack([-bend,drift],1)
                ring=(np.outer(np.cos(theta),a)+np.outer(.76*np.sin(theta),b))[None]*scale[:,None,None]*r
                if grinding:
                    ring*=1+.042*np.cos(5*theta[None,:,None]+i*.47)
                ring+=center[:,None,:]
                Z=z+sgn*(total*t-1.57*r)
                P=np.concatenate([ring,np.broadcast_to(Z[:,None,None],(len(t),n,1))],axis=2).reshape(-1,3)
                # Both the worn cheek crown and the pointed crown end with a ring. Both
                # ends have a cap so a section never shows the backface.
                cap0=np.r_[center[0],Z[0]-sgn*.14*r]
                cap1=np.r_[center[-1],Z[-1]+sgn*.083*r]
                k=sum(len(s) for s in v)
                I=(np.arange(len(P))+k).reshape(len(t),n); J=np.roll(I,-1,axis=1)
                bot,top=k+len(P),k+len(P)+1
                P=np.vstack((P,cap0,cap1))
                v.append(P)
                faces=[]
                for l in range(len(t)-1):
                    for j in range(n):
                        p,q,r1,s=I[l,j],J[l,j],J[l+1,j],I[l+1,j]
                        faces.extend([[p,q,r1],[p,r1,s]])
                for j in range(n): faces.extend([[bot,J[0,j],I[0,j]],[top,I[-1,j],J[-1,j]]])
                f=np.asarray(faces)
                if sgn<0:f=f[:,::-1]
                indices.append(f)
                u=(f-k)%n/n
                h=np.r_[np.repeat(t,n)*.924+.045,.016,.987][f-k]
                east=(u.max(1)-u.min(1))>.5
                u[(u==0)&east[:,None]]=1.
                u[(f==bot)|(f==top)]=(u[-2*n:,1]+u[-2*n:,2])*.5
                if sgn<0:u=1.-u
                attrs.append(np.stack([.021+.958*u,h],2))
                joints.extend([bones[name]]*len(P))
                groups.append([name,side,i,k,len(P)])
    P,F=np.concatenate(v),np.concatenate(indices)
    return dict(P=P,T=F,cuv=np.concatenate(attrs),bone=np.asarray(joints),groups=groups)

def maps(sp,out,res=256):
    u,v=np.meshgrid(np.linspace(0,1,res),np.linspace(1,0,res))
    rg=np.random.default_rng(179)
    g=rg.random(res)*2-1
    w=u+.004*np.sin(3.4*v+3.*u)
    bands=.035*np.sin(w*69)+.018*np.sin(w*184)+.037*g[None,:]
    root=.63+.31*np.tanh(6.7*(v-.343))
    lum=root*(1+bands*(1.14-.74*v)+.023*rg.normal(size=u.shape))
    color=lum[...,None]*(np.array([.861,.749,.552])+v[...,None]*np.array([.056,.102,.164]))
    orm=np.stack([np.broadcast_to(.65+.31*v,u.shape),.326+.143*(1-v)+bands*.62,np.full_like(u,.5)],2)
    nx=np.gradient(bands,axis=1)*1.3
    normal=np.stack([nx,np.zeros_like(nx),np.sqrt(np.maximum(0,1-nx*nx))],2)*.5+.5
    for key,data in [("C",color),("N",normal),("ORM",orm)]:
        path=Path(out)/f"T_{sp.NAME}_Tooth_{key}.png"
        assert cv2.imwrite(str(path),np.round(np.clip(data[...,::-1],0,1)*255).astype(np.uint8))


def attach(sp,g,rig):
    d=crowns(sp,g,rig)
    P,F=d["P"],d["T"]
    W=np.zeros((len(P),len(rig["bones"])),np.float32)
    W[np.arange(len(P)),d["bone"]]=1.
    d["W"]=W
    return d

def inspect(name):
    import sys,json,importlib
    from collections import Counter
    root=Path(__file__).absolute().parents[2]
    sys.path[:0]=[str(root/"Scripts/fp"),str(root/"Scripts/dinokit/species")]
    from surface import Surface
    sp=importlib.import_module(name)
    rig=json.load(open(root/"Source_Assets/dinos"/name/"rig.json"))
    w=root/"Work/dinos"/name
    shell=np.load(w/"retopo.npz")
    s=Surface(shell["P"][shell["T"]]*1000)
    d=crowns(sp,np.load(w/"parts.npz"),rig)
    P,F=d["P"]*1000,d["T"]
    check=s.gap(P,limit=260.,verify=2)[:,0]
    print("Crown count and vertices",len(d["groups"]),len(P),"closed outer surface, largest signed gap mm",round(float(max(check)),3))
    for j,q,i,k,n in d["groups"]:
        m=check[k:k+n].max()
        if m>=-.5:print("lip",j,q,i,round(float(m),3))
    fj=d["bone"][F[:,0]]
    # Test every crown against its own and the opposing row, including
    # a real rotation of the lower jaw through the bite.
    jaw=next(i for i,v in enumerate(rig["bones"]) if v["name"]=="jaw")
    pivot=sp.P3(*sp.RIG["jaw"])*1000
    use=d["bone"]==jaw
    centres=(P[F].mean(axis=1))
    idx=np.arange(len(P))
    for name,q,i,k,n in d["groups"]:
        if q<0:continue
        row=fj==jaw if name=="jaw" else fj!=jaw
        mesh=F[row&((F[:,0]<k)|(F[:,0]>=k+n))]
        gap=Surface(P[mesh]).gap(P[k:k+n],limit=24,verify=2)[:,0].min()
        if gap<.5: print("adjacent",name,q,i,round(float(gap),3))
    fixed=Surface(P[F[fj!=jaw]])
    test=np.r_[P[use],centres[fj==jaw]]
    hits=Counter()
    low=np.inf
    angles=np.arange(0,40,.5)
    for angle in angles:
        c=np.cos(np.deg2rad(angle));sn=np.sin(np.deg2rad(angle))
        pt=(test-pivot)@np.array([[c,0,-sn],[0,1,0],[sn,0,c]])+pivot
        a=fixed.gap(pt,limit=30,verify=2)[:,0]
        low=min(low,a.min())
        if min(a)<0:
            for _,_,i,k,n in d["groups"]:
                if not use[k]:continue
                l=use[:k].sum()
                if min(a[l:l+n])<0:hits[i]+=1
    print("opposing rows minimum gap mm",round(float(low),3),"tested",len(angles),"angles","contacts",dict(hits))

if __name__=="__main__":
    import sys
    inspect(sys.argv[1])
