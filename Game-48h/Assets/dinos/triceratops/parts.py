"""Which part of the skin a point belongs to: triangle sizes, UV charts, material regions."""
import numpy as np
from matplotlib.path import Path

from dinokit.sdf import evaluate, left, plane_dist

from .sculpt import FORE_TOES, HIND_TOES, P, S

SKIN, FRILL, HEAD, HORN, BEAK, HOOF, EYE_, MOUTH = range(8)
_poly = lambda pts: Path(np.array([S(*q) for q in pts]))
BEAK_UP = _poly([(258, 586), (270, 592), (283, 605), (296, 622), (312, 633), (334, 638), (341, 641), (325, 649), (310, 656), (300, 661), (294, 669), (289, 682), (289, 715), (225, 715), (225, 580)])
BEAK_LO = _poly([(289, 715), (290, 682), (294, 669), (300, 661), (310, 656), (325, 649), (341, 641), (356, 641), (364, 652), (368, 668), (368, 700)])
RING, NRING = np.array(P(453, 435, 0.323)), np.array(P(289, 561, 0))
HAX = np.array(P(430, 418, 0.345)) - np.array(P(462, 442, 0.315))
NAX = np.array(P(280, 550, 0)) - np.array(P(292, 566, 0))


def fields(tr, v):
    v = np.asarray(v, np.float32)
    E = lambda f: evaluate(f, v)
    return dict(horn=E(lambda p: tr.horn(left(p))), nose=E(tr.nose), knob=np.stack([E(lambda p, k=k: k(left(p))) for k in tr.knobs], 1), frill=E(tr.frill), body=E(tr.body),
                hoof=np.stack([E(lambda p, h=h: h[1](left(p))) for t in tr.toes for h in t], 1), fore=E(lambda p: tr.fore(left(p))), hind=E(lambda p: tr.hind(left(p))),
                ball=E(lambda p: tr.ball(left(p))), cav=E(tr.cav), solid=E(tr.solid), front=E(lambda p: p[:, 0] - tr.frill.sample(p)[0]), beak=E(tr.beak), jaw=E(tr.jaw))


def regions(tr, v, n, F=None):
    F = F or fields(tr, v)
    q = np.abs(v[:, 1])
    r = np.full(len(v), SKIN)
    head = (v[:, 0] > P(560, 0, 0)[0]) & (v[:, 2] > 1.05)
    r[head] = HEAD
    r[(F["frill"] < 0.03) & (v[:, 2] > 1.7) & (F["body"] > -0.02) & (v[:, 0] < P(520, 0, 0)[0])] = FRILL
    xz = v[:, [0, 2]]
    bk = (BEAK_UP.contains_points(xz) | BEAK_LO.contains_points(xz)) & (v[:, 0] > P(372, 0, 0)[0])
    r[bk] = BEAK
    r[(F["horn"] < 0.005) & (((np.c_[v[:, 0], q, v[:, 2]] - RING) @ HAX) > 0)] = HORN
    r[(F["nose"] < 0.005) & (((v - NRING) @ NAX) > 0)] = HORN
    r[F["knob"].min(1) < 0.004] = HORN
    r[(F["hoof"].min(1) < 0.004) & (v[:, 2] > 0.004)] = HOOF
    deep = (F["solid"] < -0.014) & (v[:, 0] > P(545, 0, 0)[0]) & (v[:, 0] < P(286, 0, 0)[0]) & (np.abs(v[:, 2] - 1.45) < 0.4)
    nos = np.hypot(v[:, 0] - P(314, 600, 0)[0], v[:, 2] - P(314, 600, 0)[2]) < 0.10
    r[deep & (F["ball"] > 0.01) & ~nos] = MOUTH
    r[(F["ball"] < 0.004)] = MOUTH
    return r


