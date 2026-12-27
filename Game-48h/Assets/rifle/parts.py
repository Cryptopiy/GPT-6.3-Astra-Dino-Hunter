"""Shapes of the rifle as signed distances, rest pose = bolt closed and cocked. Rifle space in centimetres:
X toward the muzzle, Y right, Z up, origin in the pistol grip (Unreal axes, left-handed)."""
import math

import numpy as np

from sdf import *

B = 5.6               # height of the bore axis
BREECH = 24.0         # bolt face when closed
MUZZLE = 84.0
BUTT = -26.0
TRIG_X = 9.0          # face of the trigger: pull length 35 cm
SCOPE_Z = B + 4.55    # scope axis
SC0, SC1 = 2.0, 32.5  # rear and front end of the scope
RING_X = (12.6, 23.0)
RING_W = 0.8          # half width of a ring
TURRET_X = 17.8
HX = 7.75             # bolt handle
KNOB = (7.45, 4.05, B - 3.35)
KNOB_R = 1.16
BOLT_R = 0.98
BOLT_ROT = 60.0
BOLT_TRAVEL = 10.0
SHROUD_X = (1.3, 6.95)
MAG = (12.05, 21.25)  # inner length of the magazine box
FORE_TIP = 52.3
PAD0 = -24.2

# ---------------------------------------------------------------- stock
zt = Curve((-30, B - 1.95), (-25, B - 1.8), (-15, B - 1.45), (-8, B - 1.25), (-6.2, B - 1.3), (-4.6, B - 1.85), (-3.2, B - 2.12), (-1, B - 1.75),
           (2, B - 1.05), (5, B - 0.52), (8, B - 0.28), (12, B - 0.2), (26, B - 0.2), (40, B - 0.25), (54, B - 0.35))
zb = Curve((-30, -10.2), (-25, -9.7), (-15, -8.25), (-9, -7.15), (-6, -6.4), (-3.4, -3.3), (0, 0.1), (3, 0.62), (6, 0.32), (9, 0.18), (12, 0.14), (19, 0.16), (22, 0.26),
           (26, 0.58), (30, 0.95), (38, 1.55), (46, 1.98), (54, 2.28))
zc = Curve((-30, -2.6), (-25, -2.2), (-12, -0.6), (-6, 1.0), (-2, 1.9), (3, 2.7), (8, B - 2.2), (15, B - 2.3), (26, B - 1.9), (40, B - 1.5), (54, B - 1.35))
aw = Curve((-30, 2.3), (-25, 2.28), (-15, 2.16), (-8, 1.98), (-4, 1.84), (0, 1.82), (3, 1.98), (6, 2.26), (9, 2.46), (15, 2.52), (22, 2.5), (28, 2.36), (36, 2.14), (46, 1.95), (54, 1.86))
nup = Curve((-30, 2.5), (-12, 2.4), (-6, 2.2), (-2, 2.2), (2, 3.0), (6, 6.5), (10, 9), (54, 9))
nlo = Curve((-30, 2.25), (-12, 2.15), (-4, 2.2), (4, 2.5), (10, 3.3), (22, 3.2), (28, 2.5), (40, 2.2), (54, 2.15))


def loft(p, grow=0.0):
    x, y, z = p[:, 0], p[:, 1].abs(), p[:, 2]
    c = zc(x)
    up = z > c
    a = aw(x) + grow
    h = torch.where(up, zt(x) - c, c - zb(x)) + grow
    n = torch.where(up, nup(x), nlo(x))
    u = torch.clamp(y / a, min=1e-4)
    v = torch.clamp((z - c).abs() / h, min=1e-4)
    un, vn = torch.pow(u, n), torch.pow(v, n)
    S = un + vn
    R = torch.pow(S, 1 / n)
    gu, gv = R / S * un / u / a, R / S * vn / v / h
    return (R - 1) / torch.sqrt(gu * gu + gv * gv)


_GK = [(5.0, 2.75, 1.9), (2.2, 1.75, 2.2), (-0.3, -0.35, 2.42), (-1.95, -2.9, 2.52), (-2.85, -5.4, 2.66), (-3.15, -7.6, 2.86)]     # x, z, radius along the grip
_G = spline(_GK, 14)
_GF = spline(_GK, 14 * 24)          # the same curve, 24 times finer
GRIP_Y = 1.36         # squeeze of the round sections in Y
CAP_N = (0.12, -0.9928)   # normal of the grip cap plane in (x, z)
CAP_D = 6.62


def grip(p):
    """Tube along a smooth curve: the nearest place is found on the coarse polyline, distance and radius come from the fine one."""
    x, y, z = p[:, 0], p[:, 1] * GRIP_Y, p[:, 2]
    n = len(_G) - 1
    best, where = torch.full_like(x, 1e9), torch.zeros_like(x)
    for i in range(n):
        ax_, az, bx, bz = float(_G[i, 0]), float(_G[i, 1]), float(_G[i + 1, 0]), float(_G[i + 1, 1])
        ex, ez = bx - ax_, bz - az
        t = torch.clamp(((x - ax_) * ex + (z - az) * ez) / (ex * ex + ez * ez), 0, 1)
        d = (x - ax_ - ex * t) ** 2 + (z - az - ez * t) ** 2
        c = d < best
        best, where = torch.where(c, d, best), torch.where(c, i + t, where)
    u = where * 24
    j = torch.clamp(u.long(), 0, len(_GF) - 2)
    w = (u - j)[:, None]
    F = T(_GF)
    c = F[j] * (1 - w) + F[j + 1] * w
    return (torch.sqrt((x - c[:, 0]) ** 2 + (z - c[:, 1]) ** 2 + y * y + 1e-9) - c[:, 2]) / 1.12


def cap_plane(p):
    return p[:, 0] * CAP_N[0] + p[:, 2] * CAP_N[1] - CAP_D


