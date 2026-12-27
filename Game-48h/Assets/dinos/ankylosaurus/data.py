"""Feet, organs and the armour that a rifle bullet meets on this animal."""
import numpy as np
from . import rig as B
from .sculpt import BOX,EYE,P,F_PAD,H_PAD,UPPER,LOWER
from dinos.common import anatomy as A
from dinos.common.rigger import SIDES

MASS = 6800.


def describe(tr,sk,variant="adult",mass=MASS,map_=np.asarray,unit=1.):
    club = B.R.caudal[-1]
    points = {"muzzle":("head",P(27,466)),"beak_tip":("head",P(50,505)),"mouth":("jaw",P(66,484)),
              "eye_l":("head",EYE),"nostril_l":("head",P(60,439,.21)),"crown":("head",P(180,351)),
              "horn_tip_l":("head",UPPER),"horn_base_l":("head",P(200,370,.31)),
              "withers":("spine_05",P(480,262)),"rump":("pelvis",P(965,288)),
              "club":(club,P(1552,442.5)),"club_l":(club,P(1552,442.5,.42))}
    organs = [
        ("heart","spine_05",P(440,500),P(490,512),.15,"fatal_fast"),
        ("brain","head",P(186,400),P(214,402),.055,"instant"),
        ("gut","spine_02",P(700,470),P(880,450),.56,"slow"),
        ("liver","spine_04",P(590,500,.25),P(630,510,-.2),.24,"fatal")]
    for s,side in SIDES:
        org = lambda name,bone,a,b,r,e: organs.append((name+side,bone,A.mirror(a,s),A.mirror(b,s),r,e))
        org("lung","spine_04",P(450,430,.36),P(610,400,.50),.25,"fatal")
        org("carotid","neck_02",P(350,470,.20),P(245,455,.18),.040,"fatal_fast")
        org("kidney","pelvis",P(880,365,.30),P(940,372,.30),.10,"fatal")
        org("scapula","scapula"+side,B.SCAP,B.SHOULDER,.085,"bone")
        org("humerus","humerus"+side,B.SHOULDER,B.ELBOW,.078,"bone_break")
        org("femur","thigh"+side,B.HIP,B.KNEE,.095,"bone_break")
        org("tibia","shin"+side,B.KNEE,B.ANKLE,.070,"bone_break")
    armor = [("osteoderm",None,"frill",.93,48),("skull","head","head",.80,42),("horns","head","horn",.88,42),
             ("beak","head","beak",.45,30),("hide",None,"skin",.22,20)]
    soles = [(F_PAD,.235,.30,.46),(H_PAD,.255,.33,.48)]
    return A.describe("Ankylosaurus",B.R,sk,variant,mass,map_,unit,soles,points,organs,.062,armor)


def body_masses(tr,sk,mass=MASS,target=None,map_=None):
    return A.distribution(tr,sk,mass,target,map_,BOX,B.weights)
