#pragma once
// The mind of one animal: senses -> evidence (after a reaction time) -> beliefs and suspicion -> steps of alarm -> what to do.
// When nothing worries it: needs, habits of the hour, the others of the group. Docs/AI.md explains every part.
#include "CoreMinimal.h"
#include "Core/DinoStimulus.h"
#include "Dino/Dinosaur.h"
#include "AI/DinoAIParams.h"
#include "AI/DinoAIBody.h"
#include "AI/DinoAIMap.h"
#include "AI/DinoNav.h"

class UDinoEcosystem;
struct FDinoGroup;

enum class EDinoTask : uint8
{
	Idle, Feed, Drink, Rest, Sleep, Bathe, Scratch, Play, Spar, Lead, Follow, Explore, Watch, Regroup,   // everyday
	Assess, MoveOff, Flee, LookBack,                                                                     // danger, everybody
	Warn, Charge, Recover,                                                                               // ceratopsian
	Guard,                                                                                               // ankylosaur
	Freeze, Slip, Shadow,                                                                                // deinonychus
	Track, Stalk, Rush, EatCarcass, Patrol, Leave,                                                       // hunters
	Down, Dead, Num
};
enum class EDinoNeed : uint8 { Food, Water, Rest, Sleep, Bath, Company, Safety, Habit, Num };
enum class EDinoWhat : uint8 { Unknown, Man, Predator, Prey, Carcass };
enum class EDinoSense : uint8 { Sight, Hearing, Smell, Mood, Pain };

struct FDinoEvidence
{
	double At = 0.0;                // when it has sunk in
	EDinoWhat What = EDinoWhat::Unknown;
	EDinoSense Sense = EDinoSense::Sight;
	FVector2D Where = FVector2D::ZeroVector;
	float Err = 10.f;               // m, how badly the place is known
	float Amount = 0.f;             // adds to suspicion, 0..1
	float Sure = 0.f;               // 0..1 that it is really this
	float Threat = 0.5f;
	bool bShot = false;
	int32 Entity = -1;              // -2 = the hunter, >= 0 = animal index
	float Cap = 1.f;                // suspicion cannot rise above this by such news: far things only make it look up
	double Root = 1e9;              // when the first animal of the chain noticed it itself; 1e9 = own senses
	FVector2D Vel = FVector2D::ZeroVector;
};

struct FDinoBelief
{
	EDinoWhat What = EDinoWhat::Unknown; int32 Entity = -1;
	FVector2D Where = FVector2D::ZeroVector, Vel = FVector2D::ZeroVector;
	float Err = 20.f, Sure = 0.f, Threat = 0.f;
	double First = 0.0, Last = 0.0, Seen = -1e9; EDinoSense Sense = EDinoSense::Sight;
	bool Visible(double Now) const { return Now - Seen < 1.2; }
};

/** What the group shares because everybody saw it happen or was there. */
struct FDinoGroup
{
	int32 Id = 0; EDinoSpecies Species = EDinoSpecies::Triceratops; TArray<int32> Members;
	FVector2D Home = FVector2D::ZeroVector; float HomeR = 450.f;
	FVector2D Centre = FVector2D::ZeroVector; float Spread = 0.f; int32 Alive = 0;     // of the main cluster
	FVector2D Anchor = FVector2D::ZeroVector; float AnchorR = 45.f;                    // the place it lives at right now
	struct FPlan { int32 Serial = 0; bool bOn = false; EDinoNeed Need = EDinoNeed::Food; FVector2D Goal = FVector2D::ZeroVector; int32 Leader = -1; double Since = 0; float S = 0; float Speed = 1.f; FDinoPathPtr Path; TSharedPtr<FDinoPathJob> Job; } Plan;
	double NextPlan = 0.0, ArrivedAt = 0.0, Trouble = -1e9, LastCall = -1e9;
	TArray<FDinoDangerSpot> Danger;
	FVector2D FleeDir = FVector2D::ZeroVector, FleeFrom = FVector2D::ZeroVector; double FleeAt = -1e9; int32 FleeLead = -1; float FleeSide = 1.f;
	float Fear(const FVector2D& P, double Now) const;
};

class DINOHUNTER_API FDinoMind
{
public:
	FDinoMind(UDinoEcosystem& InEco, const FDinoIndividual& InWho, int32 InIndex);

	int32 Index; FDinoIndividual Who; const FDinoMindParams* P; int32 Group = -1; int32 Mother = -1;
	TUniquePtr<IDinoBody> Body;
	FRandomStream Rand;
	bool bAlive = true, bCalf = false;

