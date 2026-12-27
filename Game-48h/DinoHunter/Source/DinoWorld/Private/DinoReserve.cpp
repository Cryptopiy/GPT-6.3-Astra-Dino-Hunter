#include "DinoReserve.h"
#include "DinoTypes.h"
#include "DinoSky.h"
#include "DinoWater.h"
#include "DinoScatter.h"
#include "DinoFar.h"
#include "DinoWorldMap.h"
#include "DinoFxTest.h"
#include "Engine/World.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

void UDinoReserveSubsystem::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	const FString Map = W.GetMapName();
	const TCHAR* Cmd = FCommandLine::Get();
	// "Reserve" is the game map; development maps may ask for the parts with -Reserve.
	if (!Map.Contains(TEXT("Reserve")) && !FParse::Param(Cmd, TEXT("Reserve"))) return;
	FDinoWorldMap::Get();
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	if (!FParse::Param(Cmd, TEXT("NoSky"))) Sky = W.SpawnActor<ADinoSky>(P);
	if (!FParse::Param(Cmd, TEXT("NoWater"))) Water = W.SpawnActor<ADinoWater>(P);
	if (!FParse::Param(Cmd, TEXT("NoFar"))) Far = W.SpawnActor<ADinoFar>(P);
	if (!FParse::Param(Cmd, TEXT("NoScatter"))) Scatter = W.SpawnActor<ADinoScatter>(P);
	if (FParse::Param(Cmd, TEXT("TestFx")))
	{
		const FVector C = FDinoWorldMap::Get().PlaceCenter(EDinoPlace::River);
		W.SpawnActor<ADinoFxTest>(ADinoFxTest::StaticClass(), FTransform(FRotator(0, 18, 0), C + FVector(900, 300, 0)), P);
	}
	UE_LOG(LogDino, Display, TEXT("Reserve parts: sky %d water %d far %d scatter %d"), Sky != nullptr, Water != nullptr, Far != nullptr, Scatter != nullptr);
}
