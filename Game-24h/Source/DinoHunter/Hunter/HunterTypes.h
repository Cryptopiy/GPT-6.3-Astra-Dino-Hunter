#pragma once
// Everything other code needs to know about the hunter: input, options, rifle state for the animation. Docs/HUNTER.md
#include "CoreMinimal.h"
#include "InputCoreTypes.h"
#include "HunterTypes.generated.h"

/** All the hunter can be told in one frame. Keyboard, autopilot and tests go through this struct and nothing else. */
struct DINOHUNTER_API FHunterInput
{
	FVector2D Move = FVector2D::ZeroVector;   // X forward, Y right, -1..1
	FVector2D Look = FVector2D::ZeroVector;   // mouse counts of this frame, X right, Y up
	float Wheel = 0.f;                        // notches of this frame, + = more magnification
	// held
	bool bSprint = false, bJog = false, bAim = false, bFire = false;
	// pressed in this frame
	bool bCrouch = false, bProne = false, bStep = false, bLoad = false, bInspect = false, bExamine = false, bWind = false;
	bool bJournal = false, bMenu = false, bHints = false;
};

UENUM(BlueprintType)
enum class EHunterStance : uint8 { Stand, Crouch, Prone };

UENUM(BlueprintType)
enum class EHunterRiflePhase : uint8
{
	Ready,        // bolt closed (chamber may be empty)
	Trigger,      // finger takes up the slack, the shot breaks at the end
	Recoil,       // shot is gone, stays on target while the button is held
	BoltUp, BoltBack, BoltOpen, BoltForward, BoltDown,
	LoadReach,    // hand to the belt (or takes the cartridge it caught from the chamber) and to the port
	LoadPress,    // thumb presses it in
	LoadReturn,   // hand back to the knob
	DryFire,
	Inspect
};

UENUM(BlueprintType)
enum class EHunterChamber : uint8 { Empty, Live, Case };

/** Moments with a sound or an effect. */
UENUM(BlueprintType)
enum class EHunterRifleEvent : uint8
{
	Raise, Lower, OnEye, TriggerPull, Shot, DryClick, BoltUnlocked, BoltBack, CaseEjected, CartridgeCaught, CartridgeStripped,
	BoltForward, BoltLocked, LoadReach, CartridgeIn, LoadReturn, InspectStart, InspectEnd, Zoom
};

/** Read only state for the first person animation (hands, bolt, cartridge). Valid after the pawn has ticked. */
USTRUCT(BlueprintType)
struct DINOHUNTER_API FRifleAnimState
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly, Category = Rifle) EHunterRiflePhase Phase = EHunterRiflePhase::Ready;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float PhaseTime = 0.f;       // 0..1 through the phase
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float PhaseLength = 0.f;     // seconds
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float BoltAngle = 0.f;       // 0 locked .. 1 handle fully up (66 deg)
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float BoltTravel = 0.f;      // 0 closed .. 1 fully back (108 mm)
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float Trigger = 0.f;         // 0..1
	UPROPERTY(BlueprintReadOnly, Category = Rifle) bool bCocked = true;         // cocking piece out at the shroud
	UPROPERTY(BlueprintReadOnly, Category = Rifle) EHunterChamber Chamber = EHunterChamber::Live;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) int32 Magazine = 3;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) bool bFeeding = false;       // a cartridge rides in front of the bolt (BoltForward)
	UPROPERTY(BlueprintReadOnly, Category = Rifle) bool bExtracting = false;    // case or cartridge hangs on the bolt face (BoltBack)
	UPROPERTY(BlueprintReadOnly, Category = Rifle) bool bCartridgeInHand = false;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) bool bCaughtFromChamber = false; // LoadReach is short: the round was caught, not taken from the belt
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float AimBlend = 0.f;        // eased 0 hip .. 1 eye behind the ocular
	UPROPERTY(BlueprintReadOnly, Category = Rifle) bool bScoped = false;        // the main view is the picture of the scope: hide the first person meshes
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float SprintBlend = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float LowerBlend = 0.f;      // muzzle taken down in front of an obstacle, on a vault, in deep water
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float WorkBlend = 0.f;       // rifle tilted for loading or bolt work off the eye
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float LoadBlend = 0.f;       // part of WorkBlend: turned so that the port is seen, 1 while a cartridge goes in
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float InspectBlend = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float CrouchBlend = 0.f;     // 0 stand, 1 crouch, 2 prone
	UPROPERTY(BlueprintReadOnly, Category = Rifle) FVector2D Sway = FVector2D::ZeroVector;      // deg, yaw right / pitch up
	UPROPERTY(BlueprintReadOnly, Category = Rifle) FVector2D LookLag = FVector2D::ZeroVector;   // deg, rifle behind the view
	UPROPERTY(BlueprintReadOnly, Category = Rifle) FVector RecoilOffset = FVector::ZeroVector;  // cm in view space (x negative = back)
	UPROPERTY(BlueprintReadOnly, Category = Rifle) FRotator RecoilRotation = FRotator::ZeroRotator;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) FVector2D EyeOffset = FVector2D::ZeroVector; // eye beside the optical axis, 1 = radius of the ocular
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float Magnification = 4.f;
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float StepPhase = 0.f;       // 0..1 over two steps, left foot lands at 0, right at 0.5
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float StepAmount = 0.f;      // 0 standing .. 1 walk .. 2 sprint
	UPROPERTY(BlueprintReadOnly, Category = Rifle) float Breath = 0.f;          // -1..1
	/** Rifle root (grip, +X muzzle, +Y right, +Z up) in view space, all of the above already applied. The view is the hip camera. */
	UPROPERTY(BlueprintReadOnly, Category = Rifle) FTransform RifleInView;
};

