"""World generator.   python Tools/slot.py gpu -- python Scripts/world/gen.py [--half] [--no-write]
Writes Source_Assets/world/: height.npy, layers.npy, maps.npz, lines.npz, backdrop.dmesh, Content/Data/world.bin and QA pictures in Work/world/.
--half: 1.5 m preview in Work/world/half (nothing outside Work is touched)."""
import argparse, json, math, os, sys, time
import numpy as np, torch, cv2, torch.nn.functional as F_
from scipy.ndimage import gaussian_filter1d
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(HERE + "/../.."); sys.path[:0] = [HERE, ROOT + "/Tools"]
import geo, tt, far, near
from tt import DEV, grid, fbm, perlin, smoothstep, blur, resample, sample
from far import T
WORK = ROOT + "/Work/world"; OUT = ROOT + "/Source_Assets/world"
T0 = time.time()


def log(*a):
    torch.cuda.empty_cache(); t = f"[{time.time()-T0:5.1f}] " + " ".join(map(str, a))
    try: print(t, flush=True)
    except OSError: pass
    with open(WORK + "/gen.log", "a") as f: f.write(t + "\n")


# ------------------------------------------------------------------ small things
PONDS = [(338, 800, 11), (170, 985, 14), (96, 812, 9), (452, 905, 8), (-70, 742, 10), (300, 1035, 7), (64, -806, 6), (-60, -1010, 7), (262, -1060, 5), (-196, 96, 12), (120, 470, 10)]


def ponds(h, sp):
    X, Y = grid(*sp); wz = torch.full_like(h, float("nan")); P = []; dmin = torch.full_like(h, 1e3)
    for i, (px, py, r0) in enumerate(PONDS):
        c = sample(h, sp, T([[px]]), T([[py]]))
        d = torch.hypot(X - px, (Y - py) * 1.25); r = r0 * (1 + 0.35 * perlin(X / r0 / 1.3, Y / r0 / 1.3, 400 + i) + 0.12 * perlin(X / 3, Y / 3, 420 + i))
        m = d < r + 14
        z = float(torch.quantile(h[(d < r + 5)][:200000], 0.12)) - 0.05
        e = d - r
        prof = torch.where(e < 0, z - 0.45 * (1 - (d / r) ** 2) - 0.03, z + 0.05 + 0.05 * e.clamp_min(0))
        w = smoothstep(14, 3, e)
        h = torch.where(m, torch.lerp(h, torch.where(e < 0, prof, torch.minimum(torch.maximum(h, z + 0.06 + 0.02 * e), prof + 0.10 * e.clamp_min(0))), w), h)
        wz = torch.where((e < 1.0) & (h < z), torch.full_like(h, z), wz); dmin = torch.minimum(dmin, e); P.append((px, py, r0, z))
    return h, wz, dmin, P


def micro(h, sp, forest, soft, gentle):
    """hummocks, root mounds, pits of fallen trees, boulder ground. forest / soft / rock = weights 0..1"""
    X, Y = grid(*sp)
    a = 0.13 * fbm(X, Y, 5.2, 3, 501) * forest + 0.10 * fbm(X, Y, 14, 2, 502) * forest + 0.05 * fbm(X, Y, 6, 2, 503) * soft

    def bumps(cell, seed, rmin, rmax, dens):
        cx, cy = torch.floor(X / cell), torch.floor(Y / cell); r = [tt._hash(cx.long(), cy.long(), seed + j).float() / 4294967296 for j in range(6)]
        R = rmin + (rmax - rmin) * r[2]; px = (cx + (R + 0.2) / cell + r[0] * (1 - 2 * (R + 0.2) / cell)) * cell; py = (cy + (R + 0.2) / cell + r[1] * (1 - 2 * (R + 0.2) / cell)) * cell
        return X - px, Y - py, R, (r[3] < dens).float(), r[4], r[5]
    for cell, seed in ((8.0, 510), (11.0, 520)):                                # mounds around old trunks and rotten stumps
        dx, dy, R, on, q, _ = bumps(cell, seed, 1.2, 3.2, 0.55); d = torch.hypot(dx, dy) / R
        a = a + on * (0.14 + 0.24 * q) * (1 - d.clamp(0, 1) ** 2) ** 2 * forest
    dx, dy, R, on, q, q2 = bumps(26.0, 530, 3.4, 5.2, 0.42)                     # windthrow: pit with a mound of roots beside it
    t = q * 6.2832; u, v = torch.cos(t) * dx + torch.sin(t) * dy, -torch.sin(t) * dx + torch.cos(t) * dy
    pit = torch.exp(-((u + 0.32 * R) ** 2 / (0.30 * R) ** 2 + v ** 2 / (0.46 * R) ** 2)); mnd = torch.exp(-((u - 0.30 * R) ** 2 / (0.20 * R) ** 2 + v ** 2 / (0.50 * R) ** 2))
    a = a + on * forest * (0.62 * mnd - 0.50 * pit) * (0.6 + 0.6 * q2)
    return h + a * gentle


