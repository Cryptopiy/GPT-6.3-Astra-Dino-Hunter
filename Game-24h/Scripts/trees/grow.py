"""Growth of whole trees: trunk mesh with real bark relief and buttress roots, branches, twig placement.
A tree = trunk.dmesh (trunk + branch wood) + tree<variant>.npz: parts (list of part files), part (n,), xform (n,3,4), branch (n,), wood branch records."""
import os, sys, functools; os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np, cv2
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "Tools"))
from parts import nrm, frames, curve, at, arclen, UP
import dmesh
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


# ---------- noise ----------
class Noise:
    """Smooth periodic value noise on a lattice (cubic), dims 1..3."""

    def __init__(self, rng, n=32, d=2): self.g = rng.random((n,) * d) * 2 - 1; self.n = n

    def __call__(self, *x):
        x = np.stack([np.asarray(v, float).ravel() for v in np.broadcast_arrays(*x)]); sh = np.broadcast_shapes(*[np.shape(v) for v in x]) if False else None
        return ndi.map_coordinates(self.g, x % self.n, order=3, mode="grid-wrap")


def fbm(nz, x, y, oct=4, gain=.5):
    s = np.broadcast_shapes(np.shape(x), np.shape(y)); r = 0; a = 1
    for k in range(oct): r = r + a * nz(x * 2 ** k + 7.3 * k, y * 2 ** k + 3.1 * k); a *= gain
    return r.reshape(s)


@functools.lru_cache(None)
def height_tex(name):
    p = f"{ROOT}/Source_Assets/trees/tex/T_{name}_H.png"
    if not os.path.exists(p): print("  no height map", name); return np.full((8, 8), .5, np.float32)
    return cv2.imdecode(np.fromfile(p, np.uint8), 0).astype(np.float32) / 255


def sample_h(name, u, v, blur=0.):
    H = height_tex(name); H = ndi.gaussian_filter(H, blur, mode="wrap") if blur > 0 else H; h, w = H.shape
    return ndi.map_coordinates(H, [((1 - v) * h - .5) % h, (u * w - .5) % w], order=1, mode="grid-wrap")


# ---------- wood container ----------
class Wood:
    """COL of wood: r moss, g cavity/occlusion, b weathering (dead, barkless), a wind weight.  UV1: x = branch id (0 trunk), y = 0..1 along the branch."""

    def __init__(self): self.a = []; self.k = 0; self.nb = 1; self.info = []

    def add(self, P, T, N, UV, C, bid, along, mat=0):
        n = len(P); self.a.append((P, T + self.k, N, UV, np.broadcast_to(C, (n, 4)), np.stack(np.broadcast_arrays(np.full(n, float(bid)), along), 1), np.full(len(T), mat))); self.k += n

    def arrays(self): return [np.concatenate(x) for x in zip(*self.a)]

    def tris(self): return sum(len(x[1]) for x in self.a)


def ring_tube(P, R, sides, N_around, v0=0., tile=1., up=UP):
    """Tube with bark coordinates: u repeats N_around times, v keeps the proportions of the bark tile. tile = tile height / tile width."""
    from parts import tube
    V, T, N, uv = tube(P, R, sides, (N_around, 1), True, up); L = arclen(P); Rr = np.maximum(np.broadcast_to(R, (len(P),)), 1e-4)
    d = np.concatenate([[0], np.cumsum(np.diff(L) / (2 * np.pi * (Rr[1:] + Rr[:-1]) / 2 / N_around) / tile)]) + v0
    uv = uv.copy(); uv[:-1, 1] = np.repeat(d, sides + 1); uv[-1, 1] = d[-1]
    return V, T, N, uv


