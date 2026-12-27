"""Voices of the seven species. Source-filter animals: folds or syrinx pulses -> long throat tube -> nose, crest or closed throat pouch.
Each sound is dry with a ground reflection and a breath of forest; *_far_* files are the same calls across the valley."""
import sys
from core import *
from mats import *

def tube(f, L, loss=.18, k=.10, closed=True):
    """standing waves of a lossy tube of length L metres"""
    x = 2 * np.pi * f * L / 350; a = loss + k * np.sqrt(f / 200) * min(L, 1.5) ** .5
    c = np.cos(x) if closed else np.sin(x)
    return 1 / np.sqrt(c * c + np.sinh(a) ** 2)

def tilt(f, pts): return gains(f, pts)
def cv(n, dur, *p): return curve(n, [(a * dur, b) for a, b in p])
def drift(n, r, d=.02, hi=4): return 1 + d * slow(n, .4, hi, r)
def swell(n, r, a=.12, b=.35, trem=.10, hz=9):
    """breath pressure: rise, uneven middle, fall"""
    u = np.linspace(0, 1, n); e = np.clip(u / a, 0, 1) ** 1.3 * np.clip((1 - u) / b, 0, 1) ** 1.2
    return np.sin(e * np.pi / 2) * np.exp(trem * slow(n, .8, hz, r))

def breathnoise(n, pts, r, env, flut=0., fhz=26):
    x = noise(n, pts, r) * env
    if flut:
        ph = 2 * np.pi * np.cumsum(fhz * (1 + .15 * slow(n, .5, 8, r))) / SR; x = x * (1 - flut + flut * (np.clip(np.cos(ph), 0, 1) ** 2) * 1.8)
    return x

def spit(n, r, rate=25, lo=700, hi=3500):
    """small wet bubbles and clicks in the throat"""
    return scatter(n, [bubble(r.uniform(lo, hi), r, 500) * .6 + 0 for _ in range(16)], rate, r, stereo=False, wrap=False)

def chain(*parts, gap=()):
    """put parts one after another; gap in seconds (may be negative)"""
    at = 0; pos = []
    for i, p in enumerate(parts): pos.append(at); at += len(p) + (ns(gap[i]) if i < len(gap) else 0)
    x = np.zeros(max(a + len(p) for a, p in zip(pos, parts)))
    for a, p in zip(pos, parts): add(x, p, a)
    return x

# far versions: (metres, place)
FAR = {"tri": (260, "forest"), "para": (650, "lake"), "trex": (500, "forest"), "dein": (180, "forest"), "pachy": (240, "forest"), "anky": (260, "forest"), "galli": (420, "meadow")}
RAD = {"tri": (12, 500), "para": (15, 1400), "trex": (18, 1200), "dein": (6, 260), "pachy": (8, 350), "anky": (12, 400), "galli": (8, 600)}

def emit(sp, name, i, x, loud, use, far=False, peak=-2, hpf=20, gain=0., rad=None):
    r = rng(f"emit{sp}{name}{i}"); x = unit(x)
    big = sp in ("tri", "trex", "anky", "para"); y = ground(x, 7, 2.2 if big else .9)
    y = place(y, "forest", -25, 1.1, mono=True, seed=int(r.integers(0, 4)))
    save(f"{sp}_{name}_{i:02d}", y, loud=loud, peak=peak, use=use, radius=rad or RAD[sp], hpf=hpf, gain=gain)
    if far:
        m, pl = FAR[sp]; q = unit(air(np.pad(x, (0, 4000)), m, .45)); w = segconv_far(q, pl, r)
        save(f"{sp}_{name}_far_{i:02d}", w, loud=loud - 7, peak=-4, use=f"{use}, heard from about {m} m ({pl})", hpf=hpf, gain=-6, radius=(150, 2500))

def segconv_far(q, pl, r):
    h = ir(pl, int(r.integers(90, 94))); w = conv(q, h) * db({"forest": 1, "lake": -1, "meadow": -1}[pl])
    if pl != "lake": v = lp(conv(q, ir("lake", int(r.integers(90, 94)))), 1200, 1); w = np.pad(w, ((0, max(0, len(v) - len(w))), (0, 0))); w[:len(v)] += .22 * v
    p = r.uniform(-.4, .4); th = (p + 1) * np.pi / 4; w[:len(q), 0] += q * np.cos(th); w[:len(q), 1] += q * np.sin(th)
    k = np.nonzero(np.abs(w).max(1) > np.abs(w).max() * .002)[0][-1]; w = w[:k]; return w * fadeout(len(w), .25)[:, None]

def breathloop(sp, breaths, period, fin, fout, r, use, loud, rattle=None, flut=.15, inl=.38, ratio=.7, cent=None):
    n = ns(breaths * period); out = np.zeros(n)
    for b in range(breaths):
        T = period * r.uniform(.93, 1.05); t0 = (b * period + r.uniform(0, .04) * period)
        m = ns(T * inl); u = np.linspace(0, 1, m); e = np.sin(np.pi * u ** .8) ** 1.4 * np.exp(.12 * slow(m, 3, 25, r)); add(out, breathnoise(m, fin, r, e, flut * .4, 18), ns(t0), .75 * ratio * r.uniform(.85, 1.1), True)
        m = ns(T * .5); u = np.linspace(0, 1, m); e = np.clip(u / .10, 0, 1) ** 1.2 * np.exp(-u * 2.6) * np.clip((1 - u) / .3, 0, 1) * np.exp(.12 * slow(m, 3, 25, r)); x = breathnoise(m, fout, r, e, flut, 24)
        if rattle is not None: x = x + rattle(m, e)
        add(out, x, ns(t0 + T * (inl + .06)), r.uniform(.9, 1.1), True)
    out += .010 * noise(n, fout, r) * rms(out) * 10 * .3
    save(f"{sp}_breath_loop_01", out, loud=loud, peak=-4, loop=True, use=use, radius=(4, 60 if sp in ("trex", "tri", "anky", "para") else 25), hpf=22)

