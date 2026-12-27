"""Stage 6: textures and the final body.dmesh.
    python Scripts/dinokit/bake.py triceratops [--res 4096] [--slots Body,Rear,Head] [--stage vertex,tex,mesh]
vertex: colour, occlusion, curvature on the vertices of the high mesh (vert.npz). tex: maps. mesh: body.dmesh."""
import sys, os, json, argparse, importlib, time
import numpy as np, torch, cv2
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
import mesh as M, raster as R, cams as C, refine as RF, project as PJ, dmesh, skin
DEV = R.DEV; t = C.t; SL = ["Body", "Rear", "Head", "Eye", "Mouth"]


def srgb(x): x = np.clip(x, 0, 1); return np.where(x < .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)


def load_high(w):
    d = np.load(os.path.join(w, "high.npz")); return d["P"], d["T"].astype(np.int64), d["L"], [str(n) for n in d["names"]]


def vertex(sp, w):
    P, T, L, names = load_high(w); X, TT = t(P), torch.as_tensor(T, device=DEV); N = RF.tnormals(X, TT); t0 = time.time()
    ao = PJ.ambient(X, N, TT); ao2 = PJ.ambient(X, N, TT, dirs=100, dist=.05); print(f"ao {time.time()-t0:.0f}s", flush=True); cu = PJ.curvature(X, N, TT)
    cs = C.load_cams(ROOT, sp.FOLDER, sp.CAMS); PJ.prepare(cs, X, TT, normals=False); Ns = RF.smooth_n(N, T, 12)
    s = torch.randperm(len(X), device=DEV)[:250000]
    g = PJ.colour_gains(cs, X[s], Ns[s], sp.MAIN)
    al, cf, _ = PJ.project(cs, X.cpu(), Ns.cpu(), g, normals=False)
    # unseen places: colour spreads along the surface
    k = (cf > .015).float().to(DEV)[:, None]; S = M.smoother_gpu(T, len(P)); A = al.to(DEV) * k; B = k.clone(); 
    fixed = al.to(DEV) * k
    for i in range(1200):
        A, B = S @ A, S @ B; A, B = A * (1 - k) + fixed, B * (1 - k) + k
    f = A / B.clamp(min=1e-6); 
    lo = f.clone()
    for i in range(400): lo = S @ lo
    print("seen", round(float((cf > .015).float().mean()), 4), f"{time.time()-t0:.0f}s"); np.savez(os.path.join(w, "vert.npz"), ao=ao.cpu().numpy(), ao2=ao2.cpu().numpy(), cu=cu.cpu().numpy(), al=f.cpu().numpy(), lo=lo.cpu().numpy(), cf=cf.numpy(), gains=json.dumps({k: v.tolist() for k, v in g.items()}))


def split(g):
    """uv split of the game mesh with normals and tangents (mikktspace like). returns per split vertex P,N,UV,Tan,sign, T, src"""
    P, T, uv = g["P"], g["T"], g["cuv"]; N0 = M.normals(P, T).astype(np.float32)
    P2, T2, UV, _, src = dmesh.split_by_corner(P, T, uv); N = N0[src]; e1, e2 = P2[T2[:, 1]] - P2[T2[:, 0]], P2[T2[:, 2]] - P2[T2[:, 0]]; d1, d2 = UV[T2[:, 1]] - UV[T2[:, 0]], UV[T2[:, 2]] - UV[T2[:, 0]]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    tg = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * np.sign(det)[:, None]; tg /= np.maximum(np.linalg.norm(tg, axis=1, keepdims=True), 1e-20); acc = np.zeros_like(P2, float); sg = np.zeros(len(P2))
    for i in range(3):
        v = T2[:, i]; a, b = P2[T2[:, (i + 1) % 3]] - P2[v], P2[T2[:, (i + 2) % 3]] - P2[v]; an = np.arccos(np.clip((a * b).sum(1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-20), -1, 1)); q = tg - N[v] * (tg * N[v]).sum(1, keepdims=True); q /= np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-20)
        for k in range(3): acc[:, k] += np.bincount(v, weights=q[:, k] * an, minlength=len(P2))
        sg += np.bincount(v, weights=np.sign(det) * an, minlength=len(P2))
    tan = acc / np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-20); return P2, N, UV, tan.astype(np.float32), np.where(sg >= 0, 1, -1).astype(np.float32), T2.astype(np.int64), src


