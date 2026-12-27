[Русский · машинный перевод](materials.ru.md)

<!-- archive -->

# Materials from code, no UI (UE 5.8.2)

Source reading only: **nothing here was compiled or run**. **[U]** = unverified (inference, convention or art starting value). Everything else was read in the source.
Paths are relative to `C:/Program Files/Epic Games/UE_5.8/Engine/Source/`. Short names: `MAT`=`Runtime/Engine/Private/Materials/`, `MATH`=`Runtime/Engine/Public/Materials/`, `TR`=`MAT/HLSLMaterialTranslator.cpp`, `MEL`=`Editor/MaterialEditor/Private/MaterialEditingLibrary.cpp`, `SH`=`../Shaders/Private/`, `RU`=`Runtime/RenderCore/Private/RenderUtils.cpp`.
See also `water.md` (Single Layer Water) and `landscape.md` (terrain).

## 1. Decisions

1. **`r.Substrate=False`, written explicitly.** Author everything through the ordinary root inputs (BaseColor, Normal...). The same assets also compile with Substrate on, so the choice stays reversible.
2. **C++ editor commandlet builds the materials**, not Python. Python is the fallback for quick experiments.
3. **Few big masters, many instances.** Each master = texture-object parameters + a few parameter nodes -> **one Custom node per shader stage** -> root pins. All HLSL lives in `<Project>/Shaders/*.ush`, included as `/Project/...`.
4. In custom nodes sample with **`SampleGrad` + the view's shared samplers**, gradients from the helper in section 4.
5. **Set every usage flag in the builder.** A flag missing at cook time silently gives the grey default material.
6. **Run the builder with `-AllowCommandletRendering`**, wait for the compiler, then read the errors. Without that switch nothing is compiled and every material looks fine.

## 2. Substrate

| Fact | Where |
|---|---|
| `r.Substrate` default **0**, read-only | `RU:2068-2072` |
| `r.Substrate.ProjectGBufferFormat` default **1** (adaptive); 0 = blendable, one closure, faster | `RU:2084-2090` |
| The project wizard writes `r.Substrate=True` and `ProjectGBufferFormat=0`. A **hand-written .uproject does not get this**, so it is off | `Editor/GameProjectGeneration/Private/GameProjectUtils.cpp:199-212` |
| With Substrate on, root inputs are converted inside the shader translator ("hidden conversion", hard-coded true). The asset graph is not rewritten | `RU:2564-2570`, `Material.cpp:3554`, `TR:1537-1600` |
| So BaseColor/Metallic/... pins stay active unless `FrontMaterial` is connected | `Material.cpp:7784-7786` |
| With Substrate + adaptive GBuffer, DBuffer is forced on | `RU:1607-1613` |
| `BLEND_TranslucentColoredTransmittance` is Substrate only; without it, it falls back to Translucent | `Material.cpp` PostEditChangePropertyInternal |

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

Why off (judgement): nothing in our list needs layered slabs, the legacy GBuffer cost is fixed, and there is one translation path fewer to debug. What we give up: fuzz + subsurface + anisotropy on one surface, glints (nice on snow), several closures per pixel.
Fallback: set `r.Substrate=True` with `ProjectGBufferFormat=0`. Both cvars are read-only and in the shader key: restart and full shader recompile. Decide on day one.

### Shading model per surface

| Surface | Model | Pins and flags |
|---|---|---|
| Leaves, grass, fern | `MSM_TwoSidedFoliage`, `TwoSided=1` | `SubsurfaceColor` = transmitted colour, `Opacity` goes to `CustomData.a` (`SH ShadingModelsMaterial.ush:125-131`). `SubsurfaceColor` unconnected = black = no light through the leaf |
| Bark, rock, ground, deadwood | `MSM_DefaultLit` | displacement where needed |
| Dinosaur skin | `MSM_SubsurfaceProfile` + a weak profile | `Opacity` = scatter amount, paint it (membranes, mouth, eyelids high; back scales near 0). Fallback `MSM_DefaultLit` through an instance override (`bOverride_ShadingModel`) |
| Feather body shell | `MSM_Cloth` | `SubsurfaceColor` pin = Fuzz Color, `CustomData0` = Cloth amount |
| Feather cards | first `MSM_TwoSidedFoliage` masked; try `MSM_Hair` **[U look]** | Hair renames pins: Metallic = Scatter, Normal = **Tangent**, CustomData0 = Backlit |
| Animal eye | `MSM_ClearCoat` | simpler than `MSM_Eye`, which needs iris data |
| Walnut stock | `MSM_ClearCoat` | CustomData0 = coat, CustomData1 = coat roughness |
| Blued/bare steel | `MSM_DefaultLit` + `Anisotropy` | see below |
| Water | `MSM_SingleLayerWater` | opaque or masked only, not Nanite |
| Ice, snow | `MSM_DefaultLit`; ice optionally `MSM_SubsurfaceProfile` | |

