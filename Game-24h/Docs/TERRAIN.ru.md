> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](TERRAIN.md).

# Терренс заповедника (песочница) `ter`)

## Беги
```
bash Work/world/bg.sh full.log gen.py              # = python Tools/slot.py gpu -- python gen.py inside Scripts/world: everything (writes all files below)
   gen.py --half        1.5 m preview, only Work/world/half        (stages are cached in Work/world/cache by the text of the scripts)        --no-write  only Work/world/full
python Tools/slot.py gpu -- python Scripts/world/views.py half|full [Lake River ... air_lake air_river air_peaks air_all]   # quick pictures, cones = trees, cmp_*.jpg next to Style
python Scripts/world/check.py half|full            # numbers: reachability, trail slopes, water
python Tools/ued.py --sb ter run Scripts/ue/world_build.py [--args '{"steps":["landscape","backdrop","views"]}'] --timeout 1500     # L_Reserve from the files
python Tools/ued.py --sb ter run Scripts/ue/world_test.py                                                                         # landscape and C++ reader against the numpy files
```
После нового `height.npy`: бегать `world_build.py`, Затем снова посадка, вода, карта природы и аудиокарта (Docs/PLANTING.md, WATER.md, NATURE.md, AUDIO.md).
Передвигать вещи: `Scripts/world/geo.py` удерживает всю географию (очертания озера, речная линия, контрольные высоты, пиковый скелет, виды); тропы: `LINKS`/`N` и пруды: `PONDS` в `gen.py`; острова: `ISLANDS` в `near.py`.

## Как это делается
- `far.py`: высота управления (тонкая плита) + хребетовый шум, эволюция ландшафта (имплицитная эрозия мощности потока на всем дренажном дереве путем удвоения указателя, случайный D8, поэтому нет направлений сетки, талус, диффузия) на 24 -> 12 м; двойные пики 6 -> 3 м
  из скелета гребня и подпорок Style/01 прослеживается в `geo.py`; Высокий грунт масштабируется азимутом, поэтому гребень, видимый с точки зрения «Озеро», равен картине.
- `near.py`: площадь на 6 -> 3 -> 1,5 м; озеро, речная пойма и ущелье - базовый уровень, поэтому в них стекают долины. Тогда точные профили на 0,75 м: река (бассейны на изгибах с вырезанными берегами снаружи и гравийные брусья внутри, рифлы между, острова)),
  озёрные полки, ручьи (накопление > 11 га, ступенчатая монотонная кровать), ободовые стены. `gen.py`: пруды, микро рельеф, тропы (дороги с наименьшими затратами, общие части становятся шире и глубже)), `guard` Закрывает все места, где можно выйти.

## Файлы в Source_Assets/world (индекс [север, восток], метров)
- `height.npy` float32 4033^2, 0,75 м, первый образец в -1512. `layers.npy` uint8 (7, 4033, 4033)): ForestFloor, Грязь, мох, трава, гравий, скала, LakeBed, сумма 255.
- `maps.npz` 2017^2, 1,5 м: названия, как в WORLD.md. `shore` измеряется на сетке 0,75 м; `stream`, `trail` - расстояния в м, разрезанные на 60 и 40. `water_z` покрывает озеро, реку, ручьи, пруды, ущелье `lines.npz`.
- `lines.npz`: `kind` (0 тропа, 1 ручей или выход, 2 река), `name`, `start` (offsets), `points` (x, y, z, полная ширина: z = водная поверхность, для троп земля; ручьи и реки идут вниз по течению. `ponds` (x, y, радиус, вода z). `river_extra` на точку реки: s, половина ширины влево, вправо, бассейн 0,1, кривизна.
- `backdrop_near|peaks|far.dmesh`: 12 км вокруг, одна поверхность разрезана на три, пограничные вершины - пограничные образцы ландшафта, 4 м юбка под краем. Цвет вертекса: R летний снег (кулуары, фартуки), G лесной покров, B голая скала, окклюзия. UV0 = (x, y) / 24576 + 0,5 (x север, y восток)).
- `backdrop_maps.npz`: высота, лес, снег 10252, 24 м, от -12288 (для дальних деревьев)).

## Content/Data/world.bin (Маленький эндиан, значения в нереальном см и cm/s)
Голова 24 байта: u32 Magic 0x444C5744, u32 версии 1, i32 сетки, i32 линии, i64 положение линий.Тогда на сетку 48 байт: имя char[16], i32 n, f32 шаг, f32 происхождение (-151200), i32 тип (0 u8, 1 i8, 2 u16, 3 i16, 4 f32), шкала f32, смещение f32, i64 позиция.
Значение = сырой * масштаб + смещение, индекс x * n + y. Решетки: высота, вода_z (65535 = сухая), flow_x, flow_y, берег, поверхность (EWorldSurface), тропа, поток (срезан на 6375), навес, влага на 150 см; z_* на 300 см. Линии: i32 вида, i32 счета, затем счет x (x, y, z, ширина) f32.

## C++ `UWorldMapSubsystem` (Source/DinoHunter/World/WorldMap.h)
Подсистема движка, загружает файл при запуске (`UWorldMapSubsystem::Get()`, `IsLoaded()`); Все в мире см: `HeightAt NormalAt SlopeAt WaterAt DepthAt SurfaceAt GroundAt ZoneAt ZoneWeight TrailDistance StreamDistance ShoreDistance CanopyAt MoistureAt RandomPointInZone NearestShorePoint IsWalkable GetLines`.
HeightAt 1.5 м сетки: используйте для AI и звук, прослеживайте пейзаж, когда нога должна коснуться. `Content/Data` должны быть оформлены как не-UFS или UFS Файлы в упакованной игре (`+DirectoriesToAlwaysStageAsUFS=(Path="Data")`).

## нереальный
`unreal.DinoWorldLibrary` (Source/DinoHunterEditor/World): `build_landscape`, `is_landscape_ready`, `trace_ground`, `query_world_map`. В 5.8 `ALandscapeProxy::Import` по-прежнему работает без головы: он заполняет окончательные данные и один слой редактирования по умолчанию.
Пейзаж 32 х 32 компоненты 126 квадроциклов, 75 см, uint16 разбросаны по реальному диапазону высот (шаг < 1 см)), Nanite На, столкновение mip 0. Слой информации `/Game/World/Layers/LI_*` с физическими материалами `/Game/World/Phys/PM_*`.
Типы поверхностей (им нужны названия в настройках проекта): 1 Грязь, 2 Грязи, 3 Мох, 4 Трава, 5 Гравий, 6 Скала, 7 Вода, 8 Снег (только код), 9 Ил.
`world_build.py` заменяет ландшафтного актера, но сохраняет его материал; фоновые сетки обновляются на месте и сохраняют свои. `M_GroundPlaceholder` и `M_BackdropPlaceholder` являются держателями мест для наземной команды.
