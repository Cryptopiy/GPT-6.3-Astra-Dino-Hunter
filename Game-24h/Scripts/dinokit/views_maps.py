"""Conversions: normal (camera space, OpenGL), height (fine relief), albedo (delit)."""
import cv2, json, numpy as np
from pathlib import Path
import views_img as V, views_astra as A, views_tiles as T, views_frames as F
ROOT = Path(__file__).resolve().parents[2]

P_NORMAL = ("Convert the attached picture into its exact camera-space NORMAL MAP, as if exported from a 3D renderer. Same crop, same size, same silhouette, pixel-aligned with the input: every contour, fold, scale, wrinkle, crack and claw stays exactly in the same place. "
            "Standard OpenGL colour encoding: red = surface facing right, green = surface facing up, blue = surface facing the camera; surfaces facing the camera are RGB(128,128,255). {volume} "
            "Dark lines between scales are grooves, scales are raised domes, folds are raised rolls. Colour patches of the skin (orange, dark, pale) are only paint: they must NOT appear in the normal map. The plain grey background becomes flat RGB(128,128,255). No shading, no lighting, no texture colours, no text, only the normal map.")
VOL_WHOLE = "Encode the large rounded volumes of the body, the muscles, the skin folds and the individual scales; near the outline the surface turns away and faces fully sideways."
VOL_TILE = "This is an enlarged detail of a big animal: encode the folds, wrinkles, individual scales and their micro surface very crisply."
P_ALBEDO = ("Convert the attached picture into its exact delit ALBEDO (base colour) map, as if exported from a photogrammetry tool. Same crop, same size, pixel-aligned: every contour, fold, scale and colour patch stays exactly in the same place. "
            "Remove all light, shading, ambient occlusion and dark contact shadows: the inside of folds, the underside and the areas between the legs get the same brightness as the open skin next to them; grooves between scales are only slightly darker dirt colour. Keep the true pigment colours and their pattern, no loss of detail, no outlines. "
            "The plain background stays flat mid grey (128,128,128). No text.")


def fit_box(w, h):
    """Astra canvas with the nearest aspect and the placement of a w x h picture in it."""
    cw, ch = min(((1672, 941), (1254, 1254)), key=lambda q: abs(np.log(q[0] / q[1] / (w / h))))
    s = min(cw / w, ch / h); return cw, ch, s, (cw - w * s) / 2, (ch - h * s) / 2


