"""Textures of the rifle from the mesh itself (position, normal, curvature, baked occlusion) plus solid 3D procedural wood / steel and,
where present, Astra planks (References/rifle/mat_walnut_*.png).
  python Scripts/rifle/textures.py [wood metal scope brass]      on the GPU slot (under 2 GB of VRAM), RIFLE_CPU=1 for CPU
Writes Source_Assets/rifle/rifle_<wood|metal|scope>_{C,N,ORM}.png and rifle_brass_* (cartridge, case, bullet share one look, own uv each)."""
import sys, os, time, glob
import numpy as np, cv2, torch
import torch.nn.functional as F
from scipy.ndimage import distance_transform_edt
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); W = ROOT + "/Work/rifle/"; OUT = ROOT + "/Source_Assets/rifle/"; ORIGIN = np.array([-60., 0, -45.])
torch.set_num_threads(4); DEV = "cuda" if torch.cuda.is_available() and os.environ.get("RIFLE_CPU") is None else "cpu"
VOL = {}


def vol(seed):
    if seed not in VOL: VOL[seed] = torch.from_numpy(np.pad(np.random.default_rng(seed).random((64, 64, 64), np.float32), ((0, 1),) * 3, mode="wrap"))[None, None].to(DEV)
    return VOL[seed]


def noise(P, scale, seed=0, octaves=1, gain=.5):
    return torch.cat([noise_(P[i:i + 1500000], scale, seed, octaves, gain) for i in range(0, len(P), 1500000)])


def noise_(P, scale, seed=0, octaves=1, gain=.5):
    """value noise 0..1 (mean .5) at P (n,3) in mm; scale = cell size in mm per axis or scalar"""
    s = torch.tensor(np.broadcast_to(np.asarray(scale, np.float32), 3).copy(), device=DEV); v = vol(seed); out = 0; a = 1; t = 0
    for o in range(octaves):
        q = P / s * (2 ** o) + 11.37 * (o + 1); i = torch.floor(q); f = q - i; f = f * f * (3 - 2 * f); q = torch.remainder(i, 64) + f
        g = (q / 64 * 2 - 1).flip(1)[None, None, None]; out = out + a * F.grid_sample(v, g, mode="bilinear", align_corners=True)[0, 0, 0, 0]; t += a; a *= gain
    return out / t


def patient(f, *a):
    """the PC runs out of commit memory now and then: wait and try again"""
    for k in range(60):
        try: return f(*a)
        except (MemoryError, RuntimeError, cv2.error) as e:
            if not isinstance(e, MemoryError) and "memory" not in str(e).lower(): raise
            time.sleep(5)
    raise MemoryError


def ss(a, b, x): t = ((x - a) / (b - a)).clamp(0, 1); return t * t * (3 - 2 * t)


def lerp(a, b, t): return a + (b - a) * t


