"""Cut-out sheets -> atlas textures + flat leaf meshes.

Sheet(name, png, ...) finds the separate specimens of a scan sheet. atlas() writes Source_Assets/plants/T_<name>_C/_A/_N.png:
the sheet in the left upper 1792 px of a 2048 atlas, four 64 px wide stem strips on the right, colour bled outwards,
_C alpha = thickness (1 thin tissue that lets light through .. 0 stem). All meshes use that atlas's uv.
FlatLeaf: vertices a (along, 0 base .. 1 tip), b (sideways, same unit), uv, tris.
"""
import json, hashlib
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Source_Assets/plants"; WORK = ROOT / "Work/plants"
AT, SH, ST = 2048, 1792, 64
OUT.mkdir(parents=True, exist_ok=True); (WORK / "cache").mkdir(parents=True, exist_ok=True)


def read(p):
    im = cv2.imread(str(ROOT / p), cv2.IMREAD_COLOR)
    assert im is not None, p
    return im[..., ::-1].copy()


class Piece:
    """one specimen: mask window, contour in sheet pixels"""
    def __init__(s, mask, x0, y0):
        s.mask, s.x0, s.y0 = mask, x0, y0; s.h, s.w = mask.shape; s.area = int(mask.sum())
        s.cx, s.cy = x0 + s.w / 2, y0 + s.h / 2


