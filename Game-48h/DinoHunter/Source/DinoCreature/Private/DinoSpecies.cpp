#include "DinoSpecies.h"
#include "Dom/JsonObject.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"

float FDinoTune::Get(const TCHAR* Name, float Default)
{
	static const TSharedPtr<FJsonObject> File = []()
	{
		FString Path = FPaths::ProjectContentDir() / TEXT("DinoData/mind_tune.json"), Text;
		FParse::Value(FCommandLine::Get(), TEXT("-MindTune="), Path);
		TSharedPtr<FJsonObject> J;
		if (FFileHelper::LoadFileToString(Text, *Path) && !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J)) UE_LOG(LogDino, Error, TEXT("Broken %s"), *Path);
		return J;
	}();
	double V = Default;
	if (File) File->TryGetNumberField(FString(Name), V);
	return (float)V;
}

float Dino::HourWindow(float Hour, float From, float To, float Soft)
{
	const float Len = FMath::Fmod(To - From + 48.f, 24.f), T = FMath::Fmod(Hour - From + 48.f, 24.f);
	if (T <= Len || Len <= 0.f) return 1.f;
	const float Out = FMath::Min(T - Len, 24.f - T);
	return FMath::Clamp(1.f - Out / FMath::Max(Soft, 0.01f), 0.f, 1.f);
}

float Dino::Hash01(int32 A, int32 B, uint32 Seed)
{
	uint32 H = (uint32)A * 374761393u + (uint32)B * 668265263u + Seed * 2246822519u;
	H = (H ^ (H >> 13)) * 1274126177u;
	H ^= H >> 16;
	return (float)(H & 0xFFFFFF) / 16777216.f;
}

float FDinoSpeciesMind::HauntAt(EDinoPlace Place, float Hour) const
{
	float Best = 0.f;
	for (const FDinoHaunt& H : Haunts)
	{
		if (H.Place == Place) Best = FMath::Max(Best, H.Weight * Dino::HourWindow(Hour, H.From, H.To, 1.5f));
	}
	return Best;
}

float FDinoSpeciesMind::SleepWish(float Hour) const { return Dino::HourWindow(Hour, SleepFrom, SleepTo, 1.5f); }

