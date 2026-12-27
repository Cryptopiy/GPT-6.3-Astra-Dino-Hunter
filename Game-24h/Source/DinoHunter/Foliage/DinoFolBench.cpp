#include "Foliage/DinoFolBench.h"
#include "DinoHunterModule.h"
#include "Foliage/DinoForest.h"
#include "Engine/World.h"
#include "Engine/StaticMesh.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/InstancedSkinnedMeshComponent.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "Serialization/JsonSerializer.h"
#include "UnrealClient.h"
#include "DynamicWindData.h"
#include "DynamicWindParameters.h"
#include "Materials/MaterialInterface.h"
#include "HAL/PlatformMemory.h"
#include "RHI.h"
#include "RHIStats.h"
#include "Misc/OutputDeviceRedirector.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#include "AssetCompilingManager.h"
#endif

bool UDinoFolBench::ShouldCreateSubsystem(UObject* Outer) const
{
	FString F;
	const UWorld* W = Cast<UWorld>(Outer);
	return W && W->IsGameWorld() && FParse::Value(FCommandLine::Get(), TEXT("-FolBench="), F) && Super::ShouldCreateSubsystem(Outer);
}

static double Num(const TSharedPtr<FJsonObject>& O, const TCHAR* K, double D) { double V = D; if (O.IsValid()) O->TryGetNumberField(FString(K), V); return V; }
static bool Bool(const TSharedPtr<FJsonObject>& O, const TCHAR* K, bool D) { bool V = D; if (O.IsValid()) O->TryGetBoolField(FString(K), V); return V; }
static FString Str(const TSharedPtr<FJsonObject>& O, const TCHAR* K, const TCHAR* D = TEXT("")) { FString V = D; if (O.IsValid()) O->TryGetStringField(FString(K), V); return V; }
static TArray<double> Arr(const TSharedPtr<FJsonObject>& O, const TCHAR* K)
{
	TArray<double> R; const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	if (O.IsValid() && O->TryGetArrayField(FString(K), A)) for (auto& V : *A) R.Add(V->AsNumber());
	return R;
}

void UDinoFolBench::OnWorldBeginPlay(UWorld& World)
{
	Super::OnWorldBeginPlay(World);
	FString F, S; FParse::Value(FCommandLine::Get(), TEXT("-FolBench="), F);
	if (!FFileHelper::LoadFileToString(S, *F) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(S), Root) || !Root.IsValid())
	{
		UE_LOG(LogDino, Error, TEXT("FolBench: cannot read %s"), *F); FPlatformMisc::RequestExit(false); return;
	}
	OutDir = Str(Root, TEXT("out"));
	IFileManager::Get().MakeDirectory(*OutDir, true);
	BuildScene();
	State = 1; Boot = FPlatformTime::Seconds();
}

