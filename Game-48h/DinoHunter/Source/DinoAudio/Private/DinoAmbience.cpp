#include "DinoAmbience.h"
#include "Async/Async.h"
#include "DinoAudio.h"
#include "DinoEnv.h"
#include "DinoLaunchParams.h"
#include "DinoWorldMap.h"
#include "Engine/World.h"

namespace
{
	float Log10(float X) { return FMath::LogX(10.f, FMath::Max(X, 1e-9f)); }
	float Bell(float X, float Centre, float Width) { return FMath::Exp(-0.5f * FMath::Square((X - Centre) / Width)); }

	/** Where, when and how a bird lives. Hours are relative to the sun, so the dawn chorus moves with the season. */
	struct FBirdKind
	{
		const TCHAR* Sound;
		float Season[4];             // spring, summer, autumn, winter
		float Dawn, Day, Dusk, Night;
		float Forest, Aspen, Open, Water;    // where
		float Near, Far;             // metres
		float GapMin, GapMax;        // seconds between songs of a series
		int32 SongsMin, SongsMax;
		float Nerve;                 // how early it falls silent, 0 brave .. 1 shy
		float Rain;                  // activity left in full rain
		bool bFlying;
	};
	const FBirdKind Kinds[] = {
		{ TEXT("bird_thrush"),     { 1.0f, 0.8f, 0.0f, 0.0f }, 1.0f, 0.10f, 1.0f, 0.03f, 1.0f, 0.4f, 0.0f, 0.1f, 30, 130, 3.0f, 6.5f, 8, 25, 0.70f, 0.35f, false },
		{ TEXT("bird_warbler"),    { 1.0f, 0.7f, 0.1f, 0.0f }, 1.0f, 0.60f, 0.3f, 0.00f, 0.3f, 1.0f, 0.2f, 0.3f, 18, 80, 7.0f, 14.f, 5, 20, 0.60f, 0.15f, false },
		{ TEXT("bird_chickadee"),  { 0.9f, 0.6f, 0.9f, 0.8f }, 0.8f, 0.70f, 0.3f, 0.00f, 1.0f, 0.8f, 0.1f, 0.1f, 10, 55, 3.5f, 11.f, 3, 12, 0.35f, 0.30f, false },
		{ TEXT("bird_wren"),       { 0.9f, 0.6f, 0.1f, 0.0f }, 1.0f, 0.35f, 0.4f, 0.00f, 1.0f, 0.2f, 0.0f, 0.3f, 15, 70, 9.0f, 18.f, 3, 12, 0.55f, 0.30f, false },
		{ TEXT("bird_robin"),      { 1.0f, 0.8f, 0.1f, 0.0f }, 1.0f, 0.25f, 0.9f, 0.05f, 0.3f, 0.9f, 0.5f, 0.3f, 20, 100, 3.0f, 6.0f, 6, 24, 0.50f, 0.50f, false },
		{ TEXT("bird_sparrow"),    { 1.0f, 0.7f, 0.2f, 0.0f }, 0.9f, 0.45f, 0.6f, 0.05f, 0.5f, 0.6f, 0.6f, 0.4f, 20, 110, 9.0f, 18.f, 4, 14, 0.55f, 0.30f, false },
		{ TEXT("bird_junco"),      { 0.8f, 0.5f, 0.1f, 0.0f }, 0.7f, 0.45f, 0.1f, 0.00f, 1.0f, 0.4f, 0.1f, 0.0f, 15, 70, 7.0f, 15.f, 4, 14, 0.50f, 0.20f, false },
		{ TEXT("bird_crossbill"),  { 0.4f, 0.2f, 0.6f, 0.9f }, 0.6f, 0.60f, 0.2f, 0.00f, 1.0f, 0.1f, 0.0f, 0.0f, 20, 90, 2.0f, 5.0f, 3, 10, 0.40f, 0.10f, true },
		{ TEXT("bird_jay"),        { 0.4f, 0.4f, 1.0f, 0.5f }, 0.5f, 0.50f, 0.3f, 0.00f, 1.0f, 0.6f, 0.0f, 0.0f, 25, 110, 2.5f, 9.0f, 2, 7, 0.20f, 0.20f, false },
		{ TEXT("bird_cuckoo"),     { 0.8f, 0.3f, 0.0f, 0.0f }, 0.9f, 0.40f, 0.4f, 0.00f, 0.5f, 0.9f, 0.3f, 0.3f, 120, 380, 8.0f, 20.f, 3, 9, 0.60f, 0.25f, false },
		{ TEXT("bird_dove"),       { 0.6f, 0.8f, 0.2f, 0.0f }, 0.9f, 0.45f, 0.5f, 0.00f, 0.5f, 0.9f, 0.2f, 0.0f, 30, 120, 3.0f, 7.0f, 4, 14, 0.55f, 0.20f, false },
		{ TEXT("bird_loon"),       { 0.7f, 0.7f, 0.5f, 0.0f }, 0.7f, 0.08f, 0.9f, 0.60f, 0.0f, 0.0f, 0.0f, 1.0f, 150, 600, 12.f, 40.f, 2, 6, 0.80f, 0.40f, false },
		{ TEXT("bird_goose"),      { 0.5f, 0.0f, 0.8f, 0.0f }, 0.8f, 0.30f, 0.8f, 0.10f, 0.1f, 0.1f, 0.3f, 1.0f, 150, 450, 3.5f, 5.5f, 5, 12, 0.10f, 0.40f, true },
		{ TEXT("bird_raven"),      { 0.5f, 0.4f, 0.7f, 1.0f }, 0.5f, 0.60f, 0.4f, 0.00f, 0.7f, 0.4f, 0.5f, 0.3f, 60, 320, 3.0f, 12.f, 2, 7, 0.15f, 0.40f, true },
		{ TEXT("bird_owl"),        { 0.7f, 0.5f, 0.8f, 0.9f }, 0.1f, 0.00f, 0.4f, 1.00f, 1.0f, 0.4f, 0.0f, 0.0f, 60, 260, 9.0f, 26.f, 4, 14, 0.65f, 0.10f, false },
		{ TEXT("bird_woodpecker"), { 1.0f, 0.4f, 0.4f, 0.4f }, 0.8f, 0.60f, 0.1f, 0.00f, 1.0f, 0.8f, 0.0f, 0.0f, 40, 190, 6.0f, 20.f, 3, 9, 0.45f, 0.20f, false },
		{ TEXT("bird_eagle"),      { 0.5f, 0.6f, 0.4f, 0.2f }, 0.1f, 0.60f, 0.2f, 0.00f, 0.1f, 0.3f, 0.7f, 0.6f, 180, 420, 5.0f, 18.f, 2, 5, 0.05f, 0.05f, true },
		{ TEXT("frog_solo"),       { 0.9f, 0.4f, 0.0f, 0.0f }, 0.2f, 0.00f, 0.7f, 1.00f, 0.0f, 0.0f, 0.0f, 1.0f, 12, 60, 2.0f, 6.0f, 4, 16, 0.90f, 1.00f, false },
	};
}

