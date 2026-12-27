#include "Nature/NatureSubsystem.h"
#include "Nature/NatureDirector.h"
#include "Nature/NatureTour.h"
#include "Foliage/DinoForest.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Capture/DinoEvents.h"
#include "DinoHunterModule.h"
#include "Components/DirectionalLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "TextureResource.h"

namespace
{
	float Smooth(float A, float B, float X) { return FMath::SmoothStep(A, B, X); }
	/** Piecewise linear curve through (x, y) pairs, smoothed at the ends of each span. */
	float Curve(float X, std::initializer_list<FVector2f> P)
	{
		const FVector2f* K = P.begin(); const int32 N = (int32)P.size();
		if (X <= K[0].X) return K[0].Y;
		for (int32 i = 1; i < N; ++i)
			if (X < K[i].X) return FMath::Lerp(K[i - 1].Y, K[i].Y, (X - K[i - 1].X) / FMath::Max(1e-6f, K[i].X - K[i - 1].X));
		return K[N - 1].Y;
	}
	uint32 HashI(uint32 X) { X ^= X >> 16; X *= 0x7feb352du; X ^= X >> 15; X *= 0x846ca68bu; X ^= X >> 16; return X; }
	float Hash1(int64 I, uint32 S) { return (HashI((uint32)I * 747796405u ^ HashI(S + 0x9E3779B9u)) & 0xFFFFFF) / 16777216.f; }
}

// ------------------------------------------------------------------------------------------------ weather looks
float UNatureSubsystem::SeasonCentre(EDinoSeason S)
{
	switch (S) { case EDinoSeason::Spring: return 0.45f; case EDinoSeason::Summer: return 1.45f; case EDinoSeason::Autumn: return 2.5f; default: return 3.5f; }
}

FNatureLook UNatureSubsystem::WeatherLook(EDinoWeather W, float Season, float Hour)
{
	FNatureLook L; // defaults = clear
	const float Winter = FMath::Max(Smooth(2.7f, 3.2f, Season), 1.f - Smooth(0.0f, 0.3f, Season));
	switch (W)
	{
	case EDinoWeather::Clear:
		L.CloudErosion = 0.6f;
		break;
	case EDinoWeather::Fog:
		L.Cover = 0.80f; L.CloudType = 0.15f; L.CloudBottom = 1.1f; L.CloudHeight = 0.7f; L.CloudDensity = 0.25f; L.CloudErosion = 0.3f; L.Cirrus = 0.2f;
		L.Fog = 0.092f; L.FogFalloff = 0.0125f; L.Haze = 0.0014f; L.Mist = 1.6f; L.SlopeCloud = 0.9f; L.Aerosol = 2.2f;
		L.Wind = 0.7f; L.Gusts = 0.15f; L.Saturation = 0.95f; L.ExposureBias = 0.60f;
		break;
	case EDinoWeather::Rain:
		L.Cover = 0.97f; L.CloudType = 0.18f; L.CloudBottom = 0.85f; L.CloudHeight = 1.7f; L.CloudDensity = 0.45f; L.CloudErosion = 0.35f; L.CloudDark = 0.1f; L.Cirrus = 0.f;
		L.Fog = 0.0095f; L.FogFalloff = 0.040f; L.Haze = 0.0015f; L.Mist = 0.8f; L.SlopeCloud = 0.85f; L.Aerosol = 1.6f;
		L.Rain = 0.62f; L.Wind = 3.5f; L.Gusts = 0.4f; L.Saturation = 0.90f;
		break;
	case EDinoWeather::Storm:
		L.Cover = 0.93f; L.CloudType = 0.8f; L.CloudBottom = 0.75f; L.CloudHeight = 3.2f; L.CloudDensity = 0.40f; L.CloudErosion = 0.55f; L.CloudDark = 0.6f; L.Cirrus = 0.f;
		L.Fog = 0.0060f; L.FogFalloff = 0.05f; L.Haze = 0.0011f; L.Mist = 0.25f; L.SlopeCloud = 0.5f; L.Aerosol = 1.2f;
		L.Rain = 1.0f; L.Lightning = 7.f; L.Wind = 11.f; L.Gusts = 0.95f; L.ExposureBias = -0.80f; L.Contrast = 1.06f; L.Saturation = 0.92f;
		break;
	case EDinoWeather::Snow:
		L.Cover = 0.98f; L.CloudType = 0.1f; L.CloudBottom = 0.8f; L.CloudHeight = 1.3f; L.CloudDensity = 0.6f; L.CloudErosion = 0.25f; L.Cirrus = 0.f;
		L.Fog = 0.022f; L.FogFalloff = 0.02f; L.Haze = 0.0035f; L.Mist = 0.4f; L.SlopeCloud = 0.6f; L.Aerosol = 1.6f;
		L.SnowFall = 0.75f; L.Wind = 1.8f; L.Gusts = 0.35f; L.Saturation = 0.74f; L.ExposureBias = 0.15f;
		break;
	}
	if (W == EDinoWeather::Clear)
	{
		// a fair day: thin morning sky, heaps that grow with the heat of the day, flat broken fields and coloured high clouds towards the evening
		float R, S; DayTimes(Season, R, S);
		const float Heat = Smooth(R + 2.f, 12.8f, Hour) * (1.f - Smooth(S - 4.f, S - 1.f, Hour)), Eve = Smooth(S - 3.5f, S - 1.f, Hour) * (1.f - Smooth(S + 1.f, S + 2.5f, Hour)), Dawn = 1.f - Smooth(R + 1.f, R + 3.5f, Hour);
		L.Cover = 0.36f + 0.05f * Heat + 0.01f * Eve + 0.02f * Winter; L.CloudBottom = FMath::Lerp(2.15f, 2.25f, Winter); // above the peaks
		L.CloudType = 0.90f + 0.10f * Heat - 0.35f * Eve; L.CloudHeight = 0.95f + 0.25f * Heat - 0.2f * Eve;
		L.CloudDensity = 0.30f; L.CloudErosion = 0.68f; L.Cirrus = 0.40f + 0.32f * Eve + 0.12f * Dawn; L.Alto = 0.30f + 0.62f * Eve + 0.35f * Dawn;
	}
	return L;
}

