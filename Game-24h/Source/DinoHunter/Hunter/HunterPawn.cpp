#include "Hunter/HunterPawn.h"
#include "Hunter/HunterBallistics.h"
#include "Hunter/HunterMovement.h"
#include "FP/FieldRifle.h"
#include "Capture/DinoSceneParams.h"
#include "Nature/NatureSubsystem.h"
#include "Nature/NatureDirector.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Dino/Dinosaur.h"
#include "DinoHunterModule.h"
#include "Fx/DinoFx.h"
#include "Fx/DinoTracks.h"
#include "Sound/DinoSound.h"
#include "AudioDevice.h"
#include "Camera/CameraComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Hunter/HunterScope.h"
#include "TextureResource.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerInput.h"
#include "GameFramework/WorldSettings.h"
#include "Materials/MaterialInstanceDynamic.h"

static float To(float V, float Target, float Dt, float Tau) { return Target + (V - Target) * FMath::Exp(-Dt / FMath::Max(1e-4f, Tau)); }
template <class T> static void Spring(T& X, T& V, const T& Target, float Hz, float Damp, float Dt)
{
	// implicit, stable at any frame time
	const float W = 2 * PI * Hz, K = W * W, D = 2 * Damp * W;
	V = (V + (Target - X) * (K * Dt)) / (1.f + D * Dt + K * Dt * Dt);
	X += V * Dt;
}

/** sound set of the audio team for a surface */
static const TCHAR* StepName(EDinoSurface S, const FHunterNature& N)
{
	switch (S)
	{
	case EDinoSurface::Mud: return TEXT("mud"); case EDinoSurface::Moss: return TEXT("moss"); case EDinoSurface::Grass: return TEXT("grass"); case EDinoSurface::Gravel: case EDinoSurface::LakeBed: return TEXT("gravel");
	case EDinoSurface::Rock: case EDinoSurface::Ice: case EDinoSurface::Wood: return TEXT("rock"); case EDinoSurface::Water: return TEXT("water"); case EDinoSurface::Snow: return TEXT("snow");
	default: return N.LeafFall > .4f && N.Wetness < .5f ? TEXT("leaves") : TEXT("forest");
	}
}

ADinoHunterPawn::ADinoHunterPawn(const FObjectInitializer& Init) : Super(Init.SetDefaultSubobjectClass<UHunterMovement>(ACharacter::CharacterMovementComponentName).DoNotCreateDefaultSubobject(ACharacter::MeshComponentName))
{
	PrimaryActorTick.bCanEverTick = true;
	Legs = Cast<UHunterMovement>(GetCharacterMovement());
	GetCapsuleComponent()->InitCapsuleSize(28.f, 88.f);
	GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Visibility, ECR_Ignore);
	bUseControllerRotationYaw = true;
	ViewRoot = CreateDefaultSubobject<USceneComponent>(TEXT("ViewRoot")); ViewRoot->SetupAttachment(GetCapsuleComponent()); ViewRoot->SetUsingAbsoluteLocation(true); ViewRoot->SetUsingAbsoluteRotation(true);
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera")); Camera->SetupAttachment(ViewRoot); Camera->bUsePawnControlRotation = false;
	RifleRoot = CreateDefaultSubobject<USceneComponent>(TEXT("RifleRoot")); RifleRoot->SetupAttachment(ViewRoot);
	FieldRifle = CreateDefaultSubobject<UFieldRifle>(TEXT("FieldRifle"));

	Around = CreateDefaultSubobject<USceneCaptureComponent2D>(TEXT("ScopeSurround")); Around->SetupAttachment(ViewRoot);
	Around->bCaptureEveryFrame = false; Around->bCaptureOnMovement = false; Around->bAlwaysPersistRenderingState = true; Around->CaptureSource = SCS_FinalColorLDR; Around->FOVAngle = 84.f;
	Around->ShowFlags.SetMotionBlur(false); Around->ShowFlags.SetBloom(false); Around->ShowFlags.SetLumenReflections(false); Around->ShowFlags.SetLumenGlobalIllumination(false); Around->ShowFlags.SetAmbientOcclusion(false);
	Around->ShowFlags.SetTemporalAA(false); Around->ShowFlags.SetDepthOfField(false); Around->ShowFlags.SetContactShadows(false);

	auto Box = [&](const TCHAR* Name, const TCHAR* Path, FVector At, FVector SizeCm, FRotator Rot = FRotator::ZeroRotator)
	{
		UStaticMeshComponent* C = CreateDefaultSubobject<UStaticMeshComponent>(Name); C->SetupAttachment(RifleRoot);
		C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, Path)); C->SetRelativeLocationAndRotation(At, Rot); C->SetRelativeScale3D(SizeCm / 100.);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision); C->SetCastShadow(false); Boxes.Add(C); return C;
	};
	const TCHAR* Cube = TEXT("/Engine/BasicShapes/Cube.Cube"); const TCHAR* Cyl = TEXT("/Engine/BasicShapes/Cylinder.Cylinder");
	const FRotator Lie(90, 0, 0);
	Box(TEXT("Butt"), Cube, FVector(-20, 0, -4), FVector(32, 3.6, 9)); Box(TEXT("Stock"), Cube, FVector(20, 0, 1.5), FVector(52, 4.2, 5));
	Box(TEXT("Receiver"), Cube, FVector(13, 0, 5), FVector(24, 3.2, 3.2)); Box(TEXT("Barrel"), Cyl, FVector(49, 0, 5), FVector(2, 2, 48), Lie);
	Box(TEXT("Tube"), Cyl, FVector(20, 0, 9.5), FVector(2.6, 2.6, 22), Lie); Box(TEXT("Ocular"), Cyl, FVector(9.2, 0, 9.5), FVector(4.3, 4.3, 6.2), Lie); Box(TEXT("Objective"), Cyl, FVector(33, 0, 9.5), FVector(4.8, 4.8, 8), Lie);
	Box(TEXT("RightHand"), Cube, FVector(0, 1, -3), FVector(9, 7, 8)); Box(TEXT("LeftHand"), Cube, FVector(36, 0, -2), FVector(10, 8, 6));
	BoltBox = Box(TEXT("Bolt"), Cyl, FVector(12, 4, 5), FVector(1.4, 1.4, 7)); RoundBox = Box(TEXT("Round"), Cyl, FVector(16, 0, 8), FVector(1.3, 1.3, 8.5), Lie);
	BulletMesh = Box(TEXT("BulletMesh"), TEXT("/Engine/BasicShapes/Sphere.Sphere"), FVector::ZeroVector, FVector(3.1, .78, .78)); Boxes.Pop();
	BulletMesh->SetUsingAbsoluteLocation(true); BulletMesh->SetUsingAbsoluteRotation(true); BulletMesh->SetUsingAbsoluteScale(true); BulletMesh->SetVisibility(false);
}

void ADinoHunterPawn::BeginPlay()
{
	Super::BeginPlay();
	if (AController* C = GetController()) PrimaryActorTick.AddPrerequisite(C, C->PrimaryActorTick);
	PrimaryActorTick.RemovePrerequisite(Legs, Legs->PrimaryComponentTick);
	Legs->PrimaryComponentTick.AddPrerequisite(this, PrimaryActorTick);
	const FHunterConfig& C = FHunterConfig::Get();
	Zoom = ZoomWish = C.ScopeStart; Geo = C.Geometry;
	Body.Reset(1);
	Gun.OnEvent = [this](EHunterRifleEvent E) { OnGun(E); };
	FeetZ = GetActorLocation().Z - GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	Eye = GetActorLocation() + FVector(0, 0, 74); FovNow = HipFov();
	if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(this)) S->RegisterScent(this, TEXT("Hunter"), 1.f);
	for (auto& RT : AroundRT) { RT = NewObject<UTextureRenderTarget2D>(this); RT->RenderTargetFormat = RTF_RGBA8; RT->ClearColor = FLinearColor::Black; RT->bAutoGenerateMips = false; RT->InitAutoFormat(640, 360); RT->UpdateResourceImmediate(true); }
	Around->HiddenActors.Add(this);
	if (FieldRifle->Equip(this,Legs))
	{
		ShowStandIn(false);
		if (UStaticMesh* Bullet = LoadObject<UStaticMesh>(nullptr,TEXT("/Game/Rifle/SM_Bullet.SM_Bullet")))
		{
			BulletMesh->SetStaticMesh(Bullet);
			BulletMesh->SetWorldScale3D(FVector::OneVector);
		}
	}
	if (GetWorld()->Scene) View = FSceneViewExtensions::NewExtension<FHunterScopeView>(GetWorld());
	if (UHunterBulletSubsystem* B = UHunterBulletSubsystem::Get(this))
	{
		B->OnHit.AddWeakLambda(this, [this](ADinosaur* D, const FDinoShotRecord& R) { if (BulletCamT >= 0 && BulletHold <= 0) { BulletHold = 1e-3f; BulletEnd = R.EntryWorld; } });
		B->OnEnd.AddWeakLambda(this, [this](const FHunterBullet& X) { if (X.Id == BulletId && BulletCamT >= 0 && BulletHold <= 0) { BulletHold = 1e-3f; BulletEnd = X.End; } });
	}
}

