#pragma once

#include "CoreMinimal.h"
#include "Components/SkeletalMeshComponent.h"
#include "DinoSkinMesh.generated.h"

/** Resolve the active quality before forwarding the scope's streaming query. */
UCLASS()
class UDinoSkinMesh final : public USkeletalMeshComponent
{
	GENERATED_BODY()

public:
	virtual void GetUsedTextures(TArray<UTexture*>& OutTextures, EMaterialQualityLevel::Type QualityLevel) override;
};
