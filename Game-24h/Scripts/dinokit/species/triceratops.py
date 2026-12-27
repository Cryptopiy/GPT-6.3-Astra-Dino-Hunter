"""Triceratops: base volume. Numbers were read off the pictures: S() = pixels of References/dinos/triceratops/side.png."""
import numpy as np
from curves import curve

NAME = "Triceratops"; FOLDER = "triceratops"
PPM, OX, GZ = 178.8, 1040.0, 797.0          # side.png: pixels per metre, pixel column of the hips, pixel row of the ground


def S(px, py=None):
    x = (OX - np.asarray(px, float)) / PPM
    return x if py is None else np.stack([x, (GZ - np.asarray(py, float)) / PPM], -1)


def P3(px, py, y): return np.array([(OX - px) / PPM, y, (GZ - py) / PPM])


def cx(tab, col=1, z=False):
    """table column over side.png px -> function of X (z: value is a pixel row)"""
    t = np.array([[a[0], a[col]] for a in tab], float)
    return curve(S(t[:, 0]), (GZ - t[:, 1]) / PPM if z else t[:, 1])


TORSO_TOP = [(380, 372), (400, 352), (440, 330), (480, 305), (520, 288), (560, 273), (590, 262), (640, 245), (700, 231), (760, 226), (820, 223), (880, 224), (940, 230), (1000, 243), (1060, 266), (1120, 295),
             (1180, 327), (1240, 362), (1300, 395), (1360, 425), (1420, 452), (1480, 475), (1540, 493), (1600, 512), (1630, 523), (1646, 531)]
TORSO_BOT = [(380, 520), (400, 533), (440, 543), (470, 553), (500, 570), (540, 590), (580, 600), (640, 606), (700, 608), (760, 612), (820, 612), (880, 606), (930, 597), (980, 583), (1040, 564), (1090, 548),
             (1130, 530), (1180, 524), (1240, 521), (1300, 521), (1360, 523), (1420, 525), (1480, 527), (1540, 529), (1600, 532), (1646, 535)]
#            px, half width, widest row, exponent upper half, lower half
TORSO_W = [(380, .34, 440, 2.0, 2.0), (420, .46, 440, 2.0, 2.0), (460, .56, 440, 2.0, 2.0), (520, .70, 436, 2.0, 2.0), (580, .84, 432, 1.95, 2.1), (640, .96, 430, 1.95, 2.2), (700, 1.06, 432, 1.95, 2.25),
           (760, 1.12, 435, 1.95, 2.3), (820, 1.15, 438, 1.95, 2.3), (880, 1.12, 438, 1.95, 2.3), (930, 1.05, 432, 1.95, 2.25), (1000, .93, 415, 1.95, 2.1), (1040, .84, 408, 1.9, 2.0), (1080, .74, 405, 1.9, 2.0),
           (1120, .63, 405, 1.9, 2.0), (1180, .49, 415, 1.9, 2.0), (1240, .38, 435, 1.9, 2.0), (1300, .305, 453, 1.9, 2.0), (1360, .24, 472, 1.9, 2.0), (1420, .175, 488, 1.9, 2.0), (1480, .12, 501, 1.9, 2.0),
           (1540, .078, 511, 2.0, 2.0), (1600, .043, 522, 2.0, 2.0), (1646, .008, 533, 2.0, 2.0)]


def zc(rows, col):
    t = np.array([[(GZ - r[0]) / PPM, r[col]] for r in rows], float)
    return curve(t[:, 0], t[:, 1])


# row, front px, back px, inner y, outer y, exponent
FORE = [(290, 578, 658, .42, .76, 2.0), (340, 568, 660, .42, .88, 2.0), (400, 560, 660, .46, .97, 2.0), (450, 545, 668, .45, 1.01, 2.1), (480, 542, 673, .45, 1.02, 2.1), (510, 546, 682, .45, 1.02, 2.2), (540, 555, 692, .46, 1.01, 2.2),
        (570, 570, 699, .47, 1.0, 2.2), (600, 583, 702, .48, .985, 2.2), (620, 591, 700, .49, .97, 2.2), (640, 592, 696, .50, .955, 2.2), (680, 591, 687, .52, .94, 2.2), (700, 590, 681, .53, .93, 2.2), (720, 589, 679, .53, .935, 2.2),
        (735, 586, 679, .52, .945, 2.2), (750, 578, 680, .505, .97, 2.2), (765, 568, 682, .49, .99, 2.3), (780, 561, 684, .475, 1.01, 2.4), (792, 558, 685, .47, 1.015, 2.5), (797, 562, 682, .49, .995, 2.5)]
