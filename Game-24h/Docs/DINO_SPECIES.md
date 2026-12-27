[Русский · машинный перевод](DINO_SPECIES.ru.md)

<!-- archive -->

# The next six animals: numbers, pictures, notes

Tool: `python Scripts/dinokit/views_next.py <species[,species]> --stage guide,side` then `nearlegs`, `sheet` (front + back in one picture, same scale and ground line as the side view), `plan` (top), `plan2` (bottom), `details`, `feathers`; `--only a,b`, `--force`, `--nowait`.
All texts and numbers: `Scripts/dinokit/views_species/<species>.json`. Then the usual `views.py <species> --stage base,measure` (masks, scale, `views.json`), later `tiles, whole, ids, maps`.
**Mannequin trick**: `guide` draws a crude silhouette from metres (json key `guide`: `[x, z, radius]` along trunk, neck, legs, arms). Attached as the first reference it fixes length, hip height, joints and pose far better than words; the design comes from the second reference.
The joint positions in `guide` are the literature proportions: start the sculpt skeleton there, then correct by the picture.

Lengths in metres. "Hip joint" = axis of the femur head above the ground in the standing pose, "hip top" = highest skin point over the hips. Bone lengths are the real ones, partly scaled from the best specimen (marked ~).

| | parasaurolophus | trex | deinonychus | pachycephalosaurus | ankylosaurus | gallimimus |
|---|---|---|---|---|---|---|
| length / mass | 9.0 / 3.8 t | 12.5 / 8 t | 3.4 / 75 kg | 4.5 / 420 kg | 7.0 / 6 t | 6.0 / 440 kg |
| hip top / hip joint | 2.9 / 2.35 | 3.8 / 3.1 | 0.95 with feathers (0.87 bare) / 0.79 | 1.5 / 1.2 | 1.65 / 1.0 | 2.05 / 1.78 |
| skull | 1.6 with crest, face 0.9 | 1.45, 0.9 wide | 0.41 | ~0.62, dome 0.22-0.25 thick | 0.62 long, 0.70 wide | 0.33 |
| trunk width | 1.3 | 2.0 | 0.30, 0.36 with feathers | 0.75 (widest at the hips) | 2.0 | 0.55 |
| tail (from the hip joint) | 4.9 | 6.9 | 1.98 with feathers | 2.55 | 3.8 with club | 3.55 |
| femur, tibia, metatarsus III | 1.05, 0.98, 0.38 | 1.32, 1.18, 0.68 | 0.34, 0.37, 0.16 | ~0.52, 0.50, 0.24 | 0.67, ~0.45, ~0.20 | 0.66, 0.73, 0.53 |
| humerus, forearm, hand | ~0.55, 0.55, 0.33 | 0.38, 0.20, 0.35 | 0.25, 0.19, 0.30 | ~0.22, 0.17, 0.15 | 0.54, ~0.35, ~0.17 | 0.53, 0.35, 0.30 |
| fingers on the ground or free | 3 merged + 1 small, walks on them | 2 | 3 | 5 | 5, walks on them | 3 |
| toes | 3 hoofed | 3 + small inner one | 2 walking + raised sickle toe + tiny hind toe | 3 + small inner one | 3 | 3, no hind toe |
| skin | small even scales | mixed pebbled scales | feathers | small scales | armour + pebbled skin | short down |

## Notes for the animator
- **Parasaurolophus**: walks on four legs (diagonal walk, slow, head nods with each step, about 1.2 m/s), trots and runs on the hind legs with the back level and arms tucked, up to ~11 m/s. Tail stiff (bony tendons): it swings from the root only, sideways, against the hips. Rears up to look: weight goes back over the hips, tail tip touches down lightly. Head scans in slow arcs, ears do not exist: the listening gesture is a sudden freeze with raised head. Call: throat swells, neck stretches forward and up, crest level; 55-720 Hz. Drinks standing on four legs, front knees slightly bent. Hands are placed flat, no grasping.
- **Tyrannosaurus**: walking only, 1.3-2 m/s, fast walk 5 m/s at most, always one foot on the ground. Body level, hips roll a few degrees, head stays still in space while the body moves below it. Turns by stepping, slow (heavy tail and head = big inertia). Toes lift in bird order: heel, pad, claws, toes fold while the foot swings. Arms stay still, tucked. Stalks: head low and level, pauses with one foot half loaded; sniffs with small quick nostril movements, head raised into the wind. Closed mouth; no roar, a low closed mouth rumble moves the throat.
- **Deinonychus**: like a big ground bird of prey. Walks on toes III and IV, sickle toe always up. Head moves in quick steps and is held still between them, tilts to look. Freezes for seconds, one foot lifted. Tail is a stiff rod that moves from the first 20 percent only, up/down and sideways as a counterweight. Arms folded, wrist bends sideways (never palms down), feathers fluff up when calm or wet, lie tight when alert. Sprint ~10 m/s, short.
- **Pachycephalosaurus**: walks with the body level, neck in an S, quick small head movements like a goat; foot stamps and short barks when alarmed. Bounds uphill, stops, turns the whole body side-on and looks back. Tail stiff in the outer two thirds. Rivals stand side by side, head to tail, and swing the dome into the flank; they never run head-on.
- **Ankylosaurus**: slow, wide, ~0.8 m/s, up to 2.5 m/s for a few seconds. Legs under the body but feet well apart, trunk sways left and right a little. Tail handle is rigid: it bends only in the first half; the club is carried a hand above the ground and swings in a flat arc of +-50 degrees, about 0.7 s per swing. Threat: lowers the belly, turns the tail to the enemy, small steps of the front feet. Head sweeps low over the ground when it feeds and smells.
- **Gallimimus**: ostrich gait: long swing, small body bounce, head level in space, neck works as damper. Walk 1.5 m/s, run up to 13-15 m/s with a clear flight phase. Feeds with quick pecks between short looks around; one of the flock always looks. In the run arms are tucked, tail straight as a rudder, tips the other way in turns. The flock starts within 0.2-0.8 s one after another, not together.
