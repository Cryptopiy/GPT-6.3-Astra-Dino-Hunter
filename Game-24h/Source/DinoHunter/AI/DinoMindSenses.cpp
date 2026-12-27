// Seeing, hearing, smelling, and the mood of the others. Every reaction comes later than its cause.
#include "AI/DinoEcosystem.h"


float FDinoMind::Attention() const
{
	const EDinoAct A = Body->Playing(); float V = 1.f;
	if (A == EDinoAct::Sleep) V = 0.12f; else if (A == EDinoAct::Lie || A == EDinoAct::Wallow) V = 0.5f; else if (HeadDown()) V = 0.45f;
	else if (Alarm >= EDinoAlarm::Alarmed) V = 1.6f; else if (Alarm == EDinoAlarm::Attentive) V = 1.35f; else if (Task == EDinoTask::Watch) V = 1.3f;
	if (Body->SpeedMs() > P->Trot) V *= 0.6f;
	return V * FMath::Clamp(1.2f - Body->BloodLoss(), 0.4f, 1.f);
}
float FDinoMind::Reaction() const
{
	const EDinoAct A = Body->Playing(); float T = Who.Reaction;
	if (A == EDinoAct::Sleep) T += 2.2f; else if (HeadDown() || A == EDinoAct::Lie) T += 0.5f; else if (Alarm >= EDinoAlarm::Attentive) T *= 0.65f;
	return T;
}
bool FDinoMind::HeadDown() const { const EDinoAct A = Body->Playing(); return A == EDinoAct::Graze || A == EDinoAct::Drink || A == EDinoAct::SniffGround || A == EDinoAct::Eat; }

void FDinoMind::Notice(FDinoEvidence E, float Delay)
{
	E.At = Now + (Delay >= 0 ? Delay : Reaction() * R(0.7f, 1.5f));
	// second-hand fear counts once: a herd must not frighten itself in a circle
	if (E.Root < 1e8) { if (E.Root <= CauseAt + 4.0) E.Amount *= 0.12f; } else E.Root = Now;
	if (E.Sense != EDinoSense::Mood && E.Sense != EDinoSense::Pain && !E.bShot)
	{
		const float Fd = P->FlightDistance * (E.What == EDinoWhat::Predator ? 1.5f : E.What == EDinoWhat::Unknown ? 0.8f : 1.f) * (0.7f + 0.6f * Who.Caution);
		E.Cap = FMath::Min(E.Cap, FMath::Clamp(1.25f - 0.2f * DistM(Pos(), E.Where) / FMath::Max(10.f, Fd), 0.24f, 1.f));
	}
	if (Pending.Num() < 16) Pending.Add(E);
}

void FDinoMind::Sense(float Dt)
{
	SeeMan(Dt); SeeOthers(Dt); SeeMood();
	if (Now >= NextSmell && !Eco.bBeforeClip) { const float I = Lod == 0 ? 0.9f : 1.8f; Smell(I); NextSmell = Now + I * R(0.85f, 1.15f); }
	for (float& H : Habit) H *= FMath::Exp(-Dt / 80.f);
	for (auto It = SeenOther.CreateIterator(); It; ++It) { It.Value() -= 0.04f * Dt; if (It.Value() <= 0) It.RemoveCurrent(); }
}

