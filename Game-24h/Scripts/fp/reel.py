"""The whole rifle programme offline: the state machine of HunterRifle.cpp, the pose of HunterMoves.cpp and the hands of FieldRifle.cpp in Python, drawn by preview.py.

    python Scripts/fp/reel.py shot|raise|load|inspect|run|dry [--fps 15] [--cols 6] [--w 400] [--side] [--out name]"""
import sys, argparse; sys.path[:0] = ["Scripts/fp"]
from preview import *
H = json.load(open("Content/Data/hunter.json")); C = H["rifle"]
M = json.load(open("Content/Data/fp/moves.json"))
smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
def hip(fov): f = np.clip((fov - 60) * .05, -.25, 1.35); return np.array([45.08 - 12.77 * f + 3.1 * f * f, 21.25 + 3.17 * f, -4.93 - .9 * f, .5 - 1.79 * f, -11.42 + .13 * f, -8.83 + 1.38 * f])
Qe = lambda e: R.from_euler("ZYX", [e[1], -e[0], -e[2]], degrees=True)          # pitch yaw roll
def track(k, t):
    """monotone cubic through the keys"""
    k = np.array(k, float); T, V = k[:, 0], k[:, 1:]; i = int(np.clip(np.searchsorted(T, t, "right") - 1, 0, len(T) - 2)); h = T[i + 1] - T[i]; u = np.clip((t - T[i]) / h, 0, 1); d = np.diff(V, axis=0) / np.diff(T)[:, None]
    def m(j): return np.zeros(V.shape[1]) if j in (0, len(T) - 1) else np.where(d[j - 1] * d[j] <= 0, 0, 2 * d[j - 1] * d[j] / np.where(d[j - 1] + d[j] == 0, 1, d[j - 1] + d[j]))
    a, b = m(i), m(i + 1); return (2 * u ** 3 - 3 * u * u + 1) * V[i] + (u ** 3 - 2 * u * u + u) * h * a + (3 * u * u - 2 * u ** 3) * V[i + 1] + (u ** 3 - u * u) * h * b
