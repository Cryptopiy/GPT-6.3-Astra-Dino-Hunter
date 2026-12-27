"""Textures and meshes for the look test of M_Solid and M_Leaf: a granite boulder and a vine maple branch. python Scripts/import/make_core_look.py"""
import sys, os, numpy as np, cv2
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")); sys.path.insert(0, R + "/Tools")
import dmesh
O, I = R + "/Source_Assets/coretest/", R + "/References/core/"
rng = np.random.default_rng(4)


def height_to_n(h, strength):  # OpenGL normal from a tileable height (picture rows go down)
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength; dy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * strength
    n = np.stack([-dx, -dy, np.ones_like(h)], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)
def save_rgb(name, a): cv2.imwrite(O + name, cv2.cvtColor(np.clip(np.round(a * 255), 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR))
def rgb(path, size=2048):
    a = cv2.cvtColor(cv2.imread(path), cv2.COLOR_BGR2RGB); s = min(a.shape[:2]); a = a[:s, :s]
    return cv2.resize(a, (size, size), interpolation=cv2.INTER_AREA if s > size else cv2.INTER_CUBIC).astype(np.float32) / 255
def tileable(a, band=.12):  # cross-fades the borders, so that small mistakes of the picture do not show
    n = a.shape[0]; b = int(n * band); w = np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / b, 0, 1); w = w * w * (3 - 2 * w)
    for ax in (0, 1):
        s = np.roll(a, n // 2, ax); ww = (w[:, None, None] if ax == 0 else w[None, :, None]); a = a * ww + s * (1 - ww)
    return a


for name, src in (("granite", R + "/References/textures/granite_lichen.png"), ("moss", R + "/References/textures/moss_dense.png")):
    if not os.path.exists(src): print("MISSING", src); continue
    c = tileable(rgb(src)); low = cv2.blur(c, (601, 601)); c = np.clip(c / low * low.mean((0, 1)), 0, 1)
    save_rgb(name + "_C.png", c); g = c.mean(-1); h = g - cv2.GaussianBlur(g, (0, 0), 40); h = .6 * cv2.GaussianBlur(h, (0, 0), 1.5) + .8 * cv2.GaussianBlur(h, (0, 0), 6)
    save_rgb(name + "_N.png", height_to_n(h, 7 if name == "granite" else 12) * .5 + .5)
    ao = np.clip(1 + (h - cv2.GaussianBlur(h, (0, 0), 14)) * 5, .25, 1); save_rgb(name + "_ORM.png", np.stack([ao, np.clip(.80 - (g - g.mean()) * .4, 0, 1), np.zeros_like(g)], -1))

# leaf: magenta key -> alpha, colour, a little relief, ORT (occlusion, roughness, transmission)
a = rgb(I + "maple_leaf.png", 1024); key = np.minimum(a[..., 0], a[..., 2]) - a[..., 1]; al = np.clip(1 - (key - .12) / .25, 0, 1); al = cv2.GaussianBlur(al, (0, 0), 1)
ys, xs = np.where(al > .5); x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max(); print("leaf box", x0, x1, y0, y1)
col = a.copy(); col[..., 0] = np.minimum(col[..., 0], np.maximum(col[..., 1] * 1.05, col[..., 2])); col[..., 2] = np.minimum(col[..., 2], col[..., 1] * .8)
cv2.imwrite(O + "leaf_C.png", np.dstack([cv2.cvtColor((col * 255).astype(np.uint8), cv2.COLOR_RGB2BGR), (al * 255).astype(np.uint8)]))
g = cv2.GaussianBlur(col.mean(-1), (0, 0), 2); vein = np.clip((g - cv2.GaussianBlur(g, (0, 0), 14)) * 8, 0, 1) * (al > .9)
save_rgb("leaf_N.png", height_to_n(-(g - cv2.GaussianBlur(g, (0, 0), 14)) * (al > .5), 9) * .5 + .5); save_rgb("leaf_ORM.png", np.stack([np.ones_like(g), .50 + .12 * vein, 1 - .45 * vein], -1))


# ---------------------------------------------------------------- boulder: cube sphere, six charts, 1 uv = 1 m
def noise3(p, seed=0):
    i = np.floor(p).astype(np.int64); f = p - i; f = f * f * (3 - 2 * f); r = 0
    def h(q): v = (q[:, 0] * 374761393 + q[:, 1] * 668265263 + q[:, 2] * 2147483647 + seed * 97531) & 0xffffffff; v = ((v ^ (v >> 13)) * 1274126177) & 0xffffffff; return ((v ^ (v >> 16)) & 0xffff) / 65535
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1): r = r + h(i + [dx, dy, dz]) * (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
    return r
def fbm(p, o, s=0): return sum(noise3(p * 2 ** k + 9.1 * k, s) * .5 ** (k + 1) for k in range(o)) / (1 - .5 ** o)
n = 180; t = np.tan(np.linspace(-1, 1, n) * np.pi / 4); u, v = np.meshgrid(t, t); u, v = u.ravel(), v.ravel(); one = np.ones_like(u); PP, UU, TT = [], [], []
g = np.arange(n * n).reshape(n, n); q = np.concatenate([np.stack([g[:-1, :-1], g[:-1, 1:], g[1:, 1:]], -1).reshape(-1, 3), np.stack([g[:-1, :-1], g[1:, 1:], g[1:, :-1]], -1).reshape(-1, 3)])
for k, f in enumerate([(one, u, v), (-one, -u, v), (-u, one, v), (u, -one, v), (-v, u, one), (v, u, -one)]):
    TT.append(q + k * n * n); PP.append(np.stack(f, -1)); UU.append(np.stack([u, v], -1) * .45 + rng.random(2))
D = np.concatenate(PP); D /= np.linalg.norm(D, axis=1, keepdims=True)
r = 1 + .30 * (fbm(D * 1.3 + 3, 3) - .5)
cuts = rng.normal(size=(15, 3)); cuts /= np.linalg.norm(cuts, axis=1, keepdims=True)
for c in cuts: d = D @ c; r = np.minimum(r, np.where(d > .15, (.80 + .10 * rng.random()) / np.maximum(d, .15), 9))   # worn facets
P = D * r[:, None]; P *= (1 + .035 * (fbm(D * 7, 4, 3) - .5) * 2 + .012 * (fbm(D * 26, 3, 5) - .5) * 2)[:, None]; P = P * [.62, .50, .42]; P[:, 2] += .26
# welded smooth normals over the chart borders
_, first, inv = np.unique(np.round(P, 5), axis=0, return_index=True, return_inverse=True); T = np.concatenate(TT); N = dmesh.smooth_normals(P[first], inv.reshape(-1)[T])[inv.reshape(-1)]
dmesh.save(O + "boulder.dmesh", P, T, N=N, UV0=np.concatenate(UU), materials=["Rock"]); print("boulder", len(T))


# ---------------------------------------------------------------- vine maple branch, along +X, leaves in horizontal layers. COL: R flutter, G random, B branch sway, A occlusion
class M:
    def __init__(s): s.P, s.N, s.U, s.C, s.T, s.M, s.n = [], [], [], [], [], [], 0
    def add(s, P, N, U, C, T, m): s.P.append(P); s.N.append(N); s.U.append(U); s.C.append(C); s.T.append(np.asarray(T) + s.n); s.M.append(np.full(len(T), m)); s.n += len(P)
    def save(s, f, mats): dmesh.save(O + f, np.concatenate(s.P), np.concatenate(s.T), N=np.concatenate(s.N), UV0=np.concatenate(s.U), COL=np.concatenate(s.C), MAT=np.concatenate(s.M), materials=mats); print(f, sum(map(len, s.T)))
def tube(m, pts, r0, r1, sway):
    pts = np.array(pts); k = 8; tg = np.gradient(pts, axis=0); tg /= np.linalg.norm(tg, axis=1, keepdims=True); a = np.cross(tg, [0, 0, 1.0]); a /= np.linalg.norm(a, axis=1, keepdims=True); b = np.cross(a, tg)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]; ang = np.linspace(0, 2 * np.pi, k + 1); rr = np.linspace(r0, r1, len(pts))
    N = a[:, None] * np.cos(ang)[None, :, None] + b[:, None] * np.sin(ang)[None, :, None]; P = pts[:, None] + N * rr[:, None, None]; g = np.arange(len(pts) * (k + 1)).reshape(len(pts), k + 1)
    T = np.concatenate([np.stack([g[:-1, :-1], g[1:, :-1], g[1:, 1:]], -1).reshape(-1, 3), np.stack([g[:-1, :-1], g[1:, 1:], g[:-1, 1:]], -1).reshape(-1, 3)])
    fn = np.cross(P.reshape(-1, 3)[T[:, 1]] - P.reshape(-1, 3)[T[:, 0]], P.reshape(-1, 3)[T[:, 2]] - P.reshape(-1, 3)[T[:, 0]]); T = T if (fn * N.reshape(-1, 3)[T[:, 0]]).sum() > 0 else T[:, ::-1]
    C = np.zeros((g.size, 4)); C[:, 2] = np.repeat(sway(L / L[-1]), k + 1); C[:, 3] = 1; m.add(P.reshape(-1, 3), N.reshape(-1, 3), np.stack([np.tile(ang / 6.28 * .1, len(pts)), np.repeat(L, k + 1)], -1), C, T, 0)