def sizing(tr, v, coarse=1.0):
    """edge length of the base mesh (two subdivisions follow)"""
    F = fields(tr, v)
    x, y, z = v.T
    q = np.abs(y)
    s = np.full(len(v), 0.066)
    ramp = lambda d, a, b, lo: lo + (0.066 - lo) * np.clip((d - a) / (b - a), 0, 1)
    head = np.clip((P(700, 0, 0)[0] - x) / 0.6, 0, 1)
    s = np.minimum(s, 0.036 + 0.03 * np.where(z > 1.0, head, 1))
    s = np.minimum(s, np.where(np.minimum(F["horn"], F["nose"]) < 0.01, 0.030, 1))
    s = np.minimum(s, ramp(F["knob"].min(1), 0.0, 0.15, 0.020))
    s = np.minimum(s, ramp(F["hoof"].min(1), 0.0, 0.35, 0.017))
    e = np.array(tr.eye_frame[0]) * 1.0
    de = np.sqrt((x - e[0]) ** 2 + (q - e[1]) ** 2 + (z - e[2]) ** 2)
    s = np.minimum(s, 0.0065 + 0.030 * np.clip((de - 0.075) / 0.16, 0, 1))
    dn = np.sqrt((x - P(311, 599, 0)[0]) ** 2 + (z - P(311, 599, 0)[2]) ** 2 + np.minimum(q - 0.17, 0) ** 2)
    s = np.minimum(s, 0.012 + 0.024 * np.clip((dn - 0.05) / 0.12, 0, 1))
    m = evaluate(lambda p: plane_dist(p, tr.slit_line), v)
    s = np.minimum(s, np.where(x > P(400, 0, 0)[0], 0.010 + 0.026 * np.clip((m - 0.012) / 0.12, 0, 1), 1))
    s = np.minimum(s, 0.045 + 0.021 * np.clip((z - 0.75) / 0.5, 0, 1))
    top = (q < 0.10) & (x < 2.4) & (x > -3.2) & (z > 1.15)
    s = np.where(top, np.minimum(s, 0.034), s)
    s = np.minimum(s, 0.026 + 0.04 * np.clip((x + 3.35) / 0.8, 0, 1))
    return (s * coarse).astype(np.float32)


# chart kinds: (name, set, cut kind, cost(v, n), apex, texel density)
_under = lambda v, n: 1 + 30 * np.abs(v[:, 1]) + 12 * np.clip(n[:, 2] + 0.2, 0, 1.2)


