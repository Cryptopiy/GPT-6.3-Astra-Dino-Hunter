"""Textures of glove and sleeve: colour, normal (DirectX), masks (R ambient occlusion, G roughness, B height of the detail, A rubbed).
    python Assets/hands/bake.py glove|sleeve|snap [size]  ->  Assets/build/hands/T_*.png and <part>_game.npz (game mesh with normals)"""
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import glove as GL  # noqa: E402
import meshing as M  # noqa: E402
import rig as RG  # noqa: E402
import shell  # noqa: E402
from dinokit import native  # noqa: E402
from glove_base import part as bone_part  # noqa: E402
from rig import BUILD, FINGERS, IDX  # noqa: E402

TEX = RG.ROOT / "References/textures"
lin = lambda x: np.where(x < 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)
srgb = lambda x: np.where(x < 0.0031308, x * 12.92, 1.055 * np.clip(x, 0, 1) ** (1 / 2.4) - 0.055)
sst = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def tile_image(name, cm, per_cm):
    im = cv2.imread(str(TEX / name))[:, :, ::-1].astype(np.float32) / 255
    n = int(round(cm * per_cm))
    im = cv2.resize(im, (n, n), interpolation=cv2.INTER_CUBIC if n > im.shape[0] else cv2.INTER_AREA)
    return np.clip(im, 0, 1)


def pebble_tile(n, cell, seed):
    """Grain of leather: rounded cells with narrow valleys, tileable, 0..1."""
    rng = np.random.default_rng(seed)
    k = max(int(round(n / cell)), 4)
    jit = rng.uniform(0.1, 0.9, (k, k, 2)).astype(np.float32)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n * k
    cx, cy = np.floor(x).astype(int), np.floor(y).astype(int)
    f1, f2 = np.full((n, n), 9, np.float32), np.full((n, n), 9, np.float32)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            j = jit[(cy + dy) % k, (cx + dx) % k]
            d = np.hypot(cx + dx + j[..., 0] - x, cy + dy + j[..., 1] - y)
            m = d < f1
            f2 = np.where(m, f1, np.minimum(f2, d))
            f1 = np.where(m, d, f1)
    return np.clip((f2 - f1) * 1.6, 0, 1) ** 0.6


def noise_tile(n, cell, seed, octaves=4):
    rng = np.random.default_rng(seed)
    out, amp, tot = np.zeros((n, n), np.float32), 1.0, 0
    for o in range(octaves):
        k = max(int(round(n / cell * 2 ** o)), 2)
        g = rng.uniform(-1, 1, (k, k)).astype(np.float32)
        g = np.pad(g, ((2, 2), (2, 2)), mode="wrap")
        s = n / k
        big = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        a = int(round(2 * s))
        out += amp * big[a:a + n, a:a + n]
        tot += amp
        amp *= 0.5
    return out / tot


def wrap(T, x, y, sx=1.0, sy=1.0, ox=0, oy=0, rot=0.0):
    """Nearest sampling of a tile at texel positions (the tile has the density of the target)."""
    n = T.shape[0]
    c, s = np.cos(rot), np.sin(rot)
    u, v = (x * c - y * s) * sx + ox, (x * s + y * c) * sy + oy
    return T[np.floor(v).astype(np.int64) % n, np.floor(u).astype(np.int64) % n]


class Band:
    """A strip of covered texels with triangle corners and weights; interpolates any corner or vertex attribute."""

    def __init__(self, atlas, tri, b, y0, y1):
        self.q = atlas.q
        ys, xs = np.nonzero(tri[y0:y1] >= 0)
        self.ys, self.xs = (ys + y0).astype(np.int32), xs.astype(np.int32)
        self.k = atlas.t[tri[self.ys, self.xs]]
        self.b = np.clip(b[self.ys, self.xs], 0, 1).astype(np.float32)
        self.b /= self.b.sum(1, keepdims=True)

    def corner(self, A):
        A = np.asarray(A, np.float32)
        A = A.reshape(len(self.q) * 4, *A.shape[2:])
        out = None
        for c in range(3):
            w = self.b[:, c] if A.ndim == 1 else self.b[:, c, None]
            out = A[self.k[:, c]] * w if out is None else out + A[self.k[:, c]] * w
        return out

    def vertex(self, A):
        return self.corner(np.asarray(A, np.float32)[self.q])


