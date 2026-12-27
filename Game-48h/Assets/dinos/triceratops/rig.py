"""Joints of Triceratops, read from side.png (P takes pixels), and the rules for its skin weights."""
import numpy as np

from dinokit import rig as K
from dinokit.sdf import evaluate, left, plane_dist

from .sculpt import EYE, FORE_TOES, HIND_TOES, MOUTH_LINE, P

_sp = [P(1285, 432, 0), P(1215, 412, 0), P(1130, 400, 0), P(1040, 402, 0), P(950, 415, 0), P(865, 440, 0), P(795, 462, 0)]
_nk = [_sp[-1], P(728, 478, 0), P(655, 490, 0), P(585, 498, 0)]
_tl = [P(1340, 442, 0), P(1410, 476, 0), P(1480, 520, 0), P(1550, 560, 0), P(1620, 592, 0), P(1690, 619, 0), P(1760, 640, 0), P(1830, 656, 0), P(1935, 680, 0)]
HIP, KNEE, ANKLE, BALL, HTIP = P(1272, 468, 0.55), P(1252, 690, 0.84), P(1362, 838, 0.735), P(1335, 893, 0.735), P(1282, 912, 0.735)
SCAP, SHOULDER, ELBOW, WRIST, KNUCKLE, FTIP = P(812, 415, 0.50), P(806, 590, 0.66), P(872, 712, 0.60), P(850, 862, 0.51), P(828, 895, 0.505), P(776, 914, 0.505)

BONES = [("root", None, (0, 0, 0), (1, 0, 0), "z"), ("pelvis", "root", _sp[0], _sp[1], "z")]
for _i in range(5):
    BONES.append((f"spine_{_i + 1:02d}", "pelvis" if _i == 0 else f"spine_{_i:02d}", _sp[_i + 1], _sp[_i + 2], "z"))
for _i in range(3):
    BONES.append((f"neck_{_i + 1:02d}", "spine_05" if _i == 0 else f"neck_{_i:02d}", _nk[_i], _nk[_i + 1], "z"))
for _i in range(8):
    BONES.append((f"tail_{_i + 1:02d}", "pelvis" if _i == 0 else f"tail_{_i:02d}", _tl[_i], _tl[_i + 1], "z"))
BONES += [
    ("head", "neck_03", _nk[3], P(300, 560, 0), "z"),
    ("jaw", "head", P(507, 588, 0), P(300, 672, 0), "z"),
    ("tongue", "jaw", P(470, 632, 0), P(335, 655, 0), "z"),
    ("eye_l", "head", EYE, (EYE[0] + 0.06, EYE[1] + 0.09, EYE[2]), "z"),
    ("lid_up_l", "head", EYE, (EYE[0] + 0.05, EYE[1] + 0.08, EYE[2] + 0.03), "z"),
    ("lid_lo_l", "head", EYE, (EYE[0] + 0.05, EYE[1] + 0.08, EYE[2] - 0.03), "z"),
    ("throat", "neck_02", P(640, 610, 0), P(540, 625, 0), "z"),
    ("belly", "spine_02", P(1110, 640, 0), P(950, 650, 0), "z"),
    ("chest", "spine_04", P(900, 620, 0), P(780, 640, 0), "z"),
    ("scapula_l", "spine_05", SCAP, SHOULDER, "x"),
    ("humerus_l", "scapula_l", SHOULDER, ELBOW, "x"),
    ("forearm_l", "humerus_l", ELBOW, WRIST, "x"),
    ("hand_l", "forearm_l", WRIST, KNUCKLE, "x"),
    ("finger_l", "hand_l", KNUCKLE, FTIP, "z"),
    ("thigh_l", "pelvis", HIP, KNEE, "x"),
    ("shin_l", "thigh_l", KNEE, ANKLE, "x"),
    ("meta_l", "shin_l", ANKLE, BALL, "x"),
    ("foot_l", "meta_l", BALL, P(1306, 905, 0.735), "z"),
    ("toe_l", "foot_l", P(1306, 905, 0.735), HTIP, "z"),
    # helpers under the skin: the solver moves them a little (muscle bulge, sliding skin)
    ("bulge_triceps_l", "humerus_l", P(885, 610, 0.80), P(895, 690, 0.78), "x"),
    ("bulge_deltoid_l", "scapula_l", P(815, 540, 0.95), P(825, 620, 0.98), "x"),
    ("bulge_thigh_l", "thigh_l", P(1230, 560, 1.05), P(1235, 650, 1.05), "x"),
    ("bulge_ham_l", "thigh_l", P(1375, 540, 0.72), P(1365, 640, 0.80), "x"),
    ("bulge_calf_l", "shin_l", P(1345, 720, 0.85), P(1375, 790, 0.80), "x"),
]


