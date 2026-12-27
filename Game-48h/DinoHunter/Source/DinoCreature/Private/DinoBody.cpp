// Gait clock, footfalls, balance. See the comment in DinoBody.h. Units: cm, degrees, seconds; speeds of the gait table in m/s.
#include "DinoBody.h"
#include "DinoBodyMath.h"
#include "DinoWorldMap.h"

namespace
{
	// Exact solution of a critically damped spring: the result does not depend on the time step while the target rests.
	void DbCrit(float& X, float& V, float Target, float Hz, float H)
	{
		const float W = 2.f * PI * Hz, D = X - Target, T = (V + W * D) * H, E = FMath::Exp(-W * H);
		X = Target + (D + T) * E;
		V = (V - W * T) * E;
	}
	FVector2D DbDir2(float YawDeg) { float S, C; FMath::SinCos(&S, &C, FMath::DegreesToRadians(YawDeg)); return FVector2D(C, S); }
	FVector2D DbRot2(const FVector2D& P, float YawDeg) { const FVector2D D = DbDir2(YawDeg); return FVector2D(P.X * D.X - P.Y * D.Y, P.X * D.Y + P.Y * D.X); }
	float DbFrac01(double X) { return (float)(X - FMath::FloorToDouble(X)); }
	float DbSmooth(float A, float B, float X) { return FMath::SmoothStep(A, B, X); }
}

// ---------------------------------------------------------------------------------------------------------------- ground

float FDinoGroundProbe::Height(double X, double Y) const
{
	const double DX = X - Origin.X, DY = Y - Origin.Y;
	switch (Mode)
	{
	case EMode::Map: return FDinoWorldMap::Get().Ground(X, Y, bIce);
	case EMode::Slope: return (float)(Origin.Z + DX * FMath::Tan(FMath::DegreesToRadians(Param)));
	case EMode::Ditch: return (float)(Origin.Z - Param * FMath::SmoothStep(0.0, 1.0, 1.0 - FMath::Abs(DX - 1200.0) / 500.0));
	case EMode::Water: return (float)(Origin.Z - Param * FMath::SmoothStep(0.0, 1.0, (DX - 300.0) / 700.0));
	case EMode::Bumps: return (float)(Origin.Z + Param * (FMath::Sin(DX * 0.011) * FMath::Cos(DY * 0.013) + 0.5 * FMath::Sin(DX * 0.031 + 1.0) * FMath::Sin(DY * 0.027)));
	default: return (float)Origin.Z;
	}
}
float FDinoGroundProbe::Water(double X, double Y) const
{
	if (Mode == EMode::Map) return bIce ? -UE_BIG_NUMBER : FDinoWorldMap::Get().Water(X, Y);
	return Mode == EMode::Water ? (float)Origin.Z - 8.f : -UE_BIG_NUMBER;
}
EDinoSurface FDinoGroundProbe::Surface(double X, double Y) const
{
	if (Mode == EMode::Map)
	{
		if (bIce && FDinoWorldMap::Get().WaterDepth(X, Y) > 2.f) return EDinoSurface::Ice;
		return FDinoWorldMap::Get().Surface(X, Y);
	}
	const float D = Depth(X, Y);
	return D > 80.f ? EDinoSurface::DeepWater : D > 4.f ? EDinoSurface::ShallowWater : EDinoSurface::Grass;
}
FVector FDinoGroundProbe::Normal(double X, double Y, float S) const
{
	return FVector(Height(X - S, Y) - Height(X + S, Y), Height(X, Y - S) - Height(X, Y + S), 2.f * S).GetSafeNormal();
}

// ---------------------------------------------------------------------------------------------------------------- set-up

void FDinoBody::Init(const FDinoSpeciesData* InData, const FVector& Pos, float YawDeg, float Scale, int32 Seed)
{
	D = InData;
	Rng.Initialize(Seed * 7919 + 13);
	F = FDinoBodyFrame();
	F.Scale = Scale;
	F.BreathPhase = Rng.FRand();
	F.Phase = 100.0 + Rng.FRand();
	F.FrontSupport = D->bBiped ? 0.f : 1.f;
	NextIdle = Rng.FRandRange(3.f, 12.f);
	SwishT = Rng.FRandRange(1.f, 5.f);
	Teleport(Pos, YawDeg);
}

FVector2D FDinoBody::PivotToPelvis(const FVector2D& InP, float YawDeg) const { return InP - DbDir2(YawDeg) * (D->Pivot * D->TrunkL * F.Scale); }
float FDinoBody::LegLen(int32 i) const { const FDinoLegRig& L = D->Leg[i]; return (L.La + L.Lb + L.Lc + (L.bTwo ? L.SoleZ : 0.f)) * F.Scale; }

FVector2D FDinoBody::Neutral(int32 i, const FVector2D& InP, float YawDeg, float Width) const
{
	const FDinoLegRig &L = D->Leg[i], &O = D->Leg[i ^ 1];
	// The left and right feet of the reference pose may stand unevenly: use their mean.
	double X = 0.5 * (L.Foot.X + O.Foot.X);
	double Y = L.Side * 0.5 * (FMath::Abs(L.Foot.Y) + FMath::Abs(O.Foot.Y)) * Width;
	const float Lie = F.Want.Down;
	if (Lie > 0.f)
	{
		X += Lie * (L.bFront ? 0.30 : 0.16) * (L.La + L.Lb);
		Y *= 1.0 + Lie * (L.bFront ? 0.15 : 0.35);
	}
	return PivotToPelvis(InP, YawDeg) + DbRot2(FVector2D(X, Y) * F.Scale, YawDeg);
}

