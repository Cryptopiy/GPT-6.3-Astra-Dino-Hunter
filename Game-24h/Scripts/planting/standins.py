"""Cheap stand-in shapes with the right size, silhouette and colour (vertex colours) for every type name, used until the real mesh of a type exists.
    python Scripts/planting/standins.py      -> Work/planting/meshes/<name>.dmesh        then Scripts/ue/planting_standins.py imports them to /Game/Planting/Standin"""
import sys, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "Tools")); import dmesh
sys.path.insert(0, str(Path(__file__).parent)); from types_ import T as TYPES
OUT = ROOT / "Work/planting/meshes"; OUT.mkdir(parents=True, exist_ok=True)


class M:
    def __init__(s): s.P, s.T, s.C, s.N, s.n = [], [], [], [], 0
    def add(s, p, t, c, n=None):
        p = np.asarray(p, float).reshape(-1, 3); c = np.broadcast_to(np.asarray(c, float), (len(p), 3)); s.P.append(p); s.T.append(np.asarray(t).reshape(-1, 3) + s.n); s.C.append(c); s.N.append(np.broadcast_to(np.nan if n is None else n, (len(p), 3))); s.n += len(p)
    def strip(s, path, side, width, c0, c1, n=None):
        """ribbon along path (k,3) with half widths"""
        path = np.asarray(path, float); k = len(path); w = np.asarray(width)[:, None] * side; p = np.concatenate([path - w, path + w]); i = np.arange(k - 1); t = np.concatenate([np.stack([i, i + 1, i + k], 1), np.stack([i + 1, i + k + 1, i + k], 1)])
        f = np.linspace(0, 1, k)[:, None]; c = np.asarray(c0) * (1 - f) + np.asarray(c1) * f; s.add(p, t, np.concatenate([c, c]), n)
    def tube(s, path, r, c, sides=8, rough=0, rng=None):
        path = np.asarray(path, float); r = np.broadcast_to(r, len(path)); d = np.gradient(path, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True); a = np.cross(d, [0.31, .52, .79]); a /= np.linalg.norm(a, axis=1, keepdims=True); b = np.cross(d, a); th = np.arange(sides) / sides * 2 * np.pi
        rr = r[:, None] * (1 + (rng.normal(0, rough, (len(path), sides)) if rough else 0)); p = path[:, None] + rr[..., None] * (np.cos(th)[None, :, None] * a[:, None] + np.sin(th)[None, :, None] * b[:, None]); k = len(path); i, j = np.meshgrid(np.arange(k - 1), np.arange(sides), indexing="ij"); q = lambda i, j: (i * sides + j % sides).ravel()
        t = np.concatenate([np.stack([q(i, j), q(i, j + 1), q(i + 1, j)], 1), np.stack([q(i, j + 1), q(i + 1, j + 1), q(i + 1, j)], 1)]); s.add(p.reshape(-1, 3), t, c)
    def save(s, name, up=.0):
        P = np.concatenate(s.P); T = np.concatenate(s.T); N = dmesh.smooth_normals(P, T); g = np.concatenate(s.N); ok = ~np.isnan(g[:, 0]); N[ok] = g[ok]; N = N * (1 - up) + np.array([0, 0, up]); N /= np.linalg.norm(N, axis=1, keepdims=True); C = np.concatenate(s.C)
        dmesh.save(str(OUT / f"{name}.dmesh"), P, T, N=N, COL=np.concatenate([C, np.ones((len(C), 1))], 1), UV0=P[:, :2], materials=["M"])


def lin(*c): return np.array(c, float) / 255 ** 1 if False else (np.array(c, float) / 255) ** 2.2
GRASS, GRASS2, DRY, FERN, FERN2, SORREL, MOSS, BARK, BARKC, ASP, NEEDLE, NEEDLE2, ROCK, WOOD, LEAF, LEAF2 = [lin(*c) for c in ((86, 112, 44), (128, 146, 62), (176, 152, 92), (62, 98, 38), (96, 132, 52), (88, 128, 60), (92, 108, 34), (74, 58, 46), (92, 66, 50), (198, 196, 182), (40, 58, 34), (62, 82, 44), (122, 120, 114), (150, 138, 122), (98, 134, 52), (74, 108, 46))]


