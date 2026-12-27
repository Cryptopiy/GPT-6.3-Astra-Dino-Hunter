"""Organs, armour, contact and mass of the adult Gallimimus. Down stops nothing."""
import numpy as np
from . import rig as B
from .sculpt import BOX,EYE,P,H_PAD,F_PAD,FINGERS
from dinos.common import anatomy as A
from dinos.common.rigger import SIDES

MASS = 440.


def describe(tr,sk,variant="adult",mass=MASS,map_=np.asarray,unit=1.):
    points = {"muzzle":("head",P(73,136)),"beak_tip":("head",P(72,139)),"mouth":("jaw",P(84,142)),
              "eye_l":("head",EYE),"nostril_l":("head",P(110,118,.056)),
              "withers":("spine_05",P(540,312)),"rump":("pelvis",P(930,296))}
    organs = [
        ("heart","spine_05",P(560,478),P(600,496),.083,"fatal_fast"),
        ("brain","head",P(262,88),P(290,96),.036,"instant"),
        ("gut","spine_02",P(700,500),P(850,490),.205,"slow"),
        ("liver","spine_04",P(622,500,.10),P(668,506,-.09),.10,"fatal")]
    for s,side in SIDES:
        org = lambda name,bone,a,b,r,e: organs.append((name+side,bone,A.mirror(a,s),A.mirror(b,s),r,e))
        org("lung","spine_04",P(545,415,.12),P(690,385,.165),.135,"fatal")
        org("carotid","neck_03",P(415,440,.05),P(312,320,.045),.016,"fatal_fast")
        org("jugular","neck_06",P(305,290,.045),P(296,160,.045),.013,"fatal_fast")
        org("kidney","pelvis",P(865,350,.10),P(935,360,.09),.055,"fatal")
        org("humerus","humerus"+side,B.SHOULDER,B.ELBOW,.021,"bone")
        org("scapula","scapula"+side,B.SCAP,B.SHOULDER,.024,"bone")
        org("femur","thigh"+side,B.HIP,B.KNEE,.043,"bone_break")
        org("tibia","shin"+side,B.KNEE,B.ANKLE,.032,"bone_break")
    armor = [("skull","head","head",.09,16),("hide",None,"skin",.012,6)]
    soles = [(F_PAD,.05,.28,.14),(H_PAD,.080,.400,.31)]
    return A.describe("Gallimimus",B.R,sk,variant,mass,map_,unit,soles,points,organs,.026,armor)


def body_masses(tr,sk,mass=MASS,target=None,map_=None):
    return A.distribution(tr,sk,mass,target,map_,BOX,B.weights)
