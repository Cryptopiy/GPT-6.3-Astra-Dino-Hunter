// From "I want to be there" to a wanted velocity: paths, lanes behind a leader, steering round trunks, water and the others.
#include "AI/DinoEcosystem.h"

void FDinoMind::Look(const FVector2D& At, float HeightM) { Wish.bGaze = true; Wish.Gaze = FVector(At, Eco.Map.HeightAt(At) + HeightM * 100.0); }

void FDinoMind::Do(EDinoAct A, float Seconds, const FVector* Target, float Strength)
{
	if (Body->Playing() == A && IDinoBody::Loops(A) && Seconds <= 0) return;
	FDinoActArgs Q; Q.Seconds = Seconds; Q.Strength = Strength; Q.Side = Chance(0.5f) ? 1 : -1; if (Target) { Q.bTarget = true; Q.Target = *Target; }
	if (A == EDinoAct::None) Body->Stop(); else Body->Act(A, Q);
}
void FDinoMind::StandUp() { if (Lying()) Do(EDinoAct::GetUp); }

/** Walks to a goal: straight when nothing is in the way, else along an own path. True when there. */
bool FDinoMind::GoTo(const FVector2D& Goal, float Speed, float Tolerance)
{
	const float D = DistM(Pos(), Goal);
	if (D <= Tolerance) { Halt(); Path.Reset(); Job.Reset(); return true; }
	if (Lying()) { StandUp(); return false; }
	const int32 Sp = int32(Who.Species);
	if (Job && Job->Done(Now, Eco.bWaitForPaths)) { Path = Job->Get(); Job.Reset(); PathS = 0; if (!Path->bComplete || Path->P.Num() < 2) { Path.Reset(); } }
	if (Path && DistM(PathGoal, Goal) < FMath::Max(3.f, D * 0.12f)) { if (!Along(Path, PathS, Speed, 0.f)) return false; }
	const bool bStraight = D < 32.f && Eco.Nav.LineCost(Sp, Pos(), Goal) > 0.f;
	if (bStraight) { Path.Reset(); Job.Reset(); Head(Goal - Pos(), D < 3.f ? FMath::Min(Speed, P->Walk * 0.8f) : Speed); return false; }
	if (!Job && (Now - PathAsked > 1.5 || DistM(PathGoal, Goal) > FMath::Max(3.f, D * 0.12f)) && Now - PathAsked > 0.5)
	{
		FDinoPathQuery Q; Q.Species = Sp; Q.From = Pos(); Q.To = Goal; Q.Seed = Who.Id + Rand.RandHelper(4); Q.Avoid = G().Danger;
		if (Now < JamTill) { FDinoDangerSpot S; S.P = JamAt; S.R = 900.f; S.W = 9.f; Q.Avoid.Add(S); }
		if (const FDinoBelief* B = MainDanger()) if (InDanger()) { FDinoDangerSpot S; S.P = B->Where; S.R = 3500.f + B->Err * 50.f; S.W = 6.f; Q.Avoid.Add(S); }
		Job = Eco.Nav.Request(Q, Now); PathGoal = Goal; PathAsked = Now;
	}
	if (!Path) { if (Speed > P->Trot) Head(Goal - Pos(), Speed); else if (WantSpeed > Speed * 0.5f) WantSpeed *= 0.8f; }
	return false;
}

/** Follows a shared or own path from station S (m), Lateral m beside it. True at the end. */
bool FDinoMind::Along(const FDinoPathPtr& Way, float& S, float Speed, float Lateral)
{
	if (!Way || Way->P.Num() < 2) return true;
	S = Way->Project(Pos(), S);
	const float Ahead = FMath::Max(3.5f, P->Length * 0.55f + Body->SpeedMs() * 1.3f);
	if (S >= Way->Length - 1.2f || (S >= Way->Length - 8.f && DistM(Pos(), Way->P.Last()) < 3.f)) return true;
	const float T = FMath::Min(Way->Length, S + Ahead); FVector2D Q = Way->At(T);
	if (Lateral != 0.f)
	{
		const FVector2D Tan = (Way->At(FMath::Min(Way->Length, T + 3)) - Way->At(FMath::Max(0.f, T - 3))).GetSafeNormal(), Nrm(-Tan.Y, Tan.X); float L = Lateral;
		for (int32 k = 0; k < 3; ++k) { const FVector2D W = Q + Nrm * L * 100.0; if (Eco.Nav.CostAt(int32(Who.Species), W) && Eco.Nav.CostAt(int32(Who.Species), W) < 70) { Q = W; break; } L *= 0.4f; }
	}
	Head(Q - Pos(), Speed); return false;
}

