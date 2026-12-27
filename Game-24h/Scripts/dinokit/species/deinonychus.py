"""Deinonychus. Landmarks in pixels of the single-leg left profile,
lateral radii in metres from the plan and anterior sheets. The contour
is the envelope under the tips of the pennaceous feathers.
"""
import numpy as np
from curves import curve
from form import Plate, volume, rail, soles, features
import sys
NAME="Deinonychus"
FOLDER="deinonychus"
PPM,OX,GZ=465.9,683,763
REF=Plate(PPM,OX,GZ)
P3,S=REF.P3,REF.S
BODY=[
 (149,233,299,.060,270),(172,214,309,.083,264),(195,207,321,.097,264),
 (221,208,344,.103,271),(245,213,385,.101,278),(267,228,409,.096,315),
 (284,247,420,.092,338),(304,281,438,.085,366),(326,319,453,.087,394),
 (351,337,475,.099,410),(374,341,489,.117,416),(404,337,503,.134,425),
 (440,332,519,.147,427),(480,329,532,.156,432),(525,328,536,.167,434),
 (565,328,530,.173,433),(606,326,523,.167,430),(642,329,512,.158,422),
 (683,330,499,.144,416),(720,335,486,.131,408),(770,340,464,.113,395),
 (808,345,449,.092,389),(850,348,440,.078,388),(921,351,428,.066,386),
 (996,352,417,.056,383),(1110,350,409,.049,377),(1238,351,401,.042,374),
 (1365,354,393,.038,373),(1467,357,388,.032,373),(1543,365,385,.021,375),
 (1590,372,384,.013,378),(1613,376,382,.006,379)]
SKULL=[
 (36,275,296,.021,286),(42,267,301,.033,284),(49,261,304,.039,284),
 (60,256,306,.045,282),(80,248,306,.051,281),(99,240,305,.055,277),
 (122,227,306,.059,271),(142,220,309,.067,266),(160,215,310,.080,265),
 (177,213,313,.091,264),(196,214,313,.093,261),(213,223,307,.088,262),
 (232,243,291,.068,269)]
HIND=[
 (335,618,698,.063,.149,2.),(362,596,724,.064,.186,2.1),
 (389,583,737,.062,.197,2.1),(430,570,733,.059,.213,2.),
 (466,557,711,.055,.214,2.),(504,552,678,.053,.204,2.1),
 (528,556,647,.048,.193,2.),(542,559,649,.05,.183,2.),
 (561,571,655,.059,.173,2.),(590,598,671,.069,.16,2.),
 (614,626,683,.076,.152,2.),(634,652,697,.08,.15,2.2),
 (649,662,703,.077,.156,2.1),(661,665,701,.079,.153,2.),
 (674,663,695,.081,.147,2.),(700,655,686,.076,.142,2.),
 (722,645,681,.069,.147,2.),(737,633,677,.063,.152,2.),
 (752,627,675,.061,.151,2.),(762,629,670,.064,.147,2.)]
# The humerus hinges back, wrist tucks forward. Feathered upper arm
# overlaps the elbow. Loose trailing vanes are skinned to the arm later.
FORE=[
 (364,425,482,.108,.174,2.),(382,395,516,.124,.210,2.),
 (403,378,545,.135,.234,2.),(423,379,558,.144,.251,2.),
 (449,394,557,.148,.253,2.),(464,421,546,.147,.241,2.),
 (477,429,536,.138,.222,2.),(493,405,509,.126,.203,2.),
 (507,379,472,.114,.187,2.),(519,361,436,.108,.177,2.),
 (532,354,389,.112,.163,2.)]

def sweep(m,tag,points,r,k=.004):
    rail(m,tag,[P3(*p) for p in points],np.asarray(r)/PPM,k,22)
