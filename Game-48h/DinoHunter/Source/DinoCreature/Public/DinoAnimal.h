// One living (or dead) animal. Glue between species data, mind, body, skinned mesh, voice, tracks and wounds.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "DinoBullet.h"
#include "DinoBody.h"
#include "DinoMotion.h"
#include "GameFramework/Actor.h"
#include "DinoAnimal.generated.h"

class USkeletalMeshComponent;
class UMaterialInstanceDynamic;
class UDinoAnimInstance;
class UDinoHitMesh;

/** What makes this one different from the others of its species. */
USTRUCT(BlueprintType)
struct FDinoTraits
{
	GENERATED_BODY()
	int32 Seed = 0;
	float Age = 1.f;            // 0 newborn .. 1 adult .. 1.3 old
	bool bMale = false;
	float Scale = 1.f;          // body scale relative to the species mesh
	float MassKg = 1000.f;
	float Boldness = 0.5f;
	float Caution = 0.5f;
	float Curiosity = 0.5f;
	int32 ColorVariant = 0;     // the last variant is the rare one
	float ColorShift = 0.f;
	int32 ScarSet = 0;
	float TrophyScore = 0.f;    // 0..100
};

/** Outward mood used by sound, interface, events.json and the herd. */
UENUM()
enum class EDinoMood : uint8 { Calm, Curious, Alert, Alarmed, Threatening, Attacking, Fleeing, Stalking, Wounded, Dying, Dead };

/** A hole in the skin. Stays for the inspection of the trophy. */
struct FDinoWound
{
	FVector3f Ref = FVector3f::ZeroVector;      // reference pose, component space, cm
	FVector3f RefDir = FVector3f(0, 1, 0);      // direction of the bullet in the reference pose
	int32 Tri = -1;                             // of the hit mesh
	FVector3f Bary = FVector3f(1, 0, 0);
	float RadiusCm = 1.6f;
	float Age = 0.f;                            // s
	float RunCm = 0.f;                          // length of the blood run below the hole
	float Flow = 1.f;                           // 0..1
	bool bExit = false;
	EDinoHitZone Zone = EDinoHitZone::Flesh;
	int32 Shot = 0;                             // entry and exit of one bullet share the number
};

UCLASS()
class DINOCREATURE_API ADinoAnimal : public AActor, public IDinoBulletTarget
{
	GENERATED_BODY()
public:
	ADinoAnimal();

	UPROPERTY(EditAnywhere) EDinoSpecies Species = EDinoSpecies::Triceratops;
	UPROPERTY(EditAnywhere) FDinoTraits Traits;
	/** Showcase and tests: the mind is off and Command is written from outside. */
	UPROPERTY(EditAnywhere) bool bPuppet = false;
	/** Keep procedural poses alive while the capture infrastructure warms up. */
	bool bHoldTestClock = false;
	/** Runs a script of FDinoBodyTest instead of Command (also -TestBody=name for every puppet). */
	UPROPERTY(EditAnywhere) FString Test;
	UPROPERTY(EditAnywhere) float TestDelay = 0.f;
	/** Tests outside of the reserve: 0 world map, 1 the ground of the test (flat, slope, water) at the height of the spawn point. */
	UPROPERTY(EditAnywhere) int32 GroundMode = 0;
	/** Tests: shoot this animal after so many seconds; "side", "head", "gut", "leg", "horn", "heart". */
	UPROPERTY(EditAnywhere) FString TestShot;
	UPROPERTY(EditAnywhere) float TestShotAt = 3.f;
	UPROPERTY(EditAnywhere) float TestScale = 0.f;
	/** Other mesh and body file than those of the species (synthetic test animals). */
	UPROPERTY(EditAnywhere) FString TestMesh;
	FDinoMotionCommand Command;

	const FDinoMotionState& Motion() const { return State; }
	EDinoMood Mood() const { return CurrentMood; }
	bool IsDead() const { return CurrentMood == EDinoMood::Dead || CurrentMood == EDinoMood::Dying; }
	uint32 HerdId = 0;

	// Hooks between the population subsystem (mind) and the body.
	/** The body solver sets this once it moves the actor itself; until then the population moves it with a simple kinematic body. */
	bool bBodyDrives = false;
	float Blood = 1.f;          // 1 full .. 0 dead, written by the body
	float Pain = 0.f;           // 0..1
	float LegLoss = 0.f;        // 0..1 lameness
	void SetMood(EDinoMood M) { CurrentMood = M; }
	/** Bite, horn or club of another animal. */
	virtual void TakeStrike(const FVector& Point, const FVector& Dir, float Damage01, ADinoAnimal* By);
	/** Out of sight only: places the feet anew. */
	virtual void TeleportBody(const FVector& Pos, float YawDeg);
	friend class UDinoPopulationSubsystem;

