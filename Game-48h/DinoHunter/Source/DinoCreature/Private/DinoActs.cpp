// What a body does besides walking. An act only moves the goals of the springs (FDinoPosture); the solver keeps mass and feet.
#include "DinoBody.h"
#include "DinoBodyMath.h"

namespace
{
	float DbSm(float A, float B, float X) { return FMath::SmoothStep(A, B, X); }
	/** 0 -> 1 in In seconds, holds, -> 0 in the last Out seconds of Len. */
	float DbEnv(float T, float In, float Out, float Len) { return DbSm(0.f, In, T) * (1.f - DbSm(Len - Out, Len, T)); }
	float DbWave(float T, float Hz) { return FMath::Sin(2.f * PI * Hz * T); }
}

void FDinoBody::StepPeck(float Dt, const FDinoMotionCommand& Cmd, FDinoPosture& Q, float Big)
{
	// Feeding with a beak: a quick jab, a snap, a short lift with a toss that lets the bite slide back, the next jab a hand further.
	// After some of them the head goes up for a look around. In shallow water the beak stays in and strains with small sweeps.
	const float S = F.Scale, Hip = D->HipH * S;
	const FVector Head = MuzzleWorld;
	const float Gz = Ground.Height(Head.X, Head.Y), Wz = Ground.Water(Head.X, Head.Y);
	const bool bStrain = Wz > Gz + 0.03f * Hip && Wz < Gz + 0.5f * Hip;
	const float Floor = (bStrain ? Wz - 0.025f * Hip : Gz + 0.018f * Hip);
	const bool bTarget = Act == EDinoAct::Eat && !Cmd.ActTarget.IsZero();
	const float Low = bTarget ? (float)Cmd.ActTarget.Z : Floor;
	ActSub += Dt;
	if (ActN < 100)
	{
		Q.MuzzleW = DbSm(0.f, 0.75f * Big, ActT);
		Q.HeadPitch = D->GrazePitch;
		Q.HeadYaw += 15.f * ActGoal;
		Q.NeckYaw += 11.f * ActGoal;
		if (Q.MuzzleW < 0.98f || FMath::Abs(Head.Z - Low) > 0.42f * Hip) { Q.MuzzleZ = Low + 0.10f * Hip; if (ActT < 6.f * Big) { ActSub = 0.f; return; } }
		if (bStrain)
		{
			const float Len = 5.5f * Big;
			Q.MuzzleZ = Low;
			Q.HeadYaw += 9.f * DbWave(ActSub, 0.8f / Big);
			Q.Jaw = 0.10f + 0.10f * FMath::Square(DbWave(ActSub, 3.4f / Big));
			Q.HeadHz = 3.f / Big;
			if (FMath::Fmod(ActSub, 0.4f) < Dt) Ev.bMuzzleWater = true;
			if (ActSub > Len) { ActSub = 0.f; ActN = 100; Ev.bBite = true; }
			return;
		}
		const float Len = (0.62f + 0.22f * FMath::Frac(ActGoal * 7.3f + 3.f)) * Big, U = ActSub / Len;
		// poised, jab, snap at the bottom, toss
		const float Down = DbSm(0.18f, 0.36f, U) * (1.f - DbSm(0.52f, 0.80f, U));
		Q.MuzzleZ = Low + 0.105f * Hip * (1.f - Down);
		Q.HeadPitch = D->GrazePitch + 15.f * DbEnv(U - 0.52f, 0.14f, 0.2f, 0.46f);
		Q.ShakeYaw = 4.5f * (ActGoal > 0.f ? 1.f : -1.f) * DbEnv(U - 0.40f, 0.05f, 0.10f, 0.20f);
		Q.Jaw = D->Tn(TEXT("feed_gape"), .75f) * (DbEnv(U - 0.16f, 0.12f, 0.08f, 0.25f) + 0.7f * DbEnv(U - 0.58f, 0.08f, 0.1f, 0.22f));
		Q.HeadHz = 4.6f / Big;
		if (U > 0.40f && ActSub - Dt <= 0.40f * Len) Ev.bBite = true;
		if (U >= 1.f)
		{
			ActSub = 0.f;
			++ActN;
			ActGoal = FMath::Clamp(ActGoal + Rng.FRandRange(-0.9f, 0.9f), -1.f, 1.f);
			if (ActN >= 5 + Rng.RandHelper(8)) { ActN = Rng.FRand() < 0.55f ? 101 : 100; }
		}
	}
	else
	{
		// Swallows with the head half up, or stands tall and looks around in short jerks.
		const bool bTall = ActN == 101;
		const float Len = (bTall ? 3.6f : 1.9f) * Big;
		const float Half = DbEnv(ActSub, 0.45f * Big, 0.5f * Big, Len);
		Q.MuzzleW = bTall ? 1.f - DbSm(0.f, 0.7f * Big, ActSub) : 1.f - 0.45f * Half;
		Q.MuzzleZ = Low + (0.105f + 0.195f * (bTall ? DbSm(0.f, 0.5f * Big, ActSub) : Half)) * Hip;
		Q.HeadPitch = bTall ? 4.f : D->GrazePitch * 0.35f;
		Q.NeckPitch += bTall ? 0.5f * D->NeckUp : 0.f;
		if (bTall) { const float J = FMath::FloorToFloat(ActSub * 1.15f / Big); Q.HeadYaw += 62.f * FMath::Sin(J * 2.4f + ActGoal * 5.f); Q.NeckYaw += 26.f * FMath::Sin(J * 2.4f + ActGoal * 5.f); }
		Q.HeadHz = 4.8f / Big;
		Q.Swallow = DbEnv(ActSub - 0.45f * Big, 0.2f, 0.35f, 0.8f);
		if (ActSub > 0.45f * Big && ActSub - Dt <= 0.45f * Big) Ev.bSwallow = true;
		if (ActSub > Len) { ActSub = 0.f; ActN = 0; ActT = bTall ? 0.f : 1.f * Big; }
	}
}

