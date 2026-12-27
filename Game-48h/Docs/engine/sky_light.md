[Русский · машинный перевод](sky_light.ru.md)

<!-- archive -->

# Sky, light, weather, exposure, post (UE 5.8.2)

Read from the installed source only; nothing here was compiled or profiled. "UNVERIFIED" = judgement or estimate, to be measured in the project.
Path prefixes: `R/` = Engine/Source/Runtime/Renderer/Private, `E/` = Engine/Source/Runtime/Engine, `S/` = Engine/Shaders/Private, `SCAL` = Engine/Config/BaseScalability.ini.
Quality levels: @0 Low, @1 Medium, @2 High, @3 Epic, @Cine.

## 1. Decision

| System | Use | Fallback |
|---|---|---|
| GI / reflections | Lumen, **software tracing, Global SDF** (`r.Lumen.TraceMeshSDFs=0`), GI scalability **High (@2)** + selected Epic foliage cvars | `r.Lumen.FinalGatherMethod=0` (Irradiance Field Gather, the Medium path, SCAL:332) |
| Sun/moon shadows | Virtual Shadow Maps, everything Nanite, WPO cut by distance | lower page density (`ResolutionLodBiasDirectional`), then CSM |
| MegaLights | off (one shadowed directional light plus a campfire; directional support is off by default and it needs HWRT) | - |
| Sky | SkyAtmosphere + own `bIsSky` dome (stars, moon) + real time sky capture | drop the dome, let SkyAtmosphere draw the sky |
| Clouds | VolumetricCloud with own material (Custom node) | shipped `m_SimpleVolumetricCloud_Inst` with a MID |
| Fog | ExponentialHeightFog (2 layers) + volumetric fog, LocalFogVolume for lake mist | no volumetric fog in Low |
| Exposure | lux/nits everywhere, extended range, histogram inside a narrow window that C++ moves | `AEM_Manual` with bias = -EV |
| Tone | Filmic, softer curve, `BlueCorrection`/`ExpandGamut` lowered, grading in C++ | `ETonemappingMethod::StandardACES` for comparison |
| Rain/snow | camera-attached ISM volume, WPO material, baked canopy mask | - |

One actor (`ADinoSkyController`) owns all components and has one entry point `Apply(TimeOfDay, Weather, Season)`, called every frame.

No plugin is mandatory. Optional: `CelestialVault` (beta, depends on experimental `DaySequence`) only for its night textures. Build.cs: `Engine`, `Core`, `CoreUObject`, `RenderCore`; editor commandlet module: `UnrealEd`, `MaterialEditor`, `AssetRegistry`.

## 2. DefaultEngine.ini

```ini
[/Script/Engine.RendererSettings]
r.DynamicGlobalIlluminationMethod=1
r.ReflectionMethod=1
r.GenerateMeshDistanceFields=True
r.Lumen.TraceMeshSDFs=0
r.Shadow.Virtual.Enable=1
r.AllowStaticLighting=False
r.SkinCache.CompileShaders=True
r.AntiAliasingMethod=4
r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange=1
r.DefaultFeature.AutoExposure.Bias=0
r.DefaultFeature.LensFlare=0
r.DefaultFeature.LocalExposure.HighlightContrastScale=0.8
r.DefaultFeature.LocalExposure.ShadowContrastScale=0.85
r.EyeAdaptation.CachedLightingPreExposure=8
r.SupportExpFogMatchesVolumetricFog=1
r.VolumetricCloud.Support=1
; only if Record uses hardware ray tracing (more shader permutations, VRAM, BLAS builds):
;r.RayTracing=1
;r.Lumen.HardwareRayTracing=0

[/Script/WindowsTargetPlatform.WindowsTargetSettings]
DefaultGraphicsRHI=DefaultGraphicsRHI_DX12
-D3D12TargetedShaderFormats=PCD3D_SM5
+D3D12TargetedShaderFormats=PCD3D_SM6
```
SM6 is how Epic's own template is set up (Templates/TP_Blank/Config/DefaultEngine.ini). Code defaults that a hand-written project must override: `r.Shadow.Virtual.Enable=0` (R/VirtualShadowMaps/VirtualShadowMapArray.cpp:161), `r.GenerateMeshDistanceFields=0` (E/Private/DistanceFieldAtlas.cpp:55), `r.DynamicGlobalIlluminationMethod=0` (R/IndirectLightRendering.cpp:93), `...ExtendDefaultLuminanceRange=0` (E/Private/SceneView.cpp:202), `r.DefaultFeature.AutoExposure.Bias=1.0` (:197). `r.ReflectionMethod` default is 2 (:104).

**The two lines most likely to be missed:**
- `ExtendDefaultLuminanceRange=1`: without it Min/MaxBrightness are plain luminance capped at 8 and lux-scale lighting is blown out (E/Private/Scene.cpp:398ff).
- `CachedLightingPreExposure=8` (default 4): Lumen's cache and the real time sky capture are stored in half float around this EV. Safe range = [value-12, value+8] (R/PostProcess/PostProcessEyeAdaptation.cpp:244-283). Default 4 gives [-8, 12], so a sunny EV 15 scene **clips**. 8 gives [-4, 16], which covers noon to full moon. The engine prints "Cached lighting in Lumen ... is going to be clipped" on screen when violated.

## 3. Light levels and exposure

Engine math (PostProcessEyeAdaptation.cpp:590-812): the adapted average is clamped to `0.18 * 2^EV`, exposure = `0.18 / average * 2^Bias`. So a grey card (18%) lit by E lux lands on middle grey when

**EV = log2(E / pi)**, with Bias = 0.

| Situation | Ground lux (target) | EV | Look note |
|---|---|---|---|
| Clear noon | 100-120k | 15.0-15.2 | set sun `Intensity` = 120000 (outside atmosphere) |
| Sun at 20-30 deg | 40-50k | 13.6-14 | |
| Overcast noon | 10-20k | 11.6-12.6 | |
| Thunderstorm | 1-3k | 8.3-9.9 | render 0.7-1 EV under |
| Under canopy, clear | 1-3k + sun flecks | 8.3-9.9 | |
| Under canopy, overcast | 300-700 | 6.6-7.8 | |
| Sun on horizon | 400-800 | 7-8 | |
| End of civil twilight | ~3 | 0 | |
| Full moon | 0.25-0.3 | -3.6 | never expose to grey: use EV -1.5...-2 |

Lux figures are standard photographic references, not engine data. `SkyAtmosphere` multiplies the light by transmittance (E/Private/Components/DirectionalLightComponent.cpp: `GetSunIlluminanceOnGroundPostTransmittance`), so `Intensity` is the value **above** the atmosphere. Leave `SkyLight.Intensity = 1` with real time capture: the captured sky is already in nits.

