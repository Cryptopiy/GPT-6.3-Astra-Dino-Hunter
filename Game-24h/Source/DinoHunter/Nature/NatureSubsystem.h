#pragma once
// Time, weather, seasons, wind, light level. Owner: nature team. How to use: Docs/NATURE.md
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Capture/DinoSceneParams.h"
#include "Nature/NatureTypes.h"
#include "NatureSubsystem.generated.h"

class ANatureDirector;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FNatureOnStrike, const FNatureStrike&, Strike);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FNatureOnWeather, EDinoWeather, Weather);

UCLASS()
class DINOHUNTER_API UNatureSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	UFUNCTION(BlueprintCallable, Category = Nature, meta = (WorldContext = "Context")) static UNatureSubsystem* Get(const UObject* Context);

	// ---- control -------------------------------------------------------------------------------------------------
	/** Jump to an hour (0..24) of the current day. */
	UFUNCTION(BlueprintCallable, Category = Nature) void SetHour(float NewHour);
	/** Blend to a weather. 0 seconds = at once, and the ground (wetness, snow) becomes what that weather would have left behind. */
	UFUNCTION(BlueprintCallable, Category = Nature) void SetWeather(EDinoWeather Weather, float BlendSeconds = 90.f);
	/** Freeze a state on the way between two weathers, e.g. Rain -> Clear at 0.45 = sun breaking through the last rain. */
	UFUNCTION(BlueprintCallable, Category = Nature) void SetWeatherMix(EDinoWeather From, EDinoWeather To, float Alpha);
	/** Season 0..4, continuous (0 spring begins, 1 summer, 2 autumn, 3 winter). Ground snow, ice and wetness are set to fit. */
	UFUNCTION(BlueprintCallable, Category = Nature) void SetSeason(float NewSeason);
	UFUNCTION(BlueprintCallable, Category = Nature) void SetSeasonType(EDinoSeason NewSeason) { SetSeason(SeasonCentre(NewSeason)); }
	/** Game seconds per real second. Default 12: one game hour = 5 real minutes, 20 minutes of hunting = 4 hours of the day. 0 stops the sun. */
	UFUNCTION(BlueprintCallable, Category = Nature) void SetTimeScale(float Scale) { TimeScale = FMath::Max(0.f, Scale); }
	/** Weather changes by itself every few game hours (seeded, fits the season). Off by default. */
	UFUNCTION(BlueprintCallable, Category = Nature) void SetAutoWeather(bool bOn);
	/** The world runs forward to the target within Seconds, eased in and out. Season < 0 keeps the season. ExtraDays adds whole days to run through. */
	UFUNCTION(BlueprintCallable, Category = Nature) void StartTimelapse(float TargetHour, EDinoWeather TargetWeather, float TargetSeason, float Seconds, int32 ExtraDays = 0);
	UFUNCTION(BlueprintPure, Category = Nature) bool IsTimelapse() const { return Lapse.bOn; }
	UFUNCTION(BlueprintCallable, Category = Nature) void SetSeed(int32 NewSeed);
	/** Order a flash now. AzimuthDeg is a world yaw, DistanceM from the camera. */
	UFUNCTION(BlueprintCallable, Category = Nature) void TriggerLightning(float AzimuthDeg, float DistanceM, bool bToGround = true, float Strength = 1.f);
	/** Set the ground by hand (cutscenes, tests). It goes on changing with the weather afterwards. */
	UFUNCTION(BlueprintCallable, Category = Nature) void SetSurface(FNatureSurface NewSurface) { Surface = NewSurface; }

	// ---- state ---------------------------------------------------------------------------------------------------
	UFUNCTION(BlueprintPure, Category = Nature) float GetHour() const { return (float)FMath::Fmod(Hours, 24.0); }
	UFUNCTION(BlueprintPure, Category = Nature) int32 GetDay() const { return (int32)(Hours / 24.0); }
	UFUNCTION(BlueprintPure, Category = Nature) double GetGameHours() const { return Hours; }
	UFUNCTION(BlueprintPure, Category = Nature) float GetSeason() const { return Season; }
	UFUNCTION(BlueprintPure, Category = Nature) EDinoSeason GetSeasonType() const { return (EDinoSeason)FMath::Clamp((int32)FMath::Fmod(Season, 4.f), 0, 3); }
	UFUNCTION(BlueprintPure, Category = Nature) EDinoWeather GetWeather() const { return Weather; }
	UFUNCTION(BlueprintPure, Category = Nature) float GetWeatherBlend() const { return Blend; }
	UFUNCTION(BlueprintPure, Category = Nature) const FNatureLook& GetLook() const { return Look; }
	UFUNCTION(BlueprintPure, Category = Nature) const FNatureSurface& GetSurface() const { return Surface; }
	UFUNCTION(BlueprintPure, Category = Nature) const FNaturePlants& GetPlants() const { return Plants; }
	UFUNCTION(BlueprintPure, Category = Nature) float GetTimeScale() const { return TimeScale; }

	// ---- for animals, ballistics, sound --------------------------------------------------------------------------
	/** m/s, direction the wind blows TO, with gusts that travel over the land and lulls in dense forest. */
	UFUNCTION(BlueprintPure, Category = Nature) FVector GetWindAt(const FVector& Location) const;
	/** m/s without gusts. */
	UFUNCTION(BlueprintPure, Category = Nature) FVector GetWind() const { return FVector(WindDir.X, WindDir.Y, 0) * WindSpeed; }
	/** Current gust 0..1 at the camera. */
	UFUNCTION(BlueprintPure, Category = Nature) float GetGust() const { return Gust; }
	/** Light for eyes: 0 black night, ~0.12 full moon, 0.35 dusk, 1 day. */
	UFUNCTION(BlueprintPure, Category = Nature) float GetLightLevel() const { return LightLevel; }
	/** Same under the crowns at a place. */
	UFUNCTION(BlueprintPure, Category = Nature) float GetLightLevelAt(const FVector& Location) const;
	/** Meteorological visibility in metres (fog, rain, snow; not darkness). */
	UFUNCTION(BlueprintPure, Category = Nature) float GetVisibility() const { return Visibility; }
	/** 0..1, how loud rain and wind are: masks steps. */
	UFUNCTION(BlueprintPure, Category = Nature) float GetRainNoise() const { return RainNoise; }
	UFUNCTION(BlueprintPure, Category = Nature) float GetWindNoise() const { return WindNoise; }
	/** Rain and wind together as a background level in dB for hearing. */
	UFUNCTION(BlueprintPure, Category = Nature) float GetBackgroundDb(const FVector& Location) const;
	/** Degrees Celsius. */
	UFUNCTION(BlueprintPure, Category = Nature) float GetTemperature() const { return Temperature; }
	UFUNCTION(BlueprintPure, Category = Nature) float GetSunElevation() const { return SunElevation; }
	UFUNCTION(BlueprintPure, Category = Nature) FVector GetSunDir() const { return SunDir; }
	UFUNCTION(BlueprintPure, Category = Nature) FVector GetMoonDir() const { return MoonDir; }
	UFUNCTION(BlueprintPure, Category = Nature) float GetDaylight() const { return Daylight; }
	/** 0..1 strength of low mist at this hour and weather (lake, river valley). */
	UFUNCTION(BlueprintPure, Category = Nature) float GetMistAmount() const { return MistAmount; }
	/** Crown cover 0..1 from the nature map (0 if there is no map). */
	UFUNCTION(BlueprintPure, Category = Nature) float GetCanopy(const FVector& Location) const;
	/** 0..1 brightness of the current flash. */
	UFUNCTION(BlueprintPure, Category = Nature) float GetFlash() const { return Flash; }
	const FNatureStrike& GetStrike() const { return Strike; }
	float GetStrikeAge() const { return StrikeAge; }

	/** Fired with the flash. The sound arrives Strike.SoundDelay seconds later: see OnThunder. */
	UPROPERTY(BlueprintAssignable, Category = Nature) FNatureOnStrike OnLightning;
	/** Fired when the thunder reaches the camera. */
	UPROPERTY(BlueprintAssignable, Category = Nature) FNatureOnStrike OnThunder;
	UPROPERTY(BlueprintAssignable, Category = Nature) FNatureOnWeather OnWeatherChanged;

	// ---- helpers -------------------------------------------------------------------------------------------------
	static float SeasonCentre(EDinoSeason S);
	static FNatureLook WeatherLook(EDinoWeather W, float Season, float Hour = 11.f);
	static FNaturePlants SeasonPlants(float Season);
	/** Snow, ice, wetness that a season and weather have when they last for a while. */
	static FNatureSurface Equilibrium(float Season, EDinoWeather W, float Hour, float TemperatureC);
	/** Sun or moon direction (unit vector towards it) for an hour and season. */
	static FVector SunDirection(float Hour, float Season);
	static FVector MoonDirection(float Hour, float Season);
	static void DayTimes(float Season, float& Sunrise, float& Sunset);
	static float TemperatureOf(float Hour, float Season, EDinoWeather W);

	/** Force everything to be recomputed and applied now, without time passing (editor pictures). */
	UFUNCTION(BlueprintCallable, Category = Nature) void Refresh();
	/** A staged scene (Content/Data/sets.json) asks for its own morning: fields of FNatureLook by name that replace those of the weather, and a turn of the sun's path in degrees. Empty + 0 = back to normal. */
	void SetStage(const TMap<FName, float>& LookFields, float SunTurnDeg) { StageLook = LookFields; StageSunTurn = SunTurnDeg; Refresh(); }
	/** SetStage also knows SnowCover, IceCover, Frost, Wetness (0..1) and Warm (kelvin added to the white balance, minus = bluer). */
	float StageValue(const TCHAR* Name, float Default) const { const float* V = StageLook.Num() ? StageLook.Find(FName(Name)) : nullptr; return V ? *V : Default; }
	void SetDirector(ANatureDirector* D);
	UFUNCTION(BlueprintPure, Category = Nature) ANatureDirector* GetDirector() const { return Director; }
	FVector CameraLocation(FVector* OutForward = nullptr) const;
	double GetFxTime() const { return FxTime; }
	/** Vector the air has moved since the start, metres (clouds, mist and gusts ride on it). */
	FVector2D GetAirTravel() const { return AirTravel; }
	double GetWindPhase() const { return WindPhase; }
	bool LoadNatureMap(const FString& File);
	UTexture2D* GetNatureMap() const { return MapTexture; }
	/** Half size of the nature map in metres. */
	float GetMapHalfSize() const { return MapHalf; }

	// UTickableWorldSubsystem
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual bool DoesSupportWorldType(const EWorldType::Type T) const override { return T == EWorldType::Game || T == EWorldType::PIE || T == EWorldType::Editor; }
	virtual bool IsTickableInEditor() const override { return true; }
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UNatureSubsystem, STATGROUP_Tickables); }

