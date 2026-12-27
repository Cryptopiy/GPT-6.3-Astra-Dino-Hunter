// The group and the ground it lives on: which places are good for what, what the group does now and where it goes.
// A solitary animal is a group of one.
#pragma once

#include "CoreMinimal.h"
#include "DinoNav.h"
#include "DinoSenses.h"

/** What a group is about. The members fill it with their own small doings. */
enum class EDinoActivity : uint8 { Feed, Drink, Rest, Sleep, Shelter, Cool, Social, Hunt, Carcass, Regroup, Count };
DINOCREATURE_API const TCHAR* DinoActivityName(EDinoActivity A);

/** Features of 32 m squares, computed once from the world map. */
class DINOCREATURE_API FDinoSpots
{
public:
	static constexpr float CellM = 32.f;
	struct FCell { float Hab[Dino::NumPlaces]; float Canopy, Under, Slope, HeightM, ShoreM, StreamM; };
	static const FDinoSpots& Get();
	int32 N = 0;
	float Half = 0.f;
	TArray<FCell> Cells;
	FVector2f Center(int32 I) const { return FVector2f((I % N + 0.5f) * CellM * 100.f - Half, (I / N + 0.5f) * CellM * 100.f - Half); }
	int32 Index(const FVector2f& P) const
	{
		return FMath::Clamp((int32)((P.Y + Half) / (CellM * 100.f)), 0, N - 1) * N + FMath::Clamp((int32)((P.X + Half) / (CellM * 100.f)), 0, N - 1);
	}
};

struct DINOCREATURE_API FDinoHerd
{
	uint32 Id = 0;
	int32 Index = -1;
	EDinoSpecies Species = EDinoSpecies::None;
	const FDinoSpeciesMind* Sp = nullptr;
	FRandomStream Rng;
	TArray<int32> Members;                 // indices of living agents
	int32 Leader = -1, Sentinel = -1;
	double NextSentinel = 0.0;

	EDinoActivity Activity = EDinoActivity::Feed;
	double ActivityStart = 0.0;            // simulation seconds
	double NextDecide = 0.0;
	float Mood[(int32)EDinoActivity::Count] = {};   // slow personal noise on every wish
	FVector2f Place = FVector2f::ZeroVector;        // cm, centre of the zone the group uses
	float RadiusM = 15.f;
	bool bTravel = false;
	float TravelMS = 1.5f;
	FDinoPath Path;                        // of the leader
	bool bPathPending = false;
	double PathTime = -100.0;
	TArray<FVector2f> Trail;               // where the leader walked, one point every 2 m, newest last
	FVector2f Water = FVector2f::ZeroVector;

	// Alarm shared by the group.
	FVector2f FleeGoal = FVector2f::ZeroVector;
	double FleeTime = -1000.0;
	double PastTime = -1000.0;          // the last time the running herd came close by the hunter
	int32 FleeBy = -1;
	float FleeCurve = 0.f;
	double LastAlarm = -1000.0;
	double LastRut = -10000.0;
	double CalmAgain = -1000.0;            // until then no new ordinary plans
	TArray<FDinoDanger> Dangers;
	uint32 Taste = 0;
	bool bHeld = false;                    // time runs fast elsewhere, this group is in sight and keeps normal time

	FVector2f Centroid = FVector2f::ZeroVector;
};
