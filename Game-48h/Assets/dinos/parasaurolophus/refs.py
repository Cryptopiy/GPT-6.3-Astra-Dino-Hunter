"""Projection planes and high-resolution sources. All coordinates in original images."""
SHARP = "parasaurolophus_skin.png"
HIRES = {
    "para_eye": ("side.png", (22,195,288,345), "the long golden olive cheek and eye of this exact adult Parasaurolophus, the tip of the duck bill on the left, orange base of its crest above the eye", ", a moist nostril, a tiny jet black pupil inside the amber eye and subtle horn texture at the lip line"),
    "para_crest": ("side.png", (88,76,487,300), "the entire long backward swept, orange-flecked tubular crest of this exact adult Parasaurolophus in profile, dark transverse bands, curved olive underside"),
    "para_neck": ("side.png", (196,218,497,516), "folded olive and cream skin of the curved neck of a living Parasaurolophus, first orange beads at the top of the neck"),
    "para_flank": ("side.png", (370,193,947,548), "olive flank and cream spot pattern of this same adult Parasaurolophus, small rounded orange scutes tracing the top of the back"),
    "para_hip": ("side.png", (642,198,1162,553), "the powerful patterned hip, thigh and tail base of the living Parasaurolophus"),
    "para_tail": ("side.png", (1075,231,1650,525), "a long pointed tapering tail of the same living Parasaurolophus reaching to the right"),
    "para_frontfeet": ("side.png", (299,463,557,836), "two forelegs of a living Parasaurolophus in left profile, ending in narrow hoofed mittens with small blunt toenails"),
    "para_rearfeet": ("side.png", (659,495,1024,840), "two muscular hind legs of the living Parasaurolophus in profile, including strong three-toed feet and blunt hoof-like nails"),
    "para_face": ("front.png", (723,19,948,300), "the face of this adult Parasaurolophus in front view, with a pair of amber eyes and dark nostrils, orange crest"),
    "para_top": ("top.png", (431,368,1174,779), "the cream patterns, orange ridge and shoulders of this olive Parasaurolophus seen straight down from above"),
    "para_calf": ("juvenile_side.png", (92,184,464,448), "the head of this young Parasaurolophus facing left. Large amber eye, very short crest, no long adult tube. Short small duckbill with smooth closed lips")
}
# The side sheet is the metric drawing. Front and back show the same living
# animal with its neck held higher, so poses are aligned separately for the head.
VIEWS = {
    "side": ("side", .00540, (820.,818.)),
    "top": ("top", .00444, (1004.,575.)),
    "front": ("front", .00416, (834.,907.)),
    "back": ("back", .00342, (1022.,1107.))
}

# Eye pixels are replaced by the two independently rigged spheres.
ERASE = {"side":[(176,235,11,8),(63,299,7,8)],"front":[(795,155,8,11),(875,155,8,11),(819,224,5,11),(850,224,5,11)],
         "juvenile_side":[(253,304,20,19),(134,367,9,10)]}


