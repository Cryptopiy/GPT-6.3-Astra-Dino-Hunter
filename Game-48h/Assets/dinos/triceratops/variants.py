"""Juvenile and old bull: deformations of the adult, read from their own side sheets (pixel pairs adult side.png -> variant sheet)."""
import numpy as np

from dinokit.warp import SideWarp, rehorn

from . import sculpt as A
from .sculpt import P, S

# ---- juvenile, 3.5 m: 1757 px from beak to tail tip
JM = 3.5 / 1757
JX0 = 1190.0
JZ = 952.0
_j = lambda px, py: ((JX0 - px) * JM, (JZ - py) * JM)
_ring = [((441 + np.cos(a) * r0 * 1.05, 512 + np.sin(a) * r0), (356 + np.cos(a) * r1, 488 + np.sin(a) * r1)) for r0, r1, n in ((9, 17, 6), (20, 31, 8), (44, 47, 8)) for a in np.linspace(0, 2 * np.pi, n, endpoint=False)]
JUV = [
    ((800, 355), (680, 390)), ((860, 333), (742, 364)), ((950, 314), (850, 337)), ((1050, 299), (950, 317)), ((1150, 296), (1052, 311)), ((1250, 309), (1160, 321)), ((1310, 331), (1220, 340)), ((1370, 368), (1290, 372)),
    ((1430, 414), (1360, 413)), ((1500, 468), (1430, 462)), ((1580, 525), (1520, 520)), ((1670, 575), (1620, 574)), ((1760, 611), (1720, 612)), ((1850, 640), (1820, 644)), ((1944, 682), (1939, 688)),
    ((1400, 657), (1310, 659)), ((1460, 646), (1390, 640)), ((1550, 658), (1490, 646)), ((1670, 671), (1620, 668)), ((1790, 675), (1760, 683)),
    ((920, 741), (860, 720)), ((1000, 747), (945, 726)), ((1100, 740), (1040, 717)), ((1215, 720), (1165, 696)), ((560, 660), (490, 632)), ((620, 668), (545, 640)), ((680, 700), (603, 664)),
    ((760, 650), (695, 640)), ((803, 745), (752, 738)), ((803, 850), (757, 862)), ((783, 895), (735, 908)), ((768, 929), (713, 952)), ((917, 690), (857, 700)), ((911, 780), (853, 790)), ((898, 850), (843, 875)), ((897, 929), (843, 952)),
    ((1165, 560), (1100, 550)), ((1205, 680), (1160, 690)), ((1236, 740), (1205, 750)), ((1302, 820), (1272, 825)), ((1306, 860), (1285, 872)), ((1275, 929), (1254, 952)), ((1410, 470), (1330, 475)), ((1370, 655), (1300, 653)),
    ((1383, 740), (1335, 735)), ((1403, 805), (1363, 800)), ((1401, 860), (1367, 875)), ((1412, 929), (1386, 952)), ((850, 598), (765, 585)), ((1040, 520), (945, 520)), ((1290, 520), (1210, 520)),
    ((311, 599), (248, 559)), ((247, 630), (183, 592)), ((286, 700), (217, 669)), ((258, 588), (201, 553)), ((372, 647), (302, 618)), ((330, 694), (270, 663)), ((290, 684), (229, 645)), ((368, 690), (298, 656)), ((440, 678), (375, 645)),
    ((540, 604), (470, 586)), ((556, 560), (488, 518)), ((318, 536), (243, 514)), ((262, 578), (206, 545)), ((490, 408), (410, 398)), ((418, 455), (351, 415)), ((380, 495), (292, 440)), ((345, 527), (258, 498)),
    ((615, 565), (543, 520)), ((697, 524), (590, 492)), ((746, 462), (628, 450)), ((776, 362), (656, 390)), ((772, 310), (662, 330)), ((740, 247), (636, 268)), ((708, 226), (600, 230)), ((681, 219), (560, 220)),
    ((636, 285), (500, 278)), ((597, 350), (462, 332)), ((545, 400), (425, 376)), ((640, 420), (520, 395))] + _ring


