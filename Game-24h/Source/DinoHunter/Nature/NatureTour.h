#pragma once
// Look development of the nature team: live values and a camera tour. Not in Shipping. Docs/NATURE.md, "Looking at the light".
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "NatureTour.generated.h"

/** Value of a named knob of the look: the default from the code unless `dino.Tune Name Value` changed it. */
#if UE_BUILD_SHIPPING
FORCEINLINE float NatTune(const TCHAR*, float Default) { return Default; }
#else
float NatTune(const TCHAR* Name, float Default);
#endif

/** -LookTour=file.json together with -Shot -ShotEvery: every step has its own camera, hour, season, weather and console commands. */
UCLASS()
class UNatureTour : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& W) override;
	virtual void Tick(float Dt) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UNatureTour, STATGROUP_Tickables); }
private:
	void Begin(int32 I);
	TArray<TSharedPtr<class FJsonValue>> Steps;
	UPROPERTY(Transient) TObjectPtr<class ACameraActor> Camera;
	int32 Now = -1; bool bOwnCamera = false;
	double GpuSum = 0, CpuSum = 0; int32 GpuNum = 0; double LastT = 0;
};
