"""The world around the landscape: twin peaks at 3 m, a ring at 8 m, the horizon at 32 m. Meshes, textures, far forest.

    python Assets/terrain/farworld.py            needs Assets/build/terrain/height_f32.npy of worldgen.py
"""
import argparse
import json
import sys

from worldgen import *
import erosion

sys.path.insert(0, str(ROOT / "Tools"))

GRIDS = dict(peaks=(1984.0, 5344.0, -2016.0, 2016.0, 3.0), mid=(-4096.0, 6400.0, -5120.0, 5120.0, 8.0), far=(-12288.0, 12288.0, -12288.0, 12288.0, 32.0))
TREELINE, SNOWLINE = 455.0, 520.0


def edge_w(X, Y, g, band):
    """0 at the border of a grid, 1 inside."""
    x0, x1, y0, y1, _ = g
    d = torch.minimum(torch.minimum(X - x0, x1 - X), torch.minimum(Y - y0, y1 - Y))
    return sstep(0, band, d)


def to_landscape(h, X, Y, land, band=420.0):
    """Outside the landscape the heights grow out of its border."""
    cx, cy = X.clamp(-HALF, HALF), Y.clamp(-HALF, HALF)
    d = torch.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
    # blur along the border grows with the distance, so that the seam does not smear
    e0 = sample(land, -HALF, -HALF, 4.0, cx, cy)
    ls = gauss(land, 12)
    e = lerp(e0, sample(ls, -HALF, -HALF, 4.0, cx, cy), sstep(0, 80, d))
    w = sstep(band, 0, d)
    return torch.where(d <= 0, e0, lerp(h, e, w))


def skyline_target():
    s = json.loads((Path(__file__).parent / "skyline.json").read_text())
    p = np.array(s["pts"], float)
    f = s["w"] / 2 / math.tan(math.radians(s["fov"] / 2)); a = math.radians(s["pitch"])
    u, v = (p[:, 0] - s["w"] / 2) / f, -(p[:, 1] - s["h"] / 2) / f
    dx, dz = math.cos(a) - v * math.sin(a), math.sin(a) + v * math.cos(a)
    return np.arctan2(u, dx), dz / np.hypot(dx, u)             # azimuth, tangent of the elevation


def fit_skyline(h, X, Y, rounds=4):
    """Scale the radial profiles seen from the Style 01 eye until the skyline is that of the picture."""
    az_t, el_t = skyline_target()
    ex, ey, ez = LO.EYE
    az = torch.atan2(Y - ey, X - ex); r = torch.sqrt((X - ex) ** 2 + (Y - ey) ** 2)
    n = 1400
    a0, a1 = az_t[0], az_t[-1]
    ax = np.linspace(a0, a1, n)
    ra = torch.arange(3150.0, 4650.0, 2.0, device=DEV)[None, :]
    A = T(ax)[:, None]
    rx, ry = ex + torch.cos(A) * ra, ey + torch.sin(A) * ra
    x0, y0, st = float(X[0, 0]), float(Y[0, 0]), float(X[0, 1] - X[0, 0])
    err = None
    for it in range(rounds):
        el = (h - ez) / r
        c = ((sample(h, x0, y0, st, rx, ry) - ez) / ra).amax(1).cpu().numpy()
        tgt = np.interp(ax, az_t, el_t)
        err = np.abs(np.degrees(np.arctan(c) - np.arctan(tgt)))
        say(f"skyline round {it}: mean error {err.mean():.3f} deg, max {err.max():.3f}")
        dif = np.clip(tgt - c, -0.03, 0.03)
        cw = np.convolve(np.pad(dif, 2, mode="edge"), np.array([1, 2, 3, 2, 1]) / 9, "valid"); dif = cw
        ker = np.hanning(61); ker /= ker.sum()
        lowf = np.convolve(np.pad(dif, 30, mode="edge"), ker, "valid")
        f = ((az - a0) / (a1 - a0) * (n - 1)).clamp(0, n - 1.001); i = f.long(); t = f - i
        lut = lambda v: lerp(T(v)[i], T(v)[i + 1], t)
        crest = lut(tgt)                                              # closeness to the skyline decides how sharp the correction may be
        near = sstep(0.030, 0.0, crest - el)
        broad = sstep(3500, 4250, X) * sstep(5344, 4900, X)
        side = sstep(-0.05, 0.02, az - a0) * sstep(-0.05, 0.02, a1 - az)
        h = h + r * broad * side * lerp(lut(lowf), lut(dif), near)
    return h, err


