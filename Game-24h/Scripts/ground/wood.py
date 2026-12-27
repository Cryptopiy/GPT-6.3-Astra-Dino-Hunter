"""Dead wood: python Tools/slot.py gpu -- python Scripts/ground/wood.py [name ...]   -> Source_Assets/ground/mesh"""
import sys, math, time
import numpy as np, torch
from scipy.interpolate import make_interp_spline
from scipy.spatial import cKDTree
import geo
from geo import *
from rocks import hm, rotm

class Curve:
    """smooth tube axis: points, radii; frame without twist"""
    def __init__(s, pts, rad, step=.05, twist=0.):
        pts = np.asarray(pts, float); rad = np.asarray(rad, float); t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]; n = max(3, int(t[-1] / step) + 1); q = np.linspace(0, t[-1], n)
        s.c = make_interp_spline(t, pts, k=min(3, len(pts) - 1))(q); s.r = np.interp(q, t, rad); s.t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(s.c, axis=0), axis=1))]; s.L = s.t[-1]; s.twist = twist
        T_ = np.gradient(s.c, axis=0); T_ /= np.linalg.norm(T_, axis=1, keepdims=True); s.T = T_
        u = np.cross(T_[0], [0, 0, 1]) if abs(T_[0][2]) < .9 else np.cross(T_[0], [1, 0, 0]); u /= np.linalg.norm(u); U = [u]
        for i in range(1, n): u = U[-1] - T_[i] * (U[-1] @ T_[i]); U.append(u / np.linalg.norm(u))
        s.U = np.array(U); s.V = np.cross(s.T, s.U)
    def at(s, t):
        i = np.clip(np.searchsorted(s.t, t), 0, len(s.t) - 1); return s.c[i], s.T[i], s.U[i], s.V[i], s.r[i]
    def dense(s, step=.004):
        q = np.linspace(0, s.L, max(3, int(s.L / step))); n = object.__new__(Curve); f = lambda a: np.stack([np.interp(q, s.t, a[:, i]) for i in range(3)], 1); u = lambda a: a / np.linalg.norm(a, axis=1, keepdims=True)
        n.c, n.r, n.t, n.L, n.twist = f(s.c), np.interp(q, s.t, s.r), q, s.L, s.twist; n.T, n.U = u(f(s.T)), u(f(s.U)); n.V = np.cross(n.T, n.U); return n
def seg_dist(p, a, b, ra, rb):
    ab = T(b - a); q = ((p - T(a)) @ ab / float(ab @ ab + 1e-12)).clamp(0, 1); return (p - T(a) - q[..., None] * ab).norm(dim=-1) - (ra + (rb - ra) * q)
def add_curve(g, c, k=.02, every=1, pad=.12):
    i = np.unique(np.r_[np.arange(0, len(c.c), every), len(c.c) - 1])
    for a, b in zip(i[:-1], i[1:]):
        r = max(c.r[a], c.r[b]) + pad; lo = np.minimum(c.c[a], c.c[b]) - r; hi = np.maximum(c.c[a], c.c[b]) + r; s = g.block(lo, hi); d = seg_dist(g.pts(s), c.c[a], c.c[b], c.r[a], c.r[b]); g.F[s] = smin(g.F[s], d, k) if k else torch.minimum(g.F[s], d)
def attach(V, curves):
    """per vertex: curve id, length along it, angle, radius of the axis there"""
    v = V.cpu().numpy(); best = np.full(len(v), 1e9); I = np.zeros(len(v), int); L = np.zeros(len(v)); A = np.zeros(len(v)); R = np.zeros(len(v)); TU = np.zeros((len(v), 3))
    for k, c0 in enumerate(curves):
        c = c0.dense(); d, i = cKDTree(c.c).query(v, workers=4); m = d - c.r[i] < best; j = i[m]; q = v[m] - c.c[j]; best[m] = (d - c.r[i])[m]; I[m] = k; L[m] = c.t[j] + (q * c.T[j]).sum(1); A[m] = np.arctan2((q * c.V[j]).sum(1), (q * c.U[j]).sum(1)) + c.twist * L[m]; R[m] = c.r[j]; TU[m] = c.T[j]
    return I, L, A, R, TU
def wrap_uv(F, I, L, A, curves, tile, extra=None):
    """corner uvs without seams: u around, v along"""
    f = F; ang = A[f]; ang = ang - np.round((ang - ang[:, :1]) / (2 * np.pi)) * 2 * np.pi; n = np.array([max(1, round(2 * np.pi * float(np.median(c.r)) / tile)) for c in curves])[I[f[:, 0]]]
    uv = np.stack([ang / (2 * np.pi) * n[:, None], L[f] / tile], -1); return uv
