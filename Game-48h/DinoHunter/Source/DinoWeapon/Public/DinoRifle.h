// The rifle in the hunter's hands. The player (or the autoplayer) only presses and releases; everything visible, audible and
// ballistic happens here. Attached to the first-person camera.
#pragma once

#include "CoreMinimal.h"
#include "Components/SceneComponent.h"
#include "DinoBullet.h"
#include "DinoRifle.generated.h"

UENUM()
enum class EDinoRifleState : uint8 { Carry, Raise, Aim, Fire, BoltOpen, BoltClose, ReloadStart, ReloadRound, ReloadEnd, Inspect, Sprint, DryFire, Lowered };

/** What the camera must do for the rifle this frame. */
struct FDinoRifleView
{
	float FovDeg = 75.f;            // horizontal field of view of the main camera
	FRotator CameraKick = FRotator::ZeroRotator;   // recoil, bolt tugs, breathing: added to the control rotation
	float AimAlpha = 0.f;           // 0 carry .. 1 eye at the scope
	float ScopeAlpha = 0.f;         // 0 .. 1 picture through the scope is shown
	float LensDistance = 9.f;       // cm from the eye to the glass that carries the picture
	float Magnification = 1.f;
};

UCLASS(ClassGroup = Dino)
class DINOWEAPON_API UDinoRifleComponent : public USceneComponent
{
	GENERATED_BODY()
public:
	UDinoRifleComponent();

	// Input
	void SetAim(bool bOn) { bWantAim = bOn; }
	void SetTrigger(bool bDown);
	void SetHoldBreath(bool bOn) { bWantBreath = bOn; }
	void SetSprint(bool bOn) { bWantSprint = bOn; }
	void RequestReload();
	void RequestInspect();
	void Zoom(int32 Steps);
	/** Body motion that the rifle reacts to: velocity in camera space, turn rate, stance 0 standing .. 1 prone, breath 0..1. */
	void SetBodyMotion(const FVector& LocalVelocity, const FRotator& TurnRate, float Stance, float Exertion);

	// State
	EDinoRifleState RifleState() const { return State; }
	const FDinoRifleView& View() const { return ViewOut; }
	/** With the eye on the glass the main view itself is magnified and the rim and the soft surroundings are painted around it. Called by the camera of the hunter. */
	void ThroughScope(struct FMinimalViewInfo& Out);
	int32 RoundsInMagazine() const { return Magazine; }
	bool ChamberLoaded() const { return bChamber; }
	int32 RoundsCarried() const { return Carried; }
	/** The store in the camp: the belt is full again. */
	void Restock(int32 Rounds = 20) { Carried = FMath::Max(Carried, Rounds); }
	float BreathLeft() const { return Breath; }
	/** Something solid stands before the muzzle: the rifle is drawn in with the muzzle up, no aim and no shot. */
	bool IsBlocked() const;
	bool IsBusy() const { return State != EDinoRifleState::Carry && State != EDinoRifleState::Aim; }

	DECLARE_MULTICAST_DELEGATE_ThreeParams(FOnShot, const FVector& /*muzzle*/, const FVector& /*direction*/, uint32 /*shot id*/);
	FOnShot OnShot;

	/** Showcase: plays every animation one after another. */
	void PlayShowcase();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* Fn) override;

protected:
	EDinoRifleState State = EDinoRifleState::Carry;
	FDinoRifleView ViewOut;
	bool bWantAim = false, bWantBreath = false, bWantSprint = false;
	int32 Magazine = 4;
	bool bChamber = true;
	int32 Carried = 20;
	float Breath = 1.f;

private:
	UPROPERTY() TObjectPtr<class UMaterialInstanceDynamic> ThroughMat;
	TSharedPtr<struct FDinoRifleAnim> Anim;
	void StartClip(FName Clip, EDinoRifleState Next, float Blend = .085f);
	void AdvanceState();
	void FireNow(bool bScoped);
	void Marker(FName What);
	void Pose(float Dt);
	void Weigh(float Dt);
	void Eject();
	void UpdateOptic();
};
