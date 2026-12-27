// All animals of the reserve. They exist and live everywhere on the map all the time; nothing spawns or vanishes in sight.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "DinoAnimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoPopulation.generated.h"

class FDinoSim;
struct FDinoStage;

/** Start conditions that make one of the described situations likely (-Event=). Only the start: nothing afterwards is steered. */
struct FDinoEventSetup
{
	FName Name;
	const TCHAR* Text = TEXT("");
	EDinoSpecies Species = EDinoSpecies::None;       // the main group
	int32 Count = -1;
	float DistanceM = 100.f;
	EDinoPlace Place = EDinoPlace::None;
	float Hour = 12.f;
	EDinoWeather Weather = EDinoWeather::Clear;
	EDinoSeason Season = EDinoSeason::Summer;
};

USTRUCT()
struct FDinoGroupRequest
{
	GENERATED_BODY()
	EDinoSpecies Species = EDinoSpecies::None;
	int32 Count = -1;                                // -1 natural size
	FVector Near = FVector::ZeroVector;              // usually the hunter
	float DistanceM = -1.f;                          // from Near to the closest animal, -1: anywhere in the habitat
	float SectorYawDeg = 0.f;                        // preferred direction from Near
	float SectorWidthDeg = 360.f;
	EDinoPlace Place = EDinoPlace::None;
	int32 Seed = 0;
};

UCLASS()
class DINOCREATURE_API UDinoPopulationSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoPopulationSubsystem* Get(const UObject* WorldContext);

	/** Fills the whole reserve for normal play: every species in its habitat, by hour and season. */
	void Populate(int32 Seed, EDinoSpecies Except = EDinoSpecies::None, EDinoSpecies Reserved = EDinoSpecies::None);
	static bool Installed(EDinoSpecies Species);
	/** Places one group for a command-line scene. Only the start is chosen; afterwards the animals live by their own rules. */
	uint32 AddGroup(const FDinoGroupRequest& Request);
	void Clear();
	/** Hold decisions and travel until recording can start, without hiding the animals. */
	void HoldForCapture(bool bHold);
	/** RexCarcass, TrikeCharge, GalliRush, RaptorTrail, StormShadow, RexChase. Null if unknown. */
	static const FDinoEventSetup* FindEvent(const FString& Name);
	/** Places the groups of the event around the hunter. Hour, weather and place are set by the caller before. */
	bool AddEvent(const FString& Name, const FVector& Hunter, float ViewYawDeg, int32 Seed);
	/** The same for a situation with a composed starting point (DinoStage.h). */
	bool AddStage(const FDinoStage& Stage, int32 Seed);

	/** From the body: a bullet has done its work. Severity 0..1. */
	void NotifyHit(ADinoAnimal* Animal, const FDinoBulletHit& Hit, float Severity01);
	/** From the body: the animal is dead. */
	void NotifyDeath(ADinoAnimal* Animal, const FDinoBulletHit& Hit);
	/** 0 calm forest .. 1 a big hunter is close: birds fall silent. */
	float Dread(const FVector& Pos) const;
	/** 0..1 for predators: a weakened hunter makes them bolder. Written by the player. */
	float HunterHurt = 0.f;
	/** The nearest calm herd of plant eaters: one of them gives its contact call when it is within MaxM. Otherwise At is where that herd stands. */
	ADinoAnimal* AskVoice(const FVector& From, float MaxM, FVector& At);
	/** What this animal is doing, for the journal, tests and the free camera ("graze", "face_off"...). */
	FString Describe(const ADinoAnimal* Animal) const;
	/** Direct access for tools and tests. */
	FDinoSim* Sim() const { return Mind.Get(); }
	virtual void Deinitialize() override;

	const TArray<TObjectPtr<ADinoAnimal>>& Animals() const { return List; }
	ADinoAnimal* Nearest(const FVector& Pos, EDinoSpecies Species = EDinoSpecies::None, bool bAliveOnly = true) const;
	/** First animal on the segment, exact against the current pose. */
	bool TraceBullet(const FVector& A, const FVector& B, float SpeedMS, float EnergyJ, FDinoBulletHit& Out) const;

	DECLARE_MULTICAST_DELEGATE_TwoParams(FOnAnimalDied, ADinoAnimal*, const FDinoBulletHit& /*the deciding hit*/);
	FOnAnimalDied OnAnimalDied;
	DECLARE_MULTICAST_DELEGATE_TwoParams(FOnHunterHurt, ADinoAnimal*, float /*damage 0..1*/);
	FOnHunterHurt OnHunterHurt;

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

private:
	void Prepare(int32 Seed);
	void ReadWorld();
	void SpawnActors();
	void Pull(int32 Index, bool bConsume);
	void Push(int32 Index);
	void Outputs();
	void FastForward(float Hours, const FVector& Eye);
	void OnNoiseHeard(const struct FDinoNoise& N);

	UPROPERTY(Transient) TArray<TObjectPtr<ADinoAnimal>> List;      // same order as the agents of the simulation
	TSharedPtr<FDinoSim> Mind;
	struct FLatch { bool bStrike = false, bBlocked = false; };
	TArray<FLatch> Latches;
	double Accum = 0.0;
	float NextLife = 0.f;
	bool bHoldCapture = false;
	double LastHour = -1.0;
	int32 HurtBy = -1;
	FDelegateHandle NoiseHandle;
};
