#pragma once
// Typical shots on every species and the life after them. Shared by the console command Dino.ShotTable and the offline tool Scripts/dino/offline.
#include "Dino/DinoBodyModel.h"
#include "Dino/DinoBallistics.h"
#include "Dino/DinoPhysiology.h"

namespace DinoShots
{
struct FShotCase { const TCHAR* Name; FVector3f Target; FVector3f Dir; };

inline FVector3f OrganPoint(const FDinoBodyModel& M, FName N) { const FDinoOrgan* O = M.FindOrgan(N); if (!O) return FVector3f::ZeroVector; return O->Shape == FDinoOrgan::EShape::Capsule ? (O->Center + O->B) * 0.5f : O->Center; }

/** A frightened animal: flees at what it can, slows down when nobody follows, lies down when weak. */
struct FRun { float Collapse = -1.f, Distance = 0.f, LieAt = -1.f, BloodLeft = 1.f, TrailMlPerM = 0.f; };
inline FRun Simulate(FDinoBodyState& S, const FDinoBodyModel& M, float MaxT)
{
	FRun R; float v = 0.f, Ml = 0.f; bool bLie = false; const float Dt = 0.05f;
	for (float t = 0.f; t < MaxT; t += Dt)
	{
		const FDinoCondition& C = S.Get();
		const float Flee = t < 0.4f ? 0.f : t < M.FleeSeconds ? 0.95f : t < M.FleeSeconds + 60.f ? 0.35f : 0.12f;
		if (C.bCannotRise || (C.bWantsToLie && t > M.FleeSeconds + 20.f)) { if (!bLie) R.LieAt = t; bLie = true; }
		const float Want = bLie ? 0.f : FMath::Min(Flee, C.Speed);
		v += FMath::Clamp(Want - v, -Dt / 1.5f, Dt / 2.0f);
		S.Step(Dt, bLie ? 0.05f : 0.3f + 0.7f * v);
		R.Distance += v * M.TopSpeed * 0.01f * Dt; Ml += S.Get().ExternalMlPerS * Dt;
		if (S.Get().bDead) { R.Collapse = t; break; }
	}
	R.BloodLeft = S.Get().Blood; R.TrailMlPerM = R.Distance > 1.f ? Ml / R.Distance : 0.f;
	return R;
}

inline TArray<FShotCase> Cases(const FDinoBodyModel& M)
{
	auto B = [&](const TCHAR* N) { return M.Bind[M.Bone(N)]; };
	const FVector3f L(0, 1, 0);                                                              // from the left side (Unreal: left = -Y)
	const FVector3f Back = FVector3f(0.30f, 1, 0.f).GetSafeNormal();                         // slightly from behind: passes behind the shoulder
	const FVector3f Heart = OrganPoint(M, "heart"), Lungs = (OrganPoint(M, "lung_l") + OrganPoint(M, "lung_r")) * 0.5f, Frill = M.Markers.Contains("frill_top") ? FMath::Lerp(B(TEXT("head")), M.Markers["frill_top"], 0.72f) : B(TEXT("head"));
	TArray<FShotCase> Cases = {
		{TEXT("heart, behind the shoulder"), Heart, Back}, {TEXT("both lungs"), Lungs + FVector3f(-0.04f * M.HipM * 100, 0, 0), L}, {TEXT("high shoulder"), OrganPoint(M, "scapula_l") + FVector3f(0, 0, 0.02f * M.HipM * 100), L},
		{TEXT("spine over the shoulder"), OrganPoint(M, "cord_spine_04"), L}, {TEXT("brain from the side"), OrganPoint(M, "brain"), L}, {TEXT("liver"), OrganPoint(M, "liver"), L}, {TEXT("gut"), OrganPoint(M, "gut"), L},
		{TEXT("ham"), FMath::Lerp(B(TEXT("thigh_l")), B(TEXT("shin_l")), 0.35f) + FVector3f(-0.16f * M.HipM * 100, 0, 0), L},
		{TEXT("fore leg bone"), FMath::Lerp(B(TEXT("lowerarm_l")), B(TEXT("hand_l")), 0.4f), L}, {TEXT("tail"), FMath::Lerp(B(TEXT("tail_04")), B(TEXT("tail_05")), 0.5f), L},
		{TEXT("graze over the back"), FVector3f(0, 0, 0), L}, {TEXT("from the front, chest"), Heart, FVector3f(-1, 0.05f, -0.05f).GetSafeNormal()} };
	{	// graze: 3 cm under the back line in the middle of the trunk
		const float X = B(TEXT("spine_02")).X; float Z = -1e9f; for (const FVector3f& P : M.P) if (FMath::Abs(P.X - X) < 0.03f * M.LengthM * 100 && FMath::Abs(P.Y) < 0.05f * M.HipM * 100) Z = FMath::Max(Z, P.Z);
		Cases[10].Target = FVector3f(X, 0, Z - 0.012f * M.HipM * 100);
	}
	if (M.Species == EDinoSpecies::Triceratops) Cases[11] = {TEXT("frill from the front"), Frill, FVector3f(-1, 0.02f, 0).GetSafeNormal()};
	if (M.Species == EDinoSpecies::Ankylosaurus) { Cases[11] = {TEXT("back armour from above, steep"), Lungs, FVector3f(0, 0.55f, -0.83f).GetSafeNormal()}; Cases.Add({TEXT("back armour, flat"), B(TEXT("spine_02")) + FVector3f(0, 0, 4), FVector3f(0.05f, 1, -0.12f).GetSafeNormal()}); }
	if (M.Species == EDinoSpecies::Pachycephalosaurus) Cases.Add({TEXT("dome from the front"), M.Weapons[0].Points[0].Value + FVector3f(-8, 0, -6), FVector3f(-1, 0, 0)});
	return Cases;
}

struct FAverage { FDinoShotResult R; bool bHit = false; float Collapse = 0, Run = 0, Lie = 0, Blood = 0, Trail = 0; int32 nDead = 0, nLie = 0; };
/** The same shot with five variations of the wound. */
inline FAverage Average(const FDinoBodyModel& M, const TArray<FMatrix44f>& Skin, const FDinoPosedSkin& Posed, const FShotCase& C, float Speed)
{
	FAverage A; FDinoShotInput In; In.Dir = C.Dir; In.A = C.Target - In.Dir * 3000.f; In.Length = 6000.f; In.Speed = Speed; In.AnimalKg = M.MassKg;
	for (int32 k = 0; k < 5; ++k)
	{
		In.Seed = k + 1; A.bHit = DinoBallistics::Trace(M, Skin, Posed, In, A.R); if (!A.bHit) break;
		FDinoBodyState S; S.Init(M.MassKg, 0.5f); S.Shot(A.R, M.bQuadruped, k + 1); const FRun X = Simulate(S, M, 5400.f);
		if (X.Collapse >= 0) { A.Collapse += X.Collapse; ++A.nDead; } if (X.LieAt >= 0) { A.Lie += X.LieAt; ++A.nLie; } A.Run += X.Distance / 5; A.Blood += X.BloodLeft / 5; A.Trail += X.TrailMlPerM / 5;
	}
	if (A.nDead) A.Collapse /= A.nDead; if (A.nLie) A.Lie /= A.nLie;
	return A;
}
}
