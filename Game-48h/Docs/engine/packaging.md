[Русский · машинный перевод](packaging.ru.md)

<!-- archive -->

# Build, cook, package, headless run (UE 5.8.2 installed, VS 2026)

Source-read only: nothing below was executed. `[U]` = unverified (not provable from shipped source).
Paths are relative to `C:/Program Files/Epic Games/UE_5.8/Engine`. Abbreviations: `UBT` = Source/Programs/UnrealBuildTool, `UAT` = Source/Programs/AutomationTool, `RT` = Source/Runtime, `DEV` = Source/Developer, `ED` = Source/Editor/UnrealEd.

## 0. Decisions

| Topic | Do | Fallback |
|---|---|---|
| Configuration to ship | **Development** (sec. 7) | Shipping, only as an extra |
| DDC | Filesystem cache in `<game>/DDC`, **Zen off** (sec. 3) | Zen on own `DesiredPort` |
| Cook store | `bUseZenStore=False` (loose files), `bUseIoStore=True` | Zen store on own port |
| Pipeline | Build.bat x2, own cook command, then UAT with `-skipcook` | One BuildCookRun |
| Output | Stage to `Saved/StagedBuilds`, check, then rename into `Build/Windows` | `-archive -archivedirectory=<game>/Build` |
| Screenshots | `FScreenshotRequest` from C++ | `-ExecCmds="Shot ..."` |

**Three traps that will bite this project first**
1. `-Seconds=30` is an ENGINE argument. In non-Shipping builds the engine quits after N seconds of tick time (sec. 7.2). Our own TASK.md parameter has the same name.
2. Zen defaults to one shared server on port 8558. Starting ours with another data folder **shuts down the server of the other Unreal project** (sec. 3).
3. UBT's Unreal Build Accelerator stores up to 40 GB in `C:/ProgramData/Epic/UnrealBuildAccelerator` by default (sec. 4).

## 1. Project files

`DinoHunter.uproject`
```json
{
  "FileVersion": 3,
  "EngineAssociation": "5.8",
  "Modules": [
    { "Name": "DinoHunterCore",   "Type": "Runtime", "LoadingPhase": "PostConfigInit" },
    { "Name": "DinoHunter",       "Type": "Runtime", "LoadingPhase": "Default" },
    { "Name": "DinoHunterEditor", "Type": "Editor",  "LoadingPhase": "Default" }
  ],
  "Plugins": [
    { "Name": "PythonScriptPlugin", "Enabled": true, "TargetAllowList": ["Editor"] },
    { "Name": "EditorScriptingUtilities", "Enabled": true, "TargetAllowList": ["Editor"] }
  ]
}
```
- `PythonScriptPlugin` has `EnabledByDefault: false` (Plugins/Experimental/PythonScriptPlugin/PythonScriptPlugin.uplugin:13).
- `"DisableEnginePluginsByDefault": true` is a valid key (RT/Projects/Private/ProjectDescriptor.cpp:129). It shrinks the package and startup, but every needed plugin must then be listed. Try it only after the game works.

`Source/DinoHunter.Target.cs` and `Source/DinoHunterEditor.Target.cs` (same constants as Templates/TP_FirstPerson)
```csharp
using UnrealBuildTool;
public class DinoHunterTarget : TargetRules
{
	public DinoHunterTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.AddRange(new string[] { "DinoHunterCore", "DinoHunter" });
	}
}
// second file:
public class DinoHunterEditorTarget : TargetRules
{
	public DinoHunterEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.AddRange(new string[] { "DinoHunterCore", "DinoHunter", "DinoHunterEditor" });
	}
}
```
- `V7 = Latest` (UBT/Configuration/Rules/TargetRules.cs:170,177). Include orders: 5_6 deprecated, 5_7, 5_8 = Latest (:188-257).
- V7 makes missing return, dangling reference and **unreachable code** errors; V6 makes undefined `#if` identifiers errors (:158-169). Drop to V6 if that costs time.
- **An installed engine cannot build a "unique build environment"** (UBT/Configuration/Rules/RulesAssembly.cs:712). So these must keep their defaults: `bUseLoggingInShipping`, `bUseConsoleInShipping`, `bUseChecksInShipping` (all `[RequiresUniqueBuildEnvironment]`, TargetRules.cs:1610-1634). Do not touch `GlobalDefinitions` either; `ProjectDefinitions`/module `PublicDefinitions` are the route [U].

`Source/DinoHunter/DinoHunter.Build.cs`
```csharp
using UnrealBuildTool;
public class DinoHunter : ModuleRules
{
	public DinoHunter(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "Slate", "SlateCore", "UMG",
			"RHI", "RenderCore", "DinoHunterCore" });
	}
}
```
- `DinoHunterCore.Build.cs`: `Core, CoreUObject, Engine, Projects, RenderCore, RHI` (+ `Renderer` for view extensions). `DinoHunterEditor.Build.cs`: add `UnrealEd, AssetTools, AssetRegistry, DinoHunter`. Never list an editor module in a runtime module.
- `IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, DinoHunter, "DinoHunter")` exactly once; the others use `IMPLEMENT_MODULE(FDinoHunterCoreModule, DinoHunterCore)`.
- Keep `UCLASS`es out of `DinoHunterCore`: it loads before the engine is initialised. Use it for global shaders and the command line fix only.

