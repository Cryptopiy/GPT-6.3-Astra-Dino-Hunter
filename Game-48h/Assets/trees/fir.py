"""Douglas fir: parts, three mature trees, one medium, two young ones, snow blankets, crown shapes for Lumen, import manifest.

    python Assets/trees/fir.py [--preview] [--only fir_a,fir_y1]        # writes Assets/build/trees/*.dmesh and Assets/trees/import.json
"""
import argparse
import json
import time

import treelib as T
from treelib import ROOT, Conifer, Relief, Spray

OUT = ROOT / "Assets/build/trees"
G = "/Game/Foliage/Trees"

PARTS = {
    "fir_spray_l": lambda: T.spray(Spray(length=1.0, laterals=20, lateral_len=0.45, sub_len=0.155, sub_gap=0.044, density=8.5, needle=0.026, needle_w=0.0028, seed=11)),
    "fir_spray_m": lambda: T.spray(Spray(length=0.70, laterals=16, lateral_len=0.32, sub_len=0.125, sub_gap=0.042, density=9, needle=0.025, needle_w=0.0027, seed=12)),
    "fir_spray_s": lambda: T.spray(Spray(length=0.40, laterals=12, lateral_len=0.20, sub_len=0.085, density=9.5, needle_w=0.0026, lateral_drop=6, gravity=16, seed=13)),
    "fir_spray_cone": lambda: T.spray(Spray(length=0.74, laterals=16, lateral_len=0.33, sub_len=0.125, sub_gap=0.042, density=9, needle=0.025, needle_w=0.0027, cones=6, seed=14)),
    "fir_spray_shade": lambda: T.spray(Spray(length=0.62, laterals=9, lateral_len=0.27, sub_gap=0.07, sub_len=0.09, density=7, keep=0.6, fresh=0.03, gravity=40, seed=15)),
    "fir_dead": lambda: T.dead_twig(seed=16),
    "moss_tuft": lambda: T.moss_tuft(seed=17),
    "moss_mat": lambda: T.moss_mat(seed=18),
}
SPRAYS = ("fir_spray_l", "fir_spray_m", "fir_spray_s")
OLD = dict(sprays=SPRAYS, shade_spray="fir_spray_shade", cone_spray="fir_spray_cone", dead="fir_dead", moss="moss_tuft")
BARE = ("fir_dead", "moss_tuft", "moss_mat")        # parts that carry no snow blanket
# Foot of an old tree: buttresses that run out into mossy roots (treelib.old_trunk).
FOOT = dict(moss_mat="moss_mat", sides=(224, 56, 16), relief=0.075)
TREES = {
    "fir_a": Conifer(seed=101, height=39, dbh=1.45, butt=0.30, butt_h=1.1, flutes=8, flare=0.80, flare_h=0.80, roots=10, root_len=(1.2, 2.8), root_r=0.135, root_min=0.55, moss_side=0.9, moss_relief=0.04,
                     moss_n=430, moss_mat_n=110, crown_base=0.30, crown_radius=5.6, light=20,
                     edge_limbs=((4.94, 21, 2.45, -1, 21, 12), (5.33, 55, 2.18, 2, 20, 9), (6.63, -9, 3.35, -11, 25, 16),
                                 (7.2, 118, 2.6, -8, 24, 18), (8.73, 42, 4.18, -8, 21, 14)), **FOOT, **OLD),
    "fir_b": Conifer(seed=202, height=42, dbh=1.62, crown_base=0.42, crown_radius=5.2, light=160, asym=0.32, gaps=0.12, irregular=0.27, pitch=(45, 0, -26), dead_n=44, lean=0.02,
                     butt=0.36, butt_h=1.25, flutes=9, flare=0.85, flare_h=0.9, roots=11, root_len=(1.4, 3.0), root_r=0.13, root_min=0.6, moss_side=1.3, moss_relief=0.045, moss_n=540, moss_mat_n=150, **FOOT, **OLD),
    "fir_c": Conifer(seed=303, height=34, dbh=1.05, crown_base=0.36, crown_radius=4.4, light=270, asym=0.4, gaps=0.16, irregular=0.3, broken_top=2.6, dead_n=40, flutes=7, butt=0.28, butt_h=0.9, flare=0.75, flare_h=0.65, roots=8, root_len=(1.0, 2.2), root_r=0.20, root_min=0.45,
                     moss_side=0.6, moss_relief=0.035, moss_n=300, moss_mat_n=60,
                     edge_limbs=((4.98, 137, 1.94, -4, 27, 16), (5.82, 113, 2.43, -8, 27, 15), (6.74, 163, 2.95, -14, 21, 10),
                                 (7.65, 26, 2.63, -9, 24, 17), (8.18, 271, 3.45, -7, 22, 8)), **FOOT, **OLD),
    "fir_m": Conifer(seed=404, height=18, dbh=0.42, crown_base=0.20, crown_radius=2.9, crown_full=0.75, whorl_gap=(0.40, 0.62), whorl_n=(3, 5), pitch=(48, 12, -12), droop=(4, 16), bare=(0.03, 0.26), hang=(5, 24),
                     spray_gap=0.42, dead_from=0.05, dead_n=22, moss_n=90, flare=0.55, flare_h=0.35, flutes=5, butt=0.25, butt_h=0.4, roots=6, root_len=(0.6, 1.4), root_r=0.22, root_min=0.3, moss_side=0.5, moss_relief=0.02, bark_reps=2, sides=(96, 24, 12), relief=0.06, **OLD),
    "fir_y2": Conifer(seed=505, height=6.0, dbh=0.11, crown_base=0.10, crown_radius=1.35, crown_full=0.9, crown_shape=0.8, whorl_gap=(0.34, 0.42), whorl_n=(3, 5), internodal=0.45, pitch=(50, 22, -4), droop=(3, 10),
                      upturn=18, bare=(0.02, 0.12), hang=(2, 12), spray_gap=0.27, asym=0.12, dead="fir_dead", dead_from=0.03, dead_n=5, flare=0.3, flare_h=0.12, flutes=4, roots=0, bark_reps=1, sides=(32, 16, 8),
                      relief=0.05, trunk_bones=5, sprays=SPRAYS, spray_scale=(0.55, 1.1)),
    "fir_y1": Conifer(seed=606, height=2.5, dbh=0.05, crown_base=0.08, crown_radius=0.62, crown_full=0.95, crown_shape=0.75, whorl_gap=(0.20, 0.25), whorl_n=(3, 5), internodal=0.5, pitch=(52, 26, 4), droop=(2, 8),
                      upturn=12, bare=(0.02, 0.06), hang=(0, 8), spray_gap=0.20, asym=0.08, flare=0.2, flare_h=0.06, flutes=3, roots=0, bark_reps=1, sides=(20, 12, 8), relief=0.05, trunk_bones=4,
                      sprays=("fir_spray_m", "fir_spray_s"), spray_scale=(0.45, 1.0)),
}


