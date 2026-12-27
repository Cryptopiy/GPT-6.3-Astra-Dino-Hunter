"""Parasaurolophus anatomy. Organs are in front of the pelvic girdle."""
import numpy as np
from . import rig as B
from .sculpt import BOX,EYE,P,H_PAD,F_PAD
from dinos.common import anatomy as A
from dinos.common.rigger import SIDES

MASS = 4050.


def describe(tr,sk,variant="adult",mass=MASS,map_=np.asarray,unit=1.):
    points = {"muzzle":("head",P(38,319)),"beak_tip":("head",P(41,330)),
              "mouth":("jaw",P(72,322)),"eye_l":("head",EYE),"nostril_l":("head",P(63,299,.132)),
              "crest_tip":("head",P(202,177) if getattr(tr,"young",False) else P(458,172)),"withers":("spine_05",P(481,277)),
              "rump":("pelvis",P(839,235))}
    organs = [
        ("heart","spine_05",P(478,471),P(516,492),.147,"fatal_fast"),
        ("brain","head",P(198,246),P(220,247),.068,"instant"),
        ("gut","spine_01",P(650,459),P(772,443),.461,"slow"),
        ("liver","spine_03",P(565,459,.192),P(619,483,-.15),.215,"fatal")]
    for s,side in SIDES:
        org = lambda name,bone,a,b,r,e: organs.append((name+side,bone,A.mirror(a,s),A.mirror(b,s),r,e))
        org("lung","spine_04",P(465,423,.266),P(608,384,.348),.254,"fatal")
        org("carotid","neck_03",P(350,414,.142),P(300,364,.132),.035,"fatal_fast")
        org("jugular","neck_05",P(295,357,.141),P(251,312,.149),.028,"fatal_fast")
        org("kidney","pelvis",P(731,340,.254),P(791,340,.193),.084,"fatal")
        org("humerus","humerus"+side,B.SHOULDER,B.ELBOW,.06,"bone_break")
        org("scapula","scapula"+side,B.SCAP,B.SHOULDER,.084,"bone")
        org("femur","thigh"+side,B.HIP,B.KNEE,.092,"bone_break")
        org("tibia","shin"+side,B.KNEE,B.ANKLE,.067,"bone_break")
    armor = [("skull","head","head",.37,26),("bill","head","beak",.235,21),
             ("hide",None,"skin",.046,9)]
    soles = [(F_PAD,.161,.203,.302),(H_PAD,.234,.367,.454)]
    return A.describe("Parasaurolophus",B.R,sk,variant,mass,map_,unit,soles,points,organs,.059,armor)


def body_masses(tr,sk,mass=MASS,target=None,map_=None):
    return A.distribution(tr,sk,mass,target,map_,BOX,B.weights)
