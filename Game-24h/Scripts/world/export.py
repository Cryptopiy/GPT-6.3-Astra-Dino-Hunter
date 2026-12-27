"""Files for the engine and the other teams. Formats: Docs/TERRAIN.md"""
import os, struct, time, numpy as np, torch
from scipy.spatial import Delaunay
import geo, tt, far, near, dmesh
from tt import DEV, grid, fbm, smoothstep, blur, sample, resample
from far import T
ROOT = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../.."); OUT = ROOT + "/Source_Assets/world"
ZONES = ["oldforest", "youngforest", "aspen", "willow", "meadow", "gravel", "rock", "marsh", "camp"]
SURF = {"ForestFloor": 0, "Mud": 1, "Moss": 2, "Grass": 3, "Gravel": 4, "Rock": 5, "LakeBed": 1}


def write(W, MP, LY, log=print):
    import gen
    os.makedirs(OUT, exist_ok=True); os.makedirs(ROOT + "/Content/Data", exist_ok=True)
    np.save(OUT + "/height.npy", W["h"].cpu().numpy().astype(np.float32))
    np.save(OUT + "/layers.npy", LY.cpu().numpy())
    N = {k: v.cpu().numpy().astype(np.float32) for k, v in MP.items()}
    np.savez_compressed(OUT + "/maps.npz", **{k: (v if k == "water_z" else v.astype(np.float16) if k not in ("depth", "shore") else v) for k, v in N.items()})
    lines(W, log); log("height, layers, maps, lines written")
    pack(W, N, LY); log("world.bin written")
    backdrop(W, log)


def all_lines(W):
    """(kind, name, points n x 4: x, y, z, full width) metres. River and streams: z = water surface, trails: ground"""
    H = lambda Q: sample(W["h"], W["SF"], T(Q[:, 0])[None], T(Q[:, 1])[None])[0].cpu().numpy()
    L = []; R = W["R"]; Q = R["Q"]; m = (np.abs(Q) < 2300).all(1) & (R["s"] < R["s"][R["b"]] + 30)
    L.append((2, "river", np.c_[Q, R["z"], R["WL"] + R["WR"]][m]))
    for i, l in enumerate(W["SL"]):
        if not l["bad"]: L.append((1, "outlet" if l.get("outlet") else f"stream{i:02d}", np.c_[l["Q"], l["zw"], 2 * l["hw"]]))
    for t in W["TR"]: L.append((0, t["name"], np.c_[t["Q"], H(t["Q"]), t["w"]]))
    return L


def lines(W, log):
    L = all_lines(W)
    np.savez_compressed(OUT + "/lines.npz", kind=np.array([l[0] for l in L]), name=np.array([l[1] for l in L]), start=np.cumsum([0] + [len(l[2]) for l in L]), points=np.concatenate([l[2] for l in L]).astype(np.float32), ponds=np.array(W["ponds"], np.float32),
                        river_extra=np.c_[W["R"]["s"], W["R"]["WL"], W["R"]["WR"], W["R"]["pool"], W["R"]["k"]][(np.abs(W["R"]["Q"]) < 2300).all(1) & (W["R"]["s"] < W["R"]["s"][W["R"]["b"]] + 30)].astype(np.float32))


