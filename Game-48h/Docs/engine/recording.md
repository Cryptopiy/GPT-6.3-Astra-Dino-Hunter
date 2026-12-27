[Русский · машинный перевод](recording.ru.md)

<!-- archive -->

# Built-in recorder: 2560x1440, exact 60 fps, synchronous sound, `-RenderOffScreen` (UE 5.8.2)

Status: engine facts are read from the source. The C++ below was **not compiled**. The ffmpeg command lines and the numbers marked *measured* were run on this PC (RTX 5070, ffmpeg 9.0.2). `[U]` = unverified.
Paths are relative to `C:/Program Files/Epic Games/UE_5.8/Engine/Source/Runtime` unless they start with `Plugins/`. Module layout and the `-Seconds=` rename: see `packaging.md`.

## 0. Decision

| Part | Do | Fallback |
|---|---|---|
| Time | `FApp::SetUseFixedTimeStep(true)` + `FApp::SetFixedDeltaTime(1.0/60.0)` | none needed |
| Window | Append `-RenderOffScreen -ResX=2560 -ResY=1440 -ForceRes -Windowed` to the command line ourselves, in a `PostConfigInit` module | visible window (`-OnScreen`, our flag). Windows may limit a bordered 2560x1440 window on a 1440p monitor `[U]`; the size check in sec. 9 then stops the clip |
| Image | `FSlateRenderer::OnBackBufferReadyToPresent` -> ring of 4 `FRHIGPUTextureReadback` -> writer thread -> stdin pipe of ffmpeg | `FFrameGrabber` (8 bit); scene view extension if the HUD must be excluded |
| Encoder | `ffmpeg.exe`, `hevc_nvenc` main10 from the 10-bit back buffer (`x2bgr10le`), or `h264_nvenc` 8 bit | Media Foundation sink writer (sec. 6) |
| Sound | engine non-realtime device: `-DeterministicAudio`, 800-sample buffers, `RenderAudio(1/60)` once per tick, tap with `ISubmixBufferListener` | offline mix from `events.json` (sec. 5.6) |
| Join | video to fragmented MP4, audio to raw f32, then a quick `-c:v copy` mux | - |

Result: video frame F and audio samples [F*800, (F+1)*800) come from the same engine tick. Render speed does not matter.

**Seven traps that silently ruin a clip**
1. `-benchmark` **turns sound off**: `CanEverRenderAudio()` is false when benchmarking (Core/Public/Misc/App.h:437). Never use it for recording. (`packaging.md` sec. 12 suggests it for fast tests; fine there, without sound.)
2. With `-DeterministicAudio` alone the sound runs at **double speed**: the device stores `TickDelta = FApp::GetDeltaTime()` at init (AudioMixerPlatformNonRealtime.cpp:119), which is still the default 1/30 (Core/Public/Misc/AppTime.h:83), and renders that much every tick (:297-303).
3. `UnfocusedVolumeMultiplier=0.0`: an offscreen game has no focus, so the clip is silent.
4. `-RenderOffScreen` without `-ForceRes` shrinks the picture. The null "display" takes its size from `r.SetRes` (Null/NullApplication.cpp:97-112), and a request above the display is reduced (GameEngine.cpp:413-417).
5. `r.PSOPrecache.ProxyCreationStrategy=1` (default): an object is **not drawn** until its PSO is compiled (Engine/Private/PSOPrecache.cpp:34). Animals pop in. Use 0 for recording.
6. `-Seconds=30` is an engine switch: it exits after 30 s of ticked time, loading included (LaunchEngineLoop.cpp:4709, 5692; not in Shipping). Rename it before `FEngineLoop::Init`.
7. NVENC converts RGB input with the **BT.601** matrix (*measured*: the stream is tagged `bt470bg`). Colours shift in players that assume BT.709. Convert with `scale=...:out_color_matrix=bt709` first.

## 1. Time

- `UEngine::UpdateTimeAndHandleMaxTickRate` (UnrealEngine.cpp:2980). In the fixed branch (:3015-3022) it sets delta to `GetFixedDeltaTime()` and advances the clock by it. No sleep, no `t.MaxFPS`, no smoothing, no `MaxDeltaTime` clamp.
- Setters: `static void FApp::SetUseFixedTimeStep(bool)` (App.h:673), `SetFixedDeltaTime(double)` (:662), `SetDeltaTime(double)` (:702). Can be called at any time.
- Works in Shipping: `bWithFixedTimeStepSupport = true` (UnrealBuildTool/Configuration/Rules/TargetRules.cs:1605). `-FPS=` and `-benchmark` do not (LaunchEngineLoop.cpp:2449, 4708).
- Do not use `bUseFixedFrameRate`/`FixedFrameRate`: it **waits for real time** when rendering is faster (UnrealEngine.cpp:3059-3105).
- Take time codes from an integer frame counter (`t = F/60.0`), not from accumulated floats.

### What follows the fixed step and what does not

| System | Time source | Action |
|---|---|---|
| World, physics, animation, timers | tick delta | none. `MaxPhysicsDeltaTime` 1/30 is above 1/60 (PhysicsSettings.cpp:22) |
| View time, auto exposure, TSR, motion blur | `World->GetTime()` (SceneView.cpp:3047), which sums the tick delta (LevelTick.cpp:1584). Used in PostProcessEyeAdaptation.cpp:750, TemporalSuperResolution.cpp:1929, SceneVisibility.cpp:5629 | none |
| Slate / UMG | **wall clock**, `FPlatformTime::Seconds()` (SlateApplication.cpp:1679) | `Slate.UseFixedDeltaTime 1` (default 0) + `FSlateApplication::SetFixedDeltaTime(1.0/60.0)`. Covers widget Tick and UMG animations. `FCurveSequence` stays on wall clock: do not use it in the HUD |
| Sound on a normal device | **wall clock** | sec. 5 |
| Texture, Nanite, VT, async package IO | **wall clock** (worker threads) | sec. 7 |
| Async load / level add budgets (`s.AsyncLoadingTimeLimit`, `s.LevelStreamingActorsUpdateTimeLimit`) | ms per frame, **wall clock** | load everything before the first frame |
| Landscape grass | `grass.MaxCreatePerFrame` 1 (LandscapeGrass.cpp:181), async tasks | settle phase; raise to 16 |
| FX budgets (`fx.Budget.*`), dynamic resolution | measured CPU/GPU time | keep `fx.Budget.Enabled` 0 and `r.DynamicRes.OperationMode` 0 |
| Animation update-rate optimisation | frame count and screen size | `a.URO.Enable 0` |
| Video files played in game | media clock | avoid during recording `[U]` |

