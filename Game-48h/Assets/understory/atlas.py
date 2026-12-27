"""All scans of the understory -> one atlas. Pieces of missing scans are left out; plants.py skips what it cannot build.

    python Assets/understory/atlas.py            # writes Assets/build/understory/T_Under_*.png, atlas.json, sheet.jpg
"""
import sys

from leaflib import *

SCAN = ROOT / "References/plants/under"

FERN = dict(stops=[(.15, .075, .04), (.33, .165, .08), (.50, .285, .14), (.64, .42, .23)], spots=.5, edge=.35)
RUST = dict(stops=[(.21, .085, .035), (.43, .19, .075), (.60, .31, .13), (.73, .46, .21)], spots=.5, edge=.3)
HUCK = dict(stops=[(.30, .055, .03), (.56, .13, .05), (.74, .30, .08), (.83, .54, .16)], spots=.5, edge=.5)
MAPL = dict(stops=[(.44, .10, .03), (.74, .27, .05), (.87, .48, .08), (.91, .69, .20)], spots=.4, edge=.6)
BLUE = dict(stops=[(.22, .04, .04), (.46, .09, .06), (.60, .19, .09), (.68, .36, .17)], spots=.4, edge=.3)
WILL = dict(stops=[(.33, .25, .06), (.56, .44, .10), (.71, .59, .17), (.80, .70, .30)], spots=.5, edge=.4)
STRAW = dict(stops=[(.40, .32, .17), (.61, .52, .31), (.77, .68, .45), (.87, .80, .61)], spots=.3, edge=.1)
HERB = dict(stops=[(.27, .19, .07), (.47, .36, .12), (.63, .51, .20), (.72, .61, .32)], spots=.5, edge=.6)
BROWN = dict(stops=[(.14, .09, .05), (.29, .18, .09), (.43, .28, .15), (.55, .39, .22)], spots=.6, edge=.4)
MOSSD = dict(stops=[(.14, .15, .05), (.27, .27, .09), (.41, .38, .14), (.54, .49, .20)], spots=.3, edge=.1)


def have(f):
    ok = (SCAN / f).exists()
    if not ok:
        print("missing scan", f)
    return ok


