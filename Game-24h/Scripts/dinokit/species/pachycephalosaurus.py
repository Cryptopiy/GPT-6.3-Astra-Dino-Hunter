"""Pachycephalosaurus. The side profile, plan and sections in References/dinos/pachycephalosaurus
define the skin. Dimensions in plate pixels at 353.3 px/m, lateral distances in metres.
The hand is small enough to fall inside the silhouette of the thigh in the anterior plate.
"""
import numpy as np
from form import Plate, volume, rail, soles, features
from curves import curve
NAME="Pachycephalosaurus"
FOLDER="pachycephalosaurus"
PPM,OX,GZ=353.3,738.,788.
REF=Plate(PPM,OX,GZ)
P3,S=REF.P3,REF.S

# The much wider top photograph includes the protruding upper legs.
# Do not carry that full span into the ribcage or along the tail.
BODY=[
 (172,245,371,.121,302),(193,234,383,.136,303),
 (222,215,397,.141,307),(251,205,410,.144,312),
 (282,213,423,.141,313),(300,230,432,.134,326),
 (323,261,449,.127,343),(349,284,470,.132,368),
 (378,291,488,.152,392),(405,289,500,.187,408),
 (449,278,518,.222,416),(488,266,533,.257,417),
 (529,255,544,.291,414),(565,247,549,.309,411),
 (607,242,551,.316,408),(643,238,551,.305,403),
 (684,235,545,.281,397),(738,234,534,.258,388),
 (786,238,522,.237,382),(820,241,512,.225,378),
 (870,251,489,.211,374),(925,263,469,.187,370),
 (990,278,451,.159,367),(1080,299,432,.129,366),
 (1210,326,415,.089,371),(1330,344,407,.061,377),
 (1480,367,402,.034,385),(1580,384,403,.019,394),
 (1617,391,403,.011,397),(1630,395,402,.006,399)]
HIND=[
 (282,709,774,.161,.303,2.0),(312,659,798,.151,.353,2.05),
 (346,631,812,.159,.389,2.08),(388,615,812,.161,.411,2.1),
 (438,609,795,.154,.414,2.12),(482,609,758,.147,.398,2.13),
 (517,614,727,.145,.372,2.17),(538,619,729,.142,.365,2.18),
 (554,627,751,.136,.368,2.16),(578,641,764,.134,.359,2.1),
 (600,660,770,.141,.341,2.04),(620,680,775,.139,.324,2.04),
 (642,706,791,.131,.302,2.13),(659,721,795,.132,.289,2.1),
 (673,726,795,.139,.286,2.16),(698,729,787,.148,.277,2.11),
 (718,725,782,.144,.281,2.2),(739,717,780,.131,.293,2.05),
 (751,705,781,.121,.296,2.2),(766,699,780,.125,.294,2.14),
 (779,702,774,.135,.285,2.1),(788,709,765,.155,.261,2.15)]
FORE=[
 (386,374,418,.159,.245,2.),(401,356,425,.151,.269,2.),
 (420,354,429,.153,.289,2.),(443,364,434,.181,.300,2.),
 (468,378,443,.204,.299,2.),(485,392,447,.216,.294,2.1),
 (497,397,446,.221,.291,2.1),(510,403,444,.221,.292,2.1),
 (521,390,434,.216,.284,2.1),(534,379,416,.213,.277,2.),
 (544,371,404,.211,.271,2.),(553,363,389,.208,.271,2.),
 (564,354,385,.198,.267,2.),(571,353,381,.203,.263,2.)]

def sweep(m,tag,points,r,k=.007):
    rail(m,tag,[P3(*p) for p in points],np.asarray(r)/PPM,k,19)


