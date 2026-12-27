#pragma once
#include "CoreMinimal.h"
#include "DinoSceneParams.generated.h"

/** Scene conditions given on the command line (TASK.md, section 5). Docs: Docs/CAPTURE.md.
 *      const FDinoSceneParams& P = FDinoSceneParams::Get();
 *      if (P.Has(TEXT("Hour"))) Clock->SetHour(P.Hour);
 *  Get() is ready before the first world exists. Names on the command line are case-insensitive, a wrong value is reported in the
 *  log with the list of valid ones and the default stays. */

UENUM(BlueprintType) enum class EDinoScene    : uint8 { None, Hunt, World, Showcase, Camp, Timelapse };
/** 0..6 are the animals (usable as an array index), Rifle only for -Scene=Showcase. */
UENUM(BlueprintType) enum class EDinoSpecies  : uint8 { Triceratops, Parasaurolophus, TRex, Deinonychus, Pachycephalosaurus, Ankylosaurus, Gallimimus, Rifle, None };
UENUM(BlueprintType) enum class EDinoPlace    : uint8 { Lake, River, OldForest, AspenSlope, Meadow, Camp, None, Stream, Ledges };
UENUM(BlueprintType) enum class EDinoWeather  : uint8 { Clear, Fog, Rain, Storm, Snow };
UENUM(BlueprintType) enum class EDinoSeason   : uint8 { Spring, Summer, Autumn, Winter };
UENUM(BlueprintType) enum class EDinoCamera   : uint8 { Player, Free, Follow, Orbit, Scope, Bullet };
UENUM(BlueprintType) enum class EDinoAutoPlay : uint8 { None, Walk, Stalk, Hunt, Shoot, Reload };

inline constexpr int32 DinoNumAnimals = 7;

DINOHUNTER_API const TCHAR* LexToString(EDinoScene V);
DINOHUNTER_API const TCHAR* LexToString(EDinoSpecies V);
DINOHUNTER_API const TCHAR* LexToString(EDinoPlace V);
DINOHUNTER_API const TCHAR* LexToString(EDinoWeather V);
DINOHUNTER_API const TCHAR* LexToString(EDinoSeason V);
DINOHUNTER_API const TCHAR* LexToString(EDinoCamera V);
DINOHUNTER_API const TCHAR* LexToString(EDinoAutoPlay V);

struct DINOHUNTER_API FDinoSceneParams
{
	// What to stage. Scene == None: a normal game started by a person.
	EDinoScene    Scene    = EDinoScene::None;
	EDinoSpecies  Species  = EDinoSpecies::None;
	int32         Count    = 0;          // 0 = natural number for the species
	float         Distance = 60.f;       // metres from the player / camera to the animal
	EDinoPlace    Place    = EDinoPlace::None;
	float         Hour     = 8.f;        // 0..24, -Hour=22 or -Hour=5.5 or -Hour=5:30
	EDinoWeather  Weather  = EDinoWeather::Clear;
	EDinoSeason   Season   = EDinoSeason::Summer;
	int32         Seed     = 0;          // 0 = random; with -Record the same seed gives the same clip
	EDinoCamera   Camera   = EDinoCamera::Player;
	EDinoAutoPlay AutoPlay = EDinoAutoPlay::None;
	bool          bHUD     = true;

	// Recording and pictures
	FString Record;                      // absolute path of the .mp4, empty = not recording
	FString Shot;                        // absolute path of the .png, empty = no picture
	float   ShotEvery = 0.f;             // seconds between pictures of a series, 0 = a single picture
	float   Seconds   = 0.f;             // length of the clip / series, 0 = default (10 s for -Record)
	float   Warmup    = 3.f;             // game seconds before the first recorded frame
	FIntPoint Res     = FIntPoint(2560, 1440);
	int32   FPS       = 60;
	FString CamPath;                     // absolute path of the json for -Camera=Free

	/** Was the parameter given on the command line with a valid value? */
	bool Has(const TCHAR* Name) const { return Given.Contains(FName(Name)); }
	bool IsCapturing() const { return !Record.IsEmpty() || !Shot.IsEmpty(); }
	FString ToString() const;

	static const FDinoSceneParams& Get();
	/** Parses any command line (tests). Relative paths are taken from the folder of the exe (packaged) or the project folder. */
	static FDinoSceneParams Parse(const TCHAR* CommandLine);

	TSet<FName> Given;
	TArray<FString> Problems;            // what was wrong with the command line, also printed to the log
};
