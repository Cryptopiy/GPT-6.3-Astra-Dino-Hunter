"""Metal parts, scope, mounts, cartridges. Millimetres, bore axis = X axis, trigger blade at x = 0. See kit.py for the axes."""
import numpy as np
from math import pi, cos, sin
from kit import *

# ---- main numbers (mm) ----
FACE = 190.0            # x of the bolt face when closed
MUZZLE = 750.0
TRAVEL = 108.0          # bolt travel
TURN = -66.0            # bolt rotation about +X when opened (degrees)
HANDLE = 214.0          # theta of the knob when closed
RB = 8.9                # bolt body radius
RR = 16.2               # receiver radius
PORT = (76.0, 171.0, 97.0, 186.0)   # x0,x1,theta0,theta1
MAG = (83.0, 172.0)
MAGW = 11.0
SC_Z = 42.8             # scope axis height
TUBE = 12.7
SX = 107.0                # turret saddle
RING_X = (54.0, 157.0)
REAR_LENS, FRONT_LENS = -52.0, 251.0
TANG = -83.0
TR = 16.75               # radius of the trough behind the bridge
FLOOR_Z = None


def recv_R(x):
    x = np.asarray(x, float); st = lambda a: np.clip((x - a) / .5, 0, 1)
    return RR + .6 * (1 - st(45.5)) + .6 * st(166.5) - .45 * np.exp(-((x - 14.0) / .35) ** 2)


def bore_R(x, th):
    """inner surface of the receiver: raceways at theta 0 and 180, lug recess in front."""
    x = np.asarray(x, float); d = np.degrees(np.abs((np.asarray(th) + pi / 2) % pi - pi / 2))
    s = np.clip((31 - d) / 4.5, 0, 1); s = s * s * (3 - 2 * s)
    q = np.clip((x - 174.5) / .8, 0, 1) * (1 - np.clip((x - 190.5) / .5, 0, 1))
    return 9.35 + 3.75 * np.maximum(s, q)


def polar(R_): return lambda u, v, w: np.stack([np.asarray(u), (R_(u, v) + w) * np.cos(v), (R_(u, v) + w) * np.sin(v)], -1)


def grid_points(x0, x1, y0, y1, dx, dy, loops, margin):
    X, Y = np.meshgrid(np.arange(x0 + dx / 2, x1, dx), np.arange(y0 + dy / 2, y1, dy)); q = np.stack([X.ravel(), Y.ravel()], 1)
    m = inside(loops[0], q) & (dist_poly(loops[0], q) > margin)
    for h in loops[1:]: m &= ~inside(h, q) & (dist_poly(h, q) > margin)
    return q[m]


def dense(p, step):
    out = []
    for a, b in zip(p, np.roll(p, -1, 0)):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / step))); out += [a + (b - a) * i / n for i in range(n)]
    return np.array(out)


def barrel(M):
    M.set(mat="metal", bone="rifle", part="barrel", smooth=40)
    p = [(204.6, 12), (204.6, 14.9), (226, 14.7), (248, 13.8), (275, 12.8), (330, 11.95), (430, 11.0), (560, 10.05), (707.2, 9.35)]
    body = spline(np.array(p[2:]), step=13)
    prof = np.concatenate([fillet([p[0], p[1], p[2]], [0, .5, 0]), body[1:]])
    prof = np.concatenate([prof, [(707.5, 9.0), (708.3, 9.0), (708.6, 9.75), (709.2, 10.05)], np.array([(720, 10.05), (735, 10.05)]),
                           fillet([(738, 10.05), (MUZZLE + .8, 10.05), (MUZZLE + .8, 6.6), (MUZZLE - .4, 6.1), (MUZZLE - 1.2, 4.35)], [0, 1.9, .5, .4, 0], seg=7)])
    c = np.argmin(abs(prof[:, 0] - 440)); revolve(M, prof[:c + 1], seg=52, split=False); revolve(M, prof[c:], seg=52)
    # rifled bore
    n = 48; th = np.linspace(0, 2 * pi, n + 1); xs = np.r_[MUZZLE - 1.2, MUZZLE - 1.6, np.linspace(MUZZLE - 6, MUZZLE - 70, 9)]
    P = []
    for i, x in enumerate(xs):
        g = np.clip((np.cos(6 * (th - (x - MUZZLE) * 2 * pi / 254)) + .25) * 4, 0, 1); r = 4.35 if i == 0 else 3.81 + .16 * g
        P.append(np.stack([np.full(n + 1, x), r * np.cos(th), r * np.sin(th)], 1))
    grid(M, np.stack(P), True, dens=.5)
    revolve(M, [(MUZZLE - 70, 4.1), (MUZZLE - 70.1, 0.01)], seg=24, flip=True)
    # breech: cone face, chamber
    revolve(M, fillet([(190.6, 13.2), (190.9, 9.2), (194.2, 6.9), (196.5, 6.1), (246, 5.75), (252, 4.4), (285, 4.2), (285.1, .01)], [0, .5, .8, .6, 0, 0, 0, 0]), seg=48, flip=True, part="chamber", dens=.6)
    # front sight: ramp with cross hole + blade with bead
    M.set(part="fsight")
    o = fillet([(708.5, 8.6), (747, 8.6), (747.3, 15.6), (744.5, 17.4), (735.5, 17.0), (725, 13.2), (708.5, 9.7)], [0, 0, 1.2, 1.5, 6, 8, 0], True, seg=6)
    fy = lambda u, v, w: np.stack([u, -np.asarray(w), v], -1)
    extrude(M, o, -3.7, 3.7, 1.1, fy, holes=[circle((740.2, 13.6), 1.9, 20)], hole_bevel=.4)
    b = fillet([(736.5, 16.4), (743.6, 16.4), (743.6, 21.6), (742.6, 22.2), (740.6, 21.4)], [0, 0, .5, .4, 1.4], True)
    extrude(M, b, -.95, .95, .3, fy)
    revolve(M, fillet([(-.7, .01), (-.7, .95), (.1, .95), (.35, .01)], [0, .25, .3, 0], seg=3), Frame((743.4, 0, 21.0)), seg=16, mat="scope", part="bead", tag=2)


