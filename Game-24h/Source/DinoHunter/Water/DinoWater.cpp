#include "Water/DinoWater.h"
#include "Water/DinoWaterFx.h"
#include "Water/DinoWaterActor.h"
#include "DinoHunterModule.h"
#include "Core/DinoRandom.h"
#include "Engine/Engine.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"
#include "UObject/UObjectIterator.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "Misc/Compression.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "RenderingThread.h"
#include "TextureResource.h"

static TAutoConsoleVariable<int32> CVarWaterCaustics(TEXT("dino.Water.Caustics"), 1, TEXT("Compute caustics from the waves"));
static TAutoConsoleVariable<int32> CVarWaterRipples(TEXT("dino.Water.Ripples"), 1, TEXT("Ripple simulation: 0 off, 1 when something moves, 2 always"));
static TAutoConsoleVariable<int32> CVarWaterPatch(TEXT("dino.Water.NearSheet"), 1, TEXT("Fine water mesh with real waves within 25 m of the camera"));
static TAutoConsoleVariable<float> CVarWaterWind(TEXT("dino.Water.Wind"), -1.f, TEXT("Wind for the waves in m/s, negative = from the weather"));

#if !UE_BUILD_SHIPPING
// dino.Water.TestMaterial /Game/Water/M_X.M_X /Game/Water/M_XNear.M_XNear : another material on all water, to compare look and cost
static FAutoConsoleCommandWithWorldAndArgs CWaterTestMaterial(TEXT("dino.Water.TestMaterial"), TEXT("<far material> <near sheet material>"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W)
{
	if (A.Num() < 2) return;
	UMaterialInterface* Far = LoadObject<UMaterialInterface>(nullptr, *A[0]); UMaterialInterface* Near = LoadObject<UMaterialInterface>(nullptr, *A[1]); int32 N = 0;
	if (!Far || !Near) return;
	for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
	{
		if (It->GetWorld() != W || !It->GetStaticMesh()) continue;
		const FString M = It->GetStaticMesh()->GetName();
		if (M == TEXT("SM_WaterNear")) { It->SetMaterial(0, Near); ++N; } else if (M.Contains(TEXT("water_lake")) || M.Contains(TEXT("water_river"))) { It->SetMaterial(0, Far); ++N; }
	}
	UE_LOG(LogDino, Display, TEXT("[Tour] water material %s on %d meshes"), *Far->GetName(), N);
}));
#endif

// ------------------------------------------------------------------------------------------------ data file
bool FWaterMap::Load(const FString& File)
{
	TArray<uint8> Raw;
	if (!FFileHelper::LoadFileToArray(Raw, *File, FILEREAD_Silent) || Raw.Num() < 64) return false;
	struct FHead { char Magic[4]; int32 Version, N; float Origin, Cell; int32 PackedZ, PackedA, PackedB, NumRocks; } H;
	FMemory::Memcpy(&H, Raw.GetData(), sizeof(H));
	if (FMemory::Memcmp(H.Magic, "DWAT", 4) != 0 || H.Version != 1) return false;
	const int32 Count = H.N * H.N;
	SurfaceZ.SetNumUninitialized(Count); A.SetNumUninitialized(Count); B.SetNumUninitialized(Count);
	const uint8* P = Raw.GetData() + 64;
	bool bOk = FCompression::UncompressMemory(NAME_Zlib, SurfaceZ.GetData(), Count * 4, P, H.PackedZ); P += H.PackedZ;
	bOk &= FCompression::UncompressMemory(NAME_Zlib, A.GetData(), Count * 8, P, H.PackedA); P += H.PackedA;
	bOk &= FCompression::UncompressMemory(NAME_Zlib, B.GetData(), Count * 4, P, H.PackedB); P += H.PackedB;
	Rocks.Reset();
	if (bOk && H.NumRocks > 0 && P + H.NumRocks * 12 <= Raw.GetData() + Raw.Num()) { Rocks.SetNumUninitialized(H.NumRocks); FMemory::Memcpy(Rocks.GetData(), P, H.NumRocks * 12); }
	N = bOk ? H.N : 0; Origin = H.Origin; Cell = H.Cell;
	return bOk;
}

