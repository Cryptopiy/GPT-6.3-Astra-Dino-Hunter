"""Backdrop: 24 km region at 24 -> 12 m and the twin peaks at 6 -> 3 m. Result: list of nested grids."""
import gc, glob, hashlib, math, os, time
import numpy as np, torch
import geo, tt
from tt import DEV, grid, fbm, smoothstep, blur, evolve, talus, resample, sample
from scipy.spatial import cKDTree


CACHE = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../../Work/world/cache")


def stage(name, src, fn):
    """runs fn once for the present text of the source files; tries again when the crowded machine has no memory for a moment"""
    d = os.path.dirname(os.path.abspath(__file__)); k = hashlib.md5("".join(open(d + "/" + s, encoding="utf-8").read() for s in src).encode()).hexdigest()[:10]
    p = f"{CACHE}/{name}_{k}.pt"; os.makedirs(CACHE, exist_ok=True); mv = lambda x: x.to(DEV) if torch.is_tensor(x) else x
    if os.path.exists(p): return [mv(x) for x in torch.load(p, weights_only=False)]
    for t in range(40):
        try: r = fn(); break
        except (MemoryError, torch.cuda.OutOfMemoryError): print(f"{name}: no memory, waiting ({t})", flush=True)
        gc.collect(); torch.cuda.empty_cache(); time.sleep(12)
    for q in glob.glob(f"{CACHE}/{name}_*.pt"): os.remove(q)
    torch.save([x.cpu() if torch.is_tensor(x) else x for x in r], p + ".tmp"); os.replace(p + ".tmp", p)
    return r


def T(a): return torch.as_tensor(np.asarray(a, np.float32), device=DEV)


