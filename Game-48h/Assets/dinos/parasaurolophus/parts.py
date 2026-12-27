"""Adaptivity and UV islands of the Parasaurolophus."""
import numpy as np
from dinokit.sdf import evaluate, left
from .sculpt import D,P,S,M,PX0,PY0,EYE,LIP,BACK

SKIN,FRILL,HEAD,HORN,BEAK,HOOF,EYE_,MOUTH = range(8)
MOUTH_BGR = (.078,.085,.189)


def sizing(tr,v,coarse=1.):
    x,y,z = v.T
    px,py = D.pixels(v)
    y = np.abs(y)
    edge = np.full(len(v),.061)
    def refine(dist,near,falloff):
        np.minimum(edge, near + np.maximum(0,dist)*(.061-near)/falloff, out=edge)
    refine((px-254)*M,.028,.52)
    refine(np.hypot((px-175)*M,(py-236)*M)-.089,.007,.32)
    refine(np.hypot((px-63)*M,(py-299)*M)-.044,.0095,.28)
    refine(np.maximum(np.abs((py-np.interp(px,*np.array(LIP).T))*M)-.023,(px-165)*M),.011,.2)
    refine(np.maximum((py-205)*M,(px-454)*M),.024,.23)
    refine(z-.115,.021,.34)
    refine(x+4.18,.023,.8)
    ridge_y = np.interp(px,*np.array([a[:2] for a in BACK]).T)
    refine(np.maximum(y-.032,(py-ridge_y)*M-.025),.018,.117)
    return (coarse*edge).astype('f')


from dinos.common import islands
from .sculpt import F_PAD,H_PAD


def fields(tr,v):
    f = islands.fields(tr,v)
    f["crest"] = evaluate(tr.crest,v)
    f["web"] = evaluate(tr.web,v)
    px,py = D.pixels(v)
    f["lip"] = (py-np.interp(px,*np.array(LIP).T))*M
    f["ridge"] = evaluate(tr.scutes,v)
    f["naris"] = evaluate(lambda p: tr.nostril(left(p)),v)
    f["temple"] = evaluate(lambda p: tr.ear(left(p)),v)
    f["depth"] = np.abs(v[:,1])
    return f


def regions(tr,v,n,F=None):
    f = F or fields(tr,v)
    px,py = D.pixels(v)
    r = np.full(len(v),SKIN)
    r[(px<245) & (py<357)] = HEAD
    r[(f["crest"]<.026) | ((py<209) & (px<457))] = HEAD
    r[px<93+.22*(py-301)] = BEAK
    r[(f["hoof"].min(1)<.005) & (v[:,2]>.004)] = HOOF
    r[(f["ball"]<.004) | ((np.abs(f["lip"])<(.012+.02*np.clip((.116-f["depth"])/.05,0,1))) & (px<151))] = MOUTH
    return r


def charts(tr,v,t):
    a = islands.Islands(v,t)
    p = a.p
    f = fields(tr,p)
    r = regions(tr,p,a.n,f)
    px,py = D.pixels(p)
    x,y,z = p.T
    a.add(np.ones(len(x),bool),"torso",pair=True)
    a.add(px>1000,"tail",1,"cone",islands.under,P(1634,451))
    a.add((px<279-.21*(py-265)) & (py<366),"cheek",0,pair=True,scale=1.04)
    if not getattr(tr,"young",False):
        a.add((px<455) & (py<209) & ((px>248)|(f["crest"]<.021)) & (px>208),
              "tube",0,"cone",islands.under,P(458,172),scale=.95)
    else:
        a.add((px<277) & (py<217),"cheek_top",0,pair=True,scale=1.04)
    a.add((r==BEAK)&(f["lip"]<0),"bill",0,pair=True)
    a.add((r==BEAK)&(f["lip"]>=0),"chin",0,pair=True)
    a.leg("fore",(px>299)&(px<605)&(py>496)&(f["body"]-f["fore"]>.068),.284,F_PAD,S(460,0)[0])
    a.leg("hind",(px>660)&(px<990)&(py>484)&(f["body"]-f["hind"]>.075),.32,H_PAD,S(902,0)[0])
    a.nails(f,r==HOOF)
    a.lining(f,r==MOUTH)
    return a.result()


def teeth(tr,k=1.):
    # The grinding batteries lie entirely within the fleshy cheeks.
    return ()


def marks(f,r):
    return dict(nail=(r==HOOF), ridge=f["ridge"], bill=(r==BEAK), crest=f["crest"],
                naris=f["naris"],temple=f["temple"],depth=f["depth"])


def tint(marks,c):
    # A sampling ray almost tangent to a tiny scute sees the grey surround
    # instead of the dark burnt amber band. Restore its local colour.
    ridge = np.clip((marks["ridge"]-.007)*86,0,1)
    c = c + ridge[:,None]*(np.array([.205,.412,.693],np.float32)-c)*.81
    nose = np.clip((.017-marks["naris"])*78,0,1)*np.clip((.152-marks["depth"])*30,0,1)
    ear = np.clip((.016-marks["temple"])*62,0,1)*np.clip((.275-marks["depth"])*28,0,1)
    pigment = np.maximum(.86*nose,.48*ear)
    return c*(1-pigment[:,None])


def horn_masks(tr,v):
    # Crest free above the nape, the rest of the crown joins the occiput.
    px,py = D.pixels(v)
    return (py < 227-np.maximum(0,px-248)*.034) & (px>185) & (px<478)
