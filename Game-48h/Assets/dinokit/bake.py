"""Stages `fine` (dense mesh with UV) and `bake` (colour, height, normal, masks) of build.py."""
import importlib
import json
from pathlib import Path

import cv2
import numpy as np

from . import look, native, prep, register, sheet_mask, sheets, uv
from . import mesh as M


ROOT_KIT = Path(__file__).resolve().parent


def fresh(p, *deps):
    return p.exists() and all(p.stat().st_mtime > d.stat().st_mtime for d in deps if d.exists())


def sub_corner(a, times):
    for _ in range(times):
        x, y, z = a[:, 0], a[:, 1], a[:, 2]
        xy, yz, zx = (x + y) / 2, (y + z) / 2, (z + x) / 2
        a = np.concatenate([np.stack(q, 1) for q in ((x, xy, zx), (y, yz, xy), (z, zx, yz), (xy, yz, zx))])
    return a


def fine(j, times=2):
    from . import sdf
    d = np.load(j.work / "uv.npz")
    v, t = M.subdivide(d["v"], d["t"], times=times)
    v = sdf.project(j.tr, v, 3)
    n = M.vertex_normals(v, t)
    F = j.parts.fields(j.tr, v)
    reg = j.parts.regions(j.tr, v, n, F)
    rp = 4 ** times
    if hasattr(j.parts, "marks"):
        np.savez(j.work / "marks.npz", **j.parts.marks(F, reg))
    np.savez(j.work / "fine.npz", v=v, t=t, n=n, uv=sub_corner(d["uv"], times).astype(np.float32), chart=np.tile(d["chart"], rp), sets=np.tile(d["sets"], rp), region=reg, names=d["names"])
    print("fine", M.check(v, t))


def sample(img, q, border=cv2.BORDER_REPLICATE, mode=cv2.INTER_LINEAR):
    """img at pixel positions q (N,2) given in pixel-edge coordinates"""
    k = 8192
    n = len(q)
    pad = (-n) % k
    x = np.pad(q[:, 0].astype(np.float32) - 0.5, (0, pad)).reshape(-1, k)
    y = np.pad(q[:, 1].astype(np.float32) - 0.5, (0, pad)).reshape(-1, k)
    o = [cv2.remap(img, x[i:i + 8192], y[i:i + 8192], mode, borderMode=border) for i in range(0, len(x), 8192)]
    o = np.concatenate(o)
    return o.reshape(-1, *o.shape[2:])[:n]


