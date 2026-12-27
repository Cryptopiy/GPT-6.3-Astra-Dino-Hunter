"""Growth model for trees that become Nanite assemblies (importer types "treepart" and "tree", see Docs/ASSETS.md).

Everything here works in right-handed metres, Z up, trunk base at the origin; export() converts to Unreal.
A tree = base mesh (trunk, roots, limbs, material slot "bark") + nodes (instances of small parts, slot "needles" or "leaves") + bones.

    params = Conifer(height=38, dbh=1.4, ...)          every number is documented in the dataclass below
    tree = grow(params, parts)                         parts: {"name": Part}; see spray() and dead_twig()
    export_tree(tree, "Assets/build/trees/fir_a.dmesh")

For another conifer: make own parts with spray(Spray(...)) and other Conifer numbers (cedar: drooping laterals, upturned limb tips,
scale leaves instead of needles through Spray.needle). For a broadleaf tree reuse Mesh, tube(), trunk(), bones and export_tree(); write
another limb placement and leaf parts.

UV sets of parts:   uv0 needle across/along (wood: around, metres along); uv1 (age: 0 old .. 1 this year's growth, random per shoot);
                    uv2 (kind: 0 needle, 1 live wood, 2 cone, 3 dead wood, 4 moss; 0 at the foot of the part .. 1 at its rim)
UV sets of bark:    uv0 texture; uv1 (height above ground in m, kind: 0 trunk, 1 limb, 2 root, 3 dead limb); uv2 (how much moss wants to grow here, about 0..1.6; radius m)
"""
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh  # noqa: E402


# ---------------------------------------------------------------- small maths
def unit(a):
    a = np.asarray(a, float)
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


def smooth(x, a=0.0, b=1.0):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def direction(az, pitch):
    return np.stack([np.cos(pitch) * np.cos(az), np.cos(pitch) * np.sin(az), np.sin(pitch) * np.ones_like(az)], -1)


