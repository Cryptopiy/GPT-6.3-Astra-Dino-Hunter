[Русский · машинный перевод](CREATURE_ASSETS.ru.md)

<!-- archive -->

# Creature assets: files written by Assets/dinokit

Owner: trike_model. One folder per species: `Assets/build/dinos/<species>/`.

| File | What |
|---|---|
| `SK_<Species>[_Juvenile\|_OldBull]_LOD0.dmesh` | Nanite mesh, 0.6-1.2 M triangles |
| `..._LOD1.dmesh`, `..._LOD2.dmesh` | about 100 k and 25 k triangles, same slots in the same order, same bones |
| `..._Hit.dmesh` | 20-40 k triangles, closed, one slot, for bullet tests; `uv1` = region (see below) |
| `<Species>[_Juvenile\|_OldBull].json` | everything the game must know besides the skin |
| `T_<Species>_*.png` | textures |

## Mesh (`Tools/dmesh.py` container)

Unreal axes, centimetres, animal looks along +X, soles on Z = 0, origin on the ground under the hip joints.
Arrays: `pos, nrm, uv0, tri, mat, bone_idx (N,8) uint16, bone_w (N,8) float32` (sum 1, most vertices use 4 or fewer, sorted by weight).
Header: `slots` (list), `bones`: `[{"name", "parent": index, "pos": [cm], "quat": [x,y,z,w], "length": cm}]`, component space, parents first, no scale.

Slots, always in this order: `head`, `body`, `mouth`, `eye`. There is no cornea shell: the eyeball itself has the corneal bulge.
UV0: one texture set per slot; `head`, `body` and `mouth` each fill 0..1. The teeth belong to `head` (they use a patch of the nose horn).
`eye`: planar around the optical axis, pupil at (0.5, 0.5), equator of the ball at radius 0.42, corneal border at radius 0.27.

## Textures

`T_<Species>[_Juvenile|_OldBull]_<Head|Body|Mouth>_<D|N|M|R>.png`

| | R | G | B |
|---|---|---|---|
| `D` | albedo, sRGB, light of the sheets removed | | |
| `N` | normal, DirectX (green down); only what the LOD0 geometry does not carry | | |
| `M` | occlusion (large and in creases) | roughness | cavity (1 = ridge, 0 = bottom of a crease) |
| `R` | thin skin (frill, mouth) | accent pattern (orange pigment) for the colour variants | keratin (horns, beak, hooves); alpha: healed scars, to be faded in with age |

`Assets/build/dinokit/T_HideDetail_N.png`: tiling micro scales for all species, one tile = about 13 cm.
`python Assets/dinos/triceratops/make_import.py` writes `Assets/dinos/triceratops/import.json` (textures, instances of `M_DinoSkin` / `M_DinoEye`, meshes) for `DinoImport`.

## Bone frames

X along the bone toward its child, Z near "up" for the trunk, neck, tail, head, jaw, toes and near "forward" for scapula and leg bones, Y = Z x X.
Left and right use the same rule (they are NOT mirrored frames): the same rotation about Y bends both knees the same way.

- trunk: `root` (ground), `pelvis`, `spine_01..05`, `neck_01..03`, `head`, `jaw`, `tongue`, `tail_01..08`
- face: `eye_l/r` (origin = centre of the eyeball, X = optical axis), `lid_up_l/r`, `lid_lo_l/r` (origin = centre of the eyeball: rotate about the bone's Y to close)
- soft parts: `throat` (child of neck_02), `belly` (spine_02), `chest` (spine_04). Move them by a few cm for breathing, swallowing, swinging.
- hind leg: `thigh, shin, meta, foot, toe` + `_l/_r`, single toes `claw_1..4` (1 = inner) under `foot`
- fore leg: `scapula, humerus, forearm, hand, finger` + `_l/_r`, single toes `digit_1..5` under `hand`
- muscle helpers: `bulge_triceps, bulge_deltoid, bulge_thigh, bulge_ham, bulge_calf` + `_l/_r`: move outward (1-4 cm) or scale the offset with the bend of the joint. Leave them at rest and nothing is wrong.

## JSON

`local`, `a`, `b` are in bone space (cm), `ref` is the same point in component space of the reference pose.

- `mass_kg`, `bodies`: `{bone: {"mass", "com" (local)}}`, computed from the volume that every bone moves
- `feet`: four entries `leg` = HL, HR, FL, FR (order of `FDinoFootfall::Leg`), `chain` (bones from hip to toe), `sole` (centre of the pad on the ground), `heel`, `front`, `sole_len`, `sole_wid`, `toes[].tip`
- `points`: `eye_l/r, nostril_l/r, muzzle, beak_tip, mouth, horn_tip_l/r, horn_base_l/r, nose_horn_tip, frill_top, tail_tip, withers, rump`
- `organs`: capsules `{name, bone, a, b, r, effect}`; effect: `instant, fatal_fast, fatal, paralyse_fall, bone_break, bone, slow`
- `armour`: zones by `region`: share of the bullet's energy that the zone takes (`stop`), angle to the surface below which a bullet glances off (`ricochet_deg`), `thickness_cm`
- `bones`: the same list as in the mesh header

Region numbers in `uv1.x` of the hit mesh: 0 skin, 1 frill, 2 head, 3 horn, 4 beak, 5 hoof, 6 eye, 7 mouth.
