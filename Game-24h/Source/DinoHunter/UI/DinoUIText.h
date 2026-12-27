#pragma once
#include "CoreMinimal.h"
#include "Core/DinoTypes.h"

/** Texts of Content/Data/strings.json and everything that has to be put into words. */
struct FDinoText
{
	static FString Get(const TCHAR* Key);
	static FString Get(const FString& Key) { return Get(*Key); }
	static FString Fmt(const TCHAR* Key, std::initializer_list<FString> Args);
	static void SetEnglish(bool b);
	static bool IsEnglish();
	static void Reload();

	static FString Number(float V, int32 Decimals = 0);            // 7 240 / 8,6 in Russian, 7,240 / 8.6 in English
	static FString Weight(float Kg);
	static FString Clock(float Hour);                              // 17:20
	static const TCHAR* SpeciesKey(EDinoSpecies S);
	static FString Species(EDinoSpecies S);
	static FString Animal(const FDinoTrophy& T);                   // "самец, старый, редкий окрас"
	static FString Season(float Season);
	static FString Place(const FVector& Location);
	static FString Compass(float YawDeg);                          // "на северо-запад"
	static FString Ago(double Seconds);                            // game time: "12 минут"
	static FString Reason(const FDinoTrophy& T);                   // why the trophy got its score
	static FString Grade(float Score);
	static FString Upper(const FString& S);                        // first letter
	static FString Lower(const FString& S);
	static float ModelLength(EDinoSpecies S);                      // metres of the adult model
};