**Recommended metering: histogram in a window owned by the game.**
```cpp
P.bOverride_AutoExposureMethod = 1;        P.AutoExposureMethod = AEM_Histogram;
P.bOverride_AutoExposureBias = 1;          P.AutoExposureBias = W.ArtBiasEV;      // 0 .. -1
P.bOverride_AutoExposureMinBrightness = 1; P.AutoExposureMinBrightness = EVOpen - 3.5f; // canopy floor
P.bOverride_AutoExposureMaxBrightness = 1; P.AutoExposureMaxBrightness = EVOpen + 0.5f;
P.bOverride_AutoExposureLowPercent = 1;    P.AutoExposureLowPercent = 40.f;       // engine default 10
P.bOverride_AutoExposureHighPercent = 1;   P.AutoExposureHighPercent = 85.f;      // engine default 90
P.bOverride_AutoExposureSpeedUp = 1;       P.AutoExposureSpeedUp = 2.5f;
P.bOverride_AutoExposureSpeedDown = 1;     P.AutoExposureSpeedDown = 1.2f;
```
- `EVOpen` = log2(E/pi) from your own weather/sun model, not a readback. Narrower floor (EVOpen-2.5) keeps the forest looking like forest instead of a lifted grey.
- Dark forest: do not chase it with exposure alone. Use local exposure 0.8/0.85 (range 0.6-1.0 is the documented useful one, E/Classes/Engine/Scene.h:2031), and at most `LumenSkylightLeaking` 0.005-0.02 (Scene.h:1823, documented as non-physical).
- `Min == Max` disables adaptation and snaps at once (`ForceTarget`): use this for Record takes.
- `AEM_Manual`: exposure = 2^Bias / 2^EVcamera. Set `AutoExposureApplyPhysicalCameraExposure=0` and Bias = -EV. Otherwise changing `DepthOfFieldFstop` for the scope also changes brightness (CalculateManualAutoExposure, PostProcessEyeAdaptation.cpp:519).
- Local exposure is active only when a contrast scale differs from 1 or detail differs from 1 (R/PostProcess/PostProcessing.cpp:801). `Bilateral` is the default; `Fusion` is marked Experimental.
- Meter mask: `AutoExposureMeterMask` (Scene.h:1966) - a soft centre-weighted texture that drops the top third (sky) stabilises forest edges.

## 4. Sun, moon, time of day

Two movable `UDirectionalLightComponent`s: sun `AtmosphereSunLightIndex=0`, moon index 1.

Facts:
- `SetIntensity` with value 0 removes the light from the scene; >0 adds it back (E/Private/Components/LightComponent.cpp:1455). Use it as the on/off switch, no visibility juggling.
- A present index-1 light switches on `SECOND_ATMOSPHERE_LIGHT_ENABLED` shaders (R/ScenePrivate.h:2335); the header calls it an expensive feature for clouds. Keep moon intensity 0 by day. Setting the moon's `CloudScatteredLuminanceScale` to black keeps it out of cloud tracing (:2342).
- `bCastShadowsOnClouds` is ignored for index 1 (DirectionalLightComponent.h:184).
- Only **one** directional light feeds volumetric fog, translucency and water: highest `ForwardShadingPriority`, then brightest (R/LightGridInjection.cpp:1500-1520). Switch the priority with the dominant light, or moonlit fog goes black.
- Keep the sun in the scene until it is about 14 deg below the horizon: it lights the twilight sky. Turn its shadows off below -0.5 deg (`SetCastShadows(false)`), then enable the moon's. Never have both casting.

```cpp
// Local solar time t (0-24), latitude Lat, declination Dec (winter -23.4, spring/autumn 0, summer +23.4). X=north, Y=east, Z=up.
static FVector DirToSun(double T, double LatDeg, double DecDeg)
{
    const double H = FMath::DegreesToRadians((T - 12.0) * 15.0), L = FMath::DegreesToRadians(LatDeg), D = FMath::DegreesToRadians(DecDeg);
    return FVector(FMath::Sin(D)*FMath::Cos(L) - FMath::Cos(D)*FMath::Cos(H)*FMath::Sin(L),
                  -FMath::Cos(D)*FMath::Sin(H),
                   FMath::Sin(D)*FMath::Sin(L) + FMath::Cos(D)*FMath::Cos(H)*FMath::Cos(L)).GetSafeNormal();
}
// light forward points away from the sun:
Sun->SetWorldRotation((-DirToSun(T, 46.0, Dec)).Rotation());
```
(Alternative: plugin SunPosition, `USunPositionFunctionLibrary::GetSunPosition`, Plugins/Runtime/SunPosition/.../SunPosition.h:54. Not needed.)
Moon: same function with an offset hour angle (full moon = T+12, declination negated). Intensity 0.25-0.3 lux outside atmosphere, `SetUseTemperature(true)` with ~4100 K is physically right; the blue night look belongs in grading. For readable gameplay raise moon lux to 1-2 rather than raising exposure (UNVERIFIED art choice).

Do **not** warm the sun by hand: the atmosphere reddens it. Leave light colour white, temperature off. `LightSourceAngle` 0.5357 clear; under thin cloud widen it (2-5) for softer shadows.

Lightning: 2-4 pulses over ~0.4 s, each 30-80 ms with exponential decay. Per pulse: (1) emissive of the cloud material around the strike (own parameter, vector `FlashPosRadius`, scalar `FlashNits`); (2) a third short-lived directional light with **no** atmosphere flag (`bAtmosphereSunLight` defaults to true: turn it off), 5-20k lux, cast shadows on for the hero pulse only, since a new shadow direction means a full VSM redraw; (3) hold the exposure window still during the flash. `r.VolumetricCloud.EnableLocalLightsSampling` (default 0) lights clouds with local lights but is labelled experimental/expensive: Record only.

## 5. Virtual shadow maps

- **Any change of light direction invalidates the whole clipmap**: the cache key is an exact compare of `LightDirection` (VirtualShadowMapCacheManager.h:135; Update in .cpp ~:362). A continuously moving light automatically uses the uncached path. A light that moves "sometimes" gets alternating cheap and expensive frames; the engine comment there recommends `r.Shadow.Virtual.Cache.ForceInvalidateDirectional=1` for consistent cost.
  - Budget the frame **uncached**. Profile with `ForceInvalidateDirectional 1`.
  - If the game clock is slow (real time or up to ~x4), step the sun by 0.1 deg and accept a rare spike; if the clock is fast or in time-lapse, move it every frame.
