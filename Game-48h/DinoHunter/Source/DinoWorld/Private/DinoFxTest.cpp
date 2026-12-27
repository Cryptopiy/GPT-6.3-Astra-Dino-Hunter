#include "DinoFxTest.h"
#include "DinoEnv.h"
#include "DinoWorldFx.h"
#include "DinoWorldMap.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Materials/MaterialInterface.h"
#include "MeshDescription.h"
#include "StaticMeshAttributes.h"

namespace
{
	/** A regular grid as an ordinary static mesh, made at run time. */
	UStaticMesh* GridMesh(UObject* Outer, int32 N, float Step, const FVector2D& Centre, UMaterialInterface* Mat, TFunctionRef<float(double, double)> Z)
	{
		FMeshDescription D;
		FStaticMeshAttributes A(D);
		A.Register();
		TVertexAttributesRef<FVector3f> Pos = A.GetVertexPositions();
		TVertexInstanceAttributesRef<FVector3f> Nrm = A.GetVertexInstanceNormals(), Tan = A.GetVertexInstanceTangents();
		TVertexInstanceAttributesRef<float> Sgn = A.GetVertexInstanceBinormalSigns();
		TVertexInstanceAttributesRef<FVector2f> Uv = A.GetVertexInstanceUVs();
		const FPolygonGroupID G = D.CreatePolygonGroup();
		A.GetPolygonGroupMaterialSlotNames()[G] = TEXT("mat");
		D.ReserveNewVertices((N + 1) * (N + 1));
		D.ReserveNewVertexInstances((N + 1) * (N + 1));
		D.ReserveNewTriangles(N * N * 2);
		for (int32 y = 0; y <= N; ++y) for (int32 x = 0; x <= N; ++x)
		{
			const double X = Centre.X + (x - N * 0.5) * Step, Y = Centre.Y + (y - N * 0.5) * Step;
			const FVertexID V = D.CreateVertex();
			Pos[V] = FVector3f((float)X, (float)Y, Z(X, Y));
			const FVertexInstanceID I = D.CreateVertexInstance(V);
			Nrm[I] = FVector3f(Z(X - Step, Y) - Z(X + Step, Y), Z(X, Y - Step) - Z(X, Y + Step), 2.f * Step).GetSafeNormal();
			Tan[I] = FVector3f(1, 0, 0);
			Sgn[I] = 1.f;
			Uv.Set(I, 0, FVector2f((float)x / N, (float)y / N));
		}
		for (int32 y = 0; y < N; ++y) for (int32 x = 0; x < N; ++x)
		{
			const int32 K = y * (N + 1) + x;
			const FVertexInstanceID a(K), b(K + 1), c(K + N + 1), d(K + N + 2);
			D.CreateTriangle(G, { a, c, d });
			D.CreateTriangle(G, { a, d, b });
		}
		UStaticMesh* M = NewObject<UStaticMesh>(Outer);
		M->GetStaticMaterials().Add(FStaticMaterial(Mat, TEXT("mat")));
		M->bGenerateMeshDistanceField = true;
		UStaticMesh::FBuildMeshDescriptionsParams P;
		P.bFastBuild = true;
		P.bMarkPackageDirty = false;
		P.bBuildSimpleCollision = false;
		P.bCommitMeshDescription = false;
		M->BuildFromMeshDescriptions({ &D }, P);
		return M;
	}
}

ADinoFxTest::ADinoFxTest()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ADinoFxTest::BeginPlay() { Super::BeginPlay(); }

