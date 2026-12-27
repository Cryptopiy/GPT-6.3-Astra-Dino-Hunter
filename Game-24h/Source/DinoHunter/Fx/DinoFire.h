#pragma once
// Burning wood: flames, sparks, smoke, light. Put the component (or the actor) in the middle of the logs, ~8 cm above the ground.
#include "CoreMinimal.h"
#include "Components/SceneComponent.h"
#include "GameFramework/Actor.h"
#include "DinoFire.generated.h"

UCLASS(ClassGroup = Dino, meta = (BlueprintSpawnableComponent))
class DINOHUNTER_API UDinoFireComponent : public USceneComponent
{
	GENERATED_BODY()
public:
	UDinoFireComponent();
	/** Radius of the burning wood in cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Fire) float Radius = 24.f;
	/** 0 embers only .. 1 a good evening fire .. 1.5 fresh wood */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Fire) float Strength = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Fire) float LightCandela = 95.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Fire) bool bSmoke = true;
	/** 0..1.4, the brightness of this moment (for embers in the camp's materials and for the crackle). */
	UFUNCTION(BlueprintCallable, Category = Fire) float Flicker() const { return FlickerNow; }
	/** A log falls or the hunter pokes the fire: a swarm of sparks. */
	UFUNCTION(BlueprintCallable, Category = Fire) void Poke(float Amount = 1.f);
	UFUNCTION(BlueprintCallable, Category = Fire) void Advance(float Dt);
	virtual void TickComponent(float Dt, ELevelTick T, FActorComponentTickFunction* F) override;
	virtual void OnUnregister() override;
private:
	UPROPERTY(Transient) TObjectPtr<class UPointLightComponent> Light;
	float FlameDebt = 1.f, SmokeDebt = 0.f, SparkDebt = 0.f, Clock = 0.f, FlickerNow = 1.f;
	int32 Slot = 0; bool bFirst = true;
	FRandomStream R = FRandomStream(4711);
	void Spark(float Speed);
};

UCLASS()
class DINOHUNTER_API ADinoFire : public AActor
{
	GENERATED_BODY()
public:
	ADinoFire() { Fire = CreateDefaultSubobject<UDinoFireComponent>(TEXT("Fire")); RootComponent = Fire; }
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = Fire) TObjectPtr<UDinoFireComponent> Fire;
};
