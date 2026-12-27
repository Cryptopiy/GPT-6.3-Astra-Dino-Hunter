#include "DinoFrameConvert.h"
#include "GlobalShader.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "ShaderParameterStruct.h"
#include "DataDrivenShaderPlatformInfo.h"

class FDinoFrameConvertCS : public FGlobalShader
{
public:
	DECLARE_GLOBAL_SHADER(FDinoFrameConvertCS);
	SHADER_USE_PARAMETER_STRUCT(FDinoFrameConvertCS, FGlobalShader);

	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, Src)
		SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<uint>, Dst)
		SHADER_PARAMETER(FUintVector2, Size)
		SHADER_PARAMETER(uint32, TenBit)
	END_SHADER_PARAMETER_STRUCT()

	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FDinoFrameConvertCS, "/DinoHunter/DinoRecorder.usf", "MainCS", SF_Compute);

FRDGBufferRef DinoRec::AddConvertPass(FRDGBuilder& GraphBuilder, FRDGTextureRef Source, FIntPoint Size, bool bTenBit)
{
	FRDGBufferRef Out = GraphBuilder.CreateBuffer(FRDGBufferDesc::CreateStructuredDesc(4, FrameBytes(Size, bTenBit) / 4), TEXT("DinoRecFrame"));
	FDinoFrameConvertCS::FParameters* P = GraphBuilder.AllocParameters<FDinoFrameConvertCS::FParameters>();
	P->Src = Source;
	P->Dst = GraphBuilder.CreateUAV(Out);
	P->Size = FUintVector2(Size.X, Size.Y);
	P->TenBit = bTenBit ? 1 : 0;
	TShaderMapRef<FDinoFrameConvertCS> Shader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
	FComputeShaderUtils::AddPass(GraphBuilder, RDG_EVENT_NAME("DinoRecConvert"), ERDGPassFlags::Compute | ERDGPassFlags::NeverCull, Shader, P,
		FComputeShaderUtils::GetGroupCount(FIntPoint(Size.X / 4, Size.Y / 2), 8));
	return Out;
}
