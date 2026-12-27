#include "Dino/DinoWorld.h"
#include <atomic>
#include "Engine/World.h"
#include "Engine/HitResult.h"
#include "CollisionQueryParams.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#if __has_include("World/WorldMap.h")
#include "World/WorldMap.h"
#define DINO_HAS_MAP 1
#else
#define DINO_HAS_MAP 0
#endif
#if __has_include("Water/DinoWater.h")
#include "Water/DinoWater.h"
#define DINO_HAS_WATER 1
#else
#define DINO_HAS_WATER 0
#endif
#if __has_include("Hunter/HunterPawn.h")
#include "Hunter/HunterPawn.h"
#define DINO_HAS_HUNTER 1
#else
#define DINO_HAS_HUNTER 0
#endif

#if DINO_HAS_MAP
static EDinoSurface SurfaceOf(EWorldSurface S)
{
	switch (S) { case EWorldSurface::Mud: return EDinoSurface::Mud; case EWorldSurface::Moss: return EDinoSurface::Moss; case EWorldSurface::Grass: return EDinoSurface::Grass; case EWorldSurface::Gravel: return EDinoSurface::Gravel;
	case EWorldSurface::Rock: return EDinoSurface::Rock; case EWorldSurface::Water: return EDinoSurface::Water; case EWorldSurface::Snow: return EDinoSurface::Snow; default: return EDinoSurface::ForestFloor; }
}
#endif
/** The data of the reserve, only in the level of the reserve (test maps have their own ground). */
#if !DINO_HAS_MAP
class UWorldMapSubsystem;
#endif
static const UWorldMapSubsystem* Reserve(const UWorld* W)
{
#if DINO_HAS_MAP
	// asked very often from workers: the name of the level is looked at once per world
	static std::atomic<const UWorld*> Yes{nullptr}, No{nullptr};
	if (!W || W == No) return nullptr;
	if (W != Yes) { if (W->GetMapName().Contains(TEXT("Reserve"))) Yes = W; else { No = W; return nullptr; } }
	if (const UWorldMapSubsystem* M = UWorldMapSubsystem::Get()) if (M->IsLoaded()) return M;
#endif
	return nullptr;
}
static FVector GView = FVector::ZeroVector;

