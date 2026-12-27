[Русский · машинный перевод](CAPTURE.ru.md)

<!-- archive -->

# Clips, pictures and command line scenes

Code: `Source/DinoHunter/Capture/`, shader `Shaders/Capture.usf`, runner `Tools/game.py`, test `Scripts/ue/captest_map.py`, `Scripts/capture/check_clip.py`.

## Commands
```
python Tools/game.py [--sb name | --packaged] -- [/Game/Map] <args>     # waits for the `ue` slot, prints errors, files, time
python Tools/game.py --sb me -- /Game/World/Reserve -Shot=Work/me/x.png -Res=1600x900 -Warmup=2
python Tools/game.py --sb me -- /Game/World/Reserve -Record=Clips/x -Seconds=10 -Camera=Free -CamPath=Work/me/path.json
DinoHunter.exe -Scene=Hunt -Species=TRex -Hour=22 -Weather=Storm -Seconds=30 -Record=Clips/trex_night
```
| Parameter | Meaning (default) |
|---|---|
| `-Scene -Species -Count -Distance -Place -Hour -Weather -Season -Seed -Camera -AutoPlay -HUD` | TASK.md section 5. `-Hour=22`, `5.5`, `5:30`. `-Count=0` natural number. `-Seed=0` random (the used one is written to events.json) |
| `-Record=path` | `path.mp4` + `path.events.json` + a copy `events.json` in the same folder. No window opens |
| `-Seconds=` | length of the clip (10) or of a picture series (5) |
| `-Warmup=` | game seconds before the first recorded frame (3) |
| `-Res=2560x1440 -FPS=60` | size (width a multiple of 4), rate |
| `-Shot=path` | one finished `path.png`; with `-ShotEvery=0.5` a series `path_000.png`, `path_001.png` ... |
| `-CamPath=file.json` | path for `-Camera=Free` |
| `-ShowWindow` | show the window while recording |
| `-FFmpeg=path` | another ffmpeg.exe |

Names and values are not case-sensitive. A wrong value: an error in the log with the list of valid ones, the default stays, the game goes on.
Relative paths: next to `DinoHunter.exe` in a build, the project folder with `-game`; `Tools/game.py` makes them relative to the main game folder.
Exit codes: 0 all files written, 1 recording failed, 2 folder or file not writable, 3 no ffmpeg. On failure `path.error.txt` says why.

## For game code
- `Capture/DinoSceneParams.h`: `FDinoSceneParams::Get()`, valid before the first world. `P.Has(TEXT("Hour"))` = given on the command line. `Scene == None` = a normal game. Enums `EDino...` live there.
- `Capture/DinoEvents.h`: `FDinoEvents::Add(TEXT("shot"), Actor or name, Location, ExtraJson)`. Species is filled for `ADinosaur`, for an actor with a species name in `Tags`, or when the name is a species.
- `Capture/DinoCapture.h`: `IsCapturing()`, `Frame()`, `Hold("spawn")` / `Release("spawn")` when a scene needs several frames to get ready (time almost stands still, warm-up starts after the last Release), `Finish(2.f)` ends the clip early.
- `Capture/DinoCameraDirector.h`: `UDinoCameraDirector::Get(this)`: `SetSubject`, `SetMode`, `SetModeFor(Bullet, 3)`, `SetHook(EDinoCamera::Scope, lambda)`, `Handheld`, `FStop`.
- During a clip use only game time. `FPlatformTime`, `FDateTime`, real-time timers make the clip jerky or different every time.

## events.json
`clip, fps, frames, seconds, width, height, seed, scene, sound_peak, repeated_frames, recorded_frames_per_second, events[], before_start[]`.
Event: `t` seconds from the first recorded frame, `frame`, `type`, `who`, `species`, `location` [cm], `data` (ExtraJson). `before_start` = warm-up, negative times.

## Camera path file
```json
{"height": "ground", "look_at": "subject", "handheld": 0.5, "fstop": 0, "loop": false, "space": "world",
 "keys": [{"t": 0, "pos": [0, 0, 170], "rot": [-3, 90, 0], "fov": 50}, {"t": 6, "pos": [800, 200, 170], "fov": 40}]}
```
Centimetres and degrees, `rot` = pitch, yaw, roll. `height: ground`: z is above the ground under the camera. `look_at: subject`: follows the animal, `rot` is ignored; or give every key `"look": [x, y, z]`.
`space: subject`: positions relative to the animal at the start (x = its front). Key time 0 = the first recorded frame. The path eases in and out.

