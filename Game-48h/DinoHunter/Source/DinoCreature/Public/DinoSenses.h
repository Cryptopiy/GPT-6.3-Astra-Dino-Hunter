// What an animal can smell, hear and see. Pure functions of the real state of the air, the light and the ground:
// no zones around the player. Every result is a strength; what the animal concludes from it is decided in DinoMind.
#pragma once

#include "CoreMinimal.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoSpecies.h"

/** The air of this moment, taken once per simulation step. */
struct FDinoAir
{
	FVector2f WindDir = FVector2f(1, 0);   // blows toward
	float Wind = 2.f, Gust = 0.f;          // m/s, 0..1
	float Rain = 0.f, SnowFall = 0.f, SnowCover = 0.f, Fog = 0.f, Storm = 0.f, Flash = 0.f, Wetness = 0.f;
	float DayLight = 1.f, Moon = 0.f, TempC = 12.f, SunElev = 30.f;
	double Time = 0.0;                     // simulation seconds
	void Take(const FDinoEnvState& S, double InTime);
	/** 0..1 light for eyes. */
	float Light() const { return FMath::Clamp(FMath::Max3(DayLight, 0.06f + 0.22f * Moon, Flash * 0.8f), 0.f, 1.f); }
};

/** Something that can be seen. */
struct FDinoSeen
{
	FVector Feet = FVector::ZeroVector;    // cm
	float HeightM = 1.8f;
	float WidthM = 0.5f;
	float SpeedMS = 0.f;
	float Exposure = 1.f;                  // 0 hidden in plants .. 1 in the open
	bool bLight = false;                   // carries a torch
};

namespace DinoSense
{
	/** Relative concentration at P of a source at S; 1 = close and strong. The plume widens, meanders and is washed out. */
	DINOCREATURE_API float Scent(const FVector2f& P, const FVector2f& S, float Emission, uint32 SourceSeed, const FDinoAir& Air);
	/** 0..1 loudness of a noise for this species at P, after masking by rain, wind and running water, distance and terrain. */
	DINOCREATURE_API float Hear(const FDinoSpeciesMind& Sp, const FVector& Ear, const FDinoNoise& Noise, const FDinoAir& Air);
	/** 0..1 how clearly the eye sees the target. HeadYaw: where the head points. bLine: test trunks, plants and hills (slow). */
	DINOCREATURE_API float See(const FDinoSpeciesMind& Sp, const FVector& Eye, float HeadYawDeg, const FDinoSeen& T, const FDinoAir& Air, bool bLine);
	/** 0..1 how loud running water, rain and wind are here. */
	DINOCREATURE_API float Masking(const FVector2f& P, const FDinoAir& Air);
	/** Smallest scent that a species notices. */
	inline float ScentThreshold(const FDinoSpeciesMind& Sp) { return 0.042f / FMath::Max(Sp.Smell, 0.01f); }
}