void FDinoMind::SeeMan(float Dt)
{
	const FDinoManView& M = Eco.Man; ManVisible = 0.f; ManDist = 1e9f; bManLooks = false;
	if (!M.bThere || !M.bAlive || Eco.bBeforeClip) { SeenMan = FMath::Max(0.f, SeenMan - 0.1f * Dt); return; }
	const FVector2D Mp(M.Feet); const float D = DistM(Pos(), Mp); ManDist = D;
	float V = 0.f;
	if (D < P->SightRange * 3.2f)
	{
		const FVector Eye = Body->Eye(), T = M.Feet + FVector(0, 0, M.Height * 62.0);
		const float Gz = Body->Yaw + (Wish.bGaze ? FMath::Clamp(FMath::FindDeltaAngleDegrees(Body->Yaw, YawOf(FVector2D(Wish.Gaze) - Pos())), -85.f, 85.f) : 0.f);
		const float Off = FMath::Abs(FMath::FindDeltaAngleDegrees(Gz, YawOf(Mp - Pos()))), Half = P->Fov * 0.5f;
		if (Off < Half || D < P->Length * 0.6f)
		{
			const float Front = Off < 40.f ? 1.15f : FMath::Lerp(1.f, 0.55f, (Off - 40.f) / FMath::Max(1.f, Half - 40.f));
			const float Mv = float(M.Vel.Size()) / 1.4f, Motion = FMath::Lerp(P->StillFactor, 1.f, FMath::Min(Mv, 1.f)) + 0.5f * FMath::Max(0.f, Mv - 1.f);
			const float Light = FMath::Lerp(P->NightSight, 1.f, FMath::Pow(FMath::Clamp(Eco.Sky.Light, 0.f, 1.f), 0.6f));
			V = (M.Height / 1.75f) * FMath::Square(P->SightRange / FMath::Max(D, 3.f)) * Motion * Light * FMath::Exp(-3.f * D / Eco.Sky.Visibility) * Front * Attention();
			if (V > 0.05f) { V = FMath::Min(V, 6.f); V *= Eco.Sight(Eye, T); if (V > 0.05f && Eco.Map.OnSkyline(Eye, T)) V *= 1.5f; }
			// does he look this way? the head and eyes of a man are readable near by
			if (V > 0.3f && D < 90.f) bManLooks = FVector2D::DotProduct(M.Look.GetSafeNormal(), (Pos() - Mp).GetSafeNormal()) > (M.bAiming ? 0.96 : 0.90);
		}
	}
	ManVisible = V; const float Was = SeenMan;
	if (V > 0.10f) SeenMan = FMath::Min(1.3f, SeenMan + FMath::Min(2.5f, 0.42f * V) * Dt); else SeenMan = FMath::Max(0.f, SeenMan - 0.045f * Dt);
	Stared = bManLooks ? Stared + Dt * (M.bAiming ? 1.8f : M.Vel.SizeSquared() > 0.4 ? 0.4f : 1.f) :   // who walks and looks ahead does not stare
		 FMath::Max(0.f, Stared - 0.4f * Dt);
	const float Far = FMath::Clamp(1.7f - D / (P->AlertDistance * 1.5f), 0.2f, 1.f);
	FDinoEvidence E; E.Where = Mp; E.Vel = M.Vel; E.Sense = EDinoSense::Sight; E.Entity = -2;
	auto Crossed = [&](float L) { return Was < L && SeenMan >= L; };
	if (Crossed(1.0f)) { E.What = EDinoWhat::Man; E.Err = 2.f; E.Amount = 0.5f * Far; E.Sure = 0.95f; E.Threat = P->ManThreat; Notice(E); }
	else if (Crossed(0.7f)) { E.What = EDinoWhat::Man; E.Err = D * 0.06f; E.Amount = 0.34f * Far; E.Sure = 0.6f; E.Threat = P->ManThreat * 0.8f; Notice(E); }
	else if (Crossed(0.35f)) { E.What = EDinoWhat::Unknown; E.Entity = -1; E.Err = D * 0.15f; E.Amount = 0.2f * Far; E.Sure = 0.3f; E.Threat = 0.5f; E.Vel = FVector2D::ZeroVector; Notice(E); }
	else if (SeenMan >= 0.95f && V > 0.10f)
	{
		// keeps an eye on him; walking towards it counts, walking away calms
		for (FDinoBelief& B : Beliefs) if (B.Entity == -2) { B.Where = Mp; B.Vel = M.Vel; B.Err = 1.f; B.Sure = FMath::Min(1.f, B.Sure + 0.5f * Dt); B.Seen = B.Last = Now; B.Sense = EDinoSense::Sight; B.What = EDinoWhat::Man; }
		const float Closing = float(FVector2D::DotProduct(M.Vel, (Pos() - Mp).GetSafeNormal()));
		const float Near = FMath::Clamp(1.f - D / P->AlertDistance, 0.f, 1.f);
		Suspicion = FMath::Min(1.f, Suspicion + Dt * Near * P->ManThreat * (0.05f + 0.14f * FMath::Clamp(Closing, -0.3f, 3.f)) * (0.6f + 0.8f * Who.Caution));
	}
}