FDinoAmbience::FDinoAmbience(UDinoAudioSubsystem& InA) : A(InA)
{
	Rng.Initialize(FDinoLaunchParams::Get().Seed * 31337 + 5);
	NextPtero = Rng.FRandRange(60.f, 260.f);
	if (FDinoWorldMap::Get().IsLoaded()) WaterJob = Async(EAsyncExecution::ThreadPool, []() { return ScanWater(); });
}

FDinoAmbience::~FDinoAmbience() { if (WaterJob.IsValid()) WaterJob.Wait(); }

void FDinoAmbience::Tick(float Dt)
{
	const FVector Ear = A.Ear;
	UpdateEmitters(Dt);
	if (Mask & 1) Wind(Dt);
	if (Mask & 2) Rain();
	if (Mask & 4) Water(Dt);
	if (Mask & 8) { LifeBeds(); Birds(Dt); Events(Dt); }
	if (!(Mask & 8) && Singers.Num()) Birds(Dt);
	if ((Mask & 16) && A.FireLevel > 0.f)
	{
		const float D = FMath::Max(1.2f, FVector::Dist(A.FirePos, Ear) / 100.f);
		A.Loop(800, TEXT("bed_fire"), A.FirePos, 58.f + 8.f * Log10(A.FireLevel) - 20.f * Log10(D) - 0.03f * D, FMath::Clamp(20000.f - 60.f * D, 3000.f, 20000.f), 0.05f);
	}
}

// ---------- what stands around the listener

void FDinoAmbience::UpdateEmitters(float Dt)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FDinoEnvState& E = UDinoEnvSubsystem::State(&A);
	for (int32 i = 0; i < 4; ++i)
	{
		// Four places fixed to the compass: when the hunter turns, the wood stays where it is.
		const float Yaw = FMath::DegreesToRadians(45.f + 90.f * i);
		Em[i].Pos = A.Ear + FVector(FMath::Cos(Yaw), FMath::Sin(Yaw), 0.f) * 2200.f + FVector(0, 0, 500.f);
	}
	for (int32 k = 0; k < 4; ++k)
	{
		if (Em[k].bInit && k != NextEmitter) continue;
		FEmitter& Q = Em[k];
		float Canopy = 0.f, Under = 0.4f, WaterCover = 0.f, Broad = 0.f;
		if (M.IsLoaded())
		{
			Under = 0.f;
			for (int32 j = 0; j < 9; ++j)
			{
				const double X = Q.Pos.X + (j % 3 - 1) * 900.0, Y = Q.Pos.Y + (j / 3 - 1) * 900.0;
				Canopy += M.Canopy(X, Y) / 9.f;
				Under += M.Undergrowth(X, Y) / 9.f;
				WaterCover += (M.WaterDepth(X, Y) > 5.f ? 1.f : 0.f) / 9.f;
			}
			TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
			M.QueryTrunks(FVector2D(Q.Pos.X, Q.Pos.Y), 1800.f, Near);
			int32 Con = 0, Leafy = 0;
			for (const FDinoTrunk* T : Near) { Con += T->Kind == 0; Leafy += T->Kind == 1; }
			Broad = Con + Leafy > 0 ? (float)Leafy / (Con + Leafy) : M.Habitat(EDinoPlace::AspenSlope, Q.Pos.X, Q.Pos.Y);
		}
		const float S = Q.bInit ? 0.35f : 1.f;
		Q.Conifer += (Canopy * (1.f - Broad) - Q.Conifer) * S;
		Q.Leaf += (Canopy * Broad - Q.Leaf) * S;
		Q.Grass += ((1.f - Canopy) * (1.f - WaterCover) * FMath::Lerp(0.5f, 1.f, Under) * (1.f - E.SnowCover) - Q.Grass) * S;
		Q.Open += (1.f - Canopy - Q.Open) * S;
		Q.Water += (WaterCover - Q.Water) * S;
		Q.bInit = true;
	}
	if (A.TickNo % 8 == 0) NextEmitter = (NextEmitter + 1) & 3;
}

