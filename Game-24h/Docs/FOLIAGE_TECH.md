[Русский · машинный перевод](FOLIAGE_TECH.ru.md)

<!-- archive -->

# Foliage technology: decision, limits, formats (foliage team)

STATUS 23:45: decision made from measurements, `build_tree` and `ADinoForest` are compiled and tested next (see the end of the file for state).

## Decision (valid for trees, bushes, ferns, everything that grows)
1. **Static Nanite meshes and static Nanite assemblies** (UStaticMesh) in plain InstancedStaticMesh components. NOT skeletal assemblies with DynamicWind: they cost the same, but have no distance field, so the inside of the forest glows blue-white.
2. **Opaque leaf geometry**, two sided, shape cut along the outline. No masked cards. Nanite `nanite_shape: "voxel"` for everything with leaves, or crowns vanish in the distance.
3. **Wind by World Position Offset** in the material (trees: `Shaders/TreeWind.ush`). It is nearly free in the main view, even at every distance.
4. **Wind never goes into the shadow map**: `ShadowPassSwitch` (UMaterialExpressionShadowReplace) gives 0 wind to the shadow pass AND the component has `ShadowCacheInvalidationBehavior = Rigid` (ADinoForest does that). This is the whole trick: wind that redraws shadows costs 20-50 ms, without it 0.6 ms.
5. Every material on a voxel/Nanite mesh needs usage flags **Nanite, InstancedStaticMeshes and Voxels** (`used_with_voxels`); without "Voxels" the game silently shows the grey checker default material.
6. `r.Shadow.Virtual.ResolutionLodBiasDirectional` / `...Moving`: the Epic default -1.5 is four times too expensive for a forest. Use 0 (Epic preset) and 1 (cheap preset).

## Numbers (RTX 5070, 2560x1440, TSR at 58 %, closed forest: 9 000 trees of 30-53 m every 7.5 m to 400 m, 44 000 more to 1.7 km, eye height). GPU ms, card partly shared, so compare columns, not absolute values
| Variant | GPU total | shadow maps | Nanite visibility | note |
|---|---|---|---|---|
| empty scene | 3.8 | 0.4 | 0.2 | |
| skeletal assembly, DynamicWind everywhere | 23.9 | 18.4 | 1.7 | interior far too bright |
| skeletal, wind only near | 23.6 | 18.3 | 1.6 | same |
| static assembly, no wind | 8.4 | 0.7 | 1.5 | interior correctly dark |
| static, masked instead of opaque needles | 8.1 | 0.7 | 1.5 | (first test with failing materials, being repeated) |
| static, WPO wind redraws shadows, 40 m / everywhere | 26.6 / 27.2 | 21 / 21.5 | 1.6 | |
| **static, WPO wind, shadow map without wind (chosen)** | **9.0** | **0.7** | **2.5** | walking and turning: 10.0 |
| WPO in shadows with shadow bias 0 / +1 | 13.8 / 12.3 | 6.7 / 3.0 | 2.4 | fallback if moving sun flecks are wanted |

