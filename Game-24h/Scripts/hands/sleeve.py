"""Sleeve of the right arm built on the simulated cloth: body, turned cuff with lining, strap, snap. mm, hand frame.
build() -> dict P, T, UV(corner), per vertex: LAY layer (0 body 1 cuff outside 2 cuff lining 3 strap 4 snap 5 strap edge), A mm around, S mm along the cloth, B distance to the strap border, N smooth normals"""
import numpy as np
from scipy.ndimage import map_coordinates, spline_filter, gaussian_filter1d

VC = 50.0; USEAM = .36; STR_U1 = .055; STR_LEN = 118.0; SNAP_IN = 19.0; CW = 48.0; RC = 13.0
PXMM = 8.8; TEX = 4096


class Cloth:
    def __init__(s, f="Work/hands/sleeve.npz"):
        d = np.load(f); P = d["P"].astype(float); s.sv = d["sv"]; s.L = s.sv[-1]; s.nv, s.nu = P.shape[:2]; s.pad = 12
        P = gaussian_filter1d(P, .8, axis=0, mode="nearest"); P = gaussian_filter1d(P, .8, axis=1, mode="wrap")
        th = np.arange(s.nu) / s.nu * 2 * np.pi; k = np.clip(1 - (s.sv - 46) / 30, 0, 1)[:, None]; k = k * k * (3 - 2 * k)      # the cuff is a soft real thing, not a perfect ring
        d2 = 1.5 * np.sin(2 * th + 1.1) + .9 * np.sin(3 * th + 2.3) + .5 * np.sin(5 * th + .4); fl = np.clip(1 - s.sv / 40, 0, 1)[:, None] ** 1.5 * (.9 + .9 * np.sin(3 * th + .3) + .45 * np.sin(7 * th))
        c = P.mean(1, keepdims=True); r = P - c; r[..., 0] = 0; r /= np.linalg.norm(r, axis=-1, keepdims=True); P = P + r * (d2[None] * k + fl)[..., None]
        s.P = P; Q = np.concatenate([P[:, -s.pad:], P, P[:, :s.pad]], 1); s.c = [spline_filter(Q[..., i], mode="nearest") for i in range(3)]
        e = np.linalg.norm(np.roll(P, -1, 1) - P, axis=-1); s.per = gaussian_filter1d(e.sum(1), 6)

    def pos(s, u, v):
        u = np.asarray(u, float) % 1; q = np.stack([np.asarray(v, float) / s.L * (s.nv - 1), u * s.nu + s.pad]); return np.stack([map_coordinates(c, q, order=3, mode="nearest", prefilter=False) for c in s.c], -1)

    def nrm(s, u, v):
        eu, ev = .6 / s.nu, .8; v = np.clip(v, ev, s.L - ev); n = np.cross(s.pos(u + eu, v) - s.pos(u - eu, v), s.pos(u, v + ev) - s.pos(u, v - ev)); n /= np.linalg.norm(n, axis=-1, keepdims=True); return -n if s.sgn() else n

    _s = None
    def sgn(s):
        if s._s is None:
            s._s = False; n = s.nrm(np.array([0.0]), np.array([30.0])); s._s = bool(n[0, 1] < 0)
        return s._s

    def off(s, u, v, h):
        h = np.asarray(h, float); ve = np.minimum(np.asarray(v, float), 0); vv = np.maximum(v, 0); p = s.pos(u, vv) + s.nrm(u, vv) * h[..., None]; p[..., 0] -= ve; return p

    def perim(s, v): return np.interp(v, s.sv, s.per)


def grid(nr, nc, wrap=False):
    i, j = np.meshgrid(np.arange(nr - 1), np.arange(nc - 1), indexing="ij"); a = i * nc + j
    q = np.stack([a, a + 1, a + nc + 1, a + nc], -1).reshape(-1, 4); return q


def snap_profile(): return np.array([[0, 1.95], [2.2, 1.93], [4.4, 1.72], [5.7, 1.38], [6.5, 1.0], [7.05, .62], [7.35, .2], [7.4, -.25], [7.4, -1.2]])