`DinoHunterCore.cpp`
```cpp
#include "Modules/ModuleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "ShaderCore.h"

class FDinoHunterCoreModule : public IModuleInterface
{
	virtual void StartupModule() override
	{
		// -Seconds= belongs to the engine (auto quit). Rename ours before FEngineLoop::InitTime reads it.
		if (!IsRunningCommandlet())
		{
			FString Cmd(FCommandLine::Get());
			if (Cmd.ReplaceInline(TEXT("-Seconds="), TEXT("-ClipSeconds="), ESearchCase::IgnoreCase) > 0)
			{
				FCommandLine::Set(*Cmd);
			}
		}
		const FString ShaderDir = FPaths::Combine(FPaths::ProjectDir(), TEXT("Shaders"));
		if (FPaths::DirectoryExists(ShaderDir))
		{
			AddShaderSourceDirectoryMapping(TEXT("/DinoHunter"), ShaderDir);
		}
	}
};
IMPLEMENT_MODULE(FDinoHunterCoreModule, DinoHunterCore)
```
Checks: PostConfigInit modules load at LaunchEngineLoop.cpp:6809 (AppInit), `InitTime()` runs later at :4821 and reads `SECONDS=` at :4709. `AddShaderSourceDirectoryMapping` returns early in cooked games (RT/RenderCore/Private/ShaderCore.cpp:4222); the virtual path starts with `/` and has no trailing slash (:4228).

## 2. Toolchain

- VS 2026 is a first-class compiler: `WindowsCompiler.VisualStudio2026`, and `VisualStudio` is an alias of it (UBT/Platform/Windows/UEBuildWindows.cs:154,159).
- Preferred MSVC 14.50.35717+ (VS 2026) or 14.44.35207+; **banned: 14.50.0-14.50.35722**, 14.44.0-14.44.35210, 14.40-14.43, 14.39 (Config/Windows/Windows_SDK.json). Windows SDK: main 22621, allowed 19041-10.9.99999; 26100 is in range.
- If UBT picks a bad toolset, pin it in both targets: `WindowsPlatform.CompilerVersion = "14.44.35211";` (UEBuildWindows.cs:392; must be installed).

## 3. DDC and Zen

Defaults in this version:
- An installed engine uses graph `Installed=(ProjectPak, InstalledProjectPak, EnginePak, EnterprisePak, ZenLocal, Local=InstalledLocal, ZenShared, Shared, Cloud)` (Config/BaseEngine.ini:2770-2772, `[DerivedDataCacheGraphs]`; name chosen in DEV/DerivedDataCache/Private/DerivedDataBackends.cpp:531). **Zen is on by default as DDC.**
- `bUseZenStore=True` in Config/BaseGame.ini:95: **Zen is also the default cook store.**
- `[Zen.AutoLaunch] DataPath` = `%LOCALAPPDATA%/UnrealEngine/Common/Zen/Data` (BaseEngine.ini:2723, ZenServerInterface.cpp:162).
- Zen data path priority (DEV/Zen/Private/ZenServerInterface.cpp:1016-1100): `-ZenDataPath=` > env `UE-ZenSubprocessDataPath` > registry `Epic Games/Zen/DataPath` > env `UE-ZenDataPath` > `<LocalDataCachePath>/Zen` (only if that path is outside the engine root) > ini.
- Filesystem cache path priority, last wins (FileSystemCacheStore.cpp:3018-3058): ini `Path` < env `UE-LocalDataCachePath` < registry `Epic Games/GlobalDataCachePath` < `-LocalDataCachePath=` < editor user setting `LocalDerivedDataCache`.

**Why Zen must be off here.** `AutoLaunch` looks up the server on `DesiredPort` (default 8558, ZenServerInterface.h:58,78). If it runs with another data directory, the code logs "Found existing instance running on port ... with different data directory, will attempt shutdown" and stops it (ZenServerInterface.cpp:4203-4240). With `-LocalDataCachePath=<game>/DDC` our data directory differs, so we would kill the other project's cache server in the middle of its work, and it would kill ours.

Turn Zen off for every process of the project (editor, cook, UnrealPak), `Config/DefaultEngine.ini`:
```ini
[DerivedDataCacheGraphs]
Installed=(ProjectPak, InstalledProjectPak, EnginePak=InstalledEnginePak, Local=InstalledLocal)

[DerivedDataCacheStores]
InstalledLocal=(Base=Local, Path="%GAMEDIR%DDC")
```
`Config/DefaultGame.ini`: `bUseZenStore=False` (sec. 6). `-ddc=InstalledNoZenLocalFallback` is the engine's own equivalent graph (BaseEngine.ini, [DerivedDataCacheGraphs]) for single commands. Still pass `-LocalDataCachePath="<game>/DDC"` to editor commands: it beats env and registry.

