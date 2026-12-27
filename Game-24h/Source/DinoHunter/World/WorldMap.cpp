#include "WorldMap.h"
#include "Engine/Engine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogWorldMap, Log, All);

static const TCHAR* ZoneNames[9] = { TEXT("z_oldforest"), TEXT("z_youngforest"), TEXT("z_aspen"), TEXT("z_willow"), TEXT("z_meadow"), TEXT("z_gravel"), TEXT("z_rock"), TEXT("z_marsh"), TEXT("z_camp") };

UWorldMapSubsystem* UWorldMapSubsystem::Get() { return GEngine ? GEngine->GetEngineSubsystem<UWorldMapSubsystem>() : nullptr; }

void UWorldMapSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Load(FPaths::ProjectContentDir() / TEXT("Data/world.bin"));
}

bool UWorldMapSubsystem::Load(const FString& File)
{
	const double T0 = FPlatformTime::Seconds();
	Data.Reset(); Grids.Reset(); Lines.Reset(); H = W = FX = FY = Shore = Surf = Trail = Stream = Canopy = Moist = nullptr;
	for (int32 i = 0; i < 9; ++i) { Zones[i] = nullptr; ZoneCells[i].Reset(); }
	if (!FFileHelper::LoadFileToArray(Data, *File, FILEREAD_Silent)) { UE_LOG(LogWorldMap, Warning, TEXT("no world map: %s"), *File); return false; }
	int64 At = 0;
	auto Read = [&](auto& V) { if (At + (int64)sizeof(V) <= Data.Num()) FMemory::Memcpy(&V, Data.GetData() + At, sizeof(V)); At += sizeof(V); };
	uint32 Magic = 0, Version = 0; int32 Count = 0, NumLines = 0; int64 LinePos = 0;
	Read(Magic); Read(Version); Read(Count); Read(NumLines); Read(LinePos);
	if (Magic != 0x444C5744u || Version != 1 || Count < 1 || Count > 64) { UE_LOG(LogWorldMap, Error, TEXT("bad world map: %s"), *File); Data.Reset(); return false; }
	static const int32 Bytes[] = { 1, 1, 2, 2, 4 };
	for (int32 i = 0; i < Count; ++i)
	{
		ANSICHAR Name[17] = {}; for (int32 c = 0; c < 16; ++c) Read(Name[c]);
		FWorldGrid G; int32 Type = 0; Read(G.N); Read(G.Step); Read(G.Origin); Read(Type); Read(G.Scale); Read(G.Offset); Read(G.Pos);
		G.Type = (uint8)Type;
		if (Type < 0 || Type > 4 || G.Pos < 0 || G.Pos + (int64)G.N * G.N * Bytes[Type] > Data.Num()) { UE_LOG(LogWorldMap, Error, TEXT("broken grid %hs"), Name); Data.Reset(); Grids.Reset(); return false; }
		Grids.Add(FString(Name), G);
	}
	At = LinePos;
	for (int32 i = 0; i < NumLines && At + 8 <= Data.Num(); ++i)
	{
		FWorldLine& L = Lines.AddDefaulted_GetRef(); int32 n = 0; Read(L.Kind); Read(n);
		n = FMath::Clamp<int64>(n, 0, (Data.Num() - At) / 16); L.Points.SetNumUninitialized(n);
		if (n) FMemory::Memcpy(L.Points.GetData(), Data.GetData() + At, (int64)n * 16);
		At += (int64)n * 16;
	}
	H = Find(TEXT("height")); W = Find(TEXT("water_z")); FX = Find(TEXT("flow_x")); FY = Find(TEXT("flow_y")); Shore = Find(TEXT("shore")); Surf = Find(TEXT("surface"));
	Trail = Find(TEXT("trail")); Stream = Find(TEXT("stream")); Canopy = Find(TEXT("canopy")); Moist = Find(TEXT("moisture"));
	for (int32 z = 0; z < 9; ++z)
	{
		Zones[z] = Find(ZoneNames[z]);
		if (const FWorldGrid* G = Zones[z])
			for (int32 X = 1; X < G->N - 1; X += 2) for (int32 Y = 1; Y < G->N - 1; Y += 2) if (Raw(*G, X, Y) >= 0.5f) ZoneCells[z].Add(X * G->N + Y);
	}
	UE_LOG(LogWorldMap, Log, TEXT("world map: %d grids, %d lines, %.1f MB, %.0f ms"), Count, Lines.Num(), Data.Num() / 1048576.0, (FPlatformTime::Seconds() - T0) * 1000);
	return true;
}

