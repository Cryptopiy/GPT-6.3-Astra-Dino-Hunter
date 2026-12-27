#pragma once
#include "Hunter/HunterTypes.h"

/** Heart, lungs, tiredness and the unsteady hands that come from them. Pure numbers, no world. */
class DINOHUNTER_API FHunterBody
{
public:
	struct FNow
	{
		EHunterStance Stance = EHunterStance::Stand;
		float Speed = 0.f;          // m/s over ground
		float Climb = 0.f;          // m/s upwards
		bool bSprint = false, bAiming = false, bHoldWish = false;
		float Fear = 0.f;           // 0..1 adrenaline
		float Wind = 0.f;           // m/s at the body
		float Disturb = 0.f;        // 0..1 hands work on the bolt
		float WaterDepth = 0.f;
	};
	void Reset(int32 Seed);
	void Update(float Dt, const FNow& N);

	float Stamina = 1.f;            // 0..1
	float Heart = 64.f;             // beats per minute
	bool bExhausted = false;        // no sprint until recovered a little
	bool bHolding = false;          // breath held
	float HoldTime = 0.f, HoldLimit = 7.5f;
	float Lungs = 0.f;              // -1 empty .. 1 full
	float Health = 1.f;
	FVector2D Sway = FVector2D::ZeroVector; // deg, yaw / pitch at the shoulder
	bool bBeat = false, bInhale = false, bExhale = false, bGasp = false; // happened in this frame, for sounds
	float BreathEffort() const { return FMath::Clamp((Heart - 75.f) / 90.f, 0.f, 1.f); }
	/** seconds from now with a small sway; the autopilot feels its own body like a man does */
	float Steadiness() const { return Calm; }

private:
	double Clock = 0;
	float BreathPhase = 0.f, BeatPhase = 0.f, BeatPulse = 0.f, Calm = 0.f, Tired = 0.f, MoveShake = 0.f, Adrenaline = 0.f, HoldRest = 0.f;
	float Ph[12] = {};
	FVector2D Gust = FVector2D::ZeroVector;
};