class Moves:
    def __init__(s, fov=66): s.fov = fov; s.x = None; s.j = np.zeros(6); s.jv = np.zeros(6)
    def pose(s, n):
        if n == "hip": return hip(s.fov)
        p = np.array(M["poses"][n], float); k = np.tan(np.radians(33)) / np.tan(np.radians(s.fov / 2)); p[0] *= k if n not in ("mid",) else 1; return p
    def mix(s, a, b, t): return np.r_[a[:3] * (1 - t) + b[:3] * t, (lambda e: [-e[1], e[0], -e[2]])((Qe(a[3:]) * R.from_rotvec((Qe(a[3:]).inv() * Qe(b[3:])).as_rotvec() * t)).as_euler("ZYX", degrees=True))]
    def target(s, a):
        A = a["aim"]; aim = np.array([9., 0, 0, 0, 0, 0]); h, m = s.pose("hip"), s.pose("mid"); P = s.mix(s.mix(h, m, A), s.mix(m, aim, A), A); F = 1 - A
        for w, n in ((a["sprint"], "run"), (a["lower"], "down")): P = s.mix(P, s.pose(n), w * F)
        P = s.mix(P, s.mix(s.pose("bolt"), s.pose("load"), a["load"]), a["work"] * F)
        if a["inspect"] > 0:
            K = M["inspect"]; t = a["t"] if a["phase"] == "Inspect" else 1; i = max(0, min(len(K) - 2, sum(k[0] <= t for k in K) - 1)); f = lambda k: s.pose(k[1]) + (np.array(k[2:], float) if len(k) > 2 else 0); P = s.mix(P, s.mix(f(K[i]), f(K[i + 1]), smooth(K[i][0], K[i + 1][0], t)), a["inspect"] * F)
        o = track(M["tracks"]["raise" if a["up"] else "lower"], a["lin"] if a["up"] else 1 - a["lin"])
        if a["phase"] in M["tracks"]: o = o + track(M["tracks"][a["phase"]], a["t"]) * F
        return P[:3], Qe(P[3:]), o
    def step(s, dt, a, events):
        p, q, o = s.target(a); A = a["aim"]; f = M["follow"]; hz = f["hz"] + (f["hz_aimed"] - f["hz"]) * A; w = 2 * np.pi * hz; D = f["damp"] + (1 - f["damp"]) * A
        if s.x is None: s.x, s.q, s.v, s.w = p + o[:3], q * Qe(o[3:]), np.zeros(3), np.zeros(3)
        n = max(1, int(np.ceil(dt * 120))); h = dt / n
        for _ in range(n):
            k = 1 / (1 + 2 * D * w * h + w * w * h * h); s.v = (s.v + (p + o[:3] - s.x) * w * w * h) * k; s.x = s.x + s.v * h
            e = (s.q.inv() * q * Qe(o[3:])).as_rotvec(); s.w = (s.w + e * w * w * h) * k; s.q = s.q * R.from_rotvec(s.w * h)
            J = M["jolt"]; wj = 2 * np.pi * J["hz"]; k = 1 / (1 + 2 * J["damp"] * wj * h + wj * wj * h * h); s.jv = (s.jv - s.j * wj * wj * h) * k; s.j = s.j + s.jv * h
        for e in events:
            if e in M["impulses"]: s.jv = s.jv + np.array(M["impulses"][e]["rifle"], float) * (1 - .8 * A)
        s.ph = getattr(s, "ph", 0) + dt * 1.45; ph = s.ph * 2 * np.pi; rw = np.array(M["steps"]["run"]) * a["sprint"] * (1 - A); wv = [np.sin(ph), -np.cos(2 * ph - .5), np.sin(2 * ph + .5), np.sin(ph - .7), np.sin(ph - .35), np.sin(2 * ph)] * rw; ex = smooth(.8, 1, a["aim"]); x = s.x * (1 - ex) + p * ex; Q = Qe(wv[2:5]) * s.q * R.from_rotvec((s.q.inv() * q).as_rotvec() * ex); x = x + [wv[5], wv[0], wv[1]]; L = Qe(s.j[3:]); B = np.array([-26., 0, 0]); Oc = np.array([-.3, 0, 8.78])
        O = x - Q.apply(Oc) + s.j[:3] + Q.apply(B - L.apply(B)); return (Q * L).as_matrix(), O
