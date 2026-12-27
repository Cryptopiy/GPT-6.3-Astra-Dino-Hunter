[Русский · машинный перевод](landscape.ru.md)

<!-- archive -->

# Landscape from a commandlet, Nanite + displacement, run-time use (UE 5.8.2)

Source reading only; **nothing here was compiled or run**. `[UNVERIFIED]` = inferred, estimated, or needs a test.
Path prefixes: `LS/` = `Engine/Source/Runtime/Landscape/`, `RT/` = `Engine/Source/Runtime/`, `ED/` = `Engine/Source/Editor/`, `SH/` = `Engine/Shaders/`.

## 1. Recommendation

- One `ALandscape` in a **non-World-Partition** map. **4065 x 4065** samples, 1 m spacing, component = 2x2 subsections of 127 quads (254 quads), 16x16 = 256 components, 4064 m side.
- Create it with `ALandscapeProxy::Import`, build with `ULandscapeSubsystem::BuildNanite`, save with `GEditor->SavePackage`.
- No paint layers. Material samples our own world-aligned splat textures.
- After the Nanite build, **override all Nanite material slots with one single material** (section 5). Otherwise 256 per-component material instances become up to 256 separate Nanite raster/shading bins once displacement is on.
- Footprints/snow: persistent `UTextureRenderTarget2D` asset referenced by the material + scalar/vector data in a Material Parameter Collection. Do not use the landscape MID API; it does not reach the Nanite mesh.
- Ship our own `uint16` height array for all gameplay/AI/scatter queries. Keep engine heightfield collision for physics and traces.
- Own C++ scatter with instanced meshes, not `ULandscapeGrassType`. No RVT at first. No navmesh, no static lighting. Avoid Mesh Terrain.
- Fallback order: (a) `NaniteLODIndex = 1` (2 m Nanite mesh, 1 m collision) if the Nanite build uses too much memory; (b) `r.Nanite.Tessellation 0` (normal-mapped only); (c) `bEnableNanite=false`, classic LOD landscape (no displacement).

## 2. Resolution and scale

Valid values: `NumSubsections` 1 or 2; `SubsectionSizeQuads` 7/15/31/63/127/255 (`LS/Private/LandscapeConfigHelper.cpp:24-25`).
Size = `Components * NumSubsections * SubsectionSizeQuads + 1`. `Import` silently truncates a size that does not fit (integer division, `LS/Private/LandscapeEdit.cpp:3151`), so check it yourself.

| Verts | Subsection x Num | Components | Nanite meshes (64 comps each) | Note |
|---|---|---|---|---|
| **4065** | 127 x 2 | 16x16 = 256 | 4, ~8.3 M tris each | recommended |
| 4033 | 63 x 2 | 32x32 = 1024 | 16, ~2 M tris each | 1024 MICs + collision comps |
| 4081 | 255 x 2 | 8x8 = 64 | 1, ~33 M tris | one huge mesh; avoid |
| 8129 | 127 x 2 | 32x32 = 1024 | 16 | 0.5 m, 132 M tris; pointless, displacement supplies sub-metre detail |

Nanite mesh split: `NaniteComponentMaxSide = 8`, so 64 components per mesh (`LS/Classes/LandscapeProxy.h:1089-1091`).

Height (`LS/Public/LandscapeDataAccess.h:13,30-38`): `WorldZ = ActorZ + (H - 32768) / 128 * ScaleZ` in cm. Total range = `512 * ScaleZ` cm.

| ScaleZ | Range | Step |
|---|---|---|
| 100 | 512 m | 0.78 cm |
| **200** | 1024 m | 1.56 cm |
| 300 | 1536 m | 2.34 cm |

`ScaleXY = 100` for 1 m. Row order: `Data[Y * SizeX + X]`, +X = column, +Y = row. Actor location is the corner: use `(-203200, -203200, Z)` to centre.
A 16-bit step on gentle slopes is visible in lighting through 8-bit heightmap normals; use our own world-aligned normal texture made from the float heightmap `[UNVERIFIED visually]`.

## 3. API facts