void ADinoHunterPawn::EndPlay(const EEndPlayReason::Type Why)
{
	if (BulletCamT >= 0) GetWorldSettings()->SetTimeDilation(1.f);
	if (FAudioDeviceHandle A = GetWorld()->GetAudioDevice(); A.IsValid()) A->SetTransientPrimaryVolume(1.f);
	if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(this)) S->UnregisterScent(this);
	View.Reset();
	Super::EndPlay(Why);
}

void ADinoHunterPawn::SetRifleGeometry(const FHunterRifleGeometry& G) { Geo = G; }
void ADinoHunterPawn::ShowStandIn(bool b) { bStandIn = b; for (UStaticMeshComponent* C : Boxes) C->SetVisibility(b); }
float ADinoHunterPawn::Speed() const { return float(GetVelocity().Size2D()) * .01f; }
float ADinoHunterPawn::HipFov() const { if (SceneFov > 0) return SceneFov; return FMath::Clamp(FHunterConfig::Get().Options.Fov, 55.f, 90.f); }
float ADinoHunterPawn::DegreesPerCount() const
{
	const FHunterConfig& C = FHunterConfig::Get();
	return C.DegPerCount * C.Options.Sensitivity * (Anim.bScoped ? C.Options.ScopeSensitivity * 1.15f / Zoom : 1.f);
}
FVector ADinoHunterPawn::AimDirection() const { return ViewRot.Vector(); }

void ADinoHunterPawn::Noise(EDinoNoise Type, float Db)
{
	Loud = FMath::Max(Loud, Db);
	if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(this)) S->EmitNoise(Type, FVector(Eye.X, Eye.Y, Under.bValid ? Under.Point.Z + 20. : Eye.Z), Db, this);
}
void ADinoHunterPawn::Sound2D(const TCHAR* Name, float Volume, float Pitch) { if (UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(this)) S->Play2D(Name, Volume, Pitch); }

// ------------------------------------------------------------------------------------------------------------------------ input

void ADinoHunterPawn::ReadKeys(float Dt, FHunterInput& O)
{
	const APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC || !PC->PlayerInput) return;
	const FHunterOptions& Opt = FHunterConfig::Get().Options;
	auto Down = [&](EHunterKey K) { for (const FKey& X : Opt.Keys[int32(K)]) if (PC->IsInputKeyDown(X)) return true; return false; };
	auto Hit = [&](EHunterKey K) { for (const FKey& X : Opt.Keys[int32(K)]) if (PC->WasInputKeyJustPressed(X)) return true; return false; };
	O.Move.X = float(Down(EHunterKey::Forward)) - float(Down(EHunterKey::Back));
	O.Move.Y = float(Down(EHunterKey::Right)) - float(Down(EHunterKey::Left));
	// raw counts: no smoothing, no acceleration
	O.Look.X = PC->PlayerInput->GetRawKeyValue(EKeys::MouseX); O.Look.Y = PC->PlayerInput->GetRawKeyValue(EKeys::MouseY);
	if (Opt.bInvertLook) O.Look.Y = -O.Look.Y;
	O.bSprint = Down(EHunterKey::Sprint); O.bJog = Down(EHunterKey::Jog); O.bAim = Down(EHunterKey::Aim); O.bFire = Down(EHunterKey::Fire);
	O.bCrouch = Hit(EHunterKey::Crouch); O.bProne = Hit(EHunterKey::Prone); O.bStep = Hit(EHunterKey::Step); O.bLoad = Hit(EHunterKey::Load);
	O.bInspect = Hit(EHunterKey::Inspect); O.bExamine = Hit(EHunterKey::Examine); O.bWind = Hit(EHunterKey::Wind);
	O.bJournal = Hit(EHunterKey::Journal); O.bMenu = Hit(EHunterKey::Menu); O.bHints = Hit(EHunterKey::Hints);
	O.Wheel = float(Hit(EHunterKey::ZoomIn)) - float(Hit(EHunterKey::ZoomOut));
}

void ADinoHunterPawn::Tick(float Dt)
{
	Super::Tick(Dt);
	In = FHunterInput();
	if (Driver) Driver->Drive(*this, Dt, In); else ReadKeys(Dt, In);
	if (In.bMenu) OnMenu.Broadcast();
	if (In.bHints) OnHints.Broadcast();
	if (!bDead && In.bJournal) OnJournal.Broadcast();
	if (bDead || !bControl || WakeT >= 0.f) { const FVector2D L = In.Look; In = FHunterInput(); if (WakeT > 2.5f) In.Look = L; }
	if (BulletCamT >= 0.f) { const bool bFire = In.bFire, bAim = In.bAim; In = FHunterInput(); In.bFire = bFire; In.bAim = bAim; }
	Look(In, Dt);
	Walk(In, Dt);
}

void ADinoHunterPawn::Look(const FHunterInput& I, float Dt)
{
	AController* C = GetController();
	if (!C) return;
	const float K = DegreesPerCount();
	LookDelta = I.Look * K;
	FRotator R = C->GetControlRotation();
	const float Lim = StanceNow == EHunterStance::Prone ? 35.f : 82.f;
	R.Yaw += LookDelta.X; R.Pitch = FMath::Clamp(FRotator::NormalizeAxis(R.Pitch) + LookDelta.Y, StanceNow == EHunterStance::Prone ? -28.f : -Lim, Lim); R.Roll = 0;
	C->SetControlRotation(R);
	YawRate = To(YawRate, float(LookDelta.X) / FMath::Max(Dt, 1e-4f), Dt, .12f);
}

void ADinoHunterPawn::SetStance(EHunterStance S)
{
	if (S == StanceNow) return;
	UCapsuleComponent* Cap = GetCapsuleComponent();
	const float New = S == EHunterStance::Stand ? 88.f : S == EHunterStance::Crouch ? 60.f : 28.f, Old = Cap->GetScaledCapsuleHalfHeight();
	if (New > Old)
	{
		FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterStand), false, this);
		if (GetWorld()->OverlapBlockingTestByChannel(GetActorLocation() + FVector(0, 0, New - Old + 3.f), FQuat::Identity, ECC_Pawn, FCollisionShape::MakeCapsule(25.f, New - 2.f), Q)) return; // a branch above the head
	}
	Cap->SetCapsuleHalfHeight(New);
	SetActorLocation(GetActorLocation() + FVector(0, 0, New - Old));
	StanceNow = S;
	Sound2D(TEXT("gear_cloth"), .6f);
}

void ADinoHunterPawn::Walk(const FHunterInput& I, float Dt)
{
	const FHunterConfig& C = FHunterConfig::Get();
	if (I.bCrouch) SetStance(StanceNow == EHunterStance::Crouch ? EHunterStance::Stand : EHunterStance::Crouch);
	if (I.bProne) SetStance(StanceNow == EHunterStance::Prone ? EHunterStance::Stand : EHunterStance::Prone);

	FVector2D M = I.Move; if (M.SizeSquared() > 1) M.Normalize();
	const FRotator Yaw(0, GetControlRotation().Yaw, 0);
	FVector Dir = Yaw.RotateVector(FVector(M.X, M.Y, 0));
	const bool bMoving = !Dir.IsNearlyZero();
	const bool bAiming = I.bAim || Anim.AimBlend > .3f;

	if (I.bStep && !bAiming)
	{
		if (StanceNow != EHunterStance::Stand) SetStance(EHunterStance::Stand);
		else if (!Legs->TryVault(C.VaultHeight * 100.f) && Body.Stamina > .12f && Under.WaterDepth < .5f) Jump();
	}
	bSprinting = I.bSprint && !bAiming && M.X > .5f && !Body.bExhausted && Under.WaterDepth < .45f && Gun.CanSprint() && !bBlocked && Legs->IsMovingOnGround();
	if (bSprinting && StanceNow != EHunterStance::Stand) { SetStance(EHunterStance::Stand); bSprinting = StanceNow == EHunterStance::Stand; }
	// Shift without strength left, or while the hands work on the bolt, is still a quick walk
	bJogging = !bSprinting && !bAiming && StanceNow == EHunterStance::Stand && (I.bJog || I.bSprint) && bMoving;

	float V = StanceNow == EHunterStance::Prone ? C.Prone : StanceNow == EHunterStance::Crouch ? C.Crouch : bSprinting ? C.Sprint : bJogging ? C.Jog : C.Walk;
	if (bAiming) V *= C.AimFactor;
	if (M.X < -.1f) V *= C.BackFactor; else if (FMath::Abs(M.Y) > .5f) V *= C.SideFactor;
	V *= .88f + .12f * Body.Health; if (Body.Health < .6f) V *= .8f;

	if (bMoving && Legs->CurrentFloor.IsWalkableFloor())
	{
		// uphill costs speed, a gentle way down gives a little, a steep one takes it back
		const FVector N = Legs->CurrentFloor.HitResult.ImpactNormal;
		const float Slope = -float(FVector::DotProduct(Dir, N)) / FMath::Max(.2f, float(N.Z));   // rise per run
		V *= Slope > 0 ? 1.f / (1.f + 1.6f * Slope) : FMath::Clamp(1.f - Slope * .25f - FMath::Square(Slope) * .9f, .5f, 1.06f);
	}
	if (Under.WaterDepth > .05f)
	{
		V *= 1.f - .72f * FMath::SmoothStep(.05f, C.WadeStop, Under.WaterDepth);
		// deeper than the chest: he does not go on
		float Z, D; FVector F;
		if (bMoving && Under.WaterDepth > C.WadeStop - .45f && FHunterEnv::Water(GetWorld(), GetActorLocation() + Dir * 60., Z, D, F) && D > C.WadeStop && D > Under.WaterDepth)
		{
			const FVector P = GetActorLocation(); float A = 0, B = 0, X;
			if (!FHunterEnv::Water(GetWorld(), P + FVector(60, 0, 0), Z, A, F)) A = 0; if (FHunterEnv::Water(GetWorld(), P - FVector(60, 0, 0), Z, X, F)) A -= X;
			if (!FHunterEnv::Water(GetWorld(), P + FVector(0, 60, 0), Z, B, F)) B = 0; if (FHunterEnv::Water(GetWorld(), P - FVector(0, 60, 0), Z, X, F)) B -= X;
			const FVector Down = FVector(A, B, 0).GetSafeNormal();
			Dir -= Down * FMath::Max(0., FVector::DotProduct(Dir, Down));
			if (Down.IsNearlyZero()) Dir = FVector::ZeroVector;
		}
	}
	V *= 1.f - .30f * FMath::Clamp(BrushTimer, 0.f, 1.f);
	Legs->WishSpeed = V * 100.f;
	Legs->MaxAcceleration = bSprinting ? 620.f : 700.f;
	if (!Legs->IsVaulting()) AddMovementInput(Dir, 1.f, true);
}

