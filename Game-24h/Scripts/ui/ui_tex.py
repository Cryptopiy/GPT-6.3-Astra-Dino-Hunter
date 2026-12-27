"""Pictures of the interface -> Source_Assets/ui/*.png (then Scripts/ue/ui_build.py imports them).   python Scripts/ui/ui_tex.py [marks title loading cover pages plates feet]"""
import sys, numpy as np
from pathlib import Path
from PIL import Image
from scipy import ndimage as nd
G = nd.gaussian_filter
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "Source_Assets/ui"; OUT.mkdir(parents=True, exist_ok=True)
SP = {"Triceratops": "triceratops", "Parasaurolophus": "parasaurolophus", "TRex": "tyrannosaurus", "Deinonychus": "deinonychus", "Pachycephalosaurus": "pachycephalosaurus", "Ankylosaurus": "ankylosaurus", "Gallimimus": "gallimimus"}
def rgb(p, size=None): im = Image.open(ROOT / p).convert("RGB"); im = im.resize(size, Image.LANCZOS) if size else im; return np.asarray(im, np.float32) / 255
def save(n, a): Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(OUT / f"{n}.png"); print(n, a.shape)
def ink(l, lo=.12, hi=.90): return np.clip((hi - l) / (hi - lo), 0, 1)         # black on white -> alpha
def white(a): return np.concatenate([np.ones(a.shape + (3,), np.float32), a[..., None]], -1)
def fit(a, pad): ys, xs = np.nonzero(a > .25); h, w = a.shape; y0, y1, x0, x1 = max(0, ys.min() - pad), min(h, ys.max() + pad + 1), max(0, xs.min() - pad), min(w, xs.max() + pad + 1); return a[y0:y1, x0:x1]
def up(a, k): return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((int(a.shape[1] * k), int(a.shape[0] * k)), Image.LANCZOS), np.float32) / 255

def marks():
    l = rgb("References/ui_art/ink_marks.png").mean(2); n = l.shape[0] / 4; names = [["Line1", "Line2", "Line3", "Line4"], ["Ring", "Tick", "Cross", "Dot"], ["Arrow", "Left", "Right", "Grass"], ["Star", "Round", "Blot", "Double"]]
    for r in range(4):
        for c in range(4): a = fit(ink(l[int(r * n):int((r + 1) * n), int(c * n):int((c + 1) * n)]), 4); save("T_Mark_" + names[r][c], white(np.clip(up(a, 2.0) * 1.05, 0, 1)))
def title():
    l = rgb("References/ui_art/title.png").mean(2); a = fit(ink(l, .10, .92), 10); save("T_UI_Title", white(up(a, min(2., 2048 / a.shape[1]))))
def loading(): save("T_UI_Loading", rgb("References/ui_art/loading.png", (2560, 1440)))
def cover():
    f = ROOT / "References/journal/leather_C.png"; W, H = 2200, 1380
    if f.exists(): t = rgb("References/journal/leather_C.png", (700, 700)); a = np.tile(t, (3, 4, 1))[:H, :W]
    else: r = np.random.default_rng(1); a = np.array([.23, .13, .08], np.float32) * (1 + .12 * np.clip(G(r.normal(size=(H, W)), 2) * 4 + G(r.normal(size=(H, W)), 14) * 16, -2, 2))[..., None]
    y, x = np.mgrid[0:H, 0:W].astype(np.float32); R = 34.; qx = np.abs(x - W / 2 + .5) - W / 2 + R; qy = np.abs(y - H / 2 + .5) - H / 2 + R; d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - R   # <0 inside
    edge = np.exp(-(-d) / 5); worn = np.clip(G(np.random.default_rng(3).normal(size=(H, W)), 9) * 14 + .4, 0, 1); a = a * (1 + 1.1 * edge * worn)[..., None] * (1 - .30 * np.exp(-((-d - 20) / 5) ** 2))[..., None]
    st = (np.abs(-d - 20) < 1.6) & ((((x + y) / 9).astype(int) % 2) == 0); a[st] = np.array([.42, .33, .22]) * .9; al = np.clip(.5 - d, 0, 1); save("T_UI_Cover", np.concatenate([a, al[..., None]], -1))
