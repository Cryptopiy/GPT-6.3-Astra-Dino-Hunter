// Particle pools: one mesh of quads per layer, five texels per particle in a data texture, motion in Shaders/DinoFx.ush.
#include "DinoFxImpl.h"
#include "DinoEnv.h"
#include "DinoWorldMap.h"
#include "Components/DecalComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"

namespace
{
	constexpr int32 PoolSize = 4096, PerRow = 256, Rows = PoolSize / PerRow, Texels = 5;

	// Palette of DF_Tint in DinoFx.ush.
	enum ETint { TintNone = 0, TintWater, TintDust, TintSoil, TintGravel, TintSnow, TintWood, TintSmoke, TintBlood, TintGrass };

	ETint TintOf(EDinoSurface S)
	{
		switch (S)
		{
		case EDinoSurface::Mud: case EDinoSurface::ForestFloor: case EDinoSurface::Moss: return TintSoil;
		case EDinoSurface::Grass: return TintGrass;
		case EDinoSurface::Gravel: case EDinoSurface::Rock: case EDinoSurface::Bone: return TintGravel;
		case EDinoSurface::Snow: case EDinoSurface::Ice: return TintSnow;
		case EDinoSurface::Wood: return TintWood;
		case EDinoSurface::Flesh: return TintBlood;
		case EDinoSurface::ShallowWater: case EDinoSurface::DeepWater: return TintWater;
		default: return TintDust;
		}
	}
}

const FDinoEnvState& FDinoFxImpl::Env() const { return UDinoEnvSubsystem::State(Owner); }
double FDinoFxImpl::Now() const { return World ? World->GetTimeSeconds() : 0.0; }

void FDinoFxImpl::PushWindow(const TCHAR* Name, const FVector2D& Origin, float Size) const
{
	if (UMaterialParameterCollectionInstance* I = Mpc && World ? World->GetParameterCollectionInstance(Mpc) : nullptr)
		I->SetVectorParameterValue(Name, FLinearColor((float)Origin.X, (float)Origin.Y, Size, 0.f));
}

void FDinoFxImpl::Begin(UWorld* W, TArray<TObjectPtr<UObject>>& Keep)
{
	World = W;
	auto Hold = [&](auto* O) { if (O) Keep.Add(O); return O; };
	Mpc = Hold(LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Materials/MPC_Dino.MPC_Dino"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	TrackRT = Hold(LoadObject<UTextureRenderTarget2D>(nullptr, TEXT("/Game/World/RT_Tracks.RT_Tracks"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	RippleRT = Hold(LoadObject<UTextureRenderTarget2D>(nullptr, TEXT("/Game/World/RT_Ripples.RT_Ripples"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	Atlas = Hold(LoadObject<UTexture2D>(nullptr, TEXT("/Game/FX/T_PrintAtlas.T_PrintAtlas"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	if (!TrackRT || !RippleRT || !Atlas) UE_LOG(LogDino, Error, TEXT("World marks: textures are missing (run Assets/water/import.json and Assets/fx/import.json)"));
	RippleState = FDinoGpu::NewRippleState();

	FActorSpawnParameters P;
	P.ObjectFlags |= RF_Transient;
	Holder = W->SpawnActor<AActor>(P);
	USceneComponent* Root = NewObject<USceneComponent>(Holder);
	Holder->SetRootComponent(Root);
	Root->RegisterComponent();

	UStaticMesh* Quads = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/FX/SM_FxQuads.SM_FxQuads"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	const TCHAR* Mats[] = { TEXT("M_FxSpray"), TEXT("M_FxPuff"), TEXT("M_FxDebris") };
	for (int32 i = 0; i < (int32)EDinoLayer::Count; ++i)
	{
		UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("/Game/FX/%s.%s"), Mats[i], Mats[i]), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!Quads || !M) { UE_LOG(LogDino, Error, TEXT("Particles: %s or SM_FxQuads is missing"), Mats[i]); continue; }
		FLayer& L = Layers[i];
		L.Pool.SetNum(PoolSize);
		L.Tex = Hold(UTexture2D::CreateTransient(PerRow * Texels, Rows, PF_A32B32G32R32F));
		L.Tex->SRGB = false;
		L.Tex->Filter = TF_Nearest;
		L.Tex->NeverStream = true;
		FTexture2DMipMap& Mip = L.Tex->GetPlatformData()->Mips[0];
		FMemory::Memcpy(Mip.BulkData.Lock(LOCK_READ_WRITE), L.Pool.GetData(), PoolSize * sizeof(FDinoParticle));
		Mip.BulkData.Unlock();
		L.Tex->UpdateResource();
		UMaterialInstanceDynamic* D = Hold(UMaterialInstanceDynamic::Create(M, Holder));
		D->SetTextureParameterValue(TEXT("Data"), L.Tex);
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Holder);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Quads);
		C->SetMaterial(0, D);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		C->SetCastShadow(false);
		C->SetReceivesDecals(false);
		C->bAffectDynamicIndirectLighting = false;
		C->bAffectDistanceFieldLighting = false;
		C->SetVisibleInRayTracing(false);
		C->bUseAsOccluder = false;
		C->SetTranslucentSortPriority(i == 0 ? 2 : 1);
		C->SetupAttachment(Root);
		C->RegisterComponent();
		L.Comp = C;
	}
	if (UStaticMesh* Few = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/FX/SM_FxAir.SM_FxAir"), nullptr, LOAD_NoWarn | LOAD_Quiet))
	{
		if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/FX/M_FxLeaves.M_FxLeaves"), nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Holder);
			C->SetMobility(EComponentMobility::Movable);
			C->SetStaticMesh(Few);
			C->SetMaterial(0, M);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetCastShadow(false);
			C->bAffectDynamicIndirectLighting = false;
			C->bAffectDistanceFieldLighting = false;
			C->SetVisibleInRayTracing(false);
			C->SetupAttachment(Root);
			C->RegisterComponent();
		}
	}
	if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/FX/M_BloodDecal.M_BloodDecal"), nullptr, LOAD_NoWarn | LOAD_Quiet))
	{
		for (int32 i = 0; i < 96; ++i)
		{
			UDecalComponent* C = NewObject<UDecalComponent>(Holder);
			C->SetDecalMaterial(M);
			C->SetFadeScreenSize(0.f);
			C->SetSortOrder(5);
			C->SetVisibility(false);
			C->SetupAttachment(Root);
			C->RegisterComponent();
			BloodDecals.Add({ C, -1, -1.0 });
		}
	}
}

