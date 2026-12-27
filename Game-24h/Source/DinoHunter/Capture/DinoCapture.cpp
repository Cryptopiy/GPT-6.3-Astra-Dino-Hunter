#include "Capture/DinoCapture.h"
#include "Capture/DinoCaptureTimeStep.h"
#include "Capture/DinoEventsStore.h"
#include "Capture/DinoFrameWriter.h"
#include "Capture/DinoSceneParams.h"
#include "DinoHunterModule.h"

#include "Audio.h"
#include "AudioDevice.h"
#include "ContentStreaming.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/WorldSettings.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformFileManager.h"
#include "ISubmixBufferListener.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/CoreDelegates.h"
#include "Misc/DelayedAutoRegister.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PipelineStateCache.h"
#include "RenderingThread.h"
#include "ShaderPipelineCache.h"
#include "Slate/SlateViewportProvider.h"
#include "Sound/SoundSubmix.h"
#include "UObject/Package.h"
#if WITH_EDITOR
#include "AssetCompilingManager.h"
#endif

// ---------------------------------------------------------------------------------------------------------------- sound

/** Collects what the main submix renders. The non-realtime device renders exactly one frame of sound per game tick. */
class FDinoAudioTap : public ISubmixBufferListener
{
public:
	virtual void OnNewSubmixBuffer(const USoundSubmix*, float* Data, int32 NumSamples, int32 NumChannels, const int32 InRate, double) override
	{
		FScopeLock L(&Lock);
		Rate = InRate;
		const int32 Frames = NumSamples / FMath::Max(1, NumChannels);
		for (int32 i = 0; i < Frames; ++i)
		{
			const float A = Data[i * NumChannels], B = NumChannels > 1 ? Data[i * NumChannels + 1] : A;
			Fifo.Add(A); Fifo.Add(B);
		}
	}
	virtual bool IsRenderingAudio() const override { return true; }  // silence must be delivered too
	virtual const FString& GetListenerName() const override { static FString N = TEXT("DinoAudioTap"); return N; }

	FCriticalSection Lock;
	TArray<float> Fifo;     // stereo
	int32 Rate = 48000;
};

// ---------------------------------------------------------------------------------------------------------------- recorder

class FDinoRecorder
{
public:
	static FDinoRecorder& Get() { static FDinoRecorder R; return R; }

	void EarlyInit();
	double NextTick();

	bool bActive = false;
	TSet<FName> Holds;
	int64 Frame = MIN_int32;
	int64 NumFrames = 0;       // clip length in ticks

private:
	enum class EState { Hold, Warm, Done };
	void PostEngineInit();
	void EndFrame();
	void RenderSound();
	void Present(SWindow&, ISlateViewportProvider& Provider);
	bool IsQuiet(FString& Why) const;
	void Complete();
	void Quit(int32 Code, const FString& Error);
	void Seed();
	static UWorld* GameWorld();
	FString FindFFmpeg() const;
	FString PickEncoder() const;

	const FDinoSceneParams& P() const { return FDinoSceneParams::Get(); }

	EState State = EState::Hold;
	TWeakObjectPtr<UWorld> World;
	int32 QuietTicks = 0, HoldTicks = 0;
	TOptional<float> SavedMinTick;
	int64 WarmFrames = 0;
	int32 SeedValue = 0;
	double T0 = 0, TWarm = 0, TRecord = 0, TLog = 0;
	TUniquePtr<FDinoFrameWriter> Writer;
	TSharedPtr<FDinoAudioTap, ESPMode::ThreadSafe> Tap;
	TUniquePtr<IFileHandle> AudioFile;
	IConsoleVariable* RenderEveryTick = nullptr;
	int64 AudioFrames = 0, AudioMissing = 0;
	int32 SoundTimeouts = 0;
	float AudioPeak = 0.f;
	FString FFmpeg, Encoder, TmpVideo, TmpAudio, TmpLog;
	int64 RenderIndex = -1;    // render thread
};