# Landmarks of the skyline: x in Assets/terrain/peaks_ref.png (= References/world/peaks_front_v1.png) <-> x in the doubled crop of Style/01.png (layout.CREST).
MARKS = np.array([(-40, 75), (0, 98), (170, 195), (310, 262), (385, 320), (590, 430), (665, 478), (745, 522), (800, 546), (870, 590), (1040, 690), (1190, 795), (1395, 915),
                  (1540, 998), (1635, 1055), (1900, 1230), (2048, 1318)], float)


class Photo:
    """The telephoto reference laid over the mountain from the Style 01 eye: where old snow lies and where the rock has cracks."""

    def __init__(self):
        from PIL import Image
        from scipy.ndimage import gaussian_filter, median_filter
        a = np.asarray(Image.open(ROOT / "Assets/terrain/peaks_ref.png").convert("RGB")).astype(np.float32)
        L = a @ np.array([.3, .59, .11], np.float32)
        warm = a[..., 0] - a[..., 2]
        # skyline: automatic where the sky is plain blue, by hand where clouds touch the crest
        G = gaussian_filter(L, 1.0)
        sk = np.full(2048, np.nan)
        for x in list(range(0, 800)) + list(range(1190, 1640)):
            for y in range(70, 520):
                if G[y, x] < 140 and G[y + 4:y + 20, x].mean() < 150:
                    sk[x] = y
                    break
        hand = np.array([(795, 240), (830, 265), (870, 270), (900, 285), (940, 318), (1000, 350), (1050, 385), (1120, 425), (1190, 441)])
        x = np.arange(795, 1190); sk[795:1190] = np.interp(x, hand[:, 0], hand[:, 1])
        hand = np.array([(1635, 235), (1700, 278), (1790, 345), (1900, 395), (1980, 430), (2048, 455)])
        x = np.arange(1636, 2048); sk[1636:] = np.interp(x, hand[:, 0], hand[:, 1])
        g = np.isfinite(sk); sk = np.interp(np.arange(2048), np.flatnonzero(g), sk[g])
        self.sk = median_filter(sk, 9)
        yy = np.arange(a.shape[0])[:, None]
        snow = (L > 158) & (warm < 14) & (yy > self.sk[None] + 3) & (yy < 730)
        self.snow = T(gaussian_filter(snow.astype(np.float32), 0.8))
        line = np.array([(0, 655), (120, 610), (230, 530), (380, 512), (440, 570), (480, 645), (740, 638), (830, 640), (930, 680), (1060, 738), (1150, 742),
                         (1290, 700), (1400, 645), (1550, 585), (1700, 535), (1860, 492), (2048, 482)], float)     # upper edge of the closed forest
        self.wood = T(np.clip((yy - np.interp(np.arange(2048), line[:, 0], line[:, 1])[None]) / 24 + 0.5, 0, 1).astype(np.float32))
        hp = gaussian_filter(L, 1.2) - gaussian_filter(L, 16)
        sd = np.sqrt(gaussian_filter(hp ** 2, 40)) + 4
        hp = np.clip(hp / sd, -2.2, 2.0) * (1 - np.clip(gaussian_filter(snow.astype(np.float32), 5) * 2.5, 0, 1))
        self.crack = T(hp)
        az_t, el_t = skyline_target()
        self.az_t, self.el_t = az_t, el_t

    def coords(self, h, X, Y, x_from=3250):
        """Photo pixel for every point of the terrain, and how much the photo can be trusted there (seen, inside the frame)."""
        ex, ey, ez = LO.EYE
        dx, dy, dz = X - ex, Y - ey, h - ez
        f = 836 / math.tan(math.radians(31)); a = math.radians(-4.6)
        fw = dx * math.cos(a) + dz * math.sin(a); up = -dx * math.sin(a) + dz * math.cos(a)
        cx = (836 + f * dy / fw - 490) * 2; cy = (470.5 - f * up / fw) * 2
        lin = np.linspace(-200, 1700, 3801)
        u_l = np.interp(lin, MARKS[:, 1], MARKS[:, 0])
        s = json.loads((Path(__file__).parent / "skyline.json").read_text())["pts"]
        s = np.array(s, float)
        sky_c = np.interp(lin, (s[:, 0] - 490) * 2, s[:, 1] * 2)
        sky_p = np.interp(u_l, np.arange(2048), self.sk)
        q = ((cx + 200) * 2).clamp(0, 3799.99); i = q.long(); t = q - i
        lut = lambda v: lerp(T(v)[i], T(v)[i + 1], t)
        u = lut(u_l); v = lut(sky_p) + (cy - lut(sky_c)) * 1.70
        ok = sstep(100, 180, cx) * sstep(1316, 1290, cx) * sstep(735, 690, v) * sstep(x_from, x_from + 150, X)
        # hidden from the eye: compare with the running maximum of the elevation along the ray
        A = torch.linspace(-0.35, 0.35, 1800, device=DEV)[:, None]; R = torch.arange(2000.0, 4900.0, 3.0, device=DEV)[None, :]
        st = float(X[0, 1] - X[0, 0])
        e = (sample(h, float(X[0, 0]), float(Y[0, 0]), st, ex + torch.cos(A) * R, ey + torch.sin(A) * R) - ez) / R
        m = torch.cummax(e, 1)[0]
        az = torch.atan2(dy, dx); r = torch.sqrt(dx * dx + dy * dy)
        run = sample(m, 2000.0, -0.35, 1.0, 2000 + (r - 2000) / 3.0, -0.35 + (az + 0.35) / (0.70 / 1799))
        ok = ok * sstep(0.010, 0.002, run - dz / r)
        return u, v, ok

    def look(self, img, u, v):
        return sample(img, 0.0, 0.0, 1.0, u, v)


