#pragma once
#include "CoreMinimal.h"
template<class F> void ParallelFor(int32 n, F f) { for (int32 i = 0; i < n; ++i) f(i); }