void ADinoHunterPawn::Landed(const FHitResult& Hit)
{
	Super::Landed(Hit);
	const float Fall = FMath::Abs(float(Legs->LastFallVelocity.Z)) * .01f;   // m/s
	if (Legs->IsVaulting() || Fall < 1.f) return;
	Land.Y -= FMath::Min(Fall * 26.f, 190.f);
	KnockVel.Y -= Fall * 4.f;
	Noise(EDinoNoise::Step, FMath::Min(46.f + Fall * 4.f, 78.f));
	Sound2D(*FString::Printf(TEXT("step_%s_land"), StepName(Under.Surface, FHunterEnv::Nature(GetWorld()))), FMath::Clamp(Fall / 5.f, .2f, 1.f));
	if (Fall > 8.5f) TakeHit(nullptr, FVector::ZeroVector, (Fall - 8.5f) / 7.f);
}

// ------------------------------------------------------------------------------------------------------------------------ after the legs

void ADinoHunterPawn::AfterMove(float Dt)
{
	if (Dt <= 0.f) return;
	const FHunterConfig& C = FHunterConfig::Get();
	UWorld* W = GetWorld();
	Under = FHunterEnv::Ground(W, GetActorLocation() - FVector(0, 0, GetCapsuleComponent()->GetScaledCapsuleHalfHeight()), this);
	Loud = To(Loud, 0.f, Dt, .35f); Fear = To(Fear, 0.f, Dt, 5.f); Tremble = To(Tremble, 0.f, Dt, .3f); Hurt = To(Hurt, FMath::Clamp((.75f - Body.Health) * 1.1f, 0.f, .75f), Dt, .8f);

	// room for the rifle in front: a trunk or rock at arm's length pushes the muzzle down
	BlockTimer -= Dt;
	if (BlockTimer <= 0.f)
	{
		BlockTimer = .08f;
		FHitResult H; FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterRoom), false, this);
		const FVector D = FRotator(FMath::Clamp(FRotator::NormalizeAxis(GetControlRotation().Pitch), -50.f, 60.f), GetControlRotation().Yaw, 0).Vector();
		bBlocked = StanceNow != EHunterStance::Prone && W->SweepSingleByChannel(H, Eye + FVector(0, 0, -12), Eye + FVector(0, 0, -12) + D * 78.f, FQuat::Identity, ECC_Visibility, FCollisionShape::MakeSphere(5.f), Q);
		FVector P, N; EDinoSurface S; if (!bBlocked) bBlocked = FHunterEnv::Trunk(W, Eye, Eye + D * 78.f, P, N, S);
	}

	// body and rifle
	FHunterBody::FNow Now;
	Now.Stance = StanceNow; Now.Speed = Speed(); Now.Climb = float(GetVelocity().Z) * .01f; Now.bSprint = bSprinting && Speed() > 3.2f; Now.bAiming = Anim.AimBlend > .8f; Now.bHoldWish = In.bSprint && In.bAim;
	Now.Fear = Fear; Now.Wind = float(FHunterEnv::Wind(W, Eye).Size()); Now.Disturb = Gun.Disturbance(); Now.WaterDepth = Under.WaterDepth;
	Body.Update(Dt, Now);
	if (Body.bBeat && (Body.Heart > 105.f || Body.bHolding)) Sound2D(TEXT("heart_beat"), Body.bHolding ? .35f : FMath::GetMappedRangeValueClamped(FVector2f(105, 165), FVector2f(.15f, .7f), Body.Heart));
	if (Body.BreathEffort() > .3f && Body.bExhale) Sound2D(TEXT("breath_release"), Body.BreathEffort());
	if (Body.bExhale && FHunterEnv::Nature(W).Temperature < 6.f)
		if (UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this)) Fx->Breath(Eye + ViewRot.RotateVector(FVector(11, 0, -8)), ViewRot.RotateVector(FVector(1, 0, -.35)), .5f + 1.5f * Body.BreathEffort());
	if (Body.bGasp) Sound2D(TEXT("breath_gasp"), 1.f);

	FHunterRifle::FWish Wish;
	Wish.bFire = In.bFire; Wish.bAim = In.bAim; Wish.bLoad = In.bLoad; Wish.bInspect = In.bInspect; Wish.bSprint = bSprinting && Speed() > 2.f;
	Wish.bBlocked = bBlocked || Legs->IsVaulting() || bDead || !bControl || Under.WaterDepth > 1.05f || WakeT >= 0.f;
	Gun.Update(Dt, Wish);
	Gun.Write(Anim);

	if (In.Wheel != 0.f && Anim.AimBlend > .5f)
	{
		const float Was = ZoomWish; ZoomWish = FMath::Clamp(ZoomWish * FMath::Pow(1.16f, In.Wheel), C.ScopeMin, C.ScopeMax);
		if (FMath::Abs(Was - ZoomWish) > .01f) OnGun(EHunterRifleEvent::Zoom);
	}
	Zoom = To(Zoom, ZoomWish, Dt, .07f);
	Anim.Magnification = Zoom; Anim.Breath = Body.Lungs; Anim.CrouchBlend = To(Anim.CrouchBlend, float(StanceNow), Dt, .14f);

	Steps(Dt);
	Head(Dt);
	PoseRifle(Dt);
	Dying(Dt);
	FindExamine();
	if (In.bExamine && Examine.Kind != FHunterExamine::EKind::None) OnExamine.Broadcast(Examine);
	if (In.bWind)
	{
		OnWindTest.Broadcast();
		if (UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this)) Fx->DryGrassPinch(Eye + ViewRot.RotateVector(FVector(45, -12, -14)));
	}

	// what the animals can notice
	const float Size = StanceNow == EHunterStance::Stand ? 1.f : StanceNow == EHunterStance::Crouch ? .5f : .18f;
	const float Move = .30f + .70f * FMath::Clamp(Speed() / 1.4f, 0.f, 1.9f) + FMath::Clamp(FMath::Abs(YawRate) / 200.f, 0.f, .3f);
	Seen = To(Seen, Size * Move * FMath::Lerp(.2f, 1.f, FHunterEnv::Nature(W).Daylight) * (1.f - .4f * FMath::Clamp(BrushTimer, 0.f, 1.f)), Dt, .2f);
	if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(this)) S->SetScentStrength(this, 1.f + 1.2f * Body.BreathEffort() - (Under.WaterDepth > .5f ? .3f : 0.f));

	BulletCamera(Dt);
	Scope(Dt);
	FieldRifle->Follow(Dt,Anim,RifleRoot->IsVisible(),bCapReady ? AroundRT[CapNew].Get() : nullptr,Zoom);
}

static float StepNoise(EDinoSurface S, const FHunterNature& N)
{
	switch (S)
	{
	case EDinoSurface::Moss: return -9.f; case EDinoSurface::Mud: return -2.f; case EDinoSurface::Grass: return -3.f + 3.f * (1.f - N.Wetness); case EDinoSurface::Gravel: return 9.f; case EDinoSurface::Rock: return 1.f;
	case EDinoSurface::LakeBed: return 4.f; case EDinoSurface::Water: return FHunterConfig::Get().NWater; case EDinoSurface::Snow: return 3.f + 6.f * N.Frost; case EDinoSurface::Ice: return 6.f; case EDinoSurface::Wood: return 4.f;
	default: return (6.f * N.LeafFall + 2.f) * (1.f - .8f * N.Wetness);   // dry leaves of autumn, silent when wet
	}
}

