"""High resolution by tiles: raw view -> enlarged base -> Astra redraws every tile with real detail -> align, match, blend."""
import cv2, numpy as np, json
from pathlib import Path
import views_img as V, views_astra as A
ROOT = Path(__file__).resolve().parents[2]
TW, TH = 1672, 941      # size of Astra's wide pictures
TS = 1254               # square


def grid(w, h, tw, th, ov):
    def ax(n, t):
        if n <= t: return [(n - t) // 2]
        k = int(np.ceil((n - ov) / (t - ov))); return [round(i * (n - t) / (k - 1)) for i in range(k)]
    return [(r, c, x, y) for r, y in enumerate(ax(h, th)) for c, x in enumerate(ax(w, tw))]


def best_grid(w, h, ov=140):
    a, b = grid(w, h, TW, TH, ov), grid(w, h, TS, TS, ov)
    return (a, TW, TH) if len(a) <= len(b) else (b, TS, TS)


def cut(im, x, y, tw, th):
    h, w = im.shape[:2]
    p = [max(0, -y), max(0, y + th - h), max(0, -x), max(0, x + tw - w)]
    if any(p): im = cv2.copyMakeBorder(im, *p, cv2.BORDER_REPLICATE); x += p[2]; y += p[0]
    return im[y:y + th, x:x + tw]


REFINE = ("Super-resolution restoration of the FIRST attached picture. It is a strongly enlarged, blurry crop of a photo of {what}. Return exactly the same crop, pixel aligned: same frame, same size, same position, orientation and outline of every large scale, wrinkle, fold, claw and colour patch; "
          "nothing moved, nothing added, no zoom, no restyling, same even shadowless light, same brightness, contrast and colours as the first picture. Only the missing fine detail is new: {detail} "
          "The SECOND attached picture is only an example of the real skin surface of the same animal seen from closer ({zoom}): use its fine scale texture, not its content or framing. "
          "Crisp like a sharp macro photograph taken with a 100 megapixel camera, natural and irregular, no plastic look, no painterly strokes, no repeated pattern. Where the picture shows plain grey background it stays plain flat grey. No text.")


def align(out, base, m=None, max_px=14, sig=18):
    """Warp 'out' so its coarse structure lies on 'base'. Returns warped picture and median/95% shift."""
    def g(im): return cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (0, 0), 2.2)
    a, b = g(base), g(out)
    cl = cv2.createCLAHE(3, (8, 8)); a, b = cl.apply(a), cl.apply(b)
    s = .5; a = cv2.resize(a, None, fx=s, fy=s, interpolation=cv2.INTER_AREA); b = cv2.resize(b, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); d.setFinestScale(1)
    f = d.calc(a, b, None)
    f = np.dstack([cv2.medianBlur(f[..., i], 5) for i in (0, 1)])
    w = np.full(a.shape, 1., np.float32) if m is None else cv2.resize(m.astype(np.float32), (a.shape[1], a.shape[0])) + 1e-4
    w = w * (np.linalg.norm(f, axis=2) < 2 * max_px * s) + 1e-5            # wild vectors do not count
    f = cv2.GaussianBlur(f * w[..., None], (0, 0), sig * s) / cv2.GaussianBlur(w, (0, 0), sig * s)[..., None] / s
    f = cv2.resize(f, (out.shape[1], out.shape[0])); l = np.linalg.norm(f, axis=2)
    f *= np.minimum(1, max_px / np.maximum(l, 1e-3))[..., None]; q = l if m is None else l[m > .5]
    yy, xx = np.mgrid[0:out.shape[0], 0:out.shape[1]].astype(np.float32)
    return cv2.remap(out, xx + f[..., 0], yy + f[..., 1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), f, (float(np.median(q)), float(np.percentile(q, 95)))


def match_low(out, base, a=None, sig=16):
    """Low frequencies (colour, brightness) from the base, inside the alpha only (no halo at the outline)."""
    o, b = out.astype(np.float32), base.astype(np.float32)
    w = np.ones(o.shape[:2], np.float32) if a is None else np.maximum(a.astype(np.float32), 1e-3)
    n = cv2.GaussianBlur(w, (0, 0), sig)[..., None]
    lo = cv2.GaussianBlur(o * w[..., None], (0, 0), sig) / n; lb = cv2.GaussianBlur(b * w[..., None], (0, 0), sig) / n
    return np.clip(o + (lb - lo), 0, 255)


def ncc(a, b, m=None):
    a = cv2.cvtColor(a.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32); b = cv2.cvtColor(b.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    f = lambda q: cv2.GaussianBlur(q, (0, 0), 3) - cv2.GaussianBlur(q, (0, 0), 20)
    a, b = f(a), f(b); m = np.ones(a.shape, bool) if m is None else m > .5
    a, b = a[m] - a[m].mean(), b[m] - b[m].mean(); return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9))


