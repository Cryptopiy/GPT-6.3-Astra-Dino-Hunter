#include "Fx/DinoFx.h"
#include "Fx/DinoFxActor.h"
#include "Fx/DinoFxSprites.h"
#include "Fx/DinoTracks.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Engine/World.h"
#include "Misc/App.h"
#include "Engine/Engine.h"
#include "Engine/HitResult.h"
#include "CollisionQueryParams.h"
#include "Components/PointLightComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Camera/CameraTypes.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#if __has_include("Water/DinoWater.h")
#include "Water/DinoWater.h"
#define FX_WATER 1
#else
#define FX_WATER 0
#endif
#if __has_include("Nature/NatureSubsystem.h")
#include "Nature/NatureSubsystem.h"
#define FX_NATURE 1
#else
#define FX_NATURE 0
#endif

// ------------------------------------------------------------------ world state
FDinoFxEnv FDinoFxEnv::Read(const UWorld* World)
{
	FDinoFxEnv E;
	if (!World) return E;
	UMaterialParameterCollection* C = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Core/MPC_Nature.MPC_Nature"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (C)
	{
		UMaterialParameterCollectionInstance* I = const_cast<UWorld*>(World)->GetParameterCollectionInstance(C);
		auto S = [&](const TCHAR* N, float D) { float V = D; return I && I->GetScalarParameterValue(N, V) ? V : D; };
		E.Wetness = S(TEXT("Wetness"), 0); E.Puddles = S(TEXT("Puddles"), 0); E.Rain = S(TEXT("Rain"), 0); E.SnowFall = S(TEXT("SnowFall"), 0); E.SnowCover = S(TEXT("SnowCover"), 0);
		E.Frost = S(TEXT("Frost"), 0); E.AutumnTint = S(TEXT("AutumnTint"), 0); E.LeafFall = S(TEXT("LeafFall"), 0); E.GrassDry = S(TEXT("GrassDry"), 0); E.Daylight = S(TEXT("Daylight"), 1);
		E.GameSeconds = S(TEXT("GameSeconds"), 0);
		FLinearColor V(1, 0.3f, 0, 0); if (I) I->GetVectorParameterValue(TEXT("WindDir"), V);
		E.Wind = FVector(V.R, V.G, 0).GetSafeNormal() * S(TEXT("WindSpeed"), 1.5f) * 100.f;
		FLinearColor U(0, 0.6f, 0.8f, 0); if (I) I->GetVectorParameterValue(TEXT("SunDir"), U); E.SunDir = FVector(U.R, U.G, U.B).GetSafeNormal();
	}
	if (const UDinoStimulusSubsystem* St = World->GetSubsystem<UDinoStimulusSubsystem>()) if (St->WindProvider) E.Wind = St->WindAt(FVector::ZeroVector) * 100.0;
	return E;
}

static FLinearColor DustTint(EDinoSurface S, const FDinoFxEnv& E)
{
	FLinearColor C;
	switch (S)
	{
	case EDinoSurface::Mud: C = FLinearColor(0.16f, 0.115f, 0.08f); break;
	case EDinoSurface::Grass: C = FLinearColor(0.42f, 0.33f, 0.225f); break;
	case EDinoSurface::Gravel: case EDinoSurface::Rock: C = FLinearColor(0.46f, 0.43f, 0.385f); break;
	case EDinoSurface::LakeBed: C = FLinearColor(0.36f, 0.31f, 0.245f); break;
	case EDinoSurface::Moss: C = FLinearColor(0.17f, 0.14f, 0.075f); break;
	case EDinoSurface::Snow: case EDinoSurface::Ice: C = FLinearColor(0.93f, 0.95f, 0.98f); break;
	case EDinoSurface::Wood: C = FLinearColor(0.42f, 0.27f, 0.17f); break;
	case EDinoSurface::Water: C = FLinearColor(0.85f, 0.88f, 0.9f); break;
	case EDinoSurface::Bone: case EDinoSurface::Armour: C = FLinearColor(0.55f, 0.5f, 0.42f); break;
	default: C = FLinearColor(0.235f, 0.17f, 0.115f); break;
	}
	return C * (1.f - 0.45f * E.Wetness * (S != EDinoSurface::Snow && S != EDinoSurface::Water));
}
static FLinearColor ClodTint(EDinoSurface S, const FDinoFxEnv& E)
{
	FLinearColor C(1, 1, 1);
	if (S == EDinoSurface::Grass) C = FLinearColor(1.25f, 1.15f, 1.0f);
	else if (S == EDinoSurface::LakeBed) C = FLinearColor(1.7f, 1.65f, 1.6f);
	return C * (1.f - 0.35f * E.Wetness);
}
static bool IsSoil(EDinoSurface S) { return S == EDinoSurface::ForestFloor || S == EDinoSurface::Mud || S == EDinoSurface::Moss || S == EDinoSurface::Grass || S == EDinoSurface::LakeBed; }

// ------------------------------------------------------------------ plumbing
UDinoFxSubsystem* UDinoFxSubsystem::Get(const UObject* Ctx)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoFxSubsystem>() : nullptr;
}
void UDinoFxSubsystem::Deinitialize() { FxActor = nullptr; Super::Deinitialize(); }

