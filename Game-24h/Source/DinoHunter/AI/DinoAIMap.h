#pragma once
// The reserve as animals know it: 3 m grid (1008 x 1008) and 24 m grid (126 x 126), filled from UWorldMapSubsystem or from a synthetic
// stand-in with the same geography (Docs/WORLD.md). World positions in cm, +X north, +Y east.
#include "CoreMinimal.h"

enum class EDinoZone : uint8 { Water, OldForest, YoungForest, Aspen, Willow, Meadow, Gravel, Rock, Marsh, Camp, Num };

/** One sample of the ground, filled by whoever knows the terrain. */
struct FDinoGround
{
	float Z = 0.f;          // cm
	float Depth = 0.f;      // cm, 0 = dry
	float Slope = 0.f;      // degrees
	float Canopy = 0.f;     // 0..1
	float Trail = 100.f;    // m to the nearest game trail
	float Flow = 0.f;       // m/s
	EDinoZone Zone = EDinoZone::Meadow;
	bool bSolid = false;    // boulder field, cliff, camp furniture
};

struct FDinoAITrunk
{
	FVector2D P; float R; bool bLog = false;     // cm; bLog = lies on the ground
	/** High legs step over a fallen tree, only standing ones are in the way. */
	bool SteppedOverBy(float HeightM) const { return bLog && R * 2.f < HeightM * 26.f; }
};

struct FDinoAnchor { const TCHAR* Name; float X, Y, R; };   // metres

class DINOHUNTER_API FDinoAIMap
{
public:
	static constexpr int32 N = 1008;
	static constexpr int32 K = 8;
	static constexpr int32 CN = N / K;
	static constexpr double Cell = 300.0;
	static constexpr double Half = 151200.0;
	static constexpr double CCell = Cell * K;

	/** Coarse cell of 24 m: what an animal remembers about a place. */
	struct FPlace
	{
		float Zone[int32(EDinoZone::Num)] = {};  // shares
		float Z = 0.f;                           // cm, mean
		float Slope = 0.f;                       // mean
		float Trees = 0.f, Under = 0.f;          // 0..1
		float ShoreM = 1000.f;                   // to the nearest water
		int32 Drink = -1;                        // fine cell: dry, gentle, next to shallow water
		int32 Mud = -1;                          // fine cell to bathe in
		int32 Open = -1;                         // a passable fine cell near the middle
	};

	TArray<float> Z, Depth;
	TArray<uint8> Slope, Canopy, Trees, Under, Zone, Trail, Flow, Solid;
	TArray<uint16> Shore;                        // dm to the water edge, on dry land
	TArray<FPlace> Places;
	bool bSynthetic = false;

	void Fill(TFunctionRef<void(int32 X, int32 Y, const FVector2D& P, FDinoGround& Out)> Sample);
	void FillSynthetic(int32 Seed);

	static int32 Index(int32 X, int32 Y) { return X * N + Y; }
	static FVector2D Centre(int32 Cell_) { return FVector2D((Cell_ / N + 0.5) * Cell - Half, (Cell_ % N + 0.5) * Cell - Half); }
	static bool ToCell(const FVector2D& P, int32& X, int32& Y)
	{
		X = FMath::FloorToInt32((P.X + Half) / Cell); Y = FMath::FloorToInt32((P.Y + Half) / Cell);
		const bool bIn = X >= 0 && Y >= 0 && X < N && Y < N;
		X = FMath::Clamp(X, 0, N - 1); Y = FMath::Clamp(Y, 0, N - 1); return bIn;
	}
	static int32 CellAt(const FVector2D& P) { int32 X, Y; ToCell(P, X, Y); return Index(X, Y); }
	static int32 PlaceAt(const FVector2D& P) { int32 X, Y; ToCell(P, X, Y); return (X / K) * CN + Y / K; }
	static FVector2D PlaceCentre(int32 C) { return FVector2D((C / CN + 0.5) * CCell - Half, (C % CN + 0.5) * CCell - Half); }

	double HeightAt(const FVector2D& P) const;
	float DepthAt(const FVector2D& P) const { return Depth[CellAt(P)]; }
	EDinoZone ZoneAt(const FVector2D& P) const { return EDinoZone(Zone[CellAt(P)]); }

	/** How well a point can be seen from an eye: 1 open .. 0 hidden, terrain and plants. Seed-free, no randomness. */
	float Sight(const FVector& Eye, const FVector& Target) const;
	/** Is the target against the sky for this eye? */
	bool OnSkyline(const FVector& Eye, const FVector& Target) const;

	/** Trunks near a point: the forest (ADinoForest) if set, else invented ones from the density map. */
	TFunction<void(const FVector2D& P, double R, TArray<FDinoAITrunk>& Out)> TrunkProvider;
	/** Optical depth of trees and shrubs between two points from the real forest (optional, else the density map is used). */
	TFunction<float(const FVector& A, const FVector& B)> CoverProvider;
	TFunction<bool(const FVector& A, const FVector& B)> Screened;
	void Trunks(const FVector2D& P, double R, TArray<FDinoAITrunk>& Out) const;

	static const TArray<FDinoAnchor>& Anchors();
	static const FDinoAnchor* Anchor(const FString& Name);
	static const TCHAR* ZoneName(EDinoZone Z);

private:
	void Finish();
};
