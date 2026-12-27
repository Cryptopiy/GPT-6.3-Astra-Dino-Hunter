"""Ankylosaurus. Sections taken from the calibrated Astra study side.png,
top.png, bottom.png and the front and back on sheet.png. Dimensions in metres.
The back plates are part of the continuous living skin, not floating ornaments.
"""
import numpy as np
from curves import curve

from form import Plate
NAME, FOLDER = "Ankylosaurus", "ankylosaurus"
PPM, OX, GZ = 229., 752., 670.
REF = Plate(PPM,OX,GZ)

def S(u, v=None):
    x = (OX - np.asarray(u, float)) / PPM
    return x if v is None else np.stack((x, (GZ - np.asarray(v, float)) / PPM), -1)

def P3(u, v, y):
    return np.array([S(u), y, (GZ - v) / PPM])

# Station, dorsal and ventral contours, half width, widest row, exponents
# above and below the widest point. The plate keel stands above the envelope.
BODY = [
 (188,414,509,.330,455,2.,2.),(232,403,521,.394,456,2.,2.05),
 (263,391,528,.438,452,2.,2.12),(293,381,536,.52,447,2.1,2.2),
 (334,363,552,.64,442,2.14,2.31),(381,347,569,.734,438,2.21,2.28),
 (428,335,579,.794,436,2.2,2.26),(487,318,585,.88,434,2.16,2.23),
 (544,306,587,.927,433,2.17,2.26),(617,298,585,.976,428,2.19,2.27),
 (689,291,579,.984,422,2.16,2.21),(752,295,571,.946,419,2.12,2.18),
 (797,300,563,.875,414,2.11,2.13),(843,308,555,.749,415,2.1,2.12),
 (894,316,540,.621,416,2.09,2.1),(956,333,522,.486,423,2.06,2.11),
 (1026,357,507,.367,431,2.02,2.07),(1090,378,499,.283,439,2.02,2.06),
 (1155,397,493,.218,446,2.,2.05),(1210,410,489,.177,451,2.,2.03),
 (1280,421,487,.15,455,2.,2.),(1330,428,486,.141,457,2.,2.),
 (1382,433,486,.134,460,2.,2.),(1440,439,486,.129,462,2.,2.),
 (1490,442,486,.126,464,2.,2.),(1515,441,486,.124,463,2.,2.),
 (1556,439,488,.126,464,2.,2.),(1594,438,489,.102,464,2.,2.),
 (1627,448,480,.054,464,2.,2.)
]

def section(rows):
    a = np.array(rows,float)
    def val(i):
        return curve(S(a[:,0]), (GZ - a[:,i]) / PPM if i in (1,2,4) else a[:,i])
    return tuple(val(i) for i in range(1,7))

def loft(rows,cap):
    from sdf import loft_x
    return loft_x(*section(rows),rng=(S(rows[-1][0]), S(rows[0][0])),cap=cap)

def unit(x):
    return x / max(np.linalg.norm(x),1.e-9)


def mantle_frame(U, v, section_at):
    # v measured from midline down the huge arch on either side.
    def at(x,a):
        up,_,w,z,e,_ = (float(f(x)) for f in section_at)
        return np.array([x,w*np.sign(np.sin(a))*abs(np.sin(a))**(2/e),
                         z + (up-z)*np.sign(np.cos(a))*abs(np.cos(a))**(2/e)])
    x = float(S(U))
    tx = unit(at(x+.003,v) - at(x-.003,v))
    ty = unit(at(x,v+.003) - at(x,v-.003))
    n = unit(np.cross(tx,ty))
    return at(x,v), np.array([tx,np.cross(n,tx),n])

def tile(M, tag, center, frame, radii, k, keel=.29, point=.14):
    # A lenticular bony core whose upper half rises to a blunt keel.
    # A broader footprint than apex protects the root during neck flexion.
    def signed(x,y,z):
        d = (x - center[0], y - center[1], z - center[2])
        u,v,w = (sum(float(a)*b for a,b in zip(row,d))/r for row,r in zip(frame,radii))
        peak = w.clamp(0,1.05)
        crown = (w + peak*keel*v.abs()).abs()
        return (u+peak*point)**2 + (v*(1.+.06*peak))**2 + crown**2 - 1.
    extent = np.abs(frame.T) @ (np.array(radii) * (1.3,1.15,1.2))
    M.add(tag,signed,(center-extent,center+extent),k)

