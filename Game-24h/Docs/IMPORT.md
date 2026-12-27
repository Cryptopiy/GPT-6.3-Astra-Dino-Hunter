[Русский · машинный перевод](IMPORT.ru.md)

<!-- archive -->

# Import library: how to use (`unreal.DinoEditorLibrary`)

C++ in `Source/DinoHunterEditor/Import`. Get it: `python Tools/sb.py pull <sb> --own <your areas>`, build your sandbox. Everything runs in editor Python (`Tools/ued.py`).
Relative file paths start at the game folder, also from a sandbox. Any problem raises a Python exception with the reason. An unknown option name is an error (typos are caught).
Everything updates the asset IN PLACE: run a script again, references stay alive, slots keep their materials unless you pass new ones. Assets are saved unless `"save": false`.

## Space
Write files as `Tools/dmesh.py` says: metres, right handed, X forward, Y left, Z up, triangles counter-clockwise from outside, v up, OpenGL normal maps. The importer does the rest
(cm, Y flipped, quaternions (w,x,y,z) -> (w,-x,y,-z), v -> 1-v). Vertex colours, uv1..uv3 arrive in the material as the numbers in the file (checked: error < 1/255; v of every uv channel is flipped: `1-v`).

## Static mesh
```python
import unreal, json
L = unreal.DinoEditorLibrary
L.import_static_mesh("Source_Assets/x/rock.dmesh", "/Game/Rocks/SM_Rock_01", json.dumps({"materials": {"Rock": "/Game/Rocks/MI_Rock"}, "collision": "convex:4"}))
```
Options (default): `materials` {slot: path, "*": path for all others}; `nanite` (true); `nanite_shape` "none" | "area" (keeps leaf area) | "voxel" (turns to voxels far away, for foliage);
`fallback_percent` 0..100 or `fallback_error` (fallback mesh: used by complex collision, hardware ray tracing, distance field source stays the full mesh); `keep_percent`, `trim_error`; `explicit_tangents` (false); `lerp_uvs` (true; false when uvs hold ids);
`max_edge_factor` (raise it when WPO bends large flat triangles); `position_precision`; `displacement_uv`;
`collision` "complex" (default) | "none" | "box" | "capsule" (upright) | "sphere" | "convex:N" (N=1 hull, N>1 decomposition, for anything that must simulate); `phys_material` path;
`df_scale` (1), `df_two_sided` (false; true for open leaf cards), `lumen_cards` (12); `bounds_extend` cm (for WPO);
`lods` [{"file": "x_lod1.dmesh", "screen": 0.3}, {"percent": 25, "screen": 0.1}] for `nanite: false`; `full_precision_uv`, `high_precision_tangents`, `recompute_tangents` (true = MikkTSpace; normals are always yours), `cpu_access`, `save`.

## Skeletal mesh, animations
```python
L.import_skeletal_mesh("Source_Assets/dinos/rex.dmesh", "/Game/Dinos/Rex/SK_Rex", json.dumps({"materials": {...}}))   # also makes /Game/Dinos/Rex/SK_Rex_Skeleton
L.import_animations("Source_Assets/dinos/rex_anims.dmesh", "/Game/Dinos/Rex/SK_Rex_Skeleton", "/Game/Dinos/Rex/Anims", json.dumps({"prefix": "A_Rex_"}))
```
Mesh options: `materials`, `skeleton` (use an existing one), nanite options as above (default `nanite` false), `lods` (files need the same bones and slot list), `influences` (12), `high_precision_weights`, `high_precision_tangents` (true), `full_precision_uv`, `bounds_extend`, `save`.
Animation options: `prefix`, `only` [names], `root_motion`, `additive`, `loop`, `interpolation` "linear"|"step", `save`. One animation = one asset. The file needs the bones and the anims, the mesh in it is ignored.

