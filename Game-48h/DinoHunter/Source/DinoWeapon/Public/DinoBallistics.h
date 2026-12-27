// Bullets in flight: gravity, drag, wind, impacts on terrain, wood, water and animals; data for the bullet camera and the journal.
#pragma once

#include "CoreMinimal.h"
#include "DinoBullet.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoBallistics.generated.h"

/** Everything known about one shot. Kept after the flight: the journal shows the path through the body. */
struct FDinoShotRecord
{
	uint32 Id = 0;
	double FireTime = 0.0;
	FVector Muzzle = FVector::ZeroVector;
	FVector Dir = FVector::ForwardVector;
	TArray<FVector> Path;            // one point per simulation step
	FVector Pos = FVector::ZeroVector;
	FVector Velocity = FVector::ZeroVector;   // cm/s
	bool bFlying = false;
	bool bHitAnimal = false;
	FDinoBulletHit Hit;
	EDinoSurface EndSurface = EDinoSurface::Grass;
	float DistanceM = 0.f;
	float MassG = 0.f, DragK = 0.f;
	double Seconds = 0.;
};

UCLASS()
class DINOWEAPON_API UDinoBallisticsSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoBallisticsSubsystem* Get(const UObject* WorldContext);

	uint32 Fire(const FVector& Muzzle, const FVector& Dir, float SpeedMS, float MassG, float DragK);
	const FDinoShotRecord* Find(uint32 Id) const;
	const FDinoShotRecord* Latest() const { return Shots.Num() ? &Shots.Last() : nullptr; }
	/** Where a bullet fired now would be after DistanceM: used by the autoplayer and the zeroing of the scope. */
	FVector Predict(const FVector& Muzzle, const FVector& Dir, float SpeedMS, float DragK, float DistanceM) const;

	/** Set by the game: exact trace against all animals (DinoWeapon does not know DinoCreature). */
	TFunction<bool(const FVector&, const FVector&, float, float, FDinoBulletHit&)> TraceAnimals;
	DECLARE_MULTICAST_DELEGATE_OneParam(FOnShotEnded, const FDinoShotRecord&);
	FOnShotEnded OnShotEnded;

	/** Time scale of the bullet flight only, for the bullet camera. */
	float FlightTimeScale = 1.f;

	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

private:
	TArray<FDinoShotRecord> Shots;
	uint32 NextId = 1;
};
