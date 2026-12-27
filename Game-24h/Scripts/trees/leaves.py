"""Real leaf geometry cut along the outline of photographed leaves. python Scripts/trees/leaves.py aspen -> atlas + outlines.
Leaves are found on the white sheet, turned upright (stalk down) and packed into a 4x3 atlas with grown colour borders."""
import os, sys, json
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); import numpy as np, cv2
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(__file__)); from textures import rd, wr, OUT
from parts import nrm, Mesh, curve, at, frames, wood, tube
CELL = 512; ROWS = 9


def atlas(sheet, name, n=12):
    im = rd(sheet); hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); a = (hsv[..., 1] > .22) & (im.min(-1) < .85); a = ndi.binary_opening(a, iterations=6)   # opening removes the thin stalks
    lab, k = ndi.label(a); sz = ndi.sum(a, lab, range(1, k + 1)); ids = np.argsort(sz)[::-1][:n] + 1; out = np.zeros((3 * CELL, 4 * CELL, 3), np.float32); info = []
    full = (hsv[..., 1] > .2) & (im.min(-1) < .88)
    for j, i in enumerate(ids):
        m = ndi.binary_fill_holes(lab == i); ys, xs = np.nonzero(m); c = np.array([xs.mean(), ys.mean()])
        # the stalk: thin part of the full mask touching this leaf
        ring = ndi.binary_dilation(m, iterations=26) & ~ndi.binary_dilation(m, iterations=7) & full & ~ndi.binary_dilation((lab > 0) & (lab != i), iterations=8); yy, xx = np.nonzero(ring)
        if len(xx) > 10:
            l2, q = ndi.label(ring); b = 1 + np.argmax(ndi.sum(ring, l2, range(1, q + 1))); yy, xx = np.nonzero(l2 == b); s = np.array([xx.mean(), yy.mean()])
        else: s = c + [0, 100]
        d = (c - s) / np.linalg.norm(c - s); r = np.sqrt(m.sum() / np.pi); ang = np.degrees(np.arctan2(d[0], -d[1])); sc = CELL * .40 / r
        M = cv2.getRotationMatrix2D((float(c[0]), float(c[1])), ang, sc); M[:, 2] += CELL / 2 - c; col = cv2.warpAffine(im, M, (CELL, CELL), flags=cv2.INTER_CUBIC, borderValue=(1, 1, 1)); al = cv2.warpAffine(m.astype(np.float32), M, (CELL, CELL)) > .5
        al2 = ndi.binary_erosion(al & (ndi.maximum_filter(col.min(-1), 5) < .8), iterations=3); idx = ndi.distance_transform_edt(~al2, return_indices=True)[1]; col = col[idx[0], idx[1]]
        y0, x0 = (j // 4) * CELL, (j % 4) * CELL; out[y0:y0 + CELL, x0:x0 + CELL] = col; rows = np.nonzero(al.any(1))[0]; base, tip = rows[-1], rows[0]; L = []
        for t in np.linspace(0, 1, ROWS):
            y = int(round(base + (tip - base) * np.clip(t, .015, .985))); xr = np.nonzero(al[y])[0]; mid = CELL / 2 + (0 if len(xr) == 0 else np.clip((xr[0] + xr[-1]) / 2 - CELL / 2, -20, 20) * t); l, r_ = (xr[0], xr[-1]) if len(xr) else (mid, mid)
            if t == 0: l = r_ = CELL / 2
            L.append([float(l), float((l + r_) / 2), float(r_), float(y)])
        info.append(dict(cell=[x0, y0], rows=L, asp=float((base - tip) / CELL), pale=bool(np.median(hsv[..., 1][m]) < .5)))
    lum = out @ np.array([.114, .587, .299], np.float32); wr(OUT + f"T_{name}_C.png", np.clip(out, 0, 1)); json.dump(dict(size=[4 * CELL, 3 * CELL], leaves=info), open(OUT + f"{name}_atlas.json", "w")); print(name, len(info), "leaves")


def fronts(A): return [i for i, l in enumerate(A["leaves"]) if not l.get("pale")]


def add_leaf(M, A, j, p, d, nrmv, size, rng, fold=.35, curl=.4, w0=.45, mat=0, step=1):
    """Leaf j of atlas A at p, midrib along d, upper side nrmv, size = length of the blade in metres."""
    W, H = A["size"]; f = A["leaves"][j % len(A["leaves"])]; R = np.array(f["rows"])[::step]; x0, y0 = f["cell"]; n = len(R); d = nrm(d); s = nrm(np.cross(d, nrmv)); u = np.cross(s, d); ln = R[0, 3] - R[-1, 3]; k = size / ln
    t = (R[0, 3] - R[:, 3]) / ln; ca = curl * (t - .15); c = p + d * (np.sin(ca * 1.0) / max(abs(curl), 1e-3) * 0 + t)[:, None] * size - u * (curl * size * .5 * t ** 2)[:, None]
    mid = R[:, 1]; hw = [(R[:, 0] - mid) * k, (R[:, 2] - mid) * k]; off = ((mid - CELL / 2) * k)[:, None] * s; wv = rng.normal(0, .06 * size, (n, 2))
    V = np.stack([c + off + s * hw[0][:, None] * np.cos(fold) + u * (np.abs(hw[0]) * np.sin(fold) + wv[:, 0] * (np.abs(hw[0]) > .1 * size))[:, None], c + off, c + off + s * hw[1][:, None] * np.cos(fold) + u * (np.abs(hw[1]) * np.sin(fold) + wv[:, 1] * (np.abs(hw[1]) > .1 * size))[:, None]], 1).reshape(-1, 3)
    uv = np.stack([np.stack([(x0 + R[:, q]) / W, 1 - (y0 + R[:, 3]) / H], -1) for q in (0, 1, 2)], 1).reshape(-1, 2); i = np.arange(n - 1)[:, None] * 3
    T = np.concatenate([i + [0, 1, 4], i + [0, 4, 3], i + [1, 2, 5], i + [1, 5, 4]]); fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    if (fn @ u).sum() < 0: T = T[:, ::-1]
    N = np.zeros_like(V); [np.add.at(N, T[:, q], np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])) for q in range(3)]; N = nrm(nrm(N) + u * .5)
    C = np.zeros((3 * n, 4)); r = rng.random(); C[:, 0] = .5; C[:, 1] = r; C[:, 2] = 1; C[:, 3] = np.repeat(w0 + (1 - w0) * t, 3); M.add(V, T, N, uv, C, (0., r), mat)


