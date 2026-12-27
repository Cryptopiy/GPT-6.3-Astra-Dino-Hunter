"""Tyrannosaurus rex. Coordinates refer to the profile in
References/dinos/trex/side_nearlegs.png. Widths in metres from the
turnaround and taper from the dorsal view. The lip line sits over
the teeth, jaw at rest. The two short forearms have two digits each.
"""
import numpy as np
from curves import curve
from form import Plate,volume,rail,soles,features,jaw
import sys
NAME="TRex"
FOLDER="trex"
PPM,OX,GZ=127.76,724,799
REF=Plate(PPM,OX,GZ)
P3,S=REF.P3,REF.S

# silhouette, maximum half width and its vertical position
BODY=[
 (149,332,449,.317,374),(175,304,465,.395,381),(199,285,477,.467,388),
 (218,282,479,.508,394),(238,284,481,.532,395),(261,292,483,.507,396),
 (283,299,485,.524,397),(310,310,492,.545,405),(343,321,513,.587,422),
 (375,324,531,.639,431),(412,321,552,.714,446,1.88,2.18),
 (445,314,561,.781,460,1.88,2.19),(486,307,571,.858,465,1.77,2.1),
 (527,305,576,.913,470,1.73,2.11),(560,303,577,.938,470,1.7,2.11),
 (590,303,576,.906,469,1.71,2.15),(620,304,572,.849,463,1.68,2.18),
 (651,305,567,.75,458,1.63,2.14),(687,307,563,.676,449,1.65,2.07),
 (725,308,560,.625,439,1.71,2.11),(760,310,553,.615,429,1.78,2.09),
 (804,316,533,.575,421,1.78,2.1),(840,323,522,.548,417),
 (887,331,509,.501,420),(946,340,496,.443,421),(1037,352,480,.376,419),
 (1159,366,459,.298,414),(1277,375,444,.221,411),(1378,385,435,.172,411),
 (1485,401,433,.112,418),(1570,416,435,.065,427),(1614,427,439,.035,434),
 (1630,432,439,.022,436)]
SKULL=[
 (42,383,440,.145,411),(47,375,447,.203,411),(54,364,458,.236,412),
 (64,352,465,.274,411),(77,344,467,.312,412),(89,336,467,.334,413),
 (104,330,466,.35,411),(125,319,464,.373,404),(145,311,466,.395,393),
 (162,300,470,.433,390),(182,293,473,.481,391),(199,293,477,.518,394),
 (219,300,474,.546,397),(232,311,462,.513,395),(249,329,439,.427,391)]
# The limb contours include both the heavy thigh and the fold underneath
# the tail base. The metatarsus narrows markedly just below the hock.
HIND=[
 (318,687,763,.266,.559,1.95),(343,662,789,.313,.732,2.0),
 (378,641,806,.366,.861,2.03),(424,626,818,.381,1.007,2.09),
 (465,618,802,.392,1.072,2.06),(496,614,773,.393,1.064,2.08),
 (530,614,741,.378,1.008,2.12),(555,616,736,.354,.999,2.07),
 (574,621,732,.349,1.004,2.06),(590,628,737,.344,.972,2.02),
 (610,638,738,.34,.943,2.06),(629,654,736,.334,.895,2.07),
 (652,676,740,.35,.817,2.12),(669,688,750,.383,.809,2.15),
 (681,690,753,.381,.834,2.04),(697,692,750,.4,.819,2.03),
 (711,696,746,.416,.806,2.11),(727,695,743,.411,.792,2.19),
 (743,689,743,.392,.8,2.11),(759,679,748,.36,.83,2.16),
 (772,667,749,.348,.852,2.2),(784,663,749,.336,.86,2.26),
 (794,663,747,.335,.847,2.3),(800,667,739,.371,.833,2.31)]
FORE=[
 (415,391,428,.41,.615,2.),(438,374,443,.446,.706,2.),
 (466,373,444,.5,.801,2.),(482,382,442,.557,.874,2.),
 (497,395,450,.633,.919,2.1),(512,415,456,.709,.948,2.),
 (522,412,453,.743,.962,2.04),(536,397,438,.775,.975,2.06),
 (548,390,421,.804,.975,2.13),(558,387,409,.83,.97,2.14)]

