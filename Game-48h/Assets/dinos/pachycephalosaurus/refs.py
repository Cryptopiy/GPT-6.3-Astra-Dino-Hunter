"""Views of the same crested male and the lower-domed female.
The drawings are measured from the unmodified Astra sheets.
"""
SHARP = "pachycephalosaurus_skin.png"
HIRES = {
    "pc_eye": ("side.png", (111,163,275,268), "an adult Pachycephalosaurus in side view, small amber eye and the rounded knobs above the temple", ", crisp soft rings of scales around the eye, the hazel iris around a small black pupil and a corneal glint"),
    "pc_bill": ("side.png", (47,208,225,314), "the closed short beak of a Pachycephalosaurus looking to the left, single nostril, pale scaly jaw and rounded scales along the top of the snout"),
    "pc_dome": ("side.png", (112,102,320,215), "the smooth ochre bone dome on the head of a Pachycephalosaurus, with small round bony knobs in a row at its base", ", keep the smooth dome finely scratched, not scaly"),
    "pc_neck": ("side.png", (186,173,452,437), "the neck and nape of a Pachycephalosaurus with a narrow rust red stripe, dull ear and soft throat folds"),
    "pc_flank": ("side.png", (333,222,751,524), "a Pachycephalosaurus shoulder and flank. Lichen grey-green scales, buff spots and broken dark umber saddles"),
    "pc_hip": ("side.png", (630,222,1029,534), "the muscular thigh and tail base of a Pachycephalosaurus. Patches of brown and lichen, with a few round raised scales"),
    "pc_hand": ("side.png", (370,381,499,622), "the two short forearms and dangling hands of a bipedal Pachycephalosaurus"),
    "pc_foot": ("side.png", (671,626,837,839), "the near hind ankle, three thick toes, small rear spur, and blunt brown nails of a Pachycephalosaurus"),
    "pc_face": ("front.png", (891,25,1152,321), "Pachycephalosaurus face seen head-on, small dark beak, two nostrils, small eyes and bony cap", ", leave the dome smooth with some old scratches, keep exactly the positions of both pupils"),
    "pc_crown": ("top.png", (37,363,328,566), "the crown of a Pachycephalosaurus looking left seen from above", ", preserve the shape of the bare smooth ivory and ochre dome, including fine scratches"),
    "pc_back": ("top.png", (323,277,978,668), "the top of the broad mottled back of a Pachycephalosaurus, with scattered round bumps and pale scales along the centre"),
    "pc_female": ("female_side.png", (49,179,428,413), "profile of a female Pachycephalosaurus with a low shallow dome and small knobs over a hazel eye, facing left")
}

VIEWS = {
    "side": ("side", .002834, (709.,830.)),
    "top": ("top", .002828, (700.,469.)),
    "front": ("front", .00188, (1022.,1117.)),
    "back": ("back", .00237, (835.,901.)),
    "female_side": ("side", .002254, (872.,1017.))
}
ERASE = {"female_side":[(220,280,15,14),(87,326,8,7)], "side":[(183,223,13,12),(75,263,7,5)], "front":[(964,192,15,12),(1083,192,15,12),(1000,236,10,14),(1047,236,10,14)]}


def standing(D):
    from dinos.common.projection import profile
    # In the source the near foot is 93 px behind the hip.
    return profile(D,[
        (53,281),(64,290),(73,262),(78,249),(86,301),(106,286),(108,223),
        (128,219),(136,275),(159,269),(161,207),(174,194),(183,223),(188,263),
        (201,194),(215,194),(242,193),(274,188),(294,167),(227,115),
        (164,150),(139,190),(244,235),(229,283),(254,266),(204,301),
        (302,250),(268,367),(303,383),(337,283),(361,396),(394,291),
        (394,377),(416,419),(466,487),(443,549),(440,588),(425,598),(455,605),
        (483,261),(546,336),(527,449),(557,514),(612,334),(602,437),
        (658,229),(710,277),(770,271),(812,280),(850,300),(945,375),
        (1012,326),(1152,335),(1280,326),(1410,329),(1536,333),(1636,331),
        (669,361,(684,361)),(761,348,(787,348)),(795,390,(832,390)),
        (702,397,(747,397)),(650,458,(707,458)),(615,485,(671,477)),
        (648,507,(716,505)),(692,489,(758,489)),(680,540,(738,539)),
        (680,579,(735,579)),(717,607,(774,607)),(739,664,(798,664)),
        (734,692,(797,692)),(712,751,(795,751)),(701,785,(792,784)),
        (738,778,(819,779)),(589,824,(684,824)),(628,810,(720,810)),
        (663,810,(759,810)),(715,804,(803,804))])


