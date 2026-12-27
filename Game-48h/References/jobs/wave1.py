"""First wave: the hero animal, the rifle, the key plants and the key places."""
from blocks import *

D = "References/dinos/triceratops/"
R = "References/rifle/"
P = "References/plants/"
W = "References/world/"
S = "References/dinos/triceratops/side.png"

TRIKE = (
    "An adult Triceratops horridus, 8.5 m long, about 3 m high at the hips, 7 to 8 tonnes, exactly the same individual design as in the "
    "attached picture: wet-earth slate-brown hide, heavy barrel body, hips slightly higher than the shoulders, short thick "
    "tapering tail carried clear of the ground, one single solid bony frill that is broad and rounded with muted russet and "
    "ochre tones, darker mottling and a rim of small blunt triangular knobs, two very long forward-curving ivory brow horns with "
    "darker rough bases, one short thick nose horn, a deep narrow parrot-like horny beak, fleshy cheeks, a small dark brown "
    "eye under a rough brow. Columnar hind legs with four short hoofed toes, slightly flexed stout forelegs with three "
    "hoofed weight-bearing toes and two small outer digits. Hide of large irregular polygonal scales with scattered bigger "
    "conical feature scales, deep skin folds at the neck, shoulder, elbow, flank and knee. A believable living animal, "
    "scientifically accurate, no monster styling. "
)