def feet(m):
    # Three weight-bearing digits. The central pad reaches furthest
    # forward. The small inner dewclaw never touches the floor.
    for j in [-1,0,1]:
        outer=(j!=0)
        t=(19 if j==-1 else 28) if outer else 0
        u=.217
        def p(px,y,g):return (px+g*t,y,u+j*g*.089)
        sweep(m,'hindleg',[p(751,745,.18),p(730,762,.45),p(702,767,.73),
            p(673,771,.91),p(654,772,1.)],[21,23,20,18,16],.015)
        volume(m,"hindleg",P3(*p(660,772,.97)),(.042,.041,.046),.006)
        sweep(m,'nail',[p(656,770,.99),p(649,770,1.02),p(637,775,1.065),
             p(629,782,1.11)],[11.3,11.3,8.,3.7],.003)
    sweep(m,'hindleg',[(753,718,.168),(767,728,.158),(780,747,.151)],
          [15,11,6],.009)
    sweep(m,'nail',[(776,741,.15),(781,749,.149),(782,754,.15)],
          [6,4,2],.0025)
def hands(m):
    digits=[[(366,560,.211),(360,568,.208),(352,578,.207),(349,584,.205)],
            [(367,565,.231),(359,577,.231),(355,588,.233),(355,595,.232)],
            [(373,564,.25),(370,573,.256),(369,581,.259),(370,590,.259)]]
    tips=[[(349,582,.205),(348,587,.204),(349,591,.203)],
          [(354,594,.232),(356,600,.231),(361,605,.229),(365,606,.228)],
          [(370,589,.259),(371,596,.258),(375,598,.256)]]
    for j in range(3):
        q=[.833,1,.915][j]
        sweep(m,"foreleg",digits[j],np.array([6.7,6.1,5.6,5.45])*q,.0035)
        sweep(m,"nail",tips[j],np.linspace(4.5,1.6,len(tips[j]))*q,.0017)
# Upper skull and end of muzzle. The lower rim of the dome is followed by
# a smaller chain over the orbits and two rows of larger parietal nodes.
SKULL=[
 (45,331,351,.029,342),(53,313,357,.046,337),
 (64,302,363,.061,336),(76,293,366,.074,334),
 (90,281,368,.083,328),(110,261,368,.094,320),
 (125,250,368,.108,318),(147,243,370,.126,308),
 (160,240,373,.139,304),(176,236,378,.151,302),
 (190,232,381,.157,302),(205,229,385,.166,303),
 (225,226,391,.172,305),(249,226,396,.167,300),
 (270,231,394,.147,294),(295,247,367,.107,294)]
def crown(m):
    volume(m,'dome',P3(205,257),(.258,.17,.252),.038,-4.)
    # Supraorbital scutes are made round individually even behind the dome.
    knobs=[
        (66,305,.022,2.4),(73,300,.018,3.8),(81,291,.022,4.6),
        (91,282,.028,5.1),(100,273,.038,5.4),(110,264,.05,6.3),
        (121,260,.065,5.5),(130,255,.083,6.1),(140,251,.102,5.3),
        (151,245,.114,5.7),(161,239,.124,5.3),(171,236,.133,5.5),
        (181,236,.142,4.7),(191,237,.153,4.8),(201,236,.16,5.2),
        (211,236,.164,5.9),(225,234,.168,7.3),(240,231,.165,8.85),
        (256,227,.155,9.4),(270,222,.132,9.7),(280,217,.105,9.4),
        (285,213,.073,8.9),(287,212,.04,8.2),(289,212,0,8.7),
        (233,249,.165,6.4),(250,248,.166,8.4),(266,246,.159,8.4),
        (281,243,.139,9.8),(295,239,.109,10.6),(301,236,.07,10.2),
        (303,235,.028,10.2)]
    sweep(m,"brow",[(69,306,.015),(102,272,.038),(136,251,.09),
          (164,242,.12),(183,239,.14),(215,239,.157),(241,235,.157),
          (271,230,.12),(293,226,.06),(299,226,0)],[5.,7.,8.,8.75,8.,8.,9.,10.,11.,10.],.014)
    for x,z,y,r in knobs:
        q=r/PPM
        volume(m,'knob',P3(x,z,y),(q*1.12,q*1.25,q*1.19),.0042,-23)
    for i in range(6):
        volume(m,'knob',P3(64+i*9,307-7.35*i,.002),(.016,.017,.017),.0035)


