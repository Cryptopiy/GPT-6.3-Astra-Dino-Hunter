> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](landscape.md).

# Пейзаж из командлета, Nanite + вытеснение, использование во время выполнения (UE 5.8.2)

Источник: Только чтение; **Здесь ничего не было собрано или запущено**. `[UNVERIFIED]` = Вычисляется, оценивается или нуждается в тесте.
Префиксы пути: `LS/` = `Engine/Source/Runtime/Landscape/`, `RT/` = `Engine/Source/Runtime/`, `ED/` = `Engine/Source/Editor/`, `SH/` = `Engine/Shaders/`.

## 1. Рекомендация

- Один `ALandscape` в **Немировой раздел** map. **4065 x 4065** образцы, 1 м интервал, компонент = 2x2 подразделы 127 квадов (254 квадов), 16x16 = 256 компонентов, 4064 м сторона.
- Создайте его вместе с `ALandscapeProxy::Import`, строить с `ULandscapeSubsystem::BuildNanite`, Сохранить с помощью `GEditor->SavePackage`.
- Никаких слоев краски. Материал пробует наши собственные, выровненные по всему миру текстуры сплит.
- После этого Nanite строить, **переопределить все Nanite Материальные слоты с одним единственным материалом** (В противном случае 256 экземпляров материалов на каждый компонент становятся до 256 отдельными Nanite raster/shading когда смещение происходит.
- Footprints/snow: постоянный `UTextureRenderTarget2D` актив, на который ссылается материал + scalar/vector Данные в Сборнике Параметров Материала. Не используйте ландшафт MID API; не дойдет до него Nanite mesh.
- Корабль свой собственный `uint16` высотный массив для всех gameplay/AI/scatter Сохраняйте столкновение на высоте двигателя для физики и следов.
- собственный C++ разбросаны с помощью сеток, а не `ULandscapeGrassType`. Нет RVT Сначала нет навмеш, нет статического освещения. Избегайте Mesh Terrain.
- Порядок возврата (a)) `NaniteLODIndex = 1` (2 m Nanite сетка, столкновение 1 м), если Nanite Для сборки используется слишком много памяти (b)) `r.Nanite.Tessellation 0` (только с нормальной картой; (с)) `bEnableNanite=false`, классический LOD ландшафт (без смещения)).

## 2. Разрешение и масштабы

Действительные значения: `NumSubsections` 1 или 2; `SubsectionSizeQuads` 7/15/31/63/127/255 (`LS/Private/LandscapeConfigHelper.cpp:24-25`).
Размер = `Components * NumSubsections * SubsectionSizeQuads + 1`. `Import` бесшумно усеченный размер, который не подходит (целое деление), `LS/Private/LandscapeEdit.cpp:3151`), Так что проверьте сами.

| версты | Подраздел x NUM | Компоненты | Nanite сетки (по 64 компаса)) | Замечание |
|---|---|---|---|---|
| **4065** | 127 x 2 | 16x16 = 256 | 4, ~ 8,3 М трис каждый | рекомендованный |
| 4033 | 63 x 2 | 32x32 = 1024 | 16 ~ 2 М трис каждый | 1024 MICs + коллизионные компы |
| 4081 | 255 x 2 | 8x8 = 64 | 1, ~33 М трис | Одна большая сетка; избегайте |
| 8129 | 127 x 2 | 32x32 = 1024 | 16 | 0,5 м, 132 М трис; бессмысленные, смещение снабжает субметровой детализацией |

Nanite сетка расщепляется: `NaniteComponentMaxSide = 8`, 64 компонента в сетке (`LS/Classes/LandscapeProxy.h:1089-1091`).

высота (`LS/Public/LandscapeDataAccess.h:13,30-38`): `WorldZ = ActorZ + (H - 32768) / 128 * ScaleZ` в см. Полный диапазон = `512 * ScaleZ` cm.

| ScaleZ | Дистанция | Шаг вперед |
|---|---|---|
| 100 | 512 m | 0,78 см |
| **200** | 1024 m | 1,56 см |
| 300 | 1536 m | 2,34 см |

