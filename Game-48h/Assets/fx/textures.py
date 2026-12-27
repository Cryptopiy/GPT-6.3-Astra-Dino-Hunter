"""Sheets for particles and decals, atlas of footprints. Sources: Astra pictures in References/textures.
    python Assets/fx/textures.py            -> Assets/build/fx/*.png
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

SRC, OUT = Path("References/textures"), Path("Assets/build/fx")
OUT.mkdir(parents=True, exist_ok=True)


def load(name, size=None, mode="RGB"):
    im = Image.open(SRC / f"{name}.png").convert(mode)
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255


def save(name, a):
    a = np.clip(a, 0, 1)
    Image.fromarray((a * 255 + 0.5).astype(np.uint8)).save(OUT / f"{name}.png")
    print(name, a.shape)


def lum(a):
    return a @ np.array([0.3, 0.55, 0.15], np.float32)


def stack(a, b):
    return np.concatenate([a, b], 0)


def key_blue(a):
    """Alpha and clean colour of a subject on (0,0,255)."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    al = 1 - np.clip((b - np.maximum(r, g)) / 0.9, 0, 1)
    al = np.clip((al - 0.12) / 0.80, 0, 1)
    c = (a - (1 - al)[..., None] * np.array([0, 0, 1])) / np.maximum(al, 0.05)[..., None]
    c[..., 2] = np.minimum(c[..., 2], np.minimum(c[..., 0], c[..., 1]) * 1.03 + 0.01)      # no blue spill
    c = np.clip(c, 0, 1)
    # Colours continue outside of the edge, so that mips do not get dark or blue borders.
    idx = nd.distance_transform_edt(al < 0.9, return_indices=True)[1]
    c = np.where((al < 0.9)[..., None], c[idx[0], idx[1]], c)
    return np.dstack([c, al])


# splash and drops, dust and smoke: one channel, white on black
def level(a, lo, hi):
    return np.clip((a - lo) / (hi - lo), 0, 1)


save("splash", stack(level(lum(load("splash_sheet", 1024)), 0.02, 0.85), level(lum(load("drops_sheet", 1024)), 0.02, 0.8)))
save("puff", stack(level(lum(load("dust_sheet", 1024)), 0.015, 0.72), level(lum(load("smoke_sheet", 1024)), 0.01, 0.55)))
save("debris", stack(key_blue(load("debris_sheet", 1024)), key_blue(load("leaves_sheet", 1024))))

# blood: density from white paper
b = load("blood_sheet", 1024)
d = 1 - np.minimum(b[..., 1], b[..., 2])
a = np.clip(d * 1.08 - 0.02, 0, 1)
# highlights inside the drops are not holes
filled = nd.grey_closing(a, footprint=np.hypot(*np.mgrid[-6:7, -6:7]) <= 6.2)
a = np.maximum(a, filled * 0.96 * (filled > 0.6))
save("blood", np.dstack([b[..., 0] * 0 + 0.3, b[..., 0] * 0, b[..., 0] * 0, a]))

# ------------------------------------------------------------------------------------------------ footprint atlas
N = 512
rng = np.random.default_rng(5)


def noise(scale, seed):
    r = np.random.default_rng(seed)
    n = nd.gaussian_filter(r.standard_normal((N, N)), scale, mode="wrap")
    return n / n.std()


