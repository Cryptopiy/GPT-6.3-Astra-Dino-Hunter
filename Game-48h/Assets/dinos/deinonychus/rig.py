"""Rig for the dromaeosaur. Two weight bearing pedal rays. The raised digit
follows the metatarsal joint. The folded wrist is free of the rib cage."""
import numpy as np
from dinokit.rig import smooth01 as S
from dinokit.sdf import evaluate
from dinos.common.rigger import Rig, SIDES
from .sculpt import D,P,EYE,EYE_AXIS,EYE_R,LIP,F_PAD,H_PAD,WING

HIP,KNEE,ANKLE,BALL,TOE,TIP = P(595,370,.155),P(496,504,.151),P(657,637,.153),P(592,760,.151),P(551,772,.144),P(459,780,.112)
SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER = [P(498,335,.153)] + [P(*p) for p in WING]
SPINE = [P(x,z) for x,z in [(595,342),(556,340),(517,341),(482,343),(446,352),(409,365),(381,370)]]
NECK = [P(x,z) for x,z in [(347,378),(317,365),(291,327),(277,282),(256,248),(223,232)]]
TAIL = [P(x,z) for x,z in [(659,363),(736,369),(811,369),(891,366),(970,359),(1047,352),
                          (1120,343),(1194,332),(1263,325),(1332,318),(1398,316),(1472,319),
                          (1542,323),(1593,333)]]
ARMS = [SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER]
LEGS = [HIP,KNEE,ANKLE,BALL,TOE,TIP]
DIGITS = [
    [(P(461,447,.521),P(521,470,.571)),(P(461,458,.509),P(539,481,.559)),
     (P(461,468,.5),P(530,491,.55))],
    [(P(568,765,.136),P(459,782,.101)),(P(562,766,.177),P(497,781,.217))]]

R = Rig(spine=SPINE,neck=NECK,tail=TAIL,jaw=[P(224,263),P(40,298)],snout=P(32,282),
        eye=EYE,axis=EYE_AXIS,radius=EYE_R,fore=ARMS,hind=LEGS,digits=DIGITS,
        throat=("neck_05",P(294,382),P(219,294),(.079,.128,.077),.73),
        chest=("spine_05",P(437,417),P(362,440),(.122,.17,.126),.61),
        belly=("spine_02",P(550,489),P(472,499),(.163,.154,.14),.57),
        helpers=dict(triceps=("humerus",P(429,376,.235),P(487,388,.339),(.068,.042,.062)),
                     deltoid=("scapula",P(425,356,.209),P(398,375,.167),(.07,.061,.071)),
                     thigh=("thigh",P(571,409,.191),P(489,494,.193),(.087,.072,.139)),
                     ham=("thigh",P(626,407,.183),P(584,496,.177),(.072,.066,.132)),
                     calf=("shin",P(571,544,.164),P(643,613,.164),(.054,.066,.091))))
# At rest the flight feathers overlap. In a braking turn the wrist and
# forearm rotate in opposite directions, but the secondaries keep pointing
# aft. Five attachments on each segment let the two fans open continuously.
def follicle(t):
    if t<.5:
        return np.array(P(505-208*t,393+108*t,.357+.103*2*t+.012*np.sin(2*np.pi*t)))
    q = 2*t-1.
    return np.array(P(401+111*q,447+17*q,.46+.089*q))


for i in range(10):
    t = (i+.5)/10
    a = follicle(t)
    R.chain("forearm_l" if i<5 else "hand_l",[f"vane_{i+1:02d}_l"],
            [a,a+[-.273,0.,-.13]])
BONES = R.bones


def skull(tr,v):
    px,py = D.pixels(v)
    width = 1.12 + 15*np.clip((px-176)/55,0,1)**2
    border = np.interp(px,*np.array(LIP).T)
    return S((294-px)/63.),S((py-border+width)/(2*width))*S((257-px)/54.)


def limb(tr,k,q,body):
    x,y,z = q.T
    px,py = D.pixels(q)
    d = evaluate(tr.limbs[k],q)
    for muscle,_ in tr.groups[k]:
        d = np.minimum(d,evaluate(muscle,q))
    if k==1:
        lower = S((py-536)/43.)
        thigh = S((py-330)/165.)*S((body-d+.053)/.119)
        avoid = S((.292-y)/.026)
        # At a bent knee a fold of abdominal skin lies within the same
        # side projection as the shank. Keep its weight in the trunk.
        inner = S((y-.038)/.099)
        return (px>390)*(px<711)*np.maximum(lower,thigh*avoid*inner)
    distal = S((y-.283)/.038)
    arm = S((body-d+.025)/.064)*S((y-.127)/.086)*S((.019-d)/.015)
    return (px>352)*(px<570)*(py<515)*np.maximum(arm,distal)


def weights(tr,sk,v):
    w,meta = R.paint(tr,sk,v,skull,limb)
    px,py = D.pixels(v)
    for sign,side in SIDES:
        f = (px>389)&(px<552)&(py>411)&(py<508)&(sign*v[:,1]>.436)
        p = v[f]*[1,sign,1]
        wrist = S((py[f]-423)/32.)*S((p[:,1]-.437)/.035)
        # Separate the return of the forearm from the folded hand in profile.
        digit = S((px[f]-453)/29.)*wrist
        d = []
        for a,b in DIGITS[0]:
            u = np.asarray(b)-a
            t = np.clip((p-a)@u/(u@u),0,1)[:,None]
            d.append(np.linalg.norm(p-(a+u*t),axis=1))
        d = np.stack(d,1)
        g = np.exp(-(d-d.min(1,keepdims=True))/.004)
        g /= g.sum(1,keepdims=True)
        w[f] *= (1-wrist[:,None])
        w[f,sk.idx["hand"+side]] += wrist-digit
        for i in range(3):
            w[f,sk.idx[f"digit_{i+1}"+side]] += g[:,i]*digit
        meta["rigid"][f] = wrist*.9
        # The recurved claw is carried inward of the third toe.
        f = (px>490)&(px<585)&(py>656)&(py<746)&(sign*v[:,1]>0)&(sign*v[:,1]<.132)
        a = S((744.-py[f])/25.)*S((583.-px[f])/18.)
        w[f] *= 1.-a[:,None]
        w[f,sk.idx["foot"+side]] += a
        meta["rigid"][f] = a
    return w,meta


relax = R.relax
