"""Small triangle rasteriser in torch: raster(xy, z, tris, W, H) -> tri id (H,W; -1 empty), barycentrics (H,W,3). Used for uv baking and previews."""
import numpy as np, torch
from PIL import Image


def raster(xy, z, T, W, H, chunk=3_000_000):
    dev = xy.device; best = torch.full((W * H,), 1e30, device=dev); tid = torch.full((W * H,), -1, dtype=torch.long, device=dev); bc = torch.zeros(W * H, 2, device=dev)
    A, B, C = xy[T[:, 0]], xy[T[:, 1]], xy[T[:, 2]]; lo = torch.minimum(torch.minimum(A, B), C); hi = torch.maximum(torch.maximum(A, B), C)
    x0 = (lo - .5).ceil().long(); x1 = (hi - .5).floor().long(); x0 = x0.clamp(min=0); lim = torch.tensor([W - 1, H - 1], device=dev); x1 = torch.minimum(x1, lim)
    ext = (x1 - x0 + 1); ok = (ext > 0).all(1); size = ext.max(1).values
    den = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1]); ok &= den.abs() > 1e-12
    k0 = 0
    for k in (2, 4, 8, 16, 32, 64, 128, 256, 512, 4096):
        sel = torch.nonzero(ok & (size > k0) & (size <= k))[:, 0]; k0 = k
        if len(sel) == 0: continue
        oy, ox = torch.meshgrid(torch.arange(k, device=dev), torch.arange(k, device=dev), indexing="ij"); off = torch.stack([ox, oy], -1).reshape(-1, 2)
        for s in sel.split(max(1, chunk // (k * k))):
            p = x0[s][:, None] + off[None]; ins = (p <= x1[s][:, None]).all(-1); q = p.to(xy.dtype) + .5; c = C[s][:, None]; d = den[s][:, None]
            a = ((B[s, 1] - C[s, 1])[:, None] * (q[..., 0] - c[..., 0]) + (C[s, 0] - B[s, 0])[:, None] * (q[..., 1] - c[..., 1])) / d
            b = ((C[s, 1] - A[s, 1])[:, None] * (q[..., 0] - c[..., 0]) + (A[s, 0] - C[s, 0])[:, None] * (q[..., 1] - c[..., 1])) / d
            e = -1e-4; ins &= (a >= e) & (b >= e) & (a + b <= 1 - e); i, j = torch.nonzero(ins, as_tuple=True); a, b = a[i, j], b[i, j]; t = s[i]; pix = p[i, j, 1] * W + p[i, j, 0]
            zz = a * z[T[t, 0]] + b * z[T[t, 1]] + (1 - a - b) * z[T[t, 2]]
            best.scatter_reduce_(0, pix, zz, "amin"); w = zz <= best[pix]; tid[pix[w]] = t[w]; bc[pix[w]] = torch.stack([a[w], b[w]], 1)
    return tid.reshape(H, W), torch.cat([bc, 1 - bc.sum(1, keepdim=True)], 1).reshape(H, W, 3)


def interp(att, T, tid, bc):
    out = torch.zeros(*tid.shape, att.shape[1], device=att.device, dtype=att.dtype); m = tid >= 0; t = T[tid[m]]
    out[m] = (att[t] * bc[m][:, :, None]).sum(1); return out


def vnormals(P, T):
    fn = torch.linalg.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); N = torch.zeros_like(P)
    for i in range(3): N.index_add_(0, T[:, i], fn)
    return N / N.norm(dim=1, keepdim=True).clamp(min=1e-12)


def quads2tris(Q): Q = np.asarray(Q); return np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]])


def view(P, T, d, up, centre, width, size, N=None, C=None, wire=False, dev="cpu", ao=None):
    """orthographic clay picture as uint8 array"""
    t = lambda x: torch.as_tensor(np.asarray(x), device=dev, dtype=torch.float32); W, H = size; P = t(P); T = torch.as_tensor(np.asarray(T).astype(np.int64), device=dev)
    f = np.array(d, float); f /= np.linalg.norm(f); r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f); f, r, u = t(f), t(r), t(u); q = P - t(centre); s = W / width
    xy = torch.stack([(q @ r) * s + W / 2, H / 2 - (q @ u) * s], 1); tid, bc = raster(xy, q @ f, T, W, H); N = vnormals(P, T) if N is None else t(N)
    n = interp(N, T, tid, bc); n = n / n.norm(dim=-1, keepdim=True).clamp(min=1e-9); n = torch.where((n @ f)[..., None] > 0, -n, n)
    k = -f * .6 + u * .6 - r * .5; k = k / k.norm(); sh = .25 + .7 * (n @ k).clamp(min=0) + .12 * (n @ r).clamp(min=0) + .05 * (n @ u)
    col = interp(t(C), T, tid, bc) if C is not None else torch.full((H, W, 3), .8, device=dev); img = col * sh[..., None]
    if wire: img = torch.where((bc.min(-1).values < .06)[..., None], img * .45, img)
    img = torch.where((tid >= 0)[..., None], img.clamp(0, 1) ** (1 / 1.8), torch.full_like(img, .42)); return (img * 255).byte().cpu().numpy()


def sheet(ims, cols=2):
    rows = [np.concatenate(ims[i:i + cols] + [np.zeros_like(ims[0])] * (cols - len(ims[i:i + cols])), 1) for i in range(0, len(ims), cols)]; return np.concatenate(rows, 0)
