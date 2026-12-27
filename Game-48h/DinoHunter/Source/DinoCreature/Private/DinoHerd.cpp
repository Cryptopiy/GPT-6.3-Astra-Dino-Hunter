#include "DinoHerd.h"
#include "DinoMind.h"
#include "Algo/BinarySearch.h"
#include "HAL/PlatformTime.h"

const TCHAR* DinoActivityName(EDinoActivity A)
{
	static const TCHAR* Names[] = { TEXT("feed"), TEXT("drink"), TEXT("rest"), TEXT("sleep"), TEXT("shelter"), TEXT("cool"), TEXT("social"), TEXT("hunt"), TEXT("carcass"), TEXT("regroup") };
	return (int32)A < UE_ARRAY_COUNT(Names) ? Names[(int32)A] : TEXT("?");
}

// ---------------------------------------------------------------- places

const FDinoSpots& FDinoSpots::Get()
{
	static const FDinoSpots* Spots = []()
	{
		FDinoSpots* S = new FDinoSpots();
		const FDinoWorldMap& Map = FDinoWorldMap::Get();
		if (!Map.IsLoaded()) return S;
		S->Half = (float)Map.Half;
		S->N = FMath::FloorToInt32(2.f * S->Half / (CellM * 100.f));
		const int32 Num = S->N;
		S->Cells.SetNumZeroed(Num * Num);
		for (int32 i = 0; i < Num * Num; ++i)
		{
			FCell& C = S->Cells[i];
			const FVector2f P = S->Center(i);
			bool bShore = false, bStream = false;
			for (int32 k = 0; k < 36; ++k)
			{
				const float X = P.X + ((k % 6) - 2.5f) * CellM * 16.f, Y = P.Y + ((k / 6) - 2.5f) * CellM * 16.f;
				const float D = Map.WaterDepth(X, Y);
				if (D > 5.f && D < 70.f) (D > 25.f ? bShore : bStream) = true;
				if (k % 4 == 0)
				{
					for (int32 h = 0; h < Dino::NumPlaces; ++h) C.Hab[h] += Map.Habitat((EDinoPlace)h, X, Y) / 9.f;
					C.Canopy += Map.Canopy(X, Y) / 9.f;
					C.Under += Map.Undergrowth(X, Y) / 9.f;
				}
			}
			const float D = CellM * 50.f;
			C.Slope = FMath::Sqrt(FMath::Square(Map.Height(P.X + D, P.Y) - Map.Height(P.X - D, P.Y)) + FMath::Square(Map.Height(P.X, P.Y + D) - Map.Height(P.X, P.Y - D))) / (2 * D);
			C.HeightM = Map.Height(P.X, P.Y) * 0.01f;
			C.ShoreM = bShore ? 0.f : 1e4f;
			C.StreamM = bShore || bStream ? 0.f : 1e4f;
		}
		// Distance to drinkable water, two sweeps are exact enough.
		for (int32 Pass = 0; Pass < 4; ++Pass)
		{
			for (int32 i0 = 0; i0 < Num * Num; ++i0)
			{
				const int32 i = Pass & 1 ? Num * Num - 1 - i0 : i0;
				const int32 X = i % Num, Y = i / Num;
				for (int32 dy = -1; dy <= 1; ++dy) for (int32 dx = -1; dx <= 1; ++dx)
				{
					if (X + dx < 0 || Y + dy < 0 || X + dx >= Num || Y + dy >= Num) continue;
					const FCell& B = S->Cells[(Y + dy) * Num + X + dx];
					const float L = CellM * FMath::Sqrt((float)(dx * dx + dy * dy));
					S->Cells[i].ShoreM = FMath::Min(S->Cells[i].ShoreM, B.ShoreM + L);
					S->Cells[i].StreamM = FMath::Min(S->Cells[i].StreamM, B.StreamM + L);
				}
			}
		}
		return S;
	}();
	return *Spots;
}

float FDinoSim::Eaten(const FVector2f& P) const { return Food.Num() ? Food[FDinoSpots::Get().Index(P)] : 0.f; }

static float HerdForage(const FDinoSpeciesMind& Sp, const FDinoSpots::FCell& C, float Snow)
{
	const float Open = 1.f - C.Canopy;
	const float Grass = FMath::Max(C.Hab[(int32)EDinoPlace::Meadow], 0.5f * Open) * (1.f - 0.75f * Snow);
	const float Leaves = 4.f * C.Canopy * (1.f - C.Canopy) * (1.f - 0.5f * Snow);
	return FMath::Max3(Sp.EatGrass * Grass, Sp.EatShrub * FMath::Min(1.f, C.Under * 1.8f), Sp.EatLeaves * Leaves);
}