bool FWaterMap::Sample(double X, double Y, float& Z, FVector4f& OA, FVector4f& OB) const
{
	if (N < 2) return false;
	const double Fx = (X - Origin) / Cell, Fy = (Y - Origin) / Cell;
	if (Fx < 0 || Fy < 0 || Fx >= N - 1 || Fy >= N - 1) return false;
	const int32 Ix = int32(Fx), Iy = int32(Fy);
	const float U = float(Fx - Ix), V = float(Fy - Iy);
	const float W[4] = { (1 - U) * (1 - V), U * (1 - V), (1 - U) * V, U * V };
	const int32 I[4] = { Iy * N + Ix, Iy * N + Ix + 1, (Iy + 1) * N + Ix, (Iy + 1) * N + Ix + 1 };
	float Sw = 0; Z = 0; OA = FVector4f(0, 0, 0, 0); OB = FVector4f(0, 0, 0, 0);
	for (int32 k = 0; k < 4; ++k)
	{
		if (SurfaceZ[I[k]] > -1e5f) { Z += SurfaceZ[I[k]] * W[k]; Sw += W[k]; }
		const FLinearColor L(A[I[k]]); OA += FVector4f(L.R, L.G, L.B, L.A) * W[k];
		const FColor& C = B[I[k]]; OB += FVector4f(C.R, C.G, C.B, C.A) * (W[k] / 255.f);
	}
	if (Sw < 0.01f) return false;
	Z /= Sw;
	return true;
}

// ------------------------------------------------------------------------------------------------ subsystem
UDinoWaterSubsystem* UDinoWaterSubsystem::Get(const UObject* C)
{
	const UWorld* W = C ? C->GetWorld() : nullptr;
	return W ? W->GetSubsystem<UDinoWaterSubsystem>() : nullptr;
}

void UDinoWaterSubsystem::Deinitialize()
{
	if (Gpu.IsValid())
	{
		ENQUEUE_RENDER_COMMAND(DinoWaterRelease)([S = MoveTemp(Gpu)](FRHICommandListImmediate&) mutable { S.Reset(); });
	}
	Super::Deinitialize();
}

void UDinoWaterSubsystem::FindAssets()
{
	auto RT = [](const TCHAR* Name) { return LoadObject<UTextureRenderTarget2D>(nullptr, Name, nullptr, LOAD_NoWarn | LOAD_Quiet); };
	RtWave0 = RT(TEXT("/Game/Water/RT_Wave0.RT_Wave0"));
	RtWave1 = RT(TEXT("/Game/Water/RT_Wave1.RT_Wave1"));
	RtRiver = RT(TEXT("/Game/Water/RT_WaveRiver.RT_WaveRiver"));
	RtCausticLake = RT(TEXT("/Game/Water/RT_CausticLake.RT_CausticLake"));
	RtCausticRiver = RT(TEXT("/Game/Water/RT_CausticRiver.RT_CausticRiver"));
	RtRipple = RT(TEXT("/Game/Water/RT_WaterRipple.RT_WaterRipple"));
	RtMapA = RT(TEXT("/Game/Water/RT_WaterMapA.RT_WaterMapA"));
	RtMapB = RT(TEXT("/Game/Water/RT_WaterMapB.RT_WaterMapB"));
	RtMapZ = RT(TEXT("/Game/Water/RT_WaterMapZ.RT_WaterMapZ"));
	RtCoreRipples = RT(TEXT("/Game/Core/RT_Ripples.RT_Ripples"));
	RtTrample = RT(TEXT("/Game/Core/RT_Trample.RT_Trample"));
	MpcNature = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Core/MPC_Nature.MPC_Nature"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	MpcWater = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Water/MPC_Water.MPC_Water"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	// the targets are written by compute shaders: switch that on if an importer forgot it
	for (UTextureRenderTarget2D* T : { RtCoreRipples.Get(), RtTrample.Get(), RtRipple.Get() })
		if (T && !T->bCanCreateUAV) { T->bCanCreateUAV = true; T->UpdateResource(); }
	Rng = FDinoRandom::Stream(TEXT("water"));
	bAssets = true;
}

