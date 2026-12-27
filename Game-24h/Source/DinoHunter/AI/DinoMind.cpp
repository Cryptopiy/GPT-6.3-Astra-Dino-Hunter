// Frame of the mind, needs, and what an animal decides when nothing worries it.
// Doing it: DinoMindEveryday.cpp. Danger: DinoMindDanger.cpp. Hunters: DinoMindHunt.cpp.
#include "AI/DinoMind.h"
#include "AI/DinoEcosystem.h"
#include "Core/DinoRandom.h"

const TCHAR* FDinoMind::TaskName(EDinoTask T)
{
	static const TCHAR* L[] = { TEXT("idle"), TEXT("feed"), TEXT("drink"), TEXT("rest"), TEXT("sleep"), TEXT("bathe"), TEXT("scratch"), TEXT("play"), TEXT("spar"), TEXT("lead"), TEXT("follow"), TEXT("explore"), TEXT("watch"), TEXT("regroup"),
		TEXT("assess"), TEXT("move off"), TEXT("flee"), TEXT("look back"), TEXT("warn"), TEXT("charge"), TEXT("recover"), TEXT("guard"), TEXT("freeze"), TEXT("slip away"), TEXT("shadow"),
		TEXT("track"), TEXT("stalk"), TEXT("rush"), TEXT("eat carcass"), TEXT("patrol"), TEXT("leave"), TEXT("down"), TEXT("dead") };
	return L[FMath::Clamp(int32(T), 0, int32(EDinoTask::Num) - 1)];
}
const TCHAR* FDinoMind::NeedName(EDinoNeed N) { static const TCHAR* L[] = { TEXT("food"), TEXT("water"), TEXT("rest"), TEXT("sleep"), TEXT("bath"), TEXT("company"), TEXT("safety"), TEXT("habit") }; return L[int32(N)]; }
const TCHAR* FDinoMind::WhatName(EDinoWhat W) { static const TCHAR* L[] = { TEXT("something"), TEXT("man"), TEXT("predator"), TEXT("prey"), TEXT("carcass") }; return L[int32(W)]; }

float FDinoGroup::Fear(const FVector2D& P, double Now) const
{
	float F = 0;
	for (const FDinoDangerSpot& S : Danger) { const float E = 1.f - float(FVector2D::DistSquared(P, S.P)) / FMath::Square(1.6f * S.R); if (E > 0) F = FMath::Max(F, FMath::Min(1.f, S.W * 0.4f) * E); }
	return F;
}

FDinoMind::FDinoMind(UDinoEcosystem& InEco, const FDinoIndividual& InWho, int32 InIndex) : Index(InIndex), Who(InWho), P(&DinoAI::Params(InWho.Species)), Eco(InEco)
{
	Rand = FDinoRandom::Stream(TEXT("mind"), InWho.Id); bCalf = Who.Age < 0.45f;
	Hunger = R(0.15f, 0.6f); Thirst = R(0.1f, 0.6f); Tired = R(0.1f, 0.5f); Itch = R(0.f, 0.7f); Mud = R(0.f, 0.7f);
	if (P->Hunts > 0.f) Hunger = 0.33f + (Hunger - 0.15f) * 1.05f;      // the last kill is some days ago
	Lane = R(-1.f, 1.f); Lag = R(5.f, 16.f); Side = Chance(0.5f) ? 1.f : -1.f; NextIdle = R(2, 20);
}
FDinoGroup& FDinoMind::G() const { return Eco.Groups[Group]; }

void FDinoMind::SetTask(EDinoTask T, const TCHAR* Reason, float Seconds)
{
	if (T == Task && T == EDinoTask::Idle) { TaskUntil = Now + (Seconds > 0 ? Seconds : 5.f); return; }
	if (T != Task || T == EDinoTask::Flee) Eco.Log(*this, TEXT("task"), FString::Printf(TEXT("%s -> %s: %s"), TaskName(Task), TaskName(T), Reason));
	Task = T; TaskSince = Now; TaskUntil = Now + (Seconds > 0 ? Seconds : 1e9); Phase = 0; PhaseUntil = Now; Why = Reason; bSpot = false; Bouts = 0; YawLimit = 0.f;
	Wish.Crouch = 0.f; Wish.EyesClosed = 0.f; Path.Reset(); Job.Reset(); Halt();
	const EDinoAct A = Body->Playing(); const bool bMayLie = T == EDinoTask::Rest || T == EDinoTask::Sleep || T == EDinoTask::Down || T == EDinoTask::Dead;
	if (Lying()) { if (!bMayLie) StandUp(); }
	else if (A != EDinoAct::GetUp && A != EDinoAct::Stumble) Do(EDinoAct::None);
}