class Maps:
    def __init__(s, npz, mat, size, ao):
        s.cache = {}; d = np.load(npz, allow_pickle=True); mats = [str(m) for m in d["mats"]]; sel = np.where(d["MAT"] == mats.index(mat))[0]; T = d["T"][sel]; uv = d["UV"].astype(np.float64); px = np.stack([uv[:, 0] * size, (1 - uv[:, 1]) * size], 1); s.size = size; s.parts = [str(p) for p in d["parts"]]
        idm = np.full((size, size), -1, np.int32); q = np.round((px[T] - .5) * 256).astype(np.int32)
        for i in range(len(T)): cv2.fillConvexPoly(idm, q[i], i, lineType=8, shift=8)
        s.cover = idm >= 0; dist, ix = distance_transform_edt(~s.cover, return_indices=True); near = dist < 7; idm = np.where(near, idm[ix[0], ix[1]], -1); s.mask = near
        del dist, ix; r, c = np.nonzero(near); r = r.astype(np.int32); c = c.astype(np.int32); t = idm[r, c]; s.r, s.c = r, c; del idm
        P = (d["P"] * 1000. + (ORIGIN if mat != "brass" else 0)).astype(np.float32); N = d["N"].astype(np.float32); SP = np.empty((len(r), 3), np.float32); SN = np.empty((len(r), 3), np.float32)
        for i0 in range(0, len(r), 1000000):
            q_ = slice(i0, i0 + 1000000); tt = t[q_]; a, b, e = (px[T[tt, k]] for k in range(3)); p = np.stack([c[q_] + .5, r[q_] + .5], 1); v0 = b - a; v1 = e - a; v2 = p - a; den = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]; den = np.where(np.abs(den) < 1e-9, 1e-9, den)
            w1 = (v2[:, 0] * v1[:, 1] - v2[:, 1] * v1[:, 0]) / den; w2 = (v0[:, 0] * v2[:, 1] - v0[:, 1] * v2[:, 0]) / den; w = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), -.2, 1.2); w = (w / w.sum(1, keepdims=True)).astype(np.float32)
            SP[q_] = sum(P[T[tt, k]] * w[:, k:k + 1] for k in range(3)); n = sum(N[T[tt, k]] * w[:, k:k + 1] for k in range(3)); SN[q_] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
        s.P = torch.from_numpy(SP); s.N = torch.from_numpy(SN); s.tag = torch.from_numpy(d["TAG"][sel][t].astype(np.int8)); s.part = d["PART"][sel][t].astype(np.int16)
        e1 = P[T[:, 1]] - P[T[:, 0]]; e2 = P[T[:, 2]] - P[T[:, 0]]; A3 = np.linalg.norm(np.cross(e1, e2), axis=1); u1 = px[T[:, 1]] - px[T[:, 0]]; u2 = px[T[:, 2]] - px[T[:, 0]]; A2 = np.abs(u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]); ppm = np.sqrt(A2 / np.maximum(A3, 1e-9)); s.ppm = np.median(ppm); pm = np.full((size, size), s.ppm, np.float32); pm[r, c] = np.clip(ppm, s.ppm * .3, s.ppm * 3)[t]; s.pm = pm
        k = 0     # signed curvature of a triangle, 1/mm, + = convex
        for i, j in ((0, 1), (1, 2), (2, 0)): dp = P[T[:, j]] - P[T[:, i]]; dn = N[T[:, j]] - N[T[:, i]]; l = (dp * dp).sum(1); c_ = (dp * dn).sum(1) / np.maximum(l, 1e-6); k = np.where(np.abs(c_) > np.abs(k), c_, k)
        s.curv = torch.from_numpy(s.blur(s.img(torch.from_numpy(k[t].astype(np.float32))), 1.2)[r, c])
        im = cv2.imread(ao, 0); im = cv2.resize(im, (size, size), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255; s.ao = torch.from_numpy(im[r, c]); s.fr, s.fc, s.fP = s.r, s.c, s.P; print(mat, "pixels", len(r), "px/mm", round(float(s.ppm), 2), flush=True)

    def chunk(s, q):
        """the same object for a part of the pixels"""
        m = Maps.__new__(Maps); m.__dict__.update(s.__dict__)
        for k in ("P", "N", "tag", "ao", "curv", "part", "r", "c"): v = getattr(s, k)[q]; setattr(m, k, v.to(DEV) if isinstance(v, torch.Tensor) else v)
        return m

    def run(s, name, f, step=1000000):
        n = len(s.r); C = torch.empty(n, 3); h, a, ro, b = (torch.empty(n) for _ in range(4))
        for i in range(0, n, step): q = slice(i, i + step); C[q], h[q], a[q], ro[q], b[q] = (t.cpu() for t in patient(f, s.chunk(q)))
        s.cache.clear(); del s.P, s.N, s.curv, s.ao, s.fP; patient(s.save, name, C, h, a, ro, b)

    def img(s, v, fill=0.): a = np.full((s.size, s.size) + tuple(v.shape[1:]), fill, np.float32); a[s.r, s.c] = v.numpy(); return a

    def blur(s, a, sg):
        m = np.zeros((s.size, s.size), np.float32); m[s.r, s.c] = 1; return cv2.GaussianBlur(a * m, (0, 0), sg) / np.maximum(cv2.GaussianBlur(m, (0, 0), sg), 1e-3)

    def at(s, a): return torch.from_numpy(a[s.r, s.c]).to(DEV)

    def ispart(s, *names): return torch.from_numpy(np.isin(s.part, [s.parts.index(n) for n in names if n in s.parts])).to(DEV)

    def scratches(s, n, lmin, lmax, seed, width=1, ang=None, spread=3.14):
        if seed in s.cache: return s.at(s.cache[seed]).float() / 255
        g = np.random.default_rng(seed); a = np.zeros((s.size, s.size), np.uint8); ppm = s.ppm
        for _ in range(n):
            j = g.integers(len(s.fr)); p = np.array([s.fc[j], s.fr[j]], float); l = np.exp(g.uniform(np.log(lmin), np.log(lmax))) * ppm; t = (g.uniform(-1, 1) * spread if ang is None else ang + g.normal() * spread); k = g.normal() * .4 / max(l, 1); q = [p]
            for _ in range(12): t += k * l / 12; q.append(q[-1] + l / 12 * np.array([np.cos(t), np.sin(t)]))
            q = np.array(q); al = g.uniform(.25, 1) ** 1.5
            for i in range(12): cv2.line(a, tuple(int(v) for v in q[i] * 16), tuple(int(v) for v in q[i + 1] * 16), int(255 * al * np.sin(np.pi * (i + .7) / 12.6)), width, cv2.LINE_AA, 4)
        s.cache[seed] = a; return s.at(a).float() / 255

    def normal(s, h, extra=None):
        """height (mm) -> tangent space normal, OpenGL green up"""
        a = s.img(h); m = s.cov(); o = np.empty((s.size, s.size, 3), np.uint8); S = s.size      # BGR for cv2
        for y in range(0, S, 512):
            q = np.clip(np.arange(y - 1, y + 513), 0, S - 1); A, M, pm = a[q], m[q], s.pm[q[1:-1]]; I = slice(1, -1); c = M[I]
            gx = (np.roll(A, -1, 1) - np.roll(A, 1, 1))[I] * (np.roll(M, -1, 1) * np.roll(M, 1, 1))[I] * .5 * pm * c; gy = (A[:-2] - A[2:]) * M[:-2] * M[2:] * .5 * pm * c; l = 1 / np.sqrt(gx * gx + gy * gy + 1)
            for k, v in ((2, -gx * l), (1, -gy * l), (0, l)): o[y:y + 512, :, k] = (v * .5 + .5).clip(0, 1) * 255 + .5
        return o

    def cov(s): m = np.zeros((s.size, s.size), np.float32); m[s.r, s.c] = 1; return m

    def save(s, name, C, h, ao, rough, b):
        f = OUT + f"rifle_{name}_"; g = np.random.default_rng(1); o = np.empty((s.size, s.size, 3), np.uint8)
        for k in range(3):
            c = s.img(C[:, k], float(C[:, k].mean())).clip(0, 1); c = np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055); o[:, :, 2 - k] = (c * 255 + g.random(c.shape, np.float32)).clip(0, 255)
        cv2.imwrite(f + "C.png", o); print("mean srgb", o[s.mask].mean(0)[::-1].round(), "rough", float(rough.mean()))
        for k, (v, d) in enumerate(((ao, 1.), (rough, .5), (b, 0.))): o[:, :, 2 - k] = s.img(v, d).clip(0, 1) * 255 + .5
        cv2.imwrite(f + "ORM.png", o); del o; cv2.imwrite(f + "N.png", s.normal(h)); print("saved", f, flush=True)


