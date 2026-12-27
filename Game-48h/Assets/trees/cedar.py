"""Western red cedar: scale-leaf sprays, three old buttressed trees, a middle-sized one, two young ones, snow, crown shapes, manifest.

    python Tools/guard.py 3 -- python Assets/trees/cedar.py [--preview] [--only cedar_a,cedar_y]
        writes Assets/build/trees/cedar_*.dmesh and Assets/trees/import_cedar.json
References: References/plants/cedar_trunk.png, cedar_branch.png, References/textures/bark_cedar.png.
"""
import argparse
import json
import time

import treelib as T
from treelib import ROOT, Conifer, Relief, Scale

OUT = ROOT / "Assets/build/trees"
G = "/Game/Foliage/Trees"

PARTS = {
    "cedar_spray_l": lambda: T.scale_spray(Scale(length=0.90, laterals=17, lateral_len=0.40, seed=31)),
    "cedar_spray_m": lambda: T.scale_spray(Scale(length=0.62, laterals=14, lateral_len=0.30, seed=32)),
    "cedar_spray_s": lambda: T.scale_spray(Scale(length=0.36, laterals=10, lateral_len=0.19, sub_len=0.065, gravity=38, seed=33)),
    "cedar_spray_shade": lambda: T.scale_spray(Scale(length=0.60, laterals=9, lateral_len=0.24, sub_gap=0.018, keep=0.75, gravity=60, fresh=0.015, seed=34)),
    "fir_dead": lambda: T.dead_twig(seed=16),
    "moss_tuft": lambda: T.moss_tuft(seed=17),
    "moss_mat": lambda: T.moss_mat(seed=18),
}
SPRAYS = ("cedar_spray_l", "cedar_spray_m", "cedar_spray_s")
BARE = ("fir_dead", "moss_tuft", "moss_mat")
SHARED = ("fir_dead", "moss_tuft", "moss_mat")       # imported by fir.py
OLD = dict(sprays=SPRAYS, shade_spray="cedar_spray_shade", dead="fir_dead", moss="moss_tuft", moss_mat="moss_mat", pitch=(38, -4, -24), droop=(14, 34), upturn=46,
           hang=(26, 62), spray_gap=0.40, spray_yaw=(40, 62), spray_scale=(0.75, 1.40), whorl_gap=(0.42, 0.80), whorl_n=(2, 4), internodal=0.5, taper=0.92,
           ridges=11, sides=(256, 64, 16), trunk_bones=8)
