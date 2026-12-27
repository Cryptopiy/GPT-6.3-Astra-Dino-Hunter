#include "AI/DinoAISim.h"
#include "AI/DinoEcosystem.h"
#include "Core/DinoRandom.h"
#include "DinoHunterModule.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

namespace DinoAISimLocal
{
/** A man who hunts: knows roughly where the animals are (tracks), sees, stops when they look, shoots, may miss, may be afraid. */
struct FSimHunter
{
	enum ES { Approach, Still, Aim, After, Follow, Shelter, BackOff, Dead, Stroll, Stand } S = Approach;
	UDinoEcosystem* E = nullptr; int32 Group = 0; FRandomStream R; bool bSneaky = true;
	FVector2D P = FVector2D::ZeroVector, V = FVector2D::ZeroVector; float Yaw = 0; int32 Stance = 0;    // 0 stand 1 crouch 2 prone
	double T = 0, Until = 0, NextStep = 0, NextLook = 0, LastShot = -1e9; float ShootAt = 90, Skill = 0.6f, Brave = 0.5f, SeenFor = 0; int32 Shots = 0, Target = -1, Hits = 0; FVector2D Known = FVector2D::ZeroVector, Tree = FVector2D::ZeroVector; bool bRunning = false; FDinoPathPtr Path; float Ps = 0; double PathAt = -100; bool bShotLoud = false, bArmed = true; float NearTo = 15, Hurt = 0; double NextReact = 0;
	float Height() const { return Stance == 0 ? 1.75f : Stance == 1 ? 1.15f : 0.45f; }
	static float M(const FVector2D& A, const FVector2D& B) { return float(FVector2D::Distance(A, B) * 0.01); }
	FVector Eye() const { return FVector(P, E->Map.HeightAt(P) + Height() * 92.0); }
	float See(const FDinoMind& A) const
	{
		const float D = M(P, A.Pos()); if (D > 420 || D > E->Sky.Visibility * 0.8f) return 0; const float Sight = E->Sight(Eye(), A.Body->Pos + FVector(0, 0, A.P->Height * 65.0 * A.Who.Size));
		return Sight * FMath::Lerp(0.35f, 1.f, FMath::Sqrt(E->Sky.Light)) * FMath::Min(1.f, 160.f * A.P->Height * A.Who.Size / FMath::Max(D, 1.f));
	}
	void View(FDinoManView& W) const { W.bThere = true; W.bAlive = S != Dead; W.Feet = FVector(P, E->Map.HeightAt(P)); W.Eye = Eye(); W.Vel = V; W.Look = FVector2D(1, 0).GetRotated(Yaw); W.bAiming = S == Aim; W.Height = Height(); }
	void Note(const TCHAR* Type, const FString& Tx) { E->LogLines.Add({ E->Now, -2, Type, Tx, P, 0.f }); }

