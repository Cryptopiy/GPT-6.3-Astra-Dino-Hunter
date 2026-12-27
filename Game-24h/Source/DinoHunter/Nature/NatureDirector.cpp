#include "Nature/NatureDirector.h"
#include "Nature/NatureSubsystem.h"
#include "Nature/NatureTour.h"
#include "DinoHunterModule.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "HAL/IConsoleManager.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "MaterialShared.h"
#include "RenderingThread.h"
#include "Engine/World.h"
#include "Rendering/SkyAtmosphereCommonData.h"

static TAutoConsoleVariable<int32> CVarFlashShadows(TEXT("dino.LightningShadows"), 1, TEXT("1: lightning casts shadows (dramatic, costs a few ms for some frames)"));
static TAutoConsoleVariable<float> CVarFxDensity(TEXT("dino.FxDensity"), 1.f, TEXT("Amount of rain, snow, leaves drawn, 0..1"));
static TAutoConsoleVariable<float> CVarEV(TEXT("dino.EV"), 0.f, TEXT("Extra exposure in EV, + = brighter"));

namespace
{
	constexpr float SunLux = 118000.f;     // above the atmosphere
	constexpr float MoonLux = 5.2f;        // real full moon 0.3; raised so that night and camp fire fit in one exposure
	float Smooth(float A, float B, float X) { return FMath::SmoothStep(A, B, X); }
	float Curve(float X, std::initializer_list<FVector2f> P)
	{
		const FVector2f* K = P.begin(); const int32 N = (int32)P.size();
		if (X <= K[0].X) return K[0].Y;
		for (int32 i = 1; i < N; ++i) if (X < K[i].X) return FMath::Lerp(K[i - 1].Y, K[i].Y, (X - K[i - 1].X) / (K[i].X - K[i - 1].X));
		return K[N - 1].Y;
	}
	FVector WrapTo(FVector V, double M) { return FVector(FMath::Fmod(V.X, M), FMath::Fmod(V.Y, M), FMath::Fmod(V.Z, M)); }
	#define NT(Name, Default) NatTune(TEXT(Name), Default)
	constexpr double FxWrap = 1200000.0; // common multiple of all particle boxes, cm
	FLinearColor V4(const FVector& V, float W = 0) { return FLinearColor(V.X, V.Y, V.Z, W); }
}

UStaticMeshComponent* ANatureDirector::MakeFx(const TCHAR* Name)
{
	UStaticMeshComponent* C = CreateDefaultSubobject<UStaticMeshComponent>(Name);
	C->SetupAttachment(RootComponent); C->SetMobility(EComponentMobility::Movable);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision); C->SetGenerateOverlapEvents(false); C->SetCanEverAffectNavigation(false);
	C->SetCastShadow(false); C->bAffectDynamicIndirectLighting = false; C->bAffectDistanceFieldLighting = false; C->bVisibleInRayTracing = false;
	C->bReceivesDecals = false; C->bUseAsOccluder = false; C->SetVisibility(false); C->bTreatAsBackgroundForOcclusion = true;
	C->SetUsingAbsoluteLocation(true); C->SetUsingAbsoluteRotation(true); C->SetUsingAbsoluteScale(true);
	C->bVisibleInReflectionCaptures = false; C->bVisibleInRealTimeSkyCaptures = false; C->BoundsScale = 1.f;
	return C;
}

