[Русский · машинный перевод](nanite_foliage.ru.md)

<!-- archive -->

# Nanite foliage in UE 5.8.2 (forest, ferns, bushes, grass, wind)

Read from the installed sources (Build.version = 5.8.2, CL 56702186) and from the binary headers of shipped assets. Nothing was compiled or run.
Tags: **[SRC]** seen in source, **[ASSET]** decoded from .uasset bytes, **[DOC]** Epic page, **[FORUM]** user report, **[EST]** my estimate, must be profiled.
Path shorthand: `RT`=Engine/Source/Runtime, `DEV`=Engine/Source/Developer, `SH`=Engine/Shaders, `PLG`=Engine/Plugins/Experimental, `PVE`=PLG/ProceduralVegetationEditor.

## 0. Decision

| Layer | Representation | Wind | Shadows |
|---|---|---|---|
| Conifers, aspens, big bushes | `USkeletalMesh` **Nanite assembly** (trunk+limbs = base mesh, twigs = instanced parts), Voxelize, opaque; drawn by `UInstancedSkinnedMeshComponent` (ISKM) | **DynamicWind** (GPU skinning) | VSM, animated only near the camera |
| Ferns, small bushes | `UStaticMesh` Nanite, opaque geometry, Voxelize; `UInstancedStaticMeshComponent` (ISM) | small WPO, `WorldPositionOffsetDisableDistance` 25-30 m | VSM on, `Rigid` invalidation |
| Grass, litter, flowers | same ISM, clumps of 200-800 tris, cull 60-90 m | WPO, disable at 20-25 m | VSM off, contact shadow only |

**Start from the conifer that ships with the engine.** `PVE/Content/SampleAssets/StarterContent/ConiferTree_01/PVE_Conifer_01.uasset` is a Norway spruce: skeletal Nanite assembly, opaque needles as geometry, Voxelize, 938 bones, 1053 part instances, wind data already attached. It is both a usable asset and the reference to compare our own trees with.

**Fallback** (if skinning or DynamicWind misbehaves): the same generator writes a static assembly (`ApplyToStaticMesh`) drawn by ISM, trunk without wind, light WPO on twigs within about 40 m. Keep the generator output-agnostic (arrays + part list + skeleton) so the switch is one flag. If assemblies themselves fail, bake one merged Nanite static mesh per tree with Voxelize or PreserveArea.

Why skinning and not WPO for trees: Epic recommends it [DOC]: tight cluster bounds and the whole tree stays in the fixed-function raster bin. DynamicWind cost does not depend on the number of trees (section 3).

## 1. Assemblies and voxels

### Switches (all `ECVF_ReadOnly`: ini only, restart)
```ini
; Config/DefaultEngine.ini
[/Script/Engine.RendererSettings]
r.Nanite.Foliage=1            ; default 0. = assemblies + voxels. Property bEnableNaniteFoliage, "Experimental"
```
- `RT/Engine/Private/Rendering/NaniteResources.cpp:118-134` declares `r.Nanite.Foliage`, `r.Nanite.AllowAssemblies`, `r.Nanite.AllowVoxels` (all default 0). `RT/RenderCore/Private/RenderUtils.cpp:1370-1386`: `NaniteAssembliesSupported()` = Foliage OR AllowAssemblies; `NaniteVoxelsSupported()` = Foliage OR AllowVoxels.
- The flag is in the Nanite DDC key (`NaniteBuilder.cpp:119-134`) and in shader keys (`Shader.cpp:2966`). **Set it before the first asset build**, or everything rebuilds.
- Side effect: it also turns on TSR thin geometry detection (`TemporalSuperResolution.cpp:489-502`). Good for needles, costs TSR time. Disable with `r.TSR.ThinGeometryDetection=-1` if needed.
- Skinning needs `r.Nanite.AllowSkinnedMeshes=1` (default 1).