void FDinoMind::SeeOthers(float Dt)
{
	const bool bBig = IsPredator();
	for (const TUniquePtr<FDinoMind>& Op : Eco.Minds)
	{
		FDinoMind& O = *Op; if (O.Index == Index || O.Group == Group || !O.bAlive) continue;
		const bool bThreat = O.P->Hunts > 0.f ? P->Hunts <= 0.f : (O.P->Sneak > 0.f && P->Mass * Who.Size < 900.f && P->Sneak <= 0.f);
		const bool bPrey = (P->Hunts > 0.f && O.P->Hunts <= 0.f && O.P->Sneak <= 0.f) || (P->Sneak > 0.f && O.bCalf);
		if (!bThreat && !bPrey) continue;
		const float D = DistM(Pos(), O.Pos()), Range = P->SightRange * 3.f; if (D > Range) continue;
		const FVector Eye = Body->Eye();
		const float Off = FMath::Abs(FMath::FindDeltaAngleDegrees(Body->Yaw, YawOf(O.Pos() - Pos()))); if (Off > P->Fov * 0.5f) continue;
		const float Mv = FMath::Min(1.6f, O.Body->SpeedMs() / 1.4f), Low = 1.f - 0.6f * O.Wish.Crouch;
		float V = (O.P->Height * O.Who.Size / 1.75f) * FMath::Min(4.f, O.P->Length / 1.6f) * FMath::Square(P->SightRange / FMath::Max(D, 5.f)) * Low * FMath::Lerp(P->StillFactor + 0.1f, 1.f, FMath::Min(1.f, Mv))
			* FMath::Lerp(P->NightSight, 1.f, FMath::Pow(Eco.Sky.Light, 0.6f)) * FMath::Exp(-3.f * D / Eco.Sky.Visibility) * Attention();
		if (V < 0.08f) continue;
		V = FMath::Min(V, 6.f) * Eco.Sight(Eye, O.Body->Pos + FVector(0, 0, O.P->Height * 65.0 * O.Who.Size)); if (V < 0.1f) continue;
		float& Seen = SeenOther.FindOrAdd(O.Index); const float Was = Seen; Seen = FMath::Min(1.3f, Seen + FMath::Min(2.f, 0.4f * V) * Dt + 0.04f * Dt);
		if (Seen < 0.6f) continue;
		FDinoBelief* B = Beliefs.FindByPredicate([&](const FDinoBelief& X) { return X.Entity == O.Index; });
		if (Was < 0.6f || !B)
		{
			if (Pending.ContainsByPredicate([&](const FDinoEvidence& X) { return X.Entity == O.Index; })) continue;
			FDinoEvidence E; E.What = bThreat ? EDinoWhat::Predator : EDinoWhat::Prey; E.Where = O.Pos(); E.Vel = O.Body->Vel; E.Err = 2.f; E.Sure = 0.85f; E.Entity = O.Index;
			const float Danger = O.P->Hunts > 0.f ? 1.f : 0.45f, Reach = P->FlightDistance * 1.6f * Danger;
			E.Threat = bThreat ? P->PredatorThreat * Danger : 0.f; E.Amount = bThreat ? 0.55f * Danger * FMath::Clamp(1.5f - D / (Reach * 2.f), 0.15f, 1.f) : 0.f; double& Ls = MoodAt.FindOrAdd(5000 + O.Index, -1e9); if (Now - Ls < 300 && D > Reach && O.Body->SpeedMs() < 2.5f) E.Amount *= 0.35f; Ls = Now; Notice(E);
		}
		else
		{
			B->Where = O.Pos(); B->Vel = O.Body->Vel; B->Err = 1.f; B->Seen = B->Last = Now; B->Sure = FMath::Min(1.f, B->Sure + 0.4f * Dt);
			if (bThreat && !bBig)
			{
				const float Danger = O.P->Hunts > 0.f ? 1.f : 0.4f, Closing = float(FVector2D::DotProduct(O.Body->Vel, (Pos() - O.Pos()).GetSafeNormal()));
				const float Near = FMath::Clamp(1.f - D / (P->FlightDistance * 2.6f * Danger), 0.f, 1.f);
				Suspicion = FMath::Min(1.f, Suspicion + Dt * Danger * Near * (0.05f + 0.10f * FMath::Clamp(Closing, -0.3f, 6.f)));
			}
		}
	}
}

