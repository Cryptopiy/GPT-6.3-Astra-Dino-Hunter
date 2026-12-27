[Русский · машинный перевод](TERRAIN.ru.md)

<!-- archive -->

# Terrain of the reserve (sandbox `ter`)

## Run
```
bash Work/world/bg.sh full.log gen.py              # = python Tools/slot.py gpu -- python gen.py inside Scripts/world: everything (writes all files below)
   gen.py --half        1.5 m preview, only Work/world/half        (stages are cached in Work/world/cache by the text of the scripts)        --no-write  only Work/world/full
python Tools/slot.py gpu -- python Scripts/world/views.py half|full [Lake River ... air_lake air_river air_peaks air_all]   # quick pictures, cones = trees, cmp_*.jpg next to Style
python Scripts/world/check.py half|full            # numbers: reachability, trail slopes, water
python Tools/ued.py --sb ter run Scripts/ue/world_build.py [--args '{"steps":["landscape","backdrop","views"]}'] --timeout 1500     # L_Reserve from the files
python Tools/ued.py --sb ter run Scripts/ue/world_test.py                                                                         # landscape and C++ reader against the numpy files
```
After a new `height.npy`: run `world_build.py`, then planting, water, nature map and audio map again (Docs/PLANTING.md, WATER.md, NATURE.md, AUDIO.md).
To move things: `Scripts/world/geo.py` holds all geography (lake outline, river line, control heights, peak skeleton, views); trails: `LINKS`/`N` and ponds: `PONDS` in `gen.py`; islands: `ISLANDS` in `near.py`.

## How it is made
- `far.py`: control heights (thin plate) + ridged noise, landscape evolution (implicit stream power erosion on the whole drainage tree by pointer doubling, random D8 so no grid directions, talus, diffusion) at 24 -> 12 m; twin peaks 6 -> 3 m
  from a skeleton of crest and buttresses. The skyline of Style/01 is traced in `geo.py`; the high ground is scaled by azimuth so the crest seen from the view "Lake" equals the picture.
- `near.py`: the square at 6 -> 3 -> 1.5 m; lake, river floodplain and gorge are the base level, so valleys drain into them. Then exact profiles at 0.75 m: river (pools on bends with cut banks outside and gravel bars inside, riffles between, islands),
  lake shelves, streams (accumulation > 11 ha, stepped monotone bed), rim walls. `gen.py`: ponds, micro relief, trails (least cost paths, shared parts get wider and deeper), `guard` closes every place where one could walk out.

## Files in Source_Assets/world (index [north, east], metres)
- `height.npy` float32 4033^2, 0.75 m, first sample at -1512. `layers.npy` uint8 (7, 4033, 4033): ForestFloor, Mud, Moss, Grass, Gravel, Rock, LakeBed, sum 255.
- `maps.npz` 2017^2, 1.5 m: names as in WORLD.md. `shore` is measured on the 0.75 m grid; `stream`, `trail` are distances in m, cut at 60 and 40. `water_z` covers lake, river, streams, ponds, gorge. River water sticks to `lines.npz`.
- `lines.npz`: `kind` (0 trail, 1 stream or outlet, 2 river), `name`, `start` (offsets), `points` (x, y, z, full width): z = water surface, for trails the ground; streams and river run downstream. `ponds` (x, y, radius, water z). `river_extra` per river point: s, half width left, right, pool 0..1, curvature.
- `backdrop_near|peaks|far.dmesh`: 12 km around, one surface cut in three, border vertices are the border samples of the landscape, 4 m skirt under the edge. Vertex colour: R summer snow (couloirs, aprons), G forest cover, B bare rock, A occlusion. UV0 = (x, y) / 24576 + 0.5 (x north, y east).
- `backdrop_maps.npz`: height, forest, snow 1025^2, 24 m, from -12288 (for far trees).

## Content/Data/world.bin (little endian, values in Unreal cm and cm/s)
Head 24 bytes: u32 magic 0x444C5744, u32 version 1, i32 grids, i32 lines, i64 position of the lines. Then per grid 48 bytes: char name[16], i32 n, f32 step, f32 origin (-151200), i32 type (0 u8, 1 i8, 2 u16, 3 i16, 4 f32), f32 scale, f32 offset, i64 position.
Value = raw * scale + offset, index x * n + y. Grids: height, water_z (65535 = dry), flow_x, flow_y, shore, surface (EWorldSurface), trail, stream (cut at 6375), canopy, moisture at 150 cm; z_* at 300 cm. Lines: i32 kind, i32 count, then count x (x, y, z, width) f32.

## C++ `UWorldMapSubsystem` (Source/DinoHunter/World/WorldMap.h)
Engine subsystem, loads the file at start (`UWorldMapSubsystem::Get()`, `IsLoaded()`); everything in world cm: `HeightAt NormalAt SlopeAt WaterAt DepthAt SurfaceAt GroundAt ZoneAt ZoneWeight TrailDistance StreamDistance ShoreDistance CanopyAt MoistureAt RandomPointInZone NearestShorePoint IsWalkable GetLines`.
HeightAt is the 1.5 m grid: use it for AI and sound, trace the landscape when a foot must touch. `Content/Data` has to be staged as non-UFS or UFS files in the packaged game (`+DirectoriesToAlwaysStageAsUFS=(Path="Data")`).

## Unreal
`unreal.DinoWorldLibrary` (Source/DinoHunterEditor/World): `build_landscape`, `is_landscape_ready`, `trace_ground`, `query_world_map`. In 5.8 `ALandscapeProxy::Import` still works headless: it fills the final data and one default edit layer.
Landscape 32 x 32 components of 126 quads, 75 cm, uint16 spread over the real height range (step < 1 cm), Nanite on, collision mip 0. Layer infos `/Game/World/Layers/LI_*` with physical materials `/Game/World/Phys/PM_*`.
Surface types (they need names in the project settings): 1 Dirt, 2 Mud, 3 Moss, 4 Grass, 5 Gravel, 6 Rock, 7 Water, 8 Snow (code only), 9 Silt.
`world_build.py` replaces the landscape actor but keeps its material; backdrop meshes are updated in place and keep theirs. `M_GroundPlaceholder` and `M_BackdropPlaceholder` are placeholders for the ground team.
