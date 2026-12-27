"""Species table. python Scripts/trees/species.py parts | <tree names...> | all | list"""
import os, sys, time
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import parts as pt, grow
from grow import Wood, Place, conifer, export, PLEN, ROOT
from functools import partial
PD = ROOT + "/Source_Assets/trees/parts/"

# name: (nominal length, material, maker)
PARTS = {
    "FirA": (1.0, "Needle", lambda: pt.fir_spray(11, 1.0)), "FirB": (1.0, "Needle", lambda: pt.fir_spray(12, 1.0, droop=.55, width=.4)), "FirC": (.6, "Needle", lambda: pt.fir_spray(13, .6, spacing=.05)),
    "FirD": (.6, "Needle", lambda: pt.fir_spray(14, .6, spacing=.045, width=.52)), "FirE": (.36, "Needle", lambda: pt.fir_spray(15, .36, spacing=.04, width=.5)), "FirTip": (.6, "Needle", lambda: pt.fir_spray(16, .6, spacing=.05, width=.42, droop=-.1, hang=.1, ang=46)),
    "FirHang": (.8, "Needle", lambda: pt.fir_spray(17, .8, spacing=.06, width=.3, droop=.5, hang=.9)), "FirHang2": (.55, "Needle", lambda: pt.fir_spray(18, .55, spacing=.05, width=.3, droop=.7, hang=.9)),
    "FirSparse": (.8, "Needle", lambda: pt.fir_spray(19, .8, spacing=.075, width=.42, bare=.45, brown=.12, dens=210, fresh=.5)),
    "FirDead": (.8, "Needle", lambda: pt.dead_twig(21, .8)), "FirDead2": (.6, "Needle", lambda: pt.dead_twig(22, .6, lichen=.8)), "Beard1": (1., "Needle", lambda: pt.lichen_beard(23)), "SnagTwig": (.8, "SnagTwig", lambda: pt.dead_twig(31, .8, lichen=.15)), "SnagTwig2": (.6, "SnagTwig", lambda: pt.dead_twig(32, .6, lichen=.4)),
    "CedA": (.75, "Cedar", lambda: pt.cedar_spray(41, .75)), "CedB": (.6, "Cedar", lambda: pt.cedar_spray(42, .6, droop=.6)), "CedC": (.45, "Cedar", lambda: pt.cedar_spray(43, .45, spacing=.028)), "CedHang": (.7, "Cedar", lambda: pt.cedar_spray(44, .7, droop=1.3, width=.34)), "CedSparse": (.6, "Cedar", lambda: pt.cedar_spray(45, .6, spacing=.06, brown=.5, fresh=.4)),
    "MossA": (1., "Needle", lambda: pt.moss_tuft(51)), "MossB": (1., "Needle", lambda: pt.moss_tuft(52, .045, 20, .042)), "MossC": (1., "Needle", lambda: pt.moss_tuft(53, .08, 34, .036)),
    "Beard2": (1., "Needle", lambda: pt.lichen_beard(24, .45, 34, .15)),
}
FIR = dict(tufts=0, parts=["FirA", "FirB", "FirC", "FirD", "FirE"], tip=["FirTip"], hang=["FirHang", "FirHang2"], sparse=["FirSparse"], dead=["FirDead", "FirDead2"], beards=["Beard1", "Beard2"], ang=56, space=.105, wide=.44, lmax=1.3, bare=.1, droop=.42, lift=.32, sag=.16, ontop=.22, pend=.5, brad=.0088, prof=.46)


def fir_edge(H, dbh, Lmax, **k):
    d = dict(FIR, tufts=400, H=H, dbh=dbh, crown=.055 * H, Lmax=Lmax, whorl=(3, 5), scatter=.14, shape=lambda t: (1 - t) ** .8 * (.8 + .2 * min(1, t * 6)) + .035, elev=lambda t: -14 + 58 * t ** 1.4, inter=lambda t: .62 - .3 * t, between=1.4, oneside=.14, rough=.38, miss=.07, ndead=10, deadlow=.1, beard=.25, shade=.6,
             trunk=dict(tile=1.5, relief=.045, butt=1.7, roots=6, root_len=.9, sweep=.12, moss=.75, moss_h=1.6)); d.update(k); return d


