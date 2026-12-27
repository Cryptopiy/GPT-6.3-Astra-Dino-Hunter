#include "DinoRecorder.h"
#include "Containers/Ticker.h"
#include "DinoEvents.h"
#include "DinoFrameConvert.h"
#include "DinoLaunchParams.h"
#include "DinoReserve.h"
#include "DinoSky.h"
#include "DinoTypes.h"
#include "AudioDevice.h"
#include "AudioMixerDevice.h"
#include "AudioMixerPlatformNonRealtime.h"
#include "AudioThread.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Containers/SpscQueue.h"
#include "ContentStreaming.h"
#include "Dom/JsonObject.h"
#include "Engine/DirectionalLight.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerState.h"
#include "GameFramework/WorldSettings.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformProcess.h"
#include "HAL/Runnable.h"
#include "HAL/RunnableThread.h"
#include "ISubmixBufferListener.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/CoreDelegates.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Misc/ScopeLock.h"
#include "PipelineStateCache.h"
#include "RHIGPUReadback.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "RenderingThread.h"
#include "Rendering/SlateRenderer.h"
#include "Scalability.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "ShaderPipelineCache.h"
#include "Slate/SlateViewportProvider.h"
#include "Sound/SoundSubmix.h"
#include "Sound/SoundWave.h"
#include "Styling/CoreStyle.h"
#include "UObject/UObjectGlobals.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SWindow.h"
#if WITH_EDITOR
#include "AssetCompilingManager.h"
#include "ShaderCompiler.h"
#endif

DEFINE_LOG_CATEGORY_STATIC(LogDinoRec, Log, All);

namespace DinoRec
{
constexpr int32 Fps = 60;
constexpr int32 SampleRate = 48000;
constexpr int32 SamplesPerFrame = SampleRate / Fps;      // 800, set as the size of the audio buffer in DinoCoreModule.cpp
constexpr int32 RingSize = 4, PoolSize = 6;
/** Sound samples to cut from the start so that a sound started in tick N is heard with video frame N. Measured with -RecordSyncTest. */
constexpr int32 DefaultAudioOffset = SamplesPerFrame; // One 800-sample mixer buffer, measured in -RecordSyncTest.

// Exit codes of a clip run.
constexpr uint8 ExitMismatch = 3, ExitNoEncoder = 4, ExitSetup = 5;

const TCHAR* Cmd() { return FCommandLine::Get(); }
double OptionD(const TCHAR* Key, double Default) { FParse::Value(Cmd(), Key, Default); return Default; }

void SetCVar(const TCHAR* Name, const FString& Value)
{
	if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(Name)) V->Set(*Value, ECVF_SetByCode);
	else UE_LOG(LogDinoRec, Warning, TEXT("console variable %s does not exist"), Name);
}

/** ADinoSky::SetQuality(EDinoQuality::Record) if this version of the sky has it. */
template <typename E> void CallRecord(void (*Set)(E)) { Set(E::Record); }
template <typename TSky> bool SkyQuality()
{
	if constexpr (requires { &TSky::SetQuality; }) { CallRecord(&TSky::SetQuality); return true; }
	else return false;
}

void ApplyQuality()
{
	// The player's own quality settings must not reach the film: Epic (3) or Cinematic (4), then the list of the sky, then ours.
	Scalability::FQualityLevels Q;
	Q.SetFromSingleQualityLevel(FMath::Clamp((int32)OptionD(TEXT("-RecordScalability="), 3), 0, 4));
	Scalability::SetQualityLevels(Q, true);
	SkyQuality<ADinoSky>();

	static const TCHAR* const List[][2] = {
		// Sound: we ask for it frame by frame.
		{ TEXT("au.nrt.RenderEveryTick"), TEXT("0") },
		{ TEXT("au.ForceSyncAudioDecodes"), TEXT("1") },
		{ TEXT("au.streamcaching.ForceBlockForLoad"), TEXT("1") },
		{ TEXT("au.MetaSound.EnableAsyncGeneratorBuilder"), TEXT("0") },
		{ TEXT("au.NeverDisableSubmixes"), TEXT("1") },
		{ TEXT("au.NeverMuteNonRealtimeAudioDevices"), TEXT("1") },
		// Picture.
		// UE 5.8 hands out shared picture memory with old contents in the first frame after a camera cut: at some sizes one purple
		// or speckled frame. Without the common pool every target has its own memory. Costs about 10 % of speed, which a film does not mind.
		{ TEXT("r.RDG.TransientAllocator"), FParse::Param(Cmd(), TEXT("KeepTransient")) ? TEXT("1") : TEXT("0") },
		{ TEXT("r.ScreenPercentage"), TEXT("100") },
		{ TEXT("r.DynamicRes.OperationMode"), TEXT("0") },
		{ TEXT("r.AntiAliasingMethod"), TEXT("4") },
		{ TEXT("r.TSR.History.ScreenPercentage"), TEXT("150") },
		{ TEXT("r.TSR.History.R11G11B10"), TEXT("1") },
		{ TEXT("r.LUT.Size"), TEXT("64") },
		{ TEXT("r.MotionBlur.TargetFPS"), TEXT("60") },
		{ TEXT("r.MotionBlur.HalfResGather"), TEXT("0") },
		{ TEXT("r.VSync"), TEXT("0") },
		// Everything loaded, nothing pops.
		{ TEXT("r.PSOPrecache.ProxyCreationStrategy"), TEXT("0") },
		{ TEXT("r.Streaming.PoolSize"), TEXT("2250") },
		{ TEXT("r.Streaming.FramesForFullUpdate"), TEXT("0") },
		{ TEXT("r.Streaming.SyncStatesWhenBlocking"), TEXT("1") },
		{ TEXT("r.Nanite.Streaming.QualityScale.MinQuality"), TEXT("1.0") },
		{ TEXT("grass.MaxCreatePerFrame"), TEXT("16") },
		{ TEXT("a.URO.Enable"), TEXT("0") },
		{ TEXT("fx.Budget.Enabled"), TEXT("0") },
		// Interface animations follow the frames, not the wall clock.
		{ TEXT("Slate.UseFixedDeltaTime"), TEXT("1") },
		{ TEXT("Slate.bAllowThrottling"), TEXT("0") },
	};
	for (const auto& L : List) SetCVar(L[0], L[1]);
	SetCVar(TEXT("r.MotionBlur.Amount"), FString::SanitizeFloat(OptionD(TEXT("-RecordBlur="), 0.4)));
	FSlateApplication::SetFixedDeltaTime(1.0 / Fps);
	GAreScreenMessagesEnabled = false;
}

