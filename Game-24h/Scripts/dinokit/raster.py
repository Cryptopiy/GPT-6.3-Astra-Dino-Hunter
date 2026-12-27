"""Triangle rasteriser in torch (CUDA). Orthographic or perspective vertices are given already in pixels.

    tid, bary, depth = raster(xyz_px, T, W, H)      xyz_px (n,3): x right, y down in pixels, z = distance (smaller = closer)
tid (H,W) int64, -1 = nothing; bary (H,W,3) float32. Works for UV space too (z = 0).
Triangles may have any size, small ones are fastest. Pixel centres are at +0.5.
"""
import torch

import os as _os
DEV = "cuda" if torch.cuda.is_available() and not _os.environ.get("DINO_CPU") else "cpu"
# Bound the allocator (including cached scratch blocks) on the shared card.
# Tiling changes the batch size only. Integer depth and triangle ID keep
# visibility deterministic across batches.
if DEV=="cuda":
    total=torch.cuda.get_device_properties(0).total_memory
    torch.cuda.set_per_process_memory_fraction(min(.62,6.1*2**30/total),0)
BIG = 1 << 62


def raster(P, T, W, H, chunk=1_600_000, need_bary=True, cull=None):
    P = torch.as_tensor(P, dtype=torch.float32, device=DEV)
    T = torch.as_tensor(T, dtype=torch.int64, device=DEV)
    m = len(T)
    buf = torch.full((W * H,), BIG, dtype=torch.int64, device=DEV)
    z = P[:, 2]
    zlo, zhi = z.min(), z.max()
    zs = (2 ** 30) / torch.clamp(zhi - zlo, min=1e-9)
    step = 875_000
    for s in range(0, m, step):
        t = T[s:s + step]
        a, b, c = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]
        area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        x0 = torch.ceil(torch.minimum(torch.minimum(a[:, 0], b[:, 0]), c[:, 0]) - 0.5).clamp(0, W)
        x1 = torch.floor(torch.maximum(torch.maximum(a[:, 0], b[:, 0]), c[:, 0]) - 0.5).clamp(-1, W - 1)
        y0 = torch.ceil(torch.minimum(torch.minimum(a[:, 1], b[:, 1]), c[:, 1]) - 0.5).clamp(0, H)
        y1 = torch.floor(torch.maximum(torch.maximum(a[:, 1], b[:, 1]), c[:, 1]) - 0.5).clamp(-1, H - 1)
        w, h = (x1 - x0 + 1), (y1 - y0 + 1)
        ok = (w > 0) & (h > 0) & (area.abs() > 1e-12)
        if cull is not None:
            ok &= (area > 0) if cull > 0 else (area < 0)
        big = torch.maximum(w, h)
        lo = 0
        for k in (1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192):
            sel = torch.nonzero(ok & (big > lo) & (big <= k)).squeeze(1)
            lo = k
            if not len(sel):
                continue
            gy, gx = torch.meshgrid(torch.arange(k, device=DEV), torch.arange(k, device=DEV), indexing="ij")
            gx, gy = gx.reshape(-1).float(), gy.reshape(-1).float()
            per = max(1, chunk // (k * k))
            for q in range(0, len(sel), per):
                i = sel[q:q + per]
                px = x0[i, None] + gx[None]; py = y0[i, None] + gy[None]
                ins = (px <= x1[i, None]) & (py <= y1[i, None])
                A, B, C, ar = a[i], b[i], c[i], area[i, None]
                cx, cy = px + 0.5, py + 0.5
                wa = ((B[:, 0, None] - cx) * (C[:, 1, None] - cy) - (B[:, 1, None] - cy) * (C[:, 0, None] - cx)) / ar
                wb = ((C[:, 0, None] - cx) * (A[:, 1, None] - cy) - (C[:, 1, None] - cy) * (A[:, 0, None] - cx)) / ar
                wc = 1 - wa - wb
                e = -1e-5
                ins &= (wa >= e) & (wb >= e) & (wc >= e)
                d = wa * A[:, 2, None] + wb * B[:, 2, None] + wc * C[:, 2, None]
                j = torch.nonzero(ins.reshape(-1)).squeeze(1)
                if not len(j):
                    continue
                # Integer index stays exact even on large atlases.
                pix = py.reshape(-1)[j].long() * W + px.reshape(-1)[j].long()
                dz = ((d.reshape(-1)[j] - zlo) * zs).clamp(0, 2 ** 30).long()
                tri = (i[:, None].expand(-1, k * k).reshape(-1)[j] + s)
                buf.scatter_reduce_(0, pix, (dz << 32) | tri, "amin")
    hit = buf != BIG
    tid = torch.where(hit, buf & 0xFFFFFFFF, torch.full_like(buf, -1))
    depth = torch.full((W * H,), float("inf"), device=DEV)
    bary = None
    idx = torch.nonzero(hit).squeeze(1)
    if need_bary:
        bary = torch.zeros((W * H, 3), device=DEV)
    for q in range(0, len(idx), 1_500_000):
        ii = idx[q:q + 1_500_000]
        t = T[tid[ii]]
        A, B, C = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]
        cx, cy = (ii % W).float() + 0.5, (ii // W).float() + 0.5
        ar = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
        wa = ((B[:, 0] - cx) * (C[:, 1] - cy) - (B[:, 1] - cy) * (C[:, 0] - cx)) / ar
        wb = ((C[:, 0] - cx) * (A[:, 1] - cy) - (C[:, 1] - cy) * (A[:, 0] - cx)) / ar
        wc = 1 - wa - wb
        depth[ii] = wa * A[:, 2] + wb * B[:, 2] + wc * C[:, 2]
        if need_bary:
            bary[ii] = torch.stack([wa, wb, wc], 1)
    return tid.reshape(H, W), (bary.reshape(H, W, 3) if need_bary else None), depth.reshape(H, W)


def interp(attr, T, tid, bary, fill=0.0):
    """Per vertex attribute (n,k) -> picture (H,W,k)."""
    attr = torch.as_tensor(attr, dtype=torch.float32, device=DEV)
    if attr.ndim == 1:
        attr = attr[:, None]
    T = torch.as_tensor(T, dtype=torch.int64, device=DEV)
    H, W = tid.shape
    out = torch.full((H * W, attr.shape[1]), float(fill), device=DEV)
    idx = torch.nonzero(tid.reshape(-1) >= 0).squeeze(1)
    b = bary.reshape(-1, 3)
    for q in range(0, len(idx), 1_500_000):
        ii = idx[q:q + 1_500_000]
        t = T[tid.reshape(-1)[ii]]
        bb = b[ii]
        out[ii] = attr[t[:, 0]] * bb[:, :1] + attr[t[:, 1]] * bb[:, 1:2] + attr[t[:, 2]] * bb[:, 2:3]
    return out.reshape(H, W, -1)


def sample(img, x, y, mode="bilinear"):
    """img (H,W,C) torch, x,y in pixels (centres at +0.5) -> (n,C); outside clamps."""
    H, W = img.shape[:2]
    g = torch.stack([x / W * 2 - 1, y / H * 2 - 1], -1)[None, None]
    r = torch.nn.functional.grid_sample(img.permute(2, 0, 1)[None], g, mode=mode, padding_mode="border", align_corners=False)
    return r[0, :, 0].T
