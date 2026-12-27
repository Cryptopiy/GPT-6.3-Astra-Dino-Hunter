#include "DinoMind.h"

const TCHAR* DinoDoingName(EDinoDoing D)
{
	static const TCHAR* Names[] = { TEXT("idle"), TEXT("graze"), TEXT("stroll"), TEXT("travel"), TEXT("drink"), TEXT("rest"), TEXT("sleep"), TEXT("look_up"), TEXT("scratch"), TEXT("shove"), TEXT("eat"),
		TEXT("listen"), TEXT("test_wind"), TEXT("rear"), TEXT("freeze"), TEXT("slip"), TEXT("withdraw"),
		TEXT("face_off"), TEXT("paw"), TEXT("bluff"), TEXT("charge"), TEXT("recover"), TEXT("tail_guard"), TEXT("press"), TEXT("ring"), TEXT("bark"),
		TEXT("flee"), TEXT("look_back"), TEXT("follow"), TEXT("circle"), TEXT("stalk"), TEXT("rush"), TEXT("strike") };
	static_assert(UE_ARRAY_COUNT(Names) == (int32)EDinoDoing::Count);
	return (int32)D < UE_ARRAY_COUNT(Names) ? Names[(int32)D] : TEXT("?");
}

const TCHAR* DinoSenseName(EDinoSense S)
{
	static const TCHAR* Names[] = { TEXT("none"), TEXT("smell"), TEXT("hearing"), TEXT("sight"), TEXT("herd"), TEXT("pain") };
	return Names[(int32)S];
}

namespace
{
	float MindDist(const FVector2f& A, const FVector2f& B) { return FVector2f::Distance(A, B) * 0.01f; }
	FVector2f MindRot(const FVector2f& V, float Deg)
	{
		const float R = FMath::DegreesToRadians(Deg), C = FMath::Cos(R), S = FMath::Sin(R);
		return FVector2f(V.X * C - V.Y * S, V.X * S + V.Y * C);
	}
	float MindYaw(const FVector2f& V) { return FMath::RadiansToDegrees(FMath::Atan2(V.Y, V.X)); }
	FVector2f MindDir(float Yaw) { const float R = FMath::DegreesToRadians(Yaw); return FVector2f(FMath::Cos(R), FMath::Sin(R)); }
	/** True on average Rate times per second, for a think step of 0.3 s. */
	bool MindChance(FRandomStream& R, float Rate) { return R.FRand() < Rate * 0.3f; }
	bool IsWaryDoing(EDinoDoing D) { return D >= EDinoDoing::Listen && D <= EDinoDoing::Withdraw; }
	bool IsReactionDoing(EDinoDoing D) { return D >= EDinoDoing::Slip; }

	struct FMindPick
	{
		TArray<TPair<EDinoDoing, float>, TInlineAllocator<10>> L;
		void Add(EDinoDoing D, float W) { if (W > 0.f) L.Emplace(D, W * W); }
		EDinoDoing Roll(FRandomStream& R, EDinoDoing None) const
		{
			float S = 0.f;
			for (const auto& P : L) S += P.Value;
			float X = R.FRand() * S;
			for (const auto& P : L) { X -= P.Value; if (X <= 0.f) return P.Key; }
			return L.Num() ? L.Last().Key : None;
		}
	};
}

// ---------------------------------------------------------------- senses

void FDinoSim::Sense(FDinoAgent& A, float Dt)
{
	float Att = 0.85f;
	switch (A.Do)
	{
	case EDinoDoing::Graze: case EDinoDoing::Drink: case EDinoDoing::Eat: Att = 0.38f; break;
	case EDinoDoing::Sleep: Att = 0.10f; break;
	case EDinoDoing::Rest: Att = 0.6f; break;
	case EDinoDoing::LookUp: Att = 1.2f; break;
	case EDinoDoing::Listen: case EDinoDoing::TestWind: case EDinoDoing::Freeze: case EDinoDoing::Rear: case EDinoDoing::LookBack: case EDinoDoing::FaceOff: Att = 1.5f; break;
	case EDinoDoing::Flee: case EDinoDoing::Shove: Att = 0.55f; break;
	default: break;
	}
	const FDinoHerd& H = Herds[A.Herd];
	if (H.Sentinel == A.Index && A.Do != EDinoDoing::Sleep) Att *= 1.3f;
	Att *= 1.f + 0.4f * FMath::Min(A.Alarm, 1.f);
	for (FDinoPercept& P : A.Seen)
	{
		if (Time - P.Time < 2.5) continue;
		// What was seen clearly is remembered longer than a rustle.
		const float Half = A.Sp->CalmSec * (Time - P.SeenTime < 120.0 ? 1.6f : 0.7f);
		P.Sure *= FMath::Exp(-0.693f * Dt / Half);
		P.ErrM = FMath::Min(P.ErrM + 0.5f * Dt, 90.f);
	}
	if (Man.bPresent && Man.bAlive) SenseMan(A, Dt, Att);
	SensePredators(A, Dt, Att);
	if (A.Sp->Predator > 0.f && (StepNo + A.Index) % 9 == 0) SensePrey(A, Dt * 3.f);

	// The forest makes noises of its own: a branch in the wind, a falling cone. Nervous animals take them seriously.
	const float Rate = A.Sp->Nervous * (0.6f + 0.8f * A.Traits.Caution) * (1.f + 0.08f * Air.Wind) * (H.Members.Num() > 1 ? 0.5f : 1.f);
	if (A.Do != EDinoDoing::Sleep && A.Rng.FRand() < Rate * Dt * HoursPerSec)
	{
		FDinoPercept& P = A.Seen[1];
		P.Kind = EDinoThreat::Something;
		P.Agent = -1;
		P.Sure = FMath::Max(P.Sure, A.Rng.FRandRange(0.35f, 0.75f));
		P.At = A.Pos2() + MindDir(A.Rng.FRandRange(-180.f, 180.f)) * A.Rng.FRandRange(15.f, 60.f) * 100.f;
		P.ErrM = 25.f;
		P.Time = Time;
		P.Sense = EDinoSense::Hearing;
	}
}

void FDinoSim::SenseMan(FDinoAgent& A, float Dt, float Att)
{
	const FVector2f M((float)Man.Feet.X, (float)Man.Feet.Y), Me = A.Pos2();
	const float D = MindDist(M, Me);
	if (D > 1400.f) return;
	FDinoPercept& P = A.Seen[0];
	P.Kind = EDinoThreat::Hunter;

	FDinoSeen T;
	T.Feet = Man.Feet;
	T.HeightM = Man.HeightCm * 0.01f;
	T.SpeedMS = (float)Man.Velocity.Size2D() * 0.01f;
	T.Exposure = Man.Exposure;
	T.bLight = Man.bTorch;
	const float HeadYaw = (float)A.Body.HeadDir.Rotation().Yaw;
	float V = A.Do == EDinoDoing::Sleep ? 0.f : DinoSense::See(*A.Sp, A.Body.EyePos, HeadYaw, T, Air, false);
	if (V > 0.02f)
	{
		if (Time >= P.NextLine)
		{
			P.Block = FDinoWorldMap::Get().SightBlock(A.Body.EyePos, Man.Feet + FVector(0, 0, Man.HeightCm * 0.62f));
			P.NextLine = Time + A.Rng.FRandRange(0.45f, 0.9f);
		}
		V *= 1.f - P.Block;
	}
	if (V > 0.06f)
	{
		const float Cap = 0.45f + 1.3f * V;
		if (P.Sure < Cap) P.Sure = FMath::Min(Cap, P.Sure + Dt * Att * (0.35f + 0.6f * A.Traits.Caution) * V * MIND_TUNE("SeeGain", 1.05f));
		P.At = M;
		P.ErrM = 2.f + D * 0.05f * (1.f - V);
		P.Time = Time;
		P.SeenTime = Time;
		P.Sense = EDinoSense::Sight;
	}
	const float C = DinoSense::Scent(Me, M, 1.f, 0, Air), Th = DinoSense::ScentThreshold(*A.Sp);
	if (C > Th)
	{
		const float X = FMath::Min(C / Th, 6.f);
		const float Cap = 0.38f + 0.2f * X;
		if (P.Sure < Cap) P.Sure = FMath::Min(Cap, P.Sure + Dt * MIND_TUNE("SmellGain", 0.15f) * FMath::Max(Att, 0.35f) * FMath::Pow(X, 0.6f) * (0.7f + 0.6f * A.Traits.Caution));
		P.Time = Time;
		if (Time - P.SeenTime > 5.0)
		{
			// The nose knows the direction of the wind, the distance is a guess.
			const float G = FMath::Clamp(D * P.Guess, 8.f, 400.f);
			const FVector2f Up = Air.Wind > 0.4f ? MindRot(-Air.WindDir, 14.f * (P.Guess - 1.f)) : (M - Me).GetSafeNormal();
			P.At = FMath::Lerp(P.At, Me + Up * G * 100.f, P.Sense == EDinoSense::Smell ? 0.15f : 1.f);
			P.ErrM = G * 0.45f;
			P.Sense = EDinoSense::Smell;
		}
	}
}

void FDinoSim::SensePredators(FDinoAgent& A, float Dt, float Att)
{
	const FVector2f Me = A.Pos2();
	for (const FDinoAgent& X : Agents)
	{
		if (X.bDead || X.Sp->Predator <= 0.f || X.Herd == A.Herd || X.Species == A.Species) continue;
		const bool bBig = X.Traits.MassKg > 1000.f;
		if (!bBig && A.Traits.MassKg > 900.f && !A.Young()) continue;     // a small hunter does not impress a giant
		if (A.Species == EDinoSpecies::TRex) continue;
		const float D = MindDist(Me, X.Pos2());
		if (D > 700.f) continue;
		int32 Slot = 2;
		if (A.Seen[3].Agent == X.Index || (A.Seen[2].Agent != X.Index && A.Seen[3].Sure < A.Seen[2].Sure)) Slot = 3;
		FDinoPercept& P = A.Seen[Slot];
		const bool bSame = P.Agent == X.Index;
		FDinoSeen T;
		T.Feet = X.Body.Pos;
		T.HeightM = X.Sp->HipM * X.Traits.Scale * (X.bLying ? 0.5f : 1.15f);
		T.WidthM = X.Sp->LengthM * X.Traits.Scale * 0.22f;
		T.SpeedMS = X.Body.SpeedMS;
		T.Exposure = X.Do == EDinoDoing::Freeze || X.Do == EDinoDoing::Slip ? 0.5f : 1.f;
		float V = A.Do == EDinoDoing::Sleep ? 0.f : DinoSense::See(*A.Sp, A.Body.EyePos, (float)A.Body.HeadDir.Rotation().Yaw, T, Air, false);
		if (V > 0.02f)
		{
			if (!bSame || Time >= P.NextLine)
			{
				const float B = FDinoWorldMap::Get().SightBlock(A.Body.EyePos, X.Body.Pos + FVector(0, 0, T.HeightM * 85.f));
				if (bSame) { P.Block = B; P.NextLine = Time + A.Rng.FRandRange(0.5f, 1.f); }
				V *= 1.f - B;
			}
			else V *= 1.f - P.Block;
		}
		float Gain = V > 0.06f ? Dt * Att * V * 1.1f : 0.f, Cap = 0.45f + 1.3f * V;
		EDinoSense S = EDinoSense::Sight;
		const float C = DinoSense::Scent(Me, X.Pos2(), bBig ? 1.6f : 0.6f, X.Id, Air) / DinoSense::ScentThreshold(*A.Sp);
		if (Gain <= 0.f && C > 1.f) { Gain = Dt * 0.13f * FMath::Min(C, 4.f) * FMath::Max(Att, 0.3f); Cap = 0.35f + 0.13f * FMath::Min(C, 4.f); S = EDinoSense::Smell; }
		if (Gain <= 0.f && bBig && X.Body.SpeedMS > 0.4f && (StepNo + A.Index) % 9 == 0)
		{
			FDinoNoise N;
			N.Kind = EDinoNoise::Step;
			N.Species = X.Species;
			N.Pos = X.Body.Pos;
			N.RadiusM = 28.f + 26.f * X.Body.SpeedMS;
			const float L = DinoSense::Hear(*A.Sp, A.Body.EyePos, N, Air);
			if (L > 0.f) { Gain = 0.13f * L * FMath::Max(Att, 0.45f); Cap = 0.75f; S = EDinoSense::Hearing; }
		}
		if (Gain <= 0.f) continue;
		if (!bSame) { const float Keep = P.Guess; P = FDinoPercept(); P.Guess = Keep; P.Agent = X.Index; P.Kind = EDinoThreat::Predator; }
		if (P.Sure < Cap) P.Sure = FMath::Min(Cap, P.Sure + Gain);
		P.Time = Time;
		if (S == EDinoSense::Sight) { P.At = X.Pos2(); P.ErrM = 2.f; P.SeenTime = Time; }
		else if (Time - P.SeenTime > 5.0)
		{
			const float G = D * P.Guess;
			const FVector2f Dir = S == EDinoSense::Smell && Air.Wind > 0.4f ? -Air.WindDir : MindRot((X.Pos2() - Me).GetSafeNormal(), 25.f * (P.Guess - 1.f));
			P.At = Me + Dir * G * 100.f;
			P.ErrM = G * 0.4f;
		}
		P.Sense = S;
	}
}

float FDinoSim::PreyAppeal(const FDinoAgent& A, const FDinoHerd& H) const
{
	static const float Big[] = { 0.42f, 0.85f, 0.f, 0.12f, 0.4f, 0.14f, 0.34f }, Small[] = { 0.f, 0.06f, 0.f, 0.f, 0.34f, 0.f, 0.42f };
	const bool bBig = A.Traits.MassKg > 1000.f;
	float K = (bBig ? Big : Small)[(int32)H.Species];
	for (int32 i : H.Members)
	{
		const FDinoAgent& B = Agents[i];
		if (B.Young()) K += 0.05f;
		if (B.Leg > 0.2f || B.Blood < 0.7f) K += 0.3f;
	}
	return FMath::Min(K, 1.2f);
}

