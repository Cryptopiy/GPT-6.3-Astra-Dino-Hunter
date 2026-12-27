// Everyday life as others can see it from afar: feeding with short steps, drinking in turns, resting, mud, trunks, play, small quarrels,
// setting off one after the other, waiting for the slow ones, finding each other again.
#include "AI/DinoEcosystem.h"


// ------------------------------------------------------------------------------------------------ places close by
bool FDinoMind::PickBite()
{
	FVector2D Best = Pos(); float Bs = -1e9f; const FDinoGroup& Gr = G(); const int32 Sp = int32(Who.Species); const FVector2D F = Forward();
	const bool bFar = Bouts % 5 == 4; const bool bM = bCalf && Eco.Minds.IsValidIndex(Mother);
	const FVector2D About = bM ? Eco.Minds[Mother]->Pos() : Gr.Anchor; const float Room = bM ? 9.f : Gr.AnchorR;
	for (int32 k = 0; k < 10; ++k)
	{
		const float A = (k < 6 ? R(-55, 55) : R(-170, 170)), L = bFar ? R(6, 20) : R(1.4f, 4.5f); const FVector2D Q = Pos() + F.GetRotated(A) * L * 100.0;
		const uint8 C = Eco.Nav.CostAt(Sp, Q); if (!C || Eco.Map.DepthAt(Q) > 15.f) continue;
		float S = Eco.FoodAt(*P, Q) * 1.6f - 0.004f * FMath::Abs(A) - 0.02f * C / 16.f - FMath::Max(0.f, DistM(Q, About) - Room) * 0.06f + R(0, 0.35f);
		for (int32 I : Gr.Members) if (I != Index && Eco.Minds[I]->bAlive && I != Mother && !Eco.Minds[I]->bCalf) S -= 0.9f * FMath::Clamp(1.f - DistM(Q, Eco.Minds[I]->Pos()) / P->Spacing, 0.f, 1.f);
		if (S > Bs) { Bs = S; Best = Q; }
	}
	Spot = Best; bSpot = Bs > -1e8f; return bSpot;
}

bool FDinoMind::PickDrink()
{
	int32 X, Y; FDinoAIMap::ToCell(Pos(), X, Y); float Bs = -1e9f; const FDinoAIMap& M = Eco.Map; const int32 Sp = int32(Who.Species), Rr = 20;
	for (int32 a = -Rr; a <= Rr; ++a) for (int32 b = -Rr; b <= Rr; ++b)
	{
		if (X + a < 1 || Y + b < 1 || X + a > M.N - 2 || Y + b > M.N - 2) continue;
		const int32 I = M.Index(X + a, Y + b);
		if (M.Depth[I] > 12.f || M.Shore[I] > 32 || M.Slope[I] > 18 || M.Solid[I]) continue;
		int32 W = -1; for (int32 J : { I - 1, I + 1, I - M.N, I + M.N }) if (M.Depth[J] > 12.f && M.Depth[J] < 110.f) W = J;
		if (W < 0) continue;
		const FVector2D Q = M.Centre(I); if (!Eco.Nav.Reachable(Sp, Pos(), Q)) continue;
		float S = -DistM(Q, Pos()) * 0.03f - M.Slope[I] * 0.03f - M.Trees[I] / 400.f + R(0, 0.35f);
		for (int32 k : G().Members) if (k != Index && Eco.Minds[k]->Task == EDinoTask::Drink && Eco.Minds[k]->bSpot) S -= 1.2f * FMath::Clamp(1.f - DistM(Q, Eco.Minds[k]->Spot) / (P->Width * 1.6f + 1.5f), 0.f, 1.f);
		if (S > Bs)
		{
			Bs = S; const FVector2D D = (M.Centre(W) - Q).GetSafeNormal(); Spot = Q + D * FMath::Max(0.0, 150.0 - P->Length * 38.0); SpotYaw = YawOf(D);
			if (!Eco.Nav.Passable(Sp, Spot)) Spot = Q;
		}
	}
	bSpot = Bs > -1e8f; return bSpot;
}