float FDinoSim::SpotScore(const FDinoHerd& H, EDinoActivity Wish, int32 I, float DistM) const
{
	const FDinoSpots& Spots = FDinoSpots::Get();
	const FDinoSpots::FCell& C = Spots.Cells[I];
	const FDinoSpeciesMind& Sp = *H.Sp;
	const FVector2f P = Spots.Center(I);
	// The place must be good at the hour of arrival, so groups set out in time.
	const float Arrive = Hour + DistM / FMath::Max(Sp.BriskMS, 0.5f) * HoursPerSec;
	float Haunt = 0.f;
	for (int32 k = 0; k < Dino::NumPlaces; ++k)
	{
		if (C.Hab[k] > 0.02f) Haunt = FMath::Max(Haunt, FMath::Min(1.f, C.Hab[k] * 1.3f) * Sp.HauntAt((EDinoPlace)k, Arrive));
	}
	float S = MIND_TUNE("Haunt", 1.15f) * Haunt - DistM / MIND_TUNE("TravelM", 1000.f) - 2.f * FMath::Max(0.f, C.Slope / Sp.MaxSlope - 0.55f);
	S += 0.4f * Dino::Hash01(I % Spots.N / 2, I / Spots.N / 2, H.Taste);
	S -= Env.SnowCover * FMath::Max(0.f, C.HeightM) / 90.f;                        // deep snow drives them down
	S += 0.05f * FMath::Max(0.f, Air.Wind - 4.f) * C.Canopy * (Sp.LikeCover > -0.5f ? 1.f : 0.4f);
	for (const FDinoDanger& D : H.Dangers)
	{
		const float R = FVector2f::Distance(P, D.P) * 0.01f / (D.RadiusM * 1.3f);
		if (R < 1.f) S -= 2.2f * D.Strength * (1.f - R) * FMath::Max(0.f, 1.f - (float)(HourAbs - D.Hour) / Sp.DangerHours);
	}
	for (const FDinoHerd& O : Herds)
	{
		if (O.Index == H.Index || !O.Members.Num() || O.Sp->Predator > 0.f) continue;
		const float D = FVector2f::Distance(P, O.Place) * 0.01f;
		if (O.Species == H.Species) S -= 0.7f * FMath::Max(0.f, 1.f - D / 320.f);
		else S -= 0.35f * FMath::Max(0.f, 1.f - D / 70.f);
	}
	switch (Wish)
	{
	case EDinoActivity::Feed: S += MIND_TUNE("ForageW", 1.1f) * HerdForage(Sp, C, Env.SnowCover) * (1.f - Food[I]); break;
	case EDinoActivity::Drink: S += (C.StreamM < 10.f ? 1.f + (C.ShoreM < 10.f ? 0.25f : 0.f) : -3.f) - DistM / 1500.f; break;
	case EDinoActivity::Rest:
	case EDinoActivity::Sleep:
		S += Sp.LikeCover > 0.f ? Sp.LikeCover * (0.8f * C.Canopy + 0.3f * C.Under) : -Sp.LikeCover * 0.9f * (1.f - C.Canopy);
		S += Sp.LikeHigh * FMath::Clamp(C.HeightM / 150.f, 0.f, 0.5f) - (C.StreamM < 10.f ? 0.8f : 0.f) - DistM / 1500.f;
		break;
	case EDinoActivity::Shelter: S += 1.5f * C.Canopy + 0.3f * C.Under - DistM / 700.f - (C.StreamM < 10.f ? 0.4f : 0.f); break;
	case EDinoActivity::Cool: S += 0.9f * C.Canopy + (C.StreamM < 40.f ? 0.8f : 0.f) - DistM / 900.f; break;
	case EDinoActivity::Hunt: S += 0.5f * C.Hab[(int32)EDinoPlace::Meadow] - FMath::Abs(DistM - 450.f) / 700.f + 0.6f * Dino::Hash01(I, (int32)(HourAbs * 0.7), H.Taste); break;
	default: break;
	}
	return S;
}

bool FDinoSim::ChoosePlace(FDinoHerd& H, EDinoActivity Wish, FVector2f& Out)
{
	const FDinoSpots& Spots = FDinoSpots::Get();
	const FDinoNav& Nav = FDinoNav::Get();
	const float MaxM = Wish == EDinoActivity::Shelter ? 600.f : 1700.f;
	float Best = -UE_BIG_NUMBER;
	for (int32 i = 0; i < Spots.Cells.Num(); ++i)
	{
		const FVector2f P = Spots.Center(i);
		const float D = FVector2f::Distance(P, H.Centroid) * 0.01f;
		if (D > MaxM) continue;
		const float S = SpotScore(H, Wish, i, D);
		if (S > Best && Nav.CanStand(H.Species, Nav.Snap(H.Species, P, 12.f))) { Best = S; Out = P; }
	}
	if (Best <= -UE_BIG_NUMBER) return false;
	Out += FVector2f(H.Rng.FRandRange(-10.f, 10.f), H.Rng.FRandRange(-10.f, 10.f)) * 100.f;
	Out = Nav.Snap(H.Species, Out, 60.f);
	return true;
}

bool FDinoSim::FindHome(EDinoSpecies Species, FRandomStream& R, FVector2f& Out, const FVector2f& Near, float DistM, float SectorYaw, float SectorWidth, EDinoPlace Place) const
{
	const FDinoSpots& Spots = FDinoSpots::Get();
	const FDinoNav& Nav = FDinoNav::Get();
	const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get(Species);
	if (!Spots.N || !Nav.Res()) return false;
	FDinoHerd H;
	H.Species = Species;
	H.Sp = &Sp;
	H.Taste = R.GetUnsignedInt();
	const EDinoActivity Wish = Sp.SleepWish(Hour) > 0.7f ? EDinoActivity::Sleep : Sp.Predator > 0.f ? EDinoActivity::Rest : EDinoActivity::Feed;
	float Best = -UE_BIG_NUMBER;
	auto Try = [&](const FVector2f& P, float Extra)
	{
		const FVector2f Q = Nav.Snap(Species, P, 40.f);
		if (!Nav.CanStand(Species, Q)) return;
		const int32 I = Spots.Index(Q);
		float S = SpotScore(H, Wish, I, 0.f) + Extra + R.FRand() * 0.35f;
		if (Place != EDinoPlace::None) S += 2.5f * FMath::Min(1.f, Spots.Cells[I].Hab[(int32)Place] * 1.5f);
		for (const FDinoHerd& O : Herds)
		{
			if (!O.Members.Num()) continue;
			const float D = FVector2f::Distance(Q, O.Centroid) * 0.01f;
			const bool bEnemy = (O.Sp->Predator > 0.f) != (Sp.Predator > 0.f);
			S -= (bEnemy ? 2.f : O.Species == Species ? 1.2f : 0.5f) * FMath::Max(0.f, 1.f - D / (bEnemy ? 350.f : O.Species == Species ? 700.f : 90.f));
		}
		if (S > Best) { Best = S; Out = Q; }
	};
	if (DistM >= 0.f)
	{
		for (int32 i = 0; i < 160; ++i)
		{
			const float Yaw = FMath::DegreesToRadians(SectorYaw + (R.FRand() - 0.5f) * SectorWidth);
			const float D = DistM * R.FRandRange(0.97f, 1.12f) + 4.f;
			const FVector2f P = Near + FVector2f(FMath::Cos(Yaw), FMath::Sin(Yaw)) * D * 100.f;
			if (FMath::Abs(FVector2f::Distance(Nav.Snap(Species, P, 40.f), Near) * 0.01f - D) > 0.25f * D + 6.f) continue;
			Try(P, 0.f);
		}
	}
	else
	{
		for (int32 i = 0; i < Spots.Cells.Num(); ++i)
		{
			const FVector2f P = Spots.Center(i);
			if (FMath::Abs(P.X) > Spots.Half - 14000.f || FMath::Abs(P.Y) > Spots.Half - 14000.f) continue;
			Try(P, -FVector2f::Distance(P, FVector2f(-30000.f, 0.f)) / 250000.f);
		}
	}
	return Best > -UE_BIG_NUMBER;
}