def toes(m):
    # Three diverging toes. Their curved talons are separate material regions
    # with a broad base in the terminal scale and a worn, almost ground-level tip.
    for j in (-1,0,1):
        reach=[.805,.941,.781][j+1]
        sweep=[-.282,.007,.315][j+1]
        heel=P3(737,GZ,.602)
        def p(t,f,z):
            return heel + [reach*t,sweep*f,z]
        q=.85 if j else 1.
        rail(m,"hindleg",[p(.06,.05,.30),p(.221,.42,.18),p(.376,.66,.129),p(.563,.86,.101),p(.708,.961,.09)],
             [.162*q,.158*q,.129*q,.125*q,.114*q],.048)
        for t,f in ((.376,.66),(.56,.86),(.708,.958)):
            volume(m,"hindleg",p(t,f,.089),q*np.array([.146,.116,.122]),.031)
        rail(m,"nail",[p(.672,.908,.134),p(.78,1,.143),p(.885,1.10,.110),p(.969,1.16,.057),p(1,1.18,.023)],
             [.072*q,.079*q,.057*q,.032*q,.0115],.012,19)
    volume(m,"hindleg",P3(719,788,.596),(.245,.251,.131),.079)
    # The small first digit is lifted off the ground.
    rail(m,"hindleg",[P3(711,718,.481),P3(700,727,.394),P3(694,734,.341)],[.084,.069,.056],.034)
    rail(m,"nail",[P3(694,733,.34),P3(689,740,.318),P3(685,748,.305)],[.044,.034,.011],.008)
def fingers(m):
    # Palms face inwards. Across the two phalanges each fingertip
    # narrows into a recurved ungual; a sleeve of thick scales encircles its base.
    digit=[[(398,548,.866),(394,557,.859),(389,565,.852),(386,570,.849)],
           [(406,549,.934),(404,560,.938),(401,568,.932),(402,576,.921)]]
    tips=[[(386,570,.849),(384,576,.845),(384,581,.838),(388,585,.821)],
          [(402,576,.921),(402,582,.911),(404,587,.899),(410,590,.877)]]
    for j in (0,1):
        q=1 if j else .922
        rail(m,"foreleg",[P3(*p) for p in digit[j]],np.array([.068,.064,.053,.054])*q,.014)
        volume(m,"foreleg",P3(*digit[j][-1]),(.058,.058,.06),.013)
        rail(m,"nail",[P3(*p) for p in tips[j]],np.array([.041,.039,.028,.010])*q,.009)

def build(h=.015):
    from sdf import Model
    m=Model(lo=(-7.35,-.061),hi=(5.57,4.36),ymax=1.32,h=h)
    REF.section(m,"torso",BODY,0,cap=(.031,.163))
    REF.limb(m,"hindleg",HIND,lambda x,y,z:.043+.17*((z-1.42)/.92).clamp(0,1)+.137*((z-2.53)/.65).clamp(0,1),.491)
    volume(m,"hindleg",P3(665,556,.692),(.347,.321,.302),.162)
    volume(m,"hindleg",P3(714,653,.586),(.171,.179,.291),.077,32)
    toes(m)
    REF.limb(m,"foreleg",FORE,lambda x,y,z:.028+.13*((z-2.24)/.45).clamp(0,1),.282)
    volume(m,"foreleg",P3(439,508,.838),(.127,.12,.124),.041)
    fingers(m)
    REF.section(m,"skull",SKULL,.153,(.151,.041),exp=(2.17,2.4))
    # Malar arch, recessed orbit, cheek and paired russet bosses ending
    # where the paired nasal ridges converge. Uneven rather than a continuous horn.
    volume(m,"skull",P3(181,386,.423),(.324,.116,.145),.073,6)
    volume(m,"skull",P3(173,345,.418),(.239,.114,.237),.074)
    volume(m,"skull",P3(139,341,.298),(.353,.132,.167),.082,-26)
    volume(m,"skull",P3(165,324,.331),(.323,.156,.188),.063,-11)
    volume(m,"skull",P3(156,345,.502),(.132,.126,.130),.037,-8,True)
    crest=[(85,362,.204),(96,355,.222),(109,348,.241),(121,341,.267),
           (135,333,.309),(145,324,.353),(155,316,.391),(165,311,.422),
           (175,309,.447),(185,314,.465),(196,319,.477)]
    radii=[.027,.041,.046,.054,.062,.074,.081,.088,.083,.061,.043]
    # Ramp of bone below the coloured scutes, continuous with the brow.
    for scale in (.65,.86):
        rail(m,"skull",[P3(x,z+11,y*scale) for x,z,y in crest],np.array(radii)*1.17+.027,.045)
    rail(m,"ridge",[P3(*p) for p in crest],np.array(radii)*.89,.025)
    for i,(p,r) in enumerate(zip(crest,radii)):
        volume(m,"scute",P3(*p),[r*1.04,r*1.09,r*(1.09+.12*np.sin(i*2.14))],.012,-17)
    volume(m,"nostril",P3(67,389,.262),(.067,.093,.037),.013,-42,True)
    return soles(m)

