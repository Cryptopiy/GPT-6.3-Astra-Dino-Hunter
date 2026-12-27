#include "Hunter/HunterRifle.h"
using P = EHunterRiflePhase;
using E = EHunterRifleEvent;

FHunterRifle::FHunterRifle() { Reset(FHunterConfig::Get().Magazine, true); }
int32 FHunterRifle::Capacity() const { return FHunterConfig::Get().Magazine + 1; }

void FHunterRifle::Reset(int32 InMagazine, bool bChambered)
{
	Phase = P::Ready; Chamber = bChambered ? EHunterChamber::Live : EHunterChamber::Empty; Magazine = InMagazine;
	T = Len = Dwell = 0; LoadQueue = 0; bCocked = true; bInHand = bCaught = bFeeding = bLoadMode = bMark = bFireWas = bFireEdge = bCloseWish = false;
	AimLin = SprintBlend = LowerBlend = WorkBlend = LoadBlend = InspectBlend = TriggerPos = 0;
	Taken = Returned = Fired = 0; Start = Loaded();
}

void FHunterRifle::Go(P New, float Length) { Phase = New; Len = Length; T = 0; bMark = false; }

static float Step(float V, bool bOn, float Dt, float TimeOn, float TimeOff) { return FMath::Clamp(V + Dt * (bOn ? 1.f / TimeOn : -1.f / TimeOff), 0.f, 1.f); }

