#include "DinoHunterCharacter.h"
#include "DinoLanguage.h"
#include "DinoAnimal.h"
#include "DinoAudio.h"
#include "DinoAutoPlayer.h"
#include "DinoBallistics.h"
#include "DinoDirector.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoGameUtil.h"
#include "DinoPopulation.h"
#include "DinoRifle.h"
#include "DinoSettings.h"
#include "DinoStandIn.h"
#include "DinoWorldMap.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SpotLightComponent.h"
#include "Engine/HitResult.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

namespace
{
	constexpr float BodyRadius = 28.f, StepUp = 45.f, StandEye = 168.f, CrouchEye = 104.f, ProneEye = 36.f, SwimDepth = 138.f;

	TAutoConsoleVariable<float> CVarWalk(TEXT("dino.Walk"), 215.f, TEXT("Walking speed of the hunter, cm/s"));
	TAutoConsoleVariable<float> CVarSprint(TEXT("dino.Sprint"), 530.f, TEXT("Sprint speed, cm/s"));
	TAutoConsoleVariable<float> CVarBob(TEXT("dino.Bob"), 1.f, TEXT("Scale of the head motion while walking"));
	TAutoConsoleVariable<float> CVarTorch(TEXT("dino.TorchCandela"), 260.f, TEXT("Brightness of the hand lamp"));

	template <typename T> T* Sub(const AActor* A) { return A->GetWorld() ? A->GetWorld()->GetSubsystem<T>() : nullptr; }
	// The audio branch brings its own calls for the hunter; until it is merged the general ones serve.
	template <typename T> void HunterStep(T& A, EDinoSurface S, const FVector& P, float V)
	{
		if constexpr (requires { A.PlayHunterStep(S, V); }) A.PlayHunterStep(S, V);
		else A.PlayStep(S, 85.f, P, V);
	}
	template <typename T> void BreathSound(T& A, float Tired)
	{
		if constexpr (!requires { A.SetBreathing(0.f, false, 1.f); }) if (Tired > 0.3f) A.Play2D(TEXT("breath_run"), Tired);
	}
	template <typename T> void BreathState(T& A, float Tired, bool bHold, float Left)
	{
		if constexpr (requires { A.SetBreathing(Tired, bHold, Left); }) A.SetBreathing(Tired, bHold, Left);
	}
	template <typename T> void TellWeakness(T* P, float Hurt)
	{
		if constexpr (requires { P->HunterHurt = Hurt; }) if (P) P->HunterHurt = Hurt;
	}
	bool IceCarries(const FDinoEnvState& E, float DepthCm) { return E.Ice > 0.55f && DepthCm < 170.f; }
}

ADinoHunterCharacter::ADinoHunterCharacter()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	Capsule = CreateDefaultSubobject<UCapsuleComponent>(TEXT("Capsule"));
	Capsule->InitCapsuleSize(BodyRadius, 88.f);
	Capsule->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
	Capsule->SetCanEverAffectNavigation(false);
	RootComponent = Capsule;
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Capsule);
	Camera->SetUsingAbsoluteLocation(true);
	Camera->SetUsingAbsoluteRotation(true);
	Camera->bUsePawnControlRotation = false;
	Camera->SetFieldOfView(80.f);
	Rifle = Cast<UDinoRifleComponent>(CreateDefaultSubobject(TEXT("Rifle"), UDinoRifleComponent::StaticClass(), DinoStandIn::RifleClass(), true, false));
	Rifle->SetupAttachment(Camera);
	Torch = CreateDefaultSubobject<USpotLightComponent>(TEXT("Torch"));
	Torch->SetupAttachment(Camera);
	Torch->SetUsingAbsoluteRotation(true);
	Torch->SetIntensityUnits(ELightUnits::Candelas);
	Torch->SetAttenuationRadius(6500.f);
	Torch->SetInnerConeAngle(7.f);
	Torch->SetOuterConeAngle(31.f);
	Torch->SetUseTemperature(true);
	Torch->SetTemperature(2900.f);
	Torch->SetSourceRadius(2.5f);
	Torch->SetVolumetricScatteringIntensity(1.6f);
	Torch->SetVisibility(false);
	TorchSpill = CreateDefaultSubobject<UPointLightComponent>(TEXT("TorchSpill"));
	TorchSpill->SetupAttachment(Torch);
	TorchSpill->SetIntensityUnits(ELightUnits::Candelas);
	TorchSpill->SetAttenuationRadius(700.f);
	TorchSpill->SetUseTemperature(true);
	TorchSpill->SetTemperature(2700.f);
	TorchSpill->SetCastShadows(false);
	TorchSpill->SetVisibility(false);
	AutoPossessPlayer = EAutoReceiveInput::Disabled;
}

void ADinoHunterCharacter::BeginPlay()
{
	Super::BeginPlay();
	Rifle->AddTickPrerequisiteActor(this);
	Rifle->OnShot.AddUObject(this, &ADinoHunterCharacter::HandleShot);
	UDinoPopulationSubsystem* Pop = Sub<UDinoPopulationSubsystem>(this);
	if (UDinoBallisticsSubsystem* B = Sub<UDinoBallisticsSubsystem>(this))
	{
		TWeakObjectPtr<UDinoPopulationSubsystem> P(Pop);
		B->TraceAnimals = [P](const FVector& A, const FVector& C, float V, float E, FDinoBulletHit& Out) { return P.IsValid() && P->TraceBullet(A, C, V, E, Out); };
		ShotEndedHandle = B->OnShotEnded.AddUObject(this, &ADinoHunterCharacter::HandleShotEnded);
	}
	if (Pop)
	{
		DiedHandle = Pop->OnAnimalDied.AddUObject(this, &ADinoHunterCharacter::HandleAnimalDied);
		HurtHandle = Pop->OnHunterHurt.AddUObject(this, &ADinoHunterCharacter::HandleHurt);
	}
	Place(GetActorLocation(), GetActorRotation().Yaw);
}

void ADinoHunterCharacter::EndPlay(const EEndPlayReason::Type Reason)
{
	if (UDinoBallisticsSubsystem* B = Sub<UDinoBallisticsSubsystem>(this)) { B->OnShotEnded.Remove(ShotEndedHandle); B->TraceAnimals = nullptr; }
	if (UDinoPopulationSubsystem* P = Sub<UDinoPopulationSubsystem>(this)) { P->OnAnimalDied.Remove(DiedHandle); P->OnHunterHurt.Remove(HurtHandle); }
	Super::EndPlay(Reason);
}

// ---------------------------------------------------------------- input

void ADinoHunterCharacter::InputLook(float Yaw, float Pitch)
{
	if (BodyNow == EDinoBody::Dying || BodyNow == EDinoBody::Dead || BodyNow == EDinoBody::Inspecting) return;
	if (BodyNow == EDinoBody::KnockedDown) { Yaw *= 0.25f; Pitch *= 0.25f; }
	LookRot.Yaw = FRotator::NormalizeAxis(LookRot.Yaw + Yaw);
	const float Lim = StanceNow == EDinoStance::Prone ? 42.f : 84.f;
	LookRot.Pitch = FMath::Clamp(LookRot.Pitch + Pitch, -Lim, Lim);
}

void ADinoHunterCharacter::InputJump() { if (BodyNow == EDinoBody::Free) bWantJump = true; }

void ADinoHunterCharacter::InputCrouch()
{
	if (BodyNow == EDinoBody::Free) StanceNow = StanceNow == EDinoStance::Crouch ? EDinoStance::Stand : EDinoStance::Crouch;
}

void ADinoHunterCharacter::InputProne()
{
	if (BodyNow != EDinoBody::Free || (Depth > 25.f && StanceNow != EDinoStance::Prone)) return;
	StanceNow = StanceNow == EDinoStance::Prone ? EDinoStance::Stand : EDinoStance::Prone;
}

void ADinoHunterCharacter::InputAim(bool bOn)
{
	bAim = bOn;
	if (bOn) bBino = false;
}

void ADinoHunterCharacter::InputFire(bool bOn)
{
	const bool bCan = (BodyNow == EDinoBody::Free || BodyNow == EDinoBody::Kneel) && !bSwim && !bHideWorld && BinoAlpha < 0.3f;
	if (UDinoStandInRifle* S = Cast<UDinoStandInRifle>(Rifle)) S->Trigger(bOn && bCan);
	else Rifle->SetTrigger(bOn && bCan);
}

