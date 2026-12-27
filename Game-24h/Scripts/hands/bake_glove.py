"""Textures of the glove: T_Glove_C/_N/_ORM. python bake_glove.py [size] ; needs glove_cut, glove_uv, views/*.npz, References/hands/model_*"""
import sys, numpy as np, torch, cv2
from PIL import Image
import rig, sdf, seams, clay, rast, views2uv as vu
T, DEV = vu.T, vu.DEV


def texels(size):
    d = np.load("Work/hands/glove_cut.npz"); uv = np.load("Work/hands/glove_uv.npz")["UV"]; P, Tr = d["P"], d["T"]; xy = T(uv.reshape(-1, 2)) * size; xy[:, 1] = size - xy[:, 1]
    tc = torch.arange(len(Tr) * 3, device=DEV).reshape(-1, 3); tid, bc = rast.raster(xy, torch.zeros(len(xy), device=DEV), tc, size, size); m = tid >= 0; p = (T(P[Tr])[tid[m]] * bc[m][:, :, None]).sum(1); return m, p, Tr, tid


def gather(p, n, fid, need=("back", "palm", "thumb", "pinky", "fingers")):
    """blend the Astra answers of all guide views on surface points p with normals n: detail colour, low colour, relief gradient (3d) and their weights"""
    n_tx = len(p)
    col = torch.zeros(n_tx, 3, device=DEV); wc = torch.zeros(n_tx, device=DEV); low = col.clone(); wl = wc.clone(); G = col.clone(); wg = wc.clone(); gain = {}
    def add(vw, npz, sel, f, r, u, c, x0, y0, w, h, bias):
        nonlocal col, wc, low, wl, G, wg
        q = p[sel] - T(c); x = (q @ T(r)) / vw["px"] + x0 + w / 2 - .5; y = -(q @ T(u)) / vw["px"] + y0 + h / 2 - .5; Pm = npz["P"]; ok = (x > x0 + 1) & (x < x0 + w - 2) & (y > y0 + 1) & (y < y0 + h - 2); s = vu.sample(Pm, x, y); vis = ((s - p[sel]).norm(dim=1) < 1.6) & ok
        cs = -(n[sel] @ T(f)); e = vu.sample(vw["edge"], x, y); a = (cs - .18).clamp(min=0) * vis * e; ws = a ** 5 * bias; wm = a ** 2 * bias; j = torch.nonzero(sel)[:, 0]
        col.index_add_(0, j, vu.sample(vw["col"], x, y) * ws[:, None]); wc.index_add_(0, j, ws); low.index_add_(0, j, vu.sample(vw["low"], x, y) * wm[:, None]); wl.index_add_(0, j, wm)
        if vw["g"] is not None: g = vu.sample(vw["g"], x, y); G.index_add_(0, j, (g[:, :1] * T(r) + g[:, 1:] * T(u)) * ws[:, None]); wg.index_add_(0, j, ws)
    V = {k: vu.view(k, f"Work/hands/views/{k}.npz") for k in ("back", "palm", "thumb", "pinky", "fingers")}; have = [k for k in V if V[k]]; print("views", have, "relief", [k for k in have if V[k]["g"] is not None], flush=True)
    ref = np.median(V[have[0]]["low"][V[have[0]]["mask"]], axis=0)
    for k in have:                                                          # same mean colour in every view
        md = np.median(V[k]["low"][V[k]["mask"]], axis=0); g = (ref / md) ** .8; V[k]["low"] = V[k]["low"] * g; V[k]["col"] = V[k]["col"] * g
    al = torch.ones(n_tx, dtype=torch.bool, device=DEV)
    for k in have:
        z = np.load(f"Work/hands/views/{k}.npz")
        if k == "fingers":
            for nm, side, (x0, y0, w, h), f, r, u, c in clay.finger_cells(): add(V[k], z, fid == ["thumb", *rig.FN].index(nm), f, r, u, c, x0, y0, w, h, .8)
        else: f, r, u, c, w = clay.basis(k); add(V[k], z, al, f, r, u, c, 0, 0, clay.W, clay.H, 1.0)
    G = G / wg.clamp(min=1e-6)[:, None]; return col / wc.clamp(min=1e-6)[:, None], wc, low / wl.clamp(min=1e-6)[:, None], wl, G - (G * n).sum(1, keepdim=True) * n


def fingers_of(p):
    out = []
    for c in p.split(400000):
        pal, fs = sdf.hand(c, parts=True); D = torch.stack([fs[k] for k in ("thumb", *rig.FN)], 1); v, i = D.min(1); out.append(torch.where(v < 1.0, i, torch.full_like(i, -1)))
    return torch.cat(out)


