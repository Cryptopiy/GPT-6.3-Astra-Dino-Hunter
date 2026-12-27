[Русский · машинный перевод](water.ru.md)

<!-- archive -->

# Water in UE 5.8.2 (lake, river, streams, puddles, ripples, ice, splashes)

Sources read: engine source only, nothing was run or compiled. Paths are relative to `C:/Program Files/Epic Games/UE_5.8/Engine/`.
Short names: `SLWR` = `Source/Runtime/Renderer/Private/SingleLayerWaterRendering.cpp`, `SLWS` = `Shaders/Private/SingleLayerWaterShading.ush`, `SLWC` = `Shaders/Private/SingleLayerWaterComposite.usf`, `BPPS` = `Shaders/Private/BasePassPixelShader.usf`.
**[U]** = unverified (memory, estimate or art starting value). Everything else was seen in source.

## 1. Decision

1. **Own static meshes + own Single Layer Water (SLW) material** for the lake, river and streams. Water height and flow come from our own height map and flow map, which the AI, buoyancy and audio also read on the CPU.
2. **Own ripple field**: a 512x512 height-field wave equation in an RDG global compute shader, 20.48 m window that follows the player, one `UTextureRenderTarget2D` read by the water, terrain and animal materials.
3. **Puddles, wet shore, caustics and rain on land go in the terrain material.** Not SLW: it fades refraction, reflection and caustics in thin water (section 3).
4. **Ice** is a separate opaque mesh, with a thin transition through the SLW `Opacity` input.
5. **Splashes**: a pool of ISM quads with ballistic WPO is the base. Niagara systems CAN be built from C++ in 5.8 (section 10), but that API is marked experimental.
6. Do not use the Water, WaterAdvanced or WaterExtras plugins. Fallback: `AWaterBodyCustom` or lake/river bodies from an editor commandlet (section 11).

Why not the plugin: body generation is gated by `GIsEditor || IsBodyDynamic()`; it adds a water-info render pass, quadtree, Landmass and Niagara dependencies; and its default materials are hard to tune headless. It uses the same SLW shading, so the surface looks no better.

## 2. How SLW renders (deferred, SM6)

Order: opaque + lighting -> (camera under water: fog, clouds, underwater translucency) -> copy scene colour/depth -> SLW base pass -> SLW reflections and composite -> main depth replaced with depth that includes water -> fog -> translucency. See `DeferredShadingRenderer.cpp:3865-3910`, `SLWR:1853`.

| Fact | Where | Consequence |
|---|---|---|
| Must be Opaque or Masked, and the only shading model | `Engine/Private/Materials/MaterialShared.cpp:6432-6448` | One material per water look, no mixing with DefaultLit |
| Legacy path requires the `SingleLayerWaterMaterialOutput` node | same | Compile error without it |
| **Nanite does not support SLW** | `NaniteResources.cpp:3407` `IsSupportedShadingModel` | Build water meshes with `NaniteSettings.bEnabled = false` |
| Only CustomDepth/CustomStencil are readable through `SceneTexture` | `HLSLMaterialTranslator.cpp:8163` | Use `UMaterialExpressionSceneDepthWithoutWater` for the bottom depth, pixel shader only |
| No DBuffer decals on SLW | `BPPS:1109` | Blood and foam on water go through the ripple field, not decals |
| Excluded from mesh distance fields and from the Lumen scene | `StaticMeshSceneProxy.cpp:340, 479` | Water never appears in software Lumen traces |
| Translucency is drawn after water, against depth that includes water | `DeferredShadingRenderer.cpp:3880-3886` | Submerged translucent things vanish. Fish, weeds and bubbles below the surface must be opaque or masked |
| Light evaluated forward per pixel (sun + light grid, VSM sampled) | `BPPS:1401-1485` | Sun glint and flashlight work. Many local lights over water cost |
| `CameraIsUnderWater` is hard-coded `false` | `BPPS:1698`, `SLWC:68` | Engine has no real underwater shading: we need a post process (section 9) |

### Inputs

`UMaterialExpressionSingleLayerWaterMaterialOutput` (`Engine/Public/Materials/MaterialExpressionSingleLayerWaterMaterialOutput.h`): `ScatteringCoefficients`, `AbsorptionCoefficients` (**unit 1/cm**), `PhaseG` [-1,1], `ColorScaleBehindWater` (default 1).

Main node pins used: BaseColor, Metallic, Specular, Roughness, Normal, Emissive, **Opacity**, Refraction, WPO.
- `Opacity` = coverage of an ordinary diffuse layer lying on the water (foam, algae, thin ice); `WaterVisibility = 1 - Opacity` (`BPPS:1140`). It is not transparency.
- `Specular` defines the IOR (`DielectricSpecularToF0`). Water F0 = 0.0204 -> **Specular = 0.255**.
- `RefractionMethod` (`Material.h:1188`): use `RM_IndexOfRefractionFromF0` (`EngineTypes.h:395`), which takes the IOR from Specular. It distorts from the full view-space normal; if a flat lake shows a constant image shift, switch to `RM_PixelNormalOffset`, which uses only the deviation from the vertex normal (`DistortionCommon.ush:16-39`).

### Maths worth knowing
```
transmittance = exp(-(S+A) * viewDepthThroughWater)          // SLWS:221
bottom also  *= exp(-(S+A) * verticalDepthOfScenePixel)      // SLWS:206  (absorbed twice: view path + light path)
refraction   *= saturate(thickness_cm / 30)                  // SLWS:120
colorScale    = lerp(1, ColorScaleBehindWater, saturate(thickness_cm * 0.02)) // SLWS:171,177
reflection   *= saturate(thickness_cm * 0.02)                // SLWC:250
```
Thickness is measured **along view depth**, not vertically. Below 50 cm the reflection dims: harmless at grazing angles, obvious when looking straight down into a 5-20 cm stream or puddle.