void ADinoHunterPawn::Steps(float Dt)
{
	const FHunterConfig& C = FHunterConfig::Get();
	UWorld* W = GetWorld();
	const FVector Vel = GetVelocity(); const float V = Speed();
	const bool bGround = Legs->IsMovingOnGround() || Legs->bSliding;
	StepAmount = To(StepAmount, bGround ? FMath::Clamp(V / 1.4f, 0.f, 1.f) + FMath::Clamp((V - 1.4f) / 3.6f, 0.f, 1.f) : 0.f, Dt, .12f);
	const float Length = StanceNow == EHunterStance::Prone ? .42f : StanceNow == EHunterStance::Crouch ? .52f : .42f + .22f * FMath::Max(V, .4f);
	const FHunterNature N = FHunterEnv::Nature(W);

	// plants pushed aside, rustle of the body in the undergrowth
	const float Brush = V > .1f ? FHunterEnv::Brush(W, GetActorLocation()) : BrushTimer * .98f;
	BrushTimer = To(BrushTimer, Brush, Dt, .25f);
	WaterTimer += Dt;
	if (WaterTimer > .1f)
	{
		WaterTimer = 0;
		if (V > .1f) FHunterEnv::Trample(W, Under.Point, StanceNow == EHunterStance::Prone ? 55.f : 34.f, Vel.GetSafeNormal(), StanceNow == EHunterStance::Prone ? .9f : .55f);
	}
	if (Under.WaterDepth > .03f)
	{
		const FVector Side = GetActorRightVector() * 13.;
		const float Swing = FMath::Sin(Anim.StepPhase * 2 * PI) * FMath::Min(V, 2.f);
		for (float S : { -1.f, 1.f }) FHunterEnv::WaterDisturb(W, FVector(Under.Point.X, Under.Point.Y, Under.WaterZ) + Side * S, Under.WaterDepth > .75f ? 17.f : 9.f, 1.f, Vel * (1.f + S * .8f * Swing / FMath::Max(V, .3f)));
	}

	if (!bGround || V < .12f) { if (V < .12f) StepDist = FMath::Min(StepDist, Length * .5f); return; }
	StepDist += V * Dt;
	Anim.StepPhase = FMath::Frac((StepCount % 2) * .5f + .5f * FMath::Clamp(StepDist / Length, 0.f, 1.f));
	if (StepDist < Length) return;
	StepDist -= Length; ++StepCount;
	const bool bLeft = StepCount % 2 == 0;
	const FVector Fwd = Vel.GetSafeNormal2D(), Right(-Fwd.Y, Fwd.X, 0);
	const float Width = StanceNow == EHunterStance::Prone ? 20.f : V > 3.f ? 6.f : 11.f;
	const FHunterGround G = FHunterEnv::Ground(W, Under.Point + Right * (bLeft ? -Width : Width) + Fwd * 12. + FVector(0, 0, 10), this);

	const bool bRun = V > 2.f;
	const float Base = StanceNow == EHunterStance::Prone ? C.NProne : StanceNow == EHunterStance::Crouch ? FMath::Lerp(C.NCrouch - 6.f, C.NCrouch, FMath::Clamp(V / C.Crouch, 0.f, 1.f))
		: V < 1.9f ? FMath::Lerp(C.NCrouch, C.NWalk, FMath::Clamp(V / C.Walk, 0.f, 1.f)) : V < 3.5f ? C.NJog : C.NSprint;
	const float Db = Base + StepNoise(G.Surface, N) + C.NBush * FMath::Clamp(BrushTimer, 0.f, 1.f);
	Noise(BrushTimer > .5f ? EDinoNoise::Brush : EDinoNoise::Step, Db);

	if (UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(this))
	{
		S->Play(*FString::Printf(TEXT("step_%s_%s"), StepName(G.Surface, N), bRun ? TEXT("run") : TEXT("slow")), G.Point, Db);
		if (BrushTimer > .3f) S->Play2D(TEXT("brush_fern"), BrushTimer * (bRun ? 1.f : .6f));
	}
	if (UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this)) Fx->FootFall(G.Point, Vel, G.Surface, 90.f, bRun ? 1.f : .4f);
	if (G.WaterDepth > .03f) { if (bRun || G.WaterDepth < .35f) FHunterEnv::WaterSplash(W, FVector(G.Point.X, G.Point.Y, G.WaterZ), 9.f, V * (bRun ? 130.f : 70.f), Fwd); }
	else if (StanceNow != EHunterStance::Prone)
		if (UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(this))
		{
			static const float Soft[] = { .35f, 1.f, .5f, .3f, .2f, 0.f, .6f, 0.f, 1.f, 0.f, 0.f, 0.f, 0.f, 0.f };
			const float Depth = FMath::Clamp(Soft[int32(G.Surface)] * (1.f + .5f * N.Wetness) * (bRun ? 1.2f : 1.f), 0.f, 1.f);
			if (Depth > .02f)
			{
				FDinoTrack K; K.bHunter = true; K.AnimalId = -1; K.bLeft = bLeft; K.Location = G.Point; K.Normal = G.Normal; K.Yaw = float(Fwd.Rotation().Yaw) + (bLeft ? -5.f : 5.f);
				K.Length = 31.f; K.Speed = V; K.Surface = G.Surface; K.Depth = Depth; T->AddTrack(K);
			}
		}
	// the weight arrives
	Land.Y -= (StanceNow == EHunterStance::Stand ? 5.f : 2.5f) * FMath::Min(V, 5.f);
}

void ADinoHunterPawn::Head(float Dt)
{
	const FHunterConfig& C = FHunterConfig::Get();
	const float HM = C.Options.HeadMotion;
	const float Feet = float(GetActorLocation().Z) - GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	// legs take up steps and roots
	if (FMath::Abs(Feet - FeetZ) > 120.f) FeetZ = Feet;
	FeetZ = To(FeetZ, Feet, Dt, Legs->IsFalling() || Legs->IsVaulting() ? .02f : .085f);
	FeetZ = FMath::Clamp(FeetZ, Feet - 40.f, Feet + 40.f);
	float Want = (StanceNow == EHunterStance::Stand ? C.EyeStand : StanceNow == EHunterStance::Crouch ? C.EyeCrouch : C.EyeProne) * 100.f;
	if (Legs->IsVaulting()) Want -= 26.f * FMath::Sin(PI * Legs->VaultAlpha());
	Spring(EyeHeight, EyeHeightVel, Want, StanceNow == EHunterStance::Prone ? 1.15f : 1.5f, .95f, Dt);

	const float V = Speed(), P = Anim.StepPhase * 2 * PI, A = StepAmount;
	const float Run = FMath::Clamp(A - 1.f, 0.f, 1.f), Wk = FMath::Min(A, 1.f), Low = StanceNow == EHunterStance::Stand ? 1.f : .6f, Aim = 1.f - .6f * Anim.AimBlend;
	// lowest just after the foot lands, highest over the standing leg
	const float Up = -FMath::Cos(2 * P - .5f), Side = FMath::Sin(P + .15f);
	const FVector B = FVector(.4f * FMath::Sin(2 * P) * (Wk + 1.5f * Run), Side * (1.15f * Wk + 1.3f * Run), Up * (1.45f * Wk + 2.6f * Run)) * Low * Aim * HM;
	const FRotator BR(Up * (.10f * Wk + .32f * Run) * Low * Aim * HM, Side * (.09f * Wk + .30f * Run) * Low * Aim * HM, Side * (.16f * Wk + .55f * Run) * Low * Aim * HM);
	Bob = B; BobRot = BR;
	Spring(Land.X, Land.Y, 0., 2.6f, .55f, Dt);
	Spring(Knock, KnockVel, FVector::ZeroVector, 1.6f, .45f, Dt);
	// into the turn, like on a path; none when standing
	const float LeanTo = FMath::Clamp(YawRate * V * .0028f, -2.2f, 2.2f) + FMath::Clamp(float(FVector::DotProduct(GetVelocity(), GetActorRightVector())) * .0022f, -.7f, .7f);
	Lean = To(Lean, LeanTo * HM * Aim, Dt, .22f);
	StanceBlend = To(StanceBlend, StanceNow == EHunterStance::Prone ? 1.f : 0.f, Dt, .3f);

	const FRotator Ctl = GetControlRotation(); const FRotator Yaw(0, Ctl.Yaw, 0);
	const float Breath = Body.Lungs * (.22f + 1.0f * Body.BreathEffort()) * HM;
	Eye = FVector(GetActorLocation().X, GetActorLocation().Y, FeetZ + EyeHeight + Bob.Z + Land.X * HM + Breath * .8f);
	Eye += Yaw.RotateVector(FVector(Bob.X + 7.f + 14.f * FMath::Clamp(-FRotator::NormalizeAxis(Ctl.Pitch) / 80.f, 0.f, 1.f), Bob.Y, 0));
	if (Under.WaterDepth > 0.f) Eye.Z = FMath::Max(Eye.Z, double(Under.WaterZ) + 12.);

	const float Aimed = Anim.AimBlend;
	const FVector2D Sw = Body.Sway * Aimed;
	const float t = GetWorld()->GetTimeSeconds();
	const float Tr = Tremble * .5f;
	ViewRot = FRotator(Ctl.Pitch + BR.Pitch + Breath * .10f * (1.f - Aimed) + Land.X * .07f * HM + Kick.Y + Sw.Y + Knock.X + Tr * FMath::Sin(t * 71.f), Ctl.Yaw + BR.Yaw + Kick.X + Sw.X + Knock.Y + Tr * .6f * FMath::Sin(t * 57.f), BR.Roll + Lean + Knock.Z);
	ViewRot.Pitch = FMath::Clamp(FRotator::NormalizeAxis(ViewRot.Pitch), -88.f, 88.f);
}

