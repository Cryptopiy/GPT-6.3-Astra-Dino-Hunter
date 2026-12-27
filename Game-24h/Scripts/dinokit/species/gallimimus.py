"""Gallimimus. The S-shaped throat is measured in world X sections.
Profile control points are from side_nearlegs, radii from the axial plan,
upper arms and shanks checked against front and back on the turntable.
"""
import numpy as np
from form import Plate, volume, rail, soles, features
import sys
NAME="Gallimimus"
FOLDER="gallimimus"
PPM,OX,GZ=264.83,690,863
REF=Plate(PPM,OX,GZ)
P3,S=REF.P3,REF.S
BODY=[
 (149,119,161,.059,141),(161,111,170,.077,140),(176,110,181,.086,141),
 (190,120,199,.084,155),(203,130,217,.079,170),(220,151,245,.075,196),
 (239,174,282,.074,220),(257,199,314,.078,254),(280,232,357,.081,290),
 (300,260,385,.084,319),(324,288,411,.090,346),(343,305,444,.098,365),
 (366,320,478,.111,396),(382,326,495,.126,409),(405,332,508,.151,427),
 (430,332,519,.177,431),(461,328,525,.207,432),(490,323,532,.234,428),
 (514,320,538,.249,429),(540,319,541,.259,429),(566,317,542,.26,430),
 (592,316,542,.251,426),(630,317,536,.238,421),(668,316,529,.229,407),
 (690,316,520,.224,402),(730,319,499,.214,397),(780,328,477,.202,396),
 (833,335,462,.162,396),(886,342,453,.141,397),(959,350,444,.117,396),
 (1052,363,438,.091,399),(1145,374,434,.071,403),(1250,382,431,.055,406),
 (1380,396,429,.043,411),(1510,409,430,.033,419),(1570,417,433,.025,425),
 (1600,423,436,.019,429),(1626,430,437,.009,434)]
SKULL=[
 (42,147,161,.026,155),(48,143,164,.042,155),(57,140,164,.048,154),
 (73,135,162,.049,151),(91,129,160,.053,147),(107,122,160,.061,144),
 (118,116,161,.071,141),(130,109,163,.084,137),(141,107,166,.093,136),
 (156,106,169,.096,136),(169,107,171,.093,137),(183,117,166,.077,139),
 (194,129,156,.061,141)]
HIND=[
 (330,648,715,.103,.224,2.),(351,620,740,.089,.282,2.1),
 (389,598,751,.077,.338,2.2),(425,585,739,.073,.346,2.),
 (453,572,715,.068,.343,2.),(482,562,689,.066,.336,2.),
 (511,558,661,.065,.322,2.),(537,557,651,.066,.308,2.1),
 (552,559,656,.068,.305,2.2),(575,566,663,.073,.306,2.),
 (593,577,671,.078,.304,2.),(612,596,676,.08,.28,2.),
 (631,616,682,.078,.246,2.),(652,641,692,.075,.209,2.),
 (672,660,705,.07,.192,2.),(690,673,716,.074,.193,2.),
 (701,676,719,.076,.193,2.15),(712,678,718,.077,.189,2.),
 (727,679,715,.083,.177,2.),(748,675,708,.091,.164,2.),
 (777,668,699,.093,.162,2.),(798,660,693,.091,.168,2.),
 (817,653,688,.087,.179,2.),(834,640,687,.079,.192,2.1),
 (848,638,689,.075,.202,2.1),(860,638,686,.081,.195,2.1)]
FORE=[
 (364,386,425,.093,.175,2.),(394,370,441,.109,.233,2.),
 (421,366,443,.123,.281,2.),(447,373,456,.134,.303,2.),
 (476,390,465,.151,.312,2.),(504,412,474,.168,.307,2.),
 (525,433,480,.176,.3,2.),(541,436,481,.178,.296,2.),
 (553,424,475,.185,.294,2.),(568,407,460,.19,.29,2.),
 (581,393,443,.188,.281,2.),(596,373,413,.186,.274,2.),
 (605,368,396,.185,.27,2.),(617,365,388,.191,.265,2.),
 (627,361,382,.198,.263,2.)]

