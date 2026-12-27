"""Continuous, regularised contact solve around the hand-off and loading window.
Each frame has a 29-parameter displacement from the choreographed pose. Include
velocity and acceleration priors in the same solve so the fingers do not jitter.
"""
from squeeze import *
from scipy.sparse import coo_matrix,lil_matrix, diags, eye, kron,block_diag
from scipy.sparse.linalg import spsolve
from scipy.spatial.transform import Rotation
SCALE[:]=np.array([3.2,4,4,2,2,2]+[4 if k.startswith('t_') else 3.2 for k in FINGER])
LAB=G.labels[I]
# A cartridge can cross the centre of one digit, where pointwise distances
# have opposite signs. Keep each phalanx on a single side of the brass using
# its best separating plane. This also covers contacts near both end caps.
theta=np.arange(64)*np.pi/32
axes=np.array([[x,np.sqrt(1-x*x)*np.cos(t),np.sqrt(1-x*x)*np.sin(t)] for x in [-1,-.8,-.4,-.17,0,.15,.4,.8,1] for t in (theta if abs(x)<.5 else theta[::4])])
support=(R.tri['loose'].reshape(-1,3)[::3]@axes.T).max(0)
def brass(r,v,g):
    if 'loose' not in r.active:return g
    U=(v-r.x['loose'])@r.R['loose']
    test=(np.abs(U[:,1:])<23).all(1)&(U[:,0]>-14)&(U[:,0]<99)
    for l in np.unique(LAB[test]):
        h=LAB==l
        P=U[h]
        proj=P@axes.T-support
        j=proj.min(0).argmax()
        dis=proj[:,j]
        loc=np.where(h)[0]
        ids=loc[dis<g[loc,0]]
        g[ids,0]=dis[dis<g[loc,0]]
        g[ids,1:4]=axes[j]@r.R['loose'].T
        g[ids,4]=list(r.active).index('loose')
    return g
def opt(k,first,last,nit=18):
    FOLLOW.pop(k,None)
    n=CLIPS[k]
    T=np.arange(first,last+1)/n
    H=len(T)
    x=np.zeros((H,D))
    der=diags([-1.,1.],[0,1],shape=(H-1,H))
    acc=diags([1.,-2.,1.],[0,1,2],shape=(H-2,H))
    # Fix the end keys, shape only the middle.
    W=np.ones(H)*.03; W[[0,-1]]=1e5; W[[1,-2]]=25
    reg=kron(diags(W)+der.T@der*.34+acc.T@acc*1.35,eye(D))
    best=1e7; bx=x
    def step(it):
        nonlocal x,bx,best
        mats=[]; rhs=[]
        worst=0;stick=0; cost=0
        for z,t in enumerate(T):
            p=raw(k,t); r=R.state(*c.state(k,t)); pose=refine(p,params(x[z])); v=G.vertices(pose,'r',I)
            g=brass(r,v,r.gap(v,limit=6,parts=set(r.active)-{'loose'}))
            u=g[:,0]
            idx=[]
            for l in np.unique(LAB[u<-.62]):
                j=np.where((LAB==l)&(u<-.62))[0]
                idx.extend(j[u[j].argsort()[:24]])
            worst=max(worst,-u.min())
            ix=np.array(idx,int)
            normals=g[ix,1:4].astype(float)
            ys=-u[ix]-.41
            w=np.where(np.array([r.name(int(i))=='Scope' for i in g[ix,4]],bool),3.,1.)
            # Keep light contact while the hand is taking or pressing the round.
            close=(k=='press' and .365<t<.635) or (k=='caught' and .56<t<.61)
            if close:
                ids=np.where((LAB==6)|(LAB==5))[0]
                h=r.gap(v[ids],limit=29,parts={'loose'})
                js=h[:,0].argsort()[:6]
                if h[js[0],0]>0 and it>2:
                    ix=np.r_[ix,ids[js]]
                    normals=np.r_[normals,h[js,1:4]]
                    ys=np.r_[ys,-h[js,0]-.05]
                    w=np.r_[w,[.45]*len(js)]
                    stick=max(stick,h[js[0],0])
            cost+=np.sum((ys*w)**2)
            if not len(ix):mats.append(np.eye(D)*.13);rhs.append(np.zeros(D));continue
            base=v[ix]
            jac=[]
            for d in range(D):
                y=x[z].copy();y[d]+=.01
                ds=G.vertices(refine(p,params(y)),'r',I[ix])-base
                jac.append(np.einsum('ij,ij->i',ds,normals)/.01)
            J=np.stack(jac,1)*w[:,None]
            mats.append(J.T@J+np.eye(D)*.22);rhs.append(J.T@(ys*w))
        print(k,it,'depth %.3f, free %.2f, cost %.2f'%(worst,stick,cost),flush=True)
        objective=3*worst+.12*stick+.02*cost
        if objective<best:best=objective;bx=x.copy()
        if worst<1.10 and stick<1.45:return False
        mats[0]=coo_matrix(mats[0])
        dx=spsolve((block_diag(mats)+reg).tocsc(),np.concatenate(rhs)-reg@x.ravel()).reshape(x.shape)
        x+=dx*np.minimum(.89,2.1/np.maximum(np.abs(dx).max(1,keepdims=True),.01))
        return True
    for i in range(nit):
        if not step(i):break
    b=[None]*(n+1)
    for i in range(first+1,last):b[i]=params(bx[i-first])
    FOLLOW[k]=b
    FOLLOWPATH.write_text(json.dumps(FOLLOW,separators=(',',':')))
if __name__=='__main__':
    for name in sys.argv[1:] or ['caught','press']:
        opt(name,*{'caught':(23,39),'press':(19,43)}[name])

