"""Camp, journal, interface and three pieces of music."""
import sys
from core import *
from mats import *
from bodies import cloud, bladegrain

def paper(r, d=.5, stiff=.5):
    """a page bends: many tiny buckles and air under the sheet"""
    n = ns(d + .1); e = np.sin(np.pi * np.clip(tt(n) / d, 0, 1) ** r.uniform(.7, 1.3)) ** 1.3 * np.exp(.5 * slow(n, 4, 25, r))
    pool = [burst(r.uniform(.002, .008), [(400, -16), (c / 2, -6), (c, 0), (c * 2, -5), (c * 5, -20)], r, .0002, .004) for c in r.uniform(1200, 5200, 50)]
    x = unit(scatter(n, pool, 420 * e, r, stereo=False, wrap=False)) * .5 + .45 * noise(n, [(120, -14), (400, -4), (1000, 0), (3000, -4), (8000, -14), (18000, -34)], r) * e
    for _ in range(r.poisson(3 * stiff)): add(x, modes(.04, r.uniform(500, 2200, 5), r.uniform(.005, .015, 5), r.uniform(.3, 1, 5), r, .0003), ns(r.uniform(.1, .8) * d), r.uniform(.1, .5))
    return x * fadeout(n)
def woodtap(r, f=420, g=1., soft_=.001):
    x = modes(.12, f * np.array([1, 1.7, 2.75, 4.1, 5.6]) * r.uniform(.97, 1.03, 5), np.array([.022, .017, .012, .008, .005]), [1, .8, .5, .3, .15], r, soft_); add(x, burst(.01, [(300, -8), (1000, 0), (3000, -8), (10000, -28)], r, soft_, .008), 0, .8); return x * g

