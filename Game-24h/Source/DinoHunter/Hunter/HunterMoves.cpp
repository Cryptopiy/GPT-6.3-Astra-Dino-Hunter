#include "Hunter/HunterMoves.h"
#include "DinoHunterModule.h"
#include "Dom/JsonObject.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

static FQuat Turn(const FVector& PitchYawRoll) { return FRotator(PitchYawRoll.X, PitchYawRoll.Y, PitchYawRoll.Z).Quaternion(); }
static float Smooth(float A, float B, float T) { return FMath::SmoothStep(A, B, T); }

FHunterMoves& FHunterMoves::Data() { static FHunterMoves M; static bool bRead = false; if (!bRead) { bRead = true; M.Load(); } return M; }

void FHunterMoves::Load()
{
	FString Text; TSharedPtr<FJsonObject> Root;
	const FString File = FPaths::ProjectContentDir() / TEXT("Data/fp/moves.json");
	if (!FFileHelper::LoadFileToString(Text, *File) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root) { UE_LOG(LogDino, Error, TEXT("[FP] cannot read %s"), *File); return; }
	Poses.Reset(); Tracks.Reset(); Impulses.Reset(); Head.Reset(); Inspect.Reset();
	auto Six = [](const TArray<TSharedPtr<FJsonValue>>& A, int32 At) { FVector6 R; for (int32 i = 0; i < 6 && At + i < A.Num(); ++i) (i < 3 ? R.P : R.R)[i % 3] = A[At + i]->AsNumber(); return R; };
	const TSharedPtr<FJsonObject>* O = nullptr;
	if (Root->TryGetObjectField(TEXT("poses"), O)) for (const auto& K : (*O)->Values) Poses.Add(FName(*FString(K.Key)), Six(K.Value->AsArray(), 0));
	if (Root->TryGetObjectField(TEXT("tracks"), O)) for (const auto& K : (*O)->Values)
		for (const auto& Row : K.Value->AsArray()) { const auto& A = Row->AsArray(); FKeyRow R; R.T = float(A[0]->AsNumber()); const FVector6 S = Six(A, 1); for (int32 i = 0; i < 3; ++i) { R.V[i] = S.P[i]; R.V[i + 3] = S.R[i]; } Tracks.FindOrAdd(FName(*FString(K.Key))).Add(R); }
	if (Root->TryGetObjectField(TEXT("impulses"), O)) for (const auto& K : (*O)->Values)
	{
		const TArray<TSharedPtr<FJsonValue>>* A;
		if (K.Value->AsObject()->TryGetArrayField(TEXT("rifle"), A)) Impulses.Add(FName(*FString(K.Key)), Six(*A, 0));
		if (K.Value->AsObject()->TryGetArrayField(TEXT("head"), A)) Head.Add(FName(*FString(K.Key)), Six(*A, 0).P);
	}
	const TArray<TSharedPtr<FJsonValue>>* Rows;
	if (Root->TryGetArrayField(TEXT("inspect"), Rows)) for (const auto& Row : *Rows)
	{
		const auto& A = Row->AsArray(); FKeyRow R; R.T = float(A[0]->AsNumber()); R.Pose = FName(*A[1]->AsString()); const FVector6 S = Six(A, 2);
		for (int32 i = 0; i < 3; ++i) { R.V[i] = S.P[i]; R.V[i + 3] = S.R[i]; } Inspect.Add(R);
	}
	auto Num = [&](const TCHAR* Sec, const TCHAR* Key, double& Out) { const TSharedPtr<FJsonObject>* S; if (Root->TryGetObjectField(Sec, S)) (*S)->TryGetNumberField(Key, Out); };
	Num(TEXT("follow"), TEXT("hz"), Hz); Num(TEXT("follow"), TEXT("damp"), Damp); Num(TEXT("follow"), TEXT("hz_aimed"), HzAimed); Num(TEXT("jolt"), TEXT("hz"), JHz); Num(TEXT("jolt"), TEXT("damp"), JDamp); Num(TEXT("turn"), TEXT("hz"), THz); Num(TEXT("turn"), TEXT("damp"), TDamp);
	if (Root->TryGetObjectField(TEXT("turn"), O)) for (auto P : { TPair<const TCHAR*, FVector2D*>(TEXT("per_deg_s"), &TurnGain), TPair<const TCHAR*, FVector2D*>(TEXT("max"), &TurnMax) })
	{ const TArray<TSharedPtr<FJsonValue>>* A; if ((*O)->TryGetArrayField(P.Key, A) && A->Num() == 2) *P.Value = FVector2D((*A)[0]->AsNumber(), (*A)[1]->AsNumber()); }
	if (Root->TryGetObjectField(TEXT("steps"), O)) for (auto P : { TPair<const TCHAR*, double*>(TEXT("walk"), WalkSwing), TPair<const TCHAR*, double*>(TEXT("run"), RunSwing) })
	{ const TArray<TSharedPtr<FJsonValue>>* A; if ((*O)->TryGetArrayField(P.Key, A)) for (int32 i = 0; i < 6 && i < A->Num(); ++i) P.Value[i] = (*A)[i]->AsNumber(); }
	UE_LOG(LogDino, Display, TEXT("[FP] moves: %d poses, %d tracks, %d impulses"), Poses.Num(), Tracks.Num(), Impulses.Num());
}

