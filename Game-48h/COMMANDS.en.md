> Archived notes. Machine translation for reading. Check terms and commands against the [original](COMMANDS.md).

# Dino Hunter capture commands

Use [Play-48h.exe](README.md#en) to install and start the game. The following commands target the installed executable. It sets up a scene, records the requested sequence and exits.

    Build\Windows\DinoHunter.exe -Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0 -Seconds=30 -Record=Clips/trex_night

There's no window when you're recording: the game draws into memory, the screen, the mouse and the speakers are free, and it's recording at the speed of a graphics card, and it can be slower or faster than real time, and it doesn't affect the video.

What has already been verified from the list by the actual launch of the collected game is recorded in the “State” section at the end of the game.

## Strong scenes for the film

All filmed by the team `-Record` final assembly 26.12, seconds taken from `events.json` The same team repeats the scene almost exactly, the size of the frame does not affect it: eleven of the twelve scenes in the reshoot coincided to a couple of tenths of a second. Scene 4 is long, and after the fall of the prey, its takes diverge `-Snap` They don't have the acceleration of the world in front of the first frame, so there are other seconds there.

Add to each team `-HUD=0 -Record=Clips/<имя>`. Order: from the strongest.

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

One more scene, weaker: Deinonychs follow (`-Event=RaptorTrail -Seed=8 -AutoPlay=Walk -Seconds=27`). At 17-25 with three are on the trail in sight, but the gray animals among the ferns are poorly visible.

Before shooting, release the graphics card. On a free map, the 2560×1440 video is written almost in real time, next to another game ten times slower or more.

## 1.Scene

| Parameter | Meanings | Unless specified |
|---|---|---|
| `-Scene=` | `Hunt` hunting, `World` hunted, `Showcase` The Beast or Rifle is Large and All Animations Take Place, `Camp` camp, `Timelapse` day or seasons | menu-play |
| `-Species=` | `Triceratops`, `Parasaurolophus`, `TRex`, `Deinonychus`, `Pachycephalosaurus`, `Ankylosaurus`, `Gallimimus`, `Rifle` | scene |
| `-Count=` | How many animals are there in the group | common-size |
| `-Distance=` | Meters from hunter to nearest beast | scene |
| `-Place=` | `Lake` lake, `River` river, `OldForest` woodland, `AspenSlope` pinhole, `Meadow` grassland, `Camp` camp | favourite |
| `-Hour=` | hour from 0 to 24, can be fractional: `19.5` | scene |
| `-Weather=` | `Clear` clearly, `Fog` fog, `Rain` rainfall, `Storm` storm, `Snow` snowfall | scene |
| `-Season=` | `Spring`, `Summer`, `Autumn`, `Winter` | scene |
| `-Seed=` | Integer, it records the initial conditions. Beast behavior changes from grain to grain | 1 for shooting, in a regular game random |
| `-Timelapse=` | `Day` daylight, `Seasons` seasonly `-Scene=Timelapse` | `Day` |
| `-Variant=` | model `Showcase`. `Juvenile` for triceratops, parasaurolof and gallimimum, `OldBull` for Triceratops, Tyrannosaurus and Ankylosaurus, `Female` pachycephalosaurus | adult |
| `-ColorVariant=` | colour `Showcase`, 0 to 3 | basic |
| `-Event=` | в `Showcase` Start with the right action, for example `LookAround`, `Drink`, `Call`, `RearUp` parasaurol, `Threat` и `Attack` Ankylosaurus `Camp` accessible `Table` (table, frame `camp_day`), `Standing`, `Rest`, `RestMenu`, `Journal`. В `Hunt` Six events, see below | beginning-stage |
| `-Seconds=` | It's the length of the stage, and then the game closes | The scene decides by itself when recording no more than 600 seconds |

The stage only sets the conditions. Then the animals live by the usual rules, so there may not be a necessary event `-Seed`.

The game does not hide the error in meaning: a line will appear in the magazine `Unknown value`.

### Hunting events

`-Scene=Hunt -Event=<имя>` The conditions under which an event is most likely to occur `world.json` open-view, places of beasts, hunger or thirst, wind, hour, weather and season, `-Place=` And then the animals decide, and the other decides `-Seed` second-out.

| `-Event=` | Conditions | What to expect | In a simulation, out of 10 grains |
|---|---|---|---|
| `RexCarcass` | five parasaurolophes on a pebble shore or at a forest stream, 19:48, hungry Tyrannosaurus sleeps 100-180 m away from the wind | After the shot and the extraction, the forest falls silent, after 45-90 seconds, Tyrannosaurus comes out of the forest | 9 |
| `TrikeCharge` | Triceratops with a calf in 42 m, river, 17:36, autumn | snoring, digging, attacking in a straight line | 10 (only the beginning of the attack)) |
| `GalliRush` | Thirteen gallimim in a meadow or by a river, followed by Deinonychi, 10:00 | pack runs past hunter in 10-40m | 9 |
| `RaptorTrail` | three deinonychs 40 meters behind, on the trail of a hunter, old forest, 20:24 `-AutoPlay=Walk` | The hunter looks around, sees the pack, it freezes and goes around it | 8 |
| `StormShadow` | A thirsty Tyrannosaurus walks to a creek, an old forest, 22:36, thunderstorm by lumen | Lightning illuminates the lumen, the beast comes out between the trunks | 8 |
| `RexChase` | seven parasaurolophes by the river, 20:00, hungry tyrannosaurus 54-72 m from the herd | Tyrannosaurus drives herd across species | 8 |

