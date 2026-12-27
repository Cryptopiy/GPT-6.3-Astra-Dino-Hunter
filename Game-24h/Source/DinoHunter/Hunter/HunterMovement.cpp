#include "Hunter/HunterMovement.h"
#include "Hunter/HunterPawn.h"
#include "Hunter/HunterTypes.h"
#include "Components/CapsuleComponent.h"

UHunterMovement::UHunterMovement()
{
	const FHunterConfig& C = FHunterConfig::Get();
	// The pawn gathers input before we move. AfterMove evaluates the eye and rifle at the resulting location.
	bTickBeforeOwner = false;
	GravityScale = 1.f; MaxStepHeight = C.StepHeight * 100.f; SetWalkableFloorAngle(C.MaxSlope);
	GroundFriction = 7.f; BrakingDecelerationWalking = 420.f; BrakingFrictionFactor = 1.f; MaxAcceleration = 750.f;
	AirControl = .06f; FallingLateralFriction = .05f; JumpZVelocity = 265.f; Mass = 90.f;
	bCanWalkOffLedges = true; PerchRadiusThreshold = 14.f; bUseFlatBaseForFloorChecks = false; bEnablePhysicsInteraction = false;
	bOrientRotationToMovement = false; NavAgentProps.bCanCrouch = false; MaxSimulationTimeStep = 1.f / 60.f; MaxSimulationIterations = 8;
}

void UHunterMovement::TickComponent(float Dt, ELevelTick Type, FActorComponentTickFunction* Fn)
{
	if (IsFalling()) LastFallVelocity = Velocity;
	Super::TickComponent(Dt, Type, Fn);
	bSliding = false;
	if (IsFalling() && UpdatedComponent)
	{
		// lying on a slope that is too steep: earth and stones brake the slide
		FHitResult H; FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterSlide), false, GetOwner());
		const float Half = CharacterOwner->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
		if (GetWorld()->LineTraceSingleByChannel(H, UpdatedComponent->GetComponentLocation(), UpdatedComponent->GetComponentLocation() - FVector(0, 0, Half + 45.f), ECC_Pawn, Q) && H.ImpactNormal.Z < GetWalkableFloorZ() && H.ImpactNormal.Z > .25f)
		{
			bSliding = true;
			Velocity *= FMath::Exp(-Dt * 1.5f);
			Velocity = Velocity.GetClampedToMaxSize(750.f);
		}
	}
	if (ADinoHunterPawn* P = Cast<ADinoHunterPawn>(CharacterOwner)) P->AfterMove(Dt);
}

bool UHunterMovement::TryVault(float MaxHeight)
{
	if (!IsMovingOnGround() || !CharacterOwner) return false;
	const UCapsuleComponent* Cap = CharacterOwner->GetCapsuleComponent();
	const float Half = Cap->GetScaledCapsuleHalfHeight(), Rad = Cap->GetScaledCapsuleRadius();
	const FVector Pos = UpdatedComponent->GetComponentLocation(), Feet = Pos - FVector(0, 0, Half);
	const FVector Dir = FRotator(0, CharacterOwner->GetControlRotation().Yaw, 0).Vector();
	FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterVault), false, GetOwner());
	UWorld* W = GetWorld();

	// something at shin to hip height in front?
	FHitResult Front;
	if (!W->SweepSingleByChannel(Front, Feet + FVector(0, 0, 34), Feet + FVector(0, 0, 34) + Dir * 95.f, FQuat::Identity, ECC_Pawn, FCollisionShape::MakeSphere(12.f), Q) || Front.bStartPenetrating) return false;
	// its top, a little behind the front
	double Top = -1e9;
	for (float D : { 12.f, 26.f, 40.f })
	{
		FHitResult H; const FVector X = Front.ImpactPoint + Dir * D;
		if (W->LineTraceSingleByChannel(H, FVector(X.X, X.Y, Feet.Z + MaxHeight + 45.f), FVector(X.X, X.Y, Feet.Z - 20.f), ECC_Pawn, Q) && !H.bStartPenetrating) Top = FMath::Max(Top, H.ImpactPoint.Z);
	}
	const double Height = Top - Feet.Z;
	if (Height < 18. || Height > MaxHeight + 2.) return false;
	const FCollisionShape Shape = FCollisionShape::MakeCapsule(Rad * .9f, Half * .97f);
	const FVector Over = FVector(Front.ImpactPoint.X, Front.ImpactPoint.Y, Top + Half + 5.) + Dir * 14.f;
	if (W->OverlapBlockingTestByChannel(Over + FVector(0, 0, 6), FQuat::Identity, ECC_Pawn, Shape, Q)) return false;
	// come down behind it when it is thin, else stand on it
	VaultC = Over + Dir * 30.f;
	for (float D : { 75.f, 105.f, 140.f })
	{
		const FVector X = Front.ImpactPoint + Dir * D;
		FHitResult H;
		if (!W->SweepSingleByChannel(H, FVector(X.X, X.Y, Over.Z), FVector(X.X, X.Y, Pos.Z - 90.f), FQuat::Identity, ECC_Pawn, Shape, Q) || H.bStartPenetrating) continue;
		if (H.Location.Z < Over.Z - 20.f && H.ImpactNormal.Z > GetWalkableFloorZ()) { VaultC = H.Location + FVector(0, 0, 2.f); break; }
	}
	VaultA = Pos; VaultB = Over; VaultT = 0;
	VaultLen = .42f + .0085f * float(Height) + float(FVector::Dist2D(VaultA, VaultC)) * .0014f;
	SetMovementMode(MOVE_Custom, 1);
	return true;
}

void UHunterMovement::PhysCustom(float Dt, int32)
{
	const FVector Was = UpdatedComponent->GetComponentLocation();
	VaultT += Dt;
	const float A = FMath::Clamp(VaultT / VaultLen, 0.f, 1.f);
	// push up first, then swing over, then let the weight down
	const float Along = FMath::SmoothStep(.18f, .97f, A);
	const float Up = FMath::SmoothStep(0.f, .52f, A), Down = FMath::SmoothStep(.60f, 1.f, A);
	FVector P = FMath::Lerp(VaultA, VaultC, Along);
	P.Z = FMath::Lerp(FMath::Lerp(VaultA.Z, FMath::Max(VaultB.Z, VaultC.Z), Up), VaultC.Z, Down);
	FHitResult H;
	MoveUpdatedComponent(P - Was, UpdatedComponent->GetComponentQuat(), false, &H);
	Velocity = (P - Was) / FMath::Max(Dt, 1e-4f);
	if (A >= 1.f) { Velocity = (VaultC - VaultA).GetSafeNormal2D() * 90.f; SetMovementMode(MOVE_Falling); }
}