static FDelayedAutoRegisterHelper GDinoCaptureEarly(EDelayedRegisterRunPhase::IniSystemReady, [] { FDinoRecorder::Get().EarlyInit(); });

/** Engine parameters that would fight with ours: -Seconds and -FPS mean something else to the engine loop. */
static FString StripArgs(const TCHAR* Line, const TSet<FString>& Names)
{
	FString Out, Token;
	bool bQuote = false;
	auto Flush = [&]()
	{
		FString K = Token.Replace(TEXT("\""), TEXT("")).ToLower(), V;
		K.RemoveFromStart(TEXT("-"));
		K.Split(TEXT("="), &K, &V);
		if (!Token.IsEmpty() && !(Names.Contains(K) && Token.Replace(TEXT("\""), TEXT("")).StartsWith(TEXT("-")))) { Out += Out.IsEmpty() ? TEXT("") : TEXT(" "); Out += Token; }
		Token.Reset();
	};
	for (const TCHAR* C = Line; *C; ++C)
	{
		if (*C == TEXT('"')) bQuote = !bQuote;
		if (!bQuote && FChar::IsWhitespace(*C)) Flush(); else Token.AppendChar(*C);
	}
	Flush();
	return Out;
}

void FDinoRecorder::EarlyInit()
{
	const FDinoSceneParams& Q = P();
	if (Q.Given.Num() || Q.Problems.Num()) UE_LOG(LogDino, Display, TEXT("[Scene] %s"), *Q.ToString());
	for (const FString& S : Q.Problems) UE_LOG(LogDino, Error, TEXT("[Scene] %s"), *S);
	SeedValue = Q.Seed ? Q.Seed : int32(FPlatformTime::Cycles() & 0x7fffffff) | 1;
	if (!Q.IsCapturing() || IsRunningCommandlet()) return;

	bActive = true;
	T0 = FPlatformTime::Seconds();
	const FString& Out = Q.Record.IsEmpty() ? Q.Shot : Q.Record;
	const FString Base = FPaths::Combine(FPaths::GetPath(Out), FPaths::GetBaseFilename(Out));
	IFileManager::Get().Delete(*(Base + TEXT(".error.txt")), false, true, true);
	if (!IFileManager::Get().MakeDirectory(*FPaths::GetPath(Out), true)) { Quit(2, TEXT("cannot create the folder ") + FPaths::GetPath(Out)); return; }
	if (!Q.Record.IsEmpty())
	{
		FFmpeg = FindFFmpeg();
		if (FFmpeg.IsEmpty()) { Quit(3, TEXT("ffmpeg.exe not found. Put it into DinoHunter/Tools next to the game, into PATH, or give -FFmpeg=path")); return; }
		TmpVideo = Base + TEXT(".part.mp4"); TmpAudio = Base + TEXT(".part.f32"); TmpLog = Base + TEXT(".part.log");
	}

	// The clip clock and the offline sound device have to be chosen before the engine creates its window and sound.
	const int32 AudioBlock = (48000 % Q.FPS == 0 && 48000 / Q.FPS >= 240) ? 48000 / Q.FPS : 240;
	FString Line = StripArgs(FCommandLine::Get(), { TEXT("seconds"), TEXT("fps"), TEXT("resx"), TEXT("resy"), TEXT("windowed"), TEXT("fullscreen"), TEXT("benchmark"), TEXT("usefixedtimestep"), TEXT("nosound"), TEXT("audiocallbackbufferframesize") });
	Line += FString::Printf(TEXT(" -ResX=%d -ResY=%d -ForceRes -Windowed -unattended -nosplash -NoVSync"), Q.Res.X, Q.Res.Y);
	if (!FParse::Param(*Line, TEXT("ShowWindow"))) Line += TEXT(" -RenderOffscreen");
	// Offline capture uses fixed steps. Compile on first use rather than warming
	// every optional variant in the map. Any resulting wall-clock delay leaves
	// both audio and the clip clock still. Respect explicit device-profile tests.
	if (!Line.Contains(TEXT("-DPCVars="), ESearchCase::IgnoreCase))
		Line += TEXT(" -DPCVars=r.PSOPrecaching=0");
	Line += Q.Record.IsEmpty() ? FString(TEXT(" -NoSound")) : FString::Printf(TEXT(" -DeterministicAudio -AudioCallbackBufferFrameSize=%d"), AudioBlock);
	FCommandLine::Set(*Line);
	GConfig->SetBool(TEXT("Audio"), TEXT("UseAudioThread"), false, GEngineIni);
	FApp::SetDeltaTime(1.0 / Q.FPS);   // the non-realtime device renders this much sound per tick, it reads the value when it is created
	FApp::bUseFixedSeed = true;
	Seed();

	WarmFrames = FMath::RoundToInt64(double(Q.Warmup) * Q.FPS);
	if (Q.Shot.IsEmpty()) NumFrames = FMath::Max<int64>(1, FMath::RoundToInt64(double(Q.Seconds > 0 ? Q.Seconds : 10.f) * Q.FPS));
	else if (Q.ShotEvery > 0)
	{
		const double Step = FMath::Max(1., double(Q.ShotEvery) * Q.FPS);
		NumFrames = FMath::RoundToInt64(FMath::FloorToDouble(double(Q.Seconds > 0 ? Q.Seconds : 5.f) * Q.FPS / Step + 1.e-4) * Step) + 1;
	}
	else NumFrames = 1;
	Frame = -WarmFrames - 1;
	FDinoEventsStore::Get().SetFrame(Frame);
	FDinoEventsStore::Get().Start();
	FCoreDelegates::GetOnPostEngineInit().AddRaw(this, &FDinoRecorder::PostEngineInit);
	UE_LOG(LogDino, Display, TEXT("[Record] %lld frames of %d fps, warm-up %lld, seed %d -> %s"), NumFrames, Q.FPS, WarmFrames, SeedValue, *Out);
}