FNaturePlants UNatureSubsystem::SeasonPlants(float S)
{
	S = FMath::Fmod(S + 8.f, 4.f);
	FNaturePlants P;
	P.SpringTint = Curve(S, { {0.f, 1.f}, {0.7f, 0.9f}, {1.35f, 0.12f}, {1.8f, 0.f}, {3.95f, 0.f}, {4.f, 1.f} });
	P.AutumnTint = Curve(S, { {0.f, 0.f}, {1.75f, 0.f}, {2.1f, 0.35f}, {2.45f, 1.f}, {3.6f, 1.f}, {3.9f, 0.f}, {4.f, 0.f} });
	P.LeafFall = Curve(S, { {0.f, 1.f}, {0.12f, 0.95f}, {0.42f, 0.12f}, {0.7f, 0.f}, {2.3f, 0.f}, {2.55f, 0.22f}, {2.85f, 0.8f}, {3.05f, 1.f}, {4.f, 1.f} });
	P.GrassDry = Curve(S, { {0.f, 0.85f}, {0.4f, 0.12f}, {0.8f, 0.f}, {1.3f, 0.05f}, {2.0f, 0.35f}, {2.6f, 0.7f}, {3.1f, 1.f}, {3.9f, 1.f}, {4.f, 0.85f} });
	P.FernDead = Curve(S, { {0.f, 1.f}, {0.35f, 0.05f}, {0.5f, 0.f}, {2.05f, 0.f}, {2.6f, 0.85f}, {2.9f, 1.f}, {4.f, 1.f} });
	return P;
}

float UNatureSubsystem::TemperatureOf(float Hour, float S, EDinoWeather W)
{
	S = FMath::Fmod(S + 8.f, 4.f);
	const float Mean = Curve(S, { {0.f, 2.f}, {0.5f, 8.f}, {1.f, 15.f}, {1.5f, 18.f}, {2.f, 13.f}, {2.5f, 7.f}, {3.f, -1.f}, {3.5f, -7.f}, {4.f, 2.f} });
	const float Swing = (W == EDinoWeather::Clear) ? 6.f : (W == EDinoWeather::Fog ? 3.f : 1.6f);
	float T = Mean + Swing * FMath::Cos((Hour - 15.f) / 24.f * 2.f * PI);
	if (W == EDinoWeather::Rain) T = FMath::Max(T - 3.f, 1.f);
	if (W == EDinoWeather::Storm) T = FMath::Max(T - 2.f, 2.f);
	if (W == EDinoWeather::Snow) T = FMath::Min(T - 3.f, -1.5f);
	return T;
}

FNatureSurface UNatureSubsystem::Equilibrium(float S, EDinoWeather W, float Hour, float T)
{
	S = FMath::Fmod(S + 8.f, 4.f);
	FNatureSurface F;
	F.SnowCover = Curve(S, { {0.f, 0.45f}, {0.18f, 0.f}, {2.85f, 0.f}, {3.12f, 0.55f}, {3.5f, 0.85f}, {3.85f, 0.75f}, {4.f, 0.45f} });
	F.IceCover = Curve(S, { {0.f, 0.3f}, {0.2f, 0.f}, {2.95f, 0.f}, {3.2f, 0.35f}, {3.5f, 0.6f}, {3.8f, 0.6f}, {4.f, 0.3f} });
	if (W == EDinoWeather::Snow) F.SnowCover = FMath::Max(F.SnowCover, 0.72f);
	if (W == EDinoWeather::Rain) { F.Wetness = 1.f; F.Puddles = 0.75f; F.SnowCover *= 0.75f; }
	if (W == EDinoWeather::Storm) { F.Wetness = 1.f; F.Puddles = 1.f; F.SnowCover *= 0.7f; }
	if (W == EDinoWeather::Fog) { F.Wetness = 0.35f; F.Puddles = 0.1f; }
	if (W == EDinoWeather::Snow) F.Wetness = 0.15f;
	const float Morning = 1.f - FMath::Clamp(FMath::Abs(Hour - 6.f) / 4.f, 0.f, 1.f);
	if (W == EDinoWeather::Clear) { F.Wetness = FMath::Max(F.Wetness, 0.22f * Morning * (T > 0)); F.Frost = FMath::Clamp((2.f - T) / 5.f, 0.f, 1.f); }
	else F.Frost = FMath::Clamp(-T / 8.f, 0.f, 0.6f);
	return F;
}

// ------------------------------------------------------------------------------------------------ sun and moon
void UNatureSubsystem::DayTimes(float S, float& Rise, float& Set)
{
	S = FMath::Fmod(S + 8.f, 4.f);
	const float A = (S - 1.5f) / 4.f * 2.f * PI; // longest day in the middle of summer
	const float C = FMath::Cos(A);
	const float Half = FMath::Lerp(4.95f, 7.55f, 0.5f + 0.5f * C); // hours from noon to the horizon
	const float Noon = 12.4f;
	Rise = Noon - Half; Set = Noon + Half;
}

/** Solar and lunar arcs. Their azimuth is rotated into the orientation of the valley below. */
static FVector OnSkyCircle(float NoonElevDeg, float RiseYawDeg, float CirclePhase)
{
	const float Rr = FMath::DegreesToRadians(RiseYawDeg), E = FMath::DegreesToRadians(NoonElevDeg);
	const FVector Pr(FMath::Cos(Rr), FMath::Sin(Rr), 0), Pn(-FMath::Cos(E), 0, FMath::Sin(E)), Ps(Pr.X, -Pr.Y, 0);
	FVector Axis = FVector::CrossProduct(Pn - Pr, Ps - Pr).GetSafeNormal(); if (Axis.Z < 0) Axis = -Axis;
	const FVector C = Axis * FVector::DotProduct(Axis, Pn);
	const FVector U = Pn - C; // noon arm
	// phase -1 = rise, 0 = noon, +1 = set, +-X beyond = night, scaled with the real angle of the arc
	const double Arc = FMath::Acos(FMath::Clamp(FVector::DotProduct(U.GetSafeNormal(), (Ps - C).GetSafeNormal()), -1.0, 1.0));
	const double Ang = FMath::Abs(CirclePhase) <= 1.f ? CirclePhase * Arc : FMath::Sign(CirclePhase) * (Arc + (FMath::Abs(CirclePhase) - 1.0) * (PI - Arc));
	FVector D = C + U.RotateAngleAxisRad(Ang, Axis);
	const FVector Test = C + U.RotateAngleAxisRad(0.1, Axis);
	if (Test.Y > 0) D = C + U.RotateAngleAxisRad(-Ang, Axis); // afternoon must go west (-Y)
	return D.GetSafeNormal();
}

