"""Measurements from the four-footed standing Astra plate and the same animal from above."""
SHARP = "ankylosaurus_skin.png"
STAND = "ankylosaurus_stand"
S = STAND+".png"
HIRES = {
    "ak_eye": (S, (80,374,207,462), "the little amber brown eye of an adult Ankylosaurus, viewed exactly from the side facing left", ", fine pebbled rings of the eyelid and a minute catchlight over a dark round pupil"),
    "ak_bill": (S, (25,406,126,512), "the curved closed horn beak and one round nostril of an Ankylosaurus in profile facing left", ", keep the tough beak lightly striated in the direction of growth, one nostril only, lips firmly closed"),
    "ak_horns": (S, (175,309,288,475), "the two short bony horns behind the eye of an Ankylosaurus, one pointing diagonally up and one nearly horizontal below it", ", preserve the shape of the short horn tips, fine longitudinal striations"),
    "ak_collar": (S, (224,309,365,555), "two collars of round bone buttons guarding an Ankylosaurus neck behind the cheek horn"),
    "ak_plates": (S, (334,225,974,470), "the side of the broad arched back of an Ankylosaurus, with oval buff shields of textured bone, each surrounded by a single dark crease"),
    "ak_belly": (S, (450,382,924,628), "the flank of an Ankylosaurus with tiny stone-like scales above a soft wrinkled ochre belly"),
    "ak_frontfoot": (S, (333,471,485,715), "the four blunt nails on a massive wrinkled elephantine front leg of an Ankylosaurus, facing left, seen slightly from in front"),
    "ak_thigh": (S, (809,375,1077,715), "one powerful hind leg, squat ankle, blunt nails and wrinkled knee of an Ankylosaurus in side view"),
    "ak_club": (S, (1370,343,1648,548), "the end of an Ankylosaurus tail club, side view. Dull ochre fused bony bosses above and below a single dark horizontal seam", ", fine old scuffs and natural hairline cracks on bone"),
    "ak_top": ("top.png", (360,189,998,746), "the broad armoured back of an Ankylosaurus exactly from above. Buff ovals of old bone in regular rows, big ones along the spine"),
    "ak_crown": ("top.png", (16,310,313,632), "the top of the triangular mosaic head of an Ankylosaurus facing left. Paired short horns behind the brow and jaws"),
    "ak_old": ("old_side.png", (85,240,620,565), "the left-facing head and massive shoulder of an old dark male Ankylosaurus with a faded healed scar, worn bone and faded horn tips"),
    "ak_face": ("front.png", (602,158,1068,477), "the head of a heavily armoured Ankylosaurus staring straight forward. Two small amber eyes, two round nostrils, closed curved beak and squat cheek horns", ", keep the beak closed and lightly striated")
}

# sheets.calm: size of a pore, share that is filled, lift of the brightness, contrast of the creases
SOFT = {"ak_face":(13,.9,5,.6)}
VIEWS = {
    STAND: ("side", .004412, (954.,713.)),
    "top": ("top", .004397, (953.,469.5)),
    "front": ("front", .002505, (835.,903.)),
    "back": ("back", .002165, (1023.,1099.)),
}
ERASE = {STAND:[(138,415.4,11,9),(62,439,6,7)], "top":[(131,391,20,11),(130,536,22,12),(78,413,12,10),(74,518,14,10)], "front":[(718,313,14,13),(951,313,14,13),(772,357,12,17),(899,357,12,17)],
         "head_front":[(637,472,44,44),(1407,472,44,44),(843,615,30,44),(1201,615,30,44)],
         "old_side":[(136,393,12,11),(60,415,7,9)]}


def identity(D):
    """The sculpture was measured on the standing sheet. These points of it must stay where they are."""
    from dinos.common.projection import profile
    return profile(D,[(27,466),(40,440),(50,505),(62,439),(56,491),(68,479),(80,474),(100,471),(117,471),(70,501),(100,503),
        (138,415),(125,415),(151,415),(138,405),(138,426),(100,440),(100,381),(140,364),(160,440),(170,400),(170,490),(195,430),(252,440),
        (246,328),(205,372),(215,390),(236,410),(330,470),(300,540),
        (420,600),(990,600),(960,460),(420,470),(650,560),(800,560),(650,520),(800,520),
        (1553,443),(1553,390),(1553,497),(1500,443),(1605,443),(1643,440),(1520,410),(1520,475)])