// ---------- wind: the same gust fronts that bend the plants

void FDinoAmbience::Wind(float Dt)
{
	const UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(&A);
	if (!Env) return;
	const FDinoEnvState& E = Env->S;
	const double T = A.Now();
	static const FName ConLo(TEXT("bed_wind_conifer_lo")), ConHi(TEXT("bed_wind_conifer_hi")), AspLo(TEXT("bed_wind_aspen_lo")), AspHi(TEXT("bed_wind_aspen_hi")),
		Bare(TEXT("bed_wind_bare")), Grass(TEXT("bed_wind_grass")), Open(TEXT("bed_wind_open"));
	const float SnowDamp = 4.f * E.SnowCover;
	float Mean = 0.f;
	for (int32 i = 0; i < 4; ++i)
	{
		const FEmitter& Q = Em[i];
		const float V = FMath::Max(0.15f, (float)Env->WindAt(Q.Pos, T).Size() * (0.85f + 0.4f * E.Gust));
		Mean += V * 0.25f;
		const float Lv = Log10(V), Hi = FMath::SmoothStep(3.f, 7.f, V), Lo = 1.f - Hi;
		const float Pitch = FMath::Clamp(0.93f + 0.014f * V, 0.9f, 1.12f);
		const float Con = 20.f + 41.f * Lv + 10.f * Log10(Q.Conifer + 0.02f) - 5.f - SnowDamp;
		A.Loop(100 + i, ConLo, Q.Pos, Con + 10.f * Log10(Lo + 1e-3f), 20000.f, 0.f, false, Pitch);
		A.Loop(110 + i, ConHi, Q.Pos, Con + 10.f * Log10(Hi + 1e-3f), 20000.f, 0.f, false, Pitch);
		// Aspen leaves chatter in a breath of air; dry autumn leaves more than fresh ones.
		const float Leaves = Q.Leaf * E.LeafAmount;
		const float Asp = 27.f + 33.f * Lv + 10.f * Log10(Leaves + 0.01f) - 5.f + 3.f * FMath::Clamp(E.LeafAge - 1.f, 0.f, 1.f) - 5.f * E.Wetness;
		A.Loop(120 + i, AspLo, Q.Pos, Asp + 10.f * Log10(Lo + 1e-3f), 20000.f, 0.f, false, Pitch);
		A.Loop(130 + i, AspHi, Q.Pos, Asp + 10.f * Log10(Hi + 1e-3f), 20000.f, 0.f, false, Pitch);
		A.Loop(140 + i, Bare, Q.Pos, 14.f + 42.f * Lv + 10.f * Log10(Q.Leaf * (1.f - E.LeafAmount) + 0.25f * Q.Open * E.SnowCover + 0.003f) - 5.f, 20000.f, 0.f, false, Pitch);
		A.Loop(150 + i, Grass, Q.Pos - FVector(0, 0, 500.f), 19.f + 34.f * Lv + 10.f * Log10(Q.Grass + 0.02f) - 5.f + 4.f * E.GrassDry - 5.f * E.Wetness, 20000.f, 0.f, false, Pitch);
	}
	A.Loop(160, Open, A.Ear, 12.f + 44.f * Log10(FMath::Max(0.2f, Mean)) + 20.f * Log10(FMath::Max(0.06f, 1.f - A.Closed)), 20000.f, 0.f, true);
	A.Loop(161, TEXT("bed_air_forest"), A.Ear, 25.f - 8.f * E.SnowCover, 20000.f, 0.f, true);
	A.Loop(162, TEXT("bed_air_winter"), A.Ear, E.SnowCover > 0.3f ? 22.f : 0.f, 20000.f, 0.f, true);
}

// ---------- rain and snow

void FDinoAmbience::Rain()
{
	const FDinoEnvState& E = UDinoEnvSubsystem::State(&A);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	static const FName Leaves(TEXT("bed_rain_leaves")), Ground(TEXT("bed_rain_ground")), Lake(TEXT("bed_rain_water")), Far(TEXT("bed_rain_far")), Tent(TEXT("bed_rain_tent"));
	const double T = A.Now();
	if (E.Rain > 0.01f)
	{
		const float Base = 41.f + 21.f * FMath::Sqrt(E.Rain);
		for (int32 i = 0; i < 4; ++i)
		{
			// Curtains of rain drift by.
			const float Drift = 2.5f * FMath::PerlinNoise1D((float)T * 0.13f + i * 17.3f);
			const FEmitter& Q = Em[i];
			const float Leafy = Q.Conifer * 0.7f + Q.Leaf * E.LeafAmount + 0.35f * Q.Grass;
			A.Loop(200 + i, Leaves, Q.Pos, Base + Drift - 5.f + 10.f * Log10(Leafy + 0.01f), 20000.f);
			A.Loop(210 + i, Ground, Q.Pos - FVector(0, 0, 600.f), Base + Drift - 8.f + 10.f * Log10(FMath::Max(0.02f, 1.f - Q.Water) * FMath::Lerp(1.f, 0.45f, Q.Conifer + Q.Leaf)), 20000.f);
			A.Loop(220 + i, Lake, Q.Pos - FVector(0, 0, 600.f), Base + Drift - 5.f + 10.f * Log10(Q.Water + 0.003f), 20000.f);
		}
		A.Loop(230, Far, A.Ear + FVector(4000, 2500, 800), Base - 6.f, 20000.f);
		A.Loop(231, Far, A.Ear + FVector(-4000, -2500, 800), Base - 6.f, 20000.f);
	}
	if (A.bTent)
	{
		const float D = FMath::Max(1.f, FVector::Dist(A.TentPos, A.Ear) / 100.f);
		A.Loop(240, Tent, A.TentPos, E.Rain > 0.01f ? 50.f + 18.f * FMath::Sqrt(E.Rain) - 18.f * Log10(D) : 0.f, FMath::Clamp(16000.f - 200.f * D, 3000.f, 20000.f));
	}
	// The wood drips long after the rain.
	const float Drip = FMath::Clamp(E.Wetness * 1.4f - 0.55f, 0.f, 1.f) * (1.f - E.Rain) * (1.f - E.SnowCover);
	if (Drip > 0.02f && A.Closed > 0.1f) A.Loop(241, TEXT("bed_drip"), A.Ear + FVector(900, -600, 0), 40.f + 10.f * Log10(Drip * A.Closed), 20000.f);
	if (E.SnowFall > 0.02f) A.Loop(242, TEXT("bed_snow"), A.Ear, 20.f + 8.f * E.SnowFall, 20000.f, 0.f, true);
}

