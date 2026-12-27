#include "DinoLaunchParams.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

namespace
{
	template <typename E>
	void ReadEnum(const TCHAR* Cmd, const TCHAR* Key, E& Out)
	{
		FString V;
		if (FParse::Value(Cmd, Key, V) && !Dino::Parse(V, Out))
		{
			UE_LOG(LogDino, Error, TEXT("Unknown value '%s' for %s"), *V, Key);
		}
	}

	template <typename E>
	void ReadNamed(const TCHAR* Cmd, const TCHAR* Key, E& Out, std::initializer_list<TPair<const TCHAR*, E>> Table)
	{
		FString V;
		if (!FParse::Value(Cmd, Key, V)) return;
		for (const auto& P : Table)
		{
			if (V.Equals(P.Key, ESearchCase::IgnoreCase)) { Out = P.Value; return; }
		}
		UE_LOG(LogDino, Error, TEXT("Unknown value '%s' for %s"), *V, Key);
	}
}

FDinoLaunchParams FDinoLaunchParams::FromString(const TCHAR* Cmd)
{
	FDinoLaunchParams P;
	ReadNamed(Cmd, TEXT("-Scene="), P.Scene, { { TEXT("Hunt"), EDinoScene::Hunt }, { TEXT("World"), EDinoScene::World },
		{ TEXT("Showcase"), EDinoScene::Showcase }, { TEXT("Camp"), EDinoScene::Camp }, { TEXT("Timelapse"), EDinoScene::Timelapse } });
	FString V;
	if (FParse::Value(Cmd, TEXT("-Species="), V))
	{
		if (V.Equals(TEXT("Rifle"), ESearchCase::IgnoreCase)) P.bRifle = true;
		else if (!Dino::Parse(V, P.Species)) UE_LOG(LogDino, Error, TEXT("Unknown -Species=%s"), *V);
	}
	FParse::Value(Cmd, TEXT("-Count="), P.Count);
	FParse::Value(Cmd, TEXT("-Distance="), P.DistanceM);
	ReadEnum(Cmd, TEXT("-Place="), P.Place);
	FParse::Value(Cmd, TEXT("-Hour="), P.Hour);
	ReadEnum(Cmd, TEXT("-Weather="), P.Weather);
	ReadEnum(Cmd, TEXT("-Season="), P.Season);
	P.bSeedGiven = FParse::Value(Cmd, TEXT("-Seed="), P.Seed);
	ReadNamed(Cmd, TEXT("-Camera="), P.Camera, { { TEXT("Player"), EDinoCamera::Player }, { TEXT("Free"), EDinoCamera::Free },
		{ TEXT("Follow"), EDinoCamera::Follow }, { TEXT("Orbit"), EDinoCamera::Orbit }, { TEXT("Scope"), EDinoCamera::Scope }, { TEXT("Bullet"), EDinoCamera::Bullet } });
	FParse::Value(Cmd, TEXT("-CameraPath="), P.CameraPath);
	ReadNamed(Cmd, TEXT("-AutoPlay="), P.AutoPlay, { { TEXT("None"), EDinoAutoPlay::None }, { TEXT("Walk"), EDinoAutoPlay::Walk },
		{ TEXT("Stalk"), EDinoAutoPlay::Stalk }, { TEXT("Hunt"), EDinoAutoPlay::Hunt }, { TEXT("Shoot"), EDinoAutoPlay::Shoot }, { TEXT("Reload"), EDinoAutoPlay::Reload } });
	int32 Hud = 1;
	if (FParse::Value(Cmd, TEXT("-HUD="), Hud)) P.bHUD = Hud != 0;
	if (!FParse::Value(Cmd, TEXT("-ClipSeconds="), P.Seconds)) FParse::Value(Cmd, TEXT("-Seconds="), P.Seconds);
	FParse::Value(Cmd, TEXT("-Record="), P.Record);
	FParse::Value(Cmd, TEXT("-Timelapse="), P.TimelapseMode);
	FParse::Value(Cmd, TEXT("-Shots="), P.Shots);
	FParse::Value(Cmd, TEXT("-Event="), P.EventName);
	return P;
}

const FDinoLaunchParams& FDinoLaunchParams::Get()
{
	static const FDinoLaunchParams P = FromString(FCommandLine::Get());
	return P;
}
