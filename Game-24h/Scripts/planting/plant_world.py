"""Plants the reserve offline. Reads height.npy + maps.npz, writes scatter/*.npz, the ADinoForest binary and the ground cover maps.

    python Scripts/planting/plant_world.py [--src Source_Assets/world] [--out Source_Assets/world/scatter] [--seed 7] [--qa]
Everything is deterministic for a seed. ~1-2 minutes. See Docs/PLANTING.md."""
import argparse, json, os, sys, time
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")      # memory of the shared PC
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
sys.path.insert(0, str(Path(__file__).parent))
from kit import *
from types_ import T, NAMES, IDX, group
ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("--src", default=str(ROOT / "Source_Assets/world")); ap.add_argument("--out", default=str(ROOT / "Source_Assets/world/scatter"))
ap.add_argument("--data", default=str(ROOT / "Content/Data")); ap.add_argument("--seed", type=int, default=7); ap.add_argument("--qa", action="store_true"); ap.add_argument("--noviews", action="store_true"); ap.add_argument("--nofar", action="store_true")
A = ap.parse_args(); SRC, OUT = Path(A.src), Path(A.out); OUT.mkdir(parents=True, exist_ok=True)
RNG = lambda k: np.random.default_rng([A.seed, k])
T0 = time.time()
def log(*a): print(f"[{time.time() - T0:5.0f}s]", *a, flush=True)


# ------------------------------------------------------------------ maps
H = Map(np.load(SRC / "height.npy")); Z = np.load(SRC / "maps.npz"); M = {}
for k in Z.files: M[k] = Map(np.nan_to_num(Z[k].astype(np.float32), nan=-999.0))
if M["stream"].a.max() > 1.5: M["stream"] = Map(np.clip(1.15 - M["stream"].a / 3.6, 0, 1) * (M["shore"].a > -6))      # the file holds the distance to the stream line; here 1 = in the bed, 0 = 4 m away
_h = Map(ndi.gaussian_filter(H.a, 1.0))                                                    # slope and normals without single sample bumps
_gx, _gy = np.gradient(_h.a, _h.step); GX, GY = Map(_gx), Map(_gy)
_h8 = ndi.gaussian_filter(H.a[::4, ::4], 4); _ax, _ay = np.gradient(_h8, H.step * 4); AX, AY = Map(_ax), Map(_ay)   # broad slope direction (~12 m)
REL = Map(H.a[::4, ::4] - ndi.gaussian_filter(H.a[::4, ::4], 10))                          # above (+) or below (-) the 30 m surroundings
def normal(p): n = np.stack([-GX(p), -GY(p), np.ones(len(p))], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)
def z(k): return M["z_" + k]
def grid(n=1009): c = np.linspace(-HALF, HALF, n); return np.stack(np.meshgrid(c, c, indexing="ij"), -1)
G = grid(); GN = G.shape[0]
g = {k: M[k](G) for k in M}
g_alt = H(G); g_dry = g["depth"] < .05
g_slope = np.degrees(np.arctan(np.hypot(AX(G), AY(G))))
log("maps", sorted(M))

# ------------------------------------------------------------------ the list of everything placed
class Bag:
    def __init__(s): s.rows = []
    def add(s, t, p, q, sc, tint=None, zoff=0.0, tag=0, zabs=None):
        """t: names or index array, p (n,2), q quat xyzw, sc uniform scale, tint 0..1 (aspen clone phase / colour), zoff metres"""
        n = len(p)
        if n == 0: return
        t = np.array([IDX[x] for x in t]) if len(np.shape(t)) and isinstance(np.asarray(t).flat[0], str) else np.asarray(t); t = np.broadcast_to(t, n)
        zz = H(p) + zoff if zabs is None else zabs
        s.rows.append(np.rec.fromarrays([t.astype(np.int16), np.concatenate([p, zz[:, None]], 1).astype(np.float32), np.asarray(q, np.float32), np.broadcast_to(sc, n).astype(np.float32),
                                         np.broadcast_to(RNG(len(s.rows) + 999).random(n) if tint is None else tint, n).astype(np.float32), np.full(n, tag, np.int16)], dtype=DT))
    def all(s): return np.concatenate(s.rows) if s.rows else np.zeros(0, DT)
DT = np.dtype([("t", "i2"), ("p", "f4", 3), ("q", "f4", 4), ("s", "f4"), ("tint", "f4"), ("tag", "i2")])
B = Bag()
R_ = np.array([T[n]["r"] for n in NAMES]); C_ = np.array([T[n]["c"] for n in NAMES]); H_ = np.array([T[n]["h"] for n in NAMES]); CAT = np.array([T[n]["cat"] for n in NAMES])


class Solid:
    """trunks, rocks, logs as discs: what later things must keep away from"""
    def __init__(s): s.p = np.zeros((0, 2)); s.r = np.zeros(0)
    def add(s, p, r): s.p = np.concatenate([s.p, p]); s.r = np.concatenate([s.r, np.broadcast_to(r, len(p))])
    def ok(s, p, r): return clear_of(p, r, s.p, s.r)
S = Solid()