def from_height(name, fill, rotate=0, flip=False, squash=(1, 1), floor=0.62, grow=0):
    """Astra height map -> depth (R) and rim (G). The print is centred and scaled so that its length is `fill` of the cell."""
    h = load(name, 1024, "L")
    h = nd.gaussian_filter(h, 1.0)
    edge = np.concatenate([h[:40].ravel(), h[-40:].ravel(), h[:, :40].ravel(), h[:, -40:].ravel()])
    base = np.median(edge)
    dip = np.clip(base - 0.035 - h, 0, 1)
    rise = np.clip(h - base - 0.03, 0, 1)
    core = dip > 0.035
    core = nd.binary_closing(core, iterations=6)
    lab, n = nd.label(core)
    if n > 1:
        size = nd.sum(core, lab, range(1, n + 1))
        core = np.isin(lab, 1 + np.flatnonzero(size > size.max() * 0.02))
    core = nd.binary_fill_holes(core)
    if grow:
        core = nd.binary_dilation(core, iterations=grow)
    ys, xs = np.nonzero(core)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    hi = np.percentile(dip[core], 96)
    soft = nd.gaussian_filter(core.astype(np.float32), 3.0)
    inside = nd.distance_transform_edt(core)
    wall = np.clip(inside / 16.0, 0, 1) ** 0.7
    depth = soft * wall * (floor + (1 - floor) * np.clip(dip / hi, 0, 1))
    rim = np.clip(rise / max(np.percentile(rise[rise > 0.02], 97), 0.05), 0, 1) * (1 - np.clip(soft * 1.4, 0, 1))
    # resample: print length -> fill * N
    s = max(y1 - y0, (x1 - x0) * squash[0]) / (fill * N)
    print(f"{name}: larger side / length = {max(y1 - y0, (x1 - x0) * squash[0]) / (y1 - y0):.2f}")
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    v, u = (yy - N / 2) * s / squash[1], (xx - N / 2) * s / squash[0]
    if flip:
        u = -u
    out = [nd.map_coordinates(m, [cy + v, cx + u], order=1, mode="constant") for m in (depth, rim)]
    w = np.clip((np.minimum(np.minimum(xx, yy), N - 1 - np.maximum(xx, yy))) / 14, 0, 1)
    return np.dstack([out[0] * w, out[1] * w, np.zeros((N, N))])


def tail():
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N - 0.5
    x = xx + 0.02 * np.sin(yy * 9) + 0.004 * noise(9, 1)
    d = np.exp(-(x / 0.10) ** 4)
    end = np.clip((0.5 - np.abs(yy)) * 7, 0, 1)
    grooves = 0.75 + 0.25 * np.clip(nd.gaussian_filter1d(np.repeat(np.random.default_rng(3).standard_normal((1, N)), N, 0), 5, axis=1) * 2.5, -1, 1)
    rim = np.exp(-((np.abs(x) - 0.15) / 0.035) ** 2) * (0.6 + 0.3 * noise(6, 2))
    return np.dstack([d * end * grooves, np.clip(rim, 0, 1) * end, 0 * d])


def body():
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N - 0.5
    r = np.hypot(xx / 0.30, yy / 0.44) + 0.05 * noise(22, 7)
    d = np.clip((1.05 - r) * 3.0, 0, 1) * (0.8 + 0.07 * noise(12, 8))
    rim = np.exp(-((r - 1.12) / 0.07) ** 2) * (0.55 + 0.25 * noise(7, 9))
    return np.dstack([np.clip(d, 0, 1), np.clip(rim, 0, 1), 0 * d])


def blood_cell(k):
    c = 256
    s = a[(k // 4) * c:(k // 4 + 1) * c, (k % 4) * c:(k % 4 + 1) * c]
    s = np.asarray(Image.fromarray((s * 255).astype(np.uint8)).resize((N, N), Image.LANCZOS), np.float32) / 255
    return np.dstack([s, 0 * s, 0 * s])


# order of EDinoPrint; toes point up in the atlas; the length of the print covers 84 % of the cell (CellFill in C++)
F = 0.84
cells = [
    lambda: from_height("track_boot_h", F, floor=0.5), lambda: from_height("track_boot_h", F, flip=True, floor=0.5),
    lambda: from_height("track_trike_h", F), lambda: from_height("track_trikefront_h", F),
    lambda: from_height("track_para_h", F), lambda: from_height("track_parafront_h", F),
    lambda: from_height("track_rex_h", F), lambda: from_height("track_raptor_h", F),
    lambda: from_height("track_galli_h", F, squash=(0.8, 1), grow=9), lambda: from_height("track_anky_h", F),
    lambda: from_height("track_trikefront_h", F, flip=True), lambda: from_height("track_galli_h", F, grow=5),
    tail, body, lambda: blood_cell(1), lambda: blood_cell(9)]
atlas = np.zeros((4 * N, 4 * N, 3), np.float32)
for i, f in enumerate(cells):
    try:
        c = f()
    except FileNotFoundError as e:
        print("missing", e.filename, "-> rex shape for now")
        c = from_height("track_rex_h", F)
    atlas[(i // 4) * N:(i // 4 + 1) * N, (i % 4) * N:(i % 4 + 1) * N] = c
save("prints", atlas)