// ------------------------------------------------------------------------------------------------------------------------ rifle

void ADinoHunterPawn::PoseRifle(float Dt)
{
	// recoil: a hard push, back on target in about half a second
	Spring(Kick, KickVel, FVector2D::ZeroVector, 1.55f, .72f, Dt);
	Spring(Back, BackVel, FVector::ZeroVector, 2.3f, .7f, Dt);
	Spring(KickRoll, KickRollVel, 0.f, 2.f, .6f, Dt);
	Anim.Sway = Body.Sway; Anim.StepAmount = StepAmount;
	const float A = Anim.AimBlend, Free = 1.f - A, now = GetWorld()->GetTimeSeconds();
	FHunterMoves::FWalk St; St.Phase = Anim.StepPhase; St.Walk = FMath::Min(StepAmount, 1.f); St.Run = FMath::Clamp(StepAmount - 1.f, 0.f, 1.f); St.Free = Free + .08f * A;
	// arms are never quite still
	const FVector2D Drift(FMath::Sin(now * .83f) + .6f * FMath::Sin(now * 1.37f + 1.f), FMath::Sin(now * .71f + 2.f) + .5f * FMath::Sin(now * 1.61f));
	const FVector Extra = Back + FVector(0, Drift.X * .07, Body.Lungs * .18f * (1.f + Body.BreathEffort()) - FMath::Clamp(Land.X, -8., 8.) * .12f) * Free;
	const FRotator Soft(float(Body.Sway.Y * 1.5 + Drift.Y * .14 + Body.Lungs * .22f) * Free, float(Body.Sway.X * 1.5 + Drift.X * .16) * Free, float(Drift.X) * .25f * Free);
	Anim.RecoilOffset = Back; Anim.RecoilRotation = FRotator(float(Kick.Y) * (2.3f - 2.05f * A), float(Kick.X) * .5f * (1.f - A), KickRoll);
	Anim.RifleInView = Moves.Update(Dt, Anim, Gun.Aim(), Gun.Raising(), StanceBlend, HipFov(), LookDelta / FMath::Max(Dt, 1e-4f), St, Extra, Soft + Anim.RecoilRotation, Geo.Ocular, FHunterConfig::Get().EyeDistance);
	Anim.LookLag = Moves.Trail();

	// the eye behind the ocular: how well it stays in the exit pupil
	const float t = now;
	const float Eff = Body.BreathEffort(), D = Gun.Disturbance();
	FVector2D Want(FMath::Clamp(-YawRate * .0011f * Zoom / 4.f, -.35f, .35f), Body.Lungs * (.02f + .22f * Eff));
	Want += FVector2D(FMath::Sin(t * 2.1f) * .06f, FMath::Sin(t * 3.3f) * .08f) * (StepAmount * 3.f) + FVector2D(.30f * D * FMath::Sin(t * 5.f), -.36f * D);
	Spring(EyeOff, EyeOffVel, Want, 2.4f, .62f, Dt);
	Judder *= FMath::Exp(-Dt / .06f);
	Anim.EyeOffset = EyeOff;

	if (bStandIn && BoltBox)
	{
		const float Ang = FMath::DegreesToRadians(70.f * Anim.BoltAngle - 20.f);
		BoltBox->SetRelativeLocationAndRotation(FVector(10 - 9.5 * Anim.BoltTravel, 4.6 * FMath::Cos(Ang), 5 + 4.6 * FMath::Sin(Ang)), FRotator(0, 0, 90.f - FMath::RadiansToDegrees(Ang)));
		RoundBox->SetVisibility((Anim.bExtracting || Anim.bFeeding || Anim.bCartridgeInHand) && !Anim.bScoped);
		const float Lp = Anim.Phase == EHunterRiflePhase::LoadPress ? Anim.PhaseTime : 0.f;
		RoundBox->SetRelativeLocation(Anim.bCartridgeInHand ? FVector(15, 1, 14 - 10 * Lp - (Anim.Phase == EHunterRiflePhase::LoadReach ? 14 * (1 - Anim.PhaseTime) : 0)) : FVector(16 - 9.5 * Anim.BoltTravel, 0, 5.5));
	}
	ViewRoot->SetWorldLocationAndRotation(Eye, ViewRot);
	RifleRoot->SetRelativeTransform(Anim.RifleInView);
}

void ADinoHunterPawn::OnGun(EHunterRifleEvent E)
{
	using G = EHunterRifleEvent;
	const FHunterConfig& C = FHunterConfig::Get();
	KnockVel += Moves.Kick(E, Anim.AimBlend, StanceNow == EHunterStance::Prone ? .55f : StanceNow == EHunterStance::Crouch ? .8f : 1.f) * C.Options.HeadMotion;
	switch (E)
	{
	case G::Raise: Sound2D(TEXT("rifle_raise")); break;
	case G::Lower: Sound2D(TEXT("rifle_lower")); break;
	case G::DryClick: Sound2D(TEXT("rifle_dry_click")); Noise(EDinoNoise::Bolt, 45.f); break;
	case G::BoltUnlocked: Sound2D(TEXT("rifle_bolt_up")); Noise(EDinoNoise::Bolt, C.NBolt - 5.f); EyeOffVel += FVector2D(1.4, .8); break;
	case G::BoltBack: Sound2D(TEXT("rifle_bolt_back")); Noise(EDinoNoise::Bolt, C.NBolt); EyeOffVel += FVector2D(.4, -2.2); BackVel.X -= 18 * Anim.AimBlend; break;
	case G::BoltForward: Sound2D(TEXT("rifle_bolt_forward")); Noise(EDinoNoise::Bolt, C.NBolt); BackVel.X += 14 * Anim.AimBlend; break;
	case G::BoltLocked: Sound2D(TEXT("rifle_bolt_down")); Noise(EDinoNoise::Bolt, C.NBolt - 6.f); break;
	case G::CartridgeIn: Sound2D(TEXT("rifle_cartridge_in")); Noise(EDinoNoise::Bolt, C.NCartridge); break;
	case G::LoadReach: Sound2D(TEXT("gear_cloth"), .5f); break;
	case G::Zoom: Sound2D(TEXT("rifle_scope_touch"), .6f); break;
	case G::CaseEjected:
		FieldRifle->Eject();
		if (UHunterBulletSubsystem* B = UHunterBulletSubsystem::Get(this))
			B->PlayDelayed(Under.WaterDepth > .03f ? TEXT("rifle_case_water") : Under.Bed == EDinoSurface::Rock || Under.Bed == EDinoSurface::Gravel ? TEXT("rifle_case_rock") : TEXT("rifle_case_dirt"), Under.Point + GetActorRightVector() * 90.);
		break;
	case G::Shot: Shoot(); break;
	default: break;
	}
	if (E==G::DryClick || E==G::CaseEjected || E==G::CartridgeIn || E==G::BoltLocked)
	{
		const TCHAR* Action=E==G::DryClick ? TEXT("dry") : E==G::CaseEjected ? TEXT("eject") :
			E==G::CartridgeIn ? TEXT("load") : TEXT("close");
		FHunterEnv::Event(TEXT("rifle"),this,RifleRoot->GetComponentLocation(),
			FString::Printf(TEXT("{\"action\":\"%s\",\"loaded\":%d,\"fired\":%d}"),Action,Gun.Loaded(),Gun.Fired));
	}
	OnRifle.Broadcast(E, RifleRoot->GetComponentTransform());
}