def pick(rng, names, n, w=None): ix = np.array([IDX[x] for x in names]); return ix[rng.choice(len(ix), n, p=None if w is None else np.asarray(w) / np.sum(w))]
def upright(rng, p, lean=1.2, follow=.0):
    """trees grow up; a little random lean, small ones follow the slope a bit"""
    n = len(p); N = normal(p) * follow + np.array([0, 0, 1.0]) * (1 - follow); a = rng.random(n) * 6.283; k = np.radians(np.abs(rng.normal(0, lean, n)))
    N = N + np.stack([np.cos(a) * k, np.sin(a) * k, 0 * a], -1); N /= np.linalg.norm(N, axis=-1, keepdims=True); return q_up(N, rng.random(n) * 360)


# ------------------------------------------------------------------ openings: natural gaps, rock, water, camp, trail strips, named views
rng = RNG(1)
import views as V
VIEW = {} if A.noviews else V.build(H, M, normal)
gp, gs = candidates(rng, Map(np.where(g["z_oldforest"] > .5, 62., np.where(g["z_youngforest"] > .5, 85., 1e9))), per=1.2)
gk = thin(gp, gs * rng.uniform(.5, 1.3, len(gp)), rng.random(len(gp))); GAP = gp[gk]; GAPR = np.clip(rng.lognormal(1.95, .42, len(GAP)), 4, 17)
def gap_d(p):
    """<1 inside a gap where an old tree fell, irregular outline"""
    d, i = cKDTree(GAP).query(p, k=3); e = 1 + .35 * noise(p, 7, 91, 2); return (d / (GAPR[i] * e[:, None])).min(1)
OPEN = V.Mask(VIEW)                                        # OPEN.trees(p) False where a named view must stay open
def land(p, water=.02, camp=.35): return (M["depth"](p) < water) & (z("camp")(p) < camp)
def trail_ok(p, r, half=1.6): return M["trail"](p) > half + r
log("gaps", len(GAP))

# ------------------------------------------------------------------ A. old giants, B. main canopy
wood_old = np.clip(g["z_oldforest"], 0, 1); wood_yng = np.clip(g["z_youngforest"], 0, 1); steep = step(34, 47, g_slope)
bare = np.maximum.reduce([step(.35, .7, g["z_rock"]), step(.3, .6, g["z_gravel"]), step(.3, .7, g["z_camp"]), step(.55, .95, g["z_marsh"]) * .8])
far_out = step(1150, 1480, np.abs(G).max(-1))
age = noise(G, 210, 15, 3)                                                     # stand age patches: >0 mature and open with relict giants, <0 dense pole wood
glade = step(.62, .95, noise(G, 95, 16, 3)) * (wood_yng > .5) * (1 - .6 * np.exp(-np.clip(g["shore"], 0, 200) / 40))     # small natural clearings of the younger forest
bare = np.maximum(bare, glade * .95)
_d = np.hypot(G[..., 0] + 650, G[..., 1] - 650); crag = step(360, 190, _d) * step(-.25, .45, noise(G, 55, 17, 3)) * step(7, 15, np.degrees(np.arctan(np.hypot(GX(G), GY(G)))))      # ankylosaur country (anchor Ledges): rocky benches between the trees
rocky = np.maximum(g["z_rock"], .85 * crag)
lake = (np.abs(g["water_z"]) < .05) & (g["depth"] > .02); deep_in = step(1.5, 7, -g["shore"]) * lake               # stones lie at the lake shore, not all over the shallows
lakeside = np.exp(-np.clip(g["shore"], 0, 200) / 22) * (g["shore"] > 0)

rng = RNG(2)
sp = np.where(wood_old > .35, 12.5 / np.sqrt(np.clip(wood_old, .4, 1)), np.where(wood_yng > .4, (34 - 17 * lakeside) * np.exp(-.55 * np.clip(age, -.6, .9)), 1e9)); sp = np.where((bare > .5) | ~g_dry, 1e9, sp * (1 + 1.5 * steep))
p, s = candidates(rng, Map(sp), per=2.0); r = s * np.exp(rng.normal(0, .30, len(p))) * .95
ok = land(p) & (M["shore"](p) > 3) & (gap_d(p) > 1) & OPEN.trees(p, 3); p, r = p[ok], r[ok]
size = np.clip(rng.normal(.93, .13, len(p)) + .10 * noise(p, 60, 11) - .003 * np.degrees(np.arctan(np.hypot(AX(p), AY(p)))), .62, 1.22)
wet = M["moisture"](p); ced = rng.random(len(p)) < np.clip((wet - .38) * 1.9 + .25 * noise(p, 45, 12, 2), .04, .85)
t = np.where(ced, pick(rng, group("cedar_old"), len(p)), pick(rng, group("fir_old"), len(p))); size = np.where(ced, size * 1.02, size)
ok = trail_ok(p, R_[t] * size * 1.35); p, r, size, t = p[ok], r[ok], size[ok], t[ok]
k = thin(p, r, -size + rng.random(len(p)) * .3); GI = (p[k], t[k], size[k])
log("giants", k.sum())