def pack(W, N, LY):
    """world.bin: see Docs/TERRAIN.md. Units in the file already are Unreal cm, cm/s"""
    k = int(round(1.5 / W["SF"][2])); G = []
    h = W["h"][::k, ::k].cpu().numpy() * 100; lo, hi = float(h.min()) - 1, float(h.max()) + 1; sc = (hi - lo) / 65534
    G.append(("height", 2, sc, lo, np.round((h - lo) / sc).astype(np.uint16), 150.0))
    w = N["water_z"] * 100; lw = float(np.nanmin(w)) - 1; sw = (float(np.nanmax(w)) + 1 - lw) / 65500
    G.append(("water_z", 2, sw, lw, np.where(np.isnan(w), 65535, np.round((w - lw) / sw)).astype(np.uint16), 150.0))
    for a in ("flow_x", "flow_y"): G.append((a, 1, 1.7, 0.0, np.round(N[a] * 100 / 1.7).clip(-127, 127).astype(np.int8), 150.0))
    G.append(("shore", 3, 5.0, 0.0, np.round(N["shore"] * 20).clip(-32000, 32000).astype(np.int16), 150.0))
    a = LY[:, ::k, ::k].argmax(0).cpu().numpy(); lut = np.array([SURF[x] for x in ("ForestFloor", "Mud", "Moss", "Grass", "Gravel", "Rock", "LakeBed")], np.uint8)
    G.append(("surface", 0, 1.0, 0.0, lut[a], 150.0))
    for a in ("trail", "stream"): G.append((a, 0, 25.0, 0.0, np.round(N[a] * 4).clip(0, 255).astype(np.uint8), 150.0))
    for a in ("canopy", "moisture"): G.append((a, 0, 1 / 255, 0.0, np.round(N[a] * 255).clip(0, 255).astype(np.uint8), 150.0))
    for z in ZONES: G.append(("z_" + z, 0, 1 / 255, 0.0, np.round(N["z_" + z][::2, ::2] * 255).clip(0, 255).astype(np.uint8), 300.0))
    L = all_lines(W); head = 24; tab = 48; pos = (head + tab * len(G) + 63) // 64 * 64; T_ = b""; body = []
    for n, ty, s, o, arr, st in G:
        T_ += struct.pack("<16siffiffq", n.encode(), arr.shape[0], st, -151200.0, ty, s, o, pos); b = np.ascontiguousarray(arr).tobytes(); b += b"\0" * (-len(b) % 64); body.append(b); pos += len(b)
    f = open(ROOT + "/Content/Data/world.bin", "wb"); f.write(struct.pack("<IIiiq", 0x444C5744, 1, len(G), len(L), pos)); f.write(T_); f.write(b"\0" * ((-(head + len(T_))) % 64))
    for b in body: f.write(b)
    for kind, _, P in L: P = np.asarray(P, np.float32) * 100; f.write(struct.pack("<ii", kind, len(P)) + P.astype("<f4").tobytes())
    f.close()


# ------------------------------------------------------------------ backdrop
class Outside:
    """height of everything outside the playable square; equals the landscape on its border"""
    def __init__(s, W):
        s.W = W; s.FG = W["FG"]; B = W["B"]; sp = near.spec(1.5); h = resample(B["h"], B["sp"], sp)
        h, wz, _ = near.river_shape(h, W["R"], sp); o = [l for l in W["SL"] if l.get("outlet")]
        h, wz, *_ = near.carve_streams(h, wz, o, sp); s.nb, s.sp = h, sp

    def __call__(s, x, y):
        r = None
        for i, (h, sp) in enumerate(s.FG):
            v = sample(h, sp, x, y, "bicubic")
            if r is None: r = v
            else:
                e = 3 * sp[2]; r = torch.where((x > sp[0] + e) & (x < sp[0] + sp[2] * (sp[3] - 1) - e) & (y > sp[1] + e) & (y < sp[1] + sp[2] * (sp[4] - 1) - e), v, r)
        nb = sample(s.nb, s.sp, x, y); m = torch.maximum(x.abs(), y.abs()); r = torch.lerp(nb, r, smoothstep(1770, 1815, m))
        cx, cy = x.clamp(-1512, 1512), y.clamp(-1512, 1512); d = torch.hypot(x - cx, y - cy)
        dh = sample(s.W["h"], s.W["SF"], cx, cy) - sample(s.nb, s.sp, cx, cy)
        return r + dh * (1 - smoothstep(0, 25, d)) * (d < 25)


