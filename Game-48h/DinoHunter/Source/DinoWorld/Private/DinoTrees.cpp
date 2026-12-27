#include "DinoTrees.h"
#include "DinoTypes.h"
#include "DinoEnv.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedSkinnedMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "DynamicWindData.h"
#include "DynamicWindParameters.h"
#include "DynamicWindSubsystem.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

TStatId UDinoTreeWindSubsystem::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoTreeWindSubsystem, STATGROUP_Tickables); }

void UDinoTreeWindSubsystem::Tick(float Dt)
{
	UWorld* W = GetWorld();
	if (!bTried)
	{
		bTried = true;
		WindTexture = LoadObject<UTexture>(nullptr, TEXT("/Game/Foliage/Trees/T_WindNoise.T_WindNoise"), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!WindTexture) UE_LOG(LogDino, Error, TEXT("Trees: no wind texture, run the import of Assets/trees"));
	}
	const FDinoEnvState& S = UDinoEnvSubsystem::State(W);
	if (UDynamicWindSubsystem* D = W->GetSubsystem<UDynamicWindSubsystem>())
	{
		// DynamicWind multiplies its clock by the speed, so a changing speed makes trees jump: the speed is fixed and the strength moves.
		const float Target = FMath::Clamp(0.12f + 0.085f * S.WindSpeed * (0.75f + 0.5f * S.Gust), 0.f, 1.9f);
		Amplitude = Amplitude < 0.f ? Target : FMath::FInterpTo(Amplitude, Target, Dt, 0.7f);
		FDynamicWindParameters P;
		P.WindDirection = FRotator(0.f, S.WindDirDeg, 0.f).Vector();
		P.WindSpeed = 38.f;
		P.WindAmplitude = Amplitude;
		P.WindTexture = WindTexture;
		D->UpdateWindParameters(P);
	}
	// An instance moves while max(P00, P11) * radius / distance >= the cvar. Zoom must not wake up the whole forest.
	if (const APlayerController* PC = W->GetFirstPlayerController(); PC && PC->PlayerCameraManager)
	{
		const float Half = FMath::DegreesToRadians(FMath::Clamp(PC->PlayerCameraManager->GetFOVAngle(), 1.f, 150.f) * 0.5f);
		const float P11 = 16.f / 9.f / FMath::Tan(Half);
		static IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Skinning.DefaultAnimationMinScreenSize"));
		if (V)
		{
			const float Want = P11 * MoveRadius / FMath::Max(1.f, MoveDistance);
			if (!FMath::IsNearlyEqual(V->GetFloat(), Want, Want * 0.01f)) V->Set(Want, ECVF_SetByCode);
		}
	}
}

UPrimitiveComponent* DinoTrees::AddTile(AActor* Owner, const FDinoTreeTile& T, UPrimitiveComponent** OutOccluder)
{
	if (!T.Mesh || !T.Trees.Num()) return nullptr;
	const int32 N = T.Trees.Num();
	UPrimitiveComponent* Made = nullptr;
	if (USkeletalMesh* SK = Cast<USkeletalMesh>(T.Mesh))
	{
		UInstancedSkinnedMeshComponent* C = NewObject<UInstancedSkinnedMeshComponent>(Owner);
		C->SetMobility(EComponentMobility::Static);
		// It must not tick: every tick would recompute the bounds of all instances. The wind lives on the GPU.
		C->PrimaryComponentTick.bCanEverTick = false;
		C->SetSkinnedAssetAndUpdate(SK);
		C->SetTransformProvider(NewObject<UDynamicWindData>(C));
		if (T.CullCm > 0) C->SetCullDistances(T.CullCm * 85 / 100, T.CullCm);
		C->SetNumCustomDataFloats(T.FloatsPerTree);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		FBox Box(ForceInit);
		const FBox Local = SK->GetBounds().GetBox();
		for (const FTransform& X : T.Trees) Box += Local.TransformBy(X);
		C->SetPrimitiveBoundsOverride(Box.ExpandBy(300.f));
		TArray<int32> Anim;
		Anim.SetNumZeroed(N);
		const TArray<FPrimitiveInstanceId> Ids = C->AddInstances(T.Trees, Anim, true, false);
		if (T.FloatsPerTree > 0 && T.Custom.Num() == N * T.FloatsPerTree)
		{
			for (int32 i = 0; i < N; ++i) C->SetCustomData(Ids[i], MakeArrayView(&T.Custom[i * T.FloatsPerTree], T.FloatsPerTree));
		}
		C->RegisterComponent();
		Made = C;
	}
	else if (UStaticMesh* SM = Cast<UStaticMesh>(T.Mesh))
	{
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(Owner);
		C->SetMobility(EComponentMobility::Static);
		C->SetStaticMesh(SM);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		if (T.CullCm > 0) C->SetCullDistances(T.CullCm * 85 / 100, T.CullCm);
		C->SetNumCustomDataFloats(T.FloatsPerTree);
		C->AddInstances(T.Trees, false, false, false);
		if (T.FloatsPerTree > 0 && T.Custom.Num() == N * T.FloatsPerTree)
		{
			for (int32 i = 0; i < N; ++i) C->SetCustomData(i, MakeArrayView(&T.Custom[i * T.FloatsPerTree], T.FloatsPerTree), false);
		}
		C->RegisterComponent();
		Made = C;
	}
	else
	{
		UE_LOG(LogDino, Error, TEXT("Trees: %s is not a mesh"), *GetPathNameSafe(T.Mesh));
		return nullptr;
	}
	if (T.Occluder)
	{
		// Skinned Nanite meshes have no distance field, so Lumen would light the forest floor as open ground.
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(Owner);
		C->SetMobility(EComponentMobility::Static);
		C->SetStaticMesh(T.Occluder);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		C->SetHiddenInGame(true);
		C->bCastHiddenShadow = false;
		C->SetCastShadow(false);
		C->bAffectDynamicIndirectLighting = true;
		C->bAffectIndirectLightingWhileHidden = true;
		C->bAffectDistanceFieldLighting = true;
		C->AddInstances(T.Trees, false, false, false);
		C->RegisterComponent();
		if (OutOccluder) *OutOccluder = C;
	}
	return Made;
}