Check after the first run: the log must contain a `LogDerivedDataCache` line with `<game>/DDC`, and no `LogZenServiceInstance: ... launching`. The path must stay under 119 characters (FileSystemCacheStore.cpp:77). Files unused for 34 days are removed (`UnusedFileAge`); there is **no size cap**, so watch the 45 GB budget. Deleting `DDC/` is always safe, it only costs time.

Fallback, if Zen is wanted (real incremental cook): keep the default graph, add
```ini
[Zen.AutoLaunch]
DataPath=%GAMEDIR%DDC/Zen
DesiredPort=8559
```
`DesiredPort` is read at ZenServerInterface.cpp:1547. Risk: the run-context file in `%LOCALAPPDATA%/UnrealEngine/Common/Zen/Install` is shared by all projects, so the other project's next launch may restart its own server (:4160-4190), and UAT staging assumes one context. Not recommended.

## 4. Compile

Create `<game>/Saved/UnrealBuildTool/BuildConfiguration.xml` (project scope file, UBT/Configuration/Xml/XmlConfig.cs:125) **before the first build**:
```xml
<?xml version="1.0" encoding="utf-8" ?>
<Configuration xmlns="https://www.unrealengine.com/BuildConfiguration">
  <BuildConfiguration>
    <MaxParallelActions>8</MaxParallelActions>
  </BuildConfiguration>
  <UnrealBuildAccelerator>
    <RootDir>_scratch/uba</RootDir>
    <StoreCapacityGb>5</StoreCapacityGb>
    <bDisableRemote>true</bDisableRemote>
  </UnrealBuildAccelerator>
</Configuration>
```
- UBA is always the executor, `-NoUBA` only disables detouring (ExecutorFactory.cs:41-58). Store default 40 GB (UnrealBuildAcceleratorConfig.cs:143), root default `%ProgramData%/Epic/UnrealBuildAccelerator` (UBAExecutor.cs:257-283). Env alternative: `UBA_ROOT`.
- `MaxParallelActions` default 0 = one per physical core (BuildConfiguration.cs:119, System/Utils.cs:1017). CLI: `-MaxParallelActions=8`. The machine has 16 logical cores.
- Namespace verified: Configuration/Xml/XmlConfigFile.cs:24. A wrong root element or namespace is an error in the log.

```bat
"C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat" DinoHunterEditor Win64 Development -Project="DinoHunter.uproject" -WaitMutex -NoHotReloadFromIDE
"C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat" DinoHunter       Win64 Development -Project="...\DinoHunter.uproject" -WaitMutex
"C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat" DinoHunter       Win64 Shipping    -Project="...\DinoHunter.uproject" -WaitMutex
```
- The UBT mutex is per engine install (UnrealBuildTool.cs:446), so it is shared with the other project. Without `-WaitMutex` a parallel build fails with exit code 10 `ConflictingInstance`.
- Exit codes: 0 ok, 6 compile error, 8 rules error, 10 conflict, 999 from Build.bat itself (Shared/EpicGames.Core/UnrealEngineTypes.cs:27-77).
- The editor target cannot link while an editor of this project runs.
- Binaries: `Binaries/Win64/DinoHunter.exe` (Development), `DinoHunter-Win64-Shipping.exe`.

## 5. Cook, stage: exact commands

Environment for all steps. Names contain hyphens, so bash `export` cannot set them: use Python `subprocess` or cmd `set`.

| Variable | Value | Why |
|---|---|---|
| `UE-LocalDataCachePath` | `<game>/DDC` | cache for child processes |
| `UBA_ROOT` | `<game>/_scratch/uba` | keeps UBA off C |
| `uebp_LogFolder` | `<game>/Saved/UATLogs` | default is `%APPDATA%/Unreal Engine/AutomationTool/Logs/...` (WindowsHostPlatform.cs:69). UAT **clears** this folder, so give it its own |
| `uebp_EngineSavedFolder` | `<game>/Saved/UATSaved` | otherwise commandlet logs are written inside the engine folder (CommandEnvironment.cs:94, CommandletUtils.cs:319) |
| `TMP`, `TEMP` | `<game>/_scratch/tmp` (must exist) | UBT and UAT temp files off C |

