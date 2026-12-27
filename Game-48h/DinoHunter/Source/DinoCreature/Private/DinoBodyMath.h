// Tiny shared helpers of the body files. Prefixed, because unity builds put many files into one.
#pragma once
#include "CoreMinimal.h"
inline float DbSat(float X) { return FMath::Clamp(X, 0.f, 1.f); }