void ADinoHunterCharacter::InputReload() { if (BodyNow != EDinoBody::Free || bSwim) return; if (UDinoStandInRifle* S = Cast<UDinoStandInRifle>(Rifle)) S->Reload(); else Rifle->RequestReload(); }
void ADinoHunterCharacter::InputInspect() { if (BodyNow != EDinoBody::Free || bSwim) return; if (UDinoStandInRifle* S = Cast<UDinoStandInRifle>(Rifle)) S->Inspect(); else Rifle->RequestInspect(); }
void ADinoHunterCharacter::InputZoom(int32 Steps) { if (UDinoStandInRifle* S = Cast<UDinoStandInRifle>(Rifle)) S->ZoomBy(Steps); else Rifle->Zoom(Steps); }
void ADinoHunterCharacter::InputBinoculars(bool bOn) { bBino = bOn && !bAim && !bSwim && BodyNow == EDinoBody::Free; }

void ADinoHunterCharacter::InputTorch()
{
	if (BodyNow == EDinoBody::Dying || BodyNow == EDinoBody::Dead) return;
	bTorch = !bTorch;
	if (UDinoAudioSubsystem* A = Sub<UDinoAudioSubsystem>(this)) A->Play2D(TEXT("scope_click"), 0.8f);
}

void ADinoHunterCharacter::InputUse()
{
	if (BodyNow == EDinoBody::Kneel) { SetBody(EDinoBody::Free); return; }
	if (BodyNow != EDinoBody::Free) { OnUse.Broadcast(FDinoUse()); return; }
	switch (Use.Kind)
	{
	case FDinoUse::Track: ReadTrack(Use.Print); break;
	case FDinoUse::Blood: ReadBlood(Use.Drop); break;
	default: OnUse.Broadcast(Use); break;
	}
}

// ---------------------------------------------------------------- placing and states

void ADinoHunterCharacter::Place(const FVector& G, float Yaw, float Pitch)
{
	FeetPos = G;
	NearAt = FVector(1e9);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (M.IsLoaded())
	{
		const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
		FeetPos.Z = M.Ground(G.X, G.Y, IceCarries(E, M.WaterDepth(G.X, G.Y)));
	}
	Vel = FVector::ZeroVector;
	LookRot = PrevLook = FRotator(Pitch, Yaw, 0.f);
	SmoothZ = FeetPos.Z;
	SmoothZV = EyeHV = Dip = DipV = 0.f;
	SetActorLocation(FeetPos + FVector(0, 0, 88.f), false, nullptr, ETeleportType::TeleportPhysics);
	TickCamera(0.f);
	if (APlayerController* PC = Cast<APlayerController>(GetController()); PC && PC->PlayerCameraManager) PC->PlayerCameraManager->SetGameCameraCutThisFrame();
}

void ADinoHunterCharacter::SetBody(EDinoBody B)
{
	if (BodyNow == B) return;
	BodyNow = B;
	BodyT = 0.f;
	if (B != EDinoBody::Kneel && B != EDinoBody::Resting) bHasBodyLook = false;
	if (B != EDinoBody::Free) { bAim = bBino = false; Rifle->SetTrigger(false); }
	if (B == EDinoBody::Resting) StanceNow = EDinoStance::Crouch;
	RefreshRifleVisibility();
}

void ADinoHunterCharacter::SitAt(const FVector& G, const FVector& LookAt, float SeatEye)
{
	SittingEye = SeatEye;
	const FVector E = FVector(G.X, G.Y, DinoGame::Ground(G.X, G.Y) + SittingEye);
	const FRotator R = (LookAt - E).Rotation();
	Place(G, R.Yaw, R.Pitch);
	SetBody(EDinoBody::Resting);
	EyeH = SittingEye;
	TickCamera(0.f);
}

void ADinoHunterCharacter::Revive()
{
	Life = 1.f;
	Hurt = Tired = FallRoll = FallPitch = 0.f;
	SinceHurt = 100.f;
	bShift = bAim = bBino = bWantJump = bSprinting = bSwim = false;
	bGround = true;
	WantMove = FVector2D::ZeroVector;
	BinoAlpha = 0.f;
	SetBody(EDinoBody::Free);
	StanceNow = EDinoStance::Stand;
	EyeH = StandEye;
}

void ADinoHunterCharacter::SetRifleHidden(bool bWorld, bool bOutside)
{
	if (bHideWorld == bWorld && bHideOutside == bOutside) return;
	bHideWorld = bWorld;
	bHideOutside = bOutside;
	RefreshRifleVisibility();
}

void ADinoHunterCharacter::RefreshRifleVisibility()
{
	if (!Rifle) return;
	// The binoculars magnify: the rifle hangs on its sling then and is not in the picture.
	bGlassUp = BinoAlpha > 0.35f;
	const bool bShow = !bHideWorld && !bHideOutside && !bGlassUp && BodyNow != EDinoBody::Resting;
	// The optic's SceneCapture owns a hidden camera and frustum in uncooked builds.
	// Restore visibility of the arms without clearing those children's bHiddenInGame flags.
	Rifle->SetVisibility(bShow, true);
	Rifle->SetHiddenInGame(!bShow, false);
}

void ADinoHunterCharacter::HandleHurt(ADinoAnimal* A, float Damage) { HurtBy = A ? A->Species : EDinoSpecies::None; Hurt01(Damage, A ? DinoGame::Center(A) : FeetPos); }

void ADinoHunterCharacter::Hurt01(float Damage, const FVector& From)
{
	if (BodyNow == EDinoBody::Dying || BodyNow == EDinoBody::Dead || BodyNow == EDinoBody::Away || Damage <= 0.f) return;
	Life -= Damage;
	SinceHurt = 0.f;
	Hurt = FMath::Min(1.f, Hurt + 0.35f + Damage);
	HurtFrom = From;
	const FVector Away = (FeetPos - From).GetSafeNormal2D();
	FallSide = FVector::CrossProduct(LookRot.Vector(), Away).Z > 0.f ? 1.f : -1.f;
	Vel += Away * FMath::Lerp(150.f, 620.f, FMath::Min(1.f, Damage)) + FVector(0, 0, 160.f * FMath::Min(1.f, Damage));
	bGround = false;
	UDinoEventSubsystem* Ev = Sub<UDinoEventSubsystem>(this);
	if (UDinoAudioSubsystem* Au = Sub<UDinoAudioSubsystem>(this)) Au->Play2D(TEXT("hurt"));
	if (Life <= 0.f)
	{
		SetBody(EDinoBody::Dying);
		if (UDinoAudioSubsystem* Au = Sub<UDinoAudioSubsystem>(this)) Au->Play2D(TEXT("fall_body"));
		if (Ev) Ev->Log(TEXT("player_death"), EDinoSpecies::None, FeetPos);
	}
	else
	{
		if (Damage > 0.22f) SetBody(EDinoBody::KnockedDown);
		if (Ev) Ev->Log(TEXT("player_hurt"), EDinoSpecies::None, FeetPos, FString(), Damage);
	}
}

FDinoKill* ADinoHunterCharacter::FindKill(const ADinoAnimal* A) { return KillList.FindByPredicate([A](const FDinoKill& K) { return K.Animal.Get() == A; }); }

void ADinoHunterCharacter::HandleShot(const FVector& Muzzle, const FVector& Dir, uint32 Id)
{
	++NumShots;
	LastShotTime = GetWorld()->GetTimeSeconds();
	LastShotPos = Muzzle;
	LastShotId = Id;
	if (UDinoEventSubsystem* Ev = Sub<UDinoEventSubsystem>(this)) Ev->Log(TEXT("shot"), EDinoSpecies::None, Muzzle);
	OnShotFired.Broadcast(Id);
}

void ADinoHunterCharacter::HandleShotEnded(const FDinoShotRecord& S)
{
	UDinoEventSubsystem* Ev = Sub<UDinoEventSubsystem>(this);
	if (!S.bHitAnimal)
	{
		if (Ev) Ev->Log(TEXT("miss"), EDinoSpecies::None, S.Pos, Dino::ToString(S.EndSurface), S.DistanceM);
		return;
	}
	// ADinoAnimal owns the canonical hit and death events. The hunter keeps a private recovery log.
	ADinoAnimal* A = Cast<ADinoAnimal>(S.Hit.Animal.Get());
	if (!A) return;
	FDinoKill* K = FindKill(A);
	if (!K) { K = &KillList.AddDefaulted_GetRef(); K->Animal = A; K->FirstHitPos = DinoGame::Feet(A); }
	++K->Hits;
	// Store entry, exit and pose as a unit. The last graze may occur a long way
	// from the wound that caused the animal to collapse.
	const auto& Decision = A->DecidingHit();
	if (K->Last.DistanceM <= 0.f || (Decision.Animal.Get() == A && Decision.Entry.Equals(S.Hit.Entry, 0.01)))
	{
		K->Last = S.Hit;
		if (K->Last.DistanceM <= 0.f) K->Last.DistanceM = S.DistanceM;
		K->LastFeet = DinoGame::Feet(A);
		K->LastYawDeg = (float)DinoGame::Forward(A).Rotation().Yaw;
	}
	K->Time = GetWorld()->GetTimeSeconds();
}