/** Receives the final mix. Called on the thread that renders the sound, which our fence waits for every tick. */
class FAudioTap final : public ISubmixBufferListener
{
public:
	FCriticalSection Lock;
	TArray<float> Samples;
	std::atomic<bool> bCapture{ false };
	std::atomic<bool> bBadFormat{ false };

	virtual void OnNewSubmixBuffer(const USoundSubmix*, float* Data, int32 Num, int32 Channels, const int32 Rate, double) override
	{
		if (!bCapture) return;
		if (Channels != 2 || Rate != SampleRate) bBadFormat = true;
		FScopeLock L(&Lock);
		Samples.Append(Data, Num);
	}
	virtual bool IsRenderingAudio() const override { return true; }
	virtual const FString& GetListenerName() const override { static const FString N(TEXT("DinoRecorder")); return N; }
};

/** Owns the encoder process. Producer: render thread, consumer: this thread. A slow encoder makes the game wait, frames are never lost. */
class FVideoWriter final : public FRunnable
{
public:
	bool Open(const FString& Exe, const FString& Args, int32 InBytes)
	{
		Bytes = InBytes;
		void *InR = nullptr, *InW = nullptr, *ErrW = nullptr;
		if (!FPlatformProcess::CreatePipe(InR, InW, true) || !FPlatformProcess::CreatePipe(ErrR, ErrW, false)) return false;
		uint32 Pid = 0;
		Proc = FPlatformProcess::CreateProc(*Exe, *Args, true, true, true, &Pid, 0, nullptr, nullptr, InR, ErrW);
		FPlatformProcess::ClosePipe(InR, ErrW);          // our copies of the child's ends, or a dead encoder would hang us
		PipeW = InW;
		if (!Proc.IsValid()) return false;
		FreeEv = FPlatformProcess::GetSynchEventFromPool(false);
		FullEv = FPlatformProcess::GetSynchEventFromPool(false);
		Pool.SetNum(PoolSize);
		for (int32 i = 0; i < PoolSize; ++i) { Pool[i].SetNumUninitialized(Bytes); FreeQ.Enqueue(i); }
		Thread = FRunnableThread::Create(this, TEXT("DinoRecWriter"), 0, TPri_AboveNormal);
		return Thread != nullptr;
	}

	uint8* Acquire(int32& Index)
	{
		const double T0 = FPlatformTime::Seconds();
		while (true)
		{
			if (TOptional<int32> I = FreeQ.Dequeue())
			{
				Index = *I;
				WaitedForEncoder += FPlatformTime::Seconds() - T0;
				return Pool[Index].GetData();
			}
			FreeEv->Wait(100);
		}
	}

	void Submit(int32 Index) { FullQ.Enqueue(Index); FullEv->Trigger(); }

	virtual uint32 Run() override
	{
		while (true)
		{
			TOptional<int32> I = FullQ.Dequeue();
			if (!I)
			{
				if (bEnd && FullQ.IsEmpty()) break;
				FullEv->Wait(50);
				continue;
			}
			for (int32 Off = 0; !bFailed && Off < Bytes;)
			{
				int32 N = 0;
				if (!FPlatformProcess::WritePipe(PipeW, Pool[*I].GetData() + Off, Bytes - Off, &N) || N <= 0) bFailed = true;
				Off += N;
			}
			if (!bFailed) ++Written;
			FreeQ.Enqueue(*I);                            // also after a failure, or the render thread would hang
			FreeEv->Trigger();
			ReadErrors();
		}
		return 0;
	}

	/** Returns the exit code of the encoder, -1 when the pipe broke. */
	int32 Close()
	{
		if (!Thread) return -1;
		bEnd = true;
		FullEv->Trigger();
		Thread->WaitForCompletion();
		delete Thread;
		Thread = nullptr;
		FPlatformProcess::ClosePipe(nullptr, PipeW);      // end of file for the encoder
		FPlatformProcess::WaitForProc(Proc);
		ReadErrors();
		int32 Code = -1;
		FPlatformProcess::GetProcReturnCode(Proc, &Code);
		FPlatformProcess::CloseProc(Proc);
		FPlatformProcess::ClosePipe(ErrR, nullptr);
		FPlatformProcess::ReturnSynchEventToPool(FreeEv);
		FPlatformProcess::ReturnSynchEventToPool(FullEv);
		return bFailed ? -1 : Code;
	}

	std::atomic<bool> bFailed{ false }, bEnd{ false };
	std::atomic<int64> Written{ 0 };
	double WaitedForEncoder = 0.0;                        // render thread

private:
	void ReadErrors()
	{
		const FString Err = FPlatformProcess::ReadPipe(ErrR);
		if (!Err.IsEmpty()) UE_LOG(LogDinoRec, Warning, TEXT("ffmpeg: %s"), *Err.TrimEnd());
	}

	int32 Bytes = 0;
	FProcHandle Proc;
	void* PipeW = nullptr;
	void* ErrR = nullptr;
	FRunnableThread* Thread = nullptr;
	FEvent* FreeEv = nullptr;
	FEvent* FullEv = nullptr;
	TArray<TArray64<uint8>> Pool;
	TSpscQueue<int32> FreeQ, FullQ;
};