YOUNG = dict(sprays=SPRAYS, pitch=(46, 14, -8), droop=(12, 30), upturn=30, hang=(18, 40), spray_yaw=(40, 60), bare=(0.02, 0.10), asym=0.15, dead="fir_dead", taper=0.95)
TREES = {
    "cedar_a": Conifer(seed=711, height=41, dbh=1.95, crown_base=0.27, crown_radius=5.0, light=25, butt=0.42, butt_h=1.45, flutes=9, flare=1.0, flare_h=1.05, roots=12, root_len=(1.6, 3.4),
                       root_r=0.135, root_min=0.75, ridge=0.13, ridge_h=9, moss_n=620, moss_mat_n=170, moss_side=1.25, moss_relief=0.045, dead_n=26, relief=0.060,
                       edge_limbs=((5.2, 30, 3.0, -8, 30, 34), (6.1, 150, 2.6, -14, 30, 30), (6.8, 260, 3.2, -10, 30, 36), (7.9, 80, 3.6, -12, 32, 36), (8.8, 200, 3.4, -12, 30, 34)), **OLD),
    "cedar_b": Conifer(seed=722, height=44, dbh=1.55, crown_base=0.36, crown_radius=4.6, light=190, butt=0.34, butt_h=1.2, flutes=8, flare=0.95, flare_h=0.95, roots=11, root_len=(1.4, 3.0),
                       root_r=0.145, root_min=0.65, ridge=0.11, ridge_h=8, moss_n=500, moss_mat_n=130, moss_side=0.9, moss_relief=0.040, dead_n=34, relief=0.062, lean=0.018,
                       edge_limbs=((6.4, 310, 2.4, -14, 30, 30), (8.1, 95, 2.8, -10, 30, 34)), **OLD),
    "cedar_c": Conifer(seed=733, height=35, dbh=2.35, crown_base=0.22, crown_radius=5.3, light=300, butt=0.45, butt_h=1.7, flutes=10, flare=1.1, flare_h=1.2, roots=13, root_len=(1.8, 3.6),
                       root_r=0.125, root_min=0.85, ridge=0.16, ridge_h=11, moss_n=760, moss_mat_n=220, moss_side=1.7, moss_relief=0.050, dead_n=30, relief=0.055, broken_top=3.0, irregular=0.32, gaps=0.12,
                       edge_limbs=((4.6, 340, 2.6, -10, 28, 34), (5.6, 210, 3.0, -14, 30, 32), (6.9, 100, 3.3, -10, 32, 38)), **OLD),
    "cedar_m": Conifer(seed=744, height=17, dbh=0.46, crown_base=0.13, crown_radius=2.5, crown_full=0.8, butt=0.35, butt_h=0.40, flutes=5, flare=0.5, flare_h=0.30, roots=6, root_len=(0.7, 1.5), root_r=0.22,
                       root_min=0.35, ridges=5, ridge=0.08, ridge_h=3, moss_n=220, moss_side=0.6, moss_relief=0.02, whorl_gap=(0.34, 0.52), whorl_n=(2, 4), sides=(96, 32, 12), relief=0.06, bark_reps=2,
                       dead_n=14, dead_from=0.04, spray_gap=0.36, moss="moss_tuft", **YOUNG),
    "cedar_y": Conifer(seed=755, height=4.6, dbh=0.075, crown_base=0.06, crown_radius=1.15, crown_full=0.9, crown_shape=0.8, whorl_gap=(0.22, 0.28), whorl_n=(2, 4), internodal=0.5, flare=0.3, flare_h=0.10,
                       flutes=4, roots=0, bark_reps=1, sides=(28, 14, 8), relief=0.05, trunk_bones=5, spray_gap=0.24, spray_scale=(0.5, 1.05), dead_n=0, **YOUNG),
    "cedar_s": Conifer(seed=766, height=1.8, dbh=0.032, crown_base=0.05, crown_radius=0.55, crown_full=0.95, crown_shape=0.75, whorl_gap=(0.14, 0.17), whorl_n=(2, 3), internodal=0.5, flare=0.2, flare_h=0.05,
                       flutes=3, roots=0, bark_reps=1, sides=(16, 10, 8), relief=0.05, trunk_bones=4, spray_gap=0.17, spray_scale=(0.42, 0.85), dead_n=0, **{**YOUNG, "sprays": SPRAYS[1:]}),
}


