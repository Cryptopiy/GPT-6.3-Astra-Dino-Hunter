// -TestAudio[=rifle,distance,hunter,animals,voices,wind,rain,water,life,story,camp] plays the categories one after another.
// -TestAudioOut=file.wav (with -DeterministicAudio) writes the sound of the game faster than real time, plus file.json with the times.
#pragma once

#include "CoreMinimal.h"

class UDinoAudioSubsystem;
class AActor;
class ACameraActor;

struct FDinoAudioTest
{
	static bool IsRequested();
	explicit FDinoAudioTest(UDinoAudioSubsystem& InA);
	~FDinoAudioTest();
	void Tick(float Dt);

private:
	struct FStep { double At; FString Label; TFunction<void()> Do; };
	void Add(double Wait, const FString& Label, TFunction<void()> Do);
	void Build(const FString& Wanted);
	void Go(FName View);
	FVector Ahead(float Metres, float DegRight = 0.f, float Up = 0.f) const;
	AActor* Puppet(int32 Index, const FVector& Pos);
	void StartCapture(const FString& File);
	void Finish();

	UDinoAudioSubsystem& A;
	TArray<FStep> Steps;
	int32 Next = 0;
	double Cursor = 1.0, T0 = -1.0;
	FVector Base = FVector::ZeroVector;
	FRotator Rot = FRotator::ZeroRotator;
	TWeakObjectPtr<ACameraActor> Camera;
	TArray<TWeakObjectPtr<AActor>> Puppets;
	TSharedPtr<struct FDinoAudioCapture, ESPMode::ThreadSafe> Capture;
	FString OutFile;
	FDelegateHandle EndFrame;
	TArray<FString> Lines;
	bool bDone = false;
};
