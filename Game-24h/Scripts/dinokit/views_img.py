"""Picture operations for views.py: masks, frames, alignment."""
import cv2, numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def read(p, flags=cv2.IMREAD_COLOR):
    im = cv2.imdecode(np.fromfile(str(ROOT / p), np.uint8), flags)
    if im is None: raise SystemExit(f"cannot read {p}")
    return im


def write(p, im):
    p = ROOT / p; p.parent.mkdir(parents=True, exist_ok=True)
    ok, b = cv2.imencode(p.suffix, im); b.tofile(str(p))


def bg_fit(im, m=None):
    """Smooth (quadratic) model of the plain background from pixels where m is False."""
    h, w = im.shape[:2]; f = im.astype(np.float32)
    yy, xx = np.mgrid[0:h:4, 0:w:4]; x = xx / w - .5; y = yy / h - .5
    A = np.stack([np.ones_like(x), x, y, x * x, y * y, x * y], -1).reshape(-1, 6); s = f[::4, ::4].reshape(-1, 3)
    if m is None:
        med = np.median(np.concatenate([f[:12].reshape(-1, 3), f[-12:].reshape(-1, 3), f[:, :8].reshape(-1, 3), f[:, -8:].reshape(-1, 3)]), 0)
        ok = np.abs(s - med).max(1) < 6
    else:
        ok = ~cv2.erode((~m[::4, ::4]).astype(np.uint8), np.ones((3, 3))).astype(bool).reshape(-1) == False
    c = np.linalg.lstsq(A[ok], s[ok], rcond=None)[0]
    Y, X = np.mgrid[0:h, 0:w].astype(np.float32); X = X / w - .5; Y = Y / h - .5
    B = np.stack([np.ones_like(X), X, Y, X * X, Y * Y, X * Y], -1)
    return (B @ c.astype(np.float32))


def mask(im, thr=7.0, hole=150, shadow=False):
    """Soft alpha (float 0..1) of an animal on a plain grey background."""
    f = im.astype(np.float32); bg = bg_fit(im)
    d = cv2.GaussianBlur(np.abs(f - bg), (0, 0), .7).max(2)
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
    var = np.sqrt(np.maximum(cv2.blur(g * g, (5, 5)) - cv2.blur(g, (5, 5)) ** 2, 0))
    flat = (d < thr) & (var < 3.2)
    if shadow:                        # soft neutral darkening without texture is a shadow
        ch = f - bg; neutral = (ch.max(2) - ch.min(2)) < 5
        flat |= neutral & (var < 2.2) & (ch.mean(2) < 0)
    n, lab, st, _ = cv2.connectedComponentsWithStats(flat.astype(np.uint8), connectivity=4)
    back = np.zeros(flat.shape, bool)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    for i in range(1, n):
        if i in border or st[i, 4] > hole: back |= lab == i
    # narrow gaps (between legs) are too thin for the texture test: plain background colour only, but long and clean
    e = f - bg; thin = cv2.morphologyEx(((d < 11) & (e.max(2) - e.min(2) < 5)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3))); n, lab, st, _ = cv2.connectedComponentsWithStats(thin, connectivity=4)
    for i in range(1, n):
        if st[i, 4] > 60: back |= lab == i
    fg = ~back
    # grow the background up to the real edge (var made it a few px too small)
    for _ in range(3):
        ring = fg & (cv2.dilate(back.astype(np.uint8), np.ones((3, 3))) > 0)
        fg &= ~(ring & (d < thr))
        back = ~fg
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8), connectivity=8)
    big = 1 + np.argmax(st[1:, 4]); fg = lab == big
    a = cv2.GaussianBlur(fg.astype(np.float32), (0, 0), 1.0)
    return np.clip((a - .7) * 1.8 + .5, 0, 1)            # .7: the test above is about half a pixel too wide


def bbox(a, t=.5):
    ys, xs = np.where(a > t); return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
