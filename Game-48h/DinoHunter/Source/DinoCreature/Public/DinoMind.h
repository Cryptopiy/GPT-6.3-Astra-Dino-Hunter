// The minds of all animals and the small world they share. Pure simulation without actors: the population subsystem feeds it
// with the state of the air, the hunter and the bodies, the test commandlet runs it alone.
// Fixed step of 0.1 s; deterministic for a seed and independent of the frame rate.
#pragma once

#include "CoreMinimal.h"
#include "DinoAnimal.h"
#include "DinoBullet.h"
#include "DinoEvents.h"
#include "DinoHerd.h"
#include "DinoMotion.h"
#include "Tasks/Task.h"

/** What one animal is doing right now. */
enum class EDinoDoing : uint8
{
	// calm
	Idle, Graze, Stroll, Travel, Drink, Rest, Sleep, LookUp, Scratch, Shove, Eat,
	// wary
	Listen, TestWind, Rear, Freeze, Slip, Withdraw,
	// defence
	FaceOff, Paw, Bluff, Charge, Recover, TailGuard, Press, Ring, Bark,
	// flight
	Flee, LookBack,
	// hunting
	Follow, Circle, Stalk, Rush, Strike,
	Count
};
DINOCREATURE_API const TCHAR* DinoDoingName(EDinoDoing D);

enum class EDinoSense : uint8 { None, Smell, Hearing, Sight, Herd, Pain };
DINOCREATURE_API const TCHAR* DinoSenseName(EDinoSense S);
enum class EDinoThreat : uint8 { Something, Hunter, Predator };

/** A suspicion: something may be there. Sure is belief, ErrM the uncertainty of the place. */
struct FDinoPercept
{
	EDinoThreat Kind = EDinoThreat::Something;
	int32 Agent = -1;                 // the predator, if it is one
	float Sure = 0.f;                 // 0..1.2
	FVector2f At = FVector2f::ZeroVector;
	float ErrM = 50.f;
	double Time = -1000.0;            // last evidence
	double SeenTime = -1000.0;
	EDinoSense Sense = EDinoSense::None;
	float Block = 1.f;                // cached line of sight
	double NextLine = 0.0;
	float Guess = 1.f;                // personal error of the distance judged by smell or sound
	float Bearing = 0.f;
};

/** Something a hunter wants to find. */
struct FDinoLead
{
	enum EKind : uint8 { None, Prey, Carcass, Man, ShotPlace };
	EKind Kind = None;
	int32 Id = -1;                    // herd or carcass
	FVector2f At = FVector2f::ZeroVector;
	float Sure = 0.f, ErrM = 50.f, Want = 0.f;
	double Time = -1000.0;
};

struct DINOCREATURE_API FDinoAgent
{
	int32 Index = -1;
	uint32 Id = 0;
	EDinoSpecies Species = EDinoSpecies::None;
	const FDinoSpeciesMind* Sp = nullptr;
	FDinoTraits Traits;
	int32 Herd = -1;
	int32 Mother = -1;
	FRandomStream Rng;

	FDinoMotionCommand Cmd;
	FDinoMotionState Body;
	bool bOwnBody = true;             // false: a real body solver moves it and writes Body
	FVector PrevPos = FVector::ZeroVector;
	float PrevYaw = 0.f;
	bool bLying = false;

	// Needs, 0 satisfied .. 1 urgent.
	float Hunger = 0.3f, Thirst = 0.3f, Tired = 0.2f;
	float Breath = 1.f;               // 1 fresh .. 0 out of breath
	float Blood = 1.f, Pain = 0.f, Leg = 0.f;
	float Bleed = 0.f;                // only used without a real body
	bool bDead = false;

	// Feelings.
	FDinoPercept Seen[4];             // 0 hunter, 1 something unknown, 2..3 predators
	int32 Focus = -1;                 // index in Seen of what worries it most
	float Alarm = 0.f, Excite = 0.f;
	int32 Level = 0;                  // 0 calm, 1 attentive, 2 alert, 3 reacting
	double LevelTime = 0.0;
	float ManFear = 0.1f;             // what it has learned about the hunter
	double ShotTime = -1000.0;        // it heard a shot close enough to be scared
	float LastD = 1e6f;               // distance to the focus at the last decision

	EDinoDoing Do = EDinoDoing::Idle;
	double DoStart = 0.0, DoEnd = 0.0;
	int32 DoStep = 0;
	FVector2f Goal = FVector2f::ZeroVector, Origin = FVector2f::ZeroVector, Look = FVector2f::ZeroVector;
	int32 Target = -1;                // agent index, or -1 for the hunter
	float Side = 1.f;                 // left or right around things
	float Pace = 1.f;                 // personal factor of walking speed
	bool bCalled = false, bStruck = false;
	double CallTill = -1.0;           // a calm contact call is being given
	float Moved = 0.f;                // metres since DoStart