```python
# Tools/package.py  (sketch: untested)
import os, subprocess, shutil, sys, pathlib
G = pathlib.Path(__file__).resolve().parents[1]
E = pathlib.Path(r"C:\Program Files\Epic Games\UE_5.8\Engine")
P = str(G / "DinoHunter.uproject"); CFG = "Development"
env = dict(os.environ)
env.update({"UE-LocalDataCachePath": str(G/"DDC"), "UBA_ROOT": str(G/"_scratch/uba"),
            "uebp_LogFolder": str(G/"Saved/UATLogs"), "uebp_EngineSavedFolder": str(G/"Saved/UATSaved"),
            "TMP": str(G/"_scratch/tmp"), "TEMP": str(G/"_scratch/tmp")})
for d in ("DDC", "_scratch/uba", "_scratch/tmp", "Saved/UATSaved"): (G/d).mkdir(parents=True, exist_ok=True)
LOW = subprocess.BELOW_NORMAL_PRIORITY_CLASS     # inherited by children
def run(*a):
    r = subprocess.run([str(x) for x in a], env=env, creationflags=LOW).returncode
    if r: sys.exit(f"FAILED {r}: {a[0]}")
bat = E/"Build/BatchFiles"
run(bat/"Build.bat", "DinoHunterEditor", "Win64", "Development", f"-Project={P}", "-WaitMutex")
run(bat/"Build.bat", "DinoHunter", "Win64", CFG, f"-Project={P}", "-WaitMutex")
run(E/"Binaries/Win64/UnrealEditor-Cmd.exe", P, "-run=Cook", "-TargetPlatform=Windows", "-skipeditorcontent",
    "-SkipZenStore", "-unversioned", "-unattended", "-nop4", "-stdout", "-corelimit=10",
    f"-LocalDataCachePath={G/'DDC'}", f"-abslog={G/'Saved/Logs/Cook.log'}")
run(bat/"RunUAT.bat", "-WaitForUATMutex", "BuildCookRun", f"-project={P}", "-noP4", "-unattended", "-utf8output",
    "-platform=Win64", f"-clientconfig={CFG}", "-skipbuild", "-cook", "-skipcook",
    "-stage", "-pak", "-nodebuginfo")
src, dst, old = G/"Saved/StagedBuilds/Windows", G/"Build/Windows", G/"Build/_old"
assert (src/"DinoHunter.exe").exists()
shutil.rmtree(old, ignore_errors=True)
if dst.exists(): dst.rename(old)                 # fails if the game is running: good
dst.parent.mkdir(exist_ok=True); src.rename(dst); shutil.rmtree(old, ignore_errors=True)
```
One-command fallback:
```bat
RunUAT.bat -WaitForUATMutex BuildCookRun -project="...\DinoHunter.uproject" -noP4 -unattended -utf8output -platform=Win64 -clientconfig=Development -build -cook -stage -pak -nodebuginfo -archive -archivedirectory="...\Game-48h\Build" -SkipCookingEditorContent -AdditionalCookerOptions="-corelimit=10"
```
For Shipping use `-clientconfig=Shipping`. Cooked content can be reused between the two configurations: cook once, stage twice.

Facts behind this:
- Folder is `Windows`, not `Win64`: stage and archive append `FinalCookPlatform` (DeploymentContext.cs:500-520). Archive skips the suffix if any path component starts with "Windows" or "Win64".
- `<archive>/Windows/DinoHunter.exe` is the small bootstrap `BootstrapPackagedGame-Win64-Shipping.exe` renamed to `<TargetName>.exe` (WinPlatform.Automation.cs:187, 263-300). The real one is `Windows/DinoHunter/Binaries/Win64/DinoHunter.exe`. With two configurations in one stage the bootstrap names change, so stage one at a time. **For scripts start the inner exe**: its PID and exit code are the game's own. Whether the bootstrap forwards arguments, cwd and exit code is [U] (its source is not shipped); test once, because the TASK command line uses it.
- `-pak` is required: Win64 is `DontCare` (Platform.cs:738, CopyBuildToStagingDirectory.Automation.cs:6272).
- `-archive` copies the stage and does not delete stale files, and it doubles disk use. Hence the rename.
- `-cmdline=` is ignored on Win64: `ShouldStageCommandLine` returns false (WinPlatform.Automation.cs:437).
- UAT is one instance per machine unless `-WaitForUATMutex` (Program.cs:465). Exit codes: 25 cook, 27 build, 28 package, 30 stage file missing, 102 stage folder locked, 103 editor exe missing (Shared/EpicGames.Build/Automation/ExitCode.cs).
- Icon: `Build/Windows/Application.ico` (WinPlatform.Automation.cs:281). `Build/` is also our output folder; both fit, but never delete the whole `Build/`.
- Save data of a Development build lies in `Build/Windows/DinoHunter/Saved` and is lost by the rename. Keep recordings outside.

**Incremental cook.** Without the Zen store, `-iterate` falls back to legacy iterative (CookOnTheFlyServer.cpp:10402-10408). It misses C++ serialization changes; with `-unversioned` that means runtime crashes, and the cooker warns so (:10590). For fast inner loops: add `-iterate` and **remove** `-unversioned`. After changing `Serialize`/`UPROPERTY` layouts, and for every final build, do a full cook. The DDC makes a full cook cheap after the first. True incremental (`-CookIncremental`) needs the Zen store.

