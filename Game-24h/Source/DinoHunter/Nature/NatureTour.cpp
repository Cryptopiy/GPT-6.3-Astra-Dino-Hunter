#include "Nature/NatureTour.h"
#include "Nature/NatureSubsystem.h"
#include "Nature/NatureDirector.h"
#include "Capture/DinoCapture.h"
#include "Capture/DinoSceneParams.h"
#include "Game/DinoPlaces.h"
#include "DinoHunterModule.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "RHI.h"
#include "DynamicRHI.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/UObjectIterator.h"

#if !UE_BUILD_SHIPPING
static TMap<FString, float> GNatTune;
float NatTune(const TCHAR* Name, float Default)
{
	if (GNatTune.IsEmpty()) return Default;
	const float* V = GNatTune.Find(Name); return V ? *V : Default;
}
static FAutoConsoleCommand CNatTune(TEXT("dino.Tune"), TEXT("dino.Tune Name Value: change a knob of the look, dino.Tune Name: back to the default, dino.Tune: all back"),
	FConsoleCommandWithArgsDelegate::CreateLambda([](const TArray<FString>& A) {
		if (!A.Num()) GNatTune.Empty(); else if (A.Num() == 1) GNatTune.Remove(A[0]); else GNatTune.Add(A[0], FCString::Atof(*A[1])); }));
/** dino.CompFlag <text in the mesh name> <df|gi|shadow> 0|1 : test of what a group of meshes does to the light */
static FAutoConsoleCommandWithWorldAndArgs CCompFlag(TEXT("dino.CompFlag"), TEXT("dino.CompFlag SM_Fir df 0"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
	if (A.Num() < 3) return; const bool b = FCString::Atoi(*A[2]) != 0; int32 N = 0;
	for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
		if (It->GetWorld() == W && It->GetStaticMesh() && It->GetStaticMesh()->GetName().Contains(A[0]))
		{
			if (A[1] == TEXT("df")) It->bAffectDistanceFieldLighting = b; else if (A[1] == TEXT("gi")) It->bAffectDynamicIndirectLighting = b; else It->SetCastShadow(b);
			It->MarkRenderStateDirty(); ++N;
		}
	UE_LOG(LogDino, Display, TEXT("[Tour] %s %s=%d on %d components"), *A[0], *A[1], b, N); }));
#endif

bool UNatureTour::ShouldCreateSubsystem(UObject* Outer) const
{
#if UE_BUILD_SHIPPING
	return false;
#else
	const UWorld* W = Cast<UWorld>(Outer); FString F;
	return W && W->IsGameWorld() && FParse::Value(FCommandLine::Get(), TEXT("-LookTour="), F) && Super::ShouldCreateSubsystem(Outer);
#endif
}

void UNatureTour::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	FString F, S; FParse::Value(FCommandLine::Get(), TEXT("-LookTour="), F);
	TSharedPtr<FJsonObject> J;
	if (FFileHelper::LoadFileToString(S, *F) && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(S), J) && J) Steps = J->GetArrayField(TEXT("shots"));
	UE_LOG(LogDino, Display, TEXT("[Tour] %s: %d shots"), *F, Steps.Num());
}

