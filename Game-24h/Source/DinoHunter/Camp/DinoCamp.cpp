#include "Camp/DinoCamp.h"
#include "DinoHunterModule.h"
#include "Sound/DinoSound.h"
#include "Components/AudioComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Materials/MaterialInstanceDynamic.h"
#if __has_include("Nature/NatureSubsystem.h")
#include "Nature/NatureSubsystem.h"
#define DINO_HAS_NATURE 1
#else
#define DINO_HAS_NATURE 0
#endif

// The layout, metres. Origin = middle of the fire ring, +X = to the lake, +Y = right of it, Z = above the ground under the piece.
#if __has_include("Fx/DinoFire.h")
#include "Fx/DinoFire.h"          // flames, sparks, smoke and the light of the fire come from the Fx team
#define DINO_HAS_FIRE 1
#else
#define DINO_HAS_FIRE 0
#endif
namespace DinoCampPlan
{
	const FVector Fire(0, 0, 0), Table(0.75, 3.05, 0), Tent(2.15, -3.15, 0), Wood(-1.75, 1.15, 0), Bench(-0.10, 3.05, 0), Seat(-1.45, -0.35, 0);
	const float TableYaw = 90.f, TentYaw = 120.f, WoodYaw = 118.f, SeatYaw = 78.f;
	const float Top = 0.760f;                       // table top
	const FVector Book(0.46, 2.72, 0);              // on the table, page tops towards the lake
	const float BookYaw = -5.f;
	const FVector Wake(-2.55, 0.55, 0); const float WakeYaw = 3.f;
	constexpr float PageW = 0.172f, PageH = 0.215f, Half = 0.0165f;
}
using namespace DinoCampPlan;

ADinoCamp::ADinoCamp()
{
	PrimaryActorTick.bCanEverTick = true; PrimaryActorTick.bTickEvenWhenPaused = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root")); RootComponent->SetMobility(EComponentMobility::Movable);
	auto Light = [this](const TCHAR* N, float Radius, float Src) { UPointLightComponent* L = CreateDefaultSubobject<UPointLightComponent>(N); L->SetupAttachment(RootComponent); L->SetMobility(EComponentMobility::Movable); L->IntensityUnits = ELightUnits::Candelas; L->bUseTemperature = true; L->Temperature = 1950.f; L->AttenuationRadius = Radius; L->SourceRadius = Src; L->Intensity = 0; L->VolumetricScatteringIntensity = 0.6f; return L; };
	FireLight = Light(TEXT("FireLight"), 2400.f, 14.f); LanternLight = Light(TEXT("LanternLight"), 900.f, 1.2f); TentLight = Light(TEXT("TentLight"), 500.f, 3.f);
	LanternLight->Temperature = 2050.f; TentLight->SetCastShadows(false);
}
ADinoCamp* ADinoCamp::Find(UWorld* W, bool bSpawn)
{
	if (!W) return nullptr;
	for (TActorIterator<ADinoCamp> It(W); It; ++It) return *It;
	if (!bSpawn) return nullptr;
	// Docs/WORLD.md: camp at (-120, -470) m, lake to the south-west; the ground height comes from a trace
	return W->SpawnActor<ADinoCamp>(FVector(-12000, -47000, 0), FRotator(0, 200, 0));
}

UStaticMeshComponent* ADinoCamp::Add(FName Name, const TCHAR* Mesh, const FVector& L, float Yaw, const FRotator& Extra, USceneComponent* Parent)
{
	UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Camp/%s.%s"), Mesh, Mesh), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!M) { UE_LOG(LogDino, Warning, TEXT("Camp: no /Game/Camp/%s"), Mesh); return nullptr; }
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, NAME_None, RF_Transient); C->SetStaticMesh(M); C->SetMobility(EComponentMobility::Movable); C->SetupAttachment(Parent ? Parent : RootComponent.Get());
	C->SetRelativeLocationAndRotation(L * 100.0, FRotator(0, Yaw, 0).Quaternion() * Extra.Quaternion()); C->SetCollisionProfileName(TEXT("BlockAll")); C->RegisterComponent();
	Parts.Add(Name, C); return C;
}