def stock_raw(p):
    """Outer wood surface without inlets."""
    d = smin(loft(p), torch.maximum(grip(p), cap_plane(p) - 1.5), 2.2)
    # thumb flutes beside the comb nose, a shallow scoop on both sides
    x, y, z = p[:, 0], p[:, 1].abs(), p[:, 2]
    a = math.radians(24)
    u, w = (x + 5.2) * math.cos(a) + (z - 3.35) * math.sin(a), -(x + 5.2) * math.sin(a) + (z - 3.35) * math.cos(a)
    el = (torch.sqrt((u / 3.2) ** 2 + ((y - 2.35) / 0.86) ** 2 + (w / 0.75) ** 2 + 1e-9) - 1) * 0.75
    return smax(d, -el, 0.5)


def pad_plane(p):
    return PAD0 - p[:, 0]


def handle_notch(p):
    """Clearance for the bolt handle in the right side of the stock, open upward."""
    x, y, z = ax(p, (HX - 0.05, 0, B))
    n = np.array([0.655, 0.756])          # normal above the handle line (y, z)
    below = -(y * n[0] + z * n[1]) + 0.12 - 0.62
    return rinter(rinter(x.abs() - 0.66, below, 0.25), -y, 0.05)


# checkering panels: polygons in the parameter plane of the panel
FORE_POLY = [(28.4, -0.42), (47.2, -0.5), (44.7, 0.72), (46.4, 1.78), (27.0, 2.12), (30.2, 0.8)]
GRIP_POLY = [tuple(q) for q in np.vstack([
    spline([(6.2, 3.72), (3.4, 2.98), (0.6, 1.75), (-2.0, -0.5), (-3.9, -3.2), (-4.75, -5.55)], 6),
    spline([(-0.95, -6.0), (-0.42, -4.2), (0.55, -2.2), (1.95, -0.35), (3.4, 0.62), (5.6, 1.02)], 6),
    [(3.3, 1.55)]])]


def fore_uv(p):
    """(x, arc length down from the horizontal) around an axis inside the fore-end."""
    y, z = p[:, 1].abs(), p[:, 2] - (B - 1.35)
    return p[:, 0], torch.atan2(-z, y) * 2.05


def panel_fore(p):
    u, v = fore_uv(p)
    return poly2(u, v, FORE_POLY)


def panel_grip(p):
    return poly2(p[:, 0], p[:, 2], GRIP_POLY)


PANEL_DEPTH = 0.075


def panel_groove(p, raw):
    """Height change of the wood: the panel is let in, with a cut border line around it."""
    pf = torch.where((p[:, 0] > 20), panel_fore(p), panel_grip(p))
    side = (p[:, 1].abs() > 0.45)
    inside = torch.clamp(-pf / 0.045, 0, 1)
    line = torch.clamp(1 - (pf - 0.16).abs() / 0.055, 0, 1)
    dep = PANEL_DEPTH * inside * inside * (3 - 2 * inside) + 0.05 * line * line * (3 - 2 * line)
    return raw + torch.where(side, dep, torch.zeros_like(dep))


def barrel_r_t(x):
    return BARREL_R(x)


BARREL_R = Curve((20, 1.52), (28, 1.52), (30.5, 1.46), (36, 1.22), (42, 1.09), (60, 0.985), (84, 0.875))


def stock_cuts(p):
    x, y, z = ax(p)
    r = torch.sqrt(y * y + (z - B) ** 2)
    ch = torch.maximum((r - BARREL_R(x) - 0.055), 25.5 - x)
    rec = union(cylx(p, 8.45, 26.3, 1.70, 0, B), aabb(p, (8.45, -1.2, B - 1.72), (26.3, 1.2, B)))
    tang = extrude(box2(x - 5.3, y, 3.55, 1.03, 1.0), z - B, 1.85)
    shroud = inter(cylx(p, -12, 9.0, 1.47, 0, B), B - 1.0 - z)
    mag = aabb(p, (MAG[0] - .2, -1.36, -2), (MAG[1] + .2, 1.36, B - 1))
    trig = aabb(p, (6.4, -.5, -2), (10.9, .5, B - 1))
    guard = bottom_outline(p, 0.03)
    guard = inter(guard, z - 0.42)
    return union(ch, rec, tang, shroud, mag, trig, guard, handle_notch(p))


def stock(p):
    d = stock_raw(p)
    d = panel_groove(p, d)
    x = p[:, 0]
    d = smax(d, x - FORE_TIP, 2.2)                       # round tip
    d = rcut(d, stock_cuts(p), 0.045)
    d = rinter(d, cap_plane(p), 0.04)
    return rinter(d, pad_plane(p), 0.03)


def butt_pad(p):
    x, z = p[:, 0], p[:, 2]
    rear = BUTT + 0.0042 * torch.clamp(z + 2.7, -7, 7) ** 2          # a slightly hollow end
    d = loft(p, 0.0)
    body = smax(d, rear - x, 0.7)
    body = rinter(body, x - (PAD0 - 0.32), 0.03)
    # four shallow ribs of the ventilated sides
    rib = box2(x - (PAD0 - 0.95), torch.zeros_like(x), 0.05, 1.0)
    return rcut(body, torch.maximum(rib, -(d + 0.07)), 0.03)


def pad_spacer(p):
    d = loft(p, -0.012)
    return rinter(rinter(d, p[:, 0] - (PAD0 - 0.02), 0.02), (PAD0 - 0.30) - p[:, 0], 0.02)


def grip_cap(p):
    d = smin(loft(p), grip(p), 2.2)
    q = cap_plane(p)
    a = rinter(rinter(d - 0.03, -(q - 0.02), 0.03), q - 0.42, 0.16)
    sc = cyl(p, (-3.05, 0, -6.6), (-3.1, 0, -9), 0.36)
    a = rcut(a, inter(sc, -(q - 0.33)), 0.03)
    return a


