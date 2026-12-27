// A simple kinematic body for tests, for the run ahead before a scene and for animals that are far out of sight.
// It has the inertia, turning circle and obstacles of the species but no legs.
#include "DinoMind.h"

static float KinematicActSeconds(EDinoAct A)
{
	switch (A)
	{
	case EDinoAct::Attack: return 1.3f;
	case EDinoAct::RearUp: return 6.f;
	case EDinoAct::Call: return 2.4f;
	case EDinoAct::Threat: return 3.f;
	case EDinoAct::Shake: return 2.6f;
	case EDinoAct::Scratch: return 5.f;
	case EDinoAct::GetUp: return 4.f;
	case EDinoAct::LieDown: return 5.f;
	case EDinoAct::Flinch: return 0.6f;
	case EDinoAct::Stumble: return 1.6f;
	default: return 1e9f;
	}
}

void FDinoSim::MoveBody(FDinoAgent& A)
{
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const FDinoSpeciesMind& Sp = *A.Sp;
	FDinoMotionState& B = A.Body;
	const FDinoMotionCommand& C = A.Cmd;
	A.PrevPos = B.Pos;
	A.PrevYaw = B.YawDeg;
	B.bStrikeFrame = B.bBlocked = false;

	if (C.Act != B.Act) { B.Act = C.Act; B.ActTime = 0.f; B.bActDone = false; }
	const float Before = B.ActTime;
	B.ActTime += DT;
	if (B.Act == EDinoAct::Attack && Before < 0.45f && B.ActTime >= 0.45f) B.bStrikeFrame = true;
	if (B.ActTime >= KinematicActSeconds(B.Act)) B.bActDone = true;
	if ((B.Act == EDinoAct::LieDown || B.Act == EDinoAct::Sleep) && B.ActTime > 2.f) A.bLying = true;
	if (B.Act == EDinoAct::GetUp && B.bActDone) A.bLying = false;
	B.bDown = A.bLying || A.bDead;

	const float Size = FMath::Max(A.Traits.Scale, 0.3f);
	float Want = FVector2D(C.MoveDir.X, C.MoveDir.Y).IsNearlyZero() || B.bDown ? 0.f : C.SpeedMS;
	const float Yaw = FMath::DegreesToRadians(B.YawDeg);
	const FVector2f Fwd(FMath::Cos(Yaw), FMath::Sin(Yaw));
	// Uphill and water cost speed; out of breath it is a trot at best.
	const FVector2f P = A.Pos2();
	const float Rise = (Map.Height(P.X + Fwd.X * 150.f, P.Y + Fwd.Y * 150.f) - Map.Height(P.X, P.Y)) / 150.f;
	const float Deep = Map.WaterDepth(P.X, P.Y) * 0.01f / (Sp.HipM * Size);
	float Max = Sp.RunMS * (0.75f + 0.25f * FMath::Min(1.f, Size)) * (1.f - 0.65f * A.Leg) * (1.f - 0.5f * (1.f - FMath::Clamp(A.Blood * 1.6f, 0.f, 1.f)));
	Max *= FMath::Clamp(1.f - 0.9f * FMath::Max(0.f, Rise), 0.35f, 1.f) * FMath::Clamp(1.f - 0.75f * Deep, 0.2f, 1.f);
	Max = FMath::Min(Max, FMath::Lerp(Sp.TrotMS * 0.8f, Sp.RunMS, FMath::Clamp(A.Breath * 4.f, 0.f, 1.f)));
	Want = FMath::Min(Want, Max);

	float WantYaw = B.YawDeg;
	const bool bSide = C.bFaceTarget && Want < Sp.WalkMS * 1.3f;
	if (C.bFaceTarget && (bSide || Want <= 0.f)) WantYaw = C.FaceYawDeg;
	else if (Want > 0.f) WantYaw = FMath::RadiansToDegrees(FMath::Atan2((float)C.MoveDir.Y, (float)C.MoveDir.X));
	const float Delta = FMath::FindDeltaAngleDegrees(B.YawDeg, WantYaw);
	const float Turn = FMath::Lerp(Sp.TurnDeg, Sp.RunTurnDeg, FMath::Clamp(B.SpeedMS / Sp.RunMS, 0.f, 1.f)) * (0.45f + 0.75f * C.Urgency);
	const bool bTurns = C.bFaceTarget || Want > 0.f;
	if (bTurns && !B.bDown) B.YawDeg = FMath::UnwindDegrees(B.YawDeg + FMath::Clamp(Delta, -Turn * DT, Turn * DT));
	if (!bSide && FMath::Abs(Delta) > 25.f) Want *= FMath::Clamp(FMath::Cos(FMath::DegreesToRadians(FMath::Abs(Delta))) * 1.1f, 0.12f, 1.f);

	const float Acc = Sp.AccelMS2 * (0.35f + 0.9f * C.Urgency) * (Want < B.SpeedMS ? 1.7f : 1.f);
	B.SpeedMS = FMath::FInterpConstantTo(B.SpeedMS, Want, DT, Acc);
	const float NewYaw = FMath::DegreesToRadians(B.YawDeg);
	FVector2f Dir(FMath::Cos(NewYaw), FMath::Sin(NewYaw));
	if (bSide && Want > 0.f) Dir = FVector2f((float)C.MoveDir.X, (float)C.MoveDir.Y).GetSafeNormal();
	FVector2f Q = P + Dir * (B.SpeedMS * 100.f * DT);

	if (B.SpeedMS > 0.05f)
	{
		const float R = Sp.RadiusM * Size * 80.f;
		TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
		Map.QueryTrunks(FVector2D(Q), R, Near);
		for (const FDinoTrunk* T : Near)
		{
			if (T->Kind == 4 && T->RadiusCm < Sp.HipM * 25.f) continue;
			const FVector2f D = Q - FVector2f(T->Base.X, T->Base.Y);
			const float L = FMath::Max(D.Size(), 1.f), In = T->RadiusCm + R - L;
			if (In <= 0.f) continue;
			const float Head = -FVector2f::DotProduct(D / L, Dir);
			if (B.SpeedMS > 3.f && Head > 0.6f && T->RadiusCm > 9.f) { B.bBlocked = true; B.SpeedMS = 0.f; }
			else if (Head > 0.85f) B.bBlocked = true;
			Q += D / L * In;
		}
		const float D = Map.WaterDepth(Q.X, Q.Y) * 0.01f;
		if (D > Sp.WadeM * Size + 0.7f && D > Map.WaterDepth(P.X, P.Y) * 0.01f) { Q = P; B.SpeedMS *= 0.3f; B.bBlocked = true; }
		if (!Map.InsidePlayable(Q.X, Q.Y, -2000.f)) { Q = P; B.bBlocked = true; }
	}
	const float Z = Map.Ground(Q.X, Q.Y, Env.Ice > 0.75f && A.Traits.MassKg < 150.f);
	const FVector New(Q.X, Q.Y, Z);
	B.Velocity = (New - B.Pos) / DT;
	A.Moved += (float)FVector::Dist2D(New, B.Pos) * 0.01f;
	B.Pos = New;

	const bool bHeadLow = B.Act == EDinoAct::Graze || B.Act == EDinoAct::Drink || B.Act == EDinoAct::Eat || B.bDown;
	const float EyeM = (B.Act == EDinoAct::RearUp ? Sp.EyeHighM : bHeadLow ? Sp.EyeM * 0.35f : FMath::Lerp(Sp.EyeM, Sp.EyeHighM, FMath::Max(0.f, C.HeadRaise) * 0.7f)) * Size;
	B.HeadPos = B.Pos + FVector(Dir.X, Dir.Y, 0) * Sp.LengthM * Size * 30.f + FVector(0, 0, EyeM * 100.f);
	B.EyePos = B.HeadPos;
	float HeadYaw = B.YawDeg;
	if (C.LookWeight > 0.f)
	{
		const FVector To = C.LookAt - B.HeadPos;
		HeadYaw += FMath::Clamp(FMath::FindDeltaAngleDegrees(B.YawDeg, (float)FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X))), -110.f, 110.f) * C.LookWeight;
	}
	B.HeadDir = FRotator(0.f, HeadYaw, 0.f).Vector();
}