def toes(m):
    # III and IV spread apart, one padding at each joint. Digit II is
    # raised medial to III even when the metatarsal rolls forward.
    for j in (-1,1):
        gap=.049 if j==1 else -.038
        delta=12 if j==1 else 0
        def p(px,u,z):return (px+delta*u,z,.105+gap*u)
        sweep(m,"hindleg",[p(654,.07,738),p(637,.27,749),p(615,.53,752),
            p(593,.83,753),p(575,1,752)],[15,14,11,10,9],.009)
        for a,b in [(615,.54),(595,.82),(578,.98)]:
            volume(m,"hindleg",P3(*p(a,b,754)),(.022,.021,.024),.006)
        sweep(m,"nail",[p(575,.999,752),p(567,1.05,751),p(559,1.09,752),
                         p(553,1.12,756),p(550,1.14,761)],[6.9,6.6,5.2,3.8,1.48],.0018)
    volume(m,"hindleg",P3(656,749,.109),(.045,.047,.034),.013)
    # First digit, then sickle. Bases interlock with the foot, claw
    # tips never bridge across to a neighbouring toe.
    sweep(m,"hindleg",[(672,735,.10),(677,741,.107),(680,745,.108)],[7,6,5])
    sweep(m,"nail",[(680,745,.108),(684,748,.111),(686,753,.113)],[4.3,3.5,1.6],.002)
    sweep(m,"hindleg",[(658,735,.093),(644,738,.068),(628,733,.055),(627,724,.047)],
          [14.2,13,12.5,11.3],.007)
    volume(m,"hindleg",P3(628,727,.049),(.026,.025,.023),.004)
    sweep(m,"nail",[(627,721,.046),(626,713,.045),(619,706,.045),
        (610,704,.043),(602,706,.041),(595,712,.04),(592,721,.039)],
          [9.6,9,8,7.2,5.7,3.8,1.42],.0018)

def fingers(m):
    digits=[[(379,517,.132),(359,526,.117),(342,542,.109),(332,555,.103)],
            [(376,523,.135),(359,541,.133),(350,558,.126),(343,577,.12)],
            [(379,524,.151),(372,538,.16),(368,551,.161),(364,562,.16)]]
    tips=[[(332,555,.103),(325,562,.098),(321,572,.094),(321,581,.09)],
          [(343,577,.12),(337,586,.116),(335,597,.113),(338,603,.11)],
          [(364,562,.16),(360,568,.159),(360,576,.155),(363,581,.152)]]
    for j in range(3):
        q=(.93,1,.85)[j]
        sweep(m,"foreleg",digits[j],np.array([8.3,7.5,6.65,6.44])*q,.0035)
        volume(m,"foreleg",P3(*digits[j][-1]),(.014*q,.014*q,.015*q),.0025)
        sweep(m,"nail",tips[j],np.array([5.2,4.51,3.32,1.4])*q,.0017)

def build(h=.00365):
    from sdf import Model
    m=Model(lo=(-2.054,-.021),hi=(1.433,1.266),ymax=.301,h=h)
    REF.section(m,"torso",BODY,0,cap=(.011,.028))
    REF.limb(m,"hindleg",HIND,lambda x,y,z:.009+.048*((z-.40)/.47).clamp(0,1),.115)
    volume(m,"hindleg",P3(600,524,.135),(.085,.069,.061),.018)
    toes(m)
    REF.limb(m,"foreleg",FORE,lambda x,y,z:.009+.041*((z-.63)/.16).clamp(0,1),.059)
    volume(m,"foreleg",P3(489,461,.194),(.123,.057,.063),.023)
    fingers(m)
    REF.section(m,"skull",SKULL,.026,(.035,.007),exp=(2.,2.33))
    volume(m,"skull",P3(162,262,.065),(.058,.034,.046),.022)
    volume(m,"skull",P3(139,259,.059),(.033,.022,.03),.016)
    volume(m,"skull",P3(172,242,.063),(.045,.03,.037),.014)
    sweep(m,"brow",[(94,250,.039),(124,240,.053),(146,231,.061),
                    (160,227,.067),(183,228,.078),(209,235,.084)],
          [3.7,5.4,6.3,7.3,6.7,4.1],.008)
    volume(m,"skull",P3(153,248,.094),(.025,.025,.0235),.008,0,True)
    volume(m,"nostril",P3(53,273,.038),(.018,.014,.0095),.003,34,True)
    return soles(m)

