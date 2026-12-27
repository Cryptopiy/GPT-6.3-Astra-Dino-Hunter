#include "DinoSky.h"
#include "DinoEnv.h"
#include "DinoReserve.h"
#include "DinoTypes.h"
#include "DinoWorldMap.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/LocalFogVolumeComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/Parse.h"
#include "Scalability.h"
#include "TextureResource.h"

namespace
{
	const TCHAR* const Folder = TEXT("/Game/World/Sky/");

	template <typename T>
	T* Asset(const TCHAR* Name)
	{
		const FString Path = FString(Folder) + Name + TEXT(".") + Name;
		T* A = LoadObject<T>(nullptr, *Path);
		if (!A) UE_LOG(LogDino, Error, TEXT("Sky: missing asset %s (run DinoImport with Assets/sky/import.json)"), *Path);
		return A;
	}

	// Look development without compiling: "dino.sky <name> <value>" overrides any number that is read through Tune().
	TMap<FName, float> Overrides;
	FAutoConsoleCommand TuneCmd(TEXT("dino.sky"), TEXT("dino.sky <name> <value>: overrides a number of the sky; dino.sky reset"),
		FConsoleCommandWithArgsDelegate::CreateLambda([](const TArray<FString>& A)
		{
			if (A.Num() >= 2) Overrides.Add(FName(*A[0]), FCString::Atof(*A[1]));
			else if (A.Num() == 1 && A[0] == TEXT("reset")) Overrides.Reset();
		}));
	TAutoConsoleVariable<int32> CVarMeter(TEXT("dino.sky.Meter"), 0, TEXT("1: let the histogram expose freely, to check the light model; 2: log the light model"));
	FAutoConsoleCommand QualityCmd(TEXT("dino.quality"), TEXT("dino.quality play|record"),
		FConsoleCommandWithArgsDelegate::CreateLambda([](const TArray<FString>& A) { if (A.Num()) ADinoSky::SetQuality(A[0] == TEXT("record") ? EDinoQuality::Record : EDinoQuality::Play); }));

	EDinoQuality CurrentQuality = EDinoQuality::Play;

	float Smooth(float A, float B, float X) { return FMath::SmoothStep(A, B, X); }
	float Step(float V, float Quantum) { return FMath::RoundToFloat(V / Quantum) * Quantum; }

	/** Light on open flat ground from sun and sky, clear air, lux. */
	float ClearSkyLux(float ElevDeg)
	{
		static const float T[][2] = { { -18.f, 0.0004f }, { -12.f, 0.004f }, { -9.f, 0.08f }, { -6.f, 2.5f }, { -4.f, 22.f }, { -2.f, 130.f }, { 0.f, 520.f }, { 2.f, 1700.f },
			{ 5.f, 5500.f }, { 10.f, 15000.f }, { 15.f, 26000.f }, { 20.f, 37000.f }, { 30.f, 57000.f }, { 45.f, 83000.f }, { 60.f, 103000.f }, { 90.f, 118000.f } };
		if (ElevDeg <= T[0][0]) return T[0][1];
		for (int32 i = 1; i < UE_ARRAY_COUNT(T); ++i)
		{
			if (ElevDeg <= T[i][0])
			{
				const float A = (ElevDeg - T[i - 1][0]) / (T[i][0] - T[i - 1][0]);
				return FMath::Exp(FMath::Lerp(FMath::Loge(T[i - 1][1]), FMath::Loge(T[i][1]), A));
			}
		}
		return T[UE_ARRAY_COUNT(T) - 1][1];
	}

	/** The finish of the picture in one situation. */
	struct FLook
	{
		//    exposure  white   tint   satur. contrast  film curve            bloom  colour of shadows and lights         local contrast of lights and shadows
		float Bias, Temp, Tint, Sat, Con, Slope, Toe, Shoulder, Bloom, ShR, ShG, ShB, HiR, HiG, HiB, LocHi, LocSh;
		static constexpr int32 Num = 17;
		float* Data() { return &Bias; }
		const float* Data() const { return &Bias; }
	};
	const TCHAR* const LookFields[FLook::Num] = { TEXT("bias"), TEXT("temp"), TEXT("tint"), TEXT("sat"), TEXT("con"), TEXT("slope"), TEXT("toe"), TEXT("shoulder"), TEXT("bloom"),
		TEXT("shr"), TEXT("shg"), TEXT("shb"), TEXT("hir"), TEXT("hig"), TEXT("hib"), TEXT("lochi"), TEXT("locsh") };
	struct FNamedLook { const TCHAR* Name; FLook L; };
	enum { LDay, LGold, LBlue, LNight, LOver, LStorm, LFog, LSnow, LCount };
	const FNamedLook Looks[LCount] = {
		// bias: stops darker than middle grey
		{ TEXT("day"),   { 0.55f, 5700.f,  0.00f, 1.05f, 1.03f, 0.90f, 0.52f, 0.27f, 0.22f, 1.f, 1.f, 1.02f, 1.f, 1.f, 0.99f, 0.85f, 0.80f } },
		{ TEXT("gold"),  { 1.05f, 5050.f,  0.00f, 1.03f, 1.05f, 0.88f, 0.52f, 0.30f, 0.32f, 0.95f, 0.99f, 1.08f, 1.02f, 1.f, 0.97f, 0.58f, 0.74f } },
		{ TEXT("blue"),  { 1.70f, 5300.f, -0.08f, 0.84f, 1.05f, 0.88f, 0.54f, 0.28f, 0.28f, 0.95f, 0.98f, 1.08f, 1.f, 1.f, 1.f, 0.80f, 0.85f } },
		{ TEXT("night"), { 2.20f, 5200.f,  0.00f, 0.90f, 1.05f, 0.88f, 0.54f, 0.26f, 0.35f, 0.92f, 0.98f, 1.12f, 0.98f, 1.f, 1.03f, 0.85f, 0.80f } },
		{ TEXT("over"),  { 1.15f, 6100.f,  0.00f, 1.00f, 1.05f, 0.90f, 0.53f, 0.27f, 0.20f, 0.99f, 1.f, 1.02f, 1.f, 1.f, 1.f, 0.80f, 0.82f } },
		{ TEXT("storm"), { 3.05f, 5450.f, -0.02f, 0.92f, 1.04f, 0.90f, 0.53f, 0.26f, 0.25f, 0.97f, 1.f, 1.04f, 1.f, 1.f, 1.02f, 0.80f, 0.68f } },
		{ TEXT("fog"),   { 0.70f, 5700.f,  0.00f, 1.00f, 1.04f, 0.88f, 0.52f, 0.30f, 0.30f, 1.f, 1.f, 1.02f, 1.01f, 1.f, 0.99f, 0.85f, 0.85f } },
		{ TEXT("snow"),  { 1.10f, 5250.f,  0.00f, 0.92f, 1.08f, 0.90f, 0.54f, 0.28f, 0.22f, 0.98f, 1.f, 1.04f, 1.f, 1.f, 1.f, 0.85f, 0.85f } },
	};

	void Mix(FLook& A, const FLook& B, float W) { for (int32 i = 0; i < FLook::Num; ++i) A.Data()[i] = FMath::Lerp(A.Data()[i], B.Data()[i], W); }

	FLinearColor Vec(const FVector& V, float W = 0.f) { return FLinearColor((float)V.X, (float)V.Y, (float)V.Z, W); }
}

// ------------------------------------------------------------------------------------------------------------------ setup

ADinoSky::ADinoSky()
{
	PrimaryActorTick.bCanEverTick = true;
	// After the camera of this frame is known, so that rain and dome never lag behind it.
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Movable);

	auto Light = [this](const TCHAR* Name)
	{
		UDirectionalLightComponent* L = CreateDefaultSubobject<UDirectionalLightComponent>(Name);
		L->SetupAttachment(RootComponent);
		L->SetMobility(EComponentMobility::Movable);
		L->SetUsingAbsoluteRotation(true);
		L->Intensity = 0.f;
		L->bUseRayTracedDistanceFieldShadows = false;
		L->bEnableLightShaftBloom = false;
		L->bEnableLightShaftOcclusion = false;
		return L;
	};
	Sun = Light(TEXT("Sun"));
	Sun->bAtmosphereSunLight = true;
	Sun->AtmosphereSunLightIndex = 0;
	Sun->bCastCloudShadows = true;
	Sun->bCastShadowsOnAtmosphere = false;
	Sun->CloudShadowExtent = 14.f;
	Sun->CloudShadowMapResolutionScale = 2.f;
	Sun->ContactShadowLength = 0.02f;
	Sun->ForwardShadingPriority = 2;
	Moon = Light(TEXT("Moon"));
	Moon->bAtmosphereSunLight = true;
	Moon->AtmosphereSunLightIndex = 1;
	Moon->CloudShadowExtent = 14.f;
	Moon->CloudShadowMapResolutionScale = 1.f;
	Moon->ContactShadowLength = 0.02f;
	Moon->CloudScatteredLuminanceScale = FLinearColor::Black;
	Moon->LightSourceAngle = 1.2f;
	Moon->AtmosphereSunDiskColorScale = FLinearColor::Black;   // the dome draws a textured moon
	Glow = Light(TEXT("Alpenglow"));
	Glow->bAtmosphereSunLight = false;
	Glow->CastShadows = false;
	Glow->IndirectLightingIntensity = 0.f;
	Glow->VolumetricScatteringIntensity = 0.f;
	Glow->SpecularScale = 0.f;
	FlashLight = Light(TEXT("Flash"));
	FlashLight->bAtmosphereSunLight = false;
	FlashLight->LightSourceAngle = 1.5f;

	SkyLight = CreateDefaultSubobject<USkyLightComponent>(TEXT("SkyLight"));
	SkyLight->SetupAttachment(RootComponent);
	SkyLight->SetMobility(EComponentMobility::Movable);
	SkyLight->bRealTimeCapture = true;
	SkyLight->bLowerHemisphereIsBlack = false;
	SkyLight->bCloudAmbientOcclusion = false;
	SkyLight->Intensity = 1.35f;

	Atmo = CreateDefaultSubobject<USkyAtmosphereComponent>(TEXT("Atmosphere"));
	Atmo->SetupAttachment(RootComponent);

	Cloud = CreateDefaultSubobject<UVolumetricCloudComponent>(TEXT("Clouds"));
	Cloud->SetupAttachment(RootComponent);
	Cloud->LayerBottomAltitude = 1.7f;
	Cloud->LayerHeight = 2.2f;
	Cloud->TracingStartMaxDistance = 60.f;
	Cloud->TracingMaxDistance = 40.f;
	Cloud->bUsePerSampleAtmosphericLightTransmittance = true;
	Cloud->ShadowTracingDistance = 3.f;
	Cloud->SkyLightCloudBottomOcclusion = 0.6f;
	Cloud->Material = nullptr;

	Fog = CreateDefaultSubobject<UExponentialHeightFogComponent>(TEXT("Fog"));
	Fog->SetupAttachment(RootComponent);
	Fog->bEnableVolumetricFog = true;
	Fog->VolumetricFogDistance = 12000.f;
	Fog->VolumetricFogScatteringDistribution = 0.65f;
	Fog->VolumetricFogAlbedo = FColor(244, 247, 250);
	Fog->FogInscatteringLuminance = FLinearColor::Black;
	Fog->DirectionalInscatteringLuminance = FLinearColor::Black;

	Post = CreateDefaultSubobject<UPostProcessComponent>(TEXT("Post"));
	Post->SetupAttachment(RootComponent);
	Post->bUnbound = true;
	Post->Priority = -10.f;

	auto Mesh = [this](UStaticMeshComponent* M)
	{
		M->SetupAttachment(RootComponent);
		M->SetMobility(EComponentMobility::Movable);
		M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		M->SetCastShadow(false);
		M->bAffectDistanceFieldLighting = false;
		M->bAffectDynamicIndirectLighting = false;
		M->bReceivesDecals = false;
		M->SetCanEverAffectNavigation(false);
		M->SetUsingAbsoluteRotation(true);
	};
	Dome = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Dome"));
	Mesh(Dome);
	Dome->bTreatAsBackgroundForOcclusion = true;
	Bolt = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Bolt"));
	Mesh(Bolt);
	Bolt->SetUsingAbsoluteLocation(true);
	Bolt->SetVisibleInRayTracing(false);
	Bolt->bVisibleInRealTimeSkyCaptures = false;
	Bolt->bVisibleInReflectionCaptures = false;
	Bolt->NumCustomDataFloats = 1;
}