def camp():
    print("-- camp")
    def fire(r, n, big):
        x = np.zeros((n, 2)); fl = np.exp(.45 * slow(n, 1.2, 11, r)) * np.exp(.2 * slow(n, .05, .4, r))
        x += big * .42 * noise2(n, [(25, -8), (60, 0), (150, -4), (400, -11), (1200, -24), (5000, -46)], r, .3) * fl[:, None]            # flames breathe
        x += big * .26 * noise2(n, [(200, -20), (800, -4), (2000, 0), (5000, -5), (11000, -16), (20000, -32)], r) * (fl ** 1.4)[:, None]
        def crack(q): c = q.uniform(900, 6000); return burst(q.uniform(.002, .012), [(150, -18), (c / 2.5, -5), (c, 0), (c * 2, -6), (c * 6, -26)], q, .00006, q.uniform(.001, .007)) + 0
        rate = 10 * np.exp(1.1 * slow(n, .3, 5, r)); x += 1.3 * scatter(n, [crack(r) for _ in range(120)], rate * (.35 + .65 * big), r, gain=lambda k: .12 * pareto(k, r, 1.7, 10))
        pops = [twig(r, r.uniform(.5, 1.3)) for _ in range(16)]; x += .9 * scatter(n, pops, .55 * (.3 + big), r, gain=lambda k: .4 * pareto(k, r, 1.9, 4))
        sizz = [noise(ns(.7), [(1500, -18), (4500, 0), (9000, -3), (18000, -16)], r) * np.sin(np.pi * np.linspace(0, 1, ns(.7)) ** .5) ** 1.5 for _ in range(5)]; x += .04 * scatter(n, sizz, .12, r)
        return x
    r = rng("fire"); save("camp_fire_loop_01", fire(r, ns(56), 1.), loud=-25, peak=-2.5, loop=True, use="camp fire", radius=(2, 40), hpf=28)
    r = rng("ember"); save("camp_embers_loop_01", fire(r, ns(48), .10), loud=-36, peak=-4, loop=True, use="embers, late night", radius=(1, 14), hpf=40)
    r = rng("tentl"); n = ns(44); g = np.exp(.5 * slow(n, .05, .5, r)); g /= g.mean(); fl = np.clip(slow(n, 1.5, 7, r), 0, None)
    x = noise2(n, [(30, -14), (90, -2), (220, 0), (600, -7), (1800, -16), (6000, -34)], r, .3) * (g ** 1.6 * (.4 + .8 * fl))[:, None]
    x += .3 * unit(scatter(n, [cloth(r, .14, .9, 1) for _ in range(30)], 5 * g ** 3, r)); save("camp_tent_wind_loop_01", x, loud=-31, peak=-4, loop=True, use="tent cloth in the wind, inside or near", radius=(3, 25), hpf=35)
    for i in range(1, 5): r = rng(f"tent{i}"); x = np.zeros(ns(1.)); add(x, cloth(r, .7, 1., 4), 0, 1); add(x, thud(r, 130, .06, 1.), ns(r.uniform(.1, .4)), .4); save(f"camp_tent_cloth_{i:02d}", x, loud=-31, peak=-4, use="tent flap is pushed aside", radius=(1, 18), hpf=60)
    for i in range(1, 4):
        r = rng(f"jo{i}"); x = np.zeros(ns(.95)); add(x, cloth(r, .3, .2, 1), 0, .3); add(x, woodtap(r, 230, 1, .002), ns(.05), .12); add(x, paper(r, .5, .4), ns(.18), .7); add(x, thud(r, 150, .05, 1.), ns(.62), .45); save(f"journal_open_{i:02d}", x, loud=-32, peak=-5, use="leather journal opens", hpf=60)
        r = rng(f"jc{i}"); x = np.zeros(ns(.7)); add(x, paper(r, .25, .3), 0, .5); add(x, thud(r, 125, .06, 1.), ns(.24), 1.); add(x, burst(.05, [(150, -6), (500, 0), (1600, -6), (6000, -22)], r, .001, .03), ns(.24), .5); save(f"journal_close_{i:02d}", x, loud=-31, peak=-5, use="journal closes", hpf=50)
    for i in range(1, 6): r = rng(f"jp{i}"); save(f"journal_page_{i:02d}", paper(r, r.uniform(.4, .75), .6), loud=-32, peak=-5, use="page turns", hpf=90)
    for i in range(1, 6):
        r = rng(f"pen{i}"); x = np.zeros(ns(1.5)); t = 0
        for _ in range(r.integers(4, 9)):
            d = r.uniform(.05, .2); m = ns(d); v = np.sin(np.pi * np.linspace(0, 1, m) ** r.uniform(.7, 1.4)) ** .8; add(x, noise(m, [(300, -16), (900, -6), (2200, 0), (4500, -3), (9000, -12), (18000, -30)], r) * v * np.exp(.7 * slow(m, 60, 700, r)), ns(t), r.uniform(.5, 1)); add(x, woodtap(r, 700, 1., .0008), ns(t), .10); t += d + r.uniform(.03, .14)
        save(f"journal_pencil_{i:02d}", x, loud=-36, peak=-8, use="pencil draws the trophy, chain at random", hpf=120)
    for i in range(1, 5):
        r = rng(f"mug{i}"); x = np.zeros(ns(.8)); f = np.array([820, 1130, 1920, 2650, 3480, 4900, 6700]) * r.uniform(.985, 1.015, 7)
        for t0, g in ((0, 1.), (r.uniform(.03, .08), .35)): add(x, modes(.3, f, np.array([.09, .08, .06, .05, .04, .025, .018]), [.6, 1, .7, .5, .35, .2, .12], r, .0005), ns(t0), .4 * g); add(x, woodtap(r, 260), ns(t0), .7 * g)
        save(f"camp_mug_{i:02d}", x, loud=-32, peak=-5, use="enamel mug set on the table", radius=(1, 15), hpf=80)
    print("-- interface")
    ui = [("move", 1, lambda r: woodtap(r, 640, 1., .0015)), ("move", 2, lambda r: woodtap(r, 580, 1., .0015)), ("move", 3, lambda r: woodtap(r, 700, 1., .0015)), ("select", 1, lambda r: woodtap(r, 330, 1., .001) + np.pad(woodtap(r, 480, .4), (0, 0))), ("back", 1, lambda r: woodtap(r, 250, 1., .002)),
          ("page", 1, lambda r: paper(r, .22, .2)), ("mark", 1, lambda r: noise(ns(.13), [(400, -12), (1800, 0), (4500, -4), (12000, -22)], r) * np.sin(np.pi * np.linspace(0, 1, ns(.13))) * np.exp(.6 * slow(ns(.13), 60, 500, r))), ("deny", 1, lambda r: thud(r, 170, .045, 1.))]
    for nm, i, fn in ui: r = rng(f"ui{nm}{i}"); save(f"ui_{nm}_{i:02d}", lp(fn(r), 5000, 1), loud=-37, peak=-8, use=f"interface: {nm}", hpf=90)

