#pragma once
// Footprints and blood that stay in the world, visible and readable. Owner: fx team (agreed interface, keep the signatures).
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DinoTypes.h"
#include "DinoTracks.generated.h"

class UDecalComponent;
class UMaterialInterface;

struct FDinoTrack
{
	int32 Id = 0;
	bool bHunter = false;
	EDinoSpecies Species = EDinoSpecies::Triceratops;
	int32 AnimalId = 0;
	bool bLeft = false;
	bool bFore = false;                // fore foot of a four-legged walker
	FVector Location = FVector::ZeroVector;
	FVector Normal = FVector::UpVector;
	float Yaw = 0.f;                   // walking direction
	float Length = 0.f;                // cm
	float Speed = 0.f;                 // m/s when it was made
	EDinoSurface Surface = EDinoSurface::Mud;
	float Depth = 0.f;                 // 0..1 how clear it is (soft ground, weight); 0 = the subsystem decides
	double Time = 0.0;                 // world seconds
};

struct FDinoBloodMark
{
	int32 Id = 0;
	int32 AnimalId = 0;
	FVector Location = FVector::ZeroVector;
	FVector Normal = FVector::UpVector;
	float Amount = 0.f;                // ml
	bool bFroth = false;               // pink lung blood
	double Time = 0.0;
	// ---- additions, optional
	EDinoOrgan Organ = EDinoOrgan::None;   // where it comes from, for the text
	FVector Direction = FVector::ZeroVector; // way of the animal: drops get a tail, brushed plants a smear
	bool bSmear = false;                   // brushed off on a leaf, trunk, tall grass
	EDinoSurface Surface = EDinoSurface::ForestFloor;  // what it falls on: earth soaks it up, it shines on stone
};

/** Game hours, rain hours and snowfall hours since the start: the wear of a track is the difference to the values at its birth. */
struct FDinoWearClock { double Hours = 0.0, Rain = 0.0, Snow = 0.0; };

UCLASS()
class DINOHUNTER_API UDinoTrackSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoTrackSubsystem* Get(const UObject* WorldContext);

	/** Visible depth depends on surface, wetness and mass; old tracks fade, rain and snowfall fill them. */
	int32 AddTrack(FDinoTrack Track);
	/** Marks of one animal closer than ~20 cm run together: the pool grows. */
	int32 AddBlood(FDinoBloodMark Mark);

	/** The pointers stay valid until the next Add or Tick. */
	const FDinoTrack* NearestTrack(const FVector& P, float RadiusCm, bool bAnimalsOnly = true) const;
	const FDinoBloodMark* NearestBlood(const FVector& P, float RadiusCm) const;
	/** Furthest recent sign visible in a short search of the ground, with the
	 * running ID shared by drops and prints. Never returns an animal position. */
	bool NextSign(int32 AnimalId, int32 After, const FVector& P, const FVector& Heading, float Range,
	              int32& Id, FVector& Spot, FVector& Direction, bool& bBlood) const;
	/** All tracks of one animal, newest last (AI may follow the hunter's own track too: AnimalId -1). */
	void TrailOf(int32 AnimalId, TArray<FDinoTrack>& Out, int32 Max = 64) const;

	// ---- additions
	/** What a hunter reads out of it. */
	FString DescribeTrack(const FDinoTrack& Track, bool bEnglish = false) const;
	FString DescribeBlood(const FDinoBloodMark& Mark, bool bEnglish = false) const;
	/** 0 fresh .. 1 gone */
	float WearOf(const FDinoTrack& Track) const;
	float HoursSince(const FDinoTrack& Track) const;
	float HoursSince(const FDinoBloodMark& Mark) const;
	/** Small crater of a bullet in soft ground. */
	void AddCrater(const FVector& Location, const FVector& Normal, float SizeCm, EDinoSurface Surface);
	/** Number of blood marks of the animal within a radius (for a blood trail). */
	int32 CountTracks() const { return Tracks.Num(); }
	int32 CountBlood() const { return Blood.Num(); }
	int32 CountShown() const { return Shown.Num() + ShownBlood.Num(); }

	/** Editor and tests. */
	void Advance(float Dt, const FVector& Camera);
	void ClearAll();
	void SkipHours(double Hours, double Rain, double Snow) { Clock.Hours += Hours; Clock.Rain += Rain; Clock.Snow += Snow; bDirty = true; }

	virtual void Tick(float DeltaTime) override;
	virtual void Deinitialize() override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoTrackSubsystem, STATGROUP_Tickables); }

private:
	struct FTrackExtra { FDinoWearClock Born; float Water = 0.f; float Snow = 0.f; float Seed = 0.f; float Clear = 1.f; bool bCrater = false; };
	struct FBloodExtra { FDinoWearClock Born; float Seed = 0.f; uint8 Shape = 0; float Grown = 1.f; };
	struct FBeaten { FVector P; FVector N; float Weight = 0.f; EDinoSurface Surface = EDinoSurface::Mud; FDinoWearClock Born; float Seed = 0.f; };

	TArray<FDinoTrack> Tracks;       TArray<FTrackExtra> Extra;        // same index; Ids grow, so an Id is found by bisection
	TArray<FDinoBloodMark> Blood;    TArray<FBloodExtra> BloodExtra;
	TMap<FIntPoint, TArray<int32>> Grid, BloodGrid;                       // Ids per 4 m cell
	TMap<FIntPoint, FBeaten> Ground;                                       // 1.2 m cells
	int32 NextId = 1;
	FDinoWearClock Clock;
	double LastGameSeconds = -1.0;
	float ViewAge = 0.f; bool bDirty = true;
	FVector LastView = FVector(1e12);

	UPROPERTY() TObjectPtr<AActor> Holder;
	UPROPERTY() TArray<TObjectPtr<UDecalComponent>> Pool;
	UPROPERTY() TObjectPtr<UMaterialInterface> TrackMat;
	UPROPERTY() TObjectPtr<UMaterialInterface> BloodMat;
	UPROPERTY() TObjectPtr<UMaterialInterface> BeatenMat;
	TArray<int32> FreePool;
	TMap<int32, int32> Shown, ShownBlood; TMap<FIntPoint, int32> ShownGround;   // Id -> pool index

	int32 IndexOf(int32 Id) const; int32 BloodIndexOf(int32 Id) const;
	float WearAt(int32 Index) const; float BloodWearAt(int32 Index) const;
	int32 Take(UMaterialInterface* Mat); void Release(int32 PoolIndex);
	void Place(int32 PoolIndex, const FVector& P, const FVector& N, float Yaw, float Half, float HalfDepth, int32 Order, const FLinearColor& Data);
	void Show(int32 Index); void ShowBlood(int32 Index);
	FLinearColor PackTrack(int32 Index) const; FLinearColor PackBlood(int32 Index) const;
	void Refresh(const FVector& Camera);
	void Prune();
	bool Ready();
	float HalfSizeOf(int32 Index) const;
};
