// The one source of truth for time of day, weather, wind and season. Everybody reads it, only the game flow changes it.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoEnv.generated.h"

class UMaterialParameterCollection;
class UMaterialParameterCollectionInstance;

/** Everything that describes the air, the light and the ground right now. All values are already smoothed. */
USTRUCT()
struct DINOCORE_API FDinoEnvState
{
	GENERATED_BODY()

	// Time. The sun path is defined relative to the twin peaks (+X), see DinoEnv.cpp.
	float Hour = 8.f;              // 0..24
	float SeasonPos = 0.f;         // continuous: 0 spring, 1 summer, 2 autumn, 3 winter, wraps at 4
	int32 Day = 0;

	// Air. All 0..1 unless noted.
	float CloudCover = 0.25f;
	float CloudDark = 0.f;         // storm darkness of the cloud base
	float Fog = 0.1f;              // ground fog and mist
	float Haze = 0.25f;            // distance haze
	float Rain = 0.f;
	float SnowFall = 0.f;
	float Storm = 0.f;             // lightning activity
	float WindSpeed = 2.f;         // m/s, slow average
	float WindDirDeg = 40.f;       // direction the wind blows TOWARD, yaw degrees
	float Gust = 0.f;              // current gust 0..1, changes in seconds

	// Ground memory: these lag behind the weather.
	float Wetness = 0.f;
	float Puddles = 0.f;
	float SnowCover = 0.f;
	float Ice = 0.f;               // lake margin ice
	float TemperatureC = 12.f;

	// Vegetation, derived from the season.
	float LeafAmount = 1.f;        // broadleaf crowns: 0 bare, 1 full
	float LeafAge = 0.f;           // 0 fresh spring green, 1 deep summer green, 2 autumn gold, 3 brown
	float GrassDry = 0.f;          // 0 green, 1 straw
	float FernAge = 0.f;           // 0 green, 1 rust, >1 collapsed
	float Bloom = 0.f;             // meadow flowers
	float FallenLeaves = 0.f;

	// Lightning flash brightness right now, 0..1, and the azimuth it comes from.
	float Flash = 0.f;
	float FlashYawDeg = 0.f;

	// Derived sun and moon.
	FVector SunDir = FVector(0, 0, 1);    // from the ground toward the sun
	FVector MoonDir = FVector(0, 0, -1);
	float SunElevationDeg = 30.f;
	float DayLight = 1.f;          // 0 night .. 1 day, for behaviour and sound

	FVector WindVectorMS() const
	{
		const float R = FMath::DegreesToRadians(WindDirDeg);
		return FVector(FMath::Cos(R), FMath::Sin(R), 0.f) * WindSpeed;
	}
	EDinoSeason Season() const { return (EDinoSeason)(FMath::RoundToInt(SeasonPos) & 3); }
	bool IsNight() const { return SunElevationDeg < -4.f; }
};

UCLASS()
class DINOCORE_API UDinoEnvSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoEnvSubsystem* Get(const UObject* WorldContext);
	static const FDinoEnvState& State(const UObject* WorldContext);

	/** Jumps to these conditions at once, including wetness and snow that such weather would have left. */
	void SetNow(float Hour, EDinoWeather Weather, EDinoSeason Season, int32 Seed);
	/** Weather changes over the given number of game seconds. */
	void BlendWeather(EDinoWeather Weather, float Seconds);
	void BlendSeason(float SeasonPos, float Seconds);
	/** Camp rest and time-lapse: runs time forward to the target in RealSeconds; weather and season arrive with it. */
	void FastForward(float ToHour, EDinoWeather Weather, EDinoSeason Season, float RealSeconds);
	bool IsFastForwarding() const { return FastLeft > 0.f; }

	/** Game hours per real second. 24 h takes 48 minutes by default. */
	float HoursPerSecond = 0.5f / 60.f;
	/** Weather may change on its own (normal play). Off in command-line scenes with an explicit -Weather. */
	bool bAutoWeather = false;
	bool bFreezeTime = false;
	EDinoWeather CurrentWeather() const { return Weather; }

	/** Fires when a bolt strikes: distance in metres is used for the thunder delay. */
	DECLARE_MULTICAST_DELEGATE_TwoParams(FOnLightning, FVector /*Position*/, float /*Power*/);
	FOnLightning OnLightning;
	void TriggerLightning(const FVector& Position, float Power);

	/** Wind at a point: average plus travelling gusts, m/s. The same formula drives the plants in Shaders/DinoWind.ush. */
	FVector WindAt(const FVector& Pos, double Time) const;

	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override;

	FDinoEnvState S;

private:
	struct FTargets { float Cloud, Dark, Fog, Haze, Rain, Snow, Storm, Wind; };
	static FTargets TargetsFor(EDinoWeather W, EDinoSeason Season);
	void ApplyWeather(const FTargets& T, float Alpha);
	void DeriveSeason();
	void DeriveSun();
	void Accumulate(float GameSeconds);
	void PushParameters();

	EDinoWeather Weather = EDinoWeather::Clear;
	FTargets From{}, To{};
	float BlendT = 1.f, BlendLen = 1.f;
	float SeasonFrom = 0.f, SeasonTo = 0.f, SeasonT = 1.f, SeasonLen = 1.f;
	float FastLeft = 0.f, FastRate = 0.f;
	float NextLightning = 5.f, FlashT = 10.f, FlashPower = 0.f;
	float AutoWeatherLeft = 600.f;
	float WindPhase = 0.f;
	// Integrated wind phases: speed changes never make plants jump. Current and previous frame, for motion vectors.
	double FlowPhase = 0.0, PrevFlowPhase = 0.0, SwayPhase = 0.0, PrevSwayPhase = 0.0;
	FRandomStream Rng;

	UPROPERTY(Transient) TObjectPtr<UMaterialParameterCollection> Mpc;
	bool bMpcTried = false;
};
