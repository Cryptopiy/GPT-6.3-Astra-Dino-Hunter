#include "DinoStandIn.h"
#include "DinoEvents.h"
#include "DinoGameUtil.h"
#include "DinoPopulation.h"
#include "DinoWorldFx.h"
#include "DinoWorldMap.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

namespace DinoStandIn
{
	bool Active() { static const bool B = FParse::Param(FCommandLine::Get(), TEXT("StandIn")); return B; }
	bool RifleActive() { static const bool B = FParse::Param(FCommandLine::Get(), TEXT("StandInRifle")); return B; }
	UClass* RifleClass() { return RifleActive() ? UDinoStandInRifle::StaticClass() : UDinoRifleComponent::StaticClass(); }
	UClass* AnimalClass() { return Active() ? ADinoStandInAnimal::StaticClass() : ADinoAnimal::StaticClass(); }

	void BuildWorld(UWorld& W)
	{
		if (!Active()) return;
		// -StandInLight: a plain sun and sky for maps where the real sky is not there yet.
		if (FParse::Param(FCommandLine::Get(), TEXT("StandInLight")))
		{
			ADirectionalLight* D = W.SpawnActorDeferred<ADirectionalLight>(ADirectionalLight::StaticClass(), FTransform(FRotator(-28.f, 150.f, 0.f)));
			D->SetMobility(EComponentMobility::Movable);
			D->GetLightComponent()->SetIntensity(8.f);
			Cast<UDirectionalLightComponent>(D->GetLightComponent())->bAtmosphereSunLight = true;
			D->FinishSpawning(FTransform(FRotator(-28.f, 150.f, 0.f)));
			W.SpawnActor<ASkyAtmosphere>();
			ASkyLight* S = W.SpawnActorDeferred<ASkyLight>(ASkyLight::StaticClass(), FTransform::Identity);
			S->GetLightComponent()->SetMobility(EComponentMobility::Movable);
			S->GetLightComponent()->bRealTimeCapture = true;
			S->FinishSpawning(FTransform::Identity);
		}
		if (FDinoWorldMap::Get().IsLoaded() && W.GetMapName().Contains(TEXT("Reserve"))) return;
		UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
		UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		if (M.IsLoaded())
		{
			// The terrain of the world data as large tiles: good enough to see where the ground is.
			UE_LOG(LogDino, Display, TEXT("stand-in: world data without the map, no visible ground"));
			return;
		}
		AStaticMeshActor* G = W.SpawnActor<AStaticMeshActor>(FVector(0, 0, -50), FRotator::ZeroRotator);
		G->SetMobility(EComponentMobility::Movable);
		G->GetStaticMeshComponent()->SetStaticMesh(Cube);
		G->SetActorScale3D(FVector(4000, 4000, 1));
		G->GetStaticMeshComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		if (UMaterialInstanceDynamic* X = G->GetStaticMeshComponent()->CreateDynamicMaterialInstance(0, Base)) X->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.10f, 0.12f, 0.06f));
		FRandomStream R(5);
		for (int32 i = 0; i < 260; ++i)
		{
			const FVector P(R.FRandRange(-16000.f, 16000.f), R.FRandRange(-16000.f, 16000.f), 0);
			if (P.Size2D() < 500.0) continue;
			const float H = R.FRandRange(3.f, 14.f);
			AStaticMeshActor* A = W.SpawnActor<AStaticMeshActor>(P + FVector(0, 0, H * 50.f), FRotator(0.f, R.FRandRange(0.f, 90.f), 0.f));
			A->SetMobility(EComponentMobility::Movable);
			A->GetStaticMeshComponent()->SetStaticMesh(Cube);
			A->SetActorScale3D(FVector(0.4f, 0.4f, H));
			if (UMaterialInstanceDynamic* X = A->GetStaticMeshComponent()->CreateDynamicMaterialInstance(0, Base)) X->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.09f, 0.055f, 0.03f));
		}
	}

	void AddGroup(UWorld& W, const FDinoGroupRequest& Q)
	{
		if (!Active()) return;
		if (const UDinoPopulationSubsystem* P = W.GetSubsystem<UDinoPopulationSubsystem>()) if (P->Animals().Num()) return;
		FRandomStream R(Q.Seed * 17 + 3);
		const int32 N = Q.Count > 0 ? Q.Count : 3;
		for (int32 i = 0; i < N; ++i)
		{
			const FVector D = FRotator(0.f, Q.SectorYawDeg + R.FRandRange(-0.5f, 0.5f) * Q.SectorWidthDeg, 0.f).Vector();
			FVector P = Q.Near + D * (FMath::Max(10.f, Q.DistanceM) * 100.f + i * R.FRandRange(300.f, 900.f));
			P.Z = DinoGame::Ground(P.X, P.Y);
			const FTransform X(FRotator(0.f, R.FRandRange(-180.f, 180.f), 0.f), P);
			ADinoAnimal* A = W.SpawnActorDeferred<ADinoAnimal>(ADinoStandInAnimal::StaticClass(), X, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
			A->Species = Q.Species;
			A->Traits.Seed = Q.Seed * 100 + i;
			A->Traits.MassKg = 2600.f;
			A->Traits.TrophyScore = R.FRandRange(40.f, 97.f);
			A->Traits.bMale = true;
			A->FinishSpawning(X);
		}
	}
}

