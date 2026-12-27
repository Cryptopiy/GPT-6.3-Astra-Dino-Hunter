"""Variants of an animal: a smooth deformation of the finished adult mesh. UV, weights, regions and topology stay the same."""
import numpy as np
from scipy.interpolate import RBFInterpolator

from .sdf import spline


class SideWarp:
    """pairs of side sheet pixels (adult -> variant); the plane of the side view is bent by a thin plate spline, widths by a table over x"""

    def __init__(self, pairs, to_adult, to_variant, width, smooth=0.0, eye=None):
        a = np.array([to_adult(*p) for p, _ in pairs], float)
        b = np.array([to_variant(*q) for _, q in pairs], float)
        self.f = RBFInterpolator(a, b - a, kernel="thin_plate_spline", smoothing=smooth, degree=1)
        w = np.array(sorted(width), float)              # rows: adult x, factor
        self.w = w

    def __call__(self, p):
        p = np.asarray(p, float)
        q = np.atleast_2d(p)
        d = np.concatenate([self.f(q[i:i + 20000, [0, 2]]) for i in range(0, len(q), 20000)])
        o = q.copy()
        o[:, 0] += d[:, 0]
        o[:, 2] += d[:, 1]
        o[:, 1] = q[:, 1] * np.interp(q[:, 0], self.w[:, 0], self.w[:, 1])
        return o if p.ndim > 1 else o[0]


def frames(c, up):
    t = np.gradient(c, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    u = np.asarray(up, float) - t * (t @ np.asarray(up, float))[:, None]
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    return t, u, np.cross(t, u)


def rehorn(p, sel, old, old_r, new, new_r, up=(0, 0, 1), blend=0.12, base=None, cut=None):
    """moves the skin points `sel` of a horn from the axis `old` (points) to the axis `new`; near the root it follows `base` (already warped points).
    cut: 0..1 breaks the horn there"""
    n = 160
    A, B = spline(np.c_[np.array(old, float), np.array(old_r, float)], n)[0], spline(np.c_[np.array(new, float), np.array(new_r, float)], n)[0]
    ta, ua, oa = frames(A[:, :3], up)
    tb, ub, ob = frames(B[:, :3], up)
    q = p[sel]
    d = np.linalg.norm(q[:, None] - A[None, :, :3], axis=2)
    k = d.argmin(1)
    v = q - A[k, :3]
    ax = (v * ta[k]).sum(1)                       # what is left along the axis (tip cap)
    r = np.maximum(A[k, 3], 0.004)
    x, y = (v * ua[k]).sum(1) / r, (v * oa[k]).sum(1) / r
    s = k / (n - 1)
    kb = k.copy()
    rb = B[kb, 3]
    if cut is not None:
        f = np.clip((s - cut) / (1 - cut), 0, 1)
        kb = np.minimum(k, int(cut * (n - 1)) + (f * 0.035 * n).astype(int)).clip(0, n - 1)
        rb = B[int(cut * (n - 1)), 3] * np.where(s > cut, np.sqrt(np.clip(1 - f ** 1.4, 0, 1)), 1) * np.where(s > cut, 1, B[kb, 3] / B[int(cut * (n - 1)), 3])
        ax = np.where(s > cut, 0.018 * np.sin(9 * x + 4 * y) * np.sin(7 * y), ax)
    rb = np.maximum(rb, 1e-4)
    o = B[kb, :3] + ub[kb] * (x * rb)[:, None] + ob[kb] * (y * rb)[:, None] + tb[kb] * (np.clip(ax, -0.02, 0.05) * np.minimum(rb / r, 1))[:, None]
    # A second horn must preserve the first and the full-body deformation.
    out = (base if base is not None else p).copy()
    if base is not None:
        w = np.clip(s / blend, 0, 1)
        w = (w * w * (3 - 2 * w))[:, None]
        o = base[sel] * (1 - w) + o * w
    out[sel] = o
    return out
