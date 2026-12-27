"""Charting, colour, small details and pale dorsal quills."""
import numpy as np
from dinokit.sdf import evaluate, left
from dinos.common import islands
from .sculpt import D,P,S,M,PX0,PY0,EYE,LIP,BACK,F_PAD,H_PAD,RIM

SKIN,FRILL,HEAD,HORN,BEAK,HOOF,EYE_,MOUTH = range(8)
MOUTH_BGR = (.073,.088,.155)


def sizing(tr,v,coarse=1.):
    x,y,z = v.T
    px,py = D.pixels(v)
    edge = np.full(len(v),.033)
    def refine(dist,near,falloff):
        np.minimum(edge, near + np.maximum(0,dist)*(.033-near)/falloff, out=edge)
    refine((px-297)*M,.016,.224)
    refine(np.hypot((px-183)*M,(py-223)*M)-.058,.0047,.156)
    refine(np.hypot((px-76)*M,(py-263)*M)-.054,.0055,.12)
    refine(np.maximum(np.abs((py-np.interp(px,*np.array(LIP).T))*M)-.02,(px-220)*M),.007,.122)
    refine(np.abs((py-np.interp(px,[56,126,185,253,300],[262,219,194,194,160]))*M)
           +np.maximum(0,(px-300)*M)-.049,.008,.142)
    refine(z-.082,.0125,.164)
    refine(np.hypot((px-443)*M,(py-591)*M)-.094,.0061,.162)
    refine(np.hypot((px-741)*M,(py-777)*M)-.043,.008,.114)
    refine(x+2.406,.01,.35)
    return (coarse*edge).astype('f')


def fields(tr,v):
    f = islands.fields(tr,v)
    px,py = D.pixels(v)
    from scipy.interpolate import PchipInterpolator
    f["lip"] = (py-PchipInterpolator(*np.array(LIP).T)(px))*M
    for name,obj in [("naris",tr.nostril),("temple",tr.ear)]:
        f[name] = evaluate(lambda p: obj(left(p)),v)
    f["depth"] = np.abs(v[:,1])
    f["beak"] = ((px-92)*M+.35*(271-py)*M)
    f["vault"] = (py-np.interp(px,[56,126,185,253,300],[262,219,194,194,160]))*M
    f["rim"] = np.minimum.reduce([np.linalg.norm(np.column_stack((v[:,0],f["depth"],v[:,2]))
                               - P(x,z,y),axis=1)-r for x,z,y,r in RIM]).astype("f")
    return f


def regions(tr,v,n,F=None):
    f = F or fields(tr,v)
    px,py = D.pixels(v)
    r = np.full(len(v),SKIN)
    r[px<301] = HEAD
    r[(f["vault"]<.002) & (px>126)&(px<303)] = HORN
    r[(f["beak"]<0) & (py>267)] = BEAK
    r[(f["hoof"].min(1)<.0035) & (v[:,2]>.003)] = HOOF
    y = f["depth"]
    inner = np.clip((.046+.00064*(px-69)-y)/.019,0,1)*np.clip((px-70)/11.,0,1)
    lining = (np.abs(f["lip"])<(.0082+.03*inner)) & (px<218)
    r[(f["ball"]<.0026) | lining] = MOUTH
    return r


def charts(tr,v,t):
    a = islands.Islands(v,t)
    p = a.p
    f = fields(tr,p)
    r = regions(tr,p,a.n,f)
    px,py = D.pixels(p)
    x,y,z = p.T
    a.add(np.ones(len(x),bool),"torso",pair=True)
    a.add(px>899,"tail",1,"cone",islands.under,P(1639,332),scale=.81)
    a.add(px<305,"skull",0,pair=True,scale=1.09)
    a.add((px<282)&(f["lip"]>=0),"jaw",0,pair=True)
    a.add((px>368)&(px<523)&(py>425)&(f["body"]-f["fore"]>.023),
          "forearm",1,"tube",islands.inside,scale=1.38,pair=True)
    a.add((px>392)&(px<488)&(py>557),"fingers",1,pair=True,scale=1.64)
    a.leg("hind",(px>534)&(px<882)&(py>448)&(f["body"]-f["hind"]>.039),
          .179,H_PAD,S(746,0)[0])
    a.nails(f,r==HOOF)
    a.lining(f,r==MOUTH)
    return a.result()


def marks(f,r):
    return dict(nail=(r==HOOF),bill=(r==BEAK),rim=f["rim"],naris=f["naris"],
                temple=f["temple"],depth=f["depth"],vault=f["vault"])


