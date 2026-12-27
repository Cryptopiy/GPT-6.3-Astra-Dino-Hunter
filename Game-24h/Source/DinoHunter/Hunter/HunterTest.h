#pragma once
// Test range of the hunter: ground, slopes, logs, water, a stand-in animal, scripted input, numbers. Not used by the game itself.
//   UnrealEditor <project> /Engine/Maps/Entry?game=/Script/DinoHunter.HunterTestMode -game ... -HunScript=file | -HunTest=table,zero,fuzz | -AutoPlay=Hunt      (Docs/HUNTER.md)
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "Dino/Dinosaur.h"
#include "Hunter/HunterPawn.h"
#include "HunterTest.generated.h"

/** A few spheres with a heart that behave a little like an animal: graze, look up, flee, bleed. */
UCLASS()
class AHunterTestDino : public ADinosaur
{
	GENERATED_BODY()
public:
	AHunterTestDino();
	virtual void BeginPlay() override;
	virtual void Tick(float Dt) override;
	virtual bool ReceiveBullet(const FVector& A, const FVector& B, FVector& InOutVelocity, float BulletMassKg, FDinoShotRecord& Record) override;
	virtual EDinoAlarm GetAlarm() const override { return Alarm; }
	virtual FVector EyeLocation() const override { return GetActorTransform().TransformPosition(FVector(330, 0, 330)); }
	virtual FVector ChestLocation() const override { return GetActorTransform().TransformPosition(FVector(95, 0, 175)); }
	virtual float BloodLoss() const override { return Blood; }
	virtual FVector GetVelocity() const override { return Vel; }
	bool bStill = false;
private:
	EDinoAlarm Alarm = EDinoAlarm::Calm;
	FVector Vel = FVector::ZeroVector;
	float Suspicion = 0, Blood = 0, DieIn = -1, Think = 0, Heading = 0, Speed = 0, Fall = 0, StepDist = 0, FleeT = 0;
	FRandomStream Rng;
	UPROPERTY() TArray<TObjectPtr<class UStaticMeshComponent>> Parts;
};

UCLASS()
class AHunterTestMode : public AGameModeBase
{
	GENERATED_BODY()
public:
	AHunterTestMode();
	virtual void InitGame(const FString& MapName, const FString& Options, FString& Error) override;
	virtual void StartPlay() override;
	virtual void Tick(float Dt) override;
private:
	void BuildRange();
	void Tables();
	void Fuzz();
	void Zero();
	float Clock = 0;
	int32 Frame = 0;
	FString Tests;
	bool bRan = false;
};

/** Timed lines "t command args". Holds the controls exactly like a person: only FHunterInput. */
class FHunterScript : public IHunterDriver
{
public:
	bool Load(const FString& File);
	virtual void Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out) override;
private:
	struct FLine { float T; TArray<FString> W; };
	struct FTurn { FVector2D Left; float Time; };
	TArray<FLine> Lines; int32 Next = 0; double T = 0;
	FHunterInput Held; TArray<FTurn> Turns; FVector2D Rest = FVector2D::ZeroVector;
	FString Series; float SeriesEvery = 0, SeriesNext = 0; int32 SeriesNum = 0;
	bool bTrace = false; float TraceNext = 0;
	bool bLookAt = false; FVector LookAt;
	FString Out_;
};
void HunterShot(const FString& Name);
