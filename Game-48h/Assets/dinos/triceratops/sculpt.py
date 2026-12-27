"""Triceratops as an implicit sculpture. Frame of dinokit: metres, X forward, Y left, Z up, soles on Z = 0, X = 0 under the hip joint.
S(px, py) turns pixels of References/dinos/triceratops/side.png into (x, z): the picture is the blueprint."""
import numpy as np

from dinokit.sdf import Ellipsoid, Fold, Loft, Sheet, T, Tube, carve, left, plane_dist, ring, smax, smin, torch

M = 0.005            # metres per pixel of side.png
PX0, PY0 = 1280.0, 930.0
HM = 0.00484         # metres per pixel of the head in front.png


def S(px, py):
    return (PX0 - px) * M, (PY0 - py) * M


def P(px, py, y):
    x, z = S(px, py)
    return [x, y, z]


def rows(tab):
    """px, top py, bottom py, half width, widest height 0..1, exponents"""
    return [[S(r[0], 0)[0], S(0, r[1])[1], S(0, r[2])[1], *r[3:]] for r in tab]


# side.png: px, upper and lower outline, half width (top.png, front.png, back.png)
BODY = rows([
    # neck
    (500, 470, 650, 0.24, 0.55), (540, 440, 660, 0.36, 0.52), (580, 428, 664, 0.43, 0.50), (620, 414, 668, 0.49, 0.50), (660, 398, 676, 0.56, 0.48),
    (700, 384, 694, 0.64, 0.46), (740, 371, 716, 0.73, 0.44), (780, 360, 732, 0.82, 0.43),
    # trunk
    (820, 348, 738, 0.90, 0.42), (860, 334, 741, 0.97, 0.42), (900, 323, 742, 1.03, 0.42), (950, 314, 745, 1.09, 0.42), (1000, 304, 748, 1.13, 0.42),
    (1050, 300, 746, 1.14, 0.42), (1100, 297, 740, 1.12, 0.43), (1150, 295, 731, 1.07, 0.45), (1200, 299, 721, 1.00, 0.47), (1250, 309, 712, 0.92, 0.48),
    (1300, 326, 698, 0.84, 0.48), (1350, 353, 680, 0.76, 0.48), (1400, 388, 658, 0.66, 0.47), (1430, 413, 648, 0.60, 0.47),
    # tail
    (1460, 437, 646, 0.545, 0.47), (1500, 469, 651, 0.475, 0.48), (1550, 506, 658, 0.405, 0.49), (1600, 538, 664, 0.345, 0.5), (1650, 566, 669, 0.285, 0.5),
    (1700, 588, 673, 0.232, 0.5), (1750, 607, 675, 0.183, 0.5), (1800, 624, 676, 0.138, 0.5), (1850, 640, 677, 0.098, 0.5), (1900, 657, 682, 0.063, 0.5),
    (1930, 670, 686, 0.040, 0.5), (1944, 680, 687, 0.014, 0.5)])

# skull without jaw: outline over the snout
SKULL = rows([
    (252, 600, 640, 0.06, 0.4), (262, 584, 640, 0.115, 0.4), (280, 572, 655, 0.155, 0.4), (300, 563, 662, 0.180, 0.42), (320, 548, 654, 0.200, 0.42), (340, 533, 645, 0.222, 0.42),
    (360, 521, 645, 0.247, 0.42), (380, 503, 640, 0.275, 0.42), (400, 480, 630, 0.305, 0.45), (420, 458, 612, 0.335, 0.47), (440, 440, 605, 0.36, 0.48), (460, 425, 602, 0.375, 0.5),
    (480, 415, 602, 0.39, 0.5), (500, 412, 606, 0.41, 0.48), (530, 408, 618, 0.42, 0.46), (570, 420, 640, 0.40, 0.45), (610, 440, 640, 0.34, 0.45)])