**CPU limits.** 
- `-corelimit=N` caps the logical and physical cores the editor process sees (GenericPlatformMisc.cpp:1929-1945), and so its shader worker count.
- In a commandlet shader workers = visible cores minus `NumUnusedShaderCompilingThreads` (3). The 50 % rule applies only outside commandlets (ShaderCompiler.cpp:1236-1257). On 16 threads that is 13 workers by default; `-corelimit=10` gives 7.
```ini
[DevOptions.Shaders]
NumUnusedShaderCompilingThreads=8
NumUnusedShaderCompilingThreadsDuringGame=10
WorkerProcessPriority=-1
```
Use the ini or `-corelimit`, not both (10 - 8 = 2 workers).
- Leave `CookProcessCount=1` (BaseEditor.ini): multiprocess cook multiplies RAM.

## 6. Packaging settings: `Config/DefaultGame.ini`
```ini
[/Script/EngineSettings.GeneralProjectSettings]
ProjectName=Dino Hunter

[/Script/UnrealEd.ProjectPackagingSettings]
bUseIoStore=True
bUseZenStore=False
UsePakFile=True
bCompressed=True
IncludePrerequisites=False
IncludeCrashReporter=False
bSkipEditorContent=True
bShareMaterialShaderCode=True
bCookAll=False
+MapsToCook=(FilePath="/Game/Maps/Reserve")
+DirectoriesToAlwaysCook=(Path="/Game/Dinos")
+DirectoriesToAlwaysCook=(Path="/Game/Rifle")
+DirectoriesToNeverCook=(Path="/Game/Dev")
+DirectoriesToAlwaysStageAsNonUFS=(Path="Data")
```
- Properties: DEV/DeveloperToolSettings/Classes/Settings/ProjectPackagingSettings.h:403-599.
- If neither command line, `[AlwaysCookMaps]` nor `MapsToCook` names a map, `[AllMaps]` is used (CookOnTheFlyServer.cpp:8628-8690). `GameDefaultMap`, `GlobalDefaultGameMode` and `GameInstanceClass` from **DefaultEngine.ini** are cooked too (:9000-9036).
- **Assets that C++ loads by string path (`LoadObject`, `FSoftObjectPath` built at runtime) are invisible to the cooker.** Everything here is code-driven, so this is the most likely "works in editor, missing in package" bug. Put every such folder into `DirectoriesToAlwaysCook`, and make a missing asset log an Error.
- `DirectoriesToAlwaysStageAsNonUFS` is relative to `Content` and copies loose files (camera paths, json).
- UAT ignores `IncludePrerequisites` and `IncludeDebugFiles` from the ini when run by command line. Redistributables are staged only with `-prereqs`, `.pdb` files are left out only with `-nodebuginfo` (ProjectParams.cs:945,964; CopyBuildToStagingDirectory.Automation.cs:3043).
- Smaller package: SM6 only (sec. 9), no unused plugins, never `-cookall`, no `StarterContent`.

## 7. Command line in packaged builds

### 7.1 Shipping versus Development
- **Our own `-Scene=...` parameters are NOT stripped in Shipping**: the allow-list is off by default, `UE_COMMAND_LINE_USES_ALLOW_LIST 0` (RT/Core/Public/Misc/CommandLine.h:15-20), and UBT does not define it.

| Feature | Development | Shipping | Source |
|---|---|---|---|
| Own args through `FParse` | yes | yes | above |
| `-ExecCmds=`, `-exec=` | yes | **no** | UnrealEngine.cpp:2543-2552 |
| `-ini:Engine:[...]` | yes | **no** | ConfigCacheIni.h:57 |
| `-benchmark`, `-fps=`, `-seconds=` | yes | **no** | LaunchEngineLoop.cpp:2449, 4708-4732 |
| `-UseFixedTimeStep`, `-Deterministic` | yes | yes (`bWithFixedTimeStepSupport` defaults to true) | :2455-2462 |
| `-dumpmovie`, `-RenderOffScreen`, `-ResX/-ResY/-ForceRes` | yes | yes | :4303; GameEngine.cpp:326,414 |
| Log file, console | yes | **no** (cannot be enabled on an installed engine) | sec. 1 |
| `Saved` folder | inside the package | `%LOCALAPPDATA%/DinoHunter` | App.cpp:212, Paths.cpp:460 |

**Recommendation: deliver Development.** Filming needs logs, `-ExecCmds`, cvars and a crash call stack; and Shipping writes to drive C. Hide debug output ourselves: `GEngine->bEnableOnScreenDebugMessages=false`, or `-ExecCmds="DisableAllScreenMessages"`.
Shipping stays possible if our recorder calls `FApp::SetUseFixedTimeStep(true)` and `FApp::SetFixedDeltaTime(1.0/60.0)` itself.

