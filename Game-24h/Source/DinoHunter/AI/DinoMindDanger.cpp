// What an animal does about a danger it believes in: looks, warns the others, walks away, runs, looks back, or stands its ground.
#include "AI/DinoEcosystem.h"


float FDinoMind::FlightDist(const FDinoBelief& B) const
{
	float F = P->FlightDistance * (0.55f + 0.9f * Who.Caution) * (1.25f - 0.5f * Who.Boldness) * (0.88f + 0.24f * float((Who.Id * 37) % 100) / 100.f);
	if (B.What == EDinoWhat::Predator) F *= 1.5f * B.Threat;
	if (B.What == EDinoWhat::Unknown) F *= 0.6f;
	const float Closing = float(FVector2D::DotProduct(B.Vel, (Pos() - B.Where).GetSafeNormal())); F += FMath::Clamp(Closing, 0.f, 6.f) * 5.f;
	if (bCalf) F *= 1.2f;
	if (bWounded) F *= 1.5f;
	if (G().Alive < 2 && P->GroupMin > 1) F *= 1.25f;                 // alone and used to company: nervous
	return F;
}

void FDinoMind::Remember(const FVector2D& Where, float Weight, float RadiusM, uint8 Kind)
{
	for (FDinoDangerSpot& S : G().Danger) if (DistM(S.P, Where) < 70 && S.Kind == Kind) { S.P = FMath::Lerp(S.P, Where, 0.3); S.W = FMath::Max(S.W, Weight); S.Time = Now; return; }
	if (G().Danger.Num() >= 8) G().Danger.RemoveAt(0);
	FDinoDangerSpot S; S.P = Where; S.R = RadiusM * 50.f; S.W = Weight; S.Time = Now; S.Kind = Kind; G().Danger.Add(S);
}
bool FDinoMind::CalfNear(float M) const { for (int32 I : G().Members) { const FDinoMind& O = *Eco.Minds[I]; if (O.bCalf && O.bAlive && DistM(O.Pos(), Pos()) < M) return true; } return false; }

bool FDinoMind::TrunkAhead(float M, float MinR, FDinoAITrunk& Out) const
{
	TArray<FDinoAITrunk> T; const FVector2D F = Forward(); Eco.Map.Trunks(Pos() + F * M * 50.0, M * 50.0 + 150.0, T); double Best = 1e9;
	for (const FDinoAITrunk& K : T)
	{
		if (K.R < MinR || K.SteppedOverBy(P->Height * Who.Size)) continue;
		const FVector2D D = K.P - Pos(); const double Al = FVector2D::DotProduct(D, F); if (Al < 0 || Al > M * 100.0) continue;
		if (FMath::Abs(D.X * F.Y - D.Y * F.X) < K.R + P->Width * 38.0 * Who.Size && Al < Best) { Best = Al; Out = K; }
	}
	return Best < 1e8;
}

