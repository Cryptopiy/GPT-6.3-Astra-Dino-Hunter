> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](DINO_ANIM.md).

# Живое движение динозавров

Один процедурный решатель для всех семи видов, без анимационных активов C++ (`Source/DinoHunter/Dino/Anim/DinoSolver*, DinoParams.cpp, DinoDeath.*, DinoMath.h`), Используется в неизменном виде игрой и оффлайн-инструментом.
Нереальная сторона: `UDinoMotion` (Компонент, единственный заголовок, необходимый для другого кода: `Dino/Anim/DinoMotion.h`) и `UDinoAnimInstance` (собственный прокси, работает на анимационных рабочих).

## Используй
```cpp
Motion->Setup(EDinoSpecies::TRex, Body, /*size*/1.05f, Seed, TEXT(""));   // once; last argument "_calf" = rig of the young; sets the anim instance, scales the mesh component, sets tick order
Motion->Teleport(Location, YawDeg);
Motion->SetMove(DirXY * SpeedCmPerSec, Urgency);                // keep it filled; zero = stop
Motion->SetFacing(Yaw);                                         // turn on the spot, or sidestep/back off while SetMove goes elsewhere; ClearFacing()
Motion->SetGaze(Point); Motion->SetAlert(.8f); Motion->SetCrouch(1); Motion->SetLimp(Leg, .6f);
FDinoActionParams P; P.Time = 12; Motion->PlayAction("graze_low", P);   // Time = seconds in the loop, 0 = until StopAction
Motion->Hit(Dir, 1.f, &Where);  Motion->Die(Dir, /*bSink*/false);
Motion->OnEvent.AddUObject(...);                                // footfalls, bites, calls, body falls, settled
UDinoMotion::SetWorldGround(World, MakeShared<MyGround>());     // terrain, once per world: struct MyGround : dino::Ground { Height(x,y), Water(x,y) }, cm, thread safe
```
- Он двигает OWNER актер (происхождение = земля под бедрами, рыскание только). Сетчатая составляющая должна сидеть у актера без смещения. Скорости: `WalkSpeed() RunSpeed() MaxSpeed()`, `TurnRadius(v)`, `BrakeDistance(v)`.
- `SetMove` может прыгнуть, организм не делает: начинаются задержки со сменой веса, ограниченное ускорение, торможение на повороты, замедление uphill/downhill И в воде, и без `SetWorldGround` Животные гуляют в самолете.
- Номера ног: 0 задним левым, 1 задним правым, 2 передним левым, 3 передним правым.
- Смерть: `Die` коллапс с текущим импульсом; `bSink` = истекает кровью, опускается в ~4 с, затем расслабляется. Актер следует за телом `Settled` Больше ничего не вычисляется.
- Потребности `Content/Data/dinos/<species>_rig.json` (скелет, маркеры, контактный корпус): **бегать `python Scripts/dinoanim/measure.py <species>` после каждой смены суставов или формы модели**. Игра предупреждает, если сетка и файл отличаются.