void FDinoSim::AddDanger(FDinoHerd& H, const FVector2f& P, float RadiusM, float Strength)
{
	for (FDinoDanger& D : H.Dangers)
	{
		if (FVector2f::Distance(D.P, P) < 5000.f)
		{
			D.P = (D.P + P) * 0.5f;
			D.Strength = FMath::Min(1.5f, FMath::Max(D.Strength, Strength) + 0.1f);
			D.RadiusM = FMath::Max(D.RadiusM, RadiusM);
			D.Hour = HourAbs;
			return;
		}
	}
	if (H.Dangers.Num() >= 8) H.Dangers.RemoveAt(0);
	H.Dangers.Add({ P, RadiusM, Strength, HourAbs });
}

// ---------------------------------------------------------------- the group

void FDinoSim::ChooseActivity(FDinoHerd& H)
{
	const FDinoSpeciesMind& Sp = *H.Sp;
	float Hunger = 0.f, Thirst = 0.f, Tired = 0.f, W = 0.f;
	for (int32 i : H.Members)
	{
		const FDinoAgent& A = Agents[i];
		const float K = (i == H.Leader ? 1.6f : 1.f) * (0.5f + 0.5f * FMath::Min(A.Traits.Age, 1.f));
		Hunger += A.Hunger * K; Thirst += A.Thirst * K; Tired += A.Tired * K; W += K;
	}
	Hunger /= W; Thirst /= W; Tired /= W;
	const float Asleep = Sp.SleepWish(Hour);
	const float Noon = Dino::HourWindow(Hour, 11.5f, 14.5f, 1.5f);
	const float WaterHour = FMath::Max(Sp.HauntAt(EDinoPlace::Lake, Hour + 0.7f), Sp.HauntAt(EDinoPlace::River, Hour + 0.7f));
	const float Hot = FMath::Clamp((Air.TempC - Sp.HeatLimitC) / 7.f, 0.f, 1.f) * FMath::Clamp(Air.SunElev / 30.f, 0.f, 1.f);
	for (float& M : H.Mood) M = M * 0.8f + H.Rng.FRandRange(-0.09f, 0.09f);
	float U[(int32)EDinoActivity::Count];
	for (float& X : U) X = -10.f;
	auto Set = [&](EDinoActivity A, float V) { U[(int32)A] = V + H.Mood[(int32)A]; };
	Set(EDinoActivity::Drink, 1.35f * FMath::Square(Thirst) + MIND_TUNE("WaterHour", 0.45f) * WaterHour * FMath::Clamp(Thirst * 3.f, 0.f, 1.f));
	Set(EDinoActivity::Rest, 0.55f * Tired + MIND_TUNE("NoonW", 0.75f) * Noon * Sp.MiddayRest + 0.12f);
	Set(EDinoActivity::Sleep, MIND_TUNE("SleepW", 0.95f) * Asleep + 0.35f * Tired - 0.15f);
	Set(EDinoActivity::Shelter, Sp.LikeCover > -0.5f ? 0.95f * Air.Storm + 0.3f * Air.Rain * FMath::Max(Sp.LikeCover, 0.2f) + 0.35f * Air.SnowFall * FMath::Max(Sp.LikeCover, 0.f) - 0.1f : 0.5f * Air.Storm);
	Set(EDinoActivity::Cool, 0.95f * Hot);
	if (Sp.Predator > 0.f)
	{
		const float Awake = 1.f - 0.75f * Asleep;
		Set(EDinoActivity::Hunt, FMath::Pow(Hunger, 1.1f) * MIND_TUNE("HuntW", 1.25f) * Awake + MIND_TUNE("HuntAwake", 0.22f) * Awake);
	}
	else
	{
		Set(EDinoActivity::Feed, MIND_TUNE("FeedW", 1.2f) * FMath::Pow(Hunger, 1.2f) + MIND_TUNE("FeedDay", 0.25f) * (1.f - Asleep) + 0.15f * (1.f - Air.Storm));
	}
	const bool bAutumn = Env.Season() == EDinoSeason::Autumn;
	if (H.Species == EDinoSpecies::Pachycephalosaurus && bAutumn && Time - H.LastRut > 240.0)
	{
		int32 Males = 0;
		for (int32 i : H.Members) Males += Agents[i].Traits.bMale && !Agents[i].Young();
		if (Males > 1) Set(EDinoActivity::Social, MIND_TUNE("Rut", 0.695f) + .43f * H.Rng.FRand() - .72f * Asleep - .39f * Air.Storm - .18f * Tired);
	}
	// Commitment: a plan is not dropped for a slightly better one.
	const float Age = (float)(Time - H.ActivityStart);
	U[(int32)H.Activity] += MIND_TUNE("Commit", 0.28f) * FMath::Exp(-Age / 420.f);
	int32 Best = 0;
	for (int32 i = 1; i < (int32)EDinoActivity::Count; ++i) if (U[i] > U[Best]) Best = i;
	const EDinoActivity New = (EDinoActivity)Best;
	H.NextDecide = Time + H.Rng.FRandRange(18.f, 55.f) * MIND_TUNE("DecideK", 1.f);

	const bool bChanged = New != H.Activity;
	bool bMove = bChanged;
	const int32 Here = FDinoSpots::Get().Index(H.Centroid);
	if (!bChanged)
	{
		// Same wish, but the place may have become bad: eaten, wrong hour, storm, a remembered danger.
		const float HereD = FVector2f::Distance(H.Centroid, H.Place) * 0.01f;
		bMove = HereD > H.RadiusM + 40.f || H.Rng.FRand() < 0.35f;
	}
	FVector2f P;
	if (New == EDinoActivity::Social && bChanged) { H.Place = H.Centroid; H.bTravel = false; H.Path.Reset(); }
	if (New != EDinoActivity::Social && bMove && ChoosePlace(H, New, P))
	{
		const float D = FVector2f::Distance(P, H.Centroid) * 0.01f;
		const float Gain = SpotScore(H, New, FDinoSpots::Get().Index(P), D) - SpotScore(H, New, Here, 0.f);
		const bool bNeed = New == EDinoActivity::Hunt || (New == EDinoActivity::Drink && FDinoSpots::Get().Cells[Here].StreamM > 10.f);
		if (bNeed || Gain > (bChanged ? MIND_TUNE("MoveGainNew", 0.12f) : MIND_TUNE("MoveGainSame", 0.38f)))
		{
			H.Place = P;
			H.bTravel = D > H.RadiusM + 12.f;
			H.Path.Reset();
			H.PathTime = -100.0;
			H.TravelMS = H.Sp->BriskMS * H.Rng.FRandRange(0.72f, 1.08f) * (New == EDinoActivity::Feed && D < 200.f ? 0.7f : 1.f);
		}
		else if (bChanged) { H.Place = H.Centroid; H.bTravel = false; }
	}
	if (bChanged)
	{
		H.Activity = New;
		H.ActivityStart = Time;
		H.Water = FVector2f::ZeroVector;
	}
}

