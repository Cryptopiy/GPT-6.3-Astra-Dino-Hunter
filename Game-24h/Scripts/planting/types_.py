"""Every kind of big thing the planter puts into the world. `h` nominal height (or length for lying things), `r` trunk / body radius at the ground, `c` crown radius, all metres at scale 1.
The mesh behind each name is chosen in Content/Data/scatter_types.json (swap there, not here)."""
T = {}


def add(cat, names, **k):
    for n in names.split(): T[n] = dict(cat=cat, **k)


# trees (Docs/briefs/trees.md)
add("tree", "fir_old_a fir_old_b fir_old_c", h=50, r=.85, c=5.0)            # closed forest form, bare lower trunk
add("tree", "cedar_old_a cedar_old_b", h=40, r=1.05, c=5.2)
add("tree", "fir_edge_a fir_edge_b fir_edge_c", h=28, r=.38, c=4.2)         # branches to the ground
add("tree", "fir_young_a fir_young_b fir_young_c fir_young_d", h=8, r=.10, c=1.8)
add("tree", "cedar_young_a", h=9, r=.12, c=2.1)
add("tree", "aspen_a aspen_b aspen_c aspen_d", h=16, r=.15, c=2.6)
add("tree", "snag_a snag_b snag_c", h=20, r=.40, c=.8)
add("small", "fir_sapling_a fir_sapling_b", h=1.4, r=.02, c=.5)
add("small", "aspen_sapling_a aspen_sapling_b", h=3, r=.03, c=.8)
add("small", "stump_a stump_b", h=1.6, r=.65, c=0)
add("shrub", "maple_a", h=3.8, r=.06, c=2.4)
add("shrub", "maple_b", h=2.2, r=.05, c=1.8)
add("shrub", "maple_c", h=3.2, r=.06, c=2.1)                                    # hazel
add("shrub", "willow_a", h=2.9, r=.06, c=2.4)
add("shrub", "willow_b", h=2.0, r=.05, c=1.6)
add("shrub", "willow_c", h=1.2, r=.04, c=.9)
# dead wood: lies along local X, origin at the thick end, on the ground line
add("log", "log_mossy_a", h=18, r=.55, c=0)
add("log", "log_mossy_b", h=13, r=.45, c=0)
add("log", "log_mossy_c", h=8.5, r=.38, c=0)
add("log", "log_rotten_a log_rotten_b log_rotten_c", h=4.0, r=.35, c=0)
add("log", "driftwood_a driftwood_b driftwood_c driftwood_d", h=6, r=.24, c=0)
add("log", "snag_forked", h=7, r=.20, c=0)
add("log", "branch_a branch_b branch_c branch_d branch_e branch_f", h=2.4, r=.04, c=0)
# stone: nominal size = diameter
add("rock", "boulder_a boulder_b boulder_c boulder_d boulder_e boulder_f", h=1.1, r=.8, c=0)
add("rock", "giant_a giant_b", h=4.2, r=2.7, c=0)
add("rock", "ledge_a ledge_b ledge_c ledge_d ledge_e", h=3.2, r=3.0, c=0)
add("rock", "stone_a stone_b stone_c stone_d stone_e stone_f", h=.22, r=.17, c=0)
add("rock", "cobble_a cobble_b cobble_c cobble_d", h=.18, r=.9, c=0)
# far slopes
add("far", "fir_far_a fir_far_b", h=30, r=.3, c=3.6)
NAMES = list(T)
IDX = {n: i for i, n in enumerate(NAMES)}


def group(prefix): return [n for n in NAMES if n.rsplit("_", 1)[0] == prefix or n == prefix]
