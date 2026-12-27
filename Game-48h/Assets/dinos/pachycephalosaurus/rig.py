"""Standing neutral pose and skinning masks, including five curled fingers.
The acetabula remain high. The ankle is a long way behind the knee and the
profile captures its returning lever arm all the way to the toe joints.
"""
import numpy as np
from dinokit.rig import smooth01 as S
from dinokit.sdf import evaluate
from dinos.common.rigger import Rig, SIDES
from .sculpt import D,P,EYE,EYE_AXIS,EYE_R,LIP,F_PAD,H_PAD

HIP,KNEE,ANKLE,BALL,TOE,TIP = P(709,301,.272),P(648,507,.268),P(745,664,.27),P(703,782,.272),P(663,805,.272),P(590,827,.272)
SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER = P(491,321,.222),P(416,419,.257),P(466,487,.248),P(443,549,.209),P(441,573,.207),P(443,612,.196)
SPINE = [P(x,z) for x,z in [(709,316),(659,312),(606,312),(553,317),(502,324),(456,332),(411,339)]]
NECK = [P(x,z) for x,z in [(382,337),(354,324),(328,303),(307,275),(289,243),(264,221)]]
TAIL = [P(x,z) for x,z in [(760,310),(819,312),(874,317),(929,323),(986,329),
                            (1048,334),(1112,336),(1179,337),(1250,339),(1321,339),
                            (1396,337),(1474,334),(1553,332),(1638,332)]]
ARMS = [SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER]
LEGS = [HIP,KNEE,ANKLE,BALL,TOE,TIP]
DIGITS = [
    [(P(441+dx*.79,569,.208+dy),P(444+dx*1.25,z,.191+dy))
      for dx,dy,z in ((-14,-.024,599),(-9,.004,607),(-1,.024,615),(9,.013,607),(14,-.015,597))],
    [(P(679,796,.223),P(612,826,.167)),(P(665,799,.272),P(590,827,.272)),(P(681,795,.319),P(620,826,.38))]]

R = Rig(spine=SPINE,neck=NECK,tail=TAIL,jaw=[P(232,252),P(72,297)],snout=P(53,282),
        eye=EYE,axis=EYE_AXIS,radius=EYE_R,fore=ARMS,hind=LEGS,digits=DIGITS,
        throat=("neck_05",P(323,373),P(246,313),(.162,.181,.098),.66),
        chest=("spine_05",P(510,422),P(422,412),(.22,.297,.178),.64),
        belly=("spine_02",P(638,474),P(544,477),(.237,.319,.192),.73),
        helpers=dict(triceps=("humerus",P(421,421,.291),P(464,469,.278),(.085,.061,.092)),
                     deltoid=("scapula",P(448,384,.296),P(421,418,.297),(.126,.096,.112)),
                     thigh=("thigh",P(691,351,.378),P(645,470,.365),(.157,.165,.214)),
                     ham=("thigh",P(799,353,.398),P(701,471,.347),(.16,.131,.205)),
                     calf=("shin",P(686,518,.327),P(724,594,.315),(.107,.088,.141))))
BONES = R.bones


def skull(tr,v):
    px,py = D.pixels(v)
    # The summit and the rear row of knobs stay rigid. Below the angle
    # of the jaw the skin of the throat has to stretch on every head turn.
    head = S((332-px-np.clip(py-207,0,100)*.36)/44.)
    u = np.clip((px-160)/50,0,1)
    w = 1.57 + 10*u*u
    z = np.interp(px,*np.array(LIP).T)
    return head,S((py-z+w)/(2*w))*S((246-px)/57.)


def limb(tr,k,q,body):
    x,y,z = q.T
    d = evaluate(tr.limbs[k],q)
    for muscle,_ in tr.groups[k]:
        d = np.minimum(d,evaluate(muscle,q))
    ax = S((np.minimum(.27,body)-d+.057)/(.115+.082*k))
    px,py = D.pixels(q)
    if k==1:
        return (px>529)*(px<906)*np.maximum(S((py-270)/124.)*ax,S((py-513.)/65.))
    hand = S((py-508.)/49.)*S((body+.012)/.056)*S((68.-np.abs(px-441))/23.)
    return (px>353)*(px<525)*np.maximum(S((py-352.)/86.)*ax,hand)


def weights(tr,sk,v):
    w,meta = R.paint(tr,sk,v,skull,limb)
    px,py = D.pixels(v)
    for s,side in SIDES:
        f = (px>400)&(px<486)&(py>565)&(s*v[:,1]>.11)
        p = v[f]*[1,s,1]
        d = []
        for a,b in DIGITS[0]:
            r = np.subtract(b,a)
            t = np.clip((p-a)@r/(r@r),0,1)[:,None]
            d.append(np.linalg.norm(p-(a+r*t),axis=1))
        d = np.stack(d,axis=1)
        mix = np.exp(-(d-d.min(1,keepdims=True))/.0041)
        g = S((py[f]-565.)/24.)
        mix *= g[:,None]/mix.sum(1,keepdims=True)
        w[f] *= (1-g[:,None])
        for i,col in enumerate(mix.T):
            w[f,sk.idx[f"digit_{i+1}"+side]] += col
        meta["rigid"][f] = g
    return w,meta


relax = R.relax