# ------------------------------------------------------------------ trails
N = dict(C=(-108, -486), D1=(-150, -398), D3=(-1024, -112), D4=(-790, -140), D5=(-622, -716), D6=(-290, -676), D7=(-470, -286), OF=(148, -952), OF2=(0, -690), OF3=(330, -820), OF4=(-180, -1080), OF5=(390, -1180), OF6=(70, -1260), OF7=(-60, -880),
         A1=(842, -44), A2=(640, 120), A3=(1060, 150), A4=(720, -270), A5=(980, -200), FN=(672, 560), FS=(596, 668), M1=(246, 896), M2=(430, 740), M3=(40, 720), M4=(620, 960), M5=(100, 1160), M6=(880, 900),
         L1=(-640, 652), L2=(-490, 470), L3=(-830, 510), L4=(-560, 880), L5=(-900, 760), R1=(350, 600), R2=(96, 372), R3=(-110, 150), R4=(1000, 905), R5=(-10, 40), R6=(300, 250), S1=(-1180, -300), S2=(-880, -900))
LINKS = "C-D1 D1-OF2 C-OF2 OF2-OF7 OF7-OF OF-OF3 OF7-OF4 OF4-D6 OF3-OF5 OF5-OF6 OF6-OF4 OF-OF6 OF3-A4 A4-A1 A1-A2 A2-FN FN-FS FS-M2 M2-M1 M1-M3 M3-R3 M1-M5 M4-FS M4-M1 M2-R1 M3-R2 M3-L2 L2-L1 L1-L3 L1-L4 L4-L5 L5-L3 L2-D4 L3-D3 D3-S1 A1-A3 A1-A5 A3-R4 D1-R5 R5-R6 R6-A2 OF2-R5 D5-D6 D5-S2 S2-OF4 M6-FS M6-M4 D4-D7 R3-D7 OF2-A4".split()