// ---------- water

TArray<FDinoAmbience::FWaterBin> FDinoAmbience::ScanWater()
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	TArray<FWaterBin> Out;
	if (!M.WaterRaw.Num() || !M.FlowRaw.Num() || M.MaskRes < 16) return Out;
	constexpr int32 B = 8;
	const int32 NB = M.MaskRes / B;
	TArray<float> Flow, Fill;
	Flow.SetNumZeroed(NB * NB);
	Fill.SetNumZeroed(NB * NB);
	TArray<FVector3f> Where;
	Where.SetNumZeroed(NB * NB);
	TArray<uint8> Edge;
	Edge.SetNumZeroed(NB * NB);
	const float Cell = (float)(M.MaskStep * 0.01);           // m
	for (int32 by = 0; by < NB; ++by)
	{
		for (int32 bx = 0; bx < NB; ++bx)
		{
			float F = 0.f;
			int32 N = 0, Still = 0;
			FVector3f P(0, 0, 0), PS(0, 0, 0);
			for (int32 y = 0; y < B; ++y)
			{
				for (int32 x = 0; x < B; ++x)
				{
					const int64 I = (int64)(by * B + y) * M.MaskRes + bx * B + x;
					if (!M.WaterRaw[I]) continue;
					const double WX = -M.Half + (bx * B + x) * M.MaskStep, WY = -M.Half + (by * B + y) * M.MaskStep;
					const float Z = M.WaterRaw[I] * M.HeightScale + M.HeightOffset;
					if (Z - M.Height(WX, WY) < 3.f) continue;
					const float V = FMath::Sqrt(FMath::Square((float)M.FlowRaw[I * 2]) + FMath::Square((float)M.FlowRaw[I * 2 + 1])) * (3.f / 127.f);   // m/s
					++N;
					if (V > 0.12f)
					{
						// Fast shallow water is loud, deep slow water nearly mute.
						const float Shallow = FMath::Clamp(1.4f - (Z - M.Height(WX, WY)) / 140.f, 0.25f, 1.4f);
						F += FMath::Pow(V, 3.f) * Shallow;
						P += FVector3f(WX, WY, Z);
					}
					else { ++Still; PS += FVector3f(WX, WY, Z); }
				}
			}
			const int32 J = by * NB + bx;
			Flow[J] = F * Cell * Cell;
			Fill[J] = (float)N / (B * B);
			Edge[J] = Still > 4 && N < B * B - 3;
			if (N) Where[J] = Still > N / 2 ? PS / FMath::Max(1, Still) : P / FMath::Max(1, N - Still);
		}
	}
	for (int32 by = 1; by < NB - 1; ++by)
	{
		for (int32 bx = 1; bx < NB - 1; ++bx)
		{
			const int32 J = by * NB + bx;
			if (Flow[J] <= 0.f && !Edge[J]) continue;
			FWaterBin W;
			W.Pos = Where[J];
			float Full = 0.f;
			for (int32 y = -1; y <= 1; ++y) for (int32 x = -1; x <= 1; ++x) Full = FMath::Max(Full, Fill[J + y * NB + x]);
			(Full > 0.62f ? W.River : W.Stream) = Flow[J];
			W.Shore = Edge[J] ? 1.f : 0.f;
			Out.Add(W);
		}
	}
	return Out;
}

void FDinoAmbience::Spot(FWaterSpot& S, const FVector& P, float Db, float Dt)
{
	const float K = S.bInit && S.Db > 0.f ? FMath::Clamp(Dt * 1.6f, 0.f, 1.f) : 1.f;
	S.Pos = FMath::Lerp(S.Pos, P, K);
	S.Db = S.bInit ? FMath::Lerp(S.Db, Db, FMath::Clamp(Dt * 2.f, 0.f, 1.f)) : Db;
	S.bInit = true;
}

