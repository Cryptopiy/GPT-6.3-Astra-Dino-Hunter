#pragma once
// The body language of one animal: the only class other code needs to move a dinosaur. How to use and tune: Docs/DINO_ANIM.md
//
//   Motion = CreateDefaultSubobject<UDinoMotion>("Motion");  Motion->Setup(EDinoSpecies::TRex, Body, /*size*/1.f, Seed);
//   Motion->Teleport(Location, Yaw);
//   Motion->SetMove(Dir * SpeedCm, Urgency);  Motion->SetGaze(Point);  Motion->PlayAction("sniff_air");  Motion->Hit(Dir, 1);  Motion->Die(Dir);
//
// It moves the OWNER actor (location = ground under the hips, yaw only) in its tick; the pose is computed on a worker thread by UDinoAnimInstance.
#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Capture/DinoSceneParams.h"
#include "DinoMotion.generated.h"

class USkeletalMeshComponent;
namespace dino { class Animal; struct Ground; struct Params; }

UENUM(BlueprintType)
enum class EDinoMotionEvent : uint8
{
	FootDown,   // Leg, Location (sole, world), Yaw, Strength (1 = walking step), WaterDepth
	FootUp,
	Action,     // Name: "bite", "call", "snort", "scrape", "impact", "leap", "land", "sip", "tear", "swallow", "shake" ... Location = mouth
	BodyFall,   // Name: "hips", "chest", "head"; Strength 0..1
	Settled     // the dead body lies still
};

USTRUCT(BlueprintType)
struct FDinoMotionEvent
{
	GENERATED_BODY()
	UPROPERTY() EDinoMotionEvent Type = EDinoMotionEvent::FootDown;
	UPROPERTY() int32 Leg = -1;            // 0 hind left, 1 hind right, 2 fore left, 3 fore right
	UPROPERTY() FVector Location = FVector::ZeroVector;
	UPROPERTY() float Yaw = 0.f;           // degrees
	UPROPERTY() float Strength = 0.f;
	UPROPERTY() float WaterDepth = 0.f;    // cm
	UPROPERTY() FName Name;
};

USTRUCT(BlueprintType)
struct FDinoActionParams
{
	GENERATED_BODY()
	UPROPERTY() bool bHasTarget = false;
	UPROPERTY() FVector Target = FVector::ZeroVector; // world point the mouth goes to (bite, feed, drink, browse_high, graze_low)
	UPROPERTY() float Strength = 1.f;
	UPROPERTY() float Speed = 1.f;
	UPROPERTY() float Time = 0.f;          // seconds in the looped part, 0 = until StopAction
	UPROPERTY() int32 Side = 0;            // -1 left, 1 right, 0 random
};

DECLARE_MULTICAST_DELEGATE_TwoParams(FDinoOnMotionEvent, class UDinoMotion*, const FDinoMotionEvent&);

/** Shared between the game thread (Move) and the animation worker (Animate). Never used by both at the same time. */
struct FDinoMotionState
{
	TUniquePtr<dino::Animal> A; TSharedPtr<const dino::Ground> Ground;
	double PendingDt = 0; TArray<int32> BoneToRig; TArray<FQuat> RefRot; FCriticalSection Lock; double CostUs = 0;
	FDinoMotionState(); ~FDinoMotionState();
};

UCLASS(ClassGroup = "Dino", meta = (BlueprintSpawnableComponent))
class DINOHUNTER_API UDinoMotion : public UActorComponent
{
	GENERATED_BODY()
public:
	UDinoMotion();

	/** Loads the species data, takes over the mesh component (animation instance, tick order). Size = scale of the individual; it also scales the mesh component.
	 *  Variant "_calf": the skeleton of the young model, Content/Data/dinos/<species>_calf_rig.json (the normal one if that file is missing). */
	bool Setup(EDinoSpecies Species, USkeletalMeshComponent* Mesh, float Size = 1.f, int32 Seed = 1, const TCHAR* Variant = TEXT(""));
	bool IsReady() const { return State.IsValid(); }
	void Teleport(const FVector& Location, float YawDeg);

