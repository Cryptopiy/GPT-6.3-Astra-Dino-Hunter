#pragma once
// The one place where the hunter asks the other areas about the world. Every area is optional: without it there is a sane default.
#include "CoreMinimal.h"
#include "Core/DinoTypes.h"

struct FHunterGround
{
	bool bValid = false;
	FVector Point = FVector::ZeroVector;      // solid ground, cm
	FVector Normal = FVector::UpVector;
	EDinoSurface Surface = EDinoSurface::Grass;   // what a foot meets: Water when the water is deeper than 3 cm
	EDinoSurface Bed = EDinoSurface::Grass;       // what is under the water
	float WaterDepth = 0.f;                   // m
	float WaterZ = 0.f;                       // cm
	FVector Flow = FVector::ZeroVector;       // cm/s
};

/** Weather and season as far as steps and bullets care (from MPC_Nature). */
struct FHunterNature { float Season = 1.f, Wetness = 0.f, SnowCover = 0.f, Frost = 0.f, LeafFall = 0.f, Rain = 0.f, Daylight = 1.f, Temperature = 12.f; FVector SunDir = FVector(-.6, .6, .5); };

struct FHunterEnv
{
	static FHunterGround Ground(const UWorld* World, const FVector& P, const AActor* Ignore = nullptr);
	/** water only, no trace; false = dry */
	static bool Water(const UWorld* World, const FVector& P, float& OutSurfaceZ, float& OutDepthM, FVector& OutFlow);
	static FHunterNature Nature(const UWorld* World);
	static FVector Wind(const UWorld* World, const FVector& P);                    // m/s
	/** Leaves and twigs between two points: 0 = clear, 1 = one dense bush. */
	static float Cover(const UWorld* World, const FVector& A, const FVector& B);
	/** Tall grass and herbs between two points, same scale as Cover. The forest list does not know them. */
	static float Grass(const UWorld* World, const FVector& A, const FVector& B);
	/** Undergrowth at the body 0..1 */
	static float Brush(const UWorld* World, const FVector& P);
	/** First trunk or boulder between A and B (they have collision only near moving actors). */
	static bool Trunk(const UWorld* World, const FVector& A, const FVector& B, FVector& OutHit, FVector& OutNormal, EDinoSurface& OutSurface);
	/** Distance to the nearest game trail in m, <0 = unknown */
	static float TrailDistance(const UWorld* World, const FVector& P);
	static bool HeightAt(const UWorld* World, const FVector& P, float& OutZ);

	/** solid trunks round this actor */
	static void Register(AActor* Mover);
	static void Trample(const UWorld* World, const FVector& P, float Radius, const FVector& Dir, float Strength);
	static void WaterDisturb(const UWorld* World, const FVector& P, float Radius, float Strength, const FVector& Velocity);
	static void WaterSplash(const UWorld* World, const FVector& P, float Radius, float Speed, const FVector& Dir);
	/** After a death: 6:40 of the next day, clear or as it was. */
	static void NextMorning(const UWorld* World);
	static void Event(const TCHAR* Type, const UObject* Who, const FVector& P, const FString& ExtraJson = FString());

	/** Test maps describe their own ground: return true when Out is filled. */
	static TFunction<bool(const FVector&, FHunterGround&)> TestGround;
	static TFunction<float(const FVector&, const FVector&)> TestCover;
};
