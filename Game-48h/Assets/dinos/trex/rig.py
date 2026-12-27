"""Axial skeleton and skin weights for a large cursorial biped.
Coordinates use the standing profile. The throat belongs to neck_05 and
the converging eyes sit behind the bony ridges of the maxilla.
"""
import numpy as np
from dinokit.rig import smooth01 as S
from dinokit.sdf import evaluate
from dinos.common.rigger import Rig, SIDES
from .sculpt import D,P,EYE,EYE_AXIS,EYE_R,LIP,F_PAD,H_PAD

HIP,KNEE,ANKLE,BALL,TOE,TIP = P(870,321,.636),P(773,555,.722),P(905,740,.721),P(854,867,.711),P(795,882,.711),P(696,907,.711)
SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER = P(557,369,.622),P(492,473,.71),P(550,549,.759),P(525,591,.54),P(521,611,.48),P(526,639,.413)
SPINE = [P(x,z) for x,z in [(870,340),(804,341),(740,343),(676,343),(618,351),(555,362),(492,374)]]
NECK = [P(x,z) for x,z in [(453,381),(416,375),(384,361),(349,349),(313,341),(276,343)]]
TAIL = [P(x,z) for x,z in [(938,354),(1012,365),(1094,378),(1175,388),(1255,396),
                            (1335,403),(1420,410),(1512,414),(1607,415),(1706,412),
                            (1807,418),(1895,434),(1960,452),(2004,468)]]
ARMS = [SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER]
LEGS = [HIP,KNEE,ANKLE,BALL,TOE,TIP]
DIGITS = [
    [(P(513,606,.464),P(517,644,.383)),(P(528,607,.527),P(545,640,.403))],
    [(P(808,875,.546),P(720,903,.342)),(P(795,886,.713),P(695,906,.712)),(P(818,876,.882),P(734,904,1.10))]]

R = Rig(spine=SPINE,neck=NECK,tail=TAIL,jaw=[P(284,401),P(69,479)],snout=P(53,451),
        eye=EYE,axis=EYE_AXIS,radius=EYE_R,fore=ARMS,hind=LEGS,digits=DIGITS,
        throat=("neck_05",P(374,491),P(276,481),(.389,.48,.219),.72),
        chest=("spine_05",P(601,498),P(453,521),(.53,.87,.428),.63),
        belly=("spine_02",P(743,567),P(631,573),(.587,.742,.431),.71),
        helpers=dict(triceps=("humerus",P(523,488,.77),P(549,534,.789),(.146,.122,.219)),
                     deltoid=("scapula",P(504,429,.763),P(503,482,.781),(.191,.18,.27)),
                     thigh=("thigh",P(805,363,.983),P(787,509,.976),(.487,.324,.674)),
                     ham=("thigh",P(918,388,.922),P(849,544,.856),(.328,.382,.461)),
                     calf=("shin",P(871,602,.824),P(888,708,.878),(.252,.227,.294))))
BONES = R.bones


def skull(tr,v):
    px,py = D.pixels(v)
    # The upper and lower oral surfaces must remain rigid right to the last
    # tooth. Blend them progressively into the soft cheek at the hinge.
    head = S((350-px)/62.)
    u = np.clip((px-223)/53,0,1)
    w = 1.83 + 17*u**2
    z = np.interp(px,*np.array(LIP).T)
    return head,S((py-z+w)/(2*w))*S((309-px)/77)


def limb(tr,k,q,body):
    x,y,z = q.T
    d = evaluate(tr.limbs[k],q)
    for muscle,_ in tr.groups[k]:
        d = np.minimum(d,evaluate(muscle,q))
    ax = S((np.minimum(.613,body)-d+.142)/(.284+.172*k))
    if k==1:
        return (x>-1.19)*(x<1.319)*np.maximum(S((3.941-z)/1.34)*ax,S((1.77-z)/.41))
    # A hanging hand has no ground contact. Confine the extra weight to
    # the forelimb itself so it never pulls the adjacent belly forward.
    hand = S((2.169-z)/.19)*S((body+.015)/.107)*S((.296-np.abs(x-2.23))/.095)
    return (x>1.832)*(x<2.82)*np.maximum(S((3.444-z)/.84)*ax,hand)


def weights(tr,sk,v):
    w,meta = R.paint(tr,sk,v,skull,limb)
    px,py = D.pixels(v)
    for s,side in SIDES:
        f = (px>487)&(px<565)&(py>599)&(s*v[:,1]>.22)
        p = v[f]*[1,s,1]
        a = np.linalg.norm(p-P(509,622,.449),axis=1)
        b = np.linalg.norm(p-P(531,622,.504),axis=1)
        g = S((py[f]-601.)/22.)
        d = S(.5+(a-b)*11)
        w[f] *= (1-g[:,None])
        w[f,sk.idx["digit_1"+side]] += g*(1-d)
        w[f,sk.idx["digit_2"+side]] += g*d
        meta["rigid"][f] = g
    return w,meta


relax = R.relax