FDinoSpeciesMind FDinoSpeciesMind::Defaults(EDinoSpecies Species)
{
	FDinoSpeciesMind M;
	M.Species = Species;
	using P = EDinoPlace;
	switch (Species)
	{
	case EDinoSpecies::Triceratops:
		M.LengthM = 8.5f; M.HipM = 2.0f; M.EyeM = 1.9f; M.EyeHighM = 2.4f; M.MassMinKg = 6000; M.MassMaxKg = 9000; M.RadiusM = 1.35f; M.ReachM = 4.3f;
		M.WalkMS = 1.1f; M.BriskMS = 1.8f; M.TrotMS = 3.2f; M.RunMS = 7.2f; M.AccelMS2 = 1.9f; M.TurnDeg = 42; M.RunTurnDeg = 13; M.SprintSec = 14;
		M.GroupMin = 2; M.GroupMax = 5; M.Groups = 2; M.YoungShare = 0.25f; M.SpacingM = 9;
		M.HungerHours = 6; M.ThirstHours = 11; M.SleepFrom = 22.5f; M.SleepTo = 4.5f; M.MiddayRest = 0.45f;
		M.EatGrass = 0.8f; M.EatShrub = 0.8f; M.EatLeaves = 0.1f; M.LikeCover = 0.15f; M.HeatLimitC = 20;
		M.MaxSlope = 0.42f; M.WadeM = 1.5f; M.TrailLike = 0.7f; M.ForestCost = 2.2f;
		M.Smell = 0.10f; M.Hearing = 0.8f; M.LowHearing = 2.2f; M.SightM = 75; M.StillSight = 0.3f; M.NightSight = 0.3f; M.FovDeg = 230;
		M.Boldness = 0.68f; M.Caution = 0.4f; M.Curiosity = 0.3f; M.FlightM = 55; M.FightM = 48; M.Nervous = 0.15f; M.CalmSec = 45; M.FleeM = 160; M.DangerHours = 6;
		M.Haunts = { { P::River, 16, 19, 1.f }, { P::Meadow, 5, 11, 0.8f }, { P::Meadow, 13, 16, 0.6f }, { P::Meadow, 19, 22, 0.5f }, { P::OldForest, 11, 14, 0.25f }, { P::River, 7, 9, 0.35f } };
		break;
	case EDinoSpecies::Parasaurolophus:
		M.LengthM = 8.5f; M.HipM = 2.3f; M.EyeM = 2.5f; M.EyeHighM = 4.4f; M.MassMinKg = 2600; M.MassMaxKg = 5000; M.RadiusM = 1.0f; M.ReachM = 2.6f;
		M.WalkMS = 1.3f; M.BriskMS = 2.2f; M.TrotMS = 4.2f; M.RunMS = 9.5f; M.AccelMS2 = 2.6f; M.TurnDeg = 55; M.RunTurnDeg = 30; M.SprintSec = 55;
		M.GroupMin = 4; M.GroupMax = 8; M.Groups = 2; M.YoungShare = 0.35f; M.SpacingM = 7;
		M.HungerHours = 6; M.ThirstHours = 11; M.SleepFrom = 22; M.SleepTo = 3.8f; M.MiddayRest = 0.4f;
		M.EatGrass = 0.4f; M.EatShrub = 0.8f; M.EatLeaves = 0.7f; M.LikeCover = 0.1f; M.HeatLimitC = 23;
		M.MaxSlope = 0.55f; M.WadeM = 1.7f; M.TrailLike = 0.6f; M.ForestCost = 1.4f;
		M.Smell = 0.30f; M.Hearing = 1.9f; M.LowHearing = 1.6f; M.SightM = 230; M.StillSight = 0.35f; M.NightSight = 0.3f; M.FovDeg = 300;
		M.Boldness = 0.35f; M.Caution = 0.65f; M.Curiosity = 0.45f; M.FlightM = 110; M.FightM = 0; M.Nervous = 0.4f; M.CalmSec = 60; M.FleeM = 330; M.DangerHours = 8;
		M.Haunts = { { P::Lake, 5, 8, 1.f }, { P::Lake, 18, 20, 1.f }, { P::AspenSlope, 9, 16, 0.55f }, { P::Meadow, 9, 17, 0.6f }, { P::OldForest, 21, 4, 0.35f }, { P::River, 10, 15, 0.35f } };
		break;
	case EDinoSpecies::TRex:
		M.LengthM = 12.5f; M.HipM = 3.8f; M.EyeM = 3.7f; M.EyeHighM = 4.8f; M.MassMinKg = 6000; M.MassMaxKg = 9000; M.RadiusM = 1.5f; M.ReachM = 5.2f;
		M.WalkMS = 1.4f; M.BriskMS = 2.2f; M.TrotMS = 4.f; M.RunMS = 7.8f; M.AccelMS2 = 2.2f; M.TurnDeg = 38; M.RunTurnDeg = 17; M.SprintSec = 20;
		M.GroupMin = 1; M.GroupMax = 1; M.Groups = 1; M.SpacingM = 20; M.Predator = 1;
		M.HungerHours = 40; M.ThirstHours = 18; M.SleepFrom = 7; M.SleepTo = 17; M.MiddayRest = 0.6f;
		M.LikeCover = 0.9f; M.HeatLimitC = 24;
		M.MaxSlope = 0.5f; M.WadeM = 2.2f; M.TrailLike = 0.9f; M.ForestCost = 1.6f;
		M.Smell = 1.f; M.Hearing = 1.2f; M.LowHearing = 1.6f; M.SightM = 210; M.StillSight = 0.45f; M.NightSight = 0.65f; M.FovDeg = 190;
		M.Boldness = 0.72f; M.Caution = 0.4f; M.Curiosity = 0.6f; M.FlightM = 35; M.FightM = 45; M.Nervous = 0.05f; M.CalmSec = 110; M.FleeM = 350; M.DangerHours = 5; M.ShotCuriosity = 0.6f;
		M.Haunts = { { P::OldForest, 0, 24, 0.7f }, { P::OldForest, 20, 5, 0.6f }, { P::River, 21, 5, 0.35f }, { P::Meadow, 21, 4, 0.35f }, { P::Lake, 21, 5, 0.3f }, { P::AspenSlope, 22, 3, 0.2f } };
		break;
	case EDinoSpecies::Deinonychus:
		M.LengthM = 3.4f; M.HipM = 0.87f; M.EyeM = 1.05f; M.EyeHighM = 1.4f; M.MassMinKg = 60; M.MassMaxKg = 100; M.RadiusM = 0.4f; M.ReachM = 1.5f;
		M.WalkMS = 1.1f; M.BriskMS = 1.9f; M.TrotMS = 4.2f; M.RunMS = 11.5f; M.AccelMS2 = 6.f; M.TurnDeg = 190; M.RunTurnDeg = 110; M.SprintSec = 20;
		M.GroupMin = 1; M.GroupMax = 3; M.Groups = 2; M.YoungShare = 0.1f; M.SpacingM = 5; M.Predator = 1;
		M.HungerHours = 18; M.ThirstHours = 11; M.SleepFrom = 23; M.SleepTo = 4; M.MiddayRest = 0.8f;
		M.LikeCover = 0.8f; M.HeatLimitC = 25;
		M.MaxSlope = 1.0f; M.WadeM = 0.65f; M.TrailLike = 0.35f; M.ForestCost = 0.3f;
		M.Smell = 0.45f; M.Hearing = 1.4f; M.LowHearing = 1.f; M.SightM = 330; M.StillSight = 0.7f; M.NightSight = 0.6f; M.FovDeg = 220;
		M.Boldness = 0.45f; M.Caution = 0.6f; M.Curiosity = 0.8f; M.FlightM = 38; M.FightM = 9; M.Nervous = 0.15f; M.CalmSec = 90; M.FleeM = 200; M.DangerHours = 5; M.ShotCuriosity = 0.35f;
		M.Haunts = { { P::OldForest, 0, 24, 0.7f }, { P::OldForest, 4, 9, 0.4f }, { P::OldForest, 17, 22, 0.4f }, { P::River, 17, 21, 0.25f } };
		break;
	case EDinoSpecies::Pachycephalosaurus:
		M.LengthM = 4.5f; M.HipM = 1.499f; M.EyeM = 1.72f; M.EyeHighM = 2.1f; M.MassMinKg = 370; M.MassMaxKg = 450; M.RadiusM = 0.6f; M.ReachM = 1.8f;
		M.WalkMS = 1.1f; M.BriskMS = 1.9f; M.TrotMS = 3.8f; M.RunMS = 9.5f; M.AccelMS2 = 4.f; M.TurnDeg = 120; M.RunTurnDeg = 70; M.SprintSec = 35;
		M.GroupMin = 2; M.GroupMax = 5; M.Groups = 2; M.YoungShare = 0.2f; M.SpacingM = 5;
		M.HungerHours = 5; M.ThirstHours = 13; M.SleepFrom = 21; M.SleepTo = 4.5f; M.MiddayRest = 0.7f;
		M.EatGrass = 0.4f; M.EatShrub = 1.f; M.EatLeaves = 0.3f; M.LikeCover = 0.3f; M.LikeHigh = 0.8f; M.HeatLimitC = 24;
		M.MaxSlope = 1.0f; M.WadeM = 0.6f; M.TrailLike = 0.4f; M.ForestCost = 0.6f;
		M.Smell = 0.32f; M.Hearing = 1.3f; M.LowHearing = 1.f; M.SightM = 270; M.StillSight = 0.16f; M.NightSight = 0.22f; M.FovDeg = 250;
		M.Boldness = 0.5f; M.Caution = 0.55f; M.Curiosity = 0.6f; M.FlightM = 85; M.FightM = 7; M.Nervous = 0.35f; M.CalmSec = 45; M.FleeM = 150; M.DangerHours = 6;
		M.Haunts = { { P::AspenSlope, 0, 24, 0.7f }, { P::AspenSlope, 6, 9, 0.5f }, { P::AspenSlope, 16, 19, 0.5f } };
		break;
	case EDinoSpecies::Ankylosaurus:
		M.LengthM = 7.15f; M.HipM = 1.55f; M.EyeM = 1.31f; M.EyeHighM = 1.4f; M.MassMinKg = 4800; M.MassMaxKg = 8000; M.RadiusM = 1.4f; M.ReachM = 4.2f;
		M.WalkMS = 0.8f; M.BriskMS = 1.35f; M.TrotMS = 2.1f; M.RunMS = 3.f; M.AccelMS2 = 1.3f; M.TurnDeg = 48; M.RunTurnDeg = 25; M.SprintSec = 30;
		M.GroupMin = 1; M.GroupMax = 1; M.Groups = 2; M.SpacingM = 14;
		M.HungerHours = 5; M.ThirstHours = 14; M.SleepFrom = 19; M.SleepTo = 6; M.MiddayRest = 0.25f;
		M.EatGrass = 0.3f; M.EatShrub = 1.f; M.LikeCover = 0.6f; M.LikeHigh = 0.2f; M.HeatLimitC = 23;
		M.MaxSlope = 0.55f; M.WadeM = 0.9f; M.TrailLike = 0.5f; M.ForestCost = 1.5f;
		M.Smell = 0.95f; M.Hearing = 0.7f; M.LowHearing = 1.2f; M.SightM = 45; M.StillSight = 0.3f; M.NightSight = 0.2f; M.FovDeg = 220;
		M.Boldness = 0.6f; M.Caution = 0.45f; M.Curiosity = 0.25f; M.FlightM = 45; M.FightM = 14; M.Nervous = 0.1f; M.CalmSec = 50; M.FleeM = 90; M.DangerHours = 5;
		M.Haunts = { { P::OldForest, 0, 24, 0.55f }, { P::AspenSlope, 8, 17, 0.5f }, { P::OldForest, 8, 17, 0.3f } };
		break;
	default: // Gallimimus
		M.LengthM = 6.f; M.HipM = 1.9f; M.EyeM = 2.5f; M.EyeHighM = 3.1f; M.MassMinKg = 400; M.MassMaxKg = 490; M.RadiusM = 0.55f; M.ReachM = 1.5f;
		M.WalkMS = 1.3f; M.BriskMS = 2.4f; M.TrotMS = 5.5f; M.RunMS = 14.f; M.AccelMS2 = 5.f; M.TurnDeg = 130; M.RunTurnDeg = 48; M.SprintSec = 60;
		M.GroupMin = 6; M.GroupMax = 15; M.Groups = 2; M.YoungShare = 0.25f; M.SpacingM = 4.5f;
		M.HungerHours = 4; M.ThirstHours = 10; M.SleepFrom = 20.5f; M.SleepTo = 5; M.MiddayRest = 0.3f;
		M.EatGrass = 1.f; M.EatShrub = 0.2f; M.LikeCover = -0.8f; M.HeatLimitC = 27;
		M.MaxSlope = 0.6f; M.WadeM = 0.7f; M.TrailLike = 0.3f; M.ForestCost = 1.8f;
		M.Smell = 0.18f; M.Hearing = 1.2f; M.LowHearing = 1.f; M.SightM = 430; M.StillSight = 0.32f; M.NightSight = 0.2f; M.FovDeg = 330;
		M.Boldness = 0.3f; M.Caution = 0.7f; M.Curiosity = 0.5f; M.FlightM = 82; M.FightM = 0; M.Nervous = 0.6f; M.CalmSec = 38; M.FleeM = 340; M.DangerHours = 7;
		M.Haunts = { { P::Meadow, 7, 18, 0.9f }, { P::River, 9, 18, 0.6f }, { P::Meadow, 18, 7, 0.6f }, { P::Lake, 10, 16, 0.25f } };
		break;
	}
	return M;
}

