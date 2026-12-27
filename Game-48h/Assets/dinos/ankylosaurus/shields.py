"""Bony shields of the back, solids set into the hide. Their height is measured
from the bare ribs, so the curvature of an osteoderm follows them.

Columns: fore-aft centre on the standing sheet, degrees from the spine
around that section, half-length in pixels, angular half-width, relief
in mm, and angle correction to follow the taper toward the neck or tail.
"""
import numpy as np
from dinokit.sdf import T, smin, smax, torch

# The nuchal half-rings descend below the level of the eyes. The back has
# a midline row, two rows of smaller infill, large anterolateral shields
# and a row of flattened pendants above each leg. All measured from top,
# stand and head_34. Spacing decreases along the rigid tail handle.
NUCHAL = [
    (277,0,16,14,39,0),(277,26,14,11,36,-2),(275,48,13,9.5,38,-1),
    (279,68,12,9,33,1),(276,93,12,9,38,1),(269,117,9.5,8.5,27,2),
    (260,137,8,7,17,1),
    (331,0,20,15,46,0),(325,35,18,11.5,46,0),(327,61,17,11,47,1),
    (319,87,15,10.5,46,1),(310,106,10,7.5,33,2),(301,123,9,7,28,2),
    (292,139,8,6,18,2)]
KEEL = [(u,0,a,b,h,0) for u,a,b,h in [
    (407,38,7.4,55),(518,60,6.6,64),(652,65,6.5,65),
    (796,60,6.5,63),(924,52,8.2,60),(1028,38,10.5,51),
    (1106,31,12,42),(1166,22,12,36),(1214,20,12,31),
    (1260,20,14,27),(1304,18,14,26),(1347,17,15,24),
    (1388,16,16,22),(1425,14,16,19)]]
DORSAL = [
    (395,16,16,2.1,17,0),(469,17,34,3.8,27,0),(565,16,37,3.7,30,-1),
    (669,15.2,40,4.1,35,-1),(770,16,43,3.9,30,0),(856,16.9,24,3.3,32,0),
    (919,18.3,26,3.6,30,0),(964,22,10,2.5,15,0),(998,21.5,18,3,23,0),
    (405,34,38,7.6,46,5),(518,34,55,7.1,56,4),(644,33,52,6.3,59,1.3),
    (751,34,44,5.5,51,-1),(857,34,47,6.8,49,-2),(960,37,41,7.2,47,-4),
    (1043,38,31,8.0,41,-4),(1108,42,29,9.0,34,-1),(1165,45,21,10,32,-1),
    (1214,46,20,11,31,-1),(1260,47,19,11,29,-1),(1304,48,18,12,26,-1),
    (1347,49,17,13,24,-1),(1388,48,15,14,21,-1),(1425,48,14,14,17,0)]
# The two rows of the flank are measured on the standing sheet, in the views from above they are foreshortened.
LATERAL = [
    (407,63,36,6.9,45,2),(515,62.5,52,7.6,52,-1.5),(645,60,53,7.9,54,-1.5),(748,63.5,42,6.5,49,-.8),(848,61,35,6.9,45,-2.2),
    (945,62.5,36,6.9,43,-2.2),(1032,64,25,8.1,34,1),(1076,71.8,11,6.1,22,-.8),
    (388,83.8,29,5.0,36,2),(466,84.8,37,6.4,42,.5),(570,87.5,31,5.4,38,-.2),(676,86,35,5.5,42,-.2),(759,87,21,4.1,30,0),
    (826,84.5,21,4.5,32,-.8),(885,80,19,4.,28,-1),
    (1115,80,21,9.0,29,1),(1165,88,21,10.5,28,-1),
    (1214,91,19,11.9,27,-1),(1260,91,18,12.9,25,-1),(1305,91,17,13.7,23,-1),
    (1348,90,16,14.7,23,-1),(1389,90,16,15.3,21,-1),(1426,90,14,16.2,19,0)]

PLATES = NUCHAL+KEEL+DORSAL+LATERAL


GIRTH = [(277,.52),(331,.66),(407,.93),(518,1.15),(667,1.29),(801,1.18),(924,.93),(1024,.58),(1111,.35),(1206,.27),(1306,.20),(1425,.16)]


