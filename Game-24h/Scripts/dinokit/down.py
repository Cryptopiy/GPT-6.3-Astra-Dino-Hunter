"""Down of the running animal (Gallimimus): short hairy tufts laid over the skin, every tuft carries the colour of the coat under it.

The tuft shapes come from the Astra specimen sheets (sheet_neck, sheet_body, sheet_tail), only their silhouette and shading: the atlas is grey detail
(0.5 = neutral), the colour travels with the mesh: UV1 = (r, g), UV2 = (b, distance from the root 0..1), linear, sampled from the baked skin along the tuft.
So the roan pattern, the charcoal bib and the pale stripe stay where the projection put them, and coat variants act on skin and down alike.
Vertex colour: R root occlusion, G bend (square of the distance from the root), B length, A random. Material: Scripts/ue/dino_down.py (M_DinoDown).
Called by bake.py --stage mesh through plumage.attach; sp.DOWN = dict(cover, length ...)."""
import os, json
from pathlib import Path
import cv2, numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree
ROOT = Path(__file__).absolute().parents[2]
CW, CH, COLS, ROWS = 256, 512, 8, 2


def st(a, b, v): u = np.clip((v - a) / (b - a), 0, 1); return u * u * (3 - 2 * u)
def unit(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8)
def lin(c): c = np.asarray(c, float); return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
def srgb(x): x = np.clip(x, 0, 1); return np.where(x < .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)


