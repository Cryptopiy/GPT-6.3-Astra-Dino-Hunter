[Русский · машинный перевод](ASSETS.ru.md)

<!-- archive -->


## Trees: "treepart" and "tree" (DinoImportTree.cpp)

A tree is a Nanite assembly: a base mesh (trunk, limbs, roots) plus hundreds of instances of a few small parts (twigs). It becomes a skinned mesh bent by DynamicWind (default) or, with `"mode":"static"`, a static mesh without wind. Both types need Nanite; `ShapePreservation` is `Voxelize` unless the entry says otherwise. Parts are built before trees. Generator library: `Assets/trees/treelib.py` (`spray()`, `dead_twig()`, `grow()`, `export_part()`, `export_tree()`), example: `Assets/trees/fir.py`.

```
{"type":"treepart","src":"Assets/build/trees/fir_spray_l.dmesh","path":"/Game/Foliage/Trees/Parts/SKP_fir_spray_l","materials":{"needles":"/Game/.."},"nanite":{..}}
{"type":"tree","src":"Assets/build/trees/fir_a.dmesh","path":"/Game/Foliage/Trees/SK_fir_a","materials":{"bark":"..","needles":".."},
 "parts":{"fir_spray_l":"/Game/Foliage/Trees/Parts/SKP_fir_spray_l", ...}, "deps":["Assets/build/trees/fir_spray_l.dmesh", ...],
 "wind":{"trunk":0.6,"limb":0.45,"sub":0.45,"gust_attenuation":0}, "skeleton":"/Game/.../SK_other_Skeleton"}
```

- `deps` (any type): source files whose change also rebuilds this asset. List the parts of a tree there: they are baked into it.
- `skeleton`: use the skeleton of another tree with exactly the same bones, then both move together (snow blanket on a tree). Without it the tree gets its own `<path>_Skeleton`. DynamicWind works per skeleton, so every variant should have its own.
- Tree `.dmesh`: `pos nrm uv0 (uv1 uv2 uv3) tri mat`, `bone_idx bone_w`, `node_part` (uint16, index into header `parts`), `node_xf` (n,8: position cm, quaternion xyzw, scale), `node_bone`; header `parts` (names used as keys of `parts` above), `bones` (component space, **+X along the branch**, parents first), `bounds` (min, max in cm including the twigs).
- Bone names decide the wind group: `trunk_*`, `limb_*`, `sub_*`; everything else stands still. Bones of limbs must not be exactly vertical.
- Checked by the importer: usage flags of the materials (Nanite, Voxels, SkeletalMesh, InstancedSkinnedMesh), missing parts, node limit, that Nanite data exists. It logs triangles, clusters, nodes, bones and size.