void FDinoFxImpl::Tick(float Dt)
{
	if (!World) return;
	const FDinoView V = FDinoView::Of(World);
	if (V.bValid)
	{
		TickTracks(Dt, V);
		TickRipples(Dt, V);
		TickBloodDecals(Dt, V);
	}
	UploadParticles();
}

void FDinoFxImpl::Spawn(EDinoLayer Layer, FDinoParticle P)
{
	FLayer& L = Layers[(int32)Layer];
	if (!L.Pool.Num()) return;
	L.Pool[L.Next] = P;
	L.DirtyRows.Add(L.Next / PerRow);
	L.Next = (L.Next + 1) % PoolSize;
}

void FDinoFxImpl::UploadParticles()
{
	for (FLayer& L : Layers)
	{
		if (!L.DirtyRows.Num() || !L.Tex) continue;
		constexpr int32 Bytes = PerRow * sizeof(FDinoParticle);
		const int32 N = L.DirtyRows.Num();
		uint8* Data = (uint8*)FMemory::Malloc(Bytes * N);
		FUpdateTextureRegion2D* Reg = new FUpdateTextureRegion2D[N];
		int32 k = 0;
		for (int32 Row : L.DirtyRows)
		{
			FMemory::Memcpy(Data + k * Bytes, &L.Pool[Row * PerRow], Bytes);
			Reg[k] = FUpdateTextureRegion2D(0, Row, 0, k, PerRow * Texels, 1);
			++k;
		}
		L.DirtyRows.Reset();
		L.Tex->UpdateTextureRegions(0, N, Reg, Bytes, 16, Data, [](uint8* D, const FUpdateTextureRegion2D* Rg) { FMemory::Free(D); delete[] Rg; });
	}
}

