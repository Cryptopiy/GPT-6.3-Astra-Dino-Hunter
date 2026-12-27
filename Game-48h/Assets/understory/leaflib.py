"""Scans of leaves on grey -> separate pieces, one atlas (fresh, dry, normal+thickness+roughness) and cut-out meshes.

A piece keeps its photographic colour (cleaned of the grey rim) and a smooth outline. Piece space: x to the right, y up from the
bottom of the picture, both in pixels of the crop; `ppc` is pixels per centimetre at the intended real size.
"""
import json
import math
import pickle
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import Delaunay

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = ROOT / "Assets/build/understory"
ATLAS = 4096
GUT = 14


def lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def read(path):
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None:
        raise FileNotFoundError(path)
    return im[:, :, ::-1].astype(np.float32) / 255


def leaf_mask(rgb, thr=9.0):
    """Distance in Lab from the smooth grey background."""
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    h, w = lab.shape[:2]
    m = max(6, h // 90)
    ring = np.zeros((h, w), bool)
    ring[:m] = ring[-m:] = True
    ring[:, :m] = ring[:, -m:] = True
    med = np.median(lab[ring], axis=0)
    ok = np.linalg.norm(lab - med, axis=2) < 14
    # low order polynomial background: the grey is never perfectly flat
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    X = xx / w - 0.5
    Y = yy / h - 0.5
    B = np.stack([np.ones_like(X), X, Y, X * Y, X * X, Y * Y], -1)
    idx = np.flatnonzero(ok.ravel())[:: max(1, ok.sum() // 40000)]
    C, *_ = np.linalg.lstsq(B.reshape(-1, 6)[idx], lab.reshape(-1, 3)[idx], rcond=None)
    d = lab - (B @ C)
    dist = np.sqrt((0.6 * d[..., 0]) ** 2 + (1.5 * d[..., 1]) ** 2 + (1.5 * d[..., 2]) ** 2)
    return dist > thr, dist


class Piece:
    """rgb: (h,w,3) sRGB 0..1, mask: (h,w) bool, both already upright."""

    def __init__(self, name, rgb, mask, group=""):
        self.name, self.group = name, group
        self.rgb, self.mask = rgb, mask
        self.h, self.w = mask.shape
        self.box = None          # x, y in the atlas
        self.length_cm = 5.0
        self._m = {}

    # ---- geometry
    def smooth_mask(self, s=1.2):
        return ndi.gaussian_filter(self.mask.astype(np.float32), s)

    def outline(self, eps):
        """Largest outer contour, simplified; y up."""
        m = np.pad((self.smooth_mask() > 0.42).astype(np.uint8), 2)
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        c = max(cs, key=cv2.contourArea)
        p = cv2.approxPolyDP(c, eps, True)[:, 0].astype(np.float64) - 2
        p[:, 1] = self.h - 1 - p[:, 1]
        return p

    def midline(self, k):
        ys = np.linspace(0.03, 0.97, k) * (self.h - 1)
        xs = []
        for y in ys:
            r = int(round(self.h - 1 - y))
            row = np.flatnonzero(self.mask[max(0, r - 2):r + 3].any(0))
            xs.append((row.min() + row.max()) / 2 if len(row) else np.nan)
        xs = np.array(xs)
        ok = ~np.isnan(xs)
        xs = np.interp(ys, ys[ok], xs[ok])
        return np.stack([ndi.gaussian_filter1d(xs, 1.0, mode="nearest"), ys], -1)

    def cut(self, eps=6.0, mid=0, grid=0.0, outline=None):
        """Cut-out mesh. Returns points (px, y up) and triangles (counter-clockwise in x right, y up)."""
        key = (eps, mid, grid)
        if outline is None and key in self._m:
            return self._m[key]
        P = self.outline(eps) if outline is None else outline
        poly = P.copy()
        inner = []
        if mid:
            inner += list(self.midline(mid))
        if grid:
            yy = np.arange(grid * 0.5, self.h, grid * 0.87)
            for i, y in enumerate(yy):
                inner += [(x, y) for x in np.arange(grid * (0.25 + 0.5 * (i % 2)), self.w, grid)]
        cnt = poly.astype(np.float32).reshape(-1, 1, 2)
        keep = []
        near = (grid or self.w * 0.2) * 0.33
        for q in inner:
            if cv2.pointPolygonTest(cnt, (float(q[0]), float(q[1])), True) > near:
                keep.append(q)
        I = np.array(keep, np.float64).reshape(-1, 2)
        for _ in range(8):       # split outline edges that the Delaunay triangulation does not contain
            V = np.concatenate([poly, I])
            T = Delaunay(V + np.random.default_rng(1).normal(0, 1e-3, V.shape)).simplices
            E = {tuple(sorted(e)) for t in T for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))}
            n = len(poly)
            miss = [i for i in range(n) if tuple(sorted((i, (i + 1) % n))) not in E]
            if not miss:
                break
            out = []
            for i in range(n):
                out.append(poly[i])
                if i in miss:
                    out.append((poly[i] + poly[(i + 1) % n]) / 2)
            poly = np.array(out)
        cnt = poly.astype(np.float32).reshape(-1, 1, 2)
        c = V[T].mean(1)
        inside = np.array([cv2.pointPolygonTest(cnt, (float(x), float(y)), False) > 0 for x, y in c])
        T = T[inside]
        a = V[T]
        ar = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])
        T = T[np.abs(ar) > 0.5]
        ar = ar[np.abs(ar) > 0.5]
        T[ar < 0] = T[ar < 0][:, ::-1]
        used = np.unique(T)
        re = -np.ones(len(V), int)
        re[used] = np.arange(len(used))
        r = (V[used], re[T])
        if outline is None:
            self._m[key] = r
        return r

    def uv(self, P):
        """Piece pixels (y up) -> atlas UV (V down)."""
        x, y = self.box
        return np.stack([(x + P[:, 0] + 0.5) / ATLAS, (y + self.h - 1 - P[:, 1] + 0.5) / ATLAS], -1)


