"""Astra pictures (References/water) -> game textures (Source_Assets/water/T_*.png)."""
import numpy as np, cv2, os
from scipy import ndimage as nd
R, O = "References/water/", "Source_Assets/water/"; os.makedirs(O, exist_ok=True)
rd = lambda n: cv2.imread(R + n, cv2.IMREAD_COLOR).astype(np.float32) / 255

def tile(a, w=0.06):
    """cross fade the borders so that the picture repeats without a seam"""
    n, m = a.shape[:2]; k = int(n * w)
    for ax in (0, 1):
        a = np.moveaxis(a, ax, 0); L = a.shape[0]; t = np.linspace(0, 1, k)[:, None, None] if a.ndim == 3 else np.linspace(0, 1, k)[:, None]
        t = t * t * (3 - 2 * t); head, tail = a[:k].copy(), a[L - k:].copy(); b = a[: L - k].copy(); b[:k] = head * t + tail * (1 - t); a = np.moveaxis(b, 0, ax)
    return a
def seam(a): return [float(np.abs(a[0] - a[-1]).mean() / (np.abs(a[0] - a[1]).mean() + 1e-6)), float(np.abs(a[:, 0] - a[:, -1]).mean() / (np.abs(a[:, 0] - a[:, 1]).mean() + 1e-6))]
def sz(a, n): return cv2.resize(a, (n, n), interpolation=cv2.INTER_AREA if a.shape[0] > n else cv2.INTER_CUBIC)

w, l = rd("foam_white.png").mean(-1), rd("foam_lace.png").mean(-1); print("seams foam", seam(w), "lace", seam(l))
if max(seam(w)) > 1.8: w = tile(w)
if max(seam(l)) > 1.8: l = tile(l)
w, l = np.clip((sz(w, 1024) - 0.03) / 0.85, 0, 1), np.clip((sz(l, 1024) - 0.03) / 0.7, 0, 1)
cv2.imwrite(O + "T_WaterFoam_M.png", (np.dstack([np.zeros_like(w), l, w]) * 255).astype(np.uint8))      # r = white water, g = lace

i = rd("ice_plates.png"); print("seams ice", seam(i))
if max(seam(i)) > 1.8: i = tile(i)
i = sz(i, 2048); lum = i.mean(-1)
lead = nd.gaussian_filter(lum, 3, mode="wrap") < 0.2; lead = nd.binary_opening(lead, iterations=4)
pad = 512; big = np.pad(~lead, pad, mode="wrap"); d = nd.distance_transform_edt(big)[pad:-pad, pad:-pad] / 2048 * 6.3      # metres to open water
a = np.clip(d / 0.55, 0, 1) ** 0.7
print("ice leads", lead.mean())
cv2.imwrite(O + "T_WaterIce_C.png", (np.dstack([i, a]).clip(0, 1) * 255).astype(np.uint8))

for n, out in (("droplets", "T_WaterDrops_C"), ("splash_sheet", "T_WaterSpray_C")):
    if not os.path.exists(R + n + ".png"): print("missing", n); continue
    p = sz(rd(n + ".png"), 2048 if n == "splash_sheet" else 1024); lum = p.mean(-1)
    q = p.shape[0] // 4; f = np.ones(q); e = q // 14; f[:e] = np.linspace(0, 1, e); f[-e:] = np.linspace(1, 0, e); m = np.tile(np.outer(f, f), (4, 4))   # nothing may touch a cell border
    if n == "droplets":     # the drop body is clear: alpha = filled outline
        body = lum > 0.06; body = nd.binary_fill_holes(nd.binary_closing(body, iterations=3)); alpha = nd.gaussian_filter(body.astype(np.float32), 1.2)
        alpha *= 0.35 + 0.65 * np.clip(lum * 1.8, 0, 1)
    else: alpha = np.clip((lum - 0.03) * 1.25, 0, 1)
    print(n, "border max", [round(float(lum[k * q - 2:k * q + 2].max()), 2) for k in (1, 2, 3)])
    cv2.imwrite(O + out + ".png", (np.dstack([np.repeat(lum[..., None], 3, 2), alpha * m]).clip(0, 1) * 255).astype(np.uint8))