# ---------- music
def hz(m): return 440 * 2 ** ((m - 69) / 12)
def piano(m, vel, r, dur=7.):
    """felt piano: soft hammer, two or three strings slightly apart, two stage decay, wood"""
    f0 = hz(m); n = ns(dur); t = tt(n); B = 2.2e-4 * 2 ** ((m - 50) / 14); x = np.zeros(n); K = int(min(26, 9000 / f0)); cut = 520 + 1500 * vel ** 1.3 + f0 * .6
    for k in range(1, K + 1):
        fk = f0 * k * np.sqrt(1 + B * k * k); a = np.exp(-(fk / cut) ** .85 * 1.15) * abs(np.sin(np.pi * k * .118)) / k ** .25; T = 11 * (110 / fk) ** .55 / (1 + fk / 6000)
        for s in range(2 if m < 45 else 3):
            d = 1 + r.normal(0, .00022); x += a * np.sin(2 * np.pi * fk * d * t + r.uniform(-.5, .5)) * (.75 * np.exp(-6.9 * t / (T * .33)) + .25 * np.exp(-6.9 * t / T))
    x *= np.clip(t / (.004 + .003 * (1 - vel)), 0, 1) ** 1.4; x = x / np.abs(x).max()
    h = thud(r, 105, .05, 1.); add(x, h, 0, .07); add(x, burst(.05, [(150, -4), (420, 0), (1100, -8), (4000, -26)], r, .003, .035), 0, .035)                       # felt and key bed
    return x * vel * fadeout(n, .2)
def strings(m, d, dyn, r, voices=7, att=1.6, rel=2.):
    """a few real players: each with own pitch drift, vibrato, bow noise; body of the instrument as fixed resonances"""
    n = ns(d + rel); t = tt(n); f = hz(m); out = np.zeros((n, 2)); env = np.sin(np.clip(t / att, 0, 1) * np.pi / 2) ** 1.6 * np.where(t > d, np.exp(-np.maximum(t - d, 0) / (rel * .28)), 1) * fadeout(n, .1)
    body = lambda q: gains(q, [(60, -12), (180, -1), (290, 2), (400, -1), (520, 2), (900, -2), (1600, -4), (2600, -5), (4000, -14), (8000, -32)]) if m >= 48 else gains(q, [(40, -10), (100, 0), (190, 2), (330, -2), (600, -3), (1300, -8), (2500, -17), (6000, -38)])
    for v in range(voices):
        onset = np.clip((t - r.uniform(0, .25)) / .4, 0, 1); vib = .0032 * np.sin(2 * np.pi * np.cumsum(r.uniform(4.6, 5.8) * (1 + .1 * slow(n, .3, 2, r))) / SR) * np.clip((t - r.uniform(.4, 1.2)) / 1.2, 0, 1)
        ff = f * (1 + r.normal(0, .0016) + .0016 * slow(n, .2, 3, r) + vib); ph = 2 * np.pi * np.cumsum(ff) / SR; press = env * np.exp(.12 * slow(n, .5, 6, r)) * onset; y = np.zeros(n)
        for k in range(1, int(min(28, 7000 / f)) + 1): y += np.sin(k * ph + r.uniform(0, 6.28)) / k * float(body(np.array([f * k]))[0]) * press ** (1 + .10 * k)
        y = y * .5 + .028 * noise(n, [(150, -20), (600, -6), (1800, 0), (4000, -6), (9000, -22)], r) * press * (.6 + .4 * np.cos(ph)); th = (np.clip((v - (voices - 1) / 2) / voices * 1.5, -1, 1) + 1) * np.pi / 4
        out[:, 0] += y * np.cos(th); out[:, 1] += np.roll(y, ns(r.uniform(0, .004))) * np.sin(th)
    return out / np.sqrt(voices) * dyn * .68
