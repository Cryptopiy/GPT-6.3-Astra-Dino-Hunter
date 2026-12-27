> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](nanite_foliage.md).

# Nanite листва в UE 5.8.2 (лес, папоротники, кусты, трава, ветер))

Прочитайте из установленных источников (Build.version = 5.8.2), CL 56702186) и из двоичных заголовков отгруженных активов.
Тэги: **[SRC]** Посмотреть источник, **[ASSET]** Расшифровывается с .uasset bytes, **[DOC]** Эпическая страница, **[FORUM]** Пользовательский отчет, **[EST]** Моя оценка, должна быть профилирована.
Скриншоты из Path: `RT`=Engine/Source/Runtime, `DEV`=Engine/Source/Developer, `SH`=Engine/Shaders, `PLG`=Engine/Plugins/Experimental, `PVE`=PLG/ProceduralVegetationEditor.

## 0. Решение

| слой | Представительство | Ветер | Тени |
|---|---|---|---|
| Хвойные, осины, большие кусты | `USkeletalMesh` **Nanite сборка** (trunk+limbs = базовая сетка, twigs = экземплярные части), Voxelize, непрозрачный; нарисованный `UInstancedSkinnedMeshComponent` (ISKM) | **DynamicWind** (GPU skinning) | VSM, Анимация только рядом с камерой |
| Ферны, маленькие кусты | `UStaticMesh` Nanite, Непрозрачная геометрия, Voxelize; `UInstancedStaticMeshComponent` (ISM) | маленький WPO, `WorldPositionOffsetDisableDistance` 25-30 m | VSM на, `Rigid` признание недействительным |
| Трава, помет, цветы | то же самое ISM, сгустки 200-800 трис, отбор 60-90 м | WPO, отключать на 20-25 м | VSM Отключайся, контактируй только с тенью |

**Начните с хвойника, который поставляется с двигателем.** `PVE/Content/SampleAssets/StarterContent/ConiferTree_01/PVE_Conifer_01.uasset` Норвежская ель: скелет Nanite сборка, непрозрачные иглы в виде геометрии, вокселиза, 938 костей, 1053 экземпляра деталей, данные о ветре уже прикреплены. Это как полезный актив, так и ссылка для сравнения наших собственных деревьев с.

**Обсуждение Fallback** (если скиннинг или DynamicWind неправильное поведение: один и тот же генератор записывает статический сбор (`ApplyToStaticMesh`) нарисованный ISM, Багаж без ветра, свет WPO на ветках в пределах около 40 м. Сохранить выход генератора-агностика (массивы + список деталей + скелет), чтобы переключатель был одним флагом. Если сами сборки выходят из строя, испечь один слитый Nanite статическую сетку на дерево с Voxelize или PreserveArea.

Почему скины и нет WPO Для деревьев: Epic рекомендует [DOC]: плотные границы кластера, и все дерево остается в фиксированной функции растровой корзины. DynamicWind Стоимость не зависит от количества деревьев (раздел 3)).

## 1. Сборки и воксели

### Переключатели (все) `ECVF_ReadOnly`: Ini Only, перезапуск)
```ini
; Config/DefaultEngine.ini
[/Script/Engine.RendererSettings]
r.Nanite.Foliage=1            ; default 0. = assemblies + voxels. Property bEnableNaniteFoliage, "Experimental"
```
- `RT/Engine/Private/Rendering/NaniteResources.cpp:118-134` объявляет `r.Nanite.Foliage`, `r.Nanite.AllowAssemblies`, `r.Nanite.AllowVoxels` (Все по умолчанию 0). `RT/RenderCore/Private/RenderUtils.cpp:1370-1386`: `NaniteAssembliesSupported()` = Фолиаг OR AllowAssemblies; `NaniteVoxelsSupported()` = Фолиаг OR AllowVoxels.
- Флаг находится в Nanite DDC ключ (`NaniteBuilder.cpp:119-134`) и в шейдерных ключах (`Shader.cpp:2966`). **Установите его перед первым созданием актива**, Или все перестраивается.
- Побочный эффект: он также включается TSR тонкой геометрии обнаружения (`TemporalSuperResolution.cpp:489-502`). Хорошие иглы, затраты TSR Время. Инвалидность `r.TSR.ThinGeometryDetection=-1` если это необходимо.
- Потребности кожи `r.Nanite.AllowSkinnedMeshes=1` (По умолчанию 1).

### Модель данных: `RT/Engine/Classes/Engine/NaniteAssemblyData.h`
- `FNaniteAssemblyData { TArray<FNaniteAssemblyPart> Parts; TArray<FNaniteAssemblyNode> Nodes; }` (:99)
- `FNaniteAssemblyPart { FSoftObjectPath MeshObjectPath; TArray<int32> MaterialRemap; }` (:77), пустая карта = 1:1
- `FNaniteAssemblyNode { int32 PartIndex; ENaniteAssemblyNodeTransformSpace TransformSpace; FTransform3f Transform; TArray<FNaniteAssemblyBoneInfluence> BoneInfluences; }` (:45)
- храниться в `FMeshNaniteSettings::NaniteAssemblyData` (`EngineTypes.h:3386`): `UStaticMesh::GetNaniteSettings()` (`StaticMesh.h:855-864`), `USkeletalMesh::NaniteSettings` (`SkeletalMesh.h:964`).