def mountain_detail(h, X, Y, st):
    """Rock structure: ledges of tilted strata, joints, ribs; only on steep ground above the forest."""
    sl = slope(gauss(h, 9 / st), st)
    rock = sstep(0.55, 0.95, sl) * sstep(330, 480, h)
    # tilted beds: a staircase along the dipping bed coordinate
    c = h + 0.22 * Y - 0.12 * X + 26 * fbm(X, Y, 340, 3, 311)
    per = 23.0
    ph = c / per; k = torch.floor(ph); fr = ph - k
    stair = (k + sstep(0.30, 0.92, fr)) * per - c
    h = h + rock * stair * 0.55 * (0.35 + 0.65 * sstep(-0.3, 0.3, fbm(X, Y, 190, 2, 313)))
    h = h + rock * (fbm(X, Y, 95, 5, 315, ridged=True, gain=0.55) * 17 + fbm(X, Y, 26, 3, 317, ridged=True) * 4.5)
    return h


def build_fields(land1):
    land = T(land1[::4, ::4])
    P = Plan()
    F = {}
    # horizon
    g = GRIDS["far"]; X, Y = grid(*g)
    h = macro(X, Y, P) + fbm(X, Y, 2200, 6, 321, ridged=True) * 190 * sstep(2600, 6000, torch.sqrt(X * X + Y * Y)) + fbm(X, Y, 900, 4, 323) * 40
    h, _ = erosion.stream_power(h, 32.0, 60, 0.05, 0.45, diff=0.05, talus=0.8, refill=0.01)
    F["far"] = h; say("far", float(h.min()), float(h.max()))
    # ring
    g = GRIDS["mid"]; X, Y = grid(*g)
    far = sample(F["far"], -12288.0, -12288.0, 32.0, X, Y, "bicubic")
    dd = torch.sqrt((X - X.clamp(-HALF, HALF)) ** 2 + (Y - Y.clamp(-HALF, HALF)) ** 2)
    h = macro(X, Y, P) + fbm(X, Y, 700, 5, 325) * 45 * sstep(0, 700, dd) + fbm(X, Y, 200, 4, 327) * 10 * sstep(0, 300, dd)
    h = lerp(far, h, edge_w(X, Y, g, 1100.0))
    keep = edge_w(X, Y, g, 200.0) < 0.05
    h, _ = erosion.stream_power(h, 8.0, 70, 0.028, 0.45, diff=0.06, talus=0.85, refill=0.006, fixed=keep, amax=2e6)
    h = lerp(far, h, edge_w(X, Y, g, 500.0))
    h = to_landscape(h, X, Y, land)
    F["mid"] = h; say("mid")
    # peaks
    g = GRIDS["peaks"]; st = g[4]; X, Y = grid(*g)
    mid = sample(F["mid"], GRIDS["mid"][0], GRIDS["mid"][2], 8.0, X, Y, "bicubic")
    dl = (X - HALF).clamp(min=0)
    h = macro(X, Y, P)
    up = sstep(330, 560, h)
    h = h + (1 - up) * sstep(0, 500, dl) * (fbm(X, Y, 330, 4, 331) * 20 + fbm(X, Y, 110, 4, 333) * 4) + up * (fbm(X, Y, 150, 5, 335, ridged=True) * 26)
    h = lerp(mid, h, edge_w(X, Y, g, 600.0))
    h, _ = fit_skyline(h, X, Y, 2)
    keep = edge_w(X, Y, g, 60.0) < 0.05
    hard = (0.45 + 0.9 * sstep(-0.4, 0.4, fbm(X, Y, 120, 3, 337)))
    alp = sstep(400, 540, h)
    h, A = erosion.stream_power(h, st, 90, 0.034, 0.44, diff=lerp(T(0.22), T(0.05), alp), talus=1.45, refill=0.008, fixed=keep, erod=hard * (0.16 + 0.84 * alp), amax=3e5, maxcut=60)
    h = mountain_detail(h, X, Y, st)
    h, A = erosion.stream_power(h, st, 10, 0.022, 0.42, talus=1.7, fixed=keep, erod=hard * alp, amax=1e5)
    # scree: loose material rests at about 36 degrees below the walls
    sl = slope(gauss(h, 5), st)
    h0 = h
    scree_zone = sstep(0.95, 0.6, sl) * sstep(330, 420, h)
    s = h
    for _ in range(60):
        s = erosion.talus_step(s, st, 0.72)
    h = lerp(h, s, scree_zone * 0.85)
    h = lerp(mid, h, edge_w(X, Y, g, 350.0))
    h, err = fit_skyline(h, X, Y, 5)
    F["photo"] = ph = Photo()
    u, v, ok = ph.coords(h, X, Y)
    snow = ph.look(ph.snow, u, v) * ok
    soft = gauss(snow, 3)
    h = lerp(h, gauss(h, 7), (soft * 1.5).clamp(0, 0.92))                 # old snow and scree fans are smooth
    h, err = fit_skyline(h, X, Y, 2)
    u, v, ok = ph.coords(h, X, Y)
    snow = ph.look(ph.snow, u, v) * ok
    h = h + ok * ph.look(ph.crack, u, v) * 2.6 * sstep(0.45, 0.85, slope(gauss(h, 6), st)) + 1.5 * gauss(snow, 1.0)
    h = to_landscape(h, X, Y, land)
    F["peaks"], F["area"] = h, A
    say("peaks", float(h.max()))
    return F