HIND = [(262, 965, 1095, .38, .80, 2.0), (300, 948, 1108, .38, .92, 2.0), (340, 930, 1120, .38, 1.02, 2.0), (400, 917, 1130, .40, 1.09, 2.1), (450, 920, 1130, .40, 1.12, 2.1), (500, 935, 1112, .42, 1.13, 2.1), (540, 950, 1098, .44, 1.125, 2.1),
        (570, 959, 1101, .46, 1.12, 2.1), (600, 977, 1108, .47, 1.10, 2.1), (630, 1000, 1110, .49, 1.06, 2.1), (660, 1020, 1113, .51, 1.01, 2.1), (680, 1029, 1120, .53, .985, 2.2), (700, 1031, 1122, .54, .97, 2.2), (720, 1031, 1119, .55, .965, 2.2),
        (740, 1028, 1121, .54, .97, 2.2), (755, 1020, 1125, .52, .985, 2.2), (770, 1012, 1128, .50, 1.01, 2.3), (785, 1006, 1130, .48, 1.03, 2.4), (792, 1005, 1130, .475, 1.035, 2.5), (797, 1009, 1127, .495, 1.015, 2.5)]

SK_TOP = [(133, 462), (140, 450), (150, 441), (165, 430), (190, 414), (208, 401), (231, 386), (245, 368), (260, 352), (285, 338), (320, 325), (358, 316), (400, 326), (440, 345)]
SK_BOT = [(133, 492), (150, 500), (165, 506), (200, 520), (222, 545), (231, 548), (260, 545), (285, 543), (338, 532), (385, 530), (440, 538)]
SK_W = [(133, .05, 478, 2.2, 2.2), (140, .10, 477, 2.2, 2.2), (150, .14, 475, 2.2, 2.2), (165, .175, 472, 2.2, 2.2), (182, .205, 468, 2.2, 2.1), (208, .245, 462, 2.3, 2.0), (231, .275, 460, 2.5, 2.1), (260, .315, 445, 2.9, 2.2),
        (300, .375, 428, 3.1, 2.2), (330, .42, 420, 3.0, 2.2), (370, .45, 425, 2.4, 2.0), (400, .47, 430, 2.2, 2.0), (440, .50, 435, 2.0, 2.0)]
UB_TOP = [(123, 490), (126, 478), (131, 466), (140, 455), (152, 452), (170, 455), (190, 468), (215, 490), (225, 500)]
UB_BOT = [(123, 506), (127, 524), (133, 538), (140, 548), (148, 557), (152, 560), (156, 549), (160, 536), (166, 526), (181, 521), (200, 511), (215, 505), (225, 507)]
UB_W = [(123, .015, 498, 2, 1.7), (127, .055, 500, 2, 1.7), (133, .09, 503, 2, 1.7), (140, .12, 505, 2, 1.7), (152, .155, 505, 2, 1.8), (170, .19, 505, 2, 2.2), (190, .215, 503, 2, 2.4), (215, .24, 500, 2, 2.4), (225, .245, 503, 2, 2.4)]
LB_TOP = [(157, 536), (163, 529), (181, 523), (200, 513), (215, 507), (235, 505)]
LB_BOT = [(157, 541), (163, 546), (172, 550), (185, 554), (205, 556), (220, 554), (235, 549)]
LB_W = [(157, .02, 538, 2, 2), (163, .075, 536, 2, 2), (172, .12, 535, 2, 2), (185, .16, 533, 2, 2), (205, .20, 530, 2, 2), (220, .225, 527, 2, 2), (235, .24, 525, 2, 2)]

HORN = ([P3(332, 345, .285), P3(316, 322, .315), P3(288, 288, .375), P3(246, 263, .49), P3(192, 244, .64), P3(154, 230, .745), P3(116, 219, .84)], [.185, .172, .135, .103, .077, .050, .010])
NOSE = ([P3(178, 438, 0), P3(158, 424, 0), P3(139, 405, 0), P3(126, 389, 0), P3(119, 377, 0)], [.175, .145, .085, .045, .012])
RIM = [(512, 183, 0), (516, 185, .20), (526, 194, .40), (540, 214, .60), (551, 240, .76), (560, 269, .87), (565, 300, .94), (564, 332, .96), (555, 362, .94), (538, 390, .89), (512, 414, .82), (481, 431, .74), (455, 438, .66), (430, 428, .575), (410, 412, .51)]
ROOT = [(350, 318, 0), (356, 320, .10), (364, 325, .20), (372, 333, .29), (380, 343, .35), (386, 354, .395), (391, 366, .425), (394, 378, .44), (396, 388, .45), (398, 396, .455), (399, 402, .46), (399, 407, .46), (398, 410, .46), (396, 411, .455), (394, 410, .45)]
ORBIT = P3(301, 392, .300)      # bump of the socket in the base volume
# The axis is unchanged. Set the centre behind both orbital surfaces (the
# high-resolution projection moved the surface inwards 7-59 mm along this axis).
EYE = np.array([4.128, .292, 2.264]); EYE_R = .062; EYE_AXIS = np.array([.50, .86, .06]) / np.linalg.norm([.50, .86, .06])      # where the left eye looks
FORE_C = (P3(622, 797, .745), .355, .275); HIND_C = (P3(1068, 797, .757), .36, .285)
FORE_T = [(-57, .9), (-27, 1.0), (4, 1.08), (40, 1.0), (82, .85)]           # toe angle (0 = forward, + = outward), size
HIND_T = [(-42, .95), (-8, 1.08), (28, 1.05), (68, .9)]