### Строитель: экспериментальный плагин не нужен
`FNaniteAssemblyDataBuilder` находится в **Модуль двигателя**, `WITH_EDITOR` (`RT/Engine/Public/NaniteAssemblyDataBuilder.h:14`):
`FindOrAddPart(const FSoftObjectPath&, int32 MaterialSlotGroup=0)`, `AddNode(int32 PartIndex, const FTransform3f&, ENaniteAssemblyNodeTransformSpace, TArrayView<const FNaniteAssemblyBoneInfluence>)`, `AddMaterialSlot(const FMaterialSlot&)`, `RemapPartMaterial(Part, LocalIdx, MaterialIdx)`, `ApplyToStaticMesh(UStaticMesh&, CommitParams)`, `ApplyToSkeletalMesh(USkeletalMesh&, CommitParams)`.
`PLG/NaniteAssemblyEditorUtils` Обернуть его только для Blueprint/Python (`UNaniteAssemblyStaticMeshBuilder::BeginNewStaticMeshAssemblyBuild / AddAssemblyParts / FinishAssemblyBuild`, То же самое для Skeletal. Используйте только из редактора Python.

### Правила и ограничения [SRC]
- Максимально 65535 узлов на сборку (`NaniteDefinitions.h:115-116`, ошибка в `NaniteAssemblyBuild.cpp:351`). Никаких собраний собраний (:314)).
- **Базовая сетка не должна быть пустой**: `StaticMeshBuilder.cpp:195` не справляется с "Описание пустой сетки". Положите в нее ствол и конечности.
- Скелетная сборка нуждается в скелетных частях (достаточно одной «корневой» кости) и существующей базовой сетке со скелетом **жесткий** и следуют за костями его узла.
- Части, наследуемые от собрания: ShapePreservation, bЭксплицитные тангенты, bLerpUV, NumRays, bСепарабельный, bVoxelNDF, bVokselOpacity, MaxEdgeLengthFactor (`NaniteHelper.cpp:33-49`). В каждой из них (в том числе и в сборке) есть части, которые перестраиваются, TODO в том же месте), поэтому держите детали на 2-15k трис.
- Части загружаются как `ECookLoadType::EditorOnly` (`StaticMesh.cpp:10571`): Они запекаются и не нуждаются в приготовлении пищи для сборки.
- Макс 4 UV Каналы выживают в Nanite (`NANITE_MAX_UVS`), 64 раздела материала. FMeshDescription позволяет 8.

### Воксель
`ShapePreservation = ENaniteShapePreservation::Voxelize` (`EngineTypes.h:3266`). В этом DAG Группа становится вокселями только тогда, когда размер вокселя ниже ошибки упрощения треугольника (`ClusterDAG.cpp:1489-1550`), Так что вблизи LOD остаются треугольники NumRays=64, VoxelLevel=0, RayBackUp=0, bVoxelNDF=true, bVokselOpacity=false at defaults [DOC]. Отгруженный хвойный также устанавливает `bSeparable=true` [ASSET].
- **Воксельные кластеры всегда идут в стационарный растровый бин** (`SH/Private/Nanite/NaniteAttributeDecode.ush:412-441`): **нет WPO, Без маски непрозрачности** there. WPO Должно быть, вымерли до того, как воксельные капли; замаскированные карты стали твердыми. Еще одна причина непрозрачной геометрии.
- **С bVoxelNDF цвет вершины ALPHA Вокселы перезаписаны** (`Cluster.cpp:2109-2120`). Не держи AO/wind/season маски в вершине альфа; использование RGB или UV1.
- Материальные потребности `MATUSAGE_Voxels`, в противном случае секция бесшумно отображает материал по умолчанию (`NaniteResources.cpp:1010, 2652`).
- Нет вокселей в трассировке лучей (`NaniteVertexFactory.ush:1340`); RT Использует Fallback Mesh.

## 2. Создание сеток из кода (командлет редактора))

Модуль редактора Build.cs: `"Core","CoreUObject","Engine","UnrealEd","MeshDescription","StaticMeshDescription","SkeletalMeshDescription","SkeletalMeshUtilitiesCommon","AnimationCore","AssetRegistry"`, плюс `"DynamicWind"` Данные о ветре. Модуль игры: `"DynamicWind"` (Модуль Runtime, LoadingPhase PostConfigInit). `.uproject` Плагины: `DynamicWind` включенный; `ProceduralVegetationEditor` только в том случае, если его содержание используется на месте.