Pin renames: `MAT/MaterialAttributeDefinitionMap.cpp:501-590`. Pin activity: `Material.cpp` `IsPropertyActive_Internal`.

- **Anisotropy** works only with DefaultLit and ClearCoat. Needs `r.AnisotropicMaterials=1`: code default 0, set to 0 at ShadingQuality 0-1 and 1 at 2+ (`../Config/BaseScalability.ini:1006-1034`). Direction = `Tangent` pin. It is a separate mesh pass (`Runtime/Renderer/Private/AnisotropyRendering.cpp`); no Nanite reference was found there, so keep the rifle non-Nanite.
- **Clear coat bottom normal**: node `UMaterialExpressionClearCoatNormalCustomOutput` (`Input`) + `r.ClearCoatNormal=1`.
- **Shading model per pixel**: `ShadingModel = MSM_FromMaterialExpression` + `UMaterialExpressionShadingModel` into `MP_ShadingModel`. Avoid it; use separate mesh sections.

## 3. C++ builder

### Modules
Editor module `DinoEditor` (Type `Editor`), Build.cs private: `Core, CoreUObject, Engine, UnrealEd, MaterialEditor, AssetTools, AssetRegistry, RenderCore, RHI, ImageCore, TargetPlatform`. No plugin needed.
Runtime needs only `Engine, RenderCore, RHI`.

### Key API

| Need | Name | Where |
|---|---|---|
| Root pins | `UMaterial::GetEditorOnlyData()` -> `UMaterialEditorOnlyData` (`BaseColor`, `Metallic`, ..., `WorldPositionOffset`, `Displacement`, `ClearCoat`, `PixelDepthOffset`, `CustomizedUVs[8]`, `FrontMaterial`) | `MATH/Material.h:325-440` |
| Pin by enum | `FExpressionInput* UMaterial::GetExpressionInputForProperty(EMaterialProperty)` | `Material.h:1890` |
| Create node | `UMaterialEditingLibrary::CreateMaterialExpression(UMaterial*, TSubclassOf<UMaterialExpression>, int32 X, int32 Y)` | `MEL:634` |
| Link nodes | `ConnectMaterialExpressions(From, FString OutName, To, FString InName)`, `ConnectMaterialProperty(From, OutName, EMaterialProperty)`; both return **bool, check it** | `MEL:905-943` |
| Link in C++ | `FExpressionInput::Connect(int32 OutputIndex, UMaterialExpression*)` | `Runtime/Engine/Public/MaterialExpressionIO.h:81` |
| Shading model | `UMaterial::SetShadingModel(EMaterialShadingModel)`; the field is private | `Material.h:1372` |
| Usage flags | `UMaterial::SetUsageByFlag(EMaterialUsage, bool)`; reading `bUsedWith*` directly is **deprecated in 5.8** | `Material.h:1567` |
| Same, for tools | `UMaterialEditingLibrary::SetBaseMaterialUsage` (recompiles on every call) | `MEL:830` |
| Per-instance usage, new | `SetMaterialUsageOverride(UMaterialInstanceConstant*, Usage, bOverride, bValue)` | `MEL:853` |
| Recompile | `TArray<FString> RecompileMaterial(UMaterial*)` | `MEL:1035` |
| Statistics | `GetStatistics(UMaterialInterface*)` -> instructions, `NumSamplers` | `MaterialEditingLibrary.h:20-53, 610` |
| Instance values | `SetMaterialInstanceScalar/Vector/Texture/StaticSwitchParameterValue`, then `UpdateMaterialInstance` | `MaterialEditingLibrary.h:421-490` |