void FDinoBody::Teleport(const FVector& Pos, float YawDeg)
{
	P = FVector2D(Pos.X, Pos.Y) + DbDir2(YawDeg) * (D->Pivot * D->TrunkL * F.Scale);
	F.Yaw = YawDeg;
	V = A = FVector2D::ZeroVector;
	W = WA = GaitV = 0.f;
	bMoving = false;
	Idle = 10.f;
	F.SpeedRel = 0.f;
	F.FrontSupport = D->bBiped ? 0.f : 1.f;
	F.Gait = D->Gait(0.f);
	for (int32 i = 0; i < 4; ++i)
	{
		if (!D->Leg[i].bValid) continue;
		FDinoLegState& L = F.Leg[i];
		const float Pain = L.Pain;
		L = FDinoLegState();
		L.Pain = Pain;
		// Animals never stand square: small offsets, different for each one.
		const FVector2D N = Neutral(i, P, YawDeg, 1.f) + DbRot2(FVector2D(Rng.FRandRange(-0.07f, 0.07f), Rng.FRandRange(-0.02f, 0.02f)) * LegLen(i), YawDeg);
		L.Pos = L.Target = L.From = L.PlantPos = FVector(N.X, N.Y, Ground.Height(N.X, N.Y));
		L.Yaw = L.TargetYaw = L.FromYaw = YawDeg;
		L.N = L.TargetN = L.FromN = Ground.Normal(N.X, N.Y, 0.12f * D->HipH * F.Scale);
	}
	auto Mid = [&](int32 a) { return (float)(F.Leg[a].Pos.Z + F.Leg[a + 1].Pos.Z) * 0.5f; };
	F.HindZ = Mid(0);
	F.ForeZ = D->HasFront() && !D->bBiped ? Mid(2) : F.HindZ;
	HindV = ForeV = HindBV = ForeBV = HRV = FRV = SHV = SFV = 0.f;
	const FVector2D Pe = PivotToPelvis(P, YawDeg);
	F.Pos = FVector(Pe.X, Pe.Y, F.HindZ);
	F.bTeleport = true;
	State.Pos = F.Pos;
	State.YawDeg = F.Yaw;
	MuzzleWorld = F.Pos + FVector(DbDir2(YawDeg) * D->Muzzle.X * F.Scale, D->Muzzle.Z * F.Scale);
}

void FDinoBody::BeginCollapse(float Seconds, int32 WeakLeg) { CollapseLen = FMath::Max(Seconds, 0.05f); CollapseT = 0.f; CollapseLeg = WeakLeg; }

// ---------------------------------------------------------------------------------------------------------------- step

void FDinoBody::Step(float Dt, const FDinoMotionCommand& Cmd, TConstArrayView<FDinoObstacle> Obstacles)
{
	if (!D || Dt <= 0.f) return;
	State.Footfalls.Reset();
	State.bStrikeFrame = false;
	State.bBlocked = false;
	Ev = {};
	F.Dt = Dt;
	F.Kick = PendingKick;
	PendingKick = FVector::ZeroVector;
	StepAct(Dt, Cmd);
	const int32 N = FMath::Clamp(FMath::CeilToInt(Dt * 120.f - 0.01f), 1, 24);
	for (int32 i = 0; i < N; ++i) Sub(Dt / N, Cmd, Obstacles);

	const FVector2D Pe = PivotToPelvis(P, F.Yaw);
	F.Pos = FVector(Pe.X, Pe.Y, F.HindZ);
	F.Vel = FVector(V, 0.0);
	F.Acc = FVector(A, 0.0);
	F.YawRate = W;
	F.Time += Dt;
	F.LookAt = Cmd.LookAt;
	F.LookW = Cmd.LookWeight;
	F.Ground = Ground;
	F.Tension = FMath::FInterpTo(F.Tension, DbSat(Cmd.Tension), Dt, 1.5f);
	const float Rel = GaitV / FMath::Max(D->RunSpeed, 0.1f);
	F.Exertion = FMath::FInterpTo(F.Exertion, DbSat(Rel * 1.1f + Weakness * 0.5f), Dt, Rel > F.Exertion ? 0.12f : 0.04f);
	const float Rate = D->BreathPerMin / 60.f / FMath::Sqrt(F.Scale) * (1.f + 2.8f * F.Exertion + 0.7f * F.Tension + 0.8f * Weakness) * (Act == EDinoAct::Sleep ? 0.6f : 1.f);
	F.BreathPhase += Rate * Dt * FMath::Max(0.05f, F.Want.Breath);
	F.SpeedRel = GaitV < D->WalkSpeed ? GaitV / D->WalkSpeed : 1.f + FMath::Min(1.5f, (GaitV - D->WalkSpeed) / FMath::Max(0.1f, D->RunSpeed - D->WalkSpeed));

	State.Pos = F.Pos;
	State.YawDeg = FRotator::NormalizeAxis(F.Yaw);
	State.Velocity = F.Vel;
	State.SpeedMS = (float)V.Size() / 100.f;
	State.bDown = LieT > 0.5f || CollapseLen > 0.f;
}

void FDinoBody::Sub(float H, const FDinoMotionCommand& Cmd, TConstArrayView<FDinoObstacle> Obs)
{
	if (CollapseLen > 0.f) CollapseT += H;
	StepMotion(H, Cmd, Obs);
	StepLegs(H, Cmd);
	StepSupport(H);
}

