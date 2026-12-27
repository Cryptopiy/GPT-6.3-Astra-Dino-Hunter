"""Narrow trails of the reserve as distance fields, instead of 2 m squares.

    python Assets/ground/paths.py            # 1. before Assets/trees/reserve.py: lines, trail.r8, surface.r8, trail_dist.r8
    python Assets/ground/paths.py --splat    # 2. after it: T_SplatD.png for the ground material (needs trunks.f32)

Input: lines.npz of the terrain worker. Two trails that run side by side in the old forest become one; every trail gets a small natural
wander. Originals of the masks stay in Assets/build/terrain/*_orig.r8, so the script can be repeated.
trail_dist.r8 (1 m grid, height_res squared): metres to the middle of the nearest trail / 8 * 255, trails wider than 1.3 m shifted by the
difference, so that 0.65 m always means the edge of the tread.
T_SplatD: R the same field, G metres to the middle of the nearest stream / 8, B closeness of a big trunk 0..1, A closed conifer forest 0..1.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
W = ROOT / "DinoHunter/Content/WorldData"
T = ROOT / "Assets/build/terrain"
J = json.loads((W / "world.json").read_text(encoding="utf-8"))
N, M = J["height_res"], J["mask_res"]
HALF = (N - 1) / 2
FIRST = (20, 13)          # these pass exactly under the cameras Style02 and OldForest: they are kept, others join them


def raw(name, typ=np.uint8, n=M):
    return np.fromfile(W / name, typ).reshape(n, n)


def original(name):
    f = T / name.replace(".r8", "_orig.r8")
    if not f.exists():
        f.write_bytes((W / name).read_bytes())
    return np.fromfile(f, np.uint8).reshape(M, M)


def mask_at(a, p):
    i = np.clip(np.rint((p + HALF) / 2).astype(int), 0, M - 1)
    return a[i[:, 1], i[:, 0]] / 255


def fine(q, step=0.5):
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q[:, :2], axis=0), axis=1))]
    s = np.linspace(0, d[-1], max(2, int(d[-1] / step)))
    return np.stack([np.interp(s, d, q[:, k]) for k in range(q.shape[1])], 1)


def trails():
    Z = np.load(T / "lines.npz")
    old = ndi.maximum_filter(raw("habitat_OldForest.r8"), 41)
    keys = sorted((k for k in Z if k.startswith("trail_")), key=lambda k: (int(k[6:]) not in FIRST, FIRST.index(int(k[6:])) if int(k[6:]) in FIRST else int(k[6:])))
    kept, out = np.zeros((0, 2)), []
    eyes = np.array([v["pos"][:2] for v in J["views"]]) / 100
    for k in keys:
        q = fine(Z[k])
        # wander: a few decimetres sideways, none near the fixed cameras
        t = np.gradient(q[:, :2], axis=0)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
        s = np.arange(len(q)) * 0.5
        r = np.random.default_rng(int(k[6:]) + 5)
        w = sum(a * np.sin(s * 2 * np.pi / l + r.uniform(0, 6.28)) for l, a in ((31, .55), (17, .35), (9.3, .20)))
        w = w * np.clip((np.min(np.linalg.norm(q[:, None, :2] - eyes[None], axis=2), 1) - 6) / 12, 0, 1) * np.clip(np.minimum(s, s[-1] - s) / 8, 0, 1)
        q[:, :2] += np.stack([-t[:, 1], t[:, 0]], 1) * w[:, None]
        parts = [q]
        if len(kept):
            d, i = cKDTree(kept).query(q[:, :2])
            close = (d < 8.0) & (mask_at(old, q[:, :2]) > 0.2)
            parts, run = [], []
            for n in range(len(q)):
                if not close[n]:
                    if not run and n:
                        run.append(np.r_[kept[i[n - 1]], q[n - 1, 2]])          # leave the kept trail where it is nearest
                    run.append(q[n])
                elif run:
                    run.append(np.r_[kept[i[n]], q[n, 2]])
                    parts.append(np.array(run))
                    run = []
            if run:
                parts.append(np.array(run))
        for p in parts:
            if len(p) > 6:
                out.append(p)
                kept = np.r_[kept, p[:, :2]]
    return out


def distance(lines, reach=9.0):
    """Metres to the nearest line on the 1 m grid; exact, not limited by the grid."""
    pts = np.concatenate([fine(p, 0.2) for p in lines])
    g = np.rint(pts[:, :2] + HALF).astype(int)
    near = np.zeros((N, N), np.uint8)
    ok = ((g >= 0) & (g < N)).all(1)
    near[g[ok, 1], g[ok, 0]] = 1
    near = cv2.dilate(near, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(reach) + 1,) * 2))
    y, x = np.nonzero(near)
    d, i = cKDTree(pts[:, :2]).query(np.stack([x - HALF, y - HALF], 1))
    f = np.full((N, N), 8.0, np.float32)
    f[y, x] = d - np.clip(pts[i, 2] / 2 - 0.65, 0, 0.6)
    return np.clip(f, 0, 8)


u8 = lambda x: (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splat", action="store_true")
    a = ap.parse_args()
    if not a.splat:
        lines = trails()
        np.savez(T / "paths.npz", **{f"trail_{i}": p.astype(np.float32) for i, p in enumerate(lines)})
        f = distance(lines)
        u8(f / 8).tofile(W / "trail_dist.r8")
        was, surf = original("trail.r8"), original("surface.r8")
        # 2 m masks for animals, steps and trees: a point counts as trail when the tread touches its square
        near = -ndi.maximum_filter(-f, 3)[::2, ::2]
        now = np.clip((1.55 - near) / 1.1, 0, 1) * (was.astype(np.float32).max() / 255)
        dry = ndi.maximum_filter(was, 5) > 12                      # fords had no trail in the original either
        now = u8(np.where(dry, now, 0))
        now.tofile(W / "trail.r8")
        gone = (was > 60) & (now < 40) & (surf == 1) & (raw("canopy.r8") > 70)
        surf = np.where(gone, 0, surf).astype(np.uint8)
        surf.tofile(W / "surface.r8")
        print(len(lines), "trails,", int(sum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1).sum() for p in lines)), "m; mask cells", int((was > 60).sum()), "->", int((now > 60).sum()), "; mud to litter", int(gone.sum()))
        return
    f = np.fromfile(W / "trail_dist.r8", np.uint8).reshape(N, N)
    Z = np.load(T / "lines.npz")
    st = [np.c_[Z[k][:, :2], np.full(len(Z[k]), 1.3)] for k in Z if k.startswith("stream_")]
    s = distance(st)
    tr = np.fromfile(W / "trunks.f32", "<f4").reshape(-1, 7)
    big = tr[(tr[:, 6] == 0) & (tr[:, 3] > 40)]
    root = np.zeros((N, N), np.float32)
    for x, y, z, r, h, c, k in big:
        px, py, R = x / 100 + HALF, y / 100 + HALF, 1.2 + r / 100 * 2.6
        i0, i1, j0, j1 = int(px - R), int(px + R) + 2, int(py - R), int(py + R) + 2
        if i0 < 0 or j0 < 0 or i1 > N or j1 > N:
            continue
        gx, gy = np.meshgrid(np.arange(i0, i1), np.arange(j0, j1))
        root[j0:j1, i0:i1] = np.maximum(root[j0:j1, i0:i1], np.clip(1.25 - np.hypot(gx - px, gy - py) / R, 0, 1))
    up = lambda n: cv2.warpAffine(raw(n).astype(np.float32) / 255, np.array([[2, 0, 0], [0, 2, 0]], np.float32), (N, N), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    can = cv2.GaussianBlur(up("canopy.r8"), (0, 0), 3)
    forest = np.clip((0.25 * up("habitat_OldForest.r8") + 1.15 * can - 1.2 * up("habitat_AspenSlope.r8") - 0.25) * 1.6, 0, 1)
    old = ndi.uniform_filter(ndi.maximum_filter(raw("habitat_OldForest.r8"), 13).astype(np.float32) / 255, 5)          # the same zone as in Assets/trees/reserve.py
    old = np.clip((cv2.warpAffine(old, np.array([[2, 0, 0], [0, 2, 0]], np.float32), (N, N)) - 0.15) * 5, 0, 1) * np.clip(1.4 - 3 * up("habitat_AspenSlope.r8"), 0, 1)
    forest = np.maximum(forest, old)
    im = cv2.copyMakeBorder(np.dstack([u8(root), u8(s / 8), f, u8(forest)]), 0, 4096 - N, 0, 4096 - N, cv2.BORDER_REPLICATE)
    cv2.imwrite(str(ROOT / "Assets/build/ground/T_SplatD.png"), im)
    print("T_SplatD", len(big), "big trunks, forest share", round(float(forest.mean()), 3))


if __name__ == "__main__":
    main()