ADinoFxActor* UDinoFxSubsystem::Actor()
{
	if (!IsValid(FxActor))
	{
		FActorSpawnParameters P; P.ObjectFlags |= RF_Transient; P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		FxActor = GetWorld()->SpawnActor<ADinoFxActor>(P);
		if (FxActor) FxActor->Setup();
	}
	Link();
	if (!bSeeded) { R = FDinoRandom::Stream(TEXT("fx")); bSeeded = true; }
	return FxActor;
}
void UDinoFxSubsystem::Link()
{   // other areas may have set their own hooks; else the known subsystems are used
	if (bLinked) return;
	bLinked = true;
#if FX_WATER
	if (UDinoWaterSubsystem* W = GetWorld()->GetSubsystem<UDinoWaterSubsystem>())
	{
		TWeakObjectPtr<UDinoWaterSubsystem> Wp = W;
		if (!TremorSink) TremorSink = [Wp](const FVector& L, float S) { if (Wp.IsValid()) Wp->AddTremor(L, S, S > 0.55f ? 1800.f + 3400.f * S : 1800.f); };   // tons coming near are told by the water before they are seen
		if (!SplashSink) SplashSink = [Wp](const FVector& L, const FVector& V, float S) { float Z = 0, D = 0; if (!Wp.IsValid() || !Wp->SurfaceAt(L, Z, D) || D <= 0.f) return false; Wp->Splash(FVector(L.X, L.Y, Z), 3.f + 34.f * S, 180.f + float(V.Size()), V.GetSafeNormal2D()); return true; };
	}
#endif
#if FX_NATURE
	if (UNatureSubsystem* N = GetWorld()->GetSubsystem<UNatureSubsystem>()) { TWeakObjectPtr<UNatureSubsystem> Np = N; if (!TemperatureProvider) TemperatureProvider = [Np]() { return Np.IsValid() ? Np->GetTemperature() : 13.f; }; }
#endif
}
void UDinoFxSubsystem::Refresh(bool bForce) { if (bForce || EnvAge > 0.2f) { EnvNow = FDinoFxEnv::Read(GetWorld()); EnvAge = 0.f; } }
void UDinoFxSubsystem::Sprite(const FDinoSprite& S) { if (ADinoFxActor* A = Actor()) A->Sprites->Add(S); }
int32 UDinoFxSubsystem::NumSprites() const { return FxActor ? FxActor->Sprites->Num() : 0; }
int32 UDinoFxSubsystem::NumDebris() const { return FxActor ? FxActor->NumPieces() : 0; }
void UDinoFxSubsystem::ClearAll() { if (FxActor) FxActor->Clear(); Tremors.Reset(); for (FFlash& F : Flashes) if (F.Light.IsValid()) F.Light->DestroyComponent(); Flashes.Reset(); }

FVector UDinoFxSubsystem::RandDir(const FVector& Axis, float Cone) { return R.VRandCone(Axis.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector), FMath::DegreesToRadians(Cone)); }

bool UDinoFxSubsystem::CameraPos(FVector& Out) const
{
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (PC && PC->PlayerCameraManager) { Out = PC->PlayerCameraManager->GetCameraLocation(); return true; }
	return false;
}

float UDinoFxSubsystem::FloorAt(const FVector& P, FVector& OutN) const
{
	OutN = FVector::UpVector; FHitResult H;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(DinoFxFloor), false);
	if (GetWorld()->LineTraceSingleByChannel(H, P + FVector(0, 0, 60), P - FVector(0, 0, 900), ECC_WorldStatic, Q)) { OutN = H.ImpactNormal; return float(H.ImpactPoint.Z); }
	return float(P.Z);
}

void UDinoFxSubsystem::Piece(EDinoDebris Type, const FVector& P, const FVector& V, float Size, const FVector& Floor, const FVector& FloorN, float Life, const FLinearColor& Tint, float Cell)
{
	ADinoFxActor* A = Actor(); if (!A) return;
	FDinoPiece X; X.P = P; X.V = FVector3f(V); X.Size = Size; X.Age = 0; X.Life = Life; X.Floor = Floor; X.FloorN = FVector3f(FloorN); X.Seed = R.FRand();
	X.Q = FQuat4f(FVector3f(R.VRand()), R.FRandRange(0.f, 6.28f)); X.Drag = 0.35f; X.Flutter = 0.f;
	float Spin = 9.f;
	switch (Type)
	{
	case EDinoDebris::Leaf: X.Drag = 6.2f; X.Flutter = 95.f; Spin = 4.f; break;
	case EDinoDebris::Needle: X.Drag = 4.3f; X.Flutter = 30.f; Spin = 7.f; break;
	case EDinoDebris::Grass: X.Drag = 7.5f; X.Flutter = 45.f; Spin = 6.f; break;
	case EDinoDebris::Bark: X.Drag = 1.3f; X.Flutter = 12.f; Spin = 12.f; break;
	case EDinoDebris::Twig: X.Drag = 0.9f; Spin = 7.f; break;
	case EDinoDebris::Splinter: X.Drag = 1.1f; Spin = 20.f; break;
	case EDinoDebris::Snow: X.Drag = 1.1f; break;
	case EDinoDebris::Drop: case EDinoDebris::Blood: X.Drag = 0.5f; Spin = 0.f; break;
	default: break;
	}
	X.Spin = FVector3f(R.VRand()) * Spin * R.FRandRange(0.4f, 1.3f);
	A->AddPiece(Type, X, Tint, Cell);
}

void UDinoFxSubsystem::Clods(const FVector& P, const FVector& N, const FVector& Push, int32 Count, float Speed, float Size, float Cone, EDinoSurface S)
{
	const bool bSnow = S == EDinoSurface::Snow;
	const FLinearColor T = ClodTint(S, EnvNow);
	for (int32 i = 0; i < Count; ++i)
	{
		const float K = R.FRand(); const float Sz = Size * FMath::Lerp(0.22f, 1.f, K * K * K);
		const FVector D = RandDir(N, Cone);
		const FVector V = D * Speed * R.FRandRange(0.35f, 1.f) * (1.15f - 0.3f * K) + Push * R.FRandRange(0.2f, 1.f);
		const FVector Tg = FVector::VectorPlaneProject(R.VRand(), N) * Size * 1.6f;
		EDinoDebris Kind = bSnow ? EDinoDebris::Snow : EDinoDebris::Clod;
		if (S == EDinoSurface::Gravel || S == EDinoSurface::Rock || (IsSoil(S) && R.FRand() < 0.08f)) Kind = EDinoDebris::Pebble;
		Piece(Kind, P + Tg + N * Sz * 0.3f, V, Sz, P, N, R.FRandRange(7.f, 14.f), Kind == EDinoDebris::Clod ? T * R.FRandRange(0.75f, 1.2f) : FLinearColor::White * R.FRandRange(0.7f, 1.15f), R.FRand());
	}
}

