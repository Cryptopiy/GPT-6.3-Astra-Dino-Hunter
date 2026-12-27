#include "AI/DinoAIParams.h"
#include "DinoHunterModule.h"
#include "Dino/Dinosaur.h"
#include "JsonObjectConverter.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include <atomic>
#include <mutex>

namespace DinoAI
{
static const TCHAR* GAiNames[7] = { TEXT("Triceratops"), TEXT("Parasaurolophus"), TEXT("TRex"), TEXT("Deinonychus"), TEXT("Pachycephalosaurus"), TEXT("Ankylosaurus"), TEXT("Gallimimus") };
const TCHAR* SpeciesName(EDinoSpecies S) { return int32(S) < 7 ? GAiNames[int32(S)] : TEXT("None"); }
bool SpeciesFromName(const FString& N, EDinoSpecies& Out)
{
	for (int32 i = 0; i < 7; ++i) if (N.Equals(GAiNames[i], ESearchCase::IgnoreCase)) { Out = EDinoSpecies(i); return true; }
	return false;
}

static FDinoMindParams GAiParams[7];
static FDinoAICommon GAiCommon;
static std::atomic<bool> GAiLoaded{false};
static std::mutex GAiLoadLock;

template<class T> static void ReadAiJson(const FString& Name, T& Out)
{
	const FString File = FPaths::Combine(FPaths::ProjectContentDir(), TEXT("Data/ai"), Name + TEXT(".json"));
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *File)) { UE_LOG(LogDino, Error, TEXT("AI: %s is missing"), *File); return; }
	TSharedPtr<FJsonObject> Obj;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Obj) || !Obj) { UE_LOG(LogDino, Error, TEXT("AI: %s is not valid json"), *File); return; }
	for (const auto& Pair : Obj->Values)
	{
		const FString Key(Pair.Key);
		if (!Key.StartsWith(TEXT("_")) && !T::StaticStruct()->FindPropertyByName(FName(*Key))) UE_LOG(LogDino, Error, TEXT("AI: unknown name %s in %s"), *Key, *File);
	}
	FJsonObjectConverter::JsonObjectToUStruct(Obj.ToSharedRef(), &Out);
}
static void LoadAi(bool Force)
{
	std::lock_guard<std::mutex> Guard(GAiLoadLock);
	if (!Force && GAiLoaded.load(std::memory_order_relaxed)) return;
	GAiCommon = FDinoAICommon(); ReadAiJson(TEXT("common"), GAiCommon);
	for (int32 i = 0; i < 7; ++i) { GAiParams[i] = FDinoMindParams(); ReadAiJson(GAiNames[i], GAiParams[i]); }
	GAiLoaded.store(true, std::memory_order_release);
}
// Explicit reloads are synchronous game-thread operations between simulation steps.
void Reload() { LoadAi(true); }
static void EnsureParams() { if (!GAiLoaded.load(std::memory_order_acquire)) LoadAi(false); }
const FDinoMindParams& Params(EDinoSpecies S) { EnsureParams(); return GAiParams[FMath::Clamp(int32(S), 0, 6)]; }
const FDinoAICommon& Common() { EnsureParams(); return GAiCommon; }
FDinoIndividual Invent(EDinoSpecies S, int32 Id, bool bCalf, FRandomStream& R)
{
	const FDinoMindParams& P = DinoAI::Params(S); FDinoIndividual I; I.Id = Id; I.Species = S; I.bMale = R.FRand() < 0.5f;
	const float A = R.FRand(); I.Age = bCalf ? R.FRandRange(0.12f, 0.42f) : A < 0.18f ? R.FRandRange(0.55f, 0.8f) : A < 0.85f ? R.FRandRange(0.9f, 1.1f) : R.FRandRange(1.1f, 1.3f);
	I.Size = FMath::Lerp(0.45f, 1.f, FMath::Clamp((I.Age - 0.1f) / 0.85f, 0.f, 1.f)) * R.FRandRange(0.94f, 1.06f) * (I.bMale ? 1.03f : 0.98f); I.MassKg = P.Mass * FMath::Pow(I.Size, 3.f);
	auto Ch = [&](float M) { return FMath::Clamp(M + (R.FRand() + R.FRand() + R.FRand() - 1.5f) * P.CharacterSpread * 1.6f, 0.02f, 0.98f); };
	I.Boldness = Ch(P.Boldness); I.Caution = Ch(P.Caution); I.Curiosity = Ch(P.Curiosity); I.Sociability = Ch(P.Sociability); I.Stamina = Ch(0.5f); I.Reaction = P.Reaction * R.FRandRange(0.6f, 1.6f);
	const float C = R.FRand(); I.Coat = C < 0.03f ? 3 : C < 0.17f ? 2 : C < 0.34f ? 1 : 0; I.Scars = FMath::Square(R.FRand()) * I.Age; I.Trophy = FMath::Clamp(30.f + 45.f * I.Age * R.FRandRange(0.6f, 1.2f), 0.f, 100.f); return I;
}
float HourWindow(float Hour, float From, float To, float Soft)
{
	float Len = To - From; if (Len <= 0) Len += 24.f;
	if (Len >= 23.99f) return 1.f;
	const float H = FMath::Fmod(Hour - From + 48.f, 24.f);            // hours after the beginning
	if (H <= Len) return 1.f;
	const float Out = FMath::Min(H - Len, 24.f - H);                 // hours after the end or before the beginning
	return FMath::Clamp(1.f - Out / Soft, 0.f, 1.f);
}
}