`MP_CustomData0` = ClearCoat pin, `MP_CustomData1` = ClearCoatRoughness pin.

### Recipe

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

Traps:
1. **`DeleteAllMaterialExpressions` walks a view of the expression array while it removes from that array** (`MEL:559-569`). It can skip nodes or read stale entries. Copy the list first, as above.
2. `RecompileMaterial` returns errors **right after starting an async compile** (`MEL:1035-1059`). It catches node translation errors, **not HLSL errors inside custom nodes**. Wait, then read again.
3. Group all edits between one `PreEditChange` and one `PostEditChange`.
4. `UMaterialEditorOnlyData::Refraction`, `Opacity` etc. do nothing when the blend mode or shading model makes the pin inactive. No warning.
5. Do not enable `bEnableNewHLSLGenerator` / `r.Material.Translator.EnableNew` (default false, "prototype, WIP", `MAT/MaterialShared.cpp:107`).

### Python fallback
Plugin `PythonScriptPlugin` is **off by default**. Run: `UnrealEditor-Cmd.exe Proj.uproject -run=pythonscript -script="C:/x/build.py" -AllowCommandletRendering -unattended`.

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
`EditorAssetLibrary` needs the `EditorScriptingUtilities` plugin; `EditorAssetSubsystem` in UnrealEd does the same job.
Weak spot: `FCustomInput`, `FCustomOutput` and `ECustomMaterialOutputType` are not `BlueprintType` (`MATH/MaterialExpressionCustom.h:15-60`), so exposure of `unreal.CustomInput` etc. depends on the plugin's on-demand wrappers **[U]**. Custom nodes are our main tool, hence C++.

## 4. Custom nodes and the project .ush

### Mapping `/Project`
Separate small runtime module, `"LoadingPhase": "PostConfigInit"` in the .uproject. Global shaders assert without that phase (`Runtime/RenderCore/Private/Shader.cpp:315`).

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
- must start with `/`, must not end with `/`, no dots; the directory must exist; it must not contain a `Generated` subfolder; **mapping the same name twice asserts**;
- returns immediately in cooked builds, so the module is safe in the packaged game and `.ush` files are not shipped.

### What the translator generates (`TR:14086-14405`)
- Function `MaterialFloatN CustomExpressionK(FMaterialPixelParameters Parameters, inputs..., inout outputs...)`. In vertex stage the type is `FMaterialVertexParameters`. Node used in both stages = translated twice.
- No `return` anywhere in `Code` -> the text is wrapped as `return <Code>;`. With several statements write `return` yourself.
- Every named input must be connected ("missing input"). Unnamed inputs are skipped.
- Texture input `T` arrives as `Texture2D T, SamplerState TSampler`.
- **Virtual textures are not accepted** ("Bad type"); neither are static bools.
- World position (LWC) arrives twice: `float3 P` and `FWSVector3 LWCP`.
- Additional outputs are `inout`, initialised to 0.
- Includes are emitted before each function: start the `.ush` with `#pragma once`.
- `AdditionalDefines` are `#ifndef/#define` and **never undefined**: two nodes in one material with the same define and different values both get the first value. Use inputs or different function names.
- Custom node results have no analytic derivatives.

### Caching when the .ush changes
- The hash of every included file is part of the material shader-map key (`MAT/MaterialShared.cpp:817, 4725-4737`), and the cook records it too (`MAT/MaterialShader.cpp:561`). **A new process picks up edits automatically**; no asset re-save, no DDC wipe.
- File contents are cached inside a process. After editing with the editor running: console `recompileshaders changed`, or `FlushShaderFileCache()` (`Runtime/RenderCore/Public/ShaderCore.h:1565`) then `PreEditChange/PostEditChange`.
- A wrong include path is only a **Warning** ("Expression include file path '...' is invalid, removing from cached data", `MAT/MaterialCachedData.cpp:932-960`). It then also drops out of the hash. Treat that line as an error.
- One shared `.ush` recompiles every material that includes it. Split: `DinoCommon.ush` (stable), `DinoSurface.ush`, `DinoFoliage.ush`, `DinoWater.ush`.