ADinoStandInAnimal::ADinoStandInAnimal() { PrimaryActorTick.bCanEverTick = true; }

void ADinoStandInAnimal::BeginPlay()
{
	Super::BeginPlay();
	Rng.Initialize(Traits.Seed + 9);
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	const float L = DinoGame::Length(this) * 0.01f, H = DinoGame::HipHeight(this) * 0.01f, Wd = DinoGame::Body(Species).WidthCm * 0.01f;
	const struct { FVector P, S; } Bx[] = { { { 0, 0, H * 0.75f }, { L * 0.42f, Wd, H * 0.5f } }, { { L * 0.36f, 0, H * 0.95f }, { L * 0.2f, Wd * 0.4f, H * 0.3f } }, { { -L * 0.33f, 0, H * 0.75f }, { L * 0.3f, Wd * 0.25f, H * 0.15f } },
		{ { L * 0.15f, Wd * 0.3f, H * 0.25f }, { L * 0.05f, Wd * 0.2f, H * 0.5f } }, { { L * 0.15f, -Wd * 0.3f, H * 0.25f }, { L * 0.05f, Wd * 0.2f, H * 0.5f } }, { { -L * 0.15f, Wd * 0.3f, H * 0.25f }, { L * 0.05f, Wd * 0.2f, H * 0.5f } }, { { -L * 0.15f, -Wd * 0.3f, H * 0.25f }, { L * 0.05f, Wd * 0.2f, H * 0.5f } } };
	for (const auto& B : Bx)
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Cube);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetupAttachment(RootComponent);
		C->SetRelativeLocation(B.P * 100.f);
		C->SetRelativeScale3D(B.S);
		C->RegisterComponent();
		if (UMaterialInstanceDynamic* X = C->CreateDynamicMaterialInstance(0, Base)) X->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.22f, 0.16f, 0.09f));
		Parts.Add(C);
	}
	State.Pos = GetActorLocation();
	State.YawDeg = (float)GetActorRotation().Yaw;
	Dir = GetActorForwardVector();
	State.HeadPos = DinoGame::Feet(this);
}

