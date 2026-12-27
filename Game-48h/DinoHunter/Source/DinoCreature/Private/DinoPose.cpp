// From the state of the body to bones. All vectors live in the frame of the actor (X forward, Y right, Z up, origin on the
// ground under the pelvis) in unscaled reference units. Q[b] is the rotation away from the reference pose, so bone axes do not matter.
#include "DinoBody.h"
#include "DinoBodyMath.h"
#include "Math/RotationMatrix.h"

namespace
{
	/** Yaw to the right, pitch up, roll right side up; degrees. */
	FQuat DbRot(float Yaw, float Pitch, float Roll = 0.f)
	{
		return FQuat(FVector::ZAxisVector, FMath::DegreesToRadians(Yaw)) * FQuat(FVector::YAxisVector, -FMath::DegreesToRadians(Pitch)) * FQuat(FVector::XAxisVector, FMath::DegreesToRadians(Roll));
	}
	FQuat DbFrame(const FVector& X, const FVector& Y) { return FRotationMatrix::MakeFromXY(X, Y).ToQuat(); }
	/** Rotation that takes the reference direction with its lateral axis to the new pair. */
	FQuat DbTurn(const FVector& RefX, const FVector& RefY, const FVector& X, const FVector& Y) { return DbFrame(X, Y) * DbFrame(RefX, RefY).Inverse(); }
}

void FDinoPose::FSpring::To(float Target, float Hz, float Dt)
{
	const float W = 2.f * PI * Hz, D0 = X - Target, S = (V + W * D0) * Dt, E = FMath::Exp(-W * Dt);
	X = Target + (D0 + S) * E;
	V = (V - W * S) * E;
}

void FDinoPose::Init(const FDinoSpeciesData* InData, int32 Seed)
{
	D = InData;
	Rng.Initialize(Seed * 104729 + 7);
	const int32 N = D->Ref.Num();
	Q.Init(FQuat::Identity, N);
	T.Init(FVector::ZeroVector, N);
	Done.Init(0, N);
	TailDir.Init(FVector::ZeroVector, D->Tail.Num());
	TailVel.Init(FVector::ZeroVector, D->Tail.Num());
	SoftPos.Init(FVector::ZeroVector, D->Jiggles.Num());
	SoftVel.Init(FVector::ZeroVector, D->Jiggles.Num());
	SwishPhase = Rng.FRand() * 10.0;
	BlinkT = Rng.FRandRange(0.5f, D->BlinkEvery);
	bFirst = true;
}

void FDinoPose::Ensure(int32 b)
{
	if (Done[b]) return;
	const int32 Pa = D->Parent[b];
	if (Pa == INDEX_NONE) { Set(b, FQuat::Identity, D->Ref[b].GetLocation()); Done[b] = 1; return; }
	Ensure(Pa);
	Set(b, Q[Pa], Child(Pa, D->Ref[b].GetLocation()));
	Done[b] = 1;
}

void FDinoPose::Solve(const FDinoBodyFrame& F, TArray<FTransform>& Out, bool bCheap)
{
	const FDinoPosture& W = F.Want;
	const float Dt = F.Dt, Sz = 1.f / FMath::Sqrt(F.Scale);
	const bool bSnap = bFirst || F.bTeleport;
	FMemory::Memzero(Done.GetData(), Done.Num());
	FootError = 0.f;
	const float Body = D->SpringHz * Sz * (1.f + 0.8f * F.Tension), HeadHz = (W.HeadHz > 0.f ? W.HeadHz : D->HeadHz * (1.f + 1.1f * F.Tension)) * Sz;
	auto Go = [&](FSpring& S, float To, float Hz) { if (bSnap) { S.X = To; S.V = 0.f; } else S.To(To, Hz, Dt); return S.X; };

	// Gaze: a point to look at becomes neck and head angles.
	float LookYaw = 0.f, LookPitch = 0.f;
	if (F.LookW > 0.01f && !bFirst)
	{
		const FVector HeadW = F.Pos + FQuat(FVector::ZAxisVector, FMath::DegreesToRadians(F.Yaw)).RotateVector(T[D->Head]) * F.Scale;
		const FVector To = F.LookAt - HeadW;
		LookYaw = FMath::FindDeltaAngleDegrees(F.Yaw, (float)FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X)));
		// What is behind is watched over the nearer shoulder, without flipping from side to side.
		if (FMath::Abs(LookYaw) > 150.f && FMath::Abs(GazeY.X) > 5.f) LookYaw = FMath::Sign(GazeY.X) * FMath::Abs(LookYaw);
		LookYaw = FMath::Clamp(LookYaw, -(D->NeckYaw + D->HeadYaw), D->NeckYaw + D->HeadYaw) * F.LookW;
		LookPitch = FMath::Clamp((float)FMath::RadiansToDegrees(FMath::Atan2(To.Z, To.Size2D())), -25.f, 25.f) * F.LookW;
	}
	Go(GazeY, LookYaw, HeadHz);
	Go(GazeP, LookPitch, HeadHz);

	Go(TP, W.TrunkPitch, Body * 1.4f); Go(TR, W.TrunkRoll, Body * 1.6f); Go(TY, W.TrunkYaw, Body * 2.2f); Go(SX, W.ShiftX, Body * 1.8f); Go(SY, W.ShiftY, Body * 2.4f); Go(Arch, W.SpineArch, Body);
	Go(HDrop, W.HindDrop, Body * 1.9f); Go(Rear, W.Rear, 0.7f * Sz); Go(Down, W.Down, Body);
	Go(BendS, FMath::Clamp(F.YawRate * D->Tn(TEXT("bend"), 0.42f), -17.f, 17.f), Body * 0.8f);
	Go(LeanS, FMath::Clamp((float)F.Vel.Size() / 100.f * FMath::DegreesToRadians(F.YawRate) / 9.81f * 57.3f * 0.45f, -10.f, 10.f), Body * 0.8f);

	if (D->Tn(TEXT("wing"), 0.f) > 0.f)
	{
		const float Run = DbSat(F.SpeedRel - 1.f);
		const float Brake = DbSat(-(float)FVector::DotProduct(F.Acc, F.Vel.GetSafeNormal()) / 690.f);
		const float Bank = DbSat(FMath::Abs(F.YawRate) / 110.f);
		const float Balance = Run * (.17f + .38f * Bank + .61f * Brake);
		Go(Wings, (1.f - W.Down) * FMath::Max(W.Spread, DbSat(Balance)), 3.65f * Sz);
	}

	if (!F.Kick.IsZero() && !bSnap)
	{
		// The push of a bullet or a horn, larger than physics says: mostly it is the muscles that jerk.
		const FVector Kk = FQuat(FVector::ZAxisVector, -FMath::DegreesToRadians(F.Yaw)).RotateVector(F.Kick) * 3.0 / F.Scale;
		SX.V += (float)FMath::Clamp(Kk.X, -80.0, 80.0);
		TR.V -= (float)FMath::Clamp(Kk.Y * 0.8, -60.0, 60.0);
		TY.V += (float)FMath::Clamp(Kk.Y * 0.4, -40.0, 40.0);
	}

	// Chest height for a muzzle that has to reach the ground is found together with the neck, one frame late.
	Go(FDrop, FMath::Max(W.ForeDrop, MuzzleDrop), Body * D->Tn(TEXT("fore_hz"), 1.25f));
	Trunk(F, HDrop.X, FDrop.X);
	NeckAndHead(F);
	for (int32 i = 0; i < 4; ++i)
	{
		if (!D->Leg[i].bValid) continue;
		const float Support = D->BipedAbove > 0.f ? F.FrontSupport : FMath::Min(F.FrontSupport, 1.f - DbSat(Rear.X * 3.f));
		const float Sup = i < 2 ? 1.f : FMath::SmoothStep(0.f, 1.f, Support);
		if (Sup > 0.f) SolveLeg(F, i);
		if (Sup < 1.f) SolveArm(F, i, 1.f - Sup);
	}
	SolveTail(F);
	for (int32 b = 0; b < Done.Num(); ++b) Ensure(b);
	if (!bCheap) Soft(F);

	Out.SetNumUninitialized(D->Ref.Num());
	for (int32 b = 0; b < Out.Num(); ++b)
	{
		FQuat R = Q[b] * D->Ref[b].GetRotation();
		R.Normalize();
		Out[b] = FTransform(R, T[b]);
	}
	LastPos = F.Pos;
	bFirst = false;
}

