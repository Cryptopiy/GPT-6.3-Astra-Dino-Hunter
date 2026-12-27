#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DinoTypes.h"
#include "HunterBallistics.generated.h"

class ADinosaur;

/** Exterior ballistics of the .300 Win. Mag. load, SI units. Checked against published tables, Docs/HUNTER.md. */
struct DINOHUNTER_API FHunterBallistics
{
	/** Deceleration in m/s2 of a bullet with G7 coefficient Bc (lb/in2) at air speed V. bG1 only for comparing with printed tables. */
	static float Drag(float V, float Bc, bool bG1 = false);
	/** One step of the mid-point rule. Velocities in m/s. */
	static void Advance(FVector& PosM, FVector& Vel, const FVector& Wind, float Bc, float Dt, bool bG1 = false);
	struct FRow { float Range, Drop, Drift, Speed, Time; };   // m, m (+ = above the line of sight), m, m/s, s
	static float SolveElevation(float V0, float Bc, float Zero, float Sight, bool bG1 = false); // rad
	static void Table(float V0, float Bc, float Zero, float Sight, float Wind, TConstArrayView<float> Ranges, TArray<FRow>& Out, bool bG1 = false);
	/** Of the game's own load: elevation of the bore against the optical axis. */
	static float ZeroElevation();
	/** Of the game's own load: metres below (-) the crosshair at a range. */
	static float DropAt(float RangeM);
	static float TimeTo(float RangeM);
};

struct FHunterBullet
{
	int32 Id = 0;
	FVector Pos = FVector::ZeroVector, Vel = FVector::ZeroVector;    // cm, cm/s
	FVector Muzzle = FVector::ZeroVector;
	float Mass = 0.0117f, Time = 0.f, Travel = 0.f;                  // s, m
	bool bHitAnimal = false, bRicochet = false, bDone = false;
	int32 Bounces = 0;
	TWeakObjectPtr<AActor> Shooter;
	TArray<TWeakObjectPtr<ADinosaur>> Through;                       // animals it already went through
	FVector End = FVector::ZeroVector;
	EDinoSurface EndSurface = EDinoSurface::Grass;
};

DECLARE_MULTICAST_DELEGATE_TwoParams(FHunterOnBulletHit, ADinosaur*, const FDinoShotRecord&);
DECLARE_MULTICAST_DELEGATE_OneParam(FHunterOnBulletEnd, const FHunterBullet&);

/** All flying bullets, and sounds that are still on their way to the ear. */
UCLASS()
class DINOHUNTER_API UHunterBulletSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UHunterBulletSubsystem* Get(const UObject* WorldContext);

	/** Direction = bore line. Returns the id. */
	int32 Fire(const FVector& Muzzle, const FVector& Direction, AActor* Shooter);
	const FHunterBullet* Find(int32 Id) const;
	/** What would this shot meet right now? No effects. Moving animals are taken where they will be. */
	ADinosaur* Predict(const FVector& Muzzle, const FVector& Direction, const AActor* Shooter, FVector& OutPoint, float& OutTime) const;

	/** Play a sound when it has travelled to the listener (340 m/s). */
	void PlayDelayed(FName Sound, const FVector& Location, float LoudnessDb = 0.f, float Pitch = 1.f);

	FHunterOnBulletHit OnHit;
	FHunterOnBulletEnd OnEnd;

	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UHunterBulletSubsystem, STATGROUP_Tickables); }

private:
	void Fly(FHunterBullet& B, float Dt);
	void HitSolid(FHunterBullet& B, const FVector& P, const FVector& N, EDinoSurface S);
	void Finish(FHunterBullet& B, const FVector& P, EDinoSurface S);
	static FBox BoundsOf(const ADinosaur* D);
	struct FLate { FName Sound; FVector Location; float Db, Pitch, Left; };
	TArray<FHunterBullet> Bullets;
	TArray<FLate> Late;
	int32 NextId = 1;
};