void FDinoSim::Travel(FDinoHerd& H)
{
	const FDinoAgent& L = Agents[H.Leader];
	const float Left = FVector2f::Distance(L.Pos2(), H.Place) * 0.01f;
	if (Left < FMath::Max(7.f, H.RadiusM * 0.45f) || (H.Path.IsValid() && H.Path.bPartial && H.Path.LeftM(L.Pos2()) < 8.f))
	{
		H.bTravel = false;
		if (H.Path.bPartial) H.Place = L.Pos2();
		H.Path.Reset();
		if (H.Activity == EDinoActivity::Hunt) AddDanger(H, H.Place, 140.f, 0.35f);   // been here, nothing found: look elsewhere next time
		return;
	}
	const bool bStale = Time - H.PathTime > 150.0 || (L.Clear < 0.1f && Time - H.PathTime > 12.0);
	if (!H.bPathPending && (!H.Path.IsValid() || bStale) && Time - H.PathTime > 2.0)
	{
		FDinoPathQuery Q;
		Q.From = L.Pos2(); Q.To = H.Place; Q.Species = H.Species;
		Q.Seed = L.Traits.Seed;
		Q.CoverLike = H.Sp->Predator > 0.f ? 0.4f : L.ManFear > 0.4f ? 0.3f : 0.f;
		for (const FDinoDanger& D : H.Dangers)
		{
			const float K = D.Strength * FMath::Max(0.f, 1.f - (float)(HourAbs - D.Hour) / H.Sp->DangerHours);
			if (K > 0.05f && FVector2f::Distance(D.P, H.Place) > D.RadiusM * 60.f) Q.Avoid.Add({ D.P, D.RadiusM, K, D.Hour });
		}
		if (KeepOutM > 0.f) Q.Avoid.Add({ KeepOut, KeepOutM, 3.f, HourAbs });
		H.bPathPending = true;
		H.PathTime = Time;
		QueuePath(-1, H.Index, (uint32)H.Leader, MoveTemp(Q));
	}
}

void FDinoSim::HerdThink(FDinoHerd& H, float Dt)
{
	if (!H.Members.Num()) return;
	FVector2f C = FVector2f::ZeroVector;
	int32 MaxLevel = 0, Best = H.Members[0];
	float BestRank = -1.f;
	for (int32 i : H.Members)
	{
		const FDinoAgent& A = Agents[i];
		C += A.Pos2();
		MaxLevel = FMath::Max(MaxLevel, A.Level);
		const float Rank = FMath::Min(A.Traits.Age, 1.1f) * 2.f + A.Traits.Boldness * 0.6f + (A.Traits.bMale ? 0.f : 0.25f) + (i == H.Leader ? 0.6f : 0.f) - A.Pain - A.Leg;
		if (Rank > BestRank) { BestRank = Rank; Best = i; }
	}
	H.Centroid = C / (float)H.Members.Num();
	if (Best != H.Leader) { H.Leader = Best; H.Trail.Reset(); H.Path.Reset(); }
	H.RadiusM = 5.f + H.Sp->SpacingM * 0.75f * FMath::Sqrt((float)H.Members.Num());
	H.Dangers.RemoveAll([&](const FDinoDanger& D) { return HourAbs - D.Hour > H.Sp->DangerHours; });

	// Somebody keeps the head up.
	if (H.Members.Num() >= 3 && Time > H.NextSentinel)
	{
		float S = -1.f;
		const int32 Old = H.Sentinel;
		for (int32 i : H.Members)
		{
			const FDinoAgent& A = Agents[i];
			if (A.Young()) continue;
			const float K = A.Traits.Caution + H.Rng.FRand() - (i == Old ? 0.7f : 0.f) - 0.5f * A.Hunger;
			if (K > S) { S = K; H.Sentinel = i; }
		}
		H.NextSentinel = Time + H.Rng.FRandRange(22.f, 70.f) * (H.Activity == EDinoActivity::Sleep ? 3.f : 1.f);
	}

	const FDinoAgent& L = Agents[H.Leader];
	if (H.Trail.Num() == 0 || FVector2f::Distance(H.Trail.Last(), L.Pos2()) > 200.f)
	{
		if (H.Trail.Num() > 90) H.Trail.RemoveAt(0, 30, EAllowShrinking::No);
		H.Trail.Add(L.Pos2());
	}
	if (H.Sp->Predator > 0.f && (L.Do >= EDinoDoing::Follow || L.Do == EDinoDoing::Eat)) return;
	if (MaxLevel >= 3 || Time < H.CalmAgain) return;
	if (Time >= H.NextDecide) ChooseActivity(H);
	if (H.bTravel) { Travel(H); return; }

	// Grazing groups drift slowly over the food, rather into the wind.
	if (H.Activity == EDinoActivity::Feed && H.Rng.FRand() < 0.05f * Dt)
	{
		const FDinoSpots& Spots = FDinoSpots::Get();
		float S = -UE_BIG_NUMBER;
		FVector2f To = H.Place;
		for (int32 k = 0; k < 9; ++k)
		{
			const float T = H.Rng.FRand() * UE_TWO_PI, R = k ? H.Rng.FRandRange(8.f, 26.f) : 0.f;
			const FVector2f P = H.Place + FVector2f(FMath::Cos(T), FMath::Sin(T)) * R * 100.f;
			const int32 I = Spots.Index(P);
			if (!FDinoNav::Get().CanStand(H.Species, P)) continue;
			const float V = SpotScore(H, EDinoActivity::Feed, I, 0.f) - FVector2f::DotProduct(P - H.Place, Air.WindDir) * 0.0001f * FMath::Min(Air.Wind, 4.f) + H.Rng.FRand() * 0.2f;
			if (V > S) { S = V; To = P; }
		}
		H.Place = To;
	}
}

