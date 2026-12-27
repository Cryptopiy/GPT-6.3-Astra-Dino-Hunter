> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](FX.md).

# Следы, кровь, эффекты (площадь Fx))

Код `Source/DinoHunter/Fx/`, шейдер `Shaders/FxDecals.ush`, `Shaders/FxSprite.ush`, активы `/Game/Fx/`, источники `Scripts/fx/`, `Source_Assets/fx/`.
Ничто не должно быть помещено в карту: обе подсистемы порождают свой собственный переходный актер при первом использовании и считывают погоду с поверхности `MPC_Nature`.
`/Game/Fx` Путь загружен: он должен быть в `DirectoriesToAlwaysCook`.

## Как это назвать
```cpp
UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this);          // cm, cm/s, kg, J
Fx->FootFall(Loc, Velocity, Surface, MassKg, Impact);         // Impact 0 set down softly .. 0.4 walk .. 1 full gallop. Calls the water splash and the puddle tremor itself
Fx->BulletImpact(Loc, Normal, BulletDir, Surface, EnergyJ);   // every EDinoSurface; soft ground also gets a small crater
Fx->BloodSpray(Loc, Dir, Amount);                             // 0.3 entry, 1 big exit; also puts a few drops on the ground
Fx->Breath(Nostril, Dir, Litres);                             // one breath out: man 0.6, Deinonychus 1.5, Parasaurolophus 40, Tyrannosaurus 90. Nothing in warm air
Fx->MuzzleBlast(MuzzleTransform, Smoke);                      // X = shooting direction. Smoke < 0.5 = seen through the scope: only a trace of haze, no jet, sparks, dust or needles (they would fill the lens)
Fx->Debris(Loc, Dir, Amount, bBark);  Fx->Dust(Loc, Vel, RadiusCm, Surface);  Fx->DryGrassPinch(Hand);
Fx->FallingNeedles(Around, RadiusCm, Amount);  Fx->SetFlies(Key, Center, HalfExtent, Count);  Fx->Motes(Center, RadiusCm, Count, Seconds);

UDinoTrackSubsystem* Tr = UDinoTrackSubsystem::Get(this);
FDinoTrack T; T.Species; T.AnimalId; T.bLeft; T.bFore; T.Location /* on the ground, middle of the foot */; T.Normal; T.Yaw /* walking direction */; T.Length /* cm, 0 = adult */; T.Speed /* m/s */; T.Surface; Tr->AddTrack(T);
FDinoBloodMark B; B.AnimalId; B.Location; B.Normal; B.Amount /* ml */; B.bFroth; B.Organ; B.Direction /* way of travel */; B.bSmear /* brushed off on a plant or trunk, Normal = out of the plant */; B.Surface; Tr->AddBlood(B);
Tr->DescribeTrack(*Tr->NearestTrack(P, 150), bEnglish);  Tr->DescribeBlood(*Tr->NearestBlood(P, 150), bEnglish);   // Russian by default
```
- Охотник: `bHunter = true, AnimalId = -1`. `Depth = 0` позволяет подсистеме решать с поверхности, влажности и размера. Снежный покров более 0,35 превращает каждую землю в снег сам по себе. Камень, вода, лед, дерево не печатают.
- Кровавые следы одного животного, близкого друг к другу, бегут вместе `AddBlood` в том же месте и бассейн растет (видимый рост более ~ 10 с)).
- Камера дрожит: добавляется к камере игрока сама по себе (UDinoTremorModifier): `TremorOffset(P, Offset, Rot)`.
- Крюки: `TremorSink`, `SplashSink`, `TemperatureProvider`; Если они пустые, подсистемы Вода и Природа используются, когда они существуют в здании.
- Огонь: компонент `UDinoFireComponent` или актер `ADinoFire`, Происхождение в середине бревен ~8 см над землей. `Radius`, `Strength` 0 угли .. 1 .. 1,5, `Flicker()` Для светящихся угли и треск, `Poke()` = Его свет - это тень, бросающая точечный свет.