def seam_weights(tiles, W, H, tw, th, feather=26):
    """Every pixel belongs to the tile whose centre is relatively nearest; soft borders."""
    best = np.full((H, W), -1e9, np.float32); own = np.zeros((H, W), np.int16)
    yy, xx = np.mgrid[0:th, 0:tw].astype(np.float32)
    d = np.minimum(np.minimum(xx + 1, tw - xx) / tw * 1.0, np.minimum(yy + 1, th - yy) / th * 1.0) * min(tw, th)
    rng = np.random.default_rng(1)
    n = cv2.resize(rng.standard_normal((H // 40 + 2, W // 40 + 2)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC) * 30
    for i, (r, c, x, y) in enumerate(tiles):
        X0, Y0, X1, Y1 = max(0, x), max(0, y), min(W, x + tw), min(H, y + th)
        q = d[Y0 - y:Y1 - y, X0 - x:X1 - x] + n[Y0:Y1, X0:X1] * (1 if i % 2 else -1) * .5
        q = np.where(d[Y0 - y:Y1 - y, X0 - x:X1 - x] < feather, q - 1e4, q)
        s = q > best[Y0:Y1, X0:X1]; best[Y0:Y1, X0:X1][s] = q[s]; own[Y0:Y1, X0:X1][s] = i
    return [cv2.GaussianBlur((own == i).astype(np.float32), (0, 0), feather / 3) for i in range(len(tiles))]


def layout(cfg, view):
    """Tiles that cover the animal only. Decided once and kept in tiles/<view>/layout.json."""
    b = V.read(f"{cfg['out_dir']}/{view}.raw.png"); m = V.read(f"{cfg['out_dir']}/{view}.mask.png", 0).astype(np.float32) / 255
    f = ROOT / f"{cfg['ref_dir']}/tiles/{view}/layout.json"
    if f.exists():
        j = json.loads(f.read_text()); return b, m, [tuple(t) for t in j["tiles"]], j["tw"], j["th"]
    H, W = m.shape; sols = []
    for tw, th in ((TW, TH), (TS, TS)):
        g = []; ys = np.where((m > .5).any(1))[0]; y0, y1 = max(0, ys[0] - 24), min(H, ys[-1] + 24)
        for r, dy in enumerate(sorted({t[3] for t in grid(tw, y1 - y0, tw, th, 140)})):
            y = y0 + dy; band = np.where((m[max(0, y):max(0, y) + th] > .5).any(0))[0]
            x0, x1 = max(0, band[0] - 24), min(W, band[-1] + 24)
            for c, dx in enumerate(sorted({t[2] for t in grid(x1 - x0, th, tw, th, 140)})):
                if cut(m, x0 + dx, y, tw, th).mean() > .01: g.append((r, c, int(x0 + dx), int(y)))
        sols.append((len(g), g, tw, th))
    n, g, tw, th = min(sols, key=lambda q: q[0]); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps({"tw": tw, "th": th, "tiles": g}))
    return b, m, g, tw, th


def soften(cfg, v, b):
    """Blur the parts whose first picture has a wrong pattern (json tile_style.soft_parts, e.g. cells on the horns): Astra then invents the right one."""
    for part in cfg["tile_style"].get("soft_parts", []) if v.startswith("head_") else []:
        p = ROOT / cfg["out_dir"] / f"{v}.m_{part}.png"
        if not p.exists(): continue
        a = (V.read(p, 0).astype(np.float32) / 255); mm = V.read(f"{cfg['out_dir']}/{v}.mask.png", 0).astype(np.float32) / 255; w = cv2.erode(np.maximum(a, 1 - mm), np.ones((9, 9))) * (a > .02); s = cfg["tile_style"].get("soft_px", 14)
        q = cv2.GaussianBlur(b.astype(np.float32) * a[..., None], (0, 0), s) / np.maximum(cv2.GaussianBlur(a, (0, 0), s), 1e-3)[..., None]
        w = (cv2.GaussianBlur(np.maximum(w, 1 - mm), (0, 0), 3) * (mm > .02))[..., None] * np.clip(a * 20, 0, 1)[..., None]; b = np.clip(b * (1 - w) + (q * mm[..., None] + 128 * (1 - mm[..., None])) * w, 0, 255).astype(np.uint8)
    return b


def tiles(cfg, only, force):
    """Ask Astra for every tile, then build <view>.color.png"""
    jobs, views = [], [v for v in cfg["frames"] if (not only or v in only) and (ROOT / cfg["out_dir"] / f"{v}.raw.png").exists()]
    for v in views:
        b, m, g, tw, th = layout(cfg, v); b = soften(cfg, v, b)
        for r, c, x, y in g:
            i = f"{cfg['ref_dir']}/tiles/{v}/in_{r}{c}.png"; V.write(i, cut(b, x, y, tw, th))
            jobs.append({"out": f"{cfg['ref_dir']}/tiles/{v}/c_{r}{c}.png", "refs": [i, A.ref_path(cfg, cfg["tile_style"]["ref"])], "force": force,
                         "prompt": REFINE.format(what=cfg["what"] + " and the parts of its body", detail=cfg["tile_style"]["detail_head" if v.startswith("head_") else "detail"], zoom="at about the same enlargement" if v.startswith("head_") else cfg["tile_style"]["zoom"])})
    A.run(jobs, f"{cfg['species']}_tiles_{'_'.join(only) or 'all'}")
    for v in views:
        _, _, g, _, _ = layout(cfg, v)
        if any((ROOT / f"{cfg['ref_dir']}/tiles/{v}/c_{t[0]}{t[1]}.png").exists() for t in g): blend(cfg, v)


def blend(cfg, v, kind="c", out="color"):
    b, m, g, tw, th = layout(cfg, v); H, W = b.shape[:2]
    have = [t for t in g if (ROOT / f"{cfg['ref_dir']}/tiles/{v}/{kind}_{t[0]}{t[1]}.png").exists()]
    acc = b.astype(np.float32) * 1e-3; ws = np.full((H, W, 1), 1e-3, np.float32); rep = {}
    for (r, c, x, y), w in zip(have, seam_weights(have, W, H, tw, th)):
        o = V.read(f"{cfg['ref_dir']}/tiles/{v}/{kind}_{r}{c}.png"); o = cv2.resize(o, (tw, th), interpolation=cv2.INTER_CUBIC)
        bt, mt = cut(b, x, y, tw, th), cut(m, x, y, tw, th)
        o, f, sh = align(o, bt, mt); q = ncc(o, bt, mt); rep[f"{r}{c}"] = [round(s, 2) for s in sh] + [round(q, 3)]
        o = match_low(o, bt, mt)
        X0, Y0, X1, Y1 = max(0, x), max(0, y), min(W, x + tw), min(H, y + th); s = np.s_[Y0 - y:Y1 - y, X0 - x:X1 - x]
        ww = w[Y0:Y1, X0:X1, None]; acc[Y0:Y1, X0:X1] += o[s] * ww; ws[Y0:Y1, X0:X1] += ww
    C = acc / ws; C = C * m[..., None] + 128 * (1 - m[..., None])
    V.write(f"{cfg['out_dir']}/{v}.{out}.png", C.astype(np.uint8))
    print(f"{v}.{out}: {len(have)}/{len(g)} tiles; shift px median/95% and match per tile:", rep, flush=True)
    import views_frames; views_frames.write_json(cfg)


def backfill(cfg, only, force):
    """Put the better head_* pictures back into their body views (scaled down), so both show the same horns, eye and scales."""
    import views_maps as M, views_frames as F
    for h in cfg["frames"]:
        q = M.parent(cfg, h); hp = f"{cfg['out_dir']}/{h}.color.png"
        if not q or (only and h not in only) or not (ROOT / hp).exists(): continue
        C = V.read(hp); m = V.read(f"{cfg['out_dir']}/{h}.mask.png", 0); D = V.read(f"{cfg['out_dir']}/{q}.color.png"); P, W, H, o = F.canvas(cfg, h); p, w, hh, oo = F.canvas(cfg, q); k = p / P
        s = cv2.GaussianBlur(C, (0, 0), .35 / k) if k < .9 else C
        M_ = np.float32([[1 / k, 0, o[0] - oo[0] / k], [0, 1 / k, o[1] - oo[1] / k]])         # body canvas pixel -> head canvas pixel
        g = lambda z, b: cv2.warpAffine(z, M_, (w, hh), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT, borderValue=b)
        e = np.zeros((H, W), np.float32); e[60:-60, 60:-60] = 1; e = cv2.GaussianBlur(e, (0, 0), 20)
        # the canvas edge that lies on plain background needs no soft border
        a = np.clip(g(e, 0), 0, 1)[..., None]; mb = V.read(f"{cfg['out_dir']}/{q}.mask.png", 0).astype(np.float32)[..., None] / 255
        c = g(s, (128, 128, 128)).astype(np.float32); out = D * (1 - a) + c * a; out = out * mb + 128 * (1 - mb)
        d = np.abs(c - D)[(a[..., 0] > .99) & (mb[..., 0] > .99)].mean(); V.write(f"{cfg['out_dir']}/{q}.color.png", np.clip(out, 0, 255).astype(np.uint8)); print(f"{h} -> {q}: mean difference {d:.1f}/255", flush=True)