// ------------------------------------------------------------------ recipes
void UDinoFxSubsystem::BulletImpact(const FVector& L, const FVector& N0, const FVector& BulletDir, EDinoSurface S, float EnergyJ)
{
	Refresh(); if (!Actor()) return;
	const FVector N = N0.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
	const float E = FMath::Clamp(FMath::Sqrt(FMath::Max(EnergyJ, 50.f) / 3500.f), 0.3f, 1.4f);
	const FVector Refl = FMath::GetReflectionVector(BulletDir.GetSafeNormal(), N);
	const FVector Ax = (N * 1.0 + Refl * 0.55).GetSafeNormal();
	const FLinearColor Tint = DustTint(S, EnvNow);
	const float Dry = S == EDinoSurface::Snow ? 1.f : FMath::Lerp(0.4f, 1.f, EnvNow.Dry());

	auto Burst = [&](float Size, float Life, float Alpha, const FLinearColor& C)
	{
		FDinoSprite B; B.Sheet = EDinoSheet::Burst; B.P = L - Ax * 2; B.Axis = FVector3f(Ax); B.Size0 = B.Size1 = Size; B.Life = Life; B.Alpha = Alpha; B.Tint = C; B.FadeIn = 0.f; B.FadeOut = 0.35f; B.WindK = 0.12f; B.Drag = 1.5f; B.Soft = 6.f; B.Seed = R.FRand(); Sprite(B);
	};
	auto Puffs = [&](int32 Num, float Size, float Life, float Alpha, float Speed, const FLinearColor& C)
	{
		for (int32 i = 0; i < Num; ++i)
		{
			FDinoSprite P; P.Sheet = EDinoSheet::Puff; P.Variant = R.RandHelper(4); P.P = L + Ax * Size * 0.12 + R.VRand() * Size * 0.08; P.V = FVector3f(RandDir(Ax, 40) * Speed * R.FRandRange(0.4f, 1.f)); P.Size0 = Size * 0.35f; P.Size1 = Size * R.FRandRange(0.9f, 1.4f);
			P.Life = Life * R.FRandRange(0.7f, 1.2f); P.Alpha = Alpha; P.Tint = C; P.Drag = 2.6f; P.Lift = -6.f; P.WindK = 0.8f; P.FadeIn = 0.04f; P.FadeOut = 0.2f; P.Rot = R.FRandRange(-0.5f, 0.5f); P.RotV = R.FRandRange(-0.2f, 0.2f); P.Soft = Size * 0.25f; P.Turb = 14; P.Seed = R.FRand(); Sprite(P);
		}
	};
	switch (S)
	{
	case EDinoSurface::Water:
		if (!(SplashSink && SplashSink(L, FVector(0, 0, 900 * E), 0.5f * E)))
		{
			Burst(95 * E, 0.95f, 0.85f, Tint);
			for (int32 i = 0; i < 60; ++i) Piece(EDinoDebris::Drop, L + R.VRand() * 3, RandDir(FVector::UpVector, R.FRand() < 0.6f ? 9.f : 50.f) * R.FRandRange(90.f, 460.f) * E, R.FRandRange(0.35f, 1.5f), L, FVector::UpVector, 2.f);
		}
		break;
	case EDinoSurface::Wood:
	{
		Burst(62 * E, 0.8f, 0.85f, Tint); Puffs(3, 42 * E, 2.6f, 0.4f, 110, Tint);
		for (int32 i = 0; i < 26; ++i) { const float K = R.FRand(); Piece(EDinoDebris::Splinter, L + N * 1.5, RandDir(Ax, 38) * R.FRandRange(150.f, 700.f) * E, FMath::Lerp(0.9f, 6.5f, K * K * K), L - FVector(0, 0, 120), FVector::UpVector, R.FRandRange(6.f, 12.f), FLinearColor::White * R.FRandRange(0.75f, 1.15f)); }
		for (int32 i = 0; i < 12; ++i) { const float K = R.FRand(); Piece(EDinoDebris::Bark, L + N * 1.5, RandDir(Ax, 55) * R.FRandRange(80.f, 420.f) * E, FMath::Lerp(1.f, 6.f, K * K), L - FVector(0, 0, 120), FVector::UpVector, R.FRandRange(6.f, 12.f)); }
		break;
	}
	case EDinoSurface::Flesh:
		Puffs(2, 24 * E, 0.9f, 0.32f, 90, FLinearColor(0.36f, 0.27f, 0.2f)); BloodSpray(L, Ax, 0.35f * E);
		break;
	case EDinoSurface::Armour:
		// A short spray of pale grit keeps the shield readable on a close-up.
		Puffs(2, 11 * E, .33f, .29f, 66, Tint);
		for (int32 i = 0; i < 5; ++i)
		{
			const FVector V = RandDir(Ax, 30) * R.FRandRange(90.f, 245.f) * E;
			Piece(EDinoDebris::Pebble, L + N, V, R.FRandRange(.42f, .88f),
				L - FVector(0, 0, 125), FVector::UpVector, .88f, FLinearColor(1.37f,1.22f,1.03f));
		}
		break;
	case EDinoSurface::Bone:
		Burst(34 * E, 0.5f, 0.6f, Tint); Puffs(2, 26 * E, 1.1f, 0.35f, 100, Tint);
		for (int32 i = 0; i < 8; ++i) Piece(EDinoDebris::Pebble, L, RandDir(Ax, 45) * R.FRandRange(150.f, 600.f), R.FRandRange(0.3f, 1.2f), L - FVector(0, 0, 150), FVector::UpVector, 5.f, FLinearColor(1.3f, 1.2f, 1.0f));
		break;
	case EDinoSurface::Rock: case EDinoSurface::Ice:
	{
		Burst(48 * E, 0.7f, 0.8f, Tint); Puffs(4, 55 * E, 3.2f, 0.42f, 150, Tint);
		for (int32 i = 0; i < 16; ++i) { const float K = R.FRand(); Piece(S == EDinoSurface::Ice ? EDinoDebris::Snow : EDinoDebris::Pebble, L, RandDir(Ax, 50) * R.FRandRange(200.f, 850.f) * E, FMath::Lerp(0.3f, 2.4f, K * K), L, N, 8.f, FLinearColor::White * R.FRandRange(0.8f, 1.3f)); }
		for (int32 i = 0; i < 5 && S == EDinoSurface::Rock; ++i)
		{
			FDinoSprite K; K.Sheet = EDinoSheet::Streak; K.P = L; K.V = FVector3f(RandDir(Ax, 45) * R.FRandRange(500.f, 1300.f)); K.Life = R.FRandRange(0.06f, 0.2f); K.Size0 = K.Size1 = 0.35f; K.Heat = 1.f; K.Alpha = 0.9f; K.Drag = 1.f; K.Lift = -900; K.WindK = 0.f; K.FadeIn = 0; Sprite(K);
		}
		break;
	}
	default:   // earth, grass, moss, gravel, snow
	{
		const bool bSnow = S == EDinoSurface::Snow;
		Burst(105 * E, bSnow ? 1.5f : 1.25f, 0.95f, Tint * (bSnow ? 1.f : 0.75f));
		Burst(68 * E, 0.9f, 0.85f, Tint * 0.6f);
		Puffs(bSnow ? 6 : 4, 85 * E, 3.4f, (bSnow ? 0.5f : 0.42f) * Dry, 130, Tint);
		Clods(L, Ax, FVector::ZeroVector, S == EDinoSurface::Gravel ? 40 : 58, 560 * E, bSnow ? 3.2f : 2.8f, 30, S);
		Clods(L, Ax, FVector::ZeroVector, 26, 240 * E, 1.6f, 65, S);
		if (S == EDinoSurface::Grass || S == EDinoSurface::Moss) for (int32 i = 0; i < 16; ++i) Piece(EDinoDebris::Grass, L, RandDir(Ax, 40) * R.FRandRange(250.f, 900.f), R.FRandRange(2.f, 7.f), L, N, 9.f, FLinearColor(1, 1, 1), EnvNow.GrassDry);
		if (S == EDinoSurface::ForestFloor) for (int32 i = 0; i < 26; ++i) Piece(EDinoDebris::Needle, L, RandDir(Ax, 45) * R.FRandRange(300.f, 1100.f), R.FRandRange(1.8f, 3.4f), L, N, 9.f);
		if (UDinoTrackSubsystem* T = GetWorld()->GetSubsystem<UDinoTrackSubsystem>()) T->AddCrater(L, N, 16.f * E, S);
		break;
	}
	}
}