# ============================================================ Triceratops
def tri_tr(L=1.9, open_=lambda u: .5, nose=.4):
    def fn(u, f):
        o = open_(u); return tube(f, L * (1 - .10 * o), .20, .16) * tilt(f, [(20, -6), (60, 0), (300, 0), (700, -4 - 6 * (1 - o)), (1500, -9 - 11 * (1 - o)), (4000, -20 - 14 * (1 - o)), (12000, -46)]) + nose * .5 * tilt(f, [(30, -30), (150, -6), (260, 0), (420, -8), (1500, -26), (8000, -50)])
    return fn
def snort(r, d=.4, size=1., flut=.45, fhz=27):
    n = ns(d); u = np.linspace(0, 1, n); e = np.clip(u / .05, 0, 1) ** 1.5 * np.exp(-u * 3.6) * np.clip((1 - u) / .3, 0, 1)
    x = breathnoise(n, [(40, -14), (110 / size, -4), (240 / size, 0), (600 / size, -3), (1400, -9), (3500, -16), (9000, -30), (20000, -50)], r, e, flut, fhz / size)
    return unit(x) + .25 * unit(thud(r, 62 / size, .09, .9)[:n] if n <= ns(.27) else np.pad(thud(r, 62 / size, .09, .9), (0, n - ns(.27)))) * .8 + .12 * spit(n, r, 40) * e
def tri():
    print("-- triceratops"); sp = "tri"
    G = lambda r, d, f, amp, o=lambda u: .4, **k: voice(ns(d), f, amp, tri_tr(open_=o), r, **{**dict(corner=260, slope=11, jitter=.025, shimmer=.12, breath=.16, sub=.15), **k})
    for i in range(1, 4):
        r = rng(f"tri_idle{i}"); u = r.uniform
        if i == 1: x = chain(snort(r, .45), .5 * snort(r, .3, 1.1), gap=(u(.12, .2),))
        elif i == 2: d = .75; n = ns(d); x = G(r, d, cv(n, d, (0, 50), (.3, 58), (1, 41)) * drift(n, r), swell(n, r, .10, .5)) + .15 * unit(snort(r, d))
        else: a = [G(r, q, cv(ns(q), q, (0, 47), (.4, 54), (1, 40)) * drift(ns(q), r), swell(ns(q), r, .12, .5)) * g for q, g in ((.38, .7), (.5, 1), (.34, .55))]; x = chain(*a, gap=(.16, .24))
        emit(sp, "idle", i, x, -27, ["snort", "low grunt", "three soft grunts"][i - 1])
    for i in range(1, 4):
        r = rng(f"tri_contact{i}"); d = [2.3, 2.9, 1.8][i - 1]; n = ns(d); b = [58, 52, 66][i - 1]
        f = cv(n, d, (0, b * .80), (.18, b * 1.12), (.45, b * 1.20), (.75, b), (1, b * .66)) * drift(n, r, .025)
        x = G(r, d, f, swell(n, r, .16, .42, .12), lambda u: .25 + .55 * np.sin(np.pi * min(1, u * 1.1)), corner=cv(n, d, (0, 180), (.4, 420), (1, 160)), sub=cv(n, d, (0, .1), (.5, .22), (.8, .5), (1, .6)), breath=.14)
        emit(sp, "contact", i, chain(x, .16 * unit(snort(r, .5)), gap=(.05,)), -21, "low bellow, contact inside the group", True)
    for i in range(1, 3):
        r = rng(f"tri_alarm{i}"); parts = []; gp = []
        for k in range(2 + i):
            d = r.uniform(.22, .42); n = ns(d); v = G(r, d, cv(n, d, (0, 95), (.2, 88), (1, 58)), swell(n, r, .04, .6), lambda u: .8 - .4 * u, corner=600, breath=.35, sub=.3); parts.append((v * .8 + .75 * unit(snort(r, d, .9, .25))) * r.uniform(.8, 1.05)); gp.append(r.uniform(.16, .42))
        emit(sp, "alarm", i, chain(*parts, gap=gp), -19, "alarm huff before the turn and the charge", True)
    for i in range(1, 3):
        r = rng(f"tri_pain{i}"); d = [1.25, 1.7][i - 1]; n = ns(d); f = cv(n, d, (0, 90), (.12, 168), (.35, 150), (.7, 118), (1, 72)) * drift(n, r, .04, 9)
        x = G(r, d, f, swell(n, r, .05, .5, .16, 14), lambda u: 1 - .5 * u, corner=cv(n, d, (0, 900), (.2, 1500), (1, 350)), slope=9, jitter=cv(n, d, (0, .02), (.3, .05), (.6, .02), (1, .06)), sub=cv(n, d, (0, .1), (.25, .5), (.5, .15), (1, .5)), breath=.22)
        emit(sp, "pain", i, x, -18, "hit, bawl", peak=-1.5)
    for i in range(1, 3):
        r = rng(f"tri_die{i}"); d = [3.4, 4.2][i - 1]; n = ns(d); f = cv(n, d, (0, 84), (.15, 92), (.4, 62), (.7, 44), (1, 27)) * drift(n, r, .03)
        x = G(r, d, f, swell(n, r, .06, .6, .2, 6), lambda u: .7 - .6 * u, corner=cv(n, d, (0, 700), (.5, 260), (1, 130)), jitter=cv(n, d, (0, .02), (.6, .06), (1, .16)), sub=cv(n, d, (0, .15), (.5, .4), (1, .75)), breath=cv(n, d, (0, .2), (1, .55)))
        m = ns(1.6); u = np.linspace(0, 1, m); last = breathnoise(m, [(40, -12), (180, 0), (600, -5), (2000, -16), (9000, -36)], r, np.sin(np.pi * u ** .5) ** 1.6, .3, 15)
        emit(sp, "dying", i, chain(x, .16 * unit(last) + .05 * spit(m, r, 30), gap=(.35,)), -21, "last groan and breath out")
    for i in range(1, 4):
        r = rng(f"tri_calf{i}"); d = r.uniform(.5, .85); n = ns(d); b = r.uniform(215, 290); f = cv(n, d, (0, b * .8), (.25, b * 1.2), (.6, b * 1.1), (1, b * .75)) * (1 + .022 * np.sin(2 * np.pi * 11 * tt(n))) * drift(n, r, .02)
        x = voice(n, f, swell(n, r, .08, .4), tri_tr(.62, lambda u: .8, .3), r, 900, 11, .012, .10, .12, .12); emit(sp, "calf", i, x, -23, "young one calls", rad=(6, 250))
    breathloop(sp, 4, 4.3, [(40, -20), (200, -5), (450, 0), (1100, -5), (3000, -14), (10000, -34)], [(40, -12), (120, -3), (260, 0), (700, -4), (2000, -12), (8000, -32)], rng("tri_br"), "breathing, large nostrils", -31)