`LS/Classes/LandscapeProxy.h:1418`, definition `LS/Private/LandscapeEdit.cpp:3123`:
```cpp
LANDSCAPE_API void Import(const FGuid& InGuid, int32 InMinX, int32 InMinY, int32 InMaxX, int32 InMaxY,
  int32 InNumSubsections, int32 InSubsectionSizeQuads, const TMap<FGuid, TArray<uint16>>& InImportHeightData,
  const TCHAR* const InHeightmapFileName, const TMap<FGuid, TArray<FLandscapeImportLayerInfo>>& InImportMaterialLayerInfos,
  ELandscapeImportAlphamapType InImportMaterialLayerType, const TArrayView<const struct FLandscapeLayer>& InImportLayers);
```
- Both maps must hold the key `FGuid()` (all zero = "final layer"), equal `Num()`; `InGuid` must be valid. `FindChecked`/`check` otherwise crash.
- `Import` itself sets component sizes and the guid, creates `ULandscapeInfo` (`CreateLandscapeInfo`), registers components, and **creates the default edit layer** when none exists. Edit layers are therefore always present in 5.8, but no manual step is needed. `CanHaveLayersContent`/`bHasLayersContent` handling is obsolete.
- Heights are written twice: to the final heightmaps, including mips, normals and collision, and to the default edit layer. The final data is valid without any GPU merge.
- It ends with `RequestLayersContentUpdateForceAll()`. The merge runs only if `FApp::CanEverRender()` (`LS/Private/LandscapeEditLayers.cpp:7045`), i.e. never in a plain commandlet.
- Set **before** `Import`: material, scale, collision mips, `bEnableNanite`, navigation and shadow flags. Components copy material instances and collision during it.
- `bEnableNanite`, `NaniteLODIndex`, `NanitePositionPrecision` are **protected** (`LandscapeProxy.h:459-521`) and `ALandscape` has no enable-Nanite setter. Set them by reflection, as in the recipe. The exported `ALandscape::SetNanitePositionPrecision` fires `PostEditChangeProperty`; not needed before `Import`.
- UI reference for the same sequence: `ED/LandscapeEditor/Private/LandscapeEditorDetailCustomization_NewLandscape.cpp:1217-1245`.

Nanite:
- `ULandscapeSubsystem::BuildNanite(UE::Landscape::EBuildFlags, TArrayView<ALandscapeProxy*> = {})` (`LS/Public/LandscapeSubsystem.h:148`, cpp:1112). Blocks until done; needs `GIsEditor` and a non-game world. Flags in `LS/Public/LandscapeEditTypes.h:69`.
- `UpdateNaniteRepresentation(const ITargetPlatform*)` (`LandscapeProxy.h:1521`) is **not** synchronous outside the cook. `UpdateNaniteRepresentationAsync` and `FinishAllNaniteBuildsInFlightNow` are not exported. There is no `BuildNaniteData`.
- `ALandscapeProxy::PreSave` (`LS/Private/Landscape.cpp:4265`) also calls `ULandscapeInfo::UpdateNanite` and waits, so saving is a safety net. An up-to-date mesh is not rebuilt (content hash, `Landscape.cpp:607`).
- The mesh is a `UStaticMesh` held by `ULandscapeNaniteComponent` and saved in the .umap.
- Forced on that component: `bEvaluateWorldPositionOffset=false`, `bVisibleInRayTracing=false` (`LS/Private/LandscapeNaniteComponent.cpp:145-152`). **WPO does nothing on Nanite landscape.**

## 4. Commandlet recipe

Editor module `Build.cs`: `Core, CoreUObject, Engine, UnrealEd, Landscape`, plus `AssetRegistry` if you register assets. No plugin needed. `LandscapeEditor` is not needed.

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
Run:
```
UnrealEditor-Cmd.exe <proj>.uproject -run=BuildLakeMap -Height=<abs path>.r16 -unattended -nopause -nosplash -nullrhi
```
- `-nullrhi` skips shader compiles, the edit-layer merge and grass-map builds; the exported mesh comes from texture source mips. `[UNVERIFIED]`: Epic's own `UWorldPartitionLandscapeBuilder` declares that it needs rendering (`ED/UnrealEd/Private/WorldPartition/WorldPartitionLandscapeBuilder.cpp:50`, "needs the renderer to generate some data"). If the Nanite mesh is empty or wrong, replace `-nullrhi` with `-AllowCommandletRendering` (`RT/Launch/Private/LaunchEngineLoop.cpp:2246`). That compiles the landscape shaders first and uses the GPU.
- `UEditorLoadingAndSavingUtils::NewBlankMap` loads the MainFrame UI module and `SaveMap` can open dialogs; avoid both. `GEditor->NewMap()` works in Epic's commandlets, but gives an untitled package.
- Build the map from scratch each time. `Import` asserts on a landscape that already has components.
- Memory `[UNVERIFIED estimate]`: 33 M triangles as four parallel `FMeshDescription`s can take tens of GB. This PC has 64 GB and is shared. The throttle cvar `landscape.Nanite.MaxSimultaneousMultithreadBuilds` is **not effective**: its wait call is commented out (`LandscapeNaniteComponent.cpp:273`). Set `landscape.NaniteExportCacheMaxQuadCount=0` to skip writing multi-GB meshes into the DDC. Otherwise use `NaniteLODIndex=1`.