def screw(p, c, d, r, depth, slot=0.055, ang=0.0, dome=0.0):
    """Slotted screw head: centre of the head face c, outward direction d."""
    c, d = np.asarray(c, float), np.asarray(d, float) / np.linalg.norm(d)
    h = cyl(p, c - d * depth, c, r, 0.03)
    if dome:
        h = smax(h, sphere(p, c - d * (r * r / (2 * dome) - dome), r * r / (2 * dome)), 0.03)
    t = np.cross(d, (1, 0, 0) if abs(d[0]) < 0.9 else (0, 1, 0))
    t /= np.linalg.norm(t)
    s = np.cross(d, t)
    a = math.radians(ang)
    u = t * math.cos(a) + s * math.sin(a)
    q = p - T(c)
    return rcut(h, torch.maximum(dot(q, u).abs() - slot, -dot(q, d) - 0.11), 0.012)


def grip_cap_screw(p):
    c = np.array([-3.05, 0, -6.6])
    k = CAP_D + 0.36 - (c[0] * CAP_N[0] + c[2] * CAP_N[1])
    return screw(p, c + np.array([CAP_N[0], 0, CAP_N[1]]) * k, (CAP_N[0], 0, CAP_N[1]), 0.34, 0.4, 0.05, 25, 0.03)


def stud(p, x, z):
    d = union(cylz(p, z - 0.14, z + 0.3, 0.36, x, 0, 0.05), cylz(p, z - 0.55, z, 0.2, x, 0))
    ball = box(p, (x, 0, z - 0.72), (0.36, 0.2, 0.33), 0.18)
    d = runion(d, ball, 0.08)
    return rcut(d, cyly(p, -1, 1, 0.13, x, z - 0.76), 0.04)


STUD_F = (48.8, 0)
STUD_R = (-20.6, 0)


def sling_studs(p):
    return union(stud(p, STUD_F[0], zb(STUD_F[0]) - 0.02), stud(p, STUD_R[0], zb(STUD_R[0]) - 0.02))


# ---------------------------------------------------------------- bottom metal
def bottom_outline(p, g=0.0):
    x, y = p[:, 0], p[:, 1]
    a = box2(x - 16.9, y, 5.55 + g, 1.62 + g, 0.35)
    b = box2(x - 8.6, y, 4.0 + g, 0.72 + g, 0.7)
    return smin(a, b, 0.5)


GUARD_PATH = spline([(5.0, 0.08), (5.75, -0.4), (6.25, -1.4), (6.75, -2.6), (7.8, -3.5), (9.3, -3.75), (10.7, -3.3), (11.55, -2.2), (11.9, -1.0), (12.3, 0.15)], 5)


def bottom_metal(p):
    x, y, z = ax(p)
    out = rinter(bottom_outline(p), (z - 0.21).abs() - 0.2, 0.05)
    # strap around the finger
    P3 = [(a, 0, b) for a, b in GUARD_PATH]
    d2 = capsule_chain(torch.stack([x, torch.zeros_like(x), z], 1), P3, [0.2] * len(P3))
    w = 0.58 - 0.14 * torch.clamp((x - 9.0).abs() / 3.4, 0, 1)
    strap = extrude(d2, y / 1.0, 0.6, 0.1)
    strap = torch.maximum(strap, y.abs() - w)
    strap = smax(extrude(d2, y, 0.62, 0.12), y.abs() - w, 0.12)
    d = runion(out, strap, 0.22)
    # openings: magazine and trigger slot
    d = rcut(d, aabb(p, (MAG[0] - 0.12, -1.3, -1), (MAG[1] + 0.35, 1.3, 1), 0.2), 0.03)
    d = rcut(d, aabb(p, (8.2, -0.45, -1.0), (10.3, 0.45, 1), 0.2), 0.03)
    # latch button of the floorplate in the front of the bow
    d = union(d, box(p, (11.35, 0, -0.42), (0.2, 0.28, 0.34), 0.1))
    s1 = screw(p, (22.05, 0, 0.0), (0, 0, -1), 0.33, 0.3, 0.05, 70)
    s2 = screw(p, (5.75, 0, 0.02), (0, 0, -1), 0.3, 0.3, 0.05, 20)
    d = rcut(d, union(cylz(p, -0.4, 0.3, 0.36, 22.05, 0), cylz(p, -0.4, 0.3, 0.33, 5.75, 0)), 0.02)
    return union(d, s1, s2)


def floorplate(p):
    x, y, z = ax(p)
    a = box2(x - (MAG[0] + MAG[1] + 0.2) / 2, y, (MAG[1] - MAG[0]) / 2 + 0.1, 1.27, 0.2)
    bulge = -0.035 + 0.02 * y * y
    d = rinter(rinter(a, bulge - z, 0.05), z - 0.33, 0.03)
    hinge = cyly(p, -0.75, 0.75, 0.2, MAG[1] + 0.12, 0.12, 0.05)
    d = runion(d, hinge, 0.05)
    line = torch.maximum((a + 0.22).abs() - 0.025, z - (bulge + 0.03))
    return rcut(d, line, 0.015)


def magazine_box(p):
    x0, x1 = MAG
    o = aabb(p, (x0 - 0.1, -1.32, 0.36), (x1 + 0.1, 1.32, B - 1.5), 0.12)
    i = aabb(p, (x0, -1.24, -1), (x1, 1.24, B), 0.1)
    return rcut(o, i, 0.02)


FOLLOWER_TOP = B - 1.06


def follower(p):
    x, y, z = ax(p, (0, 0, FOLLOWER_TOP))
    a = box2(x - (MAG[0] + MAG[1]) / 2, y, (MAG[1] - MAG[0]) / 2 - 0.12, 1.16, 0.15)
    top = torch.where(y < 0, torch.zeros_like(y), torch.zeros_like(y)) + 0.36 * torch.sigmoid((y - 0.05) / 0.09) - 0.36 + 0.36 * 0
    d = rinter(rinter(a, z - top, 0.05), -0.62 - z, 0.03)
    return smax(d, -(torch.sqrt((y + 0.55) ** 2 + (z - 0.42) ** 2) - 0.68), 0.08)


