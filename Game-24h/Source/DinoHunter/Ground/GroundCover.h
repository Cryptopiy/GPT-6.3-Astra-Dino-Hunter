#pragma once
// Small plants, litter, twigs, pebbles around the camera. Nothing is stored: every plant is a pure function of its place (cells, Content/Data/cover.bin, Content/Data/groundcover.json).
// A worker thread builds the cells and decides what is visible at which size, the game thread only copies changed instances. See Docs/PLANTING.md.
#include "CoreMinimal.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "GameFramework/Actor.h"
#include "GroundCover.generated.h"

class FCoverMaps;
struct FCoverCore;

UCLASS()
class DINOHUNTER_API UGroundCoverISM : public UInstancedStaticMeshComponent
{
	GENERATED_BODY()
public:
	virtual FBoxSphereBounds CalcBounds(const FTransform& T) const override;
	FBox FixedBox = FBox(FVector(-1000), FVector(1000));
	/** PerInstanceRandom of every slot: the plant keeps its random value when it changes the slot, the shadow pool or to the far mesh */
	TArray<float> Rand;
protected:
	virtual void BuildComponentInstanceData(EShaderPlatform InShaderPlatform, FInstanceUpdateComponentDesc& OutData) override;
};

UCLASS()
class DINOHUNTER_API ADinoGroundCover : public AActor
{
	GENERATED_BODY()
public:
	ADinoGroundCover();
	virtual void Tick(float Dt) override;
	virtual bool ShouldTickIfViewportsOnly() const override { return true; }
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type R) override;
	virtual void PostUnregisterAllComponents() override;
	virtual void BeginDestroy() override;

	static ADinoGroundCover* Get(const UWorld* W);

	/** height of the plants a body at this place would stand in (cm, world cm position); works everywhere on the map, any thread, ~3 us */
	UFUNCTION(BlueprintCallable, Category = "Ground") float CoverHeightAt(double X, double Y) const;
	/** 0..1 how much of the ground is hidden by plants higher than MinHeight cm */
	UFUNCTION(BlueprintCallable, Category = "Ground") float CoverDensityAt(double X, double Y, float MinHeight = 0.f) const;

	/** height of the ground under a world cm position, cm (from cover.bin) */
	UFUNCTION(BlueprintCallable, Category = "Ground") float GroundHeightAt(double X, double Y);
	/** build everything around this place now (after a teleport, before a picture) */
	UFUNCTION(BlueprintCallable, Category = "Ground") void FlushAt(FVector Location);
	/** read the json and the maps again and rebuild */
	UFUNCTION(BlueprintCallable, Category = "Ground") void Reload();
	/** Staged scenes: circles (metres) where the kinds whose name contains Kind (empty = all, several with |) grow with this share of their usual density (0 = none) or, above 1, at least with Amount - 1 of the highest. Call Reload afterwards. */
	struct FSpot { float X = 0, Y = 0, R = 1, Amount = 0; FString Kind; };
	static TArray<FSpot> Spots;
	UFUNCTION(BlueprintCallable, Category = "Ground") FString GetStats() const;
	/** season 0..4; negative = read `Season` from MPC_Nature */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ground") float SeasonOverride = -1.f;
	/** 1 = as in the json; quality setting */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ground") float DensityScale = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ground") float RadiusScale = 1.f;
	/** game thread budget of copying instances, ms per frame */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ground") float BudgetMs = .45f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ground") FString DataFolder = TEXT("Data");
	/** picture tools: use this place instead of the camera when not zero */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ground") FVector CameraOverride = FVector::ZeroVector;

private:
	bool Setup();
	void Shutdown();
	bool Camera(FVector& Out) const;
	float Season() const;
	void Launch(const FVector& Cam, bool bAll);
	bool Apply(double Ms);
	TSharedPtr<FCoverCore> Core;
	UPROPERTY(Transient) TArray<TObjectPtr<UGroundCoverISM>> Pools;
	FVector LastCam = FVector(1e12); float LastSeason = -9.f, LastDens = 1.f, LastRad = 1.f; bool bFailed = false, bMore = false;
	double WorstMs = 0, SumMs = 0; int64 NumApplied = 0, NumFrames = 0;
};
