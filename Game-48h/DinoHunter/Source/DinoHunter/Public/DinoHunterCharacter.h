// The hunter: first person body, movement on the real terrain, breath, steps, torch, wounds and things he can use.
// Player, autoplayer and tests act only through the Input* functions.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "DinoJournal.h"
#include "DinoWorldFx.h"
#include "GameFramework/Pawn.h"
#include "DinoHunterCharacter.generated.h"

class UCameraComponent;
class UCapsuleComponent;
class USpotLightComponent;
class UPointLightComponent;
class UDinoRifleComponent;
class UDinoAutoPlayer;
class ADinoAnimal;
struct FDinoTrunk;
struct FDinoShotRecord;

enum class EDinoStance : uint8 { Stand, Crouch, Prone };

/** What holds the body: in anything but Free the movement keys do nothing. */
enum class EDinoBody : uint8 { Free, Kneel, KnockedDown, Dying, Dead, Resting, Inspecting, Away };

/** What the E key would do now. */
struct FDinoUse
{
	enum EKind : uint8 { None, Animal, Fire, Book, Track, Blood } Kind = None;
	FVector Pos = FVector::ZeroVector;
	TWeakObjectPtr<ADinoAnimal> Beast;
	FDinoTrack Print;
	FDinoBloodDrop Drop;
};

UCLASS()
class DINOHUNTER_API ADinoHunterCharacter : public APawn
{
	GENERATED_BODY()
public:
	ADinoHunterCharacter();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaTime) override;
	virtual void CalcCamera(float DeltaTime, struct FMinimalViewInfo& OutResult) override;

	// Input. Move: X forward, Y right, -1..1. Look: degrees, yaw to the right and pitch up.
	void InputMove(const FVector2D& V) { WantMove = V; }
	void InputLook(float YawDeg, float PitchDeg);
	void InputShift(bool bOn) { bShift = bOn; }              // sprint, or hold the breath while aiming
	void InputJump();
	void InputCrouch();
	void InputProne();
	void InputAim(bool bOn);
	void InputFire(bool bOn);
	void InputReload();
	void InputInspect();
	void InputZoom(int32 Steps);
	void InputUse();
	void InputTorch();
	void InputBinoculars(bool bOn);

	// State for cameras, interface, autoplayer
	EDinoBody BodyState() const { return BodyNow; }
	EDinoStance Stance() const { return StanceNow; }
	FVector Feet() const { return FeetPos; }
	FVector Eye() const;
	FRotator Look() const { return LookRot; }
	FVector Velocity() const { return Vel; }
	float SpeedMS() const { return (float)Vel.Size2D() * 0.01f; }
	float Exertion() const { return Tired; }
	float Health() const { return Life; }
	bool IsAiming() const { return bAim; }
	bool IsSwimming() const { return bSwim; }
	bool TorchOn() const { return bTorch; }
	bool BinocularsUp() const { return BinoAlpha > 0.5f; }
	float BinocularsAlpha() const { return BinoAlpha; }
	float WaterDepthCm() const { return Depth; }
	float FadeBlack() const { return Fade; }
	float HurtGlow() const { return Hurt; }
	const FDinoUse& UseNow() const { return Use; }
	const FString& NoteText() const { return Note; }
	float NoteAlpha() const;
	void ShowNote(const FString& Text, float Seconds);
	int32 ShotsFired() const { return NumShots; }
	EDinoSpecies LastAttacker() const { return HurtBy; }

	/** Puts the hunter down on the ground at once. */
	void Place(const FVector& Ground, float YawDeg, float PitchDeg = 0.f);
	void SetBody(EDinoBody B);
	bool WayFree(const FVector& Ground, float YawDeg, float Metres) const;
	void SitAt(const FVector& Ground, const FVector& LookAt, float SeatEye = 92.f);
	void Hurt01(float Damage, const FVector& From);
	/** The first-person rifle is hidden for scenes without hunting and for cameras that look from outside. */
	void SetRifleHidden(bool bWorld, bool bOutsideView);
	void Revive();
	FDinoKill* FindKill(const ADinoAnimal* A);
	TArray<FDinoKill>& Kills() { return KillList; }

	DECLARE_MULTICAST_DELEGATE(FOnHunter);
	FOnHunter OnDied;
	DECLARE_MULTICAST_DELEGATE_OneParam(FOnUse, const FDinoUse&);
	FOnUse OnUse;                 // fire, book and dead animals are handled by the director
	DECLARE_MULTICAST_DELEGATE_OneParam(FOnShotFired, uint32);
	FOnShotFired OnShotFired;

	UPROPERTY(VisibleAnywhere) TObjectPtr<UCapsuleComponent> Capsule;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> Camera;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UDinoRifleComponent> Rifle;
	UPROPERTY(VisibleAnywhere) TObjectPtr<USpotLightComponent> Torch;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UPointLightComponent> TorchSpill;
	UPROPERTY(Transient) TObjectPtr<UDinoAutoPlayer> Auto;

	/** The nearest solid things: trunks, boulders, logs. Shared with the autoplayer. */
	const TArray<const FDinoTrunk*>& NearTrunks() const { return Near; }
	/** The furniture he pushes against, for tests. */
	const UPrimitiveComponent* Pushed() const { return PropHit.Get(); }

