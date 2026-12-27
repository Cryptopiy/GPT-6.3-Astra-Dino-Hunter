> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](CAPTURE.md).

# Клипы, картинки и сцены командной строки

Код: `Source/DinoHunter/Capture/`, шейдер `Shaders/Capture.usf`, бегун `Tools/game.py`, испытание `Scripts/ue/captest_map.py`, `Scripts/capture/check_clip.py`.

## Командование
```
python Tools/game.py [--sb name | --packaged] -- [/Game/Map] <args>     # waits for the `ue` slot, prints errors, files, time
python Tools/game.py --sb me -- /Game/World/Reserve -Shot=Work/me/x.png -Res=1600x900 -Warmup=2
python Tools/game.py --sb me -- /Game/World/Reserve -Record=Clips/x -Seconds=10 -Camera=Free -CamPath=Work/me/path.json
DinoHunter.exe -Scene=Hunt -Species=TRex -Hour=22 -Weather=Storm -Seconds=30 -Record=Clips/trex_night
```
| Параметр | Значение (по умолчанию)) |
|---|---|
| `-Scene -Species -Count -Distance -Place -Hour -Weather -Season -Seed -Camera -AutoPlay -HUD` | TASK.md Раздел 5. `-Hour=22`, `5.5`, `5:30`. `-Count=0` натуральное число. `-Seed=0` (Перенаправлено с The Used One Is Writen to) events.json) |
| `-Record=path` | `path.mp4` + `path.events.json` + копия `events.json` В той же папке. Ни одно окно не открывается |
| `-Seconds=` | длина клипа (10) или серии картин (5)) |
| `-Warmup=` | игровые секунды перед первым записанным кадром (3) |
| `-Res=2560x1440 -FPS=60` | размер (ширина кратная 4), скорость |
| `-Shot=path` | Один законченный `path.png`; с `-ShotEvery=0.5` Серия `path_000.png`, `path_001.png` ... |
| `-CamPath=file.json` | Путь к `-Camera=Free` |
| `-ShowWindow` | Показать окно во время записи |
| `-FFmpeg=path` | другой ffmpeg.exe |

Имена и значения не чувствительны к регистру. Неправильное значение: ошибка в журнале со списком действительных, по умолчанию остается, игра продолжается.
Относительные пути: рядом `DinoHunter.exe` в сборке, проектная папка с `-game`; `Tools/game.py` делает их относительно основной папки игры.
Коды выхода: 0 все файлы написаны, 1 запись не удалось, 2 папка или файл не написаны, 3 нет ffmpeg `path.error.txt` Почему говорят почему.

## Игровой код
- `Capture/DinoSceneParams.h`: `FDinoSceneParams::Get()`, действительный до первого мира. `P.Has(TEXT("Hour"))` = В командной строке. `Scene == None` = Обычная игра `EDino...` Жить там.
- `Capture/DinoEvents.h`: `FDinoEvents::Add(TEXT("shot"), Actor or name, Location, ExtraJson)`. Виды заполнены для `ADinosaur`, Для актера с именем вида в `Tags`, Когда название является видом.
- `Capture/DinoCapture.h`: `IsCapturing()`, `Frame()`, `Hold("spawn")` / `Release("spawn")` когда сцена нуждается в нескольких кадрах, чтобы подготовиться (время почти остановилось, разминка начинается после последнего выпуска)), `Finish(2.f)` Заканчивается клип рано.
- `Capture/DinoCameraDirector.h`: `UDinoCameraDirector::Get(this)`: `SetSubject`, `SetMode`, `SetModeFor(Bullet, 3)`, `SetHook(EDinoCamera::Scope, lambda)`, `Handheld`, `FStop`.
- Во время клипа используйте только игровое время. `FPlatformTime`, `FDateTime`, таймеры в реальном времени делают клип дерзким или разным каждый раз.

## events.json
`clip, fps, frames, seconds, width, height, seed, scene, sound_peak, repeated_frames, recorded_frames_per_second, events[], before_start[]`.
Событие: `t` секунды от первого записанного кадра, `frame`, `type`, `who`, `species`, `location` [см], `data` (ExtraJson). `before_start` = разминка, негативные моменты.

## Файл пути камеры
```json
{"height": "ground", "look_at": "subject", "handheld": 0.5, "fstop": 0, "loop": false, "space": "world",
 "keys": [{"t": 0, "pos": [0, 0, 170], "rot": [-3, 90, 0], "fov": 50}, {"t": 6, "pos": [800, 200, 170], "fov": 40}]}
```
Сантиметры и градуса, `rot` = скачок, рыскание, крен. `height: ground`: z находится над землей под камерой. `look_at: subject`: Следуя за животным, `rot` Не обращайте внимания или отдайте все ключи `"look": [x, y, z]`.
`space: subject`: Положение относительно животного в начале (x = его передняя часть). Ключевое время 0 = первый записанный кадр. Путь облегчается при входе и выходе.

