// After pulling new areas into a sandbox touch this file: it looks at which headers exist when it is compiled.
#include "Hunter/HunterEnv.h"
#include "Core/DinoStimulus.h"
#include "Dino/Dinosaur.h"
#include "Engine/World.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#if __has_include("World/WorldMap.h")
#include "World/WorldMap.h"
#define HUN_MAP 1
#else
#define HUN_MAP 0
#endif
#if __has_include("Foliage/DinoForest.h")
#include "Foliage/DinoForest.h"
#define HUN_FOREST 1
#else
#define HUN_FOREST 0
#endif
#if __has_include("Ground/GroundCover.h")
#include "Ground/GroundCover.h"
#define HUN_GRASS 1
#else
#define HUN_GRASS 0
#endif
#if __has_include("Water/WaterSubsystem.h")
#include "Water/WaterSubsystem.h"
#define HUN_WATER 1
#else
#define HUN_WATER 0
#endif
#if __has_include("Capture/DinoEvents.h")
#include "Capture/DinoEvents.h"
#define HUN_EVENTS 1
#else
#define HUN_EVENTS 0
#endif

#if __has_include("Nature/NatureSubsystem.h")
#include "Nature/NatureSubsystem.h"
#define HUN_NATURE 1
#else
#define HUN_NATURE 0
#endif

TFunction<bool(const FVector&, FHunterGround&)> FHunterEnv::TestGround;
TFunction<float(const FVector&, const FVector&)> FHunterEnv::TestCover;

#if HUN_MAP
/** the map of the reserve belongs to the reserve only, not to test levels */
static const UWorldMapSubsystem* Map(const UWorld* World)
{
	const UWorldMapSubsystem* M = UWorldMapSubsystem::Get();
	return M && M->IsLoaded() && World && World->GetMapName().Contains(TEXT("L_Reserve")) ? M : nullptr;
}
#endif

static EDinoSurface SurfaceFromName(const FString& N, EDinoSurface Def)
{
	static const TPair<const TCHAR*, EDinoSurface> T[] = { {TEXT("Mud"), EDinoSurface::Mud}, {TEXT("Moss"), EDinoSurface::Moss}, {TEXT("Grass"), EDinoSurface::Grass}, {TEXT("Gravel"), EDinoSurface::Gravel},
		{TEXT("Rock"), EDinoSurface::Rock}, {TEXT("Boulder"), EDinoSurface::Rock}, {TEXT("Dirt"), EDinoSurface::ForestFloor}, {TEXT("Forest"), EDinoSurface::ForestFloor}, {TEXT("LakeBed"), EDinoSurface::LakeBed},
		{TEXT("Snow"), EDinoSurface::Snow}, {TEXT("Ice"), EDinoSurface::Ice}, {TEXT("Wood"), EDinoSurface::Wood}, {TEXT("Log"), EDinoSurface::Wood}, {TEXT("Trunk"), EDinoSurface::Wood} };
	for (const auto& X : T) if (N.Contains(X.Key)) return X.Value;
	return Def;
}

static EDinoSurface SurfaceOfHit(const FHitResult& H, EDinoSurface Def)
{
	if (H.GetComponent()) for (const FName& Tag : H.GetComponent()->ComponentTags) { const EDinoSurface S = SurfaceFromName(Tag.ToString(), EDinoSurface::Flesh); if (S != EDinoSurface::Flesh) return S; }
	return H.PhysMaterial.IsValid() ? SurfaceFromName(H.PhysMaterial->GetName(), Def) : Def;
}

bool FHunterEnv::Water(const UWorld* World, const FVector& P, float& Z, float& Depth, FVector& Flow)
{
	FHunterGround G;
	if (TestGround && TestGround(P, G)) { Z = G.WaterZ; Depth = G.WaterDepth; Flow = G.Flow; return Depth > 0.f; }
#if HUN_WATER
	if (const UWaterSubsystem* W = UWaterSubsystem::Get(World); W && W->HasData())
	{
		const FDinoWaterPoint Q = W->WaterAt(P);
		if (!Q.bWater || Q.Depth <= 0.f) return false;
		Z = Q.SurfaceZ; Depth = Q.Depth * .01f; Flow = Q.Flow; return true;
	}
#endif
#if HUN_MAP
	if (const UWorldMapSubsystem* M = Map(World))
	{
		const FWorldWater Q = M->WaterAt(FVector2D(P));
		if (!Q.bWater || Q.Depth <= 0.f) return false;
		Z = Q.SurfaceZ; Depth = Q.Depth * .01f; Flow = FVector(Q.Flow.X, Q.Flow.Y, 0); return true;
	}
#endif
	return false;
}

