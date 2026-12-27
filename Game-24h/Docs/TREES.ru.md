> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](TREES.md).

# Деревья: что существует, как их изготавливать и использовать

Все деревья выращиваются Python (numpy) и импортируется как статический Nanite собрания (Docs/FOLIAGE_TECH.md). Ничто не моделируется вручную, все повторяется семенем.

## трубопровод
```
python Scripts/trees/textures.py [BarkFir ...]        Astra pictures -> Source_Assets/trees/tex/T_*_{C,N,ORM,H}.png   (quilted: no visible repetition)
python Scripts/trees/leaves.py aspen                  photographed leaves -> atlas + outlines
python Scripts/trees/species.py parts [names]         twig parts -> Source_Assets/trees/parts/*.dmesh
python Scripts/trees/species.py <tree ...|all|list>   trunk.dmesh + tree.npz per tree
python Scripts/trees/tojson.py <tree ...|all>         tree.json = input of build_tree
python Tools/ued.py --sb tre run Scripts/ue/trees_build.py --args '{"masters":true,"trees":["FirOldA"]}'     materials and assets
python Tools/ued.py --sb tre run Scripts/ue/trees_stage.py --args '{...}'                                    look-dev pictures (docstring)
```
Оффлайн взгляд: `Scripts/trees/preview.py` (Циклы, сцена Джейсона в докстринге).

## файлы
- `parts.py` веточки (настоящие иглы, листья чешуи, лишайник, подушки мха, снежные подушечки)), `leaves.py` осиновые листья, вырезанные вдоль фотографируемого контура, `grow.py` туловище с барковым рельефом, подпорки, мох, ветки, размещение; `species.py` Количество всех деревьев; `extra.py` пеньки и дальние хвойные.
- `Shaders/Trees.ush` затенение; `Scripts/ue/trees_lib.py` три основных материала, игровой стол, экземпляры на размер дерева.

## Данные в сетках
- Части: COL r = свежесть (новый рост), g = случайность на иглу, b = открытость (0 глубоко внутри), a = вес трепета. UV1.x вид: 0 needle/leaf, 1 древесина, 2 мертвые коричневые иглы, 3 лишайника, 4 мха, 5 снега; UV1.y случайный на выстрел.
- мусорный бак: COL r = мх, g = полость, b = без коры, a = вес ветра. UV1.x = число ветвей. Кора uv следует за рельефом: карта высоты, которая вытесняет сетку, является той, что в сетке ORM текстура R AO, G шероховатость, B высота).