### Data model: `RT/Engine/Classes/Engine/NaniteAssemblyData.h`
- `FNaniteAssemblyData { TArray<FNaniteAssemblyPart> Parts; TArray<FNaniteAssemblyNode> Nodes; }` (:99)
- `FNaniteAssemblyPart { FSoftObjectPath MeshObjectPath; TArray<int32> MaterialRemap; }` (:77), empty remap = 1:1
- `FNaniteAssemblyNode { int32 PartIndex; ENaniteAssemblyNodeTransformSpace TransformSpace; FTransform3f Transform; TArray<FNaniteAssemblyBoneInfluence> BoneInfluences; }` (:45)
- Stored in `FMeshNaniteSettings::NaniteAssemblyData` (`EngineTypes.h:3386`): `UStaticMesh::GetNaniteSettings()` (`StaticMesh.h:855-864`), `USkeletalMesh::NaniteSettings` (`SkeletalMesh.h:964`).

### Builder: no experimental plugin needed
`FNaniteAssemblyDataBuilder` is in the **Engine module**, `WITH_EDITOR` (`RT/Engine/Public/NaniteAssemblyDataBuilder.h:14`):
`FindOrAddPart(const FSoftObjectPath&, int32 MaterialSlotGroup=0)`, `AddNode(int32 PartIndex, const FTransform3f&, ENaniteAssemblyNodeTransformSpace, TArrayView<const FNaniteAssemblyBoneInfluence>)`, `AddMaterialSlot(const FMaterialSlot&)`, `RemapPartMaterial(Part, LocalIdx, MaterialIdx)`, `ApplyToStaticMesh(UStaticMesh&, CommitParams)`, `ApplyToSkeletalMesh(USkeletalMesh&, CommitParams)`.
`PLG/NaniteAssemblyEditorUtils` only wraps it for Blueprint/Python (`UNaniteAssemblyStaticMeshBuilder::BeginNewStaticMeshAssemblyBuild / AddAssemblyParts / FinishAssemblyBuild`, same for Skeletal). Use it only from editor Python.

### Rules and limits [SRC]
- At most 65535 nodes per assembly (`NaniteDefinitions.h:115-116`, error in `NaniteAssemblyBuild.cpp:351`). No assemblies of assemblies (:314).
- **The base mesh must not be empty**: `StaticMeshBuilder.cpp:195` fails with "Empty mesh description". Put the trunk and limbs in it.
- A skeletal assembly needs skeletal parts (one "Root" bone is enough) and an existing base mesh with a skeleton. Each part instance is **rigid** and follows its node's bones.
- Parts inherit from the assembly: ShapePreservation, bExplicitTangents, bLerpUVs, NumRays, bSeparable, bVoxelNDF, bVoxelOpacity, MaxEdgeLengthFactor (`NaniteHelper.cpp:33-49`). Set them on the assembly. Parts are rebuilt inside every assembly (no part cache, TODO in the same place), so keep parts at 2-15k tris.
- Parts are loaded as `ECookLoadType::EditorOnly` (`StaticMesh.cpp:10571`): they are baked in and do not need cooking for the assembly.
- Max 4 UV channels survive in Nanite (`NANITE_MAX_UVS`), 64 material sections. FMeshDescription allows 8.

### Voxels
`ShapePreservation = ENaniteShapePreservation::Voxelize` (`EngineTypes.h:3266`). In the DAG a group becomes voxels only when the voxel size is below the triangle simplification error (`ClusterDAG.cpp:1489-1550`), so near LODs remain triangles. Leave NumRays=64, VoxelLevel=0, RayBackUp=0, bVoxelNDF=true, bVoxelOpacity=false at defaults [DOC]. The shipped conifer also sets `bSeparable=true` [ASSET].
- **Voxel clusters always go to the fixed-function raster bin** (`SH/Private/Nanite/NaniteAttributeDecode.ush:412-441`): **no WPO, no opacity mask** there. WPO must have faded out before the voxel LODs; masked cards become solid. Another reason for opaque geometry.
- **With bVoxelNDF the vertex color ALPHA of voxels is overwritten** (`Cluster.cpp:2109-2120`). Do not keep AO/wind/season masks in vertex alpha; use RGB or UV1.
- Material needs `MATUSAGE_Voxels`, otherwise the section silently renders with the default material (`NaniteResources.cpp:1010, 2652`).
- No voxels in ray tracing (`NaniteVertexFactory.ush:1340`); RT uses the fallback mesh.

## 2. Building meshes from code (editor commandlet)

