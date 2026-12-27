// A square of forest on an empty map with sun and sky: speed measurements and pictures of trees without the reserve.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoForestBench.generated.h"

UCLASS(NotPlaceable)
class ADinoForestBench : public AActor
{
	GENERATED_BODY()
public:
	ADinoForestBench();
	virtual void Tick(float DeltaTime) override;
	void Build();

	UPROPERTY(EditAnywhere, Category = Bench) FString Meshes;          // paths separated by commas
	UPROPERTY(EditAnywhere, Category = Bench) FString Weights;         // relative numbers, same order
	UPROPERTY(EditAnywhere, Category = Bench) FString Occluders;       // same order, may be empty
	UPROPERTY(EditAnywhere, Category = Bench) int32 Count = 1000;
	UPROPERTY(EditAnywhere, Category = Bench) float PerHa = 800.f;
	UPROPERTY(EditAnywhere, Category = Bench) float ClearM = 2.f;      // no trunk closer to the origin
	UPROPERTY(EditAnywhere, Category = Bench) float TileM = 256.f;
	UPROPERTY(EditAnywhere, Category = Bench) float ScaleMin = 0.8f;
	UPROPERTY(EditAnywhere, Category = Bench) float ScaleMax = 1.15f;
	UPROPERTY(EditAnywhere, Category = Bench) float SunPitch = -38.f;
	UPROPERTY(EditAnywhere, Category = Bench) float SunYaw = 150.f;
	UPROPERTY(EditAnywhere, Category = Bench) float Ev = 12.f;
	UPROPERTY(EditAnywhere, Category = Bench) float Fog = 0.004f;
	UPROPERTY(EditAnywhere, Category = Bench) bool bLight = true;
};