trike = [
    job(S, SHEET + TRIKE + "Strict side view, exact profile of the LEFT side, snout pointing LEFT, tail tip RIGHT. Relaxed neutral "
        "standing pose, all four legs vertical and separated so that each one is fully visible, feet flat on the same level, head "
        "level looking straight ahead, mouth closed, tail straight back. The whole animal with the complete tail tip, horns and feet is visible.",
        ["References/src/style03_trike.png"]),
    job(D + "front.png", SHEET + TRIKE + "Strict FRONT view of the same animal from the attached side view, camera exactly on the body axis at "
        "chest height, head level looking straight into the camera, both brow horns, the round frill as a full disc behind the face, "
        "shoulders, belly and all visible legs. Perfectly symmetric standing pose, feet flat.", [S]),
    job(D + "back.png", SHEET + TRIKE + "Strict REAR view of the same animal from the attached side view, camera exactly behind the animal on "
        "the body axis at hip height, tail pointing toward the camera and slightly lowered, both hind legs, wide hips, the back of the frill "
        "above the spine. Perfectly symmetric standing pose, feet flat.", [S]),
    job(D + "top.png", SHEET + TRIKE + "Strict TOP view from directly above of the same animal from the attached side view, snout pointing LEFT, "
        "tail pointing RIGHT, spine perfectly straight and horizontal in the frame. The outline of the frill, the brow horns, the shoulders, the broad "
        "rib cage, the hips and the tapering tail are clearly readable, showing the back skin pattern.", [S]),
    job(D + "head_side.png", SHEET + TRIKE + "Close-up of ONLY the head, frill and the beginning of the neck of the same animal from the attached "
        "side view. Exact LEFT profile, snout LEFT, filling the frame. Every scale, wrinkle around the eye, nostril, the seam between horny beak and "
        "skin, the cheek fold, growth rings on the horns, blood vessel grooves and knobs on the frill are visible. Mouth closed.", [S]),
    job(D + "head_front.png", SHEET + TRIKE + "Close-up of ONLY the head and frill of the same animal from the attached pictures, exact FRONT view, "
        "symmetric, looking straight into the camera, filling the frame. Beak, nostrils, nose horn, both eyes, both brow horns foreshortened "
        "toward the camera, the full frill disc with its color pattern.", [S, D + "head_side.png"]),
    job(D + "head_34.png", SHEET + TRIKE + "Close-up portrait of ONLY the head and frill of the same animal from the attached pictures, three-quarter "
        "front view from the left at eye level, filling the frame, mouth closed.", [S, D + "head_side.png"]),
    job(D + "frill_back.png", SHEET + TRIKE + "Close-up of the BACK of the frill, the nape and the shoulders of the same animal from the attached "
        "pictures, seen from behind and slightly above, showing the thick scaly skin of the back side of the frill, the neck muscles, folds and "
        "the brow horns beyond.", [S, D + "head_side.png"]),
    job(D + "feet.png", SHEET + TRIKE + "Close-up of ONLY the lower legs and feet of the same animal from the attached side view standing on flat grey "
        "ground: on the left one front foot, on the right one hind foot, three-quarter front view, hooves, toe pads, ankle folds, big worn "
        "scales, dried mud between the toes.", [S]),
    job(D + "eye.png", SHEET + TRIKE + "Macro photograph of the left eye of the same animal from the attached head close-up: a dark brown wet eye with "
        "a horizontal oval pupil and a soft sky reflection, thick wrinkled eyelids with small granular scales, a heavy rough brow, tear moisture.",
        [D + "head_side.png"]),
    job("References/textures/trike_skin_flank.png", TEX + "Living hide of a Triceratops flank, an area about 1 metre wide: irregular rounded polygonal "
        "scales 2 to 5 cm wide fitted together like cracked mud, thin darker grooves between them, scattered bigger 8 cm rosettes with a low "
        "conical centre, fine secondary wrinkles, slate-brown and grey-umber color with faint ochre dust in the grooves.", [D + "head_side.png"]),
    job("References/textures/trike_skin_belly.png", TEX + "Living hide of a Triceratops belly and inner leg, an area about 1 metre wide: small soft "
        "rounded pebble scales 0.5 to 1.5 cm, crossed by long soft parallel wrinkles and folds, paler warm grey-beige color.", [D + "head_side.png"]),
    job(D + "juvenile_side.png", SHEET + "A juvenile Triceratops about 3.5 m long of the same species and herd as the adult in the attached picture, "
        "strict LEFT side view, snout LEFT, neutral standing pose. Shorter face, bigger eye, short stubby upward brow horns, small frill with "
        "pronounced triangular rim knobs, slimmer body, softer skin, a little lighter color.", [S]),
    job(D + "old_bull_side.png", SHEET + TRIKE + "A color and age variation of the same species for the herd: an OLD BULL, strict LEFT side view, "
        "snout LEFT, neutral standing pose, one brow horn tip broken and worn, old healed scars across the frill and shoulder, notched frill "
        "rim, darker almost charcoal hide, deep brick red blush on the frill with two darker eye-like patches.", [S]),
    job(D + "charge.png", SCENE + WORLD + TRIKE + "The same animal charges straight at the viewer over a gravel bar and short grass, three-quarter "
        "front view from human eye height 1.6 m, 12 metres away. Head lowered so that both brow horns point forward, one foreleg striking the "
        "ground, hind legs driving, dust, pebbles and torn grass flying, muscles and skin folds in motion, late afternoon light, dark firs behind. "
        "Real weight, no roar. No people, no weapon.", [S, D + "head_34.png", "Style/03.png"]),
    job(D + "dead.png", SCENE + WORLD + TRIKE + "The same animal lies dead on its side on a grassy river bank, peaceful and respectful trophy scene without "
        "gore: legs relaxed and slightly bent, heavy belly resting on the ground, head turned with one horn dug into the turf, eye half closed, "
        "grass crushed around the body, one small dark wound behind the shoulder with a thin line of blood. Seen from 7 metres at human eye "
        "height, soft overcast evening light. No people, no weapon.", [S, "Style/03.png"]),
    job(D + "tracks.png", SCENE + WORLD + "Close view of a fresh trackway of a Triceratops on a wet muddy river bank, camera 1 metre above the ground "
        "looking down at 45 degrees: a broad hind footprint about 55 cm wide with four blunt rounded hoof marks, and in front of it a smaller "
        "crescent-shaped front footprint with three blunt hoof marks, deep compressed mud, raised crumbly rims, a little water inside, crushed grass, "
        "small pebbles, soft overcast light. " + NOLIFE, ["Style/02.png"]),
]