void FDinoRecorder::Seed()
{
	FMath::RandInit(SeedValue);
	FMath::SRandInit(SeedValue);
}

void FDinoRecorder::PostEngineInit()
{
	if (GIsEditor || !GEngine) { bActive = false; return; }
	auto Set = [](const TCHAR* Name, const TCHAR* V) { if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(Name)) C->Set(V, ECVF_SetByCommandline); };
	Set(TEXT("t.MaxFPS"), TEXT("0"));
	Set(TEXT("r.VSync"), TEXT("0"));
	Set(TEXT("r.DynamicRes.OperationMode"), TEXT("0"));
	Set(TEXT("r.PSOPrecache.ProxyCreationWhenPSOReady"), TEXT("0"));   // wait for a pipeline instead of leaving the object out of the picture
	Set(TEXT("r.SkipDrawOnPSOPrecaching"), TEXT("0"));
	// Only block on pipeline variants required by the scene. The capture clock is
	// independent of any one-off synchronous work when new draws appear.
	Set(TEXT("r.PSOPrecaching.MinPriorityForActivePrecacheRequests"), TEXT("2"));
	Set(TEXT("Slate.UseFixedDeltaTime"), TEXT("1"));
	FSlateApplication::SetFixedDeltaTime(1.0 / P().FPS);
	FApp::SetUnfocusedVolumeMultiplier(1.f);
	GAreScreenMessagesEnabled = false;

	FDinoFrameWriter::FSettings S;
	S.FPS = P().FPS;
	S.bVideo = !P().Record.IsEmpty();
	S.bSeries = P().ShotEvery > 0;
	if (S.bVideo)
	{
		Encoder = PickEncoder();
		S.FFmpeg = FFmpeg; S.Output = TmpVideo; S.LogFile = TmpLog; S.EncoderArgs = Encoder;
		AudioFile.Reset(FPlatformFileManager::Get().GetPlatformFile().OpenWrite(*TmpAudio));
		if (!AudioFile) { Quit(2, TEXT("cannot write ") + TmpAudio); return; }
	}
	else S.Output = P().Shot;
	Writer = MakeUnique<FDinoFrameWriter>(S);

	FSlateApplication::Get().GetRenderer()->OnBackBufferReadyToPresent().AddRaw(this, &FDinoRecorder::Present);
	FCoreDelegates::OnEndFrame.AddRaw(this, &FDinoRecorder::EndFrame);
	UDinoCaptureTimeStep* Step = NewObject<UDinoCaptureTimeStep>(GetTransientPackage());
	Step->AddToRoot();
	GEngine->SetCustomTimeStep(Step);
}

