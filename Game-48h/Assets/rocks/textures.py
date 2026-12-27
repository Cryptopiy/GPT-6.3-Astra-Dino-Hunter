"""Astra surface scans -> tileable PBR sets. python Assets/rocks/textures.py [names...]
Output Assets/build/rocks/tex/T_<name>_A.png (albedo, height in alpha) and T_<name>_N.png (normal, DirectX).
Astra's scans are nearly tileable; the borders are healed with a noisy cross fade against a half shifted copy."""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Assets/build/rocks/tex"
SRC = ROOT / "References/textures"

# name: source, frame width in metres, mean slope of the normal map in degrees, options
SETS = {
    "granite": dict(src="rock_lichen", size=2.0, slope=14, flat=0.75),
    "cliff": dict(src="cliff", size=4.0, slope=24, flat=0.5),
    "moss": dict(src="moss", size=0.6, slope=30, flat=0.8),
    "driftwood": dict(src="driftwood", size=0.6, slope=15, flat=0.8, grain=True),
    "rotten": dict(src="rotten_wood", size=0.4, slope=27, flat=0.6, grain=True),
    "bark": dict(src="bark_fir", size=1.0, slope=27, flat=0.7, grain=True, rot="auto"),
    "planks": dict(src="planks_grey", size=0.5, slope=14, flat=0.8, grain=True),
    "canvas": dict(src="canvas_olive", size=0.5, slope=8, flat=0.5),
    "steel": dict(src="steel_rust", size=0.15, slope=4, flat=0.3),
    "leather": dict(src="leather", size=0.3, slope=9, flat=0.6),
    "waxed": dict(src="waxed_cotton", size=0.4, slope=7, flat=0.4),
    "charred": dict(src="charred_wood", size=0.2, slope=26, flat=0.5, grain=True),
    "endgrain": dict(src="../camp/endgrain", size=0.4, slope=14, flat=0.0, clamp=True),
    "paper": dict(src="paper_old", size=0.2, slope=2, flat=0.2),
}
N = 2048


def lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def wblur(a, s):
    """Gaussian blur that wraps around."""
    F = np.fft.rfft2(a, axes=(0, 1))
    fy = np.fft.fftfreq(a.shape[0])[:, None]
    fx = np.fft.rfftfreq(a.shape[1])[None]
    g = np.exp(-2 * (np.pi * s) ** 2 * (fx ** 2 + fy ** 2))
    return np.fft.irfft2(F * (g[..., None] if a.ndim == 3 else g), s=a.shape[:2], axes=(0, 1)).astype(np.float32)


def seam_error(a):
    e = lambda x, y: float(np.abs(x.astype(float) - y).mean())
    return (e(a[:, 0], a[:, -1]) / max(e(a[:, 100], a[:, 101]), 1e-6), e(a[0], a[-1]) / max(e(a[100], a[101]), 1e-6))


def heal(a, rng, w=0.10):
    """Cross fade a band at each border with content from the inside, threshold blended by luminance so that detail stays sharp."""
    n = a.shape[0]
    for axis in (1, 0):
        b = np.moveaxis(a, axis, 0).copy()
        k = int(n * w)
        # band [0,k): fade from the continuation of the far end (mirrored overlap) into itself
        t = np.linspace(0, 1, k, dtype=np.float32)[:, None]
        noise = wblur(rng.random((n, n)).astype(np.float32), 6)[:k]
        noise = (noise - noise.mean()) / noise.std() * 0.12
        m = np.clip((t + noise * (1 - np.abs(2 * t - 1)) - 0.5) / 0.25 + 0.5, 0, 1)[..., None]
        m = m * m * (3 - 2 * m)
        over = b[n - k:].copy()                # last k rows are laid over the first k rows
        head = b[:k] * m + over * (1 - m)
        c = np.concatenate([head, b[k:n - k]], 0)       # n - k rows, tiles exactly
        c = np.moveaxis(c, 0, axis)
        a = cv2.resize(c, (n, n), interpolation=cv2.INTER_LANCZOS4)
    return a


def build(name):
    s = SETS[name]
    src = SRC / f"{s['src']}.png"
    if not src.exists():
        print("missing", src.name)
        return False
    rng = np.random.default_rng(abs(hash(name)) % 1000 if False else sum(map(ord, name)))
    im = np.asarray(Image.open(src).convert("RGB")).astype(np.float32) / 255
    if s.get("rot") == "auto":                 # the grain must run along U
        g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
        if np.abs(np.diff(g, axis=1)).mean() > np.abs(np.diff(g, axis=0)).mean():
            im = np.rot90(im).copy()
    im = cv2.resize(im, (N, N), interpolation=cv2.INTER_LANCZOS4)
    e = seam_error(im)
    if max(e) > 1.6 and not s.get("clamp"):
        im = np.clip(heal(im, rng), 0, 1)
    A = lin(np.clip(im, 0, 1)).astype(np.float32)
    lum = A @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    # remove large scale light and dark clouds: macro variation comes from the shader
    big = wblur(lum, N / 10)
    if s["flat"]:
        A *= ((lum.mean() / np.maximum(big, 1e-3)) ** s["flat"])[..., None]
    lum = np.log(np.maximum(A @ np.array([0.2126, 0.7152, 0.0722], np.float32), 1e-3))
    # height: dark means deep; coarse bands count more than fine ones
    h = np.zeros_like(lum)
    prev = lum
    for sig, wgt in ((1.0, 0.25), (2.5, 0.5), (6, 0.9), (14, 1.2), (34, 1.2), (80, 0.8)):
        b = wblur(lum, sig)
        d = prev - b
        h += wgt * np.tanh(d / (2.5 * d.std() + 1e-6)) * 2.5 * d.std()
        prev = b
    lo, hi = np.percentile(h, (0.5, 99.5))
    h = np.clip((h - lo) / (hi - lo), 0, 1)
    px = s["size"] / N
    H = wblur(h, 0.7)
    gx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / (2 * px)
    gy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / (2 * px)
    relief = 1.0
    for _ in range(25):                                      # metres of relief that give the wanted mean slope
        relief *= np.tan(np.radians(s["slope"])) / np.tan(np.arctan(relief * np.hypot(gx, gy)).mean())
    gx, gy = gx * relief, gy * relief
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)          # +Y of the texture points down: DirectX style
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rgba = np.concatenate([srgb(A), h[..., None]], -1)
    Image.fromarray((np.clip(rgba, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(OUT / f"T_{name}_A.png", compress_level=3)
    Image.fromarray(((n * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)).save(OUT / f"T_{name}_N.png", compress_level=3)
    slope = np.degrees(np.arccos(n[..., 2])).mean()
    print(f"{name}: seam {e[0]:.1f} {e[1]:.1f} mean albedo {A.mean((0, 1)).round(3)} mean slope {slope:.1f} deg, relief {relief * 1000:.1f} mm")
    return True


if __name__ == "__main__":
    for n in sys.argv[1:] or SETS:
        build(n)