void FHunterRifle::Update(float Dt, const FWish& W)
{
	const FHunterConfig& C = FHunterConfig::Get();
	if (W.bFire && !bFireWas) bFireEdge = true;
	bFireWas = W.bFire;
	if (W.bLoad && LoadQueue < C.Magazine + 1) ++LoadQueue;
	const bool bBolt = Phase >= P::BoltUp && Phase <= P::BoltDown;
	const bool bHandAway = Phase == P::LoadReach || Phase == P::LoadPress || Phase == P::LoadReturn;

	// --- posture ---
	const bool bAim = W.bAim && !W.bSprint && !W.bBlocked && !bHandAway && SprintBlend < .5f && LowerBlend < .6f && Phase != P::Inspect;
	if (bAim && !bAimWas) Event(E::Raise); else if (!bAim && bAimWas && AimLin > .3f) Event(E::Lower);
	bAimWas = bAim;
	const float AimWas = AimLin;
	AimLin = Step(AimLin, bAim, Dt, C.Raise, C.Lower);
	if (AimLin >= 1.f && AimWas < 1.f) Event(E::OnEye);
	SprintBlend = Step(SprintBlend, W.bSprint, Dt, .32f, .28f);
	LowerBlend = Step(LowerBlend, W.bBlocked, Dt, .3f, .35f);
	WorkBlend = Step(WorkBlend, bHandAway || (Phase == P::BoltOpen && bLoadMode) || (bBolt && !W.bAim), Dt, .28f, .4f);
	LoadBlend = Step(LoadBlend, (Phase == P::LoadReach && T > .1f) || Phase == P::LoadPress, Dt, .46f, .42f);
	InspectBlend = Step(InspectBlend, Phase == P::Inspect, Dt, .5f, .45f);
	const bool bPull = Phase == P::Trigger || Phase == P::DryFire || (Phase == P::Recoil && W.bFire);
	TriggerPos = Step(TriggerPos, bPull, Dt, C.TriggerTime, .12f);

	// --- mechanism; several short phases may end in one long frame ---
	float Left = Dt;
	for (int32 Guard = 0; Guard < 12 && Left >= 0.f; ++Guard)
	{
		if (Phase == P::Ready)
		{
			const bool bHands = !W.bSprint && !W.bBlocked;
			if (bFireEdge)
			{
				bFireEdge = false;
				if (bHands && SprintBlend < .3f && LowerBlend < .4f)
				{
					if (bCocked && Chamber == EHunterChamber::Live) { Event(E::TriggerPull); Go(P::Trigger, C.TriggerTime); continue; }
					if (bCocked) { bCocked = false; Event(E::DryClick); Go(P::DryFire, .75f); continue; }
				}
			}
			if (bHands && !W.bFire && (Chamber == EHunterChamber::Case || (!bCocked && Magazine > 0))) { bLoadMode = false; Go(P::BoltUp, C.BoltUp); continue; }
			if (LoadQueue > 0)
			{
				if (!HasRoom()) LoadQueue = 0;
				else if (bHands) { bLoadMode = true; Go(P::BoltUp, C.BoltUp * 1.25f); continue; }
			}
			if (W.bInspect && bHands && !W.bAim) { Event(E::InspectStart); Go(P::Inspect, C.Inspect); continue; }
			break;
		}
		if (Phase == P::BoltOpen)
		{
			Dwell += Left;
			if (bFireEdge) { bFireEdge = false; bCloseWish = true; }
			if (LoadQueue > 0 && !bInHand && !HasRoom()) LoadQueue = 0;
			if (W.bSprint || W.bBlocked) break;               // stays open, goes on later
			if (bInHand || (LoadQueue > 0 && !bCloseWish))   // a round in the hand is never dropped
			{
				LoadQueue = FMath::Max(0, LoadQueue - 1); bLoadMode = true;
				if (!bInHand) { bInHand = true; bCaught = false; ++Taken; }
				Event(E::LoadReach); Go(P::LoadReach, bCaught ? C.LoadCaught : C.LoadReach); continue;
			}
			const bool bAny = Magazine > 0 || Chamber == EHunterChamber::Live;
			if (bCloseWish || (bAny && (!bLoadMode || W.bAim ? Dwell >= C.BoltOpen : Dwell >= C.LoadWait)))
			{
				bCloseWish = false; Go(P::BoltForward, C.BoltForward * (bLoadMode ? 1.2f : 1.f)); continue;
			}
			break;
		}
		if (Phase == P::Recoil && T >= Len && W.bFire) break; // stays on target while the button is held
		if (Phase == P::Inspect && (W.bAim || bFireEdge || W.bSprint || W.bBlocked || LoadQueue > 0)) { Event(E::InspectEnd); Go(P::Ready, 0); continue; }
		// a round that is still on its way from the belt can be put back
		if (Phase == P::LoadReach && !bCaught && T < Len * .6f && (W.bSprint || W.bBlocked)) { bInHand = false; ++Returned; Dwell = 0; Go(P::BoltOpen, 0); continue; }

		const float Need = Len - T;
		const float Use = FMath::Min(Left, Need);
		T += Use; Left -= Use;
		const float A = Len > 0 ? T / Len : 1.f;
		if (Phase == P::BoltBack && !bMark && A >= .88f)
		{
			bMark = true;
			if (Chamber == EHunterChamber::Case) { Chamber = EHunterChamber::Empty; Event(E::CaseEjected); }
			else if (Chamber == EHunterChamber::Live) { Chamber = EHunterChamber::Empty; bInHand = bCaught = true; Event(E::CartridgeCaught); }
		}
		if (Phase == P::BoltForward && !bMark && A >= .3f)
		{
			bMark = true;
			if (Chamber == EHunterChamber::Empty && Magazine > 0) { --Magazine; bFeeding = true; Chamber = EHunterChamber::Live; Event(E::CartridgeStripped); }
		}
		if (Phase == P::LoadPress && !bMark && A >= .7f)
		{
			bMark = true; bInHand = bCaught = false;
			if (Magazine < C.Magazine) ++Magazine; else Chamber = EHunterChamber::Live;   // full magazine: the last round goes into the chamber
			Event(E::CartridgeIn);
		}
		if (T < Len - 1e-5f) break;
		OnPhaseEnd(W);
	}
	if (Phase != P::Ready && Phase != P::BoltOpen) { if (Phase != P::Recoil) bFireEdge = false; }
}