// ------------------------------------------------------------------------------------------------ decisions
void FDinoMind::ThinkDanger()
{
	if (Task == EDinoTask::Flee || Task == EDinoTask::LookBack || Task == EDinoTask::Warn || Task == EDinoTask::Charge || Task == EDinoTask::Recover || Task == EDinoTask::Guard) return;   // these end by themselves
	const FDinoBelief* B = MainDanger();
	if (bWounded && Body->WantsToLie() > 0.5f && (!B || DistM(Pos(), B->Where) > 60 || !B->Visible(Now))) { SetTask(EDinoTask::Down, TEXT("too weak to go on")); return; }
	if (Alarm == EDinoAlarm::Calm || !B)
	{
		if (Task == EDinoTask::Assess) { if (Alarm == EDinoAlarm::Calm || (Alarm == EDinoAlarm::Attentive && Now - TaskSince > 6)) { SetTask(EDinoTask::Idle, TEXT("nothing there"), R(1.f, 6.f)); Wish.bGaze = false; } }
		else if (Alarm >= EDinoAlarm::Alarmed) { Patience = R(4.f, 12.f); SetTask(EDinoTask::Assess, TEXT("uneasy")); }
		return;
	}
	const float D = DistM(Pos(), B->Where), Fd = FlightDist(*B), Known = B->Sure * B->Threat; const bool bBeast = B->What == EDinoWhat::Man || B->What == EDinoWhat::Predator;
	const float K = 1.3f - 0.6f * Who.Caution, Panic = FMath::Min(0.95f, DinoAI::Common().Flight * K);

	if (P->Defend > 0.f && Adult() && bBeast && B->Sure > 0.5f && Now > CoolUntil)
	{
		// stands its ground when it is surprised near, has young beside it, or is hurt
		float Reach = P->WarnDistance * (0.65f + 0.7f * Who.Boldness) * (CalfNear(30) ? 1.35f : 1.f) * (bWounded ? 1.6f : 1.f);
		if (D < Reach && Chance(0.55f + 0.5f * P->Defend * Who.Boldness)) { Patience = R(4.f, 13.f) * (1.2f - 0.6f * Who.Boldness); DistAtWarn = D; SetTask(EDinoTask::Warn, *FString::Printf(TEXT("%s at %.0f m"), WhatName(B->What), D)); return; }
	}
	if (P->TailGuard > 0.f && ((bBeast && B->Sure > 0.4f && D < 42.f * (0.7f + 0.6f * Who.Caution)) || (Suspicion > Panic && D < 70.f)) && Now > CoolUntil) { SetTask(EDinoTask::Guard, *FString::Printf(TEXT("%s at %.0f m"), WhatName(B->What), D)); return; }

	const bool bPanic = Suspicion >= Panic && Now - AlarmAt > 0.15 && Now - CauseAt < 12 && (D < FMath::Max(130.f, P->FlightDistance * 2.6f) || (Chance(0.25f) && D < 450.f)), bNear = Known > 0.42f && D < Fd && (B->What != EDinoWhat::Unknown || B->Err < 14.f);
	if (bPanic || bNear)
	{
		// a young one runs to its mother, and with her
		if (bCalf && D > (Task == EDinoTask::Assess ? 6.f : 11.f) && Eco.Minds.IsValidIndex(Mother) && Eco.Minds[Mother]->bAlive && Eco.Minds[Mother]->Task != EDinoTask::Flee) { if (Task != EDinoTask::Assess) SetTask(EDinoTask::Assess, TEXT("hides behind its mother")); return; }
		const float Vigor = FMath::Clamp(0.35f + 0.5f * (1.f - D / FMath::Max(20.f, Fd * 1.6f)) + 0.35f * (Suspicion - 0.5f) + (B->What == EDinoWhat::Predator ? 0.2f : 0.f), 0.25f, 1.f);
		StartFlee(B->Where, Vigor, *FString::Printf(TEXT("%s at %.0f m, %s"), WhatName(B->What), D, bNear ? TEXT("too near") : TEXT("frightened"))); return;
	}
	const bool bLeaving = (Task == EDinoTask::Lead || Task == EDinoTask::Follow) && G().Plan.bOn && G().Plan.Need == EDinoNeed::Safety;
	if (bLeaving) return;
	if (Task == EDinoTask::Assess)
	{
		// seen enough: better be somewhere else, without haste
		if (Alarm == EDinoAlarm::Attentive && Now - TaskSince > Patience && !B->Visible(Now) && Now - CauseAt > 3)
		{
			if (Nerves > 0.3f && !bCalf && !G().Plan.bOn && Chance(0.35f + 0.5f * Nerves)) { if (GoAway(B->Where, TEXT("does not trust the place"))) { Suspicion *= 0.7f; return; } }
			if (Nerves > 0.3f && Chance(0.6f * Nerves + 0.2f)) { Patience += R(5, 20); return; }
			// looked, listened, nothing more came of it
			Suspicion *= 0.45f; Dismissed = Now; SetAlarm(EDinoAlarm::Calm); SetTask(EDinoTask::Idle, TEXT("it was nothing"), R(0.5f, 5.f)); Wish.bGaze = false; return;
		}
		if (Alarm == EDinoAlarm::Attentive && B->Visible(Now) && D > Fd * 1.25f && Now - TaskSince > Patience * 1.6f)
		{
			// sees it, far enough, it does nothing: goes back to the others or to its own business, with one eye on it
			Dismissed = Now; Nerves = FMath::Max(Nerves, 0.3f);
			if (G().Alive > 1 && DistM(Pos(), G().Centre) > 45) { SetTask(EDinoTask::Regroup, TEXT("leaves it standing there"), 90); return; }
			if (!bCalf && !G().Plan.bOn && Chance(0.45f + 0.3f * Who.Caution) && GoAway(B->Where, TEXT("makes room"))) return;
			SetTask(EDinoTask::Idle, TEXT("keeps an eye on it"), R(1, 4)); return;
		}
		if (Alarm >= EDinoAlarm::Alarmed && Now - TaskSince > Patience && Known > 0.3f && D < Fd * 2.4f && !bCalf && !G().Plan.bOn && Chance(0.5f)) GoAway(B->Where, TEXT("moves off"));
		return;
	}
	if (G().Plan.bOn && G().Plan.Need == EDinoNeed::Safety && JoinSerial == G().Plan.Serial && Now < JoinAt) return;
	if (Alarm == EDinoAlarm::Attentive && CauseAt <= Dismissed) return;
	Patience = R(4.f, 15.f) * (1.4f - 0.8f * Who.Caution);
	SetTask(EDinoTask::Assess, *FString::Printf(TEXT("%s about %.0f m away"), WhatName(B->What), D));
}

/** Leaves at a walk, the group may come along. */
bool FDinoMind::GoAway(const FVector2D& From, const TCHAR* Reason)
{
	const FVector2D Dir = PickFlight(From, R(130, 240)); FVector2D Goal = Pos() + Dir * R(130, 240) * 100.0;
	if (!Eco.Nav.Snap(int32(Who.Species), Goal, 16, Eco.Nav.Region(int32(Who.Species), Pos()))) return false;
	Remember(From, 1.6f, 110.f, 1);
	SetPlan(EDinoNeed::Safety, Goal, P->Travel * R(0.95f, 1.35f), Reason);
	if (!bCalf && Chance(0.4f)) Speak(EDinoAct::Call, TEXT("contact"), P->ContactCallDb, false, 4.f);
	return true;
}

