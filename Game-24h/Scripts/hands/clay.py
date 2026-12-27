"""Orthographic guide pictures of the glove for Astra + the exact camera data for projecting the answers back.
python clay.py outdir view[,view]   ->  <view>_clay.png, <view>.npz (hit points, normals, mask)"""
import sys, os, json, numpy as np, torch
from PIL import Image
import rig, sdf, seams

W, H = 1672, 941
# name: (view direction, up, centre mm, width mm, bones to show or None)
CAM = {"back": ((0, 0, -1), (0, 1, 0), (72, 9, 0), 292, None), "palm": ((0, 0, 1), (0, -1, 0), (72, 9, 0), 292, None),
       "thumb": ((0, -1, 0), (0, 0, 1), (72, 0, -12), 292, None), "pinky": ((0, 1, 0), (0, 0, 1), (72, 0, -12), 292, None)}


def basis(v):
    d, up, c, w, _ = CAM[v]; f = np.array(d, float); f /= np.linalg.norm(f); r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f)
    return f, r, u, np.array(c, float), w


def trace(v, fn=sdf.fast, steps=70):
    f, r, u, c, w = basis(v); T = seams.T; px = w / W
    xs = (torch.arange(W, device=sdf.DEV) + .5 - W / 2) * px; ys = -(torch.arange(H, device=sdf.DEV) + .5 - H / 2) * px
    Y, X = torch.meshgrid(ys, xs, indexing="ij")
    o = (T(c) - T(f) * 200 + X[..., None] * T(r) + Y[..., None] * T(u)).reshape(-1, 3); t = torch.zeros(len(o), device=o.device); live = torch.arange(len(o), device=o.device)
    for i in range(steps):
        d = fn(o[live] + t[live, None] * T(f)); t[live] += d.clamp(max=60) * .85
        if i % 6 == 5: live = live[(d.abs() > .01) & (t[live] < 400)]
        if len(live) == 0: break
    p = o + t[:, None] * T(f); hit = t < 390; hit[hit.clone()] = fn(p[hit]).abs() < .2
    return p, hit, px, (T(f), T(r), T(u))


def shade(P, hit, f, r, u, px, W, H, field):
    """clay picture with the seams engraved; arrays are flat W*H"""
    ph = P[hit]; f_, r_, u_ = f[hit], r[hit], u[hit]; n = sdf.grad(field, ph); h, st, gr = seams.relief(ph)
    ao = torch.ones(len(ph), device=ph.device)
    for s in (1.5, 4., 9., 18.): ao -= .20 * (1 - (field(ph + n * s) / s).clamp(0, 1))
    full = torch.zeros(W * H, device=ph.device); full[hit] = h; h2 = full.reshape(H, W)
    gx = torch.zeros_like(h2); gy = gx.clone(); gx[:, 1:-1] = (h2[:, 2:] - h2[:, :-2]) / (2 * px); gy[1:-1] = -(h2[2:] - h2[:-2]) / (2 * px)
    g = gx.reshape(-1)[hit].clamp(-2, 2)[:, None] * r_ + gy.reshape(-1)[hit].clamp(-2, 2)[:, None] * u_
    nn = n - (g - (g * n).sum(1, keepdim=True) * n); nn = nn / nn.norm(dim=1, keepdim=True)
    key = -f_ * .62 + u_ * .55 - r_ * .45; key = key / key.norm(dim=1, keepdim=True)
    sh = (.34 + .62 * (nn * key).sum(1).clamp(min=0) + .1 * (nn * r_).sum(1).clamp(min=0)) * ao.clamp(.2, 1)
    col = sh[:, None] * T3((.80, .74, .68)); col = torch.where(st[:, None] > .15, col * T3((1.25, .95, .6)), col)
    img = torch.full((W * H, 3), .22, device=ph.device); img[hit] = col.clamp(0, 1); img = (img ** (1 / 2.0)).clamp(0, 1)
    N = torch.zeros(W * H, 3, device=ph.device); N[hit] = torch.stack([(n * r_).sum(1), (n * u_).sum(1), -(n * f_).sum(1)], 1)
    return img, N, full