void FDinoMind::SeeMood()
{
	for (const TUniquePtr<FDinoMind>& Op : Eco.Minds)
	{
		FDinoMind& O = *Op; if (O.Index == Index || !O.bAlive) continue;
		const bool bMate = O.Group == Group; const float D = DistM(Pos(), O.Pos());
		if (D > (bMate ? 90.f : 130.f)) continue;
		int32& Seen = MoodSeen.FindOrAdd(O.Index, O.AlarmSerial);
		if (Seen == O.AlarmSerial) continue;
		// raised heads, stiff bodies, running: only what an eye that is not in the grass can catch
		const bool bRuns = O.Alarm >= EDinoAlarm::Flight; const float Catch = (bRuns ? 1.6f : 0.8f) * Attention() * (bMate ? 1.f : 0.5f);
		if (!Chance(FMath::Clamp(Catch * (1.2f - D / 120.f) * 0.5f, 0.02f, 0.95f))) continue;
		if (D > 12.f && Eco.Sight(Body->Eye(), O.Body->Eye()) < 0.12f) { if (D > 40.f || !bRuns) { if (Chance(0.1f)) Seen = O.AlarmSerial; continue; } }
		Seen = O.AlarmSerial;
		if (O.Alarm <= Alarm && !(bRuns && Alarm < EDinoAlarm::Flight)) continue;
		if (O.IsPredator() != IsPredator() && !bRuns) continue;
		if (IsPredator() && !bMate) { if (bRuns) Interest = O.Pos(); continue; }
		static const float Lv[5] = { 0.f, 0.13f, 0.32f, 0.72f, 0.5f };
		FDinoEvidence E; E.Sense = EDinoSense::Mood; E.Entity = -1; E.What = EDinoWhat::Unknown;
		E.Amount = Lv[int32(O.Alarm)] * P->Contagion * (0.55f + 0.9f * Who.Sociability) * (O.bCalf ? 0.5f : 1.f) * FMath::Clamp(1.15f - D / 110.f, 0.3f, 1.f) * (bMate ? 1.f : 0.45f);
		const FDinoBelief* B = O.MainDanger(); const FVector2D Away = O.Body->Vel.SizeSquared() > 4 ? O.Body->Vel.GetSafeNormal() : -O.Forward();
		E.Where = B ? B->Where + FVector2D(R(-1, 1), R(-1, 1)) * (B->Err * 60.0 + D * 25.0) : O.Pos() - Away * 6000.0;
		E.Err = (B ? B->Err : 40.f) + 12.f + D * 0.3f; E.Sure = bRuns ? 0.5f : 0.25f; E.Threat = 0.6f; E.Root = O.CauseAt; E.Cap = bMate ? 0.97f : 0.62f;
		Notice(E, FMath::Clamp(Reaction() * R(0.6f, 2.2f) + D / 60.f * R(0.2f, 0.8f), 0.2f, 2.8f));
	}
}