void UDinoFolBench::BuildScene()
{
	UWorld* W = GetWorld();
	const double T0 = FPlatformTime::Seconds();
	SetCVars(Root->HasField(TEXT("cvars")) ? Root->GetObjectField(TEXT("cvars")) : nullptr, nullptr);
	Holder = W->SpawnActor<AActor>();
	USceneComponent* R = NewObject<USceneComponent>(Holder); Holder->SetRootComponent(R); R->RegisterComponent();
	// ground
	if (UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, *Str(Root, TEXT("ground"), TEXT("/Engine/BasicShapes/Plane.Plane"))))
	{
		UStaticMeshComponent* G = NewObject<UStaticMeshComponent>(Holder); G->SetStaticMesh(Plane);
		G->SetWorldScale3D(FVector(8000, 8000, 1)); G->SetMobility(EComponentMobility::Static);
		if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *Str(Root, TEXT("ground_material")))) G->SetMaterial(0, M);
		G->AttachToComponent(R, FAttachmentTransformRules::KeepWorldTransform); G->RegisterComponent();
	}
	const TArray<double> SA = Arr(Root, TEXT("sun")); if (SA.Num() >= 2) SunRot = FRotator(SA[0], SA[1], 0);
	Sun = W->SpawnActor<ADirectionalLight>(FVector::ZeroVector, SunRot);
	UDirectionalLightComponent* DL = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
	Sun->SetMobility(EComponentMobility::Movable);
	DL->SetIntensity(Num(Root, TEXT("sun_lux"), 75000)); DL->SetAtmosphereSunLight(true); DL->SetVolumetricScatteringIntensity(1); DL->bUseTemperature = false;
	DL->MarkRenderStateDirty();
	AActor* SkyA = W->SpawnActor<AActor>(); USkyAtmosphereComponent* SAc = NewObject<USkyAtmosphereComponent>(SkyA); SkyA->SetRootComponent(SAc); SAc->RegisterComponent();
	ASkyLight* SL = W->SpawnActor<ASkyLight>(); SL->GetLightComponent()->SetMobility(EComponentMobility::Movable);
	SL->GetLightComponent()->bRealTimeCapture = true; SL->GetLightComponent()->SetIntensity(1); SL->GetLightComponent()->MarkRenderStateDirty();
	AExponentialHeightFog* Fog = W->SpawnActor<AExponentialHeightFog>();
	Fog->GetComponent()->SetFogDensity(Num(Root, TEXT("fog"), 0.012)); Fog->GetComponent()->SetVolumetricFog(true); Fog->GetComponent()->SetVolumetricFogDistance(12000);
	Fog->GetComponent()->SetFogInscatteringColor(FLinearColor::Black);
	APostProcessVolume* PP = W->SpawnActor<APostProcessVolume>(); PP->bUnbound = true;
	PP->Settings.bOverride_AutoExposureMinBrightness = PP->Settings.bOverride_AutoExposureMaxBrightness = true;
	PP->Settings.AutoExposureMinBrightness = Num(Root, TEXT("ev_min"), 8); PP->Settings.AutoExposureMaxBrightness = Num(Root, TEXT("ev_max"), 13);

	for (auto& V : Root->GetArrayField(TEXT("types"))) SpawnType(V->AsObject());

	const FString FF = Str(Root, TEXT("forest"));
	if (!FF.IsEmpty())
	{
		ADinoForest* Fo = W->SpawnActor<ADinoForest>(); Fo->DetailScale = Num(Root, TEXT("detail_scale"), 1); Forest = Fo;
		const double M0 = FPlatformMemory::GetStats().UsedPhysical / 1e6, B0 = FPlatformTime::Seconds(); Fo->LoadList(FF);
		UE_LOG(LogDino, Display, TEXT("FolBench: forest loaded in %.2f s, +%.0f MB RAM"), FPlatformTime::Seconds() - B0, FPlatformMemory::GetStats().UsedPhysical / 1e6 - M0);
		FRandomStream Rnd(7); const double E = Num(Root, TEXT("query_extent"), 100000);
		auto Pt = [&](double Z) { return FVector(Rnd.FRandRange(-E, E), Rnd.FRandRange(-E, E), Z); };
		TArray<FDinoTrunk> L; int64 Sum = 0; int32 Hits = 0; double Cov = 0; FDinoTrunk H; constexpr int32 K = 10000;
		double A = FPlatformTime::Seconds(); for (int32 I = 0; I < K; ++I) { Fo->TrunksInRadius(Pt(0), 1000, L); Sum += L.Num(); }
		double B = FPlatformTime::Seconds(); for (int32 I = 0; I < K; ++I) { const FVector P = Pt(150); Hits += Fo->FirstTrunkHit(P, P + FRotator(0, Rnd.FRand() * 360, 0).Vector() * 30000, H) ? 1 : 0; }
		double C = FPlatformTime::Seconds(); for (int32 I = 0; I < K; ++I) { const FVector P = Pt(170); Cov += Fo->CoverAlong(P, P + FRotator(0, Rnd.FRand() * 360, 0).Vector() * 10000); }
		double D = FPlatformTime::Seconds();
		UE_LOG(LogDino, Display, TEXT("FolBench: queries, microseconds each: trunks in 10 m %.2f (mean %.1f), first hit 300 m %.2f (%.0f %% hit), cover 100 m %.2f (mean depth %.2f)"), (B - A) * 1e6 / K, double(Sum) / K, (C - B) * 1e6 / K, Hits * 100. / K, (D - C) * 1e6 / K, Cov / K);
	}
	Cam = W->SpawnActor<ACameraActor>(); if (Forest) CastChecked<ADinoForest>(Forest)->RegisterMover(Cam); Cam->GetCameraComponent()->SetConstraintAspectRatio(false); Cam->GetCameraComponent()->SetFieldOfView(Num(Root, TEXT("fov"), 80));
	// DynamicWindSubsystem.h includes an Internal header of the plugin, so the call goes through reflection
	UClass* WC = FindObject<UClass>(nullptr, TEXT("/Script/DynamicWind.DynamicWindSubsystem"));
	if (UWorldSubsystem* WS = WC ? Cast<UWorldSubsystem>(W->GetSubsystemBase(WC)) : nullptr)
	{
		FDynamicWindParameters P; P.WindSpeed = Num(Root, TEXT("wind"), 25); P.WindDirection = FVector(0.8, 0.6, 0); P.WindAmplitude = 1;
		P.WindTexture = LoadObject<UTexture>(nullptr, TEXT("/ProceduralVegetationEditor/SampleAssets/Materials/MaterialFunctions/Textures/T_WindNoise.T_WindNoise"));
		if (P.WindTexture) Keep.Add(P.WindTexture);
		struct { FDynamicWindParameters Parameters; } Args{ P }; WS->ProcessEvent(WS->FindFunctionChecked(TEXT("UpdateWindParameters")), &Args);
	}
	UE_LOG(LogDino, Display, TEXT("FolBench: scene built in %.2f s"), FPlatformTime::Seconds() - T0);
}