ANatureDirector::ANatureDirector()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Movable);

	auto Dir = [this](const TCHAR* N) {
		UDirectionalLightComponent* L = CreateDefaultSubobject<UDirectionalLightComponent>(N);
		L->SetupAttachment(RootComponent); L->SetMobility(EComponentMobility::Movable); L->SetUsingAbsoluteRotation(true);
		L->bUseTemperature = false; L->DynamicShadowDistanceMovableLight = 60000.f; L->ShadowBias = 0.4f; return L; };
	Sun = Dir(TEXT("Sun")); Sun->bAtmosphereSunLight = true; Sun->AtmosphereSunLightIndex = 0; Sun->Intensity = SunLux; Sun->LightSourceAngle = 0.55f;
	Sun->bPerPixelAtmosphereTransmittance = true; Sun->bCastCloudShadows = true; Sun->CloudShadowExtent = 14.f; Sun->CloudShadowMapResolutionScale = 1.f;
	Sun->CloudShadowStrength = 1.f; Sun->CloudShadowOnSurfaceStrength = 1.f; Sun->CloudShadowOnAtmosphereStrength = 1.f; Sun->ForwardShadingPriority = 1;
	Moon = Dir(TEXT("Moon")); Moon->bAtmosphereSunLight = true; Moon->AtmosphereSunLightIndex = 1; Moon->Intensity = 0; Moon->LightSourceAngle = 0.55f;
	Moon->LightColor = FColor(205, 222, 255); Moon->bCastCloudShadows = false; Moon->AtmosphereSunDiskColorScale = FLinearColor::Black;
	FlashLight = Dir(TEXT("Flash")); FlashLight->bAtmosphereSunLight = false; FlashLight->Intensity = 0; FlashLight->LightColor = FColor(214, 224, 255); FlashLight->LightSourceAngle = 1.5f; FlashLight->SetVisibility(false);

	Atmosphere = CreateDefaultSubobject<USkyAtmosphereComponent>(TEXT("Atmosphere")); Atmosphere->SetupAttachment(RootComponent);
	Atmosphere->TransformMode = ESkyAtmosphereTransformMode::PlanetTopAtAbsoluteWorldOrigin; Atmosphere->GroundAlbedo = FColor(70, 78, 62);
	Atmosphere->AerialPespectiveViewDistanceScale = .72f;

	Clouds = CreateDefaultSubobject<UVolumetricCloudComponent>(TEXT("Clouds")); Clouds->SetupAttachment(RootComponent);
	Clouds->bUsePerSampleAtmosphericLightTransmittance = true; Clouds->GroundAlbedo = FColor(60, 66, 52); Clouds->SkyLightCloudBottomOcclusion = 0.12f;
	Clouds->SetVisibility(false); // until LoadAssets has the material
	Clouds->TracingMaxDistance = 45.f; Clouds->ShadowTracingDistance = 4.f; Clouds->StopTracingTransmittanceThreshold = 0.01f;

	SkyLight = CreateDefaultSubobject<USkyLightComponent>(TEXT("SkyLight")); SkyLight->SetupAttachment(RootComponent); SkyLight->SetMobility(EComponentMobility::Movable);
	SkyLight->bRealTimeCapture = true; SkyLight->bLowerHemisphereIsBlack = false; SkyLight->bCloudAmbientOcclusion = false; SkyLight->SourceType = SLS_CapturedScene;

	Fog = CreateDefaultSubobject<UExponentialHeightFogComponent>(TEXT("Fog")); Fog->SetupAttachment(RootComponent);
	Fog->bEnableVolumetricFog = true; Fog->VolumetricFogDistance = 14000.f; Fog->VolumetricFogScatteringDistribution = 0.55f; Fog->VolumetricFogAlbedo = FColor(248, 250, 252);
	Fog->FogInscatteringLuminance = FLinearColor::Black; Fog->DirectionalInscatteringLuminance = FLinearColor::Black; Fog->DirectionalInscatteringExponent = 6.f;
	Fog->FogMaxOpacity = 1.f;

	Post = CreateDefaultSubobject<UPostProcessComponent>(TEXT("Post")); Post->SetupAttachment(RootComponent); Post->bUnbound = true; Post->Priority = -10.f;

	SkyDome = MakeFx(TEXT("SkyDome")); SkyDome->bVisibleInReflectionCaptures = true; SkyDome->bVisibleInRealTimeSkyCaptures = true; SkyDome->SetVisibility(true);
	Mist = MakeFx(TEXT("Mist")); RainNear = MakeFx(TEXT("RainNear")); RainFar = MakeFx(TEXT("RainFar")); Splashes = MakeFx(TEXT("Splashes"));
	SnowNear = MakeFx(TEXT("SnowNear")); SnowFar = MakeFx(TEXT("SnowFar")); Motes = MakeFx(TEXT("Motes")); Leaves = MakeFx(TEXT("Leaves"));
	Mist->TranslucencySortPriority = -10;

	Bolt = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Bolt")); Bolt->SetupAttachment(RootComponent); Bolt->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Bolt->SetUsingAbsoluteLocation(true); Bolt->SetUsingAbsoluteRotation(true); Bolt->SetUsingAbsoluteScale(true);
	Bolt->SetCastShadow(false); Bolt->bAffectDynamicIndirectLighting = false; Bolt->bAffectDistanceFieldLighting = false; Bolt->bVisibleInRayTracing = false; Bolt->SetVisibility(false); Bolt->SetCanEverAffectNavigation(false);
}

void ANatureDirector::PostRegisterAllComponents()
{
	Super::PostRegisterAllComponents();
	if (UWorld* W = GetWorld())
		if (!W->IsGameWorld() && !HasAnyFlags(RF_ClassDefaultObject))
			if (UNatureSubsystem* N = W->GetSubsystem<UNatureSubsystem>())
			{
				const bool bNew = N->GetDirector() != this;
				N->SetDirector(this);
				if (bNew) Preview(Hour, Weather, Season);
			}
}

void ANatureDirector::BeginPlay()
{
	Super::BeginPlay();
	LoadAssets();
	if (UNatureSubsystem* N = UNatureSubsystem::Get(this)) { N->SetDirector(this); if (!N->GetNatureMap()) N->LoadNatureMap(NatureMap); }
}

void ANatureDirector::EndPlay(const EEndPlayReason::Type Reason)
{
	if (UNatureSubsystem* N = UNatureSubsystem::Get(this)) if (N->GetDirector() == this) N->SetDirector(nullptr);
	Super::EndPlay(Reason);
}

void ANatureDirector::Preview(float H, EDinoWeather W, float S)
{
	Hour = H; Weather = W; Season = S;
	LoadAssets();
	if (UNatureSubsystem* N = UNatureSubsystem::Get(this))
	{
		N->SetDirector(this);
		N->LoadNatureMap(NatureMap);
		N->SetTimeScale(0); N->SetSeason(S); N->SetHour(H); N->SetWeather(W, 0);
	}
}

UMaterialInstanceDynamic* ANatureDirector::Mid(UPrimitiveComponent* C) { TObjectPtr<UMaterialInstanceDynamic>* M = Mids.Find(C); return M ? M->Get() : nullptr; }