def split(v, f, uv, N, C): P, T_, U, _, src = dmesh.split_by_corner(v, f, uv); return dict(P=P, T=T_, UV0=U, N=N[src], COL=C[src])
def fib(L, A, R, a, stretch, seed, oct=3):
    """noise that runs along the fibre"""
    q = T(np.stack([np.cos(A) * R / a, np.sin(A) * R / a, L / (a * stretch)], 1)); return fbm(q, oct, seed)

def splinter_end(p, o, d, cell, length, seed, taper=1.2):
    """field that is negative before a torn end at o looking along d: every fibre bundle ends at its own length"""
    d = np.asarray(d, float) / np.linalg.norm(d); u = np.cross(d, [0, 0, 1.]) if abs(d[2]) < .9 else np.cross(d, [1., 0, 0]); u /= np.linalg.norm(u); w = np.cross(d, u); q = p - T(o); s = q @ T(d)
    a, b = q @ T(u), q @ T(w); wob = .012 * noise(p / .12, seed + 3); z = torch.stack([(a + wob) / cell, (b - wob) / (cell * .7), torch.zeros_like(a) + .5 + seed * 3], -1); f1, f2, cid = worley(z, seed, want_id=True)
    big = noise(torch.stack([a, b, 0 * a], -1) / (cell * 4), seed + 9) * .5 + .5; e = (cid * .6 + big * .6 - .1).clamp(0, 1.1) * length; return (s + e + f1 * cell * taper * 1.6) * .7