### Samplers
- `ESamplerSourceMode` (`Runtime/Engine/Classes/Engine/EngineTypes.h:283`): `SSM_FromTextureAsset` uses a slot per texture; `SSM_Wrap_WorldGroupSettings` / `SSM_Clamp_WorldGroupSettings` do not. **`UMaterialExpressionTextureSample` defaults to the first one**: always set `SamplerSource`.
- The limit is 16 sampler registers in SM6 without bindless; Windows SM6 has `BindlessConfiguration=RayTracing`, so raster is not bindless (`../Config/Windows/BaseWindowsEngine.ini:54-55`). Unused `TSampler` arguments are expected to be stripped by DXC **[U]**; check `GetStatistics().NumSamplers`.
- In HLSL: `View.MaterialTextureBilinearWrapedSampler` (the misspelling is real) and `View.MaterialTextureBilinearClampedSampler` (`Runtime/Engine/Public/SceneView.h:1161-1163`). They carry the anisotropy of the World texture group and the TSR mip bias (`Runtime/Renderer/Private/SceneRendering.cpp:1817-1870`).
- `SampleGrad`: whether the sampler's LOD bias applies is hardware API behaviour; the engine scales gradients by `View.MaterialTextureDerivativeMultiply` only when it uses the asset's own sampler (`TR:7362-7420`). **With shared samplers do not multiply.**

### Derivatives and Nanite
- Nanite shading is compute with pixels remapped into 2x2 quads, so `ddx/ddy/Sample` work (`SH MaterialTemplate.ush:163-175`). But if the bytecode contains no derivative op, Nanite bins single pixels instead of quads (`SH Nanite/NaniteShadeBinning.usf:828-838, 968`): cheaper on foliage and small triangles.
- **Raster pass (masked, PDO, displacement) with derivative ops is forced off the software rasteriser** (`SH Nanite/NaniteRasterBinning.usf:419-423`). For dense foliage that is expensive. Opacity mask and displacement must be sampled with explicit gradients or level.
- In Nanite passes `Parameters.TexCoords_DDX[i]`, `TexCoords_DDY[i]`, `WorldPosition_DDX/_DDY` are filled analytically (`SH Nanite/NaniteVertexFactory.ush:851-871`). In ordinary passes they are not. Helper:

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
- The material needs a TextureCoordinate node, otherwise `NUM_TEX_COORD_INTERPOLATORS` is 0.
- Inside branches always use `SampleGrad`/`SampleLevel`, never `Sample`.
- Vertex stage (WPO): only `Texture2DSampleLevel`. The DDX/DDY nodes are pixel only.
- Texture-object inputs skip the sampler-type check. **BC5 normals need `UnpackNormalMap` by hand** (`SH Common.ush:1698`). sRGB decoding is done by hardware from the texture flag.

### Data that needs a graph node
Some data exists only when the translator saw the node; calling the getter from HLSL compiles and returns the default. Always feed these through real nodes into inputs:

| Data | Node | What the node switches on |
|---|---|---|
| Per-instance custom data | `UMaterialExpressionPerInstanceCustomData` (`DataIndex`, `ConstDefaultValue`), `...3Vector` | `USES_PER_INSTANCE_CUSTOM_DATA`, and **only if `MATUSAGE_InstancedStaticMeshes`** (`TR:14827`) |
| Per-instance random | `UMaterialExpressionPerInstanceRandom` | `NEEDS_PER_INSTANCE_RANDOM_PS` |
| Vertex colour | `UMaterialExpressionVertexColor` | `INTERPOLATE_VERTEX_COLOR` |
| World position without WPO | `UMaterialExpressionWorldPosition`, `WPT_ExcludeAllShaderOffsets` | `NEEDS_WORLD_POSITION_EXCLUDING_SHADER_OFFSETS` |
| Time | `UMaterialExpressionTime` | previous-frame time in the velocity pass |
| Scene textures | `UMaterialExpressionSceneTexture` | scene texture binding |