void ADinoFxTest::BuildStage()
{
	UWorld* W = GetWorld();
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	auto Put = [&](UStaticMesh* M)
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(M);
		C->SetUsingAbsoluteLocation(true);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->RegisterComponent();
		Keep.Add(M);
	};
	const FVector2D C(FMath::GridSnap(GetActorLocation().X, 100.0), FMath::GridSnap(GetActorLocation().Y, 100.0));
	UMaterialInterface* Near = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Dev/water/M_TestGround.M_TestGround"));
	UMaterialInterface* Far = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Dev/water/M_TestFar.M_TestFar"));
	Put(GridMesh(this, 360, 50.f, C, Near, [&](double X, double Y) { return Map.Height(X, Y); }));
	const double NearHalf = 180 * 50.0;
	Put(GridMesh(this, 720, 1600.f, FVector2D(150000.0, 0.0), Far, [&](double X, double Y)
	{
		const double In = Map.Half - 800.0;
		float H = Map.Height(FMath::Clamp(X, -In, In), FMath::Clamp(Y, -In, In));
		if (FMath::Abs(X - C.X) < NearHalf - 1600.0 && FMath::Abs(Y - C.Y) < NearHalf - 1600.0) H -= 900.f;
		const double Out = FMath::Max(0.0, FMath::Max(FMath::Abs(X), FMath::Abs(Y)) - In);
		if (Out > 0.0)
		{
			auto Peak = [&](double Px, double Py, double Hp, double R)
			{
				const double D = FMath::Sqrt(FMath::Square(X - Px) + FMath::Square(Y - Py)) / R;
				const double N = FMath::PerlinNoise2D(FVector2D(X, Y) / 26000.0) * 0.30 + FMath::PerlinNoise2D(FVector2D(X, Y) / 9000.0) * 0.12;
				return Hp * FMath::Max(0.0, 1.0 - FMath::Pow(D, 0.8) + N * FMath::Min(1.0, D * 2.0));
			};
			const double Hills = 14000.0 * FMath::Min(1.0, Out / 90000.0) * (1.0 + 0.7 * FMath::PerlinNoise2D(FVector2D(X, Y) / 60000.0));
			H += (float)(Hills + FMath::Max(Peak(450000.0, -38000.0, 100000.0, 130000.0), Peak(455000.0, 45000.0, 82000.0, 110000.0)));
		}
		return H;
	}));
	if (TActorIterator<ADirectionalLight> It(W); !It)
	{
		const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
		ADirectionalLight* L = W->SpawnActorDeferred<ADirectionalLight>(ADirectionalLight::StaticClass(), FTransform((-E.SunDir).Rotation()));
		L->SetMobility(EComponentMobility::Movable);
		UDirectionalLightComponent* DC = Cast<UDirectionalLightComponent>(L->GetLightComponent());
		DC->SetIntensity(9.f);
		DC->SetAtmosphereSunLight(true);
		L->FinishSpawning(FTransform((-E.SunDir).Rotation()));
		auto Add = [&](USceneComponent* S) { S->SetMobility(EComponentMobility::Movable); S->RegisterComponent(); Keep.Add(S); };
		Add(NewObject<USkyAtmosphereComponent>(this));
		UExponentialHeightFogComponent* Fog = NewObject<UExponentialHeightFogComponent>(this);
		Fog->FogDensity = 0.004f;
		Add(Fog);
		USkyLightComponent* SL = NewObject<USkyLightComponent>(this);
		SL->bRealTimeCapture = true;
		Add(SL);
	}
}

void ADinoFxTest::PlaceTracks(const FVector& P, float YawDeg, int32 K, bool)
{
	UDinoWorldFx* Fx = UDinoWorldFx::Get(this);
	struct FSpec { EDinoPrint Print; float Len, Depth, Stride, Side; };
	static const FSpec S[] = {
		{ EDinoPrint::Rex, 82, 16, 210, 32 }, { EDinoPrint::TrikeHind, 56, 11, 120, 45 }, { EDinoPrint::ParaHind, 48, 9, 130, 28 }, { EDinoPrint::Raptor, 21, 3.5f, 70, 11 },
		{ EDinoPrint::Galli, 27, 4.5f, 95, 12 }, { EDinoPrint::AnkyHind, 42, 9, 90, 48 }, { EDinoPrint::PachyHind, 26, 4.5f, 80, 13 }, { EDinoPrint::BootLeft, 31, 3.5f, 75, 11 } };
	const FSpec& Q = S[FMath::Clamp(K, 0, 7)];
	const FVector F = FRotator(0, YawDeg, 0).Vector(), Rt = FRotator(0, YawDeg + 90.f, 0).Vector();
	FRandomStream R(K + 3);
	for (int32 i = 0; i < 9; ++i)
	{
		FDinoTrack T;
		const float Side = i & 1 ? 1.f : -1.f;
		T.Print = Q.Print == EDinoPrint::BootLeft && (i & 1) ? EDinoPrint::BootRight : Q.Print;
		T.Pos = P + F * (i * Q.Stride + R.FRandRange(-6.f, 6.f)) + Rt * Side * Q.Side;
		T.YawDeg = YawDeg + Side * 6.f + R.FRandRange(-4.f, 4.f);
		T.LengthCm = Q.Len;
		T.DepthCm = Q.Depth;
		Fx->AddTrack(T);
		if (K == 1)
		{
			T.Print = EDinoPrint::TrikeFront;
			T.Pos += F * 52.0 - Rt * Side * 6.0;
			T.LengthCm = 38;
			Fx->AddTrack(T);
		}
	}
}

void ADinoFxTest::Fire(const FString& What, const FVector& P, const FVector& Fwd)
{
	UDinoWorldFx* Fx = UDinoWorldFx::Get(this);
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const float Water = Map.Water(P.X, P.Y), Ground = Map.Height(P.X, P.Y);
	const FVector G(P.X, P.Y, FMath::Max(Water, Ground));
	if (What == TEXT("Splash")) Fx->AddSplash(G, Fwd * SpeedCms, Size);
	else if (What == TEXT("Bullet")) Fx->AddImpact(G, FVector::UpVector, EDinoSurface::DeepWater, (Fwd - FVector(0, 0, 0.1)).GetSafeNormal());
	else if (What == TEXT("Impact")) Fx->AddImpact(FVector(P.X, P.Y, P.Z), (-Fwd + FVector(0, 0, Kind == (int32)EDinoSurface::Wood ? 0 : 2)).GetSafeNormal(), (EDinoSurface)Kind, Fwd);
	else if (What == TEXT("Dust")) Fx->AddDust(FVector(P.X, P.Y, Ground), (EDinoSurface)Kind, Size, Fwd * SpeedCms);
	else if (What == TEXT("Smoke")) Fx->AddMuzzleSmoke(P, Fwd);
	else if (What == TEXT("Blood")) Fx->AddBlood(P, Fwd * 260.0 + FVector(0, 0, 60), 7.f, 1, false);
	else if (What == TEXT("Thump")) Fx->AddGroundThump(P, 8.f);
}