def finish_wood(V, F, g, curves, name, tris, tile, kind, seed, moss=0., sprigs=1500, sprig=(.02, .04), relief=None, bark_mask=None, soil=None, slot=None, ground=0., snow=0., crack=0., extra=(), save_it=True, variants=("",)):
    rng = np.random.default_rng(seed); N = vnormals(V, F); I, L, A, R, TU = attach(V, curves); ao = cavity(g, V, N, (.02, .06, .15)); D = torch.zeros(len(V), device=DEV); b = torch.zeros_like(D)
    grain = fib(L, A, R, .035, 9, seed, 4); D += .006 * grain
    if crack: # drying cracks along the fibre
        c = fib(L, A, R, .09, 14, seed + 5, 3).abs(); cr = sstep(.045, .0, c) * sstep(-.1, .25, noise(V / .5, seed + 6)); D -= crack * cr; ao = ao * (1 - .75 * cr)
    if bark_mask is not None:
        m = .5 * noise(V / .8, seed + 11) + .4 * noise(V / .22, seed + 12) + bark_mask; b = sstep(-.03, .03, m); th = hm("bark_douglasfir"); n = np.array([max(1, round(2 * np.pi * float(np.median(c.r)) / tile)) for c in curves])[I]
        h = lookup(th, T(np.stack([A / (2 * np.pi) * n, L / tile], 1))) if th is not None else .5 + .5 * fib(L, A, R, .05, 4, seed + 13)
        D += (1 - b) * (.012 + .040 * (h - .35)) - b * .012; ao = ao * (1 - (1 - b) * .55 * (1 - h).clamp(0, 1) ** 2)
    if kind == 2: b = (.5 * noise(V / .3, seed + 14) + .55 * (N[:, 2] - .3) + .15).clamp(0, 1) * .9
    up = N[:, 2]; m = torch.zeros_like(D)
    if moss:
        w = up * .55 + .75 * noise(V / .6, seed + 21) + .6 * noise(V / .19, seed + 22) + .18 + .2 * noise(V / .05, seed + 23) + (moss - 1.); m = sstep(-.02, .2, w) * sstep(-.35, .05, up); cu = (.5 + .5 * noise(V / .10, seed + 30) + .3 * noise(V / .04, seed + 31)).clamp(0, 1.4); mh = triplanar(hm("moss_dense"), V, N, .38)
        D = D * (1 - m * .8) + m * (.010 + .030 * cu + .015 * (mh - .4)); ao = ao * (1 - .2 * m * (1 - cu.clamp(0, 1)))
    Vd = V + N * D[:, None]; Nd = vnormals(Vd, F); C = torch.stack([ao, m, b, torch.full_like(ao, float(rng.random()))], 1); lab = T(I.astype(np.float32))
    aux = T(np.stack([I, L, np.cos(A), np.sin(A)], 1)); sl = soil(V) if soil is not None else torch.zeros_like(ao)
    v, f, (n, c, ax, so) = simplify(Vd, F, tris, (Nd, C, aux, sl[:, None])); I2 = np.round(ax[:, 0]).astype(int); A2 = np.arctan2(ax[:, 3], ax[:, 2]); uv = wrap_uv(f, I2, ax[:, 1], A2, curves, tile)
    slot = slot or ("Bark", "Silver", "Rotten")[kind]; ms = so[f, 0].mean(1) > .5; parts, names = [], []
    for mk, nm in ((~ms, slot), (ms, "Soil")):
        if mk.any(): d = split(v, f[mk], uv[mk], n, c); parts.append(d); names.append(nm)
    if moss and sprigs: parts.append(moss_layer(v, f, n, np.clip((c[:, 1] - .45) * 2, 0, 1) * np.clip(c[:, 0] * 3 - 1, 0, 1), sprigs, sprig, rng, droop=.8, budget=420000)); names.append("MossSprig")
    parts += [e for e, _ in extra]; names += [k for _, k in extra]
    if save_it: save(name, parts, names)
    if snow:
        s = snow_cap(g, snow); vs, fs_ = s.mesh(); ns = vnormals(vs, fs_); o = torch.ones(len(vs), device=DEV); a, bb, (nn, cc) = simplify(vs, fs_, tris // 3, (ns, torch.stack([o, 0 * o, o, .5 * o], 1))); save(name + "_Snow", [p for p, k in zip(parts, names) if k != "MossSprig"] + [dict(P=a, T=bb, N=nn, COL=cc, UV0=a[:, :2])], [k for k in names if k != "MossSprig"] + ["Snow"])
    return parts, names

def stubs(rng, c, n, r0, L0, up=.2, t0=.1, t1=.95):
    out = []
    for i in range(n):
        t = c.L * rng.uniform(t0, t1); p, d, u, v, r = c.at(t); a = rng.uniform(0, 6.283); o = u * math.cos(a) + v * math.sin(a)
        if o[2] < -.55: o = -o
        l = rng.uniform(*L0); e = o + d * rng.uniform(.2, .8) + [0, 0, up * rng.random()]; e /= np.linalg.norm(e); q = p + o * r * .3; k = rng.normal(0, .12, 3); rr = rng.uniform(*r0)
        out.append(Curve([q, q + e * l * .5, q + (e + k) * l], [rr * 1.25, rr, rr * .72], .03))
    return out

def trunk(name, L, R0, R1, seed, moss=.95, roots=True, bark=-.05, h=.013):
    """old fallen trunk, root end at the origin side (-x), lying along x; half a metre of ground contact"""
    rng = np.random.default_rng(seed); t0 = time.time(); n = 7; x = np.linspace(0, L, n); y = np.cumsum(rng.normal(0, .012 * L / n * 3, n)); y -= y[0]; r = R0 + (R1 - R0) * (x / L) ** .9; sag = .05 * np.sin(x / L * 3.1 + rng.random())
    z = r * .72 + sag; c = Curve(np.stack([x - L / 2, y, z], 1), r, .10); cs = [c] + stubs(rng, c, int(4 + L * .7), (.022, .055), (.12, .7), .3, .25, .97)
    P = np.concatenate([k.c for k in cs]); lo, hi = P.min(0) - R0 - .1, P.max(0) + R0 + .1; hi[2] = max(hi[2], R0 * 2.2); lo[2] = -.55; hi[2] += .1; g = Grid(lo, hi, h)
    for i, k in enumerate(cs): add_curve(g, k, .05 if i else 0, 2, .12)
    e, d = c.c[-1], c.T[-1]
    def shape(p, F):
        F = F + .035 * R0 * 2 * fbm(p / T([1.2, .45, .45]), 3, seed); F = F + .02 * noise(p / .16, seed + 1); s = (p - T(e)) @ T(d); m = s > -.9; q = splinter_end(p, e + d * .05, d, .06, .75, seed + 2); return torch.where(m & (F < .1), smax(F, q, .015), F)
    g.apply(shape, 96); V, F = g.mesh(); V, F = largest_part(V, F, 1)
    extra = []
    if roots: a, b = rootplate(None, R0, seed + 7); off = c.c[0] + np.array([.25, 0, 0]); extra = [(dict(q, P=(q["P"] + off).astype(np.float32)), k) for q, k in zip(a, b)]
    geo.NORM.update(shift=(L / 2, 0, 0))
    finish_wood(V, F, g, cs, name, 520000, 1.0, 0, seed, moss=moss, sprigs=1500 if L < 11 else 1000, sprig=(.024, .048), bark_mask=bark, extra=extra, snow=.10); print(name, f"{time.time()-t0:.0f}s", flush=True)

def rootplate(name, R0, seed):
    """upturned root plate in the yz plane, trunk goes to +x. origin = trunk axis at the plate"""
    rng = np.random.default_rng(seed); Rp = R0 * 3.1 + .5; h = .015 if Rp < 2 else .018; cs = [Curve([[-.1, 0, 0], [.5, 0, 0], [1.4, 0, 0]], [R0 * 1.15, R0 * 1.08, R0], .08)]; 
    zg = -R0 * .72
    def root(p, d, l, r, dep):
        pts, rr = [p], [r]; n = 5 if dep else 7
        for i in range(n): d = d + rng.normal(0, .30, 3) + np.array([-.06, 0, 0]); d /= np.linalg.norm(d); pts.append(pts[-1] + d * l / n); rr.append(max(.008, r * (1 - (i + 1) / n * .82)))
        c = Curve(pts, rr, .06); cs.append(c)
        if dep < 2:
            for k in range(rng.integers(2, 5) if dep == 0 else rng.integers(0, 3)): q, dd, u, v, rq = c.at(c.L * rng.uniform(.3, .95)); root(q, dd + rng.normal(0, .6, 3), l * rng.uniform(.25, .5), rq * rng.uniform(.4, .7), dep + 1)
    for i in range(20): a = i / 20 * 6.283 + rng.normal(0, .12); d = np.array([rng.uniform(-.35, .25), math.cos(a), math.sin(a)]); root(d * [0, R0 * .5, R0 * .5] + [rng.uniform(-.1, .3), 0, 0], d, Rp * rng.uniform(.75, 1.15), rng.uniform(.05, .13) * (R0 / .5) ** .5, 0)
    lo, hi = np.array([-1.1, -Rp * 1.35, zg - .5]), np.array([1.55, Rp * 1.35, Rp * 1.35]); g = Grid(lo, hi, h)
    S = lambda p: (((p[..., 0] + .12) / (.30 + .12 * noise(p / .7, seed + 1))) ** 2 + ((p[..., 1] ** 2 + p[..., 2] ** 2) / (Rp * (.72 + .22 * noise(torch.stack([p[..., 0] * 0, p[..., 1], p[..., 2]], -1) / .6, seed + 2))) ** 2)).clamp(min=1e-6).sqrt()
    g.apply(lambda p, F: torch.minimum(F, (S(p) - 1) * .26 + .05 * fbm(p / .14, 3, seed + 3) + .012 * noise(p / .035, seed + 4)), 32); soilF = g.F.clone()
    for c in cs: add_curve(g, c, .03, 1, .07)
    g.F = g.F + 0; V, F = g.mesh(); V, F = largest_part(V, F, 1); sg = Grid(lo, hi, h); sg.F = soilF
    hang = []
    for i in range(170):
        c = cs[1 + rng.integers(len(cs) - 1)]; q, d, u, v, r = c.at(c.L * rng.uniform(.2, 1)); 
        if q[2] < zg + .25: continue
        l = rng.uniform(.10, .55); p = [q]; dd = d * .5 + rng.normal(0, .5, 3); dd[0] -= .3
        for k in range(5): dd = dd * .75 + np.array([-.05, 0, -.45]) + rng.normal(0, .22, 3); p.append(p[-1] + dd / np.linalg.norm(dd) * l / 5)
        hang.append(Curve(p, np.linspace(rng.uniform(.003, .007), .001, 6), .03))
    hm_ = tubes(hang, .3, seed + 9, sides=5)
    parts, names = finish_wood(V, F, g, cs, name, 420000, .8, 0, seed, moss=.62, sprigs=1100, sprig=(.024, .045), bark_mask=-.25, soil=lambda q: (sg.sample(q) < .012).float(), save_it=bool(name)); parts.append(hm_); names.append('Twig'); return parts, names

def rotten(name, L, R0, seed, moss=.85, h=.0055):
    """rotten broken log of Style/02: long red splinters, layers coming apart, hollow"""
    rng = np.random.default_rng(seed); t0 = time.time(); c = Curve([[-L / 2, 0, R0 * .62], [0, rng.normal(0, .05), R0 * .66], [L / 2, rng.normal(0, .08), R0 * .58]], [R0, R0 * .97, R0 * .9], .06); lo, hi = np.array([-L / 2 - .15, -R0 * 1.5, -R0 * .6]), np.array([L / 2 + .15, R0 * 1.5, R0 * 2.0]); g = Grid(lo, hi, h); add_curve(g, c, 0, 2, .3)
    def f(p, F):
        q = p - T([0, 0, R0 * .64]); x = p[..., 0]; wob = torch.stack([0 * x, noise(p / T([.7, .3, .3]), seed) * .05, noise(p / T([.7, .3, .3]), seed + 1) * .05], -1); q = q + wob; r = (q[..., 1] ** 2 + q[..., 2] ** 2).sqrt(); th = torch.atan2(q[..., 2], q[..., 1])
        F = F + .05 * noise(p / T([.8, .25, .25]), seed + 2) + .02 * noise(p / T([.4, .07, .07]), seed + 3)
        # strips: cells in the cross section, long along x
        z = torch.stack([x / 1.3, q[..., 1] / .070, q[..., 2] / .042], -1); f1, f2, cid = worley(z, seed + 4, .95, True); open_ = (.5 + .7 * noise(p / T([.6, .25, .25]), seed + 5) + .55 * sstep(L * .10, L * .5, x) + .25 * sstep(0, .25, q[..., 2])).clamp(0, 1.3); gap = open_ * .20
        F = torch.maximum(F, (gap - (f2 - f1)) * .055)
        F = F + (cid - .45) * .085 * open_                                              # strips end at different depth: layered steps
        core = r - R0 * (.42 + .25 * noise(p / T([.9, .3, .3]), seed + 6)); F = torch.maximum(F, torch.where(open_ > .55, -core * .9 - .02, torch.full_like(F, -1.)))       # hollow heart where it is open
        cube = worley(p / T([.07, .035, .035]), seed + 7); F = F + .006 * sstep(.12, 0., cube[1] - cube[0]) * sstep(.3, .7, open_)
        F = F + .005 * noise(p / T([.22, .013, .013]), seed + 8) + .003 * noise(p / T([.12, .007, .007]), seed + 11)
        F = smax(F, splinter_end(p, [L / 2, 0, R0 * .6], [1, 0, .05], .055, L * .42, seed + 9, 1.6), .006); return smax(F, splinter_end(p, [-L / 2, 0, R0 * .6], [-1, 0, 0], .06, L * .14, seed + 10, 1.0), .01)
    g.apply(f, 48); V, F = g.mesh(); V, F = largest_part(V, F, 40, .002)
    geo.NORM.update(shift=(L / 2, 0, 0), scale=4. / L)
    finish_wood(V, F, g, [c], name, 650000, .6, 2, seed, moss=moss, sprigs=3200, sprig=(.016, .034), snow=.06); print(name, f"{time.time()-t0:.0f}s", flush=True)

def drift(name, L, R0, seed, crown=True, h=.0085, bend=.05):
    """silver driftwood trunk with a worn root crown at -x"""
    rng = np.random.default_rng(seed); t0 = time.time(); n = 6; x = np.linspace(0, L, n); r = R0 * (1 - .55 * (x / L)); y = np.cumsum(rng.normal(0, bend * L / n, n)); z = r * .8 + np.r_[0, 0, rng.uniform(0, .10, n - 2)] * L * .15
    c = Curve(np.stack([x - L / 2, y - y.mean(), z], 1), r, .06, twist=rng.uniform(-.5, .5)); cs = [c] + stubs(rng, c, 4, (.02, .05), (.08, .55), .5, .35, .95)
    if crown:
        for i in range(10): a = i / 10 * 6.283 + rng.normal(0, .2); d = np.array([-rng.uniform(.25, 1.), math.cos(a), math.sin(a)]); p = c.c[0] + [.12, 0, 0]; l = R0 * rng.uniform(1.3, 2.3); q = p + d * l * .5; e = q + (d + rng.normal(0, .35, 3)) * l * .5; k = R0 * rng.uniform(.30, .48); pts = np.array([p + [R0 * 1.4, 0, 0] + d * [0, R0 * .35, R0 * .35], p + d * R0 * .8, q, e]); pts[:, 2] = np.maximum(pts[:, 2], .02); cs.append(Curve(pts, [k * .7, k * 1.1, k, k * .62], .04))
    P = np.concatenate([k.c for k in cs]); lo, hi = P.min(0) - R0 * .5 - .12, P.max(0) + R0 * .5 + .12; lo[2] = min(lo[2], -.2); hi[2] = max(hi[2], R0 * 2.1); lo[1] = min(lo[1], P[:, 1].min() - R0); hi[1] = max(hi[1], P[:, 1].max() + R0); g = Grid(lo, hi, h)
    for i, k in enumerate(cs): add_curve(g, k, .16 if i > 4 else .05 if i else 0, 2, .12)
    e, d = c.c[-1], c.T[-1]
    def f(p, F): F = F + .035 * R0 * 2 * fbm(p / T([.9, .3, .3]), 2, seed) + .012 * noise(p / T([.5, .06, .06]), seed + 1); s = (p - T(e)) @ T(d); return torch.where((s > -.6) & (F < .1), smax(F, splinter_end(p, e + d * .03, d, .035, .30, seed + 2, .8), .02), F)
    g.apply(f, 64); V, F = g.mesh(); V, F = largest_part(V, F, 1); geo.NORM.update(shift=(L / 2, 0, 0), scale=6. / L); finish_wood(V, F, g, cs, name, 420000, .6, 1, seed, crack=.018, snow=.06); print(name, f"{time.time()-t0:.0f}s", flush=True)

def branch(rng, L, R0, wig=.12, depth=2, up=.1, forks=(2, 4), flat=.45):
    """crooked branch as curves"""
    cs = []
    def grow(p, d, l, r, dep):
        n = max(4, int(l / .16)); pts, rr = [p], [r]
        for i in range(n): d = d + rng.normal(0, wig, 3) * [1, 1, flat]; d /= np.linalg.norm(d); pts.append(pts[-1] + d * l / n); rr.append(max(.0022, r * (1 - .8 * (i + 1) / n)))
        c = Curve(pts, rr, max(.02, l / 40)); cs.append(c)
        if dep: 
            for k in range(rng.integers(*forks)):
                q, dd, u, v, rq = c.at(c.L * rng.uniform(.18, .92)); a = rng.uniform(0, 6.283); s = (u * math.cos(a) + v * math.sin(a)) * [1, 1, flat] + [0, 0, up]; grow(q, dd * .75 + s * rng.uniform(.5, 1.1), l * rng.uniform(.25, .55), rq * rng.uniform(.4, .72), dep - 1)
    grow(np.zeros(3), np.array([1., 0, .02]), L, R0, depth); return cs
def tubes(cs, tile, seed, bark=0., rough=.12, sides=None):
    """light swept tubes for thin wood: dict mesh"""
    P, F, U, N, C = [], [], [], [], []; off = 0; rng = np.random.default_rng(seed)
    for k, c in enumerate(cs):
        n = sides or int(np.clip(5 + c.r.max() * 420, 5, 22)); a = np.linspace(0, 2 * np.pi, n + 1); m = len(c.c); q = np.stack([np.cos(a)[None] * c.r[:, None] / .02, np.sin(a)[None] * c.r[:, None] / .02, np.tile(c.t[:, None] / .09, (1, n + 1))], -1)
        q[:, -1] = q[:, 0]; w = 1 + rough * 2 * noise(T(q) + k * 5.1, seed).cpu().numpy() + rough * noise(T(q) * 3.1 + k, seed + 1).cpu().numpy(); rr = c.r[:, None] * w; rr[-1] *= .3
        dirs = np.cos(a)[None, :, None] * c.U[:, None] + np.sin(a)[None, :, None] * c.V[:, None]; p = c.c[:, None] + dirs * rr[..., None]; nc = max(1, round(2 * np.pi * float(c.r.mean()) / tile * 4) / 4)
        uv = np.stack([np.tile(a / 6.2832 * max(nc, .12), (m, 1)), np.tile(c.t[:, None] / tile, (1, n + 1))], -1); i = np.arange((m - 1) * (n + 1)).reshape(m - 1, n + 1)[:, :-1].reshape(-1) + off
        F.append(np.concatenate([np.stack([i, i + 1, i + n + 2], 1), np.stack([i, i + n + 2, i + n + 1], 1)])); P.append(p.reshape(-1, 3)); U.append(uv.reshape(-1, 2)); N.append(dirs.reshape(-1, 3)); C.append(np.stack([np.clip(.55 + (w.reshape(-1) - 1) * 2 + .3, .3, 1), 0 * w.reshape(-1), np.full(w.size, bark), np.full(w.size, rng.random())], 1)); off += p.shape[0] * p.shape[1]
    P, F, U, N, C = map(np.concatenate, (P, F, U, N, C)); fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); 
    if ((fn * N[F[:, 0]]).sum(1) < 0).mean() > .5: F = F[:, ::-1]
    return dict(P=P, T=F, UV0=U, N=dmesh.smooth_normals(P, F), COL=C)
