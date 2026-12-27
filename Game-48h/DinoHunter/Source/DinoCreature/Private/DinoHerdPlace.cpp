// Start of the game: who lives where. Afterwards nobody is placed again.
#include "DinoMind.h"

void FDinoSim::RunAhead(float Seconds)
{
	const FDinoHunterInfo Keep = Man;
	const bool bSync = bSyncPaths;
	Man.bPresent = false;
	bSyncPaths = true;
	const int32 N = FMath::RoundToInt32(Seconds / DT);
	for (int32 i = 0; i < N; ++i) Step(DT * HoursPerSec);
	bSyncPaths = bSync;
	Man = Keep;
	Events.Reset();
	Voices.Reset();
	ManHurts.Reset();
	Bites.Reset();
}

void FDinoSim::Populate(int32 Seed, EDinoSpecies Except, float RunAheadSec)
{
	Reset(Seed);
	// Predators first, the others then keep away from them as they would have done.
	static const EDinoSpecies Order[] = { EDinoSpecies::TRex, EDinoSpecies::Deinonychus, EDinoSpecies::Triceratops, EDinoSpecies::Parasaurolophus,
		EDinoSpecies::Gallimimus, EDinoSpecies::Pachycephalosaurus, EDinoSpecies::Ankylosaurus };
	for (EDinoSpecies S : Order)
	{
		if (S == Except || !HasBody(S)) continue;
		const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get(S);
		for (int32 g = 0; g < (int32)Sp.Groups; ++g)
		{
			FVector2f P;
			if (!FindHome(S, Rng, P, FVector2f::ZeroVector, -1.f, 0.f, 360.f, EDinoPlace::None)) continue;
			// Nobody stands in front of the tent when the game begins.
			if (Man.bPresent && FVector2f::Distance(P, FVector2f((float)Man.Feet.X, (float)Man.Feet.Y)) < 14000.f)
			{
				const FVector2f M((float)Man.Feet.X, (float)Man.Feet.Y);
				if (!FindHome(S, Rng, P, M, Rng.FRandRange(180.f, 420.f), 0.f, 360.f, EDinoPlace::None)) continue;
			}
			AddHerd(S, -1, P, (int32)(Rng.GetUnsignedInt() & 0x7FFFFFFF));
		}
	}
	if (Man.bPresent) { KeepOut = FVector2f((float)Man.Feet.X, (float)Man.Feet.Y); KeepOutM = 160.f; }
	RunAhead(RunAheadSec);
	KeepOutM = 0.f;
	bNewcomers = true;
	LastNewcomer = HourAbs;
}

void FDinoSim::Newcomers()
{
	// The reserve is not closed: where a group has become too small, another one comes over the passes, far from the hunter.
	if (!bNewcomers || HourAbs - LastNewcomer < 9.0) return;
	const FVector2f M((float)Man.Feet.X, (float)Man.Feet.Y);
	for (int32 S = 0; S < Dino::NumSpecies; ++S)
	{
		if (!HasBody((EDinoSpecies)S)) continue;
		const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get((EDinoSpecies)S);
		int32 Alive = 0;
		for (const FDinoAgent& A : Agents) Alive += !A.bDead && A.Species == Sp.Species;
		if (Alive >= FMath::Max(1.f, 0.55f * Sp.Groups * Sp.GroupMin)) continue;
		const float H = FDinoNav::Get().Res() * FDinoNav::CellM * 50.f - 9500.f;
		for (int32 k = 0; k < 12; ++k)
		{
			const float T = Rng.FRandRange(-H, H);
			const int32 Side = Rng.RandRange(0, 2);          // not over the peaks
			const FVector2f P = FDinoNav::Get().Snap(Sp.Species, Side == 0 ? FVector2f(-H, T) : Side == 1 ? FVector2f(T, -H) : FVector2f(T, H), 60.f);
			if (!FDinoNav::Get().CanStand(Sp.Species, P) || (Man.bPresent && FVector2f::Distance(P, M) < 90000.f)) continue;
			AddHerd(Sp.Species, -1, P, (int32)(Rng.GetUnsignedInt() & 0x7FFFFFFF));
			Herds.Last().NextDecide = Time + 1.0;
			LastNewcomer = HourAbs;
			return;
		}
	}
}

int32 FDinoSim::PlaceGroup(EDinoSpecies Species, int32 Count, const FVector2f& Near, float DistM, float SectorYaw, float SectorWidth, EDinoPlace Place, int32 Seed, float RunAheadSec)
{
	if (!HasBody(Species)) return INDEX_NONE;
	if (!Food.Num()) Reset(Seed);
	if (Species==EDinoSpecies::TRex)
	{
		Count = 1;
		for (const FDinoAgent& A : Agents)
			if (!A.bDead && A.Species==Species) return A.Herd;
	}
	FRandomStream R(Seed * 7907 + (int32)Species * 131 + Herds.Num());
	R.FRand();
	const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get(Species);
	const int32 N = Count > 0 ? Count : R.RandRange((int32)Sp.GroupMin, (int32)Sp.GroupMax);
	const float Radius = 5.f + Sp.SpacingM * 0.75f * FMath::Sqrt((float)N);
	FVector2f P;
	bool bFound = FindHome(Species, R, P, Near, DistM >= 0.f ? DistM + (N > 1 ? Radius * 0.7f : 0.f) : -1.f, SectorYaw, SectorWidth, Place);
	if (!bFound && DistM >= 0.f) bFound = FindHome(Species, R, P, Near, DistM + Radius * 0.7f, SectorYaw, 360.f, EDinoPlace::None);
	if (!bFound) { UE_LOG(LogDino, Error, TEXT("No place for %s at %.0f m"), Dino::ToString(Species), DistM); return -1; }
	const int32 H = AddHerd(Species, N, P, Seed);
	// They have been here for a while and stay for the first moments.
	Herds[H].NextDecide = Time + RunAheadSec + Herds[H].Rng.FRandRange(10.f, 120.f);
	TArray<bool> Held;
	for (FDinoHerd& X : Herds) { Held.Add(X.bHeld); X.bHeld = X.Index != H; }
	RunAhead(RunAheadSec);
	for (int32 i = 0; i < Held.Num(); ++i) Herds[i].bHeld = Held[i];
	if (DistM >= 0.f)
	{
		// The distance asked for is that of the nearest animal: move the whole group along the line of sight.
		for (int32 Pass = 0; Pass < 3; ++Pass)
		{
			float Best = 1e9f;
			FVector2f At = P;
			for (int32 i : Herds[H].Members) { const float D = FVector2f::Distance(Agents[i].Pos2(), Near) * 0.01f; if (D < Best) { Best = D; At = Agents[i].Pos2(); } }
			if (FMath::Abs(Best - DistM) < 1.5f) break;
			const FVector2f Shift = (At - Near).GetSafeNormal() * (DistM - Best) * 100.f;
			for (int32 i : Herds[H].Members)
			{
				const FDinoAgent& A = Agents[i];
				Teleport(i, FDinoNav::Get().Snap(Species, A.Pos2() + Shift, 30.f), A.Body.YawDeg);
				Agents[i].Goal += Shift;
			}
			Herds[H].Place += Shift;
			Herds[H].Trail.Reset();
		}
	}
	return H;
}
