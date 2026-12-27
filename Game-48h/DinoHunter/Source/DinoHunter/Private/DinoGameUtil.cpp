#include "DinoGameUtil.h"
#include "DinoLanguage.h"
#include "DinoAnimal.h"
#include "DinoBallistics.h"
#include "DinoStandIn.h"
#include "UObject/UObjectIterator.h"
#include "DinoPopulation.h"
#include "DinoWorldMap.h"
#include "EngineUtils.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

namespace DinoGame
{
	const FBody& Body(EDinoSpecies S)
	{
		static const FBody T[] = {
			{ 850.f, 230.f, 210.f, 55.f },   // Triceratops
			{ 860.f, 240.f, 160.f, 48.f },   // Parasaurolophus
			{ 1250.f, 380.f, 210.f, 78.f },  // TRex
			{ 340.f, 87.f, 45.f, 17.f },     // Deinonychus
			{ 450.f, 150.f, 80.f, 25.f },    // Pachycephalosaurus
			{ 700.f, 155.f, 240.f, 38.f },   // Ankylosaurus
			{ 600.f, 190.f, 75.f, 28.f },    // Gallimimus
		};
		static const FBody D = { 500.f, 180.f, 100.f, 30.f };
		return (int32)S < Dino::NumSpecies ? T[(int32)S] : D;
	}

	void Animals(const UWorld* W, TArray<ADinoAnimal*>& Out)
	{
		Out.Reset();
		if (!W) return;
		if (const UDinoPopulationSubsystem* P = W->GetSubsystem<UDinoPopulationSubsystem>())
		{
			for (ADinoAnimal* A : P->Animals()) if (IsValid(A)) Out.Add(A);
		}
		if (!Out.Num()) for (TActorIterator<ADinoAnimal> It(W); It; ++It) Out.Add(*It);
	}

	ADinoAnimal* Nearest(const UWorld* W, const FVector& Pos, EDinoSpecies S, bool bAliveOnly)
	{
		TArray<ADinoAnimal*> L;
		Animals(W, L);
		ADinoAnimal* Best = nullptr;
		double D = UE_BIG_NUMBER;
		for (ADinoAnimal* A : L)
		{
			if ((S != EDinoSpecies::None && A->Species != S) || (bAliveOnly && A->IsDead())) continue;
			const double X = FVector::DistSquared(Feet(A), Pos);
			if (X < D) { D = X; Best = A; }
		}
		return Best;
	}

	float Length(const ADinoAnimal* A) { return Body(A->Species).LengthCm * FMath::Max(0.1f, A->Traits.Scale); }
	float HipHeight(const ADinoAnimal* A) { return Body(A->Species).HipCm * FMath::Max(0.1f, A->Traits.Scale); }
	FVector Feet(const ADinoAnimal* A) { return A->Motion().Pos.IsNearlyZero() ? A->GetActorLocation() : A->Motion().Pos; }
	FVector Forward(const ADinoAnimal* A) { return FRotator(0.f, A->Motion().Pos.IsNearlyZero() ? A->GetActorRotation().Yaw : A->Motion().YawDeg, 0.f).Vector(); }

	FVector Center(const ADinoAnimal* A)
	{
		const FBox B = A->BulletBounds();
		if (B.IsValid && B.GetExtent().GetMax() > 10.0) return B.GetCenter();
		return Feet(A) + FVector(0, 0, HipHeight(A) * 0.8f);
	}

	FVector Chest(const ADinoAnimal* A)
	{
		const float L = Length(A), H = HipHeight(A);
		// Lowered bodies have a folded spine and an extended tail. The
		// centre of their bounds often lies behind the hips.
		if (A->Motion().bDown) return A->BonePos(TEXT("chest"));
		return Feet(A) + Forward(A) * L * 0.19f + FVector(0, 0, H * 0.72f);
	}

	FVector Head(const ADinoAnimal* A)
	{
		if (!A->Motion().HeadPos.IsNearlyZero()) return A->Motion().HeadPos;
		return Feet(A) + Forward(A) * Length(A) * 0.42f + FVector(0, 0, HipHeight(A) * 1.1f);
	}

	const FDinoShotRecord* Shot(const UObject* C, uint32 Id)
	{
		if (DinoStandIn::RifleActive())
		{
			for (TObjectIterator<UDinoStandInRifle> It; It; ++It) if (It->GetWorld() == C->GetWorld() && It->Shots.IsValidIndex((int32)Id - 1)) return &It->Shots[Id - 1];
		}
		const UDinoBallisticsSubsystem* B = UDinoBallisticsSubsystem::Get(C);
		return B ? B->Find(Id) : nullptr;
	}