## 2. Where the final picture is

- `DECLARE_TS_MULTICAST_DELEGATE_TwoParams(FOnBackBufferReadyToPresent, SWindow&, ISlateViewportProvider&)`, getter `FSlateRenderer::OnBackBufferReadyToPresent()` (SlateCore/Public/Rendering/SlateRenderer.h:329). **In 5.8 the second parameter is a provider, not a texture**: call `ViewportProvider.GetBackBufferResource()` (`#include "Slate/SlateViewportProvider.h"`, module Engine).
- Broadcast on the render thread after Slate drew the window and before present (SlateRHIRenderer.cpp:1288). The picture includes the HUD. It fires for every Slate window: compare the `SWindow*`.
- **`-RenderOffScreen` has a back buffer.** The null window reports `IsRenderingOffScreen()` (Null/NullWindow.cpp:251), and Slate creates a plain texture `SlateOffScreenViewportTexture` instead of a swap chain (SlateRHIRenderer.cpp:321-324, 340-356). The delegate fires in the same way. PixelStreaming2 uses this path (Plugins/Media/PixelStreaming2/.../VideoProducerBackBuffer.cpp:29-47).
- Format: `r.DefaultBackBufferPixelFormat`, default **4 = `PF_A2B10G10R10`**, 10 bit, read-only (SceneTextures.cpp:71). 0 = `PF_B8G8R8A8`. The same for swap chain and offscreen texture (SlateRHIRenderer.cpp:758-781). HDR output gives another format: keep it off.
- ffmpeg name for `PF_A2B10G10R10` (red in the low bits): **`x2bgr10le`** (*measured*: colours come back right). For `PF_B8G8R8A8`: `bgr0`.
- State after Slate is `ERHIAccess::Present`. Return the texture to it.
- One present per engine tick: Slate ticks once at LaunchEngineLoop.cpp:5991. Extra `FSlateApplication::Tick` calls exist during loading, so "arm" each frame from the game thread (sec. 4).

### Alternatives

| Way | Verdict |
|---|---|
| `FFrameGrabber` (module **MovieSceneCapture**, `FrameGrabber.h`) | Same delegate, ready-made ring. Works, but output is `FColor`, 8 bit; it adds a full-screen draw and a `TArray` copy per frame. Fallback |
| Scene view extension, `SubscribeToPostProcessingPass(EPostProcessingPass::Tonemap, const FSceneView&, FPostProcessingPassDelegateArray&, bool)` (SceneViewExtension.h:222) | Only to exclude the HUD. For `-HUD=0` it is simpler to hide the widget |
| `-dumpmovie` | Slow: `ReadSurfaceData` + `FlushRenderingCommands()` every frame (UnrealClient.cpp:71-76), then per-pixel alpha loop and PNG compression on the game thread (GameViewportClient.cpp:2302, 2362). It also forces a separate render target (GameEngine.cpp:215). No sound |
| Movie Render Queue in the game | Needs a level sequence and its plugin; does not fit live AI scenes |

## 3. GPU readback

- `FRHIGPUTextureReadback` (RHI/Public/RHIGPUReadback.h): `EnqueueCopy`, `bool IsReady()`, `void* Lock(int32& OutRowPitchInPixels, int32* OutBufferHeight = nullptr)`, `Unlock()`. Lock/Unlock on the render thread only. `Lock` on the `FRHIGPUMemoryReadback` base class is deprecated in 5.8.
- **`EnqueueCopy` does not transition the source.** Use the graph helper `AddEnqueueCopyPass(FRDGBuilder&, FRHIGPUTextureReadback*, FRDGTextureRef, FResolveRect = {}, uint32 = 0)` (RenderGraphUtils.h:844).
- `Lock` on a frame that is not ready is safe: it flushes the RHI thread and waits for the fence (RHICommandList.cpp:2432, D3D12RenderTarget.cpp:850). So a full ring only blocks, it never loses a frame.
- The staging texture is created once, for the first size (RHIGPUReadback.cpp). A resolution change during recording breaks the ring: stop with an error.
- 2560x1440x4 = 14.7 MB per frame. Row pitch 10240 bytes is a multiple of 256, so usually there is no padding. Still handle `Pitch != Width`.

## 4. Pipe to ffmpeg

- `FPlatformProcess::CreatePipe(void*& Read, void*& Write, bool bWritePipeLocal)` (WindowsPlatformProcess.cpp:1979). **Pass `true`** for a pipe to the child's stdin; otherwise the wrong end is inheritable.
- The pipe has the system default size (:1983). That is enough. *Measured*, raw 1440p frames into `ffmpeg -f null`: 110-190 fps with the default pipe, 70-130 fps with a 64 MB pipe. Raw Win32 or a named pipe gives nothing.
- `FPlatformProcess::WritePipe(void*, const uint8*, int32, int32* OutWritten)` (:2068) is a blocking `WriteFile`. Loop until all is written. Do not use the `FString` overload: it appends a newline.
- `CreateProc(URL, Parms, bLaunchDetached, bLaunchHidden, bLaunchReallyHidden, uint32* Pid, int32 Prio, WorkDir, PipeWriteChild, PipeReadChild, PipeStdErrChild)` (:521). `true, true, true` gives `CREATE_NO_WINDOW`. Only the given handles are inherited (:624-664). URL without quotes. A bare `ffmpeg.exe` is found through PATH.
- **Close our copy of the child's read end after `CreateProc`.** Otherwise `WriteFile` hangs forever if ffmpeg dies.
- Send ffmpeg messages to stderr with `-loglevel error -nostats` and read them with `FPlatformProcess::ReadPipe`. An unread, full stderr pipe blocks ffmpeg.