class Sheet:
    def __init__(s, name, png, bg="white", min_area=400, cut=0.5, shrink=0, season=None, height=None, strips=(), join=0, nstrength=1.0, palette=None, twig=None, frond=None):
        s.name, s.png, s.bg, s.season, s.height, s.strips, s.nstrength = name, png, bg, season, height, strips, nstrength
        s.palette = palette; s.rgb = read(png); s.S = s.rgb.shape[0]; s.shrink = shrink
        f = s.rgb.astype(np.float32)
        if bg == "white": a = (246 - f.min(2)) / 60
        else: a = (f.max(2) - 14) / 40
        s.alpha = np.clip(ndi.gaussian_filter(a, 0.6), 0, 1)
        m = s.alpha > cut
        if bg == "black":            # dark specks inside a flower, not the gaps between the rays
            h = ndi.binary_fill_holes(m) & ~m; lb, k = ndi.label(h)
            if k: m = m | (h & (ndi.sum(h, lb, np.arange(k + 1))[lb] < 60))
        s.mask = m
        lab, n = ndi.label(ndi.binary_dilation(m, iterations=join) if join else m, structure=np.ones((3, 3)))
        s.pieces = []
        for i, sl in enumerate(ndi.find_objects(lab)):
            k = (lab[sl] == i + 1) & m[sl]
            if k.sum() < min_area: continue
            s.pieces.append(Piece(np.pad(k, 2), sl[1].start - 2, sl[0].start - 2))

        if twig: s._twig_leaves(**twig)
        if frond: s._frond_pinnae(**frond)

    def _twig_leaves(s, solid=.88, area=1500, region=(0, 0, 1, 1), radius=3, green=10):
        """single leaves cut off a sheet of leafy twigs; piece.O / piece.E = foot and tip (window pixels)"""
        f = ndi.gaussian_filter(s.rgb.astype(np.float32), (1, 1, 0)); g = s.mask & (f[..., 1] > f[..., 0] + green); wood = s.mask & (f[..., 0] > f[..., 1] + 8)
        yy, xx = np.mgrid[-radius:radius + 1, -radius:radius + 1]; g = ndi.binary_opening(ndi.binary_closing(g, iterations=2) & s.mask, structure=xx ** 2 + yy ** 2 <= radius ** 2)
        wood = ndi.binary_opening(wood, iterations=1); dist = ndi.distance_transform_edt(~wood); lab, n = ndi.label(g); s.pieces = []; X0, Y0, X1, Y1 = [q * s.S for q in region]
        for i, sl in enumerate(ndi.find_objects(lab)):
            k = np.pad(lab[sl] == i + 1, 2); x0, y0 = sl[1].start - 2, sl[0].start - 2
            if k.sum() < area or not (X0 <= x0 + k.shape[1] / 2 < X1 and Y0 <= y0 + k.shape[0] / 2 < Y1): continue
            c = max(cv2.findContours(k.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
            if k.sum() / max(cv2.contourArea(cv2.convexHull(c)), 1) < solid: continue
            p = Piece(ndi.binary_fill_holes(k), x0, y0); q = c[:, 0].astype(float); d = dist[np.clip(c[:, 0, 1] + y0, 0, s.S - 1), np.clip(c[:, 0, 0] + x0, 0, s.S - 1)]
            near = q[d <= d.min() + 2]; O = near.mean(0); E = q[np.linalg.norm(q - O, axis=1).argmax()]; p.O, p.E = O, E; s.pieces.append(p)
        s.pieces.sort(key=lambda p: -p.area)

    def _frond_pinnae(s, cols=(0, 1), band=4, area=260, ymax=.86):
        """side branches cut off whole straight fronds: the rachis (middle column of every row) is taken out"""
        out = []
        for p in s.pieces:
            if not (cols[0] * s.S <= p.cx < cols[1] * s.S) or p.h < s.S * .4: continue
            ys = np.arange(p.h); mid = np.full(p.h, np.nan); D = ndi.distance_transform_edt(p.mask); base = p.w / 2
            low = np.nonzero(p.mask[int(p.h * .97)])[0]; c = low.mean() if len(low) else base
            for y in range(int(p.h * .97), int(p.h * .04), -1):        # follow the stalk upwards: greenest straight path
                x = np.arange(max(0, int(c) - 3), min(p.w, int(c) + 4)); w = p.mask[y, x] * (s.rgb[y + p.y0, x + p.x0].astype(float) @ [1, .4, -.6]) * np.exp(-((x - c) / 2.) ** 2) + 1e-6; c = .75 * c + .25 * (x * w).sum() / w.sum(); mid[y] = c
            g = ~np.isnan(mid); mid = np.interp(ys, ys[g], ndi.gaussian_filter1d(mid[g], 9)); X = np.arange(p.w)[None] - mid[:, None]; bw = np.interp(ys / p.h, [0, .2, 1], [1.5, band * .8, band * 1.2])[:, None]; m = p.mask & (np.abs(X) > bw)
            m = ndi.binary_opening(m, iterations=1); lab, n = ndi.label(m)
            for i, sl in enumerate(ndi.find_objects(lab)):
                k = np.pad(lab[sl] == i + 1, 2); x0, y0 = sl[1].start - 2, sl[0].start - 2; h, w = k.shape
                if k.sum() < area or w < 1.5 * h * .9 or (y0 + h / 2) / p.h > ymax: continue
                yy, xx = np.nonzero(k); d = np.abs(xx + x0 - mid[np.clip(yy + y0, 0, p.h - 1)])
                if d.min() > band * 2.5: continue
                q = Piece(k, x0 + p.x0, y0 + p.y0); q.O = np.array([xx[d < d.min() + 2].mean(), yy[d < d.min() + 2].mean()]); r = np.hypot(xx - q.O[0], yy - q.O[1]); j = r.argmax(); q.E = np.array([xx[j], yy[j]], float)
                # the unrolled side: the pinna points to the left on one side of the rachis, so b = left of the axis is already consistent for a pinna lying on its back
                q.left = (xx.mean() + x0 < mid[int(np.clip(yy.mean() + y0, 0, p.h - 1))]); out.append(q)
        s.pieces = sorted(out, key=lambda q: -q.area)

    def recolor(s, img):
        """autumn tissue from the green one: every leaf gets its own mixture of the palette, veins stay lighter"""
        r = np.random.default_rng(3); lab = np.zeros(s.mask.shape, int)
        for i, p in enumerate(s.pieces): lab[p.y0:p.y0 + p.h, p.x0:p.x0 + p.w][p.mask] = i + 1
        ix = ndi.distance_transform_edt(lab == 0, return_distances=False, return_indices=True); lab = lab[ix[0], ix[1]]; L = img.astype(np.float32) @ np.array([.3, .55, .15], np.float32); out = np.zeros(img.shape, np.float32)
        nz = lambda sg: (lambda q: q / q.std())(ndi.gaussian_filter(r.normal(size=L.shape), sg)); n1, n2, n3 = nz(14), nz(5), nz(2); P = np.array(s.palette, np.float32)
        for i in range(1, len(s.pieces) + 1):
            m = lab == i; a, b = P[r.choice(len(P), 2, replace=False)]; t = np.clip(.5 + .35 * n1[m] + .15 * n2[m] + r.normal(0, .3), 0, 1)[:, None]; l = L[m]; k = (l / np.median(l))[:, None]
            c = (a * (1 - t) + b * t) * k ** .9; v = np.clip((k - 1.12) * 3, 0, .6); c = c * (1 - v) + np.array([214, 178, 84]) * v; c = np.where(((n3[m] + .6 * n1[m]) > 2.5)[:, None], c * [.45, .35, .3], c); out[m] = c
        return np.clip(out, 0, 255).astype(np.uint8)

    def grid(s, rows, cols=None):
        """pieces sorted in reading order; rows = number of rows (clustered by centre y)"""
        P = sorted(s.pieces, key=lambda p: p.cy); H = s.S / rows; R = [[] for _ in range(rows)]
        if cols:  # keep the biggest rows*cols pieces
            P = sorted(sorted(P, key=lambda p: -p.area)[:rows * cols], key=lambda p: p.cy)
            for i, p in enumerate(P): R[i // cols].append(p)
        else:
            for p in P: R[min(rows - 1, int(p.cy / H))].append(p)
        return [sorted(r, key=lambda p: p.cx) for r in R]

    # sheet pixel -> atlas uv (v up)
    def uv(s, x, y):
        k = SH / s.S / AT
        return np.stack([np.asarray(x) * k, 1 - np.asarray(y) * k], -1)

    @staticmethod
    def strip_uv(i, u, v, rep=1.0):
        """stem strip i: u 0..1 across, v 0..1 along (repeats of the 1792 px strip)"""
        x = (SH + i * ST + 6 + np.asarray(u) * (ST - 12)) / AT
        y = np.asarray(v) * rep
        t = np.abs((y + 1) % 2 - 1)              # mirror so that long stems never leave the atlas
        return np.stack([x, 1 - (0.004 + 0.992 * t) * SH / AT], -1)

    def bleed(s, img, inner=2):
        f = s.rgb.astype(int); sure = f.min(2) < 150 if s.bg == "white" else f.max(2) > 60      # certainly plant, not a mixed edge pixel
        soft = f.min(2) < 205 if s.bg == "white" else f.max(2) > 40
        core = (ndi.binary_erosion(s.mask, iterations=inner) & soft) | (ndi.binary_erosion(s.mask, iterations=1) & sure)
        ix = ndi.distance_transform_edt(~core, return_distances=False, return_indices=True)
        return img[ix[0], ix[1]]

    def _atlas(s, img, strips, up=cv2.INTER_LANCZOS4):
        A = np.zeros((AT, AT, img.shape[2]), np.float32)
        A[:SH, :SH] = cv2.resize(img.astype(np.float32), (SH, SH), interpolation=up).reshape(SH, SH, -1)
        A[SH:, :SH] = A[SH - 1:SH, :SH]
        for i in range(4): A[:SH, SH + i * ST:SH + (i + 1) * ST] = strips[i]
        A[SH:, SH:] = A[SH - 1:SH, SH:]
        return A

    def atlas(s):
        rng = np.random.default_rng(5)
        def strip(ca, cb, rough, seed):
            r = np.random.default_rng(seed); n = r.normal(size=(SH, ST))
            f = ndi.gaussian_filter(n, (40, 1.2)); f /= f.std(); g = ndi.gaussian_filter(r.normal(size=(SH, ST)), (6, 3)); g /= g.std()
            t = np.clip(0.5 + 0.22 * f + 0.18 * g * rough, 0, 1)[..., None]
            c = np.array(ca, np.float32) * (1 - t) + np.array(cb, np.float32) * t
            sp = ndi.gaussian_filter(r.normal(size=(SH, ST)), 1.4); c *= np.where(sp > 0.36 / max(rough, .1), 0.62, 1.0)[..., None]
            return c, 0.5 + 0.18 * f + 0.2 * g * rough
        base = list(s.strips) + [((96, 110, 44), (140, 150, 70), .3, None)] * (4 - len(s.strips))
        thick = np.where(s.mask, 1.0, 1.0).astype(np.float32)[..., None]
        def put(suffix, png, which):
            img = s.bleed(read(png)) if isinstance(png, str) else png
            cs = []
            for i, (ca, cb, ro, dead) in enumerate(base):
                if which == "A" and dead: ca, cb = dead
                cs.append(np.concatenate([strip(ca, cb, ro, i)[0], np.zeros((SH, ST, 1))], 2))
            A = s._atlas(np.concatenate([img, 255 * thick], 2), cs)
            cv2.imwrite(str(OUT / f"T_{s.name}_{suffix}.png"), np.clip(A, 0, 255).astype(np.uint8)[..., [2, 1, 0, 3]])
        put("C", s.png, "C")
        if s.season and (ROOT / s.season).exists(): put("A", s.season, "A")
        elif s.palette: put("A", s.recolor(s.bleed(s.rgb)), "A")
        # normal: luminance detail (veins) + Astra height
        L = cv2.cvtColor(s.bleed(s.rgb), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        H = -(L - ndi.gaussian_filter(L, 9)) * 0.9   # veins are lighter and sunken
        if s.height and (ROOT / s.height).exists():
            h = cv2.cvtColor(read(s.height), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
            if h.shape != L.shape: h = cv2.resize(h, L.shape[::-1])
            h = s.bleed(h[..., None], 3)[..., 0]
            H = 0.35 * H + (h - ndi.gaussian_filter(h, 24)) * 1.0
        H = ndi.gaussian_filter(H, 0.8)
        gx = ndi.sobel(H, 1) / 8; gy = ndi.sobel(H, 0) / 8; k = 9.0 * s.nstrength
        n = np.stack([-gx * k, gy * k, np.ones_like(gx)], -1)
        def nstrip(i):
            h = strip((0, 0, 0), (1, 1, 1), base[i][2], i)[1]; x = np.gradient(h, axis=1); y = np.gradient(h, axis=0)
            return np.stack([-x * 2.2, y * 2.2, np.ones_like(x)], -1)
        A = s._atlas(n, [nstrip(i) for i in range(4)], cv2.INTER_CUBIC); A /= np.linalg.norm(A, axis=2, keepdims=True)
        cv2.imwrite(str(OUT / f"T_{s.name}_N.png"), np.clip((A * .5 + .5) * 255 + .5, 0, 255).astype(np.uint8)[..., ::-1])


class FlatLeaf:
    def __init__(s, a, b, uv, T, axes=None, info=None): s.a, s.b, s.uv, s.T, s.axes, s.info = a, b, uv, T, axes, info or {}


def _contour(p, eps, shrink, close=0):
    up = 3; k0 = p.mask
    if close: q = np.pad(k0, close); yy, xx = np.mgrid[-close:close + 1, -close:close + 1]; k0 = ndi.binary_closing(q, structure=xx ** 2 + yy ** 2 <= close ** 2)[close:-close, close:-close] | k0
    m = cv2.resize(k0.astype(np.float32), (p.w * up, p.h * up), interpolation=cv2.INTER_LINEAR)
    m = cv2.GaussianBlur(m, (0, 0), 1.0 * up * .6)
    lvl = 0.5 + shrink
    cs, _ = cv2.findContours((m > lvl).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    c = cv2.approxPolyDP(c, eps * up, True)[:, 0].astype(np.float64)
    return (c + .5) / up - .5          # window pixels


def _simple(c):
    """drop repeated points"""
    k = np.linalg.norm(c - np.roll(c, 1, 0), axis=1) > 0.3
    return c[k]


def _conforming(j):
    """constrained Delaunay: Delaunay, then missing contour/midrib edges are recovered by flipping the edges that cross them"""
    from scipy.spatial import Delaunay
    P = np.array(j["pts"], float); P = P + np.random.default_rng(1).normal(0, 1e-3, P.shape); n = j["ncontour"]; poly = P[:n].astype(np.float32).reshape(-1, 1, 2); T = [list(map(int, s)) for s in Delaunay(P).simplices]
    o = lambda a, b, c: (P[b, 0] - P[a, 0]) * (P[c, 1] - P[a, 1]) - (P[b, 1] - P[a, 1]) * (P[c, 0] - P[a, 0])
    X = lambda a, b, c, d: len({a, b, c, d}) == 4 and o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0
    E = {}
    for k, s in enumerate(T):
        for q in range(3): E.setdefault(frozenset((s[q], s[(q + 1) % 3])), set()).add(k)
    fixed = [tuple(e) for e in j["edges"]]; done = set()
    for a, b in fixed:
        guard = 0
        while frozenset((a, b)) not in E and guard < 400:
            guard += 1; hit = [e for e in E if len(E[e]) == 2 and e not in done and X(a, b, *tuple(e))]
            if not hit: break
            moved = False
            for e in (hit if guard % 2 else hit[::-1]):
                c, d = tuple(e); k1, k2 = tuple(E[e]); u = next(v for v in T[k1] if v not in e); w = next(v for v in T[k2] if v not in e)
                if not X(c, d, u, w): continue                                # the two triangles must form a convex quad
                for k in (k1, k2):
                    for q in range(3): E[frozenset((T[k][q], T[k][(q + 1) % 3]))].discard(k)
                E.pop(e, None); T[k1] = [u, w, c]; T[k2] = [u, w, d]
                for k in (k1, k2):
                    for q in range(3): E.setdefault(frozenset((T[k][q], T[k][(q + 1) % 3])), set()).add(k)
                moved = True
                if not X(a, b, u, w): break
            if not moved: break
        done.add(frozenset((a, b)))
    T = [s for s in T if abs(o(*s)) > 1e-3 and cv2.pointPolygonTest(poly, tuple(map(float, P[s].mean(0))), False) > 0]
    return {"pts": P.tolist(), "tris": T}


def flat_leaves(sheet, pieces, base, eps=1.5, rib=4, grid=0, axes=0, shrink=0.05, close=0):
    """base: 'left' | 'bottom' | 'centre' (palmate leaf whose axes start in the middle).
    rib = number of vertices on the midrib, grid = extra inner points every n pixels, axes = number of leaflets of a palmate leaf."""
    jobs, meta = [], []
    for p in pieces:
        c = _simple(_contour(p, eps, shrink, close)); ys, xs = np.nonzero(p.mask)
        inner, edges = [], [[i, (i + 1) % len(c)] for i in range(len(c))]
        inside = lambda q, d=2.0: cv2.pointPolygonTest(c.astype(np.float32).reshape(-1, 1, 2), (float(q[0]), float(q[1])), True) > d
        ax = None
        def mid(kind, t):
            if kind == "auto":
                D = p.E - p.O; l = np.linalg.norm(D); D = D / l; Sd = np.array([-D[1], D[0]]); al = (xs - p.O[0]) * D[0] + (ys - p.O[1]) * D[1]; lt = (xs - p.O[0]) * Sd[0] + (ys - p.O[1]) * Sd[1]; w = np.abs(al - t * l) < 1.5
                m = (lt[w].min() + lt[w].max()) / 2 if w.any() else 0; m = m * np.clip(min(t, 1 - t) * 5, 0, 1) if not np.isnan(m) else 0; return p.O + D * t * l + Sd * m
            if kind == "left": x = xs.min() + t * (xs.max() - xs.min()); w = np.abs(xs - x) < 2; return np.array([x, (ys[w].min() + ys[w].max()) / 2])
            y = ys.max() - t * (ys.max() - ys.min()); w = np.abs(ys - y) < 2; return np.array([(xs[w].min() + xs[w].max()) / 2, y])
        if base in ("left", "bottom", "auto"):
            O, E = (p.O, p.E) if base == 'auto' else (mid(base, 0.004), mid(base, 0.996))
            chain = [mid(base, t) for t in np.linspace(0, 1, rib + 2)[1:-1]] if rib else []
            chain = [q for q in chain if inside(q, 1.2)]
            for q in chain: inner.append(q)
            for i in range(len(chain) - 1): edges.append([len(c) + i, len(c) + i + 1])
        else:
            O = np.array([xs.mean(), ys.mean()])
            th = np.arctan2(-(ys - O[1]), xs - O[0]); r = np.hypot(xs - O[0], ys - O[1])
            best = max(np.linspace(0, 2 * np.pi / axes, 60, endpoint=False), key=lambda q: (np.cos(axes * (th - q)) * r).sum())
            ax = [best + 2 * np.pi * i / axes for i in range(axes)]
            E = O + np.array([np.cos(ax[0]), -np.sin(ax[0])]) * r.max()
            inner.append(O); io = len(c)
            for q in ax:
                da = np.abs(np.angle(np.exp(1j * (th - q)))); R = r[da < max(.06, da.min() + .02)].max(); prev = io
                for t in (.3, .6, .85):
                    w = O + np.array([np.cos(q), -np.sin(q)]) * R * t
                    if inside(w, 1): inner.append(w); edges.append([prev, len(c) + len(inner) - 1]); prev = len(c) + len(inner) - 1
        if grid:
            for y in np.arange(ys.min() + grid / 2, ys.max(), grid):
                for x in np.arange(xs.min() + (grid / 2 if int(y / grid) % 2 else grid), xs.max(), grid):
                    if inside((x, y), grid * .3) and (not inner or np.min(np.linalg.norm(np.array(inner) - (x, y), axis=1)) > grid * .55): inner.append(np.array([x, y]))
        pts = np.concatenate([c, np.array(inner).reshape(-1, 2)]) if inner else c
        jobs.append({"pts": pts.tolist(), "edges": edges, "ncontour": len(c)}); meta.append((p, O, E, ax))
    key = hashlib.md5(("flip" + json.dumps(jobs)).encode()).hexdigest()[:16]
    fo = WORK / "cache" / f"cdt_{key}.json"
    if not fo.exists():
        fo.write_text(json.dumps([_conforming(j) for j in jobs]))
    out = []
    for (p, O, E, ax), r in zip(meta, json.loads(fo.read_text())):
        q = np.array(r["pts"]); T = np.array([f for f in r["tris"] if len(f) == 3], int)
        for f in r["tris"]:
            if len(f) > 3: T = np.concatenate([T, [[f[0], f[i], f[i + 1]] for i in range(1, len(f) - 1)]])
        d = E - O; L = np.linalg.norm(d); d = d / L; side = np.array([d[1], -d[0]])   # image y is down: side = left of the axis seen from above
        a = (q - O) @ d / L; b = (q - O) @ side / L
        # orient triangles CCW seen from above in (a, b) space
        ar = (a[T[:, 1]] - a[T[:, 0]]) * (b[T[:, 2]] - b[T[:, 0]]) - (b[T[:, 1]] - b[T[:, 0]]) * (a[T[:, 2]] - a[T[:, 0]])
        T = T[np.abs(ar) > 1e-9]; ar = ar[np.abs(ar) > 1e-9]; T[ar < 0] = T[ar < 0][:, [0, 2, 1]]
        uv = sheet.uv(q[:, 0] + p.x0 + .5, q[:, 1] + p.y0 + .5)
        rel = None if ax is None else [x - ax[0] for x in ax]
        out.append(FlatLeaf(a.astype(np.float32), b.astype(np.float32), uv.astype(np.float32), T, rel, {"px": L, "tris": len(T)}))
    return out


def simple_leaves(sheet, pieces, base, rows=(.3, .68)):
    """very cheap leaf (8 triangles): midrib + widest points, uv kept inside the tissue. For the _Far plants."""
    out = []
    for p in pieces:
        ys, xs = np.nonzero(p.mask); xy = np.stack([xs, ys], 1).astype(float)
        if base == "left": D = np.array([1., 0]); O = np.array([xs.min(), ys[xs < xs.min() + 4].mean()]); L = np.ptp(xs)
        elif base == "bottom": D = np.array([0., -1]); O = np.array([xs[ys > ys.max() - 4].mean(), ys.max()]); L = np.ptp(ys)
        else: D = p.E - p.O; L = np.linalg.norm(D); D = D / L; O = p.O
        Sd = np.array([D[1], -D[0]]); A = (xy - O) @ D / L; B = (xy - O) @ Sd / L     # Sd = left of the axis seen from above
        def cut(t): w = np.abs(A - t) < .02; return (B[w].min(), B[w].max()) if w.any() else (0, 0)
        q = [(.01, np.mean(cut(.02)))]
        for t in rows: lo, hi = cut(t); m = (lo + hi) / 2; h = (hi - lo) / 2 * .93; q += [(t, m + h), (t, m), (t, m - h)]
        q.append((.985, np.mean(cut(.98)))); q = np.array(q); T = np.array([[0, 2, 1], [0, 3, 2], [1, 2, 5], [1, 5, 4], [2, 3, 6], [2, 6, 5], [4, 5, 7], [5, 6, 7]]); a, b = q[:, 0], q[:, 1]
        ar = (a[T[:, 1]] - a[T[:, 0]]) * (b[T[:, 2]] - b[T[:, 0]]) - (b[T[:, 1]] - b[T[:, 0]]) * (a[T[:, 2]] - a[T[:, 0]]); T = T[np.abs(ar) > 1e-9]; ar = ar[np.abs(ar) > 1e-9]; T[ar < 0] = T[ar < 0][:, [0, 2, 1]]
        px = O + a[:, None] * L * D + b[:, None] * L * Sd
        out.append(FlatLeaf(a.astype(np.float32), b.astype(np.float32), sheet.uv(px[:, 0] + p.x0 + .5, px[:, 1] + p.y0 + .5).astype(np.float32), T, None, {"px": L}))
    return out


def zigzag_leaves(sheet, pieces, rows=6, notch=.5):
    """cheap feathery shoot standing vertically in the sheet: 3 vertices per row, every second row pulled in (saw edge)"""
    out = []
    for p in pieces:
        ys, xs = np.nonzero(p.mask); y1, y0 = ys.max(), ys.min(); L = y1 - y0; O = np.array([xs[ys > y1 - 4].mean(), y1]); q = [(O[0], y1 - 1)]; T = []
        for i in range(1, rows):
            t = i / rows; w = np.abs(ys - (y1 - t * L)) < L / rows * .45; lo, hi = xs[w].min(), xs[w].max(); m = np.median(xs[w]); k = 1.0 if i % 2 == 0 else notch; dy = L / rows * .3 * (1 if i % 2 == 0 else -1)
            q += [(m + (lo - m) * k, y1 - t * L - dy), (m, y1 - t * L), (m + (hi - m) * k, y1 - t * L - dy)]
        q.append((xs[ys < y0 + 4].mean(), y0 + 1)); q = np.array(q); n = len(q) - 1; T += [[0, 2, 1], [0, 3, 2]]
        for i in range(rows - 2): a = 1 + 3 * i; T += [[a, a + 1, a + 4], [a, a + 4, a + 3], [a + 1, a + 2, a + 5], [a + 1, a + 5, a + 4]]
        T += [[n - 3, n - 2, n], [n - 2, n - 1, n]]; T = np.array(T); a = (O[1] - q[:, 1]) / L; b = -(q[:, 0] - O[0]) / L
        ar = (a[T[:, 1]] - a[T[:, 0]]) * (b[T[:, 2]] - b[T[:, 0]]) - (b[T[:, 1]] - b[T[:, 0]]) * (a[T[:, 2]] - a[T[:, 0]]); T[ar < 0] = T[ar < 0][:, [0, 2, 1]]
        out.append(FlatLeaf(a.astype(np.float32), b.astype(np.float32), sheet.uv(q[:, 0] + p.x0 + .5, q[:, 1] + p.y0 + .5).astype(np.float32), T, None, {"px": L, "tris": len(T)}))
    return out


def debug(sheet, leaves, path, scale=1.0):
    """picture of the triangulation on the atlas"""
    k = SH / sheet.S; im = cv2.resize(sheet.rgb, (SH, SH))[..., ::-1].copy()
    for l in leaves:
        P = np.stack([l.uv[:, 0] * AT, (1 - l.uv[:, 1]) * AT], -1)
        for t in l.T: cv2.polylines(im, [np.round(P[t] * 8).astype(np.int32)], True, (0, 0, 255), 1, cv2.LINE_AA, 3)
    cv2.imwrite(str(path), cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA))
