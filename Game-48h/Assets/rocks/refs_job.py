"""Astra reference jobs of the worker "rocks". python Assets/rocks/refs_job.py; python Tools/astra_q.py References/jobs/rocks.json"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "References/jobs"))
from blocks import SHEET, TEX, job, save

R, C, T = "References/rocks/", "References/camp/", "References/textures/"
J = [
    job(R + "boulder_a.png", SHEET + "One glacial granite boulder as seen from the side at knee height, about 1.6 m wide and 0.9 m high, standing on the plain grey floor "
        "with a flat base: smooth rounded glacier-polished mass with a few broad facets, two long cracks and shallow spalled hollows, fine speckled blue-grey granite, many "
        "patches of pale grey-white and dark crustose lichen, a thick cushion of bright yellow-green feathery moss draped over the top and running down one side with a "
        "ragged raised edge 2 to 4 cm thick, dark soil stain along the base. Exactly the kind of boulder seen in the attached pictures.", ["Style/01.png", "Style/02.png"]),
    job(T + "driftwood.png", TEX + "Subject: the surface of an old barkless silver-grey fallen conifer trunk, wood grain running strictly horizontally (left to right), long fine "
        "weathering checks and splits, soft ridges, pale silver, warm grey and light brown tones, a few small knots. The frame covers 60 cm by 60 cm.", ["Style/01.png", "Style/03.png"]),
    job(T + "rotten_wood.png", TEX + "Subject: decayed red-brown softwood inside a fallen rotten cedar log, fibres running strictly horizontally (left to right), splintered long "
        "fibres, cubical cracks, crumbly red-brown, orange-brown and dark chocolate layers, slightly damp. The frame covers 40 cm by 40 cm.", ["Style/02.png"]),
    job(T + "canvas_olive.png", TEX + "Subject: old olive-drab waxed cotton tent canvas, plain weave clearly visible at small scale, slightly faded and dusty, faint irregular stains, "
        "no seams, no folds. The frame covers 50 cm by 50 cm.", ["References/world/camp_day.png"], after=[]),
    job(T + "planks_grey.png", TEX + "Subject: one single very wide weathered old silver-grey pine plank surface without gaps between boards, grain running strictly horizontally (left "
        "to right), raised hard grain lines, long thin cracks, a few dark knots, tiny lichen specks. The frame covers 50 cm by 50 cm.", ["Style/08.png"]),
    job(T + "steel_rust.png", TEX + "Subject: old tin-plated steel sheet of a camping mug, dull grey metal with fine scratches, dull stains, small scattered spots and freckles of brown "
        "rust. The frame covers 15 cm by 15 cm.", ["Style/08.png"]),
    job(C + "tent.png", SHEET + "One old olive-drab canvas ridge tent (wall tent) seen in a three-quarter front view from standing eye height, about 3 m long, 2.4 m wide and 1.9 m high: "
        "wooden ridge pole and upright poles sticking out at the top, low vertical side walls, front closed with two overlapping door flaps laced with cord, cloth sagging softly between "
        "ridge and eaves with believable tension folds running from the corners, stitched seams and reinforced corners, hemp guy ropes with wooden toggles going to wooden pegs. The very "
        "same tent as in the attached picture.", ["References/world/camp_day.png"], after=[]),
    job(R + "driftwood_roots.png", SHEET + "One fallen silver-grey barkless conifer trunk about 6 m long lying on the plain grey floor, side view: at the left end a root plate with "
        "eight or more thick twisted broken roots, the trunk tapering to the right and forking into two broken limbs with splintered tips, broken branch stubs along it, long spiral "
        "drying cracks, a little moss near the roots.", ["Style/01.png", "Style/03.png"]),
    job(C + "table.png", SHEET + "One heavy rustic outdoor table made of thick old silver-grey pine planks, three-quarter view from standing eye height, about 2 m long, 0.9 m wide and "
        "0.76 m high: four top planks 6 cm thick with worn rounded irregular edges, cracks and small gaps between them, two pairs of splayed square legs, cross beams under the top, a long "
        "stretcher, hand-forged iron nail heads.", ["Style/08.png", "References/world/camp_day.png"], after=[]),
    job(C + "lantern.png", SHEET + "One old kerosene hurricane lantern, exact side view, 32 cm high: worn dull steel with brown rust, round flat fuel tank with a filler cap, burner, clear "
        "bulbous glass globe protected by two crossed wires, two curved side air tubes, vented chimney with a cap and a wire carrying handle standing up.", ["References/world/camp_day.png"], after=[]),
    job(C + "fire_ring.png", SHEET + "One campfire place in a three-quarter view from standing eye height: a ring 1.2 m across of about sixteen rounded grey river stones blackened by soot on "
        "their inner sides, inside a bed of pale grey ash and black charcoal, five half-burnt split logs with deeply cracked black charred alligator surface leaning together, no flames, no smoke, "
        "not burning.", ["References/world/camp_day.png"], after=[]),
    job(C + "journal.png", SHEET + "One closed old brown leather field journal, three-quarter view from above, 23 cm by 16 cm by 3.5 cm: worn dark brown leather cover with rubbed lighter edges, a "
        "leather strap with a brass stud button around it, stitched border, thick cream pages with uneven deckle edges.", ["References/world/camp_day.png"], after=[]),
    job(R + "outcrop.png", SHEET + "One natural angular granite rock outcrop as seen from the front, about 5 m wide and 2.5 m high, standing on the plain grey floor: stepped ledges, "
        "blocky fractures along two sets of joints, sharp but weathered edges, fallen blocks at the foot, grey stone with pale lichen, moss cushions on the horizontal ledges and in the "
        "cracks.", ["Style/01.png", "Style/02.png"]),
    job(R + "stump.png", SHEET + "One old broken conifer stump about 1 m high and 0.8 m thick with flaring roots, side view: upper end torn into tall splinters, red-brown rotten "
        "heartwood visible, remains of furrowed bark, thick bright green moss over the roots and one side.", ["Style/02.png"]),
    job(T + "charred_wood.png", TEX + "Subject: charred burnt wood, black alligator cracking in small rectangular blocks, grain running strictly horizontally (left to right), matte "
        "black with a little silver-grey ash in the cracks. The frame covers 20 cm by 20 cm.", []),
    job(T + "paper_old.png", TEX + "Subject: one blank page of old cream-coloured handmade drawing paper, slight fibres, faint foxing and soft tonal clouds, no writing, no lines. The frame covers "
        "20 cm by 20 cm.", []),
    job(C + "jacket.png", SHEET + "One folded dark olive green waxed cotton field jacket lying on the plain grey floor, three-quarter view from above, loosely folded once with soft heavy folds, "
        "a cuff flap with two dull metal snap buttons, double stitched seams, worn lighter creases. The very same cloth as in the attached picture. No weapon.", ["Style/08.png"]),
    job(C + "firewood.png", SHEET + "One stack of split firewood, about 1 m wide and 0.5 m high, three-quarter view: twenty short split conifer billets with bark on the outside, "
        "pale wedge-shaped split faces, end grain with growth rings and radial cracks.", ["References/world/camp_day.png"], after=[]),
    job(C + "endgrain.png", TEX.replace("seamless tileable composition without any unique large landmark", "one single centred round object") + "Subject: the sawn end of one old weathered "
        "conifer log, perfectly round and centred, touching all four sides of the frame, growth rings, radial drying cracks from the centre, grey-brown, bark ring at the rim, plain dark "
        "grey corners.", ["References/world/camp_day.png"], after=[]),
]
save("rocks", J)