void ADinoHunterPawn::Shoot()
{
	const FHunterConfig& C = FHunterConfig::Get();
	UHunterBulletSubsystem* B = UHunterBulletSubsystem::Get(this);
	FRandomStream R = FDinoRandom::Stream(TEXT("kick"), ++SoundSeq);
	FVector Muzzle, Dir;
	if (Anim.AimBlend > .9f)
	{
		const FQuat Q = ViewRot.Quaternion();
		Muzzle = Eye + Q.RotateVector(FVector(C.EyeDistance + Geo.Muzzle.X - Geo.Ocular.X, 0, -C.SightHeight));
		const float E = FHunterBallistics::ZeroElevation();
		Dir = Q.RotateVector(FVector(FMath::Cos(E), 0, FMath::Sin(E)));
	}
	else
	{
		// from the hip: roughly where he looks
		Muzzle = RifleRoot->GetComponentTransform().TransformPosition(Geo.Muzzle);
		const float Miss = 1.3f + StepAmount;
		const FVector Far = Eye + (ViewRot + FRotator(R.FRandRange(-Miss, Miss) + float(Body.Sway.Y) * 3.f, R.FRandRange(-Miss, Miss) + float(Body.Sway.X) * 3.f, 0)).Vector() * 6000.;
		Dir = (Far - Muzzle).GetSafeNormal();
	}
	FVector At; float Time = 0; ADinosaur* Prey = nullptr;
	const FHunterOptions& O = C.Options;
	const bool bTrackShot = FDinoSceneParams::Get().Camera==EDinoCamera::Bullet;
	if (B && O.bBulletCamera && Anim.bScoped && BulletCamT < 0.f && (R.FRand() < O.BulletCameraChance || bTrackShot)) Prey = B->Predict(Muzzle, Dir, this, At, Time);
	const int32 Id = B ? B->Fire(Muzzle, Dir, this) : 0;
	if (Prey && FVector::Dist(Muzzle, At) > (bTrackShot ? 2400. : 12000.))
	{
		BulletId = Id; BulletPrey = Prey; BulletFlight = Time; BulletCamT = 0; BulletHold = 0; bCut = true; BulletLook = Dir;
		BulletSide = FVector::CrossProduct(FVector::UpVector, Dir).GetSafeNormal() * (R.FRand() < .5f ? -1. : 1.); BulletCam = Muzzle;
		FHunterEnv::Event(TEXT("bullet_camera"),this,Muzzle,FString::Printf(TEXT("{\"shot\":%d,\"flight\":%.4f,\"director\":%s}"),Id,Time,bTrackShot?TEXT("true"):TEXT("false")));
		Sound2D(TEXT("rifle_crack_supersonic"), .7f, .7f);
	}

	const float Rest = StanceNow == EHunterStance::Prone ? .55f : StanceNow == EHunterStance::Crouch ? .8f : 1.f;
	const float Up = C.KickPitch * Rest * R.FRandRange(.9f, 1.12f), Side = C.KickYaw * Rest * R.FRandRange(-.4f, 1.f);
	KickVel += FVector2D(Side, Up) * 23.; BackVel += FVector(-95, 4, 16) * Rest; KickRollVel += 55.f * Rest * R.FRandRange(.6f, 1.2f); KnockVel += FVector(6, 0, R.FRandRange(-6.f, 6.f)) * Rest;
	EyeOffVel += FVector2D(R.FRandRange(-4.f, 4.f), R.FRandRange(13.f, 17.f)) * Rest; Judder = FVector2D(R.FRandRange(-.05f, .05f), .06f);
	if (AController* Ct = GetController()) { FRotator Rot = Ct->GetControlRotation(); Rot.Pitch += Up * C.KickKeep; Rot.Yaw += Side * C.KickKeep; Ct->SetControlRotation(Rot); }

	Sound2D(TEXT("rifle_shot_close"), 1.f);
	if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(this)) S->EmitNoise(EDinoNoise::Shot, Muzzle, C.NShot, this);
	if (UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(this)) S->Hush(Muzzle, 45000.f, 1.f, 14.f);
	Loud = C.NShot;
	if (UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this)) Fx->MuzzleBlast(FTransform(Dir.ToOrientationQuat(), Muzzle), Anim.bScoped ? .1f : 1.f);
	FHunterEnv::Event(TEXT("shot"), this, Muzzle, FString::Printf(TEXT("{\"shot\":%d,\"left\":%d,\"zoom\":%.1f,\"dir\":[%.5f,%.5f,%.5f]}"), Id, Gun.Loaded(), Zoom, Dir.X, Dir.Y, Dir.Z));
}

// ------------------------------------------------------------------------------------------------------------------------ bullet camera

void ADinoHunterPawn::BulletCamera(float Dt)
{
	if (BulletCamT < 0.f) return;
	AWorldSettings* S = GetWorldSettings();
	const float Real = Dt / FMath::Max(1e-4f, S->GetEffectiveTimeDilation());
	BulletCamT += Real;
	const UHunterBulletSubsystem* Sub = UHunterBulletSubsystem::Get(this);
	const FHunterBullet* B = Sub ? Sub->Find(BulletId) : nullptr;
	const float U = B ? FMath::Clamp(B->Time / FMath::Max(.02f, BulletFlight), 0.f, 1.2f) : 1.f;
	float Rate;
	if (BulletHold > 0.f || !B)
	{
		if (BulletHold <= 0.f) BulletHold = 1e-3f;
		BulletHold += Real; Rate = FMath::Lerp(.06f, .5f, FMath::SmoothStep(.0f, 1.0f, BulletHold));
	}
	else Rate = BulletFlight * (.13f + 1.05f * FMath::SmoothStep(.03f, .30f, U) * (1.f - FMath::SmoothStep(.76f, .985f, U))) * .80f;
	S->SetTimeDilation(FMath::Clamp(Rate, .004f, 1.f));
	if (BulletHold > .85f || BulletCamT > 6.f) { BulletCamT = -1.f; BulletHold = 0.f; S->SetTimeDilation(1.f); bCut = true; BulletMesh->SetVisibility(false); }
}

// ------------------------------------------------------------------------------------------------------------------------ scope

void ADinoHunterPawn::Capture()
{
	const int32 I = 1 - CapNew;
	Around->TextureTarget = AroundRT[I];
	Around->SetWorldLocationAndRotation(Eye, ViewRot);
	// The wider view is refreshed intermittently. An LDR capture without a
	// settled exposure history clips the daylight view to a white rectangle.
	if (const UNatureSubsystem* Nature = UNatureSubsystem::Get(this))
	if (const ANatureDirector* Lights = Nature->GetDirector())
	{
		FPostProcessSettings& P = Around->PostProcessSettings;
		P.bOverride_AutoExposureMethod = true;
		P.AutoExposureMethod = AEM_Histogram;
		P.bOverride_AutoExposureMinBrightness = P.bOverride_AutoExposureMaxBrightness = true;
		P.AutoExposureMinBrightness = P.AutoExposureMaxBrightness = Lights->GetTargetEV() - .68f;
		Around->PostProcessBlendWeight = 1.f;
	}
	Around->CaptureSceneDeferred();
	CapPose[I] = FTransform(ViewRot, Eye);
	if (!bCapReady) CapPose[CapNew] = CapPose[I];
	CapNew = I; CapMix = bCapReady ? 0.f : 1.f; CapAge = 0; bCapReady = true;
}