bool FDinoMind::PickRest()
{
	const int32 Sp = int32(Who.Species); float Bs = -1e9f; const bool bM = bCalf && Eco.Minds.IsValidIndex(Mother);
	const FVector2D C = bM ? Eco.Minds[Mother]->Pos() : (DistM(Pos(), G().Centre) < 45 ? G().Centre : Pos());
	for (int32 k = 0; k < 14; ++k)
	{
		const FVector2D Q = C + FVector2D(R(-1, 1), R(-1, 1)) * 100.0 * (bCalf ? 7.f : 16.f + 2.f * G().Alive);
		const uint8 Co = Eco.Nav.CostAt(Sp, Q); if (!Co || Eco.Map.DepthAt(Q) > 3.f) continue;
		const int32 I = FDinoAIMap::CellAt(Q); const float T = Eco.Map.Trees[I] / 255.f;
		float S = (P->CoverLove >= 0 ? T : 1.f - T) * FMath::Abs(P->CoverLove) - Eco.Map.Slope[I] * 0.03f - DistM(Q, Pos()) * 0.012f - (Eco.Map.Trail[I] < 25 ? 0.4f : 0.f) + R(0, 0.3f);
		for (int32 i : G().Members) if (i != Index && Eco.Minds[i]->bAlive) S -= 1.5f * FMath::Clamp(1.f - DistM(Q, Eco.Minds[i]->bSpot ? Eco.Minds[i]->Spot : Eco.Minds[i]->Pos()) / (P->Length * (bCalf ? 0.6f : 0.95f)), 0.f, 1.f);
		if (S > Bs) { Bs = S; Spot = Q; }
	}
	bSpot = Bs > -1e8f; SpotYaw = R(-180, 180); return bSpot;
}

bool FDinoMind::PickTrunk()
{
	TArray<FDinoAITrunk> T; Eco.Map.Trunks(Pos(), 3000, T); float Bs = -1e9f; const int32 Sp = int32(Who.Species);
	for (const FDinoAITrunk& K : T)
	{
		if (K.R < 11.f) continue;
		const FVector2D D = (Pos() - K.P).GetSafeNormal(), Q = K.P + D * (K.R + P->Width * 55.0 * Who.Size); if (!Eco.Nav.Passable(Sp, Q)) continue;
		const float S = -DistM(Q, Pos()) + R(0, 6); if (S > Bs) { Bs = S; Spot = Q; SpotYaw = YawOf(FVector2D(-D.Y, D.X)); bSpot = true; }
	}
	return bSpot;
}

/** Looks here and there, never in step with the others. */
void FDinoMind::Glance(float Every)
{
	if (Now < NextIdle) return;
	NextIdle = Now + Every * R(0.4f, 1.8f);
	if (Chance(0.7f)) Look(Pos() + Forward().GetRotated(R(-95, 95)) * R(1500, 9000), 1.5f); else Wish.bGaze = false;
}

