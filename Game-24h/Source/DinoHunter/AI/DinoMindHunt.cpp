// Hunters. Tyrannosaur: tests the wind, follows a scent step by step, stalks, rushes, eats, guards. Deinonychus: freezes, slips behind
// cover, circles and follows a lone man, leaves when it is stared at. They know only what their senses told them.
#include "AI/DinoEcosystem.h"


float FDinoMind::Appetite() const { return FMath::Clamp(Hunger * 1.15f, 0.f, 1.f); }

/** A place that a man at Man cannot see, near enough to reach. */
bool FDinoMind::FindCover(const FVector2D& ManP, float MinR, float MaxR, bool bBehind)
{
	const int32 Sp = int32(Who.Species); const FVector ManEye(ManP, Eco.Map.HeightAt(ManP) + 160.0); float Bs = -1e9f; FVector2D Best = FVector2D::ZeroVector;
	const FVector2D Lk = Eco.Man.bThere && ManDist < 200 ? Eco.Man.Look.GetSafeNormal() : (Pos() - ManP).GetSafeNormal();
	const FVector2D Me = (Pos() - ManP).GetSafeNormal(); const float Dm = DistM(Pos(), ManP);
	for (int32 k = 0; k < 26; ++k)
	{
		FVector2D Q;
		if (bBehind || k % 2) Q = ManP + Me.GetRotated(Side * R(-12, 75)) * R(MinR, MaxR) * 100.0; else Q = Pos() + FVector2D(1, 0).GetRotated(R(0, 360)) * R(4, 34) * 100.0;
		const uint8 C = Eco.Nav.CostAt(Sp, Q); if (!C || !Eco.Nav.Reachable(Sp, Pos(), Q)) continue;
		const float Go = DistM(Q, Pos()), D = DistM(Q, ManP); if (Go > 60) continue;
		const float Hid = 1.f - Eco.Sight(ManEye, FVector(Q, Eco.Map.HeightAt(Q) + P->Height * 55.0));
		float S = 1.8f * Hid - 0.012f * Go - C / 16.f * 0.05f + R(0, 0.3f); S -= 0.05f * FMath::Max(0.f, MinR - D) + 0.03f * FMath::Max(0.f, D - MaxR);
		if (bBehind) S -= 0.7f * float(FVector2D::DotProduct(Lk, (Q - ManP).GetSafeNormal()));
		if (!bBehind && D < Dm - 4) S -= 0.8f;
		for (int32 I : G().Members) if (I != Index && Eco.Minds[I]->bAlive && Eco.Minds[I]->bSpot && DistM(Eco.Minds[I]->Spot, Q) < 7) S -= 0.5f;
		if (S > Bs) { Bs = S; Best = Q; }
	}
	if (Bs < -1e8f) return false;
	Spot = Best; bSpot = true; CoverSpot = Best; return true;
}