*Measured* encode speed including process start, 240 smooth frames: HEVC main10 p5 with BT.709 conversion 56-58 fps; HEVC with NVENC's own (BT.601) conversion 68 fps; H.264 nv12 69 fps. Conversion alone about 90 fps. The pipe is not the bottleneck when a frame costs more than 18 ms; when the game is faster, the ring blocks and nothing is lost.

Video command (the installed ffmpeg is found by name):
```
ffmpeg -hide_banner -loglevel error -nostats -y -f rawvideo -pixel_format x2bgr10le -video_size 2560x1440 -framerate 60 -i pipe:0
 -vf "scale=in_range=pc:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=p010le,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
 -c:v hevc_nvenc -preset p5 -tune hq -rc vbr -cq 17 -b:v 0 -profile:v main10 -g 120 -bf 2
 -movflags +frag_keyframe+empty_moov+default_base_moof -video_track_timescale 60000 NAME.video.mp4
```
- 8-bit H.264 for old editors: `format=nv12`, `-c:v h264_nvenc -profile:v high`, no `main10`.
- `setparams` is needed: with output options `-color_primaries/-color_trc` alone the tags stayed `unknown` (*measured*).
- **Do not use MKV as the intermediate file.** Its timestamps are milliseconds; after the mux `avg_frame_rate` was 120000/1999 (*measured*). With the fragmented MP4 above every step is exactly 1/60 s (*measured*), and a crash still leaves a playable file.

Mux command:
```
ffmpeg -hide_banner -loglevel error -nostats -y -i NAME.video.mp4 -f f32le -ar 48000 -ac 2 -i NAME.f32 -map 0:v -map 1:a
 -af "atrim=start_sample=LAT,asetpts=PTS-STARTPTS,alimiter=limit=0.95:level=false:latency=true"
 -c:v copy -tag:v hvc1 -c:a aac -b:a 320k -movflags +faststart -video_track_timescale 60000 NAME.mp4
```
*Measured* with a synthetic click: position after the mux exact to 1 sample, video 120 frames = 2.000 s, audio 2.000 s. `latency=true` is required, or the limiter shifts the sound. The limiter is needed because the tap sees the mix before the engine clips it to +-1 (AudioMixerCore/Private/AudioMixer.cpp:291).

Licence: the ffmpeg on this PC is a GPL build. Do not put it into the game package; find it at run time (`-FFmpeg=` path, then PATH).

## 5. Sound

### 5.1 How the engine does it
- `-DeterministicAudio` makes `FAudioDeviceManager::LoadDefaultAudioDeviceModule` load `NonRealtimeAudioRenderer` instead of WASAPI (AudioDeviceManager.cpp:509, 528-532). Not limited to the editor or to non-Shipping. Needs no sound card.
- The module is in every packaged game: `AudioMixer` depends on it (AudioMixer.Build.cs:27), and the installed engine has it precompiled for UnrealGame Development and Shipping.
- `Audio::FMixerPlatformNonRealtime` has no render thread (`RunInternal` returns 0, .cpp:316). Sound is computed only in `NONREALTIMEAUDIORENDERER_API void RenderAudio(double NumSecondsToRender)` (header :19, .cpp:55): whole buffers until the requested total is reached.
- `OpenFileToWriteAudioTo` is not exported (header :20): do not use it. `au.nrt.RenderFrameSize` has **no effect** (its use is commented out, .cpp:198).
- Movie Render Graph does what we need: `au.nrt.RenderEveryTick 0`, `Update(true)`, `RenderAudio(1/fps)` (Plugins/MovieScene/MovieRenderPipeline/.../Graph/MovieGraphDefaultAudioRenderer.cpp:226-259).

### 5.2 Buffer = one video frame
`-AudioCallbackBufferFrameSize=800 -AudioNumBuffersToEnqueue=2` (Engine/Private/AudioDevice.cpp:449-455; must be a multiple of 4). 800/48000 = 1/60 exactly, so one call gives one buffer. Volume and distance ramps run over one buffer (AudioMixerSourceManager.cpp:3157, 3469), so 800 gives a smooth ramp from tick to tick. MRQ's 32 samples would give steps at 60 Hz.

### 5.3 Threads and order
- In a packaged game the audio thread is on (`[Audio] UseAudioThread=true`, BaseEngine.ini:1772). `FAudioDevice::Update` is queued at the end of `UGameEngine::Tick` (GameEngine.cpp:2096).
- Queue `RenderAudio` through `FAudioThread::RunCommandOnAudioThread` from `FCoreDelegates::OnEndFrame` (LaunchEngineLoop.cpp:6127), then `FAudioCommandFence::BeginFence()` + `Wait()`. It runs after this tick's `Update` and cannot race with it. Calling `RenderAudio` on the game thread, as MRQ does, is a race here.
- **Call `RenderAudio` on every tick from start-up**, also while loading, and throw the samples away. Otherwise the source command queue grows without limit (AudioMixerSourceManager.cpp:4240).

### 5.4 Tap
`ISubmixBufferListener` (Engine/Public/ISubmixBufferListener.h) on the main submix: `FAudioDevice::RegisterSubmixBufferListener(TSharedRef<ISubmixBufferListener, ESPMode::ThreadSafe>, USoundSubmix&)` (AudioDevice.h:988) with `GetMainSubmixObject()` (:977). It also gets silent buffers (AudioMixerSubmix.cpp:1447), so the stream has no gaps. Submixes with their own endpoint are not included.

