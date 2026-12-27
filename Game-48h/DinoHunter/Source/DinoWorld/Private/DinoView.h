// Where the picture is taken from: the camera, not the pawn (scope, bullet and free cameras included).
#pragma once

#include "CoreMinimal.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

struct FDinoView
{
	FVector Pos = FVector::ZeroVector;
	FVector Dir = FVector::ForwardVector;
	float Fov = 70.f;
	float Zoom = 1.f;      // 1 for a 70 degree view, larger in the scope
	bool bValid = false;

	static FDinoView Of(const UWorld* W)
	{
		FDinoView V;
		const APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		if (!PC || !PC->PlayerCameraManager) return V;
		V.Pos = PC->PlayerCameraManager->GetCameraLocation();
		V.Dir = PC->PlayerCameraManager->GetCameraRotation().Vector();
		V.Fov = PC->PlayerCameraManager->GetFOVAngle();
		V.Zoom = FMath::Clamp(FMath::Tan(FMath::DegreesToRadians(35.f)) / FMath::Tan(FMath::DegreesToRadians(FMath::Clamp(V.Fov, 1.f, 150.f) * 0.5f)), 0.5f, 20.f);
		V.bValid = true;
		return V;
	}
};