### 2а. Статическая сетка, факультативно сборка
```cpp
#include "Engine/StaticMesh.h"
#include "StaticMeshAttributes.h"
#include "NaniteAssemblyDataBuilder.h"
#include "StaticMeshCompiler.h"

struct FGenMesh {                      // one entry per render vertex
  TArray<FVector3f> P, N; TArray<TArray<FVector2f>> UV; TArray<FLinearColor> C;
  TArray<uint32> Idx; TArray<int32> TriMat;                 // TriMat.Num()==Idx.Num()/3
  TArray<UMaterialInterface*> Mats; TArray<FName> Slots; };

static void FillMD(FMeshDescription& MD, FStaticMeshAttributes& A, const FGenMesh& G)
{
  auto Pos=A.GetVertexPositions(); auto Nrm=A.GetVertexInstanceNormals();
  auto Uv=A.GetVertexInstanceUVs(); auto Col=A.GetVertexInstanceColors();
  auto Slot=A.GetPolygonGroupMaterialSlotNames();
  Uv.SetNumChannels(G.UV.Num());
  MD.ReserveNewVertices(G.P.Num()); MD.ReserveNewVertexInstances(G.P.Num());
  MD.ReserveNewTriangles(G.TriMat.Num());
  TArray<FPolygonGroupID> PG;
  for (FName S : G.Slots) { FPolygonGroupID Id=MD.CreatePolygonGroup(); Slot[Id]=S; PG.Add(Id); }
  TArray<FVertexInstanceID> VI; VI.Reserve(G.P.Num());
  for (int32 i=0;i<G.P.Num();++i) {
    FVertexID V=MD.CreateVertex(); Pos[V]=G.P[i];
    FVertexInstanceID I=MD.CreateVertexInstance(V); VI.Add(I);
    Nrm[I]=G.N[i]; Col[I]=FVector4f(G.C[i]);
    for (int32 u=0;u<G.UV.Num();++u) Uv.Set(I,u,G.UV[u][i]); }
  for (int32 t=0;t<G.TriMat.Num();++t) {
    FVertexInstanceID T[3]={VI[G.Idx[t*3]],VI[G.Idx[t*3+1]],VI[G.Idx[t*3+2]]};
    MD.CreateTriangle(PG[G.TriMat[t]],T); }
}

UStaticMesh* BuildStatic(const FString& Pkg, const FGenMesh& G, FNaniteAssemblyDataBuilder* Asm)
{
  UPackage* P=CreatePackage(*Pkg);
  UStaticMesh* SM=NewObject<UStaticMesh>(P,*FPackageName::GetShortName(Pkg),RF_Public|RF_Standalone);
  SM->SetLightingGuid(); SM->SetNumSourceModels(1);
  FMeshBuildSettings& B=SM->GetSourceModel(0).BuildSettings;
  B.bRecomputeNormals=false; B.bRecomputeTangents=true; B.bUseMikkTSpace=false;
  B.bGenerateLightmapUVs=false; B.bUseFullPrecisionUVs=true;
  TArray<FStaticMaterial> M;
  for (int32 i=0;i<G.Mats.Num();++i) M.Emplace(G.Mats[i],G.Slots[i],G.Slots[i]);  // imported slot name must match
  SM->SetStaticMaterials(M);
  FMeshDescription* MD=SM->CreateMeshDescription(0);
  FStaticMeshAttributes A(*MD); A.Register(); FillMD(*MD,A,G);
  for (int32 i=0;i<M.Num();++i) SM->GetSectionInfoMap().Set(0,i,FMeshSectionInfo(i));
  SM->GetOriginalSectionInfoMap().CopyFrom(SM->GetSectionInfoMap());
  SM->CommitMeshDescription(0);
  FMeshNaniteSettings& NS=SM->GetNaniteSettings();
  NS.bEnabled=true; NS.ShapePreservation=ENaniteShapePreservation::Voxelize;
  NS.FallbackTarget=ENaniteFallbackTarget::RelativeError; NS.FallbackRelativeError=2.f;
  if (Asm) Asm->ApplyToStaticMesh(*SM);        // rewrites StaticMaterials from the builder's slots
  SM->bSupportRayTracing=false;                // only if Lumen HWRT is not used
  SM->Build(true); FStaticMeshCompilingManager::Get().FinishAllCompilation();
  SM->PostEditChange(); return SM;             // then UPackage::SavePackage with FSavePackageArgs
}
```
Описание сборки (та же, что и в случае скелета)):
```cpp
FNaniteAssemblyDataBuilder B;
const int32 Bark  =B.AddMaterialSlot(FNaniteAssemblyDataBuilder::FMaterialSlot(BarkMI,  TEXT("Bark")));   // base slots first,
const int32 Needle=B.AddMaterialSlot(FNaniteAssemblyDataBuilder::FMaterialSlot(NeedleMI,TEXT("Needle"))); // same order as the base mesh
const int32 Part=B.FindOrAddPart(FSoftObjectPath(TwigMesh));
B.RemapPartMaterial(Part,0,Needle); B.RemapPartMaterial(Part,1,Bark);
for (const FTwig& T : Twigs) {                 // BoneInfluences only for skeletal
  FNaniteAssemblyBoneInfluence Inf; Inf.BoneIndex=T.Bone; Inf.BoneWeight=1.f;
  B.AddNode(Part,T.Xform,ENaniteAssemblyNodeTransformSpace::Local,bSkeletal?MakeConstArrayView(&Inf,1):TConstArrayView<FNaniteAssemblyBoneInfluence>()); }
```
Ловушки:
- Цвета Vertex проходят через `FLinearColor::ToFColor(true)` (`StaticMeshBuilder.cpp:1708`): Для линейной маски M храните значение, которое sRGB-кодирует в M (т.е. sRGB-декодирует его первым), или поместите маски в УФ-излучение.
- Сохраняйте и полностью стройте детали перед сборкой; он загружает их по пути и ждет.
- Названия слотов для материала базы и строителя должны совпадать и быть уникальными; конструктор перенумерует дубликаты.
- `ApplyTo*` Возвращается ложным, когда нет parts/nodes, и для скелетной сетки без описания сетки.