def manifest(trees):
    nan = {"ShapePreservation": "Voxelize"}
    a = [dict(type="texture", src=f"Assets/build/trees/T_bark_cedar_{n}.png", path=f"{G}/T_bark_cedar_{n}", kind=k) for n, k in (("C", "hero"), ("N", "normal"), ("M", "masks"))]
    a.append(dict(type="instance", path=f"{G}/MI_Needles_Cedar", parent=f"{G}/M_Needles", scalars={"Transmission": 0.85},
                  vectors={"OldColor": [0.026, 0.056, 0.015], "FreshColor": [0.105, 0.175, 0.032], "DryColor": [0.23, 0.10, 0.026], "WoodColor": [0.17, 0.080, 0.036]}))
    a.append(dict(type="instance", path=f"{G}/MI_Bark_Cedar", parent=f"{G}/M_Bark", scalars={"MossAmount": 0.80, "LichenAmount": 0.35, "NormalScale": 1.15},
                  vectors={"Tint": [0.80, 0.74, 0.70]}, textures={"BarkColor": f"{G}/T_bark_cedar_C", "BarkNormal": f"{G}/T_bark_cedar_N", "BarkMasks": f"{G}/T_bark_cedar_M"}))
    mats = {"bark": f"{G}/MI_Bark_Cedar", "needles": f"{G}/MI_Needles_Cedar", "snow": f"{G}/M_TreeSnow"}
    for n in PARTS:
        if n in SHARED:
            continue
        a.append(dict(type="treepart", src=f"Assets/build/trees/{n}.dmesh", path=f"{G}/Parts/SKP_{n}", materials=mats, nanite=nan))
        if n not in BARE:
            a.append(dict(type="treepart", src=f"Assets/build/trees/{n}_snow.dmesh", path=f"{G}/Parts/SKP_{n}_snow", materials=mats, nanite=nan))
    live = [n for n in PARTS if n not in BARE]
    for n in trees:
        a.append(dict(type="tree", src=f"Assets/build/trees/{n}.dmesh", path=f"{G}/SK_{n}", materials=mats, nanite=nan, deps=[f"Assets/build/trees/{q}.dmesh" for q in PARTS],
                      parts={q: f"{G}/Parts/SKP_{q}" for q in PARTS}, wind=dict(trunk=0.6, limb=0.5, sub=0.5)))
        a.append(dict(type="tree", src=f"Assets/build/trees/{n}_snow.dmesh", path=f"{G}/SK_{n}_snow", materials=mats, nanite=nan, deps=[f"Assets/build/trees/{q}_snow.dmesh" for q in live],
                      parts={q + "_snow": f"{G}/Parts/SKP_{q}_snow" for q in live}, wind=dict(trunk=0.6, limb=0.5, sub=0.5), skeleton=f"{G}/SK_{n}_Skeleton"))
        a.append(dict(type="mesh", src=f"Assets/build/trees/{n}_occ.dmesh", path=f"{G}/SM_{n}_occ", materials={"*": f"{G}/MI_Bark_Cedar"}, df=1.0))
    (ROOT / "Assets/trees/import_cedar.json").write_text(json.dumps({"assets": a}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--no-export", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    parts = {n: f() for n, f in PARTS.items()}
    lengths = {n: p.length for n, p in parts.items()}
    for n, p in parts.items():
        if n not in BARE:
            T.snow_cushion(p, thick=0.026 + 0.030 * p.length, seed=len(n))
        if not a.no_export and n not in SHARED:
            T.export_part(p.mesh, OUT / f"{n}.dmesh", "needles")
            if p.snow:
                T.export_part(p.snow, OUT / f"{n}_snow.dmesh", "snow")
        print(f"{n:18s} {len(p.mesh.tri):6d} tris" + (f", snow {len(p.snow.tri)}" if p.snow else ""), flush=True)
    relief = Relief(OUT / "T_bark_cedar_M.png")
    for n, c in TREES.items():
        if a.only and n not in a.only.split(","):
            continue
        t = T.grow(c, lengths, relief)
        src = len(t.base.tri) + sum(len(parts[t.parts[k]].mesh.tri) for k in t.node_part)
        print(f"{n:8s} base {len(t.base.tri):6d} tris, {len(t.node_part):5d} nodes, {len(t.bones):4d} bones, {src / 1e6:.1f} M source tris  {time.time() - t0:.0f}s", flush=True)
        if not a.no_export:
            T.export_tree(t, OUT / f"{n}.dmesh")
            live = {q for q in t.parts if q not in BARE}
            T.export_tree(t, OUT / f"{n}_snow.dmesh", slot="snow", base=T.snow_on_limbs(t), parts=[q + "_snow" for q in t.parts], only=live)
            T.export_part(T.crown_proxy(t), OUT / f"{n}_occ.dmesh", "bark")
        if a.preview:
            T.preview(t, parts, ROOT / f"_scratch/forest/pv_{n}.png")
            T.preview(t, parts, ROOT / f"_scratch/forest/pb_{n}.png", size=(1300, 730), box=(-4.5, 4.5, -0.25, 4.8))
    if not a.no_export:
        manifest(TREES)