## Как это работает
- **Принты** отложенные наклейки с реальным полем высоты: `T_Prints_H` (атлас 4 x 4, 16 бит) из Astra карты высоты; шейдер проходит лучом обзора через него, поэтому стены скрывают дно и обода встают; наклон, тень солнца, близость и стоячая вода исходят из одного и того же поля.Нет двух одинаковых отпечатков: семя изгибает контур, раздвигает пальцы ног, меняет глубину и размер.
  Один материал для всех; 4 числа проезда на декале `DecalColor`: R = картина + 32 x поверхность + 512 x левое + семя, G = глубина в см, B = износ 0,1, A = вода 0,1.
- **Наземная плитка** `TA_Ground` (массив, цвет + высота в альфе: 0 лесной пол, 1 мокрая грязь, 2 мх, 3 прессованная трава, 4 загнутый гравий, 5 озёрный ил, 6 прессованный снег, 7 грязевый прессованный гладкий, 8 гладкая грязя, 9 древесина, 10 кора. Снаружи отпечаток наклейка прозрачная, поэтому земля карты показывает; обод использует плитку.
  Чтобы соответствовать яркости наземной команды, измените колонку яркости в `Scripts/fx/tiles.py`.
- **носить** = игровые часы / жизнь + дождевые часы / дождевая жизнь + снегопады / снежная жизнь / на поверхность (`WearAt`). Грязь 60 ч сухая, 3 ч полный дождь; трава 9 ч; снег 48 ч, 1,3 ч снегопад. Запомнилось до 24 000 отпечатков, ближайших 700 (`dino.Tracks.Max`) в пределах 75 м (`dino.Tracks.Distance`) Многие ноги в одной 1,3-метровой клетке добавляют участок избитой земли.
- **Спрайты** (`UDinoSpriteComponent`): CPU смоделированный, отсортированный, один звонок, материал `M_FxSprite` (Премультипликированный, объемный полупрозрачный свет, мягкий на перекрестках. Листы - это настоящие 3D-моделирования газа (`Scripts/fx/fluid.py`, факел), освещаемый светом с шести сторон, поэтому солнце с любого направления затеняет их правильно и сияет сзади.
- **кусочки** (сгустки, камни, снег, осколки, кора, листья, иглы, трава, веточки, капли, мухи): сетки с собственной симуляцией (тряпка, трепет, отскок, отдых, усадка)).

- **Вспышка мух**: Спрайты и свет длятся два последних изображения при любой частоте кадров, 500 кд днем, 90 кд ночью. Свет не имеет объемного рассеяния, не имеет косвенного света и не касается прозрачности: тумана, дыма и Lumen Он продержался полсекунды, ночью в объективе была светящаяся стена.

## Восстановление
```
python Scripts/fx/fluid.py burst puff breath muzzle flame     (gpu slot, 5 min)      python Scripts/fx/tex.py; tiles.py; prints.py; blood.py; leaves.py; debris.py
python Tools/ued.py --sb fx run Scripts/ue/fx_assets.py       (only: {"only":["tracks"]})
```
`prints.py` Также пишет `DinoPrintTable.inl` (Размер и глубина на вид: скопируйте его с кодом.
Look-dev без редактора: `python Scripts/fx/preview.py ground|species|trails|bloods|herd` Прогоняет сам `.ush` код в Direct3D 11 (секунды), изображения в `Work/fx/pv`.
Фотографии с двигателя: `Scripts/ue/fx_shots.py` (docstring).

## Грязь (25.12), для Style/02)
Лесная грязь была серой под зеленым светом корон. `FX_MUD` (1.22, .99, .74) в `FxDecals.ush` Оттенки отпечатков и избитая земля рода Грязь; `Ground.ush` использует один и тот же оттенок для слоя грязи: меняйте оба вместе. `FFxGround.Slide` (грязь .85, другие 0) = стены принта, которые скользили: пальцы ног с наклонами вместо черного разреза. Облегчение избитой грязи 5 -> 2,3 см. Быстрый взгляд без двигателя: `python Tools/slot.py gpu -- python Work/hero/f/mud.py <name>`.