/** monotone cubic through the keys: arcs without overshooting a held key */
FHunterMoves::FVector6 FHunterMoves::Track(FName Name, float T) const
{
	FVector6 Out; const TArray<FKeyRow>* K = Data().Tracks.Find(Name); if (!K || K->Num() < 2) return Out;
	int32 i = 0; while (i < K->Num() - 2 && (*K)[i + 1].T <= T) ++i;
	const FKeyRow& A = (*K)[i]; const FKeyRow& B = (*K)[i + 1]; const double H = FMath::Max(1e-4, double(B.T - A.T)), U = FMath::Clamp((T - A.T) / H, 0., 1.), U2 = U * U, U3 = U2 * U;
	auto Slope = [&](int32 j, int32 c)
	{
		if (j <= 0 || j >= K->Num() - 1) return 0.;
		const FKeyRow& P = (*K)[j - 1]; const FKeyRow& M = (*K)[j]; const FKeyRow& N = (*K)[j + 1];
		const double D0 = (M.V[c] - P.V[c]) / FMath::Max(1e-4, double(M.T - P.T)), D1 = (N.V[c] - M.V[c]) / FMath::Max(1e-4, double(N.T - M.T));
		return D0 * D1 <= 0. ? 0. : 2. * D0 * D1 / (D0 + D1);
	};
	for (int32 c = 0; c < 6; ++c)
	{
		const double X0 = (2 * U3 - 3 * U2 + 1) * A.V[c] + (U3 - 2 * U2 + U) * H * Slope(i, c) + (3 * U2 - 2 * U3) * B.V[c] + (U3 - U2) * H * Slope(i + 1, c);
		(c < 3 ? Out.P : Out.R)[c % 3] = X0;
	}
	return Out;
}

FHunterMoves::FPose FHunterMoves::Named(FName Name, float HipFov) const
{
	FPose P;
	if (Name == TEXT("hip"))
	{
		// solved from Style/01 by Scripts/fp/frame.py for the supported fields of view
		const double FV = FMath::Clamp((HipFov - 60.) * .05, -.25, 1.35);
		P.Oc = FVector(45.08 - 12.77 * FV + 3.1 * FV * FV, 21.25 + 3.17 * FV, -4.93 - .90 * FV); P.Q = Turn(FVector(.5 - 1.79 * FV, -11.42 + .13 * FV, -8.83 + 1.38 * FV)); return P;
	}
	if (const FVector6* S = Data().Poses.Find(Name))
	{
		P.Oc = S->P; P.Q = Turn(S->R);
		if (Name != TEXT("mid")) P.Oc.X *= .649408 / FMath::Tan(FMath::DegreesToRadians(HipFov * .5));   // the same size in the picture at every field of view
	}
	return P;
}

