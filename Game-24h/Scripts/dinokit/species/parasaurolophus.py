"""Parasaurolophus walkeri. Measurements from References/dinos/parasaurolophus.
S and P3 preserve the coordinates for direct checking on side.png. Widths
are measured in metres on sheet.png, using top and bottom for the taper.
"""
import numpy as np
from curves import curve
from form import Plate,volume,rail,soles,features,jaw
import sys
NAME="Parasaurolophus"
FOLDER="parasaurolophus"
PPM,OX,GZ=179.45,760,815.5
REF=Plate(PPM,OX,GZ)
P3,S=REF.P3,REF.S

# px, upper row, lower row, half width, widest row, dorsal and ventral exponent
BODY=[
 (155,305,382,.145,344),(181,286,391,.184,347),(199,282,413,.193,351),(214,280,441,.194,350),
 (232,284,474,.205,386),(252,300,500,.222,410),(280,346,527,.243,441),
 (303,383,546,.258,463),(325,403,559,.29,478),(360,412,575,.34,492),
 (393,405,586,.415,499),(435,384,600,.485,503),(472,363,612,.553,506),
 (516,344,617,.605,507,1.8,2.24),(570,325,614,.64,497,1.74,2.26),
 (635,313,602,.605,482,1.65,2.19),(689,307,582,.565,458,1.62,2.17),
 (740,308,566,.524,431,1.63,2.05),(789,310,553,.50,427,1.7,2.03),
 (838,314,539,.455,424),(910,329,517,.373,425),(1000,347,505,.273,430,1.72,2.1),
 (1130,369,492,.176,434,1.69,2.05),(1260,393,485,.114,444,1.69,2.05),
 (1400,420,481,.076,455,1.8,2.0),(1530,443,478,.048,463),
 (1610,458,476,.030,469),(1639,464,475,.023,470),(1647,465,474,.018,470)]
# The long thin section above the nape is a single hollow crest in life.
# Shape of its continuous underside and the web at the root are both important in profile.
CREST=[
 (64,333,346,.041,340),(81,317,333,.046,325),(101,299,320,.055,309),
 (120,284,307,.066,295),(142,268,298,.073,283),(166,254,293,.078,275),
 (187,244,300,.086,267),(211,236,300,.084,259),(230,231,296,.078,251),
 (242,228,275,.074,248),(257,225,267,.071,245),
 (285,222,258,.068,238),(310,221,255,.067,237),(332,223,256,.067,239),
 (354,226,259,.068,242),(373,231,264,.069,247),(386,235,267,.071,251),
 (402,238,265,.07,251)]
SKULL=[
 (42,358,385,.085,374),(58,346,392,.103,366),(78,329,389,.112,366),
 (97,310,385,.119,359),(116,295,385,.136,353),(137,282,387,.155,344),
 (154,279,388,.169,337),(169,278,388,.18,337),(190,278,388,.185,337),
 (208,284,380,.177,337),(222,299,368,.162,338),(231,308,360,.105,337)]
BILL=[
 (32,368,384,.057,377),(39,358,391,.081,379),(50,348,394,.095,378),
 (61,340,395,.104,374),(71,335,392,.11,371),(84,326,389,.115,366),
 (96,320,385,.11,362),(108,318,375,.081,355)]
# h, anterior edge, posterior edge, two offsets from median plane, section shape
FORE=[
 (417,362,443,.07,.29,2.0),(451,354,447,.08,.374,2.02),(478,347,446,.10,.415,2.0),
 (518,339,439,.117,.444,2.05),(549,346,449,.108,.438,2.12),(580,359,458,.105,.391,2.1),
 (607,388,467,.094,.314,2.05),(633,411,472,.092,.282,2.14),
 (650,417,471,.082,.268,2.03),(682,412,461,.076,.248,2.1),
 (705,409,452,.076,.237,2.0),(732,400,442,.064,.228,2.0),
 (751,398,438,.064,.220,2.1),(777,395,436,.072,.227,2.25),
 (792,391,437,.061,.239,2.2),(803,386,437,.058,.245,2.48),
 (817,383,434,.06,.244,2.55)]
