// Everything beyond the 4 km landscape: the twin peaks, ridges and their forests.
// Tiles are listed in Content/WorldData/far.json: {"tiles": [{"mesh": "/Game/World/Far/SM_Far_00", "pos": [x, y, z]}]}.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoFar.generated.h"

class UStaticMeshComponent;

UCLASS(NotPlaceable)
class DINOWORLD_API ADinoFar : public AActor
{
	GENERATED_BODY()
public:
	ADinoFar();
	virtual void BeginPlay() override;

	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Tiles;
};
