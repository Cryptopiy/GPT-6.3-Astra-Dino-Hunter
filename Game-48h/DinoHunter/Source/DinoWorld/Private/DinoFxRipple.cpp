// Sources of rings and wakes, and the window of the ripple field.
#include "DinoFxImpl.h"
#include "DinoEnv.h"
#include "DinoWorldMap.h"

namespace
{
	constexpr float CellCm = 5.f;
	constexpr float RippleCm = CellCm * FDinoGpu::RippleRes;
	constexpr float WaveCms = 130.f;

	FDinoStamp Splat(const FVector2D& P, const FVector2D& Origin, float Radius, float Height, float Velocity, float Foam, float Seed)
	{
		// The Gaussian of RipplePS has faded at the border of the quad: the quad is larger than the limb.
		const float H = FMath::Max(Radius * 1.9f, CellCm * 2.6f) / RippleCm;
		FDinoStamp S;
		S.A = FVector4f((float)((P.X - Origin.X) / RippleCm), (float)((P.Y - Origin.Y) / RippleCm), H, H);
		S.B = FVector4f(1.f, 0.f, 0.f, 3.f);
		S.C = FVector4f(Height, Velocity, Foam, Seed);
		return S;
	}
}

void FDinoFxImpl::Ripple(const FVector& Pos, float Radius, float Strength, float Foam, float Life)
{
	const FVector2D P(Pos.X, Pos.Y);
	// Calls that repeat every frame feed one steady oscillator instead of thousands.
	for (FSource& S : Sources)
	{
		if (!S.bWade && S.Age < S.Life + 0.2f && FVector2D::DistSquared(S.Pos, P) < FMath::Square(FMath::Max(Radius * 0.8f, 6.f)) && S.Since > 0.f)
		{
			S.Pos = P;
			S.Strength = FMath::Max(S.Strength * 0.9f, Strength);
			S.Foam = FMath::Max(S.Foam, Foam);
			S.Life = S.Age + Life;
			return;
		}
	}
	if (Sources.Num() > 220) return;
	FSource& S = Sources.AddDefaulted_GetRef();
	S.Pos = S.Prev = P;
	S.Radius = Radius;
	S.Strength = Strength;
	S.Foam = Foam;
	S.Life = Life;
	S.Freq = WaveCms / FMath::Clamp(Radius * 3.0f, 24.f, 110.f);
}

void FDinoFxImpl::Wade(const FVector& Pos, const FVector& Vel, float Radius)
{
	const FVector2D P(Pos.X, Pos.Y), V(Vel.X, Vel.Y);
	const FVector2f F = FDinoWorldMap::Get().Flow(Pos.X, Pos.Y);
	const FVector2D Rel = V - FVector2D(F.X, F.Y);
	const float Speed = (float)Rel.Size();
	FSource* S = Sources.FindByPredicate([&](const FSource& X) { return X.bWade && FVector2D::DistSquared(X.Pos, P) < FMath::Square(FMath::Max(Radius, 12.f) * 1.4f + V.Size() * 0.06); });
	if (!S)
	{
		if (Sources.Num() > 220) return;
		S = &Sources.AddDefaulted_GetRef();
		S->Prev = P;
		S->bWade = true;
		// A foot that has just broken the surface.
		if (FMath::Abs(Vel.Z) + V.Size() > 90.0) Splash(Pos, Vel * 0.5 + FVector(0, 0, 60), Radius * (0.8f + 0.004f * FMath::Min(300.f, (float)Vel.Size())));
	}
	S->Prev = S->Since > 0.f ? S->Pos : S->Prev;
	S->Pos = P;
	S->Vel = Rel;
	S->Radius = Radius;
	S->Strength = 1.f;
	S->Freq = WaveCms / FMath::Clamp(Radius * 3.2f, 30.f, 130.f);
	S->Life = S->Age + 0.12f;
	S->Foam = FMath::Clamp((Speed - 50.f) / 130.f, 0.f, 1.f);
	// Spray thrown up in front of a fast limb.
	const float Rate = FMath::Clamp((Speed - 110.f) / 180.f, 0.f, 1.5f) * Radius * 0.055f;
	const FVector2D Dir = Rel / FMath::Max(1.f, Speed);
	int32 N = (int32)Rate + (Rng.FRand() < FMath::Frac(Rate) ? 1 : 0);
	const float T = (float)Now();
	for (; N > 0; --N)
	{
		const float Side = R(-1.f, 1.f);
		const FVector2D Off = Dir * Radius * FMath::Sqrt(1.f - Side * Side) + FVector2D(-Dir.Y, Dir.X) * Side * Radius;
		FDinoParticle Q;
		Q.Pos = FVector3f((float)(P.X + Off.X), (float)(P.Y + Off.Y), (float)Pos.Z + R(-1.f, 3.f));
		const FVector2D Out = Dir * R(0.25f, 0.95f) * Speed + FVector2D(-Dir.Y, Dir.X) * Side * Speed * R(0.2f, 0.7f) + FVector2D(F.X, F.Y);
		Q.Vel = FVector3f((float)Out.X, (float)Out.Y, R(0.35f, 1.25f) * Speed * 0.75f + 40.f);
		Q.Time = T - R(0.f, 0.016f);
		Q.FloorZ = (float)Pos.Z - 2.f;
		const bool bSheet = Rng.FRand() < 0.28f;
		Q.Life = bSheet ? R(0.28f, 0.5f) : R(0.45f, 0.9f);
		Q.Size0 = bSheet ? Radius * R(0.25f, 0.45f) : R(0.35f, 1.5f) * (0.6f + Radius * 0.02f);
		Q.Size1 = bSheet ? Radius * R(0.7f, 1.2f) : Q.Size0;
		Q.Cell = bSheet ? (float)Rng.RandRange(0, 3) + (Rng.FRand() < 0.4f ? 12.f : 0.f) : 16.f + Rng.RandRange(0, 15);
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Alpha = bSheet ? R(0.45f, 0.8f) : 1.f;
		Q.Drag = 0.35f;
		Spawn(EDinoLayer::Spray, Q);
	}
}