void ADinoCamp::Build()
{
	if (bBuilt) return; bBuilt = true;
	Add(TEXT("stones"), TEXT("SM_FireStones"), Fire); Add(TEXT("bed"), TEXT("SM_FireBed"), Fire); Add(TEXT("wood"), TEXT("SM_Firewood"), Wood, WoodYaw);
	Add(TEXT("table"), TEXT("SM_Table"), Table, TableYaw); Add(TEXT("bench"), TEXT("SM_Bench"), Bench, TableYaw + 1.5f);
	Add(TEXT("seat"), TEXT("SM_Seat"), Seat, SeatYaw);
	Add(TEXT("tent"), TEXT("SM_Tent"), Tent, TentYaw); Add(TEXT("bedroll"), TEXT("SM_Bedroll"), Tent, TentYaw);
	USceneComponent* T = Parts.FindRef(TEXT("table"));
	if (T)
	{
		// things on the table stand in table space (x along the table, y across), so they stay on it on any ground
		auto On = [&](FName N, const TCHAR* M, double X, double Y, float Yaw, FRotator Tilt = FRotator::ZeroRotator, double Z = 0) { const FVector W = FVector(X, Y, Top + Z); UStaticMeshComponent* C = Add(N, M, W, Yaw, Tilt, T); if (C) C->SetCollisionEnabled(ECollisionEnabled::QueryOnly); return C; };
		On(TEXT("mug"), TEXT("SM_Mug"), -0.02, 0.02, 200.f); On(TEXT("lantern"), TEXT("SM_Lantern"), 0.30, -0.24, 20.f); On(TEXT("lantern_glass"), TEXT("SM_LanternGlass"), 0.30, -0.24, 20.f); On(TEXT("lantern_flame"), TEXT("SM_LanternFlame"), 0.30, -0.24, 20.f);
		On(TEXT("ammo_box"), TEXT("SM_AmmoBox"), 0.50, 0.06, 24.f); On(TEXT("ammo_lid"), TEXT("SM_AmmoLid"), 0.66, 0.10, -38.f); On(TEXT("cartridges"), TEXT("SM_Cartridges"), 0.36, 0.17, 70.f); On(TEXT("jacket"), TEXT("SM_Jacket"), 0.74, -0.16, 0.f);
		for (const TCHAR* N : { TEXT("lantern_glass"), TEXT("lantern_flame") }) if (UStaticMeshComponent* C = Parts.FindRef(N)) { C->SetCastShadow(false); C->SetCollisionEnabled(ECollisionEnabled::NoCollision); }
		LanternLight->AttachToComponent(T, FAttachmentTransformRules::KeepRelativeTransform); LanternLight->SetRelativeLocation(FVector(30, -24, 100 * Top + 12.5));
		// the book: two halves joined at the spine; book space x = to the top of the page, y = right
		USceneComponent* B = NewObject<USceneComponent>(this, NAME_None, RF_Transient); B->SetMobility(EComponentMobility::Movable); B->SetupAttachment(T); B->SetRelativeLocationAndRotation(FVector(-33, 27, 100 * Top), FRotator(0, BookYaw - TableYaw, 0)); B->RegisterComponent();
		auto Bk = [&](FName N, const TCHAR* M) { UStaticMeshComponent* C = Add(N, M, FVector::ZeroVector, 0, FRotator::ZeroRotator, B); if (C) C->SetCollisionEnabled(ECollisionEnabled::NoCollision); return C; };
		Bk(TEXT("book_r"), TEXT("SM_BookHalfR")); Bk(TEXT("book_l"), TEXT("SM_BookHalfL")); Bk(TEXT("page_r"), TEXT("SM_BookPageR")); Bk(TEXT("page_l"), TEXT("SM_BookPageL")); Bk(TEXT("leaf"), TEXT("SM_BookLeaf")); Bk(TEXT("spine"), TEXT("SM_BookSpine")); Bk(TEXT("strap"), TEXT("SM_BookStrap"));
		static const TCHAR* Pg[3] = { TEXT("page_l"), TEXT("page_r"), TEXT("leaf") };
		for (int32 i = 0; i < 3; ++i) if (UStaticMeshComponent* C = Parts.FindRef(Pg[i])) PageMid[i] = C->CreateDynamicMaterialInstance(0);
	}
	auto Mids = [this](FName N) { if (UStaticMeshComponent* C = Parts.FindRef(N)) for (int32 i = 0; i < C->GetNumMaterials(); ++i) if (C->GetMaterial(i)) Glow.Add(C->CreateDynamicMaterialInstance(i)); };
	Mids(TEXT("bed")); Mids(TEXT("lantern_flame")); Mids(TEXT("lantern_glass"));
#if DINO_HAS_FIRE
	if (GetWorld()->IsGameWorld()) { UDinoFireComponent* F = NewObject<UDinoFireComponent>(this, TEXT("CampFire"), RF_Transient); F->SetupAttachment(RootComponent); F->SetRelativeLocation(FVector(0, 0, 8)); F->Radius = 24.f; F->RegisterComponent(); Flames = F; }
#endif
	PoseBook();
}

