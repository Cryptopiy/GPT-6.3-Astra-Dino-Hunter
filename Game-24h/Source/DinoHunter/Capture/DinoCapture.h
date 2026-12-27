#pragma once
#include "CoreMinimal.h"

/** What game code may ask from the recorder (-Record / -Shot). Everything is a harmless no-op in a normal game. Game thread only. */
struct DINOHUNTER_API FDinoCapture
{
	/** The game runs for a clip or a picture: fixed time step, no person at the keyboard. */
	static bool IsCapturing();
	/** Clip frame of the running tick: negative before the first recorded frame. */
	static int64 Frame();
	/** The scene is not ready (loading, spawning over several frames): warm-up does not begin until Release. Time almost stands still meanwhile. */
	static void Hold(FName Reason);
	static void Release(FName Reason);
	/** Ends the clip earlier than -Seconds, e.g. a showcase that has shown everything. */
	static void Finish(float AfterSeconds = 0.f);
};