void FDinoSim::Physiology(FDinoAgent& A, float Hours)
{
	const FDinoSpeciesMind& Sp = *A.Sp;
	// Hours follow the clock; what the body does now follows real seconds.
	const float V = A.Body.SpeedMS;
	const bool bRest = A.Do == EDinoDoing::Rest || A.Do == EDinoDoing::Sleep;
	A.Hunger += Hours / Sp.HungerHours * (bRest ? 0.6f : 1.f);
	A.Thirst += Hours / Sp.ThirstHours * (1.f + FMath::Clamp((Air.TempC - 15.f) / 15.f, 0.f, 1.f)) * (bRest ? 0.7f : 1.f);
	A.Tired += bRest ? 0.f : Hours / 13.f * (1.f + FMath::Clamp(V / Sp.TrotMS, 0.f, 2.f));
	const float Fast = V / FMath::Max(Sp.RunMS, 1.f);
	if (Fast > 0.55f) A.Breath -= DT / Sp.SprintSec * FMath::Square((Fast - 0.35f) / 0.65f);
	else A.Breath += DT / 55.f * (1.f - Fast);
	switch (A.Body.Act)
	{
	case EDinoAct::Graze: if (V < 0.3f) { A.Hunger -= DT * MIND_TUNE("GrazeRate", 0.0045f); Food[FDinoSpots::Get().Index(A.Pos2())] += DT * A.Traits.MassKg * 1.0e-7f; } break;
	case EDinoAct::Drink: A.Thirst -= DT * MIND_TUNE("DrinkRate", 0.022f); break;
	case EDinoAct::Sleep: A.Tired -= DT * 0.0024f; break;
	case EDinoAct::LieDown: A.Tired -= DT * 0.0015f; break;
	default: break;
	}
	A.Hunger = FMath::Clamp(A.Hunger, 0.f, 1.f);
	A.Thirst = FMath::Clamp(A.Thirst, 0.f, 1.f);
	A.Tired = FMath::Clamp(A.Tired, 0.f, 1.f);
	A.Breath = FMath::Clamp(A.Breath, 0.f, 1.f);
	A.ManFear = FMath::Max(0.05f * A.Traits.Caution, A.ManFear - Hours / 40.f);
	if (!A.bOwnBody) return;
	A.Pain = FMath::Max(0.f, A.Pain - DT / 150.f);
	if (A.Bleed > 0.f)
	{
		A.Blood -= A.Bleed * DT * (0.6f + Fast);
		A.Bleed = FMath::Max(0.f, A.Bleed - DT * 0.00001f);
		if (A.Blood <= 0.f) Kill(A.Index, A.ShotTime > -500.0);
	}
}