// ------------------------------------------------------------------------------------------------ doing it
void FDinoMind::Everyday(float Dt)
{
	FDinoGroup& Gr = G(); const EDinoAct A = Body->Playing();
	if (Rising()) { Halt(); return; }
	const bool bWay = Task == EDinoTask::Lead || Task == EDinoTask::Follow;
	if (P->ContactCallEvery > 0 && Alarm == EDinoAlarm::Calm && Task != EDinoTask::Sleep && Gr.Alive > 1 && Chance(Dt / P->ContactCallEvery * (bWay ? 2.f : 1.f)))
		Speak(HeadDown() || Lying() ? EDinoAct::None : EDinoAct::Call, TEXT("contact"), P->ContactCallDb, false, 12.f);
	switch (Task)
	{
	case EDinoTask::Idle:
		if (bSpot) { if (GoTo(Spot, P->Walk, 2.f)) bSpot = false; break; }
		Halt(); Glance(4.f);
		if (A == EDinoAct::None && Chance(Dt * 0.09f)) { const float K = Rand.FRand(); Do(K < 0.25f ? EDinoAct::SniffGround : K < 0.45f ? EDinoAct::SniffAir : K < 0.62f ? EDinoAct::Shake : K < 0.75f ? EDinoAct::Stretch : EDinoAct::Chew, R(2, 6)); }
		break;
	case EDinoTask::Watch:
		Halt(); Glance(3.2f);
		if (A == EDinoAct::None && Chance(Dt * 0.08f)) { Do(Chance(0.5f) ? EDinoAct::SniffAir : EDinoAct::Listen, R(3, 5)); NoseUntil = Now + 4; }
		if (Phase == 0) { SpotYaw = Body->Yaw + (Chance(0.4f) ? R(-70, 70) : 0.f); Phase = 1; }
		FaceYaw(SpotYaw); break;
	case EDinoTask::Feed: DoFeed(Dt); break;
	case EDinoTask::Drink: DoDrink(Dt); break;
	case EDinoTask::Rest: case EDinoTask::Sleep: DoRest(Dt); break;
	case EDinoTask::Bathe:
		if (!bSpot)
		{
			const int32 C = Eco.Map.Places[FDinoAIMap::PlaceAt(Pos())].Mud; if (C < 0) { TaskUntil = Now; Mud *= 0.7f; break; }
			Spot = FDinoAIMap::Centre(C) + FVector2D(R(-250, 250), R(-250, 250)); bSpot = true;
			for (int32 I : Gr.Members) if (I != Index && Eco.Minds[I]->Task == EDinoTask::Bathe && Eco.Minds[I]->bSpot) { TaskUntil = Now; Mud *= 0.85f; }   // one at a time
			if (!Eco.Nav.Reachable(int32(Who.Species), Pos(), Spot)) { TaskUntil = Now; Mud *= 0.6f; }
		}
		if (Phase == 0) { if (GoTo(Spot, P->Walk * 0.8f, 1.2f)) NextPhase(1, R(18, 48)); break; }
		Halt();
		if (Phase == 1) { if (A != EDinoAct::Wallow) Do(EDinoAct::Wallow, float(PhaseUntil - Now) + 1); if (Now >= PhaseUntil) { Do(EDinoAct::GetUp); NextPhase(2, 7); Mud = 0; } }
		else if (Phase == 2) { if (A == EDinoAct::None) { Do(EDinoAct::Shake); NextPhase(3, 4); } }
		else if (Now >= PhaseUntil) TaskUntil = Now;
		break;
	case EDinoTask::Scratch:
		if (!bSpot && !PickTrunk()) { TaskUntil = Now; Itch *= 0.6f; break; }
		if (Phase == 0) { if (GoTo(Spot, P->Walk * 0.8f, 1.1f)) NextPhase(1, R(3, 5)); break; }
		Halt(); FaceYaw(SpotYaw); if (Now < PhaseUntil) break;
		if (Phase == 1) { NextPhase(2, R(8, 18)); Do(EDinoAct::Scratch, float(PhaseUntil - Now)); } else { Itch = R(0, 0.15f); TaskUntil = Now; }
		break;
	case EDinoTask::Play: DoPlay(Dt); break;
	case EDinoTask::Spar: DoSpar(Dt); break;
	case EDinoTask::Lead: DoLead(Dt); break;
	case EDinoTask::Follow: DoFollow(Dt); break;
	case EDinoTask::Regroup:
	{
		if (Gr.Alive < 2 || DistM(Pos(), Gr.Centre) < FMath::Max(24.f, Gr.AnchorR * 0.6f)) { SetTask(EDinoTask::Idle, TEXT("with the others again"), R(2, 9)); break; }
		const FVector2D Q = Now - HeardMateAt < 40 ? HeardMate : Gr.Centre; const float D = DistM(Pos(), Q);
		if (Chance(Dt / 16.f)) Speak(EDinoAct::Call, TEXT("contact"), P->ContactCallDb + 4, false, 9.f);
		if (Phase == 0) { Halt(); Glance(2.f); if (Now >= PhaseUntil) NextPhase(PhaseUntil == TaskSince ? 0 : 1, R(1.5f, 6)); }
		else if (GoTo(D > 14.f ? Q : Gr.Centre, D > 120 ? P->Travel * 1.2f : P->Travel, 8.f)) NextPhase(0, R(2, 6));
		break;
	}
	case EDinoTask::Explore:
		if (Phase == 0) { if (GoTo(Interest, P->Walk, 4.f)) { NextPhase(1, 6); Do(EDinoAct::SniffGround, 4); } } else { Halt(); if (Now >= PhaseUntil) TaskUntil = Now; }
		break;
	default: break;
	}
	if (Now >= TaskUntil && Task != EDinoTask::Idle && !Rising())
	{
		if (Lying()) { StandUp(); LastRest = Now; }
		else { Partner = -1; SetTask(EDinoTask::Idle, TEXT("done"), R(0.8f, Task == EDinoTask::Rest || Task == EDinoTask::Sleep ? 6.f : 2.5f)); }
	}
}

