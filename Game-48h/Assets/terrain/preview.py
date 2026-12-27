"""Quick perspective pictures of the height field: ray march in torch, simple sun, haze, water mirror, trees as noise canopy.

    python Assets/terrain/preview.py [--fast] [--views Style01,Style03] [--trees 1] [--w 1672]
Writes _scratch/terrain/view_<name>.png; top.png is a shaded map."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from tg import *

ROOT = Path(__file__).resolve().parents[2]


class Scene:
    def __init__(self, d, far=True):
        j = json.loads((d / "world.json").read_text())
        self.j = j
        n, m = j["height_res"], j["mask_res"]
        self.st = j["height_step_cm"] / 100
        sc, of = j["height_scale_cm"], j["height_offset_cm"]
        dec = lambda a: (a.astype(np.float32) * sc + of) / 100
        self.h = T(dec(np.fromfile(d / "height.r16", np.uint16).reshape(n, n)))
        w = np.fromfile(d / "water.r16", np.uint16).reshape(m, m)
        self.w = T(np.where(w > 0, dec(w), -1e4))
        r8 = lambda f: np.fromfile(d / f, np.uint8).reshape(m, m)
        self.sur = torch.as_tensor(r8("surface.r8").astype(np.int64), device=DEV)
        self.can, self.un, self.tr = (T(r8(f) / 255.0) for f in ("canopy.r8", "under.r8", "trail.r8"))
        self.asp = T(r8("habitat_AspenSlope.r8") / 255.0)
        self.fars = []
        p = ROOT / "Assets/build/terrain/far_fields.npz"
        if far and p.exists():
            z = np.load(p)
            for k in ("peaks", "mid", "far"):
                self.fars.append((T(z[k]), *[float(v) for v in z[k + "_g"]], T(z[k + "_rgb"].astype(np.float32) / 255) if k + "_rgb" in z else None,
                                  T(z[k + "_forest"].astype(np.float32) / 255) if k + "_forest" in z else None))

    def height(self, x, y, trees):
        inside = (x.abs() < HALF) & (y.abs() < HALF)
        h = sample(self.h, -HALF, -HALF, self.st, x, y)
        top = torch.maximum(h, sample(self.w, -HALF, -HALF, 2.0, x, y, "nearest"))
        fo = sample(self.can, -HALF, -HALF, 2.0, x, y)
        for f, x0, y0, st, _, fr in reversed(self.fars):
            ok = (x > x0) & (x < x0 + st * (f.shape[1] - 1)) & (y > y0) & (y < y0 + st * (f.shape[0] - 1)) & ~inside
            hf = sample(f, x0, y0, st, x, y)
            top = torch.where(ok, hf, top)
            if fr is not None:
                fo = torch.where(ok, sample(fr, x0, y0, st, x, y), fo)
        if not self.fars:
            top = torch.where(inside, top, torch.full_like(top, -50))
        if trees:
            top = top + self.tree(x, y, fo)
        return top

    def tree(self, x, y, fo):
        """Cones on a jittered 5 m grid, only where the canopy mask allows."""
        c = 5.5
        ix, iy = torch.floor(x / c), torch.floor(y / c)
        best = torch.zeros_like(x)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                gx, gy = (ix + ox).to(torch.int64), (iy + oy).to(torch.int64)
                r = _h01(gx, gy, 1), _h01(gx, gy, 2), _h01(gx, gy, 3), _h01(gx, gy, 4)
                px, py = (gx + 0.15 + 0.7 * r[0]) * c, (gy + 0.15 + 0.7 * r[1]) * c
                H = 15 + 17 * r[2]
                d = torch.sqrt((x - px) ** 2 + (y - py) ** 2)
                best = torch.maximum(best, torch.where(r[3] < fo * 0.8, H * (1 - d / (0.16 * H)).clamp(min=0) ** 0.8, torch.zeros_like(d)))
        return best


def _h01(ix, iy, seed):
    from tg import _hash
    return _hash(ix, iy, seed).float() / 2147483647.0


PAL = T([[.21, .16, .10], [.16, .11, .075], [.25, .29, .10], [.42, .41, .38], [.38, .38, .38], [.16, .22, .07], [.45, .40, .30], [1, 1, 1], [.3, .2, .1], [0, 0, 0], [0, 0, 0], [1, 1, 1], [0, 0, 0], [0, 0, 0]])


@torch.no_grad()
def render(S, pos, pitch, yaw, fov, W=1672, sun=(35, 28), trees=False, near_clear=26.0, maxd=16000.0, haze=9000.0, mark=None):
    H = W * 9 // 16
    f = W / 2 / math.tan(math.radians(fov / 2))
    u, v = torch.meshgrid(torch.arange(W, device=DEV) - W / 2 + .5, torch.arange(H, device=DEV) - H / 2 + .5, indexing="xy")
    cp, sp_, cy, sy = math.cos(math.radians(pitch)), math.sin(math.radians(pitch)), math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    dx, dy, dz = torch.ones_like(u), u / f, -v / f
    dx, dz = dx * cp - dz * sp_, dx * sp_ + dz * cp
    dx, dy = dx * cy - dy * sy, dx * sy + dy * cy
    n = torch.sqrt(dx * dx + dy * dy + dz * dz)
    D = torch.stack([dx / n, dy / n, dz / n]).reshape(3, -1)
    N = D.shape[1]
    t = torch.full((N,), 0.3, device=DEV); hit = torch.zeros(N, dtype=torch.bool, device=DEV); prev = t.clone()
    live = torch.arange(N, device=DEV)
    for i in range(1500):
        x, y, z = (pos[k] + D[k][live] * t[live] for k in range(3))
        c = z - S.height(x, y, False)
        if trees:
            nt = t[live] > near_clear
            c = torch.where(nt, z - S.height(x, y, True), c)
        inn = c <= 0
        hit[live[inn]] = True
        a = live[~inn]
        prev[a] = t[a]
        t[a] = t[a] + torch.maximum((c[~inn] * (0.32 if not trees else 0.22)).clamp(max=60), 0.0016 * t[a] + 0.02)
        live = a[(t[a] < maxd) & ~((D[2][a] > 0) & (pos[2] + D[2][a] * t[a] > 1700))]
        if len(live) == 0:
            break
    lo, hi = prev, t.clone()
    for _ in range(9):
        m = (lo + hi) / 2
        x, y, z = (pos[k] + D[k] * m for k in range(3))
        up = z > S.height(x, y, trees) if trees else z > S.height(x, y, False)
        if trees:
            up = torch.where(m > near_clear, up, z > S.height(x, y, False))
        lo, hi = torch.where(up, m, lo), torch.where(up, hi, m)
    t = hi
    x, y, z = (pos[k] + D[k] * t for k in range(3))
    e = (0.0012 * t).clamp(min=0.35)
    use = trees
    hx = S.height(x + e, y, use) - S.height(x - e, y, use); hy = S.height(x, y + e, use) - S.height(x, y - e, use)
    nr = torch.stack([-hx, -hy, 2 * e]); nr = nr / torch.sqrt((nr ** 2).sum(0))
    sa, se = math.radians(sun[0]), math.radians(sun[1])
    L = (math.cos(se) * math.cos(sa), math.cos(se) * math.sin(sa), math.sin(se))
    dif = (nr[0] * L[0] + nr[1] * L[1] + nr[2] * L[2]).clamp(min=0)
    ii = ((x + HALF) / 2).round().long().clamp(0, S.sur.shape[1] - 1); jj = ((y + HALF) / 2).round().long().clamp(0, S.sur.shape[0] - 1)
    inside = (x.abs() < HALF) & (y.abs() < HALF)
    col = PAL[S.sur[jj, ii]].T
    ground = sample(S.h, -HALF, -HALF, S.st, x, y)
    wl = sample(S.w, -HALF, -HALF, 2.0, x, y, "nearest")
    fo = sample(S.can, -HALF, -HALF, 2.0, x, y)
    for fz, x0, y0, st, rgb, fr in reversed(S.fars):
        ok = (x > x0) & (x < x0 + st * (fz.shape[1] - 1)) & (y > y0) & (y < y0 + st * (fz.shape[0] - 1)) & ~inside
        if rgb is not None:
            col = torch.where(ok, torch.stack([sample(rgb[..., k], x0, y0, st, x, y) for k in range(3)]), col)
        if fr is not None:
            fo = torch.where(ok, sample(fr, x0, y0, st, x, y), fo)
    gz = S.height(x, y, False)
    if trees:
        istree = (z - gz > 1.0) & (t > near_clear)
        asp = sample(S.asp, -HALF, -HALF, 2.0, x, y) * (_h01((x / 5.5).floor().long(), (y / 5.5).floor().long(), 9) < 0.75)
        tc = lerp(T([.045, .075, .035])[:, None], T([.30, .33, .06])[:, None], asp * inside)
        col = torch.where(istree, tc, col)
    else:
        col = lerp(col, T([.05, .085, .04])[:, None], (fo * 0.9) * (t > 60))
    sky = lerp(T([.75, .82, .90])[:, None], T([.28, .47, .78])[:, None], D[2].clamp(min=0) ** 0.55)
    c = col * (dif * 2.2 * T([1, .93, .82])[:, None] + 0.38 * (0.6 + 0.4 * nr[2]) * T([.8, .95, 1.2])[:, None])
    iswater = inside & (wl > ground + 0.01) & (z < wl + 0.1)
    if iswater.any():
        k = iswater.nonzero()[:, 0]
        dep = (wl - ground)[k]
        R = D[:, k].clone(); R[2] = R[2].abs().clamp(min=1e-3)
        fr = 0.02 + 0.98 * (1 - R[2]) ** 5
        # mirror: short march
        tt = torch.full((len(k),), 1.0, device=DEV); refl = lerp(T([.75, .82, .90])[:, None], T([.28, .47, .78])[:, None], R[2] ** 0.55)
        alive = torch.ones(len(k), dtype=torch.bool, device=DEV)
        for i in range(90):
            hh = S.height(x[k] + R[0] * tt, y[k] + R[1] * tt, trees); zz = z[k] + R[2] * tt + 0.05
            g = alive & (zz < hh)
            refl = torch.where(g, lerp(T([.07, .10, .07])[:, None], T([.6, .68, .75])[:, None], (1 - torch.exp(-tt / haze * 1.3))), refl)
            alive &= ~g
            tt = tt + torch.maximum((zz - hh) * 0.5, 0.03 * tt + 0.3)
        under = lerp(col[:, k] * 1.0, T([.03, .07, .065])[:, None], 1 - torch.exp(-dep * 0.9))
        c[:, k] = lerp(under, refl, fr)
    a = 1 - torch.exp(-(t / haze) ** 1.15)
    c = lerp(c, T([.62, .72, .84])[:, None], a)
    c = torch.where(hit, c, sky)
    im = (c.clamp(0, 1) ** (1 / 2.2)).reshape(3, H, W).permute(1, 2, 0)
    return (im * 255).byte().cpu().numpy(), dict(t=t.reshape(H, W).cpu().numpy(), hit=hit.reshape(H, W).cpu().numpy())


def top(S, out, k=2, box=None):
    h = S.h if S.st == 2.0 else S.h[::2, ::2]
    gx, gy = grad(h, 2.0)
    nz = 1 / torch.sqrt(1 + gx * gx + gy * gy)
    sh = ((-gx * -0.45 + -gy * -0.5 + 0.74) * nz).clamp(0, 1.3)
    c = PAL[S.sur] * (1 - S.can[..., None] * 0.55) + T([.0, .10, .0]) * S.can[..., None] * 0.55
    dep = (S.w - h)
    c = torch.where((dep > 0)[..., None], lerp(T([.25, .5, .55]), T([.02, .1, .25]), (dep / 6).clamp(0, 1)[..., None]), c)
    im = ((c * sh[..., None] * 1.5).clamp(0, 1) ** (1 / 2.2) * 255).byte().cpu().numpy()
    im = np.flipud(im.transpose(1, 0, 2))             # +X up, +Y right
    I = Image.fromarray(im)
    if box:                                           # x0, x1, y0, y1 in metres
        x0, x1, y0, y1 = box
        I = I.crop((int((y0 + HALF) / 2), int((HALF - x1) / 2), int((y1 + HALF) / 2), int((HALF - x0) / 2)))
        z = max(1, 1400 // max(I.size)); I = I.resize((I.width * z, I.height * z), Image.LANCZOS)
    I.save(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true"); ap.add_argument("--views", default="all"); ap.add_argument("--trees", type=int, default=0)
    ap.add_argument("--w", type=int, default=1000); ap.add_argument("--at", default="", help="x,y,eye,pitch,yaw,fov instead of a stored view")
    ap.add_argument("--box", default=""); ap.add_argument("--clear", type=float, default=26)
    a = ap.parse_args()
    d = ROOT / ("_scratch/terrain/fast" if a.fast else "DinoHunter/Content/WorldData")
    S = Scene(d)
    o = ROOT / "_scratch/terrain"
    if a.views != "none":
        for v in S.j["views"]:
            if a.at and v["name"] != "Lake" or (not a.at and a.views != "all" and v["name"] not in a.views.split(",")):
                continue
            p, r, name, fov = [q / 100 for q in v["pos"]], v["rot"], v["name"], v["fov"]
            if a.at:
                x, y, e, pi, ya, fov = map(float, a.at.split(","))
                name = "at"; r = [pi, ya, 0]
                p = [x, y, float(S.height(T([x]), T([y]), False)[0]) + e]
            im, _ = render(S, p, r[0], r[1], fov, W=a.w, trees=bool(a.trees), near_clear=a.clear)
            Image.fromarray(im).save(o / f"view_{name}.png"); print(name, p, r, fov)
    top(S, o / "top.png", box=[float(q) for q in a.box.split(",")] if a.box else None)