void FDinoPose::Trunk(const FDinoBodyFrame& F, float HindDrop, float ForeDrop)
{
	const float S = F.Scale;
	const FVector P0 = D->Ref[D->Pelvis].GetLocation();
	const bool bQuad = !D->bBiped;
	const float Sup = F.FrontSupport * (1.f - DbSat(Rear.X));
	const int32 Ch = D->Spine.Last();
	const FVector C0 = bQuad ? 0.5 * (D->Leg[2].Hip + D->Leg[3].Hip) : D->Ref[Ch].GetLocation();
	const float Leg = D->Leg[0].La + D->Leg[0].Lb + D->Leg[0].Lc, Fleg = bQuad ? D->Leg[2].La + D->Leg[2].Lb + D->Leg[2].Lc : Leg;
	const float Lx = FMath::Max(20.f, (float)(C0.X - P0.X));
	const float Dw = Down.X;

	// Reserve knee flexion through the airborne part of a rapid stride.
	// This lets the hip ride over both feet without diving to reach a distant plant.
	const float RunningDrop = D->Tn(TEXT("sprint_drop"), 0.f) * Leg * FMath::SmoothStep(1.25f, 2.06f, F.SpeedRel);
	const float Bh = F.HindBob / S - HindDrop * Leg - Dw * D->BellyClear - RunningDrop;
	const float Bf = F.ForeBob / S - ForeDrop * Fleg - Dw * D->BellyClear - RunningDrop;
	const float Zf = (F.ForeZ - F.HindZ) / S;
	const float Yh = F.ShiftHind / S + SY.X, Yf = F.ShiftFore / S;

	// Hips and shoulders turn with their own legs.
	auto Stride = [&](int32 a) { const FVector2D X = FVector2D(F.Leg[a].Pos - F.Leg[a + 1].Pos); const float Yr = FMath::DegreesToRadians(F.Yaw); return (float)(X.X * FMath::Cos(Yr) + X.Y * FMath::Sin(Yr)) / S; };
	auto Side = [&](int32 a) { const float L = F.Leg[a].Load, R = F.Leg[a + 1].Load; return (R - L) / FMath::Max(L + R, 0.6f); };
	const float Yp = FMath::Clamp(Stride(0) / Leg, -1.f, 1.f) * (D->bBiped ? D->Tn(TEXT("pelvis_yaw"), 9.f) : D->Tn(TEXT("pelvis_yaw"), 6.f));
	const float Yc = Sup > 0.5f ? FMath::Clamp(Stride(2) / Fleg, -1.f, 1.f) * D->Tn(TEXT("chest_yaw"), 5.f) : -D->Tn(TEXT("chest_yaw_biped"), 0.75f) * Yp;
	const float Rp = F.HindRoll + Side(0) * (D->bBiped ? D->Tn(TEXT("pelvis_roll"), 3.2f) : D->Tn(TEXT("pelvis_roll"), 2.4f)) * F.Gait.Sway;
	const float Rc = F.ForeRoll + (Sup > 0.5f ? Side(2) * D->Tn(TEXT("chest_roll"), 1.8f) * F.Gait.Sway : -0.3f * Side(0) * 2.4f);
	const float ShakeB = F.Want.ShakeBody, Wt = (float)F.Time * 2.f * PI * 2.7f / FMath::Sqrt(D->HipH * S / 230.f);
	const float Lean = -LeanS.X + TR.X;
	float YawFix = FMath::RadiansToDegrees((Yf - Yh) / Lx);
	const float Breath = FMath::Sin((float)(2.0 * PI * FMath::Frac(F.BreathPhase)));

	float Pitch;
	if (bQuad)
	{
		const float Want = FMath::RadiansToDegrees(FMath::Atan2((float)(C0.Z - P0.Z) + Zf + Bf - Bh, Lx) - FMath::Atan2((float)(C0.Z - P0.Z), Lx));
		Pitch = Want + TP.X;
	}
	else
	{
		// On two legs the trunk answers to acceleration and only a little to the slope.
		const float Yr = FMath::DegreesToRadians(F.Yaw);
		const float Ac = (float)(F.Acc.X * FMath::Cos(Yr) + F.Acc.Y * FMath::Sin(Yr));
		const FVector N = F.Ground.Normal(F.Pos.X, F.Pos.Y, D->HipH * S * 0.6f);
		const float Grade = FMath::RadiansToDegrees((float)FMath::Atan2(-(N.X * FMath::Cos(Yr) + N.Y * FMath::Sin(Yr)), N.Z));
		Pitch = 0.45f * Grade + TP.X - FMath::Clamp(Ac * 0.020f, -7.f, 7.f) - (ForeDrop > HindDrop ? FMath::RadiansToDegrees((ForeDrop - HindDrop) * Leg / Lx) : 0.f);
	}
	if (D->BipedAbove > 0.f && !D->bBiped)
	{
		// In the running pose the chest is clear of the ground, with the
		// folded forearms under it. The lifted rump is countered by the tail.
		const float Running = FMath::SmoothStep(0.f, 1.f, 1.f - F.FrontSupport) * DbSat(F.SpeedRel - 1.f);
		Pitch += Running * D->Tn(TEXT("run_chest"), 7.f);
	}
	Pitch += Rear.X * 48.f;

	const FVector Hip = FVector(P0.X + SX.X + Rear.X * -0.10f * Leg, Yh, P0.Z + Bh);
	auto Place = [&]()
	{
		const FQuat Qp = DbRot(Yp - BendS.X * 0.35f + TY.X + YawFix, Pitch + Arch.X, Rp + Lean + ShakeB * FMath::Sin(Wt - 1.6f));
		const FQuat Qc = DbRot(Yc + BendS.X * 0.65f - TY.X * 0.4f + YawFix, Pitch - Arch.X + 0.25f * Breath, Rc + Lean * 0.8f + ShakeB * 0.8f * FMath::Sin(Wt - 0.8f));
		Set(D->Pelvis, Qp, Hip);
		Done[D->Pelvis] = 1;
		int32 Prev = D->Pelvis;
		for (int32 k = 0; k < D->Spine.Num(); ++k)
		{
			const int32 b = D->Spine[k];
			const float U = (float)(k + 1) / D->Spine.Num();
			Set(b, FQuat::Slerp(Qp, Qc, U), Child(Prev, D->Ref[b].GetLocation()));
			Done[b] = 1;
			Prev = b;
		}
	};
	Place();
	// Turning hips and shoulders must not swing the chest off its feet.
	for (int32 it = 0; it < 2; ++it)
	{
		const FVector C = Child(Ch, C0);
		YawFix += FMath::RadiansToDegrees((float)(Yf - C.Y) / Lx) * (TY.X == 0.f ? 1.f : FMath::Max(0.f, 1.f - FMath::Abs(TY.X) / 4.f)) * (1.f - DbSat(FMath::Abs(BendS.X) / 12.f) * 0.7f);
		if (bQuad) Pitch += FMath::RadiansToDegrees((float)((C0.Z + Zf + Bf - C.Z) / Lx)) * Sup;
		Place();
	}
	// No leg may be longer than it is: the body sinks a little instead of tearing a foot off the ground.
	const FQuat ToModel(FVector::ZAxisVector, -FMath::DegreesToRadians(F.Yaw));
	auto Need = [&](int32 a)
	{
		float M = 0.f;
		for (int32 i = a; i < a + 2; ++i)
		{
			const FDinoLegRig& L = D->Leg[i];
			if (!L.bValid) continue;
			// Use the very same sole contact as SolveLeg, including the downhill
			// offset of the ankle. Anticipate the next support while the limb lowers.
			const FDinoLegState& St = F.Leg[i];
			if (St.bHeld || (St.bSwing && St.S <= 0.60f)) continue;
			const FVector P = St.bSwing ? St.Target : St.Pos;
			const FVector N = St.bSwing ? St.TargetN : St.N;
			// A landing foot targets a patch of ground in front of the animal.
			// Compare that patch with the hips *at contact*, not at mid-flight.
			const float Lead = St.bSwing ? St.UntilPlant * D->Tn(TEXT("suspended"), 0.f) : 0.f;
			const FVector AtPlant = F.Pos + (F.Vel + F.Acc * (0.5 * Lead)) * Lead;
			const FVector E = ToModel.RotateVector((P - AtPlant) / S + N * L.SoleZ);
			const FVector H = Joint(i, E);
			const float Lm = 0.975f * (L.La + L.Lb + L.Lc), Dh = FMath::Min((float)FVector::Dist2D(E, H), Lm * 0.98f);
			// A swinging foot only counts when it is about to land; before that the leg pulls it in.
			const float Counts = St.bSwing ? FMath::SmoothStep(0.60f, 0.98f, St.S) : 1.f;
			M = FMath::Max(M, ((float)(H.Z - E.Z) - FMath::Sqrt(Lm * Lm - Dh * Dh)) * Counts);
		}
		return M;
	};
	const float Rel = (bFirst || F.bTeleport) ? 0.f : FMath::Exp(-F.Dt * 5.f);
	ReachH = FMath::Max(Need(0), ReachH * Rel);
	ReachF = Sup > 0.5f ? FMath::Max(Need(2), ReachF * Rel) : 0.f;
	if (ReachH > 0.01f || ReachF > 0.01f)
	{
		const float dH = -ReachH, dF = Sup > 0.5f ? -ReachF : dH;
		const FQuat Tilt = DbRot(0.f, FMath::RadiansToDegrees((dF - dH) / Lx));
		const FVector H0 = T[D->Pelvis];
		auto Move = [&](int32 b) { T[b] = H0 + Tilt.RotateVector(T[b] - H0) + FVector(0, 0, dH); Q[b] = Tilt * Q[b]; };
		Move(D->Pelvis);
		for (int32 b : D->Spine) Move(b);
		// Tilting a long trunk moves the forelimb pivots horizontally. Resolve
		// the residual reach in translation so both pairs remain planted.
		const float Residual = FMath::Max(Need(0), Sup > 0.5f ? Need(2) : 0.f);
		if (Residual > 0.01f)
		{
			T[D->Pelvis].Z -= Residual;
			for (int32 b : D->Spine) T[b].Z -= Residual;
			ReachH += Residual;
			ReachF += Residual;
		}
	}
}