void ADinoHunterPawn::Scope(float Dt)
{
	const FHunterConfig& C = FHunterConfig::Get();
	const float Lin = Gun.Aim();
	const bool bWant = Anim.bScoped ? Lin > .80f : Lin >= .93f;
	if (bWant != Anim.bScoped) { Anim.bScoped = bWant; bCut = true; ScopeTime = 0; if (bWant) { EyeOff = FVector2D(.28, -.42); EyeOffVel = FVector2D(-1.2, 2.2); } }
	ScopeTime += Dt;
	const bool bBullet = BulletCamT >= 0.f;
	const float TanHip = FMath::Tan(FMath::DegreesToRadians(HipFov() * .5f));
	// Keep the same physical eye relief. As the shooter finds the exit pupil
	// frame the ocular to 94% of the view height across the supported hip FOVs.
	const float TanOnEye = Geo.OcularRadius * 16.f / (9.f * .94f * C.EyeDistance);
	const float TanEye = FMath::Lerp(TanHip, TanOnEye, FMath::SmoothStep(.55f, .98f, Lin));
	FovNow = FMath::RadiansToDegrees(2.f * FMath::Atan(Anim.bScoped ? TanHip / Zoom : TanEye));
	// First-person hands and rifle stay with the view through our eyes.
	// Camp and examination cameras can see the pawn from outside.
	const APlayerController* OwnerPC = Cast<APlayerController>(GetController());
	const bool bOutside = OwnerPC && OwnerPC->GetViewTarget() != this;                    // a clip camera (Follow, Orbit, Free) looks at the world: no lens over its picture
	const bool bShow = !Anim.bScoped && !bDead && !bBullet && !bOutside;
	for (UStaticMeshComponent* X : Boxes) if (X != RoundBox) X->SetVisibility(bShow && bStandIn); else if (!bShow) X->SetVisibility(false);
	RifleRoot->SetVisibility(bShow, false);

	// surroundings for the other parts of the eye
	CapAge += Dt; CapMix = FMath::Min(1.f, CapMix + Dt / .25f);
	if (Lin <= 0.f) bCapReady = false;
	else if (!bBullet && !bOutside)
	{
		const float Turn = bCapReady ? FMath::RadiansToDegrees(float(CapPose[CapNew].GetRotation().AngularDistance(ViewRot.Quaternion()))) : 1e3f;
		const float Shift = bCapReady ? float(FVector::Dist(CapPose[CapNew].GetLocation(), Eye)) : 1e3f;
		if (!bCapReady || (CapMix >= 1.f && (Turn > 3.5f || Shift > 25.f || CapAge > .5f)) || Turn > 9.f) Capture();
	}

	FHunterScopeFrame F;
	F.Cover = bBullet || bDead || bOutside ? 0.f : FMath::SmoothStep(.66f, .93f, Lin);
	F.bScoped = Anim.bScoped && !bBullet && !bOutside; F.Hurt = bOutside ? 0.f : Hurt; F.Fade = FadeNow;
	F.bActive = (!bBullet && !bOutside && Lin > 0.f) || F.Hurt > .001f || FadeNow > 0.f;
	const float TanV = TanEye * 9.f / 16.f;
	const FVector Oc = Anim.RifleInView.TransformPosition(Geo.Ocular);
	FVector2D Vp(1920, 1080); if (const APlayerController* PC = Cast<APlayerController>(GetController())) { int32 X, Y; PC->GetViewportSize(X, Y); if (Y > 0) Vp = FVector2D(X, Y); }
	const float Asp = float(Vp.X / Vp.Y), Dist = FMath::Max(3.f, float(Oc.X));
	F.Center = FVector2f(.5f + float(Oc.Y) / Dist / (2.f * TanV * Asp), .5f - float(Oc.Z) / Dist / (2.f * TanV));
	F.Radius = FMath::Clamp(Geo.OcularRadius / Dist / (2.f * TanV), .02f, .60f);
	F.SurroundTan = FMath::Lerp(TanEye, TanHip, F.Cover) * (9.f / 16.f) * Asp; F.CaptureTan = FMath::Tan(FMath::DegreesToRadians(Around->FOVAngle * .5f));
	F.Magnification = Zoom;
	{ const FVector L = ViewRot.UnrotateVector(FHunterEnv::Nature(GetWorld()).SunDir); F.Glint = FVector3f(L.Y, L.Z, L.X); }
	// the exit pupil is 40 mm / magnification: small and demanding at 9x
	const float Room = FMath::GetMappedRangeValueClamped(FVector2f(3, 9), FVector2f(1.36f, 1.12f), Zoom);
	Pupil = Anim.bScoped ? FMath::Lerp(.30f, Room, FMath::SmoothStep(.02f, .30f, ScopeTime)) * FMath::SmoothStep(.78f, .97f, Lin) : FMath::Lerp(.05f, .30f, F.Cover);
	F.PupilRadius = Pupil; F.PupilSoft = FMath::GetMappedRangeValueClamped(FVector2f(3, 9), FVector2f(.13f, .09f), Zoom) + .1f * FMath::Max(0.f, 1.f - Pupil);
	F.Pupil = FVector2f(EyeOff) * (1.f + .35f * (Zoom - 3.f) / 6.f); F.Shift = FVector2f(Judder);
	F.bHaveCapture = bCapReady && AroundRT[0] && AroundRT[1];
	if (F.bHaveCapture)
	{
		const FQuat V = ViewRot.Quaternion();
		auto Rel = [&](const FTransform& Cap)
		{
			const FQuat Inv = Cap.GetRotation().Inverse();
			auto Row = [&](const FVector& Axis) { const FVector L = Inv.RotateVector(V.RotateVector(Axis)); return FVector3f(L.Y, L.Z, L.X); };   // right, up, forward
			return FMatrix44f(Row(FVector(0, 1, 0)), Row(FVector(0, 0, 1)), Row(FVector(1, 0, 0)), FVector3f::ZeroVector);
		};
		F.ViewToA = Rel(CapPose[1 - CapNew]); F.ViewToB = Rel(CapPose[CapNew]); F.Mix = CapMix;
		auto Tex = [](UTextureRenderTarget2D* T) -> FTextureRHIRef { FTextureRenderTargetResource* R = T->GameThread_GetRenderTargetResource(); return R ? R->GetRenderTargetTexture() : FTextureRHIRef(); };
		F.TexA = Tex(AroundRT[1 - CapNew]); F.TexB = Tex(AroundRT[CapNew]);
		F.bHaveCapture = F.TexA.IsValid() && F.TexB.IsValid();
	}
	if (View) View->Set(F);
}

void ADinoHunterPawn::CalcCamera(float Dt, FMinimalViewInfo& Out)
{
	Out.Location = Eye; Out.Rotation = ViewRot; Out.FOV = FovNow; Out.DesiredFOV = FovNow;
	Out.AspectRatio = 16.f / 9.f; Out.bConstrainAspectRatio = false; Out.AspectRatioAxisConstraint = AspectRatio_MaintainYFOV;
	Out.PostProcessBlendWeight = 1.f;
	FPostProcessSettings& P = Out.PostProcessSettings;
	if (BulletCamT >= 0.f)
	{
		const UHunterBulletSubsystem* Sub = UHunterBulletSubsystem::Get(this);
		const FHunterBullet* B = Sub ? Sub->Find(BulletId) : nullptr;
		if (B)
		{
			const FVector Dir = B->Vel.GetSafeNormal(), Up = FVector::UpVector;
			const float U = FMath::Clamp(B->Time / FMath::Max(.02f, BulletFlight), 0.f, 1.f);
			// close behind the bullet at the muzzle, it runs away from the eye at the end so that the animal fills the picture
			const float Settle = FMath::SmoothStep(.70f, .959f, U);
			const float Behind = FMath::Lerp(11.9f, 16.4f, FMath::SmoothStep(0.f,.67f,U)) + 478.f * Settle;
			const float Aside = FMath::Lerp(2.62f,3.54f,U)+64.f*Settle;
			BulletCam = B->Pos - Dir * Behind + BulletSide * Aside + Up * (1.35f + 8.5f * Settle);
			BulletLook = (B->Pos + Dir * 140. - BulletCam).GetSafeNormal();
			BulletMesh->SetVisibility(true); BulletMesh->SetWorldLocationAndRotation(B->Pos, Dir.Rotation() + FRotator(0, 0, FMath::Fmod(BulletCamT * 2400.f, 360.f)));
		}
		else { BulletMesh->SetVisibility(false); BulletCam += BulletLook * 4. * Dt; }
		Out.Location = BulletCam; Out.Rotation = BulletLook.Rotation(); Out.FOV = Out.DesiredFOV = 44.f;
		P.bOverride_DepthOfFieldFocalDistance = P.bOverride_DepthOfFieldFstop = true;
		P.DepthOfFieldFocalDistance = B ? FMath::Max(10.f, float(FVector::Dist(B->Pos, BulletCam))) * FMath::Lerp(1.f, 1.15f, FMath::SmoothStep(.7f, 1.f, B->Time / FMath::Max(.02f, BulletFlight))) : 400.f; P.DepthOfFieldFstop = 9.f;
	}
	else if (Anim.bScoped)
	{
		// the scope is focused far away: leaves in front of the muzzle melt
		FHitResult H; FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterFocus), false, this);
		const FVector Ray=ViewRot.Vector();
		float D = GetWorld()->LineTraceSingleByChannel(H, Eye, Eye + Ray * 40000., ECC_Visibility, Q) ? H.Distance : 40000.f;
		// The body hit volumes belong to the anatomical solver, outside ECC_Visibility.
		// Adopt the plane of a face or shoulder within the middle of the sight.
		float Best=1.f;
		for (TActorIterator<ADinosaur> It(GetWorld()); It; ++It)
		{
			if (It->IsHidden() || FVector::DistSquared(Eye,It->GetActorLocation())>FMath::Square(40500.)) continue;
			FVector A=It->EyeLocation(), B=It->ChestLocation(), Edge, Plane;
			FMath::SegmentDistToSegmentSafe(A,B,Eye,Eye+Ray*40000.,Edge,Plane);
			float Range=FVector::Dist(Eye,Plane);
			if (Range<200 || (D>2200.f && D+540<Range)) continue;
			float Error=FVector::Dist(Edge,Plane)/FMath::Clamp(float(FVector::Dist(A,B)*.63f+Range*.009f),32.f,245.f);
			if (Error<Best) { Best=Error; D=Range; }
		}
		float Goal=FMath::Clamp(D,Best<1.f?440.f:3500.f,30000.f);
		Reach = bCut ? Goal : To(Reach, Goal, Dt, .16f);
		P.bOverride_DepthOfFieldFocalDistance = P.bOverride_DepthOfFieldFstop = true;
		P.DepthOfFieldFocalDistance = Reach; P.DepthOfFieldFstop = 8.5f;
	}
	if (bCut) { bCut = false; if (APlayerController* PC = Cast<APlayerController>(GetController())) if (PC->PlayerCameraManager) PC->PlayerCameraManager->SetGameCameraCutThisFrame(); }
	Camera->SetWorldLocationAndRotation(Out.Location, Out.Rotation); Camera->SetFieldOfView(Out.FOV);
}

// ------------------------------------------------------------------------------------------------------------------------ examining

