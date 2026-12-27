#pragma once
// One living animal. Owner: animal team. How to use it: Docs/DINO_BODY.md
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/DinoTypes.h"
#include "Dino/DinoCondition.h"
#if __has_include("Dino/Anim/DinoMotion.h")
#include "Dino/Anim/DinoMotion.h"          // FDinoActionParams, UDinoMotion
#define DINO_HAS_MOTION 1
#else
#define DINO_HAS_MOTION 0
#endif
#include "Dinosaur.generated.h"

class USkeletalMeshComponent;
class UMaterialInstanceDynamic;
class UDinoMotion;
#if !DINO_HAS_MOTION
/** Stand-in of the struct in Dino/Anim/DinoMotion.h for a build without the animation. */
struct FDinoActionParams { bool bHasTarget = false; FVector Target = FVector::ZeroVector; float Strength = 1.f, Speed = 1.f, Time = 0.f; int32 Side = 0; };
#endif
struct FDinoBodyModel;
struct FDinoBodyState;
class FDinoMotor;

/** Who this animal is. Everything follows from the seed (DinoIndividuals::Make). */
USTRUCT(BlueprintType)
struct FDinoIndividual
{
	GENERATED_BODY()
	UPROPERTY() int32 Id = 0;
	UPROPERTY() EDinoSpecies Species = EDinoSpecies::Triceratops;
	UPROPERTY() bool bMale = true;
	UPROPERTY() float Age = 1.f;        // 0 calf .. 1 adult .. 1.3 old
	UPROPERTY() float Size = 1.f;       // scale against the model
	UPROPERTY() float MassKg = 7000.f;
	UPROPERTY() int32 Coat = 0;         // 0 normal, 1 dark, 2 pale, 3 rare
	UPROPERTY() float Scars = 0.f;
	UPROPERTY() float Boldness = 0.5f;
	UPROPERTY() float Caution = 0.5f;
	UPROPERTY() float Curiosity = 0.5f;
	UPROPERTY() float Sociability = 0.5f;
	UPROPERTY() float Stamina = 0.5f;
	UPROPERTY() float Reaction = 0.6f;  // seconds
	UPROPERTY() float Trophy = 50.f;    // 0..100 quality of horns, crest, size
};

/** Age class for DinoIndividuals::Make. Any = by the natural mix of the species. */
enum class EDinoAgeClass : uint8 { Any, Calf, Subadult, Adult, Old, Independent };

namespace DinoIndividuals
{
	/** Species, sex, age, size, mass, coat, scars and character from the game seed and the id. */
	DINOHUNTER_API FDinoIndividual Make(EDinoSpecies Species, int32 Id, EDinoAgeClass Age = EDinoAgeClass::Any);
	DINOHUNTER_API FString SpeciesName(EDinoSpecies Species);        // "Triceratops", as on the command line
	DINOHUNTER_API FString AgeName(float Age);                       // "calf", "subadult", "adult", "old"
	DINOHUNTER_API FString CoatName(int32 Coat);
}

/** What the mind wants from the body. The AI keeps it filled; the body does what its condition allows. */
struct FDinoCommand
{
	FVector Velocity = FVector::ZeroVector;    // wanted world velocity cm/s
	bool bFace = false; float FaceYaw = 0.f;   // turn to this yaw while standing, or keep it while walking (back off, sidestep)
	float Urgency = 0.f;                       // 0 calm .. 1 panic
	bool bGaze = false; FVector GazePoint = FVector::ZeroVector; float GazeWeight = 1.f;
	float Alert = 0.f;                         // 0 relaxed .. 1 tense (head up, still)
	float Crouch = 0.f;                        // stalking low
	float EyesClosed = 0.f;
	EDinoAlarm Alarm = EDinoAlarm::Calm;       // reported by GetAlarm()
};