def magazine_spring(p):
    """Flat W spring between the floorplate and the follower, modelled in the compressed state of a full magazine."""
    pts = [(13.0, 0, 0.45), (20.2, 0, 0.62), (13.2, 0, 0.8), (20.2, 0, 0.98), (13.2, 0, 1.16), (20.0, 0, 1.3)]
    q = torch.stack([p[:, 0], torch.zeros_like(p[:, 0]), p[:, 2]], 1)
    return extrude(capsule_chain(q, pts, [0.035] * len(pts)), p[:, 1], 0.45, 0.02)


# ---------------------------------------------------------------- receiver
def receiver(p):
    x, y, z = ax(p, (0, 0, B))
    r = torch.sqrt(y * y + z * z)
    body = cylx(p, 8.6, 26.25, 1.64, 0, B, 0.05)
    flat = aabb(p, (8.6, -1.14, B - 1.62), (26.2, 1.14, B), 0.08)
    d = runion(body, flat, 0.15)
    d = runion(d, cylx(p, 8.6, 11.95, 1.71, 0, B, 0.06), 0.05)
    d = runion(d, cylx(p, 21.55, 26.25, 1.71, 0, B, 0.06), 0.05)
    # tang with a round end
    t2 = box2(x - 5.4, y, 3.4, 0.97, 0.95)
    tang = extrude(t2, z + 1.42, 0.42, 0.06)
    d = runion(d, tang, 0.12)
    # loading port, open to the upper right
    port = aabb(p, (12.15, -0.62, B - 0.42), (21.35, 4, B + 4), 0.3)
    d = rcut(d, port, 0.06)
    # raceway, locking recess, thread seat of the barrel
    d = rcut(d, cylx(p, 0, 24.7, BOLT_R + 0.03, 0, B), 0.05)
    ang = torch.atan2(y, z)
    seg = (torch.remainder(ang + math.pi / 3 + math.pi, 2 * math.pi / 3) - math.pi / 3).abs()   # ring between the lugs
    d = cut(d, cylx(p, 22.45, 24.7, 1.2, 0, B))
    d = cut(d, cylx(p, 24.0, 27, 1.36, 0, B))
    # opening above the magazine with feed lips
    lips = aabb(p, (12.05, -0.86, B - 3), (21.15, 0.86, B - 0.2), 0.15)
    d = rcut(d, lips, 0.06)
    # feed ramp
    n = torch.maximum((y.abs() - 0.62), torch.maximum((x - 22.4), torch.maximum(20.8 - x, 0.42 * (x - 21.0) - (z + 1.45))))
    d = rcut(d, torch.maximum(n, z), 0.05)
    # trigger housing opening, gas port, ejector slot at the left
    d = rcut(d, aabb(p, (7.8, -0.4, B - 3), (10.4, 0.4, B - 1.2)), 0.03)
    d = rcut(d, cyl(p, (23.4, 0, B), (23.4, 3, B + 0.6), 0.13), 0.03)
    # bolt handle root clearance and the sloped cam at the back of the bridge
    d = rcut(d, aabb(p, (6.8, -1.8, B - 0.98), (8.72, 3, B + 3)), 0.04)
    # two fine lines around the front ring as in the reference
    ln = torch.minimum((x - 21.95).abs(), torch.minimum((x - 25.85).abs(), (x - 11.6).abs())) - 0.022
    d = rcut(d, torch.maximum(ln, 1.685 - r), 0.012)
    # screw heads that hold the base, visible at the ends of the rail
    return d


def bolt_stop(p):
    x, y, z = ax(p, (10.2, -1.72, B - 0.05))
    d = box(p, (10.2, -1.72, B - 0.05), (1.25, 0.2, 0.36), 0.12)
    ser = torch.maximum((torch.remainder(x, 0.16) - 0.08).abs() - 0.03, torch.maximum(x + 0.35, y + 0.16))
    d = rcut(d, ser, 0.012)
    return union(d, cyl(p, (10.75, -1.6, B - 0.05), (10.75, -2.0, B - 0.05), 0.17, 0.04))


# ---------------------------------------------------------------- barrel
def front_sight(p):
    x, y, z = ax(p, (0, 0, B))
    rb = BARREL_R(x)
    r = torch.sqrt(y * y + z * z)
    band = rinter(r - rb - 0.055, (x - 81.6).abs() - 1.35, 0.03)
    band = cut(band, r - rb + 0.02)
    # ramp seen from the side
    ramp = extrude(poly2(x, z, [(78.6, 0.8), (80.9, 1.42), (82.75, 1.42), (82.95, 0.8)]), y, 0.3, 0.05)
    blade = extrude(poly2(x, z, [(80.95, 1.3), (82.2, 1.92), (82.45, 1.92), (82.45, 1.3)]), y, 0.07, 0.02)
    bead = cylx(p, 82.05, 82.32, 0.115, 0, B + 1.95, 0.03)
    q = torch.sqrt(y * y + (z - 1.86) ** 2)
    hood = rinter((q - 0.62).abs() - 0.05, (x - 81.85).abs() - 0.62, 0.03)
    hood = smax(hood, 1.3 - z, 0.05)
    feet = extrude(box2(y.abs() - 0.46, z - 1.35, 0.13, 0.14, 0.04), x - 81.85, 0.62, 0.03)
    s = runion(ramp, band, 0.12)
    s = cut(s, r - rb + 0.03)
    return union(s, blade, bead, runion(hood, feet, 0.06))


# ---------------------------------------------------------------- bolt
def lug_sector(p, half, phase=0.0):
    """Three sectors of half angle 'half' degrees: signed distance, negative inside."""
    y, z = p[:, 1], p[:, 2] - B
    r = torch.sqrt(y * y + z * z)
    a = torch.remainder(torch.atan2(y, z) - math.radians(phase) + math.pi / 3, 2 * math.pi / 3) - math.pi / 3
    return r * torch.sin(torch.clamp(a.abs() - math.radians(half), -1.5, 1.5))