void FDinoSim::SensePrey(FDinoAgent& A, float Dt)
{
	const FVector2f Me = A.Pos2();
	const float Th = DinoSense::ScentThreshold(*A.Sp);
	auto Note = [&](FDinoLead::EKind Kind, int32 Id, const FVector2f& At, float Err, float Gain, float Cap, float Want)
	{
		FDinoLead* L = nullptr;
		for (FDinoLead& X : A.Leads) if (X.Kind == Kind && X.Id == Id) L = &X;
		if (!L)
		{
			L = &A.Leads[0];
			for (FDinoLead& X : A.Leads) if (X.Kind == FDinoLead::None || X.Sure * X.Want < L->Sure * L->Want) { L = &X; if (X.Kind == FDinoLead::None) break; }
			if (L->Kind != FDinoLead::None && L->Sure * L->Want > Gain * Want) return;
			*L = FDinoLead();
			L->Kind = Kind; L->Id = Id;
		}
		if (Err <= L->ErrM || Time - L->Time > 8.0) { L->At = At; L->ErrM = Err; }
		L->Sure = FMath::Max(L->Sure, FMath::Min(Cap, L->Sure + Gain));
		L->Want = Want;
		L->Time = Time;
	};
	for (FDinoLead& L : A.Leads)
	{
		if (L.Kind == FDinoLead::None) continue;
		if (Time - L.Time > 3.0) L.Sure *= FMath::Exp(-Dt / (L.Kind == FDinoLead::Carcass ? 900.f : L.Kind == FDinoLead::ShotPlace ? 520.f : 150.f));
		if (L.Sure < 0.05f) L = FDinoLead();
	}
	const bool bAsleep = A.Do == EDinoDoing::Sleep;
	for (const FDinoHerd& H : Herds)
	{
		if (!H.Members.Num() || H.Sp->Predator > 0.f) continue;
		const float Want = PreyAppeal(A, H);
		const float DC = MindDist(H.Centroid, Me);
		if (Want <= 0.01f || DC > 1300.f) continue;
		int32 Near = H.Members[0];
		float Best = 1e9f;
		for (int32 i : H.Members) { const float D = MindDist(Agents[i].Pos2(), Me); if (D < Best) { Best = D; Near = i; } }
		const FDinoAgent& B = Agents[Near];
		FDinoSeen T;
		T.Feet = B.Body.Pos;
		T.HeightM = B.Sp->HipM * B.Traits.Scale * 1.1f;
		T.WidthM = B.Sp->LengthM * B.Traits.Scale * 0.3f;
		T.SpeedMS = FMath::Max(B.Body.SpeedMS, 0.4f);
		const float V = bAsleep ? 0.f : DinoSense::See(*A.Sp, A.Body.EyePos, (float)A.Body.HeadDir.Rotation().Yaw, T, Air, true);
		if (V > 0.08f) { Note(FDinoLead::Prey, H.Index, B.Pos2(), 3.f, 0.5f * V, 1.f, Want); continue; }
		const float C = DinoSense::Scent(Me, H.Centroid, 0.9f + 0.18f * H.Members.Num(), H.Id, Air) / Th;
		if (C > 1.f)
		{
			const float G = DC * A.Seen[2].Guess;
			Note(FDinoLead::Prey, H.Index, Me - Air.WindDir * G * 100.f, G * 0.5f, 0.1f * FMath::Min(C, 4.f), 0.35f + 0.12f * FMath::Min(C, 4.f), Want);
		}
		// Fresh tracks: where they were, and which way they went.
		if (bAsleep || A.Sp->Smell < 0.3f) continue;
		for (int32 i = H.Trail.Num() - 1; i >= 0; i -= 2)
		{
			if (FVector2f::DistSquared(H.Trail[i], Me) > FMath::Square(900.f)) continue;
			Note(FDinoLead::Prey, H.Index, H.Trail[FMath::Min(i + 12, H.Trail.Num() - 1)], 12.f, 0.25f, 0.3f + 0.35f * A.Sp->Smell * (1.f - 0.7f * Air.Rain), Want);
			break;
		}
	}
	for (const FDinoCarcass& C : Carcasses)
	{
		if (C.Meat <= 0.02f) continue;
		const float D = MindDist(C.P, Me);
		// Fresh blood carries far, and it becomes stronger with the hours.
		const float Q = FMath::Clamp(1.6f + (float)(Time - C.Time) / 260.f, 1.6f, 6.f) * FMath::Clamp(FMath::Pow(C.MassKg / 1500.f, 0.3f), 0.5f, 1.6f);
		const float S = DinoSense::Scent(Me, C.P, Q, (uint32)C.Id, Air) / Th;
		if (S > 1.f || D < 12.f)
		{
			const float G = D < 60.f ? D : D * A.Seen[1].Guess;
			const FVector2f At = D < 60.f ? C.P : Me - Air.WindDir * G * 100.f;
			Note(FDinoLead::Carcass, C.Id, At, D < 60.f ? 2.f : G * 0.4f, 0.16f * FMath::Min(S, 4.f), D < 60.f ? 1.2f : 0.4f + 0.2f * FMath::Min(S, 4.f), 1.f);
		}
	}
	// Crossing the track of the hunter: old or washed steps smell of nothing.
	if (!bAsleep && Crumbs.Num() > 3 && A.Seen[0].Sure < 0.4f)
	{
		for (int32 i = Crumbs.Num() - 1; i >= 0; i -= 2)
		{
			if (FVector2f::DistSquared(Crumbs[i].P, Me) < FMath::Square(700.f))
			{
				const float Fresh = 1.f - (float)(Time - Crumbs[i].Time) / 1500.f;
				if (Fresh * A.Sp->Smell > 0.15f)
				{
					Note(FDinoLead::Man, 0, Crumbs[i].P, 3.f, 0.3f, 0.35f + 0.5f * Fresh * A.Sp->Smell, 0.5f);
				}
				break;
			}
		}
	}
}

void FDinoSim::Heard(FDinoAgent& A, const FDinoNoise& N, float Loud)
{
	const FVector2f At((float)N.Pos.X, (float)N.Pos.Y), Me = A.Pos2();
	const float D = MindDist(At, Me);
	FDinoHerd& H = Herds[A.Herd];
	const bool bAsleep = A.Do == EDinoDoing::Sleep;
	if (N.Kind == EDinoNoise::Thunder)
	{
		// Thunder belongs to the weather; only a close strike makes the young jump.
		if (Loud > 0.75f && (A.Young() || A.Rng.FRand() < 0.2f)) A.Excite = FMath::Max(A.Excite, 0.3f * Loud);
		return;
	}
	if (N.Kind == EDinoNoise::Shot)
	{
		float Startle = FMath::Exp(-D / MIND_TUNE("StartleM", 380.f)) / (1.f + 0.5f * DinoSense::Masking(Me, Air));
		Startle *= (1.25f - 0.5f * A.Traits.Boldness) * A.Rng.FRandRange(0.75f, 1.25f) * (0.8f + 0.5f * A.ManFear);
		// A hungry, bold tyrannosaur that has learned nothing about rifles takes a distant shot for a call to the table.
		if (A.Species == EDinoSpecies::TRex && D > 80.f) Startle *= 1.f - 0.65f * A.Hunger * A.Traits.Boldness * (1.f - A.ManFear);
		FDinoPercept& P = A.Seen[0];
		// Echo and the crack of the bullet deceive: sometimes the shot seems to come from the wrong side.
		const float Err = A.Rng.FRand() < 0.28f ? A.Rng.FRandRange(60.f, 160.f) * (A.Rng.FRand() < 0.5f ? -1.f : 1.f) : A.Rng.FRandRange(-22.f, 22.f);
		if (Time - P.SeenTime > 6.0)
		{
			P.At = Me + MindRot((At - Me).GetSafeNormal(), Err) * FMath::Clamp(D * P.Guess, 10.f, 600.f) * 100.f;
			P.ErrM = FMath::Clamp(D * 0.35f, 10.f, 120.f);
			P.Sense = EDinoSense::Hearing;
		}
		P.Sure = FMath::Max(P.Sure, FMath::Clamp(0.3f + Startle, 0.f, 1.f));
		P.Time = Time;
		A.Excite = FMath::Max(A.Excite, Startle * MIND_TUNE("StartleK", 1.75f));
		if (Startle > 0.2f) { A.ShotTime = Time; A.ManFear = FMath::Min(1.f, A.ManFear + 0.25f * Startle); }
		AddDanger(H, At, 190.f, FMath::Clamp(Startle * 1.6f, 0.f, 1.f));
		if (A.Sp->Predator > 0.f && Startle < 0.6f && A.Rng.FRand() < A.Sp->ShotCuriosity * (0.45f + 1.2f * A.Hunger) * (1.f - 0.6f * A.ManFear))
		{
			FDinoLead& L = A.Leads[3];
			if (L.Kind == FDinoLead::None || L.Sure * L.Want < 0.3f) { L = FDinoLead(); L.Kind = FDinoLead::ShotPlace; L.At = At; L.ErrM = 40.f; L.Sure = 0.85f; L.Want = 0.75f; L.Time = Time; }
		}
		return;
	}
	float Gain = 0.f, Cap = 0.72f;
	switch (N.Kind)
	{
	case EDinoNoise::Step: Gain = MIND_TUNE("StepGain", 0.10f); break;
	case EDinoNoise::Brush: Gain = MIND_TUNE("BrushGain", 0.14f); break;
	case EDinoNoise::Splash: Gain = 0.08f; Cap = 0.55f; break;
	case EDinoNoise::Bolt: Gain = 0.30f; Cap = 0.85f; break;
	case EDinoNoise::Impact: Gain = 0.45f; break;
	case EDinoNoise::Voice: Gain = 0.45f; Cap = 1.f; break;
	case EDinoNoise::Fall: Gain = 0.35f; break;
	default: return;
	}
	if (N.Species != EDinoSpecies::None) return;      // animals hear each other through Tell and SensePredators
	const float Att = bAsleep ? 0.45f : A.Do == EDinoDoing::Graze || A.Do == EDinoDoing::Drink ? 0.7f : 1.f + 0.4f * A.Alarm;
	FDinoPercept& P = A.Seen[A.Seen[0].Sure > 0.4f ? 0 : 1];
	const float X = Gain * FMath::Pow(Loud, 0.7f) * Att * (0.6f + 0.8f * A.Traits.Caution);
	if (P.Sure < Cap) P.Sure = FMath::Min(Cap, P.Sure + X);
	P.Time = Time;
	if (Time - P.SeenTime > 3.0)
	{
		const FVector2f Est = Me + MindRot((At - Me).GetSafeNormal(), A.Rng.FRandRange(-1.f, 1.f) * (8.f + 22.f * (1.f - Loud))) * D * P.Guess * 100.f;
		P.At = P.Sense == EDinoSense::Hearing && P.Sure > 0.2f ? FMath::Lerp(P.At, Est, 0.35f) : Est;
		P.ErrM = FMath::Clamp(D * 0.35f, 4.f, 60.f);
		P.Sense = EDinoSense::Hearing;
		P.Kind = &P == &A.Seen[0] ? EDinoThreat::Hunter : EDinoThreat::Something;
		P.Agent = -1;
	}
	if (bAsleep && P.Sure > 0.3f) { A.Excite = FMath::Max(A.Excite, 0.45f); }
}

// ---------------------------------------------------------------- feelings

void FDinoSim::Feel(FDinoAgent& A, float Dt)
{
	const FDinoHerd& H = Herds[A.Herd];
	const FVector2f Me = A.Pos2();
	bool bYoung = false;
	for (int32 i : H.Members) bYoung |= Agents[i].Young();
	float Most = 0.f;
	A.Focus = -1;
	for (int32 k = 0; k < 4; ++k)
	{
		const FDinoPercept& P = A.Seen[k];
		if (P.Sure < 0.06f) continue;
		float FL = A.Sp->FlightM * (1.25f - 0.6f * A.Traits.Boldness) * (1.f + 0.5f * A.Pain) * (bYoung && !A.Young() ? 1.15f : 1.f);
		if (P.Kind == EDinoThreat::Hunter)
		{
			FL *= 1.f + 1.1f * A.ManFear;
			if (Time - A.ShotTime < 150.0) FL *= 1.5f;
		}
		else if (P.Kind == EDinoThreat::Predator && P.Agent >= 0)
		{
			const FDinoAgent& X = Agents[P.Agent];
			FL *= X.Traits.MassKg > 1000.f ? 1.35f : 0.5f;
			const bool bSees = Time - P.SeenTime < 4.0;
			if (bSees && (X.Do == EDinoDoing::Rest || X.Do == EDinoDoing::Sleep || X.Do == EDinoDoing::Eat)) FL *= 0.5f;
			if (bSees && X.Do == EDinoDoing::Rush) FL *= 2.2f;
		}
		else FL *= 0.75f;
		const float D = FMath::Max(3.f, MindDist(P.At, Me) - P.ErrM * 0.2f);
		const float Th = FMath::Min(P.Sure, 1.2f) * FMath::Clamp(FMath::Pow(FL / D, 0.8f), 0.12f, 1.5f);
		if (Th > Most) { Most = Th; A.Focus = k; }
	}
	A.Excite = FMath::Max(0.f, A.Excite - Dt * MIND_TUNE("ExciteFade", 0.10f));
	const float Want = FMath::Max(Most, A.Excite);
	if (Want > A.Alarm) A.Alarm = FMath::Min(Want, A.Alarm + Dt * 1.8f * (0.5f + 0.7f * A.Traits.Caution));
	else A.Alarm = FMath::Max(Want, A.Alarm - Dt / (A.Sp->CalmSec * MIND_TUNE("CalmK", 0.35f)));

	static const float Up[] = { MIND_TUNE("Level1", 0.17f), MIND_TUNE("Level2", 0.44f), MIND_TUNE("Level3", 0.80f) };
	int32 L = A.Level;
	while (L < 3 && A.Alarm > Up[L]) ++L;
	while (L > 0 && A.Alarm < Up[L - 1] * 0.62f) --L;
	if (L == A.Level) return;
	const bool bRise = L > A.Level;
	A.Level = L;
	A.LevelTime = Time;
	if (L == 0) A.Wary = 0;
	if (!bRise) return;
	FDinoHerd& HH = Herds[A.Herd];
	const float FocusD = A.Focus >= 0 ? MindDist(A.Seen[A.Focus].At, Me) : 0.f;
	if (L == 2) Tell(A, 0, MIND_TUNE("TellAlert", 0.42f));
	if (L == 3)
	{
		const TCHAR* Why = A.Focus >= 0 ? DinoSenseName(A.Seen[A.Focus].Sense) : TEXT("herd");
		if (Time - HH.LastAlarm > 20.0) Emit(TEXT("alarm"), A, FString::Printf(TEXT("%s:%s"), Why, A.Focus < 0 ? TEXT("herd") : A.Seen[A.Focus].Kind == EDinoThreat::Hunter ? TEXT("hunter") : A.Seen[A.Focus].Kind == EDinoThreat::Predator ? TEXT("predator") : TEXT("something")), FocusD);
		HH.LastAlarm = Time;
		Tell(A, 0, MIND_TUNE("TellAlarm", 0.62f));
		if (A.Focus >= 0) AddDanger(HH, A.Seen[A.Focus].At, 110.f, 0.45f);
	}
}

