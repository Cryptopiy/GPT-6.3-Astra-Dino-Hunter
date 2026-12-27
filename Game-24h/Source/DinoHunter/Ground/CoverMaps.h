#pragma once
// Maps of the reserve for the ground cover: Content/Data/cover.bin, written by Scripts/planting/plant_world.py (layout in Docs/PLANTING.md).
// Read only after loading, safe on every thread. Positions are metres: X north, Y east.
#include "CoreMinimal.h"

struct FCoverRaster
{
	TArray<uint8> D; int32 N = 0; float Half = 1512.f, Inv = 0.f, Scale = 1.f / 255.f, Bias = 0.f;
	float At(float X, float Y) const
	{
		const float U = FMath::Clamp((X + Half) * Inv, 0.f, N - 1.001f), V = FMath::Clamp((Y + Half) * Inv, 0.f, N - 1.001f);
		const int32 I = (int32)U, J = (int32)V; const float A = U - I, B = V - J; const uint8* P = D.GetData() + (int64)I * N + J;
		return ((P[0] * (1 - B) + P[1] * B) * (1 - A) + (P[N] * (1 - B) + P[N + 1] * B) * A) * Scale + Bias;
	}
	uint8 Nearest(float X, float Y) const { const int32 I = FMath::Clamp(FMath::RoundToInt((X + Half) * Inv), 0, N - 1), J = FMath::Clamp(FMath::RoundToInt((Y + Half) * Inv), 0, N - 1); return D[(int64)I * N + J]; }
};

enum ECoverZone { CZ_Old, CZ_Young, CZ_Aspen, CZ_Meadow, CZ_Willow, CZ_Gravel, CZ_Rock, CZ_Marsh, CZ_Camp, CZ_Num };

/** distances in metres to the surface of the nearest trunk, rock and lying log; negative inside */
struct FCoverNear { float Trunk = 9.f, Rock = 9.f, Log = 9.f; };

class DINOHUNTER_API FCoverMaps
{
public:
	bool Load(const FString& File);
	float Height(float X, float Y) const;                 // m
	FVector3f Normal(float X, float Y) const;             // of the ground, over 1.5 m
	FCoverNear Near(float X, float Y) const;

	FCoverRaster Light, Trail, Shore, Depth, Stream, Decid, Paint, PaintV, Moisture, Zone[CZ_Num];
	TArray<FName> PaintNames;
	float Half = 1512.f;
	bool bValid = false;
private:
	TArray<uint16> H; int32 HN = 0; float H0 = 0, HS = 1, HInv = 1;
	// discs (x,y,r,kind) and logs (x0,y0,x1,y1,r) in 8 m buckets
	TArray<FVector4f> Discs; struct FLog { float X0, Y0, X1, Y1, R; }; TArray<FLog> Logs;
	TArray<int32> DStart, DItem, LStart, LItem; int32 BN = 0; static constexpr float BS = 8.f;
	int32 Bucket(float V) const { return FMath::Clamp((int32)((V + Half) / BS), 0, BN - 1); }
	static void Csr(const TArray<TPair<int32, int32>>& In, int32 Cells, TArray<int32>& Start, TArray<int32>& Item);
};