def fir_old(H, dbh, crown, Lmax, **k):
    def shape(t): return (.62 + .38 * np.sin(min(1, t * 2.2 + .15) * np.pi / 2)) * (1 - t ** 2.6) ** .8 * (1 if t < .5 else 1.0) + .03
    d = dict(FIR, tufts=1500, H=H, dbh=dbh, crown=crown, Lmax=Lmax, whorl=(2, 4), scatter=.3, shape=shape, elev=lambda t: -18 + 60 * t ** 1.8, inter=lambda t: .75 - .3 * t, between=1.3, oneside=.28, rough=.7, miss=.16, ndead=46, deadlow=.12, beard=.45, shade=.75, Lvar=(.5, 1.18), pend=.42, droop=.55, bmoss=.8, space=.12, wide=.42,
             trunk=dict(relief=.06, butt=1.75, roots=8, root_len=1.0, sweep=.3, moss=.9, moss_h=2.6)); d.update(k); return d


def fir_young(H, dbh, Lmax, **k):
    d = dict(FIR, H=H, dbh=dbh, crown=.05 * H, Lmax=Lmax, whorl=(4, 6), scatter=.03, shape=lambda t: (1 - t) ** .9 + .02, elev=lambda t: 2 + 48 * t ** 1.2, inter=lambda t: .42 - .12 * t, between=1.2, oneside=.1, rough=.25, miss=.05, ndead=0, beard=.0, shade=.35, pend=.12, wide=.42, space=.085, bare=.06, droop=.2, lift=.4, bmoss=.2,
             trunk=dict(bark="BarkYoung", tile=1., tile_w=.6, relief=.006, butt=1.35, roots=5, root_len=.5, sweep=.06, moss=.4, moss_h=.5, res=(.01, .012))); d.update(k); return d


TREES = {
    "FirEdgeA": (101, fir_edge(30, .95, 6.2)), "FirEdgeB": (102, fir_edge(35, 1.1, 6.6, oneside=.25)), "FirEdgeC": (103, fir_edge(23, .62, 4.6)),
    "FirOldA": (111, fir_old(52, 1.75, 17, 5.6)), "FirOldB": (112, fir_old(47, 1.4, 14, 4.8, oneside=.45)), "FirOldC": (113, fir_old(56, 2.0, 21, 6.0)),
    "FirYoungA": (121, fir_young(11, .17, 2.1)), "FirYoungB": (122, fir_young(7.5, .12, 1.65)), "FirYoungC": (123, fir_young(5, .08, 1.25)), "FirYoungD": (124, fir_young(3.2, .055, .95)),
}


# ---------- western red cedar ----------
CED = dict(FIR, parts=["CedA", "CedB", "CedC"], tip=["CedB"], hang=["CedHang", "CedA"], sparse=["CedSparse"], dead=["FirDead", "FirDead2"], ang=52, space=.075, wide=.40, lmax=1.0, bare=.12, droop=.95, lift=1.0, sag=.75, ontop=.05, pend=.75, prof=.45, bbark="BarkCedar")


def cedar(H, dbh, crown, Lmax, **k):
    d = dict(CED, tufts=900, H=H, dbh=dbh, crown=crown, Lmax=Lmax, whorl=(2, 4), scatter=.3, shape=lambda t: (1 - t) ** .62 * (.7 + .3 * min(1, t * 4)) + .03, elev=lambda t: -12 + 45 * t ** 1.6, inter=lambda t: .5 - .22 * t, between=1.2, oneside=.18, rough=.5, miss=.08, ndead=22, deadlow=.15, beard=.2, shade=.6, Lvar=(.6, 1.15), bmoss=.5,
             trunk=dict(bark="BarkCedar", tile=1.5, tile_w=2.8, relief=.035, butt=2.5, roots=9, root_len=.8, flute=.16, sweep=.2, moss=.7, moss_h=1.8, taper=.9)); d.update(k); return d


