#include "DinoGroundDev.h"
#include "DinoEnv.h"
#include "DinoTypes.h"
#include "DinoWorldMap.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/SkyLight.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/PlatformMisc.h"
#include "Landscape.h"
#include "LandscapeComponent.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RenderingThread.h"
#include "TextureResource.h"

bool UDinoGroundDev::ShouldCreateSubsystem(UObject* Outer) const
{
	const TCHAR* C = FCommandLine::Get();
	FString S;
	return (FParse::Param(C, TEXT("TestTerrain")) || FParse::Param(C, TEXT("GroundDev")) || FParse::Value(C, TEXT("-TestTracks="), S)) && Super::ShouldCreateSubsystem(Outer);
}

TStatId UDinoGroundDev::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoGroundDev, STATGROUP_Tickables); }

void UDinoGroundDev::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	const TCHAR* C = FCommandLine::Get();
	bTest = FParse::Param(C, TEXT("TestTerrain"));
	if (FParse::Param(C, TEXT("GroundDev"))) BuildLight();
	FString File, Win;
	if (FParse::Value(C, TEXT("-TestTracks="), File, false)) LoadTracks(File);
	if (FParse::Value(C, TEXT("-TrackWin="), Win, false))
	{
		TArray<FString> P;
		Win.ParseIntoArray(P, TEXT(","));
		if (P.Num() == 3) TrackWin = FVector(FCString::Atod(*P[0]), FCString::Atod(*P[1]), FCString::Atod(*P[2]));
	}
}

void UDinoGroundDev::BuildLight()
{
	UWorld* W = GetWorld();
	ADirectionalLight* DL = W->SpawnActorDeferred<ADirectionalLight>(ADirectionalLight::StaticClass(), FTransform::Identity);
	DL->SetMobility(EComponentMobility::Movable);
	Sun = Cast<UDirectionalLightComponent>(DL->GetLightComponent());
	Sun->SetIntensity(80000.f);
	Sun->bAtmosphereSunLight = true;
	Sun->LightSourceAngle = 0.6f;
	DL->FinishSpawning(FTransform(FRotator(-40.f, 30.f, 0.f)));
	AActor* Atm = W->SpawnActor<AActor>();
	USkyAtmosphereComponent* SA = NewObject<USkyAtmosphereComponent>(Atm);
	Atm->SetRootComponent(SA);
	SA->RegisterComponent();
	ASkyLight* SL = W->SpawnActorDeferred<ASkyLight>(ASkyLight::StaticClass(), FTransform::Identity);
	USkyLightComponent* SC = SL->GetLightComponent();
	SC->SetMobility(EComponentMobility::Movable);
	SC->bRealTimeCapture = true;
	SC->Intensity = 1.f;
	SL->FinishSpawning(FTransform::Identity);
	AExponentialHeightFog* Fog = W->SpawnActor<AExponentialHeightFog>();
	Fog->GetComponent()->SetFogDensity(0.002f);
	APostProcessVolume* PP = W->SpawnActor<APostProcessVolume>();
	PP->bUnbound = true;
	FPostProcessSettings& S = PP->Settings;
	S.bOverride_AutoExposureMethod = true;
	S.AutoExposureMethod = AEM_Histogram;
	S.bOverride_AutoExposureMinBrightness = S.bOverride_AutoExposureMaxBrightness = true;
	S.AutoExposureMinBrightness = -4.f;
	S.AutoExposureMaxBrightness = 16.f;
	S.bOverride_AutoExposureBias = true;
	S.AutoExposureBias = 0.4f;
	S.bOverride_AutoExposureSpeedUp = S.bOverride_AutoExposureSpeedDown = true;
	S.AutoExposureSpeedUp = S.AutoExposureSpeedDown = 100.f;
}