## Physics asset
`L.create_physics_asset("/Game/Dinos/Rex/SK_Rex", "Source_Assets/dinos/rex_physics.json")` -> `SK_Rex_Physics`, assigned to the mesh. Lengths in cm (`"units": "m"` for metres), axes as in the files (right handed).
```json
{"bodies": [{"bone": "thigh_l", "mass": 400, "shapes": [{"type": "capsule", "center": [40,0,0], "quat": [0.7071,0,0.7071,0], "length": 60, "radius": 20}]},
            {"bone": "head", "mass": 300, "type": "capsule", "space": "model", "from": [310,0,300], "to": [420,0,290], "radius": 35}],
 "constraints": [{"child": "thigh_l", "parent": "pelvis", "swing1": 40, "swing2": 15, "twist": 10, "soft": true, "stiffness": 50, "damping": 5}],
 "no_collision": [["thigh_l", "tail_1"]], "self_collision": true}
```
Shapes: capsule (along its Z; `length` without the caps, or `from`/`to`), sphere, box (`size` full), convex (`points`). `space`: "bone" (default) or "model" (rest pose, easiest). Body extras: `linear_damping`, `angular_damping`, `inertia_scale`, `physics` default|kinematic|simulated, `phys_material`, `collision_profile` (PhysicsActor).
Constraint frame = child bone: X is the twist axis, swing1 turns around Z, swing2 around Y; `axis_quat` turns the frame, `rest_quat` moves the middle of the range; 0 locks, 179+ frees. Constrained pairs never collide.

## Textures: `Scripts/ue/texlib.py`
```python
import texlib
texlib.tex("Source_Assets/bark/fir_C.png", "/Game/Trees/T_Fir_C")                          # type from the suffix
texlib.folder("Source_Assets/bark", "/Game/Trees", max_size=2048)                           # all *_C *_N *_ORM *_H *_M of a folder -> T_<name>
texlib.pack("/Game/Trees/T_Fir_ORM", ao="ao.png", rough="r.png", metal=0.0)                # pictures ("x.png:g" = green channel) or numbers
```
Unchanged file + options = skipped (hash kept in the asset), `force=True` imports anyway. In place, references stay.
| suffix | is | stored as | sampler in materials |
|---|---|---|---|
| `_C` | colour, sRGB; alpha is found by itself: mips keep the coverage at 0.5, colour bleeds under the transparent pixels | BC7 | Color |
| `_N` | OpenGL normal, green flipped at import | BC5 | Normal |
| `_ORM` | occlusion, roughness, metal or height, linear | BC1 (BC7 with alpha) | Masks |
| `_H` | height, linear; 16 bit PNG stays 16 bit | BC4 / R16F | Alpha / LinearColor |
| `_M` | masks, linear; grey picture = one channel | BC1, BC7, BC4 | Masks / LinearColor / Alpha |
Options: `type`, `compression` bc7 bc5 bc4 bc1 default g8 r16f rgba8 hdr bc6h ui, `srgb`, `flip_green`, `max_size` (cap, source kept), `resize` (shrinks the source: saves disk), `vt` (virtual texture; needs a VT sampler, matlib picks it), `coverage`, `bleed`, `address` wrap|clamp|mirror,
`mips` group|none|simple|sharpen, `composite_normal` "/Game/..T_x_N" (adds the lost normal detail to roughness in the far mips: use it for wet, shiny things), `never_stream`. `"solid:r,g,b"` instead of a file = one colour.
Neutral defaults: `/Game/Core/Defaults/T_White_C, T_Grey_C, T_Flat_N, T_Default_ORM, T_Mid_H, T_White_M, T_Black_M`.