# ---------- dead snags ----------
def snag(H, dbh, top, ndead, Lmax, **k):
    d = dict(FIR, H=H, dbh=dbh, crown=top, Lmax=Lmax, snag=True, ndead=ndead, deadlow=.1, beard=.35, shade=.3, bmoss=.0, droop=.9, lift=.6, brad=.011, space=.2, bbark="WoodSilver", dead=["SnagTwig", "SnagTwig2"], whorl=(3, 5), scatter=.1, miss=0,
             trunk=dict(bark="WoodSilver", tile=1., tile_w=1.2, relief=.022, butt=1.7, roots=7, root_len=.8, flute=.05, sweep=.25, moss=.45, moss_h=.9, top=top, dead=1.)); d.update(k); return d


TREES.update({
    "CedarA": (201, cedar(42, 1.7, 8, 5.4)), "CedarB": (202, cedar(36, 1.35, 5, 5.0, oneside=.35)), "CedarYoung": (203, cedar(9, .16, .5, 1.9, whorl=(2, 4), inter=lambda t: .3 - .1 * t, ndead=2, tufts=0, scatter=.1, space=.11, trunk=dict(bark="BarkCedar", tile=1.5, tile_w=.5, relief=.006, butt=1.7, roots=6, root_len=.5, sweep=.12, moss=.3, moss_h=.5))),
    "FirSaplingA": (131, fir_young(1.7, .026, .62, inter=lambda t: .26 - .08 * t, whorl=(3, 5), space=.075, between=.8, parts=["FirC", "FirD", "FirE"], trunk=dict(bark="BarkYoung", tile=1., tile_w=.3, relief=.002, butt=1.2, roots=3, root_len=.2, sweep=.03, moss=.0, res=(.01, .012)))),
    "FirSaplingB": (132, fir_young(.85, .014, .36, inter=lambda t: .17 - .05 * t, whorl=(3, 4), space=.06, between=.5, parts=["FirE"], tip=["FirE"], trunk=dict(bark="BarkYoung", tile=1., tile_w=.3, relief=.001, butt=1.2, roots=3, root_len=.1, sweep=.03, moss=.0, res=(.01, .012)))),
    "SnagA": (301, snag(34, .75, 25, 120, 3.4)), "SnagB": (302, snag(24, .5, 19.5, 95, 2.6)), "SnagC": (303, snag(44, 1.25, 13, 22, 3.0, beard=.2)),
})


# ---------- quaking aspen ----------
ASP = ["AspA", "AspB", "AspC", "AspD"]