EYE=np.array([1.1285,.0564,1.10519])
EYE_R=.024
EYE_OPEN=(.0189,.0166,-.084)
EYE_AXIS=np.array([.56,.827,.045])
EYE_AXIS/=np.linalg.norm(EYE_AXIS)
EYE_IRIS=.817
EYE_PUPIL=.318
EYE_COL=dict(inner=(.487,.201,.06),outer=(.245,.071,.016),ball=(.054,.031,.018))
LID_FALL=1.48
MOUTH_LINE=[(207,279),(196,278),(178,278),(157,279),(141,280),(124,282),
            (109,285),(92,288),(71,291),(57,292),(40,293),(24,294)]
CHEEK=[(207,279),(216,278),(223,277),(230,275)]
JAW_POLY=[(24,321),(183,354),(213,343),(232,298),(230,275)]
LIP_SOFT=.053
CUT_BAND=.042
ORBIT_SOFT=.014
MOUTH_IN=dict(scale=.218,roof=.013,floor=.009,deep=.07,rise=.01,tongue_length=.761,tongue_radius=.031,tongue_height=.009)
HEAD_PARTS=["skull","brow","nostril"]
FIT=[("side",1.,{}),("front",.42,{})]
CLAY={"nail":(.125,.093,.083),"nostril":(.022,.014,.011),"brow":(.407,.159,.059)}
def _ease(x,a,b):
    f=np.clip((x-a)/(b-a),0,1)
    return f*f*(3-2*f)
def _lip(px):return np.interp(px,*np.array(MOUTH_LINE,float)[::-1].T)
def finish_shape(P):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    p=P.copy()
    p[:,1]*=1-.317*np.exp(-((z-252)/18)**2)*_ease(x,67,92)*_ease(x,157,127)
    lip=_lip(x)-z
    p[:,1]*=1-_ease(x,214,178)*(.083*np.exp(-(lip/2.1)**2)-.018*np.exp(-((abs(lip)-3.4)/2.1)**2))
    return p
def preserve_trunk(P,base):
    # The tips sit above the feather base. The side photograph and
    # the front turnaround disagree on the placement of the hands.
    s=_ease(base[:,0],.83,.73)*_ease(base[:,0],-.38,-.16)
    t=_ease(base[:,2],.70,.57)*_ease(base[:,0],1.22,1.)
    m=1-(1-.58*s)*(1-t*.98)
    m=np.maximum(m,.925*_ease(base[:,0],1.06,1.15))
    return P+(finish_shape(base)-P)*m[:,None]

def guide_marks(P,col):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    col[(abs(z-_lip(x))<1.17)&(x<206)]=(.035,.019,.011)
    brow=np.interp(x,[78,115,146,178,209,248],[253,240,229,226,231,237])
    col[(x>82)&(x<234)&(abs(z-brow)<4.2)&(abs(P[:,1])>.035)]=(.462,.149,.037)

