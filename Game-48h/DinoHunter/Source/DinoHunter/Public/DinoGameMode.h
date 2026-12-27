#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "DinoGameMode.generated.h"

UCLASS()
class DINOHUNTER_API ADinoGameMode : public AGameModeBase
{
	GENERATED_BODY()
public:
	ADinoGameMode();
	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual AActor* ChoosePlayerStart_Implementation(AController* Player) override;
};
