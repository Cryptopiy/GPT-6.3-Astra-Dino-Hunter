#include "DinoSettings.h"
#include "DinoLaunchParams.h"
#include "Engine/Engine.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

UDinoGameSettings* UDinoGameSettings::Get()
{
	UDinoGameSettings* S = GEngine ? Cast<UDinoGameSettings>(GEngine->GetGameUserSettings()) : nullptr;
	return S ? S : GetMutableDefault<UDinoGameSettings>();
}

void UDinoGameSettings::SetToDefaults()
{
	Super::SetToDefaults();
	MouseSensitivity = 1.f;
	bInvertMouse = false;
	FieldOfView = 80.f;
	QualityLevel = 2;
	RenderScale = 72.f;
	Volume = 0.9f;
	bBulletCamera = bHints = true;
	SetFullscreenMode(EWindowMode::WindowedFullscreen);
	SetVSyncEnabled(false);
	SetFrameRateLimit(0.f);
}

void UDinoGameSettings::Push(bool bGraphics)
{
	FApp::SetVolumeMultiplier(FMath::Clamp(Volume, 0.f, 1.f));
	// Scenes from the command line are filmed: they keep the full quality of the config files.
	// -PlayerQuality measures a scene with the settings of the player.
	if (!FDinoLaunchParams::Get().IsCaptureRun() ? !bGraphics : !FParse::Param(FCommandLine::Get(), TEXT("PlayerQuality"))) return;
	SetOverallScalabilityLevel(FMath::Clamp(QualityLevel, 0, 3));
	SetResolutionScaleValueEx(FMath::Clamp(RenderScale, 50.f, 100.f));
	ApplySettings(true);
}

void UDinoGameSettings::Store()
{
	if (!FDinoLaunchParams::Get().IsCaptureRun()) SaveSettings();
}