void FDinoFxImpl::Thump(const FVector& Pos, float MassT)
{
	const FDinoView V = FDinoView::Of(World);
	const float D = (float)FVector::Dist2D(Pos, V.Pos) * 0.01f;
	const float K = MassT / 8.f * FMath::Clamp(1.2f - D / 55.f, 0.f, 1.f);
	if (K <= 0.02f) return;
	// The soil shakes every puddle at once: many small rings around the viewer.
	const FVector2D C(V.Pos.X + V.Dir.X * 500.0, V.Pos.Y + V.Dir.Y * 500.0);
	for (int32 i = 0; i < 70; ++i)
	{
		const FVector P(C.X + R(-900.f, 900.f), C.Y + R(-900.f, 900.f), 0.0);
		Ripple(P, R(5.f, 10.f), K * R(0.10f, 0.28f), 0.f, R(0.35f, 0.7f));
	}
}

void FDinoFxImpl::TickRipples(float Dt, const FDinoView& V)
{
	if (!RippleRT) return;
	// The window looks where something happens in the picture; otherwise a little ahead of the viewer.
	FVector2D Want(V.Pos.X + V.Dir.X * 1300.0, V.Pos.Y + V.Dir.Y * 1300.0);
	double Best = 0.0;
	FVector2D Sum = FVector2D::ZeroVector;
	double Weight = 0.0;
	for (const FSource& S : Sources)
	{
		const FVector2D D(S.Pos.X - V.Pos.X, S.Pos.Y - V.Pos.Y);
		const double L = FMath::Max(300.0, D.Size());
		const double Facing = FVector2D::DotProduct(D / L, FVector2D(V.Dir.X, V.Dir.Y).GetSafeNormal());
		if (L > 3000.0 * V.Zoom * 1.5 || (Facing < 0.4 && L > 700.0)) continue;
		const double W = S.Radius * S.Strength * V.Zoom / L * FMath::Max(0.05, Facing);
		if (W > Best) Best = W;
		Sum += S.Pos * W;
		Weight += W;
	}
	if (Weight > 0.0) Want = Sum / Weight;
	const FVector2D Centre = RippleFocus;
	const bool bJump = FVector2D::DistSquared(Want, Centre) > FMath::Square(RippleCm * 0.8);
	// Moves only when needed: the content is only shifted by whole cells anyway.
	if (bJump || FVector2D::DistSquared(Want, Centre) > FMath::Square(700.0)) RippleFocus = bJump ? Want : Centre + (Want - Centre) * FMath::Min(1.0, Dt * 2.0);

	StepAcc = FMath::Min(StepAcc + Dt, 4.f / 60.f);
	const int32 Steps = FMath::FloorToInt32(StepAcc * 60.f + 0.02f);
	RippleQuiet = Sources.Num() ? 0.f : RippleQuiet + Dt;
	if (Steps <= 0) return;
	StepAcc = FMath::Max(0.f, StepAcc - Steps / 60.f);
	const float StepDt = Steps / 60.f;

	// The field drifts with the current: whole cells are shifted, the rest is put into the origin of the window.
	const FVector2f F = FDinoWorldMap::Get().Flow(RippleFocus.X, RippleFocus.Y);
	RippleDrift += FVector2D(F.X, F.Y) * StepDt;
	FIntPoint Carry(FMath::FloorToInt32(RippleDrift.X / CellCm), FMath::FloorToInt32(RippleDrift.Y / CellCm));
	RippleDrift -= FVector2D(Carry) * CellCm;
	const FIntPoint Cell(FMath::FloorToInt32(RippleFocus.X / CellCm) - FDinoGpu::RippleRes / 2, FMath::FloorToInt32(RippleFocus.Y / CellCm) - FDinoGpu::RippleRes / 2);
	FDinoRippleFrame Fr;
	Fr.bReset = RippleCell.X == MAX_int32 || FMath::Abs(Cell.X - RippleCell.X) + FMath::Abs(Cell.Y - RippleCell.Y) > FDinoGpu::RippleRes;
	Fr.Scroll = Fr.bReset ? FIntPoint::ZeroValue : Cell - RippleCell - Carry;
	RippleCell = Cell;
	const FVector2D Origin = FVector2D(Cell) * CellCm + RippleDrift;

	for (int32 i = Sources.Num() - 1; i >= 0; --i)
	{
		FSource& S = Sources[i];
		const float K = StepDt * 60.f;
		const float Env = FMath::Clamp(S.Age / 0.05f, 0.f, 1.f) * FMath::Clamp((S.Life - S.Age) / 0.35f, 0.f, 1.f);
		S.Phase += StepDt * S.Freq * UE_TWO_PI;
		if (S.bWade)
		{
			const float Speed = (float)S.Vel.Size();
			const FVector2D Dir = S.Vel / FMath::Max(1.f, Speed);
			const float Push = FMath::Clamp(Speed / 220.f, 0.f, 1.3f);
			// Along the way since the last step, so that a fast leg leaves no gaps.
			const int32 N = FMath::Clamp(FMath::CeilToInt32((float)FVector2D::Distance(S.Prev, S.Pos) / FMath::Max(4.f, S.Radius * 0.5f)), 1, 6);
			for (int32 k = 1; k <= N; ++k)
			{
				const FVector2D P = FMath::Lerp(S.Prev, S.Pos, (double)k / N);
				const float Lift = Push * S.Radius * 0.050f * K / N;
				Fr.Splats.Add(Splat(P + Dir * S.Radius * 0.7, Origin, S.Radius, Lift, 0.f, S.Foam * 0.26f * K / N, Rng.FRand()));
				Fr.Splats.Add(Splat(P - Dir * S.Radius * 0.6, Origin, S.Radius * 0.9f, -Lift, 0.f, S.Foam * 0.18f * K / N, Rng.FRand()));
			}
			// Even a quiet leg trembles a little and sends fine rings.
			const float Tremble = 0.045f * S.Radius * (0.35f + Push) * FMath::Sin(S.Phase) * FMath::Min(1.f, S.Age * 3.f);
			Fr.Splats.Add(Splat(S.Pos, Origin, S.Radius * 0.8f, Tremble * K * 0.35f, 0.f, 0.f, 0.f));
		}
		else
		{
			const float Amp = S.Strength * FMath::Min(S.Radius, 40.f) * 0.055f * Env * FMath::Sin(S.Phase);
			Fr.Splats.Add(Splat(S.Pos, Origin, S.Radius, Amp * K, 0.f, S.Foam * 0.25f * K * Env, Rng.FRand()));
		}
		S.Since += StepDt;
		S.Age += StepDt;
		S.Prev = S.Pos;
		if (S.Age > S.Life) Sources.RemoveAtSwap(i);
	}
	// Splats outside of the window cost nothing useful.
	Fr.Splats.RemoveAllSwap([](const FDinoStamp& S) { return S.A.X < -0.05f || S.A.Y < -0.05f || S.A.X > 1.05f || S.A.Y > 1.05f; });

	PushWindow(TEXT("RippleWin"), Origin, RippleCm);
	// Nothing moves: do not spend GPU time.
	if (RippleQuiet > 14.f && !Fr.bReset)
	{
		if (!bRippleClean)
		{
			Fr.bReset = true;
			Fr.Steps = 1;
			FDinoGpu::StepRipples(RippleState, RippleRT, MoveTemp(Fr));
			bRippleClean = true;
		}
		return;
	}
	bRippleClean = false;
	Fr.Steps = Steps;
	Fr.CellCm = CellCm;
	Fr.WaveSpeed = WaveCms;
	FDinoGpu::StepRipples(RippleState, RippleRT, MoveTemp(Fr));
}
