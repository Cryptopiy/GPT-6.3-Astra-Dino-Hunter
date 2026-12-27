"""The hunting camp. python Assets/camp/gen.py [name part ...]
Meshes go to Assets/build/camp/mesh. Metres, X forward, Y LEFT (right-handed); export mirrors Y, so in Unreal +Y is right."""
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rocks"))
import numpy as np
import torch
from boulders import Boulder
from cloth import Cloth, grid_normals, height_collide, refine
from lib import (DEV, ROOT, Mesh, T, ao_sdf, chunks, fbm, frames, grad, largest_part, noise, project, resample, simplify, smax, smooth, surface_nets,
                 vertex_normals, voronoi)
from wood import SILVER, Limb, Piece, tube, wander

OUT = ROOT / "Assets/build/camp/mesh"
Z3 = np.zeros(3)


# ---------------------------------------------------------------- helpers
def rot(yaw=0, pitch=0, roll=0):
    a, b, c = [math.radians(v) for v in (yaw, pitch, roll)]
    return (np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
            @ np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
            @ np.array([[1, 0, 0], [0, math.cos(c), -math.sin(c)], [0, math.sin(c), math.cos(c)]]))


def along(d, up=(0, 0, 1)):
    """Rotation whose X axis points along d."""
    x = np.asarray(d, float) / np.linalg.norm(d)
    y = np.cross(up, x)
    if np.linalg.norm(y) < 1e-3:
        y = np.cross((1, 0, 0), x)
    y /= np.linalg.norm(y)
    return np.stack([x, y, np.cross(x, y)], 1)


def orient(P, N, tri):
    """Triangles face the same way as the normals."""
    g = torch.linalg.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]])
    bad = (g * (N[tri[:, 0]] + N[tri[:, 1]] + N[tri[:, 2]])).sum(-1) < 0
    tri = tri.clone()
    tri[bad] = tri[bad].flip(-1)
    return tri


def put(M, slot, part, R=np.eye(3), t=Z3, col=None, orient_=True):
    """part: dict(P, N, tri, uv or sp/sn, col)"""
    P, N, tri = part["P"], part["N"], part["tri"]
    if orient_:
        tri = orient(P, N, tri)
    Rt = T(R).T
    P2, N2 = P @ Rt + T(t), N @ Rt
    sp = part.get("sp")
    if sp is None:
        sp = torch.cat([part["uv"], torch.zeros(len(P), 1, device=DEV)], -1)
    c = part.get("col") if col is None else col
    if c is None:
        c = torch.zeros(len(P), 4, device=DEV)
        c[:, 1] = 1
    M.add(slot, P2, N2, tri, sp=sp, sn=part.get("sn", N), col=c)
    return P2, tri


def col4(n, r=0.0, g=1.0, b=0.0, a=0.0):
    f = lambda v: v if torch.is_tensor(v) else torch.full((n,), float(v), device=DEV)
    return torch.stack([f(r), f(g), f(b), f(a)], -1)


def grid_tri(n, m):
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij")
    v = (i * m + j).ravel()
    return np.concatenate([np.stack([v, v + m, v + m + 1], -1), np.stack([v, v + m + 1, v + 1], -1)])


def grid_part(X, UV, N=None, col=None):
    n, m = X.shape[:2]
    N = grid_normals(X) if N is None else N
    f = lambda a: T(a.reshape(-1, a.shape[-1]))
    return dict(P=f(X), N=f(N), tri=torch.as_tensor(grid_tri(n, m), device=DEV), uv=f(UV), col=None if col is None else f(col))