struct FRec
{
	EDinoRecStage Stage = EDinoRecStage::Loading;
	TWeakObjectPtr<UWorld> World;
	TWeakObjectPtr<UDinoRecorderSubsystem> Owner;
	FString Name, Final, Folder, FFmpeg, Codec;
	FIntPoint Size = FIntPoint::ZeroValue;
	bool bTenBit = false, bSync = false, bStop = false, bPlace = false, bRoll = false, bTimedOut = false;

	int64 Frame = 0, MaxFrames = 0, BadTicks = 0;
	int32 StageTicks = 0, GoodTicks = 0, PrerollTicks = 90;
	double StageT0 = 0.0, RollT0 = 0.0;
	uint64 FirstEngineFrame = 0;

	TSharedPtr<FAudioTap, ESPMode::ThreadSafe> Tap;
	Audio::FMixerPlatformNonRealtime* Nrt = nullptr;
	FAudioCommandFence Fence;
	TUniquePtr<FArchive> Pcm;
	int64 PcmSamples = 0;
	double SumSquares = 0.0;
	float Peak = 0.f;

	FVideoWriter Video;
	const SWindow* Window = nullptr;

	USoundWave* Click = nullptr;
	TWeakObjectPtr<AActor> Cube;

	// Render thread only.
	TUniquePtr<FRHIGPUBufferReadback> Ring[RingSize];
	int32 Head = 0, Count = 0;
	bool bArmed = false, bBadBuffer = false;
	int64 Captured = 0;
	double WaitedForGpu = 0.0;
};
FRec* R = nullptr;                                        // never freed: outlives every callback

// ---------------------------------------------------------------- picture

void Harvest_RT(FRHICommandListImmediate& RHICmdList)
{
	FRHIGPUBufferReadback& RB = *R->Ring[R->Head];
	if (!RB.IsReady())
	{
		const double T0 = FPlatformTime::Seconds();
		RHICmdList.ImmediateFlush(EImmediateFlushType::FlushRHIThread);
		RB.Wait(RHICmdList, FRHIGPUMask::GPU0());
		R->WaitedForGpu += FPlatformTime::Seconds() - T0;
	}
	const uint32 Bytes = FrameBytes(R->Size, R->bTenBit);
	int32 Index = 0;
	uint8* Dst = R->Video.Acquire(Index);
	if (const void* Src = RB.Lock(Bytes)) FMemory::Memcpy(Dst, Src, Bytes);
	else R->bBadBuffer = true;
	RB.Unlock();
	R->Video.Submit(Index);
	R->Head = (R->Head + 1) % RingSize;
	--R->Count;
}

void OnBackBuffer_RT(SWindow& Win, ISlateViewportProvider& Provider)
{
	if (&Win != R->Window || !R->bArmed) return;
	R->bArmed = false;
	FRHICommandListImmediate& RHICmdList = FRHICommandListImmediate::Get();
	FRHITexture* Tex = Provider.GetBackBufferResource();
	if (!Tex || Tex->GetDesc().Extent != R->Size)
	{
		if (!R->bBadBuffer) UE_LOG(LogDinoRec, Error, TEXT("The back buffer is %s, expected %s"), Tex ? *Tex->GetDesc().Extent.ToString() : TEXT("missing"), *R->Size.ToString());
		R->bBadBuffer = true;
		return;
	}
	if (R->Count == RingSize) Harvest_RT(RHICmdList);
	const int32 Slot = (R->Head + R->Count) % RingSize;
	if (!R->Ring[Slot]) R->Ring[Slot] = MakeUnique<FRHIGPUBufferReadback>(TEXT("DinoRecReadback"));
	{
		FRDGBuilder GraphBuilder(RHICmdList, RDG_EVENT_NAME("DinoRecorder"));
		FRDGTextureRef Src = RegisterExternalTexture(GraphBuilder, Tex, TEXT("DinoRecBackBuffer"));
		FRDGBufferRef Out = AddConvertPass(GraphBuilder, Src, R->Size, R->bTenBit);
		AddEnqueueCopyPass(GraphBuilder, R->Ring[Slot].Get(), Out, FrameBytes(R->Size, R->bTenBit));
		GraphBuilder.SetTextureAccessFinal(Src, ERHIAccess::Present);
		GraphBuilder.Execute();
	}
	++R->Count;
	++R->Captured;
	while (R->Count > 1 && R->Ring[R->Head]->IsReady()) Harvest_RT(RHICmdList);
}

// ---------------------------------------------------------------- encoder

int32 RunTool(const FString& Exe, const FString& Args, FString* Err = nullptr)
{
	int32 Code = -1;
	FString Out, E;
	if (!FPlatformProcess::ExecProcess(*Exe, *Args, &Code, &Out, &E)) Code = -1;
	if (Err) *Err = E;
	return Code;
}

FString EncoderArgs(const FString& Codec)
{
	const int32 Cq = (int32)OptionD(TEXT("-RecordQuality="), 0);
	if (Codec == TEXT("h264_nvenc")) return FString::Printf(TEXT("-c:v h264_nvenc -preset p5 -tune hq -rc vbr -cq %d -b:v 0 -maxrate 200M -bufsize 400M -profile:v high -spatial-aq 1 -g 30 -bf 0"), Cq ? Cq : 17);
	if (Codec == TEXT("hevc_nvenc")) return FString::Printf(TEXT("-c:v hevc_nvenc -preset p5 -tune hq -rc vbr -cq %d -b:v 0 -maxrate 200M -bufsize 400M -profile:v main10 -spatial_aq 1 -g 60 -bf 0 -tag:v hvc1"), Cq ? Cq : 17);
	if (Codec == TEXT("libx265")) return FString::Printf(TEXT("-c:v libx265 -preset fast -crf %d -pix_fmt yuv420p10le -x265-params bframes=0:keyint=60:log-level=error -tag:v hvc1"), Cq ? Cq : 16);
	return FString::Printf(TEXT("-c:v libx264 -preset fast -crf %d -profile:v high -pix_fmt yuv420p -g 30 -bf 0"), Cq ? Cq : 15);
}