DECLARE_MULTICAST_DELEGATE_TwoParams(FDinoOnShot, class ADinosaur*, const FDinoShotRecord&);
DECLARE_MULTICAST_DELEGATE_OneParam(FDinoOnDeath, class ADinosaur*);
/** A blow of this animal landed: who, victim, impulse (kg cm/s), severity 0..1 (1 kills a man), where. */
DECLARE_MULTICAST_DELEGATE_FiveParams(FDinoOnAttackHit, class ADinosaur*, AActor*, const FVector&, float, const FVector&);
/** Named moment inside an action ("bite", "call", "impact"), from the animation. */
DECLARE_MULTICAST_DELEGATE_TwoParams(FDinoOnActionEvent, class ADinosaur*, FName);

UCLASS()
class DINOHUNTER_API ADinosaur : public AActor
{
	GENERATED_BODY()
public:
	ADinosaur();
	ADinosaur(FVTableHelper& Helper);
	virtual ~ADinosaur();

	UPROPERTY(VisibleAnywhere, Category = "Dino") TObjectPtr<USkeletalMeshComponent> Body;
	UPROPERTY() FDinoIndividual Who;

	/** Call once after spawning, before the first tick. */
	virtual void Setup(const FDinoIndividual& Individual);

	/** The bullet flew from A to B in this sub-step. If it meets the animal: fills Record, reduces or stops the bullet
	 *  (InOutVelocity in cm/s; zero = stays inside), applies wounds, returns true.
	 *  Continue the flight from LastExitWorld() when InOutVelocity is not zero. */
	virtual bool ReceiveBullet(const FVector& A, const FVector& B, FVector& InOutVelocity, float BulletMassKg, FDinoShotRecord& Record);
	/** Where the last bullet left the body (or bounced off). */
	FVector LastExitWorld() const { return LastExit; }

	// ---- driving (AI) ----
	FDinoCommand Command;
	/** false when the species has no such action or the condition does not allow it. Names: Docs/DINO_ANIM.md */
	bool PlayAction(FName Name, const FDinoActionParams& Params = FDinoActionParams());
	void StopAction(FName Name = NAME_None);
	bool IsPlaying(FName Name = NAME_None) const;
	/** The animation of this animal; nullptr with the stand-in. Read what you like, but drive it through Command. */
	UDinoMotion* Motion() const;
	/** Voice: idle, contact, alarm, pain, dying, snort ... = sound <species>_<name>; also tells the other animals (noise). */
	void Call(FName Voice, float LoudnessDb = 0.f, bool bAlarm = false);
	/** Highest speed cm/s of a healthy animal of this kind and size, and what it can do now. */
	float TopSpeed() const;
	float SpeedNow() const { return CurrentVelocity.Size2D(); }
	FVector CurrentVelocity = FVector::ZeroVector;

	// ---- attacks ----
	/** Arms a weapon of the body: "horn", "bite", "claw", "club", "head", "body", "stomp". While armed it hits what it touches, each victim once. */
	void BeginAttack(FName Weapon, AActor* PreferredVictim = nullptr);
	void EndAttack();
	bool IsAttacking() const { return !Weapon.IsNone(); }
	/** A blow from another animal, a falling tree ... Severity 1 = deadly for this animal's own mass class. */
	virtual void TakeHit(AActor* By, const FVector& Impulse, float Severity, const FVector& Where);

	// ---- state ----
	bool IsAlive() const { return bAlive; }
	virtual EDinoAlarm GetAlarm() const { return Command.Alarm; }
	const FDinoCondition& Condition() const { return Cond; }
	virtual FVector EyeLocation() const;
	virtual FVector ChestLocation() const;
	FVector NostrilLocation() const;
	FVector MouthLocation() const;
	FTransform BoneWorld(FName Bone) const;
	/** Centre of the heart region in the world: where a good hunter aims. */
	FVector HeartLocation() const;
	/** 0 untouched .. 1 bled out. */
	virtual float BloodLoss() const { return 1.f - Cond.Blood; }
	/** Depth of the water it stands in, cm. */
	float WaterDepth() const { return WaterDepthCm; }
	/** Everything that hit it so far, for the trophy view. */
	const TArray<FDinoShotRecord>& Shots() const { return ShotRecords; }

