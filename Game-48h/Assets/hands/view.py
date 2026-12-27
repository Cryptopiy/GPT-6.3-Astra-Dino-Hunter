"""Quick software pictures (rasteriser and rays of Assets/dinokit): used to look at poses, seams and textures without Unreal.
Camera space = Unreal: X forward, Y right, Z up. Colours are linear."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Assets"))
from dinokit import native  # noqa: E402


def vnormals(v, t):
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    o = np.zeros((len(v), 3))
    for a in range(3):
        for k in range(3):
            o[:, a] += np.bincount(t[:, k], n[:, a], len(v))
    return o / (np.linalg.norm(o, axis=1, keepdims=True) + 1e-20)


def euler(p, y, r):
    """Unreal rotator -> matrix whose columns are the X, Y, Z axes."""
    p, y, r = np.radians([p, y, r])
    cp, sp, cy, sy, cr, sr = np.cos(p), np.sin(p), np.cos(y), np.sin(y), np.cos(r), np.sin(r)
    return np.array([[cp * cy, cp * sy, sp], [sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp], [-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp]]).T


def look(eye, at, up=(0, 0, 1)):
    x = np.array(at, float) - eye
    x /= np.linalg.norm(x)
    y = np.cross(np.array(up, float), x)
    y /= np.linalg.norm(y)
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = np.stack([x, y, np.cross(x, y)], 1), eye
    return M


def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x < 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def lin(x):
    return np.where(x < 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def bilinear(T, u, v):
    h, w = T.shape[:2]
    x, y = (u % 1) * w - 0.5, (v % 1) * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    g = lambda i, j: T[j % h, i % w].astype(np.float32)
    return (g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy


def render(meshes, out, cam=None, fov=75.0, W=1280, H=720, ss=2, sun=(-0.35, -0.55, 0.75), sun_k=1.5, sky_k=0.7, bg=0.18, ao_rays=10, ortho=None, seed=0):
    """meshes: list of dict(v, t, color=(r,g,b), rough=.5, metal=0[, n, uv, base, nrm, orm (uint8 textures, DirectX normal), tan]).
    cam: 4x4 camera-to-world (columns X fwd, Y right, Z up). ortho: width in cm instead of fov."""
    cam = np.eye(4) if cam is None else np.asarray(cam, float)
    w, h = W * ss, H * ss
    V, T, N, mid, off = [], [], [], [], 0
    for i, m in enumerate(meshes):
        V.append(np.asarray(m["v"], float)); T.append(np.asarray(m["t"]) + off); off += len(m["v"])
        N.append(m["n"] if m.get("n") is not None else vnormals(V[-1], np.asarray(m["t"])))
        mid.append(np.full(len(m["t"]), i))
    V, T, N, mid = np.concatenate(V), np.concatenate(T).astype(np.int32), np.concatenate(N), np.concatenate(mid)
    c = (V - cam[:3, 3]) @ cam[:3, :3]
    if ortho:
        f = w / ortho
        px = np.stack([w / 2 + f * c[:, 1], h / 2 - f * c[:, 2], c[:, 0]], 1)
        TT, sel = T, np.arange(len(T))
    else:
        f = w / 2 / np.tan(np.radians(fov) / 2)
        z = c[:, 0]
        ok = (z[T] > 1.0).all(1)
        sel = np.nonzero(ok)[0]
        zz = np.maximum(z, 0.5)
        px = np.stack([w / 2 + f * c[:, 1] / zz, h / 2 - f * c[:, 2] / zz, -1.0 / zz], 1)
        TT = T[ok]
    tri, b, _ = native.raster(px, TT, w, h)
    img = np.ones((h, w, 3)) * bg
    ys, xs = np.nonzero(tri >= 0)
    k = tri[ys, xs]
    bb = b[ys, xs].astype(np.float32)
    V, N = V.astype(np.float32), N.astype(np.float32)
    tt = TT[k]
    if not ortho:                                              # perspective correct weights
        bb = bb * (1.0 / np.maximum(c[tt, 0], 0.5))
        bb /= bb.sum(1, keepdims=True)
    P = (V[tt] * bb[..., None]).sum(1)
    n = (N[tt] * bb[..., None]).sum(1)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    fn = np.cross(V[tt[:, 1]] - V[tt[:, 0]], V[tt[:, 2]] - V[tt[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-20
    view = (cam[:3, 3] - P) if not ortho else np.broadcast_to(-cam[:3, 0], P.shape)
    view = view / np.linalg.norm(view, axis=1, keepdims=True)
    mm = mid[sel[k]]
    alb, rough, metal, ao0 = np.zeros((len(P), 3), np.float32), np.zeros(len(P), np.float32), np.zeros(len(P), np.float32), np.ones(len(P), np.float32)
    start = np.cumsum([0] + [len(m["t"]) for m in meshes])
    for i, m in enumerate(meshes):
        s = np.nonzero(mm == i)[0]
        if not len(s):
            continue
        alb[s], rough[s], metal[s] = m.get("color", (.5, .5, .5)), m.get("rough", .5), m.get("metal", 0)
        if m.get("vcol") is not None:
            alb[s] = (m["vcol"][np.asarray(m["t"])[sel[k[s]] - start[i]]] * bb[s][..., None]).sum(1)
        if m.get("uv") is not None and m.get("base") is not None:
            lt = np.asarray(m["t"])[sel[k[s]] - start[i]]
            uv = (m["uv"][lt] * bb[s][..., None]).sum(1)
            alb[s] = lin(bilinear(m["base"], uv[:, 0], uv[:, 1])[:, :3] / 255.0)
            if m.get("orm") is not None:
                o = bilinear(m["orm"], uv[:, 0], uv[:, 1]) / 255.0
                ao0[s], rough[s], metal[s] = o[:, 0], o[:, 1], o[:, 2]
            if m.get("nrm") is not None:
                p0, p1, p2 = V[tt[s, 0]], V[tt[s, 1]], V[tt[s, 2]]
                a, bu = p1 - p0, p2 - p0
                d1, d2 = m["uv"][lt[:, 1]] - m["uv"][lt[:, 0]], m["uv"][lt[:, 2]] - m["uv"][lt[:, 0]]
                det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
                det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]
                tu, tv = (a * d2[:, 1:2] - bu * d1[:, 1:2]) / det, (bu * d1[:, :1] - a * d2[:, :1]) / det
                nn = n[s]
                tu = tu - nn * (tu * nn).sum(1, keepdims=True)
                tu /= np.linalg.norm(tu, axis=1, keepdims=True) + 1e-12
                hand = np.sign((np.cross(nn, tu) * tv).sum(1, keepdims=True))
                bt = np.cross(nn, tu) * hand
                x = bilinear(m["nrm"], uv[:, 0], uv[:, 1])[:, :3] / 127.5 - 1
                q = tu * x[:, :1] + bt * x[:, 1:2] + nn * x[:, 2:3]
                n[s] = q / np.linalg.norm(q, axis=1, keepdims=True)
    flip = (fn * view).sum(1) < 0
    back = flip.copy()
    fn[flip] *= -1
    L = np.array(sun, float)
    L /= np.linalg.norm(L)
    bvh = native.BVH(V, T)
    o = P + fn * 0.03
    lit = np.ones(len(P), np.float32)
    if sun_k > 0:
        facing = (fn @ L) > 0
        lit[~facing] = 0
        th, _ = bvh.ray(o[facing], L, 300.0)
        lit[facing] = (th >= 299.0) | (th < 0) | ~np.isfinite(th)
    rng = np.random.default_rng(seed)
    acc = np.zeros(len(P), np.float32)
    if ao_rays:
        for _ in range(ao_rays):
            d = rng.standard_normal((len(P), 3), np.float32)
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            d = d + fn * 1.001
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            th, _ = bvh.ray(o, d, 25.0)
            acc += (th >= 24.9) | (th < 0) | ~np.isfinite(th)
        # smooth the noise inside the surface
        A = np.ones((h, w), np.float32)
        A[ys, xs] = acc / ao_rays
        import cv2
        A = cv2.blur(A, (2 * ss + 1, 2 * ss + 1))
        acc = A[ys, xs]
    else:
        acc[:] = 1
    ao = acc * ao0
    nl = np.clip(n @ L, 0, 1)
    hv = view + L
    hv /= np.linalg.norm(hv, axis=1, keepdims=True)
    nh, nv, vh = np.clip((n * hv).sum(1), 0, 1), np.clip((n * view).sum(1), 1e-3, 1), np.clip((view * hv).sum(1), 0, 1)
    a2 = np.clip(rough, 0.05, 1) ** 4
    D = a2 / (np.pi * (nh * nh * (a2 - 1) + 1) ** 2)
    kk = np.clip(rough, 0.05, 1) ** 2 / 2
    G = 1 / (4 * (nl * (1 - kk) + kk) * (nv * (1 - kk) + kk))
    F0 = 0.04 * (1 - metal)[:, None] + alb * metal[:, None]
    F = F0 + (1 - F0) * ((1 - vh) ** 5)[:, None]
    diff = alb * (1 - metal)[:, None]
    col = (diff / np.pi + (D * G)[:, None] * F) * (nl * lit)[:, None] * sun_k * np.pi * np.array([1.0, 0.94, 0.86])
    up = 0.5 + 0.5 * n[:, 2]
    amb = np.array([0.60, 0.72, 0.88]) * up[:, None] + np.array([0.33, 0.30, 0.22]) * (1 - up)[:, None]
    r = 2 * (n * view).sum(1, keepdims=True) * n - view
    env = np.clip(0.5 + 0.5 * r[:, 2], 0, 1) ** 1.5
    Fe = F0 + (np.maximum(1 - rough[:, None], F0) - F0) * ((1 - nv) ** 5)[:, None]
    col += sky_k * ao[:, None] * (diff * amb + Fe * env[:, None] * (1 - 0.6 * rough[:, None]))
    img[ys, xs] = col
    img = img.reshape(H, ss, W, ss, 3).mean((1, 3))
    img = img * (2.51 * img + 0.03) / (img * (2.43 * img + 0.59) + 0.14)      # same family of curve as the game
    im = Image.fromarray((srgb(img) * 255 + 0.5).astype(np.uint8))
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        im.save(out)
    return im


def sheet(ims, out, cols=2, labels=None):
    from PIL import ImageDraw
    w, h = ims[0].size
    r = (len(ims) + cols - 1) // cols
    S = Image.new("RGB", (w * cols, h * r))
    for i, m in enumerate(ims):
        S.paste(m, (i % cols * w, i // cols * h))
        if labels:
            ImageDraw.Draw(S).text((i % cols * w + 8, i // cols * h + 6), labels[i], fill=(255, 255, 0))
    S.save(out, quality=92)