COVER="Feathers follow the flow of the anatomy, silhouettes rounded with tight feather edges. Only the end of the snout, fingers and bare lower shanks and feet have scales. All else is richly textured fine layered plumage."
PAINT={
 "hside":dict(yaw=90,pitch=0,at=(1.143,.039,1.06),w=.595,sq=True,refs=["head_side","eye","head_34"],what="The head in exact side profile. Narrow pale snout, closed lips with a single neat line, above it one nostril, large copper eye lined with fine charcoal skin. Chestnut brush of short feathers forms an eyebrow above the eye."),
 "h45":dict(yaw=45,pitch=4,at=(1.125,.027,1.063),w=.556,sq=True,refs=["head_34","head_side","eye"],what="The head from front left. Retain the small nostril and copper iris in their exact places. The amber line above the eye is formed of short feathers, the throat is streaked cream."),
 "hfront":dict(yaw=0,pitch=0,at=(1.18,0,1.063),w=.432,sq=True,refs=["head_front","head_34"],what="Directly head on. A long narrow scaly snout seen in end view, one tiny nostril to each side. Both copper eyes visible. The closed mouth has no visible teeth."),
 "hplan":dict(yaw=90,pitch=90,at=(1.087,0,1.095),w=.739,refs=["head_34","top"],what="Top view of the crown and tapering snout of one animal. Two narrow symmetrical russet feather streaks above the eyes, slender bristles over the nape."),
 "front":dict(view="front",sq=True,refs=["sheet","head_front","foot_front"],what="One birdlike animal in frontal view, hands with palms facing inward, short folded wings lie against the chest. Two slender bare feet, each foot has two dark nails on the ground, one sickle nail curled up on inside."),
 "back":dict(view="back",sq=True,refs=["sheet","top","side_nearlegs"],what="Rear view. A long slim striped tail pointing towards the viewer seen end on, long narrow folded wings beside barred thighs."),
 "q40":dict(yaw=43,pitch=6,refs=["side_nearlegs","sheet","head_34"],what="Three quarter view from front left. The throat and chest are cream with dark markings. One short folded wing on each side of the torso, with mottled barred feathers. The arms end in three slender grasping digits with dark curled nails."),
 "q140":dict(yaw=137,pitch=12,refs=["side_nearlegs","top","feathers_flank"],what="Three quarter view from behind and above. Strong brown-black barring along the upper surface of the tail, extended straight toward the camera. Two folded small arms like wings. Shoulder feathers spotted in cream."),
 "belly":dict(yaw=90,pitch=-58,refs=["bottom","foot_side","side_nearlegs"],what="Looking from below at its streaked cream belly and the underside of its long barred tail as well as both hands and feet. Sickle claws on the feet are curled up."),
 "hand":dict(yaw=66,pitch=-9,at=(.529,.161,.613),w=.635,sq=True,refs=["arm","side_nearlegs"],what="Close view of a single relaxed hand. Exactly three free, clawed and curved dark tipped fingers at the extreme front end, coming out of the forward edge of a softly feathered wing."),
 "hindfoot":dict(yaw=48,pitch=13,at=(.119,.109,.131),w=.441,sq=True,refs=["foot_front","foot_side"],what="One pale scaly foot with two toes on the ground and one large raised sickle claw inside the foot. Greyish scutes on the front of the ankle, very dark brown-black claws."),
 "inner":dict(yaw=-89,pitch=3,at=(.108,.102,.164),w=.445,sq=True,clip=[((0,-1,0),0.),((0,0,1),.369)],refs=["foot_side","foot_front"],what="Inner aspect of one foot and ankle, the end of the leg showing the large black raised sickle claw from the inside in clean side profile. Bare scaly pale shank.")
}
def detail(x,y,z,w,what,refs,yaw=86,pitch=6,sq=False):
    return dict(yaw=yaw,pitch=pitch,at=(x,y,z),w=w,what=what,refs=refs,sq=sq,detail=True)

RIG=dict(
 mass_kg=78,
 spine=[("hips",683,395),("spine_01",622,392),("spine_02",555,391),("spine_03",487,398),
        ("spine_04",423,403),("neck_01",364,397),("neck_02",319,365),
        ("neck_03",287,312),("neck_04",257,269),("head",215,253)],
 tail=[(765,394),(854,391),(947,385),(1044,383),(1145,378),(1240,373),
       (1329,370),(1425,372),(1510,374),(1583,377)],
 fore=[("shoulder",422,388,.119),("upperarm",403,428,.176),("lowerarm",502,465,.203),
       ("hand",398,509,.149),("finger",359,529,.116)],
 fingers=[("finger2","hand",361,540,.133),("finger3","hand",372,538,.16)],
 hind=[("thigh",683,401,.104),("shin",606,530,.126),("foot",681,651,.115),
       ("toes",650,744,.106)],
 hind_extra=[("sickle","foot",640,736,.061)],
 jaw=(230,275,0),throat=(267,361,0),belly=(524,499,0),
 markers={"snout":("head",33,286,0),"mouth":("jaw",47,300,0),"nostril":("head",53,273,.038),
          "tail_tip":("tail_10",1617,380,0)})
for side,sign in [("_l",1),("_r",-1)]:
    for marker,joint,x,z,y in [("fingertip","finger2",337,602,.11),("handheel","hand",411,508,.148),
                              ("toetip","toes",550,760,.061),("heel","foot",674,760,.113),
                              ("clawtip","sickle",592,720,.04)]:
        RIG["markers"][marker+side]=(joint+side,x,z,y*sign)