float UDinoWaterSubsystem::NatureScalar(FName Name, float Default) const
{
	if (!MpcNature || !GetWorld()) return Default;
	UMaterialParameterCollectionInstance* I = GetWorld()->GetParameterCollectionInstance(MpcNature);
	float V; return I && I->GetScalarParameterValue(Name, V) ? V : Default;
}

FVector UDinoWaterSubsystem::NatureVector(FName Name, const FVector& Default) const
{
	if (!MpcNature || !GetWorld()) return Default;
	UMaterialParameterCollectionInstance* I = GetWorld()->GetParameterCollectionInstance(MpcNature);
	FLinearColor V; return I && I->GetVectorParameterValue(Name, V) ? FVector(V.R, V.G, V.B) : Default;
}

bool UDinoWaterSubsystem::LoadData(const FString& File)
{
	bTriedData = true;
	const FString Path = FPaths::IsRelative(File) ? FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / File) : File;
	FWaterMap M;
	const bool bOk = M.Load(Path);
	UE_LOG(LogDino, Log, TEXT("Water data %s: %s (%d)"), *Path, bOk ? TEXT("loaded") : TEXT("missing"), M.N);
	Map = MoveTemp(M);
	UploadedTo = nullptr; bReset = true; RockCenter = FVector2f(1e9f, 1e9f);
	return bOk;
}

void UDinoWaterSubsystem::UploadMap()
{
	if (Map.N < 2 || !RtMapA || !RtMapB || !RtMapZ) return;
	if (RtMapA->SizeX != Map.N) RtMapA->ResizeTarget(Map.N, Map.N);
	if (RtMapB->SizeX != Map.N) RtMapB->ResizeTarget(Map.N, Map.N);
	if (RtMapZ->SizeX != Map.N) RtMapZ->ResizeTarget(Map.N, Map.N);
	FTextureRenderTargetResource* Rz = RtMapZ->GameThread_GetRenderTargetResource();
	FTextureRenderTargetResource* Ra = RtMapA->GameThread_GetRenderTargetResource();
	FTextureRenderTargetResource* Rb = RtMapB->GameThread_GetRenderTargetResource();
	if (!Ra || !Rb || !Rz || UploadedTo == Ra) return;
	// Loaded render target assets queue a first-frame clear. Resolve it before
	// filling the three CPU maps, otherwise WPO reads sea level in inland rivers.
	RtMapA->UpdateResourceImmediate(false);
	RtMapB->UpdateResourceImmediate(false);
	RtMapZ->UpdateResourceImmediate(false);
	UploadedTo = Ra;
	ENQUEUE_RENDER_COMMAND(DinoWaterMap)([Ra, Rb, Rz, N = Map.N, A = Map.A, B = Map.B, Z = Map.SurfaceZ](FRHICommandListImmediate& RHI)
	{
		const FUpdateTextureRegion2D Rg(0, 0, 0, 0, N, N);
		auto Up = [&](FTextureRenderTargetResource* R, int32 Stride, const void* Data)
		{
			FRHITexture* T = R->GetRenderTargetTexture();
			if (!T || T->GetSizeX() != uint32(N) || T->GetSizeY()!=uint32(N))
			{
				UE_LOG(LogDino, Error, TEXT("Water map upload missing target or invalid size, expected %d"), N);
				return;
			}
			RHI.Transition(FRHITransitionInfo(T, ERHIAccess::Unknown, ERHIAccess::CopyDest));
			RHI.UpdateTexture2D(T, 0, Rg, N * Stride, static_cast<const uint8*>(Data));
			RHI.Transition(FRHITransitionInfo(T, ERHIAccess::Unknown, ERHIAccess::SRVMask));
		};
		Up(Ra, 8, A.GetData()); Up(Rb, 4, B.GetData()); Up(Rz, 4, Z.GetData());
	});
}