void FDinoMind::Hear(const FDinoNoiseEvent& E, float Level, int32 Src)
{
	if (!bAlive || Src == Index) return;
	// A male knows who is pressing against him. Other sounds, including
	// footsteps and the bark of either contestant, keep their normal salience.
	if (E.Type == EDinoNoise::Fight && Task == EDinoTask::Spar && Src >= 0 && Src == Partner &&
		Who.Species == EDinoSpecies::Pachycephalosaurus && Eco.Minds[Src]->Task == EDinoTask::Spar &&
		Eco.Minds[Src]->Partner == Index) return;
	const EDinoAct A = Body->Playing(); const float Sp = Body->SpeedMs();
	const float Own = Sp > P->Trot ? 16.f : Sp > 0.4f ? 5.f : (A == EDinoAct::Graze || A == EDinoAct::Browse || A == EDinoAct::Chew) ? 4.f : 0.f;
	const float Thr = P->HearThreshold + (A == EDinoAct::Sleep ? 13.f : A == EDinoAct::Lie ? 4.f : 0.f), Mask = Eco.Masking(Body->Eye()) - P->HearBelow + Own;
	const float Margin = Level - FMath::Max(Thr, Mask); if (Margin <= 0.f) return;
	const float Loud = FMath::Clamp(Margin / 30.f, 0.f, 1.f); const FVector2D Sp2(E.Location); const float D = DistM(Pos(), Sp2);
	const FDinoMind* S = Src >= 0 ? Eco.Minds[Src].Get() : nullptr; const bool bMate = S && S->Group == Group;
	if (bMate && (E.Type == EDinoNoise::Voice || E.Type == EDinoNoise::Step || E.Type == EDinoNoise::Brush || E.Type == EDinoNoise::Splash)) { if (E.Type == EDinoNoise::Voice || D < 40.f) { HeardMate = Sp2; HeardMateAt = Now; } return; }
	float Am = 0.f, Sure = 0.2f, Threat = 0.4f; EDinoWhat W = EDinoWhat::Unknown; const bool bRun = S && S->Body->SpeedMs() > S->P->Trot;
	switch (E.Type)
	{
	case EDinoNoise::Step:
		if (S) { if (!S->IsPredator()) { Am = bRun ? 0.14f : 0.f; Threat = 0.3f; } else if (S->P->Hunts > 0 && !IsPredator()) { Am = 0.05f + 0.16f * Loud; Threat = 0.8f; Sure = 0.2f + 0.4f * Loud; W = Loud > 0.45f ? EDinoWhat::Predator : W; } }
		else { Am = 0.07f + 0.20f * Loud; Threat = 0.55f; Sure = 0.15f + 0.35f * Loud; }
		break;
	case EDinoNoise::Brush: Am = S ? 0.02f : 0.07f + 0.15f * Loud; Threat = 0.45f; break;
	case EDinoNoise::Branch: Am = 0.12f + 0.2f * Loud; Threat = 0.45f; break;
	case EDinoNoise::Bolt: Am = 0.12f + 0.25f * Loud; Threat = 0.6f; Sure = 0.3f; break;
	case EDinoNoise::Splash: Am = S ? 0.f : 0.05f + 0.12f * Loud; Threat = 0.4f; break;
	case EDinoNoise::Voice: if (S && S->P->Hunts > 0 && !IsPredator()) { Am = 0.2f + 0.2f * Loud; W = EDinoWhat::Predator; Sure = 0.6f; Threat = 0.9f; } break;
	case EDinoNoise::AlarmCall: { const bool bSame = S && S->Who.Species == Who.Species; Am = ((bMate ? 0.30f : bSame ? 0.22f : 0.12f) + 0.14f * Loud) * FMath::Clamp(1.15f - D / 420.f, 0.15f, 1.f); Threat = 0.6f; Sure = 0.3f; if (IsPredator() && !bMate) { Am *= 0.3f; } break; }
	case EDinoNoise::Shot: Am = P->ShotFear * FMath::Clamp(1.08f - D / 850.f, 0.16f, 0.97f); Threat = 0.85f; Sure = 0.5f; break;
	case EDinoNoise::BulletImpact: Am = 0.25f + 0.3f * Loud; Threat = 0.6f; if (D < 70.f) { CrackAt = Now; CrackFrom = Sp2; } break;
	case EDinoNoise::Thunder: Am = 0.10f + 0.08f * Loud; Threat = 0.1f; break;
	case EDinoNoise::BodyFall: Am = 0.16f + 0.2f * Loud; Threat = 0.5f; break;
	case EDinoNoise::Fight: Am = 0.12f + 0.15f * Loud; Threat = 0.4f; break;
	}
	if (P->Hunts > 0 && Now > CoolUntil && (E.Type == EDinoNoise::Shot || (E.Type == EDinoNoise::AlarmCall && Chance(0.03f)) || E.Type == EDinoNoise::BodyFall || E.Type == EDinoNoise::Fight || (E.Type == EDinoNoise::Step && !S)) && Appetite() > 0.3f)
	{
		// something happens over there; meat, perhaps
		Interest = Sp2 + FVector2D(R(-1, 1), R(-1, 1)) * D * 18.0; if (E.Type == EDinoNoise::Shot) Am *= 0.5f;
	}
	if (P->Hunts > 0 && S && !S->IsPredator() && Src >= 0 && (E.Type == EDinoNoise::Step || E.Type == EDinoNoise::AlarmCall || E.Type == EDinoNoise::Voice || E.Type == EDinoNoise::Splash))
	{
		// prey moves or calls over there
		double& T = MoodAt.FindOrAdd(-2000 - Src, -1e9);
		if (Now - T > 3.0) { T = Now; FDinoEvidence V; V.Sense = EDinoSense::Hearing; V.What = EDinoWhat::Prey; V.Entity = Src; V.Where = Pos() + (Sp2 - Pos()).GetRotated(R(-10, 10)) * R(0.8f, 1.25f); V.Err = FMath::Max(4.f, D * 0.2f); V.Sure = 0.3f + 0.3f * Loud; V.Threat = 0; Notice(V); }
	}
	if (Am <= 0.f) return;
	if (E.Type == EDinoNoise::Step) Am *= FMath::Clamp(Margin / 12.f, 0.15f, 1.f);          // at the edge of hearing: hardly more than a feeling
	float& H = Habit[FMath::Min(int32(E.Type), 11)]; Am *= P->HearWeight * (1.f - H) * FMath::Min(1.f, 0.5f + 0.7f * Attention());
	H = FMath::Min(0.8f, H + (E.Type == EDinoNoise::Thunder ? 0.35f : E.Type == EDinoNoise::Step ? 0.05f : E.Type == EDinoNoise::Shot ? 0.12f : 0.09f));
	if (E.Type == EDinoNoise::Step || E.Type == EDinoNoise::Brush) { double& T = MoodAt.FindOrAdd(-10 - (S ? Src : -1), -1e9); if (Now - T < 0.8) return; T = Now; }
	const float Turn = R(-1.f, 1.f) * (E.Type == EDinoNoise::Shot ? 25.f : FMath::Lerp(28.f, 6.f, Loud)), Guess = R(0.65f, 1.45f);
	FDinoEvidence N; N.Sense = EDinoSense::Hearing; N.What = W; N.Amount = FMath::Min(Am, 0.95f); N.Sure = Sure; N.Threat = Threat; N.Entity = -1;
	N.bShot = E.Type == EDinoNoise::Shot; if (N.bShot) N.Cap = FMath::Clamp(1.35f - D / 800.f, 0.3f, 1.f);
	if (S && !S->IsPredator() && (E.Type == EDinoNoise::AlarmCall || E.Type == EDinoNoise::Step)) N.Root = S->CauseAt;
	if (E.Type == EDinoNoise::Shot && Am > 0.12f) { Nerves = FMath::Min(1.f, Nerves + Am * (0.5f + 0.6f * Who.Caution)); if (D < 450.f && P->Hunts <= 0) Remember(Pos() + (Sp2 - Pos()).GetRotated(R(-15, 15)) * R(0.7f, 1.3f), 2.2f, DinoAI::Common().DangerRadius, 0); }
	N.Where = Pos() + (Sp2 - Pos()).GetRotated(Turn) * Guess; N.Err = FMath::Max(3.f, D * 0.35f);
	if (E.Type == EDinoNoise::AlarmCall && S)
	{
		// the danger is not where the voice is; if it can see the caller, it looks where that one looks
		const FDinoBelief* B = S->MainDanger(); N.Where = B && D < 80 ? B->Where + FVector2D(R(-1, 1), R(-1, 1)) * (1500.0 + D * 40.0) : Sp2 + FVector2D(1, 0).GetRotated(R(0, 360)) * 7000.0; N.Err = 40.f + 0.3f * D;
	}
	Notice(N, Reaction() * R(0.7f, 1.6f) + D / 340.f);
}

