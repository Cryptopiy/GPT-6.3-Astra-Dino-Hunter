> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](materials.md).

# Материалы из кода, нет UI (UE 5.8.2)

Источник: Только чтение: **Здесь ничего не было собрано или запущено**. **[U]** = непроверенная (вывод, условность или исходное значение искусства). Все остальное было прочитано в источнике.
Пути относительно `C:/Program Files/Epic Games/UE_5.8/Engine/Source/`. Короткие имена: `MAT`=`Runtime/Engine/Private/Materials/`, `MATH`=`Runtime/Engine/Public/Materials/`, `TR`=`MAT/HLSLMaterialTranslator.cpp`, `MEL`=`Editor/MaterialEditor/Private/MaterialEditingLibrary.cpp`, `SH`=`../Shaders/Private/`, `RU`=`Runtime/RenderCore/Private/RenderUtils.cpp`.
Смотрите также `water.md` (Однослойная вода и `landscape.md` (terrain).

## 1. Решения

1. **`r.Substrate=False`, написанный в явном виде.** Автор всего через обычные корневые входы (BaseColor, Обычные активы также объединяются с Substrate В общем, выбор остается обратимым.
2. **C++ Редактор командлета строит материалы**, не Python. Python Это обратная связь для быстрых экспериментов.
3. **Немногие великие мастера, много примеров.** Каждый мастер = параметры текстуры-объекта + несколько узлов параметров -> **Один пользовательский узел на шейдерной стадии** -> Корневые булавки HLSL жить в `<Project>/Shaders/*.ush`, включенных в качестве `/Project/...`.
4. В узлах, взятых с использованием **`SampleGrad` + разделяемые сэмплеры**, Градиенты от помощника в разделе 4.
5. **Установите каждый флаг использования в конструкторе.** Флаг, отсутствующий во время приготовления, молча дает серый материал по умолчанию.
6. **Запуск застройщика с `-AllowCommandletRendering`**, Ждите компилятора, затем прочитайте ошибки. Без этого переключателя ничего не скомпилируется и каждый материал выглядит прекрасно.

## 2. Substrate

| Факт | Где |
|---|---|
| `r.Substrate` по умолчанию **0**, только для чтения | `RU:2068-2072` |
| `r.Substrate.ProjectGBufferFormat` по умолчанию **1** (адаптивный; 0 = смешанный, одно закрытие, более быстрый | `RU:2084-2090` |
| Проект «Волшебник» пишет `r.Substrate=True` и `ProjectGBufferFormat=0`. A **Рукописный .uproject не получает этого**, Так что он выключен | `Editor/GameProjectGeneration/Private/GameProjectUtils.cpp:199-212` |
| с Substrate на, корневые входы преобразуются внутри шейдер-переводчика ("скрытое преобразование", жестко закодированное истинно). График актива не переписывается | `RU:2564-2570`, `Material.cpp:3554`, `TR:1537-1600` |
| Так BaseColor/Metallic/... пин-коды остаются активными, если `FrontMaterial` соединенный | `Material.cpp:7784-7786` |
| с Substrate + Адаптивный GBuffer, DBuffer навязывается | `RU:1607-1613` |
| `BLEND_TranslucentColoredTransmittance` это Substrate только; без него он возвращается к полупрозрачному | `Material.cpp` PostEditChangePropertyInternal |

```ini
; Config/DefaultEngine.ini
[/Script/Engine.RendererSettings]
r.Substrate=False
r.DBuffer=True                 ; default 1 (Runtime/Core/Private/HAL/ConsoleManager.cpp:4555)
r.CustomDepth=3                ; 3 = depth + stencil (RendererSettings.h:56-64)
r.VirtualTextures=False        ; default 1. See section 9
r.ClearCoatNormal=True         ; default 0, only if the stock has a separate wood normal
r.AllowStaticLighting=False
[/Script/WindowsTargetPlatform.WindowsTargetSettings]
DefaultGraphicsRHI=DefaultGraphicsRHI_DX12
-D3D12TargetedShaderFormats=PCD3D_SM5
+D3D12TargetedShaderFormats=PCD3D_SM6
```

Почему выключено (суждение): ничего в нашем списке не нуждается в многослойных плитах, унаследованная стоимость буфера фиксирована, и есть один путь перевода меньше для отладки. Что мы сдаем: фузз + подповерхность + анизотропия на одной поверхности, блики (приятный на снегу), несколько затворов на пиксель.
Fallback: Сет `r.Substrate=True` с `ProjectGBufferFormat=0`. Оба шейдера доступны только для чтения и в шейдерном ключе: перезапуск и полный шейдер рекомпиляции.

### Модель затенения на поверхности

| поверхность | Модель | Пины и флаги |
|---|---|---|
| Листья, трава, папоротник | `MSM_TwoSidedFoliage`, `TwoSided=1` | `SubsurfaceColor` = передаваемый цвет, `Opacity` идти в `CustomData.a` (`SH ShadingModelsMaterial.ush:125-131`). `SubsurfaceColor` Несвязанный = черный = нет света через лист |
| Кора, камень, земля, дрова | `MSM_DefaultLit` | перемещение, когда это необходимо |
| Кожа динозавра | `MSM_SubsurfaceProfile` + слабый профиль | `Opacity` = Количество рассеяния, покрасьте его (мембраны, рот, веки высоко; чешуя спины около 0) `MSM_DefaultLit` через данную инстанцию Override (`bOverride_ShadingModel`) |
| Скорлупа перьевого тела | `MSM_Cloth` | `SubsurfaceColor` PIN = Fuzz Color, `CustomData0` = Количество одежды |
| Перьевые карточки | первый `MSM_TwoSidedFoliage` маскироваться; попробовать `MSM_Hair` **[Взгляни]** | Волосы переименовываются в булавки: металлический = скаттер, нормальный = **тангенс**, CustomData0 = Задний свет |
| Животный глаз | `MSM_ClearCoat` | более простой, чем `MSM_Eye`, Для чего нужны данные iris |
| Ореховый запас | `MSM_ClearCoat` | CustomData0 = шерсть, CustomData1 = шероховатость покрытия |
| Blued/bare стальная сталь | `MSM_DefaultLit` + `Anisotropy` | см. ниже |
| Вода | `MSM_SingleLayerWater` | только непрозрачные или маскированные, но не Nanite |
| Лед, снег | `MSM_DefaultLit`; лед необязательно `MSM_SubsurfaceProfile` | |

Пин переименовывается: `MAT/MaterialAttributeDefinitionMap.cpp:501-590`. Пин активность: `Material.cpp` `IsPropertyActive_Internal`.

- **анизотропия** Работает только с DefaultLit и ClearCoat. Потребности `r.AnisotropicMaterials=1`: Код по умолчанию 0, установленный на 0 ShadingQuality 0-1 и 1 в 2+ (`../Config/BaseScalability.ini:1006-1034`). направление = `Tangent` Это отдельный сетчатый пропуск (`Runtime/Renderer/Private/AnisotropyRendering.cpp`); нет Nanite Там была найдена ссылка, так что держите винтовку незамеченной-Nanite.
- **Чистое дно нормальное**: узел `UMaterialExpressionClearCoatNormalCustomOutput` (`Input`) + `r.ClearCoatNormal=1`.
- **Модель затенения на пиксель**: `ShadingModel = MSM_FromMaterialExpression` + `UMaterialExpressionShadingModel` вводить `MP_ShadingModel`. Избегайте его; используйте отдельные секции сетки.

## 3. C++ строитель

### модули
Модуль редактора `DinoEditor` (Type `Editor`), Build.cs частный: `Core, CoreUObject, Engine, UnrealEd, MaterialEditor, AssetTools, AssetRegistry, RenderCore, RHI, ImageCore, TargetPlatform`. Плагин не нужен.
Время выполнения требует только `Engine, RenderCore, RHI`.

### Ключ API

| нужда | Имя | Где |
|---|---|---|
| Корневые булавки | `UMaterial::GetEditorOnlyData()` -> `UMaterialEditorOnlyData` (`BaseColor`, `Metallic`, ..., `WorldPositionOffset`, `Displacement`, `ClearCoat`, `PixelDepthOffset`, `CustomizedUVs[8]`, `FrontMaterial`) | `MATH/Material.h:325-440` |
| Пин с энумом | `FExpressionInput* UMaterial::GetExpressionInputForProperty(EMaterialProperty)` | `Material.h:1890` |
| Создать Node | `UMaterialEditingLibrary::CreateMaterialExpression(UMaterial*, TSubclassOf<UMaterialExpression>, int32 X, int32 Y)` | `MEL:634` |
| Узлы связи | `ConnectMaterialExpressions(From, FString OutName, To, FString InName)`, `ConnectMaterialProperty(From, OutName, EMaterialProperty)`; оба возврата **Буль, проверь** | `MEL:905-943` |
| Ссылка на C++ | `FExpressionInput::Connect(int32 OutputIndex, UMaterialExpression*)` | `Runtime/Engine/Public/MaterialExpressionIO.h:81` |
| Модель затенения | `UMaterial::SetShadingModel(EMaterialShadingModel)`; Поле является частным | `Material.h:1372` |
| Использование флагов | `UMaterial::SetUsageByFlag(EMaterialUsage, bool)`; читать `bUsedWith*` непосредственно является **Уменьшается в 5.8** | `Material.h:1567` |
| То же самое для инструментов | `UMaterialEditingLibrary::SetBaseMaterialUsage` (Рекомпиляция на каждом звонке) | `MEL:830` |
| Пользование услугами, новые | `SetMaterialUsageOverride(UMaterialInstanceConstant*, Usage, bOverride, bValue)` | `MEL:853` |
| рекомпилировать | `TArray<FString> RecompileMaterial(UMaterial*)` | `MEL:1035` |
| Статистика | `GetStatistics(UMaterialInterface*)` -> инструкция, `NumSamplers` | `MaterialEditingLibrary.h:20-53, 610` |
| Вещественные ценности | `SetMaterialInstanceScalar/Vector/Texture/StaticSwitchParameterValue`, затем `UpdateMaterialInstance` | `MaterialEditingLibrary.h:421-490` |

`MP_CustomData0` = ClearCoat пинать, `MP_CustomData1` = ClearCoatRoughness pin.

### рецепт

```cpp
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionTextureCoordinate.h"
#include "Materials/MaterialExpressionTextureObjectParameter.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "MaterialShared.h"
#include "AssetCompilingManager.h"
#include "ShaderCompiler.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Misc/PackageName.h"
#include "UObject/SavePackage.h"

template<class T> T* Node(UMaterial* M)
{ return CastChecked<T>(UMaterialEditingLibrary::CreateMaterialExpression(M, T::StaticClass())); }

UMaterial* OpenMaterial(const FString& PkgName)          // "/Game/Mat/M_Animal"
{
    const FString Name = FPackageName::GetShortName(PkgName);
    UMaterial* M = LoadObject<UMaterial>(nullptr, *(PkgName + TEXT(".") + Name), nullptr, LOAD_NoWarn | LOAD_Quiet);
    if (!M)
    {
        UPackage* P = CreatePackage(*PkgName);
        M = NewObject<UMaterial>(P, *Name, RF_Public | RF_Standalone);
        FAssetRegistryModule::AssetCreated(M);
    }
    M->PreEditChange(nullptr);
    // Copy first: see trap 1 below
    TArray<UMaterialExpression*> Old;
    for (UMaterialExpression* E : M->GetExpressions()) Old.Add(E);
    for (UMaterialExpression* E : Old) UMaterialEditingLibrary::DeleteMaterialExpression(M, E);
    return M;
}

UMaterialExpressionTextureObjectParameter* TexObj(UMaterial* M, FName Param, UTexture* Def)
{
    auto* T = Node<UMaterialExpressionTextureObjectParameter>(M);
    T->ParameterName = Param;
    T->Texture = Def;                 // must be non-null, and NOT a virtual texture
    T->AutoSetSampleType();
    return T;
}

struct FIn { FName Name; UMaterialExpression* From; int32 Out = 0; };

UMaterialExpressionCustom* Custom(UMaterial* M, const TCHAR* Desc, const TCHAR* Code,
    ECustomMaterialOutputType Ret, TArray<FIn> In, TArray<TPair<FName, ECustomMaterialOutputType>> Outs)
{
    auto* C = Node<UMaterialExpressionCustom>(M);
    C->Description = Desc;  C->Code = Code;  C->OutputType = Ret;
    C->ContainsClipInstruction = CMCI_No;                       // new in 5.8, avoids the text search
    C->IncludeFilePaths = { TEXT("/Project/DinoSurface.ush") };
    C->Inputs.Reset();                                          // the constructor adds one unnamed input
    for (const FIn& I : In)
    { FCustomInput& X = C->Inputs.AddDefaulted_GetRef(); X.InputName = I.Name; X.Input.Connect(I.Out, I.From); }
    for (const auto& O : Outs)
    { FCustomOutput& X = C->AdditionalOutputs.AddDefaulted_GetRef(); X.OutputName = O.Key; X.OutputType = O.Value; }
    C->RebuildOutputs();                                        // REQUIRED: fills Outputs[]
    return C;
}

void BuildAnimal(UTexture* Alb, UTexture* Nrm, UTexture* Orm)
{
    UMaterial* M = OpenMaterial(TEXT("/Game/Mat/M_Animal"));
    M->MaterialDomain = MD_Surface;  M->BlendMode = BLEND_Opaque;
    M->SetShadingModel(MSM_DefaultLit);
    M->bAutomaticallySetUsageInEditor = false;                  // fail loudly instead of hidden fixes
    M->SetUsageByFlag(MATUSAGE_SkeletalMesh, true);

    auto* UV = Node<UMaterialExpressionTextureCoordinate>(M);
    auto* Wet = Node<UMaterialExpressionScalarParameter>(M);
    Wet->ParameterName = TEXT("Wetness"); Wet->DefaultValue = 0.f;

    auto* C = Custom(M, TEXT("AnimalSurface"),
        TEXT("return DH_Animal(Parameters, UV, Wet, AlbT, NrmT, OrmT, OutNormal, OutRough, OutAO);"),
        CMOT_Float3,
        { {TEXT("UV"),UV}, {TEXT("Wet"),Wet}, {TEXT("AlbT"),TexObj(M,TEXT("Albedo"),Alb)},
          {TEXT("NrmT"),TexObj(M,TEXT("Normal"),Nrm)}, {TEXT("OrmT"),TexObj(M,TEXT("ORM"),Orm)} },
        { {TEXT("OutNormal"),CMOT_Float3}, {TEXT("OutRough"),CMOT_Float1}, {TEXT("OutAO"),CMOT_Float1} });

    UMaterialEditorOnlyData* D = M->GetEditorOnlyData();
    D->BaseColor.Connect(0, C);          // 0 = return value, 1.. = AdditionalOutputs in order
    D->Normal.Connect(1, C);
    D->Roughness.Connect(2, C);
    D->AmbientOcclusion.Connect(3, C);

    M->PostEditChange();                 // caches expression data, starts compiling
    M->MarkPackageDirty();
}

bool FinishAndCheck(UMaterial* M)        // process must have -AllowCommandletRendering
{
    FAssetCompilingManager::Get().FinishAllCompilation();       // textures too
    GShaderCompilingManager->FinishAllCompilation();
    const FMaterialResource* R = M->GetMaterialResource(GMaxRHIShaderPlatform);
    bool bOk = R && R->IsGameThreadShaderMapComplete() && R->GetCompileErrors().IsEmpty();
    if (R) for (const FString& E : R->GetCompileErrors())
        UE_LOG(LogTemp, Error, TEXT("MATERIAL %s: %s"), *M->GetName(), *E);
    return bOk;
}

bool SaveAsset(UObject* A)
{
    UPackage* P = A->GetOutermost();
    const FString File = FPackageName::LongPackageNameToFilename(P->GetName(), FPackageName::GetAssetPackageExtension());
    FSavePackageArgs Args; Args.TopLevelFlags = RF_Public | RF_Standalone;
    return UPackage::SavePackage(P, A, *File, Args);
}
```

Ловушки:
1. **`DeleteAllMaterialExpressions` ходит взгляд на массив выражения, в то время как он удаляет из этого массива** (`MEL:559-569`). Он может пропускать узлы или читать устаревшие записи. Скопируйте список сначала, как указано выше.
2. `RecompileMaterial` возвращает ошибки **Сразу после запуска асинхронного компилятора** (`MEL:1035-1059`). Он улавливает ошибки перевода узлов, **не HLSL Ошибки в пользовательских узлах**. Подожди, потом прочитай еще раз.
3. Все группы редактируют между одним `PreEditChange` и один `PostEditChange`.
4. `UMaterialEditorOnlyData::Refraction`, `Opacity` и т.д. ничего не делать, когда режим смешивания или затенение модели делает штифт неактивным.
5. Не позволять `bEnableNewHLSLGenerator` / `r.Material.Translator.EnableNew` (неисправность, "прототип", WIP", `MAT/MaterialShared.cpp:107`).

### Python откат
Плагин `PythonScriptPlugin` это **выключен по умолчанию**. Беги: `UnrealEditor-Cmd.exe Proj.uproject -run=pythonscript -script="C:/x/build.py" -AllowCommandletRendering -unattended`.

```python
import unreal
mel = unreal.MaterialEditingLibrary
at  = unreal.AssetToolsHelpers.get_asset_tools()
m = at.create_asset("M_Test", "/Game/Mat", unreal.Material, unreal.MaterialFactoryNew())
t = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -400, 0)
t.set_editor_property("parameter_name", "Albedo")
assert mel.connect_material_property(t, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
mel.set_base_material_usage(m, unreal.MaterialUsage.MATUSAGE_NANITE, True)
print(mel.recompile_material(m)); unreal.EditorAssetLibrary.save_loaded_asset(m)
```
`EditorAssetLibrary` нуждается в `EditorScriptingUtilities` плагин; `EditorAssetSubsystem` в UnrealEd выполняет ту же работу.
Слабое место: `FCustomInput`, `FCustomOutput` и `ECustomMaterialOutputType` не являются `BlueprintType` (`MATH/MaterialExpressionCustom.h:15-60`), Так что экспозиция `unreal.CustomInput` и т.д. зависит от оберток плагина по требованию **[U]**. Пользовательские узлы являются нашим основным инструментом, следовательно C++.

## 4. Пользовательские узлы и проект .ush

### картографирование `/Project`
Отдельный модуль малого времени выполнения, `"LoadingPhase": "PostConfigInit"` Глобальные шейдеры утверждают без этой фазы (`Runtime/RenderCore/Private/Shader.cpp:315`).

```cpp
// DinoShaders module. Build.cs: Core, RenderCore, Projects (+ Engine, RHI, Renderer if it has global shaders)
#include "ShaderCore.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
class FDinoShadersModule : public IModuleInterface
{ virtual void StartupModule() override
  { AddShaderSourceDirectoryMapping(TEXT("/Project"), FPaths::Combine(FPaths::ProjectDir(), TEXT("Shaders"))); } };
IMPLEMENT_MODULE(FDinoShadersModule, DinoShaders);
```
`AddShaderSourceDirectoryMapping` (`Runtime/RenderCore/Private/ShaderCore.cpp:4218`):
- Начинать надо с `/`, не должны заканчиваться `/`, нет точек; каталог должен существовать; он не должен содержать `Generated` подпапка; **Дважды повторяется одно и то же имя**;
- возвращается сразу в приготовленных сборках, поэтому модуль безопасен в упакованной игре `.ush` Файлы не передаются.

### Что может создать переводчик (`TR:14086-14405`)
- Функция `MaterialFloatN CustomExpressionK(FMaterialPixelParameters Parameters, inputs..., inout outputs...)`. На вершинной стадии тип является `FMaterialVertexParameters`. Узел, используемый на обоих этапах = переведенный дважды.
- Нет `return` в любом месте `Code` -> Текст завернут как `return <Code>;`. Несколько высказываний пишут `return` yourself.
- Все именованные входные данные должны быть подключены («недостающие входные данные»).
- Ввод текста `T` прибывает как `Texture2D T, SamplerState TSampler`.
- **Виртуальные текстуры не принимаются** ("«Плохой тип»; не являются статичными болтами.
- Мировое положение (LWC) Прибывает дважды: `float3 P` и `FWSVector3 LWCP`.
- Дополнительные выходы являются `inout`, инициализируется до 0.
- Включает испускаемый перед каждой функцией: запустите `.ush` с `#pragma once`.
- `AdditionalDefines` есть `#ifndef/#define` и **никогда не определяется**: Два узла в одном материале с одинаковым определением и разными значениями получают первое значение. Используйте входные данные или разные имена функций.
- Результаты пользовательского узла не имеют аналитических производных.

### Кэширование, когда .ush меняется
- Хэш каждого включенного файла является частью ключа шейдер-карты материала (`MAT/MaterialShared.cpp:817, 4725-4737`), И повар записывает это тоже (`MAT/MaterialShader.cpp:561`). **Новый процесс автоматически подбирает правки**; Никакого возврата активов, нет DDC wipe.
- Содержимое файлов кэшируется внутри процесса. После редактирования с помощью редактора: консоль `recompileshaders changed`, или `FlushShaderFileCache()` (`Runtime/RenderCore/Public/ShaderCore.h:1565`) затем `PreEditChange/PostEditChange`.
- Неправильный путь включает в себя только **Предупреждение** ("Экспрессия включает в себя путь файла «...» является недействительной, удаляя из кэшированных данных", `MAT/MaterialCachedData.cpp:932-960`). Затем он также выпадает из хэша. Относитесь к этой линии как к ошибке.
- Один общий `.ush` перекомпилирует каждый материал, который включает его: `DinoCommon.ush` (stable), `DinoSurface.ush`, `DinoFoliage.ush`, `DinoWater.ush`.

### Отбор проб
- `ESamplerSourceMode` (`Runtime/Engine/Classes/Engine/EngineTypes.h:283`): `SSM_FromTextureAsset` Использование слота на текстуру; `SSM_Wrap_WorldGroupSettings` / `SSM_Clamp_WorldGroupSettings` не. **`UMaterialExpressionTextureSample` Дефолты к первому**: всегда устанавливается `SamplerSource`.
- Предел составляет 16 регистров сэмплеров в SM6 без связок; Windows SM6 имеет `BindlessConfiguration=RayTracing`, Растр не является безсвязным (`../Config/Windows/BaseWindowsEngine.ini:54-55`). неиспользованный `TSampler` Аргументы, как ожидается, будут устранены DXC **[U]**; проверить `GetStatistics().NumSamplers`.
- в HLSL: `View.MaterialTextureBilinearWrapedSampler` (Ошибка вполне реальна и `View.MaterialTextureBilinearClampedSampler` (`Runtime/Engine/Public/SceneView.h:1161-1163`). Они несут в себе анизотропию Всемирной текстурной группы и TSR необъективность (`Runtime/Renderer/Private/SceneRendering.cpp:1817-1870`).
- `SampleGrad`: является ли выборщик LOD Предвзятость применима к аппаратному обеспечению API поведение; градиенты шкалы двигателя `View.MaterialTextureDerivativeMultiply` только в том случае, если он использует собственный образец актива (`TR:7362-7420`). **С общими семплерами не размножаются.**

### Производные и Nanite
- Nanite Затенение вычисляется с пикселями, переделанными в 2x2 квада, поэтому `ddx/ddy/Sample` работа (`SH MaterialTemplate.ush:163-175`). Но если байт-код не содержит производных op, Nanite bins одиночные пиксели вместо квадроциклов (`SH Nanite/NaniteShadeBinning.usf:828-838, 968`): Дешевле на листве и небольших треугольниках.
- **Raster Pass (в маске), PDO, вытеснение) с производными операциями вытесняется из растеризатора программного обеспечения** (`SH Nanite/NaniteRasterBinning.usf:419-423`). Для густой листвы, которая является дорогостоящей, маска непрозрачности и смещения должны быть отобраны с явными градиентами или уровнем.
- в Nanite проходы `Parameters.TexCoords_DDX[i]`, `TexCoords_DDY[i]`, `WorldPosition_DDX/_DDY` заполняются аналитически (`SH Nanite/NaniteVertexFactory.ush:851-871`). В обычных пропусках их нет:

```hlsl
// Shaders/DinoCommon.ush
#pragma once
struct FDHGrad { float2 X; float2 Y; };
FDHGrad DH_UVGrad(FMaterialPixelParameters P, float2 UV, float2 Scale)   // UV = texcoord 0 * Scale
{
    FDHGrad G;
#if IS_NANITE_PASS && NUM_TEX_COORD_INTERPOLATORS > 0
    G.X = P.TexCoords_DDX[0] * Scale;  G.Y = P.TexCoords_DDY[0] * Scale;
#else
    G.X = DDX(UV);  G.Y = DDY(UV);          // Common.ush:828, safe in ray tracing
#endif
    return G;
}
#define DH_WRAP  View.MaterialTextureBilinearWrapedSampler
#define DH_CLAMP View.MaterialTextureBilinearClampedSampler
float4 DH_Tex(Texture2D T, float2 UV, FDHGrad G)  { return T.SampleGrad(DH_WRAP, UV, G.X, G.Y); }
float3 DH_Nrm(Texture2D T, float2 UV, FDHGrad G)  { return UnpackNormalMap(T.SampleGrad(DH_WRAP, UV, G.X, G.Y)).xyz; }
```
```hlsl
// Shaders/DinoSurface.ush, matches the recipe in section 3
#pragma once
#include "/Project/DinoCommon.ush"
float3 DH_Animal(FMaterialPixelParameters P, float2 UV, float Wet, Texture2D AlbT, Texture2D NrmT, Texture2D OrmT,
                 inout float3 OutNormal, inout float OutRough, inout float OutAO)
{
    FDHGrad G = DH_UVGrad(P, UV, float2(1, 1));
    float3 Orm = DH_Tex(OrmT, UV, G).rgb;                   // R = AO, G = roughness, B = metallic
    OutNormal = DH_Nrm(NrmT, UV, G);
    OutRough  = lerp(Orm.g, 0.12, Wet * 0.8);
    OutAO     = Orm.r;
    return DH_Tex(AlbT, UV, G).rgb * lerp(1.0, 0.6, Wet);
}
```
- Материал нуждается в TextureCoordinate Узел, иначе `NUM_TEX_COORD_INTERPOLATORS` равняется 0.
- Внутри ветвей всегда используется `SampleGrad`/`SampleLevel`, никогда `Sample`.
- Стадия Вертекса (WPO): только `Texture2DSampleLevel`. The DDX/DDY Узлы - это только пиксели.
- Текстурно-объектные входы пропускают проверку типа сэмплера. **BC5 Нормальные потребности `UnpackNormalMap` рукой** (`SH Common.ush:1698`). Декодирование sRGB выполняется аппаратным обеспечением из флага текстуры.

### Данные, которым нужен графовый узел
Некоторые данные существуют только тогда, когда переводчик увидел узел; вызов геттера из HLSL компилирует и возвращает по умолчанию. Всегда подавайте их через реальные узлы в входы:

| Данные | Узел | Что включает узел |
|---|---|---|
| Индивидуальные пользовательские данные | `UMaterialExpressionPerInstanceCustomData` (`DataIndex`, `ConstDefaultValue`), `...3Vector` | `USES_PER_INSTANCE_CUSTOM_DATA`, и **Только если `MATUSAGE_InstancedStaticMeshes`** (`TR:14827`) |
| случайный | `UMaterialExpressionPerInstanceRandom` | `NEEDS_PER_INSTANCE_RANDOM_PS` |
| Вертексный цвет | `UMaterialExpressionVertexColor` | `INTERPOLATE_VERTEX_COLOR` |
| Мировое положение без WPO | `UMaterialExpressionWorldPosition`, `WPT_ExcludeAllShaderOffsets` | `NEEDS_WORLD_POSITION_EXCLUDING_SHADER_OFFSETS` |
| Время | `UMaterialExpressionTime` | предыдущее время прохождения скорости |
| Текстуры сцены | `UMaterialExpressionSceneTexture` | Обязательная структура сцены |

## 5. Nanite: WPO, маски, смещения, PDO

Поддерживается: domain Surface; blend Opaque/Masked (`r.Nanite.AllowTranslucency` по умолчанию 0, "Тяжелый WIP"); любой модели, кроме SingleLayerWater (`Runtime/Engine/Private/Rendering/NaniteResources.cpp:3390-3410`). В одном неподдерживаемом разделе аудит материалов отмечен как ошибка.

- **Программируемый растр** (Дополнительная стоимость и растровая корзина на материал) запускается WPO, в маске, PDO, вытеснение, выход от первого лица или настраиваемые УФ-излучения вместе с masked/PDO (`Runtime/Engine/Public/NaniteSceneProxy.h:266-278`). `TwoSided` В одиночку это не срабатывает **непрозрачные смоделированные листья** Маскированные карты.
- **WPO**: набор `MaxWorldPositionOffsetDisplacement` (см. 0 = отсутствие зажима **и без расширения границ выбраковки** (`Material.h:1210-1220`); Затем ветер появляется на краях экрана. Ограничение по расстоянию `UStaticMeshComponent::SetWorldPositionOffsetDisableDistance(int32)`. Держите `bAlwaysEvaluateWorldPositionOffset=false`.
- **Вектор движения**: WPO переводится второй раз для предыдущего кадра, где узел времени становится `View.PrevFrameGameTime` (`TR:5274-5295`, `TR:1665`). **Никогда не читайте `View.GameTime` внутри WPO пользовательский узел**: объект получает нулевую скорость и мазки. `bIgnorePause=false` = Время игры, которое следует за фиксированным шагом записи.
- MPC значения не имеют версии предыдущего кадра. Не умножайте время на изменение MPC скорость (фазовые скачки). Интегрировать ветровую фазу на CPU и пройти фазу + предыдущую фазу, выбранную с `UMaterialExpressionPreviousFrameSwitch`.
- **перемещение**: `bEnableTessellation=1` + `Displacement` штырь (0,1)) + `DisplacementScaling` (`Magnitude` 4 см, `Center` 0.5. На расстояние: `bEnableDisplacementFade=1` + `DisplacementFadeRange` (`StartSizePixels` > `EndSizePixels`). `r.Nanite.Tessellation` по умолчанию **1** в 5.8, `r.Nanite.DicingRate` 2 (`Runtime/Renderer/Private/Nanite/NaniteCullRaster.cpp:93-152`). Старого пер-проектного "разрешающего" переключателя не нашлось. В доменном шейдере градиенты текскорда заменяются безтрещинными, поэтому используйте `DH_UVGrad`. текстура: `TC_Alpha` (BC4, как советует инструментарий enum.
- **Данные по странам**: ISM/HISM `SetNumCustomDataFloats(int32)`, `SetCustomDataValue(Instance, Index, Value, bMarkDirty)`, `SetCustomData(...)`, `InstancingRandomSeed`. Pixel-stage читает работу с Nanite и GPU Сцена; для остальных пропустите значение через интерполятор.
- **Примитивные примитивные данные**: 36 Поплавков (`Runtime/Engine/Public/SceneTypes.h:38`). Узел параметра: `bUseCustomPrimitiveData=true`, `PrimitiveDataIndex=n`. Время бега: `UPrimitiveComponent::SetCustomPrimitiveDataFloat/Vector4`. **Лучший канал для данных на животных** (влажность, кровь, оттенок, возраст: нет динамического примера, нет дополнительного затенения.
- **Интерполатор Vertex**: `UMaterialExpressionVertexInterpolator` (`Input`), Только пиксельная стадия, максимум 16 скаляров, включая УФ (`TR:1846-1860`).
- **PDO** Хорошо для rock/ground контактные смеси, но делает растр программируемым. Избегайте листвы.

## 6. Использование флагов

Настроить `SetUsageByFlag` Перед тем, как один `PostEditChange`. `MATUSAGE_StaticMesh` по умолчанию.

| Материал | Флаги (`MATUSAGE_`) |
|---|---|
| Деревья, трава, камни (Nanite + случаи) | `Nanite`, `InstancedStaticMeshes`; `Voxels` Если сетка имеет Nanite воксел LODs |
| Территория | `Nanite`, смотреть landscape.md |
| Динозавры | `SkeletalMesh`; `MorphTargets` если используется; `MeshDeformer` с деформирующим графом; `Nanite` если Nanite скинувшийся; `InstancedSkinnedMesh` Например, толпы; `Clothing` если используется |
| Винтовка, руки | `SkeletalMesh` |
| Спрайты / ленты / частицы сетки | `NiagaraSprites`, `NiagaraRibbons`, `NiagaraMeshParticles` |
| Речные линии | `SplineMesh` |
| Декалы, почтовый процесс, UI | ни одного |

Enum: `MATH/MaterialInterface.h:76-135`. Отсутствующий флаг: в редакторе он устанавливается и перекомпилируется при первом использовании `bAutomaticallySetUsageInEditor`; В игре The Log Says `missing usage flag ...! Default Material will be used in game` (`Material.cpp:1873-1965`). Каждый флаг умножает количество шейдеров, поэтому не тикайте все. Новый в 5,8: экземпляры могут переопределять флаги.

## 7. Подповерхностный профиль, набор параметров

```cpp
#include "Engine/SubsurfaceProfile.h"
USubsurfaceProfile* SP = NewObject<USubsurfaceProfile>(Pkg, TEXT("SSP_Dino"), RF_Public | RF_Standalone);
SP->Settings.bEnableBurley = true;               // struct default is false
SP->Settings.SurfaceAlbedo = FLinearColor(0.45f, 0.33f, 0.24f);     // [U] art values
SP->Settings.MeanFreePathColor = FLinearColor(1.f, 0.35f, 0.2f);
SP->Settings.MeanFreePathDistance = 0.6f;        // cm
SP->Settings.Roughness0 = 0.8f; SP->Settings.Roughness1 = 1.3f; SP->Settings.LobeMix = 0.8f;
SP->PostEditChange();
M->SetShadingModel(MSM_SubsurfaceProfile);  M->SubsurfaceProfile = SP;   // instances: bOverrideSubsurfaceProfile
```
структура: `Runtime/Engine/Classes/Engine/SubsurfaceProfile.h:27-170`; Максимально 256 профилей; `WorldUnitScale` Дефолт 0.1. Дефолты `r.SSS.HalfRes=1` и `r.SSS.HalfRes.ForceSeparable=1` Дайте дешевый фильтр; для записи установите оба до 0. Профиль не предназначен для изменения во время выполнения.

**Сбор материалов по параметрам**
```cpp
UMaterialParameterCollection* C = /* load, or NewObject(Pkg, Name, RF_Public|RF_Standalone) */;
C->PreEditChange(nullptr);                       // stores the old size
FCollectionVectorParameter V; V.ParameterName = TEXT("Wind"); V.DefaultValue = FLinearColor(1,0,0,0.3f);
C->VectorParameters.Add(V);                      // ScalarParameters: FCollectionScalarParameter
C->PostEditChange();                             // rebuilds the uniform buffer layout

auto* P = Node<UMaterialExpressionCollectionParameter>(M);
P->Collection = C;  P->ParameterName = TEXT("Wind");
P->ParameterId = C->GetParameterId(TEXT("Wind"));     // compile uses the GUID, not the name
```
Время бега: `World->GetParameterCollectionInstance(C)->SetVectorParameterValue(Name, Value)`.
- Сеттеры отмечают грязный; одна загрузка однородного буфера на коллекцию на кадр (`r.DeferUpdateRenderStates` 1. Десятки значений, каждый кадр дешев.
- **Не более 2 коллекций на материал** (`Runtime/Engine/Public/ParameterCollection.h:18`). Используйте один: `MPC_World` (ветер, фазы ветра, весы сезона, влажность, снег, солнце, происхождение окна, положение игрока).
- Настройка `ParameterId` от руки; в противном случае "CollectionParameter Недействительный параметр".
- Никогда не удаляйте и не воссоздавайте коллекцию: новые GUID ломают каждый сохраненный материал (`PostLoad` Найдено название по GUID). Загрузите и добавьте. Запасные векторы сейчас, так как изменение размера перекомпилирует всех пользователей.

## 8. Декалы, почтовый процесс, рендеринг целей

**Следы и кровь на земле (DBuffer))**: `MD_DeferredDecal`, `BLEND_Translucent`, подключаться только BaseColor / Нормальность / Грубость / Непрозрачность. Подключенные булавки решают, что написано (`Runtime/Renderer/Private/DecalRenderingCommon.cpp:101-133`).
- С DBuffer модуль становится прозрачным; AlphaComposite никогда не пишет нормальных; Эмиссивный бежит как отдельная более поздняя стадия.
- Кровь: темно-красный BaseColor + Низкая грубость, отсутствие эмиссивности. След: Нормальная + грубость + небольшое затемнение. Декаль не может вытеснить: используйте карту трамплина для реальной глубины в грязи и снегу.
- Каждый непрозрачный материал платит 3 образца DBuffer по умолчанию (`MDR_ColorNormalRoughness`). Настройка `MaterialDecalResponse = MDR_None` на листьях, траве и животных.
- `UDecalComponent`: `DecalSize`, `SetDecalMaterial`, `SetFadeScreenSize`, `SetFadeOut(StartDelay, Duration, bDestroyOwner)`, `SetSortOrder`, `SetDecalColor` (читать с помощью DecalColor Объедините их; разделите один материал и варьируйте `DecalColor`.
- Проект Декаль из мирового пространства и **Скольжение на движущемся животном**. Раны: 4-8 точек попадания в контрольную позу, отправленные в качестве пользовательских примитивных данных, по сравнению с исходными данными `UMaterialExpressionPreSkinnedPosition` (Вертикальная стадия, через интерполятор `bReceivesDecals=false` на животных.

**Post process + трафарет**: `MD_PostProcess`, `MSM_Unlit` (LIT - ошибка, выход `EmissiveColor`.
- сетка: `SetRenderCustomDepth(true)`, `SetCustomDepthStencilValue(n)`; иньи `r.CustomDepth=3`.
- Читать: `UMaterialExpressionSceneTexture`, `SceneTextureId = PPI_CustomStencil / PPI_CustomDepth / PPI_PostProcessInput0`.
- Аппаратный тест трафарета: `bEnableStencilTest`, `StencilCompare`, `StencilRefValue` (`Material.h:1168-1178`), Дешевле для небольших районов.
- `BlendableLocation`: `BL_SceneColorAfterTonemapping` является дефолтом; использование `BL_SceneColorBeforeBloom` Для линзовых эффектов в HDR, `BL_SceneColorBeforeDOF` для работы с пикселями до TSR. Названия `BL_BeforeTonemapping`, `BL_AfterTonemapping` обесценивается.
- Прикрепить: `PostProcessSettings.AddBlendable(MID, 1.f)` (`Runtime/Engine/Classes/Engine/Scene.h:2639`).

**Динамические экземпляры**: `UMaterialInstanceDynamic::Create(Parent, Outer)`. Для значений per-frame кэшировать индекс: `InitializeScalarParameterAndGetIndex` + `SetScalarParameterByIndex` (То же самое для вектора. Только параметры; никаких статических переключателей.

**Карта Бродяги**
```cpp
UTextureRenderTarget2D* RT = NewObject<UTextureRenderTarget2D>(this);
RT->RenderTargetFormat = RTF_RGBA16f;  RT->ClearColor = FLinearColor::Black;
RT->AddressX = TA_Clamp; RT->AddressY = TA_Clamp;
RT->InitAutoFormat(1024, 1024);  RT->UpdateResourceImmediate(true);
UKismetRenderingLibrary::DrawMaterialToRenderTarget(this, RT_B, StepMID);   // StepMID reads RT_A
Swap(RT_A, RT_B);
```
- **Пропуск не может прочитать цель, которую он пишет**: Две мишени, поменяны. Ступенчатый материал прокручивает окно целыми текселями, распадается и штампами N футов от векторных параметров.
- `DrawMaterialToRenderTarget` Настройка холста и смывов на каждом вызове (`Runtime/Engine/Private/KismetRenderingLibrary.cpp`). Один звонок на цель за кадр: `BeginDrawCanvasToRenderTarget` / `K2_DrawMaterial` / `EndDrawCanvasToRenderTarget`, или тендерный.
- Он блокируется на `EnsureIsComplete()` первый раз в необработанных пробежках: разогреть его на старте уровня `FApp::CanEverRender()` ложный.
- Шаг материал: `MD_Surface` + `MSM_Unlit` + Непрозрачный, ценность в `EmissiveColor`. Негативные ценности нужны `bAllowNegativeEmissiveColor`.
- Потребители читают позицию мира: UV из MPC Происхождение окон; `SampleLevel` в WPO; `DH_CLAMP`; Увядать на границе окон.
- Вода рябит: water.md Рекомендует компьютерный шейдер; пинг-понг выше является запасным вариантом.
- Чтение мишени обратно на CPU Держите ларьки CPU Копия отпечатков для AI.

**Вода**: `MSM_SingleLayerWater`, непрозрачная или маскированная, единственная затеняющая модель, **должен быть** содержать `UMaterialExpressionSingleLayerWaterMaterialOutput` (`ScatteringCoefficients`, `AbsorptionCoefficients` в 1/cm, `PhaseG`, `ColorScaleBehindWater`). Только CustomDepth и CustomStencil может быть прочитано через SceneTexture Подробности: water.md.

## 9. Текстуры

Прямое создание в C++ предпочтительнее импортеров: нет обмена, нет имен эвристики, точные настройки.

```cpp
FImage Img;  if (!FImageUtils::LoadImage(*File, Img)) return nullptr;          // ImageUtils.h:97
UTexture2D* T = /* load existing, or */ NewObject<UTexture2D>(Pkg, *Name, RF_Public | RF_Standalone);
T->PreEditChange(nullptr);
T->Source.Init(Img);                               // does not set SRGB
T->SetModernSettingsForNewOrChangedTexture();
T->CompressionSettings = TC_Normalmap;  T->SRGB = false;
T->LODGroup = TEXTUREGROUP_WorldNormalMap;
T->bFlipGreenChannel = bSourceIsOpenGL;            // Blender bakes OpenGL (+Y); UE expects DirectX [U convention]
T->VirtualTextureStreaming = false;
T->MaxTextureSize = 0;                             // 0 = no limit
T->PostEditChange();
```

| Контент | Сжатие | sRGB | Тип сэмплера узла |
|---|---|---|---|
| Альбедо, непрозрачный | `TC_Default` (БК1 или `TC_BC7` Активы для героев | да | цвет |
| Альбедо + альфа | `TC_BC7` | да | цвет |
| Нормальный | `TC_Normalmap` (BC5) | нет | Нормальный |
| ORM, маски | `TC_Masks` (BC1/BC3) или `TC_BC7` | нет | Маски / Линейный цвет |
| Одна маска, высота, смещение | `TC_Alpha` (BC4, читать далее **красный**) | нет | Альфа |
| Данные (сплат, поток)) | `TC_BC7` или `TC_HDR`, `TMGS_NoMipmaps` если точно | нет | Линейный цвет |

- Тип сэмплера должен соответствовать текстуре (`MATH/MaterialExpressionUtils.cpp:14-79`), «Sampler type is X, should be Y» (англ.) (недоступная ссылка) `AutoSetSampleType()`.
- `TC_Alpha`, `TC_Normalmap`, `TC_Masks` и HDR sRGB скачать (`Runtime/Engine/Private/Texture.cpp`, `ValidateSettingsAfterImportOrEdit`).
- **Листва в маске**: `bDoScaleMipsForAlphaCoverage=true`, `AlphaCoverageThresholds=(0,0,0,0.5)`, В противном случае оставляет тонкий на расстоянии.
- **Спекулярное мерцание**: `SetCompositeTexture(NormalMap)` + `CompositeTextureMode = CTM_NormalRoughnessToGreen` на ORM текстура (шероховатость в зеленом цвете)).
- Ограничение размера 16384 для обычных текстур; выше этого оно становится виртуальным, когда VT Использует возможности двух, иначе нет потоковой передачи.
- 12 GB Бюджетное руководство **[U]**: земля и кора 2К, животные-герои 4К, карты 2К, винтовка 4К.
- **Виртуальные текстуры: оставьте.** Они не могут войти в пользовательский узел и нуждаются в соответствующих типах сэмплеров. Обычная потоковая передача микросхем достаточно для одной карты. Обратная связь для одной огромной уникальной текстуры местности: `r.VirtualTextures=True` простой TextureSample узлы с `SAMPLERTYPE_Virtual*`.
- Маршрут импортера: `UAssetImportTask` (`Filename`, `DestinationPath`, `DestinationName`, `bAutomated`, `bReplaceExisting`, `bSave`, `bAsync=false`) + `IAssetTools::ImportAssetTasks`. Обмен используется, если только `Factory` установлен (`Developer/AssetTools/Private/AssetTools.cpp:3564-3570`); набор `Factory = UTextureFactory` Для предсказуемого пути. Исправьте настройки после импорта в любом случае.
- Перед тем, как читать текстуру: `T->BlockOnAnyAsyncChange()`.

## 10. Найти ошибки шейдера без головы

`FApp::CanEverRender()` Ложь в коммандос без `-AllowCommandletRendering` (`Runtime/Core/Public/Misc/App.h:400-408`), и `CacheResourceShadersForRendering` Тогда ничего не делать (`Material.cpp:2606`).

**А. Внутри нашего строителя (наилучший))**
```
UnrealEditor-Cmd.exe Game.uproject -run=DinoBuildMaterials -AllowCommandletRendering -unattended -nosplash -nopause -stdout -FullStdOutLogOutput
```
Потом `FinishAndCheck` Из раздела 3; **Возврат ненулевого кода из `Main` при любой ошибке**. Нужны GPU и DX12 SM6, так что `GMaxRHIShaderPlatform` Это реальная платформа.

**Б. Нет GPU, похожий на повара**
```
UnrealEditor-Cmd.exe Game.uproject -run=CompileShadersTestBed -materials=/Game/Mat/M_A.M_A+/Game/Mat/M_B.M_B -ExcludeGlobalShaders -ExcludeDefaultMaterials -targetplatform=Windows
```
`-all` Проверить каждый материал (`Editor/UnrealEd/Private/Commandlets/CompileShadersTestBedCommandlet.cpp`). **Всегда возвращается 0**: компилирует все перестановки для установленных флагов использования, поэтому он медленный, но ловит вершинные фабрики, которые A, возможно, не были нужны.

Логические линии (все они являются **Предупреждения** По умолчанию, а не ошибки):

| Категория | Текст | Значение |
|---|---|---|
| `LogShaderCompilers` | `Failed to compile Material <name> for platform PCD3D_SM6, Default Material will be used in game.` + HLSL ошибки | ошибка в HLSL (`ShaderCompiler.cpp:2306-2315`) |
| `LogMaterial` | `Failed to compile Material for platform ...` + `(Node X) ...` | graph/translation ошибка (`Material.cpp:2719-2763`) |
| `LogMaterial` | `missing usage flag` | Раздел 6 |
| `LogMaterial` | `Expression include file path` | неправильное включение |

- `r.MaterialLogErrorOnFailure=1` Превращает второе в ошибку.
- Греп: `Failed to compile Material|missing usage flag|Expression include file path|Sampler type is|error X[0-9]+`.
- `r.DumpShaderDebugInfo` По умолчанию on-error (`ShaderCompiler.cpp:323`): Созданный источник находится в `Saved/ShaderDebugInfo`.
- Предупреждения скрываются, если они не `r.ShaderDevelopmentMode=1` (поместить его в `[ConsoleVariables]` Он также может запросить повторную проверку на ошибку; сохранить `-unattended`.
- Неудачный материал сохраняется без жалоб и отображается как дефолт checker/grey material.

## 11. Порядок работы

1. IS из раздела 2, `DinoShaders` модуль, однострочный `.ush`, Один тестовый материал через путь А. Разбейте `.ush` специально и подтвердить, что код выхода ненулевой.
2. `MPC_World` с запасными векторами.
3. Конструктор текстур.
4. мастера: `M_Surface` (камень, кора, реквизит), `M_Foliage`, `M_Terrain`, `M_Animal`, `M_Rifle`, `M_Water`, `M_Decal`, `M_Sky`, частицы, `M_PP_*`. Все остальное – это пример.
5. После каждого мастера: путь А, кадр в игре, затем `GetStatistics` для выборщиков и подсчета инструкций.

Непроверенный и достойный раннего теста: сэмплер стриптиз, `SampleGrad` Щедрость с общими сэмплерами под TSR, анизотропия на Nanite, Модель волос против листвы на перьях, Python Доступ к пользовательским структурам узлов.
