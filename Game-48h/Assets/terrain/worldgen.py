"""Relief and all map layers of the reserve.

    python Assets/terrain/worldgen.py            full run (writes DinoHunter/Content/WorldData and Assets/build/terrain)
    python Assets/terrain/worldgen.py --fast     2 m heights, no output into the project, for iteration (goes to _scratch/terrain/fast)
    python Assets/terrain/worldgen.py --noerode  without erosion
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).parent))
import layout as LO
from tg import *

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "DinoHunter/Content/WorldData"
BUILD = ROOT / "Assets/build/terrain"
H_SCALE, H_OFFSET = 0.78125, -10600.0     # cm = raw * scale + offset; the landscape actor is at Z = +15000 with ScaleZ 100
SURF = dict(ForestFloor=0, Mud=1, Grass=2, Gravel=3, Rock=4, Moss=5, Sand=6)
t0 = time.time()


def say(*a):
    mb = torch.cuda.max_memory_allocated() // 2 ** 20 if DEV == "cuda" else 0
    line = f"[{time.time() - t0:6.1f}s {mb} MB] " + " ".join(map(str, a))
    try:
        print(line, flush=True)
    except OSError:                       # the guard sometimes hands over a dead stdout
        pass
    with open(ROOT / "_scratch/terrain/progress.log", "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + line + "\n")
    if mb:
        torch.cuda.reset_peak_memory_stats()


# ---------------------------------------------------------------- macro shape, valid out to 12 km

class Plan:
    """Lines of the layout, resampled, with river levels."""

    def __init__(self):
        r = catmull(LO.RIVER, 5.0)
        self.river = r[:, :2]
        self.rs = arclen(r)
        self.rw = r[:, 2]
        s_out = self.rs[np.argmin(np.hypot(r[:, 0] - 470, r[:, 1] - 262))]
        # Gentle river with pools and riffles: level 0 in the outlet.
        s = np.maximum(self.rs - s_out, 0)
        fall = 0.0009 + 0.0016 * (0.5 + 0.5 * np.sin(s / 41.0 + 0.8 * np.sin(s / 97.0))) ** 3
        fall *= sstep(0, 40, s)
        self.rl = -np.concatenate([[0], np.cumsum(0.5 * (fall[1:] + fall[:-1]) * np.diff(self.rs))])
        self.s_out = s_out
        t = np.gradient(self.river, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        self.rt = t
        a = np.unwrap(np.arctan2(t[:, 1], t[:, 0]))
        k = np.gradient(a, self.rs)
        k = np.convolve(np.pad(k, 6, mode="edge"), np.ones(13) / 13, "valid")
        self.rk = k                       # signed curvature, + = turns right (+Y side is the right side for +X travel)
        self.lake = catmull(LO.LAKE, 5.0, closed=True)[:-1, :2]
        self.belt = np.interp(self.rs, *np.array(LO.BELT, float).T)


def ridge_drop(X, Y, q, s0, s1, L, extra=None):
    """Upper envelope of tents hanging on a polyline q (x, y, z)."""
    h = torch.full(X.shape, -1e4, device=DEV)
    for i in range(len(q) - 1):
        ax, ay, az = q[i]; bx, by, bz = q[i + 1] - q[i]
        t = (((X - ax) * bx + (Y - ay) * by) / (bx * bx + by * by)).clamp(0, 1)
        d = torch.sqrt((X - ax - t * bx) ** 2 + (Y - ay - t * by) ** 2)
        h = torch.maximum(h, az + t * bz - s1 * d - (s0 - s1) * L * (1 - torch.exp(-d / L)))
    return h


def massif(X, Y, detail=True):
    """The twin peaks and the forested hills before them, from the drawing over Style/01.png."""
    # warped plan so that ribs are not straight
    w1, w2 = fbm(X, Y, 260, 4, 301), fbm(X, Y, 260, 4, 303)
    Xw, Yw = X + 34 * w1, Y + 34 * w2
    r = ridge_drop(Xw, Yw, LO.img_to_world(LO.CREST), 1.55, 0.60, 130)
    for sp in LO.SPURS:
        r = smax(r, ridge_drop(Xw, Yw, LO.img_to_world(sp), 1.30, 0.62, 90), 7.0)
    b = torch.full(X.shape, -1e4, device=DEV)
    for pts, s in LO.HILLS:
        q = catmull(LO.img_to_world(pts), 90.0)
        q[:, 2] -= 18
        b = smax(b, ridge_drop(X + 60 * w1, Y + 60 * w2, q, 0.12, s, 160), 14.0)
    return r, b


def macro(X, Y, P):
    """Smooth big forms: valley floor from distance to the river and lake, plus ridges. Works on any grid up to 12 km."""
    # Axis of the valley = river, lake, then up toward the saddle.
    axis = np.array([(-12500, -500, -30), (-6000, 200, -14), (-2160, 0, -4.5), (-1300, -30, -3), (-600, 20, -1.5), (-250, 300, -.8), (480, 260, 0), (1000, 0, 0),
                     (1500, 0, 0), (2400, 0, 0), (9000, 0, 0)], float)
    q = catmull(axis, 60.0)
    d2 = torch.full(X.shape, 1e12, device=DEV)
    zf = torch.zeros(X.shape, device=DEV)
    for i in range(len(q) - 1):
        ax, ay, az = q[i]; bx, by, bz = q[i + 1] - q[i]
        t = (((X - ax) * bx + (Y - ay) * by) / (bx * bx + by * by)).clamp(0, 1)
        dd = (X - ax - t * bx) ** 2 + (Y - ay - t * by) ** 2
        m = dd < d2
        zf = torch.where(m, az + t * bz, zf); d2 = torch.minimum(d2, dd)
    d = torch.sqrt(d2)
    from scipy.interpolate import PchipInterpolator
    up = PchipInterpolator([-20000, 1500, 2100, 2500, 3000, 3450, 3800, 4200, 4700, 5600, 7000, 20000], [0, 0, 42, 92, 186, 292, 398, 484, 505, 340, 190, 150])
    lx = np.linspace(-13000, 13000, 5201)
    f = ((X + 13000) / 5.0).clamp(0, 5199.99); i = f.long()
    lut = T(up(lx))
    floor = zf + lerp(lut[i], lut[i + 1], f - i) * (0.34 + 0.66 * sstep(2300, 950, (Y - 60).abs() + 60 * fbm(X, Y, 500, 2, 305))) + 3.0 + 0.010 * d + 34 * sstep(250, 2200, d)
    h = floor
    for pts, w, pw in LO.RIDGES:
        q = catmull(pts, 80.0)
        best = torch.full(X.shape, 1e12, device=DEV); cz = torch.zeros(X.shape, device=DEV)
        for i in range(len(q) - 1):
            ax, ay, az = q[i]; bx, by, bz = q[i + 1] - q[i]
            t = (((X - ax) * bx + (Y - ay) * by) / (bx * bx + by * by)).clamp(0, 1)
            dd = (X - ax - t * bx) ** 2 + (Y - ay - t * by) ** 2
            m = dd < best
            cz = torch.where(m, az + t * bz, cz); best = torch.minimum(best, dd)
        r = torch.sqrt(best) / w
        prof = torch.exp(-(r * 1.35) ** pw * 1.25)
        h = smax(h, floor + (cz - floor).clamp(min=0) * prof, 25.0)
    r, b = massif(X, Y)
    return smax(smax(h, b, 22.0), r, 12.0)


# ---------------------------------------------------------------- the playable landscape

def f_s(q):
    return arclen(q)


class Land:
    def __init__(self, step, P, erode=True):
        self.step, self.P = step, P
        self.n = int(round(2 * HALF / step)) + 1
        self.X, self.Y = grid(-HALF, HALF, -HALF, HALF, step)
        self.k4 = int(round(4 / step))
        self.erode = erode

    def up(self, a4):
        return upsample(a4, self.k4)

    def coarse(self):
        """4 m grid: macro, hills, lake distance, erosion."""
        P = self.P
        X, Y = grid(-HALF, HALF, -HALF, HALF, 4.0)
        h = macro(X, Y, P)
        self.lake4 = polygon_sdf(P.lake, -HALF, -HALF, 4.0, X.shape)
        rf = PolyField(P.river, -HALF, -HALF, 4.0, X.shape, 700.0, group=24)
        self.rd4 = rf.d.clamp(max=700)
        self.wl4 = rf.along(P.rl, P.rs)
        far = torch.minimum(self.lake4.clamp(min=0), self.rd4)
        wild = sstep(60, 420, far)
        low = self.wl4.clamp(max=0) + 2.0 + 0.03 * far
        h = low + (h - low) * (0.04 + 0.96 * sstep(-40, 620, far))
        self.pad4 = torch.zeros_like(h)
        for x, y, z, rx, ry, a in LO.PADS:
            c, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
            u, v = (X - x) * c + (Y - y) * s_, -(X - x) * s_ + (Y - y) * c
            pw = torch.exp(-((u / rx) ** 2 + (v / ry) ** 2) ** 1.5)
            h = lerp(h, torch.full_like(h, z), pw)
            self.pad4 = torch.maximum(self.pad4, pw)
        n = fbm(X, Y, 560, 3, 11) * 46 * sstep(120, 900, far) + fbm(X, Y, 210, 4, 23) * 15 * wild + fbm(X, Y, 90, 3, 31, ridged=True) * 2.2 * wild
        h = h + n
        for S in LO.STREAMS:                                         # shallow valleys that gather the forest streams
            q = catmull(S["pts"], 12.0)
            f = PolyField(q, -HALF, -HALF, 4.0, X.shape, 170.0)
            z = gauss(h, 12)
            z = np.minimum.accumulate(sample(z, -HALF, -HALF, 4.0, T(q[:, 0]), T(q[:, 1])).cpu().numpy() - 2.0)
            v = f.along(z, f_s(q)) - 2.5 + 0.11 * (f.d - 8).clamp(min=0) + 0.0011 * (f.d - 8).clamp(min=0) ** 2
            h = lerp(h, smin(h, v, 3.0), sstep(168, 90, f.d))
        if self.erode:
            import erosion
            h = erosion.landscape(h, X, Y, self)
        self.h4 = h
        return h

    def relief(self):
        P, X, Y, st = self.P, self.X, self.Y, self.step
        h = self.up(self.h4)
        L = self.up(self.lake4)
        # rock benches: here and there the slope breaks into steps with small cliffs
        far = torch.minimum(L.clamp(min=0), self.up(self.rd4))
        g = sstep(0.16, 0.34, fbm(X, Y, 230, 3, 47)) * self.up(sstep(0.20, 0.32, slope(gauss(self.h4, 6), 4.0))) * sstep(140, 320, far)
        c = h + 16 * fbm(X, Y, 170, 3, 48)
        ph = c / 13.0; k = torch.floor(ph); fr = ph - k
        h = h + g * 0.85 * ((k + sstep(0.40 + 0.0 * fr, 0.40 + 0.26, fr) * 0.86 + 0.14 * fr) * 13.0 - c)
        del far, g, c, ph, k, fr
        # Shoreline with small coves and noses; calm at the main cove so that Style 01 keeps its foreground.
        calm = sstep(60, 170, torch.sqrt((X - 515) ** 2 + (Y - 5) ** 2))
        L = L + ((fbm(X, Y, 80, 3, 41) * 20 + fbm(X, Y, 230, 2, 45) * 62) * calm + fbm(X, Y, 14, 3, 43) * 1.6) * sstep(170, 30, L.abs())
        self.L = L
        del calm
        rf = PolyField(P.river, -HALF, -HALF, st, X.shape, 190.0)
        self.rf = rf
        self.sd, self.sw = torch.full(h.shape, 1e6, device=DEV), torch.ones_like(h)
        rd, side = rf.d, rf.side
        wl = torch.where(rd < 1e5, rf.along(P.rl, P.rs), self.up(self.wl4))
        self.wl = wl
        w2 = rf.along(P.rw, P.rs) * 0.5 * (1 + 0.42 * fbm(X, Y, 48, 2, 69) + 0.10 * fbm(X, Y, 12, 2, 70))
        kap = rf.along(P.rk, P.rs)
        belt = rf.along(P.belt, P.rs)
        outer = (-side * kap * 90).clamp(-1, 1)                       # +1 on the outside of a bend
        # --- valley floor: flood plain, then up to the eroded land
        fpn = fbm(X, Y, 46, 3, 51)
        plain = wl + 1.25 + 0.45 * fpn + 0.004 * rd
        # low terrace step 2-3 m, 60-140 m from the river
        ter = (78 + 60 * fbm(X, Y, 260, 2, 53) + 0.35 * belt).clamp(40, 104)
        ter = lerp(ter, 0.45 * belt + 24, sstep(0.15, 0.6, self.up(self.pad4)))
        h = torch.maximum(h, wl + 1.6)
        h = lerp(plain, h, sstep(0.25, 1.0, (rd - ter * 0.8) / (ter * 0.9)))
        del plain, fpn, ter, kap
        # --- lake shore on the land side
        ln = fbm(X, Y, 38, 3, 57)
        shore = 0.07 * L.clamp(0, 4) + 0.10 * (L - 4).clamp(0, 5) + 0.035 * (L - 9).clamp(min=0) + 0.18 * ln * sstep(2, 14, L)
        h = lerp(shore, h, sstep(8, 95, L))
        self.shape_meadows(h)
        h = self.h_tmp
        del self.h_tmp, shore, ln
        # --- lake bed
        dl = (-L).clamp(min=0)
        shelf = 26 + 16 * fbm(X, Y, 150, 2, 61)
        bed = 0.045 * torch.minimum(dl, shelf) + 0.16 * (dl - shelf).clamp(0, 70) + 0.05 * (dl - shelf - 70).clamp(0, 220) + 0.10 * fbm(X, Y, 11, 3, 63) * sstep(1, 10, dl)
        cove = torch.exp(-(((X - 535) / 75) ** 2 + ((Y + 25) / 85) ** 2) ** 2)
        bar = torch.exp(-(((X - 545) / 13) ** 2 + ((Y + 34) / 30) ** 2))
        bedc = 0.034 * dl.clamp(max=17) + 0.006 * (dl - 17).clamp(min=0) - 0.36 * bar + 0.07 * fbm(X, Y, 7, 3, 65) * sstep(1, 6, dl)
        bed = lerp(bed, bedc.clamp(min=0.02), cove)
        h = torch.where(L < 0, -bed, h)
        del dl, shelf, bed, cove, bar, bedc
        # --- river: active belt of gravel, side channels, main channel
        be = lerp(belt, w2 + 1.5, sstep(0.15, 0.8, outer))            # cut bank outside, wide bar inside
        bn = fbm(X, Y, 23, 3, 71)
        bar_h = wl + 0.12 + (0.62 + 0.45 * bn) * sstep(0, 1, (rd - w2) / (belt - w2).clamp(min=4)) + 0.10 * fbm(X, Y, 6, 2, 73)
        be = be + 4 * fbm(X, Y, 17, 2, 75)
        near03 = sstep(46, 26, torch.sqrt((X + 1348) ** 2 + (Y + 62) ** 2))
        be = lerp(be, w2 + 2.2 + 0.8 * fbm(X, Y, 8, 2, 76), near03)
        for pts, w, dp in LO.PONDS:
            f = PolyField(catmull(pts, 4.0), -HALF, -HALF, st, X.shape, 95.0)
            v = wl + 0.35 + 0.035 * (f.d - w * 0.5).clamp(min=0) + 0.0009 * f.d.clamp(max=95) ** 2
            h = torch.where(f.d < 94, lerp(h, smin(h, v, 0.5), sstep(94, 55, f.d)), h)
            del f, v
        be = gauss(be, 7 / st)                                       # the nearest point jumps on the inside of bends
        edge = sstep(-1.0, 1.0, (rd - be) / lerp(5.0, 1.1, sstep(0.0, 0.7, outer)))
        inriver = (rd < 185) & (L > -40)
        hr = lerp(bar_h, torch.maximum(h, wl + 0.75), edge)
        # side channels and ponds as distance ratios
        self.side = []
        for s0, s1, off, w, rel in LO.BRAIDS:
            i = (P.rs - P.s_out >= s0) & (P.rs - P.s_out <= s1)
            if i.sum() < 8:
                continue
            c, tt, ss = P.river[i], P.rt[i], P.rs[i] - P.s_out
            t = (ss - s0) / (s1 - s0)
            o = off * np.sin(np.pi * t) ** 0.6 * (1 + 0.20 * np.sin(ss / 17.0 + off))
            self.side.append((resample(np.stack([c[:, 0] - tt[:, 1] * o, c[:, 1] + tt[:, 0] * o], 1), 4.0), w, 0.55 * rel, True))
        for pts, w, dp in LO.PONDS:
            self.side.append((catmull(pts, 4.0), w, dp, False))
        away = (rd - w2).clamp(min=0)
        mm = torch.full_like(rd, 9.0); mdp = torch.zeros_like(rd)         # nearest side channel: distance ratio, depth (minus = pond)
        wob = 1 / (1 + 0.38 * fbm(X, Y, 19, 2, 79))
        for q, w, dp, runs in self.side:
            f = PolyField(q, -HALF, -HALF, st, X.shape, w + 14)
            away = torch.minimum(away, (f.d - w * 0.5).clamp(min=0))
            r = f.d * wob / (w * 0.5); near = r < mm
            mdp = torch.where(near, torch.full_like(rd, dp if runs else -dp), mdp); mm = torch.where(near, r, mm)
            del f, r, near
        del wob
        # islands: high, overgrown parts of the bars away from the channels
        isl = sstep(3.0, 7.5, away + 7 * fbm(X, Y, 21, 3, 83)) * sstep(-0.35, 0.05, fbm(X, Y, 55, 2, 85)) * sstep(9, 4, rd - be)
        hr = hr + isl * (1 - edge) * (0.45 + 0.25 * bn)
        self.isl = isl
        # riffle and pool: shallow where the fall is steep
        s = (rf.s - P.s_out).clamp(min=0)
        rif = (0.5 + 0.5 * torch.sin(s / 41.0 + 0.8 * torch.sin(s / 97.0)))
        dep = lerp(1.15, 0.34, rif)
        nn = rd / w2
        depth = dep * (1 - nn.clamp(0, 1) ** 2.6) * (1 + 0.55 * outer * nn.clamp(0, 1)) + 0.10 * fbm(X, Y, 5, 3, 77)
        chan = wl - depth + sstep(0.86, 1.12, nn) * 0.25
        m = sstep(1.12, 0.92, nn)
        hr = torch.where(nn < 1.12, torch.minimum(hr, lerp(hr, chan, m)), hr)
        self.inchan = sstep(1.05, 0.7, nn)
        c2 = wl - mdp.abs() * (1 - mm.clamp(0, 1) ** 2) + 0.05 * fbm(X, Y, 4, 2, 81)
        hr = torch.where(mm < 1.9, torch.minimum(hr, lerp(hr, c2, sstep(1.8, 0.85, mm))), hr)
        self.inchan = torch.maximum(self.inchan, 0.6 * sstep(1.0, 0.6, mm) * (mdp > 0))
        self.wetside = sstep(1.5, 1.2, mm)
        del mm, mdp, c2, away, depth, chan, dep, rif, s, m, isl, bn, bar_h
        blend = sstep(-34, -4, L)
        h = torch.where(inriver, lerp(h, hr, blend), h)
        # low grassy bluff of Style 03
        bx, by = X + 1352, Y + 66
        g = torch.exp(-((bx * 0.8 + by * 0.6) / 30) ** 2 - ((-bx * 0.6 + by * 0.8) / 17) ** 2)
        h = torch.where(rd > w2, h + 1.5 * g * sstep(0.5, 8, rd - w2 - 1), h)
        # level ground of the camp
        cd = torch.sqrt((X - 440) ** 2 + (Y + 90) ** 2)
        h = lerp(h, torch.full_like(h, 1.15), sstep(26, 13, cd) * 0.92)
        self.belt_f, self.w2, self.nn, self.belt0 = be, w2, nn, belt
        self.rf.side = None
        self.h = h

    def warped(self):
        X, Y = self.X, self.Y
        return (X + 95 * fbm(X, Y, 150, 3, 191) + 14 * fbm(X, Y, 28, 2, 193), Y + 95 * fbm(X, Y, 150, 3, 195) + 14 * fbm(X, Y, 28, 2, 197))

    def shape_meadows(self, h):
        """Meadows are gentle: pull the land toward its own smooth version there."""
        X, Y = self.warped()
        m = torch.zeros_like(h)
        for x, y, rx, ry, a in LO.MEADOWS:
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            u, v = (X - x) * c + (Y - y) * s, -(X - x) * s + (Y - y) * c
            m = torch.maximum(m, 1 - torch.sqrt((u / rx) ** 2 + (v / ry) ** 2))
        self.mead = m                                   # > 0 inside, 0 at the edge
        del X, Y
        soft = gauss(h, 22 / self.step)
        self.h_tmp = lerp(h, soft, sstep(-0.15, 0.25, m))

    def streams(self):
        P, st = self.P, self.step
        h = self.h
        self.st = []
        self.sd = torch.full(h.shape, 1e6, device=DEV)
        self.swl = torch.zeros_like(h)
        self.sw = torch.ones_like(h)
        self.sdir = torch.zeros((2,) + tuple(h.shape), device=DEV)
        hs = gauss(h, 5 / st)
        for k, S in enumerate(LO.STREAMS):
            q = catmull(S["pts"], 3.0)
            s = arclen(q)
            rng = np.random.default_rng(100 + k)
            t = np.gradient(q, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True)
            fade = sstep(0, 60, s[-1] - s)
            o = (9 * np.sin(s / 19 + rng.uniform(0, 6) + 1.5 * np.sin(s / 53)) + 3.5 * np.sin(s / 7.5 + rng.uniform(0, 6))) * fade
            q = resample(np.stack([q[:, 0] - t[:, 1] * o, q[:, 1] + t[:, 0] * o], 1), 1.5)
            s = arclen(q)
            z = sample(hs, -HALF, -HALF, st, T(q[:, 0]), T(q[:, 1])).cpu().numpy()
            # water level: running minimum from the source, ends in the level of the receiver
            end = 0.0 if S["to"] == "lake" else float(sample(self.wl, -HALF, -HALF, st, T(q[-1:, 0]), T(q[-1:, 1]))[0])
            z = np.minimum.accumulate(z - 0.55)
            z = np.maximum(z, end + 0.0025 * (s[-1] - s) * 0.4)
            z = np.minimum.accumulate(z)
            ker = np.hanning(41); ker /= ker.sum()
            z = np.convolve(np.pad(z, 20, mode="edge"), ker, "valid")
            z = np.minimum.accumulate(z)
            w = S["w"] * (0.55 + 0.45 * sstep(0, 700, s)) * (1 + 0.22 * np.sin(s / 11.0 + k))
            f = PolyField(q, -HALF, -HALF, st, h.shape, 64.0, group=16)
            lev, ww = f.along(z, s), f.along(w, s) * 0.5
            d = f.d
            near = d < 62
            pool = f.along(S["d"] * (1 + 0.9 * np.clip(np.sin(s / 13.0 + 2 * k), -0.4, 1)), s)
            n = d / ww
            bed = lev - pool * (1 - n.clamp(0, 1) ** 2) + 0.04 * fbm(self.X, self.Y, 2.5, 2, 90 + k)
            bank = lev + 0.05 + 0.42 * sstep(0, 1.6, d - ww) + 0.16 * (d - ww - 1.0).clamp(min=0) ** 1.12
            hv = torch.where(n < 1, bed, torch.minimum(h, bank))
            low = lev + 0.12 + 0.2 * sstep(0, 2, d - ww)                       # never lower than the water beside it
            hv = torch.where((n >= 1) & (d < ww + 9), torch.maximum(hv, lerp(low, hv, sstep(5, 9, d - ww))), hv)
            hv = torch.where(d > 22, lerp(h, hv, sstep(62, 24, d)), hv)
            wet_other = (self.L < 0) | (self.nn < 1.0)
            h = torch.where(near & ~wet_other, hv, h)
            m = d < self.sd
            self.sd = torch.where(m, d, self.sd); self.swl = torch.where(m, lev, self.swl); self.sw = torch.where(m, ww, self.sw)
            tx, ty = np.gradient(q[:, 0], s), np.gradient(q[:, 1], s)
            self.sdir[0] = torch.where(m, f.along(tx, s), self.sdir[0]); self.sdir[1] = torch.where(m, f.along(ty, s), self.sdir[1])
            self.st.append(dict(name=S["name"], q=q, z=z, w=w, d=S["d"]))
        self.h = h

    def trails(self):
        """Least-cost paths of animals on an 8 m grid, then a slightly sunken muddy tread."""
        import scipy.sparse as sp
        from scipy.sparse.csgraph import dijkstra
        st, X, Y = self.step, self.X, self.Y
        k = int(round(8 / st))
        hh = gauss(self.h, 3 / st)[::k, ::k].cpu().numpy()
        n = hh.shape[0]
        water = torch.where(self.L < 0, -self.h, torch.where(self.nn < 1, self.wl - self.h, torch.zeros_like(self.h)))
        wat = torch.nn.functional.max_pool2d(water[None, None], 2 * k + 1, k, k)[0, 0].cpu().numpy()
        noise = fbm(X[::k, ::k], Y[::k, ::k], 110, 3, 131, ridged=True).cpu().numpy()
        base = 1.3 - 1.0 * noise.clip(-.6, .8) + np.where(wat > 0.05, 1.5 + 9 * np.clip(wat - 0.25, 0, 9) ** 1.0, 0) + np.where(self.L[::k, ::k].cpu().numpy() < -6, 60, 0)
        idx = np.arange(n * n).reshape(n, n)
        I, J, W = [], [], []
        for dy, dx in [(0, 1), (1, 0), (1, 1), (1, -1), (1, 2), (2, 1), (1, -2), (2, -1)]:
            a = (slice(0, n - dy), slice(max(0, -dx), n - max(0, dx)))
            b = (slice(dy, n), slice(max(0, dx), n + min(0, dx)))
            L = 8 * math.hypot(dx, dy)
            sl = np.abs(hh[b] - hh[a]) / L
            c = L * 0.5 * (base[a] + base[b]) * (1 + (sl / 0.16) ** 2)
            I.append(idx[a].ravel()); J.append(idx[b].ravel()); W.append(c.ravel())
        I, J, W = map(np.concatenate, (I, J, W))
        node = lambda p: int(round((p[1] + HALF) / 8)) * n + int(round((p[0] + HALF) / 8))
        Ix, Iy, Jx, Jy = I % n, I // n, J % n, J // n
        self.trail = torch.zeros_like(self.h)
        cut = torch.zeros_like(self.h)
        self.tr = []
        used = np.ones(n * n)
        starts = {}
        for ti, (a, b, w) in enumerate(LO.TRAILS):
            pa, pb = LO.TRAIL_NODES[a], LO.TRAIL_NODES[b]
            na, nb = node(pa), node(pb)
            x0, x1 = max(0, min(na % n, nb % n) - 36), min(n - 1, max(na % n, nb % n) + 36)
            y0, y1 = max(0, min(na // n, nb // n) - 36), min(n - 1, max(na // n, nb // n) + 36)
            e = (Ix >= x0) & (Ix <= x1) & (Iy >= y0) & (Iy <= y1) & (Jx >= x0) & (Jx <= x1) & (Jy >= y0) & (Jy <= y1)
            nx = x1 - x0 + 1
            loc = lambda gx, gy: (gy - y0) * nx + gx - x0
            g = sp.csr_matrix((W[e] * np.minimum(used[I[e]], used[J[e]]), (loc(Ix[e], Iy[e]), loc(Jx[e], Jy[e]))), shape=(nx * (y1 - y0 + 1),) * 2)
            _, pr = dijkstra(g, directed=False, indices=loc(na % n, na // n), return_predecessors=True)
            path, c = [], loc(nb % n, nb // n)
            while c >= 0:
                path.append((c // nx + y0) * n + c % nx + x0); c = pr[c]
            used[path] = 0.45                       # animals reuse existing trails
            q = np.array([[p % n * 8 - HALF, p // n * 8 - HALF] for p in path[::-1]], float)
            q[0], q[-1] = pa, pb
            q = resample(q, 4.0)
            for _ in range(14):
                ker = np.array([1, 2, 3, 2, 1]) / 9
                q[2:-2] = np.stack([np.convolve(q[:, c], ker, "valid") for c in (0, 1)], 1)
            s = arclen(q)
            t = np.gradient(q, axis=0); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
            o = (0.9 * np.sin(s / 9.0 + ti) + 2.6 * np.sin(s / 31.0 + 2 * ti + np.sin(s / 77.0))) * sstep(0, 25, s) * sstep(0, 25, s[-1] - s)
            q = resample(np.stack([q[:, 0] - t[:, 1] * o, q[:, 1] + t[:, 0] * o], 1), 2.5)
            self.tr.append(dict(a=a, b=b, w=w, q=q))
            f = PolyField(q, -HALF, -HALF, st, X.shape, 7.0, group=24)
            ww = w * 0.5 * (1 + 0.3 * fbm(X, Y, 13, 2, 141))
            wd = torch.where(self.L > 0, self.L, 0 * self.L)
            wd = torch.minimum(wd, (self.rf.d - self.w2).clamp(min=0))
            wd = torch.minimum(wd, (self.sd - self.sw).clamp(min=0) * 2)
            ww = ww * (1 + 1.6 * torch.exp(-wd / 9))              # wide and trampled at the water
            m = sstep(1.45, 0.75, f.d / ww)
            self.trail = torch.maximum(self.trail, m)
            cut = torch.maximum(cut, m * (0.10 + 0.055 * w))
        dry = ((self.L > 0.5) & (self.nn > 1.05) & (self.sd > self.sw)).float()
        self.trail = self.trail * dry
        # On a side slope the tread is levelled: use the smoothed ground below the trail.
        hs = gauss(self.h, 1.6 / st)
        self.h = lerp(self.h, hs - cut, (self.trail * 0.9).clamp(0, 1))

    def wallows(self):
        X, Y = self.X, self.Y
        self.wal = torch.zeros_like(self.h)
        for x, y, r in LO.WALLOWS:
            d = torch.sqrt((X - x) ** 2 + (Y - y) ** 2) / (r * (1 + 0.45 * fbm(X, Y, r * 1.3, 2, int(abs(x)))))
            self.h = self.h - 0.42 * sstep(1.0, 0.25, d) + 0.14 * torch.exp(-((d - 1.18) / 0.2) ** 2)
            self.wal = torch.maximum(self.wal, sstep(1.35, 0.95, d))

    def ground(self):
        """Weights of the seven ground materials at the height resolution, they sum to 1."""
        X, Y, L = self.X, self.Y, self.L
        rb = self.rf.d - self.belt_f
        n1, n2 = fbm(X, Y, 9, 3, 171), fbm(X, Y, 27, 3, 173)
        sl = slope(gauss(self.h, 1.2 / self.step), self.step)
        one = torch.ones_like(self.h)
        G = {}
        lit = sstep(0.30, 0.52, self.forest + 0.22 * n1 + 0.15 * n2) * (1 - 0.65 * self.asp)
        left = one
        def take(name, w):
            nonlocal left
            w = w.clamp(0, 1) * left
            G[name] = G.get(name, 0) + w
            left = left - w
        take("Mud", torch.maximum(sstep(0.25, 0.65, self.trail + 0.25 * n1), self.wal))
        take("Rock", sstep(0.80, 1.05, sl + 0.2 * n1))
        river = sstep(1.2, -0.8, rb + 2.2 * n1) * (1 - 0.95 * sstep(0.35, 0.65, self.isl + 0.3 * n1))
        strm = sstep(0.8, 0.1, self.sd - self.sw)
        lake = sstep(4.5, 2.0, L + 5 * n2 + 2 * n1)
        bed = torch.maximum(torch.maximum(river, strm), torch.maximum(lake, self.wetside))
        fine = torch.maximum(sstep(-6, -28, L), sstep(0.10, 0.28, fbm(X, Y, 33, 2, 175)) * 0.85)
        take("Sand", bed * fine)
        take("Gravel", bed)
        take("Moss", lit * sstep(0.12, 0.42, n2 + 0.35 * sstep(12, 1, self.sd) + 0.25 * self.old - 0.14))
        take("ForestFloor", lit)
        take("Grass", one)
        return G

    def micro(self):
        """5-40 cm relief that depends on what grows here."""
        X, Y, h = self.X, self.Y, self.h
        land = sstep(1.0, 6, self.L) * sstep(0, 5, self.rf.d - self.belt_f) * sstep(0.2, 2.5, self.sd - self.sw)
        f = self.forest
        root = (fbm(X, Y, 6.5, 2, 151)).clamp(min=-0.15) ** 1.0 * 0.42 + 0.10 * fbm(X, Y, 2.6, 2, 153)
        hum = 0.13 * fbm(X, Y, 3.2, 2, 155) + 0.10 * fbm(X, Y, 11, 2, 157)
        logs = (fbm(X, Y, 17, 2, 159, ridged=True) - 0.55).clamp(min=0) * 0.8
        self.h = h + land * (1 - 0.92 * self.trail) * lerp(hum, root + logs, f)

    def cover(self):
        """Forest, meadow and other vegetation densities (before trails, so that they can use them)."""
        X, Y = self.X, self.Y
        sl = slope(gauss(self.h, 4 / self.step), self.step)
        self.sl = sl
        n1, n2 = fbm(X, Y, 130, 4, 161), fbm(X, Y, 34, 3, 163)
        shore = torch.minimum(self.L, self.rf.d - self.belt_f)
        open_ = sstep(-0.12, 0.22, self.mead + 0.16 * n1 + 0.10 * n2)
        flood = sstep(75, 20, self.rf.d - self.belt_f + 30 * n1) * sstep(200, 360, X * 0 + 320)
        nb = fbm(X, Y, 420, 3, 165)
        oldw = sstep(-60, -230, Y + 190 * nb + 60 * n1) * sstep(-1980, -1500, X + 160 * nb)
        asp = sstep(360, 560, Y + 90 * n1 + 40 * n2)
        olde = sstep(-20, -120, Y + 40 * n1) * sstep(1250, 950, X + 120 * nb) + sstep(-450, -620, Y + 150 * nb)
        old = lerp(oldw, olde.clamp(0, 1), sstep(430, 560, X + 60 * nb))
        for x, y, rx, ry, a in LO.ASPENS:
            c_, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
            u, v = (X - x) * c_ + (Y - y) * s_, -(X - x) * s_ + (Y - y) * c_
            asp = torch.maximum(asp, sstep(1.15, 0.7, torch.sqrt((u / rx) ** 2 + (v / ry) ** 2) + 0.5 * n1 + 0.2 * n2))
        dens = 0.55 + 0.0 * n1
        dens = lerp(dens, 0.96 + 0 * n1, old.clamp(0, 1))
        dens = lerp(dens, 0.62 + 0.45 * n1 + 0.25 * n2, asp)
        dens = dens * (1 - 0.94 * open_) * (1 - 0.85 * flood)
        # windows between the trees that keep the compositions open
        X, Y = self.warped()
        for x0, y0, x1, y1, w0, w1, k in LO.OPENINGS:
            L2 = (x1 - x0) ** 2 + (y1 - y0) ** 2
            t = (((X - x0) * (x1 - x0) + (Y - y0) * (y1 - y0)) / L2).clamp(0, 1)
            d = torch.sqrt((X - x0 - t * (x1 - x0)) ** 2 + (Y - y0 - t * (y1 - y0)) ** 2)
            d = d / (w0 + (w1 - w0) * t)
            dens = dens * (1 - k * sstep(1.15, 0.6, d))
        X, Y = self.X, self.Y
        clump = sstep(0.20, 0.38, fbm(X, Y, 62, 3, 167)) * sstep(18, 40, self.rf.d - self.belt_f) * sstep(30, 60, self.L)
        dens = torch.maximum(dens, 0.75 * clump * (1 - open_))
        dens = dens * sstep(1.5, 9, self.L) * sstep(2, 12, self.rf.d - self.belt_f) * (0.6 + 0.4 * sstep(0.5, 6, self.sd - self.sw))
        dens = dens * sstep(0.95, 0.62, sl)
        for x, y, r in [(440, -90, 13), (470, -14, 5), (-1350, -58, 9)]:
            dens = dens * sstep(r, r * 1.8, torch.sqrt((X - x) ** 2 + (Y - y) ** 2))
        self.forest = dens.clamp(0, 1)
        self.old, self.asp, self.open_ = old.clamp(0, 1), asp, open_
        if DEV == "cuda":
            torch.cuda.empty_cache()


def forest_views(W):
    """View points that depend on where the generated trails and streams really run."""
    out = {}
    rad = lambda p, q: math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
    fo = lambda x, y: float(sample(W.forest, -HALF, -HALF, W.step, T([x]), T([y]))[0])
    streams = {s["name"]: s for s in W.st}
    # OldForest: a trail runs into a stream (References/world/oldforest_day.png)
    best = None
    for t in W.tr:
        q = resample(t["q"], 1.0)
        for n in ("s1", "s2", "s3"):
            z = streams[n]["q"]
            d = np.hypot(q[:, None, 0] - z[None, ::2, 0], q[:, None, 1] - z[None, ::2, 1]).min(1)
            for i in np.flatnonzero((d < 1.2) & (np.arange(len(q)) > 30) & (np.arange(len(q)) < len(q) - 30)):
                for sgn in (1, -1):
                    a, b = q[i - sgn * 9], q[i + sgn * 9]
                    c = np.hypot(a[0] + 640, a[1] + 760) / 160 + (1 - fo(*a)) * 3 + abs(np.hypot(*(b - a)) - 18) / 6 + (0.6 if d[i - sgn * 9] < 5.5 else 0)
                    if best is None or c < best[0]:
                        best = (c, a, b)
    if best:
        _, a, b = best
        out["OldForest"] = (float(a[0]), float(a[1]), 1.6, -8.0, round(rad(a, b), 1), 65)
        LO.PLACES["OldForest"] = (float(a[0]), float(a[1]))
    # Style02: straight trail that bends to the right after 15 m, dense forest, no water near
    best = None
    for t in W.tr:
        q = resample(t["q"], 1.0)
        for r in (q, q[::-1]):
            for i in range(20, len(r) - 40, 3):
                a, b = r[i], r[i + 7]
                u = (b - a) / max(np.hypot(*(b - a)), 1e-6)
                side = lambda k: float(u[0] * (r[i + k] - a)[1] - u[1] * (r[i + k] - a)[0])
                c = abs(side(4)) + abs(side(12) - 0.8) + 0.5 * abs(side(28) - 8) + np.hypot(a[0] + 262, a[1] + 512) / 250
                if c > (best[0] if best else 9e9) or fo(*a) < 0.7:
                    continue
                best = (c, a, b)
    if best:
        _, a, b = best
        out["Style02"] = (float(a[0]), float(a[1]), 1.15, -15.0, round(rad(a, b), 1), 62)
    # Style05: stream behind the animal, forested mountain side in the back; Style06: log pool with a clearing behind it
    z = streams["s1"]["q"]
    p = z[np.argmin(np.hypot(z[:, 0] + 600, z[:, 1] + 860))]
    a = p + np.array([-6.0, 19.0]); out["Style05"] = (float(a[0]), float(a[1]), 1.6, 0.5, round(rad(a, p) + 3, 1) - 12, 62)
    m = np.array([-712.0, -396.0]); p = z[np.argmin(np.hypot(z[:, 0] - m[0], z[:, 1] - m[1]))]
    u = (p - m) / np.hypot(*(p - m)); a = p + u * 4.2
    out["Style06"] = (float(a[0]), float(a[1]), 1.0, -7.0, round(rad(a, m), 1), 62)
    return out


def splats(W, G, build):
    """Splat maps and the normal map for the terrain material, 4096 texels over the whole landscape."""
    from PIL import Image
    n = 4096
    t = (torch.arange(n, device=DEV) + 0.5) * (2 * HALF / n) - HALF
    # permanent wetness: close to the water table, on trails in the old forest, in wallows
    wet = torch.exp(-(W.h - torch.where(W.L < 40, torch.zeros_like(W.h), W.wl)).clamp(min=0) / 0.30) * torch.maximum(sstep(36, 6, W.L), sstep(30, 6, W.rf.d - W.belt0))
    wet = torch.maximum(wet, sstep(3.0, 0.3, W.sd - W.sw)); wet = torch.maximum(wet, W.wal)
    wet = torch.maximum(wet, 0.55 * W.trail * W.old)
    A, B, N = [], [], []
    for a in range(0, n, 1024):
        Y, X = torch.meshgrid(t[a:a + 1024], t, indexing="ij")
        r = lambda f: sample(f, -HALF, -HALF, W.step, X, Y)
        A.append((torch.stack([r(G[q]) for q in ("ForestFloor", "Grass", "Mud", "Gravel")], -1).clamp(0, 1) * 255).round().byte().cpu().numpy())
        B.append((torch.stack([r(G[q]) for q in ("Rock", "Moss", "Sand")] + [r(wet)], -1).clamp(0, 1) * 255).round().byte().cpu().numpy())
        hh = lambda dx, dy: sample(W.h, -HALF, -HALF, W.step, X + dx, Y + dy, "bicubic")
        gx, gy = (hh(0.7, 0) - hh(-0.7, 0)) / 1.4, (hh(0, 0.7) - hh(0, -0.7)) / 1.4
        z = 1 / torch.sqrt(1 + gx * gx + gy * gy)
        N.append(((torch.stack([-gx * z, -gy * z, z], -1) * 0.5 + 0.5) * 255).round().byte().cpu().numpy())
    Image.fromarray(np.concatenate(A), "RGBA").save(build / "T_Land_SplatA.png", compress_level=3)
    Image.fromarray(np.concatenate(B), "RGBA").save(build / "T_Land_SplatB.png", compress_level=3)
    Image.fromarray(np.concatenate(N)).save(build / "T_Land_N.png", compress_level=3)
    say("splats")


def m2(a, k):
    """1 m field -> 2 m mask grid (area average around the sample)."""
    if k == 1:
        return a
    p = torch.nn.functional.pad(a[None, None], (1, 1, 1, 1), mode="replicate")
    return torch.nn.functional.avg_pool2d(p, 3, 2)[0, 0]


def write_layers(W, out, build):
    """Everything FDinoWorldMap reads, plus arrays for the landscape builder."""
    out.mkdir(parents=True, exist_ok=True); build.mkdir(parents=True, exist_ok=True)
    k = int(round(2 / W.step))
    h = W.h
    raw = torch.round((h * 100 - H_OFFSET) / H_SCALE).clamp(1, 65535)
    h = (raw * H_SCALE + H_OFFSET) / 100
    hr = raw.cpu().numpy().astype(np.uint16)
    H2 = h[::k, ::k]
    c = lambda a: a[::k, ::k]
    if DEV == "cuda":
        torch.cuda.empty_cache()
    L, rd, belt, wl, nn, sd, sw, swl = map(c, (W.L, W.rf.d, W.belt_f, W.wl, W.nn, W.sd, W.sw, W.swl))
    # water level with a skirt over the land
    w = torch.full_like(H2, -1e6); may = torch.zeros_like(H2, dtype=torch.bool)
    m = sd < sw + 14
    w = torch.where(m, swl, w); may |= sd < sw + 0.7
    ws = c(W.wetside)
    riv = (rd < c(W.belt0) + 36) | (torch.nn.functional.max_pool2d(ws[None, None], 31, 1, 15)[0, 0] > 0)
    w = torch.where(riv, wl, w); may |= (rd < belt + 3) | (ws > 0.05)
    m = (L < 34) & ~(riv & (L > -30) & (wl < -0.02))
    w = torch.where(m, torch.zeros_like(w), w); may |= L < 1.5
    has = w > -1e5
    w = torch.where(has & ~may, torch.minimum(w, H2 - 0.06), w)
    wr = torch.where(has, torch.round((w * 100 - H_OFFSET) / H_SCALE).clamp(1, 65535), torch.zeros_like(w)).cpu().numpy().astype(np.uint16)
    W.water2, W.depth2 = w, torch.where(has, (w - H2).clamp(min=0), torch.zeros_like(w))
    dep = W.depth2
    # flow
    P = W.P
    fx, fy = c(W.rf.along(P.rt[:, 0], P.rs)), c(W.rf.along(P.rt[:, 1], P.rs))
    sp = 170 * c(W.inchan) * (0.45 + 0.55 * sstep(1.2, 0.3, dep)) * sstep(-60, 0, L)
    sp = sp * (dep > 0)
    ssp = 55 * sstep(1.1, 0.4, sd / sw) * (dep > 0) * (sp < 5) * (L > 0)
    fx, fy = fx * sp + c(W.sdir[0]) * ssp, fy * sp + c(W.sdir[1]) * ssp
    fl = (torch.stack([fx, fy], -1) * 127 / 300).round().clamp(-127, 127).cpu().numpy().astype(np.int8)
    # cover classes: the strongest weight of the splat maps decides, so feet and pictures agree
    names = ("ForestFloor", "Grass", "Mud", "Gravel", "Rock", "Moss", "Sand")
    G = W.ground()
    lut = torch.tensor([SURF[q] for q in names], device=DEV, dtype=torch.uint8)
    best, arg = torch.full(H2.shape, -1.0, device=DEV), torch.zeros(H2.shape, device=DEV, dtype=torch.long)
    for i, q in enumerate(names):
        v = m2(G[q], k) * (0.8 if q == "Moss" else 1.0)
        arg = torch.where(v > best, torch.full_like(arg, i), arg); best = torch.maximum(best, v)
    s = lut[arg]
    if k == 2:
        splats(W, G, build)
    del G
    X, Y = c(W.X), c(W.Y)
    sl2, fo, isl = m2(W.sl, k), m2(W.forest, k), c(W.isl)
    tr = torch.nn.functional.max_pool2d(W.trail[None, None], k + 1, k, k // 2)[0, 0] if k > 1 else W.trail
    # undergrowth: ferns and shrubs in the forest, willows along the river and on islands, tall grass in meadows
    wil = sstep(-4, 6, rd - belt) * sstep(48, 12, rd - belt) * sstep(-0.15, 0.25, fbm(X, Y, 31, 3, 181))
    wil = torch.maximum(wil, isl * sstep(-0.35, 0.0, fbm(X, Y, 15, 2, 185)))
    un = 0.62 * fo * (0.75 + 0.6 * fbm(X, Y, 22, 3, 183)) + 0.80 * wil + 0.38 * c(W.open_) + 0.18
    un = un * sstep(1, 5, L) * torch.maximum(sstep(0, 5, rd - belt), isl) * (1 - 0.95 * tr) * (dep < 0.02) * (1 - c(W.wal))
    un = un * sstep(4, 12, torch.sqrt((X - 440) ** 2 + (Y + 90) ** 2))
    can = fo * (1 - 0.35 * tr)
    dw = torch.minimum(L.clamp(min=0), rd)
    hab = {}
    hab["Lake"] = sstep(130, 30, L) * sstep(-45, -8, L) * sstep(1.6, 0.8, dep)
    hab["River"] = sstep(75, 10, rd - belt) * sstep(1.4, 0.7, dep) * (L > 20)
    hab["OldForest"] = c(W.old) * sstep(0.45, 0.75, fo) * sstep(0.7, 0.4, sl2)
    hab["AspenSlope"] = c(W.asp) * sstep(0.10, 0.35, fo) * sstep(0.8, 0.5, sl2)
    hab["Meadow"] = c(W.open_) * sstep(0.3, 0.12, sl2) * (dep < 0.05) * sstep(0.35, 0.12, fo)
    fire_x, fire_y = LO.PLACES["Camp"]
    hab["Camp"] = sstep(40, 12, torch.sqrt((X - fire_x) ** 2 + (Y - fire_y) ** 2))
    u8 = lambda a: (a.float().clamp(0, 1) * 255).round().cpu().numpy().astype(np.uint8)
    hr.tofile(out / "height.r16"); wr.tofile(out / "water.r16"); fl.tofile(out / "flow.rg8s"); s.cpu().numpy().tofile(out / "surface.r8")
    W.sur2, W.can2, W.un2, W.tr2, W.hab = s, can, un, tr, hab
    u8(can).tofile(out / "canopy.r8"); u8(un).tofile(out / "under.r8"); u8(tr).tofile(out / "trail.r8")
    for name, a in hab.items():
        u8(a).tofile(out / f"habitat_{name}.r8")
    np.save(build / "height_u16.npy", hr); np.save(build / "height_f32.npy", (W.h).cpu().numpy())
    np.savez_compressed(build / "lines.npz", river=P.river, river_s=P.rs - P.s_out, river_level=P.rl, river_width=P.rw, river_belt=P.belt, lake=P.lake,
                        **{f"side{i}": np.c_[q, np.full(len(q), w_)] for i, (q, w_, _d, _r) in enumerate(W.side)},
                        **{f"stream_{S['name']}": np.c_[S["q"], S["z"], S["w"]] for S in W.st},
                        **{f"trail_{i}": np.c_[t["q"], np.full(len(t["q"]), t["w"])] for i, t in enumerate(W.tr)})
    LO.VIEWS.update(forest_views(W))
    views = []
    hh = lambda x, y: float(sample(h, -HALF, -HALF, W.step, T([x]), T([y]))[0])
    for name, (x, y, e, pitch, yaw, fov) in LO.VIEWS.items():
        views.append(dict(name=name, pos=[x * 100, y * 100, round((hh(x, y) + e) * 100, 1)], rot=[pitch, yaw, 0], fov=fov))
    j = dict(height_res=W.n, height_step_cm=W.step * 100, height_scale_cm=H_SCALE, height_offset_cm=H_OFFSET, mask_res=H2.shape[0], mask_step_cm=200.0,
             landscape=dict(actor_z_cm=H_OFFSET + 32768 * H_SCALE, scale_z=128 * H_SCALE), views=views,
             places={k_: [v[0] * 100, v[1] * 100] for k_, v in LO.PLACES.items()})
    (out / "world.json").write_text(json.dumps(j, indent=1))
    say("layers written", out, "height", float(h.min()), float(h.max()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true"); ap.add_argument("--noerode", action="store_true")
    a = ap.parse_args()
    P = Plan()
    say("river length", round(P.rs[-1] - P.s_out), "level at the end", round(P.rl[-1], 2))
    W = Land(2.0 if a.fast else 1.0, P, erode=not a.noerode)
    with torch.no_grad():
        W.coarse(); say("coarse")
        W.relief(); say("relief")
        W.cover()
        W.streams(); say("streams")
        W.trails(); say("trails")
        W.cover()
        W.micro(); W.wallows(); say("micro")
        d = ROOT / "_scratch/terrain/fast"
        write_layers(W, d if a.fast else GAME, d if a.fast else BUILD)
    say("done, GPU peak MB", torch.cuda.max_memory_allocated() // 2 ** 20 if DEV == "cuda" else 0)
    return W


if __name__ == "__main__":
    main()