SKIN=dict(socket_diffusion=62,fore=dict(first=1,diffuse=39,sure=.336,free=.138,reach=.385,blade=(.082,.071,.11)),
          hind=dict(first=0,sure=.64,free=.242,reach=.349),neck_soft=.098,
          trunk_axis="curve",head_blend=.09,head_parts=HEAD_PARTS,
          rigid=["nail","brow"],throat_r=(.105,.093,.091),belly_r=(.188,.168,.077))
def jaw_mask(P,part,names):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    line=_lip(x)-.19*np.maximum(0,x-207)
    blend=1.28+19*_ease(x,184,233)
    return _ease(z-line,-blend,blend)*(1-_ease(x,169,299))
def density(P,L,names):
    d=features(sys.modules[__name__],P,L,names,.291)
    d+=(np.linalg.norm((P-P3(347,553,0))*[1,0,1],axis=1)<.129)*5.1
    d+=(np.linalg.norm((P-P3(612,716,0))*[1,0,1],axis=1)<.104)*3.2
    d+=_ease(OX-P[:,0]*PPM,211,172)*2.1
    return d

ANATOMY=dict(heart=(.837,.38,0.),lung=(.633,.61),spine_depth=.202,
    brain=(P3(187,248,0),[.04,.029,.026]),
    skull=[("skull_front","head",P3(103,265,0),[.114,.042,.027]),
           ("skull_back","head",P3(181,249,0),[.085,.068,.061]),
           ("jawbone_l","jaw",P3(116,298,.039),[.135,.015,.013]),
           ("jawbone_r","jaw",P3(116,298,-.039),[.135,.015,.013]),
           ("jaw_angle_l","jaw",P3(198,287,.057),[.056,.022,.03]),
           ("jaw_angle_r","jaw",P3(198,287,-.057),[.056,.022,.03])])

MAIN="views:side"
DELIGHT=.291
ROUGH=[.56,.391,.43,.61,.475]
NO_BIG=["nail","nostril","brow"]
SPLIT_X=.369

def articulate(P,T,W,ids,L,names):
    """Preserve the raised talon and independent flexion of the three
    digits. Weights feather out on the bases of digits, not at the tips.
    """
    import mesh
    from scipy.spatial import cKDTree
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    sm=mesh.uniform_smoother(T,len(P))
    hand=[[(359,526,.117),(342,542,.109),(332,555,.103),(321,581,.09)],
          [(359,541,.133),(350,558,.126),(343,577,.12),(335,597,.113)],
          [(372,538,.16),(368,551,.161),(364,562,.16),(360,576,.155)]]
    for side,sign in [("_l",1),("_r",-1)]:
        Q=P*[1,sign,1]
        y=Q[:,1]
        # Hold the tip and distal phalanx during toe roll. Digit II can flex
        # on its own about the metatarsal in the leap and in an alarm pose.
        k=ids["sickle"+side]
        low=(y>0)&(y<.113)&(x>580)&(x<664)&(z>671)&(z<751)
        a=low*_ease(y,.085,.059)*_ease(z,747,729)*_ease(x,655,627)
        rigid=low&(z<724)&(x<636)
        for i in range(7):
            a=np.where(rigid,1.,np.where(low,.46*a+.54*(sm@a),0.))
        W*=1-a[:,None]
        W[:,k]+=a
        area=(x<417)&(x>292)&(z>494)&(z<630)&(y>.06)
        if not area.any():continue
        d=[]
        for r in hand:
            c=np.array([P3(*p) for p in r])
            line=np.concatenate([np.linspace(u,v,24) for u,v in zip(c,c[1:])])
            d.append(cKDTree(line).query(Q[area])[0])
        d=np.stack(d,1)
        w=np.exp(-np.minimum((d/.011)**2,30))
        m=np.zeros((len(P),3));m[area]=w/w.sum(1,keepdims=True)
        for i in range(3):m=np.where((z<552)[:,None],.65*m+.35*(sm@m),m)
        blend=_ease(z,515,555)*area
        W*=1-blend[:,None]
        W[:,[ids[key+side] for key in ("finger","finger2","finger3")]]+=m*blend[:,None]
    return W

