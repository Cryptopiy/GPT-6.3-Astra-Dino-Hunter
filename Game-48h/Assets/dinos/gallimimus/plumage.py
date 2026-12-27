"""The coat: some fifteen thousand small tufts of down. Every tuft is a ribbon that is laid over the hide step by step along the lie of the hair
and lifts toward its tip, so that it follows neck, flank and thigh and only the tips stand free against the light. A tuft hangs on the skin
weights of its root. UV0 = strand map, UV1 = (root..tip, brightness), UV2 = place on the hide below: the colour comes from there."""
import json

import numpy as np

from dinokit import native
from dinokit import rig as K
from dinos.common.feathers import normalize, sample_skin
from . import tufts
from .parts import furred
from .rig import R, BONES
from .sculpt import D, P, S

DOWN = np.array([0.,0.,-1.])
LEG = ("thigh","shin","meta","foot","toe","claw","bulge_thigh","bulge_ham","bulge_calf")
ARM = ("humerus","forearm","hand","finger","digit","bulge_triceps")
FORE = ("forearm","hand","finger","digit")
#            tufts of the reference for each kind of hide, with their shares
KINDS = {"crown": ([7,1,3],[.5,.2,.3]), "brow": ([1,0,7],[.5,.3,.2]), "neck": ([1,2,3,6,5],[.26,.26,.16,.16,.16]), "back": ([3,4,2,6,5],[.26,.28,.18,.14,.14]),
         "belly": ([5,2,1],[.45,.35,.2]), "limb": ([2,3,5,1],[.32,.24,.24,.2])}
NAMES = list(KINDS)


def axis_field(p):
    """direction from the beak to the tip of the tail along the bones, smooth at the bends"""
    line = np.array([R.snout]+R.neck[:0:-1]+R.spine[::-1]+R.tail)[:,[0,2]]
    a,d = line[:-1],np.diff(line,axis=0)
    L = np.linalg.norm(d,axis=1)
    q = p[:,[0,2]].astype(float)
    s = np.clip(((q[:,None]-a)*d).sum(-1)/L**2,0,1)
    r = np.linalg.norm(q[:,None]-a-s[...,None]*d,axis=2)
    w = np.exp(-(r-r.min(1,keepdims=True))/.075)*L
    t = (w[...,None]*(d/L[:,None])).sum(1)
    return normalize(np.c_[t[:,0],0*t[:,0],t[:,1]])


def share(sk,ids,w,names):
    pick = np.array([any(n==k or n.startswith(k+"_") for k in names) for n in sk.names])
    return (w*pick[ids]).sum(1)


def groom(p,n,sk,ids,w):
    """per vertex of the adult hide: lie of the hair, cover, length, height of the tips, half share of width, kind"""
    px,py = D.pixels(p)
    y = np.abs(p[:,1])
    f = furred(px,py,y)
    axis = axis_field(p)
    phi = np.interp(n[:,2],[-.6,-.2,.1,.5,.85,1.],[74,66,54,40,24,4])
    phi *= np.interp(px,[960,1200,1900],[1.,.52,.34])
    phi = np.radians(np.where(py<215,phi*.25,phi))
    flow = axis*np.cos(phi)[:,None]+DOWN*np.sin(phi)[:,None]
    leg,arm,fore = (share(sk,ids,w,k)[:,None] for k in (LEG,ARM,FORE))
    leg = np.maximum(leg,np.clip((np.where((px>690)&(px<1030),py,0)-450)/110.,0,1)[:,None]*(y>.2)[:,None])
    flow = flow*(1-leg)+leg*np.array([-.56,0,-.83])
    flow = flow*(1-arm)+(arm-fore)*np.array([-.60,0,-.80])+fore*np.array([.16,0,-.98])
    head = (py<128)&(px<345)
    brow = head&(py>np.interp(px,[176,240,300],[74,64,72]))&(px<312)
    belly = (n[:,2]<-.12)&(py>330)&(px>300)
    limb = (leg[:,0]>.5)|(arm[:,0]>.4)
    kind = np.select([brow,head,(py<330)&(px<400),limb,belly],[NAMES.index(k) for k in ("brow","crown","neck","limb","belly")],NAMES.index("back"))
    s = np.clip
    trunk = np.interp(px,[300,420,560,760,1000,1200,1600,1978],[.135,.150,.165,.170,.170,.145,.115,.070])
    trunk = trunk*np.where(belly,1.14,1.)
    neck = np.interp(py,[60,110,180,260,340],[.055,.072,.092,.115,.135])
    length = np.where((py<340)&(px<400),neck,trunk)
    length = np.where(head,np.interp(px,[176,215,260,330],[.024,.036,.046,.062]),length)
    length = np.where(brow,np.interp(px,[176,215,300],[.020,.026,.036]),length)
    length = np.where(leg[:,0]>.5,np.interp(py,[420,560,680,750],[.140,.140,.110,.075]),length)
    length = np.where(arm[:,0]>.4,np.interp(py,[430,560,690],[.120,.100,.066]),length)
    rise = np.interp(length,[.02,.045,.08,.14],[.007,.019,.026,.035])*np.where(belly,1.25,1.)*np.where(px>1000,.88,1.)
    width = np.interp(length,[.02,.05,.08,.14],[.0056,.0082,.0104,.0130])
    cell = np.interp(length,[.02,.05,.08,.16],[.0063,.0118,.0184,.0265])
    slim = np.where(kind==NAMES.index("neck"),.62,.82)
    width,cell = width*slim,cell*np.sqrt(slim)
    return dict(flow=flow.astype(np.float32),cover=f.astype(np.float32),length=length.astype(np.float32),rise=rise.astype(np.float32),
                width=width.astype(np.float32),cell=cell.astype(np.float32)),kind