/** The best direction out of here, as this species sees it. */
FVector2D FDinoMind::PickFlight(const FVector2D& From, float Len)
{
	const int32 Sp = int32(Who.Species); const FVector2D Away = (Pos() - From).GetSafeNormal(); const double Z0 = Eco.Map.HeightAt(Pos()); float Bs = -1e9f; FVector2D Best = Away;
	const FDinoGroup& Gr = G(); const bool bRunsAlready = Now - Gr.FleeAt < 7.0; const float A0 = R(0, 22);
	for (int32 k = 0; k < 16; ++k)
	{
		const FVector2D D = Away.GetRotated(A0 + k * 22.5f); const float Along_ = float(FVector2D::DotProduct(D, Away));
		float S = P->FleeArc > 0 ? 1.1f - FMath::Abs(FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(Along_, -1.f, 1.f))) - 48.f) / 60.f : 1.3f * Along_;
		if (Along_ < -0.35f) S -= 1.5f;
		int32 Free = 0; float Tr = 0; int32 n = 0;
		for (float L : { 12.f, 30.f, 60.f, 100.f, 160.f, 230.f }) { if (L > Len * 1.1f && n > 2) break; const FVector2D Q = Pos() + D * L * 100.0; ++n; const uint8 C = Eco.Nav.CostAt(Sp, Q); if (C) ++Free; else if (L < 40) S -= 1.1f; Tr += Eco.Map.Trees[FDinoAIMap::CellAt(Q)] / 255.f; S -= C > 80 ? 0.15f : 0.f; }
		S += 0.9f * Free / FMath::Max(1, n) + P->FleeCover * (Tr / FMath::Max(1, n) - 0.35f) * 1.6f;
		const FVector2D E = Pos() + D * Len * 70.0; S += P->FleeUphill * FMath::Clamp(float(Eco.Map.HeightAt(E) - Z0) * 0.01f / (Len * 0.12f), -1.f, 1.2f);
		S -= 0.35f * FMath::Clamp((DistM(E, Gr.Home) - Gr.HomeR) / 200.f, 0.f, 2.f) + 0.8f * Gr.Fear(E, Now);
		if (bRunsAlready) S += P->FleeCohesion * 1.3f * float(FVector2D::DotProduct(D, Gr.FleeDir));
		S += R(0.f, 0.45f); if (S > Bs) { Bs = S; Best = D; }
	}
	return Best;
}

void FDinoMind::StartFlee(const FVector2D& From, float Vigor, const TCHAR* Reason)
{
	FDinoGroup& Gr = G(); if (Lying()) StandUp();
	FleeFrom = From; FleeVigor = Vigor; FleeStart = Pos(); FleeRun = 0; FleeLen = P->FleeDistance * R(0.6f, 1.35f) * (0.6f + 0.7f * Vigor); ++Flights; PassBest = 1e9f; bPassTold = false;
	if (bCalf && Eco.Minds.IsValidIndex(Mother) && Eco.Minds[Mother]->bAlive) FleeLen = 1e4f;   // as far as the mother runs
	FleeDir = PickFlight(From, FleeLen);
	if (Now - Gr.FleeAt > 7.0) { Gr.FleeLead = Index; Gr.FleeSide = Chance(0.5f) ? 1.f : -1.f; if (P->FleeArc > 0) { const float Cr = float(FVector2D::CrossProduct((Pos() - From).GetSafeNormal(), FleeDir)); Gr.FleeSide = Cr >= 0 ? 1.f : -1.f; if (Chance(0.3f)) Gr.FleeSide = -Gr.FleeSide; } Gr.FleeDir = FleeDir; Gr.FleeFrom = From; }
	Gr.FleeAt = Now; Gr.Trouble = Now; Nerves = FMath::Min(1.f, Nerves + 0.25f + 0.35f * Vigor); Gr.Plan.bOn = false; Gr.NextPlan = Now + R(60, 140);
	SetTask(EDinoTask::Flee, Reason); SeenMan = FMath::Max(SeenMan, 0.f); Partner = -1;
	Eco.Log(*this, TEXT("flee"), FString::Printf(TEXT("%.0f m, vigor %.2f, heading %.0f"), FleeLen, Vigor, YawOf(FleeDir)));
	if (!bCalf && Now - LastAlarmCall > 6 && Chance(P->AlarmCallChance * 0.6f)) { LastAlarmCall = Now; Speak(EDinoAct::None, TEXT("alarm"), P->AlarmCallDb, true, 1.f); }
}

// ------------------------------------------------------------------------------------------------ doing
void FDinoMind::Danger(float Dt)
{
	if (Rising()) { Halt(); return; }
	switch (Task)
	{
	case EDinoTask::Assess: DoAssess(Dt); break;
	case EDinoTask::Flee: DoFlee(Dt); break;
	case EDinoTask::LookBack: DoLookBack(Dt); break;
	case EDinoTask::Warn: DoWarn(Dt); break;
	case EDinoTask::Charge: DoCharge(Dt); break;
	case EDinoTask::Recover:
	{
		// slows down, turns round, thinks again
		const FDinoBelief* B = MainDanger(); if (Body->Playing() == EDinoAct::Stumble) { Halt(); break; }
		if (Phase == 0) { if (Body->SpeedMs() > 1.2f) { Halt(); break; } NextPhase(1, R(1.5f, 4.f)); }
		if (B) { Face(B->Where); Look(B->Where); } Halt();
		if (Now >= PhaseUntil)
		{
			CoolUntil = Now + R(4, 9);
			if (B && B->Visible(Now) && DistM(Pos(), B->Where) < P->WarnDistance * 1.3f && Charges < 3 && Chance(0.25f + 0.6f * Who.Boldness * P->Defend + (bWounded ? 0.2f : 0.f))) { Patience = R(1.5f, 5.f); DistAtWarn = DistM(Pos(), B->Where); SetTask(EDinoTask::Warn, TEXT("still there")); }
			else if (B && Chance(0.75f)) { CoolUntil = Now + R(40, 90); StartFlee(B->Where, 0.35f, TEXT("has had enough")); }
			else { CoolUntil = Now + R(30, 60); SetTask(EDinoTask::Assess, TEXT("where is it?")); }
		}
		break;
	}
	case EDinoTask::Guard: DoGuard(Dt); break;
	case EDinoTask::Down: DoDown(Dt); break;
	default: SetTask(EDinoTask::Idle, TEXT("calm again"), 3); break;
	}
}