def lin(*c): c = np.array(c, float) / 255; return torch.tensor(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4), dtype=torch.float32, device=DEV)


def mixc(a, b, t): return a + (b - a) * t[:, None]


PLANKS = []
def planks(P, N, seed=0):
    """colour of the Astra planks in world millimetres: side view (x,z), top/bottom view (x,y). 200 mm per picture width, pieces crossfaded."""
    f = sorted(glob.glob(ROOT + "/References/rifle/mat_walnut_[0-9].png"))
    if not f: return None
    I = []
    for p in [] if PLANKS else f:
        a = cv2.imread(p)[:, :, ::-1].astype(np.float32) / 255; a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).astype(np.float32); low = cv2.GaussianBlur(a, (0, 0), a.shape[1] / 6); a = a * (a.mean((0, 1)) / np.maximum(low, 1e-3)) ** .8; I.append(a)
    if not PLANKS: m = np.mean([i.mean((0, 1)) for i in I], 0); PLANKS[:] = [torch.from_numpy((i * (m / i.mean((0, 1)))).astype(np.float32)).permute(2, 0, 1)[None].to(DEV) for i in I]
    I = PLANKS; wmm = 190.
    def samp(k, u, v, fx, fy):
        im = I[k % len(I)]; h = wmm * im.shape[2] / im.shape[3]; a = u / wmm * fx + .137 * k; b = v / h * fy + .31 * k; a = 1 - torch.abs(torch.remainder(a, 2) - 1); b = 1 - torch.abs(torch.remainder(b, 2) - 1)      # mirrored repeat
        return F.grid_sample(im, torch.stack([a * 2 - 1, b * 2 - 1], 1)[None, None], mode="bicubic", align_corners=False, padding_mode="border")[0, :, 0].T
    def layer(u, v, off):
        L = 150.; w = (noise(torch.stack([u, v, 0 * u + off], 1), (30, 7, 9), 5, 2) - .5) * 70; q = (u + w) / L + off; i = torch.floor(q); t = ss(.80, 1.0, q - i); out = 0
        for d, ww in ((0, 1 - t), (1, t)):
            c = torch.zeros(len(u), 3, device=DEV); ii = (i + d).long()
            for k in torch.unique(ii): m_ = ii == k; k = int(k); g = np.random.default_rng(k * 7 + int(off * 10) + 99); c[m_] = samp(int(g.integers(9)), u[m_] + float(g.uniform(0, 300)), v[m_] + float(g.uniform(0, 200)), 1 if g.random() < .5 else -1, 1 if g.random() < .5 else -1)
            out = out + c * ww[:, None]
        return out
    P = P + torch.stack([0 * P[:, 0], 9 * (noise(P, (75, 30, 26), 51, 2) - .5), 26 * (noise(P, (80, 30, 26), 52, 2) - .5) + .035 * P[:, 0]], 1)      # let the grain wander
    side = torch.where((N[:, 1] > 0)[:, None], layer(P[:, 0], P[:, 2], .3), layer(P[:, 0], P[:, 2], 5.6)); tb = layer(P[:, 0], P[:, 1] + 40, 9.1); q = noise(P, (18, 5, 5), 8, 2) - .5; t = ss(.50, .62, N[:, 1].abs() + q * .25); return tb + (side - tb) * t[:, None]