/** Finds ffmpeg and an encoder that really opens on this machine. */
bool ChooseEncoder()
{
	FString Exe;
	if (!FParse::Value(Cmd(), TEXT("-FFmpeg="), Exe, false)) Exe = TEXT("ffmpeg.exe");
	else Exe = UDinoRecorderSubsystem::ResolvePath(Exe);
	if (RunTool(Exe, TEXT("-hide_banner -version")) != 0)
	{
		UE_LOG(LogDinoRec, Error, TEXT("ffmpeg was not found (%s). Install it into PATH or pass -FFmpeg=<path to ffmpeg.exe>. No clip is recorded."), *Exe);
		return false;
	}
	R->FFmpeg = Exe;
	FString Wish = TEXT("H264");
	FParse::Value(Cmd(), TEXT("-RecordCodec="), Wish);
	R->bTenBit = Wish.Equals(TEXT("HEVC"), ESearchCase::IgnoreCase) || Wish.Equals(TEXT("HEVC10"), ESearchCase::IgnoreCase);
	const TCHAR* Hardware = R->bTenBit ? TEXT("hevc_nvenc") : TEXT("h264_nvenc");
	const TCHAR* Software = R->bTenBit ? TEXT("libx265") : TEXT("libx264");
	const FString Format = R->bTenBit ? TEXT("p010le") : TEXT("nv12");
	FString Err;
	const FString Test = FString::Printf(TEXT("-hide_banner -nostdin -loglevel error -f lavfi -i color=gray:s=640x360:r=60 -frames:v 3 -pix_fmt %s "), *Format);
	const bool bSoft = FParse::Param(Cmd(), TEXT("RecordSoftware"));
	if (!bSoft && RunTool(Exe, Test + EncoderArgs(Hardware) + TEXT(" -f null -"), &Err) == 0) R->Codec = Hardware;
	else
	{
		R->Codec = Software;
		UE_LOG(LogDinoRec, Warning, TEXT("Using the processor (%s) instead of %s: %s"), Software, Hardware, bSoft ? TEXT("asked by -RecordSoftware") : *Err.TrimEnd());
		if (RunTool(Exe, Test + EncoderArgs(Software) + TEXT(" -f null -"), &Err) != 0)
		{
			UE_LOG(LogDinoRec, Error, TEXT("%s does not work either: %s"), Software, *Err.TrimEnd());
			return false;
		}
	}
	return true;
}

// ---------------------------------------------------------------- sync test

/** White flash once a second plus the frame number as a row of black and white cells, read back by Tools/check_clip.py --sync. */
class SDinoSyncOverlay final : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoSyncOverlay) {}
	SLATE_END_ARGS()
	void Construct(const FArguments&) { SetVisibility(EVisibility::HitTestInvisible); ForceVolatile(true); }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(100, 100); }
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle&, bool) const override
	{
		if (!R || R->Stage != EDinoRecStage::Rolling) return Layer;
		const FSlateBrush* White = FCoreStyle::Get().GetBrush("WhiteBrush");
		const FVector2f Full = UE::Slate::CastToVector2f(G.GetLocalSize());
		auto Box = [&](FVector2f Pos, FVector2f Size, const FLinearColor& C, int32 L)
		{
			FSlateDrawElement::MakeBox(Out, L, G.ToPaintGeometry(Size, FSlateLayoutTransform(Pos)), White, ESlateDrawEffect::None, C);
		};
		if (R->Frame % Fps == 0 && R->Frame > 0) Box(FVector2f::ZeroVector, Full, FLinearColor::White, Layer);
		// 20 cells across the lower edge: 1, 0, then 18 bits of the frame number, highest first.
		const FVector2f Cell(Full.X / 20.f, Full.Y / 12.f);
		for (int32 i = 0; i < 20; ++i)
		{
			const bool bOn = i == 0 || (i > 1 && ((R->Frame >> (19 - i)) & 1));
			Box(FVector2f(i * Cell.X, Full.Y - Cell.Y), Cell, bOn ? FLinearColor::White : FLinearColor::Black, Layer + 1);
		}
		return Layer + 1;
	}
};

void SetupSyncTest(UWorld* W)
{
	GEngine->GameViewport->AddViewportWidgetContent(SNew(SDinoSyncOverlay), 100000);
	R->Click = LoadObject<USoundWave>(nullptr, TEXT("/Game/Rec/S_RecClick.S_RecClick"));
	if (R->Click) R->Click->AddToRoot();
	else UE_LOG(LogDinoRec, Error, TEXT("Sync test: no sound /Game/Rec/S_RecClick (Assets/common/recorder/import.json)"));
	// Something that moves in the scene itself, to compare the world with the interface layer.
	if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"), nullptr, LOAD_NoWarn | LOAD_Quiet))
	{
		FVector Eye = FVector::ZeroVector;
		FRotator Rot = FRotator::ZeroRotator;
		if (APlayerController* PC = W->GetFirstPlayerController()) PC->GetPlayerViewPoint(Eye, Rot);
		AStaticMeshActor* A = W->SpawnActor<AStaticMeshActor>(Eye + Rot.Vector() * 400.f, FRotator::ZeroRotator);
		A->SetMobility(EComponentMobility::Movable);
		A->GetStaticMeshComponent()->SetStaticMesh(M);
		R->Cube = A;
		ADirectionalLight* L = W->SpawnActor<ADirectionalLight>(FVector::ZeroVector, FRotator(-40.f, 35.f, 0.f));
		L->SetMobility(EComponentMobility::Movable);
		L->GetLightComponent()->SetIntensity(3.f);
	}
}