### 5.5 Settings and offset
| cvar | Default | Recording | Why |
|---|---|---|---|
| `au.nrt.RenderEveryTick` | 1 | **0** | we drive it |
| `au.ForceSyncAudioDecodes` | 0 | **1** | sound start does not depend on worker speed (AudioMixerSourceDecode.cpp:13) |
| `au.streamcaching.ForceBlockForLoad` | 0 | **1** | no holes while a chunk loads |
| `au.MetaSound.EnableAsyncGeneratorBuilder` | 1 | **0** | if MetaSounds are used |
| `au.NeverDisableSubmixes` | 0 | 1 | constant timing of effects |
| `au.NeverMuteNonRealtimeAudioDevices` | 0 | 1 | as in MRQ |

Expected offset: a sound whose first block is not cached needs one more tick, because the first decode always answers "not ready" (AudioMixerSource.cpp:1026-1062). So 0-1 frame, plus look-ahead of master effects. MRQ removes 7 frames by default in its separate-process mode, "empirically measured" (MovieGraphDefaultAudioRenderer.cpp:29).
**Calibrate once:** `-RecordSyncTest`: at frames 60, 120, 180 draw a white full-screen box and call `PlaySound2D` with a click. Compare the first white frame with the first loud sample, put the difference into `LAT`. Repeat after changes to master effects.

### 5.6 Alternative: own offline mixer
Write per frame the listener transform and per sound: id, start frame, position, gain, pitch. Mix in Python (delay = distance/343, distance filter, pan). Independent of the engine mixer, but everything must be written twice. Only if 5.1-5.5 fail.

## 6. Encoder without ffmpeg

- **Media Foundation sink writer (recommended fallback).** Port `Plugins/MovieScene/MovieRenderPipeline/Source/MovieRenderPipelineMP4Encoder/Private/Windows/MoviePipelineMP4Encoder.cpp`. The class is private and not exported, so take the pattern: `MFCreateSinkWriterFromURL` with `MF_READWRITE_ENABLE_HARDWARE_TRANSFORMS` (:806-815), ARGB32 in, H.264 + AAC out, MP4 written by Windows. Link `mfplat.lib mfreadwrite.lib mfuuid.lib`. 8 bit only: convert 10->8 on the writer thread. Set positive `MF_MT_DEFAULT_STRIDE`, or the picture may be upside down.
- `Plugins/Experimental/AVCodecs/NVCodecs` (NVENC from an RHI texture): experimental, presets made for streaming, returns packets without a container; needs `MP4Utilities/MP4Muxer` too. More work, not recommended.
- `GameplayMediaEncoder`: deprecated since 5.4.
- Last resort: write the raw stream to disk (0.9 GB per second of video) and encode later. Only for a few seconds.

## 7. Settle before frame 0, then stay blocking

Settled = all true for 30 ticks in a row, then 120 more ticks and at least 3 s of real time with the camera at its start pose (TSR history, exposure, Lumen, Nanite, clouds). Limit 90 s, then log what is missing and record anyway.
- `GetNumAsyncPackages() == 0` (UObjectGlobals.h:1141).
- `FShaderPipelineCache::NumPrecompilesRemaining() == 0` (already includes active precache requests, ShaderPipelineCache.cpp:884).
- `IStreamingManager::Get().StreamAllResources(0.f) == 0` every 10th tick. It flushes rendering and waits up to `LoadMapTimeLimit`, 5 s (ContentStreaming.cpp:872).
- World Partition, if used: `UWorldPartitionSubsystem::IsAllStreamingCompleted()`.
- Grass: `ALandscapeProxy::UpdateGrass(const TArray<FVector>& Cameras, bool bForceSync = false)` with `true` once (LandscapeProxy.h:1174).
- Nanite has **no public "all pages loaded" call** (NaniteStreamingManager.h). Hence the fixed frames plus real seconds. Its IO runs in real time, so a slow game gives it more time per frame, not less.

During recording, once per tick as MRQ does (MoviePipelineRendering.cpp:659-663): `UpdateResourceStreaming(1/60, true)`, then `BlockTillAllRequestsFinished(2.f)`, with `r.Streaming.SyncStatesWhenBlocking 1`.

The AI must not start before the first recorded frame: hold the scenario until `OnRoll`.
For repeatable clips also seed our own random streams from `-Seed=`; `-FixedSeed` only covers `FMath::Rand`. Bit-identical video is not possible (GPU, async IO).

## 8. Quality cvars for recording

Set with `ECVF_SetByCode` (above scalability, device profile and command line; IConsoleManager.h:150-187). `Set` from code also works on read-only cvars.

| cvar | Default | Recording | Note |
|---|---|---|---|
| `r.ScreenPercentage` | 0 = automatic by display size | **100** | without it 1440p renders below native (LegacyScreenPercentageDriver.cpp:18, 38) |
| `r.DynamicRes.OperationMode` | 0 | 0 | |
| `r.AntiAliasingMethod` | 4 (TSR) | 4 | keep TSR at 100 % |
| `r.TSR.History.ScreenPercentage` | 100; Epic and Cinematic 200 | **200** | the main sharpness setting (BaseScalability.ini:85-105); costs VRAM |
| `r.TSR.History.R11G11B10` | 1 | 0 | as Cinematic |
| `r.Tonemapper.Sharpen` | -1 (post process) | 0.3-0.5 | taste; more gives halos on needles |
| `r.MotionBlur.TargetFPS` | -1, post process value is **30** (Scene.cpp:648) | **60** | with 30 the blur is twice as long at 60 fps (SceneVisibility.cpp:5659) |
| `r.MotionBlur.Amount` | -1 (post process, 0.5) | 0.35-0.5 | 0.5 = half-frame shutter; less for fast camera turns |
| `r.MotionBlur.HalfResGather` | 1 | 0 | |
| `r.LUT.Size` | 32 | 64 | less banding, as MRQ |
| `r.SkyLight.RealTimeReflectionCapture.TimeSlice` | 1 | 0 | as MRQ |
| `r.VolumetricRenderTarget.Mode` | 0 | 3 | per-pixel clouds as MRQ, expensive: test first |
| `r.PSOPrecache.ProxyCreationStrategy` | 1 | **0** | wait instead of hiding; set before the map loads |
| `r.Streaming.PoolSize` | 1000 (Epic), 3000 (Cinematic) | 3000 | watch the 12 GB |
| `r.Streaming.FramesForFullUpdate` | 5 | 0 | |
| `r.Nanite.Streaming.StreamingPoolSize` | 512 | 1024 | |
| `r.Nanite.Streaming.QualityScale.MinQuality` | 0.3 | 1.0 | no hidden detail loss when the pool is full |
| `r.VSync` | 0 | 0 | matters only with a window |
| `a.URO.Enable` | 1 | 0 | distant animals animate every frame |
| `grass.MaxCreatePerFrame` | 1 | 16 | |
| `Slate.UseFixedDeltaTime`, `Slate.bAllowThrottling` | 0, 1 | 1, 0 | |

