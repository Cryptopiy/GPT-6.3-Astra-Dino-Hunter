#pragma once
#include "CoreMinimal.h"

/** Every random decision of the game comes from here. Streams are independent of each other and of call order elsewhere:
 *  FRandomStream R = FDinoRandom::Stream(TEXT("herd"), HerdIndex);  */
struct DINOHUNTER_API FDinoRandom
{
	static void SetSeed(int32 Seed);
	static int32 GetSeed();
	static FRandomStream Stream(const TCHAR* Name, int32 Index = 0);
};