	void Walk(const FVector2D& To, float Speed, float Dt)
	{
		FVector2D Dir = (To - P).GetSafeNormal(); const double Now = E->Now; constexpr int32 Sp = int32(EDinoSpecies::Pachycephalosaurus);
		if (M(To, P) > 12 && Now - PathAt > 4) { FDinoPathQuery Q; Q.Species = Sp; Q.From = P; Q.To = To; Q.Seed = 3; Path = E->Nav.Find(Q); Ps = 0; PathAt = Now; }
		if (Path && Path->P.Num() > 1 && M(To, P) > 8) { Ps = Path->Project(P, Ps); if (Ps < Path->Length - 1) Dir = (Path->At(Ps + 3.f) - P).GetSafeNormal(); }
		TArray<FDinoAITrunk> Tr; E->Map.Trunks(P, 220, Tr); for (const FDinoAITrunk& K : Tr) { const FVector2D D = P - K.P; const double L = D.Size(); if (L < K.R + 60) Dir += D / L * 1.2; } Dir = Dir.GetSafeNormal();
		const float Dep = E->Map.DepthAt(P) * 0.01f; Speed *= FMath::Clamp(1.f - Dep * 0.6f, 0.3f, 1.f); FVector2D Q = P + Dir * Speed * Dt * 100.0; if (!E->Nav.Passable(Sp, Q) && E->Nav.Passable(Sp, P)) Q = P; V = (Q - P) / (100.0 * Dt); P = Q;
		const float Ty = float(FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X))); if (Now > NextLook) { NextLook = Now + R.FRandRange(1.5f, 5.f); Off = R.FRandRange(-55.f, 55.f) * (R.FRand() < 0.6f); } Yaw = FMath::FInterpTo(Yaw, Yaw + FMath::FindDeltaAngleDegrees(Yaw, Ty + Off), Dt, 3.f);
	}
	float Off = 0, Head = 0;
	void Steps(float Dt)
	{
		const float Sp = float(V.Size()); if (Sp < 0.1f || E->Now < NextStep) return; NextStep = E->Now + 0.72f / FMath::Max(0.6f, FMath::Sqrt(Sp));
		const EDinoZone Z = E->Map.ZoneAt(P); float Db = Stance == 1 ? 28.f : Stance == 2 ? 24.f : Sp > 4 ? 60.f : Sp > 2 ? 52.f : 40.f; Db += Z == EDinoZone::Gravel ? 7.f : Z == EDinoZone::OldForest ? -2.f : 0.f; Db += R.FRandRange(-4, 4); const bool bWet = E->Map.DepthAt(P) > 12;
		E->Noise(nullptr, bWet ? EDinoNoise::Splash : EDinoNoise::Step, FVector(P, E->Map.HeightAt(P)), Db + (bWet ? 10 : 0)); if (E->Map.Under[FDinoAIMap::CellAt(P)] > 110 && R.FRand() < 0.18f) E->Noise(nullptr, EDinoNoise::Brush, Eye(), Db + 8); if (R.FRand() < 0.004f) E->Noise(nullptr, EDinoNoise::Branch, Eye(), 56);
	}
	void Shoot(FDinoMind& A)
	{
		const float D = M(P, A.Pos()); ++Shots; LastShot = E->Now; E->Noise(nullptr, EDinoNoise::Shot, Eye(), 160); const float Mov = A.Body->SpeedMs(); const float Ph = FMath::Clamp((1.12f - D / 260.f - Mov * 0.05f) * (0.6f + 0.5f * Skill), 0.08f, 0.97f);
		if (R.FRand() > Ph) { Note(TEXT("shot"), FString::Printf(TEXT("misses %s %d at %.0f m"), DinoAI::SpeciesName(A.Who.Species), A.Who.Id, D)); const FVector2D Bd = (A.Pos() - P).GetSafeNormal(); E->Noise(nullptr, EDinoNoise::BulletImpact, A.Body->Pos + FVector(Bd * R.FRandRange(200, 2500), 0), 88); return; }
		E->Noise(nullptr, EDinoNoise::BulletImpact, A.Body->Pos, 95);
		++Hits; FDinoPointBody* B = static_cast<FDinoPointBody*>(A.Body.Get()); const float K = R.FRand(); const TCHAR* W; float Sev;
		if (A.Who.Species == EDinoSpecies::Ankylosaurus && R.FRand() < 0.55f) { W = TEXT("armour turns the bullet"); Sev = 0.f; }
		else if (K < 0.10f) { W = TEXT("spine or brain"); Sev = 1.f; B->Blood = 1.f; } else if (K < 0.48f) { W = TEXT("heart or lungs"); Sev = 0.9f; B->Bleed += R.FRandRange(0.02f, 0.11f); } else if (K < 0.68f) { W = TEXT("liver"); Sev = 0.6f; B->Bleed += R.FRandRange(0.004f, 0.012f); } else if (K < 0.84f) { W = TEXT("leg"); Sev = 0.5f; B->Bleed += 0.0012f; B->Factor = R.FRandRange(0.35f, 0.7f); } else { W = TEXT("flesh wound"); Sev = 0.3f; B->Bleed += 0.0008f; }
		Note(TEXT("shot"), FString::Printf(TEXT("hits %s %d at %.0f m: %s"), DinoAI::SpeciesName(A.Who.Species), A.Who.Id, D, W)); A.OnHurt(P, Sev, -2);
	}
	void Tick(float Dt)
	{
		if (S == Dead) { V = FVector2D::ZeroVector; return; }
		const double Now = E->Now; FDinoGroup& G = E->Groups[Group];
		// what threatens him?
		const FDinoMind* Th = nullptr; float Td = 1e9f; for (auto& A : E->Minds) { if (!A->bAlive) continue; const float D = M(P, A->Pos()); const bool bAt = A->Task == EDinoTask::Charge || (A->Task == EDinoTask::Rush && A->Prey == -2) || A->Task == EDinoTask::Warn; if (bAt && D < 70 && D < Td && See(*A) > 0.1f) { Td = D; Th = A.Get(); } }
		if (Th && S != Stand && S != Shelter && !(S == BackOff && Th->Task == EDinoTask::Warn) && !(S == Aim && Brave > 0.6f) && (Th->Task != EDinoTask::Warn || Now > NextReact)) { NextReact = Now + 12; if (Th->Task == EDinoTask::Warn) { if (!bArmed && Brave > 0.55f) { S = Still; Until = Now + R.FRandRange(4, 12); Note(TEXT("hunter"), TEXT("stands still")); } else if (!bArmed || R.FRand() < 0.55f + 0.3f * !bSneaky) { S = BackOff; Until = Now + R.FRandRange(6, 16); Note(TEXT("hunter"), TEXT("backs off")); } else { S = Aim; Target = Th->Index; Until = Now + R.FRandRange(1.5f, 3.f); Note(TEXT("hunter"), TEXT("stands and aims")); } } else { S = Shelter; Until = Now + R.FRandRange(10, 25); Tree = P - (Th->Pos() - P).GetSafeNormal() * 1500.0; TArray<FDinoAITrunk> Tr; E->Map.Trunks(P, 1800, Tr); double Bd = 1e18; for (const FDinoAITrunk& K : Tr) if (K.R > 20) { const FVector2D Q = K.P + (K.P - Th->Pos()).GetSafeNormal() * (K.R + 55); const double D = FVector2D::DistSquared(Q, P); if (D < Bd) { Bd = D; Tree = Q; } } Note(TEXT("hunter"), Bd < 1e17 ? TEXT("runs for a tree") : TEXT("runs")); } }
		// the best animal to look at
		int32 Vis = -1; float Vb = 0; bool bLooked = false; for (int32 I : G.Members) { const FDinoMind& A = *E->Minds[I]; if (!A.bAlive) continue; const float Vs = See(A); if (Vs > 0.12f) { const float Sc = Vs * (A.bCalf ? 0.3f : 1.f) / (30 + M(P, A.Pos())); if (Sc > Vb) { Vb = Sc; Vis = I; } if (A.Alarm >= EDinoAlarm::Attentive) bLooked = true; } }
		if (Vis >= 0) { Known = E->Minds[Vis]->Pos(); SeenFor += Dt; } else if (E->Now - T > 25) { T = E->Now; Known = FMath::Lerp(Known, G.Centre + FVector2D(R.FRandRange(-1, 1), R.FRandRange(-1, 1)) * 2500.0, 0.8); }   // tracks, calls
		V = FVector2D::ZeroVector; const float D = M(P, Known);
		switch (S)
		{
		case Approach:
		{
			Stance = bSneaky && D < 135 ? 1 : 0; FVector2D To = Known; if (bSneaky && D > 70) { const FVector2D W = E->WindMean.GetSafeNormal(); To = Known + W * FMath::Min(D * 0.55f, 80.f) * 100.0; }
			if (!bArmed && D < NearTo) { S = Still; Until = Now + R.FRandRange(8, 40); NearTo = R.FRandRange(6.f, 32.f); break; }
			if (bArmed && Vis >= 0 && D < ShootAt && !E->Minds[Vis]->bCalf) { S = Aim; Target = Vis; Until = Now + R.FRandRange(2.f, 6.f); break; }
			if (bSneaky && Vis >= 0 && bLooked && D < 170 && R.FRand() < 1.5f * Dt) { S = Still; Until = Now + R.FRandRange(4, 16); break; }
			Walk(To, Stance == 1 ? 0.85f : bSneaky ? 1.3f : 1.45f, Dt); break;
		}
		case Still: if (bSneaky) Stance = 1; if (Now >= Until) S = Approach; Yaw = float(FMath::RadiansToDegrees(FMath::Atan2(Known.Y - P.Y, Known.X - P.X))); break;
		case Aim:
		{
			if (!E->Minds.IsValidIndex(Target) || !E->Minds[Target]->bAlive || See(*E->Minds[Target]) < 0.08f) { S = Shots ? After : Approach; Until = Now + R.FRandRange(5, 15); break; }
			const FDinoMind& A = *E->Minds[Target]; Yaw = float(FMath::RadiansToDegrees(FMath::Atan2(A.Pos().Y - P.Y, A.Pos().X - P.X))); if (Stance == 0 && bSneaky) Stance = 1; if (Now >= Until) { Shoot(*E->Minds[Target]); E->Noise(nullptr, EDinoNoise::Bolt, Eye(), 55); S = After; Until = Now + R.FRandRange(2.2f, 5.f); }
			break;
		}
		case After: if (Now >= Until) { if (Shots < 5 && Vis >= 0 && E->Minds.IsValidIndex(Target) && E->Minds[Target]->bAlive && See(*E->Minds[Target]) > 0.15f && M(P, E->Minds[Target]->Pos()) < ShootAt * 2) { S = Aim; Until = Now + R.FRandRange(1.f, 3.f); } else { S = Follow; Until = Now + R.FRandRange(15, 60); } } break;
		case Follow:
		{
			if (Now < Until) { if (Now > NextLook) { NextLook = Now + 3; Yaw += R.FRandRange(-60, 60); } break; }
			const FDinoMind* A = E->Minds.IsValidIndex(Target) ? E->Minds[Target].Get() : nullptr; if (!A) { S = Approach; break; } if (!A->bAlive) { if (M(P, A->Pos()) > 3) Walk(A->Pos(), 1.2f, Dt); else if (!bShotLoud) { bShotLoud = true; Note(TEXT("hunter"), TEXT("stands at the trophy")); } break; }
			if (Hits == 0) { S = Approach; Shots = 0; break; } Stance = 0; if (See(*A) > 0.12f && M(P, A->Pos()) < ShootAt * 1.3f && Now - LastShot > 6) { S = Aim; Until = Now + R.FRandRange(1.5f, 4.f); break; } Walk(A->Pos(), 1.1f, Dt); break;
		}
		case BackOff: { Stance = 0; if (!Th || Now >= Until) { S = Still; Until = Now + R.FRandRange(10, 30); break; } const FVector2D Q = P + (P - Th->Pos()).GetSafeNormal() * 1500.0; Walk(Q, 1.2f, Dt); Yaw = float(FMath::RadiansToDegrees(FMath::Atan2(Th->Pos().Y - P.Y, Th->Pos().X - P.X))); break; }
		case Shelter: Stance = 0; if (M(P, Tree) > 0.6f) Walk(Tree, 4.8f, Dt); if (Now >= Until) { S = Still; Until = Now + R.FRandRange(10, 40); } break;
		case Stroll:
			// like -AutoPlay=Walk: some way ahead, a stop now and then
			Stance = 0; if (Now < Until) { if (Now > NextLook) { NextLook = Now + R.FRandRange(1.5f, 4.f); Off = R.FRandRange(-80, 80); } Yaw = FMath::FInterpTo(Yaw, Head + Off, Dt, 3.f); break; }
			if (M(P, Known) < 3 || Now - T > 22) { T = Now; Head += R.FRandRange(-60, 60); for (int32 k = 0; k < 12; ++k) { Known = P + FVector2D(1, 0).GetRotated(Head + R.FRandRange(-12, 12) * k) * R.FRandRange(1500, 3500); if (E->Nav.LineCost(int32(EDinoSpecies::Pachycephalosaurus), P, Known) > 0) break; } }
			if (Now > NextReact) { NextReact = Now + R.FRandRange(14, 34); Until = Now + R.FRandRange(2.5f, 6.f); }
			Walk(Known, 1.35f, Dt); break;
		default: break;
		}
		Steps(Dt);
	}
};