Starting coefficients [U, tune against the Astra reference], written per metre, divide by 100 for the pin:

| Water | Absorption RGB 1/m | Scattering RGB 1/m | PhaseG |
|---|---|---|---|
| Glacial lake, turquoise | 0.45, 0.09, 0.06 | 0.05, 0.12, 0.13 | 0.6 |
| River | 0.45, 0.12, 0.10 | 0.03, 0.05, 0.05 | 0.6 |
| Forest stream (tannin) | 0.35, 0.60, 1.20 | 0.02, 0.02, 0.015 | 0.5 |

Roughness 0.02-0.05 for calm water. Add wave normal variance to roughness with distance, or the far lake sparkles.

### Substrate on or off
- `r.Substrate` default is 0 (`RenderUtils.cpp:2069`), read-only.
- The legacy node keeps working with Substrate on: converted in `SubstrateLegacyConversion.ush:189-206`. **Write the legacy node; it covers both modes.**
- Trap: that conversion does `Albedo = S / (S + A)` with no epsilon. Keep `S + A > 1e-6` in every channel.
- Native node: `UMaterialExpressionSubstrateSingleLayerWaterBSDF` (`MaterialExpressionSubstrate.h:740`): BaseColor, Metallic, Specular, Roughness, Normal, EmissiveColor, TopMaterialOpacity, **WaterAlbedo** (= S/(S+A)), **WaterExtinction** (= S+A, 1/cm), WaterPhaseG, ColorScaleBehindWater; goes to `FrontMaterial`. It cannot be used with parameter blending (`MaterialExpressionSubstrate.cpp:2368`).

## 3. Console variables

| cvar | Default | Use |
|---|---|---|
| `r.Water.SingleLayer.Reflection` | 1 | 1 = same as scene (Lumen), 2 = captures + sky, 3 = SSR. Keep 1 |
| `r.Water.SingleLayer.Reflection.DownsampleFactor` | 1 | 1..2. Play: 1; first thing to set to 2 if over budget, together with Denoising 1 |
| `r.Water.SingleLayer.Reflection.DownsampleCheckerboard` | 0 | With factor 2, halves X only |
| `r.Water.SingleLayer.Reflection.Denoising` | 0 | 0 for mirror water, 1 if noisy or downsampled. **The help text of DownsampleFactor names `.Denoiser`; the real name is `.Denoising`** (`SLWR:92`) |
| `r.Water.SingleLayer.Reflection.ScreenSpaceReconstruction` | 0 | Keep 0 |
| `r.Water.SingleLayer.RefractionDownsampleFactor` | 1 | 1..2; 2 saves bandwidth, softens the river bed |
| `r.Water.SingleLayer.DepthPrepass` | 1, read-only | Keep: feeds VSM page marking. Active only if the platform supports VSM (`RenderUtils.cpp:1573`) |
| `r.Water.SingleLayer.VelocityOutputPass` | 1 | 0 none, 1 prepass, 2 base pass. Replaces the deprecated `ForceVelocity` |
| `r.Water.SingleLayer.TiledComposite`, `.TiledSceneColorCopy` | 1 | Keep |
| `r.Water.SingleLayer.DistanceFieldShadow` / `.ShadersSupportDistanceFieldShadow` (RO) | 1 / 1 | Set the RO one to 0 if we use only VSM: drops one R11G11B10 target |
| `r.Water.SingleLayer.ShadersSupportVSMFiltering` (RO) / `.VSMFiltering` | 0 / 0 | 1/1 only if tree shadows on water look noisy |
| `r.Water.SingleLayerWater.SupportCloudShadow` (RO; the name really is doubled) | 0 | 1 if clouds cast shadows, else the lake stays lit under a cloud |
| `r.SingleLayerWater.UsesLightFunctionAtlas` (RO) | 0 | Leave |
| `r.Water.SingleLayer.UnderwaterFogWhenCameraIsAboveWater` | false | Leave |
| `r.Water.SingleLayer.Refraction.Culling` + `.DistanceCulling`, `.FresnelCulling`, `.DepthCulling` | 0, -1, -1, -1 | Optional: skips scene work behind deep or far water |
| `r.Velocity.TemporalResponsiveness.Supported` (RO) | 0 | 1 enables the `TemporalResponsivenessOutput` material node: less TSR smearing of ripples, foam and rain rings |
| `r.Velocity.PixelShaderMotionVectorWorldOffset.Supported` (RO) | 0 | 1 enables `MotionVectorWorldOffsetOutput`: correct TSR motion for flow-map scrolling. Optional; both nodes are marked Experimental |

(RO) = `ECVF_ReadOnly`: put it in `DefaultEngine.ini` `[/Script/Engine.RendererSettings]` before shaders are compiled; changing it recompiles shaders.

```ini
[/Script/Engine.RendererSettings]
r.GenerateMeshDistanceFields=True
r.Water.SingleLayerWater.SupportCloudShadow=1
r.Velocity.TemporalResponsiveness.Supported=1
```

## 4. Reflecting the twin peaks (the main shot)

With Lumen active, SLW calls `RenderLumenReflections(... ELumenReflectionPass::SingleLayerWater ...)` (`SLWR:1702`). Chain: screen trace -> Lumen trace to `LumenMaxTraceDistance` (post process, default **20000 cm = 200 m**, `Scene.cpp:597`) -> far field or distant screen trace -> sky light.