def build(cl=None, nu=100, body_step=3.5):
    cl = cl or Cloth(); parts = []
    pc = float(cl.perim(25)); mmx = lambda mm: mm * PXMM / TEX

    def put(P, Q, uv, lay, A, S, B=None):
        n = len(P); parts.append(dict(P=P, Q=Q, uv=uv, LAY=np.full(n, lay), A=A, S=S, B=np.full(n, 99.) if B is None else B))
    # body
    s = np.r_[38, 43, np.arange(47, cl.L - 1, body_step), cl.L - .5]; f = np.linspace(0, 1, nu + 1); U, S = np.meshgrid(USEAM + f, s); F = np.tile(f, (len(s), 1))
    P = cl.off(U, S, np.zeros_like(U)).reshape(-1, 3); A = ((F - 0) * cl.perim(S)).ravel()
    uv = np.stack([.004 + F * .992, 1 - .004 - (S - 38) * PXMM / TEX], -1).reshape(-1, 2); put(P, grid(len(s), nu + 1), uv, 0, A, S.ravel()); ybot = 1 - .004 - (cl.L - 38) * PXMM / TEX
    # cuff: lining - hem - outside - back edge
    prof = np.array([[80, -3.2], [76, -3.2], [72, -3.2], [68, -3.2], [64, -3.1], [60, -2.9], [56, -2.6], [52, -2.2], [46, -1.6], [35, -1.5], [22, -1.5], [9, -1.5], [3, -1.45], [1.0, -1.2], [.2, -.6], [0, .2], [.2, 1.1], [.8, 1.75], [2.0, 2.1], [5, 2.2], [9, 2.2], [14, 2.2], [19, 2.2], [24, 2.2], [29, 2.2], [34, 2.2], [39, 2.2], [43, 2.2], [46, 2.1], [47.2, 1.75], [47.9, 1.1], [48, .3], [47.6, -.3]])
    nc = 128; f = np.linspace(0, 1, nc + 1); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]; ih = 15; y = np.where(np.arange(len(prof)) < ih, (l - l[ih]) * .4, l - l[ih]) * PXMM / TEX
    U, S = np.meshgrid(USEAM + f, prof[:, 0]); H = np.tile(prof[:, 1:], (1, nc + 1)); P = cl.off(U, S, H).reshape(-1, 3); y0 = ybot - .006 - (l[ih]) * .4 * PXMM / TEX
    y1 = y0 - 0.0; uv = np.stack([.004 + np.tile(f, (len(prof), 1)) * mmx(pc), (y1 - 0) - np.tile(y[:, None], (1, nc + 1)) - 0], -1).reshape(-1, 2)
    lay = np.where(np.arange(len(prof)) < ih, 2, 1); q = grid(len(prof), nc + 1)[:, ::-1]; put(P, q, uv, 1, (np.tile(f, (len(prof), 1)) * pc).ravel(), S.ravel()); parts[-1]["LAY"] = np.repeat(lay, nc + 1)
    # strap: straight start (sewn in), rounded end with the snap; a = distance from the end
    un = lambda a: STR_U1 + a / pc; c0 = CW / 2; hw = lambda a: CW / 2 + .5 - np.where(a < RC, RC - np.sqrt(np.maximum(RC ** 2 - (RC - a) ** 2, 0)), 0)
    a = np.r_[0, .5, 1.3, 2.6, 4.4, 6.8, 9.8, np.arange(RC, STR_LEN, 4.0), STR_LEN]; t = np.linspace(-1, 1, 19); t = np.sign(t) * (1 - (1 - abs(t)) ** 1.25)
    AA, TT = np.meshgrid(a, t, indexing="ij"); IN = 1.0; HW = hw(AA) - IN; SS = c0 + TT * HW; AI = AA * (1 - IN / STR_LEN) + IN
    def top(a, s): return 4.0 - .7 * np.exp(-(((a - SNAP_IN) ** 2 + (s - c0) ** 2) / 81.)) + .25 * np.sin(a * .11 + .4) - 1.7 * np.clip((a - STR_LEN + 9) / 9, 0, 1) ** 1.5
    bd = np.minimum(np.where(AI < RC, RC - np.hypot(np.maximum(RC - AI, 0), np.maximum(abs(SS - c0) - (CW / 2 + .5 - RC), 0)), 99), np.minimum(CW / 2 + .5 - abs(SS - c0), AI))
    P = cl.off(un(AI), SS, top(AI, SS)).reshape(-1, 3); xs = .004 + mmx(pc) + .008; ys = lambda s: y0 - .004 - np.asarray(s) * PXMM / TEX
    put(P, grid(len(a), len(t))[:, ::-1], np.stack([xs + mmx(AI + 1), ys(SS + 1)], -1).reshape(-1, 2), 3, AI.ravel(), SS.ravel(), bd.ravel())
    n1, n2 = len(a), len(t); idx = np.arange(n1 * n2).reshape(n1, n2); loop = np.r_[idx[::-1, 0], idx[0, 1:-1], idx[:, -1]]; la, ls = AI.ravel()[loop], SS.ravel()[loop]
    da, ds = np.gradient(la), np.gradient(ls); m = np.hypot(da, ds) + 1e-9; na, ns = -ds / m, da / m
    if (na * (0 - la) + ns * (ls - c0) * 0)[len(loop) // 2] < 0: na, ns = -na, -ns
    E = [(0, 0), (.45, -.12), (.85, -.5), (1.0, -1.1), (.85, -1.8), (.3, -2.2)]; Pe, Ue, Ae, Se = [], [], [], []
    for o, h in E: aa, ss = la + na * o, ls + ns * o; Pe.append(cl.off(un(aa), ss, top(la, ls) + h)); q = o - h; Ue.append(np.stack([xs + mmx(la + na * q * .8 + 1), ys(ls + ns * q * .8 + 1)], -1)); Ae.append(aa); Se.append(ss)
    put(np.concatenate(Pe), grid(len(E), len(loop)), np.concatenate(Ue), 5, np.concatenate(Ae), np.concatenate(Se), np.repeat([1, .5, .1, 0, 0, 0], len(loop)).astype(float))
    # snap
    pr = snap_profile(); k = 40; an = np.linspace(0, 2 * np.pi, k + 1); u0 = un(SNAP_IN); C = cl.off(np.array([u0]), np.array([c0]), np.array([3.55]))[0]; n = cl.nrm(np.array([u0]), np.array([c0]))[0]
    tx = cl.pos(np.array([u0]), np.array([c0 + 2.]))[0] - cl.pos(np.array([u0]), np.array([c0 - 2.]))[0]; tx -= n * (n @ tx); tx /= np.linalg.norm(tx); ty = np.cross(n, tx)
    P = (C + pr[:, 0, None, None] * (np.cos(an)[None, :, None] * tx + np.sin(an)[None, :, None] * ty) + pr[:, 1, None, None] * n).reshape(-1, 3); arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pr, axis=0), axis=1))]
    cu = np.array([xs + mmx(STR_LEN + 6 + 20), ys(22)]); uv = (cu + arc[:, None, None] * 1.9 * PXMM / TEX * np.stack([np.cos(an), np.sin(an)], -1)[None]).reshape(-1, 2)
    put(P, grid(len(pr), k + 1), uv, 4, np.repeat(pr[:, 0], k + 1), np.repeat(pr[:, 1], k + 1))
    # join
    off = 0; Ps, Ts, UVs = [], [], []; K = {k: [] for k in ("LAY", "A", "S", "B")}; smooth = []
    for p in parts:
        Q = p["Q"]; T = np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]]); ar = np.linalg.norm(np.cross(p["P"][T[:, 1]] - p["P"][T[:, 0]], p["P"][T[:, 2]] - p["P"][T[:, 0]]), axis=1); T = T[ar > 1e-6]
        c = p["P"][T].mean(1); nn = np.cross(p["P"][T[:, 1]] - p["P"][T[:, 0]], p["P"][T[:, 2]] - p["P"][T[:, 0]]); out = c - np.stack([c[:, 0], 0 * c[:, 0], 0 * c[:, 0] - 4], 1)
        l0 = p["LAY"][T[:, 0]]; score = (nn * out).sum(1) * np.where(l0 == 2, -1, 1)
        if score.sum() < 0: T = T[:, ::-1]
        # smooth normals across the closed seam: weld by position
        key = np.round(p["P"], 3); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel(); nf = np.cross(p["P"][T[:, 1]] - p["P"][T[:, 0]], p["P"][T[:, 2]] - p["P"][T[:, 0]]); N = np.zeros((inv.max() + 1, 3))
        for i in range(3): np.add.at(N, inv[T[:, i]], nf)
        N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12); smooth.append(N[inv]); Ps.append(p["P"]); Ts.append(T + off); UVs.append(p["uv"]); off += len(p["P"])
        for k in K: K[k].append(p[k])
    r = dict(P=np.concatenate(Ps), T=np.concatenate(Ts), UV=np.concatenate(UVs), N=np.concatenate(smooth)); r.update({k: np.concatenate(v) for k, v in K.items()}); r["pc"] = pc; return r