void ADinoHunterCharacter::HandleAnimalDied(ADinoAnimal* A, const FDinoBulletHit& Hit)
{
	if (!A) return;
	FDinoKill* K = FindKill(A);
	if (!K && Hit.Animal.Get() == A)
	{
		K = &KillList.AddDefaulted_GetRef();
		K->Animal = A;
		K->FirstHitPos = K->LastFeet = DinoGame::Feet(A);
		K->LastYawDeg = (float)DinoGame::Forward(A).Rotation().Yaw;
	}
	if (!K) return;
	if (Hit.Animal.Get() == A)
	{
		const float D = Hit.DistanceM > 0.f ? Hit.DistanceM : K->Last.DistanceM;
		K->Last = Hit;
		K->Last.DistanceM = D;
	}
	K->bDead = true;
}

// ---------------------------------------------------------------- frame

FVector ADinoHunterCharacter::Eye() const { return Camera->GetComponentLocation(); }

void ADinoHunterCharacter::Tick(float Dt)
{
	Super::Tick(Dt);
	if (Dt <= 0.f) return;
	Dt = FMath::Min(Dt, 0.1f);
	if (Auto) Auto->Think(Dt);
	TickBody(Dt);
	const int32 N = FMath::Clamp(FMath::CeilToInt(Dt / 0.02f), 1, 5);
	if (BodyNow != EDinoBody::Resting) for (int32 i = 0; i < N; ++i) TickMove(Dt / N);
	TickSteps(Dt);
	TickCamera(Dt);
	TickTorch(Dt);
	TickUse(Dt);

	if (bGlassUp != (BinoAlpha > 0.35f)) RefreshRifleVisibility();
	const bool bCarryLow = bSwim || BodyNow == EDinoBody::KnockedDown || BinoAlpha > 0.1f;
	Rifle->SetAim(bAim && BodyNow == EDinoBody::Free && !bSwim && !bHideWorld);
	Rifle->SetHoldBreath(bAim && bShift);
	Rifle->SetSprint((bSprinting && BodyNow == EDinoBody::Free) || bCarryLow);
	const FVector Local = FRotator(0.f, LookRot.Yaw, 0.f).UnrotateVector(Vel);
	Rifle->SetBodyMotion(Local, FRotator(PitchRate, YawRate, 0.f), StanceNow == EDinoStance::Stand ? 0.f : StanceNow == EDinoStance::Crouch ? 0.5f : 1.f, Tired);
	if (UDinoAudioSubsystem* Au = Sub<UDinoAudioSubsystem>(this)) BreathState(*Au, BodyNow == EDinoBody::Away || BodyNow == EDinoBody::Dead ? 0.f : Tired, bAim && bShift, Rifle->BreathLeft());
	Publish();
}

void ADinoHunterCharacter::TickBody(float Dt)
{
	BodyT += Dt;
	SinceHurt += Dt;
	if (SinceHurt > 18.f && Life > 0.f) Life = FMath::Min(1.f, Life + Dt * 0.02f);
	const float HurtFloor = Life > 0.f ? 0.45f * FMath::Square(1.f - FMath::Clamp(Life, 0.f, 1.f)) : 0.6f;
	Hurt = FMath::FInterpTo(Hurt, HurtFloor, Dt, 0.9f);
	switch (BodyNow)
	{
	case EDinoBody::KnockedDown:
	{
		// Thrown on the side, a stunned moment, then up on the knees and on the feet.
		const float Down = FMath::SmoothStep(0.f, 0.32f, BodyT) * (1.f - FMath::SmoothStep(1.7f, 3.1f, BodyT));
		FallRoll = FallSide * 58.f * Down;
		FallPitch = 9.f * Down;
		if (BodyT > 3.2f) { FallRoll = FallPitch = 0.f; SetBody(EDinoBody::Free); StanceNow = EDinoStance::Crouch; }
		break;
	}
	case EDinoBody::Dying:
	{
		const float A = FMath::Clamp(BodyT / 0.85f, 0.f, 1.f);
		const float Fall = BodyT < 0.85f ? A * A : 1.f - 0.06f * FMath::Abs(FMath::Sin((BodyT - 0.85f) * 9.f)) * FMath::Exp(-(BodyT - 0.85f) * 5.f);
		FallRoll = FallSide * 74.f * Fall;
		FallPitch = FMath::Lerp(0.f, 6.f - LookRot.Pitch, FMath::Min(1.f, Fall)) + 1.2f * DinoGame::Noise(BodyT * 0.4, 31);
		Fade = FMath::SmoothStep(3.0f, 5.6f, BodyT);
		if (BodyT > 6.2f) { SetBody(EDinoBody::Dead); Fade = 1.f; OnDied.Broadcast(); }
		break;
	}
	case EDinoBody::Kneel:
		if (BodyT > 0.8f && WantMove.SizeSquared() > 0.1f) SetBody(EDinoBody::Free);
		if (bHasBodyLook && BodyT < 1.1f)
		{
			const FRotator To = (BodyLook - Eye()).Rotation();
			const float K = 1.f - FMath::Exp(-Dt * 5.f);
			LookRot.Yaw += FRotator::NormalizeAxis(To.Yaw - LookRot.Yaw) * K;
			LookRot.Pitch += (FMath::Clamp(To.Pitch, -75.0, 30.0) - LookRot.Pitch) * K;
		}
		break;
	case EDinoBody::Dead: break;
	default:
		FallRoll = FMath::FInterpTo(FallRoll, 0.f, Dt, 4.f);
		FallPitch = FMath::FInterpTo(FallPitch, 0.f, Dt, 4.f);
		Fade = FMath::FInterpConstantTo(Fade, 0.f, Dt, 0.55f);
		break;
	}
}

bool ADinoHunterCharacter::Support(const FVector2D& P, float FromZ, float& OutZ) const
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	float Z = 0.f;
	if (M.IsLoaded())
	{
		const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
		Z = M.Ground(P.X, P.Y, IceCarries(E, M.WaterDepth(P.X, P.Y)));
	}
	bool bFree = true;
	for (const FDinoTrunk* T : Near)
	{
		const float D = (float)FVector2D::Distance(P, FVector2D(T->Base.X, T->Base.Y));
		if (T->Kind == 3 || T->Kind == 4)
		{
			// Boulders and logs are domes one can step on when they are low enough.
			if (D >= T->RadiusCm + 6.f) continue;
			const float Top = T->Base.Z + T->HeightCm * FMath::Sqrt(FMath::Max(0.f, 1.f - FMath::Square(D / (T->RadiusCm + 6.f))));
			if (Top <= FromZ + StepUp) Z = FMath::Max(Z, Top);
			else bFree = false;
		}
		else if (D < T->RadiusCm + BodyRadius && FromZ < T->Base.Z + T->HeightCm) bFree = false;
	}
	OutZ = Z;
	return bFree;
}

void ADinoHunterCharacter::PushOut(FVector& P)
{
	for (int32 It = 0; It < 3; ++It)
	{
		bool bMoved = false;
		for (const FDinoTrunk* T : Near)
		{
			float R = T->RadiusCm + BodyRadius;
			if (T->Kind == 3 || T->Kind == 4)
			{
				const float Reach = FeetPos.Z + StepUp - T->Base.Z;
				if (Reach >= T->HeightCm) continue;
				// Radius at which the dome is still low enough to step on.
				R = (T->RadiusCm + 6.f) * FMath::Sqrt(FMath::Max(0.f, 1.f - FMath::Square(FMath::Max(0.f, Reach) / FMath::Max(1.f, T->HeightCm)))) + 1.f;
			}
			else if (FeetPos.Z > T->Base.Z + T->HeightCm) continue;
			FVector2D D(P.X - T->Base.X, P.Y - T->Base.Y);
			const double L = D.Size();
			if (L >= R) continue;
			D = L > 1.0 ? D / L : FVector2D(1, 0);
			P.X = T->Base.X + D.X * R;
			P.Y = T->Base.Y + D.Y * R;
			const double In = Vel.X * D.X + Vel.Y * D.Y;
			if (In < 0.0) { Vel.X -= D.X * In; Vel.Y -= D.Y * In; }
			bMoved = true;
		}
		if (!bMoved) break;
	}
	// Bodies of animals: an ellipse along the back.
	TArray<ADinoAnimal*> L;
	DinoGame::Animals(GetWorld(), L);
	for (const ADinoAnimal* A : L)
	{
		const FVector F = DinoGame::Feet(A);
		const float Len = DinoGame::Length(A);
		if (FVector::DistSquared2D(F, P) > FMath::Square(Len) || Len < 250.f) continue;
		const FVector X = DinoGame::Forward(A), Y(-X.Y, X.X, 0);
		const double U = FVector::DotProduct(P - F, X), V = FVector::DotProduct(P - F, Y);
		const double Ra = Len * 0.30 + BodyRadius, Rb = DinoGame::Body(A->Species).WidthCm * A->Traits.Scale * 0.42 + BodyRadius;
		const double K = FMath::Sqrt(FMath::Square(U / Ra) + FMath::Square(V / Rb));
		if (K >= 1.0 || K < 1e-3) continue;
		const FVector Q = F + X * (U / K) + Y * (V / K);
		P.X = Q.X;
		P.Y = Q.Y;
	}
}