def lay(cs, z=.0, flat=.38):
    """let a branch rest on the ground: rotate about x so that it lies flat, lowest radius on z"""
    P = np.concatenate([c.c for c in cs]); a = np.linspace(0, np.pi, 24); e = [np.ptp(P[:, 1] * math.sin(t) + P[:, 2] * math.cos(t)) for t in a]; t = a[int(np.argmin(e))]; R = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]]); P = P @ R.T; k = np.percentile(P[:, 2], 12); mid = P.mean(0) * [1, 1, 0]; q = lambda c: (c.c @ R.T - mid - [0, 0, k]) * [1, 1, flat] + [0, 0, z]
    return [Curve(q(c), c.r, .02) for c in cs]
def branches():
    for i, (L, r, silver) in enumerate(((2.6, .035, 0), (1.9, .024, 1), (1.4, .018, 0), (3.2, .048, 1), (1.1, .012, 0), (2.2, .028, 0))):
        rng = np.random.default_rng(300 + i); cs = lay(branch(rng, L, r, .10, 2, .15, (3, 6)), r * .6); x = np.concatenate([c.c for c in cs])[:, 0]; geo.NORM.update(shift=(-x.min(), 0, 0), scale=2.4 / (x.max() - x.min())); save(f"Branch_{'ABCDEF'[i]}", [tubes(cs, .5 if not silver else .4, 300 + i, bark=0.)], ["Silver" if silver else "Twig"])
