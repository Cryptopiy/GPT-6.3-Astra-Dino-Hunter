"""Neutral stance midway through stride, forefeet almost in single file.
Manual landmarks refer to side.png. Body drive, finger flexion and hyoid
motion are solved at runtime by DinoCreature.
"""
import numpy as np
from dinokit.rig import smooth01 as S
from dinokit.sdf import evaluate
from dinos.common.rigger import Rig
from .sculpt import D,P,EYE,EYE_AXIS,EYE_R,LIP,F_PAD,H_PAD

HIP,KNEE,ANKLE,BALL,TOE,TIP = P(822,350,.442),P(767,535,.591),P(896,691,.657),P(860,791,.657),P(829,799,.657),P(790,812,.657)
SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER = P(495,336,.343),P(413,471,.438),P(472,611,.285),P(434,744,.224),P(425,791,.224),P(393,811,.224)
SPINE = [P(x,z) for x,z in [(822,327),(766,314),(704,309),(641,309),(579,316),(524,333),(467,355)]]
NECK = [P(x,z) for x,z in [(421,377),(367,382),(317,348),(288,305),(262,277),(230,259)]]
TAIL = [P(x,z) for x,z in [(882,337),(945,349),(1004,360),(1064,371),(1123,380),
                           (1190,391),(1266,404),(1347,411),(1428,419),(1504,427),(1580,439),(1632,451)]]
ARMS = [SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER]
LEGS = [HIP,KNEE,ANKLE,BALL,TOE,TIP]
DIGITS = [
    [(P(420,801,.199),P(394,813,.167)),(P(420,801,.251),P(399,813,.294))],
    [(P(844,794,.57),P(803,811,.512)),(P(837,794,.652),P(789,811,.655)),(P(844,794,.74),P(811,811,.797))]]

R = Rig(spine=SPINE,neck=NECK,tail=TAIL,jaw=[P(213,288),P(67,335)],snout=P(39,320),
        eye=EYE,axis=EYE_AXIS,radius=EYE_R,fore=ARMS,hind=LEGS,digits=DIGITS,
        throat=("neck_05",P(320,421),P(246,350),(.25,.35,.17),.66),
        chest=("spine_05",P(541,510),P(428,492),(.436,.69,.32),.58),
        belly=("spine_02",P(689,536),P(575,537),(.57,.71,.34),.75),
        helpers=dict(triceps=("humerus",P(480,487,.509),P(481,573,.407),(.13,.21,.23)),
                     deltoid=("scapula",P(435,412,.565),P(418,499,.544),(.21,.21,.3)),
                     thigh=("thigh",P(764,362,.721),P(757,492,.758),(.35,.25,.42)),
                     ham=("thigh",P(877,391,.598),P(842,513,.636),(.25,.28,.35)),
                     calf=("shin",P(866,566,.696),P(888,644,.672),(.17,.21,.283))))
BONES = R.bones


def skull(tr,v):
    px,py = D.pixels(v)
    # Lock the overhanging bony tube to the skull through a deep look-back.
    head = np.maximum(S((274-px)/57), S((239-py)/34)*S((481-px)/25))
    crest = (px<470)&(py<215)&(px>212)
    head[crest] = 1.
    z = np.interp(px,*np.array(LIP).T)
    # Only the beak is rigid. Fall off before the enclosed back wall, or
    # a paper-thin cheek is stretched the entire height of the opening.
    uv = np.clip((px-105.)/42.,0,1)
    w = 1.55 + 12*uv**2
    lower = S((py-z+w)/(2*w))
    return head, lower*S((186-px)/83)


def limb(tr,k,q,body):
    x,y,z = q.T
    d = evaluate(tr.limbs[k],q)
    for muscle,_ in tr.groups[k]:
        d = np.minimum(d,evaluate(muscle,q))
    ax = S((np.minimum(.45,body)-d+.074)/(.24+.08*k))
    if k==1:
        extent = (x>-.846)&(x<.829)
        g = S((2.771-z)/.82)
    else:
        extent = (x>1.41)&(x<2.82)
        g = S((2.504-z)/.75)
    return extent*np.maximum(g*ax,S((1.21-z)/.24))


def weights(tr,sk,v):
    return R.paint(tr,sk,v,skull,limb)


relax = R.relax