def build(h=.0051):
    from sdf import Model
    m=Model(lo=(-2.591,-.028),hi=(2.071,1.835),ymax=.462,h=h)
    REF.section(m,"torso",BODY,0,cap=(.011,.033))
    REF.limb(m,"hindleg",HIND,lambda x,y,z:.013+.064*((z-.61)/.51).clamp(0,1),.115)
    volume(m,"hindleg",P3(662,537,.269),(.134,.112,.127),.033)
    feet(m)
    REF.limb(m,"foreleg",FORE,lambda x,y,z:.012+.05*((z-.88)/.17).clamp(0,1),.072)
    volume(m,"foreleg",P3(389,429,.225),(.105,.075,.102),.028,22.)
    volume(m,"foreleg",P3(421,499,.252),(.066,.043,.058),.014)
    hands(m)
    REF.section(m,"skull",SKULL,.04,(.041,.006),exp=(1.95,2.38))
    volume(m,"skull",P3(192,309,.124),(.152,.054,.126),.028)
    volume(m,"skull",P3(179,272,.125),(.085,.04,.074),.032)
    volume(m,"beak",P3(58,334),(.046,.051,.056),.007,-21)
    volume(m,"beak",P3(51,345),(.023,.03,.035),.006,9)
    crown(m)
    volume(m,"skull",P3(184,272,.175),(.055,.042,.049),.011,0,True)
    volume(m,"nostril",P3(73,316,.059),(.026,.023,.013),.004,40,True)
    return soles(m)

EYE=np.array([1.56521,.10583,1.46051])
EYE_R=.0405
EYE_OPEN=(.0335,.0289,-.08)
EYE_AXIS=np.array([.56,.828,.012])
EYE_AXIS/=np.linalg.norm(EYE_AXIS)
EYE_IRIS=.83
EYE_PUPIL=.273
EYE_COL=dict(inner=(.71,.405,.159),outer=(.454,.227,.072),ball=(.066,.034,.021))
LID_FALL=1.36
MOUTH_LINE=[(203,327),(187,325),(173,326),(151,332),(125,338),
            (103,342),(79,345),(65,346),(60,347),(55,351),(49,358),(30,365)]
CHEEK=[(203,327),(219,328),(234,326),(244,322)]
JAW_POLY=[(30,395),(121,401),(190,417),(229,398),(238,369),(244,322)]
LIP_SOFT=.087
CUT_BAND=.067
ORBIT_SOFT=.021
MOUTH_IN=dict(scale=.387,roof=.022,floor=.011,deep=.104,rise=.017,tongue_length=.77,tongue_radius=.055,tongue_height=.014)
HEAD_PARTS=['skull','dome','knob','beak','brow','nostril']
FIT=[("side",1.,{}),("front",.53,{}),("back",.15,{})]
CLAY={"nail":(.25,.189,.15),"beak":(.393,.273,.178),"nostril":(.022,.014,.011),
      "knob":(.72,.537,.332),"brow":(.529,.392,.252),"dome":(.783,.605,.431)}
def _ease(x,a,b):
    f=np.clip((x-a)/(b-a),0,1)
    return f*f*(3-2*f)
def _lip(px):return np.interp(px,*np.array(MOUTH_LINE,float)[::-1].T)
def finish_shape(P):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    p=P.copy()
    p[:,1]*=1-.18*np.exp(-((z-287)/17)**2)*_ease(x,73,102)*_ease(x,162,122)
    # The anterior plate exposes both irises. Across the front of the orbit
    # roll the cheek inwards. Leave the dome and the lower cheek intact.
    from scipy.interpolate import PchipInterpolator
    span=PchipInterpolator([100,120,139,152,163,170,178,188,203,220],
                           [.056,.074,.091,.102,.107,.116,.13,.148,.165,.169])
    q=_ease(x,116,146)*_ease(x,207,192)*_ease(z,237,259)*_ease(z,311,282)
    v=abs(p[:,1])
    q*=.957*_ease(v,.057,.105)
    p[:,1]=np.sign(p[:,1])*(v+q*(span(x.clip(100,220))-v))
    lip=_lip(x)-z
    p[:,1]*=1-_ease(x,226,194)*(.081*np.exp(-(lip/2.5)**2)-.026*np.exp(-((abs(lip)-4.5)/2.8)**2))
    return p
