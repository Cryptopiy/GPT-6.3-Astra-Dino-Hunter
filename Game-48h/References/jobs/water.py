"""References and texture sources of the worker 'water': surfaces, marks, particles."""
from blocks import *

F = "References/fx/"
T = "References/textures/"
GRID = (
    "A square 1:1 effects sheet for a photorealistic game: exactly SIXTEEN separate photographs arranged in a perfectly regular grid of 4 columns "
    "and 4 rows, all cells the same size, every subject centred in its own cell, completely isolated, with a wide empty margin so that nothing ever "
    "touches or crosses a cell border. No grid lines, no frames, no text, no numbers, no watermark. All sixteen are clearly different variations. "
)
BLACK = "The background is absolutely pure black (0,0,0) everywhere, no floor, no glow, no gradient. "
BLUE = "The background is one perfectly flat pure saturated blue (0,0,255) everywhere like a chroma key, no shadows on it, no gradient, no blue light on the subjects. "
HEIGHT = (
    "A technical HEIGHT MAP, a pure greyscale displacement picture for 3D software, square 1:1, seen exactly from above. Brightness means only height: "
    "middle grey (50 percent) is the undisturbed flat mud, darker is deeper, lighter is raised. No lighting, no shading, no shadows, no highlights, no "
    "color, no water. Smooth continuous greyscale with fine natural crumbly detail. No text, no border. "
)

refs = [
    job(F + "wade_close.png", SCENE + WORLD + "Close telephoto photograph at the height of the water surface: the legs of one walking Triceratops wade "
        "through a clear shallow river, water up to the middle of the shins, only the lower legs, the belly line and the water are visible. A thin curved sheet of "
        "water and hundreds of fine sharp bright droplets rise from the front foot that has just broken the surface, white turbulent foam around the shins, a bow "
        "wave in front and expanding ring waves and a V-shaped wake behind, wet shining dark skin above the water line, gravel bed visible through the clear "
        "water, low warm evening back-light, real scale and weight, fast shutter.", ["Style/03.png"], after=[]),
    job(F + "ice_margin.png", SCENE + WORLD + "Close view from human eye height down to the shore of the frozen margin of the same lake in early winter at blue "
        "dusk: a thin translucent grey-blue ice sheet, two centimetres thick, a few metres wide along the shore, with an irregular scalloped and angular broken "
        "outer edge, white frosted rims, fine long curved cracks and trapped white bubbles, dark lake bed stones faintly visible through the ice, thin wind-blown "
        "snow dust lying in streaks on the ice, open black mirror-calm water beyond with the reflection of firs and rosy peaks, a few snow-capped stones frozen in. "
        + NOLIFE, ["Style/04.png"], after=[]),
    job(F + "stream_forest.png", SCENE + WORLD + "A small clear forest stream about two metres wide in the old dark forest: shallow water 10 to 25 cm deep flows "
        "around mossy round stones, visible brown pebbles, needles and leaves on the bottom, little smooth tongues of water and narrow white foam lines behind "
        "the stones, broken reflections of the bright sky between the crowns, wet dark stone rims, ferns and moss on the banks, view from human eye height along the "
        "stream. " + NOLIFE, ["Style/02.png", "References/world/oldforest_day.png"], after=[]),
    job(F + "shore_close.png", SCENE + WORLD + "Close view from human eye height down to the calm shore of the same glacial lake in clear morning light: water edge "
        "with a thin bright contact line, a band of dark wet gravel 30 cm wide next to pale dry gravel, very small lapping ripples, clear greenish water with round "
        "stones on the bottom getting slowly deeper and darker, soft caustic light net on the stones, reflection of the sky farther out. " + NOLIFE,
        ["References/world/river_summer.png"], after=[]),
    job(F + "bullet_water.png", SCENE + WORLD + "High-speed photograph of a rifle bullet hitting the calm surface of the same lake, 15 metres away, seen from human "
        "eye height: one narrow vertical column of white water 1.2 metres high breaking up into fine droplets, a small crown at its base, the first two ring waves on "
        "the mirror surface, soft mist drifting off. " + NOLIFE, ["Style/01.png"], after=[]),
    job(F + "run_dust.png", SCENE + WORLD + "Telephoto photograph near the ground: the feet of three slender ostrich-like dinosaurs (Gallimimus) running over a dry "
        "gravel bar and short dry grass, low side light, small natural puffs of pale dust hang behind each foot strike, thrown pebbles, torn grass and small clods of soil "
        "in the air, legs only from the knee down. No people.", ["Style/07.png"], after=[]),
    job(F + "blood_trail.png", SCENE + WORLD + "Close view from human eye height down at a forest floor: a sparse realistic blood trail of a wounded large animal, a "
        "few dark red drops 1 to 3 cm wide on fallen leaves, on green fern leaves and moss, one smeared stain on a grass tuft, tiny satellite droplets, one three-toed "
        "footprint beside it. Documentary hunting guide picture, restrained, no gore. " + NOLIFE, ["Style/02.png"], after=[]),
    job(F + "snow_tracks.png", SCENE + WORLD + "Close view from human eye height down at fresh tracks in 10 cm deep snow on a forest path at a winter morning: big "
        "three-toed theropod prints 80 cm long with crisp walls and crumbled snow rims, crossed by the boot prints of a hunter, blue shadows inside the prints, a "
        "few dark needles and leaves pressed into the bottom. " + NOLIFE, ["Style/02.png", "Style/04.png"], after=[]),
]

