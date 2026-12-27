"""Super sheets: a reference sheet enlarged K times, with the Astra enlargements (hires.py) registered into it by optical flow.
From it: mask, colour without baked light, height. All arrays are written to Assets/build/dinos/<species>/sheets/*.npy|png
    python Assets/dinokit/sheets.py triceratops [side front ...]
"""
import importlib
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cv2
import numpy as np

from dinokit import hires, sheet_mask

ROOT = Path(__file__).resolve().parents[2]
K = 4


def flow_to(ref, img):
    """dense flow f so that img(x + f(x)) looks like ref(x); both uint8 gray, same size"""
    c = cv2.createCLAHE(3.0, (8, 8))
    a, b = c.apply(ref), c.apply(img)
    d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    d.setVariationalRefinementAlpha(60.0)
    d.setFinestScale(1)
    f = d.calc(a, b, None)
    f = np.dstack([cv2.medianBlur(f[..., i].astype(np.float32), 5) for i in (0, 1)])
    return np.clip(cv2.GaussianBlur(f, (0, 0), 6), -16, 16)


def calm(hr, pore, share, lift, crisp):
    """Close-ups whose scales carry coarser pores than the others: fills the round dark dots up to `pore` pixels, keeps `1 - share` of them,
    lifts the brightness and gives the creases between the scales more contrast."""
    # a pore is dark in every direction, a crease only across: compare the two curvatures
    s = pore / 3.2
    g = cv2.GaussianBlur(cv2.cvtColor(hr, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), s)
    xx, yy, xy = (cv2.Sobel(g, cv2.CV_32F, a, b, ksize=3, scale=0.25 * s * s) for a, b in ((2, 0), (0, 2), (1, 1)))
    q = np.sqrt(((xx - yy) / 2) ** 2 + xy ** 2)
    small, large = (xx + yy) / 2 - q, (xx + yy) / 2 + q
    peak = (small > 2.2) & (small > 0.42 * large) & (small >= cv2.dilate(small, np.ones((5, 5), np.uint8)))
    m = cv2.dilate(peak.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (pore, pore)))
    clean = cv2.inpaint(hr, m, 3, cv2.INPAINT_TELEA)
    out = cv2.addWeighted(clean, share, hr, 1 - share, lift)
    return cv2.addWeighted(out, 1 + crisp, cv2.GaussianBlur(out, (0, 0), 14), -crisp, 0)


def build(species, sheet):
    bx, sp = hires.boxes(species)
    soften = getattr(importlib.import_module(f"dinos.{species}.refs"), "SOFT", {})
    ref = ROOT / "References" / "dinos" / species
    src = cv2.imread(str(ref / f"{sheet}.png"))
    h, w = src.shape[:2]
    out = cv2.resize(src, (w * K, h * K), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    acc = np.zeros((h * K, w * K), np.float32)
    # coarse crops first, fine ones on top
    todo = sorted([(b, k) for k, (s, b, *_) in bx.items() if s == f"{sheet}.png" and (ref / "hr" / f"{k}.png").exists()], key=lambda t: -(t[0][2] - t[0][0]))
    for b, k in todo:
        hr = cv2.imread(str(ref / "hr" / f"{k}.png"))
        soft = soften.get(k)
        if soft:
            hr = calm(hr, *soft)
        cw, ch = (b[2] - b[0]) * K, (b[3] - b[1]) * K
        # target patch from the original sheet
        M = np.float32([[1, 0, -b[0]], [0, 1, -b[1]]])
        base = cv2.warpAffine(src, M, (b[2] - b[0], b[3] - b[1]), borderMode=cv2.BORDER_REPLICATE)
        g = 1024
        gh = round(g * ch / cw)
        A = cv2.GaussianBlur(cv2.resize(cv2.cvtColor(base, cv2.COLOR_BGR2GRAY), (g, gh), interpolation=cv2.INTER_CUBIC), (0, 0), 1.2)
        B = cv2.GaussianBlur(cv2.resize(cv2.cvtColor(hr, cv2.COLOR_BGR2GRAY), (g, gh), interpolation=cv2.INTER_AREA), (0, 0), 1.2)
        f = flow_to(A, B)
        err0, err1 = np.abs(A.astype(float) - B).mean(), 0
        yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
        F = cv2.resize(f, (cw, ch), interpolation=cv2.INTER_LINEAR)
        sx, sy = hr.shape[1] / cw, hr.shape[0] / ch
        fx, fy = hr.shape[1] / g, hr.shape[0] / gh
        hrs = cv2.GaussianBlur(hr, (0, 0), 0.45 * max(1.0, sx)) if sx > 1.2 else hr
        mx, my = (xx + 0.5) * sx - 0.5 + F[..., 0] * fx, (yy + 0.5) * sy - 0.5 + F[..., 1] * fy
        W = cv2.remap(hrs, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        Bw = cv2.resize(cv2.cvtColor(np.clip(W, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY), (g, gh), interpolation=cv2.INTER_AREA)
        err1 = np.abs(A.astype(float) - cv2.GaussianBlur(Bw, (0, 0), 1.2)).mean()
        # the colours of the sheet win at low frequency
        up = cv2.resize(base, (cw, ch), interpolation=cv2.INTER_CUBIC).astype(np.float32)
        s = 14 * K
        lo = lambda x: cv2.resize(cv2.GaussianBlur(cv2.resize(x, (cw // 8, ch // 8), interpolation=cv2.INTER_AREA), (0, 0), s / 8), (cw, ch), interpolation=cv2.INTER_LINEAR)
        W *= np.clip((lo(up) + 3) / (lo(W) + 3), 0.6, 1.6)
        # feather
        e = 14 * K
        fe = np.minimum(np.minimum(xx, cw - 1 - xx), np.minimum(yy, ch - 1 - yy)) / e
        fe = np.clip(fe, 0, 1)
        fe = fe * fe * (3 - 2 * fe)
        X0, Y0 = b[0] * K, b[1] * K
        x0, y0, x1, y1 = max(X0, 0), max(Y0, 0), min(X0 + cw, w * K), min(Y0 + ch, h * K)
        c = (slice(y0 - Y0, y1 - Y0), slice(x0 - X0, x1 - X0))
        t = (slice(y0, y1), slice(x0, x1))
        a = fe[c][..., None]
        out[t] = out[t] * (1 - a) + W[c] * a
        acc[t] = np.maximum(acc[t], fe[c])
        print(f"  {k}: zoom {hr.shape[1] / (b[2] - b[0]):.1f}, difference {err0:.1f} -> {err1:.1f}, flow max {np.abs(f).max():.1f} px", flush=True)
    d = ROOT / "Assets" / "build" / "dinos" / species / "sheets"
    d.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(d / f"{sheet}_x{K}.png"), np.clip(out + 0.5, 0, 255).astype(np.uint8), [cv2.IMWRITE_PNG_COMPRESSION, 3])
    m = sheet_mask.mask(sheet_mask.load(ref / f"{sheet}.png"))
    m = cv2.resize(m.astype(np.float32), (w * K, h * K), interpolation=cv2.INTER_CUBIC) > 0.5
    cv2.imwrite(str(d / f"{sheet}_mask.png"), (m * 255).astype(np.uint8))
    cv2.imwrite(str(d / f"{sheet}_cover.png"), (acc * 255).astype(np.uint8))


if __name__ == "__main__":
    for s in sys.argv[2:] or ["side", "front", "back", "top"]:
        print(s, flush=True)
        build(sys.argv[1], s)
