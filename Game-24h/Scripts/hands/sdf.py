"""Signed distance field of the gloved right hand (mm, see rig.py). Every primitive hangs on a bone,
so the same field can be evaluated in any pose (used for the corrective shapes)."""
import numpy as np, torch
import rig

DEV = "cuda" if torch.cuda.is_available() else "cpu"


def smin(a, b, k):
    h = torch.clamp(k - (a - b).abs(), min=0) / k
    return torch.minimum(a, b) - h * h * h * k / 6


def smax(a, b, k): return -smin(-a, -b, k)


def cone(p, a, b, r1, r2, sy=1.0, sz=1.0):
    """round cone a->b; sy, sz stretch the section"""
    s = p.new_tensor([1, sy, sz]); p = p / s; a = p.new_tensor(a) / s; b = p.new_tensor(b) / s
    ba = b - a; l2 = ba @ ba; rr = r1 - r2; a2 = l2 - rr * rr; il2 = 1 / l2
    pa = p - a; y = pa @ ba; z = y - l2
    x2 = ((pa * l2 - y[..., None] * ba) ** 2).sum(-1); y2 = y * y * l2; z2 = z * z * l2
    k = np.sign(rr) * rr * rr * x2
    c1 = torch.sign(z) * a2 * z2 > k; c2 = torch.sign(y) * a2 * y2 < k
    d = ((x2 * a2 * il2).sqrt() + y * rr) * il2 - r1
    d = torch.where(c2, (x2 + y2).sqrt() * il2 - r1, d)
    return torch.where(c1, (x2 + z2).sqrt() * il2 - r2, d) * min(sy, sz, 1.0)


def ell(p, c, r, R=None):
    q = p - p.new_tensor(c)
    if R is not None: q = q @ p.new_tensor(np.asarray(R))
    r = p.new_tensor(r)
    k0 = (q / r).norm(dim=-1); k1 = (q / (r * r)).norm(dim=-1).clamp(min=1e-6)
    return k0 * (k0 - 1) / k1


def prof(s, xs, ys):
    """smooth monotone-ish interpolation of a radius profile"""
    xs = s.new_tensor(xs); ys = s.new_tensor(ys); s = s.clamp(xs[0], xs[-1])
    i = torch.searchsorted(xs, s.contiguous()).clamp(1, len(xs) - 1); x0, x1 = xs[i - 1], xs[i]
    t = (s - x0) / (x1 - x0); t = t * t * (3 - 2 * t)
    return ys[i - 1] * (1 - t) + ys[i] * t


# section of a finger along its length:      base  mid   PIP   mid   DIP   end
W_ = (1.00, .955, .985, .945, .985, 1.02)
UP = (1.00, .90, .97, .87, .92, .81)
DN = (1.02, 1.05, .90, 1.02, .90, 1.0)


def finger(q, f, thumb=False):
    """q: point sets in the frames of the three bones (first None for the thumb)"""
    L, r = f["L"], f["r"]
    L0 = 0.0 if thumb else L[0]
    cap = r[3] * 1.3; end = L0 + L[1] + L[2]
    xs = (0.0, L0 * .5, L0, L0 + L[1] * .5, L0 + L[1], end - cap)
    rr = (r[0], (r[0] + r[1]) / 2, r[1], (r[1] + r[2]) / 2, r[2], r[3])
    if thumb:
        xs, rr = xs[2:], rr[2:]
        wd = [a * b for a, b in zip(rr, (1.0, .97, 1.05, 1.12))]; up = [a * b for a, b in zip(rr, (.99, .90, .93, .78))]; dn = [a * b for a, b in zip(rr, (1.0, 1.02, .94, 1.02))]
    else:
        wd = [a * b for a, b in zip(rr, W_)]; up = [a * b for a, b in zip(rr, UP)]; dn = [a * b for a, b in zip(rr, DN)]
    d = None; s0 = 0.0
    for i, p in enumerate(q):
        if p is None: continue
        l = L[i]; last = i == 2
        x = p[..., 0]; xc = x.clamp(0, l - (cap if last else 0)); s = s0 + xc; ex = x - xc
        w = prof(s, xs, wd); hu = prof(s, xs, up); hd = prof(s, xs, dn)
        y, z = p[..., 1], p[..., 2]
        h = hd + (hu - hd) * torch.sigmoid(z * .9)
        rho = (y * y + z * z).sqrt().clamp(min=1e-4)
        rad = 1 / ((y / rho / w).abs() ** 2.15 + (z / rho / h).abs() ** 2.15) ** (1 / 2.15)
        if last:
            n = 2.35; m = (ex * ex + rho * rho).sqrt()
            F = ((ex.clamp(min=0) / cap) ** n + (rho / rad) ** n) ** (1 / n)
            di = torch.where(ex > 0, m - m / F.clamp(min=1e-3), (ex * ex + rho * rho).sqrt() - rad)
        else:
            di = (ex * ex + rho * rho).sqrt() - rad
        d = di if d is None else smin(d, di, .8)
        s0 += l
    return d


