"""Plant the reserve. Deterministic 2 m masks, explicit clearings, one shared field for rendering and animal senses.

Run from Game-48h after the terrain generator. Author's views and references are in REFERENCE_MAP.md.
The player, navigation, rifle and wildlife all use WorldData/trunks.f32. The 7-float visual records are
x y z (cm), yaw (deg), scale, species index in grove.json, tilt in the local slope direction (0..1).
"""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
W = ROOT / "DinoHunter/Content/WorldData"
INFO = json.loads((W / "world.json").read_text())
N, M = INFO["height_res"], INFO["mask_res"]
HALF = (N - 1) * 0.5
H = np.memmap(W / "height.r16", mode="r", dtype="<u2", shape=(N, N))
RNG = np.random.default_rng(7060151)
CAT, RECORDS, TRUNKS = [], [], []
names = {}


def field(k, typ=np.uint8):
    return np.memmap(W / k, mode="r", dtype=typ, shape=(M, M))


C, A, F, T, S, U, WA = (field("canopy.r8"), field("habitat_AspenSlope.r8"), field("habitat_OldForest.r8"),
                         field("trail.r8"), field("surface.r8"), field("under.r8"), field("water.r16", "<u2"))


# Metres to the middle of the nearest trail (0.65 = edge of the tread) on the 1 m grid, Assets/ground/paths.py.
TREAD = np.memmap(W / "trail_dist.r8", mode="r", dtype=np.uint8, shape=(N, N))
# The old forest has its own planting: old_forest(). Everything within 24 m of the habitat belongs to it.
OLD = ndi.uniform_filter(ndi.maximum_filter(np.asarray(F), 13).astype(np.float32) / 255, 5)
BEDS, OPEN = [], []


def cell(x, y):
    return np.rint((y+HALF)*.5).astype(int).clip(0, M-1), np.rint((x+HALF)*.5).astype(int).clip(0, M-1)


def tread(x, y):
    return TREAD[np.rint(y+HALF).astype(int).clip(0, N-1), np.rint(x+HALF).astype(int).clip(0, N-1)] * (8/255)


def zone(x, y):
    """Closed conifer forest around the OldForest habitat."""
    j, i = cell(x, y)
    return (OLD[j, i] > .22) & (A[j, i] < 90)


def heights(x, y):
    i, j = np.floor(x + HALF).astype(int).clip(0, N-2), np.floor(y + HALF).astype(int).clip(0, N-2)
    u, v = x + HALF - i, y + HALF - j
    a, b, c, d = (f.astype(float) for f in (H[j, i], H[j, i+1], H[j+1, i], H[j+1, i+1]))
    return (a + np.where(u > v, (b-a)*u+(d-b)*v, (d-c)*u+(c-a)*v)) * INFO["height_scale_cm"] + INFO["height_offset_cm"]


def register(n, radius, high, crown, kind, fl="Trees", snow=True, occ=True, distance=0, length=0):
    name = "/Game/Foliage/" + fl + "/" + n
    names[n] = len(CAT)
    CAT.append(dict(name=name, radius=radius, high=high, crown=crown, kind=kind, length=length, distance=distance,
                    occ=name.replace("SK_", "SM_") + "_occ" if occ else "",
                    snow=name + ("_snow" if fl == "Trees" else "_Snow") if snow else ""))


def catalog(aspen):
    for n, r, h, k, d in (("a", .72, 39, 5.6, 0), ("b", .80, 42, 5.2, 0), ("c", .51, 34, 4.4, 0),
                           ("m", .21, 18, 2.9, 0), ("y2", .055, 6, 1.35, 430), ("y1", .025, 2.5, .62, 200)):
        register("SK_fir_"+n, r, h, k, 0, distance=d, occ=h > 6)
    if aspen:
        for n, r, h, k in (("a", .195, 21, 3.5), ("b", .147, 16, 2.85), ("y", .060, 7.5, 1.55)):
            register("SK_aspen_"+n, r, h, k, 1, snow=False, occ=h > 10)
    register("SM_DeadTree_01", .38, 17, .9, 2, "Wood", False, False, 650)
    for i, (r, h) in enumerate(((1.7,1.9),(1.2,1.35),(.85,.95),(.7,.7),(.50,.55),(.33,.35))):
        register("SM_Boulder_%02d"%(i+1), r*.86, h*.9, r, 3, "Rocks", True, False, 120 + 220*r)
    register("SM_Outcrop_02", 1.65, 1.9, 2., 3, "Rocks", True, False, 640)
    for n, r, h, l in (("Stump_01",.53,1.1,0), ("Stump_02",.34,.62,0), ("Log_02",.32,.62,5.5),
                        ("Log_03",.25,.5,3.2), ("Snag_01",.33,.75,6.5), ("Snag_03",.22,.54,3.5), ("RootPlate_01",.85,2.,0)):
        register("SM_"+n, r, h, max(r, l*.5), 4, "Wood", True, False, 230 if l else 190, l)
    for n, r, h, l in (("Log_01",.38,.8,8.6), ("Log_04",.50,1.05,14.6)):
        register("SM_"+n, r, h, l*.5, 4, "Wood", True, False, 280, l)
    for n, r, h, k, d in (("a",.98,41,5.2,0), ("b",.78,44,4.7,0), ("c",1.18,35,5.4,0), ("m",.24,17,2.5,0), ("y",.045,4.6,1.15,330), ("s",.02,1.8,.55,130)):
        register("SK_cedar_"+n, r, h, k, 0, distance=d, occ=h > 6)
    register("SM_Snag_02", .24, .8, 2.5, 4, "Wood", True, False, 300, 5.)
    register("SM_Drift_01", .18, .42, 3.2, 4, "Wood", True, False, 300, 6.4)
    register("SM_Drift_02", .14, .34, 2.15, 4, "Wood", True, False, 260, 4.3)
    for i, r, h, sn in ((1, .55, .47, True), (2, .38, .29, True), (3, .22, .20, False)):
        register(f"SM_RiverStone_0{i}", r, h, r, 3, "Rocks", sn, False, 130 + 200*r)


def add(select, x, y, yaw, scale, tilt=0):
    x, y, yaw, scale, tilt, select = np.broadcast_arrays(*(np.atleast_1d(f) for f in (x, y, yaw, scale, tilt, select)))
    if not len(x):
        return
    z = heights(x,y)
    for k in np.unique(select):
        q = select == k
        c = CAT[int(k)]
        xx, yy, a, sz, ht, al = x[q], y[q], yaw[q], scale[q], z[q], tilt[q]
        slope = np.hypot(heights(xx+.8, yy)-heights(xx-.8, yy), heights(xx, yy+.8)-heights(xx, yy-.8))/160.
        sink = np.minimum(.35, slope*.32) * c["radius"]*sz*100 if c["kind"] >= 3 else np.minimum(12., slope*7)
        if c["kind"] == 0 and c["radius"] > .4:      # roots spread over two metres: on a slope the foot goes deeper
            sink = np.minimum(48., slope*105*sz)
        rec = np.column_stack((xx*100, yy*100, ht-sink, a, sz, select[q], al)).astype("<f4")
        RECORDS.append(rec)
        if c["radius"] < .04:
            continue
        length = c["length"]
        slices = max(1, int(length/(c["radius"]*1.6)))
        for shift in ((np.arange(slices)+.5)/slices-.5)*length:
            tx, ty = xx+np.cos(np.radians(a))*shift*sz, yy+np.sin(np.radians(a))*shift*sz
            tz = heights(tx,ty)
            TRUNKS.append(np.column_stack((tx*100, ty*100, tz, 100*c["radius"]*sz, c["high"]*sz*100-sink,
                                          c["crown"]*sz*100 if not length else c["radius"]*sz*100, np.full(len(sz), c["kind"]))).astype("<f4"))


def protected(x,y):
    # Allow approaches from all directions. Leave a line of sight ahead of the fixed cinematography cameras.
    clear = ((x-440)**2 + (y+90)**2 < 11.5**2) | ((x-474)**2 + (y+14)**2 < 12.5**2)
    fx, fy = np.array(INFO["places"]["Camp"]) * .01
    clear |= ((x-fx)/6.7)**2 + ((y-fy+.65)/6.6)**2 < 1
    for view in INFO["views"]:
        px, py = np.array(view["pos"][:2])*.01
        theta = np.radians(view["rot"][1])
        a = (x-px)*np.cos(theta)+(y-py)*np.sin(theta)
        b = (y-py)*np.cos(theta)-(x-px)*np.sin(theta)
        clear |= (a > -2.35) & (a < 18) & (np.abs(b) < 1.9 + np.clip(a*.16,0,1.8))
    return clear


