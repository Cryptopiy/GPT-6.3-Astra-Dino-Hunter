"""Dead wood: logs, snags, dead trees, stumps, branches, root plate, bark. python Assets/rocks/wood.py [name part ...]
A piece is a set of limbs (bent tapered cylinders with their own straight space, grain along X). Thick limbs are merged as a signed
distance field, twigs thinner than the grid are tubes that grow out of it."""
import json
import math
import sys
import time

import numpy as np
import torch
from lib import (DEV, ROOT, Mesh, T, ao_sdf, chunks, compact, fbm, frames, grad, largest_part, moss_sprigs, noise, project, resample, simplify,
                 smooth, snow_cap, surface_nets, vertex_normals, voronoi)

OUT = ROOT / "Assets/build/rocks/mesh"
BARK, BARE, ROT = 0.0, 0.5, 1.0


class Limb:
    """style: dict(kind 'silver'|'bark'|'rotten', bark: part covered 0..1, rot: 0..1, twist, crack, lump). ends: 'round', 'broken', 'cut' for start and end."""

    def __init__(self, C, R, style, ends=("round", "round"), splinter=0.35, cell=0.045, step=None, hollow=None, knots=0, seed=0):
        R = np.asarray(R, float)
        step = step or max(0.04, float(R.max()) * 0.5)
        self.C, self.R, self.s = resample(C, R, step)
        self.t, self.sd, self.up = frames(self.C)
        self.L = float(self.s[-1])
        self.style, self.ends, self.splinter, self.hollow, self.seed = style, ends, splinter, hollow, seed
        self.cell = max(cell, 0.42 * float(R[-1] if ends[1] == 'broken' else R[0])) if float(R.max()) < 0.2 else cell
        r = np.random.default_rng(seed + 900)
        self.knots = [(r.uniform(0.08, 0.92) * self.L, r.uniform(-math.pi, math.pi), r.uniform(0.6, 1.3)) for _ in range(knots)]
        self.off = float(r.uniform(0, 50))
        self.rmax = float(self.R.max())
        g = lambda x: T(x)
        self.A, self.B = g(self.C[:-1]), g(self.C[1:])
        self.gR, self.gS, self.gs = g(self.R), g(self.s), g(self.sd)
        self.gt, self.gu = g(self.t), g(self.up)
        self.lo, self.hi = self.C.min(0) - self.rmax * 1.5 - 0.06, self.C.max(0) + self.rmax * 1.5 + 0.06
        if splinter and "broken" in ends:
            self.lo -= 0.05
            self.hi += 0.05

    def local(self, p, frame=False):
        """s along the limb, y, z across, r(s)."""
        d = self.B - self.A
        L2 = (d * d).sum(-1)
        out = []
        for q in p.split(max(20000, 5000000 // len(d))):
            w = q[:, None] - self.A[None]
            t = (w * d).sum(-1) / L2
            t0 = t.clone()
            t = t.clamp(0, 1)
            dist = (w - t[..., None] * d).norm(dim=-1)
            k = dist.argmin(1)
            i = torch.arange(len(q), device=DEV)
            tt, raw = t[i, k], t0[i, k]
            # open ends continue as straight lines
            if self.ends[0] != "round":
                tt = torch.where((k == 0) & (raw < 0), raw, tt)
            if self.ends[1] != "round":
                tt = torch.where((k == len(d) - 1) & (raw > 1), raw, tt)
            c = self.A[k] + d[k] * tt[:, None]
            u = tt.clamp(0, 1)[:, None]
            S = self.gs[k] * (1 - u) + self.gs[k + 1] * u
            U = self.gu[k] * (1 - u) + self.gu[k + 1] * u
            v = q - c
            s = self.gS[k] + (self.gS[k + 1] - self.gS[k]) * tt
            r = self.gR[k] * (1 - u[:, 0]) + self.gR[k + 1] * u[:, 0]
            rho = v.norm(dim=-1)
            y, z = (v * S).sum(-1), (v * U).sum(-1)
            o = [s, y, z, r, rho]
            if frame:
                o += [self.gt[k] * (1 - u) + self.gt[k + 1] * u, S, U]
            out.append(o)
        return [torch.cat(x) for x in zip(*out)]

    def surface(self, s, y, z, r, rho):
        """Outward displacement and layer at a point of the limb."""
        st, sd = self.style, self.seed
        h = 1 / rho.clamp_min(0.3 * r).clamp_min(1e-3)
        cy, cz = y * h, z * h
        tw = st.get("twist", 0.0)
        if tw:
            a = tw * s
            c_, s_ = torch.cos(a), torch.sin(a)
            cy, cz = cy * c_ - cz * s_, cy * s_ + cz * c_
        ss = s + self.off
        ref = r.clamp_max(0.5)
        q = lambda fs, fr: torch.stack([ss * fs, cy * ref * fr, cz * ref * fr], -1)
        lump = st.get("lump", 0.10)
        d = lump * r * noise(q(1.3, 5), sd + 1) + 0.5 * lump * r * noise(q(3.1, 11), sd + 2)
        lay = torch.full_like(s, BARE)
        th = torch.atan2(z, y)
        for ks, ka, kw in self.knots:
            w = (0.10 + 0.25 * r) * kw * 0.5
            da = torch.remainder(th - ka + math.pi, 2 * math.pi) - math.pi
            e = torch.sqrt(((s - ks) / (1.5 * w)) ** 2 + (da * r / w) ** 2)
            d = d + 0.16 * r * kw * torch.exp(-e * e) - 0.10 * r * kw * torch.exp(-(e * 2.8) ** 2) + 0.006 * torch.cos(e * 16) * torch.exp(-e * 1.4) * (r / 0.3)
        # bare wood: fine waves of the grain and long drying checks
        amp = min(1.0, self.rmax / 0.12)
        wood = 0.0035 * amp * noise(q(2.2, 42), sd + 3) + 0.0018 * amp * noise(q(4.0, 95), sd + 4)
        ck = st.get("crack", 1.0)
        if ck and self.rmax > 0.02:
            n1 = noise(q(0.55, 7.5), sd + 5).abs()
            on1 = smooth(0.0, 0.35, noise(q(0.8, 4) + 9, sd + 6))
            n2 = noise(q(0.9, 21), sd + 7).abs()
            on2 = smooth(-0.1, 0.3, noise(q(1.3, 7) + 4, sd + 8))
            wood = wood - ck * amp * (0.030 * smooth(0.075, 0.0, n1) * on1 + 0.010 * smooth(0.10, 0.0, n2) * on2)
        bare = wood
        rot = st.get("rot", 0.0)
        rm = torch.zeros_like(s)
        if rot > 0:
            # rotten heart: long slabs that broke away at different depths, cubical cracks across
            f1, f2, idv = voronoi(q(1.1, 17) + 0.25 * noise(q(3, 9), sd + 11)[:, None], sd + 12)
            f1b, f2b, idb = voronoi(q(3.4, 46), sd + 13)
            slab = 0.055 * (idv - 0.62) * smooth(0, 0.08, f2 - f1) - 0.020 * smooth(0.10, 0.0, f2 - f1) + 0.014 * (idb - 0.5) - 0.007 * smooth(0.12, 0, f2b - f1b)
            slab = slab * min(1.0, self.rmax / 0.25)
            rm = smooth(-0.07, 0.07, 0.62 * noise(q(0.45, 2.6) + 21, sd + 14) + 0.22 * noise(q(2.0, 9), sd + 15) - (0.55 - 1.1 * rot))
            bare = bare * (1 - rm) + (slab - 0.012) * rm
            lay = lay + (ROT - BARE) * rm
        bk = st.get("bark", 0.0)
        if bk > 0:
            f1, f2, idv = voronoi(q(5.5, 15) + 0.30 * noise(q(7, 18), sd + 21)[:, None], sd + 22)
            e = f2 - f1
            t = st.get("thick", 0.026) * min(1.0, self.rmax / 0.2)
            plate = t * (0.55 + 0.35 * idv + 0.35 * smooth(0.0, 0.30, e)) - t * 0.75 * smooth(0.13, 0.0, e)
            plate = plate + t * (0.20 * noise(q(9, 34), sd + 23) + 0.14 * noise(q(22, 80), sd + 24))
            # flakes: thin layers with sharp edges
            fl = noise(q(8, 22), sd + 25)
            plate = plate + t * 0.16 * torch.floor(fl * 3)
            bm = 0.62 * noise(q(0.5, 2.2) + 41, sd + 26) + 0.25 * noise(q(2.4, 8), sd + 27) + 0.10 * noise(q(8, 24), sd + 28) - (0.55 - 1.1 * bk)
            m = smooth(-0.015, 0.015, bm)
            bare = bare * (1 - m) + plate * m
            lay = lay * (1 - m) + BARK * m
        return d + bare, lay

    def sdf(self, p, full=False):
        s, y, z, r, rho = self.local(p)
        f = rho - r
        lay = torch.full_like(f, BARE)
        near = f.abs() < 0.05 + 0.30 * self.rmax
        # the inside matters only where the wood is broken open
        deep = torch.zeros_like(near)
        zone = self.splinter * 1.9 + 0.2
        if self.ends[0] != "round":
            deep |= s < zone
        if self.ends[1] != "round":
            deep |= s > self.L - zone
        if self.hollow:
            deep |= (s > self.hollow[0] - 0.5) & (s < self.hollow[1] + 0.5)
        near |= deep & (f < 0)
        i = torch.nonzero(near)[:, 0]
        if len(i):
            sub = [x[i] for x in (s, y, z, r, rho)]
            d, l = self.surface(*sub)
            g = sub[4] - sub[3] - d
            for e, side in enumerate(self.ends):
                if side == "round":
                    continue
                x = sub[0] if e else self.L - sub[0]                       # distance measured toward this end
                if side == "cut":
                    fe = x - self.L - 0.006 * noise(torch.stack([sub[1] * 9, sub[2] * 9, sub[0] * 0], -1), self.seed + 40)
                    l = torch.where(fe > g - 0.004, torch.full_like(l, BARE), l)
                    g = torch.maximum(g, fe)
                    continue
                c = self.cell
                wob = 0.35 * c * noise(torch.stack([sub[0] * 3.5, sub[1] * 12, sub[2] * 12], -1), self.seed + 41)
                yz = torch.stack([sub[1] + wob, sub[2] - wob, torch.zeros_like(wob)], -1)
                # sheets: splinters are wider along the growth ring than across it
                f1, f2, idv = voronoi(yz / c, self.seed + 42, dims=2)
                g1, g2, idb = voronoi(yz / (c * 0.42), self.seed + 43, dims=2)
                # the break runs obliquely through the trunk, single splinters stand out of it
                a0 = self.seed * 1.7 + e * 2.3
                slant = 0.5 + 0.5 * (math.cos(a0) * sub[1] + math.sin(a0) * sub[2]) / self.rmax
                ln = self.splinter * ((0.62 * slant + 0.42 * idv ** 1.5 + 0.16 * idb).clamp(0, 1.15))
                send = self.L - ln
                tip = 0.10 + 0.55 * ln
                k = ((sub[0] if e else self.L - sub[0]) - (send - tip)) / tip                  # 0 at the root of the taper, 1 at the tip
                gap = torch.maximum(k.clamp(0, 1.3) * c * 0.55 - (f2 - f1) * 0.5 * c, k.clamp(0, 1.3) * c * 0.22 - (g2 - g1) * 0.5 * c * 0.42)
                fe = torch.maximum((x - send) * 0.35, torch.where(k > 0, gap, torch.full_like(gap, -1.0)))
                fe = torch.where(k > -0.4, fe, torch.full_like(fe, -1.0))
                fresh = smooth(-0.5, 0.25, k)
                l = torch.maximum(l, BARE + (ROT - BARE) * fresh * self.style.get("fresh", 1.0) * smooth(-0.02, 0.0, fe - g + 0.012))
                g = torch.maximum(g, fe)
            if self.hollow:
                a, b, frac = self.hollow
                x = sub[0]
                depth = smooth(a - 0.35, a + 0.1, x) * smooth(b + 0.35, b - 0.1, x)
                q = torch.stack([x * 1.5, sub[1] * 14, sub[2] * 14], -1)
                v = voronoi(q * T([0.7, 1, 1]), self.seed + 50)
                hr = sub[3] * frac * depth + 0.05 * (v[2] - 0.5) + 0.02 * noise(q * 2, self.seed + 51)
                fh = hr - sub[4]
                l = torch.where((fh > g - 0.01) & (depth > 0.02), torch.full_like(l, ROT), l)
                g = torch.where(depth > 0.02, torch.maximum(g, fh), g)
            f[i] = g
            lay[i] = l
        return (f, lay) if full else f

    def straight(self, p, n):
        s, y, z, r, rho, t, S, U = self.local(p, True)
        return torch.stack([s + self.off, y, z], -1), torch.stack([(n * t).sum(-1), (n * S).sum(-1), (n * U).sum(-1)], -1)


class Piece:
    def __init__(self, limbs, blend=0.05, soil=None):
        self.limbs, self.k, self.soil = limbs, blend, soil

    def eval(self, p):
        """distance, layer, index of the leading limb"""
        F, Y, I = None, None, None
        for j, l in enumerate(self.limbs):
            inside = ((p > T(l.lo)) & (p < T(l.hi))).all(-1)
            f = torch.full((len(p),), 1.0, device=DEV)
            # outside the box: a safe lower bound
            f = torch.maximum(T(l.lo) - p, p - T(l.hi)).amax(-1).clamp_min(0) + max(0.06, 1.3 * self.k)
            y = torch.full_like(f, BARE)
            i = torch.nonzero(inside)[:, 0]
            if len(i):
                a, b = l.sdf(p[i], True)
                f[i], y[i] = a, b
            if F is None:
                F, Y, I = f, y, torch.zeros(len(p), dtype=torch.long, device=DEV)
            else:
                k = min(self.k, 0.6 * l.rmax)
                near = f < F
                h = (0.5 + 0.5 * (F - f) / k).clamp(0, 1)
                Y = Y * (1 - h) + y * h
                I = torch.where(near, torch.full_like(I, j), I)
                F = F * (1 - h) + f * h - k * h * (1 - h)
        if self.soil:
            c, e, sd = self.soil
            q = (p - T(c)) / T(e)
            g = (q.norm(dim=-1) - 1) * float(min(e)) - 0.10 * fbm(p * 3.5, 4, sd) - 0.03 * (voronoi(p * 14, sd + 1)[2] - 0.5)
            I = torch.where(g < F, torch.full_like(I, -1), I)
            F = torch.minimum(F, g)
        return F, Y, I

    def __call__(self, p):
        return self.eval(p)[0]


def tube(l, seed, around=None):
    """A twig as a displaced tube with a broken pointed tip."""
    step = max(0.012, l.rmax * 0.9)
    n = max(int(l.L / step), 5)
    C, R, s = resample(l.C, l.R, l.L / n)
    t, S, U = frames(C)
    k = around or int(np.clip(2 * math.pi * l.rmax / 0.007, 5, 22))
    a = np.linspace(0, 2 * math.pi, k + 1)
    m = len(C)
    rr = R.copy()
    rr[-1] *= 0.25
    P = C[:, None] + (S[:, None] * np.cos(a)[None, :, None] + U[:, None] * np.sin(a)[None, :, None]) * rr[:, None, None]
    P = T(P.reshape(-1, 3))
    sa = T(np.repeat(s, k + 1))
    ra = T(np.repeat(rr, k + 1))
    y, z = T(np.tile(np.cos(a), m)) * ra, T(np.tile(np.sin(a), m)) * ra
    d, lay = l.surface(sa, y, z, ra.clamp_min(0.004), ra)
    dirs = T((S[:, None] * np.cos(a)[None, :, None] + U[:, None] * np.sin(a)[None, :, None]).reshape(-1, 3))
    P = P + dirs * d.clamp(-0.3 * ra, 0.5 * ra)[:, None]
    # the first and last vertex of a ring are the same point
    P = P.reshape(m, k + 1, 3)
    P[:, -1] = P[:, 0]
    tip = P[-1].mean(0) + T(t[-1]) * float(R[-1]) * 1.6
    P = P.reshape(-1, 3)
    i, j = np.meshgrid(np.arange(m - 1), np.arange(k), indexing="ij")
    v = (i * (k + 1) + j).ravel()
    F = np.concatenate([np.stack([v, v + k + 1, v + k + 2], -1), np.stack([v, v + k + 2, v + 1], -1)])
    F = F[:, ::-1] if np.dot(np.cross(S[0], U[0]), t[0]) < 0 else F
    b = (m - 1) * (k + 1)
    ce = m * (k + 1)
    cap = np.stack([b + np.arange(k), np.full(k, ce), b + np.arange(k) + 1], -1)
    if np.dot(np.cross(S[0], U[0]), t[0]) < 0:
        cap = cap[:, ::-1]
    tri = torch.as_tensor(np.concatenate([F, cap]).copy(), device=DEV)
    P = torch.cat([P, tip[None]])
    # weld ring seams for the normals
    N = vertex_normals(P, tri)
    Nr = N[:-1].reshape(m, k + 1, 3)
    w = Nr[:, 0] + Nr[:, -1]
    Nr[:, 0] = Nr[:, -1] = w
    N = torch.cat([Nr.reshape(-1, 3), N[-1:]])
    N = N / N.norm(dim=-1, keepdim=True).clamp_min(1e-9)
    # outward check
    out = (N[:-1] * dirs).sum(-1).mean()
    if out < 0:
        tri = tri.flip(-1)
        N = -N
    sp = torch.cat([torch.stack([sa + l.off, y, z], -1), T([[l.L + l.off, 0, 0]])])
    fr = lambda M_: T(np.concatenate([np.repeat(M_, k + 1, 0), M_[-1:]]))
    sn = torch.stack([(N * fr(t)).sum(-1), (N * fr(S)).sum(-1), (N * fr(U)).sum(-1)], -1)
    return P, N, tri, sp, sn, torch.cat([lay, lay[-1:]])


def build(name, limbs, cell, tris, blend=0.05, thin=None, moss=0.0, moss_bias=0.0, sprigs=9300, sprig_size=0.024, moss_h=0.022, soil_h=0.08, sink=None,
          snow=True, soil=None, parts=1, seed=1, moss_side=(0, 0), moss_x=0.0):
    t0 = time.time()
    thin = 2.6 * float(np.min(cell)) if thin is None else thin
    big = [l for l in limbs if l.rmax >= thin]
    small = [l for l in limbs if l.rmax < thin]
    M = Mesh(["wood", "moss"] if moss > 0 and sprigs else ["wood"])
    capP, capT, off = [], [], 0
    if big:
        pc = Piece(big, blend, soil)
        lo = np.min([l.lo for l in big], 0)
        hi = np.max([l.hi for l in big], 0)
        if soil:
            lo, hi = np.minimum(lo, np.array(soil[0]) - np.array(soil[1]) * 1.3), np.maximum(hi, np.array(soil[0]) + np.array(soil[1]) * 1.3)
        fn = pc
        if sink is not None:
            lo[2] = max(lo[2], -sink - 0.03)
            fn = lambda p: torch.maximum(pc(p), -(p[:, 2] + sink))
        P, tri = surface_nets(fn, lo, hi, cell, margin=0.05)
        P, tri = largest_part(P, tri, parts)
        eps = float(np.min(cell)) * 0.4
        P, N = project(fn, P, eps, 1)
        raw = len(tri)
        if len(tri) > tris:
            P, tri = simplify(P, tri, tris)
            P, N = project(fn, P, eps, 1)
        N = vertex_normals(P, tri) * 0.5 + N * 0.5
        N = N / N.norm(dim=-1, keepdim=True).clamp_min(1e-6)
        ao = ao_sdf(fn, P, N, [0.005, 0.014, 0.035, 0.09])
        _, lay, lid = chunks(pc.eval, P)
        broad, _ = grad(fn, P, 0.05)
        broad = broad / broad.norm(dim=-1, keepdim=True).clamp_min(1e-6)
        m = torch.zeros(len(P), device=DEV)
        if moss > 0:
            up = broad[:, 2]
            v = 0.95 * up + 0.8 * fbm(P * 1.7 + 11, 3, seed + 60) + 0.35 * fbm(P * T([8, 8, 4]), 4, seed + 61) + moss_side[0] * broad[:, 0] + moss_side[1] * broad[:, 1] + moss_bias * P[:, 2] + moss_x * P[:, 0] - 1.3 * smooth(0.65, 0.95, lay)
            a = P[:, 2] > 0.03
            cut = torch.quantile(v[a][:2000000], 1 - moss)
            m = smooth(-0.17, 0.17, v - cut) * smooth(-0.02, 0.06, P[:, 2] + 0.02)
            cush = 0.55 + 0.45 * (1 - 2 * voronoi(P * 24, seed + 62)[0]) + 0.4 * fbm(P * 9, 2, seed + 63)
            P = P + broad * (moss_h * smooth(0.3, 0.85, m) * cush.clamp(0.1, 1.6))[:, None]
            N2 = vertex_normals(P, tri)
            k = smooth(0.2, 0.6, m)[:, None]
            N = N * (1 - k) + N2 * k
            N = N / N.norm(dim=-1, keepdim=True).clamp_min(1e-6)
        so = smooth(soil_h, -0.02, P[:, 2] + soil_h * 0.5 * noise(P * 6, seed + 64)) * smooth(0.8, 0.2, N[:, 2])
        so = torch.where(lid < 0, torch.ones_like(so), so)
        # every triangle uses the straight space of one limb: split the vertices along the joints
        lid = lid.clamp_min(0)
        ti = torch.minimum(torch.maximum(lid[tri[:, 0]], lid[tri[:, 1]]), torch.maximum(torch.minimum(lid[tri[:, 0]], lid[tri[:, 1]]), lid[tri[:, 2]]))
        key = tri * len(big) + ti[:, None]
        uk, inv = torch.unique(key, return_inverse=True)
        vi, li = uk // len(big), uk % len(big)
        P2, N2 = P[vi], N[vi]
        sp, sn = torch.zeros_like(P2), torch.zeros_like(P2)
        for j, l in enumerate(big):
            q = torch.nonzero(li == j)[:, 0]
            if len(q):
                sp[q], sn[q] = chunks(lambda x: l.straight(x[:, :3], x[:, 3:]), torch.cat([P2[q], N2[q]], -1))
        col = torch.stack([m, ao, lay, so], -1)[vi]
        M.add("wood", P2, N2, inv.reshape(-1, 3), sp=sp, sn=sn, col=col)
        if moss > 0 and sprigs:
            moss_sprigs(M, P, broad * 0.5 + N * 0.5, tri, m, seed=seed, density=sprigs, size=sprig_size, ao=(ao * 1.15).clamp(0.4, 1))
        capP.append(P)
        capT.append(tri)
        off += len(P)
        print(f"   field {raw} -> {len(tri)} tris", flush=True)
    for q, l in enumerate(small):
        P, N, tri, sp, sn, lay = tube(l, seed + q)
        so = smooth(soil_h * 0.5, -0.02, P[:, 2])
        M.add("wood", P, N, tri, sp=sp, sn=sn, col=torch.stack([torch.zeros_like(lay), torch.ones_like(lay), lay, so], -1))
        capP.append(P)
        capT.append(tri + off)
        off += len(P)
    r = M.save(OUT / f"{name}.dmesh")
    if snow:
        snow_cap(OUT / f"{name}_Snow.dmesh", torch.cat(capP), torch.cat(capT), thick=0.075, cell=0.016 if r["size"][0] < 5 else 0.022, seed=seed, min_up=0.35)
    print(f"   {time.time() - t0:.1f} s", flush=True)
    torch.cuda.empty_cache()
    return r


# ---------------------------------------------------------------- shapes
def wander(rng, p, d, L, bend=0.25, n=7, gravity=0.0, curl=None):
    """A bent path that starts at p in direction d."""
    d = np.asarray(d, float) / np.linalg.norm(d)
    P = [np.asarray(p, float)]
    c = rng.normal(size=3) * bend if curl is None else np.asarray(curl, float)
    for i in range(n):
        d = d + c / n + rng.normal(size=3) * bend / n * 0.9 + np.array([0, 0, gravity / n])
        d /= np.linalg.norm(d)
        P.append(P[-1] + d * L / n)
    return np.array(P)


def twigs(rng, parent, count, style, len_f=0.5, r_f=0.5, lo=0.25, hi=0.95, angle=(30, 65), depth=1, up=0.0, bend=0.5, minr=0.004, seed=0, plane=None):
    out = []
    for i in range(count):
        a = lo + (hi - lo) * (i + rng.random()) / count
        k = min(int(a * (len(parent.C) - 1)), len(parent.C) - 2)
        t, S, U = parent.t[k], parent.sd[k], parent.up[k]
        ph = rng.uniform(0, 2 * math.pi) if plane is None else plane + math.pi * (i % 2) + rng.normal() * 0.5
        an = math.radians(rng.uniform(*angle))
        d = t * math.cos(an) + (S * math.cos(ph) + U * math.sin(ph)) * math.sin(an) + [0, 0, up]
        L = parent.L * len_f * (1.15 - a) * rng.uniform(0.6, 1.3)
        r0 = max(parent.R[k] * r_f * rng.uniform(0.7, 1.1), minr)
        l = Limb(wander(rng, parent.C[k], d, L, bend, 6), np.linspace(r0, max(r0 * 0.35, minr * 0.6), 7), style, step=max(0.03, r0), seed=seed + i * 7 + int(a * 100))
        out.append(l)
        if depth > 1:
            out += twigs(rng, l, max(2, count // 2), style, len_f * 0.9, 0.6, 0.3, 0.95, angle, depth - 1, up, bend, minr, seed + 100 + i * 31, plane)
    return out


SILVER = dict(kind="silver", twist=0.5, crack=1.4, lump=0.10, fresh=0.45)


def log(seed, L, r0, r1, bark, rot, ends, splinter, bend=0.06, stubs=3, hollow=None, cell=0.05, sink=0.30):
    rng = np.random.default_rng(seed)
    st = dict(kind="bark", bark=bark, rot=rot, twist=0.12, crack=0.8, lump=0.10)
    x = np.linspace(-L / 2, L / 2, 9)
    R = np.linspace(r0, r1, 9) * (1 + rng.normal(size=9) * 0.03)
    C = np.stack([x, bend * L * 0.12 * np.sin(x / L * 4 + seed), R - sink * r0 * 2 * 0.6], -1)
    main = Limb(C, R, st, ends, splinter, cell, hollow=hollow, seed=seed, knots=int(L))
    limbs = [main]
    for i in range(stubs):
        k = int(rng.uniform(0.15, 0.85) * (len(main.C) - 1))
        a = rng.uniform(-0.2, math.pi + 0.2)
        d = main.sd[k] * math.cos(a) + main.up[k] * math.sin(a) + main.t[k] * rng.uniform(0.2, 0.9)
        Ls = rng.uniform(0.25, 0.7) * (r0 / 0.4) ** 0.5
        rs = rng.uniform(0.03, 0.055)
        limbs.append(Limb(wander(rng, main.C[k] + d * 0.02, d, Ls + main.R[k] * 0.8, 0.3, 6), np.linspace(rs * 1.5, rs * 0.7, 7), dict(SILVER, rot=0.1),
                          ("round", "broken"), 0.12, 0.018, seed=seed + 40 + i))
    return limbs


def bare_log(seed, L, r0, r1, stubs):
    """A stem without bark that lies flat, slightly bent, with the broken bases of its branches."""
    rng = np.random.default_rng(seed)
    x = np.linspace(-L / 2, L / 2, 11)
    C = np.stack([x, 0.10 * L * np.sin(x / L * 2.6 + seed) * 0.35, np.linspace(r0, r1, 11) * 0.62 + 0.05 * np.abs(np.sin(x * 1.3 + seed))], -1)
    main = Limb(C, np.linspace(r0, r1, 11) * (1 + rng.normal(size=11) * 0.05), dict(SILVER, rot=0.0), ("broken", "broken"), 0.35, 0.034, seed=seed, knots=int(L * 1.5))
    limbs = [main]
    for i in range(stubs):
        k = int((i + rng.uniform(0.2, 0.8)) / stubs * (len(main.C) - 2)) + 1
        a = rng.choice([rng.uniform(-0.1, 0.7), rng.uniform(1.0, 2.1), rng.uniform(2.4, math.pi + 0.1)])
        d = main.sd[k] * math.cos(a) + main.up[k] * math.sin(a) + main.t[k] * rng.uniform(0.3, 1.0)
        rs = rng.uniform(0.022, 0.045) * (r0 / 0.2)
        limbs.append(Limb(wander(rng, main.C[k], d, rng.choice([0.12, 0.2, 0.3, 0.75]) * rng.uniform(0.8, 1.2) + main.R[k], 0.45, 7), np.linspace(rs * 1.6, rs * 0.5, 8), dict(SILVER, rot=0.1), ("round", "broken"), 0.14, 0.014, seed=seed + 40 + i))
    return limbs


def snag_roots(seed=7, L=6.5):
    """References/rocks/driftwood_roots.png: root plate on the left, fork on the right."""
    rng = np.random.default_rng(seed)
    st = dict(SILVER, twist=0.55)
    x0 = -L * 0.43
    ax = lambda t: np.array([x0 + t * L * 0.72, 0.10 * math.sin(3 * t), 0.62 - 0.16 * t + 0.04 * math.sin(5 * t)])
    C = np.array([ax(t) for t in np.linspace(0, 1, 9)])
    C[:, 2] += np.linspace(0.28, 0, 9) ** 1.0
    R = np.array([0.33, 0.29, 0.255, 0.235, 0.215, 0.20, 0.185, 0.17, 0.155])
    main = Limb(C, R, st, seed=seed, knots=9)
    e = C[-1]
    limbs = [main,
             Limb(wander(rng, C[-2], [1, 0.10, 0.02], L * 0.36, 0.12), np.linspace(0.145, 0.075, 8), st, ("round", "broken"), 0.35, 0.026, seed=seed + 1, knots=2),
             Limb(wander(rng, C[-2] + [0.05, 0, 0], [1, -0.28, 0.42], L * 0.35, 0.2, curl=[0.25, 0, -0.05]), np.linspace(0.125, 0.06, 8), st, ("round", "broken"), 0.32, 0.024, seed=seed + 2, knots=2)]
    n = 13
    for i in range(n):
        a = 2 * math.pi * i / n + rng.normal() * 0.18
        ln = rng.uniform(0.85, 1.45) * (1.0 if math.sin(a) > -0.4 else 0.8)
        d = np.array([-0.35 + rng.normal() * 0.35, math.cos(a), math.sin(a)])
        curl = np.array([-1.0 * rng.random(), -math.cos(a) * 0.4, -math.sin(a) * 0.2]) + rng.normal(size=3) * 0.5
        r0 = rng.uniform(0.075, 0.125)
        pts = wander(rng, C[0] + [0.12, 0, 0] + d * 0.12, d, ln, 0.7, 8, curl=curl)
        pts[:, 2] = np.maximum(pts[:, 2], -0.05 + 0.02 * rng.random())
        l = Limb(pts, np.linspace(r0, r0 * 0.28, 9), dict(st, lump=0.2), ("round", "broken") if r0 > 0.09 else ("round", "round"), 0.14, 0.018, seed=seed + 20 + i)
        limbs.append(l)
        limbs += twigs(rng, l, int(rng.integers(3, 6)), dict(st, crack=0.5), 0.45, 0.55, 0.25, 0.92, (25, 65), 2 if i % 2 else 1, 0, 1.0, 0.006, seed + 200 + i * 9)
    for i in range(7):
        k = int(rng.uniform(0.25, 0.97) * (len(main.C) - 1))
        a = rng.uniform(-0.5, math.pi + 0.5)
        d = main.sd[k] * math.cos(a) + main.up[k] * math.sin(a) + main.t[k] * 0.4
        rs = rng.uniform(0.026, 0.042)
        limbs.append(Limb(wander(rng, main.C[k] + d * main.R[k] * 0.5, d + main.t[k] * rng.uniform(0.2, 1.0), main.R[k] * 0.5 + rng.uniform(0.05, 0.24), 0.5, 5), np.linspace(rs * 1.9, rs * 0.55, 6), dict(st, lump=0.3),
                          ("round", "broken"), 0.07, 0.012, seed=seed + 60 + i))
    return limbs


def snag_forked(seed=3, L=5.0, thick=0.17):
    """References/plants/snag.png: broken butt, two big limbs, fine silver twigs."""
    rng = np.random.default_rng(seed)
    st = dict(SILVER, twist=0.7)
    C = np.array([[L * 0.46, 0.0, 0.16], [L * 0.30, 0.03, 0.17], [L * 0.12, -0.05, 0.25], [-L * 0.08, 0.05, 0.37], [-L * 0.27, 0.0, 0.47], [-L * 0.42, 0.08, 0.60], [-L * 0.54, 0.02, 0.68]])
    R = np.array([1.0, 0.92, 0.74, 0.56, 0.42, 0.25, 0.10]) * thick
    main = Limb(C, R, st, ("broken", "round"), 0.45, 0.035, seed=seed, knots=6, step=0.08)
    a = Limb(wander(rng, main.C[int(len(main.C) * 0.40)], [-0.55, -0.35, 0.80], L * 0.40, 0.35, 8), np.linspace(thick * 0.52, thick * 0.10, 9), st, seed=seed + 1, knots=2, step=0.06)
    b = Limb(wander(rng, main.C[int(len(main.C) * 0.22)], [-0.75, 0.75, -0.02], L * 0.42, 0.25, 8), np.linspace(thick * 0.55, thick * 0.10, 9), st, seed=seed + 2, knots=2, step=0.06)
    b.C[:, 2] = np.maximum(b.C[:, 2], b.R * 0.6)
    b = Limb(b.C, b.R, st, seed=seed + 2, knots=2, step=0.06)
    limbs = [main, a, b]
    thin = dict(st, crack=0.6)
    for l, c in ((main, 6), (a, 5), (b, 5)):
        limbs += twigs(rng, l, c, thin, 0.30, 0.45, 0.45, 0.97, (28, 58), 2, 0.12, 0.7, 0.005, seed + 50 + c * 13)
    return limbs


def snag_antler(seed=5, L=3.5):
    """The branch at the water in Style/01: thick Y with short broken points."""
    rng = np.random.default_rng(seed)
    st = dict(SILVER, twist=0.9)
    C = np.array([[-L * 0.5, 0, 0.05], [-L * 0.32, 0.05, 0.14], [-L * 0.1, -0.04, 0.30], [L * 0.12, 0.03, 0.50], [L * 0.32, 0.0, 0.72], [L * 0.46, -0.05, 0.98]])
    main = Limb(C, np.array([0.115, 0.125, 0.115, 0.095, 0.070, 0.040]), st, ("broken", "broken"), 0.18, 0.024, seed=seed, knots=4, step=0.05)
    n = len(main.C)
    limbs = [main,
             Limb(wander(rng, main.C[int(n * 0.45)], [0.9, 0.55, -0.15], L * 0.38, 0.3, 7), np.linspace(0.080, 0.034, 8), st, ("round", "broken"), 0.14, 0.02, seed=seed + 1, step=0.05),
             Limb(wander(rng, main.C[int(n * 0.62)], [0.35, -0.7, 0.75], L * 0.24, 0.5, 6), np.linspace(0.058, 0.022, 7), st, ("round", "broken"), 0.10, 0.016, seed=seed + 2, step=0.05),
             Limb(wander(rng, main.C[int(n * 0.80)], [0.1, 0.6, 0.65], L * 0.15, 0.5, 6), np.linspace(0.040, 0.014, 7), st, seed=seed + 3, step=0.04)]
    limbs += twigs(rng, main, 5, st, 0.12, 0.35, 0.2, 0.95, (50, 85), 1, 0.2, 0.4, 0.008, seed + 30)
    limbs += twigs(rng, limbs[1], 4, st, 0.30, 0.45, 0.35, 0.95, (30, 60), 2, 0.1, 0.6, 0.005, seed + 60)
    return limbs


def dead_tree(seed, H, r0, bark, branches, top=0.6):
    rng = np.random.default_rng(seed)
    st = dict(kind="bark", bark=bark, rot=0.06, twist=0.25, crack=1.0, lump=0.05, fresh=0.6)
    z = np.linspace(-0.25, H, 12)
    lean = rng.normal(size=2) * 0.02 * H
    t = z / H
    C = np.stack([lean[0] * t ** 2 + 0.012 * H * np.sin(3 * t + seed), lean[1] * t ** 2 + 0.010 * H * np.sin(4 * t + 1), z], -1)
    R = r0 * (1 - 0.66 * t.clip(0) ** 0.9) * (1 + 0.55 * np.exp(-(z + 0.25) / 0.35))
    main = Limb(C, R, st, ("cut", "broken"), top, 0.05, seed=seed, knots=int(H), step=0.25)
    limbs = [main]
    for i in range(7):
        a = 2 * math.pi * i / 7 + rng.normal() * 0.2
        d = np.array([math.cos(a), math.sin(a), -0.35])
        limbs.append(Limb(wander(rng, [0.5 * r0 * d[0], 0.5 * r0 * d[1], 0.24], d, r0 * rng.uniform(1.7, 2.6), 0.25, 5), np.linspace(r0 * 0.42, r0 * 0.12, 6), st, seed=seed + 70 + i, step=0.08))
    tw = dict(SILVER, twist=0.3, crack=0.6)
    for i in range(branches):
        h = 0.20 + 0.76 * (i + rng.random()) / branches
        k = int(h * (len(main.C) - 1))
        a = i * 2.4 + rng.normal() * 0.5
        long = rng.random() < 0.55
        L = (0.16 * H * (1.1 - h * 0.75) if long else rng.uniform(0.15, 0.45)) * rng.uniform(0.6, 1.15)
        r = min(main.R[k] * 0.32, 0.010 + 0.022 * L)
        d = np.array([math.cos(a), math.sin(a), rng.uniform(-0.25, 0.25)])
        l = Limb(wander(rng, main.C[k], d, L + main.R[k], 0.35, 8, gravity=-0.5), np.linspace(r * 1.25, r * 0.25, 9), tw, seed=seed + 100 + i, step=max(0.05, r))
        limbs.append(l)
        if long:
            limbs += twigs(rng, l, int(3 + L * 2), tw, 0.38, 0.5, 0.25, 0.95, (35, 65), 2 if L > 1.3 else 1, -0.10, 0.6, 0.0045, seed + 300 + i * 17)
    return limbs


def stump(seed, H, r0, splinter, roots=9, rot=0.45, bark=0.55, spread=1.0):
    rng = np.random.default_rng(seed)
    st = dict(kind="bark", bark=bark, rot=rot, twist=0.1, crack=1.0, lump=0.10)
    z = np.linspace(-0.2, H, 7)
    C = np.stack([0.03 * np.sin(z * 3), 0.03 * np.cos(z * 2), z], -1)
    R = r0 * (0.80 + 0.45 * np.exp(-(z + 0.2) / 0.28))
    main = Limb(C, R, st, ("cut", "broken"), splinter, 0.055, hollow=(H * 0.45, H * 1.4, 0.55), seed=seed, step=0.10)
    limbs = [main]
    for i in range(roots):
        a = 2 * math.pi * i / roots + rng.normal() * 0.15
        L = rng.uniform(0.8, 1.5) * spread
        n = 9
        t = np.linspace(0, 1, n)
        x = r0 * 0.35 + t * L
        zz = 0.36 * H ** 0.5 * np.exp(-t * 3.6) - 0.05 - 0.05 * t
        w = rng.normal() * 0.35
        ang = a + w * t ** 1.5
        P = np.stack([x * np.cos(ang), x * np.sin(ang), zz + 0.02 * np.sin(t * 9 + i)], -1)
        limbs.append(Limb(P, r0 * (0.38 * (1 - t) ** 1.1 + 0.045), dict(st, bark=0.8, rot=0.1), seed=seed + 10 + i, step=0.07))
    return limbs


def root_plate(seed=13, Rr=1.25):
    rng = np.random.default_rng(seed)
    st = dict(kind="bark", bark=0.35, rot=0.1, twist=0.3, crack=0.8, lump=0.16)
    hub = np.array([0.0, 0.0, 0.95])
    trunk = Limb(np.array([hub + [-0.1, 0, 0], hub + [0.35, 0, 0], hub + [0.8, 0.03, -0.03], hub + [1.35, 0.02, -0.10]]), [0.46, 0.38, 0.32, 0.30], dict(st, bark=0.6, rot=0.4), ("round", "broken"), 0.5, 0.05, seed=seed)
    limbs = [trunk]
    n = 17
    for i in range(n):
        a = 2 * math.pi * i / n + rng.normal() * 0.12
        L = Rr * rng.uniform(0.75, 1.15)
        d = np.array([-0.22 + rng.normal() * 0.12, math.cos(a), math.sin(a)])
        r0 = rng.uniform(0.055, 0.115)
        p = wander(rng, hub + d * 0.15 + [-0.08, 0, 0], d, L, 0.55, 9, curl=[-0.9 * rng.random(), rng.normal() * 0.6, rng.normal() * 0.5])
        p[:, 2] = np.maximum(p[:, 2], -0.12)
        l = Limb(p, np.linspace(r0, r0 * 0.22, 10), st, seed=seed + 20 + i, step=0.06)
        limbs.append(l)
        limbs += twigs(rng, l, 4, dict(st, crack=0), 0.45, 0.5, 0.3, 0.97, (25, 70), 2, -0.05, 1.0, 0.005, seed + 100 + i * 23)
    return limbs, ((-0.10, 0.0, 0.92), (0.26, 0.98, 0.92), seed)


def branch(seed, L, r, twig, silver=0.5, arc=0.06):
    rng = np.random.default_rng(seed)
    st = dict(SILVER, twist=0.6) if rng.random() < silver else dict(kind="bark", bark=0.7, rot=0.0, twist=0.2, crack=0.5, lump=0.08, thick=0.010)
    x = np.linspace(-L / 2, L / 2, 8)
    C = np.stack([x, arc * L * np.sin(x / L * 3 + seed), r * 0.75 + arc * L * 0.35 * (1 - (2 * x / L) ** 2) + 0.02 * L * np.sin(x / L * 7)], -1)
    main = Limb(C, np.linspace(r, r * 0.35, 8), st, ("broken", "round") if r > 0.02 else ("round", "round"), 0.12, 0.016, seed=seed, step=max(0.02, r))
    limbs = [main]
    if twig:
        q = twigs(rng, main, twig, st, 0.36, 0.5, 0.2, 0.95, (28, 60), 2, 0.05, 0.6, 0.0028, seed + 10, plane=0.0)
        for l in q:
            c = l.C.copy()
            c[:, 2] = np.maximum(c[:, 2], l.R * 0.5)
            limbs.append(Limb(c, l.R, st, seed=l.seed, step=max(0.02, l.rmax)))
    return limbs


def bark_piece(name, seed, L, W):
    """A curled plate of fallen bark: outer side furrowed, inner side smooth."""
    r = W * 0.75
    st = dict(kind="bark", bark=2.0, rot=0, twist=0.1, crack=0, lump=0.05)
    l = Limb(np.array([[-L / 2, 0, -r * 0.62], [0, 0.01, -r * 0.60], [L / 2, 0, -r * 0.63]]), [r, r, r], st, ("cut", "cut"), seed=seed, step=0.05)
    def fn(p):
        s, y, z, rr, rho = l.local(p)
        d, _ = l.surface(s, y, z, rr, rho)
        a = torch.atan2(y, z) * r
        lim = W * 0.5 * (1 + 0.45 * noise(torch.stack([s * 7, a * 0, s * 0], -1) + (a.sign() * 5)[:, None], seed + 3) + 0.15 * noise(torch.stack([s * 31, a * 0, a.sign() * 3], -1), seed + 4))
        end = (s - l.L / 2).abs() - l.L * 0.5 * (0.92 + 0.13 * noise(torch.stack([a * 16, a * 0, (s - l.L / 2).sign() * 4], -1), seed + 5) + 0.05 * noise(torch.stack([a * 60, a * 0, (s - l.L / 2).sign() * 9], -1), seed + 6))
        inner = rr - 0.004 + 0.002 * noise(torch.stack([s * 5, y * 60, z * 60], -1), seed + 7)
        f = torch.maximum(rho - rr - d * 0.8, inner - rho)
        return torch.maximum(torch.maximum(f, (a.abs() - lim) * 0.8), end * 0.8)
    P, tri = surface_nets(fn, [-L / 2 - 0.05, -W * 0.8, -0.03], [L / 2 + 0.05, W * 0.8, r * 0.5 + 0.06], 0.0042, margin=0.02)
    P, tri = largest_part(P, tri)
    P, N = project(fn, P, 0.002, 1)
    P, tri = simplify(P, tri, 16000)
    N = vertex_normals(P, tri)
    s, y, z, rr, rho = l.local(P)
    lay = torch.where(rho < rr + 0.004, torch.full_like(s, 0.75), torch.zeros_like(s))
    M = Mesh(["wood"])
    ao = ao_sdf(fn, P, N, [0.004, 0.01, 0.025])
    M.add("wood", P, N, tri, sp=torch.stack([s, y, z], -1), sn=N, col=torch.stack([smooth(0.25, 0.7, fbm(P * 9, 3, seed)) * smooth(0.3, 0.8, N[:, 2]), ao, lay, smooth(0.02, -0.01, P[:, 2])], -1))
    return M.save(OUT / f"{name}.dmesh")


def catalogue():
    c = {}
    c["SM_Log_01"] = lambda n: build(n, log(101, 8.6, 0.44, 0.31, 0.62, 0.22, ("broken", "broken"), 0.75, stubs=5), (0.016, 0.0095, 0.0095), 230000, moss=0.30, sprigs=5100, sprig_size=0.032, moss_h=0.03, seed=101)
    c["SM_Log_02"] = lambda n: build(n, log(102, 5.5, 0.36, 0.30, 0.45, 0.50, ("broken", "broken"), 0.9, stubs=3), (0.013, 0.0075, 0.0075), 230000, moss=0.27, sprigs=6500, sprig_size=0.029, moss_h=0.028, seed=102)
    c["SM_Log_03"] = lambda n: build(n, log(103, 3.2, 0.31, 0.27, 0.12, 0.95, ("broken", "broken"), 0.7, stubs=1, hollow=(1.4, 5.0, 0.55), cell=0.042), (0.010, 0.0065, 0.0065), 200000, moss=0.28, sprigs=8500, sprig_size=0.026, seed=103)
    c["SM_Log_04"] = lambda n: build(n, log(104, 14.6, 0.56, 0.36, 0.50, 0.38, ("broken", "broken"), 0.9, bend=0.10, stubs=9), (0.022, 0.0125, 0.0125), 330000, moss=0.50, sprigs=2300, sprig_size=0.050, moss_h=0.042, seed=104)
    c["SM_Snag_01"] = lambda n: build(n, snag_roots(), (0.012, 0.0085, 0.0085), 250000, blend=0.07, moss=0.07, sprigs=7000, moss_h=0.012, moss_x=-0.45, sprig_size=0.023, seed=7, soil_h=0.05)
    c["SM_Snag_02"] = lambda n: build(n, snag_forked(), 0.0078, 150000, blend=0.05, seed=3, soil_h=0.03)
    c["SM_Snag_03"] = lambda n: build(n, snag_antler(), 0.0055, 130000, blend=0.04, seed=5, soil_h=0.03)
    # Fallen grey trunks of the open country (References/world/meadow_summer.png, aspen_summer.png): bare, twisted, with stubs
    c["SM_Drift_01"] = lambda n: build(n, bare_log(121, 6.4, 0.22, 0.12, 4), (0.010, 0.0066, 0.0066), 170000, blend=0.05, moss=0.05, sprigs=7000, moss_h=0.012, sprig_size=0.023, seed=121, soil_h=0.05)
    c["SM_Drift_02"] = lambda n: build(n, bare_log(122, 4.3, 0.165, 0.09, 3), (0.0085, 0.0058, 0.0058), 130000, blend=0.05, seed=122, soil_h=0.04)
    c["SM_DeadTree_01"] = lambda n: build(n, dead_tree(201, 17.0, 0.40, 0.42, 46, 1.3), (0.013, 0.013, 0.026), 260000, blend=0.10, thin=0.045, moss=0.05, moss_bias=-0.35, sprigs=5400, snow=False, seed=201)
    c["SM_DeadTree_02"] = lambda n: build(n, dead_tree(202, 9.0, 0.25, 0.10, 34, 0.9), (0.009, 0.009, 0.018), 200000, blend=0.07, thin=0.035, moss=0.05, moss_bias=-0.5, sprigs=6200, snow=False, seed=202)
    c["SM_Stump_01"] = lambda n: build(n, stump(301, 1.50, 0.42, 0.90), (0.009, 0.009, 0.013), 200000, blend=0.12, moss=0.36, moss_bias=-0.5, moss_side=(0.25, -0.35), sprigs=7800, sprig_size=0.027, sink=0.12, seed=301)
    c["SM_Stump_02"] = lambda n: build(n, stump(302, 0.80, 0.30, 0.45, 7, 0.6, 0.45, 0.7), (0.0075, 0.0075, 0.010), 140000, blend=0.10, moss=0.5, moss_side=(-0.3, 0.2), sprigs=9300, sprig_size=0.026, sink=0.10, seed=302)
    def rp(n):
        l, s = root_plate()
        return build(n, l, 0.011, 260000, blend=0.05, moss=0.08, sprigs=7000, sink=0.15, soil=s, seed=13, soil_h=0.1)
    c["SM_RootPlate_01"] = rp
    for i, (L, r, tw, sv) in enumerate([(2.6, 0.045, 7, 1.0), (2.0, 0.032, 6, 0.0), (1.5, 0.026, 5, 1.0), (1.1, 0.018, 4, 0.0), (0.7, 0.012, 2, 1.0), (0.45, 0.010, 1, 0.0)]):
        c[f"SM_Branch_0{i + 1}"] = lambda n, i=i, L=L, r=r, tw=tw, sv=sv: build(n, branch(400 + i * 3, L, r, tw, sv), 0.004, 40000, blend=0.012, thin=0.015, snow=i < 3, soil_h=0.012, seed=400 + i)
    for i, (L, W_) in enumerate([(0.62, 0.30), (0.42, 0.20), (0.26, 0.13)]):
        c[f"SM_Bark_0{i + 1}"] = lambda n, i=i, L=L, W_=W_: bark_piece(n, 500 + i, L, W_)
    return c


if __name__ == "__main__":
    want = [a for a in sys.argv[1:] if not a.startswith("-")]
    f = OUT / "wood.json"
    OUT.mkdir(parents=True, exist_ok=True)
    for k, fn in catalogue().items():
        if want and not any(w in k for w in want):
            continue
        r = fn(k)
        rep = json.loads(f.read_text()) if f.exists() else {}
        rep[k] = r
        f.write_text(json.dumps(rep, indent=1))
