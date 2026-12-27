#pragma once
// The reserve as data: height, water, zones, trails for gameplay code. File Content/Data/world.bin, written by Scripts/world/export.py,
// layout in Docs/TERRAIN.md. All queries take and return Unreal world units (cm); depth and distances too, speeds in cm/s.
#include "CoreMinimal.h"
#include "Subsystems/EngineSubsystem.h"
#include "WorldMap.generated.h"

UENUM(BlueprintType)
enum class EWorldSurface : uint8 { Dirt, Mud, Moss, Grass, Gravel, Rock, Water, Snow };

UENUM(BlueprintType)
enum class EWorldZone : uint8 { OldForest, YoungForest, Aspen, Willow, Meadow, Gravel, Rock, Marsh, Camp, None };

USTRUCT(BlueprintType)
struct DINOHUNTER_API FWorldWater
{
	GENERATED_BODY()
	/** false on dry ground */
	UPROPERTY(BlueprintReadOnly, Category = World) bool bWater = false;
	UPROPERTY(BlueprintReadOnly, Category = World) float SurfaceZ = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = World) float Depth = 0.f;
	/** current, cm/s, world x y */
	UPROPERTY(BlueprintReadOnly, Category = World) FVector2D Flow = FVector2D::ZeroVector;
};

/** a trail (kind 0), stream (1) or the river (2, runs upstream -> lake). Points: x, y, z in cm, W = full width in cm */
struct DINOHUNTER_API FWorldLine
{
	int32 Kind = 0;
	TArray<FVector4f> Points;
};

/** one packed grid; value = raw * Scale + Offset */
struct FWorldGrid
{
	int32 N = 0; float Step = 150.f, Origin = -151200.f; uint8 Type = 0; float Scale = 1.f, Offset = 0.f; int64 Pos = -1;
};

UCLASS()
class DINOHUNTER_API UWorldMapSubsystem : public UEngineSubsystem
{
	GENERATED_BODY()
public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	static UWorldMapSubsystem* Get();

	UFUNCTION(BlueprintCallable, Category = World) bool Load(const FString& File);
	UFUNCTION(BlueprintPure, Category = World) bool IsLoaded() const { return Data.Num() > 0; }
	/** playable square, half size in cm */
	static constexpr float HalfSize = 151200.f;

	/** ground height (river bed and lake bed under water). 1.5 m grid: within a few cm of the landscape; trace when feet must touch */
	UFUNCTION(BlueprintPure, Category = World) float HeightAt(FVector2D P) const;
	UFUNCTION(BlueprintPure, Category = World) FVector NormalAt(FVector2D P, float Span = 150.f) const;
	UFUNCTION(BlueprintPure, Category = World) float SlopeAt(FVector2D P) const;
	UFUNCTION(BlueprintPure, Category = World) FWorldWater WaterAt(FVector2D P) const;
	UFUNCTION(BlueprintPure, Category = World) float DepthAt(FVector2D P) const { return WaterAt(P).Depth; }
	/** Water when deeper than 3 cm. Snow is decided by the season code, never returned here */
	UFUNCTION(BlueprintPure, Category = World) EWorldSurface SurfaceAt(FVector2D P) const;
	/** what lies under the water or grass, never Water */
	UFUNCTION(BlueprintPure, Category = World) EWorldSurface GroundAt(FVector2D P) const;
	UFUNCTION(BlueprintPure, Category = World) EWorldZone ZoneAt(FVector2D P) const;
	UFUNCTION(BlueprintPure, Category = World) float ZoneWeight(FVector2D P, EWorldZone Zone) const;
	/** cm to the nearest game trail, at most about 6000 */
	UFUNCTION(BlueprintPure, Category = World) float TrailDistance(FVector2D P) const;
	UFUNCTION(BlueprintPure, Category = World) float StreamDistance(FVector2D P) const;
	/** cm to the water edge, negative in water */
	UFUNCTION(BlueprintPure, Category = World) float ShoreDistance(FVector2D P) const;
	/** planned crown cover 0..1 */
	UFUNCTION(BlueprintPure, Category = World) float CanopyAt(FVector2D P) const;
	UFUNCTION(BlueprintPure, Category = World) float MoistureAt(FVector2D P) const;
	/** a point where the zone weight is at least 0.5, dry, not steeper than MaxSlope degrees; within Radius (cm) of Center if Radius > 0 */
	bool RandomPointInZone(EWorldZone Zone, FRandomStream& Rng, FVector& Out, float MaxSlope = 30.f, FVector2D Center = FVector2D::ZeroVector, float Radius = 0.f) const;
	/** nearest point on the water edge (follows the distance field) */
	UFUNCTION(BlueprintPure, Category = World) FVector NearestShorePoint(FVector2D P) const;
	/** can something that wades MaxDepth cm deep and climbs MaxSlope degrees stand here */
	UFUNCTION(BlueprintPure, Category = World) bool IsWalkable(FVector2D P, float MaxSlope = 38.f, float MaxDepth = 120.f) const;
	const TArray<FWorldLine>& GetLines() const { return Lines; }

private:
	const FWorldGrid* Find(const TCHAR* Name) const;
	float Raw(const FWorldGrid& G, int32 X, int32 Y) const;
	float Bilinear(const FWorldGrid* G, FVector2D P) const;
	float Nearest(const FWorldGrid* G, FVector2D P) const;

	TArray<uint8> Data;
	TMap<FString, FWorldGrid> Grids;
	const FWorldGrid *H = nullptr, *W = nullptr, *FX = nullptr, *FY = nullptr, *Shore = nullptr, *Surf = nullptr, *Trail = nullptr, *Stream = nullptr, *Canopy = nullptr, *Moist = nullptr;
	const FWorldGrid* Zones[9] = {};
	TArray<int32> ZoneCells[9];
	TArray<FWorldLine> Lines;
};