void FDinoMind::Smell(float Dt)
{
	if (!Eco.Stim) return;
	const FVector Nose = Body->Eye(); const float Deep = NoseUntil > Now ? 2.2f : 1.f;   // it lifts the head and draws in the air
	static const FName Hunter(TEXT("Hunter")), Pred(TEXT("Predator"));
	FVector Up = Nose; const float Wash = 1.f - 0.55f * Eco.Sky.Rain, C = Eco.Stim->SmellAt(Nose, Hunter, &Up) * Deep * Wash;
	if (C > P->SmellThreshold)
	{
		LastSmellGood = Now; const float X = FMath::Clamp(1.f + FMath::Log2(C / P->SmellThreshold), 1.f, 6.f);
		FDinoEvidence E; E.Sense = EDinoSense::Smell; E.What = EDinoWhat::Man; E.Where = FVector2D(Up); E.Err = 12.f + 0.3f * DistM(Pos(), E.Where); E.Sure = 0.35f + 0.1f * X;
		E.Threat = P->ManThreat; E.Amount = FMath::Min(0.5f, 0.05f + 0.07f * X) * P->SmellWeight * (IsPredator() ? 0.35f : 1.f);
		double& T = MoodAt.FindOrAdd(-1000, -1e9); if (Now - T > R(1.5f, 3.5f)) { T = Now; Notice(E, Reaction() * R(1.f, 2.5f)); }
	}
	if (P->Hunts > 0)
	{
		// herds up-wind
		double& T = MoodAt.FindOrAdd(-1003, -1e9);
		if (Now - T > 4.0)
		{
			T = Now; int32 Who_; const float Cz = Eco.PreySmell(Pos(), Who_);
			if (Cz > 1.f && Who_ >= 0) { FDinoEvidence E; E.Sense = EDinoSense::Smell; E.What = EDinoWhat::Prey; E.Entity = Who_; E.Where = Eco.Minds[Who_]->Pos() + FVector2D(R(-1, 1), R(-1, 1)) * 3000.0; E.Err = 35.f; E.Sure = 0.4f; E.Threat = 0; Notice(E); }
		}
	}
	if (!IsPredator())
	{
		const float Cp = Eco.Stim->SmellAt(Nose, Pred, &Up) * Deep * Wash; double& T = MoodAt.FindOrAdd(-1001, -1e9);
		if (Cp > P->SmellThreshold && Now - T > 6.0)
		{
			T = Now; const float X = FMath::Clamp(1.f + FMath::Log2(Cp / P->SmellThreshold), 1.f, 5.f);
			FDinoEvidence E; E.Sense = EDinoSense::Smell; E.What = EDinoWhat::Predator; E.Where = FVector2D(Up); E.Err = 20.f; E.Sure = 0.3f + 0.1f * X; E.Threat = P->PredatorThreat; E.Amount = (0.05f + 0.06f * X) * P->SmellWeight; Notice(E);
		}
		// his steps on the ground
		if (P->SmellThreshold < 0.35f && Eco.TrailAt(Pos(), 3.f, 600.f) >= 0) { double& Tt = MoodAt.FindOrAdd(-1002, -1e9); if (Now - Tt > 90.0) { Tt = Now; FDinoEvidence E; E.Sense = EDinoSense::Smell; E.What = EDinoWhat::Man; E.Where = Pos() + Forward() * 4000.0; E.Err = 60.f; E.Sure = 0.35f; E.Threat = 0.6f; E.Amount = 0.22f; Notice(E); } }
	}
}

