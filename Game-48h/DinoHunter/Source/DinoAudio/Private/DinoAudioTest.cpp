#include "DinoAudioTest.h"
#include "ActiveSound.h"
#include "Audio.h"
#include "AudioDevice.h"
#include "AudioMixerDevice.h"
#include "AudioMixerPlatformNonRealtime.h"
#include "AudioThread.h"
#include "Camera/CameraActor.h"
#include "DinoAmbience.h"
#include "DinoAudio.h"
#include "DinoEnv.h"
#include "DinoLaunchParams.h"
#include "DinoWorldMap.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "ISubmixBufferListener.h"
#include "Misc/CommandLine.h"
#include "Misc/CoreDelegates.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Sound/SoundSubmix.h"

struct FDinoAudioCapture final : public ISubmixBufferListener
{
	FCriticalSection Lock;
	TArray64<float> Samples;
	int32 Channels = 2;
	std::atomic<bool> bOn{ false };
	Audio::FMixerPlatformNonRealtime* Nrt = nullptr;
	FAudioCommandFence Fence;
	double Step = 1.0 / 60.0;

	virtual void OnNewSubmixBuffer(const USoundSubmix*, float* Data, int32 Num, int32 InChannels, const int32, double) override
	{
		if (!bOn) return;
		FScopeLock L(&Lock);
		Channels = InChannels;
		Samples.Append(Data, Num);
	}
	virtual const FString& GetListenerName() const override { static const FString N(TEXT("DinoAudioTest")); return N; }
};

bool FDinoAudioTest::IsRequested()
{
	FString V;
	return FParse::Param(FCommandLine::Get(), TEXT("TestAudio")) || FParse::Value(FCommandLine::Get(), TEXT("-TestAudio="), V);
}

FDinoAudioTest::FDinoAudioTest(UDinoAudioSubsystem& InA) : A(InA)
{
	FString Wanted;
	FParse::Value(FCommandLine::Get(), TEXT("-TestAudio="), Wanted, false);
	if (FParse::Value(FCommandLine::Get(), TEXT("-TestAudioOut="), OutFile, false))
	{
		FString Root;
		FParse::Value(FCommandLine::Get(), TEXT("-GameRoot="), Root, true);
		if (FPaths::IsRelative(OutFile)) OutFile = (Root.IsEmpty() ? FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("..")) : Root) / OutFile;
		StartCapture(OutFile);
	}
	Build(Wanted);
}

FDinoAudioTest::~FDinoAudioTest()
{
	FCoreDelegates::OnEndFrame.Remove(EndFrame);
}

void FDinoAudioTest::StartCapture(const FString& File)
{
	Capture = MakeShared<FDinoAudioCapture, ESPMode::ThreadSafe>();
	FAudioDevice* Dev = A.GetWorld()->GetAudioDeviceRaw();
	if (!Dev) { UE_LOG(LogDino, Error, TEXT("TESTAUDIO no audio device")); return; }
	for (const TCHAR* C : { TEXT("au.nrt.RenderEveryTick 0"), TEXT("au.ForceSyncAudioDecodes 1"), TEXT("au.NeverMuteNonRealtimeAudioDevices 1"), TEXT("au.NeverDisableSubmixes 1"), TEXT("t.MaxFPS 0") }) GEngine->Exec(A.GetWorld(), C);
	Audio::IAudioMixerPlatformInterface* P = static_cast<Audio::FMixerDevice*>(Dev)->GetAudioMixerPlatform();
	if (P && P->IsNonRealtime())
	{
		Capture->Nrt = static_cast<Audio::FMixerPlatformNonRealtime*>(P);
		FApp::SetUseFixedTimeStep(true);
		FApp::SetFixedDeltaTime(Capture->Step);
		TSharedPtr<FDinoAudioCapture, ESPMode::ThreadSafe> C = Capture;
		EndFrame = FCoreDelegates::OnEndFrame.AddLambda([C]()
		{
			FAudioThread::RunCommandOnAudioThread([C]() { C->Nrt->RenderAudio(C->Step); });
			C->Fence.BeginFence();
			C->Fence.Wait();
		});
	}
	else UE_LOG(LogDino, Warning, TEXT("TESTAUDIO real-time device: add -DeterministicAudio for exact files"));
	Dev->RegisterSubmixBufferListener(Capture.ToSharedRef(), Dev->GetMainSubmixObject());
}

