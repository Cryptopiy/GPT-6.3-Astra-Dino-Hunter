"""Textures of the rifle, all tileable: python Assets/rifle/textures.py
walnut_c  4096 = 40 cm, grain along U: References/textures/walnut.png made tileable and extended with fine detail
walnut_m  R figure (tiger stripes, moves with the light), G height (pores, fibre), B roughness variation, A dark streaks
walnut_n  normal of the height
metal_m   2048 = 10 cm: R scratches, G finger prints and oil film, B brushing along U, A pits and speckle
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Assets/build/rifle"


def noise(shape, lx, ly, seed, beta=0.0):
    """Tileable Gaussian noise with correlation lengths in pixels, unit variance."""
    h, w = shape
    r = np.random.default_rng(seed)
    F = np.fft.rfft2(r.standard_normal((h, w), dtype=np.float32))
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None]
    k = (fx * lx) ** 2 + (fy * ly) ** 2
    F *= np.exp(-k * 4.0) if beta == 0 else 1 / (1 + k * 16) ** (beta / 2)
    F[0, 0] = 0
    n = np.fft.irfft2(F, s=(h, w)).astype(np.float32)
    return n / n.std()


def sample(a, x, y):
    """Bilinear, wrapped."""
    h, w = a.shape
    x0, y0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    fx, fy = (x - x0).astype(np.float32), (y - y0).astype(np.float32)
    x0 %= w
    y0 %= h
    x1, y1 = (x0 + 1) % w, (y0 + 1) % h
    return (a[y0, x0] * (1 - fx) + a[y0, x1] * fx) * (1 - fy) + (a[y1, x0] * (1 - fx) + a[y1, x1] * fx) * fy


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ranks(a, bins=4096):
    h, e = np.histogram(a, bins)
    c = np.cumsum(h) / a.size
    return np.interp(a, (e[1:] + e[:-1]) / 2, c).astype(np.float32)


def normal(h, px_per_cm, depth_cm):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * px_per_cm * depth_cm
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * px_per_cm * depth_cm
    n = np.stack([-dx, -dy, np.ones_like(h)], -1)          # DirectX: green follows V downward
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def save(name, a):
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(OUT / f"{name}.png")
    print(name, a.shape, flush=True)


def tile(a, band):
    """Make a picture tileable: cross-fade the borders with the opposite side."""
    for ax in (0, 1):
        a = np.moveaxis(a, ax, 0)
        n = len(a) - band
        w = ss(0, 1, np.arange(band) / band).reshape(-1, *[1] * (a.ndim - 1))
        o = a[:n].copy()
        o[:band] = a[:band] * w + a[n:n + band] * (1 - w)
        a = np.moveaxis(o, 0, ax)
    return a


def walnut():
    """References/textures/walnut.png enlarged to 4096 = 40 cm: its colour and figure, with new fibre and pores where the picture has no detail."""
    N = 4096
    px = N / 40.0
    im = np.asarray(Image.open(ROOT / "References/textures/walnut.png").convert("RGB"), np.float32) / 255
    im = tile(im, 150)
    big = np.stack([np.asarray(Image.fromarray(np.pad(im[..., c], 8, mode="wrap")).resize((round(N * (im.shape[1] + 16) / im.shape[1]), round(N * (im.shape[0] + 16) / im.shape[0])), Image.BICUBIC), np.float32) for c in range(3)], -1)
    o = (big.shape[0] - N) // 2, (big.shape[1] - N) // 2
    big = big[o[0]:o[0] + N, o[1]:o[1] + N]
    lum = big.mean(-1)

    def blur(a, sx, sy):
        F = np.fft.rfft2(a)
        fy, fx = np.fft.fftfreq(a.shape[0])[:, None], np.fft.rfftfreq(a.shape[1])[None]
        return np.fft.irfft2(F * np.exp(-2 * np.pi ** 2 * ((fx * sx) ** 2 + (fy * sy) ** 2)), s=a.shape).astype(np.float32)
    # the picture without its pixel-size dashes, they are replaced by sharp ones
    soft = np.stack([blur(big[..., c], 3.4, 1.7) for c in range(3)], -1)
    y, x = np.mgrid[0:N, 0:N].astype(np.float32)
    streak = ranks(blur(lum, 1.2 * px, 0.10 * px))
    figure = blur(lum, 0.10 * px, 0.35 * px) - blur(lum, 0.9 * px, 0.35 * px)
    figure = np.tanh(figure / figure.std() * 0.8)
    wy = noise((N, N), 6 * px, 2.5 * px, 1) * 0.10 * px
    fibre = sample(noise((N, N), 1.0 * px, 0.018 * px, 7), x, y + wy)
    fibre2 = sample(noise((N, N), 3.0 * px, 0.05 * px, 8), x, y + wy)
    rng = np.random.default_rng(11)
    por = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(por)
    n = 120000
    xs, ys = rng.random(n) * N, rng.random(n) * N
    keep = rng.random(n) < 0.18 + 0.82 * (1 - streak[ys.astype(int) % N, xs.astype(int) % N]) ** 1.3
    for a, b in zip(xs[keep], ys[keep]):
        L = (0.04 + 0.24 * rng.random() ** 2) * px
        s, v = rng.normal() * 0.03, int(100 + 155 * rng.random())
        w = 1 if rng.random() < 0.8 else 2
        d.line([(a, b), (a + L, b + L * s)], fill=v, width=w)
        if a + L > N:
            d.line([(a - N, b), (a - N + L, b + L * s)], fill=v, width=w)
    pores = np.asarray(por.filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255
    col = soft * (1 - 0.50 * pores[..., None]) * (1 + 0.045 * fibre[..., None] + 0.035 * fibre2[..., None])
    save("walnut_c", col)
    height = np.clip(0.75 - 0.7 * pores + 0.05 * fibre, 0, 1)
    save("walnut_m", np.stack([figure * 0.5 + 0.5, height, np.clip(0.5 + 0.35 * (0.5 - streak) + 0.08 * noise((N, N), 2 * px, 1 * px, 13), 0, 1), 1 - streak], -1))
    save("walnut_n", normal(height, px, 0.008))


def metal():
    N = 2048
    px = N / 10.0
    rng = np.random.default_rng(21)
    S = 2
    im = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(im)
    for k in range(1500):
        a = rng.normal() * 0.35 if rng.random() < 0.6 else rng.random() * np.pi
        L = px * (0.15 + 1.6 * rng.random() ** 3)
        x0, y0 = rng.random(2) * N
        c = rng.normal() * 0.25
        pts = [(x0 + np.cos(a + c * t) * L * t, y0 + np.sin(a + c * t) * L * t) for t in np.linspace(0, 1, 7)]
        v = int(40 + 215 * rng.random() ** 2.5)
        for ox in (-N, 0, N):
            for oy in (-N, 0, N):
                d.line([(p + ox, q + oy) for p, q in pts], fill=v, width=1)
    scr = np.asarray(im.filter(ImageFilter.GaussianBlur(0.45)), np.float32) / 255
    # finger prints: whorls of ridges inside soft ovals, over a cloudy film of oil
    film = 0.5 + 0.22 * noise((N, N), 1.4 * px, 1.1 * px, 22) + 0.08 * noise((N, N), 0.3 * px, 0.25 * px, 23)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    wob = noise((N, N), 0.5 * px, 0.5 * px, 24) * 2.2
    pr = np.zeros((N, N), np.float32)
    for k in range(9):
        cx, cy, an = rng.random() * N, rng.random() * N, rng.random() * 6.28
        dx, dy = (xx - cx + N / 2) % N - N / 2, (yy - cy + N / 2) % N - N / 2
        u, v = dx * np.cos(an) + dy * np.sin(an), -dx * np.sin(an) + dy * np.cos(an)
        r = np.sqrt((u / 1.45) ** 2 + v ** 2)
        ridge = 0.5 + 0.5 * np.sin((r + 0.12 * u + wob) * 2 * np.pi / (0.048 * px))
        m = ss(0.85, 0.35, np.sqrt((u / 1.4) ** 2 + v ** 2) / px) * (0.5 + 0.5 * ss(-1, 0.6, noise((N, N), 0.35 * px, 0.35 * px, 30 + k)))
        pr = np.maximum(pr, m * (0.35 + 0.65 * ridge) * (0.5 + 0.5 * rng.random()))
    smear = np.clip(film + 0.45 * pr, 0, 1)
    brush = np.clip(0.5 + 0.17 * noise((N, N), 2.2 * px, 0.012 * px, 25) + 0.08 * noise((N, N), 5 * px, 0.05 * px, 26), 0, 1)
    pit = np.clip(0.5 + 0.16 * noise((N, N), 0.028 * px, 0.028 * px, 27) + 0.07 * noise((N, N), 0.1 * px, 0.1 * px, 28), 0, 1)
    save("metal_m", np.stack([scr, smear, brush, pit], -1))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if not sys.argv[1:] or 'walnut' in sys.argv:
        walnut()
    if not sys.argv[1:] or 'metal' in sys.argv:
        metal()