// ================================================================================================ tyrannosaur
void FDinoMind::ThinkHunter()
{
	if (Task == EDinoTask::Rush || Task == EDinoTask::Leave || Task == EDinoTask::Flee || Task == EDinoTask::LookBack) return;
	const float Awake = 1.f - DinoAI::HourWindow(Eco.Sky.Hour, P->SleepFrom, P->SleepTo, 1.f); const FDinoBelief* M = Believes(EDinoWhat::Man, 0.3f);
	const float App = Appetite(); const bool bAtMeat = Task == EDinoTask::EatCarcass;
	const float Agg = 0.34f * Who.Boldness + 0.34f * App + 0.12f * Awake + 0.5f * Rage + (bAtMeat ? 0.25f : 0.f) - 0.14f * Who.Caution;
	if (bWounded && Body->WantsToLie() > 0.5f && (!M || !M->Visible(Now) || DistM(Pos(), M->Where) > 45)) { SetTask(EDinoTask::Down, TEXT("too weak to go on")); return; }
	if (Body->Playing() == EDinoAct::Sleep && Alarm < EDinoAlarm::Attentive && !(M && M->Visible(Now))) { if (App < 0.45f) return; }
	if (bWounded && Now - WoundedAt < 3 && !(M && M->Visible(Now)))
	{
		// hurt, and nobody to be seen: goes for the place it came from, or gets out
		const FDinoBelief* H = MainDanger(); if (H && Chance(0.3f + 0.5f * Who.Boldness)) { Interest = H->Where; SetTask(EDinoTask::Track, TEXT("hurt: looks for who did it")); TrailIx = -2; } else StartFlee(H ? H->Where : Pos() - Forward() * 1000.0, 0.8f, TEXT("hurt")); return;
	}
	if (M)
	{
		const float D = DistM(Pos(), M->Where), Reach = P->RushDistance * (0.55f + 0.9f * Agg) * (bAtMeat && !bWounded ? 0.55f : 1.f);     // first the meat, then whoever comes near it
		if (M->Visible(Now))
		{
			if ((D < Reach && Agg > 0.3f && Now > CoolUntil) || (bWounded && D < 30 + 60 * Rage && Rage > 0.25f && Now > CoolUntil - 60)) { Prey = -2; SetTask(EDinoTask::Rush, *FString::Printf(TEXT("man at %.0f m, aggression %.2f"), D, Agg)); return; }
			if (bAtMeat) return;                                                                       // keeps eating with one eye on him, see Hunting
			// meat lies there: a man standing by it is no reason to creep about or to go home
			if (D > 42.f && App > 0.22f && Task != EDinoTask::EatCarcass)
			{
				if (Task == EDinoTask::Track && (TrailIx == -3 || (TrailIx == -2 && D > 65.f))) return;
				int32 W = -1; if (Eco.CarcassSmell(Pos(), W, 1.f) > 1.f && W >= 0 && Eco.Carcasses[W].Kg > 60.f) { Carcass = W; TrailIx = -3; Cast = 0; LastWhiff = BestWhiff = 0; bGrope = false; LastSmellGood = Now; if (Task == EDinoTask::Track) Task = EDinoTask::Idle; SetTask(EDinoTask::Track, TEXT("meat on the wind, a man near it")); return; }
			}
			if (Task == EDinoTask::Stalk && Prey == -2) return;
			// a man far off is a mouthful, a herd is a meal
			if (D > 75.f && !bWounded && App > 0.45f && Beliefs.ContainsByPredicate([this](const FDinoBelief& X) { return X.What == EDinoWhat::Prey && X.Entity >= 0 && Eco.Minds[X.Entity]->bAlive && Now - X.Last < 30.0 && DistM(Pos(), X.Where) < 420.f; })) goto OtherThings;
			if (Agg > 0.36f && Now > CoolUntil) { Prey = -2; Patience = R(50, 160); SetTask(EDinoTask::Stalk, *FString::Printf(TEXT("man at %.0f m, aggression %.2f"), D, Agg)); return; }
			if (Now < CoolUntil && D > 48.f && Task != EDinoTask::Assess) goto OtherThings;                // has looked at him already and made up its mind
			if (Task != EDinoTask::Assess) { Patience = R(6, 18); SetTask(EDinoTask::Assess, *FString::Printf(TEXT("man at %.0f m"), D)); return; }
			if (Now - TaskSince > Patience) { CoolUntil = Now + R(60, 200); FleeFrom = M->Where; SetTask(EDinoTask::Leave, TEXT("does not like it")); }
			return;
		}
		if (bAtMeat || Task == EDinoTask::Track || Task == EDinoTask::Stalk) return;
		if (Now > CoolUntil && Now - M->Last < 12)
		{
			// a scent, a noise: worth following?
			if (Agg + 0.22f * Who.Curiosity > R(0.27f, 0.52f)) { TrailIx = -1; Cast = 0; Interest = M->Where; SetTask(EDinoTask::Track, *FString::Printf(TEXT("man by %s, aggression %.2f"), M->Sense == EDinoSense::Smell ? TEXT("smell") : TEXT("ear"), Agg)); return; }
			CoolUntil = Now + R(40, 120); if (Chance(0.4f)) { FleeFrom = M->Where; SetTask(EDinoTask::Leave, TEXT("smells man, goes round him")); return; }
		}
	}
OtherThings:
	if (Task == EDinoTask::Stalk || Task == EDinoTask::EatCarcass || (Task == EDinoTask::Track && TrailIx == -3)) return;
	if (App > 0.18f)
	{
		int32 W = -1; const float C = Eco.CarcassSmell(Pos(), W, 1.f);
		if (W >= 0 && C > 1.f) { Carcass = W; TrailIx = -3; Cast = 0; LastWhiff = BestWhiff = 0; bGrope = bSpot = false; LastSmellGood = Now; { if (Task == EDinoTask::Track) Task = EDinoTask::Idle; SetTask(EDinoTask::Track, TEXT("meat on the wind")); } return; }
	}
	if (Task == EDinoTask::Track) return;
	if (Now > CoolUntil && App > 0.25f && Chance(0.25f)) { const int32 T = Eco.TrailAt(Pos(), 4.f, DinoAI::Common().TrailMinutes * 60.f * (1.f - 0.6f * Eco.Sky.Rain)); if (T >= 0 && Agg + 0.2f * Who.Curiosity > 0.34f) { TrailIx = T; SetTask(EDinoTask::Track, TEXT("a fresh trail of man")); return; } }
	if (App > 0.5f && Now > CoolUntil)
	{
		const FDinoBelief* B = nullptr; float Bs = 0;
		for (const FDinoBelief& X : Beliefs)
		{
			if (X.What != EDinoWhat::Prey || X.Entity < 0 || !Eco.Minds[X.Entity]->bAlive || Now - X.Last > 20 || DistM(Pos(), X.Where) > 480) continue;
			const FDinoMind& O = *Eco.Minds[X.Entity]; if (O.Alarm >= EDinoAlarm::Alarmed && DistM(Pos(), X.Where) > 80) continue; const float Easy = (O.bCalf ? 1.8f : 1.f) * (O.bWounded ? 1.8f : 1.f) * FMath::Clamp(2600.f / O.Who.MassKg, 0.25f, 1.3f) * (O.P->TailGuard > 0.4f ? 0.12f : O.P->Defend > 0.4f ? 0.5f : 1.f);
			const float S = Easy * App / (1.f + DistM(Pos(), X.Where) / 260.f); if (S > Bs) { Bs = S; B = &X; }
		}
		if (B && Bs > (Awake > 0.5f ? 0.15f : 0.26f)) { Prey = B->Entity; Patience = R(70, 170) + 1.1f * DistM(Pos(), B->Where); SetTask(EDinoTask::Stalk, *FString::Printf(TEXT("%s at %.0f m, hunger %.2f"), DinoAI::SpeciesName(Eco.Minds[Prey]->Who.Species), DistM(Pos(), B->Where), Hunger)); return; }
	}
	if (!Interest.IsZero() && TrailIx != -2)
	{
		const float D = DistM(Pos(), Interest); if (App > (Awake > 0.4f ? 0.35f : 0.7f) && D < 900 && D > 25 && Now > CoolUntil && Chance(0.25f + 0.5f * Who.Curiosity)) { TrailIx = -2; SetTask(EDinoTask::Track, TEXT("something happens over there")); return; }
		Interest = FVector2D::ZeroVector;
	}
	if (Alarm >= EDinoAlarm::Attentive && Task != EDinoTask::Assess && CauseAt > Dismissed + 1 && MainDanger()) { Patience = R(4, 12); SetTask(EDinoTask::Assess, TEXT("listens")); return; }
	if (Task == EDinoTask::Assess) { if (Now - TaskSince > Patience && Alarm == EDinoAlarm::Calm) { Dismissed = Now; SetTask(EDinoTask::Idle, TEXT("nothing"), 3); } else if (Now - TaskSince < 30) return; else { Dismissed = Now; Suspicion *= 0.4f; SetTask(EDinoTask::Idle, TEXT("enough of listening"), 3); } }
	// awake and nothing to do: goes round its land
	if ((Task == EDinoTask::Idle || Task == EDinoTask::Watch) && Now >= TaskUntil && Awake > 0.4f && Thirst < 0.6f && Tired < 0.75f && Chance(0.6f)) { Bouts = 0; SetTask(EDinoTask::Patrol, TEXT("goes round its land"), R(180, 480)); }
}

