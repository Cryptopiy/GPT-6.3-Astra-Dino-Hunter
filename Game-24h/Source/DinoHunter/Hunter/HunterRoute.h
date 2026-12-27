#pragma once
#include "CoreMinimal.h"

/** Short route over visible terrain only. All distances on the map are centimetres.
 * No animal locations, footprints, AI navigation or movement input are read here.
 * The player driver still handles actual keypresses, logs, trees and steps. */
struct FHunterRoute
{
    bool AimFor(const UWorld* W, const FVector& Me, const FVector& End, float Dt, FVector& Next);
    void Reset() { Nodes.Reset(); NextNode = 0; RetryIn = 0; StallTime = 0; ProgressTime = 0; }
private:
    void Plan(const UWorld* W, const FVector& Start, const FVector& End, bool bStalled);
    TArray<FVector> Nodes;
    int32 NextNode = 0;
    FVector Destination = FVector::ZeroVector, Anchor = FVector::ZeroVector;
    float RetryIn = 0, StallTime = 0, ProgressTime = 0;
};