void FDinoMind::DoAssess(float Dt)
{
	const FDinoBelief* B = MainDanger(); const EDinoAct A = Body->Playing(); FDinoGroup& Gr = G();
	if (!B) { Halt(); Glance(1.8f); return; }
	Look(B->Where, 1.2f); const float D = DistM(Pos(), B->Where), Off = FMath::Abs(FMath::FindDeltaAngleDegrees(Body->Yaw, YawOf(B->Where - Pos())));
	if (Lying()) { if (Alarm >= EDinoAlarm::Alarmed || Now - TaskSince > 3.0) StandUp(); return; }
	if (A == EDinoAct::Graze || A == EDinoAct::Drink || A == EDinoAct::Browse || A == EDinoAct::Chew) Do(EDinoAct::None);
	if (bCalf)
	{
		// behind the mother, away from it
		const FDinoMind* M = Eco.Minds.IsValidIndex(Mother) && Eco.Minds[Mother]->bAlive ? Eco.Minds[Mother].Get() : nullptr;
		if (M) { const FVector2D Q = M->Pos() + (M->Pos() - B->Where).GetSafeNormal() * M->P->Width * 160.0; if (DistM(Pos(), Q) > 3.f) { GoTo(Q, Alarm >= EDinoAlarm::Alarmed ? P->Trot : P->Walk * 1.3f, 2.f); return; } }
		Halt(); return;
	}
	if (Phase == 0) { Halt(); if (PhaseUntil <= TaskSince) PhaseUntil = Now + R(1.8f, 6.f); if (Now >= PhaseUntil) Phase = 1; }
	else if (Phase == 1)
	{
		const float K = Rand.FRand(); float Acc = 0;
		if (P->bRearUp && !B->Visible(Now) && K < (Acc += 0.35f)) { Halt(); Do(EDinoAct::RearUp); Eco.Log(*this, TEXT("act"), TEXT("rears up to see")); NextPhase(2, R(5, 7)); }
		else if (K < (Acc += 0.25f)) { Halt(); Do(EDinoAct::SniffAir, R(3, 5)); NoseUntil = Now + 5; NextPhase(2, R(3, 6)); }
		else if (Alarm == EDinoAlarm::Attentive && !B->Visible(Now) && D > 25 && K < (Acc += 0.45f * Who.Curiosity)) { const FVector2D To = (B->Where - Pos()).GetSafeNormal(); Spot = Pos() + To.GetRotated(R(-50, 50)) * R(300, 1100); bSpot = Eco.Nav.LineCost(int32(Who.Species), Pos(), Spot) > 0; NextPhase(3, R(5, 11)); Eco.Log(*this, TEXT("act"), TEXT("a few steps to see better")); }
		else if (Alarm >= EDinoAlarm::Alarmed && Gr.Spread > 18 && Gr.Alive > 2 && K < (Acc += 0.3f)) { Spot = Gr.Centre + (Gr.Centre - B->Where).GetSafeNormal() * 300.0; bSpot = true; NextPhase(3, R(4, 8)); }
		else { Halt(); if (Off > 100 && Chance(0.7f)) { SpotYaw = YawOf(B->Where - Pos()) + R(-60, 60); NextPhase(4, R(4, 9)); } else NextPhase(2, R(2, 6)); }
	}
	else if (Phase == 3) { if (!bSpot || GoTo(Spot, Alarm >= EDinoAlarm::Alarmed ? P->Trot * 0.6f : P->Walk * 0.7f, 1.5f) || Now >= PhaseUntil) { Halt(); NextPhase(2, R(2, 7)); } }
	else { Halt(); if (Phase == 4) FaceYaw(SpotYaw); if (Now >= PhaseUntil) Phase = 1; }
	if (Alarm >= EDinoAlarm::Alarmed && Now - LastAlarmCall > 5 && Now - AlarmAt > 0.6 && Now - CauseAt < 18 && Now - Gr.LastCall > 2.5 && Chance(Dt * P->AlarmCallChance * 0.22f * (0.5f + Who.Caution)))
	{
		LastAlarmCall = Gr.LastCall = Now; if (Speak(EDinoAct::AlarmCall, TEXT("alarm"), P->AlarmCallDb, true, 3.f)) Eco.Log(*this, TEXT("call"), P->bBark ? TEXT("barks") : TEXT("alarm call"));
	}
}

