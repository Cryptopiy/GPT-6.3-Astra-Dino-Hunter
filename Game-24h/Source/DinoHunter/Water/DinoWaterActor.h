#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DinoWaterActor.generated.h"

class UStaticMesh;
class UStaticMeshComponent;
class UMaterialInterface;

/** Put one into a map: the water surfaces of that map and the data file that belongs to them. Script: Scripts/ue/water/place_water.py */
UCLASS()
class DINOHUNTER_API ADinoWater : public AActor
{
	GENERATED_BODY()
public:
	ADinoWater();
	/** Relative to Content/ */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Water) FString DataFile = TEXT("Data/water.bin");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Water) TArray<TObjectPtr<UStaticMesh>> Meshes;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Water) TObjectPtr<UMaterialInterface> Material;
	/** Make the surface components again from Meshes and Material */
	UFUNCTION(BlueprintCallable, CallInEditor, Category = Water) void Rebuild();
	virtual void PostRegisterAllComponents() override;
private:
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Surfaces;
};