	// ---- after death ----
	/** Meat left on the carcass, kg. Predators call EatFrom. */
	float CarcassKg() const { return bAlive ? 0.f : MeatKg; }
	float EatFrom(float Kg);
	double DeathTime() const { return TimeOfDeath; }
	/** Weight, length, score, hits. The camp and the journal use it. Place, Hour and Season are filled by the caller. */
	FDinoTrophy MakeTrophy() const;

	/** Bind pose (cm, model space, see FDinoShotSegment) to the present pose in the world, for the trophy view. */
	FVector BindToWorld(const FVector& Bind, FName Bone) const;

	const FDinoBodyModel* Model() const { return BodyModel.Get(); }
	/** Does a ball sweeping from A to B touch the skin? Where = the nearest skin point. */
	bool SweepSkin(const FVector& A, const FVector& B, float Radius, FVector& Where) const;

	FDinoOnShot OnShot;
	FDinoOnDeath OnDeath;
	FDinoOnAttackHit OnAttackHit;
	FDinoOnActionEvent OnActionEvent;

	/** Tests and Showcase: put the skin into a given state. -1 = by the world. */
	float ForceWet = -1.f, ForceDirt = -1.f, ForceWaterLine = -1.f;

	// ---- look development from editor Python (Scripts/ue/dino_stage.py) ----
	UFUNCTION(BlueprintCallable, Category = "Dino|Dev") void DevSetup(EDinoSpecies Species, int32 Id, float Age, float Size, int32 Coat, float Scars, bool bMale = true);
	/** Shoots from From through To, returns what happened. */
	UFUNCTION(BlueprintCallable, Category = "Dino|Dev") FString DevShoot(FVector From, FVector To, float SpeedMs = 760.f);
	/** Lets the blood run for so many seconds and sets the state of the skin (-1 = leave). */
	UFUNCTION(BlueprintCallable, Category = "Dino|Dev") void DevSkin(float WetAmount, float DirtAmount, float WaterLineCm, float WoundSeconds);
	/** "heart", "lung_l", "brain" ... in the world. */
	UFUNCTION(BlueprintCallable, Category = "Dino|Dev") FVector DevOrgan(FName Organ) const;

	virtual void Tick(float DeltaTime) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

protected:
	bool bAlive = true;
	UPROPERTY() TArray<FDinoShotRecord> ShotRecords;

private:
	friend class FDinoMotor;
	friend class ADinoShowcase;
	void Die(const FVector& Direction, bool bSlowly);
	void TickMotor(float Dt);
	void TickCondition(float Dt);
	void TickBlood(float Dt);
	void TickVoice(float Dt);
	void TickSkin(float Dt);
	void TickAttack(float Dt);
	void FootDown(int32 Leg, const FVector& P, float Yaw, float Strength, float Depth);
	void BodyDown(const FVector& P, float Strength);
	void AddSkinWound(const struct FDinoSkinWound& W);
	void PushSkin();
	void PoseMatrices(TArray<FMatrix44f>& Skin) const;

	TSharedPtr<const FDinoBodyModel> BodyModel;
	TUniquePtr<FDinoBodyState> State;
	TUniquePtr<FDinoMotor> Motor;
	FDinoCondition Cond;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> Mids;
	UPROPERTY(Transient) TObjectPtr<UActorComponent> MotionComp;
	TArray<struct FDinoSkinWound> SkinWounds;

	FName Weapon; TWeakObjectPtr<AActor> Victim; TSet<TWeakObjectPtr<AActor>> AlreadyHit; TArray<FVector> WeaponLast;
	float WaterDepthCm = 0.f, WetLine = 0.f, Wet = 0.f, Dirt = 0.f, MeatKg = 0.f;
	double TimeOfDeath = 0.0;
	float DripAcc = 0.f, PoolAcc = 0.f, PoolMl = 0.f, BreathPhase = 0.f, VoiceWait = 0.f, SkinTimer = 0.f, AgeSeconds = 0.f;
	FVector LastDrip = FVector::ZeroVector;
	FVector LastExit = FVector::ZeroVector;
	TArray<FVector> LegLast;
	mutable TArray<int32> BoneMap;
	float WetLineAge = 0.f;
	bool bFell = false, bPainCry = false;
	int32 Steps = 0, Blows = 0;
};