rng = RNG(3)
fw = np.maximum(wood_old * .9, wood_yng)
sp = np.where(wood_old > .5, 7.6, (5.7 + 1.6 * far_out + 1.2 * step(180, 330, g_alt)) * (1 + .32 * np.clip(age, -.7, .9))); sp = np.where((fw > .33) & (bare < .5) & g_dry, sp / np.sqrt(np.clip(fw, .35, 1)) * (1 + 1.2 * steep), 1e9)
p, s = candidates(rng, Map(sp), per=2.0)
stand = noise(p, 55, 21, 3)                                                    # stands: dense pole wood next to open older patches
r = s * np.exp(rng.normal(0, .34, len(p))) * (1 + .35 * stand)
ok = land(p) & (M["shore"](p) > 2) & OPEN.trees(p, 2); gd = gap_d(p); ok &= gd > .85 + .3 * rng.random(len(p))
ok &= rng.random(len(p)) < np.clip(1.05 + .5 * noise(p, 22, 22, 2), .35, 1)
old = z("oldforest")(p) > .5; size = np.where(old, rng.normal(.60, .10, len(p)), rng.normal(.54, .085, len(p)) + .08 * stand + .13 * np.clip(Map(age)(p), -1, 1)); size = np.clip(size, .34, .85)
ced = rng.random(len(p)) < np.clip((M["moisture"](p) - .42) * 1.7 + .2 * noise(p, 45, 12, 2) + .15 * old, .03, .8)
t = np.where(ced, pick(rng, group("cedar_old"), len(p)), pick(rng, group("fir_old"), len(p)))
ok &= trail_ok(p, R_[t] * size * 1.3); p, r, size, t = p[ok], r[ok], size[ok], t[ok]
a = clear_of(p, R_[t] * size + 1.1 + r * .22, GI[0], R_[GI[1]] * GI[2] + .8); p, r, size, t = p[a], r[a], size[a], t[a]
k = thin(p, r, rng.random(len(p)) - size); MI = (p[k], t[k], size[k])
log("main canopy", k.sum())

# aspen clones
rng = RNG(4)
za = z("aspen"); alt_ok = g_alt < 330
sp = np.where((g["z_aspen"] > .3) & g_dry, 33., np.where((wood_yng > .4) & g_dry & alt_ok & (g_slope < 32), 175 - 95 * np.clip(lakeside + np.exp(-g["shore"].clip(0) / 60) * .6, 0, 1), 1e9)); sp = np.where(bare > .5, 1e9, sp)
p, s = candidates(rng, Map(sp), per=1.6); ok = land(p) & (M["shore"](p) > 5); p, s = p[ok], s[ok]
k = thin(p, s * rng.uniform(.7, 1.3, len(p)), rng.random(len(p))); CL = p[k]; ncl = len(CL)
CR = rng.uniform(11, 24, ncl) * np.where(za(CL) > .3, 1, .62); ca = np.arctan2(AY(CL), AX(CL)) + np.pi / 2 + rng.normal(0, .4, ncl); el = rng.uniform(1.0, 1.7, ncl); CT = rng.random(ncl)
CS = np.clip(rng.normal(1.0, .16, ncl), .7, 1.3)
def clone(p, k=5):
    d, i = cKDTree(CL).query(p, k=k); v = p[:, None] - CL[i]; c, s_ = np.cos(ca[i]), np.sin(ca[i]); u = (v[..., 0] * c + v[..., 1] * s_) / el[i]; w = (-v[..., 0] * s_ + v[..., 1] * c) * el[i] ** .3
    e = np.hypot(u, w) / (CR[i] * (1 + .32 * noise(p, 9, 41, 2))[:, None]); j = e.argmin(1); a = np.arange(len(p)); return e[a, j], i[a, j]
gflat = G.reshape(-1, 2); e, _ = clone(gflat); e = e.reshape(GN, GN)
p, s = candidates(rng, Map(np.where((e < 1.35) & g_dry & (bare < .5), 3.1, 1e9)), per=2.0)
e, ci = clone(p); ok = land(p) & (M["shore"](p) > 2.5) & OPEN.trees(p, 1) & (e < 1.0 + .25 * rng.random(len(p))) & (np.degrees(np.arctan(np.hypot(AX(p), AY(p)))) < 40); p, e, ci = p[ok], e[ok], ci[ok]
r = 3.3 * np.exp(rng.normal(0, .38, len(p))) * (.75 + .5 * CS[ci]) * (1 + .3 * noise(p, 12, 42)); k = thin(p, r, rng.random(len(p))); p, e, ci = p[k], e[k], ci[k]
size = np.clip(CS[ci] * (1.05 - .42 * e ** 2) * np.exp(rng.normal(0, .12, len(p))), .28, 1.4); t = pick(rng, group("aspen"), len(p))
ok = trail_ok(p, .25) & clear_of(p, R_[t] * size + .9, GI[0], R_[GI[1]] * GI[2] + 1.2); p, e, ci, size, t = p[ok], e[ok], ci[ok], size[ok], t[ok]
AS = (p, t, size, np.clip(CT[ci] + rng.normal(0, .05, len(p)), 0, 1)); log("aspens", len(p), "clones", ncl)
# conifers of the main canopy give way inside clones, some dark firs stay between them
def give_way(L, keep):
    e, _ = clone(L[0]); m = (e > 1.12) | (rng.random(len(e)) < keep); return tuple(x[m] for x in L)
GI = give_way(GI, .15); MI = give_way(MI, .05)
sp = np.where((g["z_aspen"] > .3) & g_dry & (bare < .5), 9.5, 1e9); p, s = candidates(rng, Map(sp), per=2)
e, _ = clone(p); q_ = noise(p, 38, 43, 2); ok = land(p) & trail_ok(p, 1.2) & OPEN.trees(p, 3) & (((e > .95) & (q_ > -.12)) | (rng.random(len(p)) < .07)); p = p[ok]
r = 8.5 * np.exp(rng.normal(0, .45, len(p))); k = thin(p, r, rng.random(len(p))); p = p[k]; AF = (p, pick(rng, group("fir_edge"), len(p)), np.clip(rng.normal(.82, .24, len(p)), .3, 1.35))
a = clear_of(AF[0], 1.6, AS[0], np.full(len(AS[0]), .4)); AF = tuple(x[a] for x in AF); log("firs among aspens", len(AF[0]))