## 5. Nanite: WPO, masks, displacement, PDO

Supported: domain Surface; blend Opaque/Masked (`r.Nanite.AllowTranslucency` default 0, "Heavy WIP"); any shading model except SingleLayerWater (`Runtime/Engine/Private/Rendering/NaniteResources.cpp:3390-3410`). One unsupported section marks the material audit as an error.

- **Programmable raster** (extra cost and a raster bin per material) is triggered by WPO, masked, PDO, displacement, first-person output, or customized UVs together with masked/PDO (`Runtime/Engine/Public/NaniteSceneProxy.h:266-278`). `TwoSided` alone does not trigger it. Prefer **opaque modelled leaves** to masked cards.
- **WPO**: set `MaxWorldPositionOffsetDisplacement` (cm). 0 = no clamp **and no culling-bounds extension** (`Material.h:1210-1220`); wind then pops at screen edges. Limit by distance with `UStaticMeshComponent::SetWorldPositionOffsetDisableDistance(int32)`. Keep `bAlwaysEvaluateWorldPositionOffset=false`.
- **Motion vectors**: WPO is translated a second time for the previous frame, where the Time node becomes `View.PrevFrameGameTime` (`TR:5274-5295`, `TR:1665`). **Never read `View.GameTime` inside a WPO custom node**: the object gets zero velocity and smears. Pass Time as an input. `bIgnorePause=false` = game time, which follows fixed-timestep recording.
- MPC values have no previous-frame version. Do not multiply time by a changing MPC speed (phase jumps). Integrate the wind phase on the CPU and pass phase + previous phase, chosen with `UMaterialExpressionPreviousFrameSwitch`.
- **Displacement**: `bEnableTessellation=1` + `Displacement` pin (0..1) + `DisplacementScaling` (`Magnitude` 4 cm, `Center` 0.5). For distance: `bEnableDisplacementFade=1` + `DisplacementFadeRange` (`StartSizePixels` > `EndSizePixels`). `r.Nanite.Tessellation` default **1** in 5.8, `r.Nanite.DicingRate` 2 (`Runtime/Renderer/Private/Nanite/NaniteCullRaster.cpp:93-152`). The old per-project "allow" switch was not found. In the domain shader the texcoord gradients are replaced by crack-free ones, so use `DH_UVGrad`. Texture: `TC_Alpha` (BC4), as the enum tooltip advises.
- **Per-instance data**: ISM/HISM `SetNumCustomDataFloats(int32)`, `SetCustomDataValue(Instance, Index, Value, bMarkDirty)`, `SetCustomData(...)`, `InstancingRandomSeed`. Pixel-stage reads work with Nanite and GPU scene; for the rest pass the value through an interpolator.
- **Custom primitive data**: 36 floats (`Runtime/Engine/Public/SceneTypes.h:38`). Parameter node: `bUseCustomPrimitiveData=true`, `PrimitiveDataIndex=n`. Run time: `UPrimitiveComponent::SetCustomPrimitiveDataFloat/Vector4`. **Best channel for per-animal data** (wetness, blood, tint, age): no dynamic instance, no extra shading bin.
- **Vertex interpolator**: `UMaterialExpressionVertexInterpolator` (`Input`), pixel stage only, at most 16 scalars including UVs (`TR:1846-1860`).
- **PDO** is fine for rock/ground contact blends but makes the raster programmable. Avoid on foliage.

## 6. Usage flags

Set with `SetUsageByFlag` before the single `PostEditChange`. `MATUSAGE_StaticMesh` is on by default.

| Material | Flags (`MATUSAGE_`) |
|---|---|
| Trees, grass, rocks (Nanite + instances) | `Nanite`, `InstancedStaticMeshes`; `Voxels` if the mesh has Nanite voxel LODs |
| Terrain | `Nanite`, see landscape.md |
| Dinosaurs | `SkeletalMesh`; `MorphTargets` if used; `MeshDeformer` with a deformer graph; `Nanite` if Nanite skinned; `InstancedSkinnedMesh` for instanced crowds; `Clothing` if used |
| Rifle, hands | `SkeletalMesh` |
| Sprites / ribbons / mesh particles | `NiagaraSprites`, `NiagaraRibbons`, `NiagaraMeshParticles` |
| River splines | `SplineMesh` |
| Decals, post process, UI | none |