void FDinoBody::StepMotion(float H, const FDinoMotionCommand& Cmd, TConstArrayView<FDinoObstacle> Obs)
{
	const float S = F.Scale, RS = FMath::Sqrt(S), Urg = DbSat(Cmd.Urgency);
	const float Hip = D->HipH * S;
	float PainMax = 0.f;
	for (const FDinoLegState& L : F.Leg) PainMax = FMath::Max(PainMax, L.Pain);

	const bool bStuck = LieT > 0.01f || F.Want.Rear > 0.3f || CollapseLen > 0.f || Act == EDinoAct::PawGround || Act == EDinoAct::Drink || Act == EDinoAct::Scratch || Act == EDinoAct::Shake;
	FVector2D Dir(Cmd.MoveDir.X, Cmd.MoveDir.Y);
	const bool bDir = Dir.Normalize(1e-4);
	float Speed = bDir && !bStuck ? FMath::Clamp(Cmd.SpeedMS, 0.f, D->MaxSpeed * RS) : 0.f;
	Speed *= (1.f - 0.55f * PainMax) * (1.f - 0.4f * DbSat(Weakness));

	// Water and steep ground slow the animal down; too deep water stops it.
	const float Here = Ground.Depth(P.X, P.Y);
	if (Speed > 0.f)
	{
		Speed *= FMath::Lerp(1.f, 0.42f, DbSat(Here / (0.5f * Hip)));
		const FVector2D Q = P + Dir * (0.9f * D->TrunkL * S + 0.5f * V.Size());
		const float Ahead = Ground.Depth(Q.X, Q.Y);
		if (Ahead > D->WadeMax * Hip && Ahead > Here + 2.f) { Speed = 0.f; State.bBlocked = true; }
		const float Rise = (Ground.Height(P.X + Dir.X * 150.0, P.Y + Dir.Y * 150.0) - Ground.Height(P.X - Dir.X * 150.0, P.Y - Dir.Y * 150.0)) / 300.f;
		Speed *= 1.f - 0.55f * DbSat((FMath::Abs(Rise) - 0.12f) / 0.6f);
		if (Rise > 1.1f) { Speed = 0.f; State.bBlocked = true; }
	}

	const float WantYaw = Cmd.bFaceTarget ? Cmd.FaceYawDeg : Speed > 0.02f ? (float)FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X)) : F.Yaw;
	const float DYaw = bStuck ? 0.f : FMath::FindDeltaAngleDegrees(F.Yaw, WantYaw);
	const float Vn = (float)V.Size() / 100.f;
	const float Calm = 0.38f + 0.62f * Urg;
	float WMax = FMath::Lerp(D->TurnStand, D->TurnMove, DbSat(Vn / (D->WalkSpeed * RS))) * Calm / RS;
	WMax = FMath::Min(WMax, FMath::RadiansToDegrees(D->LatAccel / FMath::Max(Vn, 0.3f)));
	const float WAcc = WMax * 2.2f;
	float WantW = 0.f;
	if (FMath::Abs(DYaw) > (bMoving ? 0.3f : 6.f)) WantW = FMath::Sign(DYaw) * FMath::Min(WMax, 0.75f * FMath::Sqrt(2.f * WAcc * FMath::Abs(DYaw)));

	FVector2D WantV = FVector2D::ZeroVector;
	const FVector2D Fwd = DbDir2(F.Yaw), Right(-Fwd.Y, Fwd.X);
	if (Speed > 0.f)
	{
		if (Cmd.bFaceTarget && (FMath::Abs(Cmd.SidePressure) > .001f || FMath::Abs(FMath::FindDeltaAngleDegrees(WantYaw, (float)FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X)))) > 25.f))
		{
			// Side steps and backing are slow.
			const double Fx = FVector2D::DotProduct(Dir, Fwd), Fy = FVector2D::DotProduct(Dir, Right);
			const float Lim = D->WalkSpeed * RS * (float)(Fx > 0 ? FMath::Lerp(0.45, 1.0, Fx) : 0.45 - 0.05 * Fx);
			WantV = (Fwd * Fx + Right * Fy) * FMath::Min(Speed, Lim) * 100.f;
		}
		else WantV = Fwd * (Speed * 100.f * DbSat((FMath::Cos(FMath::DegreesToRadians(DYaw)) + 0.15f) / 0.95f));
	}
	bWantMove = WantV.SizeSquared() > 4.0 || FMath::Abs(WantW) > 1.f;

	// Before the first step the weight goes to the other feet.
	if (!bMoving && bWantMove)
	{
		if (Ready <= 0.f)
		{
			float Worst = 1e9f;
			const FVector2D To = WantV.GetSafeNormal();
			for (int32 i = 0; i < 4; ++i)
			{
				if (!D->Leg[i].bValid || (i >= 2 && F.FrontSupport < 0.5f)) continue;
				const FVector2D Off = FVector2D(F.Leg[i].Pos.X, F.Leg[i].Pos.Y) - Neutral(i, P, F.Yaw, 1.f);
				float Score = (float)FVector2D::DotProduct(Off, To) / LegLen(i) + (i >= 2 ? 0.05f : 0.f) + Rng.FRandRange(0.f, 0.06f);
				if (WantV.SizeSquared() < 4.0) Score = -(WantW * D->Leg[i].Side) * (i >= 2 ? 1.f : -1.f) * 0.01f + F.Leg[i].Pain;
				if (F.Leg[i].bHeld) Score = -10.f;
				if (Score < Worst) { Worst = Score; FirstLeg = i; }
			}
		}
		Ready += H / (D->Tn(TEXT("ready_sec"), 0.42f) * FMath::Sqrt(Hip / 230.f) * (1.f - 0.7f * Urg));
		if (Ready >= 1.f)
		{
			bMoving = true;
			Ready = 0.f;
			SinceStart = 0.f;
			const FDinoGaitKey G0 = D->Gait(0.f);
			F.Phase = FMath::FloorToDouble(F.Phase) + 1.0 + G0.Off[FirstLeg] + G0.Duty;
			for (int32 i = 0; i < 4; ++i) F.Leg[i].Cycle = FMath::FloorToInt32(F.Phase - G0.Off[i] - G0.Duty);
			F.Leg[FirstLeg].Cycle -= 1;
		}
		else { WantV = FVector2D::ZeroVector; WantW = 0.f; }
	}
	else if (!bWantMove) Ready = 0.f;

	// Heavy inertia: the acceleration itself needs time to build up.
	const float AMax = (V.SizeSquared() < WantV.SizeSquared() ? D->Accel : D->Decel) * 100.f * (0.16f + 0.84f * Urg);
	const FVector2D WantA = ((WantV - V) * D->Tn(TEXT("acc_gain"), 2.4f)).GetClampedToMaxSize(CollapseLen > 0.f ? 120.f : AMax);
	A += (WantA - A) * (1.f - FMath::Exp(-H / (D->Tn(TEXT("acc_lag"), 0.16f) * FMath::Sqrt(Hip / 230.f))));
	V += A * H;
	const float Turn = W * H;
	V = DbRot2(V, Turn);
	A = DbRot2(A, Turn);
	W += FMath::Clamp(WantW - W, -WAcc * H, WAcc * H);
	if (!bWantMove && V.SizeSquared() < 9.0 && A.SizeSquared() < 900.0) { V *= FMath::Exp(-12.f * H); A *= FMath::Exp(-12.f * H); if (V.SizeSquared() < 0.01) V = A = FVector2D::ZeroVector; }

	// The legs hold the body back: it never runs away from planted feet.
	for (int32 i = 0; i < 4; ++i)
	{
		const FDinoLegState& L = F.Leg[i];
		if (!D->Leg[i].bValid || L.bSwing || L.bHeld || (i >= 2 && F.FrontSupport < 0.5f)) continue;
		const FVector2D Off = Neutral(i, P, F.Yaw, 1.f) - FVector2D(L.Pos.X, L.Pos.Y);
		const float Dist = (float)Off.Size(), Max = 0.68f * LegLen(i);
		if (Dist < 0.88f * Max) continue;
		const FVector2D U = Off / Dist;
		const double Out = FVector2D::DotProduct(V, U);
		if (Out > 0) V -= U * Out * DbSat((Dist / Max - 0.88f) / 0.12f) * 0.5;
	}

	P += V * H;
	F.Yaw += W * H;

	// Solid things. The body is three discs in a row.
	const float R = D->BodyRadius * S;
	const FVector2D Fw = DbDir2(F.Yaw);
	const float Xs[3] = { (D->bBiped ? 0.f : -D->Pivot * D->TrunkL * S), (D->bBiped ? 0.5f : 1.f - D->Pivot) * D->TrunkL * S, (float)D->Muzzle.X * S * 0.85f - D->Pivot * D->TrunkL * S };
	const float Rs[3] = { R, R, R * 0.55f };
	for (const FDinoObstacle& O : Obs)
	{
		for (int32 k = 0; k < 3; ++k)
		{
			const FVector2D C = P + Fw * Xs[k], Dl = C - O.P;
			const double Dist = Dl.Size(), Min = O.R + Rs[k];
			if (Dist >= Min || Dist < 1e-3) continue;
			const FVector2D N = Dl / Dist;
			P += N * FMath::Min((Min - Dist) * 0.5, 250.0 * H);
			const double In = FVector2D::DotProduct(V, N);
			if (In < 0) { V -= N * In; if (In < -0.4 * FMath::Max(V.Size(), 10.0)) State.bBlocked = true; }
			// A shoulder that meets a trunk turns the body along it.
			W += FMath::Clamp((float)(FVector2D::CrossProduct(Fw * Xs[k], N)) * 0.02f, -20.f, 20.f) * H * 4.f;
		}
	}
}

