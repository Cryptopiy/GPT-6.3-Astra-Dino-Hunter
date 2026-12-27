#include "DinoCamp.h"
#include "DinoAudio.h"
#include "DinoEnv.h"
#include "DinoSky.h"
#include "DinoGameUtil.h"
#include "DinoWorldMap.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/Paths.h"

namespace
{
	TAutoConsoleVariable<float> CVarFireNight(TEXT("dino.FireCandela"), 20.f, TEXT("Camp fire at night, candela for every nit that is shown white"));
	TAutoConsoleVariable<float> CVarFireDay(TEXT("dino.FireCandelaDay"), 260.f, TEXT("Camp fire by day, candela"));
	TAutoConsoleVariable<float> CVarFireGlow(TEXT("dino.FireGlow"), 1.f, TEXT("Brightness of the visible flames"));

	template <typename T> void TellFire(T& A, const FVector& P, float L) { if constexpr (requires { A.SetFire(P, L); }) A.SetFire(P, L); }
	template <typename T> void TellTent(T& A, const FVector& P) { if constexpr (requires { A.SetTent(P); }) A.SetTent(P); }
}

ADinoCamp::ADinoCamp()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	FireLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("FireLight"));
	FireLight->SetupAttachment(RootComponent);
	FireLight->SetIntensityUnits(ELightUnits::Candelas);
	FireLight->SetAttenuationRadius(3200.f);
	FireLight->SetUseTemperature(true);
	FireLight->SetTemperature(1950.f);
	FireLight->SetSourceRadius(14.f);
	FireLight->SetVolumetricScatteringIntensity(1.f);
	LampLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("LampLight"));
	LampLight->SetupAttachment(RootComponent);
	LampLight->SetIntensityUnits(ELightUnits::Candelas);
	LampLight->SetAttenuationRadius(900.f);
	LampLight->SetUseTemperature(true);
	LampLight->SetTemperature(2150.f);
	LampLight->SetSourceRadius(1.5f);
}

void ADinoCamp::Fit(UStaticMeshComponent* C, float Yaw)
{
	// Lie on the slope: the normal over the size of the thing, but never more than a person would accept.
	const FVector P = C->GetComponentLocation();
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (!M.IsLoaded()) return;
	FVector N(M.Normal(P.X, P.Y, 120.f));
	N = (N + FVector(0, 0, 0.6)).GetSafeNormal();
	const FVector X = FRotator(0.f, Yaw, 0.f).Vector();
	C->SetWorldRotation(FRotationMatrix::MakeFromZX(N, X).Rotator());
}

UStaticMeshComponent* ADinoCamp::Put(const TCHAR* Name, const FVector& At, float Yaw, float Sink, const TCHAR* Tag, float Above)
{
	UStaticMesh* S = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Camp/%s.%s"), Name, *FPaths::GetBaseFilename(Name)), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!S) { UE_LOG(LogDino, Warning, TEXT("camp: no mesh %s"), Name); return nullptr; }
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
	C->SetMobility(EComponentMobility::Movable);
	C->SetStaticMesh(S);
	C->SetCollisionProfileName(TEXT("BlockAll"));
	C->SetupAttachment(RootComponent);
	if (Tag) C->ComponentTags.Add(Tag);
	C->RegisterComponent();
	FVector P = Frame.TransformPosition(At * 100.0);
	if (Above < 0.f) P.Z = DinoGame::Ground(P.X, P.Y) - Sink;
	const float WorldYaw = (float)Frame.Rotator().Yaw + Yaw;
	C->SetWorldLocationAndRotation(P, FRotator(0.f, WorldYaw, 0.f));
	return C;
}

