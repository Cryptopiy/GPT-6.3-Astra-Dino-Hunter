// Contract between the rifle (DinoWeapon) and the animals (DinoCreature).
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "DinoBullet.generated.h"

UENUM()
enum class EDinoHitZone : uint8 { None, Flesh, Brain, Heart, Lungs, Spine, Leg, Gut, Neck, Tail, Armor, Horn, Head };

/** One contact of a flying bullet with an animal and the path inside the body. */
struct FDinoBulletHit
{
	TWeakObjectPtr<AActor> Animal;
	EDinoSpecies Species = EDinoSpecies::None;
	FVector Entry = FVector::ZeroVector;
	FVector EntryNormal = FVector::UpVector;
	FVector Exit = FVector::ZeroVector;       // where the bullet stopped or left
	// Endpoints transformed back to the unposed skin at impact for the field journal.
	// X tail..snout, Y left..right, Z ground..highest point, independent of bone origin.
	bool bHasProfile = false;
	FVector ProfileEntry = FVector::ZeroVector, ProfileExit = FVector::ZeroVector;
	bool bExited = false;
	bool bStoppedByArmor = false;
	FName Bone;
	float Fraction = 1.f;                      // along the traced segment
	EDinoHitZone MainZone = EDinoHitZone::None;
	TArray<EDinoHitZone, TInlineAllocator<8>> Zones; // everything the channel went through, in order
	float SpeedMS = 0.f;
	float DistanceM = 0.f;                     // from the muzzle
};

UINTERFACE(MinimalAPI)
class UDinoBulletTarget : public UInterface { GENERATED_BODY() };

class IDinoBulletTarget
{
	GENERATED_BODY()
public:
	/** Exact test of a segment against the current pose. Must not change the animal. */
	virtual bool TraceBullet(const FVector& A, const FVector& B, float SpeedMS, float EnergyJ, FDinoBulletHit& Out) const = 0;
	/** The bullet has really arrived. */
	virtual void ApplyBullet(const FDinoBulletHit& Hit, float EnergyJ) = 0;
	virtual FBox BulletBounds() const = 0;
};