bool UDinoCaptureTimeStep::UpdateTimeStep(UEngine*)
{
	UpdateApplicationLastTime();
	const double Dt = FDinoRecorder::Get().NextTick();
	FApp::SetDeltaTime(Dt);
	FApp::SetCurrentTime(FApp::GetCurrentTime() + Dt);
	return false;
}

UWorld* FDinoRecorder::GameWorld()
{
	for (const FWorldContext& C : GEngine->GetWorldContexts())
		if (C.WorldType == EWorldType::Game && C.World()) return C.World();
	return nullptr;
}

bool FDinoRecorder::IsQuiet(FString& Why) const
{
	if (Holds.Num()) { Why = TEXT("held by ") + Holds.begin()->ToString(); return false; }
	if (!World.IsValid() || !World->HasBegunPlay()) { Why = TEXT("no world yet"); return false; }
	if (IsAsyncLoading()) { Why = TEXT("loading"); return false; }
#if WITH_EDITOR
	if (const int32 N = FAssetCompilingManager::Get().GetNumRemainingAssets()) { Why = FString::Printf(TEXT("%d shaders and assets compiling"), N); return false; }
#endif
	if (const uint32 N = FShaderPipelineCache::NumPrecompilesRemaining() + PipelineStateCache::NumActivePrecacheRequests()) { Why = FString::Printf(TEXT("%u pipelines compiling"), N); return false; }
	return true;
}

