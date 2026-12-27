"""Twig / leaf part meshes for the trees (true geometry, no masks). numpy only.
Part space: metres, the twig starts at the origin and grows along +X, +Z is its upper side, Y is across.
Vertex data shared by all needle / scale / leaf parts:
  COL.r  freshness (0 old inner needle .. 1 new tip growth)      COL.g  random per needle/leaf
  COL.b  openness (0 deep inside the spray .. 1 outer tips)      COL.a  flutter weight (0 at the twig base .. 1)
  UV0    needles: x across, y along the needle; leaves: position in the leaf atlas
  UV1.x  kind: 0 needle/leaf, 1 wood, 2 dead brown needle, 3 lichen, 4 snow     UV1.y  random per shoot
"""
import numpy as np

UP = np.array([0, 0, 1.0])


def nrm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Mesh:
    """Collects pieces; every piece is a dict of per vertex arrays + triangles + material slot."""

    def __init__(self):
        self.shoots = []; self.p, self.n, self.uv, self.uv1, self.c, self.t, self.m, self.k = [], [], [], [], [], [], [], 0

    def add(self, P, T, N, UV, C, UV1=None, mat=0):
        P = np.asarray(P, float).reshape(-1, 3); n = len(P)
        if n == 0 or len(T) == 0: return
        self.p.append(P); self.n.append(np.broadcast_to(N, (n, 3))); self.uv.append(np.broadcast_to(UV, (n, 2)))
        self.uv1.append(np.broadcast_to((0., 0.) if UV1 is None else UV1, (n, 2))); self.c.append(np.broadcast_to(C, (n, 4)))
        T = np.asarray(T).reshape(-1, 3); self.t.append(T + self.k); self.m.append(np.broadcast_to(mat, (len(T),))); self.k += n

    def arrays(self):
        c = np.concatenate
        return dict(P=c(self.p), N=nrm(c(self.n)), UV0=c(self.uv), UV1=c(self.uv1), COL=np.clip(c(self.c), 0, 1), T=c(self.t), MAT=c(self.m))

    def __len__(self):
        return sum(len(t) for t in self.t)


def frames(P, up=UP):
    """Tangent, side, normal along a polyline."""
    t = nrm(np.gradient(P, axis=0)); s = np.cross(np.broadcast_to(up, t.shape), t)
    bad = np.linalg.norm(s, axis=1) < 1e-3
    if bad.any(): s[bad] = np.cross(np.array([1., 0, 0]), t[bad]) + 1e-6
    s = nrm(s); return t, s, np.cross(t, s)


def arclen(P):
    return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])


def tube(P, R, sides=5, uvscale=(1, 1), cap=True, up=UP):
    """Tube along a polyline, returns P,T,N,UV (v in metres*uvscale)."""
    P = np.asarray(P, float); R = np.broadcast_to(R, (len(P),)); t, s, n = frames(P, up); L = arclen(P)
    a = np.linspace(0, 2 * np.pi, sides + 1); ca, sa = np.cos(a), np.sin(a)
    d = s[:, None] * ca[None, :, None] + n[:, None] * sa[None, :, None]
    V = P[:, None] + d * R[:, None, None]
    slope = -np.gradient(R, np.maximum(L, np.arange(len(L)) * 1e-6))[:, None, None]
    N = nrm(d + t[:, None] * slope)
    uv = np.stack(np.broadcast_arrays(a[None] / (2 * np.pi) * uvscale[0], L[:, None] * uvscale[1]), -1)
    k = sides + 1; i, j = np.meshgrid(np.arange(len(P) - 1), np.arange(sides), indexing="ij"); q = (i * k + j).ravel()
    T = np.concatenate([np.stack([q, q + 1, q + k + 1], 1), np.stack([q, q + k + 1, q + k], 1)])
    # side x normal gives +t: s->n is counter clockwise seen from the tip, so (q, q+1, q+k+1) points outwards
    V, N, uv = V.reshape(-1, 3), N.reshape(-1, 3), uv.reshape(-1, 2)
    if cap:
        b = len(V); V = np.concatenate([V, [P[-1] + t[-1] * R[-1] * .6]]); N = np.concatenate([N, [t[-1]]]); uv = np.concatenate([uv, [[.5, L[-1] * uvscale[1]]]])
        o = (len(P) - 1) * k; T = np.concatenate([T, np.stack([o + np.arange(sides), o + np.arange(sides) + 1, np.full(sides, b)], 1)])
    return V, T, N, uv