def wobble(rng, n, amp, step=3):
    """Smooth random curve through n samples."""
    k = max(2, n // step + 2)
    return np.interp(np.linspace(0, k - 1, n), np.arange(k), rng.normal(0, amp, k))


def frames(P):
    """Tangent, side and up vectors along a polyline without twist."""
    T = unit(np.gradient(P, axis=0))
    up = np.array([0, 0, 1.0]) if abs(T[0, 2]) < 0.95 else np.array([1.0, 0, 0])
    S = np.zeros_like(T)
    S[0] = unit(np.cross(up, T[0]))
    for i in range(1, len(T)):
        s = S[i - 1] - T[i] * (S[i - 1] @ T[i])
        S[i] = unit(s)
    return T, S, np.cross(T, S)


def basis(x, up=(0, 0, 1)):
    """Rotation matrix whose first column is x and whose third column is as close as possible to up."""
    x = unit(x)
    y = np.cross(np.asarray(up, float), x)
    if np.linalg.norm(y) < 1e-4:
        y = np.cross([0, 1.0, 0], x)
    y = unit(y)
    return np.stack([x, y, np.cross(x, y)], -1)


def quat(m):
    """Rotation matrix to (x, y, z, w)."""
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1) * 2
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4]
    else:
        i = int(np.argmax(np.diag(m)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(max(1e-12, 1 + m[i, i] - m[j, j] - m[k, k])) * 2
        q = [0, 0, 0, 0]
        q[i], q[j], q[k], q[3] = s / 4, (m[j, i] + m[i, j]) / s, (m[k, i] + m[i, k]) / s, (m[k, j] - m[j, k]) / s
    return np.array(q)


# ---------------------------------------------------------------- mesh
class Mesh:
    KEYS = ("pos", "nrm", "uv0", "uv1", "uv2", "bi", "bw")

    def __init__(self):
        self.d = {k: [] for k in self.KEYS}
        self.t, self.n = [], 0

    def add(self, pos, nrm, uv0, uv1, uv2, tri, bones=None):
        n = len(pos)
        self.d["pos"].append(np.asarray(pos, np.float32))
        self.d["nrm"].append(np.asarray(nrm, np.float32))
        for k, v in (("uv0", uv0), ("uv1", uv1), ("uv2", uv2)):
            self.d[k].append(np.broadcast_to(np.asarray(v, np.float32), (n, 2)))
        bi, bw = bones if bones else (np.zeros((n, 2)), np.tile([1.0, 0.0], (n, 1)))
        self.d["bi"].append(np.asarray(bi, np.uint16))
        self.d["bw"].append(np.asarray(bw, np.float32))
        self.t.append(np.asarray(tri, np.uint32) + self.n)
        self.n += n

    def get(self, k):
        return np.concatenate(self.d[k])

    @property
    def tri(self):
        return np.concatenate(self.t)


def grid_tris(rows, cols, off=0):
    """Outward triangles (counter-clockwise from outside) of a tube grid whose columns run counter-clockwise."""
    i = np.arange((rows - 1) * cols).reshape(rows - 1, cols)[:, :-1].ravel() + off
    return np.concatenate([np.stack([i, i + 1, i + cols + 1], 1), np.stack([i, i + cols + 1, i + cols], 1)])


MOSS_DIR = np.array([-0.55, -0.83, 0.0]) / np.hypot(0.55, 0.83)


def soft_noise(X, scale, seed):
    """Cheap smooth noise 0..1 at points X (n,3)."""
    rng = np.random.default_rng(seed)
    f = rng.normal(0, 1, (12, 3))
    f = f / np.linalg.norm(f, axis=1, keepdims=True) * rng.uniform(0.6, 1.5, (12, 1)) * 2 * np.pi / scale
    return np.clip(0.5 + np.sin(X @ f.T + rng.uniform(0, 6.28, 12)).sum(-1) / 12 ** 0.5 * 0.42, 0, 1)


def moss_field(X, N, kind, seed=77):
    """Moss climbs from the roots on the damp side and lies on everything that faces up."""
    h = np.maximum(X[..., 2], 0)
    side = np.clip(N @ MOSS_DIR * 0.5 + 0.5, 0, 1)
    big, mid = soft_noise(X, 1.7, seed), soft_noise(X, 0.45, seed + 1)
    climb = np.exp(-np.maximum(h - 0.15, 0) / (0.40 + 3.2 * side ** 2 * (0.35 + 0.9 * big)))
    up = np.clip(N[..., 2], 0, 1) * {0: 0.35, 1: 0.45, 2: 0.85, 3: 0.5}[kind]
    return np.clip(climb * 1.05 + up + (mid - 0.5) * 0.75, 0, 1.6)


def tube(m, P, r, sides, uv1, kind_uv2=None, tile=1.0, reps=1, bones=None, relief=None, close=True, v0=0.0):
    """Round branch along P (n,3) with radii r (n). Texture: reps around, isotropic along."""
    P = np.asarray(P, float)
    r = np.asarray(r, float) * np.ones(len(P))
    T, S, U = frames(P)
    a = np.linspace(0, 2 * np.pi, sides + 1)
    # S x U = -T, so this order runs counter-clockwise seen from outside with rows going along T
    N = np.cos(a)[None, :, None] * S[:, None] + np.sin(a)[None, :, None] * U[:, None]
    ds = np.r_[0, np.linalg.norm(np.diff(P, axis=0), axis=1)]
    v = v0 + np.cumsum(ds * reps / np.maximum(2 * np.pi * r, 2 * np.pi * r.max() * 0.25)) * 1.0
    uv = np.stack(np.broadcast_arrays(a[None] / (2 * np.pi) * reps, v[:, None]), -1)
    rr = r[:, None] * np.ones(sides + 1)
    if relief is not None:
        rr = rr + relief(uv, P[:, None] + N * r[:, None, None])
        rr[:, -1] = rr[:, 0]
    X = P[:, None] + N * rr[..., None]
    X[:, -1] = X[:, 0]
    n = len(P)
    U1 = np.zeros((n, sides + 1, 2))
    U1[:] = np.asarray(uv1, float).reshape((n, 1, 2)) if np.ndim(uv1) == 2 else uv1
    U2 = np.stack([moss_field(X, N, int(U1[0, 0, 1])), rr], -1) if kind_uv2 is None else np.broadcast_to(np.asarray(kind_uv2, float), (n, sides + 1, 2))
    B = None
    if bones is not None:
        B = tuple(np.repeat(np.asarray(b), sides + 1, axis=0) for b in bones)
    tri = grid_tris(n, sides + 1)
    if close:   # flat cap at the tip
        last = (n - 1) * (sides + 1)
        j = np.arange(1, sides - 1)
        tri = np.concatenate([tri, np.stack([np.full_like(j, last), last + j, last + j + 1], 1)])
    m.add(X.reshape(-1, 3), N.reshape(-1, 3), uv.reshape(-1, 2), U1.reshape(-1, 2), U2.reshape(-1, 2), tri, B)
    return N


# ---------------------------------------------------------------- parts
@dataclass
class Spray:
    """A flat fan of twigs. +X from the limb outward, +Z is the upper side."""
    length: float = 0.95         # m, main axis
    laterals: int = 15           # side shoots on the main axis (alternate)
    lateral_len: float = 0.42    # m, longest side shoot
    lateral_yaw: float = 52      # degrees from the axis
    lateral_drop: float = 14     # degrees below the plane at the foot of a side shoot
    gravity: float = 28          # degrees of extra bend along a shoot
    sub_gap: float = 0.042       # m between twigs of the second order
    sub_len: float = 0.105       # m, longest of them
    needle: float = 0.024        # m
    needle_w: float = 0.0021
    density: float = 5.2         # needles per cm of shoot
    keep: float = 1.0            # share of needles that are still there (shade twigs lose them)
    fresh: float = 0.055         # m of new growth at every tip
    ragged: float = 14           # degrees of disorder out of the plane of the fan
    cones: int = 0
    seed: int = 1


@dataclass
class Part:
    mesh: Mesh
    points: np.ndarray           # shoot points, used for snow cushions
    length: float
    snow: Mesh = None


def _needles(m, rng, P, T, S, U, sp, tip_len, rnd, rim):
    """Needles along one shoot. P,T,S,U sampled along it."""
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    L = seg.sum()
    n = max(4, int(L * 100 * sp.density * sp.keep))
    s = (np.arange(n) + rng.random(n)) / n * L
    cum = np.r_[0, np.cumsum(seg)]
    def at(A):
        return np.stack([np.interp(s, cum, A[:, k]) for k in range(3)], -1)
    p, t, a, b = at(P), unit(at(T)), unit(at(S)), unit(at(U))
    near_tip = np.clip((s - (L - tip_len)) / tip_len, 0, 1)
    # Needles stand all around but prefer the sides and the upper face, and close up into a brush at the tip.
    ang = np.arange(n) * 2.39996 + rng.normal(0, 0.35, n)
    c, q = np.cos(ang), np.sin(ang)
    q = np.where(q < 0, q * 0.55, q)
    out = unit(a * c[:, None] + b * q[:, None])
    lean = np.radians(rng.normal(56, 8, n)) * (1 - 0.62 * near_tip ** 1.5)
    d = unit(t * np.cos(lean)[:, None] + out * np.sin(lean)[:, None])
    ln = sp.needle * rng.uniform(0.78, 1.12, n) * (1 - 0.30 * near_tip) * np.clip(0.55 + s / 0.03, 0, 1)
    w = unit(np.cross(d, out) + rng.normal(0, 0.25, (n, 3)))
    face = unit(np.cross(w, d))
    face *= np.sign((face * out).sum(1, keepdims=True) + 1e-9)
    nn = unit(face * 0.62 + out * 0.45 + b * 0.18)
    hw = sp.needle_w * 0.5
    base, tip = p + out * 0.0008, p + d * ln[:, None]
    V = np.stack([base - w * hw * 0.8, base + w * hw * 0.8, tip + w * hw * 0.5, tip - w * hw * 0.5], 1).reshape(-1, 3)
    i = np.arange(n) * 4
    tri = np.concatenate([np.stack([i, i + 1, i + 2], 1), np.stack([i, i + 2, i + 3], 1)])
    uv0 = np.tile([[0, 0], [1, 0], [1, 1], [0, 1.0]], (n, 1))
    r = np.repeat(np.clip(rnd + rng.normal(0, 0.12, n), 0, 1), 4)
    m.add(V, np.repeat(nn, 4, 0), uv0, np.stack([np.repeat(near_tip, 4), r], 1), np.stack([np.zeros(4 * n), np.full(4 * n, rim)], 1), tri)


def _shoot(rng, p0, d0, L, gravity, n):
    """Points of a shoot that starts at p0 along d0 and sinks under its weight."""
    s = np.linspace(0, 1, n)
    az = np.arctan2(d0[1], d0[0]) + wobble(rng, n, 0.05) * s
    pt = np.arcsin(np.clip(d0[2], -1, 1)) - np.radians(gravity) * s ** 1.3
    D = direction(az, np.maximum(pt, -1.45))
    return p0 + np.r_[np.zeros((1, 3)), np.cumsum((D[1:] + D[:-1]) * 0.5 * L / (n - 1), 0)]


def cone(m, rng, p, L=0.075, r=0.019):
    """Hanging cone with rows of scales."""
    rows, sides = 13, 10
    t = np.linspace(0, 1, rows)
    R = r * np.sin(np.pi * np.clip(t * 0.93 + 0.06, 0, 1)) ** 0.6
    a = np.linspace(0, 2 * np.pi, sides + 1)
    X = []
    for k in range(rows):
        bump = 1 + 0.24 * (k % 2) - 0.1 + 0.12 * np.cos(a * 5 + (k // 2) * np.pi)
        X.append(np.stack([np.cos(a) * R[k] * bump, np.sin(a) * R[k] * bump, np.full_like(a, -t[k] * L)], -1))
    X = np.array(X)
    X[:, -1] = X[:, 0]
    N = unit(np.stack([np.cos(a), np.sin(a), np.full_like(a, -0.35)], -1))[None].repeat(rows, 0)
    tri = grid_tris(rows, sides + 1)[:, ::-1]       # rows go down
    uv = np.stack(np.broadcast_arrays(a[None] / 6.283, t[:, None] * 6), -1)
    m.add(p + X.reshape(-1, 3), N.reshape(-1, 3), uv.reshape(-1, 2), (0, rng.random()), (2, 0.8), tri)


def spray(sp: Spray):
    rng = np.random.default_rng(sp.seed)
    m, pts = Mesh(), []

    def grow_shoot(p0, d0, L, order, rnd, rim):
        n = max(4, int(L / 0.045) + 2)
        P = _shoot(rng, p0, d0, L, sp.gravity * (0.55 if order == 0 else 1.0) * min(1, L / 0.25), n)
        T, S, U = frames(P)
        r0 = {0: 0.0044, 1: 0.0021, 2: 0.0011}[order] * (0.6 + 0.4 * L / {0: 0.95, 1: 0.42, 2: 0.1}[order])
        tube(m, P, np.linspace(r0, r0 * 0.35, n), {0: 6, 1: 4, 2: 3}[order], (0, rnd), (1, rim), close=False)
        _needles(m, rng, P, T, S, U, sp, min(sp.fresh * (1.25 if order == 0 else 1), L * 0.6), rnd, rim)
        pts.append(P)
        return P, T, S, U

    P, T, S, U = grow_shoot(np.zeros(3), np.array([1.0, 0, 0.0]), sp.length, 0, rng.random(), 0.6)
    s = np.linspace(0.06, 0.93, sp.laterals) + rng.normal(0, 0.012, sp.laterals)
    for k, sk in enumerate(np.clip(s, 0.03, 0.96)):
        side = 1 if k % 2 else -1
        f = np.interp(sk, [0, 0.22, 0.55, 1], [0.55, 1.0, 0.8, 0.2])
        L = sp.lateral_len * f * rng.uniform(0.78, 1.12)
        i = sk * (len(P) - 1)
        j = int(i)
        p0 = P[j] + (P[min(j + 1, len(P) - 1)] - P[j]) * (i - j)
        yaw = np.radians(sp.lateral_yaw * rng.uniform(0.85, 1.12)) * side
        d0 = unit(T[j] * np.cos(yaw) + S[j] * np.sin(yaw) * 1.0 - np.array([0, 0, np.tan(np.radians(sp.lateral_drop + rng.normal(0, sp.ragged)))]))
        rnd = rng.random()
        Q, TQ, SQ, UQ = grow_shoot(p0, d0, L, 1, rnd, 0.35 + 0.65 * sk)
        for i2, s2 in enumerate(np.arange(0.035, L - 0.02, sp.sub_gap)):
            L2 = sp.sub_len * np.interp(s2 / L, [0, 0.35, 1], [0.55, 1, 0.4]) * rng.uniform(0.7, 1.15)
            j2 = min(int(s2 / L * (len(Q) - 1)), len(Q) - 1)
            y2 = np.radians(rng.normal(48, 9)) * (1 if i2 % 2 else -1)
            d2 = unit(TQ[j2] * np.cos(y2) + SQ[j2] * np.sin(y2) + UQ[j2] * rng.normal(0.02, 0.05 * sp.ragged ** 0.5))
            q0 = Q[0] + (Q[j2] - Q[0]) if j2 else Q[0]
            grow_shoot(q0, d2, L2, 2, np.clip(rnd + rng.normal(0, 0.15), 0, 1), 0.4 + 0.6 * sk)
    for _ in range(sp.cones):
        q = P[int(rng.uniform(0.45, 0.95) * (len(P) - 1))]
        cone(m, rng, q + [0, rng.normal(0, 0.03), -0.004], L=rng.uniform(0.06, 0.085))
    part = Part(m, np.concatenate(pts), sp.length)
    return part


def dead_twig(seed=1, L=0.6, n=7):
    """Bare grey twig for the lower trunk."""
    rng = np.random.default_rng(seed)
    m, pts = Mesh(), []
    def go(p, d, L, r, order):
        k = max(5, int(L / 0.05))
        P = _shoot(rng, p, d, L, 24, k)
        P[1:] += np.cumsum(rng.normal(0, 0.006, (k - 1, 3)), 0)
        tube(m, P, np.linspace(r, r * 0.3, k), 5 - order, (0, rng.random()), (3, 0.5), close=False)
        pts.append(P)
        if order < 2:
            for j in range(n if order == 0 else 3):
                i = int(rng.uniform(0.15, 0.95) * (k - 1))
                T = unit(P[min(i + 1, k - 1)] - P[i - 1 if i else 0])
                y = np.radians(rng.uniform(35, 70)) * rng.choice([-1, 1])
                S = unit(np.cross([0, 0, 1.0], T))
                go(P[i], unit(T * np.cos(y) + S * np.sin(y) + [0, 0, rng.normal(-0.15, 0.2)]), L * rng.uniform(0.18, 0.45), r * 0.45, order + 1)
    go(np.zeros(3), np.array([1.0, 0, 0]), L, 0.0048, 0)
    return Part(m, np.concatenate(pts), L)


def moss_tuft(seed=1, radius=0.075, fronds=85):
    """A cushion of feather moss that sits on bark: +X is the direction away from the surface."""
    rng = np.random.default_rng(seed)
    m, pts = Mesh(), []
    for k in range(fronds):
        q = np.sqrt((k + 0.5) / fronds)
        a = k * 2.39996 + rng.normal(0, 0.2)
        o = np.array([-0.004, np.cos(a) * q * radius, np.sin(a) * q * radius])
        L = rng.uniform(0.022, 0.044) * (1.15 - 0.45 * q)
        d = unit(np.array([1.0, np.cos(a) * q * 1.3, np.sin(a) * q * 1.3]) + rng.normal(0, 0.28, 3))
        n = 7
        s = np.linspace(0, 1, n)
        side = unit(np.cross(d, rng.normal(0, 1, 3)))
        bend = unit(np.cross(side, d))
        P = o + d * (s * L)[:, None] + bend * (s ** 2 * L * rng.uniform(0.1, 0.55))[:, None]
        T = unit(np.gradient(P, axis=0))
        W = np.sin(np.pi * np.clip(s * 0.86 + 0.12, 0, 1)) * L * 0.26
        V, N, U0, U1, tri = [], [], [], [], []
        rnd = rng.random()
        for i in range(n - 1):
            for sg in (-1, 1):
                tip = P[i] + T[i] * W[i] * 0.95 + side * sg * W[i] - bend * W[i] * 0.25
                b = len(V)
                V += [P[i], P[i] + (P[i + 1] - P[i]) * 0.75, tip]
                nn = unit(bend + d * 0.8 + side * sg * 0.3)
                N += [nn] * 3
                U0 += [[0, s[i]], [0, s[i]], [1, s[i]]]
                U1 += [[s[i] * 0.8, rnd], [s[i] * 0.8, rnd], [min(1, s[i] + 0.35), rnd]]
                tri.append([b, b + 1, b + 2] if sg < 0 else [b, b + 2, b + 1])
        m.add(V, N, U0, U1, np.tile([4.0, 0.4 + 0.6 * rng.random()], (len(V), 1)), tri)
        pts.append(P)
    return Part(m, np.concatenate(pts), radius * 2)


def moss_mat(seed=1, w=0.13, h=0.22, fronds=230):
    """A hanging mat of feather moss: +X away from the bark, +Z up the stem. Fronds overlap downwards like shingles."""
    rng = np.random.default_rng(seed)
    m, pts = Mesh(), []
    for k in range(fronds):
        while True:
            y, z = rng.uniform(-1, 1, 2)
            if y * y + (abs(z) ** 1.4) < 1:
                break
        edge = np.hypot(y, z)
        o = np.array([-0.006 + 0.022 * (1 - edge ** 2), y * w, z * h])
        L = rng.uniform(0.035, 0.070) * (1.1 - 0.35 * edge)
        d = unit(np.array([0.75, y * 0.7, -0.35 + 0.4 * z]) + rng.normal(0, 0.30, 3))
        s = np.linspace(0, 1, 7)
        side = unit(np.cross(d, [1.0, 0, 0.3]) + rng.normal(0, 0.35, 3))
        P = o + d * (s * L)[:, None] + np.array([0.1, 0, -1.0]) * (s ** 2 * L * rng.uniform(0.35, 0.95))[:, None]
        T = unit(np.gradient(P, axis=0))
        W = np.sin(np.pi * np.clip(s * 0.86 + 0.12, 0, 1)) * L * 0.23
        V, N, U0, U1, tri = [], [], [], [], []
        rnd = rng.random()
        for i in range(6):
            up = unit(np.cross(T[i], side))
            up = up * np.sign(up[0] + 1e-6)
            for sg in (-1, 1):
                b = len(V)
                V += [P[i], P[i] + (P[i + 1] - P[i]) * 0.8, P[i] + T[i] * W[i] * 0.95 + side * sg * W[i]]
                N += [unit(up + d * 0.7 + side * sg * 0.25)] * 3
                U0 += [[0, s[i]], [0, s[i]], [1, s[i]]]
                U1 += [[0.15 + s[i] * 0.7, rnd], [0.15 + s[i] * 0.7, rnd], [min(1, s[i] + 0.40), rnd]]
                tri.append([b, b + 1, b + 2] if sg < 0 else [b, b + 2, b + 1])
        m.add(V, N, U0, U1, np.tile([4.0, 0.4 + 0.6 * rng.random()], (len(V), 1)), tri)
        pts.append(P)
    return Part(m, np.concatenate(pts), 2 * h)


@dataclass
class Scale:
    """Flat drooping fan of scale leaves (cedar). +X from the limb outward, +Z is the upper side."""
    length: float = 0.80
    laterals: int = 15
    lateral_len: float = 0.40
    yaw: float = 44              # degrees between the axis and a side branchlet
    sub_gap: float = 0.0115      # m between twigs along a branchlet
    sub_len: float = 0.085
    tip_gap: float = 0.0082      # m between the last twigs
    tip_len: float = 0.022
    width: float = 0.0050        # m across a scaly twig
    gravity: float = 48          # degrees a branchlet sinks along its length
    fresh: float = 0.035
    keep: float = 1.0
    seed: int = 1


def scale_spray(sp: Scale):
    rng = np.random.default_rng(sp.seed)
    m, pts = Mesh(), []

    def ribbons(O, D, Side, Up, L, rnd, rim, seg=0.0068, tip=None):
        """Many scaly twigs at once: O, D, Side, Up (n,3), L (n). Edges are notched like overlapping scales."""
        n = len(O)
        k = max(2, int(np.ceil(np.max(L) / seg)))
        s = np.linspace(0, 1, k + 1)
        bend = rng.uniform(0.05, 0.30, n)[:, None] * s ** 2
        C = O[:, None] + D[:, None] * (s * L[:, None])[..., None] - Up[:, None] * (bend * L[:, None])[..., None]
        w = sp.width * 0.5 * (1.0 - 0.45 * s) * np.where(np.arange(k + 1) % 2, 1.25, 0.80)
        w[-1] = sp.width * 0.18
        S = Side[:, None] * w[None, :, None]
        V = np.stack([C - S, C + Up[:, None] * sp.width * 0.22, C + S], 2)            # n, k+1, 3, 3
        N = np.stack([unit(Up - Side * 0.55), Up, unit(Up + Side * 0.55)], 1)[:, None].repeat(k + 1, 1)
        age = np.clip((s * L[:, None] - (L[:, None] - sp.fresh)) / sp.fresh, 0, 1) * (1 if tip is None else tip[:, None])
        i = np.arange(k)[:, None] * 3 + np.arange(2)[None]
        i = i.ravel()
        T = np.concatenate([np.stack([i, i + 3, i + 1], 1), np.stack([i + 1, i + 3, i + 4], 1)])
        T = (T[None] + (np.arange(n) * 3 * (k + 1))[:, None, None]).reshape(-1, 3)
        # winding: seen from Up
        q = V.reshape(-1, 3)
        f = np.cross(q[T[0, 1]] - q[T[0, 0]], q[T[0, 2]] - q[T[0, 0]])
        if f @ Up[0] < 0:
            T = T[:, ::-1]
        e = lambda x: np.repeat(np.broadcast_to(x, (n, k + 1))[..., None], 3, 2).reshape(-1)
        m.add(q, N.reshape(-1, 3), np.stack([np.tile([0, 0.5, 1], n * (k + 1)), e(0.35 + 0.65 * s[None])], 1),
              np.stack([e(age), e(np.clip(rnd[:, None], 0, 1))], 1), np.stack([np.zeros(len(q)), e(np.asarray(rim)[:, None] * np.ones((n, 1)))], 1), T)

    def branchlet(p0, d0, up0, L, rnd, rim):
        n = max(5, int(L / 0.03) + 2)
        P = _shoot(rng, p0, d0, L, sp.gravity * min(1.2, L / 0.3), n)
        T, S, U = frames(P)
        if U[0] @ up0 < 0:
            S, U = -S, -U
        tube(m, P, np.linspace(0.0016, 0.0007, n) * (0.7 + 0.8 * L), 4, (0, rnd), (1, rim), close=False)
        pts.append(P)
        x = np.arange(0.012, L, sp.sub_gap)
        x = x[rng.random(len(x)) < sp.keep]
        s = x / L
        g = np.linspace(0, 1, n)
        at = lambda A: np.stack([np.interp(s, g, A[:, q]) for q in range(3)], -1)
        o, t, a, u = at(P), unit(at(T)), unit(at(S)), unit(at(U))
        sd = np.where(np.arange(len(x)) % 2, 1.0, -1.0)
        yaw = np.radians(rng.normal(40, 6, len(x)))
        d = unit(t * np.cos(yaw)[:, None] + a * (np.sin(yaw) * sd)[:, None] + u * rng.normal(-0.04, 0.10, len(x))[:, None])
        l = sp.sub_len * np.interp(s, [0, 0.25, 0.7, 1], [0.55, 1, 0.72, 0.22]) * np.clip(L / 0.30, 0.45, 1.2) * rng.uniform(0.75, 1.15, len(x))
        b = unit(np.cross(u, d))
        r = np.clip(rnd + rng.normal(0, 0.13, len(x)), 0, 1)
        ribbons(o, d, b, unit(np.cross(d, b)), l, r, np.full(len(x), rim))
        # last order, along every twig
        O, D, B, Up, Ln, R, Tip = [], [], [], [], [], [], []
        for i in range(len(x)):
            y = np.arange(0.007, l[i] - 0.004, sp.tip_gap)
            if not len(y):
                continue
            q = np.where(np.arange(len(y)) % 2, 1.0, -1.0)
            aa = np.radians(rng.normal(36, 5, len(y)))
            uu = unit(np.cross(d[i], b[i]))
            dd = unit(d[i] * np.cos(aa)[:, None] + b[i] * (np.sin(aa) * q)[:, None] + uu * rng.normal(-0.06, 0.08, len(y))[:, None])
            O.append(o[i] + d[i] * y[:, None] - uu * (0.17 * (y / l[i]) ** 2 * l[i])[:, None])
            D.append(dd)
            bb = unit(np.cross(uu, dd))
            B.append(bb)
            Up.append(unit(np.cross(dd, bb)))
            Ln.append(sp.tip_len * np.interp(y / l[i], [0, 0.4, 1], [0.7, 1, 0.45]) * rng.uniform(0.75, 1.2, len(y)))
            R.append(np.clip(r[i] + rng.normal(0, 0.1, len(y)), 0, 1))
            Tip.append(0.35 + 0.65 * y / l[i])
        if O:
            O = np.concatenate(O)
            ribbons(O, np.concatenate(D), np.concatenate(B), np.concatenate(Up), np.concatenate(Ln), np.concatenate(R), np.full(len(O), rim), seg=0.0085, tip=np.concatenate(Tip))

    n = max(8, int(sp.length / 0.05))
    P = _shoot(rng, np.zeros(3), np.array([1.0, 0, 0]), sp.length, sp.gravity * 0.45, n)
    T, S, U = frames(P)
    tube(m, P, np.linspace(0.0046, 0.0012, n) * (0.5 + 0.5 * sp.length / 0.8), 6, (0, rng.random()), (1, 0.5), close=False)
    pts.append(P)
    for k, s in enumerate(np.linspace(0.05, 0.97, sp.laterals) + rng.normal(0, 0.010, sp.laterals)):
        s = np.clip(s, 0.02, 0.985)
        i = min(int(s * (n - 1)), n - 2)
        q = s * (n - 1) - i
        o = P[i] * (1 - q) + P[i + 1] * q
        sd = 1 if k % 2 else -1
        yaw = np.radians(sp.yaw * rng.uniform(0.8, 1.15))
        L = sp.lateral_len * np.interp(s, [0, 0.2, 0.55, 1], [0.55, 1, 0.85, 0.35]) * rng.uniform(0.8, 1.15)
        d = unit(T[i] * np.cos(yaw) + S[i] * np.sin(yaw) * sd + U[i] * rng.normal(-0.10, 0.10))
        branchlet(o, d, U[i], L, rng.random(), 0.35 + 0.65 * s)
    branchlet(P[-1], T[-1], U[-1], sp.lateral_len * 0.42, rng.random(), 1.0)
    return Part(m, np.concatenate(pts), sp.length)


def place_moss(t, name, count, rng, limit=0.62, top=3.6, cover=170, size=(0.6, 1.45), hang=False):
    """Moss cushions on trunk foot and roots where the moss field is strong."""
    X, N, M, tri = t.base.get("pos").astype(float), t.base.get("nrm").astype(float), t.base.get("uv2")[:, 0], t.base.tri
    kind = t.base.get("uv1")[:, 1]
    c = X[tri].mean(1)
    area = np.linalg.norm(np.cross(X[tri[:, 1]] - X[tri[:, 0]], X[tri[:, 2]] - X[tri[:, 0]]), axis=1)
    w = area * np.clip((M[tri].mean(1) - limit) * 2.5, 0, 1) * (c[:, 2] > -0.02) * (c[:, 2] < top) * ((kind[tri[:, 0]] == 0) | (kind[tri[:, 0]] == 2))
    onroot = kind[tri[:, 0]] == 2
    if cover > 200:           # old trees: roots keep their shape, small cushions sit on them
        w = w * np.where(onroot, 0.42, 1.0)
    if hang:
        w = w * ~onroot
    if w.sum() < 0.02:
        return
    count = int(min(count, w.sum() / 2 * cover))
    for i in rng.choice(len(tri), count, p=w / w.sum()):
        n = unit(N[tri[i]].mean(0) + rng.normal(0, 0.12, 3))
        t.node_part.append(t.parts.index(name))
        t.node_m.append((basis(n, [0, 0, 1.0] if hang else rng.normal(0, 1, 3)), c[i] - n * 0.004, float(rng.uniform(*size) * (0.55 if onroot[i] and cover > 200 else 1.0))))
        t.node_bone.append(0)


def snow_cushion(part, thick=0.05, cell=0.013, spread=0.013, seed=1):
    """Snow that rests on a spray: clumps along the twigs, needles free between them and at the tips."""
    fine = float(np.clip(part.length / 0.9, 0.5, 1.0))
    cell, spread = cell * fine, spread * fine
    rng = np.random.default_rng(seed)
    pt = part.points
    lo, hi = pt[:, :2].min(0) - 0.09, pt[:, :2].max(0) + 0.09
    nx, ny = np.ceil((hi - lo) / cell).astype(int) + 1
    gx, gy = lo[0] + np.arange(nx) * cell, lo[1] + np.arange(ny) * cell
    W, Z = np.zeros((nx, ny)), np.zeros((nx, ny))
    ix, iy = ((pt[:, :2] - lo) / cell).T
    R = 3
    for a in range(-R, R + 1):
        for b in range(-R, R + 1):
            i, j = np.round(ix).astype(int) + a, np.round(iy).astype(int) + b
            ok = (i >= 0) & (i < nx) & (j >= 0) & (j < ny)
            g = np.exp(-(((i - ix) ** 2 + (j - iy) ** 2) * cell ** 2) / (2 * spread ** 2))
            np.add.at(W, (i[ok], j[ok]), g[ok])
            np.add.at(Z, (i[ok], j[ok]), (g * pt[:, 2])[ok])
    z = Z / np.maximum(W, 1e-6)
    k = np.zeros((nx, ny))
    x, y = np.meshgrid(gx, gy, indexing="ij")
    for _ in range(24):
        f = rng.normal(0, 38 / fine, 2)
        k += np.sin(x * f[0] + y * f[1] + rng.uniform(0, 6.28)) / 24 ** 0.5
    # the outermost centimetres bend and shed their snow
    d = np.hypot(x - pt[:, 0].mean(), y - pt[:, 1].mean())
    rim = np.clip(d / max(np.percentile(np.hypot(*(pt[:, :2] - pt[:, :2].mean(0)).T), 92), 1e-3), 0, 1.3)
    M = smooth(np.minimum(W / np.percentile(W[W > 0.2], 75), 1.15) + k * 0.42 - 0.30 * rim ** 3, 0.68, 1.10)
    M[[0, -1]] = 0
    M[:, [0, -1]] = 0
    inside = M > 0.02
    top = z + thick * M ** 0.6 * np.clip(0.75 + 0.45 * k, 0.25, 1.7) + 0.004
    bot = z - 0.012 * M
    m = Mesh()
    def sheet(H, up):
        gxx, gyy = np.gradient(H, cell)
        N = unit(np.stack([-gxx, -gyy, np.ones_like(H)], -1)) * (1 if up else -1)
        idx = -np.ones((nx, ny), int)
        cellok = inside[:-1, :-1] | inside[1:, :-1] | inside[:-1, 1:] | inside[1:, 1:]
        use = np.zeros((nx, ny), bool)
        for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
            use[a:nx - 1 + a, b:ny - 1 + b] |= cellok
        idx[use] = np.arange(use.sum())
        i, j = np.nonzero(cellok)
        A, B, C, D = idx[i, j], idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1]
        tri = np.concatenate([np.stack([A, B, C], 1), np.stack([A, C, D], 1)])
        if not up:
            tri = tri[:, ::-1]
        V = np.stack([px[use], py[use], H[use]], 1)
        m.add(V, N[use], V[:, :2], (0, 0.5), (0, 0), tri)
    edge = np.where(inside, 0, 1)
    top = np.where(edge, z, top)
    bot = np.where(edge, z, bot)
    # outside of the mask both sheets meet at the height of the nearest twig; the seam is drawn in to the edge of the clump
    px, py, cnt = np.zeros_like(x), np.zeros_like(y), np.zeros_like(x)
    pad = np.pad(inside, 1)
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            q = pad[1 + a:nx + 1 + a, 1 + b:ny + 1 + b]
            px += q * (x + a * cell); py += q * (y + b * cell); cnt += q
    w = np.where(inside | (cnt == 0), 0, 0.72)
    px, py = x + w * (px / np.maximum(cnt, 1) - x), y + w * (py / np.maximum(cnt, 1) - y)
    sheet(top, True)
    sheet(bot, False)
    part.snow = m
    return m


# ---------------------------------------------------------------- trees
@dataclass
class Conifer:
    seed: int = 1
    edge_limbs: tuple = ()       # low green whorls on the sunlit side of a forest opening
    height: float = 38.0          # m
    dbh: float = 1.3              # m, trunk diameter at 1.3 m
    crown_base: float = 0.33      # share of the height below the first living limb
    crown_radius: float = 5.4     # m, longest living limbs, measured horizontally
    crown_shape: float = 0.85     # exponent of the cone: <1 round, >1 slim top
    crown_full: float = 0.62      # share of the crown (from the top) after which it no longer widens
    whorl_gap: tuple = (0.55, 0.90)   # m between whorls, at the top and at the bottom of the crown
    whorl_n: tuple = (3, 5)       # limbs in a whorl
    internodal: float = 0.35      # chance of an extra limb between whorls
    pitch: tuple = (48, 6, -20)   # degrees above the horizon at the top, middle and bottom of the crown
    droop: tuple = (6, 30)        # degrees a limb sinks along its length, top and bottom
    upturn: float = 26            # degrees the last part of a limb rises again
    limb_r: float = 0.0072        # limb radius at the trunk per metre of length (plus 6 mm)
    light: float = 40             # degrees, direction of the light: limbs there are longer
    asym: float = 0.22            # strength of that
    irregular: float = 0.24       # random spread of limb length
    gaps: float = 0.06            # share of missing limbs
    bare: tuple = (0.04, 0.40)    # share of a limb next to the trunk without foliage, top and bottom
    spray_gap: float = 0.40       # m between sprays along a limb (alternating sides)
    spray_yaw: tuple = (46, 66)   # degrees between limb and spray
    hang: tuple = (10, 42)        # degrees a spray hangs below its limb, top and bottom
    spray_scale: tuple = (0.75, 1.32)
    sprays: tuple = ()            # names of parts from large to small
    shade_spray: str = ""         # sparse part near the trunk
    cone_spray: str = ""          # replaces some sprays in the upper half
    dead: str = ""                # part for bare lower twigs
    dead_from: float = 0.10       # share of the height where dead limbs begin
    dead_n: int = 34
    moss: str = ""                # part for moss cushions at the foot
    moss_n: int = 260             # at most so many
    broken_top: float = 0.0       # m missing from the top; a side limb takes over
    lean: float = 0.012           # sideways shift of the top per metre of height
    taper: float = 0.85           # exponent of the trunk: 1 cone, <1 fuller stem
    flutes: int = 7               # root flares around the foot
    flare: float = 0.95           # how far they stand out, in trunk radii
    flare_h: float = 1.05         # m, height over which they fade
    roots: int = 6                # separate roots that dive into the ground
    root_len: tuple = (1.0, 2.6)
    bark_reps: int = 0            # texture tiles around the foot; 0: one per 1.2 metres
    relief: float = 0.075         # bark relief in trunk radii
    sides: tuple = (256, 64, 16)  # around the trunk near the ground, above 7 m, above 60 percent of the height
    trunk_bones: int = 8
    # Old trees with a buttressed foot (old_trunk() instead of trunk()); 0 keeps the simple stem.
    butt: float = 0.0             # widening of the whole foot at the ground, in trunk radii
    butt_h: float = 1.1           # m, height over which it fades
    ridges: int = 0               # shallow flutes that run up the stem
    ridge: float = 0.07           # their depth in trunk radii
    ridge_h: float = 7.0          # m, height over which they fade
    root_r: float = 0.17          # radius of a root at the foot, in trunk radii
    moss_side: float = 1.0        # how high the moss climbs on the damp side
    moss_relief: float = 0.030    # m, thickness of the moss mat
    moss_mat: str = ""            # part for large hanging mats
    moss_mat_n: int = 0
    root_min: float = 0.55        # m, foot of the ridge from which roots start


@dataclass
class Tree:
    p: Conifer
    base: Mesh
    parts: list
    node_part: list = field(default_factory=list)
    node_m: list = field(default_factory=list)       # (R 3x3, position, scale)
    node_bone: list = field(default_factory=list)
    bones: list = field(default_factory=list)        # (name, parent, position, x axis)
    limbs: list = field(default_factory=list)        # (points, radii, dead, bones)


class Relief:
    """Reads the bark height map so that the geometry matches the texture."""
    def __init__(self, png):
        import cv2
        im = cv2.imread(str(png))
        self.h = cv2.GaussianBlur(cv2.resize(im[..., 0], (512, 512), interpolation=cv2.INTER_AREA), (0, 0), 1.2).astype(float) / 255

    def __call__(self, uv):
        x, y = (uv[..., 0] % 1) * 512, ((1 - uv[..., 1]) % 1) * 512
        i, j = np.floor(x).astype(int), np.floor(y).astype(int)
        fx, fy = x - i, y - j
        H = lambda a, b: self.h[b % 512, a % 512]
        return (H(i, j) * (1 - fx) + H(i + 1, j) * fx) * (1 - fy) + (H(i, j + 1) * (1 - fx) + H(i + 1, j + 1) * fx) * fy


def trunk_curve(p, rng):
    """Centre line and radius as functions of the height."""
    top = p.height - p.broken_top
    k = 9
    zs = np.linspace(0, p.height, k)
    a = rng.uniform(0, 6.28)
    off = np.outer((zs / p.height) ** 1.4, [np.cos(a), np.sin(a)]) * p.lean * p.height + np.cumsum(rng.normal(0, 0.0035 * p.height ** 0.5, (k, 2)), 0) * (zs / p.height)[:, None]
    fine = np.linspace(0, p.height, 200)
    ker = np.ones(25) / 25
    sm = np.stack([np.convolve(np.pad(np.interp(fine, zs, off[:, i]), 12, "edge"), ker, "valid") for i in (0, 1)], 1)
    sm -= sm[0]
    def centre(z):
        z = np.asarray(z, float)
        return np.stack([np.interp(z, fine, sm[:, 0]), np.interp(z, fine, sm[:, 1]), z], -1)
    r13 = p.dbh / 2
    def radius(z):
        t = np.clip(np.asarray(z, float) / p.height, 0, 1)
        return r13 * np.maximum((1 - t) / (1 - 1.3 / p.height), 0) ** p.taper + 0.004
    return centre, radius, top


def trunk(m, p, rng, centre, radius, top, relief):
    lob = np.sort((np.arange(p.flutes) + rng.uniform(-0.3, 0.3, p.flutes)) * 2 * np.pi / max(1, p.flutes) + rng.uniform(0, 6.28))
    amp = rng.uniform(0.45, 1.0, p.flutes) * p.flare
    wid = rng.uniform(0.19, 0.33, p.flutes)
    hgt = rng.uniform(0.6, 1.25, p.flutes) * p.flare_h
    reps = p.bark_reps or max(1, int(round(np.pi * p.dbh * 0.82)))
    r0 = float(radius(1.3))
    ph = rng.uniform(0, 6.28, 6)

    def macro(z, a):
        """Radius without bark. Works on arrays that broadcast."""
        r = radius(np.maximum(z, 0)) * np.ones(np.broadcast_shapes(np.shape(z), np.shape(a)))
        up = np.exp(-np.maximum(z, 0) / max(0.3, p.height * 0.12))
        for q in range(3):
            r = r * (1 + 0.028 * up * np.sin(a * (3 + q * 2) + ph[q] + z * 0.35 * (q - 1)))
        for c, A, w, h in zip(lob, amp, wid, hgt):
            d = np.angle(np.exp(1j * (a - c - 0.12 * np.sin(z * 1.7 + c))))
            zz = np.maximum(z, 0)
            grow = np.exp(-(zz / h) ** 0.9) + np.clip(-z, 0, 1) * 1.1
            r = r + r0 * A * grow * np.exp(-(d / (w * (1 + zz / h * 0.35))) ** 2)
        return r

    z, zs = -0.9, []
    while z < top:
        zs.append(z)
        z += np.interp(z, [0, 2.5, 7, 7.01, 0.6 * p.height, p.height], [0.022, 0.026, 0.05, 0.11, 0.2, 0.3]) * np.clip(p.dbh / 1.1, 0.3, 1)
    zs = np.array(zs + [top])
    bands = [zs < min(7.0, p.height * 0.3), zs < 0.6 * p.height, zs <= top]
    side = np.select([bands[0], bands[1]], [p.sides[0], p.sides[1]], p.sides[2])
    dz = np.r_[0, np.diff(zs)]
    # The texture shrinks with the stem so that thin wood carries finer bark.
    vv = np.cumsum(dz * reps / (2 * np.pi * radius(np.maximum(zs, 0)) * 1.0 + 0.10))
    bz = np.linspace(0, p.height, p.trunk_bones + 1)[:-1]
    start, tris, X, N, UV, Z, RR = [], [], [], [], [], [], []
    count = 0
    for i, zi in enumerate(zs):
        n = side[i]
        a = np.linspace(0, 2 * np.pi, n + 1)
        r = macro(zi, a)
        e = 0.01
        dra, drz = (macro(zi, a + e) - macro(zi, a - e)) / (2 * e), (macro(zi + 0.03, a) - macro(zi - 0.03, a)) / 0.06
        rad, tan = np.stack([np.cos(a), np.sin(a), 0 * a], -1), np.stack([-np.sin(a), np.cos(a), 0 * a], -1)
        nn = unit(rad * r[:, None] - tan * dra[:, None] - np.array([0, 0, 1.0]) * (drz * r)[:, None])
        uv = np.stack([a / (2 * np.pi) * reps, np.full(n + 1, vv[i])], -1)
        depth = p.relief * radius(max(zi, 0)) * (1.0 if n == p.sides[0] else 0.7)
        d = (relief(uv) - 0.72) * depth if relief else 0 * a
        d[-1] = d[0]
        x = centre(max(zi, 0)) * [1, 1, 0] + [0, 0, zi] + rad * r[:, None] + nn * d[:, None]
        x[-1] = x[0]
        start.append(count)
        count += n + 1
        X.append(x); N.append(nn); UV.append(uv); Z.append(np.full(n + 1, zi)); RR.append(r)
        if i:
            n0, s0, s1 = side[i - 1], start[i - 1], start[i]
            if n0 == n:
                j = np.arange(n)
                tris += [np.stack([s0 + j, s0 + j + 1, s1 + j + 1], 1), np.stack([s0 + j, s1 + j + 1, s1 + j], 1)]
            else:
                f = n0 // n
                j = np.arange(n0)
                c = (j + f // 2) // f
                tris.append(np.stack([s0 + j, s0 + j + 1, s1 + c], 1))
                k = np.arange(n)
                tris.append(np.stack([s1 + k, s0 + k * f + f - f // 2, s1 + k + 1], 1))
    n = side[-1]
    X.append(centre(top)[None] + [0, 0, 0.02 if p.broken_top == 0 else -0.05]); N.append(np.array([[0, 0, 1.0]])); UV.append(np.array([[0.5, vv[-1]]])); Z.append(np.array([top])); RR.append(np.array([0.01]))
    j = np.arange(n)
    tris.append(np.stack([start[-1] + j, start[-1] + j + 1, np.full(n, count)], 1))
    Z = np.concatenate(Z)
    X, N = np.concatenate(X), np.concatenate(N)
    f = np.interp(np.maximum(Z, 0), bz, np.arange(len(bz)))
    i0 = np.minimum(f.astype(int), len(bz) - 1)
    i1 = np.minimum(i0 + 1, len(bz) - 1)
    w = f - i0
    m.add(X, N, np.concatenate(UV), np.stack([Z, np.zeros_like(Z)], 1), np.stack([moss_field(X, N, 0), np.concatenate(RR)], 1), np.concatenate(tris),
          (np.stack([i0, i1], 1), np.stack([1 - w, w], 1)))

    # Separate roots leave the flares and sink into the ground.
    order = np.argsort(-amp)[:p.roots]
    for c, A in zip(lob[order], amp[order]):
        L = rng.uniform(*p.root_len) * min(1, p.dbh)
        n = max(8, int(L / 0.05))
        s = np.linspace(0, 1, n)
        az = c + wobble(rng, n, 0.22, 7) * s
        ro = r0 * (0.75 + 0.45 * A) + s * L
        zz = 0.16 * p.dbh * (1 - s) ** 1.2 * A - 0.05 * s - 0.40 * s ** 2.6 + wobble(rng, n, 0.015, 6) * s
        P = np.stack([np.cos(az) * ro, np.sin(az) * ro, zz], -1)
        r = (0.17 * p.dbh * (0.6 + 0.4 * A)) * (1 - s * 0.72)
        rel = (lambda uv, X, r=r: (relief(uv) - 0.7) * 0.16 * r[:, None]) if relief else None
        tube(m, P, r, 40, np.stack([np.maximum(P[:, 2], 0), np.full(n, 2.0)], 1), reps=1, relief=rel, bones=(np.zeros((n, 2)), np.tile([1.0, 0], (n, 1))))
    return bz


def moss_old(X, N, kind, damp, seed=77):
    """Moss of an old foot: closed on roots and ridges, patches on the damp side up to several metres, bare bark on the dry side."""
    h = np.maximum(X[..., 2], 0)
    side = np.clip(N @ MOSS_DIR * 0.6 + 0.45, 0, 1)
    big, mid, small = soft_noise(X * [1, 1, 0.45], 1.5, seed), soft_noise(X * [1, 1, 0.5], 0.42, seed + 1), soft_noise(X, 0.16, seed + 2)
    climb = np.exp(-np.maximum(h - 0.12, 0) / (0.22 + damp * 3.4 * side ** 1.8 * (0.25 + 1.0 * big)))
    up = smooth(N[..., 2], 0.02, 0.62)
    base = {0: 0.55, 1: 0.45, 2: 0.52, 3: 0.4}[kind] * up * np.exp(-h / (2.2 if kind == 0 else 30))
    return np.clip(climb * (0.22 + 0.66 * side) + base * (0.55 + 0.6 * side) + (mid - 0.5) * 0.95 + (big - 0.5) * 0.65 + (small - 0.5) * 0.25, 0, 1.6)


def old_trunk(m, p, rng, centre, radius, top, relief):
    """Stem of an old tree: the foot widens into buttresses, every buttress runs out into roots that follow the ground and dive.
    Rows are dense near the ground; v of the texture follows the slope of each column, so bark is not stretched on the flares."""
    k = p.flutes
    lob = np.sort((np.arange(k) + rng.uniform(-0.32, 0.32, k)) * 2 * np.pi / k + rng.uniform(0, 6.28))
    amp = rng.uniform(0.45, 1.0, k) * p.flare
    wid = rng.uniform(0.16, 0.30, k) * 7 / max(k, 5)
    hgt = rng.uniform(0.65, 1.3, k) * p.flare_h
    rid = (np.arange(max(p.ridges, 1)) + rng.uniform(-0.3, 0.3, max(p.ridges, 1))) * 2 * np.pi / max(p.ridges, 1)
    rdep = rng.uniform(0.35, 1.0, len(rid)) * (p.ridge if p.ridges else 0)
    rwid = rng.uniform(0.30, 0.55, len(rid)) * np.pi / len(rid)
    rtop = rng.uniform(0.5, 1.4, len(rid)) * p.ridge_h
    r0 = float(radius(1.3))
    ph = rng.uniform(0, 6.28, 6)

    def macro(z, a):
        z, a = np.broadcast_arrays(np.asarray(z, float), np.asarray(a, float))
        zz = np.maximum(z, 0)
        r = radius(zz)
        up = np.exp(-zz / max(0.3, p.height * 0.12))
        for q in range(3):
            r = r * (1 + 0.030 * up * np.sin(a * (3 + q * 2) + ph[q] + z * 0.35 * (q - 1)))
        r = r + r0 * p.butt * np.exp(-(zz / p.butt_h) ** 0.85) * (1 + 0.12 * np.sin(2 * a + ph[3]))
        twist = 0.10 * np.sin(z * 0.55 + ph[4]) + 0.02 * z
        for c, A, w, t in zip(rid, rdep, rwid, rtop):
            d = np.angle(np.exp(1j * (a - c - twist - 0.05 * np.sin(z * 1.3 + c * 5))))
            r = r - r0 * A * np.exp(-(zz / t) ** 1.6) * np.exp(-(d / w) ** 2)
        for c, A, w, h in zip(lob, amp, wid, hgt):
            d = np.angle(np.exp(1j * (a - c - 0.10 * np.sin(z * 1.7 + c))))
            grow = np.exp(-(zz / h) ** 0.82)
            r = r + r0 * A * grow * np.exp(-np.abs(d / (w * (1 + zz / h * 0.55))) ** 1.7)
        return r + np.clip(-z, 0, 1) * r0 * 0.25

    reps = p.bark_reps or max(1, int(round(np.pi * p.dbh * 0.70)))
    z, zs = -0.8, []
    while z < top:
        zs.append(z)
        z += np.interp(z, [-0.8, -0.1, 0.0, 0.5, 1.6, 7, 7.01, 0.6 * p.height, p.height], [0.08, 0.022, 0.018, 0.022, 0.034, 0.070, 0.16, 0.25, 0.35])
    zs = np.array(zs + [top])
    n_low = int((zs < min(7.0, p.height * 0.3)).sum())
    bz = np.linspace(0, p.height, p.trunk_bones + 1)[:-1]
    n = p.sides[0]
    a = np.linspace(0, 2 * np.pi, n + 1)
    zl = zs[:n_low + 1]
    Zg, Ag = np.meshgrid(zl, a, indexing="ij")
    R = macro(Zg, Ag)
    drz = np.gradient(R, zl, axis=0)
    dra = np.gradient(R, a, axis=1)
    dra[:, 0] = dra[:, -1] = (R[:, 1] - R[:, -2]) / (2 * a[1])
    rad = np.stack([np.cos(Ag), np.sin(Ag), 0 * Ag], -1)
    tan = np.stack([-np.sin(Ag), np.cos(Ag), 0 * Ag], -1)
    N = unit(rad * R[..., None] - tan * dra[..., None] - np.array([0, 0, 1.0]) * (drz * R)[..., None])
    step = np.sqrt(1 + np.clip(drz, -3, 0) ** 2)
    dz = np.gradient(zl)
    per = reps / (2 * np.pi * (r0 * 1.12))
    L = np.cumsum((step * dz[:, None])[::-1], 0)[::-1] * per
    L = L[-1:] - L                                   # 0 at the upper border, falls downwards
    UV = np.stack([Ag / (2 * np.pi) * reps, L], -1)
    C = centre(np.maximum(zl, 0)) * [1, 1, 0]
    X = C[:, None] + rad * R[..., None] + np.array([0, 0, 1.0]) * Zg[..., None]
    M = moss_old(X, N, 0, p.moss_side)
    depth = p.relief * radius(np.maximum(zl, 0))[:, None]
    bark = (relief(UV) - 0.72) * depth if relief else 0 * Ag
    mat = smooth(M, 0.62, 1.05)
    lump = soft_noise(X, 0.11, 5) * 0.5 + soft_noise(X, 0.045, 6) * 0.5
    D = bark * (1 - 0.8 * mat) + mat * p.moss_relief * (0.45 + 1.1 * lump)
    X = X + N * D[..., None]
    X[:, -1], M[:, -1], N[:, -1] = X[:, 0], M[:, 0], N[:, 0]

    def weights(Z):
        f = np.interp(np.maximum(Z, 0), bz, np.arange(len(bz)))
        i0 = np.minimum(f.astype(int), len(bz) - 1)
        i1 = np.minimum(i0 + 1, len(bz) - 1)
        return np.stack([i0, i1], 1), np.stack([1 - (f - i0), f - i0], 1)
    rows = len(zl)
    m.add(X.reshape(-1, 3), N.reshape(-1, 3), UV.reshape(-1, 2), np.stack([Zg.ravel(), 0 * Zg.ravel()], 1), np.stack([M.ravel(), R.ravel()], 1),
          grid_tris(rows, n + 1), weights(Zg.ravel()))

    # Upper stem: coarser rings that start inside the lower part.
    zu = zs[n_low - 1:]
    nu = p.sides[1]
    au = np.linspace(0, 2 * np.pi, nu + 1)
    Zu, Au = np.meshgrid(zu, au, indexing="ij")
    Ru = macro(Zu, Au)
    vv = np.cumsum(np.r_[0, np.diff(zu)] * reps / (2 * np.pi * radius(zu) + 0.10))
    UVu = np.stack([Au / (2 * np.pi) * reps, np.repeat(vv[:, None], nu + 1, 1)], -1)
    radu = np.stack([np.cos(Au), np.sin(Au), 0 * Au], -1)
    dd = (relief(UVu) - 0.72) * p.relief * 0.7 * radius(zu)[:, None] if relief else 0 * Au
    fade = smooth(np.arange(len(zu)), 0, 3)[:, None]
    Xu = (centre(zu) * [1, 1, 0])[:, None] + radu * (Ru + dd * fade - 0.006 * (1 - fade))[..., None] + np.array([0, 0, 1.0]) * Zu[..., None]
    Xu[:, -1] = Xu[:, 0]
    tri = grid_tris(len(zu), nu + 1)
    last = (len(zu) - 1) * (nu + 1)
    j = np.arange(1, nu - 1)
    tri = np.concatenate([tri, np.stack([np.full_like(j, last), last + j, last + j + 1], 1)])
    m.add(Xu.reshape(-1, 3), radu.reshape(-1, 3), UVu.reshape(-1, 2), np.stack([Zu.ravel(), 0 * Zu.ravel()], 1),
          np.stack([moss_old(Xu, radu, 0, p.moss_side).ravel(), Ru.ravel()], 1), tri, weights(Zu.ravel()))

    # Roots: they lie on the ridge of a buttress, leave it at its toe, wander over the ground, fork and dive.
    def root(P, r, reps_r=1):
        nn = len(P)
        kind = np.stack([np.maximum(P[:, 2], 0), np.full(nn, 2.0)], 1)
        rel = (lambda uv, Q, r=r: (relief(uv) - 0.7) * 0.20 * r[:, None]) if relief else None
        b = len(m.d["pos"])
        tube(m, P, r, 28 if r.max() > 0.08 else 14, kind, reps=reps_r, relief=rel, bones=(np.zeros((nn, 2)), np.tile([1.0, 0], (nn, 1))))
        Q, Nq = m.d["pos"][b].astype(float), m.d["nrm"][b].astype(float)
        f = moss_old(Q, Nq, 2, p.moss_side)
        mt = smooth(f, 0.62, 1.05) * np.repeat(np.clip(r / 0.08, 0.2, 1), len(Q) // nn)
        m.d["pos"][b] = (Q + Nq * (mt * p.moss_relief * 0.8 * (0.4 + 1.2 * soft_noise(Q, 0.06, 8)))[:, None]).astype(np.float32)
        u2 = np.array(m.d["uv2"][b])
        u2[:, 0] = f
        m.d["uv2"][b] = u2.astype(np.float32)

    def wander(o, az, L, r_, dive, lift):
        nn = max(10, int(L / 0.05))
        s = np.linspace(0, 1, nn)
        A = az + wobble(rng, nn, 0.34, 9) * np.minimum(1, s * 3)
        D = np.stack([np.cos(A), np.sin(A), 0 * A], -1)
        P = np.asarray(o, float) + np.r_[np.zeros((1, 3)), np.cumsum((D[1:] + D[:-1]) * 0.5 * L / (nn - 1), 0)]
        P[:, 2] = o[2] * (1 - s) ** 2.2 + lift * np.sin(np.pi * np.clip(s * 1.2, 0, 1)) * np.exp(-s * 1.5) - dive * s ** 2.0 + wobble(rng, nn, 0.018, 7) * s
        return P, r_ * (1 - 0.84 * s ** 0.72), A

    order = np.argsort(-amp)
    extra = rng.uniform(0, 2 * np.pi, max(0, p.roots - k))
    for i, c in enumerate(np.r_[lob[order][:p.roots], extra]):
        A = amp[order][i] / max(p.flare, 1e-3) if i < k else 0.45
        rr = r0 * p.root_r * (0.65 + 0.5 * A) * rng.uniform(0.85, 1.2)
        zt = max(p.root_min * (0.7 + 0.7 * A), 0.25) * min(1, r0 / 0.6)
        zz = np.linspace(zt, 0.10 * min(1, r0 / 0.6), 14)
        ca = c + 0.10 * np.sin(zz * 1.7 + c)
        q = macro(zz, ca) - rr * np.linspace(1.05, 0.10, 14)
        P0 = np.stack([np.cos(ca) * q, np.sin(ca) * q, zz], -1)
        L = rng.uniform(*p.root_len) * (0.6 + 0.6 * A) * min(1.2, r0 / 0.6)
        P1, r1, A1 = wander(P0[-1], c + rng.normal(0, 0.22), L, rr, 0.38, 0.03)
        P = np.r_[P0[:-1], P1]
        r = np.r_[np.linspace(rr * 0.8, rr, 13), r1]
        # an even walk along the line
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        g = np.linspace(0, d[-1], max(16, int(d[-1] / 0.06)))
        P, r = np.stack([np.interp(g, d, P[:, q_]) for q_ in range(3)], -1), np.interp(g, d, r)
        P[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4
        root(P, r)
        for _ in range(int(rng.integers(1, 4) if A > 0.4 else rng.integers(0, 2))):
            j = int(rng.uniform(0.08, 0.6) * len(P1))
            F, rf, _ = wander(P1[j] - [0, 0, 0.01], A1[j] + rng.choice([-1, 1]) * rng.uniform(0.35, 0.9), L * rng.uniform(0.3, 0.65), r1[j] * rng.uniform(0.5, 0.75), 0.30, 0.03)
            root(F, rf)
    return bz


def grow(p: Conifer, part_lengths: dict, relief=None):
    """part_lengths: {part name: length in m}. Returns a Tree."""
    rng = np.random.default_rng(p.seed)
    names = list(part_lengths)
    t = Tree(p, Mesh(), names)
    centre, radius, top = trunk_curve(p, rng)
    bz = (old_trunk if p.butt > 0 else trunk)(t.base, p, rng, centre, radius, top, relief)
    for i, z in enumerate(bz):
        # DynamicWind wants +X along the bone and dislikes exactly vertical bones.
        t.bones.append((f"trunk_{i:02d}", i - 1, centre(z), unit(centre(min(z + 1, p.height)) - centre(z) + [0.02, 0, 0])))

    def parent(z):
        return int(np.clip(np.searchsorted(bz, z, "right") - 1, 0, len(bz) - 1))

    def node(name, x, up, pos, scale, bone):
        t.node_part.append(names.index(name))
        t.node_m.append((basis(x, up), np.asarray(pos, float), float(scale)))
        t.node_bone.append(bone)

    def limb(z, az, L, pitch0, droop, up, age, dead=False):
        idx = len(t.limbs)
        n = int(np.clip(L / 0.22, 5, 26)) + 2
        s = np.linspace(0, 1, n)
        A = az + np.radians(wobble(rng, n, 7.0, 4)) * s
        pt = np.radians(pitch0 - droop * s ** 0.8 + up * s ** 3 + wobble(rng, n, 2.5, 4) * s)
        D = direction(A, pt)
        ax = centre(z)
        P = ax + D[0] * radius(z) * 0.35 + np.r_[np.zeros((1, 3)), np.cumsum((D[1:] + D[:-1]) * 0.5 * L / (n - 1), 0)]
        if dead:
            P[2:] += np.cumsum(rng.normal(0, 0.014, (n - 2, 3)), 0)
        r0 = min(0.006 + p.limb_r * L * (0.8 if dead else 1.0), radius(z) * 0.55)
        r = r0 * (1 - s * 0.94) ** 1.05 + 0.002
        r[0] *= 1.35
        b0 = len(t.bones)
        t.bones.append((f"limb_{idx:03d}_0", parent(z), P[0], unit(P[n // 2] - P[0])))
        two = L > 1.2
        if two:
            t.bones.append((f"limb_{idx:03d}_1", b0, P[n // 2], unit(P[-1] - P[n // 2])))
        w = smooth(s, 0.34, 0.62) if two else 0 * s
        B = (np.stack([np.full(n, b0), np.full(n, b0 + (1 if two else 0))], 1), np.stack([1 - w, w], 1))
        U1 = np.stack([P[:, 2], np.full(n, 3.0 if dead else 1.0)], 1)
        tube(t.base, P, r, int(np.clip(r0 * 260, 5, 14)), U1, reps=1, bones=B, v0=rng.random())
        t.limbs.append((P, r, dead, B))
        bone_at = lambda q: b0 + (1 if two and q > 0.5 else 0)
        return P, D, r, bone_at

    def dress(P, D, r, bone_at, L, age):
        """Hang the sprays on a living limb. age: 0 top of the crown, 1 bottom."""
        cum = np.linspace(0, 1, len(P))
        at = lambda A, q: np.array([np.interp(q, cum, A[:, k]) for k in range(3)])
        big, small = p.sprays[0], p.sprays[-1]
        bare = np.interp(age, [0, 1], p.bare) * rng.uniform(0.7, 1.2)
        gap = p.spray_gap * np.interp(L, [0.4, 2.5], [0.42, 1.0])
        q0 = bare * L
        k = int(rng.integers(0, 2))
        for d in np.arange(q0 + gap * 0.3, L * 0.965, gap):
            q = np.clip((d + rng.normal(0, gap * 0.15)) / L, 0, 0.985)
            k += 1
            side = 1 if k % 2 else -1
            left = L * (1 - q)
            want = np.clip(0.42 + left * 0.46, 0.22, 1.28) * np.interp(L, [0.3, 1.6], [0.55, 1]) * rng.uniform(0.80, 1.18)
            name = min(p.sprays, key=lambda a: abs(np.log(part_lengths[a] / want)))
            if p.shade_spray and age > 0.35 and q < bare + 0.16 and rng.random() < 0.7:
                name = p.shade_spray
            elif p.cone_spray and age < 0.75 and q > 0.45 and rng.random() < 0.2 and want > 0.4:
                name = p.cone_spray
            sc = np.clip(want / part_lengths[name], *p.spray_scale)
            T = unit(at(D, q))
            S = unit(np.cross([0, 0, 1.0], T))
            yaw = np.radians(rng.uniform(*p.spray_yaw)) * side * np.interp(q, [0.5, 1], [1, 0.72])
            hang = np.radians(np.interp(age, [0, 1], p.hang) * rng.uniform(0.6, 1.45))
            x = T * np.cos(yaw) + S * np.sin(yaw)
            x = unit([x[0], x[1], x[2] * 0.7 - np.tan(hang) * np.hypot(x[0], x[1])])
            up = np.array([0, 0, 1.0]) + S * side * rng.normal(0.10, 0.16) + T * rng.normal(0, 0.08)
            node(name, x, up, at(P, q), sc, bone_at(q))
        # Old limbs carry curtains: narrow sprays that hang straight down.
        if p.sprays and age > 0.2:
            for d in np.arange(q0 + gap, L * 0.9, gap * 2.6):
                if rng.random() < 0.35 + 0.5 * age:
                    q = d / L
                    T = unit(at(D, q))
                    S = unit(np.cross([0, 0, 1.0], T))
                    sd = rng.choice([-1, 1])
                    x = unit(T * rng.uniform(0.25, 0.7) + S * sd * rng.uniform(0.15, 0.5) - np.array([0, 0, 1.0]) * rng.uniform(0.6, 1.2))
                    name = p.sprays[min(1, len(p.sprays) - 1)]
                    node(name, x, S * sd * 0.6 + T + [0, 0, 0.3], at(P, q), np.clip(rng.uniform(0.7, 1.15), *p.spray_scale), bone_at(q))
        # the limb ends in a spray of its own
        want = np.clip(0.30 + L * 0.16, 0.24, 0.95)
        name = min(p.sprays, key=lambda a: abs(np.log(part_lengths[a] / want)))
        node(name, D[-1], [0, 0, 1], P[-1] - unit(D[-1]) * 0.12, np.clip(want / part_lengths[name], *p.spray_scale), bone_at(1))

    zc = p.crown_base * p.height
    crown = p.height - zc
    def limb_at(z, az):
        age = np.clip((p.height - z) / crown, 0, 1.1)
        u = min(age / p.crown_full, 1)
        R = p.crown_radius * u ** p.crown_shape * (1 - 0.18 * smooth(age, p.crown_full, 1.05))
        L = R * (1 + p.asym * np.cos(az - np.radians(p.light))) * np.clip(rng.normal(1, p.irregular), 0.45, 1.45)
        L = max(L, 0.16 + 0.1 * (p.height - z))
        pitch = np.interp(age, [0, 0.4, 1], p.pitch) + rng.normal(0, 5)
        droop = np.interp(age, [0, 1], p.droop) * rng.uniform(0.7, 1.3)
        P, D, r, bone = limb(z, az, L, pitch, droop, p.upturn * rng.uniform(0.5, 1.3) * np.interp(age, [0, 0.4], [0.2, 1]), age)
        dress(P, D, r, bone, L, age)

    z, az = p.height - 0.30, rng.uniform(0, 6.28)
    first = top - 0.15
    while z > zc:
        age = (p.height - z) / crown
        gap = np.interp(age, [0, 1], p.whorl_gap) * rng.uniform(0.75, 1.25)
        if z < first:
            n = int(rng.integers(p.whorl_n[0], p.whorl_n[1] + 1))
            az += rng.uniform(0.3, 1.2)
            for i in range(n):
                if rng.random() < p.gaps:
                    continue
                limb_at(z + rng.normal(0, 0.10) * min(1, gap), az + (i + rng.normal(0, 0.16)) * 2 * np.pi / n)
            if rng.random() < p.internodal * 2:
                limb_at(z - gap * rng.uniform(0.3, 0.7), rng.uniform(0, 6.28))
        z -= gap
    if p.sprays:
        if p.broken_top == 0:      # leader
            node(p.sprays[-1], [0.05, 0, 1], [1, 0, 0], centre(p.height - 0.22), 0.9, len(bz) - 1)
        else:                      # a limb below the break bends up and becomes the new leader
            a = rng.uniform(0, 6.28)
            L = p.broken_top * 0.7 + 0.8
            P, D, r, bone = limb(top - 0.35, a, L, 25, -60, 0, 0)
            dress(P, D, r, bone, L, 0.02)
    if p.moss:
        place_moss(t, p.moss, p.moss_n, rng, **(dict(limit=0.72, top=5.5, cover=420, size=(1.0, 2.6)) if p.butt > 0 else {}))
    if p.moss_mat:
        place_moss(t, p.moss_mat, p.moss_mat_n, rng, limit=0.85, top=3.2, cover=60, size=(0.7, 1.35), hang=True)
    # scattered survivors below the crown, then dead limbs
    for _ in range(int(round(3 * p.height / 38))):
        limb_at(zc - rng.uniform(0.2, 0.10 * p.height), rng.uniform(0, 6.28))
    if p.dead:
        lo, hi = p.dead_from * p.height, zc + 0.18 * crown
        for zd in np.sort(lo + (hi - lo) * rng.random(p.dead_n) ** 0.8):
            L = rng.uniform(0.25, 1.0) ** 1.5 * np.interp(zd, [lo, hi], [1.3, 2.6]) * min(1, p.height / 25) + 0.12
            P, D, r, bone = limb(zd, rng.uniform(0, 6.28), L, rng.normal(-4, 12), rng.uniform(5, 30), 0, 1, dead=True)
            for q in np.arange(0.35, 1.0, 0.30 / max(L, 0.3)):
                if rng.random() < 0.75:
                    i = int(q * (len(P) - 1))
                    y = np.radians(rng.uniform(25, 60)) * rng.choice([-1, 1])
                    S = unit(np.cross([0, 0, 1.0], D[i]))
                    node(p.dead, unit(D[i] * np.cos(y) + S * np.sin(y) - [0, 0, 0.25]), [0, 0, 1], P[i], rng.uniform(0.5, 1.15) * min(1, 0.4 + L * 0.4), bone(q))
    # On a sunny edge some limbs survive below the continuous crown. Keep
    # their base sockets on the growing axis and let the last joint sag.
    for z, yaw, length, pitch, droop, tip in p.edge_limbs:
        P, D, r, bone = limb(z, np.radians(yaw), length, pitch, droop, tip, 0.90)
        dress(P, D, r, bone, length, 0.90)
    return t


# ---------------------------------------------------------------- snow, crown shape for Lumen
def snow_on_limbs(t: Tree, thick=0.035, seed=3):
    rng = np.random.default_rng(seed)
    m = Mesh()
    for P, r, dead, B in t.limbs:
        n = len(P)
        T, _, _ = frames(P)
        S = unit(np.cross([0, 0, 1.0], T))
        U = np.cross(T, S)
        h = np.clip(thick * (0.7 + wobble(rng, n, 0.45, 3)), 0, None) * np.interp(np.abs(T[:, 2]), [0.4, 0.85], [1, 0]) * np.clip(r / 0.012, 0.35, 1.0)
        h[[0, -1]] = 0
        a = np.linspace(0.12, np.pi - 0.12, 7)
        w = r * 1.08 + h * 0.25
        X = P[:, None] + S[:, None] * (np.cos(a) * w[:, None])[..., None] + U[:, None] * (np.sin(a) * (r + h)[:, None])[..., None]
        N = unit(S[:, None] * np.cos(a)[None, :, None] + U[:, None] * (np.sin(a) * 1.2 + 0.1)[None, :, None]) * np.ones((n, 1, 1))
        # columns run from +S over the top to -S: counter-clockwise from outside like tube()
        m.add(X.reshape(-1, 3), N.reshape(-1, 3), X.reshape(-1, 3)[:, :2], (0, 0.5), (0, 0), grid_tris(n, 7), tuple(np.repeat(b, 7, 0) for b in B))
    return m


def crown_proxy(t: Tree, fill=0.62, sides=10):
    """Closed crude body: stem plus crown. Only the distance field of it is used."""
    p = t.p
    ends = np.array([L[0][-1] for L in t.limbs if not L[2]])
    m = Mesh()
    zc, H = p.crown_base * p.height, p.height
    zs = np.linspace(zc * 0.92, H, 9)
    prof = [(0.0, p.dbh * 0.5), (zc * 0.92, p.dbh * 0.38)]
    for i, z in enumerate(zs[:-1]):
        sel = np.abs(ends[:, 2] - z - 0.6) < (H - zc) / 8
        R = np.median(np.hypot(*ends[sel, :2].T)) if sel.sum() > 2 else 0.3
        prof.append((z + 0.02, max(0.1, R * fill)))
    prof.append((H - 0.3, 0.03))
    P = np.array([[0, 0, z] for z, _ in prof], float)
    a = np.linspace(0, 2 * np.pi, sides + 1)
    R = np.array([r for _, r in prof])
    X = np.stack([np.cos(a) * R[:, None], np.sin(a) * R[:, None], np.repeat(P[:, 2:3], sides + 1, 1)], -1)
    N = np.stack([np.cos(a), np.sin(a), 0 * a + 0.2], -1)[None].repeat(len(P), 0)
    m.add(X.reshape(-1, 3), unit(N).reshape(-1, 3), (0, 0), (0, 0), (0, 0), grid_tris(len(P), sides + 1))
    return m


# ---------------------------------------------------------------- export
FLIP = np.array([1, -1, 1.0])


def save_if_new(path, **kw):
    """Leaves an unchanged file alone, so that the importer does not rebuild every tree that uses the part."""
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    dmesh.save(tmp, **kw)
    if path.exists() and path.read_bytes() == tmp.read_bytes():
        tmp.unlink()
    else:
        tmp.replace(path)


def _arrays(m):
    uv = m.get("uv0").copy()
    uv[:, 1] = 1 - uv[:, 1]
    return dict(pos=m.get("pos") * FLIP * 100, nrm=m.get("nrm") * FLIP, uv0=uv, uv1=m.get("uv1"), uv2=m.get("uv2"), tri=m.tri)


def export_part(m: Mesh, path, slot):
    a = _arrays(m)
    save_if_new(path, slots=[slot], mat=np.zeros(len(a["tri"]), np.uint16), **a)
    return len(a["tri"])


def _uquat(R):
    q = quat(R)
    return np.array([-q[0], q[1], -q[2], q[3]])


def export_tree(t: Tree, path, slot="bark", base=None, parts=None, only=None, part_points=None):
    """base/parts: other geometry on the same skeleton (snow). only: set of part names to keep."""
    m = base or t.base
    a = _arrays(m)
    names = parts or t.parts
    keep = [i for i, k in enumerate(t.node_part) if only is None or t.parts[k] in only]
    remap = {n: i for i, n in enumerate([n for n in t.parts if only is None or n in only])}
    used = [names[t.parts.index(n)] for n in remap]
    xf = np.array([np.r_[t.node_m[i][1] * FLIP * 100, _uquat(t.node_m[i][0]), t.node_m[i][2]] for i in keep], np.float32)
    part = np.array([remap[t.parts[t.node_part[i]]] for i in keep], np.uint16)
    bone = np.array([t.node_bone[i] for i in keep], np.uint16)
    bones = [dict(name=n, parent=int(q), pos=[float(v) for v in np.asarray(x) * FLIP * 100], quat=[float(v) for v in _uquat(basis(d))]) for n, q, x, d in t.bones]
    P = m.get("pos")
    r = max(1.0, float(np.mean([part_points or 0.6])))
    lo, hi = np.minimum(P.min(0), np.min([t.node_m[i][1] for i in keep], 0) - r * 0.8), np.maximum(P.max(0), np.max([t.node_m[i][1] for i in keep], 0) + r * 0.8)
    lo, hi = lo * FLIP * 100, hi * FLIP * 100
    box = np.r_[np.minimum(lo, hi), np.maximum(lo, hi)]
    save_if_new(path, slots=[slot], mat=np.zeros(len(a["tri"]), np.uint16), bone_idx=m.get("bi"), bone_w=m.get("bw"), node_part=part, node_xf=xf, node_bone=bone,
               header={"parts": used, "bones": bones, "bounds": [float(v) for v in box]}, **a)
    return len(a["tri"]), len(part), len(bones)


# ---------------------------------------------------------------- quick look without Unreal
def preview(t: Tree, parts: dict, out, size=(700, 1400), view=(0, 0), box=None, az=0.0, max_pts=400):
    """Point splat picture of a tree from the side (metres box: x0, x1, z0, z1). For shape checks only."""
    from PIL import Image
    W, H = size
    p = t.p
    box = box or (-p.height * W / H * 0.52, p.height * W / H * 0.52, -0.02 * p.height, p.height * 1.02)
    img = np.full((H, W, 3), 0.33)
    dep = np.full(H * W, 1e9)
    flat = img.reshape(-1, 3)
    c, s = np.cos(az), np.sin(az)
    sun = unit([-0.4, -0.6, 0.7])
    def splat(X, N, col):
        x, y = X[:, 0] * c - X[:, 1] * s, X[:, 0] * s + X[:, 1] * c
        i = ((x - box[0]) / (box[1] - box[0]) * W).astype(int)
        j = ((box[3] - X[:, 2]) / (box[3] - box[2]) * H).astype(int)
        ok = (i >= 0) & (i < W) & (j >= 0) & (j < H)
        k = (j * W + i)[ok]
        yy = y[ok]
        o = np.argsort(-yy)
        k, yy = k[o], yy[o]
        sh = (0.45 + 0.55 * np.clip((N @ sun), 0, 1))[ok][o]
        vis = yy < dep[k]
        flat[k[vis]] = (np.asarray(col)[ok][o] if np.ndim(col) == 2 else np.asarray(col)) [vis] * sh[vis, None] if np.ndim(col) == 2 else np.asarray(col) * sh[vis, None]
        dep[k[vis]] = yy[vis]
    rng = np.random.default_rng(0)
    splat(t.base.get("pos"), t.base.get("nrm"), (0.36, 0.28, 0.22))
    cache = {}
    for k, (R, pos, sc) in zip(t.node_part, t.node_m):
        n = t.parts[k]
        if n not in cache:
            m = parts[n].mesh
            q = rng.permutation(m.n)[:max(200, int(m.n * max_pts / 1000))]
            age = m.get("uv1")[q, 0:1]
            kind = m.get("uv2")[q, 0]
            col = np.array([0.13, 0.22, 0.07]) * (1 - age) + np.array([0.33, 0.42, 0.12]) * age
            col[kind == 1] = (0.35, 0.24, 0.14)
            col[kind == 2] = (0.62, 0.32, 0.12)
            col[kind == 3] = (0.42, 0.40, 0.35)
            cache[n] = (m.get("pos")[q], m.get("nrm")[q], col)
        X, N, col = cache[n]
        splat(X @ R.T * sc + pos, N @ R.T, col)
    Image.fromarray((np.clip(img, 0, 1) ** (1 / 1.6) * 255).astype(np.uint8)).save(out)