def plates(M):
    from sdf import ellipsoid
    rng = np.random.default_rng(1082)
    s = section(BODY)
    # First two rows are curved half rings over the short neck. A dorsal file
    # and four ranks on each side diverge at the withers, converge at the rump.
    rows = [276,321,375,434,497,562,631,699,769,834,895,951,999,1045,1087,1125,1160,1192,1220,1244]
    for i,base in enumerate(rows):
        last = i+1 == len(rows)
        pitch = rows[i+1]-base if not last else 24.
        neck = i<2
        n = 3 if neck else 4 if i<10 else 3 if i<13 else 2 if i<17 else 1
        radius = np.interp(base,[276,380,560,775,898,1045,1120,1244],[.078,.075,.069,.08,.062,.047,.034,.023])
        arc = np.interp(base,[276,380,560,761,851,951,1045,1155,1244],[.77,1.087,1.272,1.251,1.009,.774,.532,.32,.201])
        for j in range(n+1):
            t = j / n
            edge = (j == n)
            a = (1.525 if neck else 1.49 if base<850 else 1.39) * t
            q = base + (t*t*(-9 if neck else 12.)) + (rng.uniform(-1.6,1.6) if j else 0)
            p,frame = mantle_frame(q,a,s)
            rx = pitch / PPM * (.508 if neck else .437)
            ry = arc / n * (.474 if neck else .372 - .086*t*t)
            if edge:
                rx *= 1.14
                ry *= 1.12
            rz = radius * (1.68 if edge and not neck else 1.) * rng.uniform(.92,1.05)
            tile(M,"scute",p-frame[2]*(.008 if edge else .006), frame,
                 (rx,ry,rz), min(.025,rz*.36),.44 if edge else .305, .22 if edge else .07)
            if j<n and not neck and i<14:
                # Small secondary ossicles remain irregular, leaving a soft hinge
                # between larger plates. Mirroring keeps the axial identity intact.
                p2,B = mantle_frame(q+pitch*rng.uniform(.31,.56), a+1.48/n*.52,s)
                r = min(rx*.36,ry*.47)*rng.uniform(.72,1.05)
                M.add("button",ellipsoid(p2-B[2]*r*.27,(r,r*.83,r*.82),B.T),
                      (p2-r*1.63,p2+r*1.63),r*.49)

def club(M):
    from sdf import ellipsoid
    p=P3(1566,464,.126)
    # Central fused boss and paired osteoderms seen edge-on in profile.
    M.add("club",ellipsoid(P3(1560,464,0),(.268,.214,.148)),(p-.41,p+.41),.047)
    M.add("club",ellipsoid(p,(.259,.161,.178)),(p-.32,p+.32),.041)
    tip=P3(1622,464,.037)
    M.add("club",ellipsoid(tip,(.04,.037,.046)),(tip-.09,tip+.09),.018)


# side row; proximal/distal silhouette; inner/outer edges in front view
FORE = [
 (360,367,427,.451,.722),(403,342,455,.424,.789),(438,327,465,.445,.855),
 (460,322,469,.455,.919),(491,330,467,.458,.977),(519,345,467,.481,.987),
 (542,366,469,.496,.973),(560,375,471,.505,.939),(578,380,465,.514,.911),
 (600,378,457,.522,.897),(616,376,450,.525,.893),(628,372,443,.522,.886),
 (641,366,439,.516,.895),(650,363,441,.509,.905),(661,362,443,.502,.911),
 (668,364,442,.511,.903),(675,371,438,.522,.887)]
HIND = [
 (340,688,794,.431,.742),(386,677,809,.389,.828),(421,668,815,.374,.898),
 (455,663,814,.398,.955),(488,658,807,.413,.973),(518,656,803,.426,.984),
 (542,667,792,.447,.973),(557,679,792,.477,.966),(576,694,799,.498,.945),
 (600,712,798,.523,.914),(619,715,793,.536,.901),(632,711,789,.533,.900),
 (646,704,791,.522,.914),(656,701,792,.515,.927),(665,700,789,.521,.923),
 (675,712,784,.543,.901)]
