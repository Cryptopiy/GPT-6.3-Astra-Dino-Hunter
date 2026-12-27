"""Torch tools for terrain: noise, flow routing by pointer doubling, implicit stream-power erosion, talus, fills.
All fields are tensors indexed [ix, iy] (x = north, y = east), metres."""
import math, torch, torch.nn.functional as F

DEV = "cuda" if torch.cuda.is_available() else "cpu"


def grid(x0, y0, step, nx, ny):
    x = x0 + step * torch.arange(nx, device=DEV, dtype=torch.float32)
    y = y0 + step * torch.arange(ny, device=DEV, dtype=torch.float32)
    return x[:, None].expand(nx, ny), y[None, :].expand(nx, ny)


def _hash(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 1274126177) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    h = ((h ^ (h >> 16)) * 2246822519) & 0xffffffff
    return h ^ (h >> 15)


def perlin(x, y, seed=0):
    """gradient noise, about -1..1"""
    xi, yi = torch.floor(x), torch.floor(y)
    fx, fy = x - xi, y - yi
    xi, yi = xi.long(), yi.long()
    u = fx * fx * fx * (fx * (fx * 6 - 15) + 10); v = fy * fy * fy * (fy * (fy * 6 - 15) + 10)

    def g(dx, dy):
        a = _hash(xi + dx, yi + dy, seed).float() * (2 * math.pi / 4294967296.0)
        return torch.cos(a) * (fx - dx) + torch.sin(a) * (fy - dy)
    return 1.5 * torch.lerp(torch.lerp(g(0, 0), g(1, 0), u), torch.lerp(g(0, 1), g(1, 1), u), v)


def fbm(x, y, wl, octaves=5, seed=0, gain=0.5, lac=2.03, ridged=False):
    """wl = wavelength in metres of the first octave. Result about -1..1 (ridged: 0..1)."""
    s = torch.zeros_like(x); a, n = 1.0, 0.0; w = 1.0
    c, sn = math.cos(0.65), math.sin(0.65)
    x = x / wl; y = y / wl
    for i in range(octaves):
        p = perlin(x, y, seed * 131 + i)
        if ridged:
            p = (1 - p.abs()).clamp(0, 1) ** 2
            s = s + a * p * w; w = (p * 1.6).clamp(0, 1)
        else:
            s = s + a * p
        n += a; a *= gain
        x, y = lac * (c * x - sn * y) + 17.3, lac * (sn * x + c * y) - 9.1
    return s / n


def crag(x, y, wl, seed=0, steep=0.9):
    """broken rock: upper envelope of random tilted pyramids, one per cell of size wl. About 0..1 (times wl gives metres)"""
    x = x / wl; y = y / wl; ix, iy = torch.floor(x).long(), torch.floor(y).long(); best = torch.full_like(x, -9.0)
    k = 1.0 / 4294967296.0
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            cx, cy = ix + dx, iy + dy
            r = [_hash(cx, cy, seed * 17 + j).float() * k for j in range(5)]
            px, py = x - (cx + r[0]), y - (cy + r[1])
            a = r[2] * 6.2832; c, s = torch.cos(a), torch.sin(a)
            u, v = c * px + s * py, -s * px + c * py
            best = torch.maximum(best, 0.8 * r[3] - steep * torch.maximum(u.abs() * (0.7 + 0.8 * r[4]), v.abs()) + 0.35 * u)
    return (best + 0.35).clamp_min(-0.5)


def smoothstep(a, b, x):
    t = ((x - a) / (b - a)).clamp(0, 1)
    return t * t * (3 - 2 * t)


def blur(h, sigma):
    """gaussian, sigma in cells; big sigmas run on a reduced grid"""
    if sigma < 0.3: return h
    k = max(1, int(sigma / 4))
    t = h[None, None]
    if k > 1:
        n0 = t.shape[-2:]
        px = (-n0[0]) % k; py = (-n0[1]) % k
        t = F.avg_pool2d(F.pad(t, (0, py, 0, px), mode="replicate"), k)
        t = _gauss(t, sigma / k)
        t = F.interpolate(t, scale_factor=k, mode="bicubic", align_corners=False)[..., :n0[0], :n0[1]]
        return _gauss(t, 0.6 * k)[0, 0]                         # removes the knots of the reduced grid
    return _gauss(t, sigma)[0, 0]