def SOURCES():
    import numpy as np
    from .sculpt import D,P,EYE
    from dinos.common.projection import projection, profile, bilateral
    # The reference animal is halfway through a right hind step. Register the
    # neutral legs to the visible left limbs independently of the adjacent trunk.
    still = profile(D,[
        (37,322),(63,299),(48,317),(67,321),(89,312),(110,308),(146,297),(136,275),
        (176,235),(191,234),(169,225),(149,233),(196,255),(210,274),(190,308),
        (229,236),(247,250),(248,290),(198,204),(219,187),(243,216),(255,169),
        (267,228),(281,252),(320,144),(340,163),(378,142),(414,163),(445,168),
        (312,360),(336,332),(379,334),(387,391),(484,280),(505,330),(470,444),
        (545,500),(567,361),(578,245),(666,277),(678,413),(631,510),(680,549),
        (797,268),(753,377),(772,474),(879,349),(927,356),(991,386),(1089,316),
        (1254,384),(1467,432),(1614,447),(440,486,(435,484)),(444,542,(423,542)),
        (464,613,(425,613)),(420,608,(390,608)),(487,598,(459,598)),
        (445,675,(392,675)),(437,721,(371,722)),(436,773,(354,773)),
        (390,810,(307,810)),(425,802,(337,802)),(459,805,(378,805)),
        (799,526,(833,530)),(831,578,(887,588)),(872,625,(934,625)),
        (887,694,(978,693)),(868,753,(983,753)),(787,808,(912,808)),
        (818,801,(940,801)),(849,804,(967,804)),(896,808,(1018,808))])
    face = bilateral(835.,[
        (EYE,(875,155)),(P(63,299,.133),(850,224)),(P(42,330,.106),(852,259)),
        (P(68,342,.061),(845,274)),(P(174,217,.243),(872,135)),
        (P(175,281,.306),(892,227)),(P(303,136,.029),(840,23)),
        (P(211,184,.088),(854,98)),(P(259,199,.09),(855,115))])
    front = bilateral(835.,[
        (P(389,813,.153),(866,901)),(P(405,811,.286),(890,902)),
        (P(431,740,.229),(882,814)),(P(465,610,.281),(892,673)),
        (P(430,525,.337),(918,569)),(P(848,734,.661),(1006,754)),
        (P(792,807,.657),(1025,861)),(P(798,799,.492),(987,848)),
        (P(830,803,.793),(1051,853)),(P(650,470,.777),(1026,446))])
    back = bilateral(1022.,[
        (P(851,810,.651),(880,1090)),(P(876,680,.646),(881,893)),
        (P(809,549,.541),(869,713)),(P(441,810,.218),(963,1040)),
        (P(815,429,.82),(817,613)),(P(864,329,.614),(873,417)),
        (P(1625,451,.018),(1017,697))])
    top_pairs = [
        (P(72,310,-.14),(96,613)),(P(170,294,-.29),(201,641)),
        (P(259,166,-.089),(319,596)),(P(441,161,-.059),(540,585)),
        (P(479,392,-.606),(594,715)),(P(648,435,-.77),(795,755)),
        (P(821,407,-.806),(1004,754)),(P(1002,398,-.394),(1226,664)),
        (P(1321,404,-.172),(1616,614)),(P(1632,451,-.01),(1992,576))]
    # The positive Y flank is lower on this dorsal sheet.
    top = [([x,-y*s,z],(u,575+(v-575)*s)) for (x,y,z),(u,v) in top_pairs for s in (-1,1)]
    is_face = lambda v: ((v[:,0]>3.015)&(v[:,2]>2.5)) | ((v[:,0]>1.925)&(v[:,2]>3.345))
    return dict(
        side=projection(VIEWS["side"],"side",still,lambda v,n,r: np.ones(len(r)),mirror=True,
            reach=(19,15,9,5),through=lambda v,n,r:.68*(v[:,2]<1.46)),
        muzzle=projection(("front",.00425,(835,902.)),"front",face,lambda v,n,r:is_face(v), .93,False),
        front=projection(VIEWS["front"],"front",front,lambda v,n,r:(~is_face(v))&(v[:,2]<2.38),.89),
        back=projection(VIEWS["back"],"back",back,lambda v,n,r:(v[:,0]<.69)&(v[:,2]<2.7),.71),
        top=projection(VIEWS["top"],"top",top,lambda v,n,r:(v[:,2]>1.25)&((v[:,0]<2.72)|(v[:,2]>3.25)),.92))


def tiles(j):
    from dinos.common.projection import tiled_skin
    return tiled_skin(j,SHARP,1.11)


CLOSE = {
    "head":((90,0),(3.10,0,3.10),2.65),"head34":((42,2),(3.07,0,3.12),2.58),
    "headfront":((4,3),(3.3,0,3.10),2.15),"eye":((68,3),(3.465,.235,3.147),.60),
    "foot":((53,6),(-.21,.633,.20),1.16),"neck":((85,6),(2.56,.25,2.4),1.6),
    "flank":((79,1),(.98,.75,2.4),1.9),"back":((142,19),(-.5,0,2.35),5.7)}