Editor module Build.cs: `"Core","CoreUObject","Engine","UnrealEd","MeshDescription","StaticMeshDescription","SkeletalMeshDescription","SkeletalMeshUtilitiesCommon","AnimationCore","AssetRegistry"`, plus `"DynamicWind"` for wind data. Game module: `"DynamicWind"` (runtime module, LoadingPhase PostConfigInit). `.uproject` Plugins: `DynamicWind` enabled; `ProceduralVegetationEditor` only if its content is used in place.

### 2a. Static mesh, optionally an assembly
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
Assembly description (same for the skeletal case):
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
Traps:
- Vertex colors go through `FLinearColor::ToFColor(true)` (`StaticMeshBuilder.cpp:1708`): for a linear mask M, store the value that sRGB-encodes to M (i.e. sRGB-decode it first), or put masks in UVs.
- Save and fully build the parts before the assembly; it loads them by path and waits.
- Material slot names of base and builder must match and be unique; the builder renumbers duplicates.
- `ApplyTo*` returns false when there are no parts/nodes, and for a skeletal mesh without a mesh description.

### 2b. Skeletal variant
Official converter: `FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(USkeletalMesh*, TArrayView<const FMeshDescription*>, const FReferenceSkeleton&, const FInitializationParams&)` (`DEV/SkeletalMeshUtilitiesCommon/Public/StaticToSkeletalMeshConverter.h`; the old overload with bool parameters is deprecated in 5.8).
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
Reference implementations: `PLG/DynamicWind/.../DynamicWindBlueprintLibrary.cpp:223-335` (pivot-painter tree to skeletal mesh) and `PVE/.../PVExportHelper.cpp:904-1110, 1349-1640` (PVE exporter: base through GeometryScript `CopyMeshToSkeletalMesh`, twigs converted to 1-bone skeletal meshes, one node per twig with one bone influence, `Local` transform space, then `DynamicWind::ImportSkeletalData`). For our case the mesh description route avoids GeometryScript.

## 3. DynamicWind

- Plugin `PLG/DynamicWind`: module `DynamicWind` is **Runtime** (works packaged), `DynamicWindEditor` is editor. Self-described as "extremely experimental".
- A GPU compute pass writes bone matrices per **skeleton x 8 yaw slices**, not per instance (`UDynamicWindData::GetUniqueAnimationCount` = 8, slice picked from instance yaw, `DynamicWindData.cpp:35-61`). 938 bones x 8 = 7.5k bones per species. Epic quotes about 0.1 ms per 100,000 bones [DOC]. Consequence: trees of one species in the same 45-degree sector move identically. Use random yaw and 3-5 variants, **each with its own USkeleton** (the provider is keyed by skeleton GUID and takes height from the mesh bounds, `DynamicWindProvider.cpp:218-252`).
- No player/dinosaur interaction, one global direction.

### Per-tree data: `UDynamicWindSkeletalData` (`DynamicWindSkeletalData.h`), asset user data on the mesh
Shipped `DefaultTreeWindSettings` [ASSET]: 3 groups, all `Influence=0.6`, group 0 `bIsTrunkGroup=true`. Sapling and ground-scatter presets: also 0.6, no trunk group. The conifer uses the tree preset.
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
Write this yourself instead of calling `DynamicWind::ImportSkeletalData` (`DynamicWindImportData.cpp:9`): it computes ChainLength from **local** bone offsets (:58-61, :127), so an evenly spaced chain gets about 0 and long limbs lose their slow-down (shader range 100..500 cm).

### Skeleton rules from the shader (`DynamicWindEval.usf`)
- Bone **+X must point along the branch** in the absolute bind pose (:165). Identity rotations make every limb bend around the wrong axis.
- A non-trunk bone pointing exactly up or down gives `normalize(cross(Forward,Z))` of a zero vector = NaN (:172). Tilt by at least 1 degree.
- Z up, origin at the trunk base (height gradient uses BindPose.z / mesh height). The bone loop walks to the root: keep depth below about 30.
- Bone budget [EST]: trunk 6-10, one chain of 2-3 per main limb, total 100-300. 938 also works.

