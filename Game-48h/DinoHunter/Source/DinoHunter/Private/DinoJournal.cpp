#include "DinoJournal.h"
#include "DinoLanguage.h"
#include "DinoAnimal.h"
#include "DinoEnv.h"
#include "DinoGameUtil.h"
#include "DinoLaunchParams.h"
#include "DinoWorldMap.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Engine/Texture2D.h"
#include "ImageUtils.h"
#include "Kismet/GameplayStatics.h"

namespace { const TCHAR* SlotName = TEXT("DinoHunter"); }

TFunction<TSharedRef<SWidget>(UDinoJournal&)> UDinoJournal::MakeView;

FString FDinoTrophy::PathText() const
{
	FString R;
	uint8 Prev = 255;
	for (uint8 Z : Zones)
	{
		if (Z == Prev) continue;
		Prev = Z;
		const FString N = DinoGame::NameRu((EDinoHitZone)Z);
		if (N.IsEmpty()) continue;
		R += (R.IsEmpty() ? TEXT("") : TEXT(", ")) + N;
	}
	if (bExited) R += R.IsEmpty() ? DINO_LABEL(TEXT("навылет"), TEXT("exit wound")) : DINO_LABEL(TEXT(", навылет"), TEXT(", exit wound"));
	return R;
}

FString FDinoTrophy::Grade() const
{
	return Score >= 92.f ? DINO_LABEL(TEXT("Алмаз"), TEXT("Diamond")) : Score >= 78.f ? DINO_LABEL(TEXT("Золото"), TEXT("Gold")) : Score >= 60.f ? DINO_LABEL(TEXT("Серебро"), TEXT("Silver")) : DINO_LABEL(TEXT("Бронза"), TEXT("Bronze"));
}

UDinoJournal* UDinoJournal::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<UDinoJournal>() : nullptr;
}

void UDinoJournal::Initialize(FSubsystemCollectionBase& C)
{
	Super::Initialize(C);
	const FDinoLaunchParams& Params = FDinoLaunchParams::Get();
	const FString Folder = FPaths::ProjectContentDir() / TEXT("DinoData/Book");
	if (FApp::CanEverRender() && Params.Shots.IsEmpty() && (Params.bHUD || !Params.IsCaptureRun()))
	{
		TArray<FString> Images;
		IFileManager::Get().FindFiles(Images, *(Folder / TEXT("*.png")), true, false);
		for (const FString& File : Images)
		{
			if (Params.IsCaptureRun() && File == TEXT("loading.png") && !FParse::Param(FCommandLine::Get(),TEXT("LoadSnap"))) continue;
			if (UTexture2D* Tex = FImageUtils::ImportFileAsTexture2D(Folder / File))
				Art.Add(FName(*FPaths::GetBaseFilename(File)), Tex);
			else UE_LOG(LogDino, Warning, TEXT("Cannot load journal illustration %s"), *File);
		}
		UE_LOG(LogDino, Display, TEXT("Fieldbook: %d illustrations from %s"), Art.Num(), *Folder);
	}
	Trophies.SetNum(Dino::NumSpecies);
	for (int32 i = 0; i < Dino::NumSpecies; ++i) Trophies[i].Species = (EDinoSpecies)i;
	// Command-line scenes start with an empty book and never touch the player's save.
	if (!FDinoLaunchParams::Get().IsCaptureRun() && UGameplayStatics::DoesSaveGameExist(SlotName, 0))
	{
		Save = Cast<UDinoSave>(UGameplayStatics::LoadGameFromSlot(SlotName, 0));
	}
	if (!Save) Save = NewObject<UDinoSave>(this);
	for (const FDinoTrophy& T : Save->Trophies) if ((int32)T.Species < Dino::NumSpecies) Trophies[(int32)T.Species] = T;
}

UTexture2D* UDinoJournal::Illustration(FName Name) const
{
	const auto* Found = Art.Find(Name);
	return Found ? Found->Get() : nullptr;
}

int32 UDinoJournal::NumTaken() const
{
	int32 N = 0;
	for (const FDinoTrophy& T : Trophies) N += T.bTaken;
	return N;
}