void ADinoHunterCharacter::SweepProps(FVector& P, const FVector& From)
{
	// Camp furniture and other ordinary collision. The landscape and foliage are handled by the world map.
	FHitResult H;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(DinoHunter), false, this);
	const FVector Up(0, 0, 88.f);
	const FVector A = From + Up, B = FVector(P.X, P.Y, From.Z) + Up;
	PropHit = nullptr;
	if ((B - A).SizeSquared() < 0.01) return;
	if (!GetWorld()->SweepSingleByObjectType(H, A, B, FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeCapsule(BodyRadius, 48.f), Q)) return;
	if (!H.GetActor() || H.GetActor()->GetClass()->GetName().StartsWith(TEXT("Landscape")) || H.bStartPenetrating || H.ImpactNormal.Z > 0.75f) return;
	PropHit = H.GetComponent();
	const FVector N = H.ImpactNormal.GetSafeNormal2D();
	const FVector Rest = (B - H.Location);
	const FVector Slide = Rest - N * FVector::DotProduct(Rest, N);
	const FVector Step = B - A;
	if (Slide.SizeSquared2D() < 0.12 * Step.SizeSquared2D())
	{
		// Straight against a table or a log: he steps around it on the side that is free instead of standing still.
		for (const float Deg : { 38.f, -38.f, 62.f, -62.f, 84.f, -84.f })
		{
			const FVector Way = Step.GetSafeNormal2D().RotateAngleAxis(Deg, FVector::UpVector);
			FHitResult H2;
			if (GetWorld()->SweepSingleByObjectType(H2, A, A + Way * 75.0, FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeCapsule(BodyRadius, 48.f), Q) && H2.GetActor() && !H2.GetActor()->GetClass()->GetName().StartsWith(TEXT("Landscape"))) continue;
			P.X = From.X + Way.X * Step.Size2D() * 0.7;
			P.Y = From.Y + Way.Y * Step.Size2D() * 0.7;
			return;
		}
	}
	P.X = H.Location.X + Slide.X + N.X * 0.5;
	P.Y = H.Location.Y + Slide.Y + N.Y * 0.5;
	const double In = FVector::DotProduct(Vel, N);
	if (In < 0.0) Vel -= N * In;
}

/** Furniture within Metres in front of a man who would stand at Ground. */
bool ADinoHunterCharacter::WayFree(const FVector& Ground, float YawDeg, float Metres) const
{
	FHitResult H;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(DinoHunterWay), false, this);
	const FVector A = FVector(Ground.X, Ground.Y, DinoGame::Ground(Ground.X, Ground.Y)) + FVector(0, 0, 88.f);
	const bool bHit = GetWorld()->SweepSingleByObjectType(H, A, A + FRotator(0.f, YawDeg, 0.f).Vector() * Metres * 100.f, FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeCapsule(BodyRadius + 5.f, 48.f), Q);
	return !bHit || !H.GetActor() || H.GetActor()->GetClass()->GetName().StartsWith(TEXT("Landscape"));
}

float ADinoHunterCharacter::SpeedLimit(const FVector& Dir) const
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
	const float Walk = CVarWalk.GetValueOnGameThread();
	float S = bSprinting ? FMath::Lerp(CVarSprint.GetValueOnGameThread(), CVarSprint.GetValueOnGameThread() * 0.72f, FMath::SmoothStep(0.55f, 1.f, Tired)) : Walk;
	if (StanceNow == EDinoStance::Crouch) S = bSprinting ? 230.f : 105.f;
	if (StanceNow == EDinoStance::Prone) S = 42.f;
	if (bAim || BinoAlpha > 0.3f) S = FMath::Min(S, 78.f);
	const FVector F = FRotator(0.f, LookRot.Yaw, 0.f).Vector();
	const float Along = (float)FVector::DotProduct(Dir, F);
	S *= Along > 0.3f ? 1.f : Along > -0.3f ? 0.84f : 0.68f;
	if (Life < 0.5f) S *= 0.8f;
	if (!M.IsLoaded()) return S;
	if (bSwim) return bShift && Tired < 0.9f ? 165.f : 125.f;
	if (Depth > 12.f) S *= FMath::Lerp(0.9f, 0.46f, FMath::Clamp((Depth - 12.f) / 115.f, 0.f, 1.f));
	// Grade along the way: uphill costs, gentle downhill helps a little.
	const double H0 = M.Height(FeetPos.X, FeetPos.Y), H1 = M.Height(FeetPos.X + Dir.X * 120.0, FeetPos.Y + Dir.Y * 120.0);
	const float G = (float)((H1 - H0) / 120.0);
	S *= G > 0.f ? 1.f / (1.f + 1.5f * G + 1.6f * G * G) : (G > -0.25f ? 1.f - 0.25f * G : 1.06f + 0.8f * (G + 0.25f));
	const float Trail = M.Trail(FeetPos.X, FeetPos.Y);
	S *= 1.f - (bSprinting ? 0.27f : 0.15f) * M.Undergrowth(FeetPos.X, FeetPos.Y) * (1.f - Trail);
	const EDinoSurface Su = M.Surface(FeetPos.X, FeetPos.Y);
	if (Su == EDinoSurface::Mud) S *= 0.9f - 0.12f * E.Wetness;
	if (Su == EDinoSurface::Rock) S *= 0.94f;
	S *= 1.f - 0.28f * E.SnowCover * (1.f - 0.5f * M.Canopy(FeetPos.X, FeetPos.Y));
	return FMath::Max(S, 28.f);
}

