"""Measured swept sections for the reserve's animals. Metres in model space.
Profile tables use pixel positions from the matching side photograph, widths in metres.
"""
import numpy as np
from curves import curve

class Plate:
    def __init__(self,ppm,ox,gz):
        self.ppm,self.ox,self.gz=ppm,ox,gz
    def S(self,px,py=None):
        x=(self.ox-np.asarray(px,float))/self.ppm
        return x if py is None else np.stack((x,self.Z(py)),-1)
    def Z(self,py):
        return (self.gz-np.asarray(py,float))/self.ppm
    def P3(self,px,py,y=0):
        return np.array([(self.ox-px)/self.ppm,y,(self.gz-py)/self.ppm])
    def section(self,m,name,rows,k=.07,cap=(.15,.06),exp=(1.87,2.1)):
        """Rows in ascending pixel x: column, upper and lower contour, half width, widest row, optional upper/lower exponents."""
        from sdf import loft_x
        t=np.array([list(r[:5])+list(r[5:] or exp) for r in rows],float)
        x=self.S(t[:,0])
        assert (np.diff(x)<0).all() and (t[:,1]<t[:,4]).all() and (t[:,4]<t[:,2]).all(),name
        c=lambda i:curve(x,self.Z(t[:,i]) if i in (1,2,4) else t[:,i])
        f=loft_x(c(1),c(2),c(3),c(4),c(5),c(6),rng=(x[-1],x[0]),cap=cap)
        return m.add(name,f,((x[-1],0,self.Z(t[:,2].max())),(x[0],t[:,3].max(),self.Z(t[:,1].min()))),k)
    def limb(self,m,name,rows,k=.07,cap=.3):
        """Rows from the joint down: row, front and rear contour, inner and outer distance from centre, exponent."""
        from sdf import loft_z
        t=np.array(rows,float)
        z=self.Z(t[:,0])
        assert (np.diff(z)<0).all() and (t[:,1]<t[:,2]).all() and (t[:,3]<t[:,4]).all(),name
        c=lambda i:curve(z,self.S(t[:,i]) if i in (1,2) else t[:,i])
        f=loft_z(*(c(i) for i in range(1,6)),rng=(min(z[-1]-.02,-.1) if z[-1]<.04 else z[-1],z[0]),cap=(.04,cap))
        return m.add(name,f,((self.S(t[:,2].max()),t[:,3].min(),z[-1]),(self.S(t[:,1].min()),t[:,4].max(),z[0])),k)

def volume(m,name,c,r,k=.035,angle=0,cut=False):
    from sdf import ellipsoid
    cs=np.cos(np.deg2rad(angle)); sn=np.sin(np.deg2rad(angle))
    a=np.array([[cs,0,sn],[0,1,0],[-sn,0,cs]])
    ext=np.sqrt(np.sum((a*np.asarray(r)[:,None])**2,axis=0))
    return (m.cut if cut else m.add)(name,ellipsoid(c,r,a.T),(c-ext,c+ext),k)

def rail(m,name,path,radii,k=.022,steps=15):
    from sdf import tube
    f=tube(path,radii,steps)
    return m.add(name,f,f.box,k,raw=True)

def soles(m):
    import torch
    m.resolve_saddles=True
    s=m._block(((-20,0,-1),(20,9,.1)),0)
    z=m.ax[2][s[2]][None,None,:]
    m.F[s]=torch.maximum(m.F[s],-z)
    return m

def jaw(sp,P,L,names,soft=.19,ignore=()):
    """Blend behind the mouth corner. In front, keep the lips separated."""
    from game import poly_sdf,inside
    px=lambda pts:np.array([sp.P3(a,b,0)[[0,2]] for a,b in pts])
    x,z=P[:,0],P[:,2]
    d,_=poly_sdf(x,z,px(sp.MOUTH_LINE))
    lip=np.where(inside(x,z,px(sp.MOUTH_LINE+sp.JAW_POLY)),d,-d)
    cheek=px(sp.CHEEK)
    xc,xj=cheek[0,0],sp.S(sp.RIG["jaw"][0])
    t=np.clip((xc-x)/max(1e-4,xc-xj),0,1)
    s=np.where(x>xc,lip,curve(*cheek.T)(x)-z)
    a=np.clip(s/(.006+soft*t)+.5-.32*t,0,1)
    exclude=np.isin(L,[names.index(n) for n in ignore if n in names])
    return np.where(exclude,0,a*a*(3-2*a)*np.minimum(1,1.3*(1-t))**.8)