void UDinoFxSubsystem::BloodSpray(const FVector& L, const FVector& Dir, float Amount)
{
	Refresh(); if (!Actor()) return;
	const float A = FMath::Clamp(Amount, 0.05f, 2.f); const FVector D = Dir.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
	for (int32 i = 0; i < 3; ++i)
	{   // a short fine mist, gone in half a second
		FDinoSprite P; P.Sheet = EDinoSheet::Puff; P.Variant = R.RandHelper(4); P.P = L + D * 3; P.V = FVector3f(RandDir(D, 22) * R.FRandRange(120.f, 330.f)); P.Size0 = 5; P.Size1 = R.FRandRange(26.f, 46.f) * FMath::Sqrt(A); P.Life = R.FRandRange(0.35f, 0.75f);
		P.Alpha = 0.34f; P.Tint = FLinearColor(0.20f, 0.012f, 0.010f); P.Drag = 5; P.Lift = -40; P.WindK = 0.8f; P.FadeIn = 0.02f; P.FadeOut = 0.1f; P.Rot = R.FRandRange(-3.f, 3.f); P.Soft = 5; P.Seed = R.FRand(); Sprite(P);
	}
	FVector FN; const float Z = FloorAt(L, FN); const FVector Fl(L.X, L.Y, Z);
	const int32 Num = FMath::Clamp(int32(20 * A), 4, 40);
	for (int32 i = 0; i < Num; ++i) { const float K = R.FRand(); Piece(EDinoDebris::Blood, L, RandDir(D, 26) * R.FRandRange(90.f, 520.f), FMath::Lerp(0.18f, 0.95f, K * K * K), Fl, FN, 3.f); }
	if (UDinoTrackSubsystem* T = GetWorld()->GetSubsystem<UDinoTrackSubsystem>())
		for (int32 i = 0; i < 2; ++i)
		{   // where the drops come down
			const FVector V = RandDir(D, 24) * R.FRandRange(120.f, 380.f); const double H = FMath::Max(1.0, L.Z - Z); const double t = (V.Z + FMath::Sqrt(V.Z * V.Z + 2 * 981 * H)) / 981;
			FDinoBloodMark M; M.Location = FVector(L.X + V.X * t, L.Y + V.Y * t, L.Z); FVector N2; M.Location.Z = FloorAt(M.Location, N2); M.Normal = N2; M.Amount = 2.5f * A * R.FRandRange(0.4f, 1.2f); T->AddBlood(M);
		}
}

void UDinoFxSubsystem::Dust(const FVector& L, const FVector& Vel, float Radius, EDinoSurface S)
{
	Refresh(); if (!Actor()) return;
	const float Dry = S == EDinoSurface::Snow ? 0.8f : EnvNow.Dry(); if (Dry < 0.05f) return;
	const float Sp = float(Vel.Size2D());
	const float K = (S == EDinoSurface::Grass || S == EDinoSurface::LakeBed || S == EDinoSurface::Gravel ? 1.f : S == EDinoSurface::Snow ? 0.9f : S == EDinoSurface::ForestFloor ? 0.55f : S == EDinoSurface::Moss ? 0.15f : 0.1f) * Dry;
	const int32 Num = FMath::Clamp(int32(3 + Radius * 0.05f), 3, 9);
	const FLinearColor T = DustTint(S, EnvNow);
	for (int32 i = 0; i < Num; ++i)
	{
		FDinoSprite P; P.Sheet = EDinoSheet::Puff; P.Variant = R.RandHelper(4);
		const FVector Off(R.FRandRange(-1, 1) * Radius * 0.7f, R.FRandRange(-1, 1) * Radius * 0.7f, 0);
		P.P = L + Off + FVector(0, 0, Radius * R.FRandRange(0.1f, 0.35f)); P.GroundZ = float(L.Z) + Radius * 0.12f;
		P.V = FVector3f(Off * R.FRandRange(1.2f, 2.4f) - Vel * R.FRandRange(0.02f, 0.16f) + FVector(0, 0, R.FRandRange(30.f, 110.f + Sp * 0.06f)));
		P.Size0 = Radius * R.FRandRange(0.5f, 0.8f); P.Size1 = Radius * R.FRandRange(1.8f, 3.3f); P.GrowPow = 0.42f; P.Life = R.FRandRange(2.4f, 5.6f); P.Alpha = 0.62f * K * R.FRandRange(0.6f, 1.f);
		P.Tint = T * R.FRandRange(0.88f, 1.1f); P.Drag = 1.9f; P.Lift = -7.f; P.WindK = 0.75f; P.Turb = 20; P.FadeIn = 0.05f; P.FadeOut = 0.12f; P.Rot = R.FRandRange(-0.6f, 0.6f); P.RotV = R.FRandRange(-0.12f, 0.12f); P.Soft = Radius * 0.55f; P.Seed = R.FRand();
		Sprite(P);
	}
}