void FDinoSim::Tell(FDinoAgent& A, int32 Kind, float Strength)
{
	const FDinoPercept* F = A.Focus >= 0 ? &A.Seen[A.Focus] : nullptr;
	const FVector2f Me = A.Pos2();
	for (FDinoAgent& B : Agents)
	{
		if (B.bDead || B.Index == A.Index || B.Sp->Predator != A.Sp->Predator) continue;
		const bool bOwn = B.Herd == A.Herd, bKin = B.Species == A.Species;
		const float D = MindDist(B.Pos2(), Me);
		const float Range = Kind == 1 ? (bKin ? 420.f : 240.f) / (1.f + DinoSense::Masking(B.Pos2(), Air)) : (bOwn ? 80.f : 45.f);
		if (D > Range) continue;
		float S = Strength * (bOwn ? 1.f : bKin ? 0.7f : 0.42f) * (1.f - 0.4f * D / Range);
		if (B.Mother == A.Index) S *= 1.4f;                              // the young trust the mother
		if (!bOwn && Kind == 0) S *= 0.8f;
		const float Notice = B.Do == EDinoDoing::Sleep ? 1.8f : B.Do == EDinoDoing::Graze ? 0.8f : 0.35f;
		const float Delay = 0.15f + D / 340.f + B.Rng.FRandRange(0.1f, 1.7f) * Notice * (1.35f - B.Traits.Caution) * (B.Young() ? 0.55f : 1.f);
		const FVector2f At = F ? F->At + FVector2f(B.Rng.FRandRange(-1.f, 1.f), B.Rng.FRandRange(-1.f, 1.f)) * (F->ErrM * 60.f + D * 20.f) : Me;
		Signals.Add({ Time + Delay, B.Index, A.Index, Kind, S, At, F ? F->Kind : EDinoThreat::Something, F ? F->Agent : -1 });
	}
}

void FDinoSim::Voice(FDinoAgent& A, bool bAlarm, float RadiusM)
{
	Voices.Add({ A.Index, bAlarm, RadiusM });
	Emit(bAlarm ? TEXT("alarm_call") : TEXT("call"), A);
	A.bCalled = true;
	if (bAlarm) Tell(A, 1, 0.95f);
	else A.CallTill = Time + 2.8;
}

// ---------------------------------------------------------------- decisions

void FDinoSim::Begin(FDinoAgent& A, EDinoDoing Do, float Seconds)
{
	A.Do = Do;
	A.DoStart = Time;
	A.DoEnd = Time + Seconds;
	A.DoStep = 0;
	A.Origin = A.Pos2();
	A.Moved = 0.f;
	A.bCalled = A.bStruck = false;
	++A.PathTicket;
	A.Path.Reset();
	A.PathTime = -100.0;
	++A.Reactions[(int32)Do];
}

FVector2f FDinoSim::TargetPos(const FDinoAgent& A) const { return A.Target >= 0 ? Agents[A.Target].Pos2() : A.Seen[0].At; }

FVector2f FDinoSim::TargetVel(const FDinoAgent& A) const
{
	const FVector V = A.Target >= 0 ? Agents[A.Target].Body.Velocity : Time - A.Seen[0].SeenTime < 1.0 ? Man.Velocity : FVector::ZeroVector;
	return FVector2f((float)V.X, (float)V.Y);
}

void FDinoSim::StartFlee(FDinoAgent& A, FDinoHerd& H, const FVector2f& From, float WantM, float SpeedK, EDinoDoing Do)
{
	const FDinoNav& Nav = FDinoNav::Get();
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const FVector2f Me = A.Pos2();
	FVector2f Away = (Me - From).GetSafeNormal();
	if (Away.IsNearlyZero()) Away = MindDir(A.Rng.FRandRange(-180.f, 180.f));
	Begin(A, Do, 60.f);
	const bool bFollow = H.Members.Num() > 1 && Time - H.FleeTime < 9.0 && H.FleeBy != A.Index;
	const float H0 = Map.Height(Me.X, Me.Y);
	float Best = -UE_BIG_NUMBER;
	FVector2f Goal = Me + Away * WantM * 100.f;
	for (int32 k = 0; k < 18; ++k)
	{
		const float Off = (k - 8.5f) * 15.f + A.Rng.FRandRange(-7.f, 7.f);
		const float R = WantM * A.Rng.FRandRange(0.75f, 1.2f);
		const FVector2f D = MindRot(Away, Off), P = Me + D * R * 100.f;
		if (!Nav.CanStand(A.Species, P)) continue;
		float S = 1.1f * FMath::Cos(FMath::DegreesToRadians(Off)) + A.Rng.FRand() * 0.45f;
		// Every species has its own idea of safety.
		S += A.Sp->LikeHigh * FMath::Clamp((Map.Height(P.X, P.Y) - H0) / (R * 25.f), -1.f, 1.f);
		S += 0.5f * A.Sp->LikeCover * (Map.Canopy(P.X, P.Y) - 0.4f);
		if (A.Species == EDinoSpecies::Gallimimus)
		{
			// Speed is its safety: it keeps to open ground all the way and shuns the edge of the forest.
			float Wood = 0.f;
			for (float U : { 0.15f, 0.35f, 0.6f, 0.85f }) { const FVector2f X = Me + D * R * 100.f * U; Wood += Map.Canopy(X.X, X.Y); }
			S -= 0.55f * Wood;
		}
		const FVector2f Mid = Me + D * R * 45.f;
		if (!Nav.CanStand(A.Species, Mid)) S -= 0.5f;
		if (bFollow) S += 1.5f * FVector2f::DotProduct(D, (H.FleeGoal - Me).GetSafeNormal()) * (A.Traits.Boldness > 0.75f ? 0.4f : 1.f);
		for (const FDinoDanger& X : H.Dangers) if (MindDist(X.P, P) < X.RadiusM) S -= 0.5f * X.Strength;
		if (S > Best) { Best = S; Goal = P; }
	}
	if (!bFollow)
	{
		H.FleeGoal = Goal;
		H.FleeTime = Time;
		H.FleeBy = A.Index;
		// A running flock bends its way into an arc.
		H.FleeCurve = (A.Species == EDinoSpecies::Gallimimus ? A.Rng.FRandRange(22.f, 55.f) : A.Rng.FRandRange(0.f, 25.f)) * (A.Rng.FRand() < 0.5f ? -1.f : 1.f);
		Emit(DinoDoingName(Do), A, FString::FromInt(H.Members.Num()), WantM);
	}
	A.Goal = Goal;
	A.Pace = FMath::Clamp(SpeedK, 0.2f, 1.f);
	H.CalmAgain = FMath::Max(H.CalmAgain, Time + H.Rng.FRandRange(35.f, 110.f));
	H.bTravel = false;
	H.Path.Reset();
	H.Place = H.FleeGoal;
	H.Activity = EDinoActivity::Regroup;
	H.ActivityStart = Time;
	H.NextDecide = H.CalmAgain;
}

void FDinoSim::StartCharge(FDinoAgent& A, const FVector2f& To, bool bBluff)
{
	Begin(A, bBluff ? EDinoDoing::Bluff : EDinoDoing::Charge, 12.f);
	const FVector2f D = To - A.Pos2();
	const float L = D.Size() * 0.01f;
	// A straight line toward the place where it believes the enemy to be.
	A.Heading = D.GetSafeNormal();
	A.Goal = A.Pos2() + A.Heading * (bBluff ? FMath::Clamp(L - A.Rng.FRandRange(9.f, 17.f), 4.f, 30.f) : L + A.Rng.FRandRange(12.f, 24.f)) * 100.f;
	Emit(bBluff ? TEXT("bluff") : TEXT("charge"), A, FString(), L);
	if (!bBluff) Tell(A, 0, 0.8f);
}

void FDinoSim::StartRush(FDinoAgent& A, int32 Target)
{
	A.Target = Target;
	Begin(A, EDinoDoing::Rush, A.Sp->SprintSec * A.Rng.FRandRange(0.9f, 1.4f));
	A.Target = Target;
	Emit(TEXT("chase"), A, Target >= 0 ? Dino::ToString(Agents[Target].Species) : TEXT("hunter"), MindDist(TargetPos(A), A.Pos2()));
}

bool FDinoSim::FindCover(FDinoAgent& A, const FVector2f& From, float RadiusM, FVector2f& Out)
{
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const FVector2f Me = A.Pos2();
	float Best = -UE_BIG_NUMBER;
	const float D0 = MindDist(From, Me);
	for (int32 k = 0; k < 16; ++k)
	{
		const FVector2f P = Me + MindDir(A.Rng.FRandRange(-180.f, 180.f)) * RadiusM * A.Rng.FRandRange(0.3f, 1.f) * 100.f;
		if (!FDinoNav::Get().CanStand(A.Species, P)) continue;
		const float D = MindDist(P, From);
		if (D < 14.f) continue;
		const float Hid = Map.SightBlock(FVector(From.X, From.Y, Map.Height(From.X, From.Y) + 165.f), FVector(P.X, P.Y, Map.Height(P.X, P.Y) + A.Sp->HipM * 60.f));
		const float S = 1.4f * Hid + 0.4f * FMath::Clamp((D - D0) / 30.f, -1.f, 0.6f) + 0.25f * A.Rng.FRand();
		if (S > Best) { Best = S; Out = P; }
	}
	return Best > 0.5f;
}

void FDinoSim::Think(FDinoAgent& A)
{
	FDinoHerd& H = Herds[A.Herd];
	const FVector2f Me = A.Pos2();
	const float D = A.Focus >= 0 ? MindDist(A.Seen[A.Focus].At, Me) : 1e6f;
	const float Reach = A.Sp->ReachM * A.Traits.Scale;
	const bool bOver = Time >= A.DoEnd;

	// 1. Things that run to their end.
	switch (A.Do)
	{
	case EDinoDoing::Strike:
		if (!A.Body.bActDone && !bOver) return;
		if (A.Species == EDinoSpecies::Ankylosaurus) { Begin(A, EDinoDoing::TailGuard, A.Rng.FRandRange(4.f, 10.f)); return; }
		if (A.Sp->Predator > 0.f)
		{
			// The prey may be down now: then the meal begins.
			const FDinoCarcass* C = Carcasses.FindByPredicate([&](const FDinoCarcass& X) { return A.Target >= 0 && X.AgentId == Agents[A.Target].Id; });
			if (C) { Begin(A, EDinoDoing::Eat, A.Rng.FRandRange(60.f, 160.f)); A.Goal = C->P; H.Activity = EDinoActivity::Carcass; H.ActivityStart = Time; return; }
			if (A.Breath > 0.15f && MindDist(TargetPos(A), Me) < 25.f && !(A.Target < 0 && ManHurt >= 1.f)) { StartRush(A, A.Target); return; }
		}
		Begin(A, EDinoDoing::Recover, A.Rng.FRandRange(2.5f, 5.f));
		return;
	case EDinoDoing::Charge:
	case EDinoDoing::Bluff:
		if (A.Species == EDinoSpecies::Ankylosaurus)
		{
			// The warning blow of the club.
			if ((!A.Body.bActDone || Time - A.DoStart < 0.6) && !bOver) return;
			Begin(A, EDinoDoing::TailGuard, A.Rng.FRandRange(3.f, 9.f));
			return;
		}
		if (A.Body.bBlocked && A.Body.SpeedMS < 1.f && Time - A.DoStart > 0.8)
		{
			Emit(TEXT("charge_stopped"), A, TEXT("tree"));
			Begin(A, EDinoDoing::Recover, A.Rng.FRandRange(4.f, 8.f));
			return;
		}
		if (MindDist(A.Goal, Me) < 2.5f || FVector2f::DotProduct(A.Goal - Me, A.Heading) < 0.f || bOver)
		{
			if (A.Do == EDinoDoing::Bluff) { Begin(A, EDinoDoing::FaceOff, A.Rng.FRandRange(3.f, 9.f)); A.DoStep = 1; }
			else { Emit(TEXT("charge_end"), A, A.bStruck ? TEXT("hit") : TEXT("miss")); Begin(A, EDinoDoing::Recover, A.Rng.FRandRange(2.f, 5.f)); }
		}
		return;
	case EDinoDoing::Recover:
		if (!bOver) return;
		break;
	case EDinoDoing::Rush:
	{
		const FVector2f T = TargetPos(A);
		const float R = MindDist(T, Me);
		const bool bGone = A.Target >= 0 ? Agents[A.Target].bDead : (!Man.bAlive || Time - A.Seen[0].Time > 6.0);
		if (R > 90.f || A.Breath < 0.08f || bOver || bGone)
		{
			Emit(TEXT("chase_failed"), A, A.Target >= 0 ? Dino::ToString(Agents[A.Target].Species) : TEXT("hunter"), A.Moved);
			for (FDinoLead& L : A.Leads) if (L.Kind == FDinoLead::Prey) L.Sure *= 0.3f;
			A.Bored = Time - 1.0;
			A.NextInterest = Time + A.Rng.FRandRange(60.f, 200.f);
			Begin(A, EDinoDoing::Recover, A.Rng.FRandRange(6.f, 14.f));
			return;
		}
		if (R < Reach + 0.8f + (A.Target >= 0 ? Agents[A.Target].Sp->RadiusM * 0.6f : 0.f))
		{
			Begin(A, EDinoDoing::Strike, 1.8f);
			A.Goal = T;
		}
		return;
	}
	case EDinoDoing::Flee:
	case EDinoDoing::Withdraw:
	{
		const bool bRun = A.Do == EDinoDoing::Flee;
		const bool bThere = MindDist(A.Goal, Me) < 8.f || (A.Path.IsValid() && A.Path.bPartial && A.Path.LeftM(Me) < 8.f);
		// Stops earlier when nothing follows, each one at its own distance.
		const float Enough = A.Sp->FleeM * (0.45f + 0.7f * A.Traits.Caution) * (bRun ? 1.f : 0.5f);
		const bool bTired = A.Breath < 0.12f && bRun;
		if (bThere || bOver || bTired || (A.Moved > Enough && D > A.Sp->FlightM * 1.2f && MindChance(A.Rng, 0.5f)))
		{
			if (D < A.Sp->FlightM * 0.8f && A.Level >= 3 && !bTired && (A.Species != EDinoSpecies::Ankylosaurus || A.Pain > 0.3f)) { StartFlee(A, H, A.Focus >= 0 ? A.Seen[A.Focus].At : A.Origin, A.Sp->FleeM * 0.7f, 0.9f, EDinoDoing::Flee); return; }
			A.Look = A.Focus >= 0 ? A.Seen[A.Focus].At : A.Origin;
			Begin(A, EDinoDoing::LookBack, A.Rng.FRandRange(4.f, 16.f));
			if (H.FleeBy == A.Index) Emit(TEXT("look_back"), A, FString(), MindDist(A.Look, Me));
		}
		// A calf does not lose its mother.
		if (A.Mother >= 0 && !Agents[A.Mother].bDead && Agents[A.Mother].Do == A.Do) A.Goal = FMath::Lerp(A.Goal, Agents[A.Mother].Goal, 0.3f);
		return;
	}
	default: break;
	}

	// 2. A strong alarm interrupts everything else.
	const bool bPredator = A.Sp->Predator > 0.f;
	const bool bStill = A.Do == EDinoDoing::Freeze && A.DoStep == 9 && !bOver && D > A.Sp->FlightM * 0.35f;   // freezing is its answer
	const bool bPressed = A.Do == EDinoDoing::LookBack && D < A.Sp->FlightM * 0.6f && Time - A.DoStart > 1.5;
	if (A.Level >= 3 && !bStill && (!IsReactionDoing(A.Do) || bOver || bPressed))
	{
		if (bPredator && A.Focus == 0 && ThinkHunter(A, H)) return;
		React(A, H);
		return;
	}

	// 3. Pressure while it stands its ground: chances per second, no fixed distances.
	if (A.Do == EDinoDoing::FaceOff || A.Do == EDinoDoing::Paw || A.Do == EDinoDoing::Ring)
	{
		const float Fight = A.Sp->FightM * (0.55f + 0.8f * A.Traits.Boldness);
		bool bCalf = false;
		for (int32 i : H.Members) bCalf |= Agents[i].Young() && MindDist(Agents[i].Pos2(), Me) < 40.f;
		const float Nearer = FMath::Clamp((A.LastD - D) / 2.f, -0.5f, 1.f);
		if (D < Fight && A.Focus >= 0)
		{
			const float Rate = (MIND_TUNE("ChargeBase", 0.10f) + MIND_TUNE("ChargeBold", 0.35f) * A.Traits.Boldness + (bCalf ? 0.12f : 0.f) + 0.5f * A.Pain) * FMath::Square(1.f - D / Fight) + 0.10f * FMath::Max(Nearer, 0.f) + (D < 11.f ? 0.8f : 0.f);
			if (MindChance(A.Rng, Rate * (A.DoStep > 0 ? 1.6f : 1.f)))
			{
				if (bPredator) { StartRush(A, A.Focus == 0 ? -1 : A.Seen[A.Focus].Agent); return; }
				if (A.Species == EDinoSpecies::Pachycephalosaurus || A.Species == EDinoSpecies::Triceratops) { StartCharge(A, A.Seen[A.Focus].At, D > 16.f && A.Rng.FRand() < 0.5f - 0.35f * A.Pain - 0.2f * A.DoStep); return; }
			}
		}
		A.LastD = D;
		if (!bOver && A.Level >= 2) return;
	}
	if (A.Do == EDinoDoing::TailGuard || A.Do == EDinoDoing::Press)
	{
		if (D < Reach + 1.5f && A.Focus >= 0 && MindChance(A.Rng, 1.2f)) { Begin(A, EDinoDoing::Strike, 1.8f); A.Goal = A.Seen[A.Focus].At; return; }
		if (A.Do == EDinoDoing::Press && D < A.Sp->FightM * 1.6f && MindChance(A.Rng, 0.4f)) { Begin(A, EDinoDoing::TailGuard, A.Rng.FRandRange(6.f, 18.f)); return; }
		if (!bOver) return;
	}
	if (bPredator && A.Level < 3 && ThinkHunter(A, H)) return;
	if (IsReactionDoing(A.Do) && !bOver) return;

	// 4. Something is not right.
	if (A.Level >= 2 && (bOver || !IsWaryDoing(A.Do))) { ThinkWary(A, H); return; }
	if (A.Level == 1 && (A.Do == EDinoDoing::Graze || A.Do == EDinoDoing::Idle || A.Do == EDinoDoing::Drink || A.Do == EDinoDoing::Stroll) && MindChance(A.Rng, 0.5f + A.Traits.Curiosity))
	{
		A.Look = A.Focus >= 0 ? A.Seen[A.Focus].At : Me + MindDir(A.Rng.FRandRange(-180.f, 180.f)) * 3000.f;
		Begin(A, EDinoDoing::LookUp, A.Rng.FRandRange(2.f, 7.f));
		return;
	}
	// 5. Ordinary life.
	const bool bFar = MindDist(H.Place, Me) > H.RadiusM * 1.5f + 10.f && !H.bTravel;
	const bool bCallAway = H.bTravel && A.Do != EDinoDoing::Travel && A.Do != EDinoDoing::LookUp && MindChance(A.Rng, A.Index == H.Leader ? 1.f : 0.22f);
	const bool bWake = A.Do == EDinoDoing::Sleep && H.Activity != EDinoActivity::Sleep && MindChance(A.Rng, 0.05f);
	if (bOver || bCallAway || bWake || (bFar && A.Do == EDinoDoing::Graze && MindChance(A.Rng, 0.1f))) ThinkCalm(A, H);
}

