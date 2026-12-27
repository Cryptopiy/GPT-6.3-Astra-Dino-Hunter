"""Second wave: model sheets of the other six species, in the order of the assignment."""
from blocks import *

SP = {
 "parasaurolophus": dict(
  ref=["References/src/style01_para.png", "Style/10.png"],
  text=("An adult Parasaurolophus walkeri, 9 m long, about 2.7 m high at the hips, 3 to 4 tonnes, exactly the same individual design as in the attached "
        "pictures: deep narrow body, long strong tail flattened from side to side and held level, hind legs much stronger than the slender forelegs, "
        "standing on all fours. Long low head with a broad flat toothless beak, soft cheeks, large calm brown eye, and one long swept-back smooth tubular crest that "
        "starts at the snout and extends far behind the head, burnt sienna with a darker lower edge, with a thin skin web only at its root. Olive grey hide "
        "with broken ivory vertical blotches on back and flanks, pale throat with thin wrinkles, a row of small rust-colored segments along the spine. "
        "Forefeet are mitten-like with three middle fingers joined in one hoofed pad, hind feet have three broad hoofed toes. Fine pebbly non-overlapping scales. "
        "A believable living animal, scientifically accurate. "),
  extra=[("juvenile_side", "A juvenile Parasaurolophus about 3.5 m long of the same herd as in the attached picture, strict LEFT side view, snout LEFT, neutral standing pose on "
          "four legs: short snout, very big eye, only a small low bump of a crest, slender legs, softer and paler camouflage pattern."),
         ("rear_up", None), ]),
 "trex": dict(
  ref=["Style/07.png", "Style/05.png"],
  text=("An adult Tyrannosaurus rex, 12.5 m long, 3.8 m high at the hips, 8 tonnes, exactly the same individual as in the attached pictures: robust deep muscular "
        "torso, extremely powerful thighs, heavy balancing tail, broad deep blocky skull with forward-facing small amber eyes under strong ridges, closed lipped jaws with no "
        "visible teeth, natural irregular pebbled scales, understated olive umber hide, broken darker vertical charcoal bands across back and tail, pale greige lower jaw "
        "and belly, a small patch of oxidized brick red across the bony eyebrow ridges. Very short forelimbs, each with exactly TWO clawed fingers, palms facing inward, huge "
        "birdlike three-toed feet with a small raised first toe. Animal, no monster clichés, no roar. "),
  extra=[("mouth_open", None), ("old_side", "An old scarred Tyrannosaurus rex of the same species as in the attached picture, strict LEFT side view, snout LEFT, neutral standing "
          "pose, darker almost charcoal hide with faded bands, long healed bite scars on the snout and neck, a notch in the brow ridge, slightly thinner.")]),
 "deinonychus": dict(
  ref=["Style/06.png"],
  text=("An adult Deinonychus antirrhopus, 3.4 m long including the tail, 0.87 m high at the hips, 80 kg, exactly the same individual design as in the attached picture but "
        "with DRY clean plumage: fully feathered like a large ground bird of prey, finely barred brown and dark slate feathers with buff edges, sandy cream throat and "
        "belly, cinnamon eyebrow streak, narrow long scaly grey snout with closed lips, copper orange eye with a round pupil, long stiff straight tail with a lanceolate fan of "
        "feathers, folded wing-like forelimbs with long feathers and three slender clawed fingers partly hidden, bare scaly grey shanks, birdlike feet with the large "
        "sickle claw of the second toe held raised off the ground. No teeth visible. Scientifically accurate, no movie raptor. "),
  extra=[("wing_open", None), ("feathers_flat", None)]),
 "pachycephalosaurus": dict(
  ref=["Style/03.png", "Style/06.png"],
  text=("An adult male Pachycephalosaurus wyomingensis, 4.5 m long, 1.5 m high at the hips, 420 kg: bipedal, slim long hind legs with three functional toes, short arms with five small "
        "fingers, wide belly and hips, long stiff tail held level, S-curved neck. A thick high smooth rounded bony dome on the skull, warm horn-colored with darker "
        "weathered scratches, surrounded at the back by rows of small blunt bony knobs, more knobs on the short snout, small beak, large forward-looking hazel eye. Fine pebbly "
        "scales with scattered larger ones, lichen grey-green back with irregular dark brown saddle marks, pale sandy underside, a muted rust-red stripe from the dome along "
        "the neck, sparse short bristles along the tail top. Natural, scientifically accurate wild animal, no fantasy. "),
  extra=[("female_side", "An adult female Pachycephalosaurus of the same species as in the attached picture, strict LEFT side view, snout LEFT, neutral standing pose: lower flatter "
          "dome, shorter knobs, slimmer neck, browner camouflage without the rust-red stripe.")]),
 "ankylosaurus": dict(
  ref=["Style/03.png"],
  text=("An adult Ankylosaurus magniventris, 7 m long, 1.6 m high at the hips, 6 tonnes: very low and extremely broad tank-like body, short massive legs, forelegs shorter, the "
        "belly close to the ground. Back, neck and tail covered with rows of embedded oval bony plates (osteoderms) with low keels, of different sizes and set in pebbly skin, two "
        "half rings of plates on the neck, no long spikes. Broad low triangular head with a mosaic of bony tiles, four short pyramid-shaped horns at the rear corners, "
        "small dark eye, nostrils at the sides, wide beak. Thick stiff tail ending in a massive rounded bony club made of fused plates. Colors: dry earth brown and ochre-grey, plates "
        "slightly paler and weathered with a little lichen and dried mud, darker skin between them, dull cream belly. Natural, scientifically accurate wild animal. "),
  extra=[("club", None)]),
 "gallimimus": dict(
  ref=["Style/06.png", "Style/01.png"],
  text=("An adult Gallimimus bullatus, 6 m long including the tail, 1.9 m high at the hips, 440 kg: ostrich-like running dinosaur with very long slender hind legs with bare "
        "grey-pink scaly shanks and three toes, long flexible neck, small light head with a long toothless flattened beak and very large dark amber eyes at the sides, long arms with "
        "three slender equal fingers, long tapering tail held level. Body, neck base, upper arms and tail covered by dense shaggy down like an emu or young ostrich, "
        "sandy fawn with darker brown streaks on the back, cream belly, a slate-blue bare skin patch on the face and upper throat, pale eyebrow line. No wings, "
        "no crest. Natural, scientifically accurate wild animal. "),
  extra=[("juvenile_side", "A juvenile Gallimimus about 2.5 m long of the same flock as in the attached picture, strict LEFT side view, snout LEFT, neutral standing pose: shorter "
          "beak, huge eye, fluffier paler down with dark stripes.")]),
}
NAMES = {"parasaurolophus": "Parasaurolophus", "trex": "Tyrannosaurus rex", "deinonychus": "Deinonychus", "pachycephalosaurus": "Pachycephalosaurus",
         "ankylosaurus": "Ankylosaurus", "gallimimus": "Gallimimus"}
