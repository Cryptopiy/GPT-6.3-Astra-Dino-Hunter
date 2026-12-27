> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](ASSETS.md).


## Деревья: «дерево» и «дерево»" (DinoImportTree.cpp)

Дерево — это Nanite сборка: базовая сетка (пьяница, конечности, корни) плюс сотни экземпляров нескольких небольших частей (веточек). Она становится сеткой с кожей, согнутой DynamicWind (по умолчанию) или с `"mode":"static"`, Статическая сетка без ветра Nanite; `ShapePreservation` это `Voxelize` Если в записи не указано иное, части строятся перед деревьями: `Assets/trees/treelib.py` (`spray()`, `dead_twig()`, `grow()`, `export_part()`, `export_tree()`), пример: `Assets/trees/fir.py`.

```
{"type":"treepart","src":"Assets/build/trees/fir_spray_l.dmesh","path":"/Game/Foliage/Trees/Parts/SKP_fir_spray_l","materials":{"needles":"/Game/.."},"nanite":{..}}
{"type":"tree","src":"Assets/build/trees/fir_a.dmesh","path":"/Game/Foliage/Trees/SK_fir_a","materials":{"bark":"..","needles":".."},
 "parts":{"fir_spray_l":"/Game/Foliage/Trees/Parts/SKP_fir_spray_l", ...}, "deps":["Assets/build/trees/fir_spray_l.dmesh", ...],
 "wind":{"trunk":0.6,"limb":0.45,"sub":0.45,"gust_attenuation":0}, "skeleton":"/Game/.../SK_other_Skeleton"}
```

- `deps` (любой тип: исходные файлы, изменение которых также восстанавливает этот актив. Перечислите части дерева там: они запекаются в него.
- `skeleton`: использовать скелет другого дерева с точно такими же костями, затем оба двигаются вместе (снежное одеяло на дереве) `<path>_Skeleton`. DynamicWind Работает на скелет, поэтому каждый вариант должен иметь свой собственный.
- Дерево `.dmesh`: `pos nrm uv0 (uv1 uv2 uv3) tri mat`, `bone_idx bone_w`, `node_part` (uint16, указатель в заголовке `parts`), `node_xf` (n,8: положение см, кватернион xyzw, масштаб), `node_bone`; заголовок `parts` (Имена, используемые в качестве ключей `parts` above), `bones` (компонентное пространство, **+X вдоль ветки**, Первые родители), `bounds` (min, max в см, включая веточки).
- Имена костей определяют группу ветра: `trunk_*`, `limb_*`, `sub_*`; Все остальное стоит на месте. Кости конечностей не должны быть точно вертикальными.
- Проверено импортером: флаги использования материалов (Nanite, Воксель, SkeletalMesh, InstancedSkinnedMesh), Недостающие части, предел узла, что Nanite Он регистрирует треугольники, кластеры, узлы, кости и размеры.
