> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](creatures.md).

# Существа в UE 5.8.2 (кожаная сетка, нативная анимация, тряпка, раны, перья, глаза))

Источники гласят: источник двигателя только (5.8.2), CL 56702186). Ничего не было запущено, построено или измерено; кодовые блоки были написаны против заголовков, но NOT compiled.
Пути относительно `C:/Program Files/Epic Games/UE_5.8/Engine/Source/` Если только они не начинаются с `Plugins/` или `Shaders/`.
**[U]** = непроверенная (оценка, память или начальная ценность искусства). Все остальное было замечено в источнике.

## 1.Решение

| Тема | Использовать | Обсуждение Fallback |
|---|---|---|
| Сетка + скелет | Сырые массивы из Python/Blender В нашем собственном двоичном файле -> командлет редактора -> `FMeshDescription` + `FSkeletalMeshAttributes` -> `USkeletalMesh` | `FStaticToSkeletalMeshConverter`, затем FBX через обмен |
| рендеринг | **Nanite сетка с кожей**, 0,6-1,5 М непрозрачных треугольников, плюс наш собственный LOD1..3 для трассировки лучей CPU работа | `r.SkinnedMesh.RenderNanite 0`, или не-Nanite LOD0 100-150 k треугольников |
| анимация | `USkeletalMeshComponent` + родной `UAnimInstance` + `FAnimInstanceProxy::Evaluate`. Нет AnimBlueprint актив | `UPoseableMeshComponent` (Игровая нить, без рэгдолла) |
| Лицо, дыхание, джиггл, мышцы | **Дополнительные кости**. Мишени Morph, Deformer Graph и вертикальные цвета не работают Nanite обезжиривание | маленький WPO из `PreSkinnedPosition` |
| Смерть | `UPhysicsAsset` Построенный в коммандос, Хаос Рагдолл в мире, SLERP приводы в режиме ускорения вымирают | PhysicsControl плагин |
| Пули | Грубый след на физическом активе, затем наш собственный лучевой тест против CPU-Обнаженный 20-40-килограммовый треугольник попал в сетку | только физический актив |
| Раны | Список ран в Ref-pose-space, оцененный в пиксельном шейдере (острый при любом зуме) + одна маска для рендеринга цели на животное для кровотока, грязи, влажности | только цель |
| кожа | Подповерхностный профиль, малый радиус рассеяния, детальные нормы | По умолчанию Lit для тела, профиль для mouth/eyelids только |
| перья | **Реальная непрозрачная геометрия**, жесткость до 1 кости, в секунду Nanite Скелетная сетка, которая следует за позой тела | Альфа-карты на не--Nanite сетка |
| Глаза | непрозрачный `MSM_Eye` с преломлением, рассчитанным в материале, гобелен как излучающий | отдельного не-Nanite полупрозрачная роговица |

Не используйте женихов: они не могут следовать за Nanite скелетная сетка (раздел 8)).

## 2. Строительство USkeleton + USkeletalMesh из массивов

### API факты

| Факт | Где |
|---|---|
| `FMeshDescription* USkeletalMesh::CreateMeshDescription(int32 LOD, FMeshDescription&&)`, `bool CommitMeshDescription(int32 LOD, const FCommitMeshDescriptionParams& = {})` | `Runtime/Engine/Classes/Engine/SkeletalMesh.h:571, 575-622` |
| `CommitMeshDescription` LOD0 также устанавливает импортные границы и создает `UMorphTarget` держатели мест | `Runtime/Engine/Private/SkeletalMesh.cpp:2909` |
| LOD Индекс должен быть действительным: звоните `AddLODInfo()` и `LODModels.Add(new FSkeletalMeshLODModel)` первый | то же самое, `ensure(IsValidLODIndex)`; Порядок как `Plugins/Interchange/Runtime/Source/Import/Private/Mesh/InterchangeSkeletalMeshFactory.cpp:1533-1538, 1624` |
| Создатель данных рендеринга снова считывает описание сетки и восстанавливает LOD модель, Nanite и морфы | `Developer/MeshBuilder/Private/SkeletalMeshBuilder.cpp:862` |
| Атрибуты: `FSkeletalMeshAttributes::Register()`, `GetVertexSkinWeights()`, `CreateBone()`, `GetBoneNames()`, `GetBoneParentIndices()`, `GetBonePoses()`, `RegisterMorphTargetAttribute(Name, bIncludeNormals)`, `GetVertexMorphPositionDelta(Name)` | `Runtime/SkeletalMeshDescription/Public/SkeletalMeshAttributes.h` |
| `FBoneWeights::Create(const FBoneIndexType*, const float*, int32 Num, const FBoneWeightsSettings& = {})` | `Runtime/AnimationCore/Public/BoneWeights.h:640` |
| `FReferenceSkeletonModifier(FReferenceSkeleton&, const USkeleton*)`, `.Add(FMeshBoneInfo, FTransform)`; Деструктор восстанавливает скелет, поэтому он должен выйти из-под контроля перед использованием | `Runtime/Engine/Public/ReferenceSkeleton.h:64-78`, `Private/Animation/ReferenceSkeleton.cpp:15` |
| `USkeleton::MergeAllBonesToBoneTree(const USkinnedAsset*, bool bShowProgress = true)` заполняет пустой скелет из сетки | `Classes/Animation/Skeleton.h:809` |
| `FSkeletalMeshBuildSettings` Дефолты: Recompute normals **истинный**, Recompute tangents True (недоступная ссылка), MikkT истинный, `ThresholdPosition` 0.00002, `BoneInfluenceLimit` 0 (= проектная настройка)) | `Classes/Engine/EngineTypes.h:3096-3183` |
| Макс 4 UV множеств, максимум 12 влияний на вершину | `Public/MeshUVChannelInfo.h:8`, `Public/GPUSkinPublicDefs.h:12` |
| Макс **256 костей на секцию** пока `r.GPUSkin.Support16BitBoneIndex` = 0 (по умолчанию)) | `Private/GPUSkinVertexFactory.cpp:36, 425-475` |
| Треугольник нормальный = `(V2-V0) x (V1-V0)` | `Runtime/StaticMeshDescription/Private/StaticMeshOperations.cpp:38-48` |

Готовая альтернатива: `FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(USkeletalMesh*, TArrayView<const FMeshDescription*>, const FReferenceSkeleton&, const FInitializationParams&)` (`Developer/SkeletalMeshUtilitiesCommon/Public/StaticToSkeletalMeshConverter.h`; перегрузка с помощью рыхлых валов обесценивается в 5.8. Она работает на сетке, которая свежесоздана и пуста, но строит LOD Вновь и вновь в самой модели DDC Строить, разоблачать только normal/tangent Флаги, и не устанавливают скелет. Это лучший первый тест на дым. Если используется, позвоните `SetNaniteSettings` BEFORE Это потому, что сборка начинается, когда ее внутренний объем закрывается.

### топоры (Blender -> UE)

- Позиция: `x*100, -y*100, z*100`. Сохраняйте порядок индекса треугольника неизменным: зеркало и UE'Нормальная конвенция отменяется. UV: `v = 1 - v`.
- Кватернион (x,y,z,w)) -> `(-x, y, -z, w)`. Безопаснее: экспортная кость heads/tails и вычислить костные кадры непосредственно в UE Пространство в нумпи.
- Позы костей являются родительскими; компонент = местный * родитель. Нигде в скелете нет шкалы.
- Держи `root` кости на земле (идентичности), затем `pelvis`. Кость X вдоль кости, одна последовательная ось шарнира для всех ног: границы суставов и IK Оба зависят от него.