void FDinoMind::Hunting(float Dt)
{
	const EDinoAct A = Body->Playing(); const int32 Sp = int32(Who.Species); if (Rising()) { Halt(); return; }
	const FDinoBelief* M = Believes(EDinoWhat::Man, 0.2f); const FVector2D Up = -Eco.WindMean.GetSafeNormal();
	const float App = Appetite();
	auto Sniff = [&](bool bAir) { Halt(); Do(bAir ? EDinoAct::SniffAir : EDinoAct::SniffGround, R(2.5f, 5)); if (bAir) NoseUntil = Now + 5; };
	switch (Task)
	{
	case EDinoTask::Patrol:
	{
		if (Phase == 1) { Halt(); if (Now >= PhaseUntil) Phase = 0; break; }
		if (!bSpot)
		{
			float Bs = -1e9f; for (int32 k = 0; k < 18; ++k)
			{
				const bool bSeeks = Hunger > 0.42f; FVector2D Q = G().Home + FVector2D(R(-1, 1), R(-1, 1)) * G().HomeR * (bSeeks ? 150.0 : 100.0);   // hungry: farther, along the water and the open ground where herds use to be
 if (!Eco.Nav.Snap(Sp, Q, 10, Eco.Nav.Region(Sp, Pos()))) continue; const float D = DistM(Q, Pos()); const FDinoAIMap::FPlace& Pl = Eco.Map.Places[FDinoAIMap::PlaceAt(Q)];
				const float S = -FMath::Abs(D - 220) / 200.f + 0.8f * FMath::Min(1.f, Pl.Trees * 1.5f) + (Pl.ShoreM < 80 ? (bSeeks ? 1.1f : 0.35f) : 0.f) + (bSeeks ? 0.7f * Pl.Zone[int32(EDinoZone::Meadow)] : 0.f) + 0.5f * float(FVector2D::DotProduct((Q - Pos()).GetSafeNormal(), Forward())) - 0.5f * G().Fear(Q, Now) + R(0, 0.8f); if (S > Bs) { Bs = S; Spot = Q; bSpot = true; }
			}
			CastDir = Pos(); if (!bSpot) { TaskUntil = Now; break; }
		}
		if (GoTo(Spot, P->Walk * 1.15f, 5.f)) { bSpot = false; Sniff(Chance(0.6f)); NextPhase(1, R(4, 12)); if (Chance(0.25f)) Speak(EDinoAct::None, TEXT("rumble"), 88, false, 60); }
		else if (DistM(CastDir, Pos()) > R(35, 90)) { CastDir = Pos(); Sniff(Chance(0.5f)); NextPhase(1, R(3, 8)); }
		if (Now >= TaskUntil) SetTask(EDinoTask::Idle, TEXT("enough"), R(5, 30));
		break;
	}
	case EDinoTask::Track:
	{
		if (Phase == 1) { Halt(); if (Now >= PhaseUntil) Phase = 0; break; }
		if (TrailIx == -2)
		{
			// goes to look where it was
			const float D = DistM(Pos(), Interest); if (GoTo(Interest, D > 90 ? P->Travel * (0.95f + 0.35f * App) : P->Walk * 1.2f, 14.f)) { CastDir = Interest; Interest = FVector2D::ZeroVector; CoolUntil = FMath::Max(CoolUntil, Now + 90); TrailIx = -4; Bouts = 0; bSpot = false; SpotYaw = R(0, 360); Sniff(true); NextPhase(1, 5); Cast = 0; LastSmellGood = Now - 10; Eco.Log(*this, TEXT("track"), TEXT("is there, smells around")); }
			else if (D > 40 && Chance(Dt * 0.03f)) { Sniff(true); NextPhase(1, 4); }
			if (Now - TaskSince > 1100) { CoolUntil = Now + 300; Interest = FVector2D::ZeroVector; SetTask(EDinoTask::Idle, TEXT("forgets it"), 5); } break;
		}
		if (TrailIx == -4)
		{
			// goes round the place in a wide ring, the nose decides
			FVector U; if (Eco.Stim && Eco.Stim->SmellAt(Body->Eye(), TEXT("Hunter"), &U) > P->SmellThreshold) { TrailIx = -1; bSpot = false; LastSmellGood = Now; Eco.Log(*this, TEXT("track"), TEXT("has the scent of the man")); break; }
			if (!bSpot) { for (int32 k = 0; k < 6 && !bSpot; ++k) { Spot = CastDir + FVector2D(1, 0).GetRotated(SpotYaw + k * 11) * R(40, 105) * 100.0; bSpot = Eco.Nav.Reachable(Sp, Pos(), Spot); } SpotYaw += Side * R(48, 85); ++Bouts; }
			if (!bSpot || Bouts > 7) { CoolUntil = Now + R(120, 400); SetTask(EDinoTask::Idle, TEXT("found nothing"), R(4, 12)); break; }
			if (GoTo(Spot, P->Walk * 1.1f, 4.f)) { bSpot = false; Sniff(Chance(0.6f)); NextPhase(1, R(3, 7)); }
			break;
		}
		if (TrailIx >= 0)
		{
			// step by step on the trail: nose down, some metres, nose down
			const TArray<FDinoFootScent>& Tr = Eco.ManTrail; int32 I = Eco.TrailAt(Pos(), 5.f, DinoAI::Common().TrailMinutes * 60.f); if (I < TrailIx) I = TrailIx; TrailIx = I;
			if (!Tr.IsValidIndex(I) || I >= Tr.Num() - 2) { TrailIx = -1; LastSmellGood = Now; break; }
			const int32 T = FMath::Min(I + 4, Tr.Num() - 1); FVector2D Q = Tr[T].P; if (DistM(Q, Pos()) > 30 || !Eco.Nav.Snap(Sp, Q, 4)) { TrailIx = -1; break; }
			if (GoTo(Q, P->Walk * 1.2f, 1.8f)) TrailIx = T; if (Chance(Dt * 0.09f)) { Sniff(false); NextPhase(1, R(2, 5)); if (Chance(0.06f + 0.3f * Eco.Sky.Rain)) { Eco.Log(*this, TEXT("track"), TEXT("loses the trail")); TrailIx = -1; LastSmellGood = Now - 20; } }
			if (Now - TaskSince > 600) SetTask(EDinoTask::Idle, TEXT("tired of following"), 5); break;
		}
		// on the wind: against it while the smell is there, across it when it is gone
		bool bGood; const bool bMeat = TrailIx == -3; float Whiff = 0.f;
		if (bMeat) { int32 W = Carcass; if (!Eco.Carcasses.IsValidIndex(Carcass) || Eco.Carcasses[Carcass].Kg < 5) { SetTask(EDinoTask::Idle, TEXT("nothing left"), 5); break; } Whiff = Eco.CarcassSmell(Pos(), W, 1.f); bGood = Whiff > 0.6f && W == Carcass; const float D = DistM(Pos(), Eco.Carcasses[Carcass].P); if (D < 50.f || (D < 100.f && Eco.Sight(Body->Eye(), FVector(Eco.Carcasses[Carcass].P, Eco.Map.HeightAt(Eco.Carcasses[Carcass].P) + 110.0)) > 0.12f)) { SetTask(EDinoTask::EatCarcass, D < 50.f ? TEXT("finds the carcass") : TEXT("sees the carcass")); break; } }
		else { FVector U; bGood = Eco.Stim && Eco.Stim->SmellAt(Body->Eye(), TEXT("Hunter"), &U) > P->SmellThreshold * 0.7f; }
		if (bGood) LastSmellGood = Now;
		if (!bSpot || Now >= PhaseUntil)
		{
			FVector2D Dir; float L;
			if (bMeat && (bGood || BestWhiff > 0.f))
			{
				// against the wind as long as it does not get weaker; then back to where it was best, and by trying: stronger = straight on, weaker = turn
				if (Whiff > BestWhiff * 1.25f) bGrope = false;
				if (Whiff >= BestWhiff) { BestWhiff = Whiff; GoodAt = Pos(); } else BestWhiff *= 0.97f;
				if (!bGood) { ++Cast; Dir = (GoodAt - Pos()).GetSafeNormal().GetRotated(R(-35, 35)); if (DistM(GoodAt, Pos()) < 12) Dir = Up.GetRotated(R(-150, 150)); bGrope = true; }
				else if (!bGrope && Whiff > BestWhiff * 0.72f) { Cast = 0; Dir = Up.GetRotated(R(-18, 18)); }
				else if (!bGrope) { bGrope = true; Dir = (GoodAt - Pos()).GetSafeNormal().GetRotated(R(-50, 50)); }
				else if (Whiff > LastWhiff * 1.01f) { Cast = FMath::Max(0.f, Cast - 1); Dir = CastDir.GetRotated(R(-20, 20)); }
				else { Cast += 0.34f; if (Chance(0.5f)) Side = -Side; Dir = CastDir.GetRotated(Side * R(80, 145)); }
				LastWhiff = Whiff; CastDir = Dir; L = Whiff > 2.5f ? R(12, 20) : R(20, 38);
			}
			else if (bGood) { Cast = 0; Dir = Up.GetRotated(R(-16, 16)); L = R(22, 42); } else { Cast += 1; Side = -Side; Dir = (FVector2D(-Up.Y, Up.X) * Side + Up * 0.25).GetSafeNormal(); L = 14 + 13 * Cast; }
			if (Cast > (bMeat ? 9 : 6) || Now - TaskSince > (bMeat ? 1500 : 900)) { CoolUntil = Now + R(120, 400); SetTask(EDinoTask::Idle, TEXT("lost the scent"), R(4, 12)); break; }
			for (float O : { 0.f, 30.f, -30.f, 60.f, -60.f, 95.f, -95.f }) { FVector2D Q = Pos() + Dir.GetRotated(O * Side) * L * 100.0; if (Eco.Nav.Reachable(Sp, Pos(), Q)) { Spot = Q; bSpot = true; break; } }
			if (!bSpot) { SetTask(EDinoTask::Idle, TEXT("no way on"), 4); break; } PhaseUntil = Now + L / P->Walk * 1.6f + 6;
		}
		if (GoTo(Spot, bMeat && bGood && Cast < 1 && DistM(Pos(), Eco.Carcasses[Carcass].P) > 90 ? P->Travel * (0.95f + 0.35f * App) : P->Walk * (bGood ? 1.25f : 1.f), 2.5f)) { bSpot = false; if (Chance(bGood ? 0.3f : 0.6f)) { Sniff(true); Eco.Log(*this, TEXT("track"), bGood ? TEXT("tests the wind, goes on") : TEXT("searches for the scent")); const float Pu = R(3, 7); Phase = 1; PhaseUntil = Now + Pu; } }
		break;
	}
	case EDinoTask::Stalk:
	{
		const bool bMan = Prey == -2; const FDinoBelief* B = bMan ? M : Beliefs.FindByPredicate([&](const FDinoBelief& X) { return X.Entity == Prey; });
		const float Since = B ? float(Now - B->Last) : 1e9f; const bool bCold = B && (Since > 420 || (Since > 25 && DistM(Pos(), B->Where) < 45) || (bMan && Since > 45));
		if (!B || (B->Sure < 0.1f && bMan) || bCold || (!bMan && !Eco.Minds[Prey]->bAlive)) { const FVector2D Last_ = B ? B->Where : Pos() + Forward() * 4000.0; CoolUntil = Now + R(150, 420); SetTask(EDinoTask::Track, TEXT("lost it, looks where it was")); Interest = Last_; TrailIx = -2; break; }
		const float D = DistM(Pos(), B->Where); Look(B->Where, bMan ? 1.2f : 2.f);
		const bool bAware = bMan ? bManLooks : Eco.Minds[Prey]->Alarm >= EDinoAlarm::Attentive; const float Reach = P->RushDistance * (bMan ? 0.6f + 0.6f * Who.Boldness : 1.15f + 0.4f * Hunger);
		if (D < (bMan || bAware ? Reach : Reach * 0.58f) && B->Visible(Now))
		{
			// the easiest of those in reach: a young one, a hurt one, the nearest
			if (!bMan)
			{
				float Bs = -1; int32 Bi = Prey; for (int32 I : Eco.Groups[Eco.Minds[Prey]->Group].Members) { const FDinoMind& O = *Eco.Minds[I]; const float Do_ = DistM(O.Pos(), Pos()); if (!O.bAlive || Do_ > D + 14 || Eco.Sight(Body->Eye(), O.Body->Pos + FVector(0, 0, O.P->Height * 65.0)) < 0.15f) continue; const float S = (O.bCalf ? 1.7f : 1.f) * (O.bWounded ? 1.8f : 1.f) * (O.Alarm < EDinoAlarm::Alarmed ? 1.3f : 1.f) / (12 + Do_); if (S > Bs) { Bs = S; Bi = I; } }
				if (Bi != Prey) for (FDinoBelief& X : Beliefs) if (X.Entity == Prey) { X.Entity = Bi; X.Where = Eco.Minds[Bi]->Pos(); X.Last = X.Seen = Now; }
				Prey = Bi;
			}
			SetTask(EDinoTask::Rush, *FString::Printf(TEXT("near enough, %.0f m"), D)); break;
		}
		if (!bMan && Eco.Minds[Prey]->Alarm == EDinoAlarm::Alarmed && D < Reach * 1.35f && B->Visible(Now)) { SetTask(EDinoTask::Rush, *FString::Printf(TEXT("noticed, now or never, %.0f m"), D)); break; }
		if (!bMan && Eco.Minds[Prey]->Alarm >= EDinoAlarm::Flight) { if (D < Reach * 1.5f || (D < 95.f + 95.f * Who.Boldness && Breath > 0.7f && App > 0.45f)) SetTask(EDinoTask::Rush, D < Reach * 1.5f ? TEXT("they run") : TEXT("goes after the herd, one may be slower")); else { CoolUntil = Now + R(300, 800); FleeFrom = B->Where; SetTask(EDinoTask::Idle, TEXT("seen too early"), R(8, 25)); } break; }
		if (Phase == 1) { Halt(); if (Now >= PhaseUntil && !(bAware && Chance(0.7f))) NextPhase(0, R(5, 14)); else if (Now >= PhaseUntil) PhaseUntil = Now + R(2, 5); }
		else
		{
			if ((bAware && D < 90 && Chance(Dt * 1.2f)) || (Now >= PhaseUntil && (D < 120 || Now - PhaseUntil > 40))) { if (PhaseUntil > TaskSince) { NextPhase(1, R(2.5f, 8)); break; } PhaseUntil = Now + R(6, 16); }
			// from down-wind if it is not already
			const FVector2D Dw = Eco.WindMean.GetSafeNormal(); FVector2D Q = B->Where + Dw * FMath::Min(D * 0.45f, 45.f) * 100.0; if (D < 55 || !Eco.Nav.Passable(Sp, Q)) Q = B->Where; Wish.Crouch = D > 170 ? 0.f : 0.6f; GoTo(Q, D > 170 ? P->Travel * 1.15f : D > 130 ? P->Walk * 1.25f : P->Walk * (D > 80 ? 1.1f : 0.75f), 3.f);
		}
		if (Now - TaskSince > Patience) { CoolUntil = Now + (bMan ? R(60, 200) : R(300, 800)); FleeFrom = B->Where; if (bMan && Chance(0.35f + 0.4f * Who.Boldness) && D < 60) SetTask(EDinoTask::Rush, TEXT("has waited long enough")); else SetTask(EDinoTask::Leave, TEXT("loses patience")); }
		break;
	}
	case EDinoTask::Rush:
	{
		const bool bMan = Prey == -2; const FDinoBelief* B = bMan ? M : Beliefs.FindByPredicate([&](const FDinoBelief& X) { return X.Entity == Prey; });
		if (Phase == 0) { Phase = 1; RushBest = 1e9f; RushBestAt = Now; bHitDone = false; G().Trouble = Now; Eco.Log(*this, TEXT("rush"), bMan ? TEXT("at the man") : *FString::Printf(TEXT("at %s %d"), DinoAI::SpeciesName(Eco.Minds[Prey]->Who.Species), Eco.Minds[Prey]->Who.Id)); }
		auto End = [&](const TCHAR* W, float Cool) { Eco.Log(*this, TEXT("outcome"), W); CoolUntil = Now + Cool * (bMan ? 1.f : 9.f) * R(0.7f, 1.5f); if (B) FleeFrom = B->Where; Patience = R(10, 30); SetTask(EDinoTask::Leave, W); Phase = 0; };
		if (!B || Now - B->Last > 6) { End(TEXT("lost it in the run"), 60); break; }
		if (!bMan && !Eco.Minds[Prey]->bAlive) { SetTask(EDinoTask::Track, TEXT("a kill")); TrailIx = -3; LastWhiff = BestWhiff = 0; bGrope = false; Cast = 0; Carcass = Eco.Carcasses.IndexOfByPredicate([&](const FDinoCarcassInfo& C) { return C.Mind == Prey; }); LastSmellGood = Now; break; }
		const float D = DistM(Pos(), B->Where), T = FMath::Clamp(D / 9.f, 0.f, 1.6f); if (D < RushBest - 0.5f) { RushBest = D; RushBestAt = Now; }
		// behind a herd that is still far: a long heavy trot, eyes on whoever falls behind; the real run comes when one is near
		const bool bCourse = !bMan && D > P->RushDistance * 1.25f;
		if (bCourse && Now >= PhaseUntil)
		{
			PhaseUntil = Now + 1.5; float Bs = 1.f / (10.f + D); int32 Bi = -1;
			for (int32 I : Eco.Groups[Eco.Minds[Prey]->Group].Members) { const FDinoMind& O = *Eco.Minds[I]; if (!O.bAlive || I == Prey) continue; const float Do_ = DistM(O.Pos(), Pos()), S = (O.bCalf ? 1.4f : 1.f) * (O.bWounded ? 1.6f : 1.f) / (18.f + Do_); if (S > Bs && Eco.Sight(Body->Eye(), O.Body->Pos + FVector(0, 0, O.P->Height * 65.0)) > 0.15f) { Bs = S; Bi = I; } }
			if (Bi >= 0) { for (FDinoBelief& X : Beliefs) if (X.Entity == Prey) { X.Entity = Bi; X.Where = Eco.Minds[Bi]->Pos(); X.Vel = Eco.Minds[Bi]->Body->Vel; X.Last = X.Seen = Now; } Prey = Bi; break; }
		}
		Look(B->Where, 1.f); Head(B->Where + B->Vel * T * 100.0 - Pos(), bCourse ? P->Trot * 1.3f : P->Run * (Breath < 0.1f ? 0.5f : 1.f));
		if (bHitDone) { End(TEXT("has struck"), 90); break; }
		// Lower and open the jaws while closing the last strides. The sweep
		// of the actual animated mouth decides contact, including misses.
		if ((P->Hunts > 0 || P->Sneak > 0) && Body->Playing() != EDinoAct::Bite && Now - B->Last < 1.7)
		{
			const FVector2D ToMeal = (B->Where - Pos()).GetSafeNormal();
			const float Closing = FMath::Clamp(float(FVector2D::DotProduct(Body->Vel - B->Vel, ToMeal)), 0.f, P->Run);
			const float Mouth = P->Length * 0.417f * Who.Size;
			const float Lead = P->Sneak > 0 ? 0.317f : 0.83f;
			if (D < Mouth + Lead * Closing + 0.5f && FVector2D::DotProduct(Forward(), ToMeal) > 0.68)
			{
				Do(EDinoAct::Bite, P->Sneak > 0 ? 1.04f : 1.92f);
				Eco.Log(*this, TEXT("bite"), FString::Printf(TEXT("reaches %.1f m, closing %.1f m/s"), D, Closing));
			}
		}
		if (Now - RushBestAt > (bCourse ? 9.f + 9.f * Who.Stamina : 3.f) && D > 7) { End(TEXT("cannot catch it"), 120); break; }
		if (Now - TaskSince > P->RushSeconds * (0.7f + 0.6f * Who.Stamina) * (bMan ? 1.f : 2.2f) || (!bMan && Breath < 0.05f)) { End(TEXT("out of breath"), 120); break; }
		break;
	}
	case EDinoTask::EatCarcass:
	{
		if (!Eco.Carcasses.IsValidIndex(Carcass)) { SetTask(EDinoTask::Idle, TEXT("nothing left"), 5); break; } FDinoCarcassInfo& C = Eco.Carcasses[Carcass]; const float D = DistM(Pos(), C.P);
		const bool bSees = M && M->Visible(Now); const float Dm = M ? DistM(Pos(), M->Where) : 1e9f;
		if (Phase == 0) { if (GoTo(C.P, D < 25 ? P->Walk * 0.8f : P->Walk * 1.2f, P->Length * 0.42f)) { NextPhase(1, R(3, 8)); Do(EDinoAct::SniffGround, 3); Eco.Log(*this, TEXT("eat"), FString::Printf(TEXT("at the carcass of %s%s"), DinoAI::SpeciesName(C.Species), C.bByMan ? TEXT(", the hunter's kill") : TEXT(""))); } else if (D > 25 && Chance(Dt * 0.04f)) { Sniff(true); } if (A == EDinoAct::SniffAir) Halt(); break; }
		Halt();
		if (bSees && Dm < 55)
		{
			// mine
			Face(M->Where); Look(M->Where, 1.2f); G().Trouble = Now; if (Phase != 5) { NextPhase(5, R(5, 12)); Eco.Log(*this, TEXT("guard"), FString::Printf(TEXT("stands over the meat, man at %.0f m"), Dm)); Speak(EDinoAct::Rumble, TEXT("rumble"), 96, true, 2); DistAtWarn = Dm; }
			else if (Now >= PhaseUntil) { if (Dm < DistAtWarn - 3 && Now > CoolUntil && Chance(0.4f + 0.5f * Who.Boldness)) { Prey = -2; SetTask(EDinoTask::Rush, TEXT("defends its meat")); break; } NextPhase(5, R(4, 9)); DistAtWarn = Dm; if (Chance(0.5f)) Speak(EDinoAct::Rumble, TEXT("rumble"), 94, true, 4); }
			break;
		}
		Face(C.P); if (Now < PhaseUntil) { if (Phase == 2) { const float Kg = 9.f * Dt; if (ADinosaur* Dead_ = C.Mind >= 0 ? Eco.Minds[C.Mind]->Body->Actor() : nullptr) Eco.EatFrom(Dead_, Kg); C.Kg = FMath::Max(0.f, C.Kg - Kg); Hunger = FMath::Max(0.f, Hunger - Dt * 0.0013f); } break; }
		if (Hunger < 0.05f || C.Kg <= 1) { CoolUntil = Now + R(200, 500); FleeFrom = C.P; SetTask(EDinoTask::Leave, TEXT("full")); break; }
		if (Phase == 2) { NextPhase(3, R(2, 7)); Do(EDinoAct::None); Look(Pos() + Forward().GetRotated(R(-120, 120)) * 5000.0, 1.5f); if (Chance(0.3f)) { Do(EDinoAct::SniffAir, 3); NoseUntil = Now + 4; } }
		else { NextPhase(2, R(9, 26)); Wish.bGaze = false; const FVector T(C.P, Eco.Map.HeightAt(C.P) + 60); Do(EDinoAct::Eat, float(PhaseUntil - Now), &T); }
		break;
	}
	case EDinoTask::Leave:
	{
		if (Phase == 0) { Halt(); if (PhaseUntil <= TaskSince) { PhaseUntil = Now + (Body->SpeedMs() > 3 || Breath < 0.6f ? R(6, 18) : R(1, 4)); Look(FleeFrom, 1.2f); } if (Now >= PhaseUntil) { bool bWay = false; for (int32 k = 0; k < 8 && !bWay; ++k) { FVector2D Q = Pos() + PickFlight(FleeFrom, 170).GetRotated(R(-9, 9) * k) * R(110, 230) * (100.0 - 9.0 * k); if (Eco.Nav.Snap(Sp, Q, 16, Eco.Nav.Region(Sp, Pos()))) { Spot = Q; bWay = true; } } if (!bWay) { SetTask(EDinoTask::Idle, TEXT("stays"), 5); break; } bSpot = true; Phase = 1; Wish.bGaze = false; } break; }
		if (GoTo(Spot, bWounded ? P->Trot : P->Walk * 1.3f, 6.f) || Now - TaskSince > 240) { G().Anchor = Pos(); SetTask(EDinoTask::Idle, TEXT("far enough"), R(5, 25)); }
		else if (Chance(Dt * 0.04f)) Look(FleeFrom, 1.2f);
		break;
	}
	default: SetTask(EDinoTask::Idle, TEXT("nothing"), 3);
	}
}