`ScaleXY = 100` 1 м. Порядок рядов: `Data[Y * SizeX + X]`, +X = столбец, +Y = ряд. Место действия - угол: использование `(-203200, -203200, Z)` в центр.
16-разрядный шаг на мягких склонах виден при освещении через 8-разрядные нормальные карты высоты; используйте нашу собственную выровненную по миру нормальную текстуру, сделанную из поплавковой карты высоты `[UNVERIFIED visually]`.

## 3. API факты

`LS/Classes/LandscapeProxy.h:1418`, определение `LS/Private/LandscapeEdit.cpp:3123`:
```cpp
LANDSCAPE_API void Import(const FGuid& InGuid, int32 InMinX, int32 InMinY, int32 InMaxX, int32 InMaxY,
  int32 InNumSubsections, int32 InSubsectionSizeQuads, const TMap<FGuid, TArray<uint16>>& InImportHeightData,
  const TCHAR* const InHeightmapFileName, const TMap<FGuid, TArray<FLandscapeImportLayerInfo>>& InImportMaterialLayerInfos,
  ELandscapeImportAlphamapType InImportMaterialLayerType, const TArrayView<const struct FLandscapeLayer>& InImportLayers);
```
- Обе карты должны содержать ключ `FGuid()` (все ноль = "конечный слой", равный `Num()`; `InGuid` должен быть действительным. `FindChecked`/`check` в противном случае.
- `Import` сам устанавливает размеры компонентов и направляет, создает `ULandscapeInfo` (`CreateLandscapeInfo`), регистрирует компоненты и **Создает слой редактирования по умолчанию** Следовательно, слои редактирования всегда присутствуют в 5.8, но ручной шаг не требуется. `CanHaveLayersContent`/`bHasLayersContent` Обработка устарела.
- Высоты пишутся дважды: на окончательные карты высоты, включая микросхемы, норму и столкновение, и на слой редактирования по умолчанию. Окончательные данные действительны без каких-либо GPU merge.
- Она заканчивается `RequestLayersContentUpdateForceAll()`. Слияние происходит только если `FApp::CanEverRender()` (`LS/Private/LandscapeEditLayers.cpp:7045`), Никогда в простой коммандос.
- Настройка **перед** `Import`: материал, масштаб, Mips столкновения, `bEnableNanite`, навигационные и теневые флаги. Компоненты копируют экземпляры материалов и столкновения во время них.
- `bEnableNanite`, `NaniteLODIndex`, `NanitePositionPrecision` есть **защищенный** (`LandscapeProxy.h:459-521`) и `ALandscape` не дает возможности-Nanite Настройщик. Установите их по отражению, как в рецепте. Экспорт `ALandscape::SetNanitePositionPrecision` пожары `PostEditChangeProperty`; Не нужно было раньше `Import`.
- UI ссылка на ту же последовательность: `ED/LandscapeEditor/Private/LandscapeEditorDetailCustomization_NewLandscape.cpp:1217-1245`.

Nanite:
- `ULandscapeSubsystem::BuildNanite(UE::Landscape::EBuildFlags, TArrayView<ALandscapeProxy*> = {})` (`LS/Public/LandscapeSubsystem.h:148`, cpp:1112). Блоки до завершения; потребности `GIsEditor` и не игровой мир `LS/Public/LandscapeEditTypes.h:69`.
- `UpdateNaniteRepresentation(const ITargetPlatform*)` (`LandscapeProxy.h:1521`) это **не** Синхронный вне повара. `UpdateNaniteRepresentationAsync` и `FinishAllNaniteBuildsInFlightNow` Они не экспортируются `BuildNaniteData`.
- `ALandscapeProxy::PreSave` (`LS/Private/Landscape.cpp:4265`) Также звонят `ULandscapeInfo::UpdateNanite` и ждет, поэтому экономия - это страховка. Обновленная сетка не перестраивается (хеш контента), `Landscape.cpp:607`).
- Сетка - это `UStaticMesh` удерживаемый `ULandscapeNaniteComponent` Спасенные в .umap.
- Принуждение к этому компоненту: `bEvaluateWorldPositionOffset=false`, `bVisibleInRayTracing=false` (`LS/Private/LandscapeNaniteComponent.cpp:145-152`). **WPO ничего не делать на Nanite landscape.**

