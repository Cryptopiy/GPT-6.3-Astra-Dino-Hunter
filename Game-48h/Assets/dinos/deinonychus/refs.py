"""Adult Deinonychus. Original sheet coordinates and near-camera feather detail."""
SHARP = "deinonychus_skin.png"
ENLARGEMENT = (
    "Restore this exact crop as a sharp natural history photograph at 2048 by 1152, horizontal 16:9. The first "
    "reference is a blurred enlargement of {what}. This is a living Deinonychus with a narrow reptilian muzzle, "
    "dark chocolate and buff barred plumage and a charcoal crest. Keep the position, scale and orientation of "
    "every part pixel aligned to the FIRST image, the same flat diffuse light and precisely the same brightness, "
    "colours and markings. Sharpen the detail according to the actual material. On plumage show the subtle "
    "shafts, split vane tips, barbs and soft overlapping edges in their original directions, on exposed skin show "
    "minute scales, pebbled lips and wrinkles, on claws show fine keratin striations{extra}. The SECOND image "
    "only illustrates how sharp the detail should be. Do not copy its contents or change the composition. "
    "Keep all grey areas plain grey. No change of distance, cropping or pose, no additional elements, shadows, "
    "background objects, text or borders.")
HIRES = {
    "de_eye": ("side.png", (99,180,254,286), "the amber eye under a rust eyebrow and grey scales in profile", ", a moist cornea over a black pupil and individual scales on both eyelids"),
    "de_snout": ("side.png", (23,190,256,316), "the closed scaly snout of a Deinonychus, nostril and buff throat, facing left in profile"),
    "de_mantle": ("side.png", (175,157,480,455), "the crest, neck and cream breast, with short dark feathers flowing back from the crown"),
    "de_wing": ("side.png", (366,277,784,577), "a folded wing covered in small striped brown and buff flight feathers ending in long pointed primaries at lower right"),
    "de_tail": ("side.png", (685,246,1227,490), "the striped feathered tail base, upper hip and pale belly"),
    "de_rectrix": ("side.png", (1150,236,1656,421), "the distal half of a long tail, with buff and dark barred feathers pointing to the right"),
    "de_talon": ("side.png", (317,627,542,797), "a left-facing scaled foot with an elevated dark sickle claw and two grounded toes on a grey background"),
    "de_face": ("front.png", (719,14,950,237), "a small triangular reptilian face looking directly at the camera from under two orange eyebrows"),
    "de_chest": ("front.png", (606,215,1068,625), "the front of the cream chest of a feathered dinosaur with both wings tucked against its sides"),
    "de_dorsal": ("top.png", (272,295,876,644), "the dark striped shoulders, folded wings and back from directly above")
}
VIEWS = {
    "side": ("side", .002108, (595.,783.)),
    "top": ("top", .002139, (597.,469.)),
    "front": ("front", .00147, (836.,913.)),
    "back": ("back", .00147, (836.,912.))
}
ERASE = {"side":[(164,234,15,12),(55,268,8,7)], "front":[(787,119,10,12),(885,119,10,12)]}



def standing(D):
    from dinos.common.projection import profile
    # The left stance foot has been brought back 134 pixels. Keep folds in
    # joint space so that the raised claw never acquires the grey background.
    return profile(D,[
        (34,286),(48,297),(55,268),(87,251),(106,273),(109,228),
        (126,279),(140,227),(148,244),(163,234),(180,228),(183,252),
        (211,263),(179,209),(217,200),(255,237),(213,293),
        (228,319),(278,362),(304,393),(288,434),(322,462),(342,344),
        (379,471),(399,399),(426,438),(442,354),(500,376),(525,432),
        (551,454),(543,329),(613,381),(604,473),(656,341),(719,377),
        (798,358),(815,408),(934,380),(990,340),(1139,334),(1312,306),
        (1379,336),(1549,320),(1591,334),
        (490,491,(440,505)),(531,530,(479,517)),(590,568,(501,553)),
        (636,605,(522,599)),(658,638,(518,641)),(640,672,(502,667)),
        (562,694,(444,687)),(537,686,(422,680)),(518,710,(399,709)),
        (564,719,(444,718)),(599,733,(471,730)),(617,757,(483,755)),
        (593,768,(456,770)),(463,781,(327,779)),(506,774,(373,766)),
        (542,777,(410,771)),(574,779,(444,776))])