def blade(m, r, o, h, w, lean, a, c0, c1, k=5):
    t = np.linspace(0, 1, k); d = np.array([math.cos(a), math.sin(a), 0]); path = o + d * (lean * t[:, None] ** 1.8) + np.array([0, 0, 1.0]) * (h * t[:, None] * (1 - .18 * lean / h * t[:, None])); m.strip(path, np.array([-d[1], d[0], 0]), w * (1 - t) ** .7 + .0004, c0, c1, n=[d[0] * .25, d[1] * .25, .95])


def tuft(name, seed, n, h, spread, w, c0, c1, heads=0):
    r = np.random.default_rng(seed); m = M()
    for i in range(n):
        a = r.random() * 6.28; q = r.random() ** .6 * spread; o = np.array([math.cos(a) * q, math.sin(a) * q, -.02]); hh = h * r.uniform(.5, 1.1); blade(m, r, o, hh, w * r.uniform(.7, 1.3), hh * r.uniform(.15, .75), a + r.normal(0, .7), c0 * r.uniform(.6, .9), c1 * r.uniform(.8, 1.2))
    for i in range(heads):
        a = r.random() * 6.28; o = np.array([math.cos(a), math.sin(a), 0]) * spread * .5 * r.random(); hh = h * r.uniform(1.1, 1.5); d = np.array([math.cos(a), math.sin(a), 0]) * hh * .22; t = np.linspace(0, 1, 6)[:, None]; p = o + d * t ** 2 + np.array([0, 0, hh]) * t; m.strip(p, np.array([-d[1], d[0], 0]) / np.linalg.norm(d), np.r_[.0012, .0012, .001, .006, .008, .001], c1, DRY)
    m.save(name, .5)


def fern(name, seed, n, L, c, c2, droop=.9, w=.13):
    r = np.random.default_rng(seed); m = M()
    for i in range(n):
        a = i * 2.39996 + r.normal(0, .25); l = L * r.uniform(.65, 1.08); rise = r.uniform(.75, 1.25); d = np.array([math.cos(a), math.sin(a), 0]); sd = np.array([-d[1], d[0], 0]); t = np.linspace(0, 1, 15); ph = rise * (1 - droop * 1.35 * t); x = np.cumsum(np.cos(ph)) / 15 * l; z = np.cumsum(np.sin(ph)) / 15 * l; path = d * x[:, None] + np.array([0, 0, 1]) * z[:, None]; cc = c * r.uniform(.75, 1.2) * (1 - .0) + 0 * c2
        m.strip(path, sd, .004 * (1 - t) + .001, cc * .7, cc)
        for k in range(1, 15):
            pw = w * l / L * math.sin(min(1, (k + .8) / 4.2) * 1.57) * (1 - (k / 15.5) ** 2.2) * 1.3
            tang = path[min(k + 1, 14)] - path[k - 1]; tang /= np.linalg.norm(tang); up = np.cross(sd, tang); up = up if up[2] > 0 else -up
            for sg in (-1, 1):
                b = path[k]; tip = b + sd * sg * pw + tang * pw * .28 - np.array([0, 0, 1]) * pw * .18; e = tang * l / 15 * .40; mid = (b + tip) / 2 + np.array([0, 0, 1]) * pw * .06; m.add([b - e, b + e, mid + e * .8, mid - e * .8, tip], [[0, 1, 2], [0, 2, 3], [3, 2, 4]] if sg > 0 else [[1, 0, 2], [2, 0, 3], [2, 3, 4]], [cc * .85, cc * .85, cc, cc, c2 * r.uniform(.8, 1.2)], n=up * .7 + np.array([0, 0, .3]))
    m.save(name)


def leaves(m, r, C, n, size, c0, c1, flat=.3):
    """n small folded leaves at the points C"""
    for i in range(n):
        o = C[r.integers(len(C))] + r.normal(0, size * .8, 3); a = r.random() * 6.28; d = np.array([math.cos(a), math.sin(a), r.normal(-.25, .3)]); d /= np.linalg.norm(d); s = np.cross([0, 0, 1], d); s /= np.linalg.norm(s); s = s + np.array([0, 0, r.normal(0, flat)]); L = size * r.uniform(.6, 1.3); W = L * .34; f = r.random(); c = c0 * (1 - f) + c1 * f; up = np.cross(d, s); up /= np.linalg.norm(up); up = up if up[2] > 0 else -up
        m.add([o, o + d * L * .5 + s * W, o + d * L - np.array([0, 0, L * .15]), o + d * L * .5 - s * W], [[0, 1, 2], [0, 2, 3]], c, n=up)