def aspen(W, Q, rng, H, dbh, base, Lmax, lean=.02, n1=42, sweep=.35):
    """White slender trunk, high open crown: rising branches that fork two or three times, leafy twigs at the ends."""
    axis, radius, Nr = grow.trunk(W, rng, H, dbh, bark="BarkAspen", tile=3., tile_w=.8, relief=.004, butt=1.25, roots=5, root_len=.35, sweep=sweep, lean=lean, taper=.85, moss=.25, moss_h=.5, res=(.012, .02), detail_top=5.)
    from grow import curve, frames, at, nrm, ring_tube, UP; bid = 0
    def limb(p, d, L, r, depth, bid, al0=0.):
        n = max(4, int(L / .14) + 1); P = curve(p, d, L, n, rng, .30 + .1 * L, .42, 1.3 / (1 + .4 * L)); x = np.linspace(0, 1, n); R = r * ((1 - x) ** .8 * .82 + .18) + .0012; R[0] *= 1.25 if depth == 0 else 1.; Rk = max(1, int(round(2 * np.pi * r / .25)))
        V, T, N, uv = ring_tube(P, R, int(np.clip(5 + r * 120, 5, 12)), Rk, rng.random(), 3.); al = np.append(np.repeat(x, len(V) // n), 1.); W.add(V, T, N, uv, np.stack([al * 0, al * 0 + 1, np.full(len(al), .35 + .2 * depth), np.clip(al0 + al * (1 - al0), 0, 1)], 1), bid, al, 0 if r > .02 else 1)
        t, sd, up = frames(P); s = rng.uniform(.2, .32) if depth == 0 else .16; k = int(rng.integers(4))
        while s < .97:
            rest = L * (1 - s); g = k * 2.4 + rng.normal(0, .4); k += 1; a = np.radians(rng.normal(44, 9)); dd = nrm(at(t, s) * np.cos(a) + (at(sd, s) * np.cos(g) + at(up, s) * np.sin(g)) * np.sin(a) + UP * .12); l2 = rest * rng.uniform(.35, .75) + .12
            if l2 > .62 and depth < 2: limb(at(P, s), dd, min(l2, 1.7), max(.003, np.interp(s, x, R) * .62), depth + 1, bid, .4 * depth + .3 * s); step = .26
            else: nm = ASP[int(rng.integers(4))]; Q.add(nm, at(P, s), dd, UP, np.clip(l2 / PLEN[nm], .75, 1.3), bid, rng.normal(0, .8)); step = .085
            s += step / L * rng.uniform(.7, 1.3)
        nm = ASP[int(rng.integers(4))]; Q.add(nm, at(P, .96), nrm(at(t, .98) + UP * .1), UP, rng.uniform(.8, 1.15), bid, rng.normal(0, .8))
    z = base; az = rng.uniform(0, 6.28); i = 0
    while z < H - .5:
        t = (z - base) / (H - base); bid += 1; az += 2.4 + rng.normal(0, .5); L = Lmax * (np.sin(np.pi * (.18 + .8 * t) ** .85) ** .8 * .9 + .1) * rng.uniform(.55, 1.15); e = np.radians(np.interp(t, [0, .3, 1], [12, 36, 66]) + rng.normal(0, 8)); r = float(radius(z))
        if rng.random() > .1: limb(axis(np.array(z)) + np.array([np.cos(az), np.sin(az), 0]) * r * .7, np.array([np.cos(az) * np.cos(e), np.sin(az) * np.cos(e), np.sin(e)]), L, min(.009 * L ** 1.1 + .004, r * .6), 0, bid)
        z += (H - base) / n1 * rng.uniform(.5, 1.5) * (1.25 - .5 * t)
    for i in range(7): a = i * 2.4; nm = ASP[i % 4]; Q.add(nm, axis(np.array(H - .5 + .06 * i)), np.array([np.cos(a) * .55, np.sin(a) * .55, 1.]), UP, 1., 0)
    for _ in range(int(base * 1.6) if base > 2 else 0):   # dead stubs on the clear trunk
        zz = rng.uniform(1.8, base); a = rng.uniform(0, 6.28); r = float(radius(zz)); l = rng.uniform(.04, .5) ** 1.3; P = curve(axis(np.array(zz)) + np.array([np.cos(a), np.sin(a), 0]) * r * .8, (np.cos(a), np.sin(a), rng.uniform(0, .6)), l + r * .2, 4, rng, .4, 0, 1.); V, T, N, uv = ring_tube(P, np.linspace(.012, .004, 4), 6, 1, 0, 3.); W.add(V, T, N, uv, [0, .6, 1, 0], 0, 0., 1)


ASPENS = {"AspenA": (401, dict(H=17.5, dbh=.29, base=7.0, Lmax=3.2)), "AspenB": (402, dict(H=14.5, dbh=.22, base=5.2, Lmax=2.4, lean=.045)), "AspenC": (403, dict(H=19.5, dbh=.33, base=8.5, Lmax=3.2)), "AspenD": (404, dict(H=12, dbh=.17, base=3.6, Lmax=2.1, lean=.03, n1=26)),
          "AspenSaplingA": (411, dict(H=3.4, dbh=.03, base=.7, Lmax=.85, n1=15, sweep=.12)), "AspenSaplingB": (412, dict(H=2.0, dbh=.018, base=.35, Lmax=.55, n1=11, sweep=.08))}


def build_parts(names=None):
    for n, (L, mat, f) in PARTS.items():
        if names and n not in names: continue
        m = f(); pt.save_part(m, PD + n + ".dmesh", mat if isinstance(mat, tuple) else (mat,)); print(f"part {n:10} {len(m):6} tris")


def _asp(i, keep):
    import leaves as lv, json; A = json.load(open(lv.OUT + "AspenLeaf_atlas.json")); return lv.aspen_twig(60 + i, A, keep=keep)


for i, n in enumerate(ASP):
    for suf, keep in (("", 1.), ("_Thin", .34), ("_Bare", 0.)): PARTS[n + suf] = (.42, ("AspenLeaf", "AspenTwig"), partial(_asp, i, keep))
SNOWY = ["FirA", "FirB", "FirC", "FirD", "FirE", "FirTip", "FirHang", "FirHang2", "FirSparse", "CedA", "CedB", "CedC", "CedHang", "CedSparse"]
def _snow(n): return pt.snow_pads(PARTS[n][2](), 900 + SNOWY.index(n), *((.034, .026, .85) if n[:3] == "Fir" else (.030, .020, .7)))
for n in SNOWY: PARTS[n + "_Snow"] = (PARTS[n][0], PARTS[n][1], partial(_snow, n))
for n, (L, _, _) in PARTS.items(): PLEN[n] = L


STUMPS = {"StumpA": (501, dict(H=1.75, dbh=1.0)), "StumpB": (502, dict(H=1.05, dbh=1.35, bark="BarkFir", roots=8, moss=1.5))}
FAR = {"FarFirA": (601, dict(H=30, reach=4.1, base=1.5)), "FarFirB": (602, dict(H=26, reach=3.1, base=2.5, n=66))}


def build(name):
    t0 = time.time()
    if name in STUMPS:
        import extra; seed, k = STUMPS[name]; W, Q = Wood(), Place(); extra.stump(W, np.random.default_rng(seed), **k); grow.moss_tufts(W, Q, np.random.default_rng(seed + 1), 900, .75); print(name, export(name, W, Q, {"": lambda n: n}, [k.get("bark", "WoodSilver"), "WoodRotten"], k), flush=True); return
    if name in FAR:
        import extra; seed, k = FAR[name]; print(name, extra.far_conifer(name, seed, **k)); return
    if name in ASPENS:
        seed, k = ASPENS[name]; W, Q = Wood(), Place(); aspen(W, Q, np.random.default_rng(seed), **k); r = export(name, W, Q, {"": lambda n: n, "_Thin": lambda n: n + "_Thin", "_Bare": lambda n: n + "_Bare"}, ["BarkAspen", "AspenTwig"], k); print(name, r, f"{time.time()-t0:.1f}s", flush=True); return
    seed, S = TREES[name]; rng = np.random.default_rng(seed); W, Q = Wood(), Place(); conifer(W, Q, rng, S); grow.moss_tufts(W, Q, rng, S.get("tufts", 0)); mats = [S["trunk"].get("bark", "BarkFir"), S.get("bbark", "BarkYoung")]
    r = export(name, W, Q, {"": lambda n: n}, mats, dict(H=S["H"], dbh=S["dbh"])); print(name, r, f"{time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["parts"]: build_parts(a[1:])
    elif a[:1] == ["list"]: print(*TREES, *ASPENS, *STUMPS, *FAR)
    else:
        for n in (list(TREES) + list(ASPENS) + list(STUMPS) + list(FAR) if a == ["all"] else a): build(n)