### Runtime
```cpp
FDynamicWindParameters P; P.WindDirection=Dir; P.WindSpeed=Speed /*0..100*/; P.WindAmplitude=1.f; P.WindTexture=WindTex;
GetWorld()->GetSubsystem<UDynamicWindSubsystem>()->UpdateWindParameters(P);
```
- `WindTexture`: x = low-frequency noise, w = high-frequency noise, sampled at mip 0 with scrolling UVs, so it needs TA_Wrap and `NeverStream`. Without it a white texture is used and gust flow is constant. Shipped: `PVE/Content/SampleAssets/Materials/MaterialFunctions/Textures/T_WindNoise`, `T_MultiGust_Perlin` (the shipped BP uses the latter).
- The render thread holds the struct without a GC reference: **keep WindTex in a UPROPERTY** for the whole level.
- Changing WindSpeed abruptly jumps the phase (flow = Time x Speed, :83). Ramp slowly, or change amplitude, which can be smoothed.
- Time comes from `World->GetTimeSeconds()`, so fixed-timestep recording is deterministic and pause freezes wind.
- CVars: `DynamicWind.Enable` (1, read-only), `.OverrideSpeed` (-1), `.OverrideAmplitude` (-1), `.OverrideRateOfChange` (0.5), `.UseSine` (false, quick test), `.PreferAsyncCompute` (false).

### Animation distance = shadow cost
An instance is skinned while `max(P00,P11) * Radius / Distance >= S` (`SH/Private/Nanite/NaniteSkinningUpdateViewData.usf:31, 144-175`). S = component `AnimationMinScreenSize`; 0 uses `r.Skinning.DefaultAnimationMinScreenSize` (**default 0.1**); negative = always.
- For a 25 m spruce (R = 13 m), 75-degree horizontal FOV at 16:9 (P11 = 2.32): S=0.1 gives **about 300 m** of animated forest, all of it invalidating VSM pages each frame. For 80 m use **S = 0.38**; for a 1 m bush at 25 m, S = 0.09.
- Beyond that distance trees use the unskinned bin in bind pose and their shadows stay cached.
- `ShadowCacheInvalidationBehavior=Rigid/Static` does **not** stop invalidation by skinned Nanite instances (`NaniteClusterCulling.usf:753-756` ORs `bIsDeforming`). Screen size is the only control.
- **Rifle scope trap**: zoom multiplies P11, so a 6x scope animates 6x farther and floods the shadow cache. On FOV change set `S = S0 * P11/P11_base` through the cvar: leave trees at component value 0 and drive only `r.Skinning.DefaultAnimationMinScreenSize`. `SetAnimationMinScreenSize()` recreates the render state of the component (`InstancedSkinnedMeshComponent.cpp:1190`).

### WPO on static Nanite (ground plants only)
- WPO gives the material its own programmable raster bin (vertex evaluation, conservative bounds) in the main view and in VSM.
- `SetWorldPositionOffsetDisableDistance(cm)` (`StaticMeshComponent.h:489`); material `MaxWorldPositionOffsetDisplacement` must be small and nonzero to keep bounds tight. `r.Shadow.Virtual.Clipmap.WPODisableDistance=1`, `.LodBias=3` (use 2) cut it in far clipmaps. `ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid` works for WPO and stops its invalidation.
- `r.Nanite.AllowProgrammableDistances=1` (default) must stay on.

## 4. Shipped PVE content

Asked: Aspen/Hazel/Beech/Maple. **These four folders contain only JSON growth data: no mesh, no texture, no material** (`Tree_*/Instances/*.json`):

| Folder | Files (MB) |
|---|---|
| Tree_European_QuakingAspen_01 | QuakingAspen_01..04: 15.0, 9.0, 7.1, 4.0 |
| Tree_Common_Hazel_01 | Broadleaf_Hazel_01..05: 20.4, 7.2, 4.4, 3.6, 1.9 |
| Tree_European_Beech_01 | Beech_01..04: 14.0, 16.0, 9.5, 14.5 |
| Tree_Norway_Maple_01 | NorwayMaple_01..04: 11.8, 6.7, 5.6, 1.3 |