void FDinoAudioTest::Add(double Wait, const FString& Label, TFunction<void()> Do)
{
	Steps.Add({ Cursor, Label, MoveTemp(Do) });
	Cursor += Wait;
}

void FDinoAudioTest::Go(FName View)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	Base = FVector(0, 0, 170);
	Rot = FRotator::ZeroRotator;
	if (const FDinoWorldMap::FViewpoint* V = M.FindView(View)) { Base = V->Pos; Rot = FRotator(0, V->Rot.Yaw, 0); }
	if (M.IsLoaded()) Base.Z = FMath::Max(M.Height(Base.X, Base.Y), M.Water(Base.X, Base.Y)) + 170.f;
	UWorld* W = A.GetWorld();
	if (!Camera.IsValid()) Camera = W->SpawnActor<ACameraActor>();
	Camera->SetActorLocationAndRotation(Base, Rot);
	if (APlayerController* PC = W->GetFirstPlayerController()) PC->SetViewTarget(Camera.Get());
	A.Ear = Base;
	A.EarFwd = Rot.Vector();
	A.NextPlace = 0.0;
}

FVector FDinoAudioTest::Ahead(float Metres, float Deg, float Up) const
{
	FVector P = Base + FRotator(0, Rot.Yaw + Deg, 0).Vector() * Metres * 100.f;
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	P.Z = (M.IsLoaded() ? FMath::Max(M.Height(P.X, P.Y), M.Water(P.X, P.Y)) : Base.Z - 170.f) + Up;
	return P;
}

AActor* FDinoAudioTest::Puppet(int32 I, const FVector& Pos)
{
	while (Puppets.Num() <= I)
	{
		AActor* P = A.GetWorld()->SpawnActor<AActor>();
		USceneComponent* C = NewObject<USceneComponent>(P);
		P->SetRootComponent(C);
		C->RegisterComponent();
		Puppets.Add(P);
	}
	Puppets[I]->SetActorLocation(Pos);
	return Puppets[I].Get();
}