FVector FDinoPose::MuzzleAt(float NPitch, float NYaw, float HPitch) const
{
	const int32 Ch = D->Spine.Last(), N = D->Neck.Num();
	const FQuat Qc = Q[Ch];
	FVector Pos = Child(Ch, D->Ref[D->Neck[0]].GetLocation());
	for (int32 k = 0; k < N; ++k)
	{
		const float C = (float)(k + 1) / N;
		const FVector Next = k + 1 < N ? D->Ref[D->Neck[k + 1]].GetLocation() : D->Ref[D->Head].GetLocation();
		Pos += (Qc * DbRot(NYaw * C, NPitch * C)).RotateVector(Next - D->Ref[D->Neck[k]].GetLocation());
	}
	return Pos + DbRot(NYaw, HPitch).RotateVector(D->Muzzle - D->Ref[D->Head].GetLocation());
}

void FDinoPose::NeckAndHead(const FDinoBodyFrame& F)
{
	const FDinoPosture& W = F.Want;
	const float Dt = F.Dt, Sz = 1.f / FMath::Sqrt(F.Scale), S = F.Scale;
	const float Hz = (W.HeadHz > 0.f ? W.HeadHz : D->HeadHz * (1.f + 1.1f * F.Tension)) * Sz;
	const bool bSnap = bFirst || F.bTeleport;
	auto Go = [&](FSpring& X, float To, float H) { if (bSnap) { X.X = To; X.V = 0.f; } else X.To(To, H, Dt); return X.X; };

	const float LookW = F.LookW * (1.f - W.MuzzleW);
	float Hy = FMath::Lerp(W.HeadYaw, GazeY.X, LookW), Hp = W.HeadPitch + GazeP.X * LookW, Ny = FMath::Lerp(W.NeckYaw, GazeY.X * 0.66f, LookW), Np = W.NeckPitch;
	Hy = FMath::Clamp(Hy, -(D->NeckYaw + D->HeadYaw), D->NeckYaw + D->HeadYaw);
	Hp = FMath::Clamp(Hp, D->HeadDown, D->HeadUp);
	Ny = FMath::Clamp(Ny, FMath::Max(-D->NeckYaw, Hy - D->HeadYaw), FMath::Min(D->NeckYaw, Hy + D->HeadYaw));

	MuzzleDrop = 0.f;
	if (W.MuzzleW > 0.01f)
	{
		// Which neck angle brings the muzzle to the height? If the neck is too short the chest has to come down.
		const float Zt = (float)(W.MuzzleZ - F.Pos.Z) / S + MuzzleP;
		float Lo = D->NeckDown, Hi = D->NeckUp;
		const float Zl = (float)MuzzleAt(Lo, NY.X, HP.X).Z;
		if (Zl > Zt)
		{
			const FDinoLegRig& L = D->Leg[D->HasFront() && !D->bBiped ? 2 : 0];
			MuzzleDrop = FMath::Min(D->ForeDropMax, FDrop.X + (Zl - Zt) / (L.La + L.Lb + L.Lc)) * W.MuzzleW;
			Hi = Lo;
		}
		else
		{
			for (int32 it = 0; it < 12; ++it) { const float M = 0.5f * (Lo + Hi); (MuzzleAt(M, NY.X, HP.X).Z > Zt ? Hi : Lo) = M; }
			// Keep the chest where it is while it helps.
			if (FDrop.X > 0.01f && Hi < D->NeckDown * 0.6f) MuzzleDrop = FDrop.X * W.MuzzleW;
		}
		Np = FMath::Lerp(Np, Hi, W.MuzzleW);
	}
	Np = FMath::Clamp(Np, D->NeckDown, D->NeckUp);
	Go(NP, Np, Hz); Go(NY, Ny, Hz * 0.9f); Go(NR, W.NeckRoll, Hz); Go(HP, Hp, Hz * 1.2f); Go(HY, Hy, Hz * 1.15f); Go(HR, FMath::Clamp(W.HeadRoll, -D->HeadRoll, D->HeadRoll), Hz * 1.2f);

	// The head rides level: it takes over only a part of the pitching trunk, and nods with the steps.
	const float Sp = FMath::Min(F.SpeedRel, 1.6f), Ph = (float)(2.0 * PI * FMath::Frac(F.Phase));
	const float Nod = D->NodDeg * Sp * FMath::Sin(2.f * Ph + D->Tn(TEXT("nod_phase"), D->bBiped ? 0.6f : 2.2f));
	const int32 Ch = D->Spine.Last(), N = D->Neck.Num();
	const FQuat Qc = Q[Ch];
	const float ChestPitch = FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp((float)Qc.RotateVector(FVector::XAxisVector).Z, -1.f, 1.f)));
	const FQuat Qh = DbRot(HY.X + W.ShakeYaw, HP.X + 0.30f * ChestPitch + Nod, HR.X + W.ShakeRoll);
	// A bird keeps its eyes still while the body rises and falls: the lower joints of the neck give way, the upper ones take it back.
	float Flex = 0.f, Lift = 0.f;
	if (const float Steady = D->Tn(TEXT("head_steady"), 0.f) * (1.f - W.MuzzleW) * (1.f - Down.X); Steady > 0.f)
	{
		const float Cz = (float)Child(Ch, D->Ref[D->Neck[0]].GetLocation()).Z;
		SteadyZ = bSnap ? Cz : SteadyZ + (Cz - SteadyZ) * (1.f - FMath::Exp(-Dt / 0.45f));
		float Slope = 0.f, Whole = 0.f;      // height won per degree by the S-bend and by the whole neck
		for (int32 k = 0; k < N; ++k)
		{
			const float C = (float)(k + 1) / N;
			const FVector Next = k + 1 < N ? D->Ref[D->Neck[k + 1]].GetLocation() : D->Ref[D->Head].GetLocation();
			const float X = (float)DbRot(0.f, NP.X * C).RotateVector(Next - D->Ref[D->Neck[k]].GetLocation()).X * PI / 180.f;
			Slope += FMath::Cos(PI * C) * X;
			Whole += C * X;
		}
		const float Pull = FMath::Clamp((SteadyZ - Cz) * Steady, -0.09f * D->HipH, 0.09f * D->HipH) / FMath::Max(Slope * Slope + Whole * Whole, 0.4f);
		Flex = Pull * Slope;
		Lift = Pull * Whole;
	}
	int32 Prev = Ch;
	for (int32 k = 0; k < N; ++k)
	{
		const int32 b = D->Neck[k];
		const float C = (float)(k + 1) / N;
		FQuat Qn = Qc * DbRot(NY.X * C + 0.45f * W.ShakeYaw * C, (NP.X - 0.35f * ChestPitch - 0.7f * Nod) * C + Flex * FMath::Cos(PI * C) + Lift * C, NR.X * C + 0.35f * W.ShakeRoll * C);
		// The last joints share the difference between neck and head.
		const float Blend = N > 1 ? 0.30f * FMath::Square(C) : 0.2f;
		Qn = FQuat::Slerp(Qn, Qh, Blend);
		Set(b, Qn, Child(Prev, D->Ref[b].GetLocation()));
		Done[b] = 1;
		Prev = b;
	}
	Set(D->Head, Qh, Child(Prev, D->Ref[D->Head].GetLocation()));
	Done[D->Head] = 1;
	if (W.MuzzleW > 0.95f)
	{
		// Slow correction of what the simplified search does not know (nodding, blending of the last joints).
		const float Err = (float)((W.MuzzleZ - F.Pos.Z) / S - Child(D->Head, D->Muzzle).Z);
		if (FMath::Abs(Err) < 0.12f * D->HipH) MuzzleP = FMath::Clamp(MuzzleP + Err * FMath::Min(1.f, 1.6f * Dt), -0.12f * D->HipH, 0.12f * D->HipH);
	}
	else MuzzleP *= FMath::Exp(-Dt);

	if (D->Jaw >= 0)
	{
		Go(JawS, W.Jaw, 5.5f * Sz);
		// The meshed aperture separates the two lip edges. Bring the cutting
		// edges into contact at rest, preserving the species-specific full gape.
		const float Closed = D->Tn(TEXT("jaw_closed"),0.f);
		const float Angle = FMath::Lerp(Closed,-D->JawDeg,JawS.X);
		Set(D->Jaw, Qh * DbRot(0.f, Angle), Child(D->Head, D->Ref[D->Jaw].GetLocation()));
		Done[D->Jaw] = 1;
	}
	// Eyes and lids.
	BlinkT -= Dt;
	if (BlinkT <= 0.f) { BlinkT = D->BlinkEvery * Rng.FRandRange(0.35f, 1.7f) * (1.f + 1.2f * F.Tension); BlinkS = 0.f; }
	BlinkS = FMath::Min(1.f, BlinkS + Dt / 0.28f);
	float Shut = FMath::Max(W.Blink, FMath::Square(FMath::Sin(PI * FMath::Pow(BlinkS, 0.7f))));
	Shut = FMath::Max(Shut, 0.12f - 0.12f * F.Tension);
	const float Ey = FMath::Clamp((HY.X - NY.X) * 0.25f + (GazeY.X - HY.X) * F.LookW, -D->EyeDeg, D->EyeDeg);
	for (int32 s = 0; s < 2; ++s)
	{
		const float Sg = s ? 1.f : -1.f;
		auto Eye = [&](int32 b, const FQuat& R) { if (b < 0) return; Ensure(D->Parent[b]); Set(b, Q[D->Parent[b]] * R, Child(D->Parent[b], D->Ref[b].GetLocation())); Done[b] = 1; };
		Eye(s ? D->EyeR : D->EyeL, DbRot(Ey, 0.f));
		Eye(s ? D->LidUpR : D->LidUpL, DbRot(0.f, 0.f, -Sg * D->LidUpDeg * Shut));
		Eye(s ? D->LidLoR : D->LidLoL, DbRot(0.f, 0.f, Sg * D->LidLoDeg * Shut));
	}
}