They are still useful: a real branching skeleton for our Python generator. Layout: `points.positions[]`; `points.attributes.{pscale,generation,lengthFromRoot,budNumber,...}.values[]` per point; `primitives.points[]` = point list per branch; `primitives.attributes.{branchNumber,branchParentNumber,branchHierarchyNumber,instancer_pivot,instancer_N,instancer_UP,instancer_scale,instancer_name,...}` = leaf cluster placement. QuakingAspen_04: 1492 points, 54 branches. Units and up axis not verified (check the bounds; pscale of 0.03 suggests metres).

Ready assets, `StarterContent/` [ASSET] (source triangles):

| Asset | Type | Content |
|---|---|---|
| ConiferTree_01/PVE_Conifer_01 (4.4 MB) + _Skeleton | SkeletalMesh assembly | 53.0 M tris, base 2,266, 938 bones, 1053 nodes, 3 parts |
| .../Instances/(SKM_)Conifer_Twig_01, _02, Branch_Dead_01 | Static and Skeletal pairs | 13.2k (36 cm), 4.5k (17 cm), **219k** tris |
| .../Textures | Texture2D 4096, virtual textures | bark C + NAH, foliage CA + NT; PVE bark 2048 |
| DeciduousTree_01/PVE_Deciduous_Tree_01 | SkeletalMesh assembly | 5.9 M tris, 1564 bones, 801 nodes, 5 twigs (goat willow) |
| Deciduous_Shrub_01/PVE_Deciduous_Shrub_01 | SkeletalMesh assembly | 4.5 M tris, 747 bones, 516 nodes |
| Plant_01/PVE_Plant_01 | SkeletalMesh assembly | 17.4k tris, 6 bones, 10 nodes (balsam) |
| Presets/PVE_Preset_* | grower presets | Spruce_01/02, Pine_01, Leaf_Tree_01..04, Shrub... editor graph input, not meshes |

All foliage MIs override the blend mode to **Opaque** (the parent `MA_Foliage_Trees` is masked), conifer MIs also switch tessellation off. The dead-branch part (219k) is over 80% of the conifer's source triangles; swap it for a 5-10k one in our own variants.

**Materials and seasons.** `Materials/MasterMaterials/MA_Foliage_Trees` has usage flags Nanite, Voxels, SkeletalMesh, InstancedStaticMeshes. `MF_HealthSeason` blends base color with "Season Color 1/2" using leaf, plant and tree aging masks plus per-element random. Global values in `Materials/MaterialFunctions/MPC_GlobalFoliageActor` (defaults): Health 10, Season Strength 0, Season Saturation 1, Season Brightness 0.5, Global Wetness 0, Random Color Variation 0, plus old WPO "Wind ..." values. Instance parameters: Season Color 1, Season Color 2, Health Offset, Roughness... Drive them with `UKismetMaterialLibrary::SetScalarParameterValue(World, MPC, Name, Value)`. There is **no snow and no leaf-drop** parameter. Recommendation: our own master material (season color ramp, snow by world normal and MPC, wetness), reusing the shipped textures; winter aspen = second assembly without leaf nodes.

**Using it in a project.** The plugin has a Runtime module (`ProceduralVegetation`) and `CanContainContent`, disabled by default; enabling it pulls Dataflow, GeometryScripting, PCG, DynamicWind.
1. In place: enable the plugin, reference `/ProceduralVegetationEditor/SampleAssets/StarterContent/...`. Referenced assets cook as usual.
2. **Preferred: duplicate into /Game** in the commandlet (`IAssetTools::DuplicateAsset(Name, Path, Obj)`, `IAssetTools.h:451`; or `AdvancedCopyPackages`, :670) for the mesh, skeleton, parts, MIs, textures. Fix references to the copies (parts are soft paths inside `NaniteSettings.NaniteAssemblyData.Parts`), then `SK->RemoveUserDataOfClass(UProceduralVegetationLink::StaticClass())` on mesh and skeleton. That link hard-references the whole PVE graph and drags it into the cook.
- Known crash: 5.8.0/5.8.1 packaged builds asserted in RawIndexBuffer.h:198 from `FPVLightDetection::BuildLeafMeshGeometry` through that graph (UE-386321). **Our 5.8.2 source already has the guard** (`PVLightDetection.cpp:97-107`). Removing the link avoids the path altogether. Still test one packaged build early.