FVector FHunterMoves::Kick(EHunterRifleEvent E, float Aim, float Scale)
{
	const FName N(*StaticEnum<EHunterRifleEvent>()->GetNameStringByValue(int64(E)));
	if (const FVector6* I = Data().Impulses.Find(N)) { const double K = (1. - .8 * Aim) * Scale; JoltVel.P += I->P * K; JoltVel.R += I->R * K; }
	const FVector* H = Data().Head.Find(N); return H ? *H * (1. - .6 * Aim) : FVector::ZeroVector;
}

void FHunterMoves::InspectHand(float T, float& Knob, float& Lift, float& Travel)
{
	Knob = Smooth(.48f, .58f, T) * (1.f - Smooth(.75f, .86f, T));
	Lift = Smooth(.58f, .63f, T) * (1.f - Smooth(.70f, .75f, T));
	Travel = .30f * Smooth(.63f, .655f, T) * (1.f - Smooth(.68f, .70f, T));
}

FTransform FHunterMoves::Update(float Dt, const FRifleAnimState& S, float AimTime, bool bRaising, float Prone, float HipFov, const FVector2D& TurnRate, const FWalk& Steps, const FVector& ExtraPos, const FRotator& ExtraRot, const FVector& Ocular, float EyeDistance)
{
	const FHunterMoves& D = Data();
	auto Mix = [](const FPose& A, const FPose& B, double T) { FPose P; P.Oc = FMath::Lerp(A.Oc, B.Oc, T); P.Q = FQuat::Slerp(A.Q, B.Q, T); return P; };
	const double A = S.AimBlend, Free = 1. - A;
	const FPose Hip = Mix(Named(TEXT("hip"), HipFov), Named(TEXT("prone"), HipFov), Prone), Mid = Named(TEXT("mid"), HipFov);
	FPose Aim; Aim.Oc = FVector(EyeDistance, 0, 0);
	FPose P = Mix(Mix(Hip, Mid, A), Mix(Mid, Aim, A), A);                              // an arc through the shoulder
	P = Mix(P, Named(TEXT("run"), HipFov), S.SprintBlend * Free); P = Mix(P, Named(TEXT("down"), HipFov), S.LowerBlend * Free);
	P = Mix(P, Mix(Named(TEXT("bolt"), HipFov), Named(TEXT("load"), HipFov), S.LoadBlend), S.WorkBlend * Free);
	const bool bInspect = S.Phase == EHunterRiflePhase::Inspect;
	if (S.InspectBlend > 0.f && D.Inspect.Num() > 1)
	{
		const float T = bInspect ? S.PhaseTime : 1.f; int32 i = 0; while (i < D.Inspect.Num() - 2 && D.Inspect[i + 1].T <= T) ++i;
		auto Key = [&](const FKeyRow& K) { FPose R = K.Pose == TEXT("hip") ? Hip : Named(K.Pose, HipFov); if (const FVector6* B = D.Poses.Find(K.Pose)) R.Q = Turn(B->R + FVector(K.V[3], K.V[4], K.V[5])); R.Oc += FVector(K.V[0], K.V[1], K.V[2]); return R; };
		P = Mix(P, Mix(Key(D.Inspect[i]), Key(D.Inspect[i + 1]), Smooth(D.Inspect[i].T, D.Inspect[i + 1].T, T)), S.InspectBlend * Free);
	}
	FVector6 Add = Track(bRaising ? TEXT("raise") : TEXT("lower"), bRaising ? AimTime : 1.f - AimTime);
	{
		const FVector6 F = Track(FName(*StaticEnum<EHunterRiflePhase>()->GetNameStringByValue(int64(S.Phase))), S.PhaseTime);
		Add.P += F.P * Free; Add.R += F.R * Free;
	}
	const FVector To = P.Oc + Add.P; const FQuat ToQ = P.Q * Turn(Add.R);
	if (!bStarted) { bStarted = true; X = To; Q = ToQ; V = W = FVector::ZeroVector; }

	Rate = FMath::Lerp(TurnRate, Rate, FMath::Exp(-Dt / .045f));
	const FVector2D LagTo(FMath::Clamp(-Rate.X * D.TurnGain.X, -D.TurnMax.X, D.TurnMax.X), FMath::Clamp(-Rate.Y * D.TurnGain.Y, -D.TurnMax.Y, D.TurnMax.Y));
	const int32 N = FMath::Clamp(FMath::CeilToInt32(Dt * 120.f), 1, 12); const double H = FMath::Min(Dt, .1f) / N;
	const double Wf = 2 * PI * FMath::Lerp(D.Hz, D.HzAimed, A), Df = FMath::Lerp(D.Damp, 1., A), Wj = 2 * PI * D.JHz, Wt = 2 * PI * D.THz;
	for (int32 k = 0; k < N; ++k)
	{
		const double Kf = 1. / (1. + 2 * Df * Wf * H + Wf * Wf * H * H), Kj = 1. / (1. + 2 * D.JDamp * Wj * H + Wj * Wj * H * H), Kt = 1. / (1. + 2 * D.TDamp * Wt * H + Wt * Wt * H * H);
		V = (V + (To - X) * (Wf * Wf * H)) * Kf; X += V * H;
		FQuat E = Q.Inverse() * ToQ; E.EnforceShortestArcWith(FQuat::Identity); W = (W + E.ToRotationVector() * (Wf * Wf * H)) * Kf; Q = (Q * FQuat::MakeFromRotationVector(W * H)).GetNormalized();
		JoltVel.P = (JoltVel.P - Jolt.P * (Wj * Wj * H)) * Kj; Jolt.P += JoltVel.P * H; JoltVel.R = (JoltVel.R - Jolt.R * (Wj * Wj * H)) * Kj; Jolt.R += JoltVel.R * H;
		LagVel = (LagVel + (LagTo - Lag) * (Wt * Wt * H)) * Kt; Lag += LagVel * H;
	}
	// on the eye the picture of the lens decides: exactly there
	const float Exact = Smooth(.8f, 1.f, S.AimBlend);
	const FVector Oc = FMath::Lerp(X, P.Oc, double(Exact)); const FQuat Base = FQuat::Slerp(Q, P.Q, Exact);

	// steps: the hands swing in a flat eight, the muzzle comes after them
	const double Ph = Steps.Phase * 2 * PI; double Sw[6];
	const double Wave[6] = { FMath::Sin(Ph), -FMath::Cos(2 * Ph - .5), FMath::Sin(2 * Ph + .5), FMath::Sin(Ph - .7), FMath::Sin(Ph - .35), FMath::Sin(2 * Ph) };
	for (int32 i = 0; i < 6; ++i) Sw[i] = Wave[i] * (D.WalkSwing[i] * Steps.Walk + D.RunSwing[i] * Steps.Run) * Steps.Free;       // y, z, pitch, yaw, roll, x
	const FRotator Soft = ExtraRot + FRotator(Lag.Y * Free + Sw[2], Lag.X * Free + Sw[3], Lag.X * .5 * Free + Sw[4]);
	const FQuat View = Soft.Quaternion() * Base, L = Turn(Jolt.R); const FVector Butt(-26, 0, 0);
	const FVector Origin = Oc + ExtraPos + FVector(Sw[5], Sw[0] - Lag.X * .16 * Free, Sw[1] - Lag.Y * .16 * Free) - View.RotateVector(Ocular) + Jolt.P + View.RotateVector(Butt - L.RotateVector(Butt));
	return FTransform(View * L, Origin);
}

static FAutoConsoleCommand CmdMoves(TEXT("dino.Hunter.Moves"), TEXT("Read Content/Data/fp/moves.json again"), FConsoleCommandDelegate::CreateLambda([] { FHunterMoves::Data().Load(); }));
