#include "DinoBodyTest.h"

namespace
{
	FVector DbDirYaw(float Y) { return FRotator(0, Y, 0).Vector(); }
	struct FDbPart { const TCHAR* Name; float Len; };
	const FDbPart DbParts[] = { { TEXT("idle"), 5 }, { TEXT("walk"), 7 }, { TEXT("graze"), 14 }, { TEXT("look"), 7 }, { TEXT("drink"), 13 }, { TEXT("sniff"), 5.5f }, { TEXT("alert"), 5 }, { TEXT("call"), 4 },
		{ TEXT("threat"), 4.5f }, { TEXT("paw"), 6 }, { TEXT("attack"), 3.5f }, { TEXT("turn"), 7 }, { TEXT("shake"), 3.5f }, { TEXT("scratch"), 6 }, { TEXT("run"), 7 }, { TEXT("flinch"), 2.5f }, { TEXT("lie"), 18 }, { TEXT("getup"), 6 } };
}

TArray<FString> FDinoBodyTest::Names()
{
	return { TEXT("walk"), TEXT("fast"), TEXT("trot"), TEXT("run"), TEXT("gears"), TEXT("turn"), TEXT("spot"), TEXT("stop"), TEXT("back"), TEXT("slope"), TEXT("down"), TEXT("bumps"), TEXT("wade"), TEXT("limp"),
		TEXT("drink"), TEXT("graze"), TEXT("alert"), TEXT("call"), TEXT("threat"), TEXT("paw"), TEXT("attack"), TEXT("shake"), TEXT("scratch"), TEXT("lie"), TEXT("flinch"), TEXT("die") };
}

float FDinoBodyTest::Seconds(const FString& N, const FDinoSpeciesData& D)
{
	if (N == TEXT("acts")) return ActsSeconds();
	if (N == TEXT("gears")) return 22.f;
	if (N == TEXT("lie")) return 18.f;
	if (N == TEXT("graze") || N == TEXT("drink")) return 16.f;
	if (N == TEXT("attack") || N == TEXT("flinch") || N == TEXT("call") || N == TEXT("threat") || N == TEXT("shake")) return 5.f;
	return 10.f;
}

void FDinoBodyTest::SetGround(const FString& N, const FDinoSpeciesData& D, FDinoGroundProbe& G)
{
	using E = FDinoGroundProbe::EMode;
	G.Mode = E::Flat;
	if (N == TEXT("slope")) { G.Mode = E::Slope; G.Param = 18.f; }
	if (N == TEXT("down")) { G.Mode = E::Slope; G.Param = -18.f; }
	if (N == TEXT("bumps")) { G.Mode = E::Bumps; G.Param = 0.11f * D.HipH; }
	if (N == TEXT("wade") || N == TEXT("drink")) { G.Mode = E::Water; G.Param = N == TEXT("wade") ? 0.42f * D.HipH : 0.15f * D.HipH; }
}

