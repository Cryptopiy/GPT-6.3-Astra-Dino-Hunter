#include "DinoAnimal.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DinoAnimInstance.h"
#include "DinoSkinMesh.h"
#include "Materials/MaterialInterface.h"
#include "DinoAudio.h"
#include "DinoBodyTest.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoHitMesh.h"
#include "DinoPopulation.h"
#include "DinoWorldFx.h"
#include "DinoWorldMap.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"

// Custom primitive data of M_DinoSkin and M_DinoEye. Keep in step with Assets/dinos/common/import.json.
namespace DinoCpd
{
	enum { WetLine = 0, RainWet, MudLine, Snow, Dust, Variant, Shift, Age, Scars, Shine, Pupil, Wounds };
}

void UDinoSkinMesh::GetUsedTextures(TArray<UTexture*>& OutTextures, EMaterialQualityLevel::Type QualityLevel)
{
	// UE 5.8 BoostTextures passes the sentinel Num. A cooked material
	// requires an actual quality level when building the permutation range.
	if (QualityLevel==EMaterialQualityLevel::Num) QualityLevel=GetCurrentMaterialQualityLevelChecked();
	Super::GetUsedTextures(OutTextures,QualityLevel);
}

ADinoAnimal::ADinoAnimal()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	Body = CreateDefaultSubobject<UDinoSkinMesh>(TEXT("Body"));
	RootComponent = Body;
	Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->SetGenerateOverlapEvents(false);
	Body->bEnableUpdateRateOptimizations = false;
	Body->bPerBoneMotionBlur = true;
	Body->SetCastShadow(true);
	Body->bReceivesDecals = false;
	Body->bCastInsetShadow = false;
}

void ADinoAnimal::BeginPlay()
{
	Super::BeginPlay();
}

bool ADinoAnimal::EnsureBody()
{
	if (!bSetupTried) { bSetupTried = true; bSetupOk = SetupBody(); }
	return bSetupOk;
}

bool ADinoAnimal::SetupBody()
{
	if (TestScale > 0.f) Traits.Scale = TestScale;
	USkeletalMesh* Mesh = nullptr;
	if (!TestMesh.IsEmpty())
	{
		Mesh = LoadObject<USkeletalMesh>(nullptr, *TestMesh);
		if (Mesh)
		{
			OwnData = MakeUnique<FDinoSpeciesData>();
			OwnData->Name = FPaths::GetBaseFilename(TestMesh);
			OwnData->Mesh = TestMesh;
			if (OwnData->Setup(Species, Mesh->GetRefSkeleton(), FPaths::ProjectContentDir() / TEXT("DinoData/Test") / OwnData->Name + TEXT(".json"))) D = OwnData.Get();
		}
	}
	else
	{
		FString Variant;
		if (Species == EDinoSpecies::Pachycephalosaurus)
		{
			// A young animal of either sex has not developed the full male dome.
			if (!Traits.bMale || Traits.Age < .6f) Variant = TEXT("Female");
		}
		else if (Traits.Age < .6f) Variant = TEXT("Juvenile");
		else if (Traits.Age > 1.12f && Traits.bMale) Variant = TEXT("OldBull");
		D = FDinoSpeciesData::Get(Species, Variant);
		if (D) Mesh = LoadObject<USkeletalMesh>(nullptr, *D->Mesh);
	}
	if (!D || !Mesh) { UE_LOG(LogDino, Error, TEXT("animal %s has no body"), Dino::ToString(Species)); return false; }

	ModelScale = Traits.Scale / D->ReferenceScale;
	if (Traits.MassKg <= 0.f || Traits.MassKg == 1000.f) Traits.MassKg = D->MassKg * FMath::Cube(ModelScale);
	UE_LOG(LogDino, Display, TEXT("Body %s, age %.2f, effective size %.3f, mesh x%.3f, %.0f kg"), *D->Name, Traits.Age, Traits.Scale, ModelScale, Traits.MassKg);
	Rng.Initialize(Traits.Seed * 31 + 17);
	Body->SetSkeletalMeshAsset(Mesh);
	Body->SetForcedLOD(1);
	Body->SetBoundsScale(1.25f);
	SetActorScale3D(FVector(ModelScale));
	Body->SetAnimInstanceClass(UDinoAnimInstance::StaticClass());
	Anim = Cast<UDinoAnimInstance>(Body->GetAnimInstance());
	Body->AddTickPrerequisiteActor(this);
	HitMesh = LoadObject<UDinoHitMesh>(nullptr, *(D->Mesh + TEXT("_Hit")), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!HitMesh) UE_LOG(LogDino, Warning, TEXT("%s: no hit mesh %s_Hit"), *D->Name, *D->Mesh);
	for (int32 i = 0; i < Body->GetNumMaterials(); ++i) if (UMaterialInterface* M = Body->GetMaterial(i)) Mids.Add(Body->CreateDynamicMaterialInstance(i, M));
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Variant, (float)Traits.ColorVariant);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Shift, Traits.ColorShift);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Age, Traits.Age);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Scars, (float)Traits.ScarSet);
	Dust = Rng.FRandRange(0.1f, 0.4f);

	FString Cl;
	if (Test.IsEmpty() && bPuppet && FParse::Value(FCommandLine::Get(), TEXT("-TestBody="), Cl)) Test = Cl;
	const FVector P = GetActorLocation();
	if (GroundMode > 0)
	{
		Brain.Ground.Origin = P;
		FDinoBodyTest::SetGround(Test, *D, Brain.Ground);
		if (Brain.Ground.Mode == FDinoGroundProbe::EMode::Map) Brain.Ground.Mode = FDinoGroundProbe::EMode::Flat;
	}
	Brain.Init(D, P, GetActorRotation().Yaw, ModelScale, Traits.Seed + 1);
	if (GroundMode > 0) MakeTestGround();
	if (Test == TEXT("limp")) Brain.SetPain(2, 0.8f);
	TestYaw = Brain.F.Yaw;
	State = Brain.State;
	bBodyDrives = true;
	SetActorLocationAndRotation(Brain.F.Pos, FRotator(0, Brain.F.Yaw, 0), false, nullptr, ETeleportType::TeleportPhysics);
	if (Anim) Anim->Push(D, Brain.F, Traits.Seed + 1, false);
	return true;
}