ADinoSky* ADinoSky::Get(const UObject* WorldContext)
{
	const UWorld* W = WorldContext ? WorldContext->GetWorld() : nullptr;
	const UDinoReserveSubsystem* R = W ? W->GetSubsystem<UDinoReserveSubsystem>() : nullptr;
	return R ? R->Sky.Get() : nullptr;
}

float ADinoSky::Tune(const TCHAR* Name, float Default) const
{
	if (!Overrides.Num()) return Default;
	const float* V = Overrides.Find(FName(Name));
	return V ? *V : Default;
}

void ADinoSky::BeginPlay()
{
	Super::BeginPlay();
	FString Q;
	if (FParse::Value(FCommandLine::Get(), TEXT("-Quality="), Q)) SetQuality(Q == TEXT("Record") ? EDinoQuality::Record : EDinoQuality::Play);
	else SetQuality(FCString::Stristr(FCommandLine::Get(), TEXT("-Record=")) ? EDinoQuality::Record : EDinoQuality::Play);

	if (UStaticMesh* M = Asset<UStaticMesh>(TEXT("SM_SkyDome")))
	{
		Dome->SetStaticMesh(M);
		// 100 km: behind every cloud, the material does not depend on the distance.
		Dome->SetWorldScale3D(FVector(2000.0));
		DomeMid = Dome->CreateDynamicMaterialInstance(0, Asset<UMaterialInterface>(TEXT("M_SkyDome")));
	}
	// The shadow is marched inside the clouds: the shadow map leaves everything beyond 14 km dark.
	if (UMaterialInterface* M = Asset<UMaterialInterface>(FParse::Param(FCommandLine::Get(), TEXT("CloudFast")) ? TEXT("M_CloudFast") : TEXT("M_Cloud")))
	{
		CloudMid = UMaterialInstanceDynamic::Create(M, this);
		Cloud->SetMaterial(CloudMid);
	}
	if (UMaterialInterface* M = Asset<UMaterialInterface>(TEXT("M_GlowMask")))
	{
		Glow->SetLightFunctionMaterial(M);
		SunMask = UMaterialInstanceDynamic::Create(M, this);
	}
	Bolt->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder")));
	if (UMaterialInterface* M = Asset<UMaterialInterface>(TEXT("M_Bolt")))
	{
		BoltMid = UMaterialInstanceDynamic::Create(M, this);
		Bolt->SetMaterial(0, BoltMid);
	}
	//           name            material          few    mode  box cm                        width  length opacity share
	AddAirLayer(TEXT("RainNear"), TEXT("M_Rain"), false, 0, FVector(1300, 1300, 900), 0.11f, 10.f, 0.75f, 0.8f);
	AddAirLayer(TEXT("RainMid"), TEXT("M_Rain"), false, 0, FVector(3200, 3200, 2000), 0.24f, 19.f, 0.80f, 1.f);
	AddAirLayer(TEXT("RainWide"), TEXT("M_Rain"), false, 0, FVector(6500, 6500, 3600), 0.55f, 32.f, 0.80f, 1.f);
	AddAirLayer(TEXT("RainFar"), TEXT("M_Rain"), true, 5, FVector(14000, 14000, 5200), 330.f, 380.f, 0.50f, 1.f);
	AddAirLayer(TEXT("Drips"), TEXT("M_Rain"), false, 4, FVector(1500, 1500, 900), 0.26f, 5.f, 0.90f, 0.22f);
	AddAirLayer(TEXT("SnowNear"), TEXT("M_Snowfall"), false, 1, FVector(1300, 1300, 900), 0.8f, 0.f, 0.85f, 0.8f);
	AddAirLayer(TEXT("SnowMid"), TEXT("M_Snowfall"), false, 1, FVector(4200, 4200, 2600), 1.7f, 0.f, 0.75f, 1.f);
	AddAirLayer(TEXT("SnowFar"), TEXT("M_Snowfall"), false, 1, FVector(12000, 12000, 5000), 4.5f, 0.f, 0.60f, 1.f);
	AddAirLayer(TEXT("Leaves"), TEXT("M_FallingLeaf"), true, 2, FVector(4500, 4500, 1800), 5.5f, 0.f, 1.f, 1.f);
	AddAirLayer(TEXT("Splash"), TEXT("M_Splash"), false, 3, FVector(2600, 2600, 0), 3.0f, 0.f, 0.70f, 1.f);
	PlaceMist();

	FPostProcessSettings& P = Post->Settings;
#define PP(Name, V) P.bOverride_##Name = 1; P.Name = V
	PP(AutoExposureMethod, AEM_Histogram);
	PP(AutoExposureBias, 0.f);
	PP(AutoExposureLowPercent, 40.f);
	PP(AutoExposureHighPercent, 85.f);
	PP(FilmBlackClip, 0.f);
	PP(FilmWhiteClip, 0.04f);
	PP(BlueCorrection, 0.3f);
	PP(ExpandGamut, 0.2f);
	PP(BloomThreshold, -1.f);
	PP(LensFlareIntensity, 0.f);
	PP(SceneFringeIntensity, 0.f);
	PP(VignetteIntensity, 0.12f);
	PP(FilmGrainIntensity, 0.f);
	PP(LumenSceneViewDistance, 40000.f);
	PP(LumenMaxTraceDistance, 60000.f);
	PP(MotionBlurTargetFPS, 0);
	PP(MotionBlurMax, 3.f);
	PP(DynamicGlobalIlluminationMethod, EDynamicGlobalIlluminationMethod::Lumen);
	PP(ReflectionMethod, EReflectionMethod::Lumen);
#undef PP
	// M_Clean replaces invalid numbers. Off by default: the broken frames at camera cuts came from shared picture memory (see DinoRecorder.cpp).
	if (FParse::Param(FCommandLine::Get(), TEXT("CleanPass")))
		if (UMaterialInterface* Clean = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Sky/M_Clean.M_Clean"))) P.AddBlendable(Clean, 1.f);
	// The finish of the picture as a 16^3 table (Assets/sky/make_lut.py).
	TArray<uint8> Table;
	if (FFileHelper::LoadFileToArray(Table, *(FPaths::ProjectContentDir() / TEXT("WorldData/look.lut"))) && Table.Num() == 256 * 16 * 4)
	{
		LookTex = UTexture2D::CreateTransient(256, 16, PF_B8G8R8A8, TEXT("LookTable"), MakeConstArrayView(Table));
		LookTex->SRGB = false;
		LookTex->Filter = TF_Bilinear;
		LookTex->AddressX = LookTex->AddressY = TA_Clamp;
		LookTex->NeverStream = true;
		LookTex->UpdateResource();
		P.bOverride_ColorGradingLUT = 1;
		P.ColorGradingLUT = LookTex;
	}
	else UE_LOG(LogDino, Error, TEXT("Sky: no WorldData/look.lut (run Assets/sky/make_lut.py)"));
	if (UDinoEnvSubsystem* E = UDinoEnvSubsystem::Get(this)) LightningHandle = E->OnLightning.AddUObject(this, &ADinoSky::OnLightning);
}

void ADinoSky::EndPlay(const EEndPlayReason::Type Reason)
{
	if (UDinoEnvSubsystem* E = UDinoEnvSubsystem::Get(this)) E->OnLightning.Remove(LightningHandle);
	if (bCoverBusy) CoverTask.Wait();
	Super::EndPlay(Reason);
}

void ADinoSky::AddAirLayer(const TCHAR* Name, const TCHAR* Material, bool bFew, int32 Mode, const FVector& Box, float Width, float Length, float Opacity, float Share)
{
	UStaticMesh* SM = Asset<UStaticMesh>(bFew ? TEXT("SM_AirFew") : TEXT("SM_AirQuads"));
	UMaterialInterface* M = Asset<UMaterialInterface>(Material);
	if (!SM || !M) return;
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, Name);
	C->SetupAttachment(RootComponent);
	C->SetUsingAbsoluteLocation(true);
	C->SetUsingAbsoluteRotation(true);
	C->SetStaticMesh(SM);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetCastShadow(false);
	C->SetReceivesDecals(false);
	C->bAffectDistanceFieldLighting = false;
	C->bAffectDynamicIndirectLighting = false;
	C->bVisibleInRealTimeSkyCaptures = false;
	C->bVisibleInReflectionCaptures = false;
	C->bVisibleInRayTracing = false;
	C->SetCanEverAffectNavigation(false);
	// The mesh is one metre big, the vertices fly up to 60 m away.
	C->SetBoundsScale(200.f);
	C->SetTranslucentSortPriority(Mode == 3 ? 5 : 6);
	C->SetVisibility(false);
	C->RegisterComponent();
	FAirLayer& L = Air.AddDefaulted_GetRef();
	L.Mesh = C;
	L.Mid = C->CreateDynamicMaterialInstance(0, M);
	L.Mode = Mode;
	L.Box = Box;
	L.WidthCm = Width;
	L.LengthCm = Length;
	L.Opacity = Opacity;
	L.Share = Share;
	Keep.Add(C);
	Keep.Add(L.Mid);
}