void UDinoFolBench::SpawnType(const TSharedPtr<FJsonObject>& Ty)
{
	const FString Name = Str(Ty, TEXT("name")), Path = Str(Ty, TEXT("mesh"));
	UObject* Mesh = LoadObject<UObject>(nullptr, *Path);
	if (!Mesh) { UE_LOG(LogDino, Error, TEXT("FolBench: no mesh %s"), *Path); return; }
	const double Grid = Num(Ty, TEXT("grid"), 800), R0 = Num(Ty, TEXT("rmin"), 0), R1 = Num(Ty, TEXT("rmax"), 40000);
	const double S0 = Num(Ty, TEXT("smin"), 1), S1 = Num(Ty, TEXT("smax"), 1), Cell = Num(Ty, TEXT("cell"), 12800), Jit = Num(Ty, TEXT("jitter"), 0.8), Clear = Num(Ty, TEXT("clear"), 0);
	const TArray<double> C = Arr(Ty, TEXT("center")); const FVector2D Ctr(C.Num() > 1 ? C[0] : 0, C.Num() > 1 ? C[1] : 0);
	FRandomStream Rs((int32)Num(Ty, TEXT("seed"), 1));
	TMap<FIntPoint, TArray<FTransform>> Cells; int32 N = 0;
	const int32 G = FMath::CeilToInt(R1 / Grid);
	for (int32 I = -G; I <= G; ++I) for (int32 J = -G; J <= G; ++J)
	{
		const FVector2D P((I + (Rs.FRand() - 0.5) * Jit) * Grid, (J + (Rs.FRand() - 0.5) * Jit) * Grid);
		const double Yaw = Rs.FRand() * 360, S = FMath::Lerp(S0, S1, (double)Rs.FRand());
		const double D = P.Size(); if (D < R0 || D > R1) continue;
		const FVector2D Q = P + Ctr; if (Q.Size() < Clear) continue;
		Cells.FindOrAdd(FIntPoint(FMath::FloorToInt(Q.X / Cell), FMath::FloorToInt(Q.Y / Cell))).Add(FTransform(FRotator(0, Yaw, 0), FVector(Q, 0), FVector(S))); ++N;
	}
	TArray<UMaterialInterface*> Mats; const TArray<TSharedPtr<FJsonValue>>* MA = nullptr;
	if (Ty->TryGetArrayField(TEXT("materials"), MA)) for (auto& V : *MA) Mats.Add(V->AsString().IsEmpty() ? nullptr : LoadObject<UMaterialInterface>(nullptr, *V->AsString()));
	auto& List = Comps.FindOrAdd(Name);
	UDynamicWindData* Wind = nullptr;
	if (Bool(Ty, TEXT("wind"), false)) { Wind = NewObject<UDynamicWindData>(Holder); Keep.Add(Wind); }
	for (auto& KV : Cells)
	{
		UPrimitiveComponent* PC = nullptr;
		if (UStaticMesh* SM = Cast<UStaticMesh>(Mesh))
		{
			UInstancedStaticMeshComponent* I = NewObject<UInstancedStaticMeshComponent>(Holder); I->SetStaticMesh(SM); PC = I;
			if (const int32 WD = (int32)Num(Ty, TEXT("wpo_dist"), 0)) I->SetWorldPositionOffsetDisableDistance(WD);
			I->bEvaluateWorldPositionOffset = Bool(Ty, TEXT("wpo"), true);
			I->bAffectDistanceFieldLighting = Bool(Ty, TEXT("df"), true);
			const int32 CE = (int32)Num(Ty, TEXT("cull"), 0); if (CE) I->SetCullDistances(CE * 0.85, CE);
			I->SetCollisionEnabled(ECollisionEnabled::NoCollision); I->AddInstances(KV.Value, false, true, false);
			I->SetMobility(EComponentMobility::Static);
		}
		else if (USkeletalMesh* SK = Cast<USkeletalMesh>(Mesh))
		{
			UInstancedSkinnedMeshComponent* I = NewObject<UInstancedSkinnedMeshComponent>(Holder); I->SetSkinnedAssetAndUpdate(SK); PC = I;
			I->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			if (Wind) I->SetTransformProvider(Wind);
			I->SetAnimationMinScreenSize(Num(Ty, TEXT("minscreen"), 0));
			const int32 CE = (int32)Num(Ty, TEXT("cull"), 0); if (CE) I->SetCullDistances(CE * 0.85, CE);
			TArray<int32> Ai; Ai.SetNumZeroed(KV.Value.Num()); I->AddInstances(KV.Value, Ai, false, true);
			I->SetMobility(EComponentMobility::Static);
		}
		else return;
		for (int32 M = 0; M < Mats.Num(); ++M) if (Mats[M]) PC->SetMaterial(M, Mats[M]);
		PC->SetCastShadow(Bool(Ty, TEXT("shadow"), true));
		if (Bool(Ty, TEXT("shadow_only"), false)) { PC->SetRenderInMainPass(false); PC->SetRenderInDepthPass(false); PC->SetCastHiddenShadow(true); PC->SetHiddenInGame(true); }
		PC->bAffectDynamicIndirectLighting = Bool(Ty, TEXT("gi"), true);
		const FString Inv = Str(Ty, TEXT("invalidate"));
		if (Inv == TEXT("rigid")) PC->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid;
		if (Inv == TEXT("static")) PC->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Static;
		if (Inv == TEXT("always")) PC->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Always;
		PC->AttachToComponent(Holder->GetRootComponent(), FAttachmentTransformRules::KeepWorldTransform); PC->RegisterComponent();
		List.Add(PC);
	}
	UE_LOG(LogDino, Display, TEXT("FolBench: %s: %d instances in %d components"), *Name, N, Cells.Num());
}