EYE=np.array([4.3444,.3148,3.5512])
EYE_R=.065
EYE_OPEN=(.048,.035,-.151)
EYE_AXIS=np.array([.629,.769,.024])
EYE_AXIS/=np.linalg.norm(EYE_AXIS)
EYE_IRIS=.68
EYE_PUPIL=.345
EYE_COL=dict(inner=(.521,.29,.061),outer=(.256,.092,.017),ball=(.043,.021,.01))
LID_FALL=1.55
MOUTH_LINE=[(228,386),(218,387),(206,389),(196,396),(184,400),(172,401),
            (159,401),(150,404),(142,409),(131,418),(121,425),(109,429),(94,431),
            (78,431),(63,431),(53,431),(43,432),(30,433)]
CHEEK=[(228,386),(236,384),(242,381),(246,380)]
JAW_POLY=[(30,502),(207,499),(230,471),(244,404),(244,387)]
LIP_SOFT=.282
CUT_BAND=.216
MOUTH_IN=dict(roof=.108,floor=.08,deep=.32,rise=.061,tongue_length=.743,tongue_radius=.176,tongue_height=.067)
HEAD_PARTS=["skull","scute","ridge","nostril"]
FIT=[("side",1.,{}),("front",.63,{})]
CLAY={"nail":(.125,.093,.083),"nostril":(.022,.014,.011),"scute":(.367,.122,.067),"ridge":(.318,.105,.054)}


RIG=dict(
 mass_kg=7500,
 spine=[("hips",724,395),("spine_01",645,389),("spine_02",565,386),("spine_03",488,389),("spine_04",419,397),
        ("neck_01",360,404),("neck_02",314,397),("neck_03",276,379),("neck_04",241,362),("head",210,355)],
 tail=[(816,409),(912,416),(1008,417),(1106,416),(1203,413),(1294,411),(1381,411),(1464,416),(1544,424),(1608,432)],
 fore=[("shoulder",418,418,.535),("upperarm",403,469,.653),("lowerarm",438,510,.844),
       ("hand",405,547,.891),("finger",395,563,.897)],
 hind=[("thigh",724,395,.558),("shin",661,555,.679),("foot",721,678,.611),("toes",709,769,.603)],
 jaw=(246,380,0),throat=(296,464,0),belly=(515,535,0),
 markers={"snout":("head",38,409,0),"mouth":("jaw",54,436,0),"nostril":("head",67,389,.262),
          "tail_tip":("tail_10",1633,436,0)})
for side,sign in [("_l",1),("_r",-1)]:
    for marker,joint,x,z,y in [("fingertip","finger",410,590,.877),("handheel","hand",414,547,.882),
                              ("toetip","toes",616,796,.61),("heel","foot",748,789,.608)]:
        RIG["markers"][marker+side]=(joint+side,x,z,y*sign)
SKIN=dict(socket_diffusion=98,fore=dict(first=1,diffuse=66,sure=.291,free=.405,reach=.535,blade=(.293,.261,.4)),
          hind=dict(first=0,sure=.65,free=1.04,reach=1.24),neck_soft=.411,
          trunk_axis="curve",head_blend=.374,head_parts=HEAD_PARTS,
          rigid=["nail","scute","ridge"],throat_r=(.44,.43,.345),belly_r=(1.03,.96,.433))
def jaw_mask(P,part,names):
    px=OX-P[:,0]*PPM
    py=GZ-P[:,2]*PPM
    line=_lip(px)-.249*np.maximum(0,px-228)
    blend=1.44+18*_ease(px,213,268)
    return _ease(py-line,-blend,blend)*(1-_ease(px,191,341))
def density(P,L,names):
    d=features(sys.modules[__name__],P,L,names,1.22)
    d+=(np.linalg.norm((P-P3(402,561,0))*[1,0,1],axis=1)<.384)*5.5
    return d

