#include "DinoTypes.h"

DEFINE_LOG_CATEGORY(LogDino);

namespace
{
	const TCHAR* SpeciesNames[] = { TEXT("Triceratops"), TEXT("Parasaurolophus"), TEXT("TRex"), TEXT("Deinonychus"),
		TEXT("Pachycephalosaurus"), TEXT("Ankylosaurus"), TEXT("Gallimimus") };
	const TCHAR* PlaceNames[] = { TEXT("Lake"), TEXT("River"), TEXT("OldForest"), TEXT("AspenSlope"), TEXT("Meadow"), TEXT("Camp") };
	const TCHAR* WeatherNames[] = { TEXT("Clear"), TEXT("Fog"), TEXT("Rain"), TEXT("Storm"), TEXT("Snow") };
	const TCHAR* SeasonNames[] = { TEXT("Spring"), TEXT("Summer"), TEXT("Autumn"), TEXT("Winter") };
	const TCHAR* SurfaceNames[] = { TEXT("ForestFloor"), TEXT("Mud"), TEXT("Grass"), TEXT("Gravel"), TEXT("Rock"), TEXT("Moss"), TEXT("Sand"),
		TEXT("Snow"), TEXT("Wood"), TEXT("ShallowWater"), TEXT("DeepWater"), TEXT("Ice"), TEXT("Flesh"), TEXT("Bone") };

	template <typename E, int32 N>
	const TCHAR* Name(const TCHAR* (&Table)[N], E V) { return (int32)V < N ? Table[(int32)V] : TEXT("None"); }

	template <typename E, int32 N>
	bool ParseIn(const TCHAR* (&Table)[N], const FString& S, E& Out)
	{
		for (int32 i = 0; i < N; ++i)
		{
			if (S.Equals(Table[i], ESearchCase::IgnoreCase)) { Out = (E)i; return true; }
		}
		return false;
	}
}

namespace Dino
{
	const TCHAR* ToString(EDinoSpecies V) { return Name(SpeciesNames, V); }
	const TCHAR* ToString(EDinoPlace V) { return Name(PlaceNames, V); }
	const TCHAR* ToString(EDinoWeather V) { return Name(WeatherNames, V); }
	const TCHAR* ToString(EDinoSeason V) { return Name(SeasonNames, V); }
	const TCHAR* ToString(EDinoSurface V) { return Name(SurfaceNames, V); }
	bool Parse(const FString& S, EDinoSpecies& Out) { return ParseIn(SpeciesNames, S, Out); }
	bool Parse(const FString& S, EDinoPlace& Out) { return ParseIn(PlaceNames, S, Out); }
	bool Parse(const FString& S, EDinoWeather& Out) { return ParseIn(WeatherNames, S, Out); }
	bool Parse(const FString& S, EDinoSeason& Out) { return ParseIn(SeasonNames, S, Out); }
}
