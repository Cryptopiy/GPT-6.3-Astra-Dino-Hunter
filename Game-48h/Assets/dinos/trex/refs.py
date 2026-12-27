"""The metric drawing is side.png. All panels use their original pixel coordinates."""
SHARP = "trex_skin.png"
HIRES = {
    "rex_eye": ("side.png", (111,283,281,403), "the amber eye under a rust-red ridged brow on a living Tyrannosaurus rex, facing left in profile", ", a moist reflective cornea and black round pupil visible between scaly eyelids"),
    "rex_lips": ("side.png", (32,325,313,527), "the snout, nostril, pale lower jaw and closed lips of the same Tyrannosaurus rex facing left. All teeth hidden under the lips"),
    "rex_neck": ("side.png", (232,249,563,564), "the thick folded neck of a living Tyrannosaurus, with dark stripes, buff flecks and a cream throat"),
    "rex_flank": ("side.png", (407,264,928,651), "the striped flank, cream belly and tiny two-fingered arms of the same living Tyrannosaurus rex"),
    "rex_hip": ("side.png", (745,274,1152,677), "the very muscular hip, thigh and tail base of the same living striped Tyrannosaurus rex"),
    "rex_tail": ("side.png", (1012,262,1563,570), "a thick striped saurian tail tapering to the right"),
    "rex_fingers": ("side.png", (438,484,582,654), "two short arms curled in towards the body of this same adult Tyrannosaurus in profile, two fingers on each hand tipped with dark curved claws"),
    "rex_foot": ("side.png", (813,640,1053,922), "the muscular lower leg, foot and black curved claws of this same living Tyrannosaurus rex, facing left"),
    "rex_face": ("front.png", (688,15,984,309), "the short broad face of this adult Tyrannosaurus rex directly facing the camera, with amber eyes, red eyebrows, closed lips and a pale jaw"),
    "rex_top": ("top.png", (286,250,993,686), "the striped back, shoulders and tail root of this adult Tyrannosaurus rex seen from above"),
    "rex_old": ("old_side.png", (22,191,300,439), "the scarred face and powerful neck of this dark old Tyrannosaurus rex facing left. Dark ochre brow ridge, very pale lower jaw and subdued stripes, lips closed")
}
VIEWS = {
    "side": ("side", .00642, (870.,909.)),
    "top": ("top", .00779, (704.,470.)),
    "front": ("front", .00463, (836.,910.)),
    "back": ("back", .00467, (836.,899.))
}

# Erase the source eyes and nostrils, which have physical geometry on the model.
ERASE = {"side":[(209,349,12,10),(84,408,8,11)],
         "old_side":[(169,285,11,9),(64,328,8,10)],
         "front":[(781,116,10,9),(891,116,10,9),(813,188,7,10),(859,188,7,10)]}


def standing(D):
    from dinos.common.projection import profile
    # The near shin is behind the foot in the walking reference. Pull the
    # skin under the hip to match the symmetrical mid-stance drawing.
    return profile(D,[
        (53,455),(73,391),(75,462),(91,474),(112,461),(127,451),(153,468),
        (164,447),(198,427),(228,417),(281,407),(178,475),(195,505),(262,473),
        (107,403),(122,367),(158,346),(189,326),(208,349),(227,333),(250,314),
        (263,291),(291,351),(316,409),(323,472),(345,304),(379,428),(401,486),
        (456,316),(508,330),(486,465),(515,512),(551,551),(523,598),(511,625),
        (529,623),(531,644),(626,294),(679,350),(646,518),(709,539),(686,600),
        (760,319),(848,316),(941,399),(1002,352),(1098,404),(1214,413),
        (1379,437),(1557,416),(1693,410),(1906,439),(2004,469),
        (781,427,(812,427)),(786,508,(834,507)),(792,558,(862,572)),
        (811,605,(900,623)),(868,634,(960,642)),(869,710,(979,711)),
        (889,752,(989,755)),(870,815,(990,815)),(812,854,(943,854)),
        (698,905,(843,903)),(759,887,(907,887)),(814,887,(969,891)),
        (859,896,(991,896)),(919,852,(1035,853))])