def walnut(P, N, pl=None):
    """solid walnut colour (linear) and pore mask at P (mm). The grain runs along x; the same solid runs through left, right, belly and comb."""
    x, y, z = P.T; st = torch.stack; dark, mid, lt, hon = lin(50, 24, 14), lin(98, 50, 27), lin(143, 78, 38), lin(184, 108, 50)
    big = noise(P, (190, 60, 48), 1, 2) - .5; fl = noise(P, (62, 22, 15), 2, 3) - .5; wig = noise(P, (16, 9, 7), 40, 3) - .5
    r = torch.sqrt((y + 160 + .05 * x + 16 * big + 6 * fl) ** 2 + (z + 60 + 52 * big + 13 * fl + 1.6 * wig) ** 2) + .02 * x      # distance from a far pith, bent by the flow of the grain
    ln = lambda sp, seed, o=2, g=.6, al=.02: noise(st([r / sp, x * al / sp ** .5, z * .015], 1), 1., seed, o, g)
    lay = ln(6.0, 3, 3, .6); veins = ln(1.7, 4, 3, .7); thin = ln(.42, 41, 2, .7, .05)
    q = x + .30 * z + 7 * (noise(P, (26, 12, 9), 6, 2) - .5); curl = noise(st([q, y * .22, z * .16], 1), (3.4, 4, 4.0), 7, 3, .62); curl2 = noise(st([q, y * .5, z * .55], 1), (1.5, 2, 1.7), 42, 3, .7); mot = noise(P, (6.5, 6, 2.6), 9, 4, .72); blotch = noise(P, (70, 30, 22), 12, 3)
    v = .50 + 1.05 * (lay - .5) + .85 * (veins - .5) + .40 * (thin - .5) + (.45 + 1.5 * (blotch - .25)).clamp(.15, 1.5) * (.95 * (curl - .5) + .55 * (curl2 - .5)) + .55 * (mot - .5) + .25 * (blotch - .5)
    c = mixc(dark, mid, ss(.12, .48, v)); c = mixc(c, lt, ss(.44, .74, v)); c = mixc(c, hon, ss(.70, 1.0, v) * .85); streak = ss(.57, .70, ln(2.6, 13, 3, .6)) * ss(.42, .62, ln(17., 43, 2)); c = mixc(c, dark * .8, streak * .72)
    if pl is not None:
        lum = (c @ torch.tensor([.3, .6, .1], device=DEV)); k = (lum / .092).clamp(.30, 2.6); c = pl * 1.12 * k[:, None] ** .58 + c * .08
    # pores: short dark dashes along x
    por = noise(torch.stack([x, y, z], 1), (2.6, .16, .16), 20, 1); por2 = noise(P, (1.5, .13, .13), 21, 1); dens = .25 * (lay - .5) + .12 * (blotch - .5); pore = ss(.80, .90, por + dens) * (.4 + .6 * ss(.3, .7, noise(P, (4, 1, 1), 22))) + .5 * ss(.84, .93, por2 + dens); pore = pore.clamp(0, 1); c = mixc(c, dark * .45, pore * .72)
    hair = noise(P, (7, .24, .24), 23, 2) - .5; c = c * (1 + .62 * hair[:, None]); end = ss(.70, .95, N[:, 0].abs()); eg = noise(P, (5, .35, .35), 24, 3); c = mixc(c, c * (.35 + .6 * eg[:, None]), end * .85)
    return c, pore, hair, lay


def wood(): patient(Maps, W + "build.npz", "wood", 4096, W + "ao_wood.png").run("wood", wood_)


