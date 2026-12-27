#include "DinoWater.h"
#include "DinoEnv.h"
#include "DinoReserve.h"
#include "DinoTypes.h"
#include "DinoView.h"
#include "DinoWorldMap.h"
#include "Async/Async.h"
#include "Async/ParallelFor.h"
#include "Components/DecalComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PostProcessComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "HAL/IConsoleManager.h"

namespace
{
	// Surface controls for matched in-engine comparison shots. Values persist across
	// camera cuts. Keep the unmodified physical coefficient in the material.
	TAutoConsoleVariable<float> WaterSpec(TEXT("dino.water.spec"), 0.255f, TEXT("Specular level of the air-water boundary."));
	TAutoConsoleVariable<float> WaterWind(TEXT("dino.water.waves"), 1.f, TEXT("Relative amplitude of the lake wave spectrum."));
	TAutoConsoleVariable<float> WaterScatter(TEXT("dino.water.scatter"), 1.f, TEXT("Relative density of suspended sediment."));
	TAutoConsoleVariable<float> WaterWhite(TEXT("dino.water.white"), 1.f, TEXT("White water of the river: 0 none, 1 normal, above 1 wilder."));
	TAutoConsoleVariable<float> WaterBed(TEXT("dino.water.bed"), 1.f, TEXT("Cobbles that the water shader draws on the bed: 0 the bare ground, 1 stones."));
	TAutoConsoleVariable<float> WaterDensity(TEXT("dino.water.density"), 1.f, TEXT("Water column absorption scale."));
	constexpr float NoWater = -100000.f;
	constexpr float TileCm = 3200.f;
	constexpr int32 StoneRes = 512;
	constexpr float StoneCell = 25.f;

	template <typename T>
	UTexture2D* MakeTexture(const TArray64<T>& Data, int32 Res, EPixelFormat Format, const TCHAR* Name)
	{
		UTexture2D* Tex = UTexture2D::CreateTransient(Res, Res, Format, MakeUniqueObjectName(GetTransientPackage(), UTexture2D::StaticClass(), FName(Name)));
		if (!Tex) return nullptr;
		Tex->SRGB = false;
		Tex->Filter = TF_Bilinear;
		Tex->AddressX = Tex->AddressY = TA_Clamp;
		Tex->NeverStream = true;
		FTexture2DMipMap& Mip = Tex->GetPlatformData()->Mips[0];
		void* Dst = Mip.BulkData.Lock(LOCK_READ_WRITE);
		FMemory::Memcpy(Dst, Data.GetData(), Data.Num() * sizeof(T));
		Mip.BulkData.Unlock();
		Tex->UpdateResource();
		return Tex;
	}
}

void FDinoWaveSet::Init(int32 Seed, int32 Count, float Tile, float MinLambda, float MaxLambda, bool bInDirectional)
{
	TileCm = Tile;
	bDirectional = bInDirectional;
	FRandomStream R(Seed);
	TSet<FIntPoint> Used;
	for (int32 Try = 0; Try < 20000 && Waves.Num() < Count; ++Try)
	{
		// Equal slope per octave of wave length.
		const float Lambda = MinLambda * FMath::Pow(MaxLambda / MinLambda, (Waves.Num() + R.FRand()) / Count);
		const float A = R.FRandRange(0.f, UE_TWO_PI);
		const FIntPoint P(FMath::RoundToInt(FMath::Cos(A) * Tile / Lambda), FMath::RoundToInt(FMath::Sin(A) * Tile / Lambda));
		if (P == FIntPoint::ZeroValue || Used.Contains(P)) continue;
		Used.Add(P);
		FWave W;
		W.N = P.X;
		W.M = P.Y;
		W.K = UE_TWO_PI * FMath::Sqrt((float)(P.X * P.X + P.Y * P.Y)) / Tile;
		W.Omega = FMath::Sqrt(981.f * W.K + 74.f * W.K * W.K * W.K);
		W.Phase0 = R.FRand();
		W.Angle = FMath::Atan2((float)P.Y, (float)P.X);
		W.Weight = R.FRandRange(0.5f, 1.2f);
		Waves.Add(W);
	}
}