/** hour -> -2..2: -1 rise, 0 noon, 1 set, 2 midnight; the speed is the same on both sides of the horizon, so twilight is not rushed */
static float SunPhase(float Hour, float Season)
{
	float R, S; UNatureSubsystem::DayTimes(Season, R, S);
	const float Noon = 0.5f * (R + S), Half = 0.5f * (S - R);
	float D = FMath::Fmod(Hour - Noon + 36.f, 24.f) - 12.f; // -12..12
	const float A = FMath::Abs(D);
	float P;
	if (A <= Half) P = A / Half;
	else
	{
		const float N = (A - Half) / (12.f - Half);         // 0..1 through half a night
		const float Slope = 0.81f * (12.f - Half) / Half;    // same angular speed on both sides of the horizon (0.81 = arc / (180 - arc))
		P = 1.f + FMath::Clamp(Slope * N + (1.f - Slope) * N * N, 0.f, 1.f);
	}
	return FMath::Sign(D) * P;
}

FVector UNatureSubsystem::SunDirection(float Hour, float S)
{
	const float C = 0.5f + 0.5f * FMath::Cos((FMath::Fmod(S + 8.f, 4.f) - 1.5f) / 4.f * 2.f * PI);
	// The light travels along the valley. In spring at 07:36 the disc lies in
	// the branches to the left of the lake, by dusk it is over the river bend.
	return OnSkyCircle(FMath::Lerp(28.f, 45.f, C), 139.f, SunPhase(Hour, S)).RotateAngleAxis(34.15, FVector::UpVector);
}

FVector UNatureSubsystem::MoonDirection(float Hour, float S)
{
	// nearly full: up while the sun is down, a little ahead of midnight; rides high in winter
	const float C = 0.5f + 0.5f * FMath::Cos((FMath::Fmod(S + 8.f, 4.f) - 1.5f) / 4.f * 2.f * PI);
	float R, T; DayTimes(S, R, T);
	const float Mid = 0.5f * (R + T) + 12.f - 0.7f, Half = 12.f - 0.5f * (T - R) + 1.6f;
	const float D = FMath::Fmod(Hour - Mid + 36.f, 24.f) - 12.f;
	const float A = FMath::Abs(D) / Half;
	return OnSkyCircle(FMath::Lerp(52.f, 38.f, C), 100.f, FMath::Sign(D) * (A <= 1 ? A : FMath::Min(2.f, 1 + (FMath::Abs(D) - Half) / (12.f - Half)))).RotateAngleAxis(33., FVector::UpVector);
}

// ------------------------------------------------------------------------------------------------ life cycle
UNatureSubsystem* UNatureSubsystem::Get(const UObject* Context)
{
	const UWorld* W = Context ? Context->GetWorld() : nullptr;
	return W ? W->GetSubsystem<UNatureSubsystem>() : nullptr;
}

void UNatureSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Look = From = WeatherLook(Weather, Season, GetHour());
	Plants = SeasonPlants(Season);
	Surface = Equilibrium(Season, Weather, GetHour(), 15);
	Derive();
}

void UNatureSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (UDinoStimulusSubsystem* St = InWorld.GetSubsystem<UDinoStimulusSubsystem>())
		if (!St->WindProvider)
			St->WindProvider = [W = TWeakObjectPtr<UNatureSubsystem>(this)](const FVector& P) { return W.IsValid() ? W->GetWindAt(P) : FVector::ZeroVector; };

	// command line, so that every map can be looked at without a game mode
	const TCHAR* Cmd = FCommandLine::Get(); FString V; float F; int32 I;
	if (FParse::Value(Cmd, TEXT("-Seed="), I)) SetSeed(I); else SetSeed(FDinoRandom::GetSeed());
	if (FParse::Value(Cmd, TEXT("-Hour="), F)) Hours = FMath::Clamp(F, 0.f, 24.f);
	if (FParse::Value(Cmd, TEXT("-Season="), V))
	{
		const int64 E = StaticEnum<EDinoSeason>()->GetValueByNameString(V);
		Season = E != INDEX_NONE ? SeasonCentre((EDinoSeason)E) : (V.IsNumeric() ? FCString::Atof(*V) : Season);
	}
	if (FParse::Value(Cmd, TEXT("-Weather="), V))
	{
		const int64 E = StaticEnum<EDinoWeather>()->GetValueByNameString(V);
		if (E != INDEX_NONE) Weather = (EDinoWeather)E;
	}
	SetSeason(Season); SetWeather(Weather, 0);

	if (!Director && !FParse::Param(Cmd, TEXT("NoNature")))
	{
		for (TActorIterator<ANatureDirector> It(&InWorld); It; ++It) { SetDirector(*It); break; }
		bool bOwnLights = false;
		for (TActorIterator<ADirectionalLight> It(&InWorld); It; ++It) { bOwnLights = true; break; }
		if (!Director && !bOwnLights) { FActorSpawnParameters P; P.ObjectFlags |= RF_Transient; SetDirector(InWorld.SpawnActor<ANatureDirector>(P)); }
	}
	Refresh();
}

void UNatureSubsystem::SetDirector(ANatureDirector* D) { Director = D; }

bool UNatureSubsystem::LoadNatureMap(const FString& File)
{
	const FString Path = FPaths::IsRelative(File) ? FPaths::Combine(FPaths::ProjectContentDir(), File) : File;
	TArray<uint8> B;
	if (!FPaths::FileExists(Path) || !FFileHelper::LoadFileToArray(B, *Path) || B.Num() < 16) return false;
	const int32 Magic = ((int32*)B.GetData())[0], N = ((int32*)B.GetData())[1]; const float Half = ((float*)B.GetData())[2];
	if (Magic != 0x4D54414E || B.Num() < 16 + N * N * 4) return false; // "NATM"
	MapN = N; MapHalf = Half; MapData.SetNumUninitialized(N * N); FMemory::Memcpy(MapData.GetData(), B.GetData() + 16, N * N * 4);
	MapTexture = UTexture2D::CreateTransient(N, N, PF_B8G8R8A8);
	MapTexture->SRGB = false; MapTexture->Filter = TF_Bilinear; MapTexture->AddressX = MapTexture->AddressY = TA_Clamp; MapTexture->NeverStream = true;
	void* Dst = MapTexture->GetPlatformData()->Mips[0].BulkData.Lock(LOCK_READ_WRITE);
	FMemory::Memcpy(Dst, MapData.GetData(), N * N * 4);
	MapTexture->GetPlatformData()->Mips[0].BulkData.Unlock(); MapTexture->UpdateResource();
	return true;
}