## 4 Рецепт коммандос

Модуль редактора `Build.cs`: `Core, CoreUObject, Engine, UnrealEd, Landscape`, плюс `AssetRegistry` Если вы регистрируете активы, плагин не нужен. `LandscapeEditor` не требуется.

```cpp
// BuildLakeMapCommandlet.h
#pragma once
#include "Commandlets/Commandlet.h"
#include "BuildLakeMapCommandlet.generated.h"
UCLASS()
class UBuildLakeMapCommandlet : public UCommandlet
{
    GENERATED_BODY()
public:
    UBuildLakeMapCommandlet() { IsClient = false; IsServer = false; IsEditor = true; LogToConsole = true; }
    virtual int32 Main(const FString& Params) override;
};
```
```cpp
// BuildLakeMapCommandlet.cpp
#include "BuildLakeMapCommandlet.h"
#include "Editor.h"
#include "Engine/World.h"
#include "Factories/WorldFactory.h"
#include "GameFramework/WorldSettings.h"
#include "HAL/FileManager.h"
#include "Landscape.h"
#include "LandscapeEditLayer.h"
#include "LandscapeEditTypes.h"
#include "LandscapeInfo.h"
#include "LandscapeNaniteComponent.h"
#include "LandscapeSubsystem.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"
#include "UObject/UnrealType.h"

template <typename TProp, typename TVal>
static void SetProxyProp(ALandscapeProxy* Proxy, const TCHAR* Name, TVal Value)
{
    TProp* Prop = FindFProperty<TProp>(ALandscapeProxy::StaticClass(), Name);
    check(Prop);
    Prop->SetPropertyValue_InContainer(Proxy, Value);
}

int32 UBuildLakeMapCommandlet::Main(const FString& Params)
{
    constexpr int32 Sub = 127, Num = 2, Comps = 16;
    constexpr int32 Size = Comps * Num * Sub + 1;                       // 4065
    const TCHAR* PkgName = TEXT("/Game/Maps/Lake");

    // 1. heights: raw little-endian uint16, row-major
    FString RawPath;
    FParse::Value(*Params, TEXT("Height="), RawPath);
    TArray<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes, *RawPath) || Bytes.Num() != Size * Size * 2) { return 1; }
    TArray<uint16> Heights;
    Heights.SetNumUninitialized(Size * Size);
    FMemory::Memcpy(Heights.GetData(), Bytes.GetData(), Bytes.Num());

    // 2. new world. Delete the old file first: a half-loaded package cannot be saved over.
    const FString MapFile = FPackageName::LongPackageNameToFilename(PkgName, FPackageName::GetMapPackageExtension());
    IFileManager::Get().Delete(*MapFile, false, true, true);
    UPackage* Pkg = CreatePackage(PkgName);
    UWorldFactory* Factory = NewObject<UWorldFactory>();
    Factory->WorldType = EWorldType::Editor;
    Factory->bInformEngineOfWorld = true;
    Factory->bCreateWorldPartition = false;                             // default comes from project settings
    UWorld* World = CastChecked<UWorld>(Factory->FactoryCreateNew(
        UWorld::StaticClass(), Pkg, TEXT("Lake"), RF_Public | RF_Standalone, nullptr, GWarn));
    World->AddToRoot();
    GEditor->GetEditorWorldContext().SetCurrentWorld(World);
    GWorld = World;
    World->UpdateWorldComponents(true, true);
    World->GetWorldSettings()->bForceNoPrecomputedLighting = true;

    // 3. landscape
    UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Terrain/M_Terrain.M_Terrain"));
    if (!Mat) { return 2; }
    const FVector Scale(100.0, 100.0, 200.0);
    const FVector Loc(-0.5 * (Size - 1) * Scale.X, -0.5 * (Size - 1) * Scale.Y, 0.0);
    ALandscape* L = World->SpawnActor<ALandscape>(Loc, FRotator::ZeroRotator);
    L->SetActorRelativeScale3D(Scale);
    L->LandscapeMaterial = Mat;
    L->DefaultPhysMaterial = LoadObject<UPhysicalMaterial>(nullptr, TEXT("/Game/Terrain/PM_Soil.PM_Soil"));
    L->CollisionMipLevel = 0;                                           // 1 m heightfield
    L->SimpleCollisionMipLevel = 0;                                     // no second heightfield
    L->bUsedForNavigation = false;
    SetProxyProp<FBoolProperty>(L, TEXT("bEnableNanite"), true);         // these are protected members
    SetProxyProp<FIntProperty>(L, TEXT("NanitePositionPrecision"), 1);  // see section 8
    // SetProxyProp<FIntProperty>(L, TEXT("NaniteLODIndex"), 1);        // fallback: 2 m Nanite mesh

    TMap<FGuid, TArray<uint16>> HeightMap;
    HeightMap.Add(FGuid(), MoveTemp(Heights));
    TMap<FGuid, TArray<FLandscapeImportLayerInfo>> LayerMap;
    LayerMap.Add(FGuid(), TArray<FLandscapeImportLayerInfo>());         // no paint layers; key is mandatory
    L->Import(FGuid::NewGuid(), 0, 0, Size - 1, Size - 1, Num, Sub, HeightMap, TEXT(""),
              LayerMap, ELandscapeImportAlphamapType::Additive, TArrayView<const FLandscapeLayer>());

    // 4. Nanite, blocking
    World->GetSubsystem<ULandscapeSubsystem>()->BuildNanite(UE::Landscape::EBuildFlags::WriteFinalLog);
    if (!L->IsNaniteMeshUpToDate() || L->NaniteComponents.IsEmpty()) { return 3; }
    // 5. collapse 256 per-component MICs into one material (section 5)
    for (ULandscapeNaniteComponent* NC : L->NaniteComponents)
    {
        for (int32 i = 0; i < NC->GetNumMaterials(); ++i) { NC->SetMaterial(i, Mat); }
    }

    // 6. save
    Pkg->MarkPackageDirty();
    FSavePackageArgs Args;
    Args.TopLevelFlags = RF_Public | RF_Standalone;
    return GEditor->SavePackage(Pkg, World, *MapFile, Args) ? 0 : 4;
}
```
Беги:
```
UnrealEditor-Cmd.exe <proj>.uproject -run=BuildLakeMap -Height=<abs path>.r16 -unattended -nopause -nosplash -nullrhi
```
- `-nullrhi` Пропускает шейдерные компиляции, слияние редакт-слоя и сборки травяной карты; экспортируемая сетка поступает из микросхем источника текстуры. `[UNVERIFIED]`: Собственный Epic `UWorldPartitionLandscapeBuilder` заявляет, что он нуждается в (`ED/UnrealEd/Private/WorldPartition/WorldPartitionLandscapeBuilder.cpp:50`, "нуждается в рендере для генерации некоторых данных Nanite Сетка пустая или неправильная, заменить `-nullrhi` с `-AllowCommandletRendering` (`RT/Launch/Private/LaunchEngineLoop.cpp:2246`). Это сначала компилирует ландшафтные шейдеры и использует GPU.
- `UEditorLoadingAndSavingUtils::NewBlankMap` заряжает MainFrame UI модуль и `SaveMap` Можно открыть диалоги, избегайте обоих. `GEditor->NewMap()` работает в командлетах Epic, но дает безымянный пакет.
- Постройте карту с нуля каждый раз. `Import` Утверждает на ландшафте, который уже имеет компоненты.
- Память `[UNVERIFIED estimate]`: Треугольники 33 М — четыре параллельные `FMeshDescription`s может принимать десятки GB. Это PC имеет 64 GB и делится. дроссельная заслонка `landscape.Nanite.MaxSimultaneousMultithreadBuilds` это **не является эффективным**: Официантный звонок комментируется (`LandscapeNaniteComponent.cpp:273`). Настройка `landscape.NaniteExportCacheMaxQuadCount=0` Пропустить написание мульти-GB сетки в сетку DDC. В противном случае использовать `NaniteLODIndex=1`.

## 5. Материал без красочных слоев

- Обычная поверхность, непрозрачная `UMaterial`, Никаких узлов ландшафтного слоя UV = `(AbsoluteWorldPosition.xy - Origin) / 406400`. `bUsedWithNanite = true` (`RT/Engine/Public/Materials/Material.h:863`).
- Двигатель всегда создает комбинацию MIC и один MIC на каждый компонент, установка `Heightmap`/`Weightmap` параметры (`LandscapeEdit.cpp:583, 660+`). Они являются материалами слота статической сетки.
- При смещении растровый материал является собственным материалом слота (`RT/Engine/Private/Rendering/NaniteResources.cpp:738-744`), Растровые трубопроводы равны только в том случае, если материальный указатель прокси равен (`RT/Renderer/Private/Nanite/NaniteShared.h:770`). Следовательно, петля переопределения: `OverrideMaterials` на компоненте отдельно от статических материалов сетки, которые переписывает ландшафтный код. Механизм считывания в источнике; экономия `[UNVERIFIED]`, проверять `stat NaniteStats` / `ProfileGPU`.
- Ограничение: переопределяемый материал не должен использоваться `LandscapeLayer*` или узлы маски видимости.
- Скрытые классические компоненты по-прежнему существуют и используют MIC для Lumen Карты, трассировка лучей и RVT.

Параметры времени выполнения:
- `SetLandscapeMaterialScalarParameterValue` и т.д. (`LandscapeProxy.h:1044-1052`) Действовать только тогда, когда `bUseDynamicMaterialInstance`, и только на MID классических компонентов (`LS/Private/LandscapeBlueprintSupport.cpp:47`). The Nanite Сетка не трогается.
- Используйте **MPC** для снега, влажности, сезона. В 5,8 он содержит только скаляры и векторы, без текстур.
- Ссылка textures/render Если своп необходим во время выполнения, создайте его MID и звонить `SetMaterial` На каждой слоте каждого `NaniteComponents[i]`; также придать классическим компонентам соответствующий вид, или Lumen Отскок будет отличаться.

Отверстия: Pass a `FLandscapeImportLayerInfo` с `LayerInfo = ALandscapeProxy::VisibilityLayer` (`LandscapeProxy.h:1002`) и `LayerData` (Размер * Размер байтов, 255 = отверстие). Nanite выпекает отверстие в сетку и столкновение отмечает его как отверстие. Компоненты с отверстиями переключаются на Маскировку или `LandscapeHoleMaterial`. Мы не нуждаемся ни в чем; спрячь любое отверстие пещеры с помощью скальных сеток.

Физические материалы: без слоев все возвращается `DefaultPhysMaterial`. Посмотреть Тип поверхности в нашем собственном CPU Копия карты сплита для шагов, следов и ударов. Альтернатива, `UMaterialExpressionLandscapePhysicalMaterialOutput`, нуждается в GPU Обратный и обратный отсчет времени сборки; пропустить его.

## 6. Nanite тесселяция и перемещение

Материал: `bEnableTessellation = true`; соединить `Displacement` (0..1); `DisplacementScaling.Magnitude/Center` (defaults 4.0/0.5); `bEnableDisplacementFade = true`, `DisplacementFadeRange` 4 px / 1 px (`Material.h:502-591`, `RT/Engine/Classes/Engine/EngineTypes.h:3444-3513`). В коде, установленный `GetEditorOnlyData()->Displacement`.

| квар | по умолчанию | рекомендованный |
|---|---|---|
| `r.Nanite.ProjectEnabled` (read-only) | 1 | 1 |
| `r.Nanite.Tessellation` | 1 | 1; 0 = быстрый откат |
| `r.Nanite.ProgrammableRaster`, `r.Nanite.ComputeRasterization` | 1 | 1, оба из них требуют |
| `r.Nanite.DicingRate` | 2,0 х | 2 в игре, 1 для записи |
| `r.Nanite.MaxPixelsPerEdge` | 1.0 | 1 |
| `r.Nanite.MaxVisiblePatches` / `MaxCandidatePatches` | 2097152 | Повысить, если сообщается о переливе |
| `r.Landscape.AllowNanitePerClusterDisplacementDisable` | 1 | 1; только эффективное при смещении выцветает |
| `landscape.RenderNanite` | 1 | 1 |
| `r.Nanite.Streaming.StreamingPoolSize` (MB) | 512 | 1024 в качестве отправной точки на 12 GB [UNVERIFIED] |

`r.Nanite.AllowTessellation` Не существует в 5.8 Engine/Renderer/RenderCore/RHI Модули; старые руководства упоминают об этом.

**Магнитуда в ландшафте локальных единиц, а не см.** Нормальное умножается на масштабируемую матрицу локального мира без нормализации (`SH/Private/Nanite/NaniteVertexFactory.ush:512`, `NaniteTessellation.ush:9`, `NaniteRasterizationCommon.ush:586`). Амплитуда плоского мира = `Magnitude * ScaleZ`. На 30 см с ScaleZ 200: `Magnitude = 0.15`. По умолчанию 4.0 даст 8 м. На крутых склонах он сжимается в сторону `Magnitude * ScaleXY`.

Выборка перемещений:
- Текстурные производные переопределяются только для TexCoords (`NaniteRasterizationCommon.ush:528-540`). Для УФ-излучения мирового положения используют **явный Mip** (`MipValueMode = TMVM_MipLevel`), или mips могут отличаться вдоль общих краев и открытых трещин.
- Вычислить, что Мип от расстояния до позиции игрока в MPC, не с текущего ракурса, поэтому теневой проход дает такой же результат.
- Не использовать Nanite TexCoord0 для мелких деталей: он работает 0..4064 с 14-битной мантиссой (`SH/Shared/NaniteDefinitions.h:154`), около 0,25 м вблизи дальнего края.

Следы ног:
- `RT_Tracks`: постоянный `UTextureRenderTarget2D` актив, например, 20482 R16F более 40 х 40 м вокруг игрока (2 cm/texel), тороидальная адресация. Происхождение и размер MPC. Рисовать с `UKismetRenderingLibrary::DrawMaterialToRenderTarget` или Canvas Pass.
- `Displacement = saturate(Base - TrackDepth * SnowOrMudMask)`. Поставить `Center` Чтобы нейтральная земля имела пространство для падения.
- Выводит норму также из RT; На расстоянии видно только нормальное.
- Целевой контент рендера не делает недействительными страницы виртуальной карты теней: `Auto` реагирует на WPO Преобразует только (`RT/Engine/Public/SceneTypes.h:222`). Тени внутри свежего отпечатка могут быть несвежими до тех пор, пока страница не будет перерисована **не** набор `Always` на местности.
- Столкновения, следы и AI См. несдвинутый высотный участок. Сохраняйте смещение в пределах около +/-15 см и размещайте ноги с `Center` На нейтральной высоте.
- После диапазона выцветания тень использует минимальное смещение по дизайну.

## 7. Столкновение, запросы по высоте, Раздел мира, размер

Столкновение: `CollisionMipLevel` 0 = 1 м; каждый уровень делит его на половину. `SimpleCollisionMipLevel` Используется только если больше, чем `CollisionMipLevel` (`LandscapeEdit.cpp:1496`). Изменить его после импорта `RecreateCollisionComponents()`. Держите 0/0: Пули и ноги должны соответствовать сетке.

Высотный запрос: `TOptional<float> ALandscapeProxy::GetHeightAtLocation(FVector, EHeightfieldSource = Complex) const` (`LandscapeProxy.h:1101`, `LandscapeCollision.cpp:2703`) работает в приготовленных постройках `TMap` и UObject трансформируется без замков, так что это **Не гарантированный шнур-безопасный**. Отлично подходит для случайных игровых звонков.

Собственный массив (рекомендуется): 40652 x 2 байт = 33 MB, Неизменяемый, пригодный для использования из любой нити и до того, как физика будет готова. Сопоставьте треугольник двигателя, разделенный по диагонали (0,0)-(1,1)) (`RT/Experimental/Chaos/Private/Chaos/HeightField.cpp:938`):
```cpp
float SampleHeightCm(double WX, double WY) const           // Origin = actor corner, cm
{
    const double GX = FMath::Clamp((WX - OriginX) / 100.0, 0.0, double(Size - 1) - 1e-6);
    const double GY = FMath::Clamp((WY - OriginY) / 100.0, 0.0, double(Size - 1) - 1e-6);
    const int32 X = int32(GX), Y = int32(GY);
    const float FX = float(GX - X), FY = float(GY - Y);
    auto H = [this](int32 I, int32 J) { return (float(Data[J * Size + I]) - 32768.f) / 128.f * ScaleZ + OriginZ; };
    const float H00 = H(X, Y), H11 = H(X + 1, Y + 1);
    return FX < FY ? H00 + FY * (H(X, Y + 1) - H00) + FX * (H11 - H(X, Y + 1))
                   : H00 + FX * (H(X + 1, Y) - H00) + FY * (H11 - H(X + 1, Y));
}
```
Отправьте его как файл, инсценированный через `+DirectoriesToAlwaysStageAsNonUFS`, или в виде объемных данных в `UDataAsset`. Создайте его на том же этапе, что и импорт, и зарегистрируйте хеш обоих.