FORE_C,HIND_C = P3(401,670,.719),P3(746,670,.726)
FORE_T = [(-67,.78),(-33,.93),(-1,1.),(31,.96),(64,.82)]
HIND_T = [(-42,.99),(-1,1.08),(39,1.)]

def legs(M):
    from sdf import tube,loft_z,ellipsoid
    for tag,rows,c,toes in (("foreleg",FORE,FORE_C,FORE_T),("hindleg",HIND,HIND_C,HIND_T)):
        A=np.array(rows)
        def val(i):
            return curve((GZ-A[:,0])/PPM,S(A[:,i]) if i<3 else A[:,i])
        f=loft_z(*(val(i) for i in [1,2,3,4]),rng=(-.1,(GZ-rows[0][0])/PPM),cap=(.02,.37))
        soft=lambda x,y,z:.039+.17*((z-.35)/.8).clamp(0,1)
        M.add(tag,f,((S(A[:,2].max()),.31,-.02),(S(A[:,1].min()),1.,1.54)),soft)
        if tag=="foreleg":
            j=P3(447,549,.733)
            M.add(tag,ellipsoid(j,(.139,.181,.161)),(j-.31,j+.31),.117)
        else:
            j=P3(689,523,.741)
            M.add(tag,ellipsoid(j,(.17,.239,.21)),(j-.33,j+.33),.132)
            j=P3(778,611,.73)
            M.add(tag,ellipsoid(j,(.102,.14,.12)),(j-.23,j+.23),.071)
        for a,s in toes:
            d=np.array([np.cos(np.radians(a)),np.sin(np.radians(a)),0.])
            e=d*(.177 if tag=="foreleg" else .181)
            r=s*(.059 if tag=="foreleg" else .073)
            core=tube([c+e*.42+[0.,0.,.144],c+e*.78+[0.,0.,.094],c+e+[0.,0.,.055]],
                      [r*1.35,r*1.17,r])
            M.add(tag,core,core.box,.028,raw=True)
            p=c+e*1.13+[0.,0.,r*.68]
            R=np.array([d,[-d[1],d[0],0.],[0.,0.,1.]]).T
            M.add("nail",ellipsoid(p,(r*.86,r*.788,r*.94),R),(p-.13,p+.13),.006)


HEAD = [
 (51,464,503,.114,484,2.,2.),(60,447,517,.169,483,2.,2.2),
 (72,440,523,.219,480,2.,2.25),(91,430,524,.272,476,2.1,2.25),
 (116,417,522,.322,469,2.13,2.22),(145,405,520,.36,461,2.09,2.24),
 (168,398,521,.391,455,2.18,2.30),(194,389,520,.426,450,2.18,2.30),
 (214,384,522,.442,448,2.17,2.36),(242,383,524,.424,446,2.14,2.30),
 (262,397,518,.395,448,2.,2.20),(286,409,508,.305,448,2.,2.)]
UPPER = [
 (36,472,507,.065,491,1.9,1.8),(42,466,513,.113,490,2.,1.72),
 (49,456,522,.139,490,2.,1.62),(56,453,513,.175,489,2.,1.82),
 (66,454,506,.196,488,2.,2.09),(78,460,501,.224,488,2.,2.03),
 (88,468,498,.226,485,2.,2.03)]
LOWER = [
 (51,509,519,.092,514,2.,2.),(58,503,522,.158,512,2.,2.1),
 (71,500,524,.193,510,2.,2.2),(85,498,523,.209,509,2.,2.1),
 (100,496,517,.226,505,2.,2.)]