void ADinoSky::PlaceMist()
{
	// Banks of mist that lie on the lake and along the river. They are part of the place, not of the camera.
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	FRandomStream R(4711);
	auto Add = [&](const FVector& P, float Size) { MistHome.Add(P); MistSize.Add(Size); };
	for (int32 i = 0, Tries = 0; i < 22 && Tries < 600; ++Tries)
	{
		// More of them near the southern shore, where the viewpoints are.
		const FVector2D P(FMath::Lerp(50000.0, 150000.0, (double)FMath::Pow(R.FRand(), 1.6f)), R.FRandRange(-68000.f, 68000.f));
		if (Map.IsLoaded() && Map.WaterDepth(P.X, P.Y) < 30.f) continue;
		Add(FVector(P.X, P.Y, Map.IsLoaded() ? Map.Water(P.X, P.Y) : 0.f), R.FRandRange(9000.f, 19000.f));
		++i;
	}
	if (Map.IsLoaded())
	{
		for (int32 i = 0, Tries = 0; i < 10 && Tries < 6000; ++Tries)
		{
			const FVector2D P(R.FRandRange(-195000.f, 47000.f), R.FRandRange(-90000.f, 90000.f));
			if (Map.WaterDepth(P.X, P.Y) < 25.f) continue;
			bool bClose = false;
			for (const FVector& Q : MistHome) bClose |= FVector2D::DistSquared(P, FVector2D(Q)) < FMath::Square(9000.0);
			if (bClose) continue;
			Add(FVector(P.X, P.Y, Map.Water(P.X, P.Y)), R.FRandRange(3500.f, 7000.f));
			++i;
		}
	}
	// Smaller drifting ribbons in the two coves closest to the forest.
	// Keep the centres on the water even as the shore curves behind the firs.
	for (const FVector& Bank : {FVector(60700,-6400,7600), FVector(57000,-10500,5200), FVector(67100,-1600,9100), FVector(56500,500,4500)})
		if (Map.IsLoaded() && Map.WaterDepth(Bank.X,Bank.Y) > 30.f)
			Add(FVector(Bank.X, Bank.Y, Map.Water(Bank.X,Bank.Y) + 60.f), Bank.Z);
	for (int32 i = 0; i < MistHome.Num(); ++i)
	{
		ULocalFogVolumeComponent* C = NewObject<ULocalFogVolumeComponent>(this, *FString::Printf(TEXT("Mist%d"), i));
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetUsingAbsoluteLocation(true);
		C->SetWorldLocation(MistHome[i]);
		C->SetWorldScale3D(FVector(MistSize[i] / ULocalFogVolumeComponent::GetBaseVolumeSize()));
		C->SetVisibility(false);
		C->RegisterComponent();
		Mist.Add(C);
	}
}

// ------------------------------------------------------------------------------------------------------------- every frame

void ADinoSky::Tick(float Dt)
{
	Super::Tick(Dt);
	const UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	if (!Env) return;
	const FDinoEnvState& S = Env->S;
	bFast = Env->IsFastForwarding();

	const FVector Old = Cam;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager)
	{
		Cam = PC->PlayerCameraManager->GetCameraLocation();
		CamRot = PC->PlayerCameraManager->GetCameraRotation();
	}
	const bool bCut = bFirst || FVector::DistSquared(Old, Cam) > FMath::Square(3000.0);

	// Crowns above and in front of the camera. A few points, so that one gap in the leaves does not matter.
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	float C = 0.f;
	if (Map.IsLoaded())
	{
		const FVector F = FRotator(0.f, CamRot.Yaw, 0.f).Vector(), Rt(-F.Y, F.X, 0.f);
		static const float Pts[7][3] = { { 0, 0, 2 }, { 700, 0, 1.5f }, { 1500, 350, 1 }, { 1500, -350, 1 }, { 2800, 0, 1 }, { -500, 500, 0.6f }, { -500, -500, 0.6f } };
		float Sum = 0.f;
		for (const auto& P : Pts)
		{
			const FVector Q = Cam + F * P[0] + Rt * P[1];
			C += P[2] * Map.Canopy(Q.X, Q.Y);
			Sum += P[2];
		}
		C /= Sum;
		// The free camera above the trees sees no canopy.
		C *= 1.f - Smooth(1500.f, 3000.f, (float)(Cam.Z - Map.Height(Cam.X, Cam.Y)));
	}
	Canopy = bCut ? C : FMath::FInterpTo(Canopy, C, Dt, 0.9f);
	const float Shade = Map.IsLoaded() && Cam.Z - Map.Height(Cam.X, Cam.Y) < 2500.f ? Smooth(0.25f, 0.75f, Map.Habitat(EDinoPlace::OldForest, Cam.X, Cam.Y)) : 0.f;
	Woods = bCut ? Shade : FMath::FInterpTo(Woods, Shade, Dt, 0.9f);

	// The light of the stroke; "dino.sky flash 1" holds it for a picture, flash.yaw and flash.dist place the bolt relative to the view.
	const float Held = Tune(TEXT("flash"), 0.f);
	if (Held > 0.f && !bFlashHeld && !bFirst)
		OnLightning(Cam + FRotator(0.f, CamRot.Yaw + Tune(TEXT("flash.yaw"), 5.f), 0.f).Vector() * Tune(TEXT("flash.dist"), 190000.f), 1.f);
	bFlashHeld = Held > 0.f && !bFirst;
	FlashNow = FMath::Max(S.Flash, bFlashHeld ? Held : 0.f);
	// The dark-adapted eye is dazzled by the open sky sooner than under the crowns.
	FlashNow *= FMath::Lerp(1.f, FMath::Lerp(Tune(TEXT("flash.night"), 0.5f), 1.f, FMath::Max(Canopy, Woods)), NightW);

	SetActorLocation(FVector(0, 0, 0));
	Dome->SetWorldLocation(Cam);
	const float PrevLux = GroundLux;
	UpdateLights(S, Dt);
	// An instantaneous time cut can leave daylit indirect light on ground
	// and foliage for hundreds of frames. A continuous sunset needs no reset.
	if (!bFirst && PrevLux > 64.f * FMath::Max(GroundLux, 0.02f))
	{
		static IConsoleVariable* Flush = IConsoleManager::Get().FindConsoleVariable(TEXT("r.LumenScene.SurfaceCache.Reset"));
		if (Flush) Flush->Set(1, ECVF_SetByCode);
	}
	UpdateClouds(S, Dt);
	UpdateFog(S, Dt);
	UpdateLook(S, Dt);
	UpdateLightning(S, Dt);
	UpdateCover();
	UpdateAir(S, Dt);
	bFirst = false;
}

void ADinoSky::UpdateLights(const FDinoEnvState& S, float Dt)
{
	const float E = S.SunElevationDeg;
	const bool bMorning = S.Hour < 12.f;
	NightW = 1.f - Smooth(-10.f, -4.5f, E);

	// The moon takes over the main light slot when the sun has nothing left to give; only that slot lights the clouds.
	const bool bLead = bMoonLeads ? E < -10.5f : E < -11.5f;
	if (bLead != bMoonLeads || bFirst)
	{
		bMoonLeads = bLead;
		Sun->SetAtmosphereSunLight(!bLead);
		Sun->SetAtmosphereSunLightIndex(0);
		Moon->SetAtmosphereSunLightIndex(bLead ? 0 : 1);
		Moon->bCastCloudShadows = bLead;
		Moon->CloudScatteredLuminanceScale = bLead ? FLinearColor::White : FLinearColor::Black;
		Moon->MarkRenderStateDirty();
	}
	const float SunPower = Tune(TEXT("sun.lux"), 120000.f);
	Sun->SetIntensity(bLead ? 0.f : SunPower);
	Sun->SetWorldRotation((-S.SunDir).Rotation());
	// Light that has gone through a kilometre of fog has lost the yellow of the low sun.
	const float Milk = Smooth(0.35f, 1.f, S.Fog) * (1.f - 0.6f * Smooth(12.f, 35.f, E));
	Sun->SetLightColor(FMath::Lerp(FLinearColor::White, FLinearColor(Tune(TEXT("milk.r"), 0.86f), 0.97f, Tune(TEXT("milk.b"), 1.62f)), Milk), false);
	// Thick cloud scatters light many times: lit from the front it is nearly white, the engine follows only two bounces.
	// Against a low sun the first bounce alone is already strong.
	const float CloudGain = Step(FMath::Lerp(FMath::Lerp(Tune(TEXT("cloud.low"), 0.25f), Tune(TEXT("cloud.high"), 2.0f), Smooth(3.f, 22.f, E)), FMath::Lerp(1.f, Tune(TEXT("cloud.dark"), 0.35f), S.CloudDark), Smooth(0.5f, 0.88f, S.CloudCover)), 0.05f);
	if (!bLead && CloudGain != CloudGainNow)
	{
		CloudGainNow = CloudGain;
		Sun->CloudScatteredLuminanceScale = FLinearColor(CloudGain, CloudGain, CloudGain);
		Sun->MarkRenderStateDirty();
	}
	const float MoonUp = Smooth(0.f, 0.08f, (float)S.MoonDir.Z);
	const float MoonPower = Tune(TEXT("moon.lux"), 2.2f) * NightW * MoonUp;
	Moon->SetIntensity(MoonPower > 0.001f ? MoonPower : 0.f);
	Moon->SetWorldRotation((-S.MoonDir).Rotation());
	Moon->SetLightColor(FLinearColor(0.80f, 0.90f, 1.f), false);

	// One shadow caster at a time.
	const bool bSunShadow = E > -1.2f;
	Sun->SetCastShadows(bSunShadow);
	Moon->SetCastShadows(!bSunShadow && NightW > 0.05f);
	Sun->SetForwardShadingPriority(E > -6.f ? 2 : 0);
	Moon->SetForwardShadingPriority(E > -6.f ? 0 : 2);
	KeyDir = E > -5.f ? S.SunDir : S.MoonDir;

	// Thin cloud and mist make the sun a larger, softer source.
	const float Veil = FMath::Clamp(0.5f * S.Fog + 0.6f * S.CloudCover * S.CloudCover, 0.f, 1.f);
	Sun->SetLightSourceAngle(Step(FMath::Lerp(0.6f, 2.5f, Veil), 0.05f));

	// Beams between the trunks when the low sun stands in the picture (Style/01, world/lake_morning_clear).
	const float Beam = Smooth(-0.5f, 2.5f, E) * (1.f - Smooth(13.f, 24.f, E)) * (1.f - Smooth(0.5f, 0.85f, S.CloudCover)) * (1.f - 0.6f * Smooth(0.5f, 1.f, S.Fog)) * Tune(TEXT("beam"), 1.f);
	Sun->SetEnableLightShaftBloom(Beam > 0.02f);
	if (Beam > 0.02f)
	{
		Sun->SetBloomScale(Step(Beam * Tune(TEXT("beam.scale"), 0.12f), 0.002f));
		Sun->SetBloomThreshold(Tune(TEXT("beam.min"), 0.f));
		Sun->SetBloomMaxBrightness(Tune(TEXT("beam.max"), 40.f));
		Sun->SetBloomTint(FColor(255, 208, 150));
	}

	// Light on open ground, the base of the exposure.
	const float Shade = FMath::Lerp(1.f, Tune(TEXT("lux.over"), 0.17f), Smooth(0.55f, 0.95f, S.CloudCover)) * FMath::Lerp(1.f, Tune(TEXT("lux.dark"), 0.30f), S.CloudDark)
		* FMath::Lerp(1.f, Tune(TEXT("lux.fog"), 0.55f), Smooth(0.3f, 1.f, S.Fog));
	SunLux = ClearSkyLux(E) * Shade;
	GroundLux = SunLux + MoonPower * (0.12f + 0.75f * FMath::Max(0.f, (float)S.MoonDir.Z)) * FMath::Lerp(1.f, 0.5f, S.CloudDark);

	// The valley loses the sun behind its ridges before the high peaks do: the shadow line climbs while the sun goes down.
	// Air and clouds keep the light, only surfaces and mist below the line are in the shade.
	const bool bMask = E < 3.2f && !bLead;
	if (bMask != bSunMasked || bFirst)
	{
		bSunMasked = bMask;
		Sun->SetLightFunctionMaterial(bMask ? SunMask.Get() : nullptr);
	}
	if (bMask && SunMask)
	{
		const float Line = FMath::Lerp(Tune(TEXT("line.hi"), 260000.f), Tune(TEXT("line.lo"), -90000.f), Smooth(Tune(TEXT("line.e0"), -4.2f), Tune(TEXT("line.e1"), 3.0f), E));
		SunMask->SetScalarParameterValue(TEXT("Low"), Line);
		SunMask->SetScalarParameterValue(TEXT("High"), Line + 45000.f);
	}

	// Alpenglow on the high peaks. When the sun set behind the viewer it comes from there, otherwise from the bright sky opposite.
	const float Clear = 1.f - Smooth(0.45f, 0.8f, S.CloudCover);
	const float Cold = FMath::Clamp(1.f - FMath::Abs(S.SeasonPos - 3.f), 0.f, 1.f);
	GlowW = Smooth(-8.f, -4.5f, E) * (1.f - Smooth(-1.5f, 1.f, E)) * Clear * (1.f - 0.8f * Smooth(0.4f, 1.f, S.Fog)) * FMath::Lerp(0.45f, 1.f, Cold) * (bMorning ? 0.55f : 1.f);
	const float GlowLux = GlowW * UE_PI * FMath::Pow(2.f, EV) * Tune(TEXT("glow"), 1.15f);
	Glow->SetIntensity(GlowW > 0.01f ? GlowLux : 0.f);
	const float SunYaw = FMath::RadiansToDegrees(FMath::Atan2((float)S.SunDir.Y, (float)S.SunDir.X));
	const float From = FMath::Abs(SunYaw) > 100.f ? 180.f + SunYaw : 28.f;
	Glow->SetWorldRotation(FRotator(-5.f, Tune(TEXT("glow.yaw"), From), 0.f));
	Glow->SetLightColor(FLinearColor(1.f, 0.36f, 0.27f), false);
}