# leaf shapes in uv space
cnt = max(cv2.findContours((al > .5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea); poly = cv2.approxPolyDP(cnt, 2.2, True)[:, 0].astype(float)
res = 1024.0; cx, base = (x0 + x1) / 2, None
low = poly[poly[:, 1] > y0 + .72 * (y1 - y0)]; stem = poly[np.argmax(poly[:, 1])]; width = [np.ptp(np.where(al[y] > .5)[0]) if (al[y] > .5).any() else 0 for y in range(y1 + 1)]
yb = max(y for y in range(y0, y1) if width[y] > .12 * (x1 - x0)); centre = np.array([stem[0], yb - .10 * (y1 - y0)]); print("leaf polygon", len(poly), "centre", centre)
def tri_poly(poly, c):
    try:
        import mapbox_earcut as E; v = poly.astype(np.float64); return poly, E.triangulate_float64(v, np.array([len(v)], np.uint32)).reshape(-1, 3)
    except ImportError:
        # rings towards the centre: the leaf is star shaped around the leaf base, near enough
        rings = [c + (poly - c) * s for s in (1, .72, .42, .16)]; V = np.concatenate(rings + [c[None]]); k = len(poly); T = []
        for i in range(k):
            j = (i + 1) % k
            for q in range(3): T += [[q * k + i, q * k + j, (q + 1) * k + j], [q * k + i, (q + 1) * k + j, (q + 1) * k + i]]
            T.append([3 * k + i, 3 * k + j, 4 * k])
        return V, np.array(T)
Vp, Tp = tri_poly(poly, centre); gx, gy = np.meshgrid(np.linspace(x0 - 6, x1 + 6, 9), np.linspace(y0 - 6, y1 + 6, 9)); Vc = np.stack([gx.ravel(), gy.ravel()], -1); g = np.arange(81).reshape(9, 9)
Tc = np.concatenate([np.stack([g[:-1, :-1], g[:-1, 1:], g[1:, 1:]], -1).reshape(-1, 3), np.stack([g[:-1, :-1], g[1:, 1:], g[1:, :-1]], -1).reshape(-1, 3)])
def leaf(m, V, T, pos, yaw, size, droop, tilt, rnd, sway):
    q = (V - [stem[0], stem[1]]) / (y1 - y0); x, y = -q[:, 1], -q[:, 0]                          # x along the leaf from the stem, y to the left
    z = -droop * x * x - .12 * np.abs(y) ** 1.5 + .03 * np.sin(x * 9 + y * 7 + rnd * 6); P = np.stack([x, y, z], -1) * size
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); T = np.where((f[:, 2] < 0)[:, None], T[:, ::-1], T); N = dmesh.smooth_normals(P, T)
    c, s = np.cos(tilt), np.sin(tilt); Rx = np.array([[1, 0, 0], [0, c, -s], [0, s, c]]); c, s = np.cos(yaw), np.sin(yaw); Rm = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ Rx
    C = np.stack([np.clip(np.hypot(x, y) * 1.1, 0, 1), np.full(len(x), rnd), np.full(len(x), sway), .75 + .25 * np.clip(x, 0, 1)], -1)
    m.add(P @ Rm.T + pos, N @ Rm.T, np.stack([V[:, 0] / res, 1 - V[:, 1] / res], -1), C, T, 1)
for f, V, T in (("branch_geo.dmesh", Vp, Tp), ("branch_card.dmesh", Vc, Tc)):
    rng = np.random.default_rng(11); m = M(); s = np.linspace(0, 1, 26); main = np.stack([s * 1.25, .06 * np.sin(s * 5), 1.35 + .16 * s - .20 * s * s], -1); tube(m, main, .010, .0035, lambda t: t ** 1.5)
    for k in range(9):
        a = .22 + k * .088; i = int(a * 25); p0 = main[i]; side = 1 if k % 2 else -1; ln = .42 * (1.15 - a) + .08; tw = np.linspace(0, 1, 10)[:, None]; d = np.array([.62, side * .78, .10]); tp = p0 + d * tw * ln + [0, 0, -.05] * tw ** 2; tube(m, tp, .0042, .0018, lambda t, a=a: a ** 1.5 + .2 * t)
        for q in range(4):
            u = min(1, .42 + q * .2); pos = tp[int(u * 9)]; rnd = rng.random(); yaw = np.arctan2(d[1], d[0]) + (0 if q == 3 else (1 if q % 2 else -1) * (.7 + .3 * rng.random())); leaf(m, V, T, pos, yaw, .115 + .05 * rng.random(), .10 + .30 * rng.random(), rng.normal() * .22, rnd, a ** 1.5 + .2 * u)
    for yaw in (-.5, 0, .5): leaf(m, V, T, main[-1], yaw, .13, .2, rng.normal() * .2, rng.random(), 1.1)
    m.save(f, ["Bark", "Leaf"])

# ---------------------------------------------------------------- grass tuft, 45 cm, for the wind and trample test. uv points at the green of the leaf picture
rng = np.random.default_rng(2); m = M(); k = 9
for i in range(26):
    a, r0, h, w = rng.random() * 6.283, .10 * rng.random() ** .5, .45 * (.6 + .4 * rng.random()), .0035 + .002 * rng.random(); d = np.array([np.cos(a), np.sin(a), 0]); sd = np.array([-d[1], d[0], 0]); t = np.linspace(0, 1, k)[:, None]
    mid = d * r0 + d * (.16 * rng.random() + .04) * t ** 2 + np.array([0, 0, 1.0]) * h * t * (1 - .12 * t); ww = w * (1 - t ** 2.2) + .0002; P = np.concatenate([mid - sd * ww, mid + sd * ww]); T = np.concatenate([[[q, k + q, k + q + 1], [q, k + q + 1, q + 1]] for q in range(k - 1)])
    N = dmesh.smooth_normals(P, T); tt = np.concatenate([t, t])[:, 0]; m.add(P, N, np.stack([.42 + tt * .02, .5 + tt * .1], -1), np.stack([tt, np.full(2 * k, rng.random()), np.zeros(2 * k), .45 + .55 * tt], -1), T, 0)
m.save("tuft.dmesh", ["Leaf"])