The peaks are kilometres away, so:
- **`r.Lumen.Reflections.DistantScreenTraces`** (default 1) covers on-screen peaks when far field is off. Its `.MaxTraceDistance` is **200000 cm = 2 km**: raise to `1000000` (10 km) or the true distance.
- Trap: `UseDistantScreenTraces` also requires ray tracing culling to be enabled (`LumenReflectionTracing.cpp:260-266`). Do not set `r.RayTracing.Culling=0`.
- **Far field**: `r.LumenScene.FarField=1` (default 0), `r.LumenScene.FarField.MaxTraceDistance` 1.0e6 cm. Hardware ray tracing only; it traces a separate far-field ray tracing layer. Which meshes enter that layer (HLOD setup) is [U] here: check the Lumen note. With far field on, distant screen traces switch off unless the cvar is 2.
- **Off-screen peaks** (player looks down at the lake): screen traces miss and the sky cube is used. Real-time sky capture renders only sky materials, atmosphere and clouds, never the mountains (`ReflectionEnvironmentRealTimeCapture.cpp:740-800`), so the peaks vanish from the reflection. Options, best first:
  1. Far field with the mountain meshes in it.
  2. Non-real-time captured sky light: geometry beyond `SkyDistanceThreshold` (`SkyLightComponent.h:131`) is included; `RecaptureSky()` when weather, hour or season changes. Costs a hitch.
  3. A pre-rendered lake-centre panorama per season, blended in the water material's Emissive by reflection vector. Double counts with Lumen, needs a mask. Last resort.
- Planar reflection: no reference to it in the SLW composite, so adding a planar reflection actor does not help SLW.
- If near-shore trees look blobby, use hit lighting for reflections: `r.Lumen.HardwareRayTracing.LightingMode=2` (2 = reflections only; default 0). Recording preset only until measured.
- Call `Comp->SetVisibleInRayTracing(false)` on water (`PrimitiveComponent.h:1961`) so rays leaving the surface cannot hit the water itself.
- A calm glacial lake needs normal strength near 0, plus wind patches (low-frequency noise mask, 20-80 m, moving with the wind) where strength rises. That contrast is what reads as "real lake".

## 5. Meshes (built in the import commandlet)

- **Lake**: polygon from height map contour `H < LakeZ`, extended 1-2 m *under* the terrain so the terrain cuts the shoreline. Flat quads of 4-8 m, chunks of about 128 m for culling. No WPO needed.
- **River / streams**: ribbon along the carved spline, 0.5-1 m cells, Z following the water profile, also extended into the bank. Vertex colour = flow direction XY (0.5 biased), speed, foam seed. UV0 = along/across in metres.
- Everywhere: Nanite off, `CastShadow=false`, no collision (own water query), distance field irrelevant.
- River into lake: overlap 2-3 m and fade with Masked blend + dithering, or better share edge vertices at identical Z. Two SLW layers do not blend: the nearer one wins and does not see the other (single layer).
- CPU query shared by all gameplay: `bool GetWater(FVector2D XY, float& SurfaceZ, float& Depth, FVector2D& Flow)` from the same arrays that produced the meshes.

## 6. Material recipe (editor module, C++)

Build.cs of the editor module: `UnrealEd`, `MaterialEditor`, `AssetRegistry`. API: `UMaterialEditingLibrary` (`Source/Editor/MaterialEditor/Public/MaterialEditingLibrary.h:168, 232, 242, 267`).

```cpp
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "Materials/MaterialExpressionSingleLayerWaterMaterialOutput.h"

void SetupWaterMaterial(UMaterial* M)          // M already created in a package
{
    M->SetShadingModel(MSM_SingleLayerWater);
    M->BlendMode = BLEND_Opaque;
    M->TwoSided = true;                        // surface seen from below
    M->RefractionMethod = RM_IndexOfRefractionFromF0;
    M->bTangentSpaceNormal = false;            // we output a world-space normal

    auto Make = [M](TSubclassOf<UMaterialExpression> C){ return UMaterialEditingLibrary::CreateMaterialExpression(M, C); };

    auto* Spec = CastChecked<UMaterialExpressionScalarParameter>(Make(UMaterialExpressionScalarParameter::StaticClass()));
    Spec->ParameterName = TEXT("WaterSpecular"); Spec->DefaultValue = 0.255f;
    UMaterialEditingLibrary::ConnectMaterialProperty(Spec, TEXT(""), MP_Specular);

    auto Vec = [&](FName N, FLinearColor V){
        auto* P = CastChecked<UMaterialExpressionVectorParameter>(Make(UMaterialExpressionVectorParameter::StaticClass()));
        P->ParameterName = N; P->DefaultValue = V; return P; };
    auto* S = Vec(TEXT("Scattering"), FLinearColor(0.0005f, 0.0012f, 0.0013f));   // 1/cm
    auto* A = Vec(TEXT("Absorption"), FLinearColor(0.0045f, 0.0009f, 0.0006f));   // 1/cm

    auto* Out = CastChecked<UMaterialExpressionSingleLayerWaterMaterialOutput>(
        Make(UMaterialExpressionSingleLayerWaterMaterialOutput::StaticClass()));
    Out->ScatteringCoefficients.Connect(0, S);      // FExpressionInput::Connect, MaterialExpressionIO.h:81
    Out->AbsorptionCoefficients.Connect(0, A);
    // PhaseG, Roughness, Normal (Custom node, below), Opacity the same way

    UMaterialEditingLibrary::RecompileMaterial(M);  // returns compile errors: log them and fail the commandlet
}
```
Connect the output-node pins through the C++ members, as above: the pins are plain `UPROPERTY()` and their string names for `ConnectMaterialExpressions` are not verified. From Python, ask `get_material_expression_input_names` first.

Custom node: `UMaterialExpressionCustom` with `Code`, `OutputType`, `Inputs` (`FCustomInput{InputName, Input}`), `IncludeFilePaths` (`MaterialExpressionCustom.h:27-97`). Keep the maths in a `.ush` under our shader directory and include it as `/DinoWater/WaterSurface.ush`. Return one float4 to avoid `AdditionalOutputs` bookkeeping. Empty the default `Inputs` array before filling it.