# ============================================================ Parasaurolophus
def crest(L, bright=0., open_=1.):
    """nose tube folded through the crest, both ends open: 2.9 m gives modes every 60 Hz; soft bell end"""
    def fn(u, f): return tube(f, L, .16, .13, False) * tilt(f, [(20, -14), (60, -3), (140, 0), (500, 0), (1100, -5 + 3 * bright), (2300, -15 + 8 * bright), (5000, -32 + 13 * bright), (12000, -62 + 16 * bright)]) * (1 + .8 * np.exp(-((f - 330) / 130) ** 2))
    return fn
def para():
    print("-- parasaurolophus"); sp = "para"
    H = lambda r, d, f, amp, L=2.9, br=0., **k: voice(ns(d), f, amp, crest(L, br), r, **{**dict(corner=330, slope=12, jitter=.004, shimmer=.035, breath=.045, bmod=.4, wander=.0015, frames=8), **k})
    for i in range(1, 4):
        r = rng(f"para_contact{i}"); d = [4.4, 3.5, 5.2][i - 1]; n = ns(d); b = [98, 116, 87][i - 1]
        pts = [[(0, .74), (.10, .98), (.30, 1.0), (.42, 1.34), (.72, 1.31), (.88, 1.12), (1, .82)], [(0, .82), (.14, 1.02), (.5, 1.05), (.66, .90), (.85, .88), (1, .68)], [(0, .70), (.08, .96), (.38, 1.02), (.50, 1.50), (.62, 1.48), (.72, 1.18), (.92, 1.10), (1, .75)]][i - 1]
        f = b * cv(n, d, *pts) * drift(n, r, .007, 3) * (1 + .006 * np.sin(2 * np.pi * np.cumsum(4.6 * drift(n, r, .1)) / SR) * cv(n, d, (0, 0), (.4, .3), (.8, 1), (1, .5)))
        p = swell(n, r, .13, .30, .07, 5)
        x = H(r, d, f, p, corner=170 + 520 * p ** 2, breath=.05)
        x += .10 * unit(H(r, d, f * 1.004 * drift(n, r, .004, 2), p, corner=300))              # second nostril tube, never quite in tune
        m = ns(.35); on = breathnoise(m, [(60, -20), (250, 0), (900, -4), (3000, -14), (9000, -34)], r, np.sin(np.pi * np.linspace(0, 1, m)) ** 2)
        y = np.zeros(n + ns(.6)); add(y, x, ns(.12)); add(y, unit(on), 0, .05); add(y, unit(on), n - ns(.2), .045)
        emit(sp, "contact", i, y, -19, "long resonant crest call, slides between notes", True)
    for i in range(1, 4):
        r = rng(f"para_hum{i}"); d = r.uniform(1.5, 2.7); n = ns(d); b = [66, 88, 76][i - 1]; f = b * cv(n, d, *[[(0, .9), (.3, 1.05), (.7, 1.), (1, .84)], [(0, .78), (.35, .86), (.6, 1.12), (1, 1.02)], [(0, 1.15), (.25, 1.1), (.55, .84), (1, .92)]][i - 1]) * drift(n, r, .012)
        x = H(r, d, f, swell(n, r, .22, .4, .1, 6) * (1 if i != 2 else 1 - .8 * np.exp(-((np.linspace(0, 1, n) - .48) / .06) ** 2)), corner=[150, 230, 185][i - 1], slope=14, breath=.06, jitter=.008); emit(sp, "idle", i, x, -27, "contact hum, herd at rest", rad=(8, 200))
    for i in range(1, 3):
        r = rng(f"para_alarm{i}"); parts = []; gp = []
        for k, (d, b) in enumerate([[(.42, 205), (1.5, 262)], [(.30, 190), (.34, 235), (1.75, 285)]][i - 1]):
            n = ns(d); f = b * cv(n, d, (0, .55), (.10, .97), (.25, 1.05), (.75, 1.), (1, .70)) * drift(n, r, .012, 7); p = swell(n, r, .06, .22, .10, 11)
            parts.append(H(r, d, f, p, br=1., corner=500 + 2100 * p ** 2, slope=9, jitter=.009, shimmer=.07, breath=.07, sub=cv(n, d, (0, .25), (.1, 0), (.7, .04), (1, .35))) * (.75 + .25 * (k > 0))); gp.append(r.uniform(.05, .13))
        emit(sp, "alarm", i, chain(*parts, gap=gp), -16, "alarm trumpet, the herd leaves", True, peak=-1)
    for i in range(1, 3):
        r = rng(f"para_pain{i}"); d = [1.1, 1.5][i - 1]; n = ns(d); f = cv(n, d, (0, 170), (.12, 335), (.3, 290), (.33, 215), (.7, 190), (1, 105)) * drift(n, r, .04, 12)
        x = H(r, d, f, swell(n, r, .04, .4, .2, 16), br=1., corner=1700, slope=9, jitter=cv(n, d, (0, .02), (.35, .07), (.6, .02), (1, .06)), sub=cv(n, d, (0, .1), (.3, .55), (.6, .2), (1, .5)), breath=.16); emit(sp, "pain", i, x, -17, "hit", peak=-1.5)
    for i in range(1, 3):
        r = rng(f"para_die{i}"); d = [3.6, 4.4][i - 1]; n = ns(d); f = cv(n, d, (0, 120), (.12, 158), (.35, 112), (.6, 88), (1, 48)) * drift(n, r, .03)
        x = H(r, d, f, swell(n, r, .06, .65, .22, 5), corner=cv(n, d, (0, 700), (.5, 260), (1, 130)), jitter=cv(n, d, (0, .01), (.6, .03), (1, .12)), sub=cv(n, d, (0, 0), (.5, .15), (1, .7)), breath=cv(n, d, (0, .1), (1, .5)))
        m = ns(1.3); last = breathnoise(m, [(60, -12), (260, 0), (700, -5), (2500, -18), (9000, -38)], r, np.sin(np.pi * np.linspace(0, 1, m) ** .5) ** 1.6, .15, 13); emit(sp, "dying", i, chain(x, .15 * unit(last), gap=(.3,)), -21, "last call")
    for i in range(1, 4):
        r = rng(f"para_young{i}"); d = r.uniform(.7, 1.25); n = ns(d); b = r.uniform(285, 390); f = b * cv(n, d, (0, .75), (.2, 1.), (.5, 1.22), (.75, 1.08), (1, .8)) * drift(n, r, .015, 6)
        p = swell(n, r, .1, .3, .1); x = H(r, d, f, p, L=.95, br=.4, corner=500 + 900 * p, breath=.07, jitter=.008); emit(sp, "young", i, x, -22, "young one answers", rad=(8, 450))
    breathloop(sp, 4, 3.8, [(60, -24), (300, -5), (650, 0), (1500, -6), (4000, -17), (12000, -38)], [(50, -16), (180, -4), (360, 0), (900, -5), (2500, -14), (9000, -34)], rng("para_br"), "breathing through the crest", -33, flut=.06)