bool FDinoSpeciesMind::LoadJson(const FString& File)
{
	FString Text;
	TSharedPtr<FJsonObject> J;
	if (!FFileHelper::LoadFileToString(Text, *File)) return false;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J)
	{
		UE_LOG(LogDino, Error, TEXT("Broken %s"), *File);
		return false;
	}
	double V;
#define DINO_X(Name, Def) if (J->TryGetNumberField(TEXT(#Name), V)) Name = (float)V;
	DINO_SPECIES_FIELDS(DINO_X)
#undef DINO_X
	const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
	if (J->TryGetArrayField(TEXT("Haunts"), Arr))
	{
		Haunts.Reset();
		for (const TSharedPtr<FJsonValue>& E : *Arr)
		{
			const TSharedPtr<FJsonObject> O = E->AsObject();
			FDinoHaunt H;
			if (!O || !Dino::Parse(O->GetStringField(TEXT("Place")), H.Place)) { UE_LOG(LogDino, Error, TEXT("Bad haunt in %s"), *File); continue; }
			H.From = (float)O->GetNumberField(TEXT("From"));
			H.To = (float)O->GetNumberField(TEXT("To"));
			H.Weight = (float)O->GetNumberField(TEXT("Weight"));
			Haunts.Add(H);
		}
	}
	return true;
}

