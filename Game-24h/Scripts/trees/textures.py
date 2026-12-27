"""Tree textures from Astra pictures: non repeating bark by quilting (colour and height cut along the same seams), normal, ORM.
    python Scripts/trees/textures.py [name ...]        -> Source_Assets/trees/tex/T_<name>_{C,N,ORM,H}.png
Everything stays tileable. H is also read by the trunk generator, so relief and colour match."""
import sys, os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); OUT = ROOT + "/Source_Assets/trees/tex/"; R = ROOT + "/References/"


def rd(p, grey=False):
    im = cv2.imdecode(np.fromfile(p if os.path.isabs(p) else R + p, np.uint8), cv2.IMREAD_GRAYSCALE if grey else cv2.IMREAD_COLOR)
    if im is None: raise IOError(p)
    return im.astype(np.float32) / 255


def wr(p, a):
    os.makedirs(os.path.dirname(p), exist_ok=True); cv2.imencode(".png", (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8))[1].tofile(p)


def gblur(a, s): return ndi.gaussian_filter(a, (s, s) + (0,) * (a.ndim - 2), mode="wrap")


def make_tile(a, m=48):
    """Hide a small mismatch at the borders by fading the difference across a band."""
    a = a.copy()
    for ax in (0, 1):
        b = np.moveaxis(a, ax, 0); d = (b[0] - b[-1]) / 2; w = (1 - np.arange(m) / m) ** 2; w = w.reshape(-1, *([1] * (b.ndim - 1))); b[:m] -= d[None] * w; b[-m:] += d[None] * w[::-1]
    return a


def flat_light(c, s=160, k=.7):
    """Remove big brightness and tint drifts that would show as repetition."""
    lo = gblur(c, s); return np.clip(c * (lo.mean((0, 1)) / np.maximum(lo, 1e-3)) ** k, 0, 1)


