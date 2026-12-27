[Русский · машинный перевод](README.ru.md)

<!-- archive -->

# dinokit: animals from reference sheets by code

An animal is an implicit sculpture whose measures are pixels of its reference sheets. The kit turns it into meshes, UV, textures, skeleton, weights, LODs and data.
All measures inside the kit: metres, X forward, Y left, Z up (right-handed). `export.py` converts to Unreal centimetres.

## Stages

```
python Assets/dinokit/hires.py <species>              # crops of the sheets + job list; then: python Tools/astra_q.py References/jobs/hr_<species>.json
python Assets/dinokit/sheets.py <species> [side ...]  # registers the enlarged crops into 4x "super sheets"
python Tools/guard.py 4 -- python Assets/dinokit/build.py <species> mesh uv fine bake final [--variant adult]
python Tools/guard.py 3 -- python Assets/dinokit/compare.py <species> _scratch/<me>/cmp --what sheets,close,pose,sun
```
Stages: `mesh` (surface nets, adaptive remesh, projection), `uv` (charts, cuts, unwrap in Blender, own packing; `pack` repeats only the packing), `fine` (two subdivisions
projected on the sculpture), `bakehalf` (test at half size) or `bake`, `final` (displacement, textures, weights, LODs, hit mesh, JSON). Work files: `Assets/build/dinos/<species>/work/<variant>/`.
Each stage reads the files of the one before, so a change of weights needs only `final`, a change of colours `bake final`.

## Files of a species, `Assets/dinos/<species>/`

| File | Content |
|---|---|
| `sculpt.py` | tables of outlines in side-sheet pixels, primitives, smooth unions, folds; `build()`, `BOX`. The object must offer `__call__(p)` and the parts used by the other files |
| `parts.py` | `sizing` (edge lengths), `regions` (skin, frill, horn, ...), `charts` (UV labels, sets, cuts), `teeth` |
| `rig.py` | joints in sheet pixels, `BONES`, `weights`, `relax` (smoothing, eyelids) |
| `refs.py` | `HIRES` crops, `VIEWS`, `SOURCES` (cameras, landmarks, zones of the texture projection), `tiles` for hidden skin, `CLOSE` cameras |
| `data.py` | feet, points, organs, armour, masses |
| `poses.py` | test poses |

## Modules

- `sdf.py`: `Loft` (body tube from outline tables), `Tube` (spline with four radii), `Ellipsoid`, `Sheet` (curved plate, frill), `ring`, `Fold` (crease drawn on one projection), `smin/smax/carve`, `mesh`, `project`
- `native.cpp/.py`: rasteriser, BVH (closest point, rays), adaptive isotropic remesher; compiled on first use with the local Visual Studio
- `register.py`: smooth 2D warp mesh -> picture from landmarks and outlines
- `prep.py`: height from the darkness of creases with the pigment removed, low frequency colour, pigment mask
- `bake.py`: blend weights per vertex (visibility by rays, angle, zone, outline), light of the sheet removed by a fit over normals and occlusion, colours of all sources matched at low frequency, triplanar tiles where no picture looks
- `rig.py`: frames, chain weights, limits, posing; `look.py`: quick pictures; `export.py`: `.dmesh`, JSON

## How to make the next species

1. Sheets side, front, back, top, head views in `References/dinos/<species>/`; read landmarks from enlarged crops with a grid.
2. Copy the folder of the nearest species, change the tables in `sculpt.py` (side sheet pixels), look with `look.shade` at 2 cm voxels in all four views with the outline overlay, correct.
3. `HIRES` boxes, Astra enlargement, `sheets.py`. 4. Landmarks for front, back, top in `SOURCES`. 5. Joints. 6. All stages, compare, correct.

Memory: full bake needs about 4 GB, everything else 2-3.5 GB. Start through `Tools/guard.py`.