// ---------------------------------------------------------------- the simulation step

void FDinoSim::Reset(int32 Seed)
{
	for (FPathJob& J : Jobs) if (J.Task.IsValid()) J.Task.Wait();
	const FDinoEnvState KeepEnv = Env;
	const double KeepTime = Time;
	const bool bSync = bSyncPaths;
	const FDinoHunterInfo KeepMan = Man;
	const uint32 KeepBodies = BodyMask;
	*this = FDinoSim();
	BodyMask = KeepBodies;
	bSyncPaths = bSync;
	Man = KeepMan;
	Time = KeepTime;
	SetAir(KeepEnv);
	WorldSeed = Seed;
	Rng.Initialize(Seed * 104729 + 7);
	Food.SetNumZeroed(FDinoSpots::Get().Cells.Num());
}

static float HerdBell(FRandomStream& R) { return (R.FRand() + R.FRand() + R.FRand()) * (2.f / 3.f) - 1.f; }   // about -1..1

int32 FDinoSim::AddHerd(EDinoSpecies Species, int32 Count, const FVector2f& P, int32 Seed)
{
	const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get(Species);
	const FDinoNav& Nav = FDinoNav::Get();
	if (!Food.Num()) Food.SetNumZeroed(FDinoSpots::Get().Cells.Num());
	FDinoHerd& H = Herds.AddDefaulted_GetRef();
	H.Index = Herds.Num() - 1;
	H.Id = NextId++;
	H.Species = Species;
	H.Sp = &Sp;
	H.Rng.Initialize(HashCombine((uint32)Seed, (uint32)(H.Id * 7919 + WorldSeed * 31)));
	H.Rng.FRand();
	H.Taste = H.Rng.GetUnsignedInt();
	if (Count <= 0)
	{
		Count = H.Rng.RandRange((int32)Sp.GroupMin, (int32)Sp.GroupMax);
		// Groups join in winter.
		if (Env.Season() == EDinoSeason::Winter && Sp.GroupMax > 2.f && Sp.Predator <= 0.f) Count = FMath::Min(Count + H.Rng.RandRange(1, 3), (int32)Sp.GroupMax + 2);
	}
	H.Place = H.Centroid = P;
	H.RadiusM = 5.f + Sp.SpacingM * 0.75f * FMath::Sqrt((float)Count);
	H.Activity = Sp.SleepWish(Hour) > 0.75f ? EDinoActivity::Sleep : Sp.Predator > 0.f ? EDinoActivity::Rest : EDinoActivity::Feed;
	H.ActivityStart = Time - H.Rng.FRandRange(0.f, 300.f);
	H.NextDecide = Time + H.Rng.FRandRange(5.f, 90.f);
	H.NextSentinel = Time;
	const float GHunger = H.Rng.FRandRange(0.25f, 0.65f), GThirst = H.Rng.FRandRange(0.15f, 0.6f);
	const int32 Young = Count > 2 ? FMath::RoundToInt32(Sp.YoungShare * Count * H.Rng.FRandRange(0.6f, 1.3f)) : 0;
	for (int32 n = 0; n < Count; ++n)
	{
		FDinoAgent& A = Agents.AddDefaulted_GetRef();
		A.Index = Agents.Num() - 1;
		A.Id = NextId++;
		A.Species = Species;
		A.Sp = &Sp;
		A.Herd = H.Index;
		A.Rng.Initialize((int32)HashCombine((uint32)A.Id * 2654435761u, (uint32)(Seed * 97 + WorldSeed)));
		A.Rng.FRand();
		FDinoTraits& T = A.Traits;
		T.Seed = (int32)(A.Rng.GetUnsignedInt() & 0x7FFFFFFF);
		T.Age = n >= Count - Young ? A.Rng.FRandRange(0.22f, 0.55f) : A.Rng.FRandRange(0.8f, 1.3f);
		T.bMale = A.Rng.FRand() < (Species == EDinoSpecies::Triceratops || Species == EDinoSpecies::Parasaurolophus ? 0.35f : 0.5f);
		const float Grown = FMath::Min(T.Age, 1.f);
		// Adults vary within the lengths and hip heights of each species. The mass
		// interval already accounts for that variation, so only juveniles need allometry.
		float Spread = .021f;
		switch (Species)
		{
		case EDinoSpecies::Triceratops: Spread = .5f / 8.5f; break;
		case EDinoSpecies::Parasaurolophus: Spread = 1.f / 8.5f; break;
		case EDinoSpecies::TRex: Spread = .1f / 3.8f; break;
		case EDinoSpecies::Ankylosaurus: Spread = .15f / 1.55f; break;
		default: break;
		}
		const float Build = A.Young() ? 0.f : FMath::Clamp(.75f * HerdBell(A.Rng) + (T.bMale ? .24f : -.14f) + .5f*(Grown - 1.f), -1.f, 1.f);
		T.Scale = A.Young() ? .25f + .75f * Grown : 1.f + Spread * Build;
		T.MassKg = FMath::Lerp(Sp.MassMinKg, Sp.MassMaxKg, FMath::Clamp(.5f + .31f * HerdBell(A.Rng) + .29f * Build, 0.f, 1.f));
		if (A.Young()) T.MassKg *= FMath::Cube(T.Scale);
		auto Trait = [&](float Mean) { return FMath::Clamp(Mean + Sp.Spread * 1.6f * HerdBell(A.Rng), 0.03f, 0.98f); };
		T.Boldness = Trait(Sp.Boldness + (A.Young() ? -0.15f : 0.f) + (T.bMale ? 0.05f : 0.f));
		T.Caution = Trait(Sp.Caution + 0.12f * FMath::Max(0.f, T.Age - 1.f) * 3.f);
		T.Curiosity = Trait(Sp.Curiosity + (A.Young() ? 0.15f : 0.f));
		T.ColorVariant = A.Rng.FRand() < 0.04f ? 3 : A.Rng.RandRange(0, 2);
		T.ColorShift = HerdBell(A.Rng);
		T.ScarSet = A.Rng.FRand() < 0.25f + 0.5f * FMath::Max(0.f, T.Age - 0.9f) * 2.f ? A.Rng.RandRange(1, 4) : 0;
		T.TrophyScore = FMath::Clamp(100.f * (0.30f * FMath::Clamp(Grown, 0.f, 1.f) + 0.35f * (Build + 1.f) * .5f + 0.2f * FMath::Clamp((T.Age - 0.8f) / 0.5f, 0.f, 1.f) + 0.15f * A.Rng.FRand()), 0.f, 100.f);
		if (A.Young()) T.TrophyScore *= 0.3f;
		A.Hunger = FMath::Clamp(GHunger + 0.15f * HerdBell(A.Rng), 0.f, 1.f);
		A.Thirst = FMath::Clamp(GThirst + 0.12f * HerdBell(A.Rng), 0.f, 1.f);
		A.Tired = FMath::Clamp(Sp.SleepWish(Hour) * 0.4f + A.Rng.FRandRange(0.f, 0.35f), 0.f, 1.f);
		A.Pace = A.Rng.FRandRange(0.88f, 1.12f);
		A.Side = A.Rng.FRand() < 0.5f ? -1.f : 1.f;
		A.ManFear = 0.25f * T.Caution * A.Rng.FRand();
		for (FDinoPercept& S : A.Seen) S.Guess = A.Rng.FRandRange(0.6f, 1.6f);
		// Scattered over the zone with the usual distance between neighbours.
		FVector2f Best = P;
		float BestS = -UE_BIG_NUMBER;
		for (int32 k = 0; k < 14; ++k)
		{
			const float Ang = A.Rng.FRand() * UE_TWO_PI, R = H.RadiusM * FMath::Sqrt(A.Rng.FRand()) * 100.f;
			const FVector2f Q = Nav.Snap(Species, P + FVector2f(FMath::Cos(Ang), FMath::Sin(Ang)) * R * (Count > 1 ? 1.f : 0.3f), 20.f);
			if (!Nav.CanStand(Species, Q)) continue;
			float Nearest = 4.f * Sp.SpacingM;
			for (int32 o : H.Members) Nearest = FMath::Min(Nearest, FVector2f::Distance(Q, Agents[o].Pos2()) * 0.01f);
			TArray<const FDinoTrunk*, TInlineAllocator<64>> Tr;
			FDinoWorldMap::Get().QueryTrunks(FVector2D(Q), Sp.RadiusM * 120.f, Tr);
			const float S = FMath::Min(Nearest, Sp.SpacingM * 1.4f) - 6.f * Tr.Num();
			if (S > BestS) { BestS = S; Best = Q; }
		}
		H.Members.Add(A.Index);
		Teleport(A.Index, Best, A.Rng.FRandRange(-180.f, 180.f));
		if (A.Young())
		{
			for (int32 o : H.Members)
			{
				if (!Agents[o].Young() && (A.Mother < 0 || (!Agents[o].Traits.bMale && A.Rng.FRand() < 0.5f))) A.Mother = o;
			}
		}
		Begin(A, H.Activity == EDinoActivity::Sleep ? EDinoDoing::Sleep : EDinoDoing::Idle, A.Rng.FRandRange(0.5f, 6.f));
		if (H.Activity == EDinoActivity::Sleep) A.bLying = true;
	}
	H.Leader = H.Members[0];
	HerdThink(H, 0.f);
	return H.Index;
}