void FDinoMind::DoFeed(float Dt)
{
	const FDinoGroup& Gr = G();
	if (!bSpot) { if (!PickBite()) { TaskUntil = Now; return; } Phase = 0; ++Bouts; }
	if (Phase == 0)
	{
		Wish.bGaze = false; if (DistM(Pos(), Spot) > 30.f) { bSpot = false; return; }
		if (PhaseUntil < Now - 14) PhaseUntil = Now;                                        // begins to walk there
		else if (Now - PhaseUntil > 9 && DistM(Pos(), Spot) < 9) { bSpot = false; return; }    // cannot get at it: another bite
		if (!GoTo(Spot, P->Walk * (Bouts % 5 == 0 ? 0.85f : 0.55f), 0.5f + P->Length * 0.08f)) return;
		int32 Mates = 0; for (int32 I : Gr.Members) if (I != Index && Eco.Minds[I]->bAlive && DistM(Eco.Minds[I]->Pos(), Pos()) < 45) ++Mates;
		NextPhase(1, P->FeedBout * R(0.45f, 1.7f) * (1.35f - 0.7f * Who.Caution) * (1.f - 0.55f * Nerves) * (1.f + 0.06f * FMath::Min(Mates, 8)));   // many eyes: longer with the head down
		EDinoAct Bite = EDinoAct::Graze; const EDinoZone Z = Eco.Map.ZoneAt(Pos());
		if (P->Sneak > 0) Bite = Chance(0.7f) ? EDinoAct::SniffGround : EDinoAct::Pounce;                                     // small life in the moss
		else if ((Z == EDinoZone::Willow || Z == EDinoZone::Aspen || Z == EDinoZone::YoungForest || Z == EDinoZone::OldForest) && Chance(P->Browse)) Bite = EDinoAct::Browse;
		const FVector T(Pos() + Forward() * P->Length * 45.0, Eco.Map.HeightAt(Pos()) + (Bite == EDinoAct::Browse ? P->EyeHeight * 100.0 : 8.0));
		Do(Bite, Bite == EDinoAct::Pounce ? 0.f : float(PhaseUntil - Now), &T);
	}
	else if (Phase == 1)
	{
		Halt(); float& E = Eco.Eaten[FDinoAIMap::PlaceAt(Pos())]; E = FMath::Min(1.f, E + Dt * 0.00012f * FMath::Clamp(P->Mass / 2000.f, 0.3f, 2.5f));
		if (Now >= PhaseUntil)
		{
			NextPhase(2, P->ScanBout * R(0.5f, 1.9f) * (0.7f + 0.7f * Who.Caution) * (1.f + 1.5f * Nerves)); Do(EDinoAct::Chew, float(PhaseUntil - Now));
			Look(Pos() + Forward().GetRotated(R(-100, 100)) * R(2000, 8000), 1.5f);
		}
	}
	else
	{
		Halt(); if (Now < PhaseUntil) return;
		bSpot = false; Wish.bGaze = false;
		if (bCalf) return;
		for (int32 I : Gr.Members)
		{
			if (I == Index) continue;
			FDinoMind& O = *Eco.Minds[I];
			if (O.bAlive && !O.bCalf && O.Task == EDinoTask::Feed && DistM(O.Pos(), Pos()) < P->Spacing * 0.42f && Weight() > O.Weight() && Chance(0.35f))
			{
				O.bSpot = false; O.Bouts = 4; Look(O.Pos(), 1.5f); Do(EDinoAct::Threat, 1.8f); NextPhase(2, 2.f); bSpot = true;
				Eco.Log(*this, TEXT("quarrel"), FString::Printf(TEXT("pushes %d from its place"), O.Who.Id)); break;
			}
		}
	}
}

void FDinoMind::DoDrink(float Dt)
{
	const FDinoGroup& Gr = G();
	if (!bSpot && !PickDrink()) { Thirst *= 0.8f; TaskUntil = Now; return; }
	if (Phase == 0) { if (GoTo(Spot, P->Walk, 1.1f)) NextPhase(1, R(1, 4)); return; }
	Halt(); FaceYaw(SpotYaw);
	if (Phase == 1)
	{
		Glance(2.f); if (Now < PhaseUntil) return;
		int32 Down = 0, Near = 1;
		for (int32 I : Gr.Members) if (I != Index) { const FDinoMind& O = *Eco.Minds[I]; if (O.bAlive && !O.bCalf && DistM(O.Pos(), Pos()) < 60) { ++Near; if (O.Task == EDinoTask::Drink && O.Phase == 2) ++Down; } }
		if (!bCalf && Near > 1 && Down >= FMath::CeilToInt32(Near * 0.55f)) { NextPhase(1, R(2, 5)); return; }             // the others drink, somebody has to look out
		// Let the pose solver sample water at the individual's own muzzle reach.
		// A target based on total length put long-tailed animals well beyond reach.
		NextPhase(2, R(5, 12)); Do(EDinoAct::Drink, float(PhaseUntil - Now)); Wish.bGaze = false;
	}
	else if (Phase == 2)
	{
		Thirst = FMath::Max(0.f, Thirst - Dt * 0.022f);
		if (Now >= PhaseUntil) { NextPhase(3, R(2, 6)); Do(EDinoAct::None); Look(Pos() + Forward().GetRotated(R(-100, 100)) * 6000.0, 2.f); }
	}
	else if (Now >= PhaseUntil) { if (Thirst < 0.08f || Now >= TaskUntil) TaskUntil = Now; else NextPhase(1, R(0.2f, 1.5f)); }
}

