#pragma once
#include "CoreMinimal.h"
#include "Engine/EngineCustomTimeStep.h"
#include "DinoCaptureTimeStep.generated.h"

/** Runs the game by the clip clock instead of the wall clock (works in Shipping too, unlike -UseFixedTimeStep). */
UCLASS()
class UDinoCaptureTimeStep : public UEngineCustomTimeStep
{
	GENERATED_BODY()
public:
	virtual bool Initialize(UEngine*) override { return true; }
	virtual void Shutdown(UEngine*) override {}
	virtual bool UpdateTimeStep(UEngine*) override;
	virtual ECustomTimeStepSynchronizationState GetSynchronizationState() const override { return ECustomTimeStepSynchronizationState::Synchronized; }
};
