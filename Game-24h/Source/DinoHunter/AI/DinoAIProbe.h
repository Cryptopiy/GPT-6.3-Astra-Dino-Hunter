#pragma once
// Test of the living reserve in the real game: plays a list of scenes one after the other in one process (Scripts/ai/probe.py, Docs/EVENTS.md).
// -AIProbe with -Shot=<folder>/s.png reads <folder>/jobs.txt, one line per scene: seconds|name|command line of that scene. Does nothing without the parameter.
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoAIProbe.generated.h"

UCLASS()
class DINOHUNTER_API UDinoAIProbe : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Tick(float Dt) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoAIProbe, STATGROUP_Tickables); }
private:
	struct FScene { float Seconds = 60.f; FString Name, Line; };
	TArray<FScene> Scenes; int32 At = -1; double Until = -1.0; bool bRead = false;
	void Start(const FScene& S);
};
