#include "Sound/DinoSoundTest.h"
#include "Sound/DinoSound.h"
#include "Sound/DinoSoundWorld.h"
#include "Core/DinoRandom.h"
#include "AudioDevice.h"
#include "AudioThread.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "ISubmixBufferListener.h"
#include "HAL/IConsoleManager.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/DelayedAutoRegister.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Sound/SoundSubmix.h"

// the offline device renders as much per tick as this value says when it is created; everything on one thread = the same result every time
static FDelayedAutoRegisterHelper GDinoSndTestEarly(EDelayedRegisterRunPhase::ObjectSystemReady, []
{
	if (!FCString::Strifind(FCommandLine::Get(), TEXT("-SndTest=")) || !GConfig) return;
	GConfig->SetBool(TEXT("Audio"), TEXT("UseAudioThread"), false, GEngineIni); FApp::SetDeltaTime(1.0 / 60.0);
});

class FDinoSndTap : public ISubmixBufferListener
{
public:
	virtual void OnNewSubmixBuffer(const USoundSubmix*, float* A, int32 N, int32 C, const int32 Rate, double) override
	{
		if (!bOn) return;
		Sr = Rate; for (int32 i = 0; i + C <= N; i += C) { D.Add(A[i]); D.Add(C > 1 ? A[i + 1] : A[i]); }
	}
	virtual const FString& GetListenerName() const override { static const FString N(TEXT("DinoSndTap")); return N; }
	bool bOn = false; int32 Sr = 48000; TArray<float> D;     // touched on the audio thread only
	static void Write(const FString& File, const TArray<float>& D, int32 Sr)
	{
		TArray<uint8> B; const uint32 Bytes = D.Num() * 4; B.Reserve(Bytes + 44);
		auto U32 = [&](uint32 V) { B.Append(reinterpret_cast<uint8*>(&V), 4); }; auto U16 = [&](uint16 V) { B.Append(reinterpret_cast<uint8*>(&V), 2); };
		B.Append(reinterpret_cast<const uint8*>("RIFF"), 4); U32(36 + Bytes); B.Append(reinterpret_cast<const uint8*>("WAVEfmt "), 8); U32(16); U16(3); U16(2); U32(Sr); U32(Sr * 8); U16(8); U16(32);
		B.Append(reinterpret_cast<const uint8*>("data"), 4); U32(Bytes); B.Append(reinterpret_cast<const uint8*>(D.GetData()), Bytes);
		FFileHelper::SaveArrayToFile(B, *File);
	}
};

bool UDinoSoundTest::ShouldCreateSubsystem(UObject*) const { return FCString::Strifind(FCommandLine::Get(), TEXT("-SndTest=")) != nullptr; }
FVector UDinoSoundTest::At(double X, double Y, float Up) const { FVector P(X * 100, Y * 100, 0); P.Z = (S->World->ZoneAt(P).Height + Up) * 100; return P; }
void UDinoSoundTest::Mark(const FString& M) { if (bRec) Marks.Add(FString::Printf(TEXT("%.4f %s"), T, *M)); }
void UDinoSoundTest::Look(double X, double Y, float Yaw, float Up) { Cam->SetActorLocationAndRotation(At(X, Y, Up), FRotator(0, Yaw, 0)); }
void UDinoSoundTest::Env(float H, float Season, float Rain, float Wind, float Snow, float Ice)
{
	FDinoSoundWorld& W = *S->World; W.bTestEnv = true; FDinoSoundEnv& E = W.Env; E = FDinoSoundEnv();
	E.Hour = H; E.Season = Season; E.Rain = Rain; E.Wetness = Rain > 0 ? 1.f : 0.f; E.SnowCover = Snow; E.IceCover = Ice; E.bMorning = H < 12;
	E.SunElevation = 55.f * FMath::Sin((H - 5.f) / 16.f * PI) * (H < 5 || H > 21 ? 1.f : 1.f); if (H < 5) E.SunElevation = -8.f * (5.f - H); if (H > 21) E.SunElevation = -8.f * (H - 21.f);
	E.Temperature = Season >= 3 ? -6.f : 19.f; E.LeafFall = Season >= 2.8f ? 1.f : 0.f; W.TestWind = Wind; W.TestGust = 0.55f;
}
void UDinoSoundTest::Reset()
{
	for (FDinoSoundActive& V : S->Active) if (V.C) V.C->DestroyComponent();
	S->Active.Reset(); S->Hushes.Reset(); S->Deaf = 0; S->Counter = 0; S->Order = 0; S->Now = 0; S->Frame = 0; S->LifeRng = FDinoRandom::Stream(TEXT("sndlife"), 0); S->bHunterGiven = false; S->bOnlyAsked = false;
	for (auto& A : S->WaterEar) for (auto& B : A) B = UDinoSoundSubsystem::FWaterEar();
	S->bWaterInit = false; S->Animals.Reset(); S->WorldVol = S->WorldVolTo = 1; S->HeldFor = 0; S->bHeld = false; S->BeatIn = 0; S->ClothIn = S->BrushIn = 0; for (FDinoSoundDef& D : S->Defs) D.Last = -1;
	TUniquePtr<FDinoSoundWorld> W = MakeUnique<FDinoSoundWorld>(); W->Load(); S->World = MoveTemp(W);
	Step = 0; Next = 0;
}

