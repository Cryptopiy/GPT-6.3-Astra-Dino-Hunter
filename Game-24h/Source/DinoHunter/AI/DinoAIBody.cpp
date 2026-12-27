#include "AI/DinoAIBody.h"
#include "AI/DinoAIMap.h"
#include "AI/DinoAIParams.h"

struct FAiActInfo { const TCHAR* Name; float Seconds; bool bLoop; };
static const FAiActInfo GAiActs[int32(EDinoAct::Num)] = {
	{ TEXT("none"), 0, false }, { TEXT("graze"), 8, true }, { TEXT("browse"), 8, true }, { TEXT("drink"), 8, true }, { TEXT("chew"), 5, true }, { TEXT("sniff_ground"), 4, true }, { TEXT("sniff_air"), 4, true }, { TEXT("listen"), 5, true },
	{ TEXT("rear_up"), 6, false }, { TEXT("call"), 2.5f, false }, { TEXT("alarm_call"), 2.f, false }, { TEXT("snort"), 1.4f, false }, { TEXT("paw"), 3.f, false }, { TEXT("threat"), 3.f, true }, { TEXT("horn_thrust"), 1.3f, false }, { TEXT("tail_swing"), 2.9f, false },
	{ TEXT("crouch"), 6, true }, { TEXT("shake"), 2.2f, false }, { TEXT("scratch"), 9, true }, { TEXT("wallow"), 25, true }, { TEXT("lie"), 60, true }, { TEXT("sleep"), 120, true }, { TEXT("get_up"), 4.5f, false }, { TEXT("head_push"), 5, true }, { TEXT("flank_butt"), 1.6f, false },
	{ TEXT("pounce"), 1.4f, false }, { TEXT("bite"), 1.2f, false }, { TEXT("eat"), 10, true }, { TEXT("stretch"), 3.f, false }, { TEXT("stumble"), 2.2f, false }, { TEXT("rumble"), 3.5f, false } };
const TCHAR* IDinoBody::ActName(EDinoAct A) { return GAiActs[int32(A)].Name; }
float IDinoBody::ActSeconds(EDinoAct A) { return GAiActs[int32(A)].Seconds; }
bool IDinoBody::Loops(EDinoAct A) { return GAiActs[int32(A)].bLoop; }

void FDinoPointBody::Act(EDinoAct A, const FDinoActArgs& Args) { Current = A; Left = Args.Seconds > 0 ? Args.Seconds : ActSeconds(A); }

FVector FDinoPointBody::Eye() const
{
	const bool bLow = Current == EDinoAct::Graze || Current == EDinoAct::Drink || Current == EDinoAct::SniffGround || Current == EDinoAct::Eat || Current == EDinoAct::Sleep || Current == EDinoAct::Lie || Current == EDinoAct::Wallow;
	const FVector2D F(FMath::Cos(FMath::DegreesToRadians(Yaw)), FMath::Sin(FMath::DegreesToRadians(Yaw)));
	return Pos + FVector(F.X, F.Y, 0) * P->Length * 32.0 * Scale + FVector(0, 0, (Current == EDinoAct::RearUp ? P->EyeHeight * 1.6f : bLow ? P->EyeLow : P->EyeHeight) * 100.0 * Scale);
}

void FDinoPointBody::Drive(const FDinoWish& W, float Dt)
{
	if (Left > 0 && (Left -= Dt) <= 0) Current = EDinoAct::None;
	if (Bleed > 0) Blood = FMath::Min(1.f, Blood + Bleed * Dt);
	const bool bDown = Current == EDinoAct::Lie || Current == EDinoAct::Sleep || Current == EDinoAct::GetUp || Current == EDinoAct::Stumble || Current == EDinoAct::Wallow;
	float Sp = SpeedMs(), Want = bDown ? 0.f : float(W.Vel.Size());
	Want = FMath::Min(Want, P->Run * 1.1f * SpeedFactor());
	const float Water = Map ? Map->DepthAt(FVector2D(Pos)) * 0.01f : 0.f; if (Water > 0.15f) Want *= FMath::Clamp(1.f - 0.45f * Water / (P->EyeHeight * 0.6f), 0.3f, 1.f);
	// heading: slow giants turn by stepping, runners are limited by grip
	float Target = Yaw; if (Want > 0.05f && !W.bFace) Target = float(FMath::RadiansToDegrees(FMath::Atan2(W.Vel.Y, W.Vel.X))); else if (W.bFace) Target = W.FaceYaw;
	const float Stand = P->TurnStand * (1.f + 1.2f * W.Urgency); float MaxRate = Sp > 0.7f ? FMath::Min(Stand * 1.5f, FMath::RadiansToDegrees(P->LatAccel * (0.7f + 0.6f * W.Urgency) / Sp)) : Stand;
	if (W.YawRate > 0) MaxRate = FMath::Min(MaxRate, W.YawRate);
	if (bDown) MaxRate = 0;
	const float Err = FMath::FindDeltaAngleDegrees(Yaw, Target); const float WantRate = FMath::Clamp(Err * 1.8f, -MaxRate, MaxRate);
	YawVel = FMath::FInterpTo(YawVel, WantRate, Dt, 5.f); if (FMath::Abs(YawVel * Dt) > FMath::Abs(Err)) YawVel = Dt > 0 ? Err / Dt : 0;
	Yaw = FRotator::NormalizeAxis(Yaw + YawVel * Dt);
	const float Off = FMath::Abs(FMath::FindDeltaAngleDegrees(Yaw, Target));
	if (!W.bFace) Want *= FMath::Clamp(1.25f - Off / 75.f, Sp > 2.f ? 0.45f : 0.f, 1.f); // turns first, then walks
	const float Acc = Want > Sp ? P->Accel * (0.7f + 1.3f * W.Urgency) : P->Brake; Sp += FMath::Clamp(Want - Sp, -Acc * Dt, Acc * Dt);
	FVector2D Dir(FMath::Cos(FMath::DegreesToRadians(Yaw)), FMath::Sin(FMath::DegreesToRadians(Yaw)));
	if (W.bFace && Want > 0.05f) Dir = W.Vel.GetSafeNormal();
	FVector2D Step = Dir * (Sp * 100.0 * Dt), Q = FVector2D(Pos) + Step;
	for (const FDinoAITrunk& T : Near)
	{
		if (T.SteppedOverBy(P->Height * Scale)) continue;
		const double R = T.R + P->Width * 42.0 * Scale; const FVector2D D = Q - T.P; const double L = D.Size();
		if (L < R && L > 1.0 && T.R > (P->Mass > 2000.f && Sp < 1.5f ? 28.f : 9.f)) { Q = T.P + D * (R / L); if (Sp > 1.5f) { ++Bumps; Sp *= FMath::Max(0.f, 1.f - 3.f * Dt); } }
	}
	if (Passable && !Passable(Q) && Passable(FVector2D(Pos)))
	{
		const FVector2D Qx(Q.X, Pos.Y), Qy(Pos.X, Q.Y); ++Bumps;
		if (Passable(Qx)) Q = Qx; else if (Passable(Qy)) Q = Qy; else { Q = FVector2D(Pos); }
		Sp *= FMath::Max(0.f, 1.f - 4.f * Dt);
	}
	Vel = Dir * Sp; Pos.X = Q.X; Pos.Y = Q.Y; if (Map) Pos.Z = Map->HeightAt(Q);
}