private:
	void TickMove(float Dt);
	void TickCamera(float Dt);
	void TickSteps(float Dt);
	void TickTorch(float Dt);
	void TickBody(float Dt);
	void TickUse(float Dt);
	void Publish();
	void Footstep(bool bLeft, float Speed);
	float SpeedLimit(const FVector& Dir) const;       // cm/s
	/** Height the soles rest on; false when something solid is in the way. */
	bool Support(const FVector2D& P, float FromZ, float& OutZ) const;
	void PushOut(FVector& P);
	void SweepProps(FVector& P, const FVector& From);
	void ReadTrack(const FDinoTrack& T);
	void ReadBlood(const FDinoBloodDrop& D);
	void HandleShot(const FVector& Muzzle, const FVector& Dir, uint32 Id);
	void HandleShotEnded(const FDinoShotRecord& Shot);
	void HandleAnimalDied(ADinoAnimal* A, const FDinoBulletHit& Hit);
	void HandleHurt(ADinoAnimal* A, float Damage);

	// Input state
	FVector2D WantMove = FVector2D::ZeroVector;
	bool bShift = false, bAim = false, bBino = false, bWantJump = false;

	// Body
	EDinoBody BodyNow = EDinoBody::Free;
	EDinoStance StanceNow = EDinoStance::Stand;
	FVector FeetPos = FVector::ZeroVector, Vel = FVector::ZeroVector;
	FRotator LookRot = FRotator::ZeroRotator;
	bool bGround = true, bSwim = false, bSprinting = false;
	float Tired = 0.f, Life = 1.f, SinceHurt = 100.f, Depth = 0.f;
	float BodyT = 0.f;
	FVector HurtFrom = FVector::ZeroVector;
	FVector BodyLook = FVector::ZeroVector;
	bool bHasBodyLook = false;
	float FallSide = 1.f;

	// Camera
	float SittingEye = 92.f, EyeH = 168.f, EyeHV = 0.f, SmoothZ = 0.f, SmoothZV = 0.f;
	float Dip = 0.f, DipV = 0.f, BobW = 0.f, Stride = 0.f, BreathPhase = 0.f, StrafeRoll = 0.f, FallRoll = 0.f, FallPitch = 0.f;
	float BinoAlpha = 0.f, Fade = 0.f, Hurt = 0.f, YawRate = 0.f, PitchRate = 0.f;
	FRotator PrevLook = FRotator::ZeroRotator;
	int32 LastStep = 0;
	float LastBreath = 0.f, WaterStroke = 0.f;

	// Torch
	bool bTorch = false;
	FRotator TorchRot = FRotator::ZeroRotator;

	// Things around
	TArray<const FDinoTrunk*> Near;
	FVector NearAt = FVector(1e9);
	FDinoUse Use;
	float UseTimer = 0.f;
	FString Note;
	double NoteFrom = -100.0, NoteTo = -100.0;
	TArray<FDinoKill> KillList;
	int32 NumShots = 0;
	EDinoSpecies HurtBy = EDinoSpecies::None;
	double LastShotTime = -1000.0;
	FVector LastShotPos = FVector::ZeroVector;
	uint32 LastShotId = 0;
	void RefreshRifleVisibility();
	bool bHideWorld = false, bHideOutside = false, bGlassUp = false;
	float Exposure = 1.f, PropTimer = 0.f;
	TWeakObjectPtr<UPrimitiveComponent> PropHit;
	FDelegateHandle ShotEndedHandle, DiedHandle, HurtHandle;
};
