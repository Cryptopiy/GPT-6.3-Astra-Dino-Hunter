"""Tileable noise for the clouds. Output: Assets/build/sky/*.png
  cloud_shape.png   128^3 grey, 16x8 tiles: Perlin-Worley, equalised to a uniform histogram
  cloud_detail.png   64^3 grey, 8x8 tiles: inverted Worley fbm
  cloud_weather.png 1024^2 rgba: R cumulus cells, G broken sheet, B tall/low variation, A high cirrus streaks (all equalised)
Run: python Assets/sky/make_noise.py
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

OUT = Path(__file__).resolve().parent.parent / "build" / "sky"
rng = np.random.default_rng(58)


def equal(a):
    r = np.empty(a.size, np.float32)
    r[np.argsort(a, axis=None, kind="stable")] = np.linspace(0, 1, a.size, dtype=np.float32)
    return r.reshape(a.shape)


def norm(a):
    return (a - a.min()) / (a.max() - a.min())


def worley(n, cells, dim, jitter=0.95):
    """1 at feature points, 0 far away; periodic."""
    g = np.stack(np.meshgrid(*[np.arange(cells)] * dim, indexing="ij"), -1).reshape(-1, dim).astype(np.float64)
    p = (g + 0.5 + (rng.random(g.shape) - 0.5) * jitter) / cells % 1.0
    q = np.stack(np.meshgrid(*[(np.arange(n) + 0.5) / n] * dim, indexing="ij"), -1).reshape(-1, dim)
    d, _ = cKDTree(p, boxsize=1.0).query(q, workers=4)
    return np.clip(1 - d.reshape((n,) * dim) * cells, 0, 1).astype(np.float32)


def perlin(n, cells, dim):
    """Periodic gradient noise, about -1..1."""
    v = rng.normal(size=(cells,) * dim + (dim,))
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    x = np.arange(n) * cells / n
    i = np.floor(x).astype(int)
    f = x - i
    u = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros((n,) * dim, np.float32)
    for c in np.ndindex(*(2,) * dim):
        idx = np.ix_(*[(i + c[k]) % cells for k in range(dim)])
        g = v[idx]
        dot, w = 0, 1
        for k in range(dim):
            sh = [1] * dim
            sh[k] = n
            dot = dot + g[..., k] * (f - c[k]).reshape(sh)
            w = w * (u if c[k] else 1 - u).reshape(sh)
        out += (dot * w).astype(np.float32)
    return out


def fbm(n, cells, dim, octaves, gain=0.5):
    return sum(perlin(n, cells * 2 ** o, dim) * gain ** o for o in range(octaves))


def sheet(v, cols):
    n = v.shape[0]
    rows = n // cols
    a = (v * 255 + 0.5).astype(np.uint8)
    # slices along the last axis become Z
    return np.concatenate([np.concatenate([a[:, :, r * cols + c].T for c in range(cols)], 1) for r in range(rows)], 0)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    n = 128
    p = norm(fbm(n, 4, 3, 5))
    w = worley(n, 5, 3) * 0.6 + worley(n, 11, 3) * 0.27 + worley(n, 23, 3) * 0.13
    w = norm(w)
    pw = norm(np.clip((p - (1 - w)) / (w + 1e-3), -1.2, 1) * 0.6 + w * 0.9)
    Image.fromarray(sheet(equal(pw) * 0.55 + norm(pw) * 0.45, 16)).save(OUT / "cloud_shape.png")
    n = 64
    d = worley(n, 5, 3) * 0.55 + worley(n, 10, 3) * 0.3 + worley(n, 20, 3) * 0.15
    Image.fromarray(sheet(equal(d) * 0.6 + norm(d) * 0.4, 8)).save(OUT / "cloud_detail.png")

    n = 1024
    # Cumulus: clusters of round cells of very different size inside larger moist areas.
    big = norm(fbm(n, 3, 2, 3))
    cells = np.maximum(worley(n, 9, 2) * 1.0, worley(n, 17, 2) * 0.86)
    cells = np.maximum(cells, worley(n, 31, 2) * 0.62)
    wob = fbm(n, 24, 2, 4)
    r = equal(gaussian_filter(cells * 0.62 + big * 0.62 + wob * 0.10, 1.5, mode="wrap"))
    # Broken sheet: long rolls across the wind with gaps.
    yy, xx = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    base = fbm(n, 6, 2, 6, 0.55)
    warp = fbm(n, 4, 2, 4)
    s = map_coordinates(fbm(n, 10, 2, 5, 0.5), [yy + warp * 70, xx * 1.0 + warp * 45], order=1, mode="wrap")
    g = equal(s + base * 0.75 + worley(n, 22, 2) * 0.32)
    b = equal(fbm(n, 7, 2, 4))
    # Cirrus: strongly stretched, bent streaks.
    c = np.zeros((n, n), np.float32)
    for o, (cy, cx, a) in enumerate([(12, 3, 1.0), (28, 5, 0.6), (64, 8, 0.38), (128, 16, 0.2)]):
        m = max(cx, cy)
        f = perlin(n, m if n % m == 0 else 2 ** int(np.ceil(np.log2(m))), 2)
        k = max(1, cy // cx)
        f = f[:, (np.arange(n) // 1) % n]
        f = map_coordinates(f, [yy + warp * 60 + np.sin(xx / n * 2 * np.pi) * 25, (xx // 1) / k], order=1, mode="wrap") if False else gaussian_filter(rng.normal(size=(n, n)), (n / cy / 5, n / cx / 5), mode="wrap")
        c += a * f / f.std()
    c = map_coordinates(c, [yy + warp * 90, xx + warp * 60], order=1, mode="wrap")
    c = equal(c * 0.6 + fbm(n, 4, 2, 3) / 0.25)
    rgba = np.stack([r, g, b, c], -1)
    Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), "RGBA").save(OUT / "cloud_weather.png")
    prev = np.concatenate([np.concatenate([rgba[..., 0], rgba[..., 1]], 1), np.concatenate([rgba[..., 2], rgba[..., 3]], 1)], 0)
    Image.fromarray((prev * 255).astype(np.uint8)).resize((1024, 1024)).save(OUT / "preview_weather.png")


main()
