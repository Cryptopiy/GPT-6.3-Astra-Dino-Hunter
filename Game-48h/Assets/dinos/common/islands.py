"""Geometry-aware UV seams. Use one material index per anatomy layer.
Separate eye pockets and the oral lining from exterior skins in every LOD.
"""
import numpy as np
from dinokit.sdf import evaluate, left


def fields(tr,v):
    v = np.asarray(v,np.float32)
    E = lambda f: evaluate(f,v)
    Q = lambda f: E(lambda p:f(left(p)))
    f = dict(body=E(tr.body),ball=Q(tr.ball),jaw=E(tr.jaw))
    f.update({k:Q(getattr(tr,k)) for k in ("fore","hind") if hasattr(tr,k)})
    f["hoof"] = np.stack([Q(cap) for foot in tr.toes for _,cap in foot],1)
    return f


under = lambda p,n: 1 + np.abs(p[:,1])*32 + 10*np.clip(n[:,2]+.2,0,1.2)
inside = lambda p,n: 1 + 6*np.clip(np.sign(p[:,1])*n[:,1]+.6,0,2)+2*np.clip(n[:,0],0,1)
heel = lambda p,n: 1 + 7*np.clip(n[:,0]+.65,0,2)


class Islands:
    def __init__(self,v,t):
        self.p = v[t].mean(axis=1)
        n = np.cross(v[t[:,1]]-v[t[:,0]],v[t[:,2]]-v[t[:,0]])
        self.n = n/(np.linalg.norm(n,axis=1,keepdims=True)+1e-16)
        self.label = np.zeros(len(t),int)
        self.table = {}

    def add(self,mask,name,layer=1,kind=None,cost=None,apex=None,scale=1.,pair=False):
        for suffix,side in ([("_l",self.p[:,1]>=0),("_r",self.p[:,1]<0)] if pair else [("",True)]):
            i = len(self.table)
            a = apex
            if callable(apex):
                a = apex(1 if suffix=="_l" else -1)
            self.table[i] = dict(name=name+suffix,set=layer,kind=kind,cost=cost,apex=a,scale=scale)
            self.label[mask & side] = i

    def leg(self,name,m,ankle,pad,back):
        z = self.p[:,2]
        self.add(m,name+"leg",1,"tube",inside,pair=True)
        self.add(m & (z<ankle),name+"foot",1,"tube",heel,
                 lambda s: ((pad[0],s*pad[1],ankle),(back,s*pad[1],.005)),1.12,True)
        self.add(m & (z<.012) & (self.n[:,2]<-.72),name+"sole",scale=.62,pair=True)

    def nails(self,f,m):
        k = f["hoof"].argmin(1)
        for i in range(f["hoof"].shape[1]):
            self.add(m & (k==i),"hoof"+str(i),scale=1.34,pair=True)

    def lining(self,f,m):
        self.add(m,"mouth",2,scale=.55,pair=True)
        self.add(m & (f["ball"]<.011),"socket",2,pair=True)

    def result(self):
        return self.label,self.table
