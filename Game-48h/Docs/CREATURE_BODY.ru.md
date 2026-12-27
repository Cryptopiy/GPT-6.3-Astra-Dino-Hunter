> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](CREATURE_BODY.md).

# Тело животных: импорт, растворитель, раны, материалы

Владелец: тело (модуль) DinoCreature Без разума, `DinoImportSkeletal.cpp`, `Shaders/DinoSkin.ush`, `Assets/dinos/common`).
Какую модель нужно доставить: `Docs/CREATURE_ASSETS.md`. Государственные и известные ошибки: `Docs/status/body.md`.

## 1. Импортная позиция "скелетная""

```json
{"type":"skeletal", "src":"Assets/build/dinos/triceratops/SK_Triceratops_LOD0.dmesh",
 "lods":["..._LOD1.dmesh", "..._LOD2.dmesh"], "hit":"SK_Triceratops_Hit.dmesh", "mass":7800,
 "path":"/Game/Dinos/Triceratops/SK_Triceratops", "drop":["cornea"], "nanite":{},
 "materials":{"body":"/Game/Dinos/Triceratops/MI_Trike_Body", "*":"..."},
 "physics":{"tail_08":{"off":true}, "head":{"a":[x,y,z],"b":[x,y,z],"r":35,"share":0.08}}}
```

Делает `<path>` (Nanite, ЛОДы), `<path>_Skeleton`, `<path>_Phys` (капсулы, установленные на вершинах каждой кости, границах суставов, массах), `<path>_Hit` (`UDinoHitMesh`).
- `lods`: одинаковые кости; LOD 2 используется для трассировки лучей, последний LOD По форме капсулы. Без `hit` Первый LOD ниже 60 000 треугольников становится хитовой сеткой.
- `drop`: Слоты, которые остались. **Глаз делает свое собственное преломление, поэтому отдельная раковина роговицы должна быть сброшена** (Прозрачные материалы будут переключаться Nanite Для всего животного, непрозрачный скрывает радужную оболочку).
- `physics`: на кость `off, share (of the mass), parent, twist, swing1, swing2, bend_min, bend_max (degrees about the bone's Y), fat, a/b/r (own capsule, component space)`.
- Сетка с одним слотом и `uv1` использование `uv1.x` как область: кожа, изморозок, голова, рог, клюв, копыто, глаз, рот.
- Проверено: количество костей и влияние, Nanite данные, равные разделы во всех LOD, подошвы на Z = 0.

## 2.Файл тела `Content/DinoData/<Species>.json`

Изготовлено `python Assets/dinos/common/make_data.py <Species>` от генератора json (органы, броня, точки, ноги) и `Assets/dinos/<species>/body.json` (Каждый ключ необязателен; по умолчанию следуют скелет и масса.

| Ключ | Значение |
|---|---|
| `mass`, `biped`, `biped_above` | кг, две ноги всегда; m/s над которым четырехногий ходок поднимается на двух |
| `plant_front`: `"hand"` | широкие прокладки: вся рука посажена вместо пальца |
| `walk_speed, run_speed, max_speed` | m/s По шкале 1 животное |
| `accel, decel, turn_stand, turn_move, lat_accel` | m/s2, deg/s, В срочном порядке 1 |
| `gaits` | список `speed, stride (m), duty, phase [HL,HR,FL,FR], lift (cm), bounce, sway, width, lean`; Замена автоматического стола |
| `belly_clear, body_radius, wade_max, pivot, spring_hz` | cm свободный под стволом; радиус столкновения; самая глубокая вода / высота бедра; поворотная точка 0 бедер..1 плеч; пружины ствола |
| `heel_roll, flex_share, toe_peel, scapula_swing` | как нижняя часть ноги следует за качанием, сколько она складывается, как далеко свисают пальцы ног, скользящее лопаточное лезвие |
| `neck_up, neck_down, neck_yaw, head_up, head_down, head_yaw, head_roll, graze_pitch, fore_drop, head_hz, nod` | пределы в градусах; доля ноги, с помощью которой грудь может опуститься, чтобы достичь земли; скорость головы |
| `muzzle, horn_tip` | пространство компонента исходной позы |
| `tail_hz, tail_damp, tail_sway, tail_carry, tail_up` | Хвост как цепь затухших маятников |
| `breath_per_min, breath_cm, blink_every, jaw_deg, lid_up_deg, lid_lo_deg, eye_deg` | Маленькая жизнь |
| `attack` | `gore, bite, kick, butt, club`; `attack_seconds` |
| `organs` | `name, zone, bone, a, b, r, bleed_sec, breaks` (эталонная поза, компонентное пространство) |
| `armor` | `slot` или `bone`, `stop` (доля) или `stop_j`, `graze_deg`, `zone` |
| `jiggles` | `bone, hz, damp, gain, max` для мягких частей; `belly, throat, chest, bulge_*, mus_*, jig_*` Найдены по имени |
| `print_hind, print_front, print_hind_cm, print_front_cm` | следы |

`tune` ключи для двуногих с длинной шеей (все по умолчанию 0 = выключено)): `run_neck` градусы шея тянется вперед при беге, `bolt_crouch` часть ноги, с помощью которой она опускается перед первой сцепленной, `saccade` 0.1 Короткие головные рывки, `peck` 1 = корма с клювом и деформациями мелководья, `preen` 1 = расчесывает спину клювом вместо царапин, `head_steady` 0.1 шея поднимается и опускается телом, `rest_lift` Степени, которые поднимают предплечье и руку при лежании, `topple` rad/s2 что переворачивает мертвый ствол на бок.