def displace():
    """folds of the leather as real relief on the vertices: least squares height field on the mesh whose gradient follows the projected relief"""
    import scipy.sparse as sp, scipy.sparse.linalg as spl, skin
    with torch.no_grad():
        d = np.load("Work/hands/glove_cut.npz"); P, Tr = d["P"], d["T"]; p = T(P); n = sdf.grad(sdf.hand, p, .3); *_, G = gather(p, n, fingers_of(p)); x = p[:, 0]; G = G * ((x + 6) / 5).clamp(0, 1)[:, None]; G = G.cpu().numpy(); ds = torch.stack([seams.coords(p, k)[0] for k in seams.seams()], 1).min(1).values.cpu().numpy()
    G *= np.clip((ds - 1.0) / 2.0, 0, 1)[:, None]; W, A = skin.cotan(P, Tr); C = sp.triu(W).tocoo(); i, j, w = C.row, C.col, C.data; g = ((G[i] + G[j]) / 2 * (P[j] - P[i])).sum(1); D = sp.coo_matrix((np.r_[-np.ones(len(i)), np.ones(len(i))], (np.r_[np.arange(len(i))] .repeat(1).tolist() * 2, np.r_[i, j])), (len(i), len(P))).tocsr(); K = D.T @ sp.diags(w) @ D + sp.diags(A) * (1 / 5.0 ** 2)
    h = spl.spsolve(K.tocsc(), D.T @ (w * g)); h = np.clip(h, -1.3, 1.3); hem = T(P)
    with torch.no_grad(): hs = seams.relief(p, stitches=False)[0].cpu().numpy()
    k = P[:, 0] < -4; h[k] = hs[k] * .9; np.save("Work/hands/glove_disp.npy", h); print("relief on vertices, mm: rms", h.std().round(3), "min", h.min().round(2), "max", h.max().round(2))


