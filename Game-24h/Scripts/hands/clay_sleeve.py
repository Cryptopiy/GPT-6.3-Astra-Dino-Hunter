"""Guide pictures of the sleeve for Astra + projection data. python clay_sleeve.py outdir"""
import sys, os, numpy as np, torch
from PIL import Image
import rast, sleeve
W, H = 1672, 941; WID = 292.0
CAM = {"sl_back": ((0, 0, -1), (0, 1, 0), (-158, 0, 0)), "sl_palm": ((0, 0, 1), (0, -1, 0), (-158, 0, 0)), "sl_thumb": ((0, -1, 0), (0, 0, 1), (-158, 0, -4)), "sl_pinky": ((0, 1, 0), (0, 0, 1), (-158, 0, -4))}


def basis(v):
    d, up, c = CAM[v]; f = np.array(d, float); r = np.cross(f, up); u = np.cross(r, f); return f, r, u, np.array(c, float)


def main(out):
    dev = "cuda" if torch.cuda.is_available() else "cpu"; t = lambda x: torch.as_tensor(np.asarray(x), device=dev, dtype=torch.float32)
    cl = sleeve.Cloth(); m = sleeve.build(cl); np.savez("Work/hands/sleeve_mesh.npz", **m); P, N = t(m["P"]), t(m["N"]); T = torch.as_tensor(m["T"].astype(np.int64), device=dev); px = WID / W
    att = torch.stack([t(m[k]) for k in ("LAY", "A", "S", "B")] + [t(cl.perim(m["S"]))], 1)
    os.makedirs(out, exist_ok=True)
    for v in CAM:
        f, r, u, c = basis(v); f, r, u, c = t(f), t(r), t(u), t(c); q = P - c; xy = torch.stack([(q @ r) / px + W / 2, H / 2 - (q @ u) / px], 1); tid, bc = rast.raster(xy, q @ f, T, W, H); mask = tid >= 0
        n = rast.interp(N, T, tid, bc); n = n / n.norm(dim=-1, keepdim=True).clamp(min=1e-9); a = rast.interp(att, T, tid, bc); a[..., 0] = torch.where(mask, m0(att[:, 0], T, tid), -1.); a = torch.where(mask[..., None], a, torch.zeros_like(a))
        h, st, sm = sleeve.relief(a[..., 0], a[..., 1], a[..., 2], a[..., 3], a[..., 4]); h = h * mask; gx = torch.zeros_like(h); gy = gx.clone(); gx[:, 1:-1] = (h[:, 2:] - h[:, :-2]) / (2 * px); gy[1:-1] = -(h[2:] - h[:-2]) / (2 * px)
        g = gx.clamp(-1.5, 1.5)[..., None] * r + gy.clamp(-1.5, 1.5)[..., None] * u; nn = n - (g - (g * n).sum(-1, keepdim=True) * n); nn = nn / nn.norm(dim=-1, keepdim=True).clamp(min=1e-9)
        k = -f * .62 + u * .55 - r * .45; k = k / k.norm(); sh = .30 + .66 * (nn @ k).clamp(min=0) + .1 * (nn @ r).clamp(min=0)
        z = torch.where(mask, rast.interp((q @ f)[:, None], T, tid, bc)[..., 0], torch.full_like(h, 80.))
        for s in (5, 11, 25):                                                   # cheap screen space occlusion
            zb = torch.nn.functional.avg_pool2d(z[None, None], 2 * s + 1, 1, s, count_include_pad=False)[0, 0]; sh = sh * (1 - ((z - zb) / (s * px * 1.2)).clamp(0, 1) * .35)
        col = sh[..., None] * t([.72, .74, .62]); col = torch.where(st[..., None] > .15, sh[..., None] * t([1.1, .8, .45]), col); col = torch.where((a[..., 0:1] == 4) & mask[..., None], sh[..., None] * t([.75, .75, .8]), col)
        img = torch.where(mask[..., None], col.clamp(0, 1) ** .5, torch.full_like(col, .47)); Image.fromarray((img * 255).byte().cpu().numpy()).save(f"{out}/{v}_clay.png")
        Nc = torch.stack([n @ r, n @ u, -(n @ f)], -1); np.savez(f"{out}/{v}.npz", z=z.cpu().numpy().astype(np.float32), N=Nc.cpu().numpy().astype(np.float32), mask=mask.cpu().numpy(), px=px)


def m0(l, T, tid): return l[T[tid.clamp(min=0), 0]]


if __name__ == "__main__": main(sys.argv[1])
