#include "Hunter/HunterScope.h"
#include "GlobalShader.h"
#include "PixelShaderUtils.h"
#include "PostProcess/PostProcessMaterialInputs.h"
#include "RenderGraphUtils.h"
#include "ScreenPass.h"
#include "SystemTextures.h"
#include "SceneView.h"
#include "ShaderParameterStruct.h"

BEGIN_SHADER_PARAMETER_STRUCT(FHunterSurroundParameters, )
	SHADER_PARAMETER_RDG_TEXTURE(Texture2D, TexA)
	SHADER_PARAMETER_RDG_TEXTURE(Texture2D, TexB)
	SHADER_PARAMETER(FMatrix44f, ViewToA)
	SHADER_PARAMETER(FMatrix44f, ViewToB)
	SHADER_PARAMETER(FVector4f, Lens)      // hip tan, capture tan, mix, aspect
	SHADER_PARAMETER_SAMPLER(SamplerState, Smp)
END_SHADER_PARAMETER_STRUCT()

class FHunterSurroundPS : public FGlobalShader
{
	DECLARE_GLOBAL_SHADER(FHunterSurroundPS);
	SHADER_USE_PARAMETER_STRUCT(FHunterSurroundPS, FGlobalShader);
	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_STRUCT_INCLUDE(FHunterSurroundParameters, S)
		SHADER_PARAMETER(FVector2f, OutSize)
		RENDER_TARGET_BINDING_SLOTS()
	END_SHADER_PARAMETER_STRUCT()
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FHunterSurroundPS, "/Dino/HunterScope.usf", "SurroundPS", SF_Pixel);

class FHunterBlurPS : public FGlobalShader
{
	DECLARE_GLOBAL_SHADER(FHunterBlurPS);
	SHADER_USE_PARAMETER_STRUCT(FHunterBlurPS, FGlobalShader);
	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D, Tex)
		SHADER_PARAMETER_SAMPLER(SamplerState, Smp)
		SHADER_PARAMETER(FVector2f, OutSize)
		SHADER_PARAMETER(FVector4f, Blur)     // radius in heights, aspect, highlight weight, sample count
		RENDER_TARGET_BINDING_SLOTS()
	END_SHADER_PARAMETER_STRUCT()
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FHunterBlurPS, "/Dino/HunterScope.usf", "BlurPS", SF_Pixel);

class FHunterScopePS : public FGlobalShader
{
	DECLARE_GLOBAL_SHADER(FHunterScopePS);
	SHADER_USE_PARAMETER_STRUCT(FHunterScopePS, FGlobalShader);
	BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
		SHADER_PARAMETER_STRUCT(FScreenPassTextureViewportParameters, Input)
		SHADER_PARAMETER_STRUCT(FScreenPassTextureViewportParameters, Output)
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D, Scene)
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D, Surround)
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D, HipTiny)
		SHADER_PARAMETER_RDG_TEXTURE(Texture2D, SurroundTiny)
		SHADER_PARAMETER_SAMPLER(SamplerState, Smp)
		SHADER_PARAMETER(FVector4f, Lens)      // centre xy, radius (heights), aspect
		SHADER_PARAMETER(FVector4f, Pupil)     // offset xy, radius, softness (lens radii)
		SHADER_PARAMETER(FVector4f, State)     // scoped, cover, magnification, have surround
		SHADER_PARAMETER(FVector4f, Shift)     // xy picture shift, hurt, fade
		SHADER_PARAMETER(FVector4f, Glint)     // xyz light in view, reticle light
		RENDER_TARGET_BINDING_SLOTS()
	END_SHADER_PARAMETER_STRUCT()
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM5); }
};
IMPLEMENT_GLOBAL_SHADER(FHunterScopePS, "/Dino/HunterScope.usf", "ScopePS", SF_Pixel);

void FHunterScopeView::BeginRenderViewFamily(FSceneViewFamily& Family)
{
	if (Family.Views.Num() && Family.Views[0] && Family.Views[0]->bIsSceneCapture) return;
	ENQUEUE_RENDER_COMMAND(HunterScopeFrame)([Self = StaticCastSharedRef<FHunterScopeView>(AsShared()), F = Game](FRHICommandListImmediate&) { Self->Render = F; });
}

