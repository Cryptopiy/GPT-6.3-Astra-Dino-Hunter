// Fixed little scripts for the body: used by the headless test (-run=DinoBodyTest), by -TestBody=<name> in the game and by the showcase.
#pragma once

#include "CoreMinimal.h"
#include "DinoBody.h"

struct DINOCREATURE_API FDinoBodyTest
{
	/** walk, fast, trot, run, gears, turn, spot, stop, back, slope, down, bumps, wade, limp, drink, graze, alert, call, threat, paw, attack, shake, scratch, lie, flinch, die, acts */
	static TArray<FString> Names();
	static float Seconds(const FString& Test, const FDinoSpeciesData& D);
	/** Ground shape of the test; Origin stays. */
	static void SetGround(const FString& Test, const FDinoSpeciesData& D, FDinoGroundProbe& G);
	/** Fills the command for the time T since the start. YawDeg: start direction. Returns false when the test is over. */
	static bool Drive(const FString& Test, float T, float YawDeg, const FDinoBody& B, FDinoMotionCommand& C);
	/** One act after another with pauses: used by the showcase. Returns the name of the current part. */
	static FString DriveActs(float T, float YawDeg, const FDinoBody& B, FDinoMotionCommand& C);
	static float ActsSeconds();
};