RIFLE = (
    "The same classic bolt-action sporting rifle as in the attached pictures: dark honey walnut stock with subtle tiger-stripe figure, a raised "
    "comb and a small cheek transition, fine diamond checkering panels on the pistol grip and on the fore-end, a thin black rubber butt pad, satin deep "
    "charcoal blued steel receiver and tapered barrel with a small hooded front sight, a matte black telescopic sight on two low rings with one "
    "adjustment turret on top and one on the right side, one thin brass line around the eyepiece bell, a bolt handle with a round black knob on the "
    "RIGHT side of the receiver behind the rear scope ring, a slim steel trigger guard, unbranded. "
)
rifle = [
    job(R + "right.png", SHEET + RIFLE + "Strict side view of the RIGHT side of the complete rifle, perfectly horizontal, butt on the LEFT and muzzle on "
        "the RIGHT, bolt closed with the handle turned down, unloaded, as in an auction catalogue photograph. The complete silhouette from the "
        "butt pad to the muzzle fills the width.", ["Style/08.png"]),
    job(R + "left.png", SHEET + RIFLE + "Strict side view of the LEFT side of the complete rifle, perfectly horizontal, muzzle on the LEFT and butt on the "
        "RIGHT, as in an auction catalogue photograph. On this side the receiver is a smooth plain wall and no bolt handle is visible at all.",
        ["Style/08.png", "Style/01.png", R + "right.png"]),
    job(R + "top.png", SHEET + RIFLE + "Strict TOP view from directly above of the complete rifle, perfectly horizontal, butt on the LEFT and muzzle on the "
        "RIGHT, showing the scope tube, turret, rings, the slim stock width, the comb and the bolt handle projecting to the right side of the rifle "
        "(toward the bottom of the frame).", ["Style/08.png", R + "right.png"]),
    job(R + "receiver_right.png", SHEET + RIFLE + "Catalogue close-up of the middle of the RIGHT side: pistol grip checkering, trigger guard, closed bolt "
        "handle with the round knob, receiver, bolt shroud, rear scope ring and the eyepiece half of the scope. Tiny screws, machining marks, worn "
        "edges with bright steel, oil sheen, wood pores.", ["Style/08.png", "Style/09.png", R + "right.png"]),
    job(R + "scope.png", SHEET + RIFLE + "Catalogue close-up of ONLY the telescopic sight on its two rings, three-quarter view from the right and slightly "
        "behind: eyepiece with dark coated glass and the thin brass line, knurled magnification ring, tube, turrets with fine knurling, objective bell.",
        ["Style/08.png", "Style/09.png"]),
    job(R + "foreend.png", SHEET + RIFLE + "Catalogue close-up of the fore-end of the RIGHT side: checkering panel with a pointed border, barrel channel, "
        "barrel, rounded fore-end tip, sling stud, then the muzzle with the small hooded front sight farther right.", ["Style/08.png", R + "right.png"]),
    job(R + "cartridge.png", SHEET + "Three identical large hunting rifle cartridges standing and lying side by side, plain polished brass case with "
        "light tarnish, bottleneck shape, copper jacketed bullet with a small soft lead tip, and one empty fired brass case with a sooty "
        "neck. Unbranded, macro photograph.", []),
    job(R + "gloves.png", SHEET + "The same pair of worn tobacco-brown fitted leather gloves as in the attached pictures, one shown from the back of the "
        "hand and one from the palm side, fingers slightly apart, natural creases at the joints, fine stitched seams, darker "
        "worn fingertips, short cuff.", ["Style/08.png", "Style/09.png"]),
    job(R + "sleeve.png", SHEET + "One forearm of the same moss-green waxed cotton hunting jacket as in the attached pictures wearing the same worn brown "
        "leather glove, relaxed half-open right hand, side view, sleeve with a buttoned cuff tab, waxed folds, stitched seams, faded edges.",
        ["Style/01.png", "Style/09.png"]),
    job(R + "fp_idle_right.png", SCENE + WORLD + RIFLE + "First-person view of the hunter walking slowly in the forest, 1.6 m eye height: the rifle is "
        "carried low and diagonal across the lower right third, the left gloved hand supports the fore-end, the right gloved hand holds the pistol "
        "grip with the index finger straight along the side of the stock, both forearms in moss-green waxed sleeves. The centre of the picture is open. "
        "No animals.", ["Style/01.png", "Style/08.png"]),
    job(R + "fp_reload.png", SCENE + WORLD + RIFLE + "First-person view in quiet morning light: the hunter tilts the rifle slightly, muzzle to the upper "
        "left, the left gloved hand holds the fore-end, and the right gloved hand holds one brass cartridge between thumb and two fingers just above "
        "the open action. Calm careful handling, all fingers anatomically correct. No animals.", ["Style/09.png", "Style/01.png"]),
    job("References/textures/walnut.png", TEX + "Oiled dark honey walnut gunstock wood with subtle tiger-stripe figure across the grain, fine open pores, long "
        "flowing grain running horizontally, warm brown with darker streaks, an area about 40 cm wide.", ["Style/08.png"]),
    job("References/textures/leather.png", TEX + "Worn tobacco-brown glove leather, fine natural grain, soft creases, slightly darker oily patches and paler "
        "rubbed spots, an area about 15 cm wide, no seams.", ["Style/09.png"]),
    job("References/textures/waxed_cotton.png", TEX + "Moss-green waxed cotton canvas of an old hunting jacket, fine tight weave, faint rubbed paler crease "
        "lines and slightly darker waxy patches, an area about 30 cm wide, no seams.", ["Style/09.png"]),
]

