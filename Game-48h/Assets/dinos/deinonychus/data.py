"""Anatomy in the bare skin. A brush against a remex is not a wound."""
import numpy as np
from . import rig as B
from .sculpt import BOX,EYE,P,H_PAD,F_PAD
from dinos.common import anatomy as A
from dinos.common.rigger import SIDES

MASS = 81.


def describe(tr,sk,variant="adult",mass=MASS,map_=np.asarray,unit=1.):
    points = {"muzzle":("head",P(32,282)),"mouth":("jaw",P(57,293)),
              "eye_l":("head",EYE),"nostril_l":("head",P(52,268,.033)),
              "withers":("spine_05",P(425,305)),"rump":("pelvis",P(595,297))}
    organs = [
        ("heart","spine_05",P(425,432),P(454,457),.043,"fatal_fast"),
        ("brain","head",P(189,224),P(215,218),.026,"instant"),
        ("gut","spine_02",P(506,449),P(588,438),.107,"slow"),
        ("liver","spine_04",P(462,456,.054),P(497,466,-.049),.055,"fatal")]
    for s,side in SIDES:
        org = lambda name,bone,a,b,r,e: organs.append((name+side,bone,A.mirror(a,s),A.mirror(b,s),r,e))
        org("lung","spine_04",P(407,394,.081),P(514,374,.086),.077,"fatal")
        org("carotid","neck_03",P(332,392,.043),P(285,334,.052),.009,"fatal_fast")
        org("jugular","neck_05",P(281,341,.057),P(228,279,.056),.007,"fatal_fast")
        org("kidney","pelvis",P(568,345,.071),P(620,359,.064),.029,"fatal")
        org("humerus","humerus"+side,B.SHOULDER,B.ELBOW,.012,"bone")
        org("scapula","scapula"+side,B.SCAP,B.SHOULDER,.014,"bone")
        org("femur","thigh"+side,B.HIP,B.KNEE,.026,"bone_break")
        org("tibia","shin"+side,B.KNEE,B.ANKLE,.019,"bone_break")
    armor = [("skull","head","head",.069,16),("hide",None,"skin",.008,6)]
    soles = [(F_PAD,.029,.137,.076),(H_PAD,.042,.282,.156)]
    return A.describe("Deinonychus",B.R,sk,variant,mass,map_,unit,soles,points,organs,.015,armor)


def body_masses(tr,sk,mass=MASS,target=None,map_=None):
    return A.distribution(tr,sk,mass,target,map_,BOX,B.weights)
