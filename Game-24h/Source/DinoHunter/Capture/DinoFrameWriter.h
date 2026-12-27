#pragma once
#include "CoreMinimal.h"
#include "Containers/Queue.h"
#include "HAL/Event.h"
#include "HAL/Runnable.h"
#include "RenderGraphFwd.h"
#include "RHIFwd.h"
#include <atomic>

class FRHIGPUBufferReadback;
class FRHICommandListImmediate;

/** Back buffer -> compute shader -> ring of read-back buffers -> writer thread -> ffmpeg (video) or PNG files (pictures). */
class FDinoFrameWriter : public FRunnable
{
public:
	struct FSettings
	{
		bool bVideo = true;
		FString FFmpeg;
		FString Output;          // video: the temporary .mp4; pictures: base path of the .png
		FString EncoderArgs;
		FString LogFile;
		int32 FPS = 60;
		bool bSeries = false;
	};

	explicit FDinoFrameWriter(const FSettings& In);
	virtual ~FDinoFrameWriter() override;

	/** Render thread: the frame Index (0, 1, 2 ...) is in Texture. If presents were missed the picture is written several times, so sound and picture stay together. */
	void Capture(FRHICommandListImmediate& RHICmdList, FRHITexture* Texture, int64 Index);
	/** Render thread: hand over everything still on the GPU. */
	void Drain(FRHICommandListImmediate& RHICmdList);
	/** Game thread, after Drain: waits for the writer and ffmpeg. True = all frames are on disk. */
	bool Close();

	bool HasFailed() const { return bFailed; }
	FString GetError() const { FScopeLock L(&ErrorLock); return Error; }
	int64 NumWritten() const { return Written; }
	int64 NumRepeated() const { return Repeated; }
	double GetWaitSeconds() const { return WaitSeconds; }
	FIntPoint GetSize() const { return Size; }
	const TArray<FString>& GetFiles() const { return Files; }

	virtual uint32 Run() override;

private:
	struct FSlot
	{
		TUniquePtr<FRHIGPUBufferReadback> Readback;
		const uint8* Data = nullptr;
		int64 Index = 0;
		int32 Copies = 1;
		std::atomic<bool> bWritten{ false };
	};
	static constexpr int32 NumSlots = 8;

	void Fail(const FString& Why);
	void CollectWritten();
	bool LockOldest(bool bWait, FRHICommandListImmediate& RHICmdList);
	bool StartFFmpeg();
	bool WriteBytes(const uint8* Data, int64 Num);
	void WriteOne(FSlot& Slot);

	FSettings S;
	FSlot Slots[NumSlots];
	TArray<int32> Free, OnGPU, WithWriter;     // render thread
	TQueue<int32, EQueueMode::Spsc> Queue;
	FEventRef QueueEvent, DoneEvent;
	FRunnableThread* Thread = nullptr;
	std::atomic<bool> bStop{ false }, bFailed{ false };
	std::atomic<int64> Written{ 0 };
	int64 Repeated = 0, NextIndex = 0;
	double WaitSeconds = 0;
	FIntPoint Size = FIntPoint::ZeroValue;
	uint32 NumBytes = 0;
	mutable FCriticalSection ErrorLock;
	FString Error;
	TArray<FString> Files;
	void* PipeWrite = nullptr;
	void* Process = nullptr;
};

/** Runs a console program without a window. Returns the exit code, -1 = could not start. LogFile gets stdout and stderr. */
int32 DinoRunHidden(const FString& Exe, const FString& Args, const FString& LogFile);