void FHunterScopeView::SubscribeToPostProcessingPass(EPostProcessingPass Pass, const FSceneView& View, FPostProcessingPassDelegateArray& Out, bool bIsPassEnabled)
{
	if (Pass != EPostProcessingPass::Tonemap || View.bIsSceneCapture || View.bIsReflectionCapture || !Render.bActive) return;
	Out.Add(FPostProcessingPassDelegate::CreateLambda([Self = StaticCastSharedRef<FHunterScopeView>(AsShared())](FRDGBuilder& G, const FSceneView& V, const FPostProcessMaterialInputs& I) { return Self->Draw(G, V, I); }));
}

FScreenPassTexture FHunterScopeView::Draw(FRDGBuilder& Graph, const FSceneView& View, const FPostProcessMaterialInputs& Inputs)
{
	const FScreenPassTexture Scene = FScreenPassTexture::CopyFromSlice(Graph, Inputs.GetInput(EPostProcessMaterialInput::SceneColor));
	FScreenPassRenderTarget Output = Inputs.OverrideOutput;
	if (!Output.IsValid()) Output = FScreenPassRenderTarget::CreateFromInput(Graph, Scene, View.GetOverwriteLoadAction(), TEXT("HunterScope.Out"));

	RDG_EVENT_SCOPE(Graph, "HunterScope");
	const FGlobalShaderMap* Map = GetGlobalShaderMap(View.GetFeatureLevel());
	FRHISamplerState* Smp = TStaticSamplerState<SF_Bilinear, AM_Clamp, AM_Clamp, AM_Clamp>::GetRHI();
	const FHunterScopeFrame& F = Render;
	const FIntPoint Size = Scene.ViewRect.Size();
	const float Aspect = float(Size.X) / FMath::Max(1, Size.Y);

	FRDGTextureRef Black = GSystemTextures.GetBlackDummy(Graph);
	FRDGTextureRef Surround = Black, SurTiny = Black, HipTiny = Black;
	const FIntPoint TinySize(8, 4);
	const FRDGTextureDesc TinyDesc = FRDGTextureDesc::Create2D(TinySize, PF_FloatRGBA, FClearValueBinding::Black, TexCreate_ShaderResource | TexCreate_RenderTargetable);

	auto Reduce = [&](FRDGTextureRef Tex, const TCHAR* Name) -> FRDGTextureRef
	{
		FRDGTextureRef T = Graph.CreateTexture(TinyDesc, Name);
		auto* P = Graph.AllocParameters<FHunterBlurPS::FParameters>();
		P->Tex = Tex; P->Smp = Smp; P->OutSize = FVector2f(TinySize); P->Blur = FVector4f(.22f, Aspect, 0.f, 96.f);
		P->RenderTargets[0] = FRenderTargetBinding(T, ERenderTargetLoadAction::ENoAction);
		FPixelShaderUtils::AddFullscreenPass(Graph, Map, RDG_EVENT_NAME("Mean"), TShaderMapRef<FHunterBlurPS>(Map), P, FIntRect(FIntPoint::ZeroValue, TinySize));
		return T;
	};

	if (F.bHaveCapture && F.TexA && F.TexB && F.Cover > 0.f)
	{
		const FIntPoint Sz(640, FMath::RoundToInt32(640 / Aspect));
		const FRDGTextureDesc D = FRDGTextureDesc::Create2D(Sz, PF_FloatRGBA, FClearValueBinding::Black, TexCreate_ShaderResource | TexCreate_RenderTargetable);
		FRDGTextureRef Sharp = Graph.CreateTexture(D, TEXT("HunterScope.Around")), Soft = Graph.CreateTexture(D, TEXT("HunterScope.AroundSoft"));
		Surround = Graph.CreateTexture(D, TEXT("HunterScope.AroundSoft2"));
		{
			auto* P = Graph.AllocParameters<FHunterSurroundPS::FParameters>();
			P->S.TexA = Graph.RegisterExternalTexture(CreateRenderTarget(F.TexA, TEXT("HunterScope.CapA")));
			P->S.TexB = F.TexA == F.TexB ? P->S.TexA : Graph.RegisterExternalTexture(CreateRenderTarget(F.TexB, TEXT("HunterScope.CapB")));
			P->S.ViewToA = F.ViewToA; P->S.ViewToB = F.ViewToB;
			P->S.Lens = FVector4f(F.SurroundTan, F.CaptureTan, F.Mix, Aspect); P->S.Smp = Smp; P->OutSize = FVector2f(Sz);
			P->RenderTargets[0] = FRenderTargetBinding(Sharp, ERenderTargetLoadAction::ENoAction);
			FPixelShaderUtils::AddFullscreenPass(Graph, Map, RDG_EVENT_NAME("Around"), TShaderMapRef<FHunterSurroundPS>(Map), P, FIntRect(FIntPoint::ZeroValue, Sz));
		}
		auto Blur = [&](FRDGTextureRef From, FRDGTextureRef To, float Radius, float High, float Taps)
		{
			auto* P = Graph.AllocParameters<FHunterBlurPS::FParameters>();
			P->Tex = From; P->Smp = Smp; P->OutSize = FVector2f(Sz); P->Blur = FVector4f(Radius, Aspect, High, Taps);
			P->RenderTargets[0] = FRenderTargetBinding(To, ERenderTargetLoadAction::ENoAction);
			FPixelShaderUtils::AddFullscreenPass(Graph, Map, RDG_EVENT_NAME("Blur"), TShaderMapRef<FHunterBlurPS>(Map), P, FIntRect(FIntPoint::ZeroValue, Sz));
		};
		const float R = .0150f * FMath::SmoothStep(0.f, 1.f, F.Cover);
		Blur(Sharp, Soft, R, 1.f, 72.f);          // the disc of an out of focus eye, bright spots stay round
		Blur(Soft, Surround, R * .45f, 0.f, 24.f); // removes the sampling pattern
		SurTiny = Reduce(Sharp, TEXT("HunterScope.AroundMean"));
	}
	if (!F.bScoped && F.Cover <= .02f)
	{
		// remember brightness and colour of the hip picture (only while nothing covers it)
		FRDGTextureRef T = Reduce(Scene.Texture, TEXT("HunterScope.HipMean"));
		Graph.QueueTextureExtraction(T, &HipColour);
		HipTiny = T;
	}
	else if (HipColour) HipTiny = Graph.RegisterExternalTexture(HipColour);

	auto* P = Graph.AllocParameters<FHunterScopePS::FParameters>();
	P->Input = GetScreenPassTextureViewportParameters(FScreenPassTextureViewport(Scene));
	P->Output = GetScreenPassTextureViewportParameters(FScreenPassTextureViewport(Output));
	P->Scene = Scene.Texture; P->Surround = Surround; P->HipTiny = HipTiny; P->SurroundTiny = SurTiny; P->Smp = Smp;
	P->Lens = FVector4f(F.Center.X, F.Center.Y, F.Radius, Aspect);
	P->Pupil = FVector4f(F.Pupil.X, F.Pupil.Y, F.PupilRadius, F.PupilSoft);
	P->State = FVector4f(F.bScoped ? 1.f : 0.f, F.Cover, F.Magnification, F.bHaveCapture ? 1.f : 0.f);
	P->Shift = FVector4f(F.Shift.X, F.Shift.Y, F.Hurt, F.Fade);
	P->Glint = FVector4f(F.Glint.X, F.Glint.Y, F.Glint.Z, F.ReticleLight);
	P->RenderTargets[0] = Output.GetRenderTargetBinding();
	AddDrawScreenPass(Graph, RDG_EVENT_NAME("Lens"), View, FScreenPassTextureViewport(Output), FScreenPassTextureViewport(Scene), TShaderMapRef<FScreenPassVS>(Map), TShaderMapRef<FHunterScopePS>(Map), P);
	return MoveTemp(Output);
}