def wood_(m):
    P, N = m.P, m.N; chk = m.ispart("checker"); brd = m.ispart("chkborder"); inl = m.ispart("inlet"); x, y, z = P.T
    c, pore, hair, lay = walnut(P, N, planks(P, N))
    # handling: oil-dark near the steel, polished comb and grip, dents, scratches
    ao = m.ao; grime = (1 - ss(.35, .95, ao)) * (.6 + .6 * noise(P, 3., 25, 2)); c = mixc(c, lin(30, 17, 10), grime.clamp(0, 1) * .55); cv = m.curv; edge = ss(.10, .5, cv) * (~chk).float() * (~brd).float(); c = mixc(c, c * 1.35 + .01, edge * .45 * ss(.4, .7, noise(P, 4., 26, 3)))
    sc = m.scratches(70, 3, 26, 5, 1) * (~chk).float(); sc2 = m.scratches(26, 8, 60, 6, 1, 0., .5) * (~chk).float(); c = mixc(c, c * 1.5 + .012, sc * .28); c = mixc(c, c * .55, sc2 * .35)
    g = np.random.default_rng(3); dent = torch.zeros(len(x), device=DEV); idx = g.integers(0, len(m.fP), 34)
    for i in idx: d2 = ((P - m.fP[i].to(DEV)) ** 2 * torch.tensor([.6, 1, 1.], device=DEV)).sum(1); rad = float(g.uniform(.6, 1.9)); dent += torch.exp(-d2 / rad ** 2) * float(g.uniform(.02, .06))
    h = -.045 * pore - .012 * hair.clamp(-1, 0).abs() + .010 * (noise(P, (9, 2.2, 2.2), 27, 2) - .5) - dent - .012 * sc - .02 * sc2
    # checkering: cuts hold oil and dust, tips are worn
    cf = (chk | brd).float(); D = (1 - ao).clamp(0, 1); depth = ss(.02, .22, D); c = mixc(c, c * .52, cf * .75); c = mixc(c, lin(24, 13, 8), cf * depth * .75); tip = chk.float() * (1 - ss(.0, .07, D)); wear = ss(.45, .75, noise(P, (16, 9, 9), 28, 3)); c = mixc(c, lin(140, 88, 54), tip * (.10 + .30 * wear)); dust = cf * depth * ss(.55, .8, noise(P, 7., 29, 3)); c = mixc(c, lin(120, 98, 74), dust * .16)
    c = mixc(c, lin(38, 22, 13), inl.float() * .8); smear = noise(P, (22, 9, 9), 30, 3) - .5; polish = ss(-150, -170, x) * ss(-60, -20, z) * .05 + ss(-40, -90, x) * ss(-170, -130, x) * .06
    ro = .34 + .16 * smear + .10 * (noise(P, 1.2, 31, 2) - .5) + .30 * pore + .12 * sc + .20 * grime.clamp(0, 1) - polish + cf * (.22 + .1 * depth); ro = lerp(ro, torch.full_like(ro, .75), inl.float()); coat = (.85 - .5 * pore - .4 * grime.clamp(0, 1)) * (1 - cf * .85) * (1 - inl.float())
    return (c, h, .25 + .75 * ao, ro.clamp(.2, .95), coat.clamp(0, 1))


def metal(): patient(Maps, W + "build.npz", "metal", 4096, W + "ao_metal.png").run("metal", metal_)