TArray<FDinoWave> FDinoWaveSet::At(double Time, float WindDir) const
{
	TArray<FDinoWave> Out;
	Out.Reserve(Waves.Num());
	float Sum = 0.f;
	for (const FWave& W : Waves)
	{
		float Slope = W.Weight;
		if (bDirectional)
		{
			const float C = FMath::Cos(W.Angle - WindDir);
			Slope *= C > 0.f ? 0.12f + C * C : 0.12f * (1.f + C);
		}
		FDinoWave& X = Out.AddDefaulted_GetRef();
		X.N = W.N;
		X.M = W.M;
		X.Phase = (float)FMath::Frac(W.Phase0 - Time * TimeScale * W.Omega / UE_DOUBLE_TWO_PI);
		X.Amp = Slope / W.K;
		Sum += Slope * Slope * 0.5f;
	}
	const float Norm = 0.1f / FMath::Sqrt(FMath::Max(Sum, 1e-6f));
	for (FDinoWave& X : Out) X.Amp *= Norm;
	return Out;
}

ADinoWater::ADinoWater()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ADinoWater::BeginPlay()
{
	Super::BeginPlay();
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	if (!Map.WaterRaw.Num())
	{
		UE_LOG(LogDino, Warning, TEXT("Water: no world data, nothing to build"));
		return;
	}
	if (UDinoReserveSubsystem* R = GetWorld()->GetSubsystem<UDinoReserveSubsystem>()) R->PartStarted();
	Waves[0].Init(11, 64, 3200.f, 110.f, 1300.f, true);
	Waves[1].Init(23, 64, 400.f, 5.f, 95.f, true);
	Waves[2].Init(37, 64, 800.f, 14.f, 240.f, false);
	Waves[0].Sharp = 0.5f;
	Waves[2].Sharp = 0.5f;
	Waves[2].TimeScale = 0.30f;      // boils and standing waves change slowly in the frame of the water
	Pending = Async(EAsyncExecution::ThreadPool, []() { return BuildMaps(); });
}