/** Start of a game tick: decides what this tick is for and how much game time it gets. */
double FDinoRecorder::NextTick()
{
	const double Dt = 1.0 / P().FPS, Now = FPlatformTime::Seconds();
	if (State == EState::Done) return Dt;
	if (Writer && Writer->HasFailed()) { State = EState::Done; Quit(1, Writer->GetError()); return Dt; }

	if (State == EState::Hold)
	{
		UWorld* W = GameWorld();
		if (W != World.Get()) { World = W; QuietTicks = 0; SavedMinTick.Reset(); }
		// WorldSettings used to clamp our 10 us loading tick to 0.5 ms.
		// On cold shader caches that let the herd walk for seconds before frame 0.
		if (W && W->GetWorldSettings() && !SavedMinTick.IsSet())
		{
			AWorldSettings* WS = W->GetWorldSettings();
			SavedMinTick = WS->MinUndilatedFrameTime;
			WS->MinUndilatedFrameTime = FMath::Min(WS->MinUndilatedFrameTime, 1.e-5f);
		}
		FString Why;
		const bool bQuiet = IsQuiet(Why);
		QuietTicks = bQuiet ? QuietTicks + 1 : 0;
		++HoldTicks;
		const bool bTimeout = Now - T0 > 1200.0;
		if (!bQuiet && Now - TLog > 5.0) { TLog = Now; UE_LOG(LogDino, Display, TEXT("[Record] waiting: %s"), *Why); }
		if (QuietTicks == 5) IStreamingManager::Get().StreamAllResources(10.f);
		if (QuietTicks < 10 && !bTimeout) return 1e-5;
		if (bTimeout) UE_LOG(LogDino, Error, TEXT("[Record] the scene did not become ready in 20 minutes (%s), recording anyway"), *Why);

		if (W && W->GetWorldSettings() && SavedMinTick.IsSet())
			W->GetWorldSettings()->MinUndilatedFrameTime = SavedMinTick.GetValue();
		State = EState::Warm;
		TWarm = Now;
		Seed();
		if (World.IsValid() && !P().Record.IsEmpty())
		{
			if (FAudioDevice* Device = World->GetAudioDeviceRaw())
			{
				Tap = MakeShared<FDinoAudioTap, ESPMode::ThreadSafe>();
				Device->RegisterSubmixBufferListener(Tap.ToSharedRef(), Device->GetMainSubmixObject());
				Device->SetTransientPrimaryVolume(1.f);
				RenderEveryTick = IConsoleManager::Get().FindConsoleVariable(TEXT("au.nrt.RenderEveryTick"));
				if (RenderEveryTick) RenderEveryTick->Set(0, ECVF_SetByConsole);
				else UE_LOG(LogDino, Error, TEXT("[Record] the offline sound device is not active, the clip will be silent"));
			}
			else UE_LOG(LogDino, Error, TEXT("[Record] no sound device, the clip will be silent"));
		}
		UE_LOG(LogDino, Display, TEXT("[Record] scene ready after %.1f s, warm-up"), Now - T0);
	}

	++Frame;
	if (Frame >= NumFrames) { State = EState::Done; Complete(); return Dt; }
	FDinoEventsStore::Get().SetFrame(Frame);
	if (Frame == 0)
	{
		TRecord = Now;
		if (Tap) { FScopeLock L(&Tap->Lock); Tap->Fifo.Reset(); }
	}
#if WITH_EDITOR
	// an unfinished shader would show the grey default material in the film
	if (Frame >= 0 && FAssetCompilingManager::Get().GetNumRemainingAssets() > 0) FAssetCompilingManager::Get().FinishAllCompilation();
#endif
	int64 Index = -1;
	if (Frame >= 0)
	{
		if (!P().Record.IsEmpty() || P().ShotEvery <= 0) Index = Frame;
		else
		{
			const double Step = FMath::Max(1., double(P().ShotEvery) * P().FPS);
			const int64 K = FMath::RoundToInt64(Frame / Step);
			if (FMath::RoundToInt64(K * Step) == Frame) Index = K;
		}
		if (Now - TLog > 10.0)
		{
			TLog = Now;
			UE_LOG(LogDino, Display, TEXT("[Record] frame %lld of %lld, %.1f per second"), Frame, NumFrames, Frame / FMath::Max(0.01, Now - TRecord));
		}
	}
	ENQUEUE_RENDER_COMMAND(DinoCaptureIndex)([this, Index](FRHICommandListImmediate&) { RenderIndex = Index; });
	return Dt;
}

void FDinoRecorder::Present(SWindow&, ISlateViewportProvider& Provider)
{
	if (RenderIndex < 0) return;
	Writer->Capture(FRHICommandListImmediate::Get(), Provider.GetBackBufferResource(), RenderIndex);
	RenderIndex = -1;
}

/** Renders the sound of this tick. The engine needs 2-3 updates to open a sound (parse, decode on worker threads); in a clip that would be
 *  a delay that depends on the speed of the PC. So time is stopped until every new sound is open and only then 1/60 s is rendered. */
void FDinoRecorder::RenderSound()
{
	UWorld* W = GameWorld();
	FAudioDevice* Device = W ? W->GetAudioDeviceRaw() : nullptr;
	if (!Device || !RenderEveryTick) return;
	const double Dt = FApp::GetDeltaTime(), Start = FPlatformTime::Seconds();
	const bool bTicking = !W->IsPaused();
	FApp::SetDeltaTime(0.0);
	while (true)
	{
		bool bPending = false;
		for (const TPair<FWaveInstance*, FSoundSource*>& S : Device->GetWaveInstanceSourceMap()) bPending |= S.Value && !S.Value->IsInitialized();
		if (!bPending) break;
		if (FPlatformTime::Seconds() - Start > 0.5) { ++SoundTimeouts; break; }
		Device->Update(bTicking);
		FPlatformProcess::SleepNoStats(0.0002f);
	}
	RenderEveryTick->Set(1, ECVF_SetByConsole);
	Device->Update(bTicking);
	RenderEveryTick->Set(0, ECVF_SetByConsole);
	FApp::SetDeltaTime(Dt);
}