Also `GAreScreenMessagesEnabled = false`. Do not call `UGameUserSettings::SaveSettings()` in this mode.

## 9. Code recipe

Game module Build.cs, private: `"Slate","SlateCore","RHI","RenderCore","ApplicationCore","AudioMixer","AudioMixerCore","SignalProcessing","NonRealtimeAudioRenderer"` next to `Core, CoreUObject, Engine`. No plugins.

**A. `DinoHunterCore`, `LoadingPhase: PostConfigInit`.** This phase runs inside `AppInit` (LaunchEngineLoop.cpp:2779 -> 6809), before `FSlateApplication::Create` (:3119) and before audio init, so switches added here work as if typed. In a `Default` phase module `-RenderOffScreen` would come too late.
```cpp
void DinoRecEarlyInit()   // call from FDinoHunterCoreModule::StartupModule()
{
	const TCHAR* Cmd = FCommandLine::Get();
	FString Rec;
	if (!FParse::Value(Cmd, TEXT("Record="), Rec, false)) { return; }
	// -Seconds= is renamed to -ClipSeconds= in this module as well, see packaging.md
	FString Extra = TEXT(" -DeterministicAudio -AudioCallbackBufferFrameSize=800 -AudioNumBuffersToEnqueue=2")
	                TEXT(" -ResX=2560 -ResY=1440 -ForceRes -Windowed -Unattended");
	if (!FParse::Param(Cmd, TEXT("OnScreen"))) { Extra += TEXT(" -RenderOffScreen"); }
	FCommandLine::Append(*Extra);
	FApp::SetUseFixedTimeStep(true);
	FApp::SetFixedDeltaTime(1.0 / 60.0);
	FApp::SetDeltaTime(1.0 / 60.0);            // read by the audio device at init (trap 2)
	FApp::SetUnfocusedVolumeMultiplier(1.f);
}
```

