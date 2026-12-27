#include "DinoGpu.h"
#include "CommonRenderResources.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "GenerateMips.h"
#include "GlobalShader.h"
#include "Modules/ModuleManager.h"
#include "PipelineStateCache.h"
#include "PixelShaderUtils.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "RenderingThread.h"
#include "ShaderParameterStruct.h"
#include "SystemTextures.h"
#include "TextureResource.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, DinoGpu)

DECLARE_GPU_STAT_NAMED(DinoRipples, TEXT("DinoRipples"));
DECLARE_GPU_STAT_NAMED(DinoTracks, TEXT("DinoTracks"));
DECLARE_GPU_STAT_NAMED(DinoWaves, TEXT("DinoWaves"));

class FDinoRippleStepCS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoRippleStepCS);
	SHADER_USE_PARAMETER_STRUCT(FDinoRippleStepCS, FGlobalShader);
	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, PrevState)
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, Force)
		SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutState)
		SHADER_PARAMETER(FIntPoint, Scroll)
		SHADER_PARAMETER(int32, GridSize)
		SHADER_PARAMETER(float, Dt)
		SHADER_PARAMETER(float, WaveK)
		SHADER_PARAMETER(float, Damp)
		SHADER_PARAMETER(float, FoamDecay)
		SHADER_PARAMETER(float, ForceScale)
	END_SHADER_PARAMETER_STRUCT()
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoRippleStepCS, "/DinoHunter/DinoRipple.usf", "StepCS", SF_Compute);

class FDinoRippleShadePS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoRippleShadePS);
	SHADER_USE_PARAMETER_STRUCT(FDinoRippleShadePS, FGlobalShader);
	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, PrevState)
		SHADER_PARAMETER(FIntPoint, Scroll)
		SHADER_PARAMETER(int32, GridSize)
		SHADER_PARAMETER(float, InvTwoCell)
		RENDER_TARGET_BINDING_SLOTS()
	END_SHADER_PARAMETER_STRUCT()
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoRippleShadePS, "/DinoHunter/DinoRipple.usf", "ShadePS", SF_Pixel);

BEGIN_SHADER_PARAMETER_STRUCT(FDinoStampParameters, )
	SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<FDinoStamp>, Stamps)
	SHADER_PARAMETER_TEXTURE(Texture2D<float4>, Atlas)
	SHADER_PARAMETER_SAMPLER(SamplerState, AtlasSampler)
	SHADER_PARAMETER(float, AtlasGrid)
	RENDER_TARGET_BINDING_SLOTS()
END_SHADER_PARAMETER_STRUCT()

class FDinoStampVS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoStampVS);
	SHADER_USE_PARAMETER_STRUCT(FDinoStampVS, FGlobalShader);
	using FParameters = FDinoStampParameters;
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoStampVS, "/DinoHunter/DinoStamps.usf", "StampVS", SF_Vertex);

class FDinoTrackPS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoTrackPS);
	SHADER_USE_PARAMETER_STRUCT(FDinoTrackPS, FGlobalShader);
	using FParameters = FDinoStampParameters;
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoTrackPS, "/DinoHunter/DinoStamps.usf", "TrackPS", SF_Pixel);

class FDinoRipplePS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoRipplePS);
	SHADER_USE_PARAMETER_STRUCT(FDinoRipplePS, FGlobalShader);
	using FParameters = FDinoStampParameters;
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoRipplePS, "/DinoHunter/DinoStamps.usf", "RipplePS", SF_Pixel);

class FDinoWavesCS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoWavesCS);
	SHADER_USE_PARAMETER_STRUCT(FDinoWavesCS, FGlobalShader);
	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_ARRAY(FVector4f, Waves, [64])
		SHADER_PARAMETER(int32, NumWaves)
		SHADER_PARAMETER(int32, Size)
		SHADER_PARAMETER(float, SlopeScale)
		SHADER_PARAMETER(float, Sharp)
		SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutTex)
	END_SHADER_PARAMETER_STRUCT()
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoWavesCS, "/DinoHunter/DinoWaves.usf", "WavesCS", SF_Compute);

struct FDinoRippleState
{
	TRefCountPtr<IPooledRenderTarget> Tex;
};