void ADinoHunterPawn::FindExamine()
{
	ExamineTimer -= GetWorld()->GetDeltaSeconds();
	if (ExamineTimer > 0.f) return;
	ExamineTimer = .15f; Examine = FHunterExamine();
	if (bDead || Anim.AimBlend > .3f) return;
	const FVector D = ViewRot.Vector();
	float Best = .86f;   // cosine: about 30 degrees round the middle of the view
	auto Try = [&](FHunterExamine::EKind K, const FVector& P, float Range, AActor* A, int32 Id, float Bonus = 0.f)
	{
		const FVector V = P - Eye; const double L = V.Size(); if (L > Range || L < 1.) return;
		const float Cs = float(FVector::DotProduct(V / L, D)) + Bonus; if (Cs > Best) { Best = Cs; Examine.Kind = K; Examine.Location = P; Examine.Actor = A; Examine.Id = Id; }
	};
	for (TActorIterator<ADinosaur> It(GetWorld()); It; ++It) if (!It->IsAlive()) { const FBox B = It->GetComponentsBoundingBox(true); const FVector P = B.IsValid ? B.GetClosestPointTo(Eye + D * 200.) : It->ChestLocation(); Try(FHunterExamine::EKind::Trophy, P, 420.f, *It, It->Who.Id, .06f); }
	for (TActorIterator<AActor> It(GetWorld(), AActor::StaticClass()); It; ++It) if (It->ActorHasTag(TEXT("Examine"))) Try(FHunterExamine::EKind::Prop, It->GetActorLocation(), 260.f, *It, 0, .03f);
	if (const UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(this))
	{
		const FVector At = Eye + D * FMath::Min(260.f, float(D.Z < -.1 ? (Eye.Z - Under.Point.Z) / -D.Z : 260.));
		if (const FDinoBloodMark* B = T->NearestBlood(At, 90.f)) Try(FHunterExamine::EKind::Blood, B->Location, 330.f, nullptr, B->Id, .01f);
		if (const FDinoTrack* K = T->NearestTrack(At, 90.f)) Try(FHunterExamine::EKind::Track, K->Location, 330.f, nullptr, K->Id);
	}
}

// ------------------------------------------------------------------------------------------------------------------------ hurt, death, waking

void ADinoHunterPawn::TakeHit(AActor* By, FVector Impulse, float Severity)
{
	if (bDead || Severity <= 0.f || WakeT >= 0.f) return;
	Body.Health -= Severity; Hurt = FMath::Min(1.f, Hurt + Severity * .9f + .25f); Frighten(1.f);
	const FVector L = FRotator(0, GetControlRotation().Yaw, 0).UnrotateVector(Impulse.GetSafeNormal());
	const float K = FMath::Clamp(Severity * 1.4f, .25f, 1.2f);
	KnockVel += FVector(-L.X * 95.f, L.Y * 55.f, L.Y * 130.f + 30.f) * K; Land.Y -= 90.f * K;
	if (!Impulse.IsNearlyZero()) LaunchCharacter(Impulse.GetClampedToMaxSize(1100.) + FVector(0, 0, 130.f * K), true, true);
	Sound2D(TEXT("breath_gasp"), FMath::Clamp(Severity + .3f, 0.f, 1.f));
	FHunterEnv::Event(TEXT("player_hurt"), By, GetActorLocation(), FString::Printf(TEXT("{\"severity\":%.2f,\"health\":%.2f}"), Severity, Body.Health));
	if (Body.Health <= 0.f) Die(By, Impulse);
}

void ADinoHunterPawn::Die(AActor* By, const FVector& Impulse)
{
	if (bDead) return;
	if (BulletCamT >= 0.f) { BulletCamT = -1.f; GetWorldSettings()->SetTimeDilation(1.f); }
	bDead = true; bWoke = false; DeadT = 0; DeadEye = Eye; DeadRot = ViewRot; bCut = Anim.bScoped;
	const FVector L = FRotator(0, ViewRot.Yaw, 0).UnrotateVector(Impulse); DeadRoll = L.Y >= 0 ? 1.f : -1.f;
	FHunterEnv::Event(TEXT("player_death"), By, GetActorLocation());
	Sound2D(TEXT("fall_light"));
	OnDied.Broadcast();
}

void ADinoHunterPawn::Dying(float Dt)
{
	auto Audio = [this](float V) { if (FAudioDeviceHandle A = GetWorld()->GetAudioDevice(); A.IsValid()) A->SetTransientPrimaryVolume(V); };
	if (bDead)
	{
		DeadT += Dt;
		// knees, side, ground; the head settles and stays
		const float F = FMath::Clamp(DeadT / .95f, 0.f, 1.f), Drop = F * F * (1.f + .25f * F) / 1.25f;
		const float Bounce = DeadT > .95f ? FMath::Exp(-(DeadT - .95f) * 7.f) * FMath::Abs(FMath::Sin((DeadT - .95f) * 13.f)) : 0.f;
		const FVector Dir = GetVelocity().GetSafeNormal2D();
		const float Low = float(Under.Point.Z) + 17.f + 7.f * Bounce;
		Eye = FVector(GetActorLocation().X, GetActorLocation().Y, 0) + FRotator(0, DeadRot.Yaw + 70.f * DeadRoll, 0).Vector() * 55. * Drop;
		Eye.Z = FMath::Lerp(float(DeadEye.Z), Low, Drop);
		const float Br = FMath::Sin(DeadT * 2.4f) * .5f * FMath::Exp(-DeadT * .5f);
		ViewRot = FRotator(FMath::Lerp(FRotator::NormalizeAxis(DeadRot.Pitch), 7.f, FMath::SmoothStep(.1f, 1.f, F)) + Br + 2.f * Bounce, DeadRot.Yaw + 24.f * DeadRoll * Drop + float(Knock.Y), 74.f * DeadRoll * FMath::SmoothStep(.12f, 1.f, F) + 3.f * Bounce * DeadRoll);
		ViewRoot->SetWorldLocationAndRotation(Eye, ViewRot);
		Hurt = FMath::Max(Hurt, .55f + .2f * F);
		FadeNow = FMath::SmoothStep(1.7f, 4.2f, DeadT); Audio(1.f - FMath::SmoothStep(.9f, 3.8f, DeadT));
		if (DeadT > 5.2f)
		{
			// next morning in camp. The camp sets the hour in OnWoke.
			bDead = false; WakeT = 0; Body.Reset(++SoundSeq); Hurt = 0; Gun.Reset(FHunterConfig::Get().Magazine, true); Gun.OnEvent = [this](EHunterRifleEvent E) { OnGun(E); };
			FVector P = CampFeet; float Z; if (FHunterEnv::HeightAt(GetWorld(), P, Z)) P.Z = Z;
			PlaceAt(P, CampYaw); bCut = true;
			FHunterEnv::NextMorning(GetWorld()); OnWoke.Broadcast(); FHunterEnv::Event(TEXT("wake"), this, P);
		}
		return;
	}
	if (WakeT >= 0.f)
	{
		// lies on his side by the fire, blinks, sits, stands up
		WakeT += Dt;
		const float Up = FMath::SmoothStep(2.6f, 5.6f, WakeT), Sit = FMath::SmoothStep(2.4f, 3.9f, WakeT);
		const FRotator Ctl = GetControlRotation();
		Eye.Z = FeetZ + FMath::Lerp(FMath::Lerp(24.f, 82.f, Sit), EyeHeight, Up) + Body.Lungs * .7f;
		ViewRot = FRotator(FMath::Lerp(9.f, FRotator::NormalizeAxis(Ctl.Pitch), Sit) + Body.Lungs * .3f - 7.f * FMath::Sin(PI * Up), Ctl.Yaw + 14.f * (1.f - Sit) - 5.f * FMath::Sin(PI * Up), 66.f * (1.f - Sit) + 4.f * FMath::Sin(PI * Up));
		ViewRoot->SetWorldLocationAndRotation(Eye, ViewRot);
		const float Blink = WakeT < 2.4f ? FMath::Pow(FMath::Max(0.f, FMath::Cos(WakeT * 2 * PI / 1.2f)), 6.f) * (1.f - WakeT / 2.4f) : 0.f;
		FadeNow = FMath::Max(1.f - FMath::SmoothStep(.4f, 2.6f, WakeT), Blink); Audio(FMath::SmoothStep(.2f, 3.f, WakeT));
		if (WakeT > 5.7f) { WakeT = -1.f; FadeNow = 0; Audio(1.f); }
	}
}

void ADinoHunterPawn::PlaceAt(const FVector& Feet, float Yaw)
{
	FHunterEnv::Register(this);
	Legs->StopMovementImmediately(); if (Legs->IsVaulting()) Legs->SetMovementMode(MOVE_Falling);
	if (StanceNow != EHunterStance::Stand) { GetCapsuleComponent()->SetCapsuleHalfHeight(88.f); StanceNow = EHunterStance::Stand; }
	SetActorLocation(Feet + FVector(0, 0, 90.), false, nullptr, ETeleportType::TeleportPhysics);
	if (AController* C = GetController()) C->SetControlRotation(FRotator(0, Yaw, 0));
	FeetZ = float(Feet.Z); EyeHeight = FHunterConfig::Get().EyeStand * 100.f; EyeHeightVel = 0; Land = FVector2D::ZeroVector; Knock = KnockVel = FVector::ZeroVector; Kick = KickVel = FVector2D::ZeroVector; bCut = true; bCapReady = false;
	Eye = Feet + FVector(0, 0, EyeHeight); ViewRot = FRotator(0, Yaw, 0);
}