**B. Recorder, game module.**
```cpp
// DinoRecorder.h
#pragma once
#include "CoreMinimal.h"
class UWorld;
namespace DinoRec
{
	void Start(UWorld* World);     // from GameMode::BeginPlay, does nothing without -Record=
	bool IsActive();               // hold the scenario while IsActive() && !IsRolling()
	bool IsRolling();
	void Event(const TCHAR* Type, const FString& ExtraJson = FString()); // ExtraJson: "\"species\":\"TRex\",\"dist\":61.5"
	void RequestStop();            // also stops by itself after -ClipSeconds=
	extern FSimpleMulticastDelegate OnRoll;
}
```
```cpp
// DinoRecorder.cpp
#include "DinoRecorder.h"
#include "AudioDevice.h"
#include "AudioDeviceManager.h"
#include "AudioMixerDevice.h"
#include "AudioMixerPlatformNonRealtime.h"
#include "AudioThread.h"
#include "Containers/SpscQueue.h"
#include "ContentStreaming.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "HAL/Runnable.h"
#include "HAL/RunnableThread.h"
#include "ISubmixBufferListener.h"
#include "Misc/CommandLine.h"
#include "Misc/CoreDelegates.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RenderGraphUtils.h"
#include "RenderingThread.h"
#include "RHIGPUReadback.h"
#include "ShaderPipelineCache.h"
#include "Slate/SlateViewportProvider.h"
#include "Sound/SoundSubmix.h"
#include "Widgets/SWindow.h"

DEFINE_LOG_CATEGORY_STATIC(LogDinoRec, Log, All);

namespace DinoRec
{
FSimpleMulticastDelegate OnRoll;
static constexpr int32 Fps = 60, Width = 2560, Height = 1440, FrameBytes = Width * Height * 4;
static constexpr int32 RingSize = 4, PoolSize = 6;

class FAudioTap final : public ISubmixBufferListener
{
public:
	FCriticalSection CS; TArray<float> Samples; std::atomic<bool> bCapture{ false };
	virtual void OnNewSubmixBuffer(const USoundSubmix*, float* Data, int32 Num, int32, const int32, double) override
	{
		if (bCapture) { FScopeLock L(&CS); Samples.Append(Data, Num); }
	}
	virtual const FString& GetListenerName() const override { static const FString N(TEXT("DinoRecorder")); return N; }
};

// Owns the ffmpeg process. Producer = render thread, consumer = this thread.
class FVideoWriter final : public FRunnable
{
public:
	bool Open(const FString& Exe, const FString& Args)
	{
		void *InR = nullptr, *InW = nullptr, *ErrW = nullptr;
		if (!FPlatformProcess::CreatePipe(InR, InW, true) || !FPlatformProcess::CreatePipe(ErrR, ErrW, false)) { return false; }
		uint32 Pid = 0;
		Proc = FPlatformProcess::CreateProc(*Exe, *Args, true, true, true, &Pid, 0, nullptr, nullptr, InR, ErrW);
		FPlatformProcess::ClosePipe(InR, ErrW);          // our copies of the child's ends
		PipeW = InW;
		if (!Proc.IsValid()) { return false; }
		FreeEv = FPlatformProcess::GetSynchEventFromPool(false);
		FullEv = FPlatformProcess::GetSynchEventFromPool(false);
		Pool.SetNum(PoolSize);
		for (int32 i = 0; i < PoolSize; ++i) { Pool[i].SetNumUninitialized(FrameBytes); FreeQ.Enqueue(i); }
		Thread = FRunnableThread::Create(this, TEXT("DinoRecWriter"), 0, TPri_AboveNormal);
		return Thread != nullptr;
	}
	uint8* Acquire(int32& Index)                          // render thread; blocks = back pressure
	{
		while (true)
		{
			if (TOptional<int32> I = FreeQ.Dequeue()) { Index = *I; return Pool[Index].GetData(); }
			FreeEv->Wait(100);
		}
	}
	void Submit(int32 Index) { FullQ.Enqueue(Index); FullEv->Trigger(); }
	virtual uint32 Run() override
	{
		while (true)
		{
			TOptional<int32> I = FullQ.Dequeue();
			if (!I) { if (bEnd && FullQ.IsEmpty()) { break; } FullEv->Wait(50); continue; }
			for (int32 Off = 0; !bFailed && Off < FrameBytes;)
			{
				int32 N = 0;
				if (!FPlatformProcess::WritePipe(PipeW, Pool[*I].GetData() + Off, FrameBytes - Off, &N) || N <= 0) { bFailed = true; }
				Off += N;
			}
			FreeQ.Enqueue(*I); FreeEv->Trigger();         // recycle also after a failure, or the render thread hangs
			const FString Err = FPlatformProcess::ReadPipe(ErrR);
			if (!Err.IsEmpty()) { UE_LOG(LogDinoRec, Warning, TEXT("ffmpeg: %s"), *Err); }
		}
		return 0;
	}
	int32 Close()
	{
		bEnd = true; FullEv->Trigger();
		Thread->WaitForCompletion(); delete Thread; Thread = nullptr;
		FPlatformProcess::ClosePipe(nullptr, PipeW);      // EOF for ffmpeg
		FPlatformProcess::WaitForProc(Proc);
		const FString Err = FPlatformProcess::ReadPipe(ErrR);
		if (!Err.IsEmpty()) { UE_LOG(LogDinoRec, Warning, TEXT("ffmpeg: %s"), *Err); }
		int32 Code = -1; FPlatformProcess::GetProcReturnCode(Proc, &Code); FPlatformProcess::CloseProc(Proc);
		FPlatformProcess::ClosePipe(ErrR, nullptr);
		FPlatformProcess::ReturnSynchEventToPool(FreeEv); FPlatformProcess::ReturnSynchEventToPool(FullEv);
		return bFailed ? -1 : Code;
	}
	std::atomic<bool> bFailed{ false }, bEnd{ false };
private:
	FProcHandle Proc; void* PipeW = nullptr; void* ErrR = nullptr;
	FRunnableThread* Thread = nullptr; FEvent* FreeEv = nullptr; FEvent* FullEv = nullptr;
	TArray<TArray64<uint8>> Pool; TSpscQueue<int32> FreeQ, FullQ;
};

enum class EState : uint8 { Off, Settling, Rolling, Done };
struct FRec
{
	EState State = EState::Off;
	FString Base, FFmpeg = TEXT("ffmpeg.exe");
	TWeakObjectPtr<UWorld> World;
	int64 Frame = 0, MaxFrames = 0; int32 GoodTicks = 0, WarmTicks = 0, Ticks = 0; double T0 = 0, TSettled = 0;
	TSharedPtr<FAudioTap, ESPMode::ThreadSafe> Tap;
	Audio::FMixerPlatformNonRealtime* Nrt = nullptr;
	FAudioCommandFence Fence; TUniquePtr<FArchive> Pcm; int64 PcmSamples = 0;
	FVideoWriter Video; TArray<FString> Events; bool bStop = false;
	const SWindow* Window = nullptr;
	// render thread only
	TUniquePtr<FRHIGPUTextureReadback> Ring[RingSize]; int32 Head = 0, Count = 0; bool bArmed = false; int64 Captured = 0;
};
static FRec* R = nullptr;                                 // never freed: static destruction order

static void Harvest_RT()                                  // oldest slot -> writer
{
	FRHIGPUTextureReadback& RB = *R->Ring[R->Head];
	int32 Pitch = 0, H = 0, Index = 0;
	const uint8* Src = static_cast<const uint8*>(RB.Lock(Pitch, &H));   // waits for the GPU when needed
	uint8* Dst = R->Video.Acquire(Index);
	if (Pitch == Width) { FMemory::Memcpy(Dst, Src, FrameBytes); }
	else { for (int32 Y = 0; Y < Height; ++Y) { FMemory::Memcpy(Dst + int64(Y) * Width * 4, Src + int64(Y) * Pitch * 4, Width * 4); } }
	RB.Unlock();
	R->Video.Submit(Index);
	R->Head = (R->Head + 1) % RingSize; --R->Count;
}

static void OnBackBuffer_RT(SWindow& Win, ISlateViewportProvider& Provider)
{
	if (&Win != R->Window || !R->bArmed) { return; }
	R->bArmed = false;
	FRHITexture* Tex = Provider.GetBackBufferResource();
	if (!Tex || Tex->GetDesc().Extent != FIntPoint(Width, Height) || Tex->GetDesc().Format != PF_A2B10G10R10)
	{
		UE_LOG(LogDinoRec, Fatal, TEXT("Back buffer is not 2560x1440 PF_A2B10G10R10"));
		return;
	}
	if (R->Count == RingSize) { Harvest_RT(); }
	const int32 Slot = (R->Head + R->Count) % RingSize;
	if (!R->Ring[Slot]) { R->Ring[Slot] = MakeUnique<FRHIGPUTextureReadback>(TEXT("DinoRecReadback")); }
	{
		FRDGBuilder GraphBuilder(FRHICommandListImmediate::Get());
		FRDGTextureRef Src = RegisterExternalTexture(GraphBuilder, Tex, TEXT("DinoRecBackBuffer"));
		AddEnqueueCopyPass(GraphBuilder, R->Ring[Slot].Get(), Src);
		GraphBuilder.SetTextureAccessFinal(Src, ERHIAccess::Present);
		GraphBuilder.Execute();
	}
	++R->Count; ++R->Captured;
	while (R->Count > 0 && R->Ring[R->Head]->IsReady()) { Harvest_RT(); }
}

static void SetCVar(const TCHAR* Name, const TCHAR* Value)
{
	if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(Name)) { V->Set(Value, ECVF_SetByCode); }
	else { UE_LOG(LogDinoRec, Warning, TEXT("cvar %s not found"), Name); }
}

static bool IsSettled()
{
	if (GetNumAsyncPackages() > 0 || FShaderPipelineCache::NumPrecompilesRemaining() > 0) { return false; }
	return R->Ticks % 10 != 0 || IStreamingManager::Get().StreamAllResources(0.f) == 0;
}

static void Finish()
{
	FlushRenderingCommands();
	ENQUEUE_RENDER_COMMAND(DinoRecDrain)([](FRHICommandListImmediate&)
	{
		while (R->Count > 0) { Harvest_RT(); }
		for (TUniquePtr<FRHIGPUTextureReadback>& Slot : R->Ring) { Slot.Reset(); }
	});
	FlushRenderingCommands();
	R->Tap->bCapture = false; R->Pcm->Close(); R->Pcm.Reset();
	const int32 VideoCode = R->Video.Close();
	FString Json = FString::Printf(TEXT("{\"fps\":60,\"width\":2560,\"height\":1440,\"frames\":%lld,\"events\":[\n"), R->Frame);
	Json += FString::Join(R->Events, TEXT(",\n")) + TEXT("\n]}\n");
	FFileHelper::SaveStringToFile(Json, *(R->Base / TEXT("events.json")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	int32 Lat = 0; FParse::Value(FCommandLine::Get(), TEXT("RecordAudioOffset="), Lat);   // samples, from the sync test
	const FString Args = FString::Printf(TEXT("-hide_banner -loglevel error -nostats -y -i \"%s\" -f f32le -ar 48000 -ac 2 -i \"%s\" -map 0:v -map 1:a ")
		TEXT("-af \"atrim=start_sample=%d,asetpts=PTS-STARTPTS,alimiter=limit=0.95:level=false:latency=true\" -c:v copy -tag:v hvc1 ")
		TEXT("-c:a aac -b:a 320k -movflags +faststart -video_track_timescale 60000 \"%s\""),
		*(R->Base / TEXT("video.mp4")), *(R->Base / TEXT("audio.f32")), Lat, *(R->Base + TEXT(".mp4")));
	uint32 Pid = 0; int32 MuxCode = -1;
	FProcHandle P = FPlatformProcess::CreateProc(*R->FFmpeg, *Args, true, true, true, &Pid, 0, nullptr, nullptr);
	if (P.IsValid()) { FPlatformProcess::WaitForProc(P); FPlatformProcess::GetProcReturnCode(P, &MuxCode); FPlatformProcess::CloseProc(P); }
	// Self-check: these three must agree, otherwise the clip is not in sync.
	const bool bOk = VideoCode == 0 && MuxCode == 0 && R->Captured == R->Frame && R->PcmSamples == R->Frame * 1600;
	UE_LOG(LogDinoRec, Display, TEXT("RECORD %s frames=%lld captured=%lld audio=%lld ffmpeg=%d mux=%d"),
		bOk ? TEXT("OK") : TEXT("FAILED"), R->Frame, R->Captured, R->PcmSamples / 1600, VideoCode, MuxCode);
	R->State = EState::Done;
	FPlatformMisc::RequestExitWithStatus(false, bOk ? 0 : 3);
}

static void OnBeginFrame()
{
	if (R->State == EState::Rolling)
	{
		ENQUEUE_RENDER_COMMAND(DinoRecArm)([](FRHICommandListImmediate&) { R->bArmed = true; });
	}
}

static void OnEndFrame()
{
	if (R->State == EState::Done) { return; }
	++R->Ticks;
	if (Audio::FMixerPlatformNonRealtime* Nrt = R->Nrt)
	{
		FAudioThread::RunCommandOnAudioThread([Nrt]() { Nrt->RenderAudio(1.0 / Fps); });
		R->Fence.BeginFence(); R->Fence.Wait();
	}
	if (R->State == EState::Settling)
	{
		const double Now = FPlatformTime::Seconds();
		const bool bTimeout = Now - R->T0 > 90.0;
		if (R->WarmTicks == 0) { R->GoodTicks = IsSettled() ? R->GoodTicks + 1 : 0; }
		if (R->GoodTicks >= 30 || bTimeout) { if (R->WarmTicks++ == 0) { R->TSettled = Now; } }
		if (R->WarmTicks > 120 && Now - R->TSettled > 3.0)
		{
			if (bTimeout) { UE_LOG(LogDinoRec, Warning, TEXT("Not settled after 90 s, recording anyway")); }
			R->Tap->bCapture = true; R->State = EState::Rolling;   // the next tick is frame 0
			OnRoll.Broadcast();
		}
		return;
	}
	if (R->State != EState::Rolling) { return; }
	{
		TArray<float> S; { FScopeLock L(&R->Tap->CS); S = MoveTemp(R->Tap->Samples); R->Tap->Samples.Reset(); }
		R->Pcm->Serialize(S.GetData(), S.Num() * sizeof(float)); R->PcmSamples += S.Num();
	}
	++R->Frame;
	if (R->bStop || (R->MaxFrames > 0 && R->Frame >= R->MaxFrames) || R->Video.bFailed) { Finish(); return; }
	IStreamingManager::Get().UpdateResourceStreaming(1.f / Fps, true);
	IStreamingManager::Get().BlockTillAllRequestsFinished(2.f);
}

void Start(UWorld* World)
{
	FString Rec;
	if (R || !World || !FParse::Value(FCommandLine::Get(), TEXT("Record="), Rec, false)) { return; }
	R = new FRec; R->World = World;
	R->Base = FPaths::IsRelative(Rec) ? FPaths::ConvertRelativePathToFull(FPaths::LaunchDir(), Rec) : Rec;
	FParse::Value(FCommandLine::Get(), TEXT("FFmpeg="), R->FFmpeg, false);
	float Seconds = 0.f; FParse::Value(FCommandLine::Get(), TEXT("ClipSeconds="), Seconds); R->MaxFrames = FMath::RoundToInt64(Seconds * Fps);
	IFileManager::Get().MakeDirectory(*R->Base, true);

	const TCHAR* CVars[][2] = {
		{ TEXT("au.nrt.RenderEveryTick"), TEXT("0") }, { TEXT("au.ForceSyncAudioDecodes"), TEXT("1") },
		{ TEXT("au.streamcaching.ForceBlockForLoad"), TEXT("1") }, { TEXT("r.ScreenPercentage"), TEXT("100") } /* ... rest of 5.5, 7, 8 */ };
	for (const auto& C : CVars) { SetCVar(C[0], C[1]); }
	FSlateApplication::SetFixedDeltaTime(1.0 / Fps);
	GAreScreenMessagesEnabled = false;

	R->Tap = MakeShared<FAudioTap, ESPMode::ThreadSafe>();
	if (FAudioDevice* Dev = GEngine->GetMainAudioDeviceRaw())
	{
		Audio::IAudioMixerPlatformInterface* Plat = static_cast<Audio::FMixerDevice*>(Dev)->GetAudioMixerPlatform();
		if (Plat && Plat->IsNonRealtime()) { R->Nrt = static_cast<Audio::FMixerPlatformNonRealtime*>(Plat); }
		Dev->RegisterSubmixBufferListener(R->Tap.ToSharedRef(), Dev->GetMainSubmixObject());
	}
	if (!R->Nrt) { UE_LOG(LogDinoRec, Error, TEXT("No non-realtime audio device: check -DeterministicAudio, -benchmark, -nosound")); }

	R->Pcm.Reset(IFileManager::Get().CreateFileWriter(*(R->Base / TEXT("audio.f32"))));
	const FString Args = FString::Printf(TEXT("<video command of sec. 4> \"%s\""), *(R->Base / TEXT("video.mp4")));
	if (!R->Pcm || !R->Video.Open(R->FFmpeg, Args)) { UE_LOG(LogDinoRec, Fatal, TEXT("Cannot start %s"), *R->FFmpeg); }

	R->Window = GEngine->GameViewport->GetWindow().Get();
	R->T0 = FPlatformTime::Seconds(); R->State = EState::Settling;
	FSlateApplication::Get().GetRenderer()->OnBackBufferReadyToPresent().AddStatic(&OnBackBuffer_RT);
	FCoreDelegates::OnBeginFrame.AddStatic(&OnBeginFrame);
	FCoreDelegates::OnEndFrame.AddStatic(&OnEndFrame);
}
bool IsActive()  { return R != nullptr; }
bool IsRolling() { return R && R->State == EState::Rolling; }
void RequestStop() { if (R) { R->bStop = true; } }
void Event(const TCHAR* Type, const FString& ExtraJson)
{
	if (!IsRolling()) { return; }
	R->Events.Add(FString::Printf(TEXT("{\"t\":%.4f,\"frame\":%lld,\"type\":\"%s\"%s%s}"), double(R->Frame) / Fps, R->Frame, Type,
		ExtraJson.IsEmpty() ? TEXT("") : TEXT(","), *ExtraJson));
}
}
```

