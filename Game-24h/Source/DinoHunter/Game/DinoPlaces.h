#pragma once
// Named places of the reserve (Docs/WORLD.md): where a scene stands and looks.
#include "CoreMinimal.h"
#include "Capture/DinoSceneParams.h"

struct FDinoPlaceSpot { FVector Feet = FVector::ZeroVector; float Yaw = 0.f, Pitch = 0.f, ViewFov = 0.f; };

struct DINOHUNTER_API FDinoPlaces
{
	/** Hunter's feet on the ground (cm) and view direction. None = the camp. Read from Content/Data/places.json, so spots can be moved without compiling. */
	static FDinoPlaceSpot Spot(EDinoPlace Place);
	/** A good open stage for a close view of an animal at that place. */
	static FDinoPlaceSpot Stage(EDinoPlace Place);
	static float GroundZ(const UObject* Ctx, const FVector2D& P);
};
