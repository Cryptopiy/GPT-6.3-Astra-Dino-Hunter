#include "Hunter/HunterTest.h"
#include "Hunter/HunterAutopilot.h"
#include "Hunter/HunterBallistics.h"
#include "Hunter/HunterMovement.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "DinoHunterModule.h"
#include "Fx/DinoTracks.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/Engine.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/SkeletalMesh.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

static FString OutDir() { FString D; if (!FParse::Value(FCommandLine::Get(), TEXT("HunOut="), D)) D = FPaths::ProjectDir() / TEXT("Work/hunter"); return D; }
void HunterShot(const FString& Name) { FScreenshotRequest::RequestScreenshot(OutDir() / Name + TEXT(".png"), false, false); }

static UMaterialInterface* Paint(UObject* Outer, FLinearColor C)
{
	UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(M, Outer); D->SetVectorParameterValue(TEXT("Color"), C); return D;
}

// ---------------------------------------------------------------------------------------------------------------- stand-in animal

AHunterTestDino::AHunterTestDino()
{
	auto Add = [&](const TCHAR* N, const TCHAR* Mesh, FVector At, FVector Size, FRotator R = FRotator::ZeroRotator)
	{
		UStaticMeshComponent* C = CreateDefaultSubobject<UStaticMeshComponent>(N); C->SetupAttachment(RootComponent); C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, Mesh));
		C->SetRelativeLocationAndRotation(At, R); C->SetRelativeScale3D(Size / 100.); C->SetCollisionEnabled(ECollisionEnabled::NoCollision); Parts.Add(C);
	};
	const TCHAR* S = TEXT("/Engine/BasicShapes/Sphere.Sphere"); const TCHAR* Y = TEXT("/Engine/BasicShapes/Cylinder.Cylinder");
	Add(TEXT("Trunk"), S, FVector(0, 0, 190), FVector(330, 130, 170)); Add(TEXT("Neck"), S, FVector(200, 0, 265), FVector(190, 55, 70), FRotator(40, 0, 0)); Add(TEXT("Head"), S, FVector(320, 0, 325), FVector(120, 40, 50));
	Add(TEXT("Tail"), S, FVector(-260, 0, 200), FVector(340, 45, 60));
	int32 i = 0; for (FVector L : { FVector(90, 40, 60), FVector(90, -40, 60), FVector(-70, 45, 65), FVector(-70, -45, 65) }) Add(*FString::Printf(TEXT("Leg%d"), i++), Y, L, FVector(34, 34, 130));
}
void AHunterTestDino::BeginPlay()
{
	Super::BeginPlay(); Rng = FDinoRandom::Stream(TEXT("testdino"), Who.Id); Heading = GetActorRotation().Yaw; if (Who.Species == EDinoSpecies::Triceratops) Who.Species = EDinoSpecies::Parasaurolophus;
	for (UStaticMeshComponent* P : Parts) P->SetMaterial(0, Paint(this, FLinearColor(.16f, .13f, .07f)));
}
static bool Ellipsoid(const FVector& C, const FVector& R, const FVector& A, const FVector& D, double& In, double& Out)
{
	const FVector O = (A - C) / R, V = D / R; const double a = V | V, b = O | V, c = (O | O) - 1, q = b * b - a * c;
	if (q < 0) return false; In = (-b - FMath::Sqrt(q)) / a; Out = (-b + FMath::Sqrt(q)) / a; return true;
}
bool AHunterTestDino::ReceiveBullet(const FVector& A, const FVector& B, FVector& V, float M, FDinoShotRecord& Rec)
{
	const FTransform T = GetActorTransform();
	const FVector a = T.InverseTransformPosition(A), b = T.InverseTransformPosition(B), D = (b - a).GetSafeNormal(); const double L = FVector::Dist(a, b);
	double In, Out;
	struct FPart { FVector C, R; EDinoOrgan O; }; const FPart P[] = { { FVector(0, 0, 190), FVector(165, 65, 85), EDinoOrgan::Muscle }, { FVector(320, 0, 325), FVector(60, 20, 25), EDinoOrgan::Brain }, { FVector(200, 0, 265), FVector(80, 26, 50), EDinoOrgan::Artery } };
	for (const FPart& X : P)
	{
		if (!Ellipsoid(X.C, X.R, a, D, In, Out) || In < 0 || In > L) continue;
		float E = .5f * M * float(FMath::Square(V.Size() * .01));
		auto Seg = [&](EDinoOrgan O, double S, double F, float Loss) { FDinoShotSegment G; G.Organ = O; G.In = a + D * S; G.Out = a + D * F; G.EnergyIn = E; E = FMath::Max(0.f, E - Loss * float(F - S)); G.EnergyOut = E; Rec.Path.Add(G); };
		Rec.bHit = true; Rec.EntryWorld = T.TransformPosition(a + D * In); Rec.EntryNormal = T.TransformVector((a + D * In - X.C) / (X.R * X.R)).GetSafeNormal();
		Seg(EDinoOrgan::Skin, In, In + 3, 60); double Hi, Ho, Li, Lo; const FVector H = FVector(95, 0, 175);
		if (X.O == EDinoOrgan::Muscle && Ellipsoid(H, FVector(20, 18, 24), a, D, Hi, Ho)) { Seg(EDinoOrgan::Heart, Hi, Ho, 25); DieIn = 6 + Rng.FRand() * 5; }
		else if (X.O == EDinoOrgan::Muscle && Ellipsoid(FVector(70, 0, 200), FVector(75, 42, 42), a, D, Li, Lo)) { Seg(EDinoOrgan::Lung, Li, Lo, 14); if (DieIn < 0) DieIn = 22 + Rng.FRand() * 35; }
		else if (X.O == EDinoOrgan::Brain) { Seg(EDinoOrgan::Brain, In + 3, Out, 60); DieIn = 0.01f; }
		else { Seg(EDinoOrgan::Gut, In + 3, Out, 20); Blood += .1f; }
		Rec.bExit = E > 400; Rec.Direction = V.GetSafeNormal(); V *= Rec.bExit ? FMath::Sqrt(E / (.5f * M * float(FMath::Square(V.Size() * .01)))) : 0.f;
		ShotRecords.Add(Rec); OnShot.Broadcast(this, Rec); Suspicion = 2; Blood += .05f; return true;
	}
	return false;
}
void AHunterTestDino::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!bAlive) { Fall = FMath::Min(1.f, Fall + Dt / 1.1f); SetActorRotation(FRotator(0, Heading, 86.f * Fall * Fall)); FVector P = GetActorLocation(); P.Z = 55 * Fall * Fall; SetActorLocation(P); Vel = FVector::ZeroVector; return; }
	if (DieIn > 0 && (DieIn -= Dt) <= 0) { bAlive = false; OnDeath.Broadcast(this); FHunterEnv::Event(TEXT("kill"), this, GetActorLocation()); return; }
	const APawn* H = GetWorld()->GetFirstPlayerController() ? GetWorld()->GetFirstPlayerController()->GetPawn() : nullptr;
	Think -= Dt;
	if (Think <= 0 && !bStill)
	{
		Think = Rng.FRandRange(.25f, .5f);
		if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(this))
		{
			for (const FDinoNoiseEvent& N : S->RecentNoises()) if (N.Source.Get() == H && GetWorld()->GetTimeSeconds() - N.Time < .5) { const float Lv = S->LevelAt(N, EyeLocation()) - S->MaskingAt(EyeLocation()); if (Lv > 0) Suspicion += Lv * .006f; if (N.Type == EDinoNoise::Shot) Suspicion = 2; }
			Suspicion += .6f * FMath::Min(1.f, S->SmellAt(EyeLocation(), TEXT("Hunter")));
		}
		if (const ADinoHunterPawn* P = Cast<ADinoHunterPawn>(H)) { const FVector D = P->EyeLocation() - EyeLocation(); if (FVector::DotProduct(D.GetSafeNormal(), GetActorForwardVector()) > -.5) Suspicion += P->Visibility() * float(FMath::Square(3500. / FMath::Max(800., D.Size()))) * .12f; }
		Suspicion = FMath::Min(2.f, Suspicion); if (FleeT <= 0) Suspicion *= .93f;
		const EDinoAlarm Was = Alarm; Alarm = Suspicion > 1.1f ? EDinoAlarm::Flight : Suspicion > .6f ? EDinoAlarm::Alarmed : Suspicion > .25f ? EDinoAlarm::Attentive : EDinoAlarm::Calm;
		if (Alarm != Was) FHunterEnv::Event(TEXT("alert"), this, GetActorLocation(), FString::Printf(TEXT("{\"level\":%d}"), int32(Alarm)));
		if (Alarm == EDinoAlarm::Flight && H) { if (FleeT <= 0) FleeT = 14; const FVector D = GetActorLocation() - H->GetActorLocation(); Heading = FMath::FixedTurn(Heading, float(D.Rotation().Yaw), 40); Speed = 900; }
		else if (Alarm == EDinoAlarm::Calm) { if (Rng.FRand() < .12f) Speed = Speed > 0 ? 0 : 70; Heading += Rng.FRandRange(-9, 9); if (GetActorLocation().Size2D() > 22000) Heading = float((-GetActorLocation()).Rotation().Yaw); }
		else Speed = 0;
	}
	FleeT -= Dt; if (FleeT < 0 && FleeT > -1) { Suspicion = .3f; FleeT = -2; }
	if (bStill) Speed = 0;
	Vel = FMath::VInterpTo(Vel, FRotator(0, Heading, 0).Vector() * Speed * (DieIn > 0 ? .8f : 1.f), Dt, 1.6f);
	SetActorLocation(GetActorLocation() + Vel * Dt); SetActorRotation(FRotator(0, FMath::FixedTurn(GetActorRotation().Yaw, Heading, 60 * Dt), 0));
	StepDist += float(Vel.Size()) * Dt;
	if (StepDist > 150)
	{
		StepDist = 0; UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(this); if (!T) return;
		FDinoTrack K; K.AnimalId = Who.Id; K.Species = Who.Species; K.Location = GetActorLocation(); K.Yaw = Heading; K.Speed = float(Vel.Size()) * .01f; K.Length = 45; K.Depth = .6f; T->AddTrack(K);
		if (Blood > 0 || DieIn > 0) { FDinoBloodMark M; M.AnimalId = Who.Id; M.Location = GetActorLocation(); M.Amount = 20; M.bFroth = DieIn > 12; T->AddBlood(M); }
	}
}