void FDinoAmbience::Water(float Dt)
{
	if (!bBins)
	{
		if (!WaterJob.IsValid()) return;
		// Recordings must not depend on the speed of the disk: there the scan is awaited.
		if (!WaterJob.IsReady() && !FApp::UseFixedTimeStep()) return;
		Bins = WaterJob.Get();
		bBins = true;
		int32 R = 0, S = 0, L = 0;
		for (const FWaterBin& B : Bins) { R += B.River > 0.f; S += B.Stream > 0.f; L += B.Shore > 0.f; }
		UE_LOG(LogDino, Display, TEXT("Audio: water %d river, %d stream, %d shore squares"), R, S, L);
	}
	const FDinoEnvState& E = UDinoEnvSubsystem::State(&A);
	if (A.Now() >= NextWater)
	{
		NextWater = A.Now() + 0.3;
		const FVector3f Ear(A.Ear);
		const FVector3f Right(A.EarRight.X, A.EarRight.Y, 0.f);
		// Sum of the sound energy of all water squares; the near ones decide the direction.
		double EL = 0, ER = 0, EF = 0, ES = 0;
		FVector PL(0), PR(0), PF(0), PS(0);
		float BestShore = 1e9f;
		// The two halves of the river are split along the bank, not by the head, so turning does not move them.
		FVector2f Axis(0.f, 1.f);
		float Near = 1e9f;
		for (const FWaterBin& B : Bins) if (B.River > 0.f) { const FVector2f D(B.Pos.X - Ear.X, B.Pos.Y - Ear.Y); if (D.SizeSquared() < Near) { Near = D.SizeSquared(); Axis = FVector2f(-D.Y, D.X).GetSafeNormal(); } }
		for (const FWaterBin& B : Bins)
		{
			const FVector3f D = B.Pos - Ear;
			const float R2 = FMath::Max(9.f, D.SizeSquared() * 1e-4f);
			if (R2 > 1500.f * 1500.f) continue;
			if (B.River > 0.f)
			{
				const float R = FMath::Sqrt(R2);
				const double I = B.River / R2;
				const double W = I / R;
				EF += I * FMath::Exp(-R * 0.0012f);
				PF += FVector(B.Pos) * W;
				if (R < 160.f)
				{
					const bool bL = D.X * Axis.X + D.Y * Axis.Y < 0.f;
					const double In = I * FMath::Exp(-R / 45.f);
					(bL ? EL : ER) += In;
					(bL ? PL : PR) += FVector(B.Pos) * In;
				}
			}
			if (B.Stream > 0.f && R2 < 220.f * 220.f)
			{
				const double I = B.Stream / R2 * FMath::Exp(-FMath::Sqrt(R2) / 60.f);
				ES += I;
				PS += FVector(B.Pos) * I * I;
			}
			if (B.Shore > 0.f && R2 < BestShore) { BestShore = R2; WantShore = FVector(B.Pos); }
		}
		double SumFar = 0;
		double SumS = 0;
		for (const FWaterBin& B : Bins)
		{
			const float R2 = FMath::Max(9.f, (B.Pos - Ear).SizeSquared() * 1e-4f);
			if (B.River > 0.f && R2 <= 1500.f * 1500.f) SumFar += B.River / (R2 * FMath::Sqrt(R2));
			if (B.Stream > 0.f && R2 < 220.f * 220.f) SumS += FMath::Square(B.Stream / R2 * FMath::Exp(-FMath::Sqrt(R2) / 60.f));
		}
		const float Src = 63.f;                            // one square metre of riffle at 1 m/s, at 1 m
		if (EL > 0) WantL = PL / EL;
		if (ER > 0) WantR = PR / ER;
		if (SumFar > 0) WantFar = PF / SumFar;
		if (SumS > 0) WantStream = PS / SumS;
		DbL = Src + 10.f * Log10((float)EL);
		DbR = Src + 10.f * Log10((float)ER);
		DbFar = Src - 1.f + 10.f * Log10((float)EF) - 6.f * A.Closed;
		DbStream = Src + 7.f + 10.f * Log10((float)ES);
		const float DS = FMath::Sqrt(FMath::Max(BestShore, 4.f));
		DbShore = 45.f + 9.f * Log10(FMath::Max(0.3f, E.WindSpeed)) - 17.f * Log10(DS / 2.f) - 0.06f * DS;
	}
	Spot(RiverL, WantL, DbL, Dt);
	Spot(RiverR, WantR, DbR, Dt);
	Spot(RiverFar, WantFar, DbFar, Dt);
	Spot(Stream, WantStream, DbStream, Dt);
	Spot(Shore, WantShore, DbShore, Dt);
	const float Frozen = 1.f - 0.75f * E.Ice;
	const auto CutOf = [this](const FVector& P, float K) { return FMath::Clamp(20000.f - K * (float)FVector::Dist(P, A.Ear) / 100.f, 1500.f, 20000.f); };
	A.Loop(300, TEXT("bed_river_near"), RiverL.Pos, RiverL.Db, CutOf(RiverL.Pos, 130.f), 0.04f);
	A.Loop(301, TEXT("bed_river_near"), RiverR.Pos, RiverR.Db, CutOf(RiverR.Pos, 130.f), 0.04f, false, 0.97f);
	A.Loop(302, TEXT("bed_river_far"), RiverFar.Pos, RiverFar.Db, CutOf(RiverFar.Pos, 22.f), 0.05f);
	A.Loop(303, TEXT("bed_stream"), Stream.Pos, Stream.Db + 10.f * Log10(Frozen), CutOf(Stream.Pos, 120.f), 0.05f);
	const float Storm = FMath::SmoothStep(6.f, 11.f, E.WindSpeed);
	const float Lap = Shore.Db + 20.f * Log10(FMath::Max(0.02f, 1.f - 1.3f * E.Ice));
	A.Loop(304, TEXT("bed_lake_lap"), Shore.Pos, Lap + 10.f * Log10(1.001f - Storm), CutOf(Shore.Pos, 110.f), 0.04f);
	A.Loop(305, TEXT("bed_waves"), Shore.Pos, Lap + 14.f + 10.f * Log10(Storm + 1e-3f), CutOf(Shore.Pos, 60.f), 0.04f);
}