void ADinoHunterCharacter::TickMove(float Dt)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (M.IsLoaded() && FVector::DistSquared2D(FeetPos, NearAt) > FMath::Square(250.0))
	{
		TArray<const FDinoTrunk*, TInlineAllocator<64>> Q;
		M.QueryTrunks(FVector2D(FeetPos.X, FeetPos.Y), 900.f, Q);
		Near.Reset();
		Near.Append(Q.GetData(), Q.Num());
		NearAt = FeetPos;
	}

	// What the keys ask for.
	FVector Dir = FVector::ZeroVector;
	if (BodyNow == EDinoBody::Free)
	{
		const FVector2D In = WantMove.SizeSquared() > 1.0 ? WantMove.GetSafeNormal() : WantMove;
		Dir = FRotator(0.f, LookRot.Yaw, 0.f).RotateVector(FVector(In.X, In.Y, 0));
	}
	const float Push = (float)Dir.Size();
	bSprinting = bShift && !bAim && BinoAlpha < 0.1f && StanceNow != EDinoStance::Prone && Push > 0.5f && WantMove.X > 0.3f && !bSwim && Tired < (bSprinting ? .985f : .79f);
	if (bSprinting && StanceNow == EDinoStance::Crouch && BodyT > 0.2f) StanceNow = EDinoStance::Stand;
	const FVector N = Push > 0.01f ? Dir / Push : FVector::ZeroVector;
	const FVector Target = N * (Push > 0.01f ? SpeedLimit(N) * Push : 0.f);

	Depth = M.IsLoaded() ? M.WaterDepth(FeetPos.X, FeetPos.Y) : 0.f;
	const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
	const bool bIce = M.IsLoaded() && Depth > 2.f && IceCarries(E, Depth);
	if (bIce) Depth = 0.f;
	bSwim = Depth > SwimDepth;
	if (bSwim || Depth > 60.f) { if (StanceNow != EDinoStance::Stand) StanceNow = EDinoStance::Stand; }

	// Legs need a moment to speed up and to stop: longer on ice, in water and in the air.
	float Rate = Target.SizeSquared2D() > Vel.SizeSquared2D() ? 5.2f : 7.5f;
	if (bIce) Rate = 1.3f;
	if (bSwim) Rate = 1.4f;
	if (!bGround) Rate = 0.5f;
	const float K = 1.f - FMath::Exp(-Rate * Dt);
	Vel.X += (Target.X - Vel.X) * K;
	Vel.Y += (Target.Y - Vel.Y) * K;
	if (bGround && Target.IsNearlyZero() && Vel.SizeSquared2D() < 9.0) Vel.X = Vel.Y = 0.0;

	// Too steep: slide down instead of climbing.
	if (M.IsLoaded() && bGround && !bSwim)
	{
		const FVector3f Nm = M.Normal(FeetPos.X, FeetPos.Y, 60.f);
		const float Grade = FMath::Sqrt(FMath::Max(0.f, 1.f - Nm.Z * Nm.Z)) / FMath::Max(0.05f, Nm.Z);
		if (Grade > 1.15f)
		{
			const FVector Down = FVector(Nm.X, Nm.Y, 0).GetSafeNormal();
			const double Up = -FVector::DotProduct(Vel, Down);
			if (Up > 0.0) Vel += Down * Up * FMath::Min(1.f, (Grade - 1.15f) * 4.f);
			Vel += Down * 500.f * (Grade - 1.15f) * Dt;
		}
	}
	if (bSwim)
	{
		const FVector2f F = M.Flow(FeetPos.X, FeetPos.Y);
		FeetPos.X += F.X * 0.7f * Dt;
		FeetPos.Y += F.Y * 0.7f * Dt;
	}
	else if (Depth > 50.f && !bIce)
	{
		const FVector2f F = M.Flow(FeetPos.X, FeetPos.Y) * (0.12f * FMath::Clamp((Depth - 50.f) / 80.f, 0.f, 1.f));
		FeetPos.X += F.X * Dt;
		FeetPos.Y += F.Y * Dt;
	}

	if (bWantJump)
	{
		bWantJump = false;
		if (bGround && !bSwim && Depth < 70.f && BodyNow == EDinoBody::Free)
		{
			if (StanceNow != EDinoStance::Stand) StanceNow = StanceNow == EDinoStance::Prone ? EDinoStance::Crouch : EDinoStance::Stand;
			else if (Tired < 0.93f)
			{
				Vel.Z = 345.f - 0.6f * Depth;
				bGround = false;
				Tired = FMath::Min(1.f, Tired + 0.07f);
				if (UDinoAudioSubsystem* A = Sub<UDinoAudioSubsystem>(this)) A->Play2D(TEXT("cloth_move"), 0.7f);
			}
		}
	}

	const FVector From = FeetPos;
	FVector P = FeetPos + FVector(Vel.X, Vel.Y, 0) * Dt;
	SweepProps(P, From);
	PushOut(P);
	if (M.IsLoaded() && !M.InsidePlayable(P.X, P.Y))
	{
		if (M.InsidePlayable(From.X, P.Y)) P.X = From.X;
		else if (M.InsidePlayable(P.X, From.Y)) P.Y = From.Y;
		else { P.X = From.X; P.Y = From.Y; }
	}
	float Z = 0.f;
	if (!Support(FVector2D(P.X, P.Y), (float)FeetPos.Z, Z))
	{
		// Squeezed between two trunks: out on the side that is free, else stay.
		float Z2 = 0.f;
		bool bOut = false;
		const FVector Go = N * FMath::Max(60.0, Vel.Size2D()) * Dt;
		for (const float Deg : { 45.f, -45.f, 80.f, -80.f, 115.f, -115.f })
		{
			if (Push < 0.01f || bOut) break;
			const FVector Way = Go.RotateAngleAxis(Deg, FVector::UpVector), Far = From + Way.GetSafeNormal2D() * 35.0;
			float Zf = 0.f;
			if (!Support(FVector2D(Far.X, Far.Y), (float)FeetPos.Z, Zf) || !Support(FVector2D(From.X + Way.X, From.Y + Way.Y), (float)FeetPos.Z, Z2)) continue;
			P.X = From.X + Way.X;
			P.Y = From.Y + Way.Y;
			Z = Z2;
			bOut = true;
		}
		if (!bOut && Support(FVector2D(From.X, From.Y), (float)FeetPos.Z, Z2)) { P.X = From.X; P.Y = From.Y; Z = Z2; Vel.X *= 0.2; Vel.Y *= 0.2; }
	}
	if (M.IsLoaded() && Depth > SwimDepth) Z = FMath::Max(Z, M.Water(P.X, P.Y) - SwimDepth);
	FeetPos.X = P.X;
	FeetPos.Y = P.Y;
	if (bGround)
	{
		// Stay on the ground when it drops gently, fall when it ends.
		if (Z < FeetPos.Z - 38.f) { bGround = false; Vel.Z = 0.0; }
		else { FeetPos.Z = Z; Vel.Z = 0.0; }
	}
	if (!bGround)
	{
		Vel.Z -= 981.0 * Dt;
		FeetPos.Z += Vel.Z * Dt;
		if (FeetPos.Z <= Z)
		{
			const float Hit = (float)-Vel.Z;
			FeetPos.Z = Z;
			Vel.Z = 0.0;
			bGround = true;
			DipV -= FMath::Clamp(Hit * 0.42f, 0.f, 260.f);
			if (Hit > 150.f && Dt > 0.f)
			{
				Footstep(true, 420.f);
				Footstep(false, 420.f);
				if (UDinoAudioSubsystem* A = Sub<UDinoAudioSubsystem>(this)) A->Play2D(TEXT("land_soft"), FMath::Clamp(Hit / 600.f, 0.2f, 1.f));
				if (Hit > 950.f) Hurt01((Hit - 950.f) / 900.f, FeetPos + FVector(1, 0, 0));
			}
		}
	}
	SetActorLocation(FeetPos + FVector(0, 0, 88.f));

	// Exertion: about fifteen seconds of sprint on flat ground, half of that uphill or in snow.
	const float V = (float)Vel.Size2D();
	const float Climb = M.IsLoaded() && V > 20.f ? FMath::Max(0.f, (float)((M.Height(FeetPos.X + Vel.X, FeetPos.Y + Vel.Y) - M.Height(FeetPos.X, FeetPos.Y)) / V)) : 0.f;
	float Work = bSprinting ? 0.062f : 0.004f * V / 190.f;
	Work *= 1.f + 2.6f * Climb + 0.6f * E.SnowCover + (Depth > 30.f ? 0.8f : 0.f);
	if (bSwim) Work = bShift ? 0.05f : 0.02f;
	Tired = FMath::Clamp(Tired + Dt * (Work - 0.034f * (V < 20.f ? 1.5f : 1.f) * (bSprinting ? 0.f : 1.f)), 0.f, 1.f);
}

// ---------------------------------------------------------------- steps

void ADinoHunterCharacter::TickSteps(float Dt)
{
	const float V = (float)Vel.Size2D();
	if (bSwim)
	{
		WaterStroke += Dt * (V > 20.f ? 0.75f : 0.3f);
		if (WaterStroke > 1.f)
		{
			WaterStroke -= 1.f;
			const FVector P(FeetPos.X, FeetPos.Y, FDinoWorldMap::Get().Water(FeetPos.X, FeetPos.Y));
			if (UDinoWorldFx* Fx = Sub<UDinoWorldFx>(this)) Fx->AddRipple(P + LookRot.Vector() * 50.f, 60.f, 0.25f);
			if (UDinoAudioSubsystem* A = Sub<UDinoAudioSubsystem>(this)) A->Play2D(TEXT("swim_stroke"), 0.6f);
			if (UDinoEventSubsystem* Ev = Sub<UDinoEventSubsystem>(this)) Ev->EmitNoise(EDinoNoise::Splash, P, 22.f);
		}
		return;
	}
	if (!bGround) return;
	const float Len = StanceNow == EDinoStance::Prone ? 46.f : StanceNow == EDinoStance::Crouch ? 54.f : FMath::Lerp(66.f, 128.f, FMath::Clamp((V - 120.f) / 380.f, 0.f, 1.f));
	Stride += V * Dt / Len;
	const int32 Step = FMath::FloorToInt(Stride);
	if (Step != LastStep)
	{
		LastStep = Step;
		if (V > 12.f) Footstep((Step & 1) == 0, V);
	}
	if (Stride > 10000.f) { Stride -= 10000.f; LastStep = FMath::FloorToInt(Stride); }
}