def tube(m,part,points,r,k=.007):
    rail(m,part,[P3(*p) for p in points],np.asarray(r)/PPM,k,22)
def toes(m):
    # Scaled phalanges II, III and IV. Only the toe pads reach the floor.
    for j in (0,-1,1):
        gap=.092*j
        dx=0 if j==0 else (39 if j>0 else 31)
        def p(px,u,z):return (px+dx*u,z,.142+gap*u)
        tube(m,"hindleg",[p(664,0,838),p(647,.19,847),p(622,.46,851),
              p(598,.75,852),p(578,1,852)],[16.4,16,13,11.8,10.3],.014)
        for x,u in [(627,.42),(601,.72),(580,.98)]:
            volume(m,"hindleg",P3(*p(x,u,854)),(.043,.038,.039),.009)
        tube(m,"nail",[p(579,1,851),p(569,1.055,851),p(561,1.116,853),
                        p(556,1.14,857),p(554,1.165,860)],
                [7.6,6.6,5.6,3.8,1.12],.0035)
    volume(m,"hindleg",P3(662,849,.139),(.095,.071,.061),.018)
    volume(m,"hindleg",P3(697,702,.136),(.078,.06,.085),.01)

def fingers(m):
    digits=[[(379,614,.207),(362,635,.183),(350,650,.174),(340,662,.17)],
            [(376,620,.229),(361,643,.231),(350,666,.231),(345,687,.233)],
            [(378,623,.25),(371,642,.27),(367,665,.274),(365,681,.272)]]
    tips=[[(340,662,.17),(337,669,.167),(337,676,.164),(341,682,.161)],
          [(345,687,.233),(343,695,.228),(344,703,.22),(348,710,.211)],
          [(365,681,.272),(363,689,.267),(365,697,.259),(368,701,.25)]]
    for j,q in enumerate([.85,1,.88]):
        tube(m,"foreleg",digits[j],np.array([6.7,5.25,4.6,4.7])*q,.0052)
        for p in digits[j][1:]:
            volume(m,"foreleg",P3(*p),(.021*q,.02*q,.023*q),.005)
        tube(m,"nail",tips[j],np.array([4.3,3.7,2.77,1.05])*q,.003)

def build(h=.0059):
    from sdf import Model
    m=Model(lo=(-3.59,-.027),hi=(2.51,2.914),ymax=.421,h=h)
    REF.section(m,"torso",BODY,0,cap=(.019,.051))
    REF.limb(m,"hindleg",HIND,lambda x,y,z:.013+.091*((z-1.11)/.66).clamp(0,1),.105)
    volume(m,"hindleg",P3(604,552,.207),(.129,.092,.098),.032)
    toes(m)
    REF.limb(m,"foreleg",FORE,lambda x,y,z:.009+.072*((z-1.37)/.34).clamp(0,1),.091)
    volume(m,"foreleg",P3(460,542,.239),(.074,.065,.074),.012)
    fingers(m)
    REF.section(m,"skull",SKULL,.033,(.037,.011),exp=(1.97,2.5))
    volume(m,"skull",P3(141,140,.061),(.085,.044,.065),.028)
    volume(m,"skull",P3(140,126,.067),(.067,.041,.05),.018)
    tube(m,"brow",[(83,133,.032),(106,126,.047),(121,119,.067),
               (135,115,.084),(148,116,.087),(163,122,.086),(174,128,.08)],
               [1.33,2.37,3.03,3.74,4.,3.38,2.1],.008)
    volume(m,"skull",P3(138,129,.119),(.04,.035,.038),.008,0,True)
    volume(m,"nostril",P3(96,139,.054),(.016,.012,.0068),.0025,27,True)
    return soles(m)