plants = [
    job(P + "fir_full.png", SHEET + "One complete mature Douglas fir tree about 40 metres tall, seen exactly from the side from far away, whole tree "
        "from the root flare to the tip: a tall straight trunk, the lower third with dead twigs and a few drooping boughs, a dense irregular layered "
        "conical crown with drooping branchlets, visible gaps between boughs, deep green needles.", ["Style/03.png"]),
    job(P + "fir_branch.png", SHEET + "One Douglas fir bough about 2 metres long lying flat, seen from directly above: central woody stem, alternate side "
        "branchlets forming a flat fan, dense soft needles 2 to 3 cm long around every twig, slightly lighter fresh tips.", ["Style/01.png"]),
    job(P + "fir_branch_side.png", SHEET + "The same Douglas fir bough about 2 metres long seen exactly from the side as it hangs on the tree: a gently "
        "arching stem, branchlets drooping below it, dense needles.", [P + "fir_branch.png"]),
    job(P + "fir_young.png", SHEET + "One young Douglas fir sapling about 2.5 metres tall, whole plant from the side, airy whorls of branches, soft bright "
        "green needles.", ["Style/01.png"]),
    job(P + "cedar_trunk.png", SHEET + "The lower 5 metres of one old western red cedar trunk with a wide fluted and buttressed base, long vertical fibrous "
        "strips of red-brown and grey bark, patches of vivid moss climbing from the roots, exposed roots.", ["Style/02.png", "Style/05.png"]),
    job(P + "cedar_branch.png", SHEET + "One western red cedar bough about 1.5 metres long seen from directly above: flat drooping lace-like sprays of tiny "
        "overlapping scale leaves, fresh green.", ["Style/02.png"]),
    job(P + "aspen_summer.png", SHEET + "One complete quaking aspen tree about 16 metres tall in summer, whole tree from the side: slim straight white trunk "
        "with black knots and scars, narrow open rounded crown, small round fluttering light green leaves.", ["Style/01.png", "Style/03.png"]),
    job(P + "aspen_autumn.png", SHEET + "The same quaking aspen tree in mid October, whole tree from the side, identical trunk and crown, all leaves "
        "brilliant golden yellow with a few orange ones, slightly thinner crown.", [P + "aspen_summer.png", "Style/03.png"]),
    job(P + "sword_fern.png", SHEET + "One western sword fern plant about 1 metre wide, whole plant seen from the side and slightly above, a symmetrical fountain "
        "of about 25 long arching once-pinnate fronds with narrow serrated leaflets, deep green, some older fronds lying low and brownish.",
        ["Style/02.png", "Style/01.png"]),
    job(P + "sword_fern_frond.png", SHEET + "One single western sword fern frond about 90 cm long lying perfectly flat, seen from directly above, stem on the "
        "left and tip on the right, all pairs of serrated leaflets visible.", ["Style/02.png"]),
    job(P + "bracken.png", SHEET + "One lady fern or bracken plant about 80 cm tall with broad triangular finely divided lacy fronds, whole plant from the side, "
        "fresh yellow-green.", ["Style/01.png"]),
    job(P + "shrub.png", SHEET + "One airy understory deciduous shrub about 1.6 m tall, similar to red huckleberry and young vine maple, thin branching "
        "stems, sparse layered oval bright green leaves, whole plant from the side.", ["Style/02.png"]),
    job(P + "grass_clumps.png", SHEET + "Four different clumps of wild grass standing next to each other with clear gaps, seen from the side: a fresh "
        "green sedge clump 40 cm high, a tall meadow grass with feathery seed heads 90 cm high, a dry golden bunch grass 70 cm high, and "
        "green lake reeds 100 cm high.", ["Style/01.png", "Style/03.png"]),
    job(P + "groundcover.png", SHEET + "Five small forest floor plants next to each other with clear gaps, seen from the side and slightly above: wood sorrel "
        "with three-part leaves and tiny white flowers, a young fern crozier, a small bunchberry, a cushion of bright green moss, and a tuft of short grass.",
        ["Style/02.png"]),
    job(P + "log_moss.png", SHEET + "One fallen rotten conifer log about 3 metres long and 45 cm thick, side view, splintered broken end, peeling bark, "
        "reddish decayed wood, thick cushions of vivid moss on top, a few small ferns growing on it.", ["Style/02.png", "Style/06.png"]),
    job(P + "snag.png", SHEET + "One silvery weathered fallen dead tree branch about 4 metres long with forked bare limbs, bleached grey driftwood "
        "surface with long cracks, side view.", ["Style/01.png"]),
    job("References/textures/bark_fir.png", TEX + "Bark of an old Douglas fir, an area about 1 metre wide, trunk direction vertical: thick deeply furrowed "
        "corky plates, grey-brown with reddish brown fissures, small patches of pale lichen.", ["Style/01.png"]),
    job("References/textures/bark_cedar.png", TEX + "Bark of an old western red cedar, an area about 1 metre wide, trunk direction vertical: long narrow "
        "fibrous interlacing vertical strips, reddish brown and grey, thin moss in the grooves.", ["Style/02.png"]),
    job("References/textures/bark_aspen.png", TEX + "Bark of a quaking aspen, an area about 50 cm wide, trunk direction vertical: smooth chalky white and pale "
        "greenish cream bark with thin horizontal lenticels, a few black knots and rough black scars.", ["Style/01.png"]),
    job("References/textures/moss.png", TEX + "Dense vivid forest moss, an area about 40 cm wide: soft yellow-green and deep green feathery moss with "
        "tiny darker gaps and a few fallen brown needles.", ["Style/02.png"]),
    job("References/textures/forest_floor.png", TEX + "Old conifer forest floor, an area about 2 metres wide: brown fir needles, small twigs, crumbs of bark, a few "
        "decaying leaves, dark humus, tiny bits of moss.", ["Style/02.png"]),
    job("References/textures/mud.png", TEX + "Wet dark brown trail mud, an area about 2 metres wide: smooth compressed mud, small crumbs, embedded "
        "pebbles, a few needles and roots, damp but without puddles.", ["Style/02.png"]),
    job("References/textures/gravel.png", TEX + "River gravel bar, an area about 1.5 metres wide: rounded grey, beige and slate pebbles from 1 to 8 cm, coarse "
        "sand between them.", ["Style/07.png"]),
    job("References/textures/rock_lichen.png", TEX + "Surface of a grey glacial granite boulder, an area about 1 metre wide: fine crystalline grain, shallow "
        "cracks, patches of pale grey and mustard lichen, faint dark water stains.", ["Style/01.png", "Style/02.png"]),
    job("References/textures/cliff.png", TEX + "Alpine grey mountain rock wall, an area about 30 metres wide: fractured angular strata, vertical cracks, ledges, "
        "lighter and darker grey bands.", ["Style/01.png"]),
    job("References/textures/meadow_ground.png", TEX + "Ground of a mountain meadow seen from directly above, an area about 2 metres wide: short dense green "
        "grass and clover, thin dry stems, tiny gaps with dark soil.", ["Style/03.png"]),
]