def relief(LAY, A, S, B, per):
    """torch: (height mm, stitch mask, seam mask) of the sewing; per = perimeter in mm at S"""
    import torch
    h = torch.zeros_like(A); st = h.clone(); sm = h.clone(); c0 = CW / 2

    def row(d, along, m, pitch=3.3, ln=.78, rad=.40):
        nonlocal h, st
        t = ((along / pitch) % 1 - .5).abs() * pitch; k = (1 - (d / rad) ** 2 - ((t - ln).clamp(min=0) / rad) ** 2).clamp(min=0).sqrt() * m
        puck = (.30 + .14 * torch.cos(2 * np.pi * along / pitch)) * torch.exp(-(d / 1.5) ** 2) * m; h = h - puck + .42 * k; st = torch.maximum(st, k)
    m = (LAY == 1).float(); row(S - 4.6, A, m); row(S - 43.4, A, m); h = h + m * .12 * torch.sin(A * .8 + torch.sin(A * .23) * 2) * (torch.exp(-((S - 5) / 4) ** 2) + torch.exp(-((S - 43) / 4) ** 2))
    m = ((LAY == 3) | (LAY == 5)).float(); dy = (S - c0).abs() - (CW / 2 + .5 - RC); th = torch.atan2(dy.clamp(min=0), (RC - A).clamp(min=1e-3))
    al = torch.where(A > RC, 40 + A, torch.where(dy > 0, 40 + RC - (np.pi / 2 - th) * (RC - 4.4), S * 1.0)); row(B - 4.4, al, m)
    h = h + m * .12 * torch.sin(al * .8 + torch.sin(al * .23) * 2) * torch.exp(-((B - 4.4) / 4) ** 2)
    m = (LAY == 0).float(); d = torch.minimum(A, per - A); a = torch.where(A < per / 2, A, A - per)                       # felled seam: band from a = 0 to 9 mm
    band = torch.sigmoid((a + .2) / .16) * torch.sigmoid((9.2 - a) / .35); h = h + m * .75 * band - m * .35 * torch.exp(-((a + .5) / .5) ** 2); sm = m * torch.exp(-((a + .3) / .5) ** 2)
    row(a - 2.2, S, m); row(a - 7.2, S + 1.2, m); h = h + m * .10 * torch.sin(S * .7 + torch.sin(S * .19) * 2) * torch.exp(-((a - 4.5) / 6) ** 2)
    return h, st, sm