def charts(tr, v, t):
    """label per triangle, table of charts"""
    c = v[t].mean(1)
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-20
    F = fields(tr, c)
    r = regions(tr, c, fn, F)
    sd = np.where(c[:, 1] >= 0, 0, 1)
    q = np.abs(c[:, 1])
    names = ["tail", "face", "frill_f", "frill_b", "beak_up", "beak_lo", "nose", "mouth"]
    for s in "lr":
        names += [f"trunk_{s}", f"foreleg_{s}", f"hindleg_{s}", f"forefoot_{s}", f"hindfoot_{s}", f"foresole_{s}", f"hindsole_{s}", f"horn_{s}", f"socket_{s}"] + [f"hoof{i}_{s}" for i in range(9)] + [f"knob{i}_{s}" for i in range(12)]
    ID = {n: i for i, n in enumerate(names)}
    pick = lambda n: np.array([ID[n + "_l"], ID[n + "_r"]])[sd]
    l = pick("trunk")
    k = c[:, 0] < -1.05
    l[k] = ID["tail"]
    m = c[:, 0] > P(556, 0, 0)[0] + 0.35 * np.clip(1.62 - c[:, 2], -0.3, 0.3)
    l[m & (c[:, 2] > 1.0)] = ID["face"]
    dl = F["body"] - F["fore"]
    k = (dl > 0.09) & (c[:, 2] < 1.62) & (c[:, 0] > 1.4) & (c[:, 0] < 3.0)
    l[k] = pick("foreleg")[k]
    k = (F["body"] - F["hind"] > 0.09) & (c[:, 2] < 1.62) & (c[:, 0] < 1.0) & (c[:, 0] > -1.0)
    l[k] = pick("hindleg")[k]
    front = c[:, 0] > 1.2
    k = (c[:, 2] < 0.33) & front
    l[k] = pick("forefoot")[k]
    k = (c[:, 2] < 0.37) & ~front
    l[k] = pick("hindfoot")[k]
    fr = r == FRILL
    l[fr & (F["front"] > 0)] = ID["frill_f"]
    l[fr & (F["front"] <= 0)] = ID["frill_b"]
    xz = c[:, [0, 2]]
    bk = r == BEAK
    up = BEAK_UP.contains_points(xz)
    l[bk & up] = ID["beak_up"]
    l[bk & ~up] = ID["beak_lo"]
    h = r == HORN
    kn = F["knob"].min(1) < 0.004
    ho = h & ~kn & (F["horn"] < F["nose"])
    l[ho] = pick("horn")[ho]
    l[h & ~kn & (F["nose"] <= F["horn"])] = ID["nose"]
    ki = F["knob"].argmin(1)
    a = h & kn
    kk = np.array([[ID[f"knob{i}_{s}"] for s in "lr"] for i in range(12)])
    l[a] = kk[ki[a], np.where(ki[a] == 11, 0, sd[a])]
    a = r == HOOF
    hh = np.array([[ID[f"hoof{i}_{s}"] for s in "lr"] for i in range(9)])
    l[a] = hh[F["hoof"].argmin(1)[a], sd[a]]
    a = (c[:, 2] < 0.012) & (fn[:, 2] < -0.75)
    l[a] = np.where(front, pick("foresole"), pick("hindsole"))[a]
    a = r == MOUTH
    l[a] = np.where(F["ball"] < 0.006, pick("socket"), ID["mouth"])[a]
    # ---- table
    T = {}
    inner = lambda v, n: 1 + 6 * np.clip(np.sign(v[:, 1]) * n[:, 1] + 0.6, 0, 2) + 2 * np.clip(n[:, 0], 0, 1)
    rear = lambda v, n: 1 + 6 * np.clip(n[:, 0] + 0.7, 0, 2)
    low = lambda v, n: 1 + 8 * np.clip(n[:, 2] + 0.8, 0, 2) + 4 * np.clip(np.sign(v[:, 1]) * n[:, 1] + 0.3, 0, 1.3)
    for n, i in ID.items():
        b = n.split("_")[0].rstrip("0123456789")
        st = 0 if b in ("face", "frill", "beak", "nose", "horn", "knob") else 2 if b in ("mouth", "socket") else 1
        T[i] = dict(name=n, set=st, kind=None, cost=None, apex=None, scale=1.0)
        if b == "tail":
            T[i].update(kind="cone", cost=_under, apex=P(1944, 684, 0))
        elif b == "face":
            T[i].update(kind="tube", cost=_under, apex=(P(330, 694, 0), P(560, 660, 0)))
        elif b in ("foreleg", "hindleg"):
            T[i].update(kind="tube", cost=inner)
        elif b in ("forefoot", "hindfoot"):
            T[i].update(kind="tube", cost=rear, apex=((P(850, 0, 0)[0] if b == "forefoot" else P(1355, 0, 0)[0], 0.5 if n[-1] == "l" else -0.5, 0.35), (P(895, 0, 0)[0] if b == "forefoot" else P(1405, 0, 0)[0], 0.5 if n[-1] == "l" else -0.5, 0.0)))
        elif b == "horn":
            y = 0.505 if n[-1] == "l" else -0.505
            T[i].update(kind="cone", cost=low, apex=P(138, 320, y), scale=0.9)
        elif n == "nose":
            T[i].update(kind="cone", cost=lambda v, n: 1 + 8 * np.clip(n[:, 0] + 0.8, 0, 2) + 20 * np.abs(v[:, 1]), apex=P(237, 503, 0))
        elif b in ("foresole", "hindsole"):
            T[i]["scale"] = 0.6
        if n == "face":
            T[i]["scale"] = 1.15
        if n == "frill_b":
            T[i]["scale"] = 0.8
    return l, T