void FDinoMind::DoFlee(float Dt)
{
	FDinoGroup& Gr = G(); const FDinoBelief* B = MainDanger(); const int32 Sp = int32(Who.Species);
	Wish.bGaze = false; FleeRun += Body->SpeedMs() * Dt;
	if (ManDist < PassBest) PassBest = ManDist; else if (!bPassTold && PassBest < 40.f && ManDist > PassBest + 5.f && Body->SpeedMs() > P->Trot) { bPassTold = true; Eco.Log(*this, TEXT("pass"), FString::Printf(TEXT("runs past the man at %.0f m, %.0f m/s"), PassBest, Body->SpeedMs())); }
	float V = FMath::Lerp(P->Trot * 1.1f, P->Run * 1.04f, FMath::Clamp((FleeVigor - 0.2f) / 0.6f, 0.f, 1.f)) * (0.93f + 0.14f * Who.Stamina) * (bCalf ? 0.95f : 1.f); if (Breath < 0.25f) V = FMath::Lerp(P->Trot, V, Breath / 0.25f);
	if (B) FleeFrom = B->Where;
	if (bCalf && Eco.Minds.IsValidIndex(Mother) && Eco.Minds[Mother]->bAlive)
	{
		const FDinoMind& M = *Eco.Minds[Mother]; const float D = DistM(Pos(), M.Pos()); const FVector2D Q = M.Pos() - M.Forward() * 300.0 + FVector2D(-M.Forward().Y, M.Forward().X) * Side * 220.0;
		if (D > 5) { Path.Reset(); Head((D > 30 ? M.Pos() : Q) - Pos(), FMath::Min(V, M.Body->SpeedMs() + (D - 4) * 0.5f + 1.f)); } else if (M.Task != EDinoTask::Flee) SetTask(EDinoTask::Assess, TEXT("mother stops")); else Head(M.Forward(), M.Body->SpeedMs()); return;
	}
	if (P->FleeArc > 0.f)
	{
		// one flock: the way bends round, everybody keeps an eye on the neighbours
		const float T = FMath::Clamp(FleeRun / FMath::Max(50.f, FleeLen), 0.f, 1.f); FVector2D W = FleeDir.GetRotated(Gr.FleeSide * P->FleeArc * T * T * 0.9f);
		FVector2D Al = FVector2D::ZeroVector, Co = FVector2D::ZeroVector, Se = FVector2D::ZeroVector; int32 n = 0;
		for (int32 I : Gr.Members)
		{
			if (I == Index) continue;
			const FDinoMind& O = *Eco.Minds[I]; if (!O.bAlive || O.Task != EDinoTask::Flee) continue;
			const float D = DistM(Pos(), O.Pos()); if (D > 60) continue;
			const float Lead_ = FVector2D::DotProduct(O.Pos() - Pos(), O.Body->Vel) > 0 ? 1.6f : 0.5f; Al += O.Body->Vel.GetSafeNormal() * Lead_; Co += (O.Pos() - Pos()) * 0.01; ++n; if (D < P->Spacing * 0.7f) Se += (Pos() - O.Pos()).GetSafeNormal() * (1.f - D / (P->Spacing * 0.7f));
		}
		if (n) W = W * 0.8 + Al / n * P->FleeCohesion + (Co / n).GetClampedToMaxSize(12.0) / 12.0 * 0.45 * P->FleeCohesion + Se * 0.8;
		W = W.GetSafeNormal();
		if (const FDinoBelief* M = Believes(EDinoWhat::Man, 0.5f)) if (M->Visible(Now))
		{
			const FVector2D To = (M->Where - Pos()) * 0.01; const double Al_ = FVector2D::DotProduct(To, W), Off = To.X * W.Y - To.Y * W.X, Wide = 11.0 + 9.0 * Who.Caution;
			if (Al_ > -4 && Al_ < 55 && FMath::Abs(Off) < Wide) W = (W + FVector2D(-W.Y, W.X) * (Off >= 0 ? 1.0 : -1.0) * (1.0 - FMath::Abs(Off) / Wide) * FMath::Clamp(28.0 / FMath::Max(6.0, To.Size()), 0.3, 1.8)).GetSafeNormal();
		}
		if (Eco.Nav.CostAt(Sp, Pos() + W * 3000.0) == 0 || Eco.Nav.CostAt(Sp, Pos() + W * 1500.0) == 0)
			for (float O : { 25.f, -25.f, 50.f, -50.f, 80.f, -80.f, 115.f, -115.f }) { const FVector2D Q = W.GetRotated(O * Gr.FleeSide); if (Eco.Nav.CostAt(Sp, Pos() + Q * 3000.0) && Eco.Nav.CostAt(Sp, Pos() + Q * 1500.0)) { if (FMath::Abs(O) > 40) FleeDir = FleeDir.GetRotated(O * Gr.FleeSide * 0.5f); W = Q; break; } }
		Head(W, V);
	}
	else
	{
		if (Phase == 0)
		{
			// runs at once, the way is found while running
			FVector2D Goal = Pos() + FleeDir * FleeLen * 95.0; Eco.Nav.Snap(Sp, Goal, 18, Eco.Nav.Region(Sp, Pos())); Spot = Goal; bSpot = true;
			FDinoPathQuery Q; Q.Species = Sp; Q.From = Pos() + FleeDir * V * 25.0; Q.To = Goal; Q.Seed = Rand.RandHelper(1000); Q.Avoid = Gr.Danger; Q.Wander = 0.6f; { FDinoDangerSpot S; S.P = FleeFrom; S.R = 5000; S.W = 9; Q.Avoid.Add(S); }
			Job = Eco.Nav.Request(Q, Now); Phase = 1; Path.Reset(); PathGoal = Goal;
		}
		if (Job && Job->Done(Now, Eco.bWaitForPaths)) { Path = Job->Get(); Job.Reset(); PathS = 0; if (!Path->bComplete || Path->P.Num() < 2 || Path->Length > FleeLen * 2.6f) Path.Reset(); }
		if (Path) { if (Along(Path, PathS, V, 0.f)) { Path.Reset(); FleeRun = FMath::Max(FleeRun, FleeLen); } }
		else Head(FleeDir, V);
	}
	// far enough? only if nothing comes after it
	const float D = DistM(Pos(), FleeFrom); const bool bChased = B && B->Visible(Now) && D < FlightDist(*B) * 1.15f;
	if (FleeRun > FleeLen * (bChased ? 1.8f : 1.f) || (Breath < 0.05f && !bChased) || (Now - TaskSince > 75 && !bChased))
	{
		if (bChased && Breath > 0.2f) { FleeDir = PickFlight(B->Where, FleeLen); FleeRun = 0; Phase = 0; return; }
		if (Chance(P->LookBack)) SetTask(EDinoTask::LookBack, *FString::Printf(TEXT("after %.0f m"), FleeRun)); else SetTask(EDinoTask::Assess, TEXT("out of danger"));
		Suspicion = FMath::Min(Suspicion, 0.62f); G().Anchor = FMath::Lerp(G().Anchor, Pos(), 0.6);
	}
}

