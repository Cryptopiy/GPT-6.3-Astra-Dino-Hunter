// Our own global shaders: ripple field, footprint window, wave textures. Loaded at PostConfigInit because shader types must
// exist before the engine compiles the global shader map. No gameplay code here. All functions are called on the game thread.
#pragma once

#include "CoreMinimal.h"

class UTexture2D;
class UTextureRenderTarget2D;

/** One quad of Shaders/DinoStamps.usf. */
struct FDinoStamp
{
	FVector4f A;   // centre xy, half size xy; 0..1 of the window
	FVector4f B;   // cos, sin, atlas cell, kind
	FVector4f C;
};

struct FDinoRippleState;

struct FDinoRippleFrame
{
	int32 Steps = 1;
	FIntPoint Scroll = FIntPoint::ZeroValue;
	bool bReset = false;
	float WaveSpeed = 130.f;   // cm/s
	float CellCm = 5.f;
	float Dt = 1.f / 60.f;
	float DampPerSecond = 0.55f;
	float FoamLife = 1.6f;     // seconds
	TArray<FDinoStamp> Splats;
};

struct FDinoWave { float N, M, Phase, Amp; };

struct DINOGPU_API FDinoGpu
{
	static constexpr int32 RippleRes = 1024;
	static TSharedPtr<FDinoRippleState, ESPMode::ThreadSafe> NewRippleState();
	static void StepRipples(TSharedPtr<FDinoRippleState, ESPMode::ThreadSafe> State, UTextureRenderTarget2D* Out, FDinoRippleFrame&& Frame);
	/** Draws prints, trample and blood; every channel keeps the maximum. */
	static void DrawTracks(UTextureRenderTarget2D* Target, UTexture2D* Atlas, int32 AtlasGrid, bool bClear, TArray<FDinoStamp>&& Stamps);
	/** Target: RGBA16f with mips and UAV, square. */
	static void DrawWaves(UTextureRenderTarget2D* Target, float TileCm, float Sharp, TArray<FDinoWave>&& Waves);
};