void FDinoMind::Absorb(const FDinoEvidence& In)
{
	FDinoEvidence E = In;
	// The bullet is faster than its bang: who has not seen the man hears the crack and the blow beside it first, and many take that place for the danger.
	// This is why a herd may run towards the rifle.
	if (E.bShot && Now - CrackAt < 3.0 && SeenMan < 0.7f && P->Hunts <= 0.f)
	{
		if (Now - CrackJudged > 8.0) { CrackJudged = Now; bCrackFools = Chance(0.72f - 0.35f * Who.Caution); }
		if (bCrackFools) { E.Where = CrackFrom + (CrackFrom - Pos()).GetSafeNormal() * R(200, 1200) + FVector2D(R(-1, 1), R(-1, 1)) * 400.0; E.Err = 9.f; }
	}
	if (E.Amount > 0.02f && E.Root < 1e8) CauseAt = FMath::Max(CauseAt, E.Root);
	if (E.Amount > 0) Suspicion = FMath::Max(Suspicion, FMath::Min(E.Cap, 1.f - (1.f - Suspicion) * (1.f - FMath::Min(0.97f, E.Amount * (0.75f + 0.5f * Who.Caution) * (1.f + 0.5f * Nerves)))));
	FDinoBelief* B = nullptr;
	for (FDinoBelief& X : Beliefs)
	{
		if (E.Entity != -1 && X.Entity == E.Entity) { B = &X; break; }
		if (E.What == EDinoWhat::Prey && X.What == EDinoWhat::Prey && E.Entity >= 0 && X.Entity >= 0 && Eco.Minds[X.Entity]->Group == Eco.Minds[E.Entity]->Group) { if (X.Entity == Prey && Now - X.Last < 3.0) return; B = &X; break; }   // one herd, one idea; the chosen one stays in the eye
		const bool bKind = X.What == E.What || X.What == EDinoWhat::Unknown || E.What == EDinoWhat::Unknown;
		if (bKind && !(X.Entity != -1 && E.Entity != -1) && DistM(X.Where, E.Where) < X.Err + E.Err + 15.f) B = &X;
	}
	if (!B)
	{
		if (Beliefs.Num() >= 5) { int32 W = -1; for (int32 i = 0; i < Beliefs.Num(); ++i) if (!(Beliefs[i].Entity >= 0 && Beliefs[i].Entity == Prey) && (W < 0 || Beliefs[i].Sure * (0.1f + Beliefs[i].Threat) < Beliefs[W].Sure * (0.1f + Beliefs[W].Threat))) W = i; Beliefs.RemoveAt(FMath::Max(0, W)); }
		B = &Beliefs.AddDefaulted_GetRef(); B->First = Now; B->Where = E.Where; B->Err = E.Err; B->What = E.What; B->Entity = E.Entity;
	}
	const bool bClear = E.Sense == EDinoSense::Sight && E.Sure > 0.5f;
	const float Wt = bClear ? 1.f : FMath::Clamp(FMath::Square(B->Err) / (FMath::Square(B->Err) + FMath::Square(E.Err)), 0.1f, 0.9f);
	B->Where = FMath::Lerp(B->Where, E.Where, Wt); B->Err = bClear ? E.Err : FMath::Max(3.f, FMath::Min(B->Err, FMath::Lerp(B->Err, E.Err, Wt)) * 0.9f); B->Vel = E.Vel;
	if (E.Entity != -1 && !(B->Entity >= 0 && B->Entity == Prey)) B->Entity = E.Entity;
	if (E.What != EDinoWhat::Unknown && (B->What == EDinoWhat::Unknown || E.Sure > B->Sure)) B->What = E.What;
	B->Sure = FMath::Max(B->Sure, FMath::Min(1.f - (1.f - B->Sure) * (1.f - 0.75f * E.Sure), E.Root < E.At - 6.0 || E.Sense == EDinoSense::Mood ? 0.6f : 1.f)); B->Threat = FMath::Max(B->Threat * 0.9f, E.Threat); B->Last = Now; B->Sense = E.Sense; if (bClear) B->Seen = Now;
}

const FDinoBelief* FDinoMind::MainDanger() const
{
	const FDinoBelief* Best = nullptr; float S = 0.12f;
	for (const FDinoBelief& B : Beliefs) { if (B.What == EDinoWhat::Prey || B.What == EDinoWhat::Carcass) continue; const float V = B.Sure * B.Threat / (1.f + DistM(Pos(), B.Where) / 90.f); if (V > S * 0.5f && (!Best || V > S)) { S = V; Best = &B; } }
	return Best;
}
const FDinoBelief* FDinoMind::Believes(EDinoWhat W, float MinSure) const
{
	const FDinoBelief* Best = nullptr; for (const FDinoBelief& B : Beliefs) if (B.What == W && B.Sure >= MinSure && (!Best || B.Sure / (30.f + DistM(Pos(), B.Where)) > Best->Sure / (30.f + DistM(Pos(), Best->Where)))) Best = &B;
	return Best;
}

