// Editor functions for Python: unreal.DinoEditorLibrary.*  Usage: Docs/IMPORT.md
#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "DinoEditorLibrary.generated.h"

class UMaterialInterface;

UCLASS()
class UDinoEditorLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Shader jobs plus assets that are still compiling. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static int32 GetNumCompiling();

	/** Creates or updates a static mesh from a .dmesh. Returns the asset path; raises on error. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static FString ImportStaticMesh(const FString& File, const FString& AssetPath, const FString& OptionsJson = TEXT("{}"));

	/** Creates or updates a skeletal mesh (and its skeleton) from a .dmesh. Returns the asset path; raises on error. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static FString ImportSkeletalMesh(const FString& File, const FString& AssetPath, const FString& OptionsJson = TEXT("{}"));

	/** Creates or updates one UAnimSequence per animation of the file. Returns the asset paths. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static TArray<FString> ImportAnimations(const FString& File, const FString& SkeletonPath, const FString& FolderPath, const FString& OptionsJson = TEXT("{}"));

	/** Creates or updates <mesh>_Physics from a json description and assigns it to the mesh. Returns the asset path. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static FString CreatePhysicsAsset(const FString& SkeletalMeshPath, const FString& JsonFile);

	/** Creates or updates a texture from a PNG (or "solid:r,g,b[,a]", or packed "channels"). Returns the asset path; raises on error. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static FString ImportTexture(const FString& File, const FString& AssetPath, const FString& OptionsJson = TEXT("{}"));

	/** Connects a node output to any material output, also the ones Python hides: "Displacement", "PixelDepthOffset", "CustomizedUVs0", "CustomData0", ... */
	UFUNCTION(BlueprintCallable, Category = "Dino") static bool ConnectMaterialOutput(class UMaterialExpression* From, const FString& FromOutput, const FString& Property);

	/** Compile errors of a material for the running shader platform (empty = fine). Wait for the shaders first. */
	UFUNCTION(BlueprintCallable, Category = "Dino") static TArray<FString> GetMaterialErrors(UMaterialInterface* Material);
};