### рецепт

Build.cs of the **редактор** модуль: `Core, CoreUObject, Engine, UnrealEd, AssetRegistry, MeshDescription, StaticMeshDescription, SkeletalMeshDescription, AnimationCore, SkeletalMeshUtilitiesCommon, MeshUtilities, MeshBuilder, PhysicsCore, PhysicsUtilities, RenderCore, RHI`.

```cpp
#include "SkeletalMeshAttributes.h"
#include "Rendering/SkeletalMeshModel.h"
#include "Rendering/SkeletalMeshLODModel.h"
#include "Engine/SkinnedAssetCommon.h"
#include "SkinnedAssetCompiler.h"
#include "BoneWeights.h"

static FMeshDescription MakeDesc(const FDinoLod& L, const FReferenceSkeleton& Ref)   // FDinoLod = our own arrays
{
    FMeshDescription D;
    FSkeletalMeshAttributes A(D);
    A.Register();
    A.GetVertexInstanceUVs().SetNumChannels(L.NumUV);              // 1..4

    auto Pos = A.GetVertexPositions();      auto Nrm = A.GetVertexInstanceNormals();
    auto UVs = A.GetVertexInstanceUVs();    auto Slot = A.GetPolygonGroupMaterialSlotNames();
    FSkinWeightsVertexAttributesRef Skin = A.GetVertexSkinWeights();

    A.ReserveNewBones(Ref.GetRawBoneNum());
    for (int32 b = 0; b < Ref.GetRawBoneNum(); ++b)
    {
        const FBoneID Id = A.CreateBone();
        A.GetBoneNames().Set(Id, Ref.GetRawRefBoneInfo()[b].Name);
        A.GetBoneParentIndices().Set(Id, Ref.GetRawRefBoneInfo()[b].ParentIndex);
        A.GetBonePoses().Set(Id, Ref.GetRawRefBonePose()[b]);
    }
    for (FName S : L.SlotNames) { Slot.Set(D.CreatePolygonGroup(), S); }  // same slots, same order in EVERY LOD

    D.ReserveNewVertices(L.Pos.Num());
    for (int32 v = 0; v < L.Pos.Num(); ++v)
    {
        const FVertexID Id = D.CreateVertex();
        Pos.Set(Id, L.Pos[v]);
        Skin.Set(Id, UE::AnimationCore::FBoneWeights::Create(&L.BoneIdx[v * 4], &L.BoneW[v * 4], 4));
    }
    D.ReserveNewVertexInstances(L.Idx.Num());  D.ReserveNewTriangles(L.Idx.Num() / 3);
    for (int32 t = 0; t < L.Idx.Num(); t += 3)
    {
        FVertexInstanceID C[3];
        for (int32 k = 0; k < 3; ++k)
        {
            C[k] = D.CreateVertexInstance(FVertexID(L.Idx[t + k]));
            Nrm.Set(C[k], L.CornerNormal[t + k]);
            for (int32 u = 0; u < L.NumUV; ++u) { UVs.Set(C[k], u, L.CornerUV[u][t + k]); }
        }
        D.CreateTriangle(FPolygonGroupID(L.TriSlot[t / 3]), MakeArrayView(C, 3));
    }
    return D;
}

USkeletalMesh* BuildDino(UPackage* MeshPkg, FName Name, USkeleton* Skeleton /*new, empty*/, const FReferenceSkeleton& Ref,
                         TConstArrayView<FDinoLod> Lods, const TArray<FSkeletalMaterial>& Mats)
{
    USkeletalMesh* M = NewObject<USkeletalMesh>(MeshPkg, Name, RF_Public | RF_Standalone);
    {
        FScopedSkeletalMeshPostEditChange Scope(M);           // builds the render data when it closes
        M->PreEditChange(nullptr);
        M->SetRefSkeleton(Ref);
        M->CalculateInvRefMatrices();
        M->SetMaterials(Mats);                                // FSkeletalMaterial(MI, SlotName, SlotName)

        FMeshNaniteSettings N;
        N.bEnabled = true;
        N.bExplicitTangents = false;                          // true only if normal maps show seams
        M->SetNaniteSettings(N);
        M->SetSupportRayTracing(true);
        M->SetRayTracingMinLOD(2);                            // section 3, important

        const float Screen[] = { 1.f, 0.35f, 0.15f, 0.06f };  // [U]
        for (int32 i = 0; i < Lods.Num(); ++i)
        {
            FSkeletalMeshLODInfo& Info = M->AddLODInfo();
            Info.ReductionSettings.NumOfTrianglesPercentage = 1.f;
            Info.ReductionSettings.NumOfVertPercentage = 1.f;
            Info.ReductionSettings.MaxDeviationPercentage = 0.f;
            Info.LODHysteresis = 0.02f;
            Info.ScreenSize = FPerPlatformFloat(Screen[FMath::Min(i, 3)]);
            Info.BuildSettings.bRecomputeNormals = false;     // default is true!
            Info.BuildSettings.bRecomputeTangents = true;     // MikkT
            Info.BuildSettings.bUseFullPrecisionUVs = (i == 0);
            Info.BuildSettings.bUseHighPrecisionTangentBasis = (i == 0);
            M->GetImportedModel()->LODModels.Add(new FSkeletalMeshLODModel());
            M->CreateMeshDescription(i, MakeDesc(Lods[i], Ref));
            M->CommitMeshDescription(i);
        }
        M->SetSkeleton(Skeleton);
        Skeleton->MergeAllBonesToBoneTree(M, false);
        Skeleton->SetPreviewMesh(M);
    }
    USkinnedAsset* Assets[] = { M };
    FSkinnedAssetCompilingManager::Get().FinishCompilation(Assets);   // build is async: wait before saving
    // then: FAssetRegistryModule::AssetCreated(M / Skeleton), MarkPackageDirty, UPackage::SavePackage for both packages
    return M;
}
```

Ссылочный скелет: `FReferenceSkeleton Ref; { FReferenceSkeletonModifier Mod(Ref, nullptr); Mod.Add(FMeshBoneInfo(Name, Name.ToString(), Parent), LocalPose); }`. Родители перед детьми.