void FDinoSim::ThinkWary(FDinoAgent& A, FDinoHerd& H)
{
	const FVector2f Me = A.Pos2();
	const FDinoPercept* F = A.Focus >= 0 ? &A.Seen[A.Focus] : nullptr;
	A.Look = F ? F->At : Me + MindDir(A.Rng.FRandRange(-180.f, 180.f)) * 4000.f;
	const float D = F ? MindDist(F->At, Me) : 100.f;
	const float B = A.Traits.Boldness, C = A.Traits.Caution, Q = A.Traits.Curiosity;
	const bool bSeen = F && Time - F->SeenTime < 5.0;
	const int32 Before = A.Wary++;
	FMindPick P;
	P.Add(EDinoDoing::Listen, 1.f);
	P.Add(EDinoDoing::TestWind, 0.2f + 0.9f * FMath::Min(A.Sp->Smell, 1.f));
	P.Add(EDinoDoing::Freeze, 0.35f + 0.4f * C);
	if (Before > 1) P.Add(EDinoDoing::Withdraw, 0.25f + 0.6f * C + (bSeen ? 0.3f : 0.f) - 0.35f * B + 0.4f * A.ManFear);
	switch (A.Species)
	{
	case EDinoSpecies::Parasaurolophus: if (!A.Young() && !bSeen) P.Add(EDinoDoing::Rear, 0.55f + 0.5f * Q); break;
	case EDinoSpecies::Deinonychus: P.Add(EDinoDoing::Freeze, 0.9f); P.Add(EDinoDoing::Slip, 0.6f + 0.3f * C); break;
	case EDinoSpecies::Triceratops: if (D < 90.f) P.Add(EDinoDoing::FaceOff, 0.5f + 0.7f * B); break;
	case EDinoSpecies::Ankylosaurus: if (D < 60.f) P.Add(EDinoDoing::Press, 0.8f); break;
	case EDinoSpecies::Pachycephalosaurus: if (bSeen) P.Add(EDinoDoing::Bark, 0.5f); break;
	case EDinoSpecies::Gallimimus: P.Add(EDinoDoing::Listen, 0.5f); if (bSeen && Before > 0) P.Add(EDinoDoing::Bark, 0.35f); break;
	case EDinoSpecies::TRex: P.Add(EDinoDoing::TestWind, 1.2f); break;
	default: break;
	}
	const EDinoDoing Do = P.Roll(A.Rng, EDinoDoing::Listen);
	if (Do == EDinoDoing::Withdraw && F) { StartFlee(A, H, F->At, A.Rng.FRandRange(70.f, 170.f), A.Sp->BriskMS / A.Sp->RunMS * 1.1f, EDinoDoing::Withdraw); return; }
	if (Do == EDinoDoing::Slip && F)
	{
		FVector2f Cover;
		if (FindCover(A, F->At, 28.f, Cover)) { Begin(A, EDinoDoing::Slip, 25.f); A.Goal = Cover; return; }
		Begin(A, EDinoDoing::Freeze, A.Rng.FRandRange(6.f, 20.f));
		return;
	}
	Begin(A, Do, Do == EDinoDoing::Freeze ? A.Rng.FRandRange(5.f, 22.f) : Do == EDinoDoing::Rear ? 6.5f : A.Rng.FRandRange(3.f, 9.f));
}

void FDinoSim::React(FDinoAgent& A, FDinoHerd& H)
{
	const FVector2f Me = A.Pos2();
	const FDinoPercept* F = A.Focus >= 0 ? &A.Seen[A.Focus] : nullptr;
	FVector2f From = F ? F->At : (H.FleeBy >= 0 && Time - H.FleeTime < 20.0 ? H.Centroid * 2.f - H.FleeGoal : Me - MindDir(A.Body.YawDeg) * 3000.f);
	A.Look = From;
	const float D = F ? MindDist(From, Me) : 60.f;
	const float B = A.Traits.Boldness, C = A.Traits.Caution;
	const float Shot = Time - A.ShotTime < 25.0 ? 1.f : 0.f;
	if (A.Species == EDinoSpecies::Gallimimus && Shot > 0.f && F && Time - F->SeenTime > 6.0)
	{
		// The flock has not seen the hunter. The crack of the bullet and the echo from the edge of the forest lie about the direction,
		// so the first one bolts away from a wrong place, and the arc of the flock may lead right past the rifle.
		From = Me + MindRot(From - Me, A.Rng.FRandRange(-165.f, 165.f));
	}
	const bool bHerdRuns = Time - H.FleeTime < 12.0 && H.FleeBy != A.Index && H.Members.Num() > 1;
	const bool bPred = F && F->Kind == EDinoThreat::Predator;
	const bool bBigPred = bPred && F->Agent >= 0 && Agents[F->Agent].Traits.MassKg > 1000.f;
	const float FL = A.Sp->FlightM;
	bool bCalf = false;
	for (int32 i : H.Members) bCalf |= Agents[i].Young() && i != A.Index;
	auto Run = [&](float K) { StartFlee(A, H, From, A.Sp->FleeM * A.Rng.FRandRange(0.7f, 1.3f), K, EDinoDoing::Flee); };
	auto Leave = [&]() { StartFlee(A, H, From, A.Sp->FleeM * A.Rng.FRandRange(0.35f, 0.7f), A.Sp->TrotMS / A.Sp->RunMS * A.Rng.FRandRange(0.7f, 1.05f), EDinoDoing::Withdraw); };
	A.LastD = D;
	FMindPick P;
	switch (A.Species)
	{
	case EDinoSpecies::Triceratops:
		if (A.Young()) { Run(0.8f); return; }
		P.Add(EDinoDoing::FaceOff, (0.55f + 0.7f * B) * (D < 80.f ? 1.f : 0.35f) - 0.3f * Shot);
		P.Add(EDinoDoing::Withdraw, 0.25f + 0.5f * C + (D > 50.f ? 0.3f : 0.f) + (bHerdRuns ? 0.3f : 0.f));
		P.Add(EDinoDoing::Flee, 0.9f * Shot * (1.2f - B) + 0.35f * C - 0.3f * B + (bHerdRuns ? 0.5f : 0.f) + 0.3f * A.Pain);
		if (bCalf && H.Members.Num() > 2) P.Add(EDinoDoing::Ring, bPred ? 1.4f : 0.45f);
		if (F && D < A.Sp->FightM) P.Add(EDinoDoing::Charge, 0.15f + 0.4f * B + 0.7f * A.Pain + (bCalf ? 0.15f : 0.f) + (D < 15.f ? 0.8f : 0.f));
		break;
	case EDinoSpecies::Parasaurolophus:
		P.Add(EDinoDoing::Flee, 0.7f + 0.5f * C + 0.5f * Shot + (D < FL * 0.5f ? 0.5f : 0.f) + (bHerdRuns ? 0.6f : 0.f));
		if (!A.Young() && !Shot && D > 25.f) P.Add(EDinoDoing::Bark, bHerdRuns ? 0.25f : 0.8f);         // stands up and trumpets first
		if (!Shot && D > FL * 0.45f) P.Add(EDinoDoing::Withdraw, 0.6f + 0.3f * B);
		break;
	case EDinoSpecies::Gallimimus:
	{
		// Legs are its only weapon, but running costs feeding time: far away it stands tall and stares, booms, or strolls off first.
		const bool bNear = D < FL * 0.6f;
		P.Add(EDinoDoing::Flee, 0.45f + 0.4f * C + (bNear ? 0.9f : 0.f) + 1.1f * Shot + (bHerdRuns ? 0.8f : 0.f));
		if (!Shot && !bHerdRuns && !bNear)
		{
			P.Add(EDinoDoing::Withdraw, 0.50f + 0.4f * B);
			P.Add(EDinoDoing::Bark, 0.45f);
			P.Add(EDinoDoing::Freeze, 0.25f + 0.55f * A.Traits.Curiosity);
		}
		break;
	}
	case EDinoSpecies::Pachycephalosaurus:
		P.Add(EDinoDoing::Bark, Shot || bHerdRuns ? 0.2f : 0.9f);
		P.Add(EDinoDoing::Flee, 0.7f + 0.5f * Shot + (D < FL * 0.5f ? 0.5f : 0.f) + (bHerdRuns ? 0.4f : 0.f));
		if (!Shot) P.Add(EDinoDoing::Freeze, 0.35f + 0.2f * C);
		if (A.Traits.bMale && !A.Young() && D < A.Sp->FightM * 1.6f) P.Add(EDinoDoing::FaceOff, 0.5f + 0.8f * B);
		break;
	case EDinoSpecies::Ankylosaurus:
	{
		// A slow fortress. It turns the club to the danger, presses down, thrashes a warning, calls, or lumbers away.
		// It does not do the same thing twice in a row, and the longer the stand-off, the sooner it goes.
		const int32 Stand = A.Reactions[(int32)EDinoDoing::TailGuard] + A.Reactions[(int32)EDinoDoing::Press];
		P.Add(EDinoDoing::TailGuard, (D < 40.f ? 0.95f : 0.35f) + 0.35f * B - (A.Do == EDinoDoing::TailGuard ? 0.55f : 0.f));
		P.Add(EDinoDoing::Press, 0.35f + 0.45f * C + 0.5f * Shot - (A.Do == EDinoDoing::Press ? 0.45f : 0.f));
		if (F && D < A.Sp->FightM * (0.7f + 0.9f * B)) P.Add(EDinoDoing::Bluff, 0.25f + 0.7f * B + 0.5f * A.Pain);
		if (Stand < 6) P.Add(EDinoDoing::Bark, 0.30f + 0.2f * C);
		if (!Shot && Stand < 2 && D > 14.f) P.Add(EDinoDoing::Freeze, 0.30f + 0.45f * C);
		P.Add(EDinoDoing::Withdraw, (D > 7.f ? 0.25f : 0.f) + 0.45f * C + 0.3f * Shot + FMath::Min(0.09f * Stand, 0.7f));
		if (Shot > 0.f || A.Pain > 0.3f) P.Add(EDinoDoing::Flee, 0.35f * Shot + 0.3f * C + 0.4f * A.Pain);
		break;
	}
	case EDinoSpecies::Deinonychus:
		if (bBigPred || Shot || D < 14.f || bHerdRuns) P.Add(EDinoDoing::Flee, 0.6f + 0.6f * Shot + (D < 14.f ? 0.6f : 0.f));
		P.Add(EDinoDoing::Slip, 0.9f);
		if (D > 18.f) P.Add(EDinoDoing::Freeze, 0.7f);
		if (D < A.Sp->FightM * 2.f && (H.Members.Num() > 1 || A.Pain > 0.4f)) P.Add(EDinoDoing::Rush, 0.2f + 0.5f * B + 0.4f * A.Pain);
		break;
	default:  // the tyrannosaur is not afraid of much
		P.Add(EDinoDoing::FaceOff, 0.5f + 0.5f * B);
		// Hunger holds a bold one where it smells meat.
		P.Add(EDinoDoing::Withdraw, (0.3f + 0.8f * C + 0.7f * A.ManFear + 0.3f * Shot) * (1.f - 0.7f * A.Hunger * B * (1.f - A.Pain)));
		P.Add(EDinoDoing::Flee, 0.7f * Shot * (1.1f - B) + 0.5f * A.ManFear * A.Pain);
		if (F && F->Kind == EDinoThreat::Hunter && F->ErrM < 30.f && D < 90.f) P.Add(EDinoDoing::Rush, 0.25f + 0.5f * B + 0.8f * A.Pain + 0.3f * A.Hunger - 0.4f * A.ManFear);
		break;
	}
	const EDinoDoing Do = P.Roll(A.Rng, EDinoDoing::Withdraw);
	switch (Do)
	{
	case EDinoDoing::Flee: Run(Shot || D < FL * 0.6f ? 1.f : A.Rng.FRandRange(0.6f, 1.f)); Tell(A, 0, MIND_TUNE("TellFlee", 0.95f)); break;
	case EDinoDoing::Withdraw: Leave(); Tell(A, 0, 0.6f); break;
	case EDinoDoing::Charge: StartCharge(A, From, D > 18.f && A.Rng.FRand() < 0.4f - 0.3f * A.Pain); break;
	case EDinoDoing::Rush: StartRush(A, F->Kind == EDinoThreat::Predator ? F->Agent : -1); break;
	case EDinoDoing::Slip:
	{
		FVector2f Cover;
		if (FindCover(A, From, 45.f, Cover)) { Begin(A, EDinoDoing::Slip, 22.f); A.Goal = Cover; Emit(TEXT("slip"), A, FString(), D); }
		else { StartFlee(A, H, From, 90.f, 0.5f, EDinoDoing::Withdraw); }
		break;
	}
	case EDinoDoing::Bluff:
		Begin(A, EDinoDoing::Bluff, 3.5f);
		A.Goal = From;
		Emit(TEXT("warning_swing"), A, FString(), D);
		break;
	case EDinoDoing::TailGuard:
		// Bold ones come backwards at the danger, careful ones edge away from it with the club behind them.
		Begin(A, Do, A.Rng.FRandRange(5.f, 15.f));
		if (A.Rng.FRand() < 0.25f + 0.35f * FMath::Abs(B - C)) A.DoStep = B > C && D < 22.f ? 2 : 3;
		Emit(A.DoStep == 2 ? TEXT("back_up") : DinoDoingName(Do), A, FString(), D);
		break;
	case EDinoDoing::Bark:
		Begin(A, EDinoDoing::Bark, A.Species == EDinoSpecies::Parasaurolophus ? 5.5f : A.Rng.FRandRange(1.8f, 4.f));
		break;
	default:
		Begin(A, Do, Do == EDinoDoing::Freeze ? A.Rng.FRandRange(6.f, 25.f) : A.Rng.FRandRange(5.f, 15.f));
		if (Do == EDinoDoing::Freeze) A.DoStep = 9;
		Emit(DinoDoingName(Do), A, FString(), D);
		break;
	}
}