// ---------- insects and frogs

void FDinoAmbience::LifeBeds()
{
	const FDinoEnvState& E = UDinoEnvSubsystem::State(&A);
	const float L = A.LifeLevel();
	const float Dry = 1.f - FMath::Clamp(E.Rain * 2.5f, 0.f, 1.f);
	const float Summer = Bell(E.SeasonPos, 1.15f, 0.42f), Spring = FMath::Max(Bell(E.SeasonPos, 0.f, 0.45f), Bell(E.SeasonPos, 4.f, 0.3f));
	const float Night = 1.f - FMath::SmoothStep(0.1f, 0.75f, E.DayLight), Day = FMath::SmoothStep(0.7f, 1.f, E.DayLight);
	const float Warm = FMath::SmoothStep(9.f, 17.f, E.TemperatureC), Hot = FMath::SmoothStep(16.f, 23.f, E.TemperatureC);
	const float Field = FMath::Max(0.12f, 1.f - A.Closed);
	// Each side has its own meadow; insects stop within a second or two.
	for (int32 i = 0; i < 2; ++i)
	{
		const FEmitter& Q = Em[i * 2 + 1];
		const FVector P = Q.Pos - FVector(0, 0, 550.f);
		A.Loop(400 + i, TEXT("bed_crickets"), P, 43.f + 10.f * Log10(Summer * Night * Warm * Dry * Field * L * L * (0.2f + Q.Grass) + 1e-5f), 14000.f, 0.f, false, FMath::Clamp(0.80f + 0.011f * E.TemperatureC, 0.8f, 1.12f));
		A.Loop(410 + i, TEXT("bed_meadow_day"), P, 39.f + 10.f * Log10(Summer * Day * Hot * Dry * Field * L * (0.1f + Q.Grass) * (1.f - E.CloudCover * 0.7f) + 1e-5f), 16000.f, 0.f, false, FMath::Clamp(0.8f + 0.01f * E.TemperatureC, 0.8f, 1.1f));
	}
	if (Shore.bInit)
	{
		const float D = FMath::Max(8.f, (float)FVector::Dist(Shore.Pos, A.Ear) / 100.f);
		A.Loop(420, TEXT("bed_frogs"), Shore.Pos, 71.f - 20.f * Log10(D) - 0.012f * D + 10.f * Log10(Spring * Night * FMath::SmoothStep(3.f, 9.f, E.TemperatureC) * L * L + 1e-6f), FMath::Clamp(16000.f - 30.f * D, 2500.f, 16000.f), 0.12f);
	}
}

// ---------- birds: single animals with a place, a song and nerves

bool FDinoAmbience::FindPerch(int32 KindIndex, FVector& Out)
{
	const FBirdKind& K = Kinds[KindIndex];
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	for (int32 Try = 0; Try < 6; ++Try)
	{
		const float Yaw = Rng.FRandRange(-UE_PI, UE_PI), R = FMath::Lerp(K.Near, K.Far, FMath::Sqrt(Rng.FRand())) * 100.f;
		FVector P = A.Ear + FVector(FMath::Cos(Yaw) * R, FMath::Sin(Yaw) * R, 0.f);
		if (!M.IsLoaded()) { P.Z = A.Ear.Z + (K.bFlying ? 4500.f : 800.f); Out = P; return true; }
		const float Canopy = M.Canopy(P.X, P.Y), Aspen = M.Habitat(EDinoPlace::AspenSlope, P.X, P.Y);
		const bool bLake = M.WaterDepth(P.X, P.Y) > 5.f && M.Flow(P.X, P.Y).SizeSquared() < 200.f;
		const float Fit = FMath::Max3(Canopy * (1.f - Aspen) * K.Forest, Canopy * Aspen * K.Aspen, FMath::Max((1.f - Canopy) * (bLake ? 0.f : 1.f) * K.Open, bLake ? K.Water : 0.f));
		if (Rng.FRand() > Fit * 1.4f) continue;
		P.Z = FMath::Max(M.Height(P.X, P.Y), M.Water(P.X, P.Y));
		if (K.bFlying) P.Z += Rng.FRandRange(3000.f, 9000.f);
		else if (!bLake)
		{
			// Sit on a real tree if there is one.
			TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
			M.QueryTrunks(FVector2D(P.X, P.Y), 1500.f, Near);
			if (Near.Num())
			{
				const FDinoTrunk* T = Near[Rng.RandRange(0, Near.Num() - 1)];
				P = FVector(T->Base) + FVector(0, 0, T->HeightCm * Rng.FRandRange(0.35f, 0.9f));
			}
			else P.Z += Rng.FRandRange(60.f, 500.f);
		}
		else P.Z += 20.f;
		Out = P;
		return true;
	}
	return false;
}

void FDinoAmbience::ForceSinger(const TCHAR* Name, const FVector& Pos, float Seconds)
{
	for (int32 k = 0; k < UE_ARRAY_COUNT(Kinds); ++k)
	{
		if (FCString::Stricmp(Kinds[k].Sound, Name)) continue;
		FSinger S;
		S.Kind = k;
		S.Pos = Pos;
		S.Next = A.Now() + 0.2;
		S.Leave = A.Now() + Seconds;
		S.Left = 1000;
		S.bForced = true;
		for (int32& Song : S.Songs) Song = Rng.RandRange(0, 20);
		Singers.Add(S);
	}
}

