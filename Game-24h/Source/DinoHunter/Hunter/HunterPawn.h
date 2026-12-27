#pragma once
// The player: body, eyes, rifle, bullet camera, death. Docs/HUNTER.md
#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "Hunter/HunterTypes.h"
#include "Hunter/HunterRifle.h"
#include "Hunter/HunterMoves.h"
#include "Hunter/HunterBody.h"
#include "Hunter/HunterEnv.h"
#include "HunterPawn.generated.h"

class ADinosaur;
class UCameraComponent;
class UHunterMovement;
class UFieldRifle;
class UStaticMeshComponent;
class UStaticMesh;
class USceneCaptureComponent2D;
class UTextureRenderTarget2D;
class FHunterAutopilot;
class FHunterScopeView;
struct FDinoShotRecord;
struct FHunterBullet;

/** Something that can hold the controls instead of the keyboard. */
class IHunterDriver
{
public:
	virtual ~IHunterDriver() {}
	virtual void Drive(class ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out) = 0;
};

/** What the E key found in front of the hunter. */
struct FHunterExamine
{
	enum class EKind : uint8 { None, Track, Blood, Trophy, Prop } Kind = EKind::None;
	int32 Id = 0;                              // track or blood mark
	TWeakObjectPtr<AActor> Actor;              // the dead animal, or an actor with the tag "Examine" (journal, fire...)
	FVector Location = FVector::ZeroVector;
};

DECLARE_MULTICAST_DELEGATE_TwoParams(FHunterOnRifle, EHunterRifleEvent, const FTransform& /*world transform of the rifle root*/);
DECLARE_MULTICAST_DELEGATE_OneParam(FHunterOnExamine, const FHunterExamine&);
DECLARE_MULTICAST_DELEGATE(FHunterSimple);

UCLASS()
class DINOHUNTER_API ADinoHunterPawn : public ACharacter
{
	GENERATED_BODY()
public:
	ADinoHunterPawn(const FObjectInitializer& Init);

	// --- for the interface ---
	FHunterOnExamine OnExamine;
	FHunterSimple OnJournal, OnMenu, OnHints, OnWindTest, OnDied, OnWoke;
	FHunterOnRifle OnRifle;
	/** false: menus, journal, trophy view; the hunter stands still and the rifle is down */
	void SetControl(bool bOn) { bControl = bOn; }
	bool HasControl() const { return bControl && !bDead; }
	/** What E would take now (for the prompt). */
	const FHunterExamine& Looking() const { return Examine; }

	// --- state others may read ---
	const FRifleAnimState& Rifle() const { return Anim; }
	const FHunterRifle& Mechanism() const { return Gun; }
	const FHunterBody& Vitals() const { return Body; }
	EHunterStance Stance() const { return StanceNow; }
	const FHunterGround& Standing() const { return Under; }
	bool IsDead() const { return bDead; }
	bool IsAiming() const { return Anim.AimBlend > .5f; }
	float Speed() const;                           // m/s over ground
	/** 0..1.. how easily eyes find the hunter: size by stance x movement x light on him. 1 = standing man walking in daylight.
	 *  The animal adds distance, cover along the line and contrast. */
	float Visibility() const { return Seen; }
	/** Loudest noise he makes at the moment, dB at 1 m */
	float Loudness() const { return Loud; }
	float Magnification() const { return Zoom; }
	void SetMagnification(float X) { Zoom = ZoomWish = FMath::Clamp(X, 1.f, 20.f); }
	/** degrees of view turn per mouse count at the moment */
	float DegreesPerCount() const;
	/** Where the eye is and where the bore points to, before drop */
	FVector EyeLocation() const { return Eye; }
	FRotator ViewRotation() const { return ViewRot; }
	/** The line of the reticle in the world (what the player sees in the middle of the scope) */
	FVector AimDirection() const;
	float ViewFov() const { return FovNow; }       // horizontal degrees of the main view
	float HipFov() const;
	float SceneFov = 0.f; // framing in World/Timelapse from places.json

	// --- called by others ---
	/** An animal hits the hunter. Severity 0..1, 1 kills a healthy man. Impulse in cm/s. */
	virtual void TakeHit(AActor* By, FVector Impulse, float Severity);
	/** Nearby danger raises the pulse; decays by itself. 0..1 */
	void Frighten(float Amount) { Fear = FMath::Max(Fear, Amount); }
	/** Heavy step near by etc.: shakes the view a little. */
	void Shake(float Amount) { Tremble = FMath::Max(Tremble, Amount); }
	void SetDriver(TSharedPtr<IHunterDriver> D) { Driver = D; }
	IHunterDriver* GetDriver() const { return Driver.Get(); }
	void SetRifleGeometry(const FHunterRifleGeometry& G);
	/** First person meshes attach here (moves with RifleInView). The boxes disappear with ShowStandIn(false). */
	UPROPERTY(VisibleAnywhere, Category = Hunter) TObjectPtr<USceneComponent> RifleRoot;
	UPROPERTY(VisibleAnywhere, Category = Hunter) TObjectPtr<USceneComponent> ViewRoot;   // eye, hip camera axes
	void ShowStandIn(bool b);
	/** Places him with his feet on P and forgets all speed. */
	void PlaceAt(const FVector& Feet, float Yaw);
	void Die(AActor* By, const FVector& Impulse);

