[Русский · машинный перевод](PROJECT.ru.md)

<!-- archive -->

# Dino Hunter: rules for every agent (read this first)

Goal: a first person dinosaur hunting game in Unreal Engine 5.8, photoreal nature, living animals. It will be shown in a YouTube
video, so THE PICTURE IS THE MOST IMPORTANT THING, then living, unscripted animals. Full task: `TASK.md` (read the parts that touch
your job). Style and light: `Style/01..10.png` with `Style/README.md`, `Style/PROMPTS.md`. Open the pictures, they are the target.

Root folder (quote it, it has spaces): `.`. In Git Bash: `.`.

## Hard rules
1. Work only inside the root folder. Never look into neighbouring folders of W:, never change engine files. No downloads, no pip install.
   Reading documentation on the web is fine. Engine source and engine/plugin content (`C:/Program Files/Epic Games/UE_5.8`) may be read and used.
   No ready-made dinosaurs, weapons or third party packs.
2. The PC is shared with its owner and another Unreal project. Kill only processes you started, only by pid. Never kill UnrealEditor, blender,
   python, codex by name. Never touch the mouse, keyboard, screen. Never open a visible window: everything runs headless.
3. Every visible thing starts from a picture made by GPT 6.3 Astra: `python Tools/ref.py --out References/<area>/<name>.png --ref Style/08.png --prompt "..."`
   (or `--jobs file.json` for many). It queues itself, 60-90 s per picture, 3 at a time for the whole project. LOOK at every picture you get (Read tool),
   redo wrong ones. Prompts: detailed, English, in the manner of `Style/PROMPTS.md` (view, light, materials, what must not be there). Then the loop:
   reference -> model/material -> picture from the game at the same angle and light -> compare side by side -> fix. Keep going until it is close.
   Best pairs go to `Pairs/<name>_ref.png` and `Pairs/<name>_game.png`.
   Astra is also a tool: it makes tileable albedo textures, pixel-aligned conversions of an attached picture (normal map, height map, delit albedo, mask on black),
   higher resolution versions of a crop, cut-out leaves and fronds on a plain background. Verified: alignment of such conversions is very good.
4. Blender only like this: `python Tools/slot.py blender -- "blender.exe" --factory-startup -b --python script.py -- args` (use `gpu` instead of `blender` for Cycles on the GPU).
   Python 3.12 (`python`) has numpy, scipy, PIL, cv2, torch+CUDA, trimesh, fast_simplification, soundfile, matplotlib. Blender's python has numpy, openvdb, OpenImageIO, bmesh, no scipy.
   Torch jobs on CUDA: `python Tools/slot.py gpu -- python x.py`, stay under 3 GB of VRAM. The card has 12 GB for everybody: check `nvidia-smi`.
5. Disk: the whole folder must stay under 45 GB. Temporary files go to `Work/<your area>/`, delete big ones when done. Nothing on C:.
6. Commands that take over ~2 minutes: run them in the background and wait for them, split work so single commands are short. Do not poll in a loop with sleep over 60 s.
7. In Git Bash set `MSYS_NO_PATHCONV=1` for anything that takes `/Game/...` paths. Never hide a build's exit code behind a pipe.
8. Do not commit, do not ask questions, decide yourself. Report honestly: what works, what does not, what you did not check. Look at real pictures before you say something looks good.

9. MEMORY RULE of TASK.md: all processes of our whole project together hold at most 20 GB, anything that needs more than 1 GB (editor, build, Blender, heavy Python) starts only while Windows can
   still commit 8 GB. `python Tools/mem.py --list` shows it; Tools/slot.py enforces it, so start every such job through a slot. Close forgotten background processes of your own by pid.
   This PC is overloaded (8 cores for two projects): never start several heavy processes at once, keep numpy/torch jobs under ~3 GB and 4 threads
   (`OMP_NUM_THREADS=4`), run heavy CPU work as `python Tools/slot.py cpu -- python x.py` (3 at a time for the project), close editors you do not need. Starting any process costs 1-2 s: put loops
   inside one Python script instead of a shell loop with many commands.

## Folders
- `Source/DinoHunter/<Area>/` runtime C++; `Source/DinoHunterEditor/<Area>/` editor C++ (importers, builders). `Shaders/` = `/Dino/...` include path for Custom nodes and global shaders.
- `Scripts/ue/` Python that runs inside the editor; `Scripts/<area>/` offline Python and Blender scripts. Everything must be reproducible from scripts.
- `Source_Assets/<area>/` generated meshes (.dmesh), textures (.png), sounds (.wav) that the editor imports. `Content/<Area>/` = `/Game/<Area>/` the imported assets.
- `References/<area>/` Astra pictures. `Pairs/` comparison pairs. `Docs/` knowledge. `Work/` scratch.

## Unreal without a window
- `python Tools/sb.py create <name>` makes your own sandbox project (own Source and Binaries, shared Content/Shaders/Scripts). Write C++ in the sandbox, `Tools/sb.py push <name> --own DinoHunter/<Area>,DinoHunterEditor/<Area>` when it
  compiles and works, `Tools/sb.py pull <name> --own ...` to get other people's code. Edit only your own Area folders. If you need a change elsewhere, say so in your report.
- `bash Tools/build.sh --sb <name>` compiles through a shared farm: one compile for everybody who waits (Tools/farm.py; your own folders are listed in Work/farm/own.json or the table in farm.py). Write a good amount of code before each build, read your code once more first: builds are the scarcest thing here. `python Tools/ued.py --sb <name> run script.py --args '{...}'` runs Python in a headless editor that stays open (starts in ~35 s; see the docstring of `Scripts/ue/ued_server.py`: `main()` may be a generator, `yield` = next frame, `yield 2.5` = seconds, `yield "shaders"` = wait for compilation).
- Pictures from the editor: `import shot` then `yield from shot.take("Work/<area>/x.png", loc, look_at=..., fov=..., size=(1600,900))`: real renderer, ~5 s each.
- Save assets only under your own `/Game/<Area>/`. Editors of different sandboxes share Content on disk: never save an asset you do not own. Stop your editor (`ued.py --sb <name> stop`) when you will not need it for a while: at most 4 may be open.
- UE flags used everywhere: `-DDC=InstalledNoZenLocalFallback -LocalDataCachePath=<root>/DDC`. Never start zenserver related stuff.

## Conventions
- Units in Unreal: cm, Z up. World axes: **+X = north, +Y = east**, yaw 0 looks north, yaw 90 east, so a compass azimuth equals the yaw. Sun rises at yaw 90, noon at yaw 180 (south), sets at yaw 270.
- Models in files: metres, Z up, **facing +X**, origin on the ground under the centre of the hips (animals), at the grip/receiver (rifle), at the base centre (plants, rocks). Left side = +Y in right handed file space; the importer flips Y for Unreal.
- Mesh exchange is our own `.dmesh` (see `Tools/dmesh.py`): positions, normals, uvs, colours, triangles, material slots, optional skeleton and weights. Import with `unreal.DinoEditorLibrary`.
- Textures: PNG. `_C` colour sRGB, `_N` normal (OpenGL green up in files, the importer flips to DirectX), `_ORM` occlusion/roughness/metal-or-height linear, `_H` height, `_M` masks.
- Global look parameters live in one Material Parameter Collection `/Game/Core/MPC_Nature` (names in `Docs/NATURE_PARAMS.md`), shared HLSL in `Shaders/Nature.ush`. Every outdoor material must use them, so season, snow, wetness and wind work everywhere.