def pack(im, bg):
    h, w = im.shape[:2]; cw, ch, s, ox, oy = fit_box(w, h)
    small = cv2.resize(im, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    o = np.full((ch, cw, 3), bg, np.uint8); x, y = round(ox), round(oy)
    o[y:y + small.shape[0], x:x + small.shape[1]] = small; return o


def unpack(im, w, h, interp=cv2.INTER_CUBIC):
    cw, ch, s, ox, oy = fit_box(w, h); im = cv2.resize(im, (cw, ch), interpolation=cv2.INTER_CUBIC)
    x, y = round(ox), round(oy); return cv2.resize(im[y:y + round(h * s), x:x + round(w * s)], (w, h), interpolation=interp)


def whole(cfg, only, force):
    """One normal map and one albedo of every whole view (they give the large volumes and the true colours)."""
    jobs = []
    for v in cfg["frames"]:
        p = f"{cfg['out_dir']}/{v}.raw.png"
        if (only and v not in only) or not (ROOT / p).exists() or parent(cfg, v): continue
        i = f"{cfg['ref_dir']}/whole/{v}_in.png"; V.write(i, pack(V.read(p), 128))
        jobs.append({"out": f"{cfg['ref_dir']}/whole/{v}_normal.png", "refs": [i], "prompt": P_NORMAL.format(volume=VOL_WHOLE), "force": force})
        jobs.append({"out": f"{cfg['ref_dir']}/whole/{v}_albedo.png", "refs": [i], "prompt": P_ALBEDO, "force": force})
    A.run(jobs, f"{cfg['species']}_whole_{'_'.join(only) or 'all'}")


def tile_normals(cfg, only, force):
    """Normal map of every finished colour tile (cut from the blended <view>.color.png, so neighbours agree)."""
    jobs = []
    for v in cfg["frames"]:
        p = f"{cfg['out_dir']}/{v}.color.png"
        if (only and v not in only) or not (ROOT / p).exists(): continue
        col = V.read(p); b, m, g, tw, th = T.layout(cfg, v)
        for r, c, x, y in g:
            i = f"{cfg['ref_dir']}/tiles/{v}/cc_{r}{c}.png"; V.write(i, T.cut(col, x, y, tw, th))
            jobs.append({"out": f"{cfg['ref_dir']}/tiles/{v}/n_{r}{c}.png", "refs": [i], "prompt": P_NORMAL.format(volume=VOL_TILE), "force": force})
    A.run(jobs, f"{cfg['species']}_tn_{'_'.join(only) or 'all'}")


# ------------------------------------------------------------------ normal maths
def decode(im):
    n = im[..., ::-1].astype(np.float32) / 127.5 - 1; n[..., 2] = np.maximum(n[..., 2], .02)
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def encode(n): return np.clip((n[..., ::-1] * .5 + .5) * 255 + .5, 0, 255).astype(np.uint8)


def wblur(x, m, s):
    if s <= 0: return x
    k = max(1, int(s / 5)); H, W = m.shape           # big blurs on a reduced picture
    q = lambda z: cv2.resize(z, (max(2, W // k), max(2, H // k)), interpolation=cv2.INTER_AREA) if k > 1 else z
    n = cv2.GaussianBlur(q(m), (0, 0), s / k); g = cv2.GaussianBlur(q(x * (m[..., None] if x.ndim == 3 else m)), (0, 0), s / k)
    g = g / np.maximum(n[..., None] if x.ndim == 3 else n, 1e-4)
    return cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR) if k > 1 else g


def edge_normals(m, w):
    """Outward direction and distance to the outline."""
    d = cv2.distanceTransform((m > .5).astype(np.uint8), cv2.DIST_L2, 5)
    s = cv2.GaussianBlur(d, (0, 0), max(1.5, w * .4)); gx = cv2.Sobel(s, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(s, cv2.CV_32F, 0, 1, ksize=3)
    l = np.maximum(np.hypot(gx, gy), 1e-5); return d, -gx / l, gy / l


def poisson(gx, gy, m, reg=1e-4):
    """Least squares height from gradients (FFT, mirrored borders). gy points down the rows."""
    import scipy.fft as sf
    H, W = gx.shape; gx = gx * m; gy = gy * m
    div = np.zeros((H, W), np.float32); div[:, 1:] += gx[:, 1:] - gx[:, :-1]; div[:, 0] += gx[:, 0]; div[1:] += gy[1:] - gy[:-1]; div[0] += gy[0]
    f = sf.dctn(div, type=2, norm="ortho", workers=6)
    wx = 2 * np.cos(np.pi * np.arange(W) / W) - 2; wy = 2 * np.cos(np.pi * np.arange(H) / H) - 2
    return sf.idctn(f / (wx[None] + wy[:, None] - reg), type=2, norm="ortho", workers=6).astype(np.float32)


def tilt_curve(n, m, w_min=12, w_max=140):
    """Strength of a normal map measured on tube-like parts (horns, legs, tail): on a round cross section of half width R the outward
    component at distance d from the outline is 1 - d/R. Returns measured -> true table for sin(tilt) and the raw statistics."""
    mm = (m > .5).astype(np.uint8); d = cv2.distanceTransform(mm, cv2.DIST_L2, 5)
    # local half width: value of the distance on the nearest ridge = maximum of d in a window, only where it is really a tube
    R = d.copy(); k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    for _ in range(int(w_max)): R = np.minimum(cv2.dilate(R, k), 1e9) * (mm > 0)
    _, ex, ey = edge_normals(m, 6); out = n[..., 0] * ex + n[..., 1] * ey
    tube = (mm > 0) & (R > w_min) & (R < w_max * .8)
    want = np.clip(1 - d / np.maximum(R, 1), 0, 1); rows = []
    for a in np.arange(.05, 1, .1):
        s = tube & (np.abs(want - a) < .05)
        if s.sum() > 200: rows.append((float(np.median(out[s])), float(a), int(s.sum())))
    return rows


def apply_curve(n, gain):
    """Scale the tilt: tan(tilt) * gain, keeps the direction."""
    q = n[..., :2] / np.maximum(n[..., 2:], .02) * gain; o = np.dstack([q, np.ones(q.shape[:2], np.float32)]); return o / np.linalg.norm(o, axis=2, keepdims=True)


def rnm(base, det):
    """Reoriented normal mapping: detail normal on top of the base normal."""
    t = base + np.array([0, 0, 1], np.float32); u = det * np.array([-1, -1, 1], np.float32)
    r = t * (np.sum(t * u, 2, keepdims=True) / np.maximum(t[..., 2:], 1e-3)) - u; return r / np.maximum(np.linalg.norm(r, axis=2, keepdims=True), 1e-6)


def fit_strength(n, m, px_per_m, tube_r=.45):
    """Affine correction of n.xy (2x2 gain + bias) so that round parts are really round: compares the smoothed normal map with the
    ideal normals of a round cross section near the outline. tube_r = largest half width (m) that counts as a tube."""
    k = max(1, round(px_per_m / 160)); H, W = m.shape; sz = (W // k, H // k)
    ns = cv2.resize(n, sz, interpolation=cv2.INTER_AREA); ms = cv2.resize(m, sz, interpolation=cv2.INTER_AREA); pp = px_per_m / k
    ns = wblur(ns, ms, .035 * pp); ns /= np.maximum(np.linalg.norm(ns, axis=2, keepdims=True), 1e-4)
    mm = (ms > .5).astype(np.uint8); d = cv2.distanceTransform(mm, cv2.DIST_L2, 5); R = d.copy(); el = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    for _ in range(int(tube_r * pp)): R = cv2.dilate(R, el) * (mm > 0)
    _, ex, ey = edge_normals(ms, .05 * pp); want = np.clip(1 - d / np.maximum(R, 1), 0, 1)
    s = (mm > 0) & (R > .04 * pp) & (R < tube_r * pp) & (d > .015 * pp) & (want > .1) & (want < .9)
    if s.sum() < 500: return np.eye(2), np.zeros(2), None
    # one gain for both axes + a constant bias per axis: unknowns (g, bx, by)
    a, b, one, nul = ns[..., 0][s], ns[..., 1][s], np.ones(s.sum()), np.zeros(s.sum())
    X = np.concatenate([np.stack([a, one, nul], 1), np.stack([b, nul, one], 1)]); Y = np.concatenate([(want * ex)[s], (want * ey)[s]])
    w = np.ones(len(X))
    for _ in range(6):                                    # robust: folds and overlaps are outliers
        C = np.linalg.lstsq(X * w[:, None], Y * w, rcond=None)[0]; e = np.abs(X @ C - Y); w = 1 / np.maximum(e, .08) ** .5
    r0 = float(np.sqrt(np.mean((X[:, 0] - Y) ** 2) * 2)); r1 = float(np.sqrt(np.mean((X @ C - Y) ** 2) * 2))
    return np.eye(2) * C[0], C[1:], (r0, r1, int(s.sum()))


def parent(cfg, v):
    """head_side looks closer at the finished side view: its large scale data come from there."""
    s = cfg["frames"][v]["src"]; return Path(s).name.split(".")[0] if s.endswith(".color.png") else None


def whole_picture(cfg, v, kind, W, H):
    """Astra's whole-view conversion on the canvas of view v."""
    q = parent(cfg, v)
    if not q: return unpack(V.read(f"{cfg['ref_dir']}/whole/{v}_{kind}.png"), W, H)
    _, w, h, _ = F.canvas(cfg, q); return np.clip(F.to_canvas(cfg, v, unpack(V.read(f"{cfg['ref_dir']}/whole/{q}_{kind}.png"), w, h), interp=cv2.INTER_CUBIC), 0, 255).astype(np.uint8)


def low_normals(cfg, v, m, P):
    """Whole-view Astra normal map -> calibrated large scale normals on the output canvas."""
    H, W = m.shape; q = parent(cfg, v)
    if q:
        pp, *_ = F.canvas(cfg, q); n, info = low_normals(cfg, q, V.read(f"{cfg['out_dir']}/{q}.mask.png", 0).astype(np.float32) / 255, pp)
        n = F.to_canvas(cfg, v, n, interp=cv2.INTER_LINEAR); return n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-4), info
 
    n = decode(whole_picture(cfg, v, "normal", W, H))
    A_, b, q = fit_strength(n, m, P); s = wblur(n, m, .03 * P)
    # keep the gain sane, use the diagonal only
    g = np.clip(np.diag(A_), .9, 1.6); xy = s[..., :2] * g + np.clip(b, -.2, .2)
    # the outline: surface turns away completely over the last centimetres
    d, ex, ey = edge_normals(m, .05 * P); lw = .06 * P; t = np.clip(1 - d / lw, 0, 1); want = 1 - d / lw * .45
    o = np.dstack([ex, ey]); cur = np.sum(xy * o, 2); need = np.where(t > 0, np.maximum(cur, cur + (want - cur) * t), cur)
    xy += o * (need - cur)[..., None]
    l = np.linalg.norm(xy, axis=2); xy *= np.minimum(1, .985 / np.maximum(l, 1e-4))[..., None]
    z = np.sqrt(np.maximum(1 - np.sum(xy ** 2, 2), 1e-4))
    info = {"gain": [round(float(x), 3) for x in g], "bias": [round(float(x), 3) for x in b], "rms_before_after": q and [round(q[0], 3), round(q[1], 3)]}
    return np.dstack([xy, z]).astype(np.float32), info


def maps(cfg, only, force):
    """Combine: <view>.normal.png, <view>.height.png (16 bit), <view>.albedo.png"""
    for v in cfg["frames"]:
        if only and v not in only: continue
        if not (ROOT / f"{cfg['ref_dir']}/whole/{parent(cfg, v) or v}_normal.png").exists() or not (ROOT / f"{cfg['out_dir']}/{v}.raw.png").exists(): print(v, "is not ready"); continue
        combine(cfg, v)
    F.write_json(cfg)


def detail_slopes(cfg, v, m, P, sig):
    """Fine relief slopes. With tiles: our network reads them from <view>.color.png (always aligned with the colour); without tiles: whole-view map."""
    H, W = m.shape; cp = f"{cfg['out_dir']}/{v}.color.png"; net = ROOT / "Source_Assets/dinos/_net/skin_normal.pt"
    if not (ROOT / cp).exists() or not net.exists():
        n = decode(whole_picture(cfg, v, "normal", W, H)); d = n[..., :2] / np.maximum(n[..., 2:], .15); return d - wblur(d, m, sig), "whole-view map"
    f = cfg["work"] + f"/{v}_net.npy"; js = json.loads(net.with_suffix(".json").read_text())
    if not (ROOT / f).exists() or (ROOT / f).stat().st_mtime < max((ROOT / cp).stat().st_mtime, net.stat().st_mtime):
        import torch, views_net                          # on the processor: ~1 min for 13 MP, no GPU slot needed
        torch.set_num_threads(4); views_net.DEV = "cpu"; col = V.read(cp); d = views_net.infer(col, m)
        if sig > 1.3 * views_net.SIG:                     # close views: the network also reads a half size picture for the coarser folds
            d2 = views_net.infer(cv2.resize(col, (W // 2, H // 2), interpolation=cv2.INTER_AREA), cv2.resize(m, (W // 2, H // 2), interpolation=cv2.INTER_AREA))
            d += wblur(cv2.resize(d2, (W, H), interpolation=cv2.INTER_LINEAR), m, views_net.SIG)
        np.save(ROOT / f, d.astype(np.float16))
    d = np.load(ROOT / f).astype(np.float32) * js["gain"]; d -= wblur(d, m, sig)
    return d, "network"


def combine(cfg, v):
    P, W, H, o = F.canvas(cfg, v); m = V.read(f"{cfg['out_dir']}/{v}.mask.png", 0).astype(np.float32) / 255
    base, info = low_normals(cfg, v, m, P); sig = .03 * P
    det, rep = detail_slopes(cfg, v, m, P, sig)
    det *= cfg.get("detail_gain", 1.0)
    l = np.linalg.norm(det, axis=2, keepdims=True); det *= np.tanh(l / 2.2) * 2.2 / np.maximum(l, 1e-4)
    # no detail on the last pixels of the outline
    d = cv2.distanceTransform((m > .5).astype(np.uint8), cv2.DIST_L2, 5); det *= np.clip(d / 6, 0, 1)[..., None]
    dn = np.dstack([det, np.ones((H, W), np.float32)]); dn /= np.linalg.norm(dn, axis=2, keepdims=True)
    N = rnm(base, dn); N[..., 2] = np.maximum(N[..., 2], .01); N /= np.linalg.norm(N, axis=2, keepdims=True)
    N = np.where(m[..., None] > .5, N, np.array([0, 0, 1], np.float32))
    V.write(f"{cfg['out_dir']}/{v}.normal.png", encode(N))
    # height in metres: slope = -n.xy/n.z ; image rows go down so dz/drow = +n.y/n.z
    h = poisson(-det[..., 0], det[..., 1], (m > .5).astype(np.float32)) / P
    h -= wblur(h, m, .06 * P); h *= m
    rng = .06; V.write(f"{cfg['out_dir']}/{v}.height.png", np.clip((h / rng + .5) * 65535, 0, 65535).astype(np.uint16))
    s = m > .9; print(v, "low", info, "| detail:", rep, "rms slope", round(float(np.sqrt((det[m > .9] ** 2).mean())), 3), "| height mm 5/50/95%:", np.round(np.percentile(h[s], [5, 50, 95]) * 1000, 2), "| mean n.xy", np.round(N[s].mean(0)[:2], 3), flush=True)
    a = ROOT / f"{cfg['ref_dir']}/whole/{parent(cfg, v) or v}_albedo.png"
    cp = f"{cfg['out_dir']}/{v}.color.png"; cp = cp if (ROOT / cp).exists() else f"{cfg['out_dir']}/{v}.raw.png"
    if a.exists(): albedo(cfg, v, V.read(cp), whole_picture(cfg, v, "albedo", W, H), h, m, P)


def lin(x): return (np.clip(x, 0, 255) / 255.) ** 2.2
def srgb(x): return np.clip(x, 0, 1) ** (1 / 2.2) * 255


def guided(I, p, w, r, eps):
    """Edge keeping smoothing of p (H,W,C) guided by I (H,W), only inside the weight w."""
    k = lambda x: cv2.blur(x, (2 * r + 1, 2 * r + 1)); n = np.maximum(k(w), 1e-3); q = lambda x: k(x * w) / n
    mi, vi = q(I), q(I * I) - q(I) ** 2; out = []
    for c in range(p.shape[2]):
        mp = q(p[..., c]); a = (q(I * p[..., c]) - mi * mp) / (vi + eps); b = mp - a * mi; out.append(q(a) * I + q(b))
    return np.dstack(out)


def albedo(cfg, v, col, aw, h, m, P):
    """Large scale: Astra's delit whole view (as a ratio, smoothed without crossing edges); detail: the tiles, with the groove shading reduced by the relief."""
    H, W = m.shape; w = m > .9; k = max(1, round(P / 160)); sz = (W // k, H // k); down = lambda x: cv2.resize(x, sz, interpolation=cv2.INTER_AREA)
    c = np.log(lin(col.astype(np.float32)) + .004); ms = down(m); fill = lambda x: np.where(ms[..., None] > .05, x, 0)
    cs, as_ = np.log(lin(down(col).astype(np.float32)) + .004), np.log(lin(down(aw).astype(np.float32)) + .004); wt = (ms > .95).astype(np.float32)
    ratio = guided(cs.mean(2), as_ - cs, wt, max(4, round(.05 * P / k)), .015)
    cast = (cs + ratio)[wt > 0].mean(0) - cs[wt > 0].mean(0); ratio -= (cast - cast.mean()); ratio *= cfg.get("delit_amount", .8)          # white light: the average hue stays that of the picture
    c += cv2.resize(ratio.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    hs = h * 1000; x = np.clip(hs - wblur(hs, m, .02 * P), -4, 4); lum = c.mean(2); lum -= wblur(lum, m, .02 * P)
    kk = float((x[w] * lum[w]).sum() / (x[w] ** 2).sum()); r = float(np.corrcoef(x[w], lum[w])[0, 1])
    c -= (kk * x * cfg.get("delight", .6))[..., None]
    out = srgb(np.exp(c) - .004) * m[..., None] + 128 * (1 - m[..., None])
    V.write(f"{cfg['out_dir']}/{v}.albedo.png", out.astype(np.uint8)); print(f"{v} albedo: groove shading {kk:.3f} per mm (correlation {r:.2f}), mean sRGB {out[w].mean(0)[::-1].round()} (picture {col[w].mean(0)[::-1].round()})", flush=True)


def albedo_only(cfg, only, force):
    for v in cfg["frames"]:
        hp = f"{cfg['out_dir']}/{v}.height.png"; a = f"{cfg['ref_dir']}/whole/{parent(cfg, v) or v}_albedo.png"
        if (only and v not in only) or not (ROOT / hp).exists() or not (ROOT / a).exists(): continue
        P, W, H, o = F.canvas(cfg, v); m = V.read(f"{cfg['out_dir']}/{v}.mask.png", 0).astype(np.float32) / 255
        cp = f"{cfg['out_dir']}/{v}.color.png"; cp = cp if (ROOT / cp).exists() else f"{cfg['out_dir']}/{v}.raw.png"
        h = (cv2.imdecode(np.fromfile(str(ROOT / hp), np.uint8), -1).astype(np.float32) / 65535 - .5) * .06
        albedo(cfg, v, V.read(cp), whole_picture(cfg, v, "albedo", W, H), h, m, P)