## 5. Material without paint layers

- Ordinary Surface, Opaque `UMaterial`, no landscape layer nodes. Splat UV = `(AbsoluteWorldPosition.xy - Origin) / 406400`. `bUsedWithNanite = true` (`RT/Engine/Public/Materials/Material.h:863`).
- The engine always makes a combination MIC and one MIC per component, setting `Heightmap`/`Weightmap` parameters (`LandscapeEdit.cpp:583, 660+`). They are the static mesh's slot materials.
- With displacement, the raster material is the slot's own material (`RT/Engine/Private/Rendering/NaniteResources.cpp:738-744`), and raster pipelines are equal only if the material proxy pointer is equal (`RT/Renderer/Private/Nanite/NaniteShared.h:770`). Hence the override loop: `OverrideMaterials` on the component is separate from the mesh's static materials that landscape code rewrites. Mechanism read in source; the saving is `[UNVERIFIED]`, check with `stat NaniteStats` / `ProfileGPU`.
- Limit: the override material must not use `LandscapeLayer*` or visibility-mask nodes. Ours does not.
- The hidden classic components still exist and use the MICs for Lumen cards, ray tracing and RVT.

Run-time parameters:
- `SetLandscapeMaterialScalarParameterValue` etc. (`LandscapeProxy.h:1044-1052`) act only if `bUseDynamicMaterialInstance`, and only on the classic components' MIDs (`LS/Private/LandscapeBlueprintSupport.cpp:47`). The Nanite mesh is not touched.
- Use a **MPC** for snow, wetness, season. In 5.8 it holds only scalars and vectors, no textures.
- Reference textures/render targets directly as assets in the graph. If a swap is needed at run time, create one MID and call `SetMaterial` on every slot of each `NaniteComponents[i]`; also give the classic components a matching look, or Lumen bounce will differ.

Holes: pass a `FLandscapeImportLayerInfo` with `LayerInfo = ALandscapeProxy::VisibilityLayer` (`LandscapeProxy.h:1002`) and `LayerData` (Size*Size bytes, 255 = hole). Nanite bakes the hole into the mesh and collision marks it as a hole. Components with holes switch to Masked or `LandscapeHoleMaterial`. We need none; hide any cave opening with rock meshes.

Physical materials: with no layers, everything returns `DefaultPhysMaterial`. Look up the surface type in our own CPU copy of the splat map for footsteps, tracks and impacts. The alternative, `UMaterialExpressionLandscapePhysicalMaterialOutput`, needs a GPU render and readback at build time; skip it.

## 6. Nanite tessellation and displacement

Material: `bEnableTessellation = true`; connect `Displacement` (0..1); `DisplacementScaling.Magnitude/Center` (defaults 4.0/0.5); `bEnableDisplacementFade = true`, `DisplacementFadeRange` 4 px / 1 px (`Material.h:502-591`, `RT/Engine/Classes/Engine/EngineTypes.h:3444-3513`). In code, set `GetEditorOnlyData()->Displacement`.

| cvar | default | recommended |
|---|---|---|
| `r.Nanite.ProjectEnabled` (read-only) | 1 | 1 |
| `r.Nanite.Tessellation` | 1 | 1; 0 = quick fallback |
| `r.Nanite.ProgrammableRaster`, `r.Nanite.ComputeRasterization` | 1 | 1, both required |
| `r.Nanite.DicingRate` | 2.0 px | 2 in play, 1 for recording |
| `r.Nanite.MaxPixelsPerEdge` | 1.0 | 1 |
| `r.Nanite.MaxVisiblePatches` / `MaxCandidatePatches` | 2097152 | keep; raise if overflow is reported |
| `r.Landscape.AllowNanitePerClusterDisplacementDisable` | 1 | 1; only effective with displacement fade on |
| `landscape.RenderNanite` | 1 | 1 |
| `r.Nanite.Streaming.StreamingPoolSize` (MB) | 512 | 1024 as a starting point on 12 GB [UNVERIFIED] |