EYE=np.array([2.079,.0598,2.7716])
EYE_R=.0374
EYE_OPEN=(.02755,.0245,-.029)
EYE_AXIS=np.array([.275,.961,.036])
EYE_AXIS/=np.linalg.norm(EYE_AXIS)
EYE_IRIS=.824
EYE_PUPIL=.334
EYE_COL=dict(inner=(.38,.184,.073),outer=(.202,.078,.024),ball=(.054,.031,.023))
LID_FALL=1.44
MOUTH_LINE=[(144,148),(135,147),(123,147),(106,148),(95,149),(81,151),
            (65,153),(48,155),(35,156),(29,156)]
CHEEK=[(144,148),(151,148),(160,149),(166,150)]
JAW_POLY=[(29,189),(142,202),(161,189),(170,160),(166,150)]
LIP_SOFT=.047
CUT_BAND=.036
ORBIT_SOFT=.022
MOUTH_IN=dict(scale=.25,roof=.015,floor=.008,deep=.076,rise=.009,tongue_length=.658,tongue_radius=.023,tongue_height=.009)
HEAD_PARTS=["skull","brow","nostril"]
FIT=[("side",1.,{}),("front",.32,{})]
CLAY={"nail":(.161,.119,.084),"nostril":(.021,.012,.008),"brow":(.34,.26,.16)}
def _ease(x,a,b):
    f=np.clip((x-a)/(b-a),0,1)
    return f*f*(3-2*f)
def _lip(px):return np.interp(px,*np.array(MOUTH_LINE,float)[::-1].T)
def finish_shape(P):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    p=P.copy()
    lip=_lip(x)-z
    p[:,1]*=1-.155*np.exp(-((z-133)/10)**2)*_ease(x,76,88)*_ease(x,124,111)
    p[:,1]*=1-_ease(x,151,134)*(.09*np.exp(-(lip/1.82)**2)-.026*np.exp(-((abs(lip)-2.51)/1.44)**2))
    return p
def preserve_trunk(P,base):
    # Prevent the far view from thickening the arms or welding the fingers.
    h=_ease(base[:,0],1.61,1.93)
    b=_ease(base[:,0],1.5,1.07)*_ease(base[:,0],-.66,-.05)
    t=_ease(base[:,2],1.54,1.24)
    w=1-(1-.58*b)*(1-t*.983)*(1-.954*h)
    return P+(finish_shape(base)-P)*w[:,None]
def guide_marks(P,col):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    col[(abs(z-_lip(x))<.75)&(x<144)]=(.04,.023,.013)
    col[(x>121)&(x<196)&(abs(z-129-(x-136)*.16)<7.8)&(abs(P[:,1])>.065)]=(.109,.082,.062)


