#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "GameFramework/HUD.h"
#include "DinoCaptureTest.generated.h"

/** Stage of /Game/CapTest/CapTest: proves that clips are smooth and in sync (Scripts/capture/check_clip.py reads the result).
 *  A bar moves sideways at constant speed, a white panel flashes together with a click every second, the HUD writes the clip frame as squares. */
UCLASS()
class ADinoCaptureTest : public AActor
{
	GENERATED_BODY()
public:
	ADinoCaptureTest();
	virtual void Tick(float Dt) override;
	virtual void BeginPlay() override;
	UPROPERTY(VisibleAnywhere, Category = "Test") TObjectPtr<class USceneComponent> Root;
	UPROPERTY(VisibleAnywhere, Category = "Test") TObjectPtr<class UStaticMeshComponent> Bar;
	UPROPERTY(VisibleAnywhere, Category = "Test") TObjectPtr<class UStaticMeshComponent> Panel;
	UPROPERTY(EditAnywhere, Category = "Test") TObjectPtr<class USoundBase> Click;
	UPROPERTY(EditAnywhere, Category = "Test") TObjectPtr<class AActor> ViewFrom;
	/** Something with a species tag that walks a circle, for the Follow and Orbit cameras. */
	UPROPERTY(EditAnywhere, Category = "Test") TObjectPtr<class AActor> Walker;
};

UCLASS()
class ADinoCaptureTestHUD : public AHUD
{
	GENERATED_BODY()
public:
	virtual void DrawHUD() override;
};
