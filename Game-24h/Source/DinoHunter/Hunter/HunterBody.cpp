#include "Hunter/HunterBody.h"
#include "Core/DinoRandom.h"

void FHunterBody::Reset(int32 Seed)
{
	*this = FHunterBody();
	FRandomStream R = FDinoRandom::Stream(TEXT("body"), Seed);
	for (float& X : Ph) X = R.FRandRange(0.f, 2 * PI);
	Heart = FHunterConfig::Get().HeartRest + 6.f; HoldLimit = FHunterConfig::Get().BreathHold;
}

static float To(float V, float Target, float Dt, float Tau) { return Target + (V - Target) * FMath::Exp(-Dt / Tau); }

void FHunterBody::Update(float Dt, const FNow& N)
{
	const FHunterConfig& C = FHunterConfig::Get();
	Clock += Dt; bBeat = bInhale = bExhale = bGasp = false;

	// work of the legs, 1 = sprint on the flat
	float Work = FMath::Pow(FMath::Clamp(N.Speed / C.Sprint, 0.f, 1.3f), 1.7f) + FMath::Max(0.f, N.Climb) * .55f + (N.WaterDepth > .3f && N.Speed > .2f ? .18f : 0.f);
	if (N.Stance != EHunterStance::Stand && N.Speed > .15f) Work += .06f;
	if (N.bSprint) Work = FMath::Max(Work, .85f);
	if (Work > .3f) Stamina -= Dt * (Work - .3f) / .7f / C.SprintSeconds; else Stamina += Dt * (1.f - Work / .3f * .6f) / C.RecoverSeconds;
	Stamina = FMath::Clamp(Stamina, 0.f, 1.f);
	if (Stamina <= .01f) bExhausted = true; else if (Stamina > .22f) bExhausted = false;

	Adrenaline = To(Adrenaline, N.Fear, Dt, N.Fear > Adrenaline ? .8f : 14.f);
	const float Goal = C.HeartRest + 118.f * FMath::Clamp(Work, 0.f, 1.f) + 20.f * (1.f - Stamina) + 42.f * Adrenaline + (N.Stance == EHunterStance::Prone ? -4.f : 0.f);
	Heart = To(Heart, Goal, Dt, Goal > Heart ? 7.f : 24.f);
	Health = FMath::Min(1.f, Health + Dt / 150.f);

	// breath
	const float Effort = BreathEffort();
	HoldLimit = C.BreathHold * (.35f + .65f * Stamina) * (1.f - .65f * Effort);
	HoldRest = FMath::Max(0.f, HoldRest - Dt);
	const bool bWant = N.bAiming && N.bHoldWish && HoldRest <= 0.f;
	if (bWant && !bHolding) { bHolding = true; HoldTime = 0; bInhale = true; }
	if (bHolding)
	{
		HoldTime += Dt;
		if (HoldTime > HoldLimit + 4.f) { bHolding = false; bGasp = true; HoldRest = 3.f; Tired = 1.f; Heart += 12.f; }
		else if (!bWant) { bHolding = false; bExhale = true; HoldRest = FMath::Clamp(HoldTime * .25f, .3f, 1.5f); Tired = FMath::Max(Tired, FMath::Clamp(HoldTime / HoldLimit, 0.f, 1.f) * .7f); }
	}
	Tired = To(Tired, 0.f, Dt, 4.f);
	if (!bHolding)
	{
		const float Rate = (13.f + 30.f * Effort + 8.f * Tired) / 60.f;
		const float Was = BreathPhase;
		BreathPhase = FMath::Frac(BreathPhase + Dt * Rate);
		if (Was < .5f && BreathPhase >= .5f) bExhale = true;
		if (BreathPhase < Was) bInhale = true;
		// in for 0.42, out, then a short rest at the bottom
		const float X = BreathPhase;
		const float L = X < .42f ? FMath::SmoothStep(0.f, .42f, X) : 1.f - FMath::SmoothStep(.42f, .85f, X);
		Lungs = To(Lungs, L * 2.f - 1.f, Dt, .12f);
	}
	else { Lungs = To(Lungs, .1f, Dt, .35f); BreathPhase = .5f; }

	// heart
	BeatPhase += Dt * Heart / 60.f;
	if (BeatPhase >= 1.f) { BeatPhase -= 1.f; bBeat = true; BeatPulse = 1.f; }
	BeatPulse *= FMath::Exp(-Dt * 9.f);

	// hands
	const float Rest = N.Stance == EHunterStance::Stand ? 1.f : N.Stance == EHunterStance::Crouch ? C.SwCrouch : C.SwProne;
	MoveShake = To(MoveShake, FMath::Clamp(N.Speed / 1.4f, 0.f, 2.f), Dt, N.Speed / 1.4f > MoveShake ? .15f : .45f);
	float Hold = 1.f;
	if (bHolding)
	{
		const float In = FMath::SmoothStep(0.f, .7f, HoldTime);
		const float Over = FMath::Max(0.f, HoldTime - HoldLimit);
		Hold = FMath::Lerp(1.f, C.SwHold, In) + Over * .35f;
	}
	Calm = To(Calm, bHolding ? (HoldTime < HoldLimit ? 1.f : 0.f) : 0.f, Dt, .3f);
	const float Fat = 1.f + 1.6f * (1.f - Stamina) + 1.2f * Effort + .8f * Tired + .5f * Adrenaline + (1.f - Health) * 1.5f;
	const float t = float(Clock);
	auto S = [&](float Hz, int32 i) { return FMath::Sin(2.f * PI * Hz * t + Ph[i]); };
	FVector2D D;
	D.X = .50f * S(.113f, 0) + .33f * S(.271f, 1) + .20f * S(.61f, 2);
	D.Y = .42f * S(.139f, 3) + .33f * S(.317f, 4) + .18f * S(.71f, 5);
	FVector2D Tr(.6f * S(3.7f, 6) + .4f * S(6.1f, 7), .6f * S(4.3f, 8) + .4f * S(7.3f, 9));
	const float BreathAmp = C.SwBreath * (1.f + 2.2f * Effort + Tired) * Hold;
	const FVector2D Beat(.35f * BeatPulse * FMath::Sin(BeatPulse * 9.f), BeatPulse * FMath::Cos((1.f - BeatPulse) * 5.f));
	const FVector2D WindTarget = FVector2D(S(.23f, 10) + .5f * S(.9f, 11), .3f * S(.4f, 2)) * FMath::Max(0.f, N.Wind - 3.f) * .012f;
	Gust += (WindTarget - Gust) * FMath::Min(1.f, Dt * 3.f);
	Sway = FVector2D(.22f * Lungs, Lungs) * BreathAmp * Rest
		+ D * C.SwDrift * Rest * Fat * FMath::Lerp(.45f, 1.f, FMath::Clamp(Hold, 0.f, 1.f)) * (Hold > 1.f ? Hold : 1.f)
		+ Tr * C.SwTremor * (Rest * .8f + .2f) * Fat * (bHolding ? FMath::Max(.7f, Hold) : 1.f)
		+ Beat * C.SwHeart * (Rest * .5f + .5f) * FMath::Clamp((Heart - 40.f) / 60.f, .4f, 2.f)
		+ Gust * Rest;
	Sway += FVector2D(S(1.05f, 0) * .5f + S(2.3f, 3) * .3f, S(2.1f, 5) * .6f + S(1.4f, 1) * .3f) * .55f * MoveShake;
	Sway += FVector2D(S(2.2f, 1), S(2.9f, 4)) * .28f * N.Disturb;
}