## 5. Runtime placement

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
- **Tick trap** [SRC+FORUM]: ISKM inherits `bCanEverTick=true`; every tick `RefreshBoneTransforms` calls `UpdateBounds` over **all instances** and dirties transform and dynamic data (`InstancedSkinnedMeshComponent.cpp:1267`, `CalcBounds` :1249). Users report 180-550 ms game thread on 5.7.2. DynamicWind is GPU-only (`IsGpuOnly()`), so no tick is needed. Do both: tick off **and** bounds override.
- Few components: one per species variant per 256-512 m tile. Nanite culls instances on the GPU, small components only cost CPU. Target below 200 ISKM components [EST].
- Ground plants: plain `UInstancedStaticMeshComponent` (`PreAllocateInstancesMemory`, `AddInstances(Transforms,false,false,false)`, bulk `SetCustomData(Start,End,Floats)`, `SetCullDistances`). HISM adds a CPU cluster tree that Nanite does not use.
- Limits: 16,777,216 instances in GPU Scene (`SceneDefinitions.h:15`). 300k trees and plants is not a GPU Scene problem; the cost is the frame in which they are added.
- Streaming: create all trees once behind the loading screen. Stream only grass and ferns: ring of 32-64 m tiles, pool of components, placement on worker threads, at most 1-2 tiles registered per frame, rewrite whole tiles instead of adding and removing instances.
- FastGeo (`PLG/FastGeoStreaming`): `UFastGeoContainer::CreateRuntime` (`Internal/FastGeoContainer.h:189`) creates proxies asynchronously, but the headers are Internal and experimental. Not needed for one map; keep as plan C for hitches.
- Collision: do not use ISKM/ISM bodies for 100k trees. Keep a 2D grid of trunks and spawn capsules within about 60 m of player and dinosaurs; test bullets against the grid analytically.
- Per-instance random and custom data compile only with InstancedStaticMeshes **or** InstancedSkinnedMesh usage (`HLSLMaterialTranslator.cpp:14827`). In the material commandlet call `UMaterial::SetMaterialUsage(EMaterialUsage)` for `MATUSAGE_Nanite, MATUSAGE_Voxels, MATUSAGE_SkeletalMesh, MATUSAGE_InstancedStaticMeshes, MATUSAGE_InstancedSkinnedMesh`. A cooked game cannot add them later.

### Lumen trap
Skinned Nanite has **no distance field**: `bSupportsDistanceFieldRepresentation = false` (`NaniteResources.cpp:2684`). With software Lumen the skeletal forest neither blocks sky light nor bounces it, beyond screen traces, and the interior looks too bright. Options:
1. Add an invisible static ISM with a crude opaque crown proxy (300-1000 tris) per tree: `SetHiddenInGame(true)`, `bAffectDynamicIndirectLighting=true`, `bAffectIndirectLightingWhileHidden=true` (`PrimitiveComponent.h:556-564`), `bAffectDistanceFieldLighting=true`, `CastShadow=true`, `bCastHiddenShadow=false`. The distance field scene honours this flag (`DistanceFieldObjectManagement.cpp:641`). Verify with the mesh distance field view.
2. Lumen hardware RT: ISKM is added to the RT scene (`r.RayTracing.Geometry.InstancedSkeletalMeshes=1`) if the mesh supports RT; it uses the fallback mesh. BLAS cost for 12 GB not measured.
The static assembly fallback has correct distance fields and cards (built from the parts, `DistanceFieldAtlas.cpp:255-343`).

## 6. Frame rate: causes and budget

1. **Shadows.** Animated or WPO foliage invalidates VSM pages every frame: usually the largest item [FORUM, consistent with source]. Limit animation distance, stop WPO, no VSM for grass.
2. **Part transform overflow.** `r.Nanite.MaxVisibleAssemblyParts` = 262,144 per culling pass (`NaniteShared.cpp:78`). Each visible part writes 1 transform, but **3 when the tree is skinned** (`NaniteClusterCulling.usf:525-552`), so about 87k animated parts = 83 fully expanded shipped conifers. On overflow the part is set invisible: **twigs silently disappear**. Set 1048576 (48 bytes each = 48 MB) and keep 300-800 nodes per tree. Far trees collapse into merged clusters and cost nothing here.
3. **Sub-pixel overdraw.** Thousands of disjoint needles in 128-tri clusters: HZB cannot cull behind porous crowns. Make 5-15 cm twigs with 1-4k tris, opaque inner crown mass, no hidden interior needles, 3 to 5-sided needles.
4. **Masked, WPO, PDO or tessellation** leave the fixed-function raster path. Trees must have none of them. Two-sided is fine.
5. **Too many materials**: each extra raster/shading bin costs a dispatch. 2 per species, shared parents.
6. **ISKM ticking** (section 5).

