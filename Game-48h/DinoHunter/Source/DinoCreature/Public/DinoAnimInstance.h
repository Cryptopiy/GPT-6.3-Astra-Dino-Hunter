// Native animation: no blueprint, no graph. The actor hands over a snapshot of the body, the worker thread turns it into bones.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "DinoBody.h"
#include "DinoAnimInstance.generated.h"

USTRUCT()
struct FDinoAnimProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()
	FDinoAnimProxy() {}
	FDinoAnimProxy(UAnimInstance* I) : FAnimInstanceProxy(I) {}

	FDinoPose Pose;
	FDinoBodyFrame Frame;
	const FDinoSpeciesData* Data = nullptr;
	int32 Seed = 0;
	bool bFresh = false, bCheap = false, bFrozen = false;
	TArray<FTransform> Cs;                    // component space, by mesh bone

protected:
	virtual void Update(float Dt) override;
	virtual void UpdateAnimationNode(const FAnimationUpdateContext& Context) override { UpdateCounter.Increment(); }
	virtual bool Evaluate(FPoseContext& Output) override;
};

UCLASS(Transient, NotBlueprintable)
class DINOCREATURE_API UDinoAnimInstance : public UAnimInstance
{
	GENERATED_BODY()
public:
	/** Game thread, before the mesh ticks. */
	void Push(const FDinoSpeciesData* Data, const FDinoBodyFrame& Frame, int32 Seed, bool bCheap);
	/** The carcass keeps this pose from now on. */
	void Freeze(const TArray<FTransform>& Cs);
	virtual void NativeUpdateAnimation(float Dt) override;

protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FDinoAnimProxy(this); }

private:
	FDinoBodyFrame Pending;
	const FDinoSpeciesData* Data = nullptr;
	TArray<FTransform> Frozen;
	int32 Seed = 0;
	bool bFresh = false, bCheap = false;
};