void ADinoHunterCharacter::Footstep(bool bLeft, float V)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
	const FVector Fwd = V > 12.f && Vel.SizeSquared2D() > 1.0 ? Vel.GetSafeNormal2D() : FRotator(0.f, LookRot.Yaw, 0.f).Vector();
	const FVector Side(-Fwd.Y, Fwd.X, 0);
	FVector P = FeetPos + Side * (bLeft ? -10.f : 10.f);
	const bool bMap = M.IsLoaded();
	if (bMap) P.Z = FMath::Max(M.Height(P.X, P.Y), (float)FeetPos.Z - 12.f);
	EDinoSurface S = bMap ? M.Surface(P.X, P.Y) : EDinoSurface::Grass;
	const bool bWater = S == EDinoSurface::ShallowWater || S == EDinoSurface::DeepWater;
	const float Can = bMap ? M.Canopy(P.X, P.Y) : 0.f, Under = bMap ? M.Undergrowth(P.X, P.Y) : 0.f;
	const float Snow = E.SnowCover * (1.f - 0.45f * Can);
	if (bWater && Depth <= 0.f) S = EDinoSurface::Ice;
	else if (!bWater && Snow > 0.3f) S = EDinoSurface::Snow;
	for (const FDinoTrunk* T : Near)
	{
		if ((T->Kind == 3 || T->Kind == 4) && FMath::Abs(FeetPos.Z - M.Height(FeetPos.X, FeetPos.Y)) > 8.f && FVector2D::Distance(FVector2D(P), FVector2D(T->Base.X, T->Base.Y)) < T->RadiusCm)
			S = T->Kind == 3 ? EDinoSurface::Rock : EDinoSurface::Wood;
	}
	const bool bProne = StanceNow == EDinoStance::Prone, bLow = StanceNow == EDinoStance::Crouch;
	const float Speed01 = FMath::Clamp(V / 530.f, 0.f, 1.f);

	if (UDinoAudioSubsystem* A = Sub<UDinoAudioSubsystem>(this))
	{
		if (bProne) A->PlayAt(TEXT("brush_grass"), P, 0.5f);
		else HunterStep(*A, S, P, bLow ? Speed01 * 0.5f : Speed01);
		if (Under > 0.35f && !bProne) A->PlayAt(E.LeafAmount < 0.3f ? TEXT("brush_branch") : TEXT("brush_fern"), P + FVector(0, 0, 60), Under * (0.25f + 0.6f * Speed01));
	}

	// How far a calm animal with average ears hears this step in still air; then what the weather swallows.
	static const float Loud[] = { 1.0f, 0.95f, 0.7f, 1.5f, 0.95f, 0.5f, 0.75f, 1.05f, 1.2f, 1.9f, 1.8f, 1.35f, 1.f, 1.f };
	float R = bProne ? 3.5f : bLow ? 5.5f + 5.f * Speed01 : 9.f + 40.f * FMath::Pow(Speed01, 1.25f);
	R *= Loud[FMath::Min<int32>((int32)S, UE_ARRAY_COUNT(Loud) - 1)];
	const bool bLitter = S == EDinoSurface::ForestFloor || S == EDinoSurface::Grass;
	if (bLitter) R *= 1.f + 0.45f * E.FallenLeaves * (1.f - E.Wetness) + 0.25f * E.GrassDry * (1.f - E.Wetness) - 0.3f * E.Wetness;
	R *= 1.f + 0.7f * Under * (bProne ? 0.5f : 1.f);
	const float Wind = (float)UDinoEnvSubsystem::State(this).WindSpeed;
	R *= (1.f - 0.5f * E.Rain) / (1.f + 0.055f * FMath::Max(0.f, Wind - 1.5f));
	if (UDinoEventSubsystem* Ev = Sub<UDinoEventSubsystem>(this)) Ev->EmitNoise(bWater ? EDinoNoise::Splash : Under > 0.5f ? EDinoNoise::Brush : EDinoNoise::Step, P, R);

	UDinoWorldFx* Fx = Sub<UDinoWorldFx>(this);
	if (!Fx) return;
	if (bWater && Depth > 0.f)
	{
		const FVector W(P.X, P.Y, M.Water(P.X, P.Y));
		Fx->AddRipple(W, 30.f + 25.f * Speed01, 0.12f + 0.3f * Speed01);
		Fx->AddSplash(W, Fwd * V * 0.6f + FVector(0, 0, 60.f + 140.f * Speed01), 7.f + 16.f * Speed01);
	}
	else
	{
		float DepthCm = 0.f;
		switch (S)
		{
		case EDinoSurface::Mud: DepthCm = 1.6f + 1.8f * E.Wetness; break;
		case EDinoSurface::Snow: DepthCm = 3.f + 9.f * Snow; break;
		case EDinoSurface::Sand: DepthCm = 1.4f; break;
		case EDinoSurface::ForestFloor: DepthCm = 0.4f + 0.8f * E.Wetness; break;
		case EDinoSurface::Grass: DepthCm = 0.2f + 0.5f * E.Wetness; break;
		default: break;
		}
		if (DepthCm > 0.35f && !bProne)
		{
			FDinoTrack T;
			T.Print = bLeft ? EDinoPrint::BootLeft : EDinoPrint::BootRight;
			T.Pos = P;
			T.YawDeg = (float)Fwd.Rotation().Yaw + (bLeft ? -6.f : 6.f);
			T.LengthCm = 31.f;
			T.DepthCm = DepthCm;
			Fx->AddTrack(T);
		}
		if (Speed01 > 0.55f && E.Wetness < 0.3f && (S == EDinoSurface::Sand || S == EDinoSurface::Gravel || S == EDinoSurface::ForestFloor || S == EDinoSurface::Snow)) Fx->AddDust(P, S, 14.f, Fwd * V * 0.3f);
		Fx->AddTrample(P, bProne ? 55.f : bLow ? 30.f : 24.f, bProne ? 0.9f : 0.6f);
	}
}

// ---------------------------------------------------------------- eyes