def atlas(sp, out):
    """a tuft = a few dozen tapered strands that leave the root together and part into pointed wisps, as on neck_down.png and down_flank.png.
    The strands are bold enough to survive at 20-60 pixels per tuft; the fine barbs of the specimen sheets are laid over them."""
    import plumage as PL
    R = ROOT / "References/dinos" / sp.FOLDER; S = []
    for part, n, use in (("neck", 10, (0, 1, 2, 3)), ("body", 9, (3, 4, 5))):
        L = list(PL.specimens(R / f"sheet_{part}.png", n))
        for i in use: k = 1 - L[i].min(2); S.append(st(.2, .7, k / max(np.percentile(k[k > .1], 70), .2)).astype(np.float32))
    rng = np.random.default_rng(77); A = np.zeros((CH * ROWS, CW * COLS), np.float32); D = np.zeros_like(A); index = []; ss = 2; W, H = CW * ss, CH * ss
    for q in range(COLS * ROWS):
        al = np.zeros((H, W), np.float32); de = np.zeros_like(al); wisps = [(rng.uniform(-88, 88), rng.uniform(.62, 1.0)) for _ in range(5)]; wisps[0] = (rng.uniform(-22, 22), 1.0); lines = []
        for w_, (tx, tl) in enumerate(wisps):
            tone = rng.normal(0, .42)
            for _ in range(11):
                r0 = rng.uniform(-24, 24); spread = rng.normal(0, 15); lines.append((tl * rng.uniform(.62, 1.) * (1 - abs(tx) * .0022), r0, tx + spread, rng.uniform(-22, 22), rng.uniform(5.5, 9.5), tone + rng.normal(0, .75)))
        for ln, r0, tx, bow, wd, tone in sorted(lines, key=lambda x: -x[0]):
            t = np.linspace(0, 1, 26); x = CW / 2 + r0 + (tx - r0) * t ** 1.35 + bow * np.sin(np.pi * t) * .8; y = CH - 4 - (CH - 14) * ln * t; m = np.zeros((H, W), np.uint8); hw = wd * .5 * (1 - t ** 1.7) + .55
            L_ = np.stack([x - hw, y], 1); R_ = np.stack([x + hw, y], 1)[::-1]; cv2.fillPoly(m, [np.round(np.r_[L_, R_] * ss * 16).astype(np.int32)], 255, cv2.LINE_AA, 4); a = m.astype(np.float32) / 255
            x0, x1 = max(0, int((x.min() - 14) * ss)), min(W, int((x.max() + 14) * ss)); a = a[:, x0:x1]; sh = cv2.GaussianBlur(a, (0, 0), 3.2 * ss); d_ = de[:, x0:x1] - .85 * sh * (1 - a); de[:, x0:x1] = d_ * (1 - a) + tone * a; al[:, x0:x1] = 1 - (1 - al[:, x0:x1]) * (1 - a)
        al = cv2.resize(al, (CW, CH), interpolation=cv2.INTER_AREA); de = cv2.resize(de, (CW, CH), interpolation=cv2.INTER_AREA)
        a = S[rng.integers(len(S))]; h, w = a.shape; b = cv2.resize(a, (int(CW * .62), CH - 40), interpolation=cv2.INTER_AREA); x0 = (CW - b.shape[1]) // 2; f = np.zeros_like(al); f[34:34 + b.shape[0], x0:x0 + b.shape[1]] = b; new = f * (1 - al); de = de * (al > .02) - .3 * new; al = np.maximum(al, .8 * f * (rng.random() < .5))
        yy, xx = np.mgrid[0:CH, 0:CW]; ed = np.minimum(xx, CW - 1 - xx); al = al * st(1, 8, ed); _, p = distance_transform_edt(al < .6, return_indices=True); de = de[tuple(p)]; y0, x0 = q // COLS * CH, q % COLS * CW; A[y0:y0 + CH, x0:x0 + CW] = al; D[y0:y0 + CH, x0:x0 + CW] = de
        index.append(dict(start=[(x0 + 1.5) / (CW * COLS), 1 - (y0 + CH - 1.5) / (CH * ROWS)], size=[(CW - 3) / (CW * COLS), (CH - 3) / (CH * ROWS)]))
    D = np.clip(D, -2.4, 1.9); g = np.clip(.5 * np.exp(D * .58), .08, .98); dy, dx = np.gradient(cv2.GaussianBlur(D, (0, 0), 1.6)); N = unit(np.dstack([-dx * 1.1, dy * .4, np.ones_like(dx)]))
    t = 1 - (np.arange(CH * ROWS) % CH + .5) / CH; ao = np.repeat((.55 + .45 * st(0, .6, t))[:, None], CW * COLS, 1); o = np.dstack([ao, np.clip(.64 - .05 * D, .5, .8), np.zeros_like(ao)])
    pre = str(Path(out) / f"T_{sp.NAME}_Feathers_"); C = np.dstack([(srgb(g) * 255)] * 3 + [A * 255]).round().clip(0, 255).astype(np.uint8)
    cv2.imwrite(pre + "C.png", C); cv2.imwrite(pre + "N.png", ((N * .5 + .5) * 255).round().astype(np.uint8)[..., ::-1]); cv2.imwrite(pre + "ORM.png", (o * 255).round().clip(0, 255).astype(np.uint8)[..., ::-1])
    json.dump(dict(down=index), open(Path(out) / "feathers.json", "w"), indent=1); print("down atlas", len(index), "tufts, covered", round(float((A > .38).mean()), 3)); return index


def coat_colour(sp, g, out):
    """albedo of the finished skin at every vertex of the game mesh (linear)"""
    P, T, uv = g["P"], g["T"], g["cuv"]; col = np.zeros((len(P), 3)); cnt = np.zeros(len(P))
    for i, s in enumerate(("Body", "Rear", "Head")):
        im = lin(cv2.imread(str(Path(out) / f"T_{sp.NAME}_{s}_C.png"))[..., ::-1] / 255.).astype(np.float32); f = g["slot"] == i; ppm = im.shape[0]; im = cv2.GaussianBlur(im, (0, 0), 1.6 * im.shape[0] / 2048)
        q = uv[f].reshape(-1, 2); v = T[f].ravel(); y = np.clip((1 - q[:, 1]) * im.shape[0], 0, im.shape[0] - 1).astype(int); x = np.clip(q[:, 0] * im.shape[1], 0, im.shape[1] - 1).astype(int); c = im[y, x]
        for k in range(3): col[:, k] += np.bincount(v, c[:, k], len(P))
        cnt += np.bincount(v, minlength=len(P))
    return col / np.maximum(cnt, 1)[:, None], cnt > 0