JAW = rows([
    (291, 672, 689, 0.05, 0.5), (300, 660, 692, 0.095, 0.55), (320, 646, 694, 0.130, 0.55), (340, 637, 694, 0.158, 0.55), (360, 638, 690, 0.185, 0.55), (380, 640, 685, 0.215, 0.55),
    (410, 622, 681, 0.275, 0.5), (440, 606, 678, 0.335, 0.48), (470, 598, 671, 0.375, 0.46), (500, 596, 663, 0.395, 0.45), (530, 600, 660, 0.39, 0.45), (570, 604, 661, 0.35, 0.5), (600, 610, 662, 0.26, 0.5)])

# frill: rim knobs measured in side.png (px, py) and front.png (half width), corner first, top last
KNOBS = [(615, 565, 0.815), (652, 553, 0.945), (697, 524, 1.045), (723, 497, 1.130), (746, 462, 1.165), (767, 415, 1.150), (776, 362, 1.070), (774, 320, 0.935), (764, 280, 0.757),
         (740, 247, 0.537), (708, 226, 0.273), (681, 219, 0.0)]
RIM_IN = 0.045       # the bony edge runs this far inside the knob centres


def frill():
    rim = [(y * (1 - RIM_IN / 1.1), S(0, py)[1] - (S(0, py)[1] - 2.6) * RIM_IN / 1.0, S(px, 0)[0] + 0.02) for px, py, y in KNOBS]
    mid = [(0.0, S(0, py)[1], S(px, 0)[0]) for px, py in ((672, 232), (655, 252), (636, 285), (618, 318), (597, 350), (572, 378), (545, 400), (515, 425))]
    face = [(0.30, S(0, 330)[1], S(640, 0)[0]), (0.32, S(0, 400)[1], S(570, 0)[0]), (0.62, S(0, 400)[1], S(650, 0)[0]), (0.62, S(0, 460)[1], S(610, 0)[0]),
            (0.88, S(0, 430)[1], S(710, 0)[0]), (0.85, S(0, 500)[1], S(655, 0)[0]), (0.55, S(0, 520)[1], S(560, 0)[0]), (0.55, S(0, 300)[1], S(690, 0)[0])]
    top = [(r[0], r[1]) for r in rim]
    y0, z0 = top[0]
    # lower border: from the corner to the cheek and under the skull (hidden in the neck)
    low = [(0.66, z0 + 0.06), (0.52, z0 + 0.15), (0.40, z0 + 0.18), (0.2, z0 + 0.25), (0.0, z0 + 0.3)]
    half = low[::-1][:-1] + low[:1] + top      # from the middle below to the top middle
    half = [(0.0, z0 + 0.3), (0.2, z0 + 0.25), (0.40, z0 + 0.18), (0.52, z0 + 0.15), (0.66, z0 + 0.06)] + top
    from dinokit.sdf import spline
    out, _ = spline(np.array([(a, b, 0.0) for a, b in half]), 120)
    out = out[:, :2]
    out[:, 0] = np.maximum(out[:, 0], 0)
    outline = np.vstack([out, (out * [-1, 1])[::-1]])
    ctrl = rim + mid + face
    return Sheet(ctrl, outline, [(0, 0.034), (0.06, 0.040), (0.25, 0.038), (0.6, 0.05), (1.0, 0.07)], smooth=1e-4, rim_k=0.034)


def leg(tab):
    """rows of px front, px back, py, y in, y out -> Tube rows"""
    r = []
    for pf, pb, py, yi, yo in tab:
        xf, z = S(pf, py)
        xb, _ = S(pb, py)
        r.append([(xf + xb) / 2, (yi + yo) / 2, z, (xf - xb) / 2, (xf - xb) / 2, (yo - yi) / 2, (yo - yi) / 2])
    return r


FORE = leg([(752, 905, 560, 0.42, 1.02), (745, 910, 600, 0.38, 1.05), (752, 915, 640, 0.33, 1.05), (768, 917, 680, 0.30, 1.02), (785, 919, 715, 0.27, 0.96), (802, 917, 745, 0.25, 0.90),
            (803, 911, 780, 0.25, 0.84), (803, 904, 815, 0.255, 0.80), (805, 898, 845, 0.255, 0.775), (806, 894, 870, 0.255, 0.77), (803, 893, 890, 0.25, 0.775)])