const FWorldGrid* UWorldMapSubsystem::Find(const TCHAR* Name) const { return Grids.Find(Name); }

float UWorldMapSubsystem::Raw(const FWorldGrid& G, int32 X, int32 Y) const
{
	const int64 i = (int64)X * G.N + Y; const uint8* D = Data.GetData() + G.Pos;
	switch (G.Type)
	{
	case 0: return D[i] * G.Scale + G.Offset;
	case 1: return ((const int8*)D)[i] * G.Scale + G.Offset;
	case 2: return ((const uint16*)D)[i] * G.Scale + G.Offset;
	case 3: return ((const int16*)D)[i] * G.Scale + G.Offset;
	default: return ((const float*)D)[i] * G.Scale + G.Offset;
	}
}

float UWorldMapSubsystem::Bilinear(const FWorldGrid* G, FVector2D P) const
{
	if (!G) return 0.f;
	const float x = FMath::Clamp((float)(P.X - G->Origin) / G->Step, 0.f, G->N - 1.001f), y = FMath::Clamp((float)(P.Y - G->Origin) / G->Step, 0.f, G->N - 1.001f);
	const int32 i = (int32)x, j = (int32)y; const float a = x - i, b = y - j;
	return FMath::Lerp(FMath::Lerp(Raw(*G, i, j), Raw(*G, i, j + 1), b), FMath::Lerp(Raw(*G, i + 1, j), Raw(*G, i + 1, j + 1), b), a);
}

float UWorldMapSubsystem::Nearest(const FWorldGrid* G, FVector2D P) const
{
	if (!G) return 0.f;
	return Raw(*G, FMath::Clamp(FMath::RoundToInt32((P.X - G->Origin) / G->Step), 0, G->N - 1), FMath::Clamp(FMath::RoundToInt32((P.Y - G->Origin) / G->Step), 0, G->N - 1));
}

float UWorldMapSubsystem::HeightAt(FVector2D P) const { return Bilinear(H, P); }

FVector UWorldMapSubsystem::NormalAt(FVector2D P, float Span) const
{
	const float S = FMath::Max(Span, 1.f);
	return FVector(HeightAt(P - FVector2D(S, 0)) - HeightAt(P + FVector2D(S, 0)), HeightAt(P - FVector2D(0, S)) - HeightAt(P + FVector2D(0, S)), 2 * S).GetSafeNormal();
}

float UWorldMapSubsystem::SlopeAt(FVector2D P) const { return FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp((float)NormalAt(P).Z, -1.f, 1.f))); }

FWorldWater UWorldMapSubsystem::WaterAt(FVector2D P) const
{
	FWorldWater R;
	if (!W || !H) return R;
	const float x = FMath::Clamp((float)(P.X - W->Origin) / W->Step, 0.f, W->N - 1.001f), y = FMath::Clamp((float)(P.Y - W->Origin) / W->Step, 0.f, W->N - 1.001f);
	const int32 i = (int32)x, j = (int32)y; float Sum = 0, Wt = 0;
	const uint16* D = (const uint16*)(Data.GetData() + W->Pos);
	for (int32 k = 0; k < 4; ++k)
	{
		const int32 a = i + (k & 1), b = j + (k >> 1); const uint16 V = D[(int64)a * W->N + b];
		if (V == 65535) continue; // dry
		const float w = (1 - FMath::Abs(x - a)) * (1 - FMath::Abs(y - b)) + 1e-4f; Sum += w * (V * W->Scale + W->Offset); Wt += w;
	}
	if (Wt <= 0) return R;
	const float Z = Sum / Wt, Depth = Z - HeightAt(P);
	if (Depth <= 0.5f) return R;
	R.bWater = true; R.SurfaceZ = Z; R.Depth = Depth; R.Flow = FVector2D(Bilinear(FX, P), Bilinear(FY, P));
	return R;
}