- Wind: every WPO instance invalidates its pages. Set on all vegetation components: `SetWorldPositionOffsetDisableDistance(cm)` (StaticMeshComponent.h:489): grass 2500-3500, bushes 5000, trees 12000-15000. Shadows follow through `r.Shadow.Virtual.Clipmap.WPODisableDistance=1`, animated for `LodBias` (default 3) extra clip levels; use 2 in Play. For grass and small stuff `ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid` (E/Public/SceneTypes.h:222) suppresses WPO invalidation; shadow then lags, invisible at grass scale.
- Clipmap levels are 2^(n+1) cm radius: FirstLevel 6 (1.3 m) to LastLevel 22 (84 km). Range is not the problem; page count is. No need for far cascades.
- Page pool: SCAL 2048 @2, 4096 @3, 8192 @Cine. A page is 128x128x32 bit = 64 KB, so 4096 pages is about 256 MB per pool slice. When above 85% full, resolution drops by itself (`DynamicRes.MaxPagePoolLoadFactor`).
- **Distance field shadows are redundant here**: with VSM and a directional light, DF shadows skip Nanite meshes (R/DistanceFieldShadowing.cpp:654) because VSM covers the full range. Set `bUseRayTracedDistanceFieldShadows=false` on both lights if everything is Nanite. Keep mesh distance fields themselves: Lumen software tracing needs them.
- Coarse pages for fog/translucency: `FirstCoarseLevel=15`; lowering to 14 sharpens shafts near the camera at a page cost.
- Keep all foliage Nanite; a handful of non-Nanite skinned dinosaurs should be affordable (UNVERIFIED).
- 5.8 extras, experimental: `r.Shadow.Virtual.DynamicRes.TimeBudgetMs` (time budget throttle), `r.Shadow.Virtual.PrefilteredDistant` (needs `.ProjectEnable`, read-only).

Contact shadows: `ContactShadowLength` 0.02-0.03 screen space on the sun (default 0), `ContactShadowNonCastingIntensity`=0. Restores needle/grass grounding lost to page resolution. `r.ContactShadows.Standalone.Method=1` is the Bend method (default 0, stochastic). They darken foliage: if leaves go dirty, set `bCastContactShadow=false` on grass components.

## 6. Lumen with a dense Nanite forest

- HWRT warning from Epic in the cvar help: "significant scene update costs for scenes with more than 100k instances" (R/Lumen/LumenHardwareRayTracingCommon.cpp:17). By default it traces Nanite fallback meshes (`r.RayTracing.Nanite.Mode=0`), so leaves mismatch the raster geometry; masked leaves also need any-hit shading (cost UNVERIFIED). So HWRT is for Record at most.
- Detail tracing (mesh SDFs) cost grows with overlapping instances (tooltip, E/Classes/Engine/RendererSettings.h:268): a forest is the worst case. Global tracing it is. Scalability @2 already forbids it (`TraceMeshSDFs.Allow=0`), @3 allows it, therefore the project setting stays 0.
- What GI @2 loses versus @3 and is worth restoring for foliage: `TwoSidedFoliageBackfaceDiffuse` 0->1 (light through leaves), `ShortRangeAO.DownsampleFactor` 2->1, `ShortRangeAO.BentNormal` 0->1 (specular occlusion). What to leave at @2: probe `DownsampleFactor=32`, radiance cache 16/100, `IrradianceFormat=1`, `StochasticInterpolation=1`.
- `ShortRangeAO.FoliageOcclusionStrength` 0.7 is the default for foliage pixels; 0.8-0.9 gives deeper undergrowth, above that ferns go black.
- Occlusion under canopy comes from the Global SDF. Foliage meshes must generate a distance field as two sided (static mesh build setting `bGenerateDistanceFieldAsIfTwoSided`) so sparse crowns become partly transparent instead of solid; crowns that still block too much: `bAffectDistanceFieldLighting=false` on the leaf component, trunk keeps it. Grass: distance field lighting **and** dynamic indirect off.
- Expect poor surface cache coverage of leaves, so bounce colour near crowns is approximate (UNVERIFIED for our meshes; inspect with `r.Lumen.Visualize`).
- `LumenSceneViewDistance`/`LumenMaxTraceDistance` default 20000 cm (200 m). For valley views set 40000/60000; screen traces cover the rest. Distant slopes get plain sky light.
- Lightning and fast clocks lag: raise `LumenSceneLightingUpdateSpeed` and `LumenFinalGatherLightingUpdateSpeed` to 2-4 only then.
- Reflections: @2 traces at half resolution and foliage only below roughness 0.2. Water is mirror-like and needs `DownsampleFactor=1` in Record.

## 7. Atmosphere, fog, mist, shafts

**SkyAtmosphere**: defaults are Earth. Weather control uses `SetMieScatteringScale` (0.003996 clear; 0.01-0.02 haze), `SetMieAnisotropy` 0.8, `SetHeightFogContribution`, `SetAerialPespectiveViewDistanceScale` (sic, spelling as in the source): 1.5-2.5 makes the mountains recede on a map a few km wide. LUTs are recomputed only on change (`r.SkyAtmosphere.StateVersioning=1`).

**ExponentialHeightFog units**: transmittance = 2^(-FogDensity/1000 * cm) at the reference height (S/HeightFogCommon.ush:394, R/SceneCore.cpp:404).

| FogDensity | half distance | visibility (2%) |
|---|---|---|
| 0.002 | 5 km | 28 km, clear |
| 0.01 | 1 km | 5.6 km, humid |
| 0.02 (default) | 500 m | 2.8 km |
| 0.05 | 200 m | 1.1 km, fog |
| 0.1 | 100 m | 560 m, dense |

- Layer 1: air, density 0.001-0.004, `FogHeightFalloff` 0.05-0.1. Layer 2: valley layer via `SetSecondFogData({Density, Falloff, HeightOffset})`, falloff 0.5-1.5, offset relative to the actor Z = lake level (E/Public/Rendering/ExponentialHeightFogData.h).
- Colour: leave `FogInscatteringLuminance` and `DirectionalInscatteringLuminance` **black** (defaults) and let the atmosphere light the fog. Hand-picked fog colour is the main source of the milky "Unreal" look and is wrong at night.
- Volumetric: `SetVolumetricFog(true)`, `SetVolumetricFogDistance(9000-15000)` (default 6000), `SetVolumetricFogScatteringDistribution(0.6-0.75)` (default 0.2; higher = glow toward the sun, visible shafts), albedo (240,244,250), `SetVolumetricFogExtinctionScale` 1-3. Shafts need density, not intensity.
- Quality: grid 16 px x 64 at @2, 8 x 128 at @3, 4 x 128 @Cine. Play: 8/96 is a sensible middle at 67% screen percentage. `r.VolumetricFog.HistoryWeight` 0.9 -> 0.95 for calmer shafts, 0.8 if fog smears behind moving dinosaurs. `r.VolumetricFog.Filtering.Quality` 1 (bicubic) hides cells.
- Cloud shadow already enters volumetric fog when the light casts cloud shadows (R/VolumetricFog.cpp:1668). No light function needed.
- Screen space shafts (`SetEnableLightShaftBloom`): off or `BloomScale` <= 0.05; they are the arcade look.
- Fog Screen Space Scattering, `bEnableFSSS` (experimental, default off): blurs the scene in fog, a real photographic cue. No setter: set the property, then `MarkRenderStateDirty()`. Active only when `r.Fog.SeparateComposition` allows it; @2 effects force 0, @3 is -1. Try it for fog weather and Record.