def main(size=4096, out="Source_Assets/hands/T_Glove"):
    with torch.no_grad():
        m, p, Tr, tid = texels(size); n_tx = len(p); print("texels", n_tx, flush=True)
        pn, nn = [], []
        for c in p.split(400000):
            for _ in range(3): g = sdf.grad(sdf.hand, c); c = c - sdf.hand(c)[:, None] * g
            pn.append(c); nn.append(sdf.grad(sdf.hand, c))
        p = torch.cat(pn); n = torch.cat(nn); del pn, nn
        fid = fingers_of(p)
        col, wc, low, wl, G = gather(p, n, fid); good = (wl > 1e-3)
        full = lambda a, bg=0.: _full(a, m, size, bg)
        # holes (deep between the fingers): spread the colour of the neighbourhood
        L = full(low); hole = np.zeros((size, size), bool); hole[m.cpu().numpy()] = (~good).cpu().numpy(); msk = m.cpu().numpy(); L = vu.dilate(L, msk & ~hole); print("unseen texels %.2f %%" % (100 * hole.sum() / msk.sum()))
        conf = full((wc > .004).float() * (wc / .03).clamp(max=1)); C = full(col); pxmm = float(np.sqrt(msk.sum() / 61104.)); print("px/mm", pxmm)
        s = lambda a, mm: cv2.GaussianBlur(a, (0, 0), mm * pxmm)
        ratio = np.where(conf[..., None] > 0, C / np.maximum(L, 2e-3), 1); ratio = s(np.clip(ratio, .25, 3).astype(np.float32), .30) ** .9; ratio = 1 + (ratio - 1) * conf[..., None]
        td = vu.tile_detail("References/hands/leather_C.png", 60, pxmm, size); lum = td.mean(-1); td = lum[..., None] ** .55 * (td / np.maximum(lum[..., None], .05)) ** .3
        # relief of the seams, exact
        hs, st, gr, ds = [], [], [], []
        for c in p.split(300000): a, b, g = seams.relief(c); hs.append(a); st.append(b); gr.append(g); ds.append(torch.stack([seams.coords(c, k)[0] for k in seams.seams()], 1).min(1).values)
        hs, st, gr, ds = map(torch.cat, (hs, st, gr, ds)); x = p[:, 0]; keep = torch.maximum(((ds - 2.2) / 1.6).clamp(0, 1) * ((x + 6) / 5).clamp(0, 1), torch.zeros_like(ds)); G = G - (G * n).sum(1, keepdim=True) * n
        ST, GR, DS = full(st), full(gr), full(ds, 99.)
        # uv jacobian -> gradient of heights given in uv space
        grain = (s(lum - 1, .05) * .055).astype(np.float32); H = full(hs) + grain * (1 - ST) * 1.0; H = vu.dilate(H, msk)
        Pt = vu.dilate(full(p), msk); g3 = grad3(H, Pt, msk, m); G = (G * keep[:, None] * 1.0 + g3); G = G * (1.7 / G.norm(dim=1, keepdim=True).clamp(min=1.7)); nh = n - (G - (G * n).sum(1, keepdim=True) * n); nh = nh / nh.norm(dim=1, keepdim=True)
        np.savez("Work/hands/glove_bake.npz", mask=np.packbits(msk), n=nh.cpu().numpy().astype(np.float16), size=size)
        # mesoscopic relief for the vertices of the game mesh
        ao = torch.ones(n_tx, device=DEV)
        for t in (2., 5., 10.): ao = ao - .20 * (1 - (sdf.fast(p + n * t) / t).clamp(0, 1))
        AO = full(ao.clamp(.25, 1)); crease = np.clip(1.15 - s(np.clip(ratio.mean(-1), .3, 2), .15), 0, 1)
        # wear: finger tips, knuckles, ridges of the seams get rubbed and shiny
        loc = lambda k: (p - T(rig.H0[rig.IDX[k]])) @ T(rig.R0[rig.IDX[k]]); wear = torch.zeros(n_tx, device=DEV)
        for i, k in enumerate(["thumb", *rig.FN]):
            q = loc(k + "_03"); L3 = float(rig.LEN[rig.IDX[k + "_03"]]); wear = torch.maximum(wear, (fid == i) * torch.exp(-((q[:, 0] - L3 * .8) / (L3 * .45)) ** 2) * torch.sigmoid(-(q[:, 2] - 3) / 3) * .9)
            for j, rr in (("_02", 7.), ("_01" if k != "thumb" else "_02", 11.)): q = loc(k + j); wear = torch.maximum(wear, torch.exp(-(q[:, 0] ** 2 + q[:, 1] ** 2 * .8) / rr ** 2) * torch.sigmoid((q[:, 2] - 6) / 1.5) * .8)
        WE = np.clip(full(wear) * (.75 + .5 * s(lum, 1.5)), 0, 1); ridge = np.exp(-((DS - .8) / .6) ** 2) * msk
        gap = lambda a: a[..., None]
        seen = gap(s(np.clip(conf, 0, 1), .8)); A = L * ratio * td * (1 - .88 * seen) + np.clip(C, .004, .5) * (.75 + .25 * td) * .88 * seen; A = A * (1 + .14 * gap(WE) * np.array([1.0, .86, .7])) * (1 + .35 * gap(ridge) * np.array([1., .9, .75])) * (1 - .30 * gap(np.clip(GR, 0, 1) * (1 - ST))) * gap(.88 + .12 * AO)
        th = np.array([.36, .185, .075]) * (.75 + .5 * gap(ST)) * (.8 + .4 * gap(np.clip(lum, 0, 2) - .5)); A = A * (1 - gap(np.clip(ST * 3, 0, 1))) + th * gap(np.clip(ST * 3, 0, 1)); hem = np.clip((-24 - full(p[:, 0], 99.)) / 10, 0, 1); A = A * gap(1 - .55 * hem); med = np.median(A[msk].mean(-1)); A = A * (.092 / med); print('median', med)
        R = .56 - .17 * WE - .07 * ridge + .16 * np.clip(crease * 2, 0, 1) + .14 * np.clip(GR, 0, 1) - .10 * (s(lum, .1) - 1) - .05 * (s(lum, 2.) - 1) * 4; R = np.where(ST > .3, .72, R); R = np.clip(R, .26, .92)
        occ = np.clip(AO * (1 - .35 * np.clip(crease * 1.6, 0, 1)) * (1 - .25 * np.clip(GR, 0, 1)), 0, 1)
        sv = lambda a, f: Image.fromarray((np.clip(vu.dilate(a.astype(np.float32), msk), 0, 1) * 255 + .5).astype(np.uint8)).save(f)
        sv(vu.srgb(np.clip(A, 0, 1)), out + "_C.png"); sv(np.stack([occ, R, np.zeros_like(R)], -1), out + "_ORM.png"); print("mean colour", vu.srgb(A[msk].mean(0)), "mean roughness", R[msk].mean())


def _full(a, m, size, bg=0.):
    o = np.full((size, size) + tuple(a.shape[1:]), bg, np.float32); o[m.cpu().numpy()] = a.float().cpu().numpy(); return o


def grad3(H, P, msk, m):
    """surface gradient (3d vectors per covered texel) of a height map given in uv space"""
    dx = lambda a: (np.roll(a, -1, 1) - np.roll(a, 1, 1)) * .5; dy = lambda a: (np.roll(a, -1, 0) - np.roll(a, 1, 0)) * .5; i = msk; a, b = T(dx(P)[i]), T(dy(P)[i]); hu, hv = T(dx(H)[i]), T(dy(H)[i])
    E, F, G = (a * a).sum(1), (a * b).sum(1), (b * b).sum(1); D = (E * G - F * F).clamp(min=1e-9); return ((G * hu - F * hv) / D)[:, None] * a + ((E * hv - F * hu) / D)[:, None] * b


if __name__ == "__main__": displace() if sys.argv[1:] == ["displace"] else main(int(sys.argv[1]) if len(sys.argv) > 1 else 4096)