Layers, in order:
1. **Base normal**: 3 tiled normal maps (8 m, 2.3 m, 0.6 m), moving in different directions, strength x wind patch mask. Lake target 0.02-0.08 [U].
2. **Flow map** (river), two-phase:
```hlsl
float2 Flow; // m/s, from vertex colour or flow texture
float  T  = Time / Period + Noise;             // Period 1.2-2 s; Noise breaks the global pulse
float  p0 = frac(T), p1 = frac(T + 0.5);
float  w  = abs(2 * p0 - 1);                   // weight of phase 1
float2 uv0 = UVm - Flow * (p0 - 0.5) * Period; // UVm in metres
float2 uv1 = UVm - Flow * (p1 - 0.5) * Period + 0.37;
float3 n   = lerp(UnpackN(uv0), UnpackN(uv1), w);
```
3. **Ripple field**: add its slope (section 7).
4. **Rain rings**: section 8.
5. **Foam** -> `Opacity` and `BaseColor`, Roughness to 0.6.
   Sources: shore = `1 - saturate((SceneDepthWithoutWater - PixelDepth) / d)`, better the baked vertical depth map (does not change with view angle); rapids = bed slope x speed; obstacles = baked distance to rocks; legs = ripple `foam` channel. Multiply by a flow-advected foam texture and threshold with `smoothstep`, so foam breaks up instead of fading. A calm lake gets almost no shore foam: only a 2-5 cm bright wet contact line.
6. **Normal**: world space, `normalize(float3(-slope.x, -slope.y, 1))`; the engine flips it for the underside of two-sided SLW materials (`MaterialTemplate.ush:4328`).

Seasonal parameters through one `UMaterialParameterCollection`: `UKismetMaterialLibrary::SetScalarParameterValue / SetVectorParameterValue` (`KismetMaterialLibrary.h:30,34`).

## 7. Interactive ripple field

Compute shader beats material draws: no canvas or PSO overhead per step, several substeps in one graph, exact texel scrolling. Fallback without shaders of our own: `UKismetRenderingLibrary::DrawMaterialToRenderTarget` (`KismetRenderingLibrary.h:82`) with an Unlit Emissive material and two RTs.

Parameters: N = 512, cell 4 cm, window 20.48 m, fixed substep 1/60 s. Stability in 2D: `c*dt/dx <= 0.707`. With c = 100 cm/s: 0.417, safe. At 30 fps run two substeps, never one long one.

**Module**: a plugin or game module `DinoWater` with `"LoadingPhase": "PostConfigInit"`. Otherwise the engine asserts "Shader type was loaded too late" (`RenderCore/Private/Shader.cpp:315`). Keep this module small (no gameplay classes) and export `RunRipple` and `FRippleState` with `DINOWATER_API`. Build.cs: `Core, CoreUObject, Engine, RenderCore, RHI, Projects`.

```cpp
void FDinoWaterModule::StartupModule()
{   // ShaderCore.h:1654
    const FString Dir = FPaths::Combine(IPluginManager::Get().FindPlugin(TEXT("DinoWater"))->GetBaseDir(), TEXT("Shaders"));
    AddShaderSourceDirectoryMapping(TEXT("/DinoWater"), Dir);
}
```

`Shaders/RippleSim.usf`
```hlsl
#include "/Engine/Private/Common.ush"
Texture2D<float4>   PrevState;     // r height cm, g velocity cm/s, b foam, a blood
RWTexture2D<float4> OutState;
RWTexture2D<float4> OutShade;      // rg slope, b foam, a blood
int2   Scroll;                     // cells the window moved since last step (first substep only)
int    GridSize; int NumSplats;
float  Dt, WaveK, Damp, FoamDecay, InvTwoCell;   // WaveK = (c/dx)^2
float4 SplatA[64];                 // xy centre in cells, z radius in cells, w height impulse
float4 SplatB[64];                 // x foam, y blood

float4 Fetch(int2 p)
{
    p += Scroll;
    return (any(p < 0) || any(p >= GridSize)) ? 0 : PrevState.Load(int3(p, 0));
}

[numthreads(8,8,1)]
void StepCS(uint2 Id : SV_DispatchThreadID)
{
    int2 p = Id;
    float4 s = Fetch(p);
    float lap = Fetch(p+int2(1,0)).r + Fetch(p-int2(1,0)).r + Fetch(p+int2(0,1)).r + Fetch(p-int2(0,1)).r - 4*s.r;
    s.g = (s.g + WaveK * lap * Dt) * Damp;
    s.r += s.g * Dt;
    for (int i = 0; i < NumSplats; ++i)
    {
        float2 d = (p + 0.5 - SplatA[i].xy) / max(SplatA[i].z, 1.0);
        float r2 = dot(d, d);
        if (r2 < 9)
        {
            float g = exp(-r2);
            s.r += SplatA[i].w * (1 - r2) * g;   // zero mean: adds no water, no DC drift
            s.b = max(s.b, SplatB[i].x * g);
            s.a = max(s.a, SplatB[i].y * g);
        }
    }
    s.b *= FoamDecay;
    float2 e = min(p + 0.5, GridSize - p - 0.5); // absorbing border, 32 cells
    float edge = saturate(min(e.x, e.y) / 32);
    s.rg *= lerp(0.9, 1, edge);
    OutState[Id] = clamp(s, -50, 50);
}

[numthreads(8,8,1)]
void ShadeCS(uint2 Id : SV_DispatchThreadID)     // Scroll = 0 here
{
    int2 p = Id;
    float2 e = min(p + 0.5, GridSize - p - 0.5);
    float edge = saturate(min(e.x, e.y) / 32);
    float2 slope = float2(Fetch(p+int2(1,0)).r - Fetch(p-int2(1,0)).r,
                          Fetch(p+int2(0,1)).r - Fetch(p-int2(0,1)).r) * InvTwoCell;
    float4 s = Fetch(p);
    OutShade[Id] = float4(slope, s.ba) * edge;
}
```