void TickSyncTest(UWorld* W)
{
	if (AActor* A = R->Cube.Get()) A->SetActorRotation(FRotator(0.f, R->Frame * 3.f, 0.f));
	if (R->Click && R->Frame > 0 && R->Frame % Fps == 0) UGameplayStatics::PlaySound2D(W, R->Click);
}

// ---------------------------------------------------------------- stages

void Enter(EDinoRecStage S)
{
	static const TCHAR* const Names[] = { TEXT("off"), TEXT("loading"), TEXT("preroll"), TEXT("holding"), TEXT("rolling"), TEXT("done") };
	const double Now = FPlatformTime::Seconds();
	UE_LOG(LogDinoRec, Display, TEXT("%s: %d ticks, %.1f s -> %s"), Names[(int32)R->Stage], R->StageTicks, Now - R->StageT0, Names[(int32)S]);
	R->Stage = S;
	R->StageTicks = R->GoodTicks = 0;
	R->StageT0 = Now;
}

void SetPaused(UWorld* W, bool bPause)
{
	APlayerController* PC = W->GetFirstPlayerController();
	// The world stands still but the renderer goes on collecting history as if it were running.
	W->bIsCameraMoveableWhenPaused = true;
	W->GetWorldSettings()->SetPauserPlayerState(bPause && PC ? PC->PlayerState.Get() : nullptr);
}

/** Empty when everything is loaded, otherwise what is missing. */
FString Missing(UWorld* W)
{
	if (const UDinoReserveSubsystem* Res = W->GetSubsystem<UDinoReserveSubsystem>(); Res && !Res->IsReady()) return TEXT("parts of the reserve");
	if (const int32 N = GetNumAsyncPackages()) return FString::Printf(TEXT("%d packages"), N);
#if WITH_EDITOR
	if (const int32 N = FAssetCompilingManager::Get().GetNumRemainingAssets()) return FString::Printf(TEXT("%d assets being built"), N);
	if (GShaderCompilingManager && GShaderCompilingManager->GetNumRemainingJobs() > 0) return FString::Printf(TEXT("%d shader jobs"), GShaderCompilingManager->GetNumRemainingJobs());
#endif
	if (const uint32 N = FShaderPipelineCache::NumPrecompilesRemaining()) return FString::Printf(TEXT("%u pipeline states"), N);
	if (R->StageTicks % 10 == 0)
	{
		if (const int32 N = IStreamingManager::Get().StreamAllResources(0.f)) return FString::Printf(TEXT("%d textures or meshes"), N);
	}
	return FString();
}

/** Counts quiet ticks; true when Need of them came in a row or when the time limit is over. */
bool Settled(UWorld* W, int32 Need, double Limit)
{
	const FString M = Missing(W);
	R->GoodTicks = M.IsEmpty() ? R->GoodTicks + 1 : 0;
	const double T = FPlatformTime::Seconds() - R->StageT0;
	if (R->GoodTicks >= Need) return true;
	if (T > Limit)
	{
		R->bTimedOut = true;
		UE_LOG(LogDinoRec, Warning, TEXT("Not ready after %.0f s, going on. Missing: %s"), T, *M);
		return true;
	}
	if (R->StageTicks % 600 == 599) UE_LOG(LogDinoRec, Display, TEXT("waiting %.0f s: %s"), T, *M);
	return false;
}

FString EventsJson()
{
	TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
	Root->SetStringField(TEXT("clip"), R->Name);
	Root->SetStringField(TEXT("video"), FPaths::GetCleanFilename(R->Final));
	Root->SetNumberField(TEXT("fps"), Fps);
	Root->SetNumberField(TEXT("width"), R->Size.X);
	Root->SetNumberField(TEXT("height"), R->Size.Y);
	Root->SetNumberField(TEXT("frames"), (double)R->Frame);
	Root->SetNumberField(TEXT("seconds"), double(R->Frame) / Fps);
	Root->SetStringField(TEXT("command"), Cmd());
	TArray<TSharedPtr<FJsonValue>> Arr;
	const UWorld* W = R->World.Get();
	if (const UDinoEventSubsystem* Ev = W ? W->GetSubsystem<UDinoEventSubsystem>() : nullptr)
	{
		for (const FDinoLogEvent& E : Ev->Events())
		{
			const int64 F = FMath::RoundToInt64(E.TimeSec * Fps);
			if (F < 0 || F >= R->Frame) continue;
			TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
			O->SetNumberField(TEXT("time"), FMath::RoundToDouble(double(F) / Fps * 1000.0) / 1000.0);
			O->SetNumberField(TEXT("frame"), (double)F);
			O->SetStringField(TEXT("type"), E.Type);
			if (!E.Species.IsEmpty()) O->SetStringField(TEXT("species"), E.Species);
			if (!E.Text.IsEmpty()) O->SetStringField(TEXT("text"), E.Text);
			if (E.Value != 0.f) O->SetNumberField(TEXT("value"), E.Value);
			if (!E.Pos.IsZero())
			{
				TArray<TSharedPtr<FJsonValue>> Pos;
				for (int32 i = 0; i < 3; ++i) Pos.Add(MakeShared<FJsonValueNumber>(FMath::RoundToDouble(E.Pos[i] * 0.1) / 10.0));
				O->SetArrayField(TEXT("pos_m"), Pos);
			}
			Arr.Add(MakeShared<FJsonValueObject>(O));
		}
	}
	Root->SetArrayField(TEXT("events"), Arr);
	FString Out;
	FJsonSerializer::Serialize(Root, TJsonWriterFactory<>::Create(&Out));
	return Out;
}

void Quit(uint8 Code)
{
	Enter(EDinoRecStage::Done);
	FPlatformMisc::RequestExitWithStatus(false, Code);
}

