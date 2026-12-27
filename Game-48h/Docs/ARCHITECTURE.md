[Русский · машинный перевод](ARCHITECTURE.ru.md)

<!-- archive -->

# Dino Hunter: architecture and working rules

> **25.12: changed.** One working copy, branch main; the `_wt` copies, `Tools/wt.py` and the shared-build queue described below are history. `python Tools/build.py` compiles main and publishes the binaries to `_run/b<N>`, `Tools/ue.py` starts the newest of them.

Read `TASK.md` (the assignment, in Russian) and `Style/README.md` first. This file says how the work is divided and how parts talk to each other.

## 1. What wins

1. **The picture.** The viewer must say "wow". Every visible thing has an Astra reference and must look like it: side by side, same angle, same light. "Good for generated content" is not the bar; the reference is.
2. **A living hunt.** No triggers, no scripted walks, no popping.
3. It runs at about 60 fps on an RTX 5070 at 2560x1440 in play. Recording may be slower than real time.

The working circle for each thing: reference -> model and material -> game frame from the same angle and light -> **look at both pictures yourself** -> fix -> repeat until it is close. Never report something as good without having looked at a rendered picture of it. Be your own harshest critic: list what differs from the reference (silhouette, proportion, density, colour, roughness, light, scale, repetition) and fix the largest difference first.

## 2. Folders

| Path | What | Who writes |
|---|---|---|
| `DinoHunter/Source/<Module>` | C++ | one owner per module or file, in a private working copy `_wt/<name>` |
| `DinoHunter/Shaders/*.ush, *.usf` | HLSL, exists once in the main folder, edited there | one owner per file; `DinoCommon.ush` only by the lead |
| `DinoHunter/Content` | assets made by the importer (not in git), shared live | one folder per owner: `/Game/World`, `/Game/Foliage`, `/Game/Dinos/<Species>`, `/Game/Rifle`, `/Game/Camp`, `/Game/FX`, `/Game/Audio`, `/Game/UI`, `/Game/Materials` (lead), `/Game/Maps`, `/Game/Dev/<name>` for tests |
| `DinoHunter/Content/WorldData`, `Content/DinoData` | loose data files read at run time (staged as they are) | terrain, scatter / creatures |
| `Assets/<area>/*.py, *.json` | generators and import manifests (in git) | owner of the area |
| `Assets/build/<area>/` | generated meshes, textures, sounds (not in git) | owner |
| `References/<area>/` | Astra pictures | everybody, through `Tools/astra_q.py` |
| `Pairs/<name>_ref.png` + `<name>_game.png` | best comparisons, they go into the video | everybody |
| `Docs/engine/*.md` | verified engine recipes. **Read the one for your topic before coding** | scouts |
| `Docs/status/<name>.md` | what is done, how to use it, what is wrong, what is next | each worker, updated at the end |
| `_scratch/<name>/` | temporary files | each worker |

Budget: the whole game folder must stay below 45 GB, so keep generated files lean and delete your own obsolete ones.

## 3. Rules of the shared machine (hard)