C++ (render part)
```cpp
#include "GlobalShader.h"
#include "ShaderParameterStruct.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "TextureResource.h"

class FRippleStepCS : public FGlobalShader
{
public:
    DECLARE_GLOBAL_SHADER(FRippleStepCS);
    SHADER_USE_PARAMETER_STRUCT(FRippleStepCS, FGlobalShader);
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, PrevState)
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutState)
        SHADER_PARAMETER(FIntPoint, Scroll)
        SHADER_PARAMETER(int32, GridSize)
        SHADER_PARAMETER(int32, NumSplats)
        SHADER_PARAMETER(float, Dt)
        SHADER_PARAMETER(float, WaveK)
        SHADER_PARAMETER(float, Damp)
        SHADER_PARAMETER(float, FoamDecay)
        SHADER_PARAMETER_ARRAY(FVector4f, SplatA, [64])
        SHADER_PARAMETER_ARRAY(FVector4f, SplatB, [64])
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P)
    { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FRippleStepCS, "/DinoWater/RippleSim.usf", "StepCS", SF_Compute);

class FRippleShadeCS : public FGlobalShader
{
public:
    DECLARE_GLOBAL_SHADER(FRippleShadeCS);
    SHADER_USE_PARAMETER_STRUCT(FRippleShadeCS, FGlobalShader);
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, PrevState)
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutShade)
        SHADER_PARAMETER(FIntPoint, Scroll)
        SHADER_PARAMETER(int32, GridSize)
        SHADER_PARAMETER(float, InvTwoCell)
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P)
    { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FRippleShadeCS, "/DinoWater/RippleSim.usf", "ShadeCS", SF_Compute);

struct FRippleState { TRefCountPtr<IPooledRenderTarget> State; };    // render thread only; hold by TSharedPtr, thread safe
struct FRippleFrame { int32 Steps = 0; FIntPoint Scroll = FIntPoint::ZeroValue; TArray<FVector4f> A, B; float C = 100.f, Dx = 4.f, Dt = 1.f/60.f; };

static void RunRipple(FRHICommandListImmediate& RHICmdList, FRippleState& St, FTextureRenderTargetResource* Out, const FRippleFrame& F)
{
    constexpr int32 N = 512;
    FRDGBuilder GB(RHICmdList, RDG_EVENT_NAME("DinoRipples"));
    const FRDGTextureDesc Desc = FRDGTextureDesc::Create2D(FIntPoint(N, N), PF_FloatRGBA, FClearValueBinding::Black,
        TexCreate_ShaderResource | TexCreate_UAV);
    FRDGTextureRef Cur;
    if (St.State.IsValid()) { Cur = GB.RegisterExternalTexture(St.State); }
    else { Cur = GB.CreateTexture(Desc, TEXT("Dino.Ripple.Init")); AddClearUAVPass(GB, GB.CreateUAV(Cur), FLinearColor(0,0,0,0)); }

    FGlobalShaderMap* Map = GetGlobalShaderMap(GMaxRHIFeatureLevel);
    TShaderMapRef<FRippleStepCS> StepCS(Map);
    for (int32 i = 0; i < F.Steps; ++i)
    {
        FRDGTextureRef Next = GB.CreateTexture(Desc, TEXT("Dino.Ripple.State"));
        auto* P = GB.AllocParameters<FRippleStepCS::FParameters>();
        P->PrevState = Cur;  P->OutState = GB.CreateUAV(Next);
        P->Scroll = i == 0 ? F.Scroll : FIntPoint::ZeroValue;
        P->GridSize = N;     P->Dt = F.Dt;
        P->NumSplats = i == 0 ? FMath::Min(F.A.Num(), 64) : 0;
        P->WaveK = FMath::Square(F.C / F.Dx);
        P->Damp = FMath::Exp(-0.8f * F.Dt);  P->FoamDecay = FMath::Exp(-0.6f * F.Dt);
        for (int32 k = 0; k < P->NumSplats; ++k) { P->SplatA[k] = F.A[k]; P->SplatB[k] = F.B[k]; }
        FComputeShaderUtils::AddPass(GB, RDG_EVENT_NAME("RippleStep"), StepCS, P, FComputeShaderUtils::GetGroupCount(FIntPoint(N, N), 8));
        Cur = Next;
    }
    TShaderMapRef<FRippleShadeCS> ShadeCS(Map);
    auto* Q = GB.AllocParameters<FRippleShadeCS::FParameters>();
    Q->PrevState = Cur;  Q->OutShade = GB.CreateUAV(Out->GetRenderTargetTexture(GB));     // UnrealClient.h:59
    Q->Scroll = FIntPoint::ZeroValue;  Q->GridSize = N;  Q->InvTwoCell = 0.5f / F.Dx;
    FComputeShaderUtils::AddPass(GB, RDG_EVENT_NAME("RippleShade"), ShadeCS, Q, FComputeShaderUtils::GetGroupCount(FIntPoint(N, N), 8));
    GB.QueueTextureExtraction(Cur, &St.State);
    GB.Execute();
}
```
External textures are returned to `ERHIAccess::SRVMask` at the end of the graph by default (`RenderGraphResources.h:361`), so materials can sample the RT with no manual transition.

