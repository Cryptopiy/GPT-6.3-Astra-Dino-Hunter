// Editor functions for the reserve map: unreal.DinoWorldLibrary.*   Usage: Docs/TERRAIN.md
#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "DinoWorldLibrary.generated.h"

class ALandscape;
class UMaterialInterface;

UCLASS()
class UDinoWorldLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Builds (or rebuilds) the landscape of the open level from height.npy (float32 [x][y] metres) and layers.npy (uint8 [layer][x][y]).
	 *  The old landscape actor is replaced; its material is kept when Material is null. LayerInfos: /Game/World/Layers/LI_<name>. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static ALandscape* BuildLandscape(const FString& HeightNpy, const FString& LayersNpy, const TArray<FString>& LayerNames, float StepCm, UMaterialInterface* Material, bool bNanite = true);

	/** false while Nanite meshes of the landscape are still being built */
	UFUNCTION(BlueprintCallable, Category = "Dino") static bool IsLandscapeReady(ALandscape* Landscape);

	/** z of the landscape collision at world points (cm); -1e9 where nothing was hit. Y of the result is the surface type of the physical material */
	UFUNCTION(BlueprintCallable, Category = "Dino") static TArray<FVector2D> TraceGround(ALandscape* Landscape, const TArray<FVector2D>& Points);

	/** Compares the C++ reader with samples: returns "x y height water depth surface zone trail shore canopy" per point (cm) */
	UFUNCTION(BlueprintCallable, Category = "Dino") static TArray<FString> QueryWorldMap(const TArray<FVector2D>& Points, bool bReload = true);
};