HIND=[
 (326,724,809,.13,.408,2.),(352,688,847,.175,.501,2.),
 (386,663,868,.225,.589,2.),(430,646,875,.26,.671,2.02),
 (468,635,853,.269,.714,2.1),(500,628,808,.275,.736,2.14),
 (536,628,770,.294,.722,2.03),(559,633,744,.324,.718,2.04),
 (579,641,746,.345,.718,2.1),(599,649,754,.355,.715,2.04),
 (635,675,766,.38,.698,2.1),(658,696,776,.398,.671,2.1),
 (682,718,790,.412,.655,2.05),(705,730,795,.422,.68,2.16),
 (732,735,789,.434,.668,2.1),(757,728,783,.425,.684,2.08),
 (778,720,781,.429,.703,2.13),(791,709,780,.416,.729,2.26),
 (800,698,779,.405,.738,2.3),(817,696,768,.4,.733,2.4)]


def foot(m,fore):
    tag="foreleg" if fore else "hindleg"
    root,mid,gap,size=(417,.158,.085,.65) if fore else (750,.57,.146,1.)
    pos=P3(root,GZ,mid)
    # Three rounded keratin toes with a soft heel continuous with the ankle.
    for j in [-1,0,1]:
        k=size*(1-.07*abs(j))
        def p(dx,dy,z): return pos+np.array((dx*k,j*gap*dy,z*k))
        v=[p(.034,.49,.226),p(.142,.77,.145),p(.25,.92,.090),p(.323,1,.053)]
        rail(m,tag,v,[.106*k,.099*k,.088*k,.071*k],.052*size)
        a=p(.357,1.02,.054)
        volume(m,"nail",a,k*np.array([.094,.067,.061]),.009*size,36)
    volume(m,tag,pos+[-.022,0,.083*size],np.array([.176,.181,.113])*size,.063*size)
    if fore:
        rail(m,tag,[P3(423,737,.201),P3(430,747,.223),P3(435,760,.244),P3(439,771,.252)],
             [.041,.039,.028,.017],.022)

def build(h=.011):
    from sdf import Model
    m=Model(lo=(-5.1,-.052),hi=(4.21,3.54),ymax=.964,h=h)
    REF.section(m,"torso",BODY,0,cap=(.042,.206))
    # Smooth bellies of the deltoid and the gastrocnemius, deep armpit folds.
    k=lambda x,y,z:.036+.095*((z-.89)/.67).clamp(0,1)+.105*((z-1.6)/.55).clamp(0,1)
    REF.limb(m,"foreleg",FORE,k,.41)
    REF.limb(m,"hindleg",HIND,k,.45)
    volume(m,"foreleg",P3(448,642,.186),(.123,.101,.117),.054)
    volume(m,"hindleg",P3(684,557,.53),(.248,.192,.224),.117)
    volume(m,"hindleg",P3(772,691,.541),(.118,.115,.214),.072,32)
    foot(m,True)
    foot(m,False)
    REF.section(m,"skull",SKULL,.115,(.15,.049),exp=(1.87,2.38))
    REF.section(m,"beak_up",BILL,.012,(.09,.042),exp=(1.91,2.16))
    REF.section(m,"crest",CREST,.034,(.086,.072),exp=(1.96,2.01))
    # A heavier bony brow, pronounced cheek, shallow lachrymal groove and two nares.
    volume(m,"skull",P3(161,299,.146),(.137,.069,.113),.047)
    volume(m,"skull",P3(167,292,.156),(.141,.064,.053),.035,-9)
    volume(m,"skull",P3(174,350,.138),(.196,.084,.146),.074,-16)
    volume(m,"nostril",P3(58,357,.093),(.039,.039,.023),.012,-38,True)
    # Small tapered interlocking scales along the spine. Avoid flat cards on the silhouette.
    height=curve([v[0] for v in BODY],[v[1] for v in BODY])
    x=240.; i=0
    while x<1438:
        d=height(x+.5)-height(x-.5)
        step=(10.7+1.6*np.sin(i*1.72)+2.35*np.cos(i*3.0))/(1+d*d)**.5
        a=np.arctan(d)
        scale=np.interp(x,[240,340,520,720,1040,1290,1438],[.71,.66,.9,1.,.79,.57,.43])
        r=.034*scale*(1+.11*np.sin(i*2.35))
        c=P3(x,height(x)+.4,0)
        volume(m,"ridge",c,(r*1.09,r*.66,r*1.12),.009,np.degrees(a))
        i+=1
        x+=step*(.51+.49*scale)
    return soles(m)