void UDinoFxSubsystem::FootFall(const FVector& L, const FVector& Vel, EDinoSurface S, float Mass, float Impact)
{
	Refresh(); if (!Actor()) return;
	const float M = FMath::Pow(FMath::Clamp(Mass, 20.f, 10000.f) / 7000.f, 0.3333f);   // 1 = Tyrannosaurus, 0.22 = a man
	const float I = FMath::Clamp(Impact, 0.f, 1.5f), F = M * (0.35f + 0.65f * I);
	const float Foot = 42.f * M; const float Sp = float(Vel.Size2D());
	const FVector Dir = Vel.GetSafeNormal2D();
	FVector N = FVector::UpVector; if (Mass > 200) FloorAt(L, N);

	FVector Cam; const bool bCam = CameraPos(Cam); const float Dist = bCam ? float(FVector::Dist(Cam, L)) : 0.f;
	if (Mass > 900.f)
	{
		const float Str = FMath::Clamp(FMath::Pow(Mass / 7000.f, 0.8f) * (0.35f + 0.65f * I), 0.f, 1.5f);
		if (!bCam || Dist < 9000.f) Tremors.Add({ L, Str, 0.f });
		if (TremorSink) TremorSink(L, FMath::Min(1.f, Str));
		if (Mass > 3000.f && I > 0.25f && (S == EDinoSurface::ForestFloor || S == EDinoSurface::Moss || S == EDinoSurface::Mud) && Dist < 3500.f && R.FRand() < 0.5f * I + 0.15f)
			FallingNeedles(bCam && Dist < 1800.f ? (Cam + L) * 0.5 : L, 700.f, 0.35f * Str);
	}
	if (Dist > 14000.f || F < 0.06f) return;
	const float Lod = Dist > 6000.f ? 0.35f : 1.f;
	const FVector Push = Dir * FMath::Min(Sp, 900.f) * 0.28f;
	if (S == EDinoSurface::Water)
	{
		if (SplashSink && SplashSink(L, Vel, F)) return;
		for (int32 i = 0; i < int32(50 * F * Lod); ++i) Piece(EDinoDebris::Drop, L + FVector(R.FRandRange(-1, 1), R.FRandRange(-1, 1), 0) * Foot * 0.5, RandDir(FVector::UpVector, 60) * R.FRandRange(80.f, 330.f) * (0.5f + I) + Push, R.FRandRange(0.4f, 1.9f), L, FVector::UpVector, 2.f);
		return;
	}
	const float Run = FMath::Clamp((Sp - 180.f) / 600.f, 0.f, 1.f);
	if (S == EDinoSurface::Snow)
	{
		Clods(L, N, Push, int32((10 + 34 * Run) * F * Lod), 130 + 300 * F * (0.4f + Run), 1.5f + 6.f * M, 62, S);
		Dust(L, Vel, Foot * (0.8f + 0.9f * Run) * FMath::Sqrt(F), S);
		return;
	}
	const float Wet = FMath::Max(EnvNow.Wetness, S == EDinoSurface::Mud ? 0.6f : 0.f);
	Clods(L + N * 2, N, Push, int32((3 + 40 * Run) * F * Lod), 90 + 330 * F * (0.3f + Run), 1.0f + 5.5f * M, 58, S);
	if (S == EDinoSurface::Mud && Wet > 0.4f)      // drops of dirty water squeezed out at the sides
		for (int32 i = 0; i < int32((8 + 26 * Run) * F * Lod); ++i) { const FVector O = FVector::VectorPlaneProject(R.VRand(), N).GetSafeNormal(); Piece(EDinoDebris::Drop, L + O * Foot * 0.55, (O * R.FRandRange(60.f, 260.f) + N * R.FRandRange(60.f, 230.f)) * (0.5f + 0.7f * F) + Push * 0.5, R.FRandRange(0.35f, 1.3f), L, N, 2.f, FLinearColor(0.5f, 0.38f, 0.27f), 1.f); }
	if (S == EDinoSurface::ForestFloor || S == EDinoSurface::Moss) for (int32 i = 0; i < int32((4 + 16 * Run) * F * Lod); ++i) Piece(EDinoDebris::Needle, L + R.VRand() * Foot * 0.5, RandDir(N, 65) * R.FRandRange(80.f, 420.f) * (0.5f + Run) + Push, R.FRandRange(1.8f, 3.2f), L, N, 8.f);
	if (S == EDinoSurface::Grass && Run > 0.2f) for (int32 i = 0; i < int32(14 * F * Run * Lod) + 1; ++i) Piece(EDinoDebris::Grass, L + R.VRand() * Foot * 0.5, RandDir(N, 60) * R.FRandRange(150.f, 520.f) + Push, R.FRandRange(4.f, 11.f), L, N, 8.f, FLinearColor::White, EnvNow.GrassDry);
	if (I * F > 0.12f) Dust(L, Vel, Foot * (0.55f + 0.55f * F + 0.9f * Run * F), S);
}

void UDinoFxSubsystem::Breath(const FVector& Nose, const FVector& Dir, float Litres)
{
	Refresh(); if (!Actor()) return;
	const float T = TemperatureProvider ? TemperatureProvider() : (EnvNow.SnowCover > 0.05f ? -6.f : EnvNow.Frost > 0.05f ? -1.f : 13.f);
	const float Cold = FMath::Clamp((9.f - T) / 13.f, 0.f, 1.f); if (Cold <= 0.02f) return;
	const FVector D = Dir.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector); const float S = 26.f * FMath::Pow(FMath::Max(0.3f, Litres), 0.36f);   // a man 0.6 l: 22 cm, Tyrannosaurus 90 l: 131 cm
	FDinoSprite B; B.Sheet = EDinoSheet::Breath; B.P = Nose; B.Axis = FVector3f(D); B.Size0 = S * 1.15f; B.Size1 = S * 1.5f; B.GrowPow = 1.f; B.Life = 2.6f + 0.4f * Cold; B.Alpha = 0.78f * Cold; B.FadeIn = 0.f; B.FadeOut = 0.45f; B.Tint = FLinearColor(0.95f, 0.96f, 0.98f); B.V = FVector3f(D * S * 0.12); B.Drag = 1.2f; B.WindK = 0.35f; B.Lift = 3; B.Soft = 8; B.Seed = R.FRand(); Sprite(B);
	for (int32 i = 0; i < 3; ++i)
	{   // what is left drifts away and thins out
		FDinoSprite P; P.Sheet = EDinoSheet::Puff; P.Variant = R.RandHelper(4); P.Delay = 0.55f + 0.3f * i; P.P = Nose + D * S * (0.5f + 0.13f * i); P.V = FVector3f(D * S * R.FRandRange(0.35f, 0.7f)); P.Size0 = S * 0.4f; P.Size1 = S * R.FRandRange(0.9f, 1.3f); P.Life = R.FRandRange(1.8f, 3.2f) * (0.6f + 0.6f * Cold); P.Alpha = 0.3f * Cold; P.Tint = B.Tint; P.Drag = 1.5f; P.Lift = 5; P.WindK = 0.7f; P.Turb = 8; P.FadeIn = 0.15f; P.FadeOut = 0.25f; P.Rot = R.FRandRange(-3.f, 3.f); P.Soft = 14; P.Seed = R.FRand(); Sprite(P);
	}
}