void FDinoMind::UpdateNeeds(float Dt)
{
	const float H = Dt * Eco.Sky.TimeScale / 3600.f, Sp = Body->SpeedMs(), Run = Sp > P->Trot ? 1.f : 0.f;
	const bool bEat = Task == EDinoTask::Feed && Phase == 1;
	Hunger = FMath::Clamp(Hunger + H * (P->HungerRate * (Lying() ? 0.45f : 1.f) - (bEat ? P->EatRate : 0.f)), 0.f, 1.f);
	Thirst = FMath::Clamp(Thirst + H * P->ThirstRate * (1.f + 2.f * Run + FMath::Clamp((Eco.Sky.Temp - 18) / 20, 0.f, 1.f)), 0.f, 1.f);
	Tired = FMath::Clamp(Tired + H * ((Task == EDinoTask::Rest || Task == EDinoTask::Sleep) ? -0.55f : P->TireRate * (1.f + 3.f * Run)), 0.f, 1.f);
	Nerves *= FMath::Exp(-Dt / (150.f + 220.f * Who.Caution));
	Itch = FMath::Min(1.f, Itch + H * 0.22f); Mud = FMath::Min(1.f, Mud + H * 0.10f * (Eco.Sky.Temp > 12 ? 1.5f : 0.4f));
	if (Sp > P->Run * 0.55f) Breath = FMath::Max(0.f, Breath - Dt / (P->RunSeconds * (0.7f + 0.6f * Who.Stamina)) * (Sp / P->Run)); else Breath = FMath::Min(1.f, Breath + Dt / 70.f);
	TotalWay += Sp * Dt;
}

void FDinoMind::Settle(float HoursPassed)
{
	Now = Eco.Now;
	const bool bNight = DinoAI::HourWindow(Eco.Sky.Hour, P->SleepFrom, P->SleepTo) > 0.5f;
	if (HoursPassed > 0.5f) { Hunger = FMath::Clamp(R(0.1f, 0.55f) + (bNight ? 0.2f : 0.f), 0.f, 1.f); Thirst = R(0.1f, 0.6f); Tired = bNight ? R(0.3f, 0.7f) : R(0.05f, 0.45f); Breath = 1.f; }
	Suspicion = Nerves = 0; Beliefs.Reset(); Pending.Reset(); SeenMan = 0; SeenOther.Reset(); Alarm = EDinoAlarm::Calm;
	JoinSerial = -1; RefuseSerial = -1; CoolUntil = -1e9; Charges = Warnings = 0;
	SetTask(EDinoTask::Idle, TEXT("settled"), R(0.5f, 9.f));
}

void FDinoMind::Tick(float Dt)
{
	Now = Eco.Now; if (!bAlive) return;
	Wish.bFace = false; Wish.YawRate = 0.f;
	if (Now >= NextSense)
	{
		const float Ds = LastSense > 0 ? float(Now - LastSense) : 0.1f; LastSense = Now;
		NextSense = Now + (Lod == 0 ? 0.14f : Lod == 1 ? 0.4f : 1.f) * R(0.85f, 1.15f); Sense(FMath::Min(Ds, 1.5f));
	}
	UpdateNeeds(Dt); UpdateAlarm(Dt);
	if (Now >= NextThink)
	{
		NextThink = Now + (Lod == 0 ? 0.3f : Lod == 1 ? 0.6f : 1.4f) * R(0.8f, 1.25f);
		if (Task != EDinoTask::Down)
		{
			if (P->Hunts > 0) ThinkHunter(); else if (P->Sneak > 0) ThinkSneak(); else ThinkDanger();
			if (Task < EDinoTask::Assess) { if (bCalf) ThinkCalf(); else ThinkCalm(); }
		}
	}
	if (Task < EDinoTask::Assess) Everyday(Dt);
	else if (Task >= EDinoTask::Track && Task <= EDinoTask::Leave) Hunting(Dt);
	else if (Task >= EDinoTask::Freeze && Task <= EDinoTask::Shadow) Sneaking(Dt);
	else Danger(Dt);
	Wish.Alarm = Alarm;
	static const float Al[5] = { 0.f, 0.6f, 1.f, 0.8f, 1.f };
	Wish.Alert = FMath::FInterpTo(Wish.Alert, Task == EDinoTask::Watch ? 0.5f : Al[int32(Alarm)], Dt, 3.f);
	const float Ur = Task == EDinoTask::Flee ? 0.4f + 0.6f * FleeVigor : (Task == EDinoTask::Charge || Task == EDinoTask::Rush) ? 1.f : Alarm >= EDinoAlarm::Alarmed ? 0.4f : Alarm == EDinoAlarm::Attentive ? 0.15f : 0.f;
	Wish.Urgency = FMath::FInterpTo(Wish.Urgency, Ur, Dt, 6.f);
	Steer(Dt);
}

