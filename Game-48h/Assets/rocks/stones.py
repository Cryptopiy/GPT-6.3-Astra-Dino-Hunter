"""Flat stones, river cobbles, gravel, outcrops, cliff. python Assets/rocks/stones.py [name part ...]"""
import json
import math
import sys
import time

import numpy as np
import torch
from boulders import OUT, Boulder, build
from lib import (DEV, Mesh, T, _hash, ao_sdf, chunks, fbm, grad, largest_part, moss_sprigs, noise, project, simplify, smax, smooth, snow_cap,
                 surface_nets, vertex_normals, voronoi)


class Jointed:
    """Rock mass split by three joint sets into shifted, tilted, worn blocks. bulk(p) < 0 is the envelope; every block keeps or falls as a whole."""

    def __init__(self, seed, half, cells, rot, wear=0.05, gap=0.008, jitter=0.03, blocks=(), loss=0.05, power=3.0, back=0.35):
        self.seed, self.half, self.cells, self.wear, self.gap, self.jit, self.loss, self.pw, self.back = seed, half, T(cells), wear, gap, jitter, loss, power, back
        a, b, c = [math.radians(x) for x in rot]
        Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
        Rx = np.array([[1, 0, 0], [0, math.cos(c), -math.sin(c)], [0, math.sin(c), math.cos(c)]])
        self.M = T(Rz @ Ry @ Rx)
        self.blocks = blocks
        self.s = min(half)

    def bulk(self, p):
        h = self.half
        q = (p + T([h[0] * self.back, 0, 0])) / T([h[0] * (1 + self.back), h[1], h[2]])
        q = torch.stack([q[:, 0], q[:, 1], q[:, 2].clamp_min(0)], -1)
        r = (q.abs() ** self.pw).sum(-1) ** (1 / self.pw)
        n = 0.22 * fbm(p / self.s * 0.75 + 5, 3, self.seed + 1)
        return (r - 1 + n) * self.s

    def rnd(self, i, k):
        return (_hash(i[:, 0], i[:, 1], i[:, 2], self.seed + 100 + k) & 0xFFFF).float() / 65535 - 0.5

    def __call__(self, p):
        w = 0.06 * self.s * torch.stack([noise(p / self.s * 1.3, self.seed + 2), noise(p / self.s * 1.3 + 9, self.seed + 3), noise(p / self.s * 1.3 + 17, self.seed + 4)], -1)
        q = ((p + w) @ self.M) / self.cells
        f = torch.full((len(p),), 9.0, device=DEV)
        base = torch.floor(q).long()
        cs = self.cells
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for c in (-1, 0, 1):
                    i = base + torch.tensor([a, b, c], device=DEV)
                    # courses are shifted against each other like in real jointed granite
                    row = torch.stack([i[:, 2] * 0, i[:, 1], i[:, 2]], -1)
                    ctr = i.float() + 0.5 + torch.stack([0.9 * self.rnd(row, 1), 0.5 * self.rnd(torch.stack([i[:, 2] * 0 + 7, i[:, 2] * 0, i[:, 2]], -1), 2), torch.zeros_like(f)], -1)
                    keep = self.bulk((ctr * cs) @ self.M.T) + self.loss * self.s * self.rnd(i, 3) * 3 < 0
                    j = torch.nonzero(keep)[:, 0]
                    if not len(j):
                        continue
                    ij = i[j]
                    d = (q[j] - ctr[j]) * cs
                    tilt = [self.rnd(ij, 10 + k) * 0.07 for k in range(3)]
                    d = d + torch.stack([tilt[0] * d[:, 1] + tilt[1] * d[:, 2], -tilt[0] * d[:, 0] + tilt[2] * d[:, 2], -tilt[1] * d[:, 0] - tilt[2] * d[:, 1]], -1)
                    d = d - torch.stack([self.rnd(ij, 20 + k) for k in range(3)], -1) * self.jit * 2
                    hb = cs * 0.5 - self.gap
                    # corners cut by a random plane: blocks are not boxes
                    n = torch.stack([self.rnd(ij, 30 + k) for k in range(3)], -1)
                    n = n / n.norm(dim=-1, keepdim=True).clamp_min(1e-3)
                    e = d.abs() - hb
                    k = self.wear
                    box = k * 0.5 * torch.logsumexp(e / (k * 0.5), 1)
                    cut = (d * n).sum(-1) - (hb * n.abs()).sum(-1) * 0.62
                    f[j] = torch.minimum(f[j], smax(box, cut, k * 0.5))
        core = self.bulk(p) + 0.05 * self.s + 0.35 * float(cs.min()) * (0.5 + noise(p / self.s * 1.7, self.seed + 9))
        f = torch.minimum(f, core)
        s = self.s
        f = f - 0.010 * s ** 0.5 * fbm(p * 5, 3, self.seed + 5) - 0.0050 * fbm(p * 19, 3, self.seed + 6)
        # shallow conchoidal steps on the faces
        v = voronoi((p @ self.M) / (cs * 0.42) + 0.3 * noise(p * 3, self.seed + 7)[:, None], self.seed + 8)[2]
        f = f + 0.020 * s ** 0.5 * (v - 0.3)
        for b in self.blocks:
            f = torch.minimum(f, b[0]((p - T(b[1]))))
        return f


