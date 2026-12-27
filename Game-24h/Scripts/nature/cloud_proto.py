"""Offline preview of the cloud functions in Shaders/NatureFX.ush (same formulas in torch). python Tools/slot.py gpu -- python Scripts/nature/cloud_proto.py out.png"""
import sys, math, torch, numpy as np
from PIL import Image
torch.set_grad_enabled(False); import os; D = os.environ.get("DEV", "cpu"); torch.set_num_threads(4)
wx = torch.from_numpy(np.asarray(Image.open("Source_Assets/nature/T_NatWeather_M.png"), np.float32) / 255).to(D).permute(2, 0, 1)[None]
at = np.asarray(Image.open("Source_Assets/nature/T_NatShape_M.png"), np.float32) / 255; N = 128
vol = np.stack([at[(z // 16) * N:(z // 16 + 1) * N, (z % 16) * N:(z % 16 + 1) * N] for z in range(N)]); vol = torch.from_numpy(vol).to(D).permute(3, 0, 1, 2)[None]
sat = lambda x: x.clamp(0, 1); mix = lambda a, b, t: a + (b - a) * t
def ss(a, b, x): t = sat((x - a) / (b - a)); return t * t * (3 - 2 * t)
def pad(t): return torch.nn.functional.pad(t, (1, 1, 1, 1), mode="circular")
wxp = pad(wx); volp = torch.nn.functional.pad(vol, (1, 1, 1, 1, 1, 1), mode="circular")
def W2(p, tile):  # p km (...,2)
    u = (p / tile) % 1; n = 1024; g = (u * n + .5) / (n + 2) * 2 + (1 / (n + 2)) * 0 - 1; g = ((u * n + 1) / (n + 2)) * 2 - 1
    s = p.shape[:-1]; r = torch.nn.functional.grid_sample(wxp, g.reshape(1, -1, 1, 2), align_corners=False); return r[0, :, :, 0].T.reshape(*s, 4)
def V3(p, tile):
    u = (p / tile) % 1; g = ((u * N + 1) / (N + 2)) * 2 - 1; s = p.shape[:-1]
    r = torch.nn.functional.grid_sample(volp, g.reshape(1, -1, 1, 1, 3), align_corners=False); return r[0, :, :, 0, 0].T.reshape(*s, 4)

def column(P, H, c):  # NfxCloudColumn
    A = W2(P, 38.); B = W2(P + 4.8, 13.); Cc = W2(P @ torch.tensor([[.8, .6], [-.6, .8]], device=D) + 2.1, c.get("tile", 30.))
    field = A[..., 0] * .50 + A[..., 3] * .22 + B[..., 0] * .28
    F = field * .55 + (Cc[..., 1] * .70 + B[..., 1] * .30) * .45
    K = sat((F - (1 - c["cover"] * 1.12)) / .26); K = sat((K - .10) / .90)
    top = .10 + .90 * K ** 1.1
    dome = sat(1 - (H / top) ** 2) * sat(H / .05 + .1)
    return K, dome

def density(P3, H, c, fine=True):
    K, dome = column(P3[..., :2], H, c); base = sat(K * 2.4) * dome
    Q = P3.clone(); Q[..., 0] += H * .25; Q[..., 1] += H * .15
    n = V3(Q, c.get("t1", 3.6)); S = n[..., 0] * .5 + n[..., 1] * .5
    d = sat((base - (1 - S) * c.get("amp", .80)) / c.get("soft", .45))
    if fine:
        e = V3(Q + n[..., 3:4] * .2, c.get("t2", 1.5)); er = e[..., 1] * .5 + e[..., 2] * .5; er = mix(1 - er, er, sat(H * 3) * .35)
        d = sat((d - er * c["erosion"] * (1 - d * .7)) / (1 - c["erosion"] * .30))
    return d * d * (3 - 2 * d) * c["dens"] * mix(torch.tensor(.6, device=D), 1.3, sat(H * 1.4)) * 52

def lerp3(a, b, t): return a + (b - a) * t
def high(Dv, sund, c):
    """altocumulus + cirrus sheet: optical depth at 6.5 km"""
    P = Dv[..., :2] * (c["hz"] / (Dv[..., 2:3] + .055))
    lo = lambda q, tile: torch.nn.functional.interpolate(wx, size=(48, 48), mode="area")
    def soft(p, tile):  # mip 4.5
        g = torch.nn.functional.avg_pool2d(wx, 22)[..., :46, :46]; g = torch.nn.functional.pad(g, (1, 1, 1, 1), mode="circular"); u = (p / tile) % 1; q = ((u * 46 + 1) / 48) * 2 - 1
        r = torch.nn.functional.grid_sample(g, q.reshape(1, -1, 1, 2), align_corners=False); return r[0, :, :, 0].T.reshape(*p.shape[:-1], 4)
    def dep(P):
        big = W2(P + .11 * 97, 97.)[..., 0]; mid = W2(P + 9, 41.)[..., 3]; rot = torch.tensor([[.9, .43], [-.43, .9]], device=D)
        warp = (soft(P, 23.)[..., [0, 3]] - .5) * c.get("warp", .7)
        Q = P + warp; R = Q @ rot.T * torch.tensor([1., c.get("asp", 1.25)], device=D)
        cell = W2(R, 9.)[..., 1] * .62 + W2(R + 3.3, 3.4)[..., 1] * .38; sf = W2(Q, 5.3)[..., 3]; fib = W2(R * torch.tensor([.55, 1.], device=D), 11.)[..., 0]
        m = ss(1 - c["high"], 1.25 - c["high"] * .55, big * .6 + mid * .4)
        ac = sat(cell * .85 + sf * .30 - lerp3(.72, .30, m)) * 1.7; ci = sat(fib * .7 + sf * .5 - .35)
        return m ** .5 * mix(ci * .45, ac * 1.6 + ci * .10, c["ac"])
    d = dep(P); s = sund[:2] / max(1e-3, sund[:2].norm())
    sh = (dep(P + s * .18) + dep(P + s * .5) + dep(P + s * 1.2)) / 3
    fade = ss(.02, .16, Dv[..., 2]); return d * fade, sh

def render(c, w=560, h=315, fov=80, pitch=14, yaw=0, sun=(35, 40), suncol=(1, .95, .88), amb=(.34, .47, .70), sky0=(.55, .68, .86), sky1=(.10, .23, .52)):
    f = math.tan(math.radians(fov / 2)); x = torch.linspace(-f, f, w, device=D); y = torch.linspace(f * h / w, -f * h / w, h, device=D); Y, X = torch.meshgrid(y, x, indexing="ij")
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch)); d = torch.stack([X * 0 + cp - Y * sp, X, sp + Y * cp], -1); cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    d = torch.stack([d[..., 0] * cy - d[..., 1] * sy, d[..., 0] * sy + d[..., 1] * cy, d[..., 2]], -1); d = d / d.norm(dim=-1, keepdim=True)
    e, a = math.radians(sun[0]), math.radians(sun[1]); S = torch.tensor([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)], device=D, dtype=torch.float32)
    T = lambda v: torch.tensor(v, device=D, dtype=torch.float32); suncol, amb = T(suncol), T(amb)
    up = d[..., 2:3].clamp(0, 1); sky = mix(T(sky0), T(sky1), 1 - torch.exp(-up * 3.2)); mu = (d @ S)[..., None]
    hg = lambda c_, g: (1 - g * g) / (4 * math.pi * (1 + g * g - 2 * g * c_).clamp(min=1e-3) ** 1.5)
    sky = sky + suncol * hg(mu, .8) * .06
    od, sh = high(d, S, c); a_ = 1 - torch.exp(-od * 1.5)[..., None]; lit = torch.exp(-(sh * 1.6 + od * .9) * 1.3)[..., None]
    hc = suncol * (lit * (.75 + hg(mu, .6) * 2.) + .05) + amb * mix(torch.tensor(.62), .36, a_); sky = mix(sky, hc, a_ * .9)
    if c['cover'] <= 0: x = sky * .82; x = (x * (2.51 * x + .03)) / (x * (2.43 * x + .59) + .14); return (sat(x) ** (1 / 2.2) * 255).byte().cpu().numpy()
    z0, z1 = c["bottom"], c["bottom"] + c["height"]; col = torch.zeros_like(sky); tr = torch.ones(h, w, 1, device=D); ph = .55 * hg(mu, .72) + .45 * hg(mu, -.18); ms = 1 / (4 * math.pi)
    t0 = (z0 / d[..., 2].clamp(min=.02)); t1 = torch.minimum(z1 / d[..., 2].clamp(min=.02), t0 + 6); n = 36; ok = (d[..., 2] > .03) & (t0 < 45); jit = torch.rand(h, w, device=D)
    flat = lambda x: x.reshape(-1, x.shape[-1]) if x.dim() == 3 else x.reshape(-1)
    fd, ft0, ft1, fj, fok, fcol, ftr, fph, fmu = map(flat, (d, t0, t1, jit, ok, col, tr, ph, mu))
    for i in range(n):
        t = ft0 + (ft1 - ft0) * (i + fj) / n; P = fd * t[:, None]; H = (P[:, 2] - z0) / c["height"]
        ix = (fok & (H < 1) & (column(P[:, :2], H, c)[1] * column(P[:, :2], H, c)[0] > .01) & (ftr[:, 0] > .02)).nonzero()[:, 0]
        if len(ix) == 0: continue
        P, H, t = P[ix], H[ix], t[ix]; de = density(P, H, c); st = ((ft1 - ft0) / n)[ix]; a_ = 1 - torch.exp(-de * st)[..., None]; od = 0
        for k, l in enumerate((.05, .17, .42)):
            Q = P + S * l; od = od + density(Q, (Q[..., 2] - z0) / c["height"], c, k < 1) * sat((z1 - Q[..., 2]) * 1e3) * (.10, .15, .35)[k]
        od = od[..., None]; q = fph[ix]; L = suncol * 5.2 * (torch.exp(-od) * q + .72 * torch.exp(-od * .20) * (.5 * q + .5 * ms) + .3 * torch.exp(-od * .1) * ms) + amb * (.35 + .65 * sat(H)[..., None]) * .75
        far = 1 - torch.exp(-t[..., None] / 45); L = mix(L, T(sky0), far); fcol[ix] += ftr[ix] * a_ * L; ftr[ix] *= 1 - a_
    col, tr = fcol.reshape(h, w, 3), ftr.reshape(h, w, 1)
    out = col + tr * sky; x = out * .62; x = (x * (2.51 * x + .03)) / (x * (2.43 * x + .59) + .14); return (sat(x) ** (1 / 2.2) * 255).byte().cpu().numpy()

BASE = dict(cover=.46, type=.85, dens=.9, erosion=.5, bottom=1.9, height=1.25, high=.35, ac=.2, hz=7.)
if __name__ == "__main__":
    tiles = []
    V = [dict(), dict(cover=.45), dict(amp=1.0, erosion=.7), dict(t2=2.4, erosion=.7, soft=.6), dict(dens=.15, erosion=.6), dict(t1=5, tile=40., cover=.45)]
    for i, v in enumerate(V):
        c = {**BASE, "high": .4, "ac": .3, "hz": 5.6, "cover": .41, "dens": .3, "bottom": 2.15, "height": 1.2, **v}; k = dict(sun=(40, 150), pitch=10, fov=89, yaw=0, w=320, h=180)
        tiles.append(render(c, **k))
    a = np.concatenate([np.concatenate(tiles[i:i + 2], 1) for i in range(0, len(tiles), 2)]); Image.fromarray(a).save(sys.argv[1]); print(a.shape)