void FDinoMind::DoLookBack(float Dt)
{
	const FDinoBelief* B = MainDanger(); const FVector2D From = B ? B->Where : FleeFrom;
	if (Phase == 0) { Halt(); if (Body->SpeedMs() > 0.5f) return; SpotYaw = YawOf(From - Pos()) + R(-75, 75); NextPhase(1, R(5, 21) * (0.7f + 0.6f * Who.Caution)); Partner = -1; }
	Halt(); Look(From, 1.2f); FaceYaw(SpotYaw);
	if (!bCalf && Now - LastAlarmCall > 6 && Now - CauseAt < 45 && Now - G().LastCall > 3 && Chance(Dt * 0.10f * P->AlarmCallChance)) { LastAlarmCall = G().LastCall = Now; if (Speak(EDinoAct::AlarmCall, TEXT("alarm"), P->AlarmCallDb, true, 3.f)) Eco.Log(*this, TEXT("call"), P->bBark ? TEXT("barks from afar") : TEXT("calls")); }
	if (B && B->Visible(Now) && B->Sure * B->Threat > 0.4f && DistM(Pos(), B->Where) < FlightDist(*B) * 1.1f && Now - TaskSince > 0.8) { StartFlee(B->Where, 0.6f, TEXT("still too near")); return; }
	if (Now >= PhaseUntil)
	{
		G().Trouble = Now; Remember(FleeFrom, 2.f, DinoAI::Common().DangerRadius, 0);
		if (Suspicion > 0.45f && B && Chance(0.5f)) { NextPhase(1, R(4, 12)); Suspicion *= 0.85f; return; }
		if (B && Chance(0.45f) && !bCalf && !G().Plan.bOn) { if (GoAway(B->Where, TEXT("goes on at a walk"))) return; }
		SetTask(EDinoTask::Idle, TEXT("nothing follows"), R(2, 8)); Suspicion = FMath::Min(Suspicion, 0.3f);
	}
}

/** Turns to it, snorts, shakes the horns, paws the ground. What the other one does now decides. */
void FDinoMind::DoWarn(float Dt)
{
	const FDinoBelief* B = MainDanger(); const EDinoAct A = Body->Playing();
	if (!B || B->Sure < 0.15f) { SetTask(EDinoTask::Assess, TEXT("lost sight of it")); CoolUntil = Now + 8; return; }
	Halt(); Face(B->Where); Look(B->Where, 1.f); const float D = DistM(Pos(), B->Where), Off = FMath::Abs(FMath::FindDeltaAngleDegrees(Body->Yaw, YawOf(B->Where - Pos())));
	if (Phase == 0) { ++Warnings; G().Trouble = Now; Eco.Log(*this, TEXT("warn"), FString::Printf(TEXT("turns to it, %.0f m, patience %.1f s"), D, Patience)); Speak(EDinoAct::Snort, TEXT("snort"), 92, true, 0.5f); NextPhase(1, R(1.2f, 2.5f)); }
	if (Now >= PhaseUntil && Off < 50 && A == EDinoAct::None)
	{
		const float K = Rand.FRand(); if (K < 0.45f) { Do(EDinoAct::Paw); Eco.Noise(this, EDinoNoise::Fight, Body->Pos, 70); } else if (K < 0.75f) Do(EDinoAct::Threat, R(1.5f, 3.f)); else Speak(EDinoAct::Snort, TEXT("snort"), 92, true, 0.5f); NextPhase(1, R(1.8f, 4.2f));
	}
	const float T = float(Now - TaskSince), Closing = DistAtWarn - D;
	if (B->Visible(Now) && Off < 35 && ((D < P->ChargeDistance * (0.7f + 0.6f * Who.Boldness) && T > 1.6f) || (T > Patience && D < P->WarnDistance * 1.25f && Closing > -4.f)))
	{
		// serious, or only a bluff
		bBluff = !bWounded && Chance(0.62f - 0.5f * Who.Boldness - (CalfNear(25) ? 0.25f : 0.f) - 0.15f * Charges);
		if (Closing < 1.f && D > P->ChargeDistance && Chance(0.35f - 0.3f * Who.Boldness)) { CoolUntil = Now + R(20, 50); StartFlee(B->Where, 0.3f, TEXT("gives way after warning")); return; }
		SetTask(EDinoTask::Charge, bBluff ? TEXT("bluff") : TEXT("in earnest")); return;
	}
	if ((Closing < -7.f || D > P->WarnDistance * 1.7f) && T > 2.5f) { CoolUntil = Now + R(8, 20); Suspicion = FMath::Min(Suspicion, 0.6f); SetTask(EDinoTask::Assess, TEXT("it goes away")); Eco.Log(*this, TEXT("outcome"), TEXT("warning was enough")); return; }
	if (T > Patience + 14) { CoolUntil = Now + R(20, 50); if (Chance(0.5f)) StartFlee(B->Where, 0.3f, TEXT("tired of warning")); else SetTask(EDinoTask::Assess, TEXT("tired of warning")); }
}

