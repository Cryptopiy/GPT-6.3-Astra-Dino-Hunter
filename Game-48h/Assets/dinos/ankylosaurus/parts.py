"""Mesh density, regions, UV islands and colours of the Ankylosaurus.
The region FRILL (bony armour in the hit mesh) is every osteoderm and the club.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator
from dinokit.sdf import evaluate, left
from dinos.common import islands
from .sculpt import D,P,S,M,PX0,PY0,EYE,LIP,CORNER,F_PAD,H_PAD,UPPER,LOWER

SKIN,FRILL,HEAD,HORN,BEAK,HOOF,EYE_,MOUTH = range(8)
MOUTH_BGR = (.085,.083,.170)
RENDER_LEVELS = 1
# grain and scales, folds, roughness, thin skin
RMUL = {"SKIN":(1.,1.,.70,0.),"FRILL":(.95,.40,.58,0.),"HEAD":(.95,.9,.66,.03),"HORN":(.7,.25,.52,0.),"BEAK":(.55,.15,.40,0.),"HOOF":(.7,.2,.55,0.)}
CLUB_X = S(1476,0)[0]
lip = PchipInterpolator(*np.array(LIP).T)
# the bill meets the scaly skin along this line, the horn of the chin ends behind it
BILL_EDGE = [(431,33),(440,41),(450,45),(458,52),(461,62),(467,72),(473,80)]
CHIN_EDGE = [(471,79),(481,82),(492,86),(503,88)]


def sizing(tr,v,coarse=1.):
    x,y,z = v.T
    px,py = D.pixels(v)
    edge = np.full(len(v),.036)
    def refine(dist,near,falloff):
        np.minimum(edge, near + np.maximum(0,dist)*(.036-near)/falloff, out=edge)
    refine((px-258)*M,.020,.25)
    refine(np.abs(margin(tr,v))-.012,.0098,.060)
    refine(np.hypot((px-138)*M,(py-415.4)*M)-.075,.0062,.17)
    refine(np.hypot((px-62)*M,(py-439)*M)-.05,.0085,.13)
    refine(np.maximum(np.abs((py-lip(np.clip(px,48,140)))*M)-.03,(px-CORNER-6)*M),.0088,.13)
    refine(evaluate(lambda p: torch_min(tr.upper(left(p)),tr.lower(left(p))),v)-.015,.0135,.12)
    refine(np.maximum(z-.16,np.minimum(np.abs(x-F_PAD[0]-.2),np.abs(x-H_PAD[0]-.24))-.2),.0125,.22)
    refine(z-.03,.018,.25)
    refine(x-CLUB_X-.05,.021,.4)
    return (coarse*edge).astype('f')


def torch_min(a,b):
    from dinokit.sdf import torch
    return torch.minimum(a,b)


def margin(tr,v):
    return evaluate(lambda p: tr.shields.way(p,tr.body(p))[1],v)


def fields(tr,v):
    f = islands.fields(tr,v)
    px,py = D.pixels(v)
    f["lip"] = (py-lip(np.clip(px,48,140)))*M
    f["naris"] = evaluate(lambda p: tr.nostril(left(p)),v)
    f["temple"] = evaluate(lambda p: tr.ear(left(p)),v)
    f["up"] = evaluate(lambda p: tr.upper(left(p)),v)
    f["low"] = evaluate(lambda p: tr.lower(left(p)),v)
    f["margin"] = margin(tr,v)
    f["depth"] = np.abs(v[:,1])
    a,b = np.array(BILL_EDGE).T, np.array(CHIN_EDGE).T
    upper = (px-np.interp(py,*a))*M
    lower = (px-np.interp(py,*b))*M
    f["bill"] = np.where(f["lip"]<0,upper,lower)
    return f


def regions(tr,v,n,F=None):
    f = F or fields(tr,v)
    px,py = D.pixels(v)
    r = np.full(len(v),SKIN)
    r[f["margin"]<.002] = FRILL
    r[v[:,0]<CLUB_X] = FRILL
    r[px<247] = HEAD
    r[(np.minimum(f["up"],f["low"])<.0035)] = HORN
    r[(f["bill"]<0)&(px<92)] = BEAK
    r[(f["hoof"].min(1)<.005)&(v[:,2]>.004)&(v[:,2]<.3)] = HOOF
    y = f["depth"]
    inner = np.clip((.128+.00118*(px-60)-y)/.045,0,1)*np.clip((px-55)/10,0,1)
    lining = (np.abs(f["lip"])<(.0092+.024*inner))&(px>53)&(px<CORNER+3)&(inner>.02)
    r[(f["ball"]<.004)|lining] = MOUTH
    return r


def charts(tr,v,t):
    a = islands.Islands(v,t)
    p = a.p
    f = fields(tr,p)
    r = regions(tr,p,a.n,f)
    px,py = D.pixels(p)
    x,y,z = p.T
    a.add(np.ones(len(x),bool),"torso",pair=True)
    a.add((px>1085)&(f["body"]-f["hind"]<.02),"tail",1,"cone",islands.under,P(1646,443))
    a.add(px<252,"skull",0,pair=True,scale=1.06)
    a.add((px<246)&(f["lip"]>=0)&(px<CORNER+1),"chin",0,pair=True,scale=1.06)
    a.add((px<262)&(f["up"]<.004),"horn_up",0,"cone",islands.under,lambda s: np.array(UPPER)*[1,s,1],scale=.95,pair=True)
    a.add((px<262)&(f["low"]<.004),"horn_low",0,"cone",islands.under,lambda s: np.array(LOWER)*[1,s,1],scale=.95,pair=True)
    a.leg("fore",(px>315)&(px<505)&(py>588)&(f["body"]-f["fore"]>.05),.24,F_PAD,S(468,0)[0])
    a.leg("hind",(px>855)&(px<1085)&(py>560)&(f["body"]-f["hind"]>.06),.26,H_PAD,S(1050,0)[0])
    a.nails(f,r==HOOF)
    a.lining(f,r==MOUTH)
    return a.result()


def marks(f,r):
    return dict(nail=(r==HOOF),bill=np.where(r==BEAK,f["bill"],1.),naris=f["naris"],temple=f["temple"],
                depth=f["depth"],margin=np.where((r==FRILL)|(r==SKIN),f["margin"],1.))


def tint(m,c):
    """Regions whose colour must not bleed over their edge. Values are means of the sheet (BGR, sRGB)."""
    k = np.clip(.5-m["bill"]/.008,0,1)[:,None]*.72
    c = c+k*(np.array([.335,.385,.425],'f')-c)
    k = np.clip((m["nail"]*1.)[:,None],0,1)*.55
    c = c+k*(np.array([.355,.440,.530],'f')-c)
    # a dark crease runs around every shield
    e = m["margin"]
    c = c*(1-.30*np.exp(-((e-.004)/.007)**2))[:,None]
    # the light of the studio was taken from the bone more than from the hide: numbers of colour.py
    trunk = (m["bill"]>=1)&(e<1)
    c = c*np.where(trunk,np.where(e<-.003,1.08,.97),1.)[:,None]
    nose = np.clip((.010-m["naris"])*110,0,1)*np.clip((.215-m["depth"])*30,0,1)
    ear = np.clip((.010-m["temple"])*100,0,1)*np.clip((.47-m["depth"])*28,0,1)
    return c*(1-np.maximum(.88*nose,.5*ear)[:,None])


def tile_weight(r):
    """the plain hide pattern must not run over bone and horn"""
    return np.where(np.isin(r,(FRILL,HORN,BEAK,HOOF)),.004,.05)


def horn_masks(tr,v):
    return None


def teeth(tr,k=1.):
    return ()


def fit_surface(vertices):
    """The sculpture keeps a slit between the lips that is wide enough for the
    voxels. Bring both lips together, leaving a hair line, along the way across
    the mouth line. The cavity behind the lips stays."""
    from dinokit.rig import smooth01
    v = vertices.copy()
    px,py = D.pixels(v)
    k = np.flatnonzero((px>44)&(px<CORNER+9)&(py>455)&(py<512))
    line = np.c_[np.linspace(48,138,400),lip(np.linspace(48,138,400))]
    from scipy.spatial import cKDTree
    q = np.c_[px[k],py[k]]
    _,i = cKDTree(line).query(q)
    t = np.gradient(line,axis=0)
    t /= np.linalg.norm(t,axis=1)[:,None]
    nrm = np.c_[-t[:,1],t[:,0]]                 # points to the chin
    d = ((q-line[i])*nrm[i]).sum(1)*M           # metres below the line
    x,y = px[k],np.abs(v[k,1])
    inner = np.clip((.128+.00118*(x-60)-y)/.045,0,1)*np.clip((x-55)/10,0,1)
    w = smooth01((.050-np.abs(d))/.040)*smooth01((CORNER+7-x)/11.)*smooth01(1-inner*1.6)*smooth01((x-46)/4)
    s = -np.tanh(d/.0036)*.0061*w
    v[k,0] -= nrm[i,0]*s
    v[k,2] -= nrm[i,1]*s
    return v