def frill_surface(nu=60, nr=24, bulge=.07):
    rim = np.array([P3(*r) for r in RIM]); root = np.array([P3(*r) for r in ROOT])
    from scipy.interpolate import make_interp_spline
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rim, axis=0), axis=1))]; t /= t[-1]
    u = np.linspace(0, 1, nu)
    R = make_interp_spline(t, rim, 3)(u); Q = make_interp_spline(t, root, 3)(u)
    r = np.linspace(0, 1, nr)[None, :, None]
    X = Q[:, None] * (1 - r) + R[:, None] * r
    du = np.gradient(X, axis=0); dr = np.gradient(X, axis=1); n = np.cross(du, dr); n /= np.linalg.norm(n, axis=2, keepdims=True)
    n *= np.sign(-n[..., :1] + 1e-9)                                                    # towards the back
    b = bulge * (np.sin(np.pi * r) ** 1.0) * (0.6 + 0.4 * np.sin(np.pi * u))[:, None, None]
    X = X + n * b
    th = np.interp(np.linspace(0, 1, nr), [0, .3, .8, .95, 1], [.085, .055, .036, .03, .022])[None] * np.ones((nu, 1))
    return X, th, R


def build(h=0.012):
    import torch; from sdf import Model, loft_x, loft_z, ellipsoid, tube, shell
    M = Model(lo=(-3.6, -.05), hi=(5.4, 3.65), ymax=1.25, h=h)
    tb = lambda a, b, w, cap=.05: loft_x(cx(a, z=True), cx(b, z=True), cx(w), cx(w, 2, True), cx(w, 3), cx(w, 4), rng=(S(w[-1][0]), S(w[0][0])), cap=cap)
    M.add("torso", tb(TORSO_TOP, TORSO_BOT, TORSO_W, (.05, .30)), ((S(1646), 0, .9), (S(382), 1.2, 3.25)), 0)
    col = lambda r: loft_z(*(lambda f, b: (lambda z: S(f(z)), lambda z: S(b(z))))(zc(r, 1), zc(r, 2)), zc(r, 3), zc(r, 4), zc(r, 5), rng=(-1, (GZ - r[0][0]) / PPM), cap=.55)
    kf = lambda x, y, z: .05 + .16 * ((z - 1.2) / .6).clamp(0, 1) + .14 * ((z - 1.8) / .7).clamp(0, 1)
    M.add("foreleg", col(FORE), ((S(705), .4, .0), (S(535), 1.05, 2.75)), kf)
    M.add("hindleg", col(HIND), ((S(1135), .35, .0), (S(910), 1.15, 2.95)), kf)
    # joints and muscles
    M.add("foreleg", ellipsoid(P3(672, 598, .74), (.15, .19, .20)), ((1.7, .4, .8), (2.4, 1.0, 1.5)), .15)      # elbow
    M.add("hindleg", ellipsoid(P3(990, 562, .79), (.19, .28, .28)), ((.0, .4, .9), (.6, 1.1, 1.7)), .18)        # knee
    M.add("hindleg", ellipsoid(P3(1098, 695, .755), (.12, .15, .17)), ((-.6, .5, .2), (-.1, 1.0, .9)), .10)      # heel tendon
    for tag, (c, rx, ry), toes in (("foreleg", FORE_C, FORE_T), ("hindleg", HIND_C, HIND_T)):
        for a, s in toes:
            d = np.array([np.cos(np.radians(a)), np.sin(np.radians(a)), 0]); e = np.array([rx * d[0], ry * d[1], 0])
            t = tube([c + e * .35 + [0, 0, .26], c + e * .78 + [0, 0, .17], c + e * 1.05 + [0, 0, .095 * s]], [.14 * s, .125 * s, .105 * s])
            M.add(tag, t, t.box, .06, raw=True)
        M.add(tag, lambda x, y, z: .012 - z, ((c[0] - .6, 0, -.05), (c[0] + .6, 1.25, .05)), 0, raw=True) if False else None
        for a, s in toes:
            d = np.array([np.cos(np.radians(a)), np.sin(np.radians(a)), 0]); e = np.array([rx * d[0], ry * d[1], 0])
            p = c + e * 1.03
            t = tube([p + d * .0 + [0, 0, .120 * s], p + d * .065 * s + [0, 0, .098 * s], p + d * .118 * s + [0, 0, .032]], [.066 * s, .070 * s, .030 * s])
            M.add("nail", t, t.box, .006, raw=True)
    # ---- head
    M.add("skull", tb(SK_TOP, SK_BOT, SK_W, (.35, .04)), ((S(440), 0, 1.35), (S(133), .55, 2.75)), .16)
    M.add("beak_up", tb(UB_TOP, UB_BOT, UB_W, .02), ((S(225), 0, 1.3), (S(123), .27, 1.98)), .03)
    M.add("beak_low", tb(LB_TOP, LB_BOT, LB_W, .02), ((S(235), 0, 1.3), (S(157), .27, 1.7)), .008)
    X, th, R = frill_surface()
    f = shell(X, th); M.add("frill", f, f.box, .13, raw=True)
    n = np.linalg.norm(np.diff(R, axis=0), axis=1); t = np.r_[0, np.cumsum(n)]
    cen = X[:, -4]; out = R - cen; out /= np.linalg.norm(out, axis=1, keepdims=True)
    for q in np.linspace(.085, t[-1] - .36, 13):
        i = int(np.argmin(abs(t - q))); tn = np.gradient(R, axis=0)[i]; tn /= np.linalg.norm(tn); o = out[i] - tn * (out[i] @ tn); o /= np.linalg.norm(o)
        b = np.cross(tn, o); Rm = np.stack([tn, o, b])
        M.add("scute", ellipsoid(R[i] + o * .012, (.066, .092, .043), Rm), (R[i] - .13, R[i] + .13), .02)
    j = tube([P3(335, 432, .40), P3(358, 455, .46), P3(380, 478, .53)], [.13, .10, .055]); M.add("skull", j, j.box, .14, raw=True)      # cheek horn
    M.add("skull", ellipsoid(P3(318, 356, .33), (.26, .16, .17)), ((3.7, .1, 2.2), (4.5, .6, 2.8)), .16)                                   # brow
    M.add("skull", ellipsoid(ORBIT + [-.02, .0, 0], (.17, .105, .145)), (ORBIT - .28, ORBIT + .28), .13)                                           # orbit
    hr = tube(*HORN); M.add("horn", hr, hr.box, .015, raw=True)
    ns = tube(*NOSE); M.add("nosehorn", lambda x, y, z: ns(x, y / .66, z) * .8, ns.box, .015, raw=True)
    M.cut("nostril", ellipsoid(P3(182, 463, .205), (.045, .06, .05)), (P3(182, 463, .205) - .15, P3(182, 463, .205) + .15), .025)
    # flat soles
    s = M._block(((-9, 0, -9), (9, 9, .1)), 0); z = M.ax[2][s[2]][None, None, :]
    M.F[s] = torch.maximum(M.F[s], -z)
    return M