class Shields:
    """Two maps over the bare ribs: relief of the nearest shield and the signed way to its margin (metres, negative inside).
    A shield is its own solid, a low keeled lens with a thick rim. The rim leans outward, so skin runs into a groove below it."""
    u0,u1 = 220,1460
    du,dv = .5,.1375
    LIP,GROOVE = .0065,.0060

    def __init__(self,body,drawing):
        self.body,self.d = body,drawing
        m,n = int(155/self.dv)+1, int((self.u1-self.u0)/self.du)+1
        self.height = np.zeros((m,n),'f')
        self.margin = np.full((m,n),.2,'f')
        self.index = np.full((m,n),-1,np.int16)
        gx,gw = np.array(GIRTH).T
        for number,(u,w,a,b,h,k) in enumerate(PLATES):
            i,j = int((u-self.u0)/self.du),int(w/self.dv)
            pad = 14
            x,y = int((a+pad)/self.du)+2,int((b+pad*.9+abs(k)*1.4)/self.dv)+2
            r = np.s_[max(j-y,0):min(j+y,m),max(i-x,0):min(i+x,n)]
            X = (np.arange(r[1].start,r[1].stop)*self.du+self.u0-u)/a
            Y = ((np.arange(r[0].start,r[0].stop)*self.dv-w)[:,None]-k*X)/b
            X = np.broadcast_to(X,Y.shape)
            radius = np.hypot(X*(1-.025*Y),Y*(1-.041*X))
            radius = radius*(1+.021*np.sin(5*X+u)*np.cos(4*Y+w))
            # half axes in metres, first order distance to the ellipse
            A,B = a*drawing.scale, np.radians(b)*np.interp(u,gx,gw)
            grad = np.sqrt((X/A)**2+(Y/B)**2)/np.maximum(radius,1e-3)
            e = (radius-1)/np.maximum(grad,1/max(A,B))
            q = np.clip(radius,0,1.12)
            keel = np.exp(-(Y/.21)**2)*np.clip(1-np.abs(X)*.92,0,1)
            hump = .47+.41*np.maximum(1-q*q,0)**.8+.12*keel
            hump = hump*(1+.13*X)
            here = self.margin[r] > e
            self.height[r] = np.where(here,h*.001*hump,self.height[r])
            self.margin[r] = np.where(here,e,self.margin[r])
            self.index[r] = np.where(here&(e<.02),number,self.index[r])
        self.T = T(np.stack([self.height,self.margin]))[None]

    def chart(self,p):
        x,y,z = p.unbind(1)
        body = self.body
        u = self.d.hip-x/self.d.scale
        v = ((x-body.x0)*(body.n-1)/(body.x1-body.x0)).clamp(0,body.n-1.001)
        i = v.long()
        c = body.tab[i,:4]+(body.tab[i+1,:4]-body.tab[i,:4])*(v-i)[:,None]
        theta = torch.atan2(y.abs()*c[:,1],(z-c[:,0])*c[:,3])
        return torch.stack([(u-self.u0)*(2./(self.u1-self.u0))-1,
                          theta*(360/np.pi/self.dv/(self.height.shape[0]-1))-1],1)

    def sample(self,p):
        return torch.nn.functional.grid_sample(self.T,self.chart(p)[None,None],mode="bilinear",
                                               padding_mode="border",align_corners=True)[0,:,0]

    def way(self,p,rib):
        """relief and signed way to the margin. A shield ends where a shoulder or a thigh stands far out of the ribs."""
        h,e = self.sample(p)
        u = self.d.hip-p[:,0]/self.d.scale
        free = .064+.236*((u-347)/12).clamp(0,1)-.105*((u-520)/60).clamp(0,1)+.13*((u-900)/70).clamp(0,1)-.262*((u-1050)/22).clamp(0,1)
        return h,torch.maximum(e,.8*(rib-free))

    def __call__(self,p,d,rib):
        """hide distance d -> hide with the bony shields set into it, rib: distance to the bare ribs"""
        h,e = self.way(p,rib)
        skin = d+self.GROOVE*torch.exp(-((e-.005)/.0125)**2)
        lean = self.LIP*(d/(h*.36+1e-4)).clamp(-1,1)
        plate = smax(d-h, e-lean, .022)
        return smin(skin,plate,.007)

    def owner(self,v):
        """(N,) index into PLATES of the shield under a point, -1 between them. Left and right share the numbers."""
        import numpy as np
        c = evaluate2(lambda q: self.chart(q),v)
        i = np.clip(((c[:,1]+1)*.5*(self.index.shape[0]-1)+.5).astype(int),0,self.index.shape[0]-1)
        j = np.clip(((c[:,0]+1)*.5*(self.index.shape[1]-1)+.5).astype(int),0,self.index.shape[1]-1)
        return self.index[i,j]


def evaluate2(f,p,chunk=600_000):
    p = np.asarray(p,np.float32)
    with torch.no_grad():
        return np.concatenate([f(T(p[i:i+chunk])).cpu().numpy() for i in range(0,len(p),chunk)])


def centre(body,drawing,k,side=1,lift=0.):
    """point on the bare ribs under the centre of plate k"""
    u,w = PLATES[k][:2]
    return surface(body,drawing,u,w,side,lift)


def surface(body,drawing,u,w,side=1,lift=0.):
    x = (drawing.hip-u)*drawing.scale
    tab = body.tab.cpu().numpy()
    t = np.clip((x-body.x0)*(body.n-1)/(body.x1-body.x0),0,body.n-1.001)
    zc,up,dn,wd,nt,nb = tab[int(t)]
    a = np.radians(w)
    # inverse of the angle used by chart()
    s,c = np.sin(a),np.cos(a)
    h,n = (up,nt) if c>0 else (dn,nb)
    r = (abs(s)**n+abs(c*up/h)**n)**(-1/n)
    return np.array([x,side*wd*s*r*(1+lift),zc+up*c*r*(1+lift)])


def angle(body,drawing,p):
    """degrees from the spine around the bare ribs, the coordinate w of PLATES"""
    tab = body.tab.cpu().numpy()
    t = np.clip((p[:,0]-body.x0)*(body.n-1)/(body.x1-body.x0),0,body.n-1.001).astype(int)
    c = tab[t]
    return np.degrees(np.arctan2(np.abs(p[:,1])*c[:,1],(p[:,2]-c[:,0])*c[:,3]))