EWorldSurface UWorldMapSubsystem::GroundAt(FVector2D P) const { return (EWorldSurface)FMath::Clamp((int32)Nearest(Surf, P), 0, 5); }
EWorldSurface UWorldMapSubsystem::SurfaceAt(FVector2D P) const { return WaterAt(P).Depth > 3.f ? EWorldSurface::Water : GroundAt(P); }

EWorldZone UWorldMapSubsystem::ZoneAt(FVector2D P) const
{
	int32 Best = 9; float V = 0.05f;
	for (int32 z = 0; z < 9; ++z) { const float w = Bilinear(Zones[z], P); if (w > V) { V = w; Best = z; } }
	return (EWorldZone)Best;
}

float UWorldMapSubsystem::ZoneWeight(FVector2D P, EWorldZone Zone) const { return (int32)Zone < 9 ? Bilinear(Zones[(int32)Zone], P) : 0.f; }
float UWorldMapSubsystem::TrailDistance(FVector2D P) const { return Bilinear(Trail, P); }
float UWorldMapSubsystem::StreamDistance(FVector2D P) const { return Bilinear(Stream, P); }
float UWorldMapSubsystem::ShoreDistance(FVector2D P) const { return Bilinear(Shore, P); }
float UWorldMapSubsystem::CanopyAt(FVector2D P) const { return Bilinear(Canopy, P); }
float UWorldMapSubsystem::MoistureAt(FVector2D P) const { return Bilinear(Moist, P); }

bool UWorldMapSubsystem::RandomPointInZone(EWorldZone Zone, FRandomStream& Rng, FVector& Out, float MaxSlope, FVector2D Center, float Radius) const
{
	const int32 z = (int32)Zone; if (z >= 9 || !Zones[z] || !ZoneCells[z].Num()) return false;
	const FWorldGrid& G = *Zones[z];
	for (int32 Try = 0; Try < 4000; ++Try)
	{
		const int32 c = ZoneCells[z][Rng.RandHelper(ZoneCells[z].Num())];
		const FVector2D P(G.Origin + (c / G.N + Rng.FRandRange(-1.f, 1.f)) * G.Step, G.Origin + (c % G.N + Rng.FRandRange(-1.f, 1.f)) * G.Step);
		if (Radius > 0 && FVector2D::DistSquared(P, Center) > FMath::Square((double)Radius)) continue;
		if (ShoreDistance(P) < 60.f || SlopeAt(P) > MaxSlope) continue;
		Out = FVector(P, HeightAt(P)); return true;
	}
	return false;
}

FVector UWorldMapSubsystem::NearestShorePoint(FVector2D P) const
{
	for (int32 i = 0; i < 12; ++i)
	{
		const float D = ShoreDistance(P); if (FMath::Abs(D) < 30.f) break;
		const float S = FMath::Clamp(FMath::Abs(D) * 0.2f, 150.f, 1500.f);
		const FVector2D G = FVector2D(ShoreDistance(P + FVector2D(S, 0)) - ShoreDistance(P - FVector2D(S, 0)), ShoreDistance(P + FVector2D(0, S)) - ShoreDistance(P - FVector2D(0, S))).GetSafeNormal();
		if (G.IsNearlyZero()) break;
		P -= G * D * (i < 6 ? 1.0 : 0.5);
		P.X = FMath::Clamp(P.X, (double)-HalfSize, (double)HalfSize); P.Y = FMath::Clamp(P.Y, (double)-HalfSize, (double)HalfSize);
	}
	return FVector(P, HeightAt(P));
}

bool UWorldMapSubsystem::IsWalkable(FVector2D P, float MaxSlope, float MaxDepth) const
{
	return FMath::Abs(P.X) < HalfSize - 200 && FMath::Abs(P.Y) < HalfSize - 200 && WaterAt(P).Depth <= MaxDepth && SlopeAt(P) <= MaxSlope;
}
