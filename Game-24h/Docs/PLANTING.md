[Русский · машинный перевод](PLANTING.ru.md)

<!-- archive -->

# Planting the reserve (sandbox `gcv`)

Big things are planted offline and stored (`Scripts/planting/plant_world.py` -> `ADinoForest`). Small things are never stored: `ADinoGroundCover` grows them around the camera from maps and a json.

## Run
```
python Scripts/planting/plant_world.py            # Source_Assets/world -> scatter/*.npz, Content/Data/{cover.bin, forest.dfor, forest_far.dfor, views.json}
      --src DIR --out DIR --data DIR  --seed 7  --qa (plans and density maps in Work/planting/qa)  --nofar  --noviews
python Scripts/planting/make_types_json.py        # Content/Data/scatter_types.json: picks a real mesh as soon as its .uasset exists, else a stand-in (plant_world calls it itself)
python Scripts/planting/standins.py ; ued.py run Scripts/ue/planting_standins.py      # stand-in shapes /Game/Planting/Standin/SM_<type>
python Tools/ued.py --sb gcv run Scripts/ue/planting_build.py --args '{"save": true}'  # the two actors into L_Reserve, then pictures of the named views
python Tools/ued.py --sb gcv run Scripts/ue/planting_look.py --args '{"views": ["Lake"], "data": "Work/planting/data"}'   # the same without the final map
```
Run again after every change of `height.npy` / `maps.npz`: heights of all instances and the composition of the views come from them. Peak memory ~3 GB.
`maps.npz: stream` may be a distance in metres (terrain team) or a 0..1 strength: values above 1.5 mean distance.

## Offline planter: what decides what
- Types, nominal size, trunk and crown radius: `types_.py`. Names are the contract with trees/ground/plants teams: mesh `/Game/Trees/SM_<type>` (or `/Game/Plants`, `/Game/Ground`), variants `SM_<type>_bare`, `_autumn`, `_snow`. Instance scale refers to the nominal height there.
- Order: views -> gaps (fallen giants, 4-17 m) -> giants -> main canopy -> aspen clones -> firs between them -> meadow trees -> light from the crowns -> edge trees get branches to the ground -> young trees, snags, saplings, shrubs in the light -> rocks -> dead wood. Every later thing keeps away from what already stands.
- Spacing is dart throwing with a random radius per tree (lognormal) times noise, so there are pairs, clumps and holes. Stand age patches of ~200 m switch between pole wood and open old stands. Cedar follows moisture.
- Trails stay free: nothing solid closer than 1.6 m + own radius to the trail line. Logs may end at a trail, never cross it.
- Named views: `views.py`, positions given by the pixel column of the Style picture and the distance in metres, plus open wedges and painted ground cover. Cameras: `Content/Data/views.json` (OldForest and Stream are searched on the trail and stream maps, so they move when the terrain changes).

## Ground cover: `ADinoGroundCover` (Source/DinoHunter/Ground)
- `Content/Data/groundcover.json`, one plant kind per line. Keys: `tier` (0/1/2 = 8/16/32 m cells), `per_m2` highest density, `near`/`far` (every plant is visible to its own random distance between the two; `falloff` > 1 thins faster), `fade` m of growing in, `meshes` (path or {mesh, w, scale}), `scale` [min, max], `align` to the ground 0..1, `tilt`, `sink` m, `height` and `area` (m, m2 per plant: used by the stealth queries), `shadow` m, `wpo` m (wind distance), `clear` m to trunks, rocks, logs.
  Ramps `[0 at, 1 at]` or `[0 at, 1 at, 1 until, 0 at]`: `moisture`, `light`, `slope` (deg), `depth` (m of water, default dry only), `trail` (m), `shore` (m, negative in water), `decid`, `stream`. `zones`: weights of oldforest, youngforest, aspen, meadow; willow, gravel, rock, marsh, camp count the same way (all nine are averaged; until 25 December they were factors, and since the terrain zones exclude each other, three quarters of those areas stayed without a single plant or pebble).
  Extras: `trail_edge`/`trail_at`/`trail_width`, `trunk`/`rock`/`log` [amount, reach m], `stream_add`, `decid_add`, `patches` [[size m, noise low, noise high, floor], ...], `paint` {view paint: density share}, `season` [[season 0..4, amount], ...], `scale_by_light`, `scale_by_density`, `off`.
- **Closed cover** (25 December) is made of patches of 1.2-1.4 m that thin out at the rim, not of single tufts: `turf_meadow` (820 blades), `turf_short` (sward with trefoil and rose leaves), `herbs`, `forest_mat` (needles, scales, twigs), `moss`. Above them single plants. A tuft of the first version covered 0.05-0.1 m2, a patch covers 1 m2.
  Moisture of the woods is .3 on average: ramps that start at .3 leave half of the forest bare. Trails: plants begin at 0.6 m from the middle, `trail_edge` makes the lush rim. New kinds need a line in `ClearingCover` (GroundCover.cpp) to grow in the camp clearing.
- Custom data of every instance: 0 random, 1 colour variation (patchy), 2 light 0..1, 3 scale.
- A worker builds cells and decides sizes (a pure function of the camera place: no time state, same picture every time), the game thread copies changed instances for at most `BudgetMs`. A jump over 35 m rebuilds at once.
- C++/Blueprint: `ADinoGroundCover::Get(World)->CoverHeightAt(x, y)` (cm), `CoverDensityAt(x, y, MinHeight)` 0..1, work everywhere on the map; `FlushAt`, `Reload` (json again), `GetStats`, `DensityScale`, `RadiusScale`, `SeasonOverride` (-1 = `Season` of MPC_Nature).

## Files
- `cover.bin`: "DCOVER1\0", u32 json length, json (half, h0, hs, arrays: dtype, shape, offset, packed, raw), zlib blocks. height u16 4033^2 (z = v*hs + h0), u8 rasters 2017^2 (light, trail 0.1 m, shore 0.25 m - 32, depth 1 cm, stream, decid, paint, paint_v), 1009^2 (moisture, zones); `discs` x y r kind (0 trunk, 1 rock), `logs` x0 y0 x1 y1 r. All metres, index [north, east].
- `scatter/<tree|small|shrub|log|rock>.npz`: type_names, type, pos (m, X north, Y east), quat (x,y,z,w, Unreal axes), scale, tint, tag (1 = placed by hand).
- `.dfor`: Docs/FOLIAGE_TECH.md.
