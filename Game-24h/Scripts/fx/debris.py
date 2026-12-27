"""Small solid pieces for the effects -> Source_Assets/fx/SM_Fx_*.dmesh. Every mesh is about 10 cm long; the game scales it by size/10.
    python Scripts/fx/debris.py
"""
import sys, numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "Tools")); import dmesh
OUT = ROOT / "Source_Assets/fx"; OUT.mkdir(parents=True, exist_ok=True)

def ico(n):
    t = (1 + 5 ** .5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    V = [np.array(v) / np.linalg.norm(v) for v in V]
    for _ in range(n):
        c = {}; G = []
        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in c: v = V[a] + V[b]; V.append(v / np.linalg.norm(v)); c[k] = len(V) - 1
            return c[k]
        for a, b, d in F: ab, bd, da = m(a, b), m(b, d), m(d, a); G += [(a, ab, da), (b, bd, ab), (d, da, bd), (ab, bd, da)]
        F = G
    return np.array(V), np.array(F)

def noise(P, seed, f):
    R = np.random.default_rng(seed); s = 0
    for k in range(7):
        d = R.normal(size=3); d /= np.linalg.norm(d); s = s + np.sin((P @ d) * f * R.uniform(.7, 1.5) + R.uniform(0, 6.3)) / 7 * 1.8
    return s

def lump(name, seed, n, amp, f, cuts=0, squash=(1, .8, .65), size=.05):
    V, F = ico(n); P = V * (1 + amp * noise(V, seed, f) + amp * .45 * noise(V, seed + 1, f * 2.7) + amp * .2 * noise(V, seed + 2, f * 6))[:, None]
    R = np.random.default_rng(seed + 9)
    for _ in range(cuts):                      # broken faces
        d = R.normal(size=3); d /= np.linalg.norm(d); h = R.uniform(.45, .8); k = P @ d; P = P - np.clip(k - h, 0, None)[:, None] * d * .93
    P = P * np.array(squash) * size
    uv = np.stack([np.arctan2(V[:, 1], V[:, 0]) / 6.2832 * 2, V[:, 2] * .5 + .5], 1)
    dmesh.save(str(OUT / f"SM_Fx_{name}.dmesh"), P, F, UV0=uv, COL=np.ones((len(P), 4)), materials=[name]); print(name, len(F))

lump("Clod", 1, 3, .26, 2.4, 5)
lump("Pebble", 5, 2, .10, 1.7, 2, (1, .78, .55))
lump("Snow", 11, 2, .22, 2.6, 2, (1, .85, .75))
V, F = ico(1)
for n in ("Drop", "Blood"): dmesh.save(str(OUT / f"SM_Fx_{n}.dmesh"), V * .05, F, UV0=V[:, :2] * .5 + .5, COL=np.ones((len(V), 4)), materials=[n])

def prism(name, seed, rings, r, bend, taper, sides=6, jag=0.0, flat=1.0):
    """long splinter or twig along X"""
    R = np.random.default_rng(seed); P, UV = [], []
    x = np.linspace(-.05, .05, rings)
    for i, xx in enumerate(x):
        t = i / (rings - 1); w = r * np.interp(t, *taper); c = np.array([xx, bend * np.sin(t * 3.1) + R.normal() * bend * .3, bend * .7 * np.cos(t * 4)])
        for s in range(sides + 1):
            a = s / sides * 6.2832; k = 1 + jag * (R.random() - .5)
            P.append(c + np.array([R.normal() * jag * .004, np.cos(a) * w * k, np.sin(a) * w * k * flat])); UV.append((s / sides * .25, t))
        P[-1] = P[-1 - sides]
    T = []
    for i in range(rings - 1):
        for s in range(sides):
            a, b, c, d = i * (sides + 1) + s, i * (sides + 1) + s + 1, (i + 1) * (sides + 1) + s + 1, (i + 1) * (sides + 1) + s; T += [(a, c, b), (a, d, c)]
    P = np.array(P); T = np.array(T)
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); mid = P[T].mean(1) * [0, 1, 1]
    if (fn * mid).sum() < 0: T = T[:, ::-1]
    dmesh.save(str(OUT / f"SM_Fx_{name}.dmesh"), P, T, UV0=np.array(UV), COL=np.ones((len(P), 4)), materials=[name]); print(name, len(T))