EYE=np.array([3.328,.165,2.855])
EYE_R=.0465
EYE_OPEN=(.043,.033,-.124)
EYE_AXIS=np.array([.335,.94,.045])
EYE_AXIS/=np.linalg.norm(EYE_AXIS)
EYE_IRIS=.73
EYE_PUPIL=.365
EYE_COL=dict(inner=(.54,.257,.081),outer=(.217,.071,.019),ball=(.029,.017,.013))
LID_FALL=1.6
MOUTH_LINE=[(142,353),(126,356),(108,362),(92,367),(81,369),(70,374),(58,379),(46,382),(35,384),(21,384)]
CHEEK=[(142,353),(164,348),(185,342),(199,338)]
JAW_POLY=[(21,439),(176,425),(183,380),(165,355)]
LIP_SOFT=.115
MOUTH_IN=dict(roof=.042,floor=.033,deep=.20,rise=.035)
HEAD_PARTS=["skull","crest","nostril","beak_up","beak_low"]
RIG=dict(
 mass_kg=4100,
 spine=[("hips",760,418),("spine_01",681,402),("spine_02",593,403),("spine_03",516,416),("spine_04",446,438),
        ("neck_01",378,462),("neck_02",329,458),("neck_03",284,423),("neck_04",250,372),("head",208,332)],
 tail=[(850,420),(944,421),(1040,427),(1136,431),(1230,437),(1319,443),(1402,451),(1477,457),(1545,463),(1604,468)],
 fore=[("shoulder",418,445,.208),("upperarm",377,533,.251),("lowerarm",443,644,.175),("hand",418,744,.146),("finger",409,790,.157)],
 hind=[("thigh",760,418,.394),("shin",684,560,.523),("foot",762,702,.552),("toes",744,783,.571)],
 jaw=(199,338,0),throat=(263,484,0),belly=(534,564,0),
 markers={"snout":("head",33,378,0),"mouth":("jaw",54,392,0),"nostril":("head",58,357,.093),
          "tail_tip":("tail_10",1646,470,0),"crest_tip":("head",401,251,0),
          "crest_top":("head",310,221,0)})
for side,sign in [("_l",1),("_r",-1)]:
    for marker,joint,x,z,y in [("fingertip","finger",370,809,.158),("handheel","hand",437,805,.157),
                              ("toetip","toes",670,805,.57),("heel","foot",779,803,.578)]:
        RIG["markers"][marker+side]=(joint+side,x,z,y*sign)

SKIN=dict(socket_diffusion=115,fore=dict(first=1,diffuse=82,sure=.44,free=.63,reach=.84,blade=(.30,.42,.49)),
          hind=dict(first=0,sure=.51,free=.87,reach=1.02),neck_soft=.39,
          trunk_axis="curve",head_blend=.28,head_parts=HEAD_PARTS,
          rigid=["beak_up","beak_low","crest","nail"],throat_r=(.33,.24,.31),belly_r=(.91,.73,.43))

def jaw_mask(P,part,names):
    return jaw(sys.modules[__name__],P,part,names,.17,["crest","nostril"])
def density(P,L,names):
    return features(sys.modules[__name__],P,L,names,.85)

FIT=[("side",1.,{}),("front",.64,{})]
ANATOMY=dict(heart=(.83,.35,0.),lung=(.69,.55),spine_depth=.14,brain=(P3(187,307,0),[.082,.04,.05]),
    skull=[("skull_front","head",P3(109,344,0),[.32,.081,.108]),
           ("skull_back","head",P3(171,318,0),[.224,.139,.18]),
           ("jawbone_l","jaw",P3(120,375,.081),[.26,.029,.042]),
           ("jawbone_r","jaw",P3(120,375,-.081),[.26,.029,.042])])

# Thin wall over the two arched nasal passages. Do not fill the crest
# with the brain or a solid slab of bone. The lower skull is separate.
def crest_wall():
    profile = [(175,270), (209,257), (248,246), (294,238), (335,240), (373,247), (389,251)]
    for i, t in enumerate(np.arange(8)*np.pi/4):
        offset = np.array([0., .043*np.cos(t), .054*np.sin(t)])
        line = [P3(x,z,0) + offset for x,z in profile]
        for j, (a,b) in enumerate(zip(line, line[1:])):
            yield f"skull_crest_{i}_{j}", "head", a,b,.021
    yield "skull_crest_end", "head", P3(391,250,-.022),P3(391,250,.022),.041
ANATOMY["shell"] = list(crest_wall())

