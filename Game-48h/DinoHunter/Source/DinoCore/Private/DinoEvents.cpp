#include "DinoEvents.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Misc/FileHelper.h"

UDinoEventSubsystem* UDinoEventSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoEventSubsystem>() : nullptr;
}

bool UDinoEventSubsystem::DoesSupportWorldType(const EWorldType::Type Type) const
{
	return Type == EWorldType::Game || Type == EWorldType::PIE;
}

void UDinoEventSubsystem::EmitNoise(EDinoNoise Kind, const FVector& Pos, float RadiusM, EDinoSpecies Species, uint32 SourceId)
{
	FDinoNoise N;
	N.Kind = Kind;
	N.Pos = Pos;
	N.RadiusM = RadiusM;
	N.Species = Species;
	N.SourceId = SourceId;
	N.Time = GetWorld()->GetTimeSeconds();
	OnNoise.Broadcast(N);
}

double UDinoEventSubsystem::Clock() const { return GetWorld()->GetTimeSeconds() - ClockStart; }

void UDinoEventSubsystem::StartClock()
{
	ClockStart = GetWorld()->GetTimeSeconds();
	LogEvents.Reset();
}

void UDinoEventSubsystem::Log(const FString& Type, EDinoSpecies Species, const FVector& Pos, const FString& Text, float Value)
{
	FDinoLogEvent& E = LogEvents.AddDefaulted_GetRef();
	E.TimeSec = Clock();
	E.Type = Type;
	E.Species = Species == EDinoSpecies::None ? FString() : FString(Dino::ToString(Species));
	E.Pos = Pos;
	E.Text = Text;
	E.Value = Value;
	UE_LOG(LogDino, Display, TEXT("[event %.2f] %s %s %s %.2f"), E.TimeSec, *Type, *E.Species, *Text, Value);
}

bool UDinoEventSubsystem::SaveEvents(const FString& JsonFile, int32 Fps, const FString& VideoFile) const
{
	TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
	Root->SetStringField(TEXT("video"), VideoFile);
	Root->SetNumberField(TEXT("fps"), Fps);
	TArray<TSharedPtr<FJsonValue>> Arr;
	for (const FDinoLogEvent& E : LogEvents)
	{
		TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
		O->SetNumberField(TEXT("time"), FMath::RoundToDouble(E.TimeSec * 1000.0) / 1000.0);
		O->SetNumberField(TEXT("frame"), FMath::RoundToInt(E.TimeSec * Fps));
		O->SetStringField(TEXT("type"), E.Type);
		if (!E.Species.IsEmpty()) O->SetStringField(TEXT("species"), E.Species);
		if (!E.Text.IsEmpty()) O->SetStringField(TEXT("text"), E.Text);
		if (E.Value != 0.f) O->SetNumberField(TEXT("value"), E.Value);
		Arr.Add(MakeShared<FJsonValueObject>(O));
	}
	Root->SetArrayField(TEXT("events"), Arr);
	FString Out;
	const TSharedRef<TJsonWriter<>> W = TJsonWriterFactory<>::Create(&Out);
	return FJsonSerializer::Serialize(Root, W) && FFileHelper::SaveStringToFile(Out, *JsonFile, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