void ANatureDirector::LoadAssets()
{
	auto Load = [](const TCHAR* N) { const FString P = FString::Printf(TEXT("/Game/Nature/%s"), N); return FPackageName::DoesPackageExist(P) ? LoadObject<UObject>(nullptr, *(P + TEXT(".") + N)) : nullptr; };
	auto Setup = [&](UStaticMeshComponent* C, const TCHAR* Mesh, const TCHAR* Mat) {
		UStaticMesh* M = Mesh[0] == '/' ? LoadObject<UStaticMesh>(nullptr, Mesh) : Cast<UStaticMesh>(Load(Mesh)); UMaterialInterface* X = Cast<UMaterialInterface>(Load(Mat));
		if (!M || !X) { UE_LOG(LogDino, Warning, TEXT("Nature: missing /Game/Nature/%s or %s"), Mesh, Mat); C->SetStaticMesh(nullptr); return; }
		C->SetStaticMesh(M); UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(X, this); C->SetMaterial(0, D); Mids.Add(C, D); };
	Setup(SkyDome, TEXT("/Engine/EngineSky/SM_SkySphere.SM_SkySphere"), TEXT("M_NatSky"));
	Setup(Mist, TEXT("/Engine/BasicShapes/Cube.Cube"), TEXT("M_NatMist"));
	Setup(RainNear, TEXT("SM_FxQuads"), TEXT("M_NatRain")); Setup(RainFar, TEXT("SM_FxQuads"), TEXT("M_NatRain")); Setup(Splashes, TEXT("SM_FxQuadsSmall"), TEXT("M_NatSplash"));
	Setup(SnowNear, TEXT("SM_FxQuads"), TEXT("M_NatSnow")); Setup(SnowFar, TEXT("SM_FxQuads"), TEXT("M_NatSnow"));
	Setup(Motes, TEXT("SM_FxQuadsSmall"), TEXT("M_NatMotes")); Setup(Leaves, TEXT("SM_FxQuadsSmall"), TEXT("M_NatLeaf"));
	Bolt->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")));
	if (UMaterialInterface* X = Cast<UMaterialInterface>(Load(TEXT("M_NatBolt")))) { UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(X, this); Bolt->SetMaterial(0, D); Mids.Add(Bolt, D); }
	if (UMaterialInterface* X = Cast<UMaterialInterface>(Load(TEXT("M_NatClouds"))))
	{
#if WITH_EDITOR
		// the engine asserts when a cloud material falls back to the default surface material, so never show it before its shaders are there
		if (FMaterialResource* Res = X->GetMaterial()->GetMaterialResource(GetFeatureLevelShaderPlatform(GetWorld() ? GetWorld()->GetFeatureLevel() : GMaxRHIFeatureLevel)))
			if (!Res->IsGameThreadShaderMapComplete()) { Res->SubmitCompileJobs_GameThread(EShaderCompileJobPriority::High); Res->FinishCompilation(); }
		FlushRenderingCommands();
#endif
		CloudMid = UMaterialInstanceDynamic::Create(X, this); Clouds->SetMaterial(CloudMid); Clouds->SetVisibility(true);
	}
	bAssets = true;
}