void UDinoWaterSubsystem::ResetSimulation() { bReset = true; Clock = 0; Stamps.Reset(); Tramples.Reset(); if (Fx) Fx->P.Reset(); }

void UDinoWaterSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!bManual) Advance(FMath::Min(Dt, 0.05f));
}
void UDinoWaterSubsystem::Step(float Dt) { Advance(Dt); }

void UDinoWaterSubsystem::Advance(float Dt)
{
	UWorld* W = GetWorld();
	if (!W || !FApp::CanEverRender()) return;
	if (!bAssets) FindAssets();
	if (!bTriedData)
	{
		TActorIterator<ADinoWater> It(W);
		LoadData(It ? It->DataFile : FString(TEXT("Data/water.bin")));
	}
	UploadMap();
	if (bFocus) View = Focus;
	else if (W->ViewLocationsRenderedLastFrame.Num()) View = W->ViewLocationsRenderedLastFrame[0];
	Clock += Dt;

	if (!Fx)
	{
		FActorSpawnParameters S; S.ObjectFlags |= RF_Transient; S.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
#if WITH_EDITOR
		S.bHideFromSceneOutliner = true;
#endif
		Fx = W->SpawnActor<ADinoWaterFx>(S);
	}
	if (Fx && Dt > 0) Fx->Advance(*this, Dt, View);

	// the fine sheet with real waves round the camera, snapped to its coarsest cell so that its vertices keep their places in the world
	{
		const FDinoWaterPoint Here = WaterAt(View);
		if (Here.Shore < 2400.f) PatchAt.Z = Here.SurfaceZ;
		bPatch = CVarWaterPatch.GetValueOnGameThread() > 0 && Map.N > 1 && (Here.Shore < 2400.f) && FMath::Abs(View.Z - PatchAt.Z) < 2500.f;
		PatchAt.X = FMath::RoundToDouble(View.X / 80.0) * 80.0; PatchAt.Y = FMath::RoundToDouble(View.Y / 80.0) * 80.0;
		if (Fx) bPatch &= Fx->SetPatch(bPatch, PatchAt);
		else bPatch=false;
		if (bPatch && !bCheckedMap && Clock > .75 && FParse::Param(FCommandLine::Get(),TEXT("WaterProbe")))
		{
			bCheckedMap=true;
			const int32 X=FMath::Clamp(FMath::RoundToInt((PatchAt.X*.01-Map.Origin)/Map.Cell),0,Map.N-1);
			const int32 Y=FMath::Clamp(FMath::RoundToInt((PatchAt.Y*.01-Map.Origin)/Map.Cell),0,Map.N-1);
			FReadSurfaceDataFlags Flags(RCM_MinMax);
			Flags.SetLinearToGamma(false);
			TArray<FLinearColor> A;
			if (RtMapA->GameThread_GetRenderTargetResource()->ReadLinearColorPixels(A,Flags,FIntRect(X,Y,X+1,Y+1)) && A.Num())
			{
				const FLinearColor Cpu(Map.A[X+Map.N*Y]);
				UE_LOG(LogDino,Display,TEXT("[WaterProbe] patch %.1f %.1f surface %.1f cm, depth %.2f flow %.2f %.2f shore %.2f vs GPU %.2f %.2f %.2f %.2f"),
					PatchAt.X, PatchAt.Y, Here.SurfaceZ,Cpu.B,Cpu.R,Cpu.G,Cpu.A,A[0].B,A[0].R,A[0].G,A[0].A);
			}
		}
	}

	const float Cv = CVarWaterWind.GetValueOnGameThread();
	const float Want = TestWind >= 0 ? TestWind : Cv >= 0 ? Cv : NatureScalar(TEXT("WindSpeed"), 2.f);
	Wind = Wind < 0 ? Want : FMath::FInterpTo(Wind, Want, Dt, 0.25f);

	FWaterFrame F;
	F.Time = Clock; F.Dt = Dt; F.WindSpeed = Wind;
	const FVector Wd = NatureVector(TEXT("WindDir"), FVector(0.8, 0.6, 0)).GetSafeNormal2D();
	F.WindDir = Wd.IsNearlyZero() ? FVector2f(1, 0) : FVector2f(Wd.X, Wd.Y);
	F.bCaustics = CVarWaterCaustics.GetValueOnGameThread() > 0 && NatureScalar(TEXT("Daylight"), 1.f) > 0.03f;
	F.FlowMapOrigin = Map.Origin - Map.Cell * 0.5f; F.FlowMapSize = Map.N * Map.Cell;
	F.PrevCenter = Center;
	// windows move in steps of whole texels
	auto Snap = [](const FVector& V, float Cell) { return FVector2f(FMath::RoundToFloat(float(V.X * 0.01) / Cell) * Cell, FMath::RoundToFloat(float(V.Y * 0.01) / Cell) * Cell); };
	const FVector2f NewCenter = Snap(View, WaterSim::RippleSize / WaterSim::RippleN * 16);
	F.Center = Center = NewCenter;

	const float TCell = WaterSim::TrampleSize / WaterSim::TrampleN;
	const FVector2f NewT = Snap(View, TCell * 16);
	const FVector2f Dm = (NewT - TrampleCenter) / TCell;
	const bool bJump = FMath::Abs(Dm.X) >= WaterSim::TrampleN || FMath::Abs(Dm.Y) >= WaterSim::TrampleN;
	F.TrampleScroll = bJump ? FIntPoint(WaterSim::TrampleN, WaterSim::TrampleN) : FIntPoint(FMath::RoundToInt32(Dm.X), FMath::RoundToInt32(Dm.Y));
	TrampleDebt += Dt;

	const int32 Mode = CVarWaterRipples.GetValueOnGameThread();
	// boulders in the current near the camera stand in the same simulation as legs: bow wave, wake, foam
	if (Mode > 0 && Map.Rocks.Num())
	{
		const FVector2f V2(float(View.X * 0.01), float(View.Y * 0.01));
		if (FVector2f::DistSquared(V2, RockCenter) > 4.f)
		{
			RockCenter = V2; NearRocks.Reset();
			for (const FVector3f& R : Map.Rocks) if (FVector2f::DistSquared(FVector2f(R.X, R.Y), V2) < 22.f * 22.f) NearRocks.Add(R);
			NearRocks.Sort([&](const FVector3f& A, const FVector3f& B) { return FVector2f::DistSquared(FVector2f(A.X, A.Y), V2) < FVector2f::DistSquared(FVector2f(B.X, B.Y), V2); });
			if (NearRocks.Num() > 40) NearRocks.SetNum(40);
		}
		for (const FVector3f& R : NearRocks) { FWaterStamp S; S.Pos = FVector2f(R.X, R.Y); S.Radius = R.Z; S.Strength = 0.6f;
			// water breaks at a boulder only where it runs: calm pools leave no foam behind stones
			S.Foam = 0.55f * FMath::SmoothStep(0.35f, 1.2f, float(FlowAt(FVector(R.X, R.Y, 0) * 100.0).Size() * 0.01)); S.Type = 3; Stamps.Add(S); }
	}
	if (Stamps.Num()) LastRipple = Clock;
	F.bResetRipples = bReset;
	F.bRipples = Mode == 2 || (Mode == 1 && Clock - LastRipple < 28.0);
	F.bResetTrample = bReset;
	if (Tramples.Num()) LastTrample = Clock;
	F.bTrample = Tramples.Num() > 0 || (TrampleDebt > 0.1f && Clock - LastTrample < 260.0) || (F.TrampleScroll != FIntPoint::ZeroValue && Clock - LastTrample < 260.0);
	if (F.bTrample || bReset) { F.TrampleDt = TrampleDebt; TrampleDebt = 0; TrampleCenter = NewT; }
	else F.TrampleScroll = FIntPoint::ZeroValue;
	if (Clock - LastTrample >= 260.0) TrampleCenter = NewT;
	F.TrampleCenter = TrampleCenter;
	F.Stamps = MoveTemp(Stamps); F.Tramples = MoveTemp(Tramples);
	Stamps.Reset(); Tramples.Reset();
	bReset = false;

	if (MpcWater)
	{
		if (UMaterialParameterCollectionInstance* I = W->GetParameterCollectionInstance(MpcWater))
		{
			I->SetScalarParameterValue(TEXT("WaterTime"), float(FMath::Fmod(Clock, 3600.0)));
			I->SetScalarParameterValue(TEXT("WaveWind"), Wind);
			I->SetVectorParameterValue(TEXT("RippleCenter"), FLinearColor(Center.X, Center.Y, WaterSim::RippleSize, F.bRipples ? (Mode == 2 ? 1.f : float(FMath::Clamp((28.0 - (Clock - LastRipple)) / 8.0, 0.0, 1.0))) : 0.f));
			I->SetVectorParameterValue(TEXT("NearSheet"), FLinearColor(PatchAt.X * 0.01, PatchAt.Y * 0.01, 25.6f, bPatch ? 1.f : 0.f));
			I->SetVectorParameterValue(TEXT("WaterMap"), FLinearColor(F.FlowMapOrigin, F.FlowMapSize > 0 ? 1.f / F.FlowMapSize : 0.f, float(FMath::Max(Map.N, 1)), Map.N > 1 ? 1.f : 0.f));
		}
	}
	if (MpcNature)
	{
		if (UMaterialParameterCollectionInstance* I = W->GetParameterCollectionInstance(MpcNature))
		{
			I->SetVectorParameterValue(TEXT("TrampleOrigin"), FLinearColor(TrampleCenter.X * 100.f, TrampleCenter.Y * 100.f, 0, 0));
			I->SetScalarParameterValue(TEXT("TrampleSize"), WaterSim::TrampleSize * 100.f);
		}
	}

	auto Res = [](UTextureRenderTarget2D* T) { return T ? T->GameThread_GetRenderTargetResource() : nullptr; };
	F.Wave0 = Res(RtWave0); F.Wave1 = Res(RtWave1); F.River = Res(RtRiver);
	F.CausticLake = Res(RtCausticLake); F.CausticRiver = Res(RtCausticRiver);
	F.Ripple = Res(RtRipple); F.CoreRipples = Res(RtCoreRipples); F.Trample = Res(RtTrample);
	F.FlowMap = Map.N > 1 ? Res(RtMapA) : nullptr;
	F.bAmbient = F.Wave0 != nullptr;
	if (!Gpu.IsValid()) Gpu = MakeShared<FWaterGpuState>();
	ENQUEUE_RENDER_COMMAND(DinoWaterStep)([F = MoveTemp(F), S = Gpu](FRHICommandListImmediate& RHI) { WaterSim::Render_RenderThread(RHI, F, *S); });
}