def generate(aspen):
    global HERO, HIGH, RIV
    RIV = field("habitat_River.r8")
    HERO = cKDTree(np.concatenate(RECORDS)[:, :2]/100)
    HIGH = np.array([c["high"] for c in CAT])
    # Jittered cells plus coherent patches at two spatial frequencies. Trees never grow in the trail or water.
    for trees, step in ((True,5.75), (False,7.35)):
        ids = np.arange(-HALF+step, HALF-step,step)
        for start in range(0,len(ids),86):
            x0,y0 = np.meshgrid(ids,ids[start:start+86])
            x,y = x0.ravel(),y0.ravel()
            x += RNG.uniform(-.42,.42,len(x))*step
            y += RNG.uniform(-.42,.42,len(y))*step
            i,j = np.rint((x+HALF)*.5).astype(int),np.rint((y+HALF)*.5).astype(int)
            canopy,old,asp,trail,under = (e[j,i]/255. for e in (C,F,A,T,U))
            z = heights(x,y)
            slope = np.hypot(heights(x+1,y)-heights(x-1,y),heights(x,y+1)-heights(x,y-1))/200
            dry = z-(WA[j,i]*INFO["height_scale_cm"]+INFO["height_offset_cm"])
            cluster = np.sin(.043*x+.8*np.sin(.101*y)) * np.sin(.048*y+.013*x) + .4*np.cos(.192*x-.092*y)
            n = len(x)
            yaw = RNG.uniform(-180,180,n)
            sz = RNG.uniform(.795,1.14,n)
            pick = RNG.random(n)
            keep = (trail < .12) & ~protected(x,y) & ~zone(x,y) & ~staged(x,y)
            keep &= HERO.query(np.stack((x, y), 1))[0] > (2.2 if trees else 1.1)
            if trees:
                keep &= (dry>25) & (slope<1.02) & (canopy>.026)
                keep &= RNG.random(n) < np.clip((canopy**1.05)*(.95+.22*cluster)+.04*under,0,.98)
                mature = .33+old*.49+.2*canopy-.16*asp
                k = np.where(pick<mature,RNG.choice([0,1,2],n,p=[.4,.28,.32]),np.where(pick<.87,3,np.where(pick<.96,4,5)))
                if aspen:
                    # Groves with dark conifers between them (References/world/valley_overview.png).
                    stand = np.clip(.5+1.5*waves(x,y,120,41)+.6*waves(x,y,42,42),0,1)
                    broad = RNG.random(n) < np.clip((asp-.10)*1.25*stand + .05 + .5*np.clip(waves(x,y,75,44)-.45,0,1) - .32*old,0,.95)
                    k[broad] = np.where(pick[broad]<.48,6,np.where(pick[broad]<.86,7,8))
                k[(RNG.random(n)<.018+.016*old) & (k!=5)] = names["SM_DeadTree_01"]
                # Uneven canopy: stands of different age, single old trees above them, clearings on the slopes.
                sz *= np.clip(.80+canopy*.20+.26*waves(x,y,55,45),.5,1.12)
                grown = (RNG.random(n) < .045) & (k < 3)
                sz[grown] = RNG.uniform(1.08,1.3,grown.sum())
                keep &= RNG.random(n) > .92*np.clip((waves(x,y,95,43)-.52)*4,0,1)*(old < .3)
                tilt = np.zeros(n)
                keep &= ~hides(x,y,z+HIGH[k]*sz*100)
            else:
                edge = ((S[j,i]==3)|(S[j,i]==6)|((dry<70)&(dry>-30)))
                keep &= (dry>-55)&(slope<1.5)
                keep &= RNG.random(n)<np.clip(.109+.089*cluster+.1*old+.58*slope+.29*edge,.023,.82)
                k = names["SM_Boulder_01"]+RNG.choice(6,n,p=[.055,.10,.18,.21,.23,.225])
                # Washed stones without moss lie in the bed and on the bars of the river.
                washed = ((S[j,i]==3) | (dry<25)) & (RIV[j,i]>40)
                big = washed & np.isin(k, [names["SM_Boulder_01"], names["SM_Boulder_02"], names["SM_Boulder_03"]])
                k[big] = names["SM_RiverStone_01"]; sz[big] *= 1.35
                for a, b in (("SM_Boulder_04", "SM_RiverStone_01"), ("SM_Boulder_05", "SM_RiverStone_02"), ("SM_Boulder_06", "SM_RiverStone_03")):
                    k[washed & (k==names[a])] = names[b]
                cliff = (slope>.32)&(pick<.51)
                k[cliff] = names["SM_Outcrop_02"]
                yaw[cliff] = np.degrees(np.arctan2(heights(x,y-1)-heights(x,y+1),heights(x-1,y)-heights(x+1,y)))[cliff]
                tilt = np.where(cliff,0.,.54)
                wood = (slope<.22)&(dry>4)&(canopy>.35)&(pick<.36)
                k[wood] = names["SM_Stump_01"]+RNG.choice([0,1,2,3,6],wood.sum(),p=[.2,.3,.2,.24,.06])
                flotsam = edge&(pick<.085)&(slope<.125)&(dry>-22)
                k[flotsam] = names["SM_Snag_01"]+RNG.integers(0,2,flotsam.sum())
                tilt[wood|flotsam]=.93
                # The glacial lake floor is a continuous gravel shelf. Isolated
                # erratics gather in clusters, leaving open stretches for reflections.
                shallows = (x>455)&(dry<-8)&(WA[j,i]>0)
                band = np.sin(x*.115+y*.084)+.56*np.sin(y*.137-x*.065)
                keep &= ~shallows | ((band>.96)&(pick>.42))
            add(k[keep],x[keep],y[keep],yaw[keep],sz[keep],tilt[keep])


# ---------------------------------------------------------------- the old forest
def view(name):
    v = next(v for v in INFO["views"] if v["name"] == name)
    t = np.radians(v["rot"][1])
    return np.array(v["pos"][:2])*.01, np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)]), v["rot"][1]