def pages():
    W, H = 1280, 1600; f = ROOT / "References/journal/paper_C.png"
    if f.exists(): t = np.asarray(Image.open(f).convert("RGB").rotate(90, expand=True), np.float32) / 255; h, w = t.shape[:2]; k = min(w, int(h * W / H)); t = t[:, (w - k) // 2:(w - k) // 2 + k]; L = np.asarray(Image.fromarray((t * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS), np.float32) / 255; R = L[::-1]
    else:
        r = np.random.default_rng(7); z = lambda s: G(r.normal(size=(H, W)), s) * s * 3.2
        def P(): return np.clip(np.array([.89, .82, .68], np.float32) * (1 + .010 * z(1) + .012 * z(5) + .022 * z(70))[..., None] * np.stack([np.ones((H, W)), 1 - .012 * np.abs(z(40)), 1 - .035 * np.abs(z(40))], -1), 0, 1)
        L, R = P(), P()
    y, x = np.mgrid[0:H, 0:W]
    for n, a, s in (("T_Page_L", L, 1), ("T_Page_R", R, -1)):   # edges handled by many fingers
        e = np.minimum(np.minimum(y, H - 1 - y), x if s > 0 else W - 1 - x); k = np.exp(-e / 26.); a = np.clip(a * np.array([.955, .95, .93]), 0, 1) * (1 - k[..., None] * np.array([.10, .16, .26])); save(n, a)

def layers(fin, out, thr=.19):
    """finished page + pencil page -> wash colour (ratio to paper), ink ratio, orders of appearing"""
    F = rgb(fin, (1536, 1024)); O = rgb(out, (1536, 1024)) if out and (ROOT / out).exists() else None; base = O if O is not None else F
    paper = np.stack([G(nd.percentile_filter(base[::4, ::4, c], 80, 21), 6) for c in range(3)], -1); paper = np.stack([nd.zoom(paper[..., c], 4, order=1) for c in range(3)], -1)[:1024, :1536]
    if O is None:   # paper from the corners only
        m = np.ones((1024, 1536), bool); m[90:-90, 90:-90] = False; paper = np.ones_like(F) * np.median(F[m], 0)
    rf = np.clip(F / np.maximum(paper, .05), 0, 1); lum = rf @ np.array([.35, .5, .15], np.float32); clos = nd.grey_closing(lum, size=(9, 9)); clos = np.maximum(G(clos, 1.5), lum); inkr = np.clip(lum / np.maximum(clos, .05), 0, 1); wash = np.clip(rf / np.maximum(inkr, .08)[..., None], 0, 1)
    dark = 1 - lum; body = G(dark, 5) > .05; body = nd.binary_opening(body, iterations=2); lab, n = nd.label(body)
    if n: k = np.argmax(nd.sum(body, lab, range(1, n + 1))) + 1; body = nd.binary_dilation(lab == k, iterations=10)
    soft = np.clip(G(body.astype(np.float32), 6) * 1.4, 0, 1); rf_ = lambda a: 1 - (1 - a) * (soft if a.ndim == 2 else soft[..., None]); wash, inkr = rf_(wash), rf_(inkr)
    y, x = np.mgrid[0:1024, 0:1536].astype(np.float32); r = np.random.default_rng(4); nz = lambda s, a: np.clip(G(r.normal(size=(1024, 1536)), s) * s * 3.5, -2, 2) * a; xs = np.nonzero(body)[1]; x0, x1 = (xs.min(), xs.max()) if len(xs) else (0, 1535)
    oi = np.clip((x - x0) / max(1, x1 - x0), 0, 1) * .72 + .16 + nz(26, .07) + nz(5, .03); ow = np.zeros_like(oi) + 9
    for i in range(9): cx = x0 + (x1 - x0) * (i + .5) / 9; ys = np.nonzero(body[:, int(cx)])[0]; cy = r.uniform(ys.min(), ys.max()) if len(ys) else 500; ow = np.minimum(ow, i * .085 + np.hypot((x - cx) * 1.15, y - cy) / 760)
    ow = ow / np.percentile(ow[body], 99.5) * .86 + nz(30, .035) + nz(7, .018); pencil = np.ones_like(lum)
    if O is not None: po = np.clip(O / np.maximum(paper, .05), 0, 1).mean(2); pencil = np.clip(po / np.maximum(G(nd.grey_closing(po, size=(9, 9)), 2), .1), 0, 1); pencil = 1 - np.clip((1 - pencil) * 1.5 - .02, 0, 1)
    else: pencil = sketch(lum, soft, thr)
    return np.concatenate([wash, inkr[..., None]], -1), np.stack([np.clip(oi, 0, 1), np.clip(ow, 0, 1), pencil], -1)
THR = {"triceratops": .27, "tyrannosaurus": .30, "ankylosaurus": .27, "pachycephalosaurus": .10}      # darkness that still belongs to the animal
def sketch(lum, soft, thr=.19):
    """light pencil drawing of the animal out of the finished page: outline without the shadow on the ground, main folds inside"""
    d = G(1 - lum, 1.5); m = np.pad(d > thr, 30); m = nd.binary_closing(m, nd.iterate_structure(nd.generate_binary_structure(2, 2), 10))[30:-30, 30:-30] & (d > .035); lab, n = nd.label(m); m = lab == np.argmax(nd.sum(m, lab, range(1, n + 1))) + 1; m = nd.binary_fill_holes(nd.binary_opening(m, iterations=1))
    # the shadow is a thin flat strip: columns of the mask lower than 13 px that touch the ground line do not belong to the animal
    k = nd.binary_opening(m, structure=np.ones((11, 1))); k = nd.binary_opening(k, structure=np.ones((3, 7))); lab, n = nd.label(k); k = lab == np.argmax(nd.sum(k, lab, range(1, n + 1))) + 1
    e = G(k.astype(np.float32), 1.6); g = np.hypot(nd.sobel(e, 0), nd.sobel(e, 1)); line = np.clip(g / 1.0 - .28, 0, 1)
    L = G(lum, 2.2); fold = np.clip((G(lum, 7) - L) * 9 - .30, 0, 1) * nd.binary_erosion(k, iterations=5)
    y, x = np.mgrid[0:lum.shape[0], 0:lum.shape[1]].astype(np.float32); r = np.random.default_rng(2); grain = np.clip(.72 + G(r.normal(size=lum.shape), .8) * .9, .25, 1); press = np.clip(.8 + G(r.normal(size=lum.shape), 22) * 14, .5, 1)
    return 1 - np.clip((line * .74 + fold * .34) * grain * press, 0, .8) * soft
def plates():
    for k, n in SP.items():
        f = f"References/journal/page_{n}.png"
        if not (ROOT / f).exists(): print("no", f); continue
        c, m = layers(f, f"References/journal/page_{n}_outline.png", THR.get(n, .19)); save(f"T_Plate_{k}_C", c); save(f"T_Plate_{k}_M", m)
def feet():
    a = rgb("References/ui_art/footprints.png"); h, w = a.shape[:2]; names = list(SP); d = 1 - a.min(2); lab, n = nd.label(nd.binary_dilation(d > .12, iterations=9)); ob = nd.find_objects(lab); sz = nd.sum(d > .12, lab, range(1, n + 1)); big = sorted(np.argsort(-np.array(sz))[:7], key=lambda i: ((ob[i][0].start + ob[i][0].stop) / 2 > h / 2, ob[i][1].start)); assert len(big) == 7
    for k, i in zip(names, big):
        y, x = ob[i]; m = nd.binary_dilation(lab == i + 1, iterations=4)[y, x]; c = a[y, x]; al = np.clip((1 - c.min(2)) * 1.06 - .03, 0, 1) * m; col = np.clip((c - (1 - al)[..., None]) / np.maximum(al, .04)[..., None], 0, 1); save(f"T_Foot_{k}", np.concatenate([col, al[..., None]], -1))
if __name__ == "__main__":
    for n in (sys.argv[1:] or ["marks", "title", "loading", "cover", "pages", "plates", "feet"]):
        try: globals()[n]()
        except FileNotFoundError as e: print("missing picture:", e.filename)
