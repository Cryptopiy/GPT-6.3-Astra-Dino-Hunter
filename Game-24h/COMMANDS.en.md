> Archived notes. Machine translation for reading. Check terms and commands against the [original](COMMANDS.md).

# Dino Hunter controls and capture commands

[Download and extract the game](../README.md#en). In the examples below, replace `Build/Windows/DinoHunter.exe` with the path to the extracted `DinoHunter.exe`.

## Controls

| Key | Action |
|---|---|
| WASD, mouse | Move and look |
| Shift | Sprint, hold breath when aiming |
| Alt | Jog |
| C / X | Crouch / go prone |
| Space | Step over an obstacle or climb |
| Right mouse | Aim, use the wheel to zoom |
| Left mouse | Fire, hold to watch the hit, release to cycle the bolt |
| R | Load one round |
| F | Inspect the rifle |
| E | Check tracks, blood or a downed animal. Rest at a campfire. |
| Q | Check wind direction |
| J | Field journal |
| F1 | Show keys |
| Esc | Menu and exit |

Use Settings to change quality, sharpness, window mode, volume, mouse, bullet camera and language.

## Automated capture

The game itself sets the stage, plays, writes the video and closes. The window does not open, you can use the computer.

```powershell
cd "Build\Windows"
.\DinoHunter.exe -Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0 -Seconds=30 -Record=Clips/trex_night
```

It'll work `Clips/trex_night.mp4` (2560×1440, 60 frames per second, sound, and `Clips/trex_night.events.json` Next to the game, a copy of the last event file is located there under the name `events.json`. Recording is slower than real time, no jerks in the file.

| Parameter | Meanings | If you don't |
|---|---|---|
| `-Scene` | `Hunt` hunting, `World` hunted, `Showcase` big-arm, `Camp` camp, `Timelapse` day or year | menu-play |
| `-Species` | `Triceratops`, `Parasaurolophus`, `TRex`, `Deinonychus`, `Pachycephalosaurus`, `Ankylosaurus`, `Gallimimus`, `Rifle` | meet up |
| `-Count` | How many animals are there, 0 = as it happens in the species | 0 |
| `-Distance` | yards to the beast at the beginning | naturally |
| `-Place` | `Lake`, `River`, `OldForest`, `AspenSlope`, `Meadow`, `Camp`, also `Stream` и `Ledges` | camp |
| `-Hour` | `22`, `7:30`, `7.5` | morning |
| `-Weather` | `Clear`, `Fog`, `Rain`, `Storm`, `Snow` | `Clear` |
| `-Season` | `Spring`, `Summer`, `Autumn`, `Winter` | `Summer` |
| `-Seed` | Number: Same scene when repeated, 0 = random | 0 |
| `-Camera` | `Player` hunter-eye, `Scope` sight, `Follow` beastly, `Orbit` round, `Bullet` bullet-in, `Free` fileway | `Player` |
| `-AutoPlay` | `Walk`, `Stalk`, `Hunt`, `Shoot`, `Reload` | no-one controls |
| `-HUD` | `0`, `1` | `1` |
| `-Seconds` | roller length; in `Timelapse` This is a day or a year away | 10 |
| `-Record` | Video path without extension | write down |

Additionally:

| Parameter | What's he doing |
|---|---|
| `-Shot=Shots/a` | picture `a.png` instead of video; c `-ShotEvery=0.5 -Seconds=5` series `a_000.png`, `a_001.png`… |
| `-Res=3840x2160 -FPS=30` | different size and frequency |
| `-Warmup=5` | How many seconds of the game passes before the first frame (3)) |
| `-CamPath=Paths/ridge.json` | path `-Camera=Free` |
| `-Lapse=Seasons` | в `Timelapse`: A year instead of a day, an hour stands still |
| `-ShowAction=call` | в `Showcase`: Just one action of the beast instead of the whole program |
| `-RifleDemo=Move` | в `Showcase -Species=Rifle`: rifle in motion |
| `-ShowWindow` | flash the window during recording |
| `-Lang=en` | english |

The game doesn't take the wrong value: it writes a list of faithful to the magazine and continues with the default value. Output code 0 means that the files are ready; if you make an error next to the video, it appears `имя.error.txt` cause.

## Prepared examples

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

## Hunts tested on this assembly

All in `-Scene=Hunt -Camera=Player -AutoPlay=Hunt -HUD=0`. Try it quicker with `-Res=640x360`: In a night hunt with a small and full frame size, everything happened in the same seconds.

