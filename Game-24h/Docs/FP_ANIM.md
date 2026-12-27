[Русский · машинный перевод](FP_ANIM.ru.md)

<!-- archive -->

# Rifle and hands in first person

Code `Source/DinoHunter/Hunter/HunterMoves.*` (weight and choreography of the rifle), `Hunter/HunterRifle.*` (mechanism, phases), `FP/FieldRifle.*` (bones, hands, cartridges, case), `FP/FieldDemo.*` (programme of `-Scene=Showcase -Species=Rifle`).
Data `Content/Data/fp/moves.json` (poses, tracks, impulses, springs), `Content/Data/fp/performance.json` (hand clips, generated), `Content/Data/hunter.json` `rifle` (lengths of the phases).

## How a frame is made
1. `FHunterRifle` gives phase, time, bolt angle and travel, blends (aim, sprint, lowered, work, load, inspect).
2. `FHunterMoves::Update`: pose of the ocular in the view = blend of named poses (hip is solved from Style/01, bolt and mid from References/rifle/fp_bolt_lift, fp_case, fp_raise by `Scripts/fp/solve_ref.py`)
   + key track of the phase -> follower spring (4.6 Hz, damping 0.70: small overshoot; 15 Hz and exact on the eye) -> jolt spring (5.2 Hz, 0.30) pushed by impulses at the moments of the mechanism, turning about the butt -> trailing behind the turning view (2.7 Hz, 0.5) -> swing of the steps.
   The same impulses table pushes the head (`head`: deg/s, option head_motion scales it).
3. `UFieldRifle::Follow`: the hands are clips relative to the rifle, sampled by the state: release (grip to knob), turn (by bolt angle), slide (by travel), reach, press, return, caught. Bolt and hand use the same number, so they cannot part. Between two cartridges the hand goes straight from the port to the belt.
4. `FitSleeve` lays elbow and sleeve for the view, wrist and fingers stay where the clip put them.

## Edit
- Movement of the rifle: change `moves.json`, look with `python Scripts/fp/reel.py shot,load,raise_,inspect,run,dry [--side] [--fps 15] [--w 480]` (offline, seconds, sheets in `Work/fp/reel_*.png`), in the running game `dino.Hunter.Moves` reads the file again. `reel.py` is a copy of the C++ mathematics: change both together.
- Hands: `Scripts/fp/keys.json` (anchors `knob`, `near:40` = open pinch 40 mm back from the ball, `belt`, `offer`, `port`, `press`; offset mm; how far relaxed), then `python Scripts/fp/perform.py`, then `python Scripts/fp/verify.py --sub 3` (penetration of the skinned glove against every part of the rifle).
- Pinch of the knob: `Scripts/fp/grasp.py` finds ring poses of thumb and index finger around the ball, `Scripts/fp/knob.json` holds the chosen two (closed bolt, lifted bolt).
- Any pose of the hands from any camera: `Scripts/fp/preview.py` (`Kit().view(...)`, `look(eye, at)`), 0.1 s per picture.
- Clip from the real game with sheets: `python Scripts/fp/clip.py name -- <game args>`, `python Scripts/fp/clip.py name --cut 3 5 --fps 15`.

## Measured
Penetration of the glove (`verify.py --sub 3`, interpolated like in the engine, 775 poses): worst 1.57 mm (thumb on the ball while the bolt turns), all other clips 0.8 to 1.34 mm; compression of a glove is 1 to 2 mm.
Bolt cycle 1.65 s (hand to knob and up 0.54, back 0.25, open 0.10, forward 0.30, down and hand back 0.46). A cartridge from the belt 1.5 s. Raise 0.60 s, lower 0.40 s. Look over the rifle 5.4 s.

## Gloves and sleeves
`Scripts/hands/bake_glove.py 4096`, `bake_sleeve.py 4096`, `assemble.py normals` (together 3 min on the GPU, 4096 textures). They must run after all pictures `References/hands/model_*` and `*_N` exist: until 25 December the game used a bake made before the palm view and
the normal maps had arrived, therefore the smooth dark palm. Colour level is set by the `Tint` of the instances in `Scripts/ue/fp_build.py`.