def trails(h, wz, sp, moist):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    st = 7.5; ng = 404; s6 = (-1512.0, -1512.0, st, ng, ng); X, Y = grid(*s6)
    H = resample(blur(h, 3 / sp[2]), sp, s6, "bilinear").cpu().numpy(); dep = resample(torch.nan_to_num(wz - h, nan=0.0).clamp_min(0), sp, s6, "bilinear").cpu().numpy()
    noise = (1 + 0.55 * fbm(X, Y, 60, 3, 601)).cpu().numpy()
    base = noise * (1 + 5 * np.clip(dep / 0.5, 0, 1) + 60 * np.clip((dep - 0.55) / 0.5, 0, 1))
    n = ng; idx = np.arange(n * n).reshape(n, n); use = np.zeros((n, n)); lines = {}
    ii, jj, dd = [], [], []
    OFFS = [(1, 0), (0, 1), (1, 1), (1, -1), (2, 1), (1, 2), (2, -1), (1, -2)]
    pairs = []
    for dx, dy in OFFS:
        a = idx[max(0, -dx):n - max(0, dx), max(0, -dy):n - max(0, dy)]; b = idx[max(0, dx):n - max(0, -dx), max(0, dy):n - max(0, -dy)]
        pairs.append((a.ravel(), b.ravel(), st * math.hypot(dx, dy)))
    A = np.concatenate([p[0] for p in pairs]); B = np.concatenate([p[1] for p in pairs]); DD = np.concatenate([np.full(len(p[0]), p[2]) for p in pairs])
    g = np.abs(H.ravel()[A] - H.ravel()[B]) / DD; cs = DD * (1 + (g / 0.13) ** 2 + 40 * np.clip((g - 0.5) / 0.2, 0, 1))
    cell = lambda p: idx[int(round((p[0] + 1512) / st)), int(round((p[1] + 1512) / st))]
    for lk in LINKS:
        a, b = lk.split("-")
        f = (base * np.where(use > 0, 0.45, 1.0)).ravel()
        w = cs * 0.5 * (f[A] + f[B]); G = coo_matrix((np.r_[w, w], (np.r_[A, B], np.r_[B, A])), (n * n, n * n)).tocsr()
        ds, pr = dijkstra(G, indices=cell(N[a]), return_predecessors=True)
        p = [cell(N[b])]
        while pr[p[-1]] >= 0: p.append(pr[p[-1]])
        ij = np.stack(np.unravel_index(np.array(p[::-1]), (n, n)), 1); use[ij[:, 0], ij[:, 1]] += 1
        lines[lk] = ij
    out = []; rng = np.random.default_rng(9)
    for lk, ij in lines.items():
        P = ij * st - 1512.0; s = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
        if s[-1] < 12: continue
        u = np.arange(0, s[-1], 1.0); Q = np.stack([gaussian_filter1d(np.interp(u, s, P[:, j]), 9, mode="nearest") for j in (0, 1)], 1)
        us = gaussian_filter1d(np.interp(u, s, use[ij[:, 0], ij[:, 1]].astype(float)), 10)
        # animals never walk straight: the same small wobble for shared parts comes from a world space noise
        x, y = T(Q[:, 0]), T(Q[:, 1]); Q = Q + np.stack([(2.0 * perlin(x / 17, y / 17, 611)).cpu().numpy(), (2.0 * perlin(x / 17, y / 17, 612)).cpu().numpy()], 1)
        out.append(dict(name=lk, Q=Q, w=np.clip(0.8 + 0.28 * (us - 1), 0.8, 2.0)))
    return out