### 7.2 Parsing rules
- `FParse::Value(FCommandLine::Get(), TEXT("Scene="), S)` handles quotes; `Strifind(...,true)` requires a word start, so `Count=` does not match inside `AccountCount=` (RT/Core/Private/Misc/Parse.cpp:242). Default `bShouldStopOnSeparator=true` cuts at `,` and `)`: pass `false` for paths.
- Paths with spaces: the engine rebuilds the command line from argv and puts the quotes after `=` (LaunchWindows.cpp:147-182), so Python `subprocess` lists work unchanged. An argument that has quotes *inside* a quoted value (`-ExecCmds="Shot filename=\"...\""`) is damaged by this: use paths without spaces there.
- `FParse::Param` is for flags without a value. `-HUD=0` needs `Value`.
- I searched Launch, Core, Engine, Renderer, RHI, D3D12RHI, MoviePlayer, AudioMixer, MovieSceneCapture for all TASK.md names: the only collision is **`-Seconds=`**. Engine behaviour: exit when `TotalTickTime > N`, or, with `-benchmark`, when `GFrameCounter > N / FixedDeltaTime` (LaunchEngineLoop.cpp:5692). It counts loading too, so clips would be cut short. The rename in sec. 1 fixes this and works in the editor `-game` run as well. Read `ClipSeconds=` in our code (and `Seconds=` as a fallback).
- Resolve a relative `-Record=` against `FPaths::LaunchDir()`, not against `ProjectDir()`, and log the absolute path. LaunchDir through the bootstrap is [U].

## 8. Commandlets

```cpp
// DinoHunterEditor/Public/DinoImportCommandlet.h
#pragma once
#include "Commandlets/Commandlet.h"
#include "DinoImportCommandlet.generated.h"
UCLASS()
class UDinoImportCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	UDinoImportCommandlet() { IsClient = false; IsServer = false; IsEditor = true; LogToConsole = true; }
	virtual int32 Main(const FString& Params) override;
};
```
```bat
UnrealEditor-Cmd.exe "<proj>" -run=DinoImport -unattended -nop4 -nosplash -stdout -nullrhi -corelimit=10 -LocalDataCachePath="<game>/DDC" -abslog="<game>/Saved/Logs/Import.log"
UnrealEditor-Cmd.exe "<proj>" -run=pythonscript -script="<abs path>/import.py" (same options)
```
- Exit code: the `Main` result, but **any logged Error turns 0 into 1** unless `UseCommandletResultAsExitCode = true` (LaunchEngineLoop.cpp:4220). Set that flag if harmless engine errors get in the way, and count our own failures. Python: -1 on error, i.e. 4294967295/255 in the shell (PythonScriptCommandlet.cpp:38-68).
- Rendering: `FApp::CanEverRender()` is false in a commandlet unless `-AllowCommandletRendering`, and always false with `-nullrhi` (App.h:406). `CanEverRenderOrProduceRenderData()` stays true (App.h:419).

| Work | Flags |
|---|---|
| Import meshes/textures/sounds, Nanite build, distance fields, material compile, cook | `-nullrhi` or nothing [U per asset type] |
| Render targets, landscape edit-layer merge, thumbnails, captures, grass maps, HLOD | `-AllowCommandletRendering`, no `-nullrhi` (UAT does this for HLOD, CommandletUtils.cs:146) |

- A GPU commandlet takes VRAM on a shared 12 GB card: check `nvidia-smi` first.
- Before exit wait for async builds: `FAssetCompilingManager::Get().FinishAllCompilation();` (header `AssetCompilingManager.h`), then save.
- `-unattended`: no message dialogs (MessageDialog.cpp:41), no Windows fault boxes (LaunchWindows.cpp:210), crash reporter without UI (WindowsPlatformCrashContext.cpp:977). **Use it on every automatic start, packaged game included.** It also changes DPI awareness (WindowsPlatformApplicationMisc.cpp:300), so do not use it for a visible window.
- Logs: default `Saved/Logs/DinoHunter.log`; `-abslog=` sets a full path and must end in `.log` or `.txt`, otherwise it is ignored (GenericPlatformOutputDevices.cpp:84-101). A second instance gets `_2.log` (OutputDeviceFile.cpp:496). UAT: `Log.txt` in `uebp_LogFolder`. Crashes: `Saved/Crashes`.
- Do not pipe a build into `tail`: it hides the exit code.

## 9. `Config/DefaultEngine.ini`: single source of renderer keys