**LocalFogVolume (lake mist)**: `ULocalFogVolumeComponent`, a sphere of 500 cm times component scale (GetBaseVolumeSize, LocalFogVolumeComponent.h:74). Scale should be uniform. For the lake 6-15 volumes, scale 20-60, `RadialFogExtinction` 0.1-0.3, `HeightFogExtinction` 0.5-1.5, `HeightFogFalloff` ~1000-3000, centre slightly below the water level, `FogPhaseG` 0.5. They start 10 m from the camera (`r.LocalFogVolume.GlobalStartDistance=1000`), max 32 per tile, are voxelised into volumetric fog, and do not affect translucency by default. Animate slowly by moving the components.

## 8. Volumetric clouds

Component defaults: bottom 5 km, height 10 km, material `/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst`. For mountain weather: bottom 2-2.5 km (above the peaks), height 3-5 km.

**Material contract** (S/VolumetricCloud.usf:108-156): domain `MD_Volume`, blend `BLEND_Additive` (anything else is a compile error, E/Private/Materials/MaterialShared.cpp:6398), **DefaultLit** (Unlit returns zero extinction), `bUsedWithVolumetricCloud=true`.
- Subsurface Color = **Extinction, per metre** (dt is in metres, :713). Cumulus core 0.04-0.08; stratus 0.01-0.03.
- Base Color = albedo, Emissive = luminance, Ambient Occlusion = sky occlusion.
- `UMaterialExpressionVolumetricAdvancedMaterialOutput`: phase, multi-scatter octaves, ground contribution, `ConservativeDensity` (X<=0 skips the full material; this is the main optimisation).
- **Phase sign trap**: the tooltip says forward is g<0. The code (VolumetricCloud.usf:332 with ParticipatingMediaCommon.ush:91) gives the bright lobe toward the sun for **g>0**. Use G=0.6, G2=-0.2, blend 0.4.
- `bRayMarchVolumeShadow=false` uses the cloud shadow map instead of secondary marching: much cheaper, fine from the ground, needs `bCastCloudShadows`. Play false, Record true.
- `UMaterialExpressionCloudSampleAttribute` outputs: Altitude, AltitudeInLayer, NormAltitudeInLayer, ShadowSampleDistance (cm).
- Use WorldPosition with `WPT_Default` (or CameraRelative). The "NoOffsets" variants are not filled for clouds (S/VolumetricCloudMaterialPixelCommon.ush:53).
- Drive wind by a C++ `WindOffset` parameter, not a Time node, so recordings are deterministic.

Noise assets in `/Engine/EngineSky/VolumetricClouds/`: `VT_PerlinWorley_Balanced` (volume, HDR), `T_VolumeNoiseShape128`, `T_VolumeNoiseErosion32` (volumes despite the T_ prefix), `CloudWeatherTexture`, `T_CloudPattern`, `T_CloudMask`, `VT_Lightning`. Channel layout UNVERIFIED: view them, or generate own noise.

```cpp
// Editor commandlet. Link MaterialEditor + UnrealEd.
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionWorldPosition.h"
#include "Materials/MaterialExpressionCloudLayer.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "Materials/MaterialExpressionTextureObjectParameter.h"
#include "Materials/MaterialExpressionVolumetricAdvancedMaterialOutput.h"
#include "Engine/VolumeTexture.h"

static void BuildCloudMaterial(UMaterial* M)   // M = new asset created by the commandlet
{
    using L = UMaterialEditingLibrary;
    M->MaterialDomain = MD_Volume;  M->BlendMode = BLEND_Additive;  M->bUsedWithVolumetricCloud = true;

    auto* WP   = CastChecked<UMaterialExpressionWorldPosition>(L::CreateMaterialExpression(M, UMaterialExpressionWorldPosition::StaticClass()));
    auto* Attr = L::CreateMaterialExpression(M, UMaterialExpressionCloudSampleAttribute::StaticClass());
    auto* Tex  = CastChecked<UMaterialExpressionTextureObjectParameter>(L::CreateMaterialExpression(M, UMaterialExpressionTextureObjectParameter::StaticClass()));
    Tex->ParameterName = "Noise";
    Tex->Texture = LoadObject<UTexture>(nullptr, TEXT("/Engine/EngineSky/VolumetricClouds/VT_PerlinWorley_Balanced.VT_PerlinWorley_Balanced"));
    Tex->SamplerType = SAMPLERTYPE_LinearColor;

    auto Scalar = [&](FName N, float V){ auto* P = CastChecked<UMaterialExpressionScalarParameter>(L::CreateMaterialExpression(M, UMaterialExpressionScalarParameter::StaticClass())); P->ParameterName = N; P->DefaultValue = V; return P; };
    auto* Cover = Scalar("Coverage", 0.45f);  auto* Dens = Scalar("Density", 0.05f);  auto* Type = Scalar("CloudType", 0.5f);
    auto* Wind = CastChecked<UMaterialExpressionVectorParameter>(L::CreateMaterialExpression(M, UMaterialExpressionVectorParameter::StaticClass()));
    Wind->ParameterName = "WindOffsetKm";  Wind->DefaultValue = FLinearColor(0,0,0,0);

    auto MakeCustom = [&](const TCHAR* Code, bool bFull) {
        auto* C = CastChecked<UMaterialExpressionCustom>(L::CreateMaterialExpression(M, UMaterialExpressionCustom::StaticClass()));
        C->OutputType = CMOT_Float1;  C->Code = Code;  C->Inputs.Reset();
        auto In = [&](FName N, UMaterialExpression* E, int32 Out = 0){ FCustomInput I; I.InputName = N; I.Input.Connect(Out, E); C->Inputs.Add(I); };
        In("P", WP); In("H", Attr, 2); In("Noise", Tex); In("Cov", Cover); In("Type", Type); In("Wind", Wind);
        if (bFull) In("Dens", Dens);
        return C; };

    // P arrives as float3 in cm (HLSLMaterialTranslator.cpp:14184). Sampler name = input name + "Sampler".
    const TCHAR* Shape = TEXT(
        "float3 k = P*1e-5 + Wind.xyz;\n"                                     // km
        "float w = Texture3DSampleLevel(Noise, NoiseSampler, float3(k.xy/22.0, 0.37), 0).r;\n"
        "float top = lerp(0.25, 0.95, Type);\n"                               // stratus .. cumulus
        "float prof = saturate(H/0.08) * saturate((top-H)/max(top*0.6,0.05));\n"
        "return saturate((w - (1.0-Cov)) / max(Cov,0.05)) * prof;");
    const TCHAR* Full = TEXT(
        "float3 k = P*1e-5 + Wind.xyz;\n"
        "float w = Texture3DSampleLevel(Noise, NoiseSampler, float3(k.xy/22.0, 0.37), 0).r;\n"
        "float top = lerp(0.25, 0.95, Type);\n"
        "float prof = saturate(H/0.08) * saturate((top-H)/max(top*0.6,0.05));\n"
        "float s = saturate((w - (1.0-Cov)) / max(Cov,0.05)) * prof;\n"
        "if (s <= 0.001) return 0;\n"
        "float b = Texture3DSampleLevel(Noise, NoiseSampler, k/3.1, 0).r;\n"
        "float d = Texture3DSampleLevel(Noise, NoiseSampler, k/0.71, 0).r;\n"
        "s = saturate((s - (1.0-b)*0.45) / 0.55);\n"
        "s = saturate((s - (1.0-d)*0.22*(1.0-s)) / 0.78);\n"
        "return s * Dens;");
    auto* CShape = MakeCustom(Shape, false);
    auto* CFull  = MakeCustom(Full, true);
    auto* Alb = Scalar("Albedo", 0.98f);

    L::ConnectMaterialProperty(CFull, "", MP_SubsurfaceColor);   // extinction, 1/m
    L::ConnectMaterialProperty(Alb,   "", MP_BaseColor);

    auto* Adv = CastChecked<UMaterialExpressionVolumetricAdvancedMaterialOutput>(L::CreateMaterialExpression(M, UMaterialExpressionVolumetricAdvancedMaterialOutput::StaticClass()));
    Adv->ConstPhaseG = 0.6f; Adv->ConstPhaseG2 = -0.2f; Adv->ConstPhaseBlend = 0.4f;
    Adv->MultiScatteringApproximationOctaveCount = 1;
    Adv->ConstMultiScatteringContribution = 0.6f; Adv->ConstMultiScatteringOcclusion = 0.35f; Adv->ConstMultiScatteringEccentricity = 0.5f;
    Adv->bGrayScaleMaterial = true; Adv->bRayMarchVolumeShadow = false; Adv->bGroundContribution = false;
    Adv->ConservativeDensity.Connect(0, CShape);
    L::RecompileMaterial(M);
}
```
A float1 into `ConservativeDensity` is fine: Compile() force-casts it to float4 (MaterialExpressions.cpp ~:21425). UNVERIFIED: noise channel choice and thresholds (tune by eye); the recipe has not been compiled. At runtime: MID -> `Cloud->SetMaterial(MID)` once, then only `SetScalarParameterValue`. Do not call `SetMaterial` or layer setters every frame: they recreate render state.