prism("Splinter", 2, 7, .0055, .0012, ([0, .15, .6, .85, 1], [.15, .8, 1, .5, .02]), 5, .7, .45)
prism("Twig", 3, 9, .0028, .004, ([0, .5, 1], [1, .8, .35]), 6, .25)
prism("Needle", 4, 4, .0022, .0015, ([0, .1, .8, 1], [.4, 1, .9, .1]), 3, 0, .5)
prism("Grass", 6, 6, .0021, .0035, ([0, .2, .7, 1], [.6, 1, .7, .05]), 4, 0, .22)

def card(name, nx, ny, w, l, curl, cup):
    """bent leaf card in the XY plane, two sided material, uv 0..1 (v along X)"""
    u, v = np.meshgrid(np.linspace(0, 1, nx), np.linspace(0, 1, ny)); x = (v - .5) * l; y = -(u - .5) * w; z = curl * np.sin(v * 3.1) - cup * (u - .5) ** 2 * 4 + .15 * curl * np.sin(u * 5 + v * 4)
    P = np.stack([x, y, z], -1).reshape(-1, 3); T = []
    for j in range(ny - 1):
        for i in range(nx - 1): a = j * nx + i; T += [(a, a + nx, a + 1), (a + 1, a + nx, a + nx + 1)]
    T = np.array(T); n = np.cross(P[T[0, 1]] - P[T[0, 0]], P[T[0, 2]] - P[T[0, 0]])
    if n[2] < 0: T = T[:, ::-1]
    dmesh.save(str(OUT / f"SM_Fx_{name}.dmesh"), P, T, UV0=np.stack([u, v], -1).reshape(-1, 2), COL=np.ones((len(P), 4)), materials=[name]); print(name, len(T))
card("Leaf", 4, 5, .085, .10, .012, .010)
# a flake of bark: thick curved plate with ragged edge
R = np.random.default_rng(8); n = 14; A = np.linspace(0, 6.2832, n, endpoint=False); rr = 1 + .25 * (R.random(n) - .5) + .18 * np.sin(2 * A)
rim = np.stack([np.cos(A) * rr * .05, np.sin(A) * rr * .026], 1); P, T, UV = [], [], []
def lay(z, s, up):
    b = len(P); P.append((0, 0, z + .003)); UV.append((.5, .5))
    for p in rim: P.append((p[0] * s, p[1] * s, z - (p[1] * 28) ** 2 * .006 + R.normal() * .0006)); UV.append((p[0] * 8 + .5, p[1] * 8 + .5))
    for i in range(n): a, c = b + 1 + i, b + 1 + (i + 1) % n; T.append((b, a, c) if up else (b, c, a))
    return b
t = lay(.004, .94, True); b = lay(-.004, 1.0, False); t2, b2 = len(P), len(P) + n
for i in range(n): P.append(P[t + 1 + i]); UV.append((i / n * 2, .05))
for i in range(n): P.append(P[b + 1 + i]); UV.append((i / n * 2, 0))
for i in range(n): j = (i + 1) % n; T += [(t2 + i, b2 + i, b2 + j), (t2 + i, b2 + j, t2 + j)]
dmesh.save(str(OUT / "SM_Fx_Bark.dmesh"), np.array(P), np.array(T), UV0=np.array(UV), COL=np.ones((len(P), 4)), materials=["Bark"]); print("Bark", len(T))
# a fly, 1 cm: thorax, abdomen, head, wings. colour R: 0 body 1 wing, G: head
V, F = ico(1); P, T, C, UV = [], [], [], []
def add(p, t, c): b = sum(len(x) for x in P); P.append(p); T.append(t + b); C.append(np.tile(c, (len(p), 1))); UV.append(p[:, :2] * 100 % 1)
add(V * [.0024, .0017, .0016] + [.0006, 0, .0022], F, [0, 0, 0, 1]); add(V * [.0030, .0016, .0014] + [-.0034, 0, .0019], F, [0, 0, .5, 1]); add(V * [.0011, .0015, .0012] + [.0034, 0, .0021], F, [0, 1, 0, 1])
for s in (1, -1):
    w = np.array([(0, 0, 0), (-.0015, .0022, .0004), (-.0055, .0034, .0008), (-.0072, .0022, .0006), (-.0050, .0006, .0002)]) * [1, s, 1] + [.0004, .0010 * s, .0035]
    f = np.array([(0, 1, 2), (0, 2, 3), (0, 3, 4)]); add(w, f if s < 0 else f[:, ::-1], [1, 0, 0, 1])
dmesh.save(str(OUT / "SM_Fx_Fly.dmesh"), np.concatenate(P), np.concatenate(T), UV0=np.concatenate(UV), COL=np.concatenate(C), materials=["Fly"]); print("Fly")