# ============================================================ Tyrannosaurus
def closed(L=2.4, pouch=52., leak=0.):
    """closed mouth: the sound leaves through the skin of the throat, only the lowest part survives"""
    def fn(u, f): return tilt(f, [(12, -14), (24, -3), (45, 0), (90, 3), (160, 2), (300, -9 + 5 * leak), (700, -27 + 10 * leak), (2000, -56 + 18 * leak), (8000, -90 + 20 * leak)]) * (.6 + tube(f, L, .35, .2)) * (1 + 1.2 * np.exp(-((f - pouch) / (pouch * .35)) ** 2) + .9 * np.exp(-((f - 118) / 30) ** 2))
    return fn
def rexmouth(L=2.3):
    def fn(u, f): return tube(f, L, .28, .2) * tilt(f, [(20, -10), (60, 0), (260, 0), (600, -6), (1500, -14), (4000, -26), (12000, -50)])
    return fn
def rattle(n, r, rate=26, amp=1.):
    """air bubbling through a loose throat: single pulses, irregular, falling rate"""
    return voice(n, rate, amp, lambda u, f: tract([(170, 90, 0), (410, 160, -4), (900, 400, -12), (2100, 900, -20)], f), r, 700, 9, .22, .4, .2, .0, frames=4)
def trex():
    print("-- tyrannosaurus"); sp = "trex"
    def boom(r, d, b, kick=.0):
        n = ns(d); f = b * cv(n, d, (0, .80), (.2, 1.02), (.5, 1.06), (.8, .95), (1, .74)) * drift(n, r, .018, 5); p = swell(n, r, .24, .40, .13, 9)
        x = voice(n, f, p, closed(pouch=b * 1.9), r, 90 + 80 * p, 10, .022, .12, cv(n, d, (0, 0), (.5, .10), (1, .3)), 0, frames=12)
        ph = 2 * np.pi * np.cumsum(f) / SR; x += .30 * unit(np.sin(ph) + .9 * np.sin(2 * ph + .6)) * p          # chest wall moves as one piece
        skin = breathnoise(n, [(40, -10), (90, 0), (220, -6), (600, -18), (2000, -40)], r, p ** 1.5) * (.35 + .65 * np.clip(np.cos(ph), 0, 1)); return x + .13 * unit(skin)
    for i in range(1, 5):
        r = rng(f"trex_boom{i}"); d = [3.4, 2.7, 4.2, 3.0][i - 1]; b = [31, 35, 28, 33][i - 1]; x = boom(r, d, b)
        if i in (2, 3): x = chain(x, .7 * boom(r, d * .6, b * .95), gap=(.45,))
        emit(sp, "contact", i, x, -20, "closed mouth boom, felt more than heard; needs a subwoofer path, audible part 60-240 Hz", True, hpf=17, peak=-1.5)
    for i in range(1, 4):
        r = rng(f"trex_idle{i}"); 
        if i == 1: d = 2.2; n = ns(d); x = rattle(n, r, cv(n, d, (0, 24), (.5, 19), (1, 11)), swell(n, r, .1, .6)) + .35 * voice(n, cv(n, d, (0, 34), (.5, 38), (1, 28)), swell(n, r, .2, .5), closed(leak=.5), r, 150, 10, .02, .1, .2, .1)
        elif i == 2: # tests the wind: short inward sniffs, then a long breath out
            pr = [];
            for k in range(4): m = ns(r.uniform(.16, .26)); pr.append(unit(breathnoise(m, [(60, -26), (300, -6), (700, 0), (1700, -4), (4500, -13), (13000, -34)], r, np.sin(np.pi * np.linspace(0, 1, m) ** 1.5) ** 1.5)) * r.uniform(.6, 1))
            m = ns(1.9); u = np.linspace(0, 1, m); pr.append(unit(breathnoise(m, [(35, -10), (120, 0), (320, -2), (900, -10), (3000, -22), (10000, -42)], r, np.clip(u / .15, 0, 1) * np.exp(-3 * u) * (1 - u), .2, 14)) * .9); x = chain(*pr, gap=(.07, .09, .08, .30))
        else: d = 1.9; n = ns(d); x = voice(n, cv(n, d, (0, 40), (.3, 46), (1, 30)) * drift(n, r, .03), swell(n, r, .15, .5, .15), closed(leak=1.), r, 220, 10, .035, .15, .35, .10) + .2 * rattle(n, r, 17, swell(n, r, .3, .4))
        emit(sp, "idle", i, x, -27, ["throat rattle at rest", "sniffs the wind, breathes out", "low grumble"][i - 1], hpf=17)
    def hiss(r, d, wet=1.):
        n = ns(d); e = cv(n, d, (0, 0), (.12, .5), (.45, 1), (.7, .75), (1, 0)) * np.exp(.16 * slow(n, 2, 22, r))
        x = breathnoise(n, [(60, -16), (200, -7), (600, -2), (1400, 0), (3000, -3), (6000, -9), (12000, -20), (22000, -38)], r, e, .12, 31)
        return unit(x) + wet * .30 * unit(rattle(n, r, cv(n, d, (0, 20), (.5, 34), (1, 16)), e)) + .10 * spit(n, r, 30) * e
    for i in range(1, 4): r = rng(f"trex_hiss{i}"); emit(sp, "hiss", i, hiss(r, r.uniform(1.4, 2.4)), -21, "open mouth hiss, threat at close range")
    for i in range(1, 3):
        r = rng(f"trex_alarm{i}"); d = 1.9 + .5 * i; n = ns(d); p = swell(n, r, .08, .4, .14, 8)
        v = voice(n, cv(n, d, (0, 42), (.2, 64), (.55, 57), (1, 33)) * drift(n, r, .03), p, rexmouth(), r, 200 + 420 * p, 10, .04, .16, cv(n, d, (0, .2), (.4, .45), (1, .6)), .22); emit(sp, "alarm", i, v + .32 * hiss(r, d)[:n], -17, "attack: deep growling breath with a hiss, like a crocodile, not a roar", True, peak=-1, hpf=18)
    for i in range(1, 5):
        r = rng(f"trex_jaw{i}"); n = ns(.6); x = np.zeros(n); f = [215, 340, 270, 420][i - 1] * np.array([1, 1.7, 2.4, 3.6, 5.2, 7.7]) * r.uniform(.93, 1.07, 6)
        for t0, g in ((0, 1), (r.uniform(.006, .014), .6), (r.uniform(.02, .035), .3)): add(x, modes(.12, f, np.array([.05, .04, .03, .022, .015, .01]), [1, .9, .8, .6, .45, .3], r, .0002), ns(t0), .6 * g); add(x, burst(.02, [(200, -10), (900, 0), (3000, -2), (9000, -12), (20000, -28)], r, .0001, .010), ns(t0), .7 * g)
        add(x, thud(r, 78, .09), 0, 1.); add(x, burst(.07, [(200, -8), (700, 0), (2400, -6), (8000, -24)], r, .004, .05), ns(.004), .35); emit(sp, "jaw", i, x, -20, "jaws clap shut", peak=-1.)
    for i in range(1, 3):
        r = rng(f"trex_pain{i}"); d = [1.3, 1.8][i - 1]; n = ns(d); f = cv(n, d, (0, 62), (.12, 118), (.35, 104), (.7, 74), (1, 44)) * drift(n, r, .05, 10)
        x = voice(n, f, swell(n, r, .05, .45, .2, 14), rexmouth(1.9), r, cv(n, d, (0, 700), (.2, 1100), (1, 260)), 9, .05, .18, cv(n, d, (0, .2), (.3, .6), (.6, .3), (1, .6)), .3) + .2 * hiss(r, d)[:n]; emit(sp, "pain", i, x, -17, "hit", peak=-1.)
    for i in range(1, 3):
        r = rng(f"trex_die{i}"); d = [4., 4.8][i - 1]; n = ns(d); p = swell(n, r, .08, .6, .2, 4)
        x = voice(n, cv(n, d, (0, 58), (.15, 64), (.4, 43), (1, 19)) * drift(n, r, .03), p, rexmouth(), r, cv(n, d, (0, 420), (.5, 190), (1, 100)), 10, cv(n, d, (0, .03), (1, .2)), .18, cv(n, d, (0, .3), (1, .7)), cv(n, d, (0, .2), (1, .5)))
        m = ns(2.2); last = breathnoise(m, [(35, -10), (120, 0), (400, -4), (1500, -14), (8000, -36)], r, np.sin(np.pi * np.linspace(0, 1, m) ** .45) ** 1.6, .3, 11); emit(sp, "dying", i, chain(x, .2 * unit(last) + .16 * unit(rattle(m, r, 9, np.linspace(1, .1, m))), gap=(.4,)), -21, "last breath", hpf=17)
    r = rng("trex_br"); breathloop(sp, 4, 6.0, [(30, -18), (140, -4), (320, 0), (900, -5), (2500, -15), (9000, -36)], [(28, -8), (70, 0), (190, 0), (520, -5), (1500, -13), (6000, -30), (15000, -52)], r, "deep breathing behind the hunter; period 6 s", -28, rattle=lambda m, e: .22 * rattle(m, r, 15, e) * rms(e), flut=.12)

