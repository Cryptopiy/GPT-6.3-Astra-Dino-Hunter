#include "Hunter/HunterTypes.h"
#include "DinoHunterModule.h"
#include "Dom/JsonObject.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

static FString UserFile() { return FPaths::ProjectSavedDir() / TEXT("hunter_user.json"); }

static TSharedPtr<FJsonObject> ReadJson(const FString& File, bool bMust)
{
	FString Text; TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *File)) { if (bMust) UE_LOG(LogDino, Error, TEXT("hunter: %s is missing, defaults are used"), *File); return nullptr; }
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root)) UE_LOG(LogDino, Error, TEXT("hunter: %s is not valid json"), *File);
	return Root;
}

FHunterConfig& FHunterConfig::Get() { static FHunterConfig C; return C; }

const TCHAR* FHunterConfig::KeyName(EHunterKey K)
{
	static const TCHAR* N[] = { TEXT("Forward"), TEXT("Back"), TEXT("Left"), TEXT("Right"), TEXT("Sprint"), TEXT("Jog"), TEXT("Crouch"), TEXT("Prone"), TEXT("Step"), TEXT("Aim"), TEXT("Fire"),
		TEXT("Load"), TEXT("Inspect"), TEXT("Examine"), TEXT("Wind"), TEXT("Journal"), TEXT("Menu"), TEXT("Hints"), TEXT("ZoomIn"), TEXT("ZoomOut") };
	static_assert(UE_ARRAY_COUNT(N) == int32(EHunterKey::Num));
	return N[int32(K)];
}

void FHunterConfig::ReadUserPart(const TSharedPtr<FJsonObject>& Root)
{
	const TSharedPtr<FJsonObject>* O = nullptr;
	if (!Root) return;
	if (Root->TryGetObjectField(TEXT("options"), O))
	{
		(*O)->TryGetNumberField(TEXT("sensitivity"), Options.Sensitivity);
		(*O)->TryGetNumberField(TEXT("scope_sensitivity"), Options.ScopeSensitivity);
		(*O)->TryGetNumberField(TEXT("head_motion"), Options.HeadMotion);
		(*O)->TryGetNumberField(TEXT("fov"), Options.Fov);
		(*O)->TryGetNumberField(TEXT("bullet_camera_chance"), Options.BulletCameraChance);
		(*O)->TryGetBoolField(TEXT("invert_look"), Options.bInvertLook);
		(*O)->TryGetBoolField(TEXT("bullet_camera"), Options.bBulletCamera);
	}
	if (Root->TryGetObjectField(TEXT("keys"), O))
		for (int32 i = 0; i < int32(EHunterKey::Num); ++i)
		{
			TArray<FString> Names;
			if (!(*O)->TryGetStringArrayField(KeyName(EHunterKey(i)), Names)) continue;
			Options.Keys[i].Reset();
			for (const FString& N : Names)
			{
				const FKey K(*N);
				if (K.IsValid()) Options.Keys[i].Add(K); else UE_LOG(LogDino, Warning, TEXT("hunter: unknown key '%s' for %s"), *N, KeyName(EHunterKey(i)));
			}
		}
}