TSharedPtr<ADinoWater::FMaps, ESPMode::ThreadSafe> ADinoWater::BuildMaps()
{
	const double T0 = FPlatformTime::Seconds();
	const FDinoWorldMap& W = FDinoWorldMap::Get();
	const int32 N = W.MaskRes;
	const int64 Num = (int64)N * N;
	TSharedPtr<FMaps, ESPMode::ThreadSafe> Out = MakeShared<FMaps, ESPMode::ThreadSafe>();
	Out->Res = N;
	auto X = [&](int32 i) { return i * W.MaskStep - W.Half; };

	TArray64<float> Ground;
	Ground.SetNumUninitialized(Num);
	TArray64<float>& Level = Out->Level;
	Level.SetNumUninitialized(Num);
	ParallelFor(N, [&](int32 Y)
	{
		for (int32 i = 0; i < N; ++i)
		{
			const int64 K = (int64)Y * N + i;
			Ground[K] = W.Height(X(i), X(Y));
			Level[K] = W.WaterRaw[K] ? W.WaterRaw[K] * W.HeightScale + W.HeightOffset : NoWater;
		}
	});
	// Smooth the 16 bit steps of the sloping river.
	auto Smooth = [&](TArray64<float>& A)
	{
		const TArray64<float> S = A;
		ParallelFor(N, [&](int32 Y)
		{
			if (Y == 0 || Y == N - 1) return;
			for (int32 i = 1; i < N - 1; ++i)
			{
				const int64 K = (int64)Y * N + i;
				if (S[K] <= NoWater) continue;
				float Sum = 0.f, Wt = 0.f;
				for (int32 dy = -1; dy <= 1; ++dy) for (int32 dx = -1; dx <= 1; ++dx)
				{
					const float V = S[K + dy * N + dx];
					if (V > NoWater && FMath::Abs(V - S[K]) < 40.f) { Sum += V; Wt += 1.f; }
				}
				A[K] = Sum / Wt;
			}
		});
	};
	Smooth(Level);
	Smooth(Level);
	// Continue the surface into the banks, so that the ground cuts a clean shoreline.
	for (int32 Pass = 0; Pass < 4; ++Pass)
	{
		const TArray64<float> S = Level;
		ParallelFor(N, [&](int32 Y)
		{
			if (Y == 0 || Y == N - 1) return;
			for (int32 i = 1; i < N - 1; ++i)
			{
				const int64 K = (int64)Y * N + i;
				if (S[K] > NoWater) continue;
				float Sum = 0.f, Wt = 0.f;
				for (int32 dy = -1; dy <= 1; ++dy) for (int32 dx = -1; dx <= 1; ++dx)
				{
					const float V = S[K + dy * N + dx];
					if (V > NoWater) { Sum += V; Wt += 1.f; }
				}
				if (Wt > 0.f && Ground[K] > Sum / Wt - 6.f) Level[K] = Sum / Wt;
			}
		});
	}

	// Distance to the shore in metres (chamfer), inside the water only.
	TArray64<float> Dist;
	Dist.SetNumUninitialized(Num);
	const float Step = (float)W.MaskStep * 0.01f, Diag = Step * 1.4142f;
	for (int64 K = 0; K < Num; ++K)
	{
		const float D = Level[K] - Ground[K];
		// The first wet cell already lies about half a cell away from the edge; shallow cells are nearer.
		Dist[K] = D <= 0.f ? 0.f : D < 30.f ? 1.e6f : 1.e6f;
	}
	for (int32 Y = 1; Y < N - 1; ++Y) for (int32 i = 1; i < N - 1; ++i)
	{
		const int64 K = (int64)Y * N + i;
		Dist[K] = FMath::Min(Dist[K], FMath::Min(FMath::Min(Dist[K - 1], Dist[K - N]) + Step, FMath::Min(Dist[K - N - 1], Dist[K - N + 1]) + Diag));
	}
	for (int32 Y = N - 2; Y > 0; --Y) for (int32 i = N - 2; i > 0; --i)
	{
		const int64 K = (int64)Y * N + i;
		Dist[K] = FMath::Min(Dist[K], FMath::Min(FMath::Min(Dist[K + 1], Dist[K + N]) + Step, FMath::Min(Dist[K + N + 1], Dist[K + N - 1]) + Diag));
	}

	Out->Flow.SetNumUninitialized(Num);
	Out->Misc.SetNumUninitialized(Num);
	ParallelFor(N, [&](int32 Y)
	{
		for (int32 i = 0; i < N; ++i)
		{
			const int64 K = (int64)Y * N + i;
			FVector2f F(0.f, 0.f);
			float Wt = 0.f;
			for (int32 dy = -1; dy <= 1; ++dy) for (int32 dx = -1; dx <= 1; ++dx)
			{
				const int32 A = FMath::Clamp(i + dx, 0, N - 1), B = FMath::Clamp(Y + dy, 0, N - 1);
				const int64 Q = (int64)B * N + A;
				if (!W.WaterRaw[Q]) continue;
				const float G = (dx ? 1.f : 2.f) * (dy ? 1.f : 2.f);
				F += FVector2f(W.FlowRaw[Q * 2], W.FlowRaw[Q * 2 + 1]) * (3.f / 127.f) * G;
				Wt += G;
			}
			if (Wt > 0.f) F /= Wt;
			const float D = Level[K] > NoWater ? (Level[K] - Ground[K]) * 0.01f : -5.f;
			const float Speed = F.Size();
			const float Froude = Speed / FMath::Sqrt(9.81f * FMath::Max(D, 0.08f));
			const float Turb = D > 0.01f ? FMath::SmoothStep(0.22f, 0.70f, Froude) * FMath::SmoothStep(0.25f, 0.8f, Speed) : 0.f;
			Out->Flow[K] = FFloat16Color(FLinearColor(F.X, F.Y, FMath::Clamp(D, -20.f, 60.f), FMath::Min(Dist[K], 500.f)));
			Out->Misc[K] = FColor(W.MaskCanopy.Num() ? W.MaskCanopy[K] : 0, (uint8)(Turb * 255.f), 0, 255);
		}
	});
	UE_LOG(LogDino, Display, TEXT("Water: maps %d x %d built in %.2f s"), N, N, FPlatformTime::Seconds() - T0);
	return Out;
}