def split(path, thr=9.0, min_area=0.0008, close=0, region=None, rows=None):
    """Connected pieces of a scan sorted by rows then columns: list of (rgb, mask)."""
    rgb = read(path)
    if region:
        h, w = rgb.shape[:2]
        rgb = rgb[int(region[1] * h):int(region[3] * h), int(region[0] * w):int(region[2] * w)]
    m, _ = leaf_mask(rgb, thr)
    m = ndi.binary_opening(m, iterations=1)
    lab_m = ndi.binary_closing(np.pad(m, close + 1), iterations=close)[close + 1:-close - 1, close + 1:-close - 1] if close else m
    lab, n = ndi.label(lab_m, structure=np.ones((3, 3)))
    out = []
    A = m.size
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        mm = (lab[sl] == i) & m[sl]
        if mm.sum() < min_area * A:
            continue
        ys, xs = sl
        pad = 4
        y0, y1, x0, x1 = max(0, ys.start - pad), min(m.shape[0], ys.stop + pad), max(0, xs.start - pad), min(m.shape[1], xs.stop + pad)
        full = (lab[y0:y1, x0:x1] == i) & m[y0:y1, x0:x1]
        full = ndi.binary_fill_holes(full) if full.sum() > 0.35 * full.size else full
        out.append(dict(rgb=rgb[y0:y1, x0:x1], mask=full, cy=(y0 + y1) / 2, cx=(x0 + x1) / 2, h=y1 - y0))
    if not out:
        return []
    out.sort(key=lambda o: o["cy"])
    lines, cur = [], [out[0]]
    for o in out[1:]:
        if o["cy"] - np.mean([c["cy"] for c in cur]) < 0.45 * max(o["h"], np.mean([c["h"] for c in cur])):
            cur.append(o)
        else:
            lines.append(cur)
            cur = [o]
    lines.append(cur)
    return [[(o["rgb"], o["mask"]) for o in sorted(l, key=lambda o: o["cx"])] for l in lines]


