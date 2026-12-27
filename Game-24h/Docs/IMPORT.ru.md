> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](IMPORT.md).

# Импортная библиотека: как пользоваться (`unreal.DinoEditorLibrary`)

C++ в `Source/DinoHunterEditor/Import`. Поймай: `python Tools/sb.py pull <sb> --own <your areas>`, Постройте свою песочницу. Все работает в редакторе Python (`Tools/ued.py`).
Относительные пути файлов начинаются в папке игры, также из песочницы Python Неизвестное имя опции является ошибкой (типы пойманы)).
Все обновляет актив IN PLACE: Запустите сценарий снова, ссылки останутся в живых, слоты сохранят свои материалы, если вы не передадите новые. Активы сохраняются, если только вы не сэкономите их `"save": false`.

## Космос
Пишите файлы как `Tools/dmesh.py` говорит: метров, правой рукой, X вперед, Y слева, Z вверх, треугольники против часовой стрелки снаружи, v вверх, OpenGL Нормальные карты. Импортер делает все остальное
(cm, Y flipped, quaternions (w, x,y,z) -> (w,-x,y,-z), v -> 1-v. Цвета Vertex, uv1..uv3 поступают в материал в виде чисел в файле (проверено: ошибка) < 1/255; v каждого канала UV переворачивается: `1-v`).

## Статическая сетка
```python
import unreal, json
L = unreal.DinoEditorLibrary
L.import_static_mesh("Source_Assets/x/rock.dmesh", "/Game/Rocks/SM_Rock_01", json.dumps({"materials": {"Rock": "/Game/Rocks/MI_Rock"}, "collision": "convex:4"}))
```
Варианты (неисполнение)): `materials` {Слот: путь, «*»: путь для всех остальных}; `nanite` (true); `nanite_shape` "ни одного" | "площадь" (сохраняет площадь листьев)) | "voxel" (обращается к voxels вдали, для листвы));
`fallback_percent` 0.100 или `fallback_error` (запасная сетка: используется при сложном столкновении, отслеживании аппаратных лучей, источник поля расстояния остается полной сеткой); `keep_percent`, `trim_error`; `explicit_tangents` (false); `lerp_uvs` (Ложь, когда uvs держит ids);
`max_edge_factor` (Поднимите его, когда WPO Изгибы больших плоских треугольников); `position_precision`; `displacement_uv`;
`collision` ""комплекс" (по умолчанию)) | "ни одного" | "коробка" | "Капсула" (вверху)) | "область" | "выпуклый:N" (N=1 корпус, N>1 разложение, для всего, что должно имитировать)); `phys_material` путь;
`df_scale` (1), `df_two_sided` (Ложь; правда для открыток), `lumen_cards` (12); `bounds_extend` см (для WPO);
`lods` [{"файл": "x_lod1.dmesh", "экран": 0.3}, {"%": 25, "экран": 0,1}] для `nanite: false`; `full_precision_uv`, `high_precision_tangents`, `recompute_tangents` (истинный = MikkTSpace; Нормальные всегда твои), `cpu_access`, `save`.

## Скелетная сетка, анимация
```python
L.import_skeletal_mesh("Source_Assets/dinos/rex.dmesh", "/Game/Dinos/Rex/SK_Rex", json.dumps({"materials": {...}}))   # also makes /Game/Dinos/Rex/SK_Rex_Skeleton
L.import_animations("Source_Assets/dinos/rex_anims.dmesh", "/Game/Dinos/Rex/SK_Rex_Skeleton", "/Game/Dinos/Rex/Anims", json.dumps({"prefix": "A_Rex_"}))
```
Варианты сетки: `materials`, `skeleton` (использовать существующий), варианты нанита, как указано выше (по умолчанию) `nanite` false), `lods` (Файлы требуют одинаковых костей и списка слотов), `influences` (12), `high_precision_weights`, `high_precision_tangents` (true), `full_precision_uv`, `bounds_extend`, `save`.
Варианты анимации: `prefix`, `only` [имена], `root_motion`, `additive`, `loop`, `interpolation` "линейный"|"шаг", `save`. Одна анимация = один актив. Файлу нужны кости и анимы, сетка в нем игнорируется.