def store(v, out, img, N, P, hit, full, px):
    os.makedirs(out, exist_ok=True); c = lambda x, *s: x.reshape(H, W, *s).cpu().numpy()
    Image.fromarray((c(img, 3) * 255).astype(np.uint8)).save(f"{out}/{v}_clay.png")
    np.savez(f"{out}/{v}.npz", P=c(P, 3).astype(np.float32), N=c(N, 3).astype(np.float32), mask=c(hit), h=c(full).astype(np.float32), px=px)


def render(v, out):
    p, hit, px, (f, r, u) = trace(v); e = lambda a: a.expand(len(p), 3)
    img, N, full = shade(p, hit, e(f), e(r), e(u), px, W, H, sdf.fast); store(v, out, img, N, p * hit[:, None], hit, full, px)


FPX = 292 / W; FROW = H // 5
def finger_cells():
    """[(finger, side, (x0,y0,w,h), f, r, u, centre)] for the sheet of single fingers"""
    L = []
    for i, n in enumerate(["thumb", "index", "middle", "ring", "pinky"]):
        b = rig.IDX[n + "_02"]; R = rig.R0[b]
        c = rig.H0[b] + R @ np.array([10., 0, 0] if n == "thumb" else [6., 0, 0])
        for k, side in enumerate((1, -1)):
            f = -side * R[:, 1]; u = R[:, 2]; r = np.cross(f, u); L.append((n, side, (k * (W // 2), i * FROW, W // 2, FROW), f, r, u, c))
    return L


def finger_field(n):
    b = rig.IDX[n + ("_02" if n == "thumb" else "_01")]; R, Hh = seams.T(rig.R0[b]), seams.T(rig.H0[b]); cut = -14.0 if n == "thumb" else 10.0
    def fn(p):
        fs = one_finger(p, n); return torch.maximum(fs, cut - (p - Hh) @ R[:, 0])
    return fn


def one_finger(p, n):
    f = rig.THUMB if n == "thumb" else rig.FINGERS[n]; B = lambda m: (p - seams.T(rig.H0[rig.IDX[m]])) @ seams.T(rig.R0[rig.IDX[m]])
    d = sdf.finger([None if n == "thumb" else B(n + "_01"), B(n + "_02"), B(n + "_03")], f, n == "thumb")
    if n == "thumb": d = sdf.smin(d, sdf.cone(B("thumb_01"), (20, 0, -1), (f["L"][0], 0, 0), 15.0, f["r"][1]), 5)
    return d


def render_fingers(out):
    dev = sdf.DEV; P = torch.zeros(W * H, 3, device=dev); hit = torch.zeros(W * H, dtype=torch.bool, device=dev); F = P.clone(); Rr = P.clone(); U = P.clone(); img = torch.full((W * H, 3), .22 ** .5, device=dev); N = P.clone(); full = torch.zeros(W * H, device=dev)
    for n, side, (x0, y0, w, h), f, r, u, c in finger_cells():
        ys, xs = torch.meshgrid(torch.arange(y0 + 2, y0 + h - 2, device=dev), torch.arange(x0, x0 + w, device=dev), indexing="ij"); idx = (ys * W + xs).reshape(-1)
        a = (xs.reshape(-1) + .5 - x0 - w / 2) * FPX; b = -(ys.reshape(-1) + .5 - y0 - h / 2) * FPX; f, r, u, c = map(seams.T, (f, r, u, c))
        o = c - f * 60 + a[:, None] * r + b[:, None] * u; t = torch.zeros(len(o), device=dev); fn = finger_field(n)
        for _ in range(60): t += fn(o + t[:, None] * f).clamp(max=60) * .8
        p = o + t[:, None] * f; ok = (fn(p).abs() < .2) & (t < 140); k = idx[ok]; P[k] = p[ok]; F[k] = f; Rr[k] = r; U[k] = u; hit2 = torch.zeros_like(hit); hit2[k] = True
        i2, n2, h2 = shade(P, hit2, F, Rr, U, FPX, W, H, fn); img[hit2] = i2[hit2]; N[hit2] = n2[hit2]; full[hit2] = h2[hit2]; hit |= hit2
    store("fingers", out, img, N, P, hit, full, FPX)


def T3(x): return torch.tensor(x, dtype=torch.float32, device=sdf.DEV)


if __name__ == "__main__":
    with torch.no_grad():
        for v in (sys.argv[2].split(",") if len(sys.argv) > 2 else CAM): (render_fingers(sys.argv[1]) if v == "fingers" else render(v, sys.argv[1])); print(v, flush=True)