# lone meadow trees, singly and in small families
rng = RNG(5)
p, s = candidates(rng, Map(np.where((g["z_meadow"] > .45) & g_dry & (g["z_marsh"] < .5), 60., 1e9)), per=1.5); p = p[thin(p, s * rng.uniform(.6, 1.4, len(p)), rng.random(len(p)))]
n = rng.choice([1, 1, 1, 2, 3, 5], len(p)); q_ = np.repeat(p, n, 0) + np.where(np.arange(n.sum()) >= 0, 1, 0)[:, None] * rng.normal(0, 4.2, (n.sum(), 2)); first = np.r_[0, np.cumsum(n)[:-1]]; q_[first] = p
size = np.clip(rng.normal(.62, .2, len(q_)), .2, 1.1); size[first] = np.clip(rng.normal(1.0, .16, len(p)), .7, 1.35)
ok = land(q_) & trail_ok(q_, 1.5) & OPEN.trees(q_, 4) & (M["shore"](q_) > 3); LO = (q_[ok], pick(rng, group("fir_edge"), ok.sum()), size[ok]); log("meadow trees", ok.sum())

# ------------------------------------------------------------------ light: what the crowns leave open; edge trees keep their lower branches
def cover(Ls):
    a = np.zeros((GN, GN), np.float32)
    for L, f in Ls: a += splat(L[0], np.maximum(C_[L[1]] * L[2] ** .8, .6), GN) * f
    return a
cov = cover([(GI, .8), (MI, .8), (AS, .55), (AF, .9), (LO, .9)]); COV = Map(np.clip(cov, 0, 1.6))
near = Map(ndi.gaussian_filter(np.clip(cov, 0, 1), 9 / 3.0)); wide = Map(ndi.gaussian_filter(np.clip(cov, 0, 1), 20 / 3.0))
def edgeness(p):                                       # least cover on a ring 9 m away: an open side means light down to the ground
    best = np.ones(len(p))
    for a in np.arange(0, 360, 45): best = np.minimum(best, near(p + 11 * np.array([np.cos(np.radians(a)), np.sin(np.radians(a))])))
    return 1 - best
rng = RNG(6)
def to_edge(L, lo, hi, keep_old=.35):
    """trees at an opening become the edge form of the same height"""
    e = edgeness(L[0]); m = (rng.random(len(e)) < step(lo, hi, e)) & (rng.random(len(e)) > keep_old * (H_[L[1]] * L[2] > 38)); t, s = L[1].copy(), L[2].copy()
    hh = H_[t] * s; t[m] = pick(rng, group("fir_edge"), m.sum()); s[m] = np.clip(hh[m] / 28 * rng.uniform(.8, 1.02, m.sum()), .5, 1.35); return (L[0], t, s), m
MI, m1 = to_edge(MI, .80, .97, .0); GI, m2 = to_edge(GI, .84, .98, .6); log("edge form", m1.sum(), m2.sum())

# ------------------------------------------------------------------ C. young trees: in gaps, at the edges, in patches under thin crowns
rng = RNG(7)
wood = np.maximum(wood_old, wood_yng); lightg = 1 - np.clip(ndi.gaussian_filter(np.clip(cov, 0, 1), 4 / 3.0), 0, 1)
sp = np.where((np.maximum(wood, g["z_aspen"] * .8) > .3) & g_dry & (bare < .5), 4.0, 1e9); p, s = candidates(rng, Map(sp), per=1.3)
L_ = Map(lightg)(p); patch = noise(p, 26, 71, 3); pr = np.clip(.9 * step(.2, .62, L_) * step(-.2, .55, patch) + .45 * step(.5, .95, patch), 0, 1) * (1 - .55 * step(150, 330, H(p)))
gd = gap_d(p); pr = np.maximum(pr, .75 * (gd < .9) * step(-.6, .1, patch)); pr *= 1 - .6 * (z("aspen")(p) > .4)
ok = land(p) & (rng.random(len(p)) < pr) & (M["shore"](p) > 1.5) & OPEN.small(p, 1); p = p[ok]
size = np.clip(np.exp(rng.normal(-.35, .55, len(p))) * (1 + .4 * noise(p, 15, 72)), .16, 1.6); r = 1.2 + 2.6 * size * np.exp(rng.normal(0, .3, len(p)))
ced = rng.random(len(p)) < np.clip((M["moisture"](p) - .4) * 1.6, .05, .65); hh = 8 * size * np.exp(rng.normal(0, .18, len(p))); yf = np.array([IDX["fir_young_" + "abcd"[k]] for k in np.digitize(-hh, [-9, -5.8, -3.8])], int); t = np.where(ced, pick(rng, group("cedar_young"), len(p)), yf)      # the mesh built nearest to this height
ok = trail_ok(p, .35 + .9 * size); p, r, size, t = p[ok], r[ok], size[ok], t[ok]; k = thin(p, r, rng.random(len(p))); p, size, t = p[k], size[k], t[k]
for L in (GI, MI, AS, AF, LO):
    a = clear_of(p, .5 + .35 * size, L[0], R_[L[1]] * L[2] * 1.4 + .35); p, size, t = p[a], size[a], t[a]
