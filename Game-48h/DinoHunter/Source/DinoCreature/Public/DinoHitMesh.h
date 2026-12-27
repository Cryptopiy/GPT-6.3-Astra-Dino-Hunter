// Coarse copy of the skin (20-40 k triangles) used for exact bullet hits, wound positions and blood runs. Baked by the importer.
#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "DinoHitMesh.generated.h"

UCLASS()
class DINOCREATURE_API UDinoHitMesh : public UDataAsset
{
	GENERATED_BODY()
public:
	UPROPERTY() TArray<FVector3f> Pos;          // reference pose, component space, cm
	UPROPERTY() TArray<FVector2f> Uv;
	UPROPERTY() TArray<uint16> BoneIdx;         // 4 per vertex
	UPROPERTY() TArray<uint8> BoneW;            // 4 per vertex, sum 255
	UPROPERTY() TArray<uint32> Tri;             // 3 per triangle
	UPROPERTY() TArray<uint8> TriSlot;          // material slot
	UPROPERTY() TArray<FName> Slots;
	UPROPERTY() TArray<FName> Bones;            // order of BoneIdx
};
