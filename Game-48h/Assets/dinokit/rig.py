"""Skeleton, weights, posing.

A species gives BONES = [(name, parent, head, tail, up)], head and tail in metres of the dinokit frame (left side only: names with _l are
mirrored to _r), up = "x" (Z axis of the bone looks forward) or "z" (looks up). Frames are written for Unreal: X along the bone, Z near `up`.
"""
import numpy as np
from scipy.spatial.transform import Rotation as R

F = np.array([1, -1, 1.0])       # dinokit frame -> Unreal axes


def expand(bones):
    out = []
    for n, p, a, b, u in bones:
        out.append((n, p, np.array(a, float), np.array(b, float), u))
    names = [b[0] for b in out]
    mir = lambda s: s[:-2] + "_r" if s and s.endswith("_l") else s
    for n, p, a, b, u in list(out):
        if n.endswith("_l"):
            out.append((mir(n), mir(p), a * [1, -1, 1], b * [1, -1, 1], u))
    # parents first
    done, res = {None}, []
    while len(res) < len(out):
        k = len(res)
        for b in out:
            if b[0] not in done and b[1] in done:
                res.append(b)
                done.add(b[0])
        if len(res) == k:
            raise ValueError("missing parent: " + str([b[0:2] for b in out if b[0] not in done]))
    return res


class Skeleton:
    def __init__(self, bones):
        b = expand(bones)
        self.names = [x[0] for x in b]
        self.idx = {n: i for i, n in enumerate(self.names)}
        self.parent = np.array([-1 if x[1] is None else self.idx[x[1]] for x in b])
        self.head = np.array([x[2] for x in b])
        self.tail = np.array([x[3] for x in b])
        self.up = [x[4] for x in b]
        # frames in Unreal axes (metres)
        self.pos = self.head * F
        rot = []
        for i, x in enumerate(b):
            if x[0] == "root":
                rot.append(np.eye(3))
                continue
            d = (self.tail[i] - self.head[i]) * F
            d /= np.linalg.norm(d)
            u = np.array([1.0, 0, 0]) if x[4] == "x" else np.array([0, 0, 1.0])
            z = u - d * (d @ u)
            z /= np.linalg.norm(z)
            y = np.cross(z, d)
            rot.append(np.stack([d, y, z], 1))
        self.rot = np.array(rot)

    def __len__(self):
        return len(self.names)

    def length(self, i):
        return float(np.linalg.norm(self.tail[i] - self.head[i]))

    def export(self):
        q = R.from_matrix(self.rot).as_quat()
        return [{"name": n, "parent": int(p), "pos": [round(float(v) * 100, 4) for v in x], "quat": [round(float(v), 7) for v in k], "length": round(self.length(i) * 100, 3)}
                for i, (n, p, x, k) in enumerate(zip(self.names, self.parent, self.pos, q))]

    def local(self, name, p):
        """point of the dinokit frame (m) -> bone space (cm)"""
        i = self.idx[name]
        return (self.rot[i].T @ (np.asarray(p, float) * F - self.pos[i])) * 100

    def pose(self, turns, move=None):
        """turns: {bone: (roll, pitch, yaw) degrees in the ANIMAL frame of the bone's rest pose: roll about X forward, pitch nose down positive about
        the +Y axis of dinokit (left), yaw left positive}. move: {bone: offset in metres, dinokit frame}. Returns skinning matrices (B,3,4), dinokit frame."""
        n = len(self)
        G = np.zeros((n, 3, 4))
        for i in range(n):
            a = R.from_euler("xyz", turns.get(self.names[i], (0, 0, 0)), degrees=True).as_matrix()
            h = self.head[i]
            t = np.zeros(3) if not move or self.names[i] not in move else np.asarray(move[self.names[i]], float)
            L = np.c_[a, h - a @ h + t]
            if self.parent[i] >= 0:
                P = G[self.parent[i]]
                L = np.c_[P[:, :3] @ L[:, :3], P[:, :3] @ L[:, 3] + P[:, 3]]
            G[i] = L
        return G


def skin(v, idx, w, G, chunk=500_000):
    o = np.empty_like(v)
    G = G.astype(np.float32)
    for i in range(0, len(v), chunk):
        s = slice(i, i + chunk)
        M = (G[idx[s]] * w[s][..., None, None]).sum(1)
        o[s] = np.einsum("nij,nj->ni", M[:, :, :3], v[s]) + M[:, :, 3]
    return o


def smooth01(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def chain(p, joints, widths):
    """weights of the bones along a polyline of joints (K+1 points -> K bones); widths: blend half width in metres at the inner joints (K-1)"""
    J = np.asarray(joints, float)
    a, ab = J[:-1], J[1:] - J[:-1]
    L = np.linalg.norm(ab, axis=1)
    s = ((p[:, None] - a) * ab).sum(-1) / L ** 2
    sc = s.copy()
    sc[:, 1:] = np.maximum(sc[:, 1:], 0)
    sc[:, :-1] = np.minimum(sc[:, :-1], 1)
    d = np.linalg.norm(p[:, None] - a - sc[..., None] * ab, axis=-1)
    # soft choice of the segment, so that the parameter is continuous at bends
    acc = np.r_[0, np.cumsum(L)]
    k = np.exp(-(d - d.min(1, keepdims=True)) / 0.06)
    u = ((acc[:-1] + sc * L) * k).sum(1) / k.sum(1)
    W = np.ones((len(p), len(L)))
    for j, b in enumerate(widths):
        t = smooth01((u - (acc[j + 1] - b)) / (2 * b))
        W[:, :j + 1] *= 1 - t[:, None]
        W[:, j + 1:] *= t[:, None]
    return W, u, d.min(1)


def limit(W, n):
    """dense (N,B) -> n strongest influences"""
    idx = np.argpartition(-W, n - 1, axis=1)[:, :n]
    w = np.take_along_axis(W, idx, 1)
    o = np.argsort(-w, 1)
    idx, w = np.take_along_axis(idx, o, 1), np.take_along_axis(w, o, 1)
    w[w < 0.004] = 0
    w /= w.sum(1, keepdims=True)
    idx[w == 0] = 0
    return idx.astype(np.uint16), w.astype(np.float32)
