"""Skin the compiled clips and check the glove against triangles in each part frame.
Run from Game-24h. Outputs all samples and worst gaps as JSON.
"""
from perform import *
from surface import Surface
import dmesh, argparse, time

class Glove:
    def __init__(self):
        d=np.load('Work/hands/part_glove.npz'); self.w=d['W']; self.p=d['P'];self.t=d['T']
        cor=np.load("Work/hands/correctives.npz")
        self.cor=np.stack([cor[k][d["src"]] for k in CORR])
        self.labels=np.load("Work/hands/glove_skin.npz")["L"][d["src"]]
        self.sample=np.unique(d['src'],return_index=True)[1]
    def vertices(self,pose,side='r',subset=None):
        R,H=frames(pose); B=R@rig.R0.transpose(0,2,1); d=H-np.einsum("bij,bj->bi",B,rig.H0)
        weights=np.array([po.weight(k,pose.fingers) for k in CORR])
        idx=slice(None) if subset is None else subset
        P=self.p[idx]+np.einsum("i,ijk->jk",weights,self.cor[:,idx])
        W=self.w[idx]
        q=np.einsum("vij,vj->vi",(W@B.reshape(len(B),9)).reshape(-1,3,3),P)+W@d
        return q*[1,-1,1] if side=='l' else q
class Rifle:
    def __init__(self):
        r=dmesh.load("Source_Assets/rifle/rifle.dmesh")
        b=r["BI"][:,0]; t=r["T"].astype(int)
        assert np.all(b[t[:,0]]==b[t[:,1]]) and np.all(b[t[:,0]]==b[t[:,2]])
        self.surfaces={}
        self.rigid={}
        self.tri={}
        for i,k in enumerate(r["bones"]):
            F=t[b[t[:,0]]==i]
            if not len(F):continue
            n=k['name']
            for slot in (np.unique(r["MAT"][b[t[:,0]]==i]) if n=='rifle' else [None]):
                label=n if slot is None else r['materials'][slot].removeprefix('M_Rifle_')
                tri=r['P'][F if slot is None else F[r["MAT"][b[t[:,0]]==i]==slot]]*1000
                self.add(label,tri)
        s=dmesh.load('Source_Assets/rifle/cartridge.dmesh')
        self.add('loose',s['P'][s['T'].astype(int)]*1000)
    def add(self,k,a):
        self.tri[k]=a
        self.surfaces[k]=Surface(a)
    def state(self,lift,slide,trigger=0,loose=None):
        self.active={}; self.x={}; self.R={}
        for n,s in self.surfaces.items():
            R=np.eye(3); delta=np.zeros(3)
            if n in ('shroud','bolt','firing_pin'):
                if n=='bolt':R=X(-66*lift)
                delta=HINGE-R@HINGE-[108*slide,0,0]
            if n=='trigger':
                c=origin('trigger'); R=Y(6.5*trigger);delta=c-R@c
            if n=='loose':
                if loose is None:continue
                delta,R=loose
            if n=='follower':delta[2]-=19.6
            self.active[n]=s;self.x[n]=delta;self.R[n]=R
        return self
    def gap(self,points,limit=25.,verify=1,parts=None):
        out=np.zeros((len(points),5),np.float32);out[:,0]=limit;out[:,4]=-1
        for i,(k,s) in enumerate(self.active.items()):
            if parts and k not in parts:continue
            R=self.R[k];local=(points-self.x[k])@R
            # A padded local box avoids all tree traversals for distant parts.
            m=np.where(((local>s.lo-limit)&(local<s.hi+limit)).all(1))[0]
            if not len(m):continue
            v=s.gap(local[m],limit,verify)
            ok=v[:,0]<out[m,0];i0=m[ok]
            out[i0,0]=v[ok,0];out[i0,1:4]=v[ok,1:4]@R.T;out[i0,4]=i
        return out
    def name(self,i):return list(self.active.keys())[i] if i>=0 else 'air'

def state(k,t):
    if k=="turn":return t,0,0,None
    if k=="slide":return 1,t,0,None
    if k in ("release","grip","support"):return 0,0,0,None
    return 1,1,0,(loose_for(k,t) if k=='caught' or (k=='reach' and t>=.39) or (k=='press' and t<=.70) else None)
def run(clips,n=None,verify=1):
    g=Glove();r=Rifle();res={}
    for k in clips:
        start=time.perf_counter();z=[]
        for t in np.linspace(0,1,(n or CLIPS[k])+1):
            pose=sample(k,t); r.state(*state(k,t))
            q=g.vertices(pose,'l' if k=='support' else 'r',g.sample)
            f=r.gap(q,verify=verify)
            i=int(np.argmin(f[:,0]));d=f[:,0]
            z.append(dict(t=round(t,5),depth=round(float(-d[i]),3),n=int((d<-1.5).sum()),
                       touches=int((abs(d)<1.5).sum()),part=r.name(int(f[i,4])),
                       joint=rig.NAMES[g.labels[g.sample[i]]],loc=np.round(q[i],1).tolist()))
        worst=max(z,key=lambda b:b['depth'])
        print(k,'%.1fs'%(time.perf_counter()-start),sum(q['n']>0 for q in z),'of',len(z),worst,flush=True)
        res[k]=z
    return res
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('--clips',default=','.join(CLIPS))
    p.add_argument('--frames',type=int)
    p.add_argument('--verify',type=int,default=1)
    p.add_argument('--out',default='contact')
    a=p.parse_args()
    res=run(a.clips.split(','),a.frames,a.verify)
    Path('Work/fp/'+a.out+'.json').write_text(json.dumps(res,indent=2))

