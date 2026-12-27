> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](packaging.md).

# Строить, готовить, упаковывать, безголовый бег (UE 5.8.2 установленный, VS 2026)

Источник: ничего ниже не было исполнено. `[U]` = непроверенный (не доказуемый из отгруженного источника)).
Пути относительно `C:/Program Files/Epic Games/UE_5.8/Engine`. Сокращения: `UBT` = Source/Programs/UnrealBuildTool, `UAT` = Source/Programs/AutomationTool, `RT` = Source/Runtime, `DEV` = Source/Developer, `ED` = Source/Editor/UnrealEd.

## 0.Решения

| Тема | Делай | Обсуждение Fallback |
|---|---|---|
| Конфигурация для доставки | **Развитие** (сек. 7) | Доставка, только в качестве дополнительного |
| DDC | кэш файловой системы в `<game>/DDC`, **Дзэн отключился** (сек. 3) | Дзэн сам по себе `DesiredPort` |
| Кулинарный магазин | `bUseZenStore=False` (свободные файлы), `bUseIoStore=True` | Магазин Zen в собственном порту |
| трубопровод | Build.bat x2, собственная команда повара UAT с `-skipcook` | Один BuildCookRun |
| выход | Этап к `Saved/StagedBuilds`, проверить, затем переименовать в `Build/Windows` | `-archive -archivedirectory=<game>/Build` |
| Скриншоты | `FScreenshotRequest` из C++ | `-ExecCmds="Shot ..."` |

**Три ловушки, которые укусят этот проект первыми**
1. `-Seconds=30` является ENGINE В непогрузочных сборках двигатель прекращает работу после N секунд клещевого времени (с. 7.2) TASK.md параметр имеет одно и то же имя.
2. Zen по умолчанию для одного общего сервера на порту 8558. Начало работы с другой папкой данных **Выключен сервер другого проекта Unreal** (сек. 3).
3. UBT'Unreal Build Accelerator будет работать до 40 GB в `C:/ProgramData/Epic/UnrealBuildAccelerator` по умолчанию (пункт 4)).

