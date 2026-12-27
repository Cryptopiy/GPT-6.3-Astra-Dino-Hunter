[Русский · машинный перевод](GROUND.ru.md)

<!-- archive -->

# Ground, rocks, dead wood (sandbox `gro`, editor only)

## Rebuild
```
python Scripts/ground/ref_jobs.py ; python Tools/ref.py --jobs Work/jobs/ground_tex.json      # Astra pictures
python Scripts/ground/textures.py [name ...]      # tileable sets -> Source_Assets/ground/tex, QA sheets Work/ground/qa (2x2 tiling | height | lit)
python Scripts/ground/worldmaps.py                # terrain maps -> WorldA/B.png (run again after a new terrain)
python Scripts/ground/gen.py [names]              # all meshes, one process per mesh with retries -> Source_Assets/ground/mesh ; Scripts/ground/litter.py ; Scripts/ground/patch.py (test grounds)
python Scripts/ground/go.py steps.json            # editor: steps = [["ue_textures.py", {}], ["ue_materials.py", {}], ["ue_import.py", {"only": ["Boulder"]}], ["ue_apply.py", {}], ["ue_scene.py", {"scene": "trail"}]]
```
Files: `geo.py` kit (noise, dense distance field grid, surface nets, height maps as relief, moss sprigs, snow caps), `rocks.py`, `wood.py`, `litter.py`, `Shaders/Ground.ush` (all shading), `gmat.py` (material builder), `ue_*.py` editor side.

## Textures: /Game/Ground/Textures
Everything sits in two Texture2DArrays, 19 slices 2048, BC7: `TA_Ground_CH` (colour sRGB + height in alpha) and `TA_Ground_NRO` (normal xy with green = image up, roughness, occlusion). Slice numbers `G_*`, tile size and relief per slice: `GSet` at the top of `Shaders/Ground.ush`; brightness, contrast, normal strength per layer: `GTone`.
0 forest_floor 1 mud_wet 2 moss_dense 3 meadow_soil 4 gravel_river 5 rock_cliff 6 lake_silt 7 riverbed 8 granite_lichen 9 litter_aspen 10 thatch_dry 11 snow_fresh 12 snow_crust 13 wood_silver 14 wood_rotten 15 bark_douglasfir 16 mountain_rock 17 forest_top 18 alpine_meadow.
Any material may use them: `#include "/Dino/Ground.ush"`, fill `GTex`, call `gPlanar` (never repeats: two randomly turned copies joined by height) or `gTri` (triplanar in world space).
Albedo is set to physical means (linear): mud .07, floor .06, moss .105, granite .24, gravel .26, silver wood .30, fresh snow .78.

## Vertex colours of every ground mesh (linear)
R cavity 0..1, G moss amount (on `MossSprig`: 0 foot .. 1 tip), B rock tone / wood: 0 bark .. 1 bare wood, A random per stone, sprig, leaf.

## M_Reserve, look of 25 December: what was wrong and what decides the picture
- **The cause of the "asphalt": `MapA`/`MapB` of the saved M_Reserve pointed to the engine's black texture** (the material was built before T_WorldA/B existed). Black = "1 m under water": always wet, dark, mirror-like, no trails, no canopy. `ue_materials.py` now stops when the maps are missing. Order: `ue_textures.py`, then `ue_materials.py`.
- World maps are `never_stream`, no mips (a Custom node gives the streamer no size), and their alpha is never 0: Unreal's PNG import repaints the colour of pixels with alpha 0, 99 % of both maps were wrong.
- Saving an asset fails silently while a game of another team has it open: M_Reserve stayed two days old. `gmat.save` tries for 4 minutes, then raises.
- Dry soil has specular .07: with .35 the blue sky mirrored in it was brighter than the brown soil. Mud damp only darkens, gloss comes from Wetness, the band above the water and hollows in the mud.
- `gMixLayers`: weights are normalised before the noise (sums above 1 gave black holes). Between the painted layers live: worn trail (mud, 25-75 cm from the middle, 2.6 cm deep), litter rim, creeping moss by moisture, old leaves, thatch.
- `GroundSurf`: tone at 70 cm and 23 cm, 2.6 and 7 m; under closed grass the soil is darker; beyond 26-76 m (`sward`) and 30-70 m (`wood`) the ground takes the colour of the grass or undergrowth, because no plants are drawn there. Follows GrassDry.

## Check pictures and cost
`python Scripts/ground/views.py`, then `bash Scripts/ground/look.sh Work/ground/lk/std.json 12 <out prefix> Summer 10 1600x900`: six named cameras + trails, gravel bar, close-ups in one game run (2.5 s rest per view: after a jump Nanite shows coarse blocks for 1-2 s).
`python Scripts/ground/gpu.py <label> [season] [--walk]`: GPU ms per pass at 2560x1440, or frame times at 5 m/s. Base colour only: add `"-ExecCmds=ShowFlag.VisualizeBuffer 1,r.BufferVisualizationTarget BaseColor"`.
`bash Scripts/ground/ued.sh <script> '<json>'`: editor job with retries.
