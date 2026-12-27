#include "Dino/DinoPhysiology.h"

static float Sat(float X) { return FMath::Clamp(X, 0.f, 1.f); }
static float Sm(float A, float B, float X) { X = Sat((X - A) / (B - A)); return X * X * (3.f - 2.f * X); }
static int32 Severity(EDinoOrgan O)
{
	switch (O) { case EDinoOrgan::Brain: return 9; case EDinoOrgan::Spine: return 8; case EDinoOrgan::Heart: return 7; case EDinoOrgan::Artery: return 6; case EDinoOrgan::Lung: return 5;
	case EDinoOrgan::Liver: return 4; case EDinoOrgan::Gut: return 3; case EDinoOrgan::Leg: return 2; case EDinoOrgan::None: return -1; case EDinoOrgan::Skin: case EDinoOrgan::Armour: return 0; default: return 1; }
}

void FDinoBodyState::Init(float Mass, float Stamina01)
{
	*this = FDinoBodyState(); MassKg = FMath::Max(1.f, Mass); Toughness = 0.85f + 0.3f * Sat(Stamina01);
}

void FDinoBodyState::AddWound(EDinoOrgan O, float Rate, float Clot, float Ext, bool bFroth)
{
	FDinoWound W; W.Organ = O; W.Rate = Rate / Clock(); W.Clot = Clot * Clock(); W.External = Ext; W.bFroth = bFroth; Wounds.Add(W);
	if (Severity(O) > Severity(C.Worst)) C.Worst = O;
}