ORBIT = P3(152,447,.355)
EYE = np.array([2.61622,.34306,.97362])
EYE_AXIS = unit(np.array([.394,.91,.018]))
EYE_R = .046
def skull(M):
    from sdf import tube,ellipsoid
    M.add("skull",loft(HEAD,(.231,.114)),((S(286),0,.55),(S(51),.52,1.37)),.117)
    M.add("beak_up",loft(UPPER,(.078,.075)),((S(88),0,.52),(S(36),.26,1.04)),.018)
    M.add("beak_low",loft(LOWER,(.083,.048)),((S(100),0,.56),(S(51),.27,.89)),.008)
    M.add("skull",ellipsoid(ORBIT,[.108,.052,.098]),(ORBIT-.132,ORBIT+.132),.078)
    # Shield mosaic running from the nose bridge to above the eyes.
    s = section(HEAD)
    for i,base in enumerate((72,101,132,165,197,228)):
        n=1 if i<2 else 2
        for j in range(n+1):
            t=j/n
            p,B=mantle_frame(base-3*t,.715*t if n==2 else .492*t,s)
            tile(M,"scute_head",p-B[2]*.009,B,(.084,.089 if n==1 else .074,.046),.014,.09,.06)
    brow = tube([P3(108,428,.27),P3(138,422,.32),P3(159,418,.372),P3(195,411,.408)],
                [.046,.053,.063,.071])
    M.add("scute_head",brow,brow.box,.023,raw=True)
    # Squamosal and jugal horns, each a rounded pyramid growing out and back.
    for u,v,hx,hy,hz,tip,r in [
       (207,409,232,396,.451,(274,354,.536),.116),
       (188,481,202,478,.442,(210,491,.565),.107)]:
        pts=[P3(u,v,.357),P3(hx,hy,hz),P3(*tip)]
        horn=tube(pts,[r,r*.964,.018])
        M.add("horn",horn,horn.box,.024,raw=True)
    q=P3(71,466,.192)
    M.cut("nostril",ellipsoid(q,[.043,.061,.041]),(q-.12,q+.12),.016)

def build(h=.0095):
    import torch
    from sdf import Model
    M=Model(lo=(-3.95,-.065),hi=(3.31,1.864),ymax=1.208,h=h)
    M.resolve_saddles=True
    M.add("torso",loft(BODY,(.106,.227)),((S(1627),0,.32),(S(188),1.04,1.75)),0)
    legs(M)
    skull(M)
    plates(M)
    club(M)
    t=M._block(((-4.,0,-.077),(4.,1.3,.09)),0)
    M.F[t]=torch.maximum(M.F[t],-M.ax[2][t[2]][None,None,:])
    return M

FIT = [("side",1.,{}),("front",.71,{}),("top",.77,{})]
NO_BIG = ["scute","button","scute_head","horn","nail","nostril","club"]
CLAY = {"nail":(.06,.05,.05),"scute":(.364,.288,.208),"button":(.256,.192,.13),
        "scute_head":(.417,.344,.25),"horn":(.426,.359,.23),"club":(.445,.38,.246),
        "beak_low":(.064,.055,.05),"beak_up":(.062,.052,.05)}


def guide_marks(P,col):
    u=OX-P[:,0]*PPM
    v=GZ-P[:,2]*PPM
    # Match the three crisp bands on the rigid, almost circular tail shaft.
    shaft=(u>1274)&(u<1506)
    col[shaft]=(.188,.071,.036)
    for x in (1328,1398,1465):
        col[shaft & (np.abs(u-x)<15.8)]=(.671,.503,.31)
    mouth=np.interp(u,[48,54,67,81,98,110],[519,512,504,500,499,500])
    col[(u>47)&(u<112)&(np.abs(v-mouth)<1.17)]=(.018,.012,.009)

def photo(yaw,pitch,at,w,refs,what,sq=True,**kw):
    return dict(yaw=yaw,pitch=pitch,at=at,w=w,sq=sq,refs=refs.split(),what=what,**kw)