# ---------- trunk ----------
def trunk(W, rng, H, dbh, bark="BarkFir", tile=1.5, tile_w=2.6, relief=.055, sweep=.25, lean=0., butt=1.6, roots=7, root_len=.9, flute=0., taper=.75, top=None, moss=1., moss_h=3., moss_az=90., res=(.011, .013), max_seg=640, mat=0, dead=0., detail_top=7., below=.45):
    """Returns functions axis(z), radius(z) for branch placement. top = height where the trunk is broken (jagged end)."""
    H1 = top or H; R13 = dbh / 2; a0 = np.radians(moss_az)
    c = rng.normal(0, 1, (4, 2)); ph = rng.uniform(0, 6.28, (4, 2)); ln = rng.uniform(0, 6.28)
    def axis(z):
        z = np.asarray(z, float); x = np.clip(z, 0, None) / H; w = np.minimum(1, (np.clip(z, 0, None) / 3.) ** 1.5 * .2 + x * 2)[..., None]
        o = sum(c[k] * np.sin((k + 1) * 2.1 * x[..., None] + ph[k]) / (k + 1) ** 1.6 for k in range(4)) - sum(c[k] * np.sin(ph[k]) / (k + 1) ** 1.6 for k in range(4))
        xy = o * sweep * w + np.array([np.cos(ln), np.sin(ln)]) * lean * np.clip(z, 0, None)[..., None]
        return np.concatenate([xy, z[..., None]], -1)
    def radius(z):
        z = np.asarray(z, float); x = np.clip((H - z) / (H - 1.3), 0, 1.02); r = R13 * (.86 * x ** taper + .14 * x ** 2.2)
        return np.maximum(r + R13 * (butt - 1) * .5 * np.exp(-np.clip(z, -.5, None) / (.55 + .8 * dbh)), .006)
    # ring heights: fine near the ground, coarser above
    zs = [-below]; r0 = max(R13, .02)
    while zs[-1] < H1:
        z = zs[-1]; f = np.clip((z - 2.5) / detail_top, 0, 1); r = float(radius(z)); zs.append(z + max(res[1] * (1 + 9 * f ** 1.5) * min(1.6, max(.35, dbh / .9)), .004) if relief > .01 else z + (.03 if z < .8 else .1))
    zs = np.array(zs); zs[-1] = H1; nz = len(zs)
    Nrep = max(1, int(round(2 * np.pi * R13 / tile_w))); lob = np.sort(rng.uniform(0, 2 * np.pi, roots)); lob = lob * .35 + (np.arange(roots) + rng.uniform(-.25, .25, roots)) * 2 * np.pi / max(roots, 1) * .65
    la = rng.uniform(.45, 1.25, roots); lw = rng.uniform(.16, .34, roots); lt = rng.normal(0, .25, roots)
    n1, n2, n3 = Noise(rng, 16), Noise(rng, 64), Noise(rng, 64); shp = None
    z0 = 0
    # split in vertical sections with their own number of segments, joined by equal border rings
    lim = [(-9, min(2.4, H1)), (min(2.4, H1), min(6, H1)), (min(6, H1), min(14, H1)), (min(14, H1), H1)]; v_run = np.cumsum(np.concatenate([[0], np.diff(zs) / (2 * np.pi * radius((zs[1:] + zs[:-1]) / 2).clip(.003) / Nrep) / tile]))
    v_run = v_run - np.interp(0, zs, v_run) + rng.random(); prev = None
    for si, (a, b) in enumerate(lim):
        ix = np.where((zs >= a - 1e-6) & (zs <= b + 1e-6))[0]
        if len(ix) < 2: continue
        if ix[0] > 0 and prev is not None and ix[0] != prev: ix = np.concatenate([[prev], ix[ix > prev]])
        if ix[0] > 2: ix = np.concatenate([[ix[0] - 2, ix[0] - 1], ix])   # overlap hides the change of resolution
        prev = ix[-1]; z = zs[ix]; rm = float(radius(max(z[0], .8)))
        S = int(np.clip(2 * np.pi * rm * (1.25 if si == 0 else 1) / (res[0] * [1, 1.35, 2.4, 4][si] * min(1.5, max(.35, dbh / .9))), 12, max_seg)); th = np.linspace(0, 2 * np.pi, S + 1); Z, TH = np.meshgrid(z, th, indexing="ij")
        def surf(Z, TH, sh):
            r = radius(Z); e = np.exp(-np.clip(Z, -.3, None) / (.38 + .28 * dbh)); add = 0; ridge = 0
            for k in range(roots):
                d = (TH - lob[k] - lt[k] * e + np.pi) % (2 * np.pi) - np.pi; w_ = lw[k] * (1.25 - .55 * e); q = np.exp(-(d / w_) ** 2); low = np.exp(-np.clip(Z, -.25, None) / (.13 + .1 * dbh))
                add = add + la[k] * q * (e * R13 * (butt - 1) * .75 + low * root_len * R13 * .8); ridge = ridge + q * e
            # large shape: not round, long flutes
            nn = n1(np.cos(TH) * 1.3 + 5, Z * .12 + np.sin(TH) * 1.3).reshape(Z.shape); fl = n2((np.cos(TH) + 1) * 3.2 + 11, (np.sin(TH) + 1) * 3.2 + Z * .05).reshape(Z.shape)
            fade = np.exp(-np.clip(Z, 0, None) / 9)
            r = r * (1 + .06 * nn + (.05 + flute * fade) * fl) + add
            uu = TH / (2 * np.pi) * Nrep; wob = n3(np.cos(TH) * 2 + 9, np.sin(TH) * 2 + Z * .35).reshape(Z.shape) * .05; vv = np.interp(Z, zs, v_run) + wob * .4
            depth = relief * np.clip(radius(np.clip(Z, 0, None)) / R13, .12, 1.15); h = sample_h(bark, uu.ravel(), vv.ravel(), sh).reshape(Z.shape)
            if shp is not None and shp != sh: k = min(len(Z), 40); f = np.clip((np.arange(k) - 3) / 30, 0, 1)[:, None]; h[:k] = h[:k] * f + sample_h(bark, uu[:k].ravel(), vv[:k].ravel(), shp).reshape(h[:k].shape) * (1 - f)   # no step where the resolution changes
            m = mossmask(Z, TH, ridge, h); r = r + (h - .72) * depth
            return r, uu, vv, h, m, ridge
        def mossmask(Z, TH, ridge, h):
            side = .5 + .5 * np.cos(TH - a0); g = fbm(n2, np.cos(TH) * 2.2 + Z * .5 + 8, np.sin(TH) * 2.2 + Z * .9 + 8, 4).reshape(Z.shape)
            return np.clip((moss * (.15 + 1.15 * side ** 1.3) * np.exp(-np.clip(Z - .25, 0, None) / moss_h) + .55 * moss * np.clip(ridge, 0, 1) * np.exp(-np.clip(Z, 0, None) / .8) + .42 * g - .42 + (.5 - h) * .22) * 3.2, 0, 1) if moss > 0 else np.zeros_like(Z)
        tex_px = height_tex(bark).shape[1] / (2 * np.pi * rm / Nrep); sh_ = round(max(0, tex_px * (2 * np.pi * rm / S) * .35), 2); r, uu, vv, h, m, ridge = surf(Z, TH, sh_); shp = sh_
        cush = np.clip(fbm(n3, np.cos(TH) * 5 * (.4 + rm) + 20, np.sin(TH) * 5 * (.4 + rm) + Z * 6, 3).reshape(Z.shape) * .5 + .5, 0, 1); r = r + m * (.008 + .03 * cush ** 1.5) * min(1, dbh / .8)
        if top is not None:   # splintered end: length differs around the trunk
            pass
        A = axis(Z.ravel()).reshape(*Z.shape, 3); V = A + np.stack([np.cos(TH) * r, np.sin(TH) * r, np.zeros_like(r)], -1)
        if top is not None:
            j = n2(np.cos(TH) * 7 + 9, np.sin(TH) * 7 + 9).reshape(Z.shape) * .6 + n3(np.cos(TH) * 16 + 30, np.sin(TH) * 16 + 30).reshape(Z.shape) * .4
            V[..., 2] = np.minimum(V[..., 2], H1 - (.5 + .5 * np.clip(j * 1.6, -1, 1)) * dbh * 1.1)
        dz = np.gradient(V, axis=0); dt = np.gradient(V, axis=1); dt[:, 0] = dt[:, -1] = (V[:, 1] - V[:, -2]) / 2; Nn = nrm(np.cross(dt, dz)); V[:, -1] = V[:, 0]
        cav = np.clip(1 - (.75 - h) * 1.1, .15, 1) * np.clip(.45 + .55 * np.clip(Z / .5, 0, 1) + .25 * ridge, .3, 1); C = np.stack([m, cav, np.full_like(m, dead), np.clip(Z / H, 0, 1) ** 2], -1)
        k = S + 1; i, jj = np.meshgrid(np.arange(len(z) - 1), np.arange(S), indexing="ij"); q = (i * k + jj).ravel(); F = np.concatenate([np.stack([q, q + 1, q + k + 1], 1), np.stack([q, q + k + 1, q + k], 1)])
        W.add(V.reshape(-1, 3), F, Nn.reshape(-1, 3), np.stack([uu, vv], -1).reshape(-1, 2), C.reshape(-1, 4), 0, np.clip(Z / H, 0, 1).ravel(), mat)
    return axis, radius, Nrep