void ADinoWater::AddStones(const TArray<FVector4f>& Stones)
{
	const FDinoWorldMap& W = FDinoWorldMap::Get();
	for (const FVector4f& S : Stones)
	{
		const float L = W.Water(S.X, S.Y);
		// Only what reaches near the surface of moving water disturbs it.
		if (L > S.Z && S.Z + S.W * 1.1f > L - 12.f && W.Flow(S.X, S.Y).Size() > 15.f) WetStones.Add(S);
	}
	StoneOrigin = FVector2D(1e12);
}

TArray64<FFloat16Color> ADinoWater::BuildStoneWindow(TArray<FVector4f> Stones, FVector2D Origin)
{
	// R, G: change of the flow relative to its speed (world axes); B: foam; A: height of the pillow and the hollow in cm.
	TArray64<FLinearColor> Acc;
	Acc.SetNumZeroed(StoneRes * StoneRes);
	const FDinoWorldMap& W = FDinoWorldMap::Get();
	for (const FVector4f& S : Stones)
	{
		const FVector2f V = W.Flow(S.X, S.Y);
		const float Speed = V.Size() * 0.01f;
		const FVector2f D = V.GetSafeNormal(), N(-D.Y, D.X);
		const float R = S.W, Reach = R * 7.f + 60.f;
		const float Lx = S.X - (float)Origin.X, Ly = S.Y - (float)Origin.Y;
		const int32 X0 = FMath::Max(0, (int32)((Lx - Reach) / StoneCell)), X1 = FMath::Min(StoneRes - 1, (int32)((Lx + Reach) / StoneCell));
		const int32 Y0 = FMath::Max(0, (int32)((Ly - Reach) / StoneCell)), Y1 = FMath::Min(StoneRes - 1, (int32)((Ly + Reach) / StoneCell));
		const float Force = FMath::Clamp(Speed / 1.1f, 0.f, 1.4f);
		for (int32 y = Y0; y <= Y1; ++y) for (int32 x = X0; x <= X1; ++x)
		{
			const FVector2f P((x + 0.5f) * StoneCell - Lx, (y + 0.5f) * StoneCell - Ly);
			const float A = FVector2f::DotProduct(P, D) / R, B = FVector2f::DotProduct(P, N) / R;      // along and across, in radii
			const float Q = FMath::Max(A * A + B * B, 1.f);
			FLinearColor& C = Acc[(int64)y * StoneRes + x];
			// Flow around a cylinder in front, a slow wake behind.
			float U = -(A * A - B * B) / (Q * Q), T = -2.f * A * B / (Q * Q);
			const float Lee = FMath::Exp(-FMath::Max(A, 0.f) / 3.5f) * (A > 0.f ? 1.f : 0.f);
			U -= 0.75f * Lee * FMath::Exp(-B * B * 1.3f);
			const float Fade = FMath::Clamp((Reach / R - FMath::Sqrt(Q)) / 2.f, 0.f, 1.f);
			C.R += (D.X * U + N.X * T) * Fade;
			C.G += (D.Y * U + N.Y * T) * Fade;
			// Shear lines that leave the shoulders of the stone carry the foam.
			const float Line = (FMath::Abs(B) - 0.95f - 0.12f * FMath::Max(A, 0.f)) / (0.20f + 0.07f * FMath::Max(A, 0.f));
			const float Foam = FMath::Exp(-Line * Line) * FMath::Clamp((A + 0.25f) * 2.f, 0.f, 1.f) * FMath::Exp(-FMath::Max(A, 0.f) / 3.2f);
			const float Boil = 0.7f * Lee * FMath::Exp(-B * B * 1.8f) * FMath::Exp(-FMath::Square(A - 1.6f));
			C.B = FMath::Max(C.B, FMath::Max(Foam, Boil) * Force * Fade);
			const float Ring = FMath::Exp(-FMath::Square((FMath::Sqrt(A * A + B * B) - 1.15f) / 0.35f));
			C.A += (Ring * (A < 0.f ? 1.f : -0.7f) * FMath::Min(1.f, FMath::Abs(A)) * 5.f + 1.6f * Foam) * Force * FMath::Min(1.f, R / 35.f);
		}
	}
	TArray64<FFloat16Color> Out;
	Out.SetNumUninitialized(Acc.Num());
	for (int64 i = 0; i < Acc.Num(); ++i) Out[i] = FFloat16Color(Acc[i]);
	return Out;
}