void ADinoSky::UpdateClouds(const FDinoEnvState& S, float Dt)
{
	const float E = S.SunElevationDeg;
	const bool bMorning = S.Hour < 12.f;
	const float Closed = Smooth(0.5f, 0.88f, S.CloudCover);
	const float Autumn = FMath::Clamp(1.f - FMath::Abs(S.SeasonPos - 2.f), 0.f, 1.f);
	const float Winter = FMath::Clamp(1.f - FMath::Abs(S.SeasonPos - 3.f), 0.f, 1.f);

	// Fair weather has a daily rhythm: thin wisps at dawn, heaped clouds by noon, broken sheets in the evening.
	const float Noon = Smooth(16.f, 34.f, E) * (1.f - 0.6f * Winter);
	const float Evening = bMorning ? 0.f : (1.f - Smooth(10.f, 24.f, E)) * Smooth(-14.f, -5.f, E);
	const float Heap = FMath::Clamp(FMath::Max(Noon, Tune(TEXT("eve.heap"), 0.40f) * Evening) * (1.f - Closed), 0.f, 1.f);
	const float Fair = S.CloudCover / 0.28f;
	float Cover = Fair * (Tune(TEXT("cover.dawn"), 0.166f)
		+ Noon * Tune(TEXT("cover.noon"), 0.27f) + Evening * FMath::Lerp(Tune(TEXT("cover.eve"), 0.16f), Tune(TEXT("cover.eve.autumn"), 0.42f), Autumn) * (1.f - 0.85f * Winter));
	Cover = FMath::Lerp(FMath::Min(Cover, 0.8f), 1.02f + 0.1f * S.CloudDark, Closed);

	const float Base = FMath::Lerp(FMath::Lerp(Tune(TEXT("base.sheet"), 2.5f), Tune(TEXT("base.heap"), 1.75f), Heap), FMath::Lerp(1.45f, Tune(TEXT("base.storm"), 0.45f), S.CloudDark), Closed);
	const float Thick = FMath::Lerp(FMath::Lerp(Tune(TEXT("thick.sheet"), 0.75f), Tune(TEXT("thick.heap"), 1.7f), Heap), FMath::Lerp(1.1f, Tune(TEXT("thick.storm"), 1.5f), S.CloudDark), Closed);
	// Under a storm deck the layer reaches down to the valley: torn scud and mist between the ridges (DS_Scud), the deck itself stays where it was.
	const float Scud = Closed * Smooth(0.25f, 0.85f, S.CloudDark) * Tune(TEXT("scud"), 1.f);
	const float Bottom = FMath::Lerp(Base, FMath::Min(Base, 0.06f), Scud);
	DeckKm = Base;
	// The shade of a closed deck has no edges: a coarse shadow map is enough and costs a sixteenth.
	const bool bCoarse = Scud > (bCoarseShade ? 0.25f : 0.45f);
	if (bCoarse != bCoarseShade)
	{
		bCoarseShade = bCoarse;
		Sun->CloudShadowMapResolutionScale = bCoarse ? 0.5f : 2.f;
		Moon->CloudShadowMapResolutionScale = bCoarse ? 0.5f : 1.f;
		Sun->MarkRenderStateDirty();
		Moon->MarkRenderStateDirty();
	}
	Cloud->SetLayerBottomAltitude(Step(Bottom, 0.01f));
	Cloud->SetLayerHeight(Step(Base + Thick - Bottom, 0.01f));
	Cloud->SetViewSampleCountScale(CurrentQuality == EDinoQuality::Record ? 3.f : 1.f);
	// A closed deck throws an even shade: few samples do, although the layer is much deeper now (this pass took 6 ms otherwise).
	Cloud->SetShadowViewSampleCountScale(Step(FMath::Lerp(CurrentQuality == EDinoQuality::Record ? 1.6f : 0.6f, Tune(TEXT("scud.shadow"), 0.10f), FMath::Min(1.f, Scud * 3.f)), 0.02f));
	Cloud->SetStopTracingTransmittanceThreshold(CurrentQuality == EDinoQuality::Record ? 0.005f : 0.03f);

	// The wind aloft is stronger than at the ground. In a time-lapse the clouds hurry, but not as fast as the clock.
	const FVector Dir = FRotator(0.f, S.WindDirDeg + 15.f, 0.f).Vector();
	const float Kmh = (6.f + 2.2f * S.WindSpeed) * 3.6f;
	const float Lapse = bFast ? Tune(TEXT("lapse.cloud"), 45.f) : 1.f;
	CloudShift -= FVector2D(Dir.X, Dir.Y) * (Kmh / 3600.f * Lapse * Dt);
	CloudEvolve += Dt * Lapse * 0.0012;
	if (bFirst)
	{
		// The same seed gives the same sky.
		CloudShift = FVector2D(Tune(TEXT("cloud.x"), 0.f), Tune(TEXT("cloud.y"), 0.f));
	}
	if (CloudMid)
	{
		CloudMid->SetVectorParameterValue(TEXT("Wind"), FLinearColor(CloudShift.X, CloudShift.Y, CloudEvolve, 1.f));
		CloudMid->SetVectorParameterValue(TEXT("Shape"), FLinearColor(Cover, Heap, Closed, FMath::Lerp(Tune(TEXT("soft.sheet"), 0.45f), Tune(TEXT("soft.heap"), 0.60f), Heap)));
		CloudMid->SetVectorParameterValue(TEXT("Erode"), FLinearColor(FMath::Lerp(FMath::Lerp(Tune(TEXT("ero.sheet"), 0.62f), Tune(TEXT("ero.heap"), 0.75f), Heap), 0.58f, Closed),
			FMath::Lerp(Tune(TEXT("det.sheet"), 0.42f), Tune(TEXT("det.heap"), 0.45f), Heap), FMath::Lerp(Tune(TEXT("scale.sheet"), 2.2f), Tune(TEXT("scale.heap"), 1.9f), Heap), Tune(TEXT("scale.det"), 0.68f)));
		const float Ext = FMath::Lerp(FMath::Lerp(Tune(TEXT("ext.sheet"), 0.05f), Tune(TEXT("ext.heap"), 0.060f), Heap), FMath::Lerp(0.014f, Tune(TEXT("ext.storm"), 0.045f), S.CloudDark), Closed);
		CloudMid->SetVectorParameterValue(TEXT("Form"), FLinearColor(Tune(TEXT("tile"), 20.f), FMath::Lerp(0.2f, Tune(TEXT("hang"), 0.65f), S.CloudDark),
			FMath::Lerp(0.75f, Tune(TEXT("thin"), 0.08f), S.CloudDark), (Base - Bottom) / (Base + Thick - Bottom)));
		CloudMid->SetVectorParameterValue(TEXT("Look"), FLinearColor(Ext, FMath::Lerp(0.985f, Tune(TEXT("alb.dark"), 0.80f), S.CloudDark), FMath::Lerp(FMath::Lerp(Tune(TEXT("ao.sheet"), 0.35f), Tune(TEXT("ao.base"), 0.95f), Heap), 0.45f, S.CloudDark), 0.6f));
	}
	if (CloudMid)
	{
		const float L = FMath::Pow(2.f, EV) * Tune(TEXT("scud.lum"), 0.05f) * FMath::Lerp(1.f, 0.35f, NightW) * (1.f + FlashNow * 2.f);
		CloudMid->SetVectorParameterValue(TEXT("MistLight"), FLinearColor(0.88f * L, 0.98f * L, 1.10f * L, 0.f));
	}
	if (DomeMid)
	{
		// Wisps of ice cloud: strongest around sunrise and sunset, hidden above a closed deck.
		const float Low = Smooth(-9.f, -2.f, E) * (1.f - Smooth(14.f, 34.f, E));
		const float Cirrus = (Tune(TEXT("cirrus"), 0.20f) + Tune(TEXT("cirrus.low"), 0.10f) * Low) * (1.f - Closed) * Smooth(-10.f, -6.f, E);
		DomeMid->SetVectorParameterValue(TEXT("Cirrus"), FLinearColor(Cirrus, Tune(TEXT("cirrus.gain"), 1.f), CloudShift.X * 1.7f + 11.f, CloudShift.Y * 1.7f + 5.f));
		const float N = 1.f - Smooth(-13.f, -7.f, E);
		const float Nit = FMath::Pow(2.f, EV);
		DomeMid->SetVectorParameterValue(TEXT("Night"), FLinearColor(N * Nit * Tune(TEXT("stars"), 1.6f), N * Nit * Tune(TEXT("milky"), 0.10f), (1.f - Smooth(-10.f, -4.f, E)) * Nit * Tune(TEXT("moon.nits"), 3.0f),
			(S.Hour + S.Day * 24.f) / 23.934f * UE_TWO_PI));
		DomeMid->SetVectorParameterValue(TEXT("MoonD"), FLinearColor(S.MoonDir.X, S.MoonDir.Y, S.MoonDir.Z, FMath::DegreesToRadians(Tune(TEXT("moon.deg"), 0.95f) * 0.5f)));
	}
	static IConsoleVariable* Slice = IConsoleManager::Get().FindConsoleVariable(TEXT("r.SkyLight.RealTimeReflectionCapture.TimeSlice"));
	// While the sun races across the sky every capture must be of one moment.
	if (Slice) { const int32 V = bFast || CurrentQuality == EDinoQuality::Record ? 0 : 1; if (Slice->GetInt() != V) Slice->Set(V, ECVF_SetByCode); }
}

