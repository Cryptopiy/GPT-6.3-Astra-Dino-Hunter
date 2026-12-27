# Building Dino Hunter on Windows

[Русский](BUILD.ru.md) · [Home](README.md#en) · [AI workflow](WORKFLOW.en.md)

Use `Play-24h.exe` or `Play-48h.exe` to play. This guide covers working with the source projects.

## 1. Restore your project

Extract the [source ZIP](https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/archive/refs/heads/main.zip) to a short local path such as `C:\Dino`, outside cloud sync. Run **Get-Projects.exe** and select an edition. Allow additional space for Unreal Engine, caches, intermediate files and your own build.

| Edition | Project download | Extracted data | Content only | Project file |
|---|---:|---:|---:|---|
| 24h | 14.06 GB | 15.98 GB | 5.03 GB | [Game-24h/DinoHunter.uproject](Game-24h/DinoHunter.uproject) |
| 48h | 17.30 GB | 21.27 GB | 7.08 GB | [Game-48h/DinoHunter/DinoHunter.uproject](Game-48h/DinoHunter/DinoHunter.uproject) |

“Content only” is the editor data download. Restore the source textures, meshes, visual comparisons and clips before editing assets. Run the following in PowerShell at the repository root.

```powershell
.\Get-Projects.exe --en --24 --content-only
.\Get-Projects.exe --en --48
.\Get-Projects.exe --en --48 --verify
```

See [installation help](Launcher/README.md#en) for file groups, offline setup and verification.

## 2. Install the tools

- Unreal Engine **5.8** for Windows with C++ support and the built-in plugins listed in your `.uproject`. Use your own engine installation under [Epic's terms](THIRD_PARTY.md).
- Visual Studio with Game development with C++, MSVC x64 and a Windows SDK. The original development environment used Visual Studio 2026.
- To modify procedural assets, use Python 3.12 and the packages imported by the relevant generator. Tasks use different combinations of NumPy, SciPy, Pillow, OpenCV, psutil, Matplotlib, SoundFile, fontTools and PyTorch. Run scripts using `bpy` in Blender 5.2. Video capture uses FFmpeg. Existing assets can be opened without regenerating them.

## 3. Open the map

Set `UE_ROOT` if you installed Unreal elsewhere. It must point at the folder containing `Engine`. Start with `Check` to locate the engine and map without compiling.

```powershell
$env:UE_ROOT = 'C:\Program Files\Epic Games\UE_5.8'
.\Build-Game.ps1 24h Check
.\Build-Game.ps1 24h Open
```

Substitute `48h` for the second game. `Open` builds `DinoHunterEditor` and opens `/Game/World/L_Reserve` for 24h or `/Game/Maps/Reserve` for 48h. Opening the first project directly from Explorer may show an empty entry map. Select the reserve in the Content Browser. Wait for shader compilation to finish and press Play.

## 4. Make a separate build

```powershell
.\Build-Game.ps1 48h Editor
.\Build-Game.ps1 48h Game
.\Build-Game.ps1 48h Package
```

`Editor` and `Game` build the corresponding C++ targets in Development mode. `Package` runs BuildCookRun in a new directory under the selected game's `LocalPackages`. Start `Windows\DinoHunter.exe` there. Pass `-Lang=en` for English in 24h or `-English` in 48h. For Russian, pass `-Lang=ru` in 24h or omit the flag in 48h.

The original packaging scripts for [24h](Game-24h/Tools/package.py) and [48h](Game-48h/Tools/package.py) are in `Tools`. They manage their own caches and can replace `Build/Windows`. Use a separate working copy. Check paths for Blender, the SDK, MSVC and UE, compiler versions and free-space assumptions before using older tools. Capture parameters and temporary paths in archival notes describe the original working environment.

## 5. Scope

- The distribution includes game source and editor modules, shaders, configuration, maps, game data, intermediate models and textures, procedural generators, sounds, briefs and visual comparisons.
- Install the development engine, editor and MetaHuman template separately. If you have the template and need the hand pipeline, run `python Assets/hands/read_dna.py` in `Game-48h`. This generates `Assets/build/hands/body.npz` locally. The packaged game works without this step.
- Personal sessions, account data, machine settings, saved games, temporary builds, logs and video editing sources stay private. `REPORT.md` and `TASK.md` are historical excerpts. Some references to temporary tests and working folders describe the original environment.