	// ---- state, readable for tools
	EDinoTask Task = EDinoTask::Idle; double TaskSince = 0.0, TaskUntil = 0.0; int32 Phase = 0; double PhaseUntil = 0.0; FString Why;
	float Nerves = 0.f;              // what is left of a fright for the next minutes: looks up more, leaves sooner
	double Dismissed = -1e9;         // looked into it, it was nothing; only fresh news counts now
	double CauseAt = -1e9;          // time of the first-hand news behind the present excitement
	float Suspicion = 0.f; EDinoAlarm Alarm = EDinoAlarm::Calm; int32 AlarmSerial = 0; double AlarmAt = 0.0;
	float Hunger = 0.3f, Thirst = 0.3f, Tired = 0.2f, Itch = 0.2f, Mud = 0.2f, Lonely = 0.f, Breath = 1.f;
	TArray<FDinoBelief> Beliefs;
	bool bWounded = false; double WoundedAt = -1e9; float Rage = 0.f;
	int32 Lod = 0; double NextTick = 0.0, LastTick = 0.0;
	int32 Stuck = 0;
	int32 Prey = -1;                 // -2 = the hunter, >= 0 = animal it stalks or rushes at
	float TotalWay = 0.f;

	void Tick(float Dt);
	void Hear(const FDinoNoiseEvent& E, float Level, int32 SourceMind);
	void OnHurt(const FVector2D& From, float Severity, int32 By);       // by = -2 hunter, >= 0 animal
	void OnDead();
	/** Used by the start and by long rests of the hunter: needs as they would be, no memory of the way. */
	void Settle(float HoursPassed);

	FVector2D Pos() const { return FVector2D(Body->Pos); }
	FVector2D Forward() const { const double A = FMath::DegreesToRadians(double(Body->Yaw)); return FVector2D(FMath::Cos(A), FMath::Sin(A)); }
	const FDinoBelief* MainDanger() const;
	const FDinoBelief* Believes(EDinoWhat W, float MinSure = 0.3f) const;
	bool Adult() const { return Who.Age >= 0.7f; }
	bool IsPredator() const { return P->Hunts > 0.f || P->Sneak > 0.f; }
	bool InDanger() const { return Task >= EDinoTask::Assess && Task <= EDinoTask::Shadow; }
	bool HeadDown() const;
	bool Lying() const { const EDinoAct A = Body->Playing(); return A == EDinoAct::Lie || A == EDinoAct::Sleep || A == EDinoAct::Wallow; }
	float Weight() const { return (0.3f + FMath::Min(Who.Age, 1.3f)) * (0.7f + 0.6f * Who.Boldness); }  // how much the others follow it
	float FlightDist(const FDinoBelief& B) const;
	static const TCHAR* TaskName(EDinoTask T);
	static const TCHAR* NeedName(EDinoNeed N);
	static const TCHAR* WhatName(EDinoWhat W);

private:
	friend class UDinoEcosystem;
	UDinoEcosystem& Eco;
	double Now = 0.0;
	FDinoGroup& G() const;

	// senses (DinoMindSenses.cpp)
	TArray<FDinoEvidence> Pending;
	double NextSense = 0.0, LastSense = 0.0, NextSmell = 0.0;
	float SeenMan = 0.f; TMap<int32, float> SeenOther; TMap<int32, int32> MoodSeen; TMap<int32, double> MoodAt;
	float Habit[12] = {};           // getting used to a kind of noise
	float Attention() const; float Reaction() const;
	void Sense(float Dt); void SeeMan(float Dt); void SeeOthers(float Dt); void Smell(float Dt); void SeeMood();
	void Notice(FDinoEvidence E, float Delay = -1.f);
	void Absorb(const FDinoEvidence& E);
	void UpdateAlarm(float Dt); void SetAlarm(EDinoAlarm A);
	float PassBest = 1e9f; bool bPassTold = false;      // how near it ran past the man, for the event log
	double CrackAt = -1e9, CrackJudged = -1e9; FVector2D CrackFrom = FVector2D::ZeroVector; bool bCrackFools = false;
	FVector2D HeardMate = FVector2D::ZeroVector; double HeardMateAt = -1e9;
	bool bManLooks = false; float Stared = 0.f; float ManVisible = 0.f; float ManDist = 1e9f;

	// deciding
	double NextThink = 0.0;
	void SetTask(EDinoTask T, const TCHAR* Reason, float Seconds = 0.f);
	void NextPhase(int32 Ph, float Seconds) { Phase = Ph; PhaseUntil = Now + Seconds; }
	void UpdateNeeds(float Dt);
	void ThinkCalm(); void ThinkCalf(); void ThinkDanger(); void ThinkHunter(); void ThinkSneak();
	void Everyday(float Dt); void Danger(float Dt); void Hunting(float Dt); void Sneaking(float Dt);
	void DoFeed(float Dt); void DoDrink(float Dt); void DoRest(float Dt); void DoPlay(float Dt); void DoSpar(float Dt); void DoLead(float Dt); void DoFollow(float Dt);
	void DoAssess(float Dt); void DoFlee(float Dt); void DoLookBack(float Dt); void DoWarn(float Dt); void DoCharge(float Dt); void DoGuard(float Dt); void DoDown(float Dt);
	void SetPlan(EDinoNeed Need, const FVector2D& Goal, float Speed, const TCHAR* Reason);
	void Glance(float Every);
	bool Speak(EDinoAct Act, FName Voice, float Db, bool bAlarm, float MinGap);
	double LastVoice = -1e9;
	float Bored() const;
	bool WantPlan(EDinoNeed& Need, float& Strength) const;
	int32 JoinSerial = -1; double JoinAt = 0.0; int32 RefuseSerial = -1; float Lane = 0.f, Lag = 6.f;
	FVector2D Spot = FVector2D::ZeroVector; bool bSpot = false; int32 Partner = -1; int32 Bouts = 0; float SpotYaw = 0.f;
	bool PickBite(); bool PickDrink(); bool PickRest(); bool PickTrunk();
	double NextIdle = 0.0, LastRest = -1e9, LastSpar = -1e9;