YO = (p, t, size); log("young", len(p))

# standing dead trees
sp = np.where((wood > .4) & g_dry & (bare < .7), 34 - 12 * wood_old, np.where(g["z_marsh"] > .4, 30, 1e9)); p, s = candidates(rng, Map(sp), per=1.4)
ok = land(p, .25) & trail_ok(p, .8) & OPEN.trees(p, 2); p, s = p[ok], s[ok]; k = thin(p, s * rng.uniform(.4, 1.4, len(p)), rng.random(len(p))); p = p[k]; SN = (p, pick(rng, group("snag"), len(p)), np.clip(rng.normal(.8, .28, len(p)), .3, 1.4))
a = clear_of(p, R_[SN[1]] * SN[2] + .7, np.concatenate([GI[0], MI[0], AS[0]]), np.concatenate([R_[L[1]] * L[2] for L in (GI, MI, AS)]) + .5); SN = tuple(x[a] for x in SN); log("snags", a.sum())

# hand placed things of the named views win over everything random near them
VP = V.items(VIEW)
def yield_to_views(L, rr=None):
    if not VP: return L
    q_ = np.array([i["p"] for i in VP]); rq = np.array([i.get("room", 1.5) for i in VP]); m = clear_of(L[0], R_[L[1]] * L[2], q_, rq); return tuple(x[m] for x in L)
GI, MI, AS, AF, LO, YO, SN = [yield_to_views(L) for L in (GI, MI, AS, AF, LO, YO, SN)]
for L, lean, zo in ((GI, .9, .10), (MI, 1.3, .08), (AF, .9, .05), (LO, 1.0, .05), (YO, 2.5, .03), (SN, 4.0, .12)):
    B.add(L[1], L[0], upright(rng, L[0], lean), L[2], None, -zo - .5 * R_[L[1]] * L[2] * np.hypot(GX(L[0]), GY(L[0])).clip(0, 1)); S.add(L[0], R_[L[1]] * L[2] * 1.25)
B.add(AS[1], AS[0], upright(rng, AS[0], 2.6), AS[2], AS[3], -.05); S.add(AS[0], R_[AS[1]] * AS[2] * 1.25)
for i in VP:
    if CAT[IDX[i["t"]]] != "log": V.put(B, S, i, H, normal, IDX, R_, M)

# saplings
sp = np.where((wood > .3) & g_dry & (bare < .5), 3.2, 1e9); p, s = candidates(rng, Map(sp), per=.8); L_ = Map(lightg)(p)
ok = land(p) & (rng.random(len(p)) < step(.25, .7, L_) * step(.0, .7, noise(p, 13, 73, 2)) * .5) & trail_ok(p, .1, 1.2) & OPEN.small(p, .5); p = p[ok]; p = p[S.ok(p, .35)]
B.add(pick(rng, group("fir_sapling"), len(p)), p, upright(rng, p, 3, .1), rng.uniform(.4, 1.6, len(p)), None, -.02); n1 = len(p)
e_ = Map(np.where((e := clone(gflat)[0].reshape(GN, GN)) < 1.7, 2.6, 1e9) + 0 * g_alt); p, s = candidates(rng, e_, per=.9); ee, ci = clone(p)
ok = land(p) & (rng.random(len(p)) < np.where(ee > .85, .55, .12) * step(-.3, .4, noise(p, 11, 74, 2))) & trail_ok(p, .3, 1.2) & OPEN.small(p, .5); p, ci = p[ok], ci[ok]; a = S.ok(p, .4); p, ci = p[a], ci[a]
B.add(pick(rng, group("aspen_sapling"), len(p)), p, upright(rng, p, 5, .1), np.clip(np.exp(rng.normal(-.1, .45, len(p))), .35, 2), CT[ci], -.02); log("saplings", n1, len(p))