def juvenile(p, reg_horn=None, tr=None):
    w = SideWarp(JUV, S, _j, [(-3.4, 0.36), (-1.5, 0.37), (-0.5, 0.385), (1.0, 0.375), (2.4, 0.385), (3.2, 0.40), (3.9, 0.445), (4.5, 0.43), (5.3, 0.40)], smooth=1e-4)
    k = JM / A.M
    q = w(p)
    if tr is None:
        return q
    jp = lambda px, py, y: [_j(px, py)[0], y, _j(px, py)[1]]
    for s in (1, -1):
        sel = np.where(reg_horn["horn"] & (np.sign(p[:, 1] + 1e-9) == s))[0]
        m = np.array([1, s, 1])
        root = q[sel].copy()
        old = np.array(A.HORN)[1:] * m
        # Start at the already warped adult base. Beginning at the orbital
        # ridge would fold the tip back through the basal keratin ring.
        c = w(old[0]) + [0.010, 0., 0.018]
        new = [c + (np.array(jp(px, py, 0)) - np.array(jp(382, 404, 0))) + [0, s * y, 0] for px, py, y in ((382, 404, 0), (377, 392, 0.004), (370, 378, 0.010), (362, 362, 0.016), (357, 346, 0.018))]
        q = rehorn(p, sel, old, A.HORN_R[1:], new, [0.069, 0.054, 0.038, 0.020, 0.0035], blend=0.084, base=q)
        # Fade into the forehead between the two horn bases. This region needs
        # a continuous mapping even across the sagittal plane.
        r = p[sel]
        f = np.clip(np.minimum.reduce(((np.abs(r[:, 1])-.035)/.16, (r[:, 2]-2.29)/.19, (r[:, 0]-3.96)/.18)),0.,1.)
        q[sel] = root + (q[sel]-root)*(f*f*(3.-2.*f))[:,None]
    sel = np.where(reg_horn["nose"])[0]
    q = rehorn(p, sel, A.NOSE, [r[1] for r in A.NOSE_R], [jp(228, 534, 0), jp(222, 526, 0), jp(214, 517, 0), jp(208, 510, 0), jp(204, 503, 0)], [0.046, 0.041, 0.030, 0.018, 0.005], up=(-1, 0, 1), blend=0.2, base=q)
    return q


# ---- old bull: 5 % larger, heavier neck and trunk, right brow horn broken
BM = 0.005 * 1.05


def oldbull(p, reg_horn=None, tr=None):
    p = np.asarray(p, float)
    q = np.atleast_2d(p) * 1.05
    x, z = np.atleast_2d(p)[:, 0], np.atleast_2d(p)[:, 2]
    f = 1 + 0.045 * np.exp(-((x - 1.6) / 1.5) ** 2) * np.clip((z - 0.7) / 0.6, 0, 1)
    q[:, 1] *= f
    if tr is not None:
        sel = np.where(reg_horn["horn"] & (p[:, 1] < 0))[0]
        m = np.array([1, -1, 1])
        h = np.array(A.HORN) * m
        q = rehorn(p, sel, h, A.HORN_R, h * 1.05, np.array(A.HORN_R) * 1.05, blend=0.10, base=q, cut=0.51)
    return q if p.ndim > 1 else q[0]


# old bull sheet: 1672 px wide; beak front (247, 630) -> (171, 527), tail tip (1944, 684) -> (1604, 570), sole 930 -> 783
_k = (1604 - 171) / (1944 - 247)
BULL = dict(sheet="old_bull_side", cam="side", scale=0.005 / _k, origin=(171 + (1280 - 247) * _k, 783.0), marks=[(P(441, 512, 0.31), (334, 417)), (P(311, 599, 0.2), (222, 492)), (P(286, 700, 0), (201, 578)), (P(1944, 684, 0), (1604, 570)), (P(615, 565, 0.8), (482, 462)),
            (P(776, 362, 1.07), (622, 292)), (P(681, 219, 0), (537, 173)), (P(138, 320, 0.5), (67, 238)), (P(832, 929, 0.5), (672, 783)), (P(1343, 929, 0.7), (1105, 782)), (P(237, 503, 0), (162, 415))])
JUVS = dict(sheet="juvenile_side", cam="side", scale=JM, origin=(JX0, JZ), marks=[], K=1.0)

# name: (deformation, tag, side source, length factor, mass)
VARIANTS = {
    "juvenile": dict(f=juvenile, tag="_Juvenile", side=JUVS, unit=JM / A.M, mass=620.0, space="variant"),
    "oldbull": dict(f=oldbull, tag="_OldBull", side=BULL, unit=1.05, mass=8900.0, space="adult"),
}
