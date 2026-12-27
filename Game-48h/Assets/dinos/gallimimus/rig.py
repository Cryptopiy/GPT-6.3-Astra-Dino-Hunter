"""Skeleton and skinning. Seven bones carry the long neck, the thumbless hands hang free of the trunk."""
import numpy as np
from dinokit.rig import smooth01 as S
from dinokit.sdf import evaluate
from dinos.common.rigger import Rig, SIDES
from .sculpt import D,P,EYE,EYE_AXIS,EYE_R,LIP,BIND,ARM,FINGERS

(hx,hz),(kx,kz),(ax,az),(bx,bz) = BIND
HIP,KNEE,ANKLE,BALL,TOE,TIP = P(hx,hz,.205),P(kx,kz,.236),P(ax,az,.184),P(bx,bz,.218),P(868,1071,.224),P(782,1082,.226)
SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER = P(600,366,.215),*[P(*q) for q in ARM[:4]],P(*ARM[5])
SPINE = [P(x,z) for x,z in [(912,390),(842,383),(770,380),(698,382),(628,388),(556,394),(486,402)]]
NECK = [P(x,z) for x,z in [(428,411),(376,388),(341,340),(322,284),(319,227),(313,171),(291,119)]]
TAIL = [P(x,z) for x,z in [(985,398),(1062,394),(1141,389),(1220,384),(1300,379),(1381,375),(1462,371),(1543,369),(1622,367),(1701,367),(1779,367),(1855,370),(1925,373),(1978,375.5)]]
DIGITS = [[(P(*rows[0]),P(*rows[4])) for rows,_ in FINGERS],
          [(P(915,1064,.180),P(840,1084,.082)),(P(905,1062,.224),P(782,1085,.227)),(P(915,1064,.268),P(876,1084,.366))]]

R = Rig(spine=SPINE,neck=NECK,tail=TAIL,jaw=[P(262,127),P(80,143)],snout=P(74,136),
        eye=EYE,axis=EYE_AXIS,radius=EYE_R,fore=[SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER],hind=[HIP,KNEE,ANKLE,BALL,TOE,TIP],digits=DIGITS,
        throat=("neck_06",P(287,205),P(268,160),(.075,.12,.075),.60),
        chest=("spine_05",P(560,510),P(470,480),(.20,.26,.15),.60),
        belly=("spine_02",P(780,540),P(690,540),(.27,.32,.16),.66),
        helpers=dict(triceps=("humerus",P(560,455,.36),P(598,520,.42),(.10,.07,.11)),
                     deltoid=("scapula",P(540,405,.30),P(520,450,.34),(.13,.09,.12)),
                     thigh=("thigh",P(880,400,.38),P(830,540,.38),(.17,.12,.21)),
                     ham=("thigh",P(965,420,.33),P(905,580,.34),(.13,.11,.20)),
                     calf=("shin",P(860,620,.32),P(915,715,.28),(.10,.09,.14))))
BONES = R.bones


def skull(tr,v):
    px,py = D.pixels(v)
    # The rear of the skull turns as one piece, the bare throat stretches behind the angle of the jaw.
    h = S((-(px-300)*.55-(py-135)*.83+15)/34.)*(py<215)
    u = np.clip((px-205)/52,0,1)
    w = 1.1+13*u*u
    z = np.interp(px,*np.array(LIP).T)
    return h,S((py-z+w)/(2*w))*S((272-px)/52.)


def limb(tr,k,q,body):
    y = q[:,1]
    px,py = D.pixels(q)
    d = evaluate(tr.limbs[k],q)
    for muscle,_ in tr.groups[k]:
        d = np.minimum(d,evaluate(muscle,q))
    if k==1:
        lower = S((py-588)/42.)
        thigh = S((py-372)/165.)*S((body-d+.150)/.20)*S((y-.07)/.13)
        return (px>640)*(px<1030)*np.maximum(lower,thigh)
    free = S((py-560)/22.)
    upper = S((py-408)/85.)*S((body-d+.045)/.085)*S((y-.20)/.09)
    return (px>440)*(px<668)*np.maximum(free,upper)


def weights(tr,sk,v):
    w,meta = R.paint(tr,sk,v,skull,limb)
    px,py = D.pixels(v)
    # every finger bends from its own knuckle
    for sign,side in SIDES:
        f = (px>490)&(px<590)&(py>715)&(py<870)&(sign*v[:,1]>.2)
        p = v[f]*[1,sign,1]
        k = S((py[f]-733)/20.)
        d = []
        for rows,_ in FINGERS:
            c = np.array([P(*r) for r in rows])
            a,u = c[:-1],np.diff(c,axis=0)
            t = np.clip(((p[:,None]-a)*u).sum(-1)/(u*u).sum(-1),0,1)
            d.append(np.linalg.norm(p[:,None]-a-t[...,None]*u,axis=2).min(1))
        d = np.stack(d,1)
        g = np.exp(-(d-d.min(1,keepdims=True))/.004)
        g /= g.sum(1,keepdims=True)
        w[f] *= 1-k[:,None]
        for i in range(3):
            w[f,sk.idx[f"digit_{i+1}"+side]] += g[:,i]*k
        meta["rigid"][f] = np.maximum(meta["rigid"][f],k*.85)
    return w,meta


relax = R.relax