После сборки проверьте в одной и той же командлете и громко провалитесь: `HasValidNaniteData()`, `GetNumNaniteTriangles()`, число `RenderSections` Равноправный в каждом LOD, Счет костей, границы Nanite Построение - это всего лишь ошибка журнала.

### Почему нельзя импортировать файлы

- Работает без головы, если это необходимо (Python): `m = unreal.InterchangeManager.get_interchange_manager_scripted(); src = unreal.InterchangeManager.create_source_data(path); p = unreal.ImportAssetParameters(); p.is_automated = True; m.import_asset('/Game/Dinos', src, p)` (`Runtime/Interchange/Engine/Public/InterchangeManager.h:418-470, 488, 648, 804`). Наследие: `UAssetImportTask` с `bAutomated`, `bSave`, `Factory`, `Options` (`Editor/UnrealEd/Public/AssetImportTask.h`).
- Трубопроводы живут в `UInterchangeGenericMeshPipeline` (`Plugins/Interchange/Runtime/Source/Pipelines/Public/InterchangeGenericMeshPipeline.h`): `bImportMorphTargets`, `bCreatePhysicsAsset` (По умолчанию верно, создает плохой автоматический актив), `BoneInfluenceLimit`. Nanite на скелетных сетках все равно должен быть установлен впоследствии в коде (его `bBuildNanite` находится в статической группе меш).
- Затраты: Blender FBX приносит корень якоря, шкалу единицы и изменения оси кости [U], медленные файлы с 1 M + треугольниками, нормальное кругосветное путешествие Nanite, LOD, Настройки трассировки лучей и физики. Прямые массивы проще и детерминистичнее.

## 3. Nanite сетчатые сетки

По умолчанию: `r.Nanite.AllowSkinnedMeshes` 1 (только для чтения)), `r.SkinnedMesh.RenderNanite` 1. Потребность в активе: `NaniteSettings.bEnabled`; на материал: `bUsedWithSkeletalMesh` и `bUsedWithNanite` Правда, установленная в коммандлет (приготовленная игра не может их добавить)).

| предел | Где | Что делать |
|---|---|---|
| **Мишени морфологов игнорируются**: тот Nanite Сетчатый объект принимает веса и роняет их | `Runtime/Engine/Private/SkeletalRenderNanite.cpp`, `Update()` | Челюсть, веки, горло, дыхание = кости |
| **Цвета Vertex не передаются Nanite** (`//InputMeshData.Vertices.Color`) | `SkeletalMeshBuilder.cpp:707` | Вставить маски в UV2/UV3 или в текстурах |
| **No Deformer Graph/Mesh-путь деформатора**; Код помощника отбрасывает сетчатый объект на GPU-тип кожи без Nanite проверить | `SkeletalMeshDeformerHelpers.cpp:25, 68, 96` | Никогда не назначать `MeshDeformer` до Nanite динозавры |
| Линейная смесь только обшивка; тангенсная рама - взвешенная сумма, без рекомпьюта | `Shaders/Private/Nanite/NaniteVertexDeformation.ush:104-150` | Твист костей в конечностях и шее, вспомогательные кости в бедре, колене, плече |
| Весы, квантованные до 8 бит по умолчанию (`BoneWeightPrecision` -1) | `Developer/NaniteBuilder/Private/Encode/NaniteEncode.cpp:1487` | Стоимость растет с влиянием: используйте 4, 8 только при hips/shoulders [U] |
| Скопление, к которому прикоснулись **Более 16 различных костей** теряет свои костные границы и использует границы экземпляра (хуже отбраковки)) | `NaniteEncodeSkinning.cpp:97-190` | Перья: по 1 кости, отсортированные по местоположению |
| Затенение: каждая модель, кроме однослойной воды; режим смеси непрозрачный или маскированный только | `Runtime/Engine/Private/Rendering/NaniteResources.cpp:3392-3410` | Один полупрозрачный слот делает **вся сетка** Возвращаясь к не-Nanite (`HasValidMaterials`, `SkinnedMeshComponent.cpp:1255`) |
| WPO, маскировка, смещение глубины пикселей и смещение все переключаются на программируемый растр | `Public/NaniteSceneProxy.h:261-280` | Держите тело непрозрачным без WPO |
| Не в сетчатых полях расстояния | `NaniteResources.cpp`, `bSupportsDistanceFieldRepresentation = false` | Под программным обеспечением Lumen Дино только на экране. Контактный оттенок исходит от VSM |
| Nanite Тесселяция скрашивает перестановки | `NaniteCullRaster.cpp:2791, 6399` | Возможен для субсантиметровых шкал крупным планом. Стоимость неизмерима, не в первой версии |

### LOD0 - это ловушка

`FSkeletalMeshBuilder::Build` делает Nanite Откат только для сборок (`bBuildNaniteFallback = bAssemblyBuild`, `SkeletalMeshBuilder.cpp:880`). Так `FallbackPercentTriangles` Ничего не делает для нас: обычные данные LOD0 остаются неизменными **Полная исходная сетка**. Последствия:

1. Аппаратная трассировка лучей использует это LOD Если не указано иное Nanite Путь читается только `USkeletalMesh::RayTracingMinLOD` (`SkeletalRenderNanite.cpp:75-77`); цвар `r.RayTracing.Geometry.SkeletalMeshes.LODBias` это **не** Читайте здесь: Без `SetRayTracingMinLOD(2)`, Треугольник 1,5 М BLAS Переоборудование на животное в кадре.
2. Следы лучей LOD Должен иметь **количество и порядок секций, как LOD0**: `MaterialSections[SectionIndex]` индексируется сечением нижней LOD (`NaniteResources.cpp:2989-3010`). Упавший или расколотый участок дает неправильные материалы. Держите менее 256 костей.
3. Буферы LOD0 стоят около 60-80 MB на вид для треугольников 1,5 М [U, рассчитано], 0,4-0,5 GB Семь лет, если VRAM Для начала понижаем счет, снимаем LOD0 с `r.SkeletalMesh.StripMinLodDataDuringCooking` Непроверенный с Nanite.

Требуется трассировка лучей `r.SkinCache.CompileShaders=1`, в противном случае **смертельный** Ошибка в начале (`Runtime/RenderCore/Private/RenderUtils.cpp:1037-1046`). Его геометрия обновляется через GPU кожаный тайник; `r.SkeletalMesh.ThrottleNaniteRayTracingUpdates N` Ограничения обновления на кадр (0 = выключение)).

Звони `Mesh->SetForcedLOD(1)` (= LOD0 — о животных-героях: Nanite все еще масштабирует треугольники сам по себе, все кости всегда оцениваются, и трассировка лучей LOD оставаться в `RayTracingMinLOD`. Никогда не ставить `BonesToRemove`: Nanite кожи с весом LOD0 и удаленными костями замораживаются в смещении их реф-позы (`SkeletalRender.cpp:587-603`).

### Треугольники 1-2 М практичны?

Да, как дизайн: растровая стоимость следует за размером экрана, а не количеством источников = `sqrt(4*Area/(1.73*N))`:

| животное | Область кожи [U]] | Треугольники | край |
|---|---|---|---|
| Т. Рекс, 12 м | 60 m2 | 1.5 M | 1,0 см |
| Средний размер, 5 м | 12 m2 | 1.0 M | 0,5 см |
| Тело Дейнониха | 2 m2 | 0.4 M | 0,35 см |