namespace
{
	template <typename TPixelShader>
	void AddStampPass(FRDGBuilder& GB, FRDGTextureRef Target, ERenderTargetLoadAction Load, const TArray<FDinoStamp>& Stamps, FRHITexture* Atlas, float Grid, FRHIBlendState* Blend)
	{
		FGlobalShaderMap* Map = GetGlobalShaderMap(GMaxRHIFeatureLevel);
		TShaderMapRef<FDinoStampVS> VS(Map);
		TShaderMapRef<TPixelShader> PS(Map);
		FDinoStampParameters* P = GB.AllocParameters<FDinoStampParameters>();
		P->Stamps = GB.CreateSRV(CreateStructuredBuffer(GB, TEXT("Dino.Stamps"), Stamps));
		P->Atlas = Atlas ? Atlas : GBlackTexture->TextureRHI.GetReference();
		P->AtlasSampler = TStaticSamplerState<SF_Bilinear, AM_Clamp, AM_Clamp>::GetRHI();
		P->AtlasGrid = Grid;
		P->RenderTargets[0] = FRenderTargetBinding(Target, Load);
		const FIntPoint Size = Target->Desc.Extent;
		const uint32 Num = Stamps.Num();
		GB.AddPass(RDG_EVENT_NAME("DinoStamps %u", Num), P, ERDGPassFlags::Raster, [P, VS, PS, Size, Num, Blend](FRHICommandList& RHICmdList)
		{
			RHICmdList.SetViewport(0, 0, 0, Size.X, Size.Y, 1);
			FGraphicsPipelineStateInitializer Pso;
			RHICmdList.ApplyCachedRenderTargets(Pso);
			Pso.BlendState = Blend;
			Pso.RasterizerState = TStaticRasterizerState<FM_Solid, CM_None>::GetRHI();
			Pso.DepthStencilState = TStaticDepthStencilState<false, CF_Always>::GetRHI();
			Pso.BoundShaderState.VertexDeclarationRHI = GEmptyVertexDeclaration.VertexDeclarationRHI;
			Pso.BoundShaderState.VertexShaderRHI = VS.GetVertexShader();
			Pso.BoundShaderState.PixelShaderRHI = PS.GetPixelShader();
			Pso.PrimitiveType = PT_TriangleList;
			SetGraphicsPipelineState(RHICmdList, Pso, 0);
			SetShaderParameters(RHICmdList, VS, VS.GetVertexShader(), *P);
			SetShaderParameters(RHICmdList, PS, PS.GetPixelShader(), *P);
			RHICmdList.DrawPrimitive(0, 2, Num);
		});
	}
}

TSharedPtr<FDinoRippleState, ESPMode::ThreadSafe> FDinoGpu::NewRippleState()
{
	return TSharedPtr<FDinoRippleState, ESPMode::ThreadSafe>(new FDinoRippleState(), [](FDinoRippleState* S)
	{
		ENQUEUE_RENDER_COMMAND(DinoRippleFree)([S](FRHICommandListImmediate&) { delete S; });
	});
}

void FDinoGpu::StepRipples(TSharedPtr<FDinoRippleState, ESPMode::ThreadSafe> State, UTextureRenderTarget2D* Out, FDinoRippleFrame&& FrameIn)
{
	FTextureRenderTargetResource* Res = Out ? Out->GameThread_GetRenderTargetResource() : nullptr;
	if (!Res || !State) return;
	ENQUEUE_RENDER_COMMAND(DinoRipples)([State, Res, F = MoveTemp(FrameIn)](FRHICommandListImmediate& RHICmdList)
	{
		constexpr int32 N = RippleRes;
		FRDGBuilder GB(RHICmdList, RDG_EVENT_NAME("DinoRipples"));
		{
			RDG_EVENT_SCOPE_STAT(GB, DinoRipples, "DinoRipples");
			const FRDGTextureDesc Desc = FRDGTextureDesc::Create2D(FIntPoint(N, N), PF_FloatRGBA, FClearValueBinding::Black, TexCreate_ShaderResource | TexCreate_UAV);
			FRDGTextureRef Cur;
			if (State->Tex.IsValid() && !F.bReset) Cur = GB.RegisterExternalTexture(State->Tex);
			else
			{
				Cur = GB.CreateTexture(Desc, TEXT("Dino.Ripple.Init"));
				AddClearUAVPass(GB, GB.CreateUAV(Cur), FLinearColor(0, 0, 0, 0));
			}
			FGlobalShaderMap* Map = GetGlobalShaderMap(GMaxRHIFeatureLevel);
			FRDGTextureRef Force = GSystemTextures.GetBlackDummy(GB);
			const bool bForce = F.Splats.Num() > 0;
			if (bForce)
			{
				Force = GB.CreateTexture(FRDGTextureDesc::Create2D(FIntPoint(N, N), PF_FloatRGBA, FClearValueBinding::Transparent, TexCreate_ShaderResource | TexCreate_RenderTargetable), TEXT("Dino.Ripple.Force"));
				AddStampPass<FDinoRipplePS>(GB, Force, ERenderTargetLoadAction::EClear, F.Splats, nullptr, 1.f,
					TStaticBlendState<CW_RGBA, BO_Add, BF_One, BF_One, BO_Add, BF_One, BF_One>::GetRHI());
			}
			TShaderMapRef<FDinoRippleStepCS> StepCS(Map);
			for (int32 i = 0; i < F.Steps; ++i)
			{
				FRDGTextureRef Next = GB.CreateTexture(Desc, TEXT("Dino.Ripple.State"));
				auto* P = GB.AllocParameters<FDinoRippleStepCS::FParameters>();
				P->PrevState = Cur;
				P->Force = Force;
				P->OutState = GB.CreateUAV(Next);
				P->Scroll = i == 0 ? F.Scroll : FIntPoint::ZeroValue;
				P->GridSize = N;
				P->Dt = F.Dt;
				P->WaveK = FMath::Square(F.WaveSpeed / F.CellCm);
				P->Damp = FMath::Exp(-F.DampPerSecond * F.Dt);
				P->FoamDecay = FMath::Exp(-F.Dt / FMath::Max(0.05f, F.FoamLife));
				// Several steps in one frame share the force.
				P->ForceScale = bForce ? 1.f / F.Steps : 0.f;
				FComputeShaderUtils::AddPass(GB, RDG_EVENT_NAME("RippleStep"), StepCS, P, FComputeShaderUtils::GetGroupCount(FIntPoint(N, N), 8));
				Cur = Next;
			}
			TShaderMapRef<FDinoRippleShadePS> ShadePS(Map);
			auto* Q = GB.AllocParameters<FDinoRippleShadePS::FParameters>();
			Q->PrevState = Cur;
			Q->Scroll = FIntPoint::ZeroValue;
			Q->GridSize = N;
			Q->InvTwoCell = 0.5f / F.CellCm;
			Q->RenderTargets[0] = FRenderTargetBinding(Res->GetRenderTargetTexture(GB), ERenderTargetLoadAction::ENoAction);
			FPixelShaderUtils::AddFullscreenPass(GB, Map, RDG_EVENT_NAME("RippleShade"), ShadePS, Q, FIntRect(0, 0, N, N));
			GB.QueueTextureExtraction(Cur, &State->Tex);
		}
		GB.Execute();
	});
}