def teeth(tr, k=1.0):
    """tooth batteries: closed ridged strips at the cheeks, upper and lower, left and right"""
    from dinokit import mesh as M
    from dinokit import sdf
    from dinokit.sdf import Tube, smin, torch
    out = []
    for up in (True, False):
        px = np.linspace(388, 482, 17)
        ln = np.interp(px, [q[0] for q in _ML], [q[1] for q in _ML])
        rows = []
        for x, z in zip(px, ln):
            y = np.interp(x, (388, 430, 482), (0.085, 0.112, 0.125))
            a = P(x, z - (6.0 if up else -7.0), y)
            b = P(x, z - (0.6 if up else -0.2), y - 0.006)
            rows.append(Tube([a + [0.0135, 0.010], b + [0.0125, 0.0055]], up=(1, 0, 0), n=3, caps=(0.6, 0.5)))
        gum = Tube([P(x, z - (6.5 if up else -7.5), np.interp(x, (388, 430, 482), (0.085, 0.112, 0.125))) + [0.012, 0.014] for x, z in zip(px[::4], ln[::4])], up=(0, 0, 1), n=16)

        def f(p):
            d = gum(p)
            for r in rows:
                d = smin(d, r(p), 0.004)
            return d
        c = np.array([P(x, z, 0.1) for x, z in zip(px, ln)])
        V, T = sdf.mesh(f, c.min(0) - 0.09, c.max(0) + 0.09, 0.0035)
        V, T = M.largest(V, T)
        import fast_simplification as fs
        V, T = fs.simplify(V, T, target_count=int(7000 * k))
        V, T = V.astype(np.float32), T.astype(np.int32)
        for s in (1, -1):
            out.append((V * np.array([1, s, 1], np.float32), T if s > 0 else T[:, ::-1].copy(), "head" if up else "jaw", None))
    return out


_ML = [(372, 647), (400, 632), (430, 614), (470, 600), (510, 596)]


def tooth_uv(V, uvc, sets, reg, t):
    """teeth take a quiet patch of the nose horn: planar map into a small square inside its chart"""
    global _patch
    if _patch is None:
        f = np.where((sets == 0) & (reg[t] == HORN).all(1))[0]
        c = uvc[f].mean(1)
        # the texel point that is farthest from other charts
        from scipy.spatial import cKDTree
        o = uvc[np.where((sets == 0) & (reg[t] != HORN).all(1))[0]].mean(1)
        d, _ = cKDTree(o).query(c[::7])
        g = np.histogram2d(c[:, 0], c[:, 1], bins=128, range=[[0, 1], [0, 1]])[0]
        k = c[::7]
        full = g[np.clip((k[:, 0] * 128).astype(int), 0, 127), np.clip((k[:, 1] * 128).astype(int), 0, 127)] > 0
        _patch = k[np.argmax(d * full)]
    lo, hi = V.min(0), V.max(0)
    e = 0.018
    return np.c_[_patch[0] + e * ((V[:, 0] - lo[0]) / (hi[0] - lo[0]) - 0.5), _patch[1] + e * ((V[:, 2] - lo[2]) / (hi[2] - lo[2]) - 0.5)].astype(np.float32)


_patch = None

MOUTH_BGR = (0.13, 0.14, 0.27)


def tint(marks, C):
    """low frequency colour where the pictures do not fit exactly: rim knobs are ivory"""
    k = np.where(marks["knob"])[0]
    C = C.copy()
    C[k] = 0.25 * C[k] + 0.75 * np.array([0.33, 0.47, 0.60], np.float32)
    return C


def marks(F, reg):
    """masks of the fine mesh that later stages need without the sculpture"""
    return dict(knob=(F["knob"].min(1) < 0.006) & (reg == HORN), brow=(F["horn"] < 0.006) & (reg == HORN) & (F["horn"] < F["nose"]))


