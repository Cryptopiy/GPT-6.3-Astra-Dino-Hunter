#include "Water/DinoWaterFx.h"
#include "Water/DinoWater.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Core/DinoRandom.h"

static constexpr int32 MaxParticles = 3500;

ADinoWaterFx::ADinoWaterFx()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	auto Make = [this](const TCHAR* Name)
	{
		UInstancedStaticMeshComponent* C = CreateDefaultSubobject<UInstancedStaticMeshComponent>(Name);
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDistanceFieldLighting = false;
		C->bAffectDynamicIndirectLighting = false;
		C->bVisibleInRayTracing = false;
		C->NumCustomDataFloats = 4;
		C->SetHasPerInstancePrevTransforms(true);
		C->bNeverDistanceCull = true;
		return C;
	};
	DropMesh = Make(TEXT("Drops"));
	SheetMesh = Make(TEXT("Sheets"));
	Patch = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("NearSheet"));
	Patch->SetupAttachment(RootComponent);
	Patch->SetMobility(EComponentMobility::Movable);
	Patch->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Patch->SetCastShadow(false);
	Patch->bAffectDistanceFieldLighting = false; Patch->bAffectDynamicIndirectLighting = false; Patch->bVisibleInRayTracing = false;
	Patch->SetVisibility(false);
	R = FRandomStream(4711);
}

bool ADinoWaterFx::SetPatch(bool bOn, const FVector& At)
{
	if (bOn && !Patch->GetStaticMesh())
	{
		UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Water/SM_WaterNear.SM_WaterNear"), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (M) Patch->SetStaticMesh(M);
	}
	bOn &= Patch->GetStaticMesh() != nullptr;
	if (bOn && !Patch->GetComponentLocation().Equals(At, 0.5)) Patch->SetWorldLocation(At, false, nullptr, ETeleportType::TeleportPhysics);
	if (Patch->IsVisible() != bOn) Patch->SetVisibility(bOn);
	return bOn;
}

void ADinoWaterFx::Drops(const FVector& At, float Spread, const FVector& Velocity, float Jitter, int32 Count, float SizeMin, float SizeMax)
{
	for (int32 i = 0; i < Count && P.Num() < MaxParticles; ++i)
	{
		FParticle Q;
		const float A = R.FRand() * 2 * PI, L = FMath::Sqrt(R.FRand()) * Spread;
		Q.Pos = At + FVector(FMath::Cos(A) * L, FMath::Sin(A) * L, 0);
		Q.Vel = Velocity * R.FRandRange(0.45f, 1.1f) + R.VRand() * Jitter * R.FRand();
		Q.Vel.Z = FMath::Abs(Q.Vel.Z);
		Q.Age = 0; Q.Life = 3.f; Q.Grow = 0;
		Q.Size = FMath::Lerp(SizeMin, SizeMax, FMath::Pow(R.FRand(), 3.f));
		Q.Drag = 0.35f / Q.Size;
		Q.Spin = R.FRandRange(-6.f, 6.f); Q.Angle = R.FRand() * 6.28f;
		Q.Floor = At.Z - 1.f; Q.Kind = Drop; Q.Frame = uint8(R.RandRange(0, 15));
		P.Add(Q);
	}
}