class Atlas:
    """Dense quads rasterised into the UV square, worked on in strips so that 4096 stays below 3 GB; collects the results."""

    def __init__(self, q, quv, size):
        self.size, self.q = size, q
        self.t = np.concatenate([np.arange(len(q))[:, None] * 4 + [0, 1, 2], np.arange(len(q))[:, None] * 4 + [0, 2, 3]]).astype(np.int32)
        uv = quv.reshape(-1, 2).astype(np.float32)
        v = np.concatenate([uv * size, np.zeros((len(uv), 1), np.float32)], 1)
        self.tri, self.b, _ = native.raster(v, self.t, size, size, True)
        self.b = self.b.astype(np.float32)
        self.h = np.zeros((size, size), np.float32)
        self.col = np.zeros((size, size, 3), np.uint8)
        self.msk = np.zeros((size, size, 3), np.uint8)
        self.nb = np.zeros((size, size, 2), np.float32)
        print("atlas", size, "covered", round(float((self.tri >= 0).mean()), 3), flush=True)

    def bands(self, n=None):
        n = n or max(1, self.size // 400)
        e = np.linspace(0, self.size, n + 1).astype(int)
        for a, b in zip(e[:-1], e[1:]):
            B = Band(self, self.tri, self.b, a, b)
            if len(B.ys):
                yield B

    def put(self, B, col, h, base_n, frame, ao, rough, rub):
        T, Bt, N = frame
        z = np.maximum((base_n * N).sum(1), 0.15)
        self.nb[B.ys, B.xs] = np.stack([(base_n * T).sum(1) / z, (base_n * Bt).sum(1) / z], 1)
        self.h[B.ys, B.xs] = h
        self.col[B.ys, B.xs] = (np.clip(srgb(col), 0, 1) * 255 + 0.5).astype(np.uint8)
        self.msk[B.ys, B.xs] = (np.clip(np.stack([ao, rough, rub], 1), 0, 1) * 255 + 0.5).astype(np.uint8)

    def finish(self, name, per_cm):
        """Writes the three textures; empty texels take the closest covered one."""
        m = (self.tri < 0).astype(np.uint8)
        ys, xs = np.nonzero(m == 0)
        self.tri = self.b = None
        _, lab = cv2.distanceTransformWithLabels(m, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        ry, rx = np.zeros(int(lab.max()) + 1, np.int32), np.zeros(int(lab.max()) + 1, np.int32)
        l = lab[ys, xs]
        ry[l], rx[l] = ys, xs
        del ys, xs, l, m
        gy, gx = ry[lab], rx[lab]
        del lab
        h = self.h[gy, gx]
        self.h = None
        n = self.nb[gy, gx]
        self.nb = None
        n[..., 0] -= cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8 * per_cm
        n[..., 1] -= cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8 * per_cm
        out = np.empty((self.size, self.size, 3), np.uint8)
        for y in range(0, self.size, 256):
            v = n[y:y + 256]
            l = 1 / np.sqrt(1 + (v * v).sum(-1))
            out[y:y + 256] = np.stack([l, v[..., 1] * l, v[..., 0] * l], -1) * 127.5 + 128
        cv2.imwrite(str(BUILD / f"T_{name}_N.png"), out)
        del n
        cv2.imwrite(str(BUILD / f"T_{name}_C.png"), self.col[gy, gx][:, :, ::-1])
        k = self.msk[gy, gx]
        hh = (np.clip(h / 0.12 + 0.5, 0, 1) * 255 + 0.5).astype(np.uint8)
        cv2.imwrite(str(BUILD / f"T_{name}_M.png"), np.dstack([hh, k[..., 1], k[..., 0], k[..., 2]]))


def refine_corner(A):
    """Corner data of the coarse quads -> corner data of the refined quads (linear), same order as meshing.refine."""
    mid, cen = 0.5 * (A + np.roll(A, -1, 1)), A.mean(1)
    return np.stack([np.stack([A[:, c], mid[:, c], cen, mid[:, (c - 1) % 4]], 1) for c in range(4)], 1).reshape(-1, 4, *A.shape[2:])


def frames(P, q, quv, N):
    """Tangent frames per corner of the game mesh, the way the engine averages them (split at UV borders)."""
    src, qw, uv = M.weld_uv(q, quv)
    T, B = M.tangents(P[src], N[src], uv, M.tris(qw))
    return src, qw, uv, T[qw], B[qw], N[src][qw]


def ambient(P, N, tris_all, rays=48, dist=1.6, lift=0.02):
    bvh = native.BVH(P if tris_all is None else tris_all[0], tris_all[1])
    rng = np.random.default_rng(2)
    acc = np.zeros(len(P), np.float32)
    for _ in range(rays):
        d = rng.standard_normal((len(P), 3), np.float32)
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        d = d + N * 1.001
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        th, _ = bvh.ray(P + N * lift, d, dist)
        hit = (th >= 0) & (th < dist * 0.999) & np.isfinite(th)
        acc += np.where(hit, (np.where(hit, th, 0) / dist) ** 0.7, 1)
    return acc / rays


def stitches(arc, d_off, step, length, rad, seed=0):
    """Thread dashes along a row: returns mask 0..1 and height profile 0..1. arc: way along the row, d_off: distance from the row."""
    k = np.floor(arc / step)
    r = np.sin(k * 12.9898 + seed) * 43758.5453
    r = r - np.floor(r)
    u = (arc / step - k - 0.5) * step
    half = 0.5 * length * (0.9 + 0.2 * r)
    slant = d_off - (r - 0.5) * 0.10 * rad - u * 0.10
    a = np.maximum(np.abs(u) - half + rad, 0)
    dist = np.hypot(a, slant)
    p = np.sqrt(np.clip(1 - (dist / rad) ** 2, 0, 1))
    twist = 0.82 + 0.18 * np.sin((u + slant * 0.8) * 2 * np.pi / 0.055)
    hole = np.exp(-((np.abs(u) - half - 0.01) / 0.03) ** 2 - (slant / 0.035) ** 2)
    return sst(p, 0.0, 0.35), p * twist, hole


# ---------------------------------------------------------------------------------------------- glove
def bake_glove(size, side="r"):
    t0 = time.time()
    z = np.load(BUILD / "glove.npz")
    P2, q2, W2, uv2, n1, q1, uv1 = z["P2"].astype(float), z["q2"], z["W2"], z["uv2"], int(z["n1"]), z["q1"], z["uv1"]
    rig = RG.Rig("r")
    A2 = M.adjacency(len(P2), q2)
    t2 = M.tris(q2)
    N2 = M.vnormals(P2, t2)
    Nlow = M.blur(N2, A2, 4, 0.5)[:n1]
    Nlow /= np.linalg.norm(Nlow, axis=1, keepdims=True)
    P1 = P2[:n1]
    src, qw, uvw, T, B, N = frames(P1, q1, uv1, Nlow)
    np.savez(BUILD / "glove_game.npz", P=P1[src].astype(np.float32), N=Nlow[src].astype(np.float32), uv=uvw.astype(np.float32), t=M.tris(qw), W=W2[src])
    s = np.load(BUILD / "sleeve.npz")
    both = (np.concatenate([P2, s["P"].astype(float)]), np.concatenate([t2, M.tris(s["q"]) + len(P2)]))
    ao_v = M.blur(ambient(P2, N2, both), A2, 2)
    # curvature at two sizes: + ridge, - crease
    c1 = -((A2 @ P2 - P2) * N2).sum(1)
    Pb = M.blur(P2, A2, 10, 0.5)
    c2 = ((P2 - Pb) * N2).sum(1)
    edge = 0.07
    c1 = M.blur(c1, A2, 1) / (edge * edge) * 0.01
    # rubbed places: knuckles, finger tips, the parts of the palm that hold the stock
    D = np.einsum("nk,kj->nj", W2, rig.G0[:, :3, 2])
    D /= np.linalg.norm(D, axis=1, keepdims=True)
    sd = (M.blur(N2, A2, 6) * D).sum(1)
    rub = np.zeros(len(P2))
    for f in (*FINGERS, "thumb"):
        for k in (1, 2, 3):
            if f == "thumb" and k == 1:
                continue
            G = rig.G0[IDX[f"{f}_0{k}"]]
            p = (P2 - G[:3, 3]) @ G[:3, :3]
            w = bone_part(W2, f + "_01", f + "_02", f + "_03", f + "_metacarpal")
            rub += (0.95 if k < 3 else 0.6) * np.exp(-(p[:, 0] / (0.62 if k > 1 else 0.95)) ** 2 - (p[:, 1] / 0.75) ** 2) * sst(sd, 0.35, 0.9) * w
            if k == 3:
                L = p[w > 0.5, 0].max()
                rub += 0.75 * np.exp(-((p[:, 0] - 0.86 * L) / 0.55) ** 2) * w * sst(-sd, -0.7, 0.4)
    pads = np.exp(-(((P2[:, 0] - 7.2) / 1.1) ** 2)) * 0.45 + np.exp(-((P2[:, 0] - 2.6) / 1.8) ** 2 - ((P2[:, 1] - 1.7) / 1.5) ** 2) * 0.4
    rub += pads * sst(-sd, 0.3, 0.9) * (P2[:, 0] < 9.5)
    n3 = shell.fbm(P2, 2.4, 21, 3)
    rub = np.clip(rub * (0.75 + 0.7 * n3), 0, 1)
    oil = np.clip(sst(-sd, 0.1, 0.9) * 0.55 + 0.6 * sst(shell.fbm(P2, 3.4, 22, 3), 0.05, 0.6), 0, 1) * (1 - 0.8 * rub)

    at = Atlas(q2, uv2, size)
    e, f = uv2[:, 2] - uv2[:, 0], uv2[:, 3] - uv2[:, 1]
    au = np.abs(0.5 * (e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0])).sum() * size ** 2
    ar = 0.5 * np.linalg.norm(np.cross(P2[q2[:, 2]] - P2[q2[:, 0]], P2[q2[:, 3]] - P2[q2[:, 1]]), axis=1).sum()
    per_cm = float(np.sqrt(au / ar))
    print("texels per cm", round(per_cm, 1), "area cm2", round(ar), "s", round(time.time() - t0), flush=True)
    # ---- height of the detail, cm
    n = int(round(12 * per_cm))
    peb, peb2 = pebble_tile(n, 0.085 * per_cm, 1), pebble_tile(n, 0.19 * per_cm, 2)
    leather = tile_image("leather.png", 15.0, per_cm)
    lum = leather.mean(2)
    fine = lum - cv2.GaussianBlur(lum, (0, 0), 0.06 * per_cm, borderType=cv2.BORDER_REFLECT)
    mid = cv2.GaussianBlur(lum, (0, 0), 0.10 * per_cm) - cv2.GaussianBlur(lum, (0, 0), 0.7 * per_cm)
    crinkle = 1 - np.abs(noise_tile(n, 0.42 * per_cm, 5, 4)) * 3.2
    crinkle = np.clip(crinkle, 0, 1) ** 3
    base = lin(leather)
    m0 = base.mean((0, 1))
    big_t, mix_t = noise_tile(n, 1.6 * per_cm, 7), noise_tile(n, 2.6 * per_cm, 9)
    lines = {str(k_): (z["seam_" + str(k_)].astype(float), int(k)) for k_, k in zip(z["seam_name"], z["seam_kind"])}
    fT, fB, fN = refine_corner(T), refine_corner(B), refine_corner(N)
    atlas = at
    for at in atlas.bands():
        x, y = at.xs.astype(np.float32), at.ys.astype(np.float32)
        Pt = at.vertex(P2)
        d, arc, tan, kind, ids, foot = GL.seam_field(lines, Pt, 0.6)
        Nt = at.vertex(N2)
        side_ = np.sign((np.cross(tan, Pt - foot) * Nt).sum(1)).astype(np.float32)
        d, arc = d.astype(np.float32), arc.astype(np.float32)
        del tan, foot, Pt
        c1t, c2t = at.vertex(c1), at.vertex(c2)
        rubt, oilt, aot = at.vertex(rub), at.vertex(oil), at.vertex(ao_v)
        g = 0.6 + 0.4 * np.clip(big_t[at.ys % n, at.xs % n] * 1.6 + 0.5, 0, 1)
        h = 0.0050 * wrap(peb, x, y) * g * (1 - 0.55 * rubt) + 0.0042 * wrap(peb2, x, y, rot=0.5) * g + 0.035 * wrap(fine, x, y) - 0.0065 * wrap(crinkle, x, y, rot=0.3) * (1 - 0.5 * rubt)
        seam1 = kind == 1
        prof = 0.020 * np.exp(-((d - 0.10) / 0.055) ** 2) - 0.045 * np.exp(-(d / 0.026) ** 2)
        h += np.where(seam1, prof, 0)
        thread = np.zeros(len(h), np.float32)
        hole = np.zeros(len(h), np.float32)
        for sg in (-1, 1):
            m, p, ho = stitches(arc + 0.11 * sg, d - 0.185, 0.27, 0.175, 0.030, sg)
            on = seam1 & (side_ == sg)
            thread = np.where(on, np.maximum(thread, m), thread)
            h = np.where(on, h + 0.024 * p - 0.022 * ho, h)
            hole = np.where(on, np.maximum(hole, ho), hole)
        m, p, ho = stitches(arc, d, 0.30, 0.20, 0.032, 5)
        on = kind == 2
        thread, h, hole = np.where(on, m, thread), np.where(on, h + 0.026 * p - 0.02 * ho, h), np.where(on, ho, hole)
        m, p, ho = stitches(arc, d, 0.30, 0.21, 0.032, 8)
        on = kind == 3
        thread, h, hole = np.where(on, m, thread), np.where(on, h + 0.026 * p - 0.02 * ho, h), np.where(on, ho, hole)
        h = np.where(kind == 4, h - 0.012 * np.exp(-(d / 0.03) ** 2), h)
        col = wrap(base, x, y)
        col2 = wrap(base, x, y, ox=377, oy=811, rot=1.1)
        mixn = sst(wrap(mix_t, x, y), -0.25, 0.25)[:, None]
        col = col * (1 - mixn) + col2 * mixn
        col = m0 + (col - m0) * 1.15                               # the scan is a little flat
        tint = np.array([1.02, 0.99, 0.98], np.float32)            # to the tobacco brown of gloves.png and Style 09
        col = np.clip(col * tint, 0.004, 1)
        pale = np.array([0.245, 0.128, 0.066], np.float32)
        ridge = sst(c2t, 0.004, 0.040) * 0.55 + sst(c1t, 0.02, 0.20) * 0.30
        crease = sst(-c2t, 0.006, 0.045) * 0.60 + sst(-c1t, 0.03, 0.25) * 0.35
        grain = 0.5 + 0.5 * np.clip(wrap(fine, x, y) * 18, -1, 1)
        r = np.clip((0.75 * rubt + 0.55 * ridge) * (0.45 + 0.75 * grain), 0, 1)
        col = col * (1 - 0.62 * r[:, None]) + pale * (0.62 * r)[:, None]
        dark = np.clip(0.78 * crease + 0.35 * oilt + np.where(seam1 | (kind == 2), 0.55 * np.exp(-(d / 0.10) ** 2), 0) + 0.5 * hole + 0.12 * wrap(crinkle, x, y, rot=0.3), 0, 0.88)
        col = col * (1 - dark[:, None] * np.array([0.80, 0.86, 0.90], np.float32))
        dirt = 0.75 + 0.25 * np.sin(arc * 3.1) * np.sin(arc * 0.9 + 1)
        thr = np.array([0.235, 0.120, 0.050], np.float32)[None] * dirt[:, None].astype(np.float32)
        col = col * (1 - thread[:, None]) + thr * thread[:, None]
        rough = 0.56 - 0.17 * oilt + 0.05 * rubt + 0.10 * crease - 0.05 * ridge + 0.07 * (grain - 0.5) + 0.05 * wrap(mid, x, y) * 6
        rough = np.where(thread > 0.5, 0.78, np.clip(rough, 0.30, 0.8))
        cav = np.clip(1 + np.minimum(h, 0) * 9, 0.35, 1)
        ao = np.clip(aot ** 1.15 * cav, 0, 1)
        fr = (at.corner(fT), at.corner(fB), at.corner(fN))
        fr = tuple(f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9) for f in fr)
        atlas.put(at, col, h, Nt / np.linalg.norm(Nt, axis=1, keepdims=True), fr, ao, rough, np.clip(rubt + 0.5 * ridge, 0, 1))
    atlas.finish("Glove", per_cm)
    print("glove done", round(time.time() - t0))