void FDinoFxImpl::Splash(const FVector& Pos, const FVector& Vel, float Size)
{
	const float T = (float)Now();
	const FVector Flow3(FDinoWorldMap::Get().Flow(Pos.X, Pos.Y).X, FDinoWorldMap::Get().Flow(Pos.X, Pos.Y).Y, 0.f);
	const FVector Lean = FVector(Vel.X, Vel.Y, 0.0) * 0.45;
	const float Up = 90.f + 15.f * FMath::Sqrt(Size) + 0.45f * (float)FMath::Abs(Vel.Z) + 0.35f * (float)Lean.Size();
	Ripple(Pos, Size * 0.55f, FMath::Clamp(Size / 26.f, 0.5f, 1.8f), FMath::Clamp(Size / 55.f, 0.2f, 1.f), 0.6f);
	const int32 Drops = FMath::Clamp(FMath::RoundToInt(14 + Size * 1.3f), 14, 110);
	for (int32 i = 0; i < Drops; ++i)
	{
		const float A = R(0.f, UE_TWO_PI), E = FMath::Pow(Rng.FRand(), 1.6f);
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * Size * R(0.25f, 0.5f));
		Q.Vel = FVector3f(Flow3 + Lean * R(0.2f, 1.1f) + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * Up * R(0.15f, 0.65f) + FVector(0, 0, Up * (0.35f + 1.05f * E)));
		Q.Time = T + R(0.f, 0.05f);
		Q.FloorZ = (float)Pos.Z - 1.f;
		Q.Life = R(0.6f, 1.3f);
		Q.Size0 = Q.Size1 = R(0.3f, 1.1f) * (0.7f + Size * 0.012f) * (E > 0.8f ? 0.6f : 1.f);
		Q.Cell = 16.f + Rng.RandRange(0, 15);
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Drag = 0.4f;
		Spawn(EDinoLayer::Spray, Q);
	}
	// Curved sheets of water at the foot of the splash.
	const int32 Sheets = FMath::Clamp(FMath::RoundToInt(4 + Size * 0.12f), 4, 12);
	for (int32 i = 0; i < Sheets; ++i)
	{
		const float A = UE_TWO_PI * (i + Rng.FRand()) / Sheets;
		const FVector Dir(FMath::Cos(A), FMath::Sin(A), 0.0);
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos + Dir * Size * 0.35 + FVector(0, 0, Size * 0.12));
		Q.Vel = FVector3f(Flow3 + Lean * 0.6 + Dir * Up * 0.25 + FVector(0, 0, Up * R(0.4f, 0.8f)));
		Q.Time = T + R(0.f, 0.03f);
		Q.FloorZ = (float)Pos.Z - Size;
		Q.Life = R(0.35f, 0.6f);
		Q.Size0 = Size * R(0.18f, 0.28f);
		Q.Size1 = Size * R(0.5f, 0.85f);
		Q.Cell = (float)Rng.RandRange(0, 15);
		Q.Rot = R(-0.35f, 0.35f);
		Q.Alpha = R(0.55f, 0.9f);
		Q.Drag = 0.8f;
		Spawn(EDinoLayer::Spray, Q);
	}
	// Fine mist that hangs for a moment.
	if (Size > 18.f)
	{
		const FVector Wind = Env().WindVectorMS() * 100.0;
		for (int32 i = 0; i < FMath::Min(5, (int32)(Size / 16.f)); ++i)
		{
			FDinoParticle Q;
			Q.Pos = FVector3f(Pos + FVector(R(-0.4f, 0.4f) * Size, R(-0.4f, 0.4f) * Size, Size * 0.3f));
			Q.Vel = FVector3f(Lean * 0.5 + FVector(R(-20.f, 20.f), R(-20.f, 20.f), Up * R(0.3f, 0.6f)));
			Q.Time = T;
			Q.Life = R(0.7f, 1.3f);
			Q.Size0 = Size * 0.35f;
			Q.Size1 = Size * R(1.1f, 1.7f);
			Q.Gravity = 0.25f;
			Q.Drag = 2.2f;
			Q.Cell = (float)Rng.RandRange(0, 15) + 16.f;
			Q.Rot = R(0.f, UE_TWO_PI);
			Q.Alpha = 0.10f;
			Q.Tint = TintWater;
			Q.Wind = FVector2f((float)Wind.X, (float)Wind.Y);
			Spawn(EDinoLayer::Puff, Q);
		}
	}
}