## Trees: `unreal.DinoFoliageLibrary.build_tree(json_file, asset_path)`
**No C++ build at hand? `import treebuild; treebuild.build(json_file, asset_path)` (Scripts/ue/treebuild.py) does the same in pure editor Python with any editor that has the Import library.**
Makes one static Nanite assembly from a trunk mesh and thousands of instances of a few twig meshes, plus its variants. In place, references survive. Example: `Scripts/foliage/example_tree.py` (writes the files), `Scripts/ue/tests/example_tree_build.py` (materials, build, pictures).
```json
{"trunk": {"file": "fir_a_trunk.dmesh", "options": {}},
 "parts": [{"name": "FirTwig0", "file": "fir_twig0.dmesh"}, {"name": "FirTwigBare", "file": "fir_twig_bare.dmesh"}, {"name": "Cone", "asset": "/Game/Trees/Parts/SM_Cone"}],
 "part_folder": "/Game/Trees/Parts",
 "materials": {"Bark": "/Game/Trees/MI_FirBark", "Needles": "/Game/Trees/MI_FirNeedles"},
 "instances": [[0, x, y, z, qw, qx, qy, qz, scale], [1, x, y, z, qw, qx, qy, qz, sx, sy, sz]],
 "variants": {"Bare": {"replace": {"FirTwig0": "FirTwigBare"}}, "Snow": {"trunk": "fir_a_trunk_snow.dmesh", "replace": {}}, "Thin": {"drop": ["Cone"]}},
 "df_proxy": "optional simple closed mesh used for the distance field"}
```
- Files are found next to the json or from the game folder. Same space as every .dmesh (metres, Z up, Y left). Twig parts: foot at the origin, growing along +X, upper side +Z; the instance places that.
- Trunk = trunk and all boughs as one mesh with bark uv. Slots with the same name in trunk and parts become one slot. `options` = options of `import_static_mesh` (default voxel shape, no collision).
- A part is imported to `<part_folder>/SM_<name>` and only again when its file or options change, so many trees should share the same 3-8 parts. Variants become `<asset_path>_<name>`.
- Vertex colour of the parts: R = 0 at the twig foot .. 1 at the tip, G = random per leaf, B = 1 on leaves that flutter (0 on wood). Trunk: 0.

## Wind: `Scripts/ue/treewind.py` + `Shaders/TreeWind.ush`
`treewind.connect(material, height_m=38, reach_m=5, sway=1, bough=1, twig=1, flutter=1, snow_load=1, fade_m=(110,140))` wires the World Position Offset of a material (reads MPC_Nature when it exists), includes the ShadowPassSwitch and the usage flags. Parameters `TW_*` can be changed in instances: Height and Reach must be those of the tree, so use one bark and one leaf instance per tree size class. Aspen: `flutter=2.5, bough=1.2, sway=1.3`. The fade must end before `wind_dist` of the forest type, or the crown jumps when the engine switches WPO off.

## Forest at runtime: `ADinoForest` (Source/DinoHunter/Foliage/DinoForest.h)
List file `.dfor`, written by `Scripts/foliage/forestio.py` (types + instances in metres, x north, y EAST, z up; the docstring is the format). Full size example: `Scripts/foliage/make_test_forest.py`. Put it under `Content/Data/` and into `Files` of the actor, or call `LoadList`.
- `SetState("bare" | "snow" | "leaf", ComponentsPerFrame)` swaps the mesh of every type that has that state; `SetTypeHidden`.
- `TrunksInRadius`, `FirstTrunkHit(A, B)` (bullets, animal paths), `CoverAlong(A, B)` = optical depth for animal eyes (visibility = exp(-depth)), `CoverAt`. All const, safe from worker threads after loading.
- `RegisterMover(Actor)`: only around registered actors (player, dinosaurs, ragdolls) trunks get real capsules and boulders their mesh collision, from a pool, 12 m around, updated 10 times a second. Unregistered things fall through trees.

## Warning: Nanite voxels do not move with World Position Offset (engine 5.8)
With `nanite_shape: "voxel"` a crown turns from triangles to voxels already at 15-40 m. Voxels ignore WPO, but the base pass still computes motion vectors from it: TSR then smears the whole crown (seen in our test, Work/fol/crop.png).
`Shaders/TreeWind.ush` returns no wind in the voxel shading permutation (`NANITE_SHADING_PASS_FORCE_VOXELS`), which removes the smear. **Every other WPO material on a voxel mesh (bushes, ferns, grass) needs the same line**:
```hlsl
#if defined(NANITE_SHADING_PASS_FORCE_VOXELS) && NANITE_SHADING_PASS_FORCE_VOXELS
  return 0;
#endif
```
So that trees sway further away, `build_tree` with `"near": true` makes a second mesh `<path>_Near` (triangles at every distance, `nanite_shape: "area"`), used inside `near_dist` (type key `"near": {"leaf": ..., "bare": ...}` in the .dfor). Costs are being measured. Small plants that are only drawn close should simply use `"area"`.