float ADinoCamp::GroundAt(const FVector& P, bool& bHit) const
{
	FCollisionQueryParams Q(TEXT("camp"), false, this); FHitResult H;
	for (const ECollisionChannel Ch : { ECC_WorldStatic, ECC_Visibility }) if (GetWorld()->LineTraceSingleByChannel(H, P + FVector(0, 0, 6000), P - FVector(0, 0, 9000), Ch, Q)) { bHit = true; return float(H.Location.Z); }
	bHit = false; return float(GetActorLocation().Z);
}
void ADinoCamp::SnapToGround()
{
	if (!GetWorld() || !GetWorld()->IsGameWorld()) return;
	bool b = false; const float Z0 = GroundAt(GetActorLocation(), b); if (!b) return;
	FVector A = GetActorLocation(); A.Z = Z0; SetActorLocation(A);
	// wide pieces stand on the mean height and lean with the ground a little
	auto Settle = [&](FName N, float Hx, float Hy, float MaxTilt, float Sink)
	{
		UStaticMeshComponent* C = Parts.FindRef(N); if (!C) return; const FTransform T(FRotator(0, C->GetComponentRotation().Yaw, 0), C->GetComponentLocation()); float Z[4]; bool h;
		const FVector2D K[4] = { { Hx, 0 }, { -Hx, 0 }, { 0, Hy }, { 0, -Hy } }; for (int32 i = 0; i < 4; ++i) Z[i] = GroundAt(T.TransformPosition(FVector(K[i].X * 100, K[i].Y * 100, 0)), h);
		const FVector N0 = FVector(-(Z[0] - Z[1]) / (Hx * 200), -(Z[2] - Z[3]) / (Hy * 200), 1).GetSafeNormal(); const FQuat Tilt = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(FVector::UpVector, N0), MaxTilt);
		FVector L = C->GetComponentLocation(); L.Z = (Z[0] + Z[1] + Z[2] + Z[3]) / 4 - Sink; C->SetWorldLocationAndRotation(L, T.GetRotation() * Tilt);
	};
	Settle(TEXT("stones"), 0.45f, 0.45f, 1.f, 5.f); Settle(TEXT("bed"), 0.4f, 0.4f, 1.f, 0.f); Settle(TEXT("table"), 0.7f, 0.36f, 0.5f, 1.f); Settle(TEXT("bench"), 0.5f, 0.15f, 1.f, 1.f); Settle(TEXT("seat"), 0.5f, 0.15f, 1.f, 1.f); Settle(TEXT("wood"), 0.3f, 0.3f, 1.f, 1.f); Settle(TEXT("tent"), 1.1f, 0.9f, 0.8f, 1.f);
	if (UStaticMeshComponent* S = Parts.FindRef(TEXT("tent"))) if (UStaticMeshComponent* R = Parts.FindRef(TEXT("bedroll"))) R->SetWorldTransform(S->GetComponentTransform());
	if (UStaticMeshComponent* S = Parts.FindRef(TEXT("bed"))) if (Flames) Flames->SetWorldLocation(S->GetComponentLocation() + FVector(0, 0, 8));
	if (JournalSpot) JournalSpot->SetActorLocation(BookLocation()); if (FireSpot) FireSpot->SetActorLocation(GetActorTransform().TransformPosition(FVector(0, 0, 25)));
}

