"""The playable square: 6 -> 3 -> 1.5 m landscape evolution, then exact river, lake, streams, trails and micro relief at 0.75 m."""
import math, time, numpy as np, torch
from scipy.ndimage import gaussian_filter1d, gaussian_filter
from scipy.spatial import cKDTree
import geo, tt, far
from tt import DEV, grid, fbm, perlin, smoothstep, blur, evolve, talus, resample, sample
from far import T, smax

M = 1824.0  # half size of the refined area (the border ring blends into the far field)


def spec(step, half=M):
    n = int(round(2 * half / step)) + 1
    return (-half, -half, step, n, n)


# ------------------------------------------------------------------ river line with everything that depends on s
def river():
    Q, s = geo.spline(geo.RIVER, 2.0)
    k = geo.curvature(Q, 2.0, 14)
    _, _, z0, a, b = far.river_line(2.0)
    kn = np.clip(np.abs(k) * 105, 0, 1)
    pool = gaussian_filter1d(np.roll(kn, 9), 9)                      # pools sit a little below the bend apex
    pool = np.clip((pool - 0.25) / 0.5, 0, 1); pool = pool * pool * (3 - 2 * pool)
    # steps of the water surface: steep riffles, almost flat pools, same mean profile
    w = 0.25 + 1.6 * (1 - pool)
    slope = -np.gradient(gaussian_filter1d(z0, 25)); slope = np.maximum(slope, 0)
    fall = slope * w; L = 160
    fall *= gaussian_filter1d(slope, L) / np.maximum(gaussian_filter1d(fall, L), 1e-9)
    z = np.cumsum(-fall[::-1])[::-1]; z = -np.cumsum(fall); z = z - z[b]; z = z * (z0[a] / z[a])
    z[b - 8:] = 0; z = np.maximum(np.minimum.accumulate(z), 0)
    rng = np.random.default_rng(5)

    def n1(scale, seed):
        r = np.random.default_rng(seed).standard_normal(len(s) + 400); g = gaussian_filter1d(r, scale)[200:-200]; return g / g.std()
    W = 20.5 + 3.2 * n1(45, 1) + 3.0 * pool; WL = W + 1.6 * n1(12, 2); WR = W + 1.6 * n1(12, 3)
    isl = []
    for (x, y), off, hl, hw, h in ISLANDS:
        i = np.argmin(np.hypot(Q[:, 0] - x, Q[:, 1] - y)); isl.append((s[i], off, hl, hw, h))
        g = np.exp(-((s - s[i]) / (hl * 1.05)) ** 2) * hw * 0.95
        WL += g * (0.5 - 0.5 * np.sign(off) * min(1, abs(off) / 8)); WR += g * (0.5 + 0.5 * np.sign(off) * min(1, abs(off) / 8))
    can = np.clip((Q[:, 0] + Q[:, 1] - 2690) / 90, 0, 1)               # canyon at the north-east gap: narrow and deep
    for w_ in (WL, WR): w_[:] = np.clip(w_, 13, 40) * (1 - can) + 10.5 * can
    mouth = np.clip((s - s[b] + 70) / 90, 0, 1); WL += 8 * mouth; WR += 8 * mouth
    return dict(Q=Q, s=s, k=gaussian_filter1d(k, 6), z=z, pool=pool, WL=gaussian_filter1d(WL, 3), WR=gaussian_filter1d(WR, 3), a=a, b=b, isl=isl, can=can, mouth=mouth)


ISLANDS = [  # near point, offset to the right bank, half length, half width, height above water
    ((702, 690), 6, 33, 7, 0.42), ((640, 630), -8, 24, 6, 0.35), ((556, 556), 7, 41, 10, 0.75), ((452, 572), -4, 17, 5, 0.30), ((326, 480), 6, 46, 12, 0.85), ((222, 352), -8, 20, 6, 0.40), ((66, 236), 3, 30, 8, 0.55),
    ((880, 660), -6, 38, 9, 0.65), ((1130, 938), 7, 27, 8, 0.50), ((1196, 1060), -3, 16, 5, 0.30)]