private:
	struct FLapse { bool bOn = false; double FromH = 0, ToH = 0; float FromS = 0, ToS = 0, T = 0, Len = 1; TArray<float> Way; } Lapse; // Way: share of the time used up at each 1/240 of the hours

	UPROPERTY() TObjectPtr<ANatureDirector> Director;
	UPROPERTY() TObjectPtr<UTexture2D> MapTexture;
	TArray<FColor> MapData; int32 MapN = 0; float MapHalf = 1512.f;

	double Hours = 9.0;
	float Season = 1.5f;
	float TimeScale = 12.f;
	EDinoWeather Weather = EDinoWeather::Clear;
	FNatureLook From, Look;
	float Blend = 1, BlendLen = 1; bool bFrozenMix = false;
	EDinoWeather MixTo = EDinoWeather::Clear;
	FNatureSurface Surface;
	FNaturePlants Plants;
	bool bAuto = false; double NextAuto = 0;
	int32 Seed = 1;

	double FxTime = 0, WindPhase = 0, GameSeconds = 0;
	FVector2D AirTravel = FVector2D::ZeroVector;
	FVector2D WindDir = FVector2D(0.8, 0.6);
	float WindSpeed = 2.5f, Gust = 0;
	FVector SunDir = FVector::UpVector, MoonDir = FVector::UpVector;
	float SunElevation = 45, Daylight = 1, LightLevel = 1, Visibility = 30000, RainNoise = 0, WindNoise = 0, Temperature = 15, MistAmount = 0;

	float NextStrike = 5; int32 StrikeIndex = 0; FNatureStrike Strike; float StrikeAge = 100, Flash = 0;
	struct FPending { float T; FNatureStrike S; };
	TArray<FPending> Pending;

	TMap<FName, float> StageLook; float StageSunTurn = 0;
	float Noise1(double T, int32 Channel) const;
	void Step(float Dt);
	void StepWeather(float Dt);
	void StepSurface(double DtHours);
	void StepLightning(float Dt);
	void Derive();
	void WriteParameters();
};