def aspen_twig(seed, A, L=.42, keep=1., leaf=.052, buds=True, step=1):
    """End of an aspen branch: knobby twig, leaves on long flat stalks, hanging and turned every way. Slots: 0 leaf, 1 twig."""
    fr = fronts(A); rng = np.random.default_rng(seed); M = Mesh(); ax = curve((0, 0, 0), (1, 0, .05), L, 8, rng, .25, .35, .8); wood(M, ax, .0035, .0016, 5, (0, .35), 1, mat=1, rng=rng); t, sd, up = frames(ax); s = .1; k = 0; jobs = [(ax, x) for x in np.arange(.12, 1., .062)]
    for q in (.25, .45, .62):       # short side shoots
        a = np.radians(rng.normal(48, 8)); g = rng.uniform(0, 6.28); d = nrm(at(t, q) * np.cos(a) + (at(sd, q) * np.cos(g) + at(up, q) * np.sin(g)) * np.sin(a)); P = curve(at(ax, q), d, L * rng.uniform(.25, .45), 5, rng, .1, .4, .8); wood(M, P, .0022, .0012, 4, (.1, .45), 1, mat=1, rng=rng); jobs += [(P, x) for x in np.arange(.25, 1.01, .2)]
    for P, x in jobs:
        g = k * 2.4 + rng.normal(0, .3); k += 1; use = rng.random() < keep; tt, ss, uu = frames(P); j = fr[int(rng.integers(len(fr)))]; l = leaf * rng.uniform(.72, 1.2); pl = l * rng.uniform(.7, 1.1); yaw = rng.uniform(0, 6.28); tilt = rng.normal(-.75, .45); ran = rng.normal(0, .5, 3)
        if not use: continue
        d = nrm(nrm(at(tt, x)) * .6 + (at(ss, x) * np.cos(g) + at(uu, x) * np.sin(g)) * .9 + np.array([0, 0, .15])); Q = curve(at(P, x), d, pl, 4, rng, 1.3, 0, .6); wood(M, Q, .0008, .0006, 3, (.3, .45), 1, kind=0, mat=1, rng=rng)
        dd = nrm(Q[-1] - Q[-2]); h = nrm(np.array([np.cos(yaw), np.sin(yaw), 0]) + dd * .6); d2 = nrm(h * np.cos(tilt) + np.array([0, 0, np.sin(tilt)])); add_leaf(M, A, j, Q[-1], d2, nrm(np.array([0, 0, 1.]) + ran), l, rng, rng.uniform(.05, .4), rng.uniform(-.2, .7), step=step)
    return M


if __name__ == "__main__":
    if sys.argv[1:] == ["aspen"]: atlas("foliage_sheets/aspen_leaves_green.png", "AspenLeaf")