def bush(name, seed, H, R, stems, nl, size, c0, c1, bark=BARK):
    r = np.random.default_rng(seed); m = M(); pts = []
    for i in range(stems):
        a = r.random() * 6.28; b = r.uniform(.2, 1) * R; t = np.linspace(0, 1, 7)[:, None]; h = H * r.uniform(.6, 1.0); p = np.array([math.cos(a), math.sin(a), 0]) * b * t ** 1.3 + np.array([0, 0, h]) * t ** .85 + np.cumsum(r.normal(0, .02 * H, (7, 3)), 0) * t; m.tube(p, (.012 * H * (1 - .8 * t[:, 0]))*.6, bark, 4); pts.append(p[2:])
        for j in range(4): k = r.integers(2, 6); q = p[k] + np.linspace(0, 1, 4)[:, None] * (np.array([math.cos(a + r.normal(0, 1.2)), math.sin(a + r.normal(0, 1.2)), .5]) * H * .22); m.tube(q, .003 * H * np.linspace(1, .4, 4), bark, 3); pts.append(q)
    leaves(m, r, np.concatenate(pts), nl, size, c0, c1); m.save(name)


def conifer(name, seed, H, r0, base, crown, whorl, c0, c1, bark, droop=.35, nsp=9, bare=0):
    """trunk with flare, whorls of branches; every branch a bent ribbon with twig ribbons left and right"""
    r = np.random.default_rng(seed); m = M(); t = np.linspace(0, 1, 14); sweep = np.cumsum(r.normal(0, .012, (14, 2)), 0) * H * .12; path = np.stack([sweep[:, 0] * t, sweep[:, 1] * t, H * t - .3 * (t == 0)], 1); rad = r0 * ((1 - t) ** .8 * .97 + .03) + r0 * .55 * np.exp(-t * H / 1.1)
    m.tube(path, np.maximum(rad, .01), bark, 12, .05, r); z = base * H; k = 0
    while z < H * .985:
        f = (z / H - base) / (1 - base); prof = math.sin(min(1, (f + .10) / .28) * 1.57) * (1 - f) ** .75; L = crown * prof * 1.05 + .12; ang = .45 * f - droop * (1 - f); nb = 5 if H > 5 else 4
        for b in range(nb):
            if r.random() < (.12 + bare): continue
            a = b * 6.283 / nb + k * 1.1 + r.normal(0, .25); l = L * r.uniform(.6, 1.15); d = np.array([math.cos(a), math.sin(a), 0]); sd = np.array([-d[1], d[0], 0]); s_ = np.linspace(0, 1, 6)[:, None]; o = np.array([np.interp(z / H, t, path[:, 0]), np.interp(z / H, t, path[:, 1]), z + r.normal(0, whorl * .3)]); P = o + d * l * s_ + np.array([0, 0, 1]) * l * (ang * s_ - droop * .7 * s_ ** 2 + .22 * s_ ** 3); m.tube(P, np.linspace(.012 + .006 * l, .004, 6), bark, 3)
            c = c0 * (1 - f) + c1 * f; c = c * r.uniform(.75, 1.25)
            for u in np.linspace(.12, 1, max(4, int(nsp * min(1, .35 + l / 4)))):
                q = o + d * l * u + np.array([0, 0, 1]) * l * (ang * u - droop * .7 * u ** 2 + .22 * u ** 3); w = l * .36 * (1 - .75 * u) + .16
                for sg in (-1, 1): e = q + sd * sg * w + d * w * .7 - np.array([0, 0, 1]) * w * r.uniform(.1, .45); wd = .10 + .035 * l; m.add([q - d * wd, q + d * wd, e + d * wd * .4, e - d * wd * .4], [[0, 1, 2], [0, 2, 3]] if sg > 0 else [[1, 0, 2], [2, 0, 3]], [c * .7, c * .7, c * 1.15, c * 1.15], n=np.array([d[0] * .35, d[1] * .35, .85]))
        z += whorl * (1 - .55 * f); k += 1
    m.save(name)