## How it works
- Seen by the engine before it creates a window or a sound device (`FDelayedAutoRegisterHelper`), the parameters add `-RenderOffscreen -ForceRes -DeterministicAudio -AudioCallbackBufferFrameSize=48000/FPS`; `-Seconds` and `-FPS` are removed from the engine's command line, because the engine would quit by its own `-Seconds`.
- Time: `UDinoCaptureTimeStep` (custom time step, works in Shipping, `-UseFixedTimeStep` does not) gives every tick exactly 1/FPS s.
- Start: waits until the world plays, nothing loads or compiles, no `Hold`; then textures are streamed, then warm-up, then frame 0.
- Picture: back buffer (HUD included) -> compute shader to NV12 (BT.709 limited, left-sited chroma, ordered dither from the 10 bit buffer) -> 8 read-back buffers -> thread -> pipe -> ffmpeg `h264_nvenc` 70 Mbit/s at 1440p60, High, keyframe every 0.5 s; x264 if there is no NVENC.
- Sound: non-realtime mixer, exactly 800 samples per tick, tapped at the main submix, 48 kHz stereo, joined as AAC 320k at the end. New sounds are opened while time stands still, so they start on the frame that played them.
- ffmpeg is searched in `-FFmpeg=`, `DinoHunter/Tools/ffmpeg.exe` of the build, the project's `Tools/`, PATH, WinGet.

## Staged scenes (sets)
`-Scene=Showcase -Set=style07` plays one entry of `Content/Data/sets.json` (`-SetFile=<path>` = another file); console, also in the middle of the game: `dino.Set name`. Code: `ADinoGameMode::PlaySet`, `DressSet`, `ADinoShowcase::BeginSet`.
| Key of a set | Meaning |
|---|---|
| `season hour weather`, `weather_mix: ["Clear","Rain",0.33]` | light; the mix gives sun and rain, or thin mist, together (valid names: Clear Fog Rain Storm Snow) |
| `surface: {wetness, puddles}` | wet ground and leaves at the start |
| `clear: [[x, y, r m, "type"], ...]` | takes trees, logs, rocks whose type name contains the text (none = all) out of the circle, with collision, until the level is loaded again |
| `forest: "Data/hero/x.dfor"` | brings own trees, logs, plants, stones (second ADinoForest, solid for the animals of the set) |
| `cover: [[x, y, r, amount, "kind|kind"], ...]` | small plants: 0 none .. 1 usual, 1.x at least .x of the highest density |
| `tracks: [{species, pos, yaw, length cm, depth cm, water 0..1, wear, left}]`, `mud: [[x, y, strength 0..1, half size m]]` | prints and trodden mud, the decals of Fx/DinoTracks with fixed values. Mud also paints plants and logs it touches: keep strength under .5 and the size small |
| `fires: [{pos, z m, strength, radius cm, light cd, smoke}]` | a real camp fire, outside the frame as a warm light (190 cd at 4 m for the night) |
| `animals[].scars` 0..1 | overrides the individual; an animal is put on top of a log 0.3 s after the start |

`Scripts/hero/setkit.py`: `View` (place = metres ahead, metres right), `Objects` (writes the .dfor), `merge` (writes only the given sets), `tour` (many variants in one start). `Scripts/hero/preview.py`: draws a set as points from its camera in 2 s, without the engine: compose there first.
`Scripts/hero/b_sets.py write` makes style02, 05, 06, 07 again (needed after a new planting or terrain: heights are baked into the .dfor files). A walking animal has moved about 1.2 m/s x warm-up before the first frame: its start place is that far back.

`cmd` of a set: console lines, last step of the staging. `dino.Stage Name Value ...` = the air and the grade of this set, works in Shipping, replaces the previous list. Names: fields of FNatureLook (Fog Haze Mist Cover Rain Wind ExposureBias Contrast Saturation ...), `SnowCover IceCover Frost Wetness`, `SunTurn` (degrees), `Warm` (kelvin added to the white balance, + warmer), `Tint` (green/magenta), `LumenTrace LumenView` (cm). Every set gives `SnowCover 0 IceCover 0 Frost 0`, otherwise the winter of the set before stays.
After a jump of the hour the exposure settles in 3 s (NatureDirector, Hurry); a set needs `-Warmup=3` or more.
Fast tour of set variants without touching sets.json or a cook: `python Scripts/hero/tour.py <out> <function of Work/hero/f/variants.py>` starts the packaged game (`SB=hra` in the environment: the sandbox, for shader changes) with `-SetFile` and absolute `forest` paths; 17 pictures in 94 s.
`python Scripts/hero/clips.py <out> [names] [--shots] [--sb hra]`: 6 s of every scene (or one 2560x1440 picture each) in one start, about 2.5 minutes for eight; hunter scenes must come before camera scenes. The walkers of style03 and style07 cross the frame during the 6 s after 3 s of warm-up. Sets are written by `Scripts/hero/a_sets.py merge` (01 03 04 10) and `b_sets.py write` (02 05 06 07): change them there, not in sets.json.
