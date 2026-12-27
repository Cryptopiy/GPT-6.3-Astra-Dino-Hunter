"""Astra surface scans -> seamless PBR slices for the ground texture arrays.

    python Assets/ground/pbr.py [names...]      # all layers whose source exists, unchanged ones are skipped
    python Assets/ground/pbr.py mud --force

Input   References/textures/<src>.png (1254 px)
Output  Assets/build/ground/<name>_c.png  RGBA: sRGB albedo + height (alpha, linear 0..1)
        Assets/build/ground/<name>_n.png  RGBA: surface slope along +U and +V (0.5 = flat, +-SLOPE_MAX), roughness, ambient occlusion
        Assets/build/ground/<name>_h.png  height alone, 1024, for displacement
Texture axes: +U = world +X, +V = world +Y, slopes are dH/dU and dH/dV, so there is no question of green up or down.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from scipy import fft as sfft
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Assets/build/ground"
SRC = ROOT / "References/textures"
CFG = json.loads((ROOT / "Assets/ground/layers.json").read_text(encoding="utf-8"))
PX = CFG["size_px"]
SLOPE_MAX = 2.0
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def lin(x): return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)
def srgb(x): x = np.clip(x, 0, 1); return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055).astype(np.float32)


def blur(a, s):
    """Gaussian with wrap-around, in the frequency domain: exact for any radius. CPU only: torch would commit gigabytes."""
    h, w = a.shape[:2]
    fy, fx = np.fft.fftfreq(h).astype(np.float32)[:, None], np.fft.rfftfreq(w).astype(np.float32)[None]
    g = np.exp(-2 * (math.pi * s) ** 2 * (fy * fy + fx * fx)).astype(np.float32)

    def one(x):
        f = sfft.rfft2(x.astype(np.float32), workers=6)
        f *= g
        return sfft.irfft2(f, s=(h, w), workers=6).astype(np.float32)
    return one(a) if a.ndim == 2 else np.dstack([one(a[..., k]) for k in range(a.shape[2])])


def rank(a):
    """Values replaced by their quantile 0..1."""
    q = np.quantile(a, np.linspace(0, 1, 513))
    return np.interp(a, q, np.linspace(0, 1, 513)).astype(np.float32)


def norm(a, lo=0.5, hi=99.5):
    p, q = np.percentile(a, [lo, hi])
    return np.clip((a - p) / max(q - p, 1e-6), 0, 1).astype(np.float32)


def degrid(img):
    """The picture generator leaves a faint regular weave: isolated peaks in the spectrum. Pull them down to their surroundings."""
    f = np.fft.fft2(img, axes=(0, 1))
    m = np.abs(f).mean(-1)
    med = ndi.median_filter(m, size=15, mode="wrap")
    h, w = m.shape
    fy, fx = np.abs(np.fft.fftfreq(h))[:, None], np.abs(np.fft.fftfreq(w))[None]
    peak = (m > 4.0 * med) & (np.hypot(fy, fx) > 0.06)
    peak = ndi.binary_dilation(peak, iterations=1)
    g = np.where(peak, med / np.maximum(m, 1e-6), 1.0)
    return np.real(np.fft.ifft2(f * g[..., None], axes=(0, 1))).astype(np.float32), int(peak.sum())


def seam_error(a):
    inner = np.abs(np.diff(a, axis=1)).mean()
    return np.abs(a[:, 0] - a[:, -1]).mean() / inner, np.abs(a[0] - a[-1]).mean() / np.abs(np.diff(a, axis=0)).mean()


def quilt_x(a, frac=0.2):
    """Makes the picture periodic along X: the overlap is cut along the least visible path and blended per frequency band."""
    n = a.shape[1]
    o = int(n * frac)
    m = n - o
    A, B = a[:, :o], a[:, m:]                      # B continues the right border, A is the left border
    cost = cv2.GaussianBlur(((A - B) ** 2).sum(-1), (0, 0), 2.0) + 1e-4
    ramp = np.abs(np.linspace(-1, 1, o)) ** 6 * cost.max() * 4
    cost = np.tile(cost + ramp[None], (3, 1))
    acc = cost.copy()
    for y in range(1, len(acc)):
        p = np.pad(acc[y - 1], 1, constant_values=1e9)
        acc[y] += np.minimum(np.minimum(p[:-2], p[1:-1]), p[2:])
    path = np.zeros(len(acc), int)
    path[-1] = acc[-1].argmin()
    for y in range(len(acc) - 2, -1, -1):
        x = path[y + 1]
        lo = max(0, x - 1)
        path[y] = lo + acc[y, lo:x + 2].argmin()
    h = a.shape[0]
    path = path[h:2 * h]
    d = np.arange(o)[None] - path[:, None]         # > 0: use A
    out = a[:, :m].copy()
    prevA, prevB, mix = A, B, 0
    for s in (1.5, 6, 24):
        la, lb = cv2.GaussianBlur(prevA, (0, 0), s), cv2.GaussianBlur(prevB, (0, 0), s)
        w = 0.5 + 0.5 * np.tanh(d / (1.6 * s))[..., None]
        mix = mix + (prevA - la) * w + (prevB - lb) * (1 - w)
        prevA, prevB = la, lb
    w = np.clip(np.arange(o) / (o - 1), 0, 1)[None, :, None]
    w = w * w * (3 - 2 * w)
    out[:, :o] = mix + prevA * w + prevB * (1 - w)
    return out


def upscale(a):
    """To PX, with believable grain in the octave that the enlargement leaves empty: the picture's own fine grain, moved
    to the finer scale and weighted by the local contrast."""
    n = a.shape[0]
    pad = 16
    w = np.pad(a, ((pad, pad), (pad, pad), (0, 0)), mode="wrap")
    s = PX / n
    big = cv2.resize(w, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    o = int(round(pad * s))
    big = big[o:o + PX, o:o + PX]
    k = int(math.ceil(PX / n))
    tiled = np.roll(np.tile(a, (k, k, 1)), (n // 3, n // 5), (0, 1))
    small = cv2.resize(tiled, (PX, PX), interpolation=cv2.INTER_AREA) if tiled.shape[0] != PX else tiled   # wraps, slightly rescaled
    lb, ls = big @ LUMA, small @ LUMA
    fine = ls - blur(ls, 1.1)
    band = lb - blur(lb, 2.2)
    act, own = np.sqrt(blur(band ** 2, 7)), np.sqrt(blur(fine ** 2, 7)) + 1e-4
    add = np.clip(fine / own * act * 0.55, -0.12, 0.12)
    return big * (1 + add / np.maximum(blur(lb, 3), 0.02))[..., None]


def stones(L, gap_px, cover, med=7, grain=90):
    """Domes for rounded stones. Gaps are narrow dark lines (black-hat, so a dark stone is not a gap); every point then lies in the
    largest circle that fits between the gaps (local thickness) and gets the height of a flattened ball of that size, in pixels."""
    P = 64
    g = (norm(L, 1, 99) * 255).astype(np.uint8)
    g = cv2.medianBlur(np.pad(g, P, mode="wrap"), med)
    bh = cv2.morphologyEx(g, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (gap_px, gap_px))).astype(np.float32) - g
    bh = cv2.GaussianBlur(bh, (0, 0), 1.0)
    gap = bh > np.percentile(bh, 100 - cover)
    n, lab, st, _ = cv2.connectedComponentsWithStats(gap.astype(np.uint8), connectivity=8)
    gap = gap & (st[lab, cv2.CC_STAT_AREA] > grain)          # grains of the granite are not gaps
    d = cv2.distanceTransform((~gap).astype(np.uint8), cv2.DIST_L2, 5)
    R = np.maximum(d, 1.0)
    for r in np.geomspace(2, max(d.max(), 3), 22):
        core = d >= r
        if core.any():
            near = cv2.distanceTransform((~core).astype(np.uint8), cv2.DIST_L2, 5) < r
            R[near] = np.maximum(R[near], r)
    R = np.maximum(cv2.GaussianBlur(R, (0, 0), 3), d)
    t = np.clip(d / R, 0, 1)
    h = R ** 0.85 * np.sqrt(np.clip(1 - (1 - t) ** 2, 0, 1))
    return cv2.GaussianBlur(h, (0, 0), 1.6)[P:-P, P:-P]


def height(kind, L):
    """0..1. L: log luminance without its large-scale part, PX x PX."""
    def bands(ws):
        prev, r = L, 0
        for s, w in ws:
            b = blur(L, s)
            d = prev - b
            r = r + w * d / (d.std() + 1e-5)
            prev = b
        return r
    if kind in ("stones", "scree"):
        H = stones(L, 23, 24) if kind == "stones" else stones(L, 27, 20, 13, 420)
        H = np.minimum(H, np.percentile(H, 99.7))
        return norm(H + H.std() * 0.05 * bands(((1.5, 0.4), (4, 0.7), (10, 0.6))), 0.2, 99.9)
    if kind == "litter":      # needles, twigs, blades: light things lie on top of dark gaps
        return norm(bands(((1.5, 0.12), (4, 0.5), (10, 1.0), (28, 1.2), (70, 1.0))))
    if kind == "leaves":
        return norm(bands(((1.5, 0.08), (4, 0.2), (12, 0.8), (30, 1.4), (70, 0.8))))
    if kind == "moss":
        return norm(bands(((1.5, 0.1), (4, 0.35), (12, 0.7), (36, 1.5), (90, 1.9))))
    if kind == "soil":
        return norm(bands(((1.5, 0.08), (4, 0.25), (10, 0.7), (26, 1.1), (64, 1.4), (120, 1.0))))
    if kind == "rock":
        return norm(bands(((1.5, 0.08), (4, 0.2), (12, 0.35), (40, 0.9), (110, 1.6))))
    if kind == "cliff":
        return norm(bands(((1.5, 0.25), (4, 0.5), (12, 0.8), (36, 1.2), (100, 1.6))))
    if kind == "snow":
        return norm(bands(((1.5, 0.15), (4, 0.25), (12, 0.5), (36, 1.0), (100, 1.8))))
    raise SystemExit("unknown kind " + kind)


def build(la, force):
    src = SRC / f"{la['src']}.png"
    if not src.exists():
        return "no source"
    key = json.dumps(la, sort_keys=True) + str(src.stat().st_mtime) + str(Path(__file__).stat().st_mtime)
    stamp = OUT / f"{la['name']}.key"
    if not force and stamp.exists() and stamp.read_text() == key:
        return "unchanged"
    t0 = time.time()
    a = lin(cv2.cvtColor(cv2.imread(str(src)), cv2.COLOR_BGR2RGB).astype(np.float32) / 255)
    e = seam_error(a)
    a, npeak = degrid(a)
    if max(e) > 1.35:
        a = quilt_x(a)
        a = quilt_x(a.transpose(1, 0, 2)).transpose(1, 0, 2)
        k = min(a.shape[:2])
        a = cv2.resize(a, (k, k), interpolation=cv2.INTER_AREA)
    e2 = seam_error(a)
    # Even light: the large-scale brightness goes, a part of the large-scale colour stays as natural variety.
    a = np.maximum(a, 1e-4)
    L0 = a @ LUMA
    low = blur(L0, a.shape[0] / 9)
    a = a * (L0.mean() / np.maximum(low, 1e-3))[..., None] ** 0.85
    lowc = blur(a, a.shape[0] / 7)
    a = a * (a.mean((0, 1), keepdims=True) / np.maximum(lowc, 1e-3)) ** 0.6
    a = np.clip(upscale(np.clip(a, 1e-4, 1)), 1e-4, 1.5)
    lum = a @ LUMA
    L = np.log(np.maximum(lum, 2e-3))
    L = L - blur(L, 160)
    h = height(la["kind"], L)
    # Slopes in cm per cm at texture resolution.
    px_cm = la["size"] * 100 / PX
    hc = h * la["relief"]
    hs = blur(hc, 0.7)
    gx = (np.roll(hs, -1, 1) - np.roll(hs, 1, 1)) / (2 * px_cm)
    gy = (np.roll(hs, -1, 0) - np.roll(hs, 1, 0)) / (2 * px_cm)
    k = 1 / (1 + (np.hypot(gx, gy) / 2.6) ** 2) ** 0.5      # luminance is not height: no vertical walls from single needles
    gx, gy = gx * k, gy * k
    # Occlusion: how far a point lies below its surroundings, at three radii.
    ao = np.ones_like(h)
    for r, w in ((3, 0.5), (9, 0.6), (26, 0.5)):
        ao *= 1 - np.clip(w * (blur(hc, r) - hc) / (r * px_cm * 0.9 + 0.12), 0, 0.75)
    ao = np.clip(ao / np.percentile(ao, 92), 0.12, 1)
    # Albedo without the baked shade of the gaps, on a measured brightness.
    a = a / np.maximum(ao, 0.35)[..., None] ** 0.25
    m = a.mean((0, 1))
    g = float(m @ LUMA)
    a = g + (a - (a @ LUMA)[..., None]) * la["sat"] + ((a @ LUMA) - g)[..., None]
    a = a * la["alb"] / max(float((a @ LUMA).mean()), 1e-4)
    if la["kind"] != "snow":
        k = 0.62 / max(np.percentile(a, 99.9), 0.62)
        a = np.where(a > 0.3, 0.3 + (a - 0.3) * k, a)
    # Roughness: hollow and dark = rougher, worn tops slightly smoother.
    r = la["rough"] + 0.10 * (0.5 - rank(lum)) * (1 if la["kind"] != "snow" else 0.4) + 0.08 * (0.5 - h)
    OUT.mkdir(parents=True, exist_ok=True)
    u8 = lambda x: (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)
    c = u8(srgb(a))
    cv2.imwrite(str(OUT / f"{la['name']}_c.png"), np.dstack([c[..., ::-1], u8(h)]))
    n = np.dstack([u8(np.clip(r, 0.05, 1)), u8(0.5 + gy / SLOPE_MAX / 2), u8(0.5 + gx / SLOPE_MAX / 2), u8(ao)])   # file order BGRA
    cv2.imwrite(str(OUT / f"{la['name']}_n.png"), n)
    cv2.imwrite(str(OUT / f"{la['name']}_h.png"), u8(cv2.resize(blur(h, 1.0), (PX // 2, PX // 2), interpolation=cv2.INTER_AREA)))
    stamp.write_text(key)
    return (f"seam {e[0]:.2f}/{e[1]:.2f} -> {e2[0]:.2f}/{e2[1]:.2f}, weave peaks {npeak}, height mean {h.mean():.2f}, slope p99 {np.percentile(np.hypot(gx, gy), 99):.2f}, "
            f"mean ao {ao.mean():.2f}, {time.time() - t0:.0f} s")


def preview(names):
    """Lit preview 2 x 2 tiles of every layer: also shows the seam."""
    rows = []
    for n in names:
        c = cv2.imread(str(OUT / f"{n}_c.png"), cv2.IMREAD_UNCHANGED).astype(np.float32) / 255
        q = cv2.imread(str(OUT / f"{n}_n.png"), cv2.IMREAD_UNCHANGED).astype(np.float32) / 255
        gx, gy = (q[..., 2] - 0.5) * 2 * SLOPE_MAX, (q[..., 1] - 0.5) * 2 * SLOPE_MAX
        nn = np.dstack([-gx, -gy, np.ones_like(gx)])
        nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
        sun = np.array([-0.55, -0.5, 0.67])
        li = 0.35 * q[..., 3] + 0.9 * np.clip(nn @ (sun / np.linalg.norm(sun)), 0, 1)
        lit = srgb(lin(c[..., :3]) * li[..., None] * 1.6)
        t = np.tile(cv2.resize(lit, (512, 512), interpolation=cv2.INTER_AREA), (2, 2, 1))[256:768, 256:768]
        z = lit[600:1112, 600:1112]
        H = np.dstack([cv2.resize(c[..., 3], (512, 512), interpolation=cv2.INTER_AREA)] * 3)
        im = np.hstack([cv2.resize(c[..., :3], (512, 512), interpolation=cv2.INTER_AREA), t, z, H])
        im = np.ascontiguousarray((np.clip(im, 0, 1) * 255).astype(np.uint8))
        cv2.putText(im, n, (8, 28), 0, 0.9, (255, 255, 255), 2)
        rows.append(im)
    p = ROOT / "_scratch/ground/pbr_preview.jpg"
    cv2.imwrite(str(p), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(p)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--show", nargs="*", help="only draw the preview sheet of these layers")
    a = ap.parse_args()
    done = []
    for la in CFG["layers"]:
        if a.names and la["name"] not in a.names:
            continue
        r = build(la, a.force)
        print(f"{la['name']:13s} {r}", flush=True)
        if r.startswith("seam"):
            done.append(la["name"])
    if done or a.show:
        preview(a.show or done[:5])