def fill(im, m, px=48):
    """grow the charts into the gutter (nearest texel)"""
    _, lab = cv2.distanceTransformWithLabels((~m).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL); y, x = np.nonzero(m); key = np.zeros(lab.max() + 1, np.int64); key[lab[y, x]] = y * m.shape[1] + x; f = key[lab]; return im.reshape(-1, *im.shape[2:])[f].reshape(im.shape)


def tex(sp, w, slots, res, out):
    g = np.load(os.path.join(w, "game.npz")); G = split(g); P2, N2, UV, TG, SG, T2, src = G; HP, HT, HL, names = load_high(w); X, TT = t(HP), torch.as_tensor(HT, device=DEV); HN = RF.tnormals(X, TT); HNs = RF.smooth_n(HN, HT, 12).cpu().numpy(); HN = HN.cpu().numpy(); vd = np.load(os.path.join(w, "vert.npz")); gains = {k: t(v) for k, v in json.loads(str(vd["gains"])).items()}
    cs = C.load_cams(ROOT, sp.FOLDER, sp.CAMS); PJ.prepare(cs, X, TT); del X, TT; torch.cuda.empty_cache(); tree = cKDTree(np.concatenate([HP, HNs * .02], 1)); isv = lambda *a: np.isin(HL, [names.index(q) for q in a if q in names]).astype(np.float32)
    hard = np.stack([isv("horn", "nosehorn"), isv("nail"), isv("beak_up", "beak_low"), isv("scute"), isv("nostril")], 1)
    if any(c.lo is not None and c.key not in gains for c in cs):
        # New close-ups can arrive after the high surface was baked.
        sample=np.random.default_rng(42).choice(len(HP),min(250000,len(HP)),replace=False)
        gains=PJ.colour_gains(cs,t(HP[sample]),t(HNs[sample]),sp.MAIN)
    if os.environ.get("DINO_OLD_BAKE") != "1":
        import texstream
        packed = texstream.pack(HP, HN, HNs, vd, hard)
        for sl in slots:
            side=min(res,getattr(sp,'TEX_LIMIT',{}).get(sl,res))
            texstream.maps(sp,w,out,sl,side,G,g,packed,cs,gains,tree)
        return
    for sl in slots:
        t0 = time.time(); fi = np.nonzero(g["slot"] == SL.index(sl))[0]; F = T2[fi]; q = np.stack([UV[:, 0] * res, (1 - UV[:, 1]) * res, np.zeros(len(UV))], 1); tid, ba, _ = R.raster(q, F, res, res); m = (tid >= 0).cpu().numpy(); f = lambda a: R.interp(a, F, tid, ba)[tid >= 0]
        p, n, tg, s = f(P2), f(N2), f(TG), f(SG[:, None]); nn = n / n.norm(dim=1, keepdim=True); p, n, tg, s, nn = (a.cpu().numpy() for a in (p, n, tg, s, nn)); print(sl, "texels", len(p), f"{time.time()-t0:.0f}s", flush=True)
        dd, ii = tree.query(np.concatenate([p, nn * .02], 1).astype(np.float32), k=4, workers=4); wt = 1 / np.maximum(dd, 5e-4) ** 2; wt = (wt / wt.sum(1, keepdims=True)).astype(np.float32)
        I = lambda a: np.einsum("ij,ij...->i...", wt, a[ii]).astype(np.float32); hp, hn, hs, ao, ao2, cu, fb, lo, cfv, hd = I(HP), I(HN), I(HNs), I(vd["ao"]), I(vd["ao2"]), I(vd["cu"]), I(vd["al"]), I(vd["lo"]), I(vd["cf"]), I(hard); hn /= np.maximum(np.linalg.norm(hn, axis=1, keepdims=True), 1e-9); hs /= np.maximum(np.linalg.norm(hs, axis=1, keepdims=True), 1e-9); hh = ((hp - p) * nn).sum(1); print("  high lookup", f"{time.time()-t0:.0f}s", flush=True)
        al, cf, dn = PJ.project(cs, torch.from_numpy(hp), torch.from_numpy(hs), gains); al, cf, dn = al.numpy(), cf.numpy(), dn.numpy(); print("  projected", f"{time.time()-t0:.0f}s", flush=True)
        a = np.clip((cf - .008) / .03, 0, 1)[:, None]; al = al * a + fb * (1 - a); dn *= a
        nw = hn + dn * getattr(sp, "FINE_GAIN", 1.0); nw /= np.linalg.norm(nw, axis=1, keepdims=True)
        # occlusion painted into the colour is taken back a little, grooves stay readable
        cav = np.clip(1 - ao2, 0, 1); al = np.clip(al * (1 + sp.DELIGHT * cav)[:, None], 0, 1)
        b = np.cross(n, tg) * s; Mx = np.stack([tg, b, n], 2); nt = np.linalg.solve(Mx, nw[..., None])[..., 0]; nt /= np.linalg.norm(nt, axis=1, keepdims=True); nt[:, 2] = np.maximum(nt[:, 2], .02)
        lum = al @ [.3, .59, .11]; ll = lo @ [.3, .59, .11]; det = np.clip(lum / np.maximum(ll, .01) - 1, -1, 1); cu_ = np.clip(cu / 60, -1, 1)
        ro = .74 + .07 * cu_ + .06 * det - .10 * cav; rh = np.array(sp.ROUGH); k = hd.clip(0, 1); ro = ro * (1 - k.sum(1).clip(0, 1)) + (k * (rh[None] + .10 * det[:, None])).sum(1); ro = np.clip(ro, .12, .98)
        aof = np.clip(ao, 0, 1) ** .9 * (1 - .35 * np.clip(-cu_, 0, 1))
        hb = np.clip(.5 + hh / .03, 0, 1)
        def put(v, d): im = np.zeros((res, res) + v.shape[1:], np.float32) + d; im[m] = v; return fill(im, m)
        pre = os.path.join(out, f"T_{sp.NAME}_{sl}_"); W8 = lambda k, im: cv2.imwrite(pre + k + ".png", im[..., ::-1])
        W8("C", (srgb(put(al, 0)) * 255 + .5).astype(np.uint8)); W8("N", np.clip(put(nt, 0) * 127.5 + 128, 0, 255).astype(np.uint8)); W8("ORM", (np.clip(put(np.stack([aof, ro, hb], 1), 0), 0, 1) * 255 + .5).astype(np.uint8)); cv2.imwrite(pre + "H.png", (np.clip(put(hb[:, None], .5)[..., 0], 0, 1) * 65535).astype(np.uint16)); print(" ", sl, "done", f"seen {float((cf>.01).mean()):.3f}", f"{time.time()-t0:.0f}s", flush=True)


