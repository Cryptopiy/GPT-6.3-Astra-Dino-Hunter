"""Reconstruct the exported UE pose, including interpolation, then test its skinned glove."""
from perform import *
import contact as c
import argparse
class Reader:
    def __init__(self):
        self.data=json.loads(Path("Content/Data/fp/performance.json").read_text())
        self.g=c.Glove()
        self.r=c.Rifle()
        self.I=self.g.sample
        self.HL=np.zeros_like(rig.H0)
        for i,j in enumerate(rig.PARENT):
            if j>=0:self.HL[i]=rig.R0[j].T@(rig.H0[i]-rig.H0[j])
    def pair(self,k,t,name='clips'):
        v=self.data[name][k];f=np.clip(t,0,1)*(len(v)-1)
        j=min(int(f),len(v)-2)
        return np.array(v[j]),np.array(v[j+1]),f-j
    def vertices(self,k,t):
        a,b,u=self.pair(k,t)
        sign=np.array([1,1 if k=='support' else -1,1])
        A=Rot.from_quat(a[3:-5].reshape(-1,4))
        B=Rot.from_quat(b[3:-5].reshape(-1,4))
        R=(A*Rot.from_rotvec((A.inv()*B).as_rotvec()*u)).as_matrix()*sign[:,None]*sign
        H=np.zeros_like(rig.H0)
        H[0]=mix(a[:3],b[:3],u)*sign*10
        for i,p in enumerate(rig.PARENT):
            if p==-1:continue
            R[i]=R[p]@R[i];H[i]=H[p]+R[p]@self.HL[i]
        if getattr(self,"camera",None) is not None:
            from sleeves import fit
            R,H=fit(self.camera,R,H,k=='support')
        M=R@rig.R0.transpose(0,2,1); d=H-np.einsum("bij,bj->bi",M,rig.H0)
        self.last=M,d
        weights=mix(a[-5:],b[-5:],u)
        g=self.g;ids=self.I
        P=g.p[ids]+np.einsum("i,ijk->jk",weights,g.cor[:,ids])
        W=g.w[ids]
        v=np.einsum('vij,vj->vi',(W@M.reshape(len(M),9)).reshape(-1,3,3),P)+W@d
        return v*[1,-1,1] if k=='support' else v
    def case(self,k,t):
        a,b,u=self.pair(k,t,'loose')
        sign=np.array([1,-1,1])
        qa,qb=Rot.from_quat(a[3:]),Rot.from_quat(b[3:])
        # UE FTransform::Blend does a normalised linear blend.
        kb=b[3:] if a[3:]@b[3:]>0 else -b[3:]
        return mix(a[:3],b[:3],u)*10*sign,Rot.from_quat(mix(a[3:],kb,u)).as_matrix()*sign[:,None]*sign
    def test(self,k,n):
        rows=[];g=self.g;r=self.r
        for t in np.linspace(0,1,n+1):
            pressed=k=="fired"
            tag="grip" if pressed else k
            l,s,tr,loose=c.state(tag,t)
            if loose:loose=self.case(tag,t)
            r.state(l,s,t if pressed else tr,loose)
            v=self.vertices(tag,1. if pressed else t)
            f=r.gap(v,limit=9)
            ix=int(np.argmin(f[:,0]))
            z=dict(t=round(float(t),5),depth=round(float(-f[ix,0]),3),n=int((f[:,0]<-1.5).sum()),
                   touches=int((abs(f[:,0])<1.5).sum()),part=r.name(f[ix,4].astype(int)),
                   joint=rig.NAMES[g.labels[self.I[ix]]],loc=v[ix].round(1).tolist())
            rows.append(z)
        mx=max(rows,key=lambda a:a['depth'])
        print(k,n+1,'samples',sum(e["n"] for e in rows),'over 1.5mm, worst',mx["depth"],mx["part"],mx["joint"],mx["t"],flush=True)
        return rows
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--clips',default=','.join(CLIPS)+',fired');a.add_argument('--sub',type=int,default=3);a.add_argument('--out',default='check')
    r=Reader();args=a.parse_args()
    res={k:r.test(k,CLIPS.get(k,6)*args.sub) for k in args.clips.split(',')}
    Path('Work/fp/'+args.out+'.json').write_text(json.dumps(res,indent=2))

