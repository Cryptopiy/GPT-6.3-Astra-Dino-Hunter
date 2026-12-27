#pragma once
// Looks into a dead animal: calm camera round it, the bullet's path as a thin glowing line through softly visible organs and bones.
// The inside is drawn by a small separate capture and laid over the skin by a post process material, so it works with any animal.
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Camp/DinoCamp.h"
#include "DinoTrophyView.generated.h"

class ADinosaur;
class USceneCaptureComponent2D;
class UTextureRenderTarget2D;
class UStaticMeshComponent;
class UMaterialInstanceDynamic;
class ACameraActor;

UCLASS()
class DINOHUNTER_API ADinoTrophyView : public AActor
{
	GENERATED_BODY()
public:
	ADinoTrophyView();
	void Begin(ADinosaur* Animal, ACameraActor* Camera);
	void ShowShot(int32 Index);
	void End();
	/** Camera at t seconds. The animal stays in the left two thirds of the picture, values stand at the right. */
	FDinoCampView ViewAt(float T);
	int32 NumShots() const { return Shots; }
	/** 0..1, how much of the inside is shown (eased by the tick). */
	float Reveal() const { return Show; }
	virtual void Tick(float Dt) override;

private:
	UPROPERTY() TObjectPtr<USceneCaptureComponent2D> Capture;
	UPROPERTY() TObjectPtr<UTextureRenderTarget2D> Inside;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Organs;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Path;
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> Mids;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Post;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> LineMid;
	UPROPERTY() TWeakObjectPtr<ADinosaur> Animal;
	UPROPERTY() TWeakObjectPtr<ACameraActor> Cam;
	TWeakObjectPtr<AActor> HiddenHunter;
	TArray<FName> OrganBones; TArray<FName> OrganNames;
	TArray<FVector> Points;                 // path in the world, entry first
	int32 Shot = 0, Shots = 0;
	float Show = 0.f, Age = 0.f, Yaw0 = 0.f, Side = 1.f, Dist = 600.f, ShotT = 0.f;
	FVector Centre = FVector::ZeroVector, Focus = FVector::ZeroVector, FocusNow = FVector::ZeroVector;
	bool bOn = false;
	float CameraLift = 0.f, CameraScale = 1.f, CameraArc = 13.f;
	bool bFramed = false;
	void FindOpening();
	FDinoCampView Framing(float In, float Swing, const FVector& Wound, float Bearing, float Elevation, float Scale) const;
	void PlaceOrgans();
};
