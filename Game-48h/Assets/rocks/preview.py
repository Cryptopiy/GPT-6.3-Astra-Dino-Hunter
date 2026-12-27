"""Fast look at .dmesh files without Unreal: point splatting with a depth buffer. python Assets/rocks/preview.py out.jpg a.dmesh [b.dmesh ...] [--yaw 30] [--pitch 12] [--w 900]"""
import argparse
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from lib import DEV, dmesh

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("files", nargs="+")
ap.add_argument("--yaw", type=float, default=0); ap.add_argument("--pitch", type=float, default=8); ap.add_argument("--w", type=int, default=900)
ap.add_argument("--cols", type=int, default=2); ap.add_argument("--aspect", type=float, default=0.5625); ap.add_argument("--zoom", type=float, default=1); ap.add_argument("--at", type=float, nargs=3)
a = ap.parse_args()
ims = []
for f in a.files:
    h, d = dmesh.load(f)
    P = torch.as_tensor(d["pos"], device=DEV); N = torch.as_tensor(d["nrm"], device=DEV); C = torch.as_tensor(d["col"], device=DEV).float() / 255
    tri = torch.as_tensor(d["tri"].astype(np.int64), device=DEV); m = torch.as_tensor(d["mat"].astype(np.int64), device=DEV)
    y, p = np.radians(a.yaw), np.radians(a.pitch)
    fwd = torch.tensor([-np.sin(y) * np.cos(p), -np.cos(y) * np.cos(p), -np.sin(p)], dtype=torch.float32, device=DEV)   # camera looks along fwd; yaw 0: from +Y
    right = torch.linalg.cross(torch.tensor([0, 0, 1.0], device=DEV), fwd); right /= right.norm(); up = torch.linalg.cross(fwd, right)
    X, Y, Z = P @ right, P @ up, P @ fwd
    W, H = a.w, int(a.w * a.aspect); SS = 2; w, hh = W * SS, H * SS
    sc = max(float(X.max() - X.min()) / w, float(Y.max() - Y.min()) / hh) * 1.06 / a.zoom
    cx, cy = (X.max() + X.min()) / 2, (Y.max() + Y.min()) / 2
    if a.at:
        t = torch.tensor(a.at, device=DEV); cx, cy = t @ right, t @ up
    ar = torch.linalg.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]]).norm(dim=-1) / 2 / sc ** 2
    n = (ar * 3).long().clamp(1, 4000)
    depth = torch.full((w * hh,), 1e9, device=DEV); img = torch.full((w * hh, 3), 0.22, device=DEV)
    fi = torch.repeat_interleave(torch.arange(len(tri), device=DEV), n)
    slot = [s for s in h["slots"]]
    pal = {"moss": None, "snow": (0.8, 0.83, 0.87)}
    L = torch.tensor([0.35, 0.45, 0.82], device=DEV); L /= L.norm()
    for part in fi.split(1500000):
        u = torch.rand(len(part), 2, device=DEV); s = u[:, 0].sqrt()
        b = torch.stack([1 - s, s * (1 - u[:, 1]), s * u[:, 1]], -1)
        mix = lambda v: (v[tri[part]] * b[..., None]).sum(1)
        q, nn, c = mix(P), mix(N), mix(C)
        px = ((q @ right - cx) / sc + w / 2).long(); py = (hh / 2 - (q @ up - cy) / sc).long(); z = q @ fwd
        ok = (px >= 0) & (px < w) & (py >= 0) & (py < hh)
        idx = (py * w + px)[ok]; z = z[ok]; nn = nn[ok]; c = c[ok]; mm = m[part][ok]
        depth.scatter_reduce_(0, idx, z, "amin")
        win = z <= depth[idx] + sc * 1.5
        idx, nn, c, mm = idx[win], nn[win], c[win], mm[win]
        nn = nn / nn.norm(dim=-1, keepdim=True).clamp_min(1e-6)
        shade = (0.45 + 0.35 * nn[:, 2:3]) + 0.75 * (nn @ L).clamp_min(0)[:, None]
        lay = c[:, 2:3]
        wood = "wood" in slot
        v3 = lambda *x: torch.tensor(x, device=DEV)
        if wood:
            alb = torch.where(lay < 0.5, v3(.13, .10, .08) * (1 - lay * 2) + v3(.36, .33, .30) * lay * 2, v3(.36, .33, .30) * (2 - lay * 2) + v3(.24, .08, .035) * (lay * 2 - 1))
        else:
            alb = v3(.24, .25, .26).expand(len(c), 3)
        alb = alb * (0.25 + 0.75 * c[:, 1:2]); k = ((c[:, 0:1] - 0.4) * 6).clamp(0, 1); alb = alb * (1 - k) + v3(.12, .16, .02) * k
        alb = alb * (1 - c[:, 3:4] * 0.7)
        for si, name in enumerate(slot):
            r = mm == si
            if name == "moss":
                hh_ = c[:, 0:1]; alb = torch.where(r[:, None], (v3(.03, .04, .006) * (1 - hh_) + v3(.36, .42, .05) * hh_) * (0.4 + 0.6 * c[:, 1:2]), alb)
            if name == "snow":
                alb = torch.where(r[:, None], v3(.8, .83, .87), alb)
        img[idx] = alb * shade
    im = img.reshape(hh, w, 3).permute(2, 0, 1)[None]
    im = torch.nn.functional.avg_pool2d(im, SS)[0].permute(1, 2, 0).clamp(0, 1) ** (1 / 2.2)
    ims.append((im.cpu().numpy() * 255).astype(np.uint8))
c = min(a.cols, len(ims))
rows = [np.concatenate(ims[i:i + c] + [np.zeros_like(ims[0])] * (c - len(ims[i:i + c])), 1) for i in range(0, len(ims), c)]
Image.fromarray(np.concatenate(rows, 0)).save(a.out, quality=92)