# ------------------------------------------------------------------ tall shrubs
rng = RNG(8)
canopy_all = np.clip(cov, 0, 1); near2 = Map(ndi.gaussian_filter(canopy_all, 1.6))
sp = np.where((np.maximum.reduce([wood, g["z_aspen"], g["z_meadow"]]) > .3) & g_dry & (bare < .6), 3.6, 1e9); p, s = candidates(rng, Map(sp), per=1.3); L_ = 1 - near2(p); tr = M["trail"](p)
pr = step(.2, .55, L_) * step(-.15, .5, noise(p, 19, 81, 3)) * (.35 + .65 * M["moisture"](p)) + z("meadow")(p) * (M["shore"](p) > 3) * .34 * step(.52, .9, noise(p, 34, 85, 2)) + .30 * np.exp(-((tr - 3.6) / 1.8) ** 2) * step(-.2, .5, noise(p, 14, 82, 2)); pr *= 1 - .8 * step(170, 300, H(p))
ok = land(p) & (rng.random(len(p)) < pr) & OPEN.small(p, 1.5); p = p[ok]; size = np.clip(np.exp(rng.normal(-.12, .28, len(p))), .45, 1.45); t = pick(rng, group("maple"), len(p), [.6, 1.5, 1]); ok = trail_ok(p, .55 * C_[t] * size, 1.3); p, size, t = p[ok], size[ok], t[ok]
k = thin(p, 1.45 * C_[t] * size + rng.uniform(0, 1.8, len(p)), rng.random(len(p))); p, size, t = p[k], size[k], t[k]; a = S.ok(p, .35); p, size, t = p[a], size[a], t[a]
B.add(t, p, upright(rng, p, 5, .15), size, None, -.04); log("maple / hazel", len(p))
bank = np.exp(-np.clip(g["shore"], 0, 99) / 7) * (g["shore"] > .4); stream_ = np.clip(g["stream"], 0, 1)
want = np.clip(g["z_willow"] + .55 * bank * step(.45, .8, g["moisture"]) * (wood_old < .5) + .5 * g["z_marsh"] + .25 * (stream_ > .15) * lightg, 0, 1)
p, s = candidates(rng, Map(np.where((want > .15) & g_dry & (g["z_camp"] < .1), 2.1, 1e9)), per=1.5)
ok = land(p, .10) & (rng.random(len(p)) < Map(want)(p) * step(-.45, .25, noise(p, 24, 83, 3))) & OPEN.small(p, 1.5) & (M["shore"](p) > .3); p = p[ok]; size = np.clip(np.exp(rng.normal(-.05, .35, len(p))) * (1 + .3 * noise(p, 17, 84)), .35, 1.8)
t = pick(rng, group("willow"), len(p), [1, 1.3, 1.2]); ok = trail_ok(p, .55 * C_[t] * size, 1.3); p, size, t = p[ok], size[ok], t[ok]; k = thin(p, 1.15 * C_[t] * size + rng.uniform(0, .9, len(p)), rng.random(len(p))); p, size, t = p[k], size[k], t[k]; a = S.ok(p, .3); p, size, t = p[a], size[a], t[a]
B.add(t, p, upright(rng, p, 6, .2), size, None, -.05); log("willow", len(p))

# ------------------------------------------------------------------ rocks
rng = RNG(9)
def rocks(p, names, scale, sink=.28, tilt=.8, tag=0):
    t = pick(rng, names, len(p)); n = normal(p) * tilt + np.array([0, 0, 1.0]) * (1 - tilt) + rng.normal(0, .10, (len(p), 3)); n /= np.linalg.norm(n, axis=1, keepdims=True)
    B.add(t, p, q_up(n, rng.random(len(p)) * 360), scale, None, -sink * H_[t] * scale); return t
# giant erratics and the blocks around them
sp = np.where((np.maximum(wood, g["z_meadow"] * .5) > .3) & (g["depth"] < .6) & (g["z_camp"] < .05), 135 - 85 * np.clip(rocky, 0, 1), np.where(rocky > .4, 55, 1e9)); p, s = candidates(rng, Map(sp), per=1.2)
sc = rng.uniform(.55, 1.25, len(p)); ok = trail_ok(p, 2.7 * sc, 1.7) & OPEN.trees(p, 5); p, sc, s = p[ok], sc[ok], s[ok]; k = thin(p, s * rng.uniform(.5, 1.5, len(p)), rng.random(len(p))); p, sc = p[k], sc[k]; a = S.ok(p, 2.6 * sc); p, sc = p[a], sc[a]
rocks(p, group("giant"), sc, .25, .5); S.add(p, 2.4 * sc); GR = (p, sc); log("giant rocks", len(p))
if len(p):
    n = rng.integers(3, 10, len(p)); c = np.repeat(np.arange(len(p)), n); a_ = rng.random(len(c)) * 6.28; d = 2.6 * sc[c] + rng.exponential(2.6, len(c)); q_ = p[c] + np.stack([np.cos(a_), np.sin(a_)], 1) * d[:, None] - np.stack([AX(p[c]), AY(p[c])], 1) * d[:, None] * 1.2
