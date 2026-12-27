#include "Capture/DinoFrameWriter.h"
#include "DinoHunterModule.h"
#include "DataDrivenShaderPlatformInfo.h"
#include "GlobalShader.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "HAL/RunnableThread.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "RHIGPUReadback.h"
#include "ShaderParameterStruct.h"

#include "Windows/AllowWindowsPlatformTypes.h"
#include <windows.h>

class FDinoCaptureCS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoCaptureCS);
	SHADER_USE_PARAMETER_STRUCT(FDinoCaptureCS, FGlobalShader);
	class FNV12 : SHADER_PERMUTATION_BOOL("NV12");
	using FPermutationDomain = TShaderPermutationDomain<FNV12>;

	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, Source)
		SHADER_PARAMETER(FUintVector2, Size)
		SHADER_PARAMETER_RDG_BUFFER_UAV(RWByteAddressBuffer, Out)
	END_SHADER_PARAMETER_STRUCT()

	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoCaptureCS, "/Dino/Capture.usf", "MainCS", SF_Compute);

// ---------------------------------------------------------------------------------------------------------------- processes

static FString LastError()
{
	TCHAR Buf[512];
	FPlatformMisc::GetSystemErrorMessage(Buf, UE_ARRAY_COUNT(Buf), 0);
	return FString(Buf).TrimStartAndEnd();
}

/** The child inherits exactly StdIn and the log file and nothing else of the game. */
static HANDLE StartHidden(const FString& Exe, const FString& Args, HANDLE StdIn, const FString& LogFile)
{
	SECURITY_ATTRIBUTES Inherit = { sizeof(SECURITY_ATTRIBUTES), nullptr, 1 };
	HANDLE Log = CreateFileW(*LogFile, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &Inherit, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
	HANDLE Null = CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &Inherit, OPEN_EXISTING, 0, nullptr);
	if (Log == INVALID_HANDLE_VALUE) Log = Null;

	HANDLE List[2] = { StdIn ? StdIn : Null, Log };
	SIZE_T AttrSize = 0;
	InitializeProcThreadAttributeList(nullptr, 1, 0, &AttrSize);
	TArray<uint8> AttrMem;
	AttrMem.SetNumUninitialized(int32(AttrSize));
	STARTUPINFOEXW Si = {};
	Si.StartupInfo.cb = sizeof(Si);
	Si.lpAttributeList = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(AttrMem.GetData());
	InitializeProcThreadAttributeList(Si.lpAttributeList, 1, 0, &AttrSize);
	UpdateProcThreadAttribute(Si.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, List, List[0] == List[1] ? sizeof(HANDLE) : sizeof(List), nullptr, nullptr);
	Si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
	Si.StartupInfo.hStdInput = List[0];
	Si.StartupInfo.hStdOutput = Si.StartupInfo.hStdError = Log;

	FString Line = FString::Printf(TEXT("\"%s\" %s"), *Exe, *Args);
	PROCESS_INFORMATION Pi = {};
	const BOOL bOk = CreateProcessW(nullptr, Line.GetCharArray().GetData(), nullptr, nullptr, 1, CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT, nullptr, nullptr, &Si.StartupInfo, &Pi);
	const DWORD Err = GetLastError();
	DeleteProcThreadAttributeList(Si.lpAttributeList);
	if (Log != Null) CloseHandle(Log);
	CloseHandle(Null);
	if (!bOk) { SetLastError(Err); return nullptr; }
	CloseHandle(Pi.hThread);
	return Pi.hProcess;
}

static int32 WaitExit(HANDLE Process)
{
	DWORD Code = DWORD(-1);
	WaitForSingleObject(Process, INFINITE);
	GetExitCodeProcess(Process, &Code);
	CloseHandle(Process);
	return int32(Code);
}

int32 DinoRunHidden(const FString& Exe, const FString& Args, const FString& LogFile)
{
	HANDLE P = StartHidden(Exe, Args, nullptr, LogFile);
	return P ? WaitExit(P) : -1;
}

// ---------------------------------------------------------------------------------------------------------------- render thread

FDinoFrameWriter::FDinoFrameWriter(const FSettings& In) : S(In)
{
	if (!S.bVideo) FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
	for (int32 i = 0; i < NumSlots; ++i) Free.Add(i);
	Thread = FRunnableThread::Create(this, TEXT("DinoFrameWriter"), 0, TPri_AboveNormal);
}

FDinoFrameWriter::~FDinoFrameWriter()
{
	bStop = true;
	QueueEvent->Trigger();
	if (Thread) { Thread->WaitForCompletion(); delete Thread; }
}

void FDinoFrameWriter::Fail(const FString& Why)
{
	FScopeLock L(&ErrorLock);
	if (Error.IsEmpty()) Error = Why;
	bFailed = true;
}

