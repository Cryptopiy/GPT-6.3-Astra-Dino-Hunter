"""Small GPU toolbox for the terrain generator: grids, noise, splines, distance fields, filters.
Metres everywhere, +X to the peaks, +Y right; arrays are [iy, ix]. Everything is deterministic."""
import math
import numpy as np
import torch
import torch.nn.functional as F

DEV = "cuda" if torch.cuda.is_available() else "cpu"
HALF = 2032.0


def wait_gpu(mb=3000, minutes=20):
    """The card is shared: start only when there is room."""
    import time
    for k in range(minutes * 12):
        if DEV == "cpu" or torch.cuda.mem_get_info()[0] / 2 ** 20 > mb:
            return
        if k == 0:
            print("waiting for GPU memory", flush=True)
        time.sleep(5)


wait_gpu(2500)


def T(a):
    return torch.as_tensor(np.asarray(a, np.float32), device=DEV)


def grid(x0, x1, y0, y1, step):
    nx, ny = int(round((x1 - x0) / step)) + 1, int(round((y1 - y0) / step)) + 1
    x = x0 + torch.arange(nx, device=DEV, dtype=torch.float32) * step
    y = y0 + torch.arange(ny, device=DEV, dtype=torch.float32) * step
    return x[None, :].expand(ny, nx), y[:, None].expand(ny, nx)


def sstep(a, b, x):
    if torch.is_tensor(x):
        t = ((x - a) / (b - a)).clamp(0, 1)
    else:
        t = np.clip((np.asarray(x) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def smin(a, b, k):
    h = (0.5 + 0.5 * (b - a) / k).clamp(0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def _hash(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 1274126177) & 0x7FFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0x7FFFFFFF
    h = ((h ^ (h >> 16)) * 1103515245 + 12345) & 0x7FFFFFFF
    return h ^ (h >> 11)


def perlin(x, y, scale, seed=0, chunk=512):
    """Gradient noise, about -1..1, feature size = scale metres."""
    out = torch.empty(x.shape, device=x.device)
    for a in range(0, x.shape[0], chunk):
        px, py = x[a:a + chunk] / scale, y[a:a + chunk] / scale
        fx, fy = torch.floor(px), torch.floor(py)
        ix, iy = fx.to(torch.int64), fy.to(torch.int64)
        u, v = px - fx, py - fy

        def g(ox, oy):
            t = _hash(ix + ox, iy + oy, seed).to(torch.float32) * (2 * math.pi / 2147483647.0) * 64
            return torch.cos(t) * (u - ox) + torch.sin(t) * (v - oy)
        su, sv = u * u * u * (u * (u * 6 - 15) + 10), v * v * v * (v * (v * 6 - 15) + 10)
        out[a:a + chunk] = lerp(lerp(g(0, 0), g(1, 0), su), lerp(g(0, 1), g(1, 1), su), sv) * 1.5
    return out


def fbm(x, y, scale, octaves=5, seed=0, gain=0.5, lac=2.03, ridged=False):
    s, amp, tot = 0, 1.0, 0.0
    for o in range(octaves):
        n = perlin(x, y, scale / lac ** o, seed + o * 17)
        if ridged:
            n = 1 - 2 * n.abs()
        s = s + n * amp
        tot += amp
        amp *= gain
    return s / tot


def catmull(pts, step=6.0, closed=False):
    """Centripetal-ish Catmull-Rom through the rows of pts (any number of columns), resampled evenly by the first two."""
    p = np.asarray(pts, np.float64)
    if closed:
        p = np.vstack([p[-1], p, p[0], p[1]])
    else:
        p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
        t = np.linspace(0, 1, 40, endpoint=False)[:, None]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    q = np.vstack(out + [p[-2:-1]])
    return resample(q, step)


def resample(q, step):
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))])
    n = max(2, int(round(s[-1] / step)) + 1)
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, q[:, k]) for k in range(q.shape[1])], 1)


def arclen(q):
    return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))])


def nearest(P, p):
    """Distance and index of the nearest of the points p for every row of P (brute force on the GPU)."""
    D, I = [], []
    c = max(1000, int(4e7 / len(p)))
    for a in range(0, len(P), c):
        q = P[a:a + c]
        dd = (q[:, None, 0] - p[None, :, 0]) ** 2 + (q[:, None, 1] - p[None, :, 1]) ** 2
        v, i = dd.min(1)
        D.append(torch.sqrt(v)); I.append(i)
    return torch.cat(D), torch.cat(I)