// ------------------------------------------------------------------------------------------------ input
static FVector2f M2(const FVector& V) { return FVector2f(float(V.X * 0.01), float(V.Y * 0.01)); }

void UDinoWaterSubsystem::AddDisturbance(const FVector& L, float Radius, float Strength, const FVector& Velocity)
{
	if (Map.N > 1)
	{
		const FDinoWaterPoint P = WaterAt(L);
		if (!P.bWater) return;
	}
	const FVector Rel = Velocity - (Map.N > 1 ? FlowAt(L) : FVector::ZeroVector);
	const float Dt = bManual ? 1.f / 60.f : GetWorld()->GetDeltaSeconds();
	if (Fx && FVector::DistSquared(L, View) < FMath::Square(9000.0)) Fx->Spray(L, Radius, FVector(Rel.X, Rel.Y, 0) * FMath::Min(Strength, 1.5f), Dt);
	if (FMath::Max(FMath::Abs(L.X - View.X), FMath::Abs(L.Y - View.Y)) > WaterSim::RippleSize * 50.f || Stamps.Num() > 160) return;
	FWaterStamp S; S.Pos = M2(L); S.Radius = FMath::Clamp(Radius * 0.01f, 0.05f, 3.f); S.Strength = Strength; S.Velocity = M2(Velocity); S.Foam = 1.f; S.Type = 0;
	Stamps.Add(S);
}