FVector FDinoPose::Joint(int32 i, const FVector& E, FQuat* OutGirdle)
{
	const FDinoLegRig& L = D->Leg[i];
	if (L.Girdle < 0) { Ensure(D->Parent[L.A]); return Child(D->Parent[L.A], L.Hip); }
	const int32 Gp = D->Parent[L.Girdle];
	Ensure(Gp);
	const FVector Ln = E - Child(Gp, L.Hip), RefLine = L.Foot - L.Hip, Top = D->Ref[L.Girdle].GetLocation();
	const float Swing = FMath::RadiansToDegrees(FMath::Atan2((float)Ln.X, FMath::Max(1.f, -(float)Ln.Z)) - FMath::Atan2((float)RefLine.X, -(float)RefLine.Z));
	const FQuat Qg = Q[Gp] * DbRot(0.f, FMath::Clamp(Swing * D->ScapulaSwing, -16.f, 16.f));
	if (OutGirdle) *OutGirdle = Qg;
	return Child(Gp, Top) + Qg.RotateVector(L.Hip - Top);
}

void FDinoPose::SolveLeg(const FDinoBodyFrame& F, int32 i)
{
	const FDinoLegRig& L = D->Leg[i];
	const FDinoLegState& Ls = F.Leg[i];
	const float S = F.Scale;
	const FQuat ToModel(FVector::ZAxisVector, -FMath::DegreesToRadians(F.Yaw));
	const FVector Nm = ToModel.RotateVector(Ls.N);
	const float FootYaw = FMath::FindDeltaAngleDegrees(F.Yaw, Ls.Yaw);
	const FQuat Qf = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(FVector::ZAxisVector, Nm), 0.9f) * DbRot(FootYaw, -Ls.Peel);
	FVector E = ToModel.RotateVector(Ls.Pos - F.Pos) / S + Nm * L.SoleZ;

	const FVector RefLine = L.Foot - L.Hip;
	const FVector Fw = DbRot(0.35f * FootYaw, 0.f).RotateVector(FVector::XAxisVector);
	const float RefAng = FMath::Atan2((float)RefLine.X, -(float)RefLine.Z);
	int32 Pa = D->Parent[L.A];
	if (L.Girdle >= 0)
	{
		// The shoulder blade glides with the leg: a longer stride without a longer leg.
		FQuat Qg;
		Joint(i, E, &Qg);
		Set(L.Girdle, Qg, Child(D->Parent[L.Girdle], D->Ref[L.Girdle].GetLocation()));
		Done[L.Girdle] = 1;
		Pa = L.Girdle;
	}
	Ensure(Pa);
	const FVector H = Child(Pa, L.Hip);
	if (Ls.bSwing || Ls.bHeld)
	{
		// In the air the leg decides how far the foot gets, softly; on landing the planned spot wins.
		const float Lm = 0.965f * (L.La + L.Lb + L.Lc), Dd = (float)FVector::Dist(E, H);
		if (Dd > 0.9f * Lm)
		{
			const float To = 0.9f * Lm + 0.1f * Lm * (1.f - FMath::Exp(-(Dd - 0.9f * Lm) / (0.1f * Lm)));
			const float SwingW = (1.f - FMath::SmoothStep(.8f, 1.f, Ls.S)) * FMath::SmoothStep(0.f, .25f, Ls.S);
			const float HoldW = FMath::Lerp(Ls.ReleaseReach,1.f,FMath::SmoothStep(0.f, .09f, Ls.Since));
			E = FMath::Lerp(E, H + (E - H) * (To / Dd), (double)(Ls.bHeld ? HoldW : SwingW));
		}
	}
	const FVector Line = E - H;
	const float Dist = (float)Line.Size(), RefDist = (float)RefLine.Size();
	FVector N = FVector::CrossProduct(Fw, Line).GetSafeNormal(UE_SMALL_NUMBER, FVector::YAxisVector);
	const FQuat Ql = DbTurn(RefLine, L.N0, Line, N);
	const float Ang = FMath::Atan2((float)FVector::DotProduct(Line, Fw), FMath::Max(1.f, -(float)Line.Z)) - RefAng;      // + foot in front of the hip

	// Lowest segment: follows the leg by a part of its swing, folds when the leg is short.
	const float Fold = DbSat(1.f - Dist / RefDist);
	const float Bend = (1.f - D->HeelRoll) * Ang + (L.bFront ? 1.f : -1.f) * D->FlexShare * FMath::DegreesToRadians(D->Tn(TEXT("fold_deg"), 150.f)) * Fold;
	const FVector C0 = L.bTwo ? FVector::ZeroVector : Ql.RotateVector(L.Foot - L.Ankle);
	FVector C1 = FQuat(N, Bend).RotateVector(C0);
	const float Far = 0.9985f * (L.La + L.Lb), Near = FMath::Abs(L.La - L.Lb) + 0.12f * FMath::Min(L.La, L.Lb);
	FVector A = E - C1;
	const FVector Ln = Line / FMath::Max(Dist, 1.f);
	// Near full extension the lowest segment turns into the line of the leg, softly: a knee must never snap straight.
	const float D0 = (float)FVector::Dist(A, H), Soft0 = 0.92f * Far, SoftR = 0.075f * Far;
	const FQuat Full = L.bTwo ? FQuat::Identity : FQuat::FindBetweenNormals(C1.GetSafeNormal(), Ln);
	float Straight = 0.f;
	if (!L.bTwo && D0 > Soft0)
	{
		const float Goal = Soft0 + SoftR * (1.f - FMath::Exp(-(D0 - Soft0) / SoftR));
		float Lo = 0.f, Hi = 1.f;
		for (int32 it = 0; it < 10; ++it)
		{
			const float M = 0.5f * (Lo + Hi);
			(FVector::Dist(E - FQuat::Slerp(FQuat::Identity, Full, M).RotateVector(C1), H) > Goal ? Lo : Hi) = M;
		}
		Straight = Hi;
	}
	if (!L.bTwo)
	{
		// It straightens at once when it must and folds back gently.
		Align[i] = bFirst || F.bTeleport ? Straight : FMath::Max(Straight, Align[i] * FMath::Exp(-9.f * F.Dt));
		C1 = FQuat::Slerp(FQuat::Identity, Full, Align[i]).RotateVector(C1);
		A = E - C1;
	}
	if (!L.bTwo && FVector::Dist(A, H) < Near)
	{
		float Lo = 0.f, Hi = 1.6f;
		for (int32 it = 0; it < 10; ++it)
		{
			const float M = 0.5f * (Lo + Hi);
			(FVector::Dist(E - FQuat(N, (L.bFront ? M : -M)).RotateVector(C1), H) < Near ? Lo : Hi) = M;
		}
		C1 = FQuat(N, (L.bFront ? Hi : -Hi)).RotateVector(C1);
		A = E - C1;
	}
	FVector Ha = A - H;
	float R = (float)Ha.Size();
	const FVector U = Ha / FMath::Max(R, 0.1f);
	if (R > Far) { A = H + U * Far; R = Far; }
	const float X = (L.La * L.La - L.Lb * L.Lb + R * R) / (2.f * FMath::Max(R, 1.f));
	const float Y = FMath::Sqrt(FMath::Max(0.f, L.La * L.La - X * X));
	FVector Pole = Ql.RotateVector(L.Pole);
	Pole = (Pole - U * FVector::DotProduct(Pole, U)).GetSafeNormal(UE_SMALL_NUMBER, Fw);
	const FVector K = H + U * X + Pole * Y;

	Set(L.A, DbTurn(L.Knee - L.Hip, L.N0, K - H, N), H);
	Set(L.B, DbTurn(L.Ankle - L.Knee, L.N0, A - K, N), K);
	if (!L.bTwo) Set(L.C, DbTurn(L.Foot - L.Ankle, L.N0, E - A, N), A);
	Set(L.End, Qf, E);
	Done[L.A] = Done[L.B] = Done[L.C] = Done[L.End] = 1;
	if (L.Tip >= 0)
	{
		const float Curl = Ls.bSwing ? (Ls.S < 0.3f ? 0.6f : -0.35f) * Ls.Peel : Ls.bHeld ? -8.f : 0.f;
		Set(L.Tip, Qf * DbRot(0.f, Curl), Child(L.End, L.Toe));
		Done[L.Tip] = 1;
	}
	if (!Ls.bSwing && !Ls.bHeld) FootError = FMath::Max(FootError, FMath::Abs((float)FVector::Dist(E, A) - L.Lc));
}

