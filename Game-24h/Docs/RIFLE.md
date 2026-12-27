[Русский · машинный перевод](RIFLE.ru.md)

<!-- archive -->

# Rifle: model, rig, materials

Shape follows Style/08 (cameras of 08, 09 and 01 were solved against the model; the named points agree within a few pixels).
Files in `Source_Assets/rifle/`: `rifle.dmesh`, `cartridge.dmesh`, `case.dmesh`, `bullet.dmesh`, `rifle_rig.json`, textures `rifle_<slot>_{C,N,ORM}.png`.

## Space
File space of every dmesh here: metres, X to the muzzle, Y left, Z up. Origin = bone `rifle` = middle of the pistol grip.
The bore axis is parallel to X at y = 0, z = +0.045. The trigger blade is at x = +0.060. The scripts model in "bore millimetres"
(bore axis = X axis, trigger at x = 0): file = (bore - (-60, 0, -45)) / 1000.
Numbers below are file space. `rifle_rig.json` holds the exact values, always read them from there. The importer flips Y for Unreal, so signs of turns about X flip there.

## Bones (all world rotations are identity in the rest pose = bolt closed, cocked, safety forward)
| bone | parent | moves |
| --- | --- | --- |
| `rifle` | - | root |
| `shroud` | rifle | **slides**: translate along -X by 0 .. `bolt.travel_m` (0.108 m) |
| `bolt` | shroud | **turns** about +X by 0 .. `bolt.turn_deg` (-66 degrees, the knob goes up). Body, lugs, extractor, collar, handle, knob |
| `firing_pin` | shroud | cocking piece in the slope of the shroud: rest = cocked, +X 7 mm = fired |
| `trigger` | rifle | turns about Y, 6.5 degrees full pull (first stage 2.5) |
| `follower` | rifle | rest = empty (top). Down 9.8 mm per cartridge, 3 cartridges |
| `safety` | rifle | slider behind the shroud: rest = fire, -X 4.5 mm = safe |
| `floorplate` | rifle | turns about Y at its front end, 95 degrees open |
| `muzzle` `ejection` `chamber` `mag_top` `eye` `objective` `grip_r` `support_l` | rifle | sockets, no vertices |
| `knob` | bolt | centre of the ball, radius 12.3 mm (socket) |

The brief asked for one `bolt` bone that turns and slides. The shroud must slide without turning, so the slide sits on `shroud` and the turn on its child `bolt`.
Order when opening: turn first, slide second; closing: slide first, turn last. The travel is 108 mm, not 95: an 85 mm cartridge does not pass otherwise.
Checked with `Scripts/rifle/clearance.py`: the handle passes the eyepiece with 1.1 mm at 40 % of the travel and the wood with 0.5 mm when closed. Do not turn further than -66 degrees while sliding.

- `chamber`: put the origin of `cartridge` / `case` here when the round is chambered (it moves with the bolt face: while it is held by the bolt, parent it to `shroud`).
- `mag_top`: origin of the top cartridge lying in the magazine, axis +X. The cartridge is laid in through the port on the upper right, under the scope (port 95 mm long).
- `ejection`: middle of the port. The case leaves to the right (-Y) and slightly up.
- `eye`: 90 mm behind the eyepiece lens on the optical axis. Lens centres and radii are in `scope`.
- Cartridge origin = centre of the case head, +X to the tip. Case 63.3 mm, overall 84.8 mm, bullet 7.82 mm. `bullet.dmesh` origin = its middle.

## Materials (slots of rifle.dmesh)
| slot | textures | notes |
| --- | --- | --- |
| `M_Rifle_Wood` | `rifle_wood_*` 4096, about 8 px/mm | ORM.B is **clear coat weight**, not metal (metal = 0). Clear coat roughness 0.22. Coat 0 in the checkering |
| `M_Rifle_Metal` | `rifle_metal_*` 4096, about 10 px/mm | ORM.B = metal |
| `M_Rifle_Scope` | `rifle_scope_*` 4096, about 12 px/mm | scope, rings, base, brass line, rubber pad, grip cap; ORM.B = metal. It is the part closest to the eye, therefore 4096 and not 2048 |
| `M_Rifle_LensEye`, `M_Rifle_LensFront` | none | UV0 is the lens disc in the unit square (0.5, 0.5 = axis). Glass over a black cone; draw the scope picture here |
| `M_Rifle_Brass` (cartridge, case, bullet) | `rifle_cartridge_*`, `rifle_case_*`, `rifle_bullet_*` 2048 | own UVs each, metal |

R of ORM = occlusion (bolt group and the rest were baked separately, so the open action is not black). Normals are OpenGL (green up).
The checkering (1.72 mm pitch, 0.55 mm deep) and all bevels are real geometry, the normal maps only carry pores, scratches, pebble and bead blast.

## Rebuild
1. `python Tools/slot.py blender -- "blender.exe" --factory-startup -b --python Scripts/rifle/build.py` (15 s) meshes, UVs, rig json.
2. the same with `Scripts/rifle/bake_ao.py` occlusion into `Work/rifle/ao_*.png`.
3. `python Scripts/rifle/textures.py wood metal scope brass` (1-2 min each, about 4 GB of RAM). `swatch` = quick look at the wood only.
4. `Scripts/rifle/render.py` (studio views, `open` 0..2, `clay` 3 = flipped triangles in magenta) and `Scripts/rifle/scene.py` (cameras of Style/08, 09, 01 from `cams.py`; run `env.py` first).
Code: `kit.py` (lathe, rounded extrusion, sweep, constrained Delaunay), `stock.py` (one parametric surface, silhouette tables on top), `metal.py` (everything else, main numbers on top).
UVs change with every change of the mesh: always run 1-3 together.