float UNatureSubsystem::GetCanopy(const FVector& L) const
{
	if (MapN <= 1) return 0;
	const float U = (L.X * 0.01f / MapHalf * 0.5f + 0.5f) * MapN - 0.5f, V = (L.Y * 0.01f / MapHalf * 0.5f + 0.5f) * MapN - 0.5f;
	if (U < 0 || V < 0 || U >= MapN - 1 || V >= MapN - 1) return 0;
	const int32 X = (int32)U, Y = (int32)V; const float Fx = U - X, Fy = V - Y;
	auto C = [&](int32 A, int32 B) { return MapData[B * MapN + A].B / 255.f; };
	return FMath::Lerp(FMath::Lerp(C(X, Y), C(X + 1, Y), Fx), FMath::Lerp(C(X, Y + 1), C(X + 1, Y + 1), Fx), Fy);
}

FVector UNatureSubsystem::CameraLocation(FVector* OutForward) const
{
	const UWorld* W = GetWorld();
	if (W && W->IsGameWorld())
		if (const APlayerController* PC = W->GetFirstPlayerController())
			if (PC->PlayerCameraManager)
			{
				if (OutForward) *OutForward = PC->PlayerCameraManager->GetCameraRotation().Vector();
				return PC->PlayerCameraManager->GetCameraLocation();
			}
	if (W && W->CachedViewInfoRenderedLastFrame.Num())
	{
		const FWorldCachedViewInfo& V = W->CachedViewInfoRenderedLastFrame[0];
		if (OutForward) *OutForward = FVector(V.ViewToWorld.M[2][0], V.ViewToWorld.M[2][1], V.ViewToWorld.M[2][2]);
		return V.ViewToWorld.GetOrigin();
	}
	if (OutForward) *OutForward = FVector::ForwardVector;
	return FVector::ZeroVector;
}

// ------------------------------------------------------------------------------------------------ control
void UNatureSubsystem::SetHour(float H) { Lapse.bOn = false; Hours = FMath::FloorToDouble(Hours / 24.0) * 24.0 + FMath::Clamp(H, 0.f, 24.f); Refresh(); }

void UNatureSubsystem::SetSeed(int32 S) { Seed = S; NextStrike = 2.f + 4.f * Hash1(0, Seed); StrikeIndex = 0; NextAuto = 0; }

void UNatureSubsystem::SetWeather(EDinoWeather W, float Seconds)
{
	const bool bChanged = W != Weather;
	From = Look; Weather = W; bFrozenMix = false;
	if (Seconds <= 0.f)
	{
		Blend = 1; Look = From = WeatherLook(W, Season, GetHour());
		Temperature = TemperatureOf(GetHour(), Season, W);
		Surface = Equilibrium(Season, W, GetHour(), Temperature);
	}
	else { Blend = 0; BlendLen = Seconds; }
	if (bChanged) OnWeatherChanged.Broadcast(W);
	Refresh();
}

void UNatureSubsystem::SetWeatherMix(EDinoWeather A, EDinoWeather B, float Alpha)
{
	SetWeather(A, 0); From = Look; Weather = B; Blend = FMath::Clamp(Alpha, 0.f, 1.f); BlendLen = 1; bFrozenMix = true; Refresh();
}

void UNatureSubsystem::SetSeason(float S)
{
	Season = FMath::Fmod(S + 8.f, 4.f); Plants = SeasonPlants(Season);
	Surface = Equilibrium(Season, Weather, GetHour(), TemperatureOf(GetHour(), Season, Weather));
	if (Blend >= 1) Look = WeatherLook(Weather, Season, GetHour());
	Refresh();
}

void UNatureSubsystem::SetAutoWeather(bool bOn) { bAuto = bOn; NextAuto = Hours + 2.5; }

void UNatureSubsystem::StartTimelapse(float TargetHour, EDinoWeather W, float TargetSeason, float Seconds, int32 ExtraDays)
{
	Lapse.bOn = true; Lapse.T = 0; Lapse.Len = FMath::Max(0.5f, Seconds);
	Lapse.FromH = Hours;
	double D = FMath::Fmod((double)TargetHour - Hours, 24.0); if (D < 0) D += 24.0; if (D < 0.05) D = 24.0;
	Lapse.ToH = Hours + D + 24.0 * ExtraDays;
	Lapse.FromS = Season; Lapse.ToS = Season;
	if (TargetSeason >= 0) { float DS = FMath::Fmod(TargetSeason - Season + 8.f, 4.f); if (DS > 3.98f) DS = 0; Lapse.ToS = Season + DS; }
	// Dawn and dusk are what a time lapse is watched for: the hours with a low sun pass four times slower than noon and midnight,
	// and the bounce light keeps up with the sky (else a green shore lies under a black sky).
	const int32 K = 240; Lapse.Way.SetNum(K + 1); Lapse.Way[0] = 0.f;
	for (int32 i = 0; i < K; ++i)
	{
		const float U = (i + .5f) / K, H = (float)FMath::Fmod(FMath::Lerp(Lapse.FromH, Lapse.ToH, (double)U), 24.0), S = FMath::Fmod(FMath::Lerp(Lapse.FromS, Lapse.ToS, U), 4.f);
		const float El = FMath::RadiansToDegrees((float)FMath::Asin(FMath::Clamp(SunDirection(H, S).Z, -1.0, 1.0)));
		Lapse.Way[i + 1] = Lapse.Way[i] + 1.f + 3.f * FMath::Exp(-FMath::Square((El + 2.f) / 9.f));
	}
	const float All = Lapse.Way.Last(); for (float& X : Lapse.Way) X /= All;
	SetWeather(W, Lapse.Len * 0.72f);
}

void UNatureSubsystem::TriggerLightning(float Az, float Dist, bool bGround, float Strength)
{
	const FVector Cam = CameraLocation();
	const float A = FMath::DegreesToRadians(Az);
	FNatureStrike S; S.Distance = Dist; S.SoundDelay = Dist / 340.f; S.Strength = FMath::Clamp(Strength, 0.f, 1.f); S.bToGround = bGround; S.Seed = (int32)HashI(Seed * 31 + StrikeIndex);
	FVector G = Cam + FVector(FMath::Cos(A), FMath::Sin(A), 0) * Dist * 100.f;
	FHitResult Hit;
	G.Z = 0;
	if (GetWorld() && GetWorld()->IsGameWorld() && GetWorld()->LineTraceSingleByChannel(Hit, FVector(G.X, G.Y, 300000), FVector(G.X, G.Y, -20000), ECC_Visibility)) G.Z = Hit.ImpactPoint.Z;
	S.Ground = G;
	const float J = (Hash1(StrikeIndex, Seed + 5) - 0.5f) * 0.5f * Dist * 100.f;
	S.Cloud = FVector(G.X - FMath::Sin(A) * J * 0.5f, G.Y + FMath::Cos(A) * J * 0.5f, FMath::Max(Look.CloudBottom + 0.25f, 0.9f) * 100000.f);
	Strike = S; StrikeAge = 0; ++StrikeIndex;
	Pending.Add({ S.SoundDelay, S });
	if (Director) Director->BuildBolt(S);
	FDinoEvents::Add(TEXT("lightning"), TEXT("Weather"), G, FString::Printf(
		TEXT("{\"distance_m\":%.1f,\"strength\":%.3f,\"thunder_s\":%.3f,\"ground\":%s}"),
		Dist, S.Strength, S.SoundDelay, bGround ? TEXT("true") : TEXT("false")));
	OnLightning.Broadcast(S);
}