| Team team | What's going on |
|---|---|
| `-Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Seconds=30` | night thunderstorm, silhouette in sight with 2 seconds, shots at 10, 13, 16, 20 and 27 seconds, with 13 shots at the hunter up to 8 m: `Clips/trex_night.mp4` |
| `-Species=Triceratops -Count=3 -Distance=60 -Place=River -Hour=17 -Season=Autumn -Seed=7 -Seconds=20` | Autumn river, herd visible all the time, shots at 10, 13 and 18 seconds, all hit |
| `-Species=Parasaurolophus -Count=4 -Distance=80 -Place=Lake -Hour=6.5 -Season=Summer -Seed=3 -Seconds=20` | dawn by the lake, herd in shallow water, shot at 8 seconds |
| `-Species=Gallimimus -Count=8 -Distance=90 -Place=Meadow -Hour=9 -Season=Spring -Seed=5 -Seconds=14 -FPS=30` | flock in sight, shot at 5 seconds, easy right through, pack breaks off |
| `-Species=Ankylosaurus -Count=1 -Distance=55 -Place=Stream -Hour=11 -Season=Winter -Weather=Snow -Seed=4 -Seconds=26 -FPS=30` | snowfall, shots at 12, 18 and 24 seconds, the beast turns its tail and raises the mace |
| `-Species=Deinonychus -Count=3 -Distance=35 -Place=AspenSlope -Hour=9 -Season=Autumn -Seed=5 -Seconds=16 -FPS=30` | Golden aspens, predator in 32 m, shot at 13 s |
| `-Species=Pachycephalosaurus -Count=2 -Distance=60 -Place=Ledges -Hour=16 -Season=Summer -Seed=6 -Seconds=18 -FPS=30` | Beast after young tree, shots on 12 and 14 seconds |
| `-Species=TRex -Count=1 -Distance=70 -Place=Meadow -Hour=18.5 -Season=Summer -Seed=11 -Seconds=12 -FPS=30` | Evening meadow, Tyrannosaurus in sight with 1 sec, hunter sneaks up |
| `-Species=Triceratops -Count=3 -Distance=50 -Place=River -Hour=7:30 -Weather=Fog -Season=Spring -Seed=7 -Seconds=6`, here `-Camera=Scope -AutoPlay=Shoot` | misty river, three Triceratops drinking, big in sight |

Lines with `-FPS=30` They're tested at 30 frames per second. At 60, hunting with the same seed can go differently: it's a different time step.

To get a different outcome, just change it `-Seed`: The place, the beast and the time remain, the behavior of the beasts and the hunter will be different, until the first frame, the hunter's beasts do not notice, and then they decide for themselves.

Ready casters in `Clips/`: `trex_night.mp4` (2560×1440), `bullet_camera.mp4` (1280×720, camera by bullet), `triceratops_charge_preview.mp4` (960×540, event 2 of `Docs/EVENTS.md`), `style/` (eight productions of 6 seconds).

## Staged scenes

Ten pictures from the folder `Style` It's set in the game itself: place, light, beasts, plants: `-Scene=Showcase -Set=имя`.

```powershell
.\DinoHunter.exe -Scene=Showcase -Set=style07 -HUD=0 -Seconds=6 -Record=Clips/style07
```

| `-Set=` | What's in the shot |
|---|---|
| `style01` | spring morning by the lake: parasaurolof with a baby in shallow water, a rifle in the hands |
| `style02` | Tyrannosaurus trail with water on a dirty forest trail |
| `style03` | Autumn sunset: Triceratops family crosses the river |
| `style04` | Winter twilight by the lake, the last light on the summits, a rifle in hand |
| `style05` | Night, the moon through the fog: Tyrannosaurus between two old trunks at the creek |
| `style06` | Deinonich on a mossy log by a stream in the rain |
| `style07` | Morning fog: Tyrannosaurus walks on a pebble spit |
| `style08` | rifle on an old jacket on a table by the lake |
| `style09` | glove-hand |
| `style10` | parasaurolophe in sight |

The hour, the weather, and the time of the year the scene takes from its settings, but `-Hour`, `-Weather` и `-Season` It's more important in the command line than in the video: `-Shot=Shots/style07` instead `-Record`. The settings of the scenes lie in `Content/Data/sets.json`. Ready rollers: `Clips/style/`.

## Six events of the hunt

Seed commands, in which the event happens by itself, and seconds lie in `Docs/EVENTS.md`: Tyrannosaurus comes to prey, Triceratops attack, flock of gallimes past hunter, Deinonychs follow, silhouette in night storm, Tyrannosaur drives herd.

## Event file

```json
{"clip": "...", "fps": 60, "frames": 1800, "seconds": 30, "seed": 7, "scene": "...",
 "events": [{"t": 7.42, "frame": 445, "type": "shot", "who": "...", "species": "...", "location": [x, y, z], "data": {}}]}
```

`t`: Seconds from the first frame:

| Event | What happened |
|---|---|
| `alarm` | The beast changed its state: calm, alert, anxious, running, attacking |
| `shot`, `hit`, `miss` | shot; hit (range, organs, whether the bullet came out, whether the armor stopped); miss |
| `attack`, `attack_hit`, `player_hurt`, `player_death`, `wake` | Beast attack, strike, injury and death of hunter, awakening in camp |
| `death` | slaughter |
| `trail`, `examine`, `trophy` | The hunter follows the trail, examines the trail or the beast, the trophy is recorded in the magazine |
| `rifle`, `stage` | Bullet and bullets; what is the auto player doing now |
| `lightning`, `thunder`, `timelapse`, `showcase` | lightning, thunder, the course of the day, the change of action in the show |
| `mind_flee`, `mind_charge`, `mind_warn`, `mind_shadow` others `mind_…` | Solution of the beast: run, throw, threaten, follow |

## The free-camera path

```json
{"height": "ground", "look_at": "subject", "handheld": 0.5, "loop": false, "space": "world",
 "keys": [{"t": 0, "pos": [0, 0, 170], "rot": [-3, 90, 0], "fov": 50},
          {"t": 6, "pos": [800, 200, 170], "fov": 40}]}
```

Centimeters and degrees, `rot` = tilt, turn, roll. `height: ground`: height is considered from the ground under the camera. `look_at: subject`: camera holds the beast in the frame. `space: subject`: The positions are counted from the beast, x = forward from it. The finished paths lie next to the game in the folder `Paths`: `ridge` (hillside), `shore` (water-beast), `trex_ridge`, `raptor`, `runner`, `club`, `dome`, `creek` and others; almost all of them are in `-Scene=Showcase` from the chosen beast.