Enum: `MATH/MaterialInterface.h:76-135`. Missing flag: in the editor it is set and recompiled at first use when `bAutomaticallySetUsageInEditor`; in game the log says `missing usage flag ...! Default Material will be used in game` (`Material.cpp:1873-1965`). Each flag multiplies shader count, so do not tick everything. New in 5.8: instances can override flags.

## 7. Subsurface profile, parameter collections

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
Struct: `Runtime/Engine/Classes/Engine/SubsurfaceProfile.h:27-170`; maximum 256 profiles; `WorldUnitScale` default 0.1. Defaults `r.SSS.HalfRes=1` and `r.SSS.HalfRes.ForceSeparable=1` give the cheap filter; for recording set both to 0. A profile is not meant to change at run time.

**Material parameter collection**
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
Run time: `World->GetParameterCollectionInstance(C)->SetVectorParameterValue(Name, Value)`.
- Setters mark dirty; one uniform-buffer upload per collection per frame (`r.DeferUpdateRenderStates` 1). Tens of values every frame are cheap.
- **At most 2 collections per material** (`Runtime/Engine/Public/ParameterCollection.h:18`). Use one: `MPC_World` (wind, wind phases, season weights, wetness, snow, sun, trample window origin, player position).
- Set `ParameterId` by hand; otherwise "CollectionParameter has invalid parameter".
- Never delete and recreate the collection: new GUIDs break every saved material (`PostLoad` finds the name by GUID). Load it and append. Reserve spare vectors now, since a size change recompiles all users.

## 8. Decals, post process, render targets

**Footprints and blood on the ground (DBuffer)**: `MD_DeferredDecal`, `BLEND_Translucent`, connect only BaseColor / Normal / Roughness / Opacity. The connected pins decide what is written (`Runtime/Renderer/Private/DecalRenderingCommon.cpp:101-133`).
- With DBuffer, Modulate becomes Translucent; AlphaComposite never writes normals; Emissive runs as a separate later stage.
- Blood: dark red BaseColor + low Roughness, no Emissive. Footprint: Normal + Roughness + slight darkening. A decal cannot displace: use the trample map for real depth in mud and snow.
- Every opaque material pays 3 DBuffer samples by default (`MDR_ColorNormalRoughness`). Set `MaterialDecalResponse = MDR_None` on leaves, grass and animals.
- `UDecalComponent`: `DecalSize`, `SetDecalMaterial`, `SetFadeScreenSize`, `SetFadeOut(StartDelay, Duration, bDestroyOwner)`, `SetSortOrder`, `SetDecalColor` (read with the DecalColor node). Pool them; share one material and vary by `DecalColor`.
- Decals project from world space and **slide on a moving animal**. Wounds: 4-8 hit points in reference pose sent as custom primitive data, compared with `UMaterialExpressionPreSkinnedPosition` (vertex stage, through an interpolator). Set `bReceivesDecals=false` on animals.

**Post process + stencil**: `MD_PostProcess`, `MSM_Unlit` (lit is an error), output `EmissiveColor`.
- Mesh: `SetRenderCustomDepth(true)`, `SetCustomDepthStencilValue(n)`; ini `r.CustomDepth=3`.
- Read: `UMaterialExpressionSceneTexture`, `SceneTextureId = PPI_CustomStencil / PPI_CustomDepth / PPI_PostProcessInput0`.
- Hardware stencil test: `bEnableStencilTest`, `StencilCompare`, `StencilRefValue` (`Material.h:1168-1178`), cheaper for small areas.
- `BlendableLocation`: `BL_SceneColorAfterTonemapping` is the default; use `BL_SceneColorBeforeBloom` for lens effects in HDR, `BL_SceneColorBeforeDOF` for per-pixel work before TSR. The names `BL_BeforeTonemapping`, `BL_AfterTonemapping` are deprecated.
- Attach: `PostProcessSettings.AddBlendable(MID, 1.f)` (`Runtime/Engine/Classes/Engine/Scene.h:2639`).