void ADinoSky::UpdateFog(const FDinoEnvState& S, float Dt)
{
	const float E = S.SunElevationDeg;
	const bool bMorning = S.Hour < 12.f;
	const float Dense = Smooth(0.35f, 1.f, S.Fog);
	const float Calm = 1.f - Smooth(3.f, 8.f, S.WindSpeed);
	const float Dawn = bMorning ? Smooth(-12.f, -2.f, E) * (1.f - Smooth(14.f, 30.f, E)) : 0.f;
	const float Dusk = bMorning ? 0.f : Smooth(-12.f, -4.f, E) * (1.f - Smooth(-1.f, 7.f, E));
	const float Dark = 1.f - Smooth(-12.f, -5.f, E);
	MistW = Calm * FMath::Max3(Dawn, 0.75f * Dusk, 0.7f * Dark);
	MistW = FMath::Max(MistW, 0.6f * S.Rain);

	// Two layers: air that thins out slowly, and a mist that lies in the valley at lake level.
	// Keep clear, low sun shafts in the trees without washing the entire
	// snow line in warm Mie scatter. The lake itself has local banks of mist.
	const float Fair = 1.f - FMath::Max(Dense, Smooth(0.35f, 0.92f, S.CloudCover));
	const float ClearLow = Dawn * Fair;
	float Thin = Tune(TEXT("air"), FMath::Lerp(0.00030f, 0.00022f, ClearLow)) + 0.0022f * S.Haze * S.Haze + Tune(TEXT("air.rain"), 0.0060f - 0.0010f * S.Storm) * S.Rain + Tune(TEXT("air.snow"), 0.030f) * S.SnowFall;
	// Fine spray and vapour hang over the forest floor while it rains.
	Thin += Tune(TEXT("air.wood"), 0.014f) * S.Rain * Woods * (1.f - NightW * Smooth(0.3f, 0.8f, Canopy));
	// Moonlit mist between the trunks gives the night forest its depth (Style/05).
	Thin += Tune(TEXT("air.night"), 0.020f) * NightW * Smooth(0.3f, 0.8f, Canopy) * (1.f - 0.6f * S.Storm);
	Thin = FMath::Lerp(Thin, Tune(TEXT("air.fog"), 0.060f), Dense);
	const float Low = FMath::Lerp(Tune(TEXT("mist"), FMath::Lerp(0.0058f, 0.0011f, ClearLow)) * MistW, Tune(TEXT("mist.fog"), 0.05f), Dense);
	Fog->SetFogDensity(Step(Thin, 1e-5f));
	Fog->SetFogHeightFalloff(Step(FMath::Lerp(0.045f, Tune(TEXT("falloff.fog"), 0.07f), Dense), 1e-3f));
	FExponentialHeightFogData Second;
	Second.FogDensity = Step(Low, 1e-4f);
	Second.FogHeightFalloff = Tune(TEXT("mist.falloff"), 0.75f);
	Second.FogHeightOffset = 0.f;
	Fog->SetSecondFogData(Second);
	Fog->SetVolumetricFogScatteringDistribution(Step(FMath::Lerp(Tune(TEXT("vfog.g"), 0.7f + 0.10f * ClearLow), 0.55f, Dense), 0.01f));
	// Dust and vapour under the crowns make the rays of a lowish sun visible (oldforest_day, Style/06).
	const float Rays = Woods * Fair * (1.f - S.SnowCover) * Smooth(1.f, 7.f, E) * (1.f - Smooth(38.f, 54.f, E));
	Fog->SetVolumetricFogExtinctionScale(Step(FMath::Lerp(Tune(TEXT("vfog.ext"), FMath::Lerp(1.07f, 24.f, Rays)), 1.f, Dense), 0.01f));
	Fog->SetVolumetricFogDistance(Tune(TEXT("vfog.dist"), 12000.f));

	Atmo->SetMieScatteringScale(Step(Tune(TEXT("mie.clear"), FMath::Lerp(0.0015f, 0.0012f, ClearLow)) + Tune(TEXT("mie.haze"), FMath::Lerp(0.010f, 0.005f, ClearLow)) * S.Haze * S.Haze, 1e-4f));
	Atmo->SetMieAnisotropy(Tune(TEXT("mie.g"), 0.8f));
	Atmo->SetRayleighScatteringScale(FMath::Lerp(Tune(TEXT("ray.low"), 0.0331f), Tune(TEXT("ray"), 0.045f), Smooth(4.f, 20.f, E)));
	Atmo->SetMultiScatteringFactor(Tune(TEXT("multi"), 1.f));
	// The engine lights the air as if no cloud stood before the sun. Under a closed deck the haze in front of the far shore is grey and dim;
	// a thick fog shows the white of the whole sky, not the yellow of a low sun.
	const float Shut = Smooth(0.55f, 0.95f, S.CloudCover) * (1.f - 0.5f * Dense);
	const float Dim = FMath::Lerp(1.f, FMath::Lerp(Tune(TEXT("shut.over"), 0.42f), Tune(TEXT("shut.dark"), 0.11f), S.CloudDark), Shut);
	const FLinearColor Tone = FMath::Lerp(FLinearColor::White, FLinearColor(Tune(TEXT("fog.r"), 0.74f), 0.98f, Tune(TEXT("fog.b"), 1.36f)), Dense * Smooth(-6.f, 2.f, E));
	// Under a rain deck no blue sky is left to colour the haze and the cloud base.
	const FLinearColor Wash = FMath::Lerp(FLinearColor::White, FLinearColor(Tune(TEXT("rain.r"), 1.45f), 1.02f, Tune(TEXT("rain.b"), 0.66f)), Shut * FMath::Max(FMath::Min(1.f, S.Rain * 1.7f), 0.3f * S.SnowFall) * Smooth(-6.f, 2.f, E));
	Atmo->SetSkyAndAerialPerspectiveLuminanceFactor(Tone * Wash * Dim);
	// The dark-adapted eye sees more of the shade than the lit ground would allow: at night the sky fills more.
	// Under a dark deck the ground takes its light from the whole dome while the eye is held by the dark cloud over the peaks:
	// the sky fills more and the picture is exposed for the cloud (UpdateLook adds the same number of stops).
	SkyFill = FMath::Lerp(FMath::Lerp(1.f, Tune(TEXT("fill.over"), 2.1f), Smooth(0.55f, 0.92f, S.CloudCover)), Tune(TEXT("fill.dark"), 3.1f), S.CloudDark) * FMath::Lerp(1.f, Tune(TEXT("fill.fog"), 1.35f), Dense);
	SkyLight->SetIntensity(FMath::Lerp(Tune(TEXT("sky"), 1.5f), Tune(TEXT("sky.night"), 3.f), NightW) * SkyFill
		// Against a low sun the shaded side of an animal still shows its skin.
		* FMath::Lerp(1.f, Tune(TEXT("sky.low"), 1.4f), Smooth(-4.f, 0.f, E) * (1.f - Smooth(5.f, 18.f, E)))
		// A stroke lights the whole deck; under the crowns this is all that arrives.
		* (1.f + FlashNow * FMath::Lerp(Tune(TEXT("flash.sky"), 0.6f), Tune(TEXT("flash.wood"), 4.f), FMath::Max(Canopy, Woods))));
	// After sunset the light comes from the zenith, which is bluer than the glow the capture averages over the whole dome.
	const float Dusk2 = Smooth(-11.f, -5.f, E) * (1.f - Smooth(Tune(TEXT("dusk.e0"), -2.f), Tune(TEXT("dusk.e1"), 1.5f), E));
	SkyLight->SetLightColor(FMath::Lerp(FLinearColor::White, FLinearColor(Tune(TEXT("dusk.r"), 0.46f), Tune(TEXT("dusk.g"), 0.80f), Tune(TEXT("dusk.b"), 1.05f)), Dusk2)
		// Snow throws the light about: the shade of a winter evening is cool, not ink.
		* FMath::Lerp(FLinearColor::White, FLinearColor(Tune(TEXT("snowdusk.r"), 1.42f), Tune(TEXT("snowdusk.g"), 1.20f), Tune(TEXT("snowdusk.b"), 0.86f)), Dusk2 * S.SnowCover));
	Atmo->SetAerialPespectiveViewDistanceScale(Tune(TEXT("aerial"), FMath::Lerp(1.8f, 1.3f, ClearLow)));
	Atmo->SetHeightFogContribution(Tune(TEXT("air.contribution"), 1.f - 0.25f * ClearLow));

	const FVector Dir = FRotator(0.f, S.WindDirDeg, 0.f).Vector();
	const double Now = GetWorld()->GetTimeSeconds() * (bFast ? 12.0 : 1.0);
	const float Amount = MistW * (1.f - 0.85f * Dense) * Tune(TEXT("banks"), 1.f);
	for (int32 i = 0; i < Mist.Num(); ++i)
	{
		ULocalFogVolumeComponent* M = Mist[i];
		const bool bShow = Amount > 0.02f;
		if (M->IsVisible() != bShow) M->SetVisibility(bShow);
		if (!bShow) continue;
		const float Ph = i * 1.7f;
		const FVector Drift = Dir * (FMath::Sin(Now * 0.011 + Ph) * MistSize[i] * 0.22) + FVector(-Dir.Y, Dir.X, 0) * (FMath::Sin(Now * 0.017 + Ph * 2.1) * MistSize[i] * 0.12);
		M->SetWorldLocation(MistHome[i] + Drift - FVector(0, 0, MistSize[i] * Tune(TEXT("bank.submerge"), .008f)));
		const float Breath = 0.75f + 0.25f * FMath::Sin((float)(Now * 0.03) + Ph * 3.f);
		M->SetRadialFogExtinction(0.f);
		M->SetHeightFogExtinction(Step(Amount * Breath * Tune(TEXT("bank.ext"), 0.58f + 0.97f * ClearLow), 0.01f));
		M->SetHeightFogFalloff(Tune(TEXT("bank.falloff"), 4600.f));
		M->SetHeightFogOffset(0.f);
		M->SetFogPhaseG(0.55f);
	}
}