// ---------------------------------------------------------------------------------------------------------------- feet

bool FDinoBody::MayLift(int32 i, bool bCorrection) const
{
	int32 Air = 0, Feet = 0;
	const bool bFront = F.FrontSupport > 0.5f;
	for (int32 k = 0; k < (bFront ? 4 : 2); ++k)
	{
		if (!D->Leg[k].bValid) continue;
		++Feet;
		if (k != i && (F.Leg[k].bSwing || F.Leg[k].bHeld)) ++Air;
	}
	if (bCorrection) return Air == 0;
	if (F.Leg[i].Since < 0.08f * FMath::Sqrt(LegLen(i) / 200.f)) return false;
	if (F.Gait.Duty <= 0.5f) return true;
	const FDinoLegState& O = F.Leg[i ^ 1];
	if (O.bSwing || O.bHeld) return false;
	return Feet <= 2 ? Air == 0 : Air <= 1;
}

void FDinoBody::Lift(int32 i, float Dur)
{
	FDinoLegState& L = F.Leg[i];
	const float Drift = (float)FVector::Dist(L.Pos, L.PlantPos);
	if (!L.bHeld) MaxSlide = FMath::Max(MaxSlide, Drift);
	L.bSwing = true;
	L.bHeld = false;
	L.S = 0.f;
	L.Dur = Dur;
	L.From = L.Pos;
	L.FromYaw = L.Yaw;
	L.FromN = L.N;
	L.Target = L.Pos;
	L.TargetYaw = L.Yaw;
	L.TargetN = L.N;
	L.Since = 0.f;
	L.Lift = F.Gait.Lift * F.Scale * (1.f - 0.3f * L.Pain);
	Ev.bLift[i] = true;
	PlanFoot(i, Dur);
}