void ADinoAnimal::EndPlay(const EEndPlayReason::Type Reason)
{
	for (UPrimitiveComponent* C : Props) if (C) C->DestroyComponent();
	Props.Reset();
	Super::EndPlay(Reason);
}

void ADinoAnimal::MakeTestGround()
{
	// A visible and solid copy of the analytic ground, so that carcasses fall on something. Ribbons along X.
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	const FDinoGroundProbe& G = Brain.Ground;
	auto Slab = [&](const FVector& C, const FRotator& R, const FVector& Size, float Grey, bool bSolid)
	{
		UStaticMeshComponent* S = NewObject<UStaticMeshComponent>(this);
		S->SetStaticMesh(Cube);
		S->SetMobility(EComponentMobility::Movable);
		S->SetUsingAbsoluteLocation(true); S->SetUsingAbsoluteRotation(true); S->SetUsingAbsoluteScale(true);
		S->RegisterComponent();
		S->SetWorldTransform(FTransform(R, C, Size / 100.0));
		S->SetCollisionEnabled(bSolid ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
		S->SetCollisionObjectType(ECC_WorldStatic);
		S->SetCollisionResponseToAllChannels(ECR_Block);
		if (UMaterialInstanceDynamic* M = S->CreateDynamicMaterialInstance(0, Mat)) M->SetVectorParameterValue(TEXT("Color"), FLinearColor(Grey, Grey, Grey));
		Props.Add(S);
	};
	const FVector O = G.Origin;
	if (G.Mode == FDinoGroundProbe::EMode::Flat || G.Mode == FDinoGroundProbe::EMode::Slope)
	{
		const float A = G.Mode == FDinoGroundProbe::EMode::Slope ? G.Param : 0.f;
		const FRotator R(A, 0, 0);
		Slab(O - R.RotateVector(FVector(0, 0, 100)), R, FVector(12000, 6000, 200), 0.16f, true);
	}
	else
	{
		const double Step = 100.0;
		for (double X = -1500; X < 4500; X += Step)
		{
			const double Z0 = G.Height(O.X + X, O.Y), Z1 = G.Height(O.X + X + Step, O.Y);
			const float A = (float)FMath::RadiansToDegrees(FMath::Atan2(Z1 - Z0, Step));
			const FRotator R(A, 0, 0);
			if (G.Mode != FDinoGroundProbe::EMode::Bumps) Slab(FVector(O.X + X + Step * 0.5, O.Y, (Z0 + Z1) * 0.5) - R.RotateVector(FVector(0, 0, 20)), R, FVector(Step / FMath::Cos(FMath::DegreesToRadians(A)) + 2, 4000, 40), 0.16f, true);
			else for (double Y = -400; Y < 400; Y += 100)
			{
				const double H = G.Height(O.X + X + 50, O.Y + Y + 50);
				Slab(FVector(O.X + X + 50, O.Y + Y + 50, H - 20), FRotationMatrix::MakeFromZX(G.Normal(O.X + X + 50, O.Y + Y + 50, 50), FVector::XAxisVector).Rotator(), FVector(106, 106, 40), 0.16f, true);
			}
		}
	}
}

void ADinoAnimal::TeleportBody(const FVector& Pos, float YawDeg)
{
	if (!EnsureBody() || bRagdoll) return;
	Brain.Teleport(Pos, YawDeg);
	State = Brain.State;
	SetActorLocationAndRotation(Brain.F.Pos, FRotator(0, YawDeg, 0), false, nullptr, ETeleportType::TeleportPhysics);
	// World-space landmarks from the previous shot must never be used by
	// the opening camera or by swept hit tests across a cut.
	if (Cs.Num() && D)
	{
		ReadPose();
		PrevCs = Cs;
		PrevCsWorld = CsWorld;
	}
	if (Anim) Anim->Push(D, Brain.F, Traits.Seed + 1, false);
	Body->ClearMotionVector();
}

void ADinoAnimal::GatherObstacles(TArray<FDinoObstacle, TInlineAllocator<32>>& Out) const
{
	const float S = ModelScale, R = (D->TrunkL + D->BodyRadius + (float)FMath::Abs(D->Muzzle.X) * 0.5f) * S;
	const FVector2D Me(Brain.F.Pos.X, Brain.F.Pos.Y);
	if (GroundMode == 0)
	{
		TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
		FDinoWorldMap::Get().QueryTrunks(Me, R, Near);
		// Heavy animals push thin stems aside and step over low logs.
		const float Thin = 2.2f * FMath::Pow(Traits.MassKg / 1000.f, 0.33f);
		for (const FDinoTrunk* T : Near)
		{
			if (T->RadiusCm < Thin || (T->Kind == 4 && T->RadiusCm < 0.22f * D->HipH * S) || (T->Kind == 3 && T->HeightCm < 0.18f * D->HipH * S)) continue;
			if (Out.Num() < 28) Out.Add({ FVector2D(T->Base.X, T->Base.Y), T->RadiusCm });
		}
	}
	if (const UDinoPopulationSubsystem* Pop = UDinoPopulationSubsystem::Get(this))
	{
		for (const ADinoAnimal* A : Pop->Animals())
		{
			if (!A || A == this || !A->D) continue;
			const FVector L = A->GetActorLocation();
			const float Ra = A->D->BodyRadius * A->ModelScale;
			if (FVector2D::DistSquared(FVector2D(L.X, L.Y), Me) > FMath::Square(R + A->D->TrunkL * 1.5f * A->ModelScale + Ra)) continue;
			// Young ones slip along the big ones, equals keep apart.
			const float K = A->Traits.MassKg < 0.25f * Traits.MassKg ? 0.6f : 1.f;
			const FVector Fw = A->GetActorForwardVector();
			for (int32 i = 0; i < 2 && Out.Num() < 32; ++i) { const FVector C = L + Fw * (i * A->D->TrunkL * A->ModelScale); Out.Add({ FVector2D(C.X, C.Y), Ra * K }); }
		}
	}
	if (const UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this))
	{
		if (Ev->Hunter.bPresent && Ev->Hunter.bAlive && FVector::DistSquared2D(Ev->Hunter.Feet, Brain.F.Pos) < R * R && CurrentMood != EDinoMood::Attacking) Out.Add({ FVector2D(Ev->Hunter.Feet.X, Ev->Hunter.Feet.Y), 32.f });
	}
}

