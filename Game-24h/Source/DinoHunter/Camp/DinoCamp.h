#pragma once
// The hunter's camp at the lake: table with journal, lantern, tent, fire. Owner: ui team. Docs/UI.md
// The actor stands at the camp anchor, its +X looks to the lake and the peaks. Everything is spawned from code.
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoCamp.generated.h"

class UStaticMeshComponent;
class UPointLightComponent;
class UMaterialInstanceDynamic;
class UTextureRenderTarget2D;
class UAudioComponent;

struct FDinoCampView { FVector Loc = FVector::ZeroVector; FRotator Rot = FRotator::ZeroRotator; float Fov = 60.f; };

UCLASS()
class DINOHUNTER_API ADinoCamp : public AActor
{
	GENERATED_BODY()
public:
	ADinoCamp();
	/** The camp of this world; spawned at the anchor of Docs/WORLD.md when there is none. */
	static ADinoCamp* Find(UWorld* World, bool bSpawn = true);
	/** Where the hunter stands after waking up or at the start: feet on the ground, looking over the fire to the lake. */
	FTransform WakeSpot() const;

	// camera places, t = seconds since the view began
	FDinoCampView TitleView(float T) const;
	FDinoCampView FireView(float T) const;
	FDinoCampView BookView() const;
	FDinoCampView OpeningView(float T) const;          // 20 s, ends at the eyes of the hunter standing at WakeSpot
	static constexpr float OpeningSeconds = 20.f;

	// the book on the table
	void SetBook(float Open01, float Flip01 = -1.f);   // Flip 0..1 = a leaf turns from right to left, < 0 no leaf
	void SetPages(UTextureRenderTarget2D* Under, UTextureRenderTarget2D* Top);   // Top = the spread that is being left while a leaf turns
	FVector BookLocation() const;

	/** 0 out .. 0.15 embers .. 1 burning. Follows the hour by itself unless set. */
	void SetFire(float Amount) { FireWish = Amount; }
	float GetFire() const { return FireNow; }

	virtual void OnConstruction(const FTransform& T) override;
	virtual void BeginPlay() override;
	virtual void Tick(float Dt) override;
	virtual bool ShouldTickIfViewportsOnly() const override { return true; }

	/** Actors with the tag "Examine" for the hunter's E key. */
	UPROPERTY() TObjectPtr<AActor> JournalSpot;
	UPROPERTY() TObjectPtr<AActor> FireSpot;

private:
	UPROPERTY() TMap<FName, TObjectPtr<UStaticMeshComponent>> Parts;
	UPROPERTY() TObjectPtr<UPointLightComponent> FireLight;
	UPROPERTY() TObjectPtr<UPointLightComponent> LanternLight;
	UPROPERTY() TObjectPtr<UPointLightComponent> TentLight;
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> Glow;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> PageMid[3];
	UPROPERTY() TObjectPtr<USceneComponent> Flames;      // UDinoFireComponent
	UPROPERTY() TObjectPtr<UAudioComponent> FireSound;
	float FireWish = -1.f, FireNow = 1.f, BookOpen = 0.f, FlipNow = -1.f, Clock = 0.f, SnapT = 0.f;
	bool bBuilt = false;

	UStaticMeshComponent* Add(FName Name, const TCHAR* Mesh, const FVector& LocM, float Yaw = 0.f, const FRotator& Extra = FRotator::ZeroRotator, USceneComponent* Parent = nullptr);
	void Build();
	void SnapToGround();
	void PoseBook();
	float GroundAt(const FVector& World, bool& bHit) const;
};