# ============================================================ Deinonychus
def rap(L=.32, br=0.):
    def fn(u, f): return tube(f, L, .22, .16) * tilt(f, [(60, -30), (180, -8), (400, 0), (1500, 0), (3000, -5 + 2 * br), (6000, -14 + 5 * br), (14000, -34 + 8 * br)])
    return fn
def dein():
    print("-- deinonychus"); sp = "dein"
    def click(r, g=1.): f = r.uniform(1300, 2300); x = modes(.03, [f, f * 1.9, f * 2.9, 620], [.009, .006, .004, .010], [1, .5, .3, .4], r, .0001); add(x, burst(.005, [(700, -10), (2600, 0), (7000, -5), (18000, -20)], r, .00005, .003), 0, .8); return x * g
    def clicks(r, d, rate, fall=.5):
        x = np.zeros(ns(d + .1)); t = 0
        while t < d: add(x, click(r, r.uniform(.5, 1) * (.4 + .6 * np.sin(np.pi * min(1, t / d + .1)))), ns(t)); t += 1 / (rate * (1 - fall * t / d)) * r.uniform(.8, 1.25)
        return x
    def bark(r, d, b, rough=.3):
        n = ns(d); return voice(n, b * cv(n, d, (0, .72), (.2, 1.12), (.5, 1.), (1, .62)) * drift(n, r, .02, 12), swell(n, r, .08, .5, .12, 25), rap(br=.6), r, 1500, 9, .03, .16, rough, .22, frames=6)
    def hiss(r, d): n = ns(d); e = cv(n, d, (0, 0), (.1, .7), (.5, 1), (1, 0)) * np.exp(.18 * slow(n, 4, 40, r)); return breathnoise(n, [(200, -26), (800, -9), (2000, -1), (3800, 0), (6500, -4), (12000, -14), (22000, -32)], r, e, .10, 45)
    def chat(r, d, b):
        out = np.zeros(ns(d + .3)); t = 0
        while t < d: q = r.uniform(.045, .10); add(out, bark(r, q, b * r.uniform(.8, 1.25), .4), ns(t), r.uniform(.35, 1)); t += q + r.uniform(.02, .09) * (1 + (r.random() < .15) * 4)
        return out
    for i in range(1, 4): r = rng(f"dein_idle{i}"); emit(sp, "idle", i, clicks(r, [.8, 1.4, .5][i - 1], [14, 9, 24][i - 1]) + (0 if i < 3 else 0), -30, "tongue and jaw clicks", rad=(3, 60), hpf=80)
    for i in range(1, 4): r = rng(f"dein_contact{i}"); x = chat(r, [1.1, 1.6, .8][i - 1], [330, 290, 370][i - 1]); add(x, unit(clicks(r, .5, 18)), ns(.1), .15); emit(sp, "contact", i, x, -24, "chatter inside the pack", True, hpf=70)
    for i in range(1, 3): r = rng(f"dein_alarm{i}"); emit(sp, "alarm", i, chain(*[bark(r, r.uniform(.13, .22), r.uniform(400, 480)) * r.uniform(.8, 1) for _ in range(1 + i)], gap=[r.uniform(.12, .3) for _ in range(i)]), -20, "short bark, attack signal", True, hpf=70)
    for i in range(1, 4): r = rng(f"dein_hiss{i}"); emit(sp, "hiss", i, hiss(r, r.uniform(.7, 1.3)), -25, "hiss, threat", rad=(4, 90), hpf=100)
    for i in range(1, 3):
        r = rng(f"dein_pain{i}"); d = [.6, .85][i - 1]; n = ns(d); f = cv(n, d, (0, 520), (.12, 940), (.4, 820), (.45, 610), (1, 380)) * drift(n, r, .05, 20)
        emit(sp, "pain", i, voice(n, f, swell(n, r, .05, .5, .2, 20), rap(.27, 1.), r, 2600, 9, cv(n, d, (0, .02), (.4, .09), (1, .06)), .2, cv(n, d, (0, .1), (.3, .55), (1, .4)), .25), -19, "hit, screech", peak=-1.5, hpf=80)
    for i in range(1, 3):
        r = rng(f"dein_die{i}"); d = [1.7, 2.3][i - 1]; n = ns(d); f = cv(n, d, (0, 420), (.1, 520), (.4, 300), (1, 130)) * drift(n, r, .04, 8)
        x = voice(n, f, swell(n, r, .05, .65, .28, 9), rap(), r, cv(n, d, (0, 1500), (1, 500)), 10, cv(n, d, (0, .02), (1, .14)), .2, cv(n, d, (0, .2), (1, .6)), cv(n, d, (0, .25), (1, .8))); emit(sp, "dying", i, chain(x, .15 * unit(hiss(r, .9)), gap=(.2,)), -24, "last voice", hpf=60)
    breathloop(sp, 6, 1.5, [(100, -30), (600, -7), (1500, 0), (3500, -6), (9000, -20), (20000, -42)], [(80, -22), (400, -5), (950, 0), (2400, -6), (7000, -20), (18000, -44)], rng("dein_br"), "fast breathing", -36, flut=.05)