// ================================================================================================ deinonychus
void FDinoMind::ThinkSneak()
{
	if (Task == EDinoTask::Flee || Task == EDinoTask::LookBack || Task == EDinoTask::Down || Task == EDinoTask::Rush || Task == EDinoTask::Leave) { return; }
	const FDinoBelief* M = Believes(EDinoWhat::Man, 0.3f); const FDinoBelief* D = MainDanger();
	if (bWounded && Body->WantsToLie() > 0.5f && (!M || !M->Visible(Now))) { SetTask(EDinoTask::Down, TEXT("too weak to go on")); return; }
	if (bWounded && Now - WoundedAt < 2) { StartFlee(D ? D->Where : Pos() - Forward() * 500.0, 1.f, TEXT("hurt")); return; }
	if (D && D->What == EDinoWhat::Predator && D->Visible(Now) && DistM(Pos(), D->Where) < 60) { StartFlee(D->Where, 0.8f, TEXT("the big one")); return; }
	if (Task >= EDinoTask::Freeze && Task <= EDinoTask::Shadow) return;
	if (Suspicion > 0.93f && D && !(M && M->Visible(Now))) { StartFlee(D->Where, 0.7f, TEXT("startled")); return; }
	if ((M || D) && Alarm >= EDinoAlarm::Attentive && Now > CoolUntil - 30)
	{
		const FDinoBelief* B = M ? M : D; Patience = R(2.5f, 9.f); SetTask(EDinoTask::Freeze, *FString::Printf(TEXT("%s at %.0f m"), WhatName(B->What), DistM(Pos(), B->Where))); return;
	}
	if (Now > CoolUntil && Task < EDinoTask::Assess && Chance(0.2f))
	{
		const int32 T = Eco.TrailAt(Pos(), 3.f, DinoAI::Common().TrailMinutes * 60.f * (1.f - 0.6f * Eco.Sky.Rain)); int32 Pack = 0; for (int32 I : G().Members) Pack += Eco.Minds[I]->bAlive;
		if (T >= 0 && 0.4f * Who.Curiosity + 0.35f * Hunger + 0.1f * Pack > 0.36f) { TrailIx = T; Patience = R(120, 420); SetTask(EDinoTask::Shadow, TEXT("a fresh trail of man")); }
	}
	if (Task == EDinoTask::Assess) SetTask(EDinoTask::Idle, TEXT("nothing"), 3);
}