tex = [
    job(T + "river_foam.png", TEX + "Thin white foam floating on fast clear river water, isolated on absolutely pure black: lace-like net of white bubbles, stretched torn "
        "holes of many sizes, dense creamy patches next to thin threads and single bubbles, area about 2 metres wide. Only white and grey on black.", []),
    job(T + "lake_ice.png", TEX + "Thin clear dark lake ice seen from above, area about 3 metres wide: smooth dark blue-grey translucent ice with fine long white curved "
        "cracks, some feathery fracture planes, clouds of tiny trapped white bubbles, faint frost, a little wind-blown snow dust in soft streaks.", []),
    job(T + "blood_sheet.png", GRID + "Subject: dark red venous blood stains of an animal on a surface seen exactly from above: rows 1 and 2: single round drops with "
        "small spikes and tiny satellite droplets, some oval and slanted; row 3: groups of small drops; row 4: smears and wiped streaks with thinner edges. Realistic "
        "blood, semi-transparent brownish edges. The background is absolutely pure white (255,255,255), no shadows.", []),
    job(T + "splash_sheet.png", GRID + BLACK + "Subject: frozen high-speed photographs of clear water splashes, white and transparent water, side view, lit evenly from "
        "behind: row 1: thin curved water sheets breaking into droplets, leaning to the right; row 2: small upright crown splashes with fingers; row 3: narrow rising "
        "columns and jets breaking into drops; row 4: loose clouds of many fine sharp droplets.", []),
    job(T + "drops_sheet.png", GRID + BLACK + "Subject: single small groups of flying water droplets photographed with a macro lens and a very short exposure, every drop a "
        "transparent bead or a stretched ligament with one bright highlight and a thin bright rim; each cell holds 3 to 9 drops of different sizes.", []),
    job(T + "dust_sheet.png", GRID + BLACK + "Subject: soft natural puffs of fine pale grey dust hanging in air, photographed in even light, neutral white-grey color, thin "
        "semi-transparent wispy edges, irregular billowing inner structure, no hard outline, never looking like a cartoon cloud.", []),
    job(T + "smoke_sheet.png", GRID + BLACK + "Subject: thin wisps of white rifle muzzle smoke and fine mist, long delicate curling veils and faint torn filaments, very "
        "transparent, no dense clouds.", []),
    job(T + "debris_sheet.png", GRID + BLUE + "Subject, exactly one or a few small pieces per cell in even daylight: row 1: crumbly clods of dark brown wet soil; row 2: "
        "torn tufts of green and straw-yellow grass with a little soil; row 3: pale fresh splinters and torn fibres of conifer wood and bark flakes; row 4: angular chips of "
        "grey granite and small round pebbles.", []),
    job(T + "leaves_sheet.png", GRID + BLUE + "Subject, exactly one leaf or seed per cell seen flat from above in even daylight: row 1: four golden yellow quaking aspen leaves "
        "with fine teeth and short stems; row 2: four orange-brown and speckled birch and aspen leaves; row 3: four fresh green leaves of aspen, willow and birch; row 4: a "
        "dry brown conifer needle bundle, a fluffy white willow seed, a winged maple-like seed, a small curled brown leaf.", []),
    job(T + "track_rex_h.png", HEIGHT + "Subject: one deep fresh footprint of a large Tyrannosaurus in soft mud, filling 85 percent of the frame, toes pointing UP: three "
        "thick separate toes, the middle one longest, each ending in a narrow deep claw slot, separate toe pads, a rounded narrow heel, steep walls, raised crumbled "
        "pushed-up rims around the toes and between them.", ["Style/02.png"], after=[]),
    job(T + "track_trike_h.png", HEIGHT + "Subject: one deep fresh hind footprint of a large Triceratops in soft mud, filling 80 percent of the frame, toes pointing UP: broad "
        "rounded pad, slightly wider than long, with four short blunt rounded hoof marks along the front edge, evenly pressed sole with wrinkles, raised crumbled rim.",
        ["References/dinos/triceratops/tracks.png"]),
    job(T + "track_boot_h.png", HEIGHT + "Subject: one fresh print of a LEFT hunting boot in soft mud, filling 90 percent of the frame height, toe pointing UP: lugged rubber "
        "sole pattern with chevron and square lugs, separate heel block, narrow waist, slightly raised soft rim.", []),
]
save("water", refs + tex)
