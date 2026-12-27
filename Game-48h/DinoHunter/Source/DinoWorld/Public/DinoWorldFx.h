// Marks that living things and bullets leave on the world: prints, trampled plants, ripples, splashes, dust, blood.
// Callers do not care how it is drawn. Safe to call every frame from the game thread.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoWorldFx.generated.h"

/** Shape of a print. The index selects a height stamp in the footprint atlas. */
UENUM()
enum class EDinoPrint : uint8
{
	BootLeft, BootRight, TrikeHind, TrikeFront, ParaHind, ParaFront, Rex, Raptor, PachyHind, AnkyHind, AnkyFront, Galli, TailDrag, Body,
	Count UMETA(Hidden)
};

/** A print that still exists in the world: used for reading tracks and for the deinonychus event. */
struct FDinoTrack
{
	EDinoPrint Print = EDinoPrint::BootLeft;
	EDinoSpecies Species = EDinoSpecies::None;   // None: the hunter
	FVector Pos = FVector::ZeroVector;
	float YawDeg = 0.f;
	float LengthCm = 30.f;
	float DepthCm = 2.f;
	double Time = 0.0;
	uint32 SourceId = 0;
};

struct FDinoBloodDrop
{
	FVector Pos = FVector::ZeroVector;
	float SizeCm = 4.f;
	double Time = 0.0;
	uint32 SourceId = 0;
};

UCLASS()
class DINOWORLD_API UDinoWorldFx : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoWorldFx* Get(const UObject* WorldContext);

	void AddTrack(const FDinoTrack& Track);
	/** Presses grass and ferns down in a circle; they recover in a few minutes. */
	void AddTrample(const FVector& Pos, float RadiusCm, float Strength);
	/** Rings on the water. Strength 1 is a heavy foot. */
	void AddRipple(const FVector& Pos, float RadiusCm, float Strength);
	void AddSplash(const FVector& Pos, const FVector& Velocity, float SizeCm);
	void AddDust(const FVector& Pos, EDinoSurface Surface, float SizeCm, const FVector& Velocity = FVector::ZeroVector);
	void AddImpact(const FVector& Pos, const FVector& Normal, EDinoSurface Surface, const FVector& BulletDir);
	/** Blood in the air plus a stain where it lands; bTrail marks drops that a wounded animal loses. */
	void AddBlood(const FVector& Pos, const FVector& Velocity, float SizeCm, uint32 SourceId, bool bTrail);
	void AddMuzzleSmoke(const FVector& Pos, const FVector& Dir);
	/** Trembling rings in puddles near a very heavy walker. */
	void AddGroundThump(const FVector& Pos, float MassT);
	/** For every limb that stands or moves in water, each frame: rings, bow wave, wake, foam and spray follow from the speed
	 *  relative to the current. Pos is where the limb crosses the surface, RadiusCm the radius of the limb there. */
	void AddWade(const FVector& Pos, const FVector& Velocity, float RadiusCm);

	/** Seconds of full rain since the start: marks are washed out by it. */
	double RainSeconds() const { return RainAcc; }

	const TArray<FDinoTrack>& Tracks() const { return TrackList; }
	const TArray<FDinoBloodDrop>& Blood() const { return BloodList; }

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

private:
	TArray<FDinoTrack> TrackList;
	TArray<FDinoBloodDrop> BloodList;
	double RainAcc = 0.0;
	/** Everything behind the interface: windows, ripple sources, particle pools. */
	TSharedPtr<class FDinoFxImpl> Impl;
	UPROPERTY(Transient) TArray<TObjectPtr<UObject>> Keep;
};