def curve(p0, d0, L, n, rng, droop=0., lift=0., wob=.0, side=None):
    """Polyline of length L from p0 along d0; droop bends down along the way, lift turns the end up, wob adds slow random bending."""
    d = nrm(np.asarray(d0, float)); P = [np.asarray(p0, float)]; h = L / (n - 1); w = rng.normal(size=3) * wob; w2 = rng.normal(size=3) * wob
    for i in range(n - 1):
        s = (i + .5) / (n - 1); horiz = np.sqrt(max(0., 1 - d[2] ** 2))
        d = nrm(d + (UP * (-droop * horiz + lift * s * s * 2) + w * np.sin(3 * s) + w2 * np.cos(7 * s) * .6) * (1 / (n - 1)))
        P.append(P[-1] + d * h)
    return np.array(P)


def at(P, s):
    """Interpolate a polyline at relative positions s (0..1)."""
    x = np.linspace(0, 1, len(P)); return np.stack([np.interp(s, x, P[:, i]) for i in range(3)], -1)


def needles(M, P, rng, dens, ln, w, open0=0., open1=1., fresh=1., kind=0, start=.0, flat=.55, planeup=UP, flutter=.5, mat=0, tuft=True, lo=1.):
    """Needles along a shoot: spiral, but combed sideways and forward like Douglas fir. dens = needles per metre."""
    L = arclen(P)[-1]; n = max(4, int(L * dens * (1 - start)))
    s = start + (1 - start) * (np.arange(n) + rng.random(n)) / n
    t, sd, nn = frames(P, planeup); T, S, N = nrm(at(t, s)), nrm(at(sd, s)), nrm(at(nn, s)); B = at(P, s)
    a = np.arange(n) * 2.39996 + rng.normal(0, .3, n)           # golden angle spiral
    ca, sa = np.cos(a), np.sin(a) * flat + .12                   # flattened to the sides, few point down
    out = nrm(S * ca[:, None] + N * sa[:, None])
    fwd = np.radians(rng.normal(56, 9, n)) * (1 - .45 * s ** 6)  # needles close up at the tip
    d = nrm(T * np.cos(fwd)[:, None] + out * np.sin(fwd)[:, None])
    l = ln * rng.normal(1, .13, n).clip(.6, 1.4) * (1 - .25 * s ** 8) * (1 - .25 * np.exp(-((s - start) / .05) ** 2)) * np.where(sa > .4, .85, 1)
    pn = nrm(np.cross(d, np.cross(N + rng.normal(0, .55, (n, 3)), d))); ws = np.cross(d, pn) * (w / 2)
    bend = pn * (l * rng.normal(-.06, .05, n))[:, None]
    p0 = B + out * .0012; tp = p0 + d * l[:, None] + bend
    V = np.stack([p0 - ws * .75, p0 + ws * .75, tp + ws * .5, tp - ws * .5], 1).reshape(-1, 3)
    nv = nrm(pn * .5 + out * .45 + N * .35); sg = ws / (w / 2)
    NV = np.stack([nrm(nv - sg * .3), nrm(nv + sg * .3), nrm(nv + sg * .3), nrm(nv - sg * .3)], 1).reshape(-1, 3)
    i = np.arange(n)[:, None] * 4; F = np.concatenate([i + [0, 1, 2], i + [0, 2, 3]])
    op = open0 + (open1 - open0) * s; fr = np.clip((s - .72) / .28, 0, 1) ** 1.2 * fresh
    r = rng.random(n); C = np.zeros((n, 4, 4)); C[..., 0] = fr[:, None]; C[..., 1] = r[:, None]
    C[..., 2] = op[:, None] * np.array([.62, .62, 1, 1]); C[..., 3] = flutter * (.3 + .7 * s)[:, None]
    uv = np.tile(np.array([[0, 0], [1, 0], [1, 1], [0, 1]]), (n, 1))
    M.add(V, F, NV, uv, C.reshape(-1, 4), np.stack(np.broadcast_arrays(np.full((n, 4), float(kind)), np.full((n, 4), rng.random())), -1).reshape(-1, 2), mat)