def hand(p, pose=None, parts=False):
    """p (...,3) torch float; pose = (R, H) numpy arrays from rig.fk (default: rest)"""
    R, H = pose if pose is not None else (rig.R0, rig.H0)
    R = p.new_tensor(R); H = p.new_tensor(H)
    B = lambda n: (p - H[rig.IDX[n]]) @ R[rig.IDX[n]]
    h = B("hand")
    # wrist and the short gauntlet that goes into the sleeve
    wr = cone(h, (-75, 0, -3), (-4, 0, -2), 26.5, 23.0, 1.22, 0.98)
    # back of the hand: metacarpals
    pal = None
    for n, f in rig.FINGERS.items():
        q = B(n + "_meta"); L = float(rig.LEN[rig.IDX[n + "_meta"]]); r = f["r"][0]
        c = cone(q, (2, 0, -5), (L - 2, 0, -3.0), 11.5, r + .6, 1.0, 1.0)
        pal = c if pal is None else smin(pal, c, 13)
    slab = ell(h, (56, -3, -10), (52, 41, 15.5)); pal = smin(pal, slab, 14)
    hyp = ell(h, (36, -27, -15), (40, 14.5, 14.5), rig.rot((0, 0, 1), -9)); pal = smin(pal, hyp, 15)
    pad = cone(h, (84, 24, -9), (74, -31, -11), 10.5, 9.5); pal = smin(pal, pad, 10)                # pads under the finger roots
    pal = smin(pal, wr, 22)
    for n, f in rig.FINGERS.items():                                                              # knuckles on the back
        q = B(n + "_01"); pal = smin(pal, ell(q, (-1, 0, 2.6), (14, f["r"][0] * .84, f["r"][0] * .86)), 8)
    t1 = B("thumb_01"); T = rig.THUMB
    th = cone(t1, (-4, 0, -2), (T["L"][0], 0, 0), 14.0, T["r"][1], 1.0, 1.0)
    th = smin(th, ell(t1, (20, -3, -9), (29, 15.5, 15)), 9)                                       # thenar
    th = smin(th, ell(t1, (T["L"][0], 0, .6), (14, T["r"][1] * .95, T["r"][1] * .96)), 7)
    pal = smin(pal, th, 15)
    # web between the thumb and the index finger
    a = R[rig.IDX["thumb_01"]] @ p.new_tensor([33., -5, -2]) + H[rig.IDX["thumb_01"]]
    b = R[rig.IDX["index_meta"]] @ p.new_tensor([62., 3, -8]) + H[rig.IDX["index_meta"]]
    pal = smin(pal, cone(p, a.tolist(), b.tolist(), 7.5, 8.0), 16)
    # webs between the fingers (they lift with both fingers)
    W = lambda n, x: (R[rig.IDX[n + "_01"]] @ p.new_tensor(x) + H[rig.IDX[n + "_01"]]).tolist()
    for a_, b_ in (("index", "middle"), ("middle", "ring"), ("ring", "pinky")):
        k = 13.0 if b_ != "pinky" else 11.5
        pal = smin(pal, cone(p, W(a_, [k, 0, -3.]), W(b_, [k + (0 if b_ != "pinky" else 2), 0, -3.]), 6.6, 6.6), 7)
    fs = {}
    for n, f in rig.FINGERS.items(): fs[n] = finger([B(f"{n}_0{i}") for i in (1, 2, 3)], f)
    fs["thumb"] = finger([None, B("thumb_02"), B("thumb_03")], T, True)
    if parts: return pal, fs
    d = pal
    d = smin(d, fs["thumb"], 5)
    fi = None
    for n in rig.FINGERS: fi = fs[n] if fi is None else smin(fi, fs[n], 1.2)
    return smin(d, fi, 6.5)


LO, HI, VOX = (-90., -80., -80.), (225., 105., 45.), 0.5
_G = None