	FString NameRu(EDinoSpecies S)
	{
		static const TCHAR* N[] = { DINO_LABEL(TEXT("Трицератопс"), TEXT("Triceratops")), DINO_LABEL(TEXT("Паразауролоф"), TEXT("Parasaurolophus")), DINO_LABEL(TEXT("Тираннозавр"), TEXT("Tyrannosaurus")), DINO_LABEL(TEXT("Дейноних"), TEXT("Deinonychus")), DINO_LABEL(TEXT("Пахицефалозавр"), TEXT("Pachycephalosaurus")), DINO_LABEL(TEXT("Анкилозавр"), TEXT("Ankylosaurus")), DINO_LABEL(TEXT("Галлимим"), TEXT("Gallimimus")) };
		return (int32)S < Dino::NumSpecies ? N[(int32)S] : DINO_LABEL(TEXT("Человек"), TEXT("Human"));
	}
	FString NameRu(EDinoPlace S)
	{
		static const TCHAR* N[] = { DINO_LABEL(TEXT("Озеро"), TEXT("Lake")), DINO_LABEL(TEXT("Река"), TEXT("River")), DINO_LABEL(TEXT("Старый лес"), TEXT("Old forest")), DINO_LABEL(TEXT("Осиновый склон"), TEXT("Aspen slope")), DINO_LABEL(TEXT("Луг"), TEXT("Meadow")), DINO_LABEL(TEXT("Лагерь"), TEXT("Camp")) };
		return (int32)S < Dino::NumPlaces ? N[(int32)S] : DINO_LABEL(TEXT("Долина"), TEXT("Valley"));
	}
	FString NameRu(EDinoWeather S)
	{
		static const TCHAR* N[] = { DINO_LABEL(TEXT("Ясно"), TEXT("Clear")), DINO_LABEL(TEXT("Туман"), TEXT("Fog")), DINO_LABEL(TEXT("Дождь"), TEXT("Rain")), DINO_LABEL(TEXT("Гроза"), TEXT("Storm")), DINO_LABEL(TEXT("Снег"), TEXT("Snow")) };
		return (int32)S < 5 ? N[(int32)S] : TEXT("");
	}
	FString NameRu(EDinoSeason S)
	{
		static const TCHAR* N[] = { DINO_LABEL(TEXT("Весна"), TEXT("Spring")), DINO_LABEL(TEXT("Лето"), TEXT("Summer")), DINO_LABEL(TEXT("Осень"), TEXT("Autumn")), DINO_LABEL(TEXT("Зима"), TEXT("Winter")) };
		return (int32)S < 4 ? N[(int32)S] : TEXT("");
	}
	FString NameRu(EDinoHitZone S)
	{
		static const TCHAR* N[] = { TEXT(""), DINO_LABEL(TEXT("мышцы"), TEXT("muscle")), DINO_LABEL(TEXT("мозг"), TEXT("brain")), DINO_LABEL(TEXT("сердце"), TEXT("heart")), DINO_LABEL(TEXT("лёгкие"), TEXT("lungs")), DINO_LABEL(TEXT("позвоночник"), TEXT("spine")), DINO_LABEL(TEXT("нога"), TEXT("leg")), DINO_LABEL(TEXT("брюхо"), TEXT("belly")), DINO_LABEL(TEXT("шея"), TEXT("neck")), DINO_LABEL(TEXT("хвост"), TEXT("tail")), DINO_LABEL(TEXT("броня"), TEXT("armour")), DINO_LABEL(TEXT("рог"), TEXT("horn")), DINO_LABEL(TEXT("голова"), TEXT("head")) };
		return (int32)S < UE_ARRAY_COUNT(N) ? N[(int32)S] : TEXT("");
	}

	FString HeadingRu(float Yaw)
	{
		Yaw = FRotator::NormalizeAxis(Yaw);
		const float A = FMath::Abs(Yaw);
		if (A < 45.f) return DINO_LABEL(TEXT("к озеру"), TEXT("towards the lake"));
		if (A > 135.f) return DINO_LABEL(TEXT("вниз по долине"), TEXT("down the valley"));
		return Yaw > 0.f ? DINO_LABEL(TEXT("к осиновым склонам"), TEXT("towards the aspen slopes")) : DINO_LABEL(TEXT("в старый лес"), TEXT("into the old forest"));
	}

	FString Lower(FString S)
	{
		for (TCHAR& C : S) C = C >= 0x410 && C <= 0x42F ? TCHAR(C + 32) : C == 0x401 ? TCHAR(0x451) : FChar::ToLower(C);
		return S;
	}

	FString ClockText(float Hour)
	{
		const int32 M = FMath::RoundToInt(FMath::Fmod(Hour + 24.f, 24.f) * 60.f) % 1440;
		return FString::Printf(TEXT("%02d:%02d"), M / 60, M % 60);
	}

	FString Root()
	{
		FString R;
		if (FParse::Value(FCommandLine::Get(), TEXT("-GameRoot="), R, false) && !R.IsEmpty()) return R;
#if WITH_EDITOR
		return FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT(".."));
#else
		return FPaths::ConvertRelativePathToFull(FPaths::RootDir());
#endif
	}

	FString FindFile(const FString& Name, const TCHAR* Sub)
	{
		TArray<FString> Try;
		if (!FPaths::IsRelative(Name)) Try.Add(Name);
		else
		{
			Try.Add(Root() / Name);
			Try.Add(FPaths::ProjectContentDir() / TEXT("DinoData") / Sub / Name);
			Try.Add(FPaths::ProjectContentDir() / TEXT("DinoData") / Sub / (Name + TEXT(".json")));
		}
		for (const FString& F : Try) if (IFileManager::Get().FileExists(*F)) return F;
		return FString();
	}

	float Noise(double T, int32 C) { return FMath::Clamp(1.5f * FMath::PerlinNoise1D((float)FMath::Fmod(T + C * 37.137, 4096.0)), -1.f, 1.f); }

	float Ground(double X, double Y) { const FDinoWorldMap& M = FDinoWorldMap::Get(); return M.IsLoaded() ? M.Height(X, Y) : 0.f; }
}