void ADinoCamp::BeginPlay()
{
	Super::BeginPlay();
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	FVector C = M.IsLoaded() ? M.PlaceCenter(EDinoPlace::Camp) : FVector::ZeroVector;
	float Yaw = 0.f;
	FVector View = C;
	if (const FDinoWorldMap::FViewpoint* V = M.FindView(TEXT("Camp"))) { Yaw = (float)V->Rot.Yaw; View = V->Pos; }
	else View = C - FVector(480, 0, 0);
	// The frame of the picture: X toward the lake, Y right, origin under the eye of the viewpoint (References/world/camp_day.png).
	Frame = FTransform(FRotator(0.f, Yaw, 0.f), FVector(View.X, View.Y, DinoGame::Ground(View.X, View.Y)));
	SetActorLocation(Frame.GetLocation());

	// Metres from the eye of the hunter who sits at the table, 1.15 m above the ground, 64 degrees wide: measured in the picture.
	const FVector FireAt(7.26, -0.41, 0);
	if (UStaticMeshComponent* R = Put(TEXT("SM_FireRing"), FireAt, 20.f, 2.f, TEXT("CampFire"))) Embers.Add(R);
	FirePos = Frame.TransformPosition(FireAt * 100.0);
	FirePos.Z = DinoGame::Ground(FirePos.X, FirePos.Y);
	if (UStaticMeshComponent* Logs = Put(TEXT("SM_FireLogs"), FireAt, 0.f, 0.f)) Embers.Add(Logs);
	for (UStaticMeshComponent* K : Embers) Fit(K, (float)K->GetComponentRotation().Yaw);
	if (UStaticMeshComponent* L = Put(TEXT("SM_LogSeat"), FVector(5.55, -1.42, 0), 134.f, 5.f)) Fit(L, (float)L->GetComponentRotation().Yaw);
	if (UStaticMeshComponent* L = Put(TEXT("SM_Firewood"), FVector(7.05, 1.18, 0), 14.f, 1.f)) Fit(L, (float)L->GetComponentRotation().Yaw);
	const FVector TentAt(9.15, -4.15, 0);
	if (UStaticMeshComponent* L = Put(TEXT("SM_Tent"), TentAt, 121.f, 4.f)) Fit(L, (float)L->GetComponentRotation().Yaw);

	// Everything on the table hangs on one height: the top of the table at its real place.
	const FVector TableAt(1.68, 1.12, 0);
	const float TableYaw = 57.f;
	if (UStaticMeshComponent* T = Put(TEXT("SM_Table"), TableAt, TableYaw, 1.f))
	{
		const float Top = (float)T->GetStaticMesh()->GetBoundingBox().Max.Z;
		auto On = [&](const TCHAR* Mesh, double X, double Y, float Turn, const TCHAR* Tag = nullptr, float Lift = 0.f)
		{
			UStaticMeshComponent* K = Put(Mesh, FVector::ZeroVector, 0.f, 0.f, Tag);
			if (!K) return K;
			const FTransform Tr = T->GetComponentTransform();
			K->SetWorldLocationAndRotation(Tr.TransformPosition(FVector(X, Y, Top + Lift)), FRotator(0.f, (float)Tr.Rotator().Yaw + Turn, 0.f));
			return K;
		};
		On(TEXT("SM_Journal"), -68, 2, 152.f, TEXT("CampJournal"));
		On(TEXT("SM_Mug"), -59, -26, -80.f);
		On(TEXT("SM_Tumbler"), -21, -33, 0.f);
		On(TEXT("SM_Jacket"), 62, 6, -98.f);
		if (UStaticMeshComponent* K = On(TEXT("SM_Lantern"), -19, -14, -62.f))
		{
			On(TEXT("SM_LanternGlass"), -19, -14, -62.f);
			LampFlame = On(TEXT("SM_LanternFlame"), -19, -14, -62.f);
			if (LampFlame) LampFlame->SetCastShadow(false);
			K->SetCastShadow(false);     // the lamp burns inside of it
			LampLight->SetWorldLocation(K->GetComponentLocation() + FVector(0, 0, 13));
		}
	}
	for (int32 i = 0; i < 2; ++i)
	{
		UStaticMeshComponent* K = Put(TEXT("Fire/SM_FireCard"), FireAt, 0.f, -4.f);
		if (!K) break;
		K->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		K->SetCastShadow(false);
		K->bAffectDynamicIndirectLighting = false;
		if (i) K->SetWorldScale3D(FVector(0.72f));
		UMaterialInstanceDynamic* D = K->CreateDynamicMaterialInstance(0);
		if (D) D->SetScalarParameterValue(TEXT("Phase"), i * 37.3f);
		Cards.Add(K);
		CardMats.Add(D);
	}
	FireLight->SetWorldLocation(FirePos + FVector(0, 0, 46));
	if (UDinoAudioSubsystem* A = GetWorld()->GetSubsystem<UDinoAudioSubsystem>())
	{
		FVector P = Frame.TransformPosition(TentAt * 100.0);
		P.Z = DinoGame::Ground(P.X, P.Y) + 100.0;
		TellTent(*A, P);
	}
}