void ADinoAnimal::ReadPose()
{
	const TArray<FTransform>& Now = Body->GetComponentSpaceTransforms();
	if (!D || Now.Num() != D->Ref.Num()) return;
	Swap(PrevCs, Cs);
	PrevCsWorld = CsWorld;
	Cs = Now;
	CsWorld = Body->GetComponentTransform();
	const FTransform& H = Cs[D->Head];
	auto OnHead = [&](const FVector& Ref) { return CsWorld.TransformPosition(H.TransformPosition(D->Ref[D->Head].InverseTransformPosition(Ref))); };
	Brain.MuzzleWorld = OnHead(D->Muzzle);
	State.HeadPos = CsWorld.TransformPosition(H.GetLocation());
	State.HeadDir = CsWorld.TransformVectorNoScale((H.GetRotation() * D->Ref[D->Head].GetRotation().Inverse()).RotateVector(FVector::XAxisVector));
	State.EyePos = D->EyeL >= 0 && D->EyeR >= 0 ? CsWorld.TransformPosition(0.5 * (Cs[D->EyeL].GetLocation() + Cs[D->EyeR].GetLocation())) : State.HeadPos;
}

void ADinoAnimal::Tick(float Dt)
{
	Super::Tick(Dt);
	// Traits and test options are often set just after the spawn: the body is made at the first tick or on demand.
	if (!EnsureBody() || Dt <= 0.f) return;
	if (bSettled) { SkinState(Dt); return; }

	// Far animals live in longer steps. The whole animal moves in these steps, so the feet still do not slide.
	const APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0);
	const float DistM = Cam ? (float)FVector::Dist(Cam->GetCameraLocation(), GetActorLocation()) / 100.f / FMath::Max(0.2f, 90.f / FMath::Max(Cam->GetFOVAngle(), 1.f)) : 0.f;
	const float Size = D->HipH * ModelScale / 200.f;
	const int32 Skip = bRagdoll || !Test.IsEmpty() || DistM < 150.f * Size ? 1 : DistM < 350.f * Size ? 2 : DistM < 800.f * Size ? 3 : 6;
	LodDt += Dt;
	if (++LodPhase < Skip) return;
	LodPhase = 0;
	Dt = LodDt;
	LodDt = 0.f;

	ReadPose();
	if (bRagdoll) { TickRagdoll(Dt); SkinState(Dt); return; }

	// Live measurement of sliding on the finished pose of the last frame.
	if (!Test.IsEmpty() && Cs.Num())
	{
		for (int32 i = 0; i < 4; ++i)
		{
			const FDinoLegState& L = Brain.F.Leg[i];
			if (!D->Leg[i].bValid || (i >= 2 && Brain.F.FrontSupport < 0.5f)) continue;
			const bool bOn = !L.bSwing && !L.bHeld && TestT > 0.1f;
			const FVector X = CsWorld.TransformPosition(Cs[D->Leg[i].End].GetLocation());
			if (bOn && !bPlant[i]) PlantPos[i] = X;
			if (bOn) SlideMax = FMath::Max(SlideMax, (float)FVector::Dist(X, PlantPos[i]));
			bPlant[i] = bOn;
		}
	}

	FDinoMotionCommand Cmd = Command;
	if (!bHoldTestClock && !Test.IsEmpty())
	{
		TestT += Dt;
		const bool bGo = FDinoBodyTest::Drive(Test, TestT - TestDelay, TestYaw, Brain, Cmd);
		if (!bGo && !bTestDone)
		{
			bTestDone = true;
			UE_LOG(LogDino, Display, TEXT("BODYTEST %s %s: %d steps, foot sliding %.3f cm"), *D->Name, *Test, Brain.StepsTaken, SlideMax);
		}
		if (Test == TEXT("die") && TestT > TestDelay + 4.f && !IsDead()) { FDinoBulletHit H; H.Bone = TEXT("spine_03"); H.MainZone = EDinoHitZone::Heart; H.Entry = OrganPos(EDinoHitZone::Heart); Die(H, 0.9f, D->bBiped ? 0 : 2); }
	}
	if (!bHoldTestClock && !TestShot.IsEmpty() && !bTestShotDone) { if (Test.IsEmpty()) TestT += Dt; if (TestT > TestShotAt) RunTestShot(); }

	// A fresh hit interrupts everything for a moment.
	if (FlinchT > 0.f && CurrentMood != EDinoMood::Dying)
	{
		FlinchT -= Dt;
		if (!Brain.State.bDown) { Cmd.Act = EDinoAct::Flinch; Cmd.ActStrength = 0.5f + Knock; Cmd.ActTarget = FlinchFrom; }
	}

	TArray<FDinoObstacle, TInlineAllocator<32>> Obs;
	GatherObstacles(Obs);
	Brain.Ground.bIce = GroundMode == 0 && UDinoEnvSubsystem::State(this).Ice > 0.75f && Traits.MassKg < 150.f;
	const FVector Hp = State.HeadPos, Hd = State.HeadDir, Ep = State.EyePos;
	Brain.Step(Dt, Cmd, Obs);
	State = Brain.State;
	State.HeadPos = Hp; State.HeadDir = Hd; State.EyePos = Ep;
	if (CurrentMood == EDinoMood::Dying) State.bDown = true;

	SetActorLocationAndRotation(Brain.F.Pos, FRotator(0, Brain.F.Yaw, 0), false, nullptr, ETeleportType::None);
	if (Anim) Anim->Push(D, Brain.F, Traits.Seed + 1, DistM > 220.f * Size);
	Brain.F.bTeleport = false;
	PoseDt = Dt;

	// The hunter cannot walk through a near animal; far ones need no bodies.
	const bool bSolid = DistM < 60.f && GetWorld()->IsGameWorld();
	if (bSolid != (Body->GetCollisionEnabled() != ECollisionEnabled::NoCollision))
	{
		Body->SetCollisionObjectType(ECC_PhysicsBody);
		Body->SetCollisionResponseToAllChannels(ECR_Ignore);
		Body->SetCollisionResponseToChannel(ECC_Pawn, ECR_Block);
		Body->SetCollisionEnabled(bSolid ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
	}

	FootFx();
	ActFx(Dt);
	Bleed(Dt);
	SkinState(Dt);
	if (Brain.IsCollapsing() && !bRagdoll && Brain.F.Gone >= 0.999f) BeginRagdoll();
}