def upright(rgb, mask, deg):
    """Rotates a piece by deg (counter-clockwise) and crops it."""
    h, w = mask.shape
    d = int(math.hypot(h, w)) + 8
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1)
    M[:, 2] += (d / 2 - w / 2, d / 2 - h / 2)
    r = cv2.warpAffine(rgb, M, (d, d), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    m = cv2.warpAffine(mask.astype(np.float32), M, (d, d)) > 0.5
    ys, xs = np.nonzero(m)
    s = np.s_[max(0, ys.min() - 4):ys.max() + 5, max(0, xs.min() - 4):xs.max() + 5]
    return np.clip(r[s], 0, 1), m[s]


def resize(rgb, mask, height):
    f = height / mask.shape[0]
    size = (max(4, int(round(mask.shape[1] * f))), int(round(height)))
    it = cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC
    return np.clip(cv2.resize(rgb, size, interpolation=it), 0, 1), cv2.resize(mask.astype(np.float32), size, interpolation=cv2.INTER_LINEAR) > 0.5


def bleed(rgb, mask, erode=2):
    """Colour of the leaf grows over the grey rim and the gutter."""
    core = ndi.binary_erosion(mask, iterations=erode) if erode else mask
    if core.sum() < 30:
        core = mask
    idx = ndi.distance_transform_edt(~core, return_distances=False, return_indices=True)
    out = rgb[idx[0], idx[1]]
    return out


def shades(rgb, mask, relief=1.0, rough=0.55, gloss_var=0.2):
    """Normal (DirectX, green down), thickness (1 thin and bright .. 0 thick veins) and roughness from the luminance of a flat scan."""
    L = cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2LAB)[..., 0] / 100
    f = bleed(L[..., None], mask, 2)[..., 0]
    low = cv2.GaussianBlur(f, (0, 0), 14)
    hi = cv2.GaussianBlur(f, (0, 0), 1.1) - low
    sd = max(1e-3, float(np.std(hi[mask])))
    H = np.clip(hi / sd, -2.5, 2.5)
    # pale veins of a leaf lie in grooves on the upper side
    Hs = -cv2.GaussianBlur(H, (0, 0), 1.0)
    gx = cv2.Sobel(Hs, cv2.CV_32F, 1, 0, ksize=3) / 8
    gy = cv2.Sobel(Hs, cv2.CV_32F, 0, 1, ksize=3) / 8
    n = np.stack([-gx * 1.1 * relief, -gy * 1.1 * relief, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    thick = np.clip(0.78 - 0.16 * H, 0.15, 1)
    r = np.clip(rough - gloss_var * 0.25 * H, 0.2, 0.95)
    return np.dstack([n[..., 0] * 0.5 + 0.5, n[..., 1] * 0.5 + 0.5, thick, r])


def recolor(rgb, mask, stops, spots=0.35, edge=0.5, contrast=1.0, seed=0):
    """Autumn or dead colour of the same piece: luminance is mapped on a list of sRGB colours, with spots and burnt edges."""
    rng = np.random.default_rng(seed)
    h, w = mask.shape
    L = cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2LAB)[..., 0]
    v = L[mask]
    lo, hi = np.percentile(v, [3, 97])
    t = np.clip((L - lo) / max(4.0, hi - lo), 0, 1)
    t = 0.5 + (t - 0.5) * contrast * 0.75

    def noise(sc):
        g = rng.random((max(2, int(h / sc) + 2), max(2, int(w / sc) + 2))).astype(np.float32)
        return cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)
    n = noise(max(18, h / 7)) * 0.6 + noise(max(8, h / 22)) * 0.4 - 0.5
    d = ndi.distance_transform_edt(mask)
    d = d / max(1.0, d.max())
    t = np.clip(t + n * 0.7 * spots * 2 - edge * 0.55 * np.exp(-d * 7), 0, 1)
    S = np.array(stops, np.float32)
    k = t * (len(S) - 1)
    i = np.clip(k.astype(int), 0, len(S) - 2)
    f = (k - i)[..., None]
    out = S[i] * (1 - f) + S[i + 1] * f
    sp = noise(max(4, h / 60)) * noise(max(9, h / 26))
    out = out * (1 - np.clip((sp - (0.62 - 0.12 * spots)) * 5, 0, 0.55)[..., None])
    # keep the fine photographic grain
    det = (L - cv2.GaussianBlur(L, (0, 0), 5)) / 100
    return np.clip(out * (1 + 1.6 * det[..., None]), 0, 1).astype(np.float32)