void FDinoMind::DoRest(float Dt)
{
	const EDinoAct A = Body->Playing(); const bool bAsleep = Task == EDinoTask::Sleep;
	if (Phase == 4) { Halt(); Glance(3.f); return; }                                   // up again, looks round
	if (!bSpot && !Lying()) { if (!PickRest()) { TaskUntil = Now; return; } Phase = 0; }
	if (Phase == 0 && !Lying()) { if (GoTo(Spot, P->Walk * 0.8f, 1.6f)) NextPhase(1, bAsleep ? R(4, 25) : R(12, 70)); return; }
	Halt(); if (Phase == 0) NextPhase(2, bAsleep ? R(60, 220) : R(30, 120));
	if (Now >= TaskUntil - 6.0 && Lying()) { StandUp(); LastRest = Now; TaskUntil = Now + R(6, 9); Phase = 4; return; }
	if (Phase == 1)
	{
		if (!Lying()) { Glance(6.f); if (A == EDinoAct::None && Chance(Dt * 0.15f)) Do(EDinoAct::Chew, R(4, 9)); }
		if (Now >= PhaseUntil) { if (Suspicion < 0.12f && Chance(bAsleep ? 0.9f : 0.6f)) NextPhase(2, bAsleep ? R(60, 220) : R(30, 120)); else NextPhase(1, R(10, 40)); }
	}
	else if (Phase == 2)
	{
		if (!Lying() || (bAsleep && A != EDinoAct::Sleep)) Do(bAsleep ? EDinoAct::Sleep : EDinoAct::Lie, 900);
		Wish.EyesClosed = bAsleep ? 1.f : 0.25f; Wish.bGaze = false; if (Now >= PhaseUntil) NextPhase(3, R(4, 14));
	}
	else { if (A == EDinoAct::Sleep) Do(EDinoAct::Lie, 900); Wish.EyesClosed = 0; Glance(3.f); if (Now >= PhaseUntil) NextPhase(2, bAsleep ? R(60, 260) : R(30, 120)); }
}

void FDinoMind::DoPlay(float Dt)
{
	const FDinoMind* O = Eco.Minds.IsValidIndex(Partner) && Eco.Minds[Partner]->bAlive ? Eco.Minds[Partner].Get() : nullptr; const EDinoAct A = Body->Playing();
	if (O && (O->Alarm > EDinoAlarm::Calm || DistM(O->Pos(), Pos()) > 60)) { TaskUntil = Now; return; }
	// chase and be chased, changing roles; alone: short runs in circles
	const bool bRunner = !O || (int32((Now + FMath::Min(Index, Partner) * 1.7) / 6.5) & 1) == int32(Index < Partner);
	if (bRunner)
	{
		if (!bSpot || DistM(Pos(), Spot) < 2.5f || Now >= PhaseUntil)
		{
			if (bSpot && Chance(0.35f)) { bSpot = false; Halt(); Do(EDinoAct::Shake); return; }
			const FVector2D C = Eco.Minds.IsValidIndex(Mother) ? Eco.Minds[Mother]->Pos() : G().Centre;
			for (int32 k = 0; k < 6; ++k) { Spot = C + FVector2D(R(-1, 1), R(-1, 1)) * 1500.0; if (Eco.Nav.LineCost(int32(Who.Species), Pos(), Spot) > 0) { bSpot = true; break; } }
			PhaseUntil = Now + R(3, 7);
		}
		if (A == EDinoAct::Shake) Halt(); else if (bSpot) GoTo(Spot, P->Trot * 0.9f, 2.f); else Halt();
	}
	else
	{
		bSpot = false; if (DistM(Pos(), O->Pos()) > P->Length * 0.8f) { GoTo(O->Pos(), P->Trot, 1.5f); return; }
		Halt(); Face(O->Pos()); if (A == EDinoAct::None && Chance(Dt)) Do(EDinoAct::HeadPush, 2.f);
	}
}

