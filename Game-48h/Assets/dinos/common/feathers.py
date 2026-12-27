"""Cambered feather vanes in skin space. The calamus shares its attachment
with either a named bone or a barycentric point on the skin. UV0 is the
original transparent reference. UV1 carries root distance and differential
pigment for the two-sided material. No new texture pixels are generated.
"""
import numpy as np


def normalize(a):
    return a / np.maximum(1e-8, np.linalg.norm(a,axis=-1,keepdims=True))


def bind(sk,names):
    ids = np.zeros((len(names),8),np.uint16)
    ids[:,0] = [sk.idx[name] for name in names]
    w = np.zeros_like(ids,np.float32)
    w[:,0] = 1.
    return ids,w


def sample_skin(skin,rng,n):
    """Fixed seed, independent of UV splits. Interpolate up to eight skin
    influences at the root and keep them constant to the end of the shaft.
    """
    from dinokit.rig import limit
    v,normal,uv,t,mat,idx,w = skin
    p,q,r = v[t].astype(float).transpose(1,0,2)
    area = np.linalg.norm(np.cross(q-p,r-p),axis=1) * (mat<2)
    tri = rng.choice(len(t),n,p=area/area.sum())
    f = t[tri]
    a,b = rng.random((2,n))
    a = np.sqrt(a)
    k = np.stack([1.-a,a*(1.-b),a*b],1)
    def mix(x):
        return (x[f]*k[...,None]).sum(1)
    bones = np.zeros((n,int(idx.max())+1),np.float32)
    np.add.at(bones,(np.arange(n)[:,None,None],idx[f]),k[...,None]*w[f])
    ids,wt = limit(bones,8)
    return mix(v),normalize(mix(normal)),mix(uv),mat[tri],ids,wt


class Vanes:
    def __init__(self,boxes,atlas):
        self.parts = []
        self.boxes = np.asarray(boxes,float)
        self.atlas = np.asarray(atlas,float)
        self.count = 0
        self.bounds = {}

    def add(self,base,tip,normal,span,kind,shade,curl,binding,steps=4,across=2,reverse=False):
        if not len(base):
            return
        base,tip = np.asarray(base),np.asarray(tip)
        n = len(base)
        i,w = binding
        assert i.shape == w.shape == (n,8)
        def col(a):
            return np.broadcast_to(a,n).reshape(n,1,1,1)
        # Coordinate conventions match dinokit (X forward, Y left, Z up).
        axis = normalize(tip-base)
        perp = normalize(np.cross(axis,normal))
        normal = normalize(np.cross(perp,axis))
        along,side = np.meshgrid(np.linspace(0,1,steps+1),np.linspace(-1,1,across+1),indexing="ij")
        a,u = along[None,:,:,None],side[None,:,:,None]
        length = col(np.linalg.norm(tip-base,axis=1))
        if length.min()<.0001 or np.any(np.linalg.norm(normal,axis=1)<.999):
            raise ValueError("Degenerate feather")
        X,Y,Z = [v[:,None,None,:] for v in (axis,perp,normal)]
        # A low ridge on the rachis. The vane in each half rolls gently
        # away from this ridge. The distal end is free to bend back.
        w0 = col(span)
        lift = col(curl)
        arc = 4*a*(1-a)
        width = .5*w0*(.85+.15*arc)
        p = base[:,None,None,:] + X*(a*length) + Y*u*width
        p += Z*(lift*arc - .16*width*(u*u))
        grad = 4*(1-2*a)*lift/length
        normals = normalize(Z - X*grad + Y*.32*u)
        rect = self.boxes[np.broadcast_to(np.asarray(kind,int),n)]
        x0,x1,y0,y1 = map(col,rect.T)
        s = np.where(col(reverse),-u,u)
        ty = y1 + a*(y0-y1)
        if self.bounds:
            # Neighbouring curved tips may fall inside the rectangle of a
            # shorter barb. Follow the empty gap between the two silhouettes.
            xx = np.broadcast_to(np.broadcast_to(np.asarray(kind,int),n),n)
            x0,x1 = (np.broadcast_to(z,ty.shape).copy() for z in (x0,x1))
            for k,edges in self.bounds.items():
                points,left,right = np.array(edges).T
                which = xx==k
                x0[which] = np.interp(ty[which],points,left)
                x1[which] = np.interp(ty[which],points,right)
        tx = x0+(.5+.5*s)*(x1-x0)
        texcoord = np.concatenate(np.broadcast_arrays(tx/self.atlas[0],1.-ty/self.atlas[1]),-1)
        attr = np.concatenate(np.broadcast_arrays(a+0*u,col(shade)),-1)
        count = (steps+1)*(across+1)
        index = np.arange(n*count,dtype=np.int32).reshape(n,steps+1,across+1)
        t = index[:,:-1,:-1].ravel()
        tri = np.vstack((np.stack((t,t+1,t+across+1),1),np.stack((t+1,t+across+2,t+across+1),1)))
        flat = lambda x:x.reshape(-1,x.shape[-1]).astype(np.float32)
        # Vertices of different vanes never alias, even at a shared root.
        layers = np.broadcast_to(np.asarray(kind,int),n)//8
        for layer in np.unique(layers):
            sel = np.flatnonzero(layers==layer)
            pick = index[sel].ravel()
            ids = np.full(n*count,-1,np.int32)
            ids[pick] = np.arange(len(pick))
            subset = ids[tri[ids[tri[:,0]]>=0]]
            self.parts.append((flat(p)[pick],flat(normals)[pick],flat(texcoord)[pick],subset,int(4+layer),
                               np.repeat(i[sel],count,axis=0),np.repeat(w[sel],count,axis=0),flat(attr)[pick]))
        self.count += n