class PolyField:
    """Nearest point on an open polyline inside a band of +-margin: d (unsigned), side (+ = right of travel seen with
    +Y right), s (arc length). Outside the band d = big."""

    def __init__(self, q, x0, y0, step, shape, margin, group=0):
        q = np.asarray(q, np.float64)[:, :2]
        self.q = q
        S = arclen(q)
        self.len = S[-1]
        n = max(2, int(self.len / min(2.0, max(step, 0.75))) + 1)          # dense copy for the vertex search
        t = np.linspace(0, self.len, n)
        p = T(np.stack([np.interp(t, S, q[:, 0]), np.interp(t, S, q[:, 1])], 1))
        t = T(t)
        ny, nx = shape
        d = torch.full((ny * nx,), 1e6, device=DEV); s = torch.zeros(ny * nx, device=DEV); side = torch.zeros(ny * nx, device=DEV)
        k = max(1, int(round(16 / step)))
        if margin * 2 < step * max(shape):
            gy, gx = torch.meshgrid(torch.arange(0, ny, k, device=DEV), torch.arange(0, nx, k, device=DEV), indexing="ij")
            c = torch.stack([x0 + (gx.reshape(-1) + 0.5 * k) * step, y0 + (gy.reshape(-1) + 0.5 * k) * step], 1)
            dd, _ = nearest(c, p)
            keep = (dd < margin + k * step).reshape(gx.shape)
            mask = keep.repeat_interleave(k, 0).repeat_interleave(k, 1)[:ny, :nx]
            idx = torch.nonzero(mask.reshape(-1))[:, 0]
        else:
            idx = torch.arange(ny * nx, device=DEV)
        for a in range(0, len(idx), 2000000):
            j = idx[a:a + 2000000]
            P = torch.stack([x0 + (j % nx).float() * step, y0 + (j // nx).float() * step], 1)
            dd, ii = nearest(P, p)
            ok = dd < margin
            j, P, ii = j[ok], P[ok], ii[ok]
            bd = torch.full((len(j),), 1e9, device=DEV); bs = torch.zeros_like(bd); bc = torch.zeros_like(bd)
            for o in (-1, 0):
                i = (ii + o).clamp(0, n - 2)
                a0, b0 = p[i], p[i + 1] - p[i]
                L2 = (b0 * b0).sum(1).clamp(min=1e-12)
                r = P - a0
                tt = ((r * b0).sum(1) / L2).clamp(0, 1)
                e = r - b0 * tt[:, None]
                de = torch.sqrt((e * e).sum(1))
                m = de < bd
                bd = torch.where(m, de, bd); bs = torch.where(m, t[i] + tt * torch.sqrt(L2), bs)
                bc = torch.where(m, b0[:, 0] * r[:, 1] - b0[:, 1] * r[:, 0], bc)
            d[j], s[j], side[j] = bd, bs, torch.sign(bc)
        self.d, self.side, self.s = d.reshape(shape), side.reshape(shape), s.reshape(shape)

    def along(self, values, ss=None):
        """Piecewise linear function of arc length: values = [(s, v), ...] or an array sampled at the polyline points."""
        if ss is None:
            v = np.asarray(values, np.float64)
            ks, vs = v[:, 0], v[:, 1]
        else:
            ks, vs = ss, values
        t = np.linspace(0, self.len, 4096)
        lut = T(np.interp(t, ks, vs))
        f = (self.s / self.len * 4095).clamp(0, 4094.999)
        i = f.to(torch.int64)
        return lerp(lut[i], lut[i + 1], f - i)


def polygon_sdf(poly, x0, y0, step, shape):
    """Signed distance to a closed smooth polygon, negative inside."""
    p = np.asarray(poly, np.float64)
    q = np.vstack([p, p[:1]])
    area = 0.5 * np.sum(q[:-1, 0] * q[1:, 1] - q[1:, 0] * q[:-1, 1])
    f = PolyField(q, x0, y0, step, shape, 1e9)
    return -f.d * f.side * (1.0 if area > 0 else -1.0)


def gauss(h, sigma):
    """Separable Gaussian, sigma in cells; big sigmas work on a reduced copy."""
    if sigma < 0.3:
        return h
    if sigma > 12:
        k = int(sigma // 6)
        ny, nx = h.shape
        r = F.interpolate(h[None, None], size=(max(8, ny // k), max(8, nx // k)), mode="area")[0, 0]
        r = gauss(r, sigma / k)
        return F.interpolate(r[None, None], size=(ny, nx), mode="bicubic", align_corners=False)[0, 0]
    r = int(3 * sigma + 1)
    k = torch.exp(-0.5 * (torch.arange(-r, r + 1, device=h.device, dtype=torch.float32) / sigma) ** 2)
    k /= k.sum()
    t = F.pad(h[None, None], (r, r, r, r), mode="replicate")
    t = F.conv2d(t, k[None, None, None, :])
    return F.conv2d(t, k[None, None, :, None])[0, 0]


def bspline_w(f):
    f2, f3 = f * f, f * f * f
    return (1 - 3 * f + 3 * f2 - f3) / 6, (4 - 6 * f2 + 3 * f3) / 6, (1 + 3 * f + 3 * f2 - 3 * f3) / 6, f3 / 6


def sample(h, x0, y0, step, X, Y, mode="bilinear"):
    """Sample a grid at world positions (any shape)."""
    ny, nx = h.shape
    u = (X - x0) / step / (nx - 1) * 2 - 1
    v = (Y - y0) / step / (ny - 1) * 2 - 1
    sh = u.shape
    if u.dim() == 1:
        u, v = u[None], v[None]
    g = torch.stack([u, v], -1)[None].to(torch.float32)
    return F.grid_sample(h[None, None], g, mode=mode, padding_mode="border", align_corners=True)[0, 0].reshape(sh)


def upsample(h, k):
    """Grid of n points -> (n-1)*k+1 points, bicubic, aligned."""
    ny, nx = h.shape
    return F.interpolate(h[None, None], size=((ny - 1) * k + 1, (nx - 1) * k + 1), mode="bicubic", align_corners=True)[0, 0]


def grad(h, step):
    p = F.pad(h[None, None], (1, 1, 1, 1), mode="replicate")[0, 0]
    gx, gy = (p[1:-1, 2:] - p[1:-1, :-2]) / (2 * step), (p[2:, 1:-1] - p[:-2, 1:-1]) / (2 * step)
    return gx, gy


def slope(h, step):
    gx, gy = grad(h, step)
    return torch.sqrt(gx * gx + gy * gy)
