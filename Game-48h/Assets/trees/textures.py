"""Bark and wind textures from the Astra pictures.

    python Assets/trees/textures.py [bark_fir bark_cedar bark_aspen moss]

For every References/textures/<name>.png writes Assets/build/trees/T_<name>_{C,N,M}.png (2048): albedo with the baked light removed,
DirectX normal, masks R height, G roughness, B cavity. T_WindNoise.png feeds DynamicWind (R slow noise, A quick noise).
make_set() is reusable: other workers may call it for their own surfaces.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")  # each BLAS thread reserves memory on this crowded machine
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Assets/build/trees"


def blur(a, s):
    """Gaussian blur that wraps around the borders."""
    p = int(min(a.shape[0] // 2 - 1, s * 4 + 2))
    b = cv2.copyMakeBorder(a, p, p, p, p, cv2.BORDER_WRAP)
    return cv2.GaussianBlur(b, (0, 0), s)[p:-p, p:-p]


def norm(a, lo=1, hi=99):
    x, y = np.percentile(a, [lo, hi])
    return np.clip((a - x) / (y - x + 1e-9), 0, 1)


def seamless(img, w=0.12):
    """Makes a picture tile: the last strip is blended over the first one along a wandering seam (the result is smaller by w)."""
    for ax in (0, 1):
        a = np.moveaxis(img, ax, 0)
        n = a.shape[0]
        k = int(n * w)
        head, tail = a[:k], a[n - k:]
        # cheapest path through the overlap, so that plates of bark are not cut or doubled
        cost = cv2.GaussianBlur(np.abs(head - tail).sum(2), (0, 0), 1.5) + 0.02
        acc = cost.copy()
        m = a.shape[1]
        for x in range(1, m):
            p = np.pad(acc[:, x - 1], 1, constant_values=1e9)
            acc[:, x] += np.minimum(np.minimum(p[:-2], p[1:-1]), p[2:])
        path = np.zeros(m, int)
        path[-1] = acc[:, -1].argmin()
        for x in range(m - 2, -1, -1):
            lo = max(0, path[x + 1] - 1)
            path[x] = lo + acc[lo:path[x + 1] + 2, x].argmin()
        t = np.clip((np.arange(k)[:, None] - path[None]) / 10 + 0.5, 0, 1)[..., None]
        out = a[:n - k].copy()
        out[:k] = tail * (1 - t) + head * t
        img = np.moveaxis(out, 0, ax)
    return np.ascontiguousarray(img)


def make_set(src, name, out=OUT, size=2048, crack=0.0, relief=1.0, rough=(0.72, 0.95), delight=0.55):
    img = cv2.imread(str(src)).astype(np.float32) / 255
    edge = np.abs(img[:, 0] - img[:, -1]).mean() + np.abs(img[0] - img[-1]).mean()
    inner = np.abs(img[:, 0] - img[:, 1]).mean() + np.abs(img[0] - img[1]).mean()
    if edge > inner * 1.6:
        img = seamless(img)
    img = cv2.resize(img, (size, size), interpolation=cv2.INTER_CUBIC).clip(0, 1)
    k = size / 2048
    lin = img ** 2.2
    lum = lin @ np.array([0.07, 0.72, 0.21], np.float32)
    L = np.sqrt(lum)
    # Height: broad plates from blurred brightness, flakes from the middle band; orange or black cracks are deep.
    broad = norm(blur(L, 9 * k) - blur(L, 90 * k))
    mid = norm(blur(L, 2.5 * k) - blur(L, 12 * k))
    fine = norm(L - blur(L, 2.5 * k))
    h = 0.62 * broad + 0.26 * mid + 0.12 * fine
    if crack > 0:
        redness = norm(blur((lin[..., 2] - lin[..., 0]) / (lum + 0.03), 3 * k), 40, 99)
        h = h * (1 - crack * redness)
    h = norm(blur(h, 0.8 * k), 0.3, 99.7)
    n = np.zeros((size, size, 3), np.float32)
    for s, w in ((1.0, 1.0), (4.0, 2.2), (12.0, 3.5)):
        g = blur(h, s * k)
        n[..., 0] -= (np.roll(g, -1, 1) - np.roll(g, 1, 1)) * w
        n[..., 1] -= (np.roll(g, -1, 0) - np.roll(g, 1, 0)) * w
    n[..., :2] *= 3.2 * relief
    n[..., 2] = 1
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    cav = np.clip(1 - 2.2 * np.clip(blur(h, 14 * k) - h, 0, 1), 0.15, 1)
    shade = blur(L, 30 * k)
    flat = lin / (np.clip(cav, 0.35, 1) ** delight)[..., None] * (shade.mean() / shade)[..., None] ** (delight * 1.2)
    alb = np.clip(flat, 0, 1) ** (1 / 2.2)
    r = rough[1] - (rough[1] - rough[0]) * norm(blur(h, 2 * k)) * (0.6 + 0.4 * fine)
    out.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out / f"T_{name}_C.png"), (alb * 255 + 0.5).astype(np.uint8))
    # picture rows go down, so the green channel already points down as DirectX wants
    cv2.imwrite(str(out / f"T_{name}_N.png"), ((n[..., ::-1] * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8))
    cv2.imwrite(str(out / f"T_{name}_M.png"), (np.dstack([cav, r, h]) * 255 + 0.5).astype(np.uint8))
    print(name, "edge", round(float(edge), 3), "inner", round(float(inner), 3), "mean albedo", (alb.reshape(-1, 3).mean(0)[::-1] ** 2.2).round(3))


def tile_noise(n, freqs, rng):
    a = np.zeros((n, n))
    y, x = np.mgrid[0:n, 0:n] / n * 2 * np.pi
    for fx, fy, amp in freqs:
        a += amp * np.sin(fx * x + fy * y + rng.uniform(0, 6.28))
    return a


def wind(n=256):
    rng = np.random.default_rng(5)
    def band(lo, hi, cnt):
        f = []
        while len(f) < cnt:
            fx, fy = rng.integers(-hi, hi + 1, 2)
            r = np.hypot(fx, fy)
            if lo <= r <= hi:
                f.append((fx, fy, 1 / r))
        return norm(tile_noise(n, f, rng), 0.5, 99.5)
    slow, quick = band(1, 6, 40), band(6, 22, 90)
    cv2.imwrite(str(OUT / "T_WindNoise.png"), (np.dstack([slow, slow, slow, quick]) * 255).astype(np.uint8))


CFG = {"bark_fir": dict(crack=0.75, relief=1.15), "bark_cedar": dict(crack=0.35, relief=1.0), "bark_aspen": dict(relief=0.35, rough=(0.55, 0.8), delight=0.3),
       "moss": dict(relief=0.8, rough=(0.8, 0.98), delight=0.4)}
if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    wind()
    for n in sys.argv[1:] or ["bark_fir", "moss"]:
        make_set(ROOT / f"References/textures/{n}.png", n, **CFG.get(n, {}))
