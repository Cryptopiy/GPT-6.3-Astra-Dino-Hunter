#pragma once
#include "CoreMinimal.h"
class FJsonObject;

/** Private side of FDinoEvents, driven by the recorder. Frame = clip frame of the running game tick, negative during warm-up. */
struct FDinoEventRecord
{
	FString Type, Who, Species, Extra;
	FVector Location = FVector::ZeroVector;
	int64 Frame = -1;
};

class FDinoEventsStore
{
public:
	static FDinoEventsStore& Get();
	void Start();
	void SetFrame(int64 InFrame);
	void Add(FDinoEventRecord&& E);
	bool Write(const FString& Path, int32 FPS, int64 NumFrames, const TSharedRef<FJsonObject>& Head);
private:
	FCriticalSection Lock;
	TArray<FDinoEventRecord> Events;
	int64 Frame = -1;
	bool bKeep = false;
};
