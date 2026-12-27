[Русский · машинный перевод](CREATURE_BODY.ru.md)

<!-- archive -->

# The body of the animals: import, solver, wounds, materials

Owner: body (module DinoCreature without the mind, `DinoImportSkeletal.cpp`, `Shaders/DinoSkin.ush`, `Assets/dinos/common`).
What a model must deliver: `Docs/CREATURE_ASSETS.md`. State and known faults: `Docs/status/body.md`.

## 1. Importer entry "skeletal"

```json
{"type":"skeletal", "src":"Assets/build/dinos/triceratops/SK_Triceratops_LOD0.dmesh",
 "lods":["..._LOD1.dmesh", "..._LOD2.dmesh"], "hit":"SK_Triceratops_Hit.dmesh", "mass":7800,
 "path":"/Game/Dinos/Triceratops/SK_Triceratops", "drop":["cornea"], "nanite":{},
 "materials":{"body":"/Game/Dinos/Triceratops/MI_Trike_Body", "*":"..."},
 "physics":{"tail_08":{"off":true}, "head":{"a":[x,y,z],"b":[x,y,z],"r":35,"share":0.08}}}
```

Makes `<path>` (Nanite, LODs), `<path>_Skeleton`, `<path>_Phys` (capsules fitted to the vertices of every bone, joint limits, masses), `<path>_Hit` (`UDinoHitMesh`).
- `lods`: same bones; LOD 2 is used by ray tracing, the last LOD shapes the capsules. Without `hit` the first LOD below 60 000 triangles becomes the hit mesh.
- `drop`: slots that are left out. **The eye does its own refraction, so a separate cornea shell must be dropped** (translucent materials would switch Nanite off for the whole animal, an opaque one hides the iris).
- `physics`: per bone `off, share (of the mass), parent, twist, swing1, swing2, bend_min, bend_max (degrees about the bone's Y), fat, a/b/r (own capsule, component space)`.
- A hit mesh with one slot and `uv1` uses `uv1.x` as region: skin, frill, head, horn, beak, hoof, eye, mouth.
- Checked: number of bones and influences, Nanite data, equal sections in all LODs, soles at Z = 0.

## 2. Body file `Content/DinoData/<Species>.json`

Made by `python Assets/dinos/common/make_data.py <Species>` from the generator's json (organs, armour, points, feet) and `Assets/dinos/<species>/body.json` (hand-tuned). Every key is optional; defaults follow from the skeleton and the mass.

| Key | Meaning |
|---|---|
| `mass`, `biped`, `biped_above` | kg; two legs always; m/s above which a four-legged walker rises on two |
| `plant_front`: `"hand"` | broad pads: the whole hand is planted instead of the finger |
| `walk_speed, run_speed, max_speed` | m/s of a scale 1 animal |
| `accel, decel, turn_stand, turn_move, lat_accel` | m/s2, deg/s, at urgency 1 |
| `gaits` | list of `speed, stride (m), duty, phase [HL,HR,FL,FR], lift (cm), bounce, sway, width, lean`; replaces the automatic table |
| `belly_clear, body_radius, wade_max, pivot, spring_hz` | cm free under the trunk; collision radius; deepest water / hip height; turning point 0 hips..1 shoulders; trunk springs |
| `heel_roll, flex_share, toe_peel, scapula_swing` | how the lowest leg segment follows the swing, how much it folds, how far the toes hang, gliding shoulder blade |
| `neck_up, neck_down, neck_yaw, head_up, head_down, head_yaw, head_roll, graze_pitch, fore_drop, head_hz, nod` | limits in degrees; share of the leg by which the chest may sink to reach the ground; speed of the head |
| `muzzle, horn_tip` | component space of the reference pose |
| `tail_hz, tail_damp, tail_sway, tail_carry, tail_up` | tail as a chain of damped pendulums |
| `breath_per_min, breath_cm, blink_every, jaw_deg, lid_up_deg, lid_lo_deg, eye_deg` | small life |
| `attack` | `gore, bite, kick, butt, club`; `attack_seconds` |
| `organs` | `name, zone, bone, a, b, r, bleed_sec, breaks` (reference pose, component space) |
| `armor` | `slot` or `bone`, `stop` (share) or `stop_j`, `graze_deg`, `zone` |
| `jiggles` | `bone, hz, damp, gain, max` for soft parts; `belly, throat, chest, bulge_*, mus_*, jig_*` are found by name |
| `print_hind, print_front, print_hind_cm, print_front_cm` | tracks |