// ---------------------------------------------------------------- hunters

bool FDinoSim::InterestInMan(FDinoAgent& A, FDinoHerd& H)
{
	const FVector2f Me = A.Pos2();
	const FDinoPercept& P = A.Seen[0];
	const bool bRex = A.Species == EDinoSpecies::TRex;
	const bool bNight = Air.DayLight < 0.5f;
	const float Dusk = FMath::Clamp(1.f - FMath::Abs(Air.SunElev - 2.f) / 14.f, 0.f, 1.f);
	const FDinoLead* Track = nullptr;
	for (const FDinoLead& L : A.Leads) if (L.Kind == FDinoLead::Man && L.Sure > 0.2f) Track = &L;
	const bool bKnows = P.Sure > 0.38f;
	if (!bKnows && !Track) return false;
	const float D = bKnows ? MindDist(P.At, Me) : 200.f;

	if (Time >= A.NextInterest)
	{
		// Weighed anew from time to time, never at the same moment for two animals.
		A.NextInterest = Time + A.Rng.FRandRange(18.f, 55.f);
		float I = bRex ? 0.12f + 0.55f * A.Hunger + 0.30f * A.Traits.Curiosity + (bNight ? 0.22f : 0.f) + 0.25f * A.Traits.Boldness - 0.9f * A.ManFear - 0.25f * A.Traits.Caution
			: 0.10f + 0.55f * A.Traits.Curiosity + 0.30f * Dusk + 0.12f * (H.Members.Num() - 1) + 0.25f * A.Hunger - 0.8f * A.ManFear - 0.30f * A.Traits.Caution;
		I += 0.6f * ManHurt + 0.35f * A.Pain * (A.Traits.Boldness - 0.4f) + A.Rng.FRandRange(-0.2f, 0.2f);
		if (I > (bRex ? MIND_TUNE("RexInterest", 0.42f) : MIND_TUNE("RaptorInterest", 0.42f))) { if (A.Bored < Time) A.Bored = Time + A.Rng.FRandRange(80.f, 300.f); }
		else A.Bored = FMath::Min(A.Bored, Time);
	}
	if (A.Bored <= Time) return false;

	// How far it stays away: habit of the species, own courage, its hurry.
	const float Hold = bRex ? 48.f + 45.f * (1.f - A.Traits.Boldness) : 30.f + 32.f * (1.f - A.Traits.Boldness);
	const float RushM = bRex ? 26.f + 20.f * A.Hunger + 16.f * A.Traits.Boldness : 9.f + 6.f * H.Members.Num();
	const float Left = (float)(A.Bored - Time);
	if (bKnows && P.ErrM < 25.f && D < RushM * 1.5f)
	{
		float Rate = bRex ? MIND_TUNE("RexRush", 0.05f) + 0.10f * A.Hunger + 0.10f * A.Traits.Boldness + 0.35f * A.Pain + 0.4f * ManHurt + (Left < 40.f ? 0.10f : 0.f) + (D < 18.f ? 0.25f : 0.f)
			: (H.Members.Num() > 2 ? 0.02f : 0.f) + 0.12f * ManHurt + 0.10f * A.Pain * A.Traits.Boldness + (H.Members.Num() > 1 && bNight ? 0.015f : 0.f);
		Rate *= FMath::Clamp(1.5f - D / RushM, 0.f, 1.f) * (1.f - 0.6f * A.ManFear);
		if (MindChance(A.Rng, Rate)) { StartRush(A, -1); return true; }
	}
	if ((A.Do == EDinoDoing::Follow || A.Do == EDinoDoing::Circle || A.Do == EDinoDoing::Stalk || A.Do == EDinoDoing::Slip || A.Do == EDinoDoing::TestWind || A.Do == EDinoDoing::Freeze) && Time < A.DoEnd) return true;

	const bool bNew = !(A.Do >= EDinoDoing::Follow && A.Do <= EDinoDoing::Stalk) && Time - A.LevelTime > 1.0;
	A.Look = P.At;
	A.Target = -1;
	FMindPick K;
	K.Add(EDinoDoing::TestWind, bRex ? 0.55f : 0.2f);
	K.Add(EDinoDoing::Freeze, bRex ? 0.15f : 0.5f);
	if (Crumbs.Num() > 6) K.Add(EDinoDoing::Follow, (bRex ? 0.8f : 0.75f) * (D > Hold * 0.8f ? 1.f : 0.3f));
	if (bKnows && D < 160.f) K.Add(EDinoDoing::Circle, bRex ? 0.5f : 0.85f);
	if (bKnows && D > Hold) K.Add(EDinoDoing::Stalk, bRex ? 0.75f : 0.45f);
	if (bKnows && !bRex && D < Hold * 0.7f) K.Add(EDinoDoing::Slip, 1.1f);
	const EDinoDoing Do = K.Roll(A.Rng, EDinoDoing::TestWind);
	if (Do == EDinoDoing::Slip)
	{
		FVector2f C;
		if (!FindCover(A, P.At, 30.f, C)) return false;
		Begin(A, Do, 20.f);
		A.Goal = C;
	}
	else Begin(A, Do, Do == EDinoDoing::TestWind || Do == EDinoDoing::Freeze ? A.Rng.FRandRange(4.f, 13.f) : A.Rng.FRandRange(14.f, 45.f));
	A.Target = -1;
	A.Hold = Hold;
	H.bTravel = false;
	H.NextDecide = Time + 20.0;
	if (bNew && (Do == EDinoDoing::Follow || Do == EDinoDoing::Circle || Do == EDinoDoing::Stalk)) Emit(DinoDoingName(Do), A, TEXT("hunter"), D);
	return true;
}

bool FDinoSim::ThinkHunter(FDinoAgent& A, FDinoHerd& H)
{
	const FVector2f Me = A.Pos2();
	const bool bRex = A.Species == EDinoSpecies::TRex;
	const bool bOver = Time >= A.DoEnd;

	if (A.Do == EDinoDoing::Eat)
	{
		FDinoCarcass* C = nullptr;
		for (FDinoCarcass& X : Carcasses) if (MindDist(X.P, Me) < 9.f && X.Meat > 0.02f) C = &X;
		if (!C || A.Hunger < 0.03f || A.Level >= 2 || bOver)
		{
			// Guards what is left.
			if (C && A.Level >= 2 && A.Focus >= 0 && A.Rng.FRand() < A.Traits.Boldness) { A.Look = A.Seen[A.Focus].At; Begin(A, EDinoDoing::FaceOff, A.Rng.FRandRange(4.f, 12.f)); return true; }
			H.Activity = EDinoActivity::Rest;
			H.ActivityStart = Time;
			H.NextDecide = Time + A.Rng.FRandRange(60.f, 200.f);
			H.Place = Me + MindDir(A.Rng.FRandRange(-180.f, 180.f)) * 1500.f;
			Begin(A, EDinoDoing::LookUp, A.Rng.FRandRange(4.f, 9.f));
			return true;
		}
		const float Bite = 0.3f * DT * 3.f;
		C->Meat -= Bite * A.Traits.MassKg / FMath::Max(C->MassKg, 1.f) * MIND_TUNE("EatMeat", 0.0009f);
		A.Hunger = FMath::Max(0.f, A.Hunger - Bite * MIND_TUNE("EatHunger", 0.013f));
		C->Owner = A.Index;
		return true;
	}
	// The leader's find belongs to the group.
	if (A.Index != H.Leader)
	{
		const FDinoAgent& L = Agents[H.Leader];
		if ((L.Do == EDinoDoing::Stalk || L.Do == EDinoDoing::Rush) && L.Target != -1 && A.Do != EDinoDoing::Stalk && A.Level < 2)
		{
			Begin(A, EDinoDoing::Stalk, 60.f);
			A.Target = L.Target;
			A.Goal = L.Goal;
			A.Look = L.Look;
			A.Leads[0] = L.Leads[0];
			return true;
		}
	}
	const float Awake = 1.f - 0.6f * A.Sp->SleepWish(Hour);
	FDinoLead* Best = nullptr;
	float S = 0.f;
	for (FDinoLead& L : A.Leads)
	{
		float V = 0.f;
		const float Near = 1.f / (1.f + MindDist(L.At, Me) / 900.f);
		if (L.Kind == FDinoLead::Prey) V = L.Sure * L.Want * FMath::Max(0.f, A.Hunger - MIND_TUNE("HuntHunger", 0.3f)) * MIND_TUNE("HuntGain", 1.7f) * Near * Awake;
		else if (L.Kind == FDinoLead::Carcass) V = L.Sure * (MIND_TUNE("CarcassBase", 0.12f) + 1.1f * A.Hunger) * (0.6f + 0.4f * Near);
		else if (L.Kind == FDinoLead::ShotPlace) V = L.Sure * L.Want * (0.2f + A.Hunger) * FMath::Lerp(Awake, 1.f, FMath::Clamp(A.Hunger * 1.4f - 0.4f, 0.f, 1.f));
		if (V > S) { S = V; Best = &L; }
	}
	const float ManS = A.Bored > Time ? 0.35f : 0.12f;
	if ((A.Seen[0].Sure > 0.3f || A.Leads[0].Kind == FDinoLead::Man || A.Leads[1].Kind == FDinoLead::Man || A.Leads[2].Kind == FDinoLead::Man || A.Leads[3].Kind == FDinoLead::Man) && S < ManS + 0.25f)
	{
		if (InterestInMan(A, H)) return true;
	}
	if (A.Level >= 3) return false;
	if (A.Do == EDinoDoing::Sleep && S < 0.35f) return false;
	if (!Best || S < MIND_TUNE("LeadMin", 0.16f)) return false;

	const float D = MindDist(Best->At, Me);
	if (Best->Kind == FDinoLead::Prey)
	{
		FDinoHerd& PH = Herds[Best->Id];
		if (!PH.Members.Num()) { *Best = FDinoLead(); return false; }
		// Whom: near, young, lame. Only what it can see now can be chosen.
		int32 T = -1;
		float TS = -1.f, TD = 0.f;
		if (Best->ErrM < 6.f && Time - Best->Time < 3.0)
		{
			for (int32 i : PH.Members)
			{
				const FDinoAgent& B = Agents[i];
				const float R = MindDist(B.Pos2(), Me);
				const float V = 1.f / (1.f + R / 25.f) + (B.Young() ? 0.12f : 0.f) + 0.4f * B.Leg + 0.3f * (1.f - B.Blood) - (B.Species == EDinoSpecies::Triceratops && !B.Young() ? 0.1f : 0.f);
				if (V > TS) { TS = V; T = i; TD = R; }
			}
		}
		const float RushM = bRex ? MIND_TUNE("RexRushM", 30.f) + 26.f * A.Hunger + 14.f * A.Traits.Boldness : 16.f + 12.f * A.Hunger;
		if (T >= 0 && A.Breath > 0.6f)
		{
			const bool bNoticed = Agents[T].Level >= 3;
			const float Rate = TD < RushM * 0.7f ? 0.6f : TD < RushM ? 0.2f : bNoticed && TD < RushM * 1.5f ? 0.35f : 0.f;
			if (MindChance(A.Rng, Rate)) { StartRush(A, T); return true; }
			if (bNoticed && TD > RushM * 1.6f && MindChance(A.Rng, 0.08f))
			{
				Best->Sure *= 0.4f;        // they know: no sense in going on
				Begin(A, EDinoDoing::LookUp, A.Rng.FRandRange(5.f, 12.f));
				A.Look = Best->At;
				return true;
			}
		}
		if (A.Do == EDinoDoing::Stalk && !bOver) return true;
		if ((A.Do == EDinoDoing::TestWind || A.Do == EDinoDoing::Freeze) && !bOver) return true;
		H.bTravel = false;
		H.Activity = EDinoActivity::Hunt;
		H.NextDecide = Time + 30.0;
		const bool bPause = A.Do == EDinoDoing::Stalk && A.Rng.FRand() < 0.6f;
		const bool bNew = A.Do < EDinoDoing::Listen;
		if (bPause) { Begin(A, A.Rng.FRand() < 0.6f ? EDinoDoing::TestWind : EDinoDoing::Freeze, A.Rng.FRandRange(3.f, 10.f)); A.Look = Best->At; return true; }
		Begin(A, EDinoDoing::Stalk, A.Rng.FRandRange(10.f, 28.f));
		A.Target = T >= 0 ? T : PH.Members[0];
		// Against the wind, if it is still far enough to choose.
		const FVector2f FromPrey = (Me - Best->At).GetSafeNormal();
		const float Cos = FVector2f::DotProduct(FromPrey, Air.WindDir);
		A.Goal = D > 130.f && Cos < 0.3f && Air.Wind > 0.7f ? Best->At + MindRot(Air.WindDir, A.Side * 25.f) * 9000.f : Best->At;
		A.Look = Best->At;
		if (bNew) Emit(TEXT("stalk"), A, Dino::ToString(PH.Species), D);
		return true;
	}
	// Meat, or a place where a shot was heard.
	if (D < 7.f || (Best->ErrM > 20.f && D < Best->ErrM * 0.4f))
	{
		const FDinoCarcass* C = nullptr;
		for (const FDinoCarcass& X : Carcasses) if (MindDist(X.P, Me) < 9.f && X.Meat > 0.02f) C = &X;
		if (C && A.Hunger > 0.08f)
		{
			Begin(A, EDinoDoing::Eat, A.Rng.FRandRange(70.f, 220.f));
			A.Goal = C->P;
			H.Activity = EDinoActivity::Carcass;
			H.ActivityStart = Time;
			H.bTravel = false;
			Emit(TEXT("carcass"), A, C->bByHunter ? TEXT("hunter") : TEXT("own"), (float)(Time - C->Time));
			return true;
		}
		if (Best->Kind == FDinoLead::ShotPlace || !C) { *Best = FDinoLead(); Begin(A, EDinoDoing::TestWind, A.Rng.FRandRange(6.f, 14.f)); return true; }
		return false;
	}
	if ((A.Do == EDinoDoing::Stalk || A.Do == EDinoDoing::TestWind) && !bOver) return true;
	if (A.Do == EDinoDoing::Stalk && A.Rng.FRand() < (D > 330.f ? 0.30f : 0.55f)) { A.Look = Best->At; Begin(A, EDinoDoing::TestWind, A.Rng.FRandRange(3.f, 9.f)); return true; }
	const bool bNew = A.Do < EDinoDoing::Listen;
	Begin(A, EDinoDoing::Stalk, A.Rng.FRandRange(14.f, 40.f));
	A.Target = -2;
	A.Goal = Best->At;
	A.Look = Best->At;
	H.bTravel = false;
	H.NextDecide = Time + 30.0;
	if (bNew) Emit(TEXT("scent"), A, Best->Kind == FDinoLead::Carcass ? TEXT("carcass") : TEXT("shot"), D);
	return true;
}