def masks(h, X, Y, st, photo=None):
    """Rock, scree, old snow, forest density, plus a colour for previews."""
    gx, gy = grad(gauss(h, 6 / st), st)
    sl = torch.sqrt(gx * gx + gy * gy)
    slf = slope(gauss(h, 2.2 / st) if st < 6 else h, st)
    n = fbm(X, Y, 180, 4, 341); n2 = fbm(X, Y, 45, 4, 343)
    conc = (gauss(h, 24 / st) - h) / 6                                   # > 0 in hollows
    concL = (gauss(h, 75 / st) - h) / 18
    shade = (gx * 0.75 + gy * 0.45) / (1 + sl)                            # faces the viewer (rises toward +X): snow lasts there
    snow = sstep(0.0, 0.55, 0.9 * conc.clamp(-1, 1.6) + 0.75 * concL.clamp(-1, 1.6) + 0.35 * n2 + 0.25 * n + 0.35 * shade - 0.02 + sstep(480, 640, h) * 0.35)
    snow = snow * sstep(1.15, 0.72, slf) * sstep(SNOWLINE - 110, SNOWLINE + 10, h + 70 * n - (60 if st > 6 else 0))
    if photo is not None:                                                # what the picture shows wins where it can be seen
        u, v, ok = photo.coords(h, X, Y)
        snow = lerp(snow * (0.25 + 0.75 * sstep(0.62, 0.5, slf)), photo.look(photo.snow, u, v), ok)
    forest = sstep(TREELINE + 45, TREELINE - 55, h + 75 * n + 25 * n2 - 60 * concL.clamp(-1, 1)) * sstep(1.05, 0.7, sl)
    glade = sstep(0.18, 0.42, fbm(X, Y, 260, 4, 345)) * 0.55
    if photo is not None:
        u, v, ok = photo.coords(h, X, Y, 2750)
        forest = forest * lerp(torch.ones_like(h), photo.look(photo.wood, u, v) + 0.12 * (n2 > 0.25), ok)
    forest = forest * (1 - snow) * (1 - glade * sstep(120, 330, h))
    rock = sstep(0.62, 0.88, slf + 0.12 * n2) * (1 - snow)
    scree = sstep(0.34, 0.6, sl + 0.1 * n2) * sstep(TREELINE - 90, TREELINE + 50, h + 50 * n) * (1 - rock) * (1 - snow)
    g = 1 - forest
    alp = T([.20, .21, .11]); rk = T([.36, .345, .325]); sc = T([.40, .39, .37]); sn = T([.88, .91, .95]); fr = T([.050, .080, .040])
    tone = (1 + 0.30 * n2 + 0.22 * fbm(X, Y, 14 if st < 6 else 60, 3, 347))[..., None]
    c = alp.expand(h.shape + (3,)) * tone
    c = lerp(c, sc * tone, scree[..., None]); c = lerp(c, rk * tone, rock[..., None])
    c = lerp(c, fr * (1 + 0.35 * n[..., None]), forest[..., None]); c = lerp(c, sn, snow[..., None])
    return dict(rock=rock, scree=scree, snow=snow, forest=forest), c.clamp(0, 1)


