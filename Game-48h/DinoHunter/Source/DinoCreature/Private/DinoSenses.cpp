#include "DinoSenses.h"
#include "DinoWorldMap.h"

void FDinoAir::Take(const FDinoEnvState& S, double InTime)
{
	const float R = FMath::DegreesToRadians(S.WindDirDeg);
	WindDir = FVector2f(FMath::Cos(R), FMath::Sin(R));
	Wind = S.WindSpeed; Gust = S.Gust;
	Rain = S.Rain; SnowFall = S.SnowFall; SnowCover = S.SnowCover; Fog = S.Fog; Storm = S.Storm; Flash = S.Flash; Wetness = S.Wetness;
	DayLight = S.DayLight; TempC = S.TemperatureC; SunElev = S.SunElevationDeg;
	Moon = FMath::Clamp((float)S.MoonDir.Z * 2.f, 0.f, 1.f) * (1.f - 0.85f * S.CloudCover);
	Time = InTime;
}

float DinoSense::Scent(const FVector2f& P, const FVector2f& S, float Q, uint32 SourceSeed, const FDinoAir& Air)
{
	if (Q <= 0.f) return 0.f;
	const FVector2f D = (P - S) * 0.01f;
	const float Dist = FMath::Max(D.Size(), 1.f);
	// Close by the scent spreads by itself; calm fog keeps it together near the ground.
	const float Calm = FMath::Clamp(1.f - Air.Wind / 1.8f, 0.f, 1.f);
	const float L = 9.f + 26.f * Calm * (0.35f + 0.65f * Air.Fog);
	float C = 0.7f * FMath::Exp(-Dist / L);
	const float X = FVector2f::DotProduct(D, Air.WindDir);
	if (X > 0.f && Air.Wind > 0.15f)
	{
		const float Y = D.X * -Air.WindDir.Y + D.Y * Air.WindDir.X;
		// The plume axis swings: air that arrives now left the source X/U seconds ago.
		const float Age = X / FMath::Max(Air.Wind, 0.3f);
		const float Phase = (float)FMath::Fmod(Air.Time - Age, 100000.0);
		const float Off = (float)(SourceSeed % 977) * 1.37f;
		const float Swing = 0.30f * FMath::PerlinNoise1D(Phase * 0.045f + Off) + 0.22f * FMath::PerlinNoise1D(Phase * 0.21f + Off * 1.7f) * (0.4f + Air.Gust);
		const float Sy = 3.f + X * (0.075f + 0.05f * Air.Gust + 0.12f * Calm);
		const float Dy = Y - X * Swing;
		const float Gauss = FMath::Exp(-0.5f * Dy * Dy / (Sy * Sy));
		const float Thin = FMath::Pow(35.f / FMath::Max(X, 35.f), 1.02f) / (1.f + Air.Wind * 0.06f) * FMath::Min(1.f, 0.35f + Air.Wind * 0.5f);
		C += Gauss * Thin;
	}
	// Rain and snow wash the air, more over a long way.
	const float Wash = Air.Rain * 1.f + Air.SnowFall * 0.35f;
	return Q * FMath::Min(C, 1.f) * FMath::Exp(-Wash * (0.35f + Dist / 260.f));
}

float DinoSense::Masking(const FVector2f& P, const FDinoAir& Air)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	float River = 0.f;
	for (int32 k = 0; k < 5; ++k)
	{
		const float X = P.X + (k == 1 ? 1500.f : k == 2 ? -1500.f : 0.f), Y = P.Y + (k == 3 ? 1500.f : k == 4 ? -1500.f : 0.f);
		River = FMath::Max(River, M.Flow(X, Y).Size() / 220.f * (k ? 0.6f : 1.f));
	}
	const float Leaves = 0.6f + 0.4f * M.Canopy(P.X, P.Y);
	return FMath::Clamp(0.75f * Air.Rain + 0.07f * Air.Wind * Leaves * (0.6f + 0.8f * Air.Gust) + 0.5f * FMath::Min(River, 1.f), 0.f, 1.6f);
}