Shortcut: parameter names found in the shipped material include `Cloud_GlobalCoverage`, `Cloud_GlobalDensity`, `Cloud_AlbedoColor`, `CloudWind`, `StormClouds`, `Storm_LightningColor`, `Layout_CloudGlobalScale` (types UNVERIFIED; dump with `GetAllScalarParameterInfo`).

**Cost knobs**: no cloud cvar is in BaseScalability, so set them yourself.
- `r.VolumetricRenderTarget.Mode`: 0 (default) quarter res trace, half res reconstruct; 1 half res trace; 2 quarter trace, full reconstruct, cannot intersect opaque meshes: **do not use with mountains in cloud**; 3 full res cinematic.
- View samples = 96 x `ViewSampleCountScale` (cap 768), shadow samples = 10 x `ShadowViewSampleCountScale` (cap 80) (VolumetricCloudComponent.h:235, VolumetricCloudRendering.cpp:1773). Play 0.6-0.8, Record 2-3.
- `TracingMaxDistance` 50 km -> 35 Play; `TracingMaxDistanceMode`=DistanceFromCloudLayerEntryPoint is the default.

**Cloud shadows on terrain**: `bCastCloudShadows=true` on the sun (default off), `CloudShadowExtent` 150 km -> **10-15 km**, or the 512 base map is about 600 m per texel. `CloudShadowMapResolutionScale` 2, `r.VolumetricCloud.ShadowMap.SnapLength` 20 km -> 1-2 with `SnapToPixelGrid=1`. These properties have no setters: write them before registration or call `MarkRenderStateDirty()`. Lumen's surface cache also reads them (`r.LumenScene.DirectLighting.CloudTransmittance=1`).
`SkyLight.bCloudAmbientOcclusion=true`, extent 15, for darker ground under storm cells.

**Overcast energy**: cloud shadow removes the sun, but the octave approximation returns too little light below thick cloud. Expect to compensate with `SkyLight->SetIntensity(1.0-1.8)` per weather preset until measured ground light matches section 3.

## 9. Sky light capture

`SetMobility(Movable)` **before** registering (constructor default is Stationary), `bRealTimeCapture=true`, `CubemapResolution=128` (default). Time slicing on: 12 states, with sky and cloud each spread over faces (`TimeSlice.SkyCloudCubeFacePerFrame=2` gives 3 frames each), so a full refresh takes about 16 frames (ReflectionEnvironmentRealTimeCapture.cpp:1302-1364). Clouds are captured at half res. Good at 60 fps; for time-lapse Record set `TimeSlice=0`, otherwise faces come from different sun positions.
Lower hemisphere: `bLowerHemisphereIsBlack=true` + `SetLowerHemisphereColor` near ground bounce; white-ish in snow season.
Snow, rain ISM and the sky dome: set `bVisibleInRealTimeSkyCaptures` deliberately (dome yes, rain no).

## 10. Night sky

A mesh with a `bIsSky` material replaces the sky pixels of SkyAtmosphere (SkyAtmosphereRendering.cpp:2214), so the dome material must output everything:
`Emissive = SkyAtmosphereViewLuminance + SkyAtmosphereLightDiskLuminance(0) + (Stars + MilkyWay + MoonTexture) * Transmittance * NightFade`.
Material: Surface, Unlit, Opaque, Two Sided, `bIsSky=true`; mesh `/Engine/EngineSky/SM_SkySphere` scaled beyond the map, `CastShadow=false`, no distance field, no ray tracing, follows the camera.
- Light disk is not drawn in captures by design (MaterialTemplate.ush:2348), and `DiskAngularDiameterOverride` resizes the visible disk independently of the shadow softness.
- Stars: procedural in a Custom node (cube-face cells, one star per cell, magnitude by power law), rotated by sidereal angle. Peak nits must be tiny: sky at night EV is ~0.001-0.01; stars 0.02-0.5 look right (UNVERIFIED).
- `/CelestialVault/Textures/T_MilkyWay` (equirect), `T_Moon_EquirectangularHalf` and `_N`, star catalogue `DT_HYGCatalog_10K` (row `FCelestialStarInputData`: RA hours, DEC deg, Magnitude, ColorIndex). Good real data; enabling the plugin drags in experimental DaySequence. Alternative: own Milky Way and moon textures.
- Below cloud: clouds composite over the dome by themselves.

## 11. Post process, away from the "Unreal look"