def quilt(srcs, shape, patch=440, ov=150, cand=70, seed=1, wh=1.5):
    """srcs: list of (h,w,k) stacked images with the same layout. Toroidal quilting with minimum error seams."""
    rng = np.random.default_rng(seed); H, W = shape; K = srcs[0].shape[2]; out = np.zeros((H, W, K), np.float32); have = np.zeros((H, W), bool); step = patch - ov
    small = [cv2.resize(ndi.gaussian_filter(s, (3, 3, 0), mode="wrap"), None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA) for s in srcs]
    wt = np.ones(K, np.float32); wt[3:] = wh
    yy, xx = np.mgrid[:patch, :patch]; edge = np.minimum(np.minimum(yy, xx), np.minimum(patch - 1 - yy, patch - 1 - xx))
    ny, nx = int(np.ceil(H / step)), int(np.ceil(W / step))
    for j in range(ny):
        for i in range(nx):
            y0, x0 = int(j * H / ny), int(i * W / nx); iy, ix = (y0 + np.arange(patch)) % H, (x0 + np.arange(patch)) % W; g = np.ix_(iy, ix); cur, old = out[g], have[g]
            best = None; o4 = cv2.resize(old.astype(np.float32), None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA) > .5; c4 = cv2.resize(cur, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
            for _ in range(cand if old.any() else 1):
                k = int(rng.integers(len(srcs))); s = small[k]; a, b = int(rng.integers(s.shape[0])), int(rng.integers(s.shape[1])); q = s[np.ix_((a + np.arange(c4.shape[0])) % s.shape[0], (b + np.arange(c4.shape[1])) % s.shape[1])]
                e = (((q - c4) ** 2 @ wt) * o4).sum()
                if best is None or e < best[0]: best = (e, k, a * 4, b * 4)
            _, k, a, b = best; s = srcs[k]; new = s[np.ix_((a + np.arange(patch)) % s.shape[0], (b + np.arange(patch)) % s.shape[1])]
            if old.any():
                err = ndi.gaussian_filter(((new - cur) ** 2 @ wt), 2); err = err / np.percentile(err[old], 90)
                mk = np.zeros((patch, patch), np.int16); mk[~old | (edge > ov + 6)] = 1; mk[(edge < 4) & old] = 2
                if (mk == 2).any():
                    lab = ndi.watershed_ift((255 * (1 - np.clip(err, 0, 1) ** .5)).astype(np.uint8), mk); w = ndi.gaussian_filter((lab == 1).astype(np.float32), 2.5)
                    w[~old] = 1; w[(edge < 1) & old] = 0
                else: w = np.ones((patch, patch), np.float32)
            else: w = np.ones((patch, patch), np.float32)
            out[g] = cur * (1 - w[..., None]) + new * w[..., None]; have[g] = True
    return out


def normal(H, metres, depth):
    """OpenGL normal from height 0..1; metres = (height, width) of the tile, depth in metres."""
    gy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / 2 * depth / (metres[0] / H.shape[0]); gx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / 2 * depth / (metres[1] / H.shape[1])
    n = np.stack([-gx, gy, np.ones_like(H)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True); return n * .5 + .5


def finish(name, C, H, metres, depth, rough=(.95, .7), sat=1., gain=1., fine=.35):
    """Write C (sRGB), N, ORM (AO, roughness, height)."""
    H = np.clip((H - np.percentile(H, .5)) / (np.percentile(H, 99.5) - np.percentile(H, .5)), 0, 1)
    lum = C @ np.array([.114, .587, .299], np.float32); hp = lum - gblur(lum, 3); hf = np.clip(gblur(H, 1.0) + hp * fine, 0, 1)   # fine grain from the photo
    ao = np.clip(1 - 2.2 * np.maximum(gblur(H, 14) - H, 0) - 1.2 * np.maximum(gblur(H, 40) - H, 0), .12, 1)
    C = lum[..., None] + (C - lum[..., None]) * sat; C = C * gain / np.clip(ao, .45, 1)[..., None] ** .35   # the photo holds some occlusion already
    ro = np.clip(rough[0] + (rough[1] - rough[0]) * H ** 1.5 + hp * -.5, 0, 1); n = normal(hf, metres, depth)
    wr(OUT + f"T_{name}_C.png", C); wr(OUT + f"T_{name}_N.png", n[..., ::-1]); wr(OUT + f"T_{name}_ORM.png", np.stack([H, ro, ao], -1)); wr(OUT + f"T_{name}_H.png", H)
    print("wrote", name, C.shape, "mean", C.mean((0, 1))[::-1].round(3))


def load_pair(c, h, s=160, k=.6):
    C = rd(c)
    if os.path.exists(R + h): H = rd(h, True)
    else: l = C.mean(-1); H = np.clip(.5 + (gblur(l, 1.5) - gblur(l, 60)) * 2.2, 0, 1); print('  height from brightness (no', h, ')')
    if H.shape != C.shape[:2]: H = cv2.resize(H, (C.shape[1], C.shape[0]), interpolation=cv2.INTER_CUBIC)
    return np.concatenate([make_tile(flat_light(C, s, k)), make_tile(H)[..., None]], -1)


def bark_big(name, pairs, mult, size, metres, depth, **kw):
    fin = {k: kw.pop(k) for k in ("rough", "sat", "gain", "fine") if k in kw}; src = [load_pair(*p) for p in pairs]; h, w = src[0].shape[:2]
    q = quilt(src, (int(h * mult[0]), int(w * mult[1])), **kw); q = cv2.resize(q, (size[1], size[0]), interpolation=cv2.INTER_LANCZOS4); finish(name, q[..., :3], q[..., 3], metres, depth, **fin)


def simple(name, c, h, size, metres, depth, **kw):
    q = load_pair(c, h); q = cv2.resize(q, (size, size), interpolation=cv2.INTER_LANCZOS4); finish(name, q[..., :3], q[..., 3], metres, depth, **kw)


JOBS = {
    # name: metres (v, u) of one tile and relief depth are repeated in species.TILE
    "BarkFir": lambda: bark_big("BarkFir", [("textures/bark_douglasfir.png", "trees/bark_douglasfir_H.png")], (3, 2), (4096, 2048), (3.9, 2.6), .06),
    "BarkCedar": lambda: bark_big("BarkCedar", [("textures/bark_cedar.png", "textures/bark_cedar_H.png")], (3, 2), (4096, 2048), (4.2, 2.8), .035, patch=520),
    "BarkAspen": lambda: bark_big("BarkAspen", [("textures/bark_aspen.png", "textures/bark_aspen_H.png")], (3, 1), (4096, 1024), (2.4, .8), .006, patch=420, ov=150),
    "BarkYoung": lambda: simple("BarkYoung", "textures/bark_young_fir.png", "textures/bark_young_fir_H.png", 1024, (.6, .6), .008),
    "WoodSilver": lambda: simple("WoodSilver", "textures/wood_silver.png", "textures/wood_silver_H.png", 2048, (1.2, 1.2), .015),
    "WoodRotten": lambda: simple("WoodRotten", "textures/wood_rotten.png", "textures/wood_rotten_H.png", 1024, (1., 1.), .03),
    "Moss": lambda: simple("Moss", "textures/moss_dense.png", "textures/moss_dense_H.png", 1024, (.6, .6), .03, sat=.72, gain=.9),
}
if __name__ == "__main__":
    for n in sys.argv[1:] or JOBS:
        try: JOBS[n]()
        except IOError as e: print("missing", n, e)
