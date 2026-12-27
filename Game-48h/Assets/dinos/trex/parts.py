"""Tyrannosaurus. Allocate most of the model-space density to the face,
working jaw, curled fingers and the load-bearing toes."""
import numpy as np
from dinokit.sdf import evaluate, left
from dinos.common import islands
from .sculpt import D,P,S,M,PX0,PY0,EYE,LIP,BACK,F_PAD,H_PAD

SKIN,FRILL,HEAD,HORN,BEAK,HOOF,EYE_,MOUTH = range(8)
MOUTH_BGR = (.073,.09,.196)


def sizing(tr,v,coarse=1.):
    x,y,z = v.T
    px,py = D.pixels(v)
    y = np.abs(y)
    edge = np.full(len(v),.088)
    def refine(dist,near,falloff):
        np.minimum(edge, near + np.maximum(0,dist)*(.088-near)/falloff, out=edge)
    refine((px-306)*M,.038,.52)
    refine(np.hypot((px-209)*M,(py-349)*M)-.108,.008,.42)
    refine(np.hypot((px-83)*M,(py-404)*M)-.066,.012,.33)
    refine(np.maximum(np.abs((py-np.interp(px,*np.array(LIP).T))*M)-.048,(px-277)*M),.014,.26)
    refine(np.hypot((px-214)*M,(py-313)*M)-.197,.024,.41)
    refine(z-.141,.029,.44)
    refine(np.hypot((px-524)*M,(py-628)*M)-.172,.014,.39)
    refine(np.hypot((px-916)*M,(py-846)*M)-.083,.014,.198)
    refine(x+7.008,.026,.81)
    return (coarse*edge).astype('f')


def fields(tr,v):
    f = islands.fields(tr,v)
    px,py = D.pixels(v)
    f["lip"] = (py-np.interp(px,*np.array(LIP).T))*M
    for name,obj in [("naris",tr.nostril),("temple",tr.ear),("brow",tr.ridge)]:
        f[name] = evaluate(lambda p: obj(left(p)),v)
    f["depth"] = np.abs(v[:,1])
    return f


def regions(tr,v,n,F=None):
    f = F or fields(tr,v)
    px,py = D.pixels(v)
    r = np.full(len(v),SKIN)
    r[px<317] = HEAD
    r[(f["hoof"].min(1)<.006) & (v[:,2]>.004)] = HOOF
    y = f["depth"]
    inner = np.clip((.141+.00139*(px-89)-y)/.057,0,1)*np.clip((px-74)/10.,0,1)
    lining = (np.abs(f["lip"])<(.015+.106*inner)) & (px<278)
    r[(f["ball"]<.004) | lining] = MOUTH
    return r


def charts(tr,v,t):
    a = islands.Islands(v,t)
    p = a.p
    f = fields(tr,p)
    r = regions(tr,p,a.n,f)
    px,py = D.pixels(p)
    x,y,z = p.T
    a.add(np.ones(len(x),bool),"torso",pair=True)
    a.add(px>1055,"tail",1,"cone",islands.under,P(2007,469),scale=.81)
    a.add(px<318,"skull",0,pair=True,scale=1.09)
    a.add((px<307) & (f["lip"]>=0),"jaw",0,pair=True)
    a.add((px>432)&(px<599)&(py>455)&(f["body"]-f["fore"]>.047),
          "forearm",1,"tube",islands.inside,scale=1.38,pair=True)
    a.add((px>461)&(px<568)&(py>596),"fingers",1,pair=True,scale=1.54)
    a.leg("hind",(px>617)&(px<1010)&(py>488)&(f["body"]-f["hind"]>.085),
          .416,H_PAD,S(909,0)[0])
    a.nails(f,r==HOOF)
    a.lining(f,r==MOUTH)
    return a.result()


def marks(f,r):
    return dict(nail=(r==HOOF),ridge=f["brow"],naris=f["naris"],
                temple=f["temple"],depth=f["depth"])


def tint(m,c):
    nail = np.array([.194,.197,.209],'f')
    c[m["nail"]] = .16*c[m["nail"]] + .84*nail
    ridge = np.clip((.017-m["ridge"])*84,0,1)
    c = c + ridge[:,None]*(np.array([.264,.388,.659],'f')-c)*.64
    nose = np.clip((.018-m["naris"])*78,0,1)*np.clip((.229-m["depth"])*30,0,1)
    ear = np.clip((.018-m["temple"])*62,0,1)*np.clip((.581-m["depth"])*28,0,1)
    return c*(1-np.maximum(.92*nose,.59*ear)[:,None])


def horn_masks(tr,v):
    return None


from dinos.common.dentition import crowns, enamel