**Dynamic instances**: `UMaterialInstanceDynamic::Create(Parent, Outer)`. For per-frame values cache the index: `InitializeScalarParameterAndGetIndex` + `SetScalarParameterByIndex` (same for Vector). Parameters only; no static switches.

**Trample map**
```cpp
UTextureRenderTarget2D* RT = NewObject<UTextureRenderTarget2D>(this);
RT->RenderTargetFormat = RTF_RGBA16f;  RT->ClearColor = FLinearColor::Black;
RT->AddressX = TA_Clamp; RT->AddressY = TA_Clamp;
RT->InitAutoFormat(1024, 1024);  RT->UpdateResourceImmediate(true);
UKismetRenderingLibrary::DrawMaterialToRenderTarget(this, RT_B, StepMID);   // StepMID reads RT_A
Swap(RT_A, RT_B);
```
- **A pass cannot read the target it writes**: two targets, swapped. The step material scrolls the window by whole texels, decays, and stamps N feet from vector parameters.
- `DrawMaterialToRenderTarget` sets up a canvas and flushes on every call (`Runtime/Engine/Private/KismetRenderingLibrary.cpp`). One call per target per frame. Many stamps: `BeginDrawCanvasToRenderTarget` / `K2_DrawMaterial` / `EndDrawCanvasToRenderTarget`, or a compute shader.
- It blocks on `EnsureIsComplete()` the first time in uncooked runs: warm it up at level start. It does nothing when `FApp::CanEverRender()` is false.
- Step material: `MD_Surface` + `MSM_Unlit` + Opaque, value in `EmissiveColor`. Negative values need `bAllowNegativeEmissiveColor`.
- Consumers read by world position: UV from MPC window origin; `SampleLevel` in WPO; `DH_CLAMP`; fade at the window border.
- Water ripples: water.md recommends a compute shader; the ping-pong above is the fallback.
- Reading the target back on the CPU stalls. Keep a CPU copy of footprints for the AI.

**Water**: `MSM_SingleLayerWater`, opaque or masked, sole shading model, **must** contain `UMaterialExpressionSingleLayerWaterMaterialOutput` (`ScatteringCoefficients`, `AbsorptionCoefficients` in 1/cm, `PhaseG`, `ColorScaleBehindWater`). Only CustomDepth and CustomStencil may be read through SceneTexture there. Details: water.md.

## 9. Textures

Direct creation in C++ is preferred to the importers: no Interchange, no naming heuristics, exact settings.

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

| Content | Compression | sRGB | Node sampler type |
|---|---|---|---|
| Albedo, opaque | `TC_Default` (BC1) or `TC_BC7` for hero assets | yes | Color |
| Albedo + alpha | `TC_BC7` | yes | Color |
| Normal | `TC_Normalmap` (BC5) | no | Normal |
| ORM, masks | `TC_Masks` (BC1/BC3) or `TC_BC7` | no | Masks / Linear Color |
| One mask, height, displacement | `TC_Alpha` (BC4, reads **red**) | no | Alpha |
| Data (splat, flow) | `TC_BC7` or `TC_HDR`, `TMGS_NoMipmaps` if exact | no | Linear Color |

- The sampler type must match the texture (`MATH/MaterialExpressionUtils.cpp:14-79`), else "Sampler type is X, should be Y". Call `AutoSetSampleType()`.
- `TC_Alpha`, `TC_Normalmap`, `TC_Masks` and HDR force sRGB off (`Runtime/Engine/Private/Texture.cpp`, `ValidateSettingsAfterImportOrEdit`).
- **Masked foliage**: `bDoScaleMipsForAlphaCoverage=true`, `AlphaCoverageThresholds=(0,0,0,0.5)`, otherwise leaves thin out with distance.
- **Specular shimmer**: `SetCompositeTexture(NormalMap)` + `CompositeTextureMode = CTM_NormalRoughnessToGreen` on the ORM texture (roughness in green).
- Size limit 16384 for ordinary textures; above that it becomes virtual when VT is on, or is reduced. Use powers of two, otherwise no streaming.
- 12 GB budget guide **[U]**: ground and bark 2K, hero animals 4K, cards 2K, rifle 4K.
- **Virtual textures: leave off.** They cannot enter a custom node and need matching sampler types. Ordinary mip streaming is enough for one map. Fallback for one huge unique terrain texture: `r.VirtualTextures=True` and plain TextureSample nodes with `SAMPLERTYPE_Virtual*`.
- Importer route: `UAssetImportTask` (`Filename`, `DestinationPath`, `DestinationName`, `bAutomated`, `bReplaceExisting`, `bSave`, `bAsync=false`) + `IAssetTools::ImportAssetTasks`. Interchange is used unless `Factory` is set (`Developer/AssetTools/Private/AssetTools.cpp:3564-3570`); set `Factory = UTextureFactory` for a predictable path. Fix the settings after import anyway.
- Before reading a built texture: `T->BlockOnAnyAsyncChange()`.