def preserve_trunk(P,base):
    # Protect the brow nodules and the lateral spread of the small arms.
    a=.93*_ease(base[:,0],1.13,1.26)
    b=.87*_ease(base[:,0],.68,.855)*_ease(base[:,2],1.19,.942)
    c=.51*_ease(base[:,0],.78,.52)*_ease(base[:,0],-.38,-.16)
    m=np.maximum.reduce([a,b,c])
    return P+(finish_shape(base)-P)*m[:,None]


def guide_marks(P,col):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    col[(abs(z-_lip(x))<1.46)&(x<206)]=(.041,.02,.009)
    brow=np.interp(x,[60,100,146,173,201,241,281,300],[310,273,246,236,237,235,223,227])
    col[(x>65)&(x<306)&(z>brow+4.)&(z<_lip(x)-14.)]=(.171,.121,.092)

PAINT={
 'hside':dict(yaw=90,pitch=0,at=(1.563,.051,1.389),w=.937,sq=True,refs=['head_side','dome','eye'],what='Exact left profile of the head. Cream bone dome, swept line of small knobs and two rows of bigger blunt nodes at the very back. Golden eye in a wide charcoal mask, one oval nostril. Single curved closed lip meets a small warm grey beak tip.'),
 'h45':dict(yaw=43,pitch=2,at=(1.57,.013,1.388),w=.86,sq=True,refs=['head_34','head_side','eye'],what='Front left three quarter portrait. Follow the little bead-like nodules to the rim of the dome. Large warm orange-gold eye in a dark mask, subdued flaking horn beak, pale scaled throat.'),
 'hfront':dict(yaw=0,pitch=1,at=(1.599,0,1.405),w=.755,sq=True,refs=['head_front','head_34','dome'],what='Frontal portrait. Wide ivory dome, small rows of round bony knobs over the eyes, two nostrils, charcoal brows with the eyes in the exact place in the first image, small horny beak tip. Shoulder muscles behind the head.'),
 'hplan':dict(yaw=90,pitch=87,at=(1.546,0,1.49),w=1.043,refs=['top','dome','head_back'],what='Almost vertical from above. Single pale dome seen from above with two rows of rounded bony nodes behind, tapering to a small beak towards the left.'),
 'hback':dict(yaw=162,pitch=21,at=(1.364,.086,1.557),w=.645,sq=True,refs=['head_back','dome','head_34'],what='Rear view of the top of the head only and base of the neck. Two rows of irregular round knobbly cream scutes, neck wrinkled and dark brown.'),
 'front':dict(view='front',sq=True,refs=['sheet','head_front','foot_front'],what='One adult, straight on. Both short arms dangle with their little three-fingered hands curling slightly inward, cream breast, a dark forehead and cheeks immediately below an ivory dome, short wide feet.'),
 'back':dict(view='back',sq=True,refs=['sheet','head_back','top'],what='True back view of the same creature. Powerful rounded haunches, tapering straight tail directly toward the viewer, foreshortened. White bone dome barely visible over the back.'),
 'q40':dict(yaw=42,pitch=7,refs=['side_nearlegs','sheet','head_34'],what='From front left, pale cream throat merging into a round belly and paler undersides of haunches. Broad, irregular tan mottles on a brown back. Two short arms with little curved fingers, exactly three toes supporting each foot.'),
 'q140':dict(yaw=143,pitch=14,refs=['top','side_nearlegs','head_back'],what='From above and behind. Brown tail and back with irregular speckled pale tan blotches on either side, powerful muscular dark haunches, bone dome above and two rows of round nodes on its back.'),
 'belly':dict(yaw=90,pitch=-57,refs=['bottom','foot_side','side_nearlegs'],what='From below, the round warm cream belly tapers into the underside of a thick tail. The wrinkled inside of the haunches and the ridged pads on the feet are visible.'),
 'hand':dict(yaw=59,pitch=-8,at=(.963,.237,.714),w=.564,sq=True,refs=['hand','side_nearlegs'],what='One relaxed short arm hanging alongside the chest. The three bent digits have small blunt nails, with darker umber skin on the tips of the fingers.'),
 'hindfoot':dict(yaw=45,pitch=11,at=(.09,.21,.157),w=.542,sq=True,refs=['foot_front','foot_side'],what='Oblique front view of a single stout foot, creased ankle and enlarged rounded front scutes. Each of three toes ends in a blunt dark brown horn nail, middle toe longest.'),
 'inner':dict(yaw=-89,pitch=4,at=(.1,.179,.17),w=.59,sq=True,clip=[((0,-1,0),0.),((0,0,1),.406)],refs=['foot_side','foot_front'],what='Inner side of the foot seen in exact profile, three short toes ending in dark blunt nails, heel and dusty ankle creases.')
}
def detail(x,y,z,w,what,refs,yaw=86,pitch=6,sq=False):
    return dict(yaw=yaw,pitch=pitch,at=(x,y,z),w=w,what=what,refs=refs,sq=sq,detail=True)