# ------------------------------------------------------------------ zones
def zones(h, wz, sp, F, st_d, pond_e, rockm, A):
    X, Y = grid(*sp); st = sp[2]
    sl = tt.slope_deg(blur(h, 3 / st), st)[0]; wet = ~torch.isnan(wz)
    ds = sdist(wet, st)
    n1 = fbm(X, Y, 180, 4, 701); n2 = fbm(X, Y, 45, 3, 702); n3 = fbm(X, Y, 14, 3, 703)

    # moisture: near water and in hollows with a large drained area
    tw = torch.log((A / 300).clamp_min(1)) / 7
    hollow = (blur(h, 25 / st) - h).clamp(-3, 3) / 3
    moist = (0.30 + 0.45 * torch.exp(-ds.clamp_min(0) / 22) + 0.40 * tw.clamp(0, 1) + 0.25 * hollow - 0.010 * (sl - 8).clamp_min(0) + 0.10 * n1).clamp(0, 1)

    def soft(c, r, k=0.25): d = torch.hypot(X - c[0], Y - c[1]) / r; return smoothstep(1 + k, 1 - k, d + 0.45 * n1 + 0.45 * n2)
    Z = {}
    e = F["e"]; rb = (e < 900)
    rock = torch.maximum(smoothstep(39, 47, tt.slope_deg(blur(h, 1.5 / st), st)[0] + 5 * n3), smoothstep(0.35, 0.7, rockm + 0.3 * n3) * smoothstep(24, 34, sl))
    grav = torch.maximum((F["gentle"] > 0.12) * smoothstep(1.25, 0.75, h - F["zw"] + 0.25 * n3) * smoothstep(34, 24, e), (e < 2.2 + 2.5 * n3).float() * rb)
    beach = smoothstep(4.5, 2.0, ds + 1.5 * n3) * (h < 1.2) * (h > -2) * (torch.hypot(X + 165, Y + 260) > 32) * smoothstep(0.0, 0.3, n1 + 0.15) * 0.8
    grav = torch.maximum(grav, beach)
    camp = smoothstep(17, 12, torch.hypot(X - geo_xy("Camp")[0], (Y - geo_xy("Camp")[1])) + 2 * n3)
    fpl = F["flat"]
    marsh = torch.maximum(smoothstep(9, 3, pond_e + 3 * n3), smoothstep(0.30, 0.55, torch.exp(-(torch.hypot(X + 215, Y - 60) / 90) ** 2) + 0.5 * n2 * 0.5) * (h < 2.2))
    inlet = smoothstep(16, 8, torch.hypot(X + 196, Y + 238) + 4 * n2); marsh = torch.maximum(marsh, inlet); marsh = torch.maximum(marsh, smoothstep(1.5, 1.0, torch.sqrt(((X + 226) / 7) ** 2 + ((Y + 268) / 13) ** 2) + 0.3 * n3))
    willow = fpl * smoothstep(-0.25, 0.10, n2 + 0.35 * torch.exp(-((e - 14) / 12) ** 2)) * smoothstep(3, 8, e)
    willow = torch.maximum(willow, 0.8 * smoothstep(9, 3, ds) * smoothstep(0.05, 0.3, n2) * (h < 3) * (X > -420))
    aspR = smoothstep(0.0, 0.35, 1 - torch.hypot((X - 880) / 420, (Y + 10) / 330) + 0.7 * n1); asp = aspR * smoothstep(-0.22, 0.02, n2 + 0.5 * n1 + 0.05)
    asp = torch.maximum(asp, 0.9 * smoothstep(0.22, 0.36, fbm(X, Y, 330, 3, 704)) * smoothstep(5, 9, sl) * (h < 230))
    opn = aspR * (1 - asp) * 0.75
    mead = torch.maximum(smoothstep(-0.05, 0.25, 1 - torch.hypot((X - 290) / 430, (Y - 930) / 330) + 0.8 * n1 + 0.15 * n2), opn)
    mead = torch.maximum(mead, soft((760, 800), 95)); mead = torch.maximum(mead, fpl * 0.9)
    cl = torch.zeros_like(h)
    for c, r in (((148, -952), 9), ((330, -820), 19), ((-180, -1080), 22), ((390, -1180), 17), ((70, -1260), 15), ((0, -690), 16), ((-60, -1010), 12), ((-490, 470), 24), ((-830, 510), 20), ((-560, 880), 18), ((-900, 760), 22), ((-880, -900), 26), ((-1180, -300), 20)): cl = torch.maximum(cl, soft(c, r, 0.35))
    mead = torch.maximum(mead, cl)
    old = smoothstep(-0.03, 0.10, 1 - ((((X - 160) / 500).abs() ** 3 + ((Y + 930) / 560).abs() ** 3) ** (1 / 3)) + 0.42 * n1 + 0.08 * n2) * smoothstep(33, 24, sl)
    old = torch.maximum(old, smoothstep(0.0, 0.2, 1 - torch.hypot((X + 520) / 230, (Y + 260) / 200) + 0.2 * n1) * 0.9)     # the wooded point
    left = torch.ones_like(h)
    for k, v in (("rock", rock), ("gravel", grav), ("camp", camp), ("marsh", marsh), ("willow", willow), ("aspen", asp), ("meadow", mead), ("oldforest", old)):
        v = v.clamp(0, 1) * left; Z[k] = v; left = left - v
    Z["youngforest"] = left
    can = 0.92 * Z["oldforest"] + 0.72 * Z["youngforest"] * smoothstep(-0.55, -0.15, n2 + n1) + 0.62 * Z["aspen"] + 0.10 * Z["willow"] + 0.02 * Z["meadow"] + 0.18 * Z["rock"]
    can = can * smoothstep(0.5, 3.5, ds)
    # sight lines: from the view River down the valley to the lake, and from the view Lake over the water
    a, b = geo.VIEWS["River"], geo.VIEWS["Lake"]
    dx, dy = X - a[0], Y - a[1]; az = torch.rad2deg(torch.atan2(dy, dx)) % 360; d = torch.hypot(dx, dy)
    can = can * (1 - 0.97 * smoothstep(213.0, 215.5, az) * smoothstep(224, 221.5, az) * (d < 1420) * (h < 30)) * (1 - smoothstep(60, 35, d))
    dx, dy = X - b[0], Y - b[1]; az = torch.rad2deg(torch.atan2(dy, dx)) % 360; d = torch.hypot(dx, dy)
    can = can * (1 - smoothstep(172, 178, az) * smoothstep(222, 216, az) * (d < 70))
    return Z, can.clamp(0, 1), moist, sl, ds