	/** Where he wakes; the camp code sets it. Default from Docs/WORLD.md. */
	FVector CampFeet = FVector(-11800, -46600, 0);
	float CampYaw = 200.f;

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Why) override;
	virtual void Tick(float Dt) override;
	virtual void CalcCamera(float Dt, FMinimalViewInfo& Out) override;
	virtual void Landed(const FHitResult& Hit) override;
	void AfterMove(float Dt);                      // UHunterMovement calls it when the legs are done

private:
	void ReadKeys(float Dt, FHunterInput& Out);
	void Look(const FHunterInput& In, float Dt);
	void Walk(const FHunterInput& In, float Dt);
	void SetStance(EHunterStance S);
	void Steps(float Dt);
	void Head(float Dt);
	void PoseRifle(float Dt);
	void OnGun(EHunterRifleEvent E);
	void Shoot();
	void BulletCamera(float Dt);
	void Scope(float Dt);
	void Capture();
	void FindExamine();
	void Dying(float Dt);
	void Noise(EDinoNoise Type, float Db);
	void Sound2D(const TCHAR* Name, float Volume = 1.f, float Pitch = 1.f);

	UPROPERTY() TObjectPtr<UFieldRifle> FieldRifle;
	UPROPERTY() TObjectPtr<UCameraComponent> Camera;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Boxes;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> BoltBox;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> RoundBox;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> BulletMesh;
	UPROPERTY() TObjectPtr<USceneCaptureComponent2D> Around;
	UPROPERTY() TObjectPtr<UTextureRenderTarget2D> AroundRT[2];
	UPROPERTY() TObjectPtr<UHunterMovement> Legs;

	FHunterRifle Gun;
	FHunterMoves Moves;
	FHunterBody Body;
	FHunterInput In;
	FRifleAnimState Anim;
	FHunterGround Under;
	FHunterExamine Examine;
	TSharedPtr<IHunterDriver> Driver;
	TSharedPtr<FHunterScopeView, ESPMode::ThreadSafe> View;

	EHunterStance StanceNow = EHunterStance::Stand;
	bool bControl = true, bDead = false, bSprinting = false, bJogging = false, bStandIn = true, bWasScoped = false, bCut = false, bBlocked = false;
	float Zoom = 4.f, ZoomWish = 4.f, FovNow = 66.f, Fear = 0.f, Tremble = 0.f, Loud = 0.f, Seen = 0.f, Hurt = 0.f, FadeNow = 0.f;
	// legs
	float StepDist = 0.f, StepAmount = 0.f, BrushTimer = 0.f, WaterTimer = 0.f, ExamineTimer = 0.f, BlockTimer = 0.f, ObstacleBlend = 0.f, SlideTimer = 0.f;
	int32 StepCount = 0;
	// head
	FVector Eye = FVector::ZeroVector; FRotator ViewRot = FRotator::ZeroRotator;
	float EyeHeight = 162.f, EyeHeightVel = 0.f, FeetZ = 0.f, YawRate = 0.f, Lean = 0.f, StanceBlend = 0.f, Reach = 0.f;
	FVector Bob = FVector::ZeroVector; FRotator BobRot = FRotator::ZeroRotator;
	FVector2D Land = FVector2D::ZeroVector;          // spring: offset cm, velocity
	FVector Knock = FVector::ZeroVector, KnockVel = FVector::ZeroVector;   // spring of hits, deg roll/pitch/yaw
	// rifle
	FVector2D Kick = FVector2D::ZeroVector, KickVel = FVector2D::ZeroVector, EyeOff = FVector2D::ZeroVector, EyeOffVel = FVector2D::ZeroVector, LookDelta = FVector2D::ZeroVector;
	FVector Back = FVector::ZeroVector, BackVel = FVector::ZeroVector; float KickRoll = 0.f, KickRollVel = 0.f, Pupil = 0.f, ScopeTime = 0.f;
	FVector2D Judder = FVector2D::ZeroVector;
	// scope surroundings
	FTransform CapPose[2]; int32 CapNew = 0; float CapMix = 1.f, CapAge = 1e9f; bool bCapReady = false, bCapWait = false;
	// bullet camera
	int32 BulletId = 0; float BulletCamT = -1.f, BulletHold = 0.f, BulletFlight = 0.f; FVector BulletCam = FVector::ZeroVector, BulletLook = FVector::ZeroVector, BulletSide = FVector::ZeroVector, BulletEnd = FVector::ZeroVector;
	TWeakObjectPtr<ADinosaur> BulletPrey;
	// death
	float DeadT = 0.f; FVector DeadEye = FVector::ZeroVector; FRotator DeadRot = FRotator::ZeroRotator; float DeadRoll = 1.f, WakeT = -1.f; bool bWoke = false;
	int32 SoundSeq = 0;
	FHunterRifleGeometry Geo;
public:
	bool InBulletCamera() const { return BulletCamT >= 0.f; }
};