void ADinoStandInAnimal::Tick(float Dt)
{
	Super::Tick(Dt);
	T += Dt;
	UWorld* W = GetWorld();
	const UDinoEventSubsystem* Ev = W->GetSubsystem<UDinoEventSubsystem>();
	if (CurrentMood == EDinoMood::Dead) return;
	if (Dying >= 0.f)
	{
		Dying -= Dt;
		DripT -= Dt;
		if (DripT <= 0.f) { DripT = 0.35f; if (UDinoWorldFx* Fx = W->GetSubsystem<UDinoWorldFx>()) Fx->AddBlood(State.Pos, FVector::ZeroVector, 5.f, GetUniqueID(), true); }
		if (Dying <= 0.f)
		{
			CurrentMood = EDinoMood::Dead;
			State.bDown = true;
			State.Velocity = FVector::ZeroVector;
			State.SpeedMS = 0.f;
			SetActorRotation(FRotator(0.f, State.YawDeg, 85.f));
			SetActorLocation(State.Pos + FVector(0, 0, DinoGame::Body(Species).WidthCm * 0.5f));
			if (UDinoPopulationSubsystem* P = W->GetSubsystem<UDinoPopulationSubsystem>()) P->OnAnimalDied.Broadcast(this, LastHit);
			return;
		}
	}
	if (bPuppet)
	{
		Speed = Command.SpeedMS;
		if (!Command.MoveDir.IsNearlyZero()) Dir = Command.MoveDir;
	}
	else
	{
		Next -= Dt;
		if (Next <= 0.f)
		{
			Next = Rng.FRandRange(3.f, 9.f);
			Speed = Rng.FRand() < 0.5f ? 0.f : Rng.FRandRange(0.7f, 1.4f);
			Dir = Dir.RotateAngleAxis(Rng.FRandRange(-70.f, 70.f), FVector::UpVector);
			if (CurrentMood != EDinoMood::Fleeing) CurrentMood = EDinoMood::Calm;
			else if (Dying < 0.f) CurrentMood = EDinoMood::Alert;
		}
		if (Ev && Ev->Hunter.bPresent && W->GetTimeSeconds() - Ev->Hunter.LastShotTime < 0.6 && CurrentMood != EDinoMood::Fleeing)
		{
			CurrentMood = EDinoMood::Fleeing;
			Dir = (State.Pos - Ev->Hunter.Feet).GetSafeNormal2D().RotateAngleAxis(Rng.FRandRange(-50.f, 50.f), FVector::UpVector);
			Speed = Rng.FRandRange(4.f, 7.f);
			Next = Rng.FRandRange(8.f, 14.f);
		}
	}
	const float Yaw = FMath::FixedTurn(State.YawDeg, (float)Dir.Rotation().Yaw, 70.f * Dt);
	State.YawDeg = Yaw;
	State.SpeedMS = FMath::FInterpTo(State.SpeedMS, Speed, Dt, 1.5f);
	State.Velocity = FRotator(0.f, Yaw, 0.f).Vector() * State.SpeedMS * 100.f;
	State.Pos += State.Velocity * Dt;
	State.Pos.Z = DinoGame::Ground(State.Pos.X, State.Pos.Y);
	State.HeadPos = State.Pos + FRotator(0.f, Yaw, 0.f).Vector() * DinoGame::Length(this) * 0.42f + FVector(0, 0, DinoGame::HipHeight(this) * 1.05f);
	SetActorLocationAndRotation(State.Pos, FRotator(0.f, Yaw, 0.f));
	StepPath += State.SpeedMS * Dt;
	if (StepPath > 1.1f)
	{
		StepPath = 0.f;
		Leg = (Leg + 1) & 3;
		if (UDinoWorldFx* Fx = W->GetSubsystem<UDinoWorldFx>())
		{
			FDinoTrack K;
			K.Print = EDinoPrint::TrikeHind;
			K.Species = Species;
			K.Pos = State.Pos;
			K.YawDeg = Yaw;
			K.LengthCm = DinoGame::Body(Species).PrintCm;
			K.SourceId = GetUniqueID();
			Fx->AddTrack(K);
		}
	}
}