Causes: high contrast filmic toe that crushes shadows, saturated highlights via `ExpandGamut=1`, `BlueCorrection=0.6`, bloom 0.675, vignette 0.4, coloured fog, exposure compensation +1.

Film curve evaluated from S/TonemapCommon.ush:110-222 (sRGB output 0-255 by stops around middle grey):

| Slope/Toe/Shoulder/Black/White | -5 | -4 | -3 | -2 | -1 | 0 | +1 | +2 | +3 | +4 |
|---|---|---|---|---|---|---|---|---|---|---|
| default .88/.55/.26/0/.04 | 2 | 7 | 19 | 40 | 72 | 118 | 170 | 209 | 232 | 245 |
| **A .80/.50/.30/0/.04** | 6 | 15 | 29 | 49 | 79 | 118 | 163 | 201 | 226 | 241 |
| B .76/.45/.33/0/.04 | 11 | 21 | 36 | 56 | 83 | 118 | 158 | 196 | 222 | 239 |

Start with A (day), B for fog/overcast. Middle grey does not move, so exposure values stay valid.

```cpp
FPostProcessSettings& P = Post->Settings;      // UPostProcessComponent, bUnbound = true; plain struct, safe to edit each frame
#define PP(Name, V) P.bOverride_##Name = 1; P.Name = V
PP(FilmSlope, .80f); PP(FilmToe, .50f); PP(FilmShoulder, .30f); PP(FilmBlackClip, 0.f); PP(FilmWhiteClip, .04f);
PP(BlueCorrection, .3f); PP(ExpandGamut, .2f);
PP(ColorSaturation, FVector4(.92,.92,.92,1)); PP(ColorContrast, FVector4(1,1,1,1));
PP(BloomIntensity, .25f); PP(BloomThreshold, -1.f);
PP(LensFlareIntensity, 0.f); PP(SceneFringeIntensity, 0.f); PP(VignetteIntensity, .15f); PP(FilmGrainIntensity, .08f);
PP(LocalExposureHighlightContrastScale, .8f); PP(LocalExposureShadowContrastScale, .85f);
PP(LumenSceneViewDistance, 40000.f); PP(LumenMaxTraceDistance, 60000.f);
PP(MotionBlurAmount, .35f); PP(MotionBlurMax, 3.f); PP(MotionBlurTargetFPS, 0);
#undef PP
```
- White balance: `WhiteTemp` 6500 neutral. 5800-6200 cools snow/overcast, 7000 warms autumn. Greens: pull saturation of midtones through `ColorSaturationMidtones` (G 0.85). Unreal greens plus GI go neon quickly; fix leaf albedo first.
- `TonemappingMethod` = `ETonemappingMethod::StandardACES` ignores Film* settings (Scene.h:74).
- Bloom: `BM_FFT` in Record only ("too expensive for games", Scene.h:55).
- `MotionBlurTargetFPS` default 30 exaggerates blur at 60 fps; 0 follows the actual frame rate (Scene.h:2406). `MotionBlurAmount` 0.5 is a 180 degree shutter (UNVERIFIED equivalence): 0.35 Play, 0.5 Record.

## 12. TSR

- 1440p output, `r.ScreenPercentage` 67 (1715x965) as start; 58 is the floor for needles.
- `r.TSR.History.ScreenPercentage` 100 in Play, 200 in Record (that is @2 vs @3).
- **5.8 has a foliage-specific pass**: `r.TSR.ThinGeometryDetection=1` (default 0; auto-on only with project setting `r.Nanite.Foliage`), TemporalSuperResolution.cpp:332. It relaxes history rejection on partially covered foliage: fewer sparkling twigs, slightly more ghosting. Debug: `r.TSR.Visualize 15`. If trails appear, lower `Coverage.MaxRelaxationWeight` (0.037).
- `r.TSR.ShadingRejection.Flickering=1` keeps needles calm, but the help text warns that wrong motion vectors make it ghost. Vegetation WPO must write velocity: `r.Velocity.EnableVertexDeformation=2` (default) is fine.
- Birds, rain: rain goes to `MTP_AfterDOF` or `AfterMotionBlur` translucency so TSR does not smear it. A `TemporalResponsiveness` material output exists (experimental) but needs `r.Velocity.TemporalResponsiveness.Supported=1`, read-only.
- `r.Tonemapper.Sharpen` 0.3-0.5 at 67%.

Depth of field (`r.DepthOfFieldQuality` 2 Play, 4 Record): active when `DepthOfFieldFocalDistance>0`.
- Scope: focal distance = smoothed range to target, `DepthOfFieldFstop` 4-5.6, `DepthOfFieldSensorWidth` 36. Hip: DOF off (focal distance 0). Remember the manual exposure trap above.
- Showcase: 36 mm sensor, f/2.8-4 at narrow FOV (8-15 deg = 150-280 mm), `DepthOfFieldBladeCount` 9.
- Leaves and masked edges break DOF at low `r.DOF.Gather.RingCount`; Record 5.

## 13. Rain and snow without Niagara

One `UInstancedStaticMeshComponent` following the camera. Mesh: single quad (rain) or small quad (snow). 6-10k instances rain, 8-12k snow, random transforms inside a 24x24x16 m box, one draw call, no CPU update.

Vertex logic (Custom node into World Position Offset), `C` = snapped camera position from an MPC, `Box` = size, `T` = game-driven rain clock:
```hlsl
// I = instance pivot (PerInstance position), V = fall velocity cm/s (wind + gravity), Seed = per instance random
float3 p = I + V * (T * (0.85 + 0.3*Seed));
float3 q = frac((p - C)/Box + 0.5) - 0.5;       // wrap around the camera
float3 centre = C + q*Box;
float3 axis = normalize(V), side = normalize(cross(axis, centre - C));
return centre + side*(UV.x-0.5)*Width + axis*(UV.y-0.5)*Length - WorldPos;
```
Rain: Width 0.15-0.3 cm, Length = |V| * 1/60 s * 0.5 (~7-9 cm at 900 cm/s), opacity 0.05-0.15. Snow: V 80-150 cm/s plus sine drift, size 0.4-1.2 cm, camera-facing.
- Component: `SetBoundsScale(50)` or fixed bounds, `CastShadow=false`, `bAffectDistanceFieldLighting=false`, `SetVisibleInRayTracing(false)`, `bVisibleInRealTimeSkyCaptures=false`. Material: Translucent, `bUsedWithInstancedStaticMeshes=true`.
- Lighting: Unlit with emissive = ambient nits from the MPC (ground lux * 0.3 / pi, plus a sun-facing term), cheapest and stable; or `TLM_VolumetricPerVertexNonDirectional`. A fixed emissive is the usual bug: white at night, invisible at noon.
- Fade out in the first 60 cm so drops never cross the rifle.
- Far rain: extra height fog density (0.01-0.03) and lower contrast do most of the work.