struct FArgs { FString Mode = TEXT("Hunt"), Out, Species, Weather = TEXT("Clear"), Label; int32 Seeds = 10, First = 1; float Seconds = 720, Dt = 0.0333f, Season = 1.5f, Hour = -1, Start = 0, X = 0, Y = 0, Yaw = 0, Distance = 60; int32 Count = 0; bool bAll = false; int32 Style = -1; };

float SimLight(float H, float Season) { const float Up = 5.2f + (Season > 3 ? 1.6f : Season > 2 ? 0.7f : 0.f), Dn = 20.6f - (Season > 3 ? 3.2f : Season > 2 ? 1.2f : 0.f); return FMath::Clamp(FMath::Min((H - Up) / 1.2f + 0.3f, (Dn - H) / 1.2f + 0.3f), 0.07f, 1.f); }

/** The wind of the game (Nature/NatureSubsystem.cpp: Step, GetWindAt): the same seed gives the same direction and gusts. */
struct FGameWind
{
	uint32 Seed = 1; double Hour0 = 9, T = 0; float Base = 2.5f, Gusts = 0.45f; const FDinoAIMap* Map = nullptr;
	static uint32 HashI(uint32 X) { X ^= X >> 16; X *= 0x7feb352du; X ^= X >> 15; X *= 0x846ca68bu; X ^= X >> 16; return X; }
	static float Hash1(int64 I, uint32 S) { return (HashI((uint32)I * 747796405u ^ HashI(S + 0x9E3779B9u)) & 0xFFFFFF) / 16777216.f; }
	static float Smooth(float A, float B, float X) { X = FMath::Clamp((X - A) / (B - A), 0.f, 1.f); return X * X * (3 - 2 * X); }
	float N1(double Q, int32 Ch) const { const int64 I = FMath::FloorToInt64(Q); const float F = float(Q - double(I)), U = F * F * F * (F * (F * 6 - 15) + 10); return FMath::Lerp(Hash1(I, Seed * 13 + Ch * 101), Hash1(I + 1, Seed * 13 + Ch * 101), U); }
	FVector2D Dir() const { return FVector2D(1, 0).GetRotated(35.f + 110.f * (N1((Hour0 + T * 12.0 / 3600.0) * 0.8, 1) - 0.5f) + 12.f * (N1(T / 17.0, 2) - 0.5f)); }
	float Speed() const { return Base * (0.75f + 0.5f * N1(T / 23.0, 3)); }
	FVector2D Mean() const { return Dir() * Speed(); }
	FVector At(const FVector& P) const
	{
		const FVector2D D = Dir(); const float G0 = N1(T / 5.3, 4) * 0.65f + N1(T / 1.9, 5) * 0.35f, Gust = FMath::Clamp(Smooth(0.45f, 0.85f, G0) * Gusts, 0.f, 1.f);
		const float C = Map ? Map->Trees[FDinoAIMap::CellAt(FVector2D(P))] / 255.f : 0.f, Sp = Speed() * (0.8f + 0.9f * Gust * 0.7f) * (1.f - 0.68f * C);
		const double Side = (-P.X * D.Y + P.Y * D.X) * 0.01; const FVector2D V = D.GetRotated((N1(T / 6.0 + Side / 60.0, 23) - 0.5f) * FMath::Lerp(25.f, 95.f, C)) * Sp; return FVector(V.X, V.Y, 0);
	}
};