Разделение мира: избегайте. `ULandscapeSubsystem::ChangeGridSize` Прокси-серверы действуют только в разделённых мирах (`LandscapeSubsystem.cpp:1292-1310`). Он добавит внешние пакеты актеров, зацепки потоковой передачи ячеек и недетерминированные сроки загрузки в записи. 256 компонентов всегда загружаются без проблем; Nanite Страницы и mips-карты потоковые самостоятельно.

Размер `[UNVERIFIED estimates]`: текстуры расширительной карты 85-90 MB сырой (40962 BGRA8 + mips), уменьшенный `landscape.HeightmapCompressionMode` = 1 (по умолчанию); высота столкновения около 33 MB плюс материальные байты; Nanite Сетка несколько сотен MB Для 33 М треугольников. Редактируемая копия является только редактором и делает источник .umap большим (ожидайте значительно больше 1) GB с Nanite источник сетки).

## 8.Небольшие, но важные настройки

- `NanitePositionPrecision`: Строитель использует `int(log2(max scale)) + value`, шаг `2^-P` Местные единицы (`LandscapeNaniteComponent.cpp:323`). в ScaleZ 200 и значение 0, которое 1/128 единица = 1,56 см, ровно один шаг карты высоты ScaleZ 100 он грубее, чем карта высоты. Используйте 1.
- `NaniteMaxEdgeLengthFactor` По умолчанию 16: ограничивает длинные треугольники.
- `bNaniteSkirtEnabled`: Не нужно, все сетки принадлежат одному актеру.
- Lumen: `r.DisableLandscapeNaniteGI` = 1 (неисправность) устраняет Nanite Сетка из сетки Lumen сцены, поля расстояний и GI; Классические компоненты представляют местность там. Не удаляйте и не раздевайте их. `r.RayTracing.Geometry.Landscape` = 1 по умолчанию.
- Материал, который Nanite Отказ от аудита заставляет весь ландшафт отступать **молчаливо** На классический путь (`Landscape.cpp:7890-8007`). Утвердить в игре, что `LandscapeComponents[0]->IsNaniteActive()` Это правда.