The first block mirrors what the engine writes for a new project (Source/Editor/GameProjectGeneration/Private/GameProjectUtils.cpp:98-215). A hand-written project gets none of it for free.
```ini
[/Script/EngineSettings.GameMapsSettings]
EditorStartupMap=/Game/Maps/Reserve.Reserve
GameDefaultMap=/Game/Maps/Reserve.Reserve
GameInstanceClass=/Script/DinoHunter.DinoGameInstance
GlobalDefaultGameMode=/Script/DinoHunter.DinoGameMode

[/Script/Engine.Engine]
GameUserSettingsClassName=/Script/DinoHunter.DinoGameUserSettings
NearClipPlane=5.0

[/Script/WindowsTargetPlatform.WindowsTargetSettings]
DefaultGraphicsRHI=DefaultGraphicsRHI_DX12
-D3D12TargetedShaderFormats=PCD3D_SM5
+D3D12TargetedShaderFormats=PCD3D_SM6
-D3D11TargetedShaderFormats=PCD3D_SM5

[/Script/Engine.RendererSettings]
r.DynamicGlobalIlluminationMethod=1
r.ReflectionMethod=1
r.Shadow.Virtual.Enable=1
r.Nanite.ProjectEnabled=True
r.GenerateMeshDistanceFields=True
r.AllowStaticLighting=False
r.AntiAliasingMethod=4
r.VirtualTextures=True
r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange=True
r.DefaultFeature.LocalExposure.HighlightContrastScale=0.8
r.DefaultFeature.LocalExposure.ShadowContrastScale=0.8
r.SkinCache.CompileShaders=1
r.RayTracing=True
r.RayTracing.RayTracingProxies.ProjectEnabled=True
r.Lumen.HardwareRayTracing=1
r.PathTracing=False
r.Substrate=True
r.Substrate.ProjectGBufferFormat=0
r.Velocity.EnableVertexDeformation=1

[Audio]
UnfocusedVolumeMultiplier=1.0
```

| Key | C++/ini default | Note |
|---|---|---|
| `DynamicGlobalIlluminationMethod`, `ReflectionMethod` | set explicitly | 1 = Lumen |
| `r.Shadow.Virtual.Enable` | **0** | VirtualShadowMapArray.cpp:161 |
| `r.GenerateMeshDistanceFields` | **0** | DistanceFieldAtlas.cpp:55; needed for software Lumen |
| `ExtendDefaultLuminanceRange` | **0** | SceneView.cpp:202; must be 1 for physical sun values (EV100) |
| `r.Substrate` | **0** | RenderUtils.cpp:2069; new projects get True |
| `r.Substrate.ProjectGBufferFormat` | 1 (adaptive) | :2085; 0 = blendable, one closure, fastest, used by new projects |
| `r.RayTracing` | 0 | needs skin cache; adds shaders, VRAM and BLAS cost |
| `r.Lumen.HardwareRayTracing` | 1 | LumenHardwareRayTracingCommon.cpp:17; no effect without `r.RayTracing` |
| `...HardwareRayTracing.LightingMode` | 0 (surface cache) | 1 hit lighting, 2 reflections only; for offline recording |
| `r.SkinCache.CompileShaders` | 0 | GPUSkinCache.cpp:93 |
| `r.PathTracing` | 1 | False removes permutations |
| `r.VirtualTextures` | 1 | Texture.cpp:67 |
| `r.Velocity.EnableVertexDeformation` | 2 (auto) | PrimitiveSceneProxy.cpp:64; 1 gives wind motion vectors, costs GPU |
| `r.AntiAliasingMethod` | 4 (TSR) | SceneView.cpp:237 |
| `r.Nanite.Foliage` | 0, experimental | NaniteResources.cpp:119; decision belongs to the foliage note |
| `UnfocusedVolumeMultiplier` | **0.0** | BaseEngine.ini:1771; unfocused or offscreen game records silence |

- **Decide `r.Substrate`, `r.RayTracing`, `r.SkinCache.CompileShaders`, static lighting and shader formats before producing content.** They are read-only at runtime and changing them recompiles all shaders. Lead's choice: if hardware ray tracing with dense foliage does not fit 12 GB, set `r.RayTracing=False` and drop the proxies; Lumen then uses distance fields.
- Runtime cvars go to `[SystemSettings]`. `[ConsoleVariables]` is also used by the engine (BaseWindowsEngine.ini:69), but keep one place.
- `Scalability.ini` groups may override cvars at runtime; to force one for a recording use `-ExecCmds` or `-dpcvars=` (Development).

## 10. PSO precaching
On by default: `r.PSOPrecaching=1`, `r.PSOPrecache.Components=1`, `r.PSOPrecache.ProxyCreationStrategy=1` (object hidden until its PSO is ready; 0 always create, 2 fallback material; PSOPrecache.cpp:34), `r.PSOPrecache.GlobalShaders=1` and `KeepInMemoryForActiveMaterials=1` on Windows (BaseWindowsEngine.ini:26,71).
Consequence: right after loading, trees or animals may be **invisible for some frames**. Wait before play or recording:
```cpp
#include "PipelineStateCache.h"      // module RHI
#include "ShaderPipelineCache.h"     // module RenderCore
const bool bReady = PipelineStateCache::NumActivePrecacheRequests() == 0
                 && FShaderPipelineCache::NumPrecompilesRemaining() == 0;
```
Hold the loading screen until `bReady` for about 30 consecutive frames, with a timeout of 60 s or so. `PipelineStateCache::PrecachePSOsBoostToHighestPriority(true)` speeds this up behind the loading screen (PipelineStateCache.h:289). Spawn one of each species, weather and season variant early so their PSOs are requested. A recorded PSO file cache (`r.ShaderPipelineCache.*`) is not needed. The first start after a driver update or new build is slow once: warm it up before filming.

