"""Axial organs, venous trunks, skeleton and measured limb attachments
used both for skeletal traces and for the physical fall."""
import numpy as np
from . import rig as B
from .sculpt import BOX,EYE,P,H_PAD,F_PAD
from dinos.common import anatomy as A
from dinos.common.rigger import SIDES

MASS = 8040.


def describe(tr,sk,variant="adult",mass=MASS,map_=np.asarray,unit=1.):
    points = {"muzzle":("head",P(54,450)),"mouth":("jaw",P(94,460)),
              "eye_l":("head",EYE),"nostril_l":("head",P(82,406,.185)),
              "withers":("spine_05",P(550,299)),"rump":("pelvis",P(866,290))}
    organs = [
        ("heart","spine_05",P(534,459),P(585,493),.194,"fatal_fast"),
        ("brain","head",P(236,351),P(271,347),.096,"instant"),
        ("gut","spine_02",P(683,497),P(797,489),.556,"slow"),
        ("liver","spine_04",P(607,501,.25),P(643,506,-.222),.248,"fatal")]
    for s,side in SIDES:
        org = lambda name,bone,a,b,r,e: organs.append((name+side,bone,A.mirror(a,s),A.mirror(b,s),r,e))
        org("lung","spine_04",P(514,420,.329),P(685,388,.41),.342,"fatal")
        org("carotid","neck_03",P(441,429,.204),P(365,399,.194),.043,"fatal_fast")
        org("jugular","neck_05",P(352,417,.24),P(287,414,.235),.037,"fatal_fast")
        org("kidney","pelvis",P(757,353,.268),P(827,349,.257),.112,"fatal")
        org("humerus","humerus"+side,B.SHOULDER,B.ELBOW,.047,"bone")
        org("scapula","scapula"+side,B.SCAP,B.SHOULDER,.077,"bone")
        org("femur","thigh"+side,B.HIP,B.KNEE,.134,"bone_break")
        org("tibia","shin"+side,B.KNEE,B.ANKLE,.091,"bone_break")
    armor = [("skull","head","head",.525,26),("hide",None,"skin",.056,10)]
    soles = [(F_PAD,.104,.125,.184),(H_PAD,.286,.956,.941)]
    return A.describe("TRex",B.R,sk,variant,mass,map_,unit,soles,points,organs,.073,armor)


def body_masses(tr,sk,mass=MASS,target=None,map_=None):
    return A.distribution(tr,sk,mass,target,map_,BOX,B.weights)
