#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "DinoFoliageLibrary.generated.h"

UCLASS()
class DINOHUNTEREDITOR_API UDinoFoliageLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Builds a tree from a json: trunk + parts + part instances -> one static Nanite assembly, plus its variants (bare, snow...). Format and example: Docs/FOLIAGE_TECH.md, Scripts/foliage/example_tree.py.
	 *  Updates in place. Returns the paths of the tree and its variants; raises a Python exception on error. */
	UFUNCTION(BlueprintCallable, Category = Dino) static TArray<FString> BuildTree(const FString& JsonFile, const FString& AssetPath);
	/** Description of an assembly mesh: parts, instances, triangles, bones, nanite size. */
	UFUNCTION(BlueprintCallable, Category = Dino) static FString DescribeMesh(const FString& AssetPath);
	/** Skeletal Nanite assembly -> static Nanite assembly with the same parts (test tool). StaticParts maps "SKM_X" to "X" in the same folder. */
	UFUNCTION(BlueprintCallable, Category = Dino) static bool SkeletalAssemblyToStatic(const FString& SkeletalPath, const FString& NewPath);
};
