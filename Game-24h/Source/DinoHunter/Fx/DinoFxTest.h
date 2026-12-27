#pragma once
// Editor Python access for pictures and tests: unreal.DinoFxTest.*  (Scripts/ue/fx_*.py)
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Core/DinoTypes.h"
#include "DinoFxTest.generated.h"

UCLASS()
class DINOHUNTER_API UDinoFxTest : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Kind: bullet blood foot dust breath muzzle debris bark pinch needles motes flies */
	UFUNCTION(BlueprintCallable, Category = "Dino") static void Emit(const UObject* World, const FString& Kind, FVector P, FVector Dir, EDinoSurface Surface, float A, float B);
	UFUNCTION(BlueprintCallable, Category = "Dino") static void Advance(const UObject* World, float Seconds, FVector Camera, float Step = 0.0167f);
	UFUNCTION(BlueprintCallable, Category = "Dino") static void Clear(const UObject* World);
	UFUNCTION(BlueprintCallable, Category = "Dino") static int32 Track(const UObject* World, EDinoSpecies Species, bool bHunter, bool bLeft, bool bFore, FVector P, FVector N, float Yaw, float Length, float Speed, EDinoSurface Surface, int32 Animal);
	UFUNCTION(BlueprintCallable, Category = "Dino") static int32 Blood(const UObject* World, FVector P, FVector N, FVector Dir, float Ml, bool bFroth, bool bSmear, int32 Animal, EDinoOrgan Organ, EDinoSurface Surface);
	UFUNCTION(BlueprintCallable, Category = "Dino") static void Skip(const UObject* World, float Hours, float Rain, float Snow);
	UFUNCTION(BlueprintCallable, Category = "Dino") static FString Describe(const UObject* World, FVector P, bool bEnglish);
	UFUNCTION(BlueprintCallable, Category = "Dino") static FString Stats(const UObject* World);
	UFUNCTION(BlueprintCallable, Category = "Dino") static FVector TremorOffset(const UObject* World, FVector P);
	/** Texture array of equal pictures (creates or updates in place). */
	UFUNCTION(BlueprintCallable, Category = "Dino") static bool MakeTextureArray(const FString& AssetPath, const TArray<class UTexture2D*>& Slices, bool bSRGB);
};