void Finish()
{
	const double Render = FPlatformTime::Seconds() - R->RollT0;
	const int64 EngineFrames = int64(GFrameCounter - R->FirstEngineFrame) + 1;
	FlushRenderingCommands();
	ENQUEUE_RENDER_COMMAND(DinoRecDrain)([](FRHICommandListImmediate& RHICmdList)
	{
		while (R->Count > 0) Harvest_RT(RHICmdList);
		for (TUniquePtr<FRHIGPUBufferReadback>& Slot : R->Ring) Slot.Reset();
	});
	FlushRenderingCommands();
	R->Tap->bCapture = false;
	R->Pcm->Close();
	R->Pcm.Reset();
	const int32 VideoCode = R->Video.Close();

	const FString Json = EventsJson();
	const bool bEvents = FFileHelper::SaveStringToFile(Json, *(R->Folder / TEXT("events.json")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
		&& FFileHelper::SaveStringToFile(Json, *(FPaths::GetBaseFilename(R->Final, false) + TEXT(".events.json")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);

	const int32 Offset = (int32)OptionD(TEXT("-RecordAudioOffset="), DefaultAudioOffset);
	const FString VideoTmp = R->Folder / TEXT("video.tmp.mp4"), AudioTmp = R->Folder / TEXT("audio.tmp.f32");
	// apad: the few samples cut at the start are missing at the end; the length must stay exactly frames * 800.
	const FString Args = FString::Printf(TEXT("-hide_banner -nostdin -loglevel error -nostats -y -i \"%s\" -f f32le -ar 48000 -ac 2 -i \"%s\" -map 0:v -map 1:a ")
		TEXT("-af \"atrim=start_sample=%d,asetpts=PTS-STARTPTS,apad=whole_len=%lld,alimiter=limit=0.95:level=false:latency=true\" -c:v copy %s")
		TEXT("-c:a aac -b:a 320k -movflags +faststart -video_track_timescale 60000 \"%s\""),
		*VideoTmp, *AudioTmp, FMath::Max(0, Offset), R->Frame * SamplesPerFrame, R->bTenBit ? TEXT("-tag:v hvc1 ") : TEXT(""), *R->Final);
	FString Err;
	const int32 MuxCode = VideoCode == 0 ? RunTool(R->FFmpeg, Args, &Err) : -1;
	if (!Err.IsEmpty()) UE_LOG(LogDinoRec, Warning, TEXT("ffmpeg: %s"), *Err.TrimEnd());

	// These numbers must agree, otherwise the clip is not in sync and must not be used.
	const int64 AudioFrames = R->PcmSamples / (SamplesPerFrame * 2);
	const bool bOk = VideoCode == 0 && MuxCode == 0 && bEvents && !R->bBadBuffer && !R->Tap->bBadFormat && R->BadTicks == 0 && EngineFrames == R->Frame
		&& R->Captured == R->Frame && R->Video.Written == R->Frame && R->PcmSamples == R->Frame * SamplesPerFrame * 2;
	const double Rms = FMath::Sqrt(R->SumSquares / FMath::Max<int64>(1, R->PcmSamples));
	UE_LOG(LogDinoRec, Display, TEXT("RECORD %s %s: ticks=%lld engine=%lld captured=%lld written=%lld audio=%lld bad ticks=%lld ffmpeg=%d mux=%d"),
		bOk ? TEXT("OK") : TEXT("FAILED"), *R->Final, R->Frame, EngineFrames, R->Captured, R->Video.Written.load(), AudioFrames, R->BadTicks, VideoCode, MuxCode);
	UE_LOG(LogDinoRec, Display, TEXT("%.1f s for %lld frames = %.1f ms per frame (%.1f fps), of that waiting for the GPU %.1f s, for the encoder %.1f s. Sound: peak %.3f, rms %.4f%s"),
		Render, R->Frame, Render * 1000.0 / FMath::Max<int64>(1, R->Frame), R->Frame / FMath::Max(0.001, Render), R->WaitedForGpu, R->Video.WaitedForEncoder,
		R->Peak, Rms, R->Peak <= 0.f ? TEXT(" (SILENT)") : TEXT(""));
	if (bOk && !FParse::Param(Cmd(), TEXT("RecordKeepRaw")))
	{
		IFileManager::Get().Delete(*VideoTmp, false, true, true);
		IFileManager::Get().Delete(*AudioTmp, false, true, true);
	}
	Quit(bOk ? 0 : ExitMismatch);
}

// ---------------------------------------------------------------- engine callbacks

void OnBeginFrame()
{
	if (R->Stage != EDinoRecStage::Rolling) return;
	ENQUEUE_RENDER_COMMAND(DinoRecArm)([](FRHICommandListImmediate&) { R->bArmed = true; });
}

void OnPreActorTick(UWorld* W, ELevelTick, float)
{
	if (!R || W != R->World.Get()) return;
	UDinoRecorderSubsystem* Sub = R->Owner.Get();
	if (R->bPlace)
	{
		R->bPlace = false;
		// Loading takes a different number of ticks every time. Everything that depends on the clock starts from the same value.
		W->TimeSeconds = 600.0 * FMath::CeilToDouble((W->TimeSeconds + 1.0) / 600.0);
		if (Sub) Sub->OnPlace.Broadcast();
	}
	if (R->bRoll)
	{
		R->bRoll = false;
		R->RollT0 = FPlatformTime::Seconds();
		R->FirstEngineFrame = GFrameCounter;
		if (UDinoEventSubsystem* Ev = W->GetSubsystem<UDinoEventSubsystem>()) Ev->StartClock();
		if (Sub) Sub->OnRoll.Broadcast();
	}
	if (R->Stage == EDinoRecStage::Rolling)
	{
		if (FMath::Abs(FApp::GetDeltaTime() - 1.0 / Fps) > 1e-7) ++R->BadTicks;
		if (R->bSync) TickSyncTest(W);
	}
}

void OnEndFrame()
{
	if (!R || R->Stage == EDinoRecStage::Done) return;
	if (Audio::FMixerPlatformNonRealtime* Nrt = R->Nrt)
	{
		// After this tick's sound update, on the same thread: exactly one buffer of 800 samples.
		FAudioThread::RunCommandOnAudioThread([Nrt]() { Nrt->RenderAudio(1.0 / Fps); });
		R->Fence.BeginFence();
		R->Fence.Wait();
	}
	UWorld* W = R->World.Get();
	if (!W)
	{
		if (R->Stage == EDinoRecStage::Rolling)
		{
			UE_LOG(LogDinoRec, Error, TEXT("The map was left during the recording"));
			++R->BadTicks;
			Finish();
		}
		return;
	}
	++R->StageTicks;
	switch (R->Stage)
	{
	case EDinoRecStage::Loading:
		if (Settled(W, 30, OptionD(TEXT("-RecordWait="), 300.0)))
		{
			ApplyQuality();                              // again: parts of the world may have set their own values while they started
			Enter(EDinoRecStage::Preroll);
			R->bPlace = true;
		}
		return;
	case EDinoRecStage::Preroll:
		if (R->StageTicks >= R->PrerollTicks) { SetPaused(W, true); Enter(EDinoRecStage::Holding); }
		return;
	case EDinoRecStage::Holding:
		// Real seconds matter as well: Nanite loads its pages in real time and tells nobody when it is finished.
		if (Settled(W, 30, 90.0) && (R->bTimedOut || (R->StageTicks >= 90 && FPlatformTime::Seconds() - R->StageT0 > OptionD(TEXT("-RecordSettle="), 3.0))))
		{
			SetPaused(W, false);
			R->Tap->bCapture = true;
			Enter(EDinoRecStage::Rolling);               // the next tick is frame 0
			R->bRoll = true;
		}
		return;
	default:
		break;
	}
	{
		TArray<float> S;
		{
			FScopeLock L(&R->Tap->Lock);
			S = MoveTemp(R->Tap->Samples);
			R->Tap->Samples.Reset();
		}
		for (float V : S) { R->Peak = FMath::Max(R->Peak, FMath::Abs(V)); R->SumSquares += double(V) * V; }
		R->Pcm->Serialize(S.GetData(), S.Num() * sizeof(float));
		R->PcmSamples += S.Num();
	}
	++R->Frame;
	if (R->Frame % 300 == 0) UE_LOG(LogDinoRec, Display, TEXT("frame %lld, %.1f ms per frame"), R->Frame, (FPlatformTime::Seconds() - R->RollT0) * 1000.0 / R->Frame);
	if (R->bStop || R->Frame >= R->MaxFrames || R->Video.bFailed) { Finish(); return; }
	IStreamingManager::Get().UpdateResourceStreaming(1.f / Fps, true);
	IStreamingManager::Get().BlockTillAllRequestsFinished(2.f);
}

bool Start(UDinoRecorderSubsystem* Sub, UWorld* W)
{
	const FDinoLaunchParams& P = FDinoLaunchParams::Get();
	R = new FRec;
	R->World = W;
	R->Owner = Sub;
	R->StageT0 = FPlatformTime::Seconds();
	FString Rec = P.Record;
	FParse::Value(Cmd(), TEXT("-Record="), Rec, false);
	FString Base = UDinoRecorderSubsystem::ResolvePath(Rec);
	if (FPaths::GetExtension(Base).Equals(TEXT("mp4"), ESearchCase::IgnoreCase)) Base = FPaths::GetBaseFilename(Base, false);
	R->Folder = Base;
	R->Final = Base + TEXT(".mp4");
	R->Name = FPaths::GetCleanFilename(Base);
	IFileManager& FM = IFileManager::Get();
	FM.MakeDirectory(*R->Folder, true);
	// A clip of an earlier run must never be taken for the result of this one.
	FM.Delete(*R->Final, false, true, true);
	FM.Delete(*(Base + TEXT(".events.json")), false, true, true);
	FM.Delete(*(R->Folder / TEXT("events.json")), false, true, true);

	if (P.Seconds <= 0.f) UE_LOG(LogDinoRec, Warning, TEXT("No -Seconds: the clip ends when the scene ends, at the latest after 600 s"));
	R->MaxFrames = FMath::RoundToInt64((P.Seconds > 0.f ? P.Seconds : 600.f) * Fps);
	R->PrerollTicks = FMath::Max(2, FMath::RoundToInt32(OptionD(TEXT("-RecordPreroll="), 1.5) * Fps));
	R->bSync = FParse::Param(Cmd(), TEXT("RecordSyncTest"));
	ApplyQuality();

	uint64 Total = 0, Free = 0;
	if (FPlatformMisc::GetDiskTotalAndFreeSpace(R->Folder, Total, Free) && Free < (5ull << 30))
	{
		UE_LOG(LogDinoRec, Error, TEXT("Less than 5 GB free on the disk of %s"), *R->Folder);
		Quit(ExitSetup);
		return false;
	}

	FAudioDevice* Dev = GEngine->GetMainAudioDeviceRaw();
	Audio::IAudioMixerPlatformInterface* Plat = Dev ? static_cast<Audio::FMixerDevice*>(Dev)->GetAudioMixerPlatform() : nullptr;
	if (!Plat || !Plat->IsNonRealtime())
	{
		UE_LOG(LogDinoRec, Error, TEXT("No offline sound device. Do not combine -Record with -benchmark or -nosound."));
		Quit(ExitSetup);
		return false;
	}
	R->Nrt = static_cast<Audio::FMixerPlatformNonRealtime*>(Plat);
	R->Tap = MakeShared<FAudioTap, ESPMode::ThreadSafe>();
	Dev->RegisterSubmixBufferListener(R->Tap.ToSharedRef(), Dev->GetMainSubmixObject());

	R->Size = GEngine->GameViewport->Viewport->GetSizeXY();
	FIntPoint Asked = R->Size;
	FParse::Value(Cmd(), TEXT("-ResX="), Asked.X);
	FParse::Value(Cmd(), TEXT("-ResY="), Asked.Y);
	if (R->Size != Asked || R->Size.X % 4 || R->Size.Y % 2 || R->Size.X < 320)
	{
		UE_LOG(LogDinoRec, Error, TEXT("The picture is %s but %s was asked. The width must be a multiple of 4, the height of 2."), *R->Size.ToString(), *Asked.ToString());
		Quit(ExitSetup);
		return false;
	}

	if (!ChooseEncoder()) { Quit(ExitNoEncoder); return false; }
	const FString VideoTmp = R->Folder / TEXT("video.tmp.mp4");
	// Fragmented MP4: exact 1/60 s steps, and a crash still leaves a playable file. No B-frames: the first picture is at time 0 in every editor.
	const FString Args = FString::Printf(TEXT("-hide_banner -loglevel error -nostats -y -f rawvideo -pixel_format %s -video_size %dx%d -framerate 60 -i pipe:0 ")
		TEXT("-vf setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709 %s -movflags +frag_keyframe+empty_moov+default_base_moof -video_track_timescale 60000 \"%s\""),
		R->bTenBit ? TEXT("p010le") : TEXT("nv12"), R->Size.X, R->Size.Y, *EncoderArgs(R->Codec), *VideoTmp);
	R->Pcm.Reset(FM.CreateFileWriter(*(R->Folder / TEXT("audio.tmp.f32"))));
	if (!R->Pcm || !R->Video.Open(R->FFmpeg, Args, FrameBytes(R->Size, R->bTenBit)))
	{
		UE_LOG(LogDinoRec, Error, TEXT("Cannot write into %s or cannot start %s"), *R->Folder, *R->FFmpeg);
		Quit(ExitNoEncoder);
		return false;
	}
	if (R->bSync) SetupSyncTest(W);

	R->Window = GEngine->GameViewport->GetWindow().Get();
	FSlateApplication::Get().GetRenderer()->OnBackBufferReadyToPresent().AddStatic(&OnBackBuffer_RT);
	FCoreDelegates::OnBeginFrame.AddStatic(&OnBeginFrame);
	FCoreDelegates::OnEndFrame.AddStatic(&OnEndFrame);
	FWorldDelegates::OnWorldPreActorTick.AddStatic(&OnPreActorTick);
	UE_LOG(LogDinoRec, Display, TEXT("Recording %s, %dx%d, 60 fps, %.2f s, encoder %s"), *R->Final, R->Size.X, R->Size.Y, double(R->MaxFrames) / Fps, *R->Codec);
	return true;
}
}

// ---------------------------------------------------------------- public side

UDinoRecorderSubsystem* UDinoRecorderSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoRecorderSubsystem>() : nullptr;
}

EDinoRecStage UDinoRecorderSubsystem::Stage() const
{
	// Asked before our OnWorldBeginPlay: a clip run is loading, not off.
	if (!DinoRec::R) return FDinoLaunchParams::Get().IsRecording() ? EDinoRecStage::Loading : EDinoRecStage::Off;
	return DinoRec::R->Stage;
}

int64 UDinoRecorderSubsystem::Frame() const { return Stage() == EDinoRecStage::Rolling ? DinoRec::R->Frame : -1; }
void UDinoRecorderSubsystem::RequestStop() { if (DinoRec::R && DinoRec::R->Stage == EDinoRecStage::Rolling) DinoRec::R->bStop = true; }

FString UDinoRecorderSubsystem::GameRoot()
{
	FString Root;
	if (FParse::Value(FCommandLine::Get(), TEXT("-GameRoot="), Root, false)) return FPaths::ConvertRelativePathToFull(Root);
	// Uncooked: the folder that holds the project. Packaged: the folder of the top-level DinoHunter.exe.
	Root = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT(".."));
	FPaths::NormalizeDirectoryName(Root);
	FPaths::CollapseRelativeDirectories(Root);
	// Build/Windows/DinoHunter.exe inside the development folder: clips go next to Build, not into a folder that the next package replaces.
	const FString Parent = FPaths::GetPath(Root);
	if (FPaths::GetCleanFilename(Root) == TEXT("Windows") && FPaths::GetCleanFilename(Parent) == TEXT("Build")) Root = FPaths::GetPath(Parent);
	return Root;
}