def jointed(name, J, cell, tris, moss, sprigs, sink, bounds, sprig_size=0.036, moss_h=0.035, snow=True, parts=8):
    t0 = time.time()
    lo, hi = bounds
    fn = lambda p: smax(J(p), -(p[:, 2] + sink), 0.02)
    P, tri = surface_nets(fn, lo, hi, cell, margin=0.05)
    P, tri = largest_part(P, tri, parts)
    P, N = project(fn, P, cell * 0.4, 1)
    raw = len(tri)
    P, tri = simplify(P, tri, tris)
    N = vertex_normals(P, tri)
    ao = ao_sdf(fn, P, N, [0.01, 0.03, 0.08, 0.2, 0.45])
    broad, _ = grad(fn, P, 0.09)
    broad = broad / broad.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    v = 1.25 * broad[:, 2] + 1.3 * fbm(P * 1.1 + 3, 3, J.seed + 60) + 1.0 * fbm(P * 5.5, 4, J.seed + 61) + 0.5 * (0.8 - ao)
    cut = torch.quantile(v[P[:, 2] > 0.05][:2000000], 1 - moss)
    m = smooth(-0.22, 0.22, v - cut) * smooth(0.05, 0.40, broad[:, 2] + 0.25 * (0.7 - ao)) * smooth(0, 0.06, P[:, 2] + 0.02)
    cush = 0.55 + 0.45 * (1 - 2 * voronoi(P * 16, J.seed + 62)[0]) + 0.4 * fbm(P * 6, 2, J.seed + 63)
    P = P + broad * (moss_h * smooth(0.3, 0.85, m) * cush.clamp(0.1, 1.6))[:, None]
    N = vertex_normals(P, tri)
    so = smooth(0.25, -0.02, P[:, 2] + 0.12 * noise(P * 4, J.seed + 64)) * smooth(0.8, 0.2, N[:, 2])
    M = Mesh(["rock", "moss"] if sprigs else ["rock"])
    M.add("rock", P, N, tri, col=torch.stack([m, ao, torch.zeros_like(m), so], -1))
    if sprigs:
        moss_sprigs(M, P, broad, tri, m, seed=J.seed, density=sprigs, size=sprig_size, ao=(ao * 1.2).clamp(0.35, 1))
    print(f"   field {raw}", flush=True)
    r = M.save(OUT / f"{name}.dmesh")
    if snow:
        snow_cap(OUT / f"{name}_Snow.dmesh", P, tri, thick=0.12, cell=0.03 if hi[1] - lo[1] < 5 else 0.045, seed=J.seed)
    print(f"   {time.time() - t0:.1f} s", flush=True)
    return r


