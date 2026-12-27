"""Rocks: python Tools/slot.py gpu -- python Scripts/ground/rocks.py [name ...]   -> Source_Assets/ground/mesh/*.dmesh"""
import sys, math, time
import numpy as np, torch
import geo
from geo import *
HM = "Source_Assets/ground/tex/%s_H.png"
def hm(name, blur=0):
    p = ROOT / (HM % name)
    return tex(p, blur) if p.exists() else None

def planes(rng, n, size, lo=.72, hi=1.0, up=0.):
    v = rng.normal(size=(n, 3)); v[:, 2] += up; v /= np.linalg.norm(v, axis=1, keepdims=True)
    sup = np.sqrt(((v * size) ** 2).sum(1)); return v, sup * rng.uniform(lo, hi, n)

def granite_field(p, rng_seed, size, n=16, lo=.74, k=.12, warp=.07, spall=.02, crack=1, up=0., rough=1.):
    """rounded glacial granite: convex of random planes with soft edges, warped, with spalled sheets, pits and joints"""
    rng = np.random.default_rng(rng_seed); size = np.asarray(size, float) / 2; S = size.mean()
    q = p + torch.stack([noise(p / (S * 1.1) + 3.1 * i, rng_seed + i) for i in range(3)], -1) * warp * S
    v, d = planes(rng, n, size, lo, 1., up)
    f = torch.sqrt(((q / T(size)) ** 2).sum(-1).clamp(min=1e-6)); f = (f - 1) * S * .95
    for a, b in zip(v, d): f = smax(f, (q * T(a)).sum(-1) - float(b), k * S)
    # exfoliation: thin sheets missing, crisp edges
    s = noise(p / (S * .75), rng_seed + 40) + .35 * noise(p / (S * .22), rng_seed + 41)
    e = .05 + .10 * (noise(p / (S * .4), rng_seed + 45) * .5 + .5); f = f + spall * (((s - .10) / e).clamp(0, 1) + .7 * ((s - .42) / e).clamp(0, 1)) * rough * (noise(p / (S * .8), rng_seed + 46) + .6).clamp(0, 1.2)
    f = f + S * .045 * fbm(p / (S * .6), 4, rng_seed + 50) * rough + .016 * fbm(p / .13, 4, rng_seed + 60, .55) * rough + .010 * fbm(p / .09, 2, rng_seed + 65, ridge=True) * rough
    pits = noise(p / .055, rng_seed + 70); f = f + .006 * sstep(.35, .8, pits) * rough
    for c in range(crack):
        a = rng.normal(size=3); a[2] *= .5; a /= np.linalg.norm(a)
        g = ((p * T(a)).sum(-1) - float(rng.uniform(-.35, .35) * S) + .05 * S * noise(p / (S * .35), rng_seed + 80 + c) + .012 * noise(p / .07, rng_seed + 90 + c)).abs()
        wd = .010 * S ** .5 * (noise(p / (S * .55), rng_seed + 95 + c) * 1.6 + .35 + .3 * noise(p / (S * .12), rng_seed + 99 + c)).clamp(-1, 1.4); dep = .10 * S + .06
        f = smax(f, torch.maximum(-(g - wd * (1 + f / dep).clamp(0, 1)), torch.zeros_like(g) - 1) * 1. , .008) if False else torch.maximum(f, torch.where(f > -dep, (wd * (1 + f / dep).clamp(0, 1) - g), torch.full_like(g, -1.)))
    return f

