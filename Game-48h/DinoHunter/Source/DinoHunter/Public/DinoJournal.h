// The hunting journal: seven species, one page each. Data model, saving and the open/close state of the book.
// The look of the pages is made elsewhere: register a widget factory in UDinoJournal::MakeView (see Docs/status/game.md).
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "DinoBullet.h"
#include "GameFramework/SaveGame.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "DinoJournal.generated.h"

class ADinoAnimal;
class SWidget;
class UTexture2D;
struct FDinoShotRecord;

/** The best trophy of one species. */
USTRUCT()
struct DINOHUNTER_API FDinoTrophy
{
	GENERATED_BODY()
	UPROPERTY() EDinoSpecies Species = EDinoSpecies::Triceratops;
	UPROPERTY() bool bTaken = false;
	UPROPERTY() int32 Count = 0;             // how many of this species in total
	UPROPERTY() float WeightKg = 0.f;
	UPROPERTY() float LengthM = 0.f;
	UPROPERTY() float DistanceM = 0.f;       // of the deciding shot
	UPROPERTY() float Score = 0.f;           // 0..100
	UPROPERTY() int32 Shots = 0;             // hits that this animal took
	UPROPERTY() float TrackedM = 0.f;        // how far it ran after the first hit
	UPROPERTY() bool bMale = false;
	UPROPERTY() float Age = 1.f;
	UPROPERTY() int32 ColorVariant = 0;
	// When and where.
	UPROPERTY() int32 Day = 0;
	UPROPERTY() float Hour = 0.f;
	UPROPERTY() EDinoSeason Season = EDinoSeason::Spring;
	UPROPERTY() EDinoWeather Weather = EDinoWeather::Clear;
	UPROPERTY() EDinoPlace Place = EDinoPlace::Lake;
	// The deciding bullet inside the body, in the frame of the standing animal at the moment of the hit:
	// X 0 (tail tip) .. 1 (muzzle), Y -1 (left side) .. 1 (right side), Z 0 (soles) .. 1 (highest point).
	UPROPERTY() FVector Entry = FVector::ZeroVector;
	UPROPERTY() FVector Exit = FVector::ZeroVector;
	UPROPERTY() bool bExited = false;
	UPROPERTY() TArray<uint8> Zones;         // EDinoHitZone in order

	/** "лёгкие, сердце, навылет" */
	FString PathText() const;
	/** "Бронза", "Серебро", "Золото", "Алмаз" */
	FString Grade() const;
};

UCLASS()
class DINOHUNTER_API UDinoSave : public USaveGame
{
	GENERATED_BODY()
public:
	UPROPERTY() TArray<FDinoTrophy> Trophies;
	UPROPERTY() float Hour = 6.6f;
	UPROPERTY() float SeasonPos = 0.f;
	UPROPERTY() int32 Day = 1;
	UPROPERTY() EDinoWeather Weather = EDinoWeather::Clear;
	UPROPERTY() int32 Seed = 1;
	UPROPERTY() bool bWon = false;
	UPROPERTY() bool bStarted = false;
};

UCLASS()
class DINOHUNTER_API UDinoJournal : public UGameInstanceSubsystem
{
	GENERATED_BODY()
public:
	static UDinoJournal* Get(const UObject* WorldContext);
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;

	UTexture2D* Illustration(FName Name) const;

	// Data
	const FDinoTrophy& Entry(EDinoSpecies S) const { return Trophies[(int32)S]; }
	int32 NumTaken() const;
	bool IsComplete() const { return NumTaken() == Dino::NumSpecies; }
	/** Builds an entry from a dead animal and the deciding hit. Does not store it. */
	FDinoTrophy Describe(const ADinoAnimal& Animal, const struct FDinoKill& Kill) const;
	/** Stores the entry if it is the first or the better one. Returns true if the page changed. */
	bool Add(const FDinoTrophy& T);
	DECLARE_MULTICAST_DELEGATE_OneParam(FOnEntry, EDinoSpecies);
	FOnEntry OnEntry;

	// The book
	void Open(int32 InPage = -1);
	void Close();
	bool IsOpen() const { return bOpen; }
	int32 Page() const { return PageIndex; }                 // 0..6 = species
	void SetPage(int32 P);
	FSimpleMulticastDelegate OnBook;                          // opened, closed or page turned
	/** Set once by the author of the pages. Called each time the book opens; the widget fills the screen. */
	static TFunction<TSharedRef<SWidget>(UDinoJournal&)> MakeView;

	// Saved game
	UPROPERTY() TObjectPtr<UDinoSave> Save;
	void Reset();
	void Write();
	bool HasSave() const { return Save && Save->bStarted; }

private:
	UPROPERTY(Transient) TMap<FName, TObjectPtr<UTexture2D>> Art;
	TArray<FDinoTrophy> Trophies;
	bool bOpen = false;
	int32 PageIndex = 0;
};

/** What the hunter did to one animal. */
struct FDinoKill
{
	TWeakObjectPtr<ADinoAnimal> Animal;
	int32 Hits = 0;
	FVector FirstHitPos = FVector::ZeroVector;
	FDinoBulletHit Last;
	FVector LastFeet = FVector::ZeroVector;       // pose at the moment of the deciding hit
	float LastYawDeg = 0.f;
	double Time = 0.0;
	bool bDead = false;
	bool bInspected = false;
};
