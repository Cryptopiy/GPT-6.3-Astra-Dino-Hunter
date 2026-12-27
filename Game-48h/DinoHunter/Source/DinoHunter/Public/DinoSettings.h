// Player's own settings, kept in GameUserSettings.ini. Command-line scenes never save them.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameUserSettings.h"
#include "DinoSettings.generated.h"

UCLASS(config = GameUserSettings, configdonotcheckdefaults)
class DINOHUNTER_API UDinoGameSettings : public UGameUserSettings
{
	GENERATED_BODY()
public:
	static UDinoGameSettings* Get();

	UPROPERTY(config) float MouseSensitivity = 1.f;      // 0.2..3
	UPROPERTY(config) bool bInvertMouse = false;
	UPROPERTY(config) float FieldOfView = 80.f;          // horizontal, 65..100
	UPROPERTY(config) int32 QualityLevel = 2;            // 0 low, 1 medium, 2 high, 3 epic
	UPROPERTY(config) float RenderScale = 72.f;          // percent, 50..100
	UPROPERTY(config) float Volume = 0.9f;
	UPROPERTY(config) bool bBulletCamera = true;
	UPROPERTY(config) bool bHints = true;

	virtual void SetToDefaults() override;
	/** Pushes everything to the engine. */
	void Push(bool bGraphics);
	/** Saves unless this start is a command-line scene. */
	void Store();
};