# ---- skeleton (side.png pixels, y in metres) -------------------------------------------------------------------
RIG = dict(
    mass_kg=7500,
    spine=[("hips", 1040, 395), ("spine_01", 972, 338), ("spine_02", 875, 320), ("spine_03", 775, 320), ("spine_04", 675, 338), ("neck_01", 585, 372), ("neck_02", 525, 396), ("neck_03", 466, 410), ("head", 405, 412)],
    tail=[(1110, 400), (1175, 420), (1238, 441), (1298, 459), (1356, 474), (1411, 488), (1464, 499), (1514, 508), (1561, 517), (1605, 525)],
    fore=[("shoulder", 610, 345, .52), ("upperarm", 582, 462, .66), ("lowerarm", 666, 592, .74), ("hand", 634, 732, .74), ("finger", 604, 783, .745)],
    hind=[("thigh", 1040, 395, .60), ("shin", 992, 572, .78), ("foot", 1086, 704, .757), ("toes", 1040, 780, .757)],
    jaw=(362, 474, 0), throat=(430, 520, 0), belly=(835, 545, 0),
    markers={"snout": ("head", 124, 500, 0), "mouth": ("jaw", 165, 535, 0), "tail_tip": ("tail_10", 1646, 533, 0), "nostril": ("head", 180, 463, .20), "horn_l": ("head", 116, 219, .70), "horn_r": ("head", 116, 219, -.70),
             "nose_horn": ("head", 118, 376, 0), "frill_top": ("head", 490, 172, 0), "fingertip_l": ("finger_l", 548, 793, .75), "fingertip_r": ("finger_r", 548, 793, -.75), "toetip_l": ("toes_l", 992, 793, .72), "toetip_r": ("toes_r", 992, 793, -.72),
             "heel_l": ("foot_l", 1128, 795, .757), "heel_r": ("foot_r", 1128, 795, -.757), "handheel_l": ("hand_l", 683, 795, .745), "handheel_r": ("hand_r", 683, 795, -.745)},
)


PADS = {"fore":(.091,.331), "hind":(.131,.433)}
SKIN = dict(fore=dict(first=1, sure=.50, free=.95, reach=.8), hind=dict(first=0, sure=.55, free=1.15, reach=.9), neck_soft=.45)


