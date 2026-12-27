"""Astra textures -> tileable game sets.  python Scripts/ground/textures.py [name ...]
In: References/textures/<n>.png + <n>_H.png (aligned height).  Out: Source_Assets/ground/tex/<n>_CH.png (RGB colour sRGB, A height), <n>_NRO.png (RG normal, OpenGL green up, B roughness, A occlusion),
<n>_H.png (16 bit height). QA sheet: Work/ground/qa/<n>.png (2x2 tiling | height | lit).
Table: size m, relief m (black to white of the height map), mean albedo (linear luminance), roughness, saturation, keep of low frequencies, height source blur."""
import os; os.environ.setdefault("OMP_NUM_THREADS", "4")
import sys, numpy as np, cv2; cv2.setNumThreads(4)
from pathlib import Path
R = Path(__file__).resolve().parents[2]; OUT = R / "Source_Assets/ground/tex"; QA = R / "Work/ground/qa"
TAB = {  # size, relief, albedo, rough, sat, lowkeep
 "forest_floor": (0.85, 0.017, .062, .88, .92, .45), "mud_wet": (0.72, 0.022, .070, .78, .95, .45), "moss_dense": (0.38, 0.013, .105, .92, .88, .5), "meadow_soil": (0.9, 0.018, .095, .90, .95, .5),
 "gravel_river": (1.05, 0.046, .26, .72, 1., .5), "riverbed": (1.65, 0.075, .17, .70, 1., .5), "rock_cliff": (6, 0.3, .23, .82, 1., .6), "lake_silt": (1, 0.016, .20, .85, 1., .4),
 "granite_lichen": (1.15, 0.014, .24, .80, 1., .45), "litter_aspen": (0.56, 0.013, .17, .72, .95, .5), "thatch_dry": (0.8, 0.017, .20, .86, .95, .5), "snow_fresh": (1.5, .03, .86, .62, .25, .6),
 "snow_crust": (1.5, .02, .74, .55, .55, .5), "wood_silver": (.6, .010, .30, .78, .9, .5), "wood_rotten": (.6, .040, .080, .86, .72, .5), "bark_douglasfir": (1.0, .055, .085, .88, 1., .5),
 "mountain_rock": (400., 45., .21, .88, .9, .7), "forest_top": (120., 9., .032, .95, .9, .7), "alpine_meadow": (100., 2., .095, .92, .9, .7)}