void FDinoMind::Sneaking(float Dt)
{
	const FDinoBelief* M = Believes(EDinoWhat::Man, 0.15f); const FDinoBelief* B = M ? M : MainDanger(); const float D = B ? DistM(Pos(), B->Where) : 1e9f; const EDinoAct A = Body->Playing(); if (Rising()) { Halt(); return; }
	int32 Pack = 0; for (int32 I : G().Members) Pack += Eco.Minds[I]->bAlive && !Eco.Minds[I]->bCalf;
	const float Night = 1.f - Eco.Sky.Light, Nerve = 0.34f * Who.Boldness + 0.26f * Who.Curiosity + 0.30f * Hunger + 0.09f * (Pack - 1) + 0.08f * Night - 0.22f * Who.Caution;
	Wish.Crouch = 0.6f; G().Trouble = Now;
	auto GiveUp = [&](const TCHAR* W, float Cool) { Eco.Log(*this, TEXT("outcome"), W); CoolUntil = Now + Cool * R(0.7f, 1.6f); TrailIx = -1; FleeFrom = B ? B->Where : Pos() - Forward() * 3000.0; SetTask(EDinoTask::Leave, W); };
	switch (Task)
	{
	case EDinoTask::Freeze:
		Halt(); if (!B) { SetTask(EDinoTask::Idle, TEXT("nothing there"), 4); break; }
		Look(B->Where, 1.2f);
		if (Lying()) { StandUp(); break; }
		if (A != EDinoAct::Listen && A != EDinoAct::GetUp && Body->Vel.SizeSquared() < 0.36)
			Do(EDinoAct::Listen, Patience);
		if (Now - TaskSince > Patience || (D < 14 + 20 * Who.Caution && B->Visible(Now) && Now - TaskSince > 0.8) || (Stared > 1.5f && D < 55))
		{
			if (!M && Alarm == EDinoAlarm::Calm) { SetTask(EDinoTask::Idle, TEXT("nothing there"), 4); break; }
			if (D < 9 + 10 * Who.Caution && B->Visible(Now)) { StartFlee(B->Where, 0.9f, TEXT("far too near")); break; }
			if (M && Stared < 1.f && Nerve > R(0.16f, 0.46f)) { Patience = R(90, 380) * (0.6f + Nerve); TrailIx = -1; Eco.Log(*this, TEXT("shadow"), FString::Printf(TEXT("starts to follow, nerve %.2f, %.0f m"), Nerve, D)); SetTask(EDinoTask::Shadow, TEXT("curious and hungry")); }
			else SetTask(EDinoTask::Slip, Stared > 1.f ? TEXT("he looks") : TEXT("better not to be seen"));
		}
		break;
	case EDinoTask::Slip:
		if (!B) { SetTask(EDinoTask::Idle, TEXT("away"), 5); break; }
		if (Phase == 0) { if (!FindCover(B->Where, 30, 85, false)) { StartFlee(B->Where, 0.6f, TEXT("no cover")); break; } Phase = 1; ++Bouts; Eco.Log(*this, TEXT("slip"), FString::Printf(TEXT("behind cover %.0f m away, man at %.0f m"), DistM(Pos(), Spot), D)); }
		if (Phase == 1) { Wish.Crouch = 0.8f; if (GoTo(Spot, bManLooks || D < 25 ? P->Trot : P->Walk * 1.7f, 1.6f) || Now - PhaseUntil > 30) { NextPhase(2, R(3, 12)); } }
		else { Halt(); Look(B->Where, 1.2f); if (Now >= PhaseUntil) { if (D < 45 && Bouts < 3) Phase = 0; else if (M && Nerve > R(0.2f, 0.52f) && Stared < 0.5f) { Patience = R(80, 260); SetTask(EDinoTask::Shadow, TEXT("he has not followed")); }
			else if (D > 30 && Chance(0.4f + 0.5f * Who.Curiosity)) { CoolUntil = Now + R(8, 30); Eco.Log(*this, TEXT("outcome"), TEXT("lies low until he has passed")); SetTask(EDinoTask::Idle, TEXT("lets him go on"), R(8, 25)); }
			else GiveUp(TEXT("slipped away"), 90); } }
		break;
	case EDinoTask::Shadow:
	{
		if (Now - TaskSince > Patience) { GiveUp(TEXT("loses interest"), 200); break; }
		if (M && M->Visible(Now) && D < 90)
		{
			TrailIx = -1; Look(M->Where, 1.2f);
			if (Stared > (1.6f + 3.2f * FMath::Clamp(Nerve, 0.f, 1.f))) { Eco.Log(*this, TEXT("stared"), FString::Printf(TEXT("%.1f s, %.0f m"), Stared, D)); if (Eco.Man.Vel.SizeSquared() < 0.4 && Chance(0.65f)) GiveUp(TEXT("stared down"), 240); else SetTask(EDinoTask::Slip, TEXT("he looks at it")); break; }
			if (bManLooks && D < P->ShadowNear && FVector2D::DotProduct(M->Vel, (Pos() - M->Where).GetSafeNormal()) > 0.6 && Phase != 4) { SetTask(EDinoTask::Slip, TEXT("lets him pass")); break; }
			if (D < 8 + 8 * Who.Caution && Nerve < 0.75f) { SetTask(EDinoTask::Slip, TEXT("too near")); break; }
			if (Pack >= 2 && Nerve > 0.56f && !bManLooks && D < 17 && Now > CoolUntil && Chance(Dt * 0.10f)) { Prey = -2; Eco.Log(*this, TEXT("rush"), TEXT("dares a dash at his back")); SetTask(EDinoTask::Rush, TEXT("his back is turned")); break; }
		}
		else if (Phase != 2 && (!M || Now - M->Last > 8))
		{
			// out of sight: along his own trail, nose to the ground
			if (TrailIx < 0) TrailIx = Eco.TrailAt(Pos(), 12.f, DinoAI::Common().TrailMinutes * 60.f);
			if (TrailIx >= 0 && Eco.ManTrail.IsValidIndex(TrailIx + 5))
			{
				const int32 I = FMath::Max(TrailIx, Eco.TrailAt(Pos(), 3.f, 3000.f)); const int32 T = FMath::Min(I + 3, Eco.ManTrail.Num() - 1); if (A == EDinoAct::SniffGround) { Halt(); break; }
				if (GoTo(Eco.ManTrail[T].P, P->Walk * 1.5f, 1.2f)) TrailIx = T; if (Chance(Dt * 0.12f)) { Halt(); Do(EDinoAct::SniffGround, R(1.5f, 3.5f)); } if (DistM(Eco.ManTrail[T].P, Pos()) > 40) TrailIx = -1; break;
			}
			if (M && Now - M->Last < 60) { if (GoTo(M->Where, P->Walk * 1.4f, 12.f)) M = nullptr; if (M) break; }
			if (Now - (B ? B->Last : TaskSince) > 45) { GiveUp(TEXT("lost him"), 100); break; }
			Halt(); Glance(2.f); break;
		}
		if (!M) { Halt(); break; }
		// from cover to cover, only when he looks elsewhere
		if (Phase == 4)
		{
			// on his own steps: where he went nothing cracks, and the ground tells the nose who he is
			if (bManLooks && D < 75) { Halt(); Wish.Crouch = 1.f; if (Now > PhaseUntil + 12) Phase = 0; break; }
			const float Keep = P->ShadowNear * (1.05f - 0.45f * Nerve); const TArray<FDinoFootScent>& Tr = Eco.ManTrail;
			if (D < Keep) { TrailIx = -1; NextPhase(3, R(2, 8)); Halt(); break; }
			const int32 At = Eco.TrailAt(Pos(), 3.f, DinoAI::Common().TrailMinutes * 60.f); if (At > HeelIx) HeelIx = At;
			int32 To = FMath::Min(HeelIx + 3, Tr.Num() - 1);
			if (HeelIx < 0 || !Tr.IsValidIndex(To) || DistM(Tr[To].P, Pos()) > 45 || Now > PhaseUntil) { HeelIx = -1; Phase = 0; break; }
			if (A == EDinoAct::SniffGround) { Halt(); break; }
			if (GoTo(Tr[To].P, D > P->ShadowFar ? P->Trot * 0.8f : P->Walk * (D > Keep * 1.4f ? 1.7f : 1.1f), 1.f)) HeelIx = To;
			if (D > Keep * 1.3f && Chance(Dt * 0.10f)) { Halt(); Do(EDinoAct::SniffGround, R(1.f, 2.4f)); }
			break;
		}
		if (Phase == 0 && Now >= PhaseUntil && D > P->ShadowNear * 0.95f && Chance(0.35f + 0.45f * Who.Curiosity))
		{
			// the nearest piece of his trail, not the place where he stands
			int32 Bi = -1; float Bd = 32.f; for (int32 i = Eco.ManTrail.Num() - 1; i >= 0 && Now - Eco.ManTrail[i].Time < 400; --i) { const float Dt_ = DistM(Eco.ManTrail[i].P, Pos()); if (Dt_ < Bd && DistM(Eco.ManTrail[i].P, M->Where) > P->ShadowNear * 0.6f) { Bd = Dt_; Bi = i; } }
			if (Bi >= 0) { HeelIx = Bi; NextPhase(4, R(18, 45)); Eco.Log(*this, TEXT("shadow"), FString::Printf(TEXT("on his steps, %.0f m behind him"), D)); break; }
		}
		if (Phase == 0) { if (Now < PhaseUntil) { Halt(); break; } if (Chance(0.25f)) Side = -Side; if (!FindCover(M->Where, P->ShadowNear * (1.2f - 0.5f * Nerve), P->ShadowFar, true)) { NextPhase(0, R(2, 5)); Halt(); break; } NextPhase(1, 25); }
		if (Phase == 1)
		{
			if (bManLooks && D < 75) { Halt(); Wish.Crouch = 1.f; if (Now > PhaseUntil + 20) Phase = 0; break; }             // stands like a root
			const float Go = DistM(Pos(), Spot); if (GoTo(Spot, Go > 25 || D > P->ShadowFar ? P->Trot * 0.8f : P->Walk * 1.4f, 1.6f)) { NextPhase(3, R(3, 13)); Eco.Log(*this, TEXT("shadow"), FString::Printf(TEXT("in cover, %.0f m from him"), D)); } else if (Now >= PhaseUntil) Phase = 0;
		}
		else { Halt(); if (Now >= PhaseUntil) Phase = (D > P->ShadowFar * 0.9f || Chance(0.5f)) ? 0 : 3; if (Phase == 3 && Now >= PhaseUntil) PhaseUntil = Now + R(3, 9); }
		break;
	}
	default: SetTask(EDinoTask::Idle, TEXT("nothing"), 3);
	}
}
