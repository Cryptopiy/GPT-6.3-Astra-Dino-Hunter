#pragma once
// Noise and scent in the world. Emitters (hunter, animals, weather, bullets) call it, animal senses read it.
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DinoTypes.h"
#include "DinoStimulus.generated.h"

struct FDinoNoiseEvent
{
	EDinoNoise Type = EDinoNoise::Step;
	FVector Location = FVector::ZeroVector;
	float Loudness = 0.f;              // dB at 1 m
	TWeakObjectPtr<AActor> Source;
	double Time = 0.0;                 // world seconds
};

struct FDinoScentSource
{
	TWeakObjectPtr<AActor> Actor;
	FName Kind;                        // "Hunter", "Predator", "Carcass", "Blood", "Herbivore"
	float Strength = 1.f;              // 1 = a calm man
};

DECLARE_MULTICAST_DELEGATE_OneParam(FDinoOnNoise, const FDinoNoiseEvent&);

UCLASS()
class DINOHUNTER_API UDinoStimulusSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoStimulusSubsystem* Get(const UObject* WorldContext);

	/** Announce a sound. Animals hear it by their own rules (distance, vegetation, masking). */
	void EmitNoise(EDinoNoise Type, const FVector& Location, float LoudnessDb, AActor* Source = nullptr);

	/** Level in dB at a listener, before masking. Uses 20log10 spreading, air + vegetation absorption, wind direction. */
	float LevelAt(const FDinoNoiseEvent& Noise, const FVector& Ear) const;

	/** Background noise level at a point in dB (wind in leaves, rain, river near by). Others register providers. */
	float MaskingAt(const FVector& Ear) const;
	TFunction<float(const FVector&)> MaskingProvider;           // set by the Sound team
	TFunction<float(const FVector&, const FVector&)> CoverProvider;  // vegetation density integral between two points, set by the Foliage team
	TFunction<FVector(const FVector&)> WindProvider;            // wind vector in m/s at a point, set by the Nature team

	/** Scent: register once, the subsystem lets puffs drift with the wind. */
	void RegisterScent(AActor* Actor, FName Kind, float Strength);
	void SetScentStrength(AActor* Actor, float Strength);
	void UnregisterScent(AActor* Actor);
	/** Concentration of everything of a kind at a nose; OutFrom = where the strongest part came from (upwind estimate). */
	float SmellAt(const FVector& Nose, FName Kind, FVector* OutUpwind = nullptr, const AActor* Ignore = nullptr) const;

	FVector WindAt(const FVector& P) const;
	const TArray<FDinoNoiseEvent>& RecentNoises() const { return Recent; }

	FDinoOnNoise OnNoise;

	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoStimulusSubsystem, STATGROUP_Tickables); }

private:
	struct FPuff { FVector Pos; float Age; float Strength; FName Kind; TWeakObjectPtr<AActor> Actor; };
	TArray<FDinoNoiseEvent> Recent;
	TArray<FDinoScentSource> Scents;
	TArray<FPuff> Puffs;
	float PuffTimer = 0.f;
	int32 PuffCounter = 0;
};