FBox ADinoStandInAnimal::BulletBounds() const
{
	const FVector E(DinoGame::Length(this) * 0.35, DinoGame::Length(this) * 0.35, DinoGame::HipHeight(this) * 0.5);
	return FBox::BuildAABB(DinoGame::Feet(this) + FVector(0, 0, E.Z * 1.2), E);
}

bool ADinoStandInAnimal::TraceBullet(const FVector& A, const FVector& B, float V, float, FDinoBulletHit& Out) const
{
	const FTransform X(FRotator(0.f, State.YawDeg, 0.f), State.Pos + FVector(0, 0, DinoGame::HipHeight(this) * 0.75f));
	const FVector La = X.InverseTransformPosition(A), Lb = X.InverseTransformPosition(B);
	const FVector E(DinoGame::Length(this) * 0.21, DinoGame::Body(Species).WidthCm * 0.5, DinoGame::HipHeight(this) * 0.27);
	const FBox Bx(-E, E);
	FVector Hit, N;
	float Tm;
	if (!FMath::LineExtentBoxIntersection(Bx, La, Lb, FVector::ZeroVector, Hit, N, Tm)) return false;
	const FVector SegmentDir = (Lb - La).GetSafeNormal();
	Out.Animal = const_cast<ADinoStandInAnimal*>(this);
	Out.Species = Species;
	Out.Entry = X.TransformPosition(Hit);
	Out.EntryNormal = X.TransformVectorNoScale(N);
	Out.Exit = X.TransformPosition(Hit + SegmentDir * DinoGame::Body(Species).WidthCm * 0.7f);
	Out.Fraction = Tm;
	Out.MainZone = Hit.X > 0.0 ? EDinoHitZone::Lungs : EDinoHitZone::Gut;
	Out.Zones = { EDinoHitZone::Flesh, Out.MainZone };
	Out.SpeedMS = V;
	return true;
}

void ADinoStandInAnimal::ApplyBullet(const FDinoBulletHit& Hit, float)
{
	LastHit = Hit;
	if (Dying < 0.f) Dying = Hit.MainZone == EDinoHitZone::Lungs ? 4.f : 11.f;
	Next = 20.f;
	Speed = 5.f;
	CurrentMood = EDinoMood::Fleeing;
}

// ---------------------------------------------------------------- rifle

void UDinoStandInRifle::Trigger(bool b)
{
	if (b && !bTrig && !IsBusy())
	{
		T = 0.f;
		if (!bChamber) State = EDinoRifleState::DryFire;
		else
		{
			bChamber = false;
			State = EDinoRifleState::Fire;
			FDinoShotRecord& S = Shots.AddDefaulted_GetRef();
			S.Id = Shots.Num();
			S.Muzzle = S.Pos = GetComponentLocation();
			S.Dir = GetForwardVector();
			S.Velocity = S.Dir * 82000.0;
			S.FireTime = GetWorld()->GetTimeSeconds();
			S.bFlying = true;
			OnShot.Broadcast(FVector(S.Muzzle), FVector(S.Dir), S.Id);
		}
	}
	bTrig = b;
}
void UDinoStandInRifle::Reload() { if (!IsBusy() && Magazine < 4) { State = EDinoRifleState::ReloadStart; T = 0.f; } }
void UDinoStandInRifle::Inspect() { if (!IsBusy()) { State = EDinoRifleState::Inspect; T = 0.f; } }
void UDinoStandInRifle::ZoomBy(int32 N) { ViewOut.Magnification = FMath::Clamp(FMath::Max(3.f, ViewOut.Magnification) * (N > 0 ? 1.4f : 0.7f), 3.f, 9.f); }