The best grains of each event with exact seconds stand in the Strong Scenes for a Movie section at the beginning of the file.

## 2 Camera and auto player

| Parameter | Meanings |
|---|---|
| `-Camera=` | `Player` hunter-eye, `Free` fileway, `Follow` follow, `Orbit` flyby, `Scope` pointer, `Bullet` bullet-in |
| `-CameraPath=` | route-name `Free`, for example `Lake`, `AspenSlope` or `Camp`. You can give me yours JSON game-folder |
| `-AutoPlay=` | `Walk` moving, `Stalk` sneak up, `Hunt` hunt full, `Shoot` shooter, `Reload` recharge |
| `-HUD=` | `1` interface, `0` blank-picture |
| `-FrameStats` | The magazine is written frame rate and hitches longer than 50 ms `-PlayerQuality` The scene comes with the settings of the player's graphics, without him with full shooting quality |

В `Hunt` camera `Scope` You can see the beast without firing, and before you start, the game looks for a lumen in the vegetation at the same distance `-NoScopeScout`. The hunter picks up his rifle, looks from head to shoulder, and lowers it if he loses sight of the beast `-Camera=Bullet` He's trying to shoot without an autoplayer, and for a series of shots around the event from the finished test log, you can do it `python Tools/event_sheet.py firsthunt shot --before 0.4 --after 1`. The time and time of the shot will appear in `_scratch/review/firsthunt_shot0.jpg`.

### Script game: `-Play=`

`-Play=<файл.txt>` It presses real keys and mouse buttons in a normal menu game. The commands follow the same path as the human input (Slate, focus, mouse capture, Enhanced Input), the cursor Windows It doesn't move. It works without a window.

    DinoHunter.exe -RenderOffscreen -ResX=1280 -ResY=720 -ForceRes -Play=_scratch/player/way2.txt -UserDir=C:/DinoTest

`-UserDir=` puts the save and settings in a separate folder so that the sample does not touch the player's log. `-PlayFixed` flat-step 1/60 с, `-PlayOut=` Changes the folder of pictures (usually next to the file)), `-PlayReport=` sets the seconds between the lines `play state` In the magazine, 0 turns them off.

In the file bar, first time, then command. `3.0` counting, `+0.5` from the end of the last line `#` footnote.

| Team team | What's he doing |
|---|---|
| `key W down`, `key W up`, `key E` | Hold, release, press short. Unreal key names: `LeftShift`, `SpaceBar`, `Escape` |
| `mouse Right down`, `mouse Left click`, `wheel -2` | button-wheel |
| `look 400 -60 1.2` | Mouse shift at points in as many seconds |
| `click 180 341`, `move 180 341`, `drag 640 560 760 560 0.4` | menu, coordinates of the picture 1280×720 |
| `choose Новая охота` | Click on the menu bar that starts with these words |
| `aim nearest TRex 6` | You can look at the target for a second with the mouse: `nearest [вид]`, `dead`, `track`, `blood`, `fire`, `book`, `use`, `Lake` elsewhere, `yaw 90` |
| `go nearest 60` | And then you walk away from the trunk |
| `wait near 90 60` | wait for no longer than 60 s: `play`, `menu`, `free`, `ready`, `use`, `dying`, `dead`, `near <м>`, `sight <м>`, `close <цель> <м>` |
| `hunt [вид] 300` | Go to the beast, aim and shoot until one lies down, no longer than 300 seconds |
| `place River`, `stats имя` | measurement `-FrameStats`: stand at the point of view of the place, record the speed of frames from the last line `stats` |
| `release`, `clear`, `active 0`, `snap имя`, `console ...`, `quit` | release everything, close a menu or magazine, the window has lost focus, shot, console command, output |

