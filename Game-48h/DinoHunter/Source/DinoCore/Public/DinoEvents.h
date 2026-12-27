// Noises, scent sources, shots and other things that animals, sound and the recorder react to.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoEvents.generated.h"

UENUM()
enum class EDinoNoise : uint8 { Step, Brush, Splash, Shot, Impact, Bolt, Call, AlarmCall, Fall, Thunder, Voice, Count UMETA(Hidden) };

/** A sound in the world as animals perceive it. RadiusM: distance at which a relaxed animal with average hearing can just notice it in still air. */
struct FDinoNoise
{
	EDinoNoise Kind = EDinoNoise::Step;
	FVector Pos = FVector::ZeroVector;
	float RadiusM = 10.f;
	EDinoSpecies Species = EDinoSpecies::None;   // None: the player
	uint32 SourceId = 0;
	double Time = 0.0;
};

/** What animals can know about the hunter. Written by the player character every frame. */
struct FDinoHunterInfo
{
	bool bPresent = false;
	bool bAlive = true;
	FVector Feet = FVector::ZeroVector;
	FVector Eye = FVector::ZeroVector;
	FVector Velocity = FVector::ZeroVector;
	float HeightCm = 180.f;       // current silhouette height: standing, crouched, prone
	float Exposure = 1.f;         // 0 hidden in vegetation .. 1 in the open
	bool bAiming = false;
	bool bTorch = false;
	double LastShotTime = -1000.0;
	FVector LastShotPos = FVector::ZeroVector;
};

/** A line in events.json. */
struct FDinoLogEvent
{
	double TimeSec = 0.0;        // since the first recorded frame (or since the scene start)
	FString Type;                // alarm, shot, hit, miss, attack, death, player_death, call, event...
	FString Species;
	FVector Pos = FVector::ZeroVector;
	FString Text;
	float Value = 0.f;
};

UCLASS()
class DINOCORE_API UDinoEventSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoEventSubsystem* Get(const UObject* WorldContext);

	DECLARE_MULTICAST_DELEGATE_OneParam(FOnNoise, const FDinoNoise&);
	FOnNoise OnNoise;
	void EmitNoise(EDinoNoise Kind, const FVector& Pos, float RadiusM, EDinoSpecies Species = EDinoSpecies::None, uint32 SourceId = 0);

	FDinoHunterInfo Hunter;

	/** Time-coded log used by events.json. */
	void Log(const FString& Type, EDinoSpecies Species, const FVector& Pos, const FString& Text = FString(), float Value = 0.f);
	void StartClock();
	double Clock() const;
	const TArray<FDinoLogEvent>& Events() const { return LogEvents; }
	bool SaveEvents(const FString& JsonFile, int32 Fps, const FString& VideoFile) const;

	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override;

private:
	TArray<FDinoLogEvent> LogEvents;
	double ClockStart = 0.0;
};
