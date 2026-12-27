> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](PLANTS.md).

# подросток (Scripts/plants, /Game/Plants)

Каждое растение непрозрачно Nanite Геометрия вырезана из сканирующих листов, изготовленных Astra, Собранные по ботаническим правилам в Python. Одна сетка покрывает все сезоны: материал поворачивается, капает и высвечивает листья.

## Беги
```
python Scripts/plants/run.py Scripts/plants/species.py [SM_SwordFern Moss ...] [--atlas]     # -> Source_Assets/plants/SM_*.dmesh, T_*.png (no name = everything)
python Tools/ued.py --sb pla run Scripts/ue/plants_import.py --args '{"material":1}'          # M_Plant, MI_*, textures, meshes; only what changed on disk
python Tools/ued.py --sb pla run Scripts/ue/plants_stage.py --args '{"plants":["SM_Sorrel_A"],"out":"Work/plants/s_{}.png","light":"gray","nature":{"SnowCover":0.6}}'
python Tools/ued.py --sb pla run Scripts/ue/plants_patch.py --args '{"patch":"forest","light":"over","out":"Work/plants/pf_{}.png"}'   # or meadow; "frames":8,"dt":0.4 for wind
```
`run.py` Генераторы засеяны названием растения: одно и то же имя всегда дает одно и тоже растение.

## файлы
- `cutout.py`: Листы -> отдельные образцы (`Sheet`), текстуры атласа (лист в левом верхнем углу 1792 px, четыре стебельные полосы справа, цвет истекает наружу)), `flat_leaves` (контур + триангуляция срединного слоя; оставленные основания|дно|центр|auto), `simple_leaves` (8 треугольников, для `_Far`), `zigzag_leaves` (моховые побеги). `twig=` срезает отдельные листья с листов ветки, `frond=` отрезает пинны от целых фрондов, `palette=` Осенняя версия рисует.
- `plantkit.py`: кривые, `leaf` (свисать, сворачиваться, скручиваться, крутиться, сворачивать ладони), `ribbon`, `tube`, окклюзия окружающей среды, экспорт. `species.py`: Все растения. `grassatlas.py`: общий атлас трав, осоки, тростника. `make_jobs.py`: тот Astra prompts.
- `Shaders/Plants.ush` + `Scripts/ue/plants_lib.py` (`MI` = Параметры по видам).

## Данные Vertex
COL.r изгиб 0 футов.. 1 верх, COL.g случайный leaf/blade, COL.b флейттер (лицевой край)), COL.а окружающая окклюзия. Атлас UV0, UV1 = фут листа x,y в м (нереальные оси), UV2 = фут z в м, листовой флаг (1 = ткань, 0 = ствол)).

## M_Plant
Двухсторонняя листва, непрозрачная `DnWindStrength` (Nature.ush); Теневой проход не дает ветра (ShadowReplace), Компоненты нуждаются в `ShadowCacheInvalidationBehavior = Rigid`. Хлопок из RT_Trample. Использование мешей `nanite_shape: "area"`: Воксели превратили папоротники в блоки на 1,5 м.
Параметры инстанций: `SeasonMode` (весы AutumnTint, FernDead, GrassDry: Текстура C -> A, каждый лист в свой момент), `LeafDrop` (x LeafFall: листья ломаются в ногу; потребности WPO, Так что используйте `_Bare` Сетка за пределами WPO distance), `Bend`, `Flutter`, `Trample`, `SnowBend`, `SnowAmount`, `Rough`, `SubAmount`, `BackPale`, `Vary`, `Tint`, `Drops`/`DropScale` (Вода падает при влажности или дожде, ближе, чем 9 м).

## Заплатки для наземного покрытия (species.py, "Закрытый наземный покров")
`SM_TurfMeadow_A/B/C/_Far` (11 000 / 2 100 треугольников, 50/36/62 cm), `SM_TurfShort_A/B/_Far` (17-24 см), `SM_Herbs_A/B/C/_Far` (роза, лещина, кленовые саженцы, 12-30 см), `SM_ForestMat_A/B/C`, `SM_Roots_A/B` (Розовый лист также содержит цветы и бедра: использование `rose_leaves()`.
Трава и мх были известково-зелеными: `Tint`, `SubAmount` MI_Grass и MI_Moss warm/cool пластыри 3-8 м в `FPlants::Shade` (x Вары).