void FDinoAudioTest::Build(const FString& Wanted)
{
	const auto Want = [&](const TCHAR* N) { return Wanted.IsEmpty() || Wanted.Equals(TEXT("all"), ESearchCase::IgnoreCase) || Wanted.Contains(N); };
	UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(&A);
	const auto Scene = [this, Env](FName View, float Hour, EDinoWeather W, EDinoSeason S, uint32 Mask)
	{
		return [this, Env, View, Hour, W, S, Mask]()
		{
			Env->SetNow(Hour, W, S, 7);
			Env->bFreezeTime = true;
			A.Ambience->Mask = Mask;
			A.Ambience->ClearSingers();
			A.ShotLife = 1.f;
			A.ShotHold = 0.f;
			A.Life = A.LifeTarget = 1.f;
			Go(View);
		};
	};
	const auto Shot2D = [this](const TCHAR* N, float V = 1.f) { return [this, N, V]() { A.Play2D(N, V); }; };
	constexpr uint32 Quiet = 0, All = 0xffffffff;

	if (Want(TEXT("rifle")))
	{
		for (const TCHAR* V : { TEXT("OldForest"), TEXT("Meadow"), TEXT("Lake") })
		{
			Add(1.0, FString::Printf(TEXT("== rifle at %s"), V), Scene(V, 9.f, EDinoWeather::Clear, EDinoSeason::Summer, 1 | 4));
			Add(1.2, TEXT("rifle_raise"), Shot2D(TEXT("rifle_raise")));
			Add(0.8, TEXT("safety_off"), Shot2D(TEXT("safety_off")));
			Add(2.2, TEXT("shot"), Shot2D(TEXT("shot")));
			Add(0.45, TEXT("bolt_open"), Shot2D(TEXT("bolt_open")));
			Add(0.35, TEXT("case_eject"), Shot2D(TEXT("case_eject")));
			Add(0.7, TEXT("bolt_close"), [this]() { A.Play2D(TEXT("bolt_close")); A.PlayAt(TEXT("case_soil"), Ahead(1.f, 80.f)); });
			Add(4.5, TEXT("echoes"), []() {});
		}
		Add(0.5, TEXT("== reload"), Scene(TEXT("Meadow"), 9.f, EDinoWeather::Clear, EDinoSeason::Summer, Quiet));
		Add(0.8, TEXT("bolt_open"), Shot2D(TEXT("bolt_open")));
		for (int32 i = 0; i < 4; ++i) Add(0.75, TEXT("round_insert"), [this]() { A.Play2D(TEXT("round_insert")); A.Play2D(TEXT("cloth_move"), 0.7f); });
		Add(0.9, TEXT("bolt_close"), Shot2D(TEXT("bolt_close")));
		for (const TCHAR* N : { TEXT("dry_click"), TEXT("safety_on"), TEXT("scope_click"), TEXT("scope_click"), TEXT("cloth_move"), TEXT("leather_creak"), TEXT("sling"), TEXT("rifle_lower"), TEXT("case_stone") }) Add(1.0, N, Shot2D(N));
	}
	if (Want(TEXT("distance")))
	{
		Add(1.0, TEXT("== shots from afar"), Scene(TEXT("Meadow"), 9.f, EDinoWeather::Clear, EDinoSeason::Summer, 1));
		for (float D : { 60.f, 200.f, 340.f, 900.f }) Add(5.0 + D / 340.0, FString::Printf(TEXT("shot %.0f m, sound after %.2f s"), D, D / 340.f), [this, D]() { A.PlayAt(TEXT("shot"), Ahead(D, 20.f, 160.f)); });
		for (const TCHAR* N : { TEXT("impact_flesh"), TEXT("impact_bone"), TEXT("impact_armor"), TEXT("impact_wood"), TEXT("impact_stone"), TEXT("impact_soil"), TEXT("impact_water") })
			Add(1.6, FString(N) + TEXT(" 90 m"), [this, N]() { A.PlayAt(N, Ahead(90.f, -15.f, 100.f)); });
	}
	if (Want(TEXT("hunter")))
	{
		Add(0.5, TEXT("== steps of the hunter"), Scene(TEXT("Meadow"), 9.f, EDinoWeather::Clear, EDinoSeason::Summer, Quiet));
		for (int32 S = 0; S <= (int32)EDinoSurface::Ice; ++S)
		{
			for (float Sp : { 0.2f, 0.5f, 0.85f })
			{
				const double Gap = Sp < 0.33f ? 0.78 : Sp < 0.66f ? 0.52 : 0.33;
				for (int32 i = 0; i < 6; ++i)
				{
					Add(i == 5 ? Gap + 0.5 : Gap, i ? TEXT("") : FString::Printf(TEXT("step %s %.1f"), Dino::ToString((EDinoSurface)S), Sp), [this, S, Sp]() { ++A.TickNo; A.PlayHunterStep((EDinoSurface)S, Sp); });
				}
			}
		}
		for (const TCHAR* N : { TEXT("brush_fern"), TEXT("brush_grass"), TEXT("brush_branch"), TEXT("land_soft"), TEXT("fall_body"), TEXT("water_enter"), TEXT("swim_stroke"), TEXT("swim_stroke"), TEXT("hurt") }) Add(1.4, N, Shot2D(N));
		for (int32 i = 0; i < 60 * 24; ++i)
		{
			// Rest, sprint, recovery, held breath until the air is gone.
			const float T = i / 60.f, Ex = T < 5.f ? 0.1f : T < 11.f ? 1.f : FMath::Max(0.1f, 1.f - (T - 11.f) / 5.f);
			const bool bHold = T > 16.f && T < 23.f;
			const float Left = bHold ? 1.f - (T - 16.f) / 7.f : 1.f;
			Add(1.0 / 60.0, i % 300 ? TEXT("") : FString::Printf(TEXT("breathing %.0f s"), T), [this, Ex, bHold, Left]() { A.SetBreathing(Ex, bHold, Left); });
		}
	}
	if (Want(TEXT("animals")))
	{
		Add(0.5, TEXT("== steps of animals"), Scene(TEXT("Meadow"), 9.f, EDinoWeather::Clear, EDinoSeason::Summer, 1));
		struct FWalk { float Mass, From, To, Speed, Stride; EDinoSurface S; };
		for (const FWalk& W : { FWalk{ 8000, 70, 7, 1.9f, 1.35f, EDinoSurface::ForestFloor }, FWalk{ 7000, 25, 12, 1.3f, 0.9f, EDinoSurface::ShallowWater }, FWalk{ 3500, 40, 10, 2.f, 0.8f, EDinoSurface::Mud },
			FWalk{ 450, 60, -60, 13.f, 1.6f, EDinoSurface::Grass }, FWalk{ 80, 15, 4, 1.4f, 0.55f, EDinoSurface::ForestFloor }, FWalk{ 7000, 80, 6, 7.5f, 1.5f, EDinoSurface::Grass } })
		{
			bool bFirst = true;
			for (float D = W.From; W.To < W.From ? D > W.To : D < W.To; D -= W.Stride)
			{
				Add(W.Stride / W.Speed, bFirst ? FString::Printf(TEXT("%.0f kg on %s from %.0f to %.0f m"), W.Mass, Dino::ToString(W.S), W.From, W.To) : FString(), [this, D, W]()
				{
					const FVector P = Ahead(D, 0.f) + FRotator(0, Rot.Yaw + 90.f, 0).Vector() * 400.f;
					A.PlayStep(W.S, W.Mass, P, FMath::Clamp(W.Speed / 9.f, 0.1f, 1.f));
					if (W.S == EDinoSurface::ShallowWater && A.Rng.FRand() < 0.6f) A.PlayAt(TEXT("water_wade"), P);
				});
				bFirst = false;
			}
			Cursor += 1.0;
		}
		for (const TCHAR* N : { TEXT("bodyfall_100"), TEXT("bodyfall_450"), TEXT("bodyfall_3000"), TEXT("bodyfall_8000"), TEXT("horn_wood"), TEXT("horn_clash"), TEXT("headclash"), TEXT("club_swing"), TEXT("club_hit"), TEXT("club_wood"), TEXT("jaw_clap"),
			TEXT("foliage_big"), TEXT("branch_break"), TEXT("ground_scrape"), TEXT("tree_fall") }) Add(2.6, FString(N) + TEXT(" 18 m"), [this, N]() { A.PlayAt(N, Ahead(18.f, 12.f, 100.f)); });
		Cursor += 3.0;
	}
	if (Want(TEXT("voices")))
	{
		Add(0.5, TEXT("== voices"), Scene(TEXT("Meadow"), 9.f, EDinoWeather::Clear, EDinoSeason::Summer, 1));
		for (int32 S = 0; S < Dino::NumSpecies; ++S)
		{
			for (int32 C = 0; C < (int32)EDinoCall::Count; ++C)
			{
				const bool bBig = S == 0 || S == 1 || S == 2 || S == 5, bSoft = C >= (int32)EDinoCall::Breath && C <= (int32)EDinoCall::Drink;
				const float D = bSoft ? (bBig ? 6.f : 3.f) : (bBig ? 28.f : 16.f);
				Add(bSoft ? 3.0 : 4.6, FString::Printf(TEXT("%s %s %.0f m"), Dino::ToString((EDinoSpecies)S), *StaticEnum<EDinoCall>()->GetNameStringByValue(C), D), [this, S, C, D]()
				{
					A.PlayCall((EDinoSpecies)S, (EDinoCall)C, Puppet(0, Ahead(D, A.Rng.FRandRange(-40.f, 40.f), 200.f)), C == (int32)EDinoCall::Young ? 0.4f : 1.f);
				});
			}
		}
		Add(6.0, TEXT("Parasaurolophus herd at 250 m"), [this]() { for (int32 i = 0; i < 4; ++i) A.PlayCall(EDinoSpecies::Parasaurolophus, EDinoCall::Contact, Puppet(i, Ahead(250.f + 30.f * i, -30.f + 20.f * i, 300.f)), i == 3 ? 0.4f : 0.9f + 0.05f * i); });
		Add(6.0, TEXT("TRex contact at 220 m"), [this]() { A.PlayCall(EDinoSpecies::TRex, EDinoCall::Contact, Puppet(0, Ahead(220.f, 10.f, 300.f)), 1.f); });
	}
	if (Want(TEXT("wind")))
	{
		for (const TCHAR* V : { TEXT("OldForest"), TEXT("AspenSlope"), TEXT("Meadow") })
		{
			for (float Speed : { 1.5f, 5.f, 11.f })
			{
				Add(14.0, FString::Printf(TEXT("== wind %.1f m/s at %s"), Speed, V), [this, Env, V, Speed, Scene]() { Scene(V, 12.f, EDinoWeather::Clear, EDinoSeason::Summer, 1)(); Env->S.WindSpeed = Speed; });
			}
		}
	}
	if (Want(TEXT("rain")))
	{
		Add(14.0, TEXT("== rain in the old forest"), Scene(TEXT("OldForest"), 14.f, EDinoWeather::Rain, EDinoSeason::Summer, 3));
		Add(14.0, TEXT("== rain at the lake"), Scene(TEXT("Lake"), 14.f, EDinoWeather::Rain, EDinoSeason::Summer, 7));
		Add(12.0, TEXT("== rain on the tent"), [this, Scene]() { Scene(TEXT("Camp"), 21.f, EDinoWeather::Rain, EDinoSeason::Summer, 3)(); A.SetTent(Ahead(1.5f, 0.f, 200.f)); });
		Add(6.0, TEXT("== storm at night, meadow"), [this, Scene]() { A.SetTent(FVector::ZeroVector, false); Scene(TEXT("Meadow"), 23.f, EDinoWeather::Storm, EDinoSeason::Summer, 3)(); });
		Add(14.0, TEXT("lightning 250 m"), [this, Env]() { Env->TriggerLightning(Ahead(250.f, 30.f), 1.f); });
		Add(18.0, TEXT("lightning 1200 m"), [this, Env]() { Env->TriggerLightning(Ahead(1200.f, -40.f), 0.9f); });
		Add(24.0, TEXT("lightning 3500 m"), [this, Env]() { Env->TriggerLightning(Ahead(3500.f, 10.f), 0.6f); });
		Add(10.0, TEXT("== snowfall"), Scene(TEXT("OldForest"), 12.f, EDinoWeather::Snow, EDinoSeason::Winter, 3));
	}
	if (Want(TEXT("water")))
	{
		Add(14.0, TEXT("== river view"), Scene(TEXT("River"), 12.f, EDinoWeather::Clear, EDinoSeason::Summer, 5));
		Add(14.0, TEXT("== at the bank of the river"), [this, Scene]()
		{
			Scene(TEXT("River"), 12.f, EDinoWeather::Clear, EDinoSeason::Summer, 5)();
			const FDinoWorldMap& M = FDinoWorldMap::Get();
			for (float R = 5.f; R < 400.f; R += 3.f) for (float D = 0.f; D < 360.f; D += 15.f)
			{
				const FVector P = Ahead(R, D);
				if (M.WaterDepth(P.X, P.Y) > 5.f && M.Flow(P.X, P.Y).Size() > 60.f)
				{
					Base = Ahead(FMath::Max(0.f, R - 4.f), D, 170.f);
					Camera->SetActorLocation(Base);
					return;
				}
			}
		});
		Add(14.0, TEXT("== shore of the lake"), Scene(TEXT("Lake"), 12.f, EDinoWeather::Clear, EDinoSeason::Summer, 5));
	}
	if (Want(TEXT("life")))
	{
		struct FLife { const TCHAR* View; float Hour; EDinoWeather W; EDinoSeason S; const TCHAR* Name; };
		for (const FLife& L : { FLife{ TEXT("OldForest"), 5.7f, EDinoWeather::Clear, EDinoSeason::Spring, TEXT("spring dawn, old forest") }, FLife{ TEXT("Meadow"), 13.f, EDinoWeather::Clear, EDinoSeason::Summer, TEXT("summer noon, meadow") },
			FLife{ TEXT("AspenSlope"), 7.f, EDinoWeather::Clear, EDinoSeason::Summer, TEXT("summer morning, aspens") }, FLife{ TEXT("Meadow"), 23.5f, EDinoWeather::Clear, EDinoSeason::Summer, TEXT("summer night, meadow") },
			FLife{ TEXT("Lake"), 21.5f, EDinoWeather::Clear, EDinoSeason::Spring, TEXT("spring night, lake") }, FLife{ TEXT("Lake"), 19.7f, EDinoWeather::Clear, EDinoSeason::Summer, TEXT("summer evening, lake") },
			FLife{ TEXT("AspenSlope"), 15.f, EDinoWeather::Clear, EDinoSeason::Autumn, TEXT("autumn afternoon, aspens") }, FLife{ TEXT("Lake"), 11.f, EDinoWeather::Clear, EDinoSeason::Winter, TEXT("winter day, lake") } })
		{
			Add(40.0, FString::Printf(TEXT("== life: %s"), L.Name), Scene(L.View, L.Hour, L.W, L.S, All));
		}
	}
	if (Want(TEXT("story")))
	{
		Add(20.0, TEXT("== story: morning in the forest"), Scene(TEXT("OldForest"), 6.2f, EDinoWeather::Clear, EDinoSeason::Summer, All));
		Add(9.0, TEXT("own shot: birds stop"), [this]() { A.Play2D(TEXT("shot")); });
		Add(6.0, TEXT("life level 0"), [this]() { A.SetLifeLevel(0.f, 3.f); });
		for (int32 i = 0; i < 18; ++i)
		{
			const float D = 75.f - 3.6f * i;
			Add(0.95, i ? TEXT("") : TEXT("the tyrannosaur comes"), [this, D, i]()
			{
				A.PlayStep(EDinoSurface::ForestFloor, 8000.f, Ahead(D, 25.f), 0.25f);
				if (i % 4 == 1) A.PlayAt(TEXT("foliage_big"), Ahead(D, 25.f, 200.f));
				if (i == 9) A.PlayCall(EDinoSpecies::TRex, EDinoCall::Breath, Puppet(0, Ahead(D - 4.f, 25.f, 350.f)));
			});
		}
		Add(5.0, TEXT("sniff"), [this]() { A.PlayCall(EDinoSpecies::TRex, EDinoCall::Sniff, Puppet(0, Ahead(9.f, 25.f, 350.f))); });
		Add(7.0, TEXT("boom"), [this]() { A.PlayCall(EDinoSpecies::TRex, EDinoCall::Contact, Puppet(0, Ahead(9.f, 25.f, 350.f))); });
	}
	if (Want(TEXT("camp")))
	{
		Add(12.0, TEXT("== camp fire, evening"), [this, Scene]() { Scene(TEXT("Camp"), 21.f, EDinoWeather::Clear, EDinoSeason::Summer, All)(); A.SetFire(Ahead(2.5f, 10.f, 30.f), 1.f); });
		for (const TCHAR* N : { TEXT("fire_log"), TEXT("match_light"), TEXT("tent_zip"), TEXT("mug_set") }) Add(1.8, N, [this, N]() { A.PlayAt(N, Ahead(2.f, -20.f, 60.f)); });
		for (const TCHAR* N : { TEXT("book_open"), TEXT("page_turn"), TEXT("pencil"), TEXT("trophy_stamp"), TEXT("book_close"), TEXT("ui_move"), TEXT("ui_move"), TEXT("ui_select"), TEXT("ui_back") }) Add(1.1, N, Shot2D(N));
		Add(16.0, TEXT("menu"), [this]() { A.SetFire(FVector::ZeroVector, 0.f); A.SetMenu(1.f); });
		Add(3.0, TEXT("menu off"), [this]() { A.SetMenu(0.f); });
	}
	Add(0.0, TEXT("end"), [this]() { Finish(); });
}

