"""Test list for ADinoForest at full size: 150k trees, 400k shrubs/ferns/logs/rocks, 300k far trees -> Work/fol/test_forest.dfor
    python Scripts/foliage/make_test_forest.py [--scale 1.0] [--tree /Game/FolTest/Ex/SM_ExFir]"""
import argparse, sys
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(Path(__file__).parent))
import forestio
ap = argparse.ArgumentParser(); ap.add_argument("--scale", type=float, default=1); ap.add_argument("--tree", default="/Game/FolTest/Ex/SM_ExFir"); ap.add_argument("--out", default="Work/fol/test_forest.dfor"); a = ap.parse_args()
rng = np.random.default_rng(5); D = "/Game/FolTest/"


def scatter(n, r0, r1, step):
    """n points in the square ring r0..r1 on a jittered grid with natural density clusters"""
    g = np.arange(-r1, r1, step); X, Y = np.meshgrid(g, g, indexing="ij"); P = np.stack([X, Y], -1).reshape(-1, 2) + rng.uniform(-.42, .42, (X.size, 2)) * step
    P = P[np.abs(P).max(1) >= r0]; f = gaussian_filter(rng.normal(size=(256, 256)), 6); f = (f - f.min()) / np.ptp(f); k = ((P / r1 * .5 + .5) * 255).astype(int).clip(0, 255); w = .35 + f[k[:, 0], k[:, 1]]
    i = rng.choice(len(P), min(int(n), len(P)), replace=False, p=w / w.sum()); return np.c_[P[i], np.zeros(len(i))]


def T(name, mesh, P, s, **k):
    P = P[np.hypot(P[:, 0], P[:, 1]) > k.pop("clear", 2)]; n = len(P); m = mesh if isinstance(mesh, dict) else {"leaf": mesh}
    return dict(name=name, meshes=m, P=P, yaw=rng.uniform(0, 360, n), scale=rng.uniform(*s, n), tint=rng.random(n), **k)


S = a.scale; N = lambda n: n * S; tr = a.tree
types = [
    T("fir_a", {"leaf": tr, "bare": tr + "_Bare"}, scatter(N(75e3), 0, 1500, 7.0), (.75, 1.35), clear=3, capsules=[{"a": [0, 0, 0], "b": [0, 0, 26], "r": .5}], cover={"radius": 4, "z0": 13, "z1": 36, "density": .5, "bare": .3}, wind_dist=160, near={"leaf": tr + "_Near", "bare": tr + "_Bare_Near"}, near_dist=130),
    T("fir_b", {"leaf": D + "SA_Conifer"}, scatter(N(75e3), 0, 1500, 7.0), (1.2, 2.2), clear=3, capsules=[{"a": [0, 0, 0], "b": [0, 0, 16], "r": .3}], cover={"radius": 3, "z0": 5, "z1": 22, "density": .5}, wind_dist=160),
    T("shrub", {"leaf": D + "SA_Shrub", "bare": ""}, scatter(N(120e3), 0, 1500, 4.5), (.4, 1.0), cell=64, cull=220, wind_dist=50, detail=True, cover={"radius": 2, "z0": 0, "z1": 3, "density": .8, "bare": .3}),
    T("fern", {"leaf": D + "SA_Plant"}, scatter(N(240e3), 0, 1500, 3.0), (1.0, 2.2), cell=64, cull=110, wind_dist=30, detail=True, df=False, cover={"radius": .5, "z0": 0, "z1": .7, "density": .5}),
    T("log", {"leaf": "/Engine/BasicShapes/Cylinder"}, scatter(N(10e3), 0, 1500, 12), (.5, .9), cell=128, cull=500, wind=False, capsules=[{"a": [0, 0, -.5], "b": [0, 0, .5], "r": .5}]),
    T("rock", {"leaf": "/Engine/BasicShapes/Sphere"}, scatter(N(30e3), 0, 1500, 9), (.5, 2.2), cell=128, cull=700, wind=False, mesh_collision=True, capsules=[{"a": [0, 0, 0], "b": [0, 0, .01], "r": .5}]),
    T("far", {"leaf": D + "SA_Conifer"}, scatter(N(300e3), 1500, 5000, 13), (1.3, 2.2), cell=512, wind=False, shadow=True, df=False, gi=False)]
print(forestio.save(str(ROOT / a.out), types), {t["name"]: len(t["P"]) for t in types})