FDinoTrophy UDinoJournal::Describe(const ADinoAnimal& A, const FDinoKill& K) const
{
	FDinoTrophy T;
	T.Species = A.Species;
	T.bTaken = true;
	T.Count = 1;
	T.WeightKg = A.Traits.MassKg;
	T.LengthM = DinoGame::Length(&A) * 0.01f;
	T.DistanceM = K.Last.DistanceM;
	T.Shots = K.Hits;
	T.TrackedM = (float)FVector::Dist2D(K.FirstHitPos, DinoGame::Feet(&A)) * 0.01f;
	// A clean shot keeps the trophy whole: every further hole costs a little.
	T.Score = FMath::Clamp(A.Traits.TrophyScore - 3.f * FMath::Max(0, K.Hits - 1), 1.f, 100.f);
	T.bMale = A.Traits.bMale;
	T.Age = A.Traits.Age;
	T.ColorVariant = A.Traits.ColorVariant;
	const FDinoEnvState& E = UDinoEnvSubsystem::State(&A);
	T.Day = E.Day;
	T.Hour = E.Hour;
	T.Season = E.Season();
	if (const UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(&A)) T.Weather = Env->CurrentWeather();
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (M.IsLoaded())
	{
		const FVector P = DinoGame::Feet(&A);
		float Best = 0.05f;
		for (int32 i = 0; i < Dino::NumPlaces; ++i)
		{
			const float H = M.Habitat((EDinoPlace)i, P.X, P.Y);
			if (H > Best) { Best = H; T.Place = (EDinoPlace)i; }
		}
	}
	const float L = DinoGame::Length(&A), H = DinoGame::HipHeight(&A) * 1.15f, Wd = DinoGame::Body(A.Species).WidthCm * FMath::Max(0.1f, A.Traits.Scale) * 0.5f;
	const FTransform X(FRotator(0.f, K.LastYawDeg, 0.f), K.LastFeet);
	auto Local = [&](const FVector& P)
	{
		const FVector Q = X.InverseTransformPosition(P);
		return FVector(FMath::Clamp(Q.X / L + 0.5, 0.0, 1.0), FMath::Clamp(Q.Y / Wd, -1.0, 1.0), FMath::Clamp(Q.Z / H, 0.0, 1.3));
	};
	T.Entry = K.Last.bHasProfile ? K.Last.ProfileEntry : Local(K.Last.Entry);
	T.Exit = K.Last.bHasProfile ? K.Last.ProfileExit : Local(K.Last.Exit);
	T.bExited = K.Last.bExited;
	for (EDinoHitZone Z : K.Last.Zones) T.Zones.Add((uint8)Z);
	if (!T.Zones.Num() && K.Last.MainZone != EDinoHitZone::None) T.Zones.Add((uint8)K.Last.MainZone);
	return T;
}

bool UDinoJournal::Add(const FDinoTrophy& In)
{
	FDinoTrophy& T = Trophies[(int32)In.Species];
	const int32 Count = T.Count + 1;
	const bool bBetter = !T.bTaken || In.Score > T.Score;
	if (bBetter) T = In;
	T.Count = Count;
	Write();
	if (bBetter) OnEntry.Broadcast(In.Species);
	return bBetter;
}

void UDinoJournal::Open(int32 P)
{
	if (P >= 0) PageIndex = FMath::Clamp(P, 0, Dino::NumSpecies - 1);
	bOpen = true;
	OnBook.Broadcast();
}

void UDinoJournal::Close()
{
	if (!bOpen) return;
	bOpen = false;
	OnBook.Broadcast();
}

void UDinoJournal::SetPage(int32 P)
{
	P = FMath::Clamp(P, 0, Dino::NumSpecies - 1);
	if (P == PageIndex) return;
	PageIndex = P;
	OnBook.Broadcast();
}

void UDinoJournal::Reset()
{
	for (int32 i = 0; i < Dino::NumSpecies; ++i) { Trophies[i] = FDinoTrophy(); Trophies[i].Species = (EDinoSpecies)i; }
	Save = NewObject<UDinoSave>(this);
}

void UDinoJournal::Write()
{
	Save->Trophies = Trophies;
	if (const UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this))
	{
		Save->Hour = Env->S.Hour;
		Save->Day = Env->S.Day;
		Save->SeasonPos = Env->S.SeasonPos;
		Save->Weather = Env->CurrentWeather();
	}
	if (FDinoLaunchParams::Get().IsCaptureRun()) return;
	Save->bStarted = true;
	if (!UGameplayStatics::SaveGameToSlot(Save, SlotName, 0)) UE_LOG(LogDino, Error, TEXT("Cannot save the game"));
}