void FDinoGpu::DrawTracks(UTextureRenderTarget2D* Target, UTexture2D* Atlas, int32 Grid, bool bClear, TArray<FDinoStamp>&& StampsIn)
{
	FTextureRenderTargetResource* Res = Target ? Target->GameThread_GetRenderTargetResource() : nullptr;
	FTextureResource* ARes = Atlas ? Atlas->GetResource() : nullptr;
	if (!Res || (!bClear && !StampsIn.Num())) return;
	ENQUEUE_RENDER_COMMAND(DinoTracks)([Res, ARes, Grid, bClear, Stamps = MoveTemp(StampsIn)](FRHICommandListImmediate& RHICmdList)
	{
		FRDGBuilder GB(RHICmdList, RDG_EVENT_NAME("DinoTracks"));
		{
			RDG_EVENT_SCOPE_STAT(GB, DinoTracks, "DinoTracks");
			FRDGTextureRef T = Res->GetRenderTargetTexture(GB);
			if (bClear) AddClearRenderTargetPass(GB, T, FLinearColor(0, 0, 0, 0));
			if (Stamps.Num())
			{
				AddStampPass<FDinoTrackPS>(GB, T, ERenderTargetLoadAction::ELoad, Stamps, ARes ? ARes->TextureRHI.GetReference() : nullptr, (float)Grid,
					TStaticBlendState<CW_RGBA, BO_Max, BF_One, BF_One, BO_Max, BF_One, BF_One>::GetRHI());
			}
		}
		GB.Execute();
	});
}

void FDinoGpu::DrawWaves(UTextureRenderTarget2D* Target, float TileCm, float Sharp, TArray<FDinoWave>&& WavesIn)
{
	FTextureRenderTargetResource* Res = Target ? Target->GameThread_GetRenderTargetResource() : nullptr;
	if (!Res) return;
	const int32 Size = Target->SizeX;
	ENQUEUE_RENDER_COMMAND(DinoWaves)([Res, Size, TileCm, Sharp, Waves = MoveTemp(WavesIn)](FRHICommandListImmediate& RHICmdList)
	{
		FRDGBuilder GB(RHICmdList, RDG_EVENT_NAME("DinoWaves"));
		{
			RDG_EVENT_SCOPE_STAT(GB, DinoWaves, "DinoWaves");
			FRDGTextureRef T = Res->GetRenderTargetTexture(GB);
			TShaderMapRef<FDinoWavesCS> CS(GetGlobalShaderMap(GMaxRHIFeatureLevel));
			auto* P = GB.AllocParameters<FDinoWavesCS::FParameters>();
			P->NumWaves = FMath::Min(Waves.Num(), 64);
			for (int32 i = 0; i < P->NumWaves; ++i) P->Waves[i] = FVector4f(Waves[i].N, Waves[i].M, Waves[i].Phase, Waves[i].Amp);
			P->Size = Size;
			P->SlopeScale = UE_TWO_PI / TileCm;
			P->Sharp = Sharp;
			P->OutTex = GB.CreateUAV(FRDGTextureUAVDesc(T, 0));
			FComputeShaderUtils::AddPass(GB, RDG_EVENT_NAME("Waves"), CS, P, FComputeShaderUtils::GetGroupCount(FIntPoint(Size, Size), 8));
			FGenerateMipsParams M;
			M.AddressU = M.AddressV = AM_Wrap;
			FGenerateMips::Execute(GB, GMaxRHIFeatureLevel, T, M);
		}
		GB.Execute();
	});
}