bool FDinoSpeciesMind::SaveAll(const FString& Dir)
{
	bool bOk = true;
	for (int32 i = 0; i < Dino::NumSpecies; ++i)
	{
		const FDinoSpeciesMind M = Defaults((EDinoSpecies)i);
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		auto Num = [&](const TCHAR* Name, float V) { J->SetField(Name, MakeShared<FJsonValueNumberString>(FString::SanitizeFloat(V))); };
#define DINO_X(Name, Def) Num(TEXT(#Name), M.Name);
		DINO_SPECIES_FIELDS(DINO_X)
#undef DINO_X
		TArray<TSharedPtr<FJsonValue>> Arr;
		for (const FDinoHaunt& H : M.Haunts)
		{
			TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
			O->SetStringField(TEXT("Place"), Dino::ToString(H.Place));
			O->SetNumberField(TEXT("From"), H.From);
			O->SetNumberField(TEXT("To"), H.To);
			O->SetField(TEXT("Weight"), MakeShared<FJsonValueNumberString>(FString::SanitizeFloat(H.Weight)));
			Arr.Add(MakeShared<FJsonValueObject>(O));
		}
		J->SetArrayField(TEXT("Haunts"), Arr);
		FString Out;
		FJsonSerializer::Serialize(J, TJsonWriterFactory<>::Create(&Out));
		bOk &= FFileHelper::SaveStringToFile(Out, *(Dir / FString::Printf(TEXT("%s_mind.json"), Dino::ToString((EDinoSpecies)i))), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	}
	return bOk;
}

const FDinoSpeciesMind& FDinoSpeciesMind::Get(EDinoSpecies Species)
{
	static const TArray<FDinoSpeciesMind> All = []()
	{
		TArray<FDinoSpeciesMind> A;
		for (int32 i = 0; i < Dino::NumSpecies; ++i)
		{
			FDinoSpeciesMind M = Defaults((EDinoSpecies)i);
			M.LoadJson(FPaths::ProjectContentDir() / TEXT("DinoData") / FString::Printf(TEXT("%s_mind.json"), Dino::ToString((EDinoSpecies)i)));
			A.Add(MoveTemp(M));
		}
		return A;
	}();
	return All[FMath::Clamp((int32)Species, 0, Dino::NumSpecies - 1)];
}
