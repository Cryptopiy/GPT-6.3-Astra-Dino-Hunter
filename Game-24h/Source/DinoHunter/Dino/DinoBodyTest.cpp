// Table of typical shots for every species. Console: Dino.ShotTable [file]   Dino.ShotFuzz [n]   See Docs/DINO_BODY.md.
#include "Dino/DinoBodyModel.h"
#include "Dino/DinoBallistics.h"
#include "Dino/DinoPhysiology.h"
#include "Dino/DinoShotCases.h"
#include "DinoHunterModule.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Containers/Ticker.h"
#include "Dino/Dinosaur.h"
#include "Dino/DinoWorld.h"
#include "Core/DinoRandom.h"
#include "Fx/DinoTracks.h"
#include "Engine/World.h"
#include "HAL/PlatformMisc.h"

namespace
{
FString Organs(const FDinoShotResult& R)
{
	FString S; TSet<EDinoOrgan> Seen;
	for (const FDinoOrganDamage& D : R.Damage) { if (Seen.Contains(D.Organ) && !D.bNear) continue; if (!D.bNear) Seen.Add(D.Organ); S += FString::Printf(TEXT("%s%s%s "), D.bNear ? TEXT("~") : TEXT(""), *StaticEnum<EDinoOrgan>()->GetNameStringByValue(int64(D.Organ)), D.bNear ? TEXT("") : *FString::Printf(TEXT(":%.0f"), D.Energy)); }
	return S.TrimEnd();
}

void ShotTable(const TArray<FString>& Args)
{
	FDinoBodyModel::Forget();
	FString Out = TEXT("| species | shot | organs hit (J left there) | in, J | depth cm | exit | time to collapse s | run m | lies down s | blood left | trail ml/m |\n|---|---|---|---|---|---|---|---|---|---|---|\n");
	for (int32 s = 0; s < 7; ++s)
	{
		const FDinoBodyModel& M = *FDinoBodyModel::Get(EDinoSpecies(s));
		if (!M.P.Num() || !M.Organs.Num()) { Out += FString::Printf(TEXT("| %s | NO DATA |\n"), *M.Key); continue; }
		TArray<FMatrix44f> Skin; Skin.Init(FMatrix44f::Identity, M.Bind.Num()); FDinoPosedSkin Posed; Posed.P = M.P;
		for (const DinoShots::FShotCase& C : DinoShots::Cases(M))
		{
			const DinoShots::FAverage A = DinoShots::Average(M, Skin, Posed, C, 760.f); const FDinoShotResult& R = A.R;
			if (!A.bHit) { Out += FString::Printf(TEXT("| %s | %s | MISSED THE BODY |\n"), *M.Key, C.Name); continue; }
			Out += FString::Printf(TEXT("| %s | %s | %s | %.0f | %.0f | %s | %s | %.0f | %s | %.2f | %.1f |\n"), *M.Key, C.Name, *Organs(R), R.EnergyIn, R.Depth,
				R.bRicochet ? TEXT("ricochet") : R.bArmourStop ? TEXT("armour holds") : R.bExit ? *FString::Printf(TEXT("%.0f J"), R.EnergyOut) : TEXT("no"),
				A.nDead == 0 ? TEXT("lives") : A.nDead < 5 ? *FString::Printf(TEXT("%.0f (%d of 5)"), A.Collapse, A.nDead) : *FString::Printf(TEXT("%.0f"), A.Collapse), A.Run, A.nLie ? *FString::Printf(TEXT("%.0f"), A.Lie) : TEXT("-"), A.Blood, A.Trail);
		}
	}
	const FString File = Args.Num() ? Args[0] : FPaths::ProjectDir() / TEXT("Saved/shot_table.md");
	FFileHelper::SaveStringToFile(Out, *File, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	UE_LOG(LogDino, Display, TEXT("shot table written to %s"), *File);
}

/** Random rays: energy bookkeeping, order of the path, entry on the skin, time per shot. */
void ShotFuzz(const TArray<FString>& Args)
{
	const int32 N = Args.Num() ? FCString::Atoi(*Args[0]) : 2000;
	for (int32 s = 0; s < 7; ++s)
	{
		const FDinoBodyModel& M = *FDinoBodyModel::Get(EDinoSpecies(s)); if (!M.P.Num()) continue;
		TArray<FMatrix44f> Skin; FRandomStream R(s + 1);
		// a bent pose: every bone turned a little, children follow
		TArray<FMatrix44f> Comp; Comp.SetNum(M.Bind.Num()); Skin.SetNum(M.Bind.Num());
		for (int32 b = 0; b < M.Bind.Num(); ++b)
		{
			const FQuat4f Q(FVector3f(R.VRand()), R.FRandRange(-0.18f, 0.18f)); const int32 p = M.Parents[b];
			const FMatrix44f Local = FTransform3f(Q, p >= 0 ? M.Bind[b] - M.Bind[p] : M.Bind[b]).ToMatrixWithScale(); Comp[b] = p >= 0 ? Local * Comp[p] : Local; Skin[b] = FTranslationMatrix44f(-M.Bind[b]) * Comp[b];
		}
		FDinoPosedSkin Posed; const double T0 = FPlatformTime::Seconds(); for (int32 i = 0; i < 20; ++i) Posed.Pose(M, Skin); const double TPose = (FPlatformTime::Seconds() - T0) / 20;
		int32 Hits = 0, Bad = 0, Exits = 0, Stops = 0; double TT = 0; float MaxGap = 0;
		for (int32 i = 0; i < N; ++i)
		{
			FDinoShotInput In; In.Dir = FVector3f(R.VRand()); In.A = Posed.P[R.RandRange(0, Posed.P.Num() - 1)] + FVector3f(R.VRand()) * 5.f - In.Dir * 3000.f; In.Length = 6000.f; In.Speed = R.FRandRange(300.f, 890.f); In.AnimalKg = M.MassKg * R.FRandRange(0.3f, 1.2f); In.Seed = i;
			FDinoShotResult O; const double T1 = FPlatformTime::Seconds(); const bool bHit = DinoBallistics::Trace(M, Skin, Posed, In, O); TT += FPlatformTime::Seconds() - T1;
			if (bHit != FDinoPosedSkin::MayTouch(M, Skin, In.A, In.Dir, In.Length) && bHit) { ++Bad; UE_LOG(LogDino, Warning, TEXT("broad phase lost a hit")); }
			if (!bHit) continue;
			++Hits; Exits += O.bExit; Stops += !O.bExit && !O.bRicochet;
			float Sum = O.EnergyOut; for (const FDinoOrganDamage& D : O.Damage) Sum += D.Energy;
			bool bOk = FMath::Abs(Sum - O.EnergyIn) < 0.02f * O.EnergyIn + 25.f && O.Path.Num() > 0 && !O.OutDir.ContainsNaN();   // under 60 m/s the bullet counts as stopped (21 J)
			for (int32 k = 0; k < O.Path.Num(); ++k) { bOk &= O.Path[k].EnergyOut <= O.Path[k].EnergyIn + 0.01f && !O.Path[k].Out.ContainsNaN(); if (k) MaxGap = FMath::Max(MaxGap, float((O.Path[k].In - O.Path[k - 1].Out).Size())); }
			if (!bOk) { if (++Bad < 5) UE_LOG(LogDino, Warning, TEXT("%s shot %d: in %.0f sum %.0f out %.0f path %d exit %d ricochet %d"), *M.Key, i, O.EnergyIn, Sum, O.EnergyOut, O.Path.Num(), O.bExit, O.bRicochet); }
			FDinoBodyState S; S.Init(In.AnimalKg, 0.5f); S.Shot(O, M.bQuadruped, i); for (int32 k = 0; k < 200; ++k) S.Step(0.1f, 1.f);
			const FDinoCondition& C = S.Get(); if (!(C.Blood >= 0 && C.Blood <= 1 && C.Speed >= 0 && C.Speed <= 1 && C.ExternalMlPerS >= 0)) { ++Bad; UE_LOG(LogDino, Warning, TEXT("bad condition")); }
		}
		UE_LOG(LogDino, Display, TEXT("fuzz %s: %d hits of %d, %d exits, %d stay inside, %d BAD, path gap %.2f cm, pose %.2f ms, trace %.2f ms (%d tris)"), *M.Key, Hits, N, Exits, Stops, Bad, MaxGap, TPose * 1000, TT / N * 1000, M.T.Num());
	}
}
/** A herd of all species is driven round, shot at, and hits each other. Logs everything, quits at the end. Dino.BodyScene [seconds] [shots] */
void BodyScene(const TArray<FString>& Args, UWorld* W)
{
	struct FState { TArray<TWeakObjectPtr<ADinosaur>> A; TArray<TPair<FVector, double>> Hit; float T = 0, Next = 2, End = 120; int32 Shots = 0, MaxShots = 40, Bad = 0, Died = 0, Marks = 0; };
	TSharedPtr<FState> S = MakeShared<FState>(); if (Args.Num()) S->End = FCString::Atof(*Args[0]); if (Args.Num() > 1) S->MaxShots = FCString::Atoi(*Args[1]);
	for (int32 i = 0; i < 21; ++i)
	{
		const FDinoIndividual I = DinoIndividuals::Make(EDinoSpecies(i % 7), i + 1); ADinosaur* D = W->SpawnActor<ADinosaur>(FVector(i / 7 * 2500, (i % 7) * 1800, 0), FRotator(0, i * 40, 0)); D->Setup(I); S->A.Add(D);
		D->OnDeath.AddLambda([S](ADinosaur* X) { ++S->Died; UE_LOG(LogDino, Display, TEXT("%6.1f s  %s #%d dies: worst %s, blood %.2f, %.1f s after the last hit, moved at %.1f m/s"), S->T, *X->Model()->Key, X->Who.Id, *StaticEnum<EDinoOrgan>()->GetNameStringByValue(int64(X->Condition().Worst)), X->Condition().Blood, X->Condition().SinceHit, X->SpeedNow() * 0.01f); });
		D->OnAttackHit.AddLambda([S](ADinosaur* X, AActor* V, const FVector& Im, float Sev, const FVector&) { UE_LOG(LogDino, Display, TEXT("%6.1f s  %s #%d hits %s, severity %.2f"), S->T, *X->Model()->Key, X->Who.Id, Cast<ADinosaur>(V) ? *Cast<ADinosaur>(V)->Model()->Key : *V->GetName(), Sev); });
		UE_LOG(LogDino, Display, TEXT("%s #%d %s %s %s, size %.2f, %.0f kg, trophy %.0f"), *D->Model()->Key, I.Id, I.bMale ? TEXT("male") : TEXT("female"), *DinoIndividuals::AgeName(I.Age), *DinoIndividuals::CoatName(I.Coat), I.Size, I.MassKg, I.Trophy);
	}
	FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([S, WW = TWeakObjectPtr<UWorld>(W)](float) -> bool
	{
		UWorld* W = WW.Get(); if (!W) return false;
		S->T += W->GetDeltaSeconds(); FRandomStream R(int32(S->T * 1000));
		for (int32 i = 0; i < S->A.Num(); ++i) if (ADinosaur* D = S->A[i].Get())
		{
			const float a = S->T * 0.15f + i; D->Command.Velocity = FVector(FMath::Cos(a), FMath::Sin(a), 0) * D->TopSpeed() * (0.4f + 0.6f * FMath::Frac(i * 0.37f));
			const FDinoCondition& C = D->Condition(); if (!(C.Blood >= 0 && C.Blood <= 1.001f && C.Reserve >= 0 && C.ExternalMlPerS >= 0) || D->GetActorLocation().ContainsNaN()) { ++S->Bad; }
			if (i % 5 == 0 && D->IsAlive() && !D->IsAttacking() && D->Model()->Weapons.Num()) if (ADinosaur* V = S->A[(i + 7) % S->A.Num()].Get()) if (V->IsAlive()) { D->Command.Velocity = (V->GetActorLocation() - D->GetActorLocation()).GetSafeNormal2D() * D->TopSpeed(); if (FVector::Dist2D(V->GetActorLocation(), D->GetActorLocation()) < 900.f) D->BeginAttack(D->Model()->Weapons[0].Name, V); }
		}
		if (S->T > S->Next && S->Shots < S->MaxShots)
		{
			S->Next = S->T + (S->Shots % 6 == 5 ? 0.02f : 1.6f); ++S->Shots;
			if (ADinosaur* D = S->A[R.RandRange(0, S->A.Num() - 1)].Get())
			{
				const FVector To = FMath::Lerp(D->ChestLocation(), D->GetActorLocation() + FVector(0, 0, 80), R.FRand() * 0.6f) + R.VRand() * 40.f, From = To + FVector(R.FRandRange(-1, 1), R.FRandRange(-1, 1), 0.1f).GetSafeNormal() * 12000.f;
				UE_LOG(LogDino, Display, TEXT("%6.1f s  shot at %s #%d (%s): %s"), S->T, *D->Model()->Key, D->Who.Id, D->IsAlive() ? TEXT("alive") : TEXT("dead"), *D->DevShoot(From, To));
			}
		}
		if (S->T < S->End) return true;
		for (auto& P : S->A) if (ADinosaur* D = P.Get()) { const FDinoTrophy T = D->MakeTrophy(); UE_LOG(LogDino, Display, TEXT("end: %s #%d %s, blood %.2f reserve %.2f speed factor %.2f, shots %d, score %.0f, %.0f kg, meat %.0f"), *D->Model()->Key, D->Who.Id, D->IsAlive() ? TEXT("alive") : TEXT("dead"), D->Condition().Blood, D->Condition().Reserve, D->Condition().Speed, T.Shots, T.Score, T.MassKg, D->CarcassKg()); }
		UE_LOG(LogDino, Display, TEXT("BODY SCENE DONE: %d died, %d bad states"), S->Died, S->Bad); FPlatformMisc::RequestExit(false); return false;
	}));
}
FAutoConsoleCommandWithWorldAndArgs CScene(TEXT("Dino.BodyScene"), TEXT("All species, shots and fights; logs and quits"), FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&BodyScene));
FAutoConsoleCommand CTable(TEXT("Dino.ShotTable"), TEXT("Typical shots on every species, written as a table"), FConsoleCommandWithArgsDelegate::CreateStatic(&ShotTable));
FAutoConsoleCommand CFuzz(TEXT("Dino.ShotFuzz"), TEXT("Random shots, checks the bookkeeping"), FConsoleCommandWithArgsDelegate::CreateStatic(&ShotFuzz));
}