// ------------------------------------------------------------------------------------------------ tick
float UNatureSubsystem::Noise1(double T, int32 Ch) const
{
	const int64 I = FMath::FloorToInt64(T); const float F = (float)(T - I), U = F * F * F * (F * (F * 6 - 15) + 10);
	return FMath::Lerp(Hash1(I, Seed * 13 + Ch * 101), Hash1(I + 1, Seed * 13 + Ch * 101), U);
}

void UNatureSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!Director) // editor worlds: only live when somebody placed or previewed a director
	{
		if (GetWorld() && !GetWorld()->IsGameWorld()) return;
	}
	Step(FMath::Min(Dt, 0.25f));
}

void UNatureSubsystem::Refresh() { Step(0.f); }

void UNatureSubsystem::Step(float Dt)
{
	double DH, SeasonHours = 0;
	if (Lapse.bOn)
	{
		Lapse.T = FMath::Min(1.f, Lapse.T + Dt / Lapse.Len);
		const float E = FMath::Lerp(Lapse.T, Lapse.T * Lapse.T * (3 - 2 * Lapse.T), .6f);
		const double Was = Hours; const int32 K = Lapse.Way.Num() - 1; double U = E;
		if (K > 0) { int32 I = 0; while (I < K - 1 && Lapse.Way[I + 1] <= E) ++I; U = (I + FMath::Clamp((E - Lapse.Way[I]) / FMath::Max(1e-6f, Lapse.Way[I + 1] - Lapse.Way[I]), 0.f, 1.f)) / K; }
		Hours = FMath::Lerp(Lapse.FromH, Lapse.ToH, U); DH = Hours - Was;
		Season = FMath::Fmod(FMath::Lerp(Lapse.FromS, Lapse.ToS, E), 4.f);
		SeasonHours = (Lapse.ToS - Lapse.FromS) * 2190.0 * Dt / Lapse.Len;   // a passing year brings and melts its snow
	}
	else { DH = Dt * TimeScale / 3600.0; Hours += DH; }
	Plants = SeasonPlants(Season);
	GameSeconds += DH * 3600.0; FxTime += Dt;

	StepWeather(Dt);
	if (StageLook.Num())
		for (TFieldIterator<FFloatProperty> It(FNatureLook::StaticStruct()); It; ++It) if (const float* V = StageLook.Find(It->GetFName())) *It->ContainerPtrToValuePtr<float>(&Look) = *V;
#if !UE_BUILD_SHIPPING
	for (TFieldIterator<FFloatProperty> It(FNatureLook::StaticStruct()); It; ++It) // dino.Tune Look.Cover 0.5
	{
		static TMap<FName, FString> Names; FString& K = Names.FindOrAdd(It->GetFName()); if (K.IsEmpty()) K = TEXT("Look.") + It->GetName();
		float* V = It->ContainerPtrToValuePtr<float>(&Look); *V = NatTune(*K, *V);
	}
#endif
	StepSurface(DH + SeasonHours);
	if (StageLook.Num()) { Surface.SnowCover = StageValue(TEXT("SnowCover"), Surface.SnowCover); Surface.IceCover = StageValue(TEXT("IceCover"), Surface.IceCover); Surface.Frost = StageValue(TEXT("Frost"), Surface.Frost); Surface.Wetness = StageValue(TEXT("Wetness"), Surface.Wetness); }

	// wind: the direction wanders over hours, the speed breathes; the phase is integrated so nothing jumps when the speed changes
	const double WT = Lapse.bOn ? FxTime / 20.0 : Hours * 0.8;
	const float Az = FMath::DegreesToRadians(35.f + 110.f * (Noise1(WT, 1) - 0.5f) + 12.f * (Noise1(FxTime / 17.0, 2) - 0.5f));
	WindDir = FVector2D(FMath::Cos(Az), FMath::Sin(Az));
	WindSpeed = Look.Wind * (0.75f + 0.5f * Noise1(FxTime / 23.0, 3));
	const float G = Noise1(FxTime / 5.3, 4) * 0.65f + Noise1(FxTime / 1.9, 5) * 0.35f;
	Gust = FMath::Clamp(Smooth(0.45f, 0.85f, G) * Look.Gusts, 0.f, 1.f);
	const float Now = WindSpeed * (1 + 0.8f * Gust);
	WindPhase += Dt * (0.35f + Now * 0.16f);
	const double Air = Now * (Dt + FMath::Min(FMath::Max(0.0, DH * 3600.0 - Dt * TimeScale), 40.0 * Dt)); // a time lapse drives clouds visibly, not absurdly
	AirTravel += WindDir * Air;

	// leaf trees: bare twigs from late autumn to early spring; during a time lapse the swap is spread over frames
	if (const UWorld* W = GetWorld(); W && W->IsGameWorld())
		if (ADinoForest* Forest = ADinoForest::Get(this))
		{
			static const FName Leaf("leaf"), Bare("bare"); const FName Want = Plants.LeafFall > 0.7f ? Bare : Leaf;
			if (Forest->GetState() != Want) Forest->SetState(Want, Lapse.bOn ? 40 : 0);
		}

	StepLightning(Dt);
	Derive();
	WriteParameters();
	if (Lapse.bOn && Lapse.T >= 1.f) Lapse.bOn = false;
}