# name, metres ahead of the camera, metres to the right, yaw against the view, scale, (tilt)
HEROES = {
    # Style/02.png: old cedar left of the trail, a second one at its bend, boulder and broken log on the right
    "Style02": (("SK_cedar_a", 7.3, -3.75, 30, 1.0), ("SK_cedar_b", 16.6, -.75, 62, 1.0), ("SK_fir_b", 17.5, 8.9, 75, 1.0), ("SK_fir_a", 24.5, 1.6, 140, .96), ("SK_cedar_c", 31, 13.2, 15, .92),
                ("SK_cedar_m", 13.4, -6.1, 0, .9), ("SK_fir_y2", 12.6, 5.3, 40, .8), ("SK_cedar_y", 21.8, 7.2, 10, 1.0), ("SK_cedar_s", 9.1, -4.9, 0, 1.0),
                ("SM_Boulder_02", 7.3, 3.35, 30, .88, .5), ("SM_Boulder_05", 9.1, 2.35, 100, .8, .5), ("SM_Boulder_04", 12.4, -1.3, 10, .8, .5), ("SM_Log_03", 3.55, 2.0, 118, 1.0, .9), ("SM_Log_01", 21.6, 6.2, 82, .8, .9)),
    # References/world/oldforest_day.png: the trail fords a stream; giant tree left, two more behind, log front right
    "OldForest": (("SK_cedar_c", 7.0, -4.75, 40, 1.0), ("SK_cedar_a", 15.2, 2.95, 95, .96), ("SK_fir_b", 23.4, -3.4, 10, 1.05), ("SK_aspen_b", 17.4, 5.6, 0, 1.0), ("SK_aspen_b", 16.8, 6.5, 130, .92),
                  ("SK_fir_m", 17.9, -4.7, 60, .95), ("SK_cedar_m", 20.5, 8.6, 60, .9), ("SK_cedar_y", 13.5, -3.6, 60, .9), ("SK_fir_y2", 19.0, 3.7, 10, .7),
                  ("SM_Boulder_02", 6.35, 3.55, 200, .92, .5), ("SM_Boulder_03", 12.1, 2.3, 70, 1.0, .5), ("SM_Boulder_05", 10.6, 3.6, 20, .9, .5), ("SM_Boulder_06", 9.0, 1.75, 60, .95, .5),
                  ("SM_Boulder_06", 9.6, 2.85, 170, .8, .5), ("SM_Boulder_06", 8.2, 4.9, 0, 1.0, .5), ("SM_Boulder_06", 8.6, -1.9, 10, .8, .5), ("SM_Boulder_05", 9.5, -3.0, 50, .8, .5),
                  ("SM_Log_02", 3.75, 2.35, 132, .95, .9), ("SM_Log_01", 14.2, 8.4, 74, 1.0, .9), ("SM_Snag_01", 16.4, 10.4, 60, 1.1, .8)),
    # Style/05.png: two old trunks frame the tyrannosaur, the stream shines behind it
    "Style05": (("SK_cedar_c", 6.6, -4.25, 8, 1.0), ("SK_cedar_a", 8.8, 3.95, 105, 1.0), ("SK_fir_a", 20.5, -4.6, 50, 1.0), ("SK_cedar_b", 27.5, .4, 0, .95), ("SK_fir_b", 24.0, 8.8, 90, 1.0),
                ("SK_cedar_m", 17.5, -8.0, 30, 1.0), ("SM_Boulder_04", 15.6, 2.3, 60, .9, .5), ("SM_Boulder_05", 19.3, 1.6, 0, .9, .5), ("SM_Log_01", 23.0, -3.0, 65, .9, .9), ("SM_Boulder_05", 13.7, 5.6, 130, 1., .5)),
    # Style/06.png: a mossy log behind the stream, wet leaves close to the eye
    "Style06": (("SM_Log_01", 6.35, 1.35, 84, 1.06, .85), ("SM_Snag_03", 7.3, 4.9, 60, .9, .8), ("SK_cedar_b", 17.5, 4.2, 0, 1.05), ("SK_cedar_a", 22.0, -1.6, 90, .95), ("SK_fir_b", 15.6, -4.9, 30, 1.0), ("SK_fir_a", 28.0, 7.4, 40, 1.0),
                ("SK_cedar_y", 12.6, 7.6, 0, 1.0), ("SK_cedar_m", 19.6, 9.6, 0, 1.0), ("SM_Boulder_05", 4.55, 2.75, 40, .85, .5), ("SM_Boulder_06", 3.95, 1.45, 100, .9, .5), ("SM_Boulder_06", 4.7, 3.9, 0, 1.0, .5),
                ("SM_Boulder_04", 5.2, -2.7, 0, .8, .5), ("SM_Boulder_06", 4.3, -.9, 0, .8, .5)),
}
# ---------------------------------------------------------------- the open country
HEROES.update({
    # Style/01.png, 04.png, References/world/lake_*.png: old fir with a mossy foot left, two boulders, a dead tree at the water, birch-like aspens right
    "Style01": (("SK_fir_a", 6.3, -3.86, 33, .94), ("SK_fir_c", 9.6, 3.80, 172, .92), ("SK_fir_m", 13.6, 5.9, -77, .80), ("SK_fir_m", 12.5, -10.7, 32, .98), ("SK_fir_b", 3.1, -7.4, -38, 1.02), ("SK_fir_y1", 13.3, 3.1, 88, .95),
                ("SK_aspen_a", 7.6, 4.15, 35, .86), ("SK_aspen_b", 8.3, 4.85, -84, .98), ("SK_aspen_b", 6.6, 4.15, 120, .9), ("SK_aspen_a", 10.9, 6.3, 80, .9), ("SK_aspen_y", 5.3, 3.55, 22, .62), ("SK_aspen_y", 9.4, -4.6, 6, .78),
                ("SM_Boulder_04", 4.75, -1.42, 8, .86, .5), ("SM_Boulder_05", 6.35, -1.12, 54, 1.0, .5), ("SM_Boulder_06", 5.6, .55, 94, .8, .5), ("SM_Boulder_06", 7.4, -.35, 20, .9, .5), ("SM_Boulder_05", 8.9, -3.0, -131, .8, .5),
                ("SM_Boulder_03", 18.4, -2.75, -57, .92, .5), ("SM_Boulder_05", 20.2, -1.25, 81, .95, .5), ("SM_Boulder_06", 16.0, -4.1, 104, .9, .5), ("SM_Boulder_06", 13.6, -2.9, 10, .8, .5), ("SM_Boulder_05", 25.5, 2.6, 30, .9, .5),
                ("SM_Snag_03", 10.6, 1.75, 208, 1.12, .3), ("SM_Snag_01", 12.6, 3.7, 236, .62, .4)),
    # References/world/meadow_summer.png
    "Meadow": (("SK_fir_c", 13.6, -8.25, 20, .98), ("SK_fir_m", 15.6, -8.9, 80, 1.12), ("SK_fir_m", 38.5, 11.4, 0, .56), ("SK_fir_y2", 30.5, -17.5, 0, .8), ("SK_fir_y2", 52, 4.0, 30, .8), ("SK_fir_y2", 61, -14, 30, 1.0),
               ("SK_aspen_a", 17.4, 8.1, 35, .92), ("SK_aspen_b", 18.6, 9.2, -84, 1.02), ("SK_aspen_a", 16.6, 9.0, 100, .84), ("SK_aspen_b", 21.0, 10.0, 60, .95), ("SK_aspen_a", 20.0, 11.6, 160, 1.0), ("SK_aspen_b", 24.0, 13.0, 10, 1.05), ("SK_aspen_y", 15.4, 8.0, 0, .9), ("SK_aspen_y", 22.0, 8.6, 70, .8),
               ("SM_Drift_01", 8.0, -3.55, 139, 1.3, .85), ("SM_Boulder_03", 4.35, -2.1, 25, .82, .5), ("SM_Boulder_03", 10.6, 4.1, 100, .92, .5), ("SM_Boulder_05", 12.6, -2.5, 40, 1.1, .5), ("SM_Boulder_04", 25, -4.8, 70, .95, .5), ("SM_Boulder_05", 33, 7.0, 0, 1.1, .5),
               ("SM_Boulder_06", 11.7, 5.3, 10, 1.1, .5), ("SM_Boulder_04", 46, -11, 10, 1.1, .5)),
    # References/world/river_summer.png
    "River": (("SK_fir_c", 11.6, -8.1, 20, 1.0), ("SK_fir_m", 14.6, -8.6, 80, 1.1), ("SK_fir_m", 9.6, -8.3, 10, .72), ("SK_fir_y2", 17.5, -9.8, 30, .8),
              ("SM_Snag_01", 10.2, -4.35, 128, .80, .7), ("SM_Drift_02", 4.7, -1.2, 144, .98, .85), ("SM_Boulder_03", 7.0, -4.7, 25, .95, .5), ("SM_RiverStone_01", 3.45, -2.05, 100, .82, .5), ("SM_Boulder_05", 5.0, -2.4, 40, .9, .5), ("SM_RiverStone_02", 3.0, -1.1, 40, .8, .5),
              ("SM_RiverStone_03", 6.2, .4, 10, 1.1, .5), ("SM_RiverStone_02", 9.0, -1.9, 70, .95, .5), ("SM_RiverStone_03", 7.6, -.9, 200, 1.1, .5), ("SM_RiverStone_03", 5.2, 1.7, 100, .9, .5), ("SM_RiverStone_01", 13.5, -1.2, 150, .8, .5), ("SM_RiverStone_02", 11.2, .7, 30, .9, .5), ("SM_RiverStone_02", 7.9, 2.2, 30, .8, .5), ("SM_RiverStone_01", 17.5, 1.4, 60, .85, .5)),
    # Style/03.png: mossy boulder and dead log lower left
    "Style03": (("SK_fir_c", 12.5, -10.9, 20, 1.0), ("SK_fir_m", 14.2, -11.6, 80, 1.1), ("SK_fir_m", 24, -20.5, 0, .9), ("SM_Boulder_03", 2.95, -2.3, 65, .76, .5), ("SM_Drift_01", 5.7, -3.5, 126, 1.1, .85), ("SM_Boulder_05", 4.6, -.95, 100, .75, .5)),
    # References/world/aspen_summer.png, aspen_autumn.png: open grove on a slope that rises to the right
    "AspenSlope": (("SK_aspen_a", 5.0, -3.05, 35, 1.0), ("SK_aspen_a", 6.4, 3.05, 200, 1.06), ("SK_aspen_b", 14.0, .55, 0, 1.0), ("SK_aspen_a", 15.2, 1.25, 60, .9), ("SK_aspen_b", 16.0, .15, 120, 1.05), ("SK_aspen_a", 14.8, 2.15, 10, .84), ("SK_aspen_b", 18.5, 3.3, 60, 1.0),
                   ("SK_aspen_y", 7.6, -5.4, 0, .85), ("SK_aspen_b", 9.8, 6.2, 60, 1.0), ("SK_aspen_y", 25, -10.5, 60, .9), ("SK_fir_y2", 26, -8.4, 0, .9),
                   ("SK_fir_m", 33, -14.0, 0, .74), ("SK_fir_m", 38, -14.0, 50, .85), ("SK_fir_m", 45, -14.6, 50, .78),
                   ("SM_Boulder_03", 4.7, 1.15, 25, .84, .5), ("SM_Drift_01", 6.9, 2.3, 54, 1.4, .8), ("SM_Boulder_04", 12.2, -2.7, 40, .9, .5), ("SM_Boulder_04", 15.5, 4.0, 90, .95, .5), ("SM_Boulder_05", 19.5, 4.9, 90, 1.1, .5), ("SM_Boulder_05", 9.8, 3.4, 10, .8, .5)),
    # References/world/camp_day.png; the furniture stands in DinoCamp.cpp
    "Camp": (("SK_fir_a", 11.9, -7.35, 22, .81), ("SK_fir_c", 6.2, -4.55, -93, .86), ("SK_fir_m", 14.2, -8.2, -13, .9), ("SK_fir_y2", 15.0, -6.5, 72, .69), ("SK_fir_m", 15.6, 7.3, 0, 1.08), ("SK_fir_c", 6.2, 8.6, 42, .93),
             ("SK_aspen_a", 10.4, 5.0, 21, .90), ("SK_aspen_b", 11.2, 5.75, -135, 1.0), ("SK_aspen_b", 9.4, 5.15, 60, .95), ("SK_aspen_a", 13.4, 7.4, 100, .9), ("SK_aspen_y", 8.6, 5.7, -37, .8),
             ("SM_Boulder_05", 3.05, -1.16, 40, .70, .5), ("SM_Boulder_06", 8.7, 1.9, 100, .9, .5), ("SM_Boulder_05", 10.9, .75, -14, .7, .5), ("SM_Boulder_06", 10.0, -.7, 60, .9, .5), ("SM_Boulder_04", 12.6, -2.4, 0, .7, .5), ("SM_Snag_03", 12.4, 2.7, 215, 1.0, .4)),
})
# mesh, metres ahead, metres to the right, radius m, count, size
F_E, F_A, F_B, F_C, LADY = "SM_SwordFern_E", "SM_SwordFern_A", "SM_SwordFern_B", "SM_SwordFern_C", "SM_LadyFern_A"
GROUPS = {
    "Style02": ((F_E, 4.0, -2.05, .1, 1, 1.05), (F_A, 3.35, -1.85, .15, 1, 1.0), (F_A, 5.0, -3.2, .4, 2, 1.1), (F_B, 5.2, -1.45, .2, 1, .9), (F_C, 8.8, -1.6, .5, 3, 1.0), (LADY, 9.6, -2.2, .6, 3, 1.0),
                ("SM_Crozier_C", 2.95, -1.33, .10, 2, .95), ("SM_Crozier_C", 3.5, -1.15, .1, 1, .8), ("SM_Crozier_A", 2.9, -1.05, .2, 3, 1.3), ("SM_Sorrel_A", 2.75, -.98, .32, 9, 1.35), ("SM_Sorrel_A", 4.7, -1.0, .35, 7, 1.2),
                ("SM_Moss_A", 2.55, -1.52, .25, 7, 1.5), ("SM_Moss_B", 2.75, -1.25, .5, 12, 1.4), ("SM_BrownLeaves_A", 2.75, -.7, .5, 3, 1.0), ("SM_GrassTuft_B", 5.6, -.95, .5, 9, .9), ("SM_GrassTuft_B", 8.2, -.95, 1.0, 14, 1.0),
                ("SM_GrassTuft_B", 6.2, 1.55, .5, 9, 1.0), ("SM_GrassTuft_A", 3.0, 1.0, .3, 6, .9), ("SM_Sorrel_A", 4.7, 2.2, .5, 9, 1.4), (F_A, 9.6, 3.6, .4, 2, 1.0), (F_B, 11.0, 3.0, .6, 3, 1.0), ("SM_Huckleberry_B", 6.0, 3.9, .3, 1, .8),
                ("SM_VineMaple_B", 11.8, -3.1, .1, 1, .95), ("SM_VineMaple_C", 15.2, -4.0, .3, 1, 1.0), ("SM_VineMaple_C", 19.5, -1.6, .3, 1, 1.0), ("SM_VineMaple_B", 15.0, 6.2, .3, 1, .9), ("SM_Huckleberry_C", 11.5, 5.2, .3, 1, .8),
                ("SM_Huckleberry_C", 21.0, .4, .6, 2, .9), ("SM_Huckleberry_A", 10.6, -1.5, .7, 4, 1.0), ("SM_Blueberry_A", 13.0, .1, .7, 4, 1.0), ("SM_Bunchberry_A", 6.6, -.95, .4, 6, 1.1), (F_B, 14.2, .2, .7, 4, 1.0),
                ("SM_DeadBranch_B", 4.9, .35, .1, 1, .8), ("SM_DeadBranch_C", 3.6, .7, .5, 3, 1.0), ("SM_Cobble_06", 3.7, .75, .7, 3, .55), ("SM_Litter_A", 3.6, .2, 1.3, 9, 1.0), ("SM_Roots_01", 5.4, .1, .1, 1, .9), ("SM_Roots_03", 8.3, .2, .1, 1, 1.0)),
    "OldForest": ((F_E, 3.9, -2.35, .1, 1, 1.05), (F_A, 3.1, -1.95, .15, 1, 1.0), (F_B, 4.4, -1.5, .15, 1, .95), (F_A, 3.8, -3.6, .4, 2, 1.1), ("SM_Crozier_C", 2.75, -1.42, .1, 2, 1.0), ("SM_Crozier_A", 2.8, -1.2, .2, 3, 1.3),
                  ("SM_Blueberry_A", 2.55, -1.55, .12, 1, .75), ("SM_Blueberry_B", 2.45, -1.0, .1, 1, .55), ("SM_Sorrel_A", 2.75, -.95, .3, 8, 1.3), ("SM_Sorrel_A", 4.3, -1.05, .35, 7, 1.1), ("SM_GrassTuft_B", 4.0, -.8, .25, 5, 1.0),
                  ("SM_GrassTuft_B", 4.9, 1.15, .25, 6, 1.35), ("SM_GrassTuft_B", 7.2, 1.7, .5, 8, 1.2), ("SM_GrassTuft_B", 10.6, 1.35, .6, 10, 1.2), ("SM_Sedge_A", 9.2, 4.6, .8, 4, .9), ("SM_Sedge_B", 7.2, 5.0, .6, 3, .9),
                  (F_A, 13.0, 3.4, .4, 2, 1.0), (F_B, 12.0, 1.6, .5, 2, .9), (LADY, 11.4, 4.6, .8, 4, 1.0), ("SM_Huckleberry_C", 6.3, 5.7, .2, 1, .95), ("SM_Huckleberry_C", 13.6, 5.2, .5, 1, .8), ("SM_Huckleberry_B", 11.0, -1.9, .5, 3, 1.0),
                  ("SM_Huckleberry_B", 12.8, 3.9, .7, 3, 1.0), ("SM_VineMaple_B", 11.8, -4.4, .1, 1, 1.0), ("SM_VineMaple_C", 13.7, 5.0, .2, 1, .95), ("SM_VineMaple_B", 19.8, 1.6, .2, 1, .8), ("SM_VineMaple_C", 5.2, 6.6, .2, 1, 1.0),
                  ("SM_VineMaple_C", 17.6, -2.6, .3, 1, .9), ("SM_Blueberry_A", 12.6, -1.4, .7, 5, 1.0), ("SM_Moss_A", 12.0, 2.3, .5, 5, 1.2), ("SM_Moss_C", 5.2, -1.5, .5, 5, 1.1), (F_B, 4.6, 3.4, .3, 2, .8), ("SM_Bunchberry_A", 4.7, 2.7, .5, 7, 1.0),
                  ("SM_DeadBranch_A", 3.0, 1.25, .05, 1, .7), ("SM_Litter_A", 3.6, .1, 1.3, 9, 1.0), ("SM_BrownLeaves_A", 2.9, -.2, .8, 4, 1.0), ("SM_Cobble_06", 8.6, .4, 2.0, 26, 1.0), ("SM_Cobble_06", 3.4, .7, .7, 3, .6), ("SM_Roots_02", 5.6, -.9, .1, 1, .9)),
    "Style05": ((F_E, 4.3, 2.35, .15, 1, 1.0), (F_A, 3.7, 1.9, .2, 2, 1.0), (LADY, 3.5, 2.7, .3, 3, 1.05), (F_E, 5.3, 3.3, .3, 1, 1.0), (F_E, 4.0, -2.6, .15, 1, 1.0), (F_A, 3.4, -1.9, .2, 2, .95), (F_B, 5.3, -2.2, .4, 3, 1.0),
                ("SM_Moss_A", 4.6, 0, 1.6, 10, 1.2), ("SM_Sorrel_A", 4.2, -.6, .9, 14, 1.1), ("SM_Bunchberry_A", 4.5, .8, .8, 9, 1.0), ("SM_Huckleberry_B", 10.0, -4.0, .8, 3, 1.0), ("SM_Huckleberry_B", 10.8, 5.0, .4, 1, 1.0),
                ("SM_VineMaple_C", 13.4, -5.6, .3, 1, 1.0), ("SM_VineMaple_B", 22.0, -7.4, .3, 1, 1.0), (LADY, 14.5, 2.9, 1.0, 5, 1.0), ("SM_Litter_B", 6.0, 0, 2.5, 12, 1.0), (F_B, 17.0, -1.9, .9, 4, 1.0)),
    "Style06": (("SM_Blueberry_A", 2.35, -1.25, .1, 1, 1.2), ("SM_Blueberry_A", 2.9, -1.75, .2, 2, 1.25), ("SM_Blueberry_B", 2.8, -.75, .15, 1, 1.1), ("SM_VineMaple_C", 2.9, -3.15, .05, 1, .95), (F_E, 7.7, -2.0, .2, 1, 1.0), (F_A, 7.3, -3.2, .5, 3, 1.1),
                (LADY, 8.6, -1.0, .5, 3, 1.1), ("SM_Huckleberry_B", 5.0, -3.6, .3, 2, 1.0), ("SM_Huckleberry_C", 8.0, -5.4, .4, 1, 1.0), ("SM_GrassTuft_B", 10.6, 2.0, 2.4, 60, 1.6), ("SM_GrassTuft_A", 9.2, 3.0, 2.0, 40, 1.6),
                ("SM_Moss_A", 7.7, 1.2, .8, 6, 1.1), ("SM_Sedge_A", 5.6, 4.6, .6, 3, .8), ("SM_VineMaple_B", 14.5, -7.6, .3, 1, 1.0), ("SM_VineMaple_C", 14.0, 8.0, .3, 1, 1.0), ("SM_VineMaple_B", 20.0, 2.0, .4, 1, .9),
                ("SM_Cobble_06", 4.2, 1.6, 1.8, 24, 1.0), ("SM_Sorrel_A", 7.6, .6, .9, 10, 1.1), ("SM_DeadBranch_A", 3.6, .3, .1, 1, .8)),
}
RED = "SM_Blueberry_A"
GROUPS.update({
    "Style01": ((F_E, 4.35, -2.4, .1, 1, 1.08), (F_E, 5.5, -2.75, .1, 1, .95), (F_A, 3.7, -2.0, .1, 1, 1.0), (F_A, 5.0, -3.1, .3, 2, 1.0), (F_B, 5.9, -2.1, .2, 1, .9), (LADY, 7.0, -2.7, .5, 3, 1.0), ("SM_Crozier_C", 3.9, -1.6, .1, 1, 1.0), (F_A, 4.6, 2.1, .2, 1, .9), (F_B, 5.6, 2.7, .4, 3, 1.0), (LADY, 6.7, 2.9, .5, 3, 1.0),
                ("SM_Turf_B", 6.4, .3, 1.5, 8, 1.0), ("SM_Turf_B", 8.6, 1.4, 1.4, 7, 1.15), ("SM_Turf_B", 7.6, -1.9, 1.0, 5, 1.0), ("SM_Turf_A", 4.8, .3, .7, 3, 1.0), ("SM_Sward_B", 9.3, 2.5, .8, 3, .72), ("SM_Sward_B", 9.6, -2.4, .6, 2, .6), ("SM_Sedge_A", 10.6, .6, .9, 4, .8), ("SM_Sedge_B", 11.0, -1.9, .8, 4, .75),
                ("SM_Moss_A", 5.6, -3.0, .5, 9, 1.4), ("SM_Moss_A", 9.1, 3.1, .4, 5, 1.2), ("SM_Sorrel_A", 4.3, -.75, .5, 7, 1.0), ("SM_Bunchberry_A", 4.5, 1.3, .5, 6, 1.0), ("SM_Litter_B", 4.6, .1, 1.3, 9, 1.0), ("SM_DeadBranch_A", 4.35, .15, .1, 1, .6), ("SM_DeadBranch_B", 5.3, -.15, .3, 2, .8), ("SM_DeadBranch_B", 7.2, .9, .4, 2, .9),
                ("SM_Reed_B", 31, -8.5, 3.6, 60, .95), ("SM_Reed_B", 37, -13, 4.2, 70, 1.05), ("SM_Reed_A", 24, 3.9, 1.1, 14, .8), ("SM_Reed_B", 20.5, 1.7, .8, 9, .7), ("SM_Reed_B", 40, 7.5, 2.6, 36, .95), ("SM_Sedge_B", 14.2, -5.0, 1.2, 10, .9), ("SM_Sedge_A", 12.0, 1.0, .8, 6, .9), ("SM_Huckleberry_A", 7.8, -3.2, .3, 2, 1.0), ("SM_Huckleberry_B", 11.0, 4.6, .5, 2, 1.0), ("SM_Huckleberry_A", 9.6, 5.1, .7, 3, 1.1),
                ("SM_SwardDead_A", 7.3, -1.1, .9, 4, .95), ("SM_SwardDead_A", 8.9, 1.5, 1.0, 5, .9), ("SM_SwardDead_A", 9.8, -2.2, .9, 4, .9), ("SM_SwardDead_A", 5.9, 1.7, .6, 3, .8), ("SM_SwardDead_A", 5.6, -.35, .3, 2, .6), ("SM_BunchGrass_B", 7.7, -1.4, .7, 4, .8), ("SM_BunchGrass_B", 8.9, .9, .9, 5, .85), ("SM_BunchGrass_A", 10.2, -2.4, .7, 3, .8), ("SM_Cobble_06", 11.2, -.9, 1.4, 22, .8), ("SM_Cobble_06", 13.0, .8, 1.8, 16, 1.0)),
    "Meadow": ((F_E, 4.15, -3.05, .1, 1, 1.0), (F_A, 3.35, -2.05, .1, 1, .95), (F_A, 5.4, -3.35, .3, 2, 1.0), ("SM_Bracken_A", 7.0, -4.8, .5, 3, 1.0), ("SM_Bracken_B", 11.8, -7.0, .7, 4, 1.0),
               ("SM_Lupine_A", 6.3, 2.95, .55, 7, 1.05), ("SM_Lupine_B", 5.9, 2.5, .5, 3, 1.0), ("SM_Lupine_A", 4.9, .72, .1, 1, 1.0), ("SM_Lupine_A", 15.5, -5.2, .9, 13, 1.05), ("SM_Lupine_A", 14.5, 7.0, .9, 9, 1.0), ("SM_Lupine_A", 24, 9.5, 1.4, 12, 1.0), ("SM_Lupine_A", 9.4, .5, .3, 2, .95),
               ("SM_Umbel_B", 4.7, -.25, .32, 3, 1.0), ("SM_Umbel_B", 5.9, -1.0, .35, 4, 1.0), ("SM_Umbel_A", 13, 3.6, .7, 5, .9), ("SM_Umbel_A", 19, -2.0, 1.2, 7, .9), ("SM_Yarrow_A", 5.2, .1, .8, 6, 1.0), ("SM_Buttercup_A", 5.0, 1.0, .9, 9, 1.05), ("SM_Buttercup_A", 6.6, 1.6, 1.0, 8, 1.0),
               ("SM_Sward_A", 8.0, 1.6, 2.6, 7, 1.0), ("SM_MeadowGrass_D", 7.6, 1.2, 2.6, 12, .95), ("SM_Willow_B", 66, -27, 5, 9, 1.0), ("SM_Willow_A", 72, -14, 6, 8, .8), ("SM_Willow_B", 84, 5, 6, 10, 1.1), ("SM_Willow_A", 78, 26, 7, 10, .8), ("SM_Willow_B", 60, 36, 6, 9, 1.0), ("SM_Willow_B", 70, -48, 8, 12, 1.1)),
    "River": ((F_E, 4.75, -3.35, .1, 1, 1.0), (F_A, 5.4, -3.6, .3, 2, 1.0), (LADY, 4.3, -2.75, .2, 2, 1.0), (F_A, 6.1, -4.3, .4, 2, 1.0), ("SM_Bracken_A", 8.6, -6.0, .8, 4, 1.0), ("SM_Huckleberry_B", 9.6, -6.3, .6, 2, 1.0), ("SM_Willow_B", 13, -6.6, .8, 2, 1.0), ("SM_Willow_B", 17, -6.4, 1.3, 3, 1.0),
              ("SM_Turf_B", 5.6, -2.8, .7, 4, 1.0), ("SM_Sward_B", 7.6, -3.3, .7, 3, .75), ("SM_Sward_B", 10.8, -5.0, 1.0, 5, .85), ("SM_BunchGrass_B", 6.4, -1.5, .8, 5, 1.0), ("SM_Sedge_A", 9.6, -2.8, 1.0, 5, .8), ("SM_Moss_A", 7.0, -5.6, .6, 6, 1.3),
              ("SM_Willow_A", 95, 38, 6, 13, 1.0), ("SM_Willow_B", 88, 50, 5, 12, 1.1), ("SM_Willow_A", 72, 44, 5, 10, .9), ("SM_Willow_B", 63, 45, 4, 12, 1.0), ("SM_Willow_A", 148, 31, 8, 16, 1.1), ("SM_Willow_B", 42, -13, 4, 9, 1.0), ("SM_Willow_A", 58, -15, 6, 9, 1.0), ("SM_Cobble_06", 5.0, .2, 2.4, 190, .85), ("SM_Cobble_06", 8.6, -.4, 2.6, 170, .9), ("SM_Cobble_06", 13, .3, 3.0, 150, 1.05), ("SM_Cobble_06", 4.2, .6, 1.8, 26, 1.7), ("SM_Cobble_06", 9.5, -.5, 2.8, 40, 1.8), ("SM_DeadBranch_A", 7.6, -2.2, .3, 1, .8)),
    "Style03": ((RED, 4.9, -1.35, .55, 5, 1.0), (RED, 5.9, -.35, .6, 5, .95), ("SM_Bracken_B", 4.3, -.55, .4, 3, .85), ("SM_Bracken_C", 5.5, .55, .6, 4, .95), ("SM_Bracken_B", 7.4, -3.2, .8, 5, 1.0), ("SM_Huckleberry_A", 8.6, -4.6, .8, 5, .9), ("SM_Willow_B", 13.5, -7.6, 1.2, 4, .8), ("SM_Willow_B", 57, 1, 4, 12, 1.0), ("SM_Willow_A", 60, 15, 5, 11, .9), ("SM_Willow_B", 57, 25, 4, 12, 1.1), ("SM_Willow_A", 53, 33, 4, 9, .9), ("SM_Willow_B", 50, 41, 4, 12, 1.1),
                ("SM_Sward_A", 3.7, 1.3, 1.5, 5, 1.0), ("SM_MeadowGrass_D", 3.5, 1.0, 1.4, 7, .85), ("SM_BunchGrass_A", 4.4, 1.5, 1.4, 12, 1.1), ("SM_BunchGrass_A", 6.6, 2.7, 1.9, 18, 1.1), ("SM_MeadowGrass_D", 5.6, 2.2, 2.4, 16, .85), ("SM_Sward_C", 5.4, 1.8, 2.4, 9, 1.05), ("SM_Sward_A", 7.8, 1.2, 2.6, 9, .95), ("SM_Moss_A", 3.9, -2.6, .5, 4, 1.2)),
    "AspenSlope": ((F_E, 4.5, 2.9, .1, 1, .9), (F_A, 3.8, 2.2, .12, 1, .9), (F_A, 5.4, 3.2, .3, 2, 1.1), (F_B, 4.2, -2.9, .3, 2, 1.0), ("SM_Bracken_A", 8.6, 2.6, .8, 5, 1.0), ("SM_Bracken_B", 8.2, -3.6, 1.0, 6, 1.0), (RED, 11.5, -3.4, 1.0, 6, 1.0), (RED, 10.8, 1.6, .8, 4, .9), ("SM_Huckleberry_A", 13.0, -4.4, 1.0, 5, 1.0),
                   ("SM_Umbel_B", 7.8, .4, .7, 5, .9), ("SM_Umbel_B", 9.5, -1.6, .8, 5, .9), ("SM_Umbel_A", 13, 2.9, 1.0, 5, .8), ("SM_Lupine_A", 5.6, -1.5, .5, 5, .9), ("SM_Lupine_B", 6.4, -2.2, .6, 5, 1.0), ("SM_Yarrow_A", 5.4, -.5, .9, 6, 1.0), ("SM_Buttercup_A", 6.4, -.2, 1.4, 9, 1.0), ("SM_Moss_A", 6.6, 3.4, .5, 5, 1.2)),
    "Camp": ((F_E, 2.75, -1.68, .06, 1, .86), (F_A, 3.35, -2.05, .15, 1, .95), (F_B, 2.35, -1.36, .06, 1, .7), (F_A, 4.4, -2.75, .3, 2, .9), (F_B, 5.2, -3.4, .4, 2, .9), (LADY, 7.4, -5.6, .5, 3, .9), ("SM_Moss_A", 5.7, -4.2, .5, 6, 1.4), ("SM_Moss_A", 3.0, -1.5, .3, 3, 1.0),
             ("SM_Turf_B", 3.6, -1.1, .6, 4, .95), ("SM_Turf_B", 5.2, -2.6, .8, 4, 1.0), ("SM_Turf_B", 9.6, 1.9, .9, 4, .9), ("SM_Sward_D", 10.6, 3.0, .9, 4, .8), ("SM_Sward_B", 12.2, 1.2, .8, 3, .55), ("SM_Sward_B", 12.4, 3.6, .8, 3, .7), ("SM_Sward_B", 12.3, -1.6, .8, 3, .6), (LADY, 10.2, 4.0, .4, 3, .9),
             ("SM_Huckleberry_A", 11.6, 4.2, .5, 2, .9), ("SM_Huckleberry_B", 13.2, -5.2, .6, 2, .9), ("SM_Sedge_A", 13.6, .3, 1.2, 6, .75), ("SM_Clover_A", 5.4, .3, 1.6, 9, 1.0), ("SM_Daisy_A", 6.0, -.3, 2.2, 7, 1.0)),
})
# Places kept open for the eye and the animal: metres ahead, to the right, radius, tallest plant allowed (cm)
CLEAR = {
    "Style02": ((0, 0, 1.9, 6), (2.6, .1, 1.1, 14), (4.5, .1, 1.3, 30), (7, .3, 1.5, 45), (10, .7, 1.7, 60), (14, 1.4, 1.8, 60), (1.2, -.6, 1.6, 25), (3.0, 2.2, 1.5, 32)),
    "OldForest": ((0, 0, 1.9, 6), (2.6, 0, 1.2, 14), (4.5, 0, 1.3, 30), (7.5, .6, 2.6, 40), (10, 1, 2.2, 45), (14, .1, 1.6, 60), (18, -.2, 1.6, 60), (1.2, -.6, 1.6, 25), (3.7, 2.3, 1.7, 34)),
    "Style05": ((0, 0, 2.2, 6), (3, 0, 1.7, 28), (5.5, 0, 2.6, 40), (9, -.4, 3.3, 45), (13, -.4, 3.6, 45), (17, .5, 3.0, 70)),
    "Style06": ((0, 0, 1.7, 6), (3, .8, 1.8, 30), (5, 1.5, 2.6, 34), (8, 2.2, 2.7, 60), (12, 2.6, 2.6, 70)),
}