def on_grid(fn, spec, coarse=8):
    """evaluate a smooth numpy function of (n,2) metres on a grid through a coarser one"""
    x0, y0, st, nx, ny = spec
    cs = (x0 - 2 * coarse * st, y0 - 2 * coarse * st, st * coarse, nx // coarse + 6, ny // coarse + 6)
    X, Y = np.meshgrid(cs[0] + cs[2] * np.arange(cs[3]), cs[1] + cs[2] * np.arange(cs[4]), indexing="ij")
    v = fn(np.stack([X.ravel(), Y.ravel()], 1)).reshape(X.shape)
    return resample(T(v), cs, spec)


def polyline_field(P, V, spec, maxd=1e9, k=1):
    """distance to a dense polyline and values V (n,m) at the nearest point"""
    x0, y0, st, nx, ny = spec
    if maxd < 1e8:                                                    # only the cells near the line
        c = max(1, int(maxd / st / 2)); m = np.zeros((nx // c + 2, ny // c + 2), np.uint8)
        q = np.floor((P - [x0, y0]) / st / c).astype(int); ok = (q >= -3).all(1) & (q[:, 0] < m.shape[0] + 3) & (q[:, 1] < m.shape[1] + 3); q = q[ok]
        for dx in range(-3, 4):
            for dy in range(-3, 4): m[np.clip(q[:, 0] + dx, 0, m.shape[0] - 1), np.clip(q[:, 1] + dy, 0, m.shape[1] - 1)] = 1
        idx = np.nonzero(m[np.arange(nx)[:, None] // c, np.arange(ny)[None] // c].ravel())[0]
        d0, i0 = cKDTree(P).query(np.stack([x0 + st * (idx // ny), y0 + st * (idx % ny)], 1), distance_upper_bound=maxd, workers=6)
        d = np.full(nx * ny, maxd, np.float32); i = np.zeros(nx * ny, np.int64); d[idx] = np.minimum(d0, maxd); i[idx] = np.minimum(i0, len(P) - 1)
        return T(d.reshape(nx, ny)), [T(v[i].reshape(nx, ny)) for v in V]
    X, Y = np.meshgrid(x0 + st * np.arange(nx), y0 + st * np.arange(ny), indexing="ij")
    d, i = cKDTree(P).query(np.stack([X.ravel(), Y.ravel()], 1), workers=6)
    i = np.minimum(i, len(P) - 1)
    return T(d.reshape(nx, ny)).clamp_max(maxd), [T(v[i].reshape(nx, ny)) for v in V]


def river_line(step=2.0):
    Q, s = geo.spline(geo.RIVER, step)
    a = np.argmin(np.hypot(Q[:, 0] - 1400, Q[:, 1] - 1322)); b = np.argmin(np.hypot(Q[:, 0] + 250, Q[:, 1] + 58))
    kz = np.array(geo.RIVER_KNOTS_Z); t = (s - s[a]) / (s[b] - s[a])
    from scipy.interpolate import PchipInterpolator
    z = np.where(t < 0, 34 + (s[a] - s) * 0.0125, PchipInterpolator(kz[:, 0], kz[:, 1], extrapolate=False)(np.clip(t, 0, 1)))
    return Q, s, z, a, b


def outlet_line(step=2.0):
    Q, s = geo.spline(geo.OUTLET, step)
    i = [np.argmin(np.hypot(*(Q - p).T)) for p in geo.OUTLET]
    return Q, s, np.minimum.accumulate(np.interp(s, s[i], geo.OUTLET_Z))


def lake_sdf(spec, maxd=1e9):
    """signed distance to the smooth outline, negative in water"""
    import cv2
    if spec[2] < 2.9:
        c = (spec[0] - 12, spec[1] - 12, 3.0, int(spec[2] * spec[3] / 3) + 10, int(spec[2] * spec[4] / 3) + 10)
        return resample(lake_sdf(c), c, spec)
    x0, y0, st, nx, ny = spec
    L = geo.closed_spline(geo.LAKE, 1.0)
    d, _ = polyline_field(L, [], spec, maxd)
    m = np.zeros((nx, ny), np.uint8)
    cv2.fillPoly(m, [np.round(np.stack([(L[:, 1] - y0) / st, (L[:, 0] - x0) / st], 1) * 256).astype(np.int32)], 1, shift=8)
    return torch.where(T(m) > 0, -d, d)


def smax(a, b, k):
    h = (0.5 + 0.5 * (a - b) / k).clamp(0, 1)
    return torch.lerp(b, a, h) + k * h * (1 - h)


def peaks_env(spec, base):
    """alpine skeleton: crest and buttresses with concave flanks"""
    X, Y = grid(*spec)
    # warp the plan so ribs are not straight; keep the crest itself in place
    wx = 38 * fbm(X, Y, 420, 3, 71) + 12 * fbm(X, Y, 110, 2, 72); wy = 38 * fbm(X, Y, 420, 3, 73) + 12 * fbm(X, Y, 110, 2, 74)
    out = None
    x0, y0, st, nx, ny = spec
    P0 = np.stack([(X + wx).cpu().numpy().ravel(), (Y + wy).cpu().numpy().ravel()], 1); P1 = np.stack([X.cpu().numpy().ravel(), Y.cpu().numpy().ravel()], 1)
    for i, R in enumerate(geo.peak_ridges()):
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(R[:, :2], axis=0).T))]
        u = np.arange(0, s[-1], 6.0)
        Q = np.stack([np.interp(u, s, R[:, j]) for j in range(3)], 1)
        rng = np.random.default_rng(100 + i)
        if i:  # teeth along the ribs
            n = np.convolve(rng.standard_normal(len(Q) + 40), np.hanning(9), "same")[20:len(Q) + 20]; Q[:, 2] += n * 5
        d, j = cKDTree(Q[:, :2]).query(P1 if i == 0 else P0, workers=6)
        e = T(Q[j, 2].reshape(nx, ny)); d = T(d.reshape(nx, ny))
        H, Ls = (650, 255) if i == 0 else (430, 150)                  # steep walls above, aprons of 22 degrees below
        h = e - H * (1 - torch.exp(-d / Ls)) - 0.44 * d
        out = h if out is None else smax(out, h, 14.0)
    return smax(out, base, 45.0)


def sky_fix(h, spec, fine=True, strength=1.0):
    """scale the high ground by azimuth (from the view Lake) so that the skyline equals Style/01"""
    X, Y = grid(*spec)
    dx, dy = X - geo.CAM[0], Y - geo.CAM[1]
    d = torch.hypot(dx, dy); az = torch.rad2deg(torch.atan2(dy, dx)) % 360
    t = (h - geo.CAM[2]) / d
    n = 420; lo, hi = 178.0, 217.0
    b = ((az - lo) / (hi - lo) * n).long(); ok = (b >= 0) & (b < n) & (d > 4000) & (d < 7000)
    cur = torch.full((n,), -1.0, device=DEV).scatter_reduce_(0, b[ok], t[ok], "amax").cpu().numpy()
    azc = lo + (np.arange(n) + 0.5) * (hi - lo) / n
    want = np.interp(azc, geo.SKY_AZ, geo.SKY_TAN)
    r = np.clip(want / np.maximum(cur, 0.02), 0.7, 1.35); r[cur < 0.7 * want] = 1                  # the crest lies outside this grid
    from scipy.ndimage import gaussian_filter1d
    r = 1 + (gaussian_filter1d(r, 1.6 if fine else 4) - 1) * strength
    e = np.minimum(1, np.minimum(azc - 181, 215.5 - azc) / 3).clip(0, 1); r = 1 + (r - 1) * e
    # broad corrections lift the whole mountain, the fine ones only touch the crest itself (else they cut stripes along the lines of sight)
    broad = gaussian_filter1d(r, 14); near = r / broad
    dc = np.interp(azc, geo.CREST_D[:, 0], geo.CREST_D[:, 1]); bo = b[ok]; m = t[ok] > T(cur)[bo] - 1e-6
    dd = np.zeros(n); dd[bo[m].cpu().numpy()] = d[ok][m].cpu().numpy(); dc = np.where((dd > 0) & (cur > 0.7 * want), dd, dc)
    from scipy.ndimage import median_filter
    dc = gaussian_filter1d(median_filter(dc, 9), 1.5)
    L = lambda v: tt.sample(T(np.stack([v, v], 1)), (lo + (hi - lo) / n / 2, 0, (hi - lo) / n, n, 2), az, torch.zeros_like(az))
    w = smoothstep(300, 680, h) * smoothstep(3900, 4600, d) * (1 - smoothstep(6900, 7600, d))
    c = torch.exp(-((d - L(dc)).abs() / 90) ** 1.5)
    rt = (1 + (L(broad) - 1) * w) * (1 + (L(near) - 1) * c)
    okv = cur > 0.7 * want; okv[:60] = okv[-60:] = False; err = np.degrees(np.arctan(want) - np.arctan(cur))[okv]
    return h * rt, float(np.abs(err).mean())




SRC = ("far.py", "geo.py", "tt.py")


def build(q=1.0, log=print):
    """q=1 full, 0.5 preview. Nested grids, coarse first; every stage is cached in Work/world/cache"""
    t0 = time.time(); tag = "" if q >= 1 else "half_"
    st = 24.0 if q >= 1 else 48.0; n = int(24576 / st) + 1; S0 = (-12288.0, -12288.0, st, n, n)
    h, = stage(tag + "far0", SRC, lambda: [far0(S0, log)]); log(f"far {st} m: {time.time()-t0:.1f} s, max {h.max():.0f}")
    st1 = st / 2; n1 = (n - 1) * 2 + 1; S1 = (S0[0], S0[1], st1, n1, n1)
    h1, = stage(tag + "far1", SRC, lambda: [far1(h, S0, S1)]); log(f"far {st1} m: {time.time()-t0:.1f} s")
    half = 2496.0; st2 = 6.0 if q >= 1 else 12.0; n2 = int(2 * half / st2) + 1; S2 = (-5750 - half, -2350 - half, st2, n2, n2)
    h2, = stage(tag + "pk1", SRC, lambda: [peaks(h1, S1, S2, 3, log)]); grids = [(h1, S1), (h2, S2)]
    if q >= 1:
        n3 = int(2800 / 3) + 1; S3 = (-5350 - 1400.0, -2350 - 1400.0, 3.0, n3, n3)
        h3, = stage("pk2", SRC, lambda: [peaks(h2, S2, S3, 4, log)]); grids.append((h3, S3))
    log(f"peaks: {time.time()-t0:.1f} s")
    return grids


def far0(S0, log):
    st = S0[2]
    X, Y = grid(*S0)
    P = np.vstack([geo.CTRL, geo.FAR])
    env = on_grid(geo.envelope(P), S0, max(2, int(96 / st)))
    RQ, Rs, Rz, ia, ib = river_line(); OQ, Os, Oz = outlet_line()
    dr, (zr,) = polyline_field(RQ, [Rz], S0); do, (zo,) = polyline_field(OQ, [Oz], S0); dl = lake_sdf(S0)
    R = torch.hypot(X, Y)
    out = smoothstep(1500, 3800, R)
    wx = 500 * fbm(X, Y, 3500, 3, 1); wy = 500 * fbm(X, Y, 3500, 3, 2)
    big = fbm(X + wx, Y + wy, 3400, 5, 3, ridged=True) - 0.35
    mid = fbm(X + 0.4 * wx, Y + 0.4 * wy, 900, 4, 4)
    # keep the front between lake and peaks calm: layered hills below the line of sight
    az = torch.rad2deg(torch.atan2(Y - geo.CAM[1], X - geo.CAM[0])) % 360; dc = torch.hypot(X - geo.CAM[0], Y - geo.CAM[1])
    front = smoothstep(178, 186, az) * (1 - smoothstep(216, 226, az)) * (1 - smoothstep(4300, 5200, dc))
    amp = out * (1 - 0.8 * front)
    env = env + amp * (520 * big + 120 * mid) + (1 - out) * 10 * mid + front * out * 45 * mid
    env = torch.maximum(env, 4 + 0.05 * torch.minimum(torch.minimum(dr, do), dl.clamp_min(0)).clamp_max(2000))
    PK = geo.peak_ridges()
    pm = dc.new_zeros(1)
    env = peaks_env(S0, env)
    al = smoothstep(700, 1000, env); wx, wy = 60 * fbm(X, Y, 500, 2, 61), 60 * fbm(X, Y, 500, 2, 62)
    env = env + al * (0.34 * 460 * (tt.crag(X + wx, Y + wy, 460, 1) - 0.45) + 0.34 * 200 * (tt.crag(X + wx, Y + wy, 200, 2) - 0.45))
    h = env + 6 * fbm(X, Y, 200, 3, 5)
    fixed = (dl < 0) | (dr < st) | (do < st); z = torch.where(dr < st, zr, torch.where(do < st, zo, torch.full_like(zr, -1.0)))
    border = torch.zeros_like(fixed); border[0] = border[-1] = True; border[:, 0] = border[:, -1] = True
    h = torch.where(border & ~fixed, env * 0.55, torch.where(fixed, z, h)); fx = fixed | border
    hard = (0.75 + 0.25 * fbm(X, Y, 700, 3, 6)) * (1 - 0.95 * smoothstep(560, 880, env))
    tm = 0.62 + 1.2 * smoothstep(620, 950, env)
    h = evolve(h, st, env, fx, 45, 0.055, relax=0.12, sigma=260, diff=0.06 * (1 - 0.9 * smoothstep(600, 850, env)), tan_max=tm, hard=hard.clamp(0.03, 2), seed=1)
    h, e = sky_fix(h, S0, False)
    log(f"  sky error {e:.2f} deg")
    return h


def far1(h, S0, S1):
    st1 = S1[2]; RQ, Rs, Rz, ia, ib = river_line(); OQ, Os, Oz = outlet_line()
    h1 = resample(blur(h, 1.0), S0, S1); X, Y = grid(*S1)
    rock = smoothstep(560, 900, h1)
    h1 = h1 + (1 - rock) * 4 * fbm(X, Y, 130, 3, 8) + rock * 0.36 * 95 * (tt.crag(X, Y, 95, 3) - 0.45)
    dr, (zr,) = polyline_field(RQ, [Rz], S1, 150.0); do, (zo,) = polyline_field(OQ, [Oz], S1, 150.0); dl = lake_sdf(S1, 150.0)
    fixed = (dl < 0) | (dr < st1 * 1.5) | (do < st1 * 1.5); z = torch.where(dr < st1 * 1.5, zr, torch.where(do < st1 * 1.5, zo, torch.full_like(zr, -1.0)))
    border = torch.zeros_like(fixed); border[0] = border[-1] = True; border[:, 0] = border[:, -1] = True
    h1 = torch.where(fixed, z, h1)
    h1 = evolve(h1, st1, h1.clone(), fixed | border, 10, 0.03, relax=0.0, diff=0.05 * (1 - rock), tan_max=0.62 + 1.4 * rock, hard=(0.6 + 0.5 * fbm(X, Y, 400, 3, 9)) * (1 - 0.95 * rock), seed=2)
    return h1


def peaks(h0, s0, s1, seed, log):
    st = s1[2]
    h = resample(blur(h0, 1.3), s0, s1); X, Y = grid(*s1); base = resample(h0, s0, s1)
    edge = torch.minimum(torch.minimum(X - X[0, 0], X[-1, 0] - X), torch.minimum(Y - Y[0, 0], Y[0, -1] - Y)) / (s1[2] * s1[3])
    ew = smoothstep(0.0, 0.1, edge)
    b = blur(h, 90 / st); gx = torch.zeros_like(h); gy = torch.zeros_like(h)
    gx[1:-1] = (b[2:] - b[:-2]) / (2 * st); gy[:, 1:-1] = (b[:, 2:] - b[:, :-2]) / (2 * st)
    g = torch.hypot(gx, gy).clamp_min(1e-3); ux, uy = gx / g, gy / g
    steep = smoothstep(0.45, 0.95, g); rock = smoothstep(600, 850, h)
    # broken rock: pyramids in several sizes, larger on the walls; cracks follow the fall line
    wx, wy = 0.6 * st * 8 * fbm(X, Y, st * 22, 2, 40 + seed), 0.6 * st * 8 * fbm(X, Y, st * 22, 2, 41 + seed)
    for wl, k in ((st * 11, 0.36), (st * 5, 0.30)):
        h = h + ew * rock * (0.25 + 0.75 * steep) * k * wl * (tt.crag(X + wx, Y + wy, wl, 42 + seed) - 0.45)
    h = h + ew * (1 - rock) * 0.12 * st * fbm(X, Y, st * 14, 3, 48 + seed)
    fx = torch.zeros_like(h, dtype=torch.bool); fx[0] = fx[-1] = True; fx[:, 0] = fx[:, -1] = True
    a0 = torch.zeros_like(h)
    tm = 0.60 + 1.5 * rock * steep + 0.15 * rock
    hard = (0.55 + 0.9 * fbm(X, Y, 150, 3, 47 + seed)).clamp(0.08, 1.6) * (1 - 0.93 * rock)
    h = evolve(h, st, None, fx, 14 if st > 4 else 8, 0.016 * st / 6, relax=0.0, diff=0.03, tan_max=tm, hard=hard, seed=seed, talus_iters=6)
    # screes: loose material below the walls is smooth and lies at the angle of repose
    scree = rock * (1 - steep)
    h = torch.lerp(h, blur(h, 24 / st), 0.8 * scree)
    h = blur(h, 0.6)
    for _ in range(5):
        h, e = sky_fix(h, s1, True)
    log(f"  peaks {st} m sky error {sky_fix(h, s1, True)[1]:.2f} deg")
    return torch.lerp(base, h, ew)


if __name__ == "__main__":
    import sys
    g = build(0.5 if "half" in sys.argv else 1.0)
    torch.save([(a.cpu(), s) for a, s in g], "Work/world/far.pt")
