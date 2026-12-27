#include "Fx/DinoFxActor.h"
#include "Fx/DinoFxSprites.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "UObject/ConstructorHelpers.h"

static const TCHAR* GPieceNames[] = { TEXT("Clod"), TEXT("Pebble"), TEXT("Snow"), TEXT("Splinter"), TEXT("Bark"), TEXT("Leaf"), TEXT("Needle"), TEXT("Grass"), TEXT("Twig"), TEXT("Drop"), TEXT("Blood"), TEXT("Fly") };
static const int32 GPieceCap[] = { 420, 160, 260, 220, 120, 200, 420, 260, 90, 420, 200, 90 };

ADinoFxActor::ADinoFxActor()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Sprites = CreateDefaultSubobject<UDinoSpriteComponent>(TEXT("Sprites")); Sprites->SetupAttachment(RootComponent);
	for (int32 i = 0; i < int32(EDinoDebris::Count); ++i)
	{
		UInstancedStaticMeshComponent* C = CreateDefaultSubobject<UInstancedStaticMeshComponent>(*FString::Printf(TEXT("Piece_%s"), GPieceNames[i]));
		C->SetupAttachment(RootComponent); C->SetCollisionEnabled(ECollisionEnabled::NoCollision); C->SetGenerateOverlapEvents(false);
		C->NumCustomDataFloats = 4; C->bReceivesDecals = false; C->SetCanEverAffectNavigation(false); C->bAffectDistanceFieldLighting = false; C->bAffectDynamicIndirectLighting = false;
		C->SetCastShadow(i <= int32(EDinoDebris::Leaf));
		C->SetMobility(EComponentMobility::Movable);
		Meshes.Add(C);
	}
}

void ADinoFxActor::Setup()
{
	if (bReady) return;
	bReady = true;
	Sprites->Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fx/Sprites/M_FxSprite.M_FxSprite"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	Sprites->MarkRenderStateDirty();
	for (int32 i = 0; i < Meshes.Num(); ++i)
	{
		const FString N = FString::Printf(TEXT("/Game/Fx/Debris/SM_Fx_%s.SM_Fx_%s"), GPieceNames[i], GPieceNames[i]);
		Meshes[i]->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *N, nullptr, LOAD_NoWarn | LOAD_Quiet));
	}
}

void ADinoFxActor::AddPiece(EDinoDebris Type, const FDinoPiece& In, const FLinearColor& Tint, float Cell)
{
	const int32 T = int32(Type); FPool& Pool = Pools[T];
	UInstancedStaticMeshComponent* C = Meshes[T];
	int32 Slot = INDEX_NONE;
	if (Pool.Items.Num() < GPieceCap[T])
	{
		for (int32 i = 0; i < FMath::Min(Pool.Items.Num(), 24); ++i) { const int32 k = (Pool.Next + i) % Pool.Items.Num(); if (!Pool.Items[k].bLive) { Slot = k; break; } }
		if (Slot == INDEX_NONE) { Slot = Pool.Items.AddDefaulted(); C->AddInstance(FTransform(FQuat::Identity, In.P, FVector(1e-4)), true); }
	}
	else Slot = Pool.Next % Pool.Items.Num();
	Pool.Next = Slot + 1;
	if (!Pool.Items[Slot].bLive) ++Pool.Live;
	Pool.Items[Slot] = In; Pool.Items[Slot].bLive = true; Pool.bDirty = true;
	const float D[4] = { Tint.R, Tint.G, Tint.B, Cell };
	C->SetCustomData(Slot, MakeArrayView(D, 4), false);
	// teleport, so that the first frame does not streak from the old place
	C->UpdateInstanceTransform(Slot, FTransform(FQuat(In.Q), In.P, FVector(In.Size * 0.1)), true, false, true);
}