void ADinoWater::UpdateStones(const FVector& Eye)
{
	if (!WetStones.Num()) return;
	constexpr float Size = StoneRes * StoneCell;
	if (StonePending.IsValid())
	{
		if (!StonePending.IsReady()) return;
		const TArray64<FFloat16Color> Data = StonePending.Get();
		StonePending.Reset();
		StoneOrigin = StonePendingOrigin;
		StoneTex = MakeTexture(Data, StoneRes, PF_FloatRGBA, TEXT("DinoWaterStones"));
		WaterMat->SetTextureParameterValue(TEXT("Stones"), StoneTex);
		WaterMat->SetVectorParameterValue(TEXT("StoneWin"), FLinearColor((float)StoneOrigin.X, (float)StoneOrigin.Y, Size, 1.f));
		return;
	}
	const FVector2D C = StoneOrigin + FVector2D(Size * 0.5);
	if (FMath::Max(FMath::Abs(Eye.X - C.X), FMath::Abs(Eye.Y - C.Y)) < 2400.0) return;
	StonePendingOrigin = FVector2D(FMath::GridSnap(Eye.X - Size * 0.5, (double)StoneCell), FMath::GridSnap(Eye.Y - Size * 0.5, (double)StoneCell));
	TArray<FVector4f> Near;
	for (const FVector4f& S : WetStones)
	{
		if (FMath::Abs(S.X - Eye.X) < Size * 0.5 + 800.0 && FMath::Abs(S.Y - Eye.Y) < Size * 0.5 + 800.0) Near.Add(S);
	}
	StonePending = Async(EAsyncExecution::ThreadPool, [Near = MoveTemp(Near), O = StonePendingOrigin]() { return BuildStoneWindow(Near, O); });
}

void ADinoWater::SetShared(UMaterialInstanceDynamic* M) const
{
	if (!M) return;
	M->SetTextureParameterValue(TEXT("Level"), LevelTex);
	M->SetTextureParameterValue(TEXT("Flow"), FlowTex);
	M->SetTextureParameterValue(TEXT("Misc"), MiscTex);
	M->SetVectorParameterValue(TEXT("Map"), MapParam);
}