def tiles(h, g, cells, step_of, hole, name, tex, lower=None):
    """Regular tiles with skirts. step_of(ix, iy, h_tile) -> 1, 2, 4: grid step of the tile. hole(x, y) -> cells to leave out."""
    from dmesh import save
    x0, x1, y0, y1, st = g
    ny, nx = h.shape
    out = []
    for ty in range(0, ny - 1, cells):
        for tx in range(0, nx - 1, cells):
            ex, ey = min(tx + cells, nx - 1), min(ty + cells, ny - 1)
            H = h[ty:ey + 1, tx:ex + 1]
            k = step_of(x0 + tx * st, y0 + ty * st, H, st)
            ii, jj = np.arange(tx, ex + 1, k), np.arange(ty, ey + 1, k)
            if ii[-1] != ex: ii = np.append(ii, ex)
            if jj[-1] != ey: jj = np.append(jj, ey)
            I, J = np.meshgrid(ii, jj)
            Xm, Ym, Z = x0 + I * st, y0 + J * st, h[J, I].astype(np.float64)
            if lower is not None:
                Z = Z - lower(Xm, Ym)
            m, n = I.shape
            idx = np.arange(m * n).reshape(m, n)
            a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
            keep = ~hole(0.25 * (Xm[:-1, :-1] + Xm[:-1, 1:] + Xm[1:, :-1] + Xm[1:, 1:]), 0.25 * (Ym[:-1, :-1] + Ym[:-1, 1:] + Ym[1:, :-1] + Ym[1:, 1:]))
            if not keep.any():
                continue
            # the shorter diagonal keeps ridges sharp
            dg = (np.abs(Z[:-1, :-1] - Z[1:, 1:]) <= np.abs(Z[:-1, 1:] - Z[1:, :-1]))[..., None]
            t1 = np.where(dg, np.stack([a, b, d], -1), np.stack([a, b, c], -1)); t2 = np.where(dg, np.stack([a, d, c], -1), np.stack([b, d, c], -1))
            tri = np.concatenate([t1[keep], t2[keep]])
            pos = np.stack([Xm, Ym, Z], -1).reshape(-1, 3)
            # skirt around the tile
            rim = np.concatenate([idx[0, :], idx[1:, -1], idx[-1, -2::-1], idx[-2:0:-1, 0]])
            cellrow = np.zeros((m, n), bool); cellrow[:-1, :-1] |= keep; cellrow[:-1, 1:] |= keep; cellrow[1:, :-1] |= keep; cellrow[1:, 1:] |= keep
            low = pos[rim].copy(); low[:, 2] -= 3.0 * k * st + 4
            base = len(pos); r1 = np.roll(np.arange(len(rim)), -1)
            ok = cellrow.reshape(-1)[rim] & cellrow.reshape(-1)[rim[r1]]
            q0, q1, l0, l1 = rim, rim[r1], base + np.arange(len(rim)), base + r1
            sk = np.concatenate([np.stack([q0, q1, l0], -1)[ok], np.stack([q1, l1, l0], -1)[ok]])
            pos = np.concatenate([pos, low]); tri = np.concatenate([tri, sk])
            used = np.zeros(len(pos), bool); used[tri] = True
            re = np.cumsum(used) - 1
            tri = re[tri]; pos = pos[used]
            uv = np.stack([(pos[:, 0] - x0) / (x1 - x0), (pos[:, 1] - y0) / (y1 - y0)], -1)
            gy, gx = np.gradient(h[max(0, ty - 1):ey + 2, max(0, tx - 1):ex + 2], st)
            nz = np.stack([-gx, -gy, np.ones_like(gx)], -1); nz /= np.linalg.norm(nz, axis=-1, keepdims=True)
            iu = np.clip(np.round((pos[:, 0] - x0) / st).astype(int) - max(0, tx - 1), 0, nz.shape[1] - 1)
            iv = np.clip(np.round((pos[:, 1] - y0) / st).astype(int) - max(0, ty - 1), 0, nz.shape[0] - 1)
            f = f"SM_Far_{name}_{tx // cells:02d}_{ty // cells:02d}"
            save(BUILD / "far" / f"{f}.dmesh", pos=pos * 100, nrm=nz[iv, iu], uv0=uv, tri=orient(pos, tri), slots=[tex])
            out.append((f, len(tri), int(k)))
    return out