void FDinoBody::StepAct(float Dt, const FDinoMotionCommand& Cmd)
{
	const float S = F.Scale, Big = FMath::Sqrt(D->HipH * S / 230.f), Str = Cmd.ActStrength;
	FDinoPosture W0;
	FDinoPosture& Q = W0;
	const FVector Head = MuzzleWorld;

	// Lying is a state that outlives its act: any other wish first makes the animal stand up.
	const bool bWantLie = Cmd.Act == EDinoAct::LieDown || Cmd.Act == EDinoAct::Sleep;
	EDinoAct Now = Cmd.Act;
	if (LieT > 0.f && !bWantLie) Now = EDinoAct::GetUp;
	if (CollapseLen > 0.f) Now = EDinoAct::None;
	if (Now != Act)
	{
		Act = Now;
		ActT = ActSub = 0.f;
		ActN = 0;
		State.bActDone = false;
		ActGoal = Rng.FRandRange(-1.f, 1.f);
		HeldLeg = -1;
	}
	ActT += Dt;
	const float T = ActT;
	bool bDone = State.bActDone;

	if (bWantLie && CollapseLen <= 0.f && State.SpeedMS < 0.05f) LieT = FMath::Min(1.f, LieT + Dt / (4.2f * Big));
	else if (!bWantLie) LieT = FMath::Max(0.f, LieT - Dt / (3.2f * Big));

	// Mood in the posture.
	const float Ten = DbSat(Cmd.Tension), Rel = F.SpeedRel;
	Q.NeckPitch = Cmd.HeadRaise > 0.f ? Cmd.HeadRaise * D->NeckUp : 0.f;
	Q.HeadPitch = Cmd.HeadRaise > 0.f ? 4.f * Cmd.HeadRaise : 0.f;
	Q.NeckPitch += 0.22f * Ten * D->NeckUp;
	if (Cmd.HeadRaise < -0.02f) { Q.MuzzleW = DbSat(-Cmd.HeadRaise); Q.MuzzleZ = Ground.Height(Head.X, Head.Y) + 0.06f * D->HipH * S; Q.HeadPitch = D->GrazePitch * Q.MuzzleW * 0.8f; }
	Q.ForeDrop = Q.HindDrop = 0.20f * DbSat(Cmd.Crouch);
	Q.NeckPitch -= 14.f * DbSat(Cmd.Crouch);
	Q.TailRaise = 0.55f * Ten + 0.25f * DbSat(Rel - 1.f);
	Q.TrunkPitch = F.Gait.Lean;
	// A runner on two legs stretches the neck forward and sinks on its springs before the first bound.
	Q.NeckPitch += D->Tn(TEXT("run_neck"), 0.f) * FMath::SmoothStep(0.55f, 1.6f, Rel);
	if (Ready > 0.f) Q.HindDrop += D->Tn(TEXT("bolt_crouch"), 0.f) * FMath::Sin(PI * DbSat(Ready)) * DbSat(Cmd.Urgency * 1.4f - 0.4f);
	// The head leads into a turn.
	Q.NeckYaw = FMath::Clamp(W * 0.55f, -26.f, 26.f);
	Q.HeadYaw = FMath::Clamp(W * 0.75f, -34.f, 34.f);
	if (Ready > 0.f && Cmd.MoveDir.SizeSquared() > 0.1)
	{
		const float Dy = FMath::FindDeltaAngleDegrees(F.Yaw, (float)FMath::RadiansToDegrees(FMath::Atan2(Cmd.MoveDir.Y, Cmd.MoveDir.X)));
		Q.NeckYaw += FMath::Clamp(Dy * 0.35f, -25.f, 25.f) * Ready;
		Q.HeadYaw += FMath::Clamp(Dy * 0.5f, -35.f, 35.f) * Ready;
		Q.ShiftX += 0.03f * D->HipH * Ready * FMath::Cos(FMath::DegreesToRadians(Dy));
	}

	if (FMath::Abs(Cmd.SidePressure) > .001f)
	{
		// Brace on the outboard foot. Turn the chest inward, keeping the
		// vault and muzzle pointed along the common line of travel.
		const float Push = Cmd.SidePressure;
		Q.TrunkYaw += 6.7f * Push;
		Q.TrunkRoll -= 5.2f * Push;
		Q.NeckYaw -= 7.f * Push;
		Q.HeadYaw -= 3.f * Push;
		Q.HindDrop += .036f * FMath::Abs(Push);
		Q.ForeDrop += .036f * FMath::Abs(Push);
	}
	// A resting animal is never a statue: slow glances, tail swings.
	SwishT -= Dt;
	if (SwishT <= 0.f) { SwishT = Rng.FRandRange(2.5f, 9.f) * (1.f + Ten); Swish = Rng.FRandRange(0.4f, 1.f) * (1.f - 0.7f * Ten); }
	Swish = FMath::Max(0.f, Swish - Dt * 0.22f / Big);
	Q.TailSwish = Swish;
	const bool bQuiet = Act == EDinoAct::None && Rel < 0.6f && Cmd.LookWeight < 0.3f;
	const float Quick = D->Tn(TEXT("saccade"), 0.f);       // birds turn the head in short jerks and hold it still between them
	if (bQuiet || Act == EDinoAct::LookAround || Act == EDinoAct::LieDown)
	{
		GazeT -= Dt;
		if (GazeT <= 0.f)
		{
			const bool bWide = Act == EDinoAct::LookAround;
			GazeT = (bWide ? Rng.FRandRange(1.4f, 3.4f) : Rng.FRandRange(3.5f, 9.f)) * Big * (1.f - 0.55f * Quick);
			const float Max = bWide ? 0.95f * (D->NeckYaw + D->HeadYaw) : 24.f;
			float New = Rng.FRandRange(0.35f, 1.f) * Max * (GazeYaw > 0.f ? -1.f : 1.f);
			if (!bWide && Rng.FRand() < 0.5f) New = 0.f;
			GazeYaw = New;
			GazePitch = Rng.FRandRange(-6.f, 5.f);
		}
		Q.HeadYaw += GazeYaw;
		Q.NeckYaw += GazeYaw * 0.62f;
		Q.HeadPitch += GazePitch;
		if (Quick > 0.f) Q.HeadHz = FMath::Lerp(D->HeadHz, 5.2f, Quick);
	}

	switch (Act)
	{
	case EDinoAct::None: bDone = true; break;

	case EDinoAct::Graze:
	case EDinoAct::Eat:
	{
		// Down, several bites with a tug, up a little to chew.
		const bool bEat = Act == EDinoAct::Eat;
		if (D->Tn(TEXT("peck"), 0.f) > 0.f) { StepPeck(Dt, Cmd, Q, Big); break; }
		const float Bite = (bEat ? 1.5f : 1.15f) * Big;
		ActSub += Dt;
		const float Gz = bEat && !Cmd.ActTarget.IsZero() ? (float)Cmd.ActTarget.Z : Ground.Height(Head.X, Head.Y) + 0.035f * D->HipH * S;
		if (ActN < 100)
		{
			Q.MuzzleW = DbSm(0.f, 0.9f * Big, T);
			Q.MuzzleZ = Gz;
			Q.HeadPitch = D->GrazePitch;
			Q.HeadYaw += 7.f * ActGoal;
			const bool bThere = FMath::Abs(Head.Z - Gz) < 0.12f * D->HipH * S;
			if (!bThere && ActSub < 6.f * Big) { ActSub = FMath::Min(ActSub, 0.01f); if (T > 6.f * Big) ActSub = 0.02f; }
			const float U = ActSub / Bite;
			Q.Jaw = U < 0.45f ? D->Tn(TEXT("feed_gape"),.75f) * FMath::Sin(PI * DbSat(U / 0.45f)) : 0.f;
			if (U > 0.42f && U < 0.75f)
			{
				const float Tug = FMath::Sin(PI * (U - 0.42f) / 0.33f);
				Q.HeadPitch += (bEat ? 16.f : 8.f) * Tug;
				Q.ShakeYaw = (bEat ? 7.f : 3.f) * Tug * (ActGoal > 0 ? 1.f : -1.f);
				Q.HeadHz = 2.2f / Big;
			}
			if (U >= 1.f)
			{
				ActSub = 0.f;
				++ActN;
				Ev.bBite = true;
				ActGoal = FMath::Clamp(ActGoal + Rng.FRandRange(-0.8f, 0.8f), -1.f, 1.f);
				if (ActN >= 3 + (Rng.RandHelper(4))) ActN = 100;
			}
		}
		else
		{
			Q.MuzzleW = 0.65f;
			Q.MuzzleZ = Gz + 0.16f * D->HipH * S;
			Q.HeadPitch = D->GrazePitch * 0.45f;
			Q.Jaw = 0.22f * FMath::Square(FMath::Sin(PI * 1.25f * ActSub / Big)) * DbEnv(ActSub, 0.4f, 0.4f, 4.2f * Big);
			Q.HeadRoll = 2.5f * DbWave(ActSub, 0.62f / Big);
			if (ActSub > 2.4f * Big && ActSub - Dt <= 2.4f * Big) Ev.bSwallow = true;
			Q.Swallow = DbEnv(ActSub - 2.4f * Big, 0.25f, 0.4f, 0.9f);
			if (ActSub > 4.2f * Big) { ActSub = 0.f; ActN = 0; }
		}
		break;
	}

	case EDinoAct::Drink:
	{
		// Muzzle to the surface, sips, head up, swallow with the neck stretched, again.
		const float Wz = Ground.Water(Head.X, Head.Y), Gz = Ground.Height(Head.X, Head.Y);
		const float Z = FMath::Max(Wz, Gz) - 0.008f * D->HipH * S;
		ActSub += Dt;
		if (ActN % 2 == 0)
		{
			Q.MuzzleW = DbSm(0.f, 1.0f * Big, ActSub);
			Q.MuzzleZ = Z;
			Q.HeadPitch = D->GrazePitch * 0.85f;
			const bool bThere = FMath::Abs(Head.Z - Z) < 0.05f * D->HipH * S;
			if (!bThere && ActGoal > -5.f && ActSub < 5.f * Big) {}
			else if (ActGoal > -5.f) { ActGoal = -10.f; ActSub = 100.f; }
			if (ActGoal < -5.f)
			{
				const float U = ActSub - 100.f;
				Q.MuzzleW = 1.f;
				Q.Jaw = D->Tn(TEXT("drink_gape"),1.f) * (0.10f + 0.06f * DbWave(U, 1.7f));
				Q.Swallow = 0.5f * FMath::Square(FMath::Sin(PI * U / (1.1f * Big)));
				if (FMath::Fmod(U, 0.45f) < Dt) Ev.bMuzzleWater = true;
				if (U > (4.4f + 1.5f * Str) * Big) { ++ActN; ActSub = 0.f; ActGoal = 0.f; }
			}
		}
		else
		{
			Q.NeckPitch = 0.45f * D->NeckUp;
			Q.HeadPitch = 10.f * DbSm(0.3f, 1.2f, ActSub / Big);
			if (D->Tn(TEXT("peck"), 0.f) > 0.f) 
			{
				const float Up = DbSm(0.f, 1.2f, ActSub / Big);
				Q.MuzzleW = 1.f - Up;
				Q.MuzzleZ = Z + 0.35f * D->HipH * S * Up;
				Q.HeadPitch = FMath::Lerp(D->GrazePitch * 0.85f, Q.HeadPitch, Up);
			}    // a long neck needs time to come up
			const float U = ActSub / Big;
			Q.Swallow = U > 1.1f ? FMath::Square(FMath::Sin(PI * (U - 1.1f) / 0.85f)) * DbEnv(U - 1.1f, 0.1f, 0.2f, 2.55f) : 0.f;
			if (U > 1.3f && FMath::Fmod(U - 1.3f, 0.85f) < Dt / Big && U < 3.4f) Ev.bSwallow = true;
			Q.Jaw = U < 0.8f ? D->Tn(TEXT("drink_gape"),1.f)*0.15f * (1.f - U / 0.8f) : 0.f;
			if (U > 4.6f) { ++ActN; ActSub = 0.f; ActGoal = 0.f; }
		}
		break;
	}

	case EDinoAct::LookAround:
		Q.NeckPitch += 0.35f * D->NeckUp;
		break;

	case EDinoAct::Sniff:
	{
		const float Pulse = 1.4f * DbWave(T, 2.6f / Big) * DbEnv(FMath::Fmod(T, 2.4f), 0.2f, 0.3f, 1.5f);
		if (Str >= 0.5f)
		{
			Q.NeckPitch += 0.60f * D->NeckUp;
			Q.HeadPitch = 15.f + 1.0f * Pulse;
			Q.HeadYaw += 22.f * FMath::Sin(T * 0.55f / Big + ActGoal * 3.f);
			Q.NeckYaw += 14.f * FMath::Sin(T * 0.55f / Big + ActGoal * 3.f - 0.4f);
		}
		else
		{
			Q.MuzzleW = DbSm(0.f, 1.f * Big, T);
			Q.MuzzleZ = Ground.Height(Head.X, Head.Y) + 0.05f * D->HipH * S;
			Q.HeadPitch = D->GrazePitch * 0.9f + Pulse;
			Q.HeadYaw += 13.f * FMath::Sin(T * 0.9f / Big);
			Q.NeckYaw += 9.f * FMath::Sin(T * 0.9f / Big - 0.5f);
		}
		if (FMath::Fmod(T, 2.4f) < Dt) Ev.bSnort = true;
		if (T > 5.f * Big) bDone = true;
		break;
	}

	case EDinoAct::Alert:
	{
		const float K = DbSm(0.f, 0.35f * Big, T);
		Q.NeckPitch += 0.60f * D->NeckUp * K;
		Q.HeadPitch = 3.f * K;
		Q.HeadHz = 2.2f / Big;
		Q.TailRaise = FMath::Max(Q.TailRaise, 0.8f);
		Q.TailSwish = 0.f;
		Q.Breath = 0.22f;
		Q.ShiftX = -0.025f * D->HipH;
		// One foot stays in the air as if forgotten.
		if (F.FrontSupport > 0.5f && !bMoving && T < 4.5f + 2.f * ActGoal && Cmd.Crouch < 0.3f)
		{
			if (HeldLeg < 0 && T < 0.25f + Dt && ActGoal > -0.35f) HeldLeg = F.Leg[2].bSwing ? 2 : F.Leg[3].bSwing ? 3 : ActGoal > 0.3f ? 2 : 3;
		}
		else HeldLeg = -1;
		break;
	}

	case EDinoAct::RearUp:
		Q.Rear = DbSm(0.f, 1.3f * Big, T);
		Q.NeckPitch = -0.5f * D->NeckUp * Q.Rear;
		Q.HeadPitch = 0.f;
		Q.TailRaise = -0.4f;
		break;

	case EDinoAct::Call:
	{
		const float Len = 2.6f * Big, E = DbEnv(T, 0.45f * Big, 0.7f * Big, Len);
		if (T >= 0.30f * Big && T - Dt < 0.30f * Big) Ev.bCallStart = true;
		Q.NeckPitch += (0.42f * E + 0.12f * DbEnv(T, 0.2f, 0.3f, 0.6f * Big)) * D->NeckUp * FMath::Lerp(0.5f, 1.f, Str);
		// A low closed-mouth contact call only moves the hyoid and chin.
		Q.HeadPitch = D->Tn(TEXT("call_lift"),1.f) * 13.f * E * Str;
		Q.Jaw = D->Tn(TEXT("vocal_gape"),1.f) * E * FMath::Lerp(0.35f, 0.9f, Str) * (0.9f + 0.1f * DbWave(T, 5.5f));
		Q.Swallow = 0.7f * E;
		Q.SpineArch = -2.0f * E;
		Q.Breath = T < 0.3f * Big ? 2.5f : 0.2f;
		if (T > Len) bDone = true;
		break;
	}

	case EDinoAct::Threat:
	{
		if (D->Attack == TEXT("club"))
		{
			// Low in front, belly near the ground, and the club slowly weighs from side to side behind.
			const float Lc = 5.2f * Big, Ec = DbEnv(T, 0.7f * Big, 0.9f * Big, Lc);
			const float Sway = FMath::Sin(2.f * PI * 0.40f / Big * FMath::Max(0.f, T - 0.35f * Big)) * (ActGoal > 0.f ? 1.f : -1.f);
			Q.NeckPitch -= 0.45f * D->NeckUp * Ec;
			Q.HeadPitch = -9.f * Ec;
			Q.ForeDrop += 0.14f * Ec;
			Q.HindDrop += 0.05f * Ec;
			Q.TailYaw = 48.f * Sway * Ec;
			Q.TrunkYaw = -4.5f * Sway * Ec;
			Q.TailRaise = 0.95f * Ec;
			Q.TailSwish = 0.f;
			Q.Jaw = 0.10f * Ec;
			if ((T >= 0.45f * Big && T - Dt < 0.45f * Big) || (T >= 2.9f * Big && T - Dt < 2.9f * Big)) Ev.bSnort = true;
			if (T > Lc) bDone = true;
			break;
		}
		const float Len = 3.2f * Big, E = DbEnv(T, 0.5f * Big, 0.7f * Big, Len);
		const bool bBite = D->Attack == TEXT("bite");
		Q.HeadPitch = (bBite ? -6.f : -20.f) * E;
		Q.NeckPitch += (bBite ? 0.25f : -0.10f) * D->NeckUp * E;
		const float Hz = 1.25f / Big, Ph = T - 0.55f * Big;
		const float K = DbEnv(Ph, 0.25f * Big, 0.8f * Big, 2.1f * Big) * Str * D->Tn(TEXT("threat_motion"),1.f);
		Q.ShakeYaw = 17.f * DbWave(Ph, Hz) * K;
		Q.ShakeRoll = 12.f * FMath::Sin(2.f * PI * Hz * Ph - 0.9f) * K;
		Q.ShakeBody = 1.6f * K;
		Q.Spread = .92f * E;
		Q.Jaw = D->Tn(TEXT("threat_gape"),bBite ? 0.45f : 0.12f) * E;
		Q.TailRaise = 1.f * E;
		Q.TailSwish = 0.8f * E;
		Q.HeadHz = 2.f / Big;
		if ((T >= 0.35f * Big && T - Dt < 0.35f * Big) || (T >= 1.9f * Big && T - Dt < 1.9f * Big)) Ev.bSnort = true;
		if (T > Len) bDone = true;
		break;
	}

	case EDinoAct::PawGround:
	{
		const float Cyc = 1.15f * Big;
		const int32 Leg = F.FrontSupport > 0.5f ? (ActGoal > 0.f ? 2 : 3) : (ActGoal > 0.f ? 0 : 1);
		const float Start = 0.55f * Big, End = Start + 3.f * Cyc;
		Q.HeadPitch = -15.f * DbEnv(T, 0.5f, 0.6f, End + 0.7f);
		Q.NeckPitch = -0.30f * D->NeckUp * DbEnv(T, 0.5f, 0.6f, End + 0.7f);
		Q.ForeDrop = 0.03f;
		Q.TailRaise = 0.8f;
		if (T > Start * 0.6f && T < End && !bMoving)
		{
			HeldLeg = Leg;
			const float U = FMath::Fmod(FMath::Max(0.f, T - Start), Cyc) / Cyc;
			const float L = LegLen(Leg);
			// Reach forward in the air, strike, rake back along the ground, fold up.
			const float X = U < 0.42f ? FMath::Lerp(-0.10f, 0.17f, DbSm(0.f, 0.42f, U)) : FMath::Lerp(0.17f, -0.20f, DbSm(0.42f, 0.80f, U)) + 0.10f * DbSm(0.80f, 1.f, U);
			const float Zh = U < 0.42f ? 0.13f * FMath::Sin(PI * FMath::Pow(U / 0.42f, 0.8f)) + 0.02f : U < 0.80f ? 0.004f : 0.02f + 0.06f * DbSm(0.80f, 1.f, U);
			const FVector2D N = Neutral(Leg, P, F.Yaw, 0.95f);
			const float Yr = FMath::DegreesToRadians(F.Yaw);
			const FVector2D H2 = N + FVector2D(FMath::Cos(Yr), FMath::Sin(Yr)) * (X * L);
			F.Leg[Leg].HeldPos = FVector(H2.X, H2.Y, Ground.Height(H2.X, H2.Y) + Zh * L);
			if (U > 0.45f && U < 0.78f && T > Start) { Ev.bRake = true; Q.ShiftX = -0.02f * D->HipH; }
			ActSub = 1.f;
		}
		else HeldLeg = -1;
		if (T > End + 0.7f * Big) bDone = true;
		break;
	}

	case EDinoAct::Attack:
	{
		const float Len = D->AttackSeconds * FMath::Max(0.8f, Big), U = T / Len;
		const float Yr = F.Yaw;
		float Ty = 0.f;
		if (!Cmd.ActTarget.IsZero())
		{
			const FVector To = Cmd.ActTarget - F.Pos;
			Ty = FMath::Clamp(FMath::FindDeltaAngleDegrees(Yr, (float)FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X))), -D->NeckYaw, D->NeckYaw);
		}
		const float Wind = DbSm(0.f, 0.22f, U) * (1.f - DbSm(0.34f, 0.46f, U)), Hit = DbSm(0.36f, 0.52f, U) * (1.f - DbSm(0.62f, 0.95f, U));
		Q.HeadHz = 4.2f / Big;
		const float StrikeU = D->Tn(TEXT("strike_at"), 0.50f);
		if (U >= StrikeU && U - Dt / Len < StrikeU) State.bStrikeFrame = true;
		if (D->Attack == TEXT("bite"))
		{
			Q.Spread = .87f * Wind + .63f * Hit;
			Q.NeckPitch += (0.55f * Wind - 0.05f * Hit) * D->NeckUp;
			Q.NeckYaw += Ty * (0.3f * Wind + 0.7f * Hit);
			Q.HeadYaw += Ty * (0.4f * Wind + 1.0f * Hit);
			Q.HeadPitch = -6.f * Hit;
			if (Hit > 0.f && !Cmd.ActTarget.IsZero()) { Q.MuzzleW = Hit; Q.MuzzleZ = (float)Cmd.ActTarget.Z; }
			Q.Jaw = DbSm(0.12f, 0.30f, U) * (1.f - DbSm(0.47f, 0.53f, U));
			Q.ShiftX = (-0.08f * Wind + 0.16f * Hit) * D->HipH;
			Q.TrunkPitch += -9.f * Hit + 5.f * Wind;
			Q.ShakeYaw = U > 0.55f ? 11.f * DbWave(T, 2.4f / Big) * DbEnv(U - 0.55f, 0.05f, 0.15f, 0.35f) : 0.f;
			Q.TailRaise = 0.5f + 0.5f * Hit;
		}
		else if (D->Attack == TEXT("club"))
		{
			// The danger is behind. The club is drawn far to one side, held for a moment, thrown through the
			// line of the target by the hips and runs out on the other side before the tail comes back.
			float Tr = 0.f;
			if (!Cmd.ActTarget.IsZero())
			{
				const FVector To = Cmd.ActTarget - F.Pos;
				Tr = FMath::Clamp(FMath::FindDeltaAngleDegrees(Yr + 180.f, (float)FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X))), -55.f, 55.f);
			}
			const float Side = FMath::Abs(Tr) > 12.f ? (Tr > 0.f ? -1.f : 1.f) : ActGoal > 0.f ? 1.f : -1.f;
			const float Draw = Tr * 0.5f + 98.f * Side, Out = Tr * 1.3f - 88.f * Side;
			const float A0 = DbSm(0.f, 0.25f, U), A1 = DbSm(0.36f, 0.47f, U), A2 = DbSm(0.64f, 1.f, U);
			Q.TailYaw = Draw * A0 + (Out - Draw) * A1 - Out * A2;
			Q.TailSnap = 0.45f * DbSm(0.f, 0.08f, U) * (1.f - DbSm(0.75f, 0.95f, U)) + 0.55f * DbSm(0.32f, 0.37f, U) * (1.f - DbSm(0.60f, 0.72f, U));
			Q.TrunkYaw = -0.11f * Q.TailYaw;
			Q.TrunkRoll += 0.03f * Q.TailYaw;
			Q.TailRaise = 0.15f + 0.20f * A0 * (1.f - A1);
			Q.HindDrop += 0.05f * A0 * (1.f - A2);
			Q.ForeDrop += 0.10f * A0 * (1.f - A2);
			Q.ShiftY += 0.045f * D->HipH * Side * (A0 - 2.f * A1 + A2);
			Q.HeadYaw += 0.14f * Q.TailYaw;
			Q.Breath = U < 0.3f ? 1.6f : 0.4f;
			if (U >= 0.33f && U - Dt / Len < 0.33f) Ev.bSnort = true;
		}
		else if (D->Attack == TEXT("butt"))
		{
			Q.NeckPitch = (0.35f * Wind - 0.75f * Hit) * D->NeckUp;
			Q.HeadPitch = -20.f * Wind - 48.f * Hit;
			Q.ShiftX = (-0.10f * Wind + 0.18f * Hit) * D->HipH;
			Q.TrunkPitch += -8.f * Hit;
		}
		else if (D->Attack == TEXT("kick"))
		{
			const int32 Leg = ActGoal > 0.f ? 0 : 1;
			if (U > 0.10f && U < 0.72f && !bMoving)
			{
				HeldLeg = Leg;
				const float L = LegLen(Leg), Yk = FMath::DegreesToRadians(F.Yaw);
				const FVector2D H2 = Neutral(Leg, P, F.Yaw, 0.7f) + FVector2D(FMath::Cos(Yk), FMath::Sin(Yk)) * (L * (0.05f * Wind + 0.62f * Hit));
				F.Leg[Leg].HeldPos = FVector(H2.X, H2.Y, Ground.Height(H2.X, H2.Y) + L * (0.20f * Wind + 0.42f * Hit + 0.08f));
			}
			else HeldLeg = -1;
			Q.TrunkPitch += 12.f * (Wind + Hit);
			Q.TailRaise = -0.3f;
		}
		else
		{
			// Gore: horns down and level, weight back, then the whole front of the body throws them up.
			const float Tw = ActGoal > 0.f ? 1.f : -1.f;
			Q.NeckPitch = (-0.95f * Wind + 0.85f * Hit) * D->NeckUp;
			Q.HeadPitch = -30.f * Wind + 26.f * Hit;
			Q.HeadRoll = Tw * (-9.f * Wind + 19.f * Hit);
			Q.NeckYaw += Ty * 0.6f * (Wind + Hit) + Tw * (-10.f * Wind + 14.f * Hit);
			Q.HeadYaw += Ty * (Wind + Hit) + Tw * (-14.f * Wind + 22.f * Hit);
			Q.ForeDrop = 0.13f * Wind;
			Q.ShiftX = (-0.06f * Wind + 0.15f * Hit) * D->HipH;
			Q.TrunkPitch += 3.5f * Hit;
			Q.TailRaise = 0.9f;
			if (T < 0.1f && T - Dt <= 0.f) Ev.bSnort = true;
		}
		if (U >= 1.f) bDone = true;
		break;
	}

	case EDinoAct::Shake:
	{
		const float Len = 2.0f * Big, E = DbEnv(T, 0.3f * Big, 0.8f * Big, Len);
		Q.ShakeRoll = 15.f * E * DbWave(T, 2.7f / Big);
		Q.ShakeYaw = 5.f * E * FMath::Sin(2.f * PI * 2.7f / Big * T - 1.2f);
		Q.ShakeBody = 5.0f * E;
		Q.NeckPitch = -0.2f * D->NeckUp * E;
		if (T > Len) bDone = true;
		break;
	}

	case EDinoAct::Scratch:
	{
		// Rubs the cheek along the foreleg or, on two legs, on the raised toes.
		const float Len = 4.5f * Big, E = DbEnv(T, 0.9f * Big, 0.9f * Big, Len), Side = ActGoal > 0.f ? 1.f : -1.f;
		if (D->Tn(TEXT("preen"), 0.f) > 0.f)
		{
			// The long neck lays the beak on the back or into the flank and combs the down with small nibbles from the root outward.
			const float Lp = 6.5f * Big, Ep = DbEnv(T, 1.1f * Big, 1.0f * Big, Lp), Along = DbSm(0.8f, 5.6f, T / Big), Low = FMath::Abs(ActGoal);
			const float Nib = DbWave(T, 3.1f / Big), Pull = FMath::Frac(T * 0.55f / Big);
			Q.NeckYaw = Side * Ep * D->NeckYaw * FMath::Lerp(1.f, 0.86f, Along);
			Q.HeadYaw = Side * Ep * (D->NeckYaw + D->HeadYaw * 0.92f);
			Q.NeckPitch = Ep * FMath::Lerp(-46.f, -88.f, Low) - 6.f * Ep * Pull;
			Q.HeadPitch = Ep * (FMath::Lerp(-34.f, -58.f, Low) + 9.f * Pull + 2.2f * Nib);
			Q.HeadRoll = Side * Ep * (14.f + 5.f * DbWave(T, 0.27f / Big));
			Q.Jaw = Ep * 0.16f * FMath::Square(Nib) * (Pull < 0.75f ? 1.f : 0.f);
			Q.TrunkYaw = 5.f * Side * Ep;
			Q.HeadHz = 3.4f / Big;
			if (T > Lp) bDone = true;
			break;
		}
		Q.NeckYaw = 0.75f * D->NeckYaw * Side * E;
		Q.HeadYaw = (0.75f * D->NeckYaw + D->HeadYaw) * Side * E;
		Q.NeckPitch = 0.55f * D->NeckDown * E;
		Q.HeadPitch = -24.f * E + 7.f * DbWave(T, 1.35f / Big) * E;
		Q.HeadRoll = 15.f * Side * E;
		Q.ForeDrop = 0.05f * E;
		if (T > Len) bDone = true;
		break;
	}

	case EDinoAct::LieDown:
	case EDinoAct::Sleep:
		if (LieT >= 1.f) bDone = true;
		if (Act == EDinoAct::Sleep && LieT > 0.7f)
		{
			Q.MuzzleW = DbSm(0.f, 2.f, T - 3.f * Big);
			Q.MuzzleZ = Ground.Height(Head.X, Head.Y) + 0.05f * D->HipH * S;
			Q.HeadPitch = -8.f * Q.MuzzleW;
			Q.Blink = DbSm(0.f, 1.5f, T - 3.f * Big);
			Q.TailSwish = 0.f;
		}
		break;

	case EDinoAct::GetUp:
		if (LieT <= 0.f) bDone = true;
		Q.NeckPitch += 0.4f * D->NeckUp * FMath::Sin(PI * LieT);
		break;

	case EDinoAct::Flinch:
	{
		const float E = FMath::Exp(-T * 3.6f / Big) * DbSm(0.f, 0.06f, T);
		float Side = ActGoal > 0.f ? 1.f : -1.f;
		if (!Cmd.ActTarget.IsZero()) Side = FMath::FindDeltaAngleDegrees(F.Yaw, (float)FMath::RadiansToDegrees(FMath::Atan2(Cmd.ActTarget.Y - F.Pos.Y, Cmd.ActTarget.X - F.Pos.X))) > 0.f ? -1.f : 1.f;
		Q.ForeDrop = 0.13f * E * Str;
		Q.HindDrop = 0.10f * E * Str;
		Q.NeckYaw += 24.f * Side * E;
		Q.HeadYaw += 30.f * Side * E;
		Q.HeadPitch = -14.f * E;
		Q.NeckPitch = 0.5f * D->NeckUp * E;
		Q.TrunkRoll = 5.f * Side * E;
		Q.HeadHz = 4.f / Big;
		Q.Blink = T < 0.25f ? 1.f : 0.f;
		Q.TailRaise = 1.f;
		if (T > 0.9f * Big) bDone = true;
		break;
	}

	case EDinoAct::Stumble:
	{
		const float Len = 1.25f * Big, U = DbSat(T / Len), E = FMath::Sin(PI * FMath::Pow(U, 0.65f));
		Q.ForeDrop = 0.24f * E;
		Q.HindDrop = 0.05f * E;
		Q.NeckPitch = -0.6f * D->NeckUp * E + 0.8f * D->NeckUp * FMath::Sin(PI * DbSat(U * 2.f - 1.f));
		Q.HeadPitch = -12.f * E;
		Q.TrunkRoll = 6.f * ActGoal * E;
		Q.HeadHz = 3.f / Big;
		if (U >= 1.f) bDone = true;
		break;
	}
	default: bDone = true; break;
	}

	if (LieT > 0.f)
	{
		// The front folds first, the hips follow; getting up goes the other way round.
		Q.Down = LieT;
		Q.HindDrop = Q.ForeDrop = 0.f;
		const float Lead = bWantLie ? 1.f : -1.f;
		Q.TrunkPitch += -9.f * Lead * FMath::Sin(PI * LieT);
	}
	if (HeldLeg >= 0)
	{
		FDinoLegState& L = F.Leg[HeldLeg];
		if (!L.bHeld && (L.bSwing || MayLift(HeldLeg, true)))
		{
			L.bHeld = true;
			L.bSwing = false;
			Ev.bLift[HeldLeg] = true;
			if (Act == EDinoAct::Alert)
			{
				const float Yr = FMath::DegreesToRadians(F.Yaw), Ln = LegLen(HeldLeg);
				const FVector2D N = Neutral(HeldLeg, P, F.Yaw, 1.f) + FVector2D(FMath::Cos(Yr), FMath::Sin(Yr)) * (0.02 * Ln);
				L.HeldPos = FVector(N.X, N.Y, Ground.Height(N.X, N.Y) + 0.10f * Ln);
			}
		}
	}
	// A painful foreleg is relieved by throwing the head up while it carries the body.
	const float Nod = (F.Leg[2].Pain * F.Leg[2].Load + F.Leg[3].Pain * F.Leg[3].Load) * DbSat(F.SpeedRel * 2.f);
	Q.NeckPitch += 0.35f * D->NeckUp * Nod;
	Q.HindDrop += 0.05f * (F.Leg[0].Pain * F.Leg[0].Load + F.Leg[1].Pain * F.Leg[1].Load);
	Q.ForeDrop += 0.04f * (F.Leg[2].Pain * F.Leg[2].Load + F.Leg[3].Pain * F.Leg[3].Load);
	if (Weakness > 0.f)
	{
		Q.NeckPitch -= 16.f * Weakness;
		Q.HeadPitch -= 7.f * Weakness;
		Q.TailRaise *= 1.f - Weakness;
		Q.TrunkRoll += 2.5f * Weakness * DbWave((float)F.Time, 0.45f / Big);
		Q.Jaw = FMath::Max(Q.Jaw, D->Tn(TEXT("distress_gape"),.18f) * Weakness * (0.6f + 0.4f * FMath::Sin((float)F.BreathPhase * 2.f * PI)));
	}
	if (CollapseLen > 0.f)
	{
		// Legs give way one after another; momentum goes on.
		const float U = DbSat(CollapseT / CollapseLen), E = U * U;
		const bool bFrontFirst = CollapseLeg >= 2;
		const float Side = CollapseLeg < 0 ? (ActGoal > 0 ? 1.f : -1.f) : (CollapseLeg & 1) ? 1.f : -1.f;
		Q.ForeDrop += (bFrontFirst ? 0.46f : 0.26f) * E;
		Q.HindDrop += (bFrontFirst ? 0.20f : 0.42f) * E;
		Q.TrunkRoll += -Side * 13.f * E;
		Q.NeckPitch += -26.f * E;
		Q.HeadPitch += -14.f * U;
		Q.HeadRoll += -Side * 10.f * E;
		Q.TailRaise = -0.6f * U;
		F.Gone = E;
	}
	else F.Gone = 0.f;

	State.Act = Act;
	State.ActTime = ActT;
	State.bActDone = bDone;
	F.Want = Q;
}