	// danger
	FVector2D FleeFrom = FVector2D::ZeroVector, FleeDir = FVector2D::ZeroVector, FleeStart = FVector2D::ZeroVector; float FleeLen = 0.f, FleeRun = 0.f, FleeVigor = 1.f; int32 Flights = 0;
	void StartFlee(const FVector2D& From, float Vigor, const TCHAR* Reason);
	bool GoAway(const FVector2D& From, const TCHAR* Reason); FVector2D PickFlight(const FVector2D& From, float Len);
	void Remember(const FVector2D& Where, float Weight, float RadiusM, uint8 Kind); bool CalfNear(float M) const; bool TrunkAhead(float M, float MinR, FDinoAITrunk& Out) const;
	float Patience = 6.f; int32 Warnings = 0; int32 Charges = 0; float DistAtWarn = 0.f; bool bBluff = false, bHitDone = false; FVector2D ChargeDir = FVector2D::ZeroVector; int32 ChargeAt = -1; float ChargeRun = 0.f, ChargeAim = 0.f; double CoolUntil = -1e9, LastAlarmCall = -1e9;
	FVector2D CoverSpot = FVector2D::ZeroVector; float Side = 1.f; bool FindCover(const FVector2D& Man, float MinR, float MaxR, bool bBehind);
	int32 TrailIx = -1, HeelIx = -1; double LastSmellGood = -1e9; float Cast = 0.f, LastWhiff = 0.f, BestWhiff = 0.f; FVector2D GoodAt = FVector2D::ZeroVector; bool bGrope = false; FVector2D CastDir = FVector2D::ZeroVector; int32 Carcass = -1; float RushBest = 1e9f; double RushBestAt = 0.0; FVector2D Interest = FVector2D::ZeroVector; double NoseUntil = 0.0;
	float Appetite() const;

	// moving (DinoMindMove.cpp)
	FDinoWish Wish; float YawLimit = 0.f;
	FVector2D WantDir = FVector2D::ZeroVector; float WantSpeed = 0.f; float SteerOff = 0.f; double NextSteer = 0.0; double NextTrunks = 0.0;
	FDinoPathPtr Path; TSharedPtr<FDinoPathJob> Job; FVector2D PathGoal = FVector2D::ZeroVector; float PathS = 0.f; double PathAsked = -1e9;
	FVector2D StuckPos = FVector2D::ZeroVector; double StuckAt = 0.0;
	FVector2D RoundAt = FVector2D::ZeroVector; float RoundT = 0.f; double JamTill = -1e9;   // walks and walks but in a circle
	int32 Jam = 0; FVector2D JamAt = FVector2D::ZeroVector, WayOut = FVector2D::ZeroVector; double WayOutTill = -1e9;   // caught between trunks: the widest gap, wherever it leads
	bool GoTo(const FVector2D& Goal, float Speed, float Tolerance = 1.5f);
	bool Along(const FDinoPathPtr& Way, float& S, float Speed, float Lateral);
	void Halt() { WantSpeed = 0.f; }
	void Head(const FVector2D& Dir, float Speed) { WantDir = Dir.GetSafeNormal(); WantSpeed = Speed; }
	void Face(const FVector2D& To) { Wish.bFace = true; Wish.FaceYaw = float(FMath::RadiansToDegrees(FMath::Atan2(To.Y - Pos().Y, To.X - Pos().X))); }
	void FaceYaw(float Y) { Wish.bFace = true; Wish.FaceYaw = Y; }
	void Look(const FVector2D& At, float HeightM = 1.2f);
	void Steer(float Dt);
	void Do(EDinoAct A, float Seconds = 0.f, const FVector* Target = nullptr, float Strength = 1.f);
	void StandUp();
	bool Rising() const { return Body->Playing() == EDinoAct::GetUp; }
	float R(float A, float B) { return Rand.FRandRange(A, B); }
	bool Chance(float C) { return Rand.FRand() < C; }
	static float YawOf(const FVector2D& D) { return float(FMath::RadiansToDegrees(FMath::Atan2(D.Y, D.X))); }
	static float DistM(const FVector2D& A, const FVector2D& B) { return float(FVector2D::Distance(A, B) * 0.01); }
};