PAINT={
 "hside":photo(90,0,(2.568,.07,1.02),1.37,"head_side eye side",
   "Exact left profile of its broad head. Closed lips with a short seam curving into the small black hook on the dark slate beak. One round nostril, warm small chestnut eye surrounded by folds, a tiled brow, and two flat pale triangular horns above and below the cheek."),
 "h45":photo(45,5,(2.57,.022,1.01),1.359,"head_34 head_side eye",
   "Front left three quarter portrait. Low head with a broad black keratin bill, slit of a closed mouth just behind the hook, two small nostrils, subtle glints in small rich brown eyes under a pale scaly crown, cheek and rear skull horns."),
 "hfront":photo(0,0,(2.62,0,1.014),1.377,"head_front head_34 sheet",
   "Direct front of the armoured head with an oval nostril on either side of the beak, two amber brown eyes. Narrow hooked blade at the tip of a broad dark grey bill, mosaic of bone tiles like worn paving stones. Heavy shoulders behind."),
 "hplan":photo(90,85,(2.565,0,1.189),1.53,"head_top head_34 top",
   "View looking nearly straight down on the wide triangular snout, crown of tessellated bone, paired low horns at back of skull and the two half-rings. Nose to left."),
 "q40":dict(yaw=41,pitch=8,refs=["side_nearlegs","head_34","sheet"],what="Full body three quarters from the front left. The stubby outermost plates extend almost horizontally along the broad flank. Four feet. Five blunt forefoot nails. Three short hind foot nails."),
 "front":dict(view="front",sq=True,refs=["sheet","head_front","forefoot"],what="Exactly frontal full animal. Blunt beak with a short hook and five dark nails across each broad foot. The chest is deep chocolate, belly pale buff, the armour light grey umber, back low, broad and round."),
 "back":dict(view="back",sq=True,refs=["sheet","club_top","top"],what="Full creature from behind. A single foreshortened tail toward us, broad flat paired disc on the end with a central suture and two small knobs. Bare fleshy heel pads on the back of feet, no nails at the rear."),
 "q140":dict(yaw=137,pitch=16,refs=["side_nearlegs","top","club"],what="Three quarters from high behind. Large domed protective carapace of oval plates over the hips. Three separate light cream bands cross dark brown handle in front of pale bone club. Broad stumpy legs with skin rumpled into folds."),
 "legarm":photo(43,7,(1.52,.724,.273),.765,"forefoot side_nearlegs",
   "Single foreleg, close from front left at ankle height. Five short blunt worn charcoal hoof nails like a tortoise. Heavy pads, cracked polygon scales, horizontal skin folds at the wrist, a dusting of old clay on wrinkles."),
 "leghind":photo(60,5,(.025,.72,.27),.772,"hindfoot side_nearlegs",
   "Rear foot with three large blunt dark horn toenails. Weight bearing heel and wrinkled skin with large rounded scales over the toes. Dust in the creases and just above the nails.",clip=[((1,0,0),.78)]),
 "belly":dict(yaw=90,pitch=-58,refs=["bottom","skin_belly","hindfoot"],what="Full body from below. A broad pale buff belly, soft skin and creases inside each leg. Dark pads, not claws on the underside. Three cream hoops on the distal tail shaft and a split tan bone knob."),
 "scutes":photo(90,68,(.696,0,1.155),2.842,"armour_back top armour_side",
   "Overhead view of an arched back. Continuous files of closely set oval keeled bony scutes like the second image. Pale warm bone with golden and sage freckles of lichen-like patina, brown grooves with small secondary scales and buttons between, no sharp spikes.",False),
 "club":photo(90,28,(-3.271,0,.919),1.789,"club club_top top",
   "Only the far end of this animal's tail, from left above. There are exactly three light broad bands wrapped round the straight chestnut handle. The paired horizontal lobes of the club on the right are pitted and worn pale ivory bone with fine cracks, two tiny rounded osteoderms at the tip.",False),
}


RIG = dict(mass_kg=6400,
 spine=[("hips",752,404),("spine_01",678,376),("spine_02",593,374),
        ("spine_03",506,389),("spine_04",417,409),
        ("neck_01",362,426),("neck_02",316,434),("neck_03",277,440),("head",230,450)],
 tail=[(828,405),(899,412),(966,423),(1038,432),(1105,442),
       (1180,448),(1276,455),(1370,460),(1468,463),(1555,464)],
 fore=[("shoulder",418,396,.54),("upperarm",380,470,.687),
       ("lowerarm",437,559,.721),("hand",409,626,.719),("finger",392,657,.719)],
 hind=[("thigh",752,413,.594),("shin",700,536,.721),
       ("foot",768,607,.726),("toes",733,656,.726)],
 jaw=(204,474,0),throat=(271,515,0),belly=(566,543,0),
 markers={"snout":("head",36,493,0),"mouth":("jaw",54,513,0),
          "nostril":("head",71,466,.192),"tail_tip":("tail_10",1629,464,0),
          "club":("tail_10",1566,464,0),"club_l":("tail_10",1568,464,.279),
          "club_r":("tail_10",1568,464,-.279)})