Так геометрия несет складки, большие чешуйки, морщины; малые чешуи остаются в нормальных картах. Тратят треугольники неравномерно: голова, ноги и руки на 2-3 мм, фланг грубее. LOD1 100 k, LOD2 25 k ( трассировка лучей), LOD3 8 k, истреблены в Blender с сохранением порядка слота.

Каждое движущееся животное лишает законной силы свои страницы виртуальной карты теней; Nanite Делает перерисовку дешевой, а не бесплатной. Мера ранняя: один Т. Рекс заполняет экран, затем стадо 15, с `stat gpu` и `r.Nanite.ShowStats 1`.

## 4.Родитель C++ анимация

Прецедент двигателя: `UControlRigAnimInstance` / `FControlRigAnimInstanceProxy` (`Plugins/Animation/ControlRig/Source/ControlRig/Public/ControlRigAnimInstance.h` + .cpp: родной класс со своим собственным `Evaluate`, Никаких чертежей.

### Рамочный поток

1. Игровая нить: `UAnimInstance::UpdateAnimation` -> доверенное лицо `PreUpdate` (Копии компонентов трансформируют) -> `NativeUpdateAnimation(dt)`.
2. Работник: proxy `Update(dt)` (`AnimInstanceProxy.cpp:1358`), затем `Evaluate(FPoseContext&)`. Если `Evaluate` Верно возвращает граф узлов пропущен (`:1430-1452`).
3. Локальное пространство для компонентов на рабочем месте, затем `PostAnimEvaluation` на игровой нити: обновлены кинематические тела и совместные цели (`SkeletalMeshComponent.cpp:3325-3345`).

Правила: соберите все, что касается UObjects или мира на игровой поток и скопируйте его в прокси-сервер. `Update` Продвижение государства. **`Evaluate` должен быть чистым**: Он может работать без обновления, и снова с dt = 0. `GetProxyOnGameThread<T>()` блоки до тех пор, пока не завершится выполнение задачи, поэтому называйте ее только внутри `NativeUpdateAnimation`.

```cpp
USTRUCT()
struct FDinoAnimProxy : public FAnimInstanceProxy
{
    GENERATED_BODY()
    FDinoAnimProxy() {}
    FDinoAnimProxy(UAnimInstance* I) : FAnimInstanceProxy(I) {}
    FDinoAnimInput In;          // plain data: velocity, foot ground hits, look target, wound state, frozen pose
    FDinoGait      Gait;        // plain C++ solver, no UObjects
protected:
    virtual void Update(float Dt) override { Gait.Advance(In, GetComponentTransform(), Dt); }
    virtual void UpdateAnimationNode(const FAnimationUpdateContext&) override { UpdateCounter.Increment(); }
    virtual bool Evaluate(FPoseContext& Out) override
    {
        const FBoneContainer& BC = Out.Pose.GetBoneContainer();
        TArray<FTransform, TInlineAllocator<256>> CS;  Gait.SolveComponentSpace(CS);   // one per mesh bone, parents first
        for (const FCompactPoseBoneIndex C : Out.Pose.ForEachBoneIndex())
        {
            const int32 B = BC.MakeMeshPoseIndex(C).GetInt();
            const FCompactPoseBoneIndex P = BC.GetParentBoneIndex(C);
            FTransform L = (P == INDEX_NONE) ? CS[B] : CS[B].GetRelativeTransform(CS[BC.MakeMeshPoseIndex(P).GetInt()]);
            L.NormalizeRotation();
            Out.Pose[C] = L;
        }
        return true;
    }
};

UCLASS(Transient, NotBlueprintable)
class UDinoAnimInstance : public UAnimInstance
{
    GENERATED_BODY()
public:
    FDinoAnimInput Pending;                                        // filled by the pawn in its Tick
    virtual void NativeUpdateAnimation(float Dt) override { GetProxyOnGameThread<FDinoAnimProxy>().In = Pending; }
protected:
    virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FDinoAnimProxy(this); }
};
// actor constructor / spawn:
Mesh->SetSkeletalMeshAsset(DinoMesh);
Mesh->SetAnimInstanceClass(UDinoAnimInstance::StaticClass());      // switches AnimationMode by itself
Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
Mesh->AddTickPrerequisiteActor(this);
```
`UpdateCounter.Increment()` Вопросы: Проверка компонентов `HasEverBeenUpdated()` Перед оценкой. Модули: `Core, CoreUObject, Engine, AnimGraphRuntime` (Последний только для своего IK helpers).

### Ловушки

- **Ничто не заставляет сетку тикать после того, как ее актер автоматически.** Без `AddTickPrerequisiteActor` ноги решаются против положения тела последней рамы и скользят одним кадром движения.
- Сетка должна иметь скелет, иначе оценка бесшумно пропущена (`EvaluateAnimation`, `SkeletalMeshComponent.cpp:2452`).
- Следы земли для ног на игровой нити. След от *предсказуемого * подножья, сохранить мир поднятой ноги, и решить его обратно в компонентное пространство с текущим компонентом преобразования.
- С сетчатой шкалой 1 все остается простым. Не оживляйте шкалу на костях, которые имеют физические тела.
- Стоимость: около 100 кости с аналитическим методом IK - должно составлять десятки микросекунд на одно животное на работнике `bEnableUpdateRateOptimizations` Для зримых животных: интерполированные позы делают скольжение посаженных ног. Для дальних животных (> 150 м) пропускают кадры сами.
- `bPauseAnims` / `bNoSkeletonUpdate` Заморозить компонент для мертвых, спящих животных.

### Вектор движения

Nanite Кожа с текущими и предыдущими костными матрицами (`NaniteVertexDeformation.ush:133`), и прокси-сила скорости, когда `bPerBoneMotionBlur` Истинный (Default True), `SkinnedMeshComponent.cpp:488`). исправлять TSR Поэтому размытие движения является автоматическим как в фиксированных временных шагах, так и в живых ходах, если поза обновляется каждый кадр. Если между кадрами проходит более одной ревизии кости, двигатель использует текущую позу, как и предыдущую (`SkeletalRenderNanite.cpp:624`). После того, как телепорт или камера вырезаны на недавно размещенный звонок животного `Mesh->ClearMotionVector()`. WPO Использование изменяющихся параметров материала `PreviousFrameSwitch`, Еще одна причина, чтобы избежать этого.

`UPoseableMeshComponent`: простой (`BoneSpaceTransforms` Общественность, звоните `MarkRefreshTransformDirty()`), работать с Nanite Потому что это a `USkinnedMeshComponent`; Но он работает на игровой нити и не имеет тел или рэгдолла. Полезен только для трофеев и витрины.

