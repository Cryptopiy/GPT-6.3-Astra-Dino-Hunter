> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](PLANTING.md).

# Посадка резерва (песочница) `gcv`)

Большие вещи высаживают в автономном режиме и хранят (`Scripts/planting/plant_world.py` -> `ADinoForest`). Маленькие вещи никогда не хранятся: `ADinoGroundCover` Выращивает их вокруг камеры с карт и джон.

## Беги
```
python Scripts/planting/plant_world.py            # Source_Assets/world -> scatter/*.npz, Content/Data/{cover.bin, forest.dfor, forest_far.dfor, views.json}
      --src DIR --out DIR --data DIR  --seed 7  --qa (plans and density maps in Work/planting/qa)  --nofar  --noviews
python Scripts/planting/make_types_json.py        # Content/Data/scatter_types.json: picks a real mesh as soon as its .uasset exists, else a stand-in (plant_world calls it itself)
python Scripts/planting/standins.py ; ued.py run Scripts/ue/planting_standins.py      # stand-in shapes /Game/Planting/Standin/SM_<type>
python Tools/ued.py --sb gcv run Scripts/ue/planting_build.py --args '{"save": true}'  # the two actors into L_Reserve, then pictures of the named views
python Tools/ued.py --sb gcv run Scripts/ue/planting_look.py --args '{"views": ["Lake"], "data": "Work/planting/data"}'   # the same without the final map
```
Бегите снова после каждой смены `height.npy` / `maps.npz`: Высоты всех экземпляров и состав представлений исходят от них.Пик памяти ~3 GB.
`maps.npz: stream` может быть расстояние в метрах (команды) или сила 0,1: значения выше 1,5 среднего расстояния.

## Оффлайн плантатор: что решает, что
- Типы, номинальные размеры, радиус ствола и короны: `types_.py`. Имена являются договором с trees/ground/plants Команды: Mesh `/Game/Trees/SM_<type>` (or `/Game/Plants`, `/Game/Ground`), варианты `SM_<type>_bare`, `_autumn`, `_snow`. Шкала инстанций относится к номинальной высоте там.
- Порядок: виды -> зазоры (падшие гиганты, 4-17 м) -> гиганты -> главный навес -> осиновые клоны -> елки между ними -> луга деревья -> свет от крон -> краевые деревья получают ветки на землю -> молодые деревья, заросли, саженцы, кустарники на свету -> камни -> мертвая древесина.
- Пространство - это метание дротика со случайным радиусом на дерево (логнормальное) время шума, поэтому есть пары, сгустки и отверстия. Постоянные возрастные пятна ~ 200 м переключателя между древесиной и открытыми старыми трибунами. Кедр следует за влагой.
- Трассы остаются свободными: нет ничего твердого ближе, чем 1,6 м + собственный радиус к линии тропы.Логи могут заканчиваться на тропе, никогда не пересекать ее.
- Названные взгляды: `views.py`, позиции, указанные пиксельной колонкой изображения Style и расстояние в метрах, плюс открытые клинья и окрашенный наземный покров: `Content/Data/views.json` (OldForest Поток ищется на тропе и картах потока, поэтому они перемещаются при изменении местности).

## Наземное покрытие: `ADinoGroundCover` (Source/DinoHunter/Ground)
- `Content/Data/groundcover.json`, Один вид растений на линию: `tier` (0/1/2 = 8/16/32 m клетки), `per_m2` наивысшая плотность, `near`/`far` (Каждое растение видно по своему случайному расстоянию между ними; `falloff` > 1 Тонкие быстрее), `fade` М. Растущий в, `meshes` (Путь или {mesh, w, масштаб}), `scale` [Мин, макс], `align` к земле 0,1, `tilt`, `sink` m, `height` и `area` (m, m2 на завод: используется для скрытых запросов), `shadow` m, `wpo` m) расстояние до ветра), `clear` m к стволам, скалам, бревнам.
  рампы `[0 at, 1 at]` или `[0 at, 1 at, 1 until, 0 at]`: `moisture`, `light`, `slope` (deg), `depth` (m воды, только сухой по умолчанию), `trail` (m), `shore` (m, отрицательный в воде), `decid`, `stream`. `zones`: Весы старых лесов, молодых лесов, осины, луга; ивы, гравия, скалы, болота, лагеря считаются одинаково (все девять усреднены; до 25 декабря они были факторами, и поскольку зоны местности исключают друг друга, три четверти этих областей остались без единого растения или гальки)).
  Дополнительные: `trail_edge`/`trail_at`/`trail_width`, `trunk`/`rock`/`log` [количество, достигает m], `stream_add`, `decid_add`, `patches` [[размер m, низкий шум, высокий шум, пол], ...], `paint` {Вид краски: доля плотности}, `season` [[сезон 0,4, сумма], ...], `scale_by_light`, `scale_by_density`, `off`.
- **Закрытое покрытие** (25 декабря) выполнена из пластырей 1,2-1,4 м, которые разрежаются на ободе, а не из одиночных пучков: `turf_meadow` (820 лопастей), `turf_short` (sward с трехлистником и розовыми листьями), `herbs`, `forest_mat` (иглы, чешуя, веточки), `moss`. Над ними одиночные растения. Пучок первой версии покрывал 0,05-0,1 м2, пластырь покрывала 1 м2.
  Влажность леса в среднем составляет 3 м: пандусы, которые начинаются с 3 м, оставляют половину леса голой. Тропы: растения начинаются с 0,6 м от середины, `trail_edge` Новые виды нуждаются в линии в `ClearingCover` (GroundCover.cpp) Чтобы расти на поляне.
- Пользовательские данные каждого экземпляра: 0 случайных, 1 цветовая вариация (патч), 2 световых 0,1, 3 шкалы.
- Рабочий строит ячейки и определяет размеры (чистая функция места камеры: нет времени, одна и та же картинка каждый раз), копии игрового потока меняют экземпляры для максимума `BudgetMs`. Прыжок на 35 м восстанавливает сразу.
- C++/Blueprint: `ADinoGroundCover::Get(World)->CoverHeightAt(x, y)` (cm), `CoverDensityAt(x, y, MinHeight)` 0..1, работать везде на карте; `FlushAt`, `Reload` (снова Джонсон), `GetStats`, `DensityScale`, `RadiusScale`, `SeasonOverride` (-1 = `Season` Природа MPC_Nature).

## файлы
- `cover.bin`: "DCOVER1\0", u32 json length, json (половина, h0, hs, массивы: тип, форма, смещенная, упакованная, сырая), zlib blocks. height u16 4033^2 (z = v*hs + h0), u8 rasters 2017^2 (свет, тропа 0,1 м, берег 0,25 м - 32, глубина 1 см, ручей, децид, краска, краска_v), 1009^2 (влажность, зоны)); `discs` x y r kind (0 хобот, 1 камень)), `logs` x0 y0 x1 y1 r. Все метра, индекс [север, восток]].
- `scatter/<tree|small|shrub|log|rock>.npz`: type_names, type, pos (m, X север, Y восток), quat (x,y,z,w, Unreal x), scale, tint, tag (1 = помещается вручную)).
- `.dfor`: Docs/FOLIAGE_TECH.md.
