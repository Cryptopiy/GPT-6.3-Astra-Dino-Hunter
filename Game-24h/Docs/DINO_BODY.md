[Русский · машинный перевод](DINO_BODY.ru.md)

<!-- archive -->

# The animal as an actor: body, wounds, death, skin (Source/DinoHunter/Dino, without Anim and Test)

## For users of the class
```cpp
#include "Dino/Dinosaur.h"
FDinoIndividual I = DinoIndividuals::Make(EDinoSpecies::Triceratops, Id, EDinoAgeClass::Any);   // sex, age, size, mass, coat, scars, character: all from game seed + Id
ADinosaur* D = World->SpawnActor<ADinosaur>(Loc, Rot); D->Setup(I);
D->Command.Velocity = Dir * 300; D->Command.Urgency = .2f; D->Command.bGaze = true; D->Command.GazePoint = P; D->Command.Alarm = EDinoAlarm::Attentive;  // the mind fills Command
D->PlayAction("graze", P); D->Call("alarm", 0, true);          // FDinoActionParams is the one of Dino/Anim/DinoMotion.h (bHasTarget, Target, Strength, Speed, Time, Side)
D->BeginAttack("horn", Victim); ... D->EndAttack();             // while armed the weapon hits what it touches, each victim once -> OnAttackHit, hunter's TakeHit
```
- The body does what its condition allows: speed, turning, gaze and head height are limited by `Condition()` (FDinoCondition: Blood, Lungs, Heart, Reserve, Pain, Speed, Senses, Effort, HeadLow, Limp[HL HR FL FR], bGurgle, bWantsToLie, bCannotRise, SinceHit, Worst).
  AI should read `bWantsToLie` (lie down in cover when it feels unobserved), `Senses` (multiply its senses), `SinceHit`, `Worst`.
- `ReceiveBullet(A, B, Velocity, Mass, Record)`: the caller plays impact effect, blood spray and impact sound; the actor makes wounds, pain cry, record. If Velocity stays above zero continue from `LastExitWorld()`.
- Record.Path is in the bind pose (cm, Unreal axes, model at size 1). `BindToWorld(point, bone)` gives the present place.
- Events: `OnShot`, `OnDeath` (at the moment of collapse), `OnAttackHit(who, victim, impulse, severity, where)`, `OnActionEvent(who, "bite"...)`.
- After death: `CarcassKg()`, `EatFrom(kg)`, scent kind "Carcass" is registered by the body itself (alive: "Herbivore"/"Predator"), `MakeTrophy()` (Place, Hour, Season are filled by the caller).
- The actor itself has scale 1, the mesh component carries the size. Actor location = ground under the hips.
- Weapons and voices per species: `Content/Data/dinos/<species>.json`.

## Data (Content/Data/dinos, must be staged with the game: `+DirectoriesToAlwaysStageAsUFS=(Path="Data")`)
| file | made by | content |
|---|---|---|
| `<sp>.json` | by hand | mass, sizes, hide, armour, solid parts, weapons, voices, coats, calf proportions, `keratin` cones (horns, beak) |
| `<sp>_organs.json` | sculptor's `organs.json` when it has the format below, else generated | organs |
| `<sp>_hit.bin` | `Scripts/dino/body_data.py` | skinned skin with at most 60000 triangles, 99 % of the visible skin within 1.3 cm (Triceratops) |
| `<sp>_calf_*` | `Scripts/dino/calf.py` | the young one: bigger head and eyes, short snout, horns 30 %, small frill, longer legs |

`organs.json`: `{"organs":[{"name","organ","bone","shape":"ellipsoid","center":[m],"axes":[m],"rot":[w,x,y,z]} | {"shape":"capsule","a","b","r"} | {"shape":"ribs","center","axes","thickness","pitch","width","slant"}]}`,
file space (metres, X forward, Y left, Z up), `organ` = name of EDinoOrgan. Names the code knows: `heart, lung_l, lung_r, liver, gut, brain, skull, vertebrae_<bone>, cord_<bone>, scapula_l/r, pelvis_l/r, <bone>bone_l/r, aorta_*`.
Pictures: `python Scripts/dino/organ_sheet.py <sp>` -> `Work/body/organs_<sp>.png`.

