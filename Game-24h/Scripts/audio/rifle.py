"""Rifle: bolt action .300 class. shot layers, impacts, mechanics."""
from core import *
from mats import *

def shot_dry(r):
    n = ns(.9); x = np.zeros(n); t = tt(n)
    v = lambda s=.06: 1 + s * r.standard_normal()
    add(x, friedlander(.00042 * v(), .006, 1.1), 0, 3.4)                          # muzzle blast
    add(x, friedlander(.0016 * v(), .03, .9), ns(.0002), 1.5)                      # gas bubble, fills 100-300 Hz
    jet = noise(n, [(30, -16), (90, -5), (280, 0), (900, -1), (2500, -5), (6000, -10), (12000, -17), (22000, -28)], r)
    e = np.exp(-t / .0045) * 1.5 + np.exp(-t / .020) * .52 + np.exp(-t / .075) * .10
    x += jet * e * np.clip(t / .00025, 0, 1) * np.exp(.25 * slow(n, 40, 400, r))
    y = x.copy()
    add(y, lp(x, 3800, 1), ns(.0088 * v(.03)), -.42)                                # ground under the muzzle (soft: partly inverted)
    add(y, lp(x, 1800, 1), ns(.0036 * v(.05)), .22)                                # shoulder and stock
    fr = 44 * v(.03) + 62 * np.exp(-t / .028)
    y += np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t / .045) * np.clip(t / .004, 0, 1) * .30      # low thump
    y += noise(n, [(25, -10), (55, -1), (110, 0), (260, -5), (700, -20), (4000, -60)], r) * np.exp(-t / .038) * np.clip(t / .003, 0, 1) * .34   # air pushed by the blast
    y += hp(np.pad(metal(r, 900, 5200, 16, .10, .2, .3, "receiver"), (0, n))[:n], 700) * .05
    for _ in range(46):                                                         # nearest trunks and leaves
        a = r.gamma(2., .028) + .012; add(y, lp(x[:ns(.05)], r.uniform(900, 4000), 1), ns(a), r.normal(0, .10) * np.exp(-a * 7))
    return y / np.abs(y).max()

def segconv(drys, h, edges=(.09, .3, .7, 1.4, 2.4, 3.6)):
    """every part of the tail answers with its own version of the blast: the gun radiates differently in each direction"""
    n = len(h); out = 0; prev = np.zeros(n); t = tt(n)
    for j, e in enumerate(list(edges) + [1e9]):
        up = np.clip((t - e * .75) / (e * .5), 0, 1) if e < 1e8 else np.zeros(n)
        w = np.sqrt(np.clip(1 - up, 0, 1)) * np.sqrt(prev) if j else np.sqrt(1 - up)
        prev = up; out = out + conv(drys[j % len(drys)], h * w[:, None])
    return out

