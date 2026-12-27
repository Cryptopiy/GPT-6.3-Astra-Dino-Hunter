"""Orthographic frames: raw picture -> body frame, enlarged base pictures, views.json."""
import cv2, json, numpy as np
from pathlib import Path
import views_img as V, views_astra as A
ROOT = Path(__file__).resolve().parents[2]

# image right (+u), image down (+v), direction the camera looks; body frame X forward, Y left, Z up
AXES = {"side": ([-1, 0, 0], [0, 0, -1], [0, -1, 0]), "front": ([0, 1, 0], [0, 0, -1], [-1, 0, 0]),
        "back": ([0, -1, 0], [0, 0, -1], [1, 0, 0]), "top": ([-1, 0, 0], [0, 1, 0], [0, 0, -1]),
        "bottom": ([-1, 0, 0], [0, -1, 0], [0, 0, 1])}


def raw_frame(cfg, view):
    """px per metre (x, y) and pixel of the body origin in the raw picture."""
    f = cfg["frames"][view]; return f["src"], np.array(f["ppm"], float), np.array(f["origin"], float)


def canvas(cfg, view, P=None):
    f = cfg["frames"][view]; P = P or f.get("px_per_m", 640)
    u0, u1, v0, v1 = f["window"]       # metres: right-min, right-max, down-min, down-max relative to the origin
    return P, round((u1 - u0) * P), round((v1 - v0) * P), (-u0 * P, -v0 * P)


