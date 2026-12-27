#pragma once
// Records small sound scenes to WAV without a window: -game -nullrhi -deterministicaudio -SndTest=forest_day,river_walk -SndOut=<folder>. See Docs/SOUND_RUNTIME.md
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoSoundTest.generated.h"

UCLASS()
class UDinoSoundTest : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game; }
	virtual void Tick(float Dt) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoSoundTest, STATGROUP_Tickables); }
private:
	struct FScene { FString Name; float Seconds; TFunction<void()> Begin; TFunction<void(float, float)> Run; };
	TArray<FScene> Scenes, Todo;
	int32 Cur = -1; float T = 0; bool bRec = false, bInit = false; double Wall = 0, Cost = 0; int32 CostN = 0, PeakVoices = 0;
	FString OutDir;
	UPROPERTY() TObjectPtr<class ACameraActor> Cam;
	TSharedPtr<class FDinoSndTap, ESPMode::ThreadSafe> Tap;
	class UDinoSoundSubsystem* S = nullptr;
	TArray<FString> Marks;
	int32 Step = 0; float Next = 0;
	void Build();
	void Reset();
	void Env(float Hour, float Season, float Rain = 0, float Wind = 1.6f, float Snow = 0, float Ice = 0);
	void Look(double X, double Y, float Yaw, float Up = 1.62f);
	void Mark(const FString& M);
	FVector At(double X, double Y, float Up = 0.f) const;
};
