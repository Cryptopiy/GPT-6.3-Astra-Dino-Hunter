#pragma once
#include "Core/DinoTypes.h"

// Typed segments survive the trip from collision to journal. Keep the
// distinction between a fully stopped shot and one that passed a plate.
namespace DinoContact
{
inline bool Plate(const FDinoShotRecord& R)
{
	return R.Path.Num() && R.Path[0].Organ == EDinoOrgan::Armour;
}
inline bool Held(const FDinoShotRecord& R)
{
	return Plate(R) && R.Path.Num() == 1 && !R.bExit && !R.bDeflected;
}
inline bool Superficial(const FDinoShotRecord& R)
{
	return R.bDeflected || Held(R);
}
}