void ADinoSky::UpdateLook(const FDinoEnvState& S, float Dt)
{
	const float E = S.SunElevationDeg;
	FLook L[LCount];
	for (int32 i = 0; i < LCount; ++i)
	{
		L[i] = Looks[i].L;
		if (Overrides.Num()) for (int32 k = 0; k < FLook::Num; ++k) L[i].Data()[k] = Tune(*FString::Printf(TEXT("%s.%s"), Looks[i].Name, LookFields[k]), L[i].Data()[k]);
	}
	// By the height of the sun, then by weather and season.
	FLook K = L[LNight];
	Mix(K, L[LBlue], Smooth(-11.f, -5.f, E));
	Mix(K, L[LGold], Smooth(-3.f, 2.f, E));
	Mix(K, L[LDay], Smooth(9.f, 24.f, E));
	const float Lit = Smooth(-7.f, 0.f, E);
	const float Winter = FMath::Clamp(1.f - FMath::Abs(S.SeasonPos - 3.f), 0.f, 1.f);
	Mix(K, L[LOver], Smooth(0.6f, 0.92f, S.CloudCover) * Lit);
	Mix(K, L[LSnow], FMath::Max(S.SnowCover * Winter, S.SnowFall) * 0.8f * Smooth(-3.f, 5.f, E));
	K.Bias += Tune(TEXT("snow.dusk"), 0.55f) * S.SnowCover * (1.f - Smooth(-3.f, 5.f, E));
	Mix(K, L[LStorm], S.CloudDark * Lit);
	K.Bias += FMath::Log2(FMath::Max(SkyFill, 1.f)) * Tune(TEXT("fill.stops"), 1.f) * Lit;
	// Snow at dusk is steel blue, not violet.
	K.Sat *= 1.f - Tune(TEXT("snow.grey"), 0.36f) * S.SnowCover * (1.f - Smooth(-1.f, 6.f, E));
	const float DenseFog = Smooth(0.35f, 1.f, S.Fog);
	Mix(K, L[LFog], DenseFog * Lit);
	// Under a closed deck no red sun reaches the ground: snowfall and rain at dusk are grey and blue, never pink.
	const float DeckSun = 1.f - Smooth(7.f + 8.f * S.CloudDark, 17.f + 16.f * S.CloudDark, E);
	const float GreyDusk = DeckSun * FMath::Max(Smooth(0.f, .3f, S.SnowFall) * Lit, Smooth(0.f, .3f, S.Rain) * Smooth(-11.f, -6.f, E));
	// The lower the sun, the redder the light that has to be taken back under rain clouds.
	const float Low1 = 1.f - Smooth(2.f, 9.f, E), Low2 = 1.f - Smooth(-3.f, 1.5f, E);
	const float RainTemp = FMath::Lerp(FMath::Lerp(Tune(TEXT("grey.temp_rain"), 3700.f), 2700.f, Low1), Tune(TEXT("grey.temp_low"), 2200.f), Low2);
	const float RainSat = FMath::Lerp(FMath::Lerp(Tune(TEXT("grey.sat_rain"), .20f), .45f, Low1), Tune(TEXT("grey.sat_low"), .78f), Low2);
	const float RainTint = FMath::Lerp(-.06f, Tune(TEXT("grey.tint_low"), -.20f), Low2);
	// The light itself is still orange at that hour: snow needs a much lower white point to come out blue, rain keeps the green of the leaves.
	const float SnowShare = S.SnowFall / FMath::Max(S.SnowFall + S.Rain, .001f);
	K.Sat *= 1.f - FMath::Lerp(RainSat, Tune(TEXT("grey.sat"), .72f), SnowShare) * GreyDusk;
	K.Temp += (FMath::Lerp(RainTemp, Tune(TEXT("grey.temp"), 2550.f), SnowShare) - K.Temp) * GreyDusk;
	K.Tint += RainTint * GreyDusk * (1.f - SnowShare);
	K.ShB *= 1.f + .20f * GreyDusk;
	K.ShR *= 1.f - .12f * GreyDusk;
	K.HiB *= 1.f + .09f * GreyDusk;
	K.HiR *= 1.f - .10f * GreyDusk;
	K.Bias += (Tune(TEXT("grey.dark"), .45f) + 1.05f * S.SnowCover) * GreyDusk;
	// Snow under a clear evening sky: blue shade, only the peaks and the horizon keep the rose.
	const float SnowEve = S.SnowCover * Lit * (1.f - Smooth(-1.f, 6.f, E)) * (1.f - GreyDusk);
	K.Temp += Tune(TEXT("eve.temp"), -900.f) * SnowEve;
	K.Tint += Tune(TEXT("eve.tint"), -.12f) * SnowEve;
	// Under the trees at dusk only the blue sky lights the ground: without this the brown soil of the trails turns violet.
	const float WoodEve = FMath::Max(Smooth(.15f,.7f,Canopy), Woods) * Lit * (1.f - Smooth(3.f, 12.f, E)) * (1.f - GreyDusk) * (1.f - S.SnowCover);
	K.Tint += Tune(TEXT("wood.tint"), -.13f) * WoodEve;
	K.ShB *= 1.f - Tune(TEXT("wood.shb"), .12f) * WoodEve;
	// The long violet afterglow is muted by the dense aerosol layer at sunrise.
	const float TwilightMist = DenseFog * Smooth(-8.f,-3.f,E) * (1.f-Smooth(.5f,6.f,E));
	K.Sat *= 1.f-.36f*TwilightMist;
	K.Tint -= .095f*TwilightMist;
	K.Bias += 1.12f*TwilightMist;
	// In the forest under a rain deck the patches of moonlit sky no
	// longer dominate the field of view. Leave the flash gain independent.
	const float StormNight = NightW * S.Storm;
	K.Bias -= Tune(TEXT("storm.lift"), 0.5f) * StormNight;
	K.Sat *= 1.f - 0.14f * StormNight;

	// The forest: the eye opens, but the forest stays darker than the meadow.
	const float Open = FMath::Lerp(Tune(TEXT("forest.sun"), 3.8f), Tune(TEXT("forest.over"), 2.1f), Smooth(0.5f, 0.9f, S.CloudCover));
	const float Under = Smooth(0.25f, 0.85f, Canopy) * FMath::Lerp(Tune(TEXT("forest.night"), 3.6f), Open, Lit) + Tune(TEXT("storm.wood"), 1.1f) * S.CloudDark * Lit * FMath::Max(Woods, Canopy);
	const float Target = FMath::Log2(FMath::Max(GroundLux, 0.02f) / UE_PI) + K.Bias - Under + Tune(TEXT("ev"), -.53f);
	EV = Target;

	// FP16 cached lighting has a 20 EV useful window in UE 5.8. Switching
	// windows in the overlap at twilight avoids both quantised blacks in
	// storms and clipped sky light at noon. Hysteresis covers canopy edges.
	static IConsoleVariable* CacheEV = IConsoleManager::Get().FindConsoleVariable(TEXT("r.EyeAdaptation.CachedLightingPreExposure"));
	if (CacheEV)
	{
		const float Prev = CacheEV->GetFloat();
		const float Wanted = EV < 0.f ? 2.f : (EV > 6.f ? 8.f : Prev);
		if (Wanted != Prev) CacheEV->Set(Wanted, ECVF_SetByCode);
	}

	FPostProcessSettings& P = Post->Settings;
#define PP(Name, V) P.bOverride_##Name = 1; P.Name = V
	const bool bMeter = CVarMeter.GetValueOnGameThread() == 1;
	// Constrain eye adaptation on both sides of the physical estimate. In particular a night
	// sky should not be metered as daylight and a gap in the crowns must not black out a trail.
	// Inside that band the picture itself decides: the crowns let through much less light in one place than in another. The mood
	// (how far below middle grey a forest or a night is shown) is subtracted from the measured value and from both ends of the band.
	const float Crowns = FMath::Max(Smooth(.15f,.7f,Canopy), Woods);      // a trail under high trees has open sky above and little light
	// Soaked bark and soil are half as bright as dry ones: in the rain the eye opens further under the crowns.
	const float Mood = Lit * (.16f + (Tune(TEXT("mood.open"), .40f) + Tune(TEXT("mood.storm"), .60f) * S.CloudDark) * (1.f - Crowns) + (Tune(TEXT("mood.forest"), .95f) - Tune(TEXT("mood.rain"), 0.f) * Smooth(0.f, .5f, S.Rain) + Tune(TEXT("mood.snow"), .85f) * S.SnowCover + Tune(TEXT("mood.dusk"), .6f) * GreyDusk) * Crowns) + (1.f-Lit) * Tune(TEXT("mood.night"), 1.95f) + Tune(TEXT("mood.eve"), .35f) * WoodEve;
	const float Down = Lit * (1.45f + Tune(TEXT("open.wet"), 1.2f) * Smooth(0.f, .5f, S.Rain) + (Tune(TEXT("open.forest"), 9.f) + Tune(TEXT("open.rain"), 0.f) * Smooth(0.f, .5f, S.Rain)) * Crowns) + (1.f-Lit) * Tune(TEXT("open.night"), 3.4f);
	const float Up = Lit * .9f + (1.f-Lit) * .4f;
	PP(AutoExposureMinBrightness, bMeter ? -6.f : EV-Down-Mood);
	PP(AutoExposureMaxBrightness, bMeter ? 17.f : EV+Up-Mood);
	PP(AutoExposureBias, bMeter ? 0.f : -Mood);
	// Under the crowns the few patches of sun and sky do not count: the eye settles on the shade in which everything stands.
	PP(AutoExposureLowPercent, 10.f);
	PP(AutoExposureHighPercent, FMath::Lerp(90.f, Tune(TEXT("meter.forest"), 90.f), Crowns * Lit));
	// While the hours fly the eye follows at once, otherwise dusk is shown with the exposure of noon.
	const float Adapt = bMeter || bFast ? 60.f : 3.f;
	PP(AutoExposureSpeedUp, Adapt);
	PP(AutoExposureSpeedDown, Adapt);
	PP(ColorGradingIntensity, Tune(TEXT("lut"), 1.f));
	PP(BlueCorrection, Tune(TEXT("bluecorr"), 0.3f));
	PP(ExpandGamut, Tune(TEXT("gamut"), 0.2f));
	PP(ToneCurveAmount, Tune(TEXT("curve"), 1.f));
	PP(VignetteIntensity, Tune(TEXT("vignette"), 0.12f));
	PP(FilmSlope, K.Slope);
	PP(FilmToe, K.Toe);
	PP(FilmShoulder, K.Shoulder);
	PP(WhiteTemp, K.Temp);
	PP(WhiteTint, K.Tint);
	PP(ColorSaturation, FVector4(K.Sat, K.Sat, K.Sat, 1.f));
	// The eye sees no colour in the dark parts of a night, only where fire or lamp light falls.
	const float Dim = FMath::Lerp(1.f, Tune(TEXT("night.dim"), 0.62f), NightW);
	PP(ColorSaturationShadows, FVector4(Dim, Dim, Dim, 1.f));
	PP(ColorContrast, FVector4(K.Con, K.Con, K.Con, 1.f));
	PP(ColorGainShadows, FVector4(K.ShR, K.ShG, K.ShB, 1.f));
	PP(ColorGainHighlights, FVector4(K.HiR, K.HiG, K.HiB, 1.f));
	PP(BloomIntensity, K.Bloom);
	PP(LocalExposureHighlightContrastScale, Tune(TEXT("local.hi"), K.LocHi));
	PP(LocalExposureShadowContrastScale, Tune(TEXT("local.sh"), K.LocSh));
	PP(MotionBlurAmount, CurrentQuality == EDinoQuality::Record ? 0.5f : 0.3f);
	// Light that changes within a second must not trail behind.
	const float Lumen = bFast ? 4.f : FlashNow > 0.02f || StrikeAge < 1.f ? 3.f : 1.f;
	PP(LumenSceneLightingUpdateSpeed, Lumen);
	PP(LumenFinalGatherLightingUpdateSpeed, Lumen);
#undef PP

	if (CVarMeter.GetValueOnGameThread() == 2 && GetWorld()->GetTimeSeconds() > NextMeterLog)
	{
		NextMeterLog = GetWorld()->GetTimeSeconds() + 1.0;
		UE_LOG(LogDino, Display, TEXT("LIGHT hour %.2f sun %.1f deg EV %.2f, open ground %.2f lux, bias %.2f, canopy %.2f, mist %.2f"), S.Hour, E, EV, GroundLux, K.Bias, Canopy, MistW);
	}
}