STAND = {"parasaurolophus": "standing on all four legs, each leg separated and fully visible",
         "ankylosaurus": "standing on all four legs, each leg separated and fully visible, tail straight back with the club clear of the ground"}

jobs = []
for key, s in SP.items():
    D = f"References/dinos/{key}/"
    S, T = D + "side.png", s["text"]
    stand = STAND.get(key, "standing on both hind legs with a horizontal back, feet slightly apart one a little in front of the other so that both legs are fully visible, arms relaxed")
    j = [
        job(S, SHEET + T + f"Strict side view, exact profile of the LEFT side, snout pointing LEFT, tail tip RIGHT. Relaxed neutral pose, {stand}, feet flat on the same level, head level "
            "looking straight ahead, mouth closed, tail straight. The whole animal with the complete tail tip and feet is visible and fills the width.", s["ref"]),
        job(D + "front.png", SHEET + T + "Strict FRONT view of the same animal from the attached side view, camera exactly on the body axis at chest height, head level, looking straight into the "
            "camera. Perfectly symmetric standing pose, feet flat, the whole animal visible.", [S]),
        job(D + "back.png", SHEET + T + "Strict REAR view of the same animal from the attached side view, camera exactly behind it on the body axis at hip height, tail pointing toward the camera and slightly "
            "lowered. Seen from behind: heels and backs of the legs, no toe claws facing the camera. Symmetric standing pose.", [S]),
        job(D + "top.png", SHEET + T + "Strict TOP view from directly above of the same animal from the attached side view, snout pointing LEFT, tail pointing RIGHT, spine perfectly straight and "
            "horizontal in the frame, showing the widths of head, neck, shoulders, rib cage, hips and tail and the pattern of the back.", [S]),
        job(D + "head_side.png", SHEET + T + "Close-up of ONLY the head and the beginning of the neck of the same animal from the attached side view, exact LEFT profile, snout LEFT, filling the frame, "
            "mouth closed. Every scale, wrinkle around the eye, nostril, ear opening and lip line visible.", [S] + s["ref"][:1]),
        job(D + "head_front.png", SHEET + T + "Close-up of ONLY the head of the same animal from the attached pictures, exact FRONT view, symmetric, looking straight into the camera, filling the frame.",
            [S, D + "head_side.png"]),
        job(D + "head_34.png", SHEET + T + "Close-up portrait of ONLY the head and upper neck of the same animal from the attached pictures, three-quarter front view from the left at eye level, filling the "
            "frame, mouth closed.", [S, D + "head_side.png"]),
        job(D + "feet.png", SHEET + T + "Close-up of ONLY the lower legs and feet of the same animal from the attached side view, standing on flat grey ground, three-quarter front view, toes, claws or hooves, "
            "ankle folds, scales and worn skin clearly visible.", [S]),
        job(D + "eye.png", SHEET + T + "Macro photograph of the left eye of the same animal from the attached head close-up, wet eye with a soft sky reflection, iris structure, pupil, eyelids with tiny scales or "
            "feathers.", [D + "head_side.png"]),
        job(f"References/textures/{key}_skin_flank.png", TEX + f"Living {'plumage' if key in ('deinonychus',) else 'down coat' if key == 'gallimimus' else 'hide'} of the flank of the {NAMES[key]} in the attached "
            "picture, an area about 60 cm wide, exactly its colors, scale structure and pattern, no folds.", [D + "head_side.png", S]),
        job(f"References/textures/{key}_skin_belly.png", TEX + f"Living skin of the belly and inner leg of the {NAMES[key]} in the attached picture, an area about 60 cm wide, its paler colors, soft fine structure and "
            "soft parallel wrinkles.", [D + "head_side.png", S]),
        job(D + "dead.png", SCENE + WORLD + T + "The same animal lies dead on its side in the grass, peaceful and respectful trophy scene without gore: relaxed limbs, weight resting on the ground, eye half closed, "
            "grass crushed around the body, one small dark wound behind the shoulder with a thin line of blood. Seen from a few metres at human eye height, soft evening light. No people, no weapon.",
            [S] + s["ref"][:1]),
    ]
    for name, text in s["extra"]:
        if text:
            j.append(job(D + name + ".png", SHEET + text, [S]))
    if key == "parasaurolophus":
        j.append(job(D + "rear_up.png", SCENE + WORLD + T + "At dawn on the lake shore the same animal has just risen on its hind legs, forelegs folded at the chest, tail as a prop, neck stretched, crest silhouetted "
                     "against bright mist, listening with alarm toward the viewer from 40 metres, two others of the herd behind lift their heads. No people, no weapon.", [S, "Style/01.png"]))
    if key == "trex":
        j.append(job(D + "mouth_open.png", SHEET + T + "Close-up of ONLY the head of the same animal from the attached pictures, exact LEFT profile, jaws opened wide in a calm yawn: thick conical teeth of different "
                     "length half covered by gums and lips, pink-grey tongue, ridged palate, stretched skin at the corner of the mouth.", [S, D + "head_side.png"]))
        j.append(job(D + "stalk_day.png", SCENE + WORLD + T + "The same animal walks silently toward the viewer between huge mossy trunks of the old forest at dusk, head low and level, one foot just setting down on a muddy trail, "
                     "half hidden by a trunk and ferns, 35 metres away, soft blue evening light, light mist. No people, no weapon.", [S, "Style/05.png"]))
    if key == "deinonychus":
        j.append(job(D + "wing_open.png", SHEET + T + "The same animal from the attached side view, strict TOP view of its left forelimb spread out like a wing on flat grey ground: upper arm, forearm, three clawed fingers, long barred "
                     "flight-like feathers and layered coverts, every feather readable.", [S]))
        j.append(job(D + "feathers_flat.png", SHEET + "Eight single feathers of the animal in the attached picture lying flat side by side with clear gaps, seen from directly above, quill at the bottom: a small body contour feather, a "
                     "breast feather, a throat bristle, two arm feathers, a long wing feather, two tail fan feathers. Barred brown, slate and buff, every barb visible.", [S]))
    if key == "ankylosaurus":
        j.append(job(D + "club.png", SHEET + T + "Close-up of ONLY the last third of the tail with the bony club of the same animal from the attached side view, three-quarter view from behind, heavy fused plates, worn edges, scratches, "
                     "stiff handle covered by pebbly skin.", [S]))
    save("species_" + key, j)
