"""Mesh density, regions, UV islands, colour marks. The coat of down is made in plumage.py."""
import numpy as np
from dinokit.sdf import evaluate, left
from dinos.common import islands
from .sculpt import D,P,S,M,PX0,EYE,LIP,GAPE,BIND,H_PAD,ARM

SKIN,FRILL,HEAD,HORN,BEAK,HOOF,EYE_,MOUTH = range(8)
MOUTH_BGR = (.075,.085,.165)
RENDER_LEVELS = 1
RMUL = {"SKIN": (1.,1.,.64,0.), "HEAD": (.95,.8,.56,.04), "HOOF": (.5,.12,.40,0.), "MOUTH": (.3,.3,.34,1.)}


def lip(px):
    return np.interp(px,*np.array(LIP).T)


def furred(px, py, y):
    """0 bare skin .. 1 full down; bind pose pixels of the side sheet, lateral distance in metres"""
    s = lambda x: np.clip(x,0,1)*np.clip(x,0,1)*(3-2*np.clip(x,0,1))
    # line of the coat from the forehead over the white brow, behind the ear and down the side of the throat
    edge = np.interp(px,[176,190,205,220,240,262,280,296,306],[80,82,82,78,74,74,77,84,96])
    head = s((edge-py)/5.+.5)*(px>172)
    nape = s((px-np.interp(py,[84,100,120,150,180,210,232,250],[306,312,317,322,304,297,289,262]))/9.+.5)
    trunk = np.where((px>345)|(py>262),1.,0.)
    f = np.maximum(np.maximum(head,nape*(px>255)),trunk)
    # limbs: ragged edge above the ankle and on the wrist
    leg = s((np.interp(px,[850,960],[758,722])-py)/26.)
    f = np.where((py>600)&(px>640),leg,f)
    arm = s((np.interp(px,[505,560],[662,690])-py)/16.)
    return np.where((py>560)&(px<=640),arm,f)


def sizing(tr,v,coarse=1.):
    px,py = D.pixels(v)
    y,z = np.abs(v[:,1]),v[:,2]
    edge = np.full(len(v),.024)
    def refine(dist,near,falloff):
        np.minimum(edge, near+np.maximum(0,dist)*(.024-near)/falloff, out=edge)
    refine(np.maximum((px-300)*M,(py-190)*M),.0085,.35)
    refine(np.hypot((px-239.5)*M,(py-93.5)*M)-.055,.0036,.14)
    refine(np.hypot((px-111)*M,(py-118)*M)-.034,.0036,.09)
    refine(np.hypot((px-291)*M,(py-110)*M)-.034,.0046,.09)
    refine(np.maximum(np.abs(py-lip(px))*M-.012,(px-262)*M),.0042,.075)
    refine((BIND[2][1]-30-py)*M,.0125,.16)
    refine(z-.12,.0080,.16)
    refine(np.maximum((px-575)*M,(690-py)*M),.0062,.12)
    refine(np.maximum((px-640)*M,(560-py)*M),.0135,.20)
    refine((1880-px)*M,.012,.4)
    return (coarse*edge).astype("f")


def fields(tr,v):
    f = islands.fields(tr,v)
    px,py = D.pixels(v)
    f["lip"] = (py-lip(px))*M
    for name,obj in (("naris",tr.nostril),("ear",tr.ear)):
        f[name] = evaluate(lambda p: obj(left(p)),v)
    f["y"] = np.abs(v[:,1])
    f["px"],f["py"] = px,py
    return f


def lining(f):
    px,y = f["px"],f["y"]
    half = np.clip(.040+.00040*(px-80),.02,.105)
    inner = np.clip((half-.012-y)/.014,0,1)*np.clip((px-80)/10.,0,1)
    return (np.abs(f["lip"])<.0050+.018*inner)&(y<half+.012*(px>150)-.010)&(px<GAPE-1)&(px>78)


def regions(tr,v,n,F=None):
    f = F or fields(tr,v)
    px,py = f["px"],f["py"]
    r = np.full(len(v),SKIN)
    r[(px<330)&(py<190)] = HEAD
    r[f["hoof"].min(1)<.0016] = HOOF
    r[lining(f)] = MOUTH
    r[f["ball"]<.0016] = EYE_
    return r


def charts(tr,v,t):
    a = islands.Islands(v,t)
    p = a.p
    f = fields(tr,p)
    r = regions(tr,p,a.n,f)
    px,py,y = f["px"],f["py"],f["y"]
    a.add(np.ones(len(p),bool),"torso",pair=True,scale=.80)
    a.add(px>1090,"tail",1,"cone",islands.under,P(1978,375.5),scale=.80)
    a.add((py<215)&(px<372),"cranium",0,pair=True)
    a.add((px<GAPE)&(f["lip"]>=0)&(py<172),"jaw",0,pair=True)
    arm = (px<642)&(py>420)&((py>566)|((f["fore"]+.004<f["body"])&(y>.30)))
    a.add(arm,"arm",1,"tube",islands.inside,pair=True)
    a.add(arm&(py>738),"hand",1,pair=True,scale=1.35)
    leg = (px>680)&(px<1040)&(py>470)&(f["body"]>.030)&~arm
    a.leg("hind",leg|((py>640)&(px>680)),.245,H_PAD,S(953,0)[0])
    a.nails(f,r==HOOF)
    a.lining(f,(r==MOUTH)|(r==EYE_))
    return a.result()


def marks(f,r):
    return dict(nail=r==HOOF,naris=f["naris"],ear=f["ear"],y=f["y"],ball=f["ball"])


def tint(m,c):
    nail = np.array([.150,.158,.172],"f")
    c[m["nail"]] = .25*c[m["nail"]]+.75*nail
    nose = np.clip((.004-m["naris"])*300,0,1)
    ear = np.clip((.004-m["ear"])*260,0,1)
    c = c*(1-np.maximum(.88*nose,.45*ear)[:,None])
    # wet dark rim of the lids
    rim = np.clip((.0100-m["ball"])/.0045,0,1)[:,None]
    rim = rim*rim*(3-2*rim)
    return c*(1-rim)+np.array([.050,.045,.050],"f")*rim


def horn_masks(tr,v):
    return None


def teeth(tr,k=1.):
    return iter(())


def fit_surface(vertices):
    """The volume needs a gap to be meshed, a closed beak has none: draw both edges onto the lip line."""
    v = vertices.copy()
    px,py = D.pixels(v)
    line = (1087.-lip(px))*M
    delta = v[:,2]-line
    half = np.clip(.040+.00040*(px-80),.02,.105)
    s = lambda a: np.clip(a,0,1)**2*(3-2*np.clip(a,0,1))
    y = np.abs(v[:,1])
    k = s((.021-np.abs(delta))/.015)*s((GAPE+4-px)/8.)*s((px-66)/6.)*np.maximum(s((y-half+.026)/.016),px<86)
    v[:,2] -= k*np.sign(delta)*np.minimum(np.abs(delta)*.90,.0068)
    return v


from .plumage import plumage