// -------------------------------------------------------------------------------------------------------- rain, snow, leaves

void ADinoSky::UpdateCover()
{
	constexpr int32 N = 256;
	constexpr double Size = 12800.0;
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	if (!Map.IsLoaded()) return;
	if (bCoverBusy)
	{
		if (!CoverTask.IsCompleted()) return;
		bCoverBusy = false;
		const TSharedPtr<FCoverData> D = CoverTask.GetResult();
		if (!CoverTex)
		{
			CoverTex = UTexture2D::CreateTransient(N, N, PF_A32B32G32R32F, TEXT("SkyCover"));
			CoverTex->SRGB = false;
			CoverTex->Filter = TF_Bilinear;
			CoverTex->AddressX = CoverTex->AddressY = TA_Clamp;
			CoverTex->NeverStream = true;
			CoverTex->UpdateResource();
			for (FAirLayer& L : Air) if (L.Mid) L.Mid->SetTextureParameterValue(TEXT("Cover"), CoverTex);
		}
		auto* Region = new FUpdateTextureRegion2D(0, 0, 0, 0, N, N);
		const int64 Bytes = (int64)N * N * sizeof(FLinearColor);
		uint8* Copy = (uint8*)FMemory::Malloc(Bytes);
		FMemory::Memcpy(Copy, D->Texels.GetData(), Bytes);
		CoverTex->UpdateTextureRegions(0, 1, Region, N * sizeof(FLinearColor), sizeof(FLinearColor), Copy, [](uint8* Data, const FUpdateTextureRegion2D* R) { FMemory::Free(Data); delete R; });
		CoverOrigin = D->Origin;
		bCoverValid = true;
	}
	const FDinoEnvState& S = UDinoEnvSubsystem::State(this);
	const bool bNeeded = S.Rain > 0.01f || S.SnowFall > 0.01f || S.LeafAge > 1.5f;
	const FVector2D Centre = CoverOrigin + FVector2D(Size * 0.5);
	if (!bNeeded || FVector2D::Distance(Centre, FVector2D(Cam)) < 1600.0) return;
	const FVector2D O(FMath::GridSnap(Cam.X, 400.0) - Size * 0.5, FMath::GridSnap(Cam.Y, 400.0) - Size * 0.5);
	bCoverBusy = true;
	CoverTask = UE::Tasks::Launch(TEXT("SkyCover"), [O]() -> TSharedPtr<FCoverData>
	{
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		TSharedPtr<FCoverData> D = MakeShared<FCoverData>();
		D->Origin = O;
		D->Texels.SetNumUninitialized(N * N);
		const double St = Size / N;
		for (int32 y = 0; y < N; ++y)
		{
			for (int32 x = 0; x < N; ++x)
			{
				const double X = O.X + (x + 0.5) * St, Y = O.Y + (y + 0.5) * St;
				const float H = M.Height(X, Y);
				const float Can = M.Canopy(X, Y);
				D->Texels[y * N + x] = FLinearColor(H, Can, FMath::Max(M.Habitat(EDinoPlace::AspenSlope, X, Y), 0.12f * Can), FMath::Max(0.f, M.Water(X, Y) - H));
			}
		}
		return D;
	});
}

void ADinoSky::UpdateAir(const FDinoEnvState& S, float Dt)
{
	AirTime = FMath::Fmod(AirTime + Dt, 3600.0);
	const FVector Wind = S.WindVectorMS() * 100.0 * (0.75 + 0.7 * S.Gust);
	const float Light = NitsFor(1.f);
	const float Night = 1.f - Smooth(-8.f, 0.f, S.SunElevationDeg);
	const FVector Place(FMath::RoundToDouble(Cam.X), FMath::RoundToDouble(Cam.Y), FMath::RoundToDouble(Cam.Z));
	const bool bCover = bCoverValid && !bFirst;
	for (FAirLayer& L : Air)
	{
		if (!L.Mesh || !L.Mid) continue;
		const float Autumn = FMath::Clamp(1.f - FMath::Abs(S.LeafAge - 2.1f) / 0.8f, 0.f, 1.f) * FMath::Clamp(S.LeafAmount * 2.f, 0.f, 1.f);
		float Amount = L.Mode == 1 ? S.SnowFall : L.Mode == 2 ? Autumn * (0.12f + 0.5f * S.Gust * FMath::Clamp(S.WindSpeed / 5.f, 0.f, 1.5f)) * (bCover ? 1.f : 0.f) : S.Rain;
		if (L.Mode >= 3 && L.Mode < 5 && !bCover) Amount = 0.f;
		// Wet crowns go on dripping after the rain.
		if (L.Mode == 4) Amount = Smooth(0.35f, 0.9f, S.Wetness) * (1.f - S.SnowCover) * Smooth(0.05f, 0.4f, FMath::Max(Canopy, Woods));
		if (bFast) Amount *= 0.6f;
		const bool bShow = Amount > 0.01f;
		if (L.Mesh->IsVisible() != bShow) L.Mesh->SetVisibility(bShow);
		FVector V;
		if (L.Mode == 4) V = Wind * 0.12 + FVector(0, 0, -620.0);
		else if (L.Mode == 0 || L.Mode == 5) V = Wind * 0.62 + FVector(0, 0, -Tune(TEXT("rain.speed"), 880.f));
		else if (L.Mode == 1) V = Wind * 0.8 + FVector(0, 0, -115.0);
		else V = Wind * 0.55 + FVector(0, 0, -95.0 + 60.0 * S.Gust);
		static const float Class[4] = { 0.85f, 0.95f, 1.05f, 1.15f };
		for (int32 i = 0; i < 4; ++i)
		{
			L.Offset[i] += V * Class[i] * Dt;
			for (int32 k = 0; k < 3; ++k) if (L.Box[k] > 0) L.Offset[i][k] = FMath::Fmod(L.Offset[i][k], L.Box[k]);
		}
		if (!bShow) continue;
		L.Mesh->SetWorldLocation(Place);
		UMaterialInstanceDynamic* M = L.Mid;
		M->SetVectorParameterValue(TEXT("Cam"), Vec(Place));
		M->SetVectorParameterValue(TEXT("Box"), Vec(FVector(L.Box.X, L.Box.Y, FMath::Max(L.Box.Z, 1.0))));
		M->SetVectorParameterValue(TEXT("Off0"), Vec(L.Offset[0]));
		M->SetVectorParameterValue(TEXT("Off1"), Vec(L.Offset[1]));
		M->SetVectorParameterValue(TEXT("Off2"), Vec(L.Offset[2]));
		M->SetVectorParameterValue(TEXT("Off3"), Vec(L.Offset[3]));
		M->SetVectorParameterValue(TEXT("Size"), FLinearColor(L.WidthCm, L.LengthCm, FMath::Clamp(Amount * L.Share, 0.f, 1.f), (float)L.Mode));
		M->SetVectorParameterValue(TEXT("Vel"), Vec(V, (float)AirTime));
		M->SetVectorParameterValue(TEXT("Win"), FLinearColor(CoverOrigin.X, CoverOrigin.Y, 1.f / 12800.f, bCover ? 1.f : 0.f));
		// Water in the air shows the sky: brightness follows the exposure, a lightning flash lights every drop.
		const float Glint = (L.Mode == 1 ? Tune(TEXT("snow.lum"), 0.62f) : Tune(TEXT("rain.lum"), 0.48f)) * FMath::Lerp(1.f, 0.5f, Night) + 2.2f * FlashNow;
		const float Op = L.Opacity * (L.Mode == 1 ? 1.f : Tune(TEXT("rain.op"), 1.f));
		M->SetVectorParameterValue(TEXT("Light"), FLinearColor(Light * Glint * 0.95f, Light * Glint, Light * Glint * 1.06f, Op));
	}
}

