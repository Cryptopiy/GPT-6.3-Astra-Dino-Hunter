"""Glacial boulders, flat stones, cobbles, gravel. python Assets/rocks/boulders.py [name part ...] [--quick]"""
import json
import sys
import time

import numpy as np
import torch
from lib import (DEV, ROOT, Mesh, T, ao_sdf, chunks, compact, fbm, grad, largest_part, moss_sprigs, noise, project, ridged, simplify, smax, smin,
                 smooth, snow_cap, surface_nets, vertex_normals, voronoi)

OUT = ROOT / "Assets/build/rocks/mesh"


class Boulder:
    """Rounded polytope (glacier facets) + spalls + cracks + weathering. size: half axes in metres, sink: part below the ground."""

    def __init__(self, seed, size, sink=0.22, planes=16, round_=0.22, cracks=2, spalls=3, rough=1.0, lean=0.35, flank=0.30):
        r = np.random.default_rng(seed)
        self.seed, self.size, self.rough = seed, np.array(size, float), rough
        s = float(np.mean(size))
        self.s = s
        n = r.normal(size=(planes, 3))
        n[:, 2] *= 0.8
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        # a few broad faces: spread the directions so that no two are close
        for _ in range(40):
            d = n[:, None] - n[None]
            q = (d ** 2).sum(-1) + np.eye(planes)
            n += 0.02 * (d / q[..., None] ** 1.5).sum(1)
            n /= np.linalg.norm(n, axis=1, keepdims=True)
        self.n = T(n)
        self.off = T(0.80 + 0.22 * r.random(planes))
        self.k = round_
        self.flank = flank
        self.lean = lean * r.normal(size=2)
        self.ztop = size[2]
        self.sink = sink * size[2]
        self.zc = 0.10 * size[2]                          # widest a little above the ground
        self.spalls = []
        for _ in range(spalls):
            d = r.normal(size=3)
            d[2] = abs(d[2]) * 0.6 - 0.05
            d = T(d / np.linalg.norm(d))
            t = torch.linspace(0, 3 * s, 400, device=DEV)[:, None]
            hit = T([0, 0, self.zc]) + d * t[int((self.base(T([0, 0, self.zc]) + d * t) > 0).float().argmax())]
            rad, dep = r.uniform(0.35, 0.8) * s, r.uniform(0.035, 0.085) * s
            self.spalls.append((hit + d * (rad - dep), rad, T(r.normal(size=3) * 9)))
        self.cracks = []
        for i in range(cracks):
            a = r.uniform(0, np.pi)
            tilt = r.normal() * 0.45
            m = np.array([np.cos(a), np.sin(a), tilt])
            m /= np.linalg.norm(m)
            self.cracks.append((T(m), r.uniform(-0.45, 0.45) * s, r.uniform(0.006, 0.011) * (0.6 + 0.4 * s), r.uniform(0.004, 0.016) * s, int(r.integers(1 << 20))))

    def base(self, p):
        q = p - T([0, 0, self.zc])
        q = q + 0.10 * self.s * torch.stack([noise(p / self.s * 0.9 + 3, self.seed + 1), noise(p / self.s * 0.9 + 7, self.seed + 2), noise(p / self.s * 0.9 + 13, self.seed + 3)], -1)
        z = q[:, 2:3] / self.size[2]
        q = torch.cat([q[:, :2] - T(self.lean * self.s * 0.35) * z, q[:, 2:3]], -1)
        q = torch.cat([q[:, :2], torch.where(q[:, 2:3] < 0, q[:, 2:3] * self.flank, q[:, 2:3])], -1)     # flanks go straight into the ground
        u = q / T(self.size)
        d = u @ self.n.T - self.off
        k = self.k * 0.45
        f = k * torch.logsumexp(d / k, dim=1) - k * 0.6
        L = u.norm(dim=-1).clamp_min(1e-3)
        return f * q.norm(dim=-1).clamp_min(1e-3) / L       # distance scale along the ray

    def __call__(self, p):
        f = self.base(p)
        s, sd = self.s, self.seed
        # spalled scoops with one sharp rim
        for c, rad, o in self.spalls:                    # shells that broke away: cuts by big spheres
            f = smax(f, rad + 0.05 * s * noise(p / s * 2.6 + o, sd + 8) - (p - c).norm(dim=-1), 0.012 * s)
        # weathering at several scales
        f = f - self.rough * (0.022 * s * fbm(p / s * 3.1, 3, sd + 20) + 0.0045 * s ** 0.5 * fbm(p * 17, 3, sd + 30))
        pit = noise(p * 36, sd + 40)
        f = f + self.rough * 0.0022 * (pit - 0.25).clamp_min(0) * 2
        # cracks: warped planes, deep and dark, one side slightly higher
        for m, o, w, step, cs in self.cracks:
            g = (p - T([0, 0, self.zc])) @ m - o + 0.05 * s * fbm(p / s * 2.2, 3, cs) + 0.006 * noise(p * 26, cs + 1)
            on = smooth(-0.25, 0.10, noise(p / s * 1.1 + 5, cs + 2))
            f = f + step * on * smooth(-0.002, 0.002, g)
            wv = w * on * (0.55 + 0.45 * noise(p * 9, cs + 3))
            v = (wv - g.abs()).clamp_min(0)
            f = f + v * 5.0
        return f

    def moss(self, p, n):
        """0..1: tops, lee side, seams of the rock; ragged border with tongues running down."""
        s, sd = self.s, self.seed
        up = n[:, 2]
        h = p[:, 2] / self.ztop
        q = p * T([1, 1, 0.45])
        big = fbm(p / s * 1.25 + 31, 3, sd + 50)
        edge = fbm(q * 9.0 / max(s, 0.45) ** 0.4, 4, sd + 60)
        side = torch.tensor(np.cos(sd), dtype=torch.float32, device=DEV) * n[:, 0] + float(np.sin(sd)) * n[:, 1]
        v = 0.80 * up + 0.30 * side + 0.95 * big + 0.62 * edge + 0.20 * h
        return v


