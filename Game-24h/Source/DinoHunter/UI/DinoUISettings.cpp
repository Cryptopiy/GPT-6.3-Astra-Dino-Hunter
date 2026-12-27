#include "UI/DinoUISettings.h"
#include "UI/DinoUIText.h"
#include "DinoHunterModule.h"
#include "Capture/DinoSceneParams.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonWriter.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/App.h"
#include "Scalability.h"
#include "HAL/IConsoleManager.h"
#include "Engine/Engine.h"
#include "GameFramework/GameUserSettings.h"
#if __has_include("Hunter/HunterTypes.h")
#include "Hunter/HunterTypes.h"
#define DINO_HAS_HUNTER_CONFIG 1
#else
#define DINO_HAS_HUNTER_CONFIG 0
#endif

static FString OptionsFile() { return FPaths::ProjectSavedDir() / TEXT("dino_options.json"); }
FDinoSettings& FDinoSettings::Get() { static FDinoSettings S; return S; }

void FDinoSettings::Load()
{
	FString J; TSharedPtr<FJsonObject> O;
	if (FFileHelper::LoadFileToString(J, *OptionsFile())) { TSharedRef<TJsonReader<>> R = TJsonReaderFactory<>::Create(J); FJsonSerializer::Deserialize(R, O); }
	if (O)
	{
		double V; bool B;
		if (O->TryGetNumberField(TEXT("quality"), V)) Quality = FMath::Clamp(int32(V), 0, 3);
		if (O->TryGetNumberField(TEXT("scale"), V)) Scale = FMath::Clamp(float(V), 0.4f, 1.f);
		if (O->TryGetNumberField(TEXT("volume"), V)) Volume = FMath::Clamp(float(V), 0.f, 1.f);
		if (O->TryGetNumberField(TEXT("sensitivity"), V)) Sensitivity = FMath::Clamp(float(V), 0.1f, 3.f);
		if (O->TryGetNumberField(TEXT("scope_sensitivity"), V)) ScopeSensitivity = FMath::Clamp(float(V), 0.1f, 3.f);
		if (O->TryGetBoolField(TEXT("fullscreen"), B)) bFullscreen = B;
		if (O->TryGetBoolField(TEXT("invert"), B)) bInvert = B;
		if (O->TryGetBoolField(TEXT("bullet_camera"), B)) bBulletCamera = B;
		if (O->TryGetBoolField(TEXT("hints"), B)) bHints = B;
		if (O->TryGetBoolField(TEXT("ammo"), B)) bAmmo = B;
		if (O->TryGetBoolField(TEXT("english"), B)) bEnglish = B;
	}
	FString L; if (FParse::Value(FCommandLine::Get(), TEXT("-Lang="), L)) bEnglish = L.StartsWith(TEXT("en"), ESearchCase::IgnoreCase);
	FDinoText::SetEnglish(bEnglish);
}
void FDinoSettings::Save() const
{
	if (FDinoSceneParams::Get().IsCapturing()) return;
	TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
	O->SetNumberField(TEXT("quality"), Quality); O->SetNumberField(TEXT("scale"), Scale); O->SetNumberField(TEXT("volume"), Volume); O->SetNumberField(TEXT("sensitivity"), Sensitivity); O->SetNumberField(TEXT("scope_sensitivity"), ScopeSensitivity);
	O->SetBoolField(TEXT("fullscreen"), bFullscreen); O->SetBoolField(TEXT("invert"), bInvert); O->SetBoolField(TEXT("bullet_camera"), bBulletCamera); O->SetBoolField(TEXT("hints"), bHints); O->SetBoolField(TEXT("ammo"), bAmmo); O->SetBoolField(TEXT("english"), bEnglish);
	FString J; TSharedRef<TJsonWriter<>> W = TJsonWriterFactory<>::Create(&J); FJsonSerializer::Serialize(O, W);
	if (!FFileHelper::SaveStringToFile(J, *OptionsFile())) UE_LOG(LogDino, Error, TEXT("Options could not be saved to %s"), *OptionsFile());
}
void FDinoSettings::Apply(UWorld*, bool bGraphics) const
{
	FDinoText::SetEnglish(bEnglish);
	FApp::SetVolumeMultiplier(Volume);
#if DINO_HAS_HUNTER_CONFIG
	FHunterOptions& H = FHunterConfig::Get().Options;
	H.Sensitivity = Sensitivity; H.ScopeSensitivity = ScopeSensitivity; H.bInvertLook = bInvert; H.bBulletCamera = bBulletCamera;
#endif
	if (!bGraphics || FDinoSceneParams::Get().IsCapturing() || GIsEditor) return;
	Scalability::FQualityLevels Q = Scalability::GetQualityLevels(); Q.SetFromSingleQualityLevel(Quality); Q.ResolutionQuality = Scale * 100.f;
	Scalability::SetQualityLevels(Q, true);
	if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(TEXT("r.ScreenPercentage"))) C->Set(Scale * 100.f, ECVF_SetByGameSetting);
	if (UGameUserSettings* U = GEngine ? GEngine->GetGameUserSettings() : nullptr)
	{
		const EWindowMode::Type M = bFullscreen ? EWindowMode::WindowedFullscreen : EWindowMode::Windowed;
		if (U->GetFullscreenMode() != M && !FParse::Param(FCommandLine::Get(), TEXT("RenderOffscreen")) && !FParse::Param(FCommandLine::Get(), TEXT("windowed")))
		{
			U->SetFullscreenMode(M); U->SetScreenResolution(bFullscreen ? U->GetDesktopResolution() : U->GetDesktopResolution() * 3 / 4); U->ApplyResolutionSettings(false); U->SaveConfig();
		}
	}
}