def metal_(m):
    P, N = m.P, m.N; x, y, z = P.T; ao = m.ao; th = torch.atan2(z, y); rr = torch.sqrt(y * y + z * z); bare = (m.tag == 1).float(); black = (m.tag == 3).float()
    knob = m.ispart("knob", "handle").float(); lathe = m.ispart("barrel", "receiver", "collar", "shroud", "boltbody", "muzzle").float(); guard = m.ispart("guard", "guardplate", "floorplate", "trigger", "release").float(); inside = m.ispart("raceway", "magbox", "chamber", "tang").float()
    n1 = noise(P, (28, 14, 14), 1, 4); n2 = noise(P, 3.2, 2, 3); n3 = noise(P, .5, 3, 2); cloud = noise(P, (60, 25, 25), 4, 3)
    # hot blueing: near black with a cool sheen, slightly plum where the oxide is thicker
    c = mixc(lin(66, 70, 78), lin(82, 86, 96), n1); c = mixc(c, lin(78, 72, 76), ss(.55, .8, cloud) * .5); c = c * (1 + .22 * (n2 - .5) + .12 * (n3 - .5))[:, None]
    line = torch.stack([rr * th, x * .9, 0 * x], 1); pol = noise(torch.stack([x * .02, y, z], 1), (1, .10, .10), 5, 2) - .5; ring = noise(torch.stack([x, y * .02, z * .02], 1), (.11, 1, 1), 6, 2) - .5       # lengthwise polish on the barrel, turning marks on lathe work
    ro = .335 + .13 * (n1 - .5) + .10 * (n2 - .5) + .07 * (n3 - .5) + .10 * (cloud - .5); h = .0016 * pol * (1 - bare) + .0012 * ring * bare
    ro = ro + .05 * pol * lathe
    st_ = tile('steel_C', x, torch.where(rr > 8.5, rr * th, y + z), 75.); c = c * st_ ** .55; ro = ro + .05 * (1 - st_[:, 1]).clamp(-1, 1)
    # bright steel: bolt body, follower, trigger parts
    st = mixc(lin(118, 119, 122), lin(150, 150, 151), n1) * (1 + .12 * ring)[:, None]; c = mixc(c, st, bare); ro = lerp(ro, .27 + .12 * (n1 - .5) + .10 * ring, bare)
    # wear on edges and on the parts the hand touches
    cv = m.curv; e = ss(.35, 1.6, cv); wn = noise(P, (3.5, 2, 2), 7, 4, .6); wear = (e * ss(.42, .70, wn + .16 * e)).clamp(0, 1); kd = ss(.44, .74, noise(P, (6, 6, 6), 8, 4, .6)); rub = knob * kd * .42 + m.ispart("trigger").float() * ss(.3, .7, noise(P, 4., 9, 3)) * .35 + m.ispart("floorplate").float() * ss(.55, .8, wn) * .15
    wear = (wear * .72 + rub * .55).clamp(0, 1) * (1 - bare) * (1 - inside * .6); bright = mixc(lin(128, 128, 130), lin(162, 160, 157), n2); c = mixc(c, bright, wear * .62); ro = lerp(ro, .30 + .1 * (n3 - .5), wear * .6)
    s1 = m.scratches(420, 1.5, 16, 11); s2 = m.scratches(90, 8, 60, 12, 1, 0., .12); s3 = m.scratches(140, .4, 2., 13, 2); c = mixc(c, bright, (s1 * .30 + s2 * .34 + s3 * .20) * (1 - inside)); ro = ro + .06 * s1; h = h - .004 * s1 - .005 * s2 - .010 * s3
    slide = bare * lathe * ss(.5, .75, noise(torch.stack([x * .02, y, z], 1), (1, .5, .5), 14, 3)); c = mixc(c, bright * 1.15, slide * .4); ro = ro - .05 * slide
    pit = ss(.90, .95, noise(P, .45, 15)) * ss(.45, .7, n1); c = mixc(c, c * .5, pit * .5); h = h - .012 * pit; ro = ro + .15 * pit
    # oil, dust and lint in the corners
    cav = (1 - ss(.25, .85, ao)); c = c * (1 - .45 * cav)[:, None]; ro = ro + .10 * cav; dust = (cav * ss(.4, .7, noise(P, 2.2, 16, 3)) * .22 + ss(.86, .93, noise(P, .7, 17)) * .16 * ss(-.2, .7, N[:, 2])) * (1 - inside * .5); c = mixc(c, lin(120, 108, 92), dust); met = 1 - dust * .8; ro = lerp(ro, .7 + 0 * ro, dust); finger = ss(.55, .8, noise(P, (14, 9, 9), 18, 3)); ro = ro + .07 * finger
    c = mixc(c, lin(20, 20, 22), black); ro = lerp(ro, .7 + 0 * ro, black); c = c * (1 - .15 * inside)[:, None]
    return (c, h, .15 + .85 * ao, ro.clamp(.16, .95), met.clamp(0, 1))


def scope(): patient(Maps, W + "build.npz", "scope", 4096, W + "ao_scope.png").run("scope", scope_)