HIND = leg([(1195, 1365, 380, 0.05, 0.62), (1178, 1385, 430, 0.18, 0.93), (1166, 1398, 485, 0.26, 1.11), (1163, 1400, 540, 0.30, 1.20), (1175, 1390, 590, 0.33, 1.23), (1192, 1375, 640, 0.36, 1.21), (1208, 1368, 680, 0.38, 1.17),
            (1228, 1380, 725, 0.41, 1.12), (1254, 1389, 762, 0.43, 1.08), (1284, 1400, 795, 0.44, 1.05), (1301, 1403, 825, 0.45, 1.02), (1307, 1401, 855, 0.45, 1.01), (1306, 1403, 885, 0.44, 1.02)])

HORN = [P(462, 437, 0.315), P(430, 419, 0.345), P(400, 402, 0.41), P(350, 379.5, 0.51), P(300, 368, 0.575), P(250, 361, 0.60), P(200, 350, 0.585), P(165, 336, 0.55), P(138, 321, 0.505)]
HORN_R = [0.186, 0.168, 0.150, 0.121, 0.093, 0.069, 0.049, 0.030, 0.007]
NOSE = [P(292, 566, 0), P(280, 550, 0), P(264, 534, 0), P(248, 517, 0), P(237, 503, 0)]
NOSE_R = [(0.15, 0.115), (0.115, 0.098), (0.078, 0.07), (0.040, 0.038), (0.008, 0.008)]
EYE = P(446.5, 513, 0.322)
EYE_R = 0.056
EYE_AXIS = (0.58, 0.81, 0.05)

FORE_TOES = dict(c=S(832, 0)[0], y=0.505, rx=0.225, ry=0.205, ang=(-52, -14, 24, 62, 104), size=(0.070, 0.086, 0.086, 0.074, 0.050))
HIND_TOES = dict(c=S(1343, 0)[0], y=0.735, rx=0.240, ry=0.240, ang=(-30, 8, 48, 98), size=(0.082, 0.098, 0.098, 0.082))


# lower edge of the upper beak and the cheek fold in side.png
MOUTH_LINE = [S(px, py) for px, py in ((240, 700), (286, 676), (292, 667), (300, 661), (310, 656), (325, 649), (341, 641), (356, 641), (372, 647), (400, 632), (430, 614), (470, 600), (510, 596), (560, 610))]


# the open line between the beaks up to the corner of the mouth
SLIT = [(378, 648), (372, 647), (356, 641), (341, 641), (325, 649), (310, 656), (300, 661), (294, 669), (290, 682), (289, 706)]