void FDinoMind::Steer(float Dt)
{
	const int32 Sp = int32(Who.Species); FDinoPointBody* Pt = Body->Actor() ? nullptr : static_cast<FDinoPointBody*>(Body.Get());
	if (Now < WayOutTill) { WantDir = WayOut; WantSpeed = P->Walk * 0.8f; Wish.bFace = false; }
	const bool bTight = Now < JamTill && DistM(Pos(), JamAt) < 25.f; if (bTight && WantSpeed > P->Walk && Task != EDinoTask::Flee && Task != EDinoTask::Rush) WantSpeed = P->Walk;   // slowly through the narrow place
	if (WantSpeed < 0.05f || WantDir.IsNearlyZero()) { RoundT = FMath::Max(0.f, RoundT - 0.5f * Dt); Wish.Vel = FVector2D::ZeroVector; SteerOff = 0; StuckAt = Now; StuckPos = Pos(); return; }
	if (Now >= NextSteer)
	{
		const bool bFast = Body->SpeedMs() > 2.5f; NextSteer = Now + (Lod == 0 ? (bFast ? 0.08 : 0.14) : Lod == 1 ? 0.3 : 1.0);
		const float Sm = FMath::Max(Body->SpeedMs(), WantSpeed * 0.6f), Reach = bTight ? 4.5f : FMath::Clamp(Sm * 1.6f + P->Length * 0.5f, 3.5f, 26.f), HalfW = P->Width * 0.5f * Who.Size;
		static thread_local TArray<FDinoAITrunk> Tr; Tr.Reset();
		if (Lod == 0 || (Lod == 1 && bFast)) { Eco.Map.Trunks(Pos() + WantDir * Reach * 45.0, (Reach * 0.6 + 2.0) * 100.0, Tr); if (Pt) Pt->Near = Tr; } else if (Pt) Pt->Near.Reset();
		struct FNear { FVector2D P, V; float R; }; TArray<FNear, TInlineAllocator<16>> Mates;
		if (Lod < 2) for (const TUniquePtr<FDinoMind>& O : Eco.Minds) if (O->Index != Index && O->Index != Prey && !(Task == EDinoTask::Spar && bSpot && Who.Species == EDinoSpecies::Pachycephalosaurus && O->Index == Partner) && (O->bAlive || !O->bCalf)) { const float D = DistM(Pos(), O->Pos()); if (D < Reach + 6.f) Mates.Add({ O->Pos(), O->Body->Vel, HalfW + O->P->Width * 0.5f * O->Who.Size + 0.35f + O->P->Length * 0.12f }); }
		static const float Off[] = { 0, 12, -12, 26, -26, 42, -42, 62, -62, 85, -85, 112, -112, 145, -145 };
		float Best = -1e9f, BestOff = 0; const float Base = float(FMath::RadiansToDegrees(FMath::Atan2(WantDir.Y, WantDir.X)));
		const float CurCost = Eco.Nav.CostAt(Sp, Pos()) / 16.f; const float Limit = YawLimit > 0 ? 14.f : 180.f;
		for (float O : Off)
		{
			if (FMath::Abs(O) > Limit) break;
			const float Rad = FMath::DegreesToRadians(Base + O); const FVector2D D(FMath::Cos(Rad), FMath::Sin(Rad));
			float S = FMath::Cos(FMath::DegreesToRadians(O)) - 0.0025f * FMath::Abs(FMath::FindDeltaAngleDegrees(Body->Yaw, Base + O)) - 0.004f * FMath::Abs(O - SteerOff);
			for (int32 k = 1; k <= 4; ++k)
			{
				const float L = Reach * k * 0.25f; const uint8 C = Eco.Nav.CostAt(Sp, Pos() + D * L * 100.0);
				if (!C) { if (CurCost > 0) S -= 2.2f * (1.25f - k * 0.25f); } else S -= 0.05f * FMath::Clamp(C / 16.f - 1.5f, 0.f, 6.f);
			}
			for (const FDinoAITrunk& T : Tr)
			{
				if (T.SteppedOverBy(P->Height * Who.Size))
				{
					// can step over it, goes round when that costs little
					const FVector2D Rl = T.P - Pos(); const double Al = FVector2D::DotProduct(Rl, D); if (Al > 0 && Al < 700 && FMath::Abs(Rl.X * D.Y - Rl.Y * D.X) < T.R + HalfW * 60.f) S -= 0.05f;
					continue;
				}
				const FVector2D Rl = T.P - Pos(); const double Al = FVector2D::DotProduct(Rl, D); if (Al < 0 || Al > Reach * 100) continue;
				const float Side_ = float(FMath::Abs(Rl.X * D.Y - Rl.Y * D.X)) * 0.01f, Need = HalfW + T.R * 0.01f + 0.25f;
				if (Side_ < Need) S -= (T.R < 8.f ? 0.35f : 1.6f) * (1.f - Side_ / Need * 0.6f) * (1.15f - float(Al) * 0.01f / Reach);
			}
			for (const FNear& M : Mates)
			{
				const FVector2D V = D * Sm - M.V, Rl = (M.P - Pos()) * 0.01; const double Vv = FMath::Max(0.05, V.SizeSquared()), Tc = FMath::Clamp(FVector2D::DotProduct(Rl, V) / Vv, 0.0, 2.5);
				const float Miss = float((Rl - V * Tc).Size()); if (Miss < M.R) S -= 1.1f * (1.f - Miss / M.R) * (1.f - float(Tc) / 3.5f);
			}
			if (S > Best) { Best = S; BestOff = O; }
		}
		SteerOff = BestOff;
		if (Best < -1.1f && YawLimit <= 0) WantSpeed = FMath::Min(WantSpeed, P->Walk);
	}
	const double A = FMath::Atan2(WantDir.Y, WantDir.X) + FMath::DegreesToRadians(SteerOff);
	Wish.Vel = FVector2D(FMath::Cos(A), FMath::Sin(A)) * WantSpeed;
	// walks but does not get on: take another way
	if (DistM(Pos(), RoundAt) > 8.f) { RoundAt = Pos(); RoundT = 0.f; } else if (WantSpeed > P->Walk * 0.7f && (Task >= EDinoTask::Assess || Task == EDinoTask::Lead || Task == EDinoTask::Follow || DistM(PathGoal, Pos()) > 12.f) && Task != EDinoTask::Feed && Task != EDinoTask::Play && Task != EDinoTask::Spar) RoundT += Dt;
	const bool bRound = RoundT > 13.f; if (bRound) { RoundT = 0.f; Jam = FMath::Max(Jam, 1); JamAt = Pos(); }
	if (!bRound && DistM(Pos(), StuckPos) > 1.2f) { StuckPos = Pos(); StuckAt = Now; }
	else if ((bRound || Now - StuckAt > 6.0) && Body->Playing() != EDinoAct::GetUp)
	{
		++Stuck; Eco.Log(*this, TEXT("stuck"), FString::Printf(TEXT("%s speed %.1f cost %d, %s, goal %.0f m, way %.0f of %.0f"), TaskName(Task), WantSpeed, int32(Eco.Nav.CostAt(Sp, Pos())), bRound ? TEXT("in circles") : TEXT("stands"), DistM(PathGoal, Pos()), PathS, Path ? Path->Length : -1.f));
		Jam = DistM(Pos(), JamAt) < 5.f ? Jam + 1 : 1; JamAt = Pos();
		if (Jam >= 2)
		{
			JamTill = Now + 60.0;
			TArray<FDinoAITrunk> Tr; Eco.Map.Trunks(Pos(), 1100.0, Tr); const float HalfW = P->Width * 0.5f * Who.Size; float Bs = -1e9f;
			for (int32 k = 0; k < 24; ++k)
			{
				const FVector2D D = FVector2D(1, 0).GetRotated(k * 15.0); float Free = 10.f;
				for (const FDinoAITrunk& T : Tr) { const FVector2D Rl = (T.P - Pos()) * 0.01; const double Al = FVector2D::DotProduct(Rl, D); if (Al > 0 && !T.SteppedOverBy(P->Height * Who.Size) && FMath::Abs(Rl.X * D.Y - Rl.Y * D.X) < HalfW + T.R * 0.01) Free = FMath::Min(Free, float(Al)); }
				for (float L : { 2.f, 4.f, 6.f, 8.f }) if (L < Free && !Eco.Nav.CostAt(Sp, Pos() + D * L * 100.0)) Free = L;
				const float S = Free + R(0, 2.5f); if (S > Bs) { Bs = S; WayOut = D; }
			}
			WayOutTill = Now + R(3.f, 5.5f) + Jam * 0.5f;
			if (Jam >= 4 && Task < EDinoTask::Assess) { Thirst *= 0.7f; Itch *= 0.5f; if (G().Plan.bOn && G().Plan.Leader == Index) G().Plan.bOn = false; SetTask(EDinoTask::Idle, TEXT("cannot get there"), 6); WayOutTill = Now + 7; }
		}
		StuckAt = Now; Path.Reset(); Job.Reset(); PathAsked = -1e9; bSpot = false; SteerOff = R(-140, 140); NextSteer = Now + 1.2;
		if (!Eco.Nav.Passable(Sp, Pos()) && Pt) { FVector2D Q = Pos(); if (Eco.Nav.Snap(Sp, Q, 12, Eco.Nav.MainRegion(Sp))) Head(Q - Pos(), P->Walk); }
	}
}