`r.Nanite.AllowTessellation` does not exist in the 5.8 Engine/Renderer/RenderCore/RHI modules; old guides mention it.

**Magnitude is in landscape local units, not cm.** The normal is multiplied by the scaled local-to-world matrix without normalising (`SH/Private/Nanite/NaniteVertexFactory.ush:512`, `NaniteTessellation.ush:9`, `NaniteRasterizationCommon.ush:586`). On flat ground world amplitude = `Magnitude * ScaleZ`. For 30 cm with ScaleZ 200: `Magnitude = 0.15`. The default 4.0 would give 8 m. On steep slopes it shrinks towards `Magnitude * ScaleXY`.

Displacement sampling:
- Texture derivatives are overridden only for TexCoords (`NaniteRasterizationCommon.ush:528-540`). For world-position UVs use an **explicit mip** (`MipValueMode = TMVM_MipLevel`), or mips can differ along shared edges and open cracks.
- Compute that mip from distance to a player position in the MPC, not from the current view, so the shadow pass gives the same result.
- Do not use Nanite TexCoord0 for fine detail: it runs 0..4064 with a 14-bit mantissa (`SH/Shared/NaniteDefinitions.h:154`), about 0.25 m near the far edge.

Footprints:
- `RT_Tracks`: persistent `UTextureRenderTarget2D` asset, e.g. 2048² R16F over 40 x 40 m around the player (2 cm/texel), toroidal addressing. Origin and size in the MPC. Draw with `UKismetRenderingLibrary::DrawMaterialToRenderTarget` or a Canvas pass.
- `Displacement = saturate(Base - TrackDepth * SnowOrMudMask)`. Put `Center` so that neutral ground has room to go down.
- Also derive the normal from the RT; at distance only the normal is visible.
- Render target contents do not invalidate Virtual Shadow Map pages: `Auto` reacts to WPO and transforms only (`RT/Engine/Public/SceneTypes.h:222`). Shadows inside a fresh print can be stale until the page is redrawn. Acceptable; do **not** set `Always` on the terrain.
- Collision, traces and AI see the undisplaced heightfield. Keep displacement within about +/-15 cm and place feet with `Center` at the neutral height.
- Past the fade range the shadow pass uses minimum displacement by design.

## 7. Collision, height queries, World Partition, size

Collision: `CollisionMipLevel` 0 = 1 m; each level halves it. `SimpleCollisionMipLevel` is used only if larger than `CollisionMipLevel` (`LandscapeEdit.cpp:1496`). Changing it after import needs `RecreateCollisionComponents()`. Keep 0/0: bullets and feet must match the mesh.

Height query: `TOptional<float> ALandscapeProxy::GetHeightAtLocation(FVector, EHeightfieldSource = Complex) const` (`LandscapeProxy.h:1101`, `LandscapeCollision.cpp:2703`) works in cooked builds. It reads a `TMap` and UObject transforms without locks, so it is **not guaranteed thread-safe**. Fine for occasional game-thread calls.

Own array (recommended): 4065² x 2 bytes = 33 MB, immutable, usable from any thread and before physics is ready. Match the engine triangle split, diagonal (0,0)-(1,1) (`RT/Experimental/Chaos/Private/Chaos/HeightField.cpp:938`):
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
Ship it as a file staged through `+DirectoriesToAlwaysStageAsNonUFS`, or as bulk data in a `UDataAsset`. Generate it in the same step as the import and log a hash of both.

World Partition: avoid. `ULandscapeSubsystem::ChangeGridSize` and streaming proxies act only in partitioned worlds (`LandscapeSubsystem.cpp:1292-1310`). It would add external actor packages, cell streaming hitches and non-deterministic load timing in recordings. 256 components are always loaded without trouble; Nanite pages and heightmap mips stream on their own.

Size `[UNVERIFIED estimates]`: heightmap textures about 85-90 MB raw (4096² BGRA8 + mips), reduced by `landscape.HeightmapCompressionMode` = 1 (default); collision heights about 33 MB plus material bytes; Nanite mesh some hundreds of MB for 33 M triangles. The edit-layer copy is editor-only and makes the source .umap large (expect well over 1 GB with Nanite source meshes).

## 8. Small but important settings

