// Ways through the reserve: a coarse cost grid, A* with personal taste and danger memory, and local steering between trunks.
// Everything reads FDinoWorldMap; no navigation mesh, no physics. Thread-safe after Build().
#pragma once

#include "CoreMinimal.h"
#include "DinoSpecies.h"
#include "DinoWorldMap.h"

/** A place that is avoided for a while: a shot, a death, a predator. */
struct FDinoDanger
{
	FVector2f P = FVector2f::ZeroVector;   // cm
	float RadiusM = 150.f;
	float Strength = 1.f;                  // 1 = a fresh shot
	double Hour = 0.0;                     // absolute game hour at which it happened
};

struct FDinoPathQuery
{
	FVector2f From = FVector2f::ZeroVector, To = FVector2f::ZeroVector;   // cm
	EDinoSpecies Species = EDinoSpecies::Triceratops;
	uint32 Seed = 0;                       // taste: every individual chooses its own way
	float CoverLike = 0.f;                 // -1 seeks open ground .. 1 seeks cover (stalking, wary animals)
	float Hurry = 0.f;                     // 1: straight ahead, trails and comfort do not matter
	TArray<FDinoDanger, TInlineAllocator<8>> Avoid;
};

struct DINOCREATURE_API FDinoPath
{
	TArray<FVector2f> Pts;                 // cm
	int32 Next = 0;
	bool bPartial = false;                 // the goal could not be reached
	bool IsValid() const { return Pts.Num() > 1 && Next < Pts.Num(); }
	void Reset() { Pts.Reset(); Next = 0; bPartial = false; }
	/** Moves along the path and returns the point LookM ahead of P. */
	FVector2f Advance(const FVector2f& P, float LookM);
	float LeftM(const FVector2f& P) const;
};

class DINOCREATURE_API FDinoNav
{
public:
	static constexpr float CellM = 8.f;
	static const FDinoNav& Get();          // built on first use (about 0.2 s)

	int32 Res() const { return N; }
	bool FindPath(const FDinoPathQuery& Q, FDinoPath& Out) const;
	/** Nearest point the species can stand on and reach from most of the map. */
	FVector2f Snap(EDinoSpecies Species, const FVector2f& P, float MaxM = 200.f) const;
	bool CanStand(EDinoSpecies Species, const FVector2f& P) const;

	/** Nearest shore point where an animal can drink standing dry or shallow, within RadiusM. */
	bool FindShore(EDinoSpecies Species, const FVector2f& P, float RadiusM, FRandomStream& Rng, FVector2f& Stand, FVector2f& Muzzle) const;

	/** One of about a dozen headings around Want that is free of trunks, deep water and cliffs. Returns a unit vector. */
	static FVector2f Steer(const FDinoSpeciesMind& Sp, const FVector2f& P, const FVector2f& Want, const FVector2f& Last, float SpeedMS,
		TConstArrayView<FVector3f> Others /* x, y cm, radius cm */, float& OutClear);

	struct FCell { uint8 Slope, Depth, Trunks, Trail, Under, Canopy; };   // Slope 255 = 2.0, Depth 255 = 5.1 m, others 255 = 1
	const FCell& Cell(int32 X, int32 Y) const { return Cells[Y * N + X]; }
	FIntPoint ToCell(const FVector2f& P) const;
	FVector2f ToWorld(int32 X, int32 Y) const;

private:
	void Build();
	bool Passable(const FDinoSpeciesMind& Sp, const FCell& C) const { return C.Slope * (2.f / 255.f) <= Sp.MaxSlope && C.Depth * 0.02f <= Sp.WadeM; }
	int32 N = 0;
	float Half = 0.f;
	TArray<FCell> Cells;
	TArray<uint8> Reach[(int32)EDinoSpecies::Count];   // 1 = part of the largest connected area of the species
};
