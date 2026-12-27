"""Test grounds for look development (weights in vertex data, see M_GroundPatch): trail, shore, gravel bar.  python Scripts/ground/patch.py"""
import sys, math, numpy as np
from geo import *
def n2(x, y, s, seed): return noise(T(np.stack([x / s, y / s, 0 * x + seed * 1.7], -1)), seed).cpu().numpy()
def ss(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def write(name, x0, x1, y0, y1, h, fn):
    xs, ys = np.arange(x0, x1 + 1e-6, h), np.arange(y0, y1 + 1e-6, h); X, Y = np.meshgrid(xs, ys, indexing="ij"); Z, W, asp, shore, can = fn(X, Y); n, m = X.shape
    P = np.stack([X, Y, Z], -1).reshape(-1, 3); i = np.arange(n * m).reshape(n, m); a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel(); F = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    W = np.stack([np.broadcast_to(w, X.shape) for w in W], -1).reshape(-1, 7); W = W / W.sum(1, keepdims=True); f = lambda a: np.broadcast_to(a, X.shape).reshape(-1)
    dmesh.save(str(OUT / f"{name}.dmesh"), P, F, COL=W[:, :4], UV0=P[:, :2] / 1.0, UV1=W[:, 4:6], UV2=np.stack([W[:, 6], f(asp)], 1), UV3=np.stack([np.clip((f(shore) + 1) / 4, 0, 1), f(can)], 1), materials=["Ground"]); open(OUT / f"{name}_z.bin", "wb").write(np.array(Z.shape, np.int32).tobytes() + Z.astype(np.float32).tobytes()); print(name, P.shape, F.shape)
def trail_c(x): return .55 * np.sin(x * .55 + .3) + .035 * x * np.abs(x) * .35
def trail(X, Y):
    d = np.abs(Y - trail_c(X)); d = d + .16 * n2(X, Y, .9, 1) + .06 * n2(X, Y, .25, 2); mud = 1 - ss(.55, .95, d); bank = ss(.5, 2.2, d)
    Z = -.10 * (1 - ss(.2, .9, d)) + .42 * bank ** 1.2 * (1 + .5 * n2(X, Y, 1.8, 3)) + .10 * n2(X, Y, 1.1, 4) * ss(.5, 1.5, d) + .03 * n2(X, Y, .4, 5) + .02 * n2(X, Y, .9, 6)
    moss = ss(.0, .35, n2(X, Y, 1.3, 7) + .25 * n2(X, Y, .35, 8) + .15) * ss(.8, 1.3, d); floor = (1 - mud) * (1 - moss)
    return Z, [floor + .02, mud, moss * .95, .12 * ss(.9, 1.3, d) * (1 - moss), 0, 0, 0], 0., 3., .75
def shore(X, Y):
    s = X + .5 * n2(X, Y, 3., 11) + .15 * n2(X, Y, .8, 12)                    # water towards -x ... land at +x
    Z = np.where(s > 0, .10 * s + .05 * ss(0, 1, s) + .12 * ss(1.2, 2.6, s), .16 * s) + .02 * n2(X, Y, .5, 13); bank = ss(1.0, 1.9, s + .3 * n2(X, Y, .5, 14)); lb = 1 - ss(-.2, .5, s); gr = (1 - bank) * (1 - lb)
    return Z, [bank * .9, bank * .1 * ss(0, .4, n2(X, Y, 1, 15)), bank * ss(.05, .4, n2(X, Y, 1.2, 16)) * 1.2, bank * .25, gr, 0, lb], 0., np.clip(Z / .12, -1, 3), .3
def bar(X, Y):
    Z = .10 * n2(X, Y, 5., 21) + .04 * n2(X, Y, 1.6, 22) + .015 * n2(X, Y, .6, 23); return Z, [.02 + .3 * ss(.35, .6, n2(X, Y, 2.5, 24)), 0, 0, .8 * ss(.42, .65, n2(X, Y, 3., 25)), 1., 0, .25 * ss(.1, .5, n2(X, Y, 2.2, 26))], 0., 3., 0.
if __name__ == "__main__":
    write("Patch_Trail", -3, 14, -5, 5, .025, trail); write("Patch_Shore", -5, 6, -7, 7, .025, shore); write("Patch_Bar", -4, 26, -12, 12, .04, bar)
