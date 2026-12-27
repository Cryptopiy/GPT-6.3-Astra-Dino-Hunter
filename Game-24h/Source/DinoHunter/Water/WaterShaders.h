#pragma once
#include "CoreMinimal.h"
#include "RenderGraphResources.h"
#include "RendererInterface.h"

class FRHICommandListImmediate;
class FTextureRenderTargetResource;
class FTextureResource;

/** One thing that moves the water (or presses plants down). Metres. */
struct FWaterStamp
{
	FVector2f Pos = FVector2f::ZeroVector;
	float Radius = 0.2f;
	float Strength = 1.f;
	FVector2f Velocity = FVector2f::ZeroVector;
	float Foam = 0.f;
	float Type = 0.f; // water: 0 body, 1 impulse, 2 tremor. trample: wetness/blood
};

/** Everything the render thread needs for one step. Game thread fills it. */
struct FWaterFrame
{
	double Time = 0;
	float Dt = 0;
	FVector2f Center, PrevCenter;
	FVector2f WindDir = FVector2f(1, 0);
	float WindSpeed = 2.f;
	float CalmAmp = 1.f;
	bool bAmbient = true, bRipples = false, bResetRipples = false, bTrample = false, bResetTrample = false, bCaustics = true;
	float RiverAmp = 1.f;
	float FlowMapOrigin = 0.f, FlowMapSize = 0.f;
	FVector2f TrampleCenter;
	FIntPoint TrampleScroll = FIntPoint::ZeroValue;
	float TrampleDt = 0.f;
	TArray<FWaterStamp> Stamps, Tramples;
	FTextureRenderTargetResource* Wave0 = nullptr; // long waves
	FTextureRenderTargetResource* Wave1 = nullptr; // short waves
	FTextureRenderTargetResource* River = nullptr;
	FTextureRenderTargetResource* CausticLake = nullptr;
	FTextureRenderTargetResource* CausticRiver = nullptr;
	FTextureRenderTargetResource* Ripple = nullptr;     // height, slopes, foam
	FTextureRenderTargetResource* CoreRipples = nullptr; // optional RG for the others
	FTextureRenderTargetResource* Trample = nullptr;
	FTextureResource* FlowMap = nullptr;
};

/** State that lives on the render thread between frames. */
struct FWaterGpuState
{
	TRefCountPtr<IPooledRenderTarget> Ripple, Trample;
};

namespace WaterSim
{
	constexpr int32 WaveN = 256;
	constexpr int32 RippleN = 1024;
	constexpr int32 TrampleN = 1024;
	constexpr int32 CausticN = 512;
	constexpr float Wave0Tile = 17.3f, Wave1Tile = 3.07f, RiverTile = 4.1f; // metres, same numbers in Shaders/Water.ush
	constexpr float RippleSize = 51.2f, TrampleSize = 60.f;
	void Render_RenderThread(FRHICommandListImmediate& RHICmdList, const FWaterFrame& F, FWaterGpuState& State);
}