void ADinoWaterFx::Burst(const FVector& At, float Radius, float Speed, const FVector& Direction)
{
	const float S = FMath::Clamp(Speed / 100.f, 0.f, 9.f);               // m/s
	const float Rm = FMath::Clamp(Radius, 3.f, 90.f);
	if (S < 0.25f) return;
	const FVector Dir = Direction.GetSafeNormal2D();
	const float E0 = S * FMath::Sqrt(Rm / 20.f), E = E0 * (1.f + 1.1f * FMath::SmoothStep(11.f, 22.f, Rm) * (1.f - FMath::SmoothStep(5.f, 9.f, E0))); // the foot of a tonne of animal throws up a crown even at a walk
	const int32 NDir = FMath::Clamp(FMath::RoundToInt32(5 + E * 5), 4, 26);
	for (int32 i = 0; i < NDir; ++i)
	{
		const float A = (i + R.FRand()) / NDir * 2 * PI;
		const FVector O(FMath::Cos(A), FMath::Sin(A), 0);
		const float Front = 0.55f + 0.45f * FVector::DotProduct(O, Dir);
		const FVector At2 = At + O * Rm * 0.9f;
		const FVector V = (O * R.FRandRange(35.f, 75.f) + FVector(0, 0, R.FRandRange(60.f, 135.f))) * FMath::Sqrt(E) * (0.5f + 0.7f * Front) + Dir * Speed * 0.35f * Front;
		Drops(At2, Rm * 0.3f, V, 45.f * FMath::Sqrt(E), FMath::Clamp(FMath::RoundToInt32(3 + E * 3.0f * Front), 2, 22), 0.35f, 1.3f + 0.25f * E);
		if (P.Num() < MaxParticles && E > 0.7f && R.FRand() < 0.55f * Front + 0.15f)
		{
			FParticle Q; Q.Kind = Sheet; Q.Frame = uint8(R.RandRange(0, 11));
			Q.Pos = At2; Q.Vel = V * 0.62f; Q.Age = 0; Q.Life = R.FRandRange(0.28f, 0.5f) * FMath::Sqrt(FMath::Max(E, 1.f));
			Q.Size = Rm * R.FRandRange(0.8f, 1.4f) * FMath::Clamp(0.5f + 0.25f * E, 0.5f, 1.5f); Q.Grow = 1.7f; Q.Drag = 1.2f; Q.Spin = R.FRandRange(-0.6f, 0.6f); Q.Angle = R.FRandRange(-0.35f, 0.35f);
			Q.Floor = At.Z - Q.Size; P.Add(Q);
		}
	}
	for (int32 i = 0; i < FMath::Clamp(int32(E * 1.6f), 0, 8) && P.Num() < MaxParticles; ++i)
	{
		FParticle Q; Q.Kind = Mist; Q.Frame = uint8(12 + R.RandRange(0, 3));
		Q.Pos = At + FVector(R.FRandRange(-1.f, 1.f), R.FRandRange(-1.f, 1.f), 0.3f) * Rm; Q.Vel = FVector(R.FRandRange(-30.f, 30.f), R.FRandRange(-30.f, 30.f), R.FRandRange(50.f, 110.f)) + Dir * Speed * 0.2f;
		Q.Age = 0; Q.Life = R.FRandRange(0.5f, 1.1f); Q.Size = Rm * R.FRandRange(1.0f, 1.8f); Q.Grow = 1.6f; Q.Drag = 2.5f; Q.Spin = R.FRandRange(-0.5f, 0.5f); Q.Angle = R.FRand() * 6.28f; Q.Floor = At.Z - Q.Size * 0.6f;
		P.Add(Q);
	}
}

void ADinoWaterFx::Spray(const FVector& At, float Radius, const FVector& V, float Dt)
{
	const float S = V.Size2D() / 100.f;
	if (S < 0.7f) return;
	const float Rate = FMath::Square(S - 0.5f) * Radius * 2.6f;           // drops per second
	float N = Rate * Dt; int32 C = int32(N); if (R.FRand() < N - C) ++C;
	const FVector D = V.GetSafeNormal2D(), Side(-D.Y, D.X, 0);
	for (int32 i = 0; i < FMath::Min(C, 40); ++i)
	{
		const float A = R.FRandRange(-1.3f, 1.3f);
		const FVector O = D * FMath::Cos(A) + Side * FMath::Sin(A);
		Drops(At + O * Radius, Radius * 0.15f, O * S * 45.f + V * 0.45f + FVector(0, 0, 45.f + 55.f * S * R.FRand()), 25.f, 1, 0.3f, 1.2f);
	}
	const float NS = FMath::Square(S - 0.6f) * 5.f * Dt;
	if (R.FRand() < NS && P.Num() < MaxParticles)
	{
		const float A = R.FRandRange(-0.9f, 0.9f);
		const FVector O = D * FMath::Cos(A) + Side * FMath::Sin(A);
		FParticle Q; Q.Kind = Sheet; Q.Frame = uint8(R.RandRange(0, 11)); Q.Pos = At + O * Radius; Q.Vel = O * S * 40.f + V * 0.5f + FVector(0, 0, 40.f + 40.f * S);
		Q.Age = 0; Q.Life = R.FRandRange(0.25f, 0.45f); Q.Size = Radius * R.FRandRange(0.7f, 1.2f); Q.Grow = 1.8f; Q.Drag = 1.2f; Q.Spin = R.FRandRange(-0.6f, 0.6f); Q.Angle = R.FRandRange(-0.4f, 0.4f); Q.Floor = At.Z - Q.Size;
		P.Add(Q);
	}
}