def _gauss(t, s):
    r = min(int(math.ceil(3 * s)), min(t.shape[-2:]) - 1)
    x = torch.arange(-r, r + 1, device=t.device, dtype=t.dtype)
    w = torch.exp(-0.5 * (x / s) ** 2); w = w / w.sum()
    t = F.conv2d(F.pad(t, (0, 0, r, r), mode="replicate"), w.view(1, 1, -1, 1))
    return F.conv2d(F.pad(t, (r, r, 0, 0), mode="replicate"), w.view(1, 1, 1, -1))


def resample(h, src, dst, mode="bicubic"):
    """src/dst = (x0, y0, step, nx, ny). Samples h (on src) at the nodes of dst."""
    x = dst[0] + dst[2] * torch.arange(dst[3], device=h.device, dtype=torch.float32)
    y = dst[1] + dst[2] * torch.arange(dst[4], device=h.device, dtype=torch.float32)
    gx = (x - src[0]) / src[2] / (src[3] - 1) * 2 - 1
    gy = (y - src[1]) / src[2] / (src[4] - 1) * 2 - 1
    g = torch.stack(torch.meshgrid(gx, gy, indexing="ij"), -1)[..., [1, 0]][None]
    return F.grid_sample(h[None, None], g, mode=mode, padding_mode="border", align_corners=True)[0, 0]


def sample(h, src, x, y, mode="bilinear"):
    gx = (x - src[0]) / src[2] / (src[3] - 1) * 2 - 1
    gy = (y - src[1]) / src[2] / (src[4] - 1) * 2 - 1
    sh = x.shape
    g = torch.stack([gy.reshape(-1), gx.reshape(-1)], -1)[None, None]
    return F.grid_sample(h[None, None], g, mode=mode, padding_mode="border", align_corners=True).reshape(sh)


def minpool(w):
    return -F.max_pool2d(-w[None, None], 3, 1, 1)[0, 0]


def fill(h, outlet, eps=1e-3, levels=4):
    """depression filling (parallel Planchon-Darboux with a coarse start). outlet: bool mask of cells that drain away."""
    def run(h, out, w):
        w = torch.where(out, h, w)
        for it in range(20000):
            w2 = torch.maximum(h, torch.minimum(w, minpool(w) + eps))
            w2 = torch.where(out, h, w2)
            if it % 48 == 47 and not (w2 < w - 1e-6).any():
                return w2
            w = w2
        return w
    if levels > 0 and min(h.shape) > 160:
        px, py = h.shape[0] % 2, h.shape[1] % 2
        hp = F.pad(h[None, None], (0, py, 0, px), mode="replicate")
        op = F.pad(outlet[None, None].float(), (0, py, 0, px), mode="replicate")
        hc = F.max_pool2d(hp, 2)[0, 0]; oc = F.max_pool2d(op, 2)[0, 0] > 0.5
        wc = fill(hc, oc, eps * 2, levels - 1)
        w = F.interpolate(wc[None, None], scale_factor=2, mode="nearest")[0, 0, :h.shape[0], :h.shape[1]] + eps * 4
        w = F.max_pool2d(w[None, None], 3, 1, 1)[0, 0]
        w = torch.maximum(w, h)
    else:
        w = torch.full_like(h, 1e6)
    return run(h, outlet, w)


OFF = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def shift(h, dx, dy, v=1e9):
    """value of the neighbour at (+dx, +dy)"""
    r = torch.full_like(h, v)
    nx, ny = h.shape
    xs = slice(max(0, -dx), nx - max(0, dx)); ys = slice(max(0, -dy), ny - max(0, dy))
    xt = slice(max(0, dx), nx - max(0, -dx)); yt = slice(max(0, dy), ny - max(0, -dy))
    r[xs, ys] = h[xt, yt]
    return r


def receivers(w, outlet, step, rnd=0.0, gen=None):
    """steepest (optionally randomised) D8 receiver. Returns flat receiver index (n = none) and distance to it"""
    nx, ny = w.shape; n = nx * ny
    idx = torch.arange(n, device=w.device).view(nx, ny)
    best = torch.full_like(w, -1e9) if rnd > 0 else torch.zeros_like(w); r = torch.full((nx, ny), n, device=w.device); dist = torch.full_like(w, step)
    for dx, dy in OFF:
        d = step * math.hypot(dx, dy)
        s = (w - shift(w, dx, dy)) / d
        if rnd > 0:                                    # random choice with probability ~ slope^(1/rnd): no grid directions in the valleys
            s = torch.where(s > 0, torch.log(s.clamp_min(1e-12)) / rnd - torch.log(-torch.log(torch.rand(w.shape, device=w.device, generator=gen).clamp(1e-9, 1 - 1e-7))), torch.full_like(s, -1e9))
        m = s > best
        best = torch.where(m, s, best); r = torch.where(m, idx + dx * ny + dy, r); dist = torch.where(m, torch.full_like(dist, d), dist)
    r = torch.where(outlet, torch.full_like(r, n), r)
    return r.reshape(-1), dist


