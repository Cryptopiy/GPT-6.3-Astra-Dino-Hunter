"""Builds every mesh of the rifle: python Assets/rifle/build.py [part ...]
1. surface nets of the distance shapes (Assets/rifle/parts.py), cached per part by the text of the source
2. reduction in headless Blender, projection back to the exact surface, exact normals
3. turned parts (lathe.py), cut diamonds (checker()), assembly into .dmesh files with rest position, wear and finish in the UV sets

Vertex data read by Shaders/DinoRifle.ush:  UV0 machining coordinate (along, around) cm; UV1 rest x, y; UV2 rest z, wear 0..1; UV3 occlusion, special
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "Tools")]
import numpy as np

import dmesh
import lathe as L
import parts as R
from sdf import *

OUT = ROOT / "Assets/build/rifle"
CACHE = ROOT / "_scratch/rifle_model/cache"
BLENDER = "blender.exe"
B = R.B


def key(name):
    """Hash of the constants, the shape's own source and everything it calls."""
    src = (HERE / "parts.py").read_text() if False else ""
    import inspect
    seen, todo = set(), [name]
    text = ""
    while todo:
        n = todo.pop()
        if n in seen or not hasattr(R, n):
            continue
        seen.add(n)
        o = getattr(R, n)
        if callable(o) and hasattr(o, "__code__"):
            s = inspect.getsource(o)
            text += s
            todo += list(o.__code__.co_names)
        elif isinstance(o, np.ndarray):
            text += n + hashlib.md5(o.tobytes()).hexdigest()
        elif isinstance(o, (int, float, tuple, list, str)):
            text += n + repr(o)
        elif isinstance(o, Curve):
            text += n + hashlib.md5(o.ys.tobytes()).hexdigest()
    return hashlib.md5((text + repr(R.RES[name]) + repr(R.BOX[name])).encode()).hexdigest()[:12]


def solids(names):
    CACHE.mkdir(parents=True, exist_ok=True)
    todo = []
    for n in names:
        f = CACHE / f"{n}_{key(n)}.npz"
        if not f.exists():
            todo.append((n, f))
    for n, f in todo:
        t = time.time()
        h, target = R.RES[n]
        lo, hi = R.BOX[n]
        wait_commit(4)
        V, F = mesh(R.SOLIDS[n], lo, hi, h)
        raw, dec = CACHE / f"raw_{n}.npz", CACHE / f"dec_{n}.npz"
        W = V * np.array([1, -1, 1], np.float32)
        dec.unlink(missing_ok=True)
        np.savez(raw, **{n + "_V": W, n + "_F": F})
        torch.cuda.empty_cache()
        for attempt in range(6):
            wait_commit(4)
            r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python", str(HERE / "bl_decimate.py"), "--", str(raw), str(dec), f"{n}={target}"], capture_output=True, text=True)
            if dec.exists():
                break
            time.sleep(10)
        else:
            raise SystemExit("decimate failed " + n + r.stdout[-1500:] + r.stderr[-1500:])
        d = np.load(dec)
        V2, F2 = d[n + "_V"] * np.array([1, -1, 1], np.float32), d[n + "_F"]
        d.close()
        V2 = project(R.SOLIDS[n], V2, 2, 0.01)
        N = normals(R.SOLIDS[n], V2, 0.004)
        np.savez(f, V=V2, F=F2, N=N)
        raw.unlink(), dec.unlink()
        for old in CACHE.glob(n + "_????????????.npz"):
            if old != f:
                old.unlink()
        print(f"{n}: {len(F)} -> {len(F2)} triangles, {time.time() - t:.0f} s", flush=True)
    res = {n: dict(np.load(CACHE / f"{n}_{key(n)}.npz")) for n in names}
    for n, d in res.items():
        if d.get("cv", 0) != 3:
            (d["C"], d["CW"]), d["cv"] = corners(R.SOLIDS[n], d["V"], d["F"]), 3
            np.savez(CACHE / f"{n}_{key(n)}.npz", **d)
    return res


def corners(f, V, F):
    """Normal and wear of the exact surface a little inside every triangle corner. Wear: how convex the surface is within 0.5 mm and 1.4 mm."""
    c = V[F].mean(1)[:, None] - V[F]
    l = np.linalg.norm(c, axis=2, keepdims=True)
    q = (V[F] + c / np.maximum(l, 1e-9) * np.minimum(0.4 * l, 0.05)).reshape(-1, 3)
    q = project(f, q, 1, 0.02)
    # many corners fall together: the wear is measured once per place
    _, first, inv = np.unique(np.round(q * 200).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    w = 0
    for rad, a in ((0.05, 0.6), (0.14, 0.4)):
        w = w + a * np.clip((lap(f, q[first], rad) - 0.10) / 0.22, 0, 1)
    return normals(f, q, 0.004).reshape(-1, 3, 3), w[inv.reshape(-1)].reshape(-1, 3).astype(np.float32)


def lap(f, P, r):
    """Mean of f on a small sphere divided by r: > 0 on convex edges."""
    D = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]] + [[a, b, c] for a in (-.577, .577) for b in (-.577, .577) for c in (-.577, .577)], np.float32)
    s = np.zeros(len(P), np.float32)
    for d in D:
        s += evaluate(f, P + d * r)
    return s / len(D) / r