void ADinoWaterFx::Advance(UDinoWaterSubsystem& Water, float Dt, const FVector& Eye)
{
	if (!bAssets)
	{
		bAssets = true;
		UStaticMesh* Quad = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Water/SM_FxQuad.SM_FxQuad"), nullptr, LOAD_NoWarn | LOAD_Quiet);
		DropMesh->SetStaticMesh(Quad); SheetMesh->SetStaticMesh(Quad);
		if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Water/M_WaterDrop.M_WaterDrop"), nullptr, LOAD_NoWarn | LOAD_Quiet)) DropMesh->SetMaterial(0, M);
		if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Water/M_WaterSpray.M_WaterSpray"), nullptr, LOAD_NoWarn | LOAD_Quiet)) SheetMesh->SetMaterial(0, M);
	}
	for (int32 i = P.Num() - 1; i >= 0; --i)
	{
		FParticle& Q = P[i];
		Q.Age += Dt;
		const float Sp = Q.Vel.Size() / 100.f;
		Q.Vel *= FMath::Exp(-Dt * Q.Drag * (Q.Kind == Drop ? 0.35f * Sp : 1.f));
		Q.Vel.Z -= (Q.Kind == Mist ? 220.f : 981.f) * Dt;
		Q.Pos += Q.Vel * Dt;
		Q.Angle += Q.Spin * Dt;
		bool bDead = Q.Age > Q.Life;
		if (Q.Pos.Z < Q.Floor)
		{
			if (Q.Kind == Drop && Q.Size > 0.55f && R.FRand() < 0.35f) Water.AddImpulse(FVector(Q.Pos.X, Q.Pos.Y, Q.Floor), 6.f, -FMath::Min(Q.Size, 2.f) * 0.8f);
			bDead = true;
		}
		if (bDead) P.RemoveAtSwap(i, EAllowShrinking::No);
	}
	Fill(DropMesh, true, Eye, Dt);
	Fill(SheetMesh, false, Eye, Dt);
}

void ADinoWaterFx::Fill(UInstancedStaticMeshComponent* C, bool bDrops, const FVector& Eye, float Dt)
{
	TArray<FTransform> T, Tp; TArray<float> D;
	for (const FParticle& Q : P)
	{
		if ((Q.Kind == Drop) != bDrops) continue;
		const FVector F = (Eye - Q.Pos).GetSafeNormal();                  // quad normal +Z looks at the camera
		FVector Up; float L = Q.Size, W = Q.Size;
		if (bDrops)
		{
			const FVector Vp = Q.Vel - F * FVector::DotProduct(Q.Vel, F);
			const float Smear = Vp.Size() * 0.007f;                        // 1/140 s of exposure
			Up = Smear > Q.Size * 0.4f ? Vp.GetSafeNormal() : FVector(0, 0, 1);
			L = Q.Size + Smear;
		}
		else
		{
			const float G = Q.Size * (1.f + Q.Grow * FMath::Pow(Q.Age / Q.Life, 0.7f));
			L = W = G; Up = FVector(0, 0, 1);
		}
		FVector X = FVector::CrossProduct(Up, F).GetSafeNormal();
		if (X.IsNearlyZero()) X = FVector(1, 0, 0);
		Up = FVector::CrossProduct(F, X);
		if (!bDrops) { const float S = FMath::Sin(Q.Angle), K = FMath::Cos(Q.Angle); const FVector X2 = X * K + Up * S; Up = Up * K - X * S; X = X2; }
		const FMatrix M(FPlane(X * W / 100.f, 0), FPlane(-Up * L / 100.f, 0), FPlane(FVector::CrossProduct(X, -Up) / 100.f, 0), FPlane(Q.Pos, 1));
		FTransform A(M); T.Add(A);
		A.SetTranslation(Q.Pos - Q.Vel * Dt); Tp.Add(A);
		D.Append({ float(Q.Frame), Q.Age / Q.Life, Q.Angle, float(Q.Kind) });
	}
	if (T.Num() == 0) { if (C->GetInstanceCount()) C->ClearInstances(); return; }
	const int32 Have = C->GetInstanceCount();
	if (Have > T.Num()) { TArray<int32> Kill; for (int32 i = Have - 1; i >= T.Num(); --i) Kill.Add(i); C->RemoveInstances(Kill, true); }
	else if (Have < T.Num()) { TArray<FTransform> Add; for (int32 i = Have; i < T.Num(); ++i) Add.Add(T[i]); C->AddInstances(Add, false, true); }
	C->BatchUpdateInstancesTransforms(0, T, Tp, true, false, true);
	C->SetCustomData(0, T.Num() - 1, D, false);
	C->MarkRenderInstancesDirty();
}