def wood(M, P, r0, r1, sides=4, flutter=(0, .5), opn=.6, kind=1., mat=0, rng=None):
    R = np.linspace(r0, r1, len(P)); V, T, N, uv = tube(P, R, sides, (1, 1)); L = arclen(P)[-1]
    s = np.clip(uv[:, 1] / max(L, 1e-6), 0, 1); C = np.zeros((len(V), 4)); C[:, 1] = .5 if rng is None else rng.random(); C[:, 2] = opn; C[:, 3] = flutter[0] + (flutter[1] - flutter[0]) * s
    M.add(V, T, N, uv, C, (kind, .5), mat)


def fir_spray(seed, L=1.0, spacing=.06, ang=52, dens=700, ln=.025, w=.0025, droop=.35, hang=.35, width=.46, third=.17, fresh=1., bare=.0, brown=.0, start=.06, prof=.8, lift=.15, up3=.3):
    """Flat drooping side branch of a Douglas fir: axis, side shoots, their side shoots, true needles."""
    rng = np.random.default_rng(seed); M = Mesh()
    ax = curve((0, 0, 0), (1, 0, .02), L, 12, rng, droop, lift + droop * .5, .25)
    r0 = .0032 + .0045 * L; M.shoots.append(ax[2:]); wood(M, ax, r0, .0012, 5, (0, .5), .5, rng=rng)
    needles(M, ax, rng, dens * .9, ln, w, .25, 1, fresh, start=max(.25, start + .1))
    t, sd, up = frames(ax); s = start; k = int(rng.integers(2)); shoots = []
    while s < .965:
        side = 1 if k % 2 else -1; k += 1
        l = width * L * (1 - s) ** prof * min(1, .45 + (s - start) * 4) * rng.uniform(.62, 1.15) + .035
        shoots.append((s + rng.normal(0, .006), side, l)); s += spacing / L * rng.uniform(.35, .7)
    for s, side, l in shoots:
        s = min(max(s, 0), .98); T, S, U = nrm(at(t, s)), nrm(at(sd, s)), nrm(at(up, s)); a = np.radians(rng.normal(ang, 6) - 14 * s)
        q = rng.random(); el = rng.uniform(.5, 1.4) if q < up3 else (-rng.uniform(.3, .9) if q < up3 * 1.35 else rng.normal(.05, .16)); l = l * (.72 if abs(el) > .45 else 1)
        d = nrm(T * np.cos(a) + (S * side * np.cos(el) + U * np.sin(el)) * np.sin(a)); n = max(4, int(l / .035))
        P = curve(at(ax, s), d, l, n, rng, hang * (.6 + l * 2.2), hang * .35 + .1, .35)
        dead = rng.random() < bare; br = rng.random() < brown; M.shoots.append(P)
        wood(M, P, .0011 + .0042 * l, .0008, 4 if l > .12 else 3, (.5 * s, .5 * s + .4), .5, rng=rng)
        op = .35 + .4 * s
        if not dead: needles(M, P, rng, dens, ln * (1 if l > .08 else .88), w, op, 1, fresh, 2 if br else 0, start=.08 if l < .2 else .16, flutter=.7)
        if l > third:
            tt, ss, uu = frames(P); q = .2; kk = int(rng.integers(2))
            while q < .85:
                l3 = l * (1 - q) * .55 * rng.uniform(.55, 1.15)
                if l3 > .03:
                    T3, S3, U3 = nrm(at(tt, q)), nrm(at(ss, q)), nrm(at(uu, q)); a = np.radians(rng.normal(ang - 4, 7))
                    d = nrm(T3 * np.cos(a) + S3 * (1 if kk % 2 else -1) * np.sin(a) + U3 * rng.normal(0, .15))
                    P3 = curve(at(P, q), d, l3, max(3, int(l3 / .035)), rng, hang * (.5 + l3 * 3), .1, .3)
                    wood(M, P3, .0006 + .004 * l3, .0007, 3, (.5, .9), .5, rng=rng)
                    if not dead and rng.random() > bare * .5: needles(M, P3, rng, dens, ln * .95, w, op + .1, 1, fresh, 2 if br else 0, start=.05, flutter=.9)
                kk += 1; q += .05 / l * rng.uniform(.7, 1.3)
    return M


