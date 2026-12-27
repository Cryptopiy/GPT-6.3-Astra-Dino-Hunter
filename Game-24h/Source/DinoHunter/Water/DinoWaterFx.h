#pragma once
// Spray: drops, torn sheets and fine mist as camera facing instances with ballistic motion.
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoWaterFx.generated.h"

class UInstancedStaticMeshComponent;
class UDinoWaterSubsystem;

UCLASS(NotPlaceable, Transient)
class DINOHUNTER_API ADinoWaterFx : public AActor
{
	GENERATED_BODY()
public:
	ADinoWaterFx();
	/** Crown of a foot or body: cm, cm/s */
	void Burst(const FVector& P, float Radius, float Speed, const FVector& Direction);
	/** Continuous spray at the front of something wading fast */
	void Spray(const FVector& P, float Radius, const FVector& RelativeVelocity, float Dt);
	void Drops(const FVector& P, float Spread, const FVector& Velocity, float Jitter, int32 Count, float SizeMin, float SizeMax);
	void Advance(UDinoWaterSubsystem& Water, float Dt, const FVector& Eye);
	virtual bool ShouldTickIfViewportsOnly() const override { return false; }
	/** The fine water mesh round the camera. False if its assets are missing. */
	bool SetPatch(bool bOn, const FVector& At);
	int32 Num() const { return P.Num(); }

private:
	enum EKind : uint8 { Drop, Sheet, Mist };
	struct FParticle { FVector Pos, Vel; float Age, Life, Size, Grow, Drag, Spin, Angle; float Floor; uint8 Kind, Frame; };
	void Fill(UInstancedStaticMeshComponent* C, bool bDrops, const FVector& Eye, float Dt);
	TArray<FParticle> P;
	FRandomStream R;
	UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> DropMesh;
	UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> SheetMesh;
	UPROPERTY() TObjectPtr<class UStaticMeshComponent> Patch;
	friend class UDinoWaterSubsystem;
	bool bAssets = false;
};