void FDinoSim::Teleport(int32 I, const FVector2f& P, float Yaw)
{
	FDinoAgent& A = Agents[I];
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	A.Body.Pos = FVector(P.X, P.Y, Map.Ground(P.X, P.Y, Env.Ice > 0.75f && A.Traits.MassKg < 150.f));
	A.Body.YawDeg = A.PrevYaw = Yaw;
	A.PrevPos = A.Body.Pos;
	A.Body.Velocity = FVector::ZeroVector;
	A.Body.SpeedMS = 0.f;
	A.Body.HeadPos = A.Body.EyePos = A.Body.Pos + FVector(0, 0, A.Sp->EyeM * A.Traits.Scale * 100.f);
	A.Body.HeadDir = FRotator(0, Yaw, 0).Vector();
	A.Heading = FVector2f((float)A.Body.HeadDir.X, (float)A.Body.HeadDir.Y);
	A.Path.Reset();
}

void FDinoSim::QueuePath(int32 Agent, int32 Herd, uint32 Ticket, FDinoPathQuery&& Q)
{
	FPathJob& J = Jobs.AddDefaulted_GetRef();
	J.Due = StepNo + 4;      // always 0.4 s later, however fast the search is: the result does not depend on the machine
	J.Agent = Agent; J.Herd = Herd; J.Ticket = Ticket;
	J.Q = MoveTemp(Q);
	J.Out = MakeShared<FDinoPath>();
	++PathCount;
	if (bSyncPaths)
	{
		const double T0 = FPlatformTime::Seconds();
		FDinoNav::Get().FindPath(J.Q, *J.Out);
		PathSeconds += FPlatformTime::Seconds() - T0;
	}
	else J.Task = UE::Tasks::Launch(UE_SOURCE_LOCATION, [Query = J.Q, Out = J.Out]() { FDinoNav::Get().FindPath(Query, *Out); }, UE::Tasks::ETaskPriority::BackgroundHigh);
}

