"""Feathered dromaeosaur. Skin, scaled face, wing, toes and hooked claws."""
import numpy as np
from dinokit.sdf import evaluate, left
from dinos.common import islands
from .sculpt import D,P,S,M,PX0,PY0,EYE,LIP,BACK,F_PAD,H_PAD

SKIN,FRILL,HEAD,HORN,BEAK,HOOF,EYE_,MOUTH = range(8)
MOUTH_BGR = (.057,.087,.19)


def sizing(tr,v,coarse=1.):
    x,y,z = v.T
    px,py = D.pixels(v)
    y = np.abs(y)
    edge = np.full(len(v),.018)
    def refine(dist,near,falloff):
        np.minimum(edge, near + np.maximum(0,dist)*(.018-near)/falloff, out=edge)
    refine((px-244)*M,.009,.21)
    refine(np.hypot((px-164)*M,(py-234)*M)-.042,.0029,.125)
    refine(np.hypot((px-55)*M,(py-268)*M)-.023,.0031,.064)
    refine(np.maximum(np.abs((py-np.interp(px,*np.array(LIP).T))*M)-.017,(px-218)*M),.0042,.092)
    refine(z-.104,.0069,.13)
    refine(np.hypot((px-539)*M,(py-702)*M)-.058,.0039,.084)
    refine(np.hypot((px-506)*M,(py-465)*M)-.071+np.maximum(0,.467-y),.0056,.087)
    refine(x+2.015,.007,.22)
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
    r[px<290] = HEAD
    r[(f["hoof"].min(1)<.0017)&(py>372)] = HOOF
    y = f["depth"]
    inner = np.clip((.018+.00036*(px-51)-y)/.012,0,1)*np.clip((px-36)/7.,0,1)
    lining = (np.abs(f["lip"])<(.0057+.023*inner)) & (px<218)
    r[(f["ball"]<.0015) | lining] = MOUTH
    return r


def charts(tr,v,t):
    a = islands.Islands(v,t)
    p = a.p
    f = fields(tr,p)
    r = regions(tr,p,a.n,f)
    px,py = D.pixels(p)
    x,y,z = p.T
    a.add(np.ones(len(x),bool),"torso",pair=True)
    a.add(px>738,"tail",1,"cone",islands.under,P(1596,333),scale=.87)
    a.add(px<306,"cranium",0,pair=True,scale=1.07)
    a.add((px<234)&(f["lip"]>=0),"jaw",0,pair=True)
    wing = (px>353)&(px<570)&(py>326)&(py<512)&((np.abs(y)>.287)|((f["body"]-f["fore"]>.013)&(f["fore"]<f["hind"])))
    a.add(wing,"wing",1,"tube",islands.inside,scale=1.08,pair=True)
    a.add(wing & (py>428)&(np.abs(y)>.448),"hand",1,pair=True,scale=1.04)
    a.leg("hind",(px>404)&(px<704)&(py>430)&(f["body"]-f["hind"]>.024)&~wing,
          .292,H_PAD,S(621,0)[0])
    a.add((px>488)&(px<588)&(py>661)&(py<744)&(np.abs(y)<.132),"digit2",1,pair=True,scale=1.28)
    a.nails(f,r==HOOF)
    a.lining(f,r==MOUTH)
    return a.result()


def marks(f,r):
    return dict(nail=(r==HOOF),ridge=f["brow"],naris=f["naris"],
                temple=f["temple"],depth=f["depth"])


def tint(m,c):
    nail = np.array([.177,.172,.181],'f')
    c[m["nail"]] = .12*c[m["nail"]] + .88*nail
    ridge = np.clip((.005-m["ridge"])*215,0,1)
    c = c + ridge[:,None]*(np.array([.134,.331,.673],'f')-c)*.51
    nose = np.clip((.005-m["naris"])*275,0,1)*np.clip((.035-m["depth"])*101,0,1)
    ear = np.clip((.005-m["temple"])*272,0,1)*np.clip((.112-m["depth"])*142,0,1)
    return c*(1-np.maximum(.91*nose,.69*ear)[:,None])


def horn_masks(tr,v):
    return None


from dinos.common.dentition import crowns, enamel


def teeth(tr,k=1.):
    for up in (True,False):
        row = []
        for i,x in enumerate(np.linspace(45,193,16) if up else np.linspace(52,189,15)):
            y = np.interp(x,[45,49,56,70,97,135,168,195],[.006,.011,.014,.017,.024,.036,.048,.057])
            if not up:
                y -= .0074
            p = P(x,np.interp(x,*np.array(LIP).T),y)
            h = np.interp(x,[45,79,110,145,193],[.009,.014,.018,.016,.009])*(1. if up else .79)
            row.append((p,.0046+.0004*np.sin(i*7.),h,.027,.29*h,min(.0021,y*.14)))
        yield from crowns(row,up,k)


