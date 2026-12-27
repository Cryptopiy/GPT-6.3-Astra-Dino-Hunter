#include "DinoForestBench.h"
#include "DinoTrees.h"
#include "DinoTypes.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"

ADinoForestBench::ADinoForestBench()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ADinoForestBench::Tick(float Dt)
{
	// Not in BeginPlay: -Shots writes the properties after the actor has been spawned.
	Super::Tick(Dt);
	SetActorTickEnabled(false);
	Build();
}

void ADinoForestBench::Build()
{
	const FTransform Start = GetActorTransform();
	SetActorTransform(FTransform::Identity);
	TArray<FString> Names, Nums, OccNames;
	Meshes.ParseIntoArray(Names, TEXT(","));
	Weights.ParseIntoArray(Nums, TEXT(","));
	Occluders.ParseIntoArray(OccNames, TEXT(","));
	TArray<UObject*> M;
	TArray<UStaticMesh*> Occ;
	TArray<float> Cum;
	float Sum = 0.f;
	for (int32 i = 0; i < Names.Num(); ++i)
	{
		UObject* O = LoadObject<UObject>(nullptr, *Names[i]);
		if (!O) { UE_LOG(LogDino, Error, TEXT("Bench: no mesh %s"), *Names[i]); continue; }
		M.Add(O);
		Occ.Add(OccNames.IsValidIndex(i) ? LoadObject<UStaticMesh>(nullptr, *OccNames[i]) : nullptr);
		Cum.Add(Sum += Nums.IsValidIndex(i) ? FCString::Atof(*Nums[i]) : 1.f);
	}

	FRandomStream R(12345);
	const float Cell = 100.f * FMath::Sqrt(10000.f / FMath::Max(1.f, PerHa));
	const int32 Side = FMath::CeilToInt32(FMath::Sqrt((float)Count));
	TMap<FIntVector, FDinoTreeTile> Tiles;
	int32 Made = 0;
	for (int32 y = 0; y < Side && M.Num(); ++y)
	{
		for (int32 x = 0; x < Side && Made < Count; ++x)
		{
			FVector P((x - Side * 0.5f + R.FRandRange(0.08f, 0.92f)) * Cell, (y - Side * 0.5f + R.FRandRange(0.08f, 0.92f)) * Cell, 0.f);
			const float Pick = R.FRand() * Sum, Scale = R.FRandRange(ScaleMin, ScaleMax), A = R.FRand(), B = R.FRand();
			float Yaw = R.FRand() * 360.f;
			if (Count == 1) { P = Start.GetLocation(); Yaw = Start.Rotator().Yaw; }     // one tree for a portrait: exactly where it was spawned
			else if (P.Size2D() < ClearM * 100.f) continue;
			int32 k = 0;
			while (k + 1 < M.Num() && Pick > Cum[k]) ++k;
			FDinoTreeTile& T = Tiles.FindOrAdd(FIntVector(FMath::FloorToInt32(P.X / (TileM * 100.f)), FMath::FloorToInt32(P.Y / (TileM * 100.f)), k));
			T.Mesh = M[k];
			T.Occluder = Occ[k];
			T.FloatsPerTree = 2;
			T.Trees.Add(FTransform(FRotator(0.f, Yaw, 0.f), P, FVector(Scale)));
			T.Custom.Append({ A, B });
			++Made;
		}
	}
	for (const auto& T : Tiles) DinoTrees::AddTile(this, T.Value);
	UE_LOG(LogDino, Display, TEXT("Bench: %d trees in %d components, side %.0f m"), Made, Tiles.Num(), Side * Cell * 0.01f);
	if (!bLight) return;

	auto Add = [this]<typename T>(T* C) { C->SetMobility(EComponentMobility::Movable); C->SetupAttachment(RootComponent); return C; };
	UDirectionalLightComponent* Sun = Add(NewObject<UDirectionalLightComponent>(this));
	Sun->SetRelativeRotation(FRotator(SunPitch, SunYaw, 0.f));
	Sun->Intensity = 110000.f;
	Sun->bAtmosphereSunLight = true;
	Sun->bUseRayTracedDistanceFieldShadows = false;
	Sun->RegisterComponent();
	Add(NewObject<USkyAtmosphereComponent>(this))->RegisterComponent();
	USkyLightComponent* Sky = Add(NewObject<USkyLightComponent>(this));
	Sky->bRealTimeCapture = true;
	Sky->RegisterComponent();
	UExponentialHeightFogComponent* F = Add(NewObject<UExponentialHeightFogComponent>(this));
	F->FogDensity = Fog;
	F->FogHeightFalloff = 0.08f;
	F->bEnableVolumetricFog = true;
	F->VolumetricFogDistance = 12000.f;
	F->VolumetricFogScatteringDistribution = 0.7f;
	F->RegisterComponent();
	UPostProcessComponent* PP = NewObject<UPostProcessComponent>(this);
	PP->bUnbound = true;
	FPostProcessSettings& S = PP->Settings;
	S.bOverride_AutoExposureMinBrightness = S.bOverride_AutoExposureMaxBrightness = true;
	S.AutoExposureMinBrightness = S.AutoExposureMaxBrightness = Ev;
	S.bOverride_BloomIntensity = S.bOverride_VignetteIntensity = true;
	S.BloomIntensity = 0.25f;
	S.VignetteIntensity = 0.f;
	PP->SetupAttachment(RootComponent);
	PP->RegisterComponent();
	UStaticMeshComponent* G = NewObject<UStaticMeshComponent>(this);
	G->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")));
	G->SetWorldScale3D(FVector(4000.f));
	G->RegisterComponent();
	if (UMaterialInstanceDynamic* D = G->CreateDynamicMaterialInstance(0)) D->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.05f, 0.042f, 0.026f));
}