void FDinoPose::SolveArm(const FDinoBodyFrame& F, int32 i, float Blend)
{
	// Arms that carry nothing hang from the chest, folded a little, and swing with the stride.
	const FDinoLegRig& L = D->Leg[i];
	const int32 Gp = L.Girdle >= 0 ? D->Parent[L.Girdle] : D->Parent[L.A];
	Ensure(Gp);
	const bool bTiny = D->bBiped;
	const float Sw = FMath::Sin((float)(2.0 * PI * FMath::Frac(F.Phase)) + (L.Side > 0 ? 0.f : PI)) * FMath::Min(F.SpeedRel, 2.f);
	const float Pull = bTiny ? 0.f : 1.f;
	const FQuat Qg = Q[Gp];
	FQuat Qa = Qg * DbRot(0.f, (bTiny ? 5.f : 4.f) * Sw - 31.f * Pull - 4.f * DbSat(F.SpeedRel - 1.f));
	FQuat Qb = Qa * DbRot(0.f, (bTiny ? 4.f : -2.f) * Sw + 89.f * Pull);
	FQuat Qd = Qb * DbRot(0.f, -86.f * Pull);
	const float Brace = D->Tn(TEXT("rest_brace"), 0.f) * FMath::SmoothStep(.186f,.888f,Down.X);
	if (Brace > 0.f)
	{
		// Once the belly is near the earth, straighten the upper arm and
		// extend the palm in front of the chest. Let the wrist follow the slope.
		const FVector Base = Child(Gp,L.Hip);
		const FQuat ToWorld(FVector::ZAxisVector,FMath::DegreesToRadians(F.Yaw));
		const FVector MapP = F.Pos + ToWorld.RotateVector(Base + FVector(.211f*D->HipH,0,0))*F.Scale;
		const float Floor = (F.Ground.Height(MapP.X,MapP.Y)-F.Pos.Z)/F.Scale;
		const float Diff = (float)(Floor-Base.Z) / D->HipH + .23f;
		const float Raise = FMath::Clamp(Diff*172.f,-16.f,29.f) + D->Tn(TEXT("rest_lift"), 0.f);
		Qa = FQuat::Slerp(Qa,Qg*DbRot(0.f,39.f,5.f*L.Side),Brace);
		Qb = FQuat::Slerp(Qb,Qg*DbRot(0.f,68.f+Raise),Brace);
		Qd = FQuat::Slerp(Qd,Qg*DbRot(0.f,65.5f+.75f*Raise),Brace);
	}
	const float Wing = D->Tn(TEXT("wing"), 0.f);
	if (Wing > 0.f)
	{
		// In the folded wing the upper arm and hand point aft, the ulna
		// forward. Unfold the elbow away from the ribs before the wrist.
		const float Side = L.Side;
		const float Open = DbSat(Wings.X * Wing * (1.f - .016f * LeanS.X * Side));
		const float Fan = Open * (.58f + .42f * Open);
		const float Raise = -18.f * F.Want.Down;
		Qa = Qg * DbRot(Side * (18.f - 50.f * Open), 2.4f * Sw - 21.f * Open + Raise);
		Qb = Qg * DbRot(Side * (-23.f + 57.f * Open), 5.f + 2.7f * Sw + 10.f * Open, Side * 18.f * Open);
		Qd = Qg * DbRot(Side * (16.f - 61.f * Fan), 2.2f * Sw - 11.f * Open + .48f * Raise, -Side * 22.f * Fan);
	}
	const int32 Ids[4] = { L.A, L.B, L.C, L.bTwo ? INDEX_NONE : L.End };
	const FQuat Qs[4] = { Qa, Qb, Qd, Qd * DbRot(0.f, -20.f * Pull) };
	const FVector Rs[4] = { L.Hip, L.Knee, L.Ankle, L.Foot };
	int32 Pa = Gp;
	if (L.Girdle >= 0)
	{
		if (!Done[L.Girdle]) Q[L.Girdle] = Qg;
		else Q[L.Girdle] = FQuat::Slerp(Q[L.Girdle], Qg, Blend);
		T[L.Girdle] = Child(Gp, D->Ref[L.Girdle].GetLocation());
		Done[L.Girdle] = 1;
		Pa = L.Girdle;
	}
	for (int32 k = 0; k < 4; ++k)
	{
		const int32 b = Ids[k];
		if (b < 0) continue;
		const FQuat R = Done[b] ? FQuat::Slerp(Q[b], Qs[k], Blend) : Qs[k];
		Set(b, R, Child(Pa, Rs[k]));
		Done[b] = 1;
		Pa = b;
	}
	if (L.Tip >= 0)
	{
		const FQuat TipRot = Done[L.Tip] ? FQuat::Slerp(Q[L.Tip], Q[L.End], Blend) : Q[L.End];
		Set(L.Tip, TipRot, Child(L.End, L.Toe));
		Done[L.Tip] = 1;
	}
	const auto& Plumes = D->FlightFeathers[i & 1];
	if (Plumes.Num())
	{
		// The proximal shafts follow the ulna in translation, the distal
		// shafts the folded hand. Twist runs continuously across the wrist.
		const float Open = DbSat(Wings.X * Wing * (1.f - .016f * LeanS.X * L.Side));
		for (int32 K = 0; K < Plumes.Num(); ++K)
		{
			const int32 B = Plumes[K];
			const float U = (K + .5f) / Plumes.Num();
			// The display fans down from the leading edge. Roll the inner
			// secondaries to show their broad side as the elbow opens.
			const float Spread = FMath::Lerp(-5.f, -78.f, FMath::SmoothStep(.04f, 1.f, U));
			const float Angle = FMath::Lerp(2.f, -2.f, U) + Spread * Open;
			const float Curve = 44.f + 18.f * FMath::Sin(PI * U) - 22.f * U;
			const float Pitch = 2.f * Sw + Curve * Open - 9.f * F.Want.Down;
			const FQuat R = Qg * DbRot(Angle * L.Side, Pitch, (-115.f + 102.f * U) * L.Side * Open);
			Set(B, R, Child(D->Parent[B], D->Ref[B].GetLocation()));
			Done[B] = 1;
		}
	}
}