def _toe_bones(t, parent, base):
    out = []
    for i, (a, s) in enumerate(zip(t["ang"], t["size"])):
        r = np.radians(a)
        d = np.array([np.cos(r) * t["rx"], np.sin(r) * 0.95 * t["ry"], 0])
        c = np.array([t["c"], t["y"], 0])
        h, e = c + d * 0.62, c + d * 1.25
        h[2], e[2] = s * 1.2, s * 0.4
        out.append((f"{base}_{i + 1}_l", parent, h, e, "z"))
    return out


BONES += _toe_bones(FORE_TOES, "hand_l", "digit") + _toe_bones(HIND_TOES, "foot_l", "claw")


def weights(tr, sk, v, chunk=60_000):
    """in portions: the machine is short of memory"""
    W, r = np.empty((len(v), len(sk)), np.float32), np.empty(len(v), np.float32)
    for i in range(0, len(v), chunk):
        a, b = _weights(tr, sk, v[i:i + chunk])
        W[i:i + chunk], r[i:i + chunk] = a, b["rigid"]
    return W, dict(rigid=r)


def _weights(tr, sk, v):
    """dense weights (N,B). tr = the sculpture, whose parts say what a point belongs to."""
    p = np.asarray(v, float)
    q = p.copy()
    q[:, 1] = np.abs(q[:, 1])
    side = p[:, 1] >= 0
    W = np.zeros((len(p), len(sk)))
    col = lambda n: sk.idx[n]
    ev = lambda f: evaluate(f, v)
    S = K.smooth01
    # ---- axial chain: tail tip .. pelvis .. neck .. head
    J = [_tl[i] for i in range(8, -1, -1)] + _sp + _nk[1:]
    J = np.array(J, float)
    names = [f"tail_{i:02d}" for i in range(8, 0, -1)] + ["pelvis"] + ["pelvis"] + [f"spine_{i:02d}" for i in range(1, 6)] + [f"neck_{i:02d}" for i in range(1, 4)]
    ends = list(J) + [np.array(P(480, 505, 0))]
    names2 = names + ["head"]
    wd = [0.14] * 7 + [0.26, 0.05, 0.20, 0.24, 0.24, 0.24, 0.24, 0.20, 0.17, 0.17, 0.16]
    # the trunk bends along X: use the X, Z curve of the chain
    A, u, _ = K.chain(p * [1, 0, 1], np.array(ends) * [1, 0, 1], wd)
    ax = np.zeros_like(W)
    for k, n in enumerate(names2):
        ax[:, col(n)] += A[:, k]
    # ---- the skull with frill, horns and beak is rigid
    d_head = np.minimum(np.minimum(ev(tr.skull), ev(tr.frill)), np.minimum(ev(lambda x: tr.jugal(left(x))), ev(tr.head_horn)))
    d_body = ev(tr.body)
    jaw_d = np.minimum(ev(tr.jaw), ev(lambda x: tr.cheek(left(x))))
    h = S((np.minimum(d_body, 0.4) - np.minimum(d_head, jaw_d) + 0.05) / 0.16)
    h = np.maximum(h, S((p[:, 0] - P(545, 0, 0)[0]) / 0.25))
    h[p[:, 0] < 2.2] = 0
    # frill: everything on the plate itself
    fr = S((0.03 - ev(tr.frill)) / 0.03) * (p[:, 0] > 2.0)
    onfr = fr * S((d_body - 0.0) / 0.12)
    h = np.maximum(h, onfr)
    head = np.zeros_like(W)
    head[:, col("head")] = 1
    # jaw: below the mouth line and in front of the joint
    ml = np.array(MOUTH_LINE)
    z_line = np.interp(-p[:, 0], -ml[:, 0], ml[:, 1])
    below = S((z_line - p[:, 2]) / 0.10 + 0.5)
    back = S((p[:, 0] - (P(530, 0, 0)[0])) / 0.45)
    sharp = p[:, 0] > P(378, 0, 0)[0]              # beak and lips part cleanly
    b2 = np.where(sharp, (jaw_side(tr, v) > 0).astype(float), below)
    j = b2 * back * (p[:, 0] > P(560, 0, 0)[0]) * (d_head * 0 + 1)
    horn = ev(tr.head_horn) < 0.004
    j[horn & (p[:, 0] < P(378, 0, 0)[0])] = 0
    head[:, col("head")] = 1 - j
    head[:, col("jaw")] = j
    ax = ax * (1 - h[:, None]) + head * h[:, None]
    # ---- belly, chest, throat take a part of the soft underside
    def blob(name, c, r, amount):
        nonlocal ax
        g = np.exp(-(((q - np.array(c)) / np.array(r)) ** 2).sum(1)) * amount * (1 - h)
        ax = ax * (1 - g[:, None])
        ax[:, col(name)] += g
    blob("belly", P(1050, 700, 0), (0.75, 1.1, 0.40), 0.75)
    blob("chest", P(860, 640, 0), (0.40, 0.9, 0.5), 0.45)
    blob("throat", P(610, 640, 0), (0.28, 0.45, 0.22), 0.7)
    W[:] = ax
    # ---- limbs
    for sgn, sfx in ((1, "_l"), (-1, "_r")):
        on = side if sgn > 0 else ~side
        i = np.where(on)[0]
        x = q[i]
        # hind leg
        C, _, _ = K.chain(x, [HIP, KNEE, ANKLE, BALL, P(1306, 905, 0.735), HTIP], [0.20, 0.13, 0.07, 0.05])
        dl = np.minimum(evaluate(tr.hind, x.astype(np.float32)), min_pads(tr, 1, x))
        m = S((np.minimum(d_body[i], 0.5) - dl + 0.12) / 0.42) * S((HIP[2] + 0.38 - x[:, 2]) / 0.95)
        m = np.maximum(m, S((1.02 - x[:, 2]) / 0.22) * (x[:, 0] < 0.75) * (d_body[i] > 0.02))
        m *= (x[:, 0] < 0.85) & (x[:, 0] > -0.95)
        _put(W, i, m, C, [col(n + sfx) for n in ("thigh", "shin", "meta", "foot", "toe")])
        # fore leg: scapula, humerus ...
        C, _, _ = K.chain(x, [SCAP, SHOULDER, ELBOW, WRIST, KNUCKLE, FTIP], [0.17, 0.13, 0.09, 0.05])
        dl = np.minimum(np.minimum(evaluate(tr.fore, x.astype(np.float32)), evaluate(tr.muscles[0][0], x.astype(np.float32))), min_pads(tr, 0, x))
        m = S((np.minimum(d_body[i], 0.5) - dl + 0.10) / 0.40) * S((SCAP[2] + 0.12 - x[:, 2]) / 0.9)
        m = np.maximum(m, S((0.96 - x[:, 2]) / 0.16) * (x[:, 0] > 1.4) * (d_body[i] > 0.02))
        m *= ((x[:, 0] > 1.45) & (x[:, 0] < 3.05)) * (1 - h[i])
        _put(W, i, m, C, [col(n + sfx) for n in ("scapula", "humerus", "forearm", "hand", "finger")])
        # toes
        for t, par, base, pad in ((FORE_TOES, "finger", "digit", 0), (HIND_TOES, "toe", "claw", 1)):
            near = (x[:, 2] < 0.32) & (np.abs(x[:, 0] - t["c"]) < 0.6)
            k = i[near]
            if not len(k):
                continue
            pts = v[k].astype(np.float32).copy()
            pts[:, 1] = np.abs(pts[:, 1])
            D = np.stack([np.minimum(evaluate(a, pts), evaluate(b, pts)) for a, b, *_ in tr.toes[pad]], 1)
            G = np.exp(-np.maximum(D, -0.02) / 0.012)
            r = np.hypot((pts[:, 0] - t["c"]) / t["rx"], (pts[:, 1] - t["y"]) / t["ry"])
            amt = S((r - 0.60) / 0.30) * S((0.30 - pts[:, 2]) / 0.14)
            G = G / (G.sum(1, keepdims=True) + 1e-9) * amt[:, None]
            W[k] *= 1 - amt[:, None]
            for n in range(len(t["ang"])):
                W[k, col(f"{base}_{n + 1}{sfx}")] += G[:, n]
    # ---- muscle helpers
    for n in ("bulge_triceps_l", "bulge_deltoid_l", "bulge_thigh_l", "bulge_ham_l", "bulge_calf_l"):
        c = (sk.head[col(n)] + sk.tail[col(n)]) / 2
        r = {"bulge_triceps_l": (0.16, 0.25, 0.26), "bulge_deltoid_l": (0.20, 0.25, 0.30), "bulge_thigh_l": (0.28, 0.3, 0.40), "bulge_ham_l": (0.18, 0.3, 0.32), "bulge_calf_l": (0.17, 0.25, 0.24)}[n]
        g = np.exp(-(((q - c) / r) ** 2).sum(1)) * 0.5
        par = sk.names[sk.parent[col(n)]]
        for sgn, sfx in ((1, "_l"), (-1, "_r")):
            on = (side if sgn > 0 else ~side)
            a = np.where(on, g, 0) * W[:, col(par[:-2] + sfx)]
            W[:, col(par[:-2] + sfx)] -= a
            W[:, col(n[:-2] + sfx)] += a
    W = np.maximum(W, 0)
    return W / W.sum(1, keepdims=True), dict(rigid=np.maximum(onfr, h * (d_head < 0.02)))