def small(sp, w, out):
    """eye and mouth textures (procedural)"""
    rng = np.random.default_rng(5); n = 1024; y, x = np.mgrid[0:n, 0:n]; u, v = (x + .5) / n * 2 - 1, 1 - (y + .5) / n * 2; r = np.hypot(u, v) / .98 * np.pi * .62; a = np.arctan2(v, u); ir = sp.EYE_IRIS; q = r / ir
    def ring(k, s):                                                   # noise that is constant along the radius: iris fibres
        z = rng.standard_normal(k); z = np.convolve(np.r_[z[-8:], z, z[:8]], np.hanning(s) / np.hanning(s).sum(), "same")[8:-8]; z /= z.std(); return np.interp((a / np.pi + 1) / 2 * k, np.arange(k + 1), np.r_[z, z[:1]])
    fib = ring(420, 5) * .6 + ring(160, 5) * .5 + ring(900, 5) * .35; E = sp.EYE_COL if hasattr(sp, "EYE_COL") else dict(inner=(.80, .42, .07), outer=(.42, .15, .025), ball=(.035, .022, .016))
    t_ = np.clip((q - .3) / .65, 0, 1)[..., None]; c = np.array(E["inner"]) * (1 - t_) + np.array(E["outer"]) * t_; c = c * np.clip(1 + .20 * fib * np.clip((q - .25) * 3, 0, 1), .3, 1.8)[..., None]; pw = sp.EYE_PUPIL if hasattr(sp, "EYE_PUPIL") else .36
    st = lambda e0, e1, z: np.clip((z - e0) / (e1 - e0), 0, 1) ** 2 * (3 - 2 * np.clip((z - e0) / (e1 - e0), 0, 1)); c = c * (st(pw - .03, pw + .05, q) * (1 - .55 * np.exp(-((q - pw - .07) / .06) ** 2)))[..., None] + .004; lim = st(.86, 1.04, q)[..., None]; bl = np.array(E["ball"]) * (1 + .15 * cv2.GaussianBlur(rng.standard_normal((n, n)).astype(np.float32), (0, 0), 9) * 9)[..., None]; c = c * (1 - lim) + bl * lim; c = c * (1 - .5 * np.exp(-((q - .97) / .09) ** 2))[..., None]
    pre = os.path.join(out, f"T_{sp.NAME}_Eye_"); cv2.imwrite(pre + "C.png", (srgb(c) * 255 + .5).astype(np.uint8)[..., ::-1]); cv2.imwrite(pre + "N.png", np.full((64, 64, 3), (255, 128, 128), np.uint8)); cv2.imwrite(pre + "ORM.png", np.full((64, 64, 3), (128, 18, 255), np.uint8))
    g = np.load(os.path.join(w, "game.npz")); P2, N2, UV, TG, SG, T2, src = split(g); res = 1024; F = T2[g["slot"] == SL.index("Mouth")]; tid, ba, _ = R.raster(np.stack([UV[:, 0] * res, (1 - UV[:, 1]) * res, np.zeros(len(UV))], 1), F, res, res); m = (tid >= 0).cpu().numpy(); p = R.interp(P2, F, tid, ba)[tid >= 0]
    n1, n2, n3 = (RF.noise3(p, f, i).cpu().numpy() for i, f in enumerate((7, 23, 70))); hx = .4 * n2 + .4 * n3; base = np.array([.115, .040, .034]) * (1 + .18 * n1 + .14 * n2)[:, None]; pz = p.cpu().numpy(); deep = np.clip((pz[:, 0] - (sp.P3(*sp.MOUTH_LINE[0], 0)[0] - .28)) / .30, .12, 1)[:, None]
    def put(v, d): im = np.zeros((res, res) + v.shape[1:], np.float32) + d; im[m] = v; return fill(im, m)
    pre = os.path.join(out, f"T_{sp.NAME}_Mouth_"); cv2.imwrite(pre + "C.png", (srgb(put(base * deep, 0)) * 255 + .5).astype(np.uint8)[..., ::-1]); hm = put(hx[:, None], 0)[..., 0]; gy, gx = np.gradient(cv2.GaussianBlur(hm, (0, 0), 1.2)); nn = np.dstack([-gx * 1.2, gy * 1.2, np.ones_like(gx)]); nn /= np.linalg.norm(nn, axis=2, keepdims=True); cv2.imwrite(pre + "N.png", np.clip(nn * 127.5 + 128, 0, 255).astype(np.uint8)[..., ::-1]); o = put(np.stack([.35 + .65 * deep[:, 0], .30 + .06 * n2, np.full(len(pz), .5)], 1), 0); cv2.imwrite(pre + "ORM.png", (np.clip(o, 0, 1) * 255).astype(np.uint8)[..., ::-1]); print("eye, mouth textures")