/** dino.Audio.Debug 2: what the engine really plays, once a second. */
static void DumpEngine(UDinoAudioSubsystem& A)
{
	FAudioDevice* Dev = A.GetWorld()->GetAudioDeviceRaw();
	if (!Dev) return;
	FAudioThread::RunCommandOnAudioThread([Dev]()
	{
		FVector L(0);
		Dev->GetListenerPosition(0, L, false);
		UE_LOG(LogDino, Display, TEXT("ENGINE %d sounds, %d listeners, listener %s"), Dev->GetActiveSounds().Num(), Dev->GetListeners().Num(), *L.ToCompactString());
		for (const FActiveSound* S : Dev->GetActiveSounds())
		{
			for (const auto& [Key, W] : S->GetWaveInstances())
			{
				UE_LOG(LogDino, Display, TEXT("ENGINE   %s volume %.4f with distance %.4f azimuth %.1f spatial %d fades %d"), *W->WaveData->GetName(), W->GetVolume(), W->GetVolumeWithDistanceAndOcclusionAttenuation(),
					W->AbsoluteAzimuth, W->GetUseSpatialization() ? 1 : 0, S->bIsStopping ? 1 : 0);
			}
			if (!S->GetWaveInstances().Num()) UE_LOG(LogDino, Display, TEXT("ENGINE   %s has no wave instance, volume %.4f"), S->GetSound() ? *S->GetSound()->GetName() : TEXT("?"), S->GetVolume());
		}
	});
}