void FDinoMind::UpdateAlarm(float Dt)
{
	const FDinoAICommon& C = DinoAI::Common();
	for (int32 i = Pending.Num() - 1; i >= 0; --i) if (Pending[i].At <= Now) { const FDinoEvidence E = Pending[i]; Pending.RemoveAtSwap(i); Absorb(E); }
	const float Tau = P->CalmTime * (0.6f + 0.8f * Who.Caution) * (bWounded ? 2.f : 1.f) * (MainDanger() ? 1.f : 0.5f) * (Now - CauseAt > 40 ? 0.6f : 1.f);
	Suspicion *= FMath::Exp(-Dt / Tau);
	float Floor = 0.f;
	for (int32 i = Beliefs.Num() - 1; i >= 0; --i)
	{
		FDinoBelief& B = Beliefs[i];
		if (!B.Visible(Now)) { B.Sure *= FMath::Exp(-Dt / (C.ThreatFade * (B.What == EDinoWhat::Unknown ? 0.8f : 1.6f))); B.Err = FMath::Min(150.f, B.Err + Dt * 0.7f); }
		else if (B.Sure * B.Threat > 0.4f && !(IsPredator() && P->Hunts > 0))
		{
			const float Reach = (B.What == EDinoWhat::Predator ? P->FlightDistance * 2.4f * B.Threat : P->AlertDistance * 1.15f); const float D = DistM(Pos(), B.Where);
			Floor = FMath::Max(Floor, FMath::Clamp((Reach - D) / Reach, 0.f, 1.f) * 0.85f * (0.45f + 0.55f * float(FMath::Exp(-(Now - B.First) / 200.0))));
		}
		if (B.Sure < (B.Entity >= 0 && B.Entity == Prey ? 0.01f : 0.08f)) Beliefs.RemoveAt(i);
	}
	Suspicion = FMath::Max(Suspicion, Floor);
	const float K = 1.3f - 0.6f * Who.Caution, A1 = C.Attentive * K, A2 = C.Alarmed * K, A3 = FMath::Min(0.95f, C.Flight * K);
	const bool bOld = CauseAt <= Dismissed && Floor < A1;       // nothing new since it was dismissed
	int32 L = 0; const int32 Cur = FMath::Min(int32(Alarm), 3);
	if (Suspicion >= A3) L = 3; else if (Suspicion >= A2) L = 2; else if (Suspicion >= A1) L = 1;
	const float Down[4] = { 0, A1 * 0.6f, A2 * 0.65f, A3 * 0.75f };
	if (L < Cur && Suspicion > Down[Cur]) L = Cur;
	if (bOld && L == 1) L = 0;
	EDinoAlarm New = EDinoAlarm(FMath::Min(L, 2));          // running or fighting is a decision, not a level
	if (Task == EDinoTask::Flee || (Task == EDinoTask::Leave && WantSpeed > P->Trot)) New = EDinoAlarm::Flight;
	else if (Task == EDinoTask::Warn || Task == EDinoTask::Charge || Task == EDinoTask::Rush || (Task == EDinoTask::Guard && Phase > 0)) New = EDinoAlarm::Attack;
	else if (Task == EDinoTask::LookBack || Task == EDinoTask::Recover || Task == EDinoTask::Guard) New = FMath::Max(New, EDinoAlarm::Alarmed);
	if (New != Alarm) SetAlarm(New);
}

void FDinoMind::SetAlarm(EDinoAlarm A)
{
	static const TCHAR* L[5] = { TEXT("calm"), TEXT("attentive"), TEXT("alarmed"), TEXT("flight"), TEXT("attack") };
	const FDinoBelief* B = MainDanger(); static const TCHAR* Se[5] = { TEXT("sight"), TEXT("hearing"), TEXT("smell"), TEXT("the others"), TEXT("pain") };
	Eco.Log(*this, TEXT("alarm"), FString::Printf(TEXT("%s -> %s%s"), L[int32(Alarm)], L[int32(A)], B && A > Alarm ? *FString::Printf(TEXT(" (%s by %s, %.0f m, sure %.2f)"), WhatName(B->What), Se[int32(B->Sense)], DistM(Pos(), B->Where), B->Sure) : TEXT("")));
	if (A > Alarm) ++AlarmSerial;
	Alarm = A; AlarmAt = Now;
}