void FDinoPose::SolveTail(const FDinoBodyFrame& F)
{
	const int32 N = D->Tail.Num();
	if (!N) return;
	const FQuat ToWorld(FVector::ZAxisVector, FMath::DegreesToRadians(F.Yaw)), ToModel = ToWorld.Inverse();
	const float Sz = 1.f / FMath::Sqrt(F.Scale), Dt = F.Dt;
	const bool bSnap = bFirst || F.bTeleport;
	auto Go = [&](FSpring& X, float To, float H) { if (bSnap) { X.X = To; X.V = 0.f; } else X.To(To, H, Dt); return X.X; };
	Go(TailR, F.Want.TailRaise * D->TailUp + D->TailCarry, D->TailHz * Sz);
	const float Snap = DbSat(F.Want.TailSnap);
	Go(TailY, F.Want.TailYaw, 2.6f * D->TailHz * Sz * (1.f + 1.4f * Snap));
	// Ossified tendons: the last joints of a club bearer do not bend.
	const int32 Bend = FMath::Max(1, N - FMath::RoundToInt(D->Tn(TEXT("tail_fused"),0.f)));
	SwishPhase += Dt * 0.42 * Sz * (1.0 + 0.8 * F.Want.ShakeBody / 5.0);
	const float Ph = (float)(2.0 * PI * FMath::Frac(F.Phase)), Sp = FMath::Min(F.SpeedRel, 1.7f);
	const float TailLen = (float)FVector::Dist(D->Ref[D->Tail[0]].GetLocation(), D->Ref[D->Tail.Last()].GetLocation()) * F.Scale;
	const float RootR = D->Tn(TEXT("tail_base_depth"),.23f);
	const float LastR = D->Tn(TEXT("tail_end_depth"),.06f);
	const auto Ventral = [&](float Along)
	{
		const float W = FMath::Pow(1.f-DbSat(Along/FMath::Max(1,N-1)),1.74f);
		return D->HipH * F.Scale * FMath::Lerp(LastR,RootR,W);
	};
	int32 Prev = D->Parent[D->Tail[0]];
	Ensure(Prev);
	// A long balancing tail stays close to the horizon when the head
	// reaches for a stream. Spread the correction over the proximal joints.
	const float Counter = D->Tn(TEXT("tail_level"),0.f) * (1.f - F.Gone);
	const float PelvicPitch = Counter > 0.f ? (float)Q[Prev].RotateVector(FVector::XAxisVector).Rotation().Pitch : 0.f;
	const int32 Sub = FMath::Clamp(FMath::CeilToInt(Dt * 120.f - 0.01f), 1, 24);
	const float H = Dt / Sub;
	for (int32 k = 0; k < N; ++k)
	{
		const int32 b = D->Tail[k];
		const FVector R0 = D->Ref[b].GetLocation();
		const FVector RefDir = (k + 1 < N ? D->Ref[D->Tail[k + 1]].GetLocation() - R0 : D->Ref[b].GetRotation().GetAxisX()).GetSafeNormal();
		const FVector Pos = Child(Prev, R0);
		const float U = FMath::Min(1.f, (float)k / FMath::Max(1, Bend - 1));
		const bool bFused = k >= Bend;
		const float Yaw = bFused ? 0.f : (D->TailSway * Sp * FMath::Sin(Ph - 0.45f * k) + 13.f * F.Want.TailSwish * FMath::Sin((float)(2.0 * PI * FMath::Frac(SwishPhase)) - 0.55f * k) * (0.6f + 0.8f * U)) * 3.f / Bend + TailY.X * (0.5f + U) / Bend
			+ F.Want.ShakeBody * 1.2f * FMath::Sin((float)F.Time * 17.f * Sz - 2.4f - 0.5f * k) * 3.f / Bend;
		// At rest the long caudal tendons relax first at the base. The
		// floor constraint below supports the distal links individually.
		const float Rest = k<5 ? (.28f-.04f*k)*D->Tn(TEXT("rest_tail"),0.f)*DbSat(Down.X) : 0.f;
		const float Drag = F.Gone * 22.f / N + Rest;
		const float Level = k<4 ? Counter * PelvicPitch * (.4f - .1f*k) : 0.f;
		FVector Goal = (bFused ? Q[Prev] : Q[Prev] * DbRot(Yaw, -(TailR.X / Bend) + Drag - Level)).RotateVector(RefDir);
		// A tail does not go through the ground.
		const float Len = k + 1 < N ? (float)FVector::Dist(R0, D->Ref[D->Tail[k + 1]].GetLocation()) : 0.12f * D->HipH;
		const FVector StartW = F.Pos + ToWorld.RotateVector(Pos) * F.Scale;
		const float Segment = Len*F.Scale;
		// The underside meets the ground before the vertebrae. Anticipate the
		// contact over several links, then enforce it again after spring lag.
		auto Floor = [&](FVector& Direction, float Ahead)
		{
			const float Span = Segment*Ahead;
			const FVector End = StartW + Direction*Span;
			const float Z = F.Ground.Height(End.X,End.Y) + Ventral(k+Ahead);
			if (End.Z >= Z) return false;
			const double Rise = FMath::Clamp((Z-StartW.Z)/FMath::Max(Span,.1f),-.995,.995);
			const double LenXY = FMath::Sqrt((1.-Rise*Rise)/FMath::Max(Direction.SizeSquared2D(),1.e-6));
			Direction.X *= LenXY;
			Direction.Y *= LenXY;
			Direction.Z = Rise;
			return true;
		};
		FVector Gw = ToWorld.RotateVector(Goal);
		Floor(Gw,FMath::Min(2.6f,float(N-k)));
		FVector &Dir = TailDir[k], &Vel = TailVel[k];
		if (bFused) { Dir = Gw; Vel = FVector::ZeroVector; }
		else if (bSnap || Dt <= 0.f) { if (bSnap || Dir.IsZero()) { Dir = Gw; Vel = FVector::ZeroVector; } }
		else
		{
			const double Wn = 2.0 * PI * D->TailHz * Sz * (1.9 - 0.8 * U) * (1.0 + 0.8 * F.Tension) * (1.0 + 1.3 * Snap);
			const FVector Inert = -F.Acc * (0.35 / FMath::Max(TailLen, 50.f));
			for (int32 s = 0; s < Sub; ++s)
			{
				FVector Ac = (Gw - Dir) * (Wn * Wn) - Vel * (2.0 * D->TailDamp * Wn) + Inert;
				Vel += Ac * H;
				Vel -= Dir * FVector::DotProduct(Vel, Dir);
				Dir = (Dir + Vel * H).GetSafeNormal(UE_SMALL_NUMBER, Gw);
			}
		}
		if (Floor(Dir,1.f))
		{
			if (Vel.Z < 0.) Vel.Z = 0.;
			Vel -= Dir*FVector::DotProduct(Dir,Vel);
		}
		const FVector Dm = ToModel.RotateVector(Dir);
		Set(b, FQuat::FindBetweenNormals(Q[Prev].RotateVector(RefDir), Dm) * Q[Prev], Pos);
		Done[b] = 1;
		Prev = b;
	}
}

