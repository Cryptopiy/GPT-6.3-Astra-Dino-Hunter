#pragma once
#include "CoreMinimal.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "HunterMovement.generated.h"

/** Legs of the hunter: speeds come from the pawn, here are water, steep ground and climbing over things. */
UCLASS()
class DINOHUNTER_API UHunterMovement : public UCharacterMovementComponent
{
	GENERATED_BODY()
public:
	UHunterMovement();
	virtual void TickComponent(float Dt, ELevelTick Type, FActorComponentTickFunction* Fn) override;
	virtual float GetMaxSpeed() const override { return WishSpeed; }
	virtual void PhysCustom(float Dt, int32 Iterations) override;

	/** log, stone or ledge in front: starts the climb. false = nothing there that can be climbed */
	bool TryVault(float MaxHeight);
	bool IsVaulting() const { return MovementMode == MOVE_Custom; }
	float VaultAlpha() const { return VaultLen > 0 ? FMath::Clamp(VaultT / VaultLen, 0.f, 1.f) : 0.f; }

	float WishSpeed = 140.f;     // cm/s
	bool bSliding = false;       // on ground too steep to stand
	FVector LastFallVelocity = FVector::ZeroVector;

private:
	FVector VaultA, VaultB, VaultC;   // start, over the edge, end (actor location)
	float VaultT = 0.f, VaultLen = 0.f;
};