RIG=dict(
 mass_kg=410,
 spine=[("hips",738,322),("spine_01",666,321),("spine_02",586,330),("spine_03",507,347),
        ("spine_04",433,366),("neck_01",392,368),("neck_02",355,355),
        ("neck_03",320,330),("neck_04",293,302),("head",263,280)],
 tail=[(816,340),(895,352),(973,359),(1058,364),(1145,368),
       (1232,372),(1322,376),(1417,381),(1512,388),(1598,395)],
 fore=[("shoulder",411,368,.162),("upperarm",387,421,.222),("lowerarm",429,502,.252),
       ("hand",375,558,.234),("finger",360,569,.208)],
 fingers=[("finger2","hand",363,573,.232),("finger3","hand",370,570,.253)],
 hind=[("thigh",738,322,.222),("shin",663,531,.246),("foot",762,659,.213),
       ("toes",739,760,.218)],
 jaw=(241,322,0),throat=(318,413,0),belly=(566,506,0),
 markers={"snout":("head",42,334,0),"mouth":("jaw",68,361,0),"nostril":("head",73,316,.059),
         "dome":("head",205,170,0),"tail_tip":("tail_10",1633,398,0)})
for side,sign in [("_l",1),("_r",-1)]:
    for marker,joint,x,z,y in [("fingertip","finger2",363,606,.23),("handheel","hand",374,561,.23),
                               ("toetip","toes",627,785,.218),("heel","foot",771,786,.211)]:
        RIG["markers"][marker+side]=(joint+side,x,z,y*sign)
SKIN=dict(socket_diffusion=82,fore=dict(first=1,diffuse=42,sure=.38,free=.21,reach=.443,blade=(.104,.089,.147)),
          hind=dict(first=0,sure=.554,free=.596,reach=.492,blend=[.766,.75,.80]),neck_soft=.133,
          trunk_axis="curve",head_blend=.106,head_parts=HEAD_PARTS,
          rigid=["nail","brow","dome","knob"],throat_r=(.134,.124,.108),belly_r=(.311,.242,.139))
def jaw_mask(P,part,names):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    line=_lip(x)-.096*np.maximum(0,x-203)
    blend=1.53+17*_ease(x,184,239)
    return _ease(z-line,-blend,blend)*(1-_ease(x,190,295))
def density(P,L,names):
    import sys
    d=features(sys.modules[__name__],P,L,names,.449)
    d+=(np.linalg.norm((P-P3(366,579,0))*[1,0,1],axis=1)<.127)*8.9
    d+=(np.linalg.norm((P-P3(686,752,0))*[1,0,1],axis=1)<.157)*3.9
    d+=_ease(OX-P[:,0]*PPM,284,229)*1.61
    d+=np.isin(L,[names.index(a) for a in ('brow','knob') if a in names])*8.1
    return d