`tune` keys for long-necked bipeds (all default to 0 = off): `run_neck` degrees the neck stretches forward at a run, `bolt_crouch` share of the leg by which it sinks before the first bound, `saccade` 0..1 short head jerks, `peck` 1 = feeds with a beak and strains shallow water, `preen` 1 = combs its back with the beak instead of scratching, `head_steady` 0..1 the neck takes up the rise and fall of the body, `rest_lift` degrees that lift forearm and hand when lying, `topple` rad/s2 that tips the dead trunk to its side.

Variants: `<Species>_Juvenile` (age below 0.6) and `<Species>_OldBull` (above 1.12) are used when `SK_<Species>_<Variant>` exists.

## 3. For the mind and for scenes

- Write `ADinoAnimal::Command` (`FDinoMotionCommand`), read `Motion()`. `bPuppet = true` switches the mind off.
- A one-shot act (Call, Threat, PawGround, Attack, Shake, Scratch, Sniff, Flinch, Stumble) runs once; `bActDone` tells the end. To repeat it send `None` for a frame.
- `LieDown` / `Sleep` keep the animal down; any other act or `GetUp` first makes it stand up (`bDown` stays true until then). While drinking, pawing, scratching, shaking or lying it does not walk.
- `ActTarget` for Attack: the point to hit; `bStrikeFrame` is true on one frame at half time.
- The body emits step, splash and fall noises, tracks, dust, ripples, voice of Call / Threat / Pain / Death.

## 4. Materials

`M_DinoSkin` (skin, horn, mouth) and `M_DinoEye`, both in `/Game/Dinos/Common`; make instances.
- Textures: `Color` (sRGB), `Normal` (DirectX), `Mask` (R occlusion, G roughness, B cavity: 1 = ridge), `Region` (R thin moist skin, G accent pattern that changes with the colour variant, B keratin), `Detail` (tiling normal).
- `Look` = detail tiling, detail strength, roughness scale, scatter. `Base` = tint, w = 1 for horn. `Var1..3` = accent tint, w brightness of the colour variants 1..3 (0 = as painted).
- `M_DinoEye`: UV0 of the eyeball must be planar around the optical axis: pupil at (0.5, 0.5), limbus at radius `Shape.x`. `Shape` = limbus radius, depth of the iris, pupil width/height (below 1 = vertical slit), pupil size. `Iris`, `IrisInner`, `Sclera`; `Iris.w` = strength of the night shine.
- Custom primitive data 0..11: wet line, rain, mud line, snow, dust, variant, shift, age, scars, shine, pupil, number of wounds. Wounds are vectors `Wound0..7`, `WoundB0..7` in the reference pose.

## 5. Tests

```
# without a picture: sliding, stretch, pops, cost; stick figures
python Tools/ue.py --project _wt/body/DinoHunter cmdlet DinoBodyTest -Bones=Assets/build/dinos/triceratops/SK_Triceratops_LOD2.dmesh -Json=DinoHunter/Content/DinoData/Triceratops.json [-Tests=walk+turn] [-Scale=1] -Out=_scratch/body/t
python Assets/dinos/common/stick.py _scratch/body/t walk out.png 2 6 [--top | --front]
```
In the game: spawn `/Script/DinoCreature.DinoAnimal` with `bPuppet=True`, `Test=walk` (names in `DinoBodyTest.cpp`; `acts` plays everything in turn), `GroundMode=1` outside of the reserve, `TestShot=heart|lungs|gut|head|spine|leg|horn|front`, `TestShotAt=3`. `-TestBody=<name>` does the same for every puppet.
