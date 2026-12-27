"""Stage 4: relief from the normal maps (after Nehab et al. 2005, scalar displacement along the base normal, solved on the GPU).
    python Scripts/dinokit/refine.py triceratops [--src fit.npz --dst high.npz]
Two passes: the big forms (blurred normals, wide blending between the pictures, screening length `big`) and then the fine relief
(sharp maps, nearly one picture per place, screening length `fine`)."""
import sys, os, argparse, importlib, time
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
import mesh as M, raster as R, cams as C
DEV = R.DEV; t = C.t; DETAIL_GAIN = 1.0


def noise3(P, f, seed=0):
    """cheap smooth noise -1..1 at points (sum of rotated sines)"""
    g = torch.Generator(device="cpu").manual_seed(seed); s = 0
    for i in range(8):
        k = torch.randn(3, generator=g).to(DEV); k = k / k.norm() * f * (1 + .35 * i % 1.7); s = s + torch.sin(P @ k * 6.283 + i * 1.7)
    return s / 4


def calibrate(c, n, N, co, e):
    """painted normal maps are a little too flat or tilted: gain and bias of x and y against the smooth mesh, found once per picture on the blurred map"""
    if not c.key.startswith("paint") or c.pseudo is not None: return n
    if not hasattr(c, "cal"):
        m = torch.stack([N @ c.u, -(N @ c.v), -(N @ c.d)], 1); k = (co > .35) & (e > .08); c.cal = []
        for a in (0, 1):
            x, y = m[k, a], n[k, a]; mx, my = x.mean(), y.mean(); g = float((y.std() / x.std().clamp(min=1e-3)).clamp(.45, 1.2)) if int(k.sum()) > 2000 else 1.0; c.cal.append((g, float((my - g * mx).clamp(-.4, .4)) if int(k.sum()) > 2000 else 0.0))
        print("  normal map", c.name, "gain/bias x", np.round(c.cal[0], 2), "y", np.round(c.cal[1], 2), flush=True)
    xy = torch.stack([(n[:, a] - c.cal[a][1]) / c.cal[a][0] for a in (0, 1)], 1); l = xy.norm(dim=1, keepdim=True); xy = xy * (l.clamp(max=.985) / l.clamp(min=1e-6)); return torch.cat([xy, torch.sqrt((1 - (xy ** 2).sum(1, keepdim=True)).clamp(min=1e-4))], 1)


def targets(cams, P, N, blur, power, edge, N0=None, L=None):
    """weighted mean of the picture normals in body space; returns unit normals and confidence"""
    acc = torch.zeros_like(P); best = torch.zeros(len(P), device=DEV); wsum = torch.zeros(len(P), device=DEV); nz = noise3(P, 2.3)
    for i, c in enumerate(cams):
        if not c.path("normal"): continue
        im = c.load("normal", blur); sep = c.key.startswith("paint") and c.pseudo is None and blur < .02; lo = c.load("normal", .035) if sep else None      # Astra flattens the big forms, not the detail: correct only the blurred part
        for mir in ((False, True) if c.mirror else (False,)):
            Pq, Nq = (P * C.MIR, N * C.MIR) if mir else (P, N)
            x, y, co, e = c.view(Pq, Nq); n = R.sample(im, x, y)
            if sep:
                l0 = R.sample(lo, x, y); l0 = l0 / l0.norm(dim=1, keepdim=True).clamp(min=1e-6); lc = calibrate(c, l0, Nq, co, e); sl = lambda a: a[:, :2] / a[:, 2:3].clamp(min=.3); de = (sl(n) - sl(l0)).clamp(-2.5, 2.5) * DETAIL_GAIN
                h = torch.cat([de, torch.ones_like(de[:, :1])], 1); h = h / h.norm(dim=1, keepdim=True); a_ = lc + t([0, 0, 1.0]); b_ = h * t([-1, -1, 1.0]); n = a_ * (a_ * b_).sum(1, keepdim=True) / a_[:, 2:3].clamp(min=1e-3) - b_; n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-6)
            else: n = calibrate(c, n, Nq, co, e)
            n = c.to_body(n)
            if mir: n = n * C.MIR
            if L is not None and c.name == "side": co = torch.where(L, co * .12, co)                     # the side picture has its own rim of the frill
            w = c.prio * co.clamp(min=0) * (1 + .22 * nz * (1 if i % 2 else -1)) * (e / edge).clamp(0, 1); w = w.clamp(min=0) ** power
            acc += n * w[:, None]; wsum += w; best = torch.maximum(best, w)
        del im, lo
    ln = acc.norm(dim=1, keepdim=True)
    return acc / ln.clamp(min=1e-9), wsum


