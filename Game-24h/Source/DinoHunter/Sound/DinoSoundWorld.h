#pragma once
// What the sound needs to know about the place: a coarse map of cover, height and noisy water (Content/Data/audio_world.bin,
// made by Scripts/ue/audio_import.py) and time, weather, wind from the Nature team. Metres here, world locations in cm.
#include "CoreMinimal.h"

struct FDinoSoundZone
{
	float Canopy = 0, Conifer = 0, Broad = 0, Grass = 0, Rock = 0;   // 0..1, Conifer and Broad are shares of the crown cover
	float LakeDist = 1000;   // m to the lake edge, negative on the lake
	float WaterDb = 0;       // level of running water at this point
	float Height = 0;        // m
	bool bKnown = false;
};

struct FDinoSoundEnv
{
	float Hour = 9, Season = 1.5f, Rain = 0, SnowFall = 0, SnowCover = 0, Wetness = 0, IceCover = 0, LeafFall = 0, GrassDry = 0, SunElevation = 35, Temperature = 15;
	bool bMorning = true;
};

/** One flash that will be heard. */
struct FDinoThunder { FVector Place; float Distance; float In; float Strength; };

/** Cell of water that makes noise. */
struct FDinoWaterCell { FVector3f P; float Power; uint8 Type; };   // metres; energy at 1 m; 0 river, 1 riffle, 2 stream, 3 lake shore

class FDinoSoundWorld
{
public:
	bool Load();
	FDinoSoundZone ZoneAt(const FVector& Cm) const;
	/** Loss in dB at ~500 Hz by the terrain between two points; 0 = free line of sight. */
	float TerrainLoss(const FVector& A, const FVector& B) const;
	/** Mean crown cover along the way. */
	float CoverAlong(const FVector& A, const FVector& B) const;

	struct FWaterSum { double E = 0, D = 0; FVector2D C = FVector2D::ZeroVector; double Z = 0; };
	/** Energy of the water of one type round a point, split at a direction into two sides (Side = unit vector to the right of the split). */
	void SumWater(const FVector& Ear, int32 Type, const FVector2D& Side, FWaterSum Out[2]) const;

	/** Refreshes time, weather; collects new lightning. */
	void Update(UWorld* W, float Dt);
	FVector WindAt(UWorld* W, const FVector& P) const;

	FDinoSoundEnv Env;
	TArray<FDinoThunder> Thunder;

	// tests: fixed values instead of Nature and map
	bool bTestEnv = false; float TestWind = 1.5f, TestGust = 0.5f, TestWindYaw = 45.f;
	TOptional<FDinoSoundZone> TestZone; bool bTestDry = false;
	TArray<FDinoWaterCell> Cells;
private:
	int32 N = 0; float Step = 6, Half = 1512;
	TArray<uint8> Canopy, Conifer, Broad, Grass, Rock, WaterDb; TArray<int16> Height, LakeDist;
	int32 StrikeSeen = MIN_int32; float LastAge = 1e9f;
	double Clock = 0;
	bool Cell(const FVector& Cm, int32& I, float& Fx, float& Fy) const;
};