# ============================================================ Pachycephalosaurus
def ptr(L=.62, o=.6):
    def fn(u, f): return tube(f, L, .22, .16) * tilt(f, [(30, -20), (90, -3), (200, 0), (900, -2), (2000, -10 + 5 * o), (5000, -25 + 8 * o), (14000, -52)])
    return fn
def pachy():
    print("-- pachycephalosaurus"); sp = "pachy"
    V = lambda r, d, a, b, **k: voice(ns(d), a * cv(ns(d), d, (0, .78), (.18, 1.1), (.5, 1.), (1, .62)) * drift(ns(d), r, .02, 9), swell(ns(d), r, .09, .5, .12, 15), ptr(o=b), r, **{**dict(corner=600, slope=10, jitter=.022, shimmer=.12, sub=.2, breath=.18, frames=8), **k})
    for i in range(1, 4): r = rng(f"pachy_idle{i}"); k = [1, 2, 3][i - 1]; emit(sp, "idle", i, chain(*[V(r, r.uniform(.22, .42), r.uniform(78, 98), .2, corner=300) * r.uniform(.6, 1) for _ in range(k)], gap=[r.uniform(.12, .3)] * k), -28, "grunt while feeding", rad=(4, 90), hpf=35)
    for i in range(1, 4): r = rng(f"pachy_contact{i}"); emit(sp, "contact", i, chain(V(r, .3, 120, .4), V(r, [.7, .55, .95][i - 1], [150, 172, 138][i - 1], .7), gap=(.06,)), -23, "two-part call", True, hpf=35)
    for i in range(1, 3): r = rng(f"pachy_alarm{i}"); emit(sp, "alarm", i, chain(*[V(r, r.uniform(.17, .26), r.uniform(178, 215), 1., corner=1300, breath=.28) * r.uniform(.8, 1) for _ in range(1 + i)], gap=[r.uniform(.18, .35)] * 3), -20, "bark", True, hpf=40)
    for i in range(1, 5):
        r = rng(f"pachy_knock{i}"); n = ns(.7); x = np.zeros(n); f = r.uniform(245, 300) * np.array([1, 1.55, 2.2, 3.1, 4.4, 6.1]) * r.uniform(.95, 1.05, 6)
        for t0, g in ((0, 1.), (r.uniform(.03, .07), r.uniform(.1, .3))): add(x, modes(.12, f, np.array([.045, .035, .028, .02, .013, .009]), [1, .9, .7, .5, .35, .2], r, .0002), ns(t0), g); add(x, burst(.02, [(250, -8), (900, 0), (3000, -4), (10000, -18)], r, .0001, .008), ns(t0), .8 * g); add(x, thud(r, 92, .08), ns(t0), .7 * g)
        add(x, V(r, .22, 95, .2), ns(.03), .04); emit(sp, "knock", i, x, -21, "two domes meet, rut", peak=-1, rad=(10, 500), hpf=35)
    for i in range(1, 3): r = rng(f"pachy_pain{i}"); d = .7 + .25 * i; n = ns(d); emit(sp, "pain", i, voice(n, cv(n, d, (0, 210), (.12, 390), (.4, 330), (.45, 240), (1, 140)) * drift(n, r, .05, 14), swell(n, r, .05, .5, .2, 18), ptr(.52, 1.), r, 1900, 9, cv(n, d, (0, .02), (.4, .08), (1, .05)), .18, cv(n, d, (0, .1), (.35, .55), (1, .4)), .22), -19, "hit", peak=-1.5, hpf=40)
    for i in range(1, 3): r = rng(f"pachy_die{i}"); d = 2. + .6 * i; n = ns(d); x = voice(n, cv(n, d, (0, 190), (.12, 215), (.45, 130), (1, 62)) * drift(n, r, .035, 6), swell(n, r, .05, .65, .25, 7), ptr(), r, cv(n, d, (0, 1000), (1, 250)), 10, cv(n, d, (0, .02), (1, .13)), .17, cv(n, d, (0, .15), (1, .65)), cv(n, d, (0, .2), (1, .7))); emit(sp, "dying", i, chain(x, .15 * unit(snort(r, .9, .6, .1)), gap=(.25,)), -23, "last voice", hpf=35)
    breathloop(sp, 5, 2.3, [(80, -26), (400, -6), (900, 0), (2200, -6), (6000, -18), (16000, -40)], [(60, -18), (250, -4), (560, 0), (1400, -5), (4500, -18), (14000, -42)], rng("pachy_br"), "breathing", -34, flut=.08)

