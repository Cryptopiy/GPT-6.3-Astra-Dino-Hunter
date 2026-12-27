"""The old waxed jacket thrown over the corner of the table -> Source_Assets/camp/jacket.dmesh.   python Scripts/camp/drape.py
Own position based cloth in numpy (table, self collision, friction): the Blender solver of cloth.py threw this piece 15 m away. Origin = on the table top at (0.70, -0.16) of the table (DinoCamp.cpp), file y = - Unreal y."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import *
from scipy.spatial import cKDTree
S = .0095; rng = np.random.default_rng(4)
LO, HI = np.array([-1.65, -.625, -.046]), np.array([.25, .305, 0.])        # table boards in jacket space
P, X0, CON, GR, o = [], [], [], [], 0
def piece(fn, nu, nv, su, sv, closed=False):
    """grid cloth: fn(u in metres, v in metres) -> start position. Returns its index block"""
    global o
    U, V = np.meshgrid(np.arange(nu) * su, np.arange(nv) * sv, indexing="ij"); p = np.stack(np.broadcast_arrays(*fn(U, V)), -1).reshape(-1, 3); I = o + np.arange(nu * nv).reshape(nu, nv); o += nu * nv; P.append(p); GR.append((I, np.stack([U, V], -1).reshape(-1, 2), closed))
    def add(a, b, L, k):
        a, b = a.reshape(a.shape), b.reshape(a.shape)
        for i in range(2):
            for j in range(2): CON.append((a[i::2, j::2].ravel(), b[i::2, j::2].ravel(), L, k))
    def link(di, dj, k, L):
        if closed: A = I if dj == 0 else I[:, :nv - dj]; B = np.roll(I, -di, 0)[:, dj:] if dj else np.roll(I, -di, 0)
        else: A = I[:nu - di, :nv - dj]; B = I[di:, dj:]
        # neighbours along a long step share particles: split into independent sets by blocks of the step
        m = max(di, dj, 1)
        ii, jj = np.indices(A.shape); key = ((ii // max(di, 1)) % 2) * (di > 0) + 2 * ((jj // max(dj, 1)) % 2) * (dj > 0)
        for q in np.unique(key): s = key == q; CON.append((A[s], B[s], L, k))
    d = math.hypot(su, sv); link(1, 0, 1., su); link(0, 1, 1., sv); link(1, 1, .35, d)
    A, B = (I[1:, :nv - 1], I[:nu - 1, 1:]); ii, jj = np.indices(A.shape); [CON.append((A[(ii + 2 * jj) % 4 == q], B[(ii + 2 * jj) % 4 == q], d, .35)) for q in range(4)]
    link(3, 0, .16, 3 * su); link(0, 3, .16, 3 * sv); link(6, 0, .05, 6 * su); link(0, 6, .05, 6 * sv); return I
W, H = .92, .64; nu, nv = int(W / S), int(H / S)
def body(u, v):       # folded lengthwise, the upper half lies loosely on the lower one
    s = u / W * 2 - 1; f = np.abs(s); x = -.31 + v + .035 * np.sin(u * 6); y = .345 - f * .43 + .03 * np.sin(v * 9) * (s > 0) + .10 * (v / H - .5); z = .05 + np.where(s > 0, .045, 0.) * np.clip(f * 5, 0, 1) + .012 * np.sin(v * 24 + s) + .010 * np.sin(f * 15 + v * 8); return x, y, z
B = piece(body, nu, nv, S, S)
R = .066; ns = int(2 * math.pi * R / S); nl = int(.54 / S)
def sleeve(u, v): a = u / (ns * S) * 2 * math.pi; r = R * (1 - .22 * v / .54); return -.24 + v * .90 + .02 * np.sin(v * 9), .17 - v * .30 + r * np.cos(a) * 1.1, .215 + r * np.sin(a) * .7 + .008 * np.sin(v * 40 + a)
SL = piece(sleeve, ns, nl, S, S, True)
def collar(u, v): return -.305 - v * .25, -.06 + u, .155 + .05 * np.sin(np.clip(v / .09, 0, 1) * 3.0)
C = piece(collar, int(.36 / S), int(.085 / S), S, S)
P = np.concatenate(P); Q = P.copy(); n = len(P)
# collar sewn to the upper layer of the body
up = B[nu // 2 + 2:nu // 2 + 2 + C.shape[0], 0]; k = min(len(up), C.shape[0]); CON.append((C[:k, 0], up[::-1][:k], .004, .5))
same = np.zeros(n, int); same[SL.ravel()] = 1; gi = np.zeros((n, 2), int)
for I, _, _ in GR: a, b = np.indices(I.shape); gi[I.ravel()] = np.stack([a.ravel(), b.ravel()], 1)
pid = np.concatenate([np.full(I.size, i) for i, (I, _, _) in enumerate(GR)]); T_ = .0078; dt = 1 / 110; steps = 420; pairs = None
for it in range(steps):
    vel = (P - Q) / dt * (.985 if it < 330 else .93); vel[:, 2] -= 9.81 * dt; sp = np.linalg.norm(vel, axis=1); vel *= np.minimum(1, 2.2 / np.maximum(sp, 1e-9))[:, None]; Q = P.copy(); P = P + vel * dt
    if it % 2 == 0:
        pr = cKDTree(P).query_pairs(T_ * 1.25, output_type="ndarray"); a, b = pr[:, 0], pr[:, 1]; far = (pid[a] != pid[b]) | (np.abs(gi[a] - gi[b]).max(1) > 2); wrap = (pid[a] == 1) & (pid[b] == 1) & (np.abs(gi[a, 0] - gi[b, 0]) >= ns - 2) & (np.abs(gi[a, 1] - gi[b, 1]) <= 2); pairs = pr[far & ~wrap]
    for j in range(14):
        for a, b, L, kk in CON:
            d = P[b] - P[a]; l = np.sqrt((d * d).sum(1)); c = ((l - L) / np.maximum(l, 1e-9) * .5 * kk)[:, None] * d; P[a] += c; P[b] -= c
        if len(pairs) and j % 3 == 0:
            a, b = pairs.T; d = P[b] - P[a]; l = np.sqrt((d * d).sum(1)); s = l < T_; c = ((l[s] - T_) / np.maximum(l[s], 1e-6) * .42)[:, None] * d[s]; w = np.bincount(np.r_[a[s], b[s]], minlength=n).clip(1); np.add.at(P, a[s], c / np.sqrt(w[a[s]])[:, None]); np.add.at(P, b[s], -c / np.sqrt(w[b[s]])[:, None])
        # table: push out through the nearest face, friction
        g = .0035; ins = ((P > LO - g) & (P < HI + g)).all(1)
        if ins.any():
            p = P[ins]; face = np.stack([HI[2] + g - p[:, 2], p[:, 0] * 0 + 9, HI[0] + g - p[:, 0], HI[1] + g - p[:, 1], p[:, 1] - LO[1] + g], 1); face[Q[ins, 2] > HI[2] - .004, 2:] = 9; f = face.argmin(1); m = face[np.arange(len(p)), f]; old = Q[ins]; fr = .8
            t = p - old; p2 = p.copy(); p2 -= t * fr * (1 if j == 13 else .35); top = f == 0; p2[top, 2] = HI[2] + g; p2[f == 2, 0] = HI[0] + g; p2[f == 3, 1] = HI[1] + g; p2[f == 4, 1] = LO[1] - g; P[ins] = p2
    if it % 60 == 0: print(it, "speed", round(float(np.linalg.norm(P - Q, axis=1).mean() / dt), 3), "low", P[:, 2].min().round(3), flush=True)
from scipy.ndimage import map_coordinates
parts = []; th = .0016
for I, uv, closed in GR:                       # finer grid, two sides, hem round the edge
    K = 2; p = P[I]
    if closed: p = np.concatenate([p, p[:1]], 0)
    a, b = p.shape[:2]
    for_ = np.stack(np.meshgrid(np.linspace(0, a - 1, (a - 1) * K + 1), np.linspace(0, b - 1, (b - 1) * K + 1), indexing="ij")); fine = np.stack([map_coordinates(np.pad(p[..., c], 3, mode="reflect", reflect_type="odd"), for_ + 3, order=3) for c in range(3)], -1); A, B_ = fine.shape[:2]
    UV = np.stack([for_[0].ravel() * S / .45, for_[1].ravel() * S / .45], 1); V = fine.reshape(-1, 3); T = grid(A, B_); N = welded_normals(V, T); w = noise(V * 26, 1, 3, 3) * .0006
    for sg in (1, -1): m = M(V + N * (sg * th / 2 + w)[:, None], T.copy(), UV.copy(), slot="Waxed"); m.COL[:] = (.12, .5, 0, .3); parts.append(m if sg > 0 else m.flip())
    edges = [fine[:, 0], fine[:, -1]] + ([] if closed else [fine[0], fine[-1]])
    for e in edges: h = tube(e[::2], .0030, 8, "Waxed", (.45, .45)); h.COL[:] = (.25, .5, 0, .8); parts.append(h)
Bf = P[GR[0][0]]; N = np.cross(np.gradient(Bf, axis=0), np.gradient(Bf, axis=1)); N /= np.linalg.norm(N, axis=2, keepdims=True)
for v in (9, 26, 43):                          # press studs along the upper edge
    i, q = nu - 4, Bf[nu - 4, v]; nn = N[i, v] * (1 if N[i, v, 2] > 0 else -1); b = lathe(smooth_prof([(.0085, 0, .0008), (.0082, .0022, .001), (.006, .0030, .001), (.0055, .0024, .0005), (0, .0024)], 5), 24, "Button"); ax = np.cross((0, 0, 1), nn); an = math.degrees(math.acos(np.clip(nn[2], -1, 1))); b.rot(tuple(ax) if np.linalg.norm(ax) > 1e-6 else "x", an).move(q + nn * .0014); b.COL[:] = (.1, .5, 0, 0); parts.append(b)
save("jacket", parts)