FString UDinoRecorderSubsystem::ResolvePath(const FString& Path)
{
	FString P = Path.TrimQuotes();
	FPaths::NormalizeFilename(P);
	if (FPaths::IsRelative(P)) P = GameRoot() / P;
	FPaths::CollapseRelativeDirectories(P);
	return P;
}

void UDinoRecorderSubsystem::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	if (DinoRec::R || !FDinoLaunchParams::Get().IsRecording()) return;
	// In -game -RenderOffscreen BeginPlay can precede Slate's first back buffer.
	// Keep the public state Loading. Defer the tap, encoder and delegates together.
	FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateWeakLambda(this,
		[this, Since=FPlatformTime::Seconds()](float)
	{
		if (DinoRec::R || !GetWorld() || IsEngineExitRequested()) return false;
		UGameViewportClient* View=GEngine->GameViewport;
		if (View && View->Viewport && View->GetWindow().IsValid() && View->Viewport->GetSizeXY().GetMin()>0)
		{
			DinoRec::Start(this, GetWorld());
			return false;
		}
		if (FPlatformTime::Seconds()-Since < 120.) return true;
		UE_LOG(LogDinoRec, Error, TEXT("Recording has no game viewport after 120 seconds"));
		FPlatformMisc::RequestExitWithStatus(false, DinoRec::ExitSetup);
		return false;
	}));
}

bool UDinoRecorderBoot::ShouldCreateSubsystem(UObject*) const { return FDinoLaunchParams::Get().IsRecording() && !IsRunningCommandlet(); }

void UDinoRecorderBoot::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	DinoRec::ApplyQuality();
}