void UDinoFxSubsystem::MuzzleBlast(const FTransform& Muzzle, float Smoke)
{
	Refresh(); ADinoFxActor* A = Actor(); if (!A) return;
	const FVector P = Muzzle.GetLocation(), D = Muzzle.GetUnitAxis(EAxis::X);
	const float Dark = 1.f - EnvNow.Daylight, Damp = FMath::Clamp(0.5f + 0.5f * EnvNow.Wetness + 0.4f * EnvNow.Frost, 0.f, 1.f);
	// Through the scope 4 to 15 degrees see the muzzle: one jet, a needle or a puff of dust there would fill the whole lens, in a real glass it is only a breath of haze.
	const bool bGlass = Smoke < 0.5f;
	const float Thin = Smoke * FMath::Lerp(1.f, 0.55f, Dark);          // without sun on it smoke hardly shows
	const FLinearColor Grey(0.44f, 0.45f, 0.47f);
	const float Frame = FMath::Clamp(float(FApp::GetDeltaTime()), 1.f / 120.f, 1.f / 20.f);
	if (!bGlass)
	{
		FDinoSprite J; J.Sheet = EDinoSheet::Muzzle; J.P = P; J.Axis = FVector3f(D); J.Size0 = 85; J.Size1 = 125; J.GrowPow = 0.6f; J.Life = 0.75f; J.Alpha = 0.24f * Thin; J.FadeIn = 0; J.FadeOut = 0.25f; J.Tint = Grey; J.Drag = 1; J.WindK = 0.25f; J.Soft = 10; J.Seed = R.FRand(); Sprite(J);
	}
	for (int32 i = 0; i < (bGlass ? 3 : 5); ++i)
	{   // modern powder: a thin grey breath, gone after a second and a half
		FDinoSprite S; S.Sheet = EDinoSheet::Puff; S.Variant = R.RandHelper(4); S.Delay = 0.05f + 0.07f * i; S.P = P + D * (12.f + 16.f * i) + R.VRand() * 3; S.V = FVector3f(D * R.FRandRange(25.f, 110.f) + FVector(0, 0, R.FRandRange(2.f, 14.f))); S.Size0 = 12; S.Size1 = R.FRandRange(45.f, 75.f); S.GrowPow = 0.6f; S.Life = R.FRandRange(0.8f, 1.35f) * (0.9f + 0.2f * Damp); S.Alpha = 0.085f * (0.7f + 0.5f * Damp) * Thin; S.Tint = Grey; S.Drag = 1.6f; S.Lift = 5; S.WindK = 0.8f; S.Turb = 9; S.FadeIn = 0.1f; S.FadeOut = 0.15f; S.Rot = R.FRandRange(-3.f, 3.f); S.RotV = R.FRandRange(-0.2f, 0.2f); S.Soft = 18; S.Seed = R.FRand(); Sprite(S);
	}
	if (!bGlass)
	{
		for (int32 i = 0; i < 3; ++i)
		{   // the flash: two pictures at any frame rate, small by day
			FDinoSprite F; F.Sheet = EDinoSheet::Dot; F.P = P + D * (4.f + 7.f * i); F.Size0 = (13.f - 3 * i) * (0.6f + 0.7f * Dark); F.Size1 = F.Size0 * 1.3f; F.Life = 2.5f * Frame; F.Alpha = 0.7f; F.Heat = 0.65f + 0.35f * Dark; F.FadeIn = 0; F.FadeOut = 0.4f; F.WindK = 0; F.Soft = 2; Sprite(F);
		}
		for (int32 i = 0; i < 7; ++i)
		{
			FDinoSprite K; K.Sheet = EDinoSheet::Streak; K.P = P + D * 5; K.V = FVector3f(RandDir(D, 14) * R.FRandRange(600.f, 2200.f)); K.Life = R.FRandRange(0.03f, 0.1f); K.Size0 = K.Size1 = 0.22f; K.Heat = 1; K.Alpha = 0.7f; K.Drag = 6; K.WindK = 0; K.FadeIn = 0; Sprite(K);
		}
	}
	// The light of the flash touches only solid things, directly: fog, smoke and the bounced light of Lumen remember it for half a second, at night that was a glowing grey wall in the lens.
	const float Candela = FMath::Lerp(500.f, 90.f, Dark) * (bGlass ? 0.3f : 1.f);
	UPointLightComponent* L = NewObject<UPointLightComponent>(A, NAME_None, RF_Transient);
	L->SetMobility(EComponentMobility::Movable); L->bUseInverseSquaredFalloff = true; L->IntensityUnits = ELightUnits::Candelas; L->SetIntensity(Candela); L->SetAttenuationRadius(1400); L->SetLightColor(FLinearColor(1.f, 0.62f, 0.3f)); L->SetCastShadows(Dark > 0.4f && !bGlass);
	L->SetVolumetricScatteringIntensity(0.f); L->SetIndirectLightingIntensity(0.f); L->SetAffectTranslucentLighting(false); L->SetWorldLocation(P + D * 18); L->RegisterComponent();
	Flashes.Add({ L, 0.f, 0.034f, Candela });
	if (bGlass) return;
	// lying down: the blast lifts dust and needles from the ground in front
	FVector FN; const float Z = FloorAt(P, FN); const float H = float(P.Z) - Z;
	if (H < 70.f && H > -5.f) { const FVector G(P.X + D.X * 45, P.Y + D.Y * 45, Z); Dust(G, D * 300, 34.f * (1.3f - H / 70.f), EnvNow.SnowCover > 0.3f ? EDinoSurface::Snow : EDinoSurface::Grass); for (int32 i = 0; i < 18; ++i) Piece(EDinoDebris::Needle, G + R.VRand() * 25, RandDir(D + FVector(0, 0, 0.5), 40) * R.FRandRange(80.f, 350.f), R.FRandRange(1.5f, 3.f), G, FN, 7.f); }
}