def strip(at, name, dark, light, dry=None, rough=.6, w=40, h=512, cm=8.0, grain=(1.2, 26), knots=0, seed=0, relief=1.0):
    """Painted stem or bark: long fibres with darker flecks."""
    rng = np.random.default_rng(seed)
    n = cv2.resize(rng.random((max(2, int(h / grain[1])), max(2, int(w / grain[0])))).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    n2 = cv2.resize(rng.random((max(2, h // 60), 3)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    n3 = cv2.GaussianBlur(rng.random((h, w)).astype(np.float32), (0, 0), 1.0)
    t = np.clip(.55 * n + .35 * n2 + (n3 - .5) * 1.2 + .05, 0, 1)
    for _ in range(knots):
        y, x = rng.integers(10, h - 10), rng.integers(4, w - 4)
        yy, xx = np.mgrid[0:h, 0:w]
        t -= .5 * np.exp(-((yy - y) / rng.uniform(2, 5)) ** 2 - ((xx - x) / rng.uniform(4, 12)) ** 2)
    t = np.clip(t, 0, 1)[..., None]
    rgb = (np.array(dark, np.float32) * (1 - t) + np.array(light, np.float32) * t).astype(np.float32)
    m = np.ones((h, w), bool)
    q = at.add(name, rgb, m, h, cm, dry=dry, relief=relief, rough=rough, erode=0)
    q._strip = True
    return q


def build():
    at = Atlas()
    if have("scan_sword_pinnae.png"):
        for i, (c, m) in enumerate(split(SCAN / "scan_sword_pinnae.png")[0]):
            at.add(f"sword{i}", c, m, 960, 8.0, FERN, rough=.42, relief=1.3)
    if have("scan_lady_pinnae.png"):
        for i, (c, m) in enumerate(split(SCAN / "scan_lady_pinnae.png")[0][:5]):
            at.add(f"lady{i}", c, m, 960, 12.0, RUST, gain=(.68, .75, .58), sat=.95, rough=.58, seed=i)
    if have("scan_shrub_leaves.png"):
        R = split(SCAN / "scan_shrub_leaves.png")
        for i, (c, m) in enumerate(R[0]):
            at.add(f"huck{i}", c, m, 430, 4.0, HUCK, gain=(.94, .95, .95), sat=.90, rough=.52)
        for i, (c, m) in enumerate(R[1][:4]):
            at.add(f"maple{i}", c, m, 520, 9.5, MAPL, gain=(.94, .95, .95), sat=.92, rough=.55)
    if have("scan_blue_willow.png"):
        R = split(SCAN / "scan_blue_willow.png")
        for i, (c, m) in enumerate(R[0]):
            at.add(f"blue{i}", c, m, 400, 3.6, BLUE, rough=.45)
        for i, (c, m) in enumerate(R[1]):
            at.add(f"willow{i}", c, m, 520, 7.0, WILL, gain=(1.10, 1.08, .92) if i < 5 else (1, 1, 1), rough=.52)
    if have("scan_sorrel_clover.png"):
        R = split(SCAN / "scan_sorrel_clover.png")
        for i, (c, m) in enumerate(R[0][:4]):
            at.add(f"sorrel{i}", c, m, 400, 5.5, HERB, rough=.6)
        for i, (c, m) in enumerate(R[1]):
            at.add(f"clover{i}" if i < 3 else f"bunch{i - 3}", c, m, 400, 3.2 if i < 3 else 8.5, HERB, rough=.55)
    if have("scan_flowers.png"):
        R = split(SCAN / "scan_flowers.png")
        names = [["osorrel"] * 5, ["obunch"] * 3 + ["daisy"] * 2, ["butter"] * 5]
        for r, l in enumerate(R[:3]):
            for i, (c, m) in enumerate(l[:5]):
                n = names[r][i]
                at.add(f"{n}{i}", c, m, 210, {"osorrel": 1.9, "obunch": 3.2, "daisy": 2.4, "butter": 2.3}[n], None, rough=.55, relief=.7)
    if have("scan_herb_leaves.png"):
        R = split(SCAN / "scan_herb_leaves.png", close=3)
        for i, (c, m) in enumerate(R[0][:4]):
            at.add(f"lupleaf{i}" if i < 2 else f"yarleaf{i - 2}", c, m, 480, 9.0 if i < 2 else 11.0, HERB, rough=.55)
        names = ["plantain", "plantain", "strawb", "strawb", "violet", "violet"]
        for i, (c, m) in enumerate(R[1][:6]):
            at.add(f"{names[i]}{i % 2}", c, m, 480, [15, 15, 10, 10, 9, 9][i], HERB, rough=.52)
    if have("scan_lupine_yarrow.png"):
        S = SCAN / "scan_lupine_yarrow.png"
        F = [q for l in split(S, region=(.335, 0, .66, 1), min_area=.002) for q in l]
        for i, (c, m) in enumerate(F[:8]):
            at.add(f"lupfl{i}", c, m, 190, 1.7, None, rough=.6)
        F = [q for l in split(S, region=(.66, 0, 1, 1), close=6, min_area=.02) for q in l]
        for i, (c, m) in enumerate(F[:2]):
            at.add(f"yarhead{i}", c, m, 430, 7.5, None, rough=.7)
    if have("scan_fallen_leaves.png"):
        R = split(SCAN / "scan_fallen_leaves.png")
        names = [["agold"] * 5, ["abrown"] * 5, ["omaple", "omaple", "oval", "oval", "ored"]]
        for r, l in enumerate(R[:3]):
            for i, (c, m) in enumerate(l[:5]):
                n = names[r][i]
                at.add(f"{n}{i}", c, m, 300, {"omaple": 9, "oval": 6, "ored": 4.5}.get(n, 7.0), BROWN if r == 0 else None, rough=.62)
    if have("scan_grass_blades.png"):
        for i, (c, m) in enumerate(split(SCAN / "scan_grass_blades.png")[0][:12]):
            at.add(f"blade{i}", c, m, 960, 40.0, STRAW, rough=.5, relief=.8)
    if have("scan_grass_dry.png"):
        for i, (c, m) in enumerate(split(SCAN / "scan_grass_dry.png", close=2)[0][:8]):
            at.add(f"straw{i}", c, m, 960, 40.0, None, gain=(.98, 1.0, 1.0), sat=.72, rough=.62, relief=.8)
    if have("scan_moss_sprigs.png"):
        i = 0
        for l in split(SCAN / "scan_moss_sprigs.png", close=2):
            for c, m in l[:5]:
                at.add(f"moss{i}", c, m, 330, 3.0, MOSSD, rough=.75, erode=1)
                i += 1
    if have("scan_litter.png"):
        S = SCAN / "scan_litter.png"
        F = [q for l in split(S, region=(0, 0, .335, 1), min_area=.01) for q in l]
        for i, (c, m) in enumerate(F[:2]):
            at.add(f"cone{i}", c, m, 480, 7.5, None, rough=.75)
        F = [q for l in split(S, region=(.66, 0, 1, 1), min_area=.0002) for q in l]
        for i, (c, m) in enumerate(F[:9]):
            ys, xs = np.nonzero(m)
            a = math.degrees(math.atan2(*np.linalg.svd(np.stack([xs - xs.mean(), ys - ys.mean()]), full_matrices=False)[0][:, 0][::1]))
            c, m = upright(c, m, -a if abs(a) < 90 else 180 - a)
            at.add(f"needle{i}", c, m, 170, 2.6, None, rough=.7, erode=1)
    strip(at, "stem_fern", (.20, .20, .07), (.46, .50, .20), dict(stops=[(.14, .07, .04), (.30, .16, .08), (.46, .27, .14), (.55, .36, .2)]), seed=1)
    strip(at, "stem_brown", (.13, .07, .04), (.36, .22, .12), None, seed=2, rough=.75)
    strip(at, "stem_green", (.26, .36, .10), (.52, .62, .24), STRAW, seed=3, rough=.5)
    strip(at, "stem_red", (.24, .13, .07), (.50, .33, .17), None, seed=4, rough=.6, knots=8)
    strip(at, "bark_shrub", (.16, .13, .10), (.44, .37, .29), None, seed=5, rough=.8, knots=26, w=64, cm=14)
    strip(at, "bark_willow", (.24, .20, .12), (.54, .47, .30), None, seed=6, rough=.75, knots=14, w=64, cm=14)
    strip(at, "bark_dead", (.20, .18, .16), (.58, .54, .49), None, seed=7, rough=.85, knots=6, grain=(1.3, 80), w=128, h=960, cm=40, relief=1.8)
    strip(at, "bark_twig", (.15, .10, .075), (.38, .27, .20), None, seed=8, rough=.85, knots=30, w=48, cm=14)
    strip(at, "berry", (.13, .17, .30), (.36, .43, .62), None, seed=9, rough=.55, grain=(9, 9), w=64, h=64, cm=1)
    strip(at, "berry_red", (.45, .05, .03), (.78, .16, .08), None, seed=10, rough=.3, grain=(9, 9), w=64, h=64, cm=1)
    strip(at, "crozier", (.33, .42, .13), (.66, .74, .33), None, seed=11, rough=.5, w=48, cm=10)
    strip(at, "hair", (.55, .52, .30), (.86, .84, .62), None, seed=12, rough=.6, w=16, h=64, cm=1)
    strip(at, "scale", (.22, .11, .05), (.50, .30, .15), None, seed=13, rough=.7, w=24, h=64, cm=1)
    strip(at, "seed", (.52, .38, .20), (.88, .77, .54), None, seed=14, rough=.65, w=32, h=128, grain=(1.5, 14), cm=1.2)
    strip(at, "seed_green", (.40, .42, .20), (.72, .70, .42), dict(stops=[(.44, .32, .17), (.62, .48, .28), (.78, .65, .42), (.88, .79, .58)]), seed=15, rough=.6, w=32, h=128, grain=(1.5, 14), cm=1.2)
    strip(at, "seed_brown", (.18, .10, .05), (.42, .27, .15), None, seed=16, rough=.75, w=32, h=128, grain=(2, 9), cm=1.2)
    strip(at, "petal_white", (.74, .74, .66), (.95, .95, .90), None, seed=17, rough=.6, w=32, h=64, cm=1)
    strip(at, "bark_crumb", (.17, .10, .07), (.42, .29, .21), None, seed=18, rough=.9, w=96, h=96, grain=(2, 20), cm=5)
    at.write(BUILD)
    return at


if __name__ == "__main__":
    at = build()
    c = cv2.imread(str(BUILD / "T_Under_C.png"))
    d = cv2.imread(str(BUILD / "T_Under_D.png"))
    n = cv2.imread(str(BUILD / "T_Under_N.png"))
    s = np.concatenate([cv2.resize(q, (1000, 1000), interpolation=cv2.INTER_AREA) for q in (c, d, n)], 1)
    cv2.imwrite(str(BUILD / "sheet.jpg"), s)