void UDinoStandInRifle::Fly(FDinoShotRecord& S, float Dt)
{
	UDinoBallisticsSubsystem* B = UDinoBallisticsSubsystem::Get(this);
	for (float L = Dt * B->FlightTimeScale; L > 0.f && S.bFlying; L -= 0.004f)
	{
		const float H = FMath::Min(L, 0.004f);
		const FVector A = S.Pos;
		S.Velocity.Z -= 981.0 * H;
		S.Pos += S.Velocity * H;
		S.DistanceM += (float)FVector::Dist(A, S.Pos) * 0.01f;
		FDinoBulletHit K;
		FVector P, N;
		TArray<ADinoAnimal*> All;
		DinoGame::Animals(GetWorld(), All);
		for (ADinoAnimal* X : All)
		{
			if (!X->TraceBullet(A, S.Pos, 700.f, 3000.f, K)) continue;
			K.DistanceM = S.DistanceM;
			S.Hit = K;
			S.bHitAnimal = true;
			S.bFlying = false;
			S.Pos = K.Entry;
			X->ApplyBullet(K, 3000.f);
			break;
		}
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		if (S.bFlying && (M.IsLoaded() ? M.Raycast(A, S.Pos, P, N, S.EndSurface) : S.Pos.Z < 0.0)) S.bFlying = false;
		if (S.DistanceM > 1500.f) S.bFlying = false;
	}
	if (!S.bFlying) { const FDinoShotRecord Done = S; B->OnShotEnded.Broadcast(Done); }
}

void UDinoStandInRifle::TickComponent(float Dt, ELevelTick Type, FActorComponentTickFunction* Fn)
{
	Super::TickComponent(Dt, Type, Fn);
	T += Dt;
	auto Next = [&](EDinoRifleState S) { State = S; T = 0.f; };
	switch (State)
	{
	case EDinoRifleState::Fire: if (T > 0.5f) Next(EDinoRifleState::BoltOpen); break;
	case EDinoRifleState::BoltOpen: if (T > 0.5f) Next(EDinoRifleState::BoltClose); break;
	case EDinoRifleState::BoltClose: if (T > 0.5f) { if (Magazine > 0) { --Magazine; bChamber = true; } Next(EDinoRifleState::Carry); } break;
	case EDinoRifleState::ReloadStart: if (T > 0.7f) Next(EDinoRifleState::ReloadRound); break;
	case EDinoRifleState::ReloadRound: if (T > 0.8f) { ++Magazine; --Carried; Next(Magazine < 4 && Carried > 0 ? EDinoRifleState::ReloadRound : EDinoRifleState::ReloadEnd); } break;
	case EDinoRifleState::ReloadEnd: if (T > 0.7f) { if (!bChamber && Magazine > 0) { --Magazine; bChamber = true; } Next(EDinoRifleState::Carry); } break;
	case EDinoRifleState::Inspect: if (T > 4.f) Next(EDinoRifleState::Carry); break;
	case EDinoRifleState::DryFire: if (T > 0.4f) Next(EDinoRifleState::Carry); break;
	default: break;
	}
	ViewOut.AimAlpha = FMath::FInterpConstantTo(ViewOut.AimAlpha, bWantAim ? 1.f : 0.f, Dt, 3.f);
	ViewOut.ScopeAlpha = FMath::SmoothStep(0.8f, 1.f, ViewOut.AimAlpha);
	ViewOut.Magnification = FMath::Max(3.f, ViewOut.Magnification);
	ViewOut.FovDeg = FMath::Lerp(75.f, 60.f / ViewOut.Magnification, ViewOut.ScopeAlpha);
	Breath = FMath::Clamp(Breath + Dt * (bWantBreath ? -0.16f : 0.12f), 0.f, 1.f);
	const float Now = (float)GetWorld()->GetTimeSeconds(), A = 0.25f * ViewOut.AimAlpha * (bWantBreath && Breath > 0.f ? 0.15f : 1.f);
	ViewOut.CameraKick = FRotator(A * FMath::Sin(Now * 1.3f) + (State == EDinoRifleState::Fire ? 3.f * FMath::Exp(-T * 7.f) : 0.f), A * FMath::Sin(Now * 0.9f), 0.f);
	for (int32 i = 0; i < Shots.Num(); ++i) if (Shots[i].bFlying) Fly(Shots[i], Dt);
}
