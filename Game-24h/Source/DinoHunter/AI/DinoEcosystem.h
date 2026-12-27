#pragma once
// All animals of the reserve: who lives where, their minds and bodies, carcasses, the hunter as the animals can perceive him.
// Docs/AI.md. Nothing here starts an event; the rules are in DinoMind*.cpp.
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "AI/DinoMind.h"
#include "DinoEcosystem.generated.h"

/** Outer conditions the animals feel. Filled from the Nature subsystem, or by the simulation. */
struct FDinoSky
{
	double GameHours = 9.0;         // since the start of day 0
	float Hour = 9.f, TimeScale = 12.f;
	float Light = 1.f;              // 0 black .. 0.12 full moon .. 1 day
	float Visibility = 20000.f;     // m
	float Rain = 0.f, Snow = 0.f, SnowFall = 0.f, Temp = 15.f, Season = 1.5f;   // Snow = cover on the ground
	FVector2D Wind = FVector2D(2, 0.5);   // m/s, blows to
};

/** The hunter as others can see him. */
struct FDinoManView
{
	bool bThere = false, bAlive = true, bAiming = false;
	FVector Feet = FVector::ZeroVector; FVector Eye = FVector::ZeroVector;
	FVector2D Vel = FVector2D::ZeroVector;      // m/s
	FVector2D Look = FVector2D(1, 0);
	float Height = 1.75f;                       // m, visible height in this stance
	TWeakObjectPtr<AActor> Actor;
};

struct FDinoCarcassInfo { int32 Mind = -1; EDinoSpecies Species = EDinoSpecies::Triceratops; FVector2D P = FVector2D::ZeroVector; float Kg = 0.f, Kg0 = 1.f; double Since = 0.0, SinceHours = 0.0; bool bByMan = false; };
struct FDinoFootScent { FVector2D P; double Time; };
struct FDinoLogLine { double Time; int32 Mind; FString Type, Text; FVector2D P; float Suspicion; };

/** What a command line scene asks for. Only places animals, afterwards they live as always. */
struct FDinoStart
{
	bool bStaged = false; EDinoSpecies Species = EDinoSpecies::Triceratops; int32 Count = 0; float Distance = 60.f; float Bearing = -1000.f;  // degrees, < -900 = in front of the hunter
	bool bOnlyThese = false;
	bool bPoints = false;         // points instead of ADinosaur actors (fast simulation)
};

DECLARE_MULTICAST_DELEGATE_ThreeParams(FDinoOnManHit, class ADinosaur* /*By*/, const FVector& /*Impulse*/, float /*Severity*/);