void UDinoGroundDev::LoadTracks(const FString& FileIn)
{
	Tracks = LoadObject<UTextureRenderTarget2D>(nullptr, TEXT("/Game/World/RT_Tracks.RT_Tracks"));
	TArray64<uint8> Data;
	FString Root, File = FileIn;
	if (FPaths::IsRelative(File) && FParse::Value(FCommandLine::Get(), TEXT("-GameRoot="), Root, false)) File = Root / File;
	if (!Tracks || !FFileHelper::LoadFileToArray(Data, *File) || Data.Num() != (int64)Tracks->SizeX * Tracks->SizeY * 8)
	{
		UE_LOG(LogDino, Error, TEXT("test tracks: target %d, file %s, %lld bytes"), Tracks != nullptr, *File, Data.Num());
		return;
	}
	Tracks->UpdateResourceImmediate(true);
	FTextureRenderTargetResource* R = Tracks->GameThread_GetRenderTargetResource();
	const uint32 Size = Tracks->SizeX;
	ENQUEUE_RENDER_COMMAND(DinoTestTracks)([R, Size, Bytes = MoveTemp(Data)](FRHICommandListImmediate& Cmd)
	{
		FRHITexture* T = R->GetRenderTargetTexture();
		Cmd.Transition(FRHITransitionInfo(T, ERHIAccess::Unknown, ERHIAccess::CopyDest));
		Cmd.UpdateTexture2D(T, 0, FUpdateTextureRegion2D(0, 0, 0, 0, Size, Size), Size * 8, Bytes.GetData());
		Cmd.Transition(FRHITransitionInfo(T, ERHIAccess::CopyDest, ERHIAccess::SRVMask));
	});
}

void UDinoGroundDev::Tick(float Dt)
{
	Super::Tick(Dt);
	++Frame;
	if (Sun)
	{
		const FDinoEnvState& S = UDinoEnvSubsystem::State(GetWorld());
		Sun->SetWorldRotation((-S.SunDir).Rotation());
		Sun->SetIntensity(80000.f * (1.f - 0.985f * FMath::SmoothStep(0.45f, 0.95f, S.CloudCover)));
	}
	if (TrackWin.Z > 0.0)
	{
		// UDinoWorldFx writes its own window earlier in the frame; the test pattern must win.
		if (UMaterialParameterCollection* C = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Materials/MPC_Dino.MPC_Dino")))
		{
			if (UMaterialParameterCollectionInstance* I = GetWorld()->GetParameterCollectionInstance(C)) I->SetVectorParameterValue(TEXT("TrackWin"), FLinearColor(TrackWin.X, TrackWin.Y, TrackWin.Z, 0.f));
		}
	}
	if (bTest && Frame == 30) TestTerrain();
}

void UDinoGroundDev::TestTerrain()
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	TArray<ALandscape*> Lands;
	for (TActorIterator<ALandscape> It(GetWorld()); It; ++It) Lands.Add(*It);
	if (!Lands.Num() || !M.IsLoaded()) { UE_LOG(LogDino, Error, TEXT("TestTerrain: %d landscapes, world data %d"), Lands.Num(), M.IsLoaded()); FPlatformMisc::RequestExitWithStatus(false, 2); return; }
	FRandomStream Rng(4711);
	double Max = 0.0, Sum = 0.0, MaxTrace = 0.0;
	int32 N = 0, NTrace = 0, Miss = 0;
	const double R = M.Half - 200.0;
	for (int32 i = 0; i < 20000; ++i)
	{
		const FVector P(Rng.FRandRange(-R, R), Rng.FRandRange(-R, R), 0.0);
		const double H = M.Height(P.X, P.Y);
		TOptional<float> G;
		for (ALandscape* L : Lands) if (!G.IsSet()) G = L->GetHeightAtLocation(P);
		if (G.IsSet()) { const double E = FMath::Abs(*G - H); Max = FMath::Max(Max, E); Sum += E; ++N; }
		else ++Miss;
		FHitResult Hit;
		if (i < 2000 && GetWorld()->LineTraceSingleByObjectType(Hit, FVector(P.X, P.Y, H + 5000.0), FVector(P.X, P.Y, H - 5000.0), FCollisionObjectQueryParams(ECC_WorldStatic)))
		{
			MaxTrace = FMath::Max(MaxTrace, FMath::Abs(Hit.ImpactPoint.Z - H));
			++NTrace;
		}
	}
	int32 Active = 0, Comps = 0;
	for (ALandscape* L : Lands) for (ULandscapeComponent* C : L->LandscapeComponents) if (C) { ++Comps; Active += C->IsNaniteActive(); }
	const bool bOk = Max <= 2.0 && MaxTrace <= 2.0 && Miss == 0 && NTrace > 1900 && Active == Comps;
	UE_LOG(LogDino, Display, TEXT("TestTerrain %s: %d points, max %.3f cm, mean %.4f cm, %d without height; %d traces, max %.3f cm; Nanite active on %d of %d components"),
		bOk ? TEXT("PASSED") : TEXT("FAILED"), N, Max, N ? Sum / N : 0.0, Miss, NTrace, MaxTrace, Active, Comps);
	FPlatformMisc::RequestExitWithStatus(false, bOk ? 0 : 1);
}
