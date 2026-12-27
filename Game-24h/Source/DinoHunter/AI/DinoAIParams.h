#pragma once
// Numbers of the animal minds. One json per species: Content/Data/ai/<Species>.json, shared ones in common.json. Docs/AI.md
// Units: metres, m/s, degrees, seconds of real time; needs per game hour. Defaults here = a middling herbivore.
#include "CoreMinimal.h"
#include "Core/DinoTypes.h"
#include "DinoAIParams.generated.h"

/** A place of the reserve the species likes at certain hours. */
USTRUCT()
struct FDinoHaunt
{
	GENERATED_BODY()
	UPROPERTY() FString Place;          // anchor (Lake, River, OldForest, AspenSlope, Meadow, Ledges, Streams) or a zone name
	UPROPERTY() float From = 0.f;       // hours, may wrap over midnight
	UPROPERTY() float To = 24.f;
	UPROPERTY() float Weight = 1.f;
	UPROPERTY() FString For;            // Drink, Feed, Rest, Bathe or empty = just to be there
};

USTRUCT()
struct FDinoMindParams
{
	GENERATED_BODY()

	// ---- body as the mind knows it
	UPROPERTY() float Length = 8.f;
	UPROPERTY() float Width = 1.6f;
	UPROPERTY() float Height = 2.6f;
	UPROPERTY() float EyeHeight = 2.f;
	UPROPERTY() float EyeLow = 0.6f;             // eye height with the head down feeding
	UPROPERTY() float Mass = 5000.f;
	UPROPERTY() float Walk = 1.2f;
	UPROPERTY() float Travel = 1.9f;
	UPROPERTY() float Trot = 4.f;
	UPROPERTY() float Run = 8.f;
	UPROPERTY() float TurnStand = 35.f;          // deg/s on the spot, calm; doubled when excited
	UPROPERTY() float LatAccel = 3.f;            // m/s2, limits turning at speed
	UPROPERTY() float Accel = 1.6f;
	UPROPERTY() float Brake = 3.f;
	UPROPERTY() float RunSeconds = 40.f;         // full run until out of breath
	UPROPERTY() float MaxSlope = 32.f;
	UPROPERTY() float MaxWade = 1.2f;
	UPROPERTY() float StepDb = 58.f;             // loudness of a walking step at 1 m

	// ---- population
	UPROPERTY() int32 Groups = 2;
	UPROPERTY() int32 GroupMin = 2;
	UPROPERTY() int32 GroupMax = 5;
	UPROPERTY() float Calves = 0.2f;             // share of young
	UPROPERTY() TArray<FString> Homes;           // anchors of the home ranges, one per group in this order
	UPROPERTY() float HomeRadius = 450.f;
	UPROPERTY() TArray<FDinoHaunt> Haunts;
	UPROPERTY() float SleepFrom = 21.5f;
	UPROPERTY() float SleepTo = 4.5f;
	UPROPERTY() float SleepDepth = 0.8f;         // share of the sleeping hours really asleep

	// ---- senses
	UPROPERTY() float SightRange = 120.f;        // m: a walking man in the open, in daylight, is noticed at about this distance within seconds
	UPROPERTY() float StillFactor = 0.25f;       // how visible a motionless man is against a moving one
	UPROPERTY() float Fov = 300.f;               // whole field of view, degrees
	UPROPERTY() float NightSight = 0.25f;        // sight at night against day
	UPROPERTY() float HearThreshold = 2.f;       // dB, the softest sound it hears in full silence
	UPROPERTY() float HearBelow = 14.f;          // dB under the background noise that it still picks out
	UPROPERTY() float HearWeight = 1.f;
	UPROPERTY() float SmellThreshold = 0.05f;    // concentration of man scent
	UPROPERTY() float SmellWeight = 1.f;

	// ---- alarm
	UPROPERTY() float FlightDistance = 60.f;     // m to a known man at which an average one leaves
	UPROPERTY() float AlertDistance = 130.f;     // known danger nearer than this keeps it from feeding
	UPROPERTY() float CalmTime = 30.f;           // time constant of calming down
	UPROPERTY() float ManThreat = 0.9f;
	UPROPERTY() float PredatorThreat = 1.f;
	UPROPERTY() float ShotFear = 0.8f;
	UPROPERTY() float Contagion = 1.f;           // how much the mood of the others counts
	UPROPERTY() float FleeDistance = 260.f;      // m of a normal flight
	UPROPERTY() float FleeCohesion = 0.5f;       // 0 each on its own .. 1 like one flock
	UPROPERTY() float FleeUphill = 0.f;
	UPROPERTY() float FleeCover = 0.3f;          // + into cover, - into the open
	UPROPERTY() float FleeArc = 0.f;             // degrees the flight bends round on its way
	UPROPERTY() float LookBack = 0.7f;           // chance to stop and look back

