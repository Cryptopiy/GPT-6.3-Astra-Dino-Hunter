#pragma once
// Water of the reserve: ambient waves, ripples round the camera, splashes, foam, trample texture, queries. See Docs/WATER.md.
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Water/WaterShaders.h"
#include "DinoWater.generated.h"

class UTextureRenderTarget2D;
class UMaterialParameterCollection;
class ADinoWaterFx;

USTRUCT(BlueprintType)
struct FDinoWaterPoint
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly, Category = Water) bool bWater = false;
	/** World Z of the surface, cm. Valid up to a few metres outside the shore too. */
	UPROPERTY(BlueprintReadOnly, Category = Water) float SurfaceZ = 0.f;
	/** cm, positive under water, negative = the ground is that much above the water (only near a shore) */
	UPROPERTY(BlueprintReadOnly, Category = Water) float Depth = -1000.f;
	/** Current, cm/s */
	UPROPERTY(BlueprintReadOnly, Category = Water) FVector Flow = FVector::ZeroVector;
	/** Distance to the shore line in cm, negative in the water */
	UPROPERTY(BlueprintReadOnly, Category = Water) float Shore = 100000.f;
	/** 0..1 white water */
	UPROPERTY(BlueprintReadOnly, Category = Water) float Riffle = 0.f;
};

/** Contents of Content/Data/water.bin (written by Scripts/water/build_water.py) */
struct FWaterMap
{
	int32 N = 0;
	float Origin = 0.f, Cell = 0.f;     // m, position of sample 0 and step
	TArray<float> SurfaceZ;             // m, [iy * N + ix], -1e6 = no water anywhere near
	TArray<FFloat16Color> A;            // flow x, flow y (m/s), depth (m, signed), shore (m, signed)
	TArray<FColor> B;                   // riffle, river (0 lake .. 1 stream), silt, bed roughness
	TArray<FVector3f> Rocks;            // x, y, radius (m) of boulders standing in the current
	bool Load(const FString& File);
	bool Sample(double Xm, double Ym, float& Z, FVector4f& OutA, FVector4f& OutB) const;
};