def bolt(p):
    x, y, z = ax(p, (0, 0, B))
    body = cylx(p, 7.6, BREECH, BOLT_R, 0, B, 0.04)
    # between the three lugs the nose is thinner
    nose = torch.maximum(torch.maximum(21.9 - x, 0.76 - torch.sqrt(y * y + z * z)), -lug_sector(p, 27))
    d = rcut(body, nose, 0.04)
    d = rcut(d, cylx(p, BREECH - 0.14, BREECH + 1, 0.695, 0, B), 0.02)           # bolt face
    d = cut(d, cylx(p, BREECH - 0.6, BREECH + 1, 0.10, 0, B))                    # firing pin
    ej = rotx(p, 200, B)
    d = cut(d, cylx(ej, BREECH - 0.6, BREECH + 1, 0.15, 0, B + 0.44))            # ejector
    d = union(d, cylx(ej, BREECH - 1, BREECH - 0.06, 0.13, 0, B + 0.44, 0.03), cylx(p, BREECH - 1, BREECH - 0.2, 0.085, 0, B, 0.03))
    # flutes that carry oil: three shallow long grooves
    fl = torch.maximum(-lug_sector(p, 60 - 6.5, 0), torch.maximum(BOLT_R - 0.05 - torch.sqrt(y * y + z * z), (x - 15.2).abs() - 5.2))
    d = rcut(d, fl, 0.03)
    # seat of the extractor on the upper right lug
    d = rcut(d, extractor_box(p, 0.02), 0.015)
    # collar with the handle
    collar = cylx(p, 7.05, 8.42, 1.46, 0, B, 0.09)
    groove = torch.maximum((x - 8.18).abs() - 0.03, 1.42 - torch.sqrt(y * y + z * z))
    collar = rcut(collar, groove, 0.02)
    root = sphere(p, (HX, 1.05, B - 0.4), 0.62)
    d = runion(d, smin(collar, root, 0.5), 0.06)
    path = spline([(HX, 1.15, B - 0.35), (HX - 0.02, 2.05, B - 0.95), (HX - 0.12, 2.95, B - 1.85), (HX - 0.28, 3.62, B - 2.72), KNOB], 5)
    rad = np.interp(np.linspace(0, 1, len(path)), [0, 0.35, 0.7, 1], [0.5, 0.42, 0.37, 0.42])
    d = smin(d, capsule_chain(p, path, rad), 0.45)
    k = sphere(p, KNOB, KNOB_R)
    d = smin(d, k, 0.22)
    return d


EXTR_ANG = 60.0       # angle from the top toward the right, on a lug


def extractor_box(p, g=0.0):
    q = rotx(p, 90 - EXTR_ANG, B)        # brings the lug to +Y
    return box(q, (22.75, BOLT_R - 0.05, B), (1.28 + g, 0.2 + g, 0.26 + g), 0.03)


def extractor(p):
    q = rotx(p, 90 - EXTR_ANG, B)
    y, z = q[:, 1], q[:, 2] - B
    d = box(q, (22.75, BOLT_R - 0.05, B), (1.27, 0.2, 0.255), 0.03)
    d = smax(d, torch.sqrt(y * y + z * z) - BOLT_R + 0.004, 0.02)
    hook = box(q, (BREECH - 0.06, 0.72, B), (0.06, 0.12, 0.24), 0.02)
    pin = cyl(q, (22.2, 0.6, B), (22.2, BOLT_R + 0.004, B), 0.08, 0.01)
    line = (torch.sqrt((q[:, 0] - 22.2) ** 2 + z * z) - 0.1).abs() - 0.012
    d = rcut(d, torch.maximum(line, BOLT_R - 0.03 - y), 0.008)
    return union(d, hook, pin)


def shroud(p):
    x, y, z = ax(p, (0, 0, B))
    r = torch.sqrt(y * y + z * z)
    x0, x1 = SHROUD_X
    t = torch.clamp((x1 - x) / (x1 - x0), 0, 1)
    d = r - (1.42 - 0.20 * t * t)
    d = rinter(d, x - x1, 0.05)
    d = rinter(d, -0.955 - z, 0.12)
    # sloped back, slightly hollow, as in Style 01 and 09
    n = np.array([-0.52, 0.854])
    pl = (x - 4.55) * n[0] + (z - 1.42) * n[1] + 0.012 * (x - 2.8) ** 2 - 0.03
    d = smax(d, pl, 0.35)
    d = smax(d, x0 - x, 0.35)
    # flat facets along the shoulders
    f = (y.abs() * 0.62 + z * 0.785) - 1.36
    d = smax(d, f, 0.12)
    # oval seat of the cocking indicator in the slope
    q = p - T([2.75, 0, B + 0.34])
    s = dot(q, [0.854, 0, 0.52])
    oval = box2(s, y, 0.62, 0.30, 0.29)
    dn = dot(q, [-0.52, 0, 0.854])
    d = rcut(d, torch.maximum(oval, -0.12 - dn), 0.03)
    # bore of the bolt sleeve
    d = cut(d, cylx(p, 6.6, 8, 0.9, 0, B))
    # line where the sleeve meets the body
    d = rcut(d, torch.maximum((x - 6.35).abs() - 0.022, 1.375 - r), 0.012)
    return d


def cocking_piece(p):
    q = p - T([2.75, 0, B + 0.34])
    s, dn = dot(q, [0.854, 0, 0.52]), dot(q, [-0.52, 0, 0.854])
    y = p[:, 1]
    d = extrude(box2(s, y, 0.5, 0.225, 0.22), dn + 0.12, 0.13, 0.04)
    mark = torch.maximum(torch.sqrt((s + 0.18) ** 2 + y * y) - 0.1, -0.03 - dn)
    return rcut(d, mark, 0.02)


SAFETY_PIVOT = (5.7, 1.30, B - 0.32)