def final_mesh(sp, w, out):
    g = np.load(os.path.join(w, "game.npz")); P2, N2, UV, TG, SG, T2, src = split(g); rig = json.load(open(os.path.join(out, "rig.json"))); weights=g["W"][src]
    if getattr(sp,"PADS",None):
        import pads
        weights=pads.distribute(P2,weights,rig["bones"],sp.PADS)
    BI, BW = skin.pack(weights); used = np.unique(g["slot"]); slot = np.searchsorted(used, g["slot"])
    vd = np.load(os.path.join(w, "vert.npz")); H = np.load(os.path.join(w, "high.npz"))["P"]; i = cKDTree(H).query(P2, workers=4)[1]
    col = np.stack([vd["ao"][i], np.clip(.5 + vd["cu"][i] / 80, 0, 1), np.zeros(len(P2)), np.ones(len(P2))], 1)
    materials=[SL[u] for u in used]
    if getattr(sp,"DENTITION",None):
        import dentition
        d=dentition.attach(sp,g,rig)
        Y,NY,uv,_,_,G,I=split(d)
        jt,wt=skin.pack(d["W"][I])
        T2=np.concatenate([T2,G+len(P2)])
        P2=np.concatenate([P2,Y]);N2=np.concatenate([N2,NY]);UV=np.concatenate([UV,uv])
        BI=np.concatenate([BI,jt]); BW=np.concatenate([BW,wt])
        col=np.concatenate([col,np.tile([.85,.54,0.,1.],(len(Y),1))])
        slot=np.r_[slot,np.full(len(G),len(materials))]
        materials.append("Tooth")
        dentition.maps(sp,out)
    more={}
    if getattr(sp,"PLUMAGE",None):
        import plumage
        coat=plumage.attach(sp,g,out)
        for k in ("UV1","UV2"):                                       # colour of the coat carried by every tuft (down.py)
            if k in coat: more[k]=np.concatenate([np.zeros((len(P2),2)),coat[k]])
        jt,wt=skin.pack(coat["W"])
        T2=np.concatenate([T2,coat["T"]+len(P2)])
        P2=np.concatenate([P2,coat["P"]]);N2=np.concatenate([N2,coat["N"]]);UV=np.concatenate([UV,coat["UV"]])
        col=np.concatenate([col,coat["COL"]])
        BI=np.concatenate([BI,jt]); BW=np.concatenate([BW,wt])
        slot=np.r_[slot,np.full(len(coat["T"]),len(materials))]
        materials.append("Feathers")
    # The collision skin stays watertight when the material boundaries
    # are transferred AFTER simplification. Carry labels through UV splits.
    meta={"stage": "game", "species": sp.NAME, "vertex_colour": "R occlusion, G curvature"}
    if getattr(sp,"ARMOUR_LABELS",None):
        import zlib,base64
        mask=np.zeros(len(P2),dtype=np.uint8)
        labels=np.nonzero(np.isin(g["names"],sp.ARMOUR_LABELS))[0]
        is_skin=g["kind"][src]==0
        mask[:len(src)]=(np.isin(g["L"][src],labels)&is_skin).astype(np.uint8)
        assert np.any(mask) and not mask.all()
        meta["armour_bits"]=base64.b64encode(zlib.compress(np.packbits(mask).tobytes())).decode("ascii")
        meta["armour_count"]=len(mask)
        print("armour vertices",int(mask.sum()),"of",len(mask))
    o=np.argsort(slot,kind="stable")
    dmesh.save(os.path.join(out, "body.dmesh"), P2, T2[o], N=N2, UV0=UV, **more, COL=col, MAT=slot[o], materials=materials, bones=rig["bones"], BI=BI, BW=BW, name="SK_" + sp.NAME, meta=meta); print("body.dmesh", len(P2), "verts", len(T2), "tris")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--res", type=int, default=4096); ap.add_argument("--slots", default="Body,Rear,Head"); ap.add_argument("--stage", default="vertex,tex,small,mesh"); a = ap.parse_args(); sp = importlib.import_module(a.species); w = os.path.join(ROOT, "Work", "dinos", sp.FOLDER); out = os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER)
    for s in a.stage.split(","): {"vertex": lambda: vertex(sp, w), "tex": lambda: tex(sp, w, a.slots.split(","), a.res, out), "small": lambda: small(sp, w, out), "mesh": lambda: final_mesh(sp, w, out)}[s]()


if __name__ == "__main__": main()
