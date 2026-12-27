#pragma once
// The field journal: saved trophies and the painter of its pages. The same spread is shown on the 3D book in the camp and full screen.
#include "CoreMinimal.h"
#include "GameFramework/SaveGame.h"
#include "Core/DinoTypes.h"
#include "DinoJournal.generated.h"

struct FDinoPen;
class UTextureRenderTarget2D;
class UMaterialInstanceDynamic;
class ISlate3DRenderer;

UCLASS()
class DINOHUNTER_API UDinoJournalSave : public USaveGame
{
	GENERATED_BODY()
public:
	UPROPERTY() TArray<FDinoTrophy> Trophies;        // the best one of each species
	UPROPERTY() TArray<int32> Taken;                 // how many of each species, 7 entries
	UPROPERTY() TArray<FName> HintsSeen;
	UPROPERTY() bool bOpeningSeen = false;
};

UCLASS()
class DINOHUNTER_API UDinoJournal : public UObject
{
	GENERATED_BODY()
public:
	static constexpr int32 NumSpreads = 8;            // 0 = contents with the seven silhouettes, 1..7 = species
	static constexpr float PageW = 1280.f;
	static constexpr float PageH = 1600.f;

	void Load();
	void Save();
	void Reset();
	/** Returns true if it is the first or a better one: the page has to be written. */
	bool Add(const FDinoTrophy& T);
	const FDinoTrophy* Find(EDinoSpecies S) const;
	int32 Num() const { return Data ? Data->Trophies.Num() : 0; }

	/** Spread -> render target (2560 x 1600). Fill = seconds since the page began to be written, < 0 = as it is. */
	UTextureRenderTarget2D* Render(int32 Spread, float Fill, int32 Slot);
	static constexpr float FillSeconds = 11.5f;

	UPROPERTY() TObjectPtr<UDinoJournalSave> Data;
	bool bCanSave = true;

	/** Click areas of the contents page, spread coordinates (design units 2560 x 1600). */
	static FBox2D Cell(int32 Species);

private:
	UPROPERTY() TObjectPtr<UTextureRenderTarget2D> RT[2];
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> Plates;
	TSharedPtr<ISlate3DRenderer, ESPMode::ThreadSafe> Renderer;
	TSharedPtr<class SDinoSpread> Widget[2];
	FString Painted[2];
	uint64 LastSpreadFrame[2] = {};
	int32 Pass[2] = {};

	friend class SDinoSpread;
	void Paint(FDinoPen& P, int32 Spread, float Fill, int32 Slot);
	void PaintContents(FDinoPen& P);
	void PaintSpecies(FDinoPen& P, EDinoSpecies S, float Fill, int32 Slot);
	void Plate(FDinoPen& P, EDinoSpecies S, float X, float Y, float W, float Ink, float Wash, float Pencil, int32 Slot);
};