def orient(p, t):
    """Unreal takes the normal of a triangle as (c - a) x (b - a): the plain cross product of a top face must point down."""
    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    f = n[:, 2] > 1e-6
    t = t.copy(); t[f] = t[f][:, ::-1]
    return t


def textures(F):
    """World-space normal (RGB = XYZ * 0.5 + 0.5) and mask (R rock, G scree, B old snow, A forest)."""
    from PIL import Image
    for k, res in (("peaks", 4096), ("mid", 4096), ("far", 2048)):
        x0, x1, y0, y1, st = GRIDS[k]
        dx, dy = (x1 - x0) / res, (y1 - y0) / res
        N, M = [], []
        ph = F["photo"] if k == "peaks" else None
        hs = gauss(F[k], 0.8)                                 # without it the bicubic patches of the grid show up in the normals
        for a in range(0, res, 512):                          # bands with a margin, the detail is finer than the mesh
            j = torch.arange(a - 8, a + 520, device=DEV); X = (x0 + (torch.arange(-8, res + 8, device=DEV) + 0.5) * dx)[None].expand(len(j), -1)
            Y = (y0 + (j + 0.5) * dy)[:, None].expand(-1, X.shape[1])
            h = sample(hs, x0, y0, st, X, Y, "bicubic")
            sm = lambda v: sample(F[k + "_m"][v], x0, y0, st, X, Y)
            rock = sm("rock"); snow = sm("snow")
            if k == "peaks":
                u, v, ok = [sample(q, x0, y0, st, X, Y) for q in F["photo_uv"]]
                snow = lerp(snow, ph.look(ph.snow, u, v), ok)
                h = h + rock * (0.9 * ok * ph.look(ph.crack, u, v) + 1.3 * fbm(X, Y, 9, 3, 351, ridged=True) + 0.8 * fbm(X, Y, 30, 3, 353)) * (1 - snow)
                h = h + 0.35 * fbm(X, Y, 7, 3, 355) * sm("scree")
            else:
                h = h + rock * fbm(X, Y, 24 if k == "mid" else 90, 4, 357, ridged=True) * (4 if k == "mid" else 18)
            gx = (h[8:-8, 9:-7] - h[8:-8, 7:-9]) / (2 * dx); gy = (h[9:-7, 8:-8] - h[7:-9, 8:-8]) / (2 * dy)
            nz = 1 / torch.sqrt(1 + gx * gx + gy * gy)
            n = torch.stack([-gx * nz, -gy * nz, nz], -1)
            N.append(((n * 0.5 + 0.5) * 255).round().byte().cpu().numpy())
            m = torch.stack([rock * (1 - snow), sm("scree"), snow, sm("forest")], -1)[8:-8, 8:-8]
            M.append((m.clamp(0, 1) * 255).round().byte().cpu().numpy())
        Image.fromarray(np.concatenate(N)).save(BUILD / f"T_Far_{k.title()}_N.png", compress_level=3)
        Image.fromarray(np.concatenate(M), "RGBA").save(BUILD / f"T_Far_{k.title()}_M.png", compress_level=3)
        say("textures", k)


