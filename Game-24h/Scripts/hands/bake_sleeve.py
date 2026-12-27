"""Textures of the sleeve: T_Sleeve_C/_N/_ORM (cloth, cuff, strap, snap). python bake_sleeve.py [size]"""
import sys, numpy as np, torch, cv2
from PIL import Image
import rast, sleeve, clay_sleeve as cs, views2uv as vu
from bake_glove import _full, grad3
T, DEV = vu.T, vu.DEV


def main(size=4096, out="Source_Assets/hands/T_Sleeve"):
    with torch.no_grad():
        d = np.load("Work/hands/sleeve_mesh.npz"); P, Tr, N, UV = d["P"], d["T"], d["N"], d["UV"]; LAY = d["LAY"]; cl = sleeve.Cloth()
        xy = T(UV) * size; xy[:, 1] = size - xy[:, 1]; t = torch.as_tensor(Tr.astype(np.int64), device=DEV); tid, bc = rast.raster(xy, torch.zeros(len(xy), device=DEV), t, size, size); m = tid >= 0; msk = m.cpu().numpy(); tt, b = t[tid[m]], bc[m][:, :, None]
        att = torch.stack([T(d[k]) for k in ("A", "S", "B")] + [T(cl.perim(d["S"]))], 1); g = lambda a: (a[tt] * b).sum(1); p, n, a = g(T(P)), g(T(N)), g(att); n = n / n.norm(dim=1, keepdim=True); lay = T(LAY)[tt[:, 0]]; nt = len(p); del bc
        lay = torch.where((T(LAY)[tt] == 1).any(1) & (lay == 2), torch.ones_like(lay), lay)
        col = torch.zeros(nt, 3, device=DEV); wc = torch.zeros(nt, device=DEV); low = col.clone(); wl = wc.clone(); G = col.clone(); wg = wc.clone()
        V = {k: vu.view(k, f"Work/hands/views/{k}.npz", hp_mm=9.0) for k in cs.CAM}; have = [k for k in V if V[k]]; print("texels", nt, "views", have, "relief", [k for k in have if V[k]["g"] is not None], flush=True)
        ref = np.median(V[have[0]]["low"][V[have[0]]["mask"]], axis=0)
        for k in have:
            v = V[k]; gn = (ref / np.median(v["low"][v["mask"]], axis=0)) ** .8; f, r, u, c = cs.basis(k); z = np.load(f"Work/hands/views/{k}.npz")["z"]; q = p - T(c); x = (q @ T(r)) / v["px"] + cs.W / 2 - .5; y = cs.H / 2 - (q @ T(u)) / v["px"] - .5
            ok = (x > 4) & (x < cs.W - 5) & (y > 1) & (y < cs.H - 2); fade = (torch.minimum(x, cs.W - x) / 60).clamp(0, 1); vis = (((q @ T(f)) - vu.sample(z, x, y)) < 1.3) & ok; w0 = (-(n @ T(f)) - .15).clamp(min=0) * vis * vu.sample(v["edge"], x, y) * fade; ws, wm = w0 ** 5, w0 ** 2
            col += vu.sample(v["col"] * gn, x, y) * ws[:, None]; wc += ws; low += vu.sample(v["low"] * gn, x, y) * wm[:, None]; wl += wm
            if v["g"] is not None: gg = vu.sample(v["g"], x, y); G += (gg[:, :1] * T(r) + gg[:, 1:] * T(u)) * ws[:, None]; wg += ws
        col /= wc.clamp(min=1e-6)[:, None]; low /= wl.clamp(min=1e-6)[:, None]; G /= wg.clamp(min=1e-6)[:, None]; full = lambda q, bg=0.: _full(q, m, size, bg)
        pxmm = sleeve.PXMM * size / 4096; bl = lambda q, mm: cv2.GaussianBlur(q, (0, 0), mm * pxmm); conf = full((wl / .02).clamp(max=1) * (lay != 2)); conf = bl(conf, 2.0) * (conf > 0)
        tile = np.asarray(Image.open("References/hands/waxed_cotton_C.png").convert("RGB")).astype(np.float32) / 255; nn = int(round(120 * pxmm)); tile = vu.lin(cv2.resize(tile, (nn, nn), interpolation=cv2.INTER_AREA)).astype(np.float32); tl = np.tile(tile, (size // nn + 1, size // nn + 1, 1))[:size, :size]; base = tl * (np.median(ref) / np.median(tile)) * (ref / ref.mean()) / (np.median(tile, (0, 1)) / np.median(tile, (0, 1)).mean())
        tb = bl(base, 3.5); L = full(low) * conf[..., None] + tb * (1 - conf[..., None]); ratio = np.where(full(wc)[..., None] > 1e-4, full(col) / np.maximum(full(low), 2e-3), 1); ratio = bl(np.clip(ratio, .3, 3).astype(np.float32), .16); ratio = 1 + (ratio - 1) * conf[..., None]
        # weave: 0.62 mm threads over the tile
        A, S, B, per = a.T; Am, Sm = full(A), full(S); w1 = np.cos(np.pi * Am / .55); w2 = np.cos(np.pi * Sm / .55); weave = np.where(w1 * w2 > 0, np.abs(np.sin(np.pi * Am / .55)), np.abs(np.sin(np.pi * Sm / .55))); lum = (tl / np.maximum(bl(tl, 1.6), 1e-3)).mean(-1)
        hs, st, sm = sleeve.relief(lay, A, S, B, per); ST = full(st); LAYm = full(lay, -1.); cloth = (LAYm != 4) & msk
        sc = np.zeros((size, size), np.float32); rng = np.random.default_rng(3)
        H = full(hs) + cloth * (.030 * weave + .10 * (bl(lum, .1) - 1)) * (1 - ST); H = vu.dilate(H.astype(np.float32), msk); Pt = vu.dilate(full(p), msk); g3 = grad3(H, Pt, msk, m)
        near = torch.maximum(torch.maximum(((lay == 1) & (((S - 4.6).abs() < 1.6) | ((S - 43.4).abs() < 1.6))).float(), (((lay == 3) | (lay == 5)) & ((B - 4.4).abs() < 1.6)).float()), ((lay == 0) & ((A < 10) | (per - A < 2))).float())
        G = G - (G * n).sum(1, keepdim=True) * n; G = G * (1 - near)[:, None] * (lay != 4)[:, None]; G = G + g3; G = G * (1.7 / G.norm(dim=1, keepdim=True).clamp(min=1.7)); nh = n - (G - (G * n).sum(1, keepdim=True) * n); nh = nh / nh.norm(dim=1, keepdim=True)
        np.savez("Work/hands/sleeve_bake.npz", mask=np.packbits(msk), n=nh.cpu().numpy().astype(np.float16), size=size)
        edge = np.zeros_like(Sm); edge = np.where(LAYm == 1, np.exp(-(Sm / 1.3) ** 2) + np.exp(-((Sm - 47.4) / 1.2) ** 2), edge); edge = np.where((LAYm == 3) | (LAYm == 5), np.exp(-(full(B) / 1.0) ** 2), edge); a2 = np.where(Am < full(per) / 2, Am, Am - full(per)); edge = np.where(LAYm == 0, .7 * np.exp(-((a2 - .3) / .5) ** 2) + .4 * np.exp(-((a2 - 8.9) / .4) ** 2), edge)
        edge = np.clip(edge * (.35 + .9 * np.clip(bl(lum, .5) * 2.2 - 1.6, 0, 1.4)), 0, 1); C = L * ratio * (lum[..., None] ** .8) * (.90 + .14 * weave[..., None]); C = C * (1 - edge[..., None]) + edge[..., None] * (C * .4 + .6 * np.array([.30, .28, .19]))
        ns = np.where(LAYm == 0, np.exp(-((a2 - 4.7) / 5) ** 2), 0) ; C = C * (1 - .10 * ns[..., None]); th = np.array([.42, .22, .075]) * (.65 + .5 * ST[..., None]) * (.7 + .3 * lum[..., None]); k = np.clip(ST * 3, 0, 1)[..., None]; C = C * (1 - k) + th * k
        lining = (LAYm == 2); C[lining] *= .5
        # snap: aged steel. A = radius, S = profile height
        sn = LAYm == 4; rr = Am; nz = cv2.GaussianBlur(rng.normal(size=(size // 4, size // 4)).astype(np.float32), (0, 0), 3); nz = cv2.resize(nz / nz.std(), (size, size)); metal = np.array([.40, .385, .36]) * np.clip(1 + .12 * nz - .5 * np.exp(-((rr - 6.0) / .5) ** 2) - .6 * np.clip((rr - 7.1) / .3, 0, 1), .15, 1.4)[..., None]; C[sn] = metal[sn]
        R = .74 - .10 * edge + .05 * (1 - weave) - .06 * np.clip(bl(L.mean(-1), 1) / L.mean(-1)[msk].mean() - 1, -1, 1); R = np.where(ST > .3, .7, R); R = np.where(sn, np.clip(.36 + .07 * nz + .25 * np.exp(-((rr - 6.0) / .5) ** 2), .22, .8), R); M = sn.astype(np.float32); lm = np.clip(ratio.mean(-1), .5, 1.1)
        occ = np.clip(1 - .5 * np.clip(1 - lm, 0, 1), 0, 1); occ = np.where((LAYm == 0) & (Sm < 60), occ * np.clip(.35 + .65 * (Sm - 47.5) / 9, .35, 1), occ); occ = np.where(LAYm == 2, occ * np.clip(1.0 - Sm / 40, .25, 1), occ)
        dn = np.where(LAYm == 1, 1, 0) * np.clip(1 - np.abs(full(B) * 0), 0, 1); sv = lambda q, f: Image.fromarray((np.clip(vu.dilate(q.astype(np.float32), msk), 0, 1) * 255 + .5).astype(np.uint8)).save(f)
        sv(vu.srgb(np.clip(C, 0, 1)), out + "_C.png"); sv(np.stack([occ, R, M], -1), out + "_ORM.png"); print("mean colour", vu.srgb(C[cloth].mean(0)), "rough", R[cloth].mean())


if __name__ == "__main__": main(int(sys.argv[1]) if len(sys.argv) > 1 else 4096)