## 5. Физический актив и рагдолл

### Построение (командлет редактора, модуль) `PhysicsUtilities`, заголовок `PhysicsAssetUtils.h`)

```cpp
UPhysicsAsset* PA = NewObject<UPhysicsAsset>(PaPkg, PaName, RF_Public | RF_Standalone);
PA->SetPreviewMesh(M);                          // BEFORE joints: SnapTransformsToDefault reads its skeleton
FPhysAssetCreateParams P;                       // bDisableCollisionsByDefault = true
for (const FBodyDef& B : Bodies)
{
    const int32 i = FPhysicsAssetUtils::CreateNewBody(PA, B.Bone, P);
    USkeletalBodySetup* S = PA->SkeletalBodySetups[i];
    S->AggGeom.EmptyElements();
    FKSphylElem C;  C.Center = B.Center;  C.Rotation = B.Rot;  C.Radius = B.R;  C.Length = B.L;   // capsule along local Z, L without caps
    S->AggGeom.SphylElems.Add(C);               // or BoxElems; ConvexElems: fill VertexData, then UpdateElemBox()
    S->DefaultInstance.SetMassOverride(B.MassKg, true);
    S->DefaultInstance.LinearDamping = 0.05f;   S->DefaultInstance.AngularDamping = 0.6f;          // [U]
    S->InvalidatePhysicsData();  S->CreatePhysicsMeshes();
}
for (const FJointDef& J : Joints)
{
    const int32 c = FPhysicsAssetUtils::CreateNewConstraint(PA, J.Child);
    UPhysicsConstraintTemplate* T = PA->ConstraintSetup[c];
    FConstraintInstance& I = T->DefaultInstance;
    I.ConstraintBone1 = J.Child;  I.ConstraintBone2 = J.Parent;                // Bone1 = child
    I.SnapTransformsToDefault(EConstraintTransformComponentFlags::All, PA);
    I.SetAngularTwistLimit (EAngularConstraintMotion::ACM_Limited, J.Twist);
    I.SetAngularSwing1Limit(EAngularConstraintMotion::ACM_Limited, J.Swing1);
    I.SetAngularSwing2Limit(EAngularConstraintMotion::ACM_Limited, J.Swing2);  // hinge: 3-5 degrees, not Locked
    I.SetAngularDriveMode(EAngularDriveMode::SLERP);
    T->SetDefaultProfile(I);                                                   // or the settings are lost at run time
    PA->DisableCollision(PA->FindBodyIndex(J.Child), PA->FindBodyIndex(J.Parent));
}
// then PA->EnableCollision(a, b) only for useful pairs: thigh-thigh, foot-tail, head-foreleg
PA->UpdateBodySetupIndexMap();  PA->UpdateBoundsBodiesArray();
M->SetPhysicsAsset(PA);                         // save both packages
```
Twist находится вокруг оси X. `SnapTransformsToDefault` помещает сустав у детской кости с осями ребенка, из-за чего костные оси должны быть последовательными. Пределы симметричны относительно позы реф: чтобы получить колено, которое сгибается на 0,110 градусов, поверните родительскую раму на половину диапазона с `SetRefOrientation(EConstraintFrame::Frame2, ...)`.

Проверенные готчи:

- `T->SetDefaultProfile` требуется: в редакторе строит профиль по умолчанию, копируется над экземпляром при создании (`SkeletalMeshComponentPhysics.cpp:1094-1130`).
- **Количество итераций в активе игнорируется**: Они копируются из компонентов `BodyInstance` (`InstantiatePhysicsAssetBodies_Internal`, `:1000`), и `bOverrideIterationCounts` - это защищенный флаг, выключенный по умолчанию. Установите их во время выполнения на каждый элемент `Mesh->Bodies` когда начинается рэгдолл: `SetOverrideIterationCounts(true)`, `SetPositionSolverIterationCount(16)`, `SetVelocitySolverIterationCount(4)` (`BodyInstance.h:1090-1099`). Дефолты 8/2/1.
- Столкновение с включенным состоянием также исходит от компонента, поэтому ему необходимо `QueryAndPhysics` для рэгдолла.
- Без переопределения массы масса = плотность x объем **Поднят до 0,75** (`Runtime/PhysicsCore/Private/PhysicalMaterial.cpp:48`), ерунда в 8 тонн.
- `UPhysicsAsset::SolverSettings` влияет только на жёсткий аним-узл тела, а не на мировых тряпчиков.

20-26 тел: таз, 2-3 позвоночника, 3-4 шеи, голова, челюсть, 5-7 хвоста, thigh/shin/metatarsus/foot x2, руки 2-4. Массовое соотношение сочлененных тел самое большее около 5:1 [U]. Так что дайте ногам и хвосту наконечник больше, чем реальная масса.

### Переключение на рэгдолл со скоростью

```cpp
void ADino::BeginRagdoll(const FHitInfo& Hit)
{
    // PrevWorldBones / CurWorldBones: world bone transforms saved by us in the last two frames (component motion included)
    Mesh->SetCollisionProfileName(TEXT("DinoRagdoll"));      // blocks world static and dynamic, still answers bullet traces
    Mesh->bUpdateJointsFromAnimation = true;                 // drive targets = the animation pose, every frame
    Mesh->SetSimulatePhysics(true);                          // all default bodies, sets bBlendPhysics
    for (FBodyInstance* B : Mesh->Bodies)
    {
        const int32 b = B->InstanceBoneIndex;
        const FTransform &T0 = PrevWorldBones[b], &T1 = CurWorldBones[b];
        const FVector Com = B->GetCOMPosition();
        const FVector ComPrev = T0.TransformPosition(T1.InverseTransformPosition(Com));
        FQuat Dq = T1.GetRotation() * T0.GetRotation().Inverse();  Dq.EnforceShortestArcWith(FQuat::Identity);
        B->SetLinearVelocity((Com - ComPrev) / LastDt, false);
        B->SetAngularVelocityInRadians(Dq.ToRotationVector() / LastDt, false);
    }
    if (FBodyInstance* H = Mesh->GetBodyInstance(Hit.Bone)) { H->AddImpulseAtPosition(Hit.Impulse, Hit.Point); }
    RagdollTime = 0;
}
// each tick while dying: muscle tone fades
const float Tone = FMath::Exp(-RagdollTime / 0.35f);
Mesh->SetAllMotorsAngularPositionDrive(Tone > 0.02f, Tone > 0.02f);
Mesh->SetAllMotorsAngularVelocityDrive(true, true);
Mesh->SetAllMotorsAngularDriveParams(160.f * Tone, 25.f * Tone + 3.f, 0.f);
```