void UNatureTour::Begin(int32 I)
{
	UWorld* W = GetWorld(); UNatureSubsystem* N = UNatureSubsystem::Get(W); APlayerController* PC = W->GetFirstPlayerController();
	const TSharedPtr<FJsonObject> O = Steps[I]->AsObject(); if (!O || !N || !PC) return;
	FString S; double V; const TArray<TSharedPtr<FJsonValue>>* A;
	if (O->TryGetStringField(TEXT("season"), S)) { const int64 E = StaticEnum<EDinoSeason>()->GetValueByNameString(S); N->SetSeason(E != INDEX_NONE ? UNatureSubsystem::SeasonCentre((EDinoSeason)E) : FCString::Atof(*S)); }
	if (O->TryGetNumberField(TEXT("hour"), V)) N->SetHour((float)V);
	if (O->TryGetStringField(TEXT("weather"), S)) { const int64 E = StaticEnum<EDinoWeather>()->GetValueByNameString(S); if (E != INDEX_NONE) N->SetWeather((EDinoWeather)E, 0.f); }
	FVector P = FVector::ZeroVector; FRotator R = FRotator::ZeroRotator; float Fov = 75.f; bool bCam = false;
	if (O->TryGetStringField(TEXT("place"), S))
		for (int32 E = 0; E < 12; ++E) if (S == LexToString((EDinoPlace)E))
		{
			const FDinoPlaceSpot Q = FDinoPlaces::Spot((EDinoPlace)E);
			P = FVector(Q.Feet.X, Q.Feet.Y, FDinoPlaces::GroundZ(W, FVector2D(Q.Feet)) + 162.f); R = FRotator(Q.Pitch, Q.Yaw, 0); if (Q.ViewFov > 1) Fov = Q.ViewFov; bCam = true; break;
		}
	if (O->TryGetArrayField(TEXT("pos"), A) && A->Num() == 3) { P = FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), 0) * 100.; P.Z = FDinoPlaces::GroundZ(W, FVector2D(P)) + (*A)[2]->AsNumber() * 100.; bCam = true; } // metres, height above the ground
	if (O->TryGetArrayField(TEXT("rot"), A) && A->Num() >= 2) R = FRotator((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), 0);
	if (O->TryGetNumberField(TEXT("fov"), V)) Fov = (float)V;
	if (bCam)
	{
		if (!Camera) { FActorSpawnParameters Sp; Sp.ObjectFlags |= RF_Transient; Camera = W->SpawnActor<ACameraActor>(P, R, Sp); Camera->GetCameraComponent()->bConstrainAspectRatio = false; }
		Camera->SetActorLocationAndRotation(P, R); Camera->GetCameraComponent()->SetFieldOfView(Fov); bOwnCamera = true;
		PC->SetViewTarget(Camera); if (APawn* Pw = PC->GetPawn()) Pw->SetActorHiddenInGame(true);
		if (PC->PlayerCameraManager) PC->PlayerCameraManager->SetGameCameraCutThisFrame();
	}
	if (O->TryGetArrayField(TEXT("cmd"), A)) for (const TSharedPtr<FJsonValue>& C : *A) GEngine->Exec(W, *C->AsString());
	O->TryGetStringField(TEXT("name"), S);
	UE_LOG(LogDino, Display, TEXT("[Tour] %d %s: canopy %.2f, sun %.1f, mist %.2f"), I, *S, N->GetCanopy(bCam ? P : N->CameraLocation()), N->GetSunElevation(), N->GetMistAmount());
}

void UNatureTour::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!Steps.Num() || !FDinoCapture::IsCapturing()) return;
	const FDinoSceneParams& Q = FDinoSceneParams::Get(); const double Every = FMath::Max(1., double(Q.ShotEvery) * Q.FPS); const int64 F = FDinoCapture::Frame();
	if (UNatureSubsystem* N = UNatureSubsystem::Get(this); N && Now >= 0) N->SetTimeScale(0);
	const int32 I = FMath::Min(F <= 0 ? 0 : (int32)FMath::CeilToInt(F / Every - 1e-6), Steps.Num() - 1);
	const double T = FPlatformTime::Seconds();
	if (I != Now)
	{
		if (GpuNum) UE_LOG(LogDino, Display, TEXT("[Tour] %d gpu %.2f ms, frame %.2f ms (%d frames)"), Now, GpuSum / GpuNum, CpuSum / GpuNum * 1000, GpuNum);
		GpuSum = CpuSum = 0; GpuNum = 0; Now = I; Begin(I);
	}
	else if (F > 0 && FMath::Fmod(F - 1., Every) > Every * 0.6) { GpuSum += FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0)); CpuSum += T - LastT; ++GpuNum; }
	LastT = T;
	if (bOwnCamera) if (APlayerController* PC = GetWorld()->GetFirstPlayerController()) if (Camera && PC->GetViewTarget() != Camera) PC->SetViewTarget(Camera);
}
