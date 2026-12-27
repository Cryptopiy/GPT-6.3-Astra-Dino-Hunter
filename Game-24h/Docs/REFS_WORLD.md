[Русский · машинный перевод](REFS_WORLD.ru.md)

<!-- archive -->

# Nature reference pictures

Made by GPT 6.3 Astra. Prompts: `Scripts/refs_world/make_jobs.py` (writes `Work/jobs/world_*.json`), real log of every picture: `References/index.jsonl`.
Tools: `Scripts/refs_world/sheet.py` contact sheets (`--offset` rolls by half to show seams), `check_tex.py` seam and height alignment numbers,
`fix_seams.py` makes a map wrap (used on all `_H`; untouched originals in `Work/refs_world/orig/`). `_v1` files are rejected versions, do not use.
Prompt lesson for cut-outs: "unretouched DSLR macro photo of plant parts on a light table, not a botanical illustration" gives a photo; the words "botanical / scan sheet" give a drawn look.

## A. Cut-out sheets, `References/foliage_sheets/`, 1254 x 1254, nothing touches or is cropped
Background is 253-255 white with faint grain: cut at min(R,G,B) < ~245 and bleed the edge colour outward. `white_flowers` and `lichen_pieces` are on BLACK (pale parts). Greens are
more vivid than in the Style pictures: multiply saturation by about 0.75-0.85. Cut ends / stalks point down.

| File | Content | Notes |
|---|---|---|
| fir_sprays | 5 living Douglas fir sprays, 1 dead | second version, real needle gaps; sprays 35-45 cm |
| cedar_sprays | 5 cedar sprays, 1 dead orange | second version, asymmetric and flat; scale leaves about 1.5x too coarse, use them smaller |
| aspen_leaves_green / _yellow / _brown | the same 12 leaves, 4 x 3, 3 of them undersides | the three seasons line up pixel by pixel: one alpha mask, blend colours by season. Brown has a few extra holes |
| aspen_twigs_green | 5 twigs with leaves | leaves large against the twig, good for hero twigs |
| vine_maple_twigs | 3 vine maple, 3 hazel | |
| blueberry_twigs | 7 twigs, 5 with berries | |
| willow_twigs | 7 twigs, green and silvery sides | |
| swordfern_fronds | 5 straight whole fronds, one light, one ageing | rather symmetrical: bend and vary in the mesh |
| bracken_green / bracken_rusty | 3 lady fern + 2 bracken fronds, alive and dead | same positions; rusty tips curl beyond the green outline, so use its own mask |
| fiddleheads | 8 croziers from the side | |
| wood_sorrel | 4 clusters, 10 single leaves, 3 side views | |
| white_flowers (black) | sorrel, anemone, starflower, umbels | |
| grass_forest | 16 blades, 4 tufts | |
| grass_meadow | 7 stems green + the same 7 golden | one of each looks like barley/wheat (6th): use rarely or skip |
| sedge_reed | sedge, spikelets, rush, horsetail, 2 tufts, dry blades | |
| litter_pieces | needles, twigs, cones, scales, leaves, dead fern | about 60 pieces; single needles are too thick, scale them down |
| moss_tufts | 6 cushions, 3 hanging strands, 3 haircap | |
| lichen_pieces (black) | 16 rosettes, leafy, beard, yellow | |
| bark_flakes | fir plates, cedar strips, aspen curls, splinters | |

## B. Tileable textures, `References/textures/`, 1254 x 1254, albedo + `_H` (white = high)
All were rolled by half and looked at: no visible seams, no directional light. Colour maps have a border step of 1.1-2.5x the normal pixel step (invisible at real scale);
height maps came with a step of 2-4x and were corrected. Height maps line up within 1 px. They are 8 bit: blur slightly (sigma 0.7-1) before making normals. Area = real size of one tile.

| File | Area | Notes |
|---|---|---|
| bark_douglasfir | 1.2 m | dark reddish; trunk axis vertical |
| bark_cedar | 1 m | stringy, good |
| bark_aspen | 0.8 m | eyes and scars repeat visibly on tall trunks: vary by offset per tree and mix with a plain area |
| bark_young_fir | 0.5 m | a few lichen flakes repeat |
| wood_silver | 0.6 m | one larger knot repeats |
| wood_rotten | 0.6 m | too orange: saturation x0.7 |
| moss_dense | 0.5 m | much too vivid (blue channel almost 0): saturation x0.65, then tint by MPC |
| forest_floor | 1.5 m | small green sprigs baked in: hide by snow/autumn tint |
| mud_wet | 1.2 m | dry colour, wetness comes from the material |
| gravel_river | 1.5 m | |
| riverbed | 2 m | |
| meadow_soil | 1.2 m | |
| granite_lichen | 1.5 m | |
| rock_cliff | 6 m | beds are inclined about 10 degrees |
| lake_silt | 1.2 m | more sand than silt, soft ripples baked in |
| snow_fresh | 1.5 m | bluish (207,212,223): neutralise for albedo |
| snow_crust | 1.5 m | bluish too |
| litter_aspen | 1 m | yellow leaves catch the eye: tile with rotation |
| thatch_dry | 1 m | |
| boards_weathered | 0.8 m | 5 boards, horizontal |
| canvas_waxed | 0.4 m | crease net repeats, weave coarse |
| charcoal_ash | 0.8 m | |