CLEAR.update({
    "Style01": ((5.6, -3.2, 1.9, 104), (0, 0, 2.3, 8), (3.0, -.2, 1.35, 22), (4.6, -.9, 1.1, 24), (5.9, -.4, 1.5, 34), (8, -.4, 1.9, 40), (10.4, -.3, 2.4, 55), (14, -1.5, 4.5, 75), (12, 1.6, 1.6, 75), (3.4, 1.6, 1.2, 45), (6.6, 1.7, 1.2, 60)),
    "Meadow": ((0, 0, 1.0, 62), (4.8, -.5, .95, 64), (3.7, -1.5, .6, 45), (6.9, -2.5, .8, 50), (5.9, -1.9, .5, 50), (8.0, -3.0, .6, 50), (8, 0, 5, 130), (16, 0, 8, 130), (28, 0, 13, 150), (45, 0, 18, 160)),
    "River": ((0, 0, 2.3, 10), (3.6, -.4, 1.8, 25), (6, 1, 3.2, 40), (10, 1.5, 4.5, 60), (16, 3, 6, 70), (4.6, -1.9, .8, 30)),
    "Style03": ((0, 0, 1.0, 62), (3.1, 0, 2.4, 90), (3.0, -1.7, .7, 30), (6, 0, 3.6, 95), (10, 0, 6, 95), (16, 0, 10, 110), (26, 2, 14, 120), (14, -4, 4, 110)),
    "AspenSlope": ((10.5, 3.4, 2.8, 112), (3.4, -3.3, 1.7, 62), (6.0, -4.9, 2.7, 62), (6.6, .9, .9, 45), (5.7, .0, .7, 40), (0, 0, 1.6, 26), (2.6, 0, 1.4, 45), (4.4, .6, 1.2, 40), (8, -1, 3.5, 110), (15, -4, 6, 115), (26, -8, 11, 130), (40, -14, 14, 160)),
    "Camp": (),
})
# Views over the open country. No random tree or stone stands on the stage of the picture: metres ahead, half width as a share of the distance.
STAGE = {"Style01": (22, .72), "Meadow": (56, .60), "River": (24, .85), "Style03": (30, 1.0), "AspenSlope": (30, .85), "Camp": (17, .85)}
# Kept for the eye: from, to (tangent, right positive) and the highest angle in degrees a tree top may reach, up to so many metres.
VISTA = {
    "Meadow": ((-.44, -.24, 5.2, 900), (-.24, .34, 2.5, 900), (.34, .47, 5.5, 900)),
    "River": ((-.62, -.18, 1.7, 900), (-.18, .14, 3.5, 700)),
    "Style03": ((-.86, -.62, 5.0, 900), (-.62, -.05, 2.2, 900), (-.05, .25, 4.5, 500)),
    "AspenSlope": ((-.72, -.33, -4.3, 900), (-.33, -.02, .6, 700), (-.02, .10, 1.0, 200)),
    "Style01": ((-.42, .36, 4.3, 60),), "Camp": ((-.45, .42, 4.3, 60),),
}
# Groves of aspen: view, metres ahead, to the right, half length ahead, half width, spacing, share of firs, smallest and largest size
GROVES = (("AspenSlope", 46, 21, 34, 17, 4.1, .03, .72, 1.12), ("AspenSlope", 100, 62, 60, 45, 4.0, .08, .7, 1.1),
          ("Style03", 175, 95, 80, 34, 4.3, .22, .5, 1.08), ("Style03", 112, 86, 24, 14, 4.4, .20, .5, 1.0), ("Style03", 280, 118, 70, 30, 4.4, .28, .5, 1.08),
          ("River", 88, 66, 16, 12, 4.4, .12, .55, 1.05), ("River", 150, 74, 42, 20, 4.6, .30, .5, 1.1), ("Meadow", 62, 40, 30, 9, 3.6, .05, .7, 1.05))