class Gun:
    """short copy of FHunterRifle"""
    def __init__(s, mag=3, chamber="live"): s.phase, s.t, s.len, s.T, s.mag, s.ch, s.cock = "Ready", 0, 0, 0, mag, chamber, 1; s.lin = s.sp = s.lo = s.wk = s.ins = s.ld = 0.; s.load = False; s.hand = s.feed = s.mark = False; s.dwell = 0; s.up = True; s.trig = 0; s.todo = 0
    def go(s, p, l): s.phase, s.len, s.T, s.mark = p, l, 0, False
    def step(s, dt, fire=False, aim=False, reload=False, inspect=False, sprint=False, block=False):
        ev = []; st = lambda v, on, a, b: float(np.clip(v + dt * (1 / a if on else -1 / b), 0, 1)); away = s.phase in ("LoadReach", "LoadPress", "LoadReturn"); bolt = s.phase.startswith("Bolt"); was = s.lin; aim = aim and not away and not sprint and s.phase != "Inspect"
        s.lin = st(s.lin, aim, C["raise"], C["lower"]); s.up = aim if aim or was > 0 else True; s.sp = st(s.sp, sprint, C.get("sprint_in", .32), C.get("sprint_out", .28)); s.lo = st(s.lo, block, .3, .35); s.wk = st(s.wk, away or (s.phase == "BoltOpen" and s.load) or (bolt and not aim), C.get("work_in", .28), C.get("work_out", .4)); s.ins = st(s.ins, s.phase == "Inspect", .5, .45); s.ld = st(s.ld, (s.phase == "LoadReach" and s.T > .1) or s.phase == "LoadPress", .46, .42)
        s.trig = st(s.trig, s.phase in ("Trigger", "DryFire"), C["trigger"], .12); s.todo += reload
        if s.phase == "Ready":
            if fire and s.cock and s.ch == "live": s.go("Trigger", C["trigger"])
            elif fire and s.cock: s.cock = 0; ev.append("DryClick"); s.go("DryFire", .75)
            elif s.ch == "case": s.load = False; s.go("BoltUp", C["bolt_up"])
            elif s.todo: s.load = True; s.go("BoltUp", C["bolt_up"] * 1.25)
            elif inspect: s.go("Inspect", C["inspect"])
        elif s.phase == "BoltOpen":
            s.dwell += dt
            if s.hand or s.todo: s.todo = max(0, s.todo - 1); s.caught = s.hand; s.hand = True; s.go("LoadReach", C["load_caught"] if s.caught else C["load_reach"])
            elif (s.mag or s.ch == "live") and s.dwell >= (C["load_wait"] if s.load else C["bolt_open"]): s.go("BoltForward", C["bolt_forward"] * (1.2 if s.load else 1))
        else:
            s.T += dt; a = s.T / s.len
            if s.phase == "BoltBack" and not s.mark and a > .88:
                s.mark = True
                if s.ch == "case": ev.append("CaseEjected"); s.ch = None
                elif s.ch == "live": s.ch = None; s.hand = True
            if s.phase == "BoltForward" and not s.mark and a > .3 and s.mag and not s.ch: s.mark = s.feed = True; s.mag -= 1; s.ch = "live"; ev.append("CartridgeStripped")
            if s.phase == "LoadPress" and not s.mark and a > .7: s.mark = True; s.hand = False; ev.append("CartridgeIn"); s.mag, s.ch = (s.mag + 1, s.ch) if s.mag < 3 else (s.mag, "live")
            if a >= 1:
                n = dict(Trigger=("Recoil", "recoil_hold", "Shot"), Recoil=("Ready", None, None), BoltUp=("BoltBack", "bolt_back", "BoltUnlocked"), BoltBack=("BoltOpen", None, "BoltBack"), BoltForward=("BoltDown", "bolt_down", "BoltForward"), BoltDown=("Ready", None, "BoltLocked"), LoadReach=("LoadPress", "load_press", None), LoadPress=("LoadReturn", "load_return", None), LoadReturn=("BoltOpen", None, None), DryFire=("Ready", None, None), Inspect=("Ready", None, None))[s.phase]
                if s.phase == "Trigger": s.ch = "case"; s.cock = 0
                if s.phase == "BoltUp": s.cock = 1
                if s.phase == "BoltForward": s.feed = False
                if s.phase == "BoltDown": s.load = False
                if s.phase == "LoadPress" and s.todo and not (s.mag >= 3 and s.ch): s.todo -= 1; s.hand = True; s.caught = False; n = ("LoadReach", "load_reach", None); s.chain = True
                s.dwell = 0; s.go(n[0], C[n[1]] * (1.4 if s.load and n[0] == "BoltBack" else 1) if n[1] else 0); ev += [n[2]] if n[2] else []
        return ev
    def state(s):
        A = min(1, s.T / s.len) if s.len else 0.; e = lambda x: x * x * (3 - 2 * x); op = s.phase in ("BoltOpen", "LoadReach", "LoadPress", "LoadReturn"); q = lambda x: x ** 3 * (x * (6 * x - 15) + 10)
        lift = smooth(.5, 1, A) if s.phase == "BoltUp" else 1 - smooth(0, .48, A) if s.phase == "BoltDown" else float(op or s.phase in ("BoltBack", "BoltForward")); g = lambda x: x * x * (1.9 - .9 * x)
        return dict(phase=s.phase, t=A, aim=q(s.lin), lin=s.lin, up=s.up, sprint=e(s.sp), lower=e(s.lo), work=e(s.wk), inspect=e(s.ins), load=e(s.ld), lift=lift, travel=g(A) if s.phase == "BoltBack" else 1 - g(A) if s.phase == "BoltForward" else float(op), trig=s.trig)
