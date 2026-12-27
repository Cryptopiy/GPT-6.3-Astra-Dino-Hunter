// -Play=<file.txt>: a hand at the keyboard and the mouse for tests. Every line goes through the ordinary input path of Slate,
// so menus, focus, capture and Enhanced Input behind it are the real ones. The cursor of the system is never moved. COMMANDS.md describes the file.
#pragma once

#include "CoreMinimal.h"
#include "InputCoreTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoPlay.generated.h"

class ADinoHunterCharacter;

UCLASS()
class DINOHUNTER_API UDinoPlay : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game; }
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableWhenPaused() const override { return true; }
	virtual TStatId GetStatId() const override;

private:
	struct FStep { float At = 0.f; bool bAfter = false; TArray<FString> Words; int32 Line = 0; };
	struct FGlide { FVector2D Left = FVector2D::ZeroVector; float Time = 0.f; };
	void Do(const FStep& S);
	bool Waited(const FStep& S);
	void Key(const FKey& K, bool bDown);
	void Button(const FKey& K, bool bDown, const FVector2D& At);
	void Turn(const FVector2D& Pixels);
	void MoveTo(const FVector2D& At);
	FVector2D Screen(float X, float Y) const;
	FVector2D Middle() const { return Screen(640.f, 360.f); }
	bool FindTarget(const TArray<FString>& W, FVector& Out) const;
	void TickAim(float Dt);
	void StopWalk();
	bool Hunt(const TArray<FString>& Prey, float Dt);
	void EndHunt();
	void Sidestep(float Dt);
	void Report(ADinoHunterCharacter* H);

	TArray<FStep> Steps;
	int32 Next = 0;
	float Clock = 0.f, LastDone = 0.f, Shift = 0.f, WaitLeft = -1.f, ReportIn = 0.f, ReportEvery = 1.f;
	FString Out;
	TArray<FGlide> Glides;
	FVector2D Rest = FVector2D::ZeroVector;            // parts of a pixel not sent yet
	TArray<FString> AimWords;
	float AimLeft = 0.f, Slow = 0.f, SideLeft = 0.f;
	bool bGo = false;
	FKey Side;
	int32 Steps2 = 0;
	int32 HuntPhase = 0;
	float HuntT = 0.f, HuntLost = 0.f;
	FVector2D AimSpeed = FVector2D::ZeroVector;
	TArray<TPair<float, FKey>> Lift;                   // keys and buttons of a tap to let go
	TArray<FKey> Held;
	TSet<FKey> Buttons;
	FVector2D Cursor = FVector2D::ZeroVector;
	FVector2D DragTo = FVector2D::ZeroVector;
	float DragLeft = 0.f;
};
