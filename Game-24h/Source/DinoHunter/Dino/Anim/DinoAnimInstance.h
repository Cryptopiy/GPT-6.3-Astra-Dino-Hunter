#pragma once
#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "DinoAnimInstance.generated.h"

struct FDinoMotionState;

/** Runs dino::Animal::Animate on an animation worker thread and writes the pose. No graph. Set up by UDinoMotion. */
USTRUCT()
struct FDinoAnimProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()
	FDinoAnimProxy() {}
	FDinoAnimProxy(UAnimInstance* I) : FAnimInstanceProxy(I) {}
	TSharedPtr<FDinoMotionState> State;
	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual bool Evaluate(FPoseContext& Output) override;
};

UCLASS(Transient, NotBlueprintable)
class DINOHUNTER_API UDinoAnimInstance : public UAnimInstance
{
	GENERATED_BODY()
public:
	TSharedPtr<FDinoMotionState> State;
protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FDinoAnimProxy(this); }
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* P) override { delete P; }
};