Нет освещения, нет навигации:
```ini
[/Script/Engine.RendererSettings]
r.AllowStaticLighting=False
r.Nanite.ProjectEnabled=True
[/Script/NavigationSystem.NavigationSystemV1]
bAutoCreateNavigationData=False
```
плюс `bForceNoPrecomputedLighting`, `bUsedForNavigation=false`. Динозавры держатся за нас height/slope/water arrays.

## 9. Трава: ландшафтная трава или собственный разброс

Пейзажная трава (`LS/Classes/LandscapeGrassType.h`, `LandscapeGrassOutput` node):
- Плотность возникает из GPU рендеринг ландшафтного материала плюс обратная связь. Запеченный в редакторе, за исключением случаев, когда рендерирование доступно, поэтому **a `-nullrhi` Карта не содержит данных о траве**. Потребности в генерации времени выполнения `grass.GrassMap.UseRuntimeGeneration=1` (По умолчанию 0).
- Дефолты медленные и амортизированные: 1 компонент потоковой передачи, 1 рендеринг, 1 компонент травы, созданный на кадр (`LandscapeGrassMapsBuilder.cpp:83-99`, `LandscapeGrass.cpp:182`). Он появляется после среза камеры, и время записи не наше, чтобы контролировать.
- Отсутствие доступа к экземплярам для растоптывания, запаха или покрытия; изменения сезона требуют смыва.