for suffix,side in (("_l",1),("_r",-1)):
    for name,bone,u,v,lat in (("fingertip","finger",345,665,.716),
                              ("handheel","hand",441,668,.719),
                              ("toetip","toes",686,664,.723),("heel","foot",788,668,.726)):
        RIG['markers'][name+suffix]=(bone+suffix,u,v,lat*side)

# At rest the two keratin cutting surfaces meet underneath the hooked beak.
HEAD_PARTS = ["skull","scute_head","beak_up","beak_low","horn","nostril"]
EYE_OPEN=(.0368,.029,-.075)
ORBIT_SOFT=.028
EYE_IRIS=.732
EYE_COL=dict(inner=(.507,.224,.059),outer=(.294,.112,.042),ball=(.074,.039,.025))
LID_FALL=1.44
MOUTH_LINE=[(114,500),(104,499),(94,499),(84,500),(75,502),(66,505),(59,508),(54,512),(50,518),(49,533)]
CHEEK=[(114,500),(136,497),(169,486),(204,474)]
JAW_POLY=[(45,582),(208,583),(235,536),(204,474)]
CUT_BAND=.093
LIP_SOFT=.092
MOUTH_IN=dict(scale=.655,roof=.036,floor=.028,deep=.189,rise=.038,tongue_length=.82,tongue_width=.70)
SKIN=dict(fore=dict(first=1,diffuse=58,sure=.524,free=.552,reach=.565,blade=(.218,.18,.246)),
          hind=dict(first=0,diffuse=54,sure=.547,free=.63,reach=.62),
          socket_diffusion=87,neck_soft=.249,trunk_axis="curve",head_blend=.106,
          head_parts=HEAD_PARTS,rigid=["nail","horn","beak_up","beak_low","club","scute_head"],
          throat_r=(.195,.296,.149),belly_r=(.515,.428,.186))
PADS={"fore":(.103,.273),"hind":(.09,.274)}

def jaw_mask(P,part,names):
    import sys
    from form import jaw
    return jaw(sys.modules[__name__],P,part,names,soft=.161,ignore=("horn","scute_head","nostril"))

def density(P,L,names):
    import sys
    from form import features
    r=features(sys.modules[__name__],P,L,names,.623)
    r+=np.isin(L,[names.index(a) for a in ("button","horn","scute_head") if a in names])*3.04
    r+=np.isin(L,[names.index(a) for a in ("club","nail") if a in names])*2.11
    return r

SPLIT_X=.784
UV_DENSITY={6:.948,7:.948,8:.814,9:.814,14:.63,15:.63,16:.63,17:.63}
def charts(P,T,L,names,tag,W,G):
    import sys
    from form import charts as sections
    x=P[:,0][T].mean(1)
    return sections(sys.modules[__name__],P,T,L,names,tag,W,G,
       head=(x>S(267)),fore=(1.491,.448,.602),hind=(.059,.436,.644),tail=-.993,
       sole=.022,split_neck=(x>S(341)))

ANATOMY=dict(heart=(.844,.301,0.), lung=(.716,.554),spine_depth=.189,
             brain=(P3(179,429,0),[.11,.056,.055]),
             skull=[("skull_muzzle","head",P3(109,459,0),[.278,.234,.149]),
                    ("skull_back","head",P3(187,442,0),[.279,.331,.24]),
                    ("jawbone_l","jaw",P3(127,501,.172),[.304,.073,.052]),
                    ("jawbone_r","jaw",P3(127,501,-.172),[.304,.073,.052])])
MAIN="views:side"
DELIGHT=.347
ROUGH=[.473,.385,.421,.553,.455]
TEX_LIMIT={}


def fine(x,y,z,w,ang,pit,refs,what,sq=False,**kw):
    return photo(ang,pit,(x,y,z),w,refs,what,sq=sq,detail=True,**kw)

