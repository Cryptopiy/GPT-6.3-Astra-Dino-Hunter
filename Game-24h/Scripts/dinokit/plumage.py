"""Assemble the Astra specimen sheets into a texture atlas and curved,
bone-weighted pennaceous feathers. Everything here uses local model space
and the actual skin. No view-facing sprites or grass above the shoulders.

    python Scripts/dinokit/plumage.py deinonychus --stage atlas
    python Scripts/dinokit/plumage.py deinonychus --stage preview
"""
import sys,os,importlib,json
from pathlib import Path
import cv2,numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree
ROOT=Path(__file__).absolute().parents[2]
sys.path[:0]=[str(ROOT/"Scripts/dinokit/species"),str(ROOT/"Tools")]
SIZE=2048
EPS=1e-8

def smooth(a,b,v):
    u=np.clip((v-a)/(b-a),0,1)
    return u*u*(3-2*u)

def unit(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),EPS)

def rgb8(v):
    return np.round(np.clip(v,0,1)*255.).astype('uint8')

def specimens(src,number):
    """Split at empty vertical intervals. A white studio backdrop means
    coverage can be inferred from colour and the position in the vane."""
    im=cv2.imread(str(src),cv2.IMREAD_COLOR)[...,::-1]
    strength=255-im.min(2).astype(float)
    hist=(strength>31).mean(axis=0)
    pairs=np.where(np.diff(np.r_[False,hist>.04,False]))[0].reshape(-1,2)
    pairs=pairs[pairs[:,1]-pairs[:,0]>14]
    assert len(pairs)==number,(src,pairs)
    cuts=[0]+((pairs[:-1,1]+pairs[1:,0])//2).tolist()+[im.shape[1]]
    for i,(l,r) in enumerate(zip(cuts,cuts[1:])):
        band=strength[:,l:r]
        mask=band>22.
        good=np.where((mask.sum(1)>1))[0]
        y0,y1=max(0,good.min()-5),min(im.shape[0],good.max()+6)
        good=np.where((mask[y0:y1].sum(0)>5))[0]
        cx=round(.5*(pairs[i,0]+pairs[i,1]))-l
        w=max(cx-good.min(),good.max()-cx)+4
        a,b=max(0,cx-w),min(r-l,cx+w)
        yield im[y0:y1,l+a:l+b].astype(np.float32)/255.

def atlas(sp,out):
    N=SIZE
    C=np.ones((N,N,4),np.uint8)*0
    M=np.zeros((N,N,3),np.uint8);M[:]=[128,128,255]
    R=np.zeros_like(M);R[:]=[243,159,0]
    index={};idx=0
    for part,count in sp.PLUMAGE.items():
        path=ROOT/"References/dinos"/sp.FOLDER/("sheet_"+part+".png")
        index[part]=[]
        for rgb in specimens(path,count):
            x0=idx%10*204+7;y0=idx//10*512+7
            h,w=rgb.shape[:2]
            strength=1-rgb.min(2)
            # Fine barb edges fade over just a few source pixels. Fill the
            # margins with the nearest colour for anisotropic filtering.
            alpha=smooth(.047,.214,strength)
            ink=1-(1-rgb)/np.clip(alpha[...,None],.14,1.)
            known=(alpha>.77)
            _,p=distance_transform_edt(~known,return_indices=True)
            ink=np.clip(ink,.025,.97)
            ink=np.where(known[...,None],ink,ink[tuple(p)])
            ink=ink*.967
            ww,hh=190,498
            resize=lambda a:cv2.resize(a,(ww,hh),interpolation=cv2.INTER_AREA)
            rgb=resize(ink)
            alpha=resize(alpha)
            yy,xx=np.mgrid[0:hh,0:ww]; ax=(xx+.5)/ww*2-1; t=1-(yy+.5)/hh
            # The base half of a contour feather is pale afterfeather
            # fluff and is normally hidden between several overlapping
            # layers. Sink that portion of the vane into the darker coat.
            if sp.FOLDER=='gallimimus':
                # Grey studio fill and semi-transparent barbs tend to wash
                # out small feathers at distance. Keep their shaft darker.
                strength=.69+.16*smooth(.28,.92,t)
                rgb*=strength[...,None]
                alpha*=smooth(.07,.37,t)
                rgb=.78*rgb+.22*cv2.erode(rgb, np.ones((3,3),np.uint8))
            elif part=='body':
                tone=np.clip((1.-smooth(.34,.81,t)),0,1)
                dark=np.array([.418,.336,.283],np.float32)
                rgb*=1-tone[...,None]*(1-dark)
                alpha*=smooth(.2,.52,t)
                edge=cv2.erode(rgb, np.ones((5,5),np.uint8))
                rgb=.72*rgb+.28*edge
            if part=='head':
                rgb*=.785+.215*smooth(.25,.87,t)[...,None]
            if part=='tail':
                rgb=.68*rgb+.32*cv2.GaussianBlur(rgb,(0,0),1.2,21.)
            lum=rgb@np.array([.213,.715,.072])
            barb=lum-cv2.GaussianBlur(lum,(0,0),2.6)
            # Central rachis and the slight convex cross-section of a vane.
            shaft=np.exp(-np.square(ax/.041))*(1-smooth(.2,1,t))
            relief=.61*barb+.26*shaft
            dy,dx=np.gradient(relief)
            normal=unit(np.stack([.21*ax-dx*1.6,dy*1.4,np.ones_like(dx)],2))
            ao=.57+.405*smooth(.018,.63,t)
            rough=np.clip(.638-.138*lum-.095*shaft,.41,.671)
            for dst,a in [(C,np.dstack([rgb,alpha])),(M,normal*.5+.5),(R,np.dstack([ao,rough,np.zeros_like(ao)]))]:
                patch=cv2.copyMakeBorder(rgb8(a),7,7,7,7,cv2.BORDER_REPLICATE)
                if dst is C:
                    patch[:7,:,3]=patch[-7:,:,3]=patch[:,:7,3]=patch[:,-7:,3]=0
                dst[y0-7:y0+hh+7,x0-7:x0+ww+7]=patch
            index[part].append(dict(aspect=round(w/h,6),start=[(x0+.5)/N,1-(y0+hh-.5)/N],
                                     size=[(ww-1)/N,(hh-1)/N]))
            idx+=1
    assert idx<=40
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    for k,data in [('C',C),('N',M),('ORM',R)]:
        path=out/f"T_{sp.NAME}_Feathers_{k}.png"
        assert cv2.imwrite(str(path),data[...,[2,1,0,3] if k=='C' else [2,1,0]],[16,5])
    (out/"feathers.json").write_text(json.dumps(index,indent=1))
    print("plumage",idx,"individual vanes",round(float((C[...,3]>96).mean()*100),1),"% atlas coverage")
    return index


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('species')
    parser.add_argument('--stage',default='atlas,preview')
    parser.add_argument('--src',default='parts')
    a=parser.parse_args()
    sp=importlib.import_module(a.species)
    out=ROOT/"Source_Assets/dinos"/a.species
    w=ROOT/"Work/dinos"/a.species
    for stage in a.stage.split(','):
        if stage=='atlas': atlas(sp,out)
        elif stage=='preview': preview(sp,w,out,a.src)
        else: raise ValueError(stage)


class Coat:
    """Root coordinates, axes and weights refer to the unposed body."""
    def __init__(self,sp,g,index):
        import mesh
        self.rg=np.random.default_rng(4118)
        self.index=index
        self.P=g["P"].astype(float)
        self.F=g["T"][g["tag"]==0]
        self.L=g["L"];self.names=list(g["names"])
        self.W=g["W"]
        self.N=mesh.normals(self.P,self.F)
        u=mesh.uniform_smoother(self.F,len(self.P))
        for _ in range(7):
            self.N=unit(self.N+u@self.N)
        ix=np.unique(self.F)
        self.iv=ix;self.tree=cKDTree(self.P[ix])
        self.rows=[]
        self.species=sp

    def scatter(self,density):
        # Area-weighted dart throwing. Reject close neighbours so that
        # tiny retopology triangles don't produce a denser growth of vanes.
        from scipy.stats import qmc
        A,B,C=self.P[self.F].transpose(1,0,2)
        area=.5*np.linalg.norm(np.cross(B-A,C-A),axis=1)
        n=int(np.sum(area)*density*1.38)
        values=qmc.Halton(d=3,scramble=True,seed=931).random(n)
        idx=np.searchsorted(np.cumsum(area)/np.sum(area),values[:,0])
        F=self.F[idx]
        v=values[:,1:]%1
        mask=v.sum(1)>1
        v[mask]=1-v[mask]
        bary=np.column_stack([1-v.sum(1),v])
        at=np.einsum("ni,nij->nj",bary,self.P[F])
        nearest=F[np.arange(len(F)),bary.argmax(1)]
        nor=unit(np.einsum("ni,nij->nj",bary,self.N[F]))
        return at,nor,nearest

    def add(self,i,part,variant,base,normal,axis,length,width,raise_,drape=.85,split=.4,free=0.):
        n=unit(np.asarray(normal,float)); d=np.asarray(axis,float)
        if abs(d@n)>.985*np.linalg.norm(d):return
        d=unit(d-n*(d@n))
        asset=self.index[part][int(variant)]
        u0,v0=asset['start'];u,v=asset['size']
        self.rows.append((int(i),part,base,n,d,length,width,raise_,drape,split,free,(u0,v0,u,v)))

    def assemble(self):
        import skin
        root,kind,p,n,d,length,width,rise,drape,split,free,uv=map(np.asarray,zip(*self.rows))
        a=np.cross(d,n)
        t=np.array([0.,.31,.69,1.])[None,:,None]
        b=np.array([-1.,0.,1.])[None,None,:,None]
        L=length[:,None,None];W=width[:,None,None,None]
        # Fit the shaft to the surface underlying it. Only the free ends
        # of the long primaries and the tail fan can leave the skin.
        X=p[:,None]+t*L*d[:,None]
        _,near=self.tree.query(X,workers=3)
        idx=self.iv[near]
        nn=self.N[idx]
        same=smooth(.3,.84,(nn*n[:,None]).sum(2,keepdims=True))*drape[:,None,None]*smooth(0,.35,t)
        nn=unit(nn*same+n[:,None]*(1-same))
        gap=np.sum((X-self.P[idx])*nn,axis=2,keepdims=True)
        adj=same*np.clip(gap,-.17*L,.365*L)
        h=rise[:,None,None]*(t*.95+.24*np.sin(t*np.pi))-(1-t)**3*np.minimum(.005,L*.079)
        X+=(h-adj)*nn
        dd=unit(np.gradient(X,axis=1))
        side=unit(np.cross(dd,nn))
        side=unit(a[:,None]*.74+side*.26)
        N=unit(np.cross(side,dd))
        # One central ridge and two gently drooping halves. Span is
        # constant in UV space so the painted feather supplies the tip.
        P=X[:,:,None]+.5*W*b*side[:,:,None]-W*.082*b*b*N[:,:,None]
        N=unit(.33*N[:,:,None]+.67*nn[:,:,None]+.133*b*side[:,:,None])
        P=P.reshape(-1,3);N=N.reshape(-1,3)
        u,v,w,h=uv.T
        s=b.ravel()*.5+.5
        uv0=u[:,None,None]+s[None,None,:]*w[:,None,None]
        uv1=v[:,None,None]+t*h[:,None,None]
        UV=np.stack(np.broadcast_arrays(uv0,uv1),-1).reshape(-1,2)
        f=np.arange(len(root)*12).reshape(len(root),4,3)[:,:-1,:-1].ravel()
        T=np.stack([f,f+1,f+3,f+3,f+1,f+4],1).reshape(-1,3)
        # R = root occlusion, G/B = tip mask and natural bend. Root
        # weights stay constant across the width of a feather.
        j=np.broadcast_to(t[:,:,0],(len(root),4))
        colour=np.stack([.78+.22*j,j*j,j*0+np.minimum(1,length[:,None]*5.6),
                         j*0+self.rg.uniform(.16,.98,(len(root),1))],2).reshape(-1,4).repeat(3,0)
        following=(1.-free[:,None,None])*smooth(.35,.8,t)*same
        w0=self.W[root,None];ws=self.W[idx]
        # Do not transfer a flight feather onto a neighbouring thigh.
        following*=smooth(.09,.58,np.sum(np.minimum(w0,ws),axis=2,keepdims=True))
        weights=skin.prune(((1.-following)*w0+following*ws).reshape(-1,w0.shape[2]))
        weights=weights.repeat(3,axis=0)
        assert np.isfinite(P).all() and np.isfinite(N).all() and np.allclose(weights.sum(1),1)
        print("plumage",len(root),"feathers,",len(T),"tris",dict(zip(*[q.tolist() for q in np.unique(kind,return_counts=True)])))
        return dict(P=P,N=N,T=T,W=weights,UV=UV,COL=colour)


def hawk(C):
    rg=C.rg
    sp=C.species
    # Short plumage conforms to the throat, breast and thighs. These
    # landmarks are the profile coordinates used in the sculpt table.
    at,nn,idx=C.scatter(2360)
    used=set()
    for p,n,i in zip(at,nn,idx):
        x,y,z=p;side=1 if y>=0 else -1
        px,pz=sp.OX-x*sp.PPM,sp.GZ-z*sp.PPM
        zone=C.names[C.L[i]]
        if zone in ("nail","nostril") or z<.268 or px>1582: continue
        if zone=="foreleg" and (px<373 or pz>514 or n[1]*side<-.32): continue
        if zone=="hindleg" and pz>617:continue
        neck=px<356
        crown=neck and (pz<257 or px<228)
        if neck and px<205 and zone!='brow':
            if (pz>219 and pz<284) or px<142: continue
        if neck and pz>270 and px<225 and (pz<296 or n[2]>-.26):continue
        if zone=='brow' and (pz>231 or px<131):continue
        if px<192 and pz>250: continue
        if not crown and not neck and rg.random()>(.139 if px>828 else (.434 if zone=='foreleg' else .455)):continue
        if neck and not crown and rg.random()>.73:continue
        step=.009 if crown else (.014 if neck else .018)
        key=tuple(np.floor(p/step))
        if key in used:continue
        used.add(key)
        # Growth follows the local skeleton instead of a world-space
        # vector. The elbow, thigh, chin and top of the head differ.
        if crown or (neck and px<253 and pz<302):
            part="head";variant=rg.choice((0,1,2,6,7,8,9))
            if zone=='brow' or (141<px<225 and 211<pz<235 and n[1]*side>.58):
                variant=rg.integers(3,6)
            A=[-1.,side*.104,.097-.64*smooth(203,277,pz)]
            L=rg.uniform(.032,.068);W=L*rg.uniform(.145,.213);H=L*rg.uniform(.063,.22)
            if variant in (3,4,5): H*=.47; L*=.86
        elif zone=="foreleg":
            part="arm";variant=rg.choice((0,1,2,5,6))
            A=[-1.,side*.19,-.42];L=rg.uniform(.108,.177);W=L*rg.uniform(.25,.345);H=L*.112
        elif zone=="hindleg":
            part="body";variant=rg.choice((0,1,2,3,4,5,7) if n[0]<.46 else (2,4,5,6,7,8))
            A=[-.16-.48*smooth(514,567,pz),side*.16,-1.]
            L=rg.uniform(.069,.119);W=L*.331;H=L*rg.uniform(.09,.224)
            if z<.363:L*=.61;W*=.72;H*=.69
        elif px>807:
            part="body";variant=rg.choice((0,1,2,3,4,5)) if n[2]>-.42 else rg.choice((2,4,6,7))
            A=[-1.,side*.032,-.19]
            L=rg.uniform(.081,.146)*min(1,(1614-px)/95+.24)
            W=L*.221;H=L*rg.uniform(.041,.094)
        else:
            c=1-smooth(298,416,px)
            A=[-.96+.42*c,.11*side,-.23-1.11*c-.44*(1-abs(n[2]))]
            light=n[2]-.85*n[0]*c<-.39
            if light:
                part="body";variant=rg.choice((3,4,5,6,7,7,8,8))
                if rg.random()<.137:part="down";variant=rg.integers(6)
            else:
                part="body";variant=rg.choice((0,0,1,1,2,3,4,5))
            L=rg.uniform(.071,.137)*(1-.28*c);W=L*rg.uniform(.232,.357);H=L*rg.uniform(.075,.176)
        axis=np.array(A)+rg.normal(0,.095,3)
        C.add(i,part,variant,p,n,axis,L,W,H)

    # Overlapping long primary and secondary feathers at the trailing edge
    # of each folded arm. Bases follow the changing wrist-to-elbow arc.
    for sign in (-1,1):
        p=C.P
        x=sp.OX-p[:,0]*sp.PPM;z=sp.GZ-p[:,2]*sp.PPM
        for row in range(3):
            for j in range(15):
                f=j/14
                xx=396+109*f+rg.uniform(-3,3)
                zz=502-60*f-34*row+rg.uniform(-5,5)
                score=(x-xx)**2+(z-zz)**2+(.273-sign*p[:,1])**2*340**2
                i=np.argmin(score)
                normal=unit(C.N[i]*.32+np.array([0,sign*.91,0]))
                axis=[-1.,sign*.09,-.34+.204*f-.136*row]
                L=(.296+.025*f-.046*row)*rg.uniform(.92,1.08)
                variant=rg.integers(3,5) if row==0 else rg.choice([0,1,2])
                W=(.047 if row==0 else .058)*rg.uniform(.92,1.08)
                C.add(i,"arm",variant,p[i],normal,axis,L,W,.023+.011*row,drape=.21,free=1.)
        # Top and lower edges of tail form a shallow fan. Narrow orderly
        # remiges angle away from its stiff centre along the entire length.
        for j in range(51):
            f=j/50
            xx=785+704*f
            zz=np.interp(xx,[785,900,1200,1550],[393,386,375,374])
            extent=.091-.067*f
            i=np.argmin((x-xx)**2+(z-zz)**2+(520*(p[:,1]*sign-extent))**2)
            along=np.array([-1.,sign*(.237-.138*f),-.066])
            face=unit(np.array([.008,.31*sign,.912]))
            L=(.201+.053*np.sin(f*np.pi))*rg.uniform(.94,1.05)
            C.add(i,"tail",rg.integers(7),p[i],face,along,L,.041+.009*(1-f),.009,drape=.16,free=.83)

def runner(C):
    """Fine laid-down cover. Dense throat and rump, sparse flanks.
    The quills meet the short underlying roan texture without lifting
    off like the flight feathers of a raptor.
    """
    sp=C.species
    rg=C.rg
    at,nn,idx=C.scatter(861)
    used=set()
    for p,n,i in zip(at,nn,idx):
        x,y,z=p
        side=1 if y>=0 else -1
        u,v=sp.OX-x*sp.PPM,sp.GZ-z*sp.PPM
        zone=C.names[C.L[i]]
        if zone in ("nail","nostril") or z<.796 or u>1618:continue
        if zone=="foreleg" and (v>600+rg.uniform(-13,6) or side*n[1]<-.47):continue
        if zone=="hindleg" and (v>656+rg.uniform(-29,4) or side*n[1]<-.56):continue
        if u<117 or (v>117 and v<150 and u<160) or (u<146 and v>140):continue
        face=u<185 and v<161
        neck=u<351 and v<450
        tail=u>785
        # The grey bib rolls round the throat, terminating at the pale
        # eyebrow stripe. All zones meet gradually through the coat.
        keep=.98 if face else .75 if neck else .53 if tail else .465
        keep*=1-.47*max(0.,-side*n[1])
        if rg.random()>keep:continue
        key=tuple(np.floor(p/(.017 if neck else .024)))
        if key in used:continue
        used.add(key)
        if face:
            part="neck"
            variant=rg.choice((4,5,7,8,9))
            if u>157 and v>126 and v<145:variant=rg.choice((0,2,7))
            A=[-1.,side*.063,.116-.57*smooth(145,189,u)]
            L=rg.uniform(.036,.064);H=L*rg.uniform(.077,.21)
        elif neck:
            part="neck"
            shade=n[0]-.72*n[2]+rg.uniform(-.13,.14)
            variant=rg.integers(0,4) if shade>.41 else rg.integers(4,7) if shade>-.08 else rg.integers(7,10)
            A=[-.85+.265*smooth(167,275,u),side*.08,-.66-.435*smooth(144,225,u)]
            L=rg.uniform(.051,.092);H=L*rg.uniform(.073,.193)
        elif tail:
            part="tail";variant=rg.integers(0,7) if n[2]>-.27 else rg.integers(3,7)
            A=[-1.,side*.046,-.036-.139*(1.-abs(n[2]))]
            L=rg.uniform(.092,.149)*(1.-.73*smooth(1007,1640,u));H=L*rg.uniform(.064,.168)
        else:
            part="body"
            if zone=="foreleg":
                variant=rg.choice((0,1,2,6,7))
                A=[-.55+1.366*smooth(484,558,v),side*.09,-1.]
                L=rg.uniform(.056,.097)
            elif zone=="hindleg":
                variant=rg.integers(9) if v<561 else rg.choice((0,1,2,6,7,8))
                A=[.216-.994*smooth(492,578,v),side*.068,-1.]
                L=rg.uniform(.071,.117)*(1-.37*smooth(591,649,v))
            else:
                variant=rg.integers(6,9) if n[2]<-.48 else rg.integers(0,6)
                A=[-1.+.76*smooth(525,356,u),side*.117,-.056-.55*(1.-abs(n[2]))-.56*smooth(525,356,u)]
                L=rg.uniform(.081,.128)
            H=L*rg.uniform(.066,.181)
        A=np.array(A)+rg.normal(0,.086,size=3)
        W=L*rg.uniform(.143,.249)
        C.add(i,part,variant,p,n,A,L,W,H,drape=.92,free=.09)

def attach(sp,g,out):
    if hasattr(sp,"DOWN"):
        import down
        return down.attach(sp,g,out)
    path=Path(out)/"feathers.json"
    if not path.exists():atlas(sp,out)
    C=Coat(sp,g,json.loads(path.read_text()))
    if sp.FOLDER=="deinonychus":hawk(C)
    elif sp.FOLDER=="gallimimus":runner(C)
    else: raise KeyError(sp.FOLDER)
    return C.assemble()


def raster():
    import ctypes as c,subprocess
    SRC=Path(__file__).absolute().with_name("vaneview.cpp")
    DIR=ROOT/"Work/dinos"
    BINARY=DIR/"vaneview.dll"
    if not BINARY.exists() or SRC.stat().st_mtime>BINARY.stat().st_mtime:
        VC=Path("C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.51.36231")
        KIT=Path("C:/Program Files (x86)/Windows Kits/10"); KV="10.0.26100.0"
        env=dict(os.environ,TEMP=str(DIR),TMP=str(DIR),
            INCLUDE=";".join(map(str,[VC/"include",KIT/"Include"/KV/"ucrt",KIT/"Include"/KV/"um",KIT/"Include"/KV/"shared"])),
            LIB=";".join(map(str,[VC/"lib/x64", KIT/"Lib"/KV/"ucrt/x64", KIT/"Lib"/KV/"um/x64"])))
        subprocess.run([VC/'bin/Hostx64/x64/cl.exe','/nologo','/std:c++20','/O2','/fp:precise','/EHsc','/LD',SRC,
                        '/Fo'+str(DIR/'vaneview.obj'),'/Fe'+str(BINARY),'/link','/IMPLIB:'+str(DIR/'vaneview.lib')],check=True,cwd=ROOT,env=env)
    dll=c.CDLL(str(BINARY));func=dll.draw
    func.argtypes=[c.c_int]*4+[c.c_void_p]*5;func.restype=None
    return func

def preview(sp,w,out,src):
    # A software orthographic check for uncovered roots, stray tips and
    # scale prior to Unreal import. The lighting here is deliberately flat.
    import mesh
    from PIL import Image
    g=np.load(w/(src+".npz"))
    d=attach(sp,g,out)
    tex=np.ascontiguousarray(Image.open(out/f"T_{sp.NAME}_Feathers_C.png"))
    draw=raster()
    P,F=g["P"],g["T"]
    N=mesh.normals(P,F)
    jf=json.loads((out/"views/views.json").read_text())['views']['side']
    t=cv2.imread(str(out/"views/side.raw.png"))[...,::-1]
    uv=np.array(jf['origin_px'])-P[:,[0,2]]*jf['px_per_m']
    y=np.clip(uv[:,1],0,t.shape[0]-1).astype(int);x=np.clip(uv[:,0],0,t.shape[1]-1).astype(int)
    col=t[y,x].copy()
    col[g["kind"]>=6]=[124,63,18]
    poses=getattr(sp,'VANE_SHOTS',[
       ("side",(90,1),(-.32,0,.68),3.7,2100,959),
       ("face",(47,6),(.981,.03,1.022),.793,1000,797),
       ("hand",(67,3),(.451,.129,.703),.878,1000,803),
       ("tail",(125,19),(-.886,.059,.805),2.39,1640,731),
       ("top",(90,89),(-.299,0,.78),3.658,2048,596)])
    z0=np.array([0,0,1.])
    for name,(yaw,pitch),at,width,W,H in poses:
        W*=2;H*=2
        y,p=np.radians([yaw,pitch])
        back=np.array([np.cos(y)*np.cos(p),np.sin(y)*np.cos(p),np.sin(p)])
        right=unit(np.cross(z0,back));up=np.cross(back,right);ppm=W/width
        rot=np.array([right*ppm,-up*ppm,-back]).T
        depth=np.full((H,W),1.e4,dtype=np.float32)
        pic=np.full((H,W,3),128,dtype=np.uint8)
        for pos,nor,faces,uv,colors,nt in [(P,N,F,np.zeros((len(P),2)),col,0),
                (d['P'],d['N'],d['T'],d["UV"],np.zeros((len(d['P']),3)),SIZE)]:
            v=(pos-at)@rot+np.array([W/2,H/2,0])
            L=np.clip(.76+.254*(nor@unit(.35*back+up-.56*right))+.07*(nor@back),.33,1.11)
            a=np.ascontiguousarray(np.column_stack([v,uv,L,colors]),np.float32)
            ix=np.ascontiguousarray(faces,np.int32)
            draw(W,H,len(ix),nt,*(arr.ctypes.data for arr in (a,ix,tex,depth,pic)))
        pic=cv2.resize(pic,(W//2,H//2),interpolation=cv2.INTER_AREA)
        Image.fromarray(pic).save(w/("coat_"+name+".jpg"),quality=96)

if __name__=="__main__":main()