PAINT.update({
 "d_iris":detail(1.151,.06,1.105,.195,"the warm copper eye with dark pupil, a double dark line of lids and the cinnamon feather brow above",["eye","head_34"],59,2,True),
 "d_lips":detail(1.267,.034,1.04,.303,"long closed thin scaly lips in profile and an oval nostril. No visible teeth",["head_side","head_front"],81,-8,True),
 "d_crown":detail(1.086,.024,1.157,.414,"the paired orange brow stripes of narrow pointed feathers and the dark feathered nape",["head_34","top"],76,46),
 "d_neck":detail(.849,.08,.879,.444,"natural hackles of the side of the neck below the cheek, pale brown streaked throat feathers",["head_side","feathers_flank"],76,11,True),
 "d_throat":detail(1.011,.03,.934,.493,"the front of the throat merging into the breast, cream feathers flecked with brown",["head_34","head_front"],33,-36,True),
 "d_chest":detail(.507,.05,.657,.673,"the cream breast with two short arms carrying dark feathers, three free clawed fingertips on each hand",["arm","sheet"],20,-16,True),
 "d_wing":detail(.405,.197,.682,.739,"folded feathered upper arm. Layered long contour feathers, dark with a spotted buff margin and bar pattern",["arm","feathers_flank"],106,7),
 "d_digits":detail(.707,.125,.451,.328,"three narrow curved fingers with horn nails. Loose barred feathers over the wrist",["arm","arm_spread"],69,-9,True),
 "d_thigh":detail(.063,.161,.614,.562,"muscular thigh covered with hawk like feathers",["feathers_flank","side"],134,7,True),
 "d_shin":detail(.034,.12,.246,.352,"the joint where the feathered thigh ends in scaly narrow ankle of a bird of prey",["foot_side","foot_front"],125,11,True),
 "d_sickle":detail(.106,.092,.093,.37,"raised inner toe with dark sickle claw and two supporting front toes with dark nails",["foot_front","foot_side"],35,10,True),
 "d_back":detail(.091,.071,.889,.764,"tiled dark brown and black spotted feathers of the back",["top","feathers_flank"],114,49),
 "d_tail":detail(-.865,.054,.825,1.48,"slim horizontal tail striped at regular intervals all along its length with fine barred pennaceous feathers",["tail_side","top","side"],83,18)
})
NOHEAD=((-12,-5,-5),(.945,5,5))
CAMS=[("side","views",1.,True,dict(feet=(.079,.166),hide=[((1.145,.077,1.105),.047,.078)])),
      ("front","views",.28,False,dict(box=NOHEAD)),("back","views",.32,False),
      ("top","views",.489,False,dict(sv=1.124)),("bottom","views",.265,False,dict(sv=1.264,box=NOHEAD))]
for n,c in PAINT.items():
    option=dict(box=NOHEAD) if n in ("q40","front","q140") else {}
    gain=1.41 if n.startswith("d_") else (1.43 if n in ("h45","hside","hand","hindfoot") else .92)
    CAMS.append((n,"paint",gain,n not in ("front","back","hfront"),option))

from form import UV_DENSITY
def charts(P,T,L,names,tag,W,G):
    from form import charts as sections
    x,y,z=P[T].mean(1).T
    def arms(c,fn,lab):
        m=(np.abs(c[:,0]-.552)<.312)&(c[:,2]<.76)&(np.abs(c[:,1])>.156)
        m|=(np.abs(c[:,0]-.684)<.193)&(c[:,2]<.579)&(np.abs(c[:,1])>.04)
        lab[m]=10+(c[m,1]<0).astype(int)
    return sections(sys.modules[__name__],P,T,L,names,tag,W,G,head=(x>S(243)),
        fore=None,hind=(.073,.246,.452),tail=-.367,sole=.014,split_neck=(x>S(328)),extra=arms)

SHOTS={
 "compare":{"side":dict(cam="side",at=[-.301,0,.62],w=3.625,size=[1672,941]),
            "front":dict(cam="front",at=[0,0,.633],w=1.442,size=[1254,1254]),
            "q":dict(cam=[44,5],at=[-.11,0,.586],w=2.87,size=[1672,941])},
 "head":{"face":dict(cam="side",at=[1.077,0,1.049],w=.688,size=[1450,900]),
         "profile":dict(cam=[37,3],at=[1.15,.048,1.047],w=.592,size=[1320,1160])},
 "feet":{"fore":dict(cam=[68,5],at=[.61,.156,.514],w=.577,size=[1254,1254]),
         "hind":dict(cam=[58,9],at=[.131,.109,.133],w=.418,size=[1254,1254])},
 "beauty":{"field":dict(cam=[64,4],at=[-.289,0,.637],w=3.66,size=[1920,1080],persp=23,light="sun")}}
