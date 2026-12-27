"""A very small stand-in for torch on top of numpy (no autograd): lets the hands tools run in a light process (~0.3-0.9 GB instead of 2-4 GB).
import litetorch; litetorch.install()  before  import torch"""
import sys, types, collections, numpy as np
MM = collections.namedtuple("MM", "values indices")


class A(np.ndarray):
    def __array_finalize__(s, o): pass
    device = "cpu"
    def cpu(s): return s
    def detach(s): return s
    def numpy(s): return np.asarray(s)
    def clone(s): return s.copy().view(A)
    def contiguous(s): return s
    def to(s, *a, **k):
        for t in a:
            if isinstance(t, type) or isinstance(t, np.dtype): return s.astype(t).view(A)
        return s
    def float(s): return s.astype(np.float32).view(A)
    def long(s): return s.astype(np.int64).view(A)
    def byte(s): return s.astype(np.uint8).view(A)
    def dim(s): return s.ndim
    def clamp(s, min=None, max=None): return w(np.clip(np.asarray(s), None if min is None else np.asarray(min, s.dtype if s.dtype.kind == "f" else None), None if max is None else np.asarray(max, s.dtype if s.dtype.kind == "f" else None)))
    def norm(s, dim=None, keepdim=False): x = np.asarray(s); return w(np.sqrt((x * x).sum(axis=dim, keepdims=keepdim)))
    def abs(s): return w(np.abs(np.asarray(s)))
    def sqrt(s): return w(np.sqrt(np.asarray(s)))
    def sign(s): return w(np.sign(np.asarray(s)))
    def exp(s): return w(np.exp(np.asarray(s)))
    def ceil(s): return w(np.ceil(np.asarray(s)))
    def floor(s): return w(np.floor(np.asarray(s)))
    def sub(s, o): return w(np.asarray(s) - o)
    def new_tensor(s, x): return w(np.array(x, dtype=s.dtype if s.dtype.kind == "f" else np.float32))
    def split(s, n): return [s[i:i + n] for i in range(0, len(s), n)]
    def expand(s, *n): n = tuple(s.shape[i - (len(n) - s.ndim)] if k == -1 else k for i, k in enumerate(n)); return w(np.broadcast_to(np.asarray(s), n))
    def permute(s, *n): return w(np.transpose(np.asarray(s), n))
    def flip(s, d): return w(np.flip(np.asarray(s), d))
    def item(s): return np.asarray(s).item()
    def _r(s, f, dim, keepdim): return w(getattr(np.asarray(s), f)(axis=dim, keepdims=keepdim))
    def sum(s, dim=None, keepdim=False, **k): return s._r("sum", dim if dim is not None else k.get("axis"), keepdim)
    def mean(s, dim=None, keepdim=False, **k): return s._r("mean", dim if dim is not None else k.get("axis"), keepdim)
    def any(s, dim=None, keepdim=False, **k): return s._r("any", dim if dim is not None else k.get("axis"), keepdim)
    def all(s, dim=None, keepdim=False, **k): return s._r("all", dim if dim is not None else k.get("axis"), keepdim)
    def argmin(s, dim=None): return w(np.asarray(s).argmin(axis=dim))
    def argmax(s, dim=None): return w(np.asarray(s).argmax(axis=dim))
    def _mm(s, f, dim, axis):
        x = np.asarray(s)
        if dim is None: return w(getattr(x, f)(axis=axis))
        i = getattr(x, "arg" + f)(axis=dim); return MM(w(np.take_along_axis(x, np.expand_dims(i, dim), dim).squeeze(dim)), w(i))
    def min(s, dim=None, axis=None, **k): return s._mm("min", dim, axis)
    def max(s, dim=None, axis=None, **k): return s._mm("max", dim, axis)
    def index_add_(s, d, i, v):
        i = np.asarray(i); v = np.asarray(v); x = np.asarray(s)
        if v.ndim == 1: x += np.bincount(i, weights=v, minlength=len(x)).astype(x.dtype)
        else:
            for k in range(v.shape[1]): x[:, k] += np.bincount(i, weights=v[:, k], minlength=len(x)).astype(x.dtype)
        return s
    def scatter_reduce_(s, d, i, v, how): assert how == "amin"; np.minimum.at(np.asarray(s), np.asarray(i), np.asarray(v)); return s


def w(x): return np.asarray(x).view(A)


