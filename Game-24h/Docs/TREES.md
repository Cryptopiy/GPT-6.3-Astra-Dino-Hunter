[Русский · машинный перевод](TREES.ru.md)

<!-- archive -->

# Trees: what exists, how to make and use them

All trees are grown by Python (numpy) and imported as static Nanite assemblies (Docs/FOLIAGE_TECH.md). Nothing is modelled by hand, everything is repeatable by seed.

## Pipeline
```
python Scripts/trees/textures.py [BarkFir ...]        Astra pictures -> Source_Assets/trees/tex/T_*_{C,N,ORM,H}.png   (quilted: no visible repetition)
python Scripts/trees/leaves.py aspen                  photographed leaves -> atlas + outlines
python Scripts/trees/species.py parts [names]         twig parts -> Source_Assets/trees/parts/*.dmesh
python Scripts/trees/species.py <tree ...|all|list>   trunk.dmesh + tree.npz per tree
python Scripts/trees/tojson.py <tree ...|all>         tree.json = input of build_tree
python Tools/ued.py --sb tre run Scripts/ue/trees_build.py --args '{"masters":true,"trees":["FirOldA"]}'     materials and assets
python Tools/ued.py --sb tre run Scripts/ue/trees_stage.py --args '{...}'                                    look-dev pictures (docstring)
```
Offline look: `Scripts/trees/preview.py` (Cycles, scene json in the docstring).

## Files
- `parts.py` twigs (true needles, scale leaves, lichen, moss cushions, snow pads), `leaves.py` aspen leaves cut along the photographed outline, `grow.py` trunk with bark relief, buttresses, moss, boughs, placing; `species.py` all numbers of all trees; `extra.py` stumps and far conifers.
- `Shaders/Trees.ush` shading; `Scripts/ue/trees_lib.py` the three master materials, slot table, instances per tree size.

## Data in the meshes
- Parts: COL r = freshness (new growth), g = random per needle, b = openness (0 deep inside), a = flutter weight. UV1.x kind: 0 needle/leaf, 1 wood, 2 dead brown needle, 3 lichen, 4 moss, 5 snow; UV1.y random per shoot.
- Trunk: COL r = moss, g = cavity, b = barkless, a = wind weight. UV1.x = branch number. Bark uv follow the relief: the height map that displaces the mesh is the one in the ORM texture (R AO, G roughness, B height).
