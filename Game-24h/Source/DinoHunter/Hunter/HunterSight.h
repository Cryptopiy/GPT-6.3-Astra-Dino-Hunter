#pragma once
#include "CoreMinimal.h"
#include "UObject/StrongObjectPtr.h"

class ADinosaur;
class ADinoHunterPawn;

/** What an eye really gets of an animal: two small depth pictures, the animal alone and the animal in the wood. Every leaf, fern and trunk counts as it is drawn.
 *  Only the autopilot uses it (a few times a second), a person at the keyboard never pays for it. */
struct FHunterSight
{
	/** 0..1 share of the silhouette that is open from EyeAt; -1 = cannot tell (no renderer) */
	float Share(ADinoHunterPawn* P, const FVector& EyeAt, ADinosaur* D);
	~FHunterSight();
private:
	bool Take(TArray<FFloat16Color>& Out);
	TWeakObjectPtr<class USceneCaptureComponent2D> Eye;
	TStrongObjectPtr<class UTextureRenderTarget2D> Target;
};