def teeth(tr,k=1.):
    # The upper row overhangs the lower laterally. Each row wraps around
    # the snout and diminishes toward the hinge. No tooth protrudes laterally.
    for up in (True,False):
        row = []
        if up:
            positions = [76,79,85,94,105,117,131,145,159,173,187,201,214,226,237,247]
            widths = [.023,.026,.027,.028,.034,.039,.043,.039,.037,.036,.034,.034,.032,.029,.026,.022]
            heights = [.048,.059,.074,.082,.10,.126,.118,.123,.119,.10,.081,.073,.069,.056,.046,.039]
        else:
            positions = [87,93,103,116,129,143,156,169,182,195,207,219,230,240]
            widths = [.024,.026,.028,.033,.036,.035,.034,.035,.032,.031,.029,.025,.023,.02]
            heights = [.041,.052,.059,.079,.09,.093,.092,.084,.071,.061,.048,.045,.041,.039]
        for i,(x,w,h) in enumerate(zip(positions,widths,heights)):
            y = np.interp(x,([76,79,85,94,105,131,168,208,248] if up else [87,93,103,116,129,143,182,207,240]),
                          ([.028,.079,.121,.156,.176,.198,.225,.261,.304] if up else [.028,.074,.109,.126,.136,.143,.169,.187,.219]))
            p = P(x,np.interp(x,*np.array(LIP).T),y)
            row.append((p,w,h,.143,h*(.12+.09*np.sin(i*17)),min(.021,y*.125)))
        yield from crowns(row,up,k)

def head_detail(tr, p, color, height, grain, fold):
    # The side reference sees the eyelid almost edge-on. Reproject the
    # frontal eye study in its own local frame and use only skin outside
    # the palpebral fissure. The pupil and cornea move independently.
    import cv2
    from pathlib import Path
    if not hasattr(tr, "_lid_sheet"):
        path = Path(__file__).resolve().parents[3]/"References/dinos/trex/eye.png"
        image = cv2.imread(str(path)).astype("f")/255.
        image = cv2.resize(image,(660,371),interpolation=cv2.INTER_AREA)
        value = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        soft = cv2.GaussianBlur(value,(0,0),2.6)
        level = cv2.GaussianBlur(value,(0,0),11.)
        # Low-frequency illumination is from the game. Keep edge detail
        # and a little occlusion between the small grains in each fold.
        pigment = image*(.77+.23*.31/np.maximum(.17,level))[:,:,None]
        tr._lid_sheet = np.dstack((pigment,(value-soft)*.0034,(soft-level)*.006))
    ix = np.flatnonzero(np.abs(p[:,0]-EYE[0])<.245)
    if not len(ix):
        return
    q = p[ix].copy()
    q[:,1] = np.abs(q[:,1])
    e,a,f,u = tr.eye_frame
    q = (q-e)/tr.eye_r
    X, Y, Z = -(q@f), (q@a), (q@u)-.06
    radial = np.hypot(X/.97,Z/.577)
    # Light compression beyond the socket keeps the rings in the
    # reference on the sculpted lid, including the lateral canthus.
    gate = np.clip((3.53-np.hypot(1.48*X,Z))/.92,0.,1.)*np.clip((Y+.55)/.79,0.,1.)
    gate *= np.clip((2.02-Z)/.5,0.,1.)*np.clip((1.91-Y)/.52,0.,1.)
    g = np.where(gate>0)[0]
    if not len(g):
        return
    r = np.maximum(.001,radial[g])
    d = (1.089+.79*np.maximum(r-.92,0.))/r
    U = X[g]/.97*d
    V = Z[g]/.577*d
    sx = 316.+142.*U
    sy = 180.-61.*V-20.*U
    from dinokit.bake import sample
    coord = np.column_stack((sx,sy)).astype("f")
    patch = np.column_stack([sample(tr._lid_sheet[:,:,k],coord,cv2.BORDER_REFLECT_101)
                             for k in (slice(0,3),slice(3,5))])
    w = gate[g].astype("f")
    ids = ix[g]
    shadow = np.clip(.63+.44*(r-.87),.59,1.)
    color[ids] += w[:,None]*(patch[:,:3]*shadow[:,None]-color[ids])
    for name,value in ((grain,patch[:,3]),(fold,patch[:,4]),(height,patch[:,3]+patch[:,4])):
        name[ids] += w*(value-name[ids])

def fit_surface(vertices):
    """Match lip-edge separation to the arc swept by the resting mandible.

    In the casting there is a uniform slot, much wider near the hinge than
    the jaw can close. Confine the correction to the outer, supple lips.
    Keep the tongue, gums, tips of the teeth and submandibular plane clear.
    """
    from scipy.interpolate import PchipInterpolator
    v = vertices.copy()
    px = PX0-v[:,0]/M
    k = np.flatnonzero((px>45)&(px<280))
    t = px[k]
    line = (PY0-PchipInterpolator(*np.array(LIP).T)(t))*M
    delta = v[k,2]-line
    dist = np.abs(delta)
    def smooth(x):
        a = np.clip(x,0.,1.)
        return a*a*(3.-2.*a)
    # Smooth elastic profile, tapering into the cheeks past the last tooth.
    envelope = smooth((.117-dist)/.091)*smooth((278.-t)/24.)
    inner = (.141+.00139*(t-89))
    outer = smooth((np.abs(v[k,1])-inner+.043)/.084)
    correction = np.interp(t,[42,64,78,100,126,150,166,182,204,226,240,253,278],
                            [0,0,.001,.0017,.0038,.0051,.0076,.0091,.0100,.0105,.0109,.0103,.0089])
    # The smooth odd function has no jump across the hinge at x = 278.
    amount = correction*envelope*outer*np.tanh(delta/.008)
    v[k,2] -= amount
    return v