bool FDinoMind::Speak(EDinoAct Act, FName Name, float Db, bool bAlarm, float MinGap)
{
	if (Now - LastVoice < MinGap) return false;
	LastVoice = Now; if (Act != EDinoAct::None && !Lying()) Do(Act);
	Eco.Voice(*this, Name, Db + R(-3, 3) + (bCalf ? -8.f : 0.f), bAlarm); return true;
}

// ------------------------------------------------------------------------------------------------ the common ways of a group
/** How long the group has been at this place: the grass is greener elsewhere. */
float FDinoMind::Bored() const { return FMath::Clamp((float(Now - G().ArrivedAt) - 260.f - 240.f * Who.Caution) / 700.f, 0.f, 1.f); }

bool FDinoMind::WantPlan(EDinoNeed& Need, float& Strength) const
{
	const FDinoAIMap::FPlace& Pl = Eco.Map.Places[FDinoAIMap::PlaceAt(Pos())]; const float Hour = Eco.Sky.Hour; Strength = 0;
	auto Try = [&](EDinoNeed N, float S) { if (S > Strength) { Strength = S; Need = N; } };
	const float Night = DinoAI::HourWindow(Hour, P->SleepFrom, P->SleepTo, 1.f), Here = Eco.FoodAt(*P, Pos());
	if (P->Food.Num()) Try(EDinoNeed::Food, FMath::Max((Hunger - 0.12f) * 1.15f * FMath::Clamp(1.f - Here / 0.35f, 0.f, 1.f), Bored() * (0.45f + 0.35f * Hunger + 0.2f * Who.Curiosity)) * (1.f - 0.75f * Night));
	if (Pl.ShoreM > 45.f || (Pl.Drink < 0 && Pl.ShoreM > 15.f)) Try(EDinoNeed::Water, (Thirst - 0.28f) * 1.5f);
	const float Shelter = P->CoverLove >= 0 ? FMath::Lerp(0.6f, FMath::Min(1.f, Pl.Trees * 1.6f), P->CoverLove) : FMath::Lerp(0.6f, 1.f - Pl.Trees, -P->CoverLove);
	Try(EDinoNeed::Sleep, Night * (0.45f + 0.5f * Tired) * (1.15f - Shelter)); Try(EDinoNeed::Rest, (Tired - 0.35f) * (1.1f - Shelter) * 1.2f);
	if (Eco.Sky.Temp > 14 && Pl.Mud < 0) Try(EDinoNeed::Bath, (Mud - 0.55f) * P->Bathes * 1.6f);
	Try(EDinoNeed::Habit, Eco.HabitPull(*P, Pos(), Hour + 0.4f) * 0.75f); Try(EDinoNeed::Safety, G().Fear(Pos(), Now));
	return Strength > 0.34f + 0.2f * (1.f - Who.Boldness);
}