class Trike:
    def __init__(self):
        self.body, self.skull, self.jaw = Loft(BODY), Loft(SKULL), Loft(JAW)
        self.frill = frill()
        self.horn = Tube([h + [r] for h, r in zip(HORN, HORN_R)], up=(0, 0, 1), n=60)
        self.nose = Tube([h + list(r) for h, r in zip(NOSE, NOSE_R)], up=(-1, 0, 1), n=40)
        self.fore, self.hind = Tube(FORE, n=120), Tube(HIND, n=120)
        self.toes = [self._toes(FORE_TOES), self._toes(HIND_TOES)]
        self.pads = [Ellipsoid([FORE_TOES["c"] - 0.0, 0.505, 0.05], [0.285, 0.245, 0.17]), Ellipsoid([HIND_TOES["c"] - 0.0, 0.735, 0.06], [0.305, 0.28, 0.19])]
        self.knobs = []
        fr = self.frill
        cen = np.array([S(660, 0)[0], 0, 2.55])
        for px, py, y in KNOBS:
            c = np.array(P(px, py, y))
            d2 = np.array([c[1], c[2] - 2.62])
            d2 /= np.linalg.norm(d2)
            e = 0.01
            q = c[1:] - d2 * 0.05
            x0 = fr.x_at(np.array([q[0], q[0] + e, q[0]]), np.array([q[1], q[1], q[1] + e]))
            gy, gz = (x0[1] - x0[0]) / e, (x0[2] - x0[0]) / e
            if y == 0:
                gy = 0
            n = np.array([1, -gy, -gz]) / np.sqrt(1 + gy * gy + gz * gz)
            d = np.array([gy * d2[0] + gz * d2[1], d2[0], d2[1]])
            d /= np.linalg.norm(d)
            b = np.array([x0[0], q[0], q[1]])
            s = 1.0 if y < 1.0 or py < 400 else 0.92
            r = lambda o, a, w: list(b + d * o * s) + [a * s, a * s, w * s, w * s]
            self.knobs.append(Tube([r(-0.015, 0.046, 0.090), r(0.010, 0.051, 0.093), r(0.040, 0.048, 0.078), r(0.072, 0.037, 0.050), r(0.093, 0.024, 0.028)], up=n, n=16, caps=(0.5, 0.9)))
        # muscles and bones under the skin: (tube rows, blend radius)
        self.jugal = Tube([P(490, 552, 0.36) + [0.13, 0.11], P(520, 572, 0.475) + [0.125, 0.085], P(535, 594, 0.540) + [0.085, 0.062], P(540, 604, 0.562) + [0.055, 0.045]], n=16)
        e = np.array(EYE)
        a = np.array(EYE_AXIS) / np.linalg.norm(EYE_AXIS)
        f = np.cross([0, 0, 1], a)
        f = -f / np.linalg.norm(f)                    # toward the snout
        u = np.cross(a, f) * (1 if np.cross(a, f)[2] > 0 else -1)
        self.eye_frame = (e, a, f, u)
        arc = lambda deg, R, off: list(e + (f * np.cos(np.radians(deg)) * 1.12 + u * np.sin(np.radians(deg))) * R + a * off)
        self.brow = Tube([arc(195, 0.165, -0.035) + [0.022], arc(150, 0.165, 0.0) + [0.036], arc(105, 0.160, 0.018) + [0.044], arc(60, 0.160, 0.012) + [0.042], arc(15, 0.165, -0.005) + [0.034], arc(-25, 0.17, -0.035) + [0.022]], up=(0, 1, 0), n=24)
        self.orbit = Ellipsoid(list(e - a * 0.055), [0.125, 0.105, 0.115], R=np.stack([f, a, u], 1))
        self.lids = Ellipsoid(list(e), [EYE_R + 0.013] * 3)
        self.ball = Ellipsoid(list(e), [EYE_R + 0.0015] * 3)
        self.slit = Ellipsoid(list(e + a * 0.06 + u * 0.004), [0.058, 0.09, 0.034], R=np.stack([f, a, u], 1))
        self.nostril = Tube([P(311, 599, 0.20) + [0.040, 0.034], P(314, 600, 0.13) + [0.034, 0.030], P(326, 602, 0.09) + [0.022]], up=(0, 0, 1), n=10)
        self.nosrim = Ellipsoid(P(311, 599, 0.168), [0.068, 0.030, 0.062])
        ha = np.array(P(430, 418, 0.345)) - np.array(P(462, 442, 0.315))
        self.hornboss = Ellipsoid(P(474, 450, 0.29), [0.235, 0.21, 0.225])
        self.hornring = ring(P(453, 435, 0.323), ha, 0.176, 0.034, squash=1.5)
        self.nosering = ring(P(289, 561, 0), np.array(NOSE[1]) - np.array(NOSE[0]), (0.098, 0.126), 0.022, squash=1.5)
        self.noseboss = Ellipsoid(P(300, 572, 0), [0.17, 0.14, 0.085], R=_rotY(-32))
        self.beak = Tube([P(322, 596, 0) + [0.20, 0.20, 0.175, 0.175], P(296, 606, 0) + [0.165, 0.165, 0.165, 0.165], P(281, 630, 0) + [0.150, 0.115, 0.152, 0.152],
                          P(279, 655, 0) + [0.105, 0.080, 0.122, 0.122], P(282, 680, 0) + [0.055, 0.035, 0.055, 0.055], P(286, 699, 0) + [0.012, 0.010, 0.014, 0.014]], up=(1, 0, 0), n=40, caps=(0.6, 1))
        self.zygoma = Tube([P(405, 552, 0.235) + [0.10, 0.085], P(440, 556, 0.32) + [0.125, 0.10], P(475, 556, 0.385) + [0.14, 0.105], P(512, 558, 0.42) + [0.13, 0.11]], up=(0, 0, 1), n=16)
        self.cheek = Tube([P(376, 646, 0.150) + [0.065, 0.070], P(405, 630, 0.225) + [0.12, 0.095], P(440, 618, 0.305) + [0.165, 0.115], P(485, 616, 0.36) + [0.185, 0.115], P(540, 624, 0.34) + [0.17, 0.12]], up=(0, 0, 1), n=24)
        self.muscles = [
            (Tube([P(800, 420, 0.62) + [0.22, 0.12], P(822, 500, 0.80) + [0.27, 0.16], P(838, 570, 0.87) + [0.30, 0.17]], n=16), 0.25),            # scapula and deltoid
            (Tube([P(890, 560, 0.80) + [0.16, 0.15], P(902, 640, 0.80) + [0.15, 0.15], P(902, 715, 0.72) + [0.075, 0.085]], n=16), 0.15),       # triceps to the elbow
            (Tube([P(1255, 390, 0.50) + [0.34, 0.24], P(1250, 470, 0.80) + [0.38, 0.26], P(1255, 570, 0.96) + [0.30, 0.22]], n=16), 0.3),         # hip and thigh
            (Tube([P(1385, 480, 0.36) + [0.22, 0.2], P(1366, 560, 0.55) + [0.17, 0.2], P(1350, 640, 0.72) + [0.12, 0.16]], n=16), 0.25),        # caudofemoral / hamstring mass
            (Ellipsoid(P(1240, 690, 0.90), [0.17, 0.17, 0.20]), 0.18),                                                                          # knee
            (Ellipsoid(P(1378, 790, 0.76), [0.10, 0.13, 0.16]), 0.12),                                                                          # heel
        ]
        from scipy.interpolate import PchipInterpolator
        ml = np.array(MOUTH_LINE)[::-1]
        self.mouth_x = (ml[0, 0], ml[-1, 0])
        self.mouth_tab = T(PchipInterpolator(ml[:, 0], ml[:, 1])(np.linspace(*self.mouth_x, 256)))
        self.slit_line = T([S(*q) for q in SLIT])
        self.cav = Loft([[S(px, 0)[0], S(0, a)[1], S(0, b)[1], w, 0.5] for px, a, b, w in
                         ((322, 646, 660, 0.02), (330, 632, 668, 0.06), (345, 622, 672, 0.085), (372, 616, 672, 0.11), (400, 604, 664, 0.13), (440, 588, 652, 0.15), (480, 580, 640, 0.14), (515, 585, 625, 0.09), (530, 600, 612, 0.02))], defn=2.6)
        self.tongue = Tube([P(505, 640, 0) + [0.05, 0.08], P(470, 640, 0) + [0.055, 0.085], P(420, 652, 0) + [0.055, 0.075], P(372, 663, 0) + [0.045, 0.055], P(343, 664, 0) + [0.025, 0.030]], up=(0, 0, 1), n=20)
        F = lambda pts, w, d, **k: Fold([S(*q) for q in pts], w, d, **k)
        self.folds = [
            F([(752, 672), (768, 628), (806, 603), (850, 597), (888, 612), (912, 655), (917, 700)], 0.035, 0.028, minimum=0.45, lip=0.012),
            F([(735, 640), (752, 600), (800, 574), (860, 572), (905, 598), (930, 645)], 0.030, 0.016, minimum=0.45),
            F([(1186, 345), (1172, 400), (1168, 470), (1172, 560), (1186, 630), (1212, 690)], 0.040, 0.034, minimum=0.45, lip=-0.010),
            F([(1160, 380), (1150, 470), (1152, 560), (1140, 640), (1080, 690)], 0.035, 0.016, minimum=0.45),
            F([(1412, 455), (1412, 520), (1398, 590), (1376, 650)], 0.040, 0.026, minimum=0.25),
            F([(925, 480), (935, 560), (935, 640), (925, 700)], 0.035, 0.014, minimum=0.45),
            F([(1200, 672), (1235, 664), (1275, 640), (1330, 628)], 0.030, 0.014, minimum=0.5),
            F([(792, 742), (830, 738), (880, 744), (915, 760)], 0.028, 0.016, minimum=0.2),
            F([(770, 844), (850, 850), (930, 844)], 0.022, 0.014, minimum=0.0, ends=0.05), F([(770, 866), (850, 872), (930, 864)], 0.020, 0.012, minimum=0.0, ends=0.05),
            F([(1265, 834), (1350, 842), (1440, 832)], 0.022, 0.014, minimum=0.0, ends=0.05), F([(1265, 860), (1350, 866), (1440, 856)], 0.020, 0.012, minimum=0.0, ends=0.05),
            F([(702, 470), (712, 560), (706, 640), (690, 690)], 0.030, 0.018, minimum=0.2), F([(672, 520), (676, 600), (664, 668)], 0.026, 0.014, minimum=0.15),
            F([(738, 420), (750, 520), (742, 620)], 0.032, 0.018, minimum=0.3), F([(640, 560), (640, 620), (628, 664)], 0.024, 0.012, minimum=0.1),
        ]
        self.mouth = [P(286, 668, 0), P(296, 663, 0), P(310, 657, 0), P(325, 650, 0), P(341, 642, 0), P(356, 642, 0), P(372, 648, 0)]

    def _toes(self, t):
        out = []
        for a, s in zip(t["ang"], t["size"]):
            r = np.radians(a)
            d = np.array([np.cos(r), np.sin(r) * 0.95, 0])
            e = np.array([t["c"] + d[0] * t["rx"], t["y"] + d[1] * t["ry"], 0])
            k = np.array([t["c"] + d[0] * t["rx"] * 0.40, t["y"] + d[1] * t["ry"] * 0.45, 0.30])
            m = np.array([t["c"] + d[0] * t["rx"] * 0.80, t["y"] + d[1] * t["ry"] * 0.80, s * 2.0])
            c0 = e + d * s * 0.02 + [0, 0, s * 1.22]                      # cuticle
            digit = Tube([list(k) + [s * 1.0], list(m) + [s * 1.06], list(c0) + [s * 1.00, s * 1.08]], up=(0, 0, 1), n=18, caps=(1, 0.55))
            h0, h1 = e - d * s * 0.10 + [0, 0, s * 1.15], e + d * s * 0.98 + [0, 0, -s * 0.05]
            hoof = Tube([list(h0) + [s * 0.80, s * 0.96], list(h0 * 0.62 + h1 * 0.38 + d * s * 0.06) + [s * 0.84, s * 1.00], list(h0 * 0.25 + h1 * 0.75) + [s * 0.66, s * 0.90], list(h1) + [s * 0.40, s * 0.62]], up=(0, 0, 1), n=18, caps=(0.5, 0.8))
            out.append((digit, hoof, s, e, d))
        return out

    # ------------------------------------------------------------ parts
    def head_parts(self, p, q, eps=0.0):
        sk = self.skull(p)
        sk = smin(sk, self.zygoma(q), 0.12)
        sk = smin(sk, self.hornboss(q), 0.17)
        sk = smin(sk, self.orbit(q), 0.09)
        sk = smin(sk, self.brow(q), 0.05)
        sk = smin(sk, self.jugal(q), 0.10)
        sk = smin(sk, self.noseboss(p), 0.08)
        sk = smin(sk, self.nosrim(q), 0.05)
        sk = smin(sk, self.hornring(q), 0.09)
        sk = smin(sk, self.nosering(p), 0.07)
        sk = smin(sk, self.beak(p), 0.035)
        return sk

    def skin(self, p):
        q = left(p, 0.015)
        d = self.body(p)
        for m, k in self.muscles[:2]:
            d = smin(d, m(q), k)
        d = smin(d, self.fore(q), 0.16)
        hip = self.hind(q)
        for m, k in self.muscles[2:]:
            hip = smin(hip, m(q), k)
        d = smin(d, hip, 0.16)
        for toes, pad in zip(self.toes, self.pads):
            f = pad(q)
            for dig, _, s, _, _ in toes:
                f = smin(f, dig(q), 0.05)
            d = smin(d, f, 0.10)
        fr = self.frill(p)
        head = self.head_parts(p, q)
        jaw = smin(self.jaw(p), self.cheek(q), 0.10)
        head = smin(head, self.cheek(q), 0.07)
        head = smin(head, fr, 0.16)
        d = smin(d, smin(jaw, self.body(p) + 0.02, 0.1), 0.1)
        d = smin(d, head, 0.10)
        return d

    def head_horn(self, p):
        q = left(p)
        d = torch.minimum(self.horn(q), self.nose(p))
        for k in self.knobs:
            d = torch.minimum(d, k(q))
        return torch.minimum(d, self.beak(p))

    def horny(self, p):
        """horns, beak, knobs, hooves (sharper joints with the skin)"""
        q = left(p)
        d = self.head_horn(p)
        for toes in self.toes:
            for _, h, *_ in toes:
                d = torch.minimum(d, h(q))
        return d

    def z_mouth(self, x):
        t = self.mouth_tab
        u = ((x - self.mouth_x[0]) / (self.mouth_x[1] - self.mouth_x[0]) * (len(t) - 1)).clamp(0, len(t) - 1.001)
        i = u.long()
        return t[i] + (t[i + 1] - t[i]) * (u - i)

    def details(self, p, d):
        """folds drawn on the side picture, tubercles along the back"""
        q = left(p)
        for f in self.folds:
            d = d + f(q)
        x, y, z = p.unbind(1)
        zt = self.body.tab[(((x - self.body.x0) / (self.body.x1 - self.body.x0)).clamp(0, 0.999) * self.body.n).long(), 0]
        m = (x > -3.2) & (x < 2.35) & (y.abs() < 0.3) & (z > zt)
        if m.any():
            u = x / 0.125
            k = torch.round(u)
            size = 0.60 + 0.25 * torch.sin(k * 12.9898) + ((x + 3.2) / 2.0).clamp(0, 1) * 0.35
            g = ((u - k) * 0.125 / 0.050) ** 2 + (y / 0.050) ** 2
            d = torch.where(m, d - 0.017 * size * torch.exp(-g), d)
        return d

    def __call__(self, p):
        q = left(p)
        d = self.details(p, self.skin(p))
        e, a, *_ = self.eye_frame
        if float((p.max(0)[0][0])) > 3.4:                       # the face
            lid = self.lids(q)
            d = smin(d, lid, 0.022)
            d = carve(d, self.nostril(q), 0.02)
            d = smin(d, self.horny(p), 0.012)
            d = carve(d, self.ball(q), 0.002)
            d = carve(d, self.slit(q), 0.012)
            d = torch.where(p[:, 0] > P(400, 0, 0)[0], carve(d, self.slit_dist(p), 0.006), d)
            d = carve(d, self.cavity(p), 0.02)
        else:
            d = smin(d, self.horny(p), 0.012)
        d = smax(d, -p[:, 2], 0.02)            # flat soles
        return d

    def slit_dist(self, p):
        """the gap between the beaks rises toward the middle, so that nobody looks through the head from the side"""
        q = p.clone()
        y = p[:, 1].abs()
        rise = 0.45 * (0.125 - y).clamp(min=0) * ((P(292, 0, 0)[0] - p[:, 0]) / 0.05).clamp(0, 1)
        q[:, 2] = p[:, 2] - rise
        return plane_dist(q, self.slit_line) - 0.0052

    def solid(self, p):
        """head without mouth, eye and nostril openings"""
        return smin(self.skin(p), self.head_horn(p), 0.012)

    def cavity(self, p):
        c = self.cav(p)
        x, y, z = p.unbind(1)
        c = smax(c, -(self.tongue(p)), 0.02)
        return c


def _rotY(deg):
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


BOX = ([-3.45, -1.5, -0.03], [5.75, 1.5, 3.75])


def build():
    return Trike()