def mixhand(a, b, t): return [a[0] * (1 - t) + b[0] * t, a[1] * R.from_rotvec((a[1].inv() * b[1]).as_rotvec() * t), a[2] * (1 - t) + b[2] * t]
def hand_of(kit, a, g):
    p, t = a["phase"], a["t"]; turn = lambda: kit.key("slide", a["travel"]) if a["travel"] > 0 else kit.key("turn", a["lift"]); loose = None
    if p == "BoltUp": h = kit.key("release", t * 2) if t < .5 else turn()
    elif p in ("BoltBack", "BoltOpen", "BoltForward"): h = turn()
    elif p == "BoltDown": h = turn() if t <= .48 else kit.key("release", (1 - t) / .52)
    elif p == "LoadReach": n = "caught" if getattr(g, "caught", False) else "reach"; h = kit.key(n, t); h = mixhand(kit.key("press", 1), h, smooth(0, .34, t)) if getattr(g, "chain", False) and n == "reach" and t < .34 else h; loose = (n, t) if n == "caught" or t > .39 else None
    elif p == "LoadPress": h = kit.key("press", t); loose = ("press", t) if g.hand else None
    elif p == "LoadReturn": h = kit.key("return", t)
    elif p == "Inspect":
        k = smooth(.48, .58, t) * (1 - smooth(.75, .86, t)); a["lift"] = smooth(.58, .63, t) * (1 - smooth(.70, .75, t)); a["travel"] = .30 * smooth(.63, .655, t) * (1 - smooth(.68, .70, t)); h = turn() if a["lift"] > 0 else kit.key("release", k)
    else: h = kit.key("grip", max(a["aim"], a["trig"]))
    return h, loose
PLAY = dict(shot=(0.0, 2.6, dict(), [(.1, .15, "fire")]), raise_=(0, 1.5, {}, [(.1, .95, "aim")]), load=(0, 6.0, dict(mag=1), [(.05, .06, "reload"), (.1, .11, "reload")]), dry=(0, 1.2, dict(mag=0, chamber=None), [(.1, .15, "fire")]), inspect=(0, 5.6, {}, [(.1, .15, "inspect")]), run=(0, 1.6, {}, [(.1, 1.0, "sprint")]))
def play(kit, name, fps=15, w=400, side=False, fov=66, every=None):
    t0, t1, kw, acts = PLAY[name]; g, m = Gun(**kw), Moves(fov); dt = 1 / 60; ims, lab = [], []; n = 0; t = 0; seen = set(); log = []
    while t < t1:
        W = {}
        for a, b, k in acts:
            if k in ("reload", "inspect"):
                if t >= a and (a, k) not in seen: seen.add((a, k)); W[k] = True
            elif a <= t < b: W[k] = True
        ev = g.step(dt, **W); s = g.state(); cam = m.step(dt, s, ev); log += [(round(t, 2), e) for e in ev]
        if n % (60 // fps) == 0:
            h, loose = hand_of(kit, s, g); show = max(s["work"], s["inspect"], s["sprint"], s["lower"]); kw2 = dict(lift=s["lift"], travel=s["travel"], hand=h, loose=loose, chamber=g.ch, size=(w, w * 9 // 16)); lab.append(f"{t:.2f} {s['phase']} {s['t']:.2f}")
            if side: ims.append(kit.view(look([-10, 75, 22], [12, 0, 2]), fit=(0, 0), fov=62, **kw2))
            else: ims.append(kit.view(cam, fit=(1, show), fov=fov, **kw2))
        t += dt; n += 1
    print(name, log); return ims, lab
if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("what"); a.add_argument("--fps", type=int, default=15); a.add_argument("--cols", type=int, default=6); a.add_argument("--w", type=int, default=400); a.add_argument("--side", action="store_true"); a.add_argument("--out"); a.add_argument("--fov", type=float, default=66); o = a.parse_args(); k = Kit()
    for n in o.what.split(","): i, l = play(k, n, o.fps, o.w, o.side, o.fov); sheet(i, f"Work/fp/reel_{o.out or n}{'_side' if o.side else ''}.png", o.cols, l)
