"""Fast look at the terrain without any engine: ray marching of nested height grids on the GPU, with cone trees standing in for forest."""
import math, numpy as np, torch
import geo, tt
from tt import DEV, smoothstep, fbm
from PIL import Image


class Scene:
    """grids: coarse -> fine list of (height, spec). water: function or level; canopy: list like grids (0..1 cover) or None"""
    def __init__(s, grids, canopy=None, water=None, color=None, tree=22.0):
        s.g, s.canopy, s.water, s.color, s.tree = grids, canopy, water, color, tree
        s.tops = None; s.st0, s.st1 = 0.12, 0.005
        t = []
        for sp in ((-7500.0, -5200.0, 4.5, 1667, 2200), (-1700.0, -1700.0, 1.4, 2430, 2430)):
            x, y = tt.grid(*sp); t.append((torch.cat([s.trees(a, b, None) for a, b in zip(x.split(400), y.split(400))]), sp))
        s.tops = t

    @staticmethod
    def _multi(gr, x, y, default=0.0):
        r = None
        for h, sp in gr:
            v = tt.sample(h, sp, x, y)
            if r is None: r = v
            else:
                a, b = sp[0] + sp[2] * 2, sp[0] + sp[2] * (sp[3] - 3); c, d = sp[1] + sp[2] * 2, sp[1] + sp[2] * (sp[4] - 3)
                r = torch.where((x > a) & (x < b) & (y > c) & (y < d), v, r)
        return r

    def ground(s, x, y): return s._multi(s.g, x, y)

    def cover(s, x, y, z):
        if s.canopy is not None and len(s.canopy):
            c = s._multi(s.canopy, x, y)
            out = (x.abs() > 1512) | (y.abs() > 1512)
        else:
            c = torch.zeros_like(x); out = torch.ones_like(x, dtype=torch.bool)
        tl = 700 + 90 * tt.perlin(x / 300, y / 300, 5) + 60 * tt.perlin(x / 90, y / 90, 6)
        f = (1 - smoothstep(tl - 120, tl + 60, z)) * (0.55 + 0.6 * smoothstep(-0.5, 0.1, tt.perlin(x / 140, y / 140, 7)))
        return torch.where(out, f, c)

    def trees(s, x, y, dist):
        """height above ground of a field of cones, one per cell"""
        if s.tops is not None: return s._multi(s.tops, x, y)
        top = torch.zeros_like(x)
        for cell, seed in ((7.0, 1), (11.0, 2)):
            cx, cy = torch.floor(x / cell), torch.floor(y / cell)
            h1 = tt._hash(cx.long(), cy.long(), seed).float() / 4294967296; h2 = tt._hash(cx.long(), cy.long(), seed + 9).float() / 4294967296
            h3 = tt._hash(cx.long(), cy.long(), seed + 19).float() / 4294967296
            px, py = (cx + 0.3 + 0.4 * h1) * cell, (cy + 0.3 + 0.4 * h2) * cell
            z = s.ground(px, py); c = s.cover(px, py, z)
            H = s.tree * (0.55 + 0.75 * h3) * (0.6 if seed == 1 else 1.0) * (1 - 0.5 * smoothstep(350, 700, z))
            r = 0.17 * H
            d = torch.hypot(x - px, y - py)
            t = (H * (1 - d / r)).clamp_min(0)
            top = torch.maximum(top, torch.where(h1 * 7 % 1 < c, t, torch.zeros_like(t)))
        return top

    def march(s, o, dr, far=14000.0, trees=True, steps=1500, near=0.5, clear=0.0):
        """distance along each ray to the first hit; only rays still alive are kept in the loop"""
        sh = dr.shape[:-1]; D = dr.reshape(-1, 3); O = o.expand(*sh, 3).reshape(-1, 3); n = D.shape[0]
        T, H = torch.full((n,), float(far), device=DEV), torch.zeros(n, dtype=torch.bool, device=DEV)
        PV = torch.zeros(n, device=DEV); idx = torch.arange(n, device=DEV); t = torch.full((n,), near, device=DEV); prev = t.clone(); done = torch.zeros(n, dtype=torch.bool, device=DEV)

        def surf(p):
            g = s.ground(p[:, 0], p[:, 1])
            return g if s.water is None else torch.maximum(g, s.water(p[:, 0], p[:, 1]))
        top = s.tree * 1.3 if trees else 0.0
        for i in range(steps):
            p = O + D * t[:, None]
            gap = p[:, 2] - surf(p); g2 = gap
            if trees:
                m = ((gap < top) & (gap > 0) & (t > clear) & (t < 7500) & ~done).nonzero()[:, 0]
                if len(m):
                    g2 = gap.clone(); g2[m] = gap[m] - s.trees(p[m, 0], p[m, 1], None)
            nh = (g2 <= 0) & ~done
            T[idx[nh]] = t[nh]; H[idx[nh]] = True; PV[idx[nh]] = prev[nh]
            done = done | nh | (t > far) | ((p[:, 2] > 1700) & (D[:, 2] > 0))
            prev = torch.where(done, prev, t)
            t = torch.where(done, t, t + torch.maximum((gap - top).clamp_min(0) * 0.45, s.st0 + t * s.st1))
            if i % 8 == 7:
                k = (~done).nonzero()[:, 0]
                if not len(k): break
                if len(k) < 0.85 * len(done): idx, t, prev, O, D, done = idx[k], t[k], prev[k], O[k], D[k], done[k]
        if not trees and H.any():
            j = H.nonzero()[:, 0]; hi = T[j]; lo = PV[j]; o2 = o.expand(*sh, 3).reshape(-1, 3)[j]; d2 = dr.reshape(-1, 3)[j]
            for _ in range(12):
                mid = (lo + hi) / 2; p = o2 + d2 * mid[:, None]; b = p[:, 2] <= surf(p)
                hi = torch.where(b, mid, hi); lo = torch.where(b, lo, mid)
            T[j] = hi
        return T.view(sh), H.view(sh)

    def render(s, path, cam, yaw, pitch, hfov, size=(1200, 675), trees=True, sun=(110, 24), haze=16000.0, clear=25.0, shadows=True, sky=True):
        W, H = size
        f = W / 2 / math.tan(math.radians(hfov / 2))
        u = (torch.arange(W, device=DEV) + 0.5 - W / 2) / f; v = (H / 2 - torch.arange(H, device=DEV) - 0.5) / f
        a, p = math.radians(yaw), math.radians(pitch)
        F = torch.tensor([math.cos(a) * math.cos(p), math.sin(a) * math.cos(p), math.sin(p)], device=DEV)
        R = torch.tensor([-math.sin(a), math.cos(a), 0.0], device=DEV)
        U = torch.tensor([-math.cos(a) * math.sin(p), -math.sin(a) * math.sin(p), math.cos(p)], device=DEV)
        d = F + u[None, :, None] * R + v[:, None, None] * U; d = d / d.norm(dim=-1, keepdim=True)
        o = torch.tensor(cam, device=DEV, dtype=torch.float32)
        t, hit = s.march(o, d, trees=trees, clear=clear)
        P = o + d * t[..., None]; x, y, z = P[..., 0], P[..., 1], P[..., 2]
        g = s.ground(x, y); wz = s.water(x, y) if s.water is not None else torch.full_like(g, -1e6)
        isw = hit & (wz > g) & (z < wz + 0.02 + 0.003 * t); ist = hit & (z > torch.maximum(g, wz) + 0.6 + 0.003 * t) & trees
        e = (0.4 + t * 0.0012).clamp_max(9)
        nx = -(s.ground(x + e, y) - s.ground(x - e, y)) / (2 * e); ny = -(s.ground(x, y + e) - s.ground(x, y - e)) / (2 * e)
        n = torch.stack([nx, ny, torch.ones_like(nx)], -1); n = n / n.norm(dim=-1, keepdim=True)
        sl = torch.rad2deg(torch.acos(n[..., 2].clamp(-1, 1)))
        sa, se = math.radians(sun[0]), math.radians(sun[1])
        L = torch.tensor([math.cos(sa) * math.cos(se), math.sin(sa) * math.cos(se), math.sin(se)], device=DEV)

        def C(*c): return torch.tensor(c, device=DEV, dtype=torch.float32)
        alt = smoothstep(620, 820, g + 60 * tt.perlin(x / 200, y / 200, 3))
        grass, rock, snow = C(.10, .13, .05), C(.17, .17, .175), C(.75, .78, .84)
        col = torch.lerp(grass.expand(*x.shape, 3), rock.expand(*x.shape, 3), torch.maximum(alt, smoothstep(36, 46, sl))[..., None])
        if s.color is not None:
            c2, inside = s.color(x, y); col = torch.where(inside[..., None], c2, col)
        conc = s.ground(x + 40, y) + s.ground(x - 40, y) + s.ground(x, y + 40) + s.ground(x, y - 40) - 4 * g
        sn = smoothstep(640, 820, g + 50 * tt.perlin(x / 170, y / 170, 9)) * smoothstep(0, 9, conc * 0.45 + 5 * tt.perlin(x / 45, y / 45, 8) - (sl - 37) * 0.75)
        col = torch.lerp(col, snow.expand_as(col), sn[..., None])
        tc = C(.07, .115, .05) * (0.75 + 0.5 * tt.perlin(x / 9, y / 9, 11)[..., None])
        col = torch.where(ist[..., None], tc, col)
        lam = (n * L).sum(-1).clamp_min(0); lam = torch.where(ist, 0.55 + 0.0 * lam, lam)
        if shadows:
            o2 = P + n * (1.0 + 0.004 * t[..., None]) + torch.tensor([0, 0, 0.3], device=DEV)
            _, sh = s.march(o2, L.expand_as(P), far=3500, trees=False, steps=220, near=2.0); lam = lam * (~(sh & hit))
        skyc = C(.45, .6, .85)
        c = col * (lam[..., None] * C(2.6, 2.3, 1.9) + (0.55 + 0.25 * n[..., 2:3]) * C(.55, .68, .9))
        c = torch.where(isw[..., None], C(.13, .19, .22) + 0.25 * skyc * (1 - d[..., 2:3].abs()) ** 4, c)
        fog = 1 - torch.exp(-t / haze)
        hz = torch.lerp(C(.62, .72, .84), C(.8, .8, .78), (d @ L).clamp(0, 1)[..., None] ** 4)
        c = torch.lerp(c, hz.expand_as(c), fog[..., None])
        sk = torch.lerp(hz.expand_as(c), C(.28, .47, .8).expand_as(c), smoothstep(0.0, 0.45, d[..., 2:3]))
        c = torch.where(hit[..., None], c, sk)
        c = c / (1 + 0.25 * c); im = (c.clamp(0, 1) ** (1 / 2.2) * 255).byte().cpu().numpy()
        if path: Image.fromarray(im).save(path)
        return im, t, hit
