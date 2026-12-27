#pragma once
// Shared types of the game. Owner: coordinator. Species, place, weather, season enums live in Capture/DinoSceneParams.h.
#include "CoreMinimal.h"
#include "Capture/DinoSceneParams.h"
#include "DinoTypes.generated.h"

UENUM(BlueprintType)
enum class EDinoSurface : uint8 { ForestFloor, Mud, Moss, Grass, Gravel, Rock, LakeBed, Water, Snow, Ice, Wood, Flesh, Bone, Armour };

UENUM(BlueprintType)
enum class EDinoNoise : uint8 { Step, Brush, Voice, AlarmCall, Shot, BulletImpact, Bolt, Branch, Splash, Thunder, BodyFall, Fight };

UENUM(BlueprintType)
enum class EDinoAlarm : uint8 { Calm, Attentive, Alarmed, Flight, Attack };

UENUM(BlueprintType)
enum class EDinoOrgan : uint8 { None, Skin, Muscle, Bone, Armour, Brain, Spine, Heart, Lung, Liver, Gut, Artery, Leg };

/** One stretch of the bullet's way through the body, in bind pose space of the animal (cm). */
USTRUCT(BlueprintType)
struct FDinoShotSegment
{
	GENERATED_BODY()
	UPROPERTY() EDinoOrgan Organ = EDinoOrgan::None;
	UPROPERTY() FName Bone;
	UPROPERTY() FVector In = FVector::ZeroVector;
	UPROPERTY() FVector Out = FVector::ZeroVector;
	UPROPERTY() float EnergyIn = 0.f;   // joules
	UPROPERTY() float EnergyOut = 0.f;
};

USTRUCT(BlueprintType)
struct FDinoShotRecord
{
	GENERATED_BODY()
	UPROPERTY() bool bHit = false;
	UPROPERTY() float Distance = 0.f;      // m, muzzle to entry
	UPROPERTY() float FlightTime = 0.f;    // s
	UPROPERTY() FVector EntryWorld = FVector::ZeroVector;
	UPROPERTY() FVector EntryNormal = FVector::UpVector;
	UPROPERTY() FVector Direction = FVector::ForwardVector;
	UPROPERTY() FName EntryBone;
	UPROPERTY() bool bExit = false;
	UPROPERTY() bool bDeflected = false;
	UPROPERTY() FVector MuzzleWorld = FVector::ZeroVector;
	UPROPERTY() TArray<FDinoShotSegment> Path;
	UPROPERTY() float GameHour = 0.f;
};

/** What the journal stores about a trophy. */
USTRUCT(BlueprintType)
struct FDinoTrophy
{
	GENERATED_BODY()
	UPROPERTY() EDinoSpecies Species = EDinoSpecies::Triceratops;
	UPROPERTY() float MassKg = 0.f;
	UPROPERTY() float LengthM = 0.f;
	UPROPERTY() float DistanceM = 0.f;
	UPROPERTY() float Score = 0.f;       // 0..100
	UPROPERTY() int32 Shots = 0;
	UPROPERTY() FString Sex;
	UPROPERTY() FString Age;
	UPROPERTY() FString Coat;
	UPROPERTY() FString Place;
	UPROPERTY() float Hour = 0.f;
	UPROPERTY() float Season = 0.f;
	UPROPERTY() TArray<FDinoShotRecord> Hits;
};