void ADinoWater::FinishBuild(const FMaps& Maps)
{
	const FDinoWorldMap& W = FDinoWorldMap::Get();
	const int32 N = Maps.Res;
	LevelTex = MakeTexture(Maps.Level, N, PF_R32_FLOAT, TEXT("DinoWaterLevel"));
	FlowTex = MakeTexture(Maps.Flow, N, PF_FloatRGBA, TEXT("DinoWaterFlow"));
	MiscTex = MakeTexture(Maps.Misc, N, PF_B8G8R8A8, TEXT("DinoWaterMisc"));
	MapParam = FLinearColor((float)W.Half, (float)W.MaskStep, (float)N, 0.f);
	const TCHAR* WaveNames[3] = { TEXT("RT_WaveL"), TEXT("RT_WaveS"), TEXT("RT_WaveR") };
	for (int32 i = 0; i < 3; ++i) WaveRT[i] = LoadObject<UTextureRenderTarget2D>(nullptr, *FString::Printf(TEXT("/Game/World/%s.%s"), WaveNames[i], WaveNames[i]));

	UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/M_Water.M_Water"));
	if (!Mat) { UE_LOG(LogDino, Error, TEXT("Water: no material /Game/World/M_Water")); return; }
	WaterMat = UMaterialInstanceDynamic::Create(Mat, this);
	SetShared(WaterMat);

	for (int32 i = 0; i < NumLods; ++i)
	{
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/World/SM_WaterTile%d.SM_WaterTile%d"), i, i)));
		C->SetMaterial(0, WaterMat);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		C->SetCastShadow(false);
		C->SetReceivesDecals(false);
		C->bAffectDynamicIndirectLighting = false;
		C->bAffectDistanceFieldLighting = false;
		C->SetVisibleInRayTracing(false);
		C->bUseAsOccluder = false;
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		LodMeshes.Add(C);
	}

	// Tiles that hold water.
	const int32 Cells = FMath::RoundToInt32(TileCm / W.MaskStep);
	const int32 Per = FMath::CeilToInt32((float)(N - 1) / Cells);
	for (int32 TY = 0; TY < Per; ++TY) for (int32 TX = 0; TX < Per; ++TX)
	{
		float Lo = 1.e9f, Hi = -1.e9f;
		bool bWet = false;
		for (int32 y = TY * Cells; y <= FMath::Min((TY + 1) * Cells, N - 1); ++y) for (int32 x = TX * Cells; x <= FMath::Min((TX + 1) * Cells, N - 1); ++x)
		{
			const int64 K = (int64)y * N + x;
			const float L = Maps.Level[K];
			if (L <= NoWater) continue;
			Lo = FMath::Min(Lo, L);
			Hi = FMath::Max(Hi, L);
			bWet |= Maps.Flow[K].B.GetFloat() > 0.f;
		}
		if (!bWet) continue;
		FTile& T = Tiles.AddDefaulted_GetRef();
		T.Centre = FVector2f((float)((TX + 0.5) * TileCm - W.Half), (float)((TY + 0.5) * TileCm - W.Half));
		T.Z = (Lo + Hi) * 0.5f;
		T.Lod = -1;
	}

	if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/M_WetShore.M_WetShore")))
	{
		ShoreMat = UMaterialInstanceDynamic::Create(M, this);
		SetShared(ShoreMat);
		Shore = NewObject<UDecalComponent>(this);
		Shore->DecalSize = FVector(1500.f, 7000.f, 7000.f);
		Shore->SetDecalMaterial(ShoreMat);
		Shore->SetRelativeRotation(FRotator(-90.f, 0.f, 0.f));
		Shore->SetFadeScreenSize(0.f);
		Shore->SetSortOrder(-10);
		Shore->SetupAttachment(RootComponent);
		Shore->RegisterComponent();
	}
	if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/M_Underwater.M_Underwater")))
	{
		BelowMat = UMaterialInstanceDynamic::Create(M, this);
		Below = NewObject<UPostProcessComponent>(this);
		Below->bUnbound = true;
		Below->Priority = 50.f;
		Below->Settings.AddBlendable(BelowMat.Get(), 1.f);
		Below->bEnabled = false;
		Below->SetupAttachment(RootComponent);
		Below->RegisterComponent();
	}
	TArray<FVector4f> Boulders;
	for (const FDinoTrunk& T : W.Trunks) if (T.Kind == 3) Boulders.Add(FVector4f(T.Base.X, T.Base.Y, T.Base.Z, T.RadiusCm));
	AddStones(Boulders);
	bReady = true;
	UE_LOG(LogDino, Display, TEXT("Water: %d tiles, %d stones in running water"), Tiles.Num(), WetStones.Num());
	if (UDinoReserveSubsystem* R = GetWorld()->GetSubsystem<UDinoReserveSubsystem>()) R->PartReady();
}