def jaw_mask(P, part, names):
    """1 = moves with the lower jaw. Sharp at the lips (same line as the cut), a wide soft blend in the cheeks behind the mouth corner."""
    from game import poly_sdf, inside
    ln = np.array([P3(a, b, 0)[[0, 2]] for a, b in MOUTH_LINE]); pj = np.array([P3(a, b, 0)[[0, 2]] for a, b in MOUTH_LINE + JAW_POLY])
    d, _ = poly_sdf(P[:, 0], P[:, 2], ln); front = np.where(inside(P[:, 0], P[:, 2], pj), d, -d)
    ck = CHEEK; f = curve(S([a for a, _ in ck]), [(GZ - b) / PPM for _, b in ck]); x = P[:, 0]
    xc, xj = S(ck[0][0]), S(RIG["jaw"][0]); t = np.clip((xc - x) / (xc - xj), 0, 1); s = np.where(x > xc, front, f(x) - P[:, 2])
    w = .008 + .34 * t; m = np.clip(s / w + .5 - .35 * t, 0, 1); m = m * m * (3 - 2 * m)
    m *= np.clip(1.25 - 1.25 * t, 0, 1) ** .8
    up = np.isin(part, [names.index(q) for q in ("horn", "nosehorn", "frill", "scute", "nostril") if q in names])
    return np.where(up, 0, m) * (x > xj)

# ---- pictures ---------------------------------------------------------------------------------------------------
# clay colours of the guide pictures (linear)
CLAY = {"horn": (.45, .36, .24), "nosehorn": (.45, .36, .24), "scute": (.48, .36, .25), "nail": (.05, .045, .045), "beak_up": (.055, .05, .05), "beak_low": (.055, .05, .05), "frill": (.26, .15, .085)}
_F = ["side_nearlegs", "front"]
PAINT = {
    "front": dict(view="front", sq=True, refs=["side_nearlegs", "sheet_front"], what="The animal is seen exactly from the front, orthographic."),
    "back": dict(view="back", sq=True, refs=["side_nearlegs", "sheet_back2"], what="The animal is seen exactly from behind, orthographic. We see the back of the feet: round soft heel pads without nails. The back side of the frill is plain grey brown."),
    "q40": dict(yaw=42, pitch=8, refs=["side_nearlegs", "sheet_front"], what="Three quarter view from the front left, orthographic."),
    "q140": dict(yaw=138, pitch=12, refs=["side_nearlegs", "sheet_back2"], what="Three quarter view from behind left, orthographic."),
    "top": dict(view="top", refs=["side_nearlegs", "top"], what="The animal is seen exactly from above, snout left, orthographic. A crest of small pale orange tipped scales runs along the backbone."),
    "belly": dict(yaw=90, pitch=-42, refs=["side_nearlegs", "bottom"], what="View from below at its left side, orthographic: belly with long soft creases, inner sides of the right legs, foot soles as soft pads."),
    # close-ups
    "h45": dict(yaw=45, pitch=4, at=(4.0, .10, 2.40), w=3.15, sq=True, refs=["head_side", "sheet_front"], what="Close-up of the head in three quarter view from the front left; the neck and shoulder run out of the frame."),
    "hfront": dict(yaw=0, pitch=0, at=(4, 0, 2.42), w=2.45, sq=True, refs=["sheet_front", "head_side"], what="Close-up of the head exactly from the front; body and legs run out of the frame."),
    "hback": dict(yaw=148, pitch=18, at=(3.1, .15, 2.55), w=2.6, sq=True, refs=["frill_back", "side_nearlegs"], what="View from behind left on the back side of the frill, the neck and the shoulders. The back of the frill has plain grey brown skin with small scales and shallow blood vessel grooves."),
    "ffoot": dict(yaw=48, pitch=12, at=(2.36, .77, .44), w=1.25, sq=True, refs=["side_nearlegs", "hindfoot_34"], what="Close-up of the left FORE FOOT and lower fore leg from the front left, five toes with dark blunt hooves."),
    "hfoot": dict(yaw=48, pitch=12, at=(-.02, .78, .44), w=1.25, sq=True, refs=["hindfoot_34", "side_nearlegs"], what="Close-up of the left HIND FOOT and lower hind leg from the front left, four toes with dark blunt hooves."),
    "inner": dict(yaw=-90, pitch=0, at=(1.15, .7, .60), w=3.75, clip=[((0, -1, 0), 0.0), ((0, 0, 1), 1.22)], refs=["side_nearlegs", "bottom"], what="Only the two left legs, seen from their inner side (body cut away, snout to the right): fore leg at the right, hind leg at the left. Inner leg skin is softer, with finer scales and wrinkles, slightly paler."),
}
_D = dict(detail=True)
PAINT.update({
    "d_face": dict(yaw=72, pitch=0, at=(4.45, .35, 1.98), w=1.45, sq=True, refs=["paint/h45"], what="its face: beak, nostril, nose horn, cheek and eye", **_D),
    "d_horn": dict(yaw=72, pitch=8, at=(4.35, .5, 2.86), w=1.75, sq=True, refs=["paint/h45"], what="its brow horns and brow", **_D),
    "d_frill": dict(yaw=72, pitch=12, at=(3.05, .75, 2.75), w=1.6, sq=True, refs=["paint/h45"], what="the side of its bony frill with pale scutes on the rim", **_D),
    "d_front": dict(yaw=6, pitch=0, at=(4.5, 0, 2.05), w=1.5, sq=True, refs=["paint/hfront"], what="its face from the front", **_D),
    "d_frilltop": dict(yaw=5, pitch=25, at=(3.3, 0, 3.0), w=2.2, sq=True, refs=["paint/hfront"], what="the front of its frill between and above the horns", **_D),
    "d_neck": dict(yaw=62, pitch=2, at=(2.95, .7, 1.75), w=1.7, sq=True, refs=["paint/ffoot"], what="its wrinkled neck, throat and shoulder", **_D),
    "d_chest": dict(yaw=12, pitch=-6, at=(2.8, .35, 1.4), w=1.9, sq=True, refs=["paint/ffoot", "paint/front"], what="its chest and upper fore leg from the front", **_D),
    "d_arm": dict(yaw=78, pitch=0, at=(2.35, .9, 1.35), w=1.95, refs=["paint/ffoot"], what="its shoulder, elbow and fore leg from the side", **_D),
    "d_shoulder": dict(yaw=90, pitch=8, at=(2.05, 1.0, 2.35), w=2.15, refs=["paint/ffoot"], what="its shoulder and front flank with rosettes of large scales", **_D),
    "d_flank": dict(yaw=90, pitch=8, at=(.95, 1.1, 2.35), w=2.15, refs=["paint/ffoot"], what="its flank with rosettes of large scales", **_D),
    "d_belly": dict(yaw=90, pitch=-10, at=(1.1, 1.1, 1.45), w=2.15, refs=["paint/ffoot"], what="its lower flank and belly with long soft folds", **_D),
    "d_hip": dict(yaw=95, pitch=10, at=(-.15, 1.0, 2.4), w=2.15, refs=["paint/ffoot"], what="its hip and upper thigh with rosettes of large scales", **_D),
    "d_thigh": dict(yaw=90, pitch=0, at=(0, 1.1, 1.38), w=2.0, refs=["paint/ffoot"], what="its thigh, knee and shin", **_D),
    "d_rump": dict(yaw=162, pitch=8, at=(-.6, .5, 1.85), w=2.05, sq=True, refs=["paint/ffoot", "paint/back"], what="its rump, tail root and the back of the thigh", **_D),
    "d_tail1": dict(yaw=90, pitch=8, at=(-1.45, .4, 2.1), w=2.15, refs=["paint/ffoot"], what="the thick part of its tail", **_D),
    "d_tail2": dict(yaw=90, pitch=8, at=(-2.65, .1, 1.78), w=1.65, refs=["paint/ffoot"], what="the thin end of its tail", **_D),
    "d_back1": dict(yaw=90, pitch=72, at=(1.35, .2, 3.05), w=2.7, refs=["paint/ffoot", "paint/top"], what="its back from above with the crest of small orange tipped scales along the backbone", **_D),
    "d_back2": dict(yaw=90, pitch=72, at=(-.95, .1, 2.8), w=2.7, refs=["paint/ffoot", "paint/top"], what="its hips and tail root from above with the crest of small orange tipped scales along the backbone", **_D),
})
EYE_ZONE = [((4.19, .397, 2.27), .15, .26)]      # the painted head has its eye here, the side picture 8 cm further back: do not mix them
NOHEAD = ((-9, -9, -9), (3.35, 9, 9))
CAMS = [("side", "views", 1.0, True, dict(feet=(.30, .55), hide=EYE_ZONE)), ("front", "views", .3, False, dict(su=1.13, feet=(.30, .55), box=NOHEAD)), ("front", "paint", .9, False, dict(box=NOHEAD)), ("back", "paint", .9, False), ("top", "paint", .9, False), ("q40", "paint", .85, True, dict(box=NOHEAD)), ("q140", "paint", .85, True), ("belly", "paint", .7, True),
        ("h45", "paint", 1.1, True), ("hfront", "paint", 1.0, False), ("hback", "paint", 1.0, True), ("ffoot", "paint", 1.3, True), ("hfoot", "paint", 1.3, True), ("inner", "paint", .8, True)] + [(n, "paint", 1.6, n not in ("d_front", "d_frilltop")) for n in PAINT if n.startswith("d_")]