void ADinoAnimal::FootFx()
{
	UDinoWorldFx* Fx = UDinoWorldFx::Get(this);
	UDinoAudioSubsystem* Au = UDinoAudioSubsystem::Get(this);
	UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this);
	const float S = ModelScale, T = Traits.MassKg / 1000.f, Hip = D->HipH * S;
	const double Now = GetWorld()->GetTimeSeconds();
	for (const FDinoFootfall& F : State.Footfalls)
	{
		const bool bFront = F.Leg >= 2;
		const bool bWater = F.Surface == EDinoSurface::ShallowWater || F.Surface == EDinoSurface::DeepWater;
		const float Len = (bFront ? D->PrintFrontCm : D->PrintHindCm) * S;
		if (Fx)
		{
			if (bWater)
			{
				const FVector W(F.Pos.X, F.Pos.Y, Brain.Ground.Water(F.Pos.X, F.Pos.Y));
				Fx->AddRipple(W, 0.5f * Hip, FMath::Clamp(0.25f * FMath::Pow(T, 0.4f) * F.Impact, 0.05f, 1.5f));
				Fx->AddSplash(W, State.Velocity * 0.6 + FVector(0, 0, 120.0 * F.Impact), Len * 0.9f * FMath::Min(1.6f, F.Impact));
			}
			else
			{
				FDinoTrack Tr;
				Tr.Print = bFront ? D->PrintFront : D->PrintHind;
				Tr.Species = Species;
				Tr.Pos = F.Pos;
				Tr.YawDeg = F.YawDeg;
				Tr.LengthCm = Len;
				const float Soft = F.Surface == EDinoSurface::Mud ? 1.f : F.Surface == EDinoSurface::Snow ? 1.6f : F.Surface == EDinoSurface::Sand ? 0.8f : F.Surface == EDinoSurface::ForestFloor || F.Surface == EDinoSurface::Moss ? 0.5f : F.Surface == EDinoSurface::Grass ? 0.4f : 0.12f;
				Tr.DepthCm = FMath::Clamp(3.2f * FMath::Pow(T, 0.33f) * Soft * FMath::Sqrt(F.Impact), 0.2f, 14.f);
				Tr.Time = Now;
				Tr.SourceId = GetUniqueID();
				Fx->AddTrack(Tr);
				Fx->AddTrample(F.Pos, Len * 0.75f, FMath::Clamp(0.4f + 0.25f * T, 0.2f, 1.f));
				if (F.Impact > 1.25f || UDinoEnvSubsystem::State(this).Wetness < 0.25f) Fx->AddDust(F.Pos, F.Surface, Len * 0.7f * F.Impact, State.Velocity * 0.25);
			}
			if (T > 2.f) Fx->AddGroundThump(F.Pos, T * F.Impact);
		}
		if (Au) Au->PlayStep(F.Surface, Traits.MassKg, F.Pos, FMath::Clamp(Brain.F.SpeedRel * 0.5f, 0.f, 1.f));
		if (Ev) Ev->EmitNoise(bWater ? EDinoNoise::Splash : EDinoNoise::Step, F.Pos, (6.f + 34.f * FMath::Pow(T, 0.45f)) * F.Impact, Species, GetUniqueID());
	}
	if (!Fx) return;
	// Feet leaving the water carry some of it away.
	for (int32 i = 0; i < 4; ++i)
	{
		if (!Brain.Ev.bLift[i]) continue;
		const FVector P = Brain.F.Leg[i].Pos;
		const float Depth = Brain.Ground.Depth(P.X, P.Y);
		if (Depth < 4.f) continue;
		const FVector W(P.X, P.Y, Brain.Ground.Water(P.X, P.Y));
		Fx->AddRipple(W, 0.35f * Hip, 0.35f);
		Fx->AddSplash(W, State.Velocity * 0.9 + FVector(0, 0, 90), D->PrintHindCm * S * 0.6f);
	}
}