void ANatureDirector::Apply(UNatureSubsystem& N)
{
	if (!bAssets) LoadAssets();
	const FNatureLook& L = N.GetLook(); const FNatureSurface& G = N.GetSurface();
	const FVector S = N.GetSunDir(), M = N.GetMoonDir(); const float El = N.GetSunElevation(), MoonEl = FMath::RadiansToDegrees(FMath::Asin(M.Z));
	FVector Fwd; const FVector Cam = N.CameraLocation(&Fwd);
	const double Fx = N.GetFxTime(); const float Dt = LastFx >= 0 && Fx >= LastFx ? (float)FMath::Min(Fx - LastFx, 0.25) : 0.f; LastFx = Fx;
	const float Closed = Smooth(0.5f, 0.95f, L.Cover), Flash = N.GetFlash();
	const float AfterDusk = 1.f - Smooth(-9.f, -2.8f, El);
	const FVector2D Air = N.GetAirTravel();

	// how much of the sky the crowns above the camera hide: a photographer exposes and balances for the shade he stands in
	const FVector Ahead = Fwd.GetSafeNormal2D();
	const float CanNow = 0.4f * N.GetCanopy(Cam) + 0.35f * N.GetCanopy(Cam + Ahead * 2500.) + 0.25f * N.GetCanopy(Cam + Ahead * 6000.);
	if (Dt <= 0 || FVector::DistSquared(Cam, LastCam) > FMath::Square(1500.0)) Shade = CanNow; else Shade = FMath::Lerp(CanNow, Shade, FMath::Exp(-Dt / 1.6f));
	LastCam = Cam;
	const float DayK = Smooth(-4.f, 6.f, El), Eve = Smooth(-5.f, -0.5f, El) * (1.f - Smooth(4.f, 11.f, El));

	// ---- lights
	Sun->SetWorldRotation((-S).Rotation());
	Sun->SetIntensity(El > -16.f ? SunLux : 0.f);
	if (const float Bounce = Smooth(-1.6f, 0.4f, El); !FMath::IsNearlyEqual(Sun->IndirectLightingIntensity, Bounce, 0.01f)) Sun->SetIndirectLightingIntensity(Bounce); // the bounce does not know that the planet is in the way
	// closed clouds and dense fog leave only soft light: no sharp sun flecks through the thin seams of a rain sky (the clouds and the air still get the full sun)
	const float Soft = FMath::Max(Smooth(0.62f, 0.90f, L.Cover), 0.92f * Smooth(0.012f, 0.07f, L.Fog)), Hard = FMath::RoundToFloat((1.f - Soft) * 50.f) / 50.f;
	if (Sun->DiffuseScale != Hard) { Sun->SetDiffuseScale(Hard); Sun->SetSpecularScale(Hard); }
	const bool bSunShadow = El > -2.6f; if (Sun->CastShadows != bSunShadow) Sun->SetCastShadows(bSunShadow);
	Sun->SetVolumetricScatteringIntensity(NT("SunScatter", 1.f));
	const float MoonK = (1.f - Smooth(-9.f, -3.5f, El)) * Smooth(-3.f, 6.f, MoonEl);
	Moon->SetWorldRotation((-M).Rotation());
	// The moon must keep lighting the sky and the clouds, the sky light is captured from them: with intensity 0 a storm night is pitch black. Only its direct light on the ground goes.
	Moon->SetIntensity(MoonLux * MoonK * (1.f - 0.6f * Closed));
	if (const float MoonHard = FMath::RoundToFloat((1.f - Soft) * 50.f) / 50.f; Moon->DiffuseScale != MoonHard) { Moon->SetDiffuseScale(MoonHard); Moon->SetSpecularScale(MoonHard); }
	const FLinearColor MoonInClouds = MoonK > 0 ? FLinearColor::White : FLinearColor::Black; // black: the clouds are traced with one light only
	if (Moon->CloudScatteredLuminanceScale != MoonInClouds) { Moon->CloudScatteredLuminanceScale = MoonInClouds; Moon->MarkRenderStateDirty(); }
	const bool bMoonShadow = MoonK > 0.f; if (Moon->CastShadows != bMoonShadow) Moon->SetCastShadows(bMoonShadow);

	const FNatureStrike& K = N.GetStrike();
	const bool bFlash = Flash > 0.f && K.Distance > 0;
	if (FlashLight->IsVisible() != bFlash) FlashLight->SetVisibility(bFlash);
	const float Near = FMath::Clamp(2200.f / FMath::Max(500.f, K.Distance), 0.35f, 2.2f);
	if (bFlash)
	{
		FVector To = (FMath::Lerp(K.Ground, K.Cloud, 0.75f) - Cam).GetSafeNormal(); To.Z = FMath::Max(To.Z, 0.30f);
		FlashLight->SetWorldRotation((-To.GetSafeNormal()).Rotation());
		const float Day = FMath::Lerp(60.f, 5200.f, Smooth(-8.f, 12.f, El)); // seen next to what the eye is used to at this hour
		FlashLight->SetIntensity(Day * Flash * Near);
		const bool bSh = CVarFlashShadows.GetValueOnGameThread() != 0; if (FlashLight->CastShadows != bSh) FlashLight->SetCastShadows(bSh);
		FlashLight->SetVolumetricScatteringIntensity(1.5f);
	}
	const int32 PF = bFlash ? 3 : 0, PM = El < -3.f ? 2 : 0;
	if (FlashLight->ForwardShadingPriority != PF) FlashLight->SetForwardShadingPriority(PF);
	if (Moon->ForwardShadingPriority != PM) Moon->SetForwardShadingPriority(PM);

	// ---- exposure: what a calm photographer would set for this light, then slow and small local adaptation
	const float SkyLog = Curve(El, { {-14.f, -1.6f}, {-9.f, -0.4f}, {-6.f, 0.75f}, {-4.f, 1.55f}, {-2.f, 2.2f}, {0.f, 2.75f}, {3.f, 3.35f}, {8.f, 3.95f}, {15.f, 4.35f}, {25.f, 4.65f}, {45.f, 4.92f} });
	float Lux = FMath::Pow(10.f, SkyLog) * FMath::Lerp(1.f, FMath::Lerp(0.30f, 0.09f, L.CloudDark), Closed);
	Lux += MoonLux * MoonK * FMath::Max(0.1f, (float)M.Z) * (1.f - 0.8f * Closed) + 0.12f;
	const float EV = FMath::Log2(Lux / 2.5f);
	const float Mood = Curve(EV, { {-3.f, -2.1f}, {0.f, -1.75f}, {4.f, -0.9f}, {8.f, -0.35f}, {11.f, 0.f}, {15.f, 0.25f} }); // night stays darker than day in the picture
	// after a jump of the hour or the weather the bounce light of the old state must not linger: Lumen updates faster for some seconds
	if (LastEV > -100.f && FMath::Abs(EV - LastEV) > 0.35f) Hurry = 3.f; else Hurry = FMath::Max(0.f, Hurry - Dt);
	LastEV = EV; const bool bHurry = Hurry > 0.f || N.IsTimelapse(); const float LumenSpeed = bHurry ? 4.f : 1.f;
	if (bHurry != bHurried)
	{
		// the surface cache (foreground) and the radiance cache (air) keep the light of the day for many seconds otherwise: white trunks under a night sky
		bHurried = bHurry;
		for (const TCHAR* C : { TEXT("r.LumenScene.Lighting.ForceLightingUpdate"), TEXT("r.Lumen.RadianceCache.ForceFullUpdate") })
			if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(C)) V->Set(bHurry ? 1 : 0, ECVF_SetByCode);
	}
	TargetEV = EV;
	FPostProcessSettings& P = Post->Settings;