def finish_rock(g, name, tris, moss=0.0, moss_sprigs=0, seed=0, disp=(("granite_lichen", 1.15, .010),), slot="Rock", mossy=True, h_rand=None, sprig=(.018, .034), keep=1, snow=None, zmin_moss=-.05, budget=260000):
    """mesh -> relief from height maps -> moss cushion -> colours -> decimate -> save (bare + _Moss + _Snow variants)"""
    rng = np.random.default_rng(seed)
    V, F = g.mesh()
    if keep: V, F = largest_part(V, F, keep)
    N = vnormals(V, F)
    ao = cavity(g, V, N); D = torch.zeros(len(V), device=DEV)
    for tname, size, amp in disp:
        t = hm(tname)
        if t is not None: D = D + (triplanar(t, V, N, size) - t.mean()) * amp * 2
    Vb = V + N * D[:, None]
    tone = (noise(V / .9, seed + 7) * .5 + .5).clamp(0, 1)
    nb = vnormals(Vb, F)
    cav2 = (1 + 40 * 0 * D)
    colb = torch.stack([ao, torch.zeros_like(ao), tone, torch.full_like(ao, .5)], 1)
    v, f, (n, c) = simplify(Vb, F, tris, (nb, colb)); parts = [dict(P=v, T=f, N=n, COL=c, UV0=v[:, :2])]
    save(name, parts, [slot])
    if moss > 0:
        up = N[:, 2]; r = .5 * noise(V / .55, seed + 21) + .35 * noise(V / .16, seed + 22) + .18 * noise(V / .05, seed + 23)
        zz = (V[:, 2] - zmin_moss) / max(float(V[:, 2].max()) - zmin_moss, .1)
        w = up * .62 + r * 1.15 + (1 - ao) * .5 + (moss - 1.0) + .15 * zz - .14
        m = sstep(-.02, .22, w) * sstep(-.15, .15, up + .25)
        cush = .5 + .5 * noise(V / .11, seed + 30) + .3 * noise(V / .045, seed + 31)
        t = hm("moss_dense"); mh = triplanar(t, V, N, .38) if t is not None else 0 * m
        th = m * (.012 + .030 * cush.clamp(0, 1.4)) + m * .022 * (mh - .4)
        Vm = V + N * (D * (1 - m) + th)[:, None]
        nm = vnormals(Vm, F); col = torch.stack([ao * (1 - .25 * m * (1 - cush.clamp(0, 1))), m, tone, torch.full_like(ao, .5)], 1)
        v, f, (n, c) = simplify(Vm, F, tris, (nm, col)); parts = [dict(P=v, T=f, N=n, COL=c, UV0=v[:, :2])]; names = [slot]
        if moss_sprigs: parts.append(moss_layer(v, f, n, np.clip((c[:, 1] - .45) * 2, 0, 1), moss_sprigs, sprig, rng, budget=budget)); names.append("MossSprig")
        save(name + "_Moss", parts, names)
    if snow:
        s = snow_cap(g, snow); vs, fs_ = s.mesh(); vs = vs + 0
        ns = vnormals(vs, fs_); one = torch.ones(len(vs), device=DEV); cs = torch.stack([one, 0 * one, one, .5 * one], 1)
        a, b, (nn_, cc) = simplify(vs, fs_, tris // 3, (ns, cs)); parts = [parts[0], dict(P=a, T=b, N=nn_, COL=cc, UV0=a[:, :2])]; save(name + "_Snow", parts, [slot, "Snow"])

BOULDERS = {  # name: size, planes, seed, voxel, opts
    "Boulder_A": ((1.25, .98, .80), 12, 11, .009, dict(moss=1.0, lo=.80, k=.26, crack=0, spall=.006)),           # low smooth dome of Style/01 foreground
    "Boulder_B": ((1.5, 1.15, .88), 13, 23, .010, dict(moss=.95, lo=.78, k=.22, crack=0, spall=.009)),
    "Boulder_C": ((.8, .62, .5), 12, 37, .006, dict(moss=1.05, lo=.80, k=.26, crack=0, spall=.004)),
    "Boulder_D": ((1.9, 1.45, 1.4), 13, 41, .012, dict(moss=.86, lo=.66, k=.10, crack=1)),
    "Boulder_E": ((1.5, 1.35, 1.0), 12, 58, .010, dict(moss=.80, lo=.62, k=.07, crack=2)),   # broken, facetted
    "Boulder_F": ((1.85, 1.4, .95), 14, 67, .012, dict(moss=1.05, lo=.80, k=.22, crack=0, spall=.012)),
    "Giant_A": ((4.8, 3.9, 4.0), 15, 71, .028, dict(moss=.80, lo=.68, k=.10, crack=3, tris=700000)),
    "Giant_B": ((5.0, 3.7, 2.9), 16, 83, .027, dict(moss=.95, lo=.72, k=.12, crack=2, tris=700000)),
}
def boulder(name):
    size, n, seed, h, o = BOULDERS[name]; o = dict(o); s = np.array(size); t0 = time.time()
    m = s * .62 + .08; g = Grid((-m[0], -m[1], -m[2]), m, h)
    tris = o.pop("tris", 420000); moss = o.pop("moss")
    S = s.mean() / 2
    o.setdefault("spall", .012 + .012 * S); g.apply(lambda p, F: granite_field(p, seed, size, n=n, rough=.8 if o['crack'] else .55, **o), 48)
    geo.NORM.update(scale=(4.2 if name[0] == 'G' else 1.1) / ((s[0] + s[1]) / 2 * .97))
    g.lo[2] += s[2] * .5 * .62                      # about a fifth of the body goes under the ground
    d = [("granite_lichen", 1.15, .009)] + ([("rock_cliff", 6., .05)] if s.max() > 4 else [])
    big = s.max() > 4
    finish_rock(g, name, tris, moss=moss, moss_sprigs=0 if False else (900 if big else 3200), sprig=(.03, .055) if big else (.016, .032), seed=seed, disp=d, snow=.16 if big else .07 + .02 * S)
    print(name, f"{time.time()-t0:.1f}s", flush=True)

# ------------------------------------------------------------- ledges
def box_f(p, c, R, h, r):
    q = ((p - T(c)) @ T(R)).abs() - T(h) + r
    return q.clamp(min=0).norm(dim=-1) + q.amax(-1).clamp(max=0) - r
def rotm(yaw, pitch=0, roll=0):
    cy, sy, cp, sp, cr, sr = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll)
    return np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1.]]) @ np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]]) @ np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
