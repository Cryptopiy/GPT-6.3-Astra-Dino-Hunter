#include "DinoShots.h"
#include "DinoTypes.h"
#include "DinoLaunchParams.h"
#include "DinoEnv.h"
#include "DinoWorldMap.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "ContentStreaming.h"
#include "Dom/JsonObject.h"
#include "Engine/DirectionalLight.h"
#include "Engine/Engine.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/SkeletalMeshActor.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/TextureCube.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UnrealClient.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#include "AssetCompilingManager.h"
#endif

namespace
{
	FVector ReadVec(const TArray<TSharedPtr<FJsonValue>>& A) { return A.Num() >= 3 ? FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()) : FVector::ZeroVector; }
	bool TryVec(const TSharedPtr<FJsonObject>& J, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!J->TryGetArrayField(Key, A) || A->Num() < 3) return false;
		Out = ReadVec(*A);
		return true;
	}
}

bool UDinoShotSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	return !FDinoLaunchParams::Get().Shots.IsEmpty() && Super::ShouldCreateSubsystem(Outer);
}

TStatId UDinoShotSubsystem::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoShotSubsystem, STATGROUP_Tickables); }

void UDinoShotSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	FString File = FDinoLaunchParams::Get().Shots, Text, GameRoot;
	if (!FParse::Value(FCommandLine::Get(), TEXT("-GameRoot="), GameRoot, false)) GameRoot = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT(".."));
	if (FPaths::IsRelative(File)) File = GameRoot / File;
	if (!FFileHelper::LoadFileToString(Text, *File) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root)
	{
		UE_LOG(LogDino, Error, TEXT("Cannot read shots file %s"), *File);
		FPlatformMisc::RequestExitWithStatus(false, 3);
		return;
	}
	for (const TSharedPtr<FJsonValue>& V : Root->GetArrayField(TEXT("shots"))) Shots.Add(V->AsObject());
	OutDir = Root->GetStringField(TEXT("out"));
	if (FPaths::IsRelative(OutDir)) OutDir = GameRoot / OutDir;
	IFileManager::Get().MakeDirectory(*OutDir, true);
	FApp::SetUseFixedTimeStep(true);
	FApp::SetFixedDeltaTime(1.0 / 60.0);
	T0 = FPlatformTime::Seconds();
	Root->TryGetBoolField(TEXT("studio"), bStudio);
	if (bStudio) BuildStudio(Root);
	const TArray<TSharedPtr<FJsonValue>>* Sp = nullptr;
	if (Root->TryGetArrayField(TEXT("spawn"), Sp)) { SpawnThings(*Sp); Spawned.Reset(); }
	Current = -1;
	Stage = 0;
}

TSharedPtr<FJsonObject> UDinoShotSubsystem::Merged(int32 Index) const
{
	TSharedPtr<FJsonObject> M = MakeShared<FJsonObject>();
	const TSharedPtr<FJsonObject>* D = nullptr;
	if (Root->TryGetObjectField(TEXT("defaults"), D)) M->Values = (*D)->Values;
	for (const auto& P : Shots[Index]->Values) M->Values.Add(P.Key, P.Value);
	return M;
}

void UDinoShotSubsystem::BuildStudio(const TSharedPtr<FJsonObject>& J)
{
	// A neutral grey photo studio that matches the light of the Astra model sheets.
	UWorld* W = GetWorld();
	double Sky = 1.0, Key = 1.2;
	J->TryGetNumberField(TEXT("sky"), Sky);
	J->TryGetNumberField(TEXT("key"), Key);
	ASkyLight* SL = W->SpawnActorDeferred<ASkyLight>(ASkyLight::StaticClass(), FTransform::Identity);
	USkyLightComponent* SC = SL->GetLightComponent();
	SC->SetMobility(EComponentMobility::Movable);
	SC->SourceType = SLS_SpecifiedCubemap;
	SC->Cubemap = LoadObject<UTextureCube>(nullptr, TEXT("/Engine/EngineResources/GrayLightTextureCube.GrayLightTextureCube"));
	SC->Intensity = (float)Sky;
	SC->bLowerHemisphereIsBlack = false;
	SL->FinishSpawning(FTransform::Identity);
	ADirectionalLight* DL = W->SpawnActorDeferred<ADirectionalLight>(ADirectionalLight::StaticClass(), FTransform(FRotator(-55.f, -60.f, 0.f)));
	DL->SetMobility(EComponentMobility::Movable);
	DL->GetLightComponent()->SetIntensity((float)Key);
	Cast<UDirectionalLightComponent>(DL->GetLightComponent())->LightSourceAngle = 12.f;
	DL->FinishSpawning(FTransform(FRotator(-55.f, -60.f, 0.f)));
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	const float R = 15000.f;
	const FTransform T[6] = { FTransform(FRotator(0, 0, 0), FVector(0, 0, 0)), FTransform(FRotator(180, 0, 0), FVector(0, 0, R)),
		FTransform(FRotator(90, 0, 0), FVector(R, 0, 0)), FTransform(FRotator(-90, 0, 0), FVector(-R, 0, 0)),
		FTransform(FRotator(0, 0, 90), FVector(0, -R, 0)), FTransform(FRotator(0, 0, -90), FVector(0, R, 0)) };
	for (const FTransform& X : T)
	{
		AStaticMeshActor* A = W->SpawnActor<AStaticMeshActor>(X.GetLocation(), X.Rotator());
		A->SetMobility(EComponentMobility::Movable);
		UStaticMeshComponent* C = A->GetStaticMeshComponent();
		C->SetStaticMesh(Plane);
		C->SetWorldScale3D(FVector(300.f));
		C->bAffectDynamicIndirectLighting = false;
		C->SetCastShadow(false);
		C->MarkRenderStateDirty();
		if (UMaterialInstanceDynamic* M = C->CreateDynamicMaterialInstance(0, Base)) M->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.22f, 0.22f, 0.22f));
	}
}

