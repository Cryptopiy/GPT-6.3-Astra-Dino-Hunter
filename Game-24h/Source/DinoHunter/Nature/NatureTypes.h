#pragma once
#include "CoreMinimal.h"
#include "NatureTypes.generated.h"

/** Everything the weather controls directly. All members are floats and blend one by one. */
USTRUCT(BlueprintType)
struct DINOHUNTER_API FNatureLook
{
	GENERATED_BODY()
	// low and middle clouds (volumetric)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float Cover = 0.32f;        // 0 none .. 1 closed
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float CloudDensity = 1.0f;  // extinction multiplier
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float CloudBottom = 1.9f;   // km above the lake
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float CloudHeight = 1.7f;   // km thick
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float CloudType = 1.0f;     // 0 flat layer .. 1 heaped
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float CloudErosion = 0.55f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float CloudDark = 0.0f;     // absorption, storm bases
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float Cirrus = 0.35f;       // amount of high clouds in the sky dome
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Clouds) float Alto = 0.3f;          // their kind: 0 thin fibres .. 1 altocumulus fields
	// air
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Air) float Fog = 0.00155f;           // extinction per metre*100 at lake level (height fog density)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Air) float FogFalloff = 0.135f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Air) float Haze = 0.00022f;          // second, high reaching layer
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Air) float Mist = 1.0f;             // strength of the low mist banks when the hour allows them
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Air) float SlopeCloud = 0.0f;       // cloud wisps hanging on the slopes
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Air) float Aerosol = 1.0f;          // Mie scale of the sky
	// falling water
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Precipitation) float Rain = 0.0f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Precipitation) float SnowFall = 0.0f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Precipitation) float Lightning = 0.0f; // strikes per minute
	// wind
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Wind) float Wind = 2.5f;            // m/s
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Wind) float Gusts = 0.45f;          // 0..1
	// photography
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Grade) float ExposureBias = 0.0f;   // EV, + = brighter
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Grade) float Saturation = 1.0f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Grade) float Contrast = 1.0f;

	static constexpr int32 Num = 23;
	const float* Data() const { return &Cover; }
	float* Data() { return &Cover; }
};
static_assert(sizeof(FNatureLook) == FNatureLook::Num * sizeof(float), "FNatureLook must stay a plain list of floats");

/** State of the ground. Changes with weather history measured in game hours. */
USTRUCT(BlueprintType)
struct DINOHUNTER_API FNatureSurface
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadWrite, Category = Nature) float Wetness = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float Puddles = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float SnowCover = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float Frost = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float IceCover = 0;
};

/** Colours and amounts of living things for a season. */
USTRUCT(BlueprintType)
struct DINOHUNTER_API FNaturePlants
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadWrite, Category = Nature) float SpringTint = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float AutumnTint = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float LeafFall = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float GrassDry = 0;
	UPROPERTY(BlueprintReadWrite, Category = Nature) float FernDead = 0;
};

/** One lightning flash. */
USTRUCT(BlueprintType)
struct DINOHUNTER_API FNatureStrike
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly, Category = Nature) FVector Ground = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = Nature) FVector Cloud = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = Nature) float Distance = 0;       // metres from the camera
	UPROPERTY(BlueprintReadOnly, Category = Nature) float SoundDelay = 0;     // seconds until the thunder reaches the camera
	UPROPERTY(BlueprintReadOnly, Category = Nature) float Strength = 1;       // 0..1
	UPROPERTY(BlueprintReadOnly, Category = Nature) bool bToGround = true;    // false: flash inside the cloud, no visible bolt
	UPROPERTY(BlueprintReadOnly, Category = Nature) int32 Seed = 0;
};