PAINT.update({
"d_iris":fine(2.621,.374,.982,.556,68,4,"eye head_side","Single deep brown eye of Ankylosaurus. Tiny dark pupil centred in brown iris, concentric wrinkled skin folds, subtle reflection and a low bony brow.",True),
"d_beak":fine(2.982,.143,.837,.681,56,1,"head_34 head_side","Detail of one nostril, a short coarse black hooked beak and a narrow dark closed lip line below it. Fine vertical grey keratin scratches and small tan pebbled scales, no visible teeth.",True),
"d_horns":fine(2.299,.42,1.116,.853,101,15,"head_34 head_top","Thick horn on top corner of the skull at the right and fused pale paving-stone scales of the forehead on the left. Cracks, weathering and tiny yellow ochre spots on the horn.",True),
"d_chin":fine(2.587,.129,.779,1.005,62,-41,"head_side head_34 skin_belly","Low angle on a closed dark keratin beak with pale buff folds under the jaw. No teeth, no nostril on the underside of jaw."),
"d_plates":fine(.541,.184,1.598,1.617,90,77,"armour_back top","Top of the back. Files of weathered keeled bony plates with tiny golden and olive weathering speckles. Brown grooves with finer round scales and tubercles."),
"d_side":fine(.703,.918,1.243,1.531,90,24,"armour_side armour_back","The flank. Side row of blunt triangular bosses, low oval bone plates above, small irregular rounded secondary buttons on the dark umber skin below."),
"d_rings":fine(1.904,.617,1.08,1.05,57,15,"head_side armour_side","Two arched collar bands across the nape, the ends visible as large rounded low bony points against creased and weathered grey hide.",True),
"d_flank":fine(.789,.779,.667,1.299,90,-17,"skin_belly armour_side","Softer umber side at the base of the belly. Sweeping folds change direction near the limbs at either side, tiny irregular pebble scales and lighter buff towards the midline."),
"d_shaft":fine(-2.772,.029,.926,1.395,93,3,"club club_top","Tail shaft exactly from the side. The three broad cream coloured rings in the guide are important. Three light bands on a dark brown background, small rounded scales."),
"d_club":fine(-3.519,0,.904,.955,113,62,"club_top club","Close-up of the flat bony tail knob. Two fused pale brown lobes, one narrow median longitudinal seam, two tiny rounded osteoderms at the end. No nails or toes.",True),
"d_arm":fine(1.548,.745,.424,.886,94,0,"forefoot side_nearlegs","Scaly foreleg from side, broad elbow and creased wrist. The animal is facing to the LEFT. Tiny round scales, irregular interstitial oblong scales on thick hide.",True),
"d_toe":fine(1.609,.721,.107,.606,14,9,"forefoot","All five short broad rounded dark horn nails of ONE front foot with a steep shiny worn rim going into dust on the nail bed."),
"d_heel":fine(-.114,.721,.176,.657,138,4,"hindfoot skin_belly","Back of the rear foot, rounded fat dusky brown heel pads. No claws or toenails at the heel.",True),
"d_hip":fine(.093,.902,.791,1.256,84,6,"armour_side hindfoot","Upper hind leg close from the side passing under an undulating row of keeled plates. Dark rounded scales following muscle. Thick folds inside the knee and thigh at the bottom right.",True)
})
NOHEAD=((-12,-5,-5),(2.12,5,5))
CAMS=[
 ("side","views",1.,True,dict(feet=(.161,.281),hide=[((2.62,.39,.974),.077,.133)])),
 ("front","views",.317,False,dict(box=NOHEAD)),
 ("back","views",.382,False),("top","views",.85,False),("bottom","views",.583,False)]
for n,c in PAINT.items():
    opt=dict(box=NOHEAD) if n in ("q40","q140","front","belly") else {}
    gain=1.48 if n.startswith("d_") else (1.36 if n in ("h45","hside","legarm","leghind","club") else .973)
    CAMS.append((n,"paint",gain,n not in ("front","back","hfront"),opt))

SHOTS={
 "compare":{"side":dict(cam="side",at=[-.31,0,.863],w=7.49,size=[1672,941]),
            "front":dict(cam="front",at=[0,0,.87],w=2.49,size=[1254,1254]),
            "q":dict(cam=[40,8],at=[.0,0,.84],w=6.01,size=[1672,941])},
 "head":{"hside":dict(cam="side",at=[2.593,0,1.018],w=1.366,size=[1380,1120]),
         "hq":dict(cam=[43,3],at=[2.53,.038,1.05],w=1.494,size=[1280,950])},
 "feet":{"ffoot":dict(cam=[22,14],at=[1.54,.719,.241],w=.768,size=[1040,1040]),
         "hfoot":dict(cam=[47,8],at=[.04,.726,.231],w=.789,size=[1040,1040])},
 "poses":{"a":dict(cam=[66,11],at=[-.164,0,.72],w=8.32,size=[1210,680],light="soft",persp=23)}}