FHunterGround FHunterEnv::Ground(const UWorld* World, const FVector& P, const AActor* Ignore)
{
	FHunterGround G; G.Point = P;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterGround), false, Ignore); Q.bReturnPhysicalMaterial = true;
	FHitResult H;
	const bool bHit = World->LineTraceSingleByChannel(H, P + FVector(0, 0, 60), P - FVector(0, 0, 150), ECC_Visibility, Q);
	if (bHit) { G.bValid = true; G.Point = H.ImpactPoint; G.Normal = H.ImpactNormal; G.Bed = SurfaceOfHit(H, EDinoSurface::Grass); }
	FHunterGround T;
	if (TestGround && TestGround(P, T)) { if (G.Bed == EDinoSurface::Grass) G.Bed = T.Bed; }
#if HUN_MAP
	else if (const UWorldMapSubsystem* M = Map(World))
	{
		// a log or rock with its own tag wins over the painted ground
		const EDinoSurface Own = bHit ? SurfaceOfHit(H, EDinoSurface::Flesh) : EDinoSurface::Flesh;
		if (Own != EDinoSurface::Wood && Own != EDinoSurface::Rock)
		{
			static const EDinoSurface T8[] = { EDinoSurface::ForestFloor, EDinoSurface::Mud, EDinoSurface::Moss, EDinoSurface::Grass, EDinoSurface::Gravel, EDinoSurface::Rock, EDinoSurface::LakeBed, EDinoSurface::Snow };
			G.Bed = T8[FMath::Min(7, int32(M->GroundAt(FVector2D(P))))];
		}
	}
#endif
	float Z, D; FVector F;
	if (Water(World, P, Z, D, F)) { G.WaterZ = Z; G.Flow = F; G.WaterDepth = bHit ? FMath::Max(0.f, float(Z - G.Point.Z) * .01f) : D; }
	G.Surface = G.Bed;
	const FHunterNature N = Nature(World);
	if (G.WaterDepth > .03f) G.Surface = EDinoSurface::Water;
	else if (N.SnowCover > .35f && G.Bed != EDinoSurface::Wood) G.Surface = EDinoSurface::Snow;
	return G;
}