void UNatureSubsystem::StepWeather(float Dt)
{
	if (bAuto && !Lapse.bOn && Hours > NextAuto)
	{
		const int64 K = (int64)(Hours * 10);
		const float R = Hash1(K, Seed + 77); const int32 S = (int32)GetSeasonType();
		static const float P[4][5] = { {0.45f,0.15f,0.30f,0.05f,0.05f}, {0.58f,0.08f,0.18f,0.16f,0.0f}, {0.42f,0.22f,0.30f,0.04f,0.02f}, {0.42f,0.13f,0.02f,0.0f,0.43f} };
		int32 W = 0; float A = 0; for (; W < 4; ++W) { A += P[S][W]; if (R < A) break; }
		NextAuto = Hours + 1.5 + 4.0 * Hash1(K, Seed + 78); // before SetWeather: it calls Refresh -> Step -> StepWeather again
		SetWeather((EDinoWeather)W, 150.f);
	}
	if (Blend < 1.f || bFrozenMix)
	{
		if (!bFrozenMix) Blend = FMath::Min(1.f, Blend + Dt / BlendLen);
		const FNatureLook To = WeatherLook(Weather, Season, GetHour());
		// clouds come before the rain and break before the last drops have fallen: the sun shines through the end of a shower
		const bool bDrier = To.Rain + To.SnowFall < From.Rain + From.SnowFall;
		const float B = Blend;
		const float Clouds = bDrier ? Smooth(0.0f, 0.75f, B) : Smooth(0.0f, 0.6f, B);
		const float Fall = bDrier ? Smooth(0.3f, 0.95f, B) : Smooth(0.4f, 1.0f, B);
		const float Air = bDrier ? Smooth(0.2f, 1.0f, B) : Smooth(0.15f, 0.95f, B);
		const float* X = From.Data(); const float* Y = To.Data(); float* Z = Look.Data();
		const int32 FirstAir = &Look.Fog - Z, FirstFall = &Look.Rain - Z, FirstWind = &Look.Wind - Z;
		for (int32 i = 0; i < FNatureLook::Num; ++i)
		{
			const float K = i < FirstAir ? Clouds : i < FirstFall ? Air : i < FirstWind ? Fall : Smooth(0, 1, B);
			const bool bLog = i == FirstAir || i == FirstAir + 2; // fog feels linear in its logarithm
			Z[i] = bLog ? FMath::Exp(FMath::Lerp(FMath::Loge(X[i] + 1e-5f), FMath::Loge(Y[i] + 1e-5f), K)) : FMath::Lerp(X[i], Y[i], K);
		}
	}
	else Look = WeatherLook(Weather, Season, GetHour());
	Temperature = FMath::Lerp(Temperature, TemperatureOf(GetHour(), Season, Weather), Dt <= 0 ? 1.f : FMath::Clamp(Dt * (Lapse.bOn ? 4.f : 0.05f), 0.f, 1.f));
}

void UNatureSubsystem::StepSurface(double H)
{
	if (H <= 0) return;
	const float T = Temperature, Dt = (float)FMath::Min(H, 0.5);
	const float Dry = (0.10f + 0.45f * FMath::Max(0.f, Daylight) * (1.f - Look.Cover * 0.8f) + 0.02f * WindSpeed) * FMath::Clamp((T + 4) / 20.f, 0.15f, 1.3f); // per hour
	const float RainNow = Look.Rain;
	Surface.Wetness = FMath::Clamp(Surface.Wetness + Dt * (RainNow * 14.f - (RainNow < 0.02f ? Dry : 0.f)), 0.f, 1.f);
	Surface.Puddles = FMath::Clamp(Surface.Puddles + Dt * (RainNow * 1.6f - (RainNow < 0.02f ? Dry * 0.45f : 0.f)), 0.f, 1.f);
	// snow: builds with snowfall, melts with warmth and rain, winter keeps its blanket
	const FNatureSurface Eq = Equilibrium(Season, Weather, GetHour(), T);
	float Snow = Surface.SnowCover + Dt * (Look.SnowFall * 0.55f - FMath::Max(0.f, T) * 0.035f * (Look.SnowFall < 0.05f) - RainNow * 0.12f);
	const float Pull = Lapse.bOn ? 1.f - FMath::Exp(-H * 0.4f) : 1.f - FMath::Exp(-H * 0.02f);
	Snow = FMath::Lerp(Snow, Eq.SnowCover, Pull * (Look.SnowFall > 0.05f && Snow > Eq.SnowCover ? 0.f : 1.f));
	Surface.SnowCover = FMath::Clamp(Snow, 0.f, 1.f);
	Surface.IceCover = FMath::Lerp(Surface.IceCover, Eq.IceCover, Pull);
	if (Surface.SnowCover > 0.05f && T > 0.5f) Surface.Wetness = FMath::Max(Surface.Wetness, 0.5f); // melt water
	Surface.Frost = FMath::Lerp(Surface.Frost, Eq.Frost, 1.f - FMath::Exp(-H * 1.2f));
	if (Lapse.bOn) // arrive exactly at what the target weather leaves behind
	{
		const float K = Smooth(0.75f, 1.f, Lapse.T);
		Surface.Wetness = FMath::Lerp(Surface.Wetness, Eq.Wetness, K); Surface.Puddles = FMath::Lerp(Surface.Puddles, Eq.Puddles, K); Surface.SnowCover = FMath::Lerp(Surface.SnowCover, Eq.SnowCover, K);
	}
}

void UNatureSubsystem::StepLightning(float Dt)
{
	StrikeAge += Dt;
	for (int32 i = Pending.Num() - 1; i >= 0; --i)
	{
		Pending[i].T -= Dt;
		if (Pending[i].T <= 0) { const FNatureStrike S = Pending[i].S; Pending.RemoveAt(i); FDinoEvents::Add(TEXT("thunder"), TEXT("Weather"), S.Ground); OnThunder.Broadcast(S); }
	}
	if (Look.Lightning > 0.3f && Dt > 0)
	{
		NextStrike -= Dt * Look.Lightning / 60.f * 10.f; // in tenths of the mean gap
		if (NextStrike <= 0)
		{
			const int32 I = StrikeIndex; FVector Fwd; CameraLocation(&Fwd);
			const float View = FMath::RadiansToDegrees(FMath::Atan2(Fwd.Y, Fwd.X));
			const float R = Hash1(I, Seed + 1);
			const float Az = Hash1(I, Seed + 2) < 0.55f ? View + (R - 0.5f) * 80.f : R * 360.f; // more than half where the viewer looks
			const float D = FMath::Lerp(1400.f, 7000.f, FMath::Pow(Hash1(I, Seed + 3), 0.8f));
			TriggerLightning(Az, D, Hash1(I, Seed + 4) < 0.6f, 0.55f + 0.45f * Hash1(I, Seed + 6));
			NextStrike = 1.5f - FMath::Loge(1.f - 0.93f * Hash1(I, Seed + 7)) * 8.5f;
		}
	}
	// several return strokes, a few frames each, then an afterglow
	Flash = 0;
	if (StrikeAge < 1.6f)
	{
		const int32 N = 2 + (int32)(Hash1(Strike.Seed, 11) * 3.f); float T0 = 0;
		for (int32 k = 0; k < N; ++k)
		{
			const float A = StrikeAge - T0, P = k == 0 ? 1.f : 0.45f + 0.5f * Hash1(Strike.Seed + k, 12);
			if (A >= 0) Flash = FMath::Max(Flash, P * (A < 0.035f ? 1.f : FMath::Exp(-(A - 0.035f) / 0.055f) * 0.88f + 0.12f * FMath::Exp(-A / 0.35f)));
			T0 += 0.07f + 0.16f * Hash1(Strike.Seed + k, 13);
		}
		Flash *= Strike.Strength;
		if (Flash < 0.004f) Flash = 0;
	}
}