COVER="Very fine, short, downy contour feathers combed in the direction of the anatomy. Warm fawn and darker ash-brown roan with irregular subtle flecks. A charcoal bib with a slim pale stripe. Only the bill, hands, slender feet and lower shanks are bare and scaled. No long wing or tail plumes or wing fan."
PAINT={
 "hside":dict(yaw=90,pitch=0,at=(2.071,.048,2.669),w=.89,sq=True,refs=["head_side","eye","head_34"],what="Exact side profile of its small head. One neat line of closed bill, an oval nostril, amber-brown eye with dark outline and cream streak behind. Caramel-flecked feathery brow. The lower throat and eye mask are deep charcoal."),
 "h45":dict(yaw=46,pitch=4,at=(2.075,.03,2.68),w=.816,sq=True,refs=["head_34","head_side","eye"],what="Head from the front left with a narrow long toothless gray bill, brown eye surrounded by charcoal skin, small oval nostril. Tufted dry down over the eyebrows and the forehead."),
 "hfront":dict(yaw=0,pitch=0,at=(2.149,0,2.665),w=.608,sq=True,refs=["head_front","head_34"],what="Direct head-on close portrait. Both prominent brown eyes flank the narrow forehead. Foreshortened duck-like grey bony bill with one nostril on either side, dark bare cheeks, throat dark slate."),
 "hplan":dict(yaw=90,pitch=87,at=(2.04,0,2.704),w=1.03,refs=["head_34","top"],what="Top view of the crown and tapering bill of one animal. Feathery tawny pale crown with a streak of darker brown, soft silky nape, end of the bill in warm granite grey."),
 "front":dict(yaw=0,pitch=-1,sq=True,refs=["sheet","head_front","foot_front"],what="Full height seen head on, an extremely slim bird-like dinosaur. Buff chest under a dark front of the neck, both narrow arms, both reaching hands with three relaxed digits, two long slender hind legs and scaled feet."),
 "back":dict(yaw=180,pitch=2,sq=True,refs=["sheet","top","down_flank"],what="Entire animal from behind, long pointed tail foreshortened towards the camera, pale tan down has fine subtly streaked darker tips, backside of hind legs and long neck, back of the small head."),
 "q40":dict(yaw=41,pitch=6,refs=["side_nearlegs","sheet","head_34"],what="A single small-headed ostrich-like dinosaur from front left with a narrow closed bill and a long neck, naturally mottled brownish-tan above, cream below. Long clawed fingers curling gently inwards on the two small arms, three flat toes on each of the two strong hind legs."),
 "q140":dict(yaw=139,pitch=11,refs=["side_nearlegs","top","down_flank"],what="Three quarter view seen from behind and above. Long tapering tail held straight behind the body. Streaks of dark umber on dorsal side, lighter flanks. Faint darker speckles on each muscular thigh."),
 "belly":dict(yaw=88,pitch=-56,refs=["bottom","foot_side","side_nearlegs"],what="From beneath looking up at the creamy underside, tail, both hands and both bare feet of a single animal. No extra toes, no extra claws."),
 "hand":dict(yaw=63,pitch=-6,at=(1.174,.232,.879),w=.732,sq=True,clip=[((0,-1,0),0.)],refs=["hand","side_nearlegs"],what="A single dangling hand with three distinct long scaled fingers ending in dark nail tips. Fine taupe scales with paler raised scutes. Wrist fringed with tawny down."),
 "hindfoot":dict(yaw=9,pitch=24,at=(.276,.161,.214),w=.88,sq=True,clip=[((0,-1,0),0.),((1,0,0),.708)],refs=["foot_front","foot_side"],what="One long scaly foot with exactly three toes spread on the ground, short smoky horn-coloured nails, warm grey fine scutes on a long bird-like ankle."),
 "inner":dict(yaw=-89,pitch=3,at=(.25,.148,.247),w=.939,sq=True,clip=[((0,-1,0),0.),((0,0,1),.59)],refs=["foot_side","foot_front"],what="One bare scaly foot seen from the inside in direct profile, pale stone grey wrinkled skin, brown horn nails. Three toes resting flat on the ground.")
}
def detail(x,y,z,w,what,refs,yaw=86,pitch=6,sq=False):
    return dict(yaw=yaw,pitch=pitch,at=(x,y,z),w=w,what=what,refs=refs,sq=sq,detail=True)


RIG=dict(
 mass_kg=445,
 spine=[("hips",690,360),("spine_01",623,361),("spine_02",550,369),("spine_03",480,375),
        ("spine_04",412,387),("neck_01",363,373),("neck_02",320,330),
        ("neck_03",286,283),("neck_04",253,230),("neck_05",219,177),("head",176,137)],
 tail=[(768,387),(849,393),(935,397),(1027,398),(1122,401),(1220,405),
       (1323,409),(1422,413),(1514,419),(1595,428)],
 fore=[("shoulder",411,384,.136),("upperarm",403,448,.201),("lowerarm",458,544,.235),
       ("hand",383,604,.231),("finger",365,632,.192)],
 fingers=[("finger2","hand",361,643,.231),("finger3","hand",371,642,.27)],
 hind=[("thigh",690,360,.172),("shin",603,549,.183),("foot",698,705,.137),
       ("toes",666,841,.142)],
 jaw=(166,150,0),throat=(234,235,0),belly=(540,496,0),
 markers={"snout":("head",40,153,0),"mouth":("jaw",54,161,0),"nostril":("head",96,139,.054),
          "tail_tip":("tail_10",1628,434,0)})