CLAY={"nail":(.125,.093,.083),"beak_up":(.069,.051,.041),"nostril":(.022,.014,.011),
      "ridge":(.36,.185,.072),"crest":(.36,.14,.064)}
MAIN="views:side"
DELIGHT=.32
ROUGH=[.46,.39,.43,.57,.45]
NO_BIG=["nail","nostril","ridge","beak_up","crest"]
SPLIT_X=.85
PAINT={
 "hside":dict(yaw=90,pitch=0,at=(3.42,.09,2.765),w=1.48,sq=True,refs=["head_side","eye"],what="Exact left profile of the face from the flat nostrils on the left through the eye and cheek to the side of the neck. The tip of the swept crest falls outside the frame. Closed lips with a hair thin separation. Preserve the position of the amber iris and the oval nostril exactly."),
 "h45":dict(yaw=51,pitch=5,at=(3.08,.12,2.725),w=1.89,sq=True,refs=["head_34","head_side"],what="Head portrait from the front left. The single long curved crest is red ochre with faint transverse dark marks. Correct iris position on the template."),
 "hfront":dict(yaw=0,pitch=0,at=(3.38,0,2.747),w=1.34,sq=True,refs=["head_front","head_34"],what="Viewed straight in the face. The shoulders and back are behind the narrow head. A single central narrow strip of orange crest, eyes on both sides, paired oblique nostrils, closed mouth with slate beak."),
 "htop":dict(yaw=112,pitch=38,at=(3.03,0,2.905),w=2.44,refs=["top","head_side","crest_skin"],what="Above and behind the animal's long burnished russet crest. One single slightly banded crest which extends rearward over the neck, never a pair or two horns."),
 "front":dict(view="front",sq=True,refs=["side_nearlegs","sheet"],what="Exactly the front view only. Compact three digit front feet set closer to each other. Single central crest tube, tail hidden behind the body."),
 "back":dict(view="back",sq=True,refs=["side_nearlegs","sheet","top"],what="Exactly the back view, broad hips and heavy haunches, narrower fore feet glimpsed under belly, broad heel pads without toenails, almost horizontal tapering tail in the middle seen end on."),
 "q40":dict(yaw=42,pitch=7,refs=["side_nearlegs","sheet"],what="Three quarter view, camera from the front left. The duckbill, eyebrows and root of the swept crest in the foreground."),
 "q140":dict(yaw=138,pitch=11,refs=["side_nearlegs","top"],what="Three quarter view from behind at the left side, tail closer to the camera. The ridge of small russet conical scales goes from nape to tail tip."),
 "belly":dict(yaw=89,pitch=-48,refs=["side_nearlegs","bottom"],what="An unusual view from below. Same colour scheme. The belly has pale warm folds and creases. Show the pads on the undersides of all four feet, inner sides of legs, dewlap, tail and beak."),
 "forefoot":dict(yaw=46,pitch=10,at=(1.927,.157,.355),w=1.04,sq=True,refs=["hand_front","hand_side"],what="Tight crop of both delicate fore feet and wrists from the front left. Three compact closely joined fingers on each foot with blunt brown grey nail caps, no claws. Hind feet much larger in the background."),
 "hindfoot":dict(yaw=55,pitch=10,at=(.107,.55,.416),w=1.335,sq=True,refs=["foot_front","foot_side"],what="Tight crop on the hind feet and ankles from the front left. Each has three distinct weight bearing fleshy toes with a single blunt worn hoof on each. Never sharp or curved into claws."),
 "inner":dict(yaw=-90,pitch=0,at=(1.03,.47,.525),w=3.33,clip=[((0,-1,0),0.),((0,0,1),1.175)],refs=["bottom","foot_side"],what="Only the inner sides of the two left legs with everything above them removed exactly as in the first image. Large hind leg at left, small fore leg at right. Lighter smoother hide on the inner leg with deep creases and small pebbled scales, small dark hooves."),
}
def detail(x,y,z,w,what,refs,yaw=86,pitch=6,sq=False):
    return dict(yaw=yaw,pitch=pitch,at=(x,y,z),w=w,what=what,refs=refs,sq=sq,detail=True)