void UDinoFolBench::SetCVars(const TSharedPtr<FJsonObject>& O, TMap<FString, FString>* Saved)
{
	if (!O.IsValid()) return;
	for (auto& KV : O->Values)
	{
		const FString K(KV.Key.Len(), *KV.Key), V = KV.Value->AsString();
		IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(*K);
		if (!C) { UE_LOG(LogDino, Warning, TEXT("FolBench: no cvar %s"), *K); GEngine->Exec(GetWorld(), *(K + TEXT(" ") + V)); continue; }
		if (Saved && !Saved->Contains(K)) Saved->Add(K, C->GetString());
		C->Set(*V, ECVF_SetByConsole);
		if (C->GetString() != V && !FMath::IsNearlyEqual(FCString::Atof(*C->GetString()), FCString::Atof(*V), 0.001f)) UE_LOG(LogDino, Warning, TEXT("FolBench: cvar %s stayed %s"), *K, *C->GetString());
	}
}

void UDinoFolBench::BeginRun()
{
	const TSharedPtr<FJsonObject> O = Root->GetArrayField(TEXT("runs"))[Run]->AsObject();
	for (auto& KV : SavedCVars) if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(*KV.Key)) C->Set(*KV.Value, ECVF_SetByConsole);
	SavedCVars.Reset();
	SetCVars(O->HasField(TEXT("cvars")) ? O->GetObjectField(TEXT("cvars")) : nullptr, &SavedCVars);
	TSet<FString> Show; const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	const bool bAll = !O->TryGetArrayField(TEXT("show"), A); if (!bAll) for (auto& V : *A) Show.Add(V->AsString());
	for (auto& KV : Comps) for (auto& C : KV.Value) if (C.IsValid()) { const bool B = bAll || Show.Contains(KV.Key); if (C->IsVisible() != B) C->SetVisibility(B); }
	TArray<double> C = Arr(O, TEXT("cam")); if (C.Num() < 5) C = Arr(Root, TEXT("cam"));
	CamStart = FVector(C[0], C[1], C[2]); CamRot = FRotator(C[3], C[4], 0);
	const TArray<double> M = Arr(O, TEXT("move")); CamVel = M.Num() > 1 ? FVector(M[0], M[1], 0) : FVector::ZeroVector; YawRate = M.Num() > 2 ? M[2] : 0;
	SunRate = Num(O, TEXT("sun_rate"), 0); SunStep = Num(O, TEXT("sun_step"), 0); SunAcc = 0; Sun->SetActorRotation(SunRot);
	const FString St = Str(O, TEXT("state")); if (Forest && !St.IsEmpty()) { const double B = FPlatformTime::Seconds(); CastChecked<ADinoForest>(Forest)->SetState(FName(*St), (int32)Num(O, TEXT("state_per_frame"), 0)); UE_LOG(LogDino, Display, TEXT("FolBench: state %s took %.1f ms on the game thread"), *St, (FPlatformTime::Seconds() - B) * 1000); }
	if (Forest) CastChecked<ADinoForest>(Forest)->SetWindInShadows(Bool(O, TEXT("shadow_wind"), false));
	Warm = Num(O, TEXT("warm"), 4); WantFrames = (int32)Num(O, TEXT("frames"), 200); T = 0; Frames = 0; State = 2;
	Cam->SetActorLocationAndRotation(CamStart, CamRot);
}