class Sheet:
    """picture, mask and maps of one sheet, cropped to the animal"""
    pool = {}

    def __new__(cls, j, sh, scale, unit):
        key = (j.species, sh)
        if key not in cls.pool:
            o = super().__new__(cls)
            o.load(j, sh, scale, unit)
            cls.pool[key] = o
        return cls.pool[key]

    PARTS = ("img", "h1", "h2", "pig", "low", "mask", "dt")

    def load(self, j, sh, scale, unit):
        """the maps are kept on disk and mapped into memory: they cost no commit memory"""
        S = j.out / "sheets"
        ref = sheets.ROOT / "References" / "dinos" / j.species / f"{sh}.png"
        big = S / f"{sh}_x{sheets.K}.png"
        cache = S / "maps" / sh
        meta = cache / "meta.json"
        inputs = (ref, big, ROOT_KIT / "prep.py", ROOT_KIT.parent / "dinos" / j.species / "refs.py")
        newest = max(f.stat().st_mtime for f in inputs if f.exists())
        if not meta.exists() or meta.stat().st_mtime < newest or any(not (cache / f"{k}.npy").exists() for k in self.PARTS):
            self.make(ref, big, scale, unit, getattr(importlib.import_module(f"dinos.{j.species}.refs"), "ERASE", {}).get(sh, ()))
            cache.mkdir(parents=True, exist_ok=True)
            for k in self.PARTS:
                np.save(cache / f"{k}.npy", getattr(self, k))
            meta.write_text(json.dumps({"K": self.K, "off": [int(x) for x in self.off], "size": [int(x) for x in self.size]}))
            print(f"  maps of {sh} written", flush=True)
        q = json.loads(meta.read_text())
        self.K, self.off, self.size = q["K"], np.array(q["off"]), tuple(q["size"])
        for k in self.PARTS:
            setattr(self, k, np.asarray(np.load(cache / f"{k}.npy", mmap_mode="r")))

    def make(self, ref, big, scale, unit, erase):
        self.K = sheets.K if big.exists() else 1
        g = sheet_mask.load(ref)
        if g[5, 5].std() < 0.02 and np.abs(g[-6:] - g[5, 5]).max() < 0.2:
            m1 = sheet_mask.mask(g)
        else:                           # the animal is cut by the lower border
            m1 = np.abs(g - g[5, 5]).max(-1) > 0.05
            m1 = cv2.morphologyEx(m1.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)) > 0
        ys, xs = np.where(m1)
        x0, y0, x1, y1 = max(xs.min() - 24, 0), max(ys.min() - 24, 0), min(xs.max() + 24, m1.shape[1]), min(ys.max() + 24, m1.shape[0])
        img = cv2.imread(str(big if self.K > 1 else ref))[y0 * self.K:y1 * self.K, x0 * self.K:x1 * self.K].copy()
        c = m1[y0:y1, x0:x1]
        mk = cv2.resize(c.astype(np.float32), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR) > 0.5
        for ex, ey, ea, eb in erase:
            c0 = ((ex - x0) * self.K, (ey - y0) * self.K)
            e = np.zeros(img.shape[:2], np.uint8)
            cv2.ellipse(e, (int(c0[0]), int(c0[1])), (int(ea * self.K), int(eb * self.K)), 0, 0, 360, 1, -1)
            r = int(3 * max(ea, eb) * self.K)
            w = (slice(max(int(c0[1]) - r, 0), int(c0[1]) + r), slice(max(int(c0[0]) - r, 0), int(c0[0]) + r))
            img[w] = cv2.inpaint(img[w].copy(), e[w], 5, cv2.INPAINT_TELEA)
        # the grey behind the animal is replaced by its own colours, so that a small misfit never shows background
        core = cv2.erode(mk.astype(np.uint8), np.ones((int(3.5 * self.K) | 1,) * 2, np.uint8))
        soft = cv2.GaussianBlur(core.astype(np.float32), (0, 0), 0.7 * self.K)[..., None]
        q = 4
        sm = cv2.resize(img, (img.shape[1] // q, img.shape[0] // q), interpolation=cv2.INTER_AREA).astype(np.float32)
        cm = (cv2.resize(core.astype(np.float32), (sm.shape[1], sm.shape[0]), interpolation=cv2.INTER_AREA) > 0.99).astype(np.float32)
        fill = cv2.resize(push_pull(sm, cm), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR)
        img = (img * soft + fill * (1 - soft) + 0.5).astype(np.uint8)
        del fill, soft, sm
        self.h1, self.h2, self.low, self.pig = prep.maps(img, mk, scale / self.K / unit)      # in units of the adult
        for a in ("h1", "h2"):
            setattr(self, a, np.clip(getattr(self, a) * 2e6, -32000, 32000).astype(np.int16))      # half micrometres
        self.pig = (self.pig * 255).astype(np.uint8)
        self.img, self.mask, self.off, self.size = img, m1, np.array([x0, y0]), c.shape[::-1]
        self.dt = cv2.distanceTransform(m1.astype(np.uint8), cv2.DIST_L2, 5)


def maps(j, only=None):
    """stage `maps`: one sheet after the other, so that bake itself stays small"""
    refs = importlib.import_module(f"dinos.{j.species}.refs")
    S = {k: d for k, d in refs.SOURCES().items()}
    if j.var:
        S = {"side": j.var["side"]}
    for d in S.values():
        Sheet(j, d["sheet"], d["scale"], j.var["unit"] if j.var else 1.0)
        Sheet.pool.clear()


class Source:
    def __init__(self, j, name, d, v, t):
        self.name, self.d, self.s = name, d, Sheet(j, d["sheet"], d["scale"], d.get("unit", 1.0))
        self.cam = look.camera(d["cam"])
        cache = j.work / f"warp_{name}.npz"
        deps = [j.adult / "fine.npz", ROOT_KIT / "register.py", ROOT_KIT.parent / "dinos" / j.species / "refs.py"]
        if j.var and name == "side":
            deps.extend([ROOT_KIT / "warp.py", ROOT_KIT.parent / "dinos" / j.species / "variants.py"])
        if fresh(cache, *deps):
            q = np.load(cache)
            self.warp = register.Warp.restore(q["f"], q["o"], int(q["step"]))
            self.near = q["near"]
            return
        self.warp, _ = register.fit(v, t, d, self.s.mask, verbose=name)
        # nearest depth around each pixel: a surface just behind the outline of a nearer part is not trusted
        pv = look.project(v, self.cam, d["scale"], d["origin"])
        h, w = self.s.mask.shape
        _, _, z = native.raster(np.c_[self.warp(pv), pv[:, 2]], t, w, h)
        r = int(d.get("clear", 0.055) / d["scale"])
        self.near = cv2.erode(np.minimum(z, 1e6), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
        np.savez(cache, f=self.warp.f, o=self.warp.o, step=self.warp.step, near=self.near)

    def free(self, p, q):
        a = p.copy()
        if self.d.get("mirror"):
            a[:, 1] = np.abs(a[:, 1])
        return np.clip((sample(self.near, q, mode=cv2.INTER_NEAREST) + 0.30 + a @ self.cam[2]) / 0.1, 0, 1)

    def full(self, a, q, mode=cv2.INTER_LINEAR):
        """samples a full resolution map at pixels of the 1x sheet"""
        return sample(a, (q - self.s.off) * self.s.K, mode=mode)

    def low(self, q):
        L = self.s.low
        return sample(L, (q - self.s.off) * [L.shape[1] / self.s.size[0], L.shape[0] / self.s.size[1]])

    def inside(self, q):
        return np.clip((sample(self.s.dt, q) - 3.0) / 6, 0, 1)

    def pix(self, p):
        """pixels of the 1x sheet, moved by the warp; right side mirrored when allowed"""
        q = p.copy()
        if self.d.get("mirror"):
            q[:, 1] = np.abs(q[:, 1])
        return self.warp(look.project(q, self.cam, self.d["scale"], self.d["origin"]))

    def toward(self, p):
        b = np.broadcast_to(self.cam[2], p.shape).copy()
        if self.d.get("mirror"):
            b[:, 1] *= np.sign(p[:, 1] + 1e-9)
        return b


def ao(v, n, bvh, rays=48, reach=0.9):
    rng = np.random.default_rng(1)
    o = np.zeros(len(v), np.float32)
    up = np.where(np.abs(n[:, 2:3]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]])
    a = np.cross(up, n)
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(n, a)
    for k in range(rays):
        r, ph = np.sqrt((k + 0.5) / rays), k * 2.399963 + rng.random(len(v)) * 6.283
        d = a * (r * np.cos(ph))[:, None] + b * (r * np.sin(ph))[:, None] + n * np.sqrt(1 - r * r)
        th, tri = bvh.ray(v + n * 0.004, d, reach)
        o += np.where(tri >= 0, 1 - np.clip(th / reach, 0, 1) ** 1.0, 0)
    return 1 - o / rays


def sh2(n):
    x, y, z = n.T
    y = np.abs(y)
    return np.stack([np.ones_like(x), z, x, y, z * z, x * z, y * z, x * x - y * y, x * y], 1)


def weights(j, va, t, na, reg, src, bvha, A, vs, ns):
    """(V, S+1) blend weights, the last column is the synthetic skin"""
    W = []
    bvhs = native.BVH(vs, t) if j.var else bvha
    for s in src:
        own = s.d.get("space") == "variant"
        v, n, bvh = (vs, ns, bvhs) if own else (va, na, bvha)
        b = s.toward(v)
        c = (n * b).sum(1)
        lo = s.d.get("grazing", 0.12)           # a number or a function of the vertices
        lo = lo(va, na, reg) if callable(lo) else lo
        ang = np.clip((c - lo) / 0.6, 0, 1) ** 1.3
        w = s.d["zone"](va, na, reg) * s.d["gain"] * ang
        i = np.where(w > 0)[0]
        th, tri = bvh.ray(v[i] + n[i] * 0.012, b[i], 12.0)
        # trust: convex parts that nothing can hide from this camera
        open_ = s.d["trust"](va, na, reg) if s.d.get("trust") is not None else np.zeros(len(va), bool)
        w[i[(tri >= 0) & ~open_[i]]] = 0
        q = s.pix(v)
        w *= s.inside(q) * np.maximum(s.free(v, q), open_)
        # safe border inside visible zones, then a soft edge
        w = w.astype(np.float32)
        for _ in range(2):
            mn = 1 - sparse_max(A, 1 - w)
            w = np.minimum(w, mn)
        for _ in range(3):
            w = 0.5 * w + 0.5 * (A @ w)
        # outer skin projected through to hidden inner sides
        if s.d.get("through") is not None:
            w = np.maximum(w, s.d["through"](va, na, reg) * np.clip((-c - 0.02) / 0.5, 0, 1) * s.inside(q)).astype(np.float32)
        W.append(w)
        print(f"  {s.name}: covers {100 * (w > 0.15).mean():.1f} % of the vertices")
    W.append(np.full(len(va), 0.05, np.float32) if not hasattr(j.parts, "tile_weight") else j.parts.tile_weight(reg).astype(np.float32))
    return np.stack(W, 1)


def sparse_max(A, x):
    """maximum over neighbours"""
    y = x[A.indices]
    return np.maximum.reduceat(np.r_[y, 0], A.indptr[:-1])[:len(x)]


def diffuse(A, x, known, it=1500):
    """fills unknown rows of x by smooth continuation over the mesh"""
    import scipy.sparse as sp
    from scipy.sparse.linalg import cg
    u = np.where(~known)[0]
    if not len(u):
        return x
    L = sp.identity(len(known), format="csr", dtype=np.float32) - A
    Lu = L[u]
    K = Lu[:, u]
    out = x.copy()
    k = np.where(known)[0]
    rhs = -Lu[:, k] @ x[k]
    # the walk matrix is not symmetric: scale by degree
    deg = np.diff(A.indptr)[u].astype(np.float32)
    D = sp.diags(deg)
    for c in range(x.shape[1]):
        s, _ = cg(D @ K, deg * rhs[:, c], x0=np.full(len(u), x[k, c].mean(), np.float32), maxiter=it, rtol=1e-4)
        out[u, c] = s
    return out


def push_pull(img, m):
    """fills texels without data from the surrounding ones (padding of the charts)"""
    stack = [(img * m[..., None], m)]
    while min(stack[-1][1].shape) > 4:
        a, b = stack[-1]
        s = (max(1, a.shape[1] // 2), max(1, a.shape[0] // 2))
        a2 = cv2.resize(a, s, interpolation=cv2.INTER_AREA)
        b2 = cv2.resize(b, s, interpolation=cv2.INTER_AREA)
        if a2.ndim == 2:
            a2 = a2[..., None]
        k = 1 / np.maximum(b2, 1e-6)
        f = np.minimum(b2 * 4, 1)
        stack.append((a2 * (k * f)[..., None], f))
    r = stack[-1][0] / np.maximum(stack[-1][1], 1e-6)[..., None]
    for a, b in stack[-2::-1]:
        r = cv2.resize(r, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR)
        if r.ndim == 2:
            r = r[..., None]
        r = a + r * (1 - b)[..., None]
    return r


SIZE = {0: 4096, 1: 8192, 2: 1024}
RMUL = {  # region: grain+scales, folds, roughness, thin
    "SKIN": (1, 1, 0.66, 0.0), "FRILL": (0.9, 0.45, 0.62, 0.5), "HEAD": (0.9, 0.7, 0.62, 0.05), "HORN": (0.35, 0.10, 0.42, 0.0), "BEAK": (0.45, 0.10, 0.36, 0.0),
    "HOOF": (0.5, 0.12, 0.50, 0.0), "EYE_": (0.2, 0.0, 0.3, 0.0), "MOUTH": (0.3, 0.3, 0.30, 1.0)}


def run(j, size=None, half=False, only=None):
    d = np.load(j.adult / "fine.npz")
    v, t, n, uvc, chart, sets, reg = (d[k] for k in ("v", "t", "n", "uv", "chart", "sets", "region"))
    # vs, ns: the variant's own shape. Pictures of the adult are projected in the adult's space
    vs, unit = j.shape(v), j.var["unit"] if j.var else 1.0
    nrs = M.vertex_normals(vs, t) if j.var else n
    refs = importlib.import_module(f"dinos.{j.species}.refs")
    A = M.adjacency(len(v), t)
    bvh = native.BVH(v, t)
    S0 = refs.SOURCES()
    if j.var:
        S0["side"] = {**S0["side"], "marks": [], **j.var["side"], "space": j.var["space"], "unit": unit}
    src = [Source(j, k, s, vs if s.get("space") == "variant" else v, t) for k, s in S0.items()]
    cw = j.work / "weights.npz"
    if fresh(cw, *[j.work / f"warp_{k}.npz" for k in S0], ROOT_KIT / "bake.py"):
        q = np.load(cw)
        W, occ = q["W"], q["occ"]
    else:
        W = weights(j, v, t, n, reg, src, bvh, A, vs, nrs)
        occ = ao(v, n, bvh)
        for _ in range(6):
            occ = 0.4 * occ + 0.6 * (A @ occ)
        np.savez(cw, W=W, occ=occ)
    del bvh
    mouth = reg == j.parts.MOUTH
    W[mouth, :-1] = 0                       # no picture shows the inside of the mouth
    # ---- low frequency colour on the mesh, without the light of the sheets
    lows = []
    for s in src:
        lows.append(s.low(s.pix(vs if s.d.get("space") == "variant" else v)))
    w = W[:, :-1] ** 2
    if j.var:                               # the colour of a variant comes from its own sheet only
        w = w * np.array([s.name == "side" for s in src], np.float32)
    tot = w.sum(1)
    C = sum(l * w[:, i:i + 1] for i, l in enumerate(lows)) / np.maximum(tot, 1e-9)[:, None]
    known = tot > 0.05 ** 2 * 4
    skin = known & np.isin(reg, (j.parts.SKIN, j.parts.HEAD))
    Y = np.log(C @ [0.114, 0.587, 0.299] + 0.02)
    X = np.c_[sh2(n), np.log(np.clip(occ, 0.1, 1))]
    co = np.linalg.lstsq(X[skin], Y[skin], rcond=None)[0]
    shade = X @ co
    ref = np.median(shade[skin])
    print("  light in the sheets: log range 5..95 %", np.round(np.percentile(shade[skin], (5, 95)) - ref, 2))
    delit = np.exp(np.clip(-0.75 * (shade - ref), -0.6, 0.7))
    C = np.clip(C * delit[:, None], 0.01, 0.9)
    # hidden skin takes its colour from skin only, not from horns or knobs
    hard = np.isin(reg, (j.parts.HORN, j.parts.BEAK, j.parts.HOOF))
    soft = diffuse(A, C.astype(np.float32), known & ~hard)
    C = np.where(hard[:, None], diffuse(A, C.astype(np.float32), known), soft)
    if hasattr(j.parts, "tint"):
        C = j.parts.tint(np.load(j.adult / "marks.npz"), C)
    C[mouth] = np.array(j.parts.MOUTH_BGR, np.float32) * (0.25 + 0.75 * occ[mouth, None])
    for _ in range(8):
        C = 0.5 * C + 0.5 * (A @ C)
    print("  mean colour rgb", np.round(C[skin].mean(0)[::-1], 3))
    Wn = W ** 3
    Wn /= Wn.sum(1, keepdims=True)
    RM = {**RMUL, **getattr(j.parts, "RMUL", {})}
    R = np.array([RM[k] for k in ("SKIN", "FRILL", "HEAD", "HORN", "BEAK", "HOOF", "EYE_", "MOUTH")], np.float32)[reg]
    for _ in range(2):
        R = 0.5 * R + 0.5 * (A @ R)
    vert = np.c_[Wn, C, R, occ].astype(np.float32)
    ns = len(src)
    tiles = refs.tiles(j)
    j.stats = {}
    for s in sorted(np.unique(sets)):
        if only is not None and int(s) not in only:
            continue
        S = SIZE[int(s)] // (2 if half else 1)
        done, size_ = j.work / f"bake_{s}.npz", j.work / f"bake_{s}.txt"
        here = ROOT_KIT.parent / "dinos" / j.species
        if only is None and fresh(done, cw, ROOT_KIT / "bake.py", here / "refs.py", here / "parts.py") and size_.exists() and size_.read_text() == str(S):
            print(f"  set {s}: finished before an interruption", flush=True)
            continue
        size_.unlink(missing_ok=True)
        f = np.where(sets == s)[0]
        ts, us = t[f], uvc[f]
        col = np.zeros((S, S, 3), np.uint8)
        hgt = np.zeros((S, S), np.float32)
        aux = np.zeros((S, S, 7), np.uint8)         # roughness, occlusion, thin, accent, cavity, keratin, scars
        cov = np.zeros((S, S), np.uint8)
        q, a3, a2 = uv.stretch(vs, ts, us)
        dens = np.zeros(chart.max() + 1, np.float32)
        for c in np.unique(chart[f]):
            k = chart[f] == c
            dens[c] = np.sqrt(a2[k].sum() / a3[k].sum())
        mpt = np.zeros((S, S), np.float32)          # metres per texel
        px = np.c_[us.reshape(-1, 2) * [S, -S] + [0, S], np.zeros(len(us) * 3)].astype(np.float32)
        it = np.arange(len(us) * 3).reshape(-1, 3)
        TS = 1024 if S > 1024 else S
        for y0 in range(0, S, TS):
            for x0 in range(0, S, TS):
                tri, b, z = native.raster(px - [x0, y0, 0], it, TS, TS, True)
                m = tri >= 0
                if not m.any():
                    continue
                k = tri[m]
                b = b[m][..., None]
                T3 = ts[k]
                at = lambda a: (a[T3] * b).sum(1)
                p, nn = at(v), at(n)
                ps = at(vs) if j.var else p
                e = at(vert)
                wt, Cl, Rm, oc = e[:, :ns + 1], e[:, ns + 1:ns + 4], e[:, ns + 4:ns + 8], e[:, -1]
                out = np.zeros((len(p), 3), np.float32)
                ha, hb, pg = (np.zeros(len(p), np.float32) for _ in range(3))
                for i, o in enumerate(src):
                    g = np.where(wt[:, i] > 0.004)[0]
                    if not len(g):
                        continue
                    pp = o.pix((ps if o.d.get("space") == "variant" else p)[g])
                    c = o.full(o.s.img, pp, cv2.INTER_CUBIC).astype(np.float32) / 255
                    lo = o.low(pp)
                    ww = wt[g, i]
                    h1, h2 = o.full(o.s.h1, pp).astype(np.float32) / 2e6, o.full(o.s.h2, pp).astype(np.float32) / 2e6
                    # half of the darkness of the creases is shadow: take it out of the colour
                    c = c / np.maximum(lo, 0.02) * np.exp(np.clip(-h1 * 60 - h2 * 20, -0.2, 0.35))[:, None]
                    out[g] += c * ww[:, None]
                    ha[g] += h1 * ww
                    hb[g] += h2 * ww
                    pg[g] += o.full(o.s.pig, pp).astype(np.float32) / 255 * ww
                g = np.where(wt[:, ns] > 0.004)[0]
                if len(g):
                    c, h1, h2, pi = tiles(p[g], nn[g])
                    ww = wt[g, ns]
                    out[g] += c * ww[:, None]
                    ha[g] += h1 * ww
                    hb[g] += h2 * ww
                    pg[g] += pi * ww
                h = ha * Rm[:, 0] + hb * Rm[:, 1]
                yy, xx = np.where(m)
                yy, xx = yy + y0, xx + x0
                pigment = out*Cl
                if s == 0 and hasattr(j.parts, "head_detail"):
                    j.parts.head_detail(j.tr, p, pigment, h, ha, hb)
                col[yy, xx] = np.clip(pigment * 255 + 0.5, 0, 255)
                hgt[yy, xx] = h * unit
                cav = np.clip(1 + np.minimum(ha, 0) / 0.0045 + np.minimum(hb, 0) / 0.030, 0.25, 1)
                ridge = np.clip(0.5 + ha / 0.0048 + hb / 0.030, 0, 1)
                ker = np.clip((0.56 - Rm[:, 2]) / 0.08, 0, 1) * (Rm[:, 3] < 0.4)
                rough = np.clip(Rm[:, 2] - 0.10 * np.tanh(ha / 0.0015) * (Rm[:, 0] > 0.6), 0.2, 0.95)
                aux[yy, xx] = np.clip(np.stack([rough, np.clip(oc, 0, 1) ** 0.8 * (0.4 + 0.6 * cav), Rm[:, 3], pg, ridge, ker, j.parts.scars(p, nn) if hasattr(j.parts, "scars") else 0 * pg], 1) * 255 + 0.5, 0, 255)
                cov[yy, xx] = 1
                mpt[yy, xx] = 1 / (dens[chart[f][k]] * S)
        np.savez(j.work / f"bake_{s}.npz", col=col, hgt=hgt.astype(np.float16) * 1.0, aux=aux, cov=cov, mpt=mpt.astype(np.float32))
        size_.write_text(str(S))
        print(f"  set {s}: {S} px, covered {cov.mean():.2f}, {1000 * np.median(mpt[cov > 0]):.2f} mm per texel, height rms {1000 * hgt[cov > 0].std():.2f} mm", flush=True)
    np.savez(j.work / "vert.npz", occ=occ, W=Wn, C=C)
