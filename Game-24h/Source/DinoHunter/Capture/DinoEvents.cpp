#include "Capture/DinoEvents.h"
#include "Capture/DinoEventsStore.h"
#include "Capture/DinoSceneParams.h"
#include "Dino/Dinosaur.h"
#include "DinoHunterModule.h"
#include "Dom/JsonObject.h"
#include "GameFramework/Actor.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

FDinoEventsStore& FDinoEventsStore::Get()
{
	static FDinoEventsStore S;
	return S;
}

void FDinoEventsStore::Add(FDinoEventRecord&& E)
{
	FScopeLock L(&Lock);
	E.Frame = Frame;
	UE_LOG(LogDino, Log, TEXT("event %s %s at frame %lld (%.0f, %.0f, %.0f) %s"), *E.Type, *E.Who, E.Frame, E.Location.X, E.Location.Y, E.Location.Z, *E.Extra);
	if (bKeep) Events.Add(MoveTemp(E));
}

void FDinoEventsStore::SetFrame(int64 InFrame) { FScopeLock L(&Lock); Frame = InFrame; }
void FDinoEventsStore::Start() { FScopeLock L(&Lock); Events.Reset(); bKeep = true; }

bool FDinoEventsStore::Write(const FString& Path, int32 FPS, int64 NumFrames, const TSharedRef<FJsonObject>& Head)
{
	FScopeLock L(&Lock);
	TArray<TSharedPtr<FJsonValue>> Main, Before;
	for (const FDinoEventRecord& E : Events)
	{
		if (E.Frame >= NumFrames) continue;
		TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
		O->SetNumberField(TEXT("t"), FMath::RoundToDouble(double(E.Frame) / FPS * 10000.0) / 10000.0);
		O->SetNumberField(TEXT("frame"), double(E.Frame));
		O->SetStringField(TEXT("type"), E.Type);
		O->SetStringField(TEXT("who"), E.Who);
		if (!E.Species.IsEmpty()) O->SetStringField(TEXT("species"), E.Species);
		TArray<TSharedPtr<FJsonValue>> P;
		for (int32 i = 0; i < 3; ++i) P.Add(MakeShared<FJsonValueNumber>(FMath::RoundToDouble(E.Location[i])));
		O->SetArrayField(TEXT("location"), P);
		if (!E.Extra.IsEmpty())
		{
			TSharedPtr<FJsonObject> X;
			if (FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(E.Extra), X) && X.IsValid()) O->SetObjectField(TEXT("data"), X);
			else O->SetStringField(TEXT("data_text"), E.Extra);
		}
		(E.Frame >= 0 ? Main : Before).Add(MakeShared<FJsonValueObject>(O));
	}
	Head->SetArrayField(TEXT("events"), Main);
	Head->SetArrayField(TEXT("before_start"), Before);
	FString Text;
	const TSharedRef<TJsonWriter<>> W = TJsonWriterFactory<>::Create(&Text);
	FJsonSerializer::Serialize(Head, W);
	return FFileHelper::SaveStringToFile(Text, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

void FDinoEvents::Add(const TCHAR* Type, const UObject* Who, const FVector& Location, const FString& ExtraJson)
{
	FDinoEventRecord E;
	E.Type = Type; E.Location = Location; E.Extra = ExtraJson; E.Who = GetNameSafe(Who);
	if (const ADinosaur* D = Cast<ADinosaur>(Who)) E.Species = LexToString(D->Who.Species);
	else if (const AActor* A = Cast<AActor>(Who))
	{
		// anything else may carry a species name in Actor.Tags
		for (int32 i = 0; i < int32(EDinoSpecies::None); ++i)
			if (A->ActorHasTag(FName(LexToString(EDinoSpecies(i))))) E.Species = LexToString(EDinoSpecies(i));
	}
	FDinoEventsStore::Get().Add(MoveTemp(E));
}

void FDinoEvents::Add(const TCHAR* Type, const TCHAR* Who, const FVector& Location, const FString& ExtraJson)
{
	FDinoEventRecord E;
	E.Type = Type; E.Location = Location; E.Extra = ExtraJson; E.Who = Who;
	for (int32 i = 0; i < int32(EDinoSpecies::None); ++i)
		if (E.Who.Equals(LexToString(EDinoSpecies(i)), ESearchCase::IgnoreCase)) E.Species = LexToString(EDinoSpecies(i));
	FDinoEventsStore::Get().Add(MoveTemp(E));
}