def receiver(M):
    M.set(mat="metal", bone="rifle", part="receiver", smooth=42)
    x0, x1, t0, t1 = 2.0, 204.8, R(-16), R(196); k = RR
    # outer skin in (x, theta*k), hole for the port
    outer = dense(np.array([(x0, t0 * k), (x1, t0 * k), (x1, t1 * k), (x0, t1 * k)]), 3.0)
    P0, P1, a0, a1 = PORT
    port = dense(fillet([(P0, R(a0) * k), (P1, R(a0) * k), (P1, R(a1) * k), (P0, R(a1) * k)], [5, 5, 6, 6], True, seg=8), 2.6)
    f = lambda u, v, w: polar(lambda x, t: recv_R(x))(u, np.asarray(v) / k, w)
    bev = .6; q = np.linspace(0, pi / 2, 4); rings = [(bev * (1 - sin(t)), -bev * (1 - cos(t))) for t in q[::-1]]   # from skin to wall
    hole0 = offset(ccw(port), -bev)
    ob = offset(outer, bev)
    xs = np.r_[13.4, 13.7, 14.0, 14.3, 14.6, 45.3, 45.5, 46.0, 46.2, 166.3, 166.5, 167.0, 167.2]
    ys = np.arange(t0 * k + 2, t1 * k - 1.2, 2.4)
    pts = np.stack(np.meshgrid(xs, ys), -1).reshape(-1, 2)
    m = inside(ob, pts) & ~inside(hole0, pts) & (dist_poly(hole0, pts) > .25); pts = pts[m]
    g = grid_points(x0, x1, t0 * k, t1 * k, 8, 2.4, [ob, hole0], 1.0)
    g = g[np.abs(g[:, 0][:, None] - xs[None]).min(1) > 1.2]
    P, T, _ = cdt([ob, hole0], np.concatenate([pts, g]))
    M.add(f(P[:, 0], P[:, 1], 0 * P[:, 0]), T[:, ::-1], P)
    def strip(loops3, flip, part="receiver", **kw):
        Q = np.stack([np.concatenate([l, l[:1]]) for l in loops3]); grid(M, Q, flip, part=part, **kw)
    def ring(poly, sgn): return [f(*(offset(poly, sgn * i).T if i > 0 else poly.T), np.full(len(poly), w)) for i, w in rings]
    # rear and front faces with a rounded edge
    lo = ring(outer, 1); inner_o = outer.copy()
    rin = np.where(outer[:, 0] < 50, 9.4, 12.5); th = outer[:, 1] / k
    lo.append(np.stack([outer[:, 0], rin * np.cos(th), rin * np.sin(th)], 1)); strip(lo, True)
    # port wall down to the inner surface
    pc = ccw(port); lp = [f(*offset(pc, -i).T, np.full(len(pc), w)) for i, w in rings]; th = pc[:, 1] / k
    ri = bore_R(pc[:, 0], th); lp.append(np.stack([pc[:, 0], (ri + .3) * np.cos(th), (ri + .3) * np.sin(th)], 1))
    pi_ = offset(pc, -.3); th2 = pi_[:, 1] / k; r2 = bore_R(pi_[:, 0], th2); inn = np.stack([pi_[:, 0], r2 * np.cos(th2), r2 * np.sin(th2)], 1); lp.append(inn)
    strip(lp, False)
    # inner surface, unrolled around the port side: theta from 90-360.. ; cut at the top left where it is never seen
    s0, s1 = R(60), R(420); kk = 9.35
    frame = dense(np.array([(x0, s0 * kk), (191.0, s0 * kk), (191.0, s1 * kk), (x0, s1 * kk)]), 3.0)
    h1 = np.stack([pi_[:, 0], th2 * kk], 1)
    mh = dense(fillet([(MAG[0], R(270 - 52) * kk), (MAG[1], R(270 - 52) * kk), (MAG[1], R(270 + 52) * kk), (MAG[0], R(270 + 52) * kk)], 3, True, seg=4), 2.4)
    tl = [d + c for c in (0, 180, 360) for d in (-31, -28.8, -26.5, 26.5, 28.8, 31)] ; tl = [t for t in tl if 61 < t < 419]
    xs = np.r_[np.arange(5, 174, 6.), 174.5, 175.3, 180, 185, 190.4]
    pp = np.stack(np.meshgrid(xs, R(np.array(tl)) * kk), -1).reshape(-1, 2); pp = np.concatenate([pp, np.stack(np.meshgrid(xs, R(np.r_[np.arange(66, 150, 9), np.arange(212, 330, 9), np.arange(394, 419, 9), 170, 180, 190, 350, 360, 370.]) * kk), -1).reshape(-1, 2)])
    m = inside(frame, pp) & ~inside(h1, pp) & ~inside(mh, pp) & (dist_poly(h1, pp) > .5) & (dist_poly(mh, pp) > .5) & (dist_poly(frame, pp) > .5)
    lines = [np.array([(x0 + 1.5, R(t) * kk), (190.0, R(t) * kk)]) for t in tl] + [np.array([(x, R(61.5) * kk), (x, R(418.5) * kk)]) for x in (174.5, 175.3)]
    holes = [ccw(h1), ccw(mh)]; P, T, _ = cdt([frame] + holes, pp[m], edges_extra=lines, keep=lambda c: inside(frame, c) & ~inside(holes[0], c) & ~inside(holes[1], c)); th = P[:, 1] / kk; r = bore_R(P[:, 0], th)
    M.add(np.stack([P[:, 0], r * np.cos(th), r * np.sin(th)], 1), T, P, part="raceway", dens=.6)
    # feed lips -> magazine box
    m_ = ccw(mh); th = m_[:, 1] / kk; r = bore_R(m_[:, 0], th); l0 = np.stack([m_[:, 0], r * np.cos(th), r * np.sin(th)], 1)
    cx = sum(MAG) / 2; box = fillet([(MAG[0], -MAGW), (MAG[1], -MAGW), (MAG[1], MAGW), (MAG[0], MAGW)], 2.0, True, seg=4)
    ang = np.unwrap(np.arctan2(l0[:, 1] * 4, l0[:, 0] - cx))
    # project loop points sideways onto the box
    def to_box(l):
        d = np.stack([l[:, 0] - cx, l[:, 1]], 1); sx = (MAG[1] - MAG[0]) / 2; hw = np.abs(l0[:, 1]).max()
        return np.stack([l[:, 0], d[:, 1] / hw * MAGW], 1)
    b = to_box(l0); l1 = l0.copy(); l1[:, 2] -= 2.2; l2 = np.stack([b[:, 0], b[:, 1], np.full(len(b), l1[:, 2].min() - 1.5)], 1); l3 = l2.copy(); l3[:, 2] = -59.0
    strip([l0, l1, l2, .5 * (l2 + l3), l3], True, part="magbox", dens=.5)
    # tang trough behind the bridge
    n = 25; xs = np.r_[2.2, np.linspace(-6, TANG + 8, 14), TANG + 5, TANG + 3.4]; G = []
    for x in xs:
        z = min(-2.5, M.rim(x) - .7); a = np.degrees(np.arcsin(np.clip(-z / TR, 0, 1))); th = R(np.linspace(180 + a, 360 - a, n)); G.append(np.stack([np.full(n, x), (TR - .05) * np.cos(th), (TR - .05) * np.sin(th)], 1))
    grid(M, np.stack(G), True, part="tang", dens=.7)
    revolve(M, [(2.0, TR + .1), (2.0, 9.4)], seg=48, a0=196, a1=344, part="tang", flip=True)