def manifest(trees, prefix="fir"):
    """Entries for the importer. Textures and materials come first; snow shares the skeleton layout of its tree."""
    nan = {"ShapePreservation": "Voxelize"}
    a = []
    for n, k, kind in (("C", "C", "hero"), ("N", "N", "normal"), ("M", "M", "masks")):
        for t in ("bark_fir", "moss"):
            a.append(dict(type="texture", src=f"Assets/build/trees/T_{t}_{n}.png", path=f"{G}/T_{t}_{k}", kind=kind))
    a.append(dict(type="texture", src="Assets/build/trees/T_WindNoise.png", path=f"{G}/T_WindNoise", kind="data", nomips=True, props={"NeverStream": True}))
    a += json.loads((ROOT / "Assets/trees/materials.json").read_text(encoding="utf-8"))["assets"]
    mats = {"bark": f"{G}/MI_Bark_Fir", "needles": f"{G}/MI_Needles_Fir", "snow": f"{G}/M_TreeSnow"}
    for n in PARTS:
        a.append(dict(type="treepart", src=f"Assets/build/trees/{n}.dmesh", path=f"{G}/Parts/SKP_{n}", materials=mats, nanite=nan))
        if n not in BARE:
            a.append(dict(type="treepart", src=f"Assets/build/trees/{n}_snow.dmesh", path=f"{G}/Parts/SKP_{n}_snow", materials=mats, nanite=nan))
    live = [n for n in PARTS if n not in BARE]
    for n in trees:
        a.append(dict(type="tree", src=f"Assets/build/trees/{n}.dmesh", path=f"{G}/SK_{n}", materials=mats, nanite=nan, deps=[f"Assets/build/trees/{q}.dmesh" for q in PARTS],
                      parts={q: f"{G}/Parts/SKP_{q}" for q in PARTS}, wind=dict(trunk=0.6, limb=0.45, sub=0.45)))
        a.append(dict(type="tree", src=f"Assets/build/trees/{n}_snow.dmesh", path=f"{G}/SK_{n}_snow", materials=mats, nanite=nan, deps=[f"Assets/build/trees/{q}_snow.dmesh" for q in live],
                      parts={q + "_snow": f"{G}/Parts/SKP_{q}_snow" for q in live}, wind=dict(trunk=0.6, limb=0.45, sub=0.45), skeleton=f"{G}/SK_{n}_Skeleton"))
        a.append(dict(type="mesh", src=f"Assets/build/trees/{n}_occ.dmesh", path=f"{G}/SM_{n}_occ", materials={"*": f"{G}/MI_Bark_Fir"}, df=1.0))
    (ROOT / "Assets/trees/import.json").write_text(json.dumps({"assets": a}, indent=1))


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
            T.snow_cushion(p, thick=0.028 + 0.030 * p.length, seed=len(n))
        if not a.no_export:
            T.export_part(p.mesh, OUT / f"{n}.dmesh", "needles")
            if p.snow:
                T.export_part(p.snow, OUT / f"{n}_snow.dmesh", "snow")
        print(f"{n:18s} {len(p.mesh.tri):6d} tris" + (f", snow {len(p.snow.tri)}" if p.snow else ""))
    relief = Relief(OUT / "T_bark_fir_M.png")
    for n, c in TREES.items():
        if a.only and n not in a.only.split(","):
            continue
        t = T.grow(c, lengths, relief)
        src = len(t.base.tri) + sum(len(parts[t.parts[k]].mesh.tri) for k in t.node_part)
        print(f"{n:8s} base {len(t.base.tri):6d} tris, {len(t.node_part):5d} nodes, {len(t.bones):4d} bones, {src / 1e6:.1f} M source tris  {time.time() - t0:.0f}s")
        if not a.no_export:
            T.export_tree(t, OUT / f"{n}.dmesh")
            live = {q for q in t.parts if q not in BARE}
            T.export_tree(t, OUT / f"{n}_snow.dmesh", slot="snow", base=T.snow_on_limbs(t), parts=[q + "_snow" for q in t.parts], only=live)
            T.export_part(T.crown_proxy(t), OUT / f"{n}_occ.dmesh", "bark")
        if a.preview:
            T.preview(t, parts, ROOT / f"_scratch/forest/pv_{n}.png")
    if not a.no_export and (ROOT / "Assets/trees/materials.json").exists():
        manifest(TREES)