void FDinoRecorder::EndFrame()
{
	if (State != EState::Warm || !AudioFile) return;
	RenderSound();
	if (Frame < 0) return;
	const int64 Want = (Frame + 1) * 48000 / P().FPS - AudioFrames;
	TArray<float> Block;
	Block.SetNumZeroed(int32(Want) * 2);
	if (Tap)
	{
		FScopeLock L(&Tap->Lock);
		const int32 Have = FMath::Min<int32>(Tap->Fifo.Num(), Block.Num());
		FMemory::Memcpy(Block.GetData(), Tap->Fifo.GetData(), Have * sizeof(float));
		Tap->Fifo.RemoveAt(0, Have, EAllowShrinking::No);
		AudioMissing += (Block.Num() - Have) / 2;
	}
	for (float& X : Block)
	{
		AudioPeak = FMath::Max(AudioPeak, FMath::Abs(X));
		X = FMath::Clamp(X, -1.f, 1.f);
	}
	AudioFile->Write(reinterpret_cast<const uint8*>(Block.GetData()), Block.Num() * sizeof(float));
	AudioFrames += Want;
}

/** The last tick is rendered: finish the files and leave. */
void FDinoRecorder::Complete()
{
	const double TEnd = FPlatformTime::Seconds();
	// The last (and sometimes only) present can still be queued on the render thread.
	FlushRenderingCommands();
	FSlateApplication::Get().GetRenderer()->OnBackBufferReadyToPresent().RemoveAll(this);
	ENQUEUE_RENDER_COMMAND(DinoCaptureDrain)([this](FRHICommandListImmediate& RHICmdList) { Writer->Drain(RHICmdList); });
	FlushRenderingCommands();
	const bool bOk = Writer->Close();
	if (Tap && World.IsValid())
		if (FAudioDevice* Device = World->GetAudioDeviceRaw()) Device->UnregisterSubmixBufferListener(Tap.ToSharedRef(), Device->GetMainSubmixObject());
	AudioFile.Reset();
	if (!bOk) { Quit(1, Writer->GetError()); return; }

	if (P().Record.IsEmpty())
	{
		// Showcase can end between two stills. Count the samples whose
		// rounded frame was actually reached, even at fractional intervals.
		const double Step = FMath::Max(1., double(P().ShotEvery) * P().FPS);
		int64 Expected = P().ShotEvery > 0 ? 1 + int64(double(NumFrames - 1) / Step) : 1;
		if (P().ShotEvery > 0 && FMath::RoundToInt64(Expected * Step) < NumFrames) ++Expected;
		if (Writer->NumWritten() != Expected)
		{
			Quit(1, FString::Printf(TEXT("wrote %lld pictures, expected %lld"), Writer->NumWritten(), Expected));
			return;
		}
		for (const FString& F : Writer->GetFiles()) UE_LOG(LogDino, Display, TEXT("[Record] FILE %s"), *F);
		UE_LOG(LogDino, Display, TEXT("[Record] DONE %lld pictures, %.1f s from start"), Writer->NumWritten(), FPlatformTime::Seconds() - T0);
		Quit(0, FString());
		return;
	}

	const FString Clip = P().Record, Base = FPaths::Combine(FPaths::GetPath(Clip), FPaths::GetBaseFilename(Clip));
	if (Writer->NumWritten() != NumFrames) { Quit(1, FString::Printf(TEXT("%lld frames written, %lld expected"), Writer->NumWritten(), NumFrames)); return; }
	if (AudioMissing > 0) UE_LOG(LogDino, Warning, TEXT("[Record] %lld samples of sound were missing and replaced by silence"), AudioMissing);
	if (SoundTimeouts > 0) UE_LOG(LogDino, Warning, TEXT("[Record] %d times a sound did not open in half a second and starts late"), SoundTimeouts);
	const FString Joined = Base + TEXT(".joined.part.mp4");
	const int32 Code = DinoRunHidden(FFmpeg, FString::Printf(
		TEXT("-hide_banner -loglevel warning -nostdin -y -i \"%s\" -f f32le -ar 48000 -ch_layout stereo -i \"%s\" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 320k \"%s\""), *TmpVideo, *TmpAudio, *Joined), TmpLog);
	if (Code != 0)
	{
		FString Log;
		FFileHelper::LoadFileToString(Log, *TmpLog);
		Quit(1, FString::Printf(TEXT("joining sound and picture failed (%d): %s"), Code, *Log.Right(1500)));
		return;
	}
	FString Final = Clip;
	if (!IFileManager::Get().Move(*Final, *Joined, true, true, false, true))
	{
		// the old clip is open in a player: keep it, save under another name
		Final = Base + FDateTime::Now().ToString(TEXT("_%H%M%S")) + TEXT(".mp4");
		if (!IFileManager::Get().Move(*Final, *Joined, true, true)) { Quit(1, TEXT("cannot write ") + Clip); return; }
		UE_LOG(LogDino, Warning, TEXT("[Record] %s is in use, saved as %s"), *Clip, *Final);
	}
	IFileManager::Get().Delete(*TmpVideo); IFileManager::Get().Delete(*TmpAudio); IFileManager::Get().Delete(*TmpLog);

	const double Speed = NumFrames / FMath::Max(0.01, TEnd - TRecord);
	const TSharedRef<FJsonObject> Head = MakeShared<FJsonObject>();
	Head->SetStringField(TEXT("clip"), FPaths::GetCleanFilename(Final));
	Head->SetNumberField(TEXT("fps"), P().FPS);
	Head->SetNumberField(TEXT("frames"), double(NumFrames));
	Head->SetNumberField(TEXT("seconds"), double(NumFrames) / P().FPS);
	Head->SetNumberField(TEXT("width"), Writer->GetSize().X);
	Head->SetNumberField(TEXT("height"), Writer->GetSize().Y);
	Head->SetNumberField(TEXT("seed"), SeedValue);
	Head->SetStringField(TEXT("scene"), P().ToString());
	Head->SetNumberField(TEXT("sound_peak"), FMath::RoundToDouble(AudioPeak * 1000.0) / 1000.0);
	Head->SetNumberField(TEXT("repeated_frames"), double(Writer->NumRepeated()));
	Head->SetNumberField(TEXT("recorded_frames_per_second"), FMath::RoundToDouble(Speed * 10.0) / 10.0);
	const FString Json = Base + TEXT(".events.json"), Last = FPaths::Combine(FPaths::GetPath(Clip), TEXT("events.json"));
	if (!FDinoEventsStore::Get().Write(Json, P().FPS, NumFrames, Head)) { Quit(1, TEXT("cannot write ") + Json); return; }
	IFileManager::Get().Copy(*Last, *Json, true, true);
	if (Writer->NumRepeated()) UE_LOG(LogDino, Error, TEXT("[Record] %lld frames were not presented and are doubled"), Writer->NumRepeated());
	if (Writer->GetSize() != P().Res) UE_LOG(LogDino, Error, TEXT("[Record] the picture is %dx%d, asked for %dx%d"), Writer->GetSize().X, Writer->GetSize().Y, P().Res.X, P().Res.Y);
	UE_LOG(LogDino, Display, TEXT("[Record] FILE %s"), *Final);
	UE_LOG(LogDino, Display, TEXT("[Record] FILE %s"), *Json);
	UE_LOG(LogDino, Display, TEXT("[Record] DONE %lld frames at %.1f per second; start %.1f s, warm-up %.1f s, recording %.1f s (%.1f s waiting for GPU and disk), finishing %.1f s, sound peak %.3f"),
		NumFrames, Speed, TWarm - T0, TRecord - TWarm, TEnd - TRecord, Writer->GetWaitSeconds(), FPlatformTime::Seconds() - TEnd, AudioPeak);
	Quit(0, FString());
}