### 2b. Скелетный вариант
Официальный конвертер: `FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(USkeletalMesh*, TArrayView<const FMeshDescription*>, const FReferenceSkeleton&, const FInitializationParams&)` (`DEV/SkeletalMeshUtilitiesCommon/Public/StaticToSkeletalMeshConverter.h`; Старая перегрузка с параметрами кипения обесценивается в 5,8).
```cpp
USkeleton* Sk=NewObject<USkeleton>(SkPkg,*SkName,RF_Public|RF_Standalone);
{ FReferenceSkeletonModifier Mod(Sk);          // scoped, commits in the destructor
  for (const FBone& b : Bones)                 // parents first
    Mod.Add(FMeshBoneInfo(b.Name,b.Name.ToString(),b.Parent), b.LocalXform); }  // LOCAL to parent
FMeshDescription MD; FSkeletalMeshAttributes A(MD); A.Register();
FillMD(MD,A,G);                                // FSkeletalMeshAttributes derives from FStaticMeshAttributes
auto W=A.GetVertexSkinWeights();
for (int32 v=0;v<G.P.Num();++v) W.Set(FVertexID(v), UE::AnimationCore::FBoneWeights::Create(BoneIdx[v],BoneW[v],2));
FStaticToSkeletalMeshConverter::FInitializationParams Params;
Params.Materials=SkelMats;                     // FSkeletalMaterial(MI,Slot,Slot)
USkeletalMesh* SK=NewObject<USkeletalMesh>(Pkg,*Name,RF_Public|RF_Standalone);   // must be empty
const FMeshDescription* L[]={&MD};
FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(SK,L,Sk->GetReferenceSkeleton(),Params);
SK->SetSkeleton(Sk); Sk->MergeAllBonesToBoneTree(SK); Sk->SetPreviewMesh(SK);
SK->NaniteSettings.bEnabled=true; SK->NaniteSettings.ShapePreservation=ENaniteShapePreservation::Voxelize;
AttachWind(SK);                                // section 3
B.ApplyToSkeletalMesh(*SK); SK->PostEditChange();
FSkinnedAssetCompilingManager::Get().FinishAllCompilation();   // save mesh AND skeleton
```
Реализация ссылок: `PLG/DynamicWind/.../DynamicWindBlueprintLibrary.cpp:223-335` (сетчатое дерево для сетки скелета) и `PVE/.../PVExportHelper.cpp:904-1110, 1349-1640` (PVE Экспорт: база через GeometryScript `CopyMeshToSkeletalMesh`, веточки, преобразованные в 1-костные скелетные сетки, один узел на ветку с одним костным влиянием, `Local` трансформировать пространство `DynamicWind::ImportSkeletalData`). Для нашего случая маршрут описания сетки избегает GeometryScript.

## 3. DynamicWind

- Плагин `PLG/DynamicWind`: модуль `DynamicWind` это **Время выполнения** (Работы упакованы), `DynamicWindEditor` Редактор. Самоописанный как "экстремально экспериментальный"".
- A GPU Compute Pass записывает костные матрицы **Скелет х 8 yaw ломтик**, Не в пример (`UDynamicWindData::GetUniqueAnimationCount` = 8, срез, выбранный из экземпляра yaw, `DynamicWindData.cpp:35-61`). 938 костей х 8 = 7,5 тыс. костей на вид. Эпические цитаты около 0,1 мс на 100 тыс. костей [DOC]. Последствия: деревья одного вида в одном и том же 45-градусном секторе движутся одинаково. Используйте случайные рыскания и 3-5 вариантов, **Каждый из них имеет свой собственный USkeleton** (Провайдер задействуется скелетом GUID и берет высоту от сетчатых границ, `DynamicWindProvider.cpp:218-252`).
- Нет player/dinosaur Взаимодействие, одно глобальное направление.

### Данные за дерево: `UDynamicWindSkeletalData` (`DynamicWindSkeletalData.h`), Данные пользователя по активам в Mesh
повернутый `DefaultTreeWindSettings` [ASSET]: 3 группы, все `Influence=0.6`, группа 0 `bIsTrunkGroup=true`. Предустановки саженцев и грунтовых рассадников: также 0,6, без группы ствола. Хвойник использует предустановку дерева.
```cpp
void AttachWind(USkeletalMesh* SK) {
  auto* D=NewObject<UDynamicWindSkeletalData>(SK);
  D->bIsEnabled=true; D->bIsGroundCover=false; D->GustAttenuation=0.f;
  auto& G0=D->SimulationGroups.AddDefaulted_GetRef(); G0.Influence=.6f; G0.bIsTrunkGroup=true;   // trunk
  for (int g=1;g<3;++g) D->SimulationGroups.AddDefaulted_GetRef().Influence=.6f;                 // limbs, sub-limbs
  // SimulationGroupBones: {group, TSet<bone>}; ExtraBonesData[bone]={chain origin bone, index in chain};
  // BoneChains[origin]={NumBones, ChainLength in cm}.  A bone missing from ExtraBonesData has influence 0.
  D->RecalculateSkeletalDataHash(); SK->AddAssetUserData(D); }
```
Пишите это сами, вместо того, чтобы звонить `DynamicWind::ImportSkeletalData` (`DynamicWindImportData.cpp:9`): вычисляет ChainLength из **местный** костные смещения (:58-61, :127), поэтому равномерно распределенная цепь получает около 0, а длинные конечности теряют замедление (диапазон шейдера 100,500 см)).

### Скелетные правила от шейдера (`DynamicWindEval.usf`)
- косточка **+X должен указывать вдоль ветви** в абсолютной позе связывания (:165). Вращение идентичности заставляет каждую конечность изгибаться вокруг неправильной оси.
- Не-пьяная кость, указывающая точно вверх или вниз, дает `normalize(cross(Forward,Z))` Нулевой вектор = NaN (:172) Наклон по крайней мере на 1 градус.
- Z up, происхождение на базе багажника (используется градиент высоты) BindPose.Высота z/ячеистая оболочка. Кость петля идет к корню: держите глубину ниже около 30.
- Бюджет костей [EST]: ствол 6-10, одна цепь 2-3 на основную конечность, всего 100-300. 938 также работает.

