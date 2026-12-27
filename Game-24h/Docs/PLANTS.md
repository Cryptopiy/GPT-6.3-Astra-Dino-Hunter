[Русский · машинный перевод](PLANTS.ru.md)

<!-- archive -->

# Undergrowth (Scripts/plants, /Game/Plants)

Every plant is opaque Nanite geometry cut out of scan sheets made by Astra, assembled by botanical rules in Python. One mesh covers all seasons: the material turns, drops and snows the leaves.

## Run
```
python Scripts/plants/run.py Scripts/plants/species.py [SM_SwordFern Moss ...] [--atlas]     # -> Source_Assets/plants/SM_*.dmesh, T_*.png (no name = everything)
python Tools/ued.py --sb pla run Scripts/ue/plants_import.py --args '{"material":1}'          # M_Plant, MI_*, textures, meshes; only what changed on disk
python Tools/ued.py --sb pla run Scripts/ue/plants_stage.py --args '{"plants":["SM_Sorrel_A"],"out":"Work/plants/s_{}.png","light":"gray","nature":{"SnowCover":0.6}}'
python Tools/ued.py --sb pla run Scripts/ue/plants_patch.py --args '{"patch":"forest","light":"over","out":"Work/plants/pf_{}.png"}'   # or meadow; "frames":8,"dt":0.4 for wind
```
`run.py` waits for free memory and retries. Generators are seeded by the plant name: the same name always gives the same plant.

## Files
- `cutout.py`: sheet -> separate specimens (`Sheet`), atlas textures (sheet in the left upper 1792 px, four stem strips on the right, colour bled outwards), `flat_leaves` (contour + midrib triangulation; bases left|bottom|centre|auto), `simple_leaves` (8 triangles, for `_Far`), `zigzag_leaves` (moss shoots). `twig=` cuts single leaves off twig sheets, `frond=` cuts pinnae off whole fronds, `palette=` paints an autumn version.
- `plantkit.py`: curves, `leaf` (droop, fold, curl, twist, palmate folding), `ribbon`, `tube`, ambient occlusion, export. `species.py`: all plants. `grassatlas.py`: shared atlas of grasses, sedge, reed. `make_jobs.py`: the Astra prompts.
- `Shaders/Plants.ush` + `Scripts/ue/plants_lib.py` (`MI` = parameters per species).

## Vertex data
COL.r bend 0 foot .. 1 top, COL.g random per leaf/blade, COL.b flutter (leaf edge), COL.a ambient occlusion. UV0 atlas, UV1 = foot of the leaf x,y in m (Unreal axes), UV2 = foot z in m, leaf flag (1 = tissue, 0 = stem).

## M_Plant
Two sided foliage, opaque. Wind strength from `DnWindStrength` (Nature.ush); shadow pass gets no wind (ShadowReplace), components need `ShadowCacheInvalidationBehavior = Rigid`. Trample from RT_Trample. Meshes use `nanite_shape: "area"`: voxels turned ferns into blocks at 1.5 m.
Instance parameters: `SeasonMode` (weights of AutumnTint, FernDead, GrassDry: texture C -> A, every leaf at its own moment), `LeafDrop` (x LeafFall: leaves collapse to their foot; needs WPO, so use the `_Bare` mesh beyond the WPO distance), `Bend`, `Flutter`, `Trample`, `SnowBend`, `SnowAmount`, `Rough`, `SubAmount`, `BackPale`, `Vary`, `Tint`, `Drops`/`DropScale` (water drops when Wetness or Rain, nearer than 9 m).

## Ground cover patches (species.py, "closed ground cover")
`SM_TurfMeadow_A/B/C/_Far` (11 000 / 2 100 triangles, 50/36/62 cm), `SM_TurfShort_A/B/_Far` (17-24 cm), `SM_Herbs_A/B/C/_Far` (rose, hazel, maple seedlings, 12-30 cm), `SM_ForestMat_A/B/C`, `SM_Roots_A/B` (bare roots over trails). The rose sheet also holds flowers and hips: use `rose_leaves()`.
Grass and moss were lime green: `Tint`, `SubAmount` of MI_Grass and MI_Moss, and warm/cool patches of 3-8 m in `FPlants::Shade` (x Vary).
