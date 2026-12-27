// Shared vocabulary of the game: species, places, weather, seasons, surfaces.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.generated.h"

DINOCORE_API DECLARE_LOG_CATEGORY_EXTERN(LogDino, Log, All);

UENUM(BlueprintType)
enum class EDinoSpecies : uint8
{
	Triceratops, Parasaurolophus, TRex, Deinonychus, Pachycephalosaurus, Ankylosaurus, Gallimimus,
	Count UMETA(Hidden), None = 255 UMETA(Hidden)
};

UENUM(BlueprintType)
enum class EDinoPlace : uint8 { Lake, River, OldForest, AspenSlope, Meadow, Camp, Count UMETA(Hidden), None = 255 UMETA(Hidden) };

UENUM(BlueprintType)
enum class EDinoWeather : uint8 { Clear, Fog, Rain, Storm, Snow, Count UMETA(Hidden), None = 255 UMETA(Hidden) };

UENUM(BlueprintType)
enum class EDinoSeason : uint8 { Spring, Summer, Autumn, Winter, Count UMETA(Hidden), None = 255 UMETA(Hidden) };

/** What a foot, a bullet or a falling body touches. Values are stored in the world data files: do not reorder. */
UENUM(BlueprintType)
enum class EDinoSurface : uint8
{
	ForestFloor, Mud, Grass, Gravel, Rock, Moss, Sand, Snow, Wood, ShallowWater, DeepWater, Ice, Flesh, Bone,
	Count UMETA(Hidden)
};

namespace Dino
{
	DINOCORE_API const TCHAR* ToString(EDinoSpecies V);
	DINOCORE_API const TCHAR* ToString(EDinoPlace V);
	DINOCORE_API const TCHAR* ToString(EDinoWeather V);
	DINOCORE_API const TCHAR* ToString(EDinoSeason V);
	DINOCORE_API const TCHAR* ToString(EDinoSurface V);

	DINOCORE_API bool Parse(const FString& S, EDinoSpecies& Out);
	DINOCORE_API bool Parse(const FString& S, EDinoPlace& Out);
	DINOCORE_API bool Parse(const FString& S, EDinoWeather& Out);
	DINOCORE_API bool Parse(const FString& S, EDinoSeason& Out);

	inline constexpr int32 NumSpecies = (int32)EDinoSpecies::Count;
	inline constexpr int32 NumPlaces = (int32)EDinoPlace::Count;
	inline constexpr int32 NumSeasons = (int32)EDinoSeason::Count;
}