void FHunterConfig::Load()
{
	const TSharedPtr<FJsonObject> Root = ReadJson(FPaths::ProjectContentDir() / TEXT("Data/hunter.json"), true);
	const TSharedPtr<FJsonObject>* S = nullptr;
	auto Sec = [&](const TCHAR* Name) { S = nullptr; if (Root) Root->TryGetObjectField(Name, S); };
	auto N = [&](const TCHAR* Key, float& Out, float Def) { double V = Def; if (S) (*S)->TryGetNumberField(Key, V); Out = float(V); };
	auto Vec = [&](const TCHAR* Key, FVector& Out) { const TArray<TSharedPtr<FJsonValue>>* A; if (S && (*S)->TryGetArrayField(Key, A) && A->Num() == 3) Out = FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), (*A)[2]->AsNumber()); };

	Sec(TEXT("move"));
	N(TEXT("walk"), Walk, 1.4f); N(TEXT("jog"), Jog, 2.6f); N(TEXT("sprint"), Sprint, 5.f); N(TEXT("crouch"), Crouch, .9f); N(TEXT("prone"), Prone, .4f);
	N(TEXT("aim_factor"), AimFactor, .55f); N(TEXT("back_factor"), BackFactor, .75f); N(TEXT("side_factor"), SideFactor, .88f);
	N(TEXT("eye_stand"), EyeStand, 1.62f); N(TEXT("eye_crouch"), EyeCrouch, 1.05f); N(TEXT("eye_prone"), EyeProne, .35f);
	N(TEXT("max_slope"), MaxSlope, 42.f); N(TEXT("step_height"), StepHeight, .45f); N(TEXT("vault_height"), VaultHeight, .9f); N(TEXT("wade_stop"), WadeStop, 1.3f); N(TEXT("deg_per_count"), DegPerCount, .035f);
	Sec(TEXT("body"));
	N(TEXT("sprint_seconds"), SprintSeconds, 24.f); N(TEXT("recover_seconds"), RecoverSeconds, 32.f); N(TEXT("heart_rest"), HeartRest, 64.f); N(TEXT("breath_hold"), BreathHold, 7.5f);
	Sec(TEXT("sway"));
	N(TEXT("breath"), SwBreath, .2f); N(TEXT("drift"), SwDrift, .13f); N(TEXT("tremor"), SwTremor, .016f); N(TEXT("heart"), SwHeart, .03f); N(TEXT("crouch"), SwCrouch, .42f); N(TEXT("prone"), SwProne, .13f); N(TEXT("hold"), SwHold, .16f);
	Sec(TEXT("rifle"));
	float M; N(TEXT("magazine"), M, 3.f); Magazine = FMath::Clamp(FMath::RoundToInt32(M), 1, 3);
	N(TEXT("raise"), Raise, .60f); N(TEXT("lower"), Lower, .4f); N(TEXT("trigger"), TriggerTime, .055f); N(TEXT("recoil_hold"), RecoilHold, .38f);
	N(TEXT("bolt_up"), BoltUp, .42f); N(TEXT("bolt_back"), BoltBack, .24f); N(TEXT("bolt_open"), BoltOpen, .10f); N(TEXT("bolt_forward"), BoltForward, .27f); N(TEXT("bolt_down"), BoltDown, .40f);
	N(TEXT("load_reach"), LoadReach, .80f); N(TEXT("load_caught"), LoadCaught, .36f); N(TEXT("load_press"), LoadPress, .44f); N(TEXT("load_return"), LoadReturn, .32f); N(TEXT("load_wait"), LoadWait, .85f); N(TEXT("inspect"), Inspect, 4.2f);
	N(TEXT("kick_pitch"), KickPitch, 2.1f); N(TEXT("kick_yaw"), KickYaw, .45f); N(TEXT("kick_keep"), KickKeep, .22f);
	Sec(TEXT("scope"));
	N(TEXT("min"), ScopeMin, 3.f); N(TEXT("max"), ScopeMax, 9.f); N(TEXT("start"), ScopeStart, 4.f); N(TEXT("eye_distance_cm"), EyeDistance, 9.0f);
	Sec(TEXT("ballistics"));
	N(TEXT("muzzle_velocity"), MuzzleVelocity, 890.f); N(TEXT("mass_kg"), BulletMass, .0117f); N(TEXT("bc_g7"), BcG7, .28f); N(TEXT("zero"), Zero, 150.f); N(TEXT("sight_height_cm"), SightHeight, 4.28f); N(TEXT("spread_mrad"), SpreadMrad, .09f);
	Sec(TEXT("noise"));
	N(TEXT("crouch"), NCrouch, 28.f); N(TEXT("walk"), NWalk, 40.f); N(TEXT("jog"), NJog, 52.f); N(TEXT("sprint"), NSprint, 60.f); N(TEXT("prone"), NProne, 24.f); N(TEXT("bush"), NBush, 8.f); N(TEXT("water"), NWater, 10.f);
	N(TEXT("bolt"), NBolt, 55.f); N(TEXT("cartridge"), NCartridge, 40.f); N(TEXT("shot"), NShot, 160.f);
	Sec(TEXT("rifle_geometry_cm"));
	Geometry = FHunterRifleGeometry();
	Vec(TEXT("ocular"), Geometry.Ocular); N(TEXT("ocular_radius"), Geometry.OcularRadius, 1.865f); Vec(TEXT("muzzle"), Geometry.Muzzle); Vec(TEXT("ejection"), Geometry.Ejection);

	ReadUserPart(Root);
	ReadUserPart(ReadJson(UserFile(), false));
}

void FHunterConfig::SaveUser() const
{
	TSharedRef<FJsonObject> R = MakeShared<FJsonObject>(), O = MakeShared<FJsonObject>(), K = MakeShared<FJsonObject>();
	O->SetNumberField(TEXT("sensitivity"), Options.Sensitivity); O->SetNumberField(TEXT("scope_sensitivity"), Options.ScopeSensitivity);
	O->SetNumberField(TEXT("head_motion"), Options.HeadMotion); O->SetNumberField(TEXT("fov"), Options.Fov); O->SetNumberField(TEXT("bullet_camera_chance"), Options.BulletCameraChance);
	O->SetBoolField(TEXT("invert_look"), Options.bInvertLook); O->SetBoolField(TEXT("bullet_camera"), Options.bBulletCamera);
	for (int32 i = 0; i < int32(EHunterKey::Num); ++i)
	{
		TArray<TSharedPtr<FJsonValue>> A;
		for (const FKey& Key : Options.Keys[i]) A.Add(MakeShared<FJsonValueString>(Key.ToString()));
		K->SetArrayField(KeyName(EHunterKey(i)), A);
	}
	R->SetObjectField(TEXT("options"), O); R->SetObjectField(TEXT("keys"), K);
	FString Text; const TSharedRef<TJsonWriter<>> W = TJsonWriterFactory<>::Create(&Text);
	FJsonSerializer::Serialize(R, W);
	FFileHelper::SaveStringToFile(Text, *UserFile());
}

static FAutoConsoleCommand CmdReload(TEXT("dino.Hunter.Reload"), TEXT("Read Content/Data/hunter.json again"), FConsoleCommandDelegate::CreateLambda([] { FHunterConfig::Get().Load(); }));
