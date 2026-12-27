#include "AI/DinoAIProbe.h"
#include "AI/DinoEcosystem.h"
#include "Capture/DinoCapture.h"
#include "Capture/DinoEvents.h"
#include "Capture/DinoSceneParams.h"
#include "Capture/DinoCameraDirector.h"
#include "Core/DinoRandom.h"
#include "DinoHunterModule.h"
#include "Engine/World.h"
#include "Fx/DinoTracks.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "Hunter/HunterAutopilot.h"
#include "HAL/IConsoleManager.h"
#include "Hunter/HunterPawn.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Nature/NatureSubsystem.h"
#include "UI/DinoUI.h"

/** The list lies beside the pictures: a path with spaces would not survive every parser. */
static bool AiProbeFile(FString& F) { if (!FParse::Param(FCommandLine::Get(), TEXT("AIProbe"))) return false; const FDinoSceneParams& P = FDinoSceneParams::Get(); F = FPaths::GetPath(P.Shot.IsEmpty() ? P.Record : P.Shot) / TEXT("jobs.txt"); return true; }

bool UDinoAIProbe::ShouldCreateSubsystem(UObject* Outer) const { FString F; return Super::ShouldCreateSubsystem(Outer) && AiProbeFile(F); }

void UDinoAIProbe::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!bRead)
	{
		bRead = true; if (IConsoleVariable* Snd = IConsoleManager::Get().FindConsoleVariable(TEXT("dino.Sound.Debug"))) Snd->Set(1);      // Scripts/ai/sound_probe.py
		FString F; TArray<FString> L; AiProbeFile(F); FFileHelper::LoadFileToStringArray(L, *F);
		for (const FString& X : L) { TArray<FString> P; if (X.ParseIntoArray(P, TEXT("|")) < 3) continue; FScene S; S.Seconds = FCString::Atof(*P[0]); S.Name = P[1]; S.Line = P[2]; Scenes.Add(S); }
		UE_LOG(LogDino, Display, TEXT("AI probe: %d scenes from %s"), Scenes.Num(), *F);
	}
	const UDinoEcosystem* E = UDinoEcosystem::Get(this);
	if (!Scenes.Num() || !E || !E->IsRunning() || FDinoCapture::Frame() < 1) return;
	const double T = GetWorld()->GetTimeSeconds();
	if (T < Until) return;
	if (++At >= Scenes.Num()) { Scenes.Reset(); FDinoCapture::Finish(0.f); return; }
	Until = T + Scenes[At].Seconds; Start(Scenes[At]);
}

/** The same steps as the game mode takes for a command line, on the loaded map. */
void UDinoAIProbe::Start(const FScene& S)
{
	if (IConsoleVariable* Solo = IConsoleManager::Get().FindConsoleVariable(TEXT("dino.Sound.Solo"))) Solo->Set(S.Name.StartsWith(TEXT("solo_")) ? *S.Name.RightChop(5) : TEXT(""));
	UWorld* W = GetWorld(); const FDinoSceneParams N = FDinoSceneParams::Parse(*S.Line); FDinoSceneParams& P = const_cast<FDinoSceneParams&>(FDinoSceneParams::Get());
	P.Scene = N.Scene; P.Species = N.Species; P.Count = N.Count; P.Distance = N.Distance; P.Place = N.Place; P.Hour = N.Hour; P.Weather = N.Weather; P.Season = N.Season; P.Seed = N.Seed; P.AutoPlay = N.AutoPlay; P.Camera = N.Camera; P.Given = N.Given;
	UDinoEcosystem* E = UDinoEcosystem::Get(this); E->Clear(); if (UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(this)) T->ClearAll();
	FDinoRandom::SetSeed(N.Seed);
	if (UNatureSubsystem* Na = UNatureSubsystem::Get(this)) { Na->SetSeed(N.Seed); Na->SetSeasonType(N.Season); Na->SetHour(N.Hour); Na->SetWeather(N.Weather, 0.f); }
	APlayerController* C = W->GetFirstPlayerController(); AGameModeBase* G = W->GetAuthGameMode();
	if (C && G)
	{
		if (APawn* Old = C->GetPawn()) { C->UnPossess(); Old->Destroy(); }
		G->RestartPlayer(C);
		if (UDinoUISubsystem* UI = UDinoUISubsystem::Get(this)) UI->StartHunt(false);      // a trophy page left open would keep the next hunter from moving
		if (ADinoHunterPawn* H = Cast<ADinoHunterPawn>(C->GetPawn())) { H->SetControl(true); if (N.AutoPlay != EDinoAutoPlay::None || N.Camera == EDinoCamera::Scope) H->SetDriver(MakeShared<FHunterAutopilot>(N.AutoPlay)); }
	}
	FDinoStart St; St.bStaged = int32(N.Species) < 7; if (St.bStaged) St.Species = N.Species; St.Count = N.Count; St.Distance = N.Distance; E->Begin(St);
	if (UDinoCameraDirector* D = UDinoCameraDirector::Get(this)) D->SetMode(N.Camera);
	FDinoEvents::Add(TEXT("probe"), C ? static_cast<const UObject*>(C->GetPawn()) : this, C && C->GetPawn() ? C->GetPawn()->GetActorLocation() : FVector::ZeroVector, FString::Printf(TEXT("{\"scene\":\"%s\",\"seconds\":%.0f}"), *S.Name, S.Seconds));
}