void ADinoCamp::OnConstruction(const FTransform& T) { Super::OnConstruction(T); if (!GetWorld()->IsGameWorld()) Build(); }
void ADinoCamp::BeginPlay()
{
	Super::BeginPlay(); Build();
	auto Spot = [this](const TCHAR* Tag) { FActorSpawnParameters P; P.Owner = this; AActor* A = GetWorld()->SpawnActor<AActor>(P); USceneComponent* R = NewObject<USceneComponent>(A); A->SetRootComponent(R); R->RegisterComponent(); A->Tags = { TEXT("Examine"), Tag }; return A; };
	JournalSpot = Spot(TEXT("Journal")); FireSpot = Spot(TEXT("Fire")); JournalSpot->SetActorLocation(BookLocation()); FireSpot->SetActorLocation(GetActorTransform().TransformPosition(FVector(0, 0, 25)));
	SnapToGround();
	if (UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(this)) FireSound = S->Play(TEXT("camp_fire_loop"), GetActorLocation() + FVector(0, 0, 25));
}

FVector ADinoCamp::BookLocation() const { if (const UStaticMeshComponent* C = Parts.FindRef(TEXT("book_r"))) return C->GetComponentLocation() + FVector(0, 0, 3); return GetActorTransform().TransformPosition(FVector(Book.X, Book.Y, Top) * 100.0); }
FTransform ADinoCamp::WakeSpot() const { FVector P = GetActorTransform().TransformPosition(Wake * 100.0); bool b; P.Z = GetWorld() && GetWorld()->IsGameWorld() ? GroundAt(P, b) : GetActorLocation().Z; return FTransform(FRotator(0, GetActorRotation().Yaw + WakeYaw, 0), P); }