def guard(h, wz, sp):
    """closes the places where somebody could still climb over the outer rock wall"""
    k = int(round(1.5 / sp[2])); X, Y = grid(*sp); D = 1512 - torch.maximum(X.abs(), Y.abs()); b = D[::k, ::k].cpu().numpy() < 6; s1 = (-1512.0, -1512.0, 1.5, 2017, 2017)
    dw = resample(sdist(~torch.isnan(wz[::k, ::k]), 1.5), s1, sp, "bilinear"); q = near.rim_line(X, Y, D); line = (q[::k, ::k].abs() < 6).cpu().numpy()
    tot = torch.zeros_like(h)
    for it, off in enumerate((0, 7, -7, 14, -14, 3, -3, 10)):
        a = h[::k, ::k]; sl = tt.slope_deg(a, 1.5)[0]; dep = torch.nan_to_num(wz[::k, ::k] - a, nan=0.0)
        n, lab = cv2.connectedComponents(((sl < 46) & (dep < 1.4)).byte().cpu().numpy(), connectivity=4); r = lab == lab[928, 695]
        log(f"  rim: {int((r & b).sum())} border cells can be reached, {int((r & line).sum())} open cells on the wall line")
        if not (r & b).any(): break
        m = cv2.dilate((r & line).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23))); m = resample(T(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 5)), s1, sp, "bilinear")
        t = (q + off) / 5.0 + 0.9 * (tt.crag(X, Y, 11, 951 + it) - 0.45)
        add = torch.minimum(m.clamp(0, 1) * 22 * smoothstep(-1, 1, t) * smoothstep(2, 7, dw), (24 - tot).clamp_min(0)); tot += add; h = h + add
    return h


def geo_xy(n): return geo.VIEWS[n][:2] if n != "Camp" else (-120, -470)