def local(name, x, y):
    eye, fwd, side, _ = view(name)
    d = np.stack((np.asarray(x)-eye[0], np.asarray(y)-eye[1]), -1)
    return d @ fwd, d @ side


def staged(x, y):
    q = np.zeros(len(x), bool)
    for name, (far, wide) in STAGE.items():
        a, b = local(name, x, y)
        q |= (a > -2.5) & (a < far) & (np.abs(b) < wide*a+1.6)
    return q


def hides(x, y, top):
    """True for a tree whose top (cm) rises into a view that must stay open."""
    q = np.zeros(len(x), bool)
    for name, rows in VISTA.items():
        a, b = local(name, x, y)
        eye = next(v for v in INFO["views"] if v["name"] == name)["pos"][2]
        t = b/np.maximum(a, 1)
        up = np.degrees(np.arctan2(top-eye, np.maximum(a, 1)*100))
        for lo, hi, most, far in rows:
            q |= (a > 1) & (a < far) & (t >= lo) & (t < hi) & (up > most)
    return q


def groves():
    """Light aspen groves, stems 2 to 6 m apart."""
    done = np.concatenate(RECORDS)[:, :2]/100
    for name, a, b, ra, rb, step, dark, lo, hi in GROVES:
        n = int(9*ra*rb/step**2)
        u, w = RNG.uniform(-1, 1, n), RNG.uniform(-1, 1, n)
        eye, fwd, side, _ = view(name)
        p = eye + (a+u*ra)[:, None]*fwd + (b+w*rb)[:, None]*side
        rim = u*u+w*w+.35*waves(p[:, 0], p[:, 1], 26, 51)
        j, i = cell(p[:, 0], p[:, 1])
        dry = heights(p[:, 0], p[:, 1])-(WA[j, i].astype(float)*INFO["height_scale_cm"]+INFO["height_offset_cm"])
        q = (rim < 1) & (dry > 60) & (tread(p[:, 0], p[:, 1]) > 1.4) & ~staged(*p.T)
        p = p[q]
        k = RNG.choice([names["SK_aspen_a"], names["SK_aspen_b"], names["SK_aspen_y"]], len(p), p=(.46, .40, .14))
        k = np.where(RNG.random(len(p)) < dark, names["SK_fir_m"], k)
        sz = RNG.uniform(lo, hi, len(p))
        high = np.array([c["high"] for c in CAT])[k]*sz*100
        ok = ~hides(p[:, 0], p[:, 1], heights(*p.T)+high)
        ok[ok] &= darts(p[ok], RNG.uniform(.36, .66, ok.sum())*step, done, np.full(len(done), 1.2))
        add(k[ok], p[ok, 0], p[ok, 1], RNG.uniform(-180, 180, ok.sum()), sz[ok])
        done = np.concatenate((done, p[ok]))
        print("grove", name, int(ok.sum()))