void FDinoAmbience::Birds(float Dt)
{
	const FDinoEnvState& E = UDinoEnvSubsystem::State(&A);
	const double T = A.Now();
	const float Life = A.LifeLevel();
	// Dawn and dusk by the height of the sun, morning or evening by the hour.
	const bool bMorning = E.Hour < 12.f;
	const float Low = Bell(E.SunElevationDeg, 2.f, 7.f);
	const float Dawn = bMorning ? Low : 0.f, Dusk = bMorning ? 0.f : Low;
	const float Night = 1.f - FMath::SmoothStep(-9.f, -3.f, E.SunElevationDeg), Day = FMath::SmoothStep(4.f, 14.f, E.SunElevationDeg);
	const float Calm = 1.f - 0.75f * FMath::SmoothStep(5.f, 11.f, E.WindSpeed);

	if ((Mask & 8) && T >= NextSinger)
	{
		const float SeasonWeight = FMath::Lerp(1.f, 0.45f, FMath::SmoothStep(1.2f, 2.4f, FMath::Fmod(E.SeasonPos, 4.f)));
		const int32 Want = FMath::RoundToInt((3.f + 7.f * Dawn + 3.f * Dusk + 2.f * Day) * SeasonWeight * FMath::Lerp(0.35f, 1.f, Calm) * (1.f - 0.5f * E.Rain));
		NextSinger = T + Rng.FRandRange(0.6f, 3.5f) * (Singers.Num() < Want / 2 ? 0.4f : 1.f);
		if (Singers.Num() < Want && Life > 0.25f)
		{
			float Weight[UE_ARRAY_COUNT(Kinds)], Sum = 0.f;
			const int32 S0 = FMath::FloorToInt(E.SeasonPos) & 3;
			const float Sf = FMath::Frac(E.SeasonPos);
			for (int32 k = 0; k < UE_ARRAY_COUNT(Kinds); ++k)
			{
				const FBirdKind& K = Kinds[k];
				float W = FMath::Lerp(K.Season[S0], K.Season[(S0 + 1) & 3], Sf) * (K.Dawn * Dawn + K.Day * Day + K.Dusk * Dusk + K.Night * Night) * FMath::Lerp(1.f, K.Rain, FMath::Min(1.f, E.Rain * 1.5f));
				int32 Same = 0;
				for (const FSinger& S : Singers) Same += S.Kind == k;
				W *= FMath::Pow(0.45f, Same);
				Weight[k] = W;
				Sum += W;
			}
			float R = Rng.FRand() * Sum;
			int32 Pick = INDEX_NONE;
			for (int32 k = 0; k < UE_ARRAY_COUNT(Kinds) && Sum > 0.02f; ++k) { R -= Weight[k]; if (R <= 0.f) { Pick = k; break; } }
			FVector P;
			if (Pick != INDEX_NONE && Rng.FRand() < FMath::Min(1.f, Sum) && FindPerch(Pick, P))
			{
				const FBirdKind& K = Kinds[Pick];
				FSinger S;
				S.Kind = Pick;
				S.Pos = P;
				if (K.bFlying)
				{
					const FVector To = (A.Ear + FVector(Rng.FRandRange(-9000.f, 9000.f), Rng.FRandRange(-9000.f, 9000.f), 0) - P).GetSafeNormal2D();
					S.Vel = To * Rng.FRandRange(900.f, 1500.f);
				}
				S.Next = T + Rng.FRandRange(0.f, K.GapMin);
				S.Leave = T + Rng.FRandRange(40.f, 260.f);
				S.Left = Rng.RandRange(K.SongsMin, K.SongsMax);
				S.Nerve = FMath::Clamp(K.Nerve + Rng.FRandRange(-0.15f, 0.15f), 0.02f, 0.97f);
				S.Pitch = Rng.FRandRange(0.95f, 1.06f);
				S.Volume = Rng.FRandRange(0.6f, 1.1f);
				for (int32& Song : S.Songs) Song = Rng.RandRange(0, 20);
				Singers.Add(S);
			}
		}
	}
	for (int32 i = 0; i < Singers.Num(); ++i)
	{
		FSinger& S = Singers[i];
		const FBirdKind& K = Kinds[S.Kind];
		S.Pos += S.Vel * Dt;
		const float D = FVector::Dist(S.Pos, A.Ear) / 100.f;
		if (T > S.Leave || S.Left <= 0 || D > K.Far * 2.2f + 60.f) { Singers.RemoveAt(i--); continue; }
		// The hunter came under the tree.
		if (!S.bForced && !K.bFlying && D < 9.f && S.Nerve > 0.3f)
		{
			if (Rng.FRand() < 0.5f) A.PlayAt(TEXT("bird_flush"), S.Pos);
			Singers.RemoveAt(i--);
			continue;
		}
		if (T < S.Next) continue;
		if (!S.bForced && Life < S.Nerve) { S.Next = T + Rng.FRandRange(2.f, 9.f); continue; }
		FDinoSound* Snd = A.Find(K.Sound);
		if (!Snd || !Snd->Lu.Num()) { Singers.RemoveAt(i--); continue; }
		// A bird has a few songs of its own and does not repeat the last one.
		int32 Pick = Rng.RandRange(0, 2);
		if (Pick == S.LastSong) Pick = (Pick + 1) % 3;
		S.LastSong = Pick;
		const int32 Variant = S.Songs[Pick] % Snd->Lu.Num();
		const float Soft = S.Volume * FMath::Lerp(0.5f, 1.f, FMath::Clamp((Life - S.Nerve) * 4.f, 0.f, 1.f));
		A.Schedule(Snd, S.Pos, S.bForced ? 1.f : Soft, S.Pitch, nullptr, 0.0, Variant);
		S.Next = T + Snd->Seconds[Variant] + Rng.FRandRange(K.GapMin, K.GapMax) * (0.65f + 0.7f * (1.f - Dawn));
		--S.Left;
		// Neighbours of the same kind answer instead of singing over each other.
		for (FSinger& O : Singers) if (&O != &S && O.Kind == S.Kind && O.Next < S.Next) O.Next = FMath::Max(O.Next, T + Snd->Seconds[Variant] + Rng.FRandRange(0.4f, 1.6f));
	}
}

