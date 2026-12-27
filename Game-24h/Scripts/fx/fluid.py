"""3D gas simulation (torch, CUDA) -> flipbooks with six way lighting for the fx sprites.
    python Tools/slot.py gpu -- python Scripts/fx/fluid.py burst puff breath muzzle flame [--preview]
Writes Source_Assets/fx/T_<name>_A.png  RGB = light from the right, top, behind ; A = opacity
       Source_Assets/fx/T_<name>_B.png  RGB = light from the left, below, front  ; A = heat (flame) or 0
Cells run left to right, top to bottom, 8 x 8. Axes in the sim: x right, y away from the camera, z up. Values are linear.
"""
import sys, math, time
import numpy as np, torch, torch.nn.functional as F, cv2
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
D = "cuda"
torch.set_grad_enabled(False)


class Gas:
    def __init__(s, nx, ny, nz, seed=0, floor=False):
        s.n = (nz, ny, nx); s.floor = floor
        s.v = torch.zeros(3, nz, ny, nx, device=D)           # u v w in cells / s
        s.q = torch.zeros(2, nz, ny, nx, device=D)           # density, heat
        z, y, x = torch.meshgrid(*[torch.arange(k, device=D, dtype=torch.float32) for k in s.n], indexing="ij")
        s.x, s.y, s.z = x, y, z
        kz, ky, kx = torch.meshgrid(torch.fft.fftfreq(nz, device=D), torch.fft.fftfreq(ny, device=D), torch.fft.rfftfreq(nx, device=D), indexing="ij")
        s.k = torch.stack([2 * math.pi * k * (k.abs() < 0.499) for k in (kx, ky, kz)])        # spectral: no checkerboard mode
        s.k2 = (s.k ** 2).sum(0); s.k2[s.k2 < 1e-9] = 1.0
        s.g = torch.Generator(device=D); s.g.manual_seed(seed)

    def samp(s, f, px, py, pz):
        nz, ny, nx = s.n
        g = torch.stack([px / (nx - 1) * 2 - 1, py / (ny - 1) * 2 - 1, pz / (nz - 1) * 2 - 1], -1)[None]
        return F.grid_sample(f[None], g, mode="bilinear", padding_mode="border", align_corners=True)[0]

    def advect(s, f, dt):
        u, v, w = s.v * dt
        a = s.samp(f, s.x - u, s.y - v, s.z - w)
        b = s.samp(a, s.x + u, s.y + v, s.z + w)
        r = a + 0.5 * (f - b)
        lo = -F.max_pool3d(-f[None], 3, 1, 1)[0]; hi = F.max_pool3d(f[None], 3, 1, 1)[0]
        ok = (r >= lo) & (r <= hi)
        return torch.where(ok, r, a)

    def project(s):
        V = torch.fft.rfftn(s.v, dim=(1, 2, 3))
        d = (V * s.k).sum(0) / s.k2
        s.v = torch.fft.irfftn(V - d * s.k, s=s.n, dim=(1, 2, 3))

    def noise(s, scale, seed=None):
        """smooth vector noise with features of ~scale cells"""
        nz, ny, nx = s.n
        r = torch.randn(1, 3, max(2, nz // scale + 1), max(2, ny // scale + 1), max(2, nx // scale + 1), device=D, generator=s.g)
        return F.interpolate(r, size=s.n, mode="trilinear", align_corners=True)[0]

    def confine(s, eps, dt):
        def d(f, ax): return (torch.roll(f, -1, ax) - torch.roll(f, 1, ax)) * 0.5
        u, v, w = s.v
        wx, wy, wz = d(w, 1) - d(v, 0), d(u, 0) - d(w, 2), d(v, 2) - d(u, 1)
        m = torch.sqrt(wx ** 2 + wy ** 2 + wz ** 2)
        gx, gy, gz = d(m, 2), d(m, 1), d(m, 0)
        l = torch.sqrt(gx ** 2 + gy ** 2 + gz ** 2) + 1e-4
        gx, gy, gz = gx / l, gy / l, gz / l
        s.v += eps * dt * torch.stack([gy * wz - gz * wy, gz * wx - gx * wz, gx * wy - gy * wx])

    def step(s, dt, buoy=0.0, conf=0.0, drag=0.0, cool=0.0, fade=0.0, turb=0.0, tscale=8):
        s.v = s.advect(s.v, dt); s.q = s.advect(s.q, dt)
        if buoy: s.v[2] += buoy * s.q[1] * dt
        if turb: s.v += s.noise(tscale) * turb * math.sqrt(dt) * (s.q[0] > 0.01)
        if conf: s.confine(conf, dt)
        if drag: s.v *= math.exp(-drag * dt)
        if cool: s.q[1] *= math.exp(-cool * dt)
        if fade: s.q[0] *= math.exp(-fade * dt)
        if s.floor:
            s.v[2, :4] = s.v[2, :4].clamp(min=0) * 0
        # nothing may come back through the periodic walls
        e = torch.ones(s.n, device=D)
        for ax, c in ((0, s.z), (1, s.y), (2, s.x)):
            n = s.n[ax]
            e *= (torch.minimum(c + (6 if (ax == 0 and s.floor) else 0), n - 1 - c) / 6).clamp(0, 1)
        s.q *= e; s.v *= e ** 0.25
        s.project()


def cum(d, ax, flip):
    """optical depth between a voxel and the light that shines from the +axis (flip) or -axis side"""
    if flip: return torch.flip(torch.cumsum(torch.flip(d, [ax]), ax), [ax]) - d * 0.5
    return torch.cumsum(d, ax) - d * 0.5


def lit(tau): # single scattering plus two cheap octaves of multiple scattering
    return 0.55 * torch.exp(-tau) + 0.28 * torch.exp(-0.35 * tau) + 0.17 * torch.exp(-0.1 * tau)


def render(q, sigma, size):
    """orthographic view along +y. returns size x size x 8"""
    d = q[0].clamp(min=0) * sigma
    T = torch.exp(-cum(d, 1, False))              # camera sits at -y
    a_vox = 1 - torch.exp(-d)
    W = T * a_vox
    alpha = 1 - torch.exp(-d.sum(1))
    w = W.sum(1).clamp(min=1e-5)
    out = []
    for ax, fl in ((2, True), (0, True), (1, True), (2, False), (0, False), (1, False)):
        out.append((W * lit(cum(d, ax, fl))).sum(1) / w)
    heat = (W * q[1]).sum(1) / w
    im = torch.stack(out[:3] + [alpha] + out[3:] + [heat])      # right, top, back(+y), alpha, left, bottom, front(-y), heat
    im = torch.flip(im, [1])[None]
    im = F.interpolate(im, size=(size, size), mode="bicubic", align_corners=False, antialias=im.shape[-1] > size)[0]
    return im.permute(1, 2, 0).clamp(0, 1).cpu().numpy()


def emission(h, dens, size):
    """flame: thin bright shells of heat; returns heat column 0..1 and opacity"""
    e = h
    I = e.sum(1)
    im = torch.flip(torch.stack([I, dens.sum(1)]), [1])[None]
    return F.interpolate(im, size=(size, size), mode="bicubic", align_corners=False)[0].cpu().numpy()


def pad_colour(im):
    """spread light values into empty texels so that filtering never brings in black"""
    a = im[..., 3:4]; c = np.concatenate([im[..., :3], im[..., 4:7]], -1)
    w = np.clip(a * 8, 0, 1); acc, aw = c * w, w.copy()
    for k in (3, 7, 15, 31, 63, 127):
        b = cv2.blur(acc, (k, k)); bw = cv2.blur(aw, (k, k))[..., None] if aw.ndim == 2 or aw.shape[-1] == 1 else cv2.blur(aw, (k, k))
        f = np.clip(1 - aw, 0, 1); acc = acc + b * f; aw = np.clip(aw + bw * f, 0, 1.0 + 1e-6)
    c = acc / np.maximum(aw, 1e-4)
    im = im.copy(); im[..., :3] = c[..., :3]; im[..., 4:7] = c[..., 3:]
    return im


def save(name, frames, grid=8):
    s = frames[0].shape[0]
    A = np.zeros((grid * s, grid * s, 8), np.float32)
    for i, f in enumerate(frames[:grid * grid]):
        f = pad_colour(f)
        # clear border of every cell
        m = np.ones((s, s), np.float32); r = np.minimum(np.arange(s), np.arange(s)[::-1]); k = np.clip(r / 5.0, 0, 1)
        f[..., 3] *= k[:, None] * k[None, :]
        A[(i // grid) * s:(i // grid + 1) * s, (i % grid) * s:(i % grid + 1) * s] = f
    out = ROOT / "Source_Assets/fx"; out.mkdir(parents=True, exist_ok=True)
    for t, c in (("A", A[..., :4]), ("B", A[..., 4:])):
        u = (np.clip(c, 0, 1) * 255 + 0.5).astype(np.uint8)
        cv2.imwrite(str(out / f"T_{name}_{t}.png"), u[..., [2, 1, 0, 3]])
    # preview: sun from the upper left behind, on a dark ground
    prev = ROOT / "Work/fx/sim"; prev.mkdir(parents=True, exist_ok=True)
    for tag, wt in (("back", (0.0, .35, .65, 0.0, 0, 0)), ("side", (0.8, .3, 0, 0, 0, .1))):
        L = sum(A[..., i] * w for i, w in zip((0, 1, 2, 4, 5, 6), wt)) + 0.25
        a = A[..., 3]; im = 0.12 * (1 - a) + a * L * 0.75
        cv2.imwrite(str(prev / f"{name}_{tag}.png"), (np.clip(im, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)[::2, ::2])
    print(name, "saved", A.shape, "mean alpha", [round(float(f[..., 3].mean()), 3) for f in frames[::8]], flush=True)


def ball(g, x, y, z, r, soft=2.0):
    return ((r - torch.sqrt((g.x - x) ** 2 + (g.y - y) ** 2 + (g.z - z) ** 2)) / soft + 0.5).clamp(0, 1)


class Shots:
    """ballistic lumps that drag gas and leave dust along their way: gives fingers instead of a smooth mushroom"""
    def __init__(s, g, n, origin, axis, speed, cone, r, seed, dens=1.0, birth=0.03, tail=0.6, lo=0.25):
        R = np.random.default_rng(seed); s.g = g
        a = np.array(axis, float); a /= np.linalg.norm(a)
        t1 = np.cross(a, [0.3, 1, 0.2]); t1 /= np.linalg.norm(t1); t2 = np.cross(a, t1)
        th = np.sqrt(R.random(n)) * math.radians(cone); ph = R.random(n) * 2 * math.pi
        d = np.cos(th)[:, None] * a + np.sin(th)[:, None] * (np.cos(ph)[:, None] * t1 + np.sin(ph)[:, None] * t2)
        sp = speed * (lo + (1 - lo) * R.random(n) ** 1.3) * np.cos(th) ** 1.5
        s.p = np.array(origin, float) + d * 2; s.v = d * sp[:, None]; s.r = r * (0.5 + R.random(n)); s.b = R.random(n) * birth; s.w = dens * (0.4 + R.random(n)); s.n = n; s.tail = tail

    def step(s, t, dt, drag, grav):
        g = s.g; nz, ny, nx = g.n
        for i in range(s.n):
            if t < s.b[i]: continue
            age = t - s.b[i]; k = math.exp(-age / s.tail)
            if k < 0.03: continue
            q = s.p[i].copy(); s.v[i] *= math.exp(-drag * dt); s.v[i][2] -= grav * dt; s.p[i] += s.v[i] * dt
            m = int(max(1, np.ceil(np.linalg.norm(s.p[i] - q) / max(1.0, s.r[i])))); R = int(np.ceil(s.r[i] * 1.8)) + 1
            for j in range(m):
                c = q + (s.p[i] - q) * ((j + 1) / m)
                x0, y0, z0 = [int(round(v)) for v in c]
                if not (R < x0 < nx - R and R < y0 < ny - R and 3 < z0 < nz - R): continue
                sl = (slice(max(4, z0 - R), z0 + R), slice(y0 - R, y0 + R), slice(x0 - R, x0 + R))
                b = torch.exp(-((g.x[sl] - c[0]) ** 2 + (g.y[sl] - c[1]) ** 2 + (g.z[sl] - c[2]) ** 2) / (s.r[i] ** 2) * 1.2)
                g.q[0][sl] += b * s.w[i] * k * dt * 60 / m * 0.5
                g.q[1][sl] = torch.maximum(g.q[1][sl], b * k)
                f = (b * 0.55 * min(1, dt * 60 / m)).clamp(0, 1)
                for a in range(3): g.v[a][sl] += (float(s.v[i][a]) - g.v[a][sl]) * f


def burst(size=256):
    """bullet or stone hits the ground: a cone of fingers upwards that slows, billows and sinks. The foot is at 5.5 % from the bottom"""
    N = 224; g = Gas(N, 160, N, 3, floor=True); fr = []
    cx, cy = N / 2, 80; t = 0
    A = Shots(g, 150, (cx, cy, 10), (0, 0, 1), 700, 30, 2.5, 11, 0.8, 0.035, 0.26)
    B = Shots(g, 70, (cx, cy, 9), (0, 0, 1), 340, 74, 3.4, 12, 0.7, 0.04, 0.2)
    for f in range(64):
        T1 = 2.0 * ((f + 1) / 64) ** 1.8 + 0.01 * (f + 1) / 64
        n = max(1, int(math.ceil((T1 - t) / 0.014))); dt = (T1 - t) / n
        for _ in range(n):
            if t < 1.0: A.step(t, dt, 3.2, 190); B.step(t, dt, 3.6, 150)
            g.q[0].clamp_(0, 3)
            g.step(dt, conf=2.2, drag=1.8, fade=0.75, turb=16, tscale=9)
            g.v[2] -= 40 * dt * (g.q[0] > 0.02)           # dust sinks
            t += dt
        fr.append(render(g.q, 0.20, size))
    save("Burst", fr)


def puff(size=256):
    """four different rolling puffs, 16 frames each (rows 0-1, 2-3, ...). They grow about 2.2 times"""
    fr = []
    for v in range(4):
        N = 192; g = Gas(N, 144, N, 20 + v)
        for i in range(9):
            r = torch.randn(3, device=D, generator=g.g); R = float(torch.rand(1, device=D, generator=g.g)) * 11 + 11
            b = ball(g, N / 2 + float(r[0]) * 15, 72 + float(r[1]) * 10, N / 2 + float(r[2]) * 12, R, 5)
            g.q[0] = torch.maximum(g.q[0], b)
        g.q[0] *= (1 + 0.55 * g.noise(6)[0] + 0.4 * g.noise(3)[1]).clamp(0.05, 2)
        c = torch.stack([g.x - N / 2, g.y - 72, g.z - N / 2])
        g.v = c * 3.4 * (g.q[0] > 0.02) + 80 * g.noise(24) * (g.q[0] > 0.02) + 75 * g.noise(10) * (g.q[0] > 0.02); g.project()
        t = 0
        for f in range(16):
            T1 = 2.4 * ((f + 1) / 16) ** 1.35
            n = max(1, int(math.ceil((T1 - t) / 0.02))); dt = (T1 - t) / n
            for _ in range(n):
                g.step(dt, conf=2.0, drag=0.9, fade=0.28, turb=12, tscale=10)
                t += dt
            fr.append(render(g.q, 0.075, size))
    save("Puff", fr)


def jet(name, speed, cone, n, r, dur, total, sigma, seed, rise, fade, tail, drag, size=256, power=1.5, lo=0.25):
    """horizontal jet to the right, the source at 9 % from the left edge, half height"""
    N = 224; g = Gas(N, 144, N, seed); fr = []; t = 0
    S = Shots(g, n, (20, 72, N / 2), (1, 0, 0), speed, cone, r, seed, 0.55, dur, tail, lo)
    for f in range(64):
        T1 = total * ((f + 1) / 64) ** power
        m = max(1, int(math.ceil((T1 - t) / 0.014))); dt = (T1 - t) / m
        for _ in range(m):
            S.step(t, dt, drag, 0); g.q[0].clamp_(0, 2.5)
            g.step(dt, buoy=rise, conf=2.2, drag=0.9, cool=1.2, fade=fade * (1.0 if t > dur else 0.2), turb=13, tscale=9)
            t += dt
        fr.append(render(g.q, sigma, size))
    save(name, fr)


def flame(size=256):
    """fire of burning logs, a loop of 64 frames (30 per second). A: alpha = heat column, B alpha = heat; RGB unused light"""
    N = 192; NY = 112; g = Gas(N, NY, N, 7, floor=True)
    g.q = torch.zeros(3, *g.n, device=D)          # smoke, heat, fuel
    cx, cy = N / 2, NY / 2
    rr = ((g.x - cx) / 24) ** 2 + ((g.y - cy) / 15) ** 2
    base = torch.exp(-rr ** 1.5) * torch.exp(-((g.z - 9 - 7 * torch.exp(-rr)) / 4) ** 2)          # a low dome of burning wood
    fr = []; dt = 1 / 90; ov = 16; frames = []
    n1, n2 = g.noise(10)[0], g.noise(10)[1]
    for s in range(3 * (64 + ov + 60)):
        ph = s * dt * 3.2
        nn = 0.6 * (n1 * math.cos(ph) + n2 * math.sin(ph)) + 0.7 * (torch.roll(n1, 13, 2) * math.sin(ph * 1.7) + torch.roll(n2, 7, 2) * math.cos(ph * 2.3))
        fuel = (base * (0.45 + 0.8 * nn)).clamp(0, 1.2)
        g.q[2] = torch.maximum(g.q[2], fuel); g.q[1] = torch.maximum(g.q[1], fuel * 0.8)
        g.v[2] += fuel * 260 * dt
        # burning: fuel turns to heat over ~0.3 s
        burn = g.q[2] * (1 - math.exp(-2.3 * dt)); g.q[2] -= burn; g.q[1] += burn * 1.5; g.q[0] += burn
        g.q[1] -= (0.75 + 2.2 * g.q[1] ** 2) * dt * 1.0; g.q[1].clamp_(0, 2)
        g.step(dt, buoy=620, conf=3.0, drag=0.7, fade=2.0, turb=22, tscale=9)
        if s >= 180 and s % 3 == 0:
            h = g.q[1]
            e = (h - 0.12).clamp(min=0) ** 1.6
            c0, c1 = int(N / 2 - 64), int(N / 2 + 64); im = emission(e[4:132, :, c0:c1], g.q[2][4:132, :, c0:c1], size); frames.append(im)
    frames = frames[:64 + ov]
    print("flame peak", max(f[0].max() for f in frames))
    pk = np.percentile(np.stack([f[0] for f in frames]), 99.7)
    out = []
    for i in range(64):
        f = frames[i + 0]
        if i >= 64 - 0: pass
        h, fu = f
        if i < ov:                 # blend the start with what follows the end: seamless loop
            k = (i + 0.5) / ov; h2, fu2 = frames[64 + i]; h = h * k + h2 * (1 - k); fu = fu * k + fu2 * (1 - k)
        h = np.clip(h / pk, 0, 1); fu = np.clip(fu / 14, 0, 1)
        im = np.zeros((size, size, 8), np.float32); im[..., 0] = h; im[..., 1] = fu; im[..., 3] = np.clip(h * 2.2, 0, 1); im[..., 7] = h
        out.append(im)
    s = size; A = np.zeros((8 * s, 8 * s, 3), np.float32)
    k = np.clip(np.minimum(np.arange(s), np.arange(s)[::-1]) / 12.0, 0, 1); k = k[:, None] * k[None]; k = k * np.clip((s - 1 - np.arange(s)) / 26.0, 0, 1)[:, None] ** 0.7
    for i, f in enumerate(out):
        A[(i // 8) * s:(i // 8 + 1) * s, (i % 8) * s:(i % 8 + 1) * s, 0] = f[..., 0] * k
        A[(i // 8) * s:(i // 8 + 1) * s, (i % 8) * s:(i % 8 + 1) * s, 1] = f[..., 1] * k
    cv2.imwrite(str(ROOT / "Source_Assets/fx/T_Flame_M.png"), (A[..., ::-1] ** 0.5 * 255 + .5).astype(np.uint8))
    h = A[..., 0]; col = np.stack([h ** 0.8 * 2.4, h ** 1.5 * 1.5, h ** 2.8 * 0.8], -1) + np.stack([0 * h, .1 * A[..., 1], .5 * A[..., 1]], -1) * (h < .5)[..., None] * .4
    (ROOT / "Work/fx/sim").mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(ROOT / "Work/fx/sim/Flame.png"), (np.clip(1 - np.exp(-col * 1.4), 0, 1)[::2, ::2, ::-1] ** (1 / 2.2) * 255).astype(np.uint8))
    print("Flame saved")


ALL = {"burst": burst, "puff": puff,
       "breath": lambda: jet("Breath", 270, 16, 170, 4.0, 0.7, 3.0, 0.06, 8, 22, 0.95, 0.42, 1.5, lo=0.35),
       "muzzle": lambda: jet("Muzzle", 900, 17, 70, 5.0, 0.04, 1.8, 0.10, 9, 25, 1.1, 0.25, 4.5, power=2.0),
       "flame": flame}
if __name__ == "__main__":
    for n in sys.argv[1:]:
        t0 = time.time(); ALL[n](); print(n, f"{time.time()-t0:.0f} s, peak {torch.cuda.max_memory_allocated()/1e9:.2f} GB", flush=True)