def safety(p):
    """Small lever on the right of the shroud; turns about the Y axis."""
    c = SAFETY_PIVOT
    hub = cyl(p, (c[0], 1.0, c[2]), (c[0], 1.62, c[2]), 0.3, 0.05)
    q = roty(p, -28, c[0], c[2])
    lever = box(q, (c[0] - 0.62, 1.5, c[2]), (0.62, 0.11, 0.2), 0.09)
    pad = box(q, (c[0] - 1.12, 1.56, c[2] + 0.05), (0.24, 0.19, 0.27), 0.08)
    s = q[:, 0] - (c[0] - 1.12)
    ser = torch.maximum((torch.remainder(s, 0.12) - 0.06).abs() - 0.02, 1.70 - q[:, 1])
    pad = rcut(pad, ser, 0.01)
    return runion(runion(hub, lever, 0.06), pad, 0.06)


TRIGGER_PIVOT = (9.75, 0.0, 1.75)


def trigger(p):
    x, y, z = ax(p)
    path = spline([(9.72, 1.75), (9.55, 0.8), (9.2, 0.0), (8.92, -0.9), (8.98, -1.75), (9.45, -2.55)], 6)
    P3 = [(a, 0, b) for a, b in path]
    rad = np.interp(np.linspace(0, 1, len(P3)), [0, 0.4, 0.8, 1], [0.32, 0.23, 0.17, 0.12])
    d2 = capsule_chain(torch.stack([x, torch.zeros_like(x), z], 1), P3, list(map(float, rad)))
    d = extrude(d2, y, 0.36, 0.12)
    # fine vertical grooves on the face
    g = torch.maximum((torch.remainder(y + 0.05, 0.1) - 0.05).abs() - 0.018, torch.maximum(-(d2 + 0.03), torch.maximum(z - 0.1, -2.2 - z)))
    return rcut(d, torch.maximum(g, x - 9.35), 0.008)


# ---------------------------------------------------------------- scope mount
RAIL_X = (11.1, 24.7)


def scope_base(p):
    x, y, z = ax(p, (0, 0, B))
    c, h = sum(RAIL_X) / 2, (RAIL_X[1] - RAIL_X[0]) / 2
    prof = poly2(y.abs(), z, [(-1, 1.2), (0.78, 1.2), (0.78, 1.72), (0.95, 1.86), (0.95, 2.0), (0.78, 2.14), (-1, 2.14)])
    d = extrude(prof, x - c, h, 0.04)
    # lower saddle ends that sit on the receiver
    d = cut(d, torch.sqrt(y * y + z * z) - 1.655)
    gap = aabb(p, (12.3, -2, B), (21.2, 2, B + 1.72), 0.2)
    d = rcut(d, gap, 0.05)
    # channel along the top, recoil slots
    d = rcut(d, aabb(p, (RAIL_X[0] - 1, -0.32, B + 1.98), (RAIL_X[1] + 1, 0.32, B + 3), 0.05), 0.03)
    for sx in (11.75, 23.9):
        d = rcut(d, aabb(p, (sx - 0.17, -2, B + 1.9), (sx + 0.17, 2, B + 3), 0.03), 0.025)
    for sx in (16.6, 18.8):
        d = rcut(d, cylz(p, B + 1.88, B + 3, 0.26, sx, 0), 0.02)
    # a small step at the ends as in Style 09
    d = rcut(d, aabb(p, (RAIL_X[0] - 1, -2, B + 1.92), (RAIL_X[0] + 0.28, 2, B + 3)), 0.03)
    return d


def ring(p, cx):
    """One scope ring with its foot, clamp screws and cross bolt."""
    x, y, z = ax(p, (cx, 0, SCOPE_Z))
    r = torch.sqrt(y * y + z * z)
    w = RING_W
    d = extrude(r - 1.87, x, w, 0.05)
    # ears with flat tops at both sides of the split
    ear = extrude(box2(y.abs() - 1.78, z + 0.0, 0.36, 0.62, 0.06), x, w, 0.05)
    ear = smax(ear, r - 2.42, 0.1)
    d = runion(d, ear, 0.10)
    # waist and foot
    zf = B + 2.14 - SCOPE_Z
    prof = poly2(y.abs(), z, [(-1, -1.2), (1.72, -0.4), (1.42, -1.25), (1.22, -1.75), (1.30, -2.05), (1.42, -2.2), (1.42, -2.95), (0.98, -2.95),
                              (0.80, zf + 0.0 - 0.02), (-1, zf)])
    foot = extrude(prof, x, w - 0.02, 0.05)
    d = runion(d, foot, 0.12)
    # side relief of the waist seen in Style 09
    d = rcut(d, torch.maximum((r - 1.505), -9 - x), 0.02)
    d = cut(d, torch.maximum(z.abs() - 0.045, 1.4 - y.abs()))
    d = rcut(d, torch.maximum(poly2(y.abs(), z, [(-1, -3.4), (0.97, -3.4), (0.97, -2.56), (0.80, zf), (-1, zf)]), -9 - x), 0.02)
    # clamp screws in the ears
    for sx in (-0.4, 0.4):
        q = torch.sqrt((x - sx) ** 2 + (y.abs() - 1.90) ** 2)
        d = rcut(d, torch.maximum(q - 0.21, 0.36 - z), 0.02)
        head = rinter(q - 0.19, z - 0.55, 0.04)
        head = torch.maximum(head, 0.3 - z)
        hx = hexagon(x - sx, y.abs() - 1.90, 0.095)
        head = rcut(head, torch.maximum(hx, 0.42 - z), 0.01)
        d = union(d, head)
    # cross bolt: nut with a hex socket at the right, slotted round head at the left
    zz = B + 1.98 - SCOPE_Z
    nut = rinter(box2(x, z - zz, 0.46, 0.46, 0.12), y - 1.98, 0.07)
    nut = torch.maximum(nut, 1.3 - y)
    nut = rcut(nut, torch.maximum(hexagon(x, z - zz, 0.2), 1.75 - y), 0.02)
    boss = torch.maximum(rinter(torch.sqrt(x * x + (z - zz) ** 2) - 0.36, y - 2.12, 0.05), 1.3 - y)
    boss = rcut(boss, torch.maximum(hexagon(x, z - zz, 0.2), 1.75 - y), 0.02)
    head = torch.maximum(rinter(torch.sqrt(x * x + (z - zz) ** 2) - 0.48, -y - 2.02, 0.07), y + 1.3)
    a = math.radians(35 if cx > 15 else -20)
    slot = torch.maximum((x * math.cos(a) + (z - zz) * math.sin(a)).abs() - 0.06, y + 1.86)
    head = rcut(head, slot, 0.012)
    d = runion(d, nut, 0.05)
    return union(d, boss, head)


