"""Adult Gallimimus: sheets, close-ups, cameras and landmarks of the texture projection."""
import json
from pathlib import Path

SHARP = "head_side.png"
_boxes = Path(__file__).resolve().parents[2]/"build/dinos/gallimimus/crops/boxes.json"
HIRES = {
    "ga_head": ("side.png",(50,28,362,204),""), "ga_nape": ("side.png",(250,140,470,400),""), "ga_breast": ("side.png",(290,310,650,600),""),
    "ga_flank": ("side.png",(540,262,1020,600),""), "ga_hip": ("side.png",(800,300,1230,700),""), "ga_hand": ("side.png",(430,600,640,865),""),
    "ga_shank": ("side.png",(720,690,1120,1000),""), "ga_foot": ("side.png",(900,950,1115,1105),""), "ga_face": ("front.png",(770,8,902,130),""),
    "ga_crown": ("top.png",(30,400,290,540),""), "ga_back": ("top.png",(430,318,930,622),""), "ga_young": ("juvenile_side.png",(70,20,470,370),"")}
VIEWS = {"side": ("side",.00283,(905.,1087.)), "top": ("top",.003413,(733.6,471.)),
         "front": ("front",.003264,(836.,919.)), "back": ("back",.003264,(836.,916.))}
# the iris of the sheets must not end up on the eyelids
ERASE = {"side": [(239.5,93.5,14.5,12.5)], "front": [(797.5,61,8.5,8),(873.5,61,8.5,8)], "top": [(177,434,11,6),(178,505,11,6)]}


def standing():
    """landmarks of the side sheet: identical for head and trunk, moved with the bones for the leg that was swung forward"""
    from .sculpt import D,SHANK,BIND,SHEET,FOOT_SHIFT,carry
    keep = [(72,140),(80,122),(96,113.5),(110,118),(130,102),(160,91),(120,133.6),(180,124),(249,128.6),(180,142),(120,146),
            (239.5,81),(239.5,106),(225.5,94),(253.5,94),(291,109.5),(200,75),(215,111),(265,110),(255,62),(225,150),(262,165),
            (300,180),(320,240),(320,300),(345,360),(410,400),(470,420),(520,470),(610,546),(575,600),(531,682),(533,712),(533,748),(545,838),(523,822),(561,807),
            (640,330),(700,420),(740,360),(740,500),(700,560),(820,330),(912,350),(1000,360),(1100,390),(1250,380),(1400,372),(1550,368),(1700,367),(1850,369),(1960,374),(1978,376)]
    out = [(D.point(x,y),(x,y)) for x,y in keep]
    pts = []
    for y,a,b,*_ in SHANK[:-1]:
        for k in (.12,.5,.88):
            pts.append((a+(b-a)*k, y))
    pts += [(850,520),(900,520),(960,520),(880,470),(940,470)]
    for q in pts:
        m = carry([q])[0]
        out.append((D.point(*m), q))
    for q in ((1085,1028),(1062,1040),(1040,1030),(1070,1078),(1000,1055),(960,1062),(960,1080),(935,1060),(913,1083),(1040,1066),(1015,1086),(1030,1062)):
        out.append((D.point(q[0]+FOOT_SHIFT,q[1]), q))
    return out