void ADinoHunterCharacter::TickCamera(float Dt)
{
	const float V = (float)Vel.Size2D();
	float Want = StanceNow == EDinoStance::Stand ? StandEye : StanceNow == EDinoStance::Crouch ? CrouchEye : ProneEye;
	float SmoothT = StanceNow == EDinoStance::Prone ? 0.32f : 0.17f;
	if (bSwim) Want = SwimDepth + 14.f;
	switch (BodyNow)
	{
	case EDinoBody::Kneel: Want = 72.f; SmoothT = 0.26f; break;
	case EDinoBody::KnockedDown: Want = BodyT < 1.7f ? 26.f : 80.f; SmoothT = BodyT < 1.7f ? 0.09f : 0.4f; break;
	case EDinoBody::Dying: case EDinoBody::Dead: Want = 17.f; SmoothT = 0.2f; break;
	case EDinoBody::Resting: Want = SittingEye; break;
	default: break;
	}
	// Who falls into water floats: the eye stays above the surface.
	if (Depth > 3.f && !bSwim) Want = FMath::Max(Want, FMath::Min(Depth, SwimDepth) + 17.f);
	if (Dt > 0.f)
	{
		FMath::CriticallyDampedSmoothing(EyeH, EyeHV, Want, 0.f, Dt, SmoothT);
		FMath::CriticallyDampedSmoothing(SmoothZ, SmoothZV, (float)FeetPos.Z, bGround ? 0.f : (float)Vel.Z, Dt, bGround ? 0.075f : 0.02f);
		if (FMath::Abs(SmoothZ - FeetPos.Z) > 60.f) SmoothZ = (float)FeetPos.Z + 60.f * FMath::Sign(SmoothZ - (float)FeetPos.Z);
		// Knees take a landing.
		DipV += (-Dip * 150.f - DipV * 19.f) * Dt;
		Dip = FMath::Clamp(Dip + DipV * Dt, -34.f, 10.f);
		const float Moving = bGround && !bSwim ? FMath::Clamp(V / 170.f, 0.f, 1.f) : 0.f;
		BobW = FMath::FInterpTo(BobW, Moving, Dt, 6.f);
		YawRate = FMath::Lerp(YawRate, FRotator::NormalizeAxis(LookRot.Yaw - PrevLook.Yaw) / Dt, 0.35f);
		PitchRate = FMath::Lerp(PitchRate, (LookRot.Pitch - PrevLook.Pitch) / Dt, 0.35f);
		PrevLook = LookRot;
		BreathPhase += Dt * FMath::Lerp(0.23f, 0.72f, Tired);
		if (BreathPhase > LastBreath + 1.f)
		{
			LastBreath = FMath::FloorToFloat(BreathPhase);
			if (UDinoAudioSubsystem* A = Sub<UDinoAudioSubsystem>(this); A && BodyNow != EDinoBody::Dead) BreathSound(*A, Tired);
		}
	}
	const FDinoRifleView& RV = Rifle->View();
	const float Calm = 1.f - 0.85f * FMath::Max(RV.AimAlpha, BinoAlpha);
	const float Run = FMath::Clamp((V - 230.f) / 280.f, 0.f, 1.f);
	const float Amp = BobW * CVarBob.GetValueOnGameThread() * Calm;
	// Two dips per stride; the lowest point is the moment when the foot takes the weight.
	const float Up = -FMath::Cos(UE_TWO_PI * Stride) * FMath::Lerp(1.05f, 2.7f, Run) * Amp;
	const float Lat = FMath::Sin(UE_PI * Stride) * FMath::Lerp(0.85f, 1.5f, Run) * Amp;
	const float Br = FMath::Sin(UE_TWO_PI * BreathPhase);
	const float BrAmp = FMath::Lerp(0.22f, 1.25f, Tired) * (BodyNow == EDinoBody::Dead ? 0.f : 1.f);
	const float SwimBob = bSwim ? 3.f * FMath::Sin((float)GetWorld()->GetTimeSeconds() * 1.9f) : 0.f;

	const FRotator Yaw(0.f, LookRot.Yaw, 0.f);
	FVector Pos(FeetPos.X, FeetPos.Y, SmoothZ + EyeH + Dip + Up + Br * BrAmp + SwimBob);
	Pos += Yaw.RotateVector(FVector(StanceNow == EDinoStance::Prone ? 35.f : 6.f, Lat, 0.f));
	if (BodyNow == EDinoBody::Kneel) Pos += Yaw.RotateVector(FVector(22.f * FMath::SmoothStep(0.f, 0.9f, BodyT), 0, 0));
	Pos.Z = FMath::Max(Pos.Z, DinoGame::Ground(Pos.X, Pos.Y) + 12.0);

	const FVector LocalV = Yaw.UnrotateVector(Vel);
	const float WantRoll = Dt > 0.f ? FMath::Clamp((float)LocalV.Y / 500.f, -1.f, 1.f) * 0.8f + FMath::Clamp(YawRate / 260.f, -1.f, 1.f) * 0.7f * BobW : 0.f;
	StrafeRoll = FMath::FInterpTo(StrafeRoll, WantRoll * Calm, Dt, 5.f);
	FRotator R = LookRot;
	// The eyes counter most of the head motion by looking at a point about 15 m ahead: no swimming horizon.
	R.Pitch += -FMath::RadiansToDegrees(FMath::Atan2(Up, 1500.f)) + Br * 0.16f * Tired * Calm + 0.12f * Run * Amp * FMath::Sin(UE_TWO_PI * Stride) + Dip * 0.05f;
	R.Yaw += -FMath::RadiansToDegrees(FMath::Atan2(Lat, 1500.f));
	R.Roll += StrafeRoll + 0.16f * Lat;
	const double T = GetWorld()->GetTimeSeconds();
	const float Still = 0.05f * (1.f + 1.6f * Tired) * Calm;
	R.Pitch += Still * DinoGame::Noise(T * 0.55, 1);
	R.Yaw += Still * DinoGame::Noise(T * 0.5, 2);
	if (BinoAlpha > 0.f) { R.Pitch += 0.05f * BinoAlpha * (1.f + 2.f * Tired) * DinoGame::Noise(T * 1.6, 3); R.Yaw += 0.05f * BinoAlpha * (1.f + 2.f * Tired) * DinoGame::Noise(T * 1.5, 4); }
	R += RV.CameraKick;
	const FQuat Q = R.Quaternion() * FRotator(FallPitch, 0.f, FallRoll).Quaternion();
	Camera->SetWorldLocationAndRotation(Pos, Q, false, nullptr, Dt > 0.f ? ETeleportType::None : ETeleportType::TeleportPhysics);

	// Field of view: the rifle speaks in terms of a 75 degree lens, the player has his own setting.
	BinoAlpha = Dt > 0.f ? FMath::FInterpConstantTo(BinoAlpha, bBino ? 1.f : 0.f, Dt, 4.5f) : BinoAlpha;
	const float Own = FMath::Clamp(UDinoGameSettings::Get()->FieldOfView, 55.f, 110.f);
	const float Ratio = FMath::Tan(FMath::DegreesToRadians(RV.FovDeg * 0.5f)) / FMath::Tan(FMath::DegreesToRadians(37.5f));
	float Fov = FMath::RadiansToDegrees(2.f * FMath::Atan(Ratio * FMath::Tan(FMath::DegreesToRadians(Own * 0.5f))));
	Fov = FMath::Lerp(Fov, RV.FovDeg, RV.ScopeAlpha);
	Fov += 3.f * Run * BobW;
	Fov = FMath::Lerp(Fov, 11.f, DinoGame::MinJerk(BinoAlpha));
	if (BodyNow == EDinoBody::Kneel) Fov -= 14.f * FMath::SmoothStep(0.2f, 1.4f, BodyT);
	Camera->SetFieldOfView(FMath::Clamp(Fov, 2.f, 120.f));

	FPostProcessSettings& PP = Camera->PostProcessSettings;
	PP.bOverride_VignetteIntensity = Hurt > 0.02f;
	PP.VignetteIntensity = 0.4f + 1.3f * Hurt;
	PP.bOverride_ColorSaturation = Hurt > 0.02f;
	PP.ColorSaturation = FVector4(1, 1, 1, 1.0 - 0.55 * Hurt);
	// The eye rests on the picture in the scope, everything beside it melts away.
	const bool bGlass = RV.ScopeAlpha > 0.03f && BinoAlpha < 0.01f;
	PP.bOverride_DepthOfFieldFocalDistance = PP.bOverride_DepthOfFieldFstop = PP.bOverride_DepthOfFieldSensorWidth = bGlass;
	PP.DepthOfFieldFocalDistance = bGlass ? RV.LensDistance : 0.f;
	PP.DepthOfFieldFstop = FMath::Lerp(32.f, 15.f, RV.ScopeAlpha);
	PP.DepthOfFieldSensorWidth = 24.9f;
	Camera->PostProcessBlendWeight = 1.f;
	if (AController* C = GetController()) C->SetControlRotation(LookRot);
}

void ADinoHunterCharacter::CalcCamera(float DeltaTime, FMinimalViewInfo& OutResult)
{
	Super::CalcCamera(DeltaTime, OutResult);
	// Wider screens than 16:9 see more at the sides instead of less above and below.
	if (GEngine && GEngine->GameViewport)
	{
		FVector2D S = FVector2D::ZeroVector;
		GEngine->GameViewport->GetViewportSize(S);
		const float Wide = S.Y > 1.0 ? (float)(S.X / S.Y) / (16.f / 9.f) : 1.f;
		if (Wide > 1.01f) OutResult.FOV = FMath::RadiansToDegrees(2.f * FMath::Atan(FMath::Tan(FMath::DegreesToRadians(OutResult.FOV * 0.5f)) * Wide));
	}
	if (Rifle && BinoAlpha < 0.01f && BodyNow != EDinoBody::Dead) Rifle->ThroughScope(OutResult);
}

void ADinoHunterCharacter::TickTorch(float Dt)
{
	Torch->SetVisibility(bTorch, false);
	TorchSpill->SetVisibility(bTorch, false);
	if (!bTorch) { TorchRot = LookRot; return; }
	// Held in the left hand: lags behind the eyes, sways with the steps.
	const float K = 1.f - FMath::Exp(-Dt * 9.f);
	TorchRot.Yaw += FRotator::NormalizeAxis(LookRot.Yaw - TorchRot.Yaw) * K;
	TorchRot.Pitch += (LookRot.Pitch - TorchRot.Pitch) * K;
	const double T = GetWorld()->GetTimeSeconds();
	FRotator R = TorchRot;
	R.Pitch += -1.5f + BobW * 1.1f * FMath::Sin(UE_TWO_PI * Stride) + 0.5f * DinoGame::Noise(T * 0.7, 11);
	R.Yaw += 1.2f + BobW * 1.4f * FMath::Sin(UE_PI * Stride) + 0.5f * DinoGame::Noise(T * 0.6, 12);
	Torch->SetWorldLocationAndRotation(Camera->GetComponentTransform().TransformPosition(FVector(18.f, -27.f, -30.f)), R);
	const float Cd = CVarTorch.GetValueOnGameThread();
	Torch->SetIntensity(Cd);
	TorchSpill->SetIntensity(Cd * 0.004f);
}

// ---------------------------------------------------------------- hands