Собственный разброс: детерминированный хеш на ячейку, размещенный на рабочих нитях с нашей высоты и брызговых массивах, а затем инкорпорированные статические компоненты сетки на ячейке с Nanite сетки, созданные под рамочный бюджет. Синхронный режим "заполнить все" служит для записи и вырезов. Рекомендован для деревьев, скал и травы.

## 10. Виртуальные текстуры времени выполнения

- Пейзаж пишет RVT Благодаря классическим компонентам (`LS/Private/LandscapeRender.cpp:1445, 2501`) когда `ALandscapeProxy::RuntimeVirtualTextures` устанавливается, материал имеет узл вывода виртуальной текстуры Runtime и `ARuntimeVirtualTextureVolume` Охватывает территорию. Требуется `r.VirtualTextures=1`.
- Стоит это только в том случае, если профилирование показывает, что смесь слоев дорогая, или смешивать камни и корни деревьев в землю.
- Изменяя ан MPC Текстура делает **не** Обновить кэшированные страницы `URuntimeVirtualTextureComponent::Invalidate(const FBoxSphereBounds&, EVTInvalidatePriority = High)` (`RT/Engine/Classes/Components/RuntimeVirtualTextureComponent.h:165`).
- Внутриигровой бюджет `r.VT.MaxUploadsPerFrame` Дефолты для **2** страницы, так что полное недействительное обновление видимо во многих кадрах.
- При использовании: кэш только сезонно-статический базовый цвет, нормальный и шероховатый; наносить снег, влажность и следы после окончания сезона RVT Полная недействительность только после смены или угасания сезона. `TileCount=8, TileSize=2` = 65536 текселей свыше 4064 м = 6,2 cm/texel.