ANATOMY=dict(heart=(.836,.38,0.),lung=(.635,.614),spine_depth=.223,
    brain=(P3(212,269,0),[.064,.049,.043]),
    skull=[("skull_front","head",P3(127,301,0),[.147,.082,.043]),
           ("skull_back","head",P3(210,270,0),[.146,.121,.092]),
           ("skull_dome","head",P3(205,224,0),[.208,.142,.144]),
           ("jawbone_l","jaw",P3(134,351,.061),[.183,.025,.02]),
           ("jawbone_r","jaw",P3(134,351,-.061),[.183,.025,.02]),
           ("jaw_angle_l","jaw",P3(213,344,.094),[.082,.041,.045]),
           ("jaw_angle_r","jaw",P3(213,344,-.094),[.082,.041,.045])])
MAIN="views:side"
DELIGHT=.33


ROUGH=[.541,.402,.391,.595,.472]
NO_BIG=["nail","nostril","beak","dome","brow","knob"]
SPLIT_X=.322
def charts(P,T,L,names,tag,W,G):
    import sys
    from form import charts as sections
    x,y,z=P[T].mean(1).T
    def arms(c,fn,lab):
        m=(np.abs(c[:,0]-.958)<.22)&(c[:,2]<.978)&(np.abs(c[:,1])>.19)
        m|=(np.abs(c[:,0]-.996)<.19)&(c[:,2]<.704)
        lab[m]=10+(c[m,1]<0).astype(int)
    return sections(sys.modules[__name__],P,T,L,names,tag,W,G,head=(x>S(302)),
        fore=None,hind=(.111,.341,.56),tail=-.584,sole=.022,split_neck=(x>S(383)),extra=arms)
SHOTS={
 "compare":{"side":dict(cam="side",at=[-.286,0,.878],w=4.8,size=[1672,941]),
            "front":dict(cam="front",at=[0,0,.872],w=1.987,size=[1254,1254]),
            "q":dict(cam=[44,5],at=[-.182,0,.852],w=4.1,size=[1672,941])},
 "head":{"face":dict(cam="side",at=[1.523,0,1.416],w=1.256,size=[1450,900]),
         "profile":dict(cam=[37,3],at=[1.604,.035,1.401],w=.885,size=[1320,1160])},
 "feet":{"fore":dict(cam=[64,7],at=[.948,.218,.76],w=.603,size=[1254,1254]),
         "hind":dict(cam=[58,9],at=[.094,.216,.166],w=.565,size=[1254,1254])},
 "beauty":{"field":dict(cam=[66,4],at=[-.251,0,.916],w=4.815,size=[1920,1080],persp=23,light="sun")}}
POSE_SHOTS=["step","graze","neck_turn","mouth","tail","lie"]