	// ---- temper: what it does besides running away
	UPROPERTY() float Defend = 0.f;              // tendency to stand and warn, then charge
	UPROPERTY() float WarnDistance = 32.f;
	UPROPERTY() float ChargeDistance = 18.f;
	UPROPERTY() float ChargeSpeed = 7.5f;
	UPROPERTY() float ChargeTurn = 9.f;          // deg/s while charging
	UPROPERTY() float TailGuard = 0.f;           // ankylosaur: press down, tail to the danger
	UPROPERTY() float Sneak = 0.f;               // deinonychus: freeze, slip behind cover, circle, follow
	UPROPERTY() float ShadowNear = 28.f;
	UPROPERTY() float ShadowFar = 60.f;
	UPROPERTY() float Hunts = 0.f;               // tyrannosaur: 1 = attacks man and herds
	UPROPERTY() float RushDistance = 32.f;
	UPROPERTY() float RushSeconds = 13.f;
	UPROPERTY() bool bRearUp = false;            // rises on the hind legs to look
	UPROPERTY() bool bBark = false;
	UPROPERTY() float AlarmCallDb = 96.f;
	UPROPERTY() float AlarmCallChance = 0.6f;
	UPROPERTY() float ContactCallDb = 78.f;
	UPROPERTY() float ContactCallEvery = 90.f;   // s, mean of one calm animal
	UPROPERTY() float SparSeason = -1.f;         // season value (0..4) when males fight, < 0 all year

	// ---- needs, growth per game hour
	UPROPERTY() float HungerRate = 0.16f;
	UPROPERTY() float ThirstRate = 0.11f;
	UPROPERTY() float TireRate = 0.09f;
	UPROPERTY() float EatRate = 0.55f;           // hunger satisfied per game hour of feeding
	UPROPERTY() TMap<FString, float> Food;       // zone name -> how good the feeding is
	UPROPERTY() float Browse = 0.3f;             // share of feeding from bushes and branches
	UPROPERTY() float Bathes = 0.3f;             // love for mud and shallow water
	UPROPERTY() float Scratches = 0.3f;
	UPROPERTY() float Spacing = 8.f;             // m between feeding neighbours
	UPROPERTY() float FeedBout = 14.f;           // s head down before it looks up
	UPROPERTY() float ScanBout = 3.5f;
	UPROPERTY() float CoverLove = 0.f;           // likes trees around when resting (+) or open ground (-)

	// ---- spread of the character
	UPROPERTY() float Boldness = 0.5f;
	UPROPERTY() float Caution = 0.5f;
	UPROPERTY() float Curiosity = 0.4f;
	UPROPERTY() float Sociability = 0.6f;
	UPROPERTY() float Reaction = 0.6f;           // s
	UPROPERTY() float CharacterSpread = 0.22f;
};

USTRUCT()
struct FDinoAICommon
{
	GENERATED_BODY()
	UPROPERTY() float NearM = 120.f;             // full thinking inside
	UPROPERTY() float MidM = 420.f;
	UPROPERTY() float Attentive = 0.20f;         // steps of alarm on the suspicion scale
	UPROPERTY() float Alarmed = 0.50f;
	UPROPERTY() float Flight = 0.80f;
	UPROPERTY() float ShotMemoryHours = 5.f;     // game hours a place of a shot is avoided
	UPROPERTY() float DangerRadius = 160.f;
	UPROPERTY() float StartClear = 170.f;        // no animal nearer than this to the hunter at the start
	UPROPERTY() float ThreatFade = 45.f;         // s until a belief without news is half as sure
	UPROPERTY() float JoinDelay = 5.f;           // s, typical until a herd mate follows
	UPROPERTY() float CarcassHours = 40.f;       // smells that long
	UPROPERTY() float SmellFarM = 1500.f;        // a big fresh carcass down-wind for the best nose
	UPROPERTY() float TrailMinutes = 25.f;       // the hunter's trail can be followed by scent that long (real minutes)
};

struct FDinoIndividual;
namespace DinoAI
{
	DINOHUNTER_API const TCHAR* SpeciesName(EDinoSpecies S);
	DINOHUNTER_API bool SpeciesFromName(const FString& N, EDinoSpecies& Out);
	/** Loaded once; Reload() reads the files again (console: dino.AI.Reload). */
	DINOHUNTER_API const FDinoMindParams& Params(EDinoSpecies S);
	DINOHUNTER_API const FDinoAICommon& Common();
	DINOHUNTER_API void Reload();
	/** An individual when the body code cannot make one (tests, fast simulation). */
	::FDinoIndividual Invent(EDinoSpecies S, int32 Id, bool bCalf, FRandomStream& R);
	/** Position of the hour in a window that may wrap over midnight: 1 inside, soft edges of Soft hours. */
	DINOHUNTER_API float HourWindow(float Hour, float From, float To, float Soft = 0.75f);
}