/** Sizes of the rifle model. The first person agent replaces the defaults from rifle_rig.json (ADinoHunterPawn::SetRifleGeometry). cm, rifle space. */
USTRUCT(BlueprintType)
struct DINOHUNTER_API FHunterRifleGeometry
{
	GENERATED_BODY()
	UPROPERTY() FVector Ocular = FVector(-.3, 0, 8.78);     // centre of the ocular lens, on the optical axis
	UPROPERTY() float OcularRadius = 1.865f;               // clear radius
	UPROPERTY() FVector Muzzle = FVector(81, 0, 4.5);
	UPROPERTY() FVector Ejection = FVector(18.5, 1.4, 5.3);
};

enum class EHunterKey : uint8 { Forward, Back, Left, Right, Sprint, Jog, Crouch, Prone, Step, Aim, Fire, Load, Inspect, Examine, Wind, Journal, Menu, Hints, ZoomIn, ZoomOut, Num };

/** Options a person may change. Saved to Saved/hunter_user.json by FHunterConfig::SaveUser. */
struct DINOHUNTER_API FHunterOptions
{
	float Sensitivity = 1.f, ScopeSensitivity = 1.f, HeadMotion = 1.f, Fov = 66.f, BulletCameraChance = 0.3f;
	bool bInvertLook = false, bBulletCamera = true;
	TArray<FKey> Keys[int32(EHunterKey::Num)];
};

/** Content/Data/hunter.json */
struct DINOHUNTER_API FHunterConfig
{
	static FHunterConfig& Get();
	static const TCHAR* KeyName(EHunterKey K);
	void Load();
	void SaveUser() const;

	FHunterOptions Options;
	float Walk, Jog, Sprint, Crouch, Prone, AimFactor, BackFactor, SideFactor, EyeStand, EyeCrouch, EyeProne, MaxSlope, StepHeight, VaultHeight, WadeStop, DegPerCount;
	float SprintSeconds, RecoverSeconds, HeartRest, BreathHold;
	float SwBreath, SwDrift, SwTremor, SwHeart, SwCrouch, SwProne, SwHold;
	int32 Magazine;
	float Raise, Lower, TriggerTime, RecoilHold, BoltUp, BoltBack, BoltOpen, BoltForward, BoltDown, LoadReach, LoadCaught, LoadPress, LoadReturn, LoadWait, Inspect, KickPitch, KickYaw, KickKeep;
	float ScopeMin, ScopeMax, ScopeStart, EyeDistance;
	float MuzzleVelocity, BulletMass, BcG7, Zero, SightHeight, SpreadMrad;
	float NCrouch, NWalk, NJog, NSprint, NProne, NBush, NWater, NBolt, NCartridge, NShot;
	FHunterRifleGeometry Geometry;
private:
	FHunterConfig() { Load(); }
	void ReadUserPart(const TSharedPtr<class FJsonObject>& Root);
};