#define SET(X, V) P.bOverride_##X = true; P.X = V
	SET(AutoExposureMethod, AEM_Histogram);
	SET(AutoExposureMinBrightness, EV - NT("ExpDown", 2.3f) - NT("ExpDownShade", 3.8f) * Shade * DayK - .75f * AfterDusk); SET(AutoExposureMaxBrightness, EV + (bHurry ? 9.f : NT("ExpUp", 0.8f))); // while the hour runs, Lumen still holds the light of the day: the eye follows the picture, not the clock
	SET(AutoExposureLowPercent, NT("ExpLow", 12.f)); SET(AutoExposureHighPercent, NT("ExpHigh", 88.f));
	SET(AutoExposureSpeedUp, bHurry ? 20.f : 1.1f); SET(AutoExposureSpeedDown, bHurry ? 20.f : 0.7f); // after a jump of the hour the eye does not start from the old light
	SET(AutoExposureBias, NT("Bias", 0.f) + NT("BiasEve", -0.40f) * Eve * (1.f - Smooth(0.012f, 0.07f, L.Fog)) + (NT("BiasNight", -0.35f) + 0.30f * Closed) * AfterDusk + NT("BiasShade", 0.f) * Shade * DayK + Mood + L.ExposureBias + AfterDusk * (0.59f + 0.44f * Closed) - 0.58f * Smooth(0.f, 14.f, El) + 0.4f * G.SnowCover * Smooth(3.f, 15.f, El) + CVarEV.GetValueOnGameThread());
	SET(LocalExposureHighlightContrastScale, NT("LocalHi", 0.68f)); SET(LocalExposureShadowContrastScale, NT("LocalLo", 0.59f) - 0.16f * AfterDusk); SET(LocalExposureDetailStrength, NT("LocalDetail", 1.07f));
	SET(LocalExposureBlurredLuminanceBlend, NT("LocalBlur", 0.6f)); SET(LocalExposureHighlightThreshold, NT("LocalHiT", 0.f)); SET(LocalExposureShadowThreshold, NT("LocalLoT", 0.f));
	SET(BloomMethod, BM_SOG); SET(BloomIntensity, NT("Bloom", 0.31f)); SET(BloomThreshold, -1.f);
	SET(VignetteIntensity, 0.22f); SET(SceneFringeIntensity, 0.f); SET(LensFlareIntensity, 0.f); SET(MotionBlurAmount, 0.f); SET(FilmGrainIntensity, 0.f);
	// grade: soft toe, long shoulder, colours close to neutral
	SET(FilmSlope, NT("Slope", 0.84f)); SET(FilmToe, NT("Toe", 0.50f)); SET(FilmShoulder, NT("Shoulder", 0.28f)); SET(FilmBlackClip, 0.f); SET(FilmWhiteClip, 0.04f);
	SET(ToneCurveAmount, 1.f); SET(ExpandGamut, NT("Gamut", 0.4f)); SET(BlueCorrection, NT("BlueCorr", 0.6f));
	const float Night = 1.f - Smooth(-9.f, -3.f, El);
	const float Sat = (NT("Sat", 1.f) + NT("SatShade", 0.06f) * Shade * DayK + NT("SatEve", 0.10f) * Eve) * L.Saturation * FMath::Lerp(NT("SatDay", 0.98f), NT("SatNight", 0.68f), Night);
	SET(ColorSaturation, FVector4(1, 1, 1, Sat)); SET(ColorContrast, FVector4(1, 1, 1, NT("Contrast", 1.f) * L.Contrast + 0.04f * Eve - 0.095f * Night));
	const float Dusk = Smooth(-12.f, -4.f, El) * (1.f - Smooth(-3.f, 1.5f, El));
	SET(ColorGain, FVector4((1.f - 0.11f * Night) * (1.f + Dusk * NT("DuskR", -0.05f) + Night * NT("NightR", 0.f)), 1.f + Dusk * NT("DuskG", 0.03f) + Night * (NT("NightG", 0.f) - 0.08f * Closed), (1.f + .14f * Night) * (1.f + Dusk * NT("DuskB", 0.03f) + Night * (NT("NightB", 0.f) + 0.24f * Closed)), 1.f));
	SET(ColorOffset, FVector4(.00092f * Night, .00148f * Night, .00254f * Night, 0.f));
	const float Low = Smooth(-3.f, 1.f, El) * (1.f - Smooth(7.f, 16.f, El)) * (N.GetHour() > 12.f ? 1.f : 0.45f) * (1.f - Closed); // the camera keeps the gold of the evening
	SET(WhiteTemp, N.StageValue(TEXT("Warm"), 0.f) + NT("Temp", 6500.f) + NT("TempEve", 1500.f) * Low + 700.f * Night * Closed + 600.f * Smooth(0.012f, 0.07f, L.Fog) * DayK + NT("TempShade", 1300.f) * Shade * (1.f - 0.7f * Closed) * Smooth(4.f, 18.f, El)); SET(WhiteTint, N.StageValue(TEXT("Tint"), 0.f) + NT("Tint", 0.f) + NT("TintShade", 0.f) * Shade * DayK);
	SET(LumenSkylightLeaking, NT("Leak", 0.12f) + NT("LeakShade", 0.18f) * Shade); SET(LumenSkylightLeakingTint, FLinearColor(FMath::Lerp(NT("LeakR", 1.0f), 1.f, Night), FMath::Lerp(NT("LeakG", 1.04f), 1.f, Night), FMath::Lerp(NT("LeakB", 0.76f), 1.f, Night))); SET(LumenFullSkylightLeakingDistance, NT("LeakDist", 400.f));
	SET(LumenSceneLightingUpdateSpeed, LumenSpeed); SET(LumenFinalGatherLightingUpdateSpeed, LumenSpeed);
	SET(LumenDiffuseColorBoost, NT("Bounce", 1.f)); SET(LumenSceneViewDistance, N.StageValue(TEXT("LumenView"), NT("LumenView", 20000.f))); SET(LumenMaxTraceDistance, N.StageValue(TEXT("LumenTrace"), NT("LumenTrace", 20000.f)));