	// ---- movement: keep the wish up to date, everything is smooth and has weight
	/** Wanted velocity in cm/s, world. It turns towards it, brakes for sharp turns, slows down uphill and in water. Urgency 0 calm .. 1 panic. */
	void SetMove(const FVector& VelocityCm, float Urgency = 0.f);
	void SetSpeed(float SpeedCm);                    // keeps the direction (or walks straight on)
	/** Turn to this yaw on the spot, or keep facing it while SetMove goes sideways or backwards. */
	void SetFacing(float YawDeg); void ClearFacing();
	void Stop() { SetMove(FVector::ZeroVector); }
	/** Natural speeds of this individual, cm/s. */
	float WalkSpeed() const; float RunSpeed() const; float MaxSpeed() const;
	/** Radius of the tightest turn at this speed, cm. */
	float TurnRadius(float SpeedCm) const;
	/** cm; how far it still runs when it brakes now */
	float BrakeDistance(float SpeedCm) const;

	// ---- attention and mood
	void SetGaze(const FVector& WorldPoint, float Weight = 1.f); void ClearGaze();
	void SetAlert(float Alert);                      // 0 relaxed .. 1 tense: head high, no idle movements
	void SetCrouch(float Crouch);                    // 0..1 stalking low
	void SetEffort(float Effort);                    // least breathing effort (wounds, fear)
	void SetEyesClosed(float Closed);
	void SetLimp(int32 Leg, float Amount);           // 0..1, 1 = the leg is carried

	// ---- actions (list: Docs/DINO_ANIM.md)
	bool PlayAction(FName Name, const FDinoActionParams& Params = FDinoActionParams());
	void StopAction(FName Name = NAME_None);         // looped actions play their end; None = all
	void SetActionTarget(FName Name, const FVector& Target);
	bool IsPlaying(FName Name = NAME_None) const;
	bool HasAction(FName Name) const;

	// ---- blows and death
	/** Push direction, strength 1 = a rifle bullet felt by a big animal, 3 = tail club, horns. */
	void Hit(const FVector& Direction, float Strength, const FVector* Where = nullptr);
	/** bSink: bled out, goes down slowly. Side: -1 / 1 falls on this side, 0 = by the push. Limbs collapse from the current movement. */
	void Die(const FVector& PushDirection, bool bSink = false, int32 Side = 0);
	bool IsDead() const; bool IsSettled() const;

	// ---- state for others
	FVector GetVelocity() const; float GetSpeed() const; float GetEffort() const;
	FVector MouthLocation() const; FVector HeadLocation() const;
	bool IsFootDown(int32 Leg) const; FVector FootLocation(int32 Leg) const; int32 NumLegs() const;
	const dino::Params* GetParams() const; const dino::Animal* GetAnimal() const;
	FDinoOnMotionEvent OnEvent;                      // game thread, once per tick for everything of the last frame

	/** Ground of this world (terrain registers it once). Must be thread safe. Without it the animals walk on the plane under their start. */
	static void SetWorldGround(const UWorld* World, TSharedPtr<const dino::Ground> Ground);
	/** Only for this animal (tests). */
	void SetGround(TSharedPtr<const dino::Ground> Ground);

	/** 0 full, 1 no small secondary movement, 2 cheapest; -1 (default) by distance to the camera. */
	int32 ForceLod = -1;
	/** Maintain foot events and game-space wound transforms beyond the camera frustum. */
	void TrackInjured();

	virtual void TickComponent(float Dt, ELevelTick Type, FActorComponentTickFunction* Fn) override;
	static FString DataFile(EDinoSpecies Species, const TCHAR* Suffix);
	TSharedPtr<FDinoMotionState> State;
private:
	void Finish(); void UpdateLod();
	UPROPERTY() TObjectPtr<USkeletalMeshComponent> Mesh;
	float LodTimer = 0.f;
	bool bTrackingInjury = false;
};