## 3.Recording

`-Record=Clips/trex_night` giver:

| File | What's inside |
|---|---|
| `Clips/trex_night.mp4` | finished video: exactly 60 frames per second, 2560×1440, sound 48 kHz stereo |
| `Clips/trex_night.events.json` | Timecode of events, lies next to the roller |
| `Clips/trex_night/events.json` | It's the same file named after the assignment. Each video has its own folder, so the records don't wipe each other out |

**Where to find.** The relative path is counted from the game folder, not the current console folder `Game-48h/Build/Windows/DinoHunter.exe` it `Game-48h/Clips/...`. If the folder `Windows` Take it to another place, the rollers will lie next to `DinoHunter.exe`. You can also point out the full path: `-Record="D:/Видео/дубль 3"`. The old video with the same name is replaced.

| Parameter | What's he doing | By default |
|---|---|---|
| `-ResX= -ResY=` | The width is a multiple of 4, the height is a multiplicity of 2. One number is enough, the second number is 16:9 | 2560 и 1440 |
| `-RecordCodec=` | `H264` 8 bits, opens everywhere; `HEVC` 10 bits, flat skies and fog | `H264` |
| `-RecordQuality=` | 10–30, less means better and heavier | 17 |
| `-RecordBlur=` | Motion lubricant: 0 no, 0.5 as in film | 0.4 |
| `-RecordScalability=` | General level of graphics: 3 high, 4 cinematic, slower | 3 |
| `-RecordPreroll=` | How many seconds does the world live with animals already placed before the first frame | 1.5 |
| `-RecordSettle=` | How much longer to wait for the reboot, while the time in the game is worth, seconds | 3 |
| `-RecordWait=` | Time limit for loading the world, seconds | 300 |
| `-FFmpeg=` | path `ffmpeg.exe`, if he's not PATH | from PATH |
| `-RecordSoftware` | processor, not video card | switched off |
| `-RecordKeepRaw` | Do not delete intermediate files from the roller folder | switched off |
| `-RecordAudioOffset=` | Sound shift in counts, 800 counts is one frame | measured `-RecordSyncTest` |
| `-OnScreen` | recording with visible window, for debugging | switched off |

You need a record `ffmpeg`. It's not in the build. Without it, the game writes an error in the log and closes with code 4.

**Completion code.** 0: the video is intact, the number of strokes of the game, frames and sound matched. 3: something did not match or the encoder fell, you can not take the video. 4: there is no ffmpeg or nowhere to write. 5: the wrong frame size, no space on the disk or no sound device.

### events.json

```json
{"clip": "trex_night", "video": "trex_night.mp4", "fps": 60, "width": 2560, "height": 1440, "frames": 1800, "seconds": 30, "command": "...",
 "events": [{"time": 12.35, "frame": 741, "type": "shot", "value": 61.5, "pos_m": [410.2, -88.0, 3.1]}]}
```

`time` in seconds and `frame` It's counted from the first frame of the video: `alarm` anxiety, `shot` shotgun, `hit` hit, `miss` slip, `attack` attack, `death` slaughter, `player_death` The sound of a distant shot comes later than the event, because it flies at the speed of sound.

## Checking the roller

    python Tools/check_clip.py Clips/trex_night --seconds 30 --size 2560x1440

Checks the level of frames, replays, black shots, the presence and volume of sound, the hit of events in the video `_scratch/clips/trex_night_sheet.jpg`. Last line `CLIP OK` and code 0 means there are no errors.

Check the synchronization of the picture and sound, flash and click once per second:

    Build\Windows\DinoHunter.exe -Seconds=62 -Record=Clips/sync -RecordSyncTest
    python Tools/check_clip.py Clips/sync --sync

## 5.Assembly

    python Tools/package.py --compact --jobs 4  # полная сборка в Build/Windows
    python Tools/package.py --quick      # изменился только код или файлы WorldData, DinoData
    python Tools/package.py --only-smoke # снять собранной игрой пробный ролик и проверить его
    python Tools/asset_audit.py --save   # создать контрольный список новой сборки
    python Tools/asset_audit.py --verify # сравнить со списком Docs/tests/release.json

New Assets and Shaders only enter the game when fully assembled. The old build is replaced only if the new one succeeds `--compact` Temporarily compresses two local compiler caches created in a session Astra. At the next compilation, they are restored with verification SHA‑256, complete assembly `--compact` It also divides resources into archives UnrealPak It frees up the space that's occupied by its temporary data. To repackage after interruption, run the full assembly `--keep-cooked` Leaves temporary data and disables partitioning.