PAINT.update({
 'd_dome':detail(1.47,.085,1.596,.667,'the warm ivory skull roof, subtle asymmetric pits and tiny scratches in its horn layer, edge of the brow leading into the two rows of blunt knobs at the rear',['dome','head_back'],119,24,True),
 'd_eye':detail(1.587,.133,1.461,.318,'the moist amber eye with a round dark pupil and the tiny pebble scutes encircling the eye inside the charcoal mask. Retain the orbit size and dark skin around the eye',['eye','head_side'],58,0,True),
 'd_snout':detail(1.814,.083,1.343,.388,'the pointed beak tip, recessed oblong nostril and thin line of closed lips. A single tight seam running below the dark mask, no other lines below the chin',['head_34','head_side'],53,-7,True),
 'd_neck':detail(1.116,.132,1.192,.888,'the underside of a thick neck, thrown folds of lighter skin just above the shoulder. A narrow line of dark scales continues down the neck',['skin_neck','head_side'],84,-5),
 'd_arm':detail(.915,.261,.841,.724,'the short arm, elbow and three distinct small fingers curling below the round shoulder, with tiny dark nails just at the tips',['hand','skin_neck'],64,2,True),
 'd_chest':detail(.934,.112,.926,.858,'its pale chest and short arms from in front, folds and larger flat scales just below the neck. Two small three fingered hands',['sheet','hand'],13,-12,True),
 'd_side':detail(.578,.285,1.157,1.025,'the warm brown side of the chest and back with its pale rosettes, the round hip appearing to one side',['skin_flank','side'],90,8),
 'd_flank':detail(.491,.295,.863,.921,'its flank and lower belly, finer pale scales and supple worn skin between the upper arm and bent knee',['skin_flank','side_nearlegs'],88,-13),
 'd_hip':detail(.02,.394,1.143,.896,'the pale honey splashes on the upper thigh below the back ridge, with deep creases behind the thigh',['skin_flank','side'],96,6),
 'd_thigh':detail(.102,.321,.634,.785,'the muscular rounded knee, flexed hock and folds over the ankle. Deep curved creases in front of the knee with paler scales under the belly',['foot_side','skin_flank'],81,4,True),
 'd_rump':detail(-.395,.212,1.009,.988,'the upper rump with a tapering tail base, continuation of cream clusters of scales among the smaller brown scales',['side','top'],144,8,True),
 'd_back':detail(.335,.027,1.431,1.52,'the top ridge of the back from above, with light yellow speckles on a dark brown stripe fading out towards the sides, irregular rosettes on the flanks',['top','skin_flank'],90,70),
 'd_tail':detail(-.936,.093,1.175,1.459,'the broad tapering tail, with jagged irregular ivory spots, warm sienna in midtones and cream on the bottom, striped scale bands following its length',['side_nearlegs','skin_flank'],91,7),
 'd_tip':detail(-1.938,.026,1.145,1.36,'the last third of a long and gently tapering tail. Muted cream spots almost disappear at the very tip. Keep the end rounded and slender',['side','top'],90,12)
})


# An extra rear macro was unavailable. The atlas already has the crown
# from above, behind and the detailed rim from d_dome.
PAINT.pop("hback",None)
from form import UV_DENSITY
NOHEAD=((-12,-5,-5),(1.205,5,5))
CAMS=[("side","views",1.,True,dict(feet=(.096,.207),hide=[((1.582,.138,1.46),.065,.11)])),
      ("front","views",.28,False,dict(box=NOHEAD)),("back","views",.32,False),
      ("top","views",.411,False,dict(sv=1.316)),("bottom","views",.297,False,dict(sv=1.338,box=NOHEAD))]
for n,c in PAINT.items():
    option=dict(box=NOHEAD) if n in ("q40","front","q140") else {}
    gain=1.49 if n.startswith("d_") else (1.42 if n in ("h45","hside","hand","hindfoot") else .92)
    CAMS.append((n,"paint",gain,n not in ("front","back","hfront"),option))


TOOTH_PROFILE="cheek"
TOOTH_SEGMENTS=12
def arch(rows):return [(x,y*.001,r*.001,h*.001) for x,y,r,h in rows]
DENTITION={
 "head":arch([(121,59,8.,6.1),(128,63,9.3,7.3),(135,67,9.75,8.5),
              (143,73,10.1,8.5),(151,81,10.45,10.6),(159,89,10.8,11.8),
              (167,97,10.4,11.9),(175,104,10.2,12.6),(183,109,9.51,12.3),
              (191,111,8.5,10.8),(198,112,7.9,9.9)]),
 "jaw":arch([(124,53,8.3,9.),(131,57,9.2,10.6),(138,61,9.9,11.15),
             (146,68,10.6,12.05),(154,75,10.9,14.2),(162,83,10.78,15.),
             (170,90,10.55,16.3),(178,96,10.6,16.1),(186,101,9.7,15.1),
             (194,104,8.9,13.7),(201,106,7.77,12.1)])}
TEX_LIMIT={}