def features(sp,P,L,names,s=1.):
    """Allocate extra triangles to the eyelids, lips, toes, and curved thin tips."""
    ispart=lambda *a:np.isin(L,[names.index(n) for n in a if n in names])
    r=np.ones(len(P))
    r[ispart(*sp.HEAD_PARTS)]=2.7
    r[ispart("crest","scute","ridge")]=3.1
    r[ispart("nail","nostril","beak_up","beak_low")]=4.6
    r*=1+1.15*np.exp(-(P[:,2]/(.28*s))**2)
    tx=sp.S(sp.RIG["tail"][-1][0])
    r*=1+1.7*np.clip((-P[:,0]+tx+1.5*s)/(1.65*s),0,1)
    v=P.copy();v[:,1]=abs(v[:,1])
    r+=22*np.exp(-(np.linalg.norm(v-sp.EYE,axis=1)/(sp.EYE_R*1.72))**2)
    for a,b in [sp.MOUTH_LINE[0],sp.MOUTH_LINE[len(sp.MOUTH_LINE)//2],sp.MOUTH_LINE[-2]]:
        r+=6*np.exp(-(np.linalg.norm((P-sp.P3(a,b,0))*[1,0,1],axis=1)/(.20*s))**2)
    return r


def charts(sp,P,T,L,names,tag,W,G,*,head,fore,hind,tail,sole=.035,split_neck=None,extra=None):
    """Build paired charts for the face, trunk and tail. The legs open
    towards the midline, each with a separate sole. Use the actual skin
    triangles and preserve both sides, so later scars need no mirroring.
    fore and hind are tuples of (centre x, radius in x, cut height).
    """
    skin=(tag==0)|(tag==3)
    c=P[T].mean(1)
    x,y,z=c.T
    fn=G.smooth_faces(P,T,5)[T].mean(1)
    neg=(y<0).astype(np.int32)
    head=np.asarray(head,dtype=bool)
    # trunk, pelvis, head and tail, all split on the midline
    lab=neg.copy()
    lab[x<sp.SPLIT_X]+=2
    lab[x<tail]=6+neg[x<tail]
    if split_neck is not None:
        m=split_neck
        lab[m]=8+neg[m]
    for k,item in enumerate((fore,hind)):
        if item is None:continue
        x0,rad,h=item
        m=(np.abs(x-x0)<rad)&(z<h)&~head
        lab[m]=10+2*k+neg[m]
        lab[m&(z<sole)&(fn[:,2]<-.66)]+=4
    lab[head]=4+neg[head]
    if extra: extra(c,fn,lab)
    lab[skin]=G.clean_labels(T[skin],lab[skin],it=8,minf=94)
    lab[tag==1]=20
    lab[tag==2]=21+neg[tag==2]
    slot=np.zeros(len(T),int)
    slot[np.isin(lab,[2,3,6,7,12,13,16,17])]=1
    slot[np.isin(lab,[4,5,8,9])]=2
    slot[tag==2]=3
    slot[tag==1]=4
    # Open a leg lengthwise. Continue across its junction with the
    # shoulder/hip to the underside so the torso has no closed hole.
    seams=[]
    def verts(n): return np.unique(T[lab==n])
    def choose(idx,score): return idx[np.argmin(score(P[idx]))]
    def path(mask,a,b,cost):
        allowed=np.zeros(len(P),bool)
        allowed[np.unique(T[mask])]=True
        p=G.cut_path(P,T,a,b,cost,allowed)
        if len(p)>1:seams.append(np.stack([p[:-1],p[1:]],1))
    for k in range(4):
        side=1-2*(k%2)
        limb=10+k
        parent=2*(k//2)+k%2
        a=np.intersect1d(verts(limb),verts(parent))
        if not len(a): continue
        def inside(p):return p[:,1]*side+.20*p[:,0]
        u=choose(a,inside)
        b=np.intersect1d(verts(limb),verts(limb+4))
        v=choose(b,inside) if len(b) else choose(verts(limb),lambda p:p[:,2]+.15*inside(p))
        # Steer down the inner aspect of the limb, never over the front of a hoof.
        path(lab==limb,u,v,10*np.maximum(0,(side*P[:,1]-.02))+.7*np.maximum(0,P[:,0]-P[v,0]))
        h=np.intersect1d(verts(parent),verts(parent^1))
        if len(h):
            v=choose(h,lambda p:np.abs(p[:,0]-P[u,0])+.51*p[:,2])
            path(lab==parent,u,v,16*np.abs(P[:,0]-P[u,0]))
    return slot,lab,seams

UV_DENSITY={6:.79,7:.79,8:.84,9:.84,14:.65,15:.65,16:.65,17:.65}