void FDinoAmbience::OnStartle(float Strength)
{
	if (Strength < 0.8f) return;
	int32 Flush = 0;
	const FVector Ear = A.Ear;
	for (const FSinger& S : Singers)
	{
		if (S.bForced || Kinds[S.Kind].bFlying || FVector::Dist(S.Pos, Ear) > 7000.0 || Flush >= 3) continue;
		if (FDinoSound* Snd = A.Find(TEXT("bird_flush"))) A.Schedule(Snd, S.Pos, 1.f, 1.f, nullptr, 0.25 + Rng.FRandRange(0.f, 0.9f));
		++Flush;
	}
	Singers.RemoveAll([](const FSinger& S) { return !S.bForced && !Kinds[S.Kind].bFlying; });
	// Ravens and jays complain first, minutes before the small birds sing again.
	NextSinger = A.Now() + Rng.FRandRange(25.f, 45.f);
}

// ---------- single events

void FDinoAmbience::Events(float Dt)
{
	const FDinoEnvState& E = UDinoEnvSubsystem::State(&A);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const double T = A.Now();
	const auto Around = [&](float R0, float R1, float Z) { const float Y = Rng.FRandRange(-UE_PI, UE_PI), R = Rng.FRandRange(R0, R1) * 100.f; return A.Ear + FVector(FMath::Cos(Y) * R, FMath::Sin(Y) * R, Z); };
	if (T >= NextCreak)
	{
		NextCreak = T + Rng.FRandRange(9.f, 40.f) / FMath::Clamp(E.WindSpeed / 4.f, 0.3f, 3.f);
		const FVector P = Around(12.f, 70.f, 300.f);
		const float Wood = M.IsLoaded() ? M.Canopy(P.X, P.Y) : 0.f;
		if (Wood > 0.35f && E.WindSpeed * (0.6f + E.Gust) > 1.6f) A.PlayAt(TEXT("tree_creak"), P, FMath::Clamp(E.WindSpeed / 6.f, 0.4f, 1.5f), Rng.FRandRange(0.75f, 1.2f));
		// Frost splits the wood.
		if (E.TemperatureC < -7.f && Wood > 0.35f && Rng.FRand() < 0.3f) A.PlayAt(TEXT("branch_break"), Around(60.f, 260.f, 300.f), 0.7f, 0.8f);
	}
	if (T >= NextEvent)
	{
		NextEvent = T + Rng.FRandRange(14.f, 55.f);
		if (E.SnowCover > 0.5f && A.Closed > 0.3f) A.PlayAt(TEXT("snow_slump"), Around(8.f, 60.f, 200.f), 1.f, Rng.FRandRange(0.85f, 1.15f));
		else if (A.Closed > 0.4f && Rng.FRand() < 0.5f) A.PlayAt(TEXT("cone_fall"), Around(6.f, 35.f, -100.f));
		else if (Shore.bInit && E.Ice < 0.2f && A.LifeLevel() > 0.4f && FVector::Dist(Shore.Pos, A.Ear) < 15000.0 && E.WindSpeed < 5.f)
		{
			const FVector P = Shore.Pos + FVector(Rng.FRandRange(-6000.f, 6000.f), Rng.FRandRange(-6000.f, 6000.f), 0);
			if (!M.IsLoaded() || M.WaterDepth(P.X, P.Y) > 40.f) A.PlayAt(TEXT("fish_jump"), P);
		}
	}
	if (T >= NextFly)
	{
		NextFly = T + Rng.FRandRange(6.f, 30.f);
		const float Warm = FMath::SmoothStep(11.f, 18.f, E.TemperatureC) * E.DayLight * (1.f - FMath::Min(1.f, 3.f * E.Rain)) * (1.f - FMath::SmoothStep(3.f, 6.f, E.WindSpeed));
		if (Rng.FRand() < Warm) A.PlayAt(TEXT("fly_pass"), Around(0.6f, 2.5f, Rng.FRandRange(-60.f, 30.f)), 0.8f, Rng.FRandRange(0.85f, 1.25f));
	}
	if (E.Ice > 0.35f && T >= NextIce)
	{
		NextIce = T + Rng.FRandRange(18.f, 80.f);
		FVector P = Around(80.f, 500.f, 0.f);
		if (Shore.bInit) P = Shore.Pos + (Shore.Pos - A.Ear).GetSafeNormal2D() * Rng.FRandRange(2000.f, 30000.f);
		if (!M.IsLoaded() || M.WaterDepth(P.X, P.Y) > 30.f) A.PlayAt(Rng.FRand() < 0.6f ? TEXT("ice_crack") : TEXT("ice_boom"), P, 1.f, Rng.FRandRange(0.8f, 1.15f));
	}
	if (T >= NextPtero)
	{
		NextPtero = T + Rng.FRandRange(150.f, 480.f);
		if (E.DayLight > 0.6f && E.Rain < 0.2f && A.LifeLevel() > 0.5f) A.PlayAt(TEXT("call_pterosaur_contact"), Around(350.f, 800.f, 22000.f));
	}
}