def scope_(m):
    P, N = m.P, m.N; x, y, z = P.T; ao = m.ao; cv = m.curv; pt = m.ispart; tube = pt("ocular", "tube", "objective", "saddle", "magring", "sidecap", "turret", "turretcap").float(); mount = pt("base", "basescrew", "ring0", "ring1", "ringscrew", "nut").float(); brass = (m.tag == 2).float(); black = pt("scopein").float(); pad = pt("pad").float(); cap = pt("gripcap").float(); bead = pt("bead").float()
    n1 = noise(P, 22., 1, 4); n2 = noise(P, 2.6, 2, 3); g1 = noise(P, .34, 3, 2) - .5; g2 = noise(P, .20, 4) - .5
    # bead blasted hard anodising
    c = mixc(lin(33, 33, 34), lin(41, 41, 42), n1) * (1 + .30 * g1 + .16 * g2)[:, None]; ro = .47 + .12 * (n1 - .5) + .10 * (n2 - .5) + .10 * g1; h = (.0052 * g1 + .0032 * g2) * tube; met = torch.zeros(len(x), device=DEV)
    c = c * tile('anodised_C', x, torch.atan2(z - 42.8, y) * 20, 60.) ** .6
    c = mixc(c, mixc(lin(50, 51, 54), lin(62, 63, 67), n1) * (1 + .15 * g1)[:, None], mount); ro = lerp(ro, .40 + .1 * (n2 - .5) + .1 * (n1 - .5), mount); met = met + .85 * mount; h = h + .0018 * g1 * mount
    c = mixc(c, c * .8, pt("turretcap", "magring").float()); ro = ro - .05 * pt("turretcap").float()
    e = ss(.35, 1.5, cv); w = noise(P, (3, 2, 2), 5, 4, .6); wear = e * ss(.50, .76, w + .12 * e) * (tube * .55 + mount * .8); alu = lin(150, 150, 150); c = mixc(c, alu, wear * .42); met = lerp(met, torch.ones_like(met), wear * .6); ro = lerp(ro, .34 + 0 * ro, wear * .5)
    s1 = m.scratches(240, 1., 12, 21); s2 = m.scratches(40, 6, 40, 22, 1, 1.57, .3); c = mixc(c, lin(92, 92, 92), (s1 * .28 + s2 * .3) * (tube + mount)); h = h - .004 * s1; rub = ss(.6, .85, noise(P, (30, 12, 12), 6, 3)); ro = ro - .07 * rub * tube
    # dots around the objective seam and index line on the ring (no lettering)
    zc = 42.8; th = torch.atan2(z - zc, y); d = (torch.remainder(th / (2 * np.pi) * 96, 1) - .5) / 96 * 2 * np.pi * 22; dot = 1 - ss(.32, .52, torch.sqrt((x - 246.2) ** 2 + d ** 2)); dot = dot * pt("objective").float(); c = c * (1 - .7 * dot)[:, None]; h = h - .12 * dot
    ix = pt("tube", "ocular").float() * (1 - ss(.35, .5, (th * 14.4 - 1.57 * 14.4).abs())) * ss(18.6, 18.9, x) * (1 - ss(21.0, 21.3, x)); c = mixc(c, lin(190, 188, 180), ix * .85)
    # brass line and bead
    b = mixc(lin(196, 150, 78), lin(222, 178, 102), n2) * (1 + .1 * g1)[:, None]; b = mixc(b, lin(96, 66, 34), ss(.6, .85, noise(P, 1.8, 7, 3)) * .45); c = mixc(c, b, brass); met = lerp(met, torch.ones_like(met), brass); ro = lerp(ro, .30 + .12 * (n2 - .5), brass)
    # rubber pad: fine pebble, a little dust; grip cap: satin black
    peb = noise(P, 1.05, 8) + .5 * noise(P, .6, 9) - .75; back = pad * ss(.3, .75, -N[:, 0]); c = mixc(c, mixc(lin(30, 30, 30), lin(40, 39, 37), n1), pad); ro = lerp(ro, .66 + .12 * (n2 - .5), pad); h = h + pad * (.012 + .055 * back) * peb; along = torch.where(N[:, 1].abs() > N[:, 2].abs(), z, y); rib = .5 + .5 * torch.cos(along * 2 * np.pi / 1.35); h = h - pad * (1 - back) * ss(.55, .8, 1 - N[:, 0].abs()) * .16 * ss(.35, .8, rib); c = mixc(c, c * .55, pad * (1 - back) * ss(.55, .8, 1 - N[:, 0].abs()) * ss(.4, .9, rib) * .6); dustp = pad * ss(.45, .8, noise(P, 9., 10, 4)) * ss(0, .3, -peb); c = mixc(c, lin(104, 94, 80), dustp * .22)
    c = mixc(c, lin(26, 25, 25), cap); ro = lerp(ro, .38 + .15 * (n2 - .5), cap); h = h + cap * .002 * g1; c = mixc(c, lin(70, 66, 60), cap * s1 * .4)
    cav = 1 - ss(.25, .85, ao); c = c * (1 - .4 * cav)[:, None]; dust = cav * ss(.42, .72, noise(P, 1.8, 11, 3)) * .22 * (1 - black) + ss(.86, .92, noise(P, .6, 12)) * .14 * ss(0, .8, N[:, 2]) * (1 - black); c = mixc(c, lin(122, 112, 96), dust); met = met * (1 - dust); ro = lerp(ro, .75 + 0 * ro, dust)
    c = mixc(c, lin(7, 7, 8), black); ro = lerp(ro, .85 + 0 * ro, black); met = met * (1 - black); h = h * (1 - black)
    return (c, h, .2 + .8 * ao, ro.clamp(.2, .95), met.clamp(0, 1))