POSE_SHOTS=["step","graze","neck_turn","mouth","tail","lie"]

TOOTH_SEGMENTS=10
# Millimetres at the join to the warm palate, in the two opposing
# arches. Smaller, slender crowns ahead of the recurved caniniform row.
def arch(rows):return [(x,y*.001,r*.001,h*.001) for x,y,r,h in rows]
DENTITION={
 "head":arch([(44,5,3.8,7.7),(45,14,4.1,8.2),(48,23,4.4,8.4),
              (54,27,4.4,9.7),(61,28,5.1,11.3),(68,30,4.9,12.3),
              (75,31,5.,12.5),(83,32,5.1,12.8),(91,33,5.1,12.7),
              (98,34,4.8,11.7),(105,35,4.8,11),(112,36,4.7,11.4),
              (119,37,4.7,11.8),(126,38,4.7,11.2),(133,40,4.6,10.7),
              (140,42,4.1,10.3),(147,46,3.9,10),(154,49,3.7,9.2),
              (161,53,3.6,8.3),(168,56,3.6,7.1),(174,58,3.2,6.)]),
 "jaw":arch([(50,4,3.4,6.1),(51,12,3.6,6.3),(55,18,3.6,7.5),
             (61,18,3.7,8.2),(68,20,3.7,8.6),(75,21,3.9,9.2),
             (82,22,4.,9.2),(89,22,3.9,9.3),(96,23,3.9,9.2),
             (103,24,3.8,8.5),(110,25,3.8,8.3),(117,26,3.8,8.7),
             (124,27,3.7,8.7),(131,28,3.8,8.5),(138,31,3.8,8.4),
             (145,34,3.6,8.3),(152,36,3.5,7.7),(159,40,3.3,7.1),
             (166,43,3.3,6.9),(173,46,3.1,6.4),(180,49,3.,5.8)])}

PLUMAGE=dict(arm=7,body=9,down=6,head=10,tail=7)
TEX_LIMIT={"Body":2048,"Rear":2048}
def fold_skin(P,T,W,bones,iterations=226):
    """Elbow and thigh lie shoulder to shoulder on the closed surface.
    Smooth across connected edges, preserving the free wing, toes and neck.
    """
    import mesh
    x,y,z=P.T
    region=_ease(x,-.21,-.055)*_ease(x,.9,.697)*_ease(z,.317,.483)*_ease(z,.953,.834)*_ease(abs(y),.001,.045)
    hand=_ease(x,.525,.676)*_ease(z,.531,.462)
    # The elbow doubles back. Orthogonal projection on the humerus
    # would place the wrist under the chest and pin it to spine_04.
    for sign,sd in ((1,"_l"),(-1,"_r")):
        m=_ease(x,.36,.552)*_ease(z,.637,.552)*_ease(sign*y,.061,.092)
        fingers=[bones.index(k+sd) for k in ("finger","finger2","finger3")]
        keep=W[:,fingers].copy()
        f=keep.sum(1);m=m*(1.-_ease(x,.8,.86))
        u=_ease(.8*x-.6*z,.103,.226)
        W=W*(1-m[:,None])
        W[:,fingers]+=keep*m[:,None]
        W[:,bones.index("hand"+sd)]+=u*(1-f)*m
        W[:,bones.index("lowerarm"+sd)]+=(1-u)*(1-f)*m
    region*=1-hand
    ix=np.flatnonzero(region>.001)
    A=mesh.uniform_smoother(T,len(P))[ix]
    orig=W.copy().astype(np.float32)
    sm=orig.copy()
    cols=np.flatnonzero(np.max(W[ix],axis=0)>0)
    v=sm[:,cols].copy()
    M=region[ix,None]
    for _ in range(iterations):v[ix]+=(A@v-v[ix])*(.79*M)
    sm[:,cols]=v
    return sm