## Физический актив
`L.create_physics_asset("/Game/Dinos/Rex/SK_Rex", "Source_Assets/dinos/rex_physics.json")` -> `SK_Rex_Physics`, прикрепленная к сетке. Длина в см (`"units": "m"` для метров), оси, как в файлах (правая рука)).
```json
{"bodies": [{"bone": "thigh_l", "mass": 400, "shapes": [{"type": "capsule", "center": [40,0,0], "quat": [0.7071,0,0.7071,0], "length": 60, "radius": 20}]},
            {"bone": "head", "mass": 300, "type": "capsule", "space": "model", "from": [310,0,300], "to": [420,0,290], "radius": 35}],
 "constraints": [{"child": "thigh_l", "parent": "pelvis", "swing1": 40, "swing2": 15, "twist": 10, "soft": true, "stiffness": 50, "damping": 5}],
 "no_collision": [["thigh_l", "tail_1"]], "self_collision": true}
```
Формы: капсула (вместе с Z); `length` без кепки, или `from`/`to`), сфера, коробка (`size` полный, выпуклый (`points`). `space`: "кость" (по умолчанию) или "модель" (поза отдыха, проще всего): `linear_damping`, `angular_damping`, `inertia_scale`, `physics` по умолчанию|кинематический|смоделированный, `phys_material`, `collision_profile` (PhysicsActor).
Сдержанная рамка = детская кость: X — ось поворота, свинг1 — поворот вокруг Z, свинг2 — вокруг Y; `axis_quat` переворачивает раму, `rest_quat` перемещает середину диапазона; 0 замков, 179+ освобождает. Ограниченные пары никогда не сталкиваются.

## Текстуры: `Scripts/ue/texlib.py`
```python
import texlib
texlib.tex("Source_Assets/bark/fir_C.png", "/Game/Trees/T_Fir_C")                          # type from the suffix
texlib.folder("Source_Assets/bark", "/Game/Trees", max_size=2048)                           # all *_C *_N *_ORM *_H *_M of a folder -> T_<name>
texlib.pack("/Game/Trees/T_Fir_ORM", ao="ao.png", rough="r.png", metal=0.0)                # pictures ("x.png:g" = green channel) or numbers
```
Неизмененный файл + опции = пропущенный (хэш хранится в активе)), `force=True` Импорт в любом случае. На месте ссылки остаются.
| суффикс | это | храниться как | пробоотборник в материалах |
|---|---|---|---|
| `_C` | цвет, sRGB; альфа найдена сама по себе: микросхемы сохраняют покрытие на 0,5, цвет кровоточит под прозрачными пикселями | BC7 | цвет |
| `_N` | OpenGL Нормальный, зеленый перевернулся при импорте | BC5 | Нормальный |
| `_ORM` | окклюзия, шероховатость, металл или высота, линейная | BC1 (BC7 с альфа-версией)) | Маски |
| `_H` | высота, линейная; 16 бит PNG Остается 16 бит | BC4/R16F | Альфа / LinearColor |
| `_M` | маски, линейные; серая картинка = один канал | BC1, BC7, BC4 | Маски / LinearColor / Альфа |
Варианты: `type`, `compression` bc7 bc5 bc4 bc1 по умолчанию g8 r16f rgba8 hdr bc6h ui, `srgb`, `flip_green`, `max_size` (Источник сохранен), `resize` (Уменьшает источник: сохраняет диск), `vt` (Виртуальная текстура: нуждается в VT сэмплер, матлиб выбирает его), `coverage`, `bleed`, `address` обертывать|зажим|зеркало,
`mips` группа|ни одного|простой|точить, `composite_normal` "/Game/..T_x_N" (Добавляет потерянную нормальную деталь к шероховатости в дальних микрофонах: используйте ее для влажных, блестящих вещей), `never_stream`. `"solid:r,g,b"` Вместо файла = один цвет.
Нейтральные дефолты: `/Game/Core/Defaults/T_White_C, T_Grey_C, T_Flat_N, T_Default_ORM, T_Mid_H, T_White_M, T_Black_M`.