void UDinoFxSubsystem::Debris(const FVector& L, const FVector& Dir, float Amount, bool bBark)
{
	Refresh(); if (!Actor()) return;
	const float A = FMath::Clamp(Amount, 0.05f, 2.f); FVector N; const float Z = FloorAt(L, N); const FVector Fl(L.X, L.Y, Z); const FVector D = Dir.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
	if (bBark)
	{
		for (int32 i = 0; i < int32(34 * A); ++i) { const float K = R.FRand(); Piece(EDinoDebris::Bark, L + FVector::VectorPlaneProject(R.VRand(), D) * 28 * A, (RandDir(D, 60) * R.FRandRange(60.f, 420.f) + FVector(0, 0, 60)) * (0.6f + 0.4f * A), FMath::Lerp(1.5f, 13.f, K * K), Fl, N, R.FRandRange(9.f, 16.f)); }
		for (int32 i = 0; i < int32(22 * A); ++i) Piece(EDinoDebris::Splinter, L + R.VRand() * 14, RandDir(D, 50) * R.FRandRange(100.f, 520.f), R.FRandRange(1.f, 8.f), Fl, N, R.FRandRange(9.f, 16.f));
		for (int32 i = 0; i < 5; ++i) { FDinoSprite P; P.Sheet = EDinoSheet::Puff; P.Variant = R.RandHelper(4); P.P = L + R.VRand() * 15; P.V = FVector3f(RandDir(D, 60) * R.FRandRange(40.f, 160.f)); P.Size0 = 25; P.Size1 = 95 * FMath::Sqrt(A); P.Life = R.FRandRange(1.6f, 3.4f); P.Alpha = 0.34f * FMath::Lerp(0.4f, 1.f, EnvNow.Dry()); P.Tint = FLinearColor(0.33f, 0.22f, 0.145f); P.Drag = 2.2f; P.Lift = -9; P.FadeOut = 0.15f; P.Rot = R.FRandRange(-3.f, 3.f); P.Soft = 25; P.Turb = 12; P.Seed = R.FRand(); Sprite(P); }
		return;
	}
	const int32 Leaves = int32(26 * A * (1.f - 0.85f * EnvNow.LeafFall));
	for (int32 i = 0; i < Leaves; ++i) Piece(EDinoDebris::Leaf, L + R.VRand() * 60 * FMath::Sqrt(A), D * R.FRandRange(20.f, 260.f) + R.VRand() * 130, R.FRandRange(3.f, 7.f), Fl, N, R.FRandRange(7.f, 14.f), FLinearColor::White * R.FRandRange(0.8f, 1.15f), float(R.RandHelper(12)) + (R.FRand() < EnvNow.AutumnTint ? 100.f : 0.f));
	for (int32 i = 0; i < int32(6 * A); ++i) Piece(EDinoDebris::Twig, L + R.VRand() * 45 * FMath::Sqrt(A), D * R.FRandRange(40.f, 260.f) + R.VRand() * 120 + FVector(0, 0, 60), R.FRandRange(5.f, 24.f), Fl, N, R.FRandRange(10.f, 18.f));
	for (int32 i = 0; i < int32(26 * A); ++i) Piece(EDinoDebris::Needle, L + R.VRand() * 70 * FMath::Sqrt(A), D * R.FRandRange(10.f, 180.f) + R.VRand() * 90, R.FRandRange(1.8f, 3.4f), Fl, N, R.FRandRange(7.f, 12.f));
	if (EnvNow.Wetness > 0.35f) for (int32 i = 0; i < int32(40 * A * EnvNow.Wetness); ++i) Piece(EDinoDebris::Drop, L + R.VRand() * 80, D * R.FRandRange(10.f, 220.f) + R.VRand() * 110, R.FRandRange(0.2f, 0.65f), Fl, N, 2.5f);
	if (EnvNow.SnowCover > 0.3f)
	{
		for (int32 i = 0; i < int32(26 * A); ++i) Piece(EDinoDebris::Snow, L + R.VRand() * 80, R.VRand() * 60, R.FRandRange(0.8f, 5.f), Fl, N, 9.f);
		Dust(FVector(L.X, L.Y, L.Z - 20), FVector::ZeroVector, 70 * FMath::Sqrt(A), EDinoSurface::Snow);
	}
}

void UDinoFxSubsystem::DryGrassPinch(const FVector& Hand)
{
	Refresh(); if (!Actor()) return;
	FVector N; const float Z = FloorAt(Hand, N); const FVector Fl(Hand.X, Hand.Y, Z);
	for (int32 i = 0; i < 46; ++i)
	{
		const float K = R.FRand();
		Piece(EDinoDebris::Grass, Hand + FVector(R.FRandRange(-2.2f, 2.2f), R.FRandRange(-2.2f, 2.2f), R.FRandRange(-9.f, 3.f)), FVector(R.FRandRange(-14.f, 14.f), R.FRandRange(-14.f, 14.f), R.FRandRange(-70.f, 10.f)), FMath::Lerp(0.5f, 2.6f, K * K), Fl, N, 7.f, FLinearColor::White * R.FRandRange(0.8f, 1.2f), 1.f);
	}
	Motes(Hand - FVector(0, 0, 5), 5.f, 24, 3.f);
}

void UDinoFxSubsystem::FallingNeedles(const FVector& C, float Radius, float Amount)
{
	Refresh(); if (!Actor()) return;
	FVector N; const float Z = FloorAt(C, N); const FVector Fl(C.X, C.Y, Z); const int32 Num = FMath::Clamp(int32(90 * Amount), 4, 200);
	for (int32 i = 0; i < Num; ++i)
	{
		const float A = R.FRandRange(0.f, 6.283f), Q = FMath::Sqrt(R.FRand()) * Radius; const FVector P(C.X + FMath::Cos(A) * Q, C.Y + FMath::Sin(A) * Q, Z + R.FRandRange(260.f, 900.f));
		const float K = R.FRand();
		if (K < 0.86f) Piece(EDinoDebris::Needle, P, FVector(0, 0, -120), R.FRandRange(1.6f, 3.4f), Fl, N, 13.f);
		else if (K < 0.95f) Piece(EDinoDebris::Twig, P, FVector(0, 0, -200), R.FRandRange(2.f, 7.f), Fl, N, 13.f);
		else Piece(EDinoDebris::Leaf, P, FVector(0, 0, -80), R.FRandRange(2.f, 4.f), Fl, N, 13.f, FLinearColor(0.9f, 0.8f, 0.6f), 100.f + R.RandHelper(12));
	}
	if (EnvNow.Wetness > 0.35f) for (int32 i = 0; i < Num / 2; ++i) { const float A = R.FRandRange(0.f, 6.283f), Q = FMath::Sqrt(R.FRand()) * Radius; Piece(EDinoDebris::Drop, FVector(C.X + FMath::Cos(A) * Q, C.Y + FMath::Sin(A) * Q, Z + R.FRandRange(260.f, 900.f)), FVector(0, 0, -250), R.FRandRange(0.25f, 0.6f), Fl, N, 3.f); }
	if (EnvNow.SnowCover > 0.3f) for (int32 i = 0; i < 3; ++i) { const FVector P(C.X + R.FRandRange(-0.7f, 0.7f) * Radius, C.Y + R.FRandRange(-0.7f, 0.7f) * Radius, Z + 350); Dust(P, FVector(0, 0, -100), 55, EDinoSurface::Snow); }
}