## 10. Finding shader errors headless

`FApp::CanEverRender()` is false in a commandlet without `-AllowCommandletRendering` (`Runtime/Core/Public/Misc/App.h:400-408`), and `CacheResourceShadersForRendering` then does nothing (`Material.cpp:2606`).

**A. Inside our builder (best)**
```
UnrealEditor-Cmd.exe Game.uproject -run=DinoBuildMaterials -AllowCommandletRendering -unattended -nosplash -nopause -stdout -FullStdOutLogOutput
```
Then `FinishAndCheck` from section 3; **return a non-zero code from `Main` on any error**. Needs the GPU and DX12 SM6, so `GMaxRHIShaderPlatform` is the real platform.

**B. No GPU, cook-like**
```
UnrealEditor-Cmd.exe Game.uproject -run=CompileShadersTestBed -materials=/Game/Mat/M_A.M_A+/Game/Mat/M_B.M_B -ExcludeGlobalShaders -ExcludeDefaultMaterials -targetplatform=Windows
```
`-all` checks every material (`Editor/UnrealEd/Private/Commandlets/CompileShadersTestBedCommandlet.cpp`). **It always returns 0**: search the log. Compiles all permutations for the set usage flags, so it is slow but catches vertex factories that A may not have needed.

Log lines (all are **Warnings** by default, not Errors):

| Category | Text | Meaning |
|---|---|---|
| `LogShaderCompilers` | `Failed to compile Material <name> for platform PCD3D_SM6, Default Material will be used in game.` + HLSL errors | error in HLSL (`ShaderCompiler.cpp:2306-2315`) |
| `LogMaterial` | `Failed to compile Material for platform ...` + `(Node X) ...` | graph/translation error (`Material.cpp:2719-2763`) |
| `LogMaterial` | `missing usage flag` | section 6 |
| `LogMaterial` | `Expression include file path` | wrong include |

- `r.MaterialLogErrorOnFailure=1` turns the second into an Error.
- Grep: `Failed to compile Material|missing usage flag|Expression include file path|Sampler type is|error X[0-9]+`.
- `r.DumpShaderDebugInfo` defaults to on-error (`ShaderCompiler.cpp:323`): generated source is in `Saved/ShaderDebugInfo`.
- Shader warnings are hidden unless `r.ShaderDevelopmentMode=1` (put it in `[ConsoleVariables]` while developing). It can also ask for a retry on error; keep `-unattended`.
- A failed material is saved without complaint and renders as the default checker/grey material.

## 11. Order of work

1. ini from section 2, `DinoShaders` module, one-line `.ush`, one test material through path A. Break the `.ush` on purpose and confirm the exit code is non-zero.
2. `MPC_World` with spare vectors.
3. Texture builder.
4. Masters: `M_Surface` (rock, bark, props), `M_Foliage`, `M_Terrain`, `M_Animal`, `M_Rifle`, `M_Water`, `M_Decal`, `M_Sky`, particles, `M_PP_*`. Everything else is an instance.
5. After each master: path A, a frame in game, then `GetStatistics` for samplers and instruction count.

Unverified and worth an early test: sampler stripping, `SampleGrad` sharpness with shared samplers under TSR, anisotropy on Nanite, look of Hair vs foliage model on feathers, Python access to custom node structs.