**Occlusion under trees**: trees are placed by code, so bake a top-down texture at map build: R = canopy top height, G = crown density (2048-4096, 1-2 m per texel, R16G16). In the rain material fade when `centre.z < height` by density (leave 15-25% as drip). The same texture drives snow accumulation, wetness, dry ground under spruces, and rain audio. No runtime cost. Fallback: orthographic `USceneCaptureComponent2D`, `SCS_SceneDepth`, `bCaptureEveryFrame=false`, `CaptureScene()` when the player moves 10 m. The global distance field node (`DistanceToNearestSurface`) is too coarse for crowns.

Splashes: ground material ripple normals (flipbook in a Custom node by MPC `Rain`) plus a second ISM of 500 tiny splash quads snapped to landscape height.

**MPC `MPC_Env`** (one `UMaterialParameterCollection`, used by all materials), written with `World->GetParameterCollectionInstance(MPC)->SetScalarParameterValue(...)` (MaterialParameterCollectionInstance.h:39). Changing values is cheap; adding a parameter recompiles all materials using it, so fix the list early:
`Wetness, Puddles, Rain, RainClock, SnowAmount, SnowLine(cm), Frost, SeasonPhase(0-4), LeafDrop, Wind(xyz,strength), WindClock, AmbientNits(rgb), CamPos, FlashNits`.
- Wet: roughness lerp to 0.25-0.4 (leaves 0.3), base colour x 0.55-0.75 by porosity; soil and bark darken most, wet granite moderately, leaves little. Puddles: height mask < Puddles -> roughness 0.05, flat normal, base colour x 0.4.
- Dynamics: `Wetness += dt*Rain/45s`, dries in 6-15 min by sun; never tie it directly to current rain.
- Snow: `saturate((N.z - lerp(0.8,0.35,Snow))*4) * (1-canopy*0.7) * saturate((Z-SnowLine)/3000 + Snow)`. Albedo 0.8-0.85, not 1.0; roughness 0.75. High albedo raises the average: use EV +0.7..1 over grey (Bias +0.5).

## 14. Controller skeleton

```cpp
USTRUCT(BlueprintType) struct FWeatherState { GENERATED_BODY()
  float Coverage=.35f, CloudDensity=.05f, CloudType=.6f, Mie=.004f, Fog1=.002f, Fog2=.0f, Mist=.0f, Rain=.0f, Snow=.0f, Wind=.3f, SkyBoost=1.f, LuxScale=1.f, ArtBiasEV=0.f; };

ADinoSkyController::ADinoSkyController()
{
  PrimaryActorTick.bCanEverTick = true; PrimaryActorTick.TickGroup = TG_PrePhysics;
  RootComponent = CreateDefaultSubobject<USceneComponent>("Root");
  Sun  = CreateDefaultSubobject<UDirectionalLightComponent>("Sun");   Moon  = CreateDefaultSubobject<UDirectionalLightComponent>("Moon");
  Sky  = CreateDefaultSubobject<USkyLightComponent>("SkyLight");      Atmo  = CreateDefaultSubobject<USkyAtmosphereComponent>("Atmo");
  Cloud= CreateDefaultSubobject<UVolumetricCloudComponent>("Cloud");  Fog   = CreateDefaultSubobject<UExponentialHeightFogComponent>("Fog");
  Post = CreateDefaultSubobject<UPostProcessComponent>("Post");
  for (USceneComponent* C : TArray<USceneComponent*>{Sun,Moon,Sky,Atmo,Cloud,Fog,Post}) C->SetupAttachment(RootComponent);
  Sun->SetMobility(EComponentMobility::Movable); Moon->SetMobility(EComponentMobility::Movable); Sky->SetMobility(EComponentMobility::Movable);

  Sun->Intensity = 120000.f;   Sun->bAtmosphereSunLight = true;  Sun->AtmosphereSunLightIndex = 0;
  Sun->bCastCloudShadows = true; Sun->CloudShadowExtent = 12.f;  Sun->CloudShadowMapResolutionScale = 2.f;
  Sun->bUseRayTracedDistanceFieldShadows = false; Sun->ContactShadowLength = 0.025f; Sun->ForwardShadingPriority = 1;
  Moon->Intensity = 0.f;       Moon->AtmosphereSunLightIndex = 1; Moon->bUseRayTracedDistanceFieldShadows = false;
  Moon->CloudScatteredLuminanceScale = FLinearColor::Black;
  Sky->bRealTimeCapture = true; Sky->bCloudAmbientOcclusion = true; Sky->CloudAmbientOcclusionExtent = 15.f;
  Cloud->LayerBottomAltitude = 2.3f; Cloud->LayerHeight = 4.f; Cloud->ViewSampleCountScale = .7f;
  Fog->bEnableVolumetricFog = true; Fog->VolumetricFogDistance = 12000.f; Fog->VolumetricFogScatteringDistribution = .7f;
  Post->bUnbound = true;
}

void ADinoSkyController::Apply(double T, const FWeatherState& W, float DecDeg)
{
  const FVector S = DirToSun(T, 46.0, DecDeg), Mo = DirToSun(T + 12.0, 46.0, -DecDeg);
  const double Alt = FMath::RadiansToDegrees(FMath::Asin(S.Z));
  Sun->SetWorldRotation((-S).Rotation());  Moon->SetWorldRotation((-Mo).Rotation());
  Sun->SetIntensity(Alt > -14.0 ? 120000.f : 0.f);
  Moon->SetIntensity(0.3f * FMath::SmoothStep(4.f, 10.f, float(-Alt)) * FMath::SmoothStep(0.f, .1f, float(Mo.Z)));
  const bool bDay = Alt > -0.5;
  Sun->SetCastShadows(bDay); Moon->SetCastShadows(!bDay);
  Sun->SetForwardShadingPriority(bDay ? 1 : 0); Moon->SetForwardShadingPriority(bDay ? 0 : 1);

  Atmo->SetMieScatteringScale(W.Mie);
  Fog->SetFogDensity(W.Fog1);  FExponentialHeightFogData F2; F2.FogDensity = W.Fog2; F2.FogHeightFalloff = .9f; F2.FogHeightOffset = 0.f; Fog->SetSecondFogData(F2);
  Sky->SetIntensity(W.SkyBoost);
  CloudMID->SetScalarParameterValue("Coverage", W.Coverage); CloudMID->SetScalarParameterValue("Density", W.CloudDensity); CloudMID->SetScalarParameterValue("CloudType", W.CloudType);

  const float Lux = GroundLux(Alt) * W.LuxScale;                 // own curve through the section 3 table
  const float EVOpen = FMath::Max(FMath::Log2(FMath::Max(Lux, .01f) / PI), -1.8f);
  // ... section 3 exposure block, section 11 grading, MPC_Env
}
```
All setters compare first and skip equal values; atmosphere, cloud and fog setters otherwise recreate the render proxy (`MarkRenderStateDirty`). Acceptable for one of each per frame while weather blends; round blended values (e.g. to 1e-4) so a static state costs nothing. Weather blends: 60-180 s, fog lagging clouds, wetness integrating.