- `UpdateRBJointMotors` (`Private/PhysicsEngine/PhysAnim.cpp:787`) Записывает анимированное локальное вращение в каждый сустав в качестве своей цели. Прокси-сервер продолжает работать, поэтому решатель походки может играть шаткую или дергающуюся позу, в то время как рэгдолл следует с угасающей силой.
- `bAccelerationMode` Это верно по умолчанию (`ConstraintDrives.h:173`): скованность 1/s^2, демпфирование 1/s, **независимо от массы**, так что те же числа работают для 80 кг и 8 т. Для частоты f: жесткость = (2 пи f)^2, критическое демпфирование = 4 пи f. 160/25 - около 2 Гц. Двигатель также умножает угловые приводы на 1,5 (`p.Chaos.JointConstraint.AngularDriveStiffnessScale`).
- SLERP привод не работает, если какая-либо угловая ось заблокирована (`ConstraintDrives.h:14`). Вот почему шарниры имеют небольшие ограничения.
- Драйвы только держат суставы относительно друг друга. Ничто не удерживает животное вверх. Для правдоподобного падения сначала играют 0,3-1,0 с процедурного шатания (одна нога отступает, таз падает, импульс продолжается), затем переключаются. Для вздрагивания используют `SetAllBodiesBelowSimulatePhysics(NeckBone, true)` Смешанный с приводами, смешанный с `SetAllBodiesBelowPhysicsBlendWeight`.
- **`bBlendPhysics = true` Сила тяжести 1** (`PhysAnim.cpp:300`). Для частичного использования смеси `SetPhysicsBlendWeight(w)`, или `SetAllBodiesSimulatePhysics` + `SetAllBodiesPhysicsBlendWeight`.
- По умолчанию компонент следует за корневым телом (`PhysicsTransformUpdateMode`). Сделайте сетку корневым компонентом актера, таким образом, местоположение актера, потоковая передача и AI Запросы остаются правильными.

### Стабильность для тяжелых тел

```ini
[/Script/Engine.PhysicsSettings]
bSubstepping=True            ; default False
MaxSubstepDeltaTime=0.008333 ; default 1/60
MaxSubsteps=4                ; default 6
```
Значения, рекомендуемые здесь, являются [U]. Решайте итерации 16 / 4, как описано выше. Сохраняйте по умолчанию `bEnableProjection`, `bEnableMassConditioning`, `bInertiaConditioning`, Все уже верно `bUseCCD` - ложные, за исключением маленьких быстрых ног. Физический материал: трение 0,9, реституция 0, `RaiseMassToPower` 1. Замкните плохие случаи с `SetMaxDepenetrationVelocity(200)` и, на начальном перекрытии с наклоном, поднять актера глубочайшим проникновением перед переключением.

Подшаговые действия также применяются при записи с фиксированным шагом времени; используйте одни и те же настройки в обоих режимах `bAllowSubstepping = true` Применяется на каждом подэтапе.

Пейзаж: столкновение использует высоту ландшафта, а не Nanite смещение, так что тела могут погружаться или плавать по высоте сдвига `landscape.md`.

**спать**: Пороги дефолта составляют 1 cm/s, 0.05 rad/s, 4 клещей (`PhysicalMaterial.cpp:50-52`). Регдоллы на склонах могут долго ползти `!Mesh->IsAnyRigidBodyAwake()`, или 8 с после падения со скоростью таза ниже 5 cm/s: копия `Mesh->GetBoneSpaceTransforms()` в прокси в виде замороженной позы, `SetSimulatePhysics(false)`, Оставьте тела для запросов, тогда `bPauseAnims = true`. Готовая туша стоит только рендеринга. До 3 активных тряпки из 25 тел дешевы для Хаоса [U]].

### Вода

На тело и на раму, с высотой, глубиной и потоком от CPU карта воды (`water.md`):
```
sub   = saturate((WaterZ - (ComZ - r)) / (2 r))
F_up  = rhoW * Volume * sub * 980            // rhoW 0.001 kg/cm3, force in kg cm/s2
F_drag= -0.5 * rhoW * Cd * Area * sub * |v_rel| * v_rel     // v_rel = body velocity - flow
```
Применять с `B->AddForceAtPosition(F, SubmergedCentre, true)`, и поднять linear/angular затухать примерно 1.0/2.0 x `sub`. Использовать `Volume = Mass / 0.00097`, Так что туша плавает очень низко, затем понижает коэффициент громкости в течение минуты, чтобы позволить ей осесть. Затормозите, чтобы она не могла обратить вспять относительную скорость в течение одного шага. Экспериментальный плагин Buoyancy зависит от корпусов плагина Water: пропустите его.

## 6. Пули и точные попадания

1. `LineTraceMultiByChannel` по обычаю `Bullet` Канал дает животному; `FHitResult::BoneName` это кость тела (`Private/Collision/CollisionConversions.cpp:168`). Чтобы найти каждое тело на пути, петля `Mesh->Bodies[i]->LineTrace(Hit, Start, End, false, true)` и проверьте обратный луч на выходы. Состояние физики отстает от позы на один физический шаг.
2. Точная точка кожи: наш собственный тест. Альтернативы проверены и отвергнуты:
   - `bEnablePerPolyCollision` Повторно скиньте все LOD0 на каждый кадр CPU Заменить физический актив (`PhysAnim.cpp:625, 745-775`).
   - Новый `FKSkinnedTriangleMeshElem` / `FPhysicsAssetUtils::GenerateSkinnedTriangleMesh`: `Chaos::FSkinnedTriangleMesh` Нет лучей, это для ткани.
3. Выпекайте ударную сетку на вид (20-40 k треугольников из LOD2 или выделенного децимации) в `UDataAsset`: Позиции реф-позы, УФ0, 4 индекса костей и веса, треугольники:

```cpp
TArray<FMatrix44f> R2L;  Mesh->CacheRefToLocalMatrices(R2L);     // ref pose -> component space, this frame's pose
const FTransform W = Mesh->GetComponentTransform();
const FVector3f O(W.InverseTransformPosition(Start)), E(W.InverseTransformPosition(End));
// ParallelFor: skin positions = sum(w * R2L[b].TransformPosition(p)); then Moeller-Trumbore on all triangles.
// Keep: all hits sorted by t (entry, exit), barycentrics -> UV, RefPos = interpolated ref-pose position, dominant bone.
```
Оценивается ниже 1 мс [U], только когда след уже коснулся животного. Никаких кухонных флагов не требуется, в отличие от буферов рендеринга чтения (`FSkeletalMeshLODInfo::bAllowCPUAccess`, Ложь по умолчанию).

4. Жизненные органы: capsules/ellipsoids в костном пространстве в одном и том же информационном активе (сердце, легкие, мозг, позвоночник, печень, бедренная кость). Пройдите сегмент луча между входом и выходом через них. Это также дает путь раны для трофейного экрана.

## 7. Кожа, раны, влажность, вторичное движение

### затенение

