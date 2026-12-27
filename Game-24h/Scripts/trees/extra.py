"""Broken stumps and cheap far conifers. Called by species.build."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__)); import grow
from grow import Noise, nrm, fbm, sample_h, Wood, ROOT
import dmesh


def stump(W, rng, H, dbh, bark="WoodSilver", roots=7, moss=1.1, rot=.5):
    """Broken trunk: relief outside, splintered rim with tall shards, hollow rotten heart. Slots 0 outside wood/bark, 1 broken wood."""
    R = dbh / 2; n1, n2, n3 = Noise(rng, 32), Noise(rng, 64), Noise(rng, 64); lob = np.sort(rng.uniform(0, 6.28, roots)); la = rng.uniform(.5, 1.0, roots); lw = rng.uniform(.16, .32, roots); S = 720; th = np.linspace(0, 2 * np.pi, S + 1); hi = rng.uniform(0, 6.28); Nr = max(1, round(2 * np.pi * R / 1.2))
    nc = int(rng.integers(20, 28)); ed = np.sort((np.arange(nc) + rng.uniform(-.38, .38, nc)) / nc * 2 * np.pi); wd_ = np.diff(np.append(ed, ed[0] + 2 * np.pi)); tall = rng.random(nc) ** 2.2; sl = rng.normal(0, .5, nc); apex = rng.uniform(.25, .75, nc)
    def rimh(TH):   # splinters: every one has its own width, height and slanted or pointed end; one side of the stump stands higher
        t = TH.ravel() % (2 * np.pi); k = np.searchsorted(ed, t, side="right") - 1; x = ((t - ed[k]) % (2 * np.pi)) / wd_[k]; k = k % nc; mid = ed[k] + wd_[k] / 2; side = .5 + .5 * np.cos(mid - hi); top = .30 + .30 * side ** 1.4 + .52 * tall[k] * (.35 + .65 * side)
        w = wd_[k] * R; drop = np.where(x < apex[k], (apex[k] - x) / apex[k], (x - apex[k]) / (1 - apex[k])); f = n3(np.cos(t) * 42 + 7, np.sin(t) * 42 + 7); return H * np.clip(top + .03 * f, .2, 1.05) - drop ** 1.25 * w * (1.1 + 2.2 * tall[k]) + sl[k] * (x - .5) * w
    rim = rimh(th).reshape(th.shape); rim[-1] = rim[0]
    def rad(TH, Z):
        e = np.exp(-np.clip(Z, -.2, None) / (.30 + .25 * dbh)); low = np.exp(-np.clip(Z, -.04, None) / (.13 + .08 * dbh)); add = 0
        for k in range(roots): d = (TH - lob[k] + np.pi) % (2 * np.pi) - np.pi; add = add + la[k] * np.exp(-(d / lw[k]) ** 2) * (e * R * .45 + low * R * .9)
        return R * (1 + .07 * n1(np.cos(TH) * 1.4 + 5, np.sin(TH) * 1.4 + Z * .2).reshape(TH.shape) + .05 * n2(np.cos(TH) * 3 + 11, np.sin(TH) * 3 + 11).reshape(TH.shape)) + add
    m = 230; q = np.linspace(0, 1, m)[:, None]; Z = -.35 + (rim[None] + .35) * q; TH = np.broadcast_to(th[None], Z.shape); u = TH / (2 * np.pi) * Nr; v = Z / 1.2; h = sample_h(bark, u.ravel(), v.ravel(), 1.).reshape(Z.shape); r = rad(TH, Z)
    side = .5 + .5 * np.cos(TH - 1.6); g = fbm(n2, np.cos(TH) * 2 + Z + 8, np.sin(TH) * 2 + Z * .8 + 8, 4).reshape(Z.shape); mo = np.clip((moss * (.3 + .9 * side) * np.exp(-np.clip(Z - .15, 0, None) / .7) + .45 * g - .45 + (.5 - h) * .2) * 3, 0, 1); mo = np.maximum(mo, np.clip((q - .90) * 5, 0, 1) * np.clip(g * 1.6 + .2, 0, 1) * moss * (Z < H * .5))
    cu = np.clip(fbm(n3, np.cos(TH) * 5 * R * 2 + 20, np.sin(TH) * 5 * R * 2 + Z * 7, 3).reshape(Z.shape) * .5 + .5, 0, 1); r = r + (h - .7) * .035 + mo * (.01 + .035 * cu ** 1.5); r = r * (1 - .05 * q ** 6)
    V = np.stack([np.cos(TH) * r, np.sin(TH) * r, Z], -1)
    def grid(V, uv, C, mat, flip=False):
        a, b = V.shape[:2]; dz = np.gradient(V, axis=0); dt = np.gradient(V, axis=1); dt[:, 0] = dt[:, -1] = (V[:, 1] - V[:, -2]) / 2; N = nrm(np.cross(dt, dz)) * (-1 if flip else 1); i, j = np.meshgrid(np.arange(a - 1), np.arange(b - 1), indexing="ij"); q = (i * b + j).ravel(); F = np.concatenate([np.stack([q, q + 1, q + b + 1], 1), np.stack([q, q + b + 1, q + b], 1)]); F = F[:, ::-1] if flip else F
        W.add(V.reshape(-1, 3), F, N.reshape(-1, 3), uv.reshape(-1, 2), C.reshape(-1, 4), 0, 0., mat)
    grid(V, np.stack([u, v], -1), np.stack([mo, np.clip(.35 + .65 * h, 0, 1), np.ones_like(h), h * 0], -1), 0)
    # inside: from the rim down along the shards into a rotten bowl
    k = 90; t = np.linspace(0, 1, k)[:, None]; R0 = np.hypot(V[-1, :, 0], V[-1, :, 1])[None]; wall = .045 + .05 * (.5 + .5 * n2(np.cos(th) * 5 + 3, np.sin(th) * 5 + 3)); r2 = R0 * (1 - t) ** .8 * (1 - wall[None] * np.clip(t * 12, 0, 1)); T2 = np.broadcast_to(th[None], r2.shape); x, y = np.cos(T2) * r2, np.sin(T2) * r2
    floor = H * .30 + .16 * n1(x * 3 + 5, y * 3 + 5).reshape(x.shape) + H * .20 * np.clip(n3(x * 22 + 9, y * 22 + 9).reshape(x.shape), 0, 1) ** 1.3 + .05 * n3(x * 60, y * 60).reshape(x.shape); w = np.clip((t - .02) / .30, 0, 1) ** .55; z = rim[None] * (1 - w) + np.minimum(floor, rim[None]) * w; V2 = np.stack([x, y, z], -1); V2[0] = V[-1]
    m2 = np.clip(n2(x * 4 + 2, y * 4 + 2).reshape(x.shape) * 1.6 - .1 + t * .6, 0, 1) * moss * .8; V2[..., 2] += m2 * .02 * (t > .03)
    grid(V2, np.stack([T2 / 6.283 * 3, z / .8 + t], -1), np.stack([m2, np.clip(.4 + (z - H * .2) / H, .25, 1), np.ones_like(z), z * 0], -1), 1)


def far_conifer(name, seed, H, reach, base, n=74, tris_per=8, bare=.0):
    """~700 triangles with the outline of the near firs: every bough is a drooping pointed leaf with a notch, folded, plus a hanging flap; colours hold the self shadowing. UV1.x = 0 needle, 1 wood."""
    rng = np.random.default_rng(seed); P, N, C, U1, T = [], [], [], [], []
    def add(V, F, n_, c, k): o = sum(len(p) for p in P); P.append(np.asarray(V, float)); N.append(np.asarray(n_, float)); C.append(np.asarray(c, float)); U1.append(np.full((len(V), 2), (k, rng.random()))); T.append(np.asarray(F) + o)
    s = 5; a = np.arange(s) * 2 * np.pi / s; rb = H * .0155; zt = [-.6, H * .96]; V = np.concatenate([np.stack([np.cos(a) * rb * f, np.sin(a) * rb * f, np.full(s, z)], 1) for z, f in zip(zt, (1.15, .1))]); F = [[i, (i + 1) % s, (i + 1) % s + s] for i in range(s)] + [[i, (i + 1) % s + s, i + s] for i in range(s)]
    add(V, F, np.concatenate([np.stack([np.cos(a), np.sin(a), a * 0], 1)] * 2), np.tile([0, .5, .6, 0], (2 * s, 1)), 1.)
    zs = base + (H - base) * (1 - (1 - (np.arange(n) + rng.random(n)) / n) ** 1.0) ** 1.12; az = np.arange(n) * 2.399 + rng.normal(0, .35, n)
    for z, b in zip(zs, az):
        t = (z - base) / (H - base); L = reach * ((1 - t) ** .8 * (.8 + .2 * min(1, t * 6)) + .05) * rng.uniform(.7, 1.15); el = np.radians(np.interp(t, [0, .5, 1], [-22, -6, 42]) + rng.normal(0, 6)); d = np.array([np.cos(b), np.sin(b), 0]); sd = np.array([-np.sin(b), np.cos(b), 0]); wd = L * rng.uniform(.30, .44) + .12; dr = L * rng.uniform(.10, .2)
        o = np.array([0, 0, z]); f = lambda x, y, dz: o + d * x * L * np.cos(el) + sd * y * wd + np.array([0, 0, x * L * np.sin(el) - dr * (x * x) * 1.2 + dr * .8 * x ** 4 + dz])
        V = np.array([f(.02, 0, .0), f(.38, 1, -.16 * wd), f(.58, .42, -.05), f(.80, .62, -.10 * wd), f(1, 0, 0), f(.80, -.55, -.12 * wd), f(.6, -.4, -.05), f(.36, -.95, -.18 * wd), f(.55, 0, .10 * wd), f(.45, .1, -.55 * wd), f(.85, -.05, -.32 * wd), f(.72, 0, .02)])
        F = [[0, 8, 1], [1, 8, 2], [2, 8, 3], [3, 8, 4], [4, 8, 5], [5, 8, 6], [6, 8, 7], [7, 8, 0], [0, 9, 11], [9, 10, 4], [9, 4, 11]]; x = np.array([.02, .38, .58, .8, 1, .8, .6, .36, .55, .45, .85, .72]); nn = nrm(d[None] * (x[:, None] * .75) + np.array([0, 0, .62]) + (V - o - d * ((V - o) @ d)[:, None]) * (.7 / wd)); nn[9:11] = nrm(d * .8 + np.array([0, 0, -.1]))
        op = np.clip(.15 + 1.0 * x, 0, 1); op[9:] *= .55; fr = np.where(x > .75, .55, .1); add(V, F, nn, np.stack([fr, np.full(12, rng.random()), op, op * 0], 1), 0.)
    k = 6; a = np.arange(k) * 1.047; top = np.array([[0, 0, H]] + [[np.cos(q) * .16 * (1 + i % 2), np.sin(q) * .16 * (1 + i % 2), H - .9 - .3 * (i % 2)] for i, q in enumerate(a)]); add(top, [[0, 1 + i, 1 + (i + 1) % k] for i in range(k)], nrm(top - [0, 0, H - 1.2]), np.tile([.4, .5, .9, 0], (k + 1, 1)), 0.)
    P, N, C, U1, T = map(np.concatenate, (P, N, C, U1, T)); o = f"{ROOT}/Source_Assets/trees/{name}"; dmesh.save(o + "/trunk.dmesh", P, T, N=N, UV0=np.zeros((len(P), 2)), UV1=U1, COL=C, materials=["FarNeedle"]); np.savez(o + "/tree.npz", parts=np.array([], "U1"), part=np.zeros(0, np.int32), xform=np.zeros((0, 3, 4), np.float32), branch=np.zeros(0, np.int32)); return dict(tris=len(T))