void FDinoRecorder::Quit(int32 Code, const FString& Error)
{
	State = EState::Done;
	if (!Error.IsEmpty())
	{
		UE_LOG(LogDino, Error, TEXT("[Record] FAILED: %s"), *Error);
		const FString& Out = P().Record.IsEmpty() ? P().Shot : P().Record;
		FFileHelper::SaveStringToFile(Error, *(FPaths::Combine(FPaths::GetPath(Out), FPaths::GetBaseFilename(Out)) + TEXT(".error.txt")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	}
	if (GLog) GLog->Flush();
	FPlatformMisc::RequestExitWithStatus(!GEngine || !GEngine->IsInitialized(), uint8(Code), TEXT("DinoCapture"));
}

FString FDinoRecorder::FindFFmpeg() const
{
	FString Given;
	if (FParse::Value(FCommandLine::Get(), TEXT("-FFmpeg="), Given)) return FPaths::FileExists(Given) ? Given : FString();
	const FString Project = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir());
	TArray<FString> Try = { Project / TEXT("Tools/ffmpeg.exe"), Project / TEXT("../../../Tools/ffmpeg.exe") };
	TArray<FString> Dirs;
	FPlatformMisc::GetEnvironmentVariable(TEXT("PATH")).ParseIntoArray(Dirs, TEXT(";"));
	for (const FString& D : Dirs) Try.Add(D.Replace(TEXT("\""), TEXT("")) / TEXT("ffmpeg.exe"));
	Try.Add(FPlatformMisc::GetEnvironmentVariable(TEXT("LOCALAPPDATA")) / TEXT("Microsoft/WinGet/Links/ffmpeg.exe"));
	for (FString& F : Try)
	{
		if (!FPaths::FileExists(F)) continue;
		FPaths::NormalizeFilename(F);
		FPaths::CollapseRelativeDirectories(F);
		return F;
	}
	return FString();
}

FString FDinoRecorder::PickEncoder() const
{
	// 70 Mbit/s for 2560x1440 at 60, other sizes in proportion
	const double Mbit = FMath::Clamp(70.0 * P().Res.X * P().Res.Y * P().FPS / (2560.0 * 1440.0 * 60.0), 8.0, 160.0);
	const FString Rate = FString::Printf(TEXT("-b:v %.1fM -maxrate %.1fM -bufsize %.1fM -g %d"), Mbit, Mbit * 1.3, Mbit * 2, FMath::Max(1, P().FPS / 2));
	const FString Nvenc = TEXT("-c:v h264_nvenc -preset p5 -tune hq -rc vbr -profile:v high -spatial-aq 1 -temporal-aq 1 -rc-lookahead 16 -bf 2 ") + Rate;
	const int32 Code = DinoRunHidden(FFmpeg, TEXT("-hide_banner -nostdin -f lavfi -i color=c=black:s=640x360:r=60 -frames:v 4 ") + Nvenc + TEXT(" -f null -"), TmpLog);
	if (Code == 0) return Nvenc;
	UE_LOG(LogDino, Warning, TEXT("[Record] no NVENC (%d), using x264"), Code);
	return FString::Printf(TEXT("-c:v libx264 -preset faster -profile:v high -crf 14 -maxrate %.1fM -bufsize %.1fM -g %d"), Mbit * 1.3, Mbit * 2, FMath::Max(1, P().FPS / 2));
}

// ---------------------------------------------------------------------------------------------------------------- game side

bool FDinoCapture::IsCapturing() { return FDinoRecorder::Get().bActive; }
int64 FDinoCapture::Frame() { return FDinoRecorder::Get().bActive ? FDinoRecorder::Get().Frame : -1; }
void FDinoCapture::Hold(FName Reason) { FDinoRecorder::Get().Holds.Add(Reason); }
void FDinoCapture::Release(FName Reason) { FDinoRecorder::Get().Holds.Remove(Reason); }
void FDinoCapture::Finish(float AfterSeconds)
{
	FDinoRecorder& R = FDinoRecorder::Get();
	if (R.bActive && R.Frame >= 0) R.NumFrames = FMath::Min<int64>(R.NumFrames, R.Frame + 1 + FMath::RoundToInt64(double(AfterSeconds) * FDinoSceneParams::Get().FPS));
}