for side,sign in [("_l",1),("_r",-1)]:
    for marker,joint,x,z,y in [("fingertip","finger2",348,710,.211),("handheel","hand",389,607,.232),
                              ("toetip","toes",554,860,.142),("heel","foot",683,860,.137)]:
        RIG["markers"][marker+side]=(joint+side,x,z,y*sign)
SKIN=dict(socket_diffusion=78,fore=dict(first=1,diffuse=58,sure=.375,free=.19,reach=.589,blade=(.128,.104,.18)),
          hind=dict(first=0,sure=.696,free=.42,reach=.61),neck_soft=.129,
          trunk_axis="curve",head_blend=.087,head_parts=HEAD_PARTS,
          rigid=["nail","brow"],throat_r=(.124,.113,.126),belly_r=(.31,.235,.124))
def jaw_mask(P,part,names):
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    line=_lip(x)+.09*np.maximum(0,x-144)
    blend=.94+10*_ease(x,126,166)
    return _ease(z-line,-blend,blend)*(1-_ease(x,135,210))
def density(P,L,names):
    d=features(sys.modules[__name__],P,L,names,.429)
    d+=(np.linalg.norm((P-P3(359,665,0))*[1,0,1],axis=1)<.215)*7.58
    d+=(np.linalg.norm((P-P3(622,840,0))*[1,0,1],axis=1)<.245)*3.35
    d+=_ease(OX-P[:,0]*PPM,197,119)*2.21
    return d

ANATOMY=dict(heart=(.774,.345,0.),lung=(.563,.627),spine_depth=.184,
    brain=(P3(150,129,0),[.061,.039,.037]),
    skull=[("skull_front","head",P3(88,142,0),[.146,.041,.028]),
           ("skull_back","head",P3(143,129,0),[.108,.073,.06]),
           ("jawbone_l","jaw",P3(98,155,.032),[.151,.013,.012]),
           ("jawbone_r","jaw",P3(98,155,-.032),[.151,.013,.012]),
           ("jaw_angle_l","jaw",P3(147,154,.048),[.068,.022,.021]),
           ("jaw_angle_r","jaw",P3(147,154,-.048),[.068,.022,.021])])
MAIN="views:side"
DELIGHT=.456
ROUGH=[.572,.406,.451,.627,.505]
NO_BIG=["nail","nostril","brow"]
SPLIT_X=.475