## Как это работает (порядок одного кадра))
1. `Move` (игровая нить ~1 нас: движение корня 2. `Animate` (Рабочий: действия -> походка -> ноги -> ball/toe Путь -> тело -> нога IK -> взгляд, шея -> хвост -> лицо -> поза.
- **Гайта**: длина шага = `stride_k * Froude^0.3 * hip height`, частота = скорость / шаг, дежурство = 1 - время качения * частота, также ограниченная досягаемостью ног, поэтому бег получает свою фазу полета сам по себе `lag` (ход 0,21 боковая последовательность, рысь 0,46, галоп 0,42), пара по `split` (0,5; галоп 0,16. Каждая нога является осциллятором, соединенным с основной фазой; ноги поднимаются рано, когда они становятся слишком длинными.
- **ноги** заперты в мире от приземления до взлета, перекатывайте кончик пальца ноги в конце (`toe_off`), лететь к месту, которое подходит для середины следующей стойки (предсказывается от скорости, ускорения, поворота), четкие шаги, избегать краев, подниматься выше в воде.
- **нога IK**: угол метатарса от угла ноги и сжатия, затем бедра и голени аналитически; досягаемость никогда не становится полностью прямой, поэтому колено не лопается. Бедра и грудь мягко опускаются, когда нога нуждается в большей длине.
- **тело**: таза и груди каждый ездит на своей паре ног (высота, качание, крен, рыскание с фаз ног, ударная пружина); спина смешивается между собой. Голова удерживается против копии тела без ритма (`steady`), шея = наименьшие весовые квадраты IK; `reach` действия доводят рот до точки, грудь опускается (квадрупы) или кончики тела (пальцы), если шея слишком коротка. Хвост = затухшая пружинная цепь с контактом с землей.
- **Смерть** (`DinoDeath.cpp`): Сочлененные жесткие тела (расширенная динамика на основе положения, 0,002 подэтапа) на одной и той же функции земли; жесткость мышц исчезает на группу (слабая боковая передняя нога, задняя часть, другая сторона, шея, хвост).Это используется вместо рагдоллы Хаоса: она начинается с точной позы и скорости, не нуждается в геометрии столкновения, не дрожит, стоит ~0,3 мс при падении и ничего после оседания.

## Тюнинг без перекомпилирования
`Content/Data/dinos/<species>_motion.json`: `species`, `quad` (Прогулка на четырех), `heavy` 0..1, `params` {Название: Ценность}, `actions` (перезагрузка или новые; `null` Все, что не перечислено, исходит из одного `Params::Auto(hip height, heavy, quad)` в `DinoParams.cpp`.
Имена, единицы: список `DINO_PARAMS` в `DinoSolver.h`. Самый полезный: `v_walk v_run v_max` m/s, `acc brake` m/s2, `turn0` deg/s, `stride_k`, `tsw_walk tsw_run` секунды размаха, `track_walk` Расстояние от средней линии, `lift_walk`, `crouch_*`, `bounce_*`, `sway roll yaw`, `steady nod`, `head_f` скорость головы Hz, `snap` 1 = птичья голова, `tail_f0 tail_f1 tail_z` жесткость хвоста base/tip Гц и демпфирование, `reach_x reach_pitch reach_crouch` пастбищная поза, `lie_hip lie_chest` (отпечатанный measure.py), `gal_fr0/1` галоп, `biped_fr0/1` бегать на двух ногах, `act_speed`, `knee_out` градусы колено качается наружу, в то время как задняя нога сложена (длинные ноги рядом с глубоким животом, 0 = от)), `fall_tail` жесткость, оставшаяся в хвосте мертвого животного (0,002 хромота, 0,25 жесткого хвоста страусиного динозавра)).

## Меры
`Content/Data/dinos/actions_common.json`, ключи по каналам управления (список) `DINO_CHANNELS` в `DinoSolver.h`): Степени, длины в высоту бедра, `rx` относительно покоящегося рта, `rz` над землей или водой.
| для | действия |
|---|---|
| все | graze_low (= graze) browse_high (= browse) drink eat chew sniff_ground sniff_air Listen alarm alarm_call call rumble snort shake yawn stretch crouch scratch lie (= rest) sleep wallow get_up stumble |
| Трицератопс | Threat paw charge_pose horn_thrust rub (скретч = rub для больших)) |
| анкилозавры | tail_swing Hunker Paw Угроза рубить |
| Паразавролофос | back_up Трубка трубы |
| Pachycephalosaurus | head_push flank_butt |
| Дейноних | Питание от укусов (= есть)) |
| TRex | корм для укусов (= есть) |

`graze_low browse_high drink feed bite` брать `Target` (graze_low browse_high drink sniff_* Listen alarm threat charge_pose hunker back_up head_push feed rest scratch rub (играть свою конечную часть на хардкоре) StopAction; `get_up` концы lie/sleep/wallow). Новое действие заменяет запущенное; каждый канал имеет максимальную скорость, поэтому прерывание никогда не хлопает (отдыхающему гиганту все еще нужно ~ 2 с, чтобы стоять)). `hold` действия останавливают животное (задний ход, отдых, сон, лапа, царапина, растирание)).
Имена событий: bite sip water_touch sniff call alarm_call rumble snort shake scratch rub scrape impact swing jump land back slam tear swallow stumble chest_down body_down stand.

## Проверь
Оффлайн, без Unreal, секунды за попытку (`Work/anim/` = выход):
```
python Scripts/dinoanim/build.py                         compile the solver (sandbox anim, or "main") into Work/anim/dinotest.exe
python Scripts/dinoanim/run.py trex walk,turn,die --view side,q --t 2 6 --n 12 --sum --graph
```
Сценарий: `Scripts/dinoanim/scenarios.json` и `act_<action>`. На заряженном PC Используйте теплого работника: `python Scripts/dinoanim/daemon.py &`, затем `bash Scripts/dinoanim/d.sh build | run ... | py file.py`.
В игре (настоящая сетка, реальный рендер, кости, как их использовал движок)): `python Tools/ued.py --sb anim run Scripts/ue/anim_standins.py` Один раз, потом `python Scripts/dinoanim/game_test.py trex,triceratops walk,up,die --view q`. Игровой коммутатор за ним: `-DinoAnimTest=<scenario.json>`.
Скриптовые ключи: `t`, `walk run max` (Фактор собственной скорости), `vel [m/s, heading]`, `heading`, `face`, `gaze [x,y,z]`, `urgency alert crouch effort limp`, `act side speed strength time target`, `stop`, `hit [x,y,strength]`, `die [x,y] mode side`. земля: `flat | slope deg dir | steps h w | hills h w`, `depth` вода (м)).