## материалы: `Scripts/ue/matlib.py`
```python
import matlib
def main():
    m = matlib.Mat("/Game/Rocks/M_Rock", usage=["nanite", "instanced"], tangent_normal=False)
    uv = m.uv(0) * m.scalar("Tile", 1.0)
    c, n, orm = m.tex("Color", "C", uv), m.tex("Normal", "N", uv), m.tex("ORM", "ORM", uv)
    h = m.hlsl('''
        float3 nw = normalize(mul(N, Parameters.TangentToWorld));
        FDnWet w = DnWetSurface(C, R, nw, WNORMAL, 1, .5, WPOS, .6, MPC_Wetness, MPC_Puddles, MPC_Rain, MPC_GameSeconds);
        Rough = w.Rough; Nw = w.N; return w.Color;''', dict(C=c.rgb, N=n.rgb, R=orm.g), returns=3, outs=dict(Rough=1, Nw=3))
    m.out(BaseColor=h, Roughness=h.Rough, Normal=h.Nw, AmbientOcclusion=orm.r)
    yield from m.done()                                     # compile, wait, raise with the real shader errors, save
    matlib.instance("/Game/Rocks/MI_Rock", m, Color="/Game/Rocks/T_Rock_C", Tile=2.0)
```
- Пробежать `ued.py run`; `main()` должен быть генератором, так как `m.done()`. Бег снова восстанавливает граф на месте; экземпляры и сетки сохраняют свои ссылки.
- `Mat(path, shading=, blend=, domain=, two_sided=, usage=[...], tangent_normal=, clip=, displacement=(cm, center), **any UMaterial property)`. Имена свободны: "TwoSidedFoliage", "подповерхность", "SingleLayerWater", ""Незасвеченный", "Маскарадный"", "PostProcess", "DeferredDecal"...
  `usage`: NANIT EXPERED SKELETAL MORPHER EXPED_SKINED SPILINE SPIRETS NIAGARA_MESH RIBBONS ВОДНЫЕ ВОКСЕЛЫ... **Автоматическое использование отключено: перечислите, на каком материале используется**, иначе это показывает серый дефолт в игре. Кожаная сетка с морфами: `["skeletal", "morph"]`.
- Узлы: `m.scalar(name, default, group, lo, hi)`, `m.vector`, `m.tex(name|None, kind, uv, default=, lod=)`, `m.texobj`, `m.switch(name, default, a, b)` (static), `m.mpc("Wetness")`, `m.uv(i)`, `m.wpos()`, `m.vcol()`, `m.camera()`, `m.random()`, `m.lerp`, `m.t2w`, `m.add("AnyExpressionClass", {input: pin}, prop=value)`. Пины принимают + - */ и `.r .rgb ...`.
- `m.hlsl(code, inputs, returns, outs, defines=, includes=)`: Слова, написанные самими собой: `MPC_<name>`, `WPOS`, `WPOS0` (без сквозняков; использовать его в WPO), `WNORMAL`, `PIXN`, `VCOL`, `CAM`, `OBJPOS`, `RND`, `UV0..3`, `TIME`, `FACE`, `SCREENPOS`, `TRAMPLE` + `TRAMPLESampler`, `RIPPLES` + `RIPPLESSampler`. MPC Вектор - это флоат4 `.xy/.xyz`.
  `Parameters` Доступен (`Parameters.TangentToWorld`, `Parameters.SvPosition`).
- `m.out(...)`: BaseColor Металлическая спектральная грубость Нормальная EmissiveColor непроходимость OpacityMask WorldPositionOffset SubsurfaceColor AmbientOcclusion преломление PixelDepthOffset перемещение CustomData0 CustomData1 CustomizedUVs0..7.Вода: `m.water_out(scattering, absorption, phase)`.
- `matlib.instance(path, parent, **params)`: номер, тупл, "/Game/.." текстура, bool = переключатель `two_sided=`, `blend=`, `clip=`. Неправильное имя параметра поднимает и перечисляет правильные.
- `matlib.set_nature(SnowCover=.8)` Настройка MPC_Nature в открытом мире редакторов для изображений с помощью look-dev. `matlib.check(m, "/Game/..")` после `yield "shaders"` Повышает количество ошибок.
- `tangent_normal=False` = Нормальная выходная мощность находится в мировом пространстве (необходимо уложить на него снег и воду). Двигатель не переворачивает его на задние грани двух боковых материалов: умножают на `FACE`.
- Производные: `ddx/ddy` Работа в пользовательском коде Nanite и нормальные пиксельные проходы, равны 0 в лучевых шейдерах и не существуют в вершинных шейдеров: охрана с `#if DN_DERIV`.