- Work only inside the game folder. Reading the engine folder is fine, changing it is forbidden. Never look into neighbouring folders. No downloads, no installs, no accounts. Reading documentation pages is allowed.
- Another Unreal project and the owner of the computer work here at the same time. Stop only processes you started, by pid: `python Tools/stop_own.py <text of my command line>`. Never kill by name.
- Unreal is started only through `Tools/ue.py`: every run books its expected memory peak at the common desk of both games (`Tools/shared_mem.py`, `--mem <GB>` overrides the guess) and starts when it fits; one picture-making game at a time (12 GB card), one import with rendering, two jobs without a graphics card. Builds only through `Tools/build.py` (one compiler at a time on the machine: batch your edits, read your code twice before building).
- Blender: `blender.exe -b --python x.py -- args`, in the background, never through the Blender MCP server. Do not use mouse, screen or keyboard of the owner.
- Astra: only through `python Tools/astra_q.py` (3 parallel calls for all of us). Prompts are detailed, see `Style/PROMPTS.md` and `References/jobs/blocks.py` (common blocks SCENE, WORLD, SHEET, TEX: import and reuse them). Attach the closest existing pictures with `--ref`. Look at every picture; wrong anatomy or style -> redo.
- Commands should be quick. Anything longer than about two minutes goes to the background (`run_in_background`) while you do something useful. Never hide a compiler's exit code behind `| tail`.
- GPU memory is 12 GB for everybody: torch jobs should stay below 3 GB and be short.
- **Memory.** Use the whole computer but never run it dry (it went down on 25.12 at 16:15). A job above 1 GB (Blender, torch, big numpy) starts through `python Tools/guard.py <peak GB> -- python x.py ...`; `Tools/ue.py` and `Tools/build.py` book by themselves. In an emergency `Tools/warden.py` stops the one job named by the desk (exit code 75 or -996, `_scratch/warden.log`): simply run it again. Work in tiles, float32, half resolution for tests, free arrays; stop helper servers by pid when a part is done.

- Git: in your copy only `add`, `commit`, `merge main` (or `Tools/wt.py sync`). Never `git clean`, `reset --hard`, `stash` or `checkout` of whole folders, and no git writes in the main folder: Content, Shaders and Assets are shared by everybody and mostly not in git, a wrong command destroys the work of all.

## 4. Tools

```
python Tools/build.py --project _wt/<me>/DinoHunter           # compile my copy (prints errors only)
python Tools/wt.py new <me> | sync <me>                       # private copy; sync merges main into it
python Tools/ue.py --project _wt/<me>/DinoHunter cmdlet DinoImport -Manifest=Assets/<area>/import.json [-Only=a,b] [-Force]
      add --gpu before "cmdlet" when materials are in the manifest: then shaders are really compiled and errors are reported
python Tools/ue.py --project _wt/<me>/DinoHunter --res 1672x941 game /Game/Maps/Reserve -Shots=_scratch/<me>/shots.json
python Tools/sheet.py out.jpg a.png b.png ... ; python Tools/sheet.py --pair ref.png game.png out.jpg     # then Read the picture
```
Workers without C++ use the shared copy: `--project _wt/tools/DinoHunter`.

**One shared build for everybody (since 24.12 01:30).** You still edit only your `_wt/<me>` and call `Tools/build.py` as before, but the copies are no longer compiled one by one. The first in the queue merges the newest sources of all who wait over main and over the last good state of the others, compiles only what changed and publishes the result as `_run/b<N>`; `Tools/ue.py --project _wt/<anything>/DinoHunter` always starts the newest published build (its logs are in `_run/b<N>/DinoHunter/Saved/Logs`). So you run together with the finished work of all others, and only the owner of broken code gets its errors. Consequences: a change in Source or Config takes effect only after `build.py`; keep your files compiling, because others wait in the same queue; a change of a shared header recompiles much, so make it rarely; if a file was changed by two workers the lines are merged, read the notes in the output. Do not start UnrealBuildTool in any other way.

`-Shots=` format (see `Source/DinoHunter/Private/DinoShots.cpp`): `{"out": "_scratch/me/x", "studio": false, "spawn": [...], "defaults": {...}, "shots": [{"name", "view": "Style01" | "pos": [cm], "rot": [pitch, yaw, roll] | "look": [cm], "eye": 160 (height above ground), "fov": horizontal degrees, "hour", "weather", "season", "seed", "warm": frames, "exec": ["r.X 1"], "spawn": [{"mesh" | "class", "pos", "rot", "scale", "ground": true, "props": {...}, "material"}], "repeat": n, "every": frames}]}`. `"studio": true` gives the neutral grey light of the Astra sheets on `/Engine/Maps/Entry`. One start of the game costs 20-60 s, each further picture 1-3 s: put many pictures into one file.