void FDinoBodyState::Shot(const FDinoShotResult& R, bool bQuad, int32 Seed)
{
	bQuadruped = bQuad; FRandomStream Rnd(Seed * 977 + 5);
	const float Var = Rnd.FRandRange(0.8f, 1.25f), Hole = R.bExit ? 1.5f : 1.f;     // an exit wound lets much more out
	C.SinceHit = 0.f; float Total = 0.f, Flesh = 0.f, FleshCm = 0.f;
	for (const FDinoOrganDamage& D : R.Damage)
	{
		Total += D.Energy;
		const float q = FMath::Sqrt(Sat(D.Energy / 450.f)); const FString N = D.Name.ToString();
		if (D.bNear)
		{
			if (D.Organ == EDinoOrgan::Brain) { C.Reserve = FMath::Min(C.Reserve, 0.3f); Shock = 1.f; }                    // stunned
			else if (D.Organ == EDinoOrgan::Spine)
			{
				Shock = FMath::Max(Shock, 0.9f);
				// the vertebra round the cord is smashed: the same as a hit cord
				const FName V(*(FString(TEXT("vertebrae_")) + N.RightChop(5)));
				if (const FDinoOrganDamage* B = R.Damage.FindByPredicate([&](const FDinoOrganDamage& X) { return !X.bNear && X.Name == V; })) if (B->Energy > 200.f)
				{
					if (N.EndsWith(TEXT("hips")) || N.EndsWith(TEXT("spine_01"))) { C.bCannotRise = true; LegHurt[0] = LegHurt[1] = 1.f; } else { C.Reserve = 0.f; C.bDropped = true; }
					C.Worst = Severity(EDinoOrgan::Spine) > Severity(C.Worst) ? EDinoOrgan::Spine : C.Worst;
				}
			}
			else if (D.Organ == EDinoOrgan::Heart) AddWound(EDinoOrgan::Lung, 0.0040f * Var, 1e9f, 0.10f * Hole, true);     // the vessels round the heart
			else if (D.Organ == EDinoOrgan::Artery && Total > 0.f && Rnd.FRand() < 0.2f) AddWound(EDinoOrgan::Artery, 0.0035f * Var, 400.f, 0.2f * Hole, false);
			continue;
		}
		if (D.Energy < 8.f) continue;
		switch (D.Organ)
		{
		case EDinoOrgan::Brain: C.Reserve = 0.f; C.bDropped = true; C.Worst = EDinoOrgan::Brain; break;
		case EDinoOrgan::Spine:
			C.Worst = Severity(EDinoOrgan::Spine) > Severity(C.Worst) ? EDinoOrgan::Spine : C.Worst;
			// behind the ribs only the hind legs are lost
			if (N.EndsWith(TEXT("hips")) || N.EndsWith(TEXT("spine_01"))) { C.bCannotRise = true; LegHurt[0] = LegHurt[1] = 1.f; AddWound(EDinoOrgan::Muscle, 0.0011f * Var, 1e9f, 0.3f, false); }
			else { C.Reserve = 0.f; C.bDropped = true; }
			break;
		case EDinoOrgan::Heart: C.Heart = FMath::Min(C.Heart, FMath::Lerp(0.45f, 0.03f, q)); AddWound(EDinoOrgan::Heart, 0.020f * q * Var, 1e9f, 0.12f * Hole, false); break;
		case EDinoOrgan::Artery: AddWound(EDinoOrgan::Artery, 0.0125f * q * Var, 1e9f, (N.StartsWith(TEXT("aorta")) ? 0.08f : 0.45f) * Hole, false); break;
		case EDinoOrgan::Lung:
		{
			const int32 s = N.EndsWith(TEXT("_r")) ? 1 : 0; const float h = Sat(0.35f + 0.65f * q) * Sat(0.35f + D.Length / (18.f * DinoBallistics::BodyScale(MassKg)));
			LungHit[s] = Sat(LungHit[s] + h * 0.95f); AddWound(EDinoOrgan::Lung, 0.0034f * h * Var, 1e9f, 0.16f * Hole, true); break;
		}
		case EDinoOrgan::Liver: AddWound(EDinoOrgan::Liver, 0.0038f * (0.4f + 0.6f * q) * Var, 2500.f, 0.12f * Hole, false); break;
		case EDinoOrgan::Gut: AddWound(EDinoOrgan::Gut, 0.00016f * Var, 1500.f, 0.10f * Hole, false); SepsisRate += 1.f / (2100.f * Clock()) * Var; break;
		case EDinoOrgan::Leg:
		{
			const int32 Side = N.EndsWith(TEXT("_r")) ? 1 : 0; const bool bHind = N.StartsWith(TEXT("thigh")) || N.StartsWith(TEXT("shin")) || N.StartsWith(TEXT("foot"));
			float& L = LegHurt[(bHind ? 0 : 2) + Side]; L = Sat(L + (D.Energy > 220.f ? 0.95f : 0.35f)); AddWound(EDinoOrgan::Leg, 0.0005f * q * Var, 160.f, 0.6f, false); break;
		}
		case EDinoOrgan::Bone:
			AddWound(EDinoOrgan::Bone, 0.0004f * q * Var, 200.f, 0.4f, false);
			if (N.StartsWith(TEXT("scapula"))) { float& L = LegHurt[2 + (N.EndsWith(TEXT("_r")) ? 1 : 0)]; L = Sat(L + 0.45f * q); }
			if (N.StartsWith(TEXT("pelvis"))) { float& L = LegHurt[N.EndsWith(TEXT("_r")) ? 1 : 0]; L = Sat(L + 0.6f * q); }
			if (N.StartsWith(TEXT("vertebrae"))) Shock = 1.f;
			break;
		case EDinoOrgan::Muscle: Flesh += D.Energy; FleshCm += D.Length; break;
		case EDinoOrgan::Skin: if (Flesh == 0.f) FleshCm += 0.5f; break;
		default: break;
		}
	}
	if (FleshCm > 0.f)
	{
		const float Deep = Sat(FleshCm / (30.f * DinoBallistics::BodyScale(MassKg)));
		AddWound(EDinoOrgan::Muscle, FMath::Lerp(0.00004f, 0.0009f, Deep) * Var, 150.f, 0.75f, false);
		// flesh of a leg: it hurts to walk
		const FString E = R.Entry.Bone.ToString(); const int32 S = E.EndsWith(TEXT("_r")) ? 1 : 0; const bool bH = E.StartsWith(TEXT("thigh")) || E.StartsWith(TEXT("shin")) || E.StartsWith(TEXT("foot")) || E.StartsWith(TEXT("toes"));
		const bool bF = E.StartsWith(TEXT("shoulder")) || E.StartsWith(TEXT("upperarm")) || E.StartsWith(TEXT("lowerarm")) || E.StartsWith(TEXT("hand"));
		if (bH || (bF && bQuad)) { float& L = LegHurt[(bH ? 0 : 2) + S]; L = Sat(L + 0.30f * Deep + 0.05f); }
	}
	Shock = Sat(FMath::Max(Shock, 0.25f + Total / 6000.f)); C.Pain = Sat(C.Pain + 0.25f + Total / 5000.f);
	Derive(0.3f);
}

void FDinoBodyState::Blow(float Sev, EDinoOrgan Where, int32 Leg, int32 Seed)
{
	FRandomStream Rnd(Seed * 31 + 3); Sev = FMath::Max(0.f, Sev); C.SinceHit = 0.f;
	Shock = Sat(Shock + Sev); C.Pain = Sat(C.Pain + Sev);
	AddWound(EDinoOrgan::Muscle, 0.0015f * Sev, 200.f, 0.6f, false);
	if (Sev > 0.35f && Where == EDinoOrgan::Lung) { const int32 s = Rnd.RandRange(0, 1); LungHit[s] = Sat(LungHit[s] + Sev); AddWound(EDinoOrgan::Lung, 0.004f * Sev, 1e9f, 0.3f, true); }
	if (Sev > 0.5f && Where == EDinoOrgan::Artery) AddWound(EDinoOrgan::Artery, 0.012f * Sev, 1e9f, 0.6f, false);
	if (Where == EDinoOrgan::Leg && Leg >= 0 && Leg < 4) LegHurt[Leg] = Sat(LegHurt[Leg] + Sev * 1.2f);
	if (Sev >= 1.f && Where == EDinoOrgan::Spine) { C.Reserve = 0.f; C.bDropped = true; }
	Derive(0.3f);
}

