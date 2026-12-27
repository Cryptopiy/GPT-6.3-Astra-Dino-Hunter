// Lake, river and streams: surfaces, ripple field, ice at the margin.
// The water is a set of 32 m tiles that the vertex shader brings to the level given by FDinoWorldMap; no meshes are baked,
// so a changed world needs no new assets. Look: Shaders/DinoWater.ush. Tuning: material parameters Tint and Tune of /Game/World/M_Water.
#pragma once

#include "CoreMinimal.h"
#include "Async/Future.h"
#include "GameFramework/Actor.h"
#include "DinoGpu.h"
#include "DinoWater.generated.h"

class UDecalComponent;
class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;
class UPostProcessComponent;
class UTexture2D;
class UTextureRenderTarget2D;

/** One set of tileable waves, see Shaders/DinoWaves.usf. */
struct FDinoWaveSet
{
	struct FWave { float N, M, K, Omega, Phase0, Angle, Weight; };
	TArray<FWave> Waves;
	float TileCm = 400.f;
	float Sharp = 0.3f;
	float TimeScale = 1.f;
	bool bDirectional = true;
	void Init(int32 Seed, int32 Count, float Tile, float MinLambda, float MaxLambda, bool bInDirectional);
	/** WindDir in radians. Total slope is normalised to 0.1 rms. */
	TArray<FDinoWave> At(double Time, float WindDir) const;
};

UCLASS(NotPlaceable)
class DINOWORLD_API ADinoWater : public AActor
{
	GENERATED_BODY()
public:
	ADinoWater();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;

	static constexpr int32 NumLods = 6;
	/** Stones that stand in running water: xy and z of the centre on the bottom, w radius (cm). Boulders of FDinoWorldMap::Trunks are known already. */
	void AddStones(const TArray<FVector4f>& Stones);

private:
	struct FMaps
	{
		int32 Res = 0;
		TArray64<float> Level;           // cm, extended under the banks, -100000 where there is no water
		TArray64<FFloat16Color> Flow;    // flow m/s, depth m, distance to the shore m
		TArray64<FColor> Misc;           // R crowns above, G turbulence of the stream
	};
	struct FTile { FVector2f Centre; float Z; int8 Lod; };

	static TSharedPtr<FMaps, ESPMode::ThreadSafe> BuildMaps();
	void FinishBuild(const FMaps& Maps);
	void UpdateLods(const FVector& Eye, float Zoom, bool bForce);
	/** Flow around stones near the viewer: a 128 m window, 25 cm per texel, rebuilt in the background when the viewer has moved. */
	void UpdateStones(const FVector& Eye);
	static TArray64<FFloat16Color> BuildStoneWindow(TArray<FVector4f> Stones, FVector2D Origin);
	void SetShared(UMaterialInstanceDynamic* M) const;

	UPROPERTY(Transient) TArray<TObjectPtr<UInstancedStaticMeshComponent>> LodMeshes;
	UPROPERTY(Transient) TObjectPtr<UDecalComponent> Shore;
	UPROPERTY(Transient) TObjectPtr<UPostProcessComponent> Below;
	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> WaterMat;
	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> ShoreMat;
	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> BelowMat;
	UPROPERTY(Transient) TObjectPtr<UTexture2D> LevelTex;
	UPROPERTY(Transient) TObjectPtr<UTexture2D> FlowTex;
	UPROPERTY(Transient) TObjectPtr<UTexture2D> MiscTex;
	UPROPERTY(Transient) TObjectPtr<UTextureRenderTarget2D> WaveRT[3];

	UPROPERTY(Transient) TObjectPtr<UTexture2D> StoneTex;
	TArray<FVector4f> WetStones;
	FVector2D StoneOrigin = FVector2D(1e12), StonePendingOrigin = FVector2D(1e12);
	TFuture<TArray64<FFloat16Color>> StonePending;

	TArray<FTile> Tiles;
	FDinoWaveSet Waves[3];
	FVector LastEye = FVector(1e9);
	float LastZoom = 0.f;
	FLinearColor MapParam = FLinearColor::Black;
	bool bReady = false;
	TFuture<TSharedPtr<FMaps, ESPMode::ThreadSafe>> Pending;
};
