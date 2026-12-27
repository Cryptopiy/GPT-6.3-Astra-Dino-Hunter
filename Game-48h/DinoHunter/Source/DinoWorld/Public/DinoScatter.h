// All plants, trees, rocks and dead wood of the reserve: permanent instances plus undergrowth streamed around the viewer.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoScatter.generated.h"

UCLASS(NotPlaceable)
class DINOWORLD_API ADinoScatter : public AActor
{
	GENERATED_BODY()
public:
	ADinoScatter();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

	/** Tall leaves in loaded cells. Only for evaluating a cut, never for gameplay collision. */
	float BrushInFrame(const FVector& Eye, const FVector& Subject) const;

private:
	// The streaming worker only owns immutable numbers. UObject lifetimes stay on the game thread.
	UPROPERTY(Transient) TArray<TObjectPtr<UObject>> Resources;
	TSharedPtr<struct FDinoScatterState> Data;
};