// ---------------------------------------------------------------- ordinary life

void FDinoSim::ThinkCalm(FDinoAgent& A, FDinoHerd& H)
{
	const FVector2f Me = A.Pos2();
	FRandomStream& R = A.Rng;
	const float ToPlace = MindDist(H.Place, Me);
	if (A.Pace > 1.3f || A.Pace < 0.7f) A.Pace = R.FRandRange(0.88f, 1.12f);
	A.Target = -1;
	auto LookAround = [&](float A0, float A1)
	{
		A.Look = Me + MindRot(MindDir(A.Body.YawDeg), R.FRandRange(-120.f, 120.f)) * 4000.f;
		Begin(A, EDinoDoing::LookUp, R.FRandRange(A0, A1));
	};
	auto StrollTo = [&](const FVector2f& P, float Sec) { Begin(A, EDinoDoing::Stroll, Sec); A.Goal = P; };

	if (H.bTravel)
	{
		if (A.Do == EDinoDoing::Travel && R.FRand() < 0.10f + 0.1f * A.Traits.Caution) { LookAround(1.5f, 5.f); return; }
		Begin(A, EDinoDoing::Travel, R.FRandRange(6.f, 22.f));
		return;
	}
	if (ToPlace > H.RadiusM * 1.5f + 10.f) { StrollTo(H.Place + MindDir(R.FRandRange(-180.f, 180.f)) * H.RadiusM * 50.f, 25.f); A.DoStep = ToPlace > 60.f ? 1 : 0; return; }
	if (A.Mother >= 0 && !Agents[A.Mother].bDead && MindDist(Agents[A.Mother].Pos2(), Me) > A.Sp->SpacingM * 1.8f)
	{
		StrollTo(Agents[A.Mother].Pos2() + MindDir(R.FRandRange(-180.f, 180.f)) * A.Sp->SpacingM * 60.f, 14.f);
		return;
	}
	if (H.Sentinel == A.Index && H.Members.Num() > 2 && R.FRand() < 0.7f) { LookAround(5.f, 18.f); return; }

	if (A.Do == EDinoDoing::Stroll && A.DoStep == 2) { Begin(A, EDinoDoing::Graze, R.FRandRange(8.f, 34.f) * (0.6f + 0.7f * A.Hunger)); return; }
	const float X = R.FRand();
	// The next bite is a few steps ahead, away from the neighbours, and rather where nobody has eaten yet.
	auto NextBite = [&]()
	{
		const FDinoSpots& Spots = FDinoSpots::Get();
		FVector2f Best = Me;
		float S = -UE_BIG_NUMBER;
		for (int32 k = 0; k < 8; ++k)
		{
			const float Far = A.Sp->LengthM * A.Traits.Scale * R.FRandRange(0.25f, 1.3f);
			const FVector2f P = Me + MindRot(MindDir(A.Body.YawDeg), R.FRandRange(-75.f, 75.f)) * Far * 100.f;
			if (!FDinoNav::Get().CanStand(A.Species, P)) continue;
			float V = R.FRand() * 0.6f - 0.8f * FMath::Max(0.f, MindDist(P, H.Place) - H.RadiusM * 0.8f) / H.RadiusM - Food[Spots.Index(P)];
			V += 0.8f * FMath::Max(A.Sp->EatShrub * FDinoWorldMap::Get().Undergrowth(P.X, P.Y), A.Sp->EatGrass * (1.f - FDinoWorldMap::Get().Canopy(P.X, P.Y)) * 0.8f);
			if (FDinoWorldMap::Get().WaterDepth(P.X, P.Y) > 5.f) V -= 1.f;
			for (int32 i : H.Members) if (i != A.Index) V -= 0.7f * FMath::Max(0.f, 1.f - MindDist(Agents[i].Pos2(), P) / A.Sp->SpacingM);
			if (V > S) { S = V; Best = P; }
		}
		Begin(A, EDinoDoing::Stroll, 12.f);
		A.Goal = Best;
		A.DoStep = 2;           // then eat there
	};
	switch (H.Activity)
	{
	case EDinoActivity::Drink:
		if (A.Thirst > 0.12f)
		{
			if (A.Do == EDinoDoing::Stroll && A.DoStep == 3 && MindDist(A.Goal, Me) < 1.5f + A.Sp->RadiusM)
			{
				const FVector2f Muzzle = A.Look;
				Begin(A, EDinoDoing::Drink, R.FRandRange(9.f, 26.f));
				A.Look = Muzzle;
				return;
			}
			FVector2f Stand, Muzzle;
			if (FDinoNav::Get().FindShore(A.Species, H.Place, H.RadiusM + 14.f, R, Stand, Muzzle))
			{
				bool bFree = true;
				for (int32 i : H.Members) if (i != A.Index && MindDist(Agents[i].Pos2(), Stand) < A.Sp->RadiusM * 2.6f) bFree = false;
				if (bFree || X < 0.25f) { StrollTo(Stand, 22.f); A.Look = Muzzle; A.DoStep = 3; return; }
			}
			LookAround(2.f, 6.f);
			return;
		}
		if (X < 0.5f && A.Sp->Predator <= 0.f) NextBite(); else LookAround(3.f, 10.f);
		H.NextDecide = FMath::Min(H.NextDecide, Time + R.FRandRange(4.f, 30.f));
		return;
	case EDinoActivity::Sleep:
		if (X < 0.86f || A.Do == EDinoDoing::Sleep) Begin(A, EDinoDoing::Sleep, R.FRandRange(60.f, 260.f));
		else LookAround(4.f, 14.f);
		return;
	case EDinoActivity::Rest:
	case EDinoActivity::Shelter:
	case EDinoActivity::Cool:
	case EDinoActivity::Carcass:
		if (A.Hunger > 0.5f && X < 0.4f && A.Sp->Predator <= 0.f) { NextBite(); return; }
		if (X < 0.72f) { Begin(A, EDinoDoing::Rest, R.FRandRange(30.f, 140.f)); return; }
		if (X < 0.8f) { Begin(A, EDinoDoing::Scratch, R.FRandRange(3.f, 6.f)); return; }
		if (X < 0.9f) { StrollTo(Me + MindDir(R.FRandRange(-180.f, 180.f)) * R.FRandRange(3.f, 9.f) * 100.f, 15.f); return; }
		LookAround(3.f, 12.f);
		return;
	case EDinoActivity::Social:
		if (Env.Season() == EDinoSeason::Autumn && Time-H.LastRut>240.0 &&
			A.Traits.bMale && !A.Young() && A.Breath > .5f && A.Level <= 1 && !A.bLying)
		{
			for (int32 i : H.Members)
			{
				FDinoAgent& B = Agents[i];
				if (i == A.Index || !B.Traits.bMale || B.Young() || B.bDead || B.bLying || B.Breath < .5f || B.Level > 1 || B.Do == EDinoDoing::Shove || MindDist(B.Pos2(), Me) > 25.f) continue;
				if (R.FRand() > 0.35f) continue;
				const float Sec = R.FRandRange(12.f, 40.f);
				// Shoulder to shoulder, heads in the same direction; both agree or it does not happen.
				const FVector2f Axis = MindDir(A.Body.YawDeg) + MindDir(B.Body.YawDeg);
				const float Side = FVector2f::DotProduct(Me-B.Pos2(),FVector2f(-Axis.Y,Axis.X)) >= 0.f ? 1.f : -1.f;
				Begin(A, EDinoDoing::Shove, Sec); A.Target = i; A.Side = Side;
				Begin(B, EDinoDoing::Shove, Sec + R.FRandRange(-2.f, 2.f)); B.Target = A.Index; B.Side = -Side;
				H.LastRut = Time;
				Emit(TEXT("rut"), A);
				return;
			}
		}
		[[fallthrough]];
	case EDinoActivity::Regroup:
		if (X < 0.35f) { LookAround(3.f, 11.f); return; }
		if (X < 0.42f && H.Members.Num() > 1 && !A.Young()) { Voice(A, false, 180.f); Begin(A, EDinoDoing::Idle, 3.f); return; }
		if (A.Sp->Predator <= 0.f) { NextBite(); return; }
		Begin(A, EDinoDoing::Idle, R.FRandRange(3.f, 9.f));
		return;
	case EDinoActivity::Hunt:
		if (X < 0.5f) Begin(A, EDinoDoing::TestWind, R.FRandRange(4.f, 11.f)); else LookAround(3.f, 9.f);
		H.NextDecide = FMath::Min(H.NextDecide, Time + R.FRandRange(5.f, 25.f));
		return;
	default:
		break;
	}
	// Feeding: bites, steps, a look around; the hungrier, the longer the head stays down.
	const float Watch = MIND_TUNE("Watch", 0.10f) + 0.14f * A.Traits.Caution - 0.06f * A.Hunger + 0.12f * FMath::Min(A.Alarm * 2.f, 1.f) + (H.Members.Num() < 3 ? 0.05f : 0.f);
	if (X < Watch) { LookAround(2.f, 9.f); return; }
	if (X < Watch + 0.03f) { Begin(A, EDinoDoing::Scratch, R.FRandRange(3.f, 6.f)); return; }
	if (A.Hunger < 0.08f && X > 0.6f) { Begin(A, EDinoDoing::Rest, R.FRandRange(25.f, 80.f)); return; }
	if (X > 0.985f && H.Members.Num() > 1) { Voice(A, false, 150.f); }
	NextBite();
}

// ---------------------------------------------------------------- from intention to movement

void FDinoSim::AskPath(FDinoAgent& A, const FVector2f& To, float Hurry, float Cover)
{
	FDinoPathQuery Q;
	Q.From = A.Pos2(); Q.To = To; Q.Species = A.Species;
	Q.Seed = A.Traits.Seed;
	Q.Hurry = Hurry;
	Q.CoverLike = Cover;
	if (A.Do == EDinoDoing::Flee || A.Do == EDinoDoing::Withdraw || A.Do == EDinoDoing::Slip)
	{
		if (A.Focus >= 0) Q.Avoid.Add({ A.Seen[A.Focus].At, FMath::Clamp(A.Sp->FlightM, 30.f, 120.f), 1.2f, HourAbs });
	}
	A.PathGoal = To;
	A.PathTime = Time;
	QueuePath(A.Index, -1, ++A.PathTicket, MoveTemp(Q));
}

void FDinoSim::MoveTo(FDinoAgent& A, const FVector2f& To, float Speed, float Urgency, bool bPath, float Hurry, float Cover)
{
	const FVector2f Me = A.Pos2();
	const float D = MindDist(To, Me);
	FDinoMotionCommand& C = A.Cmd;
	C.Urgency = Urgency;
	if (D < 0.6f) return;
	FVector2f Point = To;
	if (bPath && D > 22.f)
	{
		const bool bMovedGoal = FVector2f::Distance(A.PathGoal, To) > FMath::Clamp(D * 18.f, 600.f, 3000.f);
		if (Time - A.PathTime > (bMovedGoal || !A.Path.IsValid() ? 1.5 : 40.0)) AskPath(A, To, Hurry, Cover);
		if (A.Path.IsValid()) Point = A.Path.Advance(Me, FMath::Clamp(2.5f + Speed * 1.3f, 4.f, 18.f));
	}
	FVector2f Want = (Point - Me).GetSafeNormal();
	if (Want.IsNearlyZero()) return;
	TArray<FVector3f, TInlineAllocator<24>> Others;
	const float Look = FMath::Clamp(Speed * 1.5f, 3.f, 14.f) + 4.f;
	for (const FDinoAgent& B : Agents)
	{
		if (B.Index == A.Index || B.Index == A.Target) continue;
		if (FVector2f::DistSquared(B.Pos2(), Me) > FMath::Square(Look * 100.f)) continue;
		// The lighter one gives way; running animals keep a little more room.
		const float Room = B.bDead ? 1.f : A.Traits.MassKg > B.Traits.MassKg * 3.f ? 0.5f : 1.f + 0.06f * Speed;
		Others.Add(FVector3f(B.Pos2().X, B.Pos2().Y, B.Sp->RadiusM * B.Traits.Scale * 110.f * Room));
		if (Others.Num() >= 24) break;
	}
	A.Heading = FDinoNav::Steer(*A.Sp, Me, Want, A.Heading, Speed, Others, A.Clear);
	C.MoveDir = FVector(A.Heading.X, A.Heading.Y, 0.f);
	C.SpeedMS = Speed * FMath::Lerp(0.55f, 1.f, A.Clear);
}