void FDinoBody::PlanFoot(int32 i, float Left)
{
	FDinoLegState& L = F.Leg[i];
	const float Leg = LegLen(i), T = FMath::Min(Left, 1.2f), S = F.Scale;
	const FVector2D V1 = V + A * FMath::Min(T, 0.35f);
	const FVector2D P1 = P + (V + V1) * (0.5f * T);
	const float Y1 = F.Yaw + W * T;
	const FVector2D N = Neutral(i, P1, Y1, bMoving ? F.Gait.Width : 1.f);
	FVector2D Q = N;
	if (bMoving && FreqNow > 0.01f)
	{
		// Half of the coming stance lies in front of the hip.
		const FVector2D Rr = N - P1;
		const FVector2D Vf = V1 + FVector2D(-Rr.Y, Rr.X) * FMath::DegreesToRadians(W);
		FVector2D Stp = Vf * (0.5f * F.Gait.Duty / FreqNow);
		Stp = Stp.GetClampedToMaxSize((0.52f - 0.15f * L.Pain) * Leg);
		Q += Stp;
	}
	// Keep left and right apart and off steep spots.
	const FVector2D Right(-DbDir2(Y1).Y, DbDir2(Y1).X);
	const FDinoLegState& O = F.Leg[i ^ 1];
	const double Gap = FVector2D::DotProduct(Q - FVector2D(O.Pos.X, O.Pos.Y), Right) * D->Leg[i].Side;
	const double Along = FMath::Abs(FVector2D::DotProduct(Q - FVector2D(O.Pos.X, O.Pos.Y), DbDir2(Y1)));
	const double MinGap = 0.09 * Leg * FMath::Max(0.0, 1.0 - Along / (0.45 * Leg));
	if (Gap < MinGap) Q += Right * (D->Leg[i].Side * (MinGap - Gap));
	const float Pad = 0.12f * D->HipH * S;
	FVector Nrm = Ground.Normal(Q.X, Q.Y, Pad);
	if (Nrm.Z < 0.80)
	{
		for (const float K : { -0.10f, 0.10f, -0.2f })
		{
			const FVector2D Q2 = Q + DbDir2(Y1) * (K * Leg);
			const FVector N2 = Ground.Normal(Q2.X, Q2.Y, Pad);
			if (N2.Z > Nrm.Z + 0.04) { Nrm = N2; Q = Q2; }
		}
	}
	const float K = L.S <= 0.f ? 1.f : L.S > 0.72f ? 0.f : 0.18f;
	const FVector2D Old(L.Target.X, L.Target.Y), New = Old + (Q - Old) * K;
	if (K > 0.f)
	{
		L.Target = FVector(New.X, New.Y, Ground.Height(New.X, New.Y));
		L.TargetYaw = FMath::Lerp(L.TargetYaw, L.TargetYaw + FMath::FindDeltaAngleDegrees(L.TargetYaw, Y1), K);
		L.TargetN = Nrm;
		const float Dep = Ground.Depth(New.X, New.Y);
		const float Extra = Dep > 3.f ? FMath::Min(0.75f * Dep, 0.20f * Leg) : 0.f;
		L.Lift = FMath::Max(L.Lift, F.Gait.Lift * S * (1.f - 0.3f * L.Pain) + Extra);
	}
}

void FDinoBody::Land(int32 i)
{
	FDinoLegState& L = F.Leg[i];
	L.bSwing = false;
	L.S = 1.f;
	L.LiftVelocity = FVector::ZeroVector;
	L.Pos = L.PlantPos = FVector(L.Target.X, L.Target.Y, Ground.Height(L.Target.X, L.Target.Y));
	L.Yaw = L.TargetYaw;
	L.N = L.TargetN;
	L.Peel = 0.f;
	L.Since = 0.f;
	++StepsTaken;
	FDinoFootfall E;
	E.Leg = i;
	E.Pos = L.Pos;
	E.YawDeg = L.Yaw;
	E.Impact = FMath::Clamp(0.55f + 0.45f * GaitV / FMath::Max(D->WalkSpeed, 0.1f), 0.5f, 3.f);
	E.Surface = Ground.Surface(L.Pos.X, L.Pos.Y);
	L.Pulse = E.Impact;
	State.Footfalls.Add(E);
}

