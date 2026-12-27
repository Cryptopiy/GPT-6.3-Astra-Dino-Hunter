"""Forests beyond the reserve: single trees on the slopes, clearings, groves of aspen, uneven height.

    python Tools/guard.py 1.5 -- python Assets/trees/far_forest.py
Reads the fields of Assets/terrain/farworld.py, writes WorldData/far_trees.f32: x y z (cm), height factor (1 = 25 m), index in grove.json.
The clearings and groves use the same noise picture as Shaders/DinoFar.ush, so trees and ground agree.
"""
import json
from pathlib import Path
import cv2
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
B = ROOT / "Assets/build"
W = ROOT / "DinoHunter/Content/WorldData"
HALF = 2032.0
rng = np.random.default_rng(4117)


def noise(x, y, tile):
    """T_GroundNoise as the shader reads it: RGBA at (x, y) metres / tile."""
    if not hasattr(noise, "t"):
        im = cv2.imread(str(B / "ground/T_GroundNoise.png"), cv2.IMREAD_UNCHANGED)
        noise.t = im[..., [2, 1, 0, 3]].astype(np.float32) / 255
    n = noise.t.shape[0]
    c = [np.mod(y / tile, 1) * n - .5, np.mod(x / tile, 1) * n - .5]
    return np.stack([ndi.map_coordinates(noise.t[..., k], c, order=1, mode="grid-wrap") for k in range(4)], -1)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def main():
    z = np.load(B / "terrain/far_fields.npz")
    names = [Path(c["name"]).name for c in json.loads((W / "grove.json").read_text())["grove"]]
    old = np.load(B / "terrain/far_forest.npy")
    seen = cKDTree(old[:, :2])
    out = []
    for k in ("mid", "peaks"):
        h, f = z[k], z[k + "_forest"].astype(np.float32) / 255
        x0, y0, st = (float(v) for v in z[k + "_g"])
        ny, nx = h.shape
        cell = 5.6
        gx, gy = np.arange(x0, x0 + (nx - 1) * st - cell, cell), np.arange(y0, y0 + (ny - 1) * st - cell, cell)
        for rows in np.array_split(gy, 12):
            x, y = (a.ravel() for a in np.meshgrid(gx, rows))
            x, y = x + rng.uniform(0, cell, len(x)), y + rng.uniform(0, cell, len(y))
            keep = np.maximum(np.abs(x), np.abs(y)) > HALF + 2
            if k == "mid":
                p0, p1, ps = (float(v) for v in z["peaks_g"])
                pn, pm = z["peaks"].shape
                keep &= ~((x > p0) & (x < p0 + (pm - 1) * ps) & (y > p1) & (y < p1 + (pn - 1) * ps))
            r = np.hypot(x - 300, y)
            keep &= (r < 5000) & (rng.random(len(x)) < np.interp(r, [2000, 2700, 3600, 5000], [1, .74, .42, .20]))
            x, y = x[keep], y[keep]
            if not len(x):
                continue
            keep = seen.query(np.stack((x, y), 1), distance_upper_bound=45)[0] < 45        # what no viewpoint can see is left out
            x, y = x[keep], y[keep]
            c = [(y - y0) / st, (x - x0) / st]
            dens, ht = ndi.map_coordinates(f, c, order=1), ndi.map_coordinates(h, c, order=1)
            nb, ns = noise(x, y, 1630.), noise(y, x, 193.)
            glade = smooth(.60, .70, nb[:, 0] * .55 + ns[:, 2] * .45)
            thin = smooth(.35, .75, ns[:, 0] * .6 + nb[:, 1] * .4)
            broad = smooth(.62, .70, nb[:, 3] * .6 + ns[:, 2] * .4)
            q = rng.random(len(x)) < dens * (1 - .97 * glade) * (.62 + .38 * thin)
            x, y, ht, broad, ns, nb, glade = (a[q] for a in (x, y, ht, broad, ns, nb, glade))
            n = len(x)
            size = np.interp(ht, [100, 280, 360, 460], [1.0, .84, .55, .3]) * (.62 + .62 * ns[:, 1]) * rng.uniform(.62, 1.2, n)
            size = np.where((rng.random(n) < .035) & (ht < 330), np.minimum(size * 1.55, 1.75), size)                 # old trees above the others
            size *= 1 - .35 * glade
            pick = rng.random(n)
            sp = np.where(pick < .30, names.index("SK_fir_a"), np.where(pick < .50, names.index("SK_fir_b"), np.where(pick < .75, names.index("SK_fir_c"), names.index("SK_fir_m"))))
            asp = (rng.random(n) < .02 + .90 * broad) & (ht < 330)
            sp = np.where(asp, np.where(pick < .5, names.index("SK_aspen_a"), names.index("SK_aspen_b")), sp)
            size = np.where(asp, np.clip(size * .78, .3, .95), size)
            out.append(np.column_stack((x * 100, y * 100, ht * 100 - 40, size, sp)).astype("<f4"))
    q = np.concatenate(out)
    q = q[np.lexsort((q[:, 1] // 25600, q[:, 0] // 25600))]
    q.tofile(W / "far_trees.f32")
    print(len(q), "far trees,", int(np.isin(q[:, 4], [names.index("SK_aspen_a"), names.index("SK_aspen_b")]).sum()), "aspens")


if __name__ == "__main__":
    main()