class Atlas:
    def __init__(self):
        self.p = {}

    def add(self, name, rgb, mask, height, cm, dry=None, relief=1.0, rough=0.55, gloss=0.2, gain=(1, 1, 1), sat=1.0, seed=0, erode=2):
        """cm: real length of the piece. dry: stops for recolor() or a ready picture. gain in sRGB space."""
        rgb, mask = resize(rgb, mask, height)
        rgb = bleed(rgb, mask, erode)
        g = rgb.mean(-1, keepdims=True)
        rgb = np.clip((g + (rgb - g) * sat) * np.array(gain, np.float32), 0, 1)
        q = Piece(name, rgb, mask)
        q.length_cm = cm
        q.ppc = height / cm
        q.nt = shades(rgb, mask, relief, rough, gloss)
        q.dry = rgb if dry is None else (recolor(rgb, mask, seed=seed + len(self.p), **dry) if isinstance(dry, dict) else dry)
        self.p[name] = q
        return q

    def group(self, prefix):
        return [q for n, q in self.p.items() if n.startswith(prefix)]

    def pack(self):
        """Skyline packing, tall pieces first."""
        step = 8
        sky = np.zeros(ATLAS // step, int)
        for q in sorted(self.p.values(), key=lambda q: (-q.h, q.name)):
            W, H = q.w + 2 * GUT, q.h + 2 * GUT
            k = -(-W // step)
            tops = np.lib.stride_tricks.sliding_window_view(sky, k).max(1)
            i = int(np.argmin(tops))
            y = int(tops[i])
            if y + H > ATLAS:
                raise RuntimeError(f"atlas is full at {q.name} ({W}x{H})")
            q.box = (i * step + GUT, y + GUT)
            sky[i:i + k] = y + H
        print(f"atlas: {len(self.p)} pieces, height used {sky.max()} of {ATLAS}")

    def write(self, out):
        self.pack()
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        g = GUT
        for n, bg, key in (("T_Under_C", (61, 87, 31), "rgb"), ("T_Under_D", (117, 84, 43), "dry"), ("T_Under_N", (128, 128, 178, 153), "nt")):
            A = np.empty((ATLAS, ATLAS, len(bg)), np.uint8)
            A[:] = bg
            for q in self.p.values():
                x, y = q.box
                e = np.pad(np.clip(getattr(q, key), 0, 1) * 255 + 0.5, ((g, g), (g, g), (0, 0)), mode="edge").astype(np.uint8)
                A[y - g:y + q.h + g, x - g:x + q.w + g] = e
            cv2.imwrite(str(out / f"{n}.png"), A[:, :, [2, 1, 0, 3][:len(bg)]], [cv2.IMWRITE_PNG_COMPRESSION, 3])
        json.dump({n: dict(box=q.box, w=q.w, h=q.h, cm=q.length_cm) for n, q in self.p.items()}, open(out / "atlas.json", "w"), indent=0)
        for q in self.p.values():
            q.rgb = q.dry = q.nt = None
        with open(out / "pieces.pkl", "wb") as f:
            pickle.dump(self.p, f)


def load_atlas():
    at = Atlas()
    with open(BUILD / "pieces.pkl", "rb") as f:
        at.p = pickle.load(f)
    return at