## Materials: `Scripts/ue/matlib.py`
```python
import matlib
def main():
    m = matlib.Mat("/Game/Rocks/M_Rock", usage=["nanite", "instanced"], tangent_normal=False)
    uv = m.uv(0) * m.scalar("Tile", 1.0)
    c, n, orm = m.tex("Color", "C", uv), m.tex("Normal", "N", uv), m.tex("ORM", "ORM", uv)
    h = m.hlsl('''
        float3 nw = normalize(mul(N, Parameters.TangentToWorld));
        FDnWet w = DnWetSurface(C, R, nw, WNORMAL, 1, .5, WPOS, .6, MPC_Wetness, MPC_Puddles, MPC_Rain, MPC_GameSeconds);
        Rough = w.Rough; Nw = w.N; return w.Color;''', dict(C=c.rgb, N=n.rgb, R=orm.g), returns=3, outs=dict(Rough=1, Nw=3))
    m.out(BaseColor=h, Roughness=h.Rough, Normal=h.Nw, AmbientOcclusion=orm.r)
    yield from m.done()                                     # compile, wait, raise with the real shader errors, save
    matlib.instance("/Game/Rocks/MI_Rock", m, Color="/Game/Rocks/T_Rock_C", Tile=2.0)
```
- Run through `ued.py run`; `main()` must be a generator because of `m.done()`. Running again rebuilds the graph in place; instances and meshes keep their links.
- `Mat(path, shading=, blend=, domain=, two_sided=, usage=[...], tangent_normal=, clip=, displacement=(cm, center), **any UMaterial property)`. Names are loose: "TwoSidedFoliage", "Subsurface", "SingleLayerWater", "Unlit", "Masked", "PostProcess", "DeferredDecal"...
  `usage`: nanite instanced skeletal morph instanced_skinned spline sprites niagara_mesh ribbons water voxels... **Automatic usage is off: list what the material is used on**, else it shows as the grey default in the game. Skinned mesh with morphs: `["skeletal", "morph"]`.
- Nodes: `m.scalar(name, default, group, lo, hi)`, `m.vector`, `m.tex(name|None, kind, uv, default=, lod=)`, `m.texobj`, `m.switch(name, default, a, b)` (static), `m.mpc("Wetness")`, `m.uv(i)`, `m.wpos()`, `m.vcol()`, `m.camera()`, `m.random()`, `m.lerp`, `m.t2w`, `m.add("AnyExpressionClass", {input: pin}, prop=value)`. Pins take + - * / and `.r .rgb ...`.
- `m.hlsl(code, inputs, returns, outs, defines=, includes=)`: words wired by themselves: `MPC_<name>`, `WPOS`, `WPOS0` (without offsets; use it in WPO), `WNORMAL`, `PIXN`, `VCOL`, `CAM`, `OBJPOS`, `RND`, `UV0..3`, `TIME`, `FACE`, `SCREENPOS`, `TRAMPLE` + `TRAMPLESampler`, `RIPPLES` + `RIPPLESSampler`. MPC vectors are float4... use `.xy/.xyz`.
  `Parameters` is available (`Parameters.TangentToWorld`, `Parameters.SvPosition`).
- `m.out(...)`: BaseColor Metallic Specular Roughness Normal EmissiveColor Opacity OpacityMask WorldPositionOffset SubsurfaceColor AmbientOcclusion Refraction PixelDepthOffset Displacement CustomData0 CustomData1 CustomizedUVs0..7. Water: `m.water_out(scattering, absorption, phase)`.
- `matlib.instance(path, parent, **params)`: number, tuple, "/Game/.." texture, bool = switch; also `two_sided=`, `blend=`, `clip=`. A wrong parameter name raises and lists the right ones.
- `matlib.set_nature(SnowCover=.8)` sets MPC_Nature in the open editor world for look-dev pictures. `matlib.check(m, "/Game/..")` after `yield "shaders"` raises on errors.
- `tangent_normal=False` = the Normal output is in world space (needed to lay snow and water on it). The engine does not flip it on back faces of two sided materials: multiply with `FACE`.
- Derivatives: `ddx/ddy` work in custom code of Nanite and normal pixel passes, are 0 in ray hit shaders and do not exist in vertex shaders: guard with `#if DN_DERIV`.

