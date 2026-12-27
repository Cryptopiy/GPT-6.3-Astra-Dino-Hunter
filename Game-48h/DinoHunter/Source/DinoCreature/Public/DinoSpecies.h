// Numbers that make one species behave differently from another. Defaults live in DinoSpecies.cpp; every value can be
// overridden in Content/DinoData/<Species>_mind.json (missing keys keep the default).
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"

/** A place that attracts the species at certain hours. It is an attraction, not an appointment. */
struct FDinoHaunt
{
	EDinoPlace Place = EDinoPlace::Meadow;
	float From = 0.f, To = 24.f;
	float Weight = 1.f;
};

// name, default, meaning. Metres, seconds, kilograms, m/s; "hours" are hours of the game day (120 s of play each).
#define DINO_SPECIES_FIELDS(X) \
	X(LengthM, 6.f)          /* adult, nose to tail */ \
	X(HipM, 1.8f) \
	X(EyeM, 1.8f)            /* eye height while standing quietly */ \
	X(EyeHighM, 2.6f)        /* neck stretched or standing on the hind legs */ \
	X(MassMinKg, 400.f) \
	X(MassMaxKg, 500.f) \
	X(RadiusM, 0.6f)         /* half width with some air, for steering between trunks */ \
	X(ReachM, 2.f)           /* from the pelvis to the weapon: horns, jaws, claw, club */ \
	X(WalkMS, 1.2f) \
	X(BriskMS, 1.9f)         /* going somewhere */ \
	X(TrotMS, 3.5f) \
	X(RunMS, 8.f) \
	X(AccelMS2, 2.5f) \
	X(TurnDeg, 70.f)         /* deg/s on the spot */ \
	X(RunTurnDeg, 45.f)      /* deg/s at full speed */ \
	X(SprintSec, 25.f)       /* full speed until tired */ \
	X(GroupMin, 1.f) \
	X(GroupMax, 1.f) \
	X(Groups, 1.f)           /* in the whole reserve */ \
	X(YoungShare, 0.f)       /* part of the group that is not grown up */ \
	X(SpacingM, 6.f)         /* comfortable distance between neighbours */ \
	X(Predator, 0.f) \
	X(HungerHours, 7.f)      /* from full to very hungry */ \
	X(ThirstHours, 13.f) \
	X(SleepFrom, 22.f) \
	X(SleepTo, 4.f) \
	X(MiddayRest, 0.5f)      /* wish to lie down around noon */ \
	X(EatGrass, 0.f) \
	X(EatShrub, 0.f) \
	X(EatLeaves, 0.f) \
	X(LikeCover, 0.f)        /* -1 wants a free view while resting .. 1 wants closed forest */ \
	X(LikeHigh, 0.f)         /* 1 rests and flees uphill */ \
	X(HeatLimitC, 22.f) \
	X(MaxSlope, 0.6f)        /* rise/run */ \
	X(WadeM, 0.8f) \
	X(TrailLike, 0.5f)       /* 0 ignores trails .. 1 uses them whenever possible */ \
	X(ForestCost, 1.f)       /* how much dense trunks slow it down */ \
	X(Smell, 0.3f)           /* 1 = tyrannosaur, a man in a steady wind at about 700 m */ \
	X(Hearing, 1.f)          /* factor on the noise radius */ \
	X(LowHearing, 1.f)       /* factor for heavy steps, thunder, falls */ \
	X(SightM, 200.f)         /* walking man in the open by day */ \
	X(StillSight, 0.4f)      /* part of that range for a motionless man */ \
	X(NightSight, 0.25f) \
	X(FovDeg, 280.f) \
	X(Boldness, 0.5f) \
	X(Caution, 0.5f) \
	X(Curiosity, 0.4f) \
	X(Spread, 0.18f)         /* how much individuals differ */ \
	X(FlightM, 90.f)         /* a recognised danger closer than this is not tolerated */ \
	X(FightM, 0.f)           /* closer than this it may defend itself */ \
	X(Nervous, 0.3f)         /* false alarms per active hour */ \
	X(CalmSec, 60.f)         /* time in which an unconfirmed suspicion halves */ \
	X(FleeM, 300.f)          /* usual flight before it looks back */ \
	X(DangerHours, 7.f)      /* how long a bad place is avoided */ \
	X(ShotCuriosity, 0.f)    /* predators: a shot may mean food */

struct DINOCREATURE_API FDinoSpeciesMind
{
	EDinoSpecies Species = EDinoSpecies::None;
#define DINO_X(Name, Def) float Name = Def;
	DINO_SPECIES_FIELDS(DINO_X)
#undef DINO_X
	TArray<FDinoHaunt> Haunts;

	/** 0..1: how strongly this place attracts at the hour, edges are soft. */
	float HauntAt(EDinoPlace Place, float Hour) const;
	/** 0..1: wish to be asleep at this hour. */
	float SleepWish(float Hour) const;

	/** Defaults plus the json file. Loaded once. */
	static const FDinoSpeciesMind& Get(EDinoSpecies Species);
	static FDinoSpeciesMind Defaults(EDinoSpecies Species);
	/** Writes the current defaults of all species to Dir (one json each). */
	static bool SaveAll(const FString& Dir);
	bool LoadJson(const FString& File);
};

/** Numbers shared by all minds that are worth tuning without a compiler: Content/DinoData/mind_tune.json, {"SeeGain": 1.05, ...}. */
struct DINOCREATURE_API FDinoTune { static float Get(const TCHAR* Name, float Default); };
#define MIND_TUNE(Name, Def) ([]() -> float { static const float V = FDinoTune::Get(TEXT(Name), Def); return V; }())

namespace Dino
{
	/** Distance on the clock, 0..12. */
	inline float HourGap(float A, float B) { const float D = FMath::Abs(FMath::Fmod(A - B + 48.f, 24.f)); return FMath::Min(D, 24.f - D); }
	/** 1 inside From..To (may pass midnight), falling to 0 within Soft hours outside. */
	DINOCREATURE_API float HourWindow(float Hour, float From, float To, float Soft);
	/** Stable 0..1 hash of three integers. */
	DINOCREATURE_API float Hash01(int32 A, int32 B, uint32 Seed);
}