void UDinoWaterSubsystem::AddImpulse(const FVector& L, float Radius, float HeightCm, float Foam)
{
	if (FMath::Max(FMath::Abs(L.X - View.X), FMath::Abs(L.Y - View.Y)) > WaterSim::RippleSize * 50.f || Stamps.Num() > 200) return;
	FWaterStamp S; S.Pos = M2(L); S.Radius = FMath::Clamp(Radius * 0.01f, 0.05f, 3.f); S.Strength = FMath::Clamp(HeightCm * 0.01f, -0.3f, 0.3f); S.Foam = Foam; S.Type = 1;
	Stamps.Add(S);
}

void UDinoWaterSubsystem::Splash(const FVector& L, float Radius, float Speed, const FVector& Direction)
{
	if (Map.N > 1 && !WaterAt(L).bWater) return;
	const float S = Speed * 0.01f;
	AddImpulse(L, Radius * 1.15f, -FMath::Clamp(S * Radius * 0.12f, 0.2f, 14.f), FMath::Clamp((S - 0.5f) * 0.6f, 0.f, 1.f));
	if (Fx && FVector::DistSquared(L, View) < FMath::Square(15000.0)) Fx->Burst(L, Radius, Speed, Direction);
}

void UDinoWaterSubsystem::AddTremor(const FVector& L, float Strength, float Radius)
{
	FWaterStamp S; S.Pos = M2(L); S.Radius = FMath::Max(Radius * 0.01f, 1.f); S.Strength = FMath::Clamp(Strength, 0.f, 4.f) * 0.004f; S.Type = 2;
	Stamps.Add(S);
}