void FDinoSim::ResolveStrike(FDinoAgent& A)
{
	if (!A.Body.bStrikeFrame) return;
	const float Yaw = FMath::DegreesToRadians(A.Body.YawDeg);
	FVector2f Dir(FMath::Cos(Yaw), FMath::Sin(Yaw));
	if (A.Species == EDinoSpecies::Ankylosaurus) Dir *= -1.f;   // the club
	const FVector2f P = A.Pos2();
	const float Reach = A.Sp->ReachM * A.Traits.Scale;
	auto InReach = [&](const FVector2f& T, float TargetR)
	{
		const FVector2f D = (T - P) * 0.01f;
		const float L = D.Size();
		return L < Reach + TargetR && (L < 1.f || FVector2f::DotProduct(D / L, Dir) > (A.Species == EDinoSpecies::Ankylosaurus ? 0.1f : 0.55f));
	};
	Emit(TEXT("attack"), A, DinoDoingName(A.Do));
	if (Man.bPresent && Man.bAlive && InReach(FVector2f((float)Man.Feet.X, (float)Man.Feet.Y), 0.6f))
	{
		static const float Damage[] = { 0.85f, 0.45f, 1.f, 0.3f, 0.4f, 0.9f, 0.25f };
		const float D = Damage[(int32)A.Species] * A.Rng.FRandRange(0.75f, 1.2f) * FMath::Sqrt(FMath::Max(A.Traits.Scale, 0.3f));
		ManHurts.Add({ A.Index, D });
		Emit(TEXT("player_hit"), A, FString(), D);
		A.bStruck = true;
	}
	if (A.Sp->Predator <= 0.f && A.Do != EDinoDoing::Strike && A.Do != EDinoDoing::Charge) return;
	for (FDinoAgent& B : Agents)
	{
		if (B.bDead || B.Herd == A.Herd || !InReach(B.Pos2(), B.Sp->RadiusM * B.Traits.Scale + 0.3f)) continue;
		if (A.Target >= 0 && B.Index != A.Target && B.Sp->Predator == A.Sp->Predator) continue;
		// Weight against weight, with luck: a bite is not always deadly.
		const float Ratio = FMath::Pow(A.Traits.MassKg / FMath::Max(B.Traits.MassKg, 1.f), 0.45f);
		const float D = FMath::Clamp(MIND_TUNE("BiteDamage", 0.42f) * Ratio * A.Rng.FRandRange(0.5f, 1.5f) * (B.Species == EDinoSpecies::Ankylosaurus ? 0.3f : 1.f), 0.02f, 1.2f);
		A.bStruck = true;
		B.Excite = 1.4f;
		B.Pain = FMath::Min(1.f, B.Pain + D);
		Bites.Add({ B.Index, A.Index, B.Body.Pos + FVector(0, 0, B.Sp->HipM * 80.f), FVector(Dir.X, Dir.Y, 0), D });
		Emit(TEXT("strike"), A, Dino::ToString(B.Species), D);
		if (B.bOwnBody)
		{
			B.Blood -= D;
			B.Bleed += D * 0.006f;
			B.Leg = FMath::Min(1.f, B.Leg + D * 0.4f);
			if (B.Blood <= 0.f) Kill(B.Index, false, A.Index);
		}
		break;
	}
}