def snag():
    """forked silver branch of Style/01, traced from References/vegetation/branch_silver.png; thick torn end at +y, prongs towards -y"""
    seed = 412; rng = np.random.default_rng(seed); k = .0020; th = math.radians(-8)                      # turned so that the thick end and the low prongs touch the ground
    def P(L): 
        L = np.array(L, float); y = (L[:, 0] - 800) * k; z = (760 - L[:, 1]) * k; return np.stack([L[:, 2] * k, y * math.cos(th) - z * math.sin(th), y * math.sin(th) + z * math.cos(th)], 1)
    c = lambda pts, r: Curve(P(pts), np.array(r) * k * .86, .025, twist=.5)
    cs = [c([(1470, 710, 0), (1300, 700, 8), (1100, 700, -5), (900, 650, 0), (700, 580, 12), (560, 530, 0), (440, 470, -20), (380, 400, -25), (270, 350, -15), (170, 315, 0), (60, 295, 10)], [70, 58, 54, 56, 48, 42, 40, 36, 27, 22, 9]),
          c([(835, 610, 0), (850, 530, 25), (890, 460, 40), (960, 400, 55), (1040, 350, 80), (1100, 290, 95), (1135, 260, 105), (1170, 253, 110)], [36, 28, 25, 23, 17, 12, 8, 3]), c([(1132, 262, 104), (1125, 230, 100), (1108, 195, 98)], [8, 6, 2]), c([(918, 430, 45), (908, 395, 30), (902, 358, 20)], [11, 8, 3]),
          c([(830, 565, 15), (815, 525, -10), (790, 517, -25)], [9, 6, 3]), c([(430, 510, -20), (360, 512, -50), (300, 512, -80), (240, 540, -95), (195, 545, -110), (160, 578, -120)], [22, 14, 13, 10, 8, 3]), c([(300, 512, -80), (292, 492, -95), (275, 478, -100)], [8, 5, 2]),
          c([(230, 365, -10), (180, 392, 20), (120, 430, 45), (85, 450, 60), (66, 484, 70)], [14, 11, 9, 6, 2]), c([(340, 375, -20), (338, 350, -30), (328, 326, -35)], [9, 6, 3]), c([(655, 540, 10), (652, 520, 20), (648, 498, 26)], [8, 6, 2]), c([(600, 590, 5), (560, 603, 40), (520, 645, 60)], [15, 12, 3])]
    A = np.concatenate([q.c for q in cs]); g = Grid(A.min(0) - .17, A.max(0) + .17, .0042); e, d = cs[0].c[0], -cs[0].T[0]
    for i, q in enumerate(cs): add_curve(g, q, .035 if i else 0, 1, .06)
    def f(p, F): F = F + .012 * fbm(p / .20, 3, seed) + .004 * noise(p / .035, seed + 1); return torch.where(((p - T(e)) @ T(d) > -.5) & (F < .06), smax(F, splinter_end(p, e + d * .01, d, .026, .34, seed + 2, .8), .006), F)
    g.apply(f, 64); V, F = g.mesh(); V, F = largest_part(V, F, 1); geo.NORM.update(turn=True, shift=(1.33, 0, 0), scale=7. / 2.85); finish_wood(V, F, g, cs, "SnagFork", 300000, .4, 1, seed, crack=.008, snow=.035)