`DinoImport` manifest (`Source/DinoHunterEd/Private/DinoImportCommandlet.cpp`): `{"assets": [...]}` with entries

- `{"type":"texture","src":"Assets/build/a.png","path":"/Game/Foliage/T_A","kind":"color|colora|hero|normal|masks|masksbc7|gray|data|data16|hdr|ui","wrap":"clamp","max":2048}`. Normal maps are DirectX style (green down). PNG 8/16 bit, EXR.
- `{"type":"mesh","src":"x.dmesh","path":"/Game/..","materials":{"slot":"/Game/..","*":".."},"nanite":{"ShapePreservation":"Voxelize",...},"collision":"none|complex|box"}`; `x.dmesh` comes from `Tools/dmesh.py`. Without `"nanite"` it is an ordinary mesh.
- `{"type":"skeletal",...}` skinned meshes and physics assets, `{"type":"tree",...}` Nanite assemblies with wind: see `Docs/ASSETS.md` once their authors have written it.
- `{"type":"material","path","model":"MSM_TwoSidedFoliage","props":{"TwoSided":true},"usage":["Nanite","InstancedStaticMeshes"],"nodes":{...},"pins":{"BaseColor":"node.Output"}}`. Nodes: `{"texture":"Param","default":"/Game/.."}`, `{"scalar":"Param","default":0.5,"cpd":3}`, `{"vector":...}`, `{"mpc":"EnvGround"}`, `{"class":"TextureCoordinate","props":{"CoordinateIndex":0},"in":{...}}` (any MaterialExpression), `{"custom":"return F(...);","include":["/DinoHunter/X.ush"],"out":"float3","in":{"UV":"uv0"},"outs":{"OutNormal":"float3"}}`. Big logic belongs into your `.ush`.
- `{"type":"instance","path","parent","scalars":{},"vectors":{},"textures":{}}`, `{"type":"sound","src","path","loop"}`, `{"type":"object","class":"SubsurfaceProfile","path","props"}` (any asset class).

Unchanged entries are skipped by hash. Assets loaded by C++ through a path must live in a folder listed in `Config/DefaultGame.ini` as always cooked.

## 5. World frame

- Unreal centimetres. **+X points at the twin peaks, +Y to the right** when looking at them, +Z up. The landscape is 4065 x 4065 samples at 1 m, centred on the origin (-2032..+2032 m). Lake level is Z = 0.
- Layout, metres (X toward the peaks, Y right): peaks at about X = +4300..4700, the left one (Y about -380) higher than the right one (Y about +450), about 1000 m above the lake, beyond the landscape in the far mesh. Lake: X +500..+1500, Y -700..+700, with small coves and spits on the near shore. The river leaves the lake at about (+480, +260) and winds through the valley to X = -2032, broad, shallow and braided with gravel bars. Old closed forest: left side, Y < -200, X -1400..+400, with muddy trails and two or three small streams. Aspen slopes: right side, Y > +500, X -1500..+300, rising to the right to about +180 m. Meadows: around (-300, +150) and (-1100, -150). Camp: near lake shore about (+440, -90).
- Viewpoints live in `Content/WorldData/world.json` (`views`): `Style01` (bank of the cove, looks at the peaks), `Style02` (trail in the old forest), `Style03` (low bluff above the river, about (-1350, -60), yaw about +20), `Style05`, `Style06`, plus one per place: `Lake`, `River`, `OldForest`, `AspenSlope`, `Meadow`, `Camp`. They must reproduce the composition of the reference pictures.
- The sun of this fictional valley rises left of the peaks, passes above them and sets to the right of them (`DinoEnv.cpp`), so mornings and evenings at the lake are back-lit as in Style 01 and 03.
- `FDinoWorldMap` (DinoCore) is the only source for height, water, surface, canopy, undergrowth, trails, habitat and trunks. It is read-only and thread-safe. No physics traces for feet, sight, wind or steering.