float DinoSense::Hear(const FDinoSpeciesMind& Sp, const FVector& Ear, const FDinoNoise& N, const FDinoAir& Air)
{
	const float Dist = (float)FVector::Dist(Ear, N.Pos) * 0.01f;
	const bool bLow = N.Kind == EDinoNoise::Fall || N.Kind == EDinoNoise::Thunder || (N.Kind == EDinoNoise::Step && N.Species != EDinoSpecies::None);
	float R = N.RadiusM * (bLow ? Sp.LowHearing : Sp.Hearing);
	if (Dist > R * 1.5f) return 0.f;
	const FVector2f P((float)Ear.X, (float)Ear.Y);
	const float Mask = Masking(P, Air);
	// Loud things are masked less than quiet ones.
	R /= 1.f + Mask * (N.RadiusM > 400.f ? 0.45f : 1.5f);
	// Down the wind sound carries further, against it the ground swallows it.
	const FVector2f D = FVector2f((float)(Ear.X - N.Pos.X), (float)(Ear.Y - N.Pos.Y)).GetSafeNormal();
	R *= 1.f + 0.3f * FVector2f::DotProduct(D, Air.WindDir) * FMath::Min(1.f, Air.Wind / 5.f);
	// Snow on the ground and closed plants damp.
	R *= 1.f - 0.2f * Air.SnowCover;
	if (Dist > 40.f)
	{
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		float Up = 0.f, Can = 0.f;
		for (int32 i = 1; i < 6; ++i)
		{
			const FVector Q = FMath::Lerp(N.Pos, Ear, i / 6.0);
			Up = FMath::Max(Up, (M.Height(Q.X, Q.Y) - (float)Q.Z) * 0.01f - 1.f);
			Can += M.Canopy(Q.X, Q.Y) * 0.2f;
		}
		R *= (Up > 0.f ? 1.f / (1.f + Up * 0.10f) : 1.f) * (1.f - 0.25f * Can);
	}
	return Dist >= R ? 0.f : FMath::Clamp(1.f - Dist / R, 0.f, 1.f);
}

float DinoSense::See(const FDinoSpeciesMind& Sp, const FVector& Eye, float HeadYaw, const FDinoSeen& T, const FDinoAir& Air, bool bLine)
{
	const FVector To = T.Feet - Eye;
	const float Dist = FMath::Max(0.5f, (float)To.Size2D() * 0.01f);
	float R = Sp.SightM;
	if (Dist > R * 3.f) return 0.f;
	const float Off = FMath::Abs(FMath::FindDeltaAngleDegrees(HeadYaw, (float)FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X))));
	if (Off > Sp.FovDeg * 0.5f && Dist > 2.5f) return 0.f;
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	// Size of the visible silhouette against a walking man.
	const float H = T.HeightM * FMath::Lerp(0.35f, 1.f, FMath::Clamp(T.Exposure, 0.f, 1.f));
	R *= FMath::Pow(FMath::Max(H * T.WidthM, 0.02f) / 0.9f, 0.33f);
	// Movement is what betrays; at the edge of the field of view it is everything.
	const float Move = FMath::Clamp(T.SpeedMS / 1.3f, 0.f, 1.f);
	R *= FMath::Lerp(Sp.StillSight, 1.f, FMath::Pow(Move, 0.7f)) * (1.f + 0.22f * FMath::Clamp((T.SpeedMS - 1.3f) / 3.f, 0.f, 1.f));
	if (Off > Sp.FovDeg * 0.3f) R *= 0.35f + 0.35f * Move;
	// Light, air.
	const float Light = Air.Light();
	const float Lit = T.bLight && Light < 0.5f ? 1.6f : FMath::Lerp(Sp.NightSight, 1.f, FMath::Pow(Light, 0.6f));
	R *= Lit * (1.f - 0.25f * Air.Rain) * (1.f - 0.3f * Air.SnowFall);
	const float Fog = FMath::Max(0.f, Air.Fog - 0.12f);
	R = R / (1.f + R * Fog * 0.013f);
	// Contrast: dark figure on snow or water, or lost in the shade of the forest.
	const float Shade = M.Canopy(T.Feet.X, T.Feet.Y);
	R *= 1.f + 0.4f * Air.SnowCover * (1.f - 0.5f * Shade) - 0.3f * Shade * (1.f - Air.SnowCover);
	if (Dist >= R) return 0.f;
	float V = FMath::Clamp(1.35f * (1.f - Dist / R), 0.f, 1.f);
	if (bLine && V > 0.01f)
	{
		const FVector Mid = T.Feet + FVector(0, 0, T.HeightM * 62.f);
		V *= 1.f - M.SightBlock(Eye, Mid);
	}
	return V;
}