else: q_ = np.zeros((0, 2))
fields = np.clip(.75 * rocky + .30 * step(.35, .9, noise(G, 70, 91, 3)) * wood + .35 * step(.2, .8, stream_) + .30 * np.exp(-np.abs(g["shore"]) / 5) * step(0, .6, noise(G, 45, 92, 2)), 0, 1) * (1 - .93 * deep_in)
p, s = candidates(rng, Map(np.where((fields > .1) & (g["depth"] < 1.2) & (g["z_camp"] < .05), 3.6 / np.sqrt(np.clip(fields, .1, 1)), 1e9)), per=1.0); p = np.concatenate([q_, p[rng.random(len(p)) < step(-.5, .5, noise(p, 9, 93, 2))]])
sc = np.clip(.30 * rng.pareto(1.9, len(p)) + .28, .28, 2.0) * (.8 + .4 * rng.random(len(p))); ok = trail_ok(p, .8 * sc, 1.5) & OPEN.small(p, 1) & (M["depth"](p) < .9); p, sc = p[ok], sc[ok]; k = thin(p, 1.5 * sc, -sc); p, sc = p[k], sc[k]; a = S.ok(p, .75 * sc); p, sc = p[a], sc[a]
rocks(p, group("boulder"), sc, .30, .8); S.add(p, .75 * sc); log("boulders", len(p))
# streams and riffles: stones and cobble groups by the force of the water
force = np.clip(np.maximum(stream_, .8 * g["z_gravel"] * step(-14, 1, g["shore"] * -1)), 0, 1) * (1 - .95 * deep_in)
p, s = candidates(rng, Map(np.where((force > .12) & (g["depth"] < .7), 1.35 / np.sqrt(np.clip(force, .15, 1)), 1e9)), per=.9); p = p[rng.random(len(p)) < step(-.6, .5, noise(p, 6, 94, 2))]
sc = np.clip(np.exp(rng.normal(.35, .55, len(p))), .5, 4.2); ok = (M["trail"](p) > .3 + .15 * sc) & (M["depth"](p) < .9) & OPEN.small(p, 0); p, sc = p[ok], sc[ok]; k = thin(p, .42 * sc, -sc); p, sc = p[k], sc[k]; a = S.ok(p, .16 * sc); p, sc = p[a], sc[a]
rocks(p, group("stone"), sc, .32, .9); log("stream stones", len(p))
p, s = candidates(rng, Map(np.where((force > .2) & (g["depth"] < .5), 3.4, 1e9)), per=1.0); ok = rng.random(len(p)) < step(-.4, .4, noise(p, 11, 95, 2)); p = p[ok]; p = p[thin(p, np.full(len(p), 2.4), rng.random(len(p)))]
rocks(p, group("cobble"), rng.uniform(.7, 1.35, len(p)), .25, 1.0); log("cobble groups", len(p))
# ledges: benches along the contour of steep rocky slopes
sl = np.degrees(np.arctan(np.hypot(GX(G), GY(G)))); want = (rocky > .35) & (g["depth"] <= 0) & (sl > np.where(crag > .4, 11, 17))
p, s = candidates(rng, Map(np.where(want, 6.5, 1e9)), per=1.6); band = np.abs(((H(p) + 3.0 * noise(p, 60, 96, 2)) / 9.0) % 1 - .5) * 2; ok = (band > .72) & trail_ok(p, 3.0, 1.7) & OPEN.trees(p, 4) & (noise(p, 35, 97, 2) > -.25); p = p[ok]; p = p[thin(p, np.full(len(p), 5.2), rng.random(len(p)))]
sc = np.clip(rng.normal(.95, .22, len(p)), .5, 1.6); a = S.ok(p, 1.2 * sc); p, sc = p[a], sc[a]; down = np.degrees(np.arctan2(-AY(p), -AX(p))) + rng.normal(0, 14, len(p)); n = normal(p) * .25 + np.array([0, 0, .75]); n /= np.linalg.norm(n, axis=1, keepdims=True)
B.add(pick(rng, group("ledge"), len(p)), p, q_up(n, down), sc, None, -.42 * 3.2 * sc); S.add(p, 2.2 * sc); log("ledges", len(p))

# ------------------------------------------------------------------ dead wood
rng = RNG(10)
def lay(names, p, yaw, scale, sink=.18, room=.12, bridge=.5, tag=0, need=True, t=None):
    """a log from its thick end at p towards yaw, both ends on the ground; dropped where the ground is too uneven or a trunk stands in the way"""
    t = pick(rng, names, len(p)) if t is None else t; L = H_[t] * scale; r = R_[t] * scale; d = np.stack([np.cos(np.radians(yaw)), np.sin(np.radians(yaw))], 1); k = np.linspace(0, 1, 9)
    pts = p[:, None] + d[:, None] * (L[:, None] * k[None])[..., None]; h = H(pts); wd = M["depth"](pts); hh = np.maximum(h, np.where(wd > .02, M["water_z"](pts) - .3 * r[:, None], h))
    # support line: lowest straight line that is nowhere more than `sink` radii under the ground
    a = h[:, 0]; b = h[:, -1]; up = (h - (a[:, None] + (b - a)[:, None] * k)).max(1); gap = -(h - ((a + up)[:, None] + (b - a)[:, None] * k)).min(1); bury = np.minimum(up, .5 * r)
    ok = (gap - bury < bridge + r * .4) & (np.abs(b - a) / L < .75)
    if need:
        mid = pts[:, 1:-1]; cl = np.ones(len(p), bool); qq = mid.reshape(-1, 2); cl = S.ok(qq, np.repeat(r + room, 7)).reshape(len(p), 7).all(1); tr = (M["trail"](pts) > 1.35 + r[:, None]).all(1); ok &= cl & tr & OPEN.small(pts[:, 4], 2) & OPEN.small(pts[:, 8], 2) & (z("camp")(pts).max(1) < .1)
    zz = np.array([a + up - bury, b + up - bury]).T; f = np.stack([d[:, 0] * L, d[:, 1] * L, zz[:, 1] - zz[:, 0]], 1); a_ = rng.uniform(-.5, .5, len(p)); up_ = np.stack([-d[:, 1] * a_, d[:, 0] * a_, np.ones(len(p))], 1)
    B.add(t[ok], p[ok], q_frame(f[ok], up_[ok]), scale[ok], None, tag=tag, zabs=(zz[:, 0] - sink * r)[ok])
    for i in range(0, 9, 1): S.add(pts[ok, i], r[ok])
    LOGS.append(np.concatenate([p[ok], pts[ok, -1], r[ok, None]], 1)); return ok
LOGS = []
for i in VP:
    if CAT[IDX[i["t"]]] == "log": q0 = np.array([i["p"]], float); lay([i["t"]], q0, np.array([i["yaw"]]), np.array([i["s"]]), i.get("sink", .15), bridge=9, need=False, tag=1)