void UDinoSoundTest::Build()
{
	auto Add = [&](const TCHAR* N, float Sec, TFunction<void()> B, TFunction<void(float, float)> R = nullptr) { Scenes.Add({ N, Sec, B, R }); };
	Add(TEXT("forest_day"), 40, [this] { Env(10, 1.4f); Look(150, -950, 0); });
	Add(TEXT("forest_wind"), 30, [this] { Env(14, 1.4f, 0, 8.f); Look(150, -950, 0); });
	Add(TEXT("dawn"), 30, [this] { Env(5.2f, 0.7f, 0, 1.0f); Look(150, -950, 0); });
	Add(TEXT("forest_night"), 40, [this] { Env(0, 1.4f, 0, 0.9f); Look(150, -950, 0); });
	Add(TEXT("meadow"), 30, [this] { Env(13, 1.5f, 0, 3.f); Look(250, 900, 0); });
	Add(TEXT("lake"), 30, [this] { Env(9, 1.5f, 0, 2.f); Look(-165, -260, 197); });
	Add(TEXT("winter_lake"), 60, [this] { Env(16, 3.4f, 0, 1.f, 0.9f, 0.9f); Look(-165, -260, 197); });
	Add(TEXT("rain"), 30, [this] { Env(12, 1.5f, 0.45f, 3.f); Look(150, -950, 0); FDinoHunterBody H; S->SetHunterBody(H); });
	Add(TEXT("after_rain"), 30, [this] { Env(12, 1.5f, 0.f, 1.5f); S->World->Env.Wetness = 0.95f; Look(150, -950, 0); });
	Add(TEXT("storm"), 45, [this] { Env(23, 1.5f, 1.f, 13.f); Look(150, -950, 0); }, [this](float t, float)
	{
		const float At1[3] = { 4, 15, 28 }, Km[3] = { 0.35f, 3.2f, 1.1f };
		if (Step < 3 && t >= At1[Step]) { S->World->Thunder.Add({ At(150 + 1000 * Km[Step], -950), Km[Step] * 1000, Km[Step] * 1000 / 340, 0.9f }); Mark(FString::Printf(TEXT("flash %.2f km"), Km[Step])); ++Step; }
	});
	Add(TEXT("river_walk"), 50, [this] { Env(9, 1.5f, 0, 1.2f); }, [this](float t, float)
	{
		// from the slope down to the ford: 200 m to the edge of the water in 40 s, then standing there, turning once
		const double K = FMath::Clamp(t / 40.0, 0.0, 1.0); const FVector2D Bank(705, 685), Dir(0.707, 0.707); const FVector2D P = Bank + Dir * (200.0 * (1 - K));
		Look(P.X, P.Y, 225 + (t > 42 ? (t - 42) * 45.f : 0)); if (int32(t * 2) != Step) { Step = int32(t * 2); Mark(FString::Printf(TEXT("dist %.1f water %.1f"), 200 * (1 - K), S->World->ZoneAt(At(P.X, P.Y)).WaterDb)); }
	});
	const struct { const TCHAR* N; double X, Y; } Sh[3] = { { TEXT("shot_forest"), 150, -950 }, { TEXT("shot_open"), 250, 900 }, { TEXT("shot_lake"), -165, -260 } };
	for (const auto& Q : Sh) Add(Q.N, 16, [this, Q] { Env(9, 1.5f); Look(Q.X, Q.Y, 197); }, [this](float t, float) { if (!Step && t >= 3) { ++Step; Mark(TEXT("shot")); S->Shot(S->Ear + S->EarFwd * 70, S->EarFwd); } });
	Add(TEXT("shot_far"), 24, [this] { Env(9, 1.5f); Look(250, 900, 0); }, [this](float t, float)
	{
		const float D[3] = { 150, 400, 800 }; if (Step < 3 && t >= 1 + Step * 7) { Mark(FString::Printf(TEXT("shot %.0f m"), D[Step])); const FVector M = S->Ear + FVector(D[Step] * 100, 0, 0); S->Shot(M, (S->Ear + FVector(0, 1500, 0) - M)); ++Step; }
	});
	Add(TEXT("para_call"), 24, [this] { Env(6.5f, 1.5f, 0, 1.f); Look(250, 900, 0); }, [this](float t, float)
	{
		const float D[3] = { 30, 150, 500 }; if (Step < 3 && t >= 1 + Step * 7) { Mark(FString::Printf(TEXT("call %.0f m"), D[Step])); S->Play(TEXT("para_contact"), S->Ear + FVector(D[Step] * 100, 0, 0)); ++Step; }
	});
	Add(TEXT("steps"), 34, [this] { Env(9, 1.5f, 0, 1.f); Look(150, -950, 0); }, [this](float t, float)
	{
		const EDinoSurface Su[8] = { EDinoSurface::ForestFloor, EDinoSurface::Moss, EDinoSurface::Grass, EDinoSurface::Mud, EDinoSurface::Gravel, EDinoSurface::Rock, EDinoSurface::Water, EDinoSurface::Snow };
		if (t < Next) return; const int32 K = Step / 6; if (K >= 8) return;
		const bool Run = Step % 6 > 3; if (Step % 6 == 0) Mark(FString::Printf(TEXT("surface %d"), int32(Su[K])));
		S->HunterStep(Su[K], S->Ear + S->EarRight * (Step & 1 ? 12 : -12) - FVector(0, 0, 160), Run ? 4.5f : 1.4f); Next = t + (Step % 6 == 5 ? 1.2f : Run ? 0.35f : 0.55f); ++Step;
	});
	Add(TEXT("body"), 40, [this] { Env(20.4f, 1.5f, 0, 0.8f); Look(150, -950, 0); }, [this](float t, float)
	{
		FDinoHunterBody H; H.Exhaustion = t < 8 ? 0.05f : t < 16 ? 0.5f : t < 24 ? 1.f : 0.1f; H.HeartBpm = 70 + 90 * H.Exhaustion; H.bHoldingBreath = t > 28 && t < 35; H.SpeedMs = 0; if (H.bHoldingBreath) H.HeartBpm = 105; S->SetHunterBody(H);
	});
	Add(TEXT("trex_pass"), 50, [this] { Env(22, 1.5f, 0, 1.f); S->World->Env.Hour = 7; S->World->Env.SunElevation = 25; Look(150, -950, 0); }, [this](float t, float)
	{
		// an invisible tyrannosaur: 7 t, 1.7 m/s, passes 20 m in front from left to right, arrives after 10 s
		const float Y = -45 + (t - 10) * 1.9f; const FVector P = At(170, -950 + Y);
		if (t > 8 && t < 45) { S->Hush(P, 9000, 0.92f, 22); S->LoopAt(1000, TEXT("trex_breath_loop"), S->DefaultDb(TEXT("trex_breath_loop")), nullptr, P + FVector(0, 200, 380)); }
		if (t > 10 && t < 45 && t >= Next) { Next = t + 1.15f; S->AnimalStep(7000, EDinoSurface::ForestFloor, P); Mark(FString::Printf(TEXT("step y %.0f d %.0f"), Y, FVector::Dist(P, S->Ear) / 100)); }
	});
	Add(TEXT("distance"), 40, [this] { Env(12, 1.5f, 0, 0.5f); S->bOnlyAsked = true; Look(250, 900, 0); }, [this](float t, float)
	{
		const float D[10] = { 2, 4, 8, 16, 32, 64, 128, 256, 512, 1000 }; if (Step < 10 && t >= 0.5f + Step * 4) { const FVector P = S->Ear + FVector(D[Step] * 100, 0, 0); Mark(FString::Printf(TEXT("call %.0f m"), D[Step])); S->Counter = 0; for (auto& Q : S->Defs) Q.Last = -1; S->Play(TEXT("tri_alarm"), P); ++Step; }
	});
	Add(TEXT("circle"), 24, [this] { Env(12, 1.5f, 0, 0.5f); S->bOnlyAsked = true; Look(250, 900, 0); }, [this](float t, float)
	{
		const float A = t / 24 * 2 * PI; S->LoopAt(1000, TEXT("camp_fire_loop"), 70, nullptr, S->Ear + FVector(FMath::Cos(A), FMath::Sin(A), 0) * 500); if (int32(t) != Step) { Step = int32(t); Mark(FString::Printf(TEXT("az %.0f"), A * 180 / PI)); }
	});
	Add(TEXT("loops"), 130, [this] { Env(12, 1.5f, 0, 0.5f); S->bOnlyAsked = true; Look(250, 900, 0); }, [this](float, float) { S->Loop(500, TEXT("rain_leaves"), 60, FVector(1, 0, 0)); });
	Add(TEXT("stress"), 20, [this] { Env(12, 1.5f, 0.9f, 12.f); Look(-165, -260, 197); }, [this](float t, float)
	{
		static const FName N[8] = { "dstep_giant_soil", "tri_alarm", "para_alarm", "bush_push_big", "galli_flock", "branch_break_big", "trunk_hit", "rifle_impact_rock" };
		FRandomStream R(int32(t * 1000)); for (int32 i = 0; i < 2; ++i) S->Play(N[R.RandRange(0, 7)], S->Ear + FVector(R.FRandRange(-60, 60), R.FRandRange(-60, 60), 0) * 100);
		if (t > Next) { Next = t + 3; S->Shot(S->Ear + S->EarFwd * 50, S->EarFwd); }
	});
	Add(TEXT("hush"), 60, [this] { Env(9, 0.9f, 0, 1.f); Look(150, -950, 0); }, [this](float t, float) { if (!Step && t >= 12) { ++Step; Mark(TEXT("hush")); S->Hush(S->Ear, 20000, 1, 40); } if (int32(t) != int32(Next)) { Next = t; Mark(FString::Printf(TEXT("bg %.1f"), S->BackgroundDb(S->Ear))); } });
	Add(TEXT("all"), 1, [this] { Env(12, 1.5f); Look(250, 900, 0); S->bOnlyAsked = true; }, [this](float, float) {});
}