def stump(name, R0, H, seed, moss=.85):
    """broken stump with root flare, torn top"""
    rng = np.random.default_rng(seed); c = Curve([[0, 0, -.35], [0, 0, .1], [.02, .01, H]], [R0 * 1.5, R0 * 1.18, R0 * .92], .05); cs = [c]
    for i in range(8): a = i / 8 * 6.283 + rng.normal(0, .2); d = np.array([math.cos(a), math.sin(a), 0]); l = R0 * rng.uniform(1.5, 2.8); k = R0 * rng.uniform(.22, .36); cs.append(Curve([d * R0 * .35 + [0, 0, R0 * .75], d * R0 * 1.15 + [0, 0, R0 * .10], d * l * .75 + rng.normal(0, .05, 3) * [1, 1, 0] + [0, 0, -k * .35], d * l + [0, 0, -k * 1.3]], [k, k, k * .75, k * .4], .04))
    m = R0 * 3; g = Grid((-m, -m, -.35), (m, m, H + .25), .0075 if R0 < .4 else .010)
    for i, k in enumerate(cs): add_curve(g, k, .12 * R0 / .4 if i else 0, 1, .10)
    def f(p, F): F = F + .06 * R0 * fbm(p / T([.35, .35, .9]), 3, seed); r = p[..., :2].norm(dim=-1); hol = (r - R0 * .45 + .10 * noise(p / .2, seed + 1)); F = torch.where(p[..., 2] > H * .45, torch.maximum(F, -hol * .8 - (H * .75 - p[..., 2]).clamp(min=0) * .7), F); return smax(F, splinter_end(p, [0, 0, H + .12], [.10, .05, 1], .055, H * .75, seed + 2), .008)
    g.apply(f, 64); V, F = g.mesh(); V, F = largest_part(V, F, 1); geo.NORM.update(scale=.65 / (R0 * 1.1)); finish_wood(V, F, g, cs, name, 380000, .9, 0, seed, moss=moss, sprigs=1700, sprig=(.018, .038), bark_mask=-.1, snow=.08)
