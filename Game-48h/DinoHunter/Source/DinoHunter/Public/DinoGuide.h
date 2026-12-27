// Short advice for somebody who plays for the first time: one line at the top of the picture, each at the moment it is needed.
// It also tells from where a voice comes, and leads back to life when nothing has been seen or heard for a while.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoGuide.generated.h"

class ADinoAnimal;
class ADinoHunterCharacter;
struct FDinoNoise;

UCLASS()
class DINOHUNTER_API UDinoGuide : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoGuide* Get(const UObject* WorldContext);
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** A new hunt starts with the first steps, a continued one only with what the moment asks for. */
	void Begin(bool bNew);
	void Stop();
	/** The line, keys stand in square brackets. */
	const FString& Text() const { return Line; }
	float Alpha() const;
	void Say(const FString& Text, float Seconds);
	/** "слева, метрах в двухстах" as seen by the hunter. */
	static FString Bearing(const ADinoHunterCharacter& H, const FVector& To, bool bDistance = true);

private:
	bool Once(const TCHAR* Key);
	void Heard(const FDinoNoise& N);
	void Look(ADinoHunterCharacter& H);
	void Moments(ADinoHunterCharacter& H);

	bool bOn = false, bFirst = false;
	float T = 0.f, Shown = 0.f, Length = 0.f, LookIn = 0.f;
	FString Line, NextLine;
	float NextLength = 0.f;
	TSet<FName> Said;
	FVector From = FVector::ZeroVector;
	double LastLife = 0.0, LastVoice = -100.0, LastDread = -1000.0, LastDown = -1000.0, LastDry = -1000.0, LastDeep = -1000.0, LastAsk = -1000.0;
	int32 EventsRead = 0, Blocked = 0;
	float WasLife = 1.f, Swimming = 0.f;
	FDelegateHandle NoiseHandle;
};
