"""The title DINO HUNTER in our own book face, large and small capitals, worn like letterpress on rough paper (References/ui/menu_reserve.png) -> Source_Assets/ui/T_UI_Title.png.  python Scripts/ui/title.py"""
import numpy as np, sys, os
from pathlib import Path
from PIL import Image
from scipy.ndimage import gaussian_filter as G, distance_transform_edt as edt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.dont_write_bytecode = True
import printfont as F
ROOT = Path(__file__).resolve().parents[2]
def glyph(ch, k, thin, thick):
    """alpha of a capital, k = size against the large ones; small capitals get the same colour through heavier strokes"""
    F.THIN, F.THICK = thin / k ** .55, thick / k ** .55; F.TH, F.HK = F.THIN * 1.15, F.THICK; s = F.I(); F.G[ch](s); a = np.asarray(s.im, np.float32) / 255; x = np.flatnonzero(a.max(0) > .3); base = int(F.PY * F.S)
    a = a[base - int(740 * F.S):base + int(40 * F.S), x[0] - 4:x[-1] + 5]; h, w = a.shape; im = Image.fromarray((a * 255).astype(np.uint8)).resize((max(1, int(w * k * 1.0)), int(h * k)), Image.LANCZOS); return np.asarray(im, np.float32) / 255, int(740 * F.S * k)
H = 1300; Y = 1160; cov = np.zeros((H, 9000), np.float32); x = 60; prev = None
SP = {("I", "N"): 6, ("N", "O"): -8, ("U", "N"): 0, ("N", "T"): -12, ("T", "E"): -14, ("H", "U"): 0}
for i, ch in enumerate("DINO HUNTER"):
    if ch == " ": x += 330; prev = None; continue
    k = 1.0 if i in (0, 5) else .80; a, b = glyph(ch, k, .085, .215); h, w = a.shape; x += SP.get((prev, ch), 0); y0 = Y - b
    cov[y0:y0 + h, x:x + w] = np.maximum(cov[y0:y0 + h, x:x + w], a); x += w + 62; prev = ch
cov = cov[:, :x + 10]; r = np.random.default_rng(12); n = lambda s: G(r.normal(size=cov.shape), s) * s * 3.5
inside = edt(cov > .5); edge = np.clip(1 - inside / 26, 0, 1)                      # the ink is thinner at the rim and has pin holes
grain = .55 * n(2.2) + .45 * n(7); wear = np.clip((grain + .55 * n(60) - 1.45 + edge * .55) * 2.2, 0, 1); a = G(cov, 1.6); a = np.clip((a + n(3) * .055 * (a > .05) * (a < .95) - .30) / .40, 0, 1) * (1 - .62 * wear)
ys, xs = np.nonzero(a > .2); a = a[ys.min() - 12:ys.max() + 13, xs.min() - 12:xs.max() + 13]; W = 2048; im = Image.fromarray((a * 255).astype(np.uint8)).resize((W, int(round(a.shape[0] * W / a.shape[1]))), Image.LANCZOS); a = np.asarray(im, np.float32) / 255
Image.fromarray(np.dstack([np.full(a.shape + (3,), 255, np.uint8), (a * 255 + .5).astype(np.uint8)])).save(ROOT / "Source_Assets/ui/T_UI_Title.png")
Image.fromarray(((np.array([.10, .13, .14]) * (1 - a[..., None]) + np.array([.93, .89, .80]) * a[..., None]) * 255).astype(np.uint8)).save(ROOT / "Work/ui/title_test.png"); print(a.shape)
