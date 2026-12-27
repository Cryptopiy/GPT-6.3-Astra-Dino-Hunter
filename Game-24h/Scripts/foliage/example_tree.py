"""Smallest complete example of a tree for unreal.DinoFoliageLibrary.build_tree: writes Source_Assets/foltest/ex_fir*.dmesh + ex_fir.json.

    python Scripts/foliage/example_tree.py [--height 38] [--seed 1]
    python Tools/ued.py --sb <name> run Scripts/ue/tests/example_tree_build.py      (materials, asset /Game/FolTest/Ex/SM_ExFir, pictures of it swaying)
Space of all files: metres, right handed, X forward, Y left, Z up. Twig parts: foot at the origin, growing along +X, upper side +Z.
Vertex colour for Shaders/TreeWind.ush: R twig flex 0..1, G random per leaf, B leaf flutter 0..1, A free (1).
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "Tools"))
import dmesh


class Soup:
    def __init__(s): s.P, s.N, s.UV, s.C, s.T, s.M, s.n = [], [], [], [], [], [], 0
    def add(s, P, N, UV, C, T, mat):
        s.P.append(P); s.N.append(N); s.UV.append(UV); s.C.append(C); s.T.append(np.asarray(T) + s.n); s.M.append(np.full(len(T), mat)); s.n += len(P)
    def save(s, path, mats): return dmesh.save(str(path), np.concatenate(s.P), np.concatenate(s.T), N=np.concatenate(s.N), UV0=np.concatenate(s.UV), COL=np.concatenate(s.C), MAT=np.concatenate(s.M), materials=mats)


def tube(s, pts, rad, seg, mat, flex=None, vscale=1.0):
    """Bark tube along the points; uv: u around (1 turn), v along in metres * vscale."""
    pts = np.asarray(pts, float); rad = np.asarray(rad, float); k = len(pts)
    d = np.gradient(pts, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-12
    ref = np.array([1.0, 0, 0]) if abs(d[0, 2]) > .8 else np.array([0, 0, 1.0]); a = np.linspace(0, 2 * np.pi, seg + 1); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    P, N, UV, C = [], [], [], []
    for i in range(k):
        x = np.cross(ref, d[i]); x /= np.linalg.norm(x); y = np.cross(d[i], x)
        n = np.cos(a)[:, None] * x + np.sin(a)[:, None] * y
        P.append(pts[i] + n * rad[i]); N.append(n); UV.append(np.c_[np.linspace(0, 1, seg + 1), np.full(seg + 1, L[i] * vscale)]); C.append(np.tile([0 if flex is None else flex[i], .5, 0, 1], (seg + 1, 1)))
    T = [t for i in range(k - 1) for j in range(seg) for t in ((i*(seg+1)+j, i*(seg+1)+j+1, (i+1)*(seg+1)+j), (i*(seg+1)+j+1, (i+1)*(seg+1)+j+1, (i+1)*(seg+1)+j))]
    s.add(np.concatenate(P), np.concatenate(N), np.concatenate(UV), np.concatenate(C), T, mat)


def twig(path, rng, length=.62, side=7, bare=False):
    """A flat fir spray: axis, side shoots, needles as thin folded blades (2 triangles each)."""
    s = Soup(); shoots = [(np.zeros(3), np.array([1.0, 0, 0]), length, 0.0)]
    for i in range(side):
        t = .12 + .75 * i / side; sg = 1 if i % 2 else -1; an = np.radians(rng.uniform(38, 55))
        shoots.append((np.array([t * length, 0, -.05 * t * t * length]), np.array([np.cos(an), sg * np.sin(an), rng.uniform(-.08, .1)]), length * (1 - t) * rng.uniform(.6, .8) + .05, t))
    for o, d, L, t0 in shoots:
        u = np.linspace(0, 1, 5)[:, None]; pts = o + d * L * u + np.array([0, 0, -.10 * L]) * u ** 2
        tube(s, pts, np.linspace(.0045, .0016, 5) * (1 if t0 == 0 else .7), 3, 0, flex=(t0 + (1 - t0) * u[:, 0]) * .9)
        if bare: continue
        n = int(L / .0045); w = rng.uniform(0, 1, n); base = o + d * L * w[:, None] + np.array([0, 0, -.10 * L]) * w[:, None] ** 2
        sd = np.cross([0, 0, 1.0], d); sd /= np.linalg.norm(sd); roll = np.radians(rng.normal(0, 38, n)) + np.where(rng.random(n) < .5, 0, np.pi); up = np.cross(d, sd)
        out = np.cos(roll)[:, None] * sd + np.sin(np.abs(roll) % np.pi)[:, None] * up * .8; nd = out * .85 + d * rng.uniform(.35, .75, (n, 1)); nd /= np.linalg.norm(nd, axis=1, keepdims=True)
        nl = rng.uniform(.019, .030, n)[:, None]; wv = np.cross(nd, up); wv /= np.linalg.norm(wv, axis=1, keepdims=True) + 1e-9; hw = .0011; nn = np.cross(wv, nd); nn *= np.sign(nn[:, 2:3]) + (nn[:, 2:3] == 0)
        P = np.stack([base - wv * hw, base + wv * hw, base + nd * nl + wv * hw * .35, base + nd * nl - wv * hw * .35], 1).reshape(-1, 3)
        r = rng.random(n); fx = t0 + (1 - t0) * w
        C = np.stack([np.repeat(fx, 4), np.repeat(r, 4), np.tile([0, 0, 1, 1], n), np.ones(4 * n)], 1); UV = np.stack([np.tile([0, 1, 1, 0], n), np.tile([0, 0, 1, 1], n)], 1).astype(float)
        i = np.arange(n)[:, None] * 4; s.add(P, np.repeat(nn, 4, 0), UV, C, np.concatenate([i + [0, 1, 2], i + [0, 2, 3]]), 1)
    s.save(path, ["Bark", "Needles"][:1 if bare else 2]); return s.n


def frame(d, roll=0.0):
    """Rotation (w,x,y,z) that turns +X into d with +Z as high as possible."""
    x = d / np.linalg.norm(d); y = np.cross([0, 0, 1.0], x); y /= np.linalg.norm(y) + 1e-9; z = np.cross(x, y); c, s_ = np.cos(roll), np.sin(roll); y, z = y * c + z * s_, z * c - y * s_
    m = np.stack([x, y, z], 1); w = np.sqrt(max(1e-9, 1 + m[0, 0] + m[1, 1] + m[2, 2])) / 2
    if w > .05: return [w, (m[2, 1] - m[1, 2]) / (4 * w), (m[0, 2] - m[2, 0]) / (4 * w), (m[1, 0] - m[0, 1]) / (4 * w)]
    from scipy.spatial.transform import Rotation as R
    q = R.from_matrix(m).as_quat(); return [q[3], q[0], q[1], q[2]]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--height", type=float, default=38); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--name", default="ex_fir"); ap.add_argument("--dense", type=float, default=1); ap.add_argument("--crown", type=float, default=.36)
    a = ap.parse_args(); rng = np.random.default_rng(a.seed); H = a.height; out = ROOT / "Source_Assets/foltest"; out.mkdir(parents=True, exist_ok=True)
    for i in range(3): twig(out / f"ex_twig_{i}.dmesh", np.random.default_rng(10 + i), length=(.62, .5, .74)[i], side=(7, 6, 9)[i])
    twig(out / "ex_twig_bare.dmesh", np.random.default_rng(20), bare=True)
    s = Soup(); r0 = H * .0155; z = np.r_[0, .15, .4, .9, 1.8, np.linspace(3, H, 26)]; bend = np.c_[np.sin(z * .11) * .12, np.cos(z * .09) * .12 - .12, z]
    rad = np.maximum(r0 * (1 - z / H) ** .85, .012) + r0 * .55 * np.exp(-z / .55); tube(s, bend, rad, 24, 0, vscale=.35)
    inst = []; zc = H * a.crown; zz = zc
    axis = lambda q: np.array([np.interp(q, z, bend[:, 0]), np.interp(q, z, bend[:, 1]), q])
    for _ in range(9):   # dead snags under the crown
        q = rng.uniform(.12, .95) * zc; az = rng.uniform(0, 6.28); d = np.array([np.cos(az), np.sin(az), rng.uniform(-.25, .1)]); L = rng.uniform(.4, 1.8); o = axis(q); u = np.linspace(0, 1, 5)[:, None]
        tube(s, o + d * L * u + np.array([0, 0, -.25]) * u ** 2, np.linspace(.035, .008, 5), 5, 0)
    while zz < H - .5:
        f = (zz - zc) / (H - zc); L0 = (H * .135) * (1 - f) ** .8 * (.55 + .45 * min(1, f * 6)) + .25
        for k in range(rng.integers(4, 6)):
            az = 2 * np.pi * k / 5 + rng.uniform(-.35, .35) + zz * 1.7; L = L0 * rng.uniform(.72, 1.12); rise = -.28 + .95 * f + rng.uniform(-.08, .08); u = np.linspace(0, 1, 8)[:, None]
            d = np.array([np.cos(az), np.sin(az), 0]); o = axis(min(zz + rng.uniform(-.25, .25), H)); pts = o + d * L * u + np.array([0, 0, 1.0]) * L * (rise * u - .30 * (1 - f) * u ** 2 + .16 * u ** 3)
            tube(s, pts, np.linspace(.012 + L * .011, .006, 8), 5, 0); n = int(L * 9.0 * a.dense) + 2
            for t in np.linspace(.16, 1, n):
                p = np.array([np.interp(t, u[:, 0], pts[:, j]) for j in range(3)]); tg = pts[min(7, int(t * 7) + 1)] - pts[int(t * 7) if t < 1 else 6]; tg /= np.linalg.norm(tg); sg = rng.choice([-1, 1]); an = np.radians(rng.uniform(25, 70)) * sg * (t < .985)
                sd = np.array([-tg[1], tg[0], 0]); sd /= np.linalg.norm(sd); dr = tg * np.cos(an) + sd * np.sin(an) + np.array([0, 0, rng.uniform(-.42, .02)])
                inst.append([int(rng.integers(0, 3)), *np.round(p, 4).tolist(), *np.round(frame(dr, rng.normal(0, .25)), 5).tolist(), round(float(rng.uniform(1.0, 1.75) * (.75 + .45 * (1 - f))), 3)])
        zz += (.62 - .28 * f) * rng.uniform(.8, 1.2)
    s.save(out / f"{a.name}_trunk.dmesh", ["Bark"])
    tree = {"name": a.name, "near": True, "trunk": {"file": f"{a.name}_trunk.dmesh"},
            "parts": [{"name": f"ExTwig{i}", "file": f"ex_twig_{i}.dmesh"} for i in range(3)] + [{"name": "ExTwigBare", "file": "ex_twig_bare.dmesh"}],
            "materials": {"Bark": "/Game/FolTest/Ex/M_ExBark", "Needles": "/Game/FolTest/Ex/M_ExNeedles"},
            "variants": {"Bare": {"replace": {"ExTwig0": "ExTwigBare", "ExTwig1": "ExTwigBare", "ExTwig2": "ExTwigBare"}}},
            "instances": inst}
    (out / f"{a.name}.json").write_text(json.dumps(tree)); print(f"{a.name}: {len(inst)} twigs, trunk {s.n} verts")


main()