Weather presets to start from (UNVERIFIED, tune against Style/ references):

| | Coverage | Density | Type | Mie | Fog1 | Fog2 | Rain/Snow | SkyBoost | LuxScale | Bias |
|---|---|---|---|---|---|---|---|---|---|---|
| Clear | .30 | .06 | .8 | .004 | .0015 | .00-.02 (dawn) | 0 | 1 | 1 | 0 |
| Broken | .50 | .06 | .7 | .005 | .002 | 0 | 0 | 1.1 | .6 | 0 |
| Overcast | .85 | .03 | .25 | .008 | .004 | .01 | 0 | 1.4 | .14 | -.2 |
| Fog | .80 | .02 | .2 | .01 | .03 | .08 | 0 | 1.3 | .12 | +.2 |
| Rain | .90 | .05 | .4 | .01 | .010 | .02 | 1 | 1.5 | .08 | -.4 |
| Storm | .97 | .08 | .9 | .012 | .012 | .03 | 1 | 1.5 | .03 | -.8 |
| Snowfall | .90 | .03 | .3 | .01 | .015 | .03 | 1 | 1.4 | .12 | +.4 |

## 15. Cvar table

Base: Play = `sg.*` 2 with Texture 3, Effects 3; Record = `sg.*` Cine (4). Then:

| cvar | engine default / SCAL | Play | Record |
|---|---|---|---|
| r.ScreenPercentage | auto | 67 | 100 |
| r.TSR.History.ScreenPercentage | 100 @2, 200 @3 | 100 | 200 |
| r.TSR.ThinGeometryDetection | 0 | 1 | 1 |
| r.Lumen.TraceMeshSDFs | 0 | 0 | 0 (1 if stable) |
| r.Lumen.ScreenProbeGather.DownsampleFactor | 32 @2, 16 @3, 8 Cine | 32 | 8 |
| r.Lumen.ScreenProbeGather.TwoSidedFoliageBackfaceDiffuse | 0 @2, 1 @3 | 1 | 1 |
| r.Lumen.ScreenProbeGather.ShortRangeAO.DownsampleFactor | 2 @2, 1 @3 | 1 | 1 |
| r.Lumen.ScreenProbeGather.ShortRangeAO.BentNormal | 0 @2, 1 @3 | 1 | 1 |
| r.Lumen.Reflections.DownsampleFactor | 2 @2, 1 @3 | 2 | 1 |
| r.Shadow.Virtual.MaxPhysicalPages | 2048 @2, 4096 @3, 8192 Cine | 4096 | 8192 |
| r.Shadow.Virtual.ResolutionLodBiasDirectional | 0 @2, -1.5 @3 | -0.5 | -1.5 |
| r.Shadow.Virtual.ResolutionLodBiasDirectionalMoving | 0 @2, -1.5 @3 | 0.5 | -1.5 |
| r.Shadow.Virtual.SMRT.RayCountDirectional | 8 @2/@3, 16 Cine | 6 | 16 |
| r.Shadow.Virtual.SMRT.SamplesPerRayDirectional | 4, 8 Cine | 4 | 8 |
| r.Shadow.Virtual.Clipmap.WPODisableDistance.LodBias | 3 | 2 | 4 |
| r.VolumetricFog.GridPixelSize / GridSizeZ | 16/64 @2, 8/128 @3 | 8 / 96 | 4 / 128 |
| r.VolumetricFog.HistoryWeight | 0.9 | 0.93 | 0.95 |
| r.VolumetricFog.Filtering.Quality | 0 | 1 | 2 |
| r.VolumetricRenderTarget.Mode | 0 | 0 | 3 (1 if VRAM/time) |
| r.VolumetricCloud.ViewRaySampleMaxCount | 768 | 96 | 768 |
| r.VolumetricCloud.ShadowMap.SnapLength | 20 | 1 | 1 |
| r.SkyLight.RealTimeReflectionCapture.TimeSlice | 1 | 1 | 0 |
| r.SkyAtmosphere.FastSkyLUT | 1, 0 Cine | 1 | 0 |
| r.SkyAtmosphere.AerialPerspectiveLUT.FastApplyOnOpaque | 1, 0 Cine | 1 | 0 |
| r.DepthOfFieldQuality | 2, 4 Cine | 2 | 4 |
| r.MotionBlurQuality | 3-4 | 3 | 4 |
| r.MegaLights.EnableForProject | 0 | 0 | 0 |

Applying: scalability groups write with `ECVF_SetByScalability` (0x02), which is **lower** than project ini (0x04) (Core/Public/HAL/IConsoleManager.h:155-187). A cvar put into `[/Script/Engine.RendererSettings]` can therefore no longer be changed by `sg.*`. Keep per-quality cvars out of DefaultEngine.ini; put overrides in the project's `DefaultScalability.ini` under the same section names, or from C++ after `Scalability::SetQualityLevels(...)` with `CVar->Set(V, ECVF_SetByCode)`. A cvar set by code then also ignores later `sg.*` changes, so apply the whole Play or Record list on every switch.

Rough budget at 1440p/67%, 16.6 ms (UNVERIFIED target split, measure with `stat gpu`): Nanite+base 4.5, VSM 3.0, Lumen 3.5, clouds 1.0, fog 0.8, water/translucency 1.0, TSR 1.2, post 0.8. If over: probe downsample stays, then screen percentage 60, VSM bias +0.5, cloud sample scale 0.5, `FinalGatherMethod=0` last.

Record: fixed step through `FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(1.0/60)` (Core/Public/Misc/App.h:662). Clouds, rain, wind, Lumen and TSR all accumulate per frame, so warm up 60-120 frames after each cut, and drive every clock from game time.

## 16. Traps, short list

1. `CachedLightingPreExposure` 4 with real lux: GI and sky clip at EV > 12.
2. `ExtendDefaultLuminanceRange` 0: Min/Max mean something else.
3. Default exposure bias is +1 EV.
4. SkyLight is Stationary by default.
5. `bAtmosphereSunLight` is true on **every** new directional light; the brightest with the same index wins (R/RendererScene.cpp:4708). Turn it off on flash/fill lights.
6. Cloud shadow extent 150 km gives mush.
7. Cloud material Unlit or not Additive: invisible or error.
8. Phase g sign: tooltip is inverted.
9. Fog/translucency follow one directional light only.
10. Every sun direction change is a full VSM redraw.
11. Grey fog from custom inscattering colour; black at night if the moon lacks priority.
12. `VolumetricRenderTarget.Mode=2` cannot intersect mountains.
13. A `bIsSky` dome that omits `SkyAtmosphereViewLuminance` gives a black sky.
14. A cvar in DefaultEngine.ini overrides scalability silently.
