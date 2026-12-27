// Test doubles for parts that other people make. Active only with -StandIn on the command line; the game never uses them.
#pragma once

#include "CoreMinimal.h"
#include "DinoAnimal.h"
#include "DinoBallistics.h"
#include "DinoRifle.h"
#include "DinoStandIn.generated.h"

struct FDinoGroupRequest;

/** A block with legs that walks, grazes, takes fright and dies: enough to test cameras, hunting and the journal. */
UCLASS(NotPlaceable)
class ADinoStandInAnimal : public ADinoAnimal
{
	GENERATED_BODY()
public:
	ADinoStandInAnimal();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;
	virtual bool TraceBullet(const FVector& A, const FVector& B, float SpeedMS, float EnergyJ, FDinoBulletHit& Out) const override;
	virtual void ApplyBullet(const FDinoBulletHit& Hit, float EnergyJ) override;
	virtual FBox BulletBounds() const override;

private:
	UPROPERTY() TArray<TObjectPtr<class UStaticMeshComponent>> Parts;
	FRandomStream Rng;
	float T = 0.f, Next = 0.f, Dying = -1.f, DripT = 0.f;
	FVector Dir = FVector::ForwardVector;
	float Speed = 0.f, StepPath = 0.f;
	int32 Leg = 0;
	FDinoBulletHit LastHit;
};

/** A rifle without a picture: magazine, bolt times, scope and a flying bullet. Only with -StandInRifle. */
UCLASS(NotBlueprintable)
class UDinoStandInRifle : public UDinoRifleComponent
{
	GENERATED_BODY()
public:
	void Trigger(bool bDown);
	void Reload();
	void Inspect();
	void ZoomBy(int32 Steps);
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* Fn) override;
	TArray<FDinoShotRecord> Shots;

private:
	void Fly(FDinoShotRecord& S, float Dt);
	float T = 0.f;
	bool bTrig = false;
};

namespace DinoStandIn
{
	bool RifleActive();
	UClass* RifleClass();
	bool Active();
	UClass* AnimalClass();
	/** Ground and light when the map has none. */
	void BuildWorld(UWorld& W);
	void AddGroup(UWorld& W, const FDinoGroupRequest& R);
}