def snow_pads(M, seed, W=.034, T=.026, keep=.82):
    """Loaf shaped clumps of fresh snow lying along every shoot of a finished spray (kind 5)."""
    rng = np.random.default_rng(seed)
    for S in M.shoots:
        L = arclen(S)[-1]
        if L < .06 or rng.random() > keep: continue
        n = max(5, int(L / .022)); a, b = rng.uniform(0, .18), rng.uniform(.80, .99); x = np.linspace(a, b, n); P = at(S, x); t, s, u = frames(P); u = nrm(u * .5 + UP * .5); ph = rng.uniform(0, 6.28, 3); f = arclen(P) / .03
        lump = np.clip(.62 + .30 * np.sin(f * 1.1 + ph[0]) + .26 * np.sin(f * .47 + ph[1]), .06, 1.2); end = np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / 1.6, .04, 1) ** .5; w = W * lump * end * (.6 + min(1., L * 2.2) * .55) * rng.uniform(.8, 1.2); h = T * lump * end * (.7 + min(1., L * 2.2) * .5)
        ang = np.radians([-24, 12, 48, 90, 132, 168, 204]); m = len(ang); jit = rng.normal(1, .09, (n, m)); V = P[:, None] + u[:, None] * .004 + s[:, None] * (np.cos(ang)[None] * w[:, None] * jit)[..., None] + u[:, None] * (np.sin(ang)[None] * h[:, None] * jit)[..., None]; N = nrm(s[:, None] * np.cos(ang)[None, :, None] / 1.2 + u[:, None] * np.sin(ang)[None, :, None])
        i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij"); q = (i * m + j).ravel(); F = np.concatenate([np.stack([q, q + 1, q + m + 1], 1), np.stack([q, q + m + 1, q + m], 1)]); C = np.zeros((n * m, 4)); C[:, 1] = rng.random(); C[:, 2] = 1; C[:, 3] = np.repeat(.4 + .5 * x, m); M.add(V.reshape(-1, 3), F, N.reshape(-1, 3), (0, 0), C, (5., rng.random()))
    return M


def dead_twig(seed, L=.8, kind=1., lichen=.5):
    """Bare grey branchlet with fine broken side twigs and shreds of lichen."""
    rng = np.random.default_rng(seed); M = Mesh(); ax = curve((0, 0, 0), (1, 0, 0), L, 9, rng, .3, .2, .9); wood(M, ax, .0055 * L ** .5 + .001, .0011, 5, (0, .3), .8, rng=rng)
    t, sd, up = frames(ax); s = .08; k = 0
    while s < .97:
        l = L * .5 * (1 - s) ** .7 * rng.uniform(.15, 1); a = np.radians(rng.normal(58, 13)); side = 1 if k % 2 else -1; k += 1
        d = nrm(at(t, s) * np.cos(a) + at(sd, s) * side * np.sin(a) + at(up, s) * rng.normal(0, .35)); P = curve(at(ax, s), d, l, max(3, int(l / .05)), rng, .5, .1, 1.2)
        wood(M, P, .0008 + .004 * l, .0007, 3, (.3 * s, .5), .8, rng=rng); tt, ss, uu = frames(P)
        for q in np.arange(.15, .95, .055 / max(l, .06)):
            l3 = l * (1 - q) * .6 * rng.uniform(.2, 1)
            if l3 > .012:
                a = np.radians(rng.normal(55, 15)); d = nrm(at(tt, q) * np.cos(a) + at(ss, q) * rng.choice([-1, 1]) * np.sin(a) + UP * rng.normal(0, .3))
                wood(M, curve(at(P, q), d, l3, 3, rng, .5, 0, 1), .0011, .0006, 3, (.5, .6), .8, rng=rng)
        if rng.random() < lichen: beard(M, at(P, rng.uniform(.2, .9)), rng, rng.uniform(.03, .09), 5)
        s += .055 / L * rng.uniform(.5, 1.5)
    return M


def beard(M, p, rng, L, n, spread=.16, w=.0014):
    """A tuft of hanging lichen threads: each thread a thin tapering ribbon that wavers and forks."""
    for _ in range(n):
        l = L * rng.uniform(.4, 1.1); k = max(4, int(l / .025)); d = nrm(np.array([rng.normal(0, spread), rng.normal(0, spread), -1.]))
        P = curve(p + rng.normal(0, .006, 3), d, l, k, rng, 1.2, 0, .9); a = rng.uniform(0, np.pi)
        S = nrm(np.array([np.cos(a), np.sin(a), 0]) + rng.normal(0, .15, (k, 3))); ww = w * np.linspace(1, .25, k) * rng.uniform(.6, 1.5)
        V = np.stack([P - S * ww[:, None], P + S * ww[:, None]], 1).reshape(-1, 3); i = np.arange(k - 1)[:, None] * 2
        T = np.concatenate([i + [0, 1, 3], i + [0, 3, 2]]); N = nrm(np.cross([0, 0, 1.], S) + UP * .15); N = np.repeat(N, 2, 0)
        C = np.zeros((2 * k, 4)); C[:, 1] = rng.random(); C[:, 2] = .8; C[:, 3] = np.repeat(np.linspace(.1, 1, k), 2)
        M.add(V, T, N, np.stack([np.tile([0, 1.], k), np.repeat(np.linspace(0, 1, k), 2)], 1), C, (3., rng.random()))