## Bringing in an animal (repeat whenever the sculptor saves a new mesh)
```
python Scripts/dino/prepare.py triceratops
python Tools/ued.py --sb bod run Scripts/ue/dino_materials.py                                    # only when shaders or masters changed
python Tools/ued.py --sb bod run Scripts/ue/dino_import.py --args '{"species":["triceratops"]}'  # textures, instances, SK_<Species>, SK_<Species>_Calf, physics asset
python Tools/ued.py --sb bod run Scripts/ue/dino_stage.py --args '{"shots":[{"name":"tri_side","species":"triceratops","view":"side"}]}'   # pictures in Work/body/shots
```
Without a sculpted mesh the stand-in of Work/anim/standin is used. Slots: names containing horn, claw, beak -> M_DinoHorn; eye -> M_DinoEye; mouth, tongue -> M_DinoSkin kind 2; feather -> M_DinoFeather; all others M_DinoSkin.

## Bullet
1. Broad phase by one sphere per bone, then the hit mesh is skinned with the current pose (0.45 ms for 60000 triangles, 1.7 ms for the ray): entry point and normal on the posed skin.
2. The ray goes on through every skin crossing (leg, air, chest) and through the organs, each moved into the space of its bone.
3. Energy: `dE/dx = (0.5 rho Cd A v2 + sigma A) / S`. The bullet (7.82 mm, 11.7 g) opens to 15.6 mm within 5 S cm. `S = max(1, (mass/300 kg)^(1/3))`: a giant is as "deep" as an elk, that is the rule "one good shot kills any species".
   Tissue (kg/m3, MPa): muscle 1060/1, lung 380/0.2, liver 1060/0.5, gut 920/0.4, rib 1600/45, limb bone 1500/26, vertebra 1450/20, skull 1150/9. Big bones turn the bullet by up to 9 degrees.
4. Armour (Ankylosaurus: upper side of trunk, neck, tail, head): plates in rows with gaps, flat hits over 52 degrees bounce off, square hits lose about 3000 J. Soft: flank below the armour, belly, legs, neck from below.
5. Vessels, heart, brain and spinal cord also suffer when the bullet passes within 2.2 S cm.

## Life after the hit
Blood falls through open wounds (pressure, activity, clotting), lungs collapse in about 16 s, the heart loses power, `Reserve` (oxygen) runs down when supply < need of the present activity; at 0 the animal falls and is dead. All times grow with mass^0.2.
Gut: slow poisoning. Legs: limp, speed; broken back behind the ribs: down but alive. What reaches the ground is `ExternalMlPerS` (giants less than proportional).

Typical shots, 760 m/s at the skin (150 m), average of five variations, animal flees undisturbed: `Work/body/shot_table.md`, made by
`python Scripts/dino/offline/run.py table [--sb bod] [species]` (the same C++ files compiled without the engine, seconds) or `Dino.ShotTable [file]` in the console. Random shots: `run.py fuzz`, `Dino.ShotFuzz`. Live scene with fights: `Dino.BodyScene [seconds] [shots]`.

Time to collapse / distance run:

| shot | tricer. | parasa. | trex | deinon. | pachyc. | ankylo. | gallim. |
|---|---|---|---|---|---|---|---|
| heart, behind the shoulder | 19 s / 79 m | 13 s / 76 m | 16 s / 62 m | 7 s / 36 m | 9 s / 46 m | 16 s / 28 m | 9 s / 73 m |
| both lungs | 97 s / 226 m | 39 s / 228 m | 46 s / 187 m | 39 s / 177 m | 25 s / 140 m | 452 s / 128 m | 26 s / 222 m |
| high shoulder | lives | 14 s / 70 m | 225 s / 232 m | 7 s / 36 m | 32 s / 169 m | armour holds | 24 s / 221 m |
| spine over the shoulder | drops | drops | drops | drops | drops | ricochet | drops |
| brain from the side | drops | drops | drops | drops | drops | drops | drops |
| liver | 670 s / 358 m | 523 s / 670 m | 706 s / 345 m | 214 s / 708 m | 329 s / 580 m | 629 s / 167 m | 328 s / 1185 m |
| gut | 3974 s / 712 m | 3353 s / 1078 m | 4004 s / 638 m | 1593 s / 920 m | 2220 s / 797 m | 3801 s / 337 m | 2251 s / 1444 m |
| ham | lives | 3353 s / 1048 m | lives | lives | 2218 s / 766 m | 3801 s / 337 m | lives |
| fore leg bone | lives | lives | lives | lives | lives | lives | lives |
| tail | lives | lives | lives | lives | lives | lives | lives |
| graze over the back | lives | lives | lives | lives | lives | ricochet | lives |
| frill from the front | lives | - | - | - | - | - | - |
| from the front, chest | - | 13 s / 76 m | 16 s / 62 m | 7 s / 36 m | 9 s / 47 m | - | 9 s / 73 m |
| dome from the front | - | - | - | - | lives | - | - |
| back armour from above, steep | - | - | - | - | - | lives | - |
| back armour, flat | - | - | - | - | - | ricochet | - |