if __name__ == "__main__":
    import sys, rast; from PIL import Image
    m = build(); print({k: np.shape(v) for k, v in m.items()}, "uv", m["UV"].min(0), m["UV"].max(0)); np.savez("Work/hands/sleeve_mesh.npz", **m)
    P, T, N = m["P"], m["T"], m["N"]; C = np.array([[.75, .78, .6], [.8, .8, .6], [.6, .5, .4], [.85, .8, .55], [.7, .7, .75], [.9, .7, .5]])[m["LAY"].astype(int)]
    V = [((0, 0, -1), (0, 1, 0)), ((0, 0, 1), (0, -1, 0)), ((0, -1, 0), (0, 0, 1)), ((0, 1, 0), (0, 0, 1))]
    ims = [rast.view(P, T, d, u, (-215, 0, 0), 420, (1000, 460), N=N, C=C) for d, u in V] + [rast.view(P, T, (-.45, -.6, -.55), (0, 0, 1), (-45, 0, 0), 130, (1000, 700), N=N, C=C)[:460], rast.view(P, T, (-.3, -.8, -.45), (0, 0, 1), (-45, 0, 0), 130, (1000, 700), N=N, C=C, wire=True)[:460]]
    Image.fromarray(rast.sheet(ims, 2)).save("Work/hands/pv_sl.png")