void FHunterRifle::OnPhaseEnd(const FWish& W)
{
	const FHunterConfig& C = FHunterConfig::Get();
	switch (Phase)
	{
	case P::Trigger:     Chamber = EHunterChamber::Case; bCocked = false; ++Fired; Go(P::Recoil, C.RecoilHold); Event(E::Shot); break;
	case P::Recoil:      Go(P::Ready, 0); bFireEdge = false; break;
	case P::BoltUp:      bCocked = true; Event(E::BoltUnlocked); Go(P::BoltBack, C.BoltBack * (bLoadMode ? 1.4f : 1.f)); break;
	case P::BoltBack:    Event(E::BoltBack); Dwell = 0; Go(P::BoltOpen, 0); if (bInHand) ++LoadQueue; break;  // the caught round goes into the magazine first
	case P::BoltForward: bFeeding = false; Event(E::BoltForward); Go(P::BoltDown, C.BoltDown); break;
	case P::BoltDown:    bLoadMode = false; Event(E::BoltLocked); Go(P::Ready, 0); break;
	case P::LoadReach:   Go(P::LoadPress, C.LoadPress); break;
	case P::LoadPress:
		// more to come: straight from the port back to the belt, the hand does not visit the knob in between
		if (LoadQueue > 0 && HasRoom() && !bCloseWish && !W.bSprint && !W.bBlocked) { --LoadQueue; bInHand = true; bCaught = false; ++Taken; Event(E::LoadReach); Go(P::LoadReach, C.LoadReach); }
		else Go(P::LoadReturn, C.LoadReturn);
		break;
	case P::LoadReturn:  Event(E::LoadReturn); Dwell = 0; Go(P::BoltOpen, 0); break;
	case P::DryFire:     Go(P::Ready, 0); break;
	case P::Inspect:     Event(E::InspectEnd); Go(P::Ready, 0); break;
	default: break;
	}
}

float FHunterRifle::Disturbance() const
{
	const float A = Len > 0 ? FMath::Clamp(T / Len, 0.f, 1.f) : 0.f;
	switch (Phase)
	{
	case P::BoltUp: return .5f + .3f * FMath::Sin(A * PI);
	case P::BoltBack: return .7f + .3f * A;
	case P::BoltOpen: return .8f;
	case P::BoltForward: return .8f + .2f * FMath::Sin(A * PI);
	case P::BoltDown: return .8f * (1.f - A) + .15f;
	case P::Trigger: return .03f;
	default: return 0.f;
	}
}

void FHunterRifle::Write(FRifleAnimState& S) const
{
	const float A = Len > 0 ? FMath::Clamp(T / Len, 0.f, 1.f) : 0.f;
	auto Ease = [](float X) { return X * X * (3.f - 2.f * X); };
	auto Slam = [](float X) { return X * X * (1.9f - .9f * X); };      // gathers speed and hits the stop
	S.Phase = Phase; S.PhaseTime = A; S.PhaseLength = Len;
	S.Trigger = TriggerPos; S.bCocked = bCocked; S.Chamber = Chamber; S.Magazine = Magazine; S.bFeeding = bFeeding;
	S.bExtracting = Phase == P::BoltBack && Chamber != EHunterChamber::Empty;
	S.bCartridgeInHand = bInHand; S.bCaughtFromChamber = bCaught;
	const bool bOpen = Phase == P::BoltOpen || Phase == P::LoadReach || Phase == P::LoadPress || Phase == P::LoadReturn;
	S.BoltAngle = Phase == P::BoltUp ? Ease(FMath::Clamp((A - .50f) * 2.f, 0.f, 1.f)) : Phase == P::BoltDown ? 1.f - Ease(FMath::Clamp(A / .48f, 0.f, 1.f)) : (bOpen || Phase == P::BoltBack || Phase == P::BoltForward) ? 1.f : 0.f;
	S.BoltTravel = Phase == P::BoltBack ? Slam(A) : Phase == P::BoltForward ? 1.f - Slam(A) : bOpen ? 1.f : 0.f;
	const float X = AimLin; S.AimBlend = X * X * X * (X * (6 * X - 15) + 10);
	S.SprintBlend = Ease(SprintBlend); S.LowerBlend = Ease(LowerBlend); S.WorkBlend = Ease(WorkBlend); S.LoadBlend = Ease(LoadBlend); S.InspectBlend = Ease(InspectBlend);
}