# ============================================================ Ankylosaurus
def atr(L=1.55, o=.3):
    """long looped nose: many soft resonances and a dull top"""
    def fn(u, f): return (tube(f, L, .24, .15) + .7 * tube(f, L * 1.37, .3, .15, False)) * tilt(f, [(20, -8), (55, 0), (250, 0), (600, -7 + 4 * o), (1500, -19 + 8 * o), (4000, -36 + 10 * o), (12000, -64)])
    return fn
def whoosh(r, d=.75, big=1.):
    """tail club passes: the air closes behind a blunt body"""
    n = ns(d); u = np.linspace(-1, 1, n); v = np.exp(-(u / .36) ** 2); sp_ = [(f, 0) for f in (20,)]
    f = np.fft.rfftfreq(2048, 1 / SR); M = np.array([gains(f, [(20, -8), (60 + 160 * q / big, 0), (200 + 520 * q / big, -4), (900 + 1500 * q, -18), (5000, -40), (20000, -70)]) * (q ** 1.6 + 1e-4) for q in np.interp(np.linspace(-1, 1, 60), u, v)])
    return tvfilt(r.standard_normal(n), M) * np.exp(.2 * slow(n, 6, 40, r)) * fadeout(n)
def anky():
    print("-- ankylosaurus"); sp = "anky"
    V = lambda r, d, a, o=.3, shape=((0, .82), (.25, 1.08), (.6, 1.), (1, .66)), **k: voice(ns(d), a * cv(ns(d), d, *shape) * drift(ns(d), r, .025), swell(ns(d), r, .14, .45, .14, 7), atr(o=o), r, **{**dict(corner=230, slope=10, jitter=.03, shimmer=.14, sub=.3, breath=.2), **k})
    def wheeze(r, d, inward=False):
        n = ns(d); u = np.linspace(0, 1, n); e = np.sin(np.pi * u ** (1.3 if inward else .7)) ** 1.3; a = breathnoise(n, [(60, -22), (300, -5), (700, 0), (1300, -3), (3000, -13), (9000, -33)], r, e, .2, 21)
        f0 = 430 * cv(n, d, (0, .9), (.5, 1.12), (1, .94)) * drift(n, r, .02, 9); w = np.sin(2 * np.pi * np.cumsum(f0) / SR + 1.6 * slow(n, 20, 160, r)) * e; return unit(a) + .16 * unit(w)          # air through a narrow wet passage, a blurred tone
    for i in range(1, 4): r = rng(f"anky_idle{i}"); emit(sp, "idle", i, [lambda: chain(wheeze(r, .9), .8 * wheeze(r, .7, True), gap=(.2,)), lambda: V(r, .9, 52), lambda: chain(V(r, .5, 58), .5 * unit(snort(r, .5, 1.1)), gap=(.1,))][i - 1](), -28, ["wheeze", "low grunt", "grunt and snort"][i - 1], rad=(6, 140))
    for i in range(1, 4): r = rng(f"anky_contact{i}"); emit(sp, "contact", i, V(r, [2.3, 1.8, 2.8][i - 1], [62, 70, 56][i - 1], .5, corner=300) + 0, -22, "groan", True)
    for i in range(1, 3): r = rng(f"anky_alarm{i}"); emit(sp, "alarm", i, chain(*[unit(snort(r, r.uniform(.35, .5), 1.05, .5, 22)) * .8 + np.pad(V(r, .33, 80, .8, corner=500), (0, 48000))[:1] * 0 for _ in range(i)], V(r, 1.2, 84, .9, corner=520, sub=.45), gap=[.18] * i), -19, "blow and rough groan, turns its tail", True)
    for i in range(1, 5): r = rng(f"anky_swing{i}"); emit(sp, "swing", i, whoosh(r, r.uniform(.6, .95)), -24, "tail club swings past", rad=(8, 120), hpf=25)
    for i in range(1, 5):
        r = rng(f"anky_clubhit{i}"); n = ns(.9); x = np.zeros(n); f = r.uniform(130, 175) * np.array([1, 1.6, 2.4, 3.5, 5.3, 8]) * r.uniform(.95, 1.05, 6)
        add(x, thud(r, 58, .16, .9), 0, .9); add(x, modes(.2, f, np.array([.09, .07, .05, .035, .02, .012]), [1, .9, .7, .5, .35, .2], r, .0003), 0, .8); add(x, burst(.05, [(100, -6), (400, 0), (1800, -3), (7000, -13), (18000, -30)], r, .0002, .03), 0, 1.8)
        if i % 2 == 0: [add(x, twig(r, 2.2), ns(a), r.uniform(.15, .5)) for a in r.exponential(.03, 6)]
        emit(sp, "clubhit", i, x, -18, "tail club hits (even numbers: wood or bone breaks)", peak=-.8, rad=(12, 600), hpf=24)
    for i in range(1, 3): r = rng(f"anky_pain{i}"); emit(sp, "pain", i, V(r, .9 + .4 * i, 118, 1., ((0, .6), (.12, 1.2), (.4, 1.), (1, .6)), corner=900, sub=.5, jitter=.05), -19, "hit", peak=-1.5)
    for i in range(1, 3): r = rng(f"anky_die{i}"); d = 3. + .7 * i; n = ns(d); emit(sp, "dying", i, chain(V(r, d, 60, .4, ((0, 1.1), (.15, 1.2), (.5, .8), (1, .42)), jitter=cv(n, d, (0, .03), (1, .17)), sub=cv(n, d, (0, .3), (1, .75)), breath=cv(n, d, (0, .2), (1, .6))), .2 * unit(wheeze(r, 1.7)), gap=(.3,)), -22, "last groan")
    r = rng("anky_br"); breathloop(sp, 4, 4.0, [(60, -22), (300, -5), (700, 0), (1300, -3), (3000, -13), (9000, -33)], [(40, -14), (150, -3), (330, 0), (800, -4), (2000, -12), (8000, -34)], r, "wheezing breath", -32, flut=.25)