def debris(seed, front, width, n, size):
    r = np.random.default_rng(seed)
    out = []
    for i in range(n):
        s = r.uniform(*size)
        b = Boulder(seed + 10 + i, (s, s * r.uniform(0.6, 0.9), s * r.uniform(0.6, 0.95)), 0.3, 9, 0.07, 0, 1)
        out.append((b, (front + r.uniform(-0.1, 0.35) * front + s * 0.4, r.uniform(-width, width), -0.02)))
    return out


def gravel(name, seed, radius, sizes, count):
    """A loose patch of pebbles; they rest on the ground and on each other only slightly."""
    rng = np.random.default_rng(seed)
    proto = []
    for k in range(9):
        b = Boulder(seed * 10 + k, tuple(np.array([1.0, rng.uniform(0.62, 0.9), rng.uniform(0.42, 0.75)])), 0.3, 12, 0.5, 0, 0, rough=0.5, lean=0.08, flank=1.0)
        b.zc = 0.0
        fn = b.base
        P, tri = surface_nets(fn, [-1.5] * 3, [1.5] * 3, 0.10)
        P, _ = project(fn, P, 0.03, 2)
        P, tri = simplify(P, tri, 240)
        P = P - 0.03 * fbm(P * 2.5, 2, k)[:, None] * P
        proto.append((P, vertex_normals(P, tri), tri))
    M = Mesh(["rock"])
    placed = []
    tries = 0
    while len(placed) < count and tries < count * 60:
        tries += 1
        s = sizes[0] * (sizes[1] / sizes[0]) ** (rng.random() ** 1.3)
        a, d = rng.uniform(0, 2 * math.pi), radius * math.sqrt(rng.random())
        if rng.random() < (d / radius) ** 4:
            continue
        x, y = d * math.cos(a), d * math.sin(a)
        if any((x - u) ** 2 + (y - v) ** 2 < (0.72 * (s + t)) ** 2 for u, v, t in placed):
            continue
        placed.append((x, y, s))
    for x, y, s in placed:
        P, N, tri = proto[int(rng.integers(len(proto)))]
        a, b, c = rng.uniform(0, 2 * math.pi), rng.normal() * 0.28, rng.normal() * 0.28
        Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        R = Rz @ np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]]) @ np.array([[1, 0, 0], [0, math.cos(c), -math.sin(c)], [0, math.sin(c), math.cos(c)]])
        R = T(R)
        q = (P @ R.T) * s
        q = q + T([x, y, s * 0.16])
        n = len(q)
        col = torch.zeros(n, 4, device=DEV)
        col[:, 1] = smooth(-0.2 * s, 0.5 * s, q[:, 2]) * 0.6 + 0.4
        col[:, 2] = rng.random() ** 2 * 0.8
        col[:, 3] = smooth(0.15 * s, -0.1 * s, q[:, 2])
        off = T(rng.uniform(0, 4, 3))
        M.add("rock", q, N @ R.T, tri, sp=q + off, sn=N @ R.T, col=col)
    return M.save(OUT / f"{name}.dmesh")


def cobble(seed, h):
    """Water worn: rounder than a boulder and rounded below too."""
    b = Boulder(seed, h, 0.55, 12, 0.55, 0, 0, rough=0.35, lean=0.08, flank=1.0)
    b.zc = 0.42 * h[2]
    return b