// ------------------------------------------------------------------------------------------------------------------ lightning

void ADinoSky::OnLightning(FVector Position, float Power)
{
	// The strike is far enough not to stand in the trees next to the hunter.
	FVector P = Position;
	const FVector2D D(P.X - Cam.X, P.Y - Cam.Y);
	if (D.Size() < 40000.0) P += FVector(D.GetSafeNormal(), 0.0) * (40000.0 - D.Size());
	// Behind the first rags of cloud nobody would see the channel, only its light.
	if (D.Size() > 210000.0) P -= FVector(D.GetSafeNormal(), 0.0) * (D.Size() - 210000.0);
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	P.Z = Map.IsLoaded() && Map.InsidePlayable(P.X, P.Y) ? Map.Height(P.X, P.Y) : 5000.0;
	StrikePos = P;
	StrikeAge = 0.f;
	Bolt->ClearInstances();
	FRandomStream R(9176 + 131 * ++StrikeCount);
	const FVector Top(P.X + R.FRandRange(-60000.f, 60000.f), P.Y + R.FRandRange(-60000.f, 60000.f), DeckKm * 100000.0 + 45000.0);
	const float Dist = (float)FVector::Dist(P, Cam);
	Strike(P, Top, R, FMath::Clamp(Dist * 0.00042f, 25.f, 220.f), 1.f, 0);
	Bolt->MarkRenderStateDirty();
}

void ADinoSky::Strike(const FVector& Ground, const FVector& Top, FRandomStream& R, float Radius, float Bright, int32 Depth)
{
	// Midpoint displacement, then side branches that leave downward and fade.
	TArray<FVector> P = { Top, Ground };
	float Amp = (float)FVector::Dist(Top, Ground) * 0.13f;
	const int32 Levels = Depth == 0 ? 6 : 4;
	for (int32 l = 0; l < Levels; ++l)
	{
		TArray<FVector> Q;
		for (int32 i = 0; i + 1 < P.Num(); ++i)
		{
			Q.Add(P[i]);
			Q.Add((P[i] + P[i + 1]) * 0.5 + FVector(R.FRandRange(-Amp, Amp), R.FRandRange(-Amp, Amp), R.FRandRange(-Amp, Amp) * 0.35f));
		}
		Q.Add(P.Last());
		P = MoveTemp(Q);
		Amp *= 0.52f;
	}
	for (int32 i = 0; i + 1 < P.Num(); ++i)
	{
		const FVector D = P[i + 1] - P[i];
		const float T = (float)i / P.Num();
		const float Rad = Radius * (Depth == 0 ? 1.f : FMath::Lerp(0.6f, 0.25f, T));
		// The engine cylinder is 100 cm high and wide.
		const FTransform X(FRotationMatrix::MakeFromZ(D).ToQuat(), (P[i] + P[i + 1]) * 0.5, FVector(Rad / 50.0, Rad / 50.0, D.Size() / 98.0));
		const int32 Id = Bolt->AddInstance(X, true);
		Bolt->SetCustomDataValue(Id, 0, Bright * (Depth == 0 ? 1.f : FMath::Lerp(0.5f, 0.06f, T)), false);
		if (Depth < 2 && R.FRand() < (Depth == 0 ? 0.13f : 0.10f) && T > 0.12f && T < 0.85f)
		{
			const FVector Side = FVector(R.FRandRange(-1.f, 1.f), R.FRandRange(-1.f, 1.f), -R.FRandRange(0.35f, 1.1f)).GetSafeNormal();
			const float Len = (float)FVector::Dist(Top, Ground) * R.FRandRange(0.12f, 0.38f);
			Strike(P[i] + Side * Len, P[i], R, Rad * 0.6f, Bright * 0.5f, Depth + 1);
		}
	}
}

void ADinoSky::UpdateLightning(const FDinoEnvState& S, float Dt)
{
	StrikeAge += Dt;
	const float F = FlashNow;
	const float Nit = FMath::Pow(2.f, EV);
	const bool bOn = (StrikeAge < 0.6f || bFlashHeld) && F > 0.01f;
	if (Bolt->IsVisible() != bOn) Bolt->SetVisibility(bOn);
	if (BoltMid) BoltMid->SetScalarParameterValue(TEXT("Nits"), Nit * F * Tune(TEXT("bolt"), 60.f));
	if (CloudMid)
	{
		const float Alt = DeckKm * 100000.f + 55000.f;
		CloudMid->SetVectorParameterValue(TEXT("FlashPos"), FLinearColor(StrikePos.X, StrikePos.Y, Alt, F > 0.01f ? Nit * F * FMath::Lerp(Tune(TEXT("flash.cloud"), 0.45f), Tune(TEXT("flash.cloud.night"), 1.3f), NightW) : 0.f));
	}
	// The light comes from the bolt itself: half way up the channel.
	const FVector From = StrikePos + FVector(0, 0, DeckKm * 60000.0 + 30000.0);
	const FVector To = (Cam - From).GetSafeNormal();
	// Between high trunks the light falls in from the lit deck above them.
	if (F > 0.01f) FlashLight->SetWorldRotation(FVector(To.X, To.Y, FMath::Min(To.Z, FMath::Lerp(-0.30, -0.85, (double)FMath::Max(Canopy, Woods)))).Rotation());
	// Every drop in the air scatters it: the depth of the forest turns pale and what stands before it becomes a silhouette.
	const FLinearColor Glare = FLinearColor(0.70f, 0.82f, 1.f) * (F > 0.01f ? Nit * F * FMath::Lerp(Tune(TEXT("flash.fog"), 0.10f), Tune(TEXT("flash.haze"), 10.f), FMath::Max(Canopy, Woods)) : 0.f);
	Fog->SetFogInscatteringColor(Glare);
	Fog->SetVolumetricFogEmissive(Glare * Tune(TEXT("flash.vfog"), 1.f));
	FlashLight->SetIntensity(F > 0.02f ? UE_PI * Nit * F * FMath::Lerp(Tune(TEXT("flash.light"), 1.1f), Tune(TEXT("flash.beam"), 9.f), FMath::Max(Canopy, Woods)) : 0.f);
	FlashLight->SetLightColor(FLinearColor(0.74f, 0.84f, 1.f), false);
}

// -------------------------------------------------------------------------------------------------------------------- quality

EDinoQuality ADinoSky::GetQuality() { return CurrentQuality; }

void ADinoSky::SetQuality(EDinoQuality Quality)
{
	CurrentQuality = Quality;
	const int32 Q = Quality == EDinoQuality::Record ? 1 : 0;
	Scalability::FQualityLevels L;
	L.SetFromSingleQualityLevel(Q ? 4 : 2);
	if (!Q) { L.TextureQuality = 3; L.EffectsQuality = 3; }
	L.ResolutionQuality = Q ? 100.f : 82.f;
	Scalability::SetQualityLevels(L, true);
	struct FRow { const TCHAR* Name; float Play, Record; };
	static const FRow Rows[] = {
		{ TEXT("r.ScreenPercentage"), 82, 100 },
		{ TEXT("r.TSR.History.ScreenPercentage"), 100, 150 },
		{ TEXT("r.TSR.ThinGeometryDetection"), 1, 1 },
		{ TEXT("r.Tonemapper.Sharpen"), 0.4f, 0.2f },
		{ TEXT("r.Lumen.TraceMeshSDFs"), 0, 0 },
		{ TEXT("r.Lumen.ScreenProbeGather.DownsampleFactor"), 24, 16 },
		{ TEXT("r.Lumen.ScreenProbeGather.TwoSidedFoliageBackfaceDiffuse"), 1, 1 },
		{ TEXT("r.Lumen.ScreenProbeGather.ShortRangeAO.DownsampleFactor"), 1, 1 },
		{ TEXT("r.Lumen.ScreenProbeGather.ShortRangeAO.BentNormal"), 1, 1 },
		{ TEXT("r.Lumen.Reflections.DownsampleFactor"), 2, 2 },
		{ TEXT("r.Shadow.Virtual.MaxPhysicalPages"), 4096, 5120 },
		{ TEXT("r.Shadow.Virtual.ResolutionLodBiasDirectional"), -0.5f, -1.1f },
		{ TEXT("r.Shadow.Virtual.ResolutionLodBiasDirectionalMoving"), 0.f, -1.1f },
		{ TEXT("r.Shadow.Virtual.SMRT.RayCountDirectional"), 6, 16 },
		{ TEXT("r.Shadow.Virtual.SMRT.SamplesPerRayDirectional"), 4, 8 },
		{ TEXT("r.Shadow.Virtual.Clipmap.WPODisableDistance.LodBias"), 2, 4 },
		{ TEXT("r.VolumetricFog.GridPixelSize"), 8, 7 },
		{ TEXT("r.VolumetricFog.GridSizeZ"), 96, 128 },
		{ TEXT("r.VolumetricFog.HistoryWeight"), 0.93f, 0.95f },
		{ TEXT("r.VolumetricFog.Filtering.Quality"), 1, 2 },
		{ TEXT("r.VolumetricRenderTarget.Mode"), 0, 3 },
		{ TEXT("r.VolumetricCloud.ViewRaySampleMaxCount"), 96, 512 },
		{ TEXT("r.VolumetricCloud.ShadowMap.SnapLength"), 1, 1 },
		{ TEXT("r.VolumetricCloud.ShadowMap.RaySampleMaxCount"), 48, 128 },
		{ TEXT("r.VolumetricCloud.ShadowMap.MaxResolution"), 1024, 2048 },
		{ TEXT("r.SkyAtmosphere.FastSkyLUT"), 1, 1 },          // the dome always reads this table: Record makes it finer instead
		{ TEXT("r.SkyAtmosphere.FastSkyLUT.Width"), 192, 384 },
		{ TEXT("r.SkyAtmosphere.FastSkyLUT.Height"), 104, 208 },
		{ TEXT("r.SkyAtmosphere.FastSkyLUT.SampleCountMax"), 32, 96 },
		{ TEXT("r.SkyAtmosphere.AerialPerspectiveLUT.FastApplyOnOpaque"), 1, 0 },
		{ TEXT("r.SkyAtmosphere.AerialPerspectiveLUT.Depth"), 48, 96 },
		{ TEXT("r.DepthOfFieldQuality"), 2, 4 },
		{ TEXT("r.MotionBlurQuality"), 3, 4 },
	};
	for (const FRow& R : Rows)
	{
		IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(R.Name);
		if (!V) { UE_LOG(LogDino, Warning, TEXT("Quality: no cvar %s"), R.Name); continue; }
		V->Set(*FString::SanitizeFloat(Q ? R.Record : R.Play), ECVF_SetByCode);
	}
	UE_LOG(LogDino, Display, TEXT("Quality: %s"), Q ? TEXT("Record") : TEXT("Play"));
}