	FDinoPath Path;
	FVector2f PathGoal = FVector2f::ZeroVector;
	uint32 PathTicket = 0;
	double PathTime = -100.0;
	FVector2f Heading = FVector2f(1, 0);
	float Clear = 1.f;

	FDinoLead Leads[4];
	float Hold = 50.f;                // distance it keeps to the hunter while following
	int32 Wary = 0;                   // how often it has checked since it became alert
	double Bored = 0.0;               // patience with the hunter ends here
	double NextInterest = 0.0;
	EDinoMood Mood = EDinoMood::Calm;
	int32 Reactions[(int32)EDinoDoing::Count] = {};   // statistics

	FVector2f Pos2() const { return FVector2f((float)Body.Pos.X, (float)Body.Pos.Y); }
	bool Young() const { return Traits.Age < 0.6f; }
	bool Down() const { return bLying; }
};

struct FDinoCarcass
{
	int32 Id = 0;
	uint32 AgentId = 0;
	EDinoSpecies Species = EDinoSpecies::None;
	FVector2f P = FVector2f::ZeroVector;
	float Meat = 1.f;                 // 1 full .. 0 eaten; scaled by mass when eaten
	float MassKg = 1000.f;
	double Time = 0.0;
	bool bByHunter = false;
	int32 Owner = -1;                 // the agent that guards it
};

struct FDinoSimEvent
{
	double Time = 0.0;
	FName Type;                       // alarm, call, flee, charge, bluff, attack, strike, kill, chase, chase_failed, carcass, follow, circle...
	int32 Agent = -1;
	FVector Pos = FVector::ZeroVector;
	FString Text;
	float Value = 0.f;
};

class DINOCREATURE_API FDinoSim
{
public:
	// Offline simulations include all species. The game filters new herds against installed bodies.
	uint32 BodyMask = MAX_uint32;
	bool HasBody(EDinoSpecies S) const { return (uint32)S < (uint32)Dino::NumSpecies && (BodyMask & (1u << (uint32)S))!=0; }
	static constexpr float DT = 0.1f;
	static constexpr float HoursPerSec = 0.5f / 60.f;   // same as UDinoEnvSubsystem

	void Reset(int32 Seed);
	/** Places a group around P. Needs, activity and poses are those of animals that have been there for a while. */
	int32 AddHerd(EDinoSpecies Species, int32 Count, const FVector2f& P, int32 Seed);
	/** A believable place for a species at this hour. Near/Dist/Sector restrict it when Dist >= 0. */
	bool FindHome(EDinoSpecies Species, FRandomStream& Rng, FVector2f& Out, const FVector2f& Near, float DistM, float SectorYaw, float SectorWidth, EDinoPlace Place) const;

	void SetAir(const FDinoEnvState& S) { Env = S; Air.Take(S, Time); Hour = S.Hour; HourAbs = S.Day * 24.0 + S.Hour; }
	void SetHunter(const FDinoHunterInfo& H, float InHurt) { Man = H; ManHurt = InHurt; }
	/** One step of DT seconds. Hours: how much the clock of the needs moves on (normally DT * HoursPerSec). */
	void Step(float Hours);
	void Noise(const FDinoNoise& N) { Noises.Add(N); }

	/** A bullet has arrived. Severity 0..1; the own simple physiology is used only without a real body. */
	void Hit(int32 Agent, EDinoHitZone Zone, float Severity, const FVector& From, float DistanceM);
	void Kill(int32 Agent, bool bByHunter, int32 ByAgent = -1);
	void Teleport(int32 Agent, const FVector2f& P, float YawDeg);

	/** Every species in its habitat by hour and season, then some minutes of life before anybody looks. */
	void Populate(int32 Seed, EDinoSpecies Except, float RunAheadSec);
	/** One group for a scene. DistM: from Near to its nearest animal. Returns the herd index or -1. */
	int32 PlaceGroup(EDinoSpecies Species, int32 Count, const FVector2f& Near, float DistM, float SectorYaw, float SectorWidth, EDinoPlace Place, int32 Seed, float RunAheadSec);
	/** Lets the animals live for a while without the hunter. */
	void RunAhead(float Seconds);

	/** 0..1: how much a big active predator near this point silences the forest. */
	float Dread(const FVector& P) const;

