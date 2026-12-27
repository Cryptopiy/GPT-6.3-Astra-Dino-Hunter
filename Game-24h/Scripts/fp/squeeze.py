"""Constrain the gloves to the surfaces of the moving parts.

Fits a handful of key poses, not individual samples. Linearise the skinned hand
around the candidate pose, project the surface errors onto its joint columns
and solve with a rest-pose prior. Millimetres and degrees.
"""
import numpy as np
from perform import *
import contact as c
from scipy.linalg import solve
import time
G=c.Glove()
R=c.Rifle()
I=G.sample
FINGER=list(read('r_knob').fingers)
D=len(FINGER)+6
SCALE=np.array([1.7]*3+[.95]*3+[2.8 if k.startswith('t_') else 1.65 for k in FINGER])
def params(x):
    y=x*SCALE
    return dict(offset=y[:3].tolist(),rot=y[3:6].tolist(),angles=dict(zip(FINGER,y[6:])))
def solveparts(name,steps=12):
    names=['r_grip_along','r_grip_trigger'] if name=='grip' else [name]
    for k in names:FITS.pop(k,None)
    def frameset():
        if name=='grip':
            for t in (0.,.39,.6,.81,1): yield sample('grip',t), (0,0,0,None)
        elif name=='r_cartridge':yield read(name),(1,1,0,(np.zeros(3),np.eye(3)))
        elif name=='r_knob':
            for t in [0,.16,.29,.45,1.]: yield knob(t,0),(t,0,0,None)
        else: raise KeyError(name)
    def push(x):
        for j,k in enumerate(names):FITS[k]=params(x[j*D:(j+1)*D])
    x=np.zeros(len(names)*D)
    # First move the thumb out, on the side of the case opposite the index finger.
    if name=='r_cartridge':
        for it in range(5):
            push(x)
            tip=np.where((G.labels[I]==rig.NAMES.index('thumb_03')))[0]
            Q=G.vertices(read(name),'r',I[tip]); z=Q[:,1]+.27*Q[:,2]
            j=z.argmax()
            if z[j]<-4.9:break
            dx=[]
            cols=[6+i for i,k in enumerate(FINGER) if k.startswith('t_')]
            for d in cols:
                y=x.copy();y[d]+=.01;push(y)
                u=G.vertices(read(name),'r',I[tip[j:j+1]])[0];dx.append((u[1]+.27*u[2]-z[j])/.01)
            J=np.array(dx)
            x[cols]-=J/(J@J+.05)*(z[j]+5.35)
    best=(1e6,x)
    for it in range(steps):
        push(x)
        rows=[]; depth=0
        for p,st in frameset():
            R.state(*st)
            q=G.vertices(p,'r',I)
            g=R.gap(q,limit=4.,parts={'loose'} if name=='r_cartridge' else None)
            v=g[:,0];depth=max(depth,-float(v.min()))
            # Keep all vertices beyond 0.6 mm glove compression, starting with the deepest in each patch.
            sel=[]
            for j in np.unique(G.labels[I[v<-.62]]):
                ids=np.where((v<-.62)&(G.labels[I]==j))[0]
                sel.extend(ids[v[ids].argsort()[:32]])
            h=np.array(sel,dtype=int)
            rows.append((I[h],q[h],g[h,1:4].astype(float),-v[h]-.46))
        score=depth+.0008*x@x
        if score<best[0]:best=score,x.copy()
        print(name,it,'depth',round(depth,3),'cost',round(float(x@x),2),'active',sum(len(r[0]) for r in rows),flush=True)
        if depth<.85 or not any(len(d[0]) for d in rows):break
        cols=[]
        # Subsets only, so the exact skinning Jacobian at the contact sites is cheap.
        for j in range(len(x)):
            y=x.copy();y[j]+=.02;push(y)
            col=[]
            for (p,st),(idx,base,n,d) in zip(frameset(),rows):
                if len(idx):col.append(np.einsum('ij,ij->i',G.vertices(p,'r',idx)-base,n)/.02)
            cols.append(np.concatenate(col))
        A=np.stack(cols,1)
        b=np.concatenate([d[-1] for d in rows if len(d[0])])
        B=A.T@A
        dx=solve(B+np.eye(len(x))*1.6,A.T@b-x*.055,assume_a='pos')
        x+=dx*min(.86,1.8/np.maximum(np.abs(dx).max(),.01))
    push(best[1])
    FITPATH.write_text(json.dumps(FITS,indent=2))
if __name__=='__main__':
    for name in sys.argv[1:] or ['r_cartridge','r_knob','grip']:solveparts(name)