void ADinoFxTest::TickLegs(float Dt, bool bWalk)
{
	UDinoWorldFx* Fx = UDinoWorldFx::Get(this);
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const FVector F = GetActorForwardVector(), Rt = GetActorRightVector();
	static const FVector2D Home[4] = { { 120, -48 }, { 120, 48 }, { -120, -52 }, { -120, 52 } };
	static const float Off[4] = { 0.0f, 0.5f, 0.25f, 0.75f };
	const float Stride = 150.f, Period = Stride / FMath::Max(SpeedCms, 1.f), Swing = 0.35f;
	if (!Legs.Num())
	{
		UStaticMesh* Cyl = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Dev/water/SM_TestLeg.SM_TestLeg"));
		for (int32 i = 0; i < 4; ++i)
		{
			UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
			C->SetMobility(EComponentMobility::Movable);
			C->SetStaticMesh(Cyl);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetUsingAbsoluteLocation(true);
			C->SetUsingAbsoluteRotation(true);
			C->SetupAttachment(RootComponent);
			C->RegisterComponent();
			Legs.Add(C);
			LastFoot.Add(FVector(0, 0, -1e9));
		}
	}
	const FVector Body = GetActorLocation() + (bWalk ? F * (Age * SpeedCms) : FVector::ZeroVector);
	for (int32 i = 0; i < 4; ++i)
	{
		const float Ph = bWalk ? FMath::Frac(Age / Period + Off[i]) : 0.5f;
		float X, Lift = 0.f;
		if (Ph < Swing) { const float S = Ph / Swing; X = FMath::Lerp(-0.5f, 0.5f, FMath::SmoothStep(0.f, 1.f, S)) * Stride; Lift = FMath::Sin(S * UE_PI) * 34.f; }
		else X = FMath::Lerp(0.5f, -0.5f, (Ph - Swing) / (1.f - Swing)) * Stride;
		if (!bWalk) X = 0.f;
		FVector P = Body + F * (Home[i].X + X * (1.f - Swing)) + Rt * Home[i].Y;
		P.Z = Map.Height(P.X, P.Y) + Lift;
		const FVector Vel = LastFoot[i].Z > -1e8 && Dt > 0.f ? (P - LastFoot[i]) / Dt : FVector::ZeroVector;
		LastFoot[i] = P;
		Legs[i]->SetWorldLocationAndRotation(P, FRotator(-X * 0.12f, GetActorRotation().Yaw, 0.f));
		const float L = Map.Water(P.X, P.Y);
		if (L > P.Z && L < P.Z + 150.f) Fx->AddWade(FVector(P.X, P.Y, L), Vel, i < 2 ? 17.f : 21.f);
	}
}

void ADinoFxTest::Tick(float Dt)
{
	Super::Tick(Dt);
	UDinoWorldFx* Fx = UDinoWorldFx::Get(this);
	if (!Fx) return;
	const FVector F = GetActorForwardVector(), Rt = GetActorRightVector(), P = GetActorLocation();
	Age += Dt;
	if (Mode == TEXT("Stage"))
	{
		if (!bPlaced) BuildStage();
		bPlaced = true;
		return;
	}
	if (Mode == TEXT("Legs")) { TickLegs(Dt, true); return; }
	if (Mode == TEXT("Stand"))
	{
		TickLegs(Dt, false);
		// The muzzle of a drinking animal touches the water in slow gulps.
		if (Age > Next) { Next = Age + 0.9f; const FVector M = P + F * 330.0; Fx->AddRipple(FVector(M.X, M.Y, FDinoWorldMap::Get().Water(M.X, M.Y)), 9.f, 0.7f); }
		return;
	}
	if (Mode == TEXT("Tracks"))
	{
		if (!bPlaced) PlaceTracks(P, GetActorRotation().Yaw, Kind, false);
		bPlaced = true;
		return;
	}
	if (Age < Next) return;
	Next += Every;
	++Count;
	if (Mode != TEXT("Row")) { Fire(Mode, P, F); return; }
	// Everything side by side, 2.2 m apart.
	static const TCHAR* All[] = { TEXT("Splash"), TEXT("Bullet"), TEXT("Dust"), TEXT("Impact"), TEXT("Smoke"), TEXT("Blood") };
	for (int32 i = 0; i < UE_ARRAY_COUNT(All); ++i) Fire(All[i], P + Rt * (i - 2.5) * 220.0 + FVector(0, 0, i > 2 ? 60 : 0), F);
	if (!bPlaced) for (int32 k = 0; k < 8; ++k) PlaceTracks(P + Rt * (k - 3.5) * 170.0 + F * 300.0, GetActorRotation().Yaw, k, false);
	bPlaced = true;
}