void FDinoBody::StepLegs(float H, const FDinoMotionCommand& Cmd)
{
	const float S = F.Scale, RS = FMath::Sqrt(S);
	const bool bChangesGait = D->BipedAbove > 0.f && !D->bBiped;
	if (bChangesGait)
	{
		// Transfer weight to the hind feet before the arms swing free. Keep the
		// same hand targets across the whole transition, including a false start.
		const float Prev = F.FrontSupport;
		const bool bRear = F.Want.Rear > 0.015f;
		const bool bRun = GaitV > D->BipedAbove * (Prev > 0.5f ? 1.f : 0.82f);
		// Once a running animal starts to fall it cannot put weight back on its
		// hands. Let physics take over the free forelimbs from the folded pose.
		const bool bFallingFree = CollapseLen > 0.f && Prev < 1.f;
		const float Target = bRun || bRear || bFallingFree ? 0.f : 1.f;
		const float Tu = FMath::Sqrt(D->HipH * S / 200.f);
		F.FrontSupport = FMath::FInterpConstantTo(Prev, Target, H, (bRun ? 1.65f : 1.28f) / Tu);
		for (int32 i = 2; i < 4; ++i)
		{
			FDinoLegState& L = F.Leg[i];
			if (F.FrontSupport < 1.f)
			{
				if (Prev == 1.f)
				{
					if (!L.bHeld && !L.bSwing) Ev.bLift[i] = true;
					L.ReleaseReach = L.bSwing ? (1.f - FMath::SmoothStep(.8f,1.f,L.S)) * FMath::SmoothStep(0.f,.25f,L.S) : 0.f;
					if (!L.bSwing) L.LiftVelocity = FVector::ZeroVector;
					L.Since = 0.f;
					L.bSwing = false;
					L.bHeld = true;
				}
				L.Since += H;
				const float TakeOff = DbSmooth(0.f, 0.17f * Tu, L.Since);
				const float Fold = DbSmooth(0.f, 0.8f, 1.f - F.FrontSupport);
				const FVector2D N = Neutral(i, P, F.Yaw, 0.86f);
				const FVector2D Aim = N + V * (0.09f * Tu);
				const double Z = Ground.Height(Aim.X, Aim.Y) + (0.095f + 0.27f * Fold) * LegLen(i);
				const float K = TakeOff * (1.f - FMath::Exp(-16.f * H / Tu));
				L.HeldPos = FVector(Aim.X, Aim.Y, Z);
				// A hand in mid-swing keeps its current velocity. The exact solution
				// for a critically damped spring avoids a stop when the other foot lifts.
				const double Rate = 21.0 / Tu;
				const double Decay = FMath::Exp(-Rate * H);
				const FVector Delta = L.Pos - L.HeldPos;
				const FVector C = L.LiftVelocity + Delta * Rate;
				L.Pos = L.HeldPos + (Delta + C * H) * Decay;
				L.LiftVelocity = (L.LiftVelocity - C * (Rate * H)) * Decay;
				L.N = FMath::Lerp(L.N, FVector::UpVector, double(K)).GetSafeNormal();
				L.Yaw += FMath::FindDeltaAngleDegrees(L.Yaw, F.Yaw) * K;
				L.Peel += (12.f * Fold - L.Peel) * K;
			}
			else if (Prev < 1.f)
			{
				// Set the hands down one at a time through the ordinary swing
				// planner. Only Land may start a new planted contact.
				L.Cycle = FMath::FloorToInt32(F.Phase - F.Gait.Off[i] - F.Gait.Duty);
				Lift(i, (i == 2 ? .30f : .45f) * Tu);
				L.Lift *= .35f;
			}
		}
	}
	const int32 Num = F.FrontSupport >= 1.f ? 4 : 2;

	// Turning on the spot moves the feet too.
	const float Reach = (float)FVector2D(D->TrunkL * FMath::Max(D->Pivot, 1.f - D->Pivot), D->Leg[0].Foot.Y).Size() * S;
	const float VLin = (float)V.Size() / 100.f, VTurn = FMath::DegreesToRadians(FMath::Abs(W)) * (D->bBiped ? 0.55f * D->HipH * S : Reach) / 100.f;
	const float VEff = (VLin + VTurn * FMath::Lerp(1.f, 0.35f, DbSat(VLin / (D->WalkSpeed * RS)))) / RS;
	GaitV += (VEff - GaitV) * (1.f - FMath::Exp(-H * 9.f / FMath::Sqrt(D->HipH * S / 100.f)));
	F.Gait = D->Gait(GaitV);
	const float StrideM = F.Gait.Stride * FMath::Lerp(0.55f, 1.f, DbSat(VLin / FMath::Max(VLin + VTurn, 0.01f)));
	const float Unit = FMath::Sqrt(D->HipH * S / 230.f);
	const float Depth = Ground.Depth(P.X, P.Y);
	if (Depth > 5.f) F.Gait.Duty = FMath::Min(0.78f, F.Gait.Duty + 0.05f * DbSat(Depth / (0.3f * D->HipH * S)));
	FreqNow = bMoving ? FMath::Max(VEff / (StrideM * RS), D->Tn(TEXT("min_freq"), 0.34f) / Unit) * (1.f + 0.4f * FMath::Max(0.f, 1.f - SinceStart)) : 0.f;      // short quick steps until it is under way
	F.Freq = FreqNow;

	bool bAnySwing = false;
	for (int32 i = 0; i < Num; ++i) bAnySwing |= F.Leg[i].bSwing;
	if (bMoving)
	{
		F.Phase += FreqNow * H;
		SinceStart += FreqNow * H;
		Idle = 0.f;
		if (!bWantMove && V.SizeSquared() < 16.0 && FMath::Abs(W) < 1.5f) { bMoving = false; }
	}
	else Idle += H;

	float PainAll = 0.f;
	for (int32 i = 0; i < Num; ++i) PainAll = FMath::Max(PainAll, F.Leg[i].Pain);
	for (int32 i = 0; i < Num; ++i)
	{
		FDinoLegState& L = F.Leg[i];
		if (!D->Leg[i].bValid) continue;
		const float Leg = LegLen(i), Tu = FMath::Sqrt(Leg / 200.f), TMin = D->Tn(TEXT("swing_min"), 0.26f) * Tu, TMax = D->Tn(TEXT("swing_max"), 0.95f) * Tu;
		const float Duty = FMath::Clamp(F.Gait.Duty - 0.17f * L.Pain + 0.05f * (PainAll - L.Pain), 0.3f, 0.86f);
		const float Ph = DbFrac01(F.Phase - F.Gait.Off[i]);
		L.Since += H;
		if (L.bHeld)
		{
			const float K = 1.f - FMath::Exp(-H * 9.f / Tu);
			L.Pos += (L.HeldPos - L.Pos) * K;
			L.Peel += (18.f - L.Peel) * K;
			L.Yaw += FMath::FindDeltaAngleDegrees(L.Yaw, F.Yaw) * K;
			if (HeldLeg != i && !L.bSwing) { Lift(i, 0.5f * Tu); L.Lift *= 0.5f; }
			if (L.bHeld) continue;
		}
		if (!L.bSwing)
		{
			const int32 C = FMath::FloorToInt32(F.Phase - F.Gait.Off[i] - Duty);
			if (bMoving)
			{
				const FVector2D N = Neutral(i, P, F.Yaw, F.Gait.Width);
				const float Far = (float)FVector2D::Distance(N, FVector2D(L.Pos.X, L.Pos.Y)) / Leg;
				if (C > L.Cycle && MayLift(i, false)) { L.Cycle = C; Lift(i, FMath::Clamp((1.f - Duty) / FreqNow, TMin, TMax)); }
				else if (Far > 0.58f && MayLift(i, false)) { L.Cycle = FMath::Max(FMath::FloorToInt32(F.Phase - F.Gait.Off[i] - Duty + 0.5), L.Cycle); Lift(i, FMath::Clamp((1.f - Duty) / FreqNow * 0.7f, TMin, TMax)); }
			}
			else if (Idle > 0.12f * Tu && !bAnySwing && CollapseLen <= 0.f)
			{
				// Tidy the stance after a stop, or when the weight moves.
				const FVector2D N = Neutral(i, P, F.Yaw, 1.f);
				const float Far = (float)FVector2D::Distance(N, FVector2D(L.Pos.X, L.Pos.Y)) / Leg;
				const float Turned = FMath::Abs(FMath::FindDeltaAngleDegrees(L.Yaw, F.Yaw));
				const float Tol = (D->bBiped ? 0.10f : 0.15f) * (Idle > 4.f ? 0.8f : 1.f);
				if ((Far > Tol || Turned > 24.f) && MayLift(i, true) && (Idle > 0.5f || Far > 0.22f || D->bBiped))
				{
					Lift(i, 0.62f * Tu);
					bAnySwing = true;
				}
			}
			if (!L.bSwing) continue;
		}
		// Swing: stay in step with the clock, but never faster or slower than the leg can move.
		float Left = (1.f - L.S) * L.Dur;
		if (bMoving && FreqNow > 0.f && Ph >= Duty * 0.9f) Left = (1.f - Ph) / FreqNow;
		Left = FMath::Clamp(Left, (1.f - L.S) * TMin, (1.f - L.S) * TMax);
		L.S += (1.f - L.S) * H / FMath::Max(Left, H);
		L.UntilPlant = FMath::Max(0.f, Left - H);
		PlanFoot(i, Left);
		if (L.S >= 0.985f) { Land(i); continue; }
		const float s = L.S / 0.985f;
		const float Fast = DbSat(F.SpeedRel - 1.f);
		// During a suspended stride the body travels several hip heights
		// before the next plant. Bring the foot through sooner so that the
		// knee can stay bent instead of reaching for the ground far ahead.
		const float Run = FMath::SmoothStep(.14f, .8f, Fast) * D->Tn(TEXT("suspended"), 0.f);
		const float E = FMath::Lerp(s * s * s * (s * (6.f * s - 15.f) + 10.f), s * s * (3.f - 2.f * s), Run);
		FVector Q = FMath::Lerp(L.From, L.Target, (double)E);
		const float Up = FMath::Pow(FMath::Max(0.f, FMath::Sin(PI * FMath::Pow(s, D->Tn(TEXT("lift_early"), 0.82f)))), FMath::Lerp(D->Tn(TEXT("lift_soft"), 1.45f), 1.3f, Fast));
		const float PeelMax = D->ToePeel * FMath::Lerp(0.65f, 1.15f, DbSat(F.SpeedRel * 0.5f)) * DbSat((float)FVector::Dist2D(L.From, L.Target) / (0.25f * Leg));
		L.Peel = PeelMax * (s < 0.36f ? DbSmooth(0.f, 0.36f, s) : 1.f - DbSmooth(0.36f, 0.80f, s)) - 9.f * FMath::Sin(PI * DbSat((s - 0.7f) / 0.3f));
		const FDinoLegRig& Rg = D->Leg[i];
		// Hanging toes must not go through the ground.
		const float Pr = FMath::DegreesToRadians(FMath::Max(0.f, L.Peel));
		const float Toes = (Rg.ToeReach * FMath::Sin(Pr) - Rg.SoleZ * (1.f - FMath::Cos(Pr))) * S;
		const float Clear = FMath::Max(L.Lift * Up, 0.f) + FMath::Max(0.f, Toes) * (1.f - 0.6f * Up);
		const float Gz = Ground.Height(Q.X, Q.Y);
		Q.Z = FMath::Max((float)Q.Z, Gz) + Clear;
		if (bChangesGait && i >= 2) L.LiftVelocity = (Q - L.Pos) / H;
		L.Pos = Q;
		L.Yaw = FMath::Lerp(L.FromYaw, L.FromYaw + FMath::FindDeltaAngleDegrees(L.FromYaw, L.TargetYaw), E);
		L.N = FMath::Lerp(L.FromN, L.TargetN, (double)E).GetSafeNormal();
	}
}