# ---------------------------------------------------------------------------------------------- sleeve
def bake_sleeve(size):
    import sleeve as SL
    t0 = time.time()
    s = np.load(BUILD / "sleeve.npz")
    P, q, quv, part, W, sphi = s["P"].astype(float), s["q"], s["uv"], s["part"], s["W"], s["sphi"]
    per_cm = size / float(s["size"])
    P2, q2, _ = M.refine(P, q, P[:, :1])
    N2 = M.vnormals(P2, M.tris(q2))
    Nlow = N2[:len(P)]
    src, qw, uvw, T, B, N = frames(P2[:len(P)], q, quv, Nlow)
    np.savez(BUILD / "sleeve_game.npz", P=P2[:len(P)][src].astype(np.float32), N=Nlow[src].astype(np.float32), uv=uvw.astype(np.float32), t=M.tris(qw), W=W[src])
    A2 = M.adjacency(len(P2), q2)
    g = np.load(BUILD / "glove.npz")
    both = (np.concatenate([P2, g["P2"].astype(float)]), np.concatenate([M.tris(q2), M.tris(g["q2"]) + len(P2)]))
    ao_v = M.blur(ambient(P2, N2, both, rays=40, dist=3.0, lift=0.03), A2, 2)
    Pb = M.blur(P2, A2, 24, 0.5)
    c2 = ((P2 - Pb) * N2).sum(1)
    c1 = ((P2 - M.blur(P2, A2, 5, 0.5)) * N2).sum(1)
    at = Atlas(q2, refine_corner(quv), size)
    parts = np.repeat(np.repeat(part, 4), 1)
    # ---- cloth detail
    n = int(round(20 * per_cm))
    wax = tile_image("waxed_cotton.png", 30.0, per_cm)
    lum = wax.mean(2)
    fine = lum - cv2.GaussianBlur(lum, (0, 0), 0.05 * per_cm)
    vein = np.clip(cv2.GaussianBlur(lum, (0, 0), 0.02 * per_cm) - cv2.GaussianBlur(lum, (0, 0), 0.5 * per_cm), 0, 1)
    crk = np.clip(1 - np.abs(noise_tile(n, 1.5 * per_cm, 15, 4)) * 4.0, 0, 1) ** 2.5
    crk2 = np.clip(1 - np.abs(noise_tile(n, 0.8 * per_cm, 16, 3)) * 4.0, 0, 1) ** 3
    slub = noise_tile(n, 0.12 * per_cm, 17, 2)
    base = lin(wax)
    m0 = base.mean((0, 1))
    big_t = noise_tile(n, 5 * per_cm, 18)
    ed_v = np.concatenate([np.zeros(len(P) - len(s["tab_edge"])), s["tab_edge"]])
    pc, sc, ec = np.repeat(parts[:, None], 4, 1), refine_corner(sphi[:, 0][q]), refine_corner(ed_v[q])
    H1, Lc = float(s["H1"]), float(s["Lc"])
    fT, fB, fN = refine_corner(T), refine_corner(B), refine_corner(N)
    atlas = at
    for at in atlas.bands():
        pt = at.corner(pc).round().astype(np.int8)
        x, y = at.xs.astype(np.float32), at.ys.astype(np.float32)
        ucm, vcm = x / per_cm, y / per_cm
        sv = at.corner(sc)
        # rows of stitches: (distance to the row, way along the row)
        thread, h, hole = np.zeros(len(x), np.float32), np.zeros(len(x), np.float32), np.zeros(len(x), np.float32)
        fade = np.zeros(len(x), np.float32)

        def row(on, dist, way, seed):
            m, p, ho = stitches(way, dist, 0.40, 0.29, 0.036, seed)
            thread[on] = np.maximum(thread, m)[on]
            h[on] += (0.030 * p - 0.030 * ho - 0.016 * np.exp(-(dist / 0.07) ** 2))[on]
            hole[on] = np.maximum(hole, ho)[on]
        # long flat-felled seam of the sleeve
        circ = 36.0
        us = (SL.SEAM_PHI + np.pi) / (2 * np.pi) * circ
        d = ((ucm - us + circ / 2) % circ) - circ / 2
        cloth = pt == 0
        h += np.where(cloth, 0.055 * (sst(d, -0.46, -0.36) - sst(d, 0.36, 0.46)) - 0.03 * np.exp(-((d - 0.42) / 0.03) ** 2), 0)
        row(cloth, d + 0.24, vcm, 1)
        row(cloth, d - 0.24, vcm + 0.17, 2)
        fade += np.where(cloth, 0.6 * np.exp(-((np.abs(d) - 0.36) / 0.10) ** 2), 0)
        pk = 0.012 * np.sin(vcm * 2 * np.pi / 0.9 + 2.0 * np.sin(vcm * 1.7)) * np.exp(-(d / 0.8) ** 2)
        h += np.where(cloth, pk, 0)
        # cuff and tab: edge distance
        ed_c = np.minimum(sv - SL.CUFF[0], SL.CUFF[1] - sv)
        cuffm = pt == 1
        row(cuffm, ed_c - 0.42, ucm, 3)
        tabm = pt == 2
        ed_t = at.corner(ec)
        way_t = np.where(np.abs(ucm - 37.2 - 2.7) > 1.9, vcm, ucm)
        row(tabm & (vcm > 1.4), ed_t - 0.42, way_t, 4)
        ed = np.where(cuffm, ed_c, np.where(tabm, ed_t, 9.0))
        fade += 0.95 * np.exp(-(np.maximum(ed, 0) / 0.11) ** 2) * (cuffm | tabm)
        ck = wrap(crk, x, y, rot=0.25)
        ck2 = wrap(crk2, x, y, rot=0.8)
        c1t, c2t, aot = at.vertex(c1), at.vertex(c2), at.vertex(ao_v)
        h += 0.020 * ck + 0.007 * ck2 + 0.0035 * wrap(slub, x, y) + 0.02 * wrap(fine, x, y)
        col = wrap(base, x, y) * 0.55 + wrap(base, x, y, ox=911, oy=333, rot=1.571) * 0.45
        col = np.clip((m0 + (col - m0) * 1.3) * np.array([1.06, 0.98, 0.98], np.float32), 0.003, 1)
        ridge = np.clip(sst(c2t, 0.03, 0.26) * 0.75 + sst(c1t, 0.004, 0.035) * 0.45, 0, 1)
        valley = np.clip(sst(-c2t, 0.04, 0.28) * 0.75 + sst(-c1t, 0.004, 0.04) * 0.35, 0, 1)
        big = wrap(big_t, x, y)
        g = 0.35 + 0.65 * np.clip(0.5 + wrap(fine, x, y) * 14 + 0.35 * wrap(slub, x, y), 0, 1)
        r = np.clip((ridge * (0.65 + 0.8 * big) + fade + 0.30 * ck * (0.4 + ridge) + 0.16 * ck2) * g, 0, 1)
        pale = np.array([0.150, 0.126, 0.066], np.float32)
        col = col * (1 - 0.62 * r[:, None]) + pale * (0.62 * r)[:, None]
        dark = np.clip(0.45 * valley + 0.22 * sst(big, 0.0, 0.5) + 0.6 * hole + 0.35 * np.exp(-((ed - 0.42) / 0.10) ** 2) * (cuffm | tabm), 0, 0.8)
        col = col * (1 - dark[:, None])
        inner = cuffm & (vcm < H1 + 0.5 + float(s["cuff_arc"][5]))
        col = np.where(inner[:, None], col * 0.45, col)
        thr = np.array([0.300, 0.150, 0.045], np.float32) * (0.72 + 0.28 * np.sin(vcm * 2.3 + ucm * 1.7))[:, None].astype(np.float32)
        col = col * (1 - thread[:, None]) + thr * thread[:, None]
        rough = np.clip(0.66 - 0.10 * sst(big, -0.1, 0.4) + 0.14 * r - 0.05 * valley, 0.42, 0.88)
        rough = np.where(thread > 0.5, 0.8, rough)
        ao = np.clip(aot ** 1.1 * np.clip(1 + np.minimum(h, 0) * 8, 0.4, 1), 0, 1)
        Nt = at.vertex(N2)
        fr = (at.corner(fT), at.corner(fB), at.corner(fN))
        fr = tuple(f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9) for f in fr)
        atlas.put(at, col, h, Nt / np.linalg.norm(Nt, axis=1, keepdims=True), fr, ao, rough, r)
    atlas.finish("Sleeve", per_cm)
    print("sleeve done", round(time.time() - t0))