def shots():
    print("-- rifle shots")
    dr = [shot_dry(rng(f"shot{i}")) for i in range(4)]
    for i, d in enumerate(dr, 1):
        s = soft(d * 1.0, 3.2)
        w = conv(hp(noise(ns(.03), [(100, -20), (900, 0), (4000, 0), (16000, -12)], rng(f"w{i}")) * np.exp(-tt(ns(.03)) / .008), 300), np.eye(1)[0])
        st = np.stack([s, s], 1); h = ir("forest", i)[:ns(.18)] * fadeout(ns(.18), .7)[:, None]
        st = st + .20 * conv(s, h)[:len(s)] / rms(h) / 90
        save(f"rifle_shot_close_{i:02d}", st * fadeout(len(st), .5)[:, None], loud=-16.5, peak=-.3, use="first person shot, starts at t=0 together with a tail", radius=None, hpf=24)
    full = dr; many = [soft(shot_dry(rng(f'dir{i}')), 2.0) for i in range(12)]
    for kind, name, sec in (("trees", "forest", 4.6), ("meadow", "open", 3.4), ("lake", "lake", 8.5)):
        for i in range(3):
            r = rng(f"tail{name}{i}"); d = soft(full[i], 2.0)
            w = segconv([d] + many[i:i + 7], ir(kind, 20 + i))
            if name == "forest":        # the valley is heard over the crowns, far under the forest itself
                w100 = lambda q: np.sqrt((q[:len(q) // 4800 * 4800] ** 2).mean(1).reshape(-1, 4800).mean(1).max())
                v = lp(segconv(many[i + 3:], ir("lake", 40 + i)), 900, 1); w = np.pad(w, ((0, max(0, len(v) - len(w))), (0, 0))); w[:len(v)] += db(-r.uniform(25, 29)) * w100(w) / w100(v) * v
            n = ns(sec); y = np.zeros((n, 2)); m = min(n, len(w)); y[:m] = w[:m]
            y = eq(y, [(20, -6), (60, 0), (200, 1), (1500, 0), (5000, -5), (12000, -16), (20000, -30)])
            t = tt(n)[:, None]
            rum = noise2(n, [(25, -4), (60, 0), (160, -2), (500, -12), (2000, -34), (8000, -70)], r, .3) * np.exp(-t / {"forest": .36, "open": .6, "lake": 1.5}[name]) * np.clip(t / (.006 if name == "forest" else .06), 0, 1) * np.exp(.5 * np.stack([slow(n, .8, 7, r)] * 2, 1))
            y = unit(y) + rum * {"forest": .45, "open": 1.0, "lake": .6}[name]
            y *= np.clip(t / (.003 if name == "forest" else .008), 0, 1) * fadeout(n, .35)[:, None]
            save(f"rifle_tail_{name}_{i+1:02d}", y, loud={"forest": -17, "open": -21, "lake": -18}[name], peak=-2, use=f"tail of the shot, {name}: play with rifle_shot_close", gain=-3, hpf=24)
    for i, (m, fol) in enumerate(((250, .5), (400, .3), (700, .4), (1200, .3)), 1):
        r = rng(f"far{i}"); d = full[i % 4]; x = air(np.pad(d, (0, SR)), m, fol)
        vs = []
        for j in range(8):
            y = air(np.pad(many[(i + j) % 12], (0, ns(.2))), m, fol); sm = np.zeros(ns(.09 + m / 9000)); sm[0] = 1
            for a in r.exponential(.012 + m / 60000, 60): add(sm, np.ones(1), ns(a) + 1, r.normal(0, .2))
            vs.append(unit(conv(y, sm)))
        w = segconv(vs, ir("lake" if i > 2 else "forest", 30 + i)) * db(2 + i); v = segconv(vs[3:], ir("meadow", i)) * .5
        L = max(len(w), len(v), ns(1)); w = np.pad(w, ((0, L - len(w)), (0, 0))); w[:len(v)] += v; w[:len(vs[0])] += vs[0][:, None]
        if i <= 2: v = lp(segconv(vs[2:], ir("lake", 50 + i)), 1200, 1); w = np.pad(w, ((0, len(v) - len(w)), (0, 0))) if len(v) > len(w) else w; w[:len(v)] += .4 * v
        w = w * fadeout(len(w), .4)[:, None]
        save(f"rifle_shot_far_{i:02d}", w[:ns(7)], loud=-21, peak=-2, use=f"the same shot heard from {m} m", gain=-8, hpf=28)
    for i in range(1, 5):
        r = rng(f"crack{i}"); n = ns(.5); x = np.zeros(n)
        T = .00022 * r.uniform(.85, 1.2); k = max(int(T * SR), 8); N = np.linspace(1, -1, k)
        add(x, N, 0, 1.); add(x, lp(np.pad(N, (0, 60)), 6000, 1), ns(r.uniform(.002, .006)), -.45)
        base = x[:ns(.02)].copy()
        for _ in range(600): a = r.gamma(1.4, .05) + .005; add(x, lp(base, r.uniform(1200, 6500), 1), ns(a), r.normal(0, .05) * np.exp(-a * 7))
        x += noise(n, [(200, -14), (1200, 0), (4000, -1), (12000, -10)], r) * np.exp(-tt(n) / .05) * .02
        save(f"rifle_crack_supersonic_{i:02d}", x, peak=-1, use="bullet passes the listener (bullet camera, shots over the lake)", radius=(5, 150), hpf=120)

def ricochet(r, dur=.9):
    n = ns(dur); t = tt(n); f0 = r.uniform(2300, 3400); f = f0 * (.36 + .64 * np.exp(-t / r.uniform(.16, .3))) * (1 + .012 * slow(n, 20, 90, r))
    spin = np.cumsum(r.uniform(170, 260) * np.exp(-t / 1.3)) / SR
    x = np.zeros(n)
    nz = slow(n, 50, 420, r)
    ph = 2 * np.pi * np.cumsum(f) / SR + .9 * nz                                     # narrow band whirr, not a sine
    x = np.sin(ph) * (.45 + .55 * np.cos(2 * np.pi * spin) ** 2) + .3 * np.sin(2 * ph) * np.cos(2 * np.pi * spin)
    x = x * (1 + .4 * slow(n, 30, 500, r)) + noise(n, [(500, -20), (2500, 0), (6000, -6), (16000, -20)], r) * .22
    return x * np.clip(t / .01, 0, 1) * np.exp(-t / (dur * .23))

def impacts():
    print("-- impacts")
    for i in range(1, 5):
        r = rng(f"imp{i}"); n = ns(.8)
        # flesh: a heavy wet slap, hollow chest
        x = np.zeros(n); add(x, thud(r, r.uniform(95, 130), .10, .7), 0, 1.0); add(x, thud(r, r.uniform(180, 260), .05, .8), ns(.001), .7)
        add(x, burst(.09, [(150, -8), (500, 0), (1500, -3), (4000, -12), (12000, -32)], r, .0006, .055), 0, .55)
        add(x, burst(.12, [(300, -10), (900, 0), (2600, -6), (9000, -26)], r, .02, .08) * np.exp(.6 * slow(ns(.12), 20, 160, r)), ns(.018), .13)
        save(f"rifle_impact_flesh_{i:02d}", place(x, "forest", -20, .5, mono=True), loud=-27, peak=-2, use="bullet hits soft body", radius=(8, 350))
        b = x * .8
        for d in np.sort(r.exponential(.004, 3)):
            add(b, modes(.06, r.uniform(700, 3200, 9), r.uniform(.006, .022, 9), r.uniform(.2, 1, 9), r) * .4 + burst(.06, [(400, -12), (1800, 0), (5000, -3), (14000, -16)], r, .0001, .012), ns(d), r.uniform(.6, 1.1))
        save(f"rifle_impact_bone_{i:02d}", place(b, "forest", -20, .5, mono=True), loud=-27, peak=-1.5, use="bullet hits bone or skull", radius=(8, 400))
        x = np.zeros(ns(1.3)); add(x, thud(r, 85, .09, .8), 0, 1); add(x, burst(.12, [(80, -10), (300, 0), (1500, -4), (5000, -12), (14000, -30)], r, .0005, .07), 0, .8)
        for a in r.gamma(3, .09, 70): add(x, clod(r) if r.random() < .6 else leafcrumb(r), ns(a + .03), .30 * r.exponential(.6) * np.exp(-3.5 * a))
        save(f"rifle_impact_dirt_{i:02d}", place(x, "forest", -20, .5, mono=True), loud=-27, peak=-2, use="bullet hits earth", radius=(5, 250))
        x = np.zeros(ns(2.)); add(x, burst(.05, [(100, -8), (700, 0), (3000, 0), (9000, -5), (20000, -18)], r, .0002, .03), 0, 1.3); add(x, thud(r, 120, .08), 0, .9)
        add(x, splash(r, .8, 1.6, 1.1), ns(.015), .55)
        save(f"rifle_impact_water_{i:02d}", x, loud=-27, peak=-2, use="bullet hits water", radius=(6, 300))
        x = np.zeros(ns(.7)); f = r.uniform(260, 420) * np.array([1, 1.62, 2.31, 3.4, 4.6, 6.3]) * r.uniform(.94, 1.06, 6)
        add(x, modes(.3, f, np.array([.09, .07, .05, .035, .025, .018]) * r.uniform(.8, 1.2), [1, .8, .7, .5, .4, .3], r), 0, .5); add(x, burst(.03, [(200, -10), (1200, 0), (5000, -2), (14000, -12)], r, .0001, .016), 0, 1)
        for a in r.exponential(.03, 7): add(x, twig(r, .6), ns(a + .004), r.uniform(.05, .3))
        save(f"rifle_impact_wood_{i:02d}", place(x, "forest", -18, .6, mono=True), loud=-27, peak=-1.5, use="bullet hits a trunk", radius=(6, 300))
        x = np.zeros(ns(1.4)); add(x, burst(.05, [(250, -12), (1500, -2), (4500, 0), (12000, -3), (20000, -10)], r, .00005, .022), 0, 1.3); add(x, stone(r, 2.5), 0, 1.5); add(x, thud(r, 150, .05), 0, .5)
        for a in r.gamma(2.2, .11, 26): add(x, stone(r, r.uniform(.4, 1.2)), ns(a + .02), .32 * r.exponential(.6) * np.exp(-4.5 * a))
        if i % 2 == 0: add(x, ricochet(r, .9), ns(.004), .16)
        save(f"rifle_impact_rock_{i:02d}", place(x, "forest", -18, .6, mono=True), loud=-27, peak=-1.5, use="bullet hits rock (even numbers with a ricochet)", radius=(8, 400))
        x = np.zeros(ns(1.3)); f = r.uniform(380, 560) * np.array([1, 1.7, 2.6, 3.9, 5.5]) * r.uniform(.95, 1.05, 5)
        add(x, modes(.2, f, [.05, .04, .03, .02, .014], [1, .9, .7, .6, .4], r), 0, .6); add(x, burst(.03, [(250, -10), (1500, 0), (5000, -1), (15000, -10)], r, .00005, .015), 0, 1.1); add(x, thud(r, 100, .07), 0, .7)
        add(x, ricochet(r, r.uniform(.7, 1.1)), ns(.003), .27)
        save(f"rifle_impact_armour_{i:02d}", place(x, "forest", -18, .7, mono=True), loud=-27, peak=-1.5, use="bullet glances off ankylosaur plate or horn", radius=(8, 450))

def mech():
    print("-- mechanics")
    def out(name, x, i, use, loud=-24, **k):
        w = place(x, "forest", -30, .25, mono=True); save(f"rifle_{name}_{i:02d}", w, loud=loud, peak=-3, use=use, hpf=60, **k)
    M = lambda r, s, **k: metal(r, seed="rif" + s, **k)
    for i in range(1, 6):
        r = rng(f"mech{i}"); u = r.uniform
        x = np.zeros(ns(.3)); add(x, slide(.05, r), 0, .10); add(x, M(r, "handle", t60=.03, body=.5), ns(.018 * u(.8, 1.3)), .45); add(x, M(r, "cam", lo=1000, hi=7000, t60=.035, body=.7), ns(.062 * u(.9, 1.15)), .9); add(x, slide(.05, r), ns(.05), .10)
        out("bolt_up", x, i, "bolt handle lifts, firing pin cocks")
        T = .15 * u(.9, 1.15); x = np.zeros(ns(.55)); add(x, slide(T, r, rough=140, env=np.linspace(.3, 1, ns(T)) ** 1.2), 0, .22)
        for a in np.sort(u(0, T, 5)): add(x, M(r, "rail", t60=.015, body=.2), ns(a), u(.02, .08))
        add(x, M(r, "stop", lo=700, hi=8000, k=22, t60=.05, body=1.0), ns(T), 1.0); add(x, M(r, "eject", lo=3000, hi=11000, t60=.05, body=.1), ns(T * .9), .4)
        add(x, brass(r, .6), ns(T + .008), .22)
        out("bolt_back", x, i, "bolt pulled back, stop, ejector throws the case", -22)
        T = .13 * u(.9, 1.15); x = np.zeros(ns(.5)); add(x, slide(T, r, rough=150), 0, .20); add(x, M(r, "round", lo=1800, hi=8000, t60=.035, body=.5), ns(T * .45), .45)
        add(x, slide(.05, r, ((300, -10), (900, 0), (2500, -3), (8000, -14))), ns(T * .5), .3); add(x, M(r, "chamber", lo=900, hi=7000, t60=.04, body=.9), ns(T), .8)
        out("bolt_forward", x, i, "bolt pushed forward, strips a cartridge and chambers it", -23)
        x = np.zeros(ns(.3)); add(x, slide(.045, r), 0, .14); add(x, M(r, "lugs", lo=900, hi=6500, t60=.032, body=1.1), ns(.042 * u(.9, 1.2)), 1.0); add(x, M(r, "handle", t60=.02, body=.6), ns(.052 * u(.95, 1.2)), .35)
        out("bolt_down", x, i, "bolt handle closes, lugs lock", -23)
        x = np.zeros(ns(.45)); add(x, slide(.07, r, ((600, -12), (2000, 0), (5000, -3), (12000, -14))), 0, .16); add(x, brass(r, .3), ns(.012), .05); add(x, M(r, "lip", lo=1500, hi=9000, t60=.02, body=.5), ns(.085 * u(.9, 1.1)), .7); add(x, M(r, "spring", lo=800, hi=4000, t60=.04, body=.5), ns(.10 * u(.95, 1.1)), .25); add(x, cloth(r, .2, .3, 1), 0, .05)
        out("cartridge_in", x, i, "one cartridge pressed into the magazine", -26)
        x = np.zeros(ns(.25)); add(x, M(r, "sear", lo=1600, hi=9000, t60=.022, body=.4), 0, .4); add(x, M(r, "pin", lo=1100, hi=8000, k=28, t60=.016, body=.9), ns(.0035), 1.0)
        out("dry_click", x, i, "trigger on an empty chamber", -24)
        x = np.zeros(ns(.2)); add(x, slide(.02, r), 0, .06); add(x, M(r, "safe" + str(i % 2), lo=2000, hi=9500, k=12, t60=.018, body=.45), ns(.02), .8)
        out("safety", x, i, "safety catch (odd = off, even = on)", -28)
        x = np.zeros(ns(.75)); add(x, cloth(r, .5, .6, 3), 0, .5); add(x, M(r, "sling", lo=1800, hi=9000, t60=.05, body=.3), ns(u(.1, .3)), .12); add(x, thud(r, 170, .05, .8), ns(u(.32, .4)), .35); add(x, cloth(r, .2, .4, 1), ns(.33), .3)
        out("raise", x, i, "rifle comes up to the shoulder", -29)
        x = np.zeros(ns(.8)); add(x, cloth(r, .55, .5, 3), 0, .5); add(x, M(r, "sling", lo=1800, hi=9000, t60=.05, body=.3), ns(u(.25, .5)), .10); add(x, thud(r, 140, .05, .8), ns(u(.05, .1)), .15)
        out("lower", x, i, "rifle goes down", -31)
        x = np.zeros(ns(.35)); add(x, cloth(r, .16, .2, 1), 0, .25); add(x, M(r, "scope", lo=700, hi=4200, k=14, t60=.05, body=.5), ns(.05), .35)
        out("scope_touch", x, i, "glove touches the scope tube or turret", -32)
    for i in range(1, 5):
        r = rng(f"case{i}")
        for s in ("dirt", "rock", "water"):
            x = np.zeros(ns(1.4)); t0 = .0; v = 1.0
            for b in range({"dirt": 2, "rock": 6, "water": 1}[s]):
                if s == "dirt": add(x, brass(r, .12), ns(t0), .16 * v); add(x, thud(r, 190, .025, .9), ns(t0), .35 * v); [add(x, leafcrumb(r), ns(t0 + r.exponential(.012)), .35 * v) for _ in range(6)]
                if s == "rock": add(x, brass(r, 1.0), ns(t0), .8 * v); add(x, stone(r, .8), ns(t0), .45 * v)
                if s == "water": add(x, brass(r, .05), 0, .1); add(x, drop(r, 2.2), ns(.002), .9); add(x, splash(r, .16, .22, .8), ns(.002), .35)
                t0 += .26 * v * r.uniform(.75, 1.2); v *= r.uniform(.42, .62)
            out(f"case_{s}", x, i, f"fired case falls on {s}", {"dirt": -32, "rock": -28, "water": -31}[s], radius=(1, 15))

def brass(r, ring=1.0):
    """empty bottleneck case, open tube of 65 mm: few inharmonic modes that beat"""
    f = np.array([3150, 3190, 5480, 5560, 7900, 8900, 11800, 13900]) * r.uniform(.985, 1.015, 8)
    x = modes(.5, f, np.array([.22, .20, .16, .15, .10, .08, .05, .04]) * ring * r.uniform(.7, 1.2, 8), r.uniform(.2, 1, 8) * [1, .8, .8, .7, .6, .5, .4, .3], r, .0001)
    add(x, burst(.004, [(1500, -10), (6000, 0), (16000, -5)], r, .00005, .002), 0, .8); return x * .4

if __name__ == "__main__":
    import sys
    for f in sys.argv[1:] or ["shots", "impacts", "mech"]: robust(globals()[f])