## `Shaders/Nature.ush` (include `/Dino/Nature.ush`, automatic in `m.hlsl`)
World cm, Z up; `P` = absolute world position. All functions start with `Dn`.
| function | use |
|---|---|
| `DnHash21/22/31/33`, `DnNoise2/3` (0..1), `DnFbm2/3(p, octaves)` | hashes, smooth noise |
| `DnHeightBlend(w, ha, hb, soft)` | amount of B from the wanted amount and two heights |
| `DnTriplanar(T, S, P/size, N, sharp)`, `DnTriplanarNormal(...)` -> world normal | surfaces without uvs |
| `DnBlendNormals(base, detail)`, `DnNormalStrength`, `DnBumpNormal(P, N, height_cm)` | normals; the last one makes a world normal from a height |
| `DnLeafSeason(c, rnd, kind, SpringTint, AutumnTint)`, `DnGrassSeason`, `DnFernSeason` | colour of the season; kind 0 aspen yellow .. 1 maple red |
| `DnSnowMask(P, N, SnowCover, cavity)`, `DnSnowMaskLeaf`, `DnSnowSurface(P)` -> Color, Rough, Height cm, `DnSnowHeight`, `DnFrost` | snow |
| `DnWetSurface(albedo, rough, N, NG, ao, cavity, P, porosity, Wetness, Puddles, Rain, time)` -> Color, Rough, N, AO, Puddle; `DnRainRings` | rain: darker, glossier, film in cracks, puddles on flat ground, drop rings |
| `DnWindStrength(xy, WindDir, WindSpeed, WindGust, WindPhase)` | local wind, m/s; gust fronts run along WindDir |
| `DnGrassWind(P, Root, Len, rnd, stiff, flutter, wind..., TRAMPLE, TRAMPLESampler, TrampleOrigin, TrampleSize)` | WPO for grass, ferns, small plants; keeps the blade length; lies down where trampled |
| `DnTreeSway`, `DnLeafWind`, `DnBend` | WPO for trees, leaves, anything |
In WPO always pass `WPOS0`, never `WPOS`. Rain rings and wind use `MPC_GameSeconds` / `MPC_WindPhase`: code must advance them, they are not the engine clock.

## `/Game/Core`
`MPC_Nature` (all names of NATURE_PARAMS.md, defaults = clear summer morning), `RT_Trample` 1024 RGBA16F, `RT_Ripples` 1024 RG16F, `Defaults/`, `M_Solid`, `M_Leaf`, `M_LeafMasked`. Scripts: `Scripts/ue/core_assets.py`, `core_materials.py`.
- `M_Solid`: Color, Normal, ORM, Tile, Tint, NormalStrength, RoughnessMul/Add, AoStrength, MetallicMul, InstanceVariation | DetailNormal, DetailTile, DetailStrength | UseMoss (switch), MossColor, MossTileCm, MossAmount, MossTint, MossBumpCm | Porosity, WetAmount, SnowAmount.
- `M_Leaf` (opaque, for modelled leaves: the fast one with Nanite), `M_LeafMasked` (cards; alpha of Color): Color, Normal, ORT (occlusion, roughness, **transmission**), Tint, TransmissionTint, Transmission, NormalStrength, RoughnessMul, AoStrength, LeafVariation | AutumnKind, SeasonAmount, SnowAmount |
  WindPlant (switch: on = grass/fern bending from the pivot, off = tree sway + leaf flutter), PlantHeightCm, Stiffness, FlutterCm, SnowBendCm, WindAmount.
  Vertex colour of leaf meshes: R flutter weight (0 stem .. 1 tip), G random per leaf, B sway of the branch, A occlusion.

## Helpers
`L.get_num_compiling()` (used by `yield "shaders"`), `L.get_material_errors(material)` -> list of real shader errors, empty = fine (after `yield "shaders"`).
Proof: `Scripts/import/make_test_assets.py` then `Scripts/ue/tests/import_stage1.py`, pictures in `Work/import/`.
Give `shot.take` an absolute path (`ROOT + "/Work/..."`): a relative one lands in the sandbox folder.