ANATOMY=dict(heart=(.855,.354,0.),lung=(.659,.562),spine_depth=.145,brain=(P3(196,340,0),[.131,.064,.069]),
    skull=[("skull_front","head",P3(105,390,0),[.459,.265,.174]),
           ("skull_back","head",P3(179,356,0),[.371,.355,.304]),
           ("jawbone_l","jaw",P3(124,444,.171),[.551,.077,.064]),
           ("jawbone_r","jaw",P3(124,444,-.171),[.551,.077,.064]),
           ("jaw_angle_l","jaw",P3(195,422,.263),[.285,.092,.174]),
           ("jaw_angle_r","jaw",P3(195,422,-.263),[.285,.092,.174])])
MAIN="views:side"
DELIGHT=.325
ROUGH=[.47,.405,.42,.558,.464]
NO_BIG=["nail","nostril","ridge","scute"]
SPLIT_X=1.055


PAINT={
 "hside":dict(yaw=90,pitch=0,at=(4.437,.2,3.257),w=2.329,sq=True,refs=["head_side","eye","skin_brow"],what="Exact left profile of the head. Closed lips with a single, almost invisible line between them. The gnarled russet brow sweeps from the eye forward down the side of the muzzle. Retain the golden iris and nostril at their exact marked locations."),
 "h45":dict(yaw=48,pitch=4,at=(4.211,.112,3.163),w=2.377,sq=True,refs=["head_34","head_side","head_front"],what="Close portrait of this individual from the front left. Small golden eyes nearly facing forward. Retain the pale chin and dark cheek scales. Completely closed lips."),
 "hfront":dict(yaw=0,pitch=0,at=(4.46,0,3.19),w=2.092,sq=True,refs=["head_front","head_34"],what="Exactly frontal face with two raised bands of granular rusty scutes above the deep set golden eyes. The stout snout narrows anteriorly and has two oblique nostrils, lips shut, no visible teeth."),
 "hplan":dict(yaw=90,pitch=90,at=(4.213,0,3.59),w=2.659,refs=["head_top","top"],what="EXACT TOP VIEW. Identical near and far halves in this symmetrical projection of the snout. Exactly TWO ridges total, ONE row of rusty scutes on the near brow and ONE identical row mirrored along the far brow. No other bumps, ridges or red patches. Continue the stripes around the neck."),
 "front":dict(view="front",sq=True,refs=["side_nearlegs","sheet","head_front"],what="Exactly the front view only. Keep the two small arms distinct from the body, each has two curled fingers and inward-facing palms. Powerful weight-bearing hind legs with three splayed toes."),
 "back":dict(view="back",sq=True,refs=["side_nearlegs","sheet","top"],what="Exactly the back view. Strong thighs, folded skin over the hocks and scales over the heel pads. The long tail is almost horizontal seen end on."),
 "q40":dict(yaw=39,pitch=6,refs=["side_nearlegs","sheet","head_34"],what="A three-quarter view from the animal's front left. The heavy jaws and paired brows are nearest us and the tail recedes. The short forearms each end in exactly two curved claws."),
 "q140":dict(yaw=135,pitch=12,refs=["side_nearlegs","top","skin_flank"],what="A three-quarter view from behind and above the left hip. Thick counterbalancing tail, subtle powerful muscles under the skin of the hip, ankles tapering to three-toed feet, small forearms held still."),
 "belly":dict(yaw=91,pitch=-57,refs=["side_nearlegs","bottom","foot_side"],what="An unusual view from beneath, camera under the animal and slightly to the side. The belly and lower jaw are pale, folded, with a warmer underbelly. Sole pads under the three strong toes. Only two small forearms, exactly two curved fingers each."),
 "hand":dict(yaw=76,pitch=-3,at=(2.457,.84,2.104),w=1.458,sq=True,refs=["hand","skin_neck","side_nearlegs"],what="Close-up of the single very short forelimb folded in profile against the skin of the breast. Exactly two small inward-curving hooked digits with dark charcoal horn tips."),
 "hindfoot":dict(yaw=48,pitch=12,at=(.304,.594,.505),w=1.857,sq=True,refs=["foot_front","foot_side","foot_top"],what="Tight crop of feet and lower ankles. The three broad scale-covered toes at ground level have blunt charcoal horn tips. One small elevated dewclaw on the inside of each ankle."),
 "inner":dict(yaw=-89,pitch=3,at=(.259,.58,.832),w=1.943,sq=True,clip=[((0,-1,0),0.),((0,0,1),1.764)],refs=["foot_side","foot_front","skin_flank"],what="Only the inner aspect of the left lower leg and its single three-toed foot, everything else clipped away. The lifted small backward toe is on the inside, never in contact with the ground. Pale wrinkled skin and ankle scutes.")
}