Notes on the code
- `r.PSOPrecache.ProxyCreationStrategy`, `r.TSR.*`, pool sizes and `au.nrt.RenderEveryTick` should be set **before the map loads**: call the same list from a `FCoreDelegates::GetOnPostEngineInit()` handler too. Until `Start()` runs the engine renders audio itself, at the right speed thanks to `SetDeltaTime`.
- An event raised during a tick belongs to the frame drawn at the end of that tick, so `t = Frame/60` is right without correction. Raise events on the game thread.
- `t` is video time. If the bullet sound is delayed by distance in the game, the sound comes later than the `shot` or `hit` event: that is correct.
- Output for `-Record=Clips/trex_night`: `Clips/trex_night.mp4`, `Clips/trex_night/events.json`, plus `video.mp4` and `audio.f32`, which can be deleted after `RECORD OK`.
- Exit code 0 only when picture frames, audio frames and tick count agree. Let batch scripts check it.

## 10. Test order
1. 5 s clip of an empty scene: log says `RECORD OK`; `ffprobe -show_entries stream=nb_frames,avg_frame_rate,color_space,duration`; expect 300, 60/1, bt709, 5.0.
2. `-RecordSyncTest`: find the audio offset and store it as the default of `-RecordAudioOffset=`.
3. Pitch: play a 1 kHz tone and measure it. 2 kHz or 500 Hz means trap 2.
4. The same `-Seed=` at 60 and at 15 rendered fps (raise the load): events must have the same frames. If not, something reads wall-clock time.
5. Fast 180-degree turn right after frame 0: look for popping trees and blurred textures, then raise the pools of sec. 8.
6. Kill ffmpeg in the Task Manager during a clip: the game must finish with exit code 3, not hang.