	// IDinoBulletTarget
	virtual bool TraceBullet(const FVector& A, const FVector& B, float SpeedMS, float EnergyJ, FDinoBulletHit& Out) const override;
	virtual void ApplyBullet(const FDinoBulletHit& Hit, float EnergyJ) override;
	virtual FBox BulletBounds() const override;

	/** The largest bleeding channel, superseded by an instant incapacitating hit. */
	const FDinoBulletHit& DecidingHit() const { return DeathHit; }
	const TArray<FDinoWound>& Wounds() const { return WoundList; }
	/** World position of a wound on the present pose. */
	FVector WoundPos(const FDinoWound& W, FVector* OutNormal = nullptr) const;
	/** Position of a bone now, or of the centre of an organ. */
	FVector BonePos(FName Bone) const;
	FVector OrganPos(EDinoHitZone Zone) const;
	/** Loads the mesh and places the feet. Happens by itself at the first tick; set Species and Traits before. */
	bool EnsureBody();
	const FDinoSpeciesData* Data() const { return D; }
	const FDinoBody& Solver() const { return Brain; }
	/** At rest after death: the carcass does not move any more. */
	bool IsSettled() const { return bSettled; }

	virtual void BeginPlay() override;
	virtual void Tick(float Dt) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

	UPROPERTY(VisibleAnywhere) TObjectPtr<USkeletalMeshComponent> Body;

protected:
	bool SetupBody();
	void MakeTestGround();
	void GatherObstacles(TArray<FDinoObstacle, TInlineAllocator<32>>& Out) const;
	void ReadPose();
	void FootFx();
	void ActFx(float Dt);
	void Bleed(float Dt);
	void SkinState(float Dt);
	void PushWounds();
	void Die(const FDinoBulletHit& Hit, float StaggerSec, int32 WeakLeg);
	void BeginRagdoll();
	void TickRagdoll(float Dt);
	void Settle();
	int32 AddWound(const FVector& World, const FVector& Dir, bool bExit, EDinoHitZone Zone, float Radius);
	void RunTestShot();
	/** Skinned hit mesh of this frame in component space. */
	const TArray<FVector3f>& Skinned() const;

	FDinoMotionState State;
	EDinoMood CurrentMood = EDinoMood::Calm;

	const FDinoSpeciesData* D = nullptr;
	float ModelScale = 1.f; // instance scale applied to the variant's own skeleton
	TUniquePtr<FDinoSpeciesData> OwnData;       // only for TestMesh
	FDinoBody Brain;
	TArray<FTransform> Cs, PrevCs;              // last evaluated pose, component space
	FTransform CsWorld, PrevCsWorld;
	float PoseDt = 1.f / 60.f;

	UPROPERTY(Transient) TObjectPtr<UDinoAnimInstance> Anim;
	UPROPERTY(Transient) TObjectPtr<UDinoHitMesh> HitMesh;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> Mids;
	UPROPERTY(Transient) TArray<TObjectPtr<UPrimitiveComponent>> Props;

	TArray<FDinoWound> WoundList;
	int32 ShotCount = 0;
	float BleedRate = 0.f, DripLeft = 0.f, FlinchT = 0.f, Knock = 0.f;
	FVector FlinchFrom = FVector::ZeroVector;
	FVector LastHitPoint = FVector::ZeroVector, LastHitImpulse = FVector::ZeroVector;
	FName LastHitBone;
	float DominantFlow = 0.f;
	FDinoBulletHit DeathHit;
	bool bSetupTried = false, bSetupOk = false;
	bool bWoundsDirty = false, bRagdoll = false, bSettled = false, bFellNoise = false;
	float RagT = 0.f, QuietT = 0.f;
	float LodDt = 0.f;
	int32 LodSkip = 0, LodPhase = 0;
	float WetLine = 0.f, MudLine = 0.f, RainWet = 0.f, Snow = 0.f, Dust = 0.2f;
	float TestT = 0.f, TestYaw = 0.f;
	bool bTestDone = false, bTestShotDone = false;
	FVector PlantPos[4];
	bool bPlant[4] = {};
	float SlideMax = 0.f;
	FRandomStream Rng;

	mutable TArray<FVector3f> SkinPos;
	mutable uint64 SkinFrame = MAX_uint64;
};