void WriteMap(const FDinoAIMap& M, const FString& F)
{
	TArray<uint8> B; auto Put = [&](const void* D, int64 N) { B.Append(static_cast<const uint8*>(D), int32(N)); }; const int32 N = M.N; Put(&N, 4); Put(M.Z.GetData(), M.Z.Num() * 4); Put(M.Depth.GetData(), M.Depth.Num() * 4); for (const TArray<uint8>* A : { &M.Slope, &M.Trees, &M.Under, &M.Zone, &M.Trail, &M.Solid }) Put(A->GetData(), A->Num());
	FFileHelper::SaveArrayToFile(B, *F);
}

/** Only animals near the scene go into the file of a hunt. */
bool FDinoSimSkip(const FDinoMind& M, const UDinoEcosystem& E, int32 Gi, const FVector2D& Man, bool bCame)
{
	if (M.Group == Gi) return false;
	return FVector2D::Distance(M.Pos(), E.Groups[Gi].Centre) > 60000.0 && (!bCame || FVector2D::Distance(M.Pos(), Man) > 60000.0);
}

FString Esc(const FString& S) { return S.Replace(TEXT("\""), TEXT("'")); }

/** One run. Returns how many times faster than real time. */
double RunOne(const FArgs& A, EDinoSpecies Species, int32 Seed, int32 Style, const FString& File, FString& Report)
{
	FDinoRandom::SetSeed(Seed); FRandomStream R = FDinoRandom::Stream(TEXT("sim"), Style); const bool bDay = A.Mode == TEXT("Day"), bScene = A.Mode == TEXT("Scene");
	UWorld* W = UWorld::CreateWorld(EWorldType::Game, false, TEXT("AISim")); W->AddToRoot(); FWorldContext& Cx = GEngine->CreateNewWorldContext(EWorldType::Game); Cx.SetCurrentWorld(W); W->InitializeActorsForPlay(FURL()); W->BeginPlay();
	UDinoStimulusSubsystem* St = W->GetSubsystem<UDinoStimulusSubsystem>(); UDinoEcosystem* E = W->GetSubsystem<UDinoEcosystem>(); E->bLog = true;
	static FDinoAIMap Map; static FDinoNav Nav; static bool bMap = false; if (bMap) { E->Map = Map; E->Nav = Nav; E->Eaten.Init(0, FDinoAIMap::CN * FDinoAIMap::CN); }
	const FDinoMindParams& P = DinoAI::Params(Species); float Hour = A.Hour; if (Hour < 0) { if (bDay) Hour = 4; else if (P.Haunts.Num()) { const FDinoHaunt& H = P.Haunts[Seed % 4 == 3 ? P.Haunts.Num() - 1 : 0]; float L = H.To - H.From; if (L <= 0) L += 24; Hour = FMath::Fmod(H.From + L * R.FRandRange(0.15f, 0.8f), 24.f); } else Hour = 10; }
	const float Wd = R.FRandRange(-180, 180), Ws = R.FRandRange(1.0f, 3.6f) * (A.Weather == TEXT("Storm") ? 3.f : 1.f); const bool bRain = A.Weather == TEXT("Rain") || A.Weather == TEXT("Storm"), bFog = A.Weather == TEXT("Fog"), bSnow = A.Weather == TEXT("Snow") || A.Season > 3.2f;
	double T = 0; constexpr float Scale = 12.f; auto Wind = [&](double Q) { const float K = float(Q); return FVector2D(1, 0).GetRotated(Wd + 26.f * FMath::PerlinNoise1D(K / 95.f) + 40.f * FMath::PerlinNoise1D(K / 700.f + 9.f)) * Ws * (1.f + 0.45f * FMath::PerlinNoise1D(K / 14.f + 3.f)); };
	E->SkyProvider = [&](FDinoSky& S) { S.GameHours = Hour + T * Scale / 3600.0; S.Hour = FMath::Fmod(float(S.GameHours), 24.f); S.TimeScale = Scale; S.Light = SimLight(S.Hour, A.Season) * (bRain ? 0.7f : 1.f); S.Visibility = bFog ? 130.f : bRain ? 900.f : 20000.f; S.Rain = bRain ? (A.Weather == TEXT("Storm") ? 1.f : 0.6f) : 0.f; S.Season = A.Season; S.Snow = bSnow ? 0.7f : 0.f; S.Temp = (A.Season > 3 ? -4 : A.Season > 2 ? 8 : 17) + 6 * FMath::Sin((S.Hour - 9) / 24 * 2 * PI); S.Wind = Wind(T); };
	FGameWind Gw; Gw.Seed = uint32(Seed); Gw.Hour0 = Hour; if (bFog) { Gw.Base = 0.7f; Gw.Gusts = 0.15f; } else if (A.Weather == TEXT("Rain")) { Gw.Base = 3.5f; Gw.Gusts = 0.4f; } else if (A.Weather == TEXT("Storm")) { Gw.Base = 11.f; Gw.Gusts = 0.95f; } else if (A.Weather == TEXT("Snow")) { Gw.Base = 1.8f; Gw.Gusts = 0.35f; }
	if (bScene) { E->SkyProvider = [&, Old = E->SkyProvider](FDinoSky& S) { Old(S); Gw.T = T; S.Wind = Gw.Mean(); }; St->WindProvider = [&](const FVector& Q) { Gw.T = T; Gw.Map = &E->Map; return Gw.At(Q); }; }
	else St->WindProvider = [&](const FVector&) { const FVector2D V = Wind(T); return FVector(V.X, V.Y, 0); };
	FSimHunter H; H.E = E; H.R = FDinoRandom::Stream(TEXT("hunter"), Seed * 7 + Style); H.bSneaky = Style != 1; H.bArmed = Style != 2; const bool bKill = A.Mode == TEXT("Kill"); H.NearTo = H.R.FRandRange(6.f, 30.f); H.ShootAt = H.R.FRandRange(45, 135) * (Species == EDinoSpecies::Deinonychus ? 0.7f : 1.f); H.Skill = H.R.FRandRange(0.35f, 1.f); H.Brave = H.R.FRand();
	E->ManProvider = [&](FDinoManView& V) { if (bDay) V.bThere = false; else H.View(V); };
	W->TimeSeconds = 0.01; FDinoStart S; S.bPoints = true; S.bStaged = !bDay; S.Species = Species; S.bOnlyThese = !bDay && !A.bAll;
	if (bScene)
	{
		// as the command line of the game does it: the man stands at the place, one group in front of him, all others where they live
		S.Count = A.Count; S.Distance = A.Distance; H.P = FVector2D(A.X, A.Y) * 100.0; H.Yaw = H.Head = A.Yaw; H.ShootAt = FMath::Max(45.f, A.Distance * 1.35f); S.bOnlyThese = false;
	}
	else if (!bDay)
	{
		// the group first lives alone at its place, then the man comes: down-wind when he is careful
		S.bStaged = false; S.bOnlyThese = false; H.P = FVector2D(1e8, 1e8); E->ManProvider = [](FDinoManView& V) { V.bThere = false; };
	}
	if (bScene && bMap) H.P = FVector2D(A.X, A.Y) * 100.0;
	E->Begin(S); if (!bMap) { Map = E->Map; Nav = E->Nav; bMap = true; WriteMap(Map, FPaths::GetPath(File) / TEXT("map.bin")); }
	int32 Gi = 0; for (const FDinoGroup& G : E->Groups) if (G.Species == Species) { Gi = G.Id; if (R.FRand() < 0.5f) break; }
	FString Tr; Tr.Reserve(1 << 20); double Wall = FPlatformTime::Seconds(); const float Len = A.Seconds; float Lead = bDay || bScene ? 0.f : R.FRandRange(35, 90); bool bCame = bDay || bScene; double NextSample = 0; int32 NS = 0, InWater = 0, InRock = 0, Samples = 0; AActor* Man = nullptr; double EndAt = 1e9; TArray<float> LastYaw; TArray<int8> LastTurn; int32 Flips = 0;
	if (bScene)
	{
		Gi = 0; H.Known = E->Groups[0].Centre; H.Group = 0; Man = W->SpawnActor<AActor>(); USceneComponent* Rt = NewObject<USceneComponent>(Man); Man->SetRootComponent(Rt); Rt->RegisterComponent(); St->RegisterScent(Man, TEXT("Hunter"), 1.f);
		if (Style == 2) H.S = FSimHunter::Stand; else if (Style == 3) { H.S = FSimHunter::Stroll; H.Known = H.P; H.T = -100; }
	}
	E->OnManHit.AddLambda([&](ADinosaur*, const FVector&, float Sev) { H.Hurt += Sev; if (H.Hurt < 1.f && H.S != FSimHunter::Dead) H.Note(TEXT("hunter"), TEXT("is knocked down, gets up")); else if (H.S != FSimHunter::Dead) { H.S = FSimHunter::Dead; H.Note(TEXT("hunter"), TEXT("dies")); EndAt = FMath::Min(EndAt, T + 60); } });
	while (T < Len + Lead && T < EndAt)
	{
		const float Dt = A.Dt; T += Dt; W->TimeSeconds = T; W->UnpausedTimeSeconds = T; W->RealTimeSeconds = T;
		if (!bCame && T >= Lead)
		{
			bCame = true; const FDinoGroup& G = E->Groups[Gi]; const float D0 = R.FRandRange(1.f, 1.5f) * FMath::Clamp(P.SightRange * 1.45f, 150.f, 290.f); const float Bz = float(FMath::RadiansToDegrees(FMath::Atan2(E->WindMean.Y, E->WindMean.X))) + (Style != 1 ? R.FRandRange(-60, 60) : 180 + R.FRandRange(-70, 70)); bool bOk = false;
			for (int32 k = 0; k < 200 && !bOk; ++k) { FVector2D Q = G.Centre + FVector2D(1, 0).GetRotated(Bz + R.FRandRange(-1, 1) * k * 0.9f) * D0 * 100.0; const int32 Ps = int32(EDinoSpecies::Pachycephalosaurus); if (E->Nav.Region(Ps, Q) == E->Nav.MainRegion(Ps) && E->Map.DepthAt(Q) < 10) { bool bFree = true; for (const auto& M : E->Minds) bFree &= !M->bAlive || FVector2D::Distance(M->Pos(), Q) > 11000; if (bFree) { H.P = Q; bOk = true; } } }
			H.Known = G.Centre; H.T = T; H.Group = Gi; Man = W->SpawnActor<AActor>(); USceneComponent* Rt = NewObject<USceneComponent>(Man); Man->SetRootComponent(Rt); Rt->RegisterComponent(); St->RegisterScent(Man, TEXT("Hunter"), 1.f); E->ManProvider = [&](FDinoManView& V) { H.View(V); }; H.Note(TEXT("hunter"), FString::Printf(TEXT("arrives %.0f m from the group, %s"), D0, Style == 0 ? TEXT("careful, down-wind") : Style == 1 ? TEXT("upright, up-wind") : TEXT("unarmed, wants to come near")));
		}
		if (bKill && bCame && H.Shots == 0)
		{
			// a sure shot, then he waits hidden, down-wind of his kill
			FDinoMind* Best = nullptr; for (int32 I : E->Groups[Gi].Members) if (!E->Minds[I]->bCalf) Best = E->Minds[I].Get();
			if (Best) { ++H.Shots; H.P = Best->Pos(); for (float O : { 0.f, 40.f, -40.f, 80.f, -80.f, 140.f }) { const FVector2D Q = Best->Pos() + E->WindMean.GetSafeNormal().GetRotated(O) * 5500.0; if (E->Nav.Passable(int32(EDinoSpecies::Pachycephalosaurus), Q)) { H.P = Q; break; } } E->Noise(nullptr, EDinoNoise::Shot, H.Eye(), 160); static_cast<FDinoPointBody*>(Best->Body.Get())->Blood = 1.f; Best->OnHurt(H.P, 1.f, -2); H.Note(TEXT("shot"), FString::Printf(TEXT("hits %s %d at 55 m: heart"), DinoAI::SpeciesName(Best->Who.Species), Best->Who.Id)); H.S = FSimHunter::Shelter; H.Tree = H.P; H.Until = 1e9; H.Stance = 1; }
		}
		if (bCame && !bDay) { if (!bKill) H.Tick(Dt); else { H.Stance = 1; H.Yaw += R.FRandRange(-40, 40) * Dt; } if (Man) Man->SetActorLocation(FVector(H.P, E->Map.HeightAt(H.P))); St->SetScentStrength(Man, H.V.Size() > 3 ? 1.8f : 1.f); }
		St->Tick(Dt); E->Tick(Dt);
		if (LastYaw.Num() != E->Minds.Num()) { LastYaw.Init(0, E->Minds.Num()); LastTurn.Init(0, E->Minds.Num()); }
		if (NS++ % 6 == 0) for (int32 i = 0; i < E->Minds.Num(); ++i) { const FDinoMind& M = *E->Minds[i]; if (!M.bAlive || M.Lod == 2) continue; const float Dy = FMath::FindDeltaAngleDegrees(LastYaw[i], M.Body->Yaw); LastYaw[i] = M.Body->Yaw; const int8 Sg = Dy > 2.5f ? 1 : Dy < -2.5f ? -1 : 0; if (Sg && LastTurn[i] && Sg != LastTurn[i]) ++Flips; LastTurn[i] = Sg; }
		if (T >= NextSample)
		{
			NextSample = T + (bDay ? 4.0 : 0.5); Tr += FString::Printf(TEXT("%s[%.2f,%.3f,%.1f,%.1f,%.0f,%d,%d,["), Tr.IsEmpty() ? TEXT("") : TEXT(",\n"), T, E->Sky.Hour, bCame && !bDay ? H.P.X * 0.01 : 9999.0, bCame && !bDay ? H.P.Y * 0.01 : 9999.0, H.Yaw, int32(H.S), H.Stance);
			bool bF = true; for (const auto& Mp : E->Minds)
			{
				const FDinoMind& M = *Mp; if (!bDay && (bScene ? FVector2D::Distance(M.Pos(), H.P) > 42000.0 && M.P->Hunts <= 0 : FDinoSimSkip(M, *E, Gi, H.P, bCame))) continue; ++Samples; const FVector2D Q = M.Pos(); const int32 Sp = int32(M.Who.Species); if (M.bAlive && !E->Nav.Passable(Sp, Q)) { if (E->Map.DepthAt(Q) * 0.01f > M.P->MaxWade) ++InWater; else ++InRock; }
				Tr += FString::Printf(TEXT("%s[%d,%.1f,%.1f,%.0f,%.1f,%d,%.2f,%d,%d]"), bF ? TEXT("") : TEXT(","), M.Index, Q.X * 0.01, Q.Y * 0.01, M.Body->Yaw, M.Body->SpeedMs(), int32(M.Task), M.Suspicion, int32(M.Alarm), int32(M.Body->Playing())); bF = false;
			}
			Tr += TEXT("]]");
		}
	}
	Wall = FPlatformTime::Seconds() - Wall;
	FString J = FString::Printf(TEXT("{\"mode\":\"%s\",\"species\":\"%s\",\"seed\":%d,\"style\":%d,\"weather\":\"%s\",\"season\":%.1f,\"hour\":%.2f,\"arrive\":%.1f,\"wind\":[%.2f,%.2f],\"group\":%d,\"shoot_at\":%.0f,\"wall\":%.2f,\"seconds\":%.1f,\"tick_ms\":%.4f,\"worst_ms\":%.3f,\"in_water\":%d,\"in_rock\":%d,\"samples\":%d,\"flips\":%d,\n\"tasks\":["), *A.Mode, DinoAI::SpeciesName(Species), Seed, Style, *A.Weather, A.Season, Hour, Lead, E->WindMean.X, E->WindMean.Y, Gi, H.ShootAt, Wall, T, E->MindMs / FMath::Max(1.0, T / A.Dt), E->WorstMs, InWater, InRock, Samples, Flips);
	for (int32 i = 0; i < int32(EDinoTask::Num); ++i) J += FString::Printf(TEXT("%s\"%s\""), i ? TEXT(",") : TEXT(""), FDinoMind::TaskName(EDinoTask(i))); J += TEXT("],\"acts\":["); for (int32 i = 0; i < int32(EDinoAct::Num); ++i) J += FString::Printf(TEXT("%s\"%s\""), i ? TEXT(",") : TEXT(""), IDinoBody::ActName(EDinoAct(i)));
	J += TEXT("],\n\"animals\":["); int32 Stuck = 0; for (const auto& Mp : E->Minds) { const FDinoMind& M = *Mp; Stuck += M.Stuck; J += FString::Printf(TEXT("%s{\"i\":%d,\"id\":%d,\"species\":\"%s\",\"group\":%d,\"calf\":%d,\"age\":%.2f,\"mass\":%.0f,\"bold\":%.2f,\"caution\":%.2f,\"alive\":%d,\"way\":%.0f,\"stuck\":%d,\"bumps\":%d,\"needs\":[%.2f,%.2f,%.2f]}"), M.Index ? TEXT(",\n") : TEXT(""), M.Index, M.Who.Id, DinoAI::SpeciesName(M.Who.Species), M.Group, int32(M.bCalf), M.Who.Age, M.Who.MassKg, M.Who.Boldness, M.Who.Caution, int32(M.bAlive), M.TotalWay, M.Stuck, static_cast<FDinoPointBody*>(M.Body.Get())->Bumps, M.Hunger, M.Thirst, M.Tired); }
	J += TEXT("],\n\"log\":["); bool bF = true; for (const FDinoLogLine& L : E->LogLines) { J += FString::Printf(TEXT("%s[%.2f,%d,\"%s\",\"%s\",%.1f,%.1f,%.2f]"), bF ? TEXT("") : TEXT(",\n"), L.Time, L.Mind, *L.Type, *Esc(L.Text), L.P.X * 0.01, L.P.Y * 0.01, L.Suspicion); bF = false; }
	J += TEXT("],\n\"samples_t\":[\n"); J += Tr; J += TEXT("]}\n"); FFileHelper::SaveStringToFile(J, *File, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	Report += FString::Printf(TEXT("%s seed %d style %d: %.0f s in %.1f s (%.0fx), %.3f ms per tick, stuck %d, water %d, rock %d, flips %d, paths %d (fallback %d, worst %.0f ms)\n"), DinoAI::SpeciesName(Species), Seed, Style, T, Wall, T / Wall, E->MindMs / FMath::Max(1.0, T / A.Dt), Stuck, InWater, InRock, Flips, FDinoNav::Finds.exchange(0), FDinoNav::Fallbacks.exchange(0), FDinoNav::WorstUs.exchange(0) * 0.001);
	E->SkyProvider = nullptr; E->ManProvider = nullptr; E->OnManHit.Clear(); E->Clear(); GEngine->DestroyWorldContext(W); W->DestroyWorld(false); W->RemoveFromRoot(); CollectGarbage(RF_NoFlags); return T / Wall;
}
}