## `Shaders/Nature.ush` (include `/Dino/Nature.ush`, автоматический в `m.hlsl`)
Мировой см, Z up; `P` = Абсолютное положение в мире. Все функции начинаются с `Dn`.
| функция | использовать |
|---|---|
| `DnHash21/22/31/33`, `DnNoise2/3` (0..1), `DnFbm2/3(p, octaves)` | хеши, плавный шум |
| `DnHeightBlend(w, ha, hb, soft)` | количество B от требуемой суммы и две высоты |
| `DnTriplanar(T, S, P/size, N, sharp)`, `DnTriplanarNormal(...)` -> нормальный мир | Поверхности без UV |
| `DnBlendNormals(base, detail)`, `DnNormalStrength`, `DnBumpNormal(P, N, height_cm)` | Нормальный; последний делает мир нормальным с высоты |
| `DnLeafSeason(c, rnd, kind, SpringTint, AutumnTint)`, `DnGrassSeason`, `DnFernSeason` | цвет сезона; вид 0 осиново-желтый ... 1 кленовый красный |
| `DnSnowMask(P, N, SnowCover, cavity)`, `DnSnowMaskLeaf`, `DnSnowSurface(P)` -> Цвет, грубый, высота см, `DnSnowHeight`, `DnFrost` | снег |
| `DnWetSurface(albedo, rough, N, NG, ao, cavity, P, porosity, Wetness, Puddles, Rain, time)` -> Цвет, грубый, N, AO, Щелкунчик; `DnRainRings` | дождь: темнее, глянцевее, пленка в трещинах, лужи на ровной земле, кольца капель |
| `DnWindStrength(xy, WindDir, WindSpeed, WindGust, WindPhase)` | Местный ветер, m/s; Фронты порывов бегут вдоль WindDir |
| `DnGrassWind(P, Root, Len, rnd, stiff, flutter, wind..., TRAMPLE, TRAMPLESampler, TrampleOrigin, TrampleSize)` | WPO для травы, папоротников, небольших растений; держит длину лезвия; лежит там, где растоптаны |
| `DnTreeSway`, `DnLeafWind`, `DnBend` | WPO Для деревьев, листьев, чего угодно |
в WPO всегда проходит мимо `WPOS0`, никогда `WPOS`. Кольца дождя и использование ветра `MPC_GameSeconds` / `MPC_WindPhase`: Код должен продвигать их, они не часы двигателя.

## `/Game/Core`
`MPC_Nature` (Все имена NATURE_PARAMS.md, Дефолты = ясное летнее утро), `RT_Trample` 1024 RGBA16F, `RT_Ripples` 1024 RG16F, `Defaults/`, `M_Solid`, `M_Leaf`, `M_LeafMasked`. Сценарии: `Scripts/ue/core_assets.py`, `core_materials.py`.
- `M_Solid`: Цвет, нормальный, ORM, Тиль, Тинт, NormalStrength, RoughnessMul/Add, AoStrength, MetallicMul, InstanceVariation | DetailNormal, DetailTile, DetailStrength | UseMoss (switch), MossColor, MossTileCm, MossAmount, MossTint, MossBumpCm | пористость, WetAmount, SnowAmount.
- `M_Leaf` (Непрозрачный, для смоделированных листьев: быстрый с Nanite), `M_LeafMasked` (Карты; альфа цвета: цвет, нормальный, ORT (окклюзия, грубость, **передача**), тонкий, TransmissionTint, передача, NormalStrength, RoughnessMul, AoStrength, LeafVariation | AutumnKind, SeasonAmount, SnowAmount |
  WindPlant (переключатель: on = grass/fern сгибаясь от поворота, off = качание дерева + трепет листьев), PlantHeightCm, жесткость, FlutterCm, SnowBendCm, WindAmount.
  Вертексный цвет листовых сеток: R флейттерный вес (0 стеблей .. 1 наконечник), G случайный на лист, B качание ветви, A окклюзия.

## Помощники
`L.get_num_compiling()` (используемый `yield "shaders"`), `L.get_material_errors(material)` -> список реальных ошибок шейдера, пустой = хороший (после) `yield "shaders"`).
Доказательство: `Scripts/import/make_test_assets.py` затем `Scripts/ue/tests/import_stage1.py`, картинки в `Work/import/`.
давать `shot.take` Абсолютный путь (`ROOT + "/Work/..."`): родственник приземляется в папке песочницы.
