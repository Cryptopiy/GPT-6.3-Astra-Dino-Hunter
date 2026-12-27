#pragma once
#include "CoreMinimal.h"
#include "Camera/CameraTypes.h"
#include "Capture/DinoSceneParams.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoCameraDirector.generated.h"

class ACameraActor;

/** The camera operator of the clips. Reads -Camera and -CamPath itself, needs nobody's help for Free, Orbit and Follow.
 *  Player leaves the view to the player. Scope and Bullet (and Player, if wanted) are filled by the player code:
 *      Director->SetHook(EDinoCamera::Bullet, [this](float Dt, FMinimalViewInfo& View) { ...; return bFlying; });
 *  A hook returns false when it has nothing to show: then the player's own view stays. */
UCLASS()
class DINOHUNTER_API UDinoCameraDirector : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	using FHook = TFunction<bool(float, FMinimalViewInfo&)>;

	static UDinoCameraDirector* Get(const UObject* WorldContext);

	void SetMode(EDinoCamera InMode);
	EDinoCamera GetMode() const { return Mode; }
	/** Shows Mode for some seconds and returns, e.g. the bullet camera during a hunt filmed by the player's eyes. */
	void SetModeFor(EDinoCamera InMode, float Seconds);
	void SetHook(EDinoCamera InMode, FHook Hook) { Hooks.Add(InMode, MoveTemp(Hook)); }

	/** Whom to film. If nobody calls this, the nearest living animal of -Species is taken, then any animal. */
	void SetSubject(AActor* Actor);
	AActor* GetSubject() const { return Subject.Get(); }

	/** 0 = tripod, 1 = an operator with the camera on the shoulder. */
	float Handheld = 1.f;
	/** Aperture; 0 = everything sharp. Showcase sets 4 by itself. */
	float FStop = 0.f;

	/** See Docs/CAPTURE.md for the format. */
	bool LoadPath(const FString& File, FString& OutError);
	/** The same from an object that is already read (staged scenes, Content/Data/sets.json). */
	bool ReadPath(const TSharedPtr<class FJsonObject>& Path, FString& OutError);

	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float Dt) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoCameraDirector, STATGROUP_Tickables); }
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

private:
	struct FPathKey { double T; FVector Pos; FVector Rot; FVector Look; float Fov; };   // Rot = pitch, yaw, roll without jumps
	void Restart();
	void FindSubject();
	bool Free(float Dt, FMinimalViewInfo& V);
	bool Orbit(float Dt, FMinimalViewInfo& V);
	bool Follow(float Dt, FMinimalViewInfo& V);
	void Shake(float Dt, FMinimalViewInfo& V);
	FVector SubjectCentre() const;
	float GroundZ(const FVector& At, float Default) const;
	/** 0 = sees the subject freely and stands freely. */
	float Blocked(const FVector& Camera, const FVector& Target) const;
	void Aim(float Dt, const FVector& From, const FVector& Target, FMinimalViewInfo& V, float Softness);

	EDinoCamera Mode = EDinoCamera::Player, BackMode = EDinoCamera::Player;
	double BackAt = -1;
	TMap<EDinoCamera, FHook> Hooks;
	TWeakObjectPtr<AActor> Subject;
	UPROPERTY() TObjectPtr<ACameraActor> Camera;

	TArray<FPathKey> Keys;
	bool bPathLook = false, bPathLookSubject = false, bPathGround = false, bPathRelative = false, bPathLoop = false, bPathTracking = false;
	FTransform PathBase;

	// state of the shot
	bool bFresh = true;
	double Time = 0;
	FVector Pos = FVector::ZeroVector, Vel = FVector::ZeroVector;
	FVector Centre = FVector::ZeroVector, CentreVel = FVector::ZeroVector;
	FVector2D AimAngles = FVector2D::ZeroVector, AimVel = FVector2D::ZeroVector;
	float Radius = 300.f, Yaw = 0.f, YawVel = 0.f, YawGoal = 0.f, NextLook = 0.f, Side = 1.f, Phase = 0.f, Focus = 0.f, Height = 0.f, HeightVel = 0.f;
};