## 6. State everybody reads

- `UDinoEnvSubsystem` (time, weather, season, wind, wetness, snow, leaves) writes `MPC_Dino` every frame: `EnvGround` (Wetness, Puddles, SnowCover, Ice), `EnvLeaf` (LeafAmount, LeafAge 0 fresh..1 summer..2 gold..3 brown, GrassDry, FernAge 0 green..1 rust..>1 collapsed), `EnvMisc` (Bloom, FallenLeaves, Rain, SnowFall), `EnvWind` (X, Y in m/s, Speed, Gust), `EnvWindPhase` (flow, previous flow, sway, previous sway), `EnvSun` (direction, DayLight), `EnvSky` (CloudCover, CloudDark, Flash, Fog), `TrackWin` / `RippleWin` (origin X, Y, size cm, spare), `Hunter` (position, stance), `SpareA..F`. Never delete or recreate the collection; ask the lead for new names.
- Every material of the outdoors must answer to wetness, snow and season. Use `DH_SnowMask` and `DH_Wet` so that all surfaces agree.
- `UDinoEventSubsystem`: noises for animals (`EmitNoise`), what animals may know about the hunter (`Hunter`), time-coded log (`Log`) for `events.json`.
- `UDinoWorldFx`: prints, trampling, ripples, splashes, dust, impacts, blood. `UDinoAudioSubsystem`: every sound by name.

## 7. Modules

| Module | Contents | Contract header |
|---|---|---|
| DinoCore | types, launch parameters, world map, environment, events, bullet contract | all public headers |
| DinoWorld | `ADinoSky`, `ADinoWater`, `ADinoScatter`, `ADinoFar`, `UDinoWorldFx`, `UDinoReserveSubsystem` (spawns the parts, readiness) | same names |
| DinoCreature | `ADinoAnimal`, body solver (`DinoMotion.h`), mind, herds, `UDinoPopulationSubsystem` | `DinoMotion.h`, `DinoAnimal.h`, `DinoPopulation.h` |
| DinoWeapon | `UDinoRifleComponent`, `UDinoBallisticsSubsystem`, hands, scope | `DinoRifle.h`, `DinoBallistics.h` |
| DinoAudio | `UDinoAudioSubsystem`, ambience | `DinoAudio.h` |
| DinoHunter | player, input, cameras, scenes, autoplayer, camp, journal, interface, recorder, `-Shots` | - |
| DinoHunterEd | importer and map builder commandlets | - |

Contract headers may be extended by their owner (add, do not rename or remove). Keep `BeginPlay` fast and spread heavy work; report readiness through `UDinoReserveSubsystem::PartStarted / PartReady`. Everything visible must work with a fixed time step (recording) and must be deterministic for a given `-Seed`: use `FRandomStream`, never `FMath::Rand` or real time.

## 8. Skeletons of the animals

One naming scheme, so that one body solver drives all species: `root` (on the ground under the pelvis), `pelvis`, `spine_01..n` (forward), `neck_01..n`, `head`, `jaw`, `eye_l/r`, `lid_up_l/r`, `lid_lo_l/r`, `throat`, `belly`, `tail_01..n`; hind legs `thigh_l`, `shin_l`, `meta_l`, `foot_l`, `toe_l` (and `_r`); fore legs or arms `scapula_l`, `humerus_l`, `forearm_l`, `hand_l`, `finger_l`. The animal faces +X, stands with its soles on Z = 0. Bone frames: **X along the bone toward its child, Z as close as possible to up/forward, Y completing the frame**, the same convention for left and right. Fewer than 200 bones. Masks go into UV sets or textures (no vertex colours and no morph targets on Nanite skinned meshes).

## 9. Style of code and text

C++ like the existing files: tabs, short functions, comments only where the reason is not obvious, English. No placeholder features that pretend to work: if something is missing, log it once and write it into your status note. Everything on screen for the player is in Russian (the author's audience) unless the lead says otherwise.