def catalogue():
    c = {}
    for i, (h, sd) in enumerate([((0.95, 0.62, 0.22), 71), ((0.62, 0.48, 0.16), 72), ((0.46, 0.36, 0.13), 73), ((0.31, 0.24, 0.085), 74)]):
        c[f"SM_FlatStone_0{i + 1}"] = lambda n, h=h, sd=sd, i=i: build(n, Boulder(sd, h, 0.35, 10, 0.14, 1, 1, lean=0.1), [0.0085, 0.0065, 0.005, 0.004][i], [90000, 60000, 45000, 30000][i],
                                                                     moss=[0.35, 0.2, 0.45, 0.15][i], sprigs=13000, sprig_size=0.020, moss_h=0.014, snow=i < 2, soil=0.07)
    for i, d in enumerate([0.05, 0.08, 0.11, 0.14, 0.18, 0.24, 0.32, 0.40]):
        r = np.random.default_rng(80 + i)
        h = (d / 2, d / 2 * r.uniform(0.68, 0.92), d / 2 * r.uniform(0.55, 0.85))
        c[f"SM_Cobble_0{i + 1}"] = lambda n, h=h, i=i, d=d: build(n, cobble(80 + i, h), d / 44, 9000 + 1500 * i, moss=0, sprigs=0,
                                                              snow=False, soil=d * 0.10)
    c["SM_Gravel_01"] = lambda n: gravel(n, 91, 0.60, (0.007, 0.032), 620)
    c["SM_Gravel_02"] = lambda n: gravel(n, 92, 0.60, (0.006, 0.019), 900)
    c["SM_Gravel_03"] = lambda n: gravel(n, 93, 0.65, (0.010, 0.060), 330)
    # Washed stones of the river, without moss
    for i, h in enumerate([(0.66, 0.50, 0.34), (0.43, 0.35, 0.22), (0.27, 0.21, 0.15)]):
        c[f"SM_RiverStone_0{i + 1}"] = lambda n, h=h, i=i: build(n, cobble(190 + i, h), [0.016, 0.011, 0.007][i], [36000, 26000, 16000][i], moss=0, sprigs=0, snow=i < 2, soil=0.05)
    # River bars: closed fields of washed cobbles of all sizes, 2.4 m wide
    c["SM_CobbleBed_01"] = lambda n: gravel(n, 95, 1.15, (0.022, 0.105), 300)
    c["SM_CobbleBed_02"] = lambda n: gravel(n, 96, 1.30, (0.035, 0.185), 130)
    c["SM_Outcrop_01"] = lambda n: jointed(n, Jointed(601, (0.95, 1.35, 1.25), (0.62, 0.72, 0.36), (14, 13, -9), 0.045, blocks=debris(601, 1.0, 1.1, 3, (0.16, 0.30))), 0.013, 170000, 0.32, 3600, 0.30,
                                         ((-1.75, -1.75, -0.33), (1.9, 1.75, 1.75)))
    c["SM_Outcrop_02"] = lambda n: jointed(n, Jointed(602, (1.4, 2.1, 1.95), (0.85, 0.98, 0.50), (-12, 16, 8), 0.055, blocks=debris(602, 1.5, 1.7, 5, (0.18, 0.42))), 0.018, 200000, 0.30, 2000, 0.40,
                                         ((-2.5, -2.7, -0.43), (2.8, 2.7, 2.6)), sprig_size=0.046)
    c["SM_Outcrop_03"] = lambda n: jointed(n, Jointed(603, (2.0, 3.1, 2.8), (1.15, 1.30, 0.66), (18, 14, -11), 0.065, blocks=debris(603, 2.1, 2.6, 7, (0.25, 0.60))), 0.025, 240000, 0.30, 1200, 0.50,
                                         ((-3.6, -4.0, -0.53), (3.9, 4.0, 3.7)), sprig_size=0.058)
    c["SM_Cliff_01"] = lambda n: jointed(n, Jointed(611, (2.2, 5.0, 6.4), (1.5, 1.7, 2.1), (8, -7, 5), 0.06, power=5.0, loss=0.06, blocks=debris(611, 2.4, 4.0, 7, (0.3, 0.8))), 0.036, 300000, 0.16, 300, 0.60,
                                       ((-3.9, -6.2, -0.63), (4.2, 6.2, 8.0)), sprig_size=0.11)
    return c


if __name__ == "__main__":
    want = [a for a in sys.argv[1:] if not a.startswith("-")]
    f = OUT / "stones.json"
    for k, fn in catalogue().items():
        if want and not any(w in k for w in want):
            continue
        r = fn(k)
        rep = json.loads(f.read_text()) if f.exists() else {}
        rep[k] = r
        f.write_text(json.dumps(rep, indent=1))
        torch.cuda.empty_cache()