void ADinoCamp::Tick(float Dt)
{
	Super::Tick(Dt);
	const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
	const double T = GetWorld()->GetTimeSeconds();
	const float Want = FMath::Lerp(1.f, 0.84f, E.DayLight) * (1.f - 0.55f * E.Rain);
	FireLevel = FMath::FInterpTo(FireLevel, Want, Dt, 0.6f);
	const float Fl = 1.f + 0.16f * DinoGame::Noise(T * 2.7, 301) + 0.09f * DinoGame::Noise(T * 7.9, 302);
	// The sky exposes the lake, not the fire. Scale the glowing material separately
	// from the candela of the small source that actually lights the ground.
	const ADinoSky* Sky = ADinoSky::Get(this);
	const float White = Sky ? Sky->NitsFor(1.f) : 1.f;
	// By night the fire lights the tent and the grass around it whatever the exposure is (References/world/camp_night.png), by day it hardly shows.
	const float Cd = FMath::Exp(FMath::Lerp(FMath::Loge(FMath::Max(0.01f, White * CVarFireNight.GetValueOnGameThread())), FMath::Loge(FMath::Max(0.1f, CVarFireDay.GetValueOnGameThread())), E.DayLight));
	FireLight->SetIntensity(Cd * FireLevel * Fl);
	const float FireNits = White * CVarFireGlow.GetValueOnGameThread();
	const float Coal = FMath::Lerp(.085f, .058f, E.DayLight) * FireNits * FireLevel * Fl;
	for (UStaticMeshComponent* K : Embers) K->SetCustomPrimitiveDataFloat(0, Coal);
	// The place of the light dances with the flames, so do the shadows.
	FireLight->SetWorldLocation(FirePos + FVector(7.f * DinoGame::Noise(T * 2.1, 303), 7.f * DinoGame::Noise(T * 2.3, 304), 44.f + 6.f * DinoGame::Noise(T * 3.1, 305)));
	const bool bLamp = E.DayLight < 0.45f && LampFlame != nullptr;
	LampLight->SetVisibility(bLamp);
	if (LampFlame)
	{
		LampFlame->SetVisibility(bLamp);
		if (bLamp) LampFlame->SetCustomPrimitiveDataFloat(0, White * .030f);
	}
	LampLight->SetIntensity(Cd * 0.075f * (1.f + 0.03f * DinoGame::Noise(T * 3.0, 306)));
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (PC && PC->PlayerCameraManager)
	{
		const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
		const FVector V = (Eye - FirePos).GetSafeNormal2D();
		const FVector Right = FVector::CrossProduct(FVector::UpVector, V);
		const FVector W = E.WindVectorMS();
		for (int32 i = 0; i < Cards.Num(); ++i)
		{
			Cards[i]->SetWorldLocationAndRotation(FirePos + V * (i ? 16.0 : -4.0) + Right * (i ? 9.0 : 0.0) + FVector(0, 0, 5), V.Rotation());
			UMaterialInstanceDynamic* D = CardMats[i];
			if (!D) continue;
			// Flames are a little brighter than what they light, so they keep their colour at every exposure.
			const float Nit = FireNits * FMath::Lerp(3.35f, 2.45f, E.DayLight);
			D->SetScalarParameterValue(TEXT("Level"), FireLevel);
			D->SetScalarParameterValue(TEXT("Glow"), Nit * (i ? 0.47f : 1.f));
			D->SetScalarParameterValue(TEXT("SmokeLight"), White * FMath::Lerp(.09f, .32f, E.DayLight));
			D->SetScalarParameterValue(TEXT("WindSide"), (float)FVector::DotProduct(W, Right));
		}
	}
	if (UDinoAudioSubsystem* A = GetWorld()->GetSubsystem<UDinoAudioSubsystem>()) TellFire(*A, FirePos, FireLevel);
}