def brass():
    for nm in ("cartridge", "case", "bullet"):
        ao = W + f"ao_brass_{nm}.png"
        if not os.path.exists(ao): cv2.imwrite(ao, np.full((64, 64), 255, np.uint8))
        Maps(W + f"build_{nm}.npz", "brass", 2048, ao).run(nm, lambda m: brass_(m, nm))


def brass_(m, nm):
        P, N = m.P, m.N; x, y, z = P.T; n1 = noise(P, 9., 1, 4); n2 = noise(P, 1.4, 2, 3); ring = noise(torch.stack([x, y * .03, z * .03], 1), (.10, 1, 1), 3, 2) - .5; bul = (m.tag == 2).float(); prim = (m.tag == 1).float()
        c = mixc(lin(206, 164, 92), lin(226, 186, 112), n1); c = mixc(c, lin(150, 106, 58), ss(.55, .85, noise(P, (10, 4, 4), 4, 4)) * .45); ro = .24 + .14 * (n1 - .5) + .10 * (n2 - .5) + .08 * ring; h = .0012 * ring
        if nm != "bullet": an = ss(44, 50, x + 4 * (n1 - .5)) * (1 - bul); c = mixc(c, lin(176, 120, 92), an * .45); c = mixc(c, lin(112, 104, 120), an * ss(.5, .8, n2) * .30); ro = ro + .05 * an
        if nm == "case": s = ss(56, 63, x + 5 * (n2 - .5)); c = mixc(c, lin(38, 34, 32), s * .7); ro = ro + .25 * s; inn = ss(.2, -.4, N[:, 1] * y / 6 + N[:, 2] * z / 6) * (x > 5.5).float(); c = mixc(c, lin(40, 34, 28), inn * .75); ro = ro + .2 * inn
        cu = mixc(lin(196, 120, 82), lin(214, 140, 98), n1); cu = mixc(cu, lin(120, 66, 46), ss(.5, .85, noise(P, 3., 6, 4)) * .4); c = mixc(c, cu, bul); c = mixc(c, lin(204, 176, 128), prim); s1 = m.scratches(160, .8, 14, 31, 1, 0., .6); c = mixc(c, c * 1.25, s1 * .5); h = h - .003 * s1; cav = 1 - ss(.3, .9, m.ao); c = c * (1 - .55 * cav)[:, None]
        return (c, h, .3 + .7 * m.ao, (ro + .1 * cav).clamp(.12, .9), torch.ones(len(x), device=DEV))


TILES = {}
def tile(name, u, v, mm):
    """Astra tile sampled in millimetres, returned as a factor around 1 (n,3)"""
    if name not in TILES:
        a = cv2.imread(ROOT + f"/References/rifle/{name}.png"); a = (a[:, :, ::-1].astype(np.float32) / 255) ** 2.2; a = a / a.mean((0, 1)); TILES[name] = torch.from_numpy(a.astype(np.float32)).permute(2, 0, 1)[None].to(DEV)
    return F.grid_sample(TILES[name], torch.stack([torch.remainder(u / mm, 1) * 2 - 1, torch.remainder(v / mm, 1) * 2 - 1], 1)[None, None], mode="bilinear", align_corners=False, padding_mode="border")[0, :, 0].T


def swatch():
    """quick look at the wood without the mesh"""
    X, Z = np.meshgrid(np.arange(-345, 60, .25), np.arange(-15, -140, -.25)); P = torch.from_numpy(np.stack([X, 0 * X - 20, Z], 2).reshape(-1, 3).astype(np.float32)).to(DEV); N = torch.zeros_like(P); N[:, 1] = -1; c = patient(lambda: walnut(P, N, planks(P, N)))[0].cpu().numpy().reshape(X.shape + (3,)).clip(0, 1); print("mean", (c.mean((0, 1)) ** (1 / 2.2) * 255).round())
    cv2.imwrite(W + "swatch.png", ((c ** (1 / 2.2)) * 255).astype(np.uint8)[:, :, ::-1])


if __name__ == "__main__":
    for k in sys.argv[1:] or ["wood", "metal", "scope", "brass"]: t = time.time(); globals()[k](); print(k, round(time.time() - t), "s", flush=True)
