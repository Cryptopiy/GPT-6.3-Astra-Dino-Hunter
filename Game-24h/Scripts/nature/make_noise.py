"""Tiling noise for sky, clouds and mist -> Source_Assets/nature/. Run: python Scripts/nature/make_noise.py (about 1 minute, CPU)
T_NatShape_M.png   128^3 volume as a 16 x 8 atlas. R billowy perlin-worley, G worley fbm, B fine worley fbm, A smooth perlin fbm. Every channel is a uniform 0..1 distribution.
T_NatWeather_M.png 1024^2 tile. R large cloud fields, G clumped cells (cumulus groups), B streaks (cirrus), A medium soft noise."""
import numpy as np
from pathlib import Path
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree
OUT = Path(__file__).resolve().parents[2] / "Source_Assets/nature"; OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(11)


def uniform(a):  # rank transform to a flat histogram
    s = np.sort(a.ravel()[::max(1, a.size // 400000)]); return np.interp(a, s, np.linspace(0, 1, len(s))).astype(np.float32)


def perlin(shape, period):
    """periodic gradient noise, len(shape) dims, period = cells per side"""
    d = len(shape); g = rng.normal(size=(period,) * d + (d,)); g /= np.linalg.norm(g, axis=-1, keepdims=True)
    ax = [np.arange(n) / n * period for n in shape]; P = np.stack(np.meshgrid(*ax, indexing="ij"), -1); I = np.floor(P).astype(int); F = P - I
    U = F ** 3 * (F * (F * 6 - 15) + 10); out = 0
    for c in range(2 ** d):
        o = np.array([(c >> k) & 1 for k in range(d)]); J = (I + o) % period; w = np.prod(np.where(o, U, 1 - U), -1)
        out = out + w * np.sum(g[tuple(J[..., k] for k in range(d))] * (F - o), -1)
    return out.astype(np.float32)


def fbm(shape, p, octaves, gain=0.5):
    return sum(perlin(shape, p * 2 ** i) * gain ** i for i in range(octaves))


def worley(shape, cells):
    d = len(shape); n = cells ** d; idx = np.stack(np.meshgrid(*[np.arange(cells)] * d, indexing="ij"), -1).reshape(n, d)
    pts = (idx + rng.random((n, d))) / cells
    ax = [(np.arange(s) + 0.5) / s for s in shape]; Q = np.stack(np.meshgrid(*ax, indexing="ij"), -1).reshape(-1, d)
    r = cKDTree(pts % 1.0, boxsize=1.0).query(Q, workers=-1)[0]
    return (1 - np.clip(r * cells, 0, 1.2) / 1.2).reshape(shape).astype(np.float32)


N = 128; S3 = (N, N, N)
w = {c: worley(S3, c) for c in (4, 8, 14, 20, 28, 40)}
low = w[4] * .625 + w[8] * .25 + w[14] * .125; mid = w[8] * .625 + w[14] * .25 + w[28] * .125; hi = w[14] * .5 + w[28] * .3 + w[40] * .2
p = uniform(fbm(S3, 4, 4)); pw = np.clip((p - (uniform(low) - 1)) / 2.0, 0, 1) * 0.55 + uniform(low) * 0.45
vol = np.stack([uniform(pw), uniform(mid), uniform(hi), uniform(fbm(S3, 3, 3))], -1)
atlas = np.zeros((8 * N, 16 * N, 4), np.uint8)
for z in range(N): atlas[(z // 16) * N:(z // 16 + 1) * N, (z % 16) * N:(z % 16 + 1) * N] = (vol[:, :, z].transpose(1, 0, 2) * 255 + .5).astype(np.uint8)
Image.fromarray(atlas).save(OUT / "T_NatShape_M.png")

M = 1024; S2 = (M, M)
R = uniform(fbm(S2, 3, 6, .52)); clump = uniform(fbm(S2, 5, 3))
G = uniform(uniform(worley(S2, 14) * .6 + worley(S2, 27) * .28 + worley(S2, 50) * .12) * .62 + clump * .38)
# streaks: noise stretched along x and combed by a flow
st = perlin(S2, 4) * 0; k = 1.0
base = rng.normal(size=S2).astype(np.float32)
for sx, sy, a in ((60, 5, 1.0), (110, 2.6, .55), (30, 1.4, .25)):
    n = ndimage.gaussian_filter(base, (sy, sx), mode="wrap"); st = st + a * n / n.std()
fl = fbm(S2, 3, 3) * 46
yy, xx = np.meshgrid(np.arange(M), np.arange(M), indexing="ij")
st = ndimage.map_coordinates(st, [yy + fl, xx + np.roll(fl, 200, 0)], order=1, mode="wrap")
B = uniform(st + 0.7 * uniform(fbm(S2, 4, 4)))
A = uniform(fbm(S2, 7, 5))
Image.fromarray((np.stack([R, G, B, A], -1) * 255 + .5).astype(np.uint8)).save(OUT / "T_NatWeather_M.png")
print("ok")