void UDinoFxSubsystem::Motes(const FVector& C, float Radius, int32 Count, float Seconds)
{
	if (!Actor()) return;
	for (int32 i = 0; i < Count; ++i)
	{
		FDinoSprite S; S.Sheet = EDinoSheet::Dot; S.P = C + R.VRand() * Radius * FMath::Pow(R.FRand(), 0.4f); S.V = FVector3f(R.VRand() * 6); S.Life = Seconds * R.FRandRange(0.6f, 1.2f); const float K = R.FRand(); S.Size0 = S.Size1 = FMath::Lerp(0.09f, 0.34f, K * K * K); S.Alpha = R.FRandRange(0.35f, 0.9f); S.Tint = FLinearColor(0.75f, 0.68f, 0.55f); S.Drag = 1.6f; S.Lift = -3; S.WindK = 0.4f; S.Turb = 9; S.FadeIn = 0.15f; S.FadeOut = 0.6f; S.Soft = 1; S.Seed = R.FRand(); Sprite(S);
	}
}

void UDinoFxSubsystem::SetFlies(const void* Key, const FVector& C, const FVector& Extent, int32 Count)
{
	ADinoFxActor* A = Actor(); if (!A) return;
	A->Swarms.RemoveAll([Key](const FDinoSwarm& S) { return S.Key == Key; });
	if (Count > 0) { FDinoSwarm S; S.Key = Key; S.C = C; S.E = Extent; S.Want = Count; A->Swarms.Add(S); }
}

// ------------------------------------------------------------------ tremble
float UDinoFxSubsystem::TremorAt(const FVector& P) const
{
	float S = 0.f;
	for (const FTremor& T : Tremors) { const float D = float(FVector::Dist(T.P, P)) * 0.01f; const float t = T.Age - D / 120.f; if (t < 0.f) continue; S += T.Strength / (1.f + FMath::Pow(D / 7.f, 1.7f)) * FMath::Exp(-t * 6.5f); }
	return S;
}
void UDinoFxSubsystem::TremorOffset(const FVector& P, FVector& O, FRotator& Rot) const
{
	O = FVector::ZeroVector; Rot = FRotator::ZeroRotator;
	for (const FTremor& T : Tremors)
	{
		const float D = float(FVector::Dist(T.P, P)) * 0.01f, t = T.Age - D / 120.f; if (t < 0.f) continue;     // the ground wave runs 120 m/s
		const float A = T.Strength / (1.f + FMath::Pow(D / 7.f, 1.7f)) * FMath::Exp(-t * 6.5f) * FMath::Min(1.f, t * 40.f);
		const float H = FMath::Frac(float(T.P.X) * 0.137f + float(T.P.Y) * 0.071f) * 6.28f;
		O.Z += -A * 1.1f * FMath::Sin(t * 47.f); O.Y += A * 0.35f * FMath::Sin(t * 39.f + H);
		Rot.Pitch += A * 0.20f * FMath::Sin(t * 41.f + 0.6f); Rot.Roll += A * 0.13f * FMath::Sin(t * 33.f + H);
	}
}
bool UDinoTremorModifier::ModifyCamera(float, FMinimalViewInfo& V)
{
	if (const UDinoFxSubsystem* F = CameraOwner ? CameraOwner->GetWorld()->GetSubsystem<UDinoFxSubsystem>() : nullptr)
	{
		FVector O; FRotator Q; F->TremorOffset(V.Location, O, Q); const float K = FMath::Clamp(V.FOV / 65.f, 0.1f, 1.f);   // a scope would magnify the angles
		V.Location += V.Rotation.RotateVector(O); V.Rotation += Q * K;
	}
	return false;
}

void UDinoFxSubsystem::Advance(float Dt)
{
	EnvAge += Dt; Refresh();
	for (int32 i = Tremors.Num() - 1; i >= 0; --i) if ((Tremors[i].Age += Dt) > 2.f) Tremors.RemoveAtSwap(i);
	for (int32 i = Flashes.Num() - 1; i >= 0; --i)
	{
		FFlash& F = Flashes[i]; F.Age += FMath::Max(Dt, FMath::Min(float(FApp::GetDeltaTime()), 0.1f)); ++F.Shown;      // real time: the bullet camera slows the world down
		if (!F.Light.IsValid() || (F.Shown > 2 && F.Age > F.Life)) { if (F.Light.IsValid()) F.Light->DestroyComponent(); Flashes.RemoveAtSwap(i); }
		else F.Light->SetIntensity(F.Peak * (F.Shown < 2 ? 1.f : 0.3f));
	}
	if (Tremors.Num())
	{   // the water in footprints trembles (MPC_Fx.Tremor: place, strength, age)
		const FTremor& T = Tremors.Last(); if (UMaterialParameterCollection* C = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Fx/MPC_Fx.MPC_Fx"), nullptr, LOAD_NoWarn | LOAD_Quiet))
			if (UMaterialParameterCollectionInstance* I = GetWorld()->GetParameterCollectionInstance(C)) { FVector Cam = T.P; CameraPos(Cam); const float D = float(FVector::Dist(Cam, T.P)) * 0.01f; I->SetVectorParameterValue(TEXT("Tremor"), FLinearColor(T.P.X, T.P.Y, T.Strength / (1.f + FMath::Pow(D / 14.f, 1.5f)), T.Age)); }
	}
	if (!FxActor) return;
	const UDinoStimulusSubsystem* St = GetWorld()->GetSubsystem<UDinoStimulusSubsystem>(); const bool bLocal = St && St->WindProvider;
	const FVector W = EnvNow.Wind * 0.45;                    // near the ground
	FxActor->Sprites->Simulate(Dt, [&](const FVector& P) { return bLocal ? St->WindAt(P) * 45.0 : W; });
	FxActor->Simulate(Dt, W, R);
}

void UDinoFxSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	Advance(FMath::Min(Dt, 0.1f));
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
		if (PC->PlayerCameraManager && Tremors.Num() && !PC->PlayerCameraManager->FindCameraModifierByClass(UDinoTremorModifier::StaticClass()))
			PC->PlayerCameraManager->AddNewCameraModifier(UDinoTremorModifier::StaticClass());
}