Gut shots and one-lung hits need tracking: the animal beds down after 3-7 minutes. Big game for comparison: elk with both lungs open run 50-200 m in 15-40 s, heart hits 5-15 s, liver 5-20 minutes, gut many hours (shortened here to 25-65 minutes).
Random shots (4000 per species, bent pose): 0 energy errors, 0 lost entries, 0 negative values.

## Skin
Shader `Shaders/DinoSkin.ush`, masters `/Game/Dinos/Core/M_DinoSkin, M_DinoHorn, M_DinoEye, M_DinoFeather` (Scripts/ue/dino_materials.py). Everything that sticks to the animal is computed in the bind pose (PreSkinnedPosition).
Per animal (set by ADinosaur): `CoatHue, CoatSaturation, CoatValue, CoatContrast, CoatTint, Scars, Individual, BodyScale, Dirt, Wet (rain 0..1), WetLine (cm bind z after wading), WetLineAmount, SnowOnBack, WoundCount, Wound<i>P (xyz, radius), Wound<i>N (xyz, flow 0..1), Wound<i>D (length of the run cm, age s, froth, exit)`.
Close-up relief: tiles `Source_Assets/dinos/_core/T_Det*_M.png` from `Scripts/dino/detail_tiles.py` (scales 5-15 mm, wrinkled hide, horn grain), triplanar, fades in below 0.36 cm of skin per pixel.

### Skin calibration (25 December)
The painted `_C` textures already have the colours of References/dinos/<sp>/side.png (mean within 10 %). What made the animals chalky in build 12b was the material:
- specular .42 flat: about 3 % of white sky over an albedo of 6-9 %. Now `Sheen` .26, only on top of the scales, less in grooves and occluded places. Horn .42.
- contrast as a lerp from the mean colour: took red out of dark marks, charcoal bands went blue. Now a brightness gain round the mean (`DsContrast`), hue stays.
- dust on every side, 14-39 % of pale sand. Now only faces that look up, `DustAmount` .42 x `Dirt`, mixed with the own colour.
- mud, scars, bands had fixed heights in cm of the Triceratops: mud reached the head of small species. Now everything scales with `Hip` (hip height in cm, set by dino_import from `hip_m`).
- "blood blotches" of the Pachycephalosaurus: leaf shadows. The subsurface profile SSP_Hide let red light travel 0.16 and gave each shadow a blood red rim and filling. Now (.60,.40,.30), 0.06.
- wet hide: x (.44,.355,.30) of the dry colour (measured on dino_body/wet_skin.png); the water line stands 12 % of the hip height above the deepest water (splashes).
- small scales (`_core/T_Det*`) are drawn up to 3.6 mm per pixel (about 4.5 m with the naked eye, 25-40 m through the scope), before: 1.8 mm.
Coats (`coats` in Content/Data/dinos/<sp>.json, read by the game at start, no import needed): value, saturation, contrast, tint, tint_amount, pattern. The tint spares pale marks (brightness over .2-.4). `pattern` = dark bands on the back,
only for the rare Triceratops (1.0), never on heads, 0 for all others. Targets: References/dino_body/coats_*.png.
Plumage: `Scripts/dino/feather_tone.py <sp>` projects the painted skin on a side view (`T_<Sp>_Tone_C`, `tone.json`); the feather material takes the large pattern from it (`ToneAmount`), only barbs, shafts and edges from the atlas.
Eyes: `eye_params.IrisTint` of the json of the species (needs dino_import `what=["mat"]`).
Stage: `Scripts/ue/skin_stage.py` (white dome with an 18 % card, sun, shade; side, head, flank, far), several steps in one editor session: `Scripts/ue/skin_session.py`.

## For other areas
- fx: `AddBlood` is called with small amounts (drops while moving; every 1.4 s at the same place while lying): marks of one animal closer than about 40 cm should grow into one pool.
- anim: a young one has other joints. `Content/Data/dinos/<sp>_calf_rig.json` exists; when `UDinoMotion::Setup` gets a fifth argument `const TCHAR* Variant` (`""` or `"_calf"`) the body uses it by itself (DinoMotor.cpp, `HasVariant`). Until then calves are small adults in the game.
