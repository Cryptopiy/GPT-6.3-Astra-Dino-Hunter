[Русский · машинный перевод](DINO_SCULPT.ru.md)

<!-- archive -->

# Dinosaur sculpting tool chain (Scripts/dinokit, everything except views*)

Pictures -> base volume -> silhouette fit -> **painted views** -> relief -> game mesh, uv, weights -> textures. One python file per species
(`Scripts/dinokit/species/<sp>.py`: tables read off the side picture in pixels), all other files are shared.
Work files `Work/dinos/<sp>/`, results `Source_Assets/dinos/<sp>/`.

| # | stage | command (`python Scripts/dinokit/...`) | result |
|---|---|---|---|
| 1 | base volume | `base.py <sp>` | implicit body on a 12 mm grid (lofts, tubes, ellipsoids, frill shell; `sdf.py`), 0.55 M verts |
| 2 | rig | `rig.py <sp>`, `rough.py <sp>` | `rig.json`; quick skinned `body.dmesh` so that others can start |
| 3 | fit | `fit.py <sp>` | outlines of the views in `FIT`; IoU per view in `fit.json`, difference pictures `fit_<view>.png` |
| 4 | painted views | `paint.py <sp> --stage guide` , `photo`, `align`, `maps`, `collect` | see below |
| 5 | detail tiles | `paint.py <sp> --stage guide_proj --mesh big.npz`, then `photo`, `align` with `--only d_...` | 750-1000 px/m close-ups |
| 6 | all the rest | `full.sh <sp> <picture tag>` | refine, vertex colours, retopology, uv, textures, `body.dmesh`, organs, ragdoll, Cycles pictures |
| - | look | `look.py`, `preview.py` (colour without baking), `posetest.py`, `render.py --set compare/head/feet/beauty/poses` | pictures |

`run.sh <log> <gpu|cpu|-> <script> args`: runs a torch stage through Tools/slot.py, on the GPU or (`cpu`, sets DINO_CPU=1) on the processor, and repeats it when the shared PC is out of memory.
fit, guide, preview and guide_proj are fast enough on the processor. `chain.py <sp> stage stage ...` runs several stages in one process (one wait for the slot).

## The idea that made it work: painted views
Our own smooth model is rendered from any camera (`PAINT` table, flat clay colours, horn, beak, nails and eye coloured), Astra gets this render plus one or two reference pictures and the order "turn the first picture into a photo, pixel aligned".
The answer fits the model almost exactly (outline IoU 0.97-0.99 before any correction, close-ups within 1-2 px inside too; whole-body views may move eyes or nose by up to 5 cm: use close-ups for the head).
So every camera we like gives a photo that is registered with the mesh: no landmarks, no warping, no holes, and all parts of the animal agree with each other.
Second pass (`d_*`): all pictures known so far are projected onto the pixels of a close camera, Astra only sharpens this ("restore ... tack sharp macro"). Colours are matched between the pictures automatically (`project.colour_gains`).
Cameras can cut the body away (`clip`) to see the inner sides of the legs, `feet`/`box`/`hide` in `CAMS` say where a picture must not be used.

## Relief (refine.py)
Scalar displacement along the base normal so that the surface follows the picture normals (sparse least squares, conjugate gradients on the GPU, matrix free). Pass 1: blurred normals (35 mm), screening length 0.30 m, twice = muscles and big folds (5..95 %: -40..+25 mm).
Pass 2: loop subdivision to 2.2 M verts / 4.4 M tris (5 mm), sharp normals, length 0.10 m, nearly winner-takes-all weights (power 7 with a noisy border) = scales and wrinkles (-7..+6 mm).
Views without a normal map get relief from the colour picture with the network of the views agent (`views_net.py`), on top of the mesh normals; if the net is missing, from "dark = deep".

## Contract details other areas need
- `rig.json` extra key `lids`: `{lid_l: {axis, close_deg, eye_axis}}`. The eyes look 30 degrees forward of sideways, so **a lid closes by turning about `lids.axis`** (horizontal axis across the
  line of sight), not about Y. `eye_axis` = resting line of sight. The jaw opens with a positive turn about Y (24 degrees = wide open).
- Parents: `belly` under `spine_02`, `throat` under `neck_02` (they follow the bend of the trunk), everything else as in DINO_RIG.md.
- `body.dmesh` slots: `Body` (neck, front half, fore legs), `Rear` (hips, tail, hind legs), `Head` (skull, frill, horns, beak), `Eye`, `Mouth`. ORM: R occlusion, G roughness, B fine height (0.5 = mean, 30 mm range); `_H` the same height in 16 bit.
  Vertex colour: R occlusion, G curvature (0.5 flat, 1 ridge, 0 groove). Both eyes share the full square of the Eye texture: centre = pupil, radius = angle from the eye axis.
- `organs.json`: shapes in metres in the bind pose, each with the bone it moves with; `kind` = vital, nerve, artery, bone, soft. `physics.json`: capsules (`a`, `b`, `r`, `mass`) and joint half limits in degrees.

## A new species
1. Copy `species/triceratops.py`. Measure pixels per metre, hip column and ground row in the side picture; type the tables (top/bottom outline, widths, legs by rows, head parts), 30-40 minutes. Widths come from the front picture; do not trust the top view of Astra.
2. `base.py`, `look.py`, compare; `rig.py`, `rough.py`. `fit.py` must reach > 0.98.
3. `PAINT` cameras: front, back, two three-quarter views, top, belly, inner legs, 3 of the head, one per foot: order all at once, look at every one, `ov.py`-like overlay for the head.
4. `full.sh`, look, then the detail tiles and `full.sh` again.

## Down (Scripts/dinokit/down.py, Gallimimus)
Short hairy cover instead of single feathers. A species with `DOWN = dict(cover, aspect, rise, mess, contrast, saturation, gain, pivot)` and `down_field(P, N, zone, rng) -> keep, axis, length` gets it in `bake.py --stage mesh`.
- Atlas `T_<Sp>_Feathers_*`: 16 tufts of tapered strands, grey detail (0.5 linear = neutral) + coverage; bold strands, because a tuft is only 20-60 pixels wide in the game. Rebuilt when `feathers.json` is missing or has no `down` key: delete it after changes.
- Every tuft carries the colour of the baked skin under it: UV1 = (r, g), UV2 = (b, distance from the root), linear, sampled in four rows along the tuft. The importer turns v of every uv set (material uses 1 - y).
- Material: `python Tools/ued.py --sb x run Scripts/ue/dino_down.py` -> `/Game/Dinos/Gallimimus/M_DinoDown`; coat, wounds, wet, snow and wind parameters as in the other masters.
- `fold_skin` of gallimimus.py: the ham follows the femur; weights that start only near the knee made the thigh sink into the belly in the run. `own_feet`: no trunk weights on the inner toes.
- Changing weights only: `game.py <sp> --stage parts`, copy `W` of parts.npz into game.npz (same vertices), `bake.py --stage mesh`: one minute instead of ten.