/** A straight line with tons behind it: hardly turns, does not stop at once, big trunks end it. */
void FDinoMind::DoCharge(float Dt)
{
	const FDinoBelief* B = MainDanger();
	if (Phase == 0)
	{
		ChargeRun = 0; bHitDone = false; ++Charges; ChargeDir = B ? (B->Where + B->Vel * 60.0 - Pos()).GetSafeNormal() : Forward(); ChargeAim = B ? DistM(Pos(), B->Where) : 20.f; Phase = 1;
		Eco.Log(*this, TEXT("charge"), FString::Printf(TEXT("%.0f m, %s"), ChargeAim, bBluff ? TEXT("bluff") : TEXT("in earnest"))); Speak(EDinoAct::None, TEXT("charge"), 98, true, 0.2f); Eco.Noise(this, EDinoNoise::Fight, Body->Pos, 85);
	}
	ChargeRun += Body->SpeedMs() * Dt; YawLimit = P->ChargeTurn;
	if (Phase == 1)
	{
		if (B && B->Visible(Now)) { const float Turn = FMath::Clamp(FMath::FindDeltaAngleDegrees(YawOf(ChargeDir), YawOf(B->Where - Pos())), -P->ChargeTurn * Dt, P->ChargeTurn * Dt); const float Ahead = float(FVector2D::DotProduct(B->Where - Pos(), ChargeDir)); if (Ahead > 200) ChargeDir = ChargeDir.GetRotated(Turn); }
		Wish.YawRate = ChargeRun < 3 ? 0.f : P->ChargeTurn * 1.5f; Head(ChargeDir, P->ChargeSpeed); if (B) Look(B->Where, 1.f);
		FDinoAITrunk T; const float V = Body->SpeedMs();
		if (V > 2.5f && TrunkAhead(P->Length * 0.42f + V * 0.12f, 17.f, T))
		{
			Eco.Log(*this, TEXT("outcome"), FString::Printf(TEXT("a trunk stops the charge at %.1f m/s"), V)); Eco.Noise(this, EDinoNoise::Fight, Body->Pos, 96); SetTask(EDinoTask::Recover, TEXT("ran against a tree")); Do(EDinoAct::Stumble); return;
		}
		if (bBluff && ChargeRun > ChargeAim - 9.f) { Eco.Log(*this, TEXT("outcome"), TEXT("stops short, a bluff")); SetTask(EDinoTask::Recover, TEXT("bluff")); return; }
		if (ChargeRun > ChargeAim + R(9, 22) || !Eco.Nav.Passable(int32(Who.Species), Pos() + ChargeDir * 700.0)) { if (!bHitDone) Eco.Log(*this, TEXT("outcome"), TEXT("ran past")); SetTask(EDinoTask::Recover, TEXT("past it")); return; }
		if (ChargeRun > 70) { SetTask(EDinoTask::Recover, TEXT("too far")); return; }
	}
}

/** Ankylosaur: down on the belly, tail to the danger, the club speaks. */
void FDinoMind::DoGuard(float Dt)
{
	const FDinoBelief* B = MainDanger(); const EDinoAct A = Body->Playing(); Halt();
	if (!B || B->Sure < 0.12f) { SetTask(EDinoTask::Assess, TEXT("nothing more")); CoolUntil = Now + 6; return; }
	const float D = DistM(Pos(), B->Where); const float Away = YawOf(Pos() - B->Where), Off = FMath::Abs(FMath::FindDeltaAngleDegrees(Body->Yaw, Away)); G().Trouble = Now;
	if (Phase == 0)
	{
		// far: only presses itself to the ground and does not move; near: turns the tail to it
		if (A == EDinoAct::None) Do(EDinoAct::Crouch, 900); Look(B->Where, 1.f); if (PhaseUntil <= TaskSince) PhaseUntil = Now + R(1, 5);
		if (Now >= PhaseUntil && (D < 26.f * (0.7f + 0.6f * Who.Caution) || (B->What != EDinoWhat::Unknown && D < 34 && B->Visible(Now)))) { NextPhase(1, 1); Eco.Log(*this, TEXT("guard"), FString::Printf(TEXT("turns the tail to it, %.0f m"), D)); Speak(EDinoAct::None, TEXT("snort"), 84, true, 1); }
		if (Now - TaskSince > R(18, 60)) { CoolUntil = Now + R(15, 40); Eco.Log(*this, TEXT("outcome"), TEXT("pressed down until it was over")); if (!GoAway(B->Where, TEXT("walks away"))) SetTask(EDinoTask::Assess, TEXT("walks away")); }
		return;
	}
	FaceYaw(Away); Wish.bGaze = true; Look(B->Where, 1.f); Wish.Crouch = D < 14 ? 0.6f : 0.3f;
	// Brace and finish the backswing before trying to locate the threat
	// again. A memory alone used to trigger repeated blows at empty ground.
	if (A == EDinoAct::TailSwing) return;
	const bool bRecent = B->Visible(Now) || (Now - B->Last < 1.8 && B->Sure > .34f);
	if (Bouts > 0 && ((bHitDone && !bRecent) || Now - B->Last > 7.))
	{
		CoolUntil = Now + R(6.f,14.f);
		Eco.Log(*this, TEXT("outcome"), bHitDone ? TEXT("stands over the strike") : TEXT("lost the threat"));
		SetTask(EDinoTask::Assess, TEXT("listens after swinging"));
		return;
	}
	const bool bReady = Bouts == 0 || Now >= PhaseUntil;
	if (bReady && (bRecent || Bouts==0) && D < P->Length * 0.62f + 3.2f && Off < 40)
	{
		Do(EDinoAct::TailSwing);
		PhaseUntil = Now + IDinoBody::ActSeconds(EDinoAct::TailSwing) + R(.8f,2.4f) + .32f*FMath::Min(4,Bouts);
		bHitDone = false;
		++Charges; ++Bouts;
		Eco.Log(*this, TEXT("attack"), FString::Printf(TEXT("swings the club, %.1f m"), D));
	}
	else if (bReady && bRecent && A == EDinoAct::None && Off < 30 && Chance(Dt * 0.25f))
	{
		Do(EDinoAct::TailSwing, 0, nullptr, 0.4f);
		PhaseUntil = Now + IDinoBody::ActSeconds(EDinoAct::TailSwing) + R(1.6f,4.2f);
		bHitDone = false; ++Bouts;
		Eco.Log(*this, TEXT("guard"), TEXT("swings to warn"));
	}
	if (D > 34 && Now > PhaseUntil + 4) { CoolUntil = Now + R(10, 25); Eco.Log(*this, TEXT("outcome"), TEXT("it kept its distance")); if (Chance(0.6f)) { if (GoAway(B->Where, TEXT("walks away"))) return; } SetTask(EDinoTask::Assess, TEXT("it is far")); return; }
	if (Now - TaskSince > 25 + 40 * Who.Caution && D > 12 && Chance(Dt * 0.1f)) { CoolUntil = Now + R(15, 30); Eco.Log(*this, TEXT("outcome"), TEXT("backs into the trees")); if (!GoAway(B->Where, TEXT("leaves, tail first"))) SetTask(EDinoTask::Assess, TEXT("leaves")); }
}