# ---------- placing ----------
class Place:
    def __init__(self): self.part = []; self.X = []; self.b = []; self.names = []

    def id(self, name):
        if name not in self.names: self.names.append(name)
        return self.names.index(name)

    def add(self, name, p, x, up, s, bid=0, roll=0.):
        x = x / np.linalg.norm(x); y = np.cross(up, x); l = np.linalg.norm(y)
        y = np.array([0, 1., 0]) if l < 1e-3 else y / l; z = np.cross(x, y); c, sn = np.cos(roll), np.sin(roll); y, z = y * c + z * sn, z * c - y * sn
        self.part.append(self.id(name)); self.X.append(np.column_stack([x * s, y * s, z * s, p])); self.b.append(bid)

    def arrays(self): return np.array(self.part, np.int32), np.array(self.X, np.float32).reshape(-1, 3, 4), np.array(self.b, np.int32)


PLEN = {}   # nominal length of parts, filled by species.py


def bough(W, Q, rng, p0, d0, L, r0, bid, S, shade=0., alive=1., mat=1, bark_tile=.35):
    """One first order branch of a conifer with its side branchlets. S = species dict."""
    n = max(5, int(L / .16) + 2); P = curve(p0, d0, L, n, rng, S["droop"] * (.5 + .35 * L ** .5) * rng.uniform(.6, 1.35), S["lift"] * rng.uniform(.5, 1.4), S.get("wob", .5))
    x = np.linspace(0, 1, n); R = r0 * ((1 - x) ** .8 * .92 + .08); R[0] *= 1.35; Nr = max(1, int(round(2 * np.pi * r0 / bark_tile)))
    V, T, N, uv = ring_tube(P, R, int(np.clip(6 + r0 * 90, 6, 14)), Nr, rng.random()); al = np.append(np.repeat(x, len(V) // n), 1.)
    mo = np.clip(N[:, 2] * 1.4 - .1 + rng.normal(0, .15), 0, 1) * S.get("bmoss", .5) * np.clip(1.25 - al * 1.6, 0, 1) * (shade * .7 + .3)
    W.add(V, T, N, uv, np.stack([mo, np.full(len(V), .8 - .3 * shade), np.full(len(V), 1. - alive), al], 1), bid, al, mat)
    t, sd, up = frames(P); parts = S["parts"]
    if alive <= .5:   # dead branch: stubs and bare twigs with lichen
        s = .12
        while s < .95 and L > .5:
            l2 = np.clip(.5 * L * (1 - s) * rng.uniform(.3, 1), .2, 1.1); a = np.radians(rng.normal(60, 14)); d = nrm(at(t, s) * np.cos(a) + at(sd, s) * rng.choice([-1, 1]) * np.sin(a) + UP * rng.normal(-.1, .25))
            if rng.random() < .75: nm = rng.choice(S["dead"]); Q.add(nm, at(P, s), d, UP, l2 / PLEN[nm], bid, rng.normal(0, .5))
            if rng.random() < S.get("beard", .3): nm = rng.choice(S["beards"]); Q.add(nm, at(P, s), nrm(at(t, s) * [1, 1, 0] + 1e-6), UP, rng.uniform(.5, 1.3), bid)
            s += .28 / L * rng.uniform(.6, 1.6)
        return P
    s = np.clip(S["bare"] * (.7 + .8 * shade) * rng.uniform(.7, 1.3) + .1 / max(L, .3), .04, .5); k = int(rng.integers(2)); s0 = s
    while s < .985:
        rest = L * (1 - s); l2 = S["wide"] * L ** .72 * (1 - s) ** S.get("prof", .62) * rng.uniform(.6, 1.18) * min(1., .5 + (s - s0) * 3.5) + .16; l2 = min(l2, S["lmax"] * rng.uniform(.8, 1.1)); side = 1 if k % 2 else -1; k += 1
        top = rng.random() < S.get("ontop", .16); a = np.radians(rng.normal(S["ang"], 8) - 14 * s); T1, S1, U1 = nrm(at(t, s)), nrm(at(sd, s)), nrm(at(up, s))
        if top: d = nrm(T1 * .8 + U1 * rng.uniform(.25, .6) + S1 * rng.normal(0, .5)); l2 *= .7
        else: d = nrm(T1 * np.cos(a) + S1 * side * np.sin(a) + UP * (rng.normal(-.06, .13) - S.get("sag", .1) * l2))
        c = [q for q in parts if .62 < l2 / PLEN[q] < 1.45] or [min(parts, key=lambda q: abs(np.log(l2 / PLEN[q])))]
        if rng.random() < S.get("thin", 0.) + .45 * shade * (1 - s) ** 2: c = S["sparse"]
        nm = c[int(rng.integers(len(c)))]; Q.add(nm, at(P, s), d, UP, l2 / PLEN[nm], bid, rng.normal(0, .28))
        if rng.random() < S.get("pend", .3) and L > 1.2 and s < .93:      # hanging sprays below the branch
            nm = rng.choice(S["hang"]); l3 = min(l2 * rng.uniform(.6, 1.), PLEN[nm] * 1.3); d = nrm(T1 * rng.uniform(.25, .7) + S1 * rng.normal(0, .45) - UP * rng.uniform(.7, 1.2)); Q.add(nm, at(P, s), d, T1 + UP * .3, l3 / PLEN[nm], bid, rng.normal(0, .8))
        if rng.random() < S.get("beard", .3) * shade * .55 and L > 1: nm = rng.choice(S["beards"]); Q.add(nm, at(P, min(1, s + .02)), nrm(T1 * [1, 1, 0] + 1e-6), UP, rng.uniform(.4, 1.1), bid)
        s += S["space"] / L * rng.uniform(.65, 1.35)
    nm = rng.choice(S["tip"]); Q.add(nm, at(P, .93), nrm(at(t, .97) + UP * .06), UP, np.clip(.32 * L ** .5, .25, .9) / PLEN[nm] * rng.uniform(.85, 1.15), bid, rng.normal(0, .15))
    return P


def conifer(W, Q, rng, S):
    """Whole conifer from a species dict (see species.py)."""
    H = S["H"]; axis, radius, Nrep = trunk(W, rng, H, S["dbh"], **S["trunk"]); zb, zt = S["crown"], (S["trunk"].get("top") or H); bid = 0; az = rng.uniform(0, 6.28); one = rng.uniform(0, 6.28); gap = Noise(rng, 32)
    def put(z, L, a, elev, alive=1., shade=0.):
        nonlocal bid
        bid += 1; r = float(radius(z)); d = np.array([np.cos(a) * np.cos(elev), np.sin(a) * np.cos(elev), np.sin(elev)]); c = axis(np.array(z)); r0 = min(S.get("brad", .0125) * L ** 1.05 + .0045, r * .62); p = c + np.array([np.cos(a), np.sin(a), 0]) * max(r * .75, 0)
        bough(W, Q, rng, p, d, L, r0, bid, S, shade, alive)
    # living crown
    z = zb if not S.get('snag') else 1e9
    while z < zt - .12:
        t = (z - zb) / (H - zb); m = int(rng.integers(S["whorl"][0], S["whorl"][1] + 1)); az += rng.uniform(.5, 1.6)
        for i in range(m):
            zz = z + rng.normal(0, S["scatter"]) ; a = az + i * 2 * np.pi / m + rng.normal(0, .28)
            if zz > zt - .08 or zz < zb * .9: continue
            tt = np.clip((zz - zb) / (H - zb), 0, 1); L = S["Lmax"] * S["shape"](tt) * rng.uniform(*S.get("Lvar", (.68, 1.14))) * (1 + S.get("oneside", .2) * np.cos(a - one)) * (1 + S.get("rough", .2) * gap(np.array([np.cos(a) * 1.5 + 4]), np.array([zz * .45]))[0])
            if rng.random() < S.get("miss", .08) or L < .1: continue
            e = np.radians(S["elev"](tt) + rng.normal(0, 7)); put(zz, max(L, .15), a, e, 1., np.clip(1.15 - tt * 1.5, 0, 1) * S.get("shade", .7))
        # weaker branches between the whorls
        nx = S["inter"](t) * rng.uniform(.8, 1.2)
        for _ in range(rng.poisson(S.get("between", 1.6))):
            zz = z + rng.uniform(.1, .9) * nx; tt = np.clip((zz - zb) / (H - zb), 0, 1)
            if zz < zt - .1: put(zz, max(.15, S["Lmax"] * S["shape"](tt) * rng.uniform(.25, .7)), rng.uniform(0, 6.28), np.radians(S["elev"](tt) + rng.normal(0, 12)), 1., np.clip(1.2 - tt * 1.4, 0, 1) * S.get("shade", .7))
        z += nx
    # dead branches and stubs below the crown
    for _ in range(S.get("ndead", 0)):
        zz = zb * (rng.uniform(S.get("deadlow", .25), 1.12) ** .8 if not S.get('snag') else rng.uniform(S['deadlow'], .97)); q = np.clip(zz / zb, 0, 1); sn = S.get('snag'); long = rng.random() < (.72 if sn else .3 + .5 * q ** 2)
        put(zz, (S["Lmax"] * (1 - .62 * q) * rng.uniform(.35, 1.1) if sn else rng.uniform(.8, .55 * S["Lmax"] + .8) * (.4 + .6 * q)) if long else rng.uniform(.08, .45), rng.uniform(0, 6.28), np.radians(rng.normal(-8 if not sn else -22 + 30 * q, 12)), 0., .8)
    # leading shoot
    if not S["trunk"].get("top"):
        c = axis(np.array(H - .25)); nm = rng.choice(S["tip"]); Q.add(nm, c, np.array([rng.normal(0, .06), rng.normal(0, .06), 1.]), np.array([1., 0, 0]), .55 / PLEN[nm], 0)
        for i in range(5): a = i * 2.4 + az; Q.add(nm, axis(np.array(H - .2 - .05 * i)), np.array([np.cos(a) * .75, np.sin(a) * .75, .8]), UP, .32 / PLEN[nm], 0)
    return axis, radius


def moss_tufts(W, Q, rng, n, zmax=5.):
    """Real little moss cushions on the mossy bark near the ground, so its edge is fuzzy."""
    if not n: return
    P, T, N, UV, C, UV1, M = W.arrays(); w = np.clip(C[T, 0].mean(1) - .35, 0, 1) * (P[T, 2].mean(1) > -.02) * (P[T, 2].mean(1) < zmax) * (UV1[T[:, 0], 0] == 0); a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2; w = w * a * np.exp(-np.clip(P[T, 2].mean(1), 0, None) / 1.8); area = (w > 0) @ a
    if w.sum() <= 0: return
    n = int(min(n, area * 420)); f = rng.choice(len(T), n, p=w / w.sum()); names = ["MossA", "MossB", "MossC"]
    for i in f:
        nn = nrm(N[T[i]].mean(0)); p = P[T[i]].mean(0) - nn * .006; d = np.array([0, 0, -1.]) - nn * -nn[2]; d = d if np.linalg.norm(d) > .2 else np.array([1., 0, 0]); nm = names[int(rng.integers(3))]; Q.add(nm, p, nrm(d + rng.normal(0, .35, 3) @ (np.eye(3) - np.outer(nn, nn))), nn, rng.uniform(.6, 1.25), 0)


def export(name, W, Q, variants, mats, meta=None, out=None):
    """variants: {suffix: {part name: replacement or None} or callable(name)->name|None}"""
    out = out or f"Source_Assets/trees/{name}"; o = os.path.join(ROOT, out); os.makedirs(o, exist_ok=True); P, T, N, UV, C, UV1, M = W.arrays()
    dmesh.save(o + "/trunk.dmesh", P, T, N=N, UV0=UV, UV1=UV1, COL=C, MAT=M, materials=mats, meta=meta or {}); part, X, b = Q.arrays() if Q.part else (np.zeros(0, np.int32), np.zeros((0, 3, 4), np.float32), np.zeros(0, np.int32))
    for suf, f in variants.items():
        nm = [f(q) for q in Q.names]; keep = np.array([nm[p] is not None for p in part], bool) if len(part) else np.zeros(0, bool); used = sorted({n for n in nm if n}); mp = np.array([used.index(n) if n else -1 for n in nm] or [0], np.int32)
        np.savez(o + f"/tree{suf}.npz", parts=np.array([f"Source_Assets/trees/parts/{u}.dmesh" for u in used]), part=mp[part[keep]] if len(part) else part, xform=X[keep], branch=b[keep])
    return dict(tris=int(W.tris()), inst=int(len(part)), size=(P.max(0) - P.min(0)).round(1).tolist())
