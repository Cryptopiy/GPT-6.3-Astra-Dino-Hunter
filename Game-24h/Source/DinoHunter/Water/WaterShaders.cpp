#include "WaterShaders.h"
#include "GenerateMips.h"
#include "GlobalShader.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "ShaderParameterStruct.h"
#include "SystemTextures.h"
#include "TextureResource.h"
#include "UnrealClient.h"
#include "RenderTargetPool.h"
#include "RHIStaticStates.h"

DECLARE_GPU_STAT_NAMED(DinoWaterSim, TEXT("DinoWaterSim"));

BEGIN_SHADER_PARAMETER_STRUCT(FWaterSimParameters, )
	SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, InTex)
	SHADER_PARAMETER_RDG_TEXTURE(Texture2D<float4>, InTex2)
	SHADER_PARAMETER_TEXTURE(Texture2D<float4>, FlowMap)
	SHADER_PARAMETER_SAMPLER(SamplerState, SampWrap)
	SHADER_PARAMETER_SAMPLER(SamplerState, SampClamp)
	SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutTex)
	SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutTex2)
	SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float2>, OutRG)
	SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float>, OutR)
	SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<uint>, OutU)
	SHADER_PARAMETER_RDG_TEXTURE(Texture2D<uint>, InU)
	SHADER_PARAMETER(FVector2f, Center)
	SHADER_PARAMETER(FVector2f, PrevCenter)
	SHADER_PARAMETER(float, WindowSize)
	SHADER_PARAMETER(float, Dt)
	SHADER_PARAMETER(float, Time)
	SHADER_PARAMETER(float, TileSize)
	SHADER_PARAMETER(FVector2f, WindDir)
	SHADER_PARAMETER(float, WindSpeed)
	SHADER_PARAMETER(float, Kind)
	SHADER_PARAMETER(float, Amp)
	SHADER_PARAMETER(float, Seed)
	SHADER_PARAMETER(float, FlowMapOrigin)
	SHADER_PARAMETER(float, FlowMapSize)
	SHADER_PARAMETER(float, Depth)
	SHADER_PARAMETER(uint32, Size)
	SHADER_PARAMETER(uint32, PhotonsN)
	SHADER_PARAMETER(FVector4f, D0)
	SHADER_PARAMETER(FVector4f, D1)
	SHADER_PARAMETER(FUintVector2, BoxMin)
	SHADER_PARAMETER(FIntPoint, Scroll)
END_SHADER_PARAMETER_STRUCT()

class FWaterSimCS : public FGlobalShader
{
public:
	using FParameters = FWaterSimParameters;
	FWaterSimCS() = default;
	FWaterSimCS(const ShaderMetaType::CompiledShaderInitializerType& I) : FGlobalShader(I) {}
	static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& P) { return IsFeatureLevelSupported(P.Platform, ERHIFeatureLevel::SM6); }
};

