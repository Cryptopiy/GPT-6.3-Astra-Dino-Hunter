// Spawns the parts of the reserve on any map that holds the landscape. Parts are independent: switch one off with
// -NoSky -NoWater -NoScatter -NoFar while testing.
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoReserve.generated.h"

UCLASS()
class DINOWORLD_API UDinoReserveSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }
	/** True when every part has built itself: loading screens, screenshots and the recorder wait for it. */
	bool IsReady() const { return PendingParts <= 0; }
	void PartStarted() { ++PendingParts; }
	void PartReady() { --PendingParts; }

	UPROPERTY(Transient) TObjectPtr<class ADinoSky> Sky;
	UPROPERTY(Transient) TObjectPtr<class ADinoWater> Water;
	UPROPERTY(Transient) TObjectPtr<class ADinoScatter> Scatter;
	UPROPERTY(Transient) TObjectPtr<class ADinoFar> Far;

private:
	int32 PendingParts = 0;
};