def lathe(prof, k=64, uvk=1.0, sharp=35):
    """prof: list of (radius, z). Corners sharper than `sharp` degrees get split normals."""
    p = np.asarray(prof, float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    seg = np.diff(p, axis=0)
    ang = np.arctan2(seg[:, 1], seg[:, 0])
    nr = np.stack([np.sin(ang), -np.cos(ang)], -1)                      # outward for a profile that goes up on the outside
    rows = []
    for i in range(len(p)):
        a = nr[max(i - 1, 0)]
        b = nr[min(i, len(nr) - 1)]
        d = math.degrees(math.acos(np.clip(a @ b, -1, 1)))
        if d > sharp and 0 < i < len(p) - 1:
            rows += [(p[i], a, s[i], True), (p[i], b, s[i], False)]
        else:
            n = a + b
            rows.append((p[i], n / max(np.linalg.norm(n), 1e-6), s[i], False))
    th = np.linspace(0, 2 * math.pi, k + 1)
    rm = p[:, 0].max()
    X = np.array([[[q[0] * math.cos(t), q[0] * math.sin(t), q[1]] for t in th] for q, _, _, _ in rows])
    N = np.array([[[n[0] * math.cos(t), n[0] * math.sin(t), n[1]] for t in th] for _, n, _, _ in rows])
    UV = np.array([[[t * rm * uvk, v] for t in th] for _, _, v, _ in rows])
    part = grid_part(X, UV, N)
    tri = part["tri"]
    skip = [i for i, r in enumerate(rows[:-1]) if r[3]]
    if skip:
        row = (tri.min(1).values // (k + 1))
        part["tri"] = tri[~torch.isin(row, torch.tensor(skip, device=DEV))]
    return part


def smooth_profile(pts, n=80):
    from scipy.interpolate import CubicSpline
    p = np.asarray(pts, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    return CubicSpline(d, p)(np.linspace(0, d[-1], n))


def pipe(C, r, k=12, step=None, strands=0, lay=0.0, uvs=1.0, caps=True, col=None, flat=1.0, resamp=True):
    """Round bar, wire or laid rope along a polyline."""
    r = np.broadcast_to(np.asarray(r, float), len(C))
    if resamp:
        C, r, s = resample(C, r, step or max(float(r.max()) * 0.8, 0.002))
    else:
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    t, S, U = frames(C)
    a = np.linspace(0, 2 * math.pi, k + 1)
    rr = np.repeat(r[:, None], k + 1, 1)
    ao = np.ones_like(rr)
    if strands:
        ph = np.abs(np.cos(0.5 * strands * (a[None] - s[:, None] * 2 * math.pi / lay)))
        rr = rr * (0.74 + 0.30 * ph ** 0.7)
        ao = 0.35 + 0.65 * ph ** 0.6
    if caps:
        rr[0], rr[-1] = rr[0] * 0.05, rr[-1] * 0.05
        C = np.concatenate([C[:1], C, C[-1:]])
        S, U = np.concatenate([S[:1], S, S[-1:]]), np.concatenate([U[:1], U, U[-1:]])
        rr = np.concatenate([rr[:1], np.repeat(r[:1, None], k + 1, 1) if not strands else rr[1:2], rr[1:-1], np.repeat(r[-1:, None], k + 1, 1) if not strands else rr[-2:-1], rr[-1:]])
        ao = np.concatenate([ao[:1], ao, ao[-1:]])
        s = np.r_[s[0], s, s[-1]]
    X = C[:, None] + rr[..., None] * (S[:, None] * np.cos(a)[None, :, None] + flat * U[:, None] * np.sin(a)[None, :, None])
    N = grid_normals(np.concatenate([X[:, -2:-1], X[:, :], X[:, 1:2]], 1))[:, 1:-1]
    o = X - C[:, None]
    if (N * o).sum() < 0:
        N = -N
    UV = np.stack([np.repeat(s[:, None], k + 1, 1) * uvs, np.repeat((a * float(r.max()))[None], len(C), 0) * uvs], -1)
    c = np.stack([np.zeros_like(ao), ao, np.zeros_like(ao), np.zeros_like(ao)], -1)
    return grid_part(X, UV, N, c)


def sheet(X, UV, th, col=None, rim=4):
    """A grid surface with thickness and a rounded rim. The surface is the middle layer."""
    N = grid_normals(X)
    n, m = X.shape[:2]
    c = np.zeros((n, m, 4)) + [0, 1, 0, 0] if col is None else col
    parts = [grid_part(X + N * th / 2, UV, N, c), grid_part(X - N * th / 2, UV, -N, c)]
    # border loop
    I = np.r_[np.zeros(m - 1, int), np.arange(n - 1), np.full(m - 1, n - 1), np.arange(n - 1, 0, -1), 0]
    J = np.r_[np.arange(m - 1), np.full(n - 1, m - 1), np.arange(m - 1, 0, -1), np.zeros(n - 1, int), 0]
    B, Nb, Ub, Cb = X[I, J], N[I, J], UV[I, J], c[I, J]
    d = np.roll(B[:-1], -1, 0) - np.roll(B[:-1], 1, 0)
    d = np.concatenate([d, d[:1]])
    d /= np.maximum(np.linalg.norm(d, axis=-1, keepdims=True), 1e-9)
    o = np.cross(d, Nb)
    ctr = X.reshape(-1, 3).mean(0)
    if ((B - ctr) * o).sum() < 0:
        o = -o
    a = np.linspace(-math.pi / 2, math.pi / 2, rim + 1)
    R = B[:, None] + th / 2 * (o[:, None] * np.cos(a)[None, :, None] + Nb[:, None] * np.sin(a)[None, :, None])
    Nr = o[:, None] * np.cos(a)[None, :, None] + Nb[:, None] * np.sin(a)[None, :, None]
    Ur = np.repeat(Ub[:, None], rim + 1, 1) + (a * th / 2)[None, :, None]
    Cr = np.repeat(Cb[:, None], rim + 1, 1).copy()
    Cr[..., 0] = np.maximum(Cr[..., 0], 0.8)
    parts.append(grid_part(R, Ur, Nr, Cr))
    return parts


def putall(M, slot, parts, R=np.eye(3), t=Z3):
    for p in parts:
        put(M, slot, p, R, t)


def limb_mesh(limb, cell, tris, clip=None, layer=None):
    """A single limb as a mesh with straight space data."""
    pc = Piece([limb], 0.02)
    fn = pc if clip is None else (lambda p: torch.maximum(pc(p), clip(p)))
    P, tri = surface_nets(fn, limb.lo, limb.hi, cell, margin=0.02)
    P, tri = largest_part(P, tri)
    eps = float(np.min(cell)) * 0.4
    P, N = project(fn, P, eps, 1)
    P, tri = simplify(P, tri, tris)
    P, N = project(fn, P, eps, 1)
    N = vertex_normals(P, tri) * 0.6 + N * 0.4
    N = N / N.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    _, lay, _ = chunks(pc.eval, P)
    if clip is not None:
        lay = torch.where(clip(P) > -0.0025, torch.full_like(lay, 0.5), lay)
    sp, sn = chunks(lambda x: limb.straight(x[:, :3], x[:, 3:]), torch.cat([P, N], -1))
    ao = ao_sdf(fn, P, N, [0.004, 0.012, 0.03])
    return dict(P=P, N=N, tri=tri, sp=sp, sn=sn, col=torch.stack([torch.zeros_like(ao), ao, lay, torch.zeros_like(ao)], -1)), limb


def split_ends(M, part, limb, R, t, slot="wood", endslot="end", r=None):
    """Sawn ends use the picture of a round cut (planar UV), the rest the wood material."""
    tri = part["tri"]
    s = part["sp"][:, 0] - limb.off
    fx = part["sn"][:, 0].abs()
    face = (fx[tri].mean(1) > 0.72) & (((s[tri].mean(1)) < 0.02) | (s[tri].mean(1) > limb.L - 0.02))
    a = dict(part, tri=tri[~face])
    put(M, slot, a, R, t)
    r = r or limb.rmax * 1.04
    b = dict(part, tri=tri[face], uv=part["sp"][:, 1:3] / (2 * r) + 0.5)
    b.pop("sp"), b.pop("sn")
    c = part["col"].clone()
    c[:, 2] = 0
    b["col"] = c
    put(M, endslot, b, R, t)


def board(L, W, H, seed, cell=(0.011, 0.0034, 0.0034), tris=24000, bow=0.0, crack=1.0, wear=0.009, rough=1.0):
    """Old hand hewn plank, grain along X."""
    h = T([L / 2, W / 2, H / 2])
    o = seed * 3.71
    def fn(p):
        q = p.clone()
        q[:, 2] = q[:, 2] - bow * (4 * p[:, 0] ** 2 / L ** 2 - 0.33) - 0.004 * noise(torch.stack([p[:, 0] * 1.6, p[:, 1] * 0 + o, p[:, 0] * 0], -1), 1)
        q[:, 1] = q[:, 1] - 0.006 * noise(torch.stack([p[:, 0] * 1.3, p[:, 0] * 0 + o, p[:, 0] * 0 + 3], -1), 2)
        n = lambda fx, fr, s: noise(torch.stack([(p[:, 0] + o) * fx, p[:, 1] * fr, p[:, 2] * fr], -1), s)
        rr = (wear * (1 + 0.8 * n(4, 9, 3))).clamp(0.002, 0.5 * H)
        e = q.abs() - h + rr[:, None]
        f = e.clamp_min(0).norm(dim=-1) + e.amax(-1).clamp_max(0) - rr
        f = f + rough * (0.0016 * n(1.3, 75, 4) + 0.0009 * n(2.5, 170, 5) + 0.0022 * n(5, 14, 6))
        # knocks at the edges and corners
        edge = (q.abs() / h)
        near = torch.sort(edge, dim=-1).values[:, 1]
        f = f + 0.007 * smooth(0.90, 1.02, near) * (n(9, 24, 7) - 0.05).clamp_min(0) * 2
        c1 = n(0.8, 8.5, 8).abs()
        m1 = smooth(0.02, 0.3, n(1.0, 5, 9))
        endw = smooth(L / 2 - 0.28, L / 2, p[:, 0].abs())
        c2 = n(1.4, 24, 10).abs()
        m2 = smooth(0.05, 0.35, n(1.6, 8, 11) + 0.25 * endw)
        f = f + crack * (0.016 * smooth(0.045, 0.0, c1) * torch.maximum(m1, 0.6 * endw) + 0.006 * smooth(0.10, 0.0, c2) * m2)
        return f
    e = np.array([L, W, H]) / 2 + 0.02 + abs(bow)
    P, tri = surface_nets(fn, -e, e, cell, margin=0.012)
    P, tri = largest_part(P, tri)
    P, N = project(fn, P, 0.0015, 1)
    P, tri = simplify(P, tri, tris)
    P, N = project(fn, P, 0.0015, 1)
    N = vertex_normals(P, tri) * 0.6 + N * 0.4
    N = N / N.norm(dim=-1, keepdim=True)
    ao = ao_sdf(fn, P, N, [0.003, 0.008, 0.02])
    sp = P + T([o, o * 0.37, 0])
    return dict(P=P, N=N, tri=tri, sp=sp, sn=N, col=col4(len(P), 0, ao, 0.5, 0))


def nail(M, p, n, r=0.0085, slot="steel"):
    q = lathe([(r, -0.002), (r, 0.0006), (r * 0.85, 0.0024), (r * 0.45, 0.0036), (0.0002, 0.0040)], 14)
    put(M, slot, q, along(n) @ rot(0, 90, 0), p, col=col4(len(q["P"]), 0.2, 0.9, 0.45))


# ---------------------------------------------------------------- pieces
def table(name):
    M = Mesh(["wood", "steel"])
    H, L = 0.76, 2.0
    top = 0.060
    w = [0.222, 0.236, 0.214, 0.228]
    y = -0.455
    rng = np.random.default_rng(4)
    for i, wi in enumerate(w):
        dl = rng.uniform(-0.03, 0.03)
        b = board(L + dl, wi, top + rng.uniform(-0.003, 0.003), 11 + i, tris=42000, bow=rng.uniform(-0.004, 0.004))
        b["col"][:, 0] = smooth(0.60, 0.95, fbm(b["P"] * T([2.5, 14, 14]) + i * 7, 3, 5) + 0.5 * (b["P"][:, 1].abs() / (wi / 2)) ** 6) * 0.62      # a little moss in the joints
        yc = y + wi / 2
        put(M, "wood", b, rot(rng.normal() * 0.25, 0, rng.normal() * 0.5), [rng.uniform(-0.012, 0.012), yc, H - top / 2])
        for sx in (-1, 1):
            for dy in (-0.28, 0.30):
                nail(M, [sx * 0.72 + rng.normal() * 0.008, yc + dy * wi + rng.normal() * 0.006, H + 0.0004], [0, 0, 1], 0.0085)
        y += wi + 0.0075
    for k, sx in enumerate((-1, 1)):
        put(M, "wood", board(0.80, 0.09, 0.07, 30 + k, tris=14000), rot(90, 0, 0), [sx * 0.72, 0, H - top - 0.036])
        for sy in (-1, 1):
            p1 = np.array([sx * 0.735, sy * 0.30, H - top - 0.004])
            p0 = np.array([sx * 0.84, sy * 0.415, -0.05])
            b = board(np.linalg.norm(p1 - p0), 0.095, 0.09, 40 + 2 * k + (sy > 0), tris=20000, wear=0.007)
            wpos = b["P"] @ T(along(p1 - p0)).T + T((p0 + p1) / 2)
            b["col"][:, 3] = smooth(0.13, -0.02, wpos[:, 2] + 0.05 * noise(wpos * 12, 3))
            b["col"][:, 0] = smooth(0.35, 0.0, wpos[:, 2] + 0.10 * noise(wpos * 9, 4)) * 0.45
            put(M, "wood", b, along(p1 - p0), (p0 + p1) / 2)
        put(M, "wood", board(0.74, 0.075, 0.05, 50 + k, tris=11000), rot(90, 0, 0), [sx * 0.79, 0, 0.26])
        for sy in (-1, 1):
            nail(M, [sx * 0.79 + sx * 0.052, sy * 0.36, 0.26], [sx, 0, 0.1], 0.009)
    put(M, "wood", board(1.60, 0.085, 0.05, 60, tris=16000), np.eye(3), [0, 0, 0.30])
    return M.save(OUT / f"{name}.dmesh")


def mug(name):
    M = Mesh(["steel"])
    r, h = 0.0415, 0.084
    out = [(0.0001, 0.0022), (r * 0.80, 0.0022), (r * 0.86, 0.0002), (r * 0.94, 0.0006), (r * 0.985, 0.0035), (r * 1.0, 0.007), (r * 1.0, 0.03), (r * 1.004, 0.055), (r * 1.01, h - 0.006),
           (r * 1.02, h - 0.003), (r * 1.055, h - 0.0025), (r * 1.075, h - 0.0005), (r * 1.07, h + 0.0018), (r * 1.035, h + 0.0028), (r * 1.0, h + 0.0015), (r * 0.985, h - 0.002)]
    dent = lambda P: 0.0011 * noise(P * 26, 3) + 0.0005 * noise(P * 70, 4)
    p = lathe(np.concatenate([out[:3], smooth_profile(out[2:9], 26)[1:-1], smooth_profile(out[8:], 18)]), 128)
    q = p["P"]
    c = col4(len(q), smooth(h - 0.006, h, q[:, 2]) * 0.6 + smooth(0.008, 0.002, q[:, 2]) * 0.4, 1, smooth(0.35, 0.75, fbm(q * 28, 3, 6) + smooth(0.02, 0, q[:, 2]) * 0.4) * 0.5)
    rad = torch.cat([q[:, :2] / q[:, :2].norm(dim=-1, keepdim=True).clamp_min(1e-5), torch.zeros(len(q), 1, device=DEV)], -1)
    p["P"] = q + rad * (dent(q) * smooth(0.002, 0.012, q[:, 2]) * smooth(h, h - 0.012, q[:, 2]))[:, None]
    put(M, "steel", p, col=c)
    inn = lathe(np.array([(r * 0.985, h - 0.002), (r * 0.965, h - 0.010), (r * 0.965, 0.010), (r * 0.93, 0.0045), (r * 0.85, 0.0034), (0.0001, 0.0034)]), 96)
    inn["N"] = -inn["N"] if (inn["N"][: 97 * 2] * inn["P"][: 97 * 2] * T([1, 1, 0])).sum() > 0 else inn["N"]
    z = inn["P"][:, 2]
    put(M, "steel", inn, col=col4(len(z), 0, 0.35 + 0.65 * smooth(0.0, h, z), 0.65 * smooth(h * 0.75, h * 0.2, z) + 0.2))
    # handle: a bent strap with folded edges
    path = np.array([[r * 0.99, 0, h * 0.86], [r + 0.012, 0, h * 0.885], [r + 0.026, 0, h * 0.80], [r + 0.031, 0, h * 0.60], [r + 0.027, 0, h * 0.38], [r + 0.014, 0, h * 0.22], [r * 1.0, 0, h * 0.17], [r * 1.0, 0, h * 0.10]])
    C, _, s = resample(path, np.ones(len(path)), 0.0014)
    t, S, U = frames(C)
    v = np.linspace(-1, 1, 11)
    wd = 0.0062 * (1 + 0.35 * np.exp(-s / 0.012) + 0.35 * np.exp(-(s[-1] - s) / 0.012))
    nr = np.cross(t, [0, 1.0, 0])
    X = C[:, None] + np.array([0, 1.0, 0]) * (v[None, :, None] * wd[:, None, None]) + nr[:, None] * (0.0016 * (v ** 2))[None, :, None]
    UV = np.stack([np.repeat(s[:, None], 11, 1), v[None] * wd[:, None]], -1)
    ps = sheet(X, UV, 0.0016)
    putall(M, "steel", ps)
    for z_ in (h * 0.865, h * 0.135):
        nail(M, [r * 1.0 + 0.0012, 0, z_], [1, 0, 0], 0.0028)
    return M.save(OUT / f"{name}.dmesh")


def lantern(name):
    M = Mesh(["steel"])
    k = 0.155 / 233
    Y = lambda y: (508 - y) * k
    pr = lambda L: np.array([(r * k, Y(y)) for r, y in L])
    def ring(L, n=None, seg=112, **kw):
        q = pr(L)
        q = smooth_profile(q, n) if n else q
        p = lathe(q, seg)
        P = p["P"]
        rust = smooth(0.15, 0.7, fbm(P * 20, 4, 8) + 0.5 * smooth(0.05, 0.0, P[:, 2]))
        c = col4(len(P), 0.0, kw.get("ao", 1.0), rust * 0.35 + kw.get("dark", 0.0))
        rad = torch.cat([P[:, :2] / P[:, :2].norm(dim=-1, keepdim=True).clamp_min(1e-5), torch.zeros(len(P), 1, device=DEV)], -1)
        p["P"] = P + rad * (0.0005 * noise(P * 40, 5))[:, None]
        put(M, "steel", p, col=c)
    ring([(1, 506), (100, 506), (112, 508), (117, 504), (116, 498), (111, 494), (110, 488), (112, 484), (109, 479)])
    ring([(109, 479), (107, 474), (106, 462), (104, 453)], 12)
    ring([(104, 453), (101, 448), (92, 440), (76, 430), (62, 423), (50, 418), (46, 416)], 26)
    ring([(46, 417), (46, 392), (50, 390), (50, 388)])
    ring([(50, 389), (68, 388), (73, 386), (73, 382), (69, 380), (62, 380), (58, 376), (50, 375), (24, 374)])
    ring([(24, 375), (24, 364), (20, 356), (12, 350), (8, 349), (8, 342), (5, 341), (0.2, 341)])              # burner dome and wick tube
    ring([(60, 238), (58, 236), (55, 234), (55, 206), (60, 203)])
    ring([(60, 203), (66, 197), (66, 192), (60, 188), (57, 185), (56, 168)], 26)
    ring([(56, 168), (58, 165), (58, 161), (54, 158), (53, 140), (55, 137), (55, 132), (49, 129), (47, 128)])
    ring([(44, 129), (44, 116)], dark=0.9)
    ring([(47, 117), (58, 118), (60, 115), (58, 111), (48, 104), (30, 98), (14, 95), (5, 93), (0.2, 93)], 40)
    hole = lathe([(0.0032, 0), (0.0002, 0.0004)], 10)
    for y, r, n, s in ((220, 55.4, 14, 1.0), (404, 46.4, 14, 0.9), (123, 45, 20, 1.15)):
        for i in range(n):
            a = 2 * math.pi * i / n
            d = np.array([math.cos(a), math.sin(a), 0])
            q = dict(hole, P=hole["P"] * s)
            put(M, "steel", q, along(d) @ rot(0, 90, 0), d * r * k + [0, 0, Y(y)], col=col4(len(q["P"]), 0, 0.05, 1.0))
    # side air tubes in the plane x = 0
    for s in (-1, 1):
        L = [(50, 172), (72, 166), (92, 164), (104, 172), (110, 192), (113, 240), (117, 320), (121, 385), (119, 408), (106, 426), (84, 436), (62, 434)]
        C = np.array([[0, s * x * k, Y(y)] for x, y in L])
        p = pipe(C, 0.0088, 24, 0.003, caps=False)
        P = p["P"]
        put(M, "steel", p, col=col4(len(P), 0, 1, 0.4 * smooth(0.1, 0.6, fbm(P * 22, 3, 9) + smooth(0.10, 0.05, P[:, 2]) * 0.4)))
        for xy, sc in ((L[1], 1.18), (L[-2], 1.18)):
            c = np.array([0, s * xy[0] * k, Y(xy[1])])
            put(M, "steel", pipe([c - [0, 0.003, 0], c, c + [0, 0.003, 0]], 0.0088 * sc, 24, 0.0015))
        # ear and swinging handle
        e = np.array([0, s * 97 * k, Y(155)])
        th = np.linspace(0, 2 * math.pi, 20)
        put(M, "steel", pipe(np.stack([e[0] + 0 * th, e[1] + 0.0055 * np.cos(th), e[2] + 0.0055 * np.sin(th)], -1), 0.0014, 8, 0.0012, caps=False))
    H = [(-97, 157), (-99, 140), (-90, 105), (-84, 72), (-66, 56), (-35, 50), (-16, 43), (0, 29), (16, 43), (35, 50), (66, 56), (84, 72), (90, 105), (99, 140), (97, 157)]
    put(M, "steel", pipe(np.array([[0.004 * math.sin(i), x * k, Y(y)] for i, (x, y) in enumerate(H)]), 0.0016, 10, 0.0018), col=None)
    th = np.linspace(0, 2 * math.pi, 40)
    put(M, "steel", pipe(np.stack([0 * th, 0.0125 * np.sin(th), Y(78) + 0.0125 * np.cos(th)], -1), 0.0013, 8, 0.0014, caps=False))
    # crossed guard wires, front and back
    gl = np.array(GLOBE)
    for f in (0, math.pi):
        for s in (-1, 1):
            a = np.linspace(-82, 82, 40)
            y = 283 + (a + 82) / 164 * 78
            r = np.interp(y, gl[:, 1], gl[:, 0]) + 5
            an = np.radians(a * s) + f
            put(M, "steel", pipe(np.stack([np.cos(an) * r * k, np.sin(an) * r * k, Y(y)], -1), 0.0011, 8, 0.0016))
    for y in (283, 361):
        r = np.interp(y, gl[:, 1], gl[:, 0]) + 5
        th = np.linspace(0, 2 * math.pi, 80)
        put(M, "steel", pipe(np.stack([np.cos(th) * r * k, np.sin(th) * r * k, 0 * th + Y(y)], -1), 0.0011, 8, 0.0025, caps=False))
    # filler cap, wick wheel
    c = np.array([math.cos(0.5) * 74 * k, math.sin(0.5) * 74 * k, Y(431)])
    put(M, "steel", lathe([(0.0088, -0.004), (0.0088, 0.004), (0.0098, 0.0045), (0.0098, 0.0095), (0.0085, 0.0105), (0.0002, 0.0108)], 28), along([math.cos(0.5) * 0.45, math.sin(0.5) * 0.45, 0.9]) @ rot(0, 90, 0), c)
    put(M, "steel", pipe([[46 * k, 0, Y(402)], [72 * k, 0, Y(402)]], 0.0012, 8))
    put(M, "steel", lathe([(0.0002, -0.0012), (0.0068, -0.0012), (0.0072, 0), (0.0068, 0.0012), (0.0002, 0.0012)], 24), rot(0, 90, 0), [73 * k, 0, Y(402)])
    return M.save(OUT / f"{name}.dmesh")


GLOBE = [(58, 238), (59, 242), (66, 252), (74, 272), (77, 296), (75, 320), (68, 345), (60, 366), (56, 378)]


def lantern_glass(name):
    k = 0.155 / 233
    q = smooth_profile([(r * k, (508 - y) * k) for r, y in GLOBE[::-1]], 40)
    M = Mesh(["glass"])
    put(M, "glass", lathe(q, 72))
    return M.save(OUT / f"{name}.dmesh")


def tumbler(name):
    """A plain drinking glass, two thirds full of water."""
    M = Mesh(["glass"])
    wall = [(0.0002, 0.0000), (0.0270, 0.0000), (0.0290, 0.0010), (0.0295, 0.0030), (0.0350, 0.0935), (0.0349, 0.0945), (0.0338, 0.0950), (0.0329, 0.0945), (0.0327, 0.0935),
            (0.0277, 0.0085), (0.0262, 0.0068), (0.0002, 0.0060)]
    put(M, "glass", lathe(wall, 72, sharp=50))
    water = [(0.0002, 0.0066), (0.0255, 0.0072), (0.0272, 0.0088), (0.0306, 0.0668), (0.0304, 0.0660), (0.0002, 0.0658)]
    put(M, "glass", lathe(water, 72, sharp=40))
    return M.save(OUT / f"{name}.dmesh")


def lantern_flame(name):
    """The flame as a small closed teardrop; the game shows it while the lantern burns."""
    k = 0.155 / 233
    z0 = (508 - 343) * k
    a = np.linspace(0, 1, 24)
    r = 0.0075 * np.sin(math.pi * a ** 0.62) * (1 - 0.35 * a)
    M = Mesh(["flame"])
    p = lathe(np.stack([np.maximum(r, 1e-4), z0 + a * 0.032], -1), 24)
    p["P"] = p["P"] * T([0.45, 1.25, 1])
    put(M, "flame", p)
    return M.save(OUT / f"{name}.dmesh")


def box_uv(part, off=(0, 0)):
    """Planar UVs from the main axis of every triangle."""
    P, N, tri = part["P"], part["N"], part["tri"]
    ax = N[tri].sum(1).abs().argmax(1)
    key = tri * 3 + ax[:, None]
    uk, inv = torch.unique(key, return_inverse=True)
    v, a = uk // 3, uk % 3
    p = P[v]
    uv = torch.where((a == 0)[:, None], p[:, [1, 2]], torch.where((a == 1)[:, None], p[:, [0, 2]], p[:, [0, 1]])) + T(off)
    return dict(P=p, N=N[v], tri=inv.reshape(-1, 3), uv=uv, col=None if part.get("col") is None else part["col"][v])


def stitches(M, pts, nrm, step=0.0062, ln=0.0040, r=0.00065, slot="thread"):
    """Sewing thread along a polyline on a surface."""
    pts = np.asarray(pts, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    nrm = np.broadcast_to(np.asarray(nrm, float), pts.shape)
    base = pipe([[-ln / 2, 0, -r * 0.8], [-ln / 4, 0, r * 0.35], [ln / 4, 0, r * 0.35], [ln / 2, 0, -r * 0.8]], r, 6, ln / 5)
    for a in np.arange(step / 2, s[-1], step):
        p = np.array([np.interp(a, s, pts[:, k]) for k in range(3)])
        q = np.array([np.interp(min(a + 0.002, s[-1]), s, pts[:, k]) for k in range(3)]) - np.array([np.interp(max(a - 0.002, 0), s, pts[:, k]) for k in range(3)])
        n = np.array([np.interp(a, s, nrm[:, k]) for k in range(3)])
        put(M, slot, base, along(q, n), p)


def page_block(M, x0, x1, y0, y1, z0, z1, seed, sides, slot="paper", lift=None):
    """Edges of a stack of uneven old sheets."""
    rng = np.random.default_rng(seed)
    n = int((z1 - z0) / 0.0004)
    k = 200
    off = rng.normal(size=n) * 0.0007
    big = np.convolve(rng.normal(size=n + 8), np.ones(9) / 9, "valid") * 0.0012
    for side in sides:
        ln = (y1 - y0) if side in "xX" else (x1 - x0)
        t = np.linspace(0, 1, k)
        X, C, UV = [], [], []
        for i in range(n):
            z = z0 + (z1 - z0) * (i + 0.5) / n
            w = np.interp(t, np.linspace(0, 1, 26), rng.normal(size=26)) * 0.0005 + off[i] + big[i]
            for e, (dz, inn, ao) in enumerate(((-0.0002, 0.0012, 0.35), (0.0, 0.0, 1.0))):
                d = w - inn
                a = y0 + t * ln if side in "xX" else x0 + t * ln
                zz = np.full(k, z + dz)
                if lift is not None:
                    zz = zz * 1.0
                o = {"X": x1 + d, "x": x0 - d, "Y": y1 + d, "y": y0 - d}[side]
                p = np.stack([o, a, zz], -1) if side in "xX" else np.stack([a, o, zz], -1)
                if lift is not None:
                    p[:, 2] = z0 + (p[:, 2] - z0) * lift(p[:, 0] if side in "yY" else np.full(k, x1 if side == "X" else x0))
                X.append(p)
                C.append(np.stack([np.zeros(k), np.full(k, ao), np.full(k, 0.12 * rng.random()), np.full(k, 0.06)], -1))
                UV.append(np.stack([t * ln, np.full(k, z * 3)], -1))
        X, C, UV = np.array(X), np.array(C), np.array(UV)
        N = np.zeros_like(X)
        N[..., 0 if side in "xX" else 1] = 1 if side in "XY" else -1
        put(M, slot, grid_part(X, UV, N, C))


def cover_grid(w, h, rc, nx, ny, x0=0.0):
    """Flat leaf from the spine (x = 0) to the free edge with two rounded corners; grid lines follow the outline."""
    u = np.linspace(0, 1, nx) ** 0.9
    x = u * w
    hy = np.where(x > w - rc, h / 2 - rc + np.sqrt(np.maximum(rc ** 2 - (x - (w - rc)) ** 2, 0)), h / 2)
    v = np.linspace(-1, 1, ny)
    return x, hy, v


def journal(name):
    """23 x 16 x 3.7 cm. Spine at -Y (left), front cover up, long side along X."""
    M = Mesh(["leather", "paper", "brass", "thread"])
    W, H, TH, th = 0.158, 0.232, 0.036, 0.0030
    # cross section: bottom cover, round spine, top cover; w = distance from the spine
    rs = TH / 2
    bot = [(W * a, th / 2) for a in np.linspace(1, 0.0, 44)]
    arc = [(-rs * 0.55 * math.sin(a), TH / 2 - (TH / 2 - th / 2) * math.cos(a)) for a in np.linspace(0, math.pi, 22)[1:-1]]
    top = [(W * a, TH - th / 2) for a in np.linspace(0, 1, 44)]
    sec = np.array(bot + arc + top)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(sec, axis=0).T))]
    rc = 0.013
    v = np.linspace(-1, 1, 70)
    v = np.sign(v) * np.abs(v) ** 0.85
    hy = np.where(sec[:, 0] > W - rc, H / 2 - rc + np.sqrt(np.maximum(rc ** 2 - (sec[:, 0] - (W - rc)) ** 2, 0)), H / 2)
    hy = np.maximum(hy, H / 2 - rc * 0.98)
    X = np.zeros((len(sec), 70, 3))
    X[..., 0] = v[None] * hy[:, None]                                       # X: along the book
    X[..., 1] = (W / 2 - sec[:, 0])[:, None]                                # our +Y is Unreal's -Y: the spine lies left
    X[..., 2] = sec[:, 1][:, None]
    N = grid_normals(X)
    if N[-10, 35, 2] < 0:
        X = X[:, ::-1]
        N = grid_normals(X)
    e = np.minimum(np.abs(np.abs(X[..., 0]) - hy[:, None]), W - sec[:, 0][:, None])
    pad = 0.0009 * np.clip((e - 0.0075) / 0.006, 0, 1) - 0.0007 * np.exp(-((e - 0.0062) / 0.0013) ** 2)
    pad -= 0.0009 * np.exp(-((sec[:, 0][:, None] - 0.010) / 0.004) ** 2) * (np.abs(X[..., 2] - TH / 2) > TH * 0.3)          # hinge groove
    wob = fbm(T(X.reshape(-1, 3) * 34), 3, 3).cpu().numpy().reshape(X.shape[:2]) * 0.0007
    X = X + N * (pad + wob)[..., None]
    UV = np.stack([X[..., 0], np.repeat(s[:, None], 70, 1)], -1)
    wear = np.clip(1 - e / 0.006, 0, 1) * 0.8 + np.clip(1 - np.abs(X[..., 2] - TH / 2) / (TH / 2), 0, 1) * (sec[:, 0] < 0)[:, None] * 0.6
    c = np.stack([wear, np.ones_like(wear), np.zeros_like(wear), np.zeros_like(wear)], -1)
    putall(M, "leather", sheet(X, UV, th, c))
    page_block(M, -H / 2 + 0.006, H / 2 - 0.006, W / 2 - W + 0.0055, W / 2 - 0.002, th + 0.0006, TH - th - 0.0006, 5, "xXy")
    # sewing 6 mm from the border on the front cover
    i0 = len(sec) - 44
    zt = TH + 0.0004
    y_of = lambda w_: W / 2 - w_
    in_ = 0.0062
    a = np.linspace(0, math.pi / 2, 9)
    r2 = rc - in_
    loop = [(-(H / 2 - in_), 0.012)] + [(-(H / 2 - rc) - r2 * math.cos(q), W - rc + r2 * math.sin(q)) for q in a] + [((H / 2 - rc) + r2 * math.sin(q), W - rc + r2 * math.cos(q)) for q in a] + [(H / 2 - in_, 0.012)]
    stitches(M, [(x, y_of(w_), zt - 0.0008) for x, w_ in loop], [0, 0, 1])
    stitches(M, [(x, y_of(0.078), zt + 0.0002) for x in np.linspace(-H / 2 + 0.007, H / 2 - 0.007, 20)], [0, 0, 1])
    # strap around the book with a tab and a stud
    bw = 0.023
    pth = [(-rs * 0.55 - 0.0025, TH / 2), (-rs * 0.45, TH * 0.86), (0.004, TH + 0.0022), (0.03, TH + 0.0028), (W * 0.5, TH + 0.0030), (W - 0.01, TH + 0.0022), (W + 0.0035, TH * 0.86), (W + 0.0048, TH * 0.5),
           (W + 0.0035, TH * 0.14), (W - 0.01, -0.0012), (W * 0.5, -0.0014), (0.004, -0.0012), (-rs * 0.45, TH * 0.14), (-rs * 0.55 - 0.0025, TH / 2)]
    q = smooth_profile(pth, 130)
    q[:, 1] = np.maximum(q[:, 1], -0.0012)
    sv = np.linspace(-1, 1, 13)
    def strap(q, wid, end=0.0, lift=0.0):
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
        w_ = np.full(len(q), wid / 2)
        if end:
            d = s[-1] - s
            w_ = np.where(d < end, wid / 2 * np.sqrt(np.clip(1 - (1 - d / end) ** 2, 0.004, 1)), w_)
        X = np.zeros((len(q), 13, 3))
        X[..., 0] = sv[None] * w_[:, None] + 0.004
        X[..., 1] = W / 2 - q[:, 0][:, None]
        X[..., 2] = q[:, 1][:, None] + lift
        UV = np.stack([X[..., 0] * 1.0 + 0.31, np.repeat(s[:, None], 13, 1)], -1)
        c = np.zeros((len(q), 13, 4)) + [0, 1, 0, 0]
        c[..., 0] = np.clip((np.abs(sv) - 0.6) / 0.4, 0, 1)[None] * 0.8
        return sheet(X, UV, 0.0026, c), s
    p, _ = strap(q, bw)
    putall(M, "leather", p)
    tab = smooth_profile([(W + 0.0055, TH * 0.75), (W + 0.002, TH + 0.0022), (W - 0.012, TH + 0.0056), (W * 0.72, TH + 0.0062), (W * 0.47, TH + 0.0062)], 60)
    p, _ = strap(tab, bw * 1.18, 0.016)
    putall(M, "leather", p)
    top_ = [(x_ + 0.004, W / 2 - y_, TH + 0.0077) for y_, x_ in [(W - 0.012, -0.0105)] + [(W * 0.47 + 0.013 - 0.0098 * math.sin(b), -0.0105 * math.cos(b)) for b in np.linspace(0, math.pi, 12)] + [(W - 0.012, 0.0105)]]
    stitches(M, top_, [0, 0, 1], 0.0052, 0.0034, 0.0006)
    stud = lathe([(0.0066, 0), (0.0070, 0.0008), (0.0066, 0.0018), (0.0056, 0.0021), (0.0050, 0.0020), (0.0030, 0.0025), (0.0002, 0.0027)], 36)
    put(M, "brass", stud, np.eye(3), [0.004, W / 2 - W * 0.47 - 0.013, TH + 0.0074])
    # ribbon end
    rb = np.array([[H / 2 - 0.004, W / 2 - 0.05, 0.012], [H / 2 + 0.010, W / 2 - 0.052, 0.010], [H / 2 + 0.028, W / 2 - 0.046, 0.0025], [H / 2 + 0.045, W / 2 - 0.054, 0.0022]])
    pr = pipe(rb, 0.0018, 8, 0.0015, flat=0.5)
    put(M, "leather", pr)
    return M.save(OUT / f"{name}.dmesh")


def journal_open(name):
    """Open book: +X is the top of the pages (away from the reader), Unreal +Y the right page. Slots PageL and PageR: one sheet each, UV 0..1,
    U to the right, V down."""
    M = Mesh(["leather", "paper", "thread", "PageL", "PageR"])
    W, H, th = 0.158, 0.232, 0.0030
    pw, ph = 0.148, 0.218
    hL, hR = 0.013, 0.017
    prof = lambda u, h: 0.0062 + h * (1 - np.exp(-u / 0.011)) * (1 - 0.34 * (u / pw) ** 1.6) + 0.0022 * np.sin(math.pi * np.clip(u / pw, 0, 1)) - 0.0010
    # cover lies flat, slightly raised at the spine
    u = np.linspace(-W - 0.004, W + 0.004, 110)
    v = np.linspace(-1, 1, 64)
    v = np.sign(v) * np.abs(v) ** 0.85
    rc = 0.013
    d = W + 0.004 - np.abs(u)
    hy = np.where(d < rc, H / 2 - rc + np.sqrt(np.maximum(rc ** 2 - (rc - d) ** 2, 0)), H / 2)
    hy = np.maximum(hy, H / 2 - rc * 0.98)
    X = np.stack([v[None] * hy[:, None], np.repeat(u[:, None], 64, 1), np.repeat((th / 2 + 0.0002 * np.exp(-(u / 0.012) ** 2))[:, None], 64, 1)], -1)
    e = np.minimum(hy[:, None] - np.abs(X[..., 0]), d[:, None])
    X[..., 2] += fbm(T(X.reshape(-1, 3) * 30), 3, 5).cpu().numpy().reshape(X.shape[:2]) * 0.0004
    c = np.zeros(X.shape[:2] + (4,)) + [0, 1, 0, 0]
    c[..., 0] = np.clip(1 - e / 0.006, 0, 1) * 0.8
    putall(M, "leather", sheet(X, X[..., :2].copy(), th, c))
    # sides: U in Unreal runs to +Y, our y is mirrored, so the right page has negative y here
    for side, slot, h in ((-1, "PageR", hR), (1, "PageL", hL)):
        a = np.linspace(0, 1, 90) ** 1.5
        uu = a * pw
        z = prof(uu, h)
        b = np.linspace(-0.5, 0.5, 60)
        G = np.zeros((90, 60, 3))
        G[..., 0] = b[None] * ph
        G[..., 1] = side * (uu + 0.0001)[:, None]
        wav = fbm(T(np.stack([G[..., 0] * 9, G[..., 1] * 9, G[..., 0] * 0 + side], -1).reshape(-1, 3)), 2, 9).cpu().numpy().reshape(90, 60)
        G[..., 2] = z[:, None] + 0.0012 * wav * (uu / pw)[:, None]
        # deckle edge
        rag = np.interp(np.linspace(0, 1, 60), np.linspace(0, 1, 40), np.random.default_rng(3 + side).normal(size=40)) * 0.0006
        G[-1, :, 1] += side * rag
        N = grid_normals(G)
        if N[..., 2].mean() < 0:
            N = -N
        UV = np.stack([np.repeat(((0.5 + uu / pw / 1.0 * 0) + (a if side < 0 else 1 - a))[:, None] - 0.5, 60, 1), np.repeat((0.5 - b)[None], 90, 0)], -1)
        gut = 0.45 + 0.55 * np.clip(uu / 0.020, 0, 1)
        cc = np.zeros((90, 60, 4))
        cc[..., 1] = gut[:, None]
        put(M, slot, grid_part(G, UV, N, cc))
        lift = lambda y, h=h: (prof(np.abs(y), h) - 0.0040) / (h + 0.0010)
        # edges of the stack below the open page
        page = lambda M_, s_: None
        block_edges(M, side, uu, z, pw, ph, h, 7 + side)
    return M.save(OUT / f"{name}.dmesh")


def block_edges(M, side, uu, z, pw, ph, h, seed):
    rng = np.random.default_rng(seed)
    n = int(h / 0.00042)
    base = 0.0034
    for e in (-1, 1):
        X, C, UV = [], [], []
        for i in range(n):
            f = (i + 0.6) / n
            for dz, inn, ao in ((-0.4 / n, 0.0010, 0.35), (0, 0, 1.0)):
                w = np.interp(uu, np.linspace(0, pw, 24), rng.normal(size=24)) * 0.0004 + rng.normal() * 0.0005
                X.append(np.stack([e * (ph / 2 + w - inn - 0.0004), side * (uu + 0.0006), base + (z - base - 0.0002) * (f + dz)], -1))
                C.append(np.stack([uu * 0, uu * 0 + ao, uu * 0 + 0.1 * rng.random(), uu * 0 + 0.05], -1))
                UV.append(np.stack([uu, uu * 0 + f * 0.05], -1))
        N = np.zeros((2 * n, len(uu), 3))
        N[..., 0] = e
        put(M, "paper", grid_part(np.array(X), np.array(UV), N, np.array(C)))
    X, C, UV = [], [], []
    k = 160
    b = np.linspace(-0.5, 0.5, k) * ph
    for i in range(n):
        f = (i + 0.6) / n
        for dz, inn, ao in ((-0.4 / n, 0.0012, 0.35), (0, 0, 1.0)):
            w = np.interp(b, np.linspace(-ph / 2, ph / 2, 30), rng.normal(size=30)) * 0.0005 + rng.normal() * 0.0006 - 0.0016 * (1 - f)
            X.append(np.stack([b, side * (pw + w - inn), b * 0 + base + (z[-1] - base - 0.0002) * (f + dz)], -1))
            C.append(np.stack([b * 0, b * 0 + ao, b * 0 + 0.1 * rng.random(), b * 0 + 0.05], -1))
            UV.append(np.stack([b, b * 0 + f * 0.05], -1))
    N = np.zeros((2 * n, k, 3))
    N[..., 1] = side
    put(M, "paper", grid_part(np.array(X), np.array(UV), N, np.array(C)))


def rope_coil(name):
    M = Mesh(["rope"])
    rng = np.random.default_rng(8)
    n = 7
    a = np.linspace(0, 2 * math.pi * n, n * 36)
    turn = a / (2 * math.pi)
    R = 0.135 + 0.016 * np.sin(turn * 2.4) + 0.004 * np.sin(a * 3 + turn)
    z = 0.0075 + 0.0125 * np.floor(turn / 1.75) * 1.0
    z = np.convolve(np.pad(z, 9, "edge"), np.ones(19) / 19, "valid") + 0.0018 * np.sin(a * 2 + 1)
    C = np.stack([R * np.cos(a) * 1.08, R * np.sin(a) * 0.94, z], -1)
    tail = [C[-1] + [0.02, 0.05, 0.0], C[-1] + [0.08, 0.10, -0.02], [C[-1][0] + 0.17, C[-1][1] + 0.09, 0.007], [C[-1][0] + 0.25, C[-1][1] + 0.13, 0.0068], [C[-1][0] + 0.31, C[-1][1] + 0.10, 0.0068]]
    C = np.concatenate([C, tail])
    put(M, "rope", pipe(C, 0.0066, 22, 0.0022, 3, 0.030))
    # five wraps that hold the coil together
    b = np.linspace(0, 2 * math.pi * 5, 5 * 26)
    W_ = np.stack([-0.146 + 0.034 * np.cos(b), -0.03 + b / b[-1] * 0.062, 0.028 + 0.030 * np.sin(b)], -1)
    W_[:, 2] = np.maximum(W_[:, 2], 0.0062)
    put(M, "rope", pipe(W_, 0.0066, 22, 0.0022, 3, 0.030))
    return M.save(OUT / f"{name}.dmesh")


def log_seat(name):
    M = Mesh(["wood", "end"])
    st = dict(kind="bark", bark=0.18, rot=0.0, twist=0.15, crack=1.0, lump=0.07)
    r = 0.215
    l = Limb(np.array([[-0.78, 0, r * 0.93], [0, 0.015, r * 0.92], [0.78, 0, r * 0.94]]), [r, r * 0.985, r * 0.96], st, ("cut", "cut"), seed=21, knots=3, step=0.1)
    p, l = limb_mesh(l, (0.010, 0.0055, 0.0055), 90000)
    z = p["P"][:, 2]
    p["col"][:, 3] = smooth(0.10, 0.0, z + 0.05 * noise(p["P"] * 7, 2))
    p["col"][:, 0] = 0.7 * smooth(0.25, 0.6, fbm(p["P"] * 5, 3, 7) + 0.45 * smooth(0.22, 0.05, z)) * smooth(0.9, 0.3, p["N"][:, 2])
    split_ends(M, p, l, np.eye(3), Z3)
    return M.save(OUT / f"{name}.dmesh")


def billets(count, seed, L=0.42):
    """Split firewood: round, half and quarter pieces."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(count):
        r = rng.uniform(0.066, 0.092)
        st = dict(kind="bark", bark=1.6, rot=0.0, twist=0.05, crack=0.4, lump=0.10, thick=0.016)
        l = Limb(np.array([[-L / 2, 0, 0], [0, rng.normal() * 0.004, 0], [L / 2, 0, 0]]), [r, r, r * 0.97], st, ("cut", "cut"), seed=seed + i, step=0.05)
        kind = i % 4
        def clip(p, kind=kind, o=i * 3.3, r=r):
            w = 0.006 * noise(torch.stack([p[:, 0] * 3 + o, p[:, 1] * 25, p[:, 2] * 25], -1), 3) + 0.0022 * noise(torch.stack([p[:, 0] * 5 + o, p[:, 1] * 90, p[:, 2] * 90], -1), 4)
            if kind == 0:
                return torch.full((len(p),), -1.0, device=DEV)
            f = -p[:, 2] - 0.15 * r + w
            if kind >= 2:
                a = 1.15 if kind == 2 else 0.62
                f = torch.maximum(f, math.cos(a) * p[:, 2] - math.sin(a) * p[:, 1] - (0.05 if kind == 3 else 0.2) * r + w)
            return f
        out.append(limb_mesh(l, (0.008, 0.0035, 0.0035), 9000, None if kind == 0 else clip) + (r, kind))
    return out


def firewood(name):
    M = Mesh(["wood", "end"])
    B = billets(8, 60)
    rng = np.random.default_rng(3)
    rows = [7, 6, 5, 3]
    z = 0.0
    k = 0
    for i, n in enumerate(rows):
        for j in range(n):
            p, l, r, kind = B[(k * 3 + i) % len(B)]
            k += 1
            roll = {0: rng.uniform(0, 360), 1: rng.choice([0, 180]) + rng.normal() * 8, 2: rng.choice([0, 180]) + rng.normal() * 12, 3: rng.uniform(0, 360)}[kind]
            y = (j - (n - 1) / 2) * 0.148 + rng.normal() * 0.006
            q = dict(p, col=p["col"].clone())
            if i == 0:
                q["col"][:, 3] = 0.35
            Rm = rot(rng.normal() * 1.6, rng.normal() * 0.8, roll)
            zmin = float((p["P"] @ T(Rm).T)[:, 2].min())
            flip = rot(180, 0, 0) if rng.random() < 0.5 else np.eye(3)
            base = z - 0.012
            split_ends(M, q, l, flip @ Rm, [rng.uniform(-0.03, 0.03), y, base - zmin if i == 0 else base + 0.070 + rng.normal() * 0.003], r=r * 1.15)
        z += 0.128 if i == 0 else 0.122
    return M.save(OUT / f"{name}.dmesh")


def fire_ring(name):
    M = Mesh(["rock", "ash", "coal"])
    rng = np.random.default_rng(12)
    n = 15
    a = 0.0
    sizes = rng.uniform(0.108, 0.148, n)
    step = 2 * math.pi / sizes.sum()
    for i in range(n):
        s = sizes[i]
        a += step * s
        b = Boulder(700 + i, (s * 1.12, s * rng.uniform(0.8, 0.98), s * rng.uniform(0.85, 1.05)), 0.4, 11, 0.42, 0, 0, rough=0.6, lean=0.12, flank=0.8)
        b.zc = 0.55 * b.size[2]
        fn = lambda p, b=b: smax(b(p), -(p[:, 2] + 0.05), 0.01)
        P, tri = surface_nets(fn, [-s * 1.7, -s * 1.7, -0.07], [s * 1.7, s * 1.7, s * 2.4], 0.0052)
        P, tri = largest_part(P, tri)
        P, N = project(fn, P, 0.002, 1)
        P, tri = simplify(P, tri, 7000)
        N = vertex_normals(P, tri)
        ang = a + rng.normal() * 0.02
        R = rot(math.degrees(ang) + 90 + rng.normal() * 10, rng.normal() * 5, 0)
        t = np.array([0.60 * math.cos(ang), 0.60 * math.sin(ang), rng.normal() * 0.008])
        Pw, Nw = P @ T(R).T + T(t), N @ T(R).T
        inward = -(Nw[:, 0] * math.cos(ang) + Nw[:, 1] * math.sin(ang))
        soot = smooth(-0.05, 0.75, inward + 0.35 * noise(Pw * 14, 5) + 0.3 * noise(Pw * 5, 6)) * smooth(0.24, 0.10, Pw[:, 2] + 0.05 * noise(Pw * 9, 7)) * 0.95
        ao = 0.35 + 0.65 * smooth(-0.02, 0.08, Pw[:, 2])
        M.add("rock", Pw, Nw, orient(P, N, tri), sp=P + T(rng.uniform(0, 9, 3)), sn=N, col=col4(len(P), 0, ao, soot, smooth(0.05, -0.01, Pw[:, 2])))
    # ash bed
    k = 110
    g = np.linspace(-0.56, 0.56, k)
    X, Y = np.meshgrid(g, g, indexing="ij")
    p = T(np.stack([X, Y, X * 0], -1).reshape(-1, 3))
    r = p[:, :2].norm(dim=-1)
    z = 0.045 * smooth(0.52, 0.05, r) + 0.016 * fbm(p * 9, 3, 2) + 0.007 * fbm(p * 38, 3, 3) - 0.09 * smooth(0.46, 0.57, r)
    q = torch.stack([p[:, 0], p[:, 1], z], -1)
    tri = torch.as_tensor(grid_tri(k, k), device=DEV)
    tri = tri[(r[tri].amax(1) < 0.57)]
    N = vertex_normals(q, tri)
    if N[:, 2].mean() < 0:
        N = -N
    hot = smooth(0.40, 0.10, r)
    dark = smooth(0.0, 0.5, fbm(p * 7, 3, 9) + 0.15) * 0.75
    M.add("ash", q, N, orient(q, N, tri), sn=N, col=col4(len(q), 0, 0.85, dark, hot))
    # charcoal
    cube = np.array([[x, y, z_] for x in (-1, 1) for y in (-1, 1) for z_ in (-1, 1)], float)
    from scipy.spatial import ConvexHull
    protos = []
    for j in range(8):
        pts = rng.uniform(-1, 1, (14, 3)) * [1.0, 0.7, 0.55]
        h = ConvexHull(pts)
        P = pts[h.simplices].reshape(-1, 3)
        Tn = np.arange(len(P)).reshape(-1, 3)
        N = np.cross(P[1::3] - P[::3], P[2::3] - P[::3])
        N *= np.sign((N * P[::3]).sum(-1, keepdims=True))
        N /= np.linalg.norm(N, axis=1, keepdims=True)
        protos.append((T(P), T(np.repeat(N, 3, 0)), torch.as_tensor(Tn, device=DEV)))
    for j in range(420):
        d = 0.48 * rng.random() ** 0.6
        b = rng.uniform(0, 2 * math.pi)
        s = 0.006 + 0.016 * rng.random() ** 2
        P, N, tri = protos[j % 8]
        R = rot(*rng.uniform(0, 360, 3))
        x, y = d * math.cos(b), d * math.sin(b)
        zz = float(z[int(np.clip((x + 0.56) / 1.12 * (k - 1), 0, k - 1)) * k + int(np.clip((y + 0.56) / 1.12 * (k - 1), 0, k - 1))])
        Pw = P @ T(R).T * s
        M.add("coal", Pw + T([x, y, zz + s * 0.3]), N @ T(R).T, orient(P, N, tri), sp=Pw + T(rng.uniform(0, 3, 3)), sn=N,
              col=col4(len(P), 0, 0.8, 0.5, float(smooth(torch.tensor(0.40), torch.tensor(0.10), torch.tensor(d)))))
    return M.save(OUT / f"{name}.dmesh")


def fire_logs(name):
    """Half burnt billets leaning together. VC.a = how charred (embers), layer 0.5 char, 0 pale wood."""
    M = Mesh(["char"])
    rng = np.random.default_rng(5)
    spec = [(200, 0.46, 0.055, 24), (262, 0.50, 0.060, 21), (318, 0.42, 0.050, 27), (30, 0.48, 0.058, 22), (105, 0.44, 0.052, 25)]
    for i, (az, L, r, tilt) in enumerate(spec):
        a = math.radians(az)
        top = np.array([0.05 * math.cos(a + 0.6), 0.05 * math.sin(a + 0.6), 0.045 + L * math.sin(math.radians(tilt)) + 0.03])
        d = np.array([math.cos(a) * math.cos(math.radians(tilt)), math.sin(a) * math.cos(math.radians(tilt)), -math.sin(math.radians(tilt))])
        C = np.array([top, top + d * L * 0.5 + [0, 0, 0.004], top + d * L])
        st = dict(kind="silver", twist=0.1, crack=0.25, lump=0.14)
        l = Limb(C, [r * 0.62, r * 0.95, r], st, ("round", "cut"), seed=80 + i, step=0.03)
        pc = Piece([l], 0.02)
        def fn(p, l=l, i=i):
            s, y, z, rr, rho = l.local(p)
            v1, v2, vid = voronoi(torch.stack([s * 24, y * 42, z * 42], -1) + 0.2 * noise(p * 60, i)[:, None], 90 + i)
            burn = smooth(0.90 * l.L, 0.70 * l.L, s + 0.05 * noise(p * 18, i + 5))
            return pc(p) + burn * (0.0060 * smooth(0.16, 0.0, v2 - v1) - 0.002 + 0.003 * (vid - 0.5) + 0.006)
        P, tri = surface_nets(fn, l.lo, l.hi, 0.0036, margin=0.012)
        P, tri = largest_part(P, tri)
        P, N = project(fn, P, 0.0015, 1)
        P, tri = simplify(P, tri, 16000)
        N = vertex_normals(P, tri)
        s = l.local(P)[0]
        burn = smooth(0.92 * l.L, 0.66 * l.L, s + 0.05 * noise(P * 18, i + 5) + 0.02 * noise(P * 50, i + 6))
        sp, sn = l.straight(P, N)
        ao = ao_sdf(fn, P, N, [0.003, 0.008, 0.02])
        M.add("char", P, N, tri, sp=sp, sn=sn, col=col4(len(P), 0, ao, 0.5 * burn, burn * smooth(0.30, 0.08, P[:, :2].norm(dim=-1))))
    return M.save(OUT / f"{name}.dmesh")


# ---------------------------------------------------------------- tent
def up2(X, U, k=1):
    from scipy.ndimage import zoom
    for _ in range(k):
        n, m = X.shape[:2]
        f = lambda A, o: np.stack([zoom(A[..., q], ((2 * n - 1) / n, (2 * m - 1) / m), order=o, mode="nearest") for q in range(A.shape[-1])], -1)
        X, U = f(X, 3), f(U, 1)
    return X, U


def band(X, UV, rows=None, cols=None, off=0.0016, seed=0, var=0.0):
    """A sewn on strip of cloth: a copy of some grid lines, slightly raised, with its own stitches as a darker groove."""
    N = grid_normals(X)
    s = np.s_[rows[0]:rows[1] + 1, :] if rows else np.s_[:, cols[0]:cols[1] + 1]
    A, n, u = X[s] + N[s] * off, N[s], UV[s]
    k = A.shape[0] if rows else A.shape[1]
    t = np.linspace(0, 1, k)
    e = np.minimum(t, 1 - t) * (k - 1)
    ao = np.where(e < 0.5, 0.45, 1.0)
    c = np.zeros(A.shape[:2] + (4,))
    c[..., 1] = ao[:, None] if rows else ao[None]
    c[..., 0] = 0.35
    c[..., 2] = var
    out = []
    for sg in (1, -1):
        B = X[s] + sg * N[s] * off
        # the border row dives into the cloth
        if rows:
            B[0], B[-1] = X[s][0], X[s][-1]
        else:
            B[:, 0], B[:, -1] = X[s][:, 0], X[s][:, -1]
        out.append(grid_part(B, u + 0.13, n * sg, c))
    return out


def tent(name):
    """Unreal: door to +X. Ridge 1.9 m, 3.0 x 2.3 m."""
    M = Mesh(["canvas", "rope", "stick", "steel"])
    rng = np.random.default_rng(2)
    L, hw, zr, ze = 3.0, 1.15, 1.88, 0.70
    sag = lambda x: 0.075 * (1 - (2 * x / L) ** 2)
    slope = math.hypot(hw + 0.05, zr - ze)
    n, m = 49, 57
    x = np.linspace(-L / 2 - 0.05, L / 2 + 0.05, n)
    v = np.linspace(-1, 1, m)
    X = np.zeros((n, m, 3))
    X[..., 0] = x[:, None]
    X[..., 1] = v[None] * (hw + 0.05)
    X[..., 2] = zr - np.abs(v)[None] * (zr - ze) - sag(x)[:, None] * (1 - 0.6 * np.abs(v)[None])
    U = np.stack([np.repeat(x[:, None], m, 1), np.repeat((v * slope)[None], n, 0)], -1)
    guy = [int(round((n - 1) * a)) for a in (0.017, 0.5, 0.983)]
    pin = np.zeros((n, m), bool)
    pin[:, m // 2] = True
    X[:, m // 2, 2] += 0.0
    for g in guy:
        for j in (0, m - 1):
            pin[g, j] = True
            X[g, j] += [0.03 * np.sign(x[g]), 0.045 * np.sign(v[j]), 0.01]
    for r in (0, 2, n - 3, n - 1):
        pin[r] = True
        X[r, :, 2] -= 0.022 * np.sin(math.pi * np.abs(v))                    # the gable edges rest on the poles
    G = (0, 0, -1.3)
    c = Cloth(X, U, (0.007, 0.007), pin, seed=1, noise=0.007, compress=0.05, bend=0.02)
    c.run(150, iters=16, g=G)
    X, U = up2(c.X, U)
    pin = np.zeros(X.shape[:2], bool)
    pin[:, X.shape[1] // 2] = True
    pin[0] = pin[4] = pin[-5] = pin[-1] = True
    for g in guy:
        pin[2 * g, 0] = pin[2 * g, -1] = True
    c = Cloth(X, U, (0.010, 0.009), pin, seed=2, noise=0.003, compress=0.05, bend=0.012)
    c.run(80, iters=12, g=G)
    R0, UR = c.X, U                                              # 97 x 113
    N0 = grid_normals(R0)
    wall = []
    from scipy.ndimage import gaussian_filter1d
    def finish(X, U, bands=(), soil=True, base=0.0):
        X, U = up2(X, U, 1)
        P = T(X.reshape(-1, 3))
        st = smooth(0.30, 0.85, fbm(P * 1.6 + 5, 4, 3)).cpu().numpy().reshape(X.shape[:2])
        so = (smooth(0.20, 0.03, P[:, 2] + 0.06 * noise(P * 5, 4)) * 0.75).cpu().numpy().reshape(X.shape[:2]) if soil else st * 0
        crease = np.clip(np.linalg.norm(np.gradient(np.gradient(X, axis=1), axis=1), axis=-1) * 90, 0, 0.5)
        c = np.stack([crease, st * 0 + 1, 0.22 * st, so], -1)
        N = grid_normals(X)
        put(M, "canvas", grid_part(X, U, N, c))
        for kw in bands:
            for b in band(X, U, **kw):
                b["col"][:, 3] = smooth(0.20, 0.03, b["P"][:, 2]) * 0.7
                put(M, "canvas", b)
        return X, U
    nn, mm = 2 * R0.shape[0] - 1, 2 * R0.shape[1] - 1                 # after the last doubling: 193 x 225
    mid = mm // 2
    e = 3
    XR, _ = finish(R0, UR, [dict(cols=(mid - 5, mid + 5), off=0.0022, var=0.10), dict(cols=(0, e), off=0.002, var=0.1), dict(cols=(mm - 1 - e, mm - 1), off=0.002, var=0.1), dict(rows=(0, e), off=0.002, var=0.1),
                            dict(rows=(nn - 1 - e, nn - 1), off=0.002, var=0.1), dict(rows=(nn // 3 - 1, nn // 3 + 1), off=0.0014, var=0.05), dict(rows=(2 * nn // 3 - 1, 2 * nn // 3 + 1), off=0.0014, var=0.05)], soil=False)
    # side walls hang below the eaves
    ends = {}
    for s, j in ((-1, 4), (1, R0.shape[1] - 5)):
        top = R0[2:-2, j] - N0[2:-2, j] * 0.012
        k = 22
        t = np.linspace(0, 1, k)
        bx = np.linspace(-L / 2, L / 2, len(top))
        nb = len(top)
        bot = np.stack([bx, np.full(nb, s * (hw + 0.03)), np.full(nb, -0.01)], -1)
        W = top[:, None] * (1 - t)[None, :, None] + bot[:, None] * t[None, :, None]
        hgt = float(np.linalg.norm(top - bot, axis=1).mean())
        Uw = np.stack([np.repeat(bx[:, None], k, 1), np.repeat((t * hgt)[None], nb, 0)], -1)
        pin = np.zeros((nb, k), bool)
        pin[:, 0] = True
        for q in np.linspace(0, nb - 1, 6).round().astype(int):
            pin[q, -1] = True
        pin[0] = pin[-1] = True
        c = Cloth(W, Uw, (0.022, 0.012), pin, seed=5 + s, noise=0.010, compress=0.05, bend=0.02)
        col = lambda X, X0, p: X[..., 2].__setitem__(~p & (X[..., 2] < 0.004), 0.004)
        c.run(130, iters=14, g=(0, 0, -2.0), collide=col, force=lambda X, s=s: np.stack([0 * X[..., 0], s * 0.5 * np.sin(X[..., 0] * 5), 0 * X[..., 0]], -1))
        w2 = 2 * nb - 1
        finish(c.X, Uw, [dict(rows=(w2 // 3 - 1, w2 // 3 + 1), off=0.0014, var=0.05), dict(rows=(2 * w2 // 3 - 1, 2 * w2 // 3 + 1), off=0.0014, var=0.05), dict(cols=(2 * k - 1 - 8, 2 * k - 2), off=0.002, var=0.55)])
        ends[s] = c.X
    # gables: two flaps each, laced in the middle at the front, closed at the back
    laces = {}
    for ex, row in ((1, -3), (-1, 2)):
        for s in (-1, 1):
            half = R0.shape[1] // 2
            prof = R0[row, half:-4] if s > 0 else R0[row, half:3:-1]
            prof = prof[::1]
            a = np.linspace(0, 1, 30)
            q = np.linspace(0, len(prof) - 1, 30)
            top = np.stack([np.interp(q, np.arange(len(prof)), prof[:, d]) for d in range(3)], -1)
            top[:, 2] -= 0.016
            top[:, 0] = ex * (L / 2 - 0.01)
            k = 48
            t = np.linspace(0, 1, k)
            gap = 0.010 if ex > 0 else -0.004
            top[0, 1] = s * gap
            by = np.interp(a, [0, 1], [gap, hw + 0.02])
            bot = np.stack([np.full(30, ex * (L / 2)), s * by, np.full(30, 0.0)], -1)
            F = top[:, None] * (1 - t)[None, :, None] + bot[:, None] * t[None, :, None]
            F[..., 0] += ex * 0.012 * np.sin(math.pi * t)[None]
            Uf = np.stack([np.repeat((a * (hw + 0.02))[:, None], k, 1), F[..., 2] * -1.0], -1)
            pin = np.zeros((30, k), bool)
            pin[:, 0] = True
            pin[-1] = True
            wx = ends[s][-1 if ex > 0 else 0]
            tt = np.linspace(0, 1, len(wx))
            zz = F[-1, :, 2]
            F[-1] = np.stack([np.interp(t, tt, wx[:, d]) for d in range(3)], -1)
            for h in range(0, k, 6):
                pin[0, h] = True
            for h in (0, 10, 20, 29):
                pin[h, -1] = True
            c = Cloth(F, Uf, (0.030, 0.012), pin, seed=9 + 2 * s + ex, noise=0.012, compress=0.05, bend=0.02)
            col = lambda X, X0, p: X[..., 2].__setitem__(~p & (X[..., 2] < 0.004), 0.004)
            c.run(130, iters=14, g=(0, 0, -1.6), collide=col)
            finish(c.X, Uf, [dict(rows=(0, 3), off=0.0022, var=0.12), dict(cols=(2 * k - 1 - 7, 2 * k - 2), off=0.002, var=0.55)])
            laces[(ex, s)] = c.X[0]
            if ex > 0:
                for h in range(6, k - 2, 5):
                    p = c.X[1, h] + np.array([0.0035, 0, 0])
                    th = np.linspace(0, 2 * math.pi, 18)
                    put(M, "steel", pipe(np.stack([0 * th + p[0], p[1] + 0.0075 * np.cos(th), p[2] + 0.0075 * np.sin(th)], -1), 0.0022, 8, 0.002, caps=False), col=None)
    A, B = laces[(1, 1)], laces[(1, -1)]
    zig = []
    for i, h in enumerate(range(3, 46, 3)):
        p = (A if i % 2 else B)[h]
        zig.append([p[0] + 0.007, p[1] + (0.02 if i % 2 else -0.02), p[2]])
    put(M, "rope", pipe(np.array(zig), 0.0026, 8, 0.004, 3, 0.014))
    # crossed poles at both ends, seen above the ridge
    stk = dict(kind="bark", bark=0.35, rot=0, twist=0.3, crack=0.8, lump=0.10, thick=0.004)
    for ex in (-1, 1):
        xp = ex * (L / 2 - 0.085)
        for s in (-1, 1):
            d = np.array([0.02 * s, s * (hw - 0.05), -(zr - 0.02)])
            d /= np.linalg.norm(d)
            top = np.array([xp + 0.028 * s, 0, zr + 0.012]) - d * rng.uniform(0.15, 0.22)
            C = np.array([top + d * q for q in np.linspace(0, 2.2, 8)])
            C[1:-1] += rng.normal(size=(6, 3)) * 0.004
            C[C[:, 2] < -0.05, 2] = -0.05
            l = Limb(C, np.linspace(0.021, 0.027, 8), stk, ("cut", "cut"), seed=33 + ex * 2 + s, step=0.05)
            p, l = limb_mesh(l, (0.004, 0.004, 0.006), 9000)
            put(M, "stick", p)
        # lashing
        b = np.linspace(0, 2 * math.pi * 6, 150)
        c0 = np.array([xp, 0, zr + 0.015])
        put(M, "rope", pipe(np.stack([c0[0] + 0.050 * np.cos(b), 0.034 * np.sin(b), c0[2] - 0.022 + 0.046 * b / b[-1] + 0.012 * np.sin(b * 0.5)], -1), 0.0052, 12, 0.004, 3, 0.022))
    # guy ropes, toggles, pegs
    for g in guy:
        for j, s in ((0, -1), (R0.shape[1] - 1, 1)):
            e0 = R0[2 * g, j]
            xx = e0[0]
            fw = 0.32 * np.sign(xx) * (abs(xx) > 0.5)
            peg = np.array([xx + fw, e0[1] + s * 0.78, 0.05])
            mid_ = (e0 + peg) / 2 - [0, 0, 0.012]
            put(M, "rope", pipe(np.array([e0 + [0, 0, 0.004], (e0 + mid_) / 2 - [0, 0, 0.008], mid_, (mid_ + peg) / 2 - [0, 0, 0.007], peg]), 0.0058, 14, 0.004, 3, 0.024))
            d = (peg - e0) / np.linalg.norm(peg - e0)
            for f, tr in ((0.015, 3), (0.60, 4), (0.985, 3)):
                q = np.linspace(0, 2 * math.pi * tr, tr * 20)
                Rm = along(d)
                loc = np.stack([(q / q[-1] - 0.5) * 0.030, 0.0125 * np.cos(q), 0.0125 * np.sin(q)], -1)
                put(M, "rope", pipe(loc @ Rm.T + e0 + (peg - e0) * f, 0.0050, 10, 0.004, 3, 0.022))
            c_ = e0 + (peg - e0) * 0.60
            l = Limb(np.array([c_ - [0, 0, 0.045], c_, c_ + [0, 0, 0.045]]) @ np.eye(3), [0.009, 0.011, 0.009], stk, ("round", "round"), seed=70, step=0.02)
            P, N, tri, sp, sn, lay = tube(l, 1, 12)
            put(M, "stick", dict(P=P, N=N, tri=tri, sp=sp, sn=sn, col=col4(len(P), 0, 1, lay)))
            # peg leans away from the tent
            dp = np.array([-fw * 0.25, -s * 0.25, -1.0])
            dp /= np.linalg.norm(dp)
            l = Limb(np.array([peg - dp * 0.10, peg, peg + dp * 0.16]), [0.017, 0.016, 0.006], stk, ("cut", "round"), seed=int(75 + g + j), step=0.03)
            p, l = limb_mesh(l, 0.0032, 2600)
            p["col"][:, 3] = smooth(0.05, 0.0, p["P"][:, 2])
            put(M, "stick", p)
    return M.save(OUT / f"{name}.dmesh")


# ---------------------------------------------------------------- jacket
def raster(Xs, lo=-0.55, hi=0.55, cell=0.004):
    """Top height of cloth grids as a smooth callable."""
    from scipy import ndimage as nd
    n = int((hi - lo) / cell) + 1
    H = np.zeros((n, n))
    for X in Xs:
        X, _ = up2(X, X[..., :2], 2)
        i = np.clip(((X[..., 0] - lo) / cell).round().astype(int), 0, n - 1)
        j = np.clip(((X[..., 1] - lo) / cell).round().astype(int), 0, n - 1)
        np.maximum.at(H, (i.ravel(), j.ravel()), X[..., 2].ravel())
    H = nd.grey_closing(H, 5)
    H = nd.gaussian_filter(H, 1.2)
    return lambda x, y: nd.map_coordinates(H, [np.clip((x - lo) / cell, 0, n - 1), np.clip((y - lo) / cell, 0, n - 1)], order=1)


def jacket(name):
    """Folded waxed jacket, about 0.62 x 0.46 m. The rifle or the gloves can lie on it."""
    M = Mesh(["waxed", "steel", "thread"])
    rng = np.random.default_rng(6)
    def form(x, y):
        # the folded inner layers as a soft lump
        r = ((np.abs(x) / 0.305) ** 4 + (np.abs(y + 0.01) / 0.235) ** 4) ** 0.25
        b = np.clip(1.12 - r, 0, 0.30) / 0.30
        w = 0.02 * np.sin(x * 17 + y * 6)
        ridge = (0.017 * np.exp(-((y + 0.45 * x - 0.05 + w) / 0.024) ** 2) + 0.014 * np.exp(-((y + 0.30 * x + 0.075 - w) / 0.020) ** 2) + 0.013 * np.exp(-((y - 0.55 * x - 0.11 + w) / 0.022) ** 2)
                 + 0.010 * np.exp(-((y - 0.2 * x + 0.13 + w) / 0.018) ** 2) + 0.005 * np.sin(y * 31 - x * 12))
        return (0.040 + ridge) * b * b * (3 - 2 * b) + 0.004 * np.clip(np.sin(x * 21 + y * 8), 0, 1) * np.clip(1.4 - r, 0, 1)
    def drape(w, h, nx, ny, ctr, yaw, g, slack, sq, seed, z0=0.02, steps=170, cut=(0.0, 0.0)):
        u, v = np.linspace(-1, 1, nx), np.linspace(-1, 1, ny)
        A, B = np.meshgrid(u, v, indexing="ij")
        # panel of a jacket: slanting shoulder at +x, curved hem at -x, round corners
        k = 1 - 0.10 * (A ** 2) * (B ** 2)
        U = np.stack([w / 2 * (A * k - cut[0] * np.clip(A, 0, 1) * B ** 2 - 0.035 * np.clip(-A, 0, 1) * (1 - B ** 2)), h / 2 * (B * k - cut[1] * np.clip(A, 0, 1) * np.clip(B, 0, 1) ** 2)], -1)
        c, s = math.cos(yaw), math.sin(yaw)
        X = np.zeros((nx, ny, 3))
        X[..., 0] = (U[..., 0] * c - U[..., 1] * s) * sq + ctr[0]
        X[..., 1] = (U[..., 0] * s + U[..., 1] * c) * sq + ctr[1]
        X[..., 2] = g(X[..., 0], X[..., 1]) + z0
        C = Cloth(X, U, (slack, slack), None, seed=seed, noise=0.012, compress=0.12, bend=0.05)
        C.run(steps, iters=10, g=(0, 0, -6.0), collide=height_collide(g, 0.5), damp=0.93)
        X2, U2 = up2(C.X, U)
        C = Cloth(X2, U2, (slack * 0.5, slack * 0.5), None, seed=seed + 1, noise=0.0015, compress=0.25, bend=0.04)
        C.run(45, iters=8, collide=height_collide(g, 0.6), damp=0.90)
        return C.X, U2
    def cloth_out(X, U, hem=0.022, sew=True):
        X, U = up2(X, U)
        w, h = U[..., 0].max() - U[..., 0].min(), U[..., 1].max() - U[..., 1].min()
        ii, jj = np.meshgrid(np.linspace(0, 1, X.shape[0]), np.linspace(0, 1, X.shape[1]), indexing="ij")
        e = np.minimum(np.minimum(ii, 1 - ii) * w, np.minimum(jj, 1 - jj) * h)
        N = grid_normals(X)
        if N[..., 2].mean() < 0:
            X, U, e = X[:, ::-1], U[:, ::-1], e[:, ::-1]
            N = grid_normals(X)
        puck = 0.0006 * np.sin(U[..., 0] * 600) * np.sin(U[..., 1] * 600)
        prof = 0.0016 * (e < hem) - 0.0012 * np.exp(-((e - hem) / 0.0012) ** 2) - 0.0009 * np.exp(-((e - hem * 0.72) / 0.0010) ** 2)
        X = X + N * (prof + puck * np.exp(-((e - hem) / 0.008) ** 2))[..., None]
        lap = sum(np.abs(np.gradient(np.gradient(X[..., 2], axis=a), axis=a)) for a in (0, 1))
        conv = -(np.gradient(np.gradient(X[..., 2], axis=0), axis=0) + np.gradient(np.gradient(X[..., 2], axis=1), axis=1))
        wear = np.clip(conv * 1800, 0, 0.75) + np.clip(1 - e / 0.004, 0, 1) * 0.5 + 0.35 * np.exp(-((e - hem) / 0.003) ** 2)
        P = T(X.reshape(-1, 3))
        dirt = smooth(0.25, 0.8, fbm(P * 9, 4, 2)).cpu().numpy().reshape(X.shape[:2])
        ao = np.clip(1 + np.minimum(conv, 0) * 900, 0.45, 1)
        putall(M, "waxed", sheet(X, U, 0.0022, np.stack([np.clip(wear, 0, 1), ao, 0.3 * dirt, 0 * ao], -1)))
        return X, U
    B1, U1 = drape(0.66, 0.54, 56, 46, (0.0, 0.0), 0.05, form, 0.03, 0.88, 1, cut=(0.10, 0.10))
    cloth_out(B1, U1)
    g1 = raster([B1])
    B2, U2 = drape(0.60, 0.40, 52, 35, (-0.03, 0.045), -0.13, lambda x, y: g1(x, y) + 0.004, 0.04, 0.86, 11, cut=(0.18, 0.20))
    cloth_out(B2, U2)
    g2 = raster([B1, B2])
    # sleeve: a flat tube that lies across
    Ls, wd = 0.56, 0.145
    n, m = 64, 36
    s_ = np.linspace(0, Ls, n)
    a = np.linspace(0, 2 * math.pi, m, endpoint=False)
    ww = np.interp(s_, [0, 0.03, Ls * 0.7, Ls], [wd * 0.50, wd * 0.62, wd * 0.50, wd * 0.42])
    ax = np.stack([0.24 - 0.50 * s_ / Ls * 1.02, 0.135 - 0.315 * s_ / Ls + 0.03 * np.sin(s_ / Ls * math.pi)], -1)
    dr = np.gradient(ax, axis=0)
    dr /= np.linalg.norm(dr, axis=1, keepdims=True)
    sd = np.stack([-dr[:, 1], dr[:, 0]], -1)
    X = np.zeros((n, m, 3))
    X[..., :2] = ax[:, None] + sd[:, None] * (ww[:, None] * np.cos(a)[None])[..., None]
    X[..., 2] = g2(X[..., 0], X[..., 1]) + 0.020 + 0.012 * np.sin(a)[None]
    per = 2 * wd * 1.03
    U = np.stack([np.repeat(s_[:, None] * 1.07, m, 1), np.repeat((np.arange(m) / m * per)[None], n, 0)], -1)
    X[0, :, 2] = g2(X[0, :, 0], X[0, :, 1]) - 0.004 + 0.002 * np.sin(a)
    pin = np.zeros((n, m), bool)
    pin[0] = True
    U[..., 0] *= 1.06
    C = Cloth(X, U, (0.0, 0.0), pin, wrap=True, seed=21, noise=0.010, compress=0.18, bend=0.06, wrap_len=per)
    top_ = (np.sin(a) > 0.0)
    def press(X, X0, pin):
        height_collide(lambda x, y: g2(x, y) + 0.003, 0.5)(X, X0, pin)
        # the upper half stays above the lower one
        lowz = X[:, (-np.arange(m)) % m, 2]
        k = top_[None] & (X[..., 2] < lowz + 0.010) & ~pin
        X[..., 2] = np.where(k, lowz + 0.010, X[..., 2])
    C.run(150, iters=10, collide=press, damp=0.92)
    S = np.concatenate([C.X, C.X[:, :1]], 1)
    Us = np.concatenate([U, U[:, :1] + [0, per]], 1)
    S, Us = up2(S, Us, 2)
    N = grid_normals(np.concatenate([S[:, -2:-1], S, S[:, 1:2]], 1))[:, 1:-1]
    ctr = S.mean(1, keepdims=True)
    if ((S - ctr) * N).sum() < 0:
        N = -N
    e = Us[..., 0].max() - Us[..., 0]
    vv = Us[..., 1] / per
    prof = 0.0014 * (e < 0.055) - 0.0013 * np.exp(-((e - 0.055) / 0.0012) ** 2) - 0.0009 * np.exp(-((e - 0.006) / 0.0010) ** 2)
    seam = np.exp(-((vv - 0.42) / 0.006) ** 2) + np.exp(-((vv - 0.39) / 0.006) ** 2)
    S = S + N * (prof - 0.0009 * seam)[..., None]
    conv = -(np.gradient(np.gradient(S[..., 2], axis=0), axis=0) + np.gradient(np.gradient(S[..., 2], axis=1), axis=1))
    cc = np.stack([np.clip(conv * 2500, 0, 0.7) + 0.5 * np.exp(-(e / 0.003) ** 2) + 0.3 * seam, np.clip(1 + np.minimum(conv, 0) * 1200, 0.45, 1), 0 * e, 0 * e], -1)
    put(M, "waxed", grid_part(S, Us, N, cc))
    # inner side of the cuff
    k = 40
    I = S[-k:] - N[-k:] * 0.0028
    put(M, "waxed", grid_part(I, Us[-k:], -N[-k:], cc[-k:] * [1, 0.45, 1, 1]))
    put(M, "waxed", grid_part(np.stack([S[-1], S[-1] * 0.5 + I[-1] * 0.5 - N[-1] * 0 + (S[-1] - S[-4]) * 0.25, I[-1]], 0), np.stack([Us[-1]] * 3, 0), np.stack([N[-1], (S[-1] - S[-4]) / np.linalg.norm(S[-1] - S[-4], axis=-1, keepdims=True), -N[-1]], 0),
                             np.repeat((cc[-1] * [0, 1, 1, 1] + [0.8, 0, 0, 0])[None], 3, 0)))
    # flap with two snaps on the cuff, following the sleeve
    nu, nv = 34, 40
    iu = np.linspace(len(S) - 62, len(S) - 18, nu)
    jv = np.linspace(0.13, 0.41, nv) * (S.shape[1] - 1)
    from scipy.ndimage import map_coordinates
    J, V = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    wid = np.where(V > 0.75, np.sqrt(np.clip(1 - ((V - 0.75) / 0.25) ** 2, 0.02, 1)), 1.0)
    ii = (iu.mean() + J * wid * (iu[-1] - iu[0]) / 2)
    jj = np.repeat(jv[None], nu, 0)
    F = np.stack([map_coordinates(S[..., d], [ii, jj], order=1) for d in range(3)], -1)
    Fn = np.stack([map_coordinates(N[..., d], [ii, jj], order=1) for d in range(3)], -1)
    from scipy.ndimage import gaussian_filter
    F = np.stack([gaussian_filter(F[..., d], 1.6, mode="nearest") for d in range(3)], -1) + Fn * 0.0042
    Uf = np.stack([ii * 0.0021, jj * 0.0021], -1)
    ed = np.minimum(1 - np.abs(J), np.minimum(V, 1 - V) * 2)
    cf = np.stack([np.clip(1 - ed / 0.10, 0, 1) * 0.6 + 0.4 * np.exp(-((ed - 0.2) / 0.05) ** 2), 1 - 0.4 * np.exp(-((ed - 0.2) / 0.04) ** 2), 0 * ed, 0 * ed], -1)
    putall(M, "waxed", sheet(F, Uf, 0.0024, cf))
    snap = lathe([(0.0078, -0.001), (0.0080, 0.0006), (0.0074, 0.0016), (0.0060, 0.0019), (0.0050, 0.0016), (0.0034, 0.0021), (0.0002, 0.0024)], 32)
    for v_ in (0.18, 0.84):
        q = (nu // 2, int(v_ * (nv - 1)))
        put(M, "steel", snap, along(Fn[q] / np.linalg.norm(Fn[q])) @ rot(0, 90, 0), F[q] + Fn[q] * 0.0014)
    return M.save(OUT / f"{name}.dmesh")


PIECES = {"SM_Table": table, "SM_Mug": mug, "SM_Lantern": lantern, "SM_LanternGlass": lantern_glass, "SM_LanternFlame": lantern_flame, "SM_Tumbler": tumbler, "SM_Journal": journal, "SM_JournalOpen": journal_open,
          "SM_Rope": rope_coil, "SM_LogSeat": log_seat, "SM_Firewood": firewood, "SM_FireRing": fire_ring, "SM_FireLogs": fire_logs, "SM_Tent": tent, "SM_Jacket": jacket}

if __name__ == "__main__":
    want = [a for a in sys.argv[1:] if not a.startswith("-")]
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "camp.json"
    for k, fn in PIECES.items():
        if want and not any((w[1:] == k) if w.startswith("=") else (w in k) for w in want):
            continue
        t0 = time.time()
        try:
            r = fn(k)
        except Exception as e:
            import traceback
            traceback.print_exc()
            continue
        print(f"   {time.time() - t0:.1f} s", flush=True)
        rep = json.loads(f.read_text()) if f.exists() else {}
        rep[k] = r
        f.write_text(json.dumps(rep, indent=1))
        torch.cuda.empty_cache()