void UNatureSubsystem::Derive()
{
	const float H = GetHour();
	SunDir = SunDirection(H, Season); MoonDir = MoonDirection(H, Season);
	if (const float Turn = StageSunTurn + NatTune(TEXT("SunTurn"), 0.f); Turn != 0.f) { SunDir = SunDir.RotateAngleAxis(Turn, FVector::UpVector); MoonDir = MoonDir.RotateAngleAxis(Turn, FVector::UpVector); }
	SunElevation = FMath::RadiansToDegrees(FMath::Asin(SunDir.Z));
	Daylight = Smooth(-6.f, 8.f, SunElevation);
	const float MoonEl = FMath::RadiansToDegrees(FMath::Asin(MoonDir.Z));
	const float Clouded = Smooth(0.45f, 0.95f, Look.Cover);
	const float Moon = 0.12f * Smooth(-2.f, 20.f, MoonEl) * (1.f - 0.75f * Clouded);
	LightLevel = FMath::Clamp(FMath::Max(Curve(SunElevation, { {-12.f, 0.0f}, {-6.f, 0.10f}, {-1.f, 0.35f}, {5.f, 0.7f}, {15.f, 1.f} }) * (1.f - 0.25f * Clouded), 0.02f + Moon) + 0.4f * Flash, 0.f, 1.f);

	// low mist: cold still air over warmer water; strongest around sunrise, a little at dusk and night
	float R, S; DayTimes(Season, R, S);
	const float FromRise = FMath::Fmod(H - R + 36.f, 24.f) - 12.f, FromSet = FMath::Fmod(H - S + 36.f, 24.f) - 12.f;
	const float Dawn = Smooth(-4.5f, -0.6f, FromRise) * (1.f - Smooth(1.0f, 3.4f, FromRise));
	const float Dusk = Smooth(-0.6f, 1.2f, FromSet) * (1.f - Smooth(2.f, 5.f, FromSet));
	const float Night = 1.f - Smooth(-10.f, -3.f, SunElevation);
	MistAmount = Look.Mist * FMath::Max3(Dawn, 0.62f * Dusk, 0.5f * Night) * (1.f - 0.6f * Smooth(3.f, 9.f, WindSpeed));
	if (Look.Mist > 1.f || Look.SlopeCloud > 0.4f) MistAmount = FMath::Max(MistAmount, 0.35f * FMath::Min(Look.Mist, 1.5f));

	// extinction per metre at eye level: fog layer + haze + drops and flakes
	const float Ext = (Look.Fog + Look.Haze) * 0.1f * 0.69f + Look.Rain * 0.00045f + Look.SnowFall * 0.0016f;
	Visibility = FMath::Clamp(3.0f / FMath::Max(Ext, 1e-5f), 25.f, 40000.f);
	RainNoise = FMath::Clamp(FMath::Pow(Look.Rain, 0.6f), 0.f, 1.f);
	WindNoise = FMath::Clamp((WindSpeed * (1.f + 0.8f * Gust) - 1.f) / 14.f, 0.f, 1.f);
}

FVector UNatureSubsystem::GetWindAt(const FVector& P) const
{
	// gust fronts run with the wind over the land; the forest floor gets a third of it and swirls
	const FVector2D D = WindDir; const double Along = (P.X * D.X + P.Y * D.Y) * 0.01, Side = (-P.X * D.Y + P.Y * D.X) * 0.01;
	const double A = (Along - (AirTravel.X * D.X + AirTravel.Y * D.Y) * 1.0) / 70.0;
	const float N = Noise1(A + 1000.0, 21) * 0.6f + Noise1(A * 2.7 + Side / 40.0 + 2000.0, 22) * 0.4f;
	const float G = FMath::Lerp(Smooth(0.4f, 0.85f, N) * Look.Gusts, Gust, 0.35f);
	const float C = GetCanopy(P);
	const float Sp = WindSpeed * (0.8f + 0.9f * G) * (1.f - 0.68f * C);
	const float Turn = (Noise1(FxTime / 6.0 + Side / 60.0, 23) - 0.5f) * FMath::DegreesToRadians(FMath::Lerp(25.f, 95.f, C));
	const float Cs = FMath::Cos(Turn), Sn = FMath::Sin(Turn);
	return FVector(D.X * Cs - D.Y * Sn, D.X * Sn + D.Y * Cs, 0) * Sp;
}

float UNatureSubsystem::GetLightLevelAt(const FVector& P) const { return LightLevel * (1.f - 0.55f * GetCanopy(P)); }

float UNatureSubsystem::GetBackgroundDb(const FVector& P) const
{
	const float W = GetWindAt(P).Size(), C = GetCanopy(P);
	const float WindDb = 18.f + 14.f * FMath::LogX(2.f, 1.f + W * (1.f + 0.8f * C) * 0.5f);
	const float RainDb = Look.Rain > 0.01f ? 30.f + 24.f * FMath::Sqrt(Look.Rain) + 3.f * C : 0.f;
	return 10.f * FMath::LogX(10.f, FMath::Pow(10.f, WindDb / 10.f) + FMath::Pow(10.f, RainDb / 10.f));
}