void FDinoFxImpl::Dust(const FVector& Pos, EDinoSurface S, float Size, const FVector& Vel)
{
	const FDinoEnvState& E = Env();
	if (E.SnowCover > 0.4f && S != EDinoSurface::ShallowWater && S != EDinoSurface::DeepWater) S = EDinoSurface::Snow;
	if (S == EDinoSurface::ShallowWater || S == EDinoSurface::DeepWater) { Splash(Pos, Vel, Size); return; }
	const float T = (float)Now();
	const FVector Wind = E.WindVectorMS() * 70.0;
	const float Wet = FMath::Clamp(E.Wetness * 1.6f, 0.f, 1.f);
	const float Speed = (float)Vel.Size();
	float Dusty = 0.f, Clods = 0.f;
	switch (S)
	{
	case EDinoSurface::Gravel: Dusty = 0.75f; Clods = 0.8f; break;
	case EDinoSurface::Sand: Dusty = 1.f; Clods = 0.3f; break;
	case EDinoSurface::Grass: Dusty = 0.30f; Clods = 0.9f; break;
	case EDinoSurface::ForestFloor: Dusty = 0.28f; Clods = 1.f; break;
	case EDinoSurface::Mud: Dusty = 0.05f; Clods = 1.4f; break;
	case EDinoSurface::Snow: Dusty = 1.0f; Clods = 0.6f; break;
	case EDinoSurface::Rock: Dusty = 0.25f; Clods = 0.2f; break;
	default: Dusty = 0.1f; Clods = 0.6f; break;
	}
	if (S != EDinoSurface::Snow) Dusty *= 1.f - Wet;
	const int32 Puffs = FMath::RoundToInt(FMath::Clamp(3.f + Size * 0.10f, 3.f, 9.f) * FMath::Clamp(Dusty * 1.4f, 0.f, 1.f));
	for (int32 i = 0; i < Puffs; ++i)
	{
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos + FVector(R(-0.5f, 0.5f) * Size, R(-0.5f, 0.5f) * Size, R(0.05f, 0.25f) * Size));
		Q.Vel = FVector3f(Vel * R(0.05f, 0.30f) + FVector(R(-1.f, 1.f), R(-1.f, 1.f), R(0.2f, 0.9f)) * (20.f + Size * 0.9f));
		Q.Time = T + R(0.f, 0.06f);
		Q.Life = R(1.0f, 2.6f) * (S == EDinoSurface::Snow ? 0.6f : 1.f);
		Q.Size0 = Size * R(0.22f, 0.40f);
		Q.Size1 = Size * R(0.9f, 1.8f);
		Q.Gravity = S == EDinoSurface::Snow ? 0.12f : 0.012f;
		Q.Drag = R(2.0f, 3.2f);
		Q.Cell = (float)Rng.RandRange(0, 15);
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Spin = R(-0.25f, 0.25f);
		Q.Alpha = R(0.16f, 0.34f) * Dusty;
		Q.Tint = S == EDinoSurface::Snow ? TintSnow : S == EDinoSurface::Gravel || S == EDinoSurface::Rock ? TintGravel : TintDust;
		Q.Wind = FVector2f((float)Wind.X, (float)Wind.Y);
		Q.FloorZ = (float)Pos.Z;
		Spawn(EDinoLayer::Puff, Q);
	}
	const int32 Pieces = FMath::RoundToInt(FMath::Clamp(2.f + Size * 0.22f, 2.f, 16.f) * Clods * FMath::Clamp(0.4f + Speed / 400.f, 0.4f, 1.3f));
	for (int32 i = 0; i < Pieces; ++i)
	{
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos + FVector(R(-0.4f, 0.4f) * Size, R(-0.4f, 0.4f) * Size, 1.0));
		Q.Vel = FVector3f(Vel * R(0.1f, 0.45f) + Rng.VRandCone(FVector::UpVector, 1.0f) * R(80.f, 170.f + Size * 2.5f));
		Q.Time = T + R(0.f, 0.03f);
		Q.Life = R(2.5f, 5.f);
		Q.Size0 = Q.Size1 = R(0.5f, 1.9f) * FMath::Clamp(Size / 30.f, 0.5f, 1.6f);
		Q.Drag = 0.25f;
		Q.Cell = (float)(S == EDinoSurface::Gravel || S == EDinoSurface::Rock || S == EDinoSurface::Sand ? Rng.RandRange(12, 15) : S == EDinoSurface::Grass && Rng.FRand() < 0.5f ? Rng.RandRange(4, 7) : Rng.RandRange(0, 3));
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Spin = R(-14.f, 14.f);
		Q.Tint = S == EDinoSurface::Snow ? TintSnow : TintNone;
		Q.FloorZ = FDinoWorldMap::Get().IsLoaded() ? (float)Pos.Z + 0.3f : (float)Pos.Z;
		Spawn(EDinoLayer::Debris, Q);
	}
}