void FDinoMind::ThinkCalm()
{
	FDinoGroup& Gr = G(); const float ToCentre = DistM(Pos(), Gr.Centre);
	// somebody sets off: come along? everyone in its own time, some only when the others are far
	if (Gr.Plan.bOn && Gr.Plan.Leader != Index && Task != EDinoTask::Follow)
	{
		const FDinoMind& L = *Eco.Minds[Gr.Plan.Leader]; const float D = DistM(Pos(), L.Pos());
		if (JoinSerial == Gr.Plan.Serial)
		{
			if (Now >= JoinAt) { SetTask(EDinoTask::Follow, NeedName(Gr.Plan.Need)); if (Chance(0.25f)) Speak(EDinoAct::Call, TEXT("contact"), P->ContactCallDb, false, 8.f); return; }
		}
		else if (RefuseSerial != Gr.Plan.Serial || (D > R(28, 60) && Chance(0.3f)))
		{
			if (D > 160.f) RefuseSerial = Gr.Plan.Serial;
			else
			{
				const bool bSafety = Gr.Plan.Need == EDinoNeed::Safety;
				const float Own = Gr.Plan.Need == EDinoNeed::Water ? Thirst : Gr.Plan.Need == EDinoNeed::Food ? Hunger : Gr.Plan.Need == EDinoNeed::Sleep ? Tired : 0.4f;
				if (Chance(0.25f + 0.45f * Who.Sociability + 0.35f * Own + 0.15f * L.Weight() + (bSafety ? 0.5f : 0.f) + FMath::Clamp(D / 80.f, 0.f, 0.5f)))
				{
					JoinSerial = Gr.Plan.Serial;
					JoinAt = Now + DinoAI::Common().JoinDelay * (bSafety ? 0.35f : 1.f) * -FMath::Loge(R(0.05f, 0.95f)) * (Lying() ? 2.5f : 1.f);
				}
				else RefuseSerial = Gr.Plan.Serial;
			}
		}
	}
	if (Task == EDinoTask::Lead || (Task == EDinoTask::Follow && JoinSerial == Gr.Plan.Serial)) return;
	if (Task == EDinoTask::Regroup && Now < TaskUntil) return;
	if (Gr.Alive > 1 && ToCentre > FMath::Max(55.f, Gr.AnchorR + 25.f) && Task != EDinoTask::Follow && !Gr.Plan.bOn) { SetTask(EDinoTask::Regroup, TEXT("too far from the others"), 90); return; }
	if (Now < TaskUntil && Task != EDinoTask::Idle && Task != EDinoTask::Follow) return;
	EDinoNeed Need = EDinoNeed::Food; float Strength = 0;
	if (!Gr.Plan.bOn && Now >= Gr.NextPlan && Now - Gr.Trouble > 25.0 && WantPlan(Need, Strength) && Chance(0.25f + 0.5f * Strength * Weight()))
	{
		FVector2D Goal; float Score;
		if (Eco.FindPlace(*this, Need, Goal, Score, Rand) && DistM(Goal, Pos()) > 22.f)
		{
			const float D = DistM(Goal, Pos());
			SetPlan(Need, Goal, FMath::Lerp(P->Walk, P->Travel, FMath::Clamp((D - 60) / 200.f + (Need == EDinoNeed::Safety ? 0.6f : 0.f), 0.f, 1.f)) * R(0.9f, 1.08f), *FString::Printf(TEXT("%s %.2f, %.0f m"), NeedName(Need), Strength, D));
			if (Chance(0.7f)) Speak(EDinoAct::Call, TEXT("contact"), P->ContactCallDb, false, 5.f);
			return;
		}
		Gr.NextPlan = Now + R(15, 40);
	}
	if (Task == EDinoTask::Idle && Now < TaskUntil) return;

	// what to do here and now
	const FDinoAIMap::FPlace& Pl = Eco.Map.Places[FDinoAIMap::PlaceAt(Pos())];
	const float Night = DinoAI::HourWindow(Eco.Sky.Hour, P->SleepFrom, P->SleepTo, 0.7f), Food = Eco.FoodAt(*P, Pos());
	const bool bPachy = Who.Species == EDinoSpecies::Pachycephalosaurus;
	const bool bRutting = bPachy && Who.bMale && Who.Age >= .80f && FMath::Abs(Eco.Sky.Season - P->SparSeason) < .5f;
	int32 Watchers = 0, Awake = 0; const FDinoMind* Pal = nullptr;
	for (int32 I : Gr.Members)
	{
		if (I == Index) continue;
		const FDinoMind& O = *Eco.Minds[I]; if (!O.bAlive || DistM(O.Pos(), Pos()) > 70) continue;
		if (!O.HeadDown() && !O.Lying() && O.Task != EDinoTask::Play) ++Watchers;
		if (O.Task != EDinoTask::Sleep) ++Awake;
		if (bRutting && (!O.Who.bMale || O.Who.Age < .80f || O.Alarm > EDinoAlarm::Calm || O.Tired > .7f)) continue;
		if ((O.Task == EDinoTask::Idle || O.Task == EDinoTask::Feed) && O.Partner < 0 && DistM(O.Pos(), Pos()) < 30 && (!Pal || Chance(0.4f))) Pal = &O;
	}
	struct FO { EDinoTask T; float U; float Sec; const TCHAR* Why; };
	TArray<FO, TInlineAllocator<12>> Os;
	if (P->Food.Num() && Food > 0.08f) Os.Add({ EDinoTask::Feed, (0.12f + FMath::Pow(Hunger, 0.8f)) * FMath::Min(1.f, 0.4f + Food) * (1.f - 0.7f * Night), R(45, 160) * (bRutting ? 0.45f : 1.f), TEXT("hungry") });
	if (Thirst > 0.38f && Pl.ShoreM < 60) Os.Add({ EDinoTask::Drink, Thirst * 1.35f, 200, TEXT("thirsty") });
	Os.Add({ EDinoTask::Rest, (1.f - 0.8f * Nerves) * (Tired * 0.85f + 0.10f * FMath::Clamp(1.f - FMath::Abs(Eco.Sky.Hour - 13.f) / 2.5f, 0.f, 1.f)) * (1.f - 0.4f * Hunger), R(80, 260), TEXT("tired") });
	if (Night > 0.3f) Os.Add({ EDinoTask::Sleep, Night * P->SleepDepth * (0.55f + 0.5f * Tired) * (Awake == 0 && Gr.Alive > 2 ? 0.25f : 1.f), R(150, 600), TEXT("night") });
	if (P->Bathes > 0 && Mud > 0.55f && Pl.Mud >= 0 && Eco.Sky.Temp > 8) Os.Add({ EDinoTask::Bathe, Mud * P->Bathes * 1.3f - Eco.Sky.Rain * 0.2f, 90, TEXT("mud") });
	if (Itch > 0.3f && Pl.Trees > 0.03f) Os.Add({ EDinoTask::Scratch, Itch * P->Scratches * 1.2f, 45, TEXT("itches") });
	Os.Add({ EDinoTask::Watch, 0.12f + 0.28f * Who.Caution * (Watchers == 0 ? 1.7f : 0.7f) + 0.5f * Nerves, R(10, 32), TEXT("keeps an eye open") });
	if (Pal && Who.Age < 0.75f) Os.Add({ EDinoTask::Play, 0.42f * (1.f - Tired) * (1.f - Hunger) * (1.f - Night), R(15, 45), TEXT("young and rested") });
	// the rut: the cool hours are for fighting, and nobody starts again at once
	const float Prime = FMath::Max(DinoAI::HourWindow(Eco.Sky.Hour, 5.5f, 9.5f), DinoAI::HourWindow(Eco.Sky.Hour, 16.f, 19.f)), Again = FMath::Clamp(float(Now - LastSpar) / 80.f, 0.1f, 1.f);
	const float Rut = P->SparSeason < 0 ? 0.12f : 1.25f * FMath::Lerp(0.35f, 1.f, Prime) * Again * FMath::Clamp(1.5f - 3.f * FMath::Abs(Eco.Sky.Season - P->SparSeason), 0.f, 1.f);
	if ((!bPachy || bRutting) && Pal && Who.bMale && Pal->Who.bMale && !Pal->bCalf && Gr.Alive > 1) Os.Add({ EDinoTask::Spar, Rut * (0.5f + 0.7f * Who.Boldness) * (1.f - Tired) * (1.f - Night), 40, TEXT("measures its strength") });
	Os.Add({ EDinoTask::Idle, 0.17f, R(4, 14), TEXT("nothing special") });
	int32 B = 0; float Bu = -1;
	for (int32 i = 0; i < Os.Num(); ++i) { const float U = Os[i].U * R(0.72f, 1.28f) * (Os[i].T == Task ? 1.15f : 1.f); if (U > Bu) { Bu = U; B = i; } }
	const FO Pick = Os[B];
	if ((Pick.T == EDinoTask::Play || Pick.T == EDinoTask::Spar) && Pal)
	{
		FDinoMind& O = *Eco.Minds[Pal->Index]; SetTask(Pick.T, Pick.Why, Pick.Sec); Partner = O.Index; if (Pick.T == EDinoTask::Spar) LastSpar = O.LastSpar = Now;
		O.Now = Now; O.SetTask(Pick.T, TEXT("joins in"), Pick.Sec); O.Partner = Index; return;
	}
	Partner = -1; SetTask(Pick.T, Pick.Why, Pick.Sec);
}