void FDinoFrameWriter::CollectWritten()
{
	while (WithWriter.Num() && Slots[WithWriter[0]].bWritten)
	{
		FSlot& Slot = Slots[WithWriter[0]];
		Slot.Readback->Unlock();
		Slot.Data = nullptr;
		Free.Add(WithWriter[0]);
		WithWriter.RemoveAt(0);
	}
}

bool FDinoFrameWriter::LockOldest(bool bWait, FRHICommandListImmediate& RHICmdList)
{
	if (OnGPU.IsEmpty()) return false;
	FSlot& Slot = Slots[OnGPU[0]];
	if (!Slot.Readback->IsReady())
	{
		if (!bWait) return false;
		const double T0 = FPlatformTime::Seconds();
		RHICmdList.ImmediateFlush(EImmediateFlushType::DispatchToRHIThread);
		while (!Slot.Readback->IsReady())
		{
			FPlatformProcess::SleepNoStats(0.0002f);
			if (FPlatformTime::Seconds() - T0 > 30.0) { RHICmdList.ImmediateFlush(EImmediateFlushType::FlushRHIThread); break; }
		}
		WaitSeconds += FPlatformTime::Seconds() - T0;
	}
	Slot.Data = static_cast<const uint8*>(Slot.Readback->Lock(NumBytes));
	if (!Slot.Data) Fail(TEXT("the frame could not be read back from the GPU"));
	Slot.bWritten = false;
	const int32 i = OnGPU[0];
	OnGPU.RemoveAt(0);
	WithWriter.Add(i);
	Queue.Enqueue(i);
	QueueEvent->Trigger();
	return true;
}

void FDinoFrameWriter::Capture(FRHICommandListImmediate& RHICmdList, FRHITexture* Texture, int64 Index)
{
	if (bFailed || !Texture || Index < NextIndex) return;    // the window can be presented twice in one tick: the first picture counts
	const FIntPoint TexSize = Texture->GetSizeXY();
	if (Size == FIntPoint::ZeroValue)
	{
		Size = FIntPoint(TexSize.X & ~3, TexSize.Y & ~1);
		NumBytes = S.bVideo ? Size.X * Size.Y * 3 / 2 : Size.X * Size.Y * 4;
	}
	else if (TexSize.X < Size.X || TexSize.Y < Size.Y) { Fail(TEXT("the window became smaller while recording")); return; }

	CollectWritten();
	while (LockOldest(false, RHICmdList)) {}
	while (Free.IsEmpty())
	{
		if (WithWriter.IsEmpty()) { LockOldest(true, RHICmdList); }
		else if (!Slots[WithWriter[0]].bWritten)
		{
			const double T0 = FPlatformTime::Seconds();
			DoneEvent->Wait(100);
			WaitSeconds += FPlatformTime::Seconds() - T0;
		}
		CollectWritten();
	}

	const int32 SlotIndex = Free.Pop();
	FSlot& Slot = Slots[SlotIndex];
	Slot.Index = Index;
	Slot.Copies = S.bVideo ? int32(Index - NextIndex) + 1 : 1;
	Repeated += Slot.Copies - 1;
	NextIndex = Index + 1;
	if (!Slot.Readback) Slot.Readback = MakeUnique<FRHIGPUBufferReadback>(TEXT("DinoCapture"));

	FRDGBuilder GraphBuilder(RHICmdList, RDG_EVENT_NAME("DinoCapture"));
	FRDGTextureRef Back = RegisterExternalTexture(GraphBuilder, Texture, TEXT("DinoCaptureBackBuffer"));
	FRDGTextureRef Copy = GraphBuilder.CreateTexture(FRDGTextureDesc::Create2D(Size, Back->Desc.Format, FClearValueBinding::None, TexCreate_ShaderResource), TEXT("DinoCaptureCopy"));
	FRHICopyTextureInfo Info;
	Info.Size = FIntVector(Size.X, Size.Y, 1);
	AddCopyTexturePass(GraphBuilder, Back, Copy, Info);
	GraphBuilder.SetTextureAccessFinal(Back, ERHIAccess::Present);

	FRDGBufferRef Buffer = GraphBuilder.CreateBuffer(FRDGBufferDesc::CreateByteAddressDesc(NumBytes), TEXT("DinoCaptureFrame"));
	auto* P = GraphBuilder.AllocParameters<FDinoCaptureCS::FParameters>();
	P->Source = Copy;
	P->Size = FUintVector2(Size.X, Size.Y);
	P->Out = GraphBuilder.CreateUAV(Buffer);
	FDinoCaptureCS::FPermutationDomain Perm;
	Perm.Set<FDinoCaptureCS::FNV12>(S.bVideo);
	FComputeShaderUtils::AddPass(GraphBuilder, RDG_EVENT_NAME("DinoCaptureConvert"), TShaderMapRef<FDinoCaptureCS>(GetGlobalShaderMap(GMaxRHIFeatureLevel), Perm), P,
		FIntVector(FMath::DivideAndRoundUp(Size.X, 32), FMath::DivideAndRoundUp(Size.Y, 16), 1));
	AddEnqueueCopyPass(GraphBuilder, Slot.Readback.Get(), Buffer, NumBytes);
	GraphBuilder.Execute();
	OnGPU.Add(SlotIndex);
}