void FDinoBodyState::Step(float Dt, float Activity)
{
	if (C.bDead) { C.LossPerSecond = 0.f; C.SinceHit += Dt; float Ext = 0.f; for (FDinoWound& W : Wounds) { W.Age += Dt; Ext += W.Rate * W.External * FMath::Exp(-W.Age / 60.f); } C.ExternalMlPerS = Ext * TrailLitres() * 1000.f * 0.25f; return; }
	Dt = FMath::Min(Dt, 0.25f);
	if (C.bDropped) { C.Reserve = 0.f; C.bDead = true; C.Speed = 0.f; Derive(0.f); return; }
	const float Cl = Clock();
	C.SinceHit += Dt;
	// blood: pressure falls with volume, work drives it out
	float Loss = 0.f, Ext = 0.f; bool bFroth = false;
	const float Press = Sat((C.Blood - 0.45f) / 0.45f) * (0.45f + 0.75f * Activity) * FMath::Max(0.25f, C.Heart);
	for (FDinoWound& W : Wounds)
	{
		W.Age += Dt; const float r = W.Rate * FMath::Exp(-W.Age / W.Clot) * Press; Loss += r; Ext += r * W.External; bFroth |= W.bFroth;
	}
	if (C.Heart < 1.f) C.Heart = FMath::Max(0.f, C.Heart - Dt * 0.0045f / Cl);   // a torn heart fills its sac with blood: even a grazing hit ends within one to three minutes
	C.LossPerSecond = Loss; C.ExternalMlPerS = Ext * TrailLitres() * 1000.f;
	C.Blood = FMath::Max(0.f, C.Blood - Loss * Dt);
	// slow healing of the volume, only when hardly bleeding
	if (Loss < 2e-5f && C.Blood > 0.7f) C.Blood = FMath::Min(1.f, C.Blood + Dt / (7200.f * Cl));
	for (int32 s = 0; s < 2; ++s) LungLost[s] += (LungHit[s] - LungLost[s]) * (1.f - FMath::Exp(-Dt / (16.f * Cl)));
	C.Lungs = FMath::Max(0.03f, 1.f - 0.50f * (LungLost[0] + LungLost[1]) - 0.12f * FMath::Min(LungLost[0], LungLost[1]));   // with both open none can draw air
	Sepsis = Sat(Sepsis + SepsisRate * Dt);
	Shock = FMath::Max(0.f, Shock - Dt / (9.f * Cl)); C.Pain = FMath::Max(0.f, C.Pain - Dt / (90.f * Cl));
	// oxygen for muscles and brain
	const float Hb = Sm(0.52f, 0.86f, C.Blood), Supply = C.Heart * C.Lungs * Hb * (1.f - 0.96f * Sm(0.55f, 1.f, Sepsis));
	const float Need = 0.10f + 0.90f * Activity;
	if (Supply < Need) C.Reserve -= Dt * (Need - Supply) / (5.4f * Cl * Toughness);
	else C.Reserve += Dt * FMath::Min(0.02f, (Supply - Need) * 0.05f);
	C.Reserve = FMath::Clamp(C.Reserve, 0.f, 1.f);
	C.bGurgle = bFroth && (LungLost[0] + LungLost[1]) > 0.12f;
	Derive(Activity);
	if (C.Reserve <= 0.f) { C.bDead = true; C.Speed = 0.f; }
}

void FDinoBodyState::Derive(float Activity)
{
	const float Hb = Sm(0.50f, 0.90f, C.Blood), Air = Sm(0.02f, 0.75f, C.Lungs), Res = Sm(0.f, 0.55f, C.Reserve), Well = 1.f - 0.75f * Sepsis;
	float Legs = 1.f;
	for (int32 i = 0; i < 4; ++i)
	{
		C.Limp[i] = LegHurt[i];
		if (!bQuadruped && i >= 2) { C.Limp[i] = 0.f; continue; }         // hands do not carry
		Legs *= bQuadruped ? 1.f - 0.62f * LegHurt[i] : 1.f - 0.86f * LegHurt[i];
	}
	C.Speed = Sat(FMath::Min(Legs, Res) * (0.35f + 0.65f * Hb) * (0.25f + 0.75f * Air) * Well);
	if (C.bCannotRise || C.bDropped) C.Speed = 0.f;
	C.Senses = Sat((0.3f + 0.7f * Hb) * (0.4f + 0.6f * Res) * (1.f - 0.5f * Sepsis));
	C.Effort = Sat((1.f - C.Lungs) * 1.1f + (1.f - Hb) * 0.7f + 0.3f * C.Pain);
	C.HeadLow = Sat((1.f - Hb) * 0.6f + (1.f - Res) * 0.6f + 0.55f * Sepsis + 0.25f * (1.f - C.Lungs));
	C.bWantsToLie = C.SinceHit > 25.f && (C.Blood < 0.84f || C.Reserve < 0.6f || C.Lungs < 0.6f || Sepsis > 0.10f || C.Limp[0] > 0.7f || C.Limp[1] > 0.7f);
	(void)Activity;
}