def tint(m,c):
    nail = np.array([.199,.224,.252],'f')
    c[m["nail"]] = .17*c[m["nail"]] + .83*nail
    c[m["bill"]] = .51*c[m["bill"]] + .49*np.array([.161,.186,.23],'f')
    rim = np.clip((.008-m["rim"])*118,0,1)
    c = c + rim[:,None]*(np.array([.343,.436,.553],'f')-c)*.39
    nose = np.clip((.006-m["naris"])*175,0,1)*np.clip((.095-m["depth"])*60,0,1)
    ear = np.clip((.006-m["temple"])*170,0,1)*np.clip((.204-m["depth"])*52,0,1)
    return c*(1-np.maximum(.92*nose,.56*ear)[:,None])


def horn_masks(tr,v):
    return None


def teeth(tr,k=1.):
    return ()


def enamel(normal, albedo, properties):
    """Reuse the oral atlas gutter for the narrow cornified dorsal shafts."""
    n = len(normal)
    y,x = np.mgrid[0:int(.122*n),0:n]
    h = np.clip(((len(y)-y)/n-.026)/.071,0,1)
    w = x/n*2*np.pi
    streak = np.sin(w*71+h*2)+.48*np.cos(w*161-h)+.36*np.sin(w*307+h*12)
    v = np.clip((h+.08)*1.21,0,1)
    albedo[-len(y):] = np.array([53.,73.,86.])+v[...,None]*np.array([94.,105.,115.])+streak[...,None]*5.7
    normal[-len(y):] = np.stack([255+0*h,128+h*2,128+streak*6],2).astype('u1')
    properties[-len(y):] = np.stack([135+21*(1-v),155+95*v,0*v,0*v,126+streak*7,248+0*v,0*v],2)


def head_detail(tr, p, color, height, grain, fold):
    """Transfer skin just outside the palpebral fissure. The independent
    cornea and moving lids cover the iris throughout their range of motion."""
    import cv2
    from pathlib import Path
    from dinokit.bake import sample
    ix = np.flatnonzero(p[:,0] > S(254,0)[0])
    if not len(ix):
        return
    if not hasattr(tr,"_orbital"):
        def layer(leaf, size):
            path = Path(__file__).resolve().parents[3]/"References/dinos/pachycephalosaurus"/leaf
            image = cv2.resize(cv2.imread(str(path)),size,interpolation=cv2.INTER_AREA).astype("f")/255.
            value = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            soft = cv2.GaussianBlur(value,(0,0),2.1)
            level = cv2.GaussianBlur(value,(0,0),11.)
            pigment = image*(.77+.23*.34/np.maximum(.17,level))[:,:,None]
            return np.dstack((pigment,(value-soft)*.00154,(soft-level)*.00269))
        tr._orbital = layer("eye.png",(650,366))
        tr._muzzle = layer("hr/pc_bill.png",(850,478))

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

    # The frontal and side sheets disagree on the width of the beak.
    # Transfer clean scales from beside the nostril across the oblique
    # bridge, without either photographed opening. Keep the physical nare.
    u = (px-68.)*.53 + (v-.049)*276.
    z = py-258. + .24*(px-68.)
    blend = fade((.085-v)/.021)*fade((87.-px)/15.)*fade((px-48.)/9.)
    blend *= fade((279.-py)/8.)*fade((py-233.)/12.)
    blend *= fade((py-237.+.46*(px-77.))/11.)
    sx = 314.+4.33*u
    sy = 231.+4.54*z
    transfer(tr._muzzle,sx,sy,blend,np.full(len(ix),.89))

    # A thin soft border separates the grain of the bill from the cheek.
    dx,dy = px-74.7,py-263.4
    edge = np.hypot((.81*dx-.59*dy)/8.5,(.59*dx+.81*dy)/5.7)
    cavity = fade((1.41-edge)/.61)*fade((.089-v)/.014)
    color[ix] += cavity[:,None]*(np.array([.038,.052,.068])-color[ix])
    for attr in (grain,fold,height):
        attr[ix] *= 1.-.91*cavity

    e,a,f,u = tr.eye_frame
    q[:,1] = v
    q = (q-e)/tr.eye_r
    X,Y,Z = -(q@f),q@a,q@u-.07
    rad = np.hypot(X/.933,Z/.677)
    gate = fade((2.26-np.hypot(X,1.12*Z))/.85)*fade((Y+.49)/.73)
    gate *= fade((1.77-Z)/.5)*fade((1.96-Y)/.52)
    d = (1.094+.78*np.maximum(rad-.92,0.))/np.maximum(.001,rad)
    U,V = X/.933*d,Z/.677*d
    sx = 335.+108.*U-10.*np.minimum(U,0.)**2
    sy = 171.-73.*V-17.*U
    transfer(tr._orbital,sx,sy,gate,np.clip(.59+.53*(rad-.87),.47,.96))