FHunterNature FHunterEnv::Nature(const UWorld* World)
{
	static TWeakObjectPtr<UMaterialParameterCollection> C; static bool bTried = false;
	if (!C.IsValid() && !bTried) { bTried = true; C = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Core/MPC_Nature.MPC_Nature"), nullptr, LOAD_NoWarn | LOAD_Quiet); if (C.IsValid()) C->AddToRoot(); }
	FHunterNature N;
	if (UMaterialParameterCollection* M = C.Get())
	{
		UObject* W = const_cast<UWorld*>(World);
		auto V = [&](const TCHAR* Name, float& Out) { if (M->GetScalarParameterByName(Name)) Out = UKismetMaterialLibrary::GetScalarParameterValue(W, M, Name); };
		V(TEXT("Season"), N.Season); V(TEXT("Wetness"), N.Wetness); V(TEXT("SnowCover"), N.SnowCover); V(TEXT("Frost"), N.Frost); V(TEXT("LeafFall"), N.LeafFall); V(TEXT("Rain"), N.Rain); V(TEXT("Daylight"), N.Daylight);
	}
#if HUN_NATURE
	if (const UNatureSubsystem* S = UNatureSubsystem::Get(World); S && S->GetDirector()) { N.Daylight = S->GetLightLevel(); N.Temperature = S->GetTemperature(); N.SunDir = S->GetSunDir(); }
#endif
	return N;
}

FVector FHunterEnv::Wind(const UWorld* World, const FVector& P)
{
	const UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(World);
	return S ? S->WindAt(P) : FVector::ZeroVector;
}

float FHunterEnv::Cover(const UWorld* World, const FVector& A, const FVector& B)
{
	if (TestCover) return TestCover(A, B);
#if HUN_FOREST
	if (const ADinoForest* F = ADinoForest::Get(World); F && F->IsLoaded()) return F->CoverAlong(A, B);
#endif
	// the stimulus provider speaks dB of absorption; a dense bush takes about 3 dB
	const UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(World);
	return S && S->CoverProvider ? S->CoverProvider(A, B) / 3.f : 0.f;
}

float FHunterEnv::Grass(const UWorld* World, const FVector& A, const FVector& B)
{
#if HUN_GRASS
	static TWeakObjectPtr<ADinoGroundCover> Known; if (!Known.IsValid() || Known->GetWorld() != World) Known = ADinoGroundCover::Get(World);
	const ADinoGroundCover* G = Known.Get(); if (!G) return 0.f;
	// a line that leaves the plants behind is not asked further: heights every step, plants only where the line runs low
	const double L = FVector::Dist(A, B); const int32 N = FMath::Clamp(FMath::CeilToInt32(L / 70.), 1, 40); const FVector D = (B - A) / N; float Sum = 0.f;
	for (int32 I = 0; I < N && Sum < 6.f; ++I)
	{
		const FVector X = A + D * (I + .5); float Z; if (!HeightAt(World, X, Z)) continue; const float Up = float(X.Z) - Z; if (Up > 170.f) continue;
		// single ferns count too: the share of the ground under plants that reach higher than the line
		Sum += float(L / N) * .01f * 1.1f * G->CoverDensityAt(X.X, X.Y, FMath::Max(6.f, Up * 1.12f));
	}
	return Sum;
#else
	return 0.f;
#endif
}

float FHunterEnv::Brush(const UWorld* World, const FVector& P)
{
#if HUN_FOREST
	if (const ADinoForest* F = ADinoForest::Get(World); F && F->IsLoaded()) return FMath::Clamp(F->CoverAt(P, 70.f) * 1.5f, 0.f, 1.f);
#endif
	return FMath::Clamp(Cover(World, P + FVector(-60, 0, 60), P + FVector(60, 0, 60)), 0.f, 1.f);
}

bool FHunterEnv::Trunk(const UWorld* World, const FVector& A, const FVector& B, FVector& OutHit, FVector& OutNormal, EDinoSurface& OutSurface)
{
#if HUN_FOREST
	if (const ADinoForest* F = ADinoForest::Get(World); F && F->IsLoaded())
	{
		FDinoTrunk T;
		if (!F->FirstTrunkHit(A, B, T)) return false;
		const FString N = T.Type.ToString().ToLower();
		OutHit = T.Hit; OutNormal = T.Normal; OutSurface = N.Contains(TEXT("rock")) || N.Contains(TEXT("boulder")) || N.Contains(TEXT("stone")) ? EDinoSurface::Rock : EDinoSurface::Wood;
		return true;
	}
#endif
	return false;
}

float FHunterEnv::TrailDistance(const UWorld* World, const FVector& P)
{
#if HUN_MAP
	if (const UWorldMapSubsystem* M = Map(World)) return M->TrailDistance(FVector2D(P)) * .01f;
#endif
	return -1.f;
}

bool FHunterEnv::HeightAt(const UWorld* World, const FVector& P, float& OutZ)
{
#if HUN_MAP
	if (const UWorldMapSubsystem* M = Map(World)) { OutZ = M->HeightAt(FVector2D(P)); return true; }
#endif
	return false;
}

void FHunterEnv::Register(AActor* Mover)
{
#if HUN_FOREST
	if (ADinoForest* F = ADinoForest::Get(Mover)) F->RegisterMover(Mover);
#endif
}
void FHunterEnv::Trample(const UWorld* World, const FVector& P, float Radius, const FVector& Dir, float Strength)
{
#if HUN_WATER
	if (UWaterSubsystem* W = UWaterSubsystem::Get(World)) W->AddTrample(P, Radius, Dir, Strength);
#endif
}
void FHunterEnv::WaterDisturb(const UWorld* World, const FVector& P, float Radius, float Strength, const FVector& Velocity)
{
#if HUN_WATER
	if (UWaterSubsystem* W = UWaterSubsystem::Get(World)) W->AddDisturbance(P, Radius, Strength, Velocity);
#endif
}
void FHunterEnv::WaterSplash(const UWorld* World, const FVector& P, float Radius, float Speed, const FVector& Dir)
{
#if HUN_WATER
	if (UWaterSubsystem* W = UWaterSubsystem::Get(World)) W->Splash(P, Radius, Speed, Dir);
#endif
}
void FHunterEnv::NextMorning(const UWorld* World)
{
#if HUN_NATURE
	if (UNatureSubsystem* S = UNatureSubsystem::Get(World); S && S->GetDirector()) { S->SetHour(6.67f); S->SetWeather(EDinoWeather::Clear, 0.f); }
#endif
}
void FHunterEnv::Event(const TCHAR* Type, const UObject* Who, const FVector& P, const FString& Extra)
{
#if HUN_EVENTS
	FDinoEvents::Add(Type, Who, P, Extra);
#endif
	UE_LOG(LogTemp, Display, TEXT("[hunter event] %s %s %s %s"), Type, *GetNameSafe(Who), *P.ToCompactString(), *Extra);
}
