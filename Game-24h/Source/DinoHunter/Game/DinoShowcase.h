#pragma once
// -Scene=Showcase: one animal close up, living, then all its actions one after another. The rifle showcase belongs to FP/.
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Capture/DinoSceneParams.h"
#include "DinoShowcase.generated.h"

class ADinosaur;

UCLASS()
class DINOHUNTER_API ADinoShowcase : public AActor
{
	GENERATED_BODY()
public:
	ADinoShowcase();
	void Begin(EDinoSpecies Species, const FVector& Feet, float Yaw);
	/** One animal of a staged scene (Content/Data/sets.json): {"species","pos":[x,y] m,"yaw","id","age":"calf|adult|old","coat","size","to":[x,y],"gaze":true,"do":[["graze_low",6],["walk",5,1.3]]}. Repeats its programme. */
	bool BeginSet(const TSharedPtr<class FJsonObject>& Animal, int32 Index);
	virtual void Tick(float Dt) override;
	ADinosaur* Animal() const { return Star; }
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
private:
	struct FStep { FName Action; float Time; float Speed; float Turn; FString Say; };
	TArray<FStep> Steps;
	UPROPERTY() TObjectPtr<ADinosaur> Star;
	FVector Home = FVector::ZeroVector; float HomeYaw = 0.f;
	int32 At = -1, SpokenStep = -1; float T = 0.f, Len = 0.f; bool bStarted = false;
	void Next();
	float SetAge = 0.f; bool bStood = false;
	bool bSet = false, bSetGaze = false, bSetTo = false; FVector SetTo = FVector::ZeroVector;
};
