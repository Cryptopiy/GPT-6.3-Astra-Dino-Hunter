"""Erosion on the GPU: stream-power incision with real drainage areas (pointer jumping), hillslope diffusion and talus creep."""
import math

import torch
import torch.nn.functional as F

from tg import *

NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _shift(p, dy, dx):
    ny, nx = p.shape[0] - 2, p.shape[1] - 2
    return p[1 + dy:1 + dy + ny, 1 + dx:1 + dx + nx]


def pad(h, v=None):
    return F.pad(h[None, None], (1, 1, 1, 1), mode="replicate")[0, 0] if v is None else F.pad(h, (1, 1, 1, 1), value=v)


def receivers(h, step, gen, jitter=0.35):
    """Steepest neighbour with a random factor (hides the grid directions). Returns flat index, distance, pit mask."""
    ny, nx = h.shape
    p = pad(h, 1e9)
    best = torch.zeros_like(h); rec = torch.arange(ny * nx, device=h.device).reshape(ny, nx); dist = torch.full_like(h, step)
    own = rec
    low = torch.full_like(h, 1e9)
    for dy, dx in NB:
        q = _shift(p, dy, dx)
        low = torch.minimum(low, q)
        L = step * math.hypot(dx, dy)
        s = (h - q) / L
        s = torch.where(s > 0, s * (1 + jitter * (torch.rand(h.shape, device=h.device, generator=gen) - 0.5) * 2), s)
        m = s > best
        best = torch.where(m, s, best); rec = torch.where(m, own + dy * nx + dx, rec); dist = torch.where(m, torch.full_like(h, L), dist)
    return rec.reshape(-1), dist, best <= 0, low


def accumulate(rec, w, rounds=13):
    """Sum of w over everything that drains through a cell (rec[i] == i ends the path)."""
    n = len(rec)
    own = torch.arange(n, device=rec.device)
    acc = w.reshape(-1).clone()
    root = rec == own
    ptr = rec
    act = (~root).float()
    for _ in range(rounds):
        add = torch.zeros_like(acc).index_add_(0, ptr, acc * act)
        acc = acc + add
        act = act * act[ptr]
        ptr = ptr[ptr]
        if act.sum() == 0:
            break
    return acc


def talus_step(h, step, tan_max, rate=0.18):
    """Material above the angle of repose slides to the lower neighbours."""
    p = pad(h)
    t = tan_max if torch.is_tensor(tan_max) else torch.full_like(h, tan_max)
    out = torch.zeros_like(h)
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        L = step * math.hypot(dx, dy)
        a = _shift(p, dy, dx); d = h - a
        over = torch.sign(d) * (d.abs() - t * L).clamp(min=0) * rate * 0.5
        out -= over
        po = pad(over, 0.0)
        out += _shift(po, -dy, -dx)
    return h + out


def lap(h):
    p = pad(h)
    return (_shift(p, 0, 1) + _shift(p, 0, -1) + _shift(p, 1, 0) + _shift(p, -1, 0)) * 0.25 - h


def stream_power(h, step, iters, K, m=0.45, diff=0.0, talus=None, fixed=None, erod=None, seed=1, area0=0.0, maxcut=None, refill=0.0, amax=None):
    """h in metres. F = K * A^m / L per iteration, semi-implicit so any K is stable. fixed: mask of base level cells."""
    gen = torch.Generator(device=h.device); gen.manual_seed(seed)
    h0 = h.clone()
    cell = torch.full_like(h, step * step)
    A = cell
    for it in range(iters):
        rec, dist, pit, low = receivers(h, step, gen)
        if fixed is not None:
            own = torch.arange(h.numel(), device=h.device)
            rec = torch.where(fixed.reshape(-1), own, rec)
        A = accumulate(rec, cell).reshape(h.shape)
        if amax:
            A = A.clamp(max=amax)
        k = K if erod is None else K * erod
        f = k * (A + area0) ** m / dist
        hr = h.reshape(-1)[rec].reshape(h.shape)
        n = (h + f * hr) / (1 + f)
        n = torch.where(pit, low + 0.02, n)                    # fill holes until they spill
        if torch.is_tensor(diff) or diff > 0:
            n = n + diff * lap(n)
        if talus is not None:
            n = talus_step(n, step, talus)
        if refill > 0:                                          # slow uplift back to the plan
            n = n + refill * (h0 - n).clamp(min=0)
        if maxcut is not None:
            n = torch.maximum(n, h0 - maxcut)
        if fixed is not None:
            n = torch.where(fixed, h0, n)
        h = n
    return h, A


def landscape(h, X, Y, W):
    """Ravines and spurs on the slopes of the reserve, valley floor and lake stay (they are shaped later)."""
    near = torch.minimum(W.lake4, W.rd4)
    base = near < 25
    low = torch.where(W.lake4 < W.rd4, torch.zeros_like(h), W.wl4)
    h = torch.where(base, low, h)
    wild = sstep(40, 260, near)
    hard = 1 + 0.9 * fbm(X, Y, 300, 3, 211)
    h, A = stream_power(h, 4.0, 90, 0.020, 0.45, diff=0.10, talus=0.75, fixed=base, erod=hard.clamp(min=0.2) * (0.25 + 0.75 * wild), refill=0.006,
                        maxcut=5 + 30 * wild, amax=6e5)
    h, A = stream_power(h, 4.0, 25, 0.006, 0.45, diff=0.20, talus=0.70, fixed=base, amax=6e5)
    W.area4 = A
    return h