void FDinoPose::Soft(const FDinoBodyFrame& F)
{
	// Belly, throat and muscles are weights on springs: they lag, overshoot and ripple when a foot lands.
	const FQuat ToWorld(FVector::ZAxisVector, FMath::DegreesToRadians(F.Yaw)), ToModel = ToWorld.Inverse();
	const float Sz = 1.f / FMath::Sqrt(F.Scale), Dt = F.Dt, Br = FMath::Sin((float)(2.0 * PI * FMath::Frac(F.BreathPhase)));
	const int32 Sub = FMath::Clamp(FMath::CeilToInt(Dt * 240.f - 0.01f), 1, 48);
	const float H = Dt / Sub;
	float Thump = 0.f;
	for (const FDinoLegState& L : F.Leg) if (!L.bSwing && !L.bHeld && L.Since <= Dt + 1e-4f) Thump = FMath::Max(Thump, L.Pulse);
	for (int32 j = 0; j < D->Jiggles.Num(); ++j)
	{
		const FDinoJiggle& J = D->Jiggles[j];
		const FVector Rest = T[J.Bone], W = F.Pos + ToWorld.RotateVector(Rest) * F.Scale;
		FVector &P = SoftPos[j], &V = SoftVel[j];
		if (bFirst || F.bTeleport || FVector::DistSquared(P, W) > FMath::Square(3.0 * J.Max * F.Scale + 200.0)) { P = W; V = F.Vel; }
		else if (Dt > 0.f)
		{
			const FVector P0 = LastSoft.IsValidIndex(j) ? LastSoft[j] : W, Vt = (W - P0) / Dt;
			const double Wn = 2.0 * PI * J.Hz * Sz;
			V.Z -= Thump * 26.0 * FMath::Sqrt(F.Scale);      // the step runs up the leg and shakes the soft parts
			for (int32 s = 0; s < Sub; ++s)
			{
				const FVector G = FMath::Lerp(P0, W, (double)(s + 1) / Sub);
				V += ((G - P) * (Wn * Wn) - (V - Vt) * (2.0 * J.Damp * Wn)) * H;
				P += V * H;
			}
		}
		if (!LastSoft.IsValidIndex(j)) LastSoft.SetNumZeroed(j + 1);
		LastSoft[j] = W;
		FVector Off = ToModel.RotateVector(P - W) / F.Scale * J.Gain;
		Off = Off.GetClampedToMaxSize(J.Max);
		if (J.Bone == D->Belly) Off.Z -= D->BreathCm * (0.6f + 0.6f * F.Exertion) * Br;
		if (J.Bone == D->Throat) Off.Z -= 0.018f * D->HipH * F.Want.Swallow;
		if (J.Bone == D->Chest) Off += FVector(0.2, 0, -0.6) * (D->BreathCm * (0.5f + 0.5f * F.Exertion) * Br);
		T[J.Bone] = Rest + Off;
	}
	for (const FDinoSpeciesData::FBulge& B : D->Bulges)
	{
		// Muscles swell under load and when the joint is bent.
		const FDinoLegState& L = F.Leg[B.Leg];
		const int32 Pa = D->Parent[B.Bone];
		T[B.Bone] += Q[Pa].RotateVector(B.Dir) * (B.Cm * (0.9f * L.Load - 0.45f + 0.8f * FMath::Min(L.Pulse, 1.5f) + (L.bSwing ? 0.5f * FMath::Sin(PI * L.S) : 0.f)));
	}
}
