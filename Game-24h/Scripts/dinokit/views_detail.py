"""Tileable close-up skin maps (2048): Source_Assets/dinos/<species>/views/detail/<name>_{C,N,H}.png + detail.json"""
import cv2, json, numpy as np
from pathlib import Path
import views_img as V, views_astra as A, views_maps as M
ROOT = Path(__file__).resolve().parents[2]
CORE, PAD, OUT = 1024, 115, 2048
P_C = ("A square seamless tileable game texture, delit albedo (base colour) scan of {text} The attached picture(s) show this animal's skin: same scale shapes, same colours. "
       "Camera exactly perpendicular to a flat unrolled piece of skin that covers {size} centimetres from edge to edge, completely flat, no body curvature, no perspective. Perfectly even shadowless light, no shading gradients, equal brightness from corner to corner, no vignette, "
       "same density and scale size everywhere, no single eye-catching feature, no borders, no text. Photorealistic, very sharp, natural irregular detail, not a repeated pattern.")
P_N = M.P_NORMAL.replace("{volume}", "This is a FLAT piece of skin: the average direction everywhere is straight to the camera, only the relief of scales, pits, cracks and wrinkles is encoded, very crisp.")


def seam_cut(I, axis):
    """Make the picture wrap along one axis: overlap the ends over 2*PAD px along the cheapest path."""
    I = I if axis == 1 else I.transpose(1, 0, 2); o = I.shape[1] - CORE
    L, R = I[:, :o].astype(np.float32), I[:, CORE:].astype(np.float32)      # L must continue R
    e = cv2.GaussianBlur(np.abs(L - R).sum(2), (0, 0), 1.5); c = e.copy(); H = len(e)
    for y in range(1, H):
        p = c[y - 1]; c[y] += np.minimum(np.minimum(np.r_[1e9, p[:-1]], p), np.r_[p[1:], 1e9])
    c[:, :8] += 1e8; c[:, -8:] += 1e8
    x = np.zeros(H, int); x[-1] = c[-1].argmin()
    for y in range(H - 2, -1, -1):
        a, b = max(0, x[y + 1] - 1), min(o, x[y + 1] + 2); x[y] = a + c[y, a:b].argmin()
    w = np.clip((np.arange(o)[None] - x[:, None]) / 6 + .5, 0, 1)[..., None]   # 0 = continue R (previous copy), 1 = L
    J = I[:, :CORE].astype(np.float32).copy(); J[:, :o] = R * (1 - w) + L * w
    return J if axis == 1 else J.transpose(1, 0, 2)


def pblur(x, s):
    p = min(int(3 * s), CORE - 1); y = np.pad(x, ((p, p), (p, p)) + ((0, 0),) * (x.ndim - 2), mode="wrap"); return cv2.GaussianBlur(y, (0, 0), s)[p:-p, p:-p]


def wrap_pad(J): return np.pad(J, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="wrap")


def unwrap(K):
    """1254 picture of a wrapped tile -> tile whose borders agree (blend with the padding)."""
    K = K.astype(np.float32); acc = np.zeros((CORE, CORE, 3), np.float32); ws = np.zeros((CORE, CORE, 1), np.float32); n = K.shape[0]
    r = np.minimum(np.arange(n), np.arange(n)[::-1]); w1 = np.clip((r - PAD + 24) / 48, 0, 1).astype(np.float32); w = (w1[:, None] * w1[None])[..., None]
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            y0, x0 = PAD + dy * CORE, PAD + dx * CORE; a, b = max(0, y0), min(n, y0 + CORE); c, d = max(0, x0), min(n, x0 + CORE)
            if a < b and c < d: acc[a - y0:b - y0, c - x0:d - x0] += K[a:b, c:d] * w[a:b, c:d]; ws[a - y0:b - y0, c - x0:d - x0] += w[a:b, c:d]
    return acc / np.maximum(ws, 1e-4)


def poisson_wrap(gx, gy):
    F = np.fft.rfft2(gx), np.fft.rfft2(gy); H, W = gx.shape; ky = np.fft.fftfreq(H)[:, None] * 2j * np.pi; kx = np.fft.rfftfreq(W)[None] * 2j * np.pi
    q = -(kx * kx + ky * ky).real; q[0, 0] = 1; h = (-(kx * F[0] + ky * F[1])) / q; h[0, 0] = 0; return np.fft.irfft2(h, (H, W)).astype(np.float32)