void FDinoSim::Emit(const TCHAR* Type, const FDinoAgent& A, const FString& Text, float Value)
{
	Events.Add({ Time, FName(Type), A.Index, A.Body.Pos, Text, Value });
}

float FDinoSim::Dread(const FVector& P) const
{
	float D = 0.f;
	for (const FDinoAgent& A : Agents)
	{
		if (A.bDead || A.Sp->Predator <= 0.f || A.Do == EDinoDoing::Sleep || A.Do == EDinoDoing::Rest) continue;
		const float R = A.Traits.MassKg > 1000.f ? 190.f : 45.f;
		const float K = 1.2f * (1.f - (float)FVector::Dist(P, A.Body.Pos) * 0.01f / R);
		D = FMath::Max(D, K * (A.Traits.MassKg > 1000.f ? 1.f : 0.5f));
	}
	return FMath::Clamp(D, 0.f, 1.f);
}

void FDinoSim::Step(float Hours)
{
	++StepNo;
	Time += DT;
	HourAbs += Hours;
	Hour = (float)FMath::Fmod(HourAbs, 24.0);
	Air.Time = Time;

	// The scent track of the hunter.
	if (Man.bPresent && Man.bAlive)
	{
		const FVector2f P((float)Man.Feet.X, (float)Man.Feet.Y);
		if (!Crumbs.Num() || FVector2f::Distance(Crumbs.Last().P, P) > 200.f) Crumbs.Add({ P, Time });
	}
	if (StepNo % 100 == 0)
	{
		const double Old = Time - 1500.0 * (1.0 - 0.6 * Air.Rain);
		const int32 Cut = Algo::LowerBoundBy(Crumbs, Old, &FCrumb::Time);
		if (Cut > 0) Crumbs.RemoveAt(0, Cut);
		// Plants grow back within a day or two.
		for (float& F : Food) F = FMath::Max(0.f, F - 10.f * HoursPerSec / 40.f);
		Carcasses.RemoveAll([&](const FDinoCarcass& C) { return C.Meat <= 0.02f && Time - C.Time > 2880.0; });
	}
	for (int32 i = Jobs.Num() - 1; i >= 0; --i)
	{
		FPathJob& J = Jobs[i];
		if (J.Due > StepNo) continue;
		if (J.Task.IsValid()) J.Task.Wait();
		if (J.Herd >= 0)
		{
			FDinoHerd& H = Herds[J.Herd];
			H.bPathPending = false;
			// The previous leader can be killed while its route is being computed.
			if (H.bTravel && H.Members.Num() && (uint32)H.Leader == J.Ticket && H.Place == J.Q.To)
				H.Path = MoveTemp(*J.Out);
		}
		else if (J.Agent >= 0 && Agents[J.Agent].PathTicket == J.Ticket) Agents[J.Agent].Path = MoveTemp(*J.Out);
		Jobs.RemoveAt(i, EAllowShrinking::No);
	}
	// Sound needs time to arrive, and an animal needs time to notice it.
	for (const FDinoNoise& N : Noises)
	{
		for (FDinoAgent& A : Agents)
		{
			if (A.bDead || A.Id == N.SourceId) continue;
			const float D = (float)FVector::Dist(A.Body.Pos, N.Pos) * 0.01f;
			if (D > N.RadiusM * 3.5f) continue;
			const float Loud = DinoSense::Hear(*A.Sp, A.Body.EyePos, N, Air);
			if (Loud > 0.f) Hearing.Add({ Time + D / 340.f + A.Rng.FRandRange(0.08f, 0.45f), A.Index, Loud, N });
		}
	}
	Noises.Reset();
	for (int32 i = 0; i < Hearing.Num(); ++i)
	{
		if (Hearing[i].At > Time) continue;
		const FHeard H = Hearing[i];
		Hearing.RemoveAt(i--, EAllowShrinking::No);
		if (!Agents[H.Agent].bDead) Heard(Agents[H.Agent], H.N, H.Loud);
	}
	for (int32 i = 0; i < Signals.Num(); ++i)
	{
		if (Signals[i].At > Time) continue;
		const FSignal S = Signals[i];
		Signals.RemoveAt(i--, EAllowShrinking::No);
		FDinoAgent& A = Agents[S.To];
		if (A.bDead) continue;
		// What the neighbour knows is passed on only roughly.
		const int32 Slot = S.Threat == EDinoThreat::Hunter ? 0 : 1;
		FDinoPercept& P = A.Seen[Slot];
		const float Trust = S.Strength * (0.75f + 0.5f * A.Traits.Caution);
		if (P.Sure < 0.6f)
		{
			P.At = P.Sure > 0.2f ? (P.At + S.P) * 0.5f : S.P;
			P.ErrM = FMath::Max(P.ErrM * 0.7f, 18.f);
			P.Sense = EDinoSense::Herd;
			P.Kind = S.Threat == EDinoThreat::Hunter ? EDinoThreat::Hunter : EDinoThreat::Something;
			P.Time = Time;
		}
		P.Sure = FMath::Max(P.Sure, FMath::Min(0.75f, 0.6f * Trust));
		A.Excite = FMath::Max(A.Excite, Trust);
	}

	for (FDinoHerd& H : Herds)
	{
		if (!H.bHeld && (StepNo + H.Index) % 10 == 0) HerdThink(H, 1.f);
	}
	for (FDinoAgent& A : Agents)
	{
		if (Herds[A.Herd].bHeld) continue;
		if (A.bOwnBody) MoveBody(A);
		if (A.bDead) continue;
		Physiology(A, Hours);
		if (A.bDead) continue;
		if ((StepNo + A.Index) % 3 == 0)
		{
			Sense(A, DT * 3.f);
			Feel(A, DT * 3.f);
			Think(A);
		}
		Act(A);
		ResolveStrike(A);
	}
	// Bodies do not pass through each other.
	for (int32 i = 0; i < Agents.Num(); ++i)
	{
		FDinoAgent& A = Agents[i];
		if (A.bDead) continue;
		for (int32 k = i + 1; k < Agents.Num(); ++k)
		{
			FDinoAgent& B = Agents[k];
			if (B.bDead) continue;
			const FVector2f D = B.Pos2() - A.Pos2();
			const bool Joined = A.Do == EDinoDoing::Shove && B.Do == EDinoDoing::Shove && A.Target == k && B.Target == i;
			const float R = Joined ? 49.5f * (A.Traits.Scale + B.Traits.Scale)
				: (A.Sp->RadiusM * A.Traits.Scale + B.Sp->RadiusM * B.Traits.Scale) * 115.f;
			const float L = D.Size();
			if (L >= R || L < 1.f) continue;
			const float Wa = B.Traits.MassKg / (A.Traits.MassKg + B.Traits.MassKg);
			const FVector2f Push = D / L * (R - L) * 0.5f;
			if (A.bOwnBody) { A.Body.Pos.X -= Push.X * Wa; A.Body.Pos.Y -= Push.Y * Wa; }
			if (B.bOwnBody) { B.Body.Pos.X += Push.X * (1.f - Wa); B.Body.Pos.Y += Push.Y * (1.f - Wa); }
		}
	}
	if (StepNo % 600 == 0) Newcomers();
}