def solid(d, slot, tangent="x", centre=None):
    """Decimated distance shape -> mesh dict with corner normals taken from the exact surface just inside each triangle, so that
    large flat or cylindrical triangles are not shaded by the bevel on which their corners stand."""
    V, F, N, C, W = d["V"], d["F"].astype(np.int64), d["N"], d["C"], d["CW"]
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    ln = np.linalg.norm(fn, axis=1)
    ok = ln > 1e-9
    F, C, W, fn = F[ok], C[ok], W[ok], fn[ok] / ln[ok, None]
    out = (fn * N[F].sum(1)).sum(1)
    fn = np.where(out[:, None] > 0, fn, -fn)          # outward
    corner = N[F]
    differs = np.einsum("ijk,ijk->ij", corner, C) < 0.99905          # more than 2.5 degrees
    corner = np.where(differs[..., None], C, corner)
    lost = np.einsum("ij,ikj->ik", fn, corner) < 0.4
    corner = np.where(lost[..., None], fn[:, None], corner)
    # corners with (nearly) the same normal share a vertex
    K = np.c_[F.reshape(-1), np.round(corner.reshape(-1, 3) * 60).astype(np.int64), np.round(W.reshape(-1) * 5).astype(np.int64)]
    _, first, inv = np.unique(K, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    ids = F.reshape(-1)[first]
    P, W = V[ids], W.reshape(-1)[first]
    N = np.zeros((len(ids), 3))
    np.add.at(N, inv, corner.reshape(-1, 3))
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    F = inv.reshape(-1, 3)
    F[out > 0] = F[out > 0][:, ::-1]
    if tangent == "x":
        T0 = np.tile(np.array([1.0, 0, 0]), (len(P), 1))
    else:                                             # turned about an axis in X at height 'centre'
        q = P - np.array([0, 0, centre])
        T0 = np.stack([np.zeros(len(P)), q[:, 2], -q[:, 1]], 1)
    U = np.stack([P[:, 0], P[:, 1] + P[:, 2]], 1)
    return dict(P=P, N=N, T=tan_fix(T0, N), W=W, F=F, U=U, slot=slot)


def tan_fix(Tn, N):
    t = Tn - N * (Tn * N).sum(1, keepdims=True)
    l = np.linalg.norm(t, axis=1, keepdims=True)
    alt = np.cross(N, np.array([0, 1.0, 0.03]))
    alt /= np.maximum(np.linalg.norm(alt, axis=1, keepdims=True), 1e-6)
    return np.where(l > 0.05, t / np.maximum(l, 1e-6), alt)


def lathed(m, slot, **kw):
    return dict(m, slot=slot, **kw)


# ---------------------------------------------------------------- cut diamonds
PITCH = 0.165        # distance of the cut lines
RATIO = 2.1          # length to width of a diamond


def checker(kind, side):
    """Pyramids cut along two families of lines, laid on the wood inside a panel polygon."""
    poly = np.array(R.FORE_POLY if kind == "fore" else R.GRIP_POLY, float)
    ang = 0.0 if kind == "fore" else np.radians(58)
    half = np.arctan(1 / RATIO)
    e = [np.array([np.cos(ang + s * half), np.sin(ang + s * half)]) for s in (1, -1)]
    step = PITCH / np.sin(2 * half)
    M = np.stack([e[0] * step, e[1] * step], 1)                 # lattice (a, b) -> (u, v)
    ab = np.linalg.solve(M, poly.T).T
    lo, hi = np.floor(ab.min(0)).astype(int) - 1, np.ceil(ab.max(0)).astype(int) + 1
    n = (hi - lo) * 2 + 1
    A, Bb = np.meshgrid(np.arange(n[0]), np.arange(n[1]), indexing="ij")
    uv = (np.stack([A.ravel() / 2 + lo[0], Bb.ravel() / 2 + lo[1]], 1)) @ M.T
    top = ((A % 2 == 1) & (Bb % 2 == 1)).ravel()                # centre of a diamond
    i, j = np.meshgrid(np.arange(0, n[0] - 1, 2), np.arange(0, n[1] - 1, 2), indexing="ij")
    at = lambda a, b: (a * n[1] + b).ravel()
    c = at(i + 1, j + 1)
    rim = [at(i, j), at(i + 1, j), at(i + 2, j), at(i + 2, j + 1), at(i + 2, j + 2), at(i + 1, j + 2), at(i, j + 2), at(i, j + 1)]
    F = np.concatenate([np.stack([c, rim[k], rim[(k + 1) % 8]], 1) for k in range(8)])
    d = evaluate(lambda p: poly2(p[:, 0], p[:, 1], poly), np.c_[uv, np.zeros(len(uv))])
    F = F[(d[F] < 0).any(1) & (d[F].min(1) < -0.02)]
    used = np.unique(F)
    # pull what sticks out back onto the border
    outw = used[d[used] > -0.012]
    p = uv[outw]
    a, b = poly, np.roll(poly, -1, 0)
    ed = b - a
    t = np.clip(((p[:, None] - a) * ed).sum(-1) / (ed * ed).sum(-1), 0, 1)
    q = a + t[..., None] * ed
    k = ((q - p[:, None]) ** 2).sum(-1).argmin(1)
    uv = uv.copy()
    uv[outw] = q[np.arange(len(p)), k]
    edge = np.zeros(len(uv), bool)
    edge[outw] = True
    # onto the wood
    if kind == "fore":
        phi = uv[:, 1] / 2.05
        O = np.stack([uv[:, 0], np.zeros(len(uv)), np.full(len(uv), B - 1.35)], 1)
        D = np.stack([np.zeros(len(uv)), side * np.cos(phi), -np.sin(phi)], 1)
        s0, s1 = 0.5, 4.5
    else:
        O = np.stack([uv[:, 0], np.zeros(len(uv)), uv[:, 1]], 1)
        D = np.tile(np.array([0, side, 0.0]), (len(uv), 1))
        s0, s1 = 0.2, 4.0
    a, b = np.full(len(uv), s0), np.full(len(uv), s1)
    for _ in range(26):
        m = (a + b) / 2
        neg = evaluate(R.stock_raw, O + D * m[:, None]) < 0
        a, b = np.where(neg, m, a), np.where(neg, b, m)
    P = O + D * a[:, None]
    N = normals(R.stock_raw, P, 0.02)
    # height: peaks a little below the wood, worn a little lower at random; valleys just above the floor of the panel
    rng = np.random.default_rng(5 + (side > 0) + 2 * (kind == "fore"))
    hgt = np.full(len(uv), -R.PANEL_DEPTH + 0.006)
    hgt[top] = -0.010 - 0.008 * rng.random(top.sum()) ** 2
    hgt[edge] = -R.PANEL_DEPTH + 0.004
    P = P + N * hgt[:, None]
    tri = P[F]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    l = np.linalg.norm(fn, axis=1)
    ok = l > 1e-7
    F, tri, fn = F[ok], tri[ok], fn[ok] / l[ok, None]
    fl = (fn * N[F].sum(1)).sum(1) > 0
    F[fl] = F[fl][:, ::-1]
    fn[~fl] *= -1
    tri = P[F]
    base = N[F]
    isTop = top[F] & ~edge[F]
    w = np.where(isTop, 0.55, 0.12)[..., None]
    nn = fn[:, None] * (1 - w) + base * w
    nn /= np.linalg.norm(nn, axis=2, keepdims=True)
    P3, N3 = tri.reshape(-1, 3), nn.reshape(-1, 3)
    W = np.where(isTop, 1.0, 0.0).reshape(-1)
    m = dict(P=P3, N=N3, W=W, F=np.arange(len(P3)).reshape(-1, 3), slot="checker", U=np.stack([uv[F][..., 0].ravel(), uv[F][..., 1].ravel()], 1), O=np.where(W > 0.5, 1.0, 0.25))
    m["T"] = tan_fix(np.tile([1.0, 0, 0], (len(P3), 1)), N3)
    return m


# ---------------------------------------------------------------- assembly
def write(name, pieces, pivot=(0, 0, 0)):
    slots = []
    arr = {k: [] for k in ("pos", "nrm", "tan", "uv0", "uv1", "uv2", "uv3")}
    tri, mat, base = [], [], 0
    for m in pieces:
        if m["slot"] not in slots:
            slots.append(m["slot"])
        P, n = np.asarray(m["P"], float), len(m["P"])
        Tn = tan_fix(np.asarray(m["T"], float), np.asarray(m["N"], float))
        arr["pos"].append(P - np.array(pivot)), arr["nrm"].append(m["N"]), arr["tan"].append(np.c_[Tn, np.ones(n)])
        arr["uv0"].append(m["U"]), arr["uv1"].append(P[:, :2]), arr["uv2"].append(np.c_[P[:, 2], m["W"]])
        arr["uv3"].append(np.c_[m.get("O", np.ones(n)), np.full(n, m.get("special", 0.0))])
        tri.append(np.asarray(m["F"]) + base), mat.append(np.full(len(m["F"]), slots.index(m["slot"])))
        base += n
    arr = {k: np.concatenate(v).astype(np.float32) for k, v in arr.items()}
    F = np.concatenate(tri)
    dmesh.save(OUT / f"SM_{name}.dmesh", slots=slots, tri=F.astype(np.uint32), mat=np.concatenate(mat).astype(np.uint16), **arr)
    COUNT[name] = len(F)
    print(f"SM_{name}: {len(F)} triangles, {base} vertices, slots {slots}", flush=True)


COUNT = {}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    want = lambda *n: not only or only & set(n)
    P = json.loads((HERE / "rifle_parts.json").read_text())["parts"]
    pv = lambda n: P[n]["pivot"]

    if want("Stock"):
        s = solids(["stock", "butt_pad", "pad_spacer", "grip_cap", "grip_cap_screw", "sling_studs"])
        write("Stock", [solid(s["stock"], "wood"), checker("fore", 1), checker("fore", -1), checker("grip", 1), checker("grip", -1), solid(s["butt_pad"], "rubber"),
                        solid(s["pad_spacer"], "spacer"), solid(s["grip_cap"], "blued"), solid(s["grip_cap_screw"], "blued"), solid(s["sling_studs"], "blued")])
    if want("Receiver"):
        s = solids(["receiver", "bolt_stop", "magazine_box"])
        write("Receiver", [solid(s["receiver"], "blued"), solid(s["bolt_stop"], "blued"), solid(s["magazine_box"], "blued")])
    if want("Barrel"):
        s = solids(["front_sight"])
        b = L.barrel()
        write("Barrel", [lathed(b[0], "blued")] + [lathed(q, "bore") for q in b[1:]] + [solid(s["front_sight"], "blued")], pv("barrel"))
    for n, src, slot, part in (("BottomMetal", "bottom_metal", "blued", "bottom_metal"), ("Floorplate", "floorplate", "blued", "floorplate"), ("Follower", "follower", "bright", "follower"),
                               ("MagSpring", "magazine_spring", "bright", "magazine_spring"), ("Trigger", "trigger", "blued", "trigger"), ("Safety", "safety", "blued", "safety"),
                               ("CockingPiece", "cocking_piece", "bright", "cocking_piece"), ("Shroud", "shroud", "blued", "shroud")):
        if want(n):
            write(n, [solid(solids([src])[src], slot)], pv(part))
    if want("Bolt"):
        s = solids(["bolt", "extractor"])
        write("Bolt", [solid(s["bolt"], "bolt", "turn", B), solid(s["extractor"], "bright")], pv("bolt"))
    if want("ScopeMount"):
        s = solids(["scope_base", "scope_rings"])
        write("ScopeMount", [solid(s["scope_base"], "matte"), solid(s["scope_rings"], "matte")])
    if want("Scope"):
        s = solids(["scope_saddle"])
        outer, brass, ins = L.scope_tube()
        write("Scope", [lathed(q, "matte") for q in outer] + [solid(s["scope_saddle"], "matte"), lathed(brass, "brass"), lathed(ins, "inside")], pv("scope"))
    if want("ScopeMagRing"):
        s = solids(["mag_ring"])
        write("ScopeMagRing", [solid(s["mag_ring"], "matte")], pv("scope_mag_ring"))
    if want("ScopeTurretTop"):
        s = solids(["turret_top"])
        write("ScopeTurretTop", [solid(s["turret_top"], "matte")], pv("scope_turret_top"))
    if want("ScopeTurretSide"):
        s = solids(["turret_side"])
        write("ScopeTurretSide", [solid(s["turret_side"], "matte")], pv("scope_turret_side"))
    if want("ScopeLensRear"):
        write("ScopeLensRear", [lathed(L.lens(pv("scope_lens_rear")[0], 1.735, 6.5, R.SCOPE_Z, -1), "glass")], pv("scope_lens_rear"))
    if want("ScopeLensFront"):
        write("ScopeLensFront", [lathed(L.lens(pv("scope_lens_front")[0], 2.115, 9.0, R.SCOPE_Z, 1), "glass")], pv("scope_lens_front"))
    if want("Cartridge"):
        c, pr = L.cartridge_case(False)
        j, tip = L.bullet(5.40, False)
        write("Cartridge", [lathed(q, "brass_case") for q in c] + [lathed(pr, "primer"), lathed(j, "copper"), lathed(tip, "lead")])
    if want("CaseFired"):
        c, pr = L.cartridge_case(True)
        write("CaseFired", [lathed(q, "case_fired") for q in c] + [lathed(pr, "primer")])
    if want("Bullet"):
        j, tip = L.bullet(0.0, True)
        write("Bullet", [lathed(j, "copper"), lathed(tip, "lead")])
    print("total", sum(COUNT.values()))


main()