void UDinoFolBench::EndRun()
{
	const TSharedPtr<FJsonObject> O = Root->GetArrayField(TEXT("runs"))[Run]->AsObject();
	if (Forest) UE_LOG(LogDino, Display, TEXT("FolBench: %s"), *CastChecked<ADinoForest>(Forest)->Describe());
	UE_LOG(LogDino, Display, TEXT("FolBench: run %s done, RAM %.1f GB"), *Str(O, TEXT("name")), FPlatformMemory::GetStats().UsedPhysical / 1e9);
}

void UDinoFolBench::Tick(float Dt)
{
	Super::Tick(Dt);
	if (State == 0) return;
	if (APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0)) { if (PC->GetViewTarget() != Cam) PC->SetViewTarget(Cam); }
	const auto& Runs = Root->GetArrayField(TEXT("runs"));
	if (State == 1)
	{
		int32 Left = 0;
#if WITH_EDITOR
		Left = (GShaderCompilingManager ? GShaderCompilingManager->GetNumRemainingJobs() : 0) + FAssetCompilingManager::Get().GetNumRemainingAssets();
#endif
		if (Cam) { const TArray<double> C = Arr(Root, TEXT("cam")); Cam->SetActorLocationAndRotation(FVector(C[0], C[1], C[2]), FRotator(C[3], C[4], 0)); }
		Quiet = Left == 0 ? Quiet + 1 : 0;
		if (Quiet > 200 && FPlatformTime::Seconds() - Boot > 6) { UE_LOG(LogDino, Display, TEXT("FolBench: ready after %.0f s"), FPlatformTime::Seconds() - Boot); Run = 0; BeginRun(); }
		return;
	}
	if (State == 2 || State == 3)
	{
		T += Dt;
		Cam->SetActorLocationAndRotation(CamStart + CamVel * T, CamRot + FRotator(0, YawRate * T, 0));
		if (SunRate != 0)
		{
			SunAcc += SunRate * Dt;
			if (SunStep <= 0 || FMath::Abs(SunAcc) >= SunStep) { FRotator Q = Sun->GetActorRotation(); Q.Yaw += SunAcc; SunAcc = 0; Sun->SetActorRotation(Q); }
		}
		const TSharedPtr<FJsonObject> O = Runs[Run]->AsObject();
		if (State == 2 && T > Warm)
		{
			State = 3; Frames = 0;
			FCsvProfiler::Get()->BeginCapture(-1, OutDir, Str(O, TEXT("name")) + TEXT(".csv"));
		}
		else if (State == 3 && ++Frames >= WantFrames)
		{
			FCsvProfiler::Get()->EndCapture();
			if (Bool(O, TEXT("shot"), false)) FScreenshotRequest::RequestScreenshot(FPaths::Combine(OutDir, Str(O, TEXT("name")) + TEXT(".png")), false, false);
			const FString X = Str(O, TEXT("exec")); if (!X.IsEmpty()) GEngine->Exec(GetWorld(), *X);
			State = 4; Frames = 0;
		}
		return;
	}
	if (State == 4 && ++Frames > 12)
	{
		EndRun();
		if (++Run < Runs.Num()) BeginRun();
		else { State = 0; UE_LOG(LogDino, Display, TEXT("FolBench: finished")); GLog->Flush(); FPlatformMisc::RequestExit(false); }
	}
}