def aspen(name, seed, H, r0, nl):
    r = np.random.default_rng(seed); m = M(); t = np.linspace(0, 1, 10); sw = np.cumsum(r.normal(0, .02, (10, 2)), 0) * H * .15; path = np.stack([sw[:, 0] * t, sw[:, 1] * t, H * t - .2 * (t == 0)], 1); m.tube(path, r0 * (1 - .9 * t), ASP * .9, 9); pts = []
    for i in range(int(16)):
        z = r.uniform(.42, .98); o = np.array([np.interp(z, t, path[:, k]) for k in range(3)]); a = r.random() * 6.28; l = H * .17 * (1.15 - z) / .6 + .4; P = o + np.linspace(0, 1, 5)[:, None] * np.array([math.cos(a), math.sin(a), .75]) * l + r.normal(0, .06, (5, 3)); m.tube(P, np.linspace(r0 * .22, .008, 5), ASP * .8, 3); pts.append(P[1:] + 0); pts.append(P[2:] + r.normal(0, .5, (3, 3)))
    leaves(m, r, np.concatenate(pts), nl, .20 if H > 6 else .10, lin(150, 170, 66), lin(110, 145, 56)); m.save(name)


def rock(name, seed, D, sq=.7, sub=4, c=ROCK, moss=.7, ang=0):
    import trimesh
    s = trimesh.creation.icosphere(subdivisions=sub); P = s.vertices.copy(); r = np.random.default_rng(seed)
    for i in range(9 + ang * 8): d = r.normal(size=3); d /= np.linalg.norm(d); h = r.uniform(.55, .92) - .12 * ang; P -= np.maximum((P @ d) - h, 0)[:, None] * d * .92
    for f, a in ((2.2, .10), (5, .04), (11, .018)): P *= 1 + a * np.sin(P @ r.normal(size=(3, 1)) * f + r.random() * 6)[:, :1] * np.sin(P @ r.normal(size=(3, 1)) * f)
    P = P * np.array([1, r.uniform(.7, 1), sq]) * D / 2; P[:, 2] += D * sq * .5 * .62; m = M(); N = dmesh.smooth_normals(P, s.faces); g = np.clip(N[:, 2:] * 1.6 - .5, 0, 1) * moss; k = 1 + .25 * np.sin(P @ r.normal(size=(3, 1)) * 14 / D); m.add(P, s.faces, c * k * (1 - g) + MOSS * g); m.save(name)


def logm(name, seed, L, R, c, branches=6, plate=False, mossy=.6):
    r = np.random.default_rng(seed); m = M(); t = np.linspace(0, 1, 16); y = np.cumsum(r.normal(0, .01, 16)) * L * .4 * t; path = np.stack([L * t, y, R * (1 - .45 * t)], 1); rad = R * (1 - .55 * t); s0 = m.n; m.tube(path, rad, c, 12, .06, r); P, C = m.P[-1], np.array(m.C[-1]); g = np.clip((P[:, 2] - np.repeat(path[:, 2], 12)) / np.repeat(rad, 12) * 1.4, 0, 1)[:, None] * mossy; m.C[-1] = C * (1 - g) + MOSS * g; m.P[-1] = P
    for i in range(branches): u = r.uniform(.3, .97); o = np.array([L * u, np.interp(u, t, y), R]); a = r.uniform(-1.2, 1.2); l = R * r.uniform(2, 9); d = np.array([.5, math.sin(a), abs(math.cos(a))]); m.tube(o + np.linspace(0, 1, 5)[:, None] * d * l + np.cumsum(r.normal(0, .03 * l, (5, 3)), 0), np.linspace(R * .22, R * .05, 5), c, 5)
    if plate:
        for i in range(16): a = i / 16 * 6.28; l = R * r.uniform(1.6, 3.4); d = np.array([-.25, math.cos(a), math.sin(a)]); m.tube(np.array([0, 0, R]) + np.linspace(0, 1, 5)[:, None] * d * l + np.cumsum(r.normal(0, .06 * l, (5, 3)), 0), np.linspace(R * .4, R * .06, 5), c * .7, 5)
    m.save(name)


