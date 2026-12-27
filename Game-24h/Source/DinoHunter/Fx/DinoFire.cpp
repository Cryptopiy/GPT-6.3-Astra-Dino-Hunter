#include "Fx/DinoFire.h"
#include "Fx/DinoFx.h"
#include "Fx/DinoFxSprites.h"
#include "Components/PointLightComponent.h"
#include "Engine/World.h"

UDinoFireComponent::UDinoFireComponent() { PrimaryComponentTick.bCanEverTick = true; SetMobility(EComponentMobility::Movable); }
void UDinoFireComponent::OnUnregister() { if (Light) { Light->DestroyComponent(); Light = nullptr; } Super::OnUnregister(); }
void UDinoFireComponent::TickComponent(float Dt, ELevelTick T, FActorComponentTickFunction* F) { Super::TickComponent(Dt, T, F); if (GetWorld() && GetWorld()->IsGameWorld()) Advance(FMath::Min(Dt, 0.1f)); }

void UDinoFireComponent::Spark(float Speed)
{
	UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this); if (!Fx) return;
	FDinoSprite S; S.Sheet = EDinoSheet::Streak; const float A = R.FRandRange(0.f, 6.283f), Q = R.FRand() * Radius * 0.8f;
	S.P = GetComponentLocation() + FVector(FMath::Cos(A) * Q, FMath::Sin(A) * Q, R.FRandRange(6.f, 34.f)); S.V = FVector3f(R.FRandRange(-40.f, 40.f), R.FRandRange(-40.f, 40.f), Speed * R.FRandRange(0.6f, 1.3f));
	S.Life = R.FRandRange(0.7f, 2.6f); S.Size0 = R.FRandRange(0.16f, 0.4f); S.Size1 = S.Size0 * 0.4f; S.Alpha = 1.f; S.Heat = R.FRandRange(0.45f, 1.f); S.Drag = 1.5f; S.Lift = R.FRandRange(40.f, 160.f); S.WindK = 0.8f; S.Turb = 110; S.FadeIn = 0.02f; S.FadeOut = 0.55f; S.Soft = 1; S.Seed = R.FRand();
	Fx->Sprite(S);
}
void UDinoFireComponent::Poke(float Amount) { for (int32 i = 0; i < int32(60 * Amount); ++i) Spark(R.FRandRange(120.f, 330.f)); }

void UDinoFireComponent::Advance(float Dt)
{
	UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this); if (!Fx) return;
	Clock += Dt; const FVector C = GetComponentLocation(); const FVector Wind = Fx->Env().Wind;
	const float St = FMath::Clamp(Strength, 0.f, 1.5f);
	const FVector Lean = (FVector::UpVector + Wind.GetClampedToMaxSize(500) * 0.0011).GetSafeNormal();
	// flames: five places, each always has two sheets that relieve each other
	const float Rate = 3.1f;
	FlameDebt += Dt * Rate * FMath::Min(1.f, St * 2.f); int32 N = int32(FlameDebt); FlameDebt -= N; if (bFirst) { N = 7; bFirst = false; }
	for (int32 i = 0; i < N && St > 0.05f; ++i)
	{
		const int32 k = Slot++ % 5; const float A = k * 1.2566f + 0.4f, Q = k == 0 ? 0.f : Radius * R.FRandRange(0.35f, 0.62f); FDinoSprite S; S.Sheet = EDinoSheet::Flame;
		S.P = C + FVector(FMath::Cos(A) * Q, FMath::Sin(A) * Q, R.FRandRange(-3.f, 3.f)); S.Axis = FVector3f((Lean + FVector(FMath::Cos(A), FMath::Sin(A), 0) * (k ? 0.10 : 0)).GetSafeNormal());
		const float H = Radius * (k == 0 ? 5.0f : R.FRandRange(2.5f, 4.0f)) * (0.45f + 0.55f * St); S.Size0 = S.Size1 = H; S.Life = R.FRandRange(1.5f, 2.3f); S.FadeIn = 0.22f; S.FadeOut = 0.7f; S.FrameRate = R.FRandRange(27.f, 34.f) * FMath::Sqrt(110.f / FMath::Max(40.f, H)); S.Seed = R.FRand(); S.WindK = 0; S.Heat = 1.f; S.Alpha = 0.75f; S.Soft = 5;
		Fx->Sprite(S);
	}
	if (bSmoke)
	{
		SmokeDebt += Dt * (2.2f + 1.5f * St);
		for (; SmokeDebt > 1.f; SmokeDebt -= 1.f)
		{
			FDinoSprite S; S.Sheet = EDinoSheet::Puff; S.Variant = R.RandHelper(4); S.P = C + Lean * Radius * R.FRandRange(2.4f, 3.4f) + R.VRand() * 7; S.V = FVector3f(FVector(0, 0, R.FRandRange(70.f, 110.f))); S.Size0 = Radius * 0.9f; S.Size1 = R.FRandRange(190.f, 330.f); S.GrowPow = 0.85f; S.Life = R.FRandRange(5.f, 9.f); S.Alpha = 0.15f * (St > 0.05f ? 1.f : 0.5f); S.Tint = FLinearColor(0.42f, 0.42f, 0.43f); S.Drag = 0.5f; S.Lift = 30; S.WindK = 0.95f; S.Turb = 32; S.FadeIn = 0.16f; S.FadeOut = 0.22f; S.Rot = R.FRandRange(-3.f, 3.f); S.RotV = R.FRandRange(-0.25f, 0.25f); S.Soft = 25; S.Seed = R.FRand(); Fx->Sprite(S);
		}
	}
	SparkDebt += Dt * 7.f * St * (R.FRand() < 0.05f ? 6.f : 0.8f); for (; SparkDebt > 1.f; SparkDebt -= 1.f) Spark(R.FRandRange(70.f, 200.f));
	// light: slow breathing plus quick licks
	auto Nz = [](float x) { const float i = FMath::FloorToFloat(x), f = FMath::SmoothStep(0.f, 1.f, x - i); auto H = [](float n) { return FMath::Frac(FMath::Sin(n * 127.1f) * 43758.55f); }; return FMath::Lerp(H(i), H(i + 1), f); };
	FlickerNow = (0.55f + 0.32f * Nz(Clock * 2.3f) + 0.22f * Nz(Clock * 7.1f + 40) + 0.12f * Nz(Clock * 17.f + 80)) * (0.12f + 0.88f * St);
	if (!Light)
	{
		Light = NewObject<UPointLightComponent>(GetOwner(), NAME_None, RF_Transient); Light->SetMobility(EComponentMobility::Movable); Light->IntensityUnits = ELightUnits::Candelas; Light->SetAttenuationRadius(2200); Light->SetLightColor(FLinearColor(1.f, 0.44f, 0.135f)); Light->SetSourceRadius(9); Light->SetSoftSourceRadius(14); Light->SetCastShadows(true); Light->SetVolumetricScatteringIntensity(0.6f); Light->RegisterComponent();
	}
	Light->SetWorldLocation(C + Lean * Radius * 1.25 + FVector(4.0 * (Nz(Clock * 5.3f) - 0.5), 4.0 * (Nz(Clock * 4.7f + 9) - 0.5), 5.0 * (Nz(Clock * 6.1f + 21) - 0.5)));
	Light->SetIntensity(LightCandela * FlickerNow);
}