void ADinoWater::UpdateLods(const FVector& Eye, float Zoom, bool bForce)
{
	uint32 Changed = 0;
	for (FTile& T : Tiles)
	{
		const float DX = FMath::Max(0.f, FMath::Abs(T.Centre.X - (float)Eye.X) - TileCm * 0.5f);
		const float DY = FMath::Max(0.f, FMath::Abs(T.Centre.Y - (float)Eye.Y) - TileCm * 0.5f);
		const float D = FMath::Sqrt(DX * DX + DY * DY) / Zoom;
		// 25 cm cells up to 26 m, then every doubling of the distance halves the density.
		int32 L = 0;
		for (float Lim = 2600.f; L < NumLods - 1 && D > Lim * (T.Lod >= 0 && T.Lod <= L ? 1.1f : 1.f); Lim *= 2.f) ++L;
		if (L == T.Lod && !bForce) continue;
		if (T.Lod >= 0) Changed |= 1u << T.Lod;
		Changed |= 1u << L;
		T.Lod = (int8)L;
	}
	for (int32 i = 0; i < NumLods; ++i)
	{
		if (!(Changed & (1u << i)) || !LodMeshes.IsValidIndex(i)) continue;
		TArray<FTransform> X;
		for (const FTile& T : Tiles) if (T.Lod == i) X.Add(FTransform(FVector(T.Centre.X, T.Centre.Y, T.Z)));
		LodMeshes[i]->ClearInstances();
		if (X.Num()) LodMeshes[i]->AddInstances(X, false, true);
	}
}

void ADinoWater::Tick(float Dt)
{
	Super::Tick(Dt);
	if (Pending.IsValid() && Pending.IsReady())
	{
		FinishBuild(*Pending.Get());
		Pending.Reset();
	}
	if (!bReady) return;
	const FDinoView V = FDinoView::Of(GetWorld());
	if (FVector::DistSquared2D(V.Pos, LastEye) > FMath::Square(300.f) || FMath::Abs(V.Zoom - LastZoom) > 0.2f)
	{
		UpdateLods(V.Pos, V.Zoom, LastZoom == 0.f);
		LastEye = V.Pos;
		LastZoom = V.Zoom;
	}
	UpdateStones(V.Pos);
	if (WaterMat)
	{
		const float W = FMath::Clamp(WaterWind.GetValueOnGameThread(), 0.f, 3.f);
		const float Rho = FMath::Clamp(WaterDensity.GetValueOnGameThread(), 0.f, 6.f);
		const float Cloud = FMath::Clamp(WaterScatter.GetValueOnGameThread(), 0.f, 5.f);
		WaterMat->SetScalarParameterValue(TEXT("Specular"), FMath::Clamp(WaterSpec.GetValueOnGameThread(), 0.f, 1.f));
		WaterMat->SetVectorParameterValue(TEXT("Tune"), FLinearColor(W, FMath::Clamp(WaterWhite.GetValueOnGameThread(), 0.f, 2.f), 1.f, FMath::Clamp(WaterBed.GetValueOnGameThread(), 0.f, 1.f)));
		WaterMat->SetVectorParameterValue(TEXT("Tint"), FLinearColor(0.40f * Rho, 0.095f * Rho, 0.115f * Rho, Cloud));
	}
	const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
	const double Now = GetWorld()->GetTimeSeconds();
	const float Dir = FMath::DegreesToRadians(E.WindDirDeg);
	for (int32 i = 0; i < 3; ++i) FDinoGpu::DrawWaves(WaveRT[i], Waves[i].TileCm, Waves[i].Sharp, Waves[i].At(Now, Dir));

	const float Level = FDinoWorldMap::Get().Water(V.Pos.X, V.Pos.Y);
	if (Shore)
	{
		const float Z = Level > -1.e6f ? Level : FDinoWorldMap::Get().Height(V.Pos.X, V.Pos.Y);
		const FVector C(V.Pos.X + V.Dir.X * 4500.0, V.Pos.Y + V.Dir.Y * 4500.0, Z);
		Shore->SetWorldLocation(C);
		ShoreMat->SetVectorParameterValue(TEXT("Box"), FLinearColor(C.X, C.Y, C.Z, 7000.f));
	}
	if (Below)
	{
		Below->bEnabled = Level > -1.e6f && V.Pos.Z < Level + 1.f;
		if (Below->bEnabled) BelowMat->SetScalarParameterValue(TEXT("SurfaceZ"), Level);
	}
}