PAINT.update({
 "d_iris":detail(2.095,.071,2.77,.274,"a single large brown eye, dark pupil inside amber umber iris, ring of tiny charcoal scales, soft fawn feathers above",["eye","head_34"],70,2,True),
 "d_bill":detail(2.256,.036,2.688,.495,"the long toothless warm grey bill in profile, oval nostril, a charcoal mouth line and the soft underside of its lower bill",["head_side","eye"],84,-9,True),
 "d_brow":detail(2.006,.034,2.775,.547,"fine tawny bristles making a pale brow stripe across a small dark eye mask and converging on the smooth forehead of the rounded bird-like head",["head_34","head_front"],81,39,True),
 "d_neck":detail(1.622,.057,2.222,.919,"several subtle pencil lines of pale cream in the short down of the sides of the neck, drifting down and back",["neck_down","head_side"],78,5,True),
 "d_throat":detail(1.768,.038,2.313,.793,"dark charcoal throat at the front of the neck, soft grey down below the pale bill",["neck_down","head_34"],23,-26,True),
 "d_chest":detail(.994,.111,1.591,1.09,"both upper arms hanging free on a slender chest. A dark stripe of down coming down the throat merges into a warm buff breast",["neck_down","side","sheet"],17,-14,True),
 "d_flank":detail(.542,.227,1.618,.797,"roan fawn flank down fading into pale belly behind a slim folded forearm, hair-fine mottling",["down_flank","side"],112,9,True),
 "d_digits":detail(1.264,.228,.742,.529,"three hanging bird-like fingers and their curled dark nail tips. Small pale-grey scutes on the knuckles",["hand","side"],79,-3,True),
 "d_thigh":detail(.185,.276,1.389,1.05,"strong muscular thigh, pale-tipped fawn down running down over the top of the knees",["down_flank","side"],116,11,True),
 "d_hock":detail(.015,.144,.737,.813,"pale scaly shank meeting feathered calf, long bird-like leg. Fine bands on bare skin",["foot_side","foot_front","side"],127,3,True),
 "d_toes":detail(.294,.142,.094,.72,"foot from the front. Fan of THREE long toes splayed on the ground, short grey-brown curved claws. The middle toe extends further.",["foot_front","foot_side"],1,39,True),
 "d_back":detail(.19,.035,1.914,1.39,"warm reddish tan down with brown speckles and darker centre stripe, between the hips and shoulders",["top","down_flank"],115,67),
 "d_tail":detail(-1.596,.034,1.744,2.71,"long stiff straight tapering tail in fine fawn down, a line of dark stippling on top fading towards the tip",["top","down_flank","side"],87,18)
})
for k in ["d_toes","d_digits","d_hock"]:PAINT[k]["clip"]=[((0,-1,0),0.)]
PAINT["d_toes"]["clip"].append(((1,0,0),.7))
NOHEAD=((-12,-5,-5),(1.796,5,5))
CAMS=[("side","views",1.,True,dict(feet=(.148,.347),hide=[((2.084,.091,2.773),.081,.123)])),
      ("front","views",.32,False,dict(box=NOHEAD)),("back","views",.31,False),
      ("top","views",.574,False,dict(sv=1.02)),("bottom","views",.23,False,dict(sv=1.17,box=NOHEAD))]
for n,c in PAINT.items():
    opt=dict(box=NOHEAD) if n in ("q40","front","q140","belly","back") else {}
    gain=1.446 if n.startswith("d_") else (1.51 if n in ("h45","hside","hand","hindfoot") else .92)
    CAMS.append((n,"paint",gain,n not in ("front","back","hfront"),opt))


from form import UV_DENSITY
def charts(P,T,L,names,tag,W,G):
    from form import charts as sections
    x,y,z=P[T].mean(1).T
    return sections(sys.modules[__name__],P,T,L,names,tag,W,G,
       head=(x>S(195)),fore=(1.017,.371,1.301),hind=(.18,.376,1.036),
       tail=-.46,sole=.027,split_neck=(x>S(345)))

SHOTS={
 "compare":{"side":dict(cam="side",at=[-.539,0,1.463],w=6.38,size=[1672,941]),
            "front":dict(cam="front",at=[0,0,1.447],w=3.116,size=[1254,1254]),
            "q":dict(cam=[44,5],at=[-.218,0,1.382],w=5.91,size=[1672,941])},
 "head":{"face":dict(cam="side",at=[2.033,0,2.669],w=1.054,size=[1450,900]),
         "profile":dict(cam=[37,3],at=[2.078,.045,2.654],w=.79,size=[1320,1160])},
 "feet":{"fore":dict(cam=[68,5],at=[1.152,.219,.835],w=.729,size=[1254,1254]),
         "hind":dict(cam=[58,9],at=[.197,.141,.205],w=.82,size=[1254,1254])},
 "beauty":{"field":dict(cam=[64,4],at=[-.465,0,1.57],w=6.69,size=[1920,1080],persp=23,light="sun")}}
POSE_SHOTS=["step","graze","neck_turn","mouth","tail","lie"]
PLUMAGE=dict(body=9,neck=10,tail=7)
TEX_LIMIT={"Body":2048,"Rear":2048}