# ============================================================ Gallimimus
def gtr(L=.42, nas=1.):
    def fn(u, f): return tube(f, L, .16, .11) * tilt(f, [(60, -30), (200, -9), (420, -1), (900, 0), (1600, -1), (2600, -7), (5000, -17), (12000, -40)]) * (1 + nas * 1.4 * np.exp(-((f - 820) / 170) ** 2))
    return fn
def galli():
    print("-- gallimimus"); sp = "galli"
    def honk(r, d, b, brk=1.42, L=.42):
        n = ns(d); k = r.uniform(.22, .34); step = 1 / (1 + np.exp(-(np.linspace(0, 1, n) - k) / .012))       # the voice breaks upward like a goose
        f = b * (1 + (brk - 1) * step) * cv(n, d, (0, .92), (.3, 1.02), (.7, 1.), (1, .82)) * drift(n, r, .012, 9)
        return voice(n, f, swell(n, r, .07, .35, .10, 14), gtr(L), r, 1300, 9, .010, .09, .22 * (1 - step) + .04, .09, frames=6)
    for i in range(1, 4): r = rng(f"galli_idle{i}"); emit(sp, "idle", i, chain(*[honk(r, r.uniform(.10, .2), r.uniform(190, 240), 1.08) * r.uniform(.5, 1) for _ in range(i + 1)], gap=[r.uniform(.12, .4) for _ in range(i)]), -29, "low talk while feeding", rad=(4, 90), hpf=60)
    for i in range(1, 4): r = rng(f"galli_contact{i}"); emit(sp, "contact", i, chain(*[honk(r, r.uniform(.30, .52), [268, 300, 246][i - 1] * r.uniform(.97, 1.03)) * r.uniform(.8, 1) for _ in range([1, 2, 3][i - 1])], gap=[r.uniform(.15, .35)] * 3), -21, "honk", True, hpf=60)
    for i in range(1, 4):
        r = rng(f"galli_flock{i}"); n = ns(5.); x = np.zeros((n, 1))[:, 0]
        for a in range(7):
            b = r.uniform(200, 330); L = .42 * 250 / b * r.uniform(.9, 1.1); g = r.uniform(.25, 1); fc = 2000 + 7000 * g
            for t0 in np.sort(r.uniform(0, 4.2, r.integers(3, 7))): add(x, lp(honk(r, r.uniform(.09, .34), b * r.uniform(.94, 1.06), r.choice([1.05, 1.2, 1.42]), L), fc, 1), ns(t0), g * r.uniform(.5, 1))
        emit(sp, "flock", i, x, -24, "flock chatter, 7 birds", rad=(15, 350), hpf=60)
    for i in range(1, 3):
        r = rng(f"galli_alarm{i}"); pr = []
        for k in range(1 + i): d = r.uniform(.28, .5); n = ns(d); f = r.uniform(2050, 2350) * cv(n, d, (0, .72), (.2, 1.06), (.7, 1.), (1, .78)) * drift(n, r, .012, 25); e = swell(n, r, .08, .3, .13, 22); pr.append(unit(tone(n, f, [1, .10, .05], r, .004) * e) + .28 * unit(breathnoise(n, [(700, -22), (1900, 0), (3200, -5), (8000, -18), (20000, -40)], r, e)) + .09 * honk(r, d, 520, 1.1, .2))
        emit(sp, "alarm", i, chain(*pr, gap=[r.uniform(.08, .2)] * 3), -20, "alarm whistle, the flock runs", True, hpf=100)
    for i in range(1, 3): r = rng(f"galli_pain{i}"); d = .5 + .25 * i; n = ns(d); emit(sp, "pain", i, voice(n, cv(n, d, (0, 380), (.12, 690), (.4, 610), (.45, 430), (1, 250)) * drift(n, r, .05, 16), swell(n, r, .05, .5, .2, 20), gtr(.36), r, 2200, 9, cv(n, d, (0, .02), (.4, .08), (1, .05)), .18, cv(n, d, (0, .1), (.35, .5), (1, .4)), .2), -19, "hit", peak=-1.5, hpf=60)
    for i in range(1, 3): r = rng(f"galli_die{i}"); d = 1.6 + .5 * i; n = ns(d); emit(sp, "dying", i, voice(n, cv(n, d, (0, 330), (.1, 360), (.45, 240), (1, 105)) * drift(n, r, .04, 8), swell(n, r, .05, .65, .28, 8), gtr(), r, cv(n, d, (0, 1300), (1, 400)), 10, cv(n, d, (0, .015), (1, .13)), .17, cv(n, d, (0, .1), (1, .6)), cv(n, d, (0, .15), (1, .7))), -23, "last voice", hpf=50)
    breathloop(sp, 6, 1.9, [(90, -28), (500, -6), (1150, 0), (2800, -6), (8000, -20), (20000, -44)], [(70, -20), (320, -4), (720, 0), (1900, -6), (6000, -20), (18000, -46)], rng("galli_br"), "breathing after a run", -35, flut=.05)

ALL = dict(tri=tri, para=para, trex=trex, dein=dein, pachy=pachy, anky=anky, galli=galli)
if __name__ == "__main__":
    for k in sys.argv[1:] or ALL: robust(ALL[k])