FDinoGround DinoWorld::GroundAt(const UWorld* W, const FVector& P, const AActor* Ignore)
{
	FDinoGround G; if (!W) return G;
#if DINO_HAS_MAP
	if (const UWorldMapSubsystem* M = Reserve(W))
	{ G.Z = HeightAnyThread(W, P.X, P.Y); G.Normal = M->NormalAt(FVector2D(P)); G.Surface = SurfaceOf(M->GroundAt(FVector2D(P))); G.bValid = true; }
#endif
	if (G.bValid && Nature(W, TEXT("SnowCover"), 0.f) > 0.35f) G.Surface = EDinoSurface::Snow;
	if (!G.bValid)
	{
		FHitResult H; FCollisionQueryParams Q(SCENE_QUERY_STAT(DinoGround), false, Ignore);
		if (W->LineTraceSingleByObjectType(H, P + FVector(0, 0, 300), P - FVector(0, 0, 3000), FCollisionObjectQueryParams(ECC_WorldStatic), Q)) { G.Z = H.ImpactPoint.Z; G.Normal = H.ImpactNormal; G.bValid = true; }
		else G.Z = P.Z;
	}
	G.WaterDepth = WaterDepth(W, FVector(P.X, P.Y, G.Z));
	if (G.WaterDepth > 4.f) G.Surface = EDinoSurface::Water;
	return G;
}
double DinoWorld::HeightAnyThread(const UWorld* W, double X, double Y)
{
	if (!W) return 0.0;
	FHitResult H; FCollisionQueryParams Q(SCENE_QUERY_STAT(DinoGroundT), false); const FCollisionObjectQueryParams O(ECC_WorldStatic);
#if DINO_HAS_MAP
	if (const UWorldMapSubsystem* M = Reserve(W))
	{
		// the data is a few cm off the landscape: near the camera the feet stand on the real ground
		const double Z = M->HeightAt(FVector2D(X, Y));
		if (FVector::DistSquared2D(GView, FVector(X, Y, 0)) < FMath::Square(7000.0) && W->LineTraceSingleByObjectType(H, FVector(X, Y, Z + 90), FVector(X, Y, Z - 90), O, Q) && !H.bStartPenetrating && H.ImpactNormal.Z > 0.5) return H.ImpactPoint.Z;
		return Z;
	}
#endif
	return W->LineTraceSingleByObjectType(H, FVector(X, Y, 200000), FVector(X, Y, -100000), O, Q) ? H.ImpactPoint.Z : 0.0;
}
double DinoWorld::WaterAnyThread(const UWorld* W, double X, double Y)
{
#if DINO_HAS_MAP
	if (const UWorldMapSubsystem* M = Reserve(W)) { const auto A = M->WaterAt(FVector2D(X, Y)); return A.Depth > 0.f ? double(A.SurfaceZ) : -1e9; }
#endif
	return -1e9;
}
float DinoWorld::WaterDepth(const UWorld* W, const FVector& P)
{
#if DINO_HAS_WATER
	if (const UDinoWaterSubsystem* S = W->GetSubsystem<UDinoWaterSubsystem>()) if (S->HasData()) return S->DepthAt(P);
#endif
#if DINO_HAS_MAP
	if (const UWorldMapSubsystem* M = Reserve(W)) return M->DepthAt(FVector2D(P));
#endif
	return 0.f;
}
void DinoWorld::WaterLeg(const UWorld* W, const FVector& P, float Radius, const FVector& V)
{
#if DINO_HAS_WATER
	if (UDinoWaterSubsystem* S = W->GetSubsystem<UDinoWaterSubsystem>()) S->AddDisturbance(P, Radius, 1.f, V);
#endif
}
void DinoWorld::WaterSplash(const UWorld* W, const FVector& P, float Radius, float Speed, const FVector& Dir)
{
#if DINO_HAS_WATER
	if (UDinoWaterSubsystem* S = W->GetSubsystem<UDinoWaterSubsystem>()) S->Splash(P, Radius, Speed, Dir);
#endif
}
void DinoWorld::Tremor(const UWorld* W, const FVector& P, float Strength)
{
#if DINO_HAS_WATER
	if (UDinoWaterSubsystem* S = W->GetSubsystem<UDinoWaterSubsystem>()) S->AddTremor(P, Strength);
#endif
}
void DinoWorld::Trample(const UWorld* W, const FVector& P, float Radius, const FVector& Dir, float Strength, float Wet)
{
#if DINO_HAS_WATER
	if (UDinoWaterSubsystem* S = W->GetSubsystem<UDinoWaterSubsystem>()) S->AddTrample(P, Radius, Dir, Strength, Wet);
#endif
}
float DinoWorld::Nature(const UWorld* W, FName Name, float Default)
{
	static TWeakObjectPtr<UMaterialParameterCollection> C; static bool bTried = false;
	if (!C.IsValid() && !bTried) { bTried = true; C = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Core/MPC_Nature.MPC_Nature"), nullptr, LOAD_NoWarn | LOAD_Quiet); if (C.IsValid()) C->AddToRoot(); }
	if (!C.IsValid() || C->GetParameterId(Name) == FGuid()) return Default;
	return UKismetMaterialLibrary::GetScalarParameterValue(const_cast<UWorld*>(W), C.Get(), Name);
}
FVector DinoWorld::ViewPoint(const UWorld* W)
{
	if (const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr) if (PC->PlayerCameraManager) { GView = PC->PlayerCameraManager->GetCameraLocation(); return GView; }
	return FVector::ZeroVector;
}
bool DinoWorld::HitHunter(AActor* Victim, AActor* By, const FVector& Impulse, float Severity)
{
#if DINO_HAS_HUNTER
	if (ADinoHunterPawn* H = Cast<ADinoHunterPawn>(Victim)) { H->TakeHit(By, Impulse, Severity); return true; }
#endif
	return false;
}