PAINT.update({
 "d_crest":detail(2.98,0,3.015,2.325,"the distinctive arched bony crest over the face and the base of its neck",["head_side","crest_skin"],88,7),
 "d_eye":detail(3.374,.187,2.837,.683,"its left eye, narrow scaly lids, cheek and lower edge of the crest",["eye","head_34"],70,2,True),
 "d_lips":detail(3.79,.084,2.561,.918,"its broad bill, nostrils and closed lips. A single neat thin parted line between upper and lower bill. There must be no second line below the lower bill or across the chin",["head_side"],43,-7,True),
 "d_neck":detail(2.563,.242,2.191,1.891,"its neck meeting the shoulder",["skin_neck","head_side"],79,2),
 "d_arm":detail(1.912,.366,1.411,1.758,"its forelimb, shoulder and elbow",["skin_neck","hand_side"],70,-5,True),
 "d_chest":detail(1.885,.203,1.492,1.91,"its chest from in front, folds, throat, shoulders. Restore all tiny missing black dots under the chest to normal wrinkled skin",["skin_neck","sheet"],12,-9,True),
 "d_shoulder":detail(1.32,.55,2.174,2.21,"the shoulders and ribs with broken ivory stripes",["skin_flank","side"],90,6),
 "d_flank":detail(.647,.645,1.694,2.12,"its flanks and lower belly with the creases and scales at the thigh",["skin_flank","side"],90,-13),
 "d_hip":detail(-.024,.619,2.228,2.31,"its left hip and upper thigh",["skin_flank","side"],92,11),
 "d_thigh":detail(.152,.644,1.235,1.82,"muscular thigh, folded knee and hock",["foot_side","skin_flank"],86,-2,True),
 "d_rump":detail(-.426,.39,1.952,2.025,"the rump, tail base and the back of the thigh",["skin_flank","top"],147,9,True),
 "d_back":detail(.726,.15,2.619,3.168,"its back from above, flecked with ivory and the line of tiny amber conical scales",["back_crest","top"],90,69),
 "d_tail":detail(-1.527,.232,2.207,2.49,"the base of the flattened tail and the end of the stripe pattern",["side","back_crest"],90,8),
 "d_tip":detail(-3.708,.08,1.997,2.825,"the tapering tip of the tail with the last cream spots",["side","skin_flank"],91,9)
})
NOHEAD=((-12,-5,-5),(2.896,5,5))
CAMS=[("side","views",1.,True,dict(feet=(.245,.399),hide=[((3.36,.18,2.85),.11,.22)])),
      ("front","views",.29,False,dict(box=NOHEAD)),("back","views",.35,False),
      ("top","views",.46,False,dict(sv=1.224)),("bottom","views",.32,False,dict(sv=1.266))]
for n,c in PAINT.items():
    option=dict(box=NOHEAD) if n in ("q40","front","q140") else {}
    gain=1.5 if n.startswith("d_") else (1.32 if n in ("h45","hside","forefoot","hindfoot") else .92)
    CAMS.append((n,"paint",gain,n not in ("front","back","hfront"),option))


from form import UV_DENSITY
def charts(P,T,L,names,tag,W,G):
    from form import charts as sections
    c=P[T].mean(1)
    head=(c[:,0]>S(239))|((c[:,0]>S(415))&(c[:,2]>REF.Z(276)))
    neck=(c[:,0]>S(333))&(c[:,2]>1.45)
    return sections(sys.modules[__name__],P,T,L,names,tag,W,G,head=head,fore=(1.926,.695,1.128),
        hind=(.179,.855,1.057),tail=-.981,sole=.042,split_neck=neck)

SHOTS={
 "compare":{"side":dict(cam="side",at=[-.42,0,1.907],w=9.318,size=[1672,941]),
            "front":dict(cam="front",at=[0,0,1.68],w=3.63,size=[1254,1254]),
            "q":dict(cam=[47,6],at=[-.19,0,1.61],w=7.386,size=[1672,941])},
 "head":{"face":dict(cam="side",at=[3.,0,2.77],w=2.41,size=[1450,900]),
         "profile":dict(cam=[39,6],at=[3.04,.06,2.701],w=2.31,size=[1320,1160])},
 "feet":{"fore":dict(cam=[54,10],at=[1.93,.178,.44],w=1.09,size=[1254,1254]),
         "hind":dict(cam=[58,9],at=[.09,.56,.45],w=1.31,size=[1254,1254])},
 "beauty":{"field":dict(cam=[64,4],at=[-.27,0,1.634],w=9.653,size=[1920,1080],persp=23,light="sun")}}
POSE_SHOTS=["step","graze","neck_turn","mouth","tail","lie"]