#define WATER_CS(Name, FftN, bWide) \
	class F##Name##CS : public FWaterSimCS \
	{ \
	public: \
		DECLARE_GLOBAL_SHADER(F##Name##CS); \
		SHADER_USE_PARAMETER_STRUCT(F##Name##CS, FWaterSimCS); \
		static void ModifyCompilationEnvironment(const FGlobalShaderPermutationParameters& P, FShaderCompilerEnvironment& E) \
		{ \
			FGlobalShader::ModifyCompilationEnvironment(P, E); \
			E.SetDefine(TEXT("ENTRY_" #Name), 1); \
			if (FftN) { E.SetDefine(TEXT("FFT_LINE"), 1); E.SetDefine(TEXT("FFT_N"), FftN); E.SetDefine(TEXT("FFT_WIDE"), bWide); } \
		} \
	}; \
	IMPLEMENT_GLOBAL_SHADER(F##Name##CS, "/Dino/WaterSim.usf", #Name "CS", SF_Compute);

WATER_CS(WaveRows, 256, 1)
WATER_CS(WaveCols, 256, 1)
WATER_CS(CausticSplat, 0, 0)
WATER_CS(CausticResolve, 0, 0)
WATER_CS(ClearU, 0, 0)
WATER_CS(Inject, 0, 0)
WATER_CS(SimRows, 1024, 0)
WATER_CS(SimCols, 1024, 0)
WATER_CS(SimPropagate, 1024, 0)
WATER_CS(SimRowsInv, 1024, 0)
WATER_CS(SimResolve, 0, 0)
WATER_CS(SimOutput, 0, 0)
WATER_CS(TrampleScroll, 0, 0)
WATER_CS(TrampleStamp, 0, 0)

namespace WaterSim
{
	template <typename T>
	static void Pass(FRDGBuilder& G, const TCHAR* Name, const FWaterSimParameters& Base, FIntVector Groups)
	{
		FWaterSimParameters* P = G.AllocParameters<FWaterSimParameters>();
		*P = Base;
		TShaderMapRef<T> CS(GetGlobalShaderMap(GMaxRHIFeatureLevel));
		ClearUnusedGraphResources(CS, P);
		FComputeShaderUtils::AddPass(G, RDG_EVENT_NAME("%s", Name), ERDGPassFlags::Compute, CS, P, Groups);
	}

	static FRDGTextureRef Register(FRDGBuilder& G, FTextureRenderTargetResource* R, const TCHAR* Name)
	{
		FRHITexture* T = R ? R->GetRenderTargetTexture().GetReference() : nullptr;
		return T ? RegisterExternalTexture(G, T, Name) : nullptr;
	}

	static FRDGTextureRef Tex(FRDGBuilder& G, int32 N, EPixelFormat F, const TCHAR* Name)
	{
		return G.CreateTexture(FRDGTextureDesc::Create2D(FIntPoint(N, N), F, FClearValueBinding::None, TexCreate_ShaderResource | TexCreate_UAV), Name);
	}

	static void Mips(FRDGBuilder& G, FRDGTextureRef T)
	{
		if (T->Desc.NumMips > 1)
		{
			FGenerateMipsParams P; P.Filter = SF_Bilinear; P.AddressU = P.AddressV = P.AddressW = AM_Wrap;
			FGenerateMips::Execute(G, GMaxRHIFeatureLevel, T, P, EGenerateMipsPass::Compute);
		}
	}

	static void Waves(FRDGBuilder& G, FWaterSimParameters P, FTextureRenderTargetResource* R, float Tile, float Kind, float Seed, float Amp)
	{
		FRDGTextureRef Out = Register(G, R, TEXT("DinoWaves"));
		if (!Out) return;
		FRDGTextureRef Tmp = Tex(G, WaveN, PF_A32B32G32R32F, TEXT("DinoWaveTmp"));
		P.TileSize = Tile; P.Kind = Kind; P.Seed = Seed; P.Amp = Amp; P.Depth = 3.f;
		P.OutTex = G.CreateUAV(Tmp);
		Pass<FWaveRowsCS>(G, TEXT("WaveRows"), P, FIntVector(1, WaveN, 1));
		P.InTex = Tmp; P.OutTex2 = G.CreateUAV(FRDGTextureUAVDesc(Out, 0));
		Pass<FWaveColsCS>(G, TEXT("WaveCols"), P, FIntVector(1, WaveN, 1));
		Mips(G, Out);
	}

	static void Caustics(FRDGBuilder& G, FWaterSimParameters P, FTextureRenderTargetResource* Slopes, FTextureRenderTargetResource* R, float Tile, float Depth)
	{
		FRDGTextureRef In = Register(G, Slopes, TEXT("DinoWaves")), Out = Register(G, R, TEXT("DinoCaustics"));
		if (!In || !Out) return;
		FRDGTextureRef Acc = Tex(G, CausticN, PF_R32_UINT, TEXT("DinoCausticAcc"));
		P.TileSize = Tile; P.Depth = Depth; P.Size = CausticN; P.PhotonsN = 768;
		P.OutU = G.CreateUAV(Acc);
		Pass<FClearUCS>(G, TEXT("CausticClear"), P, FIntVector(CausticN / 8, CausticN / 8, 1));
		P.InTex = In;
		Pass<FCausticSplatCS>(G, TEXT("CausticSplat"), P, FIntVector(P.PhotonsN / 8, P.PhotonsN / 8, 1));
		P.InU = Acc; P.OutR = G.CreateUAV(FRDGTextureUAVDesc(Out, 0));
		Pass<FCausticResolveCS>(G, TEXT("CausticResolve"), P, FIntVector(CausticN / 8, CausticN / 8, 1));
		Mips(G, Out);
	}

	/** box of texels touched by a stamp; toroidal ones may start anywhere */
	static bool Box(FWaterSimParameters& P, const FWaterStamp& S, float Reach, float Window, int32 N, bool bToroidal, FVector2f Center, FIntVector& Groups)
	{
		const float Cell = Window / N;
		const float R = FMath::Min(S.Radius * Reach, Window * 0.49f);
		FVector2f Lo = S.Pos - FVector2f(R, R);
		if (!bToroidal) Lo = Lo - Center + FVector2f(Window * 0.5f, Window * 0.5f);
		FIntPoint A(FMath::FloorToInt32(Lo.X / Cell), FMath::FloorToInt32(Lo.Y / Cell));
		FIntPoint B(A.X + FMath::CeilToInt32(2 * R / Cell) + 2, A.Y + FMath::CeilToInt32(2 * R / Cell) + 2);
		if (bToroidal)
		{
			const FIntPoint Sz = B - A;
			A.X = ((A.X % N) + N) % N; A.Y = ((A.Y % N) + N) % N;
			B = A + Sz;
		}
		else
		{
			A.X = FMath::Max(A.X, 0); A.Y = FMath::Max(A.Y, 0); B.X = FMath::Min(B.X, N); B.Y = FMath::Min(B.Y, N);
			if (B.X <= A.X || B.Y <= A.Y) return false;
		}
		P.BoxMin = FUintVector2(A.X, A.Y);
		Groups = FIntVector(FMath::DivideAndRoundUp(B.X - A.X, 8), FMath::DivideAndRoundUp(B.Y - A.Y, 8), 1);
		P.D0 = FVector4f(S.Pos.X, S.Pos.Y, S.Radius, S.Strength);
		P.D1 = FVector4f(S.Velocity.X, S.Velocity.Y, S.Foam, S.Type);
		return true;
	}

	void Render_RenderThread(FRHICommandListImmediate& RHICmdList, const FWaterFrame& F, FWaterGpuState& State)
	{
		if (GMaxRHIFeatureLevel < ERHIFeatureLevel::SM6) return;
		FRDGBuilder G(RHICmdList, RDG_EVENT_NAME("DinoWaterSim"));
		{
			RDG_EVENT_SCOPE_STAT(G, DinoWaterSim, "DinoWaterSim");
			FWaterSimParameters P;
			P.SampWrap = TStaticSamplerState<SF_Bilinear, AM_Wrap, AM_Wrap, AM_Wrap>::GetRHI();
			P.SampClamp = TStaticSamplerState<SF_Bilinear, AM_Clamp, AM_Clamp, AM_Clamp>::GetRHI();
			P.FlowMap = F.FlowMap && F.FlowMap->TextureRHI ? F.FlowMap->TextureRHI.GetReference() : GBlackTexture->TextureRHI.GetReference();
			P.FlowMapOrigin = F.FlowMapOrigin; P.FlowMapSize = F.FlowMap ? F.FlowMapSize : 0.f;
			P.Time = float(FMath::Fmod(F.Time, 240.0)); P.Dt = F.Dt;
			P.WindDir = F.WindDir; P.WindSpeed = F.WindSpeed;
			P.InTex = P.InTex2 = GSystemTextures.GetBlackDummy(G);

			if (F.bAmbient)
			{
				Waves(G, P, F.Wave0, Wave0Tile, 0, 11, F.CalmAmp);
				Waves(G, P, F.Wave1, Wave1Tile, 0, 29, F.CalmAmp);
				Waves(G, P, F.River, RiverTile, 1, 47, F.RiverAmp);
				if (F.bCaustics)
				{
					Caustics(G, P, F.Wave1, F.CausticLake, Wave1Tile, 1.1f);
					Caustics(G, P, F.River, F.CausticRiver, RiverTile, 0.55f);
				}
			}

			FRDGTextureRef Out = Register(G, F.Ripple, TEXT("DinoRipple"));
			if (Out && (F.bRipples || F.bResetRipples))
			{
				const FIntVector Lines(1, RippleN, 1), Tiles(RippleN / 8, RippleN / 8, 1);
				P.Size = RippleN; P.WindowSize = RippleSize; P.Center = F.Center; P.PrevCenter = F.PrevCenter; P.Depth = 0.6f;
				P.Time = float(FMath::Fmod(F.Time, 3600.0));
				FRDGTextureRef S;
				if (State.Ripple.IsValid() && !F.bResetRipples) S = G.RegisterExternalTexture(State.Ripple);
				else { S = Tex(G, RippleN, PF_A32B32G32R32F, TEXT("DinoRippleState")); AddClearUAVPass(G, G.CreateUAV(S), FVector4f(0, 0, 0, 0)); }
				if (F.Stamps.Num())
				{
					FRDGTextureUAVRef U = G.CreateUAV(S);
					for (const FWaterStamp& St : F.Stamps)
					{
						FWaterSimParameters Q = P; FIntVector Gr;
						Q.OutTex = U;
						if (Box(Q, St, 2.2f, RippleSize, RippleN, true, F.Center, Gr)) Pass<FInjectCS>(G, TEXT("Inject"), Q, Gr);
					}
				}
				FRDGTextureRef A = Tex(G, RippleN, PF_G32R32F, TEXT("DinoRippleA")), B = Tex(G, RippleN, PF_G32R32F, TEXT("DinoRippleB"));
				FRDGTextureRef S2 = Tex(G, RippleN, PF_A32B32G32R32F, TEXT("DinoRippleState"));
				P.InTex = S; P.OutRG = G.CreateUAV(A); Pass<FSimRowsCS>(G, TEXT("FFT rows"), P, Lines);
				P.InTex = A; P.OutRG = G.CreateUAV(B); Pass<FSimColsCS>(G, TEXT("FFT cols"), P, Lines);
				P.InTex = B; P.OutRG = G.CreateUAV(A); Pass<FSimPropagateCS>(G, TEXT("Propagate, inverse cols"), P, Lines);
				P.InTex = A; P.OutRG = G.CreateUAV(B); Pass<FSimRowsInvCS>(G, TEXT("Inverse rows"), P, Lines);
				P.InTex = B; P.InTex2 = S; P.OutTex = G.CreateUAV(S2); Pass<FSimResolveCS>(G, TEXT("Drift, shore, window"), P, Tiles);
				FRDGTextureRef Core = Register(G, F.CoreRipples, TEXT("RT_Ripples"));
				if (!Core || Core->Desc.Extent.X != RippleN || !EnumHasAnyFlags(Core->Desc.Flags, TexCreate_UAV)) Core = Tex(G, RippleN, PF_G16R16F, TEXT("DinoRippleDummy"));
				P.InTex = S2; P.OutTex = G.CreateUAV(FRDGTextureUAVDesc(Out, 0)); P.OutRG = G.CreateUAV(FRDGTextureUAVDesc(Core, 0));
				Pass<FSimOutputCS>(G, TEXT("Output"), P, Tiles);
				Mips(G, Out);
				G.QueueTextureExtraction(S2, &State.Ripple);
			}

			FRDGTextureRef TOut = Register(G, F.Trample, TEXT("RT_Trample"));
			if (TOut && (F.bTrample || F.bResetTrample) && EnumHasAnyFlags(TOut->Desc.Flags, TexCreate_UAV))
			{
				P.Size = TrampleN; P.WindowSize = TrampleSize; P.Center = F.TrampleCenter; P.Dt = F.TrampleDt; P.Scroll = F.TrampleScroll;
				FRDGTextureRef S;
				if (State.Trample.IsValid() && !F.bResetTrample) S = G.RegisterExternalTexture(State.Trample);
				else { S = Tex(G, TrampleN, PF_FloatRGBA, TEXT("DinoTrampleState")); AddClearUAVPass(G, G.CreateUAV(S), FVector4f(0, 0, 0, 0)); }
				FRDGTextureRef S2 = Tex(G, TrampleN, PF_FloatRGBA, TEXT("DinoTrampleState"));
				P.InTex = S; P.OutTex = G.CreateUAV(S2);
				Pass<FTrampleScrollCS>(G, TEXT("Trample scroll"), P, FIntVector(TrampleN / 8, TrampleN / 8, 1));
				FRDGTextureUAVRef U = G.CreateUAV(S2);
				for (const FWaterStamp& St : F.Tramples)
				{
					FWaterSimParameters Q = P; FIntVector Gr; Q.OutTex = U;
					if (Box(Q, St, 1.0f, TrampleSize, TrampleN, false, F.TrampleCenter, Gr)) Pass<FTrampleStampCS>(G, TEXT("Trample stamp"), Q, Gr);
				}
				AddCopyTexturePass(G, S2, TOut);
				G.QueueTextureExtraction(S2, &State.Trample);
			}
			for (FTextureRenderTargetResource* R : { F.Wave0, F.Wave1, F.River, F.CausticLake, F.CausticRiver, F.Ripple, F.CoreRipples, F.Trample })
			{
				if (R && R->GetRenderTargetTexture())
					G.SetTextureAccessFinal(RegisterExternalTexture(G, R->GetRenderTargetTexture(), TEXT("DinoWaterOut")), ERHIAccess::SRVMask);
			}
		}
		G.Execute();
	}
}