void FDinoSim::LookOut(FDinoAgent& A, const FVector2f& P, float Weight)
{
	A.Cmd.LookAt = FVector(P.X, P.Y, FDinoWorldMap::Get().Height(P.X, P.Y) + 130.f);
	A.Cmd.LookWeight = Weight;
}

void FDinoSim::Act(FDinoAgent& A)
{
	const FDinoSpeciesMind& Sp = *A.Sp;
	const FDinoHerd& H = Herds[A.Herd];
	const FVector2f Me = A.Pos2();
	const float T = (float)(Time - A.DoStart);
	FDinoMotionCommand& C = A.Cmd;
	C = FDinoMotionCommand();
	C.Tension = FMath::Clamp(A.Alarm, 0.f, 1.f);
	C.Urgency = 0.15f + 0.3f * C.Tension;
	const FVector2f F = A.Focus >= 0 ? A.Seen[A.Focus].At : A.Look;
	const float Lame = 1.f - 0.6f * A.Leg;
	auto Face = [&](const FVector2f& P) { C.bFaceTarget = true; C.FaceYawDeg = MindYaw(P - Me); };
	A.Mood = EDinoMood::Calm;

	if (A.Body.bDown && A.Do != EDinoDoing::Rest && A.Do != EDinoDoing::Sleep)
	{
		C.Act = EDinoAct::GetUp;
		C.Urgency = FMath::Max(C.Urgency, A.Level >= 3 ? 1.f : 0.3f);
		return;
	}
	switch (A.Do)
	{
	case EDinoDoing::Idle: break;
	case EDinoDoing::Graze: C.Act = EDinoAct::Graze; C.HeadRaise = -1.f; break;
	case EDinoDoing::Stroll:
	{
		const float D = MindDist(A.Goal, Me);
		if (D < 1.2f + (A.DoStep == 2 ? Sp.LengthM * 0.12f : 0.f)) { A.DoEnd = FMath::Min(A.DoEnd, Time); break; }
		const float V = (A.DoStep == 1 ? Sp.BriskMS : Sp.WalkMS * (A.DoStep == 2 ? 0.75f : 1.f)) * A.Pace * Lame;
		MoveTo(A, A.Goal, FMath::Min(V, 0.35f + D * 0.5f), 0.2f, true);
		C.HeadRaise = A.DoStep == 2 ? -0.5f : 0.f;
		break;
	}
	case EDinoDoing::Travel:
	{
		if (!H.bTravel) { A.DoEnd = Time; break; }
		if (A.Index == H.Leader)
		{
			if (!H.Path.IsValid()) break;      // waits for the way, looks where to go
			FDinoPath& Path = Herds[A.Herd].Path;
			const FVector2f P = Path.Advance(Me, 6.f + Sp.LengthM * 0.5f);
			// The leader waits when the group is torn apart.
			float Tail = 0.f;
			for (int32 i : H.Members) Tail = FMath::Max(Tail, MindDist(Agents[i].Pos2(), Me));
			const float Wait = FMath::Clamp(1.6f - Tail / (H.RadiusM * 4.f + 20.f), 0.35f, 1.f);
			MoveTo(A, P, H.TravelMS * Wait * Lame, 0.25f, false);
			break;
		}
		// The others walk in his track, one behind the other in the forest and side by side in the open.
		int32 Rank = 0;
		for (int32 i : H.Members) { if (i == A.Index) break; Rank += i != H.Leader; }
		if (A.Mother >= 0 && !Agents[A.Mother].bDead)
		{
			const FVector2f M = Agents[A.Mother].Pos2();
			const float D = MindDist(M, Me);
			if (D > 2.5f + Sp.LengthM * 0.6f) MoveTo(A, M, FMath::Clamp(H.TravelMS * (0.7f + D * 0.04f), 0.5f, Sp.TrotMS), 0.35f, D > 40.f);
			break;
		}
		// A leader may die in the middle of this step, or a relocated group
		// may still be waiting for HerdThink to lay the first new track.
		if (H.Trail.IsEmpty()) break;
		const int32 Back = FMath::RoundToInt32((Rank / 2 + 1) * Sp.SpacingM * 0.55f + Sp.LengthM * 0.2f) ;
		const int32 I = FMath::Clamp(H.Trail.Num() - 1 - Back / 2, 0, H.Trail.Num() - 1);
		const FVector2f Along = I + 1 < H.Trail.Num() ? (H.Trail[I + 1] - H.Trail[I]).GetSafeNormal() : (Agents[H.Leader].Pos2() - H.Trail[I]).GetSafeNormal();
		const float Open = 1.f - FDinoWorldMap::Get().Canopy(Me.X, Me.Y);
		const float Lane = ((Rank & 1) ? 1.f : -1.f) * Sp.SpacingM * (0.15f + 0.75f * Open) * (0.6f + 0.8f * Dino::Hash01(A.Index, (int32)(Time / 25.0), 5u));
		const FVector2f Slot = H.Trail[I] + FVector2f(-Along.Y, Along.X) * Lane * 100.f;
		const float D = MindDist(Slot, Me), Ahead = FVector2f::DotProduct(Slot - Me, Along) * 0.01f;
		if (D < 2.f || (Ahead < 0.f && D < Sp.SpacingM * 1.6f)) { if (D > 1.5f) MoveTo(A, Me + Along * 600.f, H.TravelMS * 0.45f * A.Pace, 0.2f, false); break; }
		const float V = FMath::Clamp(H.TravelMS * (0.75f + 0.05f * D) * A.Pace, 0.4f, D > 45.f ? Sp.TrotMS : Sp.BriskMS * 1.35f) * Lame;
		MoveTo(A, D < 14.f ? Slot + Along * 300.f : Slot, V, 0.3f, D > 45.f);
		break;
	}
	case EDinoDoing::Drink:
		Face(A.Look);
		// Swallows with the head raised now and then.
		if (FMath::Fmod(T, 9.f) < 6.5f) { C.Act = EDinoAct::Drink; C.ActTarget = FVector(A.Look.X, A.Look.Y, FDinoWorldMap::Get().Water(A.Look.X, A.Look.Y)); C.HeadRaise = -1.f; }
		else C.HeadRaise = 0.5f;
		break;
	case EDinoDoing::Rest: C.Act = EDinoAct::LieDown; break;
	case EDinoDoing::Sleep: C.Act = T > 6.f ? EDinoAct::Sleep : EDinoAct::LieDown; break;
	case EDinoDoing::LookUp:
		C.Act = A.Level == 0 ? EDinoAct::LookAround : EDinoAct::Alert;
		C.HeadRaise = 0.4f + 0.4f * C.Tension;
		LookOut(A, A.Look, 0.8f);
		if (A.Level > 0) A.Mood = EDinoMood::Curious;
		break;
	case EDinoDoing::Scratch: C.Act = Air.Rain > 0.3f || Air.SnowFall > 0.3f ? EDinoAct::Shake : EDinoAct::Scratch; break;
	case EDinoDoing::Shove:
	{
		if (!Agents.IsValidIndex(A.Target)) { A.DoEnd = Time; break; }
		const FDinoAgent& B = Agents[A.Target];
		if (B.Do != EDinoDoing::Shove || B.Target != A.Index || B.bDead || B.Level > 1 || A.Breath < .22f ||
			Env.Season() != EDinoSeason::Autumn) { A.DoEnd = Time; break; }

		// The initial separation sets one frame shared by both contestants.
		// Steering on their changing headings would make the pair orbit.
		const FVector2f Out = (A.Origin - B.Origin).GetSafeNormal();
		const FVector2f Along = A.Side * FVector2f(Out.Y,-Out.X);
		const float Yaw = MindYaw(Along);
		const float Size = .5f * (A.Traits.Scale + B.Traits.Scale);
		const FVector2f Delta = (Me - B.Pos2())*.01f;
		const float Across = FVector2f::DotProduct(Delta,Out);
		const float AlongM = FVector2f::DotProduct(Delta,Along);
		const float Misaligned = FMath::Max(FMath::Abs(FMath::FindDeltaAngleDegrees(A.Body.YawDeg,Yaw)),
			FMath::Abs(FMath::FindDeltaAngleDegrees(B.Body.YawDeg,Yaw)));
		const float Aligned = 1.f - FMath::SmoothStep(8.f,45.f,Misaligned);
		const float Close = (1.f - FMath::SmoothStep(1.05f,1.63f,Across/Size)) *
			(1.f-FMath::SmoothStep(.38f,.76f,FMath::Abs(AlongM))) * Aligned;
		const float Swing = FMath::Sin(T*2.15f+.17f*(A.Index+B.Index));
		const float Advantage = FMath::Clamp((A.Traits.MassKg-B.Traits.MassKg)/115.f + .35f*(A.Traits.Boldness-B.Traits.Boldness),-.64f,.64f);
		const float Bias = FMath::Clamp(A.Side * Swing + Advantage,-1.f,1.f);
		const float Gap = Size * (1.012f + .43f*(1.f-Aligned));
		const float Offset = (.285f+.092f*Swing)*A.Side;
		const FVector2f Error = Out*(Gap-Across) + Along*(Offset-AlongM);
		const float D = Error.Size();
		if (D > 2.6f)
		{
			MoveTo(A, Me + Error * 100.f, Sp.BriskMS, .49f, false);
		}
		else
		{
			// Positive effort by one male translates both of them towards
			// the weaker one. The separate stance controllers retain traction.
			const FVector2f Push = Along*(.31f+.069f*Swing) - Out*(.21f*Bias);
			const FVector2f V = Error*1.22f + Push*Close;
			C.bFaceTarget = true;
			C.FaceYawDeg = Yaw;
			C.MoveDir = FVector(V.X,V.Y,0).GetSafeNormal();
			C.SpeedMS = FMath::Min(.88f,V.Size());
			C.SidePressure = -A.Side * (.03f + Close*(.71f+.26f*Bias));
			C.HeadRaise = .08f + .08f*Bias;
			if (A.DoStep == 0 && Across < 1.09f*Size && Across > .87f*Size &&
				FMath::Abs(AlongM)<.62f && Misaligned<12.f)
			{
				A.DoStep = 1;
				if (A.Side>0.f) Emit(TEXT("rut_contact"), A, FString::Printf(TEXT("male %d and %d"),A.Id,B.Id), Across);
			}
		}
		C.Tension = .32f + .31f*Close;
		C.Urgency = .65f;
		break;
	}
	case EDinoDoing::Eat:
		if (MindDist(A.Goal, Me) > Sp.ReachM * 0.8f) MoveTo(A, A.Goal, Sp.WalkMS, 0.2f, false);
		else { Face(A.Goal); C.Act = EDinoAct::Eat; C.ActTarget = FVector(A.Goal.X, A.Goal.Y, A.Body.Pos.Z); C.HeadRaise = FMath::Fmod(T, 14.f) < 11.f ? -1.f : 0.6f; }
		break;

	case EDinoDoing::Listen:
		C.Act = EDinoAct::Alert; C.HeadRaise = 0.85f; LookOut(A, F, 1.f);
		if (FMath::Abs(FMath::FindDeltaAngleDegrees(A.Body.YawDeg, MindYaw(F - Me))) > 95.f && T > 1.2f) Face(F);
		A.Mood = EDinoMood::Alert;
		break;
	case EDinoDoing::TestWind:
		C.Act = EDinoAct::Sniff; C.ActStrength = 1.f; C.HeadRaise = 0.7f;
		LookOut(A, Air.Wind > 0.4f ? Me - Air.WindDir * 4000.f : A.Look, 0.8f);
		A.Mood = A.Level > 0 ? EDinoMood::Alert : EDinoMood::Curious;
		break;
	case EDinoDoing::Rear:
		Face(F);
		if (T > 0.8f) C.Act = EDinoAct::RearUp;
		C.HeadRaise = 1.f; LookOut(A, F, 1.f);
		A.Mood = EDinoMood::Alert;
		break;
	case EDinoDoing::Freeze:
		C.Act = EDinoAct::Alert; C.HeadRaise = Sp.Predator > 0.f ? 0.1f : 0.6f; C.Crouch = Sp.Predator > 0.f ? 0.4f : 0.f; LookOut(A, F, 1.f);
		A.Mood = Sp.Predator > 0.f && A.Bored > Time ? EDinoMood::Stalking : EDinoMood::Alert;
		break;
	case EDinoDoing::Slip:
	{
		const float D = MindDist(A.Goal, Me);
		if (D < 1.5f) { A.DoEnd = Time; break; }
		C.Crouch = 0.5f;
		MoveTo(A, A.Goal, (A.Level >= 3 ? Sp.TrotMS : Sp.BriskMS) * Lame, 0.6f, D > 22.f, 0.5f, 1.f);
		C.Crouch = 0.5f; LookOut(A, F, 0.6f);
		A.Mood = EDinoMood::Alarmed;
		break;
	}
	case EDinoDoing::Withdraw:
		// Leaves without panic and looks over the shoulder.
		MoveTo(A, A.Goal, Sp.RunMS * A.Pace * Lame, 0.4f, true, 0.4f, 0.3f);
		if (FMath::Fmod(T + A.Index, 7.f) < 2.f) LookOut(A, F, 0.7f);
		C.HeadRaise = 0.3f;
		A.Mood = EDinoMood::Alarmed;
		break;

	case EDinoDoing::Bark:
		Face(F);
		LookOut(A, F, 0.9f);
		if (A.Species == EDinoSpecies::Parasaurolophus)
		{
			C.Act = EDinoAct::RearUp; C.HeadRaise = 1.f;
			if (T > 2.2f) { C.Act = EDinoAct::Call; C.HeadRaise = 1.f; if (!A.bCalled) Voice(A, true, 700.f); }
		}
		else
		{
			C.Act = EDinoAct::Call; C.HeadRaise = 0.7f;
			if (T > 0.5f && !A.bCalled) Voice(A, true, 380.f);
		}
		A.Mood = EDinoMood::Alarmed;
		break;
	case EDinoDoing::FaceOff:
	{
		Face(F);
		LookOut(A, F, 1.f);
		C.Urgency = 0.6f;
		// Head shakes, a snort, scraping; each one in its own rhythm.
		const float Beat = FMath::Fmod(T * (0.8f + 0.4f * A.Traits.Boldness) + A.Index * 1.7f, 9.f);
		C.Act = Beat < 3.f ? EDinoAct::Threat : Beat < 6.f && A.Species == EDinoSpecies::Triceratops ? EDinoAct::PawGround : EDinoAct::Alert;
		C.HeadRaise = Sp.Predator > 0.f ? 0.5f : -0.2f;
		if (Beat < 1.f && !A.bCalled && T > 0.5f) { Voices.Add({ A.Index, false, 220.f }); A.bCalled = true; }
		A.Mood = EDinoMood::Threatening;
		break;
	}
	case EDinoDoing::Paw: Face(F); C.Act = EDinoAct::PawGround; LookOut(A, F, 1.f); A.Mood = EDinoMood::Threatening; break;
	case EDinoDoing::Bluff:
	case EDinoDoing::Charge:
	{
		if (A.Species == EDinoSpecies::Ankylosaurus)
		{
			C.bFaceTarget = true; C.FaceYawDeg = MindYaw(Me - A.Goal);
			C.Act = EDinoAct::Attack; C.ActTarget = FVector(A.Goal.X, A.Goal.Y, A.Body.Pos.Z + 60.f);
			C.Urgency = 1.f; C.Tension = 1.f;
			A.Mood = EDinoMood::Threatening;
			break;
		}
		// Only small corrections are possible at this mass and speed: a trunk between the two saves the hunter.
		const FVector2f Dir = (A.Goal - Me).GetSafeNormal();
		A.Heading = Dir;
		C.MoveDir = FVector(Dir.X, Dir.Y, 0);
		C.SpeedMS = Sp.RunMS * (A.Do == EDinoDoing::Bluff ? 0.7f : 1.f) * Lame;
		C.Urgency = 1.f; C.Tension = 1.f; C.HeadRaise = -0.4f;
		A.Mood = EDinoMood::Attacking;
		if (A.Do == EDinoDoing::Charge && !A.bStruck)
		{
			const FVector2f M((float)Man.Feet.X, (float)Man.Feet.Y);
			const FVector2f X = Man.bPresent && Man.bAlive && A.Focus == 0 ? M : A.Focus > 0 && A.Seen[A.Focus].Agent >= 0 ? Agents[A.Seen[A.Focus].Agent].Pos2() : A.Goal;
			const FVector2f D = (X - Me) * 0.01f;
			if (D.Size() < Sp.ReachM * A.Traits.Scale + 0.45f * A.Body.SpeedMS + 0.5f && FVector2f::DotProduct(D.GetSafeNormal(), MindDir(A.Body.YawDeg)) > 0.7f) A.DoStep = 1;
		}
		if (A.DoStep == 1) { C.Act = EDinoAct::Attack; C.ActTarget = FVector(A.Goal.X, A.Goal.Y, A.Body.Pos.Z + 100.f); if (A.Body.Act == EDinoAct::Attack && A.Body.bActDone) A.DoStep = 2; }
		break;
	}
	case EDinoDoing::Recover: C.Act = T < 1.2f && A.Reactions[(int32)EDinoDoing::Charge] > 0 ? EDinoAct::Stumble : EDinoAct::None; C.Tension = 0.8f; A.Mood = EDinoMood::Alert; if (T > 2.f) LookOut(A, F, 0.7f); break;
	case EDinoDoing::TailGuard:
		// The club points at the danger, the head looks back along the flank.
		C.bFaceTarget = true;
		C.FaceYawDeg = MindYaw(Me - F);
		C.Urgency = 0.8f; C.Crouch = 0.35f; LookOut(A, F, 1.f);
		C.Act = FMath::Fmod(T, 7.f) < 4.8f ? EDinoAct::Threat : EDinoAct::Alert;
		if (A.DoStep >= 2 && T > 1.5f && T < 7.f && FMath::Abs(FRotator3f::NormalizeAxis(A.Body.YawDeg - C.FaceYawDeg)) < 35.f)
		{
			const FVector2f Dir = (A.DoStep == 2 ? F - Me : Me - F).GetSafeNormal();
			if (A.DoStep == 3 || MindDist(F, Me) > Sp.ReachM * A.Traits.Scale)
			{
				C.MoveDir = FVector(Dir.X, Dir.Y, 0);
				C.SpeedMS = Sp.WalkMS * (A.DoStep == 2 ? 0.45f : 0.7f);
			}
		}
		A.Mood = EDinoMood::Threatening;
		break;
	case EDinoDoing::Press: C.Crouch = 1.f; C.Act = EDinoAct::Alert; C.HeadRaise = -0.6f; LookOut(A, F, 0.6f); A.Mood = EDinoMood::Alarmed; break;
	case EDinoDoing::Ring:
	{
		// The grown ones stand around the young with the horns outward.
		FVector2f Mid = H.Centroid;
		int32 Y = 0;
		FVector2f Sum = FVector2f::ZeroVector;
		for (int32 i : H.Members) if (Agents[i].Young()) { Sum += Agents[i].Pos2(); ++Y; }
		if (Y) Mid = Sum / (float)Y;
		int32 Rank = 0, Num = 0;
		for (int32 i : H.Members) { if (Agents[i].Young()) continue; if (i == A.Index) Rank = Num; ++Num; }
		const float Yaw = MindYaw(F - Mid) + (Num > 1 ? (Rank - (Num - 1) * 0.5f) * FMath::Min(75.f, 300.f / Num) : 0.f);
		const FVector2f Slot = Mid + MindDir(Yaw) * (4.f + Num * 1.2f) * 100.f;
		if (MindDist(Slot, Me) > 2.5f) MoveTo(A, Slot, Sp.TrotMS, 0.6f, false);
		else { Face(Me + MindDir(Yaw) * 1000.f); C.Act = FMath::Fmod(T + A.Index, 8.f) < 3.f ? EDinoAct::Threat : EDinoAct::Alert; }
		LookOut(A, F, 0.9f);
		A.Mood = EDinoMood::Threatening;
		break;
	}
	case EDinoDoing::Flee:
	{
		FVector2f Goal = A.Goal;
		// Bends into the common arc during the first seconds.
		const float Bend = H.FleeCurve * FMath::Exp(-T / 7.f);
		const FVector2f Dir = MindRot((Goal - Me).GetSafeNormal(), Bend);
		const bool bPath = T > 2.5f;
		FVector2f To = bPath && FMath::Abs(Bend) < 12.f ? Goal : Me + Dir * 1800.f;
		if (A.Species == EDinoSpecies::Gallimimus && H.Members.Num() > 3 && T > 1.2f)
		{
			// The flock closes around its young: chicks aim for the middle, the old ones keep to the rim and wait for no one else.
			const float Off = MindDist(H.Centroid, Me);
			if (A.Young() && Off > 3.f && Off < 60.f) To = FMath::Lerp(To, H.Centroid + Dir * 1400.f, 0.65f);
		}
		// Nobody runs into the man who stands in the way: they part and pass him at some distance.
		bool bAround = false;
		if (Man.bPresent && Man.bAlive)
		{
			const FVector2f M((float)Man.Feet.X, (float)Man.Feet.Y), V = (To - Me).GetSafeNormal(), R = (M - Me) * 0.01f, Left(-V.Y, V.X);
			const float Along = FVector2f::DotProduct(R, V), Off = FVector2f::DotProduct(R, Left), Room = 8.f + Sp.LengthM * 0.8f;
			if (Along > 0.f && Along < 48.f && FMath::Abs(Off) < Room)
			{
				To = M - Left * (Off >= 0.f ? Room : -Room) * 100.f + V * 400.f;
				bAround = true;
			}
		}
		MoveTo(A, To, Sp.RunMS * A.Pace * Lame, 1.f, bPath && !bAround, 0.7f, 0.f);
		C.HeadRaise = 0.2f;
		if (A.Species == EDinoSpecies::Gallimimus && Man.bPresent && Man.bAlive && A.Body.SpeedMS > 7.f && Time - H.PastTime > 25.0)
		{
			const float Near = MindDist(FVector2f((float)Man.Feet.X, (float)Man.Feet.Y), Me);
			if (Near < 40.f) { Herds[A.Herd].PastTime = Time; Emit(TEXT("flock_past"), A, FString::FromInt(H.Members.Num()), Near); }
		}
		if (A.Species == EDinoSpecies::Gallimimus && T > 3.f && FMath::Fmod(T + A.Index * 1.7f, 6.5f) < 1.1f) LookOut(A, F, 0.75f);   // a glance over the shoulder in full run
		C.Tension = 1.f;
		A.Mood = A.Pain > 0.3f ? EDinoMood::Wounded : EDinoMood::Fleeing;
		break;
	}
	case EDinoDoing::LookBack: Face(A.Look); C.Act = EDinoAct::Alert; C.HeadRaise = 0.9f; LookOut(A, A.Look, 1.f); A.Mood = EDinoMood::Alert; break;

	case EDinoDoing::Follow:
	{
		// Walks in the hunter's own steps. It knows only the track and what its senses tell.
		int32 Near = -1;
		float Best = FMath::Square(6000.f);
		for (int32 i = Crumbs.Num() - 1; i >= 0; --i)
		{
			const float D = FVector2f::DistSquared(Crumbs[i].P, Me);
			if (D < Best) { Best = D; Near = i; }
		}
		if (Near < 0) { A.DoEnd = Time; break; }
		const float Ahead = (Crumbs.Num() - 1 - Near) * 2.f;
		const float D = Time - A.Seen[0].Time < 8.0 ? FMath::Min(MindDist(A.Seen[0].At, Me), Ahead + 4.f) : Ahead;
		A.Mood = EDinoMood::Stalking;
		if (D < A.Hold) { C.Act = EDinoAct::Alert; C.Crouch = 0.3f; LookOut(A, Crumbs.Last().P, 0.9f); break; }
		const int32 Go = FMath::Min(Near + 3 + (int32)(Sp.LengthM * 0.4f), Crumbs.Num() - 1);
		const float V = D > A.Hold * 2.f ? Sp.BriskMS * 1.25f : Sp.WalkMS;
		MoveTo(A, Crumbs[Go].P, V, 0.3f, false);
		if (FMath::Fmod(T, 11.f) < 3.f) { C.Act = EDinoAct::Sniff; C.ActStrength = 0.f; C.HeadRaise = -0.8f; }
		break;
	}
	case EDinoDoing::Circle:
	{
		// Around the hunter at the wanted distance, toward the side where the wind comes from him.
		const FVector2f M = A.Seen[0].At;
		const FVector2f Out = (Me - M).GetSafeNormal();
		const float D = MindDist(M, Me);
		const float Off = FMath::FindDeltaAngleDegrees(MindYaw(Out), MindYaw(Air.WindDir));
		if (FMath::Abs(Off) > 30.f && Air.Wind > 0.6f) A.Side = Off > 0.f ? 1.f : -1.f;
		const float Arc = FMath::RadiansToDegrees(14.f / FMath::Max(A.Hold, 12.f));
		const FVector2f P = M + MindRot(Out, A.Side * Arc) * FMath::Lerp(D, A.Hold, 0.35f) * 100.f;
		MoveTo(A, P, FMath::Fmod(T, 13.f) < 9.f ? Sp.BriskMS : 0.f, 0.35f, false);
		LookOut(A, M, 0.8f);
		C.Crouch = Sp.LengthM < 5.f ? 0.4f : 0.15f;
		A.Mood = EDinoMood::Stalking;
		break;
	}
	case EDinoDoing::Stalk:
	{
		const FVector2f G = A.Target == -1 ? A.Seen[0].At : A.Goal;
		const float D = MindDist(G, Me);
		const float Stop = A.Target == -1 ? A.Hold : 3.f;
		if (D < Stop) { A.DoEnd = FMath::Min(A.DoEnd, Time); C.Act = EDinoAct::Alert; LookOut(A, G, 1.f); break; }
		// A long way to meat is covered at a trot with stops to smell; the last hundred metres are slow and silent.
		const float Far = FMath::Lerp(Sp.BriskMS * 1.15f, Sp.TrotMS * 0.92f, FMath::Clamp(A.Hunger * 1.5f - 0.2f, 0.f, 1.f) * FMath::Clamp(A.Breath * 1.6f - 0.3f, 0.f, 1.f));
		const float Slow = A.Target == -2 ? FMath::Lerp(90.f, 38.f, A.Hunger) : 90.f;      // dead meat does not run away: only the last steps are careful
		const float V = D > 330.f && A.Target == -2 ? Far : D > 220.f ? Sp.BriskMS * 1.15f : D > Slow ? Sp.BriskMS : Sp.WalkMS;
		MoveTo(A, G, V, 0.3f, true, 0.f, 0.7f);
		LookOut(A, A.Look, 0.6f);
		C.Crouch = D < 90.f ? 0.35f : 0.f;
		A.Mood = EDinoMood::Stalking;
		break;
	}
	case EDinoDoing::Rush:
	{
		const FVector2f P = TargetPos(A), V = TargetVel(A);
		const float D = MindDist(P, Me);
		const float Lead = FMath::Clamp(D / FMath::Max(A.Body.SpeedMS, 4.f), 0.f, 1.6f);
		MoveTo(A, P + V * Lead, Sp.RunMS * Lame, 1.f, D > 40.f, 1.f, 0.f);
		C.Tension = 1.f;
		LookOut(A, P, 0.8f);
		A.Mood = EDinoMood::Attacking;
		break;
	}
	case EDinoDoing::Strike:
		if (A.Species == EDinoSpecies::Ankylosaurus) { C.bFaceTarget = true; C.FaceYawDeg = MindYaw(Me - A.Goal); }
		else { Face(A.Goal); const FVector2f Dir = (TargetPos(A) - Me).GetSafeNormal(); if (Sp.Predator > 0.f) { C.MoveDir = FVector(Dir.X, Dir.Y, 0); C.SpeedMS = FMath::Max(1.f, A.Body.SpeedMS * 0.9f); C.bFaceTarget = false; } }
		C.Act = EDinoAct::Attack; C.ActTarget = FVector(A.Goal.X, A.Goal.Y, A.Body.Pos.Z + 100.f); C.Urgency = 1.f; C.Tension = 1.f;
		A.Mood = EDinoMood::Attacking;
		break;
	default: break;
	}
	// The contact call of a calm animal: the head comes up, the others and the hunter hear it.
	if (Time < A.CallTill && A.Do <= EDinoDoing::Scratch && A.Do != EDinoDoing::Sleep) { C.Act = EDinoAct::Call; C.HeadRaise = 0.6f; C.SpeedMS = 0.f; }
	if (A.Pain > 0.45f && A.Mood <= EDinoMood::Alarmed) A.Mood = EDinoMood::Wounded;
}
