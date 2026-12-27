// Command line of the game. The names are fixed by the task (COMMANDS.md): do not rename.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"

enum class EDinoScene : uint8 { Menu, Hunt, World, Showcase, Camp, Timelapse };
enum class EDinoCamera : uint8 { Player, Free, Follow, Orbit, Scope, Bullet };
enum class EDinoAutoPlay : uint8 { None, Walk, Stalk, Hunt, Shoot, Reload };

struct DINOCORE_API FDinoLaunchParams
{
	EDinoScene Scene = EDinoScene::Menu;      // no -Scene: the normal game with the main menu
	EDinoSpecies Species = EDinoSpecies::None;
	bool bRifle = false;                      // -Species=Rifle
	int32 Count = -1;                         // -1: natural group size
	float DistanceM = -1.f;                   // metres from the player to the nearest animal, -1: natural
	EDinoPlace Place = EDinoPlace::None;
	float Hour = -1.f;
	EDinoWeather Weather = EDinoWeather::None;
	EDinoSeason Season = EDinoSeason::None;
	int32 Seed = 0;
	bool bSeedGiven = false;
	EDinoCamera Camera = EDinoCamera::Player;
	FString CameraPath;                       // -CameraPath=file.json for Camera=Free
	EDinoAutoPlay AutoPlay = EDinoAutoPlay::None;
	bool bHUD = true;
	float Seconds = -1.f;                     // the scene ends and the game exits after this time
	FString Record;                           // -Record=Clips/name
	FString TimelapseMode;                    // -Timelapse=Day | Seasons
	FString Shots;                            // -Shots=file.json : still pictures for look development
	FString EventName;                        // -Event=... : optional start conditions for a described situation

	/** Parsed once from the process command line. */
	static const FDinoLaunchParams& Get();
	static FDinoLaunchParams FromString(const TCHAR* CmdLine);
	bool IsCaptureRun() const { return Scene != EDinoScene::Menu; }
	bool IsRecording() const { return !Record.IsEmpty(); }
};
