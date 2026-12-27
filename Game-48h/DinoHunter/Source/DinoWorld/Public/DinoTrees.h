// How trees are drawn: Nanite assemblies in instanced components, bent by DynamicWind near the viewer.
// The decision and the measurements behind it: Docs/status/trees.md.
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoTrees.generated.h"

class UPrimitiveComponent;
class UTexture;
class UTransformProviderData;

/** Feeds DynamicWind from UDinoEnvSubsystem and keeps the distance at which trees move independent of the zoom. */
UCLASS()
class DINOWORLD_API UDinoTreeWindSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

	/** Trees whose bounding sphere has this radius move up to MoveDistance (metres). Larger trees move farther, smaller ones less. */
	float MoveRadius = 14.f;
	/** 70 in play, 250 for recording. */
	float MoveDistance = 70.f;

private:
	UPROPERTY(Transient) TObjectPtr<UTexture> WindTexture;
	bool bTried = false;
	float Amplitude = -1.f;
};

/** Settings of one tile of trees. */
struct FDinoTreeTile
{
	UObject* Mesh = nullptr;                    // USkeletalMesh (assembly with wind) or UStaticMesh (assembly without)
	TArray<FTransform> Trees;                   // world transforms
	TArray<float> Custom;                       // FloatsPerTree values for every tree, read by the materials (see Docs/status/trees.md)
	int32 FloatsPerTree = 0;
	int32 CullCm = 0;
	UStaticMesh* Occluder = nullptr;            // hidden crown shape that darkens the forest for Lumen
};

namespace DinoTrees
{
	/** Creates and registers the component(s) of one tile. Owner only keeps them alive; keep tiles at 128-512 m. */
	DINOWORLD_API UPrimitiveComponent* AddTile(AActor* Owner, const FDinoTreeTile& Tile, UPrimitiveComponent** OutOccluder = nullptr);
}