def SOURCES():
    import numpy as np
    from .sculpt import D,P,EYE
    from dinos.common.projection import projection,bilateral
    face = bilateral(836.,[
        (EYE,(891,116)),(P(82,404,.192),(859,188)),(P(58,461,.146),(893,252)),
        (P(98,507,.081),(852,294)),(P(222,306,.392),(911,67)),
        (P(276,381,.59),(943,172)),(P(173,335,.20),(868,98)),
        (P(281,411,.52),(931,210)),(P(115,370,.19),(858,141))])
    front = bilateral(836.,[
        (P(530,523,.75),(977,434)),(P(525,584,.571),(949,501)),(P(520,636,.47),(923,555)),
        (P(645,449,.947),(1068,355)),(P(755,638,.823),(1037,625)),
        (P(851,759,.72),(1001,733)),(P(698,893,.717),(1017,882)),
        (P(745,885,.385),(935,887)),(P(758,891,1.08),(1101,883)),
        (P(868,844,.916),(1056,837))])
    back = bilateral(836.,[
        (P(844,894,.721),(690,886)),(P(863,752,.641),(697,702)),
        (P(864,608,.70),(699,589)),(P(791,466,1.193),(595,392)),
        (P(874,380,1.092),(619,326)),(P(956,443,.661),(722,387)),
        (P(1993,465,.013),(835,488))])
    dorsal = [
        (P(59,433,.112),(35,494)),(P(87,421,.235),(54,514)),
        (P(148,381,.266),(108,523)),(P(204,327,.274),(151,522)),
        (P(279,335,.46),(216,552)),(P(411,321,.31),(330,520)),
        (P(497,474,.849),(394,602)),(P(632,453,.984),(502,639)),
        (P(820,447,1.211),(687,660)),(P(934,389,.932),(758,634)),
        (P(1040,365,.491),(835,567)),(P(1320,431,.353),(1069,518)),
        (P(1671,416,.163),(1361,492)),(P(2005,469,.018),(1639,471))]
    top = [([x,-s*y,z],(u,470+(v-470)*s)) for (x,y,z),(u,v) in dorsal for s in (-1,1)]
    return dict(
        side=projection(VIEWS["side"],"side",standing(D),lambda v,n,r: np.ones(len(r)),mirror=True,
            reach=(29,18,11,6),through=lambda v,n,r:.68*(v[:,2]<1.96)),
        face=projection(("front",.00468,(836,912.)),"front",face,lambda v,n,r:v[:,0]>3.633,.84,False),
        front=projection(VIEWS["front"],"front",front,lambda v,n,r:(v[:,0]<3.22)&(v[:,2]<2.91),.86),
        back=projection(VIEWS["back"],"back",back,lambda v,n,r:(v[:,0]<.73)&(v[:,2]<3.4),.84),
        top=projection(VIEWS["top"],"top",top,lambda v,n,r:(v[:,2]>1.82)&((v[:,0]<3.67)|(v[:,2]>3.58)),.93))


def tiles(j):
    from dinos.common.projection import tiled_skin
    return tiled_skin(j,SHARP,1.05)


CLOSE = {
    "head":((90,0),(4.36,0,3.27),2.65),"head34":((42,2),(4.32,0,3.25),2.65),
    "headfront":((4,3),(4.52,0,3.31),2.47),"eye":((53,3),(4.241,.317,3.595),.74),
    "foot":((53,6),(.48,.717,.242),1.85),"neck":((85,6),(3.52,.38,3.12),2.1),
    "hand":((61,4),(2.21,.601,2.095),1.26),
    "flank":((79,1),(1.24,.95,3.06),2.57),"back":((142,19),(-.6,0,3.1),7.8)}