void FDinoFxImpl::Impact(const FVector& Pos, const FVector& NIn, EDinoSurface S, const FVector& Dir)
{
	const float T = (float)Now();
	const FVector N = NIn.GetSafeNormal(1e-4, FVector::UpVector);
	const FVector Wind = Env().WindVectorMS() * 80.0;
	if (S == EDinoSurface::ShallowWater || S == EDinoSurface::DeepWater)
	{
		// A narrow column with a small crown (References/fx/bullet_water.png).
		Ripple(Pos, 9.f, 2.6f, 0.9f, 0.7f);
		const FVector Up = (FVector::UpVector + Dir * 0.10).GetSafeNormal();
		for (int32 i = 0; i < 90; ++i)
		{
			const float E = Rng.FRand();
			FDinoParticle Q;
			Q.Pos = FVector3f(Pos + FVector(R(-3.f, 3.f), R(-3.f, 3.f), 0.0));
			Q.Vel = FVector3f(Cone(Up, FMath::Lerp(16.f, 4.f, E)) * FMath::Lerp(140.f, 520.f, E * E));
			Q.Time = T + R(0.f, 0.07f);
			Q.FloorZ = (float)Pos.Z - 1.f;
			Q.Life = R(0.8f, 1.5f);
			Q.Size0 = Q.Size1 = R(0.5f, 1.5f);
			Q.Cell = 16.f + Rng.RandRange(0, 15);
			Q.Rot = R(0.f, UE_TWO_PI);
			Q.Drag = 0.5f;
			Spawn(EDinoLayer::Spray, Q);
		}
		for (int32 i = 0; i < 7; ++i)
		{
			FDinoParticle Q;
			Q.Pos = FVector3f(Pos + FVector(R(-3.f, 3.f), R(-3.f, 3.f), 6.0 + i * 5.0));
			Q.Vel = FVector3f(Up * (120.f + i * 48.f));
			Q.Time = T;
			Q.FloorZ = (float)Pos.Z - 30.f;
			Q.Life = R(0.45f, 0.75f);
			Q.Size0 = R(5.f, 8.f);
			Q.Size1 = R(16.f, 26.f);
			Q.Cell = (float)(i < 3 ? Rng.RandRange(4, 7) : Rng.RandRange(8, 11));
			Q.Rot = R(-0.1f, 0.1f);
			Q.Alpha = 0.95f;
			Q.Drag = 0.6f;
			Spawn(EDinoLayer::Spray, Q);
		}
		for (int32 i = 0; i < 4; ++i)
		{
			FDinoParticle Q;
			Q.Pos = FVector3f(Pos + FVector(0, 0, 25.0 + 22.0 * i));
			Q.Vel = FVector3f(FVector(R(-15.f, 15.f), R(-15.f, 15.f), 40.0));
			Q.Time = T + 0.12f;
			Q.Life = R(1.2f, 2.2f);
			Q.Size0 = 10.f;
			Q.Size1 = R(35.f, 60.f);
			Q.Gravity = 0.05f;
			Q.Drag = 2.f;
			Q.Cell = 16.f + Rng.RandRange(0, 15);
			Q.Rot = R(0.f, UE_TWO_PI);
			Q.Alpha = 0.13f;
			Q.Tint = TintWater;
			Q.Wind = FVector2f((float)Wind.X, (float)Wind.Y);
			Spawn(EDinoLayer::Puff, Q);
		}
		return;
	}
	if (S == EDinoSurface::Flesh) { BloodAirborne(Pos, N * 220.0 - Dir * 60.0, 7.f); return; }
	const ETint Tint = TintOf(S);
	const bool bHard = S == EDinoSurface::Rock || S == EDinoSurface::Gravel || S == EDinoSurface::Wood || S == EDinoSurface::Ice || S == EDinoSurface::Bone;
	const float Wet = Env().Wetness;
	const FVector Out = (N + FVector::UpVector * 0.25).GetSafeNormal();
	for (int32 i = 0; i < 9; ++i)
	{
		const float E = (float)i / 8.f;
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos + Out * 2.0);
		Q.Vel = FVector3f(Cone(Out, 30.f) * FMath::Lerp(60.f, bHard ? 420.f : 340.f, E));
		Q.Time = T;
		Q.Life = R(0.7f, 1.9f);
		Q.Size0 = R(2.f, 5.f);
		Q.Size1 = R(16.f, 38.f);
		Q.Gravity = 0.02f;
		Q.Drag = R(4.f, 6.5f);
		Q.Cell = (float)Rng.RandRange(0, 15);
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Spin = R(-0.4f, 0.4f);
		Q.Alpha = R(0.25f, 0.5f) * (S == EDinoSurface::Wood ? 0.5f : 1.f) * (1.f - 0.6f * Wet);
		Q.Tint = Tint == TintGrass ? TintSoil : Tint;
		Q.Wind = FVector2f((float)Wind.X, (float)Wind.Y);
		Q.FloorZ = (float)Pos.Z - 60.f;
		Spawn(EDinoLayer::Puff, Q);
	}
	const int32 Row = S == EDinoSurface::Wood ? 8 : bHard ? 12 : 0;
	const float Floor = FDinoWorldMap::Get().HeightRaw.Num() ? FDinoWorldMap::Get().Height(Pos.X + Out.X * 60.0, Pos.Y + Out.Y * 60.0) + 0.4f : (float)Pos.Z - 200.f;
	for (int32 i = 0; i < 26; ++i)
	{
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos + Out * 1.5);
		Q.Vel = FVector3f(Cone(Out, 48.f) * R(120.f, bHard ? 620.f : 430.f));
		Q.Time = T;
		Q.Life = R(2.f, 4.5f);
		Q.Size0 = Q.Size1 = S == EDinoSurface::Wood ? R(0.8f, 3.0f) : R(0.3f, 1.5f);
		Q.Drag = 0.5f;
		Q.Cell = (float)((S == EDinoSurface::Grass && i % 3 == 0 ? 4 : Row) + Rng.RandRange(0, 3));
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Spin = R(-22.f, 22.f);
		Q.Tint = Tint == TintSnow ? TintSnow : TintNone;
		Q.FloorZ = Floor;
		Spawn(EDinoLayer::Debris, Q);
	}
}