def accumulate(r, src):
    """sum of src over all upstream cells (itself included), by pointer doubling"""
    n = r.numel()
    r = torch.cat([r, torch.tensor([n], device=r.device)])
    s = torch.cat([src.reshape(-1).double(), torch.zeros(1, device=r.device, dtype=torch.double)])
    for _ in range(18):
        add = torch.zeros_like(s).index_add_(0, r, s); add[n] = 0
        s[n] = 0
        s = s + add
        r = r[r]
        if (r == n).all(): break
    return s[:n].float().view(src.shape)


def implicit(h, r, f):
    """h_i = (h_i + f_i h_r) / (1 + f_i) solved along the whole tree"""
    n = r.numel()
    rr = torch.cat([r, torch.tensor([n], device=r.device)])
    fl = torch.where(r < n, f.reshape(-1), torch.zeros_like(f.reshape(-1))).double()
    a = torch.cat([h.reshape(-1).double() / (1 + fl), torch.zeros(1, device=r.device, dtype=torch.double)])
    b = torch.cat([fl / (1 + fl), torch.zeros(1, device=r.device, dtype=torch.double)])
    for _ in range(18):
        a = a + b * a[rr]; b = b * b[rr]; rr = rr[rr]
        if (rr == n).all(): break
    return a[:n].float().view(h.shape)


def talus(h, step, tan_max, iters=30, k=0.36, fixed=None):
    """thermal erosion: material above the critical slope slides to the lower neighbours (mass conserving)"""
    for _ in range(iters):
        ex = []; tot = torch.zeros_like(h); mx = torch.zeros_like(h)
        for dx, dy in OFF:
            d = step * math.hypot(dx, dy)
            e = (h - shift(h, dx, dy) - tan_max * d).clamp_min(0)
            ex.append(e); tot += e; mx = torch.maximum(mx, e)
        out = k * 0.5 * mx
        w = torch.where(tot > 0, out / tot.clamp_min(1e-9), torch.zeros_like(h))
        dh = -out * (tot > 0)
        for (dx, dy), e in zip(OFF, ex):
            dh += shift(e * w, -dx, -dy, 0.0)
        h = h + dh if fixed is None else torch.where(fixed, h, h + dh)
    return h


def slope_deg(h, step):
    gx = torch.zeros_like(h); gy = torch.zeros_like(h)
    gx[1:-1] = (h[2:] - h[:-2]) / (2 * step); gy[:, 1:-1] = (h[:, 2:] - h[:, :-2]) / (2 * step)
    gx[0] = gx[1]; gx[-1] = gx[-2]; gy[:, 0] = gy[:, 1]; gy[:, -1] = gy[:, -2]
    return torch.rad2deg(torch.atan(torch.hypot(gx, gy))), gx, gy


def evolve(h, step, env, outlet, steps, c, m=0.42, relax=0.15, sigma=200.0, diff=0.15, tan_max=0.75, hard=None, seed=0, area0=None, talus_iters=4, wmax=None):
    """landscape evolution. env = wanted large scale height; outlet = fixed base level cells (river, lake, border).
    c = erosion strength per step (F = c * A^m / dist, A in m2). Fields hard, tan_max may be tensors."""
    g = torch.Generator(device=h.device); g.manual_seed(seed)
    a = torch.full_like(h, step * step)
    if area0 is not None: a = a + area0
    for i in range(steps):
        if i % 4 == 0 or i == steps - 1:
            h = torch.where(outlet, h, fill(h, outlet))
        w = h
        r, d = receivers(w, outlet, step, 0.4, g)
        A = accumulate(r, a)
        f = c * A ** m / d
        if hard is not None: f = f * hard
        h2 = implicit(h, r, f)
        if torch.is_tensor(diff) or diff > 0:
            lap = -4 * h2 + shift(h2, 1, 0, 0) + shift(h2, -1, 0, 0) + shift(h2, 0, 1, 0) + shift(h2, 0, -1, 0)
            lap[0] = lap[-1] = 0; lap[:, 0] = lap[:, -1] = 0
            h2 = h2 + diff * lap
        if relax > 0:
            h2 = h2 + relax * (blur(env, sigma / step) - blur(h2, sigma / step))
        h = torch.where(outlet, h, h2)
        if talus_iters: h = talus(h, step, tan_max, talus_iters, fixed=outlet)
    return h
