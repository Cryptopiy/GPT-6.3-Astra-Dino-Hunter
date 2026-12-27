"""Small position based cloth on regular grids (numpy, red-black sweeps): sagging tent panels and draped clothes."""
import numpy as np


class Cloth:
    """X (n,m,3) start shape, U (n,m,2) rest coordinates in metres. slack: extra length per direction. wrap: closed in the second direction."""

    def __init__(self, X, U, slack=(0.0, 0.0), pins=None, wrap=False, compress=0.10, bend=0.04, shear=0.35, seed=0, noise=0.004, wrap_len=None):
        self.X = np.array(X, float)
        self.U = np.asarray(U, float)
        self.n, self.m = self.X.shape[:2]
        self.pin = np.zeros((self.n, self.m), bool) if pins is None else pins.copy()
        self.wrap, self.comp, self.bend, self.shear, self.slack = wrap, compress, bend, shear, slack
        rng = np.random.default_rng(seed)
        e = rng.normal(size=(self.n, self.m, 3))
        for _ in range(3):
            e = (e + np.roll(e, 1, 0) + np.roll(e, -1, 0) + np.roll(e, 1, 1) + np.roll(e, -1, 1)) / 5
        self.X[~self.pin] += e[~self.pin] * noise * 4
        self.w = np.where(self.pin, 0.0, 1.0)
        self.con = []
        sx, sy = 1 + slack[0], 1 + slack[1]
        self.wrap_len = wrap_len
        for (di, dj, k, c) in ((1, 0, 1.0, compress), (0, 1, 1.0, compress), (1, 1, shear, compress * 0.5), (1, -1, shear, compress * 0.5), (2, 0, 0.0, bend), (0, 2, 0.0, bend), (6, 0, 0.0, bend * 0.6), (0, 6, 0.0, bend * 0.6)):
            for par in (0, 1):
                I, J = np.meshgrid(np.arange(self.n), np.arange(self.m), indexing="ij")
                I2, J2 = I + di, J + dj
                ok = (I2 < self.n) & (I2 >= 0)
                if wrap:
                    J2w = J2 % self.m
                else:
                    ok &= (J2 < self.m) & (J2 >= 0)
                    J2w = J2
                a = (I // di) if di else (J // dj)
                ok &= (a % 2) == par
                i, j, i2, j2, j2r = I[ok], J[ok], I2[ok], J2w[ok], J2[ok]
                d = (self.U[i2, j2] - self.U[i, j]).copy()
                if wrap:
                    over = (j2r >= self.m).astype(float) - (j2r < 0)
                    d[:, 1] += over * wrap_len
                rest = np.hypot(d[:, 0] * sx, d[:, 1] * sy)
                w1, w2 = self.w[i, j], self.w[i2, j2]
                q = w1 + w2 > 0
                self.con.append((i[q], j[q], i2[q], j2[q], rest[q], (w1 / (w1 + w2 + 1e-9))[q, None], (w2 / (w1 + w2 + 1e-9))[q, None], k, c))

    def step(self, V, dt, g, collide, iters, fmax=0.06, force=None):
        X0 = self.X.copy()
        a = np.array(g, float)
        V = V + a * dt
        if force is not None:
            V = V + force(self.X) * dt
        V[self.pin] = 0
        s = np.linalg.norm(V, axis=-1, keepdims=True) * dt
        V *= np.minimum(1, fmax / np.maximum(s, 1e-9)) * 1.0
        self.X = self.X + V * dt
        for _ in range(iters):
            for i, j, i2, j2, rest, w1, w2, ks, kc in self.con:
                p, q = self.X[i, j], self.X[i2, j2]
                d = q - p
                L = np.sqrt((d * d).sum(-1)) + 1e-9
                c = L - rest
                k = np.where(c > 0, ks, kc)
                d *= (c * k / L)[:, None]
                self.X[i, j] = p + d * w1
                self.X[i2, j2] = q - d * w2
        if collide is not None:
            collide(self.X, X0, self.pin)
        return (self.X - X0) / dt

    def run(self, steps=200, dt=1 / 60, g=(0, 0, -9.8), collide=None, iters=12, damp=0.96, force=None):
        V = np.zeros_like(self.X)
        for k in range(steps):
            V = self.step(V, dt, g, collide, iters, force=force) * damp
        return self


def refine(X, U, wrap=False):
    """Doubles the grid with cubic interpolation."""
    from scipy.ndimage import zoom
    n, m = X.shape[:2]
    if wrap:
        Xw = np.concatenate([X, X[:, :1]], 1)
    f = lambda A: np.stack([zoom(A[..., k], ((2 * A.shape[0] - 1) / A.shape[0], (2 * A.shape[1] - 1) / A.shape[1]), order=1, mode="nearest", grid_mode=False) for k in range(A.shape[-1])], -1)
    return f(X), f(U)


def grid_normals(X, wrap=False):
    a = np.gradient(X, axis=0)
    if wrap:
        b = (np.roll(X, -1, 1) - np.roll(X, 1, 1)) * 0.5
    else:
        b = np.gradient(X, axis=1)
    n = np.cross(a, b)
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)


def height_collide(h, friction=0.6, off=0.002):
    """h(x, y) -> ground height. Keeps the cloth above a height field with friction."""
    def f(X, X0, pin):
        z = h(X[..., 0], X[..., 1]) + off
        c = (X[..., 2] < z) & ~pin
        X[c, 2] = z[c]
        X[c, 0] += (X0[c, 0] - X[c, 0]) * friction
        X[c, 1] += (X0[c, 1] - X[c, 1]) * friction
    return f