## 1.Проектные файлы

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
- `PythonScriptPlugin` иметь `EnabledByDefault: false` (Plugins/Experimental/PythonScriptPlugin/PythonScriptPlugin.uplugin:13).
- `"DisableEnginePluginsByDefault": true` является действительным ключом (RT/Projects/Private/ProjectDescriptor.cpp:129. Он сокращает пакет и запуск, но каждый необходимый плагин должен быть указан. Попробуйте только после того, как игра работает.

`Source/DinoHunter.Target.cs` и `Source/DinoHunterEditor.Target.cs` (Такие же константы, как Templates/TP_FirstPerson)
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
- `V7 = Latest` (UBT/Configuration/Rules/TargetRules.cs:170 177. Включите заказы: 5_6 амортизированные, 5_7, 5_8 = Последние (:188-257)).
- V7 делает пропущенное возвращение, болтающийся справочник и **недостижимый код** ошибки; V6 - неопределенные `#if` Ошибки в идентификаторах (:158-169). Бросьте V6, если это стоит времени.
- **Установленный двигатель не может создать «уникальную среду сборки»"** (UBT/Configuration/Rules/RulesAssembly.cs:712. Таким образом, они должны сохранять свои дефолты: `bUseLoggingInShipping`, `bUseConsoleInShipping`, `bUseChecksInShipping` (all `[RequiresUniqueBuildEnvironment]`, TargetRules.cs:1610-1634). Не трогать `GlobalDefinitions` либо; `ProjectDefinitions`/module `PublicDefinitions` Это маршрут [U]].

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
- `DinoHunterCore.Build.cs`: `Core, CoreUObject, Engine, Projects, RenderCore, RHI` (+ `Renderer` Для расширения просмотра). `DinoHunterEditor.Build.cs`: добавлять `UnrealEd, AssetTools, AssetRegistry, DinoHunter`. Никогда не перечисляйте модуль редактора в модуле выполнения.
- `IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, DinoHunter, "DinoHunter")` один раз, остальные используют `IMPLEMENT_MODULE(FDinoHunterCoreModule, DinoHunterCore)`.
- Держите `UCLASS`es out of `DinoHunterCore`: Он загружается до инициализации двигателя. Используйте его для глобальных шейдеров и фиксируйте только командную строку.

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
Проверка: PostConfigInit Модули загружаются в LaunchEngineLoop.cpp:6809 (AppInit), `InitTime()` Проходит позже по адресу:4821 и читает `SECONDS=` В:4709. `AddShaderSourceDirectoryMapping` Возвращение на ранних стадиях в приготовленных играх (RT/RenderCore/Private/ShaderCore.cpp:4222; виртуальный путь начинается с `/` И не имеет ни следа (Коран, 4228)).

## 2. Инструментальная цепочка

- VS 2026 - первоклассный компилятор: `WindowsCompiler.VisualStudio2026`, и `VisualStudio` Это псевдоним этого (UBT/Platform/Windows/UEBuildWindows.cs:154,159).
- Предпочтительный MSVC 14.50.35717+ (VS 2026) или 14.44.35207+; **запрещены: 14.50.0-14.50.35722**, 14.44.0-14.44.35210, 14.40-14.43, 14.39 (Config/Windows/Windows_SDK.json). Windows SDK: основной 22621, разрешен 19041-10.9.99999; 26100 в диапазоне.
- Если UBT Выбирает плохой набор инструментов, закрепляет его в обеих целях: `WindowsPlatform.CompilerVersion = "14.44.35211";` (UEBuildWindows.cs:392; должен быть установлен).

## 3. DDC и дзэн

Дефолты в этой версии:
- Установленный двигатель использует граф `Installed=(ProjectPak, InstalledProjectPak, EnginePak, EnterprisePak, ZenLocal, Local=InstalledLocal, ZenShared, Shared, Cloud)` (Config/BaseEngine.ini:2770-2772, `[DerivedDataCacheGraphs]`; Имя, выбранное в DEV/DerivedDataCache/Private/DerivedDataBackends.cpp:531). **Дзэн по умолчанию как DDC.**
- `bUseZenStore=True` в Config/BaseGame.ini:95: **Zen также является поваром по умолчанию.**
- `[Zen.AutoLaunch] DataPath` = `%LOCALAPPDATA%/UnrealEngine/Common/Zen/Data` (BaseEngine.ini:2723, ZenServerInterface.cpp:162).
- Приоритетный путь передачи данных Zen (DEV/Zen/Private/ZenServerInterface.cpp:1016-1100): `-ZenDataPath=` > евр `UE-ZenSubprocessDataPath` > регистр `Epic Games/Zen/DataPath` > евр `UE-ZenDataPath` > `<LocalDataCachePath>/Zen` (только если этот путь находится вне корня двигателя.
- Приоритет кэш-траектории файловой системы, последняя победа (FileSystemCacheStore.cpp:3018-3058: ини `Path` < евр `UE-LocalDataCachePath` < регистр `Epic Games/GlobalDataCachePath` < `-LocalDataCachePath=` < Редактор пользовательских настроек `LocalDerivedDataCache`.

**Почему Дзен должен быть здесь.** `AutoLaunch` Посмотреть сервер на `DesiredPort` (по умолчанию 8558, ZenServerInterface.h:58,78). Если он запускается с другим каталогом данных, код регистрирует «Обнаружен существующий экземпляр, работающий на порту ... с другим каталогами данных, попытается отключиться» и останавливает его (ZenServerInterface.cpp:4203-4240). С `-LocalDataCachePath=<game>/DDC` Наш каталог данных отличается, поэтому мы убьем сервер кэша другого проекта в середине его работы, и он убьет наш.

Выключите Zen для каждого процесса проекта (редактор, повар), UnrealPak), `Config/DefaultEngine.ini`:
```ini
[DerivedDataCacheGraphs]
Installed=(ProjectPak, InstalledProjectPak, EnginePak=InstalledEnginePak, Local=InstalledLocal)

[DerivedDataCacheStores]
InstalledLocal=(Base=Local, Path="%GAMEDIR%DDC")
```
`Config/DefaultGame.ini`: `bUseZenStore=False` (сек. 6). `-ddc=InstalledNoZenLocalFallback` Это собственный эквивалентный граф двигателя (BaseEngine.иньи, [DerivedDataCacheGraphs]) Одиночные команды `-LocalDataCachePath="<game>/DDC"` Редакторские команды: он бьет Env и реестр.

Проверка после первого запуска: журнал должен содержать `LogDerivedDataCache` линия с `<game>/DDC`, и нет `LogZenServiceInstance: ... launching`. Путь должен оставаться под 119 символами (FileSystemCacheStore.cpp:77) Файлы, не используемые в течение 34 дней, удаляются (`UnusedFileAge`); есть **Без крышки размера**, Смотреть все 45 GB Бюджет. Исключить `DDC/` Это всегда безопасно, это стоит только времени.

Fallback, если Zen нужен (настоящий инкрементальный повар): сохраните график по умолчанию, добавьте
```ini
[Zen.AutoLaunch]
DataPath=%GAMEDIR%DDC/Zen
DesiredPort=8559
```
`DesiredPort` читается на ZenServerInterface.cpp:1547. Риск: файл контекста выполнения в `%LOCALAPPDATA%/UnrealEngine/Common/Zen/Install` Все проекты являются общими, поэтому следующий запуск другого проекта может перезапустить его собственный сервер (:4160-4190) UAT Постановка предполагает один контекст.

## 4. Составление

создавать `<game>/Saved/UnrealBuildTool/BuildConfiguration.xml` (Файлы проекта scope file, UBT/Configuration/Xml/XmlConfig.cs:125) **Перед первым строительством**:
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
- UBA всегда является исполнителем, `-NoUBA` только отключает детонацию (ExecutorFactory.cs:41-58). Дефолт магазина 40 GB (UnrealBuildAcceleratorConfig.cs:143), по умолчанию root `%ProgramData%/Epic/UnrealBuildAccelerator` (UBAExecutor.cs:257-283: `UBA_ROOT`.
- `MaxParallelActions` По умолчанию 0 = единица на физическое ядро (BuildConfiguration.cs:119, System/Utils.cs:1017). CLI: `-MaxParallelActions=8`. Машина имеет 16 логических ядер.
- Пространство имен проверено: Configuration/Xml/XmlConfigFile.cs:24. Неправильный корневой элемент или пространство имен является ошибкой в журнале.

```bat
"C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat" DinoHunterEditor Win64 Development -Project="DinoHunter.uproject" -WaitMutex -NoHotReloadFromIDE
"C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat" DinoHunter       Win64 Development -Project="...\DinoHunter.uproject" -WaitMutex
"C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat" DinoHunter       Win64 Shipping    -Project="...\DinoHunter.uproject" -WaitMutex
```
- The UBT mutex для установки двигателя (UnrealBuildTool.cs:446), так что он делится с другим проектом `-WaitMutex` Параллельная сборка не работает с выходным кодом 10 `ConflictingInstance`.
- Коды выхода: 0 ok, 6 compile error, 8 rules error, 10 conflict, 999 от самого Build.bat (Shared/EpicGames.Core/UnrealEngineTypes.cs:27-77).
- Цель редактора не может быть связана, пока редактор этого проекта работает.
- Бинарные знаки: `Binaries/Win64/DinoHunter.exe` (Development), `DinoHunter-Win64-Shipping.exe`.

## 5. Кук, этап: точные команды

Окружающая среда для всех ступеней. Имена содержат дефисы, так что баш `export` не может их установить: использовать Python `subprocess` или md `set`.

| переменный | ценность | Почему |
|---|---|---|
| `UE-LocalDataCachePath` | `<game>/DDC` | Кэш для детских процессов |
| `UBA_ROOT` | `<game>/_scratch/uba` | держать UBA с C |
| `uebp_LogFolder` | `<game>/Saved/UATLogs` | по умолчанию `%APPDATA%/Unreal Engine/AutomationTool/Logs/...` (WindowsHostPlatform.cs:69). UAT **ясность** Откройте эту папку, так что дайте ей свою |
| `uebp_EngineSavedFolder` | `<game>/Saved/UATSaved` | иначе журналы командлетов записываются внутри папки двигателя (CommandEnvironment.cs:94, CommandletUtils.cs:319) |
| `TMP`, `TEMP` | `<game>/_scratch/tmp` (должно существовать) | UBT и UAT временные файлы с C |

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
запасной вариант с одной командой:
```bat
RunUAT.bat -WaitForUATMutex BuildCookRun -project="...\DinoHunter.uproject" -noP4 -unattended -utf8output -platform=Win64 -clientconfig=Development -build -cook -stage -pak -nodebuginfo -archive -archivedirectory="...\Game-48h\Build" -SkipCookingEditorContent -AdditionalCookerOptions="-corelimit=10"
```
Для использования в судоходстве `-clientconfig=Shipping`. Приготовленный контент можно повторно использовать между двумя конфигурациями: готовить один раз, готовить два раза.

Факты, стоящие за этим:
- Складка - это `Windows`, не `Win64`: этап и архивное приложение `FinalCookPlatform` (DeploymentContext.cs:500-520). Архив пропускает суффикс, если какой-либо компонент пути начинается с "Windows" или "Победа64"".
- `<archive>/Windows/DinoHunter.exe` Маленький бутстрап / The Small Bootstrap `BootstrapPackagedGame-Win64-Shipping.exe` переименовать в `<TargetName>.exe` (WinPlatform.Automation.cs:187, 263-300 `Windows/DinoHunter/Binaries/Win64/DinoHunter.exe`. С двумя конфигурациями на одной стадии имена бутстрапа меняются, поэтому этап один за раз. **Сценарий начинается с внутреннего exe**: его PID Является ли загрузочный штрих аргументами, cwd и код выхода [U] (его источник не отгружен); тестируйте один раз, потому что TASK Командная строка использует.
- `-pak` Требуется: Win64 `DontCare` (Platform.cs:738, CopyBuildToStagingDirectory.Automation.cs:6272).
- `-archive` копирует этап и не удаляет устаревшие файлы, а также удваивает использование диска.
- `-cmdline=` В Win64 игнорируют: `ShouldStageCommandLine` возвращает ложные (WinPlatform.Automation.cs:437).
- UAT Один экземпляр на машину, если только `-WaitForUATMutex` (Program.cs:465. Коды выхода: 25 cook, 27 build, 28 package, 30 stage file missing, 102 stage folder locked, 103 editor exe missing (Shared/EpicGames.Build/Automation/ExitCode.cs).
- икона: `Build/Windows/Application.ico` (WinPlatform.Automation.cs:281). `Build/` Это также наша выходная папка; оба подходят, но никогда не удаляют все `Build/`.
- Сохранение данных о сборке разработки лежит в `Build/Windows/DinoHunter/Saved` и теряется из-за переименования.

**Повар с инкрементами.** Без магазина «Дзен», `-iterate` Возвращается к наследственному итеративному (CookOnTheFlyServer.cpp:10402-10408 C++ с изменениями в сериализации; с `-unversioned` Это означает, что время выполнения падает, и плита предупреждает об этом (:10590). Для быстрых внутренних циклов: добавьте `-iterate` и **удалять** `-unversioned`. После смены `Serialize`/`UPROPERTY` макеты, и для каждой финальной сборки, сделать полный повар DDC Сделать повара дешевыми после первого (`-CookIncremental`) Нужен магазин Zen.

**CPU limits.** 
- `-corelimit=N` Ограничивает логические и физические ядра, которые видит редактор (GenericPlatformMisc.cpp:1929-1945 гг., а значит, и количество рабочих-тендерщиков.
- В командлете шейдер рабочих = видимые ядра минус `NumUnusedShaderCompilingThreads` (Правило 50% применяется только к внешним коммандос (ShaderCompiler.cpp:1236-1257). На 16 нитях, что составляет 13 рабочих по умолчанию; `-corelimit=10` дает 7.
```ini
[DevOptions.Shaders]
NumUnusedShaderCompilingThreads=8
NumUnusedShaderCompilingThreadsDuringGame=10
WorkerProcessPriority=-1
```
Используйте Ini или `-corelimit`, не оба (10 - 8 = 2 работника)).
- Оставить `CookProcessCount=1` (BaseEditor.Ini: мультипроцессный кок мультипликатор RAM.

## 6. Настройки упаковки: `Config/DefaultGame.ini`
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
- Свойства: DEV/DeveloperToolSettings/Classes/Settings/ProjectPackagingSettings.h:403-599.
- Если ни одна из командных строк, `[AlwaysCookMaps]` ни `MapsToCook` Наименование карты, `[AllMaps]` используется (CookOnTheFlyServer.cpp:8628-8690). `GameDefaultMap`, `GlobalDefaultGameMode` и `GameInstanceClass` из **DefaultEngine.ini** Готовят также (9000-9036)).
- **Активы, которые C++ грузы по струнному пути (`LoadObject`, `FSoftObjectPath` построенные во время выполнения) невидимы для плиты.** Все здесь основано на коде, так что это, скорее всего, ошибка "работает в редакторе, отсутствует в пакете" `DirectoriesToAlwaysCook`, И сделать недостающий актив журнал Ошибка.
- `DirectoriesToAlwaysStageAsNonUFS` является относительной `Content` и копирует свободные файлы (пути камеры, json)).
- UAT игнорировать `IncludePrerequisites` и `IncludeDebugFiles` от ini при управлении командной строкой. Перераспределяемые инсценируются только с `-prereqs`, `.pdb` Файлы остаются только с `-nodebuginfo` (ProjectParams.cs:945,964; CopyBuildToStagingDirectory.Automation.cs:3043).
- Меньший пакет: только SM6 (с. 9), никаких неиспользованных плагинов, никогда `-cookall`, нет `StarterContent`.

## 7. Командная строка в упакованных сборках

### 7.1 Судоходство против развития
- **Собственный `-Scene=...` параметры являются NOT Уничтоженный в судоходстве**: Список разрешений отключен по умолчанию, `UE_COMMAND_LINE_USES_ALLOW_LIST 0` (RT/Core/Public/Misc/CommandLine.h:15-20), и UBT не определяет его.

| Особенность | Развитие | Судоходство | Источник |
|---|---|---|---|
| Собственные арги через `FParse` | да | да | выше |
| `-ExecCmds=`, `-exec=` | да | **нет** | UnrealEngine.cpp:2543-2552 |
| `-ini:Engine:[...]` | да | **нет** | ConfigCacheIni.h:57 |
| `-benchmark`, `-fps=`, `-seconds=` | да | **нет** | LaunchEngineLoop.cpp:2449, 4708-4732 |
| `-UseFixedTimeStep`, `-Deterministic` | да | да (`bWithFixedTimeStepSupport` Дефолты для истинных) | :2455-2462 |
| `-dumpmovie`, `-RenderOffScreen`, `-ResX/-ResY/-ForceRes` | да | да | :4303; GameEngine.cpp:326,414 |
| Log file, консоль | да | **нет** (не может быть включен на установленном двигателе) | сек. 1 |
| `Saved` папка | внутри пакета | `%LOCALAPPDATA%/DinoHunter` | App.cpp:212, Paths.cpp:460 |

**Рекомендация: обеспечить развитие.** Съемки требуют бревен, `-ExecCmds`, cvars и стек аварийных вызовов; и Shipping пишет, чтобы управлять C. Скрыть отладку выхода себя: `GEngine->bEnableOnScreenDebugMessages=false`, или `-ExecCmds="DisableAllScreenMessages"`.
Доставка возможна, если наш регистратор позвонит `FApp::SetUseFixedTimeStep(true)` и `FApp::SetFixedDeltaTime(1.0/60.0)` itself.

### 7.2 Правила парсинга
- `FParse::Value(FCommandLine::Get(), TEXT("Scene="), S)` Руководить котировками; `Strifind(...,true)` Для начала нужно слово, поэтому `Count=` Не сопоставляется внутри `AccountCount=` (RT/Core/Private/Misc/Parse.cpp:242. По умолчанию `bShouldStopOnSeparator=true` порезы на `,` и `)`: проход `false` Для путей.
- Пути с пробелами: двигатель перестраивает командную строку из argv и ставит котировки после `=` (LaunchWindows.cpp:147-182), то есть Python `subprocess` Списки работают без изменений. Аргумент, который имеет котировки *внутри * цитируемое значение (`-ExecCmds="Shot filename=\"...\""`) Повреждается этим: используйте пути без пробелов там.
- `FParse::Param` Для флагов, не имеющих значения. `-HUD=0` потребности `Value`.
- Я искал: Launch, Core, Engine, Renderer, RHI, D3D12RHI, MoviePlayer, AudioMixer, MovieSceneCapture Для всех TASK.md Оригинальное название: The Only Contact Is **`-Seconds=`**. Поведение двигателя: выход, когда `TotalTickTime > N`, или с `-benchmark`, когда `GFrameCounter > N / FixedDeltaTime` (LaunchEngineLoop.cpp:5692). Также считается загрузка, поэтому клипы будут сокращены. Переименование в секунду 1 исправляет это и работает в редакторе `-game` Читайте также `ClipSeconds=` В нашем кодексе (и в `Seconds=` как откат).
- Решите относительную `-Record=` против `FPaths::LaunchDir()`, не против `ProjectDir()`, И пройди абсолютный путь. LaunchDir Скриншоты из игры Bootstrap Is [U]].

## 8. Командлеты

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
- Код выхода: The `Main` Результат, но **Ошибка превращается в 0 к 1** если только `UseCommandletResultAsExitCode = true` (LaunchEngineLoop.cpp:Установите этот флаг, если безвредные ошибки двигателя мешают, и сосчитайте наши собственные сбои. Python: -1 по ошибке, т.е. 4294967295/255 в скорлупе (PythonScriptCommandlet.cpp:38-68).
- рендеринг: `FApp::CanEverRender()` Ложь есть ложь, если только она не `-AllowCommandletRendering`, И всегда ложно с `-nullrhi` (App.h:406). `CanEverRenderOrProduceRenderData()` Остаться правдой (App.h:419).

| Работа | Флаги |
|---|---|
| импорт meshes/textures/sounds, Nanite сборка, дистанционные поля, компиляция материала, приготовление пищи | `-nullrhi` или ничего [U по типу активов]] |
| Цели рендеринга, слияние ландшафтного монтажа, миниатюры, захваты, травяные карты, HLOD | `-AllowCommandletRendering`, нет `-nullrhi` (UAT Делается это для HLOD, CommandletUtils.cs:146) |

- A GPU коммандос принимает VRAM В общей сложности 12 GB Карта: Проверка `nvidia-smi` first.
- Перед выходом ждите, пока асинк построит: `FAssetCompilingManager::Get().FinishAllCompilation();` (header `AssetCompilingManager.h`), Затем спасать.
- `-unattended`: Нет диалогов сообщений (MessageDialog.cpp:41, нет Windows неисправные ящики (LaunchWindows.cpp:210, репортер без UI (WindowsPlatformCrashContext.cpp:977). **Используйте его на каждом автоматическом запуске, включая упакованную игру.** Также изменяется DPI осведомленность (WindowsPlatformApplicationMisc.cpp:300), поэтому не используйте его для видимого окна.
- Logs: Дефолт `Saved/Logs/DinoHunter.log`; `-abslog=` Прокладывает полный путь и должен закончиться `.log` или `.txt`, В противном случае его игнорируют (GenericPlatformOutputDevices.cpp:84-101. Второй случай `_2.log` (OutputDeviceFile.cpp:496). UAT: `Log.txt` в `uebp_LogFolder`. аварии: `Saved/Crashes`.
- Не втягивайте сборку в `tail`: Скрывает код выхода.

## 9. `Config/DefaultEngine.ini`: Единый источник ключей рендерера

Первый блок отражает то, что двигатель пишет для нового проекта (Source/Editor/GameProjectGeneration/Private/GameProjectUtils.cpp:98-215. Проект, написанный от руки, не получает ничего бесплатно.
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

| Ключ | C++/неисправность | Замечание |
|---|---|---|
| `DynamicGlobalIlluminationMethod`, `ReflectionMethod` | установленный явно | 1 = Lumen |
| `r.Shadow.Virtual.Enable` | **0** | VirtualShadowMapArray.cpp:161 |
| `r.GenerateMeshDistanceFields` | **0** | DistanceFieldAtlas.cpp:55 - необходимое программное обеспечение Lumen |
| `ExtendDefaultLuminanceRange` | **0** | SceneView.cpp:202; должно быть 1 для физических значений солнечного света (EV100)) |
| `r.Substrate` | **0** | RenderUtils.cpp:2069 — новые проекты становятся реальностью |
| `r.Substrate.ProjectGBufferFormat` | 1 (адаптивный)) | :2085; 0 = смешанный, один замыкающий, самый быстрый, используемый новыми проектами |
| `r.RayTracing` | 0 | нуждается в кэше кожи; добавляет шейдеры, VRAM и BLAS стоимость |
| `r.Lumen.HardwareRayTracing` | 1 | LumenHardwareRayTracingCommon.cpp:17. без эффекта `r.RayTracing` |
| `...HardwareRayTracing.LightingMode` | 0 (поверхностный кэш)) | 1 ударное освещение, только 2 отражения; для автономной записи |
| `r.SkinCache.CompileShaders` | 0 | GPUSkinCache.cpp:93 |
| `r.PathTracing` | 1 | Ложное удаление перестановок |
| `r.VirtualTextures` | 1 | Texture.cpp:67 |
| `r.Velocity.EnableVertexDeformation` | 2) Авто) | PrimitiveSceneProxy.cpp:64; 1 дает векторы движения ветра, затраты GPU |
| `r.AntiAliasingMethod` | 4 (TSR) | SceneView.cpp:237 |
| `r.Nanite.Foliage` | 0, экспериментальный | NaniteResources.cpp:119; решение принадлежит лиственной ноте |
| `UnfocusedVolumeMultiplier` | **0.0** | BaseEngine.ini:1771; нефокусированные или неэкранные игровые записи молчание |

- **Решать `r.Substrate`, `r.RayTracing`, `r.SkinCache.CompileShaders`, статическое освещение и шейдерные форматы перед производством контента.** Они только читаются во время выполнения и меняя их, перекомпилируют все шейдеры.Выбор свинца: если аппаратное трассирование лучей с плотной листвой не подходит 12 GB, набор `r.RayTracing=False` и уронить прокси; Lumen Использует поля расстояний.
- Runtime Cvars скачать `[SystemSettings]`. `[ConsoleVariables]` Используется также двигателем (BaseWindowsEngine.(69), но сохраняйте одно место.
- `Scalability.ini` группы могут переопределять cvars во время выполнения; чтобы заставить один для записи использования `-ExecCmds` или `-dpcvars=` (Development).

## 10. PSO вычисление
По умолчанию: `r.PSOPrecaching=1`, `r.PSOPrecache.Components=1`, `r.PSOPrecache.ProxyCreationStrategy=1` (объект, скрытый до его PSO Готово; 0 всегда создают, 2 запасных материала; PSOPrecache.cpp:34), `r.PSOPrecache.GlobalShaders=1` и `KeepInMemoryForActiveMaterials=1` на Windows (BaseWindowsEngine.ini:26,71).
Следствие: сразу после погрузки деревья или животные могут быть **Невидимая для некоторых фреймов**. Подождите перед игрой или записью:
```cpp
#include "PipelineStateCache.h"      // module RHI
#include "ShaderPipelineCache.h"     // module RenderCore
const bool bReady = PipelineStateCache::NumActivePrecacheRequests() == 0
                 && FShaderPipelineCache::NumPrecompilesRemaining() == 0;
```
Держите загрузочный экран до `bReady` для примерно 30 последовательных кадров, с тайм-аутом 60 с или около того. `PipelineStateCache::PrecachePSOsBoostToHighestPriority(true)` ускоряет это за экраном загрузки (PipelineStateCache.h:289) Размножить один из видов, погодные условия и сезонные варианты на ранней стадии, с тем чтобы их ПСО были запрошены PSO файл кэш (`r.ShaderPipelineCache.*`) Первый старт после обновления драйвера или новой сборки происходит медленно один раз: разогрейте его перед съемкой.

## 11. Настройка меню
Подкласс `UGameUserSettings` (`UCLASS(config=GameUserSettings, configdonotcheckdefaults)`), Регистрировать через `GameUserSettingsClassName` (BaseEngine.ini:141. Готовые функции (GameUserSettings.h): `SetScreenResolution`, `SetFullscreenMode(EWindowMode::WindowedFullscreen)`, `SetVSyncEnabled`, `SetFrameRateLimit`, `SetOverallScalabilityLevel(0-4)`, в группе `Set*Quality`, `SetResolutionScaleValueEx`, `ApplySettings(bool bCheckForCommandLineOverrides)`, `SaveSettings`.
- Добавить свой `UPROPERTY(config)` поля: объем, чувствительность мыши, пулевая камера.
- Звони `ApplySettings(true)` так `-ResX/-ResY` В режиме записи не звонить `SaveSettings`, или разрешение клипа становится разрешением игрока.
- Установите первые дефолты в `SetToDefaults()`. бенчмарк (`RunHardwareBenchmark`) Требуется время и не требуется для известного GPU.

## 12. Запуск упакованной игры без головы
```bat
"Build\Windows\DinoHunter\Binaries\Win64\DinoHunter.exe" -Scene=World -Place=Lake -RenderOffScreen -unattended -ResX=2560 -ResY=1440 -ForceRes -windowed -UserDir="_scratch/run1" -abslog="_scratch/run1/game.log"
```
- `-RenderOffScreen` использует приложение нулевой платформы и не использует цепочку свопов: нет окна, нет реального ввода (WindowsPlatformApplicationMisc.cpp:173, WindowsD3D12Viewport.cpp:34) Автозапуск должен сам вводить ввод.
- Без `-ForceRes` Размер зажимается до рабочего стола (GameEngine.cpp:413-417).
- `-UserDir=` Перемещает все `Saved`, одна папка в экземпляре (Paths.cpp:453,1940). Без него параллельные экземпляры разделяют `GameUserSettings.ini` и спасает.
- **Несколько случаев:** Ничто в двигателе не запрещает этого (`IsFirstInstance` Только охраняет рабочую папку шейдера). VRAM предел: один экземпляр 1440p полного качества одновременно на 12 GB. Используйте низкое разрешение (`-ResX=960 -ResY=540`) Для поведенческих тестов с 10 семенами.
- Быстрее, чем в реальном времени: `-benchmark -fps=60` Он также отключает внутренний обработчик исключений (LaunchWindows.cpp:247), так что стэки аварий могут быть хуже `-UseFixedTimeStep` плюс `FApp::SetFixedDeltaTime`.

### Скриншоты
```cpp
#include "UnrealClient.h"
FScreenshotRequest::RequestScreenshot(AbsPathPng, /*bInShowUI*/ bWantHud, /*bAddFilenameSuffix*/ false);
```
- Подпись и `OnScreenshotCaptured()`, `OnScreenshotRequestProcessed()`: UnrealClient.h:207-271 Имя без слэша `GameScreenshotSaveDirectory`; Абсолютный путь используется как (UnrealClient.cpp:303).
- Файл пишется после кадра: тикают еще как минимум 2 кадра, или ждут `OnScreenshotRequestProcessed`, перед `FPlatformMisc::RequestExitWithStatus(false, 0)`.
- Пусть сначала осядет изображение: PSO готовы, затем около 60-120 кадров для Lumen, TSR, VSM и потоковой передачи (ценность опыта [U])]).
- Консоль: `Shot filename="C:/x/a.png" -nosuffix`, `-showui` (GameViewportClient.cpp:4284). `-ExecCmds` Запуск на старте, слишком рано для загруженного мира, поэтому выводите скриншоты из игрового кода (`-Shot=<file> -ShotDelay=<s>`).
- `HighResShot 3840x2160 filename=...` работает, но делает 4 свежих кадра внутри одного клеща, выключает размытие движения и силы LOD 0 (UnrealClient.cpp:1639-1700 гг. Он не показывает то, что видит игрок. Для сравнения пары используют простой скриншот в нужном месте `-ResX/-ResY`.
- `-dumpmovie` пишет один PNG на кадр через тот же путь и медленный; держать его в качестве запасного для рекордера.

## 13. Время
Ни один шаг не был приурочен. Каждый инструмент печатает свое время: UBT "Общее время исполнения", "Кухарка, UAT "Время командования Куком и "BuildCookRun Ожидайте, что в первом поваре и первом редакторе будет преобладать шейдерная компиляция, а в более поздних - загрузка и экономия. **Сделайте один полный пакет с почти пустой картой в первый день**, И обратите внимание на цифры в NOTES.md.

## 14. Список ловушек
1. `-Seconds=` выключает двигатель (7.2)).
2. Дзэн на порту 8558 общий; наш остановил бы соседний (3)).
3. UBA кэш из 40 GB на C (4)).
4. Активы, загруженные струнной дорожкой, не готовятся (6)).
5. Нет уникальной среды сборки: журналы доставки, консоль и чеки не могут быть включены (1)).
6. `UnfocusedVolumeMultiplier=0`: Бесшумные записи (9)).
7. Невидимые объекты до компилирования PSO (10)).
8. `-iterate` с `-unversioned` может рухнуть после C++ Изменения в макетах (5)).
9. Командлет выходит из 1 из-за любой зарегистрированной ошибки (8)).
10. MSVC 14.50 до сборки 35723 запрещен (2)).
11. `-WaitMutex` для UBT и `-WaitForUATMutex` для UAT: Оба замка являются общими с другим проектом (4, 5)).
12. Набор Git Bash `MSYS_NO_PATHCONV=1`; Имена с дефисами нужны Python или md.