def stem():
    """centre line and radius of the bolt handle, closed"""
    pr = np.array([(-3.3, 12.6, 178), (-3.3, 16.6, 186), (-3.6, 21.4, 195.5), (-4.6, 27.2, 204), (-6.0, 33.2, 209.5), (-7.6, 39.4, HANDLE)])
    path = spline(np.stack([pr[:, 0], pr[:, 1] * np.cos(R(pr[:, 2])), pr[:, 1] * np.sin(R(pr[:, 2]))], 1), 26); t = np.linspace(0, 1, 26)
    return path, np.interp(t, [0, .18, .5, .85, 1], [5.0, 4.9, 4.4, 4.05, 4.3]), np.interp(t, [0, .18, .5, .85, 1], [6.4, 5.8, 4.5, 4.05, 4.3])


def handle(M):
    """bolt: body, lugs, collar, handle, knob; shroud (slides only); cocking piece."""
    M.set(mat="metal", bone="bolt", part="boltbody", smooth=42, tag=1)
    revolve(M, np.concatenate([[(12.5, RB)], np.stack([np.linspace(20, 170, 6), np.full(6, RB)], 1), fillet([(176, RB), (FACE - .6, RB), (FACE - .6, 6.35), (FACE - 3.4, 6.35), (FACE - 3.4, 1.0), (FACE - 6, 1.0), (FACE - 6, .01)], [0, .7, .5, .3, .15, 0, 0], seg=3)]), seg=52)
    f = lambda u, v, w: np.stack([u, (RB + np.asarray(w)) * np.cos(np.asarray(v) / -11.), (RB + np.asarray(w)) * np.sin(np.asarray(v) / -11.)], -1); mir = np.array([1, -1.])
    for c in (0 - TURN, 180 - TURN):     # horizontal when the bolt is open
        h = 23.5; o = dense(fillet([(176.8, R(c - h) * 11), (FACE - .8, R(c - h) * 11), (FACE - .8, R(c + h) * 11), (176.8, R(c + h) * 11)], .9, True, seg=3), 1.6)
        ip = grid_points(176.8, FACE - .8, R(c - h) * 11, R(c + h) * 11, 3, 1.5, [ccw(o)], 1.2) * mir; o = o * mir
        extrude(M, o, -1.2, 12.55 - RB, .7, f, bevel0=0, caps=(False, True), interior=ip, part="lug")
    c = 180 - TURN; o = fillet([(FACE - 11, R(c - 8) * 11), (FACE + .1, R(c - 8) * 11), (FACE + .1, R(c + 8) * 11), (FACE - 11, R(c + 8) * 11)], .6, True, seg=3)
    extrude(M, o * mir, 3.0, 4.15, .3, f, part="extractor")     # extractor plate in the lug
    revolve(M, fillet([(FACE - 4, 1.6), (FACE - 1.2, 1.6), (FACE - .9, .01)], [0, .4, 0]), Frame((0, 4.1 * cos(R(0 - TURN)), 4.1 * sin(R(0 - TURN)))), seg=16, part="ejector")
    revolve(M, fillet([(FACE - 5, .85), (FACE - 3.6, .8), (FACE - 3.3, .01)], [0, .3, 0]), seg=12, part="pin", bone="firing_pin")
    # collar
    M.set(tag=0, part="collar")
    revolve(M, fillet([(1.7, 9.0), (1.7, 16.3), (-8.3, 16.3), (-8.3, 9.0)][::-1], [0, .8, .8, 0], seg=5), seg=96)
    # stem: from the collar over the wood to the knob
    M.set(part="handle", smooth=60)
    path, ra, rb = stem()
    sweep(M, path, list(zip(ra, rb)), seg=24, up=(1, 0, 0), cap=(False, False))
    d = path[-1] - path[-4]; d /= np.linalg.norm(d); rk = 12.3; c = path[-1] + d * (rk - .7); M.knob = c
    a = np.linspace(R(172), 0, 30); pf = np.stack([rk * np.cos(a), np.maximum(rk * np.sin(a), .01)], 1); neck = fillet([(-rk - 2.2, 4.35), (-rk - .2, 4.6), tuple(pf[4])], [0, 1.0, 0], seg=4)
    revolve(M, np.concatenate([neck[:-1], pf[4:]]), Frame(c, d, (1, 0, 0) if abs(d[0]) < .9 else (0, 0, 1)), seg=48, split=False, part="knob")
    # shroud: circular, top cut by a long slope, rides in the tang trough
    M.set(bone="shroud", part="shroud", smooth=50)
    n = 72; cz = -12.6; th = R(np.linspace(-90, 270, n + 1)); xs = np.r_[-8.8, -9.1, -9.6, np.linspace(-14, -36, 5), np.linspace(-38, -74, 21), -76.5, -78.5, -79.8, -80.6]
    L = []
    for x in xs:
        Rr = 16.0 - (0.6 if x > -9 else .18 if x > -9.3 else 0) - max(0, (-76 - x)) ** 2 * .10
        zt = 16.05 if x > -38 else 16.05 - 27.6 * (lambda s: s * s * (3 - 2 * s) * .55 + s * .45)(np.clip((-38 - x) / 42.6, 0, 1))
        c, s = np.cos(th), np.sin(th); r1 = -(-cz) * 0 + (-(cz * s) + np.sqrt(np.maximum((cz * s) ** 2 - cz * cz + Rr * Rr, 0)))   # distance to the circle from (0,cz)
        h = zt - cz; hl = h / np.maximum(s, 1e-3); kk = 3.4
        w = 1.0 - .0 * s; r2 = np.where(s > .02, hl, 1e3)
        r = -kk * np.logaddexp(-r1 / kk, -np.minimum(r2, 400) / kk) if x < -38 else r1
        L.append(np.stack([np.full(n + 1, x), r * c, np.maximum(cz + r * s, -15.0 + .35 * np.abs(r * c / 8) ** 2 * 0)], 1))
    L.append(np.stack([np.full(n + 1, -81.0), .55 * (L[-1][:, 1]), cz + .55 * (L[-1][:, 2] - cz)], 1)); M.shroud_end = L[-1][:, 2].max()
    G = np.stack(L); grid(M, G, False)
    c = G[-1][:-1]; m = len(c); M.add(np.concatenate([c, [[-81.1, 0, cz]]]), [(i, m, (i + 1) % m) for i in range(m)], np.concatenate([c[:, 1:], [[0, cz]]]))
    revolve(M, [(-8.8, 15.4), (-8.8, 8)], seg=64, flip=True)
    # cocking piece: round bar parallel to the bore, its end cut along the slope inside a fine ring
    sl = lambda x: np.interp(x, G[3:, 0, 0][::-1], G[3:, n // 2, 2][::-1]); M.slope = sl
    xs_ = np.linspace(-80, -39, 200); zs = sl(xs_); i = np.argmin(np.abs(zs - 2.5)); px, pz = xs_[i], zs[i]; g = (sl(px + 3) - sl(px - 3)) / 6
    nrm = np.array([-g, 0, 1.]); nrm /= np.linalg.norm(nrm); tx = np.array([1, 0, g]); tx /= np.linalg.norm(tx); F = Frame((px, 0, pz), tx, nrm)
    el = lambda a, b, q=40: np.stack([a * np.cos(np.arange(q) * 2 * pi / q), b * np.sin(np.arange(q) * 2 * pi / q)], 1)
    extrude(M, el(9.2, 5.6), -1.5, .45, .4, lambda u, v, w: F(u, v, w), bevel0=0, holes=[el(7.6, 4.1)], hole_bevel=.3, caps=(False, True), part="shroud")
    M.add(F(*np.concatenate([el(7.9, 4.4), [[0, 0]]]).T, np.full(41, -.35)), [(i, (i + 1) % 40, 40) for i in range(40)], np.concatenate([el(7.9, 4.4), [[0, 0]]]), part="shroud", tag=3)
    M.set(bone="firing_pin", part="cocking", tag=1)
    M.cock = np.array([px, 0, pz])
    extrude(M, el(6.6, 3.5), -2.5, 1.5, .8, lambda u, v, w: F(u, v, w), bevel0=0, caps=(False, True))
    M.set(tag=0)


def bottom(M, zb):
    """trigger, guard, floorplate, follower, safety. zb: function x -> z of the stock's lower line."""
    fy = lambda u, v, w: np.stack([u, -np.asarray(w), v], -1)
    M.set(mat="metal", bone="rifle", part="guard", smooth=50)
    z0 = zb(40.) - .0
    # bow: outer and inner curve, thickness varies
    zr = zb(-30.); zf = zb(62.)
    outer = spline([(-41, zb(-41.) - .4), (-33, zr - 2.6), (-25.5, zr - 8.5), (-21.5, zr - 17), (-15, zr - 26.5), (-3, zr - 33.0), (12, zr - 35.2), (28, zr - 34.0), (40.5, zr - 28.6), (47, zr - 19), (50.5, zf - 9), (55.5, zf - 3.2), (62, zf - 1.5)], step=1.5)
    inner = spline([(62, zf + 3.0), (46.5, zf + 1.6), (45.2, zf - 6), (43.0, zr - 16.5), (37.0, zr - 25.2), (26, zr - 30.2), (12, zr - 31.7), (-2, zr - 29.6), (-12, zr - 23.4), (-17.5, zr - 15), (-21, zr - 6), (-22, zr + 1.0), (-41, zb(-41.) + 2.5)], step=1.5)
    extrude(M, np.concatenate([outer, inner]), -5.6, 5.6, 1.7, fy, nb=4)
    # plate under the trigger with slot
    f = lambda u, v, w: np.stack([u, v, zb(u) + np.asarray(w)], -1)
    o = dense(fillet([(-44, -6.6), (60, -6.6), (60, 6.6), (-44, 6.6)], [6, 0, 0, 6], True, seg=8), 3)
    s = fillet([(-13, -2.7), (17, -2.7), (17, 2.7), (-13, 2.7)], 2.5, True, seg=5)
    extrude(M, o, -.35, 2.0, .3, lambda u, v, w: f(u, -np.asarray(v), -np.asarray(w)) if 0 else np.stack([u, v, zb(u) + np.asarray(w)], -1), holes=[s], part="guardplate", bevel1=0, caps=(True, False), interior=grid_points(-44, 60, -6, 6, 4, 3, [ccw(o), s], 1.))
    slot = np.concatenate([s, s[:1]]); grid(M, np.stack([np.stack([slot[:, 0], slot[:, 1], zb(slot[:, 0]) + w], 1) for w in (0, 9)]), True, part="guardplate")
    def screw(x, z, r=3.6, up=-1, bone="rifle"):
        F = Frame((x, 0, z), (0, 0, up), (1, 0, 0)); revolve(M, fillet([(-2, r), (.25, r), (.55, r - .7), (.55, 2.0), (-1.6, 1.9), (-1.6, .01)], [0, .25, 0, .15, .1, 0], seg=3), F, seg=32, bone=bone, part="screw", rmod=lambda x, r_, t: np.where((r_ < 2.5) & (r_ > .1), r_ * (1 - .13 * (.5 + .5 * np.cos(6 * t))), r_))
    screw(-36.5, zb(-36.5) - .35, 3.3)
    # trigger blade, pivot above the plate
    M.set(bone="trigger", part="trigger")
    a = spline([(-3.0, zr + 8), (-1.5, zr - 1), (3.6, zr - 9.5), (5.6, zr - 15), (4.6, zr - 20), (1.0, zr - 24.0)], step=1.2)
    b = spline([(-.6, zr - 25.6), (-1.6, zr - 23.8), (1.2, zr - 19.6), (1.6, zr - 15.2), (-1.6, zr - 9.0), (-7.0, zr - 1), (-8.4, zr + 8)], step=1.2)
    extrude(M, np.concatenate([a, b]), -3.9, 3.9, 1.35, fy, nb=5)
    M.trigger = np.array([-2.0, 0, zr + 7.0]); M.trigger_mid = np.array([4.9, 0, zr - 14.5])
    # floorplate
    M.set(bone="floorplate", part="floorplate", smooth=45)
    x0, x1 = 63.0, 184.0; hw = 11.2
    o = dense(fillet([(x0, -hw), (x1, -hw), (x1, hw), (x0, hw)], [1.2, 5, 5, 1.2], True, seg=6), 4)
    dome = lambda v: 1.0 * (1 - (np.asarray(v) / hw) ** 2)
    f = lambda u, v, w: np.stack([u, v, zb(u) - .9 - dome(v) * (np.asarray(w) < .5) + np.asarray(w)], -1)
    extrude(M, o, 0, 4.0, .6, f, interior=grid_points(x0, x1, -hw, hw, 6, 2.6, [ccw(o)], 1.4))
    M.floor_hinge = np.array([x1 - 1.0, 0, zb(x1) + 1.0])
    # release button in the front of the bow
    M.set(bone="rifle", part="release"); revolve(M, fillet([(0, 2.6), (2.0, 2.6), (2.5, .01)], [0, .6, 0]), Frame((45.5, 0, zf - 7.5), (-1, 0, .1), (0, 1, 0)), seg=20)
    # follower
    M.set(bone="follower", part="follower", tag=1)
    zt = -13.6; o = dense(fillet([(MAG[0] + 1.2, -9.4), (MAG[1] - 2.5, -9.4), (MAG[1] - 2.5, 9.4), (MAG[0] + 1.2, 9.4)], 2.2, True, seg=5), 4)
    step = lambda u, v: 2.6 * (lambda s: s * s * (3 - 2 * s))(np.clip((np.asarray(v) + 1.2) / 2.6, 0, 1))
    f = lambda u, v, w: np.stack([u, v, zt - 3 + np.asarray(w) + step(u, v)], -1)
    vs = np.r_[-7, -4, -1.6, -1.2, -.4, .1, .6, 1.4, 1.8, 4, 7]; ip = np.stack(np.meshgrid(np.arange(MAG[0] + 5, MAG[1] - 5, 6.), vs), -1).reshape(-1, 2)
    extrude(M, o, 0, 2.6, .5, f, interior=ip)
    M.follower = np.array([(MAG[0] + MAG[1]) / 2, 0, zt])
    M.set(tag=0)


def safety(M, z):
    """oval steel inlay with a ribbed slider on top of the wrist, behind the shroud. z: function x -> height of the wood on the centre line."""
    cx = TANG - 14.5; sl = lambda u: (z(u + 2) - z(u - 2)) / 4
    cur = lambda v: -np.asarray(v) ** 2 / 46.
    def F(u, v, w):
        u, v, w = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float), np.asarray(w, float)); x = cx + u * .93; g = np.vectorize(sl)(x); n = np.stack([-g, 0 * g, 1 + 0 * g], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
        return np.stack([x, v, np.vectorize(z)(x) + cur(v)], -1) + n * w[..., None]
    M.set(mat="metal", bone="rifle", part="safetyplate", smooth=45, tag=0)
    st = lambda L, W, q=9: dense(fillet([(-L, -W), (L, -W), (L, W), (-L, W)], W * .999, True, seg=q), 1.6)
    o, h = st(10.6, 5.0), st(8.0, 3.2)
    extrude(M, o, -2.5, .55, .3, F, bevel0=0, holes=[h], hole_bevel=.25, caps=(False, True), interior=grid_points(-11, 11, -5, 5, 1.8, 1.2, [ccw(o), ccw(h)], .5))
    p = st(8.6, 3.5); M.add(F(p[:, 0], p[:, 1], np.full(len(p), -.7)), [(0, i, i + 1) for i in range(1, len(p) - 1)], p, tag=3)
    M.set(bone="safety", part="safety")
    n = 57; us = np.linspace(-5.2, 5.2, n); L = []
    for u in us:
        e = min(1, (5.2 - abs(u)) / .8); h = 1.9 + .8 * (u / 5.2) ** 2 + .30 * (np.abs(((u + 5.2) / 1.3) % 1 - .5) * 2 if abs(u) < 4.6 else 0); h = max(.0, h * (1 - (1 - e) ** 2) ** .5)
        yy = np.array([-2.9, -2.9, -2.6, -2.0, 0, 2.0, 2.6, 2.9, 2.9]); zz = np.array([-1.6, h - .7, h - .2, h, h + .05, h, h - .2, h - .7, -1.6]) + .1; L.append(F(np.full(9, u + 2.4), yy, zz))
    grid(M, np.stack(L), False); M.safety = F(2.4, 0, 0)
    for q, fl in ((0, True), (-1, False)): M.add(L[q], [(0, i, i + 1) if not fl else (0, i + 1, i) for i in range(1, 8)], np.stack([np.arange(9.), np.arange(9.) % 2], 1))


def mounts(M):
    M.set(mat="scope", bone="rifle", part="base", smooth=42, tag=1)
    # one-piece base: outline from above, underside follows the receiver, dovetail slots at the rings
    xs = RING_X; hw = 6.6; nw = 5.4
    o = [(xs[0] - 22, -hw), (xs[0] + 10, -hw), (xs[0] + 14, -nw), (xs[1] - 14, -nw), (xs[1] - 10, -hw), (xs[1] + 17, -hw)]; o = o + [(a, -b) for a, b in o[::-1]]
    # shifted to the left over the port so the opening stays free
    sh = lambda u: 0 * u
    o = dense(fillet(o, [1.5, 3, 3, 3, 3, 1.5] * 2, True, seg=4), 4)
    f = lambda u, v, w: np.stack([u, v, np.asarray(w)], -1)
    extrude(M, o, 13.9, 21.0, .6, f, bevel0=0, caps=(True, True), nb=3)
    for x in (xs[0] - 15, xs[0] + 9.5 + 2, xs[1] - 13.5, xs[1] + 13):
        revolve(M, fillet([(-2, 2.7), (.0, 2.7), (.15, 2.5), (.15, 1.5), (-1.4, 1.5), (-1.4, .01)], [0, .1, .1, .1, .1, 0], seg=2), Frame((x, 0, 21.0), (0, 0, 1), (1, 0, 0)), seg=14, part="basescrew")
    zc = SC_Z
    for q, xc in enumerate(xs):
        M.set(part="ring%d" % q, smooth=42)
        ro = 16.3; hz = 5.2
        a = R(np.linspace(18.5, 161.5, 34)); top = [(ro * cos(t), zc + ro * sin(t)) for t in a]
        fl = 19.6
        # right half going down, y>0 first (ccw seen from +x... orientation handled by ccw())
        side = [(fl, zc + hz), (fl, zc + .35), (fl - 1.6, zc + .35), (fl - 1.6, zc - .35), (fl, zc - .35), (fl, zc - hz + .6), (14.6, zc - 9.2), (10.4, zc - 14.0), (10.2, 27.0), (12.8, 23.6), (12.8, 17.6), (10.6, 16.4)]
        rr = [.8, .3, 0, 0, .3, 1.4, 5, 5, 3, 1.2, 1.0, 0]
        S = fillet([(top[0][0], top[0][1])] + side, [0] + rr[:-1] + [0], seg=4)
        poly = np.concatenate([np.array(top[1:-1]), S[::-1] * 0 + (S * [-1, 1])]) if False else None
        L = S * [-1, 1]
        poly = np.concatenate([np.array(top[1:-1]), L, S[::-1]])      # top arc y+ -> y-, left side down, then right side up
        w = 7.0; fx = lambda u, v, w_: np.stack([xc + np.asarray(w_), u, v], -1)
        extrude(M, poly, -w, w, .75, fx, holes=[circle((0, zc), TUBE - .02, 72)], hole_bevel=.35, nb=3)
        for sy in (-1, 1):       # cap screws
            for dx in (-3.4, 3.4):
                revolve(M, fillet([(-.2, 1.75), (.35, 1.75), (.5, 1.5), (.5, .95), (-1, .9), (-1, .01)], [0, .2, 0, .1, .1, 0], seg=2), Frame((xc + dx, sy * 17.55, zc + hz), (0, 0, 1), (1, 0, 0)), seg=12, part="ringscrew")
            # cross bolt: washer + slotted round nut
            F = Frame((xc, sy * 12.7, 20.0), (0, sy, 0), (0, 0, 1))
            revolve(M, fillet([(0, 5.6), (1.0, 5.6), (1.0, 4.9), (4.4, 4.9), (4.4, 1.7), (1.8, 1.6), (1.8, .01)], [0, .35, .2, .9, .3, .1, 0], seg=3), F, seg=24, part="nut", rmod=lambda x, r, t: np.where((r > 3.5) & (x > 1.1), np.minimum(r, 4.55 / np.maximum(np.cos((t % (pi / 4)) - pi / 8), .5)), r))


def scope(M):
    zc = SC_Z; F = Frame((0, 0, zc)); M.set(mat="scope", bone="rifle", part="tube", smooth=35, tag=0)
    # ocular bell
    e = -68.0
    baf = lambda x0, r0, dx, dr, n: np.concatenate([[(x0 + dx * k, r0 + dr * k), (x0 + dx * (k + .25), r0 + .3 + dr * k), (x0 + dx * (k + .65), r0 + .3 + dr * k), (x0 + dx * (k + .9), r0 + dr * k)] for k in range(n)])      # blackened baffle rings
    b = baf(e + 6.7, 18.7, -.8, .22, 5); prof = fillet([tuple(b[-1]), (e, 20.5), (e, 23.3), (e + 13.9, 23.6)], [0, 1.6, 2.1, 0], seg=5)
    M.set(part="ocular"); revolve(M, np.concatenate([[(e + 7, 18.6)], b]), F, seg=40, split=False); revolve(M, prof, F, seg=64)
    revolve(M, [(e + 13.9, 23.6), (e + 14.05, 23.74), (e + 16.75, 23.74), (e + 16.9, 23.6)], F, seg=64, tag=2, split=False, part="brass")
    pr = np.concatenate([[(e + 16.9, 23.6)], spline(np.array([(e + 17.3, 23.6), (e + 30, 23.4), (e + 43, 22.2), (e + 57, 19.8), (e + 70, 17.6)]), step=3), fillet([(e + 71.5, 17.4), (e + 72, 17.0), (e + 73, 17.0)], 0)])
    revolve(M, pr, F, seg=64, split=False)
    # magnification ring, ribbed
    m0 = e + 73.; kn = lambda x, r, t: r - np.where((r > 17.6), .34 * np.clip(np.cos(52 * t) * 2.2 + .6, 0, 1) * np.clip((x - m0 - 1.2) / .5, 0, 1) * np.clip((m0 + 11.0 - x) / .5, 0, 1), 0)
    revolve(M, np.concatenate([fillet([(m0, 17.0), (m0, 17.9), (m0 + 1.1, 17.95)], [0, .4, 0], seg=3), [(m0 + 1.4, 17.95), (m0 + 1.9, 17.95), (m0 + 10.3, 17.95), (m0 + 10.8, 17.95)], fillet([(m0 + 11.2, 17.95), (m0 + 12.2, 17.95), (m0 + 12.2, 14.6), (m0 + 16, 14.4)], [0, .5, .4, 0], seg=3)]), F, seg=156, rmod=kn, part="magring")
    M.set(part="tube")
    revolve(M, np.concatenate([[(m0 + 16, 14.4)], fillet([(m0 + 17, 14.4), (m0 + 20.5, 14.2), (m0 + 24, TUBE), (60, TUBE)], [0, 1, 3, 0], seg=4), [(75, TUBE), (SX - 18.5, TUBE)]]), F, seg=96, split=False)
    # objective bell
    pr = spline(np.array([(181, TUBE), (185, TUBE + .1), (192, 13.6), (206, 17.2), (219, 20.2), (228, 21.6), (236, 22.0)]), step=2.2)
    pr = np.concatenate([[(SX + 18.5, TUBE), (142, TUBE), (150, TUBE), (170, TUBE)], pr, [(241.6, 22.05), (241.75, 21.75), (242.25, 21.75), (242.4, 22.05), (248.0, 22.05), (248.15, 21.75), (248.65, 21.75), (248.8, 22.05)], fillet([(256, 22.05), (264, 22.05), (264, 20.2), (262.6, 19.9)], [0, 1.2, .6, 0], seg=5)])
    revolve(M, np.concatenate([baf(262.6, 19.85, -1.2, -.14, 9), [(FRONT_LENS - 2, 18.3)]]), F, seg=40, part="objective", split=False)
    revolve(M, pr, F, seg=64, part="objective")
    # saddle: circle -> rounded square -> circle
    n = 96; th = R(np.linspace(-90, 270, n + 1)); xs = SX - 115 + np.r_[96.5, 97.0, 98, 100, 102.5, 105, 107, 109, 112, 115, 118, 121, 123, 125, 127.5, 130, 132, 133, 133.5]; L = []
    for x in xs:
        s = np.clip(1 - (abs(x - SX) - 5) / 13.2, 0, 1); s = s * s * (3 - 2 * s); hf = TUBE + 5.0 * s; p = 2 + 3.2 * s
        r = TUBE * (1 - s) + s * hf * (np.abs(np.cos(th)) ** p + np.abs(np.sin(th)) ** p) ** (-1 / p); L.append(np.stack([np.full(n + 1, x), r * np.cos(th), zc + r * np.sin(th)], 1))
    grid(M, np.stack(L), True, part="saddle")
    side = lambda s: Frame((SX, s * 17.2, zc), (0, s, 0), (0, 0, 1))
    for s in (-1, 1): revolve(M, fillet([(-2, 10.6), (.9, 10.6), (.9, 9.2), (1.35, 9.0), (1.35, .01)], [0, .5, .1, .3, 0], seg=4), side(s), seg=40, part="sidecap")
    T = Frame((SX, 0, zc + 16.8), (0, 0, 1), (1, 0, 0)); h = 0
    revolve(M, fillet([(-2.5, 14.0), (.4, 13.8), (1.6, 12.6), (3.4, 12.6), (3.4, 13.7), (4.8, 13.7)], [0, .5, .5, .3, .3, 0], seg=4), T, seg=60, part="turret")
    kn = lambda x, r, t: r - np.where((r > 12) , .85 * np.clip(np.cos(18 * t) * 1.5 - .55, 0, 1) ** .8 * np.clip((x - 9.7) / .8, 0, 1), 0)
    revolve(M, np.concatenate([fillet([(4.8, 13.2), (5.1, 13.2), (5.1, 13.75), (8.6, 13.75), (8.6, 13.3), (9.0, 13.3), (9.0, 14.1), (9.6, 14.1)], [0, 0, .3, .3, .1, .1, .3, 0], seg=3), [(9.8, 14.1), (10.5, 14.1), (15.2, 14.1)], fillet([(15.4, 14.1), (16.8, 14.1), (17.2, 11.8), (17.6, .01)], [0, 1.0, .6, 0], seg=5)]), T, seg=108, rmod=kn, part="turretcap")
    # inside: black cones and lenses
    M.set(tag=3, part="scopein", smooth=60)
    revolve(M, [(e + 6.9, 18.65), (e + 32, 14.2), (e + 68, 9.0), (e + 68.1, .01)], F, seg=64, flip=True)
    revolve(M, [(FRONT_LENS - 60, .01), (FRONT_LENS - 59.9, 10), (FRONT_LENS - 2, 18.25)], F, seg=64, flip=True)
    M.set(tag=0, mat="lens_eye", part="lens_eye"); rl = 18.65
    def lens(x, rl, sag, d, **k):
        rr = np.r_[np.linspace(rl, rl * .12, 14), .01]; prof = np.stack([x + d * sag * (1 - (rr / rl) ** 2), rr], 1)
        revolve(M, prof if d > 0 else prof[::-1], F, seg=72, split=False, uvdisc=True, **k)
    lens(e + 7, rl, 2.0, -1); M.set(mat="lens_front", part="lens_front"); lens(FRONT_LENS, 18.3, 2.2, 1)
    M.lens_eye = np.array([e + 7 - 2.0, 0, zc]); M.lens_front = np.array([FRONT_LENS + 2.2, 0, zc]); M.lens_r = (rl, 18.3)


def cartridge_parts():
    """case 63.3 mm, overall 84.8 mm, head at x = 0, pointing +X. Returns (live, fired, bullet) models."""
    head = [(1.1, .01), (1.1, 2.55), (.25, 2.75), (0, 2.95), (0, 3.6), (0, 5.35), (.35, 5.98), (1.25, 5.98), (1.45, 5.75), (1.9, 5.2), (2.9, 5.2), (3.7, 5.78), (4.6, 5.97)]
    body = [(20, 5.86), (35, 5.75), (49.3, 5.60), (49.9, 5.50), (54.2, 4.42), (54.9, 4.32)]
    prim = [(.55, .01), (.42, 1.4), (.35, 2.3), (.75, 2.6)]
    def shell(M, fired):
        M.set(mat="brass", bone="root", part="case", smooth=40, tag=0)
        revolve(M, fillet(head, [0, 0, .1, .1, 0, .35, .2, .15, .15, .25, .25, .3, 0], seg=3), seg=64)
        revolve(M, np.concatenate([[head[-1]], fillet(body, [0, 0, .5, 1.0, .9, .3], seg=4), [(63.0, 4.30)]]), seg=64, split=False)
        if fired: revolve(M, [(63.0, 4.30), (63.3, 4.2), (63.3, 3.98), (63.0, 3.9), (55, 3.92), (50, 5.1), (30, 5.3), (6, 5.2), (5.9, .01)], seg=48)
        else: revolve(M, [(63.0, 4.30), (63.3, 4.2), (63.3, 3.90), (62.6, 3.85)], seg=48)
        M.set(part="primer", tag=1)
        if fired: revolve(M, [(1.05, .01), (1.0, .55), (.7, .95), (.5, 1.2)] + prim[2:], seg=32)
        else: revolve(M, prim, seg=32)
    def bul(M, dx, bone="root"):
        M.set(mat="brass", bone=bone, part="bullet", smooth=50, tag=2)
        a = np.linspace(0, 1, 16); og = np.stack([12.0 + 17.5 * a, 3.91 * np.sqrt(np.maximum(1 - (a * .985) ** 2.1, 0))], 1)
        p = np.concatenate([[(0, .01), (0, 2.6), (.25, 3.0), (4.2, 3.85), (4.8, 3.91), (9.2, 3.91), (9.35, 3.78), (9.9, 3.78), (10.05, 3.91)], og])
        p = np.concatenate([p, [(29.9, .01)]]) if p[-1, 1] > .02 else p
        revolve(M, p + [dx, 0], seg=48, split=False)
    A = Model(); shell(A, False); bul(A, 84.8 - 29.9)
    B = Model(); shell(B, True); C = Model(); bul(C, -15.0)
    return A, B, C