void ADinoAnimal::ActFx(float Dt)
{
	UDinoAudioSubsystem* Au = UDinoAudioSubsystem::Get(this);
	UDinoWorldFx* Fx = UDinoWorldFx::Get(this);
	const FDinoBody::FEvents& E = Brain.Ev;
	const float S = Traits.Scale;
	if (Au)
	{
		if (E.bCallStart) Au->PlayCall(Species, Traits.Age < 0.45f ? EDinoCall::Young : CurrentMood == EDinoMood::Alarmed || CurrentMood == EDinoMood::Fleeing || CurrentMood == EDinoMood::Alert ? EDinoCall::Alarm : CurrentMood == EDinoMood::Threatening ? EDinoCall::Threat : EDinoCall::Contact, this, S);
		if (E.bSnort) Au->PlayCall(Species, State.Act == EDinoAct::Sniff ? EDinoCall::Sniff : State.Act == EDinoAct::Attack ? EDinoCall::Attack : EDinoCall::Threat, this, S, 0.8f);
		if (E.bBite) Au->PlayCall(Species, EDinoCall::Chew, this, S, 0.5f);
		if (E.bSwallow) Au->PlayCall(Species, EDinoCall::Drink, this, S, 0.6f);
	}
	if (Fx)
	{
		if (E.bMuzzleWater)
		{
			const FVector M = Brain.MuzzleWorld;
			Fx->AddRipple(FVector(M.X, M.Y, Brain.Ground.Water(M.X, M.Y)), 0.25f * D->HipH * ModelScale, 0.16f);
		}
		if (E.bRake)
		{
			for (int32 i = 0; i < 4; ++i)
			{
				if (!Brain.F.Leg[i].bHeld) continue;
				const FVector P = Brain.F.Leg[i].Pos;
				Fx->AddDust(P, Brain.Ground.Surface(P.X, P.Y), 22.f * S, GetActorForwardVector() * -260.0 + FVector(0, 0, 90));
			}
		}
		if (State.Act == EDinoAct::Shake && RainWet > 0.4f && FMath::Fmod(State.ActTime, 0.2f) < Dt) Fx->AddSplash(BonePos(TEXT("spine_02")), FVector(0, 0, 60), 40.f * S);
	}
}