/** Wounded and weak: lies in cover, gets up again when somebody comes. */
void FDinoMind::DoDown(float Dt)
{
	const FDinoBelief* B = MainDanger();
	if (Phase == 0) { if (!bSpot) { bSpot = FindCover(B ? B->Where : FleeFrom, 6, 26, false); if (!bSpot) { Spot = Pos(); bSpot = true; } } if (GoTo(Spot, P->Walk * 0.8f, 2.f) || Now - TaskSince > 25) { Phase = 1; Do(EDinoAct::Lie, 9000); Eco.Log(*this, TEXT("down"), FString::Printf(TEXT("lies down, blood lost %.2f"), Body->BloodLoss())); } return; }
	Halt(); if (!Lying() && !Rising()) Do(EDinoAct::Lie, 9000); if (B) Look(B->Where);
	if (B && B->Sure > 0.4f && DistM(Pos(), B->Where) < 22 + 25 * Who.Caution && Body->BloodLoss() < 0.8f) { StandUp(); Eco.Log(*this, TEXT("down"), TEXT("gets up again")); if (P->Defend > 0 && DistM(Pos(), B->Where) < P->WarnDistance && Chance(Who.Boldness)) { Patience = 1; SetTask(EDinoTask::Warn, TEXT("wounded and cornered")); } else StartFlee(B->Where, 0.5f, TEXT("found by the hunter")); }
	if (Body->BloodLoss() < 0.12f && Now - TaskSince > 90) { StandUp(); SetTask(EDinoTask::Idle, TEXT("stronger again"), 5); }
}

// ------------------------------------------------------------------------------------------------ hurt
void FDinoMind::OnHurt(const FVector2D& From, float Severity, int32 By)
{
	if (!bAlive) return;
	Now = Eco.Now;
	// A blow on a shield still startles the animal but creates no wound.
	if (Severity > 0) { bWounded = true; WoundedAt = Now; }
	Suspicion = Nerves = 1.f; Rage = FMath::Min(1.f, Rage + Severity * (0.4f + 0.8f * Who.Boldness)); G().Trouble = Now;
	// a bullet comes from nowhere: it only knows about where the blow came from
	const float D = DistM(Pos(), From); FDinoBelief B; B.What = By == -2 ? EDinoWhat::Unknown : EDinoWhat::Predator; B.Entity = By >= 0 ? By : -1; B.Where = By >= 0 ? From : Pos() + (From - Pos()).GetRotated(R(-35, 35)) * R(0.5f, 1.3f);
	B.Err = By >= 0 ? 2.f : 10.f + D * 0.4f; B.Sure = 0.75f; B.Threat = 1.f; B.First = B.Last = Now; B.Sense = EDinoSense::Pain;
	if (const FDinoBelief* M = Believes(EDinoWhat::Man, 0.5f)) { if (By == -2) { B.What = EDinoWhat::Man; B.Where = M->Where; B.Err = M->Err; } }
	if (Beliefs.Num() >= 5) Beliefs.RemoveAt(0);
	Beliefs.Add(B);
	Remember(B.Where, 3.f, DinoAI::Common().DangerRadius, 2);
	if (P->Hunts > 0 || P->Sneak > 0) { NextThink = Now + 0.2; Eco.Log(*this, TEXT("hurt"), FString::Printf(TEXT("severity %.2f"), Severity)); return; }
	Eco.Log(*this, TEXT("hurt"), FString::Printf(TEXT("severity %.2f"), Severity));
	const FDinoBelief* V = MainDanger(); const float Dv = V ? DistM(Pos(), V->Where) : D;
	if (P->Defend > 0 && Adult() && V && V->Visible(Now) && Dv < 60 && Chance(0.3f + 0.7f * Who.Boldness)) { bBluff = false; Patience = 0.5f; DistAtWarn = Dv; SetTask(EDinoTask::Warn, TEXT("hurt, sees the enemy")); }
	else if (P->TailGuard > 0 && Dv < 60) SetTask(EDinoTask::Guard, TEXT("hurt"));
	else StartFlee(B.Where, 1.f, TEXT("hurt"));
}

void FDinoMind::OnDead()
{
	if (!bAlive) return;
	Now = Eco.Now; Eco.Log(*this, TEXT("dead"), FString::Printf(TEXT("%.0f s after the last wound, %.0f m further"), WoundedAt > 0 ? Now - WoundedAt : 0.0, DistM(FleeStart, Pos())));
	SetTask(EDinoTask::Dead, TEXT("dead")); bAlive = false; Alarm = EDinoAlarm::Calm; Wish = FDinoWish();
	if (G().Plan.Leader == Index) G().Plan.bOn = false;
}