def fit_surface(vertices):
    """The mandible closes by 1.35 degrees. Narrow the supplementary
    cast clearance progressively near the hinge, including at the beak."""
    from scipy.interpolate import PchipInterpolator
    v = vertices.copy()
    px = PX0-v[:,0]/M
    k = np.flatnonzero((px>48)&(px<220))
    t = px[k]
    line = (PY0-PchipInterpolator(*np.array(LIP).T)(t))*M
    delta = v[k,2]-line
    dist = np.abs(delta)
    def smooth(x):
        a = np.clip(x,0.,1.)
        return a*a*(3.-2.*a)
    envelope = smooth((.054-dist)/.036)*smooth((220.-t)/9.)
    inner = (.046+.00064*(t-69))*smooth((t-70)/11.)
    outer = smooth((np.abs(v[k,1])-inner+.02)/.031)
    correction = np.interp(t,[48,62,81,118,151,188,216],
                           [0,.00128,.00158,.00304,.00452,.00569,.00567])
    v[k,2] -= correction*envelope*outer*np.tanh(delta/.0039)
    return v


def dermal(j,sk,skin,lod):
    """The short sweep of cornified filaments along the tail. Anchor each
    shaft to the actual displaced skin of that LOD. Inherit the barycentric
    mix of the three root weights so bends do not leave floating quills."""
    from dinokit import native, rig, mesh
    from scipy.interpolate import PchipInterpolator
    rng = np.random.default_rng(8553)
    count = 65
    u = np.linspace(789,1566,count)+rng.normal(0,2.1,count)
    y = rng.normal(0,.0056,count)
    h = PchipInterpolator(*np.asarray(BACK).T[:2])(u)
    roots = j.shape(np.array([P(a,c,b) for a,b,c in zip(u,y,h)]),False).astype("f")
    v,n,uv,t,s,idx,w = skin
    bvh = native.BVH(v,t)
    base,tri,bc = bvh.closest(roots)
    assert np.max(np.linalg.norm(base-roots,axis=1))<.035
    weights = np.zeros((count,len(sk)),np.float32)
    np.add.at(weights,(np.arange(count)[:,None,None],idx[t[tri]]),w[t[tri]]*bc[:,:,None])
    I,W = rig.limit(weights,8)

    rings,sides = [(8,8),(5,5),(4,4)][lod]
    V,U,T,J = [],[],[],[]
    for i,(p,u0) in enumerate(zip(base,u)):
        scale = np.interp(u0,[790,940,1122,1320,1425,1565],[.14,.6,1.,.763,.475,.13])
        size = scale*rng.uniform(.49,1.14)*(.82 if j.var else 1.)
        length = .124*size
        height = rng.uniform(.048,.09)*size
        yaw = rng.normal(0.,.144)
        thick = rng.uniform(.0028,.0048) * (.7+scale*.33)
        if lod==2 and size<.48:
            continue
        start = len(V)
        for j0,f in enumerate(np.linspace(0.,1.,rings)):
            rise = 1.52*f-.52*f*f
            curve = .71*f+.29*f*f
            off = np.array([-length*curve,length*yaw*curve,(height+.009)*rise-.009])
            tangent = np.array([-length*(.71+.58*f),length*yaw*(.71+.58*f),(height+.009)*(1.52-1.04*f)])
            tangent /= np.linalg.norm(tangent)
            a = np.cross(tangent,[1.,0.,0.])
            a /= np.linalg.norm(a)
            b = np.cross(tangent,a)
            for k,phi in enumerate(np.arange(sides)*2*np.pi/sides):
                radius = thick*(1.-f*.92)**1.11
                V.append(p+off+radius*(a*np.cos(phi)+b*np.sin(phi)))
                J.append(i)
                U.append([.492+.42*np.cos(phi),.026+.07*f])
                if j0:
                    m = start + sides*(j0-1)+k
                    q = start + sides*(j0-1)+(k+1)%sides
                    T.extend([[m,q,m+sides],[m+sides,q,q+sides]])
        for k in range(1,sides-1):
            m = start+sides*(rings-1)
            T.extend([[start,start+k+1,start+k],[m,m+k,m+k+1]])
    V,T,U = np.array(V,'f'),np.array(T,'i'),np.array(U,'f')
    print("  caudal shafts",len(set(J)),len(T),"faces")
    return [(V,mesh.vertex_normals(V,T),U,T,2,I[J],W[J])]