def solve(P, N, T, Nt, conf, length, it=600, floor=.03, maxang=68):
    """displacement d along N so that the surface gets the normals Nt; `length` = screening length in metres"""
    e = t(M.edges(T.cpu().numpy())).long(); i, j = e[:, 0], e[:, 1]
    # keep targets inside a cone around the base normal
    c = (Nt * N).sum(1); lim = np.cos(np.radians(maxang)); tang = Nt - c[:, None] * N; tl = tang.norm(dim=1).clamp(min=1e-9)
    s = torch.minimum(tl, torch.full_like(tl, np.sin(np.radians(maxang)))); s = torch.where(c < lim, torch.full_like(s, np.sin(np.radians(maxang))), s)
    Nt = N * torch.sqrt((1 - s * s).clamp(min=0))[:, None] + tang / tl[:, None] * s[:, None]
    cf = conf / (conf + .02)
    Nm = Nt[i] + Nt[j]; Nm = Nm / Nm.norm(dim=1, keepdim=True).clamp(min=1e-9); B = N[i] + N[j]; B = B / B.norm(dim=1, keepdim=True).clamp(min=1e-9)
    E = P[j] - P[i]; h = float(E.norm(dim=1).mean()); w = torch.minimum(cf[i], cf[j])
    rows = []
    for V, ww in ((Nm, w), (B, (1 - w) * 1.0 + floor)):
        k = ww.sqrt(); rows.append(((N[i] * V).sum(1) * k, (N[j] * V).sum(1) * k, (E * V).sum(1) * k))
    lam = 1.5 * (h / length) ** 2; n = len(P)
    def AT(r, a, b): return torch.zeros(n, device=DEV).index_add_(0, j, r * b).index_add_(0, i, -r * a)
    def A(x):
        x = x[:, 0]; y = lam * x
        for a, b, _ in rows: y = y + AT(b * x[j] - a * x[i], a, b)
        return y[:, None]
    rhs = sum(AT(-g, a, b) for a, b, g in rows)[:, None]
    D = torch.full((n,), lam, device=DEV)
    for a, b, _ in rows: D.index_add_(0, j, b * b).index_add_(0, i, a * a)
    x = M.cg(A, rhs, it=it, tol=1e-4, M=1 / D)[:, 0]
    return x


def tnormals(P, T):
    fn = torch.linalg.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); N = torch.zeros_like(P)
    for k in range(3): N.index_add_(0, T[:, k], fn)
    return N / N.norm(dim=1, keepdim=True).clamp(min=1e-20)