static FDinoCampView Look(const AActor* A, const FVector& From, const FVector& At, float Fov) { FDinoCampView V; const FTransform T = A->GetActorTransform(); V.Loc = T.TransformPosition(From * 100.0); V.Rot = (T.TransformPosition(At * 100.0) - V.Loc).Rotation(); V.Fov = Fov; return V; }
FDinoCampView ADinoCamp::TitleView(float T) const
{
	// very slow drift behind the camp, the lake and the peaks above the fire
	const double S = FMath::Sin(T * 0.045), C = FMath::Sin(T * 0.031 + 1.0);
	return Look(this, FVector(-6.35 + 0.25 * C, 0.20 + 0.45 * S, 1.25 + 0.06 * C), FVector(6.0, -0.15 + 0.17 * S, 0.45), 66.f);
}
FDinoCampView ADinoCamp::FireView(float T) const
{
	const double B = FMath::Sin(T * 0.9) * 0.004, S = FMath::Sin(T * 0.07);
	return Look(this, FVector(-2.47, 0.72 + 0.06 * S, 1.04 + B), FVector(5.0, 0.31 + 0.13 * S, 0.03 + 0.04 * FMath::Sin(T * 0.05)), 72.f);
}
FDinoCampView ADinoCamp::BookView() const
{
	FDinoCampView V; const UStaticMeshComponent* C = Parts.FindRef(TEXT("book_r")); if (!C || !C->GetAttachParent()) return TitleView(0);
	const FTransform B = C->GetAttachParent()->GetComponentTransform();
	V.Loc = B.TransformPosition(FVector(-8.5, 0, 55)); const FVector At = B.TransformPosition(FVector(-0.2, 0, 1.8)); V.Rot = FRotationMatrix::MakeFromXZ(At - V.Loc, B.GetUnitAxis(EAxis::X)).Rotator(); V.Fov = 44.f; return V;
}
FDinoCampView ADinoCamp::OpeningView(float T) const
{
	// the lake, then the table with the journal, then the hunter gets up by the fire
	struct K { float T; FVector P, A; float F; };
	const FTransform W = WakeSpot(); const FVector E = GetActorTransform().InverseTransformPosition(W.GetLocation() + FVector(0, 0, 162)) / 100.0, D = GetActorTransform().InverseTransformVector(W.GetRotation().GetForwardVector());
	const K Keys[] = { { 0.f, FVector(1.6, 2.1, 1.05), FVector(9, 1.2, 1.35), 52.f }, { 6.5f, FVector(0.6, 1.7, 1.12), FVector(6, 0.9, 1.25), 52.f }, { 12.f, FVector(-0.75, 1.9, 1.25), FVector(0.9, 2.95, 0.78), 50.f }, { 16.f, FVector(-1.7, 1.2, 1.40), FVector(2.5, 0.8, 0.95), 58.f }, { OpeningSeconds, E, E + D * 5.0, 66.f } };
	const int32 N = UE_ARRAY_COUNT(Keys); T = FMath::Clamp(T, 0.f, OpeningSeconds); int32 i = 0; while (i < N - 2 && T > Keys[i + 1].T) ++i;
	const float L = Keys[i + 1].T - Keys[i].T, U = (T - Keys[i].T) / L; auto Tan = [&](int32 k, FVector K::* M) { if (k == 0 || k == N - 1) return FVector::ZeroVector; return (Keys[k + 1].*M - Keys[k - 1].*M) / (Keys[k + 1].T - Keys[k - 1].T); };
	return Look(this, FMath::CubicInterp(Keys[i].P, Tan(i, &K::P) * L, Keys[i + 1].P, Tan(i + 1, &K::P) * L, U), FMath::CubicInterp(Keys[i].A, Tan(i, &K::A) * L, Keys[i + 1].A, Tan(i + 1, &K::A) * L, U), FMath::InterpEaseInOut(Keys[i].F, Keys[i + 1].F, U, 2.f));
}

void ADinoCamp::SetBook(float O, float F) { if (O != BookOpen || F != FlipNow) { BookOpen = O; FlipNow = F; PoseBook(); } }
void ADinoCamp::SetPages(UTextureRenderTarget2D* Under, UTextureRenderTarget2D* Leaving)
{
	// 0 left page, 1 right page, 2 leaf. While a leaf turns its front shows Leaving (right half), its back Under (left half).
	const bool bLeaf = FlipNow >= 0.f && Under != Leaving;
	if (PageMid[0]) PageMid[0]->SetTextureParameterValue(TEXT("Page"), bLeaf ? Leaving : Under);
	if (PageMid[1]) PageMid[1]->SetTextureParameterValue(TEXT("Page"), Under);
	if (PageMid[2]) { PageMid[2]->SetTextureParameterValue(TEXT("Page"), Leaving); PageMid[2]->SetTextureParameterValue(TEXT("Back"), Under); }
}
void ADinoCamp::PoseBook()
{
	const double Hz = Half * 100;                                    // hinge height
	auto Set = [this](const TCHAR* N, const FVector& L, const FRotator& R, bool bVis = true) { if (UStaticMeshComponent* C = Parts.FindRef(N)) { C->SetRelativeLocationAndRotation(L, R); C->SetVisibility(bVis); } };
	// left half: closed it lies face down on the right one, open it lies beside it. Turn about X through the hinge. Its own zero is the open pose.
	const float A = 180.f * (1.f - BookOpen); const FRotator R(0, 0, A); const FVector H(0, 0, Hz), L = H - R.RotateVector(H);
	const bool bOpen = BookOpen > 0.01f;
	Set(TEXT("book_r"), FVector::ZeroVector, FRotator::ZeroRotator); Set(TEXT("page_r"), FVector::ZeroVector, FRotator::ZeroRotator, bOpen); Set(TEXT("book_l"), L, R); Set(TEXT("page_l"), L, R, bOpen);
	Set(TEXT("spine"), FVector::ZeroVector, FRotator::ZeroRotator); if (UStaticMeshComponent* S = Parts.FindRef(TEXT("spine"))) S->SetRelativeScale3D(FVector(1, FMath::Lerp(1.f, 0.35f, BookOpen), FMath::Lerp(1.f, 0.16f, BookOpen)));
	Set(TEXT("strap"), FVector::ZeroVector, FRotator::ZeroRotator, !bOpen);
	Set(TEXT("leaf"), FVector::ZeroVector, FRotator::ZeroRotator, FlipNow >= 0.f && bOpen); if (PageMid[2]) PageMid[2]->SetScalarParameterValue(TEXT("Flip"), FMath::Max(0.f, FlipNow));
}