## Checks in the game
`-Scene=Showcase -Species=Rifle` plays raise, lower, shot, bolt, loading, look over the rifle, firing empty, dry click, four single cartridges, jog and sprint (about 42 s). `-RifleDemo=Move` plays walking, turning, jog, sprint, stops, aim, a shot with the bolt worked on the eye
and three interruptions through the input of a player (28 s, `-Place=Meadow`).

## Still life (Style/08, Style/09)
Sets `style08`, `style09` of `Content/Data/sets.json` have an object `still`; code `Source/DinoHunter/FP/FieldStill.*` (world subsystem `UFieldStills`, no change in the Game folder).
`still`: `at` [x, y] m, `yaw` = view direction of the frame, `top` = table top above the ground (m), `tilt` [far side up, right side down] deg, `base` = name of a set whose still is taken first, `more` = extra props,
`camera` {`pos` cm, `quat` or `rot`, `fov`, `fstop`, `focus` [x,y,z], `move` [x,y,z] in `seconds`, `handheld`}, `props` [{`mesh`: asset path, `rifle` or `hand`; `pos` cm, `rot` [pitch, yaw, roll] or `quat`, `scale`, `material`, `ghost` true = only its shadow, `shadow`}].
Frame: x = view, y = right, z = up from the table top, origin under the receiver ring. `dino.Still name` lays it again from the file (`-SetFile=`), so one start of the game with `-LookTour` shows many variants.
Made by, in this order: `still_solve.py` (camera of the picture against the real rifle), `still_frame.py` (layout: bundle, cloth pieces, gloves), `still_drape.py` (own cloth solver, 1 min), `still_mesh.py` (thickness, hems, stitches, studs, empty gloves; offline
preview `Work/fp/still_pv.png`), `still_grasp.py write` (right hand of Style/09: finger angles, place and turn solved against the ball, the joints of the picture and the rifle, 1 min, deepest contact 1.5 mm, `Content/Data/fp/still.json`; `still_hand.py` is the older way), import `fp_build.py {"parts":["still"]}` -> `/Game/Rifle/Still`, `still_sets.py write`. All in `Scripts/fp`.
On the title screen and in the camp the same rifle lies on the camp table while the view is not the hunter's own (`UFieldStills::Camp`).

## Light on hands and rifle
Parameter `Fill` of all rifle and hand materials adds the soft light of the captured sky (blurred sky cube by normal, grass colour from below) that Lumen misses for things in front of the eye; the game sets it by the crowns above: 0.40 in the open, 0.13 in closed forest (`UFieldRifle::SkyFillAt`).

## Pictures of many states in one start
`dino.Hunter.Hold at=x,y yaw= pitch= fov= aim=0|1 zoom= fire=1 load=1 inspect=1 crouch=1` as `cmd` of a `-LookTour` step (`Scripts/nature/tour.py`), 3 s per step.

## Frost and snow on hands and rifle
In `surface()` of `Scripts/ue/fp_build.py`: three layers of single grains (1.6, 0.9, 0.5 mm on the sleeve), each layer turned, the finest at half density (else a grey film); density = `SnowHold` x (SnowCover, Frost) x how far the surface with its normal map looks up x clouds of 1 cm.
Amount per part: `SnowHold` (sleeve .50, glove .72, metal and scope .80, wood .90). Leather and walnut lose 26 % saturation under full snow, low sun made them orange. Write with `{"parts":["materials"]}` (32 s) or `{"parts":["cloth"]}`; saving waits until running uncooked games let go of the files.

## Picture round the scope
`Shaders/HunterScope.usf`: blurred capture, its mean brought to the mean of the hip view (factor 0.1 to 3), by day 26 % less colour and darker as in Style/10; at night (`Day` = 0 for a hip mean under .008) nothing is taken away and the dim air of the hip view opens the shadows.
`UFieldRifle::Follow` sets the exposure speed of the capture to 500: with the normal speed it stayed pale for ten seconds at night. A tour must show the hip view before `aim=1`, the mean is measured there.

## Open
- Sleeve snow at `SnowHold` .50 was written at 17:35 and never looked at (at .80 it was still a little like a mottled grey film): check a winter picture first.
- Water behind the smoke and the bolt hand shows bright holes in its reflection for some pictures (t7 h10), belongs to water.