# The two sheets show the same rows of shields at different heights of the flank. The rows above SPLIT degrees are painted
# from the sheet from above, the rows below it from the side.
SPLIT = 48.
flank = lambda u,w: w>SPLIT or u<345 or u>1010
dorsal = lambda u,w: w<SPLIT or u<345 or u>1010


def share(v,top):
    """1 where a sheet may paint the back"""
    import numpy as np
    from .sculpt import D,BACK
    from .shields import angle
    if not hasattr(share,"body"):
        share.body = D.outline(BACK,2.06)
    w = angle(share.body,D,v)
    u = D.hip-v[:,0]/D.scale
    a = np.clip(.5+(SPLIT-w)/5,0,1)
    trunk = np.clip((u-345)/15,0,1)*np.clip((1010-u)/25,0,1)
    return 1-trunk*(1-(a if top else 1-a))


# Outlines of the large shields read from the sheets: centre, half axes, drop of the rear end (pixels), row of PLATES in degrees
SEEN = {
    STAND: [(407,370,36,17,-9,63),(515,345,52,21,-8,62),(645,325,53,23,-5,60),(748,344,42,20,-1,63),(848,333,35,18,-1,61),(945,354,36,16,6,62),(1032,381,25,14,7,64),
            (388,425,29,13,-9,84),(466,409,37,18,-2,85),(570,416,31,17,0,87),(676,409,35,18,-2,86),(759,410,21,12,0,87),(826,400,21,13,-2,84),(885,390,19,10,-1,80),
            (1104,370,33,15,7,42),
            (274,365,13,13,0,48),(279,399,12,16,0,68),(276,442,12,16,0,93),(269,481,9,12,0,117),
            (324,353,18,16,0,35),(327,395,17,21,0,61),(319,443,15,18,0,87),(310,482,10,13,0,106),(301,507,9,10,0,123)],
    "old_side": [(410,340,38,20,-12,63),(523,335,55,25,-8,62),(650,296,54,22,-5,60),(750,313,43,20,-1,63),(849,306,38,18,-2,61),(945,328,37,17,6,62),(1028,350,24,14,8,64),
            (387,393,27,14,-8,84),(472,378,39,19,-1,85),(575,387,35,18,0,87),(675,378,37,18,-1,86),(758,382,22,12,0,87),(825,374,23,14,-2,84),(884,363,17,11,-2,80),(1102,337,32,15,5,42),
            (278,340,13,12,0,48),(282,376,14,18,0,68),(280,418,12,16,0,93),(272,454,9,13,0,117),
            (329,324,17,16,0,35),(332,366,18,20,0,61),(320,416,16,19,0,87),(308,458,11,15,0,106),(300,488,9,10,0,123)],
    "top": [(403,467,38,24,0,0),(517,467,60,34,0,0),(653,467,65,35,0,0),(797,468,61,35,0,0),(925,468,53,33,0,0),(1028,467,38,25,0,0),(1106,467,32,22,0,0),
            (469,537,36,17,3,16),(565,549,39,18,1,16),(668,549,40,18,0,16),(770,551,44,18,1,16),(855,541,25,11,-2,16),(919,534,26,14,-3,16),
            (405,586,38,23,9,34),(520,616,57,31,6,34),(644,632,53,27,0,34),(753,633,44,23,0,34),(857,607,45,26,-10,34),(962,575,38,22,-9,37),(1042,546,30,19,-6,38),(1110,533,27,18,-5,42),
            (279,467,16,25,0,0),(276,528,14,22,0,26),(266,571,12,13,0,48),(331,466,19,39,0,0),(326,546,19,27,0,35),(311,594,16,17,0,61)]}