void FDinoMind::DoSpar(float Dt)
{
	FDinoMind* O = Eco.Minds.IsValidIndex(Partner) && Eco.Minds[Partner]->Task == EDinoTask::Spar ? Eco.Minds[Partner].Get() : nullptr;
	if (!O || Alarm > EDinoAlarm::Calm) { Partner = -1; TaskUntil = Now; return; }
	const float D = DistM(Pos(), O->Pos()); const bool bFlank = Who.Species == EDinoSpecies::Pachycephalosaurus;
	// Pick a shared shoulder-to-hip line. Both animals approach it under their
	// own steering and can be interrupted by a threat, a tree or a slope.
	if (bFlank)
	{
		if (O->Partner != Index || O->Alarm > EDinoAlarm::Calm || !O->bAlive)
		{
			Partner = -1; TaskUntil = Now; Halt(); return;
		}
		if (!bSpot || !O->bSpot)
		{
			if (D > 4.5f || Eco.Nav.LineCost(int32(Who.Species), Pos(), O->Pos()) <= 0.f)
			{
				GoTo(O->Pos(), P->Walk, 2.4f);
				Look(O->Pos(), P->EyeHeight);
				return;
			}
			const FVector2D To = (O->Pos() - Pos()).GetSafeNormal();
			if (To.IsNearlyZero()) { TaskUntil = Now; return; }
			const float InsideSign = Chance(.5f) ? 1.f : -1.f;
			const float Scale = (Who.Size + O->Who.Size) * .5f;
			const FVector2D Mid = (Pos() + O->Pos()) * .5;
			const FVector2D Arm = To * (47.2 * Scale);
			// A passable navigation cell is wider than a sparring pair. Reserve
			// space for both flanks, the heads and the braced tails at their
			// actual relative angle, including a small lateral impulse.
			TArray<FDinoAITrunk> Trees;
			Eco.Map.Trunks(Mid, 560., Trees);
			auto ClearBody = [&Trees](const FVector2D& Root, const FVector2D& Facing, double Size)
			{
				for (const FDinoAITrunk& Tree : Trees)
				{
					const FVector2D ToTree = Tree.P - Root;
					const double Along = FVector2D::DotProduct(Facing, ToTree) / Size;
					const double Radius = Along < -84. ? 19. : (Along > 128. ? 28. : 53.);
					const double OnAxis = FMath::Clamp(Along, -236., 182.) * Size;
					const double Keep = Tree.R + Radius * Size;
					if ((ToTree - Facing * OnAxis).SizeSquared() < Keep * Keep) return false;
				}
				return true;
			};
			const int32 Sp = int32(Who.Species);
			bool bClear = false;
			for (int32 Sample = 0; Sample < 17 && !bClear; ++Sample)
			{
				const FVector2D At = Sample == 0 ? Mid :
					Mid + To.GetRotated((Sample - 1) * 137.508) * (51. * FMath::Sqrt(double(Sample)));
				const FVector2D A = At - Arm, B = At + Arm;
				if (!Eco.Nav.Passable(Sp, A) || !Eco.Nav.Passable(Sp, B) ||
					Eco.Nav.LineCost(Sp, Pos(), A) <= 0.f || Eco.Nav.LineCost(Sp, O->Pos(), B) <= 0.f) continue;
				for (float Sign : {InsideSign, -InsideSign})
				{
					const FVector2D Axis = To.GetRotated(-Sign * 59.);
					if (!ClearBody(A, Axis, Who.Size) || !ClearBody(B, -Axis, O->Who.Size)) continue;
					Spot = A; O->Spot = B;
					SpotYaw = YawOf(To) - Sign * 59.f; O->SpotYaw = SpotYaw + 180.f;
					bSpot = O->bSpot = bClear = true;
					break;
				}
			}
			if (!bClear) { TaskUntil = Now; Halt(); return; }
		}
		const float Left = DistM(Pos(), Spot);
		const float Speed = FMath::Clamp(Left * 1.47f, .086f, P->Walk*.72f);
		if (Left < 1.55f) FaceYaw(SpotYaw);
		if (!GoTo(Spot, Speed, .017f)) return;
		if (Now < PhaseUntil || Now < O->PhaseUntil || Index > Partner ||
			DistM(O->Pos(), O->Spot) > .041f || Body->SpeedMs() > .23f || O->Body->SpeedMs() > .23f ||
			FMath::Abs(FMath::FindDeltaAngleDegrees(Body->Yaw, SpotYaw)) > 6.f ||
			FMath::Abs(FMath::FindDeltaAngleDegrees(O->Body->Yaw, O->SpotYaw)) > 6.f) return;
		if (Bouts >= 3 + Who.Id % 3)
		{
			FDinoMind* Loser = Weight()*Who.MassKg < O->Weight()*O->Who.MassKg ? this : O;
			FDinoMind* Winner = Loser == this ? O : this;
			Eco.Log(*Loser, TEXT("spar"), FString::Printf(TEXT("gives way to %d"), Winner->Who.Id));
			Winner->Partner = Loser->Partner = -1;
			Winner->SetTask(EDinoTask::Watch, TEXT("won the bout"), R(3.f,8.f));
			Loser->SetTask(EDinoTask::Idle, TEXT("yields ground"), R(5.f,9.f));
			Loser->Spot = Loser->Pos() + (Loser->Pos() - Winner->Pos()).GetSafeNormal() * 610.0;
			Loser->bSpot = Eco.Nav.LineCost(int32(Who.Species), Loser->Pos(), Loser->Spot)>0.f;
			return;
		}
		// In the two opposite local frames the inside shoulder is on the
		// same side. A small difference in force lets either individual yield.
		const FVector2D ToOther = O->Pos() - Pos();
		FDinoActArgs Q;
		Q.Side = FVector2D::CrossProduct(Forward(),ToOther)>0. ? 1 : -1;
		Q.Strength = R(.92f,1.08f);
		Body->Act(EDinoAct::FlankButt,Q);
		Q.Strength = R(.91f,1.06f);
		O->Body->Act(EDinoAct::FlankButt,Q);
		O->Bouts = ++Bouts;
		NextPhase(1, R(3.2f,5.1f));
		O->PhaseUntil = PhaseUntil; O->Phase = 1;
		Eco.Log(*this,TEXT("flank_butt"),FString::Printf(TEXT("partner %d separation %.2f m"),O->Who.Id,D));
		Eco.Noise(this, EDinoNoise::Fight, Body->Pos, 66);
		return;
	}
	if (D > P->Length * 0.95f) { GoTo(O->Pos(), P->Walk, P->Length * 0.6f); if (D < P->Length * 1.6f) Face(O->Pos()); Look(O->Pos(), P->EyeHeight); return; }
	Halt(); Face(O->Pos());
	if (Now < PhaseUntil) return;
	if (Bouts >= 3 + int32(Who.Id % 3))
	{
		if (Weight() * Who.MassKg < O->Weight() * O->Who.MassKg)
		{
			Eco.Log(*this, TEXT("spar"), FString::Printf(TEXT("gives way to %d"), O->Who.Id)); O->TaskUntil = Now + 3; O->Partner = -1; Partner = -1;
			const FVector2D Away = Pos() + (Pos() - O->Pos()).GetSafeNormal() * 900.0; SetTask(EDinoTask::Idle, TEXT("lost"), 8); Spot = Away; bSpot = Eco.Nav.LineCost(int32(Who.Species), Pos(), Away) > 0;
		}
		else TaskUntil = FMath::Min(TaskUntil, Now + 4);
		return;
	}
	++Bouts; const float L = R(3, 7); NextPhase(1, L + R(1.5f, 5.f)); Do(EDinoAct::HeadPush, L); Eco.Noise(this, EDinoNoise::Fight, Body->Pos, 66);
}