def bake_snap():
    n = 512
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n - 0.5
    r = np.hypot(x, y)
    a, b = noise_tile(n, 60, 3, 5), noise_tile(n, 14, 4, 4)
    rust = sst(a + 0.5 * b, 0.10, 0.55)
    ring = np.exp(-((r - 0.375) / 0.02) ** 2)
    col = np.array([0.30, 0.285, 0.26]) * (0.75 + 0.35 * b[..., None])
    col = col * (1 - 0.55 * ring[..., None])
    col = col * (1 - rust[..., None]) + np.array([0.085, 0.052, 0.030]) * rust[..., None]
    metal = 1 - 0.8 * rust
    rough = np.clip(0.34 + 0.30 * rust + 0.12 * b + 0.2 * ring, 0.2, 0.9)
    cv2.imwrite(str(BUILD / "T_Snap_C.png"), (np.clip(srgb(col), 0, 1)[:, :, ::-1] * 255).astype(np.uint8))
    cv2.imwrite(str(BUILD / "T_Snap_M.png"), (np.clip(np.stack([metal, rough, 1 - 0.6 * ring, rust], 2), 0, 1) * 255).astype(np.uint8))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    size = int(sys.argv[2]) if len(sys.argv) > 2 else 4096
    if what in ("glove", "all"):
        bake_glove(size)
    if what in ("sleeve", "all"):
        bake_sleeve(size)
    if what in ("snap", "all"):
        bake_snap()