- `r.Substrate` По умолчанию 0 для проекта без настройки (`RenderUtils.cpp:2069`). Рецепт ниже предназначен для устаревших моделей затенения; с Substrate на них переоборудованы. Решите один раз для всего проекта.
- **`MSM_SubsurfaceProfile`** + `USubsurfaceProfile` Актив, сделанный в командной строке (`Classes/Engine/SubsurfaceProfile.h`), назначенный `UMaterialInterface::SubsurfaceProfile`. Шкала Opacity распыляет шкалы: 0,1-0,2 по шкалам, 0,6-1,0 по рту, языку, векам, горлу, помётам [U] `ScatterRadius` 1.2 см - кожа человека; начинается с 0.4-0.6. Две зеркальные доли профиля (`Roughness0` 0.75, `Roughness1` 1.30, `LobeMix` 0,85) дают лучший влажный блеск, чем Default Lit.
- Двусторонний листва для перьев и тонких мембран, а не для кожи. Предшествующая кожа - старое приближение без пользы здесь.
- Туннельный с `r.SSS.Quality`, `r.SSS.HalfRes`, `r.SSS.Scale`. Стоимость экран-пространство и только для плитки с пикселями профиля.
- Набор текстуры для каждого вида (8к, где это возможно, или 4к + детали): базовый цвет, нормальный, упакованный AO/roughness/cavity, маска региона. Три детали нормальны (большие чешуйки, галька, морщины), наклеены на UV1 с постоянной плотностью текселя, смешаны с маской области, выцветли на расстоянии, чтобы избежать искривления под TSR.

### Раны: два слоя

**Слой А, острый**: `UMaterialExpressionPreSkinnedPosition` является входным vertex-shader (`Config/BaseMaterialExpressions.ini:1074`), Путешествуйте по нему `VertexInterpolator` для пиксельного шейдера. Nanite заполнять его (`NaniteVertexFactory.ush:244`). Материальный экземпляр получает до 8 векторов `Wound0..7` = положение ref-pose в см + радиус, и второй набор с направлением, возрастом и семенем. Для каждой раны вычислите расстояние в пространстве ref, добавьте шум и выходное отверстие (темное, нормальное согнутое внутрь), разорванный обод, мокрое красное кольцо. Оно остается прилипшим к коже в любой позе и не нуждается в UV Стоимость - это цикл 8 в пользовательском узле; используйте статический переключатель или `WoundCount` Ветвь так здоровы животные пропустить.

**Слой B, распространяющийся**: один `UTextureRenderTarget2D` Животное, которое нуждается в, `UKismetRenderingLibrary::CreateRenderTarget2D(World, 1024, 1024, RTF_RGBA8)`: R кровь, G грязь, B влажность, A dirt/dust. Около 4 MB В каждом из них по 6 человек, которые будут находиться в непосредственной близости от животных, — говорится в сообщении `BeginDrawCanvasToRenderTarget` + `UCanvas::K2_DrawMaterialTriangle(Material, TArray<FCanvasUVTri>)`: нарисуйте треугольники сетки вблизи раны в UV Пространство, с положением ref, пройденным через цвет вершины или второй UV, Сплэтс Кросс UV Швы. Кровь бежит: спуститься по сетке попадания в направлении тяжести от раны и нарисовать небольшие квадроциклы в течение нескольких секунд.

Глобальная влажность (дождь, ватерлиния) и снег не нуждаются в цели: используйте пользовательские примитивные данные (`SetCustomPrimitiveDataFloat`) для количества осадков, высоты ватерлинии, высоты грязи; сравнить с Ref-pose или мировой высоты. Мокрый = базовый цвет х 0,6, шероховатость к 0,15-0,25, детали нормализованы, плюс капельный шум.

Ловушки: цель рендеринга теряет контент только при изменении размера или выпуске, но mips по умолчанию выключены, поэтому включите `bAutoGenerateMips` Создавайте динамические экземпляры материала один раз при нерестилище, а не на первом выстреле (стукач, а изменяющиеся материалы воссоздают прокси-сервер)).

### Вторичное движение

Делайте это в прокси с дополнительными костями после основного раствора: демпфированные пружины в компонентном пространстве (брюшко), горло, щека, выпуклость бедра и теленка, хвостовая часть, хлопья, crest). Двигайте мышечные кости с углов сустава (выпуклость кальфа = f (колено)), ankle), скольжение лопатки = f (качели ног))), Затем добавьте импульс удара при каждом падении, который перемещается вверх по ноге. 12-20 дополнительных костей на вид]. Интегрируйтесь с фиксированными подэтапами (например, 120 Гц), поэтому запись на фиксированном шаге равна живой игре. ML Deformer и Deformer Graph исключены Nanite.

## 8. Перья и спуск

| Вариант | выносить приговор |
|---|---|
| жених / HairStrands | **Rejected.** `GroomManager.cpp:683`: "связывающий Nanite Сетка не поддерживается Nanite путь жениха `r.HairStrands.Nanite` является экспериментальным и с его помощью текст работает только для несимулированных женихов и "несовместим с женихом связывания"" (`GroomAsset.cpp:125`). Это заставит пернатый вид быть не-Nanite и добавить видимость волос, тень и освещение для до 15 животных |
| Карты жениха | Тот же связывающий путь, замаскированный перенасыщением |
| Оболочка / Фин | Много слоев замаскированной натяжки, без силуэтов перьев |
| **Реальная геометрия перьев, Nanite скинувшийся** | **Избранный** |

Для справки, жених может быть сделан без файлов: заполнить `FHairDescription` (`AddStrand`, `AddVertex`, атрибуты из `HairAttributes.h`), затем `FHairStrandsImporter::ImportHair(FHairImportContext, FHairDescription&, ...)` (`HairStrandsEditor`), связывание с `UGroomBlueprintLibrary::CreateNewGroomBindingAsset(Groom, SkelMesh, 100, nullptr, 0)`. Алембия экспортируется Blender. Плагин отключен по умолчанию.

рецепт:

- Отдельная скелетная сетка `SK_Deino_Feathers` на том же скелете, собственный компонент, прикрепленный к телу, `Feathers->SetLeaderPoseComponent(Body)`. Он копирует финальную позу лидера, включая рэгдолла. Отдельная сетка = отдельная Nanite Настройки и материал.
- `N.ShapePreservation = ENaniteShapePreservation::PreserveArea` только на перьевой сетке: он останавливает оперение от истончения с расстоянием (`EngineTypes.h:3266`). `Voxelize` потребности `r.Nanite.AllowVoxels` и позволяет одну кость на кирпич вокселя; не для героя животного.
- Графики, Дейноних [У]: 8-12 к контурным перьям х 30-60 треугольников, 150-250 крупных (крыло, хвостовой вентилятор) х 600-1500, щетинки на морде. Всего 0,6-0,9 М. Галлимимус вниз: 40-80 к суженным изогнутым пучкам х 6-12 треугольников над шеей, спиной и руками, всего 0,5-0,8 М.
- Каждое перо представляет собой слегка изогнутую полосу с поднятым валом и 2-4 реальными разломами. **непрозрачный**, Барбы приходят с обычной карты и анизотропных полос в шероховатости и цвете.
- **Вес: целое перо жестко к одной кости** (или одинаковые веса для всех его вершин, скопированные с кожи у корня. Тогда он никогда не изгибается, как резина, а скопления остаются ниже 16 костей. Большие крылья и хвостовые перья получают свои собственные кости (20-30) для складывания, раскладывания и рифления.
- Сортируйте перья вдоль тела перед написанием индексного буфера, чтобы кластеры были локальными.
- Угроза или тревожный гул: поворот перьевых «тянутых» костей (6-10 участков) на несколько градусов. Кожа под перьями темная, поэтому зазоры выглядят как тень.
- Материал: `MSM_TwoSidedFoliage` с небольшим подповерхностным цветом для краев подсветки, двусторонний. Иридескент: оттенок по `dot(N,V)` в основании colour/specular.
- Ветер и дождь: маленький WPO Близкий вариант, потому что WPO включает программируемый растр. В противном случае используют кости тракта.
- трассировка лучей: LOD2 пера = 10-20 k треугольников; помните равные сечения.
- `bUseBoundsFromLeaderPoseComponent = true`, и немного вырастить границы тела для крыльев и хвостового вентилятора (`SetBoundsScale(1.15f)`).

Риск: при 100-300 м могут мерцать тысячи тонких непрозрачных форм TSR Не держись, толстяк LOD перья или выключите компонент пера с расстояния более 120 м и используйте текстуру тела с окрашенным оперением.

Fallback: 3-5 к перьевые карты, в маске, на не--Nanite Скелетная сетка с треугольниками 60-100 к.

## 9. Глаза

- Одно непрозрачное сетчатое отверстие на глаз внутри сетки тела (остается) Nanite): склера + выпуклая роговица как одна гладкая поверхность, 3-5 k треугольников, кость `eye_l/r` с оси X вдоль взгляда, плюс upper/lower Крышка и ницитирующие мембранные кости. Добавить тонкую непрозрачную влажную полоску (слезную линию) вдоль крышек с шероховатостью 0,05.
- **`MSM_Eye`** (Нужен профиль подповерхностного слоя. Дополнительные значки: Маска Айрис (`CustomData0`), Расстояние Айрис (`CustomData1`), Нормальный через `ClearCoatNormalCustomOutput` Узел, плоскость радужной оболочки, нормальная `TangentOutput` (`Shaders/Private/ShadingModelsMaterial.ush:147-200`). Отдельная нормальная радужка компилируется только с `r.IrisNormal=1` (настройка проекта, изменения шейдеров; `DeferredShadingRenderer.cpp:244`). Установите его; без него используется только расстояние до радужной оболочки и касательный выход.
- Преломление без прозрачности, в материале: преломление вектора зрения при нормальной роговице (IOR 1.336), пересекает его с плоскостью радужной оболочки на глубине `d` ниже лимба, преобразуйте смещение в радужную оболочку UV. Двигатель не имеет готовой функции в `/Engine/Functions`; Записать его в Custom Node:

```hlsl
// V: surface->camera, N: cornea normal, G: gaze axis (all world), R: limbus radius cm, d: iris depth cm
float eta = 1.0 / 1.336;
float3 T = refract(-V, N, eta);
float  h = d * sqrt(saturate(1 - r01 * r01));     // r01 = distance from the eye axis / R
float3 o = T * (h / max(dot(T, -G), 0.2));
o -= G * dot(o, G);                               // keep the part in the iris plane
return UV + float2(dot(o, AxisU), dot(o, AxisV)) / (2 * R);
```
- Разрезной или круглый зрачок по видам: масштабная радужная оболочка UV вокруг центра в виде `Pupil` параметр, приводимый в движение уровнем света и сигнализацией, AO от крышек (умножение по расстоянию до линии крышки в УФ2). Спекулярная: шероховатость 0,03-0,08 на роговице. Под Lumen Небольшое яркое солнце или огненный блеск происходят от аналитических огней, поэтому глазу всегда нужен прямой источник света или излучающий термин.
- **Блеск петуха**: свет возвращается к своему источнику, поэтому он виден только тогда, когда зритель находится рядом со светом (лампа, морда, костер позади игрока) CPU на одно животное: `Shine = LightAtEye * pow(saturate(dot(dirEyeToCamera, dirEyeToLight)), 200) * smoothstep(0.5, 0.8, dot(gaze, dirEyeToCamera)) * Darkness`, Передайте это как пользовательские примитивные данные и умножьте на **преломленный** Маска зрачка в Эмиссиве (зелено-золотой для травоядных, янтарно-красный для тероподов). Добавить слабый лунный термин для крошечного блика. На расстоянии зрачок находится ниже одного пикселя: поднять эмиссив с расстоянием так, чтобы общий свет оставался постоянным, зажать его, чтобы избежать мерцания цветения.
- Обратная связь для крайних крупным планом: отдельные не-Nanite Компонент роговицы с полупрозрачным преломляющим материалом. Он сортируется с другой полупрозрительностью и стоит пропуска, поэтому только для трофейной камеры.

## 10. Настройки для добавления

```ini
[/Script/Engine.RendererSettings]
r.Nanite.AllowSkinnedMeshes=1          ; default 1
r.SkinCache.CompileShaders=True        ; required if r.RayTracing=True, fatal otherwise
r.IrisNormal=1                         ; separate iris normal for MSM_Eye, recompiles shaders
r.GPUSkin.Support16BitBoneIndex=False  ; default, keep < 256 bones
[SystemSettings]
r.SkinnedMesh.RenderNanite=1           ; default 1, set 0 for an A/B test
r.SkeletalMesh.ThrottleNaniteRayTracingUpdates=4  ; default 0 = no limit
r.SSS.HalfRes=1                        ; default 1, compare with 0 for recording
```
компонент: `SetForcedLOD(1)`, `bPerBoneMotionBlur = true` (default), `SetGenerateOverlapEvents(false)`, `bCastDynamicShadow = true`.

## 11. Порядок работы и проверки

1. Дымовая проба: 3-костная трубка из 200 к треугольников через коммандлет, сохраненная, загруженная в упакованную игру, Nanite на, кости, перенесенные из прокси. Это доказывает 80% риска.
2. Тест производительности с манекенами из 1,5 М треугольников х 15 экземпляров перед скульптурной детализацией. Если он не подходит, уменьшите влияния до 4 и количество до 0,7 М.
3. T. rex end to end (поход, наклон) IK, ударить сеткой, ранить, рэгдолл, спать, а затем повторно использовать для остальных шести.
4. Перья в последний раз, на Дейноних.

Не проверено, тест на ранней стадии: компиляция кода выше; Nanite скинувшийся `PreserveArea` качество; стоимость кадра чего угодно; `VertexInterpolator` + `PreSkinnedPosition` на Nanite - скинированный материал (обе части существуют в источнике, комбинация не была запущена)); FBX поведение оси.