#undef SET

	// ---- sky, air
	Atmosphere->SetMieScatteringScale(0.0038f * L.Aerosol);
	// ozone as the red and green primaries see it (the band is centred at 600 nm). With the engine's narrow line values the sky below -2 degrees turns magenta.
	Atmosphere->SetOtherAbsorption(FLinearColor(NT("OzoneR", 1.05f), NT("OzoneG", 0.80f), NT("OzoneB", 0.05f)));
	Atmosphere->SetMieAnisotropy(NT("MieG", 0.80f));
	// The canopy sees the whole sky, while only a few gaps see the moon.
	SkyLight->SetIntensity(NT("Sky", 1.f) * (1.03f + .29f * Smooth(0.f, 13.f, El) + Night * (1.17f + 1.56f * Closed)));
	Fog->SetVolumetricFogEmissive(FLinearColor(.00049f, .00086f, .00135f) * Night * (.46f + Closed * .54f));
	static IConsoleVariable* CapFog = IConsoleManager::Get().FindConsoleVariable(TEXT("r.SupportsSkyLightCaptureAffectsHeightFogInScattering"));
	const bool bCap = CapFog && CapFog->GetInt() > 0;
	Fog->SetFogDensity(NT("FogAdd", 0.f) + NT("FogMist", 0.f) * FMath::Min(1.f, N.GetMistAmount()) * DayK + NT("FogShade", 0.f) * Shade * DayK + L.Fog + L.Rain * (0.0025f + .012f * Night) + L.SnowFall * 0.006f); Fog->SetFogHeightFalloff(L.FogFalloff);
	FExponentialHeightFogData F2; F2.FogDensity = L.Haze; F2.FogHeightFalloff = 0.004f; F2.FogHeightOffset = 0; Fog->SetSecondFogData(F2);
	if (Fog->SkyLightCaptureAffectsHeightFogStrength != (bCap ? 0.85f : 0.f)) { Fog->SkyLightCaptureAffectsHeightFogStrength = bCap ? 0.85f : 0.f; Fog->SkyLightCaptureAffectsHeightFogRoughness = 0.62f; Fog->MarkRenderStateDirty(); }
	// air under the crowns and in the morning is full of droplets and pollen: thicker only in the near volume, where it shows the shafts of light
	Fog->SetVolumetricFogExtinctionScale(1.f + (NT("VolShade", 9.f) * Shade * DayK + NT("VolNight", 14.f) * Shade * Night + NT("VolDawn", 1.5f) * FMath::Min(1.f, N.GetMistAmount())) * (1.f - Smooth(0.005f, 0.012f, L.Fog)));
	const float Dim = FMath::Lerp(1.f, FMath::Lerp(0.55f, 0.2f, L.CloudDark), Closed);
	// dense fog and closed clouds are white: light scatters many times in them, the blue of the single scattering is gone
	const float Milk = Smooth(0.012f, 0.07f, L.Fog);
	Fog->SetSkyAtmosphereAmbientContributionColorScale(FLinearColor(Dim * FMath::Lerp(FMath::Lerp(1.f, NT("GreyR", 1.12f), Closed), NT("MilkR", 2.25f), Milk), Dim * FMath::Lerp(FMath::Lerp(1.f, NT("GreyG", 1.06f), Closed), NT("MilkG", 1.72f), Milk), Dim * FMath::Lerp(1.f, NT("MilkB", 1.38f), Milk)));
	Atmosphere->SetHeightFogContribution(1.f);

	// ---- clouds
	if (FMath::Abs(Clouds->LayerBottomAltitude - L.CloudBottom) > 0.004f) Clouds->SetLayerBottomAltitude(L.CloudBottom);
	if (FMath::Abs(Clouds->LayerHeight - L.CloudHeight) > 0.004f) Clouds->SetLayerHeight(L.CloudHeight);
	const FLinearColor Strike(K.Cloud.X * 1e-5, K.Cloud.Y * 1e-5, K.Cloud.Z * 1e-5, 0);
	if (const float Vs = NT("CloudSamples", 1.f); Clouds->ViewSampleCountScale != Vs) Clouds->SetViewSampleCountScale(Vs);
	if (CloudMid)
	{
		auto Sc = [&](const TCHAR* X, float V) { CloudMid->SetScalarParameterValue(X, V); };
		Sc(TEXT("Cover"), L.Cover); Sc(TEXT("Density"), L.CloudDensity); Sc(TEXT("Type"), L.CloudType); Sc(TEXT("Erosion"), L.CloudErosion); Sc(TEXT("Dark"), L.CloudDark);
		Sc(TEXT("HeightKm"), L.CloudHeight);
		CloudMid->SetVectorParameterValue(TEXT("Air"), FLinearColor(Air.X * 2.2 * 1e-3, Air.Y * 2.2 * 1e-3, Fx * 0.0006, 0)); // km, winds are faster up there
		CloudMid->SetVectorParameterValue(TEXT("Strike"), FLinearColor(Strike.R, Strike.G, Strike.B, Flash * FMath::Lerp(8.f, 2600.f, Smooth(-8.f, 12.f, El))));
	}

	// ---- everything drawn with our own meshes
	const FVector DomeScale(400.f); // SM_SkySphere: radius ~ 320 m -> far behind the backdrop mountains
	if (SkyDome->GetStaticMesh()) { const float R = SkyDome->GetStaticMesh()->GetBounds().SphereRadius; SkyDome->SetWorldScale3D(FVector(5000000.f / FMath::Max(1.f, R))); SkyDome->SetWorldLocation(FVector(Cam.X, Cam.Y, 0)); }
	if (UMaterialInstanceDynamic* D = Mid(SkyDome))
	{
		D->SetVectorParameterValue(TEXT("MoonDir"), V4(M, MoonK)); D->SetVectorParameterValue(TEXT("SunDir"), V4(S, El));
		D->SetScalarParameterValue(TEXT("Night"), 1.f - Smooth(-14.f, -5.f, El)); D->SetScalarParameterValue(TEXT("Cirrus"), L.Cirrus); D->SetScalarParameterValue(TEXT("Alto"), L.Alto);
		D->SetScalarParameterValue(TEXT("StarAngle"), (float)FMath::DegreesToRadians(FMath::Fmod(N.GetGameHours() * 15.04, 360.0)));
		D->SetVectorParameterValue(TEXT("Air"), FLinearColor(Air.X * 4e-3, Air.Y * 4e-3, 0, 0));
	}

	const FAtmosphereSetup Atm(*Atmosphere);
	const FLinearColor TSun = Atm.GetTransmittanceAtGroundLevel(S), TMoon = Atm.GetTransmittanceAtGroundLevel(M);
	const FLinearColor SunCol = TSun * (El > -1.5f ? SunLux * Smooth(-1.2f, 0.6f, El) : 0.f) * (1.f - Closed);
	const FLinearColor MoonCol = FLinearColor(0.62f, 0.73f, 1.f) * TMoon * Moon->Intensity;
	const FLinearColor FlashCol = FLinearColor(0.68f, 0.75f, 1.f) * FlashLight->Intensity * (bFlash ? 1.f : 0.f);
	auto Light = [&](UMaterialInstanceDynamic* D) {
		D->SetVectorParameterValue(TEXT("SunCol"), SunCol); D->SetVectorParameterValue(TEXT("SunDir"), V4(S)); D->SetVectorParameterValue(TEXT("MoonCol"), MoonCol); D->SetVectorParameterValue(TEXT("MoonDir"), V4(M));
		D->SetVectorParameterValue(TEXT("FlashCol"), FlashCol); D->SetVectorParameterValue(TEXT("FlashDir"), V4(-FlashLight->GetForwardVector()));
		if (UTexture2D* T = N.GetNatureMap()) D->SetTextureParameterValue(TEXT("NatureMap"), T);
		D->SetScalarParameterValue(TEXT("MapHalf"), N.GetNatureMap() ? N.GetMapHalfSize() * 100.f : 0.f); };

	const float MistK = N.GetMistAmount(), Slope = L.SlopeCloud;
	const bool bMist = MistK > 0.01f || Slope > 0.01f; Mist->SetVisibility(bMist && Mist->GetStaticMesh());
	if (UMaterialInstanceDynamic* D = Mid(Mist); D && bMist)
	{
		Mist->SetWorldLocation(FVector(Cam.X, Cam.Y, 30000)); Mist->SetWorldScale3D(FVector(24000, 24000, 700));
		Light(D); D->SetVectorParameterValue(TEXT("SunCol"), SunCol * (NT("MistSun", 1.f) * FMath::Lerp(0.22f, 1.f, Smooth(1.f, 13.f, El)))); // a low sun reaches the valley floor only between the trees
		D->SetScalarParameterValue(TEXT("Amount"), MistK * NT("MistK", 1.f)); D->SetScalarParameterValue(TEXT("Slope"), Slope); D->SetScalarParameterValue(TEXT("Dim"), Dim);
		D->SetVectorParameterValue(TEXT("Air"), FLinearColor(Air.X * 100.0 * 0.35, Air.Y * 100.0 * 0.35, Fx * 3.0, Fx));
	}

	// falling things: travel is integrated here, the material wraps positions into a box that follows the camera
	const FVector Wind = N.GetWindAt(Cam) * 100.f; const float Dens = CVarFxDensity.GetValueOnGameThread();
	const FVector RainV = Wind * 0.75f + FVector(0, 0, -FMath::Lerp(620.f, 880.f, L.Rain));
	const FVector SnowV = Wind * 0.85f + FVector(0, 0, -FMath::Lerp(85.f, 125.f, L.SnowFall));
	const FVector LeafV = Wind * 0.45f + FVector(0, 0, -95.f);
	RainTravel = WrapTo(RainTravel + RainV * Dt, FxWrap); SnowTravel = WrapTo(SnowTravel + SnowV * Dt, FxWrap); LeafTravel = WrapTo(LeafTravel + LeafV * Dt, FxWrap); MoteTravel = WrapTo(MoteTravel + (Wind * 0.10f + FVector(0, 0, 1.5f)) * Dt, FxWrap);
	auto Falling = [&](UStaticMeshComponent* C, float Amount, const FVector& Travel, const FVector& Vel, const FVector& Box, float Size) {
		const bool bOn = Amount > 0.004f && C->GetStaticMesh(); C->SetVisibility(bOn); if (!bOn) return;
		UMaterialInstanceDynamic* D = Mid(C); if (!D) return;
		C->SetWorldLocation(Cam); Light(D);
		if (C == RainNear || C == RainFar)
		{
			// A drop reflects the bright whole sky even under dark conifers.
			const float Glint = Lux * FMath::Lerp(.16f, .43f, Night) * (1.f + Flash * Near * 2.8f);
			D->SetVectorParameterValue(TEXT("SkyGlint"), FLinearColor(.71f,.85f,1.f) * Glint);
		}
		D->SetScalarParameterValue(TEXT("Amount"), Amount); D->SetScalarParameterValue(TEXT("Size"), Size); D->SetScalarParameterValue(TEXT("Time"), (float)FMath::Fmod(Fx, 3600.0));
		D->SetVectorParameterValue(TEXT("Travel"), V4(Travel)); D->SetVectorParameterValue(TEXT("Velocity"), V4(Vel)); D->SetVectorParameterValue(TEXT("Box"), V4(Box));
		D->SetVectorParameterValue(TEXT("Centre"), V4(Cam + FVector(Fwd.X, Fwd.Y, Fwd.Z * 0.5f) * Box.X * 0.32f)); };
	Falling(RainNear, L.Rain * Dens, RainTravel, RainV, FVector(1500, 1500, 1200), 1.f);
	Falling(RainFar, L.Rain * Dens, RainTravel, RainV, FVector(6000, 6000, 3000), 2.2f);
	Falling(Splashes, L.Rain * Dens * (1.f - 0.7f * G.SnowCover), RainTravel, RainV, FVector(1500, 1500, 600), 1.f);
	Falling(SnowNear, L.SnowFall * Dens, SnowTravel, SnowV, FVector(1500, 1500, 1200), 1.f);
	Falling(SnowFar, L.SnowFall * Dens, SnowTravel, SnowV, FVector(6000, 6000, 3000), 1.9f);
	const float Warm = Smooth(6.f, 14.f, N.GetTemperature()) * (1.f - Smooth(0.02f, 0.2f, L.Rain + L.SnowFall)) * (1.f - Smooth(5.f, 10.f, L.Wind));
	Falling(Motes, (0.25f + 0.75f * Warm) * (1.f - Smooth(0.05f, 0.3f, L.Rain + L.SnowFall)) * Dens, MoteTravel, FVector::ZeroVector, FVector(1200, 1200, 600), Warm);
	const FNaturePlants& Pl = N.GetPlants(); const float Shed = Smooth(2.05f, 2.45f, N.GetSeason()) * (1.f - Smooth(2.85f, 3.05f, N.GetSeason()));
	Falling(Leaves, Shed * FMath::Clamp(0.25f + 0.1f * L.Wind + N.GetGust(), 0.f, 1.f) * Dens, LeafTravel, LeafV, FVector(3000, 3000, 1500), 1.f);

	// ---- bolt
	const bool bBolt = bFlash && K.bToGround; if (Bolt->IsVisible() != bBolt) Bolt->SetVisibility(bBolt);
	if (bBolt) if (UMaterialInstanceDynamic* D = Mid(Bolt))
		D->SetScalarParameterValue(TEXT("Glow"), Flash * FMath::Lerp(900.f, 220000.f, Smooth(-8.f, 12.f, El)));

	Post->MarkRenderStateDirty();
}