| Pass, 1440p output, TSR about 67%, RTX 5070, 60 fps | Budget [EST] |
|---|---|
| Nanite visibility (main + post) | 2.5-3.5 ms |
| VSM depths, sun | 3-4 ms |
| Base pass / Nanite shading | 1.5-2 ms |
| Lumen + reflections | 3-3.5 ms |
| DynamicWind + skinning update | below 0.3 ms |
| TSR with thin geometry detection | 1.5-2 ms |
| Everything else | 2 ms |

Content budget [EST]: 40-80k trees on the map, 600-1200 per hectare in dense stands; at most 5 conifer + 3 aspen variants; 0.5-3 M source tris per tree through 3-6 unique parts; 300-800 nodes; 100-300 bones. Ferns/bushes: 2-10k tris, 30-60k instances in range, cull at 120-150 m. Grass clump: 200-800 tris, 100-200k instances within 70 m. If over budget: animation distance first, then VSM resolution, then grass radius, and tree density last.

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
Scalability groups may override the shadow values: put them in the project's `DefaultScalability.ini` ShadowQuality sections too. A moving sun invalidates the whole clipmap: update it in steps (for example every 10-20 s) during play, continuously only for recordings.
Auto-throttle, all off by default: `r.Nanite.ShadowRaster.TimeBudgetMs`, `r.Nanite.PrimaryRaster.TimeBudgetMs`, `r.Shadow.Virtual.DynamicRes.TimeBudgetMs`. Useful for play, must be off for recording.
Recording: MaxPixelsPerEdge 0.5-0.7, DefaultAnimationMinScreenSize 0.1, WPO distance x3, MaxPhysicalPages 8192.

Diagnostics: `stat gpu`; `NaniteStats` (`r.Nanite.ShowStats 1`); `r.Shadow.Virtual.Stats 1`; view modes Nanite Voxels, Assemblies, Overdraw, and VSM Cached Page; `r.Nanite.Culling.ShowAssemblyParts 0`; `r.InstancedSkinnedMeshes.ForceRefPose 1` isolates wind cost.

## 7. Order of work and checks
1. `r.Nanite.Foliage=1`, enable DynamicWind, D3D12 + SM6. Place `PVE_Conifer_01` in 5,000 instances by code: checks assemblies, voxels, wind, tick and shadows before writing any generator.
2. Package that test once.
3. Commandlet: twig parts -> tree assembly -> wind data. Compare tags with the shipped tree (NaniteTriangles, Bones).
4. Log grep after builds: "Assemblies are not enabled", "voxels aren't enabled", "too many transforms", "no bone influences", "Empty mesh description".
5. Look for: black or checker sections (usage flag), missing twigs (MaxVisibleAssemblyParts), stretched limbs (NaN or bone axis), frozen shadows or sway cutting off visibly (S too large).

## 8. Not verified
- No code here was compiled; no timings were measured on this machine.
- PVE JSON units and axis; whether `MA_Foliage_Trees` still has WPO wired; exact visuals of `MF_HealthSeason`.
- Memory and BLAS cost of skeletal foliage in Lumen HWRT.
- Hidden Lumen proxy: flags confirmed in source, result not seen.

Sources outside the engine: [Epic, Nanite Foliage](https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-foliage), [packaged crash thread](https://forums.unrealengine.com/t/procedural-vegetation-nanite-foliage-meshes-crash-packaged-project/2730886), [game thread slowdown thread](https://forums.unrealengine.com/t/severe-game-thread-slowdown-with-megaplants-nanite-foliage-at-scale-ue-5-7-2/2698484), [shadow cost thread](https://forums.unrealengine.com/t/low-performance/2680020).