UCLASS()
class DINOHUNTER_API UDinoWaterSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoWaterSubsystem* Get(const UObject* WorldContext);

	/** A body part standing or moving in water. Call EVERY FRAME while it is in the water, also when it stands still (the river flows round it).
	 *  Location: where it cuts the surface. Radius cm of the part. Strength 1 = a leg of that radius. Velocity cm/s of the part.
	 *  Makes rings, bow wave, wake, foam and, when fast, spray. Does nothing on dry ground. */
	UFUNCTION(BlueprintCallable, Category = Water)
	void AddDisturbance(const FVector& Location, float Radius, float Strength, const FVector& Velocity);
	/** One push of the surface: a falling drop, a bullet, a muzzle dipping in. HeightCm up or down. */
	UFUNCTION(BlueprintCallable, Category = Water)
	void AddImpulse(const FVector& Location, float Radius, float HeightCm, float Foam = 0.f);
	/** A foot or body hits the water: crown, sheets, drops, ring, foam. Speed cm/s of the impact, Direction = way of travel (may be zero). */
	UFUNCTION(BlueprintCallable, Category = Water)
	void Splash(const FVector& Location, float Radius, float Speed, const FVector& Direction);
	/** The ground shakes: puddles, stream and lake shores tremble. Strength 1 = a step of an adult Tyrannosaurus 10 m away. */
	UFUNCTION(BlueprintCallable, Category = Water)
	void AddTremor(const FVector& Location, float Strength, float Radius = 1800.f);
	/** Press plants down and push them aside. Direction = way of travel, Strength 0..1, Wet 0..1 blood or water (alpha channel). */
	UFUNCTION(BlueprintCallable, Category = Water)
	void AddTrample(const FVector& Location, float Radius, const FVector& Direction, float Strength, float Wet = 0.f);

	UFUNCTION(BlueprintCallable, Category = Water)
	FDinoWaterPoint WaterAt(const FVector& Location) const;
	/** true if there is water; OutZ = surface with the visible ripples left out (they are a few cm) */
	UFUNCTION(BlueprintCallable, Category = Water)
	bool SurfaceAt(const FVector& Location, float& OutZ, float& OutDepth) const;
	/** cm, 0 when dry */
	UFUNCTION(BlueprintCallable, Category = Water)
	float DepthAt(const FVector& Location) const;
	UFUNCTION(BlueprintCallable, Category = Water)
	FVector FlowAt(const FVector& Location) const;

	/** Load another water data file (relative to Content/). Default: Data/water.bin, or what an ADinoWater actor of the map asks for. */
	UFUNCTION(BlueprintCallable, Category = Water)
	bool LoadData(const FString& File);
	UFUNCTION(BlueprintCallable, Category = Water)
	bool HasData() const { return Map.N > 0; }

	/** For test sequences: stop the clock, then advance by hand. */
	UFUNCTION(BlueprintCallable, Category = Water)
	void SetManual(bool bInManual) { bManual = bInManual; }
	UFUNCTION(BlueprintCallable, Category = Water)
	void Step(float Dt);
	UFUNCTION(BlueprintCallable, Category = Water)
	void ResetSimulation();
	/** Override wind for tests, m/s; negative = from MPC_Nature */
	UFUNCTION(BlueprintCallable, Category = Water)
	void SetTestWind(float Speed) { TestWind = Speed; Wind = Speed >= 0 ? Speed : Wind; }
	/** Force the simulation centre (tests, cameras without a view), cm. */
	UFUNCTION(BlueprintCallable, Category = Water)
	void SetFocus(const FVector& P, bool bUse) { Focus = P; bFocus = bUse; }

	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableInEditor() const override { return true; }
	virtual bool DoesSupportWorldType(const EWorldType::Type T) const override { return T == EWorldType::Game || T == EWorldType::PIE || T == EWorldType::Editor; }
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoWaterSubsystem, STATGROUP_Tickables); }
	virtual void Deinitialize() override;

	FVector ViewLocation() const { return View; }
	const FWaterMap& GetMap() const { return Map; }
	FRandomStream Rng;

private:
	void Advance(float Dt);
	void FindAssets();
	void UploadMap();
	float NatureScalar(FName Name, float Default) const;
	FVector NatureVector(FName Name, const FVector& Default) const;

	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtWave0;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtWave1;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtRiver;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtCausticLake;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtCausticRiver;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtRipple;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtCoreRipples;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtTrample;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtMapA;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtMapB;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> RtMapZ;
	UPROPERTY(Transient) TObjectPtr<UMaterialParameterCollection> MpcNature;
	UPROPERTY(Transient) TObjectPtr<UMaterialParameterCollection> MpcWater;
	UPROPERTY(Transient) TObjectPtr<ADinoWaterFx> Fx;

	FWaterMap Map;
	void* UploadedTo = nullptr;
	bool bCheckedMap = false;
	TSharedPtr<FWaterGpuState> Gpu;
	TArray<FWaterStamp> Stamps, Tramples;
	FVector View = FVector::ZeroVector, Focus = FVector::ZeroVector;
	TArray<FVector3f> NearRocks; FVector2f RockCenter = FVector2f(1e9f, 1e9f);
	FVector2f Center = FVector2f(1e9f, 1e9f), TrampleCenter = FVector2f(1e9f, 1e9f);
	FVector PatchAt = FVector::ZeroVector; bool bPatch = false;
	double Clock = 0;
	double LastRipple = -1e9, LastTrample = -1e9;
	float Wind = -1.f, TestWind = -1.f, TrampleDebt = 0.f;
	bool bManual = false, bFocus = false, bAssets = false, bTriedData = false, bReset = true;
};