void UNatureSubsystem::WriteParameters()
{
	UWorld* W = GetWorld(); if (!W) return;
	static TWeakObjectPtr<UMaterialParameterCollection> Mpc; static bool bTried = false;
	if (!Mpc.IsValid() && (!bTried || W->IsGameWorld() || GFrameCounter % 300 == 0))
	{
		bTried = true;
		if (FPackageName::DoesPackageExist(TEXT("/Game/Core/MPC_Nature"))) Mpc = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Core/MPC_Nature.MPC_Nature"));
	}
	const FVector Cam = CameraLocation();
	if (Mpc.IsValid() && Director)
		if (UMaterialParameterCollectionInstance* I = W->GetParameterCollectionInstance(Mpc.Get()))
		{
			auto Set = [I](const TCHAR* N, float V) { I->SetScalarParameterValue(N, V); };
			Set(TEXT("Season"), Season); Set(TEXT("SpringTint"), Plants.SpringTint); Set(TEXT("AutumnTint"), Plants.AutumnTint); Set(TEXT("LeafFall"), Plants.LeafFall);
			Set(TEXT("GrassDry"), Plants.GrassDry); Set(TEXT("FernDead"), Plants.FernDead);
			Set(TEXT("SnowCover"), Surface.SnowCover); Set(TEXT("Frost"), Surface.Frost); Set(TEXT("IceCover"), Surface.IceCover); Set(TEXT("Wetness"), Surface.Wetness); Set(TEXT("Puddles"), Surface.Puddles);
			Set(TEXT("Rain"), Look.Rain); Set(TEXT("SnowFall"), Look.SnowFall);
			Set(TEXT("WindSpeed"), WindSpeed); Set(TEXT("WindGust"), Gust); Set(TEXT("WindPhase"), (float)FMath::Fmod(WindPhase, 3600.0));
			Set(TEXT("Daylight"), Daylight); Set(TEXT("SunElevation"), SunElevation); Set(TEXT("GameSeconds"), (float)FMath::Fmod(FxTime, 3600.0));
			I->SetVectorParameterValue(TEXT("WindDir"), FLinearColor(WindDir.X, WindDir.Y, 0, 0));
			I->SetVectorParameterValue(TEXT("SunDir"), FLinearColor(SunDir.X, SunDir.Y, SunDir.Z, 0));
			I->SetVectorParameterValue(TEXT("CameraPos"), FLinearColor(Cam.X, Cam.Y, Cam.Z, 0));
		}
	if (Director) Director->Apply(*this);
}

// ------------------------------------------------------------------------------------------------ console
namespace
{
	template <typename F> void WithNature(UWorld* W, F&& Fn) { if (W) if (UNatureSubsystem* N = W->GetSubsystem<UNatureSubsystem>()) Fn(*N); }
	bool ParseWeather(const FString& S, EDinoWeather& Out) { const int64 E = StaticEnum<EDinoWeather>()->GetValueByNameString(S); if (E == INDEX_NONE) { UE_LOG(LogDino, Warning, TEXT("Weather is one of Clear Fog Rain Storm Snow")); return false; } Out = (EDinoWeather)E; return true; }
	float ParseSeason(const FString& S) { const int64 E = StaticEnum<EDinoSeason>()->GetValueByNameString(S); return E != INDEX_NONE ? UNatureSubsystem::SeasonCentre((EDinoSeason)E) : FCString::Atof(*S); }

	FAutoConsoleCommandWithWorldAndArgs CHour(TEXT("dino.Hour"), TEXT("dino.Hour 17.5"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		WithNature(W, [&](UNatureSubsystem& N) { if (A.Num()) N.SetHour(FCString::Atof(*A[0])); UE_LOG(LogDino, Display, TEXT("hour %.2f, sun %.1f deg, %.1f C"), N.GetHour(), N.GetSunElevation(), N.GetTemperature()); }); }));
	FAutoConsoleCommandWithWorldAndArgs CWeather(TEXT("dino.Weather"), TEXT("dino.Weather Rain [blend seconds, default 0]"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		EDinoWeather E; if (A.Num() && ParseWeather(A[0], E)) WithNature(W, [&](UNatureSubsystem& N) { N.SetWeather(E, A.Num() > 1 ? FCString::Atof(*A[1]) : 0.f); }); }));
	FAutoConsoleCommandWithWorldAndArgs CMix(TEXT("dino.WeatherMix"), TEXT("dino.WeatherMix Rain Clear 0.45: freeze a state between two weathers"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		EDinoWeather E, F; if (A.Num() > 2 && ParseWeather(A[0], E) && ParseWeather(A[1], F)) WithNature(W, [&](UNatureSubsystem& N) { N.SetWeatherMix(E, F, FCString::Atof(*A[2])); }); }));
	FAutoConsoleCommandWithWorldAndArgs CSeason(TEXT("dino.Season"), TEXT("dino.Season Autumn | 2.4"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		if (A.Num()) WithNature(W, [&](UNatureSubsystem& N) { N.SetSeason(ParseSeason(A[0])); }); }));
	FAutoConsoleCommandWithWorldAndArgs CStage(TEXT("dino.Stage"), TEXT("dino.Stage Mist 0.4 Haze 0.0001 SunTurn 60: the air of a staged scene. Fields of FNatureLook that replace those of the weather, SunTurn = degrees the path of sun and moon is turned. Without arguments: back to normal"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		TMap<FName, float> L; float Turn = 0;
		for (int32 i = 0; i + 1 < A.Num(); i += 2) if (A[i].Equals(TEXT("SunTurn"), ESearchCase::IgnoreCase)) Turn = FCString::Atof(*A[i + 1]); else L.Add(FName(*A[i]), FCString::Atof(*A[i + 1]));
		WithNature(W, [&](UNatureSubsystem& N) { N.SetStage(L, Turn); }); }));
	FAutoConsoleCommandWithWorldAndArgs CScale(TEXT("dino.TimeScale"), TEXT("game seconds per real second, default 12, 0 stops"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		if (A.Num()) WithNature(W, [&](UNatureSubsystem& N) { N.SetTimeScale(FCString::Atof(*A[0])); }); }));
	FAutoConsoleCommandWithWorldAndArgs CLapse(TEXT("dino.Timelapse"), TEXT("dino.Timelapse hour weather season|-1 seconds [extra days]"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		EDinoWeather E; if (A.Num() > 3 && ParseWeather(A[1], E)) WithNature(W, [&](UNatureSubsystem& N) { N.StartTimelapse(FCString::Atof(*A[0]), E, A[2].StartsWith(TEXT("-")) ? -1.f : ParseSeason(A[2]), FCString::Atof(*A[3]), A.Num() > 4 ? FCString::Atoi(*A[4]) : 0); }); }));
	FAutoConsoleCommandWithWorldAndArgs CBolt(TEXT("dino.Lightning"), TEXT("dino.Lightning [yaw] [distance m]"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W) {
		WithNature(W, [&](UNatureSubsystem& N) { FVector F; N.CameraLocation(&F); N.TriggerLightning(A.Num() ? FCString::Atof(*A[0]) : FMath::RadiansToDegrees(FMath::Atan2(F.Y, F.X)), A.Num() > 1 ? FCString::Atof(*A[1]) : 2500.f); }); }));
}