Варианты: `<Species>_Juvenile` (возраст ниже 0,6 и `<Species>_OldBull` (1.12 используется, когда `SK_<Species>_<Variant>` exists.

## 3. Для ума и для сцен

- Писать `ADinoAnimal::Command` (`FDinoMotionCommand`), читать `Motion()`. `bPuppet = true` Отключает ум.
- Один выстрел (Звонок, Угроза), PawGround, Attack, Shake, Scratch, Sniff, Flinch, Stumble - один раз; `bActDone` Повторить его - значит отправить `None` для рамы.
- `LieDown` / `Sleep` Животное должно быть уничтожено; любое другое действие или `GetUp` Сначала заставляет встать (`bDown` Пока пьют, ломают, царапают, трясутся или лежат, он не ходит.
- `ActTarget` Оригинальное название: Attack: The Point to hit; `bStrikeFrame` Правда на одном кадре в половину времени.
- Тело излучает шаг, брызги и падения шумов, дорожек, пыли, ряби, голос вызова / угрозы / боли / смерти.

## 4. Материалы

`M_DinoSkin` (кожа, рог, рот) и `M_DinoEye`, в обоих случаях `/Game/Dinos/Common`; приводить примеры.
- Текстуры: `Color` (sRGB), `Normal` (DirectX), `Mask` (R окклюзия, G шероховатость, B полость: 1 = гребень), `Region` (R тонкая влажная кожа, G акцентный рисунок, который меняется с цветовым вариантом, B кератин), `Detail` (наклон нормальный).
- `Look` = детализация наклона, прочность детализации, шероховатость шкалы, рассеяние. `Base` = tint, w = 1 для рога. `Var1..3` = акцентный оттенок, w яркость цветовых вариантов 1..3 (0 = как окрашенный)).
- `M_DinoEye`: УФ0 глазного яблока должен быть плоским вокруг оптической оси: зрачок на (0,5, 0,5), лимб на радиусе `Shape.x`. `Shape` = радиус лимба, глубина радужной оболочки, зрачок width/height (ниже 1 = вертикальная щель, размер зрачка. `Iris`, `IrisInner`, `Sclera`; `Iris.w` = Сила ночного сияния.
- Пользовательские примитивные данные 0..11: влажная линия, дождь, грязь, снег, пыль, вариант, смена, возраст, шрамы, блеск, зрачок, количество ран. Раны - векторы `Wound0..7`, `WoundB0..7` в справочной позе.

## 5. Испытания

```
# without a picture: sliding, stretch, pops, cost; stick figures
python Tools/ue.py --project _wt/body/DinoHunter cmdlet DinoBodyTest -Bones=Assets/build/dinos/triceratops/SK_Triceratops_LOD2.dmesh -Json=DinoHunter/Content/DinoData/Triceratops.json [-Tests=walk+turn] [-Scale=1] -Out=_scratch/body/t
python Assets/dinos/common/stick.py _scratch/body/t walk out.png 2 6 [--top | --front]
```
В игре: Spare `/Script/DinoCreature.DinoAnimal` с `bPuppet=True`, `Test=walk` (именами в `DinoBodyTest.cpp`; `acts` Играет все в свою очередь), `GroundMode=1` За пределами заповедника, `TestShot=heart|lungs|gut|head|spine|leg|horn|front`, `TestShotAt=3`. `-TestBody=<name>` То же самое для каждой куклы.
