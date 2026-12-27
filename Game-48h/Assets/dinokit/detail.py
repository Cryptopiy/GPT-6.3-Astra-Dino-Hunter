"""Tiling detail normal of reptile hide: granular scales of 2-6 mm with grooves and fine cracks, one tile = about 13 cm.
    python Assets/dinokit/detail.py   ->  Assets/build/dinokit/T_HideDetail_N.png (DirectX), T_HideDetail_H.png"""
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import cKDTree

OUT = Path(__file__).resolve().parents[1] / "build" / "dinokit"


def cells(n, S, seed, relax=2, jitter=1.0):
    r = np.random.default_rng(seed)
    p = r.random((n, 2))
    yy, xx = np.mgrid[0:S, 0:S]
    q = np.c_[(xx.ravel() + 0.5) / S, (yy.ravel() + 0.5) / S]
    for _ in range(relax):
        t = cKDTree(p, boxsize=1.0)
        s = r.random((n * 40, 2))
        k = t.query(s)[1]
        d = s - p[k]
        d -= np.round(d)
        for a in (0, 1):
            p[:, a] = (p[:, a] + np.bincount(k, d[:, a], n) / np.maximum(np.bincount(k, minlength=n), 1)) % 1
    d, i = cKDTree(p % 1, boxsize=1.0).query(q, k=2)
    return d.reshape(S, S, 2), i[:, 0].reshape(S, S)


def blur(x, s):
    k = int(4 * s) + 2
    return cv2.GaussianBlur(cv2.copyMakeBorder(x.astype(np.float32), k, k, k, k, cv2.BORDER_WRAP), (0, 0), s)[k:-k, k:-k]


def main(S=1024):
    r = np.random.default_rng(3)
    H = np.zeros((S, S), np.float32)
    for n, w, amp in ((620, 0.0065, 1.0), (5200, 0.0022, 0.42)):
        d, i = cells(n, S, n)
        e = d[..., 1] - d[..., 0]
        h = np.clip(e / w, 0, 1)
        size = r.uniform(0.7, 1.15, n)[i]
        H += amp * (h * (2 - h) * size + 0.25 * np.clip(1 - d[..., 0] * np.sqrt(n), 0, 1))
    H += 0.10 * blur(r.standard_normal((S, S)), 1.2) * 3
    H = blur(H, 0.8)
    k = 5.0
    gx, gy = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * k / 2, (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * k / 2
    z = 1 / np.sqrt(1 + gx * gx + gy * gy)
    OUT.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT / "T_HideDetail_N.png"), np.clip(np.dstack([z, -gy * z, -gx * z]) * 127.5 + 128, 0, 255).astype(np.uint8))
    cv2.imwrite(str(OUT / "T_HideDetail_H.png"), np.clip((H - H.min()) / np.ptp(H) * 255, 0, 255).astype(np.uint8))


if __name__ == "__main__":
    main()