- `NanitePositionPrecision`: the builder uses `int(log2(max scale)) + value`, step `2^-P` local units (`LandscapeNaniteComponent.cpp:323`). At ScaleZ 200 and value 0 that is 1/128 unit = 1.56 cm, exactly one heightmap step; at ScaleZ 100 it is coarser than the heightmap. Use 1.
- `NaniteMaxEdgeLengthFactor` default 16: limits long triangles; keep.
- `bNaniteSkirtEnabled`: not needed, all meshes belong to one actor.
- Lumen: `r.DisableLandscapeNaniteGI` = 1 (default) removes the Nanite mesh from the Lumen scene, distance fields and GI; the classic components represent the terrain there. Do not delete or strip them. `r.RayTracing.Geometry.Landscape` = 1 by default.
- A material the Nanite audit rejects makes the whole landscape fall back **silently** to the classic path (`Landscape.cpp:7890-8007`). Assert in game that `LandscapeComponents[0]->IsNaniteActive()` is true.

No lighting, no navigation:
```ini
[/Script/Engine.RendererSettings]
r.AllowStaticLighting=False
r.Nanite.ProjectEnabled=True
[/Script/NavigationSystem.NavigationSystemV1]
bAutoCreateNavigationData=False
```
plus `bForceNoPrecomputedLighting`, `bUsedForNavigation=false`. Dinosaurs steer on our height/slope/water arrays.

## 9. Grass: landscape grass or own scatter

Landscape grass (`LS/Classes/LandscapeGrassType.h`, `LandscapeGrassOutput` node):
- Density comes from a GPU render of the landscape material plus readback. Baked at editor save only if rendering is available, so **a `-nullrhi` map has no grass data**. Run-time generation needs `grass.GrassMap.UseRuntimeGeneration=1` (default 0).
- Defaults are slow and amortised: 1 component streaming, 1 rendering, 1 grass component created per frame (`LandscapeGrassMapsBuilder.cpp:83-99`, `LandscapeGrass.cpp:182`). It pops after camera cuts, and timing in recordings is not ours to control.
- No access to instances for trampling, scent or cover; season changes need a flush.

Own scatter: deterministic hash per cell, placed on worker threads from our height and splat arrays, then instanced static mesh components per cell with Nanite meshes, created under a per-frame budget. A synchronous "fill everything" mode serves recording and cuts. Recommended for trees, rocks and grass.

## 10. Runtime virtual textures

- Landscape writes RVT through its classic components (`LS/Private/LandscapeRender.cpp:1445, 2501`) when `ALandscapeProxy::RuntimeVirtualTextures` is set, the material has a Runtime Virtual Texture Output node and an `ARuntimeVirtualTextureVolume` covers the area. Requires `r.VirtualTextures=1`.
- Worth it only if profiling shows the layer blend is expensive, or to blend rocks and tree roots into the ground.
- Changing an MPC or texture does **not** refresh cached pages. Call `URuntimeVirtualTextureComponent::Invalidate(const FBoxSphereBounds&, EVTInvalidatePriority = High)` (`RT/Engine/Classes/Components/RuntimeVirtualTextureComponent.h:165`).
- The in-game budget `r.VT.MaxUploadsPerFrame` defaults to **2** pages, so a full invalidate updates visibly over many frames.
- If used: cache only season-static base colour, normal and roughness; apply snow, wetness and footprints after the RVT sample. Full invalidate only behind a season change or fade. `TileCount=8, TileSize=2` = 65536 texels over 4064 m = 6.2 cm/texel.

## 11. Mesh Terrain (MeshPartition + MeshTerrainMode): avoid

- Both plugins are marked `IsExperimentalVersion: true`.
- There is a code entry point: `UE::MeshPartition::FHeightmapImporter(const FHeightmapImportParams&).Import(FPackageSourceControlHelper*)` in `MeshPartitionEditor/Public/MeshPartitionHeightmapImporter.h`. It takes a heightmap **file**, not an array.
- Its own test runs in a partitioned world, and the build pipeline centres on World Partition cell transformers. It also enables HairStrands, GeometryScripting, VEUV and modelling plugins.
- It brings overhangs and variable density, which we can get with rock meshes. Too much unproven surface for this schedule.

## 12. Test order

1. 505 x 505 (`Sub=63, Num=2, Comps=4`) through the whole commandlet with `-nullrhi`; check the exit code and "Build Nanite" log line.
2. Load in `-game`; check `IsNaniteActive()`, and compare 1000 random `SampleHeightCm` values with `GetHeightAtLocation` (within 2 cm).
3. Displacement on, Magnitude 0.15; look for cracks and shadow acne; `ProfileGPU` with and without the slot override.
4. 4065 with memory watched; fall back to `NaniteLODIndex=1` if above about 40 GB.
5. Cook and run a packaged build before building content on top.