def SOURCES():
    import numpy as np
    from .sculpt import P,S,EYE,EYE_AXIS,EYE_R
    from dinos.common.projection import projection, bilateral
    a = np.array(EYE_AXIS)/np.linalg.norm(EYE_AXIS)
    pupil = list(np.array(EYE)+a*EYE_R)
    face = [(pupil,(873.5,61)),(P(110,118,.047),(846.5,77.5)),(P(74,140,.016),(841,96)),(P(90,138,.047),(853,92)),(P(246,127,.118),(870,87)),(P(120,104,.030),(844,66)),
            (P(292,82,.137),(879,47)),(P(232,74,.112),(866,45)),(P(215,71,.045),(849,46))]
    front = [(P(300,200,.070),(860,152)),(P(320,300,.080),(864,239)),(P(400,440,.120),(874,355)),(P(610,546,.420),(960,450)),(P(531,682,.414),(960,568)),(P(533,712,.410),(960,594)),
             (P(533,748,.408),(960,624)),(P(552,846,.401),(954,697)),(P(528.5,833,.365),(943,678)),(P(566,815,.452),(971,679)),(P(640,430,.350),(938,350)),
             (P(842,640,.225),(904,548)),(P(951,797,.183),(892,668)),(P(941,916,.197),(899,771)),(P(931,1000,.215),(903,846)),(P(900,1060,.226),(906,893)),
             (P(931-150,1084,.226),(907,917)),(P(931-92,1084,.090),(857,916)),(P(931-55,1084,.355),(950,916))]
    back = [(P(960,790,.183),(761,662)),(P(948,916,.197),(760,772)),(P(940,1025,.222),(757,862)),(P(940,1080,.222),(757,914)),(P(985,560,.230),(757,455)),(P(930,700,.200),(757,585)),
            (P(985,480,.300),(720,390)),(P(931,1070,.36),(721,905)),(P(931,1070,.09),(793,905))]
    u = lambda s: 42+(s-71)*.8292
    top = [(P(s,z,y),(u(s),v)) for s,z,y,v in [
        (72,140,0,471),(110,113,.052,458.5),(180,95,.100,440),(240,90,.140,427.5),(258,72,.105,441),(290,90,.135,426),(320,200,.075,441.5),(400,360,.130,437),(480,370,.215,404),
        (560,360,.290,372),(640,370,.350,346),(760,380,.405,334),(860,385,.390,345),(960,380,.320,362),(1060,380,.235,401),(1226,370,.146,424),(1467,360,.093,440),(1709,362,.053,453),(1965,373,.004,469)]]
    top = [([x,s*y,z],(q,471-(v-471)*s)) for (x,y,z),(q,v) in top for s in (1,-1)]
    steep = lambda n,lo,hi: np.clip((n[:,2]-lo)/(hi-lo),0,1)
    hip = S(912,0)[0]
    return dict(
        side=projection(VIEWS["side"],"side",standing(),lambda v,n,r: 1-.85*steep(n,.72,.86)*((v[:,2]>1.7)&(v[:,0]<S(330,0)[0])),mirror=True,reach=(30,20,14,8),grazing=lambda v,n,r: .12+.40*np.clip((.13-v[:,2])/.04,0,1)*np.clip((n[:,2]-.2)/.3,0,1),
                        through=lambda v,n,r:.68*((v[:,2]<1.36)&(v[:,2]>.0))),
        face=projection(VIEWS["front"],"front",bilateral(836.,face),lambda v,n,r:(v[:,0]>S(150,0)[0])&(v[:,2]>2.62)&(n[:,0]>.45)&(np.hypot(v[:,0]-S(111,0)[0],v[:,2]-S(0,118)[1])>.036),.80,False),
        front=projection(VIEWS["front"],"front",bilateral(836.,face+front),lambda v,n,r:(v[:,0]<S(268,0)[0])&(v[:,2]<2.62)&(n[:,2]<.55),.86,reach=(26,18,12,8)),
        back=projection(VIEWS["back"],"back",[([x,s*y,z],(836+(q-836)*s,w)) for (x,y,z),(q,w) in back for s in (1,-1)],lambda v,n,r:(v[:,2]<1.5)&(v[:,0]<hip+.3),.86,False),
        top=projection(VIEWS["top"],"top",top,lambda v,n,r:((v[:,2]>1.62)&(np.abs(v[:,1])<np.interp(v[:,0],[S(640,0)[0],S(540,0)[0],S(400,0)[0]],[.40,.20,.11]))&(v[:,0]<S(338,0)[0])|(v[:,0]>S(338,0)[0])&(v[:,2]>2.6)&(np.abs(v[:,1])<np.interp(v[:,0],[S(300,0)[0],S(170,0)[0],S(140,0)[0]],[.066,.052,.2]))&(np.hypot(v[:,0]-S(111,0)[0],v[:,2]-S(0,118)[1])>.031))*steep(n,.60,.76),1.25,reach=(30,20,14,8)))


def tiles(j):
    import cv2
    import numpy as np
    from dinos.common.projection import tiled_skin
    from .sculpt import D
    from .parts import furred
    root = Path(__file__).resolve().parents[3]
    # scales of the bare shank, mirrored into a tile, for the sides of toes and fingers that no sheet shows
    p = j.out/"tile_scales.png"
    a = cv2.imread(str(root/"References/dinos/gallimimus/hr/ga_shank.png"))[1010:1150,1470:1590]
    cv2.imwrite(str(p),np.vstack([np.hstack([a,a[:,::-1]]),np.hstack([a[::-1],a[::-1,::-1]])]))
    down = tiled_skin(j,"../../textures/gallimimus_skin_flank.png",.42)
    bare = tiled_skin(j,"../../../"+p.relative_to(root).as_posix(),.20)

    def mix(q,n):
        px,py = D.pixels(q)
        f = furred(px,py,np.abs(q[:,1]))
        a,b = down(q,n),bare(q,n)
        return tuple((x.T*f+y.T*(1-f)).T for x,y in zip(a,b))
    return mix


CLOSE = {
    "head":((90,0),(1.99,0,2.76),1.02),"head34":((42,4),(1.99,0,2.74),1.0),"headfront":((3,2),(2.0,0,2.74),.72),"eye":((62,3),(1.883,.13,2.812),.30),
    "crown":((90,80),(1.95,0,2.8),.9),"neck":((80,4),(1.70,0,2.25),1.25),"foot":((60,14),(.13,.22,.12),.75),"hand":((70,4),(1.05,.41,.93),.66),
    "flank":((88,3),(.5,0,1.9),1.9),"chest":((35,-4),(1.3,0,1.75),1.7),"back":((150,28),(-.5,0,2.),2.6),"hips":((165,5),(-.1,0,1.5),2.0)}
