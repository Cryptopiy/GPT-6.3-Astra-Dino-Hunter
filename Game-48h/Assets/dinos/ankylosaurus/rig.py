"""Skeleton in sheet pixels and the skinning masks. Every osteoderm follows its
patch of hide as one rigid piece, the distal tail is a stiff handle with the club.
"""
import numpy as np
from dinokit.rig import smooth01 as S
from dinokit.sdf import evaluate, left
from dinos.common.rigger import Rig
from .sculpt import D,P,EYE,EYE_AXIS,EYE_R,LIP,CORNER,F_PAD,H_PAD,FORE_TOES,HIND_TOES,S as side
from . import shields as A

HIP,KNEE,ANKLE,BALL,TOE,TIP = P(965,362,.60),P(948,520,.835),P(1000,640,.822),P(985,686,.818),P(945,698,.818),P(925,709,.818)
SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER = P(470,335,.62),P(392,455,.70),P(440,560,.775),P(415,652,.755),P(404,690,.755),P(362,708,.755)
SPINE = [P(x,z) for x,z in [(965,345),(890,325),(805,312),(715,306),(620,310),(525,326),(430,355)]]
NECK = [P(x,z) for x,z in [(360,378),(305,395),(258,405),(226,408)]]
TAIL = [P(x,z) for x,z in [(1020,362),(1064,386),(1108,406),(1155,422),(1205,434),(1470,447),(1645,444)]]
DIGITS = [
    [((F_PAD[0]+.35*dx,F_PAD[1]+.35*dy,.075),(F_PAD[0]+.97*dx,F_PAD[1]+.97*dy,.012)) for dx,dy,_,_ in FORE_TOES],
    [((H_PAD[0]+.35*dx,H_PAD[1]+.35*dy,.075),(H_PAD[0]+.97*dx,H_PAD[1]+.97*dy,.012)) for dx,dy,_,_ in HIND_TOES]]

R = Rig(spine=SPINE,neck=NECK,tail=TAIL,jaw=[P(190,452),P(54,499)],snout=P(26,466),
        eye=EYE,axis=EYE_AXIS,radius=EYE_R,fore=[SCAP,SHOULDER,ELBOW,WRIST,PALM,FINGER],hind=[HIP,KNEE,ANKLE,BALL,TOE,TIP],digits=DIGITS,
        throat=("neck_03",P(300,505),P(232,488),(.26,.40,.17),.55),
        chest=("spine_05",P(500,560),P(395,530),(.42,.75,.30),.50),
        belly=("spine_02",P(780,565),P(650,570),(.80,1.05,.34),.70),
        helpers=dict(triceps=("humerus",P(450,455,.92),P(452,555,.90),(.17,.16,.26)),
                     deltoid=("scapula",P(400,420,.88),P(390,500,.94),(.20,.18,.26)),
                     thigh=("thigh",P(915,430,.95),P(935,540,.95),(.22,.20,.30)),
                     ham=("thigh",P(1015,440,.80),P(1005,560,.93),(.20,.20,.30)),
                     calf=("shin",P(1000,560,.90),P(1010,620,.90),(.15,.15,.18))))
BONES = R.bones


def skull(tr,v):
    px,py = D.pixels(v)
    head = S((262-px-.10*np.clip(py-430,0,90))/30.)
    horn = evaluate(lambda p: tr.upper(left(p)),v), evaluate(lambda p: tr.lower(left(p)),v)
    head = np.maximum(head,(np.minimum(*horn)<.02)&(px<262))
    # the lips part cleanly up to the corner of the mouth, behind it the cheek stretches
    z = np.interp(px,*np.array(LIP).T)
    u = np.clip((px-CORNER+7)/52.,0,1)
    w = 1.2+17*u*u
    low = S((py-z-6*u+w)/(2*w))
    return head,low*S((228-px)/95.)


def limb(tr,k,q,body):
    px,py = D.pixels(q)
    d = evaluate(tr.limbs[k],q)
    for muscle,_ in tr.groups[k]:
        d = np.minimum(d,evaluate(muscle,q))
    ax = S((np.minimum(.30,body)-d+.09)/(.26+.05*k))
    if k==1:
        return ((px>835)&(px<1095))*np.maximum(S((py-330)/170.)*ax,S((py-592.)/34.))
    return ((px>300)&(px<525))*np.maximum(S((py-330)/170.)*ax,S((py-598.)/34.))


def weights(tr,sk,v):
    return R.paint(tr,sk,v,skull,limb)


def plates(tr,sk,v,x):
    """The weights under the centre of a shield are used for all of it and fade into the hide around it."""
    m = evaluate(lambda p: tr.shields.way(p,tr.body(p))[1],v)
    n = tr.shields.owner(v)
    g = S((.030-m)/.026)*(n>=0)*(v[:,0]<side(255,0)[0])
    out = x.copy()
    for k in np.unique(n[g>0]):
        for s in (1,-1):
            f = np.flatnonzero((n==k)&(g>0)&((v[:,1]>=0) if s>0 else (v[:,1]<0)))
            on = f[m[f]<-.004]
            if A.PLATES[k][1]==0:                    # plates on the spine belong to both sides
                f = np.flatnonzero((n==k)&(g>0))
                on = f[m[f]<-.004]
            if len(on)<3:
                continue
            c = x[on].mean(0)
            out[f] = x[f]*(1-g[f,None])+c*g[f,None]
    return out/out.sum(1,keepdims=True)


def relax(tr,sk,v,t,A_,W,rigid):
    return plates(tr,sk,v,R.relax(tr,sk,v,t,A_,W,rigid))