### Время выполнения
```cpp
FDynamicWindParameters P; P.WindDirection=Dir; P.WindSpeed=Speed /*0..100*/; P.WindAmplitude=1.f; P.WindTexture=WindTex;
GetWorld()->GetSubsystem<UDynamicWindSubsystem>()->UpdateWindParameters(P);
```
- `WindTexture`: x = низкочастотный шум, w = высокочастотная шумность, отобранная на mip 0 с прокруткой УФ-излучения, поэтому ей нужен TA_Wrap и `NeverStream`. Без него используется белая текстура и поток порывов постоянен: `PVE/Content/SampleAssets/Materials/MaterialFunctions/Textures/T_WindNoise`, `T_MultiGust_Perlin` (отгруженный BP использует последнее).
- Щит рендеринга удерживает структуру без GC ссылка: **держать WindTex в UPROPERTY** Для всего уровня.
- меняться WindSpeed резко перепрыгивает фазу (поток = Время x Скорость, :83). Бег медленно, или изменение амплитуды, которое можно сгладить.
- Время идет от `World->GetTimeSeconds()`, фиксированная пошаговая запись детерминирована, а пауза замораживает ветер.
- Сквозняки: `DynamicWind.Enable` (1, только для чтения), `.OverrideSpeed` (-1), `.OverrideAmplitude` (-1), `.OverrideRateOfChange` (0.5), `.UseSine` (Ложный, быстрый тест), `.PreferAsyncCompute` (false).

### Расстояние анимации = теневая стоимость
Один экземпляр сбрасывается, пока `max(P00,P11) * Radius / Distance >= S` (`SH/Private/Nanite/NaniteSkinningUpdateViewData.usf:31, 144-175`). S = компонент `AnimationMinScreenSize`; 0 Использование `r.Skinning.DefaultAnimationMinScreenSize` (**По умолчанию 0.1**); отрицательный = всегда.
- Для ели 25 м (R = 13 м), горизонтальной 75 градусов FOV в 16:9 (P11 = 2.32): S=0.1 дает **около 300 м** Оживленный лес, все это делает недействительным VSM страницы в каждом кадре для 80 м использования **S = 0.38**; для 1 м куста при 25 м, S = 0,09.
- За пределами этого расстояния деревья используют некожаную корзину в позе связывания, и их тени остаются кэшированными.
- `ShadowCacheInvalidationBehavior=Rigid/Static` делать **не** Прекратить инвалидизацию с помощью кожи Nanite случаи (`NaniteClusterCulling.usf:753-756` или `bIsDeforming`). Размер экрана — единственный контроль.
- **Винтовочный прицел**: зум умножает P11, так что 6x прицел оживляет 6x дальше и затопляет теневой кэш FOV набор изменений `S = S0 * P11/P11_base` через квар: оставьте деревья при значении компонента 0 и езжайте только `r.Skinning.DefaultAnimationMinScreenSize`. `SetAnimationMinScreenSize()` воссоздает состояние рендеринга компонента (`InstancedSkinnedMeshComponent.cpp:1190`).

### WPO на статической Nanite (только наземные растения)
- WPO придает материалу собственный программируемый растровый бин (вертикальная оценка, консервативные границы) в основном представлении и в VSM.
- `SetWorldPositionOffsetDisableDistance(cm)` (`StaticMeshComponent.h:489`); материал `MaxWorldPositionOffsetDisplacement` должен быть маленьким и ненулевым, чтобы держать границы плотными. `r.Shadow.Virtual.Clipmap.WPODisableDistance=1`, `.LodBias=3` (использовать 2) разрезать его в дальних клипмапах. `ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid` для работы WPO и прекращает свою недействительность.
- `r.Nanite.AllowProgrammableDistances=1` (неисправность) должны оставаться.

## 4. Перевернутый PVE содержание

спрашивали: Aspen/Hazel/Beech/Maple. **Эти четыре папки содержат только JSON данные роста: нет сетки, нет текстуры, нет материала** (`Tree_*/Instances/*.json`):

| папка | файлы (MB) |
|---|---|
| Tree_European_QuakingAspen_01 | QuakingAspen_01..04: 15.0, 9.0, 7.1, 4.0 |
| Tree_Common_Hazel_01 | Broadleaf_Hazel_01..05: 20.4, 7.2, 4.4, 3.6, 1.9 |
| Tree_European_Beech_01 | Бук_01..04: 14.0, 16.0, 9.5, 14.5 |
| Tree_Norway_Maple_01 | NorwayMaple_01..04: 11.8, 6.7, 5.6, 1.3 |

Они по-прежнему полезны: настоящий ветвистый скелет для нашего Python Генератор: `points.positions[]`; `points.attributes.{pscale,generation,lengthFromRoot,budNumber,...}.values[]` точка; `primitives.points[]` = Список точек по ветвям; `primitives.attributes.{branchNumber,branchParentNumber,branchHierarchyNumber,instancer_pivot,instancer_N,instancer_UP,instancer_scale,instancer_name,...}` = размещение листовых кластеров. QuakingAspen_04: 1492 балла, 54 ветви. Единицы и верхняя ось не проверены (проверить границы; шкала 0,03 предполагает метра)).