def horn_masks(tr, v):
    v = np.asarray(v, np.float32)
    q = np.c_[v[:, 0], np.abs(v[:, 1]), v[:, 2]]
    h, m = evaluate(lambda p: tr.horn(left(p)), v), evaluate(tr.nose, v)
    # The keratin ridges project out past the implicit horn. A cutoff in
    # distance alone would leave a few islands on the undeformed adult axis.
    # Beyond the skull the two shafts are isolated above the nasal bridge.
    shafts = (q[:, 0] > 3.94) & (q[:, 2] > 2.28)
    brow = ((h < .026) & (((q - RING) @ HAX) > 0) & (h < m)) | shafts
    return dict(horn=brow, nose=(m < 0.025) & (((v - NRING) @ NAX) > 0) & (m <= h))


# healed scars for older animals: side (1 left, -1 right), width in metres, points in side.png pixels. They go into the alpha of the region texture.
SCARS = [
    (1, 0.012, [(866, 392), (912, 408), (958, 470)]), (1, 0.014, [(872, 452), (828, 520), (780, 566)]), (1, 0.008, [(884, 470), (846, 532), (806, 570)]), (1, 0.011, [(1108, 560), (1086, 606), (1052, 650)]),
    (1, 0.009, [(1300, 452), (1330, 438), (1356, 430)]), (1, 0.009, [(1246, 566), (1284, 562), (1322, 572)]), (1, 0.010, [(640, 362), (690, 366), (736, 380)]), (1, 0.007, [(1480, 520), (1520, 548), (1548, 590)]), (1, 0.008, [(846, 640), (862, 676), (858, 712)]),
    (-1, 0.013, [(940, 372), (1000, 400), (1050, 398), (1096, 420)]), (-1, 0.011, [(930, 520), (972, 566), (990, 620)]), (-1, 0.008, [(954, 512), (996, 556), (1014, 606)]), (-1, 0.012, [(1220, 420), (1268, 470), (1290, 540)]),
    (-1, 0.010, [(660, 440), (700, 420), (744, 418)]), (-1, 0.009, [(690, 520), (724, 560), (740, 620)]), (-1, 0.009, [(1392, 470), (1430, 500), (1452, 548)]), (-1, 0.008, [(420, 560), (450, 570), (474, 590)])]


def scars(p, n):
    """0..1 per point"""
    from dinokit.sdf import spline
    o = np.zeros(len(p), np.float32)
    for s, w, pts in SCARS:
        c = spline(np.array([(*S(*q), 0.0) for q in pts]), 24)[0][:, :2]
        t = np.linspace(0, 1, 25)
        lo, hi = c.min(0) - 0.05, c.max(0) + 0.05
        i = np.where((p[:, 1] * s > 0.05) & (n[:, 1] * s > 0.15) & (p[:, 0] > lo[0]) & (p[:, 0] < hi[0]) & (p[:, 2] > lo[1]) & (p[:, 2] < hi[1]))[0]
        if not len(i):
            continue
        q = p[i][:, [0, 2]]
        q = q + 0.010 * np.sin(q[:, ::-1] * 41) + 0.004 * np.sin(q[:, ::-1] * 127)
        a, ab = c[:-1], c[1:] - c[:-1]
        u = (((q[:, None] - a) * ab).sum(-1) / (ab * ab).sum(-1)).clip(0, 1)
        d = np.linalg.norm(q[:, None] - a - u[..., None] * ab, axis=-1)
        k = d.argmin(1)
        r = np.arange(len(k))
        e = t[k] + u[r, k] / 24
        ww = w * np.clip(np.minimum(e, 1 - e) / 0.25, 0.05, 1) ** 0.6
        o[i] = np.maximum(o[i], np.clip(1.5 - d[r, k] / ww, 0, 1))
    return o