void UDinoWaterSubsystem::AddTrample(const FVector& L, float Radius, const FVector& Direction, float Strength, float Wet)
{
	if (FMath::Max(FMath::Abs(L.X - View.X), FMath::Abs(L.Y - View.Y)) > WaterSim::TrampleSize * 50.f || Tramples.Num() > 256) return;
	FWaterStamp S; S.Pos = M2(L); S.Radius = FMath::Max(Radius * 0.01f, 0.08f); S.Strength = FMath::Clamp(Strength, 0.f, 1.f);
	const FVector D = Direction.GetSafeNormal2D(); S.Velocity = FVector2f(D.X, D.Y); S.Foam = 1.f; S.Type = Wet;
	Tramples.Add(S);
}

// ------------------------------------------------------------------------------------------------ queries
FDinoWaterPoint UDinoWaterSubsystem::WaterAt(const FVector& L) const
{
	FDinoWaterPoint R; float Z; FVector4f A, B;
	if (!Map.Sample(L.X * 0.01, L.Y * 0.01, Z, A, B)) return R;
	R.SurfaceZ = Z * 100.f; R.Depth = A.Z * 100.f; R.bWater = A.Z > 0.f; R.Shore = A.W * 100.f; R.Riffle = B.X;
	R.Flow = R.bWater ? FVector(A.X, A.Y, 0) * 100.0 : FVector::ZeroVector;
	return R;
}
bool UDinoWaterSubsystem::SurfaceAt(const FVector& L, float& Z, float& D) const { const FDinoWaterPoint P = WaterAt(L); Z = P.SurfaceZ; D = P.Depth; return P.bWater; }
float UDinoWaterSubsystem::DepthAt(const FVector& L) const { const FDinoWaterPoint P = WaterAt(L); return P.bWater ? P.Depth : 0.f; }
FVector UDinoWaterSubsystem::FlowAt(const FVector& L) const { return WaterAt(L).Flow; }
