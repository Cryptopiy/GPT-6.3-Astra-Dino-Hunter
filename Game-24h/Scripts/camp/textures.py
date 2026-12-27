"""Astra pictures -> game textures of the camp: Source_Assets/camp/tex/<name>_{C,N,ORM}.png.  python Scripts/camp/textures.py [names]
Missing pictures are replaced by a plain procedural texture and reported, run again when they exist."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from pathlib import Path
from PIL import Image
from scipy.ndimage import gaussian_filter as G
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "Source_Assets/camp/tex"; OUT.mkdir(parents=True, exist_ok=True)
# name: (picture, height picture or None, size, real width m, relief mm, rough mid, rough from luminance, metal, saturation, brightness, seam fix)
T = {
 "boards": ("References/textures/boards_weathered.png", "References/textures/boards_weathered_H.png", 2048, .95, 1.8, .86, -.10, 0, .9, 1.0, "x"),
 "wood": ("References/textures/wood_silver.png", "References/textures/wood_silver_H.png", 1024, .5, 1.6, .84, -.1, 0, 1, 1.0, "xy"),
 "bark": ("References/textures/bark_douglasfir.png", None, 1024, .5, 7., .92, -.05, 0, 1, 1.0, "xy"),
 "split": ("References/camp_tex/split_fir.png", None, 1024, .3, 1.4, .78, -.1, 0, .92, .92, "xy"),
 "logends": ("References/camp_tex/log_ends.png", None, 1024, .5, .8, .85, -.1, 0, .9, .92, ""),
 "char": ("References/camp_tex/charred_log.png", None, 1024, .3, 5., .78, .15, 0, .8, 1.0, "xy"),
 "ash": ("References/textures/charcoal_ash.png", "References/textures/charcoal_ash_H.png", 1024, .5, 5., .95, 0, 0, .9, 1.0, "xy"),
 "stone": ("References/textures/granite_lichen.png", "References/textures/granite_lichen_H.png", 1024, .5, 3., .82, -.1, 0, 1, 1.0, "xy"),
 "steel": ("References/camp_tex/steel_mug.png", None, 1024, .15, .10, .44, .35, 1, 1, 1.25, "xy"),
 "brass": ("References/camp_tex/brass_old.png", None, 1024, .15, .10, .42, .35, 1, 1, 1.25, "xy"),
 "canvas": ("References/camp_tex/canvas_tent.png", None, 2048, .6, .45, .93, 0, 0, 1, 1.0, "xy"),
 "wool": ("References/camp_tex/wool_blanket.png", None, 1024, .4, 1.6, .97, 0, 0, 1, 1.0, "xy"),
 "waxed": ("References/textures/canvas_waxed.png", "References/textures/canvas_waxed_H.png", 1024, .45, .5, .60, .25, 0, 1, 1.0, "xy"),
 "card": ("References/camp_tex/cartridge_box.png", None, 1024, .12, .15, .88, 0, 0, 1, 1.0, ""),
 "leather": ("References/journal/leather_C.png", "References/journal/leather_C_H.png", 1024, .15, .35, .55, -.25, 0, 1, 1.0, "xy"),
}
FLAT = {"boards": (.42, .40, .36), "wood": (.45, .42, .37), "logends": (.62, .48, .33), "char": (.05, .05, .052), "ash": (.45, .44, .42), "stone": (.36, .35, .33), "canvas": (.68, .64, .54), "wool": (.36, .17, .12), "waxed": (.27, .27, .17), "card": (.60, .48, .30), "leather": (.23, .13, .08)}

CROP = {"log_ends.png": (.002, .002, .336, .336)}       # a sheet of nine ends: the first full disc, its bark at 0.47 of the picture
def load(p, size, mode="RGB"):
    im = Image.open(p).convert(mode); c = CROP.get(Path(p).name)
    if c: im = im.crop([int(v * k) for v, k in zip(c, im.size * 2)])
    return np.asarray(im.resize((size, size), Image.LANCZOS), np.float32) / 255
def seamless(a, axes):
    """cross-fade a narrow border with the shifted picture so opposite edges meet"""
    n = a.shape[0]; w = n // 10
    for ax, k in (("x", 1), ("y", 0)):
        if ax not in axes: continue
        d = np.abs(np.take(a, 0, k) - np.take(a, n - 1, k)).mean()
        r = np.roll(a, n // 2, k); t = np.ones(n); c = np.arange(n); t = np.clip(np.minimum(c, n - 1 - c) / w, 0, 1); t = t * t * (3 - 2 * t)
        sh = [1, 1, 1][: a.ndim]; sh[k] = n; a = a * t.reshape(sh) + r * (1 - t.reshape(sh))
    return a
def flatten(c):
    """remove large light changes so the tiling does not show"""
    l = c.mean(2); lo = G(l, c.shape[0] / 7, mode="wrap"); return np.clip(c * (l.mean() / np.maximum(lo, .02))[..., None] ** .8, 0, 1)
def normal(h, width, relief):
    n = h.shape[0]; px = width / n; dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2 * relief * .001 / px; dy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) / 2 * relief * .001 / px   # OpenGL, green up
    v = np.stack([-dx, -dy, np.ones_like(h)], -1); v /= np.linalg.norm(v, axis=-1, keepdims=True); return v * .5 + .5
def save(n, s, a): Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(OUT / f"{n}_{s}.png")

def make(name):
    pic, hp, size, width, relief, rough, rl, metal, sat, bright, axes = T[name]; f = ROOT / pic; miss = not f.exists()
    if miss:
        rng = np.random.default_rng(len(name)); g = lambda s: G(rng.normal(size=(size, size)), s, mode="wrap") * s * 2; c = np.array(FLAT[name], np.float32) * (1 + .10 * np.clip(g(2) + g(12) * .6, -2, 2))[..., None]; c = np.clip(c, 0, 1).astype(np.float32)
    else: c = load(f, size); c = seamless(flatten(c) if axes else c, axes)
    if name == "logends":      # no white outside the disc: the last ring of bark is drawn on to the corners
        y, x = np.mgrid[0:size, 0:size] / (size - 1.) - .5; r = np.hypot(x, y); k = np.minimum(1, .448 / np.maximum(r, 1e-6)); c = c[np.round((y * k + .5) * (size - 1)).astype(int), np.round((x * k + .5) * (size - 1)).astype(int)]
    l = c @ np.array([.3, .59, .11], np.float32); c = np.clip((l[..., None] + (c - l[..., None]) * sat) * bright, 0, 1)
    if hp and name != "boards" and (ROOT / hp).exists(): h = seamless(load(ROOT / hp, size, "L"), axes)
    else: h = l - G(l, size / 24, mode="wrap") * .8; h = (h - np.percentile(h, 1)) / max(1e-4, np.percentile(h, 99) - np.percentile(h, 1)); h = np.clip(G(h, .7, mode="wrap"), 0, 1)
    ao = np.clip(1 - np.clip(G(h, size / 90, mode="wrap") - h, 0, 1) * 2.2, .25, 1); ln = (l - l.mean()) / max(.02, l.std() * 2.5); r = np.clip(rough + rl * np.clip(ln, -1, 1) * -1 if metal else rough + rl * np.clip(ln, -1, 1), .12, 1)
    if metal: r = np.clip(rough - .30 * np.clip(ln, -1, 1) * .6, .2, .9)
    m = np.full_like(l, metal)
    if name in ("steel", "brass") and not miss: rust = np.clip((c[..., 0] - c[..., 2] * (1.35 if name == "steel" else 6)) * 6 - .4, 0, 1) if name == "steel" else np.clip((.16 - l) * 9, 0, 1); m = m * (1 - .85 * G(rust, 1)); r = np.clip(r + .35 * rust, 0, 1)
    save(name, "C", c); save(name, "N", normal(h, width, relief)); save(name, "ORM", np.stack([ao, r, m], -1)); save(name, "H", h); print(name, "PLACEHOLDER" if miss else "ok", "mean", np.round(c.reshape(-1, 3).mean(0), 2))
for n in (sys.argv[1:] or T): make(n)
