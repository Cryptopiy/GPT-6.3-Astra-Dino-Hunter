"""Camp props -> Source_Assets/camp/*.dmesh.   python Scripts/camp/props.py [names]
Slots: Boards, Wood, Bark, SplitWood, LogEnd, Char, Ash, Stone, Steel, Coffee, Brass, Glass, Wick, Flame, Copper, Card, CardIn, Leather, PageEdge, Page, Strap, Pencil
Vertex colour: r = soot/dirt 0..1, g = random per piece, b = ember glow 0..1, a = moss/free."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import *
from PIL import Image
R = np.random.default_rng(5)

def img(path, size=1024):
    p = ROOT / path
    if not p.exists(): return None
    im = Image.open(p).convert("L").resize((size, size), Image.LANCZOS); return np.asarray(im, float) / 255

def sample(a, u, v):
    """bilinear, wrapped; v up"""
    h, w = a.shape; x = (u % 1) * w - .5; y = ((1 - v) % 1) * h - .5; x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int); fx, fy = x - x0, y - y0
    g = lambda i, j: a[j % h, i % w]
    return (g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy

BH = img("Source_Assets/camp/tex/boards_H.png", 2048)          # the relief that also made the normal map (Scripts/camp/textures.py)
# the five boards of the picture between the dark gaps, v up
BOARD_ROWS = [(1 - b, 1 - a) for a, b in ((.008, .192), (.208, .394), (.409, .592), (.609, .791), (.806, .990))]
def board_rows():
    """v ranges of the single boards inside the boards texture (between the dark gaps)"""
    global BOARD_ROWS
    if BOARD_ROWS is None:
        if BH is None: BOARD_ROWS = [(i / 5 + .02, (i + 1) / 5 - .02) for i in range(5)]
        else:
            r = BH.mean(1); from scipy.ndimage import gaussian_filter1d as g; r = g(r, 2, mode="wrap"); base = g(r, 60, mode="wrap"); gap = r < base - .18
            idx = np.flatnonzero(gap); cuts = []
            for i in idx:
                if not cuts or i - cuts[-1][-1] > 12: cuts.append([i])
                else: cuts[-1].append(i)
            c = [(k[0], k[-1]) for k in cuts]; n = len(r); BOARD_ROWS = []
            for a, b in zip(c, c[1:] + [(c[0][0] + n, 0)]):
                lo, hi = a[1] + 7, b[0] - 7
                if hi - lo > 60: BOARD_ROWS.append((1 - hi / n, 1 - lo / n))
            print("boards in texture:", np.round(BOARD_ROWS, 3))
    return BOARD_ROWS

def plank(L, W, H, step=.004, seed=0, tile=.95, amp=.0011, wear=.006, r=.007):
    """weathered board along x, bottom z=0, real relief from the height map"""
    m = block((L, W, H), step, r, "Boards"); m.normals(); rows = board_rows(); lo, hi = rows[seed % len(rows)]; rng = np.random.default_rng(seed)
    uo = rng.random(); v = m.UV[:, 1] / W; v = np.abs((v + 1) % 2 - 1); u = m.UV[:, 0] / tile + uo
    end = m.end > 0; u = np.where(end, u * .35 + .3, u)
    U = np.stack([u, lo + v * (hi - lo)], 1)
    h = sample(BH, U[:, 0], U[:, 1]) if BH is not None else .5 + .5 * noise(m.P * (3, 140, 140), 1, seed, 3)
    q = m.P.copy(); top = np.clip(m.N[:, 2], 0, 1)
    # long waves, cupping, worn edges and splintered ends
    cup = ((q[:, 1] / (W / 2)) ** 2) * .0022 * rng.uniform(-.4, 1); wav = noise(q * (1.2, 2, 2) + seed * 7, 1, seed) * .003
    ed = np.clip((np.abs(q[:, 1]) - (W / 2 - .03)) / .03, 0, 1); wearn = np.clip(noise(q * (5, 3, 3) + seed, 1, seed + 3, 3) + .1, 0, 1)
    d = (h - .55) * amp * 2 - ed * wearn * wear * .6
    P = q + m.N * d[:, None]; P[:, 2] += cup + wav; s = np.sign(q[:, 0]); e = np.clip((np.abs(q[:, 0]) - (L / 2 - .05)) / .05, 0, 1)
    P[:, 0] -= s * e * (.006 + .010 * (noise(q * (0, 60, 25) + s[:, None] * 5, 1, seed + 9, 2) * .5 + .5) + .012 * wearn)
    m.P = P; m.UV = U; m.N = None; m.COL[:, 0] = np.clip(.25 * (1 - h) + .35 * (m.P[:, 2] < H * .4), 0, 1); m.COL[:, 1] = rng.random(); m.COL[:, 2] = 0; m.COL[:, 3] = 0; return m

def pole(path, r, seed=0, slot="Wood", seg=28, amp=.05, tile=.5):
    c = np.asarray(path, float); m = tube(c, r, seg, slot, uv=(tile, tile)); n = m.normals().N; rr = np.max(r)
    m.P = m.P + n * (noise(m.P * 14 + seed, 1, seed, 3) * rr * amp * 1.4 + noise(m.P * 70 + seed, 1, seed, 2) * rr * amp * .5)[:, None]; m.N = None; m.COL[:] = (.1, np.random.default_rng(seed).random(), 0, 0); return m

def nail(p, r=.0045):
    m = lathe(smooth_prof([(0, .0016), (r * .7, .0012, .001), (r, 0)][::-1], 4), 12, "Steel", (.15, .15)).move(p); m.COL[:] = (.9, .5, 0, 0); return m

# ---------------------------------------------------------------------------------------------------------------
def table():
    """1.92 x 0.93 m, top at z = 0.76, long side along Y? no: along X. Origin = centre on the ground."""
    ms = []; W = .182; H = .046; y0 = -2 * (W + .005); rng = np.random.default_rng(3); top = .76
    for i in range(5):
        L = 1.90 + rng.uniform(-.05, .05); b = plank(L, W, H, .0056, i); b.rot("x", rng.uniform(-.35, .35)).rot("z", rng.uniform(-.25, .25)).move((rng.uniform(-.02, .02), y0 + i * (W + .005), top - H)); ms.append(b)
        for x in (-.72, .72):
            for dy in (-.05, .05): ms.append(nail((x + rng.uniform(-.008, .008), y0 + i * (W + .005) + dy, top - .0002)))
    for x in (-.72, .72):  # battens, legs, stretchers
        b = plank(.86, .09, .045, .006, 7 + int(x > 0)); b.rot("z", 90).move((x, 0, top - H - .046)); ms.append(b)
        for y in (-.36, .36):
            l = plank(top - H - .012, .092, .082, .006, 11 + int(x > 0) * 2 + int(y > 0), r=.010); l.rot("y", -90).move((.041, 0, (top - H - .012) / 2)).rot("x", -5 * np.sign(y)); l.move((x + (.062 if x < 0 else -.062), y, 0)); ms.append(l)
        s = plank(.70, .075, .035, .006, 16 + int(x > 0)); s.rot("z", 90).move((x + (.012 if x < 0 else -.012), 0, .20)); ms.append(s)
    s = plank(1.40, .075, .035, .006, 19); s.move((0, 0, .236)); ms.append(s)
    save("table", ms)

def bark_h(): return img("Source_Assets/camp/tex/bark_H.png")

def split_log(L, r, a0, a1, seed, slot_face="SplitWood", bark="Bark", step=.006, thick=.013, wob=.02):
    """wedge of a round log along x from angle a0 to a1 (deg), bark outside, split faces, sawn ends. Heart of the log at the origin."""
    rng = np.random.default_rng(seed); nx = int(L / step) + 1; x = np.linspace(-L / 2, L / 2, nx); A0, A1 = math.radians(a0), math.radians(a1); full = a1 - a0 >= 359
    na = max(8, int((A1 - A0) * r / step) + 1); a = np.linspace(A0, A1, na); bh = bark_h(); ms = []
    lobes = 1 + .035 * np.sin(2 * a + rng.random() * 6) + .02 * np.sin(3 * a + rng.random() * 6)
    X, AA = np.meshgrid(x, a, indexing="ij"); RR = r * lobes[None, :] * (1 + .02 * np.sin(X * 6 + seed))
    U = np.stack([AA * r / .5 + seed * .37, X / .5 + seed * .21], -1).reshape(-1, 2)
    h = sample(bh, U[:, 0], U[:, 1]) if bh is not None else .5 + .5 * noise(np.stack([X * 20, np.cos(AA) * 6, np.sin(AA) * 6], -1).reshape(-1, 3), 1, seed, 4)
    rr = RR.reshape(-1) + (h - .6) * thick
    P = np.stack([X.reshape(-1), rr * np.cos(AA.reshape(-1)), rr * np.sin(AA.reshape(-1))], 1); T = grid(nx, na); ms.append(M(P, T, U, slot=bark))
    edge0, edge1 = P.reshape(nx, na, 3)[:, 0], P.reshape(nx, na, 3)[:, -1]
    f = P[T[len(T) // 2]]; n = np.cross(f[1] - f[0], f[2] - f[0])
    if n @ (f.mean(0) * (0, 1, 1)) < 0: ms[0].flip()
    if not full:
        nb = max(4, int(r / step) + 1); t = np.linspace(0, 1, nb)
        for e, k in ((edge0, 0), (edge1, 1)):
            Q = e[:, None] * t[None, :, None] + np.stack([x, 0 * x, 0 * x], 1)[:, None] * (1 - t[None, :, None]); Q = Q.reshape(-1, 3); ang = (A0 if k == 0 else A1); nn = np.array([0, -math.sin(ang), math.cos(ang)]) * (-1 if k == 0 else 1)
            tt = np.tile(t, nx); fib = noise(Q * (5, 95, 95) + seed + k * 9, 1, seed + k, 3) * .0042 + noise(Q * (3, 22, 22) + seed, 1, seed + 5, 2) * .008; Q = Q + nn * (fib * np.clip(np.minimum(tt, 1 - tt) * 8, 0, 1))[:, None]
            Tm = grid(nx, nb); m = M(Q, Tm, np.stack([tt * r / .3 + seed * .13, np.repeat(x, nb) / .3 + seed * .4], 1), slot=slot_face); f = Q[Tm[len(Tm) // 2]]; n = np.cross(f[1] - f[0], f[2] - f[0])
            if n @ nn < 0: m.flip()
            ms.append(m)
    for s, xi in ((-1, 0), (1, nx - 1)):  # sawn ends: disc uv around the heart
        ring = P.reshape(nx, na, 3)[xi]; nr = 14; t = np.linspace(0, 1, nr); Q = (ring[None] * t[:, None, None] + np.array([x[xi], 0, 0]) * (1 - t[:, None, None])).reshape(-1, 3)
        Q[:, 0] += noise(Q * (0, 60, 200) + s, 1, seed, 2) * .0012; T2 = grid(nr, na); m = M(Q, T2, np.stack([.5 + Q[:, 1] / (2 * r * 1.12) , .5 + Q[:, 2] / (2 * r * 1.12)], 1), slot="LogEnd"); q = Q[T2]; n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]).sum(0)      # the sum: single triangles at the heart have no area
        if n[0] * s < 0: m.flip()
        ms.append(m)
    g = rng.random()
    for m in ms: m.COL[:] = (0, g, 0, 0)
    return ms

def bench():
    """split log bench: half round log on two stumps. 1.55 m, seat 0.43 m, along x."""
    ms = []; r = .165; s = split_log(1.55, r, 180, 360, 2)
    for m in s: m.move((0, 0, .43)); ms.append(m)
    for x in (-.5, .5):
        for m in split_log(.33, .118 + .010 * (x > 0), 0, 360, 4 + int(x > 0)): m.rot("y", 90).rot("z", 40 * x).move((x, 0, .122)); m.COL[:, 0] = np.clip(.75 - m.P[:, 2] / .10, 0, .7); ms.append(m)      # stumps, a hand deep in the ground
    save("bench", ms)

def stone(size, seed, sub=5, soot_dir=None):
    V, F = ico(sub); s = np.asarray(size, float) / 2; k = 2.6; q = V / (np.abs(V) ** k).sum(1, keepdims=True) ** (1 / k)
    q = q * (1 + .16 * noise(V * 1.1 + seed * 3.1, 1, seed, 2)[:, None] + .035 * noise(V * 3.7 + seed, 1, seed + 5, 3)[:, None])
    P = q * s; m = M(P, F, slot="Stone"); n = m.normals().N; scale = s.mean()
    P = P + n * (noise(P * 45 + seed, 1, seed + 1, 4) * .0022 + noise(P * 14 + seed, 1, seed + 2, 2) * .0035)[:, None]
    m = M(P, F, P[:, :2] / .5, slot="Stone"); m.normals(); m.COL[:] = (0, np.random.default_rng(seed).random(), 0, 0); m.COL[:, 3] = np.clip(noise(P * 9 + seed, 1, seed + 8, 3) * 2.2 + m.N[:, 2] * .3 - .55, 0, 1); return m

def firering():
    """ring of 11 river stones, inner radius ~0.36 m; ash bed, coals, charred and half burnt logs. Glow in vertex blue, soot in red."""
    rng = np.random.default_rng(12); n = 11; ms = []; ang = np.linspace(0, 2 * math.pi, n, endpoint=False) + rng.uniform(-.05, .05, n)
    for i, a in enumerate(ang):
        L = rng.uniform(.27, .335); D = rng.uniform(.19, .24); H = rng.uniform(.17, .225); m = stone((D, L, H), 20 + i); m.rot("x", rng.uniform(-9, 9)).rot("y", rng.uniform(-12, 6)).rot("z", math.degrees(a) + rng.uniform(-12, 12)); m.move((math.cos(a) * .475, math.sin(a) * .475, H * .5 - .035 - rng.uniform(0, .015)))
        c = m.P[:, :2]; rad = np.linalg.norm(c, axis=1); inn = np.clip(1 - (rad - .37) / .13, 0, 1); inward = np.clip(-(m.N[:, 0] * math.cos(a) + m.N[:, 1] * math.sin(a)) * 1.2 + .25, 0, 1)
        m.COL[:, 0] = np.clip(inn * inward * 1.35 + noise(m.P * 16, 1, 3, 3) * .28 * inn, 0, 1); m.COL[:, 3] *= (1 - m.COL[:, 0]) * (rad > .47); ms.append(m)
    save("fire_stones", ms)
    # ash bed with lumps
    g = 260; u = np.linspace(-1, 1, g); X, Y = np.meshgrid(u * .47, u * .47, indexing="ij"); rr = np.sqrt(X ** 2 + Y ** 2); keep = rr < .465; p0 = np.stack([X, Y, 0 * X], -1).reshape(-1, 3)
    w1, w2 = worley(p0, 34, 4); w3, _ = worley(p0 + 3, 80, 9); z = .050 * np.exp(-(rr.reshape(-1) / .27) ** 2) + .012 * noise(p0 * 7, 1, 2, 3) + .016 * np.clip(.62 - w1, 0, 1) + .006 * np.clip(.6 - w3, 0, 1) + .004
    P = p0.copy(); P[:, 2] = z - .03 * np.clip((rr.reshape(-1) - .42) / .05, 0, 1); T = grid(g, g); T = T[keep.reshape(-1)[T].all(1)]; ash = M(P, T, P[:, :2] / .5, slot="Ash"); f = P[T[0]]
    if np.cross(f[1] - f[0], f[2] - f[0])[2] < 0: ash.flip()
    hot = np.exp(-(rr.reshape(-1) / .20) ** 2); ash.COL[:, 0] = np.clip(.35 * noise(p0 * 12, 1, 6, 3) + .35, 0, 1); ash.COL[:, 1] = .5; ash.COL[:, 2] = np.clip(hot * (noise(p0 * 26, 1, 8, 3) * 1.6 + .25) * np.clip(w2 - w1 < .16, 0, 1) * 1.6 + hot * .12, 0, 1); ash.COL[:, 3] = 0
    parts = [ash]
    for i in range(70):  # coals
        a = rng.uniform(0, 6.283); r = .30 * math.sqrt(rng.random()); s = rng.uniform(.012, .042); V, F = ico(3); q = np.sign(V) * np.abs(V) ** .55; q /= np.abs(q).max(); q = q * (1, rng.uniform(.55, .9), rng.uniform(.45, .8)) * s * (1 + .18 * noise(V * 2 + i, 1, i, 2))[:, None]
        m = M(q, F, q[:, :2] / .3 + rng.random(2), slot="Char"); m.rot("x", rng.uniform(0, 360)).rot("y", rng.uniform(0, 360)); zz = .050 * math.exp(-(r / .27) ** 2) + s * .22; m.move((r * math.cos(a), r * math.sin(a), zz)); m.normals(); m.COL[:] = (1, rng.random(), 0, 0)
        m.COL[:, 2] = np.clip((-m.N[:, 2] * .6 + .35 + noise(m.P * 40, 1, i, 2) * .5) * math.exp(-(r / .22) ** 2) * 1.5, 0, 1); parts.append(m)
    def burnt(L, r, a0, a1, seed, hotx):
        """hotx: x along the log where it burns (sign = side). left end stays wood"""
        out = split_log(L, r, a0, a1, seed, step=.0045)
        for m in out:
            x = m.P[:, 0]; k = np.clip((x * hotx[1] - hotx[0] + noise(m.P * 9, 1, seed, 3) * .07) / .10, 0, 1); m.normals(); w1, w2 = worley(m.P * (1, 1.5, 1.5), 34, seed); crack = np.clip(1 - (w2 - w1) / .16, 0, 1)
            m.P = m.P - m.N * (k * (crack * .008 + .006 + .012 * np.clip((x * hotx[1] - hotx[0] - .1) * 3, 0, 1)))[:, None]; m.N = None; m.COL[:, 0] = np.maximum(k, .0); m.COL[:, 2] = np.clip(k * (crack ** 3 * .9 + .55 * np.clip(noise(m.P * 11 + 5, 1, seed, 3) * 1.6 - .25, 0, 1) * crack) * np.clip(1.15 - np.abs(x * hotx[1] - hotx[0] - .16) / .24, 0, 1), 0, 1)
        return out
    A = burnt(.78, .062, 0, 360, 31, (.02, 1)); [m.rot("x", 200).rot("y", -13).rot("z", 28).move((-.02, .05, .155)) for m in A]
    B = burnt(.62, .055, 20, 340, 33, (-.08, -1)); [m.rot("x", 90).rot("y", 9).rot("z", -32).move((.12, -.10, .088)) for m in B]
    C = burnt(.44, .045, 0, 180, 35, (-.15, 1)); [m.rot("x", 40).rot("y", -4).rot("z", 95).move((-.10, .13, .075)) for m in C]
    D = burnt(.36, .042, 30, 210, 36, (-.18, 1)); [m.rot("x", 200).rot("y", 3).rot("z", -70).move((.17, .10, .07)) for m in D]
    for m in A + B + C + D: m.rot("z", 58)      # the big log lies across the view from the seat
    save("fire_bed", parts + A + B + C + D, {"logs": [[-.02, .05, .155], [.12, -.10, .088]]})

def firewood():
    """stack of split fir, 0.9 m wide, 0.45 m deep (logs along x), about 0.42 m high. Every piece is dropped on the ones below it."""
    rng = np.random.default_rng(8); ms = []; seed = 40; kinds = [(0, 180), (0, 90), (0, 120), (0, 100), (0, 180), (0, 110)]
    G0 = .01; top = np.zeros((160, 160))                    # height field of the pile, 1 cm cells round the origin
    def drop(w):
        P = np.concatenate([m.P for m in w]); ix = np.clip((P[:, 0] / G0 + 80).astype(int), 0, 159); iy = np.clip((P[:, 1] / G0 + 80).astype(int), 0, 159)
        lo = np.full(top.shape, 9.); np.minimum.at(lo, (ix, iy), P[:, 2]); hi = np.full(top.shape, -9.); np.maximum.at(hi, (ix, iy), P[:, 2]); on = lo < 8; dz = np.percentile((top - lo)[on], 98.5) - .002
        for m in w: m.move((0, 0, dz))
        top[on] = np.maximum(top, hi + dz)[on]; ms.extend(w)
    for row in range(4):
        y = -.42 + (row % 2) * .06 + row * .012 + rng.uniform(0, .02)
        while y < .40 - row * .045:
            seed += 1; k = kinds[rng.integers(len(kinds))]; r = rng.uniform(.072, .098); L = rng.uniform(.40, .46); w = split_log(L, r, k[0], k[1], seed, step=.0075); mid = (k[0] + k[1]) / 2; half = k[1] >= 180
            turn = -mid - 90 if rng.random() < (.75 if half else .5) else 90 - mid             # bark down or bark up, always lying on a stable side
            a, b, c = rng.uniform(-9, 9), rng.uniform(-3.5, 3.5), rng.uniform(-.022, .022)      # one draw for all parts of a piece
            for m in w: m.rot("x", turn + a).rot("z", b).move((c, y + r * (.95 if half else .75), 0))
            drop(w); y += r * (1.86 if half else 1.5)
    for i in range(3):  # some beside it
        seed += 1; w = split_log(.42, .085, 0, 110, seed, step=.0075)
        a, b = rng.uniform(-6, 6), rng.uniform(-30, 55)
        for m in w: m.rot("x", 90 - 55 + 180 * (i == 1) + a).rot("z", b).move((.52 + i * .05, -.34 + i * .27, 0))
        drop(w)
    for m in ms: m.P[:, 2] -= .008; m.COL[:, 0] = np.clip(.55 - m.P[:, 2] / .07, 0, .55)
    save("firewood", ms)

def mug():
    """steel mug of Style/08: 9 cm high, 9.2 cm wide, handle towards +Y (left)."""
    H = .092; r0, r1 = .0445, .0475; t = .0011
    out = [(0, .0025), (r0 - .006, .0025, .001), (r0 - .004, 0, .001), (r0 - .001, .0008, .002), (r0 + .0002, .006, .003), (r1, H - .004)]
    a = np.linspace(-90, 180, 12); rim = [(r1 + .0018 + math.cos(math.radians(k)) * .0021, H - .0021 + math.sin(math.radians(k)) * .0021) for k in a][1:]
    inn = [(r1 - t, H - .006), (r0 - t, .010, .006), (r0 - .008, .004, .003), (0, .004)]
    prof = np.vstack([smooth_prof(out, 6), rim, smooth_prof(inn, 6)]); b = lathe(prof, 128, "Steel", (.15, .15))
    ang = np.arctan2(b.P[:, 1], b.P[:, 0]); den = noise(np.stack([np.cos(ang) * 2.2, np.sin(ang) * 2.2, b.P[:, 2] * 30], 1), 1, 5, 2); rad = np.linalg.norm(b.P[:, :2], axis=1); k = np.clip(den - .45, 0, 1) * .006 * np.clip(b.P[:, 2] / .02, 0, 1) * np.clip((H - .008 - b.P[:, 2]) / .02, 0, 1)
    b.P[:, :2] *= (1 - k / np.maximum(rad, .01))[:, None]; b.N = None; b.COL[:] = (0, .3, 0, 0); b.COL[:, 0] = np.clip(.5 - b.P[:, 2] / .05, 0, .5) + .55 * ((rad < r1 - t * .5) & (b.P[:, 2] > .006)) * np.clip(1.3 - b.P[:, 2] / .075, .2, 1)
    # band handle with flat ends
    c = np.array([(0, r1 - .0002, .079), (0, r1 + .012, .0805), (0, r1 + .028, .078), (0, r1 + .037, .066), (0, r1 + .036, .046), (0, r1 + .026, .029), (0, r1 + .012, .0205), (0, r0 + .001, .018)]); from scipy.interpolate import CubicSpline
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]; cc = CubicSpline(s, c)(np.linspace(0, s[-1], 60)); tn = np.gradient(cc, axis=0); tn /= np.linalg.norm(tn, axis=1, keepdims=True); up = np.cross(tn, (1, 0, 0)); w, th = .0075, .0011
    q = [(math.copysign(abs(math.cos(t_)) ** .35, math.cos(t_)) * w, math.copysign(abs(math.sin(t_)) ** .6, math.sin(t_)) * th + abs(math.cos(t_)) ** 6 * .0010) for t_ in np.linspace(0, 2 * math.pi, 33)]
    P = np.stack([cc + (1, 0, 0) * np.array(k_[0]) + up * k_[1] for k_ in q], 0).reshape(-1, 3); h = M(P, grid(33, 60), np.stack([np.repeat(np.linspace(0, .22, 33), 60), np.tile(np.linspace(0, .8, 60), 33)], 1), slot="Steel"); f = h.P[h.T[200]]; n = np.cross(f[1] - f[0], f[2] - f[0]); ci = cc[h.T[200][0] % 60]
    if n @ (f.mean(0) - ci) < 0: h.flip()
    h.COL[:] = (.2, .6, 0, 0); ms = [b, h]
    for z, r in ((.079, r1), (.018, r0 + .0015)):
        for dx in (-.0, ): v = lathe(smooth_prof([(.0028, 0), (.0026, .0012, .0008), (0, .0018)], 4), 14, "Steel", (.15, .15)); v.rot("x", -90).move((dx, r + .0008, z)); v.COL[:] = (.5, .5, 0, 0); ms.append(v)
    lvl = .066; rr = np.linspace(0, 1, 14); th_ = np.linspace(0, 2 * math.pi, 65); P = np.stack([np.outer(rr, np.cos(th_)) * (r1 - .0018), np.outer(rr, np.sin(th_)) * (r1 - .0018), np.repeat((lvl + .0012 * rr ** 14)[:, None], 65, 1)], -1).reshape(-1, 3); cf = M(P, grid(14, 65), P[:, :2] / .1, slot="Coffee"); cf.COL[:] = (0, 0, 0, 0); ms.append(cf)
    save("mug", ms)

def lantern():
    """brass storm lantern of References/ui_art/loading.png and camp/lantern: 0.30 m to the cap. Flame at z = 0.125"""
    ms = []; B = lambda pr, seg=72, soot=.15: (lambda m: (m.COL.__setitem__(slice(None), (soot, .5, 0, 0)), ms.append(m))[1])(lathe(pr, seg, "Brass", (.15, .15)))
    B(smooth_prof([(0, .002), (.058, .002, .002), (.062, 0, .002), (.064, .004, .002), (.0635, .010, .002), (.060, .012, .002), (.0605, .034, .006), (.052, .043, .008), (.034, .0475, .004), (.031, .050, .002), (.031, .060, .002), (.026, .062, .002), (.026, .068, .001), (.034, .070, .002), (.0355, .076, .002), (.036, .082, .001), (.033, .083, .001), (.033, .078), (.012, .079), (.008, .090, .001), (.0045, .092, .001), (.0045, .096), (0, .096)], 6))
    B(smooth_prof([(.026, .190), (.0345, .188, .001), (.0355, .192, .001), (.035, .200, .002), (.031, .203, .002), (.031, .222, .002), (.034, .225, .001), (.034, .231, .001), (.028, .236, .003), (.026, .246, .002), (.026, .250)], 6), soot=.5)
    B(smooth_prof([(.022, .250), (.036, .2495, .001), (.0375, .252, .001), (.034, .260, .006), (.018, .268, .004), (.007, .270, .001), (.006, .276, .002), (.0, .278)], 6), soot=.5)
    for a in np.linspace(0, 2 * math.pi, 10, endpoint=False):  # vent posts
        ms.append(tube(line((.0262 * math.cos(a), .0262 * math.sin(a), .246), (.0262 * math.cos(a), .0262 * math.sin(a), .252), 3), .0012, 6, "Brass", (.15, .15)))
    m = lathe(smooth_prof([(.0, .0725 + .019), (.018, .0725 + .019, .001), (.0185, .076 + .019, .001), (.013, .084 + .019, .003), (.006, .087 + .019)], 5), 40, "Brass", (.15, .15)); m.move((0, 0, -.004)); m.COL[:] = (.4, .4, 0, 0); ms.append(m)
    ms.append(tube(np.array([(0, 0, .098), (0, 0, .108)]), .0024, 10, "Wick")); ms[-1].COL[:] = (1, 0, .6, 0)
    # side pipes
    from scipy.interpolate import CubicSpline
    for s in (-1, 1):
        c = np.array([(0, .056, .024), (0, .068, .031), (0, .079, .050), (0, .083, .085), (0, .083, .125), (0, .081, .170), (0, .074, .197), (0, .058, .209), (0, .034, .212)]) * (1, s, 1); k = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]; p = CubicSpline(k, c)(np.linspace(0, k[-1], 70)); m = tube(p, .0072, 20, "Brass", (.15, .15)); m.COL[:] = (.12, .5, 0, 0); ms.append(m)
        ms.append(lathe(smooth_prof([(.0105, -.003), (.0105, .003, .001), (.0075, .004)], 4), 20, "Brass", (.15, .15)).rot("x", -90 * s).move((0, s * .034, .212))); ms[-1].COL[:] = (.3, .5, 0, 0)
        e = tube(np.array([(0, s * .083, .190), (0, s * .092, .192)]), .0022, 10, "Brass", (.15, .15)); e.COL[:] = (.3, .5, 0, 0); ms.append(e)
    # guard wires (two hoops and an X)
    G = lambda z: np.interp(z, [.083, .100, .125, .150, .175, .190], [.034, .044, .0495, .047, .038, .034]) + .0035
    for z in (.108, .160):
        a = np.linspace(0, 2 * math.pi, 65); m = tube(np.stack([G(z) * np.cos(a), G(z) * np.sin(a), 0 * a + z], 1), .0011, 8, "Brass", (.15, .15), cap=False); m.COL[:] = (.4, .5, 0, 0); ms.append(m)
    for f in (0, math.pi):
        for d in (1, -1):
            t = np.linspace(0, 1, 50); a = f + d * (t - .5) * 1.9; z = .086 + t * .100; m = tube(np.stack([G(z) * np.cos(a), G(z) * np.sin(a), z], 1), .0011, 8, "Brass", (.15, .15)); m.COL[:] = (.4, .5, 0, 0); ms.append(m)
    # bail handle, laid back a little
    a = np.linspace(-.06, math.pi + .06, 60); p = np.stack([0 * a, np.cos(a) * .092, np.sin(a) * .118], 1); h = tube(p, .0014, 8, "Brass", (.15, .15)); h.rot("y", 28).move((0, 0, .192)); h.COL[:] = (.35, .5, 0, 0); ms.append(h)
    save("lantern", ms)
    z = np.linspace(.0835, .1895, 40); gl = lathe(np.stack([G(z) - .0035, z], 1), 72, "Glass", (.15, .15)); gl.COL[:] = (0, 0, 0, 0); gl.COL[:, 0] = np.clip((gl.P[:, 2] - .14) / .05, 0, 1); save("lantern_glass", [gl])
    z = np.linspace(0, 1, 30); w = .0068 * np.sin(np.clip(z * 1.02 + .02, 0, 1) ** .62 * math.pi) ** .9 * (1 - .25 * z); fl = lathe(np.stack([np.maximum(w, .0001), z * .036], 1), 24, "Flame"); fl.UV[:, 1] = np.tile(z, 25); fl.move((0, 0, .1055)); fl.COL[:] = 1; save("lantern_flame", [fl])

def cartridge():
    """.300 class hunting round, lies along +X? stands on its base, 85 mm"""
    br = smooth_prof([(0, .0004), (.0062, .0004, .0003), (.0065, 0, .0002), (.00676, .0004, .0003), (.00676, .0012, .0003), (.0061, .0016, .0002), (.0061, .0026, .0002), (.00652, .0036, .0003), (.0062, .0540, .001), (.00432, .0592, .001), (.00430, .0665, .0002), (.0040, .0666)], 4)
    m = lathe(br, 40, "Brass", (.15, .15)); m.COL[:] = (0, .8, 0, 0)
    z = np.linspace(0, 1, 24); og = lathe(np.vstack([[(.0040, .0660)], np.stack([.0039 * np.sqrt(np.clip(1 - z ** 2.2, 0, 1)) + .00055 * (1 - z) * 0 + .0003 * z, .0672 + z * .0180], 1), [(0, .0852)]]), 40, "Copper", (.1, .1)); og.COL[:] = (0, .5, 0, 0)
    pr = lathe([(.0026, -.00001), (.0024, -.0001), (0, -.0001)][::1], 20, "Copper", (.1, .1)); pr.COL[:] = (.3, .2, 0, 0); pr.flip()
    return [m, og, pr]

def cartridges():
    save("cartridge", cartridge()); rng = np.random.default_rng(4); ms = []
    spots = [((0, 0), 0), ((.021, .003), 0), ((.041, -.002), 0), ((.062, .004), 0), ((.083, .001), 0)]
    for (x, y), _ in spots:
        c = cartridge(); a = rng.uniform(0, 360); [m.rot("z", a).move((x, y, 0)) for m in c]; ms += c
    for (x, y, a) in ((.03, -.055, 25), (.075, -.075, -38)):
        c = cartridge(); [m.rot("y", 90 - .6).rot("z", a).move((x, y, .0067)) for m in c]; ms += c
    save("cartridges", ms)

def ammo_box():
    """worn cardboard box, open lid beside it leaning, 95 x 64 x 70 mm? shallow tray with rounds standing"""
    ms = []; L, W, H, t = .108, .072, .062, .0011
    def wall(l, h, seed): m = block((l, t, h), .003, .0004, "Card"); m.UV = np.stack([.12 + (m.P[:, 0] / l + .5) * .76, .5 + (m.P[:, 2] / h - .5) * .30], 1); m.P[:, 1] += noise(m.P * 40 + seed, 1, seed, 2) * .0008; m.N = None; m.COL[:] = (.1, .5, 0, 0); return m
    for s, l, a, y in ((1, L, 0, W / 2), (-1, L, 180, -W / 2)): ms.append(wall(l, H, 1).rot("z", a).move((0, y, 0)))
    for a, x in ((90, L / 2), (-90, -L / 2)): ms.append(wall(W, H, 2).rot("z", a).move((x, 0, 0)))
    b = block((L, W, t), .004, .0004, "CardIn"); b.COL[:] = (.3, .5, 0, 0); ms.append(b)
    rng = np.random.default_rng(6)
    for i in range(6):
        for j in range(4):
            if (i, j) in ((5, 0), (5, 1), (4, 0), (5, 2), (4, 1)): continue
            c = cartridge(); [m.rot("y", 180).move((0, 0, .0855)).rot("z", rng.uniform(0, 360)).rot("y", rng.uniform(-1, 1)).move((-.043 + i * .0172, -.0265 + j * .0177, t - .0245 + 0)) for m in c]
            c = [m for m in c]; [m.move((0, 0, .0)) for m in c]; ms += [m for m in c]
    # rounds stand head up: bullet ends would pierce the floor, cut below
    cut = [];
    for m in ms:
        if m.slot in ("Brass", "Copper"):
            ok = (m.P[m.T][:, :, 2] > .001).any(1); m.T = m.T[ok]; m.P[:, 2] = np.maximum(m.P[:, 2], .001)
        if len(m.T): cut.append(m)
    save("ammo_box", cut)
    lid = []; H2 = .030; L2, W2 = L + .004, W + .004
    top = block((L2, W2, t), .0025, .0005, "Card"); top.UV = np.stack([.1 + (top.P[:, 0] / L2 + .5) * .8, .5 + (top.P[:, 1] / W2) * .533], 1); top.P[:, 2] += H2 + noise(top.P * 18, 1, 3, 2) * .0012; top.N = None; top.COL[:] = (.1, .5, 0, 0); lid.append(top)
    for s, l, a, x, y in ((1, L2, 0, 0, W2 / 2), (-1, L2, 180, 0, -W2 / 2), (1, W2, 90, L2 / 2, 0), (-1, W2, -90, -L2 / 2, 0)): m = wall(l, H2, 4); m.UV[:, 1] = .5 + (m.UV[:, 1] - .5) * .4; lid.append(m.rot("z", a).move((x, y, 0)))
    save("ammo_lid", lid)

# ---------------------------------------------------------------------------------------------------------------
BW, BHh, BT = .172, .215, .0165   # page width, page height, thickness of one half (Camp/DinoCamp.cpp uses the same numbers)
def page_curve(s):
    """height of the page surface above the leather at s = distance from the spine 0..1"""
    return BT - .0115 * np.exp(-s * 16) + .0016 * np.exp(-((s - .20) * 7) ** 2) - .0012 * s ** 3

def book():
    """Book space: x = to the top of the page, y = LEFT in the file (right in Unreal is -y here). Open pose, spine on x axis, lies on z=0."""
    def half(side):  # side = -1 right half (file -y), +1 left half
        ms = []; r = np.random.default_rng(3 + side)
        # leather board with a turned-in edge
        cw, ch, ct = BW + .006, BHh + .010, .0030
        b = block((ch, cw, ct), .0025, .0014, "Leather", uv=.15); b.normals(); n = b.N; q = b.P.copy(); q = q + n * (noise(q * 30, 1, 5 + side, 3) * .00045 + noise(q * 160, 1, 9, 2) * .00012)[:, None]
        c = np.clip((np.maximum(np.abs(b.P[:, 0]) - (ch / 2 - .012), 0) * np.maximum(np.abs(b.P[:, 1]) - (cw / 2 - .012), 0)) / .000144, 0, 1); q[:, 2] += c * .0011; b.P = q; b.N = None; b.move((0, side * (cw / 2 + .0005), 0)); b.COL[:] = (0, .5, 0, 0); b.COL[:, 0] = .15; ed = np.minimum(ch / 2 - np.abs(b.P[:, 0]), cw / 2 - np.abs(b.P[:, 1] - side * (cw / 2 + .0005))); b.COL[:, 3] = np.clip(1 - ed / .006, 0, 1); ms.append(b)
        # page block: three sides with paper edges, small steps between the gatherings
        nl = 46; ns = 60; s = np.linspace(0, 1, ns); top = page_curve(s)
        def side_strip(P0, P1, zt, npts):
            """vertical paper edge from P0 to P1 (arrays (npts,2)), z from ct to zt"""
            k = np.linspace(0, 1, nl); PP = []
            for i, kk in enumerate(k):
                off = (.0006 * noise(np.stack([P0[:, 0] * 60, P0[:, 1] * 60, np.full(npts, i * 7.7)], 1), 1, 11 + side, 1) + (r.random() - .5) * .0008)[:, None]; PP.append(np.concatenate([P0 + P1 * off, (ct * .9 + (zt - ct * .9) * kk)[:, None]], 1))
            P = np.stack(PP, 1).reshape(-1, 3); T = grid(npts, nl); m = M(P, T, np.stack([np.repeat(np.linspace(0, 1, npts), nl) * 1.5, np.tile(k, npts)], 1), slot="PageEdge"); f = P[T[len(T) // 2]]; nn = np.cross(f[1] - f[0], f[2] - f[0])
            if nn[:2] @ P1[len(P1) // 2] < 0: m.flip()
            m.COL[:] = (0, .5, 0, 0); m.COL[:, 0] = np.tile(r.random(nl), npts); return m
        y = side * s * BW
        for e in (-1, 1): ms.append(side_strip(np.stack([np.full(ns, e * BHh / 2), y], 1), np.stack([np.full(ns, float(e)), 0 * y], 1), top, ns))
        x = np.linspace(-BHh / 2, BHh / 2, 60); ms.append(side_strip(np.stack([x, np.full(60, side * BW)], 1), np.stack([0 * x, np.full(60, float(side))], 1), np.full(60, top[-1]), 60))
        g = surf(lambda u, v: np.stack([(u - .5) * BHh, side * v * BW, page_curve(v) - .00025], 1), 3, ns, slot="PageEdge"); f = g.P[g.T[0]]
        if np.cross(f[1] - f[0], f[2] - f[0])[2] < 0: g.flip()
        g.COL[:] = (.5, .5, 0, 0); ms.append(g)
        save("book_half_" + ("l" if side > 0 else "r"), ms)
        # the written page: uv = where it lies in the picture of the whole spread (v up)
        p = surf(lambda u, v: np.stack([(u - .5) * BHh, side * v * BW, page_curve(v) + .0001 + .0004 * noise(np.stack([u * 5, v * 4, 0 * u + side], 1), 1, 8, 2) * v], 1), 24, ns, slot="Page"); p.UV = np.stack([.5 - side * .5 * np.tile(s, 24), np.repeat(np.linspace(0, 1, 24), ns)], 1); f = p.P[p.T[0]]
        if np.cross(f[1] - f[0], f[2] - f[0])[2] < 0: p.flip()
        p.COL[:] = (0, 0, 0, 0); p.COL[:, 0] = np.tile(np.exp(-s * 22) * .75 + np.exp(-s * 6) * .16, 24); save("book_page_" + ("l" if side > 0 else "r"), [p])
    half(-1); half(1)
    # leaf that turns: flat sheet at z = 0, bent in the material; uv0.x = distance from the spine 0..1, uv0.y = page height; bounds are extended by the importer
    s = np.linspace(0, 1, 49); lf = surf(lambda u, v: np.stack([(u - .5) * BHh, -v * BW, 0 * u + BT], 1), 13, 49, slot="Page"); lf.UV = np.stack([np.tile(s, 13), np.repeat(np.linspace(0, 1, 13), 49)], 1); f = lf.P[lf.T[0]]
    if np.cross(f[1] - f[0], f[2] - f[0])[2] < 0: lf.flip()
    lf.COL[:] = 0; save("book_leaf", [lf])
    # spine of the closed book, half round, at y > 0 of the hinge (file left)
    a = np.linspace(-90, 90, 24); prof = np.stack([np.cos(np.radians(a)) * .0105, BT + np.sin(np.radians(a)) * (BT + .0002)], 1); x = np.linspace(-BHh / 2 - .005, BHh / 2 + .005, 60); P = np.stack([np.repeat(x, 24), np.tile(prof[:, 0], 60), np.tile(prof[:, 1], 60)], 1)
    P[:, 1] += .0009 * sum(np.exp(-((P[:, 0] - k) / .0022) ** 2) for k in (-.07, -.024, .024, .07)) + noise(P * 60, 1, 3, 2) * .0002; sp = M(P, grid(60, 24), np.stack([P[:, 0] / .15, np.tile(np.linspace(0, .22, 24), 60)], 1), slot="Leather"); f = sp.P[sp.T[300]]; n = np.cross(f[1] - f[0], f[2] - f[0])
    if n @ (f.mean(0) - np.array([f[:, 0].mean(), 0, BT])) < 0: sp.flip()
    inner = sp.copy().flip(); sp.COL[:] = (.1, .5, 0, 0); sp.COL[:, 3] = .3; inner.COL[:] = (.6, .5, 0, 0); save("book_spine", [sp, inner])
    # strap round the closed book, stud, pencil in a loop
    z1 = 2 * BT + .0004; y0, y1 = .0112, -(BW + .0070); rr = .003; path = []
    def arc(cy, cz, a0, a1): return [(cy + rr * math.cos(math.radians(a)), cz + rr * math.sin(math.radians(a))) for a in np.linspace(a0, a1, 8)]
    ring = arc(y0 - .001, .0032, 0, -90) + arc(y1 + .003, .0032, 270, 180) + arc(y1 + .003, z1 - .002, 180, 90) + arc(y0 - .004, z1 - .002, 90, 0); ring = np.array(ring + ring[:1]); dd = np.r_[0, np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))]; t = np.linspace(0, dd[-1], 260); C = np.stack([np.interp(t, dd, ring[:, 0]), np.interp(t, dd, ring[:, 1])], 1)
    tn = np.gradient(C, axis=0); tn /= np.linalg.norm(tn, axis=1, keepdims=True); nn = np.stack([tn[:, 1], -tn[:, 0]], 1); ctr = C.mean(0); nn *= np.sign(((C - ctr) * nn).sum(1, keepdims=True)); w = .0085; Q = []
    for (dx, dz) in ((-w, 0), (-w * .93, .0013), (w * .93, .0013), (w, 0)): Q.append(np.stack([np.full(260, dx + .02) + .0004 * np.sin(t * 90), C[:, 0] + nn[:, 0] * dz, C[:, 1] + nn[:, 1] * dz], 1))
    P = np.stack(Q, 1).reshape(-1, 3); st = M(P, grid(260, 4), np.stack([np.repeat(t / .15, 4), np.tile([0, .02, .10, .12], 260)], 1), slot="Strap"); f = st.P[st.T[8]]; n = np.cross(f[1] - f[0], f[2] - f[0]); k = nn[int(t.size * 0)]
    if n[1:] @ nn[2] < 0: st.flip()
    st = hard(st, 35); st.COL[:] = (.35, .5, 0, .4); stud = lathe(smooth_prof([(.0052, 0, .0008), (.0050, .0016, .001), (.003, .0028, .001), (0, .0031)], 5), 28, "Brass", (.15, .15)).move((.02, -.030, z1 + .0014)); stud.COL[:] = (.2, .5, 0, 0)
    hexa = [(math.cos(a) * .0036, math.sin(a) * .0036) for a in np.linspace(0, 2 * math.pi, 7)]; L = .118; px = np.array([-L / 2, L / 2 - .016, L / 2 - .015, L / 2 - .004, L / 2]); rs = np.array([1, 1, .98, .28, .02]); P = np.array([[x_, h[0] * k_, h[1] * k_] for h in hexa for x_, k_ in zip(px, rs)]); pc = M(P, grid(7, 5), np.stack([np.repeat(np.arange(7) / 6, 5), np.tile([0, .7, .71, .95, 1.], 7)], 1), slot="Pencil"); f = pc.P[pc.T[8]]; n = np.cross(f[1] - f[0], f[2] - f[0])
    if n[1:] @ f.mean(0)[1:] < 0: pc.flip()
    pc = hard(pc, 25); pc.rot("z", 3).move((-.012, y1 - .0040, .0085)); pc.COL[:] = (0, .5, 0, 0); save("book_strap", [st, stud, pc])

def seat():
    """round log to sit on at the fire, 1.15 m, 0.30 m thick"""
    ms = split_log(1.15, .15, 0, 360, 61, step=.007)
    for m in ms: m.move((0, 0, .138))
    save("seat", ms)

ALL = dict(book=book, seat=seat, table=table, bench=bench, firering=firering, firewood=firewood, mug=mug, lantern=lantern, cartridges=cartridges, ammo_box=ammo_box)
if __name__ == "__main__":
    for n in (sys.argv[1:] or ALL): ALL[n]()
