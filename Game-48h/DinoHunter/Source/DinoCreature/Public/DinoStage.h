// Where a described situation (-Event=) begins: a composed viewpoint, an opening in front of it, and animals whose needs lead them through it.
// Only the first moment is chosen here. Afterwards every animal decides by the ordinary rules.
#pragma once

#include "CoreMinimal.h"
#include "DinoHerd.h"

class FDinoSim;

struct DINOCREATURE_API FDinoStage
{
	struct FGroup
	{
		EDinoSpecies Species = EDinoSpecies::None;
		int32 Count = 1;
		FVector2f P = FVector2f::ZeroVector;           // cm, where the group stands
		FVector2f Goal = FVector2f::ZeroVector;        // the place it is on its way to, zero: it stays here
		EDinoActivity Activity = EDinoActivity::Feed;
		float Hunger = .4f, Thirst = .3f, Bold = .6f, Curious = .5f;
		float LiveSec = 0.f;                           // seconds of ordinary life before the scene begins
		float StaySec = 60.f;                          // the group keeps its plan at least so long
		float ManFear = .05f, LeaveManSec = 0.f;       // what it knows about men, and how long it does not care about one
		bool bWatches = false;                         // it has seen the first group already
	};
	bool bFound = false;
	FName View;
	EDinoPlace Place = EDinoPlace::None;
	FVector Feet = FVector::ZeroVector;
	float YawDeg = 0.f, PitchDeg = -1.f;
	float WindDirDeg = 0.f;
	float Score = 0.f;
	bool bLow = false;                                 // he waits crouched
	TArray<FVector> Sight;                             // points of the opening that the hunter must see (height of the animal)
	TArray<FVector2f> Came;                            // the way the hunter has come, oldest first: his scent lies there
	TArray<FGroup> Groups;

	/** Force: a place given on the command line, otherwise the seed chooses among the views that suit the event. */
	static FDinoStage Find(const FString& Event, int32 Seed, EDinoPlace Force, EDinoSpecies Main, int32 Count);
	/** 0 hidden .. 1 free: what a picture shows of a body there. Unlike the sight of the animals it counts the crowns of young trees. */
	static float Free(const FVector& Eye, const FVector& To);
	/** Puts the groups into a populated reserve. Returns the herd index of the first one or -1. */
	int32 Fill(FDinoSim& Sim, int32 Seed) const;
};