Checking the composition uses the saved in `_scratch/uat` listing UnrealPak results `-Verify`. It checks game files, checksums, animal profiles, sound bank, rifle parts and cycles, terrain maps `--require-all` All seven adult animals are required.

## Examples

Supplemented as the scenes are ready.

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

Parameter `-Seed=99` in an assembly with five species led to a convergence of males by 38.48 seconds `-Seed=22 -Seconds=141`. In it, the males converged on 115.88 s `rut` at the beginning of the fight and `rut_contact` The time in the roller depends on the pre-run and the behavior of the animals.

## 7. Status

В [журнале запусков](Docs/tests/captures.json) The launch parameters are collected `Build/Windows/DinoHunter.exe`, checksums of frames and events. at the beginning of the file field `missing` It shows what's not tested yet. It doesn't include the editor's tests. It's about sequential builds.

| What's tested | Runs |
|---|---|
| Lake at dawn, camp by the campfire | `smoke03`, `camp12` |
| Young and old Triceratops on the river | `trike_y03`, `trike_o03` |
| Hunting and recording with sound, 600 frames in 10 seconds | `firsthunt` |
| Parasaurolof stands on his hind legs | `para07` |
| Tyrannosaurus from shore in optics and a fall on two slopes | `rexscope03`, `rexfall06`, `rexfall07` |
| Night thunderstorm in the old forest, an example at the beginning of a file with a series of images for 42 seconds | `rexnight05` |
| Deinonych on the river and check falling into the water | `deino06`, `deino07`, `defall03` |
| Deinonych in the lumen between trees through optics | `descope05`, `descope06`, `descope07` |
| Deinonych close-up, raised wings and fall on aspen slope | `deino08`, `deino09`, `defall07` |
| Pachycephalosaurus on the slope, by the river and behind the aspen in optics | `pachi04`, `pachi05`, `pcscope04` |
| Demolition by current and fall by lake | `pcfall03`, `pcfall04` |
| Autumn fights in two different areas | `pcrut03`, `pcrut04` |
| The head of the beast in the lumen between the aspens and observation in the meadow | `pcscope06`, `pcscope07` |

To re-check the launch files, in the project folder run `python Tools/capture_audit.py --verify`.

### Check 26.12: Each parameter in the collected game

Tool `python Tools/exe_matrix.py` launches the collected game on the list of teams and puts the frames in `_scratch/exe/<имя>`, leaflet `_scratch/exe/<имя>.jpg`. The results of the review of the picture are in `Docs/tests/exe_matrix.json`, printer `--report`.

| Parameter | What's checked |
|---|---|
| `-Scene`: five | `event_*`, `walk_*`, `show_*`, `camp_*`, `lapse_*` |
| `-Species`: seven species `Rifle` | `show_*` |
| `-Place`: six-place | `walk_*`, `free_*` |
| `-Weather` и `-Season`: everything | `walk_lake_winter`, `walk_river_spring`, `walk_forest_fog`, `event_storm12`, `free_aspenslope` |
| `-Camera`: six | `event_*`, `free_*`, `follow_galli`, `act_*`, `hunt_pachy`, `bullet` |
| `-AutoPlay`: five | `walk_*`, `hunt_para`, `event_*`, `bullet`, `reload` |
| `-Event`: Six hunting events, five in the camp, six acts in the show | `event_*`, `camp_*`, `act_*` |
| `-Variant`, `-ColorVariant` 0-3 | `var_*` |
| `-Timelapse`, `-CameraPath` name-and-file | `lapse_*`, `free_*`, `path_file` |
| `-HUD` 0 и 1, `-Seconds`, `-Snap`, `-SnapEvery` | runaway |
| `-Record` | `rec_hunt`, `rec_lake`, `rec_cuts`: 2560×1440, 60 frames, no broken frames on the gluings, sound about -31 dB |

Weaknesses:

- `Hunt` without `-Event` It often passes without the beast in the frame. For a movie, take scenes from the beginning of the file.
- In the show (`Showcase`) And by the river, the animal can go into the willows as it goes, and the camera changes the point, but the bush itself still closes the beast.
- `lapse_day`: The first and last second with a white sky, it is better to cut them off.
- `RexChase` camera-wise `Follow` It shows the herd, and Tyrannosaurus is almost invisible.
- The first frame after the gluing in the series `-Snap` It's darker than the next one `-Record` It's not.