void UDinoShotSubsystem::SpawnThings(const TArray<TSharedPtr<FJsonValue>>& List)
{
	UWorld* W = GetWorld();
	for (const TSharedPtr<FJsonValue>& V : List)
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		FVector P = FVector::ZeroVector, R = FVector::ZeroVector;
		double Scale = 1.0;
		TryVec(O, TEXT("pos"), P);
		TryVec(O, TEXT("rot"), R);
		O->TryGetNumberField(TEXT("scale"), Scale);
		bool bGround = false;
		if (O->TryGetBoolField(TEXT("ground"), bGround) && bGround) P.Z += FDinoWorldMap::Get().Height(P.X, P.Y);
		const FTransform X(FRotator(R.X, R.Y, R.Z), P, FVector(Scale));
		FString Path;
		AActor* Made = nullptr;
		if (O->TryGetStringField(TEXT("mesh"), Path))
		{
			UObject* Obj = LoadObject<UObject>(nullptr, *Path);
			if (UStaticMesh* SM = Cast<UStaticMesh>(Obj))
			{
				AStaticMeshActor* A = W->SpawnActor<AStaticMeshActor>(P, X.Rotator());
				A->SetMobility(EComponentMobility::Movable);
				A->GetStaticMeshComponent()->SetStaticMesh(SM);
				A->SetActorScale3D(FVector(Scale));
				Made = A;
			}
			else if (USkeletalMesh* SK = Cast<USkeletalMesh>(Obj))
			{
				ASkeletalMeshActor* A = W->SpawnActor<ASkeletalMeshActor>(P, X.Rotator());
				A->GetSkeletalMeshComponent()->SetSkeletalMesh(SK);
				A->SetActorScale3D(FVector(Scale));
				Made = A;
			}
			else UE_LOG(LogDino, Error, TEXT("Shots: no mesh %s"), *Path);
		}
		else if (O->TryGetStringField(TEXT("class"), Path))
		{
			if (UClass* C = LoadClass<AActor>(nullptr, *Path)) Made = W->SpawnActor<AActor>(C, X);
			else UE_LOG(LogDino, Error, TEXT("Shots: no class %s"), *Path);
		}
		if (!Made) continue;
		FString Mat;
		if (O->TryGetStringField(TEXT("material"), Mat))
		{
			if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *Mat))
			{
				if (UMeshComponent* MC = Made->FindComponentByClass<UMeshComponent>()) for (int32 i = 0; i < MC->GetNumMaterials(); ++i) MC->SetMaterial(i, M);
			}
		}
		const TSharedPtr<FJsonObject>* Props = nullptr;
		if (O->TryGetObjectField(TEXT("props"), Props))
		{
			for (const auto& KV : (*Props)->Values)
			{
				const FString Key(KV.Key);
				if (FProperty* Prop = Made->GetClass()->FindPropertyByName(FName(*Key))) Prop->ImportText_InContainer(*KV.Value->AsString(), Made, Made, PPF_None);
				else UE_LOG(LogDino, Error, TEXT("Shots: no property %s"), *Key);
			}
		}
		Spawned.Add(Made);
	}
}