void ADinoFxActor::Simulate(float Dt, const FVector& Wind, FRandomStream& R)
{
	SimulateFlies(Dt, Wind, R);
	TArray<FTransform> X;
	for (int32 T = 0; T < int32(EDinoDebris::Fly); ++T)
	{
		FPool& Pool = Pools[T];
		if (!Pool.Live && !Pool.bDirty) continue;
		Pool.bDirty = Pool.Live > 0;
		X.SetNumUninitialized(Pool.Items.Num());
		const bool bDrop = T == int32(EDinoDebris::Drop) || T == int32(EDinoDebris::Blood);
		for (int32 i = 0; i < Pool.Items.Num(); ++i)
		{
			FDinoPiece& P = Pool.Items[i];
			if (!P.bLive) { X[i] = FTransform(FQuat::Identity, P.P, FVector(1e-4)); continue; }
			P.Age += Dt;
			if (P.Age >= P.Life) { P.bLive = false; --Pool.Live; X[i] = FTransform(FQuat::Identity, P.P, FVector(1e-4)); continue; }
			FVector S(P.Size * 0.1);
			if (!P.bRest)
			{
				const int32 Steps = FMath::Clamp(FMath::CeilToInt(Dt / 0.017f), 1, 6); const float h = Dt / Steps;
				for (int32 s = 0; s < Steps && !P.bRest; ++s)
				{
					FVector3f W(Wind);
					if (P.Flutter > 0.f)
					{   // thin things slide from side to side
						const float A = P.Age * (5.f + 3.f * P.Seed) + P.Seed * 40.f;
						W += FVector3f(FMath::Sin(A), FMath::Cos(A * 0.83f + P.Seed * 9.f), 0.35f * FMath::Sin(A * 2.f)) * P.Flutter;
					}
					P.V += (W - P.V) * (1.f - FMath::Exp(-P.Drag * h)); P.V.Z -= 981.f * h;
					P.P += FVector(P.V) * h;
					const float Sp = P.Spin.Size(); if (Sp > 1e-3f) P.Q = FQuat4f(P.Spin / Sp, Sp * h) * P.Q;
					const float D = float((P.P - P.Floor) | FVector(P.FloorN)) - P.Size * (P.Flutter > 0.f ? 0.04f : 0.22f);
					if (D < 0.f && (P.V | P.FloorN) < 0.f)
					{
						P.P -= FVector(P.FloorN) * D;
						if (bDrop) { P.Life = FMath::Min(P.Life, P.Age + 0.02f); P.bRest = true; break; }
						const float Vn = P.V | P.FloorN; const FVector3f Vt = P.V - P.FloorN * Vn;
						if (P.Flutter > 0.f || FMath::Abs(Vn) < 60.f)
						{
							P.bRest = true; P.V = FVector3f::ZeroVector;
							if (P.Flutter > 0.f) { const FVector3f Up = P.Q.GetAxisZ(); P.Q = FQuat4f::FindBetweenNormals(Up, (Up | P.FloorN) >= 0 ? P.FloorN : -P.FloorN) * P.Q; }
						}
						else { P.V = Vt * 0.55f - P.FloorN * Vn * 0.22f; P.Spin *= 0.6f; }
					}
				}
			}
			const float Left = P.Life - P.Age; if (!bDrop && Left < 1.5f) S *= FMath::Max(0.02f, Left / 1.5f);
			FQuat Q(P.Q);
			if (bDrop)
			{   // drops stretch along their way
				const float Sp = P.V.Size(); if (Sp > 1.f) Q = FQuat(FRotationMatrix::MakeFromX(FVector(P.V)).ToQuat());
				const float K = FMath::Clamp(Sp / 260.f, 1.f, 3.2f); S *= FVector(K, 1.f / FMath::Sqrt(K), 1.f / FMath::Sqrt(K));
			}
			X[i] = FTransform(Q, P.P, S);
		}
		if (X.Num()) Meshes[T]->BatchUpdateInstancesTransforms(0, X, true, true, false);
	}
}