LEDGES = {  # front looks to +X, length along Y, top flat
    "Ledge_A": dict(L=4.2, H=1.6, D=2.2, seed=5), "Ledge_B": dict(L=6.0, H=2.4, D=2.6, seed=15), "Ledge_C": dict(L=3.0, H=1.0, D=1.8, seed=25),
    "Ledge_D": dict(L=5.0, H=3.4, D=2.8, seed=35, step=.55), "Ledge_E": dict(L=2.6, H=2.0, D=2.4, seed=45, corner=True)}
def ledge(name):
    o = LEDGES[name]; L, H, D, seed = o["L"], o["H"], o["D"], o["seed"]; rng = np.random.default_rng(seed); t0 = time.time()
    h = .017 if L > 4.5 else .013; geo.NORM.update(scale=5. / L if L > 3.5 else 3.4 / L)
    lo, hi = np.array([-D / 2 - .5, -L / 2 - .5, -.8]), np.array([D / 2 + .9, L / 2 + .5, H + .35]); g = Grid(lo, hi, h)
    dip = rotm(0, rng.uniform(-.05, .05), rng.uniform(.03, .09) * rng.choice([-1, 1]))
    blocks = []; z = -.8
    while z < H:
        th = min(rng.choice([.16, .32, .5, .75, 1.05], p=[.1, .2, .25, .25, .2]) * rng.uniform(.8, 1.2), H - z + .02)
        if H - z - th < .1: th = H - z
        front = D / 2 - o.get("step", .22) * max(z, 0) + rng.uniform(-.16, .16); y = -L / 2 + rng.uniform(-.2, 0)
        while y < L / 2:
            w = rng.uniform(.6, 1.9) * (1 if th > .3 else .8); w = min(w, L / 2 - y + .2); ends = 1 - max(0, abs(y + w / 2) / (L / 2) - .55) * .9
            fr = front * ends + rng.uniform(-.14, .14); ba = -D / 2 + rng.uniform(-.1, .1) - (0 if not o.get("corner") else 0)
            c = np.array([(fr + ba) / 2, y + w / 2, z + th / 2]); hh = np.array([(fr - ba) / 2, w / 2 - rng.uniform(.004, .02), th / 2 - rng.uniform(.002, .012)])
            blocks.append((dip @ c, dip @ rotm(rng.normal(0, .07), rng.normal(0, .05), rng.normal(0, .02)), hh, rng.uniform(.012, .035)))
            y += w
        z += th
    for i in range(int(L * 2.2)):                    # broken blocks at the foot
        s = rng.uniform(.08, .30) * np.array([1, rng.uniform(.6, 1), rng.uniform(.35, .7)]); y = rng.uniform(-L / 2, L / 2)
        blocks.append((np.array([D / 2 + rng.uniform(-.1, .5), y, s[2] * .5]), rotm(rng.uniform(0, 6.28), rng.normal(0, .3), rng.normal(0, .3)), s, .03))
    for i, (c, R, hh, r) in enumerate(blocks):
        e = np.abs(R) @ hh + .16; s = g.block(c - e, c + e); p = g.pts(s)
        w = torch.stack([noise(p / .5 + i * 7.3 + k, seed) for k in range(3)], -1) * .03
        f = box_f(p + w, c, R, hh, r)
        for k in range(3):                           # chipped corners
            a = rng.normal(size=3); a[0] = abs(a[0]) + .3; a /= np.linalg.norm(a); a = R @ a
            f = smax(f, ((p + w - T(c)) @ T(a)) - float((np.abs(R.T @ a) * hh).sum() * rng.uniform(.80, .97)), .012)
        g.F[s] = torch.minimum(g.F[s], f)
    g.apply(lambda p, F: torch.minimum(F, box_f(p, (-.12, 0, H * .35 - .5), np.eye(3), (D / 2 - .25, L / 2 - .35, H * .35 + .3), .05)))
    def det(p, F):
        s = noise(p / T([.35, .35, .12]), seed + 3)
        return F + .018 * fbm(p / T([.30, .30, .10]), 4, seed + 1) + .012 * sstep(.15, .2, s) + .004 * noise(p / .03, seed + 2)
    g.apply(det)
    finish_rock(g, name, 700000, moss=1.02, moss_sprigs=1500, sprig=(.022, .045), seed=seed, disp=(("granite_lichen", 1.15, .007), ("rock_cliff", 6., .03)), slot="Cliff", snow=.12, keep=0)
    print(name, f"{time.time()-t0:.1f}s", flush=True)