def mound(name, R0, H, seed):
    """cushion of living moss over buried wood and stones"""
    from rocks import finish_rock
    g = Grid((-R0 * 1.25, -R0 * 1.25, -.15), (R0 * 1.25, R0 * 1.25, H * 1.7), .0075)
    def f(p, F):
        r = p[..., :2].norm(dim=-1) / R0 + .22 * noise(p * T([1, 1, 0]) / (R0 * .6), seed); h = H * (1 - r.clamp(0, 1) ** 2) ** 1.2 * (1 + .55 * noise(p * T([1, 1, 0]) / (R0 * .45), seed + 1)) + .035 * noise(p * T([1, 1, 0]) / .12, seed + 2) * (1.1 - r).clamp(0, 1) - .05 * sstep(.75, 1.1, r); return (p[..., 2] - h) * .75
    g.apply(f, 64); finish_rock(g, name, 160000, moss=3., moss_sprigs=4200, sprig=(.018, .036), seed=seed, disp=(), slot="Soil", keep=1, budget=330000)
NAMES = {"Stump_A": lambda n: stump(n, .32, .7, 801), "Stump_B": lambda n: stump(n, .5, .95, 823, moss=1.), "MossMound_A": lambda n: mound(n, .55, .16, 851), "MossMound_B": lambda n: mound(n, .85, .24, 857), "MossMound_C": lambda n: mound(n, .38, .10, 863), "FallenTrunk_A": lambda n: trunk(n, 8.5, .42, .26, 501), "FallenTrunk_B": lambda n: trunk(n, 13., .50, .26, 517, moss=.88, bark=.12), "FallenTrunk_C": lambda n: trunk(n, 18., .62, .28, 533, moss=1.0, h=.016),
    "RotLog_A": lambda n: rotten(n, 3.2, .36, 601, moss=.62, h=.006), "RotLog_B": lambda n: rotten(n, 2.6, .30, 617, moss=.75), "RotLog_C": lambda n: rotten(n, 3.9, .38, 633, moss=.55, h=.007),
    "Drift_A": lambda n: drift(n, 6.2, .30, 701), "Drift_B": lambda n: drift(n, 4.4, .20, 711), "Drift_C": lambda n: drift(n, 3.0, .13, 721, crown=False, h=.0065), "Drift_D": lambda n: drift(n, 7.5, .36, 731, h=.010), "SnagFork": lambda n: snag(), "Branch": lambda n: branches()}
if __name__ == "__main__":
    A = sys.argv[1:]
    for n, f in NAMES.items():
        if not A or any(n.startswith(a) for a in A): f(n)