	double Time = 0.0, HourAbs = 0.0;
	float Hour = 8.f;
	FDinoEnvState Env;
	FDinoAir Air;
	FDinoHunterInfo Man;
	float ManHurt = 0.f;
	TArray<FDinoAgent> Agents;
	TArray<FDinoHerd> Herds;
	TArray<FDinoCarcass> Carcasses;
	TArray<FDinoSimEvent> Events;                       // read and emptied by the owner
	struct FHurt { int32 Agent; float Damage; };
	TArray<FHurt> ManHurts;
	struct FBite { int32 Agent, By; FVector Point, Dir; float Damage; };
	TArray<FBite> Bites;                                 // for real bodies
	struct FVoice { int32 Agent; bool bAlarm; float RadiusM; };
	TArray<FVoice> Voices;
	struct FCrumb { FVector2f P; double Time; };
	TArray<FCrumb> Crumbs;                               // scent track of the hunter, newest last
	FVector2f KeepOut = FVector2f::ZeroVector;           // while time runs fast animals out of sight stay away from here
	float KeepOutM = 0.f;
	bool bSyncPaths = false;
	bool bNewcomers = false;                             // animals from outside replace losses after a day, set by Populate
	int32 PathCount = 0;
	double PathSeconds = 0.0;

	void Voice(FDinoAgent& A, bool bAlarm, float RadiusM);

private:
	friend struct FDinoSimTest;
	// DinoMindBody.cpp
	void MoveBody(FDinoAgent& A);
	void Physiology(FDinoAgent& A, float Hours);
	void ResolveStrike(FDinoAgent& A);
	// DinoMind.cpp
	void Sense(FDinoAgent& A, float Dt);
	void SenseMan(FDinoAgent& A, float Dt, float Attention);
	void SensePredators(FDinoAgent& A, float Dt, float Attention);
	void SensePrey(FDinoAgent& A, float Dt);
	void Feel(FDinoAgent& A, float Dt);
	void Think(FDinoAgent& A);
	void Act(FDinoAgent& A);
	void Heard(FDinoAgent& A, const FDinoNoise& N, float Loud);
	void Begin(FDinoAgent& A, EDinoDoing Do, float Seconds);
	void ThinkCalm(FDinoAgent& A, FDinoHerd& H);
	void ThinkWary(FDinoAgent& A, FDinoHerd& H);
	void React(FDinoAgent& A, FDinoHerd& H);
	bool ThinkHunter(FDinoAgent& A, FDinoHerd& H);        // predators; true if it chose something
	bool InterestInMan(FDinoAgent& A, FDinoHerd& H);
	void StartFlee(FDinoAgent& A, FDinoHerd& H, const FVector2f& From, float Seconds, float SpeedK, EDinoDoing Do);
	void StartCharge(FDinoAgent& A, const FVector2f& To, bool bBluff);
	void StartRush(FDinoAgent& A, int32 Target);
	bool FindCover(FDinoAgent& A, const FVector2f& From, float RadiusM, FVector2f& Out);
	void Tell(FDinoAgent& A, int32 Kind, float Strength);
	void MoveTo(FDinoAgent& A, const FVector2f& To, float SpeedMS, float Urgency, bool bPath, float Hurry = 0.f, float Cover = 0.f);
	FVector2f TargetPos(const FDinoAgent& A) const;
	FVector2f TargetVel(const FDinoAgent& A) const;
	float PreyAppeal(const FDinoAgent& A, const FDinoHerd& H) const;
	void AskPath(FDinoAgent& A, const FVector2f& To, float Hurry, float Cover);
	void LookOut(FDinoAgent& A, const FVector2f& P, float Weight);
	// DinoHerd.cpp
	void HerdThink(FDinoHerd& H, float Dt);
	void ChooseActivity(FDinoHerd& H);
	bool ChoosePlace(FDinoHerd& H, EDinoActivity Wish, FVector2f& Out);
	float SpotScore(const FDinoHerd& H, EDinoActivity Wish, int32 Cell, float DistM) const;
	void Travel(FDinoHerd& H);
	void Newcomers();
	void AddDanger(FDinoHerd& H, const FVector2f& P, float RadiusM, float Strength);
	float Eaten(const FVector2f& P) const;
	void Emit(const TCHAR* Type, const FDinoAgent& A, const FString& Text = FString(), float Value = 0.f);

	struct FHeard { double At; int32 Agent; float Loud; FDinoNoise N; };
	TArray<FHeard> Hearing;
	struct FSignal { double At; int32 To, From; int32 Kind; float Strength; FVector2f P; EDinoThreat Threat; int32 Predator; };
	TArray<FSignal> Signals;
	TArray<FDinoNoise> Noises;
	struct FPathJob { uint64 Due; int32 Agent, Herd; uint32 Ticket; FDinoPathQuery Q; TSharedPtr<FDinoPath> Out; UE::Tasks::FTask Task; };
	TArray<FPathJob> Jobs;
	void QueuePath(int32 Agent, int32 Herd, uint32 Ticket, FDinoPathQuery&& Q);
	double LastNewcomer = -1.0;                          // absolute hour
	TArray<float> Food;                                  // eaten part per spot cell
	uint64 StepNo = 0;
	int32 WorldSeed = 0;
	uint32 NextId = 1;
	FRandomStream Rng;
};
