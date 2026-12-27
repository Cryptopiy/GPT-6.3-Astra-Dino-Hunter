// Read-only data of the reserve: heights, water, surfaces, biomes, trails, trees. Loaded once, then safe to
// read from any thread. All positions are Unreal world centimetres; +X points at the twin peaks, +Y to the right.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"

/** One tree trunk (or other solid obstacle) used for collision, cover, sight and steering. */
struct FDinoTrunk
{
	FVector3f Base;      // cm, on the ground
	float RadiusCm;      // at breast height
	float HeightCm;
	uint8 Kind;          // 0 conifer, 1 broadleaf, 2 dead snag, 3 boulder, 4 log
	float CrownRadiusCm;
	int32 RockIndex = INDEX_NONE;
};

struct DINOCORE_API FDinoWorldMap
{
	/** Loads <Project>/Content/WorldData. Safe to call many times. */
	static const FDinoWorldMap& Get();
	static FQuat GroveRotation(float Yaw, float Tilt, const FVector3f& GroundNormal);
	bool IsLoaded() const { return bLoaded; }

	/** Terrain height without water. Bilinear, matches the landscape collision. */
	float Height(double X, double Y) const;
	FVector3f Normal(double X, double Y, float StepCm = 100.f) const;
	/** Water surface height, or -BIG_NUMBER where there is no water. */
	float Water(double X, double Y) const;
	float WaterDepth(double X, double Y) const { return FMath::Max(0.f, Water(X, Y) - Height(X, Y)); }
	/** Flow of the river in cm/s (zero in the lake). */
	FVector2f Flow(double X, double Y) const;
	/** Ground the animal or player stands on: max(terrain, ice). */
	float Ground(double X, double Y, bool bIce) const;

	EDinoSurface Surface(double X, double Y) const;
	/** 0..1 crown cover above this point. */
	float Canopy(double X, double Y) const;
	/** 0..1 how much the undergrowth hides something 1 metre tall. */
	float Undergrowth(double X, double Y) const;
	/** 0..1, 1 on a trail. */
	float Trail(double X, double Y) const;
	/** 0..1 suitability of the point for a habitat (index = EDinoPlace). */
	float Habitat(EDinoPlace Place, double X, double Y) const;
	/** Slope as rise/run. */
	float Slope(double X, double Y) const;
	bool InsidePlayable(double X, double Y, float MarginCm = 0.f) const;

	/** Solid trunks near a point. */
	void QueryTrunks(const FVector2D& P, float RadiusCm, TArray<const FDinoTrunk*, TInlineAllocator<64>>& Out) const;
	/** Nearest hit of a segment against the terrain and trunks; no physics scene is needed. */
	bool Raycast(const FVector& A, const FVector& B, FVector& OutHit, FVector& OutNormal, EDinoSurface& OutSurface) const;
	/** 0..1 how much of the line of sight is blocked by trunks, terrain and undergrowth. */
	float SightBlock(const FVector& Eye, const FVector& Target) const;

	/** Named viewpoints: "Lake", "River", "OldForest"... and "Style01" etc. */
	struct FViewpoint { FName Name; FVector Pos; FRotator Rot; float Fov; };
	const TArray<FViewpoint>& Viewpoints() const { return Views; }
	const FViewpoint* FindView(FName Name) const;
	/** The centre of the main location of this kind. */
	FVector PlaceCenter(EDinoPlace Place) const;

	/** Raw access for tools and the scatter code. */
	int32 HeightRes = 0;           // samples per side
	double HeightStep = 100.0;     // cm between samples
	double Half = 0.0;             // half size of the height map in cm
	TArray64<uint16> HeightRaw;
	float HeightScale = 1.f, HeightOffset = 0.f;   // cm = raw * scale + offset
	int32 MaskRes = 0;
	double MaskStep = 200.0;
	TArray64<uint8> MaskSurface, MaskCanopy, MaskUnder, MaskTrail, MaskBiome[8];
	TArray64<uint16> WaterRaw;     // 0 = none, same scale as heights
	TArray64<int8> FlowRaw;        // 2 per sample, 127 = 300 cm/s
	TArray<FDinoTrunk> Trunks;

private:
	void Load();
	int32 MaskIndex(double X, double Y) const;
	float SampleMask(const TArray64<uint8>& M, double X, double Y) const;
	bool bLoaded = false;
	TArray<FViewpoint> Views;
	FVector Places[(int32)EDinoPlace::Count];
	int32 GridRes = 0;
	double GridStep = 1000.0;
	float MaxObstacleRadius = 0.f;
	TArray<int32> GridStart, GridItems;
	TSharedPtr<const struct FDinoRockTrace> RockTrace;
};
