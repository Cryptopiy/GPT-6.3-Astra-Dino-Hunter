// GPU part of the recorder: back buffer -> NV12 / P010. It lives in DinoCore because global shaders must be registered
// before the engine starts, and DinoCore is the only module that loads that early.
#pragma once

#include "CoreMinimal.h"
#include "RenderGraphFwd.h"

namespace DinoRec
{
	/** Bytes of one frame. Width must be a multiple of 4, height of 2. */
	inline uint32 FrameBytes(FIntPoint Size, bool bTenBit) { return uint32(Size.X) * uint32(Size.Y) * 3u / 2u * (bTenBit ? 2u : 1u); }

	DINOCORE_API FRDGBufferRef AddConvertPass(FRDGBuilder& GraphBuilder, FRDGTextureRef Source, FIntPoint Size, bool bTenBit);
}
