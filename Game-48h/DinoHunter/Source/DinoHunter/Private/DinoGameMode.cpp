#include "DinoGameMode.h"
#include "DinoHunterCharacter.h"
#include "DinoLaunchParams.h"
#include "DinoPlayerController.h"
#include "GameFramework/PlayerStart.h"
#include "GameFramework/SpectatorPawn.h"
#include "GameFramework/WorldSettings.h"

ADinoGameMode::ADinoGameMode()
{
	DefaultPawnClass = ADinoHunterCharacter::StaticClass();
	PlayerControllerClass = ADinoPlayerController::StaticClass();
}

void ADinoGameMode::InitGame(const FString& MapName, const FString& Options, FString& Error)
{
	Super::InitGame(MapName, Options, Error);
	// Look development (-Shots) needs a world without a hunter.
	if (!FDinoLaunchParams::Get().Shots.IsEmpty())
	{
		DefaultPawnClass = ASpectatorPawn::StaticClass();
		PlayerControllerClass = APlayerController::StaticClass();
	}
}

AActor* ADinoGameMode::ChoosePlayerStart_Implementation(AController* Player)
{
	if (AActor* A = Super::ChoosePlayerStart_Implementation(Player)) return A;
	return GetWorldSettings();
}