def plate_marks(sheet,view,shift=9,lift=.05,sides=(1,),zone=lambda u,w: True,move=lambda p: p):
    """Finds every osteoderm in a sheet. The projected ellipse of the sculpture slides over the picture until it holds the light
    bone inside and the dark crease on its border. Returns landmarks (point of the sculpture, pixel)."""
    import cv2, hashlib, json
    import numpy as np
    from dinokit import look, sheets
    from . import shields as A
    from .sculpt import D, BACK, build
    from dinokit.sdf import evaluate
    body = D.outline(BACK,2.06)
    tr = build()
    cam,scale,origin = view

    def outer(u,w,s):
        """point of the hide in the direction w: over a shoulder or a thigh it stands far out of the ribs"""
        lifts = np.linspace(0,.7,36)
        p = np.array([A.surface(body,D,u,w,s,k) for k in lifts])
        inside = np.flatnonzero(evaluate(tr.skin,p)<-.012)
        k = lifts[inside[-1]] if len(inside) else 0.
        return A.surface(body,D,u,w,s,k if k<.42 else 0.)
    C = look.camera(cam)
    im = cv2.imread(str(sheets.ROOT/"References/dinos/ankylosaurus"/f"{sheet}.png")).astype(np.float32)/255.
    # light yellow bone against the grey-brown hide
    g = cv2.GaussianBlur(im@np.array([.05,.55,.4],np.float32),(0,0),1.6)
    g = g/cv2.GaussianBlur(g,(0,0),34)
    line = np.clip(cv2.GaussianBlur(g,(0,0),6)-g,0,.25)            # the dark crease around a shield
    G = lambda p: look.project(move(np.atleast_2d(p)),C,scale,origin)[:,:2]
    out,scores = [],[]
    for s in sides:
        for k,(u,w,a,b,h,q) in enumerate(A.PLATES):
            if w==0 and s<0:
                continue
            c = A.surface(body,D,u,w,s)
            e = .4
            n = np.cross(A.surface(body,D,u+2,w,s)-A.surface(body,D,u-2,w,s),A.surface(body,D,u,w+e,s)-A.surface(body,D,u,w-e,s))
            n /= np.linalg.norm(n)
            if n@(c-[c[0],0,.9])<0:
                n = -n
            if n@C[2]<.42 or not zone(u,w):
                continue
            seen = min(SEEN.get(sheet,[]),key=lambda o: abs(o[0]-u)+8*abs(o[5]-w),default=None)
            if seen and abs(seen[0]-u)<14 and abs(seen[5]-w)<5:
                x,y,ra,rb,drop = seen[:5]
                m = 1. if s>0 else -1.
                mid = y if s>0 else 2*origin[1]-y
                out.append((move(np.atleast_2d(outer(u,w,s)))[0].tolist(),(x,mid)))
                for ph in np.linspace(0,2*np.pi,10,endpoint=False):
                    e = outer(u+a*np.cos(ph),w+b*np.sin(ph)+q*np.cos(ph),s)+n*.012
                    out.append((move(np.atleast_2d(e))[0].tolist(),(x+ra*np.cos(ph),mid+m*(rb*np.sin(ph)+drop*np.cos(ph)))))
                continue
            t = np.linspace(0,2*np.pi,40,endpoint=False)
            def rim(f,sa,sb):
                return G(np.array([A.surface(body,D,u+f*sa*a*np.cos(x),w+f*sb*b*np.sin(x)+q*np.cos(x)*f*sa,s) for x in t])+n*lift*.4)
            best = None
            def search(P,I,E,at,r,step):
                nonlocal best
                pin,pout,edge = np.vstack(P),np.vstack(I),np.vstack(E)
                for dy in np.arange(-r,r+.1,step):
                    for dx in np.arange(-r,r+.1,step):
                        o = at+[dx,dy]
                        f = lambda Q,g=g: cv2.remap(g,(Q[:,0]+o[0]).astype(np.float32),(Q[:,1]+o[1]).astype(np.float32),cv2.INTER_LINEAR)[:,0]
                        i,e = f(pin),f(pout)
                        l = np.sort(f(edge,line))
                        m = .8*(i.mean()-e.mean())-.2*i.std()+1.2*l[len(l)//5:].mean()-.0030*np.hypot(*o)-size
                        if best is None or m>best[0]:
                            best = (m,o,sa,sb)
            size,sa,sb = 0.,1.,1.
            search([rim(f,1,1) for f in (.25,.5,.72,.88)],[rim(1.16,1,1),rim(1.24,1,1)],[rim(1.03,1,1)],np.zeros(2),shift,1.)
            at = best[1]
            for sa in (.8,.9,1.,1.12,1.25):
                for sb in (.72,.85,1.,1.15,1.3):
                    size = .02*(abs(np.log(sa))+abs(np.log(sb)))
                    search([rim(f,sa,sb) for f in (.35,.6,.80,.90)],[rim(1.16,sa,sb),rim(1.24,sa,sb)],[rim(1.03,sa,sb)],at,4,1.)
            scores.append((k,s,best[0],*best[1]))
            if best[0]>.06:
                sa,sb = best[2:]
                out.append((move(np.atleast_2d(c+n*lift*.7))[0].tolist(),tuple((G(c+n*lift*.7)[0]+best[1]).tolist())))
                for ph in np.linspace(0,2*np.pi,8,endpoint=False):
                    at = lambda ka,kb: A.surface(body,D,u+ka*a*np.cos(ph),w+kb*b*np.sin(ph)+q*np.cos(ph)*ka,s)+n*lift*.4
                    p = at(1.,1.)
                    if n@C[2]>.55 or ph in (0,np.pi):
                        out.append((move(np.atleast_2d(p))[0].tolist(),tuple((G(at(sa,sb))[0]+best[1]).tolist())))
    return out,scores


def toes(sheet_f,sheet_h):
    """nails of the near side: pixel of the sheet for each toe that it shows"""
    from .sculpt import F_PAD,H_PAD,FORE_TOES,HIND_TOES
    out = []
    for pad,rows,px in ((F_PAD,FORE_TOES,sheet_f),(H_PAD,HIND_TOES,sheet_h)):
        for (dx,dy,w,h),q in zip(rows,px):
            if q:
                out.append(([pad[0]+dx*.985,pad[1]+dy*.985,h*.5],q))
    return out


def cached_marks(name,make,*more):
    """landmarks of the shields, searched again only when the sculpture has changed"""
    import json
    from pathlib import Path
    from dinokit import sheets
    cache = sheets.ROOT/f"Assets/build/dinos/ankylosaurus/marks_{name}.json"
    deps = [Path(__file__).parent/n for n in ("shields.py","sculpt.py","refs.py",*more)]
    if not cache.exists() or cache.stat().st_mtime<max(d.stat().st_mtime for d in deps):
        cache.parent.mkdir(parents=True,exist_ok=True)
        cache.write_text(json.dumps(make()[0]))
    return [(p,tuple(q)) for p,q in json.loads(cache.read_text())]


def SOURCES():
    import numpy as np
    from .sculpt import D,P,EYE,UPPER,LOWER,F_PAD
    from dinos.common.projection import projection,bilateral
    found = dict(side=cached_marks("side",lambda: plate_marks(STAND,VIEWS[STAND],zone=flank)),
                 top=cached_marks("top",lambda: plate_marks("top",VIEWS["top"],shift=9,sides=(1,-1),zone=dorsal)))
    mark = found.get
    face = bilateral(835.,[
        (EYE,(951,313)),(P(60,439,.205),(899,357)),(P(39,438,0.),(835,350)),(P(77,473,.188),(908,406)),
        (P(51,506,0.),(835,467)),(UPPER,(1031,187)),(LOWER,(1077,376)),(P(196,352,.21),(950,216)),(P(222,392,.37),(1003,270)),
        (P(192,410,.43),(1003,322)),(P(200,460,.44),(1003,384)),(P(200,349,0.),(835,204)),(P(150,361,0.),(835,232)),
        (P(110,377,0.),(835,267)),(P(70,401,0.),(835,316)),(P(106,398,.27),(905,290)),(P(138,394,.34),(957,283)),
        (P(85,500,.17),(893,452)),(P(110,503,.0),(835,486)),(P(112,470,.33),(962,408))])
    fr = bilateral(835.,[
        (P(415,610,.55),(1072,700)),(P(415,610,.96),(1252,650)),(P(430,470,1.0),(1200,480)),
        (P(300,545,0.),(835,560)),(P(420,588,0.),(835,650)),(P(620,621,0.),(835,722))]+toes(((1048,877),(1101,877),(1160,877),(1211,877),None),()))
    # seen from behind the left side of the animal is on the left
    bk = bilateral(1023.,[
        (P(1646,442,0.),(1023,667)),(P(1600,378,0.),(1023,530)),(P(1600,505,0.),(1023,790)),(P(1610,442,.27),(886,667)),
        ([H_BACK,.818,.03],(646,1092)),([H_BACK,.60,.6],(736,800)),([H_BACK,1.06,.6],(546,800))])
    return dict(
        side=projection(VIEWS[STAND],STAND,identity(D)+toes((None,(367,699),(386,697),(414,697),(441,697)),(None,(937,697),(967,697),(1004,697)))+mark("side"),lambda v,n,r: share(v,False),mirror=True,reach=(20,14,9,6),grazing=lambda v,n,r: np.where(r==1,-.02,.20),smooth=[60,30,10,2.5],
            through=lambda v,n,r:.62*(v[:,2]<1.0)),
        face=projection(("front",.002505,(835.,866.)),"front",face,lambda v,n,r:(v[:,0]>2.98)*(1+.8*(r==4)),.92,False,trust=lambda v,n,r:(r==4)&(n[:,0]>.25)&(v[:,0]>3.9)),
        front=projection(VIEWS["front"],"front",fr,lambda v,n,r:(v[:,0]<2.75)&(v[:,2]<1.05)&((v[:,0]>1.9)|(v[:,2]<.75)&(v[:,0]>.8)),.80),
        back=projection(VIEWS["back"],"back",bk,rear,.80,False),
        top=projection(VIEWS["top"],"top",top_marks(P,UPPER,LOWER)+mark("top"),lambda v,n,r:(v[:,2]>.88)*share(v,True)*crown(v,n),.95,reach=(24,16,10,7),smooth=[60,30,10,2.5]))


H_BACK = -.36


def rear(v,n,r):
    """legs from behind, and the club with a long fade into the sheet from the side"""
    import numpy as np
    club = np.clip((-2.50-v[:,0])/.34,0,1)*np.clip((-n[:,0]-.25)/.45,0,1)
    leg = (v[:,2]<1.0)&(v[:,0]>-.7)&(v[:,0]<.3)
    return np.maximum(club,leg*1.)*(r!=5)


def crown(v,n):
    """From above only the roof of the skull is taken, not the brow with its foreshortened eye."""
    import numpy as np
    head = np.clip((v[:,0]-3.09)/.05,0,1)
    roof = np.clip((n[:,2]-.80)/.1,0,1)*np.clip((.33-.20*np.clip((v[:,0]-3.55)/.5,0,1)-np.abs(v[:,1]))/.04,0,1)
    return 1-head*(1-roof)


def top_marks(P,UPPER,LOWER):
    a = [(P(27,466,0.),(20,469.5)),(UPPER,(245,554)),(LOWER,(236,617)),(P(196,372,.33),(195,525)),(P(60,439,.205),(74,518)),
         (P(138,412,.38),(125,537)),(P(40,438,0.),(39,469.5)),(P(180,351,0.),(150,467)),(P(1646,442,0.),(1645,470)),(P(1552,385,.0),(1555,466)),(P(1555,442,.42),(1565,570))]
    return [([x,s*y,z],(u,469.5+(v-469.5)*s)) for (x,y,z),(u,v) in a for s in (1,-1)]


def patches():
    """clean samples of hide without shields, cut from the pictures of the skin and of the flank"""
    import cv2
    from dinokit import sheets
    root = sheets.ROOT/"References/dinos/ankylosaurus"
    out = sheets.ROOT/"Assets/build/dinos/ankylosaurus/crops"
    out.mkdir(parents=True,exist_ok=True)
    skin,belly = out/"tile_skin.png",out/"tile_belly.png"
    if not skin.exists():
        a = cv2.imread(str(root/SHARP))
        h,w = a.shape[:2]
        n = min(int(.60*w),int(.60*h))
        cv2.imwrite(str(skin),a[h-n:,w-n:])
    if not belly.exists():
        a = cv2.imread(str(root/"hr/ak_belly.png"))
        h,w = a.shape[:2]
        n = int(.24*h)
        cv2.imwrite(str(belly),a[int(.63*h):int(.63*h)+n,int(.33*w):int(.33*w)+n])
    return skin,belly


def tiles(j):
    from dinos.common.projection import tiled_skin
    skin,belly = patches()
    return tiled_skin(j,skin,.36,(belly,.30))


CLOSE = {
    "head":((90,0),(3.30,0,1.27),1.75),"head34":((45,6),(3.35,0,1.27),1.75),"headfront":((3,2),(3.4,0,1.25),1.65),"eye":((62,3),(3.6,.35,1.31),.55),
    "muzzle":((62,0),(3.9,.05,1.12),.62),"plates":((70,38),(1.1,.6,1.8),2.2),"rim":((80,20),(1.34,1.1,1.7),.8),"forefoot":((50,8),(2.5,.76,.25),1.3),
    "hindfoot":((62,8),(-.05,.82,.3),1.5),"club":((100,10),(-2.5,0,1.2),1.9),"rear":((150,18),(-1.2,0,1.2),4.5),"flank":((90,2),(.6,1.2,.9),1.6)}
