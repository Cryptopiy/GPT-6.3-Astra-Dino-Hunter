[English · machine translation](COMMANDS.en.md)

[Как скачать игру](../README.md#ru). После распаковки подставьте в команды ниже путь к `DinoHunter.exe` из папки игры вместо `Build/Windows/DinoHunter.exe`.

<!-- archive -->

# Dino Hunter: запуск, управление, съёмка

Игра: `Build/Windows/DinoHunter.exe`, запускается двойным щелчком. Ничего устанавливать не нужно.

## Управление

| Клавиша | Действие |
|---|---|
| `W A S D`, мышь | идти, смотреть |
| `Shift` | бежать; в прицеле задержать дыхание |
| `Alt` | лёгкий бег |
| `C` / `X` | пригнуться / лечь |
| пробел | перешагнуть, взобраться |
| правая кнопка | прицелиться, колесо меняет кратность |
| левая кнопка | выстрел; пока держите, видно попадание, отпустили: передёргивается затвор |
| `R` | зарядить один патрон |
| `F` | осмотреть винтовку |
| `E` | осмотреть след, кровь, добытого зверя; у костра: отдых |
| `Q` | проверить ветер |
| `J` | полевой журнал |
| `F1` | подсказка по клавишам |
| `Esc` | меню, выход |

Настройки (качество, чёткость, окно, громкость, мышь, камера за пулей, язык) находятся в меню.

## Съёмка без человека

Игра сама ставит сцену, играет, пишет видео и закрывается. Окно не открывается, компьютером можно пользоваться.

```powershell
cd "Build\Windows"
.\DinoHunter.exe -Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0 -Seconds=30 -Record=Clips/trex_night
```

Получится `Clips/trex_night.mp4` (2560×1440, 60 кадров в секунду, звук) и `Clips/trex_night.events.json` рядом с игрой, копия последнего файла событий лежит там же под именем `events.json`. Запись идёт медленнее реального времени, рывков в файле нет.

| Параметр | Значения | Если не указать |
|---|---|---|
| `-Scene` | `Hunt` охота, `World` мир без охоты, `Showcase` зверь или винтовка крупно, `Camp` лагерь, `Timelapse` сутки или год ускоренно | обычная игра с меню |
| `-Species` | `Triceratops`, `Parasaurolophus`, `TRex`, `Deinonychus`, `Pachycephalosaurus`, `Ankylosaurus`, `Gallimimus`, `Rifle` | кто встретится |
| `-Count` | сколько зверей, 0 = как бывает у вида | 0 |
| `-Distance` | метры до зверя в начале | естественно для вида |
| `-Place` | `Lake`, `River`, `OldForest`, `AspenSlope`, `Meadow`, `Camp`, а также `Stream` и `Ledges` | лагерь |
| `-Hour` | `22`, `7:30`, `7.5` | утро |
| `-Weather` | `Clear`, `Fog`, `Rain`, `Storm`, `Snow` | `Clear` |
| `-Season` | `Spring`, `Summer`, `Autumn`, `Winter` | `Summer` |
| `-Seed` | число: та же сцена при повторе, 0 = случайно | 0 |
| `-Camera` | `Player` глаза охотника, `Scope` прицел, `Follow` за зверем, `Orbit` вокруг, `Bullet` за пулей, `Free` путь из файла | `Player` |
| `-AutoPlay` | `Walk`, `Stalk`, `Hunt`, `Shoot`, `Reload` | никто не управляет |
| `-HUD` | `0`, `1` | `1` |
| `-Seconds` | длина ролика; в `Timelapse` за это время проходят сутки или год | 10 |
| `-Record` | путь к видео без расширения | не пишет |

Дополнительно:

| Параметр | Что делает |
|---|---|
| `-Shot=Shots/a` | одна картинка `a.png` вместо видео; с `-ShotEvery=0.5 -Seconds=5` серия `a_000.png`, `a_001.png`… |
| `-Res=3840x2160 -FPS=30` | другой размер и частота |
| `-Warmup=5` | сколько секунд игры проходит до первого кадра (3) |
| `-CamPath=Paths/ridge.json` | путь для `-Camera=Free` |
| `-Lapse=Seasons` | в `Timelapse`: год вместо суток, час стоит на месте |
| `-ShowAction=call` | в `Showcase`: только одно действие зверя вместо всей программы |
| `-RifleDemo=Move` | в `Showcase -Species=Rifle`: винтовка в движении |
| `-ShowWindow` | показывать окно во время записи |
| `-Lang=en` | английский язык |

Неверное значение игра не принимает: пишет в журнал список верных и продолжает со значением по умолчанию. Код выхода 0 значит, что файлы готовы; при ошибке рядом с видео появляется `имя.error.txt` с причиной.

## Готовые примеры

```powershell
.\DinoHunter.exe -Scene=World -Place=Lake -Hour=6 -Weather=Fog -Season=Summer -Seed=3 -HUD=0 -Seconds=20 -Record=Clips/lake_dawn
```
```powershell
.\DinoHunter.exe -Scene=Hunt -Species=Triceratops -Count=3 -Distance=60 -Place=River -Hour=17 -Season=Autumn -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0 -Seconds=60 -Record=Clips/triceratops_river
```
```powershell
.\DinoHunter.exe -Scene=Hunt -Species=Deinonychus -Count=3 -Distance=30 -Place=AspenSlope -Hour=9 -Season=Summer -Seed=5 -AutoPlay=Stalk -HUD=0 -Seconds=40 -Record=Clips/pack
```
```powershell
.\DinoHunter.exe -Scene=Showcase -Species=TRex -Place=River -Hour=9 -Seed=1 -Camera=Orbit -HUD=0 -Seconds=60 -Record=Clips/trex_show
```
```powershell
.\DinoHunter.exe -Scene=Showcase -Species=Rifle -Place=Meadow -Hour=9 -AutoPlay=Reload -HUD=0 -Seconds=15 -Record=Clips/rifle_reload
```
```powershell
.\DinoHunter.exe -Scene=Camp -Hour=20:30 -Weather=Clear -Season=Summer -HUD=0 -Seconds=20 -Record=Clips/camp_evening
```
```powershell
.\DinoHunter.exe -Scene=Timelapse -Place=Lake -Hour=4 -Season=Summer -HUD=0 -Seconds=24 -Record=Clips/lake_day
```
```powershell
.\DinoHunter.exe -Scene=Timelapse -Lapse=Seasons -Place=River -Hour=10 -HUD=0 -Seconds=30 -Record=Clips/river_year
```

## Охоты, проверенные на этой сборке

Все с `-Scene=Hunt -Camera=Player -AutoPlay=Hunt -HUD=0`. Пробовать быстрее с `-Res=640x360`: в ночной охоте при малом и полном размере кадра всё произошло в те же секунды.

| Команда | Что происходит |
|---|---|
| `-Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Seconds=30` | ночная гроза, силуэт в прицеле с 2 с, выстрелы на 10, 13, 16, 20 и 27 с, с 13 с бросок на охотника до 8 м. Готовый файл: `Clips/trex_night.mp4` |
| `-Species=Triceratops -Count=3 -Distance=60 -Place=River -Hour=17 -Season=Autumn -Seed=7 -Seconds=20` | осенняя река, стадо видно всё время, выстрелы на 10, 13 и 18 с, все попали |
| `-Species=Parasaurolophus -Count=4 -Distance=80 -Place=Lake -Hour=6.5 -Season=Summer -Seed=3 -Seconds=20` | рассвет у озера, стадо на мелководье, выстрел на 8 с |
| `-Species=Gallimimus -Count=8 -Distance=90 -Place=Meadow -Hour=9 -Season=Spring -Seed=5 -Seconds=14 -FPS=30` | стая в прицеле, выстрел на 5 с, лёгкие навылет, стая срывается |
| `-Species=Ankylosaurus -Count=1 -Distance=55 -Place=Stream -Hour=11 -Season=Winter -Weather=Snow -Seed=4 -Seconds=26 -FPS=30` | снегопад, выстрелы на 12, 18 и 24 с, зверь поворачивается хвостом и поднимает булаву |
| `-Species=Deinonychus -Count=3 -Distance=35 -Place=AspenSlope -Hour=9 -Season=Autumn -Seed=5 -Seconds=16 -FPS=30` | золотые осины, хищник в 32 м, выстрел на 13 с |
| `-Species=Pachycephalosaurus -Count=2 -Distance=60 -Place=Ledges -Hour=16 -Season=Summer -Seed=6 -Seconds=18 -FPS=30` | зверь за молодой ёлкой, выстрелы на 12 и 14 с |
| `-Species=TRex -Count=1 -Distance=70 -Place=Meadow -Hour=18.5 -Season=Summer -Seed=11 -Seconds=12 -FPS=30` | вечерний луг, тираннозавр в прицеле с 1 с, охотник подкрадывается |
| `-Species=Triceratops -Count=3 -Distance=50 -Place=River -Hour=7:30 -Weather=Fog -Season=Spring -Seed=7 -Seconds=6`, здесь `-Camera=Scope -AutoPlay=Shoot` | туманная река, три трицератопса пьют, крупно в прицеле |

Строки с `-FPS=30` проверены при 30 кадрах в секунду. При 60 охота с тем же семенем может пойти иначе: это другой шаг времени.

Чтобы получить другой исход, меняйте только `-Seed`: место, зверь и время остаются, поведение зверей и охотника будет другим. До первого кадра звери охотника не замечают, дальше всё решают они сами.

Готовые ролики в `Clips/`: `trex_night.mp4` (2560×1440), `bullet_camera.mp4` (1280×720, камера за пулей), `triceratops_charge_preview.mp4` (960×540, событие 2 из `Docs/EVENTS.md`), `style/` (восемь постановок по 6 секунд).

## Постановочные сцены

Десять картинок из папки `Style` поставлены в самой игре: место, свет, звери, растения. Запуск: `-Scene=Showcase -Set=имя`.

```powershell
.\DinoHunter.exe -Scene=Showcase -Set=style07 -HUD=0 -Seconds=6 -Record=Clips/style07
```

| `-Set=` | Что в кадре |
|---|---|
| `style01` | весеннее утро у озера: паразауролоф с детёнышем на мелководье, винтовка в руках |
| `style02` | след тираннозавра с водой на грязной лесной тропе |
| `style03` | осенний закат: семья трицератопсов переходит реку |
| `style04` | зимние сумерки у озера, последний свет на вершинах, винтовка в руках |
| `style05` | ночь, луна сквозь туман: тираннозавр между двумя старыми стволами у ручья |
| `style06` | дейноних на мшистом бревне у ручья под дождём |
| `style07` | утренний туман: тираннозавр идёт по галечной косе |
| `style08` | винтовка на старой куртке на столе у озера |
| `style09` | рука в перчатке на рукоятке затвора |
| `style10` | паразауролоф в прицеле |

Час, погоду и время года сцена берёт из своих настроек, но `-Hour`, `-Weather` и `-Season` в командной строке важнее. Картинка вместо видео: `-Shot=Shots/style07` вместо `-Record`. Настройки сцен лежат в `Content/Data/sets.json`. Готовые ролики: `Clips/style/`.

## Шесть событий живой охоты

Команды с семенами, при которых событие случается само, и секунды лежат в `Docs/EVENTS.md`: тираннозавр приходит на добычу, атака трицератопса, стая галлимимов мимо охотника, дейнонихи идут следом, силуэт в ночной грозе, тираннозавр гонит стадо.

## Файл событий

```json
{"clip": "...", "fps": 60, "frames": 1800, "seconds": 30, "seed": 7, "scene": "...",
 "events": [{"t": 7.42, "frame": 445, "type": "shot", "who": "...", "species": "...", "location": [x, y, z], "data": {}}]}
```

`t`: секунды от первого кадра. Главные виды событий:

| Событие | Что произошло |
|---|---|
| `alarm` | зверь сменил состояние: спокоен, насторожен, встревожен, бежит, нападает |
| `shot`, `hit`, `miss` | выстрел; попадание (дальность, органы, вышла ли пуля, остановила ли броня); промах |
| `attack`, `attack_hit`, `player_hurt`, `player_death`, `wake` | нападение зверя, удар, ранение и гибель охотника, пробуждение в лагере |
| `death` | гибель зверя |
| `trail`, `examine`, `trophy` | охотник идёт по следу, осматривает след или зверя, трофей записан в журнал |
| `rifle`, `stage` | затвор и патроны; что сейчас делает автоигрок |
| `lightning`, `thunder`, `timelapse`, `showcase` | молния, гром, ход суток, смена действия в показе |
| `mind_flee`, `mind_charge`, `mind_warn`, `mind_shadow` и другие `mind_…` | решение зверя: бежать, броситься, угрожать, идти следом |

## Путь свободной камеры

```json
{"height": "ground", "look_at": "subject", "handheld": 0.5, "loop": false, "space": "world",
 "keys": [{"t": 0, "pos": [0, 0, 170], "rot": [-3, 90, 0], "fov": 50},
          {"t": 6, "pos": [800, 200, 170], "fov": 40}]}
```

Сантиметры и градусы, `rot` = наклон, поворот, крен. `height: ground`: высота считается от земли под камерой. `look_at: subject`: камера держит зверя в кадре. `space: subject`: положения считаются от зверя, x = вперёд от него. Готовые пути лежат рядом с игрой в папке `Paths`: `ridge` (зверь на склоне), `shore` (зверь у воды), `trex_ridge`, `raptor`, `runner`, `club`, `dome`, `creek` и другие; почти все сняты в `-Scene=Showcase` от выбранного зверя.