void ADinoFxActor::SimulateFlies(float Dt, const FVector& Wind, FRandomStream& R)
{
	UInstancedStaticMeshComponent* C = Meshes[int32(EDinoDebris::Fly)];
	if (!Swarms.Num() && !Flies.Num()) return;
	for (int32 i = Flies.Num() - 1; i >= 0; --i) if (!Swarms.ContainsByPredicate([&](const FDinoSwarm& S) { return S.Key == Flies[i].Key; })) Flies.RemoveAtSwap(i);
	for (const FDinoSwarm& S : Swarms)
	{
		int32 Have = 0; for (const FFlyState& F : Flies) Have += F.Key == S.Key;
		for (; Have < S.Want && Flies.Num() < GPieceCap[int32(EDinoDebris::Fly)]; ++Have)
		{
			FFlyState F; F.Key = S.Key; F.P = S.C + FVector(R.FRandRange(-1, 1), R.FRandRange(-1, 1), R.FRandRange(0.2, 1.2)) * S.E; F.Target = F.P; F.V = FVector3f::ZeroVector; F.Timer = 0; F.bSit = false; F.Seed = R.FRand(); Flies.Add(F);
		}
	}
	TArray<FTransform> X; X.Reserve(Flies.Num());
	for (FFlyState& F : Flies)
	{
		const FDinoSwarm* S = Swarms.FindByPredicate([&](const FDinoSwarm& Q) { return Q.Key == F.Key; }); if (!S) continue;
		F.Timer -= Dt;
		if (F.bSit) { if (F.Timer <= 0.f) { F.bSit = false; F.Timer = 0.f; } }
		if (!F.bSit)
		{
			if (F.Timer <= 0.f)
			{   // a new short dash; sometimes down to the body
				const FVector U = R.VRand(); const bool bLand = R.FRand() < 0.22f;
				F.Target = S->C + FVector(U.X * S->E.X * (bLand ? 0.6 : 1.15), U.Y * S->E.Y * (bLand ? 0.6 : 1.15), bLand ? S->E.Z * 0.95 : S->E.Z * R.FRandRange(0.7f, 1.7f));
				F.Timer = R.FRandRange(0.12f, 0.7f); if (bLand) F.Timer = -1.f;
			}
			const FVector3f To(F.Target - F.P); const float D = To.Size();
			F.V += (To / FMath::Max(D, 1.f) * FMath::Min(170.f, D * 7.f) - F.V) * FMath::Min(1.f, 9.f * Dt);
			F.V += FVector3f(R.VRand()) * 420.f * FMath::Sqrt(Dt) * 0.35f;
			F.P += FVector(F.V) * Dt;
			if (F.Timer < 0.f) { if (D < 3.f) { F.bSit = true; F.Timer = R.FRandRange(0.6f, 5.f); F.V = FVector3f::ZeroVector; F.P = F.Target; } else F.Timer = -1.f; }
		}
		const FVector Dir = F.V.SizeSquared() > 4.f ? FVector(F.V.X, F.V.Y, F.V.Z * 0.3f).GetSafeNormal() : FVector(FMath::Cos(F.Seed * 60.f), FMath::Sin(F.Seed * 60.f), 0);
		X.Emplace(FRotationMatrix::MakeFromXZ(Dir, FVector::UpVector).ToQuat(), F.P, FVector(0.85f + 0.4f * F.Seed));
	}
	const int32 N0 = C->GetInstanceCount();
	while (C->GetInstanceCount() < X.Num()) { const int32 k = C->AddInstance(X[C->GetInstanceCount()], true); const float D[4] = { 1, 1, 1, 0 }; C->SetCustomData(k, MakeArrayView(D, 4)); }
	while (X.Num() < C->GetInstanceCount()) X.Emplace(FQuat::Identity, FVector::ZeroVector, FVector(1e-4));
	if (X.Num()) C->BatchUpdateInstancesTransforms(0, X, true, true, N0 == 0);
}

void ADinoFxActor::Clear()
{
	Sprites->RemoveAll(); Swarms.Reset(); Flies.Reset();
	for (int32 T = 0; T < Meshes.Num(); ++T) { Meshes[T]->ClearInstances(); Pools[T] = FPool(); }
}
int32 ADinoFxActor::NumPieces() const { int32 N = Flies.Num(); for (const FPool& P : Pools) N += P.Live; return N; }