def thickness(P, N, cap=.30):
    """distance to the opposite side of thin parts (frill, horn and tail tips, beak hook), metres, at most cap"""
    from scipy.spatial import cKDTree
    s = max(1, len(P) // 300000); a, b = P[::s], N[::s]; k = .12; d, i = cKDTree(np.concatenate([a, b * k], 1)).query(np.concatenate([P, -N * k], 1), workers=4, distance_upper_bound=cap + .15)
    ok = np.isfinite(d); r = np.full(len(P), cap); j = i[ok]; q = np.linalg.norm(P[ok] - a[j], axis=1); opp = (N[ok] * b[j]).sum(1) < -.2; r[np.nonzero(ok)[0][opp]] = np.minimum(q[opp], cap); return r


def smooth_n(N, T, it):
    S = M.smoother_gpu(T, len(N))
    for _ in range(it): N = N * .4 + .6 * (S @ N)
    return N / N.norm(dim=1, keepdim=True).clamp(min=1e-9)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--src", default="fit.npz"); ap.add_argument("--dst", default="high.npz"); ap.add_argument("--big", type=float, default=.30); ap.add_argument("--fine", type=float, default=.10)
    ap.add_argument("--nobig", action="store_true"); ap.add_argument("--nosub", action="store_true"); a = ap.parse_args()
    sp = importlib.import_module(a.species); w = os.path.join(ROOT, "Work", "dinos", sp.FOLDER); b = np.load(os.path.join(w, a.src)); P, T, L = b["P"], b["T"], b["L"]; t0 = time.time()
    cs = C.load_cams(ROOT, sp.FOLDER, sp.CAMS); print([c.name for c in cs])
    sym = lambda x, m: (x + x[m]) / 2
    hard = [list(b["names"]).index(q) for q in getattr(sp, "NO_BIG", []) if q in list(b["names"])]
    lab = torch.as_tensor(np.isin(L, [list(b["names"]).index(q) for q in ("frill", "scute", "horn", "nosehorn", "nail") if q in list(b["names"])]), device=DEV); soft = torch.as_tensor(np.isin(L, hard), device=DEV).float()[:, None]
    S_ = M.smoother_gpu(T, len(P))                    # 1 = far from hard parts, 0 on them, fades over about 6 cm
    dst = soft.clone()
    for i in range(7): dst = torch.maximum(dst, (S_ @ (dst > .01).float() > 0).float() * (1 - (i + 1) / 7) * (dst < 1).float())
    soft = (1 - dst[:, 0]).clamp(0, 1)
    if not a.nobig and any(c.path("normal") for c in cs):
        for _ in range(2):
            X, TT = t(P), torch.as_tensor(T, dtype=torch.int64, device=DEV); N = tnormals(X, TT); [c.depth(X, TT) for c in cs]
            Nt, cf = targets(cs, X, N, .035, 2.0, .10, L=lab); cf = cf * soft
            d = solve(X, N, TT, Nt, cf, a.big, it=500); li = t(np.minimum(.10, .22 * M.smooth(thickness(P, N.cpu().numpy()), T, 6))).clamp(min=1e-4); d = torch.tanh(d / li) * li * soft
            d = M.smoother_gpu(T, len(P)) @ d[:, None]; d = d[:, 0]
            print("big forms mm 5/50/95%", np.round(np.percentile(d.cpu().numpy(), [5, 50, 95]) * 1000, 1), f"{time.time()-t0:.0f}s"); P = (X + d[:, None] * N).cpu().numpy().astype(np.float64)
        if getattr(sp, "FIT", None):                                        # the outlines come back to the pictures
            import fit as FT, json
            vd = os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER, "views"); J = json.load(open(os.path.join(vd, "views.json")))["views"]; P, h = FT.fit(P, T, {k: FT.View(vd, J[k], **o) for k, _, o in sp.FIT if k in J}, {k: q for k, q, _ in sp.FIT}, it=6, lam=(4e-3, 1.5e-3), maxd=.12)
        np.savez(os.path.join(w, "big.npz"), P=P, T=T, L=L, names=b["names"])
    if not a.nosub:
        P, T, Lf = M.loop_subdivide(P, T, [np.arange(len(P))[:, None].astype(float)]); n0 = len(L); r = M.subdivide(np.zeros((n0, 1)), b["T"], [])
        L2 = np.empty(len(P), L.dtype); L2[:n0] = L; ed = Lf[n0:, 0]
        # labels of the new vertices: one end of their edge
        e = np.concatenate([b["T"][:, [0, 1]], b["T"][:, [1, 2]], b["T"][:, [2, 0]]]); es = np.sort(e, 1); k = np.unique(es[:, 0].astype(np.int64) * n0 + es[:, 1]); L2[n0:] = L[k // n0]; L = L2
    X, TT = t(P), torch.as_tensor(T, dtype=torch.int64, device=DEV); N = tnormals(X, TT); print("high mesh", len(P), "verts", len(T), "tris"); [c.depth(X, TT) for c in cs]; [c.make_pseudo(X, TT, N) for c in cs if not c.path("normal")]
    thk2 = t(M.smooth(thickness(P, N.cpu().numpy()), T, 4))
    Ns = smooth_n(N, T, 4); lab2 = torch.as_tensor(np.isin(L, [list(b["names"]).index(q) for q in ("frill", "scute", "horn", "nosehorn", "nail") if q in list(b["names"])]), device=DEV); Nt, cf = targets(cs, X, N, .0022, 7.0, .03, L=lab2)
    d = solve(X, Ns, TT, Nt, cf, a.fine, it=400); lim = torch.where(torch.as_tensor(np.isin(L, [list(b["names"]).index("scute")]) if "scute" in list(b["names"]) else np.zeros(len(L), bool), device=DEV), .008, .035); lim = torch.minimum(lim, .16 * thk2).clamp(min=1e-4); d = torch.tanh(d / lim) * lim; print("fine relief mm 5/50/95%", np.round(np.percentile(d.cpu().numpy(), [5, 50, 95]) * 1000, 1), "seen", round(float((cf > .01).float().mean()), 3), f"{time.time()-t0:.0f}s")
    P2 = (X + d[:, None] * Ns).cpu().numpy(); np.savez(os.path.join(w, a.dst), P=P2.astype(np.float32), T=T.astype(np.int32), L=L, names=b["names"], d=d.cpu().numpy(), conf=cf.cpu().numpy(), base=P.astype(np.float32))


if __name__ == "__main__": main()
