"""Astra jobs of the ground: surface scans and eye-level views that the game ground is compared with."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from blocks import SCENE, WORLD, NOLIFE, TEX, job, save, HERE

T, W = "References/textures/", "References/world/"
mine = ("moss", "forest_floor", "mud", "gravel", "rock_lichen", "cliff", "meadow_ground")
wave = [j for j in json.loads((HERE / "wave1.json").read_text(encoding="utf-8")) if Path(j["out"]).stem in mine]

VIEW = ("The photographer stands upright, eyes 1.6 m above the ground, and looks down and forward at about 30 degrees, so that bare ground "
        "fills the whole frame from half a metre in front of the boots at the bottom edge to about 10 metres away at the top edge. "
        "35 mm lens, everything sharp. The subject of the picture is the ground itself. ")

jobs = wave + [
    job(T + "river_cobbles.png", TEX + "Dry river bar, an area about 2.5 metres wide: tightly packed smooth water-worn cobbles and pebbles of very different "
        "sizes from 1 cm to 18 cm, mostly pale grey granite, some beige, slate blue and dark basalt, partly bedded in coarse grey sand, a few flat "
        "stones overlapping others.", ["Style/07.png"]),
    job(T + "river_sand.png", TEX + "Damp river silt and fine grey-beige sand at the water's edge, an area about 1.5 metres wide: soft low ripple marks, "
        "scattered tiny pebbles and a few small twigs and conifer needles, slightly darker damp patches.", ["Style/07.png"]),
    job(T + "moss_needles.png", TEX + "Moss carpet of an old conifer forest, an area about 1.2 metres wide: cushions of deep green and yellow-green feather "
        "moss broken by gaps with brown fir needles, small twigs, crumbs of rotten wood and tiny wood sorrel seedlings.", ["Style/02.png"]),
    job(T + "mud_needles.png", TEX + "Edge of a muddy forest game trail, an area about 1.5 metres wide: dark brown lumpy trodden damp mud with clods, many "
        "reddish-brown fir needles pressed into it, thin twigs, small half-buried grey pebbles, one or two decayed brown leaves.", ["Style/02.png"]),
    job(T + "aspen_litter.png", TEX + "Floor of an aspen grove in summer, an area about 1.5 metres wide: last year's flattened grey-brown aspen leaves, short "
        "sparse green grass blades, clover, thin twigs, bits of dark soil.", ["Style/03.png"]),
    job(T + "aspen_leaves.png", TEX + "Freshly fallen autumn aspen leaves, an area about 1 metre wide: many small round golden-yellow leaves, some orange, some "
        "with brown spots, several turned over showing pale undersides, overlapping loosely on dark soil and dry grass that shows in gaps between "
        "them.", ["Style/03.png"]),
    job(T + "straw_ground.png", TEX + "Mountain meadow ground in late autumn, an area about 2 metres wide: matted flattened dry straw-coloured grass, bleached stems "
        "lying in many directions, a few dull green blades, small gaps with dark soil.", ["Style/04.png"]),
    job(T + "snow_crust.png", TEX + "Untouched settled snow a day after snowfall, an area about 2 metres wide, in flat overcast light: soft shallow wind "
        "undulations, fine granular crystals, tiny pits, a few fir needles and one or two very small twigs. The snow is a light neutral grey-white "
        "with all its fine relief visible, not blown out to pure white.", ["Style/04.png"]),
    job(T + "snow_trampled.png", TEX + "Trodden snow on a game trail, an area about 2 metres wide, in flat overcast light: compressed lumpy snow with crumbled "
        "clods, icy flattened patches, some dirty brown mud showing through, fir needles.", ["Style/04.png"]),
    job(T + "scree.png", TEX + "Alpine scree slope, an area about 4 metres wide: angular broken grey granite and slate fragments from 2 cm to 40 cm, darker "
        "gravel between them, a little pale lichen.", ["Style/01.png"]),
    job(T + "canopy_far.png", TEX + "Dense old conifer forest photographed vertically from a high aircraft, an area about 150 metres wide: hundreds of dark green "
        "pointed fir crowns of different size seen exactly from above, a few lighter green broadleaf crowns, small very dark gaps between crowns.",
        ["Style/01.png"]),
    job(T + "alpine_heath.png", TEX + "Alpine slope above the tree line photographed vertically from an aircraft, an area about 100 metres wide: olive green and tan "
        "grass and low heath, grey rock outcrops, thin scree streaks, a few dwarf conifers.", ["Style/01.png"]),
    # Eye-level views for side by side comparison.
    job(W + "ground_trail.png", SCENE + VIEW + "A muddy game trail in the old conifer forest on a bright overcast summer morning after rain: dark brown damp trodden "
        "mud with soft clods, reddish fir needles pressed into it, small pebbles, thin twigs and a few surface roots; at both sides the mud passes "
        "through needle litter into green moss, small grass tufts and wood sorrel. " + NOLIFE, ["Style/02.png"]),
    job(W + "ground_gravel.png", SCENE + VIEW + "A dry gravel bar of the mountain river on an overcast summer day: rounded pale grey, beige and slate pebbles from "
        "1 to 10 cm, a few cobbles of 20 cm, coarse grey sand between them, patches of finer gravel, one piece of driftwood, a strip of clear shallow "
        "water at the very top edge. " + NOLIFE, ["Style/07.png", W + "river_summer.png"]),
    job(W + "ground_meadow.png", SCENE + VIEW + "A trodden place in the mountain meadow on a sunny summer day: short dense grass, clover, thin dry stems, small bare "
        "patches of dark crumbly soil with a few stones, taller grass only at the far edge. " + NOLIFE, ["Style/03.png", W + "meadow_summer.png"]),
    job(W + "ground_snow.png", SCENE + VIEW + "The same mountain reserve in early winter at a cold clear morning with low sun from the left: about 12 cm of settled "
        "snow with soft undulations, fine sparkle, brown grass stems and small stones poking through, one line of fresh three-toed dinosaur "
        "footprints, each 45 cm long, 10 cm deep, with crisp crumbled edges and blue shadow inside, crossing the frame. " + NOLIFE, ["Style/04.png"]),
    job(W + "ground_mud_rain.png", SCENE + VIEW + "A muddy forest trail during steady rain on a grey day: dark glossy mud, several irregular puddles with rain rings "
        "that reflect the pale sky and dark trunks, two deep three-toed dinosaur footprints 60 cm long filled with brown water, with pushed-up "
        "rims, wet needles and shiny pebbles, mossy edges. " + NOLIFE, ["Style/02.png", "Style/06.png"]),
]
save("ground", jobs)