def moss_tuft(seed, R=.06, n=38, L=.032):
    """A cushion of feather moss: arched sprigs with side leaflets, all spreading from the middle. +Z is out of the bark, +X hangs down."""
    rng = np.random.default_rng(seed); M = Mesh()
    for i in range(n):
        a = i * 2.4; r = R * np.sqrt((i + .5) / n); p = np.array([np.cos(a) * r, np.sin(a) * r, -.004 - .010 * (r / R) ** 2]); d = nrm(np.array([np.cos(a) * (.35 + .9 * r / R) + .35, np.sin(a) * (.35 + .9 * r / R), 1.]) + rng.normal(0, .22, 3)); l = L * rng.uniform(.6, 1.25); k = 5; P = [p]
        for q in range(k - 1): d = nrm(d + np.array([.16, 0, -.20])); P.append(P[-1] + d * l / (k - 1))
        P = np.array(P); t, s, u = frames(P, np.array([0, 0, 1.])); g = rng.random(); w = l * .12 * np.array([.75, 1., .85, .55, .12]); V = np.stack([P - s * w[:, None] - u * (w * .35)[:, None], P, P + s * w[:, None] - u * (w * .35)[:, None]], 1); V[:, 0] += t * (w * .9)[:, None]; V[:, 2] += t * (w * .9)[:, None]
        N = nrm(np.repeat(u, 3, 0) * .6 + np.array([0, 0, .7]) + np.repeat(P - [0, 0, -.03], 3, 0) * 5); j = np.arange(k - 1)[:, None] * 3; T = np.concatenate([j + [0, 4, 1], j + [0, 3, 4], j + [1, 5, 2], j + [1, 4, 5]]); V = V.reshape(-1, 3); f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); T[(f * N[T[:, 0]]).sum(1) < 0] = T[(f * N[T[:, 0]]).sum(1) < 0][:, ::-1]
        x = np.repeat(np.linspace(0, 1, k), 3); C = np.stack([x, np.full(3 * k, g), .25 + .75 * x, x * .1], 1); M.add(V, T, N, np.stack([np.tile([0, .5, 1], k), x], 1), C, (4., g))
    return M


def lichen_beard(seed, L=.3, n=46, row=.22):
    rng = np.random.default_rng(seed); M = Mesh()
    for i in range(n): beard(M, np.array([rng.uniform(-row, row), rng.normal(0, .012), 0]), rng, L * rng.uniform(.3, 1), 2, .22)
    return M