bool FDinoBodyTest::Drive(const FString& N, float T, float Yaw, const FDinoBody& B, FDinoMotionCommand& C)
{
	C = FDinoMotionCommand();
	const FDinoSpeciesData& D = *B.D;
	const float RS = FMath::Sqrt(B.F.Scale), Walk = D.WalkSpeed * RS, Run = D.RunSpeed * RS;
	auto Go = [&](float Speed, float Y, float Urg) { C.MoveDir = DbDirYaw(Yaw + Y); C.SpeedMS = Speed; C.Urgency = Urg; };
	auto ActAt = [&](EDinoAct A, float From = 1.f) { if (T > From) { C.Act = A; C.Urgency = 0.5f; } };
	const float Len = Seconds(N, D);
	if (N == TEXT("acts")) { DriveActs(T, Yaw, B, C); return T < Len; }
	if (N == TEXT("walk") || N == TEXT("bumps") || N == TEXT("slope") || N == TEXT("down")) { if (T > 0.5f) Go(Walk, 0, 0.3f); }
	else if (N == TEXT("fast")) { if (T > 0.5f) Go(Walk * 2.f, 0, 0.4f); }
	else if (N == TEXT("trot")) { if (T > 0.5f) Go(0.60f * Run, 0, 0.7f); }
	else if (N == TEXT("run")) { if (T > 0.5f) Go(Run * 1.15f, 0, 1.f); C.Tension = 1.f; }
	else if (N == TEXT("gears")) { if (T > 0.5f) Go(T < 6 ? Walk : T < 10 ? 2 * Walk : T < 14 ? 0.6f * Run : T < 18 ? 1.15f * Run : 0.f, 0, 0.7f); }
	else if (N == TEXT("turn")) { Go(Walk * 1.2f, FMath::Min(T * 22.f, 150.f), 0.4f); }
	else if (N == TEXT("spot")) { C.bFaceTarget = T > 0.7f; C.FaceYawDeg = Yaw + 130.f; C.Urgency = 0.5f; }
	else if (N == TEXT("stop")) { if (T > 0.5f && T < 5.5f) Go(Walk * 1.6f, 0, 0.5f); }
	else if (N == TEXT("back")) { C.bFaceTarget = true; C.FaceYawDeg = Yaw; if (T > 0.5f) Go(0.5f * Walk, T < 5.5f ? 180.f : 90.f, 0.3f); }
	else if (N == TEXT("wade")) { if (T > 0.3f) Go(Walk * 1.3f, 0, 0.4f); }
	else if (N == TEXT("limp")) { if (T > 0.5f) Go(Walk * 1.3f, 0, 0.5f); }
	else if (N == TEXT("drink")) { if (T < 1.5f) Go(Walk, 0, 0.3f); else ActAt(EDinoAct::Drink, 3.f); }
	else if (N == TEXT("graze")) ActAt(EDinoAct::Graze, 0.8f);
	else if (N == TEXT("alert")) { ActAt(EDinoAct::Alert); C.Tension = T > 1.f ? 0.9f : 0.f; C.LookAt = B.F.Pos + DbDirYaw(Yaw + 40.f) * 3000.0 + FVector(0, 0, 160); C.LookWeight = T > 1.f ? 1.f : 0.f; }
	else if (N == TEXT("rear"))
	{
		if (T < 3.2f) ActAt(EDinoAct::RearUp, 0.8f);
		else if (T < 6.f) ActAt(EDinoAct::Call, 0.8f);
	}
	else if (N == TEXT("call")) ActAt(EDinoAct::Call, 0.8f);
	else if (N == TEXT("threat")) ActAt(EDinoAct::Threat, 0.8f);
	else if (N == TEXT("paw")) ActAt(EDinoAct::PawGround, 0.8f);
	else if (N == TEXT("attack")) { ActAt(EDinoAct::Attack, 1.2f); C.ActTarget = B.F.Pos + DbDirYaw(D.Attack == TEXT("club") ? Yaw + 180.f : Yaw) * (D.Muzzle.X * (D.Attack == TEXT("club") ? 0.9 : 1.2) * B.F.Scale) + FVector(0, 0, 0.5 * D.HipH * B.F.Scale); }
	else if (N == TEXT("shake")) ActAt(EDinoAct::Shake, 0.8f);
	else if (N == TEXT("scratch")) ActAt(EDinoAct::Scratch, 0.8f);
	else if (N == TEXT("lie")) ActAt(T < 11.f ? EDinoAct::LieDown : EDinoAct::GetUp, 0.8f);
	else if (N == TEXT("flinch")) ActAt(EDinoAct::Flinch, 0.8f);
	else if (N == TEXT("die")) { if (T > 0.3f) Go(0.8f * Run, 0, 1.f); }
	return T < Len;
}

float FDinoBodyTest::ActsSeconds() { float S = 0; for (const FDbPart& P : DbParts) S += P.Len; return S; }

FString FDinoBodyTest::DriveActs(float T, float Yaw, const FDinoBody& B, FDinoMotionCommand& C)
{
	C = FDinoMotionCommand();
	C.Urgency = 0.35f;
	const float RS = FMath::Sqrt(B.F.Scale);
	float T0 = 0;
	for (const FDbPart& P : DbParts)
	{
		if (T >= T0 + P.Len) { T0 += P.Len; continue; }
		const FString N = P.Name;
		const float U = T - T0;
		auto A = [&](EDinoAct X) { if (U > 0.15f) C.Act = X; };
		if (N == TEXT("walk")) { if (U < P.Len - 2.f) { C.MoveDir = DbDirYaw(Yaw); C.SpeedMS = B.D->WalkSpeed * RS; } }
		else if (N == TEXT("run")) { if (U < P.Len - 2.5f) { C.MoveDir = DbDirYaw(Yaw); C.SpeedMS = B.D->RunSpeed * RS; C.Urgency = 0.9f; } }
		else if (N == TEXT("turn")) { C.bFaceTarget = true; C.FaceYawDeg = Yaw + 90.f * FMath::Clamp(U / 1.f, 0.f, 1.f) * (U < 3.5f ? 1.f : 0.f); }
		else if (N == TEXT("graze")) A(EDinoAct::Graze);
		else if (N == TEXT("look")) A(EDinoAct::LookAround);
		else if (N == TEXT("drink")) A(EDinoAct::Drink);
		else if (N == TEXT("sniff")) A(EDinoAct::Sniff);
		else if (N == TEXT("alert")) { A(EDinoAct::Alert); C.Tension = 0.9f; }
		else if (N == TEXT("call")) A(EDinoAct::Call);
		else if (N == TEXT("threat")) { A(EDinoAct::Threat); C.Tension = 0.8f; }
		else if (N == TEXT("paw")) { A(EDinoAct::PawGround); C.Tension = 0.8f; }
		else if (N == TEXT("attack")) { A(EDinoAct::Attack); C.Tension = 1.f; }
		else if (N == TEXT("shake")) A(EDinoAct::Shake);
		else if (N == TEXT("scratch")) A(EDinoAct::Scratch);
		else if (N == TEXT("flinch")) A(EDinoAct::Flinch);
		else if (N == TEXT("lie")) A(U < 8.f ? EDinoAct::LieDown : EDinoAct::Sleep);
		return N;
	}
	return TEXT("end");
}
