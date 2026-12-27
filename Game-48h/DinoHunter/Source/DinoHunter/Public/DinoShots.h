// Still pictures for look development: -Shots=file.json makes the game take a list of screenshots and exit.
// Format and examples: Docs/SHOTS.md
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoShots.generated.h"

class ACameraActor;
class FJsonObject;

UCLASS()
class DINOHUNTER_API UDinoShotSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

private:
	void Begin(int32 Index);
	void BuildStudio(const TSharedPtr<FJsonObject>& J);
	void SpawnThings(const TArray<TSharedPtr<class FJsonValue>>& List);
	TSharedPtr<FJsonObject> Merged(int32 Index) const;

	TSharedPtr<FJsonObject> Root;
	TArray<TSharedPtr<FJsonObject>> Shots;
	FString OutDir;
	int32 Current = -1;
	int32 Frame = 0;
	int32 Warm = 60;
	int32 Repeat = 1, RepeatEvery = 1, RepeatDone = 0;
	int32 Stage = 0;
	double T0 = 0.0;
	FString Pending;
	UPROPERTY(Transient) TObjectPtr<ACameraActor> Camera;
	UPROPERTY(Transient) TArray<TObjectPtr<AActor>> Spawned;
	bool bStudio = false;
};