def scatter(v,t,w,rng):
    """random points on the triangles, one per cell: even cover without rows"""
    a,b,c = v[t[:,0]],v[t[:,1]],v[t[:,2]]
    area = np.linalg.norm(np.cross(b-a,c-a),axis=1)/2
    cell = w["cell"][t].mean(1)
    live = w["cover"][t].max(1)>.05
    rate = 7.*area/cell**2*live
    num = rng.poisson(rate)
    tri = np.repeat(np.arange(len(t)),num)
    u,s = rng.random((2,len(tri)))
    u = np.sqrt(u)
    bc = np.stack([1-u,u*(1-s),u*s],1)
    p = (v[t[tri]]*bc[...,None]).sum(1)
    h = (w["cell"][t[tri]]*bc).sum(1)
    # cells of the nearest power step, shifted at random
    step = np.round(np.log2(h/.004)*3).astype(int)
    g = .004*2.**(step/3.)*1.08
    key = np.c_[step,np.floor(p/g[:,None]+rng.random(3)).astype(int)]
    _,first = np.unique(key,axis=0,return_index=True)
    return tri[first],bc[first]


def plumage(j,sk,skin,lod):
    v,n,uv,t,sets,ids,w = skin
    v = v.astype(np.float32)
    t = t.astype(np.int32)
    rng = np.random.default_rng(711)
    unit = 1.
    if j.var:
        # the coat is combed on the adult and carried over with the shape
        from scipy.spatial import cKDTree
        a = np.load(j.adult/"fine.npz")["v"]
        _,near = cKDTree(j.shape(a)).query(v)
        base = a[near]
        unit = j.var["unit"]
        va = np.zeros((len(base),3),np.float32)
        fn = np.cross(base[t[:,1]]-base[t[:,0]],base[t[:,2]]-base[t[:,0]])
        for k in range(3):
            np.add.at(va,t[:,k],fn)
        W,kind = groom(base,normalize(va),K.Skeleton(BONES),ids,w)
        e = .02
        W["flow"] = normalize((j.shape(base+e*W["flow"],False)-j.shape(base,False))).astype(np.float32)
        fluff = j.var.get("fluff",1.)
        for k,s in (("length",unit*fluff),("rise",unit*fluff*1.12),("width",unit*1.15),("cell",unit*1.12)):
            W[k] = W[k]*s
    else:
        W,kind = groom(v,n,sk,ids,w)
    keep_uv = uv.astype(np.float32)
    thin = (1.,1.62,2.75)[lod]
    W["cell"] = W["cell"]*thin
    tri,bc = scatter(v,t,W,rng)
    at = lambda a,q,b: (a[t[q]]*(b[...,None] if a.ndim==2 else b)).sum(1)
    cover = at(W["cover"],tri,bc)
    go = (rng.random(len(tri))<cover*1.25)&(sets[tri]<2)
    tri,bc = tri[go],bc[go]
    N = len(tri)
    cover = np.clip(at(W["cover"],tri,bc),0,1)
    p0,n0 = at(v,tri,bc),normalize(at(n,tri,bc))
    L = at(W["length"],tri,bc)*rng.uniform(.72,1.28,N)*(.45+.55*cover)
    H = at(W["rise"],tri,bc)*rng.uniform(.55,1.5,N)*(.45+.55*cover)
    wide = at(W["width"],tri,bc)*rng.uniform(.78,1.28,N)*(1.,1.42,2.3)[lod]
    kn = kind[t[tri,0]]
    which = np.zeros(N,int)
    for k,name in enumerate(NAMES):
        m = kn==k
        a,q = KINDS[name]
        which[m] = rng.choice(a,m.sum(),p=q)
    # a clump combs its neighbours: slow noise of the direction and a little of each tuft
    wave = lambda s,q: np.sin(p0@np.array([31.,17.,23.])*s+q)*.55+np.sin(p0@np.array([-19.,37.,29.])*s*1.7+q*2)*.45
    turn = (wave(1.,.3)*.17+rng.normal(0,.13,N))/np.sqrt(unit)
    bvh = native.BVH(v,t)
    steps = (4,3,2)[lod]
    where,normal,below = [],[],[]
    pos,nor,chart = p0.copy(),n0.copy(),sets[tri]
    last = at(keep_uv,tri,bc)
    cr0,cb0 = tri.copy(),bc.copy()
    skew = rng.normal(0,.10,N)
    prev = None
    for s in range(steps+1):
        a = s/steps
        lift = -.004*unit*(1-a)+H*(.42*a+.58*a*a)
        if s:
            fl = at(W["flow"],cr0,cb0)
            fl = fl-nor*(fl*nor).sum(1,keepdims=True)
            fl = normalize(fl+1e-6)
            side = np.cross(nor,fl)
            ang = turn+skew*a
            d = fl*np.cos(ang)[:,None]+side*np.sin(ang)[:,None]
            guess = pos+d*(L/steps)[:,None]
            q,ti,b = bvh.closest(guess+nor*.004)
            gap = np.linalg.norm(q-guess,axis=1)
            nn = normalize(at(n,ti,b))
            ok = (gap<.45*L/steps+.004)&((nn*nor).sum(1)>.35)&(sets[ti]<2)
            pos = np.where(ok[:,None],q,guess)
            nor = np.where(ok[:,None],nn,nor)
            cr0 = np.where(ok,ti,cr0)
            cb0 = np.where(ok[:,None],b,cb0)
            u = at(keep_uv,cr0,cb0)
            # another island of the atlas or a jump across a seam keeps the last place
            same = ok&(sets[cr0]==chart)&(np.linalg.norm(u-last,axis=1)<.02)
            last = np.where(same[:,None],u,last)
        where.append(pos+nor*lift[:,None])
        normal.append(nor)
        below.append(last)
    C,NN,B = (np.stack(x,1) for x in (where,normal,below))
    # one tuft is one lock of the painted coat: nearly one colour from root to tip
    B = B*.30+B[:,(steps+1)//2][:,None]*.70
    T = np.gradient(C,axis=1)
    X = normalize(np.cross(NN,normalize(T)))
    q = json.loads((tufts.OUT/"tufts.json").read_text())
    box = np.array(q["boxes"],float)[which]
    flip = np.where(rng.random(N)<.5,-1.,1.)
    across = 2 if lod==0 else 1
    uu = np.linspace(-1,1,across+1)
    aa = np.linspace(0,1,steps+1)
    V = C[:,:,None]+X[:,:,None]*(uu[None,None,:,None]*wide[:,None,None,None]/2)-NN[:,:,None]*(np.abs(uu)[None,None,:,None]**2*wide[:,None,None,None]*.16)
    normals = normalize(NN[:,:,None]+X[:,:,None]*uu[None,None,:,None]*.42+normalize(T)[:,:,None]*.12)
    tx = box[:,0,None,None]+(.5+.5*uu[None,None]*flip[:,None,None])*(box[:,1]-box[:,0])[:,None,None]
    ty = box[:,3,None,None]+aa[None,:,None]*(box[:,2]-box[:,3])[:,None,None]
    full = (N,steps+1,across+1)
    U0 = np.stack([np.broadcast_to(tx/q["size"][0],full),1-np.broadcast_to(ty/q["size"][1],full)],-1)
    tone = np.exp(rng.normal(0,.10,N))
    aux = np.stack([np.broadcast_to(aa[None,:,None],full),np.broadcast_to(tone[:,None,None],full),
                    np.broadcast_to(B[:,:,None,0],full),np.broadcast_to(1-B[:,:,None,1],full)],-1)
    # weights of the root, the same for the whole tuft
    dense = np.zeros((N,len(sk.names)),np.float32)
    f = t[tri]
    np.add.at(dense,(np.arange(N)[:,None,None],ids[f]),bc[...,None].astype(np.float32)*w[f])
    ri,rw = K.limit(dense,8)
    count = (steps+1)*(across+1)
    grid = np.arange(count).reshape(steps+1,across+1)
    a = grid[:-1,:-1].ravel()
    quad = np.vstack((np.stack((a,a+1,a+across+1),1),np.stack((a+1,a+across+2,a+across+1),1)))
    parts = []
    for layer,m in ((4,chart==1),(5,chart==0)):
        k = np.flatnonzero(m)
        if not len(k):
            continue
        flat = lambda x: x[k].reshape(-1,x.shape[-1]).astype(np.float32)
        tris = (quad[None]+np.arange(len(k))[:,None,None]*count).reshape(-1,3).astype(np.int32)
        parts.append((flat(V),flat(normals),flat(U0),tris,layer,np.repeat(ri[k],count,axis=0),np.repeat(rw[k],count,axis=0),flat(aux)))
    print(f"  LOD{lod}: {N} tufts, {sum(len(x[3]) for x in parts)} triangles")
    return parts