# ------------------------------------------------------------- stones
def ico(n):
    import trimesh
    m = trimesh.creation.icosphere(n); return T(m.vertices), torch.as_tensor(np.asarray(m.faces), device=DEV)
_ICO = {}
def cobble(rng, size, sub=4, round_=1.):
    """one water worn stone, star shaped. size = longest axis in metres. returns dict"""
    if sub not in _ICO: _ICO[sub] = ico(sub)
    U, F = _ICO[sub]; sd = int(rng.integers(1 << 20)); ax = np.array([1., rng.uniform(.62, .95), rng.uniform(.38, .75)]) / 2
    e = rng.uniform(2., 2.7); v = U / ((U.abs() ** e).sum(1, keepdim=True) ** (1 / e)) * T(ax)
    for i in range(int(rng.integers(1, 5))):       # soft worn facets
        a = rng.normal(size=3); a /= np.linalg.norm(a); d = float(np.sqrt(((a * ax) ** 2).sum()) * rng.uniform(.70, .93)); s = (v @ T(a)); v = v - T(a) * ((s - d).clamp(min=0) * .85)[:, None]
    n = vnormals(v, F); v = v + n * (.05 * noise(v * 2.6, sd) + .018 * noise(v * 7, sd + 1) + .007 * noise(v * 19, sd + 2))[:, None] * round_
    v = v * size; n = vnormals(v, F)
    return v.cpu().numpy(), F.cpu().numpy(), n.cpu().numpy()

def stones(name, sub, seed):
    """small stones x6: 0.2-0.5 m, half round"""
    rng = np.random.default_rng(seed); size = rng.uniform(.22, .5); s = np.array([1, rng.uniform(.65, .9), rng.uniform(.5, .7)]) * size
    m = s * .65 + .03; g = Grid(-m, m, .0032 * size / .35)
    g.apply(lambda p, F: granite_field(p, seed, s, n=12, lo=.68, k=.10, spall=.004, crack=int(seed % 2), rough=.45), 48)
    g.lo[2] += s[2] * .32; geo.NORM.update(scale=.22 / ((s[0] + s[1]) / 2))
    finish_rock(g, name, 90000, moss=.85 if seed % 3 else .5, moss_sprigs=5200, sprig=(.010, .02), seed=seed, disp=(("granite_lichen", 1.1, .004),), snow=.035)