def _put(W, i, m, C, cols):
    W[i] *= 1 - m[:, None]
    for k, c in enumerate(cols):
        W[i, c] += m * C[:, k]


def min_pads(tr, k, x):
    x = x.astype(np.float32)
    d = evaluate(tr.pads[k], x)
    for a, b, *_ in tr.toes[k]:
        d = np.minimum(d, np.minimum(evaluate(a, x), evaluate(b, x)))
    return d


def jaw_side(tr, v):
    """+1 below the mouth line, -1 above it; the hook of the upper beak in front of the lower one belongs to the skull"""
    z = np.interp(-v[:, 0], -np.array(MOUTH_LINE)[:, 0], np.array(MOUTH_LINE)[:, 1])
    return np.where((v[:, 2] < z) & (v[:, 0] < P(290, 0, 0)[0]), 1.0, -1.0)


def relax(tr, sk, v, t, A, W, rigid):
    """smooths the weights over the skin, sets the eyelids"""
    rg = rigid[:, None]
    # the two sides of the mouth must not mix
    x = W.copy()
    e = v[t]
    edge = np.median(np.linalg.norm(e[:, 0] - e[:, 1], axis=1))
    n = int(np.clip((0.10 / edge) ** 2, 4, 40))
    near = evaluate(lambda p: plane_dist(p, tr.slit_line), v) < 0.035
    front = v[:, 0] > P(382, 0, 0)[0]
    hold = np.clip(rg + (near & front)[:, None], 0, 1)
    for _ in range(n):
        x = (1 - hold) * (0.4 * x + 0.6 * (A @ x)) + hold * W
    # lids: a ring of skin around the opening turns about the centre of the eyeball
    c, a, f, u = tr.eye_frame
    for s, sfx in ((1, "_l"), (-1, "_r")):
        q = v * [1, s, 1] - c
        k = np.where((np.linalg.norm(q, axis=1) < 0.16) & (q @ a > -0.03))[0]
        X, Z = q[k] @ f, q[k] @ u
        D = np.hypot(X / 1.45, Z)
        for up, b in ((True, "lid_up"), (False, "lid_lo")):
            m = (Z > 0.004) if up else (Z <= 0.004)
            w = K.smooth01((0.088 - D) / (0.088 - 0.046)) * K.smooth01((0.098 - np.abs(X)) / 0.045) * m
            x[k] *= 1 - w[:, None]
            x[k, sk.idx[b + sfx]] += w
    return x / x.sum(1, keepdims=True)