def main():
    for i, x in enumerate("ab"): tuft("grass_forest_" + x, 10 + i, 34, .24, .07, .0032, GRASS * .8, GRASS2); tuft("grass_meadow_" + x, 20 + i, 60, .48, .14, .0034, GRASS, GRASS2, 5); tuft("grass_tall_" + x, 30 + i, 64, .85, .17, .0042, GRASS, DRY * .8 + GRASS2 * .3, 12); tuft("sedge_" + x, 40 + i, 46, .62, .10, .0045, GRASS * .8, GRASS2 * .95); tuft("reed_" + x, 50 + i, 20, 1.5, .16, .008, GRASS * .8, GRASS2 * .85)
    for i, x in enumerate("abc"): fern("fern_sword_" + x, 60 + i, 17 + i, [.95, .75, 1.1][i], FERN, FERN2); fern("fern_lady_" + x, 64 + i, 11, .62, FERN2 * .9, LEAF, .8, .11)
    for i, x in enumerate("ab"): fern("bracken_" + x, 70 + i, 5, .85, lin(150, 84, 40), lin(176, 100, 52), .55, .30); bush("blueberry_" + x, 74 + i, .65, .38, 12, 420, .035, LEAF, LEAF2); bush("salal_" + x, 78 + i, .6, .5, 10, 230, .07, LEAF2 * .8, LEAF * .7); bush("rose_" + x, 82 + i, 1.1, .6, 11, 480, .04, LEAF, LEAF2)
    r = np.random.default_rng(5)
    for v, x in enumerate("ab"):
        m = M()
        for i in range(26):
            a = r.random() * 6.28; q = r.random() ** .5 * .26; o = np.array([math.cos(a) * q, math.sin(a) * q, r.uniform(.05, .11)]); s = r.uniform(.018, .032); c = SORREL * r.uniform(.8, 1.25); m.strip([[o[0], o[1], 0], o], np.array([1, 0, 0]), [.0008, .0008], c * .6, c)
            for k in range(3): b = a + k * 2.094; d = np.array([math.cos(b), math.sin(b), -.12]); e = np.array([-d[1], d[0], 0]); m.add([o, o + d * s + e * s * .62, o + d * s * .88, o + d * s - e * s * .62], [[0, 2, 1], [0, 3, 2]], c, n=[0, 0, 1])
        m.save("sorrel_" + x)
        m = M()
        for i in range(9):
            a = r.random() * 6.28; q = r.random() ** .5 * .2; o = np.array([math.cos(a) * q, math.sin(a) * q, r.uniform(.09, .17)]); m.strip([[o[0], o[1], 0], o], np.array([1, 0, 0]), [.0008, .0008], GRASS, GRASS)
            for k in range(6): b = k * 1.047; d = np.array([math.cos(b), math.sin(b), .1]); e = np.array([-d[1], d[0], 0]); s = .011; m.add([o, o + d * s + e * s * .4, o + d * s * 1.3, o + d * s - e * s * .4], [[0, 2, 1], [0, 3, 2]], lin(235, 235, 228) if v == 0 else lin(120, 130, 205), n=[0, 0, 1])
        m.save("flower_" + x)
    for i, x in enumerate("abc"): rock("moss_" + x, 90 + i, .5, .28, 3, MOSS, 1); rock("pebble_" + x, 94 + i, .07, .6, 1, ROCK, 0)
    for v, x in enumerate("ab"):
        m = M()
        for i in range(22): a = r.random() * 6.28; q = r.random() ** .5 * .4; o = np.array([math.cos(a) * q, math.sin(a) * q, .006 + r.random() * .012]); b = r.random() * 6.28; s = r.uniform(.02, .035); d = np.array([math.cos(b), math.sin(b), r.normal(0, .2)]) * s; e = np.array([-d[1], d[0], r.normal(0, .2) * s]) * .7; c = lin(134, 96, 52) * r.uniform(.5, 1.3); m.add([o - d, o + e, o + d, o - e], [[0, 2, 1], [0, 3, 2]], c, n=[0, 0, 1])
        m.save("leaflitter_" + x); m = M()
        for i in range(16): a = r.random() * 6.28; q = r.random() ** .5 * .45; o = np.array([math.cos(a) * q, math.sin(a) * q, .012]); b = r.random() * 6.28; l = r.uniform(.06, .32); d = np.array([math.cos(b), math.sin(b), r.normal(0, .04)]); m.tube(o + np.linspace(-.5, .5, 4)[:, None] * d * l + r.normal(0, .006, (4, 3)), [.006, .005, .004, .002], BARK * r.uniform(.6, 1.6), 4)
        m.save("twigs_" + x)
    for n, ty in TYPES.items():
        b, x = n.rsplit("_", 1); i = ord(x[0]) - 97; sd = abs(hash(b)) % 1 + 200 + i * 7 + len(b) * 31
        if b == "fir_old": conifer(n, sd, 50, .85, .34, 5.2, 1.15, NEEDLE, NEEDLE2, BARK, .45, 8, .12)
        elif b == "cedar_old": conifer(n, sd, 40, 1.05, .28, 5.0, 1.0, NEEDLE * 1.15, NEEDLE2 * 1.15, BARKC, .62, 9, .05)
        elif b == "fir_edge": conifer(n, sd, 28, .38, .035, 4.6, .72, NEEDLE, NEEDLE2, BARK, .40, 9)
        elif b == "fir_young": conifer(n, sd, 8, .10, .03, 1.9, .36, NEEDLE * 1.15, NEEDLE2 * 1.1, BARK, .15, 7)
        elif b == "cedar_young": conifer(n, sd, 9, .12, .03, 2.1, .36, NEEDLE * 1.25, NEEDLE2 * 1.25, BARKC, .45, 7)
        elif b == "fir_sapling": conifer(n, sd, 1.4, .02, .04, .5, .13, NEEDLE2, NEEDLE2 * 1.3, BARK, .05, 5)
        elif b == "fir_far": conifer(n, sd, 30, .34, .08, 4.0, 2.0, NEEDLE * .95, NEEDLE2 * .9, BARK, .35, 4)
        elif b == "snag": conifer(n, sd, 20, .40, .3, 1.6, 1.4, WOOD, WOOD, WOOD, .1, 0, .3)
        elif b == "aspen": aspen(n, sd, 16, .15, 2600)
        elif b == "aspen_sapling": aspen(n, sd, 3, .025, 300)
        elif b == "maple": bush(n, sd, 3.2, 1.7, 7, 900, .13, lin(140, 168, 60), LEAF)
        elif b == "willow": bush(n, sd, 2.4, 1.2, 16, 1500, .085, lin(120, 138, 70), LEAF2)
        elif b in ("boulder",): rock(n, sd, 1.1, .72, 5)
        elif b == "giant": rock(n, sd, 4.2, .85, 5)
        elif b == "ledge": rock(n, sd, 5.0, .62, 5, ang=1)
        elif b == "stone": rock(n, sd, .22, .62, 2, moss=.15)
        elif b == "cobble":
            m = M(); import trimesh; r2 = np.random.default_rng(sd); s = trimesh.creation.icosphere(subdivisions=1)
            for k in range(60): a = r2.random() * 6.28; q = r2.random() ** .55 * .9; z = np.exp(r2.normal(-2.9, .45)); m.add(s.vertices * z * [1, r2.uniform(.6, 1), .55] + [math.cos(a) * q, math.sin(a) * q, z * .15], s.faces, ROCK * r2.uniform(.6, 1.3))
            m.save(n)
        elif b == "stump": logm(n, sd, .1, .1, BARK, 0); m = M(); t = np.linspace(0, 1, 8); rr = np.random.default_rng(sd); m.tube(np.stack([0 * t, 0 * t, 1.6 * t - .2], 1), .65 * (1 + .5 * np.exp(-t * 6)) * np.r_[np.ones(6), .85, .3], BARKC, 12, .12, rr); m.save(n)
        elif n == "snag_forked":
            m = M(); rr = np.random.default_rng(3)
            for p in ([[0, 0, .12], [1.6, .1, .45], [3.2, -.1, .95], [4.6, .2, 1.25], [6.6, .1, 1.7]], [[1.6, .1, .45], [2.5, .9, .8], [3.6, 1.6, 1.0], [5, 2.2, 1.6]], [[3.2, -.1, .95], [3.9, -.8, 1.5], [4.4, -1.1, 2.1]], [[4.6, .2, 1.25], [5.3, .8, 1.3], [5.9, 1.4, 1.25]], [[2.5, .9, .8], [2.9, 1.2, 1.4], [3.1, 1.7, 1.9]]): p = np.array(p); m.tube(np.stack([np.interp(np.linspace(0, 1, 12), np.linspace(0, 1, len(p)), p[:, k]) for k in range(3)], 1) + np.cumsum(rr.normal(0, .02, (12, 3)), 0), np.linspace(.17 if p[0][0] == 0 else .09, .02, 12), WOOD * 1.1, 7)
            m.save(n)
        elif b.startswith("log_mossy"): logm(n, sd, ty["h"], ty["r"], BARK, 9, True)
        elif b.startswith("log_rotten"): logm(n, sd, ty["h"], ty["r"], lin(120, 74, 48), 0, False, .8)
        elif b == "driftwood": logm(n, sd, ty["h"], ty["r"], WOOD, 5, i % 2 == 0, 0)
        elif b == "branch": logm(n, sd, 2.4, .035, BARK * 1.3, 6, False, .2)
    print(len(list(OUT.glob("*.dmesh"))), "meshes")


main()