def head_detail(tr, p, color, height, grain, fold):
    """Two charts at grazing angles: the bridge of the snout and bare eyelids.

    The crest, eyelid, nostril and iris are separate moving surfaces. Only
    sample the exposed scales and the rim, excluding the photographed iris.
    """
    import cv2
    from pathlib import Path
    from dinokit.bake import sample
    ix = np.flatnonzero(p[:,0] > S(216,0)[0])
    if not len(ix):
        return
    if not hasattr(tr,"_orbital"):
        def layer(leaf, size):
            path = Path(__file__).resolve().parents[3]/"References/dinos/deinonychus"/leaf
            image = cv2.resize(cv2.imread(str(path)),size,interpolation=cv2.INTER_AREA).astype("f")/255.
            value = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            soft = cv2.GaussianBlur(value,(0,0),2.1)
            level = cv2.GaussianBlur(value,(0,0),11.)
            pigment = image*(.77+.23*.34/np.maximum(.17,level))[:,:,None]
            return np.dstack((pigment,(value-soft)*.00132,(soft-level)*.00235))
        tr._orbital = layer("eye.png",(650,366))
        tr._bridge = layer("hr/de_face.png",(850,478))

    def fade(v):
        x = np.clip(v,0.,1.)
        return x*x*(3.-2.*x)

    def transfer(sheet, x, y, weight, tint):
        g = np.flatnonzero(weight>0.)
        if not len(g):
            return
        ids = ix[g]
        a = np.column_stack((x[g],y[g])).astype("f")
        rgb = sample(sheet[:,:,:3],a,cv2.BORDER_REFLECT_101)
        relief = sample(sheet[:,:,3:],a,cv2.BORDER_REFLECT_101)
        w = weight[g]
        color[ids] += w[:,None]*(rgb*tint[g,None]-color[ids])
        for attr,t in ((grain,relief[:,0]),(fold,relief[:,1]),(height,relief.sum(1))):
            attr[ids] += w*(t-attr[ids])

    q = p[ix].copy()
    px,py = D.pixels(q)
    v = np.abs(q[:,1])
    width = np.interp(px,[30,60,92,139],[.013,.026,.034,.038])
    gate = fade((width-v)/.013)*fade((148.-px)/28.)*fade((283.-py)/19.)
    # Run along the centreline rather than directly down Z, keeping the
    # scale spacing above the nostrils close to the front reference.
    sx = 427.+q[:,1]*1130.
    sy = 380.-1.32*(px-32.)+.63*(py-270.)
    transfer(tr._bridge,sx,sy,gate,np.full(len(ix),.89))

    # Extinguish reflected side-chart markings in the recess of the naris.
    dx,dy = px-54.5,py-267.
    edge = np.hypot((.838*dx-.545*dy)/11.2,(.545*dx+.838*dy)/6.7)
    cavity = fade((1.43-edge)/.6)*fade((.037-v)/.009)
    color[ix] += cavity[:,None]*(np.array([.032,.044,.055])-color[ix])
    for attr in (grain,fold,height):
        attr[ix] *= 1.-.91*cavity

    e,a,f,u = tr.eye_frame
    q[:,1] = v
    q = (q-e)/tr.eye_r
    X,Y,Z = -(q@f),q@a,q@u-.039
    rad = np.hypot(X/1.02,Z/.739)
    gate = fade((2.44-np.hypot(X,1.12*Z))/.89)*fade((Y+.49)/.73)
    gate *= fade((1.79-Z)/.54)*fade((1.98-Y)/.52)
    # The upper and lower folds converge towards the beak.
    d = (1.052+.79*np.maximum(rad-.92,0.))/np.maximum(.001,rad)
    U,V = X/1.02*d,Z/.739*d
    sx = 322.+125.*U-15.*np.minimum(U,0.)**2
    sy = 172.-88.*V-20.*U
    transfer(tr._orbital,sx,sy,gate,np.clip(.55+.55*(rad-.87),.43,.95))


def fit_surface(vertices):
    from scipy.interpolate import PchipInterpolator
    v = vertices.copy()
    px = PX0-v[:,0]/M
    k = np.flatnonzero((px>24)&(px<220))
    t = px[k]
    line = (PY0-PchipInterpolator(*np.array(LIP).T)(t))*M
    delta = v[k,2]-line
    dist = np.abs(delta)
    def smooth(x):
        a = np.clip(x,0.,1.)
        return a*a*(3.-2.*a)
    envelope = smooth((.028-dist)/.021)*smooth((220.-t)/13.)
    inner = (.018+.00036*(t-51))
    outer = smooth((np.abs(v[k,1])-inner+.011)/.019)
    correction = np.interp(t,[30,49,91,143,194,215],[.0002,.00052,.0016,.00285,.00399,.00425])
    v[k,2] -= correction*envelope*outer*np.tanh(delta/.002)
    return v



from .plumage import plumage