def hexagon(u, v, r):
    d = u.abs()
    for a in (60, 120):
        d = torch.maximum(d, (u * math.cos(math.radians(a)) + v * math.sin(math.radians(a))).abs())
    return d - r


def scope_rings(p):
    return union(ring(p, RING_X[0]), ring(p, RING_X[1]))


def scope_saddle(p):
    """The turret housing in the middle of the tube."""
    x, y, z = ax(p, (TURRET_X, 0, SCOPE_Z))
    r = torch.sqrt(y * y + z * z)
    d = extrude(r - 1.62, x, 1.75, 0.3)
    top = extrude(torch.sqrt(x * x + y * y) - 1.42, z - 0.95, 1.0, 0.08)
    side = extrude(torch.sqrt(x * x + z * z) - 1.42, y, 1.95, 0.12)
    d = smin(smin(d, top, 0.8), side, 0.8)
    d = rcut(d, torch.maximum(torch.sqrt(x * x + z * z) - 1.16, 1.87 - y.abs()), 0.04)
    return cut(d, r - 1.44)


# ---------------------------------------------------------------- everything that a hand can touch
SOLIDS = dict(stock=stock, butt_pad=butt_pad, pad_spacer=pad_spacer, grip_cap=grip_cap, grip_cap_screw=grip_cap_screw, sling_studs=sling_studs,
              bottom_metal=bottom_metal, floorplate=floorplate, magazine_box=magazine_box, follower=follower, magazine_spring=magazine_spring,
              receiver=receiver, bolt_stop=bolt_stop, front_sight=front_sight, bolt=bolt, extractor=extractor, shroud=shroud, cocking_piece=cocking_piece,
              safety=safety, trigger=trigger, scope_base=scope_base, scope_rings=scope_rings, scope_saddle=scope_saddle)
BOX = dict(stock=((-24.2, -2.8, -10), (52.4, 2.8, 5.6)), butt_pad=((-26, -2.4, -10), (-24.4, 2.4, 4.2)), pad_spacer=((-24.55, -2.4, -10), (-24.2, 2.4, 4.2)),
           grip_cap=((-6.4, -2.4, -7.7), (0, 2.4, -6.2)), grip_cap_screw=((-3.6, -.4, -7.6), (-2.6, .4, -6.3)), sling_studs=((-21.2, -.5, -10), (49.4, .5, 2.7)),
           bottom_metal=((4.4, -1.8, -4.1), (22.6, 1.8, .5)), floorplate=((11.9, -1.4, -.2), (21.8, 1.4, .4)), magazine_box=((11.8, -1.4, .3), (21.5, 1.4, 4.2)),
           follower=((11.9, -1.3, B - 1.8), (21.3, 1.3, B - .9)), magazine_spring=((12.8, -.5, .3), (20.5, .5, 1.5)),
           receiver=((1.8, -1.8, B - 1.9), (26.4, 1.8, B + 1.8)), bolt_stop=((8.8, -2.1, B - .5), (11.6, -1.4, B + .4)),
           front_sight=((78.4, -1.1, B - 1.1), (83.1, 1.1, B + 2.7)), bolt=((6.15, -1.5, B - 4.7), (24.1, 5.3, B + 1.6)),
           extractor=((21.4, .3, B), (24.1, 1.1, B + 1)), shroud=((1.2, -1.5, B - 1), (7.05, 1.5, B + 1.5)), cocking_piece=((2, -.3, B - .2), (3.5, .3, B + .8)),
           safety=((3.9, .9, B - 1.0), (6.1, 1.85, B + 0.6)), trigger=((8.6, -.4, -2.9), (10.2, .4, 2.2)), scope_base=((11, -1, B + 1.2), (24.8, 1, B + 2.2)),
           scope_rings=((11.7, -2.6, B + 1.2), (23.9, 2.6, SCOPE_Z + 2)), scope_saddle=((15.8, -2.1, SCOPE_Z - 1.8), (19.8, 2.1, SCOPE_Z + 2.05)))
# grid step in cm and triangle target after reduction
RES = dict(stock=(0.038, 84000), butt_pad=(0.05, 9000), pad_spacer=(0.05, 3000), grip_cap=(0.035, 7000), grip_cap_screw=(0.02, 1500), sling_studs=(0.02, 7000),
           bottom_metal=(0.03, 26000), floorplate=(0.03, 6000), magazine_box=(0.03, 2500), follower=(0.035, 3000), magazine_spring=(0.03, 2500),
           receiver=(0.03, 44000), bolt_stop=(0.015, 4000), front_sight=(0.02, 14000), bolt=(0.03, 34000), extractor=(0.012, 4000), shroud=(0.025, 16000),
           cocking_piece=(0.012, 2000), safety=(0.015, 7000), trigger=(0.015, 9000), scope_base=(0.025, 14000), scope_rings=(0.022, 44000), scope_saddle=(0.025, 16000))


# lathe outlines of the scope and the barrel as distances for the contact field
def scope_solid(p):
    x = p[:, 0]
    r = torch.sqrt(p[:, 1] ** 2 + (p[:, 2] - SCOPE_Z) ** 2)
    prof = [(SC0, 0), (SC0, 2.18), (6.4, 2.22), (8.6, 1.95), (10.3, 1.95), (10.9, 1.5), (24.6, 1.5), (29.3, 2.42), (SC1, 2.47), (SC1, 0), (SC1, -1), (SC0, -1)]
    d = poly2(x, r, prof)
    cap = cylz(p, SCOPE_Z + 1.9, SCOPE_Z + 3.35, 1.36, TURRET_X, 0, 0.05)
    return union(d, cap, cyly(p, -2.2, 2.2, 1.15, TURRET_X, SCOPE_Z, 0.05))