FIT = [("side", 1.0, {}), ("front", .6, dict(su=1.13, ignore=[(-.50, -1.25, .50, 0)]))]      # silhouettes for fit.py; su = horizontal scale of the picture against the sculpt
NO_BIG = ["horn", "nosehorn", "scute", "nail"]


# ---- game mesh -------------------------------------------------------------------------------------------------
MOUTH_LINE = [(228, 511), (215, 504), (200, 509), (181, 521), (168, 527), (162, 535), (158, 545), (156, 556), (154, 572)]     # from the corner to the gap behind the hook
CHEEK = [(228, 511), (260, 506), (300, 494), (362, 474)]      # goes on through the cheek to the jaw joint
JAW_POLY = [(154, 640), (330, 640), (330, 511)]
MOUTH_IN = dict(roof=.07, floor=.05, deep=.42, rise=.10)
LIP_SOFT = .135
EYE_OPEN = (.056, .043, -.10)          # half length, half height (m), tilt of the almond
EYE_IRIS = .62; LID_FALL = 1.5
HEAD_PARTS = ["skull", "beak_up", "beak_low", "frill", "scute", "horn", "nosehorn", "nostril"]


def density(P, L, names):
    is_ = lambda *a: np.isin(L, [names.index(q) for q in a if q in names]); r = np.ones(len(P))
    r[is_(*HEAD_PARTS)] = 2.6; r[is_("horn", "nosehorn")] = 1.8; r[is_("nail")] = 5; r[is_("scute")] = 3.2
    r *= 1 + 1.2 * np.exp(-(P[:, 2] / .35) ** 2)                                                              # feet
    r *= 1 + 1.5 * np.clip((-P[:, 0] - 2.0) / 1.4, 0, 1)                                                        # thin tail
    e = np.linalg.norm((P - EYE) * [1, 0, 1], axis=1) + 9 * (np.abs(np.abs(P[:, 1]) - EYE[1]) > .25); r += 16 * np.exp(-(e / .11) ** 2)
    m = np.hypot(P[:, 0] - S(195), P[:, 2] - (GZ - 520) / PPM); r += 6 * np.exp(-(m / .28) ** 2) * (P[:, 0] > 3.9)
    for q in (P3(572, 575, 0), P3(655, 590, 0), P3(990, 560, 0), P3(925, 470, 0)): r += .8 * np.exp(-(np.hypot(P[:, 0] - q[0], P[:, 2] - q[2]) / .35) ** 2)
    return r