void ADinoAnimal::SkinState(float Dt)
{
	// Water, mud, snow and dust on the skin are heights and amounts in the material, in reference pose centimetres.
	if (FMath::Fmod(TestT + (float)GetWorld()->GetTimeSeconds() + Traits.Seed * 0.013f, 0.1f) > Dt && !bWoundsDirty) return;
	const FDinoEnvState& Env = UDinoEnvSubsystem::State(this);
	const float S = ModelScale, H = FMath::Max(Dt, 0.1f);
	const FVector P = GetActorLocation();
	const float Depth = Brain.Ground.Depth(P.X, P.Y);
	const bool bShown = Depth > 3.f;
	if (bShown) WetLine = FMath::Max(WetLine, bSettled ? 0.5f * D->HipH : Depth / S + 0.05f * D->HipH);
	else WetLine = FMath::Max(0.f, WetLine - H * (0.35f + 0.5f * Env.DayLight));
	RainWet = FMath::Clamp(RainWet + H * (Env.Rain > 0.05f ? 0.05f * Env.Rain : -0.006f), 0.f, 1.f);
	const EDinoSurface Sf = Brain.Ground.Surface(P.X, P.Y);
	if (Sf == EDinoSurface::Mud) MudLine = FMath::Min(0.36f * D->HipH, MudLine + H * 1.6f * (0.2f + State.SpeedMS));
	else if (bShown) MudLine = FMath::Max(0.f, MudLine - H * 6.f);
	else MudLine = FMath::Max(0.06f * D->HipH * Env.Wetness, MudLine - H * 0.05f);
	const float Still = FMath::Clamp(1.2f - State.SpeedMS * 0.3f, 0.2f, 1.f);
	Snow = FMath::Clamp(Snow + H * (Env.SnowFall > 0.05f ? 0.012f * Env.SnowFall * Still : -0.004f - 0.02f * FMath::Max(0.f, Env.TemperatureC)), 0.f, 0.85f);
	if (State.Act == EDinoAct::Shake) { Snow = FMath::Max(0.f, Snow - H * 0.7f); RainWet = FMath::Max(0.f, RainWet - H * 0.25f); }
	Body->SetCustomPrimitiveDataFloat(DinoCpd::WetLine, WetLine);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::RainWet, RainWet);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::MudLine, MudLine);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Snow, Snow);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Dust, Dust * (1.f - Env.Wetness));

	// Light that goes back to where it came from: only near the lamp or fire of the hunter, or as a faint glint of the moon.
	float Shine = 0.f;
	if (Env.DayLight < 0.35f && !IsDead())
	{
		const APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0);
		const UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this);
		if (Cam)
		{
			const FVector To = Cam->GetCameraLocation() - State.EyePos;
			const float M = (float)To.Size() / 100.f;
			const float Torch = Ev && Ev->Hunter.bTorch ? FMath::Clamp(40.f / FMath::Max(M, 4.f), 0.f, 3.f) : 0.f;
			Shine = (Torch + 0.05f + 1.5f * Env.Flash) * (1.f - Env.DayLight / 0.35f);
		}
	}
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Shine, Shine);
	Body->SetCustomPrimitiveDataFloat(DinoCpd::Pupil, FMath::Clamp(0.30f + 0.45f * (1.f - Env.DayLight) + 0.15f * Brain.F.Tension + (IsDead() ? 0.4f : 0.f), 0.2f, 0.9f));

	for (FDinoWound& W : WoundList)
	{
		W.Age += H;
		if (!bSettled || W.Age < 40.f)
		{
			const float Max = (W.Zone == EDinoHitZone::Heart || W.Zone == EDinoHitZone::Lungs || W.Zone == EDinoHitZone::Neck ? 0.55f : 0.32f) * D->HipH * W.Flow;
			const float Before = W.RunCm;
			W.RunCm += (Max - W.RunCm) * (1.f - FMath::Exp(-H * 0.10f));
			bWoundsDirty |= W.RunCm - Before > 0.05f;
		}
	}
	if (bWoundsDirty) PushWounds();
}

FVector ADinoAnimal::BonePos(FName Bone) const
{
	const int32 b = D ? D->FindBone(Bone) : INDEX_NONE;
	return b != INDEX_NONE && Cs.IsValidIndex(b) ? CsWorld.TransformPosition(Cs[b].GetLocation()) : GetActorLocation() + FVector(0, 0, D ? 0.7 * D->HipH * ModelScale : 100.0);
}

FVector ADinoAnimal::OrganPos(EDinoHitZone Zone) const
{
	if (D) for (const FDinoOrgan& O : D->Organs)
	{
		if (O.Zone != Zone || !Cs.IsValidIndex(O.Bone)) continue;
		return CsWorld.TransformPosition(Cs[O.Bone].TransformPosition(D->Ref[O.Bone].InverseTransformPosition(0.5 * (O.A + O.B))));
	}
	return BonePos(TEXT("spine_02"));
}

FBox ADinoAnimal::BulletBounds() const
{
	return Body ? Body->Bounds.GetBox() : FBox(ForceInit);
}