def own_feet(P,W,ids):
    """The inner toes nearly meet under the body: nothing below the ankles may follow the trunk or the other foot."""
    for sd,s in (("_l",1),("_r",-1)):
        m=(P[:,2]<.42)&(P[:,1]*s>0)&(P[:,0]<.75);leg=[ids[k+sd] for k in ("thigh","shin","foot","toes")]
        lost=1-W[:,leg].sum(1);keep=W[:,leg].copy();x=np.where(P[:,0]>.12,1.,0.)*(P[:,2]<.16)
        bad=m&(lost>.02);W[bad]=0;W[np.ix_(bad,leg)]=keep[bad]
        W[bad,ids["toes"+sd]]+=(lost*x)[bad];W[bad,ids["foot"+sd]]+=(lost*(1-x))[bad]
    return W

def articulate(P,T,W,ids,L,names):
    """The three narrow phalanges share the proximal web only."""
    W=own_feet(P,W,ids)
    from scipy.spatial import cKDTree
    import mesh
    arms=[[(362,635,.183),(350,650,.174),(340,662,.17),(341,682,.161)],
          [(361,643,.231),(350,666,.231),(345,687,.233),(348,710,.211)],
          [(371,642,.27),(367,665,.274),(365,681,.272),(368,701,.25)]]
    x,z=OX-P[:,0]*PPM,GZ-P[:,2]*PPM
    sm=mesh.uniform_smoother(T,len(P))
    for sd,s in (("_l",1),("_r",-1)):
        Q=P*[1,s,1]
        m=(Q[:,1]>.102)&(x<400)&(x>305)&(z>606)&(z<735)
        if not m.any():continue
        d=[]
        for r in arms:
            c=np.array([P3(*p) for p in r])
            ln=np.concatenate([np.linspace(u,v,32) for u,v in zip(c,c[1:])])
            d.append(cKDTree(ln).query(Q[m])[0])
        score=np.exp(-np.minimum((np.stack(d,1)/.016)**2,30))
        f=np.zeros((len(P),3));f[m]=score/score.sum(1,keepdims=True)
        for i in range(5):f=np.where((z<653)[:,None],.65*f+.35*(sm@f),f)
        ratio=m*_ease(z,619,652)
        W*=1-ratio[:,None]
        W[:,[ids[key+sd] for key in ("finger","finger2","finger3")]]+=ratio[:,None]*f
    return W