Готовые активы, `StarterContent/` [ASSET] (Источник треугольников):

| Актив | Тип | Контент |
|---|---|---|
| ConiferTree_01/PVE_Conifer_01 (4.4 MB) + Скелет | SkeletalMesh сборка | 53,0 М трис, основание 2266, 938 костей, 1053 узлов, 3 части |
| .../Instances/(SKM_)Conifer_Twig_01, _02, Branch_Dead_01 | Статические и скелетные пары | 13,2к (36 см), 4,5к (17 см)), **219k** трис |
| .../Textures | Texture2D 4096 - виртуальные текстуры | кора C + NAH, листва CA + NT; PVE Кора 2048 |
| DeciduousTree_01/PVE_Deciduous_Tree_01 | SkeletalMesh сборка | 5,9 М трис, 1564 кости, 801 узел, 5 веток (козлиная ива)) |
| Deciduous_Shrub_01/PVE_Deciduous_Shrub_01 | SkeletalMesh сборка | 4,5 М трис, 747 костей, 516 узлов |
| Plant_01/PVE_Plant_01 | SkeletalMesh сборка | 17.4k трис, 6 костей, 10 узлов (балсам)) |
| Presets/PVE_Preset_* | предустановленная | Spruce_01/02, Pine_01, Leaf_Tree_01..04, Shrub... ввод графа редактора, а не сетки |

Все листвы MIs перекрывают режим смешивания **непрозрачный** (родитель `MA_Foliage_Trees` хвойный MIs также выключает тесселяцию. Мертвая ветвь (219k) составляет более 80% исходных треугольников хвойного; поменяйте его на 5-10k в наших собственных вариантах.

**Материалы и сезоны.** `Materials/MasterMaterials/MA_Foliage_Trees` Есть флаги использования Nanite, Воксель, SkeletalMesh, InstancedStaticMeshes. `MF_HealthSeason` Смешивает базовый цвет с "Season Color" 1/2" использование масок для старения листьев, растений и деревьев плюс случайный элемент `Materials/MaterialFunctions/MPC_GlobalFoliageActor` (Дефолты: здоровье 10, сила сезона 0, насыщенность сезона 1, яркость сезона 0,5, глобальная влажность 0, случайная цветовая вариация 0, плюс старая WPO "Ветер..." значения. Параметры ветроэнергетики: Цвет сезона 1, Цвет сезона 2, Скидка на здоровье, Грубость... Ведите их с помощью `UKismetMaterialLibrary::SetScalarParameterValue(World, MPC, Name, Value)`. Там есть **Без снега и без листьев** Рекомендация: наш собственный мастер-материал (сезонная цветовая рампа, снег по мировым нормам и MPC, влажность), повторное использование отгруженных текстур; зимняя осина = вторая сборка без листовых узлов.

**Использовать его в проекте.** Плагин имеет модуль Runtime (`ProceduralVegetation`) и `CanContainContent`, отключен по умолчанию; включение его тянет Dataflow, GeometryScripting, PCG, DynamicWind.
1. На месте: включить плагин, ссылка `/ProceduralVegetationEditor/SampleAssets/StarterContent/...`. Ссылки на активы готовят как обычно.
2. **Предпочтительно: дублировать в /Игра** в комендантском (`IAssetTools::DuplicateAsset(Name, Path, Obj)`, `IAssetTools.h:451`; или `AdvancedCopyPackages`, :670) для сетки, скелета, частей, ИМ, текстур. Исправьте ссылки на копии (части являются мягкими дорожками внутри) `NaniteSettings.NaniteAssemblyData.Parts`), затем `SK->RemoveUserDataOfClass(UProceduralVegetationLink::StaticClass())` на сетке и скелете. Эта связь жестко ссылается на все PVE График и перетаскивает его в повара.
- Известный крушение: 5.8.0/5.8.1 Упакованные сборки, заявленные в RawIndexBuffer.h:198 из них `FPVLightDetection::BuildLeafMeshGeometry` через этот граф (UE-386321). **У нашего источника 5.8.2 уже есть охрана** (`PVLightDetection.cpp:97-107`). Удаление ссылки полностью исключает путь. Все еще тестируйте одну упакованную сборку раньше.

## 5.Время работы

