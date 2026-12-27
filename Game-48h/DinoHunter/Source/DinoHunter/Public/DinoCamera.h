// Every camera that is not the hunter's eye: Free path, Follow (documentary long lens), Orbit, Bullet, Trophy, Showcase.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoCamera.generated.h"

class UCameraComponent;
class UStaticMeshComponent;
class ADinoAnimal;

enum class EDinoShot : uint8 { None, Path, Follow, Orbit, Bullet, Trophy, Showcase };

/** A path from a JSON file. Format: Docs/status/game.md and Content/DinoData/paths. */
struct FDinoCameraPath
{
	struct FKey { float T; FVector Pos; FVector Look; float Fov; float Focus; float Roll; };
	TArray<FKey> Keys;
	bool bLoop = false, bEase = true, bAboveGround = true;
	float Handheld = 0.15f;
	bool Load(const FString& File, const FTransform& ViewFrame);
	float Length() const { return Keys.Num() ? Keys.Last().T : 0.f; }
	/** T in path seconds. */
	void Eval(float T, FVector& Pos, FVector& Look, float& Fov, float& Focus, float& Roll) const;
};

struct FDinoShowView { float Az, Dist, Height, Drift, Fov, Duration, StartAz; int32 Part; bool bRear; };

UCLASS(NotPlaceable)
class DINOHUNTER_API ADinoCamera : public AActor
{
	GENERATED_BODY()
public:
	ADinoCamera();
	virtual void Tick(float DeltaTime) override;

	void Init(int32 Seed) { Rng.Initialize(Seed * 31 + 5); NoiseSeed = Seed & 15; }
	/** Stretch > 0 plays the whole path in that many seconds. */
	bool StartPath(const FString& File, const FTransform& ViewFrame, float Stretch = 0.f);
	void StartFollow(ADinoAnimal* Target);
	void StartOrbit(ADinoAnimal* Target, float StartYaw = 0.f);
	void StartBullet(uint32 ShotId, ADinoAnimal* Victim);
	void StartTrophy(ADinoAnimal* Target, const FVector& FromEye);
	/** One framed view of an animal: azimuth from its nose, distance in body lengths, height in hips, part 0 body 1 head 2 feet 3 tail. */
	void StartShowcase(ADinoAnimal* Target, float AzimuthDeg, float DistLen, float HeightHips, int32 Part, float DriftDeg, float Fov, bool bCut, float Duration, bool bRear);
	void ReframeShowcase();
	void HoldShowcase(bool bHold) { bHoldShowcase = bHold; }
	bool bRecutting = false;
	void Stop() { Mode = EDinoShot::None; }
	EDinoShot Current() const { return Mode; }
	ADinoAnimal* Target() const;
	void Retarget(ADinoAnimal* A);
	/** The bullet camera has shown the hit and the pause after it. */
	bool BulletDone() const { return bBulletDone; }
	/** True on the frame when the picture jumped: the caller tells the camera manager. */
	bool TakeCut() { const bool B = bCut; bCut = false; return B; }

	UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> Lens;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> BulletMesh;

private:
	void TickPath(float Dt);
	void TickFollow(float Dt);
	void TickOrbit(float Dt);
	void TickBullet(float Dt);
	void TickTrophy(float Dt);
	void TickShowcase(float Dt);
	bool FindSpot(const ADinoAnimal& A, FVector& Out);
	/** Pan and tilt like a person: late, elastic, with a dead zone. */
	void Operate(float Dt, const FVector& Goal, float Freq, float Damp, float DeadDeg);
	void Apply(const FVector& Pos, const FRotator& Rot, float Fov, float Focus, float Fstop);
	FVector KeepClear(const FVector& P, float MinHeight) const;
	FVector2D Handheld(float AmpDeg) const;

	EDinoShot Mode = EDinoShot::None;
	TWeakObjectPtr<ADinoAnimal> Subject;
	TWeakObjectPtr<ADinoAnimal> Partner;
	float CheckCoverAt = 0.f;
	float CoverPenalty = 0.f;
	bool bFramePair = false;
	FRandomStream Rng;
	int32 NoiseSeed = 0;
	float T = 0.f;
	bool bCut = false;

	FDinoCameraPath Path;
	float PathRate = 1.f;

	FVector Pos = FVector::ZeroVector, Goal = FVector::ZeroVector, SubjectV = FVector::ZeroVector, LastSubject = FVector::ZeroVector;
	FRotator Rot = FRotator::ZeroRotator;
	float YawV = 0.f, PitchV = 0.f, Fov = 40.f, FovV = 0.f, Focus = 1000.f, LostT = 0.f, Side = 1.f, Yaw0 = 0.f, Radius = 0.f, SinceSpot = 0.f;

	FDinoShowView Show;
	bool bHoldShowcase = false;

	uint32 BulletId = 0;
	FVector BulletPos = FVector::ZeroVector, BulletDir = FVector::ForwardVector;
	float BulletEnd = -1.f;
	bool bBulletDone = false;
};