def grid_sample(t, g, align_corners=False, mode="bilinear", padding_mode="zeros"):
    t = np.asarray(t); g = np.asarray(g); sp = t.shape[2:]; n = len(sp); q = g.reshape(-1, n); idx = []
    for k in range(n):
        S = sp[n - 1 - k]; x = (q[:, k] + 1) / 2 * (S - 1) if align_corners else ((q[:, k] + 1) * S - 1) / 2; x = np.clip(x, 0, S - 1).astype(np.float32); i = np.minimum(x.astype(np.int64), max(S - 2, 0)); idx.append((i, x - i))
    out = 0
    for c in range(2 ** n):
        wt = 1; sel = [None] * n
        for k in range(n): b = c >> k & 1; i, f = idx[k]; wt = wt * (f if b else 1 - f); sel[n - 1 - k] = np.minimum(i + b, sp[n - 1 - k] - 1)
        out = out + t[0][(slice(None), *sel)] * wt
    return w(out.reshape((1, t.shape[1]) + g.shape[1:-1]))


def install():
    if "torch" in sys.modules: return
    m = types.ModuleType("torch"); F = types.ModuleType("torch.nn.functional"); nn = types.ModuleType("torch.nn"); la = types.ModuleType("torch.linalg"); cu = types.ModuleType("torch.cuda"); cu.is_available = lambda: False; F.grid_sample = grid_sample; nn.functional = F
    dt = lambda k: k.get("dtype"); fl = lambda a, k: w(a.astype(np.float32)) if dt(k) is None and a.dtype == np.float64 else w(a.astype(dt(k)) if dt(k) is not None else a)
    m.float32, m.float64, m.long, m.bool, m.float16, m.uint8 = np.float32, np.float64, np.int64, np.bool_, np.float16, np.uint8; m.Tensor = A
    m.tensor = m.as_tensor = lambda x, **k: w(np.array(x, dtype=dt(k)) if dt(k) is not None else (np.array(x, dtype=np.float32) if np.asarray(x).dtype == np.float64 else np.array(x)))
    sh = lambda a: a[0] if len(a) == 1 and isinstance(a[0], (tuple, list)) else a
    m.zeros = lambda *a, **k: w(np.zeros(sh(a), dt(k) or np.float32)); m.ones = lambda *a, **k: w(np.ones(sh(a), dt(k) or np.float32)); m.full = lambda s, v, **k: w(np.full(s, v, dt(k) or np.float32))
    m.zeros_like = lambda a: w(np.zeros(a.shape, a.dtype)); m.ones_like = lambda a: w(np.ones(a.shape, a.dtype)); m.full_like = lambda a, v: w(np.full(a.shape, v, a.dtype)); m.eye = lambda n, **k: w(np.eye(n, dtype=dt(k) or np.float32))
    m.arange = lambda *a, **k: w(np.arange(*a) if all(isinstance(q, (int, np.integer)) for q in a) else np.arange(*a).astype(np.float32)); m.linspace = lambda a, b, n, **k: w(np.linspace(a, b, n, dtype=np.float32))
    m.meshgrid = lambda *a, indexing="ij": [w(x) for x in np.meshgrid(*a, indexing=indexing)]; m.stack = lambda a, dim=0: w(np.stack([np.asarray(x) for x in a], dim)); m.cat = lambda a, dim=0: w(np.concatenate([np.asarray(x) for x in a], dim))
    m.where = lambda c, a, b: w(np.where(np.asarray(c), a, b)); m.nonzero = lambda a, as_tuple=False: tuple(w(x) for x in np.nonzero(np.asarray(a))) if as_tuple else w(np.argwhere(np.asarray(a)))
    for n in ("minimum", "maximum", "sign", "sin", "cos", "exp", "tanh", "abs", "sqrt"): setattr(m, n, (lambda f: lambda *a: w(f(*[np.asarray(x) for x in a])))(getattr(np, n)))
    m.atan2 = lambda a, b: w(np.arctan2(np.asarray(a), np.asarray(b))); m.sigmoid = lambda x: w(1 / (1 + np.exp(-np.clip(np.asarray(x), -60, 60)))); m.clamp = lambda x, min=None, max=None: x.clamp(min, max); m.searchsorted = lambda a, v: w(np.searchsorted(np.asarray(a), np.asarray(v)))
    m.cdist = lambda a, b: w(np.sqrt(np.maximum(((np.asarray(a)[:, None] - np.asarray(b)[None]) ** 2).sum(-1), 0))); m.gradient = lambda a, dim=0: (w(np.gradient(np.asarray(a), axis=dim)),)
    la.cross = lambda a, b, dim=-1: w(np.cross(np.asarray(a), np.asarray(b), axis=dim)); la.solve = lambda a, b: w(np.linalg.solve(np.asarray(a).astype(np.float64), np.asarray(b)).astype(np.float32)); m.linalg = la; m.nn = nn; m.cuda = cu
    class ng:
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def __call__(s, f): return f
    m.no_grad = ng; m.SHIM = True
    for k, v in (("torch", m), ("torch.nn", nn), ("torch.nn.functional", F), ("torch.linalg", la), ("torch.cuda", cu)): sys.modules[k] = v
