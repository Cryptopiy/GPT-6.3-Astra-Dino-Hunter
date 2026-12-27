"""T_Grass_C/_A/_N: one 1024 x 2048 atlas for every grass, sedge and reed. 16 columns of 64 px, blade base at the bottom (v=0).
0-5 forest blades, 6-9 sedge blades, 10 stem (culm), 11 reed/rush stem, 12-13 spikelets green-purple (dry: gold), 14 brown sedge spikelet, 15 papery sheath
"""
import numpy as np, cv2
from scipy import ndimage as ndi
from cutout import Sheet, ROOT, OUT, read
W, H, C = 1024, 2048, 64

def guv(col):
    def f(u, v): return np.stack([(col * C + 5 + np.asarray(u) * (C - 10)) / W, .003 + .994 * np.clip(v, 0, 1)], -1)
    return f

def straighten(img, p):
    """blade piece -> C x H strip, base at the bottom row"""
    o = np.zeros((H, C, 3), np.float32); L, R = [], []
    ys = np.nonzero(p.mask.any(1))[0]
    for y in range(p.h):
        x = np.nonzero(p.mask[y])[0]
        L.append(x.min() if len(x) else np.nan); R.append(x.max() if len(x) else np.nan)
    L, R = np.array(L), np.array(R); g = ~np.isnan(L); L = np.interp(np.arange(p.h), np.nonzero(g)[0], L[g]); R = np.interp(np.arange(p.h), np.nonzero(g)[0], R[g])
    y = np.linspace(ys.min() + 3, ys.max() - 3, H); l = np.interp(y, np.arange(p.h), ndi.gaussian_filter1d(L, 2)); r = np.interp(y, np.arange(p.h), ndi.gaussian_filter1d(R, 2))
    w = np.maximum(r - l, 1); u = (np.arange(C) + .5) / C; X = l[:, None] + w[:, None] * (.22 + .56 * u[None]) + p.x0; Y = np.repeat(y[:, None], C, 1) + p.y0
    return cv2.remap(img.astype(np.float32), X.astype(np.float32), Y.astype(np.float32), cv2.INTER_LINEAR)

def veins(n, seed, k=11, mid=True):
    r = np.random.default_rng(seed); x = np.arange(C); f = ndi.gaussian_filter(r.normal(size=(H, C)), (120, .9)); f /= f.std()
    v = .5 * np.sin(x / C * np.pi * 2 * k)[None] + .5 * f
    m = np.exp(-((x - C / 2) / 2.6) ** 2)[None] if mid else 0
    return v, m

def build():
    gf = Sheet("gf", "References/foliage_sheets/grass_forest.png", min_area=300); se = Sheet("se", "References/foliage_sheets/sedge_reed.png", min_area=300)
    fb = sorted([p for p in gf.pieces if p.w < 90 and p.h > 150], key=lambda p: -p.h)[:6]
    x = sorted([p for p in se.pieces if p.h > 700 and p.w < 60], key=lambda p: p.cx); sb = x[:4]
    def dry(png, img):
        if (ROOT / png).exists(): return read(png)
        l = img.mean(2, keepdims=True); return np.clip(l / 105 * np.array([200, 166, 104]) * .92, 0, 255).astype(np.uint8)
    def cols(which):
        a = dry("References/plants/grass_forest_dry.png", gf.rgb) if which == "A" else gf.rgb
        b = dry("References/plants/sedge_reed_dry.png", se.rgb) if which == "A" else se.rgb
        a = gf.bleed(a, 1); b = se.bleed(b, 1); out = []; hh = []
        for i in range(16):
            r = np.random.default_rng(i)
            if i < 6: c = straighten(a, fb[i % len(fb)])
            elif i < 10: c = straighten(b, sb[(i - 6) % len(sb)])
            else:
                g = {10: (118, 146, 62), 11: (92, 128, 48), 12: (172, 156, 126), 13: (150, 156, 108), 14: (92, 58, 30), 15: (176, 168, 120)}; d = {10: (196, 164, 98), 11: (164, 128, 72), 12: (214, 184, 126), 13: (196, 158, 96), 14: (96, 62, 34), 15: (204, 180, 130)}
                c = np.ones((H, C, 3), np.float32) * np.array((d if which == "A" else g)[i], np.float32)
                big = ndi.gaussian_filter(r.normal(size=(H, C)), (30, 5)); c = c * (1 + .12 * big / big.std())[..., None]
                if i in (12, 13, 14):   # husks: dark base, pale papery edges, awn-like tip
                    y = np.linspace(1, 0, H)[:, None]; e = np.abs(np.arange(C) / C - .5)[None] * 2
                    c = c * (1 - .35 * np.exp(-y * 5) + .28 * e ** 2)[..., None]
                    if i == 12 and which != "A": c = c * (1 - .5 * (1 - e[..., None]) * np.array([.1, .35, .05]) * (1 - y[..., None]))
            v, m = veins(H, i, 9 if i < 10 else 7, i < 10); c = c * (1 + .075 * v + (.10 * m if i < 10 else 0))[..., None]
            sp = ndi.gaussian_filter(r.normal(size=(H, C)), (5, 1.6)); sp /= sp.std()
            c = np.where(sp[..., None] > (3.1 if which == "C" else 2.4), c * np.array([.8, .62, .5]), c)
            out.append(c); hh.append(v * .5 - 1.6 * m)
        return np.concatenate(out, 1), np.concatenate(hh, 1)
    thick = np.ones((H, W), np.float32); thick[:, 10 * C:12 * C] = 0; thick[:, 12 * C:15 * C] = .5
    for w in ("C", "A"):
        c, h = cols(w); cv2.imwrite(str(OUT / f"T_Grass_{w}.png"), np.clip(np.dstack([c[..., ::-1], thick * 255]), 0, 255).astype(np.uint8))
    nx = -np.gradient(ndi.gaussian_filter(h, (3, .7)), axis=1) * .5; n = np.dstack([nx, np.zeros_like(nx), np.ones_like(nx)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    cv2.imwrite(str(OUT / "T_Grass_N.png"), np.clip((n * .5 + .5) * 255 + .5, 0, 255).astype(np.uint8)[..., ::-1])

if __name__ == "__main__": build()