void FDinoSim::Hit(int32 I, EDinoHitZone Zone, float Severity, const FVector& From, float DistanceM)
{
	FDinoAgent& A = Agents[I];
	if (A.bDead) return;
	A.ManFear = FMath::Min(1.f, A.ManFear + 0.6f);
	A.ShotTime = Time;
	A.Excite = 1.4f;
	A.Tired = FMath::Min(A.Tired, 0.5f);
	FDinoPercept& P = A.Seen[0];
	// The side of the impact tells where it came from, not how far.
	const FVector2f Dir = FVector2f((float)(From.X - A.Body.Pos.X), (float)(From.Y - A.Body.Pos.Y)).GetSafeNormal();
	const float Err = A.Rng.FRandRange(-35.f, 35.f) * UE_PI / 180.f;
	const FVector2f D2(Dir.X * FMath::Cos(Err) - Dir.Y * FMath::Sin(Err), Dir.X * FMath::Sin(Err) + Dir.Y * FMath::Cos(Err));
	if (P.Sure < 0.8f || Time - P.SeenTime > 4.0) { P.At = A.Pos2() + D2 * FMath::Clamp(DistanceM, 20.f, 120.f) * 100.f; P.ErrM = 40.f; }
	P.Sure = 1.2f; P.Time = Time; P.Sense = EDinoSense::Pain; P.Kind = EDinoThreat::Hunter;
	if (!A.bOwnBody) { A.Pain = FMath::Max(A.Pain, Severity); return; }
	A.Pain = FMath::Min(1.f, A.Pain + 0.3f + 0.6f * Severity);
	switch (Zone)
	{
	case EDinoHitZone::Brain: Kill(I, true); return;
	case EDinoHitZone::Spine: case EDinoHitZone::Heart: A.Bleed += 0.12f + 0.2f * Severity; break;
	case EDinoHitZone::Lungs: A.Bleed += 0.02f + 0.03f * Severity; break;
	case EDinoHitZone::Leg: A.Leg = FMath::Min(1.f, A.Leg + 0.3f + 0.4f * Severity); A.Bleed += 0.002f; break;
	case EDinoHitZone::Gut: A.Bleed += 0.005f; break;
	case EDinoHitZone::Armor: A.Pain *= 0.4f; break;
	default: A.Bleed += 0.003f * Severity; break;
	}
}

void FDinoSim::Kill(int32 I, bool bByHunter, int32 By)
{
	FDinoAgent& A = Agents[I];
	if (A.bDead) return;
	A.bDead = true;
	A.Blood = 0.f;
	A.Level = 0;
	A.Mood = EDinoMood::Dead;
	A.Cmd = FDinoMotionCommand();
	A.Do = EDinoDoing::Idle;
	FDinoHerd& H = Herds[A.Herd];
	H.Members.Remove(I);
	if (H.Leader == I && H.Members.Num()) { H.Leader = H.Members[0]; H.Path.Reset(); H.Trail.Reset(); }
	if (H.Sentinel == I) H.Sentinel = -1;
	FDinoCarcass& C = Carcasses.AddDefaulted_GetRef();
	C.Id = (int32)NextId++;
	C.AgentId = A.Id;
	C.Species = A.Species;
	C.P = A.Pos2();
	C.MassKg = A.Traits.MassKg;
	C.Time = Time;
	C.bByHunter = bByHunter;
	C.Owner = By;
	// The last cry and the crash of a heavy body carry far through a wood that has fallen silent. A tyrannosaur knows what they mean.
	const float CryM = 125.f * FMath::Pow(FMath::Max(C.MassKg, 1.f) / 100.f, 0.33f) / (1.f + 0.8f * Air.Storm + 0.4f * Air.Rain);
	for (FDinoAgent& X : Agents)
	{
		if (X.bDead || X.Species != EDinoSpecies::TRex || X.Index == By || X.Hunger < 0.35f) continue;
		const float D = FVector2f::Distance(X.Pos2(), C.P) * 0.01f;
		if (D > CryM) continue;
		FDinoLead* L = &X.Leads[2];
		for (FDinoLead& Y : X.Leads) if (Y.Kind == FDinoLead::None || Y.Kind == FDinoLead::ShotPlace) L = &Y;
		*L = FDinoLead();
		L->Kind = FDinoLead::Carcass;
		L->Id = C.Id;
		L->ErrM = FMath::Clamp(D * 0.1f, 2.f, 16.f);
		const float T = X.Rng.FRand() * UE_TWO_PI;
		L->At = C.P + FVector2f(FMath::Cos(T), FMath::Sin(T)) * L->ErrM * 50.f;
		L->Sure = 0.85f;
		L->Want = 1.f;
		L->Time = Time;
	}
	// The own group will not come back here soon.
	AddDanger(H, C.P, 170.f, 1.2f);
	for (FDinoHerd& O : Herds)
	{
		if (O.Index != H.Index && O.Sp->Predator <= 0.f && FVector2f::Distance(O.Centroid, C.P) < 25000.f) AddDanger(O, C.P, 120.f, 0.6f);
	}
	Emit(bByHunter ? TEXT("death") : TEXT("kill"), A, By >= 0 ? Dino::ToString(Agents[By].Species) : TEXT("hunter"));
}