## 11. Меш Террен (MeshPartition + MeshTerrainMode): избегать

- Оба плагина отмечены `IsExperimentalVersion: true`.
- Имеется точка входа кода: `UE::MeshPartition::FHeightmapImporter(const FHeightmapImportParams&).Import(FPackageSourceControlHelper*)` в `MeshPartitionEditor/Public/MeshPartitionHeightmapImporter.h`. Требуется карта высоты **файл**, Не массивный.
- Его собственные испытания проводятся в разделенном мире, и строительство трубопроводных центров на трансформаторах сотовой связи World Partition HairStrands, GeometryScripting, VEUV и плагины для моделирования.
- Это приносит свесы и переменную плотность, которую мы можем получить с помощью сеток скал. Слишком много недоказанной поверхности для этого графика.

## 12. Порядок испытания

1. 505 x 505 (`Sub=63, Num=2, Comps=4`) Через всю комендатуру с `-nullrhi`; проверить код выхода и "Строить" Nanite" бревенчатая линия.
2. Загрузить `-game`; проверить `IsNaniteActive()`, Сравните 1000 случайных `SampleHeightCm` значениями с `GetHeightAtLocation` (в пределах 2 см).
3. Смещение на, магнитуда 0,15; искать трещины и тени прыщей; `ProfileGPU` С и без слота Override.
4. 4065 с просмотром памяти; вернуться назад `NaniteLODIndex=1` Если выше 40 GB.
5. Готовьте и запускайте упакованную сборку, прежде чем создавать контент сверху.