POSE_SHOTS=["step","graze","neck_turn","mouth","tail","lie"]


TOOTH_PROFILE="cheek"
TOOTH_SEGMENTS=12
def arch(rows):
    return [(x,y*.001,r*.00096,(h+8.)*.001) for x,y,r,h in rows]
DENTITION={
 "head":arch([(96,154,9.3,18.3),(101,158,9.6,19.5),(106,161,10.2,20.2),
              (111,164,10.5,20.7),(116,167,10.8,20.9),(121,170,11.,20.8),
              (126,173,10.7,19.4),(131,176,10.5,18.7),(136,178,10.1,17.1),
              (141,180,9.9,15.2),(146,182,9.5,12.4),(151,184,8.5,8.2)]),
 "jaw":arch([(98,145,9.6,21.1),(103,149,10.,22.1),(108,152,10.6,23.1),
             (113,155,10.5,23.6),(118,158,11.1,23.7),(123,161,10.7,22.3),
             (128,164,10.5,21.7),(133,167,10.4,20.2),(138,169,10.,17.9),
             (143,171,9.6,15.3),(148,173,9.,12.3),(153,175,8.,8.1)])}


# Retain the joint between neighbouring scutes as ordinary skin even where
# both share the same texture slot. The runtime armour mask moves with it.
ARMOUR_LABELS=("scute","scute_head","horn","button","club")


def fold_skin(P,T,W,bones,iterations=92):
    """Allow folds to roll over a knee instead of pulling one edge taut.
    Diffuse only along the skin, never between nearby thigh and flank.
    Preserve the distal joints, the horn sheath, club and dorsal plates.
    """
    import mesh
    def fade(v,lo,hi):
        t=np.clip((v-lo)/(hi-lo),0.,1.)
        return t*t*(3.-2.*t)
    x,y,z=P.T
    region=(fade(z,.148,.408)*np.maximum(fade(z,1.346,1.094),fade(x,1.23,1.579))*
            fade(x,-1.03,-.57)*fade(x,2.447,2.186))
    keep=np.where(region>.00001)[0]
    A=mesh.uniform_smoother(T,len(W))[keep].astype(np.float32)
    cols=np.flatnonzero(W[keep].max(axis=0)>.0)
    out=W.copy().astype(np.float32)
    v=out[:,cols].copy()
    blend=.77*region[keep,None].astype(np.float32)
    for _ in range(iterations):
        v[keep]+=blend*(A@v-v[keep])
    out[:,cols]=v
    return out


def orbit_registration(points,skin):
    """Align the crest of the eyelid wrinkle to the actual palpebral opening.
    The glare on the reference must fall entirely inside the cutout. Only
    incident projection coordinates move. Geometry and eyelids stay fixed.
    """
    result=points.copy()
    for sign in (-1,1):
        centre=EYE*[1,sign,1]
        axis=EYE_AXIS*[1,sign,1]
        take=np.where(abs(skin[:,0]-centre[0])<.255)[0]
        if not len(take):continue
        rel=skin[take]-centre
        tangent=np.cross(axis,[0.,0.,1.])*sign
        tangent/=np.linalg.norm(tangent)
        up=np.cross(tangent,axis)*sign
        x=rel@tangent
        z=rel@up
        depth=rel@axis
        u=np.hypot((x+.005)/1.10,z)
        weight=np.clip((.176-u)/.126,0,1)
        weight=weight*weight*(3.-2.*weight)
        weight*=np.clip((depth+.009)/.026,0,1)*np.clip((.137-depth)/.052,0,1)
        dx=.038+.17*(x+.005)
        dz=.011+.09*z
        offset=weight[:,None]*(tangent*dx[:,None]+up*dz[:,None])
        result[take]+=offset
    return result