def build(name, b, cell, tris, moss=0.62, sprigs=11600, snow=True, soil=0.16, moss_h=0.022, sprig_size=0.020, info=None):
    t0 = time.time()
    ext = np.array(b.size) * 1.35 + 0.05
    lo = [-ext[0], -ext[1], -b.sink * 1.02]
    hi = [ext[0], ext[1], b.zc + b.size[2] * 1.4 + 0.05]
    fn = lambda p: smax(b(p), -(p[:, 2] + b.sink * 0.95), 0.02 * b.s)
    P, tri = surface_nets(fn, lo, hi, cell)
    P, tri = largest_part(P, tri)
    P, N = project(fn, P, cell * 0.5, 2)
    if len(tri) > tris:
        P, tri = simplify(P, tri, tris)
        P, N = project(fn, P, cell * 0.5, 1)
    N = vertex_normals(P, tri) * 0.4 + N * 0.6
    N = N / N.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    ao = ao_sdf(fn, P, N, [0.004, 0.012, 0.03, 0.08, 0.2 * b.s])
    smooth_n, _ = grad(b.base, P, 0.04 * b.s)
    smooth_n = smooth_n / smooth_n.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    col = torch.zeros(len(P), 4, device=DEV)
    m = torch.zeros(len(P), device=DEV)
    if moss > 0:
        v = b.moss(P, smooth_n)
        above = P[:, 2] > 0.02
        cut = torch.quantile(v[above][: 2000000], 1 - moss * 0.62)
        m = smooth(-0.20, 0.20, v - cut + 0.10 * (0.6 - ao)) * smooth(-0.02, 0.05, P[:, 2] + 0.03)
        cush = 0.55 + 0.45 * (1 - 2 * voronoi(P * 26, b.seed + 70)[0]) + 0.35 * fbm(P * 11, 2, b.seed + 71)
        P = P + smooth_n * (moss_h * smooth(0.30, 0.85, m) * cush.clamp(0.15, 1.5))[:, None]
        N2 = vertex_normals(P, tri)
        k = smooth(0.2, 0.6, m)[:, None]
        N = N * (1 - k) + N2 * k
        N = N / N.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    col[:, 0] = m
    col[:, 1] = ao
    col[:, 3] = smooth(soil, -0.02, P[:, 2] + soil * 0.45 * noise(P * 6, b.seed + 80)) * smooth(0.75, 0.3, N[:, 2])
    M = Mesh(["rock", "moss"] if sprigs and moss > 0 else ["rock"])
    M.add("rock", P, N, tri, col=col)
    if sprigs and moss > 0:
        moss_sprigs(M, P, smooth_n * 0.5 + N * 0.5, tri, m, seed=b.seed, density=sprigs, size=sprig_size, ao=(ao * 1.15).clamp(0.4, 1))
    r = M.save(OUT / f"{name}.dmesh", info)
    ab = P[P[:, 2] > 0]
    r["radius"] = round(float((ab[:, :2].abs().max(0).values).mean()), 2)
    if snow:
        snow_cap(OUT / f"{name}_Snow.dmesh", P, tri, thick=min(0.11, 0.05 + 0.05 * b.s), cell=0.012 + 0.006 * b.s, seed=b.seed)
    print(f"   {time.time() - t0:.1f} s", flush=True)
    return r


def catalogue():
    B = {}
    #            seed  half axes             cell   triangles
    B["SM_Boulder_01"] = (Boulder(11, (1.70, 1.30, 1.55), 0.25, 13, 0.17, 3, 4), 0.017, 170000, dict(moss=0.55, sprigs=6700, sprig_size=0.032, moss_h=0.032))
    B["SM_Boulder_02"] = (Boulder(29, (1.25, 0.92, 1.02), 0.25, 13, 0.20, 2, 4), 0.012, 150000, dict(moss=0.48, sprigs=9300, sprig_size=0.027, moss_h=0.028))
    B["SM_Boulder_03"] = (Boulder(37, (0.90, 0.68, 0.86), 0.25, 12, 0.17, 2, 3), 0.0085, 150000, dict(moss=0.52, sprigs=14000, sprig_size=0.024))
    B["SM_Boulder_04"] = (Boulder(41, (0.72, 0.60, 0.62), 0.28, 11, 0.20, 1, 3), 0.0075, 110000, dict(moss=0.40, sprigs=15500, sprig_size=0.022))
    B["SM_Boulder_05"] = (Boulder(59, (0.52, 0.42, 0.50), 0.28, 11, 0.20, 1, 2), 0.006, 80000, dict(moss=0.7, sprigs=17000, sprig_size=0.021))
    B["SM_Boulder_06"] = (Boulder(67, (0.34, 0.27, 0.31), 0.28, 10, 0.22, 0, 1), 0.0045, 50000, dict(moss=0.4, sprigs=13200, moss_h=0.016, sprig_size=0.017))
    return B


if __name__ == "__main__":
    want = [a for a in sys.argv[1:] if not a.startswith("-")]
    f = OUT / "boulders.json"
    OUT.mkdir(parents=True, exist_ok=True)
    rep = json.loads(f.read_text()) if f.exists() else {}
    for k, (b, cell, tris, kw) in catalogue().items():
        if want and not any(w in k for w in want):
            continue
        rep[k] = build(k, b, cell, tris, **kw)
        torch.cuda.empty_cache()
    f.write_text(json.dumps(rep, indent=1))