// ---------------------------------------------------------------------------------------------------------------- balance

void FDinoBody::StepSupport(float H)
{
	const float S = F.Scale, Hip = D->HipH * S, Unit = FMath::Sqrt(Hip / 230.f);
	const bool bFront = F.FrontSupport > 0.5f;
	const FVector2D Fwd = DbDir2(F.Yaw), Right(-Fwd.Y, Fwd.X);
	for (int32 i = 0; i < 4; ++i)
	{
		FDinoLegState& L = F.Leg[i];
		float To = L.bSwing || L.bHeld ? 0.f : 1.f;
		if (To > 0.f && bMoving)
		{
			const float Ph = DbFrac01(F.Phase - F.Gait.Off[i]), Duty = F.Gait.Duty;
			if (Ph < Duty) To = DbSmooth(0.f, 0.16f, (Duty - Ph) / Duty) * 0.85f + 0.15f;
		}
		if (Ready > 0.f && i == FirstLeg) To = 1.f - 0.75f * Ready;
		To *= 1.f - 0.6f * L.Pain;
		DbCrit(L.Load, L.LoadV, To, D->Tn(TEXT("load_hz"), 4.2f) / Unit, H);
		L.Pulse *= FMath::Exp(-H * 5.f / Unit);
	}
	const FVector2D Pe = PivotToPelvis(P, F.Yaw);
	const FVector Gn = Ground.Normal(P.X, P.Y, 0.5f * Hip);
	const float Climb = Gn.Z > 0.2 ? (float)(-(Gn.X * V.X + Gn.Y * V.Y) / Gn.Z) : 0.f;    // cm/s
	const float Hz = D->SpringHz * D->Tn(TEXT("ground_hz"), 1.9f) / FMath::Sqrt(S), Ahead = 2.f / (2.f * PI * Hz);
	auto Girdle = [&](int32 a, float& Z, float& ZV, float& Roll, float& RV, float& Shift, float& ShV, float& Bob, float& BV, float& Out)
	{
		const FDinoLegState &L = F.Leg[a], &R = F.Leg[a + 1];
		const float Lo = FMath::Max(L.Load, 0.02f), Ro = FMath::Max(R.Load, 0.02f), Sum = Lo + Ro;
		const float Lz = (float)(L.bSwing ? L.Target.Z : L.bHeld ? Ground.Height(L.Pos.X, L.Pos.Y) : L.Pos.Z), Rz = (float)(R.bSwing ? R.Target.Z : R.bHeld ? Ground.Height(R.Pos.X, R.Pos.Y) : R.Pos.Z);
		const float Mean = (Lo * Lz + Ro * Rz) / Sum;
		// More weight on the lower foot side: the body does not climb onto a single stone at once.
		DbCrit(Z, ZV, FMath::Lerp(Mean, FMath::Min(Lz, Rz), 0.25f) + Climb * Ahead, Hz, H);
		const float Wd = FMath::Max(0.25f * Hip, (float)FMath::Abs(FVector2D::DotProduct(FVector2D(R.Pos.X - L.Pos.X, R.Pos.Y - L.Pos.Y), Right)));
		DbCrit(Roll, RV, FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2(Rz - Lz, Wd)) * 0.45f, -14.f, 14.f), Hz * 0.7f, H);
		const float Half = (float)FMath::Abs(D->Leg[a].Foot.Y) * S;
		float Side = F.Gait.Sway * (Ro - Lo) / FMath::Max(Sum, 0.5f) * Half * (D->bBiped ? D->Tn(TEXT("sway"), 0.45f) : D->Tn(TEXT("sway"), 0.17f)) + IdleShift;
		DbCrit(Shift, ShV, Side, D->Tn(TEXT("sway_hz"), 1.35f) / Unit, H);
		// Vertical: legs push as much as they are loaded, gravity takes the rest; the stiff leg vaults over the foot.
		const float Duty = bMoving ? F.Gait.Duty : 1.f;
		const float Push = bMoving ? (Lo + Ro) * 0.5f / Duty - 1.f : 0.f;
		float Vault = 0.f;
		for (int32 k = a; k < a + 2; ++k)
		{
			const FVector2D N = Neutral(k, P, F.Yaw, 1.f);
			const float Dx = (float)FMath::Min(FVector2D::Distance(N, FVector2D(F.Leg[k].Pos.X, F.Leg[k].Pos.Y)), 0.7 * LegLen(k)), Ln = LegLen(k) * 0.95f;
			Vault += (k == a ? Lo : Ro) / Sum * (FMath::Sqrt(Ln * Ln - Dx * Dx) - Ln);
		}
		const float Wn = 2.f * PI * D->Tn(TEXT("bounce_hz"), 1.1f) / Unit;
		BV += (Push * 980.f * D->Tn(TEXT("bounce"), 0.55f) * F.Gait.Bounce - Wn * Wn * Bob - 2.f * 0.75f * Wn * BV) * H;
		Bob = FMath::Clamp(Bob + BV * H, -0.16f * Hip, 0.10f * Hip);
		Out = Bob + Vault * D->Tn(TEXT("vault"), 0.45f) * FMath::Lerp(1.f, 0.4f, F.Gait.Bounce);
	};
	Girdle(0, F.HindZ, HindV, F.HindRoll, HRV, F.ShiftHind, SHV, HindDyn, HindBV, F.HindBob);
	if (bFront) Girdle(2, F.ForeZ, ForeV, F.ForeRoll, FRV, F.ShiftFore, SFV, ForeDyn, ForeBV, F.ForeBob);
	else
	{
		// The free front of the body follows the hips.
		DbCrit(F.ForeZ, ForeV, F.HindZ, Hz, H);
		DbCrit(F.ForeRoll, FRV, 0.3f * F.HindRoll, Hz * 0.7f, H);
		DbCrit(F.ShiftFore, SFV, 0.8f * F.ShiftHind, 1.2f / Unit, H);
		DbCrit(F.ForeBob, ForeBV, 0.7f * F.HindBob, 2.2f / Unit, H);
	}

	// Standing animals move their weight now and then.
	if (!bMoving && LieT <= 0.f)
	{
		NextIdle -= H;
		if (NextIdle <= 0.f)
		{
			NextIdle = Rng.FRandRange(7.f, 20.f) * (1.f + 1.5f * F.Tension);
			IdleShiftT = Rng.FRandRange(-1.f, 1.f) * 0.10f * (float)FMath::Abs(D->Leg[0].Foot.Y) * 2.f * S;
		}
	}
	else IdleShiftT = 0.f;
	IdleShift += (IdleShiftT - IdleShift) * (1.f - FMath::Exp(-H * 1.1f / Unit));
}