def cedar_spray(seed, L=.75, spacing=.032, w=.0024, droop=.9, width=.42, fresh=1., brown=0.):
    """Flat hanging frond of western red cedar: branchlets of overlapping scale leaves as flat lens shaped strips."""
    rng = np.random.default_rng(seed); M = Mesh(); ax = curve((0, 0, 0), (1, 0, .1), L, 14, rng, droop, .25, .25); wood(M, ax, .004, .0013, 4, (0, .5), .5, rng=rng)

    def strip(P, side_v, w0, w1, op0, op1, fr, kind, fl):
        """A flat scale leaf shoot: 3 vertices across (ridge in the middle), scalloped edges."""
        n = len(P); t, s, u = frames(P); S = nrm(np.broadcast_to(side_v, t.shape) - t * (t @ side_v)[:, None]); U = np.cross(t, S); sg_ = np.sign(U[:, 2:3] + 1e-6); S = S * sg_; U = U * sg_
        x = np.linspace(0, 1, n); ww = (w0 + (w1 - w0) * x) * np.where(np.arange(n) % 2, 1.25, .78); ww[-1] = w1 * .25
        V = np.stack([P - S * ww[:, None], P + U * (ww * .45)[:, None], P + S * ww[:, None]], 1).reshape(-1, 3)
        N = np.stack([nrm(U - S * .7), U, nrm(U + S * .7)], 1).reshape(-1, 3); i = np.arange(n - 1)[:, None] * 3
        T = np.concatenate([i + [0, 4, 1], i + [0, 3, 4], i + [1, 5, 2], i + [1, 4, 5]])
        C = np.zeros((3 * n, 4)); C[:, 0] = np.repeat(np.clip((x - .45) / .55, 0, 1) * fr, 3); C[:, 1] = rng.random(); C[:, 2] = np.repeat(op0 + (op1 - op0) * x, 3) * np.tile([1, .92, 1], n); C[:, 3] = np.repeat(fl * (.4 + .6 * x), 3)
        LL = arclen(P)[-1]; M.add(V, T, N, np.stack([np.tile([0, .5, 1], n), np.repeat(x * LL / .012, 3)], 1), C, (float(kind), rng.random()))
    t, sd, up = frames(ax); s = .1; k = 0; M.shoots.append(ax[2:])
    while s < .975:
        l = width * L * (1 - s) ** .72 * min(1, .5 + (s - .1) * 4) * rng.uniform(.7, 1.12) + .02; side = 1 if k % 2 else -1; k += 1
        T, S, U = nrm(at(t, s)), nrm(at(sd, s)), nrm(at(up, s)); a = np.radians(rng.normal(50, 5) - 12 * s); d = nrm(T * np.cos(a) + S * side * np.sin(a) + U * rng.normal(.06, .08))
        P = curve(at(ax, s), d, l, max(5, int(l / .011)), rng, .5 + 2.2 * l, .1, .2); ki = 2 if rng.random() < brown else 0; M.shoots.append(P)
        strip(P, nrm(np.cross(U, d)), w * 1.0, w * .8, .4, .9, .7, ki, .6); tt, ss, uu = frames(P); q = .1; kk = 0
        while q < .96:
            l3 = l * (1 - q) ** .8 * .42 * rng.uniform(.7, 1.15) + .008; a = np.radians(rng.normal(44, 5)); T3, S3, U3 = nrm(at(tt, q)), nrm(at(ss, q)), nrm(at(uu, q)); sg = 1 if kk % 2 else -1; kk += 1
            d3 = nrm(T3 * np.cos(a) + S3 * sg * np.sin(a) + U3 * rng.normal(.03, .06)); P3 = curve(at(P, q), d3, l3, max(4, int(l3 / .0085)), rng, .4 + 2 * l3, 0, .15)
            strip(P3, nrm(np.cross(U3, d3)), w * .9, w * .8, .5, 1, fresh, ki, .9)
            if l3 > .045:
                t4, s4, u4 = frames(P3); g = 0
                for q4 in np.arange(.18, .85, .011 / l3):
                    l4 = l3 * (1 - q4) * .45 * rng.uniform(.6, 1.1) + .004; g += 1; a = np.radians(42); d4 = nrm(nrm(at(t4, q4)) * np.cos(a) + nrm(at(s4, q4)) * (1 if g % 2 else -1) * np.sin(a))
                    strip(curve(at(P3, q4), d4, l4, max(3, int(l4 / .008)), rng, .4, 0, .1), nrm(np.cross(U3, d4)), w * .85, w * .75, .6, 1, fresh, ki, 1)
            q += .0125 / l * rng.uniform(.8, 1.2)
        s += spacing / L * rng.uniform(.4, .6)
    return M


def save_part(M, path, materials=("Needle",)):
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "Tools")); import dmesh
    a = M.arrays(); return dmesh.save(path, a["P"], a["T"], N=a["N"], UV0=a["UV0"], UV1=a["UV1"], COL=a["COL"], MAT=a["MAT"], materials=list(materials))


if __name__ == "__main__":
    import time
    for n, f in (("L", lambda: fir_spray(1)), ("M", lambda: fir_spray(2, .6)), ("hang", lambda: fir_spray(3, 1., droop=1.2, hang=.9)), ("dead", lambda: dead_twig(4)), ("beard", lambda: lichen_beard(5)), ("cedar", lambda: cedar_spray(6))):
        t = time.time(); m = f(); a = m.arrays(); print(n, len(m), "tris", len(a["P"]), "verts", np.ptp(a["P"], 0).round(2), f"{time.time()-t:.2f}s")