world = [
    job(W + "oldforest_day.png", SCENE + WORLD + "Eye-level view 1.6 m inside the old closed-canopy forest on a summer morning, standing on a narrow muddy "
        "game trail that winds between huge mossy cedar and fir trunks. Layered undergrowth of sword ferns, huckleberry shrubs, wood sorrel, moss-covered "
        "fallen logs and boulders, a small clear stream crossing on the right, thin shafts of warm sunlight through light mist, dark cool depth between "
        "trunks, no sky visible except tiny bright gaps. " + NOLIFE, ["Style/02.png", "Style/06.png"]),
    job(W + "aspen_autumn.png", SCENE + WORLD + "Eye-level view 1.6 m on an open aspen slope in October: dozens of slim white trunks with golden crowns, "
        "yellow leaves drifting and covering the grass, rust-colored bracken, scattered dark firs, boulders, the lake and the twin peaks far below through "
        "the trunks, clear low afternoon sun from behind the trees making the leaves glow. " + NOLIFE, ["Style/03.png", "Style/01.png"]),
    job(W + "aspen_summer.png", SCENE + WORLD + "Eye-level view 1.6 m on an open aspen slope in early summer: dozens of slim white trunks, fresh light green "
        "round leaves, tall grass with wildflowers and ferns below, dappled light, boulders, the slope rising to the right, blue ridges far away. " + NOLIFE,
        ["Style/01.png", "Style/03.png"]),
    job(W + "meadow_summer.png", SCENE + WORLD + "Eye-level view 1.6 m on a wide mountain meadow in July: waist-high grass with feathery seed heads "
        "moving in the wind, patches of white yarrow, purple lupine and small yellow flowers, scattered boulders, single firs and an aspen group, "
        "a dark forest edge around, the twin peaks behind, big white cumulus clouds with their shadows on the slopes. " + NOLIFE, ["Style/03.png", "Style/01.png"]),
    job(W + "river_summer.png", SCENE + WORLD + "Eye-level view 1.6 m standing on a gravel bar of the shallow winding river at midday in summer: clear "
        "greenish water with visible stones on the bottom, small riffles, sun glints, driftwood logs, willow bushes, firs on the banks, the twin peaks "
        "in the distance. " + NOLIFE, ["Style/03.png", "Style/07.png"]),
    job(W + "lake_storm.png", SCENE + WORLD + "The same lake shore as in the attached picture seen from the same place during a heavy summer thunderstorm in the "
        "late afternoon: dark slate clouds hiding the tops of the peaks, sheets of rain over the lake, wind-driven ripples and rain rings on the water, "
        "bent grass and swinging branches, everything wet and shining, one distant lightning bolt behind the ridge. " + NOLIFE, ["Style/01.png"]),
    job(W + "lake_fog.png", SCENE + WORLD + "The same lake shore as in the attached picture seen from the same place in dense early morning fog in autumn: the "
        "far shore only a faint silhouette, peaks invisible, golden aspens glowing softly through the fog, still water, dew on spider webs and "
        "grass. " + NOLIFE, ["Style/01.png"]),
    job(W + "forest_storm_night.png", SCENE + WORLD + "Night thunderstorm in the old forest, 1.6 m eye level on the muddy trail: a lightning flash behind the "
        "trees lights the rain, mist and wet trunks in cold blue-white, long hard shadows toward the viewer, black depth elsewhere, puddles on the trail "
        "with rain rings, everything still readable. " + NOLIFE, ["Style/05.png", "Style/02.png"]),
    job(W + "camp_day.png", SCENE + WORLD + "A small hunting camp on the grassy lake shore in the morning: one olive canvas ridge tent, a heavy weathered silver-grey "
        "plank table with a closed brown leather journal, a steel mug and an oil lantern, a stone-ringed campfire with a thin line of smoke, a log to sit on, "
        "split firewood, old firs around, the lake and the twin peaks behind. No people, no animals, no weapon, no vehicles.", ["Style/08.png", "Style/01.png"]),
    job(W + "camp_night.png", SCENE + WORLD + "The same small hunting camp as in the attached picture from the same place on a clear night: warm campfire "
        "light on the canvas tent, table and tree trunks, sparks rising, the lantern glowing, a sky full of stars and a faint milky way, moonlit peaks "
        "and lake. No people, no animals, no weapon.", [W + "camp_day.png"]),
    job(W + "valley_overview.png", SCENE + WORLD + "High aerial view over the whole reserve like a drone photograph on a clear summer morning, for planning a "
        "game map: the glacial lake in the middle distance directly under the two peaks, a winding braided shallow river with pale gravel bars leaving the lake and "
        "running toward the viewer through the valley, dense dark old forest on the left side, aspen slopes rising on the right side, two open meadows, "
        "small forest streams, rocky ledges. " + NOLIFE, ["Style/03.png", "Style/01.png"]),
    job(W + "forest_winter.png", SCENE + WORLD + "Eye-level view 1.6 m inside the same old forest in winter after snowfall: snow cushions on fir boughs, logs "
        "and boulders, brown dead ferns sticking out of ankle-deep snow, a trail of trampled snow winding between dark trunks, soft blue daylight, a few "
        "drifting flakes. " + NOLIFE, ["Style/04.png", "Style/02.png"]),
]

# Interleave so that every group of work gets its first pictures early.
order, groups = [], [trike, rifle, plants, world]
while any(groups):
    for g in groups:
        if g:
            order.append(g.pop(0))
save("wave1", order)