Game thread (a `UTickableWorldSubsystem` in the game module, or an actor)
```cpp
RT = NewObject<UTextureRenderTarget2D>(this);
RT->bCanCreateUAV = true;                 // TextureRenderTarget.h:33, BEFORE Init
RT->AddressX = RT->AddressY = TA_Clamp;
RT->ClearColor = FLinearColor::Transparent;
RT->InitCustomFormat(512, 512, PF_FloatRGBA, /*bInForceLinearGamma*/ true);
RT->UpdateResourceImmediate(true);

// Tick
Acc = FMath::Min(Acc + DeltaTime, 4.f / 60.f);
Frame.Steps = FMath::FloorToInt32(Acc * 60.f + 1e-3f);  Acc -= Frame.Steps / 60.f;
if (Frame.Steps > 0)                      // on 0-step frames keep splats queued and do NOT move the origin
{
    const FIntPoint NewCell(FMath::FloorToInt32(Player.X / 4.0) - 256, FMath::FloorToInt32(Player.Y / 4.0) - 256);
    Frame.Scroll = NewCell - OriginCell;  OriginCell = NewCell;
    // queue splats in WORLD units; convert here, after OriginCell moved: centre = World.XY / 4 - OriginCell, radius = cm / 4
    UKismetMaterialLibrary::SetVectorParameterValue(World, MPC, TEXT("RippleOrigin"),
        FLinearColor(OriginCell.X * 4.f, OriginCell.Y * 4.f, 1.f / 2048.f, 0.f));
    FTextureRenderTargetResource* Res = RT->GameThread_GetRenderTargetResource();
    ENQUEUE_RENDER_COMMAND(DinoRipple)([St = State, Res, F = MoveTemp(Frame)](FRHICommandListImmediate& RHICmdList)
        { RunRipple(RHICmdList, *St, Res, F); });
}
```
Material: `uv = (WorldPos.xy - RippleOrigin.xy) * RippleOrigin.z`, sample, `slope += rg`, foam and blood from `ba`, valid only for `uv` in 0..1 (the shader already fades the border). RippleOrigin and the RT change in the same frame, so nothing swims. Give the texture a `TextureSampleParameter2D` and set it once with `UMaterialInstanceDynamic::SetTextureParameterValue`.

Drivers:
- **Legs**: per foot and shin bone in water, a splat when the bone moves: radius = limb radius, impulse = `clamp(speed * 0.02, 0, 3)` cm [U], foam from speed. Emit along the segment prev->current every ~half radius so a fast leg leaves no gaps.
- **Standing animal in a river**: small constant splats with alternating sign upstream, plus baked V-shaped foam.
- **Bullet**: radius 3 cells, impulse 6-10, plus splash. **Heavy footsteps** (T. rex): small splats at puddles and shore, that is the "trembling puddle" cue from the task; the terrain puddle material must read the same RT.
- **Rain**: do not simulate; use procedural rings.
- More than one group of animals: only the window around the player is simulated. Distant animals get a wake decal-like mask in the material or just foam sprites.

Shore reflection (optional): bind the baked land mask and return the centre height for land neighbours. Low visual value; skip first.

## 8. Rain rings, puddles, wet shore, caustics, ice

**Rain rings** (shared `.ush`, used by water and terrain):
```hlsl
float2 RainSlope(float2 Pm, float T, float Amount)   // Pm world XY in metres
{
    float2 sum = 0;
    [unroll] for (int L = 0; L < 3; ++L)
    {
        float2 q = Pm * (3.0 + L * 1.7) + L * 17.3, c = floor(q), f = frac(q) - 0.5;
        float3 h = frac(sin(float3(dot(c, float2(127.1,311.7)), dot(c, float2(269.5,183.3)), dot(c, float2(419.2,371.9)))) * 43758.5);
        float  t = frac(T * (0.9 + 0.4 * h.z) + h.z);
        float2 d = f - (h.xy - 0.5) * 0.4;
        float  r = length(d) + 1e-4, w = (r - t * 0.35) * 40;
        sum += d / r * sin(w) * exp(-w * w * 0.15) * (1 - t) * (1 - t) * step(h.x, Amount);
    }
    return sum;                                       // scale 0.1-0.3, fade out by 25 m
}
```
Wrap world XY (for example modulo 1024 m) before `sin` hashing, or precision breaks far from the origin.

**Puddles** (terrain material): `wet = saturate((PuddleLevel - Height01) * k)`, Height01 = micro height + track depth texture. In puddles: BaseColor x 0.35, Roughness 0.03, Specular 0.255, flat normal + rain + ripple slope. Lumen reflects it like any opaque surface. Tracks fill first because they are lower.

**Wet shore**: `w = 1 - smoothstep(0, 25 cm, PixelZ - WaterZ + noise)`; BaseColor x lerp(1, 0.45, w), Roughness -> 0.25, plus submerged darkening and algae tint below the surface. WaterZ from the baked surface map for the river, constant for the lake.

**Caustics**: put them in the **terrain and rock materials**, not in `ColorScaleBehindWater`: that input fades to nothing below 50 cm, exactly where caustics are strongest. Multiply BaseColor (not Emissive, so shadow still hides them) by `1 + k * caustic * exp(-depth/2m) * sunVisibleFactor`, two scrolling samples combined with `min`. Reduce k in cloud and rain.

**Ice at the margin (winter)**: opaque DefaultLit mesh = baked contour band where water depth < 40-80 cm (scaled by an `IceAmount` threshold on a distance-to-shore texture, Masked with noisy edge), 1-2 cm above the water, cracks, frosted roughness 0.15-0.5, snow on the shore side. Skim ice beyond it: `Opacity` 0.1-0.4 in the SLW material with a pale BaseColor and an ice normal. Ripples must be masked by ice. Gameplay reads the same threshold (walkable or breaks).

## 9. Submerged animals, the rifle, camera under water

