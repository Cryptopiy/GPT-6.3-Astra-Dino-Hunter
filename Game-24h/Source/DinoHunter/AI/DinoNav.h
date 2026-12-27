#pragma once
// Way finding without a navmesh: cost grids per species, two level A* on worker threads, smoothing into natural curves.
#include "CoreMinimal.h"
#include "Tasks/Task.h"
#include "AI/DinoAIMap.h"

#include <atomic>
struct FDinoMindParams;
using TAtomicStat = std::atomic<int32>;

/** A place an animal would rather go round. */
struct FDinoDangerSpot { FVector2D P = FVector2D::ZeroVector; float R = 15000.f; float W = 1.f; double Time = 0.0; uint8 Kind = 0; };

struct FDinoPath
{
	TArray<FVector2D> P;       // about 4 m apart, cm
	float Length = 0.f;        // m
	bool bComplete = false;    // reaches the goal
	FVector2D At(float S) const { if (P.Num() == 0) return FVector2D::ZeroVector; const float F = FMath::Clamp(S / Step, 0.f, float(P.Num() - 1)); const int32 I = FMath::Min(int32(F), FMath::Max(0, P.Num() - 2)); return P.Num() == 1 ? P[0] : FMath::Lerp(P[I], P[I + 1], double(F - I)); }
	/** Station (m) of the nearest point, searched near a known station. */
	float Project(const FVector2D& Q, float Near, float Window = 40.f) const;
	float Step = 4.f;          // m between points
};
using FDinoPathPtr = TSharedPtr<const FDinoPath, ESPMode::ThreadSafe>;

struct FDinoPathQuery
{
	int32 Species = 0;
	FVector2D From = FVector2D::ZeroVector, To = FVector2D::ZeroVector;
	TArray<FDinoDangerSpot> Avoid;
	int32 Seed = 0;            // small taste differences, so two animals do not walk the same line
	float Wander = 0.35f;
};

/** Runs on a worker. The result is taken at a fixed game time, so a fixed time step gives the same hunt every time. */
struct FDinoPathJob
{
	UE::Tasks::TTask<FDinoPathPtr> Task;
	double ReadyAt = 0.0;
	bool Done(double Now, bool bWait) { return Now >= ReadyAt && (bWait || Task.IsCompleted()); }
	FDinoPathPtr Get() { return Task.GetResult(); }
};

class DINOHUNTER_API FDinoNav
{
public:
	static constexpr int32 N = FDinoAIMap::N;
	static constexpr int32 K = FDinoAIMap::K;
	static constexpr int32 CN = FDinoAIMap::CN;
	void Build(const FDinoAIMap& InMap);
	bool IsReady() const { return All.IsValid(); }

	uint8 CostAt(int32 Sp, const FVector2D& P) const { int32 X, Y; return FDinoAIMap::ToCell(P, X, Y) ? All->A[Sp].Cost[FDinoAIMap::Index(X, Y)] : 0; }
	bool Passable(int32 Sp, const FVector2D& P) const { return CostAt(Sp, P) != 0; }
	uint16 Region(int32 Sp, const FVector2D& P) const { return All->A[Sp].Region[FDinoAIMap::CellAt(P)]; }
	uint16 MainRegion(int32 Sp) const { return All->A[Sp].Main; }
	bool Reachable(int32 Sp, const FVector2D& From, const FVector2D& To) const { const uint16 R = Region(Sp, To); return R != 0 && R == Region(Sp, From); }
	/** Moves P to the nearest passable cell (of a region if given) within MaxCells. */
	bool Snap(int32 Sp, FVector2D& P, int32 MaxCells = 12, uint16 InRegion = 0) const;
	/** Straight line without obstacles; returns the mean cost, 0 if blocked. */
	float LineCost(int32 Sp, const FVector2D& From, const FVector2D& To) const;

	FDinoPathPtr Find(const FDinoPathQuery& Q) const;
	static TAtomicStat Finds;                       // statistics
	static TAtomicStat Fallbacks;
	static TAtomicStat WorstUs;
	TSharedPtr<FDinoPathJob> Request(const FDinoPathQuery& Q, double Now) const;

private:
	struct FAgent
	{
		TArray<uint8> Cost;       // 16 = 1.0, 0 = blocked
		TArray<uint16> Region;
		TArray<float> Coarse;     // 0 = blocked
		TArray<uint8> Links;      // 8 neighbours
		uint16 Main = 0;
	};
	struct FAll { FAgent A[7]; };
	TSharedPtr<FAll, ESPMode::ThreadSafe> All;      // shared with the running jobs, copies of FDinoNav are cheap
	bool Fine(const FDinoPathQuery& Q, const TBitArray<>& Corridor, int32 Start, int32 Goal, TArray<int32>& Out) const;
	void Polish(const FDinoPathQuery& Q, const TArray<int32>& Cells, FDinoPath& Out) const;
	float Extra(const FDinoPathQuery& Q, const FVector2D& P) const;
};