# ---- down (down.py): where tufts grow, which way they lie, how long they are
DOWN=dict(cover=6.4,aspect=.37,rise=(.06,.24),mess=.15,contrast=1.42,saturation=1.18,gain=1.14,pivot=.17)
def down_field(p,n,zone,rg):
    """keep 0..1, growth axis, length (m) for points of the skin"""
    zone=np.asarray(zone);x,y,z=p.T;s=np.where(y>=0,1.,-1.);u,v=OX-x*PPM,GZ-z*PPM
    def chain(pts):
        q=np.array([[ (OX-a)/PPM,(GZ-b)/PPM] for a,b in pts]);d2=np.full(len(p),1e9);A=np.zeros((len(p),2))
        for a,b in zip(q,q[1:]):
            d=b-a;l=np.linalg.norm(d);t=np.clip(((p[:,[0,2]]-a)@d)/l**2,0,1);r=((p[:,[0,2]]-a-t[:,None]*d)**2).sum(1)
            w=np.exp(-r/.006);A+=w[:,None]*d/l+1e-9*d;m=r<d2;d2[m]=r[m]
        return A/np.maximum(np.linalg.norm(A,axis=1,keepdims=True),1e-9)
    trunk=chain([(110,128),(150,122),(178,134),(219,177),(253,230),(286,283),(320,330),(363,373),(430,380),(550,369),(690,365),(850,393),(1220,405),(1640,434)])
    arm=chain([(411,384),(403,448),(458,544),(383,604),(365,632)]);leg=chain([(690,340),(640,440),(603,549),(698,705),(690,840)])
    flank=1-np.abs(n[:,2]);neck=1-_ease(u,330,420);tail=_ease(u,760,860)
    A=np.stack([trunk[:,0],s*.05*n[:,2],trunk[:,1]-.42*flank*(1-neck)*(1-.65*tail)],1)
    L=.078-.026*neck+0*u;L=np.where(tail>0,L*(1-tail)+tail*np.interp(u,[800,1100,1450,1630],[.080,.070,.045,.026]),L)
    k=np.ones(len(p))
    f=zone=="foreleg";t=_ease(v,400,470);A[f]=(A*(1-t[:,None])+np.stack([arm[:,0],0*s,arm[:,1]],1)*t[:,None])[f];L[f]=np.interp(v,[400,520,575,612],[.072,.055,.042,.026])[f];k[f]*=(1-_ease(v+rg.uniform(-7,7,len(p)),594,608))[f]
    f=zone=="hindleg";t=_ease(v,470,560);A[f]=(np.stack([.35*trunk[:,0]+.2*leg[:,0],.1*s,-.9+0*s],1)*(1-t[:,None])+np.stack([leg[:,0],.05*s,leg[:,1]],1)*t[:,None])[f];L[f]=np.interp(v,[330,520,600,665],[.082,.070,.050,.024])[f];k[f]*=(1-_ease(v+rg.uniform(-12,12,len(p)),640,664))[f]
    # head: crown and nape above the eye stripe, throat behind the jaw; face and bill stay bare
    h=u<205;line=np.interp(u,[104,118,135,150,163,175,190,205],[121,117,113.5,113,117,124,126,120]);low=np.interp(u,[140,160,176,190,205],[176,168,160,150,140])
    j=rg.uniform(-2,2,len(p));top=(v+j<line)&(u>112+j)&(n[:,2]>.1);thr=(v+j>low)&(u>150)|(u>178)&(v>line)
    k[h]*=(top|thr)[h];L[h]=np.interp(u,[108,130,160,205],[.018,.028,.042,.052])[h]
    k[np.isin(zone,["nail","nostril"])]=0;k[u>1632]=0
    return k,A,L*(.90-.12*neck)

def fold_skin(P,T,W,bones,iterations=110):
    """The whole ham swings with the femur (not only the knee), the flank in front of it is a soft web as in an ostrich."""
    import mesh
    x,y,z=P.T;hip=P3(690,360,0);knee=P3(603,549,0);a=(knee-hip)[[0,2]];l2=a@a
    q=P[:,[0,2]]-hip[[0,2]];h=q@a/l2;hc=np.clip(h,0,1);d=np.linalg.norm(q-hc[:,None]*a,axis=1)
    r=.24-.09*hc
    trunk=[i for i,n in enumerate(bones) if n.startswith(("hips","spine","belly","tail"))]
    W=W.copy()
    for sd,s in (("_l",1),("_r",-1)):
        m=_ease(d,r+.13,r-.05)*_ease(h,-.16,.50)*_ease(y*s,.015,.10)*(z>.9)
        part=W[:,trunk]*m[:,None];W[:,trunk]-=part;W[:,bones.index("thigh"+sd)]+=part.sum(1)
    g=_ease(x,-.62,-.40)*_ease(x,.90,.70)*_ease(z,.90,1.05)*_ease(z,1.98,1.80)
    arm=W[:,[i for i,n in enumerate(bones) if n.startswith(("upperarm","lowerarm","hand","finger"))]].sum(1);g=g*(1-np.clip(arm*4,0,1))
    ix=np.flatnonzero(g>.001);A=mesh.uniform_smoother(T,len(P))[ix];cols=np.flatnonzero(W[ix].max(0)>0);v=W[:,cols].astype(np.float64);M=.75*g[ix,None]
    for _ in range(iterations):v[ix]+=(A@v-v[ix])*M
    W[:,cols]=v
    return W