def SOURCES():
    import numpy as np
    from .sculpt import D,P,EYE
    from dinos.common.projection import projection,bilateral
    face = bilateral(1022.,[
        (EYE,(1084,192)),(P(75,263,.074),(1047,236)),(P(57,283,.032),(1039,272)),
        (P(105,304,.064),(1057,292)),(P(222,115,.012),(1028,30)),
        (P(199,194,.194),(1119,148)),(P(183,167,.134),(1083,92)),
        (P(274,184,.178),(1127,136)),(P(151,212,.143),(1090,157)),
        (P(161,269,.124),(1092,269)),(P(134,219,.098),(1079,195))])
    front = bilateral(1022.,[
        (P(418,419,.289),(1132,534)),(P(466,487,.248),(1145,619)),
        (P(441,566,.208),(1108,721)),(P(443,610,.196),(1098,768)),
        (P(642,461,.41),(1222,609)),(P(707,600,.267),(1158,800)),
        (P(739,664,.272),(1157,910)),(P(590,827,.272),(1166,1114)),
        (P(614,826,.164),(1117,1111)),(P(619,825,.38),(1211,1111))])
    back = bilateral(835.,[
        (P(701,806,.272),(735,880)),(P(745,665,.274),(737,721)),
        (P(695,525,.332),(715,574)),(P(710,407,.496),(662,423)),
        (P(780,334,.452),(668,347)),(P(875,343,.293),(741,359)),
        (P(1636,330,.01),(833,467)),(P(229,115,.021),(826,41))])
    dorsal = [
        (P(54,277,.013),(39,476)),(P(70,254,.053),(61,495)),
        (P(113,225,.089),(100,505)),(P(159,202,.13),(146,519)),
        (P(221,116,.022),(205,479)),(P(242,193,.199),(223,537)),
        (P(287,170,.075),(274,497)),(P(334,307,.112),(329,508)),
        (P(415,403,.285),(409,573)),(P(556,340,.399),(551,610)),
        (P(651,345,.436),(645,623)),(P(776,358,.473),(775,638)),
        (P(863,330,.297),(855,572)),(P(1005,339,.163),(998,524)),
        (P(1308,340,.06),(1301,490)),(P(1637,332,.006),(1634,472))]
    top = [([x,s*y,z],(u,469+(v-469)*s)) for (x,y,z),(u,v) in dorsal for s in (-1,1)]
    return dict(
        side=projection(VIEWS["side"],"side",standing(D),lambda v,n,r: np.ones(len(r)),mirror=True,
            reach=(29,18,11,6),through=lambda v,n,r:.68*(v[:,2]<.91)),
        face=projection(VIEWS["front"],"front",face,lambda v,n,r:v[:,0]>1.133,.83,False),
        front=projection(VIEWS["front"],"front",front,lambda v,n,r:(v[:,0]<1.05)&(v[:,2]<1.28),.87),
        back=projection(VIEWS["back"],"back",back,lambda v,n,r:(v[:,0]<.35)&(v[:,2]<1.65),.84),
        top=projection(VIEWS["top"],"top",top,lambda v,n,r:(v[:,2]>.93)&((v[:,0]<1.25)|(v[:,2]>1.64)),.95))


def tiles(j):
    from dinos.common.projection import tiled_skin
    return tiled_skin(j,SHARP,.42)


CLOSE = {
    "head":((90,0),(1.49,0,1.753),.994),"head34":((41,3),(1.49,0,1.757),1.01),
    "headfront":((4,3),(1.52,0,1.76),.89),"eye":((57,4),(1.497,.162,1.718),.344),
    "foot":((53,6),(.119,.272,.144),.624),"neck":((85,6),(1.137,.134,1.547),.789),
    "hand":((61,4),(.746,.209,.748),.53),
    "flank":((79,1),(.393,.369,1.276),1.12),"back":((142,19),(-.49,0,1.44),3.22)}