```cpp
#include "Components/InstancedSkinnedMeshComponent.h"
auto* C=NewObject<UInstancedSkinnedMeshComponent>(Owner);
C->SetMobility(EComponentMobility::Static);
C->SetSkinnedAssetAndUpdate(TreeMesh);
C->SetTransformProvider(WindData);                       // UPROPERTY: NewObject<UDynamicWindData>(Owner)
C->SetNumCustomDataFloats(3);                            // before adding instances
C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
C->PrimaryComponentTick.bCanEverTick=false;              // see trap below
C->SetPrimitiveBoundsOverride(TileWorldBox);             // world-space box, expanded for wind; keep the component transform at identity
C->SetupAttachment(Owner->GetRootComponent());
TArray<int32> Anim; Anim.SetNumZeroed(Xf.Num());         // must match length; unused by DynamicWind
TArray<FPrimitiveInstanceId> Ids=C->AddInstances(Xf,Anim,/*bShouldReturnIds*/true,/*bWorldSpace*/false);
for (int32 i=0;i<Ids.Num();++i) C->SetCustomData(Ids[i],MakeArrayView(&Custom[i*3],3));
C->RegisterComponent();                                  // register last: one proxy creation
```
- **Клещевая ловушка** [SRC+FORUM]: ISKM наследники `bCanEverTick=true`; каждый клещ `RefreshBoneTransforms` звонки `UpdateBounds` над головой **Все случаи** Преобразование и динамические данные (`InstancedSkinnedMeshComponent.cpp:1267`, `CalcBounds` :1249. Пользователи сообщают о 180-550 мс игровой поток на 5.7.2. DynamicWind это GPU-только (`IsGpuOnly()`), Так что клещ не нужен. Делайте и то, и другое **и** переопределять границы.
- Немногие компоненты: один на вид вариант на 256-512 м плитки. Nanite ↑ Ссылки на инстанции на GPU, Небольшие компоненты стоят дорого CPU. Цель ниже 200 ISKM компоненты [EST].
- Наземные растения: равнина `UInstancedStaticMeshComponent` (`PreAllocateInstancesMemory`, `AddInstances(Transforms,false,false,false)`, объемный `SetCustomData(Start,End,Floats)`, `SetCullDistances`). HISM Добавить a CPU срубить дерево Nanite не использовать.
- Пределы: 16 777 216 экземпляров GPU Сцена (`SceneDefinitions.h:15`). 300 тыс. деревьев и растений не являются GPU Проблема сцены; стоимость — это кадр, в который они добавлены.
- Стриминг: создайте все деревья один раз за экраном загрузки. Поток только травы и папоротников: кольцо из 32-64 м плитки, пул компонентов, размещение на рабочих нитях, не более 1-2 плитки, зарегистрированных на кадр, перепишите целые плитки вместо добавления и удаления экземпляров.
- FastGeo (`PLG/FastGeoStreaming`): `UFastGeoContainer::CreateRuntime` (`Internal/FastGeoContainer.h:189`) создает прокси асинхронно, но заголовки являются внутренними и экспериментальными. Не нужны для одной карты; сохраняйте как план C для зацепок.
- Столкновение: не использовать ISKM/ISM 2D сетка стволов и нерестовых капсул в пределах около 60 м от плеера и динозавров; тест пули против сетки аналитически.
- Случайные и пользовательские данные по каждой отдельности компилируются только с InstancedStaticMeshes **или** InstancedSkinnedMesh использование (`HLSLMaterialTranslator.cpp:14827`). В материале Commandlet Call `UMaterial::SetMaterialUsage(EMaterialUsage)` для `MATUSAGE_Nanite, MATUSAGE_Voxels, MATUSAGE_SkeletalMesh, MATUSAGE_InstancedStaticMeshes, MATUSAGE_InstancedSkinnedMesh`. Сваренная игра не может добавить их позже.

### Lumen ловушка
с кожей Nanite иметь **Без дистанционных полей**: `bSupportsDistanceFieldRepresentation = false` (`NaniteResources.cpp:2684`). С программным обеспечением Lumen Скелетный лес не блокирует свет неба и не отражает его, за пределами следов экрана, а интерьер выглядит слишком ярким:
1. Добавить невидимый статический ISM с грубым непрозрачным прокси короны (300-1000 трис) на дерево: `SetHiddenInGame(true)`, `bAffectDynamicIndirectLighting=true`, `bAffectIndirectLightingWhileHidden=true` (`PrimitiveComponent.h:556-564`), `bAffectDistanceFieldLighting=true`, `CastShadow=true`, `bCastHiddenShadow=false`. Дистанционная полевая сцена в честь этого флага (`DistanceFieldObjectManagement.cpp:641`). Проверить с помощью Mesh distance field view.
2. Lumen аппаратное обеспечение RT: ISKM Прибавляется к RT сцена (`r.RayTracing.Geometry.InstancedSkeletalMeshes=1`) Если сетка поддерживает RT; Использует обратную сетку. BLAS Стоимость 12 GB не измеряется.
Статический сборочный запас имеет правильные поля расстояний и карты (построенные из деталей), `DistanceFieldAtlas.cpp:255-343`).

## 6. Коэффициент рамок: причины и бюджет

1. **Shadows.** анимированный или WPO Листва недействительна VSM Страницы в каждом кадре: обычно самый большой элемент [FORUM, Ограничьте расстояние анимации, остановитесь WPO, нет VSM для травы.
2. **Часть трансформирует переполнение.** `r.Nanite.MaxVisibleAssemblyParts` = 262 144 на отборочный проход (`NaniteShared.cpp:78`). Каждая видимая часть записывает 1 преобразование, но **3 Когда дерево обрезают** (`NaniteClusterCulling.usf:525-552`), так около 87 тыс. анимированных деталей = 83 полностью расширенных отгруженных хвойных. На перелив части устанавливается невидимый: **Ветки молча исчезают**. Установка 1048576 (48 байт каждый = 48) MB) и держать 300-800 узлов на дереве. Дальние деревья сваливаются в слившиеся кластеры и ничего здесь не стоят.
3. **Субпиксельная перенасыщенность.** Тысячи разъединенных игл в 128-три кластерах: HZB не могут отрезать за пористыми коронками.Сделать 5-15 см веточки с 1-4к трис, непрозрачную внутреннюю массу короны, отсутствие скрытых внутренних игл, 3-5-сторонние иглы.
4. **в маске, WPO, PDO или тесселяция** Оставьте растровый путь с фиксированной функцией. Деревья не должны иметь ни одного из них.
5. **Слишком много материалов**: каждый дополнительный raster/shading Бин стоит отправки. 2 на вид, общие родители.
6. **ISKM тиканье** (Раздел 5).

