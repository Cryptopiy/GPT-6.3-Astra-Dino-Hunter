#pragma once
// The little the body needs to know about the world. Uses the subsystems of the other teams when they are in the build.
#include "CoreMinimal.h"
#include "Core/DinoTypes.h"

struct FDinoGround { float Z = 0.f; FVector Normal = FVector::UpVector; EDinoSurface Surface = EDinoSurface::Grass; float WaterDepth = 0.f; bool bValid = false; };

namespace DinoWorld
{
	FDinoGround GroundAt(const UWorld* W, const FVector& P, const AActor* Ignore = nullptr);
	float WaterDepth(const UWorld* W, const FVector& P);
	/** Height of the ground / water surface, cm; callable from animation workers. */
	double HeightAnyThread(const UWorld* W, double X, double Y);
	double WaterAnyThread(const UWorld* W, double X, double Y);
	void WaterLeg(const UWorld* W, const FVector& P, float Radius, const FVector& Velocity);
	void WaterSplash(const UWorld* W, const FVector& P, float Radius, float Speed, const FVector& Dir);
	void Tremor(const UWorld* W, const FVector& P, float Strength);
	void Trample(const UWorld* W, const FVector& P, float Radius, const FVector& Dir, float Strength, float Wet);
	/** 0..1 from MPC_Nature */
	float Nature(const UWorld* W, FName Name, float Default);
	FVector ViewPoint(const UWorld* W);
	/** Blow on the hunter; false when the actor is not a hunter. */
	bool HitHunter(AActor* Victim, AActor* By, const FVector& Impulse, float Severity);
}
