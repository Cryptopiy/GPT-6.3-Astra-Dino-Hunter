"""Bind-space regions of the biped with the vault and the brain separated."""
import numpy as np
from . import rig as B
from .sculpt import BOX,EYE,P,H_PAD,F_PAD
from dinos.common import anatomy as A
from dinos.common.rigger import SIDES

MASS = 420.


def describe(tr,sk,variant="adult",mass=MASS,map_=np.asarray,unit=1.):
    points = {"muzzle":("head",P(54,282)),"mouth":("jaw",P(82,287)),
              "eye_l":("head",EYE),"nostril_l":("head",P(75,263,.076)),
              "withers":("spine_05",P(456,272)),"rump":("pelvis",P(710,226)),
              "crown":("head",P(225,115)),"shoulder_l":("humerus_l",P(415,416,.339)),
              "shoulder_r":("humerus_r",P(415,416,-.339))}
    organs = [
        ("heart","spine_05",P(453,391),P(496,417),.082,"fatal_fast"),
        ("brain","head",P(206,221),P(239,217),.043,"instant"),
        ("gut","spine_02",P(559,415),P(685,400),.204,"slow"),
        ("liver","spine_04",P(511,433,.116),P(542,442,-.092),.093,"fatal")]
    for s,side in SIDES:
        org = lambda name,bone,a,b,r,e: organs.append((name+side,bone,A.mirror(a,s),A.mirror(b,s),r,e))
        org("lung","spine_04",P(431,357,.109),P(575,345,.167),.121,"fatal")
        org("carotid","neck_03",P(368,356,.042),P(316,312,.061),.018,"fatal_fast")
        org("jugular","neck_05",P(307,308,.067),P(255,277,.081),.014,"fatal_fast")
        org("kidney","pelvis",P(626,317,.115),P(693,321,.115),.052,"fatal")
        org("humerus","humerus"+side,B.SHOULDER,B.ELBOW,.023,"bone")
        org("scapula","scapula"+side,B.SCAP,B.SHOULDER,.036,"bone")
        org("femur","thigh"+side,B.HIP,B.KNEE,.05,"bone_break")
        org("tibia","shin"+side,B.KNEE,B.ANKLE,.032,"bone_break")
    armor = [("dome","head","horn",.64,31),("skull","head","head",.137,18),
             ("beak","head","beak",.098,18),("hide",None,"skin",.019,7)]
    soles = [(F_PAD,.043,.051,.081),(H_PAD,.089,.311,.298)]
    return A.describe("Pachycephalosaurus",B.R,sk,variant,mass,map_,unit,soles,points,organs,.024,armor)


def body_masses(tr,sk,mass=MASS,target=None,map_=None):
    return A.distribution(tr,sk,mass,target,map_,BOX,B.weights)
