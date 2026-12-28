[English · machine translation](COMMANDS.en.md)

[Как скачать игру](../README.md#ru). После распаковки подставьте в команды ниже путь к `DinoHunter.exe` из папки игры вместо `Build/Windows/DinoHunter.exe`.

<!-- archive -->

# Команды съёмки Dino Hunter

Двойной щелчок по `Build/Windows/DinoHunter.exe` запускает обычную игру. Те же параметры, что ниже, дописывают к этому файлу, и игра сама ставит сцену, снимает её и закрывается.

    Build\Windows\DinoHunter.exe -Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0 -Seconds=30 -Record=Clips/trex_night

Во время записи окна нет: игра рисует в память, экран, мышь и колонки свободны. Запись идёт со скоростью видеокарты и может быть медленнее или быстрее реального времени, на ролик это не влияет.

Что из списка уже проверено настоящим запуском собранной игры, записано в разделе «Состояние» в конце.

## Сильные сцены для фильма

Все сняты командой `-Record` финальной сборкой 26.12, секунды взяты из `events.json` роликов. Та же команда повторяет сцену почти точно, размер кадра на неё не влияет: одиннадцать сцен из двенадцати при повторной съёмке совпали до пары десятых секунды. Сцена 4 длинная, и после падения добычи её дубли расходятся. Снимки `-Snap` идут иначе: у них нет разгона мира перед первым кадром, поэтому секунды там другие.

К каждой команде добавьте `-HUD=0 -Record=Clips/<имя>`. Порядок: от самой сильной.

    # 1. Полёт за пулей в трицератопса на закатной реке. 3,6 с выстрел и полёт, 5-7 с зверь крупно поворачивает голову, 8,9 с второй полёт, 10,4 с попадание в голову
    DinoHunter.exe -Scene=Hunt -Species=Triceratops -Count=3 -Distance=55 -Place=River -Hour=17.6 -Weather=Clear -Season=Autumn -Seed=4 -Camera=Bullet -AutoPlay=Shoot -Seconds=12
    # 2. Ночная гроза. 12-35 с тираннозавр ходит между стволами, молнии на 24 и 28 с, 37 с он смотрит прямо в прицел, 39 с выстрел и бросок, 46 с падает у ног охотника, 56 с трофей
    DinoHunter.exe -Scene=Hunt -Event=StormShadow -Seed=12 -Camera=Player -AutoPlay=Hunt -Seconds=60
    # 3. Тираннозавр гонит стадо через реку, всё в прицеле. 5-19 с погоня, 21-23 с он берёт паразауролофа в воде
    DinoHunter.exe -Scene=Hunt -Event=RexChase -Seed=1 -Camera=Player -AutoPlay=Hunt -Seconds=24
    # 4. Хищник приходит на добычу. 11 с выстрел, 16 с добыча падает, 70 с трофей, дальше дубли расходятся: 83-113 с выходит тираннозавр, 104-120 с погоня и выстрелы, 116-129 с охотник гибнет у реки. Снимите два-три дубля и берите лучший
    DinoHunter.exe -Scene=Hunt -Event=RexCarcass -Seed=7 -Camera=Player -AutoPlay=Hunt -Seconds=131
    # 5. Трицератопс из реки. 7-13 с он в прицеле посреди реки, 10 с поворачивается к охотнику, 19-26 с выходит на берег в нескольких метрах
    DinoHunter.exe -Scene=Hunt -Event=TrikeCharge -Seed=1 -Camera=Player -AutoPlay=Hunt -Seconds=30
    # 6. Атака трицератопса. 21 с он встаёт против охотника, 26 с сбивает его, 40 с второй удар и гибель
    DinoHunter.exe -Scene=Hunt -Event=TrikeCharge -Seed=4 -Camera=Player -AutoPlay=Hunt -Seconds=45
    # 7. Стая галлимимов пробегает рядом. 6-9 с, ближе всего на 8 с, 10 с она же в прицеле. С -Seed=1 вся стая идёт мимо на 6-11 с
    DinoHunter.exe -Scene=Hunt -Event=GalliRush -Seed=3 -Camera=Player -AutoPlay=Hunt -Seconds=16
    # 8. Паразауролофы в утреннем тумане. 0-9 с стадо пьёт, 10-17 с головы крупно с отражением
    DinoHunter.exe -Scene=World -Species=Parasaurolophus -Place=Lake -Hour=7.5 -Weather=Fog -Season=Spring -Camera=Follow -Seconds=20
    # 9. Закат над рекой. 10-29 с четыре выстрела, 22-27 с трицератопс боком в воде, в прицеле
    DinoHunter.exe -Scene=Hunt -Species=Triceratops -Count=3 -Distance=55 -Place=River -Hour=17.6 -Weather=Clear -Season=Autumn -Seed=4 -Camera=Player -AutoPlay=Hunt -Seconds=30
    # 10. Тираннозавр крупно на лугу. 0-5 с весь зверь, 6-11 с голова
    DinoHunter.exe -Scene=Showcase -Species=TRex -Place=Meadow -Hour=17.5 -Weather=Clear -Season=Summer -Seconds=12
    # 11. Четыре сезона у озера. 0-8 с лето, 10-14 с осень, 17-20 с зима, с 22 с весенний туман
    DinoHunter.exe -Scene=Timelapse -Timelapse=Seasons -Place=Lake -Seconds=24
    # 12. Золотые осины, полёт камеры между стволами
    DinoHunter.exe -Scene=World -Place=AspenSlope -Hour=16.5 -Weather=Clear -Season=Autumn -Camera=Free -CameraPath=AspenSlope -Seconds=30

Ещё одна сцена, слабее: дейнонихи идут следом (`-Event=RaptorTrail -Seed=8 -AutoPlay=Walk -Seconds=27`). На 17-25 с трое стоят на тропе в прицеле, но серые звери среди папоротников видны плохо.

Перед съёмкой освободите видеокарту. На свободной карте ролик 2560×1440 пишется почти в реальном времени, рядом с другой игрой в десять и более раз медленнее.

## 1. Сцена

| Параметр | Значения | Если не указан |
|---|---|---|
| `-Scene=` | `Hunt` охота, `World` мир без охоты, `Showcase` зверь или винтовка крупно и все анимации по очереди, `Camp` лагерь, `Timelapse` сутки или сезоны ускоренно | обычная игра с меню |
| `-Species=` | `Triceratops`, `Parasaurolophus`, `TRex`, `Deinonychus`, `Pachycephalosaurus`, `Ankylosaurus`, `Gallimimus`, `Rifle` | выбирает сцена |
| `-Count=` | сколько зверей в группе. Тираннозавр один на карту | обычный размер группы этого вида |
| `-Distance=` | метры от охотника до ближайшего зверя | выбирает сцена |
| `-Place=` | `Lake` озеро, `River` река, `OldForest` старый лес, `AspenSlope` осиновый склон, `Meadow` луг, `Camp` лагерь | любимое место этого вида |
| `-Hour=` | час от 0 до 24, можно дробный: `19.5` | выбирает сцена |
| `-Weather=` | `Clear` ясно, `Fog` туман, `Rain` дождь, `Storm` гроза, `Snow` снегопад | выбирает сцена |
| `-Season=` | `Spring`, `Summer`, `Autumn`, `Winter` | выбирает сцена |
| `-Seed=` | целое число, фиксирует начальные условия. Поведение зверей меняется от зерна к зерну | 1 для съёмки, в обычной игре случайное |
| `-Timelapse=` | `Day` сутки, `Seasons` сезоны в `-Scene=Timelapse` | `Day` |
| `-Variant=` | модель в `Showcase`. `Juvenile` для трицератопса, паразауролофа и галлимима, `OldBull` для трицератопса, тираннозавра и анкилозавра, `Female` для пахицефалозавра | взрослый |
| `-ColorVariant=` | окрас в `Showcase`, от 0 до 3 | основной |
| `-Event=` | в `Showcase` начинает показ с нужного действия, например `LookAround`, `Drink`, `Call`, `RearUp` у паразауролофа, `Threat` и `Attack` у анкилозавра. В `Camp` доступны `Table` (за столом, кадр `camp_day`), `Standing`, `Rest`, `RestMenu`, `Journal`. В `Hunt` шесть событий, см. ниже | с начала сцены |
| `-Seconds=` | длина сцены. После неё игра закрывается | сцена решает сама, при записи не дольше 600 с |

Сцена задаёт только условия. Дальше звери живут по обычным правилам, поэтому нужного события может и не быть. Если охота вышла скучной, меняй `-Seed`.

Ошибку в значении игра не прячет: в журнале появится строка `Unknown value`.

### События охоты

`-Scene=Hunt -Event=<имя>` ставит условия, при которых событие вероятнее всего: вид из `world.json` с открытым обзором, места зверей, голод или жажду, ветер, час, погоду и сезон. Вид выбирает зерно, `-Place=` его закрепляет. Дальше решают сами звери: при другом `-Seed` исход другой.

| `-Event=` | Условия | Чего ждать | В симуляции, из 10 зёрен |
|---|---|---|---|
| `RexCarcass` | пять паразауролофов на галечном берегу или у лесного ручья, 19:48, голодный тираннозавр спит в 100-180 м, в стороне от ветра | после выстрела и добычи лес замолкает, через 45-90 с из леса выходит тираннозавр | 9 |
| `TrikeCharge` | трицератопсы с детёнышем в 42 м, река, 17:36, осень | храп, рытьё земли, атака по прямой | 10 (только начало атаки) |
| `GalliRush` | тринадцать галлимимов на лугу или у реки, за ними дейнонихи, 10:00 | стая пробегает мимо охотника в 10-40 м | 9 |
| `RaptorTrail` | три дейнониха в 40 м за спиной, на следе охотника, старый лес, 20:24. Снимать с `-AutoPlay=Walk` | охотник оглядывается, видит стаю, та замирает и обходит его | 8 |
| `StormShadow` | жаждущий тираннозавр идёт к ручью, старый лес, 22:36, гроза за просветом | молнии освещают просвет, зверь выходит между стволами | 8 |
| `RexChase` | семь паразауролофов у реки, 20:00, голодный тираннозавр в 54-72 м от стада | тираннозавр гонит стадо поперёк вида | 8 |

Лучшие зёрна каждого события с точными секундами стоят в разделе «Сильные сцены для фильма» в начале файла.

## 2. Камера и автоигрок

| Параметр | Значения |
|---|---|
| `-Camera=` | `Player` глаза охотника, `Free` путь из файла, `Follow` следует за зверем, `Orbit` облёт, `Scope` через прицел, `Bullet` за пулей |
| `-CameraPath=` | имя маршрута для `Free`, например `Lake`, `AspenSlope` или `Camp`. Можно указать свой JSON относительно папки игры |
| `-AutoPlay=` | `Walk` идёт, `Stalk` подкрадывается, `Hunt` охотится целиком, `Shoot` стреляет, `Reload` перезаряжает |
| `-HUD=` | `1` интерфейс виден, `0` чистая картинка |
| `-FrameStats` | в журнал пишутся частота кадров и заминки длиннее 50 мс. С `-PlayerQuality` сцена идёт с настройками графики игрока, без него с полным качеством съёмки |

В `Hunt` камера `Scope` без стрельбы позволяет наблюдать зверя. До начала кадра игра ищет просвет в растительности на той же дистанции. Прежнюю точку можно проверить с `-NoScopeScout`. Охотник поднимает винтовку, переводит взгляд с головы на плечо и опускает её, если теряет зверя из виду. При `-Camera=Bullet` без автоигрока он пытается выстрелить. Для серии снимков вокруг события из журнала готового теста можно выполнить `python Tools/event_sheet.py firsthunt shot --before 0.4 --after 1`. Кадры и время относительно выстрела появятся в `_scratch/review/firsthunt_shot0.jpg`.

### Игра по сценарию: `-Play=`

`-Play=<файл.txt>` нажимает настоящие клавиши и кнопки мыши в обычной игре с меню. Команды идут тем же путём, что и ввод человека (Slate, фокус, захват мыши, Enhanced Input), курсор Windows не двигается. Работает без окна.

    DinoHunter.exe -RenderOffscreen -ResX=1280 -ResY=720 -ForceRes -Play=_scratch/player/way2.txt -UserDir=C:/DinoTest

`-UserDir=` кладёт сохранение и настройки в отдельную папку, чтобы проба не тронула журнал игрока. `-PlayFixed` включает ровный шаг 1/60 с, `-PlayOut=` меняет папку снимков (обычно рядом с файлом), `-PlayReport=` задаёт секунды между строками `play state` в журнале, 0 их выключает.

В строке файла сначала время, потом команда. `3.0` считается от начала игры, `+0.5` от конца прошлой строки. После `#` идёт примечание.

| Команда | Что делает |
|---|---|
| `key W down`, `key W up`, `key E` | держать, отпустить, нажать коротко. Имена клавиш Unreal: `LeftShift`, `SpaceBar`, `Escape` |
| `mouse Right down`, `mouse Left click`, `wheel -2` | кнопки и колесо |
| `look 400 -60 1.2` | сдвиг мыши в точках за столько секунд |
| `click 180 341`, `move 180 341`, `drag 640 560 760 560 0.4` | меню, координаты картинки 1280×720 |
| `choose Новая охота` | щелчок по строке меню, которая начинается с этих слов |
| `aim nearest TRex 6` | вести взгляд мышью за целью столько секунд. Цели: `nearest [вид]`, `dead`, `track`, `blood`, `fire`, `book`, `use`, `Lake` и другие места, `yaw 90` |
| `go nearest 60` | то же и идти, обходя стволы шагом в сторону |
| `wait near 90 60` | ждать условие не дольше 60 с: `play`, `menu`, `free`, `ready`, `use`, `dying`, `dead`, `near <м>`, `sight <м>`, `close <цель> <м>` |
| `hunt [вид] 300` | подойти к зверю, прицелиться и стрелять, пока один не ляжет, не дольше 300 с. Рука для проб: она знает, где звери |
| `place River`, `stats имя` | для замеров с `-FrameStats`: встать на точку обзора места, записать скорость кадров с прошлой строки `stats` |
| `release`, `clear`, `active 0`, `snap имя`, `console ...`, `quit` | отпустить всё, закрыть меню или журнал, окно потеряло фокус, снимок, команда консоли, выход |

## 3. Запись

`-Record=Clips/trex_night` даёт:

| Файл | Что внутри |
|---|---|
| `Clips/trex_night.mp4` | готовый ролик: ровно 60 кадров в секунду, 2560×1440, звук 48 кГц стерео |
| `Clips/trex_night.events.json` | таймкоды событий, лежит рядом с роликом |
| `Clips/trex_night/events.json` | тот же файл под именем из задания. У каждого ролика своя папка, поэтому записи не затирают друг друга |

**Где искать.** Относительный путь считается от папки игры, а не от текущей папки консоли. Для `Game-48h/Build/Windows/DinoHunter.exe` это `Game-48h/Clips/...`. Если папку `Windows` унести в другое место, ролики лягут рядом с `DinoHunter.exe`. Можно указать и полный путь: `-Record="D:/Видео/дубль 3"`. Старый ролик с тем же именем заменяется.

| Параметр | Что делает | По умолчанию |
|---|---|---|
| `-ResX= -ResY=` | размер кадра. Ширина кратна 4, высота кратна 2. Достаточно одного числа, второе посчитается как 16:9 | 2560 и 1440 |
| `-RecordCodec=` | `H264` 8 бит, открывается везде; `HEVC` 10 бит, ровнее небо и туман | `H264` |
| `-RecordQuality=` | 10–30, меньше значит лучше и тяжелее | 17 |
| `-RecordBlur=` | смаз движения: 0 нет, 0.5 как у киноплёнки | 0.4 |
| `-RecordScalability=` | общий уровень графики: 3 высокий, 4 кинематографический, медленнее | 3 |
| `-RecordPreroll=` | сколько секунд мир живёт с уже расставленными зверями до первого кадра | 1.5 |
| `-RecordSettle=` | сколько ещё ждать дозагрузки, пока время в игре стоит, секунды | 3 |
| `-RecordWait=` | предел ожидания загрузки мира, секунды | 300 |
| `-FFmpeg=` | путь к `ffmpeg.exe`, если его нет в PATH | из PATH |
| `-RecordSoftware` | сжимать процессором, а не видеокартой | выключено |
| `-RecordKeepRaw` | не удалять промежуточные файлы из папки ролика | выключено |
| `-RecordAudioOffset=` | сдвиг звука в отсчётах, 800 отсчётов это один кадр | измерен проверкой `-RecordSyncTest` |
| `-OnScreen` | запись с видимым окном, для отладки | выключено |

Для записи нужен `ffmpeg`. В сборку он не входит. Без него игра пишет ошибку в журнал и закрывается с кодом 4.

**Код завершения.** 0: ролик цел, число тактов игры, кадров и звука совпало. 3: что-то не совпало или кодировщик упал, ролик брать нельзя. 4: нет ffmpeg или некуда писать. 5: не тот размер кадра, нет места на диске или нет звукового устройства.

### events.json

```json
{"clip": "trex_night", "video": "trex_night.mp4", "fps": 60, "width": 2560, "height": 1440, "frames": 1800, "seconds": 30, "command": "...",
 "events": [{"time": 12.35, "frame": 741, "type": "shot", "value": 61.5, "pos_m": [410.2, -88.0, 3.1]}]}
```

`time` в секундах и `frame` считаются от первого кадра ролика. Типы событий: `alarm` тревога, `shot` выстрел, `hit` попадание, `miss` промах, `attack` атака, `death` гибель зверя, `player_death` гибель игрока. Звук далёкого выстрела приходит позже события, потому что летит со скоростью звука.

## 4. Проверка ролика

    python Tools/check_clip.py Clips/trex_night --seconds 30 --size 2560x1440

Проверяет ровность кадров, повторы, чёрные кадры, наличие и громкость звука, попадание событий в ролик. Складывает лист с кадрами в `_scratch/clips/trex_night_sheet.jpg`. Последняя строка `CLIP OK` и код 0 значат, что ошибок нет.

Проверка синхронности картинки и звука, вспышка и щелчок раз в секунду:

    Build\Windows\DinoHunter.exe -Seconds=62 -Record=Clips/sync -RecordSyncTest
    python Tools/check_clip.py Clips/sync --sync

## 5. Сборка

    python Tools/package.py --compact --jobs 4  # полная сборка в Build/Windows
    python Tools/package.py --quick      # изменился только код или файлы WorldData, DinoData
    python Tools/package.py --only-smoke # снять собранной игрой пробный ролик и проверить его
    python Tools/asset_audit.py --save   # создать контрольный список новой сборки
    python Tools/asset_audit.py --verify # сравнить со списком Docs/tests/release.json

Новые ассеты и шейдеры попадают в игру только при полной сборке. Старая сборка заменяется, только если новая удалась. Параметр `--compact` временно сжимает два локальных кэша компилятора, созданных в сеансе Astra. При следующей компиляции они восстанавливаются с проверкой SHA‑256. При полной сборке `--compact` также делит ресурсы на архивы. После проверки каждого архива UnrealPak освобождает место, занятое его временными данными. Для повторной упаковки после прерывания запустите полную сборку. Опция `--keep-cooked` оставляет временные данные и отключает разбиение.

Проверка состава использует сохранённые в `_scratch/uat` списки UnrealPak и результаты `-Verify`. Она сверяет файлы игры, контрольные суммы архивов, профили зверей, банк звуков, части и циклы винтовки, карты местности. Ключ `--require-all` требует всех семерых взрослых животных.

## 6. Примеры

Дополняются по мере готовности сцен.

    # Тираннозавр ночью в грозу
    DinoHunter.exe -Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0 -Seconds=30 -Record=Clips/trex_night

    # Стадо паразауролофов у озера утром в тумане, без охотника
    DinoHunter.exe -Scene=World -Species=Parasaurolophus -Place=Lake -Hour=7.5 -Weather=Fog -Season=Spring -Camera=Follow -HUD=0 -Seconds=20 -Record=Clips/para_dawn

    # Винтовка крупно, все анимации
    DinoHunter.exe -Scene=Showcase -Species=Rifle -HUD=0 -Seconds=40 -Record=Clips/rifle

    # Смена сезонов у озера
    DinoHunter.exe -Scene=Timelapse -Timelapse=Seasons -Place=Lake -HUD=0 -Seconds=24 -Record=Clips/seasons

    # Дейноних на берегу, крупный план, шаг. Для водопоя добавьте -Event=Drink и -Seconds=6
    DinoHunter.exe -Scene=Showcase -Species=Deinonychus -Place=River -Hour=16.18 -Season=Summer -Weather=Clear -Camera=Orbit -HUD=0 -Seconds=15

    # Ближнее наблюдение через прицел с берега озера
    DinoHunter.exe -Scene=Hunt -Species=Deinonychus -Place=Lake -Count=1 -Distance=14 -Seed=4 -Hour=16.9 -Weather=Clear -Season=Summer -Camera=Scope -HUD=0 -Seconds=9

    # Проверка падения на осиновом склоне, без стрельбы. Статистика в журнале запуска
    DinoHunter.exe -Scene=Showcase -Species=Deinonychus -Place=AspenSlope -Hour=14.8 -Season=Summer -Weather=Clear -Camera=Orbit -HUD=0 -Seconds=12 -Seed=3 -TestBody=die -TestSide=-68 -FallStats

    # Самка пахицефалозавра у реки с начала крупного плана
    DinoHunter.exe -Scene=Showcase -Species=Pachycephalosaurus -Place=AspenSlope -Hour=9.4 -Season=Summer -Weather=Clear -Camera=Orbit -HUD=0 -Seconds=18
    DinoHunter.exe -Scene=Showcase -Species=Pachycephalosaurus -Variant=Female -Place=River -Hour=16.9 -Weather=Clear -Season=Summer -Camera=Orbit -Event=LookAround -HUD=0 -Seconds=8

    # Падение в русло, снос течением и остановка на отмели
    DinoHunter.exe -Scene=Showcase -Species=Pachycephalosaurus -Place=River -Hour=14.8 -Weather=Clear -Season=Summer -Camera=Orbit -Seed=9 -TestBody=die -TestSide=69 -FallStats -HUD=0 -Seconds=40

    # Пахицефалозавр кормится среди осин, наблюдение без выстрела
    DinoHunter.exe -Scene=Hunt -Species=Pachycephalosaurus -Place=AspenSlope -Count=1 -Distance=18 -Hour=16.8 -Season=Summer -Weather=Clear -Camera=Scope -HUD=0 -Seconds=13 -Seed=8

    # Осенний поединок. Условия для пяти зверей, наблюдение со стороны
    DinoHunter.exe -Scene=Hunt -Species=Pachycephalosaurus -Count=5 -Distance=130 -Place=AspenSlope -Hour=8 -Season=Autumn -Weather=Clear -Camera=Follow -HUD=0 -Seed=99 -Seconds=52 -Record=Clips/pachy_autumn

    # Анкилозавр у реки с первого плана, затем угроза и удар булавой
    DinoHunter.exe -Scene=Showcase -Species=Ankylosaurus -Place=River -Hour=16.5 -Season=Autumn -Weather=Clear -Seed=6 -HUD=0 -Seconds=84
    DinoHunter.exe -Scene=Showcase -Species=Ankylosaurus -Place=AspenSlope -Hour=10 -Season=Autumn -Weather=Clear -Seed=4 -Event=Threat -HUD=0 -Seconds=11

    # Старый самец анкилозавра на лугу
    DinoHunter.exe -Scene=Showcase -Species=Ankylosaurus -Variant=OldBull -Place=Meadow -Hour=9.5 -Season=Summer -Weather=Clear -Seed=5 -HUD=0 -Seconds=26

    # Стая галлимимов бежит через луг и реку, камера рядом
    DinoHunter.exe -Scene=Hunt -Species=Gallimimus -Count=13 -Place=Meadow -Distance=55 -Hour=17.2 -Season=Summer -Weather=Clear -Seed=5 -AutoPlay=Shoot -Camera=Follow -HUD=0 -Seconds=30

    # Стая проносится мимо охотника после выстрела
    DinoHunter.exe -Scene=Hunt -Event=GalliRush -Seed=3 -AutoPlay=Hunt -Camera=Player -HUD=0 -Seconds=50

    # Галлимим крупно у реки, затем птенец
    DinoHunter.exe -Scene=Showcase -Species=Gallimimus -Place=River -Hour=9 -Season=Summer -Weather=Clear -Seed=4 -HUD=0 -Seconds=60
    DinoHunter.exe -Scene=Showcase -Species=Gallimimus -Variant=Juvenile -Place=Meadow -Hour=9.5 -Season=Summer -Weather=Clear -Seed=4 -HUD=0 -Seconds=24

Параметр `-Seed=99` в сборке с пятью видами привёл к сближению самцов на 38,48 с. Второй пример использует те же условия с `-Seed=22 -Seconds=141`. В нём самцы сошлись на 115,88 с. Ищите `rut` в начале поединка и `rut_contact` при давлении боками. Время в ролике зависит от предварительного прогона и поведения зверей.

## 7. Состояние

В [журнале запусков](Docs/tests/captures.json) собраны параметры запусков именно `Build/Windows/DinoHunter.exe`, контрольные суммы кадров и события. В начале файла поле `missing` показывает, что ещё не проверено. Тесты в редакторе туда не входят. Прогоны относятся к последовательным сборкам игры.

| Что проверено | Прогоны |
|---|---|
| Озеро на рассвете, лагерь у костра | `smoke03`, `camp12` |
| Молодой и старый трицератопсы на реке | `trike_y03`, `trike_o03` |
| Охота и запись со звуком, 600 кадров за 10 секунд | `firsthunt` |
| Паразауролоф встаёт на задние лапы | `para07` |
| Тираннозавр с берега в оптике и падение на двух склонах | `rexscope03`, `rexfall06`, `rexfall07` |
| Ночная гроза в старом лесу, пример в начале файла с серией снимков в течение 42 с | `rexnight05` |
| Дейноних на реке и проверка падения в воду | `deino06`, `deino07`, `defall03` |
| Дейноних в просвете между деревьями через оптику | `descope05`, `descope06`, `descope07` |
| Крупный план дейнониха, поднятые крылья и падение на осиновом склоне | `deino08`, `deino09`, `defall07` |
| Пахицефалозавр на склоне, у реки и за осиной в оптике | `pachi04`, `pachi05`, `pcscope04` |
| Снос течением и падение у озера | `pcfall03`, `pcfall04` |
| Осенние поединки на двух разных участках | `pcrut03`, `pcrut04` |
| Голова зверя в просвете между осинами и наблюдение на лугу | `pcscope06`, `pcscope07` |

Чтобы повторно проверить файлы запусков, в папке проекта выполните `python Tools/capture_audit.py --verify`.

### Проверка 26.12: каждый параметр в собранной игре

Инструмент `python Tools/exe_matrix.py` запускает собранную игру по списку команд и складывает кадры в `_scratch/exe/<имя>`, листы в `_scratch/exe/<имя>.jpg`. Итоги с отзывом о картинке лежат в `Docs/tests/exe_matrix.json`, таблицу печатает `--report`.

| Параметр | Чем проверен |
|---|---|
| `-Scene`: все пять | `event_*`, `walk_*`, `show_*`, `camp_*`, `lapse_*` |
| `-Species`: семь видов и `Rifle` | `show_*` |
| `-Place`: шесть мест | `walk_*`, `free_*` |
| `-Weather` и `-Season`: все | `walk_lake_winter`, `walk_river_spring`, `walk_forest_fog`, `event_storm12`, `free_aspenslope` |
| `-Camera`: все шесть | `event_*`, `free_*`, `follow_galli`, `act_*`, `hunt_pachy`, `bullet` |
| `-AutoPlay`: все пять | `walk_*`, `hunt_para`, `event_*`, `bullet`, `reload` |
| `-Event`: шесть событий охоты, пять в лагере, шесть действий в показе | `event_*`, `camp_*`, `act_*` |
| `-Variant`, `-ColorVariant` 0-3 | `var_*` |
| `-Timelapse`, `-CameraPath` с именем и своим файлом | `lapse_*`, `free_*`, `path_file` |
| `-HUD` 0 и 1, `-Seconds`, `-Snap`, `-SnapEvery` | все прогоны |
| `-Record` | `rec_hunt`, `rec_lake`, `rec_cuts`: 2560×1440, 60 кадров, без битых кадров на склейках, звук около -31 дБ |

Слабые места:

- `Hunt` без `-Event` часто проходит без зверя в кадре. Для фильма берите сцены из начала файла.
- В показе (`Showcase`) у реки зверь на ходу может зайти в иву. Камера сама меняет точку, но самого зверя куст всё равно закрывает. Чисто на лугу.
- `lapse_day`: первая и последняя секунда с белым небом, их лучше срезать.
- `RexChase` с камерой `Follow` показывает стадо, тираннозавр почти не виден.
- Первый кадр после склейки в сериях `-Snap` темнее следующих. В записи `-Record` этого нет.