| Пропуск, выход 1440p, TSR около 67%, RTX 5070, 60 кадров в секунду | Бюджет [EST] |
|---|---|
| Nanite видимость (основной + пост)) | 2,5-3,5 мс |
| VSM Глубина, солнце | 3-4 мс |
| Базовый пропуск / Nanite затенение | 1,5-2 мс |
| Lumen + отражения | 3-3,5 мс |
| DynamicWind + Обновление кожи | ниже 0,3 мс |
| TSR с тонким геометрическим обнаружением | 1,5-2 мс |
| Все остальное | 2 мс |

Содержание бюджета [EST]: 40-80k деревья на карте, 600-1200 с гектара в плотных стендах; не более 5 хвойных + 3 осиновых варианта; 0,5-3 М исходных трис на дерево через 3-6 уникальных частей; 300-800 узлов; 100-300 костей. Ferns/bushes: 2-10k трис, 30-60k экземпляров в диапазоне, отбор на 120-150 м. Трава слипа: 200-800 трис, 100-200k экземпляров на 70 м. Если за бюджет: дистанция анимации сначала, то VSM Разрешение, затем радиус травы и плотность дерева.

```ini
[/Script/Engine.RendererSettings]     ; continued, project cvars
r.Nanite.Foliage=1
r.Shadow.Virtual.Enable=1
[SystemSettings]                       ; default -> recommended
r.Nanite.MaxVisibleAssemblyParts=1048576     ; 262144
r.Nanite.Streaming.StreamingPoolSize=1024    ; 512 MB
r.Nanite.MaxCandidateClusters=16777216       ; same as default; raise only if stats report overflow
r.Nanite.MaxVisibleClusters=4194304          ; same as default
r.Skinning.DefaultAnimationMinScreenSize=0.38 ; 0.1, scale with FOV
r.Shadow.Virtual.Clipmap.WPODisableDistance.LodBias=2 ; 3
r.Shadow.Virtual.DynamicHZB=1                ; 0. Its help text names "a forest with a static sun light"; costs HZB memory. Measure
r.Shadow.Virtual.MaxPhysicalPages=4096       ; 2048 (4096 = Epic scalability)
r.Shadow.Virtual.ResolutionLodBiasDirectional=-0.5 ; Epic scalability uses -1.5
r.Nanite.MaxPixelsPerEdge=1.0                ; 1.0; 1.5 = first emergency knob
```
Группы масштабируемости могут переопределять теневые значения: поместить их в проект `DefaultScalability.ini` ShadowQuality Движущееся солнце отменяет всю видеокарту: обновляйте ее шаг за шагом (например, каждые 10-20 с) во время воспроизведения, непрерывно только для записей.
Автодром, все по умолчанию: `r.Nanite.ShadowRaster.TimeBudgetMs`, `r.Nanite.PrimaryRaster.TimeBudgetMs`, `r.Shadow.Virtual.DynamicRes.TimeBudgetMs`. Полезен для игры, должен быть выключен для записи.
Запись: MaxPixelsPerEdge 0.5-0.7, DefaultAnimationMinScreenSize 0.1, WPO Расстояние x3, MaxPhysicalPages 8192.

Диагностика: `stat gpu`; `NaniteStats` (`r.Nanite.ShowStats 1`); `r.Shadow.Virtual.Stats 1`; просмотр режимов Nanite Voxels, Assemblies, Overdraw и другие VSM Захваченная страница; `r.Nanite.Culling.ShowAssemblyParts 0`; `r.InstancedSkinnedMeshes.ForceRefPose 1` Изоляция стоимости ветра.

## 7. Порядок работы и проверки
1. `r.Nanite.Foliage=1`, обеспечивать DynamicWind, D3D12 + SM6 `PVE_Conifer_01` в 5000 экземпляров по коду: проверяет сборки, воксели, ветер, клещ и тени перед написанием любого генератора.
2. Упаковка, которая тестируется один раз.
3. Командлет: части ветки -> сборка дерева -> данные ветра. Сравните метки с отгруженным деревом (NaniteTriangles, Кости).
4. Лог-греп после сборок: «Собрания не включены», «воксели не активированы», «слишком много преобразований», «нет костных влияний», «Пустое описание сетки»".
5. Ищите: черные или шашки (флаг использования), недостающие веточки (MaxVisibleAssemblyParts), растянутые конечности (NaN или оси кости), замороженные тени или качающиеся, отсекающие видимо (слишком большие)).

## 8.Не проверено
- Никакого кода здесь не было составлено; никакие сроки не были измерены на этой машине.
- PVE JSON единицы и ось; является ли `MA_Foliage_Trees` до сих пор имеет WPO Проводные; точные визуальные эффекты `MF_HealthSeason`.
- Память и BLAS Стоимость скелетной листвы в Lumen HWRT.
- скрытый Lumen Прокси: флаги подтверждены в источнике, результат не виден.

Источники вне двигателя: [Epic, Nanite Foliage](https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-foliage), [packaged crash thread](https://forums.unrealengine.com/t/procedural-vegetation-nanite-foliage-meshes-crash-packaged-project/2730886), [game thread slowdown thread](https://forums.unrealengine.com/t/severe-game-thread-slowdown-with-megaplants-nanite-foliage-at-scale-ue-5-7-2/2698484), [shadow cost thread](https://forums.unrealengine.com/t/low-performance/2680020).