def SOURCES():
    import numpy as np
    from .sculpt import D,P,EYE
    from dinos.common.projection import projection,bilateral
    face = bilateral(836.,[
        (EYE,(885,119)),(P(54,269,.026),(850,183)),(P(33,291,.013),(845,201)),
        (P(55,304,.014),(844,211)),(P(182,213,.091),(917,97)),
        (P(212,261,.108),(917,162)),(P(102,234,.043),(869,140)),
        (P(193,196,.066),(883,62)),(P(225,271,.087),(909,190))])
    front = bilateral(836.,[
        (P(302,408,.091),(900,354)),(P(366,417,.137),(924,391)),
        (P(420,377,.213),(969,312)),(P(402,447,.46),(1032,442)),
        (P(452,451,.523),(1029,470)),(P(493,458,.564),(1022,484)),
        (P(421,488,.106),(903,542)),(P(514,508,.142),(932,581)),
        (P(656,635,.148),(939,714)),(P(592,766,.15),(937,892)),
        (P(538,683,.094),(902,767)),(P(505,774,.212),(984,899))])
    back = bilateral(836.,[
        (P(626,382,.169),(716,302)),(P(530,407,.248),(674,411)),
        (P(677,508,.202),(706,576)),(P(660,638,.149),(729,698)),
        (P(607,748,.156),(720,857)),(P(596,773,.144),(730,903)),
        (P(504,393,.358),(655,378)),(P(519,472,.55),(645,478)),(P(760,371,.121),(768,365))])
    dorsum = [(P(s,z,y),(41+(s-31)*.985,469+dy)) for s,z,y,dy in [
        (36,268,.022,10),(76,244,.029,17),(152,213,.071,43),
        (249,225,.102,59),(325,382,.11,68),(395,354,.188,116),
        (460,377,.314,127),(505,393,.357,137),(436,424,.435,144),
        (404,447,.46,116),(511,465,.55,141),(607,308,.121,68),
        (721,360,.137,79),(825,342,.082,43),(980,344,.073,42),
        (1141,333,.068,41),(1335,307,.061,31),(1536,324,.031,20),
        (1594,332,.005,7)]]
    top = [([x,-s*y,z],(u,469+(v-469)*s)) for (x,y,z),(u,v) in dorsum for s in (-1,1)]
    return dict(
        side=projection(VIEWS["side"],"side",standing(D),lambda v,n,r: np.ones(len(r)),mirror=True,
            reach=(29,18,11,6),through=lambda v,n,r:.68*(v[:,2]<.36)),
        face=projection(("front",.00147,(836,913)),"front",face,lambda v,n,r:v[:,0]>.748,.84,False),
        front=projection(VIEWS["front"],"front",front,lambda v,n,r:(v[:,0]<.727)&(v[:,2]<1.08),.94),
        back=projection(VIEWS["back"],"back",back,lambda v,n,r:(v[:,0]<.3)&(v[:,2]<1.),.86),
        top=projection(VIEWS["top"],"top",top,lambda v,n,r:(v[:,2]>.69)&((v[:,0]<.718)|(v[:,2]>1.09)),1.12))


def tiles(j):
    from dinos.common.projection import tiled_skin
    return tiled_skin(j,SHARP,.222)


CLOSE = {
    "head":((90,0),(.892,0,1.119),.639),"head34":((42,2),(.898,0,1.116),.673),
    "headfront":((4,3),(.937,0,1.116),.47),"eye":((53,3),(.91,.061,1.154),.255),
    "foot":((53,6),(.094,.151,.117),.491),"neck":((85,6),(.615,.095,.883),.615),
    "hand":((61,4),(.285,.261,.741),.519),
    "flank":((79,1),(.144,.185,.739),.74),"back":((142,19),(-.38,0,.81),2.3)}