FString UDinoAISimLibrary::RunAISim(const FString& Pr)
{
	using namespace DinoAISimLocal;
	FArgs A; FParse::Value(*Pr, TEXT("Mode="), A.Mode); FParse::Value(*Pr, TEXT("Out="), A.Out); FParse::Value(*Pr, TEXT("Species="), A.Species, false); FParse::Value(*Pr, TEXT("Weather="), A.Weather); FParse::Value(*Pr, TEXT("Label="), A.Label); FParse::Value(*Pr, TEXT("Seeds="), A.Seeds); FParse::Value(*Pr, TEXT("First="), A.First);
	FParse::Value(*Pr, TEXT("Seconds="), A.Seconds); FParse::Value(*Pr, TEXT("Dt="), A.Dt); FParse::Value(*Pr, TEXT("Season="), A.Season); FParse::Value(*Pr, TEXT("Hour="), A.Hour); FParse::Value(*Pr, TEXT("Style="), A.Style);
	FParse::Value(*Pr, TEXT("X="), A.X); FParse::Value(*Pr, TEXT("Y="), A.Y); FParse::Value(*Pr, TEXT("Yaw="), A.Yaw); FParse::Value(*Pr, TEXT("Distance="), A.Distance); FParse::Value(*Pr, TEXT("Count="), A.Count);
	DinoAI::Reload(); if (A.Out.IsEmpty()) A.Out = FPaths::ProjectSavedDir() / TEXT("AISim"); IFileManager::Get().MakeDirectory(*A.Out, true); FString Rep;
	if (A.Mode == TEXT("Day")) { for (int32 s = 0; s < A.Seeds; ++s) RunOne(A, EDinoSpecies::Triceratops, A.First + s, 0, A.Out / FString::Printf(TEXT("day%s_%02d.json"), *A.Label, A.First + s), Rep); }
	else
	{
		TArray<FString> L; A.Species.ParseIntoArray(L, TEXT("+")); if (!L.Num()) for (int32 i = 0; i < 7; ++i) L.Add(DinoAI::SpeciesName(EDinoSpecies(i)));
		for (const FString& N : L) { EDinoSpecies Sp; if (!DinoAI::SpeciesFromName(N, Sp)) continue; for (int32 s = 0; s < A.Seeds; ++s) for (int32 St = 0; St < (A.Mode == TEXT("Scene") ? 4 : 3); ++St) { if (A.Style >= 0 && St != A.Style) continue; RunOne(A, Sp, A.First + s, St, A.Out / FString::Printf(TEXT("%s%s_%s_%02d.json"), *N, *A.Label, St == 0 ? TEXT("careful") : St == 1 ? TEXT("walker") : St == 2 ? TEXT("watcher") : TEXT("stroller"), A.First + s), Rep); } }
	}
	UE_LOG(LogDino, Display, TEXT("AI simulation:\n%s"), *Rep); return Rep;
}

int32 UDinoAISimCommandlet::Main(const FString& Params) { UDinoAISimLibrary::RunAISim(Params); return 0; }