def grid():
    """the rest field sampled on a 0.5 mm grid (cached in Work/hands)"""
    global _G
    if _G is None:
        import hashlib, os, pathlib
        here = pathlib.Path(__file__).parent
        key = hashlib.md5((here / "rig.py").read_bytes() + (here / "sdf.py").read_bytes()).hexdigest()[:10]; f = here.parent.parent / "Work/hands" / f"sdf_{key}.npy"
        if not f.exists():
            ax = [torch.arange(LO[k], HI[k] + 1e-3, VOX, device=DEV) for k in range(3)]; out = []
            with torch.no_grad():
                for z in ax[2].split(8):
                    g = torch.stack(torch.meshgrid(z, ax[1], ax[0], indexing="ij"), -1).flip(-1); out.append(hand(g.reshape(-1, 3)).reshape(g.shape[:3]).cpu())
            for o in f.parent.glob("sdf_*.npy"): o.unlink()
            np.save(f, torch.cat(out).numpy().astype(np.float32))
        _G = torch.tensor(np.load(f), device=DEV)[None, None]
    return _G


def fast(p):
    g = grid(); lo = p.new_tensor(LO); hi = lo + (p.new_tensor(list(g.shape[2:])).flip(0) - 1) * VOX
    q = torch.minimum(torch.maximum(p, lo), hi); u = (q - lo) / (hi - lo) * 2 - 1
    d = torch.nn.functional.grid_sample(g, u.reshape(1, 1, 1, -1, 3), align_corners=True, mode="bilinear").reshape(p.shape[:-1])
    return d + (p - q).norm(dim=-1)


def grad(fn, p, e=0.05):
    o = torch.eye(3, device=p.device, dtype=p.dtype) * e
    g = torch.stack([fn(p + o[i]) - fn(p - o[i]) for i in range(3)], -1)
    return g / g.norm(dim=-1, keepdim=True).clamp(min=1e-9)


def trace(fn, eye_dir, up, centre, w_mm, size, dist=300, steps=90):
    """orthographic sphere tracing; returns shaded grey image"""
    W, Hh = size
    f = np.asarray(eye_dir, float); f /= np.linalg.norm(f)           # towards the scene
    r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f)
    xs = (torch.arange(W, device=DEV) + .5) / W * w_mm - w_mm / 2; ys = -((torch.arange(Hh, device=DEV) + .5) / Hh * w_mm * Hh / W - w_mm * Hh / W / 2)
    Y, X = torch.meshgrid(ys, xs, indexing="ij")
    T = lambda v: torch.tensor(np.asarray(v, float), device=DEV, dtype=torch.float32)
    o = T(centre) - T(f) * dist + X[..., None] * T(r) + Y[..., None] * T(u); o = o.reshape(-1, 3)
    t = torch.zeros(len(o), device=DEV)
    for _ in range(steps): t = t + (fn(o + t[:, None] * T(f)) * .85).clamp(max=60)
    p = o + t[:, None] * T(f); hit = (fn(p).abs() < .3) & (t < 2 * dist)
    n = grad(fn, p)
    ao = torch.ones(len(o), device=DEV)
    for s in (2., 5., 10., 18.): ao = ao - .22 * (1 - (fn(p + n * s) / s).clamp(0, 1))
    key = T(-f * .55 + u * .6 - r * .55); key = key / key.norm()
    sh = (.30 + .65 * (n @ key).clamp(min=0) + .12 * (n @ T(r)).clamp(min=0)) * ao.clamp(.15, 1)
    img = torch.where(hit, sh, torch.full_like(sh, .5)).clamp(0, 1) ** (1 / 1.6)
    return (img.reshape(Hh, W) * 255).byte().cpu().numpy()


VIEWS = {"back": ((0, 0, -1), (0, 1, 0)), "palm": ((0, 0, 1), (0, -1, 0)), "thumb": ((0, -1, 0), (0, 0, 1)), "pinky": ((0, 1, 0), (0, 0, 1)),
         "front34": ((-.6, -.5, -.6), (0, 0, 1)), "tips": ((-1, 0, 0), (0, 0, 1))}
if __name__ == "__main__":
    import sys
    from PIL import Image
    vs = sys.argv[2].split(",") if len(sys.argv) > 2 else ("back", "palm", "thumb", "front34")
    ims = [trace(fast, *VIEWS[v], (62, 6, -8), 270, (840, 580), steps=60) for v in vs]
    if len(ims) % 2: ims.append(ims[-1] * 0)
    Image.fromarray(np.concatenate([np.concatenate(ims[i:i + 2], 1) for i in range(0, len(ims), 2)], 0)).save(sys.argv[1])