void FDinoMind::DoLead(float Dt)
{
	FDinoGroup& Gr = G(); FDinoGroup::FPlan& Pn = Gr.Plan;
	if (!Pn.bOn || Pn.Leader != Index) { SetTask(EDinoTask::Idle, TEXT("no more way to lead"), 3); return; }
	if (Pn.Job && Pn.Job->Done(Now, Eco.bWaitForPaths))
	{
		Pn.Path = Pn.Job->Get(); Pn.Job.Reset();
		if (!Pn.Path->bComplete || Pn.Path->P.Num() < 2) { Pn.bOn = false; Pn.Path.Reset(); Gr.NextPlan = Now + R(20, 50); SetTask(EDinoTask::Idle, TEXT("no way there"), 4); return; }
	}
	if (!Pn.Path) { Halt(); Look(Pn.Goal, 2.f); return; }
	const bool bSafety = Pn.Need == EDinoNeed::Safety; float Behind = 0; int32 Coming = 0, All = 0;
	for (int32 I : Gr.Members) if (I != Index) { const FDinoMind& O = *Eco.Minds[I]; if (!O.bAlive || O.bCalf) continue; ++All; if (O.Task == EDinoTask::Follow) { ++Coming; Behind = FMath::Max(Behind, DistM(O.Pos(), Pos())); } }
	if (Phase == 1)
	{
		// stands, looks back, calls
		Halt(); Look(Gr.Centre, 1.5f); if (Chance(Dt * 0.12f)) Speak(EDinoAct::Call, TEXT("contact"), P->ContactCallDb, false, 7.f);
		if (Now >= PhaseUntil || (Coming > 0 && Behind < 22 + 2 * All)) { Phase = 2; Wish.bGaze = false; }
		return;
	}
	if (All > 0 && !bSafety && Coming * 3 < All && Now - Pn.Since > 14 && Phase == 0) { NextPhase(1, R(8, 22)); return; }
	if (All > 0 && Coming == 0 && Now - Pn.Since > 45 && !bSafety) { Pn.bOn = false; Gr.NextPlan = Now + R(60, 150); SetTask(EDinoTask::Regroup, TEXT("nobody came along"), 60); return; }
	const float V = Pn.Speed * (Behind > 35 + 2 * All ? 0.55f : 1.f);
	if (Along(Pn.Path, Pn.S, V, 0.f))
	{
		Gr.Anchor = Pn.Goal; Gr.ArrivedAt = Now; Pn.bOn = false; Gr.NextPlan = Now + R(50, 160); Eco.Log(*this, TEXT("arrive"), NeedName(Pn.Need));
		SetTask(EDinoTask::Idle, *FString::Printf(TEXT("arrived: %s"), NeedName(Pn.Need)), R(3, 10));
	}
	else { Glance(7.f); if (P->Sneak > 0 && Body->Playing() == EDinoAct::None && Chance(Dt * 0.05f)) Do(EDinoAct::SniffGround, 2); }
}