void UDinoSoundTest::Tick(float Dt)
{
	Super::Tick(Dt);
	UWorld* W = GetWorld(); APlayerController* PC = W->GetFirstPlayerController(); if (!PC) return;
	if (!bInit)
	{
		bInit = true; S = W->GetSubsystem<UDinoSoundSubsystem>(); Cam = W->SpawnActor<ACameraActor>(); FString L; FParse::Value(FCommandLine::Get(), TEXT("-SndTest="), L, false); FParse::Value(FCommandLine::Get(), TEXT("-SndOut="), OutDir);
		if (!S || !S->bReady) { UE_LOG(LogTemp, Error, TEXT("SndTest: the sound subsystem is not ready")); FPlatformMisc::RequestExit(false); return; }
		Build(); TArray<FString> N; L.ParseIntoArray(N, TEXT(",")); for (const FString& X : N) for (const FScene& Q : Scenes) if (Q.Name == X || X == TEXT("every")) Todo.Add(Q);
		Tap = MakeShared<FDinoSndTap, ESPMode::ThreadSafe>(); FAudioDevice* D = W->GetAudioDeviceRaw(); D->RegisterSubmixBufferListener(StaticCastSharedRef<ISubmixBufferListener>(Tap.ToSharedRef()), D->GetMainSubmixObject());
		T = 1e9f;
	}
	PC->SetViewTarget(Cam); if (PC->PlayerCameraManager) PC->PlayerCameraManager->UpdateCamera(0.f);
	T += Dt; const FScene* Q = Todo.IsValidIndex(Cur) ? &Todo[Cur] : nullptr; TSharedPtr<FDinoSndTap, ESPMode::ThreadSafe> K = Tap;
	if (bRec && Q && T >= Q->Seconds)
	{
		const FString F = OutDir / Q->Name; bRec = false;
		FAudioThread::RunCommandOnAudioThread([K, F] { K->bOn = false; FDinoSndTap::Write(F + TEXT(".wav"), K->D, K->Sr); K->D.Reset(); });
		FFileHelper::SaveStringArrayToFile(Marks, *(F + TEXT(".txt")));
		UE_LOG(LogTemp, Display, TEXT("SndTest %s: %.0f s in %.1f s of real time, tick %.3f ms mean, voices max %d"), *Q->Name, T, FPlatformTime::Seconds() - Wall, 1000 * Cost / FMath::Max(1, CostN), PeakVoices);
		Reset(); S->bOnlyAsked = true; T = -9.f;      // nine seconds between the scenes, all echoes die
	}
	else if (!bRec && (Cur < 0 || T >= 0) && Cur + 1 < Todo.Num())
	{
		++Cur; Reset(); Todo[Cur].Begin(); T = 0; bRec = true; Marks.Reset(); Wall = FPlatformTime::Seconds(); Cost = 0; CostN = PeakVoices = 0;
		PC->PlayerCameraManager->UpdateCamera(0.f);
		FAudioThread::RunCommandOnAudioThread([K] { K->bOn = true; K->D.Reset(); });
	}
	else if (!bRec && Cur + 1 >= Todo.Num() && T >= 0) { FAudioCommandFence Fe; Fe.BeginFence(); Fe.Wait(); FPlatformMisc::RequestExit(false); return; }
	// the sound of this tick: wait until new sounds are open, then render exactly one frame (the recorder of the capture team does the same)
	if (FAudioDevice* D = W->GetAudioDeviceRaw(); D && D->IsNonRealtime())
		if (IConsoleVariable* Every = IConsoleManager::Get().FindConsoleVariable(TEXT("au.nrt.RenderEveryTick")))
		{
			Every->Set(0, ECVF_SetByConsole); const double Old = FApp::GetDeltaTime(), T0 = FPlatformTime::Seconds(); FApp::SetDeltaTime(0.0);
			for (;;)
			{
				bool bWait = false; for (const TPair<FWaveInstance*, FSoundSource*>& P : D->GetWaveInstanceSourceMap()) bWait |= P.Value && !P.Value->IsInitialized();
				if (!bWait || FPlatformTime::Seconds() - T0 > 0.5) break;
				D->Update(true); FPlatformProcess::SleepNoStats(0.0002f);
			}
			Every->Set(1, ECVF_SetByConsole); D->Update(true); Every->Set(0, ECVF_SetByConsole); FApp::SetDeltaTime(Old);
		}
	if (bRec) { S->ReadEar(); if (Todo[Cur].Run) Todo[Cur].Run(T, Dt); PeakVoices = FMath::Max(PeakVoices, S->Active.Num()); }
}