## Как это работает
- Виден двигателем до того, как он создает окно или звуковое устройство (`FDelayedAutoRegisterHelper`), Параметры добавляют `-RenderOffscreen -ForceRes -DeterministicAudio -AudioCallbackBufferFrameSize=48000/FPS`; `-Seconds` и `-FPS` Они удаляются из командной строки двигателя, потому что двигатель может выйти из строя самостоятельно `-Seconds`.
- Время: `UDinoCaptureTimeStep` (пользовательский шаг времени, работает в судоходстве, `-UseFixedTimeStep` не дает) дает каждый клещ точно 1/FPS s.
- Старт: ждет, пока мир не сыграет, ничего не загружается и не компилируется, нет `Hold`; Затем текстуры передаются потоком, затем разогреваются, затем кадр 0.
- Источник: Back Buffer (HUD Включено) -> вычислить шейдер для NV12 (BT.709 ограниченный, лево-сидячий хром, упорядоченный дитер из 10-битного буфера) -> 8 буферов считывания -> резьба -> труба -> ffmpeg `h264_nvenc` 70 Mbit/s на 1440p60, High, кейфрейм каждые 0,5 с; x264, если нет NVENC.
- Звук: микшер не в реальном времени, ровно 800 образцов на клеща, нажатый на основной субмикс, стерео 48 кГц, соединенный как AAC 320k в конце. Новые звуки открываются, пока время не останавливается, поэтому они начинаются на кадре, который их играл.
- ffmpeg находится в поиске `-FFmpeg=`, `DinoHunter/Tools/ffmpeg.exe` Строительный, проектный `Tools/`, PATH, WinGet.

## Постановочные сцены (наборы))
`-Scene=Showcase -Set=style07` Играет один вход `Content/Data/sets.json` (`-SetFile=<path>` = другой файл; консоль, также в середине игры: `dino.Set name`. Код: `ADinoGameMode::PlaySet`, `DressSet`, `ADinoShowcase::BeginSet`.
| Ключ от набора | Значение |
|---|---|
| `season hour weather`, `weather_mix: ["Clear","Rain",0.33]` | Свет; смесь дает солнце и дождь, или тонкий туман, вместе (действительные названия: Чистый туман Дождь Буря Снег)) |
| `surface: {wetness, puddles}` | влажная земля и листья в начале |
| `clear: [[x, y, r m, "type"], ...]` | вынимает из круга деревья, бревна, породы, название которых содержит текст (ни один = все), при столкновении, пока уровень не будет загружен снова |
| `forest: "Data/hero/x.dfor"` | приносит с собой собственные деревья, бревна, растения, камни (второй АдиноФорест, твердый для животных набора)) |
| `cover: [[x, y, r, amount, "kind|kind"], ...]` | малые растения: 0 нет .. 1 обычная, 1.x по крайней мере .x самой высокой плотности |
| `tracks: [{species, pos, yaw, length cm, depth cm, water 0..1, wear, left}]`, `mud: [[x, y, strength 0..1, half size m]]` | грязи и грязи, наклейки Fx/DinoTracks Грязь также красит растения и бревна, к которым она прикасается: сохраняйте прочность ниже 5 и размер небольшой |
| `fires: [{pos, z m, strength, radius cm, light cd, smoke}]` | Настоящий лагерный огонь, за кадром как теплый свет (190 кд на 4 м за ночь)) |
| `animals[].scars` 0..1 | перевешивает человека; животное помещается на верхнюю часть журнала 0,3 с после начала |

`Scripts/hero/setkit.py`: `View` (Место = метров впереди, метров справа), `Objects` (Об этом пишет .dfor), `merge` (Пишет только заданные наборы), `tour` (Много вариантов в одном старте). `Scripts/hero/preview.py`: рисует набор в качестве точек от своей камеры в 2 с, без двигателя: сочиняйте там сначала.
`Scripts/hero/b_sets.py write` делает style02, 05, 06, 07 снова (нужно после новой посадки или местности: высоты запекаются в файлы .dfor) m/s x разминка перед первым кадром: его место старта так далеко назад.

`cmd` из набора: консольные линии, последний шаг постановки. `dino.Stage Name Value ...` = Воздух и сорт этого набора, работает в Судоходстве, заменяет предыдущий список. Названия: поля FNatureLook (Fog Haze Mist Cover Rain Wind) ExposureBias Контрастное насыщение ...), `SnowCover IceCover Frost Wetness`, `SunTurn` (degrees), `Warm` (Кельвин прибавил к белому балансу, + теплее), `Tint` (green/magenta), `LumenTrace LumenView` (См. Каждый набор дает `SnowCover 0 IceCover 0 Frost 0`, В противном случае зима на съемочной площадке перед пребыванием.
После прыжка часа экспозиция оседает в 3 с (NatureDirector, Спешите; набор потребностей `-Warmup=3` или более.
Быстрый тур по сет-вариантам без прикосновений sets.json или повар: `python Scripts/hero/tour.py <out> <function of Work/hero/f/variants.py>` Запуск упакованной игры (`SB=hra` в окружающей среде: песочница, для шейдерных изменений) с `-SetFile` Абсолютный `forest` Пути; 17 картин в 94 с.
`python Scripts/hero/clips.py <out> [names] [--shots] [--sb hra]`: 6 с каждой сцены (или по одной картинке 2560х1440 каждая) за один старт, около 2,5 минут за восемь; сцены охотника должны приходить перед сценами камеры. Ходячие стиля03 и стиля07 пересекают кадр в течение 6 с после 3 с разминки. Наборы написаны `Scripts/hero/a_sets.py merge` (01 03 04 10) и `b_sets.py write` (02 05 06 07: Меняйте их там, а не в sets.json.