def _lip(px):
    a=np.asarray(MOUTH_LINE,float)[::-1]
    return np.interp(px,*a.T)
def _ease(x,a,b):
    f=np.clip((x-a)/(b-a),0,1)
    return f*f*(3-2*f)
def finish_shape(P):
    # The frontal view shows the eyes ON EITHER SIDE of the bridge of
    # the nose. A hollow ahead of the orbit opens the binocular field.
    p=P.copy()
    px=OX-p[:,0]*PPM
    py=GZ-p[:,2]*PPM
    g=np.exp(-((py-342)/23)**2)
    a=_ease(px,63,110)*_ease(px,162,136)
    p[:,1]*=1-.446*g*a
    # Junction of closed lips. Use a shallow crease, plus a raised
    # scale bed on the upper edge, continuous around the front.
    d=py-_lip(px)
    jawedge=_ease(px,233,215)*_ease(px,36,47)
    p[:,1]*=1+jawedge*(.031*np.exp(-((d+4.4)/3.2)**2)-.026*np.exp(-(d/2.1)**2))
    return p
def guide_marks(P,col):
    px=OX-P[:,0]*PPM
    py=GZ-P[:,2]*PPM
    col[(abs(py-_lip(px))<1.6)&(px<227)]=(.044,.018,.009)
    brow=np.interp(px,[84,119,145,166,190],[358,340,322,309,316])
    col[(px>84)&(px<190)&(abs(py-brow)<5)&(abs(P[:,1])>.17)]=(.351,.111,.068)


def detail(x,y,z,w,what,refs,yaw=86,pitch=6,sq=False):
    return dict(yaw=yaw,pitch=pitch,at=(x,y,z),w=w,what=what,refs=refs,sq=sq,detail=True)
PAINT.update({
 "d_eye":detail(4.41,.379,3.575,1.05,"its deep set amber eye, the lower edge of the rusty brow and the scales in concentric wrinkles around the lids. A single small pupil in the exact location of the eye in the template",["eye","skin_brow","head_34"],56,3,True),
 "d_lips":detail(4.891,.237,3.106,1.529,"the heavy scaly muzzle, a slit-like nostril and closed lips. One thin neat line marking the separation of the lips which cover ALL teeth",["head_side","head_front"],55,-4,True),
 "d_crown":detail(4.15,.202,3.811,2.035,"the raised bony eyebrows coated in uneven low brick red scutes and the skin of the nape",["head_top","skin_brow"],80,44),
 "d_neck":detail(3.338,.456,3.211,2.23,"broad neck folds, side of cheek, behind the jaw and over the shoulder, shaded ochre and charcoal scales",["skin_neck","head_side"],85,7,True),
 "d_throat":detail(3.709,.145,2.682,2.265,"the horizontal folds in the dewlapped pale lower chin and throat, looking up, broad neck and chest beyond",["skin_neck","head_34"],40,-39,True),
 "d_chest":detail(2.515,.489,2.248,2.669,"chest from in front with both of the tiny arms held folded. Each hand has exactly two curved digits",["hand","sheet"],20,-13,True),
 "d_shoulder":detail(2.153,.601,3.225,2.668,"scales above the shoulder with dark stripes, towards the nape and back",["skin_flank","skin_neck","side"],90,6),
 "d_flank":detail(1.364,.805,2.375,2.656,"flank, the underside of the ribcage, the light belly and the folds near the hind leg",["skin_flank","side"],84,-18),
 "d_hip":detail(.057,.752,3.069,2.468,"the heavy striped hip and outside of the left thigh",["skin_flank","side"],92,11,True),
 "d_thigh":detail(.234,.796,1.923,2.196,"the muscular left thigh, bent knee and wrinkled skin above the ankle",["skin_flank","foot_side"],85,-1,True),
 "d_shin":detail(.144,.591,1.029,1.812,"the outside of the ankle, tendons, skin of the hock and toes",["foot_side","foot_front"],125,3,True),
 "d_rump":detail(-.364,.518,2.56,2.384,"the back of the fleshy thigh, rump and where it meets the tail base",["skin_flank","top"],143,3,True),
 "d_back":detail(1.121,.22,3.673,4.383,"the stripes going across the back just before the tail, earthy olive and charcoal pebbled hide",["skin_flank","top"],90,65),
 "d_tail":detail(-1.966,.323,2.988,3.911,"the striped tail base and skin at the end of the stripe pattern",["side","skin_flank"],91,6),
 "d_tip":detail(-5.295,.091,3.01,4.078,"the long muscular tail tapering to a fine tip",["top","side"],89,18)
})