def far_forest(F, land):
    """Trees of the distance: x, y, z (m), scale. Only where some view of the reserve can see them, thinner with the distance."""
    eyes = [(470, -14, 4), (470, 260, 6), (-300, 130, 12), (-1350, -58, 6), (-560, 860, 90), (-1500, 1100, 170), (1400, -700, 40), (1300, 750, 40), (0, -1900, 150),
            (-900, 1800, 150), (900, 1500, 200), (1950, 0, 90), (-1900, 0, 10)]
    rng = np.random.default_rng(77)
    pts = []
    land4 = T(land[::4, ::4])
    for k, cell in (("mid", 7.0), ("peaks", 7.0)):
        x0, x1, y0, y1, st = GRIDS[k]
        nx, ny = int((x1 - x0) / cell), int((y1 - y0) / cell)
        x = x0 + (np.arange(nx)[None] + rng.uniform(0.05, 0.95, (ny, nx))) * cell
        y = y0 + (np.arange(ny)[:, None] + rng.uniform(0.05, 0.95, (ny, nx))) * cell
        keep = (np.maximum(np.abs(x), np.abs(y)) > HALF + 2)
        if k == "mid":
            a = GRIDS["peaks"]; keep &= ~((x > a[0]) & (x < a[1]) & (y > a[2]) & (y < a[3]))
        x, y = x[keep], y[keep]
        r = np.hypot(x - 300, y)
        out = np.maximum(np.abs(x), np.abs(y)) - HALF
        m = (r < 5000)
        x, y, r, out = x[m], y[m], r[m], out[m]
        X, Y = T(x), T(y)
        f = sample(F[k + "_m"]["forest"], x0, y0, st, X, Y).cpu().numpy()
        z = sample(F[k], x0, y0, st, X, Y)
        dens = 0.92 * f * np.interp(r, [2000, 2700, 3600, 5000], [1, .8, .5, .28])
        m = rng.random(len(x)) < dens
        pts.append(np.c_[x, y, z.cpu().numpy(), r][m])
    p = np.concatenate(pts)
    # visible from any eye (tree tops 22 m above the ground, terrain only)
    vis = np.zeros(len(p), bool)
    X, Y, Z = T(p[:, 0]), T(p[:, 1]), T(p[:, 2] + 22)

    def ground(a, b):
        g = sample(F["mid"], GRIDS["mid"][0], GRIDS["mid"][2], 8.0, a, b)
        q = GRIDS["peaks"]; i = (a > q[0]) & (a < q[1]) & (b > q[2]) & (b < q[3])
        g = torch.where(i, sample(F["peaks"], q[0], q[2], 3.0, a, b), g)
        return torch.where((a.abs() < HALF) & (b.abs() < HALF), sample(land4, -HALF, -HALF, 4.0, a, b), g)
    for ex, ey, ez in eyes:
        ok = torch.ones(len(p), dtype=torch.bool, device=DEV)
        for t in np.linspace(0.03, 0.985, 110):
            ok &= ground(ex + (X - ex) * t, ey + (Y - ey) * t) < ez + 1.7 + (Z - ez) * t
        vis |= ok.cpu().numpy()
    p = p[vis]
    hgt = np.interp(p[:, 2], [100, 280, 360, 460], [1.0, 0.8, 0.5, 0.3]) * rng.uniform(0.72, 1.22, len(p))
    q = np.c_[p[:, :3], hgt].astype(np.float32)
    q = q[np.lexsort((q[:, 1] // 256, q[:, 0] // 256))]
    np.save(BUILD / "far_forest.npy", q)
    say("far forest", len(q), "trees of", len(vis))


def manifest(names):
    """Assets/terrain/import.json: maps of the landscape. The far world is imported by the owner of the ground (Assets/ground/import_far.json)."""
    B = "Assets/build/terrain/"
    A = [dict(type="texture", src=B + "T_Land_N.png", path="/Game/World/T_Land_N", kind="normal", wrap="clamp"),
         dict(type="texture", src=B + "T_Land_SplatA.png", path="/Game/World/T_Land_SplatA", kind="masksbc7", wrap="clamp"),
         dict(type="texture", src=B + "T_Land_SplatB.png", path="/Game/World/T_Land_SplatB", kind="masksbc7", wrap="clamp")]
    (ROOT / "Assets/terrain/import.json").write_text(json.dumps(dict(assets=A), indent=1))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--nomesh", action="store_true")
    a = ap.parse_args()
    land = np.load(BUILD / "height_f32.npy")
    with torch.no_grad():
        F = build_fields(land)
        out = {}
        for k in ("peaks", "mid", "far"):
            X, Y = grid(*GRIDS[k])
            m, c = masks(F[k], X, Y, GRIDS[k][4], F["photo"] if k == "peaks" else None)
            F[k + "_m"] = m
            if k == "peaks":
                F["photo_uv"] = F["photo"].coords(F[k], X, Y)
            out[k] = F[k].cpu().numpy(); out[k + "_g"] = np.array([GRIDS[k][0], GRIDS[k][2], GRIDS[k][4]])
            out[k + "_rgb"] = (c * 255).byte().cpu().numpy(); out[k + "_forest"] = (m["forest"].clamp(0, 1) * 255).byte().cpu().numpy()
        np.savez(BUILD / "far_fields.npz", **out)
        say("fields saved, GPU peak MB", torch.cuda.max_memory_allocated() // 2 ** 20)
        if a.nomesh:
            return
        textures(F)
        far_forest(F, land)
    (BUILD / "far").mkdir(exist_ok=True)
    for f in (BUILD / "far").glob("*.dmesh"):
        f.unlink()
    e = 40.0                                                       # overlap under the landscape
    in_land = lambda x, y: np.maximum(np.abs(x), np.abs(y)) < HALF - e
    under = lambda x, y: 0.35 * (np.maximum(np.abs(x), np.abs(y)) < HALF + 1) + 3.0 * sstep(0, 24, HALF - np.maximum(np.abs(x), np.abs(y)))
    p, q = GRIDS["peaks"], GRIDS["mid"]
    in_p = lambda x, y: (x > p[0]) & (x < p[1]) & (y > p[2]) & (y < p[3])
    in_m = lambda x, y: (x > q[0]) & (x < q[1]) & (y > q[2]) & (y < q[3])
    T1 = tiles(out["peaks"], p, 224, lambda x, y, H, st: 4 if x > 4900 else (1 if H.max() > 470 else 2), in_land, "Peaks", "peaks", under)
    T2 = tiles(out["mid"], q, 164, lambda x, y, H, st: 1, lambda x, y: in_land(x, y) | in_p(x, y), "Mid", "mid", under)
    T3 = tiles(out["far"], GRIDS["far"], 192, lambda x, y, H, st: 1, in_m, "Far", "far")
    al = T1 + T2 + T3
    say("meshes", len(al), "triangles", sum(t[1] for t in al), [sum(t[1] for t in z) for z in (T1, T2, T3)])
    (BUILD / "far" / "tiles.json").write_text(json.dumps([dict(name=n, tris=t, set=n.split("_")[2]) for n, t, _ in al], indent=0))
    manifest([t[0] for t in al])


if __name__ == "__main__":
    main()