void FDinoAudioTest::Tick(float Dt)
{
	if (bDone) return;
	static IConsoleVariable* Debug = IConsoleManager::Get().FindConsoleVariable(TEXT("dino.Audio.Debug"));
	if (Debug && Debug->GetInt() > 1 && FMath::FloorToInt(A.Now()) != FMath::FloorToInt(A.Now() - Dt)) DumpEngine(A);
	const double Now = A.Now();
	if (T0 < 0.0)
	{
		if (Now < 1.0) return;
		T0 = Now;
		if (Capture) Capture->bOn = true;
	}
	while (Next < Steps.Num() && Steps[Next].At <= Now - T0)
	{
		const FStep& S = Steps[Next++];
		if (!S.Label.IsEmpty())
		{
			UE_LOG(LogDino, Display, TEXT("TESTAUDIO %7.2f %s"), Now - T0, *S.Label);
			Lines.Add(FString::Printf(TEXT("[%.3f, \"%s\"]"), Now - T0, *S.Label));
		}
		S.Do();
		if (bDone) return;
	}
}

void FDinoAudioTest::Finish()
{
	bDone = true;
	if (Capture)
	{
		Capture->bOn = false;
		FScopeLock L(&Capture->Lock);
		const TArray64<float>& F = Capture->Samples;
		TUniquePtr<FArchive> Ar(IFileManager::Get().CreateFileWriter(*OutFile));
		if (Ar)
		{
			// 32 bit float WAV.
			const uint32 Bytes = (uint32)(F.Num() * 4);
			struct { ANSICHAR R[4]; uint32 S; ANSICHAR W[8]; uint32 FS; uint16 Tag, Ch; uint32 Rate, Bps; uint16 Align, Bits; ANSICHAR D[4]; uint32 DS; } H;
			FMemory::Memcpy(H.R, "RIFF", 4);
			H.S = 36 + Bytes;
			FMemory::Memcpy(H.W, "WAVEfmt ", 8);
			H.FS = 16;
			H.Tag = 3;
			H.Ch = (uint16)Capture->Channels;
			H.Rate = 48000;
			H.Bps = 48000 * Capture->Channels * 4;
			H.Align = (uint16)(Capture->Channels * 4);
			H.Bits = 32;
			FMemory::Memcpy(H.D, "data", 4);
			H.DS = Bytes;
			Ar->Serialize(&H, 44);
			Ar->Serialize(const_cast<float*>(F.GetData()), F.Num() * 4);
		}
		FFileHelper::SaveStringToFile(TEXT("[") + FString::Join(Lines, TEXT(",\n")) + TEXT("]"), *FPaths::ChangeExtension(OutFile, TEXT("json")));
		UE_LOG(LogDino, Display, TEXT("TESTAUDIO written %s: %.2f s, %d channels"), *OutFile, F.Num() / 48000.0 / FMath::Max(1, Capture->Channels), Capture->Channels);
	}
	UE_LOG(LogDino, Display, TEXT("TESTAUDIO done"));
	FPlatformMisc::RequestExit(false);
}
