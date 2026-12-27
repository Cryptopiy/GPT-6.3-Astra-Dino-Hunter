// Small shared helpers of the game module: animals as the hunter and the cameras see them, Russian words, files, smooth noise.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "DinoBullet.h"

class ADinoAnimal;
struct FDinoShotRecord;

namespace DinoGame
{
	/** Typical adult size, used for framing, notes and keeping the hunter out of the body. */
	struct FBody { float LengthCm, HipCm, WidthCm, PrintCm; };
	DINOHUNTER_API const FBody& Body(EDinoSpecies S);

	/** Animals of the population; test stand-ins placed as plain actors are found too. */
	DINOHUNTER_API void Animals(const UWorld* W, TArray<ADinoAnimal*>& Out);
	DINOHUNTER_API ADinoAnimal* Nearest(const UWorld* W, const FVector& Pos, EDinoSpecies S = EDinoSpecies::None, bool bAliveOnly = true);
	DINOHUNTER_API float Length(const ADinoAnimal* A);
	DINOHUNTER_API float HipHeight(const ADinoAnimal* A);
	DINOHUNTER_API FVector Forward(const ADinoAnimal* A);
	DINOHUNTER_API FVector Feet(const ADinoAnimal* A);
	DINOHUNTER_API FVector Center(const ADinoAnimal* A);
	/** Where a hunter would aim: behind the shoulder, lower half of the chest. */
	DINOHUNTER_API FVector Chest(const ADinoAnimal* A);
	DINOHUNTER_API FVector Head(const ADinoAnimal* A);

	/** One shot by its number, from the ballistics (or from the test rifle). */
	DINOHUNTER_API const FDinoShotRecord* Shot(const UObject* World, uint32 Id);

	DINOHUNTER_API FString NameRu(EDinoSpecies S);
	DINOHUNTER_API FString NameRu(EDinoPlace S);
	DINOHUNTER_API FString NameRu(EDinoWeather S);
	DINOHUNTER_API FString NameRu(EDinoSeason S);
	DINOHUNTER_API FString NameRu(EDinoHitZone S);
	/** "к озеру", "вниз по долине": directions as a hunter in this valley would say them. */
	DINOHUNTER_API FString HeadingRu(float YawDeg);
	DINOHUNTER_API FString ClockText(float Hour);
	/** Inside a sentence: the engine lowers Latin letters only. */
	DINOHUNTER_API FString Lower(FString S);

	/** Root of the game folder (or of the packaged game); relative files of the command line start there. */
	DINOHUNTER_API FString Root();
	DINOHUNTER_API FString FindFile(const FString& Name, const TCHAR* DataSubDir);

	/** Smooth noise -1..1, different for every Channel. */
	DINOHUNTER_API float Noise(double T, int32 Channel);
	inline float MinJerk(float T) { T = FMath::Clamp(T, 0.f, 1.f); return T * T * T * (10.f + T * (-15.f + 6.f * T)); }
	inline float Gauss(FRandomStream& R) { return FMath::Sqrt(-2.f * FMath::Loge(FMath::Max(1e-6f, R.FRand()))) * FMath::Cos(UE_TWO_PI * R.FRand()); }
	/** Height the game stands on when there is no world data (flat test maps): 0. */
	DINOHUNTER_API float Ground(double X, double Y);
}