def sdist(wet, st):
    m = wet.cpu().numpy().astype(np.uint8)
    a = cv2.distanceTransform(1 - m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE); b = cv2.distanceTransform(m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return T((np.where(m > 0, -(b - 0.5), a - 0.5) * st).astype(np.float32))


# ------------------------------------------------------------------ main
def run(half=False):
    q = 0.5 if half else 1.0; FG = far.build(q, log)
    r = far.stage("near_half" if half else "near", ("near.py",) + far.SRC, lambda: (lambda b: [b["h"], b["rock"], {k: v for k, v in b.items() if k not in ("h", "rock")}])(near.build(FG, q, log)))
    B = dict(r[2], h=r[0], rock=r[1]); log("terrain ready")
    R = B["R"]
    st = 1.5 if half else 0.75; n = int(3024 / st) + 1; SF = (-1512.0, -1512.0, st, n, n); SC = (-1512.0, -1512.0, 1.5, 2017, 2017)
    # drainage and trails on the coarse grid
    hc = resample(B["h"], B["sp"], SC); hc, wl, dl = near.lake_shape(hc, SC, R); hc, wr, Fc = near.river_shape(hc, R, SC); wz = torch.where(torch.isnan(wl), wr, wl)
    s3 = (-1512.0, -1512.0, 3.0, 1009, 1009); h3 = hc[::2, ::2]; w3 = ~torch.isnan(wz[::2, ::2])
    L, A3 = near.streams(h3, s3, w3, log=log)
    hs = lambda Q: sample(hc, SC, T(Q[:, 0])[None], T(Q[:, 1])[None])[0].cpu().numpy().astype(np.float64)

    def water_at(q):
        i, j = int(round((q[0] + 1512) / 1.5)), int(round((q[1] + 1512) / 1.5)); w = wz[max(0, i - 6):i + 7, max(0, j - 6):j + 7]; w = w[~torch.isnan(w)]
        return float(w.max()) if len(w) else float(hs(q[None])[0]) - 0.6
    SL = near.stream_lines(L, hs, s3, water_at)
    OQ, Os, Oz = B["outlet"]; m = (Os > 45) & (np.abs(OQ) < 1800).all(1); zz = np.minimum(Oz[m], 0.0)
    SL.append(dict(Q=OQ[m], s=Os[m] - Os[m][0], A=0 * zz + 9e6, zw=zz, hw=4.2 + 0.8 * np.sin(Os[m] / 23), dep=1.75 + 0 * zz, join=None, bad=False, outlet=True, pw=8.0, steep=4.0))
    hc, wz, sdc, _, _ = near.carve_streams(hc, wz, SL, SC)
    TR = trails(hc, wz, SC, None); log(f"{len(TR)} trails, {sum(len(t['Q']) for t in TR)/1000:.1f} km")
    del hc
    # the fine grid
    X, Y = grid(*SF); h = resample(B["h"], B["sp"], SF); rockm = resample(B["rock"], B["sp"], SF, "bilinear")
    e, _, _, _ = near.floodplain(R, SF); flat = smoothstep(3, -3, e); del e
    sl0 = tt.slope_deg(blur(h, 6), st)[0]; mead = smoothstep(-0.05, 0.25, 1 - torch.hypot((X - 290) / 430, (Y - 930) / 330)); soft = torch.maximum(flat, mead)
    camx = torch.minimum(torch.hypot(X + 120, Y + 470) - 14, torch.hypot(X + 165, Y + 260) - 3)
    h = micro(h, SF, 1 - soft, soft, smoothstep(48, 30, sl0) * smoothstep(0, 10, camx)); 
    cz = float(sample(h, SF, T([[-120.0]]), T([[-470.0]]))); w = smoothstep(26, 12, torch.hypot(X + 120, Y + 470)); h = torch.lerp(h, blur(h, 12 / st) * 0.35 + 0.65 * 1.75, w)       # the camp is level
    h, wl, dl = near.lake_shape(h, SF, R); h, wr, FR = near.river_shape(h, R, SF); wz = torch.where(torch.isnan(wl), wr, wl)
    h, wp, pe, PL = ponds(h, SF); wz = torch.where(torch.isnan(wz), wp, wz)
    h, wz, sd, sfx, sfy = near.carve_streams(h, wz, SL, SF)
    # trails: pressed in, levelled across
    P = np.concatenate([t["Q"] for t in TR]); V = np.concatenate([t["w"] for t in TR]); keep = None
    td, (tw,) = far.polyline_field(P, [V], SF, 40.0)
    wet = ~torch.isnan(wz); rel = td / (tw * 0.5); prs = (1 - smoothstep(0.55, 1.5, rel)) * (~wet); lev = (1 - smoothstep(1.0, 3.0, rel)) * (~wet) * smoothstep(0.5, 3, sd)
    nz = 0.5 + 0.5 * perlin(X / 9, Y / 9, 621)
    h = torch.lerp(h, torch.minimum(blur(h, 1.4 / st), h + 0.12), 0.85 * lev) - prs * (0.05 + 0.10 * nz * smoothstep(0.8, 1.6, tw))
    h = torch.where(~wet & (h < 0.05) & (dl > 0) & (dl < 60), torch.full_like(h, 0.05), h)
    wz = torch.where(wet & (h < wz), wz, torch.full_like(wz, float("nan")))
    h = guard(h, wz, SF)
    log(f"shapes at {st} m done, {float((~torch.isnan(wz)).float().mean())*100:.1f} % water")
    return dict(FG=FG, B=B, R=R, h=h, wz=wz, SF=SF, SC=SC, dl=dl, FR=dict(FR, flat=flat), sd=sd, sfx=sfx, sfy=sfy, td=td, tw=tw, pe=pe, ponds=PL, SL=SL, TR=TR, A3=A3, s3=s3, rockm=rockm)


def maps(W):
    """everything on the 1.5 m grid"""
    SF, SC = W["SF"], W["SC"]; k = int(round(1.5 / SF[2])); S = lambda a: a[::k, ::k]
    h, wz = S(W["h"]), S(W["wz"]); F = {a: S(b) for a, b in W["FR"].items()}
    A = resample(W["A3"], W["s3"], SC, "bilinear")
    Z, can, moist, sl, ds = zones(h, wz, SC, F, S(W["sd"]), S(W["pe"]), S(W["rockm"]), A)
    # exact shore distance from the fine grid
    ds = S(sdist(~torch.isnan(W["wz"]), SF[2])); td = S(W["td"]); sd = S(W["sd"])
    moist = torch.maximum(moist, 0.9 * smoothstep(3.0, 0.5, ds)); wet = ~torch.isnan(wz)
    dep = torch.nan_to_num(wz - h, nan=0.0).clamp_min(0)
    # flow
    R = W["R"]; X, Y = grid(*SC); idx, nn, ss = near.line_coords(R["Q"], R["s"], SC, 60.0); t = np.gradient(gaussian_filter1d(R["Q"], 4, axis=0), axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True)
    tx, ty = near.scatter(SC, idx, np.interp(ss, R["s"], t[:, 0]), 0), near.scatter(SC, idx, np.interp(ss, R["s"], t[:, 1]), 0)
    u = (F["n"].abs() / F["W"]).clamp(0, 1.4); onr = wet & (h > -900) & (F["e"] < 40)
    sp_ = (1.55 - 1.05 * F["pool"]) * (1 - 0.75 * u ** 2).clamp_min(0.12) * smoothstep(0.03, 0.35, dep)
    m = torch.hypot(X + 262, Y + 58); plume = torch.exp(-(torch.hypot(X + 300, Y + 118) / 70) ** 2) * 0.45
    fx = torch.where(onr, tx * sp_, torch.where(wet & (W_lake(X, Y)), -0.55 * plume, 0 * tx)); fy = torch.where(onr, ty * sp_, torch.where(wet & (W_lake(X, Y)), -0.83 * plume, 0 * ty))
    ons = wet & ~onr & (sd < 3) & (h > 0.02); fx = torch.where(ons, 0.55 * S(W["sfx"]), fx); fy = torch.where(ons, 0.55 * S(W["sfy"]), fy)
    can = can * smoothstep(0.3, 1.6, td)
    return dict(water_z=wz, depth=dep, flow_x=fx, flow_y=fy, shore=ds, stream=sd, trail=td, slope=sl, moisture=moist, canopy=can, **{"z_" + a: b for a, b in Z.items()})


def W_lake(X, Y): return (X < -140) & (X > -1160) & (Y < -30) & (Y > -780)


LAYERS = ["ForestFloor", "Mud", "Moss", "Grass", "Gravel", "Rock", "LakeBed"]


def layers(W, MP):
    """paint weights on the landscape grid, uint8 (7, nx, ny), sum 255"""
    SF, SC = W["SF"], W["SC"]; X, Y = grid(*SF); U = lambda k: resample(MP[k], SC, SF, "bilinear"); h, wz = W["h"], W["wz"]; wet = ~torch.isnan(wz)
    n2 = fbm(X, Y, 11, 3, 801); n3 = fbm(X, Y, 3.1, 2, 802); moist = U("moisture"); sl = tt.slope_deg(h, SF[2])[0]; sh = U("shore")
    rel = W["td"] / (W["tw"] * 0.5)
    L = {}
    L["LakeBed"] = (wet & (W["dl"] < 2) & (h < 0.02)).float() * smoothstep(-0.5, -1.2, h + 0.5 * n2)
    L["Gravel"] = torch.maximum(U("z_gravel"), torch.maximum((wet & (W["FR"]["e"] < 40)).float(), torch.maximum((wet & (W["sd"] < 4)).float() * 0.9, (wet & (W["dl"] < 2)).float())))
    L["Rock"] = torch.maximum(smoothstep(40, 48, sl + 4 * n2), U("z_rock") * smoothstep(-0.2, 0.2, n2 + 0.25))
    wetp = smoothstep(0.42, 0.62, moist + 0.12 * n2)
    L["Mud"] = torch.maximum((1 - smoothstep(0.7, 1.35, rel + 0.35 * n3)) * (0.35 + 0.65 * wetp), torch.maximum(U("z_marsh") * 0.65 * smoothstep(-0.2, 0.2, n2), smoothstep(1.6, 0.3, sh + n3) * 0.55 * (1 - U("z_gravel"))))
    L["Grass"] = (U("z_meadow") + U("z_willow") * 0.8 + U("z_marsh") * 0.6 + U("z_aspen") * 0.65 + 0.5 * U("z_camp")) * (0.85 + 0.3 * n2)
    frs = U("z_oldforest") + 0.7 * U("z_youngforest")
    L["Moss"] = frs * smoothstep(0.0, 0.35, n2 + 0.9 * (moist - 0.42)) * 0.9
    left = torch.ones_like(h); out = {}
    for k in ("Rock", "LakeBed", "Gravel", "Mud", "Grass", "Moss"): v = L[k].clamp(0, 1) * left; out[k] = v; left = left - v
    out["ForestFloor"] = left
    best = torch.full_like(h, -1.0); big = torch.zeros_like(h, dtype=torch.uint8); tot = torch.zeros_like(h, dtype=torch.int16); A8 = []
    for i, k in enumerate(LAYERS):
        v = out.pop(k); m = v > best; best = torch.where(m, v, best); big = torch.where(m, torch.full_like(big, i), big); q = (v * 255 + 0.5).byte(); tot += q; A8.append(q)
    for i in range(len(LAYERS)): A8[i] = torch.where(big == i, (A8[i].short() + 255 - tot).clamp(0, 255).byte(), A8[i])
    a = torch.stack(A8)
    return a


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--half", action="store_true"); ap.add_argument("--no-write", action="store_true"); a = ap.parse_args()
    W = run(a.half); MP = maps(W); log("maps")
    import qa
    d = WORK + ("/half" if a.half else "/full"); os.makedirs(d, exist_ok=True)
    LY = layers(W, MP); log("layers")
    torch.save(dict(h=W["h"].cpu(), SF=W["SF"], MP={k: v.cpu() for k, v in MP.items()}, SC=W["SC"], LY=LY[:, ::(1 if a.half else 2), ::(1 if a.half else 2)].cpu(), FG=[(x.cpu(), s) for x, s in W["FG"]], NB=(W["B"]["h"].cpu(), W["B"]["sp"])), d + "/world.pt")
    qa.pictures(W, MP, LY, d); log("qa")
    if not a.half and not a.no_write:
        import export; export.write(W, MP, LY, log)
    log("done")