void FDinoMind::DoFollow(float Dt)
{
	if (bCalf)
	{
		const FDinoMind* M = Eco.Minds.IsValidIndex(Mother) ? Eco.Minds[Mother].Get() : nullptr; if (!M || !M->bAlive) { SetTask(EDinoTask::Idle, TEXT("no mother"), 2); return; }
		const FVector2D F = M->Forward(), Q = M->Pos() - F * M->P->Length * 22.0 + FVector2D(-F.Y, F.X) * Side * M->P->Width * 95.0; const float D = DistM(Pos(), Q);
		if (D > 1.6f) GoTo(Eco.Nav.Passable(int32(Who.Species), Q) ? Q : M->Pos(), FMath::Clamp(M->Body->SpeedMs() + (D - 3.f) * 0.35f, P->Walk * 0.7f, P->Run * 0.8f), 1.4f); else Halt();
		return;
	}
	const FDinoGroup::FPlan& Pn = G().Plan;
	if (JoinSerial != Pn.Serial) { SetTask(EDinoTask::Idle, TEXT("another way now"), R(0.5f, 4)); return; }
	if (!Pn.bOn)
	{
		// the first ones are there: walks up to its own place among them
		if (Phase != 7) { Phase = 7; bSpot = false; for (int32 k = 0; k < 8 && !bSpot; ++k) { Spot = G().Anchor + FVector2D(R(-1, 1), R(-1, 1)) * G().AnchorR * 70.0; bSpot = Eco.Nav.Reachable(int32(Who.Species), Pos(), Spot) && Eco.Map.DepthAt(Spot) < 15; } PhaseUntil = Now + 90; }
		if (!bSpot || GoTo(Spot, P->Walk * 1.1f, 3.f) || Now >= PhaseUntil) SetTask(EDinoTask::Idle, TEXT("there"), R(0.5f, 6)); else Glance(6.f);
		return;
	}
	if (!Pn.Path) { Halt(); return; }
	if (Phase == 0) { PathS = Pn.Path->Project(Pos(), 0.f, 200.f); Phase = 1; }
	const float Goal = Pn.S - Lag, L = Lane * (2.f + P->Width * 1.6f + 0.35f * P->Spacing * FMath::Sqrt(float(FMath::Min(G().Alive, 14)))) + 2.5f * FMath::PerlinNoise1D(float(Now * 0.05 + Index * 7.7));
	if (Goal < 1.f) { const FDinoMind& Le = *Eco.Minds[Pn.Leader]; if (DistM(Pos(), Le.Pos()) > Lag + 3) GoTo(Le.Pos(), P->Walk, Lag); else Halt(); return; }
	if (DistM(Pos(), Pn.Path->At(PathS)) > 22.f) { GoTo(Pn.Path->At(FMath::Max(PathS, Goal * 0.7f)), P->Travel * 1.15f, 6.f); return; }
	const float Err = Goal - PathS;
	if (Err < -3.f) { Halt(); Glance(4.f); return; }
	Along(Pn.Path, PathS, FMath::Clamp(Pn.Speed * (1.f + 0.05f * Err), P->Walk * 0.5f, P->Trot * 0.85f), L); Glance(9.f);
}