NOHEAD=((-12,-5,-5),(3.639,5,5))
CAMS=[("side","views",1.,True,dict(feet=(.236,.426),hide=[((4.387,.366,3.55),.14,.279)])),
      ("front","views",.29,False,dict(box=NOHEAD)),("back","views",.35,False),
      ("top","views",.492,False,dict(sv=1.151)),("bottom","views",.211,False,dict(sv=1.394,box=NOHEAD))]
for n,c in PAINT.items():
    option=dict(box=NOHEAD) if n in ("q40","front","q140") else {}
    gain=1.49 if n.startswith("d_") else (1.36 if n in ("h45","hside","hand","hindfoot") else .92)
    CAMS.append((n,"paint",gain,n not in ("front","back","hfront"),option))

from form import UV_DENSITY
def charts(P,T,L,names,tag,W,G):
    from form import charts as sections
    x,y,z=P[T].mean(1).T
    # Trace the upper edge of the arm across the sloping chest.
    # The skin under the elbow is part of the torso, even where x matches.
    def arms(c,fn,lab):
        m=(np.abs(c[:,0]-2.419)<.576)&(c[:,2]<2.558)&(np.abs(c[:,1])>.641)
        lab[m]=10+(c[m,1]<0).astype(int)
    return sections(sys.modules[__name__],P,T,L,names,tag,W,G,head=(x>S(248)),
        fore=None,hind=(.215,1.052,1.632),tail=-1.263,sole=.055,split_neck=(x>S(341)),extra=arms)

SHOTS={
 "compare":{"side":dict(cam="side",at=[-.878,0,2.569],w=13.088,size=[1672,941]),
            "front":dict(cam="front",at=[0,0,2.02],w=4.462,size=[1254,1254]),
            "q":dict(cam=[44,5],at=[-.4,0,2.01],w=10.569,size=[1672,941])},
 "head":{"face":dict(cam="side",at=[4.08,0,3.164],w=2.91,size=[1450,900]),
         "profile":dict(cam=[37,3],at=[4.31,.1,3.211],w=2.56,size=[1320,1160])},
 "feet":{"fore":dict(cam=[68,5],at=[2.459,.846,2.104],w=1.475,size=[1254,1254]),
         "hind":dict(cam=[58,9],at=[.361,.611,.43],w=1.53,size=[1254,1254])},
 "beauty":{"field":dict(cam=[64,4],at=[-.828,0,2.094],w=13.517,size=[1920,1080],persp=23,light="sun")}}
POSE_SHOTS=["step","graze","neck_turn","mouth","tail","lie"]

# Positions in the side plate, half width from the sagittal plane,
# crown radius and exposed length. Premaxillary teeth are shorter.
# The opposing row passes inside the upper arch when the jaws shut.
DENTITION={
 "head":[(48,.032,.029,.092),(50,.098,.032,.105),(54,.158,.033,.112),
         (61,.202,.036,.134),(71,.226,.041,.164),(83,.245,.042,.151),
         (95,.255,.041,.144),(107,.262,.04,.133),(118,.269,.037,.113),
         (129,.278,.036,.091),(139,.285,.033,.096),(149,.29,.031,.087),
         (158,.301,.029,.086),(167,.315,.026,.072),(176,.337,.025,.059)],
 "jaw":[(59,.028,.025,.073),(61,.083,.027,.08),(66,.128,.03,.095),
        (74,.157,.032,.106),(84,.17,.034,.101),(95,.183,.034,.092),
        (106,.189,.032,.088),(116,.196,.03,.091),(126,.202,.029,.078),
        (136,.207,.026,.072),(145,.216,.026,.069),(154,.226,.024,.061),
        (162,.24,.023,.058),(170,.254,.021,.055),(178,.269,.02,.048)]}

def preserve_trunk(P,base):
    # The frontal plate puts the lowest point of the belly behind the arms.
    # It disagrees with the lateral silhouette by 17 cm. Preserve the smooth
    # closed belly loft in this patch, including X and Y to avoid a fold.
    core=_ease(base[:,0],.711,1.14)*_ease(base[:,0],2.42,1.88)
    core*=_ease(abs(base[:,1]),.822,.441)*_ease(base[:,2],2.38,1.964)
    return P+(base-P)*core[:,None]