BLUFF = (796, 790, 80.0)


def line_coords(Q, s, sp, maxd):
    """per cell: signed offset (right of the flow positive), s (continuous), mask of cells closer than maxd"""
    x0, y0, st, nx, ny = sp
    X, Y = np.meshgrid(x0 + st * np.arange(nx, dtype=np.float32), y0 + st * np.arange(ny, dtype=np.float32), indexing="ij")
    P = np.stack([X.ravel(), Y.ravel()], 1)
    pad = maxd + 5; q = Q[(Q[:, 0] > x0 - pad) & (Q[:, 0] < x0 + st * nx + pad) & (Q[:, 1] > y0 - pad) & (Q[:, 1] < y0 + st * ny + pad)]
    if not len(q): return None
    # only cells near the line: coarse mask first
    c = max(1, int(maxd / st / 2)); m = np.zeros((nx // c + 2, ny // c + 2), bool)
    ii = ((q - [x0, y0]) / st / c)
    for dx in range(-3, 4):
        for dy in range(-3, 4):
            a = np.clip((ii[:, 0] + dx).astype(int), 0, m.shape[0] - 1); b = np.clip((ii[:, 1] + dy).astype(int), 0, m.shape[1] - 1); m[a, b] = True
    M_ = m[np.arange(nx)[:, None] // c, np.arange(ny)[None] // c].ravel(); idx = np.nonzero(M_)[0]
    d, i = cKDTree(Q).query(P[idx], workers=6); ok = d < maxd; idx, d, i = idx[ok], d[ok], i[ok]
    i0 = np.clip(i, 1, len(Q) - 2); t = Q[i0 + 1] - Q[i0 - 1]; t /= np.linalg.norm(t, axis=1, keepdims=True)
    v = P[idx] - Q[i]
    al = (v * t).sum(1); n = t[:, 0] * v[:, 1] - t[:, 1] * v[:, 0]
    return idx, np.sign(n) * d, np.interp(np.arange(len(s))[i] + al / (s[1] - s[0]), np.arange(len(s)), s)


def scatter(sp, idx, v, default):
    r = torch.full((sp[3] * sp[4],), float(default), device=DEV); r[torch.as_tensor(idx, device=DEV)] = T(v); return r.view(sp[3], sp[4])


def floodplain(R, sp):
    """wanted valley floor: mask 0..1 and height, from the river line and a smoothed valley axis"""
    if sp[2] < 1.4:
        c = (sp[0] - 9, sp[1] - 9, 1.5, int(sp[2] * sp[3] / 1.5) + 14, int(sp[2] * sp[4] / 1.5) + 14)
        return [resample(a, c, sp, "bilinear") for a in floodplain(R, c)]
    X, Y = grid(*sp)
    Q, s = R["Q"], R["s"]; wid = 260.0
    r = line_coords(Q, s, sp, wid); d = scatter(sp, r[0], np.abs(r[1]), wid); z = scatter(sp, r[0], np.interp(r[2], s, R["z"]), 0)
    can = scatter(sp, r[0], np.interp(r[2], s, R["can"]), 0)
    A = np.stack([gaussian_filter1d(Q[:, i], 130, mode="nearest") for i in (0, 1)], 1)
    r2 = line_coords(A, s, sp, wid); da = scatter(sp, r2[0], np.abs(r2[1]), wid)
    n = fbm(X, Y, 260, 3, 201); n2 = fbm(X, Y, 90, 2, 202)
    e = torch.minimum(d - (44 + 34 * n + 10 * n2) * (1 - can) - 13 * can, da - (100 + 75 * n + 12 * n2) * (1 - can) + 60 * can)
    b = torch.hypot(X - BLUFF[0], Y - BLUFF[1]) - BLUFF[2] - 6 * n2
    e = torch.maximum(e, -b) if True else e
    e = torch.where(d > wid - 2, torch.full_like(e, 99.0), e)
    zf = z + 1.25 + 0.35 * fbm(X, Y, 70, 3, 203) + 0.004 * (d - 25).clamp(0, 200)
    zf = torch.where(d > wid - 2, zf, blur(zf, 9 / sp[2])) if sp[2] < 3 else zf
    return e, zf, d, z


def build(FG, q=1.0, log=print):
    t0 = time.time()
    R = river(); OQ, Os, Oz = far.outlet_line()
    env_f = geo.envelope(geo.CTRL)
    h = None; prev = None
    for st, steps, c in ((6.0, 48, 0.075), (3.0, 10, 0.022), (1.5, 4, 0.008)):
        if q < 1 and st < 3: break
        sp = spec(st); X, Y = grid(*sp)
        fh = resample(FG[1 if False else 0][0], FG[0][1], sp)
        D = torch.minimum(1512 - X.abs(), 1512 - Y.abs())                   # distance to the border, negative outside
        ring = smoothstep(-300, -120, D)                                     # 0 at the outer edge: the far field
        dl = far.lake_sdf(sp); e, zf, dr, zr = floodplain(R, sp)
        ro = line_coords(OQ, Os, sp, 90.0); do = scatter(sp, ro[0], np.abs(ro[1]), 90); zo = scatter(sp, ro[0], np.interp(ro[2], Os, Oz), 0)
        gorge = (do < 7) & (dl > 0)
        flat = e < 0
        if h is None:
            env = far.on_grid(env_f, sp, 6)
            n = fbm(X + 60 * fbm(X, Y, 500, 2, 211), Y + 60 * fbm(X, Y, 500, 2, 212), 520, 5, 210)
            amp = 4 + 74 * smoothstep(18, 170, env)
            env = env + amp * n
            env = torch.maximum(env, 0.7 + 0.03 * torch.minimum(dl.clamp_min(0), dr))
            env = torch.lerp(fh, env, ring); h = env + 1.2 * fbm(X, Y, 40, 3, 213)
        else:
            h = resample(h, prev, sp); env = h.clone()
            h = h + ring * (0.22 * st) * fbm(X, Y, st * 16, 3, 214) * (1 + 2.0 * smoothstep(25, 40, tt.slope_deg(h, st)[0]))
        if st == 3.0:
            h, rimrock = rim(h, X, Y, D, dr, do, sp)
            h, ledrock = ledges(h, X, Y, sp)
        rockf = 0.0 if h is None or st > 3 else resample(torch.maximum(rimrock, ledrock), spec(3.0), sp)
        fixed = (dl < 0) | flat | gorge; border = torch.zeros_like(fixed); border[0] = border[-1] = True; border[:, 0] = border[:, -1] = True
        z = torch.where(dl < 0, torch.full_like(h, -0.5), torch.where(gorge, zo, zf))
        h = torch.where(fixed, z, h); fixed = fixed | border | (D < -290)
        hard = (0.75 + 0.6 * fbm(X, Y, 300, 3, 215)).clamp(0.2, 1.6) * (1 - 0.85 * rockf)
        tm = 0.55 + 0.35 * smoothstep(60, 220, h) + 1.8 * rockf
        # upstream area that enters the square from outside is small: ignore it
        h = evolve(h, st, env, fixed, steps, c, relax=0.14 if st == 6 else 0.0, sigma=170, diff={6.0: 0.24, 3.0: 0.18, 1.5: 0.08}[st], tan_max=tm, hard=hard, seed=20 + int(st), talus_iters=5)
        # soft toes where slopes meet the valley floor
        toe = smoothstep(30, 0, e.abs()) * (1 - smoothstep(-6, 0, -(torch.hypot(X - BLUFF[0], Y - BLUFF[1]) - BLUFF[2] - 25)))
        h = torch.lerp(h, blur(h, 9 / st), 0.8 * toe * (dl > 6))
        prev = sp
        log(f"near {st} m: {time.time()-t0:.1f} s  {h.min():.1f}..{h.max():.1f}")
    return dict(h=h, sp=prev, R=R, outlet=(OQ, Os, Oz), rock=resample(torch.maximum(rimrock, ledrock), spec(3.0), prev))


def rim_line(X, Y, D):
    """metres outward of the closed outer rock wall (0 = its middle)"""
    Dr = 1512 - ((X.abs() / 1512) ** 7 + (Y.abs() / 1512) ** 7) ** (1 / 7) * 1512                   # round corners
    return 60 - (torch.minimum(Dr, D) + 52 * fbm(X, Y, 520, 3, 221) + 16 * fbm(X, Y, 130, 3, 222)).clamp_min(0) - 4 * (torch.minimum(Dr, D) < 14)


def rim(h, X, Y, D, dr, do, sp):
    """rock walls below the border: nobody walks out of the bowl. A broken inner band and a closed one next to the border"""
    n = fbm(X, Y, 520, 3, 221); n2 = fbm(X, Y, 130, 3, 222); n3 = fbm(X, Y, 34, 3, 223); cr = tt.crag(X, Y, 17, 224) - 0.45
    Dr = 1512 - ((X.abs() / 1512) ** 7 + (Y.abs() / 1512) ** 7) ** (1 / 7) * 1512                   # round corners
    out = 1 - smoothstep(-60, -230, D)
    near = 1 - 0.9 * (1 - smoothstep(12, 26, torch.minimum(dr, do)))
    rock = torch.zeros_like(h); az = torch.rad2deg(torch.atan2(Y - geo.CAM[1], X - geo.CAM[0])) % 360
    front = smoothstep(176, 184, az) * (1 - smoothstep(213, 220, az)) * (X < -900)                 # calm forested ridge under the peaks in the view "Lake"
    for q, S, w, seed, gap in ((165 - (Dr + 105 * n + 38 * n2), 30, 14, 1, 1), (rim_line(X, Y, D), 32, 11, 2, 0)):
        S_ = S * (0.85 + 0.6 * fbm(X, Y, 240, 2, 230 + seed)).clamp(0.6, 1.4)
        if gap: S_ = S_ * smoothstep(-0.18, 0.12, fbm(X, Y, 330, 3, 236))
        S_ = S_ * (1 - (1.0 if gap else 0.3) * front)
        t = q / w + 0.7 * n3 + 1.1 * cr                                                       # grows outward
        h = h + S_ * smoothstep(-1, 1, t) * out * near
        rock = torch.maximum(rock, (1 - (t / 1.6) ** 2).clamp(0, 1) * out * (S_ / S).clamp(0, 1))
    return h, rock


def ledges(h, X, Y, sp):
    """ankylosaur country: broken benches and small cliffs, and rare outcrops elsewhere on steep ground"""
    sl, _, _ = tt.slope_deg(blur(h, 30 / sp[2]), sp[2])
    reg = torch.exp(-(torch.hypot(X + 680, Y - 680) / 360) ** 4)
    rock = torch.zeros_like(h)
    for H, seed, k in ((11.0, 1, 1.0), (6.0, 2, 0.6)):
        warp = 9 * fbm(X, Y, 170, 3, 240 + seed) + 0.05 * X - 0.03 * Y + 1.0 * fbm(X, Y, 18, 2, 243 + seed)
        p = (h + warp) / H; f = p - torch.floor(p)
        g = torch.where(f < 0.62, f * 0.45, 0.279 + (f - 0.62) * (0.721 / 0.38)); g = torch.where(f > 0.8, torch.minimum(0.279 + (f - 0.62) * 3.2, torch.ones_like(f)), torch.where(f > 0.62, 0.279 + (f - 0.62) * 3.2, g)).clamp(0, 1)
        m = smoothstep(-0.12, 0.22, fbm(X, Y, 130, 3, 246 + seed)) * smoothstep(7, 13, sl)
        m = m * torch.maximum(reg, 0.75 * smoothstep(0.15, 0.4, fbm(X, Y, 420, 2, 249)) * smoothstep(19, 27, sl)) * k
        h = h + (g - f) * H * m
        rock = torch.maximum(rock, m * ((f > 0.58) & (f < 0.9)).float())
    return h, blur(rock, 1.0)


# ------------------------------------------------------------------ exact water shapes on a fine grid
def river_shape(h, R, sp, land=True):
    """carve the river into h. Returns h, water surface (nan if dry), s, n, helper fields"""
    X, Y = grid(*sp); Q, s = R["Q"], R["s"]
    idx, n, ss = line_coords(Q, s, sp, 85.0)
    I = lambda v: T(np.interp(ss, s, v))
    ti = torch.as_tensor(idx, device=DEV); n = T(n); x = X.reshape(-1)[ti]; y = Y.reshape(-1)[ti]; S = T(ss - s[R["a"]])
    zw, k, pool, can, mouth = I(R["z"]), I(R["k"]), I(R["pool"]), I(R["can"]), I(R["mouth"])
    W = torch.where(n < 0, I(R["WL"]), I(R["WR"]))
    W = W + (1 - can) * (1.3 * perlin(x / 23, y / 23, 301) + 0.6 * perlin(x / 7, y / 7, 302))
    kq = (k * 100).clamp(-1, 1)                                                 # >0 turns to the right: outer bank on the left (n<0)
    outer = (-torch.sign(n) * kq)                                               # 1 outer bank .. -1 inner bank
    u = (n / W); u0 = -0.6 * kq * (0.3 + 0.7 * pool)
    t = ((u - u0) / torch.where(u > u0, 1 - u0, 1 + u0)).abs()
    p = 6.0 * can + 2.4 + 1.6 * outer.clamp(0, 1) - 1.25 * (-outer).clamp(0, 1) * (0.4 + 0.6 * pool)
    Dm = 0.40 + 1.35 * pool ** 1.3 + 0.10 * perlin(x / 35, y / 35, 303); Dm = Dm * (1 - can) + 2.6 * can
    dep = Dm * (1 - t.clamp(0, 1) ** p)
    dep = dep * (1 + 0.25 * fbm(x, y, 12, 2, 304)) + 0.0
    ein = (1 - t).clamp_min(0) * W                                               # metres from the edge
    dep = torch.maximum(dep, 0.10 * smoothstep(0, 1.5, ein))
    bed = zw - dep
    # islands and riffle bars
    hump = torch.full_like(bed, -9.0)
    for si, off, hl, hw, ht in R["isl"]:
        a = (S + s[R["a"]] - si) / hl; b = (n - off - 3 * torch.sin(a * 1.4)) / (hw * (1.05 - 0.45 * a.clamp(-1, 1)))
        r = (torch.sqrt(a * a + b * b) + 0.16 * perlin(x / 9, y / 9, 305)).clamp_min(0)
        hump = torch.maximum(hump, zw + (ht + 0.25) * (1 - r ** 1.6).clamp(-3, 1) - 0.25 * 0)
    bed = torch.maximum(bed, torch.minimum(hump, zw + 1.0) - 0.0)
    e = (n.abs() - W).clamp_min(0)
    gentle = (-outer).clamp(0, 1); cut = outer.clamp(0, 1)
    v = 0.5 + 0.5 * perlin(x / 60, y / 60, 306)
    sl = 0.16 + 0.35 * v; sl = sl * (1 - gentle) + 0.042 * gentle; sl = sl * (1 - cut) + 1.05 * cut
    sl = sl * (1 - can) + 1.6 * can
    bar = 0.10 * fbm(x, y, 16, 3, 307) * smoothstep(0, 6, e) * gentle
    bank = zw + 0.02 + sl * e + bar + 0.02 * e.clamp(0, 3)
    prof = torch.where(e > 0, bank, bed)
    H = h.clone().reshape(-1); l = H[ti]
    dlk = far.lake_sdf(sp).reshape(-1)[ti] if land else torch.full_like(l, 99.0)
    inl = dlk < -2                                                               # inside the lake: the lake shape rules, only a shallow bar
    l2 = torch.maximum(l, zw + 0.10 + 0.30 * smoothstep(0, 8, e) - 0.06 * (e - 14).clamp_min(0))              # nothing beside the river lies under its surface
    new = torch.minimum(l2, prof)
    H[ti] = torch.where(inl, l, new)
    wz = torch.full_like(H, float("nan"))
    f = lambda v, d: torch.full_like(H, d).index_put_((ti,), v).view(X.shape)
    wet = (e < 30) & (new < zw - 0.005) & ~inl & (e < 6 + 1e3 * gentle)
    wz[ti] = torch.where(wet, zw, wz[ti])
    return H.view(X.shape), wz.view(X.shape), dict(n=f(n, 999.0), s=f(S, -1e5), e=f(torch.where(inl, torch.full_like(e, 99.0), e), 999.0), pool=f(pool, 0.0), gentle=f(gentle * (~inl), 0.0), zw=f(zw, -99.0), can=f(can, 0.0), W=f(W, 1.0))


def lake_shape(h, sp, R):
    X, Y = grid(*sp)
    d0 = far.lake_sdf(sp)
    cam = torch.hypot(X - geo.CAM[0], Y - geo.CAM[1])
    dl = d0 + (3.2 * perlin(X / 31, Y / 31, 311) + 1.5 * perlin(X / 11, Y / 11, 312) + 0.5 * perlin(X / 4, Y / 4, 313)) * smoothstep(10, 40, cam)
    dl = dl + 7.5 * torch.exp(-(cam / 15) ** 2)                                  # a fern bank of 10 m between the camera and the water
    dl = dl + 0.5 * perlin(X / 5, Y / 5, 314) * (1 - smoothstep(10, 40, cam))
    north = smoothstep(-420, -300, X) * smoothstep(-60, -140, Y)                 # north shore and inlet
    north = torch.maximum(north, torch.exp(-(torch.hypot(X + 280, Y + 90) / 120) ** 2))   # river mouth
    south = smoothstep(-960, -1050, X)
    v = 0.5 + 0.5 * fbm(X, Y, 130, 2, 315)
    Ws = 9 + 14 * v + 26 * north + 10 * south
    d = (-dl).clamp_min(0)
    shelf = 0.95 * (d / Ws).clamp(0, 1) ** (0.9 + 0.5 * v)
    deep = 24 * (1 - torch.exp(-((d - Ws).clamp_min(0) * (0.20 + 0.10 * v)) / 24)) * (0.85 + 0.25 * fbm(X, Y, 220, 2, 316))
    bed = -(shelf + deep) + 0.05 * fbm(X, Y, 7, 3, 317) * smoothstep(0, 4, d)
    bed = torch.minimum(bed, -0.03 - 0.02 * d.clamp(0, 4))
    sh = torch.sqrt(((X + 226) / 7) ** 2 + ((Y + 268) / 13) ** 2) + 0.3 * perlin(X / 6, Y / 6, 320)
    bed = torch.maximum(bed, -0.12 - 0.5 * (sh - 1).clamp_min(0))                             # reed shoal before the view "Lake"
    # the delta: a fan of gravel in front of the mouth
    m = torch.hypot(X + 292, Y + 104); fan = -0.25 - 0.012 * m + 0.35 * fbm(X, Y, 28, 3, 318)
    bed = torch.where(m < 95, torch.maximum(bed, torch.minimum(fan, torch.full_like(fan, -0.12)) - 3.0 * smoothstep(60, 95, m)), bed)
    e = dl.clamp_min(0)
    g = torch.maximum(north, 0.45 * smoothstep(0.35, 0.7, v))
    bs = 0.055 * g + (0.16 + 0.26 * smoothstep(0.2, 0.9, 0.5 + 0.5 * perlin(X / 43, Y / 43, 319))) * (1 - g)
    bs = torch.lerp(torch.full_like(bs, 0.085), bs, smoothstep(12, 30, cam))
    bank = 0.02 + bs * e + 0.010 * e * e
    land = torch.maximum(h, torch.minimum(0.08 + (0.045 + 0.03 * (cam < 25)) * e, torch.full_like(e, 0.75)))
    land = torch.minimum(land, bank)
    land = torch.lerp(torch.minimum(land, 0.12 + 0.06 * e), land, smoothstep(12, 26, cam))
    H = torch.where(dl < 0, bed, torch.where(d0 < 70, land, h))
    wz = torch.where((H < -0.005) & (d0 < 12), torch.zeros_like(H), torch.full_like(H, float("nan")))
    return H, wz, dl


# ------------------------------------------------------------------ streams from flow accumulation
def streams(h, sp, wet, amin=1.1e5, log=print):
    """h: height, wet: lake and river cells. Returns polylines with x, y, bed z, water z, half width"""
    st = sp[2]; X, Y = grid(*sp)
    out = wet.clone(); D = torch.minimum(1512 - X.abs(), 1512 - Y.abs())
    out[0] = out[-1] = True; out[:, 0] = out[:, -1] = True
    h = h + 5 * torch.exp(-(torch.hypot(X + 118, Y + 470) / 38) ** 2) + 5 * torch.exp(-(torch.hypot(X + 150, Y + 250) / 34) ** 2)      # no stream through the camp or the fern bank
    w = tt.fill(blur(h, 1.2) * (~out) + h * out, out)
    g = torch.Generator(device=DEV); g.manual_seed(3)
    r, _ = tt.receivers(w, out, st, 0.1, g); A = tt.accumulate(r, torch.full_like(h, st * st))
    r = r.cpu().numpy(); a = A.cpu().numpy().ravel(); hh = h.cpu().numpy().ravel(); o = out.cpu().numpy().ravel(); DD = D.cpu().numpy().ravel()
    n = r.size
    S = (a > amin) & ~o & (DD > 25)
    up = np.zeros(n + 1, np.int32); np.add.at(up, r[S], 1)
    heads = np.nonzero(S & (up[:n] == 0))[0]
    heads = heads[np.argsort(-a[heads])]
    # longest path first
    used = np.full(n + 1, -1); L = []
    paths = []
    for q in heads:
        p = [q]
        while p[-1] < n and not o[p[-1]]:
            p.append(r[p[-1]])
        paths.append(p)
    paths.sort(key=len, reverse=True)
    for p in paths:
        k = []; join = None
        for c in p:
            if c >= n: break
            k.append(c)
            if used[c] >= 0: join = used[c]; break
        if len(k) * st < 60: continue
        for c in k: used[c] = len(L) if used[c] < 0 else used[c]
        k = np.array(k); ij = np.stack(np.unravel_index(k, h.shape), 1)
        P = ij * st + [sp[0], sp[1]]; ar = a[k]
        L.append(dict(P=P.astype(float), A=ar, join=join, z=w.cpu().numpy().ravel()[k]))
    log(f"  {len(L)} streams, {sum(len(l['P']) for l in L)*st/1000:.1f} km")
    return L, A


def stream_lines(L, hs, sp, water_at):
    """smooth, meander, give a monotone bed. hs: sampler of the land height"""
    res = []
    for i, l in enumerate(L):
        P = l["P"]; sg = 4.0
        e0, e1 = P[0].copy(), P[-1].copy()
        Q = np.stack([gaussian_filter1d(P[:, j], sg, mode="nearest") for j in (0, 1)], 1); Q[0], Q[-1] = e0, e1
        if l["join"] is not None:
            J = res[l["join"]]["Q"]; j = np.argmin(np.hypot(*(J - Q[-1]).T)); Q[-1] = J[j]
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
        u = np.arange(0, s[-1], 1.0)
        if len(u) < 30: res.append(dict(Q=Q, bad=True)); continue
        Q = np.stack([np.interp(u, s, Q[:, j]) for j in (0, 1)], 1); A = np.interp(u, s, l["A"])
        z = hs(Q); zs = np.minimum.accumulate(gaussian_filter1d(z, 6))
        slope = gaussian_filter1d(-np.gradient(zs), 25)
        # lateral wandering, larger on flat ground
        rng = np.random.default_rng(700 + i); v = gaussian_filter1d(rng.standard_normal(len(u) + 200), 9)[100:-100]; v /= v.std()
        t = np.gradient(gaussian_filter1d(Q, 5, axis=0), axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
        amp = np.clip(3.4 - 22 * slope, 0.5, 3.4) * np.clip(np.minimum(u, u[-1] - u) / 25, 0, 1)
        Q = Q + np.stack([-t[:, 1], t[:, 0]], 1) * (v * amp)[:, None]
        Q = gaussian_filter1d(Q, 1.5, axis=0)
        hw = np.clip(0.55 + 0.75 * np.sqrt(A / 6e5), 0.6, 2.1) * (1 + 0.22 * gaussian_filter1d(rng.standard_normal(len(u)), 5) * 3)
        z = hs(Q); zend = water_at(Q[-1]) if l["join"] is None else np.interp(0, [0], [res[l["join"]]["zw"][np.argmin(np.hypot(*(res[l["join"]]["Q"] - Q[-1]).T))]])
        cut = 0.45 + 0.25 * np.clip(A / 5e5, 0, 1)
        zw = gaussian_filter1d(z, 5) - cut
        zw = np.maximum(zw, zend)
        zw = np.minimum.accumulate(zw)
        # steps and small pools: the fall is concentrated every 5-12 m on steeper ground
        k = rng.uniform(0, 1, len(u)); stepm = gaussian_filter1d((k > 0.88).astype(float), 1.2); fall = -np.diff(zw, prepend=zw[0]); fs = gaussian_filter1d(fall, 6); f2 = fs * (0.35 + 0.65 * stepm / max(stepm.mean(), 1e-6))
        f2 *= (gaussian_filter1d(fs, 12) / np.maximum(gaussian_filter1d(f2, 12), 1e-9)); zz = zw[0] - np.cumsum(f2)
        zw = np.maximum(np.minimum.accumulate(zz + (zw[-1] - zz[-1]) * u / u[-1]), zend)
        res.append(dict(Q=Q, s=u, A=A, zw=zw, hw=hw, dep=0.10 + 0.10 * hw + 0.10 * stepm / 0.3, join=l["join"], bad=False))
    return res


def carve_streams(h, wz, SL, sp):
    X, Y = grid(*sp); ds = torch.full_like(h, 60.0).reshape(-1); H = h.clone().reshape(-1); W = wz.clone().reshape(-1); fx = torch.zeros_like(H); fy = torch.zeros_like(H)
    for l in SL:
        if l["bad"]: continue
        r = line_coords(l["Q"], l["s"], sp, 60.0)
        if r is None: continue
        idx, n, ss = r; ti = torch.as_tensor(idx, device=DEV); d = T(np.abs(n)); I = lambda v: T(np.interp(ss, l["s"], v))
        zw, hw, dep = I(l["zw"]), I(l["hw"]), I(l["dep"])
        x, y = X.reshape(-1)[ti], Y.reshape(-1)[ti]
        hw = (hw + 0.25 * perlin(x / 2.6, y / 2.6, 331)).clamp_min(0.5)
        e = d - hw
        bed = zw - dep * (1 - (d / hw).clamp(0, 1) ** l.get("pw", 2.5))
        side = zw + 0.04 + e.clamp_min(0) * l.get("steep", 1.0) * (0.35 + 0.35 * (0.5 + 0.5 * perlin(x / 13, y / 13, 332)))
        old = H[ti]; dry = torch.isnan(W[ti])
        prof = torch.where(e < 0, bed, side)
        near = (d < 9)
        new = torch.where(near & dry, torch.minimum(old, prof), old)
        new = torch.where(near & dry & (e < 0.9), torch.maximum(new, torch.where(e < 0, bed, torch.minimum(side, zw + 0.06 + 0.1 * e))), new)
        H[ti] = new
        W[ti] = torch.where(dry & (e < 0.75) & (new < zw), zw, W[ti])
        t = np.gradient(l["Q"], axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
        better = d < ds[ti]
        fx[ti] = torch.where(better, I(t[:, 0]), fx[ti]); fy[ti] = torch.where(better, I(t[:, 1]), fy[ti])
        ds[ti] = torch.minimum(ds[ti], d)
    return H.view(h.shape), W.view(h.shape), ds.view(h.shape), fx.view(h.shape), fy.view(h.shape)