def drop_pile(rng, R, spec, cell=.006, tries=10, spread=1.):
    """let stones fall one after another onto a height field; spec: list of (count, size lo, size hi, sub). returns merged dict"""
    n = int(2 * R / cell) + 1; H = np.zeros((n, n), np.float32); P, F, N, C = [], [], [], []; off = 0
    for cnt, lo, hi, sub in spec:
        for i in range(cnt):
            s = lo * (hi / lo) ** (rng.random() ** 1.4); v, f, nn = cobble(rng, s, sub)
            R3 = rotm(rng.uniform(0, 6.28), rng.normal(0, .16), rng.normal(0, .16)); v = v @ R3.T; nn = nn @ R3.T
            # lower and upper height field of the stone
            iu = np.round(v[:, :2] / cell).astype(int); r = np.abs(iu).max() + 1; m = 2 * r + 1
            lowh = np.full((m, m), 9., np.float32); up = np.full((m, m), -9., np.float32)
            dn = v[:, 2]; np.minimum.at(lowh, (iu[:, 0] + r, iu[:, 1] + r), dn); np.maximum.at(up, (iu[:, 0] + r, iu[:, 1] + r), dn)
            from scipy.ndimage import grey_dilation, grey_erosion
            k = 3 if s / cell < 40 else 5; lowh = -grey_dilation(-lowh, (k, k)); up = grey_dilation(up, (k, k)); ok = up > -8
            best = None
            for t in range(tries):
                a = rng.uniform(0, 6.28); rr = R * math.sqrt(rng.random()) ** spread * .93; x, y = rr * math.cos(a), rr * math.sin(a); ix, iy = int(round((x + R) / cell)), int(round((y + R) / cell))
                if ix - r < 0 or iy - r < 0 or ix + r >= n or iy + r >= n: continue
                W = H[ix - r:ix + r + 1, iy - r:iy + r + 1]; q = (W - lowh)[ok & (lowh < 8)]
                z = np.partition(q, -max(1, len(q) // 14))[-max(1, len(q) // 14)]     # let it sink a little between its neighbours
                if best is None or z + .9 * rr / R * s < best[0]: best = (z + .9 * rr / R * s, z, ix, iy)
            if best is None: continue
            _, z, ix, iy = best; W = H[ix - r:ix + r + 1, iy - r:iy + r + 1]; W[ok] = np.maximum(W[ok], (up + z)[ok])
            z -= (.28 if z < s * .4 else .05) * float(np.ptp(v[:, 2])); v = v + [ix * cell - R, iy * cell - R, z]; tone = rng.random(); P.append(v); F.append(f + off); N.append(nn); off += len(v)
            C.append(np.tile([1., 0, tone, rng.random()], (len(v), 1)))
    P, F, N, C = map(np.concatenate, (P, F, N, C))
    # occlusion from the final height field: how far below the surrounding surface
    import cv2
    Hb = cv2.GaussianBlur(cv2.dilate(H, np.ones((3, 3))), (0, 0), .02 / cell); ix = np.clip(((P[:, :2] + R) / cell).astype(int), 0, n - 1)
    C[:, 0] = np.clip(1 - (Hb[ix[:, 0], ix[:, 1]] - P[:, 2]) / .05, .22, 1) * np.where(N[:, 2] < -.2, .5, 1)
    return dict(P=P, T=F, N=N, COL=C, UV0=P[:, :2])

def groups():
    G = {"Cobbles_A": (.85, [(5, .22, .36, 5), (14, .10, .2, 4), (60, .04, .09, 3)], .035), "Cobbles_B": (1.25, [(9, .18, .34, 5), (30, .08, .16, 4), (110, .035, .075, 3)], .02),
         "Cobbles_C": (.7, [(2, .30, .42, 5), (12, .08, .16, 4), (70, .03, .07, 3)], .035), "Cobbles_D": (1.7, [(6, .28, .48, 5), (40, .10, .22, 4), (160, .04, .09, 3)], .045),
         "Pebbles_A": (.6, [(420, .018, .06, 2)], .008), "Pebbles_B": (.8, [(30, .05, .09, 3), (650, .015, .05, 2)], .01), "Pebbles_C": (.4, [(300, .012, .04, 2)], .006)}
    for i, (n, (R, spec, sink)) in enumerate(G.items()):
        d = drop_pile(np.random.default_rng(900 + i), R, spec, cell=.006 if n[0] == "C" else .004); d["P"][:, 2] -= sink; geo.NORM.update(scale=.9 / R if n[0] == "C" else 1.); save(n, [d], ["Cobble"])

if __name__ == "__main__":
    A = sys.argv[1:]; w = lambda n: not A or any(n.startswith(a) for a in A)
    for n in BOULDERS:
        if w(n): boulder(n)
    for n in LEDGES:
        if w(n): ledge(n)
    for i, s in enumerate((101, 104, 107, 110, 114, 119)):
        if w(f"Stone_{'ABCDEF'[i]}"): stones(f"Stone_{'ABCDEF'[i]}", 0, s)
    if w("Cobbles") or w("Pebbles"): groups()