def detail(cfg, only, force):
    sp, R, O = cfg["species"], cfg["ref_dir"] + "/detail", cfg["out_dir"] + "/detail"; items = {k: v for k, v in cfg["detail_tiles"].items() if not only or k in only}
    A.run([{"out": f"{R}/{k}_src.png", "refs": [A.ref_path(cfg, r) for r in v["refs"]], "prompt": P_C.format(text=v["text"], size=v["size_cm"]), "force": force} for k, v in items.items()], f"{sp}_dt1_{'_'.join(only) or 'all'}")
    todo = []
    for k in items:
        if not (ROOT / f"{R}/{k}_src.png").exists(): continue
        I = cv2.resize(V.read(f"{R}/{k}_src.png"), (CORE + 2 * PAD,) * 2, interpolation=cv2.INTER_CUBIC).astype(np.float32)
        l = cv2.GaussianBlur(I, (0, 0), 110, borderType=cv2.BORDER_REFLECT); I = np.clip(I * (I.mean((0, 1)) / l) , 0, 255)
        J = seam_cut(seam_cut(I, 1), 0); np.save(ROOT / cfg["work"] / f"{k}_tile.npy", J.astype(np.float32)); V.write(f"{R}/{k}_in.png", wrap_pad(J).astype(np.uint8))
        todo.append({"out": f"{R}/{k}_normal.png", "refs": [f"{R}/{k}_in.png"], "prompt": P_N, "force": force})
    if cfg.get("detail_normal", "net") == "astra": A.run(todo, f"{sp}_dt2_{'_'.join(only) or 'all'}")
    else:
        import torch, views_net as N
        torch.set_num_threads(4); N.DEV = "cpu"; g = json.loads((ROOT / "Source_Assets/dinos/_net/skin_normal.json").read_text())["gain"]
    f = ROOT / O / "detail.json"; f.parent.mkdir(parents=True, exist_ok=True); D = json.loads(f.read_text()) if f.exists() else {}
    for k, v in items.items():
        if not (ROOT / f"{R}/{k}_in.png").exists(): continue
        J = np.load(ROOT / cfg["work"] / f"{k}_tile.npy")
        up = lambda x: cv2.resize(np.pad(x, ((8, 8), (8, 8)) + ((0, 0),) * (x.ndim - 2), mode="wrap"), None, fx=OUT / CORE, fy=OUT / CORE, interpolation=cv2.INTER_CUBIC)[16:-16, 16:-16]
        if cfg.get("detail_normal", "net") == "astra":
            nn = M.decode(unwrap(cv2.resize(V.read(f"{R}/{k}_normal.png"), (CORE + 2 * PAD,) * 2, interpolation=cv2.INTER_CUBIC))); s = nn[..., :2] / np.maximum(nn[..., 2:], .2)
        else:                                             # the network, at two scales, on the wrapped tile: borders agree by themselves
            I = wrap_pad(J).astype(np.uint8); q = lambda z: z[PAD:-PAD, PAD:-PAD]; s2 = cv2.resize(N.infer(cv2.resize(I, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)), (I.shape[1],) * 2, interpolation=cv2.INTER_LINEAR)
            s = (q(N.infer(I)) + pblur(q(s2), N.SIG)) * g
        s = s - pblur(s, 60); s = up(s) * v.get("gain", 1.)
        N = np.dstack([s, np.ones((OUT, OUT), np.float32)]); N /= np.linalg.norm(N, axis=2, keepdims=True); mpp = v["size_cm"] / 100 * CORE / (CORE + 2 * PAD) / OUT
        h = poisson_wrap(-s[..., 0], s[..., 1]) * mpp * 1000; lo, hi = np.percentile(h, [.2, 99.8])
        V.write(f"{O}/{k}_C.png", np.clip(up(J), 0, 255).astype(np.uint8)); V.write(f"{O}/{k}_N.png", M.encode(N)); V.write(f"{O}/{k}_H.png", (np.clip((h - lo) / (hi - lo), 0, 1) * 65535).astype(np.uint16))
        D[k] = {"size_m": round(mpp * OUT, 4), "height_range_mm": round(float(hi - lo), 2), "mean_rgb": [round(float(x)) for x in J.mean((0, 1))[::-1]], "use": v["use"]}
        print(k, D[k], "slope rms", round(float(np.sqrt((s ** 2).mean())), 3), flush=True)
    f.write_text(json.dumps(D, indent=1))