def attach(sp, g, out):
    import mesh, skin
    f = Path(out) / "feathers.json"; J = json.load(open(f)) if f.exists() else {}
    if "down" not in J: J = dict(down=atlas(sp, out))
    ix = J["down"]; rg = np.random.default_rng(4118); P, W, L = g["P"].astype(float), g["W"], g["L"]; names = [str(n) for n in g["names"]]; F = g["T"][g["tag"] == 0]; N = mesh.normals(P, F); S = mesh.uniform_smoother(F, len(P))
    for _ in range(6): N = unit(N + S @ N)
    col, seen = coat_colour(sp, g, out); iv = np.unique(F); iv = iv[seen[iv]]; tree = cKDTree(P[iv])
    # --- roots: area weighted, density from the wanted size of the tufts
    A, B, C = P[F].transpose(1, 0, 2); ar = .5 * np.linalg.norm(np.cross(B - A, C - A), axis=1); D = sp.DOWN; n = int(ar.sum() * D.get("tries", 42000)); fi = np.searchsorted(np.cumsum(ar) / ar.sum(), (np.arange(n) + rg.random(n)) / n).clip(0, len(F) - 1)
    b = rg.random((n, 2)); m = b.sum(1) > 1; b[m] = 1 - b[m]; b = np.c_[1 - b.sum(1), b]; p = np.einsum("ni,nij->nj", b, P[F[fi]]); nn = unit(np.einsum("ni,nij->nj", b, N[F[fi]])); near = F[fi][np.arange(n), b.argmax(1)]
    keep, axis, ln = sp.down_field(p, nn, [names[k] for k in L[near]], rg); wd = ln * D.get("aspect", .40)
    prob = keep * D["cover"] / np.maximum(ln * wd, 1e-6) * ar.sum() / n; k = rg.random(n) < prob; p, nn, near, axis, ln, wd = (a[k] for a in (p, nn, near, axis, ln, wd)); print("  density clipped at", round(float((prob > 1).mean()), 3))
    # close neighbours are thinned: the longer waits
    o = rg.permutation(len(p)); pairs = cKDTree(p).query_pairs(float(ln.max() * .16), output_type="ndarray"); d = np.linalg.norm(p[pairs[:, 0]] - p[pairs[:, 1]], axis=1); pairs = pairs[d < .13 * np.minimum(ln[pairs[:, 0]], ln[pairs[:, 1]])]; dead = np.zeros(len(p), bool)
    for a_, b_ in pairs:
        if not dead[a_] and not dead[b_]: dead[b_ if o[a_] < o[b_] else a_] = True
    p, nn, near, axis, ln, wd = (a[~dead] for a in (p, nn, near, axis, ln, wd)); n = len(p)
    ln = ln * rg.uniform(.78, 1.22, n); wd = wd * rg.uniform(.8, 1.2, n); ax = unit(axis - nn * (axis * nn).sum(1, keepdims=True)); ax = unit(ax + rg.normal(0, D.get("mess", .13), (n, 3))); ax = unit(ax - nn * (ax * nn).sum(1, keepdims=True))
    # --- shape: four rows along the skin, the tip a little off it
    t = np.array([0, .3, .66, 1.])[None, :, None]; X = p[:, None] + t * ln[:, None, None] * ax[:, None]; h = ln * rg.uniform(*D.get("rise", (.05, .20)), n) + .002
    for _ in range(2):
        q = tree.query(X, workers=4)[1]; i = iv[q]; sn = N[i]; same = st(.2, .75, (sn * nn[:, None]).sum(2, keepdims=True)); un = unit(sn * same + nn[:, None] * (1 - same)); gap = ((X - P[i]) * un).sum(2, keepdims=True); X = X - np.clip(gap, -.5 * ln[:, None, None], .5 * ln[:, None, None]) * un * same
    X = X + un * (h[:, None, None] * t ** 1.25 + .0015 - .004 * (1 - t) ** 3)
    c = np.stack([col[i][..., k] for k in range(3)], 2); c = c * (1 + rg.normal(0, .07, (n, 1, 1))); c = .25 * c.mean(1, keepdims=True) + .75 * c
    y = np.maximum(c @ np.array([.2126, .7152, .0722]), 1e-4)[..., None]; c = y + (c - y) * D.get("saturation", 1.); c = np.clip(c * D.get("gain", 1.) * (y / D.get("pivot", .17)) ** ((D.get("contrast", 1.) - 1) * (1 - st(.95, 1.45, X[:, :, :1]))), .004, .9); y = np.maximum(c.mean(2, keepdims=True), 1e-4); c = c * np.minimum(1, (.40 + .3 * np.maximum(0, y - .40)) / y)
    dd = unit(np.gradient(X, axis=1)); side = unit(np.cross(dd, un)); prof = np.array([.8, .95, 1., 1.])[None, :, None]; s = np.array([-.5, .5])[None, None, :, None]; V = X[:, :, None] + s * (wd[:, None, None] * prof)[:, :, None] * side[:, :, None]
    cn = unit(np.cross(side, dd)); cn = cn * np.sign((cn * un).sum(2, keepdims=True)); NN = unit(.8 * un[:, :, None] + .2 * cn[:, :, None] + .30 * 2 * s * side[:, :, None]); r = lambda a: np.broadcast_to(a, (n, 4, 2) + a.shape[3:]).reshape(n * 8, *a.shape[3:])
    v = rg.integers(0, len(ix), n); st_ = np.array([q["start"] for q in ix])[v]; sz = np.array([q["size"] for q in ix])[v]; fl = np.where(rg.random(n) < .5, -1, 1)[:, None, None]
    U0 = st_[:, 0, None, None] + (.5 + s[..., 0] * fl) * sz[:, 0, None, None]; V0 = st_[:, 1, None, None] + t * sz[:, 1, None, None]; tt = np.broadcast_to(t, (n, 4, 1))[..., 0]
    q = np.arange(n * 8).reshape(n, 4, 2); a_, b_, c_, d_ = q[:, :-1, 0], q[:, 1:, 0], q[:, 1:, 1], q[:, :-1, 1]; T = np.stack([a_, d_, c_, a_, c_, b_], 2).reshape(-1, 3); VV = V.reshape(-1, 3); fn = np.cross(VV[T[:, 1]] - VV[T[:, 0]], VV[T[:, 2]] - VV[T[:, 0]]); T = np.where(((fn * NN.reshape(-1, 3)[T[:, 0]]).sum(1) < 0)[:, None], T[:, ::-1], T)
    fo = .75 * st(.2, .8, t) * same; w0 = W[near][:, None]; ws = W[i]; fo = fo * st(.09, .58, np.minimum(w0, ws).sum(2, keepdims=True)); ww = skin.prune(((1 - fo) * w0 + fo * ws).reshape(-1, W.shape[1])).repeat(2, 0)
    colr = np.stack([.60 + .40 * tt ** .7, tt ** 2, np.minimum(1, ln[:, None] * 8) * np.ones((1, 4)), np.repeat(rg.uniform(.05, .98, (n, 1)), 4, 1)], 2)
    print("down", n, "tufts,", len(T), "tris"); return dict(P=VV, N=NN.reshape(-1, 3), T=T, W=ww, UV=np.stack([r(U0[..., None])[:, 0], r(V0[..., None])[:, 0]], 1) if False else np.stack([np.broadcast_to(U0, (n, 4, 2)).ravel(), np.broadcast_to(V0, (n, 4, 2)).ravel()], 1), COL=colr.reshape(-1, 4).repeat(2, 0),
                UV1=c.reshape(-1, 3)[:, :2].repeat(2, 0), UV2=np.stack([c[..., 2].ravel(), tt.ravel()], 1).repeat(2, 0))
