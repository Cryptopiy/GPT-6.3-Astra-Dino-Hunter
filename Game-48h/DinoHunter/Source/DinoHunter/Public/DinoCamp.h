// The hunter's camp by the lake: table with the journal, fire, tent, seat. Placed on the real ground around PlaceCenter(Camp).
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoCamp.generated.h"

class UPointLightComponent;
class UStaticMeshComponent;
class UMaterialInstanceDynamic;

UCLASS(NotPlaceable)
class DINOHUNTER_API ADinoCamp : public AActor
{
	GENERATED_BODY()
public:
	ADinoCamp();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;
	FVector Fire() const { return FirePos; }
	/** 0 embers .. 1 full flames. By day and in the rain the fire burns low. */
	float Level() const { return FireLevel; }

private:
	UStaticMeshComponent* Put(const TCHAR* Mesh, const FVector& Metres, float YawDeg, float SinkCm = 0.f, const TCHAR* Tag = nullptr, float AboveCm = -1.f);
	void Fit(UStaticMeshComponent* C, float YawDeg);

	UPROPERTY(Transient) TObjectPtr<UPointLightComponent> FireLight;
	UPROPERTY(Transient) TObjectPtr<UPointLightComponent> LampLight;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Embers;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Cards;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> CardMats;
	UPROPERTY(Transient) TObjectPtr<UStaticMeshComponent> LampFlame;
	FTransform Frame;
	FVector FirePos = FVector::ZeroVector;
	float FireLevel = 0.6f;
	bool bToldSound = false;
};