def backdrop(W, log=print):
    O = Outside(W); pts = []

    def ev(P): return torch.cat([O(a[:, 0], a[:, 1]) for a in T(P).split(4000000)]).cpu().numpy() if len(P) else np.zeros(0)

    def level(x0, y0, st, n, ny, tolk, tol0, inside=None):
        """nodes of the grid that are not on the twice coarser one and that matter"""
        X, Y = grid(x0, y0, st, n, ny); h = torch.cat([O(a, b) for a, b in zip(X.split(512), Y.split(512))])
        d = torch.hypot((X.abs() - 1512).clamp_min(0), (Y.abs() - 1512).clamp_min(0))
        e = torch.zeros_like(h); s = tt.shift
        e[1::2, ::2] = (h - 0.5 * (s(h, 1, 0, 0) + s(h, -1, 0, 0)))[1::2, ::2].abs(); e[::2, 1::2] = (h - 0.5 * (s(h, 0, 1, 0) + s(h, 0, -1, 0)))[::2, 1::2].abs()
        e[1::2, 1::2] = (h - 0.25 * (s(h, 1, 1, 0) + s(h, -1, 1, 0) + s(h, 1, -1, 0) + s(h, -1, -1, 0)))[1::2, 1::2].abs()
        e[0] = e[-1] = 0; e[:, 0] = e[:, -1] = 0
        k = (e > tol0 + tolk * d) & (torch.maximum(X.abs(), Y.abs()) > 1512.1)
        if inside is not None: k &= inside(X, Y, d)
        return torch.stack([X[k], Y[k]], 1).cpu().numpy()
    g = np.arange(-12288, 12289, 96.0); X, Y = np.meshgrid(g, g, indexing="ij"); P = np.stack([X.ravel(), Y.ravel()], 1); pts.append(P[np.abs(P).max(1) > 1513])
    lim = 0.0002
    for st in (48.0, 24.0, 12.0): n = int(24576 / st) + 1; pts.append(level(-12288.0, -12288.0, st, n, n, lim, 0.25))
    for (h, sp) in W["FG"][1:]:
        x0 = np.ceil(sp[0] / 12) * 12; y0 = np.ceil(sp[1] / 12) * 12; n = int((sp[0] + sp[2] * (sp[3] - 1) - x0) // sp[2]); n -= (n + 1) % 2
        pts.append(level(float(x0), float(y0), sp[2], n, n, lim, 0.2))
    for st, lo, hi in ((6.0, 0, 400), (3.0, 0, 120), (1.5, 0, 14)):
        n = int(3840 / st) + 1; pts.append(level(-1920.0, -1920.0, st, n, n, 0.0004, 0.05, lambda X, Y, d: d < hi))
    # the seam: exactly the border samples of the landscape, then graded rings
    st = W["SF"][2]; b = np.arange(-1512, 1512 + st / 2, st); B = np.r_[np.c_[b, 0 * b - 1512], np.c_[b, 0 * b + 1512], np.c_[0 * b[1:-1] - 1512, b[1:-1]], np.c_[0 * b[1:-1] + 1512, b[1:-1]]]
    off = 1.0; 
    while off < 30:
        s = 0.75 + 0.14 * off; a = np.arange(-1512 - off, 1512 + off + s / 2, s); c = 1512 + off; pts.append(np.r_[np.c_[a, 0 * a - c], np.c_[a, 0 * a + c], np.c_[0 * a - c, a], np.c_[0 * a + c, a]]); off += s
    P = np.vstack(pts); P = np.unique(np.round(P, 3), axis=0); keep = np.abs(P).max(1) > 1512.4; P = np.vstack([B, P[keep]])
    log(f"backdrop points {len(P)}")
    tri = Delaunay(P).simplices; c = P[tri].mean(1); tri = tri[np.abs(c).max(1) > 1512]
    a, b_, c = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]; ar = (b_[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b_[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); tri = tri[np.abs(ar) > 1e-4]; ar = ar[np.abs(ar) > 1e-4]
    tri[ar < 0] = tri[ar < 0][:, [0, 2, 1]]                                      # counter-clockwise from above in x, y
    nb = len(B); z = ev(P); hb = W["h"].cpu().numpy(); ij = np.round((P[:nb] + 1512) / st).astype(int); z[:nb] = hb[ij[:, 0], ij[:, 1]]
    # normals from the surface itself, step grows with distance
    d = np.hypot(np.maximum(np.abs(P[:, 0]) - 1512, 0), np.maximum(np.abs(P[:, 1]) - 1512, 0)); e = np.clip(1.5 + d * 0.004, 1.5, 9)
    ex, ey = np.stack([e, 0 * e], 1), np.stack([0 * e, e], 1); gx = (ev(P + ex) - ev(P - ex)) / (2 * e); gy = (ev(P + ey) - ev(P - ey)) / (2 * e)
    H = W["h"]; _, sx, sy = tt.slope_deg(H, st); i, j = T(ij[:, 0]).long(), T(ij[:, 1]).long(); gx[:nb] = sx[i, j].cpu().numpy(); gy[:nb] = sy[i, j].cpu().numpy()
    COL = far_masks(P, z, gx, gy, ev)
    # skirt: hangs under the landscape edge so that no crack of light can open
    zs = z[:nb] - 4.0; inn = np.clip(P[:nb], -1511.0, 1511.0); Ps = np.c_[inn, zs]
    order = {tuple(p): i for i, p in enumerate(np.round(P[:nb], 3))}; seg = []
    for (fx, fy, dx, dy) in ((-1512, -1512, st, 0), (1512, -1512, 0, st), (1512, 1512, -st, 0), (-1512, 1512, 0, -st)):
        m = int(round(3024 / st)); q = np.round(np.stack([fx + dx * np.arange(m + 1), fy + dy * np.arange(m + 1)], 1), 3); seg.append(np.array([order[tuple(p)] for p in q]))
    V = np.r_[np.c_[P, z], Ps]; ST = []
    for s in seg: a, b_ = s[:-1], s[1:]; ST.append(np.r_[np.c_[a, b_, b_ + len(P)], np.c_[a, b_ + len(P), a + len(P)]])
    ST = np.vstack(ST); TT = np.vstack([tri, ST])
    N = np.stack([-gx, -gy, np.ones_like(gx)], 1); N /= np.linalg.norm(N, axis=1, keepdims=True); N = np.r_[N, N[:nb]]; COL = np.r_[COL, COL[:nb]]
    UV = V[:, :2] / 24576 + 0.5
    # file space: right handed, Y left -> y = -east; mirrored, so the winding turns
    V2 = V * [1, -1, 1]; N2 = N * [1, -1, 1]; TT = TT[:, [0, 2, 1]]
    # pieces: near ring, peaks sector, the rest (separate meshes cull and stream better)
    cen = V[TT].mean(1); r = np.abs(cen[:, :2]).max(1); pk = (cen[:, 0] < -3300) & (cen[:, 0] > -8250) & (cen[:, 1] > -4850) & (cen[:, 1] < 150)
    for name, m in (("near", r < 2304), ("peaks", pk), ("far", ~pk & (r >= 2304))):
        t = TT[m]; u, inv = np.unique(t, return_inverse=True)
        dmesh.save(OUT + f"/backdrop_{name}.dmesh", V2[u], inv.reshape(-1, 3), N=N2[u], UV0=np.c_[UV[u, 0], UV[u, 1]], COL=COL[u], materials=["Backdrop"], meta=dict(space="x north, y = -east, metres, world origin", colour="R snow streaks G forest B rock A occlusion"))
        log(f"  backdrop_{name}: {len(t)} triangles, {len(u)} vertices")
    # height and cover of the far land for people who plant far trees
    X, Y = grid(-12288.0, -12288.0, 24.0, 1025, 1025); f = lambda e=0: O(X.reshape(-1), Y.reshape(-1)).cpu().numpy()
    q = np.stack([X.reshape(-1).cpu().numpy(), Y.reshape(-1).cpu().numpy()], 1); zz = ev(q); e = 12.0
    gx = (ev(q + [e, 0]) - ev(q - [e, 0])) / 24; gy = (ev(q + [0, e]) - ev(q - [0, e])) / 24; c = far_masks(q, zz, gx, gy, ev)
    np.savez_compressed(OUT + "/backdrop_maps.npz", height=zz.reshape(1025, 1025).astype(np.float32), forest=c[:, 1].reshape(1025, 1025).astype(np.float16), snow=c[:, 0].reshape(1025, 1025).astype(np.float16), x0=-12288.0, y0=-12288.0, step=24.0)


def far_masks(P, z, gx, gy, ev):
    """vertex colour: R snow lying in summer (couloirs, aprons), G forest cover, B bare rock, A occlusion"""
    x, y = T(P[:, 0]), T(P[:, 1]); h = T(z); sl = torch.rad2deg(torch.atan(torch.hypot(T(gx), T(gy))))

    def lap(e): return T((ev(P + [e, 0]) + ev(P - [e, 0]) + ev(P + [0, e]) + ev(P - [0, e])) / 4 - z) / e
    c1, c2, c3 = lap(14.0), lap(45.0), lap(150.0)
    tl = 690 + 70 * fbm(x, y, 700, 3, 901) + 35 * fbm(x, y, 120, 2, 902) + 160 * c3.clamp(-0.5, 0.3)
    n = fbm(x, y, 85, 3, 903)
    rock = torch.maximum(smoothstep(37, 47, sl + 5 * n), smoothstep(-10, 130, h - tl) * smoothstep(22, 34, sl + 8 * n))
    forest = smoothstep(60, -110, h - tl + 45 * n) * smoothstep(49, 38, sl) * (0.62 + 0.38 * smoothstep(-0.35, 0.05, fbm(x, y, 330, 3, 904)))
    snow = smoothstep(730, 900, h + 70 * n) * smoothstep(-0.10, 0.10, 0.9 * c1 + 1.3 * c2 + 0.25 * c3 + 0.10 * n - (sl - 33) * 0.011 + 0.00012 * (h - 900))
    ao = (1 - 1.1 * (0.6 * c2 + 0.8 * c3).clamp(0, 0.6)).clamp(0.3, 1)
    return torch.stack([snow, forest * (1 - snow), rock, ao], 1).clamp(0, 1).cpu().numpy()