- **Legs**: any opaque mesh is refracted and absorbed for free. The bilateral sample rejects foreground pixels, so legs above the surface do not bleed into the refraction (`SingleLayerWaterCommon.ush:112-160`). Add in the skin/feather material: a dark, smooth wet band up to `MaxWetZ` (per-animal parameter, dries over 1-3 minutes), and droplets as sprites from the belly line.
- **Thin fur or feather cards** must be Masked, not Translucent (order rule in section 2).
- **Rifle and arms**: ordinary opaque depth, so they intersect the surface correctly if drawn at true world position. If the first-person path scales or shifts depth, the contact is wrong [U]. Simplest rule: when eye height above water < 60 cm or depth > chest, lower/raise the weapon and block firing.
- **Under water**: the engine only changes the translucency and fog order through `FSceneView::UnderwaterDepth` (>0 means under water; `SceneView.h:1793, 2045`) and `WaterIntersection` (`SceneView.h:1455`). The Water plugin fills them (`WaterSubsystem.cpp:999`); without it we do:
```cpp
class FDinoUnderwaterExt : public FWorldSceneViewExtension     // SceneViewExtension.h:292
{
public:
    FDinoUnderwaterExt(const FAutoRegister& R, UWorld* W) : FWorldSceneViewExtension(R, W) {}
    virtual void SetupView(FSceneViewFamily&, FSceneView& V) override
    {   // game thread, called from LocalPlayer.cpp:1011
        const FVector Eye = V.ViewMatrices.GetViewOrigin();
        const float Depth = QueryWaterZ(Eye) - Eye.Z;                         // our function
        V.UnderwaterDepth = Depth > 0 ? Depth : -1.f;
        V.WaterIntersection = FMath::Abs(Depth) < 30.f ? EViewWaterIntersection::PossiblyIntersectingWater
            : (Depth > 0 ? EViewWaterIntersection::InsideWater : EViewWaterIntersection::OutsideWater);
    }
};
// Ext = FSceneViewExtensions::NewExtension<FDinoUnderwaterExt>(World);
```
- **Look**: post process material, `BL_SceneColorBeforeDOF` (`BlendableInterface.h:23`), only added when |depth| < 1 m. Per pixel: rebuild the near-plane world position; if it is below WaterZ, apply `exp(-(S+A)*min(sceneDepth, distance to surface along the ray))` + in-scatter, slight blur and UV wobble; draw a 1-2 cm bright meniscus at the line. PostProcess domain may also read `SceneDepthWithoutWater`.
- Post process on a wet lens for 2 s after emerging. Low-pass the audio.

## 10. Splashes

### Base: ISM pool, no authoring (recommended)
One `UInstancedStaticMeshComponent` with a quad mesh, Masked (or Translucent for mist) material, `SetNumCustomDataFloats(8)`: spawn time, velocity XYZ, size, life, seed, type. Material WPO: `v*t + 0.5*g*t*t`, camera-facing expansion, stretch along velocity; opacity by life; kill by collapsing to zero size after life or below WaterZ. Set `bUsedWithInstancedStaticMeshes`.
- Ring buffer of 2048; on spawn: `BatchUpdateInstancesTransforms` (`InstancedStaticMeshComponent.h:388`) + `SetCustomData(Index, Floats, true)` (`:330`).
- Prev-frame WPO is generated automatically (`HLSLMaterialTranslator.cpp:1664`), so TSR gets motion vectors.
- Expand component bounds (`SetBoundsScale` or a large static bounds), or splashes get culled: bounds do not know about WPO.
- Use the same clock on both sides: write the spawn time in the time base the material `Time` node uses; check once that it equals `World->GetTimeSeconds()` in fixed-step recording [U].
- Recipes [U]: footstep 12-20 droplets 0.5-2 cm at 1-3 m/s + 1 crown card + ripple splat; bullet 30-60 droplets, narrow 6-10 m/s column, mist puff; T. rex step x3 scale plus foam 1.5 m.

### Niagara from C++: possible in 5.8
`UNiagaraExternalEditUtilities` in module **NiagaraEditor** (`Plugins/FX/Niagara/Source/NiagaraEditor/Public/NiagaraExternalSystemEditorUtilities.h:1237`), header marked "EXPERIMENTAL! DO NOT USE EXCEPT FOR TESTING". Exported statics: `CreateNiagaraSystem(Name, Path, TemplateSystem, Context)`, `AddEmitter(TemplateEmitter, Name, OutTopology, Context)`, `AddModule`, `AddRenderer`, `AddSetParametersModule`, `AddUserVariable`, `SetStackInputData`, `SetEmitterData`, `SetRendererData`, `GetEmitterTopology`, `GetSystemCompileState`, `GetStackIssues`.
```cpp
#include "NiagaraExternalSystemEditorUtilities.h"   // Build.cs (editor): Niagara, NiagaraCore, NiagaraEditor
FNiagaraExternalEditContext Ctx;
UNiagaraSystem* Tmpl = LoadObject<UNiagaraSystem>(nullptr, TEXT("/Niagara/DefaultAssets/Templates/Systems/DirectionalBurst.DirectionalBurst"));
UNiagaraSystem* Sys  = UNiagaraExternalEditUtilities::CreateNiagaraSystem(TEXT("NS_Splash"), TEXT("/Game/FX"), Tmpl, Ctx);
FNiagaraExternalEditContext Edit(Sys);              // a context is bound to one system
// GetSystemSummary/GetEmitterTopology -> real emitter, script, module and input names -> SetStackInputData(...)
for (const FText& E : Edit.Errors) { UE_LOG(LogTemp, Error, TEXT("%s"), *E.ToString()); }
```
- `AddEmitter` needs a non-null template (`NiagaraExternalSystemEditorUtilities.cpp:2110`); use `/Niagara/DefaultAssets/Templates/Emitters/` (Minimal, Fountain, DirectionalBurst, OmnidirectionalBurst, SimpleSpriteBurst...).
- `SetSystemData / SetEmitterData / SetRendererData` take a JSON string of properties. A default property provider is built in (`.cpp:416-431`), so no registration is needed.
- The same functions are wrapped as `unreal.NiagaraToolset_System` by plugin `Experimental/Toolsets/NiagaraToolsets` (editor only; depends on ToolsetRegistry). Python visibility in a commandlet [U].
- The edit context builds Niagara view models; whether this survives `-run=` without Slate is [U]. If it asserts, run it from `UnrealEditor-Cmd` with `-ExecutePythonScript` or a full editor with `-ExecCmds`.
- Cheapest useful route: duplicate a template system and drive it by user variables and our material.

