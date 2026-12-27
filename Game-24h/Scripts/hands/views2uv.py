"""Shared tools: Astra answers -> colour and relief gradients in the guide cameras -> sampled on surface points."""
import os, numpy as np, torch, cv2
from PIL import Image
import seams
DEV = seams.sdf.DEV; T = seams.T
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4); srgb = lambda x: np.where(x <= .0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)


def load(path, size=(1672, 941)):
    im = Image.open(path).convert("RGB"); return np.asarray(im if im.size == size else im.resize(size, Image.LANCZOS)).astype(np.float32) / 255


def mblur(a, m, s):
    m = m.astype(np.float32); w = cv2.GaussianBlur(m, (0, 0), s); b = cv2.GaussianBlur(a * (m[..., None] if a.ndim == 3 else m), (0, 0), s); return b / np.maximum(w[..., None] if a.ndim == 3 else w, 1e-4)


def view(name, npz, hp_mm=6.0, ref="References/hands/model_"):
    """dict: col (linear), low (blurred colour), g = slope residual in view axes (dh/dr, dh/du), conf, or None if Astra has not answered yet"""
    if not os.path.exists(ref + name + ".png"): return None
    d = np.load(npz); m = d["mask"]; px = float(d["px"]); N = d["N"]; C = lin(load(ref + name + ".png")); e = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    low = mblur(C, e, 14 / px * .5 / 2)                                    # ~3.5 mm
    r = dict(col=C, low=low, mask=e, px=px, g=None); f = ref + name + "_N.png"
    if os.path.exists(f):
        a = load(f) * 2 - 1; a /= np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-6); s = lambda n: np.stack([-n[..., 0], -n[..., 1]], -1) / np.maximum(n[..., 2:3], .28)
        g = np.clip(s(a) - s(N), -2.2, 2.2); g = g - mblur(g, e, hp_mm / px / 1.0); r["g"] = np.where(e[..., None], np.clip(g, -1.6, 1.6), 0).astype(np.float32)
    else:                                                                  # until the normal map arrives: light = high, dark = deep
        y = np.log(np.maximum(C.mean(-1), 1e-3)); h = (mblur(y, e, .45 / px) - mblur(y, e, 3.0 / px)) * .55; gx = np.zeros_like(h); gy = np.zeros_like(h); gx[:, 1:-1] = (h[:, 2:] - h[:, :-2]) / (2 * px); gy[1:-1] = -(h[2:] - h[:-2]) / (2 * px); g = np.stack([gx, gy], -1); e2 = cv2.erode(m.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0; r["g"] = np.where(e2[..., None], np.clip(g, -1.0, 1.0), 0).astype(np.float32)
    dist = cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 3) * px; r["edge"] = np.clip(dist / 3.0, 0, 1).astype(np.float32); return r


def sample(img, x, y):
    """bilinear sample of (H,W[,c]) numpy at pixel coordinates (torch)"""
    H, W = img.shape[:2]; t = T(img); t = t[None, None] if t.dim() == 2 else t.permute(2, 0, 1)[None]; g = torch.stack([(x + .5) / W * 2 - 1, (y + .5) / H * 2 - 1], -1)[None, None]
    o = torch.nn.functional.grid_sample(t, g, align_corners=False, padding_mode="border")[0, :, 0].T; return o[:, 0] if o.shape[1] == 1 else o


def dilate(img, mask, n=24):
    """push the borders of the uv islands outwards"""
    img = img.copy(); m = mask.copy(); idx = cv2.distanceTransformWithLabels((~m).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL); lab = idx[1]; ys, xs = np.nonzero(m); lut = np.zeros(lab.max() + 1, np.int64); lut[lab[ys, xs]] = ys * m.shape[1] + xs; k = lut[lab]; return img.reshape(-1, *img.shape[2:])[k.ravel()].reshape(img.shape)


def tile_detail(path, mm, pxmm, size, hp_mm=2.5):
    """tileable colour -> (ratio to its own blur, linear; luminance ratio) at texture density, repeated over size x size"""
    a = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255; n = int(round(mm * pxmm)); a = lin(cv2.resize(a, (n, n), interpolation=cv2.INTER_AREA if n < a.shape[0] else cv2.INTER_CUBIC)).astype(np.float32); p = 80; b = np.pad(a, ((p, p), (p, p), (0, 0)), mode="wrap")
    b = cv2.GaussianBlur(b, (0, 0), hp_mm * pxmm)[p:-p, p:-p]; r = a / np.maximum(b, 1e-3); k = size // n + 1; return np.tile(r, (k, k, 1))[:size, :size]