def drum(vel, r, f=47.):
    """big frame drum with a felt mallet"""
    n = ns(3.5); t = tt(n); x = np.zeros(n)
    for q, T, a in ((1, 2.0, 1), (1.59, 1.1, .6), (2.14, .7, .4), (2.3, .6, .3), (2.65, .45, .25), (2.92, .4, .2), (3.5, .25, .15), (4.1, .18, .1)): x += a * np.sin(2 * np.pi * np.cumsum(f * q * r.uniform(.995, 1.005) * (1 + .05 * vel * np.exp(-t / .06))) / SR + r.uniform(0, .6)) * np.exp(-6.9 * t / T)
    x *= np.clip(t / .006, 0, 1); add(x, burst(.08, [(60, -4), (180, 0), (600, -8), (2500, -28)], r, .004, .05), 0, .35); return x / np.abs(x).max() * vel
def music():
    print("-- music")
    def mix(*a): robust(mix_, *a)
    def mix_(name, sec, pn, st_, dr, wet, loud, use):
        r = rng(name); n = ns(sec); dry = np.zeros((n, 2)); send = np.zeros((n, 2)); beat = 0
        def put(x, t, pan=0., s=1.):
            th = (pan + 1) * np.pi / 4; y = x if x.ndim == 2 else np.stack([x * np.cos(th), x * np.sin(th)], 1)
            for c in (0, 1): add(dry[:, c], y[:, c], ns(t)); add(send[:, c], y[:, c], ns(t), s)
        for i, (t, m, v) in enumerate(pn): put(robust(lambda: piano(m, v, rng(f'{name}p{i}'))), t + r.normal(0, .014) + .012, (m - 60) / 60, .8)
        for i, (t, m, d, g) in enumerate(st_): put(robust(lambda: strings(m, d, g, rng(f'{name}s{i}'))), max(t + r.normal(0, .05), 0), 0, 1.)
        for i, (t, v) in enumerate(dr): put(robust(lambda: drum(v, rng(f'{name}d{i}'))), t, 0, 1.2)
        w = conv(send, ir("hall", 1))[:n]; x = dry + db(wet) * w * 2.2; x += .0006 * noise2(n, [(40, -4), (200, 0), (2000, -8), (9000, -20)], r)
        x = eq(x, [(25, -8), (60, 0), (2500, 0), (6000, -3), (14000, -12)])
        save(name, x * fadeout(n, .14)[:, None], loud=loud, peak=-3, use=use, hpf=26, keep=True)
    # menu: D minor with open fifths, about 66 s, one bar = 4.6 s
    b = 4.6; H = [(38, [57, 62, 64]), (34, [58, 62, 65]), (41, [57, 60, 67]), (36, [55, 62, 64]), (43, [58, 62, 69]), (38, [57, 64, 65]), (34, [53, 60, 62]), (33, [57, 62, 64]), (38, [57, 62, 66])]
    mel = [(.0, 0, 74, .42), (0, 2.6, 69, .30), (1, 1.1, 72, .36), (1, 3.4, 70, .28), (2, .4, 69, .38), (2, 2.8, 76, .30), (3, 1.3, 74, .34), (4, 0.2, 77, .42), (4, 2.2, 76, .32), (4, 3.5, 74, .28), (5, 1.8, 69, .34), (6, .6, 72, .36), (6, 3.2, 69, .26), (7, 1.4, 67, .32), (8, 1.2, 69, .34), (8, 3.0, 74, .22)]
    pn = [(1.0 + i * b, q, .40) for i, (q, _) in enumerate(H)] + [(1.0 + i * b + .05 + .32 * j, q, .26) for i, (_, c) in enumerate(H) for j, q in enumerate(c)] + [(1.0 + (a + 0) * b + t, m, v) for a, t, m, v in mel]
    st_ = [(1. + 2 * b + .3, 50, 2 * b, .10), (1. + 2 * b + .3, 57, 2 * b, .08), (1. + 4 * b, 43, 1.0 * b, .12), (1. + 4 * b, 55, b, .09), (1. + 4 * b, 62, b, .07), (1. + 5 * b, 38, b, .12), (1. + 5 * b, 57, b, .09), (1. + 5 * b, 65, b, .06), (1. + 6 * b, 46, b, .10), (1. + 6 * b, 58, b, .08), (1. + 6 * b, 62, 2 * b, .06), (1. + 7 * b, 45, b, .11), (1. + 7 * b, 57, b, .08), (1. + 8 * b, 38, 1.5 * b, .12), (1. + 8 * b, 57, 1.5 * b, .08), (1. + 8 * b, 66, 1.3 * b, .045)]
    mix("music_menu_01", 54, pn, st_, [(1. + 4 * b, .22), (1. + 5 * b, .16), (1. + 8 * b, .24)], -9, -27, "menu, plays once, then silence")
    b = 2.9; pn = [(.6, 43, .36), (.65, 50, .30), (1.0, 59, .32), (1.35, 62, .30), (1.75, 69, .40), (.6 + b, 40, .36), (.7 + b, 55, .30), (1.1 + b, 62, .3), (1.6 + b, 71, .42), (.6 + 2 * b, 36, .38), (.7 + 2 * b, 55, .3), (1.05 + 2 * b, 64, .32), (1.5 + 2 * b, 74, .42), (2.6 + 2 * b, 71, .3), (.6 + 3.2 * b, 38, .34), (.8 + 3.2 * b, 57, .3), (1.3 + 3.2 * b, 62, .3), (1.9 + 3.2 * b, 69, .32), (.6 + 4.4 * b, 43, .32), (.9 + 4.4 * b, 62, .26), (1.5 + 4.4 * b, 67, .24)]
    st_ = [(.8, 43, 2 * b, .11), (.9, 55, 2 * b, .08), (.8 + 2 * b, 48, 1.2 * b, .11), (.8 + 2 * b, 64, 1.2 * b, .07), (.8 + 3.2 * b, 50, 1.2 * b, .11), (.8 + 3.2 * b, 57, 1.2 * b, .08), (.8 + 4.4 * b, 43, 1.6 * b, .10), (.8 + 4.4 * b, 59, 1.6 * b, .07)]
    mix("music_trophy_01", 25, pn, st_, [(.6, .26), (.6 + 2 * b, .20), (.6 + 4.4 * b, .16)], -9, -26, "trophy page fills, warm G major")
    st_ = [(.3, 33, 9, .13), (1.5, 45, 7.5, .09), (3.2, 46, 5.5, .06), (10., 41, 7, .11), (10.5, 53, 7, .07), (11.5, 60, 6, .05), (18., 38, 6, .10), (18.3, 57, 5.5, .06)]; pn = [(2.2, 33, .42), (5.6, 58, .24), (6.4, 57, .26), (10.4, 41, .34), (12.6, 65, .28), (13.8, 64, .24), (15.6, 60, .28), (18.4, 38, .34), (19.4, 57, .26), (20.4, 64, .26), (22., 69, .24)]
    mix("music_waking_01", 30, pn, st_, [(.3, .42), (1.35, .20), (4.4, .26), (5.45, .13)], -7, -28, "death and waking up in the camp")

if __name__ == "__main__":
    for k in sys.argv[1:] or ["camp", "music"]: globals()[k]()