# fallen giants: mostly from the gaps, downhill or with the storm wind (towards north-east)
def fall_dir(p, w=.55): s_ = np.hypot(AX(p), AY(p)); dn = np.arctan2(-AY(p), -AX(p)); a = np.where(rng.random(len(p)) < w * np.clip(s_ * 5, .15, 1), dn + rng.normal(0, .6, len(p)), np.radians(40) + rng.normal(0, .8, len(p))); return np.degrees(a)
p1 = np.repeat(GAP, 2, 0) + rng.normal(0, 4, (len(GAP) * 2, 2)); p, s = candidates(rng, Map(np.where((wood > .35) & g_dry & (bare < .7), 24 - 8 * wood_old, 1e9)), per=1.7); p = np.concatenate([p1, p]); ok = land(p) & OPEN.small(p, 3); p = p[ok]
ok = lay(group("log_mossy"), p, fall_dir(p), np.clip(rng.normal(.95, .22, len(p)), .45, 1.4), .22, bridge=.55); log("fallen trunks", ok.sum())
# trunks over streams
p, s = candidates(rng, Map(np.where((stream_ > .2) & (np.maximum(wood, .3) > .3), 26., 1e9)), per=1.3); gsx, gsy = np.gradient(ndi.gaussian_filter(stream_, 1.2)); across = np.degrees(np.arctan2(Map(gsy)(p), Map(gsx)(p))) + rng.normal(0, 22, len(p)); sc = np.clip(rng.normal(.85, .2, len(p)), .5, 1.3)
p = p - np.stack([np.cos(np.radians(across)), np.sin(np.radians(across))], 1) * 5.2 * sc[:, None]; ok = lay(["log_mossy_b", "log_mossy_c"], p, across, sc, .1, bridge=2.2); log("over streams", ok.sum())
# rotten pieces, some with their end at the trail as in Style/02
p, s = candidates(rng, Map(np.where((wood > .4) & g_dry & (bare < .7), 19 - 7 * wood_old, 1e9)), per=1.4); p = p[land(p) & OPEN.small(p, 2)]; ok = lay(group("log_rotten"), p, rng.random(len(p)) * 360, np.clip(rng.normal(1, .25, len(p)), .5, 1.6), .3, bridge=.3); log("rotten logs", ok.sum())
# beach and gravel bars
beach = np.exp(-np.clip(g["shore"] - 1.2, 0, 99) / 3.2) * (g["shore"] > .2); w = np.maximum(beach * step(.0, .7, noise(G, 60, 101, 2)), .8 * g["z_gravel"] * (g["shore"] > .3)); p, s = candidates(rng, Map(np.where(w > .22, 11 / np.sqrt(np.clip(w, .2, 1)), 1e9)), per=1.4); p = p[OPEN.small(p, 3)]
gs_ = np.gradient(ndi.gaussian_filter(g["shore"], 1.5)); along = np.degrees(np.arctan2(Map(gs_[1])(p), Map(gs_[0])(p))) + 90 + rng.normal(0, 26, len(p)) + 180 * (rng.random(len(p)) < .5)
ok = lay(group("driftwood"), p, along, np.clip(np.exp(rng.normal(-.1, .4, len(p))), .35, 1.9), .2, bridge=.35); log("driftwood", ok.sum())
# branches on the forest floor and at the shore
p, s = candidates(rng, Map(np.where((np.clip(cov, 0, 1) > .25) & (np.maximum(wood, g["z_aspen"]) > .3) & g_dry, 5.5, np.where(beach > .4, 7, 1e9))), per=.9); p = p[land(p) & OPEN.small(p, 0) & (rng.random(len(p)) < step(-.7, .5, noise(p, 16, 102, 2)))]
ok = lay(group("branch"), p, rng.random(len(p)) * 360, np.clip(np.exp(rng.normal(0, .35, len(p))), .4, 2), .0, room=-.1, bridge=.16); log("branches", ok.sum())
# stumps
p, s = candidates(rng, Map(np.where((wood > .35) & g_dry & (bare < .6), 30 - 10 * wood_old, 1e9)), per=1.3); p = p[land(p) & trail_ok(p, .9) & OPEN.small(p, 2)]; sc = np.clip(rng.normal(.95, .25, len(p)), .45, 1.6); a = S.ok(p, .7 * sc); p, sc = p[a], sc[a]
B.add(pick(rng, group("stump"), len(p)), p, upright(rng, p, 3, .2), sc, None, -.12); S.add(p, .6 * sc); log("stumps", len(p))

# ------------------------------------------------------------------ out
W = B.all(); ok = np.isfinite(W["p"]).all(1); assert ok.all(); hgt = H_[W["t"]] * W["s"]
for c in ("tree", "small", "shrub", "log", "rock"):
    m = CAT[W["t"]] == c; np.savez_compressed(OUT / f"{c}.npz", type_names=NAMES, type=W["t"][m], pos=W["p"][m], quat=W["q"][m], scale=W["s"][m], tint=W["tint"][m], tag=W["tag"][m]); log(f"{c:6s} {m.sum():7d}")
names, cnt = np.unique(W["t"], return_counts=True); print("  ".join(f"{NAMES[a]} {b}" for a, b in zip(names, cnt)))
import output
output.cover_maps(A, W, H, M, S, np.concatenate(LOGS) if LOGS else np.zeros((0, 5)), CAT, R_, C_, H_, NAMES, normal, Map, splat, log)
RULES = output.rules(A); output.dfor(Path(A.data) / "forest.dfor", W, NAMES, RULES, log)
if not A.nofar:
    import far_forest; far_forest.build(A, H, NAMES, RULES, log)
if A.qa: import qa; qa.maps(A, W, NAMES, CAT, H, M, COV)
log("done")
