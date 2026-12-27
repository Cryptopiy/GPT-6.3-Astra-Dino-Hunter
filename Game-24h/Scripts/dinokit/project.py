"""Projection of the pictures onto points of the high mesh, texture baking helpers (torch).

Colour: every picture is split into low and high frequencies. Low ones are blended widely between the pictures (no colour steps), high ones
nearly winner-takes-all with a noisy border (no double images). Pictures are first brought to the colour of the main view where they overlap."""
import numpy as np, torch, cv2
import raster as R, cams as C, refine as RF, mesh as M
DEV = R.DEV; t = C.t; PHOTO = .6


@M.patient
def split(im, mask, ppm, sig=.05):
    """linear colour (h,w,3 torch), mask (h,w,1) -> low, high = log ratio; done at reduced size for speed"""
    s = max(1, int(sig * ppm / 6)); a = im.cpu().numpy(); m = np.clip(mask.cpu().numpy(), 0, 1); m = (m > .6).astype(np.float32); h, w = a.shape[:2]
    f = lambda q: cv2.resize(q, (w // s, h // s), interpolation=cv2.INTER_AREA); k = sig * ppm / s
    A, B = f(a * m), f(m[..., 0]); L = cv2.GaussianBlur(A, (0, 0), k) / np.maximum(cv2.GaussianBlur(B, (0, 0), k), 1e-3)[..., None]
    L = np.clip(cv2.resize(L, (w, h), interpolation=cv2.INTER_LINEAR), .004, 1); hi = np.log(np.clip(a, .003, 1) / L)
    return t(L), t(np.clip(hi, -1.6, 1.4))


def weights_of(cams, P, N, edge, powers, nz_f=3.1, prio=None):
    """list over (cam, mirrored) of x, y, [w for every power]"""
    nz = RF.noise3(P, nz_f, 3); out = []
    for i, c in enumerate(cams):
        for mir in ((False, True) if c.mirror else (False,)):
            Pq, Nq = (P * C.MIR, N * C.MIR) if mir else (P, N); x, y, co, e = c.view(Pq, Nq)
            b = c.prio * co * (e / edge).clamp(0, 1); n = 1 + .25 * nz * (1 if (i + mir) % 2 else -1)
            out.append((c, mir, x, y, [(b * n).clamp(min=0) ** p for p in powers]))
    return out


def colour_gains(cams, P, N, main):
    """per picture rgb gain so that its low frequencies agree with the main view (then with the already adjusted ones)"""
    acc = None; g = {}
    order = sorted(cams, key=lambda c: c.key != main)
    val = torch.zeros_like(P); ws = torch.zeros(len(P), device=DEV)
    for c in order:
        if c.lo is None: continue
        to_gpu(c, "lo")
        v = torch.zeros_like(P); w = torch.zeros(len(P), device=DEV)
        for mir in ((False, True) if c.mirror else (False,)):
            Pq, Nq = (P * C.MIR, N * C.MIR) if mir else (P, N); x, y, co, e = c.view(Pq, Nq); q = co ** 2 * (e / .05).clamp(0, 1); v += R.sample(c.lo, x, y) * q[:, None]; w += q
        to_cpu(c, "lo")
        v = v / w.clamp(min=1e-6)[:, None]
        k = (w > .12) & (ws > .12)
        if c.key != main and int(k.sum()) > 500:
            r = torch.log((val[k] / ws[k, None]).clamp(min=.004) / v[k].clamp(min=.004)); g[c.key] = torch.exp(r.median(0).values).clamp(.4, 2.5)
        else: g[c.key] = torch.ones(3, device=DEV)
        val += v * g[c.key] * w[:, None]; ws += w
        print("  gain", c.key, np.round(g[c.key].cpu().numpy(), 3), "overlap", int(k.sum()))
    return g


def prepare(cams, P, T, normals=True):
    smoothed = None
    for c in cams:
        c.depth(P, T); c.lo = c.hi = c.nf = c.nb = None
        if normals and not c.path("normal"):
            if smoothed is None: smoothed = RF.smooth_n(RF.tnormals(P,T),T.cpu().numpy(),12)
            c.make_pseudo(P,T,smoothed)
        k = "albedo" if c.path("albedo") else ("color" if c.path("color") else "raw")
        if c.path(k):
            im = c.load(k); m = c.load("mask")
            if k == "albedo" and c.path("color"): im = torch.exp(torch.log(im.clamp(min=.004)) * (1 - PHOTO) + torch.log(c.load("color").clamp(min=.004)) * PHOTO)      # Astra's delit map is too flat: part of the photo stays
            c.lo, c.hi = split(im, m, c.ppm); c.lo, c.hi = c.lo.half().cpu(), c.hi.half().cpu(); del im, m


def to_gpu(c, *a):
    for k in a:
        v = getattr(c, k)
        if v is not None: setattr(c, k, v.float().to(DEV))


def to_cpu(c, *a):
    for k in a:
        v = getattr(c, k)
        if v is not None: setattr(c, k, v.half().cpu())


def project(cams, P, N, gains, chunk=3_000_000, normals=True, fine_blur=.0045, sample_points=None):
    """P,N points of the surface (torch). Returns linear albedo, confidence, detail normal offset in body space"""
    n = len(P); lo = torch.zeros((n, 3)); hi = torch.zeros((n, 3)); wl = torch.zeros(n); wh = torch.zeros(n); dn = torch.zeros((n, 3)); wn = torch.zeros(n)
    for ci, c in enumerate(cams):
        to_gpu(c, "lo", "hi"); nf = nb = None
        if normals and c.path("normal"): nf = c.load("normal"); nb = c.load("normal", fine_blur)
        for s in range(0, n, chunk):
            p, q = P[s:s + chunk].to(DEV), N[s:s + chunk].to(DEV)
            ref = sample_points[s:s+chunk].to(DEV) if sample_points is not None else None
            for _, mir, x, y, (a, b) in weights_of_one(c, ci, p, q):
                # Correct photographic landmarks without displacing the
                # geometry used by visibility, weights and occlusion.
                if ref is not None:
                    at=c.px(ref*C.MIR if mir else ref)
                    x,y=at[:,0],at[:,1]
                if c.lo is not None:
                    lo[s:s + chunk] += (R.sample(c.lo, x, y) * gains[c.key] * a[:, None]).cpu(); hi[s:s + chunk] += (R.sample(c.hi, x, y) * b[:, None]).cpu(); wl[s:s + chunk] += a.cpu(); wh[s:s + chunk] += b.cpu()
                if nf is not None:
                    d = c.to_body(R.sample(nf, x, y)) - c.to_body(R.sample(nb, x, y)); d = d * C.MIR if mir else d; dn[s:s + chunk] += (d * b[:, None]).cpu(); wn[s:s + chunk] += b.cpu()
        to_cpu(c, "lo", "hi"); del nf, nb; torch.cuda.empty_cache()
    alb = lo / wl.clamp(min=1e-24)[:, None] * torch.exp(hi / wh.clamp(min=1e-24)[:, None])
    return alb.clamp(0, 1), wl, dn / wn.clamp(min=1e-24)[:, None]


def weights_of_one(c, i, P, N, edge=.035, powers=(2.0, 9.0)):
    nz = RF.noise3(P, 3.1, 3)
    for mir in ((False, True) if c.mirror else (False,)):
        Pq, Nq = (P * C.MIR, N * C.MIR) if mir else (P, N); x, y, co, e = c.view(Pq, Nq)
        b = c.prio * co * (e / edge).clamp(0, 1); n = 1 + .25 * nz * (1 if (i + mir) % 2 else -1)
        yield c, mir, x, y, [(b * n).clamp(min=0) ** p for p in powers]


def ambient(P, N, T, dirs=160, dist=.30, px=1100):
    """ambient occlusion per vertex, only occluders nearer than `dist` count"""
    i = np.arange(dirs) + .5; ph = np.arccos(1 - 2 * i / dirs); th = np.pi * (1 + 5 ** .5) * i; D = np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)
    vis = torch.zeros(len(P), device=DEV); tot = torch.zeros(len(P), device=DEV); lo, hi = P.min(0).values, P.max(0).values; ce = (lo + hi) / 2; r = float((hi - lo).norm()) / 2
    for d in D:
        a = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < .9 else np.cross(d, [1.0, 0, 0]); a /= np.linalg.norm(a); b = np.cross(d, a); dd, a, b = t(d), t(a), t(b); Q = P - ce
        x, y = Q @ a, Q @ b; s = min(px * 2.2 / float(x.max() - x.min()), px * 2.2 / float(y.max() - y.min())); W, H = int(float(x.max() - x.min()) * s) + 3, int(float(y.max() - y.min()) * s) + 3
        q = torch.stack([(x - x.min()) * s + 1, (y - y.min()) * s + 1, -(Q @ dd)], 1); c = N @ dd; _, _, z = R.raster(q, T, W, H, need_bary=False)
        zz = R.sample(z.nan_to_num(posinf=99.)[..., None], q[:, 0], q[:, 1], "nearest")[:, 0]; gap = q[:, 2] - zz; tol = 2.5 / s * (1.2 - c.clamp(0, 1)) + .002
        ok = (gap < tol) | (gap > dist); w = c.clamp(min=0); vis += w * ok; tot += w
    return vis / tot.clamp(min=1e-6)


def curvature(P, N, T, it=2):
    """signed mean curvature like value per vertex: >0 ridge, <0 groove (1/m)"""
    S = M.smoother_gpu(T.cpu().numpy(), len(P)); d = S @ P - P
    h = (P[T[:, 0]] - P[T[:, 1]]).norm(dim=1).mean(); k = -(d * N).sum(1) / (h * h) * 2
    for _ in range(it): k = .5 * k + .5 * (S @ k[:, None])[:, 0]
    return k