def barrel_solid(p):
    r = torch.sqrt(p[:, 1] ** 2 + (p[:, 2] - B) ** 2)
    return torch.maximum(r - BARREL_R(p[:, 0]), (p[:, 0] - 55.0).abs() - 29.0)


def bounded(f, name):
    lo, hi = (T(v) for v in BOX[name])
    c, h = (lo + hi) / 2, (hi - lo) / 2

    def g(p, d):
        """min(d, f(p)), f evaluated only where its box can win."""
        b = torch.linalg.norm(torch.clamp((p - c).abs() - h, min=0), dim=1)
        i = (b < d).nonzero()[:, 0]
        if len(i):
            d[i] = torch.minimum(d[i], f(p[i]))
        return d
    return g


BOX["scope_solid"] = ((SC0, -2.6, SCOPE_Z - 2.6), (SC1, 2.6, SCOPE_Z + 3.4))
BOX["barrel_solid"] = ((25.9, -1.6, B - 1.6), (MUZZLE, 1.6, B + 1.6))


def stock_closed(p):
    d = torch.maximum(torch.maximum(smax(stock_raw(p), p[:, 0] - FORE_TIP, 2.2), cap_plane(p)), pad_plane(p))
    return cut(d, stock_cuts(p))


STATIC = [("stock", stock_closed), ("butt_pad", butt_pad), ("grip_cap", grip_cap), ("bottom_metal", bottom_metal), ("floorplate", floorplate), ("receiver", receiver),
          ("scope_base", scope_base), ("scope_rings", scope_rings), ("scope_saddle", scope_saddle), ("front_sight", front_sight), ("scope_solid", scope_solid),
          ("barrel_solid", barrel_solid), ("trigger", trigger), ("sling_studs", sling_studs), ("bolt_stop", bolt_stop)]
MOVING = [("bolt", bolt), ("shroud", shroud), ("safety", safety), ("cocking_piece", cocking_piece)]


def whole(p, bolt_too=True):
    d = torch.full((len(p),), 1e3, device=p.device)
    for n, f in STATIC + (MOVING if bolt_too else []):
        d = bounded(f, n)(p, d)
    return d


# ---------------------------------------------------------------- turning parts of the scope
def mag_ring(p):
    """Magnification ring: raised blocks with fine ribs between plain collars (References/rifle/scope.png)."""
    x, y, z = ax(p, (9.55, 0, SCOPE_Z))
    r = torch.sqrt(y * y + z * z)
    a = torch.atan2(y, z)
    d = extrude(r - 1.955, x, 0.95, 0.05)
    n = 30
    s = (torch.remainder(a * n / (2 * math.pi), 1) - 0.5).abs() * (2 * math.pi / n) * 2.0        # distance from the middle of a block, cm
    block = extrude(torch.maximum(r - 2.045, s - 0.165), x + 0.05, 0.62, 0.035)
    d = runion(d, block, 0.03)
    d = rcut(d, torch.maximum((x - 0.72).abs() - 0.025, 1.92 - r), 0.015)
    # the lug that the thumb pushes
    q = rotx(p, 35, SCOPE_Z)
    lug = box(q, (9.5, 0, SCOPE_Z + 2.05), (0.62, 0.17, 0.2), 0.08)
    d = runion(d, lug, 0.06)
    return cut(d, r - 1.80)


def turret_top(p):
    x, y, z = ax(p, (TURRET_X, 0, SCOPE_Z + 1.96))
    r = torch.sqrt(x * x + y * y)
    a = torch.atan2(y, x)
    d = extrude(r - 1.24, z - 0.16, 0.16, 0.03)
    d = union(d, extrude(r - 1.31, z - 0.50, 0.155, 0.04))
    d = union(d, extrude(r - 1.22, z - 0.5, 0.3, 0.02))
    cap = extrude(r - 1.37, z - 1.03, 0.36, 0.09)
    n = 26
    s = torch.remainder(a * n / (2 * math.pi), 1) - 0.5
    u = s * 2 * math.pi / n * 1.37
    fl = torch.sqrt(u * u + (r - 1.415) ** 2) - 0.098
    cap = rcut(cap, torch.maximum(fl, 0.80 - z), 0.03)
    dish = extrude(r - 1.08, z - 1.42, 0.06, 0.02)
    cap = rcut(cap, dish, 0.03)
    return union(d, cap)


def turret_side(p):
    x, y, z = ax(p, (TURRET_X, 0, SCOPE_Z))
    r = torch.sqrt(x * x + z * z)
    a = torch.atan2(z, x)
    d = extrude(r - 1.13, y.abs() - 2.0, 0.16, 0.06)
    s = (torch.remainder(a * 60 / (2 * math.pi), 1) - 0.5).abs() * 2 * math.pi / 60 * 1.13
    rib = torch.maximum(0.035 - s, torch.maximum(1.115 - r, (y.abs() - 2.02).abs() - 0.09))
    d = rcut(d, rib, 0.01)
    for sx in (-0.62, 0.62):
        d = rcut(d, torch.maximum(torch.sqrt((x - sx) ** 2 + z * z) - 0.075, 2.08 - y.abs()), 0.015)
    return d


SOLIDS.update(mag_ring=mag_ring, turret_top=turret_top, turret_side=turret_side)
BOX.update(mag_ring=((8.5, -2.4, SCOPE_Z - 2.4), (10.6, 2.4, SCOPE_Z + 2.4)), turret_top=((16.3, -1.5, SCOPE_Z + 1.9), (19.3, 1.5, SCOPE_Z + 3.45)),
           turret_side=((16.6, -2.25, SCOPE_Z - 1.2), (19, 2.25, SCOPE_Z + 1.2)))
RES.update(mag_ring=(0.022, 26000), turret_top=(0.02, 22000), turret_side=(0.018, 14000))