void FDinoFxImpl::BloodAirborne(const FVector& Pos, const FVector& Vel, float Size)
{
	const float T = (float)Now();
	const FVector Wind = Env().WindVectorMS() * 80.0;
	for (int32 i = 0; i < 5; ++i)
	{
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos);
		Q.Vel = FVector3f(Cone(Vel, 28.f) * Vel.Size() * R(0.2f, 0.7f));
		Q.Time = T;
		Q.Life = R(0.35f, 0.8f);
		Q.Size0 = Size * R(0.3f, 0.6f);
		Q.Size1 = Size * R(1.6f, 3.4f);
		Q.Gravity = 0.15f;
		Q.Drag = 4.5f;
		Q.Cell = (float)Rng.RandRange(0, 15);
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Alpha = R(0.18f, 0.36f);
		Q.Tint = TintBlood;
		Q.Wind = FVector2f((float)Wind.X, (float)Wind.Y);
		Spawn(EDinoLayer::Puff, Q);
	}
	const float Floor = FDinoWorldMap::Get().HeightRaw.Num() ? FDinoWorldMap::Get().Height(Pos.X, Pos.Y) : -1.e6f;
	for (int32 i = 0; i < 12; ++i)
	{
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos);
		Q.Vel = FVector3f(Cone(Vel, 30.f) * Vel.Size() * R(0.4f, 1.2f));
		Q.Time = T;
		Q.Life = 1.4f;
		Q.Size0 = Q.Size1 = R(0.25f, 0.8f);
		Q.Cell = 16.f + Rng.RandRange(0, 15);
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Tint = TintBlood;
		Q.FloorZ = Floor;
		Spawn(EDinoLayer::Spray, Q);
	}
}

void FDinoFxImpl::Smoke(const FVector& Pos, const FVector& Dir)
{
	const float T = (float)Now();
	const FVector Wind = Env().WindVectorMS() * 90.0;
	for (int32 i = 0; i < 16; ++i)
	{
		const float E = (float)i / 15.f;
		FDinoParticle Q;
		Q.Pos = FVector3f(Pos + Dir * (4.0 + 26.0 * E));
		Q.Vel = FVector3f(Cone(Dir, 13.f) * FMath::Lerp(40.f, 620.f, E) + FVector(0, 0, 14));
		Q.Time = T + E * 0.012f;
		Q.Life = R(1.4f, 3.4f);
		Q.Size0 = R(1.5f, 4.f);
		Q.Size1 = R(26.f, 60.f);
		Q.Gravity = -0.012f;
		Q.Drag = R(4.f, 6.f);
		Q.Cell = 16.f + Rng.RandRange(0, 15);
		Q.Rot = R(0.f, UE_TWO_PI);
		Q.Spin = R(-0.3f, 0.3f);
		Q.Alpha = R(0.10f, 0.22f);
		Q.Tint = TintSmoke;
		Q.Wind = FVector2f((float)Wind.X, (float)Wind.Y);
		Spawn(EDinoLayer::Puff, Q);
	}
}