void FDinoFrameWriter::Drain(FRHICommandListImmediate& RHICmdList)
{
	while (OnGPU.Num()) LockOldest(true, RHICmdList);
	while (WithWriter.Num())
	{
		CollectWritten();
		if (WithWriter.Num()) DoneEvent->Wait(50);
	}
	for (FSlot& Slot : Slots) Slot.Readback.Reset();
}

// ---------------------------------------------------------------------------------------------------------------- writer thread

uint32 FDinoFrameWriter::Run()
{
	while (true)
	{
		int32 i;
		if (Queue.Dequeue(i))
		{
			if (!bFailed) WriteOne(Slots[i]);
			Slots[i].bWritten = true;
			DoneEvent->Trigger();
		}
		else if (bStop) break;
		else QueueEvent->Wait(100);
	}
	if (PipeWrite) { CloseHandle(PipeWrite); PipeWrite = nullptr; }
	if (Process)
	{
		const int32 Code = WaitExit(Process);
		Process = nullptr;
		if (Code != 0)
		{
			FString Log;
			FFileHelper::LoadFileToString(Log, *S.LogFile);
			Fail(FString::Printf(TEXT("ffmpeg ended with code %d: %s"), Code, *Log.Right(1500).TrimStartAndEnd()));
		}
	}
	return 0;
}

bool FDinoFrameWriter::Close()
{
	bStop = true;
	QueueEvent->Trigger();
	if (Thread) { Thread->WaitForCompletion(); delete Thread; Thread = nullptr; }
	return !bFailed;
}

bool FDinoFrameWriter::StartFFmpeg()
{
	HANDLE Read = nullptr, Write = nullptr;
	if (!CreatePipe(&Read, &Write, nullptr, 32 * 1024 * 1024)) { Fail(TEXT("no pipe: ") + LastError()); return false; }
	SetHandleInformation(Read, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT);
	const FString Tags = TEXT("-color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709");
	const FString Args = FString::Printf(
		TEXT("-hide_banner -loglevel warning -nostdin -y -f rawvideo -pix_fmt nv12 -video_size %dx%d -framerate %d %s -i pipe:0 -an "
			 "-vf setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709 %s %s \"%s\""),
		Size.X, Size.Y, S.FPS, *Tags, *S.EncoderArgs, *Tags, *S.Output);
	UE_LOG(LogDino, Log, TEXT("[Record] ffmpeg %s"), *Args);
	Process = StartHidden(S.FFmpeg, Args, Read, S.LogFile);
	const FString Why = Process ? FString() : LastError();
	CloseHandle(Read);
	if (!Process) { CloseHandle(Write); Fail(FString::Printf(TEXT("%s does not start: %s"), *S.FFmpeg, *Why)); return false; }
	PipeWrite = Write;
	return true;
}

bool FDinoFrameWriter::WriteBytes(const uint8* Data, int64 Num)
{
	while (Num > 0)
	{
		DWORD Done = 0;
		if (!WriteFile(PipeWrite, Data, DWORD(FMath::Min<int64>(Num, 16 * 1024 * 1024)), &Done, nullptr) || Done == 0) return false;
		Data += Done; Num -= Done;
	}
	return true;
}

void FDinoFrameWriter::WriteOne(FSlot& Slot)
{
	if (!Slot.Data) return;
	if (S.bVideo)
	{
		if (!Process && !StartFFmpeg()) return;
		for (int32 i = 0; i < Slot.Copies; ++i)
		{
			if (!WriteBytes(Slot.Data, NumBytes))
			{
				FString Log;
				FPlatformProcess::Sleep(0.3f);
				FFileHelper::LoadFileToString(Log, *S.LogFile);
				Fail(TEXT("ffmpeg stopped reading: ") + Log.Right(1500).TrimStartAndEnd());
				return;
			}
			++Written;
		}
		return;
	}
	const FString File = S.bSeries ? FString::Printf(TEXT("%s_%03lld.png"), *FPaths::Combine(FPaths::GetPath(S.Output), FPaths::GetBaseFilename(S.Output)), Slot.Index) : S.Output;
	const TSharedPtr<IImageWrapper> Png = FModuleManager::GetModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper")).CreateImageWrapper(EImageFormat::PNG);
	if (!Png->SetRaw(Slot.Data, NumBytes, Size.X, Size.Y, ERGBFormat::RGBA, 8) || !FFileHelper::SaveArrayToFile(Png->GetCompressed(-3), *File))
	{
		Fail(TEXT("cannot write ") + File);
		return;
	}
	Files.Add(File);
	++Written;
}

#include "Windows/HideWindowsPlatformTypes.h"