void ADinoCamp::Tick(float Dt)
{
	Super::Tick(Dt); Clock += Dt;
	const bool bGame = GetWorld()->IsGameWorld(); if (bGame) { SnapT += Dt; if (SnapT > 0.7f && SnapT - Dt <= 0.7f) SnapToGround(); }   // the landscape may stream in late
	float Dark = 0.f, Rain = 0.f;
#if DINO_HAS_NATURE
	if (const UNatureSubsystem* N = UNatureSubsystem::Get(this)) { Dark = 1.f - FMath::SmoothStep(-2.f, 14.f, N->GetSunElevation()); Rain = N->GetRainNoise(); }
#endif
	// burns through the dusk, is small by day, late at night only embers
	const float Wish = FireWish >= 0.f ? FireWish : FMath::Lerp(0.55f, 1.f, Dark) * (1.f - 0.45f * Rain); FireNow = FMath::FInterpTo(FireNow, Wish, Dt, 0.8f);
	auto Nz = [](float T, float S) { return FMath::PerlinNoise1D(T + S); };
	float Fl = 1.f + 0.20f * Nz(Clock * 5.1f, 3.f) + 0.13f * Nz(Clock * 11.7f, 40.f) + 0.06f * Nz(Clock * 23.f, 90.f);
#if DINO_HAS_FIRE
	if (UDinoFireComponent* F = Cast<UDinoFireComponent>(Flames)) { F->Strength = FMath::Max(0.f, FireNow); Fl = F->Flicker(); }
#endif
	if (!Flames) FireLight->SetRelativeLocation(FVector(5.f * Nz(Clock * 3.3f, 7.f), 5.f * Nz(Clock * 3.9f, 17.f), 34.f + 6.f * Nz(Clock * 4.7f, 27.f)));
	FireLight->SetIntensity(Flames ? 0.f : 110.f * FMath::Pow(FireNow, 1.3f) * Fl); FireLight->SetVisibility(!Flames && FireNow > 0.03f);
	const float Lt = FMath::SmoothStep(0.15f, 0.75f, Dark) * (1.f + 0.04f * Nz(Clock * 7.f, 60.f)); LanternLight->SetIntensity(14.f * Lt); LanternLight->SetVisibility(Lt > 0.02f);
	TentLight->SetRelativeLocation((Tent + FVector(0, 0, 0.8)) * 100.0); TentLight->SetIntensity(0.f);
	if (UStaticMeshComponent* C = Parts.FindRef(TEXT("lantern_flame"))) C->SetVisibility(Lt > 0.02f);
	for (UMaterialInstanceDynamic* M : Glow) if (M) { M->SetScalarParameterValue(TEXT("Fire"), FireNow * Fl); M->SetScalarParameterValue(TEXT("Lantern"), Lt); }
	if (FireSound) FireSound->SetVolumeMultiplier(FMath::Clamp(FireNow, 0.05f, 1.f));
}
