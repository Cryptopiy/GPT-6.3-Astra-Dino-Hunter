"""Smooth 2D warp from the projection of the mesh to the picture: landmarks plus matching outlines, thin-plate smoothing."""
import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

from . import look, native


def outline(m, step=6):
    """points and outward normals of the outlines of a mask, away from the picture border"""
    m = m.astype(np.uint8)
    cs, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    s = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 4)
    gx, gy = cv2.Sobel(s, cv2.CV_32F, 1, 0), cv2.Sobel(s, cv2.CV_32F, 0, 1)
    P = np.vstack([c[::step, 0] for c in cs if len(c) > 60])
    h, w = m.shape
    P = P[(P[:, 0] > 4) & (P[:, 0] < w - 5) & (P[:, 1] > 4) & (P[:, 1] < h - 5)]
    n = -np.c_[gx[P[:, 1], P[:, 0]], gy[P[:, 1], P[:, 0]]]
    return P.astype(float) + 0.5, n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)


class Warp:
    """displacement field on a coarse grid of the picture"""

    def __init__(self, src, dst, size, smooth=8.0, step=16):
        w, h = size
        gx, gy = np.arange(-160, w + 161, step), np.arange(-160, h + 161, step)
        G = np.stack(np.meshgrid(gx, gy), -1).reshape(-1, 2).astype(float)
        if len(src) < 3:
            D = np.zeros((len(G), 2))
        else:
            _, u = np.unique(np.round(src, 1), axis=0, return_index=True)
            src, dst = src[u], dst[u]
            D = RBFInterpolator(src / 100, dst - src, kernel="linear", smoothing=smooth / 100, neighbors=min(120, len(src)))(G / 100)
        self.f = cv2.GaussianBlur(D.reshape(len(gy), len(gx), 2).astype(np.float32), (0, 0), 1.0)
        self.o, self.step = (gx[0], gy[0]), step

    @classmethod
    def restore(cls, f, o, step):
        w = cls.__new__(cls)
        w.f, w.o, w.step = f, tuple(o), step
        return w

    def __call__(self, q):
        x = ((q[:, 0] - self.o[0]) / self.step).astype(np.float32)
        y = ((q[:, 1] - self.o[1]) / self.step).astype(np.float32)
        n = len(q)
        k = 16384
        pad = (-n) % k
        X, Y = np.pad(x, (0, pad)).reshape(-1, k), np.pad(y, (0, pad)).reshape(-1, k)
        o = []
        for i in range(0, len(X), 16000):
            o.append(cv2.remap(self.f, X[i:i + 16000], Y[i:i + 16000], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(-1, 2))
        return q[:, :2] + np.concatenate(o)[:n]


def fit(v, t, src, ref_mask, iters=4, verbose=""):
    """src: entry of SOURCES. Returns Warp (mesh pixel -> picture pixel) and the overlap before and after"""
    reach = src.get("reach", (40, 26, 16, 10))
    h, w = ref_mask.shape
    cam = look.camera(src["cam"])
    pv = look.project(v, cam, src["scale"], src["origin"])
    tri, _, _ = native.raster(pv, t, w, h)
    mm = tri >= 0
    A = np.array([look.project(np.array([p], float), cam, src["scale"], src["origin"])[0, :2] for p, _ in src["marks"]]).reshape(-1, 2)
    B = np.array([q for _, q in src["marks"]], float).reshape(-1, 2)
    wp = Warp(A, B, (w, h), smooth=0.5)
    s0 = (mm & ref_mask).sum() / (mm | ref_mask).sum()
    if src["outline"]:
        P, n = outline(mm)
        Q, m = outline(ref_mask, 2)
        tr = cKDTree(Q)
        for it in range(iters):
            q = wp(P)
            d, i = tr.query(q, k=12, distance_upper_bound=reach[it])
            ok = np.isfinite(d)
            i2 = np.where(ok, i, 0)
            good = ok & ((n[:, None] * m[i2]).sum(-1) > 0.75)
            # smallest distance along the normal among the compatible ones
            c = np.where(good, d, 1e9)
            b = c.argmin(1)
            g = c[np.arange(len(P)), b] < 1e8
            S, D = P[g], Q[i2[np.arange(len(P)), b]][g]
            # landmarks count more
            wp = Warp(np.vstack([S] + [A] * (1 if len(A) else 0)), np.vstack([D] + [B] * (1 if len(A) else 0)), (w, h), smooth=src.get("smooth", [60, 30, 12, 5])[it])
    pw = np.c_[wp(pv), pv[:, 2]]
    tri, _, _ = native.raster(pw, t, w, h)
    m2 = tri >= 0
    s1 = (m2 & ref_mask).sum() / (m2 | ref_mask).sum()
    if verbose:
        dd = np.linalg.norm(wp(pv) - pv[:, :2], axis=1)
        print(f"  {verbose}: overlap {s0:.3f} -> {s1:.3f}, shift median {np.median(dd):.1f} px, 95% {np.percentile(dd, 95):.1f} px")
    return wp, m2
