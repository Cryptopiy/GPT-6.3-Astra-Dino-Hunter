#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Dom/JsonObject.h"
#include "DinoFolBench.generated.h"

class UPrimitiveComponent;

/** Foliage/performance bench. Dormant unless the game is started with -FolBench=<json>.
 *  Builds a scene from the json, runs a list of settings, writes one csv and one picture per run, then quits. See Docs/FOLIAGE_TECH.md. */
UCLASS()
class DINOHUNTER_API UDinoFolBench : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& World) override;
	virtual void Tick(float Dt) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoFolBench, STATGROUP_Tickables); }
private:
	void BuildScene();
	void SpawnType(const TSharedPtr<FJsonObject>& T);
	void BeginRun();
	void EndRun();
	void SetCVars(const TSharedPtr<FJsonObject>& O, TMap<FString, FString>* Saved);

	TSharedPtr<FJsonObject> Root;
	FString OutDir;
	UPROPERTY() TObjectPtr<AActor> Holder;
	UPROPERTY() TObjectPtr<AActor> Forest;
	UPROPERTY() TObjectPtr<class ACameraActor> Cam;
	UPROPERTY() TObjectPtr<class ADirectionalLight> Sun;
	UPROPERTY() TArray<TObjectPtr<UObject>> Keep;
	TMap<FString, TArray<TWeakObjectPtr<UPrimitiveComponent>>> Comps;
	TMap<FString, FString> SavedCVars;
	FVector CamStart = FVector::ZeroVector, CamVel = FVector::ZeroVector;
	FRotator CamRot = FRotator::ZeroRotator;
	double YawRate = 0, SunRate = 0, SunStep = 0, SunAcc = 0;
	FRotator SunRot = FRotator(-38, 60, 0);
	int32 Run = -1, State = 0, Frames = 0, WantFrames = 200;
	double T = 0, Warm = 4, Boot = 0;
	int32 Quiet = 0;
};