void ADinoHunterCharacter::TickUse(float Dt)
{
	UseTimer -= Dt;
	if (UseTimer > 0.f) return;
	UseTimer = 0.12f;
	Use = FDinoUse();
	if (BodyNow != EDinoBody::Free || bSwim || bAim || BinoAlpha > 0.1f) return;
	const FVector E = Eye(), D = LookRot.Vector();
	auto Facing = [&](const FVector& P, float Cos) { return FVector::DotProduct((P - E).GetSafeNormal(), D) > Cos; };

	TArray<ADinoAnimal*> L;
	DinoGame::Animals(GetWorld(), L);
	for (ADinoAnimal* A : L)
	{
		if (!A->IsDead()) continue;
		const FDinoKill* K = FindKill(A);
		if (K && K->bInspected) continue;
		const FVector C = DinoGame::Center(A);
		if (FVector::Dist2D(C, FeetPos) < 170.f + DinoGame::Length(A) * 0.45f && Facing(C, 0.6f)) { Use.Kind = FDinoUse::Animal; Use.Beast = A; Use.Pos = C; return; }
	}
	FVector Fire, Book;
	if (UDinoDirector* Dir = Sub<UDinoDirector>(this); Dir && Dir->CampSpots(FeetPos, Fire, Book))
	{
		// Fire and book are close to each other: the one he looks at counts.
		const FVector Flames = Fire + FVector(0, 0, 20);
		const double ToBook = FVector::DotProduct((Book - E).GetSafeNormal(), D), ToFire = FVector::DotProduct((Flames - E).GetSafeNormal(), D);
		const bool bBook = FVector::Dist(Book, E) < 230.f && ToBook > 0.93, bFire = FVector::Dist2D(Fire, FeetPos) < 430.f && ToFire > 0.7;
		if (bBook && (!bFire || ToBook > ToFire)) { Use.Kind = FDinoUse::Book; Use.Pos = Book; return; }
		if (bFire) { Use.Kind = FDinoUse::Fire; Use.Pos = Fire; return; }
	}
	const UDinoWorldFx* Fx = Sub<UDinoWorldFx>(this);
	if (!Fx || SpeedMS() > 2.6f) return;
	float Best = 0.88f;
	for (const FDinoTrack& T : Fx->Tracks())
	{
		if (T.Species == EDinoSpecies::None || FVector::DistSquared(T.Pos, FeetPos) > FMath::Square(270.0)) continue;
		const float C = (float)FVector::DotProduct((T.Pos - E).GetSafeNormal(), D);
		if (C > Best) { Best = C; Use.Kind = FDinoUse::Track; Use.Print = T; Use.Pos = T.Pos; }
	}
	for (const FDinoBloodDrop& B : Fx->Blood())
	{
		if (FVector::DistSquared(B.Pos, FeetPos) > FMath::Square(250.0)) continue;
		const float C = (float)FVector::DotProduct((B.Pos - E).GetSafeNormal(), D) - 0.02f;
		if (C > Best) { Best = C; Use.Kind = FDinoUse::Blood; Use.Drop = B; Use.Pos = B.Pos; }
	}
}

namespace
{
	FString AgeText(float Hours)
	{
		if (Hours < 0.15f) return DINO_LABEL(TEXT("совсем свежий"), TEXT("very fresh"));
		if (Hours < 1.f) return DINO_LABEL(TEXT("оставлен меньше часа назад"), TEXT("less than an hour old"));
		if (Hours < 3.f) return DINO_LABEL(TEXT("оставлен час-два назад"), TEXT("one or two hours old"));
		if (Hours < 8.f) return DINO_LABEL(TEXT("нескольких часов от роду"), TEXT("several hours old"));
		return DINO_LABEL(TEXT("старый, края осыпались"), TEXT("old, edges crumbling"));
	}
}

void ADinoHunterCharacter::ReadTrack(const FDinoTrack& T)
{
	SetBody(EDinoBody::Kneel);
	BodyLook = T.Pos;
	bHasBodyLook = true;
	const UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(this);
	const float Hours = (float)(GetWorld()->GetTimeSeconds() - T.Time) * (Env ? Env->HoursPerSecond : 0.0083f);
	const float Rel = T.LengthCm / DinoGame::Body(T.Species).PrintCm;
	const TCHAR* Size = Rel < 0.72f ? DINO_LABEL(TEXT(", молодой"), TEXT(", young")) : Rel > 1.12f ? DINO_LABEL(TEXT(", крупный"), TEXT(", large")) : TEXT("");
	ShowNote(DINO_MESSAGE(TEXT("%s%s. След %s.\nВедёт %s."), TEXT("%s%s. Track is %s.\nHeading %s."), *DinoGame::NameRu(T.Species), Size, *AgeText(Hours), *DinoGame::HeadingRu(T.YawDeg)), 7.f);
	if (UDinoAudioSubsystem* A = Sub<UDinoAudioSubsystem>(this)) A->Play2D(TEXT("cloth_move"), 0.5f);
}

void ADinoHunterCharacter::ReadBlood(const FDinoBloodDrop& D)
{
	SetBody(EDinoBody::Kneel);
	BodyLook = D.Pos;
	bHasBodyLook = true;
	const FDinoKill* Hot = nullptr;
	for (const FDinoKill& K : KillList) if (!K.bInspected && (!Hot || K.Time > Hot->Time)) Hot = &K;
	const double Min = (GetWorld()->GetTimeSeconds() - D.Time) / 60.0;
	FString Kind = DINO_LABEL(TEXT("Кровь."), TEXT("Blood."));
	if (Hot)
	{
		switch (Hot->Last.MainZone)
		{
		case EDinoHitZone::Lungs: Kind = DINO_LABEL(TEXT("Кровь светлая, с пузырьками: задето лёгкое. Далеко не уйдёт."), TEXT("Light, frothy blood. Lung hit. It cannot go far.")); break;
		case EDinoHitZone::Heart: Kind = DINO_LABEL(TEXT("Крови очень много. Зверь рядом."), TEXT("A lot of blood. The animal is nearby.")); break;
		case EDinoHitZone::Gut: Kind = DINO_LABEL(TEXT("Кровь тёмная, с зеленью: ранен в брюхо. Лучше выждать."), TEXT("Dark blood with green flecks. Gut hit. Give it time.")); break;
		case EDinoHitZone::Leg: case EDinoHitZone::Flesh: case EDinoHitZone::Tail: Kind = DINO_LABEL(TEXT("Капли редкие и яркие: рана лёгкая."), TEXT("Scattered bright drops. A light wound.")); break;
		default: Kind = DINO_LABEL(TEXT("Кровь тёмная, густая."), TEXT("Dark, thick blood.")); break;
		}
	}
	ShowNote(Kind + (Min < 2.0 ? DINO_LABEL(TEXT("\nСовсем свежая."), TEXT("\nVery fresh.")) : DINO_LABEL(TEXT("\nУже подсыхает."), TEXT("\nStarting to dry."))), 6.f);
}

void ADinoHunterCharacter::ShowNote(const FString& Text, float Seconds)
{
	Note = Text;
	NoteFrom = GetWorld()->GetTimeSeconds();
	NoteTo = NoteFrom + Seconds;
}

float ADinoHunterCharacter::NoteAlpha() const
{
	const double T = GetWorld()->GetTimeSeconds();
	return (float)FMath::Min(FMath::Clamp((T - NoteFrom) / 0.6, 0.0, 1.0), FMath::Clamp((NoteTo - T) / 1.0, 0.0, 1.0));
}

void ADinoHunterCharacter::Publish()
{
	UDinoEventSubsystem* Ev = Sub<UDinoEventSubsystem>(this);
	if (!Ev) return;
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	TellWeakness(Sub<UDinoPopulationSubsystem>(this), FMath::Clamp(1.f - Life, 0.f, 1.f));
	FDinoHunterInfo& H = Ev->Hunter;
	H.bPresent = BodyNow != EDinoBody::Away;
	H.bAlive = BodyNow != EDinoBody::Dying && BodyNow != EDinoBody::Dead;
	H.Feet = FeetPos;
	H.Eye = Eye();
	H.Velocity = Vel;
	H.HeightCm = FMath::Max(30.f, EyeH + 11.f) - (bSwim ? SwimDepth : FMath::Min(Depth, 100.f));
	const float Cover = M.IsLoaded() ? M.Undergrowth(FeetPos.X, FeetPos.Y) * (1.f - 0.6f * M.Trail(FeetPos.X, FeetPos.Y)) : 0.f;
	const float ByStance = StanceNow == EDinoStance::Prone ? 0.97f : StanceNow == EDinoStance::Crouch ? 0.8f : 0.42f;
	Exposure = 1.f - Cover * ByStance;
	// A trunk within arm's reach breaks the silhouette.
	for (const FDinoTrunk* T : Near)
	{
		if (T->Kind <= 2 && T->RadiusCm > 18.f && FVector2D::Distance(FVector2D(FeetPos), FVector2D(T->Base.X, T->Base.Y)) < T->RadiusCm + 90.f) { Exposure *= 0.7f; break; }
	}
	H.Exposure = FMath::Clamp(Exposure, 0.03f, 1.f);
	H.bAiming = bAim;
	H.bTorch = bTorch;
	H.LastShotTime = LastShotTime;
	H.LastShotPos = LastShotPos;
}
