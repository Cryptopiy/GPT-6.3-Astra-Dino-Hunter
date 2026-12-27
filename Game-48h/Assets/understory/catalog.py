"""List of all understory plants with placement hints. Writes catalog.json and the table in Docs/status/understory.md.

    python Assets/understory/catalog.py

Densities are instances per 100 m2 where the habitat weight is 1; thin them with Undergrowth(), slope, trails and wetness.
Seasons: string of S(pring) U(summer) A(utumn) W(inter). "winter" names the mesh that replaces this one at the same places
(same transform, same seed) when it is not visible in winter.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PKG = "/Game/Foliage/Under/"
HAB = ["OldForest", "TrailEdge", "Meadow", "AspenSlope", "LakeShore", "RiverBank"]

P = []


def add(name, plant, dens, seasons="SUA", winter="", cull=80, wpo=25, slope=0.9, wet=(0.2, 1.0), scale=(0.8, 1.2), align=0.3, shadow=1, note=""):
    P.append(dict(name=name, path=f"{PKG}{name}.{name}", plant=plant, density=dict(zip(HAB, dens)), seasons=seasons, winter=winter,
                  cull_m=cull, wpo_m=wpo, max_slope=slope, wetness=wet, scale=scale, align_to_ground=align, shadow=shadow, note=note))


#    name                 plant                         Old  Trail Mead Aspen Lake River
add("SM_SwordFern_A", "sword fern, large old plant",      (5.5, 3.0, 0, 0.3, 1.2, 0.3), "SUA", "SM_SwordFernDead_C", 130, 30, 1.2, (0.35, 1), note="hero plant, groups of 3-7 with B and C; green all year in deep forest is also right")
add("SM_SwordFern_B", "sword fern, middle",               (6.5, 4.0, 0, 0.5, 1.8, 0.5), "SUA", "SM_SwordFernDead_D", 130, 30, 1.2, (0.35, 1))
add("SM_SwordFern_C", "sword fern, young, light green",   (3.0, 3.0, 0, 0.3, 1.5, 0.3), "SUA", "SM_SwordFernDead_B", 100, 30, 1.2, (0.35, 1))
add("SM_SwordFern_D", "sword fern, old with dead fronds", (2.0, 1.5, 0, 0.2, 0.6, 0.2), "SUA", "SM_SwordFernDead_C", 130, 30, 1.2, (0.3, 1))
add("SM_SwordFernDead_A", "sword fern, collapsed, brown", (0, 0, 0, 0, 0, 0), "W", "", 130, 30, 1.2, note="winter form of A and D; 15 percent of the ferns may stay green")
add("SM_SwordFernDead_B", "sword fern, collapsed, small", (0, 0, 0, 0, 0, 0), "W", "", 110, 30, 1.2, note="winter form of B and C")
add("SM_SwordFernDead_C", "sword fern, brown, still arching", (0, 0, 0, 0, 0, 0), "W", "", 140, 30, 1.2)
add("SM_SwordFernDead_D", "sword fern, brown, middle",        (0, 0, 0, 0, 0, 0), "W", "", 130, 30, 1.2)
add("SM_LadyFern_A", "lady fern, tall",                   (2.0, 1.5, 0, 0.8, 1.0, 0.8), "SUA", "SM_LadyFernDead_A", 110, 30, 1.0, (0.5, 1), note="streams and wet hollows")
add("SM_LadyFern_B", "lady fern, middle",                 (2.5, 2.0, 0, 1.0, 1.2, 1.0), "SUA", "SM_LadyFernDead_A", 110, 30, 1.0, (0.5, 1))
add("SM_LadyFern_C", "lady fern, small",                  (2.0, 2.5, 0, 1.0, 1.0, 0.8), "SUA", "SM_LadyFernDead_A", 90, 30, 1.0, (0.5, 1))
add("SM_LadyFernDead_A", "lady fern, collapsed, brown",   (0, 0, 0, 0, 0, 0), "W", "", 90, 25, 1.0)
add("SM_Bracken_A", "bracken, rusty in autumn",           (0.3, 0.6, 1.2, 4, 2, 4), "SUA", "SM_BrackenDead_A", 120, 30, 0.9, (0.1, 0.7), note="edges of the forest, groups of 5-12: the red ferns of Style 03")
add("SM_Bracken_B", "bracken, middle",                    (0.3, 0.6, 1.4, 5, 2.4, 5), "SUA", "SM_BrackenDead_A", 120, 30, 0.9, (0.1, 0.7))
add("SM_Bracken_C", "bracken, low",                       (0.2, 0.6, 1.4, 4, 2, 4), "SUA", "SM_BrackenDead_A", 100, 30, 0.9, (0.1, 0.7))
add("SM_BrackenDead_A", "bracken, bent brown stalks",     (0, 0, 0, 0, 0, 0), "W", "", 120, 30, 0.9)
add("SM_SwordFern_E", "sword fern, giant 1.4 m fronds",      (2.4, 1.0, 0, 0, 0.3, 0), "SUA", "SM_SwordFernDead_C", 150, 32, 1.2, (0.35, 1), note="foreground plant at the feet of old trees")
add("SM_Crozier_A", "three curled fern croziers",         (1.0, 1.2, 0, 0.3, 0.4, 0.2), "S", "", 35, 12, 1.0, (0.4, 1), note="next to sword ferns, 30-60 cm from the centre")
add("SM_Crozier_B", "one tall crozier with a small one",  (0.8, 1.0, 0, 0.2, 0.3, 0.2), "S", "", 35, 12, 1.0, (0.4, 1))
add("SM_Crozier_C", "tall croziers 45 cm, five",             (0.8, 1.0, 0, 0.1, 0.2, 0.1), "S", "", 60, 15, 1.0, (0.4, 1), note="hero of Style 02")
add("SM_Huckleberry_A", "red huckleberry 0.9 m",          (1.2, 1.5, 0, 0.6, 0.8, 0.4), "SUA", "SM_HuckleberryBare_A", 140, 35, 1.0, (0.2, 0.9))
add("SM_Huckleberry_B", "red huckleberry 1.5 m",          (0.55, 1.2, 0, 0.5, 0.7, 0.4), "SUA", "SM_HuckleberryBare_B", 180, 35, 1.0, (0.2, 0.9))
add("SM_Huckleberry_C", "red huckleberry 2.4 m",          (0.40, 0.9, 0, 0.2, 0.3, 0.2), "SUA", "SM_HuckleberryBare_C", 200, 38, 1.0, (0.2, 0.9))
add("SM_VineMaple_A", "vine maple 2.1 m, layered",        (0.25, 0.8, 0, 0.12, 0.3, 0.05), "SUA", "SM_VineMapleBare_A", 220, 40, 1.0, (0.3, 1), note="light gaps and trail bends: glowing leaves against the dark forest")
add("SM_VineMaple_B", "vine maple 3.8 m, arching, layered", (0.24, 0.7, 0, 0.03, 0.15, 0.02), "SUA", "SM_VineMapleBare_B", 240, 45, 1.0, (0.3, 1), note="middle storey: light gaps, trail sides, stream sides")
add("SM_VineMaple_C", "vine maple 2.9 m, leaning stems",  (0.28, 0.8, 0, 0.03, 0.15, 0.02), "SUA", "SM_VineMapleBare_C", 240, 45, 1.0, (0.3, 1))
add("SM_HuckleberryBare_A", "huckleberry without leaves", (0, 0, 0, 0, 0, 0), "W", "", 120, 30, 1.0)
add("SM_HuckleberryBare_B", "huckleberry without leaves", (0, 0, 0, 0, 0, 0), "W", "", 150, 30, 1.0)
add("SM_HuckleberryBare_C", "huckleberry without leaves", (0, 0, 0, 0, 0, 0), "W", "", 170, 30, 1.0)
add("SM_VineMapleBare_B", "vine maple without leaves",    (0, 0, 0, 0, 0, 0), "W", "", 200, 35, 1.0)
add("SM_VineMapleBare_C", "vine maple without leaves",    (0, 0, 0, 0, 0, 0), "W", "", 200, 35, 1.0)
add("SM_VineMapleBare_A", "vine maple without leaves",    (0, 0, 0, 0, 0, 0), "W", "", 180, 35, 1.0)
add("SM_Blueberry_A", "blueberry bush with berries",      (1.5, 2.0, 0.1, 1.2, 1.5, 0.4), "SUA", "SM_BlueberryBare_A", 90, 25, 0.9, (0.2, 0.9), note="berries in summer")
add("SM_Blueberry_B", "blueberry, low and wide",          (2.0, 2.5, 0.1, 1.5, 1.5, 0.4), "SUA", "SM_BlueberryBare_A", 90, 25, 0.9, (0.2, 0.9))
add("SM_BlueberryBare_A", "blueberry without leaves",     (0, 0, 0, 0, 0, 0), "W", "", 70, 20, 0.9)
add("SM_Willow_A", "willow bush 2.6 m",                   (0, 0, 1.3, 0.5, 3.2, 8), "SUA", "SM_WillowBare_A", 520, 28, 0.6, (0.5, 1), note="belts along the water, touching each other")
add("SM_Willow_B", "willow bush 1.6 m",                   (0, 0, 1.6, 0.7, 4, 9), "SUA", "SM_WillowBare_B", 480, 28, 0.6, (0.5, 1))
add("SM_WillowBare_A", "willow without leaves",           (0, 0, 0, 0, 0, 0), "W", "", 350, 40, 0.6)
add("SM_WillowBare_B", "willow without leaves",           (0, 0, 0, 0, 0, 0), "W", "", 300, 35, 0.6)
add("SM_Sorrel_A", "wood sorrel carpet 50 cm, flowers",   (18, 12, 0, 2, 3, 0), "SUA", "", 35, 12, 1.1, (0.4, 1), align=0.9, shadow=0, note="closed carpets: groups of 10-40 touching")
add("SM_Sorrel_B", "wood sorrel patch 30 cm",             (12, 12, 0, 2, 3, 0), "SUA", "", 30, 12, 1.1, (0.4, 1), align=0.9, shadow=0)
add("SM_Bunchberry_A", "bunchberry patch",                (5, 5, 0, 3, 2, 0), "SUA", "", 35, 12, 1.0, (0.3, 0.9), align=0.8, shadow=0)
add("SM_Moss_A", "moss cushion 45 cm",                    (8, 6, 0, 0.5, 2, 0.5), "SUAW", "", 60, 0, 1.6, (0.4, 1), align=1.0, note="also on boulders, logs and tree feet, aligned to the surface")
add("SM_Moss_B", "moss cushion 25 cm",                    (12, 9, 0, 0.8, 3, 0.8), "SUAW", "", 45, 0, 2.0, (0.4, 1), align=1.0)
add("SM_Moss_C", "flat moss carpet 70 cm",                (8, 6, 0, 0.5, 2, 0.3), "SUAW", "", 60, 0, 1.6, (0.4, 1), align=1.0)
add("SM_GrassTuft_A", "forest grass tuft 25 cm",          (10, 25, 4, 8, 14, 8), "SUA", "SM_GrassTuftDead_A", 50, 18, 1.0, align=0.5, shadow=0)
add("SM_GrassTuft_B", "forest grass tuft 35 cm, fuller",  (8, 22, 5, 8, 14, 9), "SUA", "SM_GrassTuftDead_A", 60, 20, 1.0, align=0.5, shadow=0)
add("SM_GrassTuft_C", "thin fescue 15 cm",                (12, 25, 6, 10, 10, 8), "SUA", "SM_GrassTuftDead_A", 40, 15, 1.0, align=0.6, shadow=0)
add("SM_GrassTuftDead_A", "straw tuft, bent",             (0, 0, 0, 0, 0, 0), "W", "", 50, 18, 1.0, align=0.5, shadow=0)
add("SM_Sedge_A", "sedge clump 45 cm",                    (1, 1, 1, 1, 22, 20), "SUA", "SM_SedgeDead_A", 90, 25, 0.7, (0.5, 1), shadow=0)
add("SM_Sedge_B", "sedge clump 60 cm",                    (0.5, 1, 1, 1, 20, 18), "SUA", "SM_SedgeDead_A", 100, 25, 0.7, (0.5, 1), shadow=0)
add("SM_SedgeDead_A", "sedge, straw, arched over",        (0, 0, 0, 0, 0, 0), "W", "", 90, 25, 0.7, shadow=0)
add("SM_MeadowGrass_A", "meadow grass 95 cm, seed heads", (0, 0, 13, 4, 4, 8), "UA", "SM_MeadowGrassDead_A", 130, 30, 0.9, shadow=0, note="A-D mixed; all lean with one wind direction: keep the yaw within +-40 degrees of a slowly varying field")
add("SM_MeadowGrass_B", "meadow grass 75 cm, seed heads", (0, 0, 15, 6, 5, 9), "UA", "SM_MeadowGrassDead_A", 120, 30, 0.9, shadow=0)
add("SM_MeadowGrass_C", "meadow grass 60 cm, only blades", (0, 1, 12, 8, 8, 10), "SUA", "SM_MeadowGrassDead_B", 100, 28, 0.9, shadow=0)
add("SM_MeadowGrass_D", "meadow grass 110 cm, thin, tall heads", (0, 0, 9, 3, 3, 5), "UA", "SM_MeadowGrassDead_A", 140, 30, 0.9, shadow=0)
add("SM_MeadowGrassDead_A", "straw grass, broken stems",  (0, 0, 0, 0, 0, 0), "W", "", 120, 28, 0.9, shadow=0)
add("SM_MeadowGrassDead_B", "straw grass, arched mat",    (0, 0, 0, 0, 0, 0), "W", "", 100, 25, 0.9, shadow=0)
add("SM_BunchGrass_A", "golden bunch grass 65 cm",        (0, 0.3, 8, 4, 5, 11), "SUAW", "", 130, 28, 1.0, (0, 0.6), shadow=0, note="golden from late summer")
add("SM_BunchGrass_B", "golden bunch grass 45 cm",        (0, 0.3, 9, 5, 5, 11), "SUAW", "", 110, 25, 1.0, (0, 0.6), shadow=0)
add("SM_Reed_A", "lake reeds 130 cm",                     (0, 0, 0, 0, 30, 8), "SUA", "SM_ReedDead_A", 250, 40, 0.3, (0.9, 1), note="in 0-40 cm of water and on the wet edge; closed belts")
add("SM_Reed_B", "lake reeds 95 cm",                      (0, 0, 0, 0, 40, 12), "SUA", "SM_ReedDead_B", 220, 40, 0.3, (0.9, 1))
add("SM_ReedDead_A", "reeds, straw, partly broken",       (0, 0, 0, 0, 0, 0), "W", "", 250, 40, 0.3)
add("SM_ReedDead_B", "reeds, straw, low",                 (0, 0, 0, 0, 0, 0), "W", "", 220, 40, 0.3)
add("SM_Yarrow_A", "white yarrow 55 cm",                  (0, 0.3, 9, 4, 2, 3), "SUA", "", 70, 25, 0.9, shadow=0, note="flowers close with Bloom")
add("SM_Yarrow_B", "white yarrow 40 cm",                  (0, 0.4, 11, 4, 2, 3), "SUA", "", 60, 25, 0.9, shadow=0)
add("SM_Lupine_A", "purple lupine 75 cm, four spikes",    (0, 0.2, 7, 5, 1, 2), "SU", "", 100, 28, 0.9, note="drifts of 20-60")
add("SM_Lupine_B", "purple lupine 50 cm, two spikes",     (0, 0.2, 8, 5, 1, 2), "SU", "", 80, 25, 0.9)
add("SM_Buttercup_A", "yellow buttercup 35 cm",           (0, 1, 16, 7, 4, 4), "SU", "", 50, 20, 0.9, shadow=0)
add("SM_Buttercup_B", "yellow buttercup 22 cm",           (0, 1, 14, 7, 4, 4), "SU", "", 45, 18, 0.9, shadow=0)
add("SM_Daisy_A", "small daisies 18 cm",                  (0, 0.5, 9, 4, 2, 2), "SU", "", 40, 15, 0.9, shadow=0)
add("SM_Clover_A", "clover patch 35 cm",                  (0, 2, 10, 6, 5, 3), "SUA", "", 35, 12, 0.9, align=0.8, shadow=0)
add("SM_Herb_A", "plantain rosette",                      (0, 3, 6, 4, 3, 4), "SUA", "", 35, 12, 0.9, align=0.7, shadow=0)
add("SM_Herb_B", "wild strawberry",                       (1, 4, 5, 6, 2, 2), "SUA", "", 35, 12, 0.9, align=0.7, shadow=0)
add("SM_Herb_C", "violet leaves",                         (4, 5, 1, 5, 2, 1), "SUA", "", 35, 12, 0.9, align=0.7, shadow=0)
add("SM_Sward_A", "closed meadow grass, 1.8 m patch, straw heads", (0, 0, 40, 15, 4, 9), "SUA", "SM_SwardDead_A", 190, 32, 0.9, scale=(0.8, 1.15), align=0.7, note="open country: Open() in DinoScatter.cpp; leans toward +X")
add("SM_Sward_B", "closed meadow grass, leafy, green",        (0, 4, 30, 38, 14, 20), "SUA", "SM_SwardDead_A", 190, 32, 0.9, scale=(0.8, 1.15), align=0.7)
add("SM_Sward_C", "fine dry fescue with pale heads",          (0, 0, 26, 14, 4, 15), "SUA", "SM_SwardDead_A", 190, 32, 1.0, scale=(0.8, 1.2), align=0.7)
add("SM_Sward_D", "low grass with clover and strawberry",     (0, 8, 14, 38, 14, 10), "SUA", "SM_SwardDead_B", 120, 25, 1.0, scale=(0.8, 1.2), align=0.8)
add("SM_SwardDead_A", "straw, laid over, with old heads",     (0, 0, 0, 0, 0.01, 0), "W", "", 160, 28, 0.9, shadow=0)
add("SM_SwardDead_B", "straw, low",                           (0, 0, 0, 0, 0, 0), "W", "", 110, 25, 0.9, shadow=0)
add("SM_Turf_A", "short grass 15 cm with clover, 1.4 m",      (0, 30, 3, 8, 12, 5), "SUA", "SM_TurfDead_A", 70, 12, 1.0, scale=(0.8, 1.2), align=0.95, shadow=0)
add("SM_Turf_B", "short grass 25 cm with herbs, 1.4 m",       (0, 26, 5, 22, 18, 9), "SUA", "SM_TurfDead_A", 90, 16, 1.1, scale=(0.8, 1.25), align=0.9)
add("SM_TurfDead_A", "short straw",                           (0, 0, 0, 0, 0, 0), "W", "", 70, 12, 1.0, shadow=0)
add("SM_Umbel_A", "cow parsnip 90 cm, white umbels",          (0, 0.2, 5, 3, 1, 1.5), "SU", "", 150, 30, 0.9, shadow=0, note="groups of 3-9 in the meadow")
add("SM_Umbel_B", "cow parsnip 60 cm",                        (0, 0.2, 6, 4, 1.5, 1.5), "SU", "", 130, 28, 0.9, shadow=0)
add("SM_AspenLeaf_A", "one fallen aspen leaf",            (0, 0, 0, 0, 0, 0), "AW", "", 20, 0, 2.0, align=1.0, shadow=0, note="for logs, stones, camp table; use the groups on the ground")
add("SM_AspenLeaves_A", "fallen aspen leaves, 80 cm",     (0.5, 3, 2, 60, 3, 3), "AW", "", 45, 0, 1.2, align=1.0, shadow=0, note="number of instances follows EnvMisc.FallenLeaves near aspens")
add("SM_AspenLeaves_B", "fallen aspen leaves, loose",     (0.5, 4, 3, 50, 4, 4), "AW", "", 45, 0, 1.2, align=1.0, shadow=0)
add("SM_BrownLeaves_A", "old brown leaves, 70 cm",        (6, 8, 0.5, 15, 4, 2), "SUAW", "", 35, 0, 1.2, align=1.0, shadow=0)
add("SM_Litter_A", "fir needles and twigs, 80 cm",        (45, 35, 0, 5, 8, 0), "SUAW", "", 30, 0, 1.2, align=1.0, shadow=0, note="under conifers and on the trail")
add("SM_Litter_B", "twigs and bark crumbs, 80 cm",        (25, 25, 0, 8, 6, 1), "SUAW", "", 35, 0, 1.2, align=1.0, shadow=0)
add("SM_Cone_A", "Douglas fir cone",                      (12, 8, 0, 0.5, 2, 0), "SUAW", "", 25, 0, 1.0, align=1.0, shadow=0)
add("SM_ConeGroup_A", "five cones, 60 cm",                (3, 1.5, 0, 0, 0.3, 0), "SUAW", "", 30, 0, 1.0, align=1.0, shadow=0)
add("SM_DeadBranch_A", "dead branch 1.8 m, forked",       (2.0, 1.2, 0, 0.8, 1.2, 0.8), "SUAW", "", 110, 0, 1.0, align=1.0)
add("SM_DeadBranch_B", "dead branch 1.1 m",               (3.0, 2.0, 0, 1.0, 1.5, 0.8), "SUAW", "", 80, 0, 1.0, align=1.0)
add("SM_DeadBranch_C", "thin fir twig 0.6 m",             (6.0, 5.0, 0, 1.5, 1.5, 0.5), "SUAW", "", 50, 0, 1.0, align=1.0, shadow=0)


def main():
    stats = HERE.parent / "build" / "understory" / "stats.json"
    st = json.loads(stats.read_text()) if stats.exists() else {}
    for p in P:
        p.update(st.get(p["name"], {}))
    (HERE / "catalog.json").write_text(json.dumps({"habitats": HAB, "density_unit": "instances per 100 m2", "plants": P}, indent=1), encoding="utf-8")
    rows = ["| Asset in /Game/Foliage/Under | Plant | Size W x H cm | Triangles | " + " | ".join(HAB) + " | Seasons | Winter mesh | Cull m | WPO m | Slope | Wetness | Shadow |",
            "|" + "---|" * (11 + len(HAB))]
    for p in P:
        size = f"{p['width_cm']:.0f} x {p['height_cm']:.0f}" if "width_cm" in p else "planned"
        rows.append(f"| {p['name']} | {p['plant']}{'; ' + p['note'] if p['note'] else ''} | {size} | {p.get('tris', '')} | "
                    + " | ".join(f"{v:g}" if v else "" for v in p["density"].values())
                    + f" | {p['seasons']} | {p['winter']} | {p['cull_m']} | {p['wpo_m']} | {p['max_slope']} | {p['wetness'][0]}-{p['wetness'][1]} | {'yes' if p['shadow'] else 'no'} |")
    doc = ROOT / "Docs/status/understory.md"
    a, b = "<!-- table -->", "<!-- /table -->"
    text = doc.read_text(encoding="utf-8") if doc.exists() else f"# Understory\n\n{a}\n{b}\n"
    i, j = text.index(a) + len(a), text.index(b)
    doc.write_text(text[:i] + "\n" + "\n".join(rows) + "\n" + text[j:], encoding="utf-8")
    print(len(P), "plants,", sum(1 for p in P if "tris" in p), "built")


if __name__ == "__main__":
    main()