/** A tortuous main channel by midpoint displacement and thinner branches that lean downwards. */
void ANatureDirector::BuildBolt(const FNatureStrike& S)
{
	Bolt->ClearInstances();
	if (!S.bToGround || !Bolt->GetStaticMesh()) return;
	FRandomStream R(S.Seed);
	TArray<FTransform> Out;
	const float Px = S.Distance * 100.f * 0.00062f; // about one pixel at 1440p, 80 degrees
	auto Path = [&R](FVector A, FVector B, float Rough, int32 Levels) {
		TArray<FVector> P = { A, B };
		for (int32 l = 0; l < Levels; ++l)
		{
			TArray<FVector> Q; Q.Reserve(P.Num() * 2);
			for (int32 i = 0; i + 1 < P.Num(); ++i) { Q.Add(P[i]); const float D = FVector::Dist(P[i], P[i + 1]); FVector O = R.VRand(); O.Z *= 0.45f; Q.Add(FMath::Lerp(P[i], P[i + 1], R.FRandRange(0.38f, 0.62f)) + O * D * Rough * R.FRandRange(0.35f, 1.f)); }
			Q.Add(P.Last()); P = MoveTemp(Q);
		}
		return P; };
	auto Emit = [&](const TArray<FVector>& P, float W0, float W1) {
		for (int32 i = 0; i + 1 < P.Num(); ++i)
		{
			const FVector D = P[i + 1] - P[i]; const float Len = D.Size(); if (Len < 1) continue;
			const float W = FMath::Lerp(W0, W1, (float)i / P.Num());
			Out.Add(FTransform(FRotationMatrix::MakeFromX(D).ToQuat(), (P[i] + P[i + 1]) * 0.5f, FVector((Len + W) * 0.01f, W * 0.01f, W * 0.01f)));
		} };
	const TArray<FVector> Main = Path(S.Cloud, S.Ground, 0.20f, 7);
	const float W = FMath::Max(90.f, Px * 1.7f); Emit(Main, W, W * 0.8f);
	const int32 NB = R.RandRange(6, 11); const float H = FVector::Dist(S.Cloud, S.Ground);
	for (int32 b = 0; b < NB; ++b)
	{
		const int32 I = R.RandRange(6, Main.Num() * 7 / 10); const FVector A = Main[I];
		FVector D = R.VRand(); D.Z = -FMath::Abs(D.Z) - 0.55f; D.Normalize();
		const FVector E = A + D * H * R.FRandRange(0.09f, 0.34f) * (1.f - 0.5f * I / Main.Num());
		const TArray<FVector> Br = Path(A, E, 0.26f, 5); const float Wb = Px * R.FRandRange(0.35f, 0.8f); Emit(Br, Wb, Wb * 0.25f);
		if (R.FRand() < 0.6f) { const int32 J = R.RandRange(6, Br.Num() - 6); FVector D2 = (D + R.VRand() * 0.8f).GetSafeNormal(); Emit(Path(Br[J], Br[J] + D2 * H * R.FRandRange(0.04f, 0.12f), 0.28f, 4), Wb * 0.6f, Wb * 0.15f); }
	}
	Bolt->AddInstances(Out, false, true);
}