SIZE = {"moss_dense": 1024 * 2}
lin = lambda s: np.where(s <= .04045, s / 12.92, ((s + .055) / 1.055) ** 2.4)
srgb = lambda l: np.where(l <= .0031308, l * 12.92, 1.055 * np.maximum(l, 1e-9) ** (1 / 2.4) - .055)
lum = lambda c: c @ np.array([.2126, .7152, .0722], np.float32)
def wblur(a, s):
    if s > 12:                                    # broad blurs on a smaller copy
        f = int(s // 5); h, w = a.shape[:2]; t = 8 * max(1, round(w / f / 8)); q = cv2.resize(a, (t, t), interpolation=cv2.INTER_AREA); q = wblur(q, s * t / w)
        q = cv2.copyMakeBorder(q, 4, 4, 4, 4, cv2.BORDER_WRAP); k = w // 1; m = cv2.resize(q, None, fx=w / t, fy=h / t, interpolation=cv2.INTER_CUBIC); o = int(round(4 * w / t)); return m[o:o + h, o:o + w]
    p = int(min(max(s * 3, 4), min(a.shape[:2]) - 1)); b = cv2.copyMakeBorder(a, p, p, p, p, cv2.BORDER_WRAP); return cv2.GaussianBlur(b, (0, 0), s)[p:-p, p:-p]

def seam_wrap(A, b):
    """A (h,w,c): make the x borders join by a minimal error cut in an overlap of b pixels, result is b narrower"""
    L, Rr = A[:, :b], A[:, -b:]; e = ((L[..., :4] - Rr[..., :4]) ** 2).sum(-1); e = cv2.GaussianBlur(e, (0, 0), 1.2)
    # slight pull to the middle, closed path (starts and ends at the same place)
    x = np.linspace(-1, 1, b); e = e + e.mean() * .6 * x ** 4
    h = len(e); c = np.concatenate([e, e]); D = c.copy()
    for i in range(1, 2 * h):
        p = D[i - 1]; m = np.minimum(p, np.minimum(np.r_[9e9, p[:-1]], np.r_[p[1:], 9e9])); D[i] += m
    k = np.zeros(2 * h, int); k[-1] = D[-1].argmin()
    for i in range(2 * h - 2, -1, -1):
        j = k[i + 1]; r = np.arange(max(0, j - 1), min(b, j + 2)); k[i] = r[D[i, r].argmin()]
    k = np.r_[k[h:h + h // 2], k[h // 2:h]] if False else k[h // 2:h // 2 + h]; k = np.roll(k, h // 2)
    w = 1 / (1 + np.exp(np.clip(-(np.arange(b)[None] - k[:, None]) / 1.6, -30, 30)))      # 0 = take from the right end, 1 = from the left
    mid = L * w[..., None] + Rr * (1 - w[..., None])
    return np.concatenate([mid, A[:, b:-b]], 1)

def seam_err(A):
    """jump over the border relative to the usual jump between neighbouring pixels"""
    g = lum(A[..., :3]); dx = np.abs(g[:, 0] - g[:, -1]).mean() / np.abs(np.diff(g, axis=1)).mean(); dy = np.abs(g[0] - g[-1]).mean() / np.abs(np.diff(g, axis=0)).mean(); return dx, dy

def make(name):
    size, relief, alb, rough, sat, low = TAB[name]
    src = next((p for p in (R / f"References/textures/{name}.png", R / f"References/ground/{name}.png") if p.exists()), None)
    if src is None: print("no source", name); return
    C = cv2.imread(str(src))[..., ::-1].astype(np.float32) / 255; hp = src.with_name(name + "_H.png")
    if name == "bark_douglasfir" and not hp.exists(): hp = R / "References/trees/bark_douglasfir_H.png"
    if hp.exists():
        H = cv2.imread(str(hp), 0).astype(np.float32) / 255; H = cv2.resize(H, C.shape[1::-1], interpolation=cv2.INTER_AREA if H.shape[0] > C.shape[0] else cv2.INTER_CUBIC)
        gc = lambda a: cv2.GaussianBlur(np.abs(cv2.Sobel(a, 5, 1, 0)) + np.abs(cv2.Sobel(a, 5, 0, 1)), (0, 0), 2)
        sh, resp = cv2.phaseCorrelate(gc(lum(C)).astype(np.float64), gc(H).astype(np.float64)); note = f"H shift {sh[0]:.1f},{sh[1]:.1f}"
        if max(map(abs, sh)) < 12: H = cv2.warpAffine(H, np.float32([[1, 0, -sh[0]], [0, 1, -sh[1]]]), H.shape[::-1], borderMode=cv2.BORDER_WRAP)
        real = True
    else:
        g = lum(C); H = cv2.GaussianBlur(g, (0, 0), 3) * .6 + cv2.GaussianBlur(g, (0, 0), 12) * .4; note = "NO HEIGHT MAP (from brightness)"; real = False
    if name in ("snow_fresh",): H = cv2.GaussianBlur(lum(C), (0, 0), 6)
    e0 = seam_err(C); A = np.dstack([C, H]); b = int(A.shape[1] * .10)
    A = seam_wrap(A, b); A = seam_wrap(A.transpose(1, 0, 2), b).transpose(1, 0, 2); e1 = seam_err(A)
    n = SIZE.get(name, 2048); pad = 32; k = n / A.shape[0]
    A = cv2.copyMakeBorder(A, pad, pad, pad, pad, cv2.BORDER_WRAP); A = cv2.resize(A, None, fx=k, fy=k, interpolation=cv2.INTER_LANCZOS4); q = int(round(pad * k)); A = A[q:q + n, q:q + n]
    C, H = A[..., :3].clip(0, 1).astype(np.float32), A[..., 3].astype(np.float32); del A
    # colour: flatten broad brightness, physical level, crisp
    L = lin(C); g = lum(L); lo = wblur(g, n * .08); L = L * ((g.mean() / lo) ** (1 - low))[..., None]
    g = lum(L); L = L + (g - wblur(g, 1.6))[..., None] * (.7 if name != "forest_top" else .2); m = lum(L)[..., None]; L = m + (L - m) * sat
    L = np.clip(L, 0, None) * (alb / lum(L).mean()); hi = .92; L = np.where(L > .6, .6 + (hi - .6) * (1 - np.exp(-(L - .6) / (hi - .6))), L)
    L = np.maximum(L, .004)
    # height: no broad tilt, full range, fine detail from the photograph
    H = H - wblur(H, n * .16) * .85; a, z = np.percentile(H, [.3, 99.7]); H = ((H - a) / (z - a)).clip(0, 1); H = wblur(H, 1.3)
    g = lum(srgb(L)).astype(np.float32); fine = wblur(g, .8) - wblur(g, 5.); fine = np.clip(fine / (fine.std() * 3 + 1e-6), -1, 1)
    fk = {"snow_fresh": .01, "granite_lichen": .05, "gravel_river": .02, "riverbed": .015}.get(name, .035); H = (H + fk * fine).clip(0, 1)
    # normal from metres, occlusion from height
    px = size / n; H = H.astype(np.float32); L = L.astype(np.float32); Z = H * np.float32(relief)
    gx = (np.roll(Z, -1, 1) - np.roll(Z, 1, 1)) / (2 * px); gy = (np.roll(Z, 1, 0) - np.roll(Z, -1, 0)) / (2 * px); tl = np.degrees(np.arctan(np.sqrt(gx ** 2 + gy ** 2))).mean(); kk = min(1., 27. / tl); gx, gy = gx * kk, gy * kk; lim = 1.3; s = np.sqrt(gx ** 2 + gy ** 2); f = lim * np.tanh(s / lim) / np.maximum(s, 1e-6); gx, gy = gx * f, gy * f
    nz = 1 / np.sqrt(1 + gx ** 2 + gy ** 2); N = np.dstack([-gx * nz, -gy * nz, nz])
    ao = 1.
    for r, w in ((.004, .5), (.012, .7), (.035, .6)):
        d = (wblur(Z, r * n) - Z) / (r * size); ao = ao * (1 - np.clip(d * 1.5 * w, 0, .75))
    ao = np.clip(ao / np.percentile(ao, 92), .12, 1)
    ro = rough + .10 * (.5 - H) + .06 * fine
    if name == "mud_wet": ro = rough - .10 * (1 - H) + .08 * fine
    if name == "granite_lichen": ro = rough + .1 * np.clip(-fine, 0, 1)
    ro = np.clip(ro, .25, 1)
    OUT.mkdir(parents=True, exist_ok=True); QA.mkdir(parents=True, exist_ok=True); u8 = lambda a: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
    cs = srgb(L); cv2.imwrite(str(OUT / f"{name}_CH.png"), np.dstack([u8(cs[..., ::-1]), u8(H)])); cv2.imwrite(str(OUT / f"{name}_NRO.png"), np.dstack([u8(ro), u8(N[..., 1] * .5 + .5), u8(N[..., 0] * .5 + .5), u8(ao)]))
    cv2.imwrite(str(OUT / f"{name}_H.png"), (H * 65535).astype(np.uint16))
    l = np.array([-.55, .45, .70]); l /= np.linalg.norm(l); sh = np.clip(N @ l, 0, 1)[..., None] * 1.0 + .35 * ao[..., None]
    lit = srgb(np.clip(L * sh / .7 * (.18 / alb if alb < .5 else 1), 0, 1)); s2 = lambda a: cv2.resize(a, (700, 700), interpolation=cv2.INTER_AREA)
    t2 = np.tile(s2(cs.astype(np.float32)), (2, 2, 1)); t2 = cv2.resize(t2, (700, 700), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(QA / f"{name}.jpg"), u8(np.hstack([t2, np.repeat(s2(H.astype(np.float32))[..., None], 3, 2), s2(lit.astype(np.float32))]))[..., ::-1], [1, 90])
    print(f"{name}: {note}; seam before {e0[0]:.2f},{e0[1]:.2f} after {e1[0]:.2f},{e1[1]:.2f}; mean albedo {lum(L).mean():.3f}; normal tilt {np.degrees(np.arccos(N[...,2])).mean():.0f} deg; ao {ao.mean():.2f}", flush=True)

if __name__ == "__main__":
    for n in sys.argv[1:] or TAB: make(n)