def heroes():
    for name, rows in HEROES.items():
        eye, fwd, side, yaw = view(name)
        for n, a, b, az, sc, *tilt in rows:
            if n in names:
                x, y = eye + a*fwd + b*side
                add(names[n], x, y, yaw+az, sc, tilt[0] if tilt else 0)
        for n, a, b, r, k, sc in GROUPS[name]:
            x, y = eye + a*fwd + b*side
            BEDS.append([n, round(x*100, 1), round(y*100, 1), round(r*100, 1), k, sc, None])
        for a, b, r, h in CLEAR[name]:
            x, y = eye + a*fwd + b*side
            OPEN.append([round(x*100, 1), round(y*100, 1), round(r*100, 1), h])


def waves(x, y, metres, seed):
    """Smooth noise around 0, about -1..1."""
    r = np.random.default_rng(seed)
    v = 0
    for _ in range(7):
        a = r.uniform(0, 2*np.pi)
        k = 2*np.pi/metres*r.uniform(.6, 1.5)
        v = v + np.sin((x*np.cos(a)+y*np.sin(a))*k + r.uniform(0, 6.28) + 1.3*np.sin((x*np.sin(a)-y*np.cos(a))*k*.43))
    return v/7**.5*.75


def candidates(step):
    ids = np.arange(-HALF+30, HALF-30, step)
    out = []
    for y0 in np.array_split(ids, max(1, len(ids)//400)):
        x, y = np.meshgrid(ids, y0)
        x, y = x.ravel(), y.ravel()
        j, i = cell(x, y)
        q = OLD[j, i] > .15
        x, y = x[q], y[q]
        out.append(np.stack((x+RNG.uniform(-.5, .5, len(x))*step, y+RNG.uniform(-.5, .5, len(x))*step), 1))
    p = np.concatenate(out)
    p = p[zone(p[:, 0], p[:, 1])]
    return p[RNG.permutation(len(p))]


def darts(p, r, taken, taken_r):
    """Dart throwing: p in order of priority, r own radius of each; keeps distance to earlier ones and to `taken`."""
    ok = np.ones(len(p), bool)
    if len(taken):
        t = cKDTree(taken)
        d, i = t.query(p, k=min(6, len(taken)))
        ok = (d > r[:, None]+taken_r[i]).all(1)
    pairs = cKDTree(p).query_pairs(2*r.max(), output_type="ndarray")
    pairs = pairs[np.linalg.norm(p[pairs[:, 0]]-p[pairs[:, 1]], axis=1) < r[pairs[:, 0]]+r[pairs[:, 1]]]
    pairs.sort(axis=1)
    for a, b in pairs[np.lexsort((pairs[:, 1], pairs[:, 0]))]:
        if ok[a]:
            ok[b] = False
    return ok


def old_forest():
    """Giants first, then the canopy between them, poles, thickets of young trees, dead wood, boulders. All ages, natural clumps, gaps with light."""
    done = np.concatenate(RECORDS) if RECORDS else np.zeros((0, 7))
    kind = np.array([c["kind"] for c in CAT]); rad = np.array([c["radius"] for c in CAT])
    done = done[zone(done[:, 0]/100, done[:, 1]/100)]
    sp = done[:, 5].astype(int)
    pos, room = done[:, :2]/100, np.where(rad[sp] > .4, 4.2, np.where(kind[sp] >= 3, rad[sp]*done[:, 4]+.6, 1.6))

    def site(p):
        x, y = p.T
        j, i = cell(x, y)
        slope = np.hypot(heights(x+1, y)-heights(x-1, y), heights(x, y+1)-heights(x, y-1))/200
        dry = heights(x, y)-(WA[j, i].astype(float)*INFO["height_scale_cm"]+INFO["height_offset_cm"])
        return x, y, slope, dry, C[j, i]/255., tread(x, y)

    def gap(x, y):
        return waves(x, y, 46, 3)+.45*waves(x, y, 19, 4)       # high: a fallen giant left an opening

    def plant(p, k, sz, r, tilt=0.):
        nonlocal pos, room
        ok = darts(p, r, pos, room)
        p, k, sz, r = p[ok], k[ok], sz[ok], r[ok]
        add(k, p[:, 0], p[:, 1], RNG.uniform(-180, 180, len(p)), sz, tilt)
        pos, room = np.concatenate((pos, p)), np.concatenate((room, r))
        return len(p)

    n = lambda *a: np.array([names[q] for q in a])
    count = {}
    # Giants: the frame of the forest. More of them beside the trails, where they frame the way; their roots may reach the tread.
    p = candidates(7.5)
    x, y, slope, dry, can, td = site(p)
    beside = np.exp(-((td-3.6)/1.5)**2)
    q = (can > .22) & (slope < .55) & (dry > 55) & (td > 2.35) & ~protected(x, y) & (RNG.random(len(p)) < np.clip(.42+.30*waves(x, y, 60, 1)-.30*np.clip(gap(x, y), 0, 1)+.45*beside, .04, .95))
    p = p[q]
    k = RNG.choice(n("SK_cedar_a", "SK_cedar_b", "SK_cedar_c", "SK_fir_a", "SK_fir_b"), len(p), p=(.22, .23, .13, .20, .22))
    sz = RNG.uniform(.80, 1.10, len(p))
    count["giants"] = plant(p, k, sz, RNG.uniform(3.6, 5.6, len(p)), .22)
    # Canopy trees of middle age
    p = candidates(4.6)
    x, y, slope, dry, can, td = site(p)
    q = (can > .10) & (slope < .95) & (dry > 40) & (td > 1.75) & ~protected(x, y) & (RNG.random(len(p)) < np.clip(.33+.35*waves(x, y, 24, 2)-.38*np.clip(gap(x, y), -.4, 1), .02, .85)*np.clip(can*1.6, 0, 1))
    p = p[q]
    k = RNG.choice(n("SK_fir_c", "SK_fir_a", "SK_fir_b", "SK_cedar_b", "SM_DeadTree_01"), len(p), p=(.52, .17, .10, .13, .08))
    sz = np.where(k == names["SK_fir_c"], RNG.uniform(.62, 1.08, len(p)), np.where(k == names["SM_DeadTree_01"], RNG.uniform(.6, 1.15, len(p)), RNG.uniform(.52, .74, len(p))))
    count["canopy"] = plant(p, k, sz, RNG.uniform(1.7, 2.9, len(p)), .12)
    # Poles and young trees gather where light comes in and along the paths
    p = candidates(2.9)
    x, y, slope, dry, can, td = site(p)
    g = gap(x, y)
    q = (can > .08) & (slope < .95) & (dry > 28) & (td > 1.5) & ~protected(x, y) & (RNG.random(len(p)) < np.clip(.05+.30*np.clip(waves(x, y, 15, 5)+.35*g, 0, 1), 0, .5))
    p = p[q]
    k = RNG.choice(n("SK_fir_m", "SK_cedar_m", "SK_aspen_b"), len(p), p=(.46, .50, .04))
    count["poles"] = plant(p, k, RNG.uniform(.45, 1.12, len(p)), RNG.uniform(.9, 1.7, len(p)))
    p = candidates(1.7)
    x, y, slope, dry, can, td = site(p)
    g = gap(x, y)
    lush = np.clip(waves(x, y, 11, 6)*.9+.30*g+.25*np.exp(-((td-2.6)/1.4)**2)-.12, 0, 1)
    q = (can > .06) & (slope < 1.) & (dry > 22) & (td > 1.25) & ~protected(x, y) & (RNG.random(len(p)) < np.clip(.018+.22*lush, 0, .4))
    p = p[q]
    k = RNG.choice(n("SK_cedar_y", "SK_fir_y2", "SK_cedar_s", "SK_fir_y1"), len(p), p=(.30, .20, .28, .22))
    count["young"] = plant(p, k, RNG.uniform(.55, 1.3, len(p)), RNG.uniform(.35, .75, len(p)))
    # Fallen trunks lie between the trees; none bars a path
    p = candidates(8.5)
    x, y, slope, dry, can, td = site(p)
    k = RNG.choice(n("SM_Log_04", "SM_Log_01", "SM_Log_02", "SM_Log_03", "SM_Snag_01", "SM_Stump_01", "SM_Stump_02", "SM_RootPlate_01"), len(p), p=(.13, .24, .21, .16, .04, .10, .08, .04))
    sz, az = RNG.uniform(.78, 1.15, len(p)), RNG.uniform(-180, 180, len(p))
    L = np.array([c["length"] for c in CAT])[k]*sz
    free = (can > .2) & (slope < .30) & (dry > 25) & ~protected(x, y) & (RNG.random(len(p)) < .58)
    tree = cKDTree(pos)
    for s in np.linspace(-.5, .5, 9):
        px, py = x+np.cos(np.radians(az))*L*s, y+np.sin(np.radians(az))*L*s
        d, i = tree.query(np.stack((px, py), 1), k=4)
        solid = np.where(room[i] > 3, 1.75, np.where(room[i] > 1.6, .95, .45))
        free &= (d > solid+rad[k][:, None]).all(1) & (tread(px, py) > 1.0+rad[k])
        # the ground under a long trunk must be nearly straight
        z0, z1 = heights(x-np.cos(np.radians(az))*L*.5, y-np.sin(np.radians(az))*L*.5), heights(x+np.cos(np.radians(az))*L*.5, y+np.sin(np.radians(az))*L*.5)
        free &= np.abs(heights(px, py)-(z0*(.5-s)+z1*(.5+s))) < 22
    p, k, sz, az, L = p[free], k[free], sz[free], az[free], L[free]
    ok = darts(p, np.maximum(1.2, L*.36), np.zeros((0, 2)), np.zeros(0))
    p, k, sz, az, L = p[ok], k[ok], sz[ok], az[ok], L[ok]
    add(k, p[:, 0], p[:, 1], az, sz, .93)
    count["logs"] = len(p)
    for s in (-.4, -.2, 0, .2, .4):
        pos = np.concatenate((pos, p+np.stack((np.cos(np.radians(az)), np.sin(np.radians(az))), 1)*(L*s)[:, None]))
        room = np.concatenate((room, np.full(len(p), .8)))
    # Boulders lie in families, more on slopes and along the streams
    p = candidates(9.)
    x, y, slope, dry, can, td = site(p)
    p = p[(dry > -30) & (RNG.random(len(p)) < np.clip(.20+.25*waves(x, y, 35, 8)+.5*slope+.35*(dry < 120), .02, .8))]
    many = RNG.integers(1, 6, len(p))
    q = np.repeat(p, many, 0)+RNG.normal(0, 1.35, (many.sum(), 2))
    first = np.r_[True, np.repeat(np.arange(len(p)), many)[1:] != np.repeat(np.arange(len(p)), many)[:-1]]
    st = np.load(ROOT/"Assets/build/terrain/lines.npz")
    for key in ("stream_s1", "stream_s2", "stream_s3"):
        s = st[key][:, :2][::2]
        s = np.repeat(s, RNG.integers(0, 4, len(s)), 0)
        s = s+RNG.normal(0, 1.35, s.shape)
        s = s[zone(s[:, 0], s[:, 1])]
        q, first = np.concatenate((q, s)), np.concatenate((first, RNG.random(len(s)) < .10))
    x, y, slope, dry, can, td = site(q)
    k = np.where(first, RNG.choice(n("SM_Boulder_01", "SM_Boulder_02", "SM_Boulder_03", "SM_Boulder_04"), len(q), p=(.12, .24, .34, .30)), RNG.choice(n("SM_Boulder_04", "SM_Boulder_05", "SM_Boulder_06"), len(q), p=(.20, .35, .45)))
    sz = RNG.uniform(.68, 1.15, len(q))
    r = rad[k]*sz*.92
    ok = (dry > -40) & (slope < 1.2) & (td > .75+r) & ~protected(x, y)
    order = np.argsort(-r[ok])
    count["boulders"] = plant(q[ok][order], k[ok][order], sz[ok][order], r[ok][order], .5)
    print("old forest", count)


def scenic():
    # Behind the hunter: the edge of the forest at the lake and at the camp.
    for n,x,y,a,s in (("SK_fir_c",440,-95.7,78,.97),("SK_fir_a",437,-83,-42,.84), ("SK_fir_y2",448,-96,-120,1),("SK_aspen_b",444,-84,-110,1)):
        if n in names:
            add(names[n],x,y,a,s)


def bars():
    """Gravel bars and banks of the river: bleached driftwood where floods leave it, families of washed boulders."""
    done = np.concatenate(RECORDS)[:, :2]/100
    j, i = np.nonzero((np.asarray(S) == 3) & (np.asarray(field("habitat_River.r8")) > 60))
    pick = RNG.permutation(len(j))
    x, y = i[pick]*2-HALF+RNG.uniform(-1, 1, len(pick)), j[pick]*2-HALF+RNG.uniform(-1, 1, len(pick))
    dry = heights(x, y)-(WA[j[pick], i[pick]].astype(float)*INFO["height_scale_cm"]+INFO["height_offset_cm"])
    free = ~staged(x, y) & (tread(x, y) > 2)
    n = lambda *a: np.array([names[q] for q in a])
    # driftwood gathers in heaps at the heads of the bars
    heap = np.clip(.35+1.6*waves(x, y, 48, 61), 0, 1)
    q = free & (dry > 12) & (dry < 150) & (RNG.random(len(x)) < .055*heap)
    k = RNG.choice(n("SM_Snag_01", "SM_Snag_02", "SM_Snag_03", "SM_Drift_01", "SM_Drift_02"), q.sum(), p=(.24, .16, .16, .20, .24))
    add(k, x[q], y[q], RNG.uniform(-180, 180, q.sum()), RNG.uniform(.7, 1.15, q.sum()), .85)
    wood = int(q.sum())
    q = free & (dry > -45) & (RNG.random(len(x)) < .052*np.clip(.4+1.3*waves(x, y, 30, 62), 0, 1))
    c = np.repeat(np.stack((x[q], y[q]), 1), RNG.integers(1, 5, q.sum()), 0)
    c = c+RNG.normal(0, 1.5, c.shape)
    r = RNG.uniform(.30, .75, len(c))
    ok = darts(c, r, done, np.full(len(done), .9)) & ~staged(*c.T) & (tread(*c.T) > 1.1+r)      # never on a trail
    c = c[ok]
    add(RNG.choice(n("SM_Boulder_03", "SM_RiverStone_01", "SM_RiverStone_02", "SM_RiverStone_03"), len(c), p=(.04, .22, .34, .40)), c[:, 0], c[:, 1], RNG.uniform(-180, 180, len(c)), RNG.uniform(.55, 1.15, len(c)), .5)
    print("river bars: driftwood", wood, "stones", len(c))


def write(aspen):
    catalog(aspen)
    heroes()
    if aspen:
        # Own dice: a change here does not move a single tree of the old forest.
        global RNG
        dice, RNG = RNG, np.random.default_rng(90210)
        groves()
        bars()
        RNG = dice
    old_forest()
    generate(aspen)
    scenic()
    instances = np.concatenate(RECORDS)
    trunks = np.concatenate(TRUNKS)
    for name, array in (("grove",instances),("trunks",trunks)):
        assert array.shape[1]==7 and np.all(np.isfinite(array))
        if name=="trunks":
            assert (array[:,3:5]>0).all()
        f = W/(name+".f32")
        temp = f.with_suffix(".tmp")
        array.tofile(temp)
        temp.replace(f)
        print(name,len(array))
    plants = json.loads((ROOT / "Assets/understory/catalog.json").read_text())
    for spec in plants["plants"]:
        spec["weights"] = [spec["density"][h] for h in plants["habitats"]]
    (W/"grove.json").write_text(json.dumps(dict(grove=CAT, plants=plants["plants"]),indent=1),encoding="utf-8")
    (W/"beds.json").write_text(json.dumps(dict(beds=BEDS, open=OPEN)), encoding="utf-8")
    print("counts",np.bincount(instances[:,5].astype(int)).tolist())
    for v in INFO["views"]:
        d=np.linalg.norm(trunks[:,:2]-v["pos"][:2],axis=1)-trunks[:,3]
        print(v["name"],"clearance, cm",round(d.min()),"within 50m",int((d<5000).sum()))
        assert d.min()>100


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fir-only", action="store_true",help="Early import validation without deciduous tree packages")
    write(not ap.parse_args().fir_only)