def charts(P, T, L, names, tag, W, G):
    """slot and chart per triangle, seam edges"""
    is_ = lambda *a: np.isin(L, [names.index(q) for q in a if q in names]); c = P[T].mean(1); Nv = G.smooth_faces(P, T, 6); fn = Nv[T].mean(1); maj = lambda m: m[T].sum(1) >= 2
    skin_ = (tag == 0) | (tag == 3); slot = np.zeros(len(T), int); chart = np.zeros(len(T), int)
    head = maj(is_(*HEAD_PARTS)) & (c[:, 0] > S(600)); head |= (c[:, 0] > S(415))
    # frill, front and back: side of the middle surface
    X, th, R = frill_surface(60, 24); from_n = np.cross(np.gradient(X, axis=0), np.gradient(X, axis=1)); from_n /= np.linalg.norm(from_n, axis=2, keepdims=True); from_n *= np.sign(-from_n[..., :1] + 1e-9)
    from scipy.spatial import cKDTree
    Q = c * [1, 1, 1]; Q[:, 1] = np.abs(Q[:, 1]); d, i = cKDTree(X.reshape(-1, 3)).query(Q, workers=-1); bn = from_n.reshape(-1, 3)[i]; s = ((Q - X.reshape(-1, 3)[i]) * bn).sum(1); f2 = fn.copy(); f2[:, 1] *= np.sign(c[:, 1] + 1e-9)
    back = maj(is_("frill", "scute")) & ((f2 * bn).sum(1) > 0) & (s > -.03)
    lab = np.zeros(len(T), int); lab[head] = 1; lab[back] = 2; hn = maj(is_("horn")); lab[hn & (c[:, 1] > 0)] = 3; lab[hn & (c[:, 1] <= 0)] = 4; lab[maj(is_("nosehorn"))] = 5
    legz = 1.0
    for k, x0 in ((6, 2.28), (8, -.05)):
        for j, q in enumerate((1, -1)): m = (c[:, 2] < legz) & (np.abs(c[:, 0] - x0) < .85) & (c[:, 1] * q > .2) & ~head; lab[m] = k + j
    sole = (c[:, 2] < .035) & (fn[:, 2] < -.75)
    for k in range(4): lab[sole & (lab == 6 + k)] = 10 + k
    ck = np.array([P3(a, b, 0)[[0, 2]] for a, b in MOUTH_LINE + JAW_POLY[:1] + [(470, 640), (470, 520), (380, 512), (300, 524), (250, 526)]]); lab[(lab == 1) & G.inside(c[:, 0], c[:, 2], ck)] = 15; lab[(lab == 0) & (c[:, 0] < SPLIT_X)] = 16
    lab[~skin_] = 14; ok = np.nonzero(skin_)[0]; lab[ok] = G.clean_labels(T[ok], lab[ok], it=10); chart[:] = lab
    slot[np.isin(lab, [0, 6, 7, 10, 11])] = 0; slot[np.isin(lab, [16, 8, 9, 12, 13])] = 1; slot[np.isin(lab, [1, 2, 3, 4, 5, 15])] = 2; slot[tag == 2] = 3; slot[tag == 1] = 4; chart[tag == 2] = 20 + (c[tag == 2][:, 1] < 0); chart[tag == 1] = 22
    seams = []; add = lambda p: seams.append(np.stack([p[:-1], p[1:]], 1)); bnd = lambda a, b: np.intersect1d(np.unique(T[lab == a]), np.unique(T[lab == b])); far = lambda v: 60.0 * np.minimum(v, .5)
    def path(ch, s0, s1, cost): al = np.zeros(len(P), bool); al[np.unique(T[lab == ch])] = True; add(G.cut_path(P, T, s0, s1, cost, al))
    at = lambda idx, f: idx[np.argmin(f(P[idx]))]
    # trunk: along the belly to the tail tip, side branches to the leg holes
    low = lambda p: np.abs(p[:, 1]) + p[:, 2]; neck = np.unique(np.r_[bnd(0, 1), bnd(0, 2), bnd(0, 15)]); body = np.unique(T[lab == 16]); tip = body[np.argmin(P[body, 0])]; cst = far(np.abs(P[:, 1])) + 30 * (Nv[:, 2] > -.1); m0 = at(bnd(0, 16), low); path(0, at(neck, low), m0, cst); path(16, m0, tip, cst)
    for k in range(4): b0 = 0 if k < 2 else 16; h = bnd(b0, 6 + k); a = at(h, lambda p: np.abs(p[:, 1])); mid = seams[0 if k < 2 else 1][:, 0]; b = mid[np.argmin(np.abs(P[mid, 0] - P[a, 0]))]; path(b0, a, b, far(np.abs(P[:, 0] - P[a, 0])))
    # legs: a line on the inner side; inner back for the hind legs
    for k in range(4):
        h, so = bnd(0 if k < 2 else 16, 6 + k), bnd(6 + k, 10 + k); ce = P[np.unique(T[lab == 6 + k])].mean(0); q = np.sign(ce[1]); ang = lambda p: np.abs(np.angle(np.exp(1j * (np.arctan2((p[:, 1] - ce[1]) * q, p[:, 0] - ce[0]) - np.radians(-125))))); path(6 + k, at(h, ang), at(so, ang), 12 * np.minimum(ang(P), 1.0))
    # horns: lower side
    for k, sg in ((3, 1), (4, -1), (5, 0)):
        h = bnd(k, 1); v = np.unique(T[lab == k]); tp = v[np.argmax(P[v, 0] + (.0 if k != 5 else .8) * P[v, 2])]; path(k, at(h, (lambda p: p[:, 2]) if k != 5 else (lambda p: p[:, 0])), tp, 12 * np.clip(Nv[:, 2] + .8, 0, 1) if k != 5 else 12 * np.clip(Nv[:, 0] + .8, 0, 1))
    return slot, chart, seams
