// Look development of water and marks. Spawned by a -Shots file ("class": "/Script/DinoWorld.DinoFxTest", "props": {"Mode": "Legs"})
// or by the switch -TestFx, which puts everything in a row in front of the viewpoint River. Never used by the game itself.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoFxTest.generated.h"

class UStaticMeshComponent;

UCLASS(NotPlaceable)
class DINOWORLD_API ADinoFxTest : public AActor
{
	GENERATED_BODY()
public:
	ADinoFxTest();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;

	/** Stage (stand-in ground, sun and peaks), Legs (walks along +X of the actor), Stand (drinking animal), Splash, Bullet, Impact, Dust,
	 *  Smoke, Blood, Tracks, Thump, Row (all). */
	UPROPERTY() FString Mode = TEXT("Row");
	UPROPERTY() float Every = 1.f;        // seconds between two events
	UPROPERTY() float SpeedCms = 130.f;
	UPROPERTY() float Size = 40.f;
	UPROPERTY() int32 Kind = 0;           // surface for Impact and Dust, print for Tracks

private:
	void BuildStage();
	void Fire(const FString& What, const FVector& P, const FVector& Fwd);
	void PlaceTracks(const FVector& P, float YawDeg, int32 PrintKind, bool bSnow);
	void TickLegs(float Dt, bool bWalk);
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Legs;
	UPROPERTY(Transient) TArray<TObjectPtr<UObject>> Keep;
	TArray<FVector> LastFoot;
	float Age = 0.f, Next = 0.05f;
	int32 Count = 0;
	bool bPlaced = false;
};
