#pragma once
// What wounds do to a living body over time. No hit points: blood, air, nerves, legs. Pure simulation, no world. See Docs/DINO_BODY.md.
#include "CoreMinimal.h"
#include "Dino/DinoCondition.h"
#include "Dino/DinoBallistics.h"

struct FDinoWound
{
	EDinoOrgan Organ = EDinoOrgan::Muscle;
	float Rate = 0.f;       // part of the blood volume per second when fresh
	float Clot = 1e9f;      // seconds, time constant of clotting
	float External = 0.3f;  // share that leaves the body
	bool bFroth = false;
	float Age = 0.f;
};

struct DINOHUNTER_API FDinoBodyState
{
	float MassKg = 1000.f, Toughness = 1.f;   // stamina of the individual 0.85..1.15
	TArray<FDinoWound> Wounds;

	void Init(float Mass, float Stamina01);
	/** Wounds from a bullet. bQuad: which legs matter for falling. */
	void Shot(const FDinoShotResult& R, bool bQuad, int32 Seed);
	/** Horn, club, bite: Severity 1 kills this animal within seconds. */
	void Blow(float Severity, EDinoOrgan Where, int32 LegIndex, int32 Seed);
	/** Activity 0 lying .. 0.3 standing .. 1 at top speed. */
	void Step(float Dt, float Activity);
	const FDinoCondition& Get() const { return C; }

	/** Litres of blood in this body; slow clock of big bodies. */
	float BloodLitres() const { return 0.07f * MassKg; }
	/** What the trail is made of: giants do not pour out half a ton, small ones still leave something to follow. */
	float TrailLitres() const { return BloodLitres() * FMath::Pow(MassKg / 300.f, -0.3f); }
	float Clock() const { return FMath::Pow(MassKg / 300.f, 0.2f); }

private:
	FDinoCondition C;
	float LungHit[2] = {0, 0}, LungLost[2] = {0, 0}, Sepsis = 0.f, SepsisRate = 0.f, LegHurt[4] = {0, 0, 0, 0}, Shock = 0.f, BrainT = -1.f;
	bool bQuadruped = true;
	void AddWound(EDinoOrgan O, float Rate, float Clot, float Ext, bool bFroth);
	void Derive(float Activity);
};
