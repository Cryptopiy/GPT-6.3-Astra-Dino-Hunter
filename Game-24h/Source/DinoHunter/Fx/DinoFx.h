#pragma once
// Short lived effects. Owner: fx team (agreed interface, keep the signatures). Water splashes and ripples are in Water/.
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Camera/CameraModifier.h"
#include "Core/DinoTypes.h"
#include "DinoFx.generated.h"

class ADinoFxActor;
struct FDinoSprite;

/** What the effects need to know about the world, read from MPC_Nature (names in Docs/NATURE_PARAMS.md). */
struct DINOHUNTER_API FDinoFxEnv
{
	float Wetness = 0.f, Puddles = 0.f, Rain = 0.f, SnowFall = 0.f, SnowCover = 0.f, Frost = 0.f, AutumnTint = 0.f, LeafFall = 0.f, GrassDry = 0.f, Daylight = 1.f;
	double GameSeconds = 0.0;
	FVector Wind = FVector(150, 50, 0);   // cm/s
	FVector SunDir = FVector(0, 0.6, 0.8);
	static FDinoFxEnv Read(const UWorld* World);
	float Dry() const { return FMath::Clamp(1.f - 1.3f * Wetness - SnowCover * 0.8f, 0.f, 1.f); }
};

enum class EDinoDebris : uint8 { Clod, Pebble, Snow, Splinter, Bark, Leaf, Needle, Grass, Twig, Drop, Blood, Fly, Count };

/** Small camera tremble from heavy steps, added to the player's camera by the subsystem itself. */
UCLASS()
class DINOHUNTER_API UDinoTremorModifier : public UCameraModifier
{
	GENERATED_BODY()
public:
	virtual bool ModifyCamera(float DeltaTime, struct FMinimalViewInfo& InOutPOV) override;
};

UCLASS()
class DINOHUNTER_API UDinoFxSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoFxSubsystem* Get(const UObject* WorldContext);

	void BulletImpact(const FVector& Location, const FVector& Normal, const FVector& BulletDirection, EDinoSurface Surface, float EnergyJ);
	/** Mist and drops at an entry or exit wound. */
	void BloodSpray(const FVector& Location, const FVector& Direction, float Amount);
	/** A foot comes down: earth crumbs, dust, snow, mud, water drops; strong ones shake leaves and puddles near by. */
	void FootFall(const FVector& Location, const FVector& Velocity, EDinoSurface Surface, float MassKg, float Impact);
	void Dust(const FVector& Location, const FVector& Velocity, float Radius, EDinoSurface Surface);
	/** Breath steam in cold air. */
	void Breath(const FVector& Nostril, const FVector& Direction, float Litres);
	void MuzzleBlast(const FTransform& Muzzle, float Smoke = 1.f);   // Smoke < 0.5: seen through the scope, only a trace of haze
	/** Leaves, twigs, bark when something big pushes through or hits a trunk. */
	void Debris(const FVector& Location, const FVector& Direction, float Amount, bool bBark);
	void DryGrassPinch(const FVector& Hand);

	// ---- additions
	/** Needles, twigs and lichen shaken out of the crowns around a point. */
	void FallingNeedles(const FVector& Around, float RadiusCm, float Amount);
	/** Flies around a carcass. Call again with the same key to move them; Count 0 removes them. */
	void SetFlies(const void* Key, const FVector& Center, const FVector& Extent, int32 Count);
	/** Fine dust that hangs in the light. */
	void Motes(const FVector& Center, float RadiusCm, int32 Count, float Seconds);
	/** Shake felt at a point (0..~1.5) and the values of the moment, for hands and rifle. */
	float TremorAt(const FVector& P) const;
	void TremorOffset(const FVector& P, FVector& OutOffset, FRotator& OutRot) const;

	/** Hooks for other areas; all optional. */
	TFunction<float()> TemperatureProvider;                               // degrees C, else guessed from frost and snow
	TFunction<void(const FVector& /*Location*/, float /*Strength 0..1*/)> TremorSink;   // Water: UWaterSubsystem::AddTremor
	TFunction<bool(const FVector& /*Location*/, const FVector& /*Velocity*/, float /*Strength*/)> SplashSink; // Water: return true when it draws the splash itself

	const FDinoFxEnv& Env() const { return EnvNow; }
	/** Editor and tests: run the simulation by hand. */
	void Advance(float Dt);
	void ClearAll();
	int32 NumSprites() const; int32 NumDebris() const;
	ADinoFxActor* Actor();
	/** Raw access for other effect classes. */
	void Sprite(const FDinoSprite& S);
	void Piece(EDinoDebris Type, const FVector& P, const FVector& V, float SizeCm, const FVector& Floor, const FVector& FloorN, float Life, const FLinearColor& Tint = FLinearColor::White, float Cell = 0.f);

	virtual void Tick(float DeltaTime) override;
	virtual void Deinitialize() override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoFxSubsystem, STATGROUP_Tickables); }

private:
	struct FTremor { FVector P; float Strength; float Age; };
	struct FFlash { TWeakObjectPtr<class UPointLightComponent> Light; float Age, Life, Peak; int32 Shown = 0; };
	TArray<FTremor> Tremors;
	TArray<FFlash> Flashes;
	FDinoFxEnv EnvNow;
	float EnvAge = 1.e9f;
	FRandomStream R;
	bool bSeeded = false;
	UPROPERTY() TObjectPtr<ADinoFxActor> FxActor;

	bool bLinked = false;
	void Link();
	void Refresh(bool bForce = false);
	FVector RandDir(const FVector& Axis, float ConeDeg);
	bool CameraPos(FVector& Out) const;
	void Clods(const FVector& P, const FVector& N, const FVector& Push, int32 Count, float Speed, float SizeCm, float Cone, EDinoSurface Surface);
	float FloorAt(const FVector& P, FVector& OutN) const;
};