**Plan**: ship the ISM pool first; spend one short test on the Niagara route; adopt it only if it works the first evening.

## 11. What the plugins offer

| Plugin | Reusable | Not worth it / traps |
|---|---|---|
| **Water** (Experimental, off by default, PostConfigInit, needs Landmass, Niagara, GeometryProcessing) | `AWaterBodyLake/River/Custom`, `AWaterZone`, `UBuoyancyComponent`, underwater PP; textures (`/Water/Textures/Foam`, `/Normals`, `/Caustics`) as quick placeholders | `UpdateAll` works only if `GIsEditor` or the body is dynamic (`WaterBodyComponent.cpp:1564-1577`): create bodies in the commandlet and save the map, not in game. Material needs `bUsedWithWater`. No depth without ground actors: landscape, or `UWaterTerrainComponent` on meshes; otherwise `r.Water.FallbackDepth` 3000 |
| **WaterAdvanced** | `UShallowWaterSubsystem`: Niagara grid around the player pawn, default 2000 cm / 512 cells (`ShallowWaterCommon.h:18-20`), `RegisterImpact(Position, Velocity, Radius)` | Needs Water bodies + a WaterZone + physics assets; default 6 active pawns; base class abstract; `UseDefaultShallowWaterSubsystem=false` by default. `AShallowWaterRiver` bake functions are `WITH_EDITOR`. Too much coupling for what 100 lines of compute give |
| **WaterExtras** | Test maps and samples only, described as not for shipping | Skip |

If the fallback is needed (editor commandlet), copy what the actor factory does (`WaterBodyActorFactory.cpp:30-66`); a bare `SpawnActor` leaves the materials empty:
```cpp
AWaterZone* Zone = World->SpawnActor<AWaterZone>();  Zone->SetZoneExtent(FVector2D(400000, 400000));
AWaterBodyLake* Lake = World->SpawnActor<AWaterBodyLake>(LakePos, FRotator::ZeroRotator);
UWaterBodyComponent* C = Lake->GetWaterBodyComponent();
C->SetWaterMaterial(OurSLW);                         // WaterBodyComponent.h:229
C->SetWaterStaticMeshMaterial(OurSLW);
C->SetWaterInfoMaterial(GetDefault<UWaterRuntimeSettings>()->GetDefaultWaterInfoMaterial());
Lake->GetWaterSpline()->ResetSpline(ShorePointsLocal);          // WaterSplineComponent.h:70
FOnWaterBodyChangedParams P; P.bShapeOrPositionChanged = true; P.bUserTriggered = true; // user-triggered also assigns the zone
C->OnWaterBodyChanged(P);
```
River width, depth and velocity: `UWaterSplineMetadata::RiverWidth / Depth / WaterVelocityScalar` (`FInterpCurveFloat`). Water tile 2400 cm, tessellation factor 6, max 256 tiles per side: an oversized zone silently coarsens.

**Buoyancy**: not needed for wading animals. For logs: 4 points, force `rho*g*submergedVolume` + drag towards flow, from our `GetWater()`.

## 12. Cost at 2560x1440

No official millisecond figures were found (Epic's docs and forum threads give none). Computed memory at full 1440p internal resolution:

| Resource | Size |
|---|---|
| Scene colour copy (RGBA16F) | 29.5 MB |
| Depth without water (R32F) | 14.7 MB |
| Separated sun light (R11G11B10) | 14.7 MB |
| Ripple state x2 + shade RT (512^2 RGBA16F) | 6 MB |

TSR at 67 % divides the first three by about 2.25.

Budget targets, all [U], to be measured with `ProfileGPU` / `stat gpu` scopes (`SingleLayerWaterDepthPrepass`, `SingleLayerWater`, `SLW::LumenReflections`, `DinoRipples`): lake filling half the screen <= 2.5 ms total, reflections being most of it; ripples <= 0.1 ms per substep.
Reduction order: `Reflection.DownsampleFactor=2` + `Denoising=1` -> fewer normal-map samples beyond 50 m (dynamic branch) -> `RefractionDownsampleFactor=2` -> drop DF shadow support.
Recording preset: factor 1, hit lighting for reflections, denoising judged by eye. Keep the simulation on fixed 1/60 substeps so play and recording match.

## 13. Trap list

1. SLW + Nanite mesh = unsupported. Turn Nanite off on every water mesh.
2. Coefficients are per **centimetre**. Per-metre values give ink.
3. Thin water loses reflection, refraction and caustics (<50 / <30 / <50 cm).
4. `Opacity` means a solid layer on top, not transparency.
5. Zero extinction in a channel + Substrate = division by zero.
6. Peaks disappear from the reflection when off-screen; 200 m Lumen and 2 km distant-trace limits.
7. Submerged translucency is invisible; no decals on water.
8. Underwater shading does not exist in the engine: post process needed.
9. Shader module must load at PostConfigInit.
10. `bCanCreateUAV` before `InitCustomFormat`; scroll only in whole cells; move the origin only on frames that step.
11. Read-only cvars belong in ini before the first shader compile.
12. WPO splashes need enlarged bounds.
13. Two overlapping SLW surfaces do not blend at a river mouth.

## 14. Order of work

1. Water height, depth and flow arrays from the height map + `GetWater()`; lake and river meshes.
2. SLW material: colour, normal, reflections of the peaks. Screenshot against the reference; fix distances here.
3. Terrain: wet shore, caustics, puddles.
4. Ripple module; legs, bullets, footsteps.
5. Foam, rain rings, ISM splashes. 6. Ice and seasons. 7. Underwater view.
First compile risks to check: ripple module (load phase, shader path), then `RecompileMaterial` errors.