// ---------------------------------------------------------------------------------------------------------------- range

AHunterTestMode::AHunterTestMode() { PrimaryActorTick.bCanEverTick = true; DefaultPawnClass = ADinoHunterPawn::StaticClass(); }

void AHunterTestMode::InitGame(const FString& Map, const FString& Options, FString& Error)
{
	Super::InitGame(Map, Options, Error);
	int32 Seed = 1; FParse::Value(FCommandLine::Get(), TEXT("-Seed="), Seed); FDinoRandom::SetSeed(Seed);
	FParse::Value(FCommandLine::Get(), TEXT("HunTest="), Tests, false);
	if (!FParse::Param(FCommandLine::Get(), TEXT("HunNoRange"))) BuildRange();
}

/** one degree and more apart as seen from the origin */
static float BoardY(int32 D) { return D * 100.f * FMath::Tan(FMath::DegreesToRadians(D == 100 ? -3.f : D == 150 ? -1.6f : D == 200 ? 0.f : D == 300 ? 1.f : 2.f)); }

void AHunterTestMode::BuildRange()
{
	UWorld* W = GetWorld();
	auto Mesh = [&](const TCHAR* Path, FVector At, FVector Size, FRotator R, const TCHAR* Tag, FLinearColor C, bool bGrid = false)
	{
		AStaticMeshActor* A = W->SpawnActor<AStaticMeshActor>(At, R); UStaticMeshComponent* M = A->GetStaticMeshComponent(); M->SetMobility(EComponentMobility::Movable);
		UStaticMesh* S = LoadObject<UStaticMesh>(nullptr, Path); M->SetStaticMesh(S); A->SetActorScale3D(Size / 100.); M->ComponentTags.Add(Tag); M->SetCollisionProfileName(TEXT("BlockAll"));
		if (bGrid) M->SetMaterial(0, LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/EngineMaterials/WorldGridMaterial.WorldGridMaterial"))); else M->SetMaterial(0, Paint(A, C));
		return A;
	};
	const TCHAR* Cube = TEXT("/Engine/BasicShapes/Cube.Cube"); const TCHAR* Cyl = TEXT("/Engine/BasicShapes/Cylinder.Cylinder"); const TCHAR* Sph = TEXT("/Engine/BasicShapes/Sphere.Sphere");
	const FLinearColor Earth(.09f, .10f, .045f), Wood(.12f, .07f, .035f), Stone(.16f, .16f, .15f);
	// ground with a pool: x -6000..-3000, y 2000..6000 goes down to -2 m
	Mesh(Cube, FVector(27000, 0, -500), FVector(60000, 80000, 1000), FRotator::ZeroRotator, TEXT("Grass"), Earth);
	Mesh(Cube, FVector(-23000, 0, -500), FVector(34000, 80000, 1000), FRotator::ZeroRotator, TEXT("Grass"), Earth);
	Mesh(Cube, FVector(-4500, -19000, -500), FVector(3000, 42000, 1000), FRotator::ZeroRotator, TEXT("Grass"), Earth); Mesh(Cube, FVector(-4500, 23000, -500), FVector(3000, 34000, 1000), FRotator::ZeroRotator, TEXT("Grass"), Earth);
	Mesh(Cube, FVector(-4500, 4000, -109), FVector(3020, 4000, 20), FRotator(0, 0, 0) + FRotator(3.8f, 0, 0), TEXT("Gravel"), Stone);
	Mesh(Cube, FVector(-4500, 4000, -21), FVector(3000, 4000, 2), FRotator::ZeroRotator, TEXT("WaterLook"), FLinearColor(.02f, .05f, .06f))->SetActorEnableCollision(false);
	// slopes 20, 35, 50 degrees
	int32 k = 0; for (float S : { 20.f, 35.f, 50.f }) Mesh(Cube, FVector(1500 + 800 * FMath::Cos(FMath::DegreesToRadians(S)), 3000 + 900 * k++, 800 * FMath::Sin(FMath::DegreesToRadians(S)) - 10), FVector(1600, 800, 20), FRotator(S, 0, 0), TEXT("Grass"), Stone);
	// logs and a ledge, all straight north of (0, -1500)
	k = 0; for (float D : { 25.f, 45.f, 70.f, 88.f, 125.f }) { Mesh(Cyl, FVector(600 + 600 * k, -1500, D * .5f), FVector(D, D, 500), FRotator(0, 0, 90), TEXT("Wood"), Wood); ++k; }
	Mesh(Cube, FVector(600, -2600, 35), FVector(500, 500, 70), FRotator::ZeroRotator, TEXT("Rock"), Stone);
	FRandomStream R = FDinoRandom::Stream(TEXT("range"), 0);
	for (int32 i = 0; i < 90; ++i)
	{
		const FVector P(R.FRandRange(-20000, 45000), R.FRandRange(-26000, 26000), 0); if (FMath::Abs(P.Y) < 3800 && P.X > -7500 && P.X < 45000) continue;
		Mesh(Cyl, P + FVector(0, 0, 600), FVector(R.FRandRange(50, 110), R.FRandRange(50, 110), 1200), FRotator::ZeroRotator, TEXT("Wood"), Wood); for (int32 j = 0; j < 4; ++j) Mesh(TEXT("/Engine/BasicShapes/Cone.Cone"), P + FVector(0, 0, 500 + 260 * j), FVector(620 - 120 * j, 620 - 120 * j, 420), FRotator::ZeroRotator, TEXT("Leaves"), FLinearColor(.025f, .05f + .02f * R.FRand(), .02f))->SetActorEnableCollision(false);
	}
	for (int32 i = 0; i < 40; ++i) { const FVector P(R.FRandRange(2000, 40000), R.FRandRange(-9000, 9000), 0); if (FMath::Abs(P.Y) < 700) continue; Mesh(Sph, P, FVector(R.FRandRange(60, 260), R.FRandRange(60, 260), R.FRandRange(60, 150)), FRotator(0, R.FRand() * 360, 0), TEXT("Rock"), Stone); }
	// zero boards, 10 cm squares: 100 150 200 300 400 m
	for (int32 D : { 100, 150, 200, 300, 400 })
	{
		const float Y = BoardY(D);
		AStaticMeshActor* A = Mesh(Cube, FVector(D * 100, Y, 162), FVector(4, 100, 100), FRotator::ZeroRotator, TEXT("Wood"), FLinearColor(.75f, .72f, .62f)); A->Tags.Add(*FString::Printf(TEXT("Board%d"), D));
		Mesh(Cube, FVector(D * 100 - 3, Y, 162), FVector(1, 100, .8f), FRotator::ZeroRotator, TEXT("Wood"), FLinearColor::Black)->SetActorEnableCollision(false); Mesh(Cube, FVector(D * 100 - 3, Y, 162), FVector(1, .8f, 100), FRotator::ZeroRotator, TEXT("Wood"), FLinearColor::Black)->SetActorEnableCollision(false);
	}
	ADirectionalLight* Sun = W->SpawnActor<ADirectionalLight>(FVector(0, 0, 1000), FRotator(-28, 130, 0)); Sun->SetMobility(EComponentMobility::Movable); Sun->GetLightComponent()->SetIntensity(9.f); Sun->GetLightComponent()->SetLightColor(FLinearColor(1, .86f, .7f)); Cast<UDirectionalLightComponent>(Sun->GetLightComponent())->SetAtmosphereSunLight(true);
	ASkyLight* Sky = W->SpawnActor<ASkyLight>(); Sky->GetLightComponent()->SetMobility(EComponentMobility::Movable); Sky->GetLightComponent()->bRealTimeCapture = true; Sky->GetLightComponent()->MarkRenderStateDirty();
	AActor* Atm = W->SpawnActor<ASkyAtmosphere>(); (void)Atm;
	AExponentialHeightFog* Fog = W->SpawnActor<AExponentialHeightFog>(); Fog->GetComponent()->SetFogDensity(.012f); Fog->GetComponent()->SetFogHeightFalloff(.06f);
	FHunterEnv::TestGround = [](const FVector& P, FHunterGround& G)
	{
		G.bValid = true; G.Bed = EDinoSurface::Grass; G.WaterDepth = 0;
		if (P.X > -6000 && P.X < -3000 && P.Y > 2000 && P.Y < 6000) { G.WaterZ = -20; G.Bed = EDinoSurface::Gravel; const float Z = -99.f + float(P.X + 4500) * FMath::Tan(FMath::DegreesToRadians(3.8f)); G.WaterDepth = FMath::Max(0.f, (-20.f - Z) * .01f); }
		else if (P.Y < -5000) G.Bed = P.X < 5000 ? EDinoSurface::Moss : EDinoSurface::ForestFloor; else if (P.Y > 9000) G.Bed = EDinoSurface::Gravel;
		return true;
	};
}

void AHunterTestMode::StartPlay()
{
	Super::StartPlay();
	ADinoHunterPawn* P = nullptr; if (APlayerController* PC = GetWorld()->GetFirstPlayerController()) P = Cast<ADinoHunterPawn>(PC->GetPawn());
	if (!P) { UE_LOG(LogDino, Error, TEXT("hunter test: no pawn")); return; }
	P->PlaceAt(FVector(0, 0, 0), 0); P->CampFeet = FVector(-2000, -2500, 0);
	int32 Num = 0; FParse::Value(FCommandLine::Get(), TEXT("HunDinos="), Num); float Dist = 160; FParse::Value(FCommandLine::Get(), TEXT("-Distance="), Dist);
	FRandomStream R = FDinoRandom::Stream(TEXT("dinos"));
	for (int32 i = 0; i < Num; ++i)
	{
		const float A = FMath::DegreesToRadians(R.FRandRange(-35, 35)); const float D = Dist * R.FRandRange(.85f, 1.2f) * 100;
		const FTransform T(FRotator(0, R.FRand() * 360, 0), FVector(D * FMath::Cos(A), D * FMath::Sin(A), 0));
		AHunterTestDino* X = GetWorld()->SpawnActorDeferred<AHunterTestDino>(AHunterTestDino::StaticClass(), T); X->Who.Id = i + 1; X->bStill = FParse::Param(FCommandLine::Get(), TEXT("HunStill")); if (X->bStill) X->SetActorTransform(FTransform(FRotator(0, 90, 0), FVector(Dist * 100, 0, 0))); X->FinishSpawning(X->bStill ? FTransform(FRotator(0, 90, 0), FVector(Dist * 100, 900.f * i, 0)) : T);
	}
	FString F;
	if (FParse::Value(FCommandLine::Get(), TEXT("HunScript="), F)) { TSharedPtr<FHunterScript> S = MakeShared<FHunterScript>(); if (S->Load(F)) P->SetDriver(S); }
	else if (const EDinoAutoPlay M = FHunterAutopilot::FromCommandLine(); M != EDinoAutoPlay::None) P->SetDriver(MakeShared<FHunterAutopilot>(M));
}

void AHunterTestMode::Tick(float Dt)
{
	Super::Tick(Dt); Clock += Dt; ++Frame;
	if (!bRan && Frame > 3)
	{
		bRan = true;
		if (Tests.Contains(TEXT("table"))) Tables();
		if (Tests.Contains(TEXT("zero"))) Zero();
		if (Tests.Contains(TEXT("fuzz"))) Fuzz();
	}
	float End = 0; if (FParse::Value(FCommandLine::Get(), TEXT("HunSeconds="), End) && Clock > End) FPlatformMisc::RequestExit(false);
}

void AHunterTestMode::Tables()
{
	auto Print = [](const TCHAR* Name, float V0, float Bc, float Zero, float Sight, float Wind, TArray<float> R, bool bG1)
	{
		TArray<FHunterBallistics::FRow> T; FHunterBallistics::Table(V0, Bc, Zero, Sight, Wind, R, T, bG1); UE_LOG(LogDino, Display, TEXT("TABLE %s"), Name);
		for (const auto& X : T) UE_LOG(LogDino, Display, TEXT("TABLE  %5.0f m  drop %7.1f cm  drift %6.1f cm  v %5.0f m/s (%5.0f fps)  t %.3f s"), X.Range, X.Drop * 100, X.Drift * 100, X.Speed, X.Speed / .3048f, X.Time);
	};
	TArray<float> Y; for (int32 i = 1; i <= 5; ++i) Y.Add(91.44f * i);
	Print(TEXT("180 gr G1 0.500 2960 fps, zero 100 yd (published 2771 2591 2417 2250 2089 fps)"), 902.2f, .5f, 91.44f, .0381f, 4.4704f, Y, true);
	Print(TEXT("game load"), 890, .28f, 150, .045f, 4, { 50, 100, 150, 200, 250, 300, 400 }, false);
	UE_LOG(LogDino, Display, TEXT("TABLE elevation %.3f mrad"), FHunterBallistics::ZeroElevation() * 1000);
}

/** Real bullets of the subsystem at the boards: where do they land against the line of the reticle? */
void AHunterTestMode::Zero()
{
	UHunterBulletSubsystem* B = UHunterBulletSubsystem::Get(this); UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(this);
	S->WindProvider = [](const FVector&) { return FVector::ZeroVector; };
	const FVector Eye(0, 0, 162);
	for (int32 D : { 100, 150, 200, 300, 400 })
	{
		const float Y = BoardY(D); const FVector Aim(D * 100 - 2, Y, 162); const FQuat Q = (Aim - Eye).ToOrientationQuat(); const float E = FHunterBallistics::ZeroElevation();
		for (int32 i = 0; i < 5; ++i)
		{
			const FVector Mz = Eye + Q.RotateVector(FVector(70, 0, -4.5)); const int32 Id = B->Fire(Mz, Q.RotateVector(FVector(FMath::Cos(E), 0, FMath::Sin(E))), nullptr);
			B->OnEnd.AddWeakLambda(this, [Id, Aim, D](const FHunterBullet& X) { if (X.Id == Id) UE_LOG(LogDino, Display, TEXT("ZERO %d m: right %+.1f cm, up %+.1f cm (table %+.1f), t %.3f"), D, X.End.Y - Aim.Y, X.End.Z - Aim.Z, FHunterBallistics::DropAt(float(D)) * 100, X.Time); });
		}
	}
}

/** Ten minutes of nonsense per seed on the bare machine: no lock-up, no cartridge lost. */
void AHunterTestMode::Fuzz()
{
	int32 Bad = 0, Shots = 0, Loads = 0; float LongestStuck = 0; TSet<int32> Seen;
	for (int32 Seed = 0; Seed < 20; ++Seed)
	{
		FRandomStream R(Seed * 77 + 5); FHunterRifle G; FHunterRifle::FWish W; int32 Shot = 0; G.OnEvent = [&](EHunterRifleEvent E) { if (E == EHunterRifleEvent::Shot) ++Shot; };
		float Stuck = 0;
		for (int32 i = 0; i < 36000; ++i)
		{
			const float Dt = R.FRand() < .02f ? .12f : 1.f / 60;
			if (R.FRand() < .05f) W.bFire = !W.bFire; if (R.FRand() < .02f) W.bAim = !W.bAim; if (R.FRand() < .008f) W.bSprint = !W.bSprint; if (R.FRand() < .004f) W.bBlocked = !W.bBlocked; W.bLoad = R.FRand() < .03f; W.bInspect = R.FRand() < .003f;
			G.Update(Dt, W); Seen.Add(int32(G.GetPhase()));
			const int32 Have = G.Loaded() + (G.HasCartridgeInHand() ? 1 : 0) + G.Fired, Got = G.Start + G.Taken - G.Returned;
			if (Have != Got || G.GetMagazine() < 0 || G.GetMagazine() >= G.Capacity() || G.Loaded() > G.Capacity() || Shot != G.Fired) { if (++Bad < 5) UE_LOG(LogDino, Error, TEXT("FUZZ seed %d frame %d: have %d, should be %d, phase %d"), Seed, i, Have, Got, int32(G.GetPhase())); }
			FRifleAnimState A; G.Write(A); if (A.BoltTravel > 0 && A.BoltAngle < .999f) ++Bad;
		}
		// let go of everything: it must come to rest closed or open-empty, then accept loading and fire
		W = FHunterRifle::FWish(); for (int32 i = 0; i < 600; ++i) G.Update(1.f / 60, W);
		for (int32 n = 0; n < 7; ++n) { W.bLoad = true; G.Update(1.f / 60, W); W.bLoad = false; for (int32 i = 0; i < 90; ++i) G.Update(1.f / 60, W); }
		for (int32 i = 0; i < 240; ++i) { G.Update(1.f / 60, W); Stuck += 1.f / 60; if (G.ReadyToFire()) { LongestStuck = FMath::Max(LongestStuck, Stuck); break; } }
		if (!G.ReadyToFire() || G.Loaded() != G.Capacity()) { ++Bad; UE_LOG(LogDino, Error, TEXT("FUZZ seed %d: not ready after loading, phase %d, loaded %d"), Seed, int32(G.GetPhase()), G.Loaded()); }
		const int32 F0 = Shot; for (int32 n = 0; n < G.Capacity(); ++n) { W.bFire = true; for (int32 i = 0; i < 30; ++i) G.Update(1.f / 60, W); W.bFire = false; for (int32 i = 0; i < 100; ++i) G.Update(1.f / 60, W); }
		if (Shot - F0 != G.Capacity() || G.Loaded() != 0) { ++Bad; UE_LOG(LogDino, Error, TEXT("FUZZ seed %d: %d cartridges gave %d shots"), Seed, G.Capacity(), Shot - F0); }
		Shots += Shot; Loads += G.Taken;
	}
	UE_LOG(LogDino, Display, TEXT("FUZZ 20 x 10 min: %d problems, %d shots, %d cartridges taken, %d phases seen"), Bad, Shots, Loads, Seen.Num());
}

// ---------------------------------------------------------------------------------------------------------------- script

bool FHunterScript::Load(const FString& File)
{
	TArray<FString> L; if (!FFileHelper::LoadFileToStringArray(L, *File)) { UE_LOG(LogDino, Error, TEXT("no script %s"), *File); return false; }
	for (FString& S : L) { S.TrimStartAndEndInline(); if (S.IsEmpty() || S[0] == '#') continue; FLine X; S.ParseIntoArrayWS(X.W); X.T = FCString::Atof(*X.W[0]); X.W.RemoveAt(0); Lines.Add(X); }
	Lines.StableSort([](const FLine& A, const FLine& B) { return A.T < B.T; }); return true;
}

void FHunterScript::Drive(ADinoHunterPawn& P, float Dt, FHunterInput& O)
{
	T += Dt; O = Held;
	auto F = [](const FLine& L, int32 i) { return L.W.IsValidIndex(i) ? FCString::Atof(*L.W[i]) : 0.f; };
	while (Next < Lines.Num() && Lines[Next].T <= T)
	{
		const FLine& L = Lines[Next++]; const FString& C = L.W[0]; const bool b = F(L, 1) > 0;
		if (C == TEXT("aim")) Held.bAim = b; else if (C == TEXT("fire")) Held.bFire = b; else if (C == TEXT("sprint")) Held.bSprint = b; else if (C == TEXT("jog")) Held.bJog = b; else if (C == TEXT("move")) Held.Move = FVector2D(F(L, 1), F(L, 2));
		else if (C == TEXT("press")) { const FString& K = L.W[1]; if (K == TEXT("load")) O.bLoad = true; else if (K == TEXT("crouch")) O.bCrouch = true; else if (K == TEXT("prone")) O.bProne = true; else if (K == TEXT("step")) O.bStep = true; else if (K == TEXT("inspect")) O.bInspect = true; else if (K == TEXT("examine")) O.bExamine = true; else if (K == TEXT("wind")) O.bWind = true; }
		else if (C == TEXT("wheel")) O.Wheel = F(L, 1); else if (C == TEXT("turn")) Turns.Add({ FVector2D(F(L, 1), F(L, 2)), FMath::Max(.01f, F(L, 3)) });
		else if (C == TEXT("look")) { P.GetController()->SetControlRotation(FRotator(F(L, 2), F(L, 1), 0)); bLookAt = false; } else if (C == TEXT("lookat")) { bLookAt = true; LookAt = FVector(F(L, 1), F(L, 2), F(L, 3)); } else if (C == TEXT("lookfree")) bLookAt = false;
		else if (C == TEXT("shot")) HunterShot(L.W[1]); else if (C == TEXT("series")) { Series = L.W[1]; SeriesEvery = F(L, 2); SeriesNext = float(T); SeriesNum = 0; } else if (C == TEXT("stop")) Series.Empty();
		else if (C == TEXT("tp")) P.PlaceAt(FVector(F(L, 1), F(L, 2), F(L, 3)), F(L, 4)); else if (C == TEXT("hit")) P.TakeHit(nullptr, FVector(F(L, 2), F(L, 3), 0), F(L, 1)); else if (C == TEXT("trace")) bTrace = b;
		else if (C == TEXT("cmd")) { FString S; for (int32 i = 1; i < L.W.Num(); ++i) S += L.W[i] + TEXT(" "); GEngine->Exec(P.GetWorld(), *S); } else if (C == TEXT("quit")) FPlatformMisc::RequestExit(false);
		else UE_LOG(LogDino, Error, TEXT("script: %s?"), *C);
	}
	FVector2D Deg = FVector2D::ZeroVector;
	for (int32 i = Turns.Num() - 1; i >= 0; --i) { FTurn& X = Turns[i]; const float K = FMath::Min(1.f, Dt / X.Time); Deg += X.Left * K; X.Left *= 1 - K; X.Time -= Dt; if (X.Time <= 0) Turns.RemoveAt(i); }
	if (bLookAt) { const FRotator R = (LookAt - P.EyeLocation()).Rotation(), N = P.GetControlRotation(); Deg = FVector2D(FRotator::NormalizeAxis(R.Yaw - N.Yaw), FRotator::NormalizeAxis(R.Pitch - N.Pitch)) * FMath::Min(1.f, Dt * 12); }
	O.Look = Deg / P.DegreesPerCount();
	if (!Series.IsEmpty() && T >= SeriesNext) { SeriesNext += SeriesEvery; HunterShot(FString::Printf(TEXT("%s_%03d"), *Series, SeriesNum++)); }
	if (bTrace && T >= TraceNext)
	{
		TraceNext = float(T) + .1f; const FRifleAnimState& A = P.Rifle();
		UE_LOG(LogDino, Display, TEXT("TRACE t %.2f pos %.0f %.0f %.0f v %.2f stance %d eye %.0f depth %.2f surf %d noise %.0f seen %.2f heart %.0f stam %.2f sway %.3f %.3f aim %.2f sprint %.2f low %.2f phase %d mag %d ch %d"), T, P.GetActorLocation().X, P.GetActorLocation().Y, P.GetActorLocation().Z, P.Speed(), int32(P.Stance()), P.EyeLocation().Z - P.Standing().Point.Z,
			P.Standing().WaterDepth, int32(P.Standing().Surface), P.Loudness(), P.Visibility(), P.Vitals().Heart, P.Vitals().Stamina, P.Vitals().Sway.X, P.Vitals().Sway.Y, A.AimBlend, A.SprintBlend, A.LowerBlend, int32(A.Phase), A.Magazine, int32(A.Chamber));
	}
}