void UDinoShotSubsystem::Begin(int32 Index)
{
	Current = Index;
	Frame = 0;
	RepeatDone = 0;
	const TSharedPtr<FJsonObject> J = Merged(Index);
	UWorld* W = GetWorld();
	double D = 0;
	Warm = J->TryGetNumberField(TEXT("warm"), D) ? (int32)D : 60;
	Repeat = J->TryGetNumberField(TEXT("repeat"), D) ? FMath::Max(1, (int32)D) : 1;
	RepeatEvery = J->TryGetNumberField(TEXT("every"), D) ? FMath::Max(1, (int32)D) : 6;

	if (UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(W); Env && !bStudio)
	{
		EDinoWeather We = EDinoWeather::Clear;
		EDinoSeason Se = EDinoSeason::Summer;
		FString S;
		if (J->TryGetStringField(TEXT("weather"), S)) Dino::Parse(S, We);
		if (J->TryGetStringField(TEXT("season"), S)) Dino::Parse(S, Se);
		const float Hour = J->TryGetNumberField(TEXT("hour"), D) ? (float)D : 10.f;
		const int32 Seed = J->TryGetNumberField(TEXT("seed"), D) ? (int32)D : 1;
		Env->bFreezeTime = true;
		Env->bAutoWeather = false;
		Env->SetNow(Hour, We, Se, Seed);
	}
	const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	bool bKeep = false;
	J->TryGetBoolField(TEXT("keep"), bKeep);
	if (!bKeep)
	{
		for (AActor* X : Spawned) if (X) X->Destroy();
		Spawned.Reset();
	}
	if (Shots[Index]->TryGetArrayField(TEXT("spawn"), A)) SpawnThings(*A);

	FVector P = FVector(-500, 0, 170), R = FVector::ZeroVector;
	float Fov = 62.f;
	FString View;
	if (J->TryGetStringField(TEXT("view"), View))
	{
		if (const FDinoWorldMap::FViewpoint* V = FDinoWorldMap::Get().FindView(FName(*View)))
		{
			P = V->Pos;
			R = FVector(V->Rot.Pitch, V->Rot.Yaw, V->Rot.Roll);
			Fov = V->Fov;
		}
		else UE_LOG(LogDino, Error, TEXT("Shots: no viewpoint %s"), *View);
	}
	TryVec(J, TEXT("pos"), P);
	TryVec(J, TEXT("rot"), R);
	double Eye = 0;
	if (J->TryGetNumberField(TEXT("eye"), Eye)) P.Z = FDinoWorldMap::Get().Height(P.X, P.Y) + Eye;   // height above ground
	FVector Look;
	FRotator Rot(R.X, R.Y, R.Z);
	const bool bLook = TryVec(J, TEXT("look"), Look);
	if (bLook && J->TryGetNumberField(TEXT("lookEye"), Eye)) Look.Z = FDinoWorldMap::Get().Height(Look.X, Look.Y) + Eye;   // height above ground
	if (bLook) Rot = (Look - P).Rotation();
	if (J->TryGetNumberField(TEXT("fov"), D)) Fov = (float)D;
	if (!Camera) Camera = W->SpawnActor<ACameraActor>(P, Rot);
	Camera->SetActorLocationAndRotation(P, Rot, false, nullptr, ETeleportType::TeleportPhysics);
	Camera->GetCameraComponent()->SetConstraintAspectRatio(false);
	Camera->GetCameraComponent()->SetFieldOfView(Fov);
	if (APlayerController* PC = W->GetFirstPlayerController())
	{
		PC->SetViewTarget(Camera);
		if (PC->PlayerCameraManager) PC->PlayerCameraManager->SetGameCameraCutThisFrame();
		if (PC->GetPawn()) PC->GetPawn()->SetActorHiddenInGame(true);
	}
	if (J->TryGetArrayField(TEXT("exec"), A))
	{
		for (const TSharedPtr<FJsonValue>& V : *A) GEngine->Exec(W, *V->AsString());
	}
}

void UDinoShotSubsystem::Tick(float Dt)
{
	if (!Root) return;
	if (Stage == 0)
	{
		// Let the world build itself and every shader finish before the first picture.
		if (++Frame < 10) return;
#if WITH_EDITOR
		FAssetCompilingManager::Get().FinishAllCompilation();
		if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
#endif
		Stage = 1;
		if (Shots.Num()) Begin(0);
		return;
	}
	if (Current < 0 || Current >= Shots.Num()) return;
	++Frame;
	if (Frame == 4 || Frame == Warm / 2)
	{
#if WITH_EDITOR
		FAssetCompilingManager::Get().FinishAllCompilation();
		if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
#endif
		IStreamingManager::Get().StreamAllResources(3.f);
	}
	if (!Pending.IsEmpty())
	{
		if (IFileManager::Get().FileExists(*Pending) || Frame > Warm + 400)
		{
			UE_LOG(LogDino, Display, TEXT("shot %s (%.1f s since start)"), *FPaths::GetCleanFilename(Pending), FPlatformTime::Seconds() - T0);
			Pending.Empty();
			if (++RepeatDone < Repeat) { Frame = Warm - RepeatEvery; return; }
			if (Current + 1 < Shots.Num()) Begin(Current + 1);
			else
			{
				Root.Reset();
				UE_LOG(LogDino, Display, TEXT("all shots done"));
				FPlatformMisc::RequestExitWithStatus(false, 0);
			}
		}
		return;
	}
	if (Frame >= Warm)
	{
		const FString Name = Merged(Current)->GetStringField(TEXT("name"));
		Pending = OutDir / (Repeat > 1 ? FString::Printf(TEXT("%s_%03d.png"), *Name, RepeatDone) : Name + TEXT(".png"));
		IFileManager::Get().Delete(*Pending, false, true, true);
		FScreenshotRequest::RequestScreenshot(Pending, false, false);
	}
}