UCLASS()
class DINOHUNTER_API UDinoEcosystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoEcosystem* Get(const UObject* WorldContext);

	/** Creates the reserve's animals for the seed and the present hour, season, weather. Call when the map, the time and the hunter are in place. */
	void Begin(const FDinoStart& Start);
	bool IsRunning() const { return bRunning; }
	/** The hunter slept or a time lapse ran: animals out of sight go on living at once, those in view keep their places. */
	void SkipTime(float GameHours);
	void Clear();

	// ---- for others
	/** The animal nearest to a point (cm), alive or dead. */
	ADinosaur* Nearest(const FVector& P, float RadiusCm, bool bAliveOnly = true) const;
	/** Fired when an animal's blow reaches the hunter in simulations without bodies. In the game ADinosaur::OnAttackHit is the source. */
	FDinoOnManHit OnManHit;
	/** Set by the nature / hunter code if the automatic lookup is not enough. */
	TFunction<void(FDinoSky&)> SkyProvider;
	TFunction<void(FDinoManView&)> ManProvider;

	// ---- world of the minds
	double Now = 0.0;
	FDinoSky Sky; FDinoManView Man;
	bool bBeforeClip = false;                   // the warm-up of a clip: nobody has seen or smelled the man yet when the first frame is taken
	FDinoAIMap Map; FDinoNav Nav;
	TArray<TUniquePtr<FDinoMind>> Minds; TArray<FDinoGroup> Groups; TArray<FDinoCarcassInfo> Carcasses; TArray<FDinoFootScent> ManTrail;
	TArray<float> Eaten;                         // 24 m cells, 0 fresh .. 1 grazed off
	UPROPERTY() TObjectPtr<UDinoStimulusSubsystem> Stim;
	bool bWaitForPaths = true;                   // take path results at fixed times (same seed, same hunt)

	float Sight(const FVector& Eye, const FVector& Target) const { return Map.Sight(Eye, Target); }
	float Masking(const FVector& Ear) const;
	void Voice(FDinoMind& M, FName Name, float Db, bool bAlarm);
	void Noise(FDinoMind* M, EDinoNoise T, const FVector& P, float Db);
	/** Big far smells that drift for kilometres: how strong, and from where. */
	float CarcassSmell(const FVector2D& Nose, int32& Which, float Keen) const;
	float PreySmell(const FVector2D& Nose, int32& Which) const;
	/** Index of the freshest foot scent within Radius (m) newer than MaxAge (s), -1 = none. */
	int32 TrailAt(const FVector2D& P, float RadiusM, float MaxAge) const;
	/** An animal's weapon meets something (simulation). In the game ADinosaur::BeginAttack does it. */
	void Strike(FDinoMind& By, int32 Victim, float Severity);
	float FoodAt(const FDinoMindParams& P, const FVector2D& Q) const;
	/** Best place for a need inside the home range. */
	bool FindPlace(const FDinoMind& M, EDinoNeed Need, FVector2D& Out, float& Score, FRandomStream& R) const;
	float HabitPull(const FDinoMindParams& P, const FVector2D& Q, float Hour, FString* OutPlace = nullptr) const;
	void EatFrom(ADinosaur* Dead, float Kg);
	bool ManCanSee(const FVector2D& P, float HeightM) const;
	FVector2D WindMean = FVector2D(2, 0.5);      // of the last minute
	FRandomStream& GroupRand() { return GRand; }

	bool bLog = false; TArray<FDinoLogLine> LogLines;
	void Log(const FDinoMind& M, const TCHAR* Type, const FString& Text);

	double MindMs = 0.0, WorstMs = 0.0; int64 Ticks = 0;

	virtual void Tick(float Dt) override;
	virtual void Deinitialize() override;
	virtual bool DoesSupportWorldType(const EWorldType::Type T) const override { return T == EWorldType::Game || T == EWorldType::PIE; }
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoEcosystem, STATGROUP_Tickables); }

private:
	bool bRunning = false, bPoints = false;
	FRandomStream GRand; FDelegateHandle NoiseHandle; int32 NoiseBy = -1;
	double NextGroups = 0.0, NextHush = 0.0, NextArrivals = 0.0; int32 StartCount[7] = {};
	TMap<TWeakObjectPtr<AActor>, int32> ByActor; int32 NextId = 1;
	void BuildMap(); bool FillFromWorld(); void LinkForest(); void ShowSolid(AActor* A); void ReadNature(FDinoSky& S); bool ReadHunter(FDinoManView& M);
	float Plume(const FVector2D& Src, const FVector2D& Nose, float ReachM, double Age) const;
	bool PlaceGroup(FDinoGroup& G, EDinoNeed Need, float Clear, FRandomStream& R); void PutMembers(FDinoGroup& G, const FVector2D& At, FRandomStream& R, bool bAtCentre = false, bool bInView = false); bool PlaceStaged(FDinoGroup& G, const FDinoStart& S, FRandomStream& R);
	void Died(FDinoMind& M, bool bByMan);
	UPROPERTY() TArray<TObjectPtr<AActor>> Proxies; TMap<int32, int32> ProxyOf;  // scent carriers for bodies without an actor
	void ReadSky(); void ReadMan(float Dt);
	void OnNoise(const FDinoNoiseEvent& E);
	int32 AddGroup(EDinoSpecies S, int32 Count, const FVector2D& At, const FString& HomeName, FRandomStream& R);
	int32 AddMind(EDinoSpecies S, int32 Group, const FVector2D& At, bool bCalf, FRandomStream& R);
	void TickGroup(FDinoGroup& G, float Dt);
	void Arrivals();
	void Contacts(float Dt);
	void DebugDraw() const;
	double StepClock = 0.0; TArray<float> StepPhase;
	friend class FDinoMind;
};