def to_canvas(cfg, view, im, P=None, interp=cv2.INTER_LANCZOS4, border=None):
    """Resample a picture that lies on the raw frame (any size: scaled with the raw picture) onto the output canvas."""
    src, ppm, org = raw_frame(cfg, view); P, W, H, o = canvas(cfg, view, P)
    raw_w = V.read(src).shape[1]; k = im.shape[1] / raw_w
    M = np.array([[ppm[0] * k / P, 0, (org[0] + .5) * k - .5 - (o[0] + .5) * ppm[0] * k / P + .5 * ppm[0] * k / P],
                  [0, ppm[1] * k / P, (org[1] + .5) * k - .5 - (o[1] + .5) * ppm[1] * k / P + .5 * ppm[1] * k / P]], np.float32)
    wv = cfg["frames"][view].get("warp_v")          # [[y in the picture, y where it belongs], ...]
    if wv:
        from scipy.interpolate import PchipInterpolator
        wv = np.array(wv, float); inv = PchipInterpolator(wv[:, 1], wv[:, 0]); h = im.shape[0]
        ys = np.clip(inv(np.arange(h) / k) * k, 0, h - 1).astype(np.float32)
        im = cv2.remap(im, np.tile(np.arange(im.shape[1], dtype=np.float32), (h, 1)), np.tile(ys[:, None], (1, im.shape[1])), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    kw = {} if border is None else {"borderMode": cv2.BORDER_CONSTANT, "borderValue": border}
    return cv2.warpAffine(im, M, (W, H), flags=interp | cv2.WARP_INVERSE_MAP, **({"borderMode": cv2.BORDER_REPLICATE} | kw))


def write_json(cfg, extra=None):
    """views.json: every file that exists now, with its frame."""
    out = ROOT / cfg["out_dir"]; J = {"species": cfg["species"], "length_m": cfg["length_m"],
        "body_frame": "metres, X forward, Y left, Z up, origin on the ground under the hip joints",
        "pixel_to_body": "p_body(in the picture plane) = axis_u*(px-origin_px[0])/px_per_m + axis_v*(py-origin_px[1])/px_per_m ; px,py = pixel centre coordinates (0 = centre of the first pixel)",
        "normal_to_body": "n_cam = rgb/255*2-1 (OpenGL: x right, y up, z to the camera); n_body = n.x*axis_u - n.y*axis_v - n.z*view_dir",
        "views": {}}
    for v in cfg["frames"]:
        base_view = v.split("_")[-1] if v.startswith("head_") else v
        u, w, d = AXES[base_view]
        P, W, H, o = canvas(cfg, v)
        e = {"size": [W, H], "px_per_m": P, "origin_px": [round(o[0], 2), round(o[1], 2)], "axis_u": u, "axis_v": w, "view_dir": d, "files": {}, "masks": {}}
        for p in sorted(out.glob(f"{v}.*.png")):
            k = p.name[len(v) + 1:-4]
            (e["masks"] if k.startswith("m_") else e["files"])[k[2:] if k.startswith("m_") else k] = p.name
        for k in ("note", "weight"):
            if k in cfg["frames"][v]: e[k] = cfg["frames"][v][k]
        if e["files"]: J["views"][v] = e
    if (ROOT / cfg["work"] / "measure.json").exists(): J["proportions"] = json.loads((ROOT / cfg["work"] / "measure.json").read_text())
    (out / "views.json").write_text(json.dumps(J, indent=1), encoding="utf-8")
    print("wrote", out / "views.json", list(J["views"]))


BG = (128, 128, 128)


def alpha_raw(cfg, view):
    """Mask of the raw picture (1x), with the parts that do not belong to the view cut away."""
    f = cfg["frames"][view]
    if f["src"].endswith(".color.png"): return V.read(f["src"].replace(".color.", ".mask."), 0).astype(np.float32) / 255      # a closer look at a finished view
    im = V.read(f["src"])
    x0, y0, x1, y1 = f.get("keep", [0, 0, im.shape[1], im.shape[0]])
    if "keep" not in f and "sheet" in f["src"]:
        x0 = round(f["origin"][0] + f["window"][0] * f["ppm"][0])
    sub = V.mask(im[y0:y1, x0:x1]); a = np.zeros(im.shape[:2], np.float32); a[y0:y1, x0:x1] = sub
    return a


def base(cfg, only, force):
    """<view>.raw.png: raw picture on the output canvas on flat grey; <view>.mask.png: alpha."""
    for v in cfg["frames"]:
        if only and v not in only: continue
        if not (ROOT / cfg["frames"][v]["src"]).exists(): print("missing", cfg["frames"][v]["src"]); continue
        im = V.read(cfg["frames"][v]["src"]).astype(np.float32); a = alpha_raw(cfg, v)
        # edge colours: spread the animal's colour outward so the outline has no grey fringe
        inner = cv2.erode((a > .98).astype(np.uint8), np.ones((3, 3))).astype(np.float32)
        col, w = im * inner[..., None], inner.copy(); fill = im.copy(); acc = inner[..., None].copy()
        for s in (1.5, 4, 12):
            g = cv2.GaussianBlur(col, (0, 0), s); n = cv2.GaussianBlur(w, (0, 0), s)[..., None]
            e = g / np.maximum(n, 1e-5); t = np.clip(n * 50, 0, 1) * (1 - acc); fill = np.where(acc > .5, fill, fill * (1 - t) + e * t); acc = np.maximum(acc, (n > .02) * 1.)
        A_ = np.clip(to_canvas(cfg, v, a, interp=cv2.INTER_CUBIC, border=0), 0, 1)
        A_ = np.clip((cv2.GaussianBlur(A_, (0, 0), 1.1 * canvas(cfg, v)[0] / 180 if canvas(cfg, v)[0] < 700 else 3) - .5) * 3 + .5, 0, 1)   # no pixel stairs
        C = np.clip(to_canvas(cfg, v, fill), 0, 255)
        out = C * A_[..., None] + np.array(BG, np.float32) * (1 - A_[..., None])
        V.write(f"{cfg['out_dir']}/{v}.raw.png", out.astype(np.uint8)); V.write(f"{cfg['out_dir']}/{v}.mask.png", (A_ * 255).astype(np.uint8))
        print(v, out.shape, V.bbox(A_))
    write_json(cfg)


def measure(cfg, only, force):
    """Do the views describe the same animal? Lengths, heights and widths at stations, in metres."""
    S = {}
    for v in cfg["frames"]:
        p = ROOT / cfg["out_dir"] / f"{v}.mask.png"
        if v.startswith("head_") or not p.exists(): continue
        m = V.read(p, 0) > 127; P, W, H, o = canvas(cfg, v); u, w, _ = AXES[v]; e = {}
        ax = "XYZ"; iu, iw = int(np.argmax(np.abs(u))), int(np.argmax(np.abs(w)))
        def ext(q, o0, s): i = np.where(q)[0]; a, b = s * (i[0] - .5 - o0) / P, s * (i[-1] + .5 - o0) / P; return [round(min(a, b), 3), round(max(a, b), 3)]
        e[ax[iu]] = ext(m.any(0), o[0], u[iu]); e[ax[iw]] = ext(m.any(1), o[1], w[iw])
        if iu == 0:
            e["stations_X"] = {str(x): ext(m[:, int(round(o[0] + x * u[0] * P))], o[1], w[iw]) for x in cfg.get("stations_x", [3.6, 3, 2.6, 2, 1.4, .8, 0, -.6, -1.2, -2, -2.8])}
        else:
            e["stations_Z"] = {str(z): ext(m[int(round(o[1] - z * P))], o[0], u[iu]) for z in cfg.get("stations_z", [3.3, 3, 2.6, 2.2, 1.8, 1.4, 1, .6, .2])}
        S[v] = e
    (ROOT / cfg["work"] / "measure.json").write_text(json.dumps(S)); write_json(cfg)
    for v, e in S.items(): print(v, e)