MAIN = "views:side"; DELIGHT = .35; ROUGH = [.46, .38, .48, .55, .45]      # horn, nail, beak, scute, nostril
SPLIT_X = 1.0; UV_DENSITY = {2: .72, 10: .6, 11: .6, 12: .6, 13: .6, 15: .85}      # frill back and soles need less
SHOTS = {
    "compare": {"side": dict(cam="side", at=[.95, 0, 1.79], w=9.35, size=[1672, 941]), "front": dict(cam="front", at=[0, 0, 1.76], w=3.74, size=[1254, 1254]), "q": dict(cam=[40, 6], at=[1.0, 0, 1.6], w=8.2, size=[1672, 941])},
    "head": {"hside": dict(cam="side", at=[3.95, 0, 2.38], w=3.4, size=[1400, 1160]), "hq": dict(cam=[42, 4], at=[3.7, 0, 2.3], w=3.3, size=[1400, 1160]), "hfront": dict(cam="front", at=[3.7, 0, 2.3], w=2.9, size=[1254, 1254])},
    "feet": {"ffoot": dict(cam="side", at=[2.32, .7, .5], w=1.35, size=[1254, 1254]), "hfoot": dict(cam="side", at=[-.1, .7, .5], w=1.35, size=[1254, 1254]), "ffootq": dict(cam=[35, 12], at=[2.32, .74, .4], w=1.35, size=[1254, 1254])},
    "beauty": {"b1": dict(cam=[48, 3], at=[1.2, 0, 1.55], w=9.5, size=[1920, 1080], light="sun", persp=24), "b2": dict(cam=[125, 6], at=[.8, 0, 1.55], w=10, size=[1920, 1080], light="sun", persp=24), "b3": dict(cam=[62, 2], at=[4.05, .1, 2.2], w=2.9, size=[1920, 1080], light="sun", persp=10)},
    "poses": {"a": dict(cam=[62, 8], at=[.8, 0, 1.5], w=10.5, size=[1100, 660], light="soft", persp=22)},
}
POSE_SHOTS = ["step", "graze", "neck_turn", "mouth", "tail", "lie"]
ANATOMY = dict(heart=(.86, .33, 0.0), lung=(.70, .60), spine_depth=.15, brain=(P3(382, 372, 0), [.10, .05, .06]),
               skull=[("skull_front", "head", P3(262, 440, 0), [.50, .20, .28]), ("skull_back", "head", P3(345, 385, 0), [.36, .30, .28]), ("jawbone_l", "jaw", P3(280, 525, .20), [.40, .05, .08]), ("jawbone_r", "jaw", P3(280, 525, -.20), [.40, .05, .08])])