## 11. Settings menu
Subclass `UGameUserSettings` (`UCLASS(config=GameUserSettings, configdonotcheckdefaults)`), register via `GameUserSettingsClassName` (BaseEngine.ini:141). Ready functions (GameUserSettings.h): `SetScreenResolution`, `SetFullscreenMode(EWindowMode::WindowedFullscreen)`, `SetVSyncEnabled`, `SetFrameRateLimit`, `SetOverallScalabilityLevel(0-4)`, the per-group `Set*Quality`, `SetResolutionScaleValueEx`, `ApplySettings(bool bCheckForCommandLineOverrides)`, `SaveSettings`.
- Add own `UPROPERTY(config)` fields: volume, mouse sensitivity, bullet camera.
- Call `ApplySettings(true)` so `-ResX/-ResY` survive. In recording mode do not call `SaveSettings`, or a clip resolution becomes the player's.
- Set first-run defaults in `SetToDefaults()`. The benchmark (`RunHardwareBenchmark`) takes time and is not needed for one known GPU.

## 12. Running the packaged game headless
```bat
"Build\Windows\DinoHunter\Binaries\Win64\DinoHunter.exe" -Scene=World -Place=Lake -RenderOffScreen -unattended -ResX=2560 -ResY=1440 -ForceRes -windowed -UserDir="_scratch/run1" -abslog="_scratch/run1/game.log"
```
- `-RenderOffScreen` uses the null platform application and no swap chain: no window, no real input (WindowsPlatformApplicationMisc.cpp:173, WindowsD3D12Viewport.cpp:34). Autoplay must inject input itself.
- Without `-ForceRes` the size is clamped to the desktop (GameEngine.cpp:413-417).
- `-UserDir=` moves all of `Saved`, one folder per instance (Paths.cpp:453,1940). Without it parallel instances share `GameUserSettings.ini` and saves.
- **Several instances:** nothing in the engine forbids it (`IsFirstInstance` only guards the shader work folder). VRAM is the limit: one full-quality 1440p instance at a time on 12 GB. Use low resolution (`-ResX=960 -ResY=540`) for the behaviour tests with 10 seeds.
- Faster than real time in Development: `-benchmark -fps=60` gives a fixed step and no frame limiter. It also disables the inner exception handler (LaunchWindows.cpp:247), so crash stacks may be worse. In our own mode prefer `-UseFixedTimeStep` plus `FApp::SetFixedDeltaTime`.

### Screenshots
```cpp
#include "UnrealClient.h"
FScreenshotRequest::RequestScreenshot(AbsPathPng, /*bInShowUI*/ bWantHud, /*bAddFilenameSuffix*/ false);
```
- Signature and `OnScreenshotCaptured()`, `OnScreenshotRequestProcessed()`: UnrealClient.h:207-271. A name without a slash goes to `GameScreenshotSaveDirectory`; an absolute path is used as is (UnrealClient.cpp:303).
- Works in Shipping. The file is written after the frame: tick at least 2 more frames, or wait for `OnScreenshotRequestProcessed`, before `FPlatformMisc::RequestExitWithStatus(false, 0)`.
- Let the image settle first: PSOs ready, then about 60-120 frames for Lumen, TSR, VSM and streaming (experience value [U]).
- Console: `Shot filename="C:/x/a.png" -nosuffix`, `-showui` (GameViewportClient.cpp:4284). `-ExecCmds` run at start, far too early for a loaded world, so drive screenshots from game code (`-Shot=<file> -ShotDelay=<s>`).
- `HighResShot 3840x2160 filename=...` works, but it renders 4 fresh frames inside one tick, turns motion blur off and forces LOD 0 (UnrealClient.cpp:1639-1700). It does not show what the player sees. For comparison pairs use the plain screenshot at the wanted `-ResX/-ResY`.
- `-dumpmovie` writes one PNG per frame through the same path and is slow; keep it as a fallback for the recorder.

## 13. Time
No step was timed. Every tool prints its own time: UBT "Total execution time", cooker, UAT "Cook command time" and "BuildCookRun time". Expect the first cook and the first editor start to be dominated by shader compilation, later ones by loading and saving. **Do one full package run with a nearly empty map on day one**, and note the figures in NOTES.md.

## 14. Trap list
1. `-Seconds=` quits the engine (7.2).
2. Zen on port 8558 is shared; ours would stop the neighbour's (3).
3. UBA cache of 40 GB on C (4).
4. Assets loaded by string path are not cooked (6).
5. No unique build environment: Shipping logs, console and checks cannot be enabled (1).
6. `UnfocusedVolumeMultiplier=0`: silent recordings (9).
7. Objects invisible until PSOs are compiled (10).
8. `-iterate` with `-unversioned` can crash after C++ layout changes (5).
9. Commandlet exits 1 because of any logged Error (8).
10. MSVC 14.50 before build 35723 is banned (2).
11. `-WaitMutex` for UBT and `-WaitForUATMutex` for UAT: both locks are shared with the other project (4, 5).
12. In Git Bash set `MSYS_NO_PATHCONV=1`; env names with hyphens need Python or cmd.