/** This animal sets off; the others decide for themselves. */
void FDinoMind::SetPlan(EDinoNeed Need, const FVector2D& Goal, float Speed, const TCHAR* Reason)
{
	FDinoGroup::FPlan& Pn = G().Plan;
	Pn.Serial++; Pn.bOn = true; Pn.Need = Need; Pn.Goal = Goal; Pn.Leader = Index; Pn.Since = Now; Pn.S = 0; Pn.Speed = Speed; Pn.Path.Reset(); JoinSerial = Pn.Serial;
	FDinoPathQuery Q; Q.Species = int32(Who.Species); Q.From = Pos(); Q.To = Goal; Q.Seed = Rand.RandHelper(1000); Q.Avoid = G().Danger;
	if (Need == EDinoNeed::Safety) if (const FDinoBelief* B = MainDanger()) { FDinoDangerSpot S; S.P = B->Where; S.R = 4000.f + B->Err * 50.f; S.W = 6.f; Q.Avoid.Add(S); }
	Pn.Job = Eco.Nav.Request(Q, Now);
	SetTask(EDinoTask::Lead, Reason);
}

void FDinoMind::ThinkCalf()
{
	const FDinoMind* M = Eco.Minds.IsValidIndex(Mother) && Eco.Minds[Mother]->bAlive ? Eco.Minds[Mother].Get() : nullptr;
	if (!M)
	{
		Mother = -1; for (int32 I : G().Members) if (I != Index && Eco.Minds[I]->bAlive && !Eco.Minds[I]->bCalf) { Mother = I; break; }
		if (Mother < 0) { ThinkCalm(); return; }
		M = Eco.Minds[Mother].Get();
	}
	const float D = DistM(Pos(), M->Pos());
	const bool bGoes = M->Task == EDinoTask::Lead || M->Task == EDinoTask::Follow || M->Body->SpeedMs() > 1.6f;
	if (Task == EDinoTask::Follow) { if (D < 4.f + P->Length * 0.7f && !bGoes) SetTask(EDinoTask::Idle, TEXT("mother stands"), R(2, 7)); return; }
	if (D > 11.f + 6.f * Who.Boldness || (bGoes && D > 7.f)) { SetTask(EDinoTask::Follow, TEXT("mother goes")); if (Chance(0.2f)) Speak(EDinoAct::None, TEXT("contact"), P->ContactCallDb - 6, false, 10.f); return; }
	if (Now < TaskUntil) return;
	const FDinoMind* Pal = nullptr;
	for (int32 I : G().Members) { const FDinoMind& O = *Eco.Minds[I]; if (I != Index && O.bAlive && O.Who.Age < 0.75f && DistM(O.Pos(), Pos()) < 35) Pal = &O; }
	if (M->Lying() && Chance(0.6f)) { SetTask(EDinoTask::Rest, TEXT("beside mother"), R(60, 200)); return; }
	if (Thirst > 0.4f && Eco.Map.Places[FDinoAIMap::PlaceAt(Pos())].ShoreM < 40 && Chance(0.5f)) { SetTask(EDinoTask::Drink, TEXT("thirsty"), 120); return; }
	if (Chance(0.16f * (1.f - Tired))) { SetTask(EDinoTask::Play, Pal ? TEXT("with another young one") : TEXT("alone"), R(12, 35)); Partner = Pal ? Pal->Index : -1; return; }
	if (Tired > 0.5f && Chance(0.5f)) { SetTask(EDinoTask::Rest, TEXT("little ones tire"), R(50, 160)); return; }
	if (Chance(0.75f)) SetTask(EDinoTask::Feed, TEXT("near mother"), R(20, 70)); else SetTask(EDinoTask::Idle, TEXT("near mother"), R(4, 14));
}
