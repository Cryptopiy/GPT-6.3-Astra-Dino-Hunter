#include "Dino/Test/DinoAnimTest.h"
#include "Dino/Test/DinoScenario.h"
#include "Dino/Anim/DinoMotion.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformMisc.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/Archive.h"
#include "UnrealClient.h"
#include "DinoHunterModule.h"

struct FDinoAnimTestAnimal { TWeakObjectPtr<AActor> Actor; TWeakObjectPtr<UDinoMotion> Motion; TWeakObjectPtr<USkeletalMeshComponent> Mesh; dino::Script Script; dino::PoseLog Log; TArray<int32> Bones; };
struct FDinoAnimTestData
{
	dino::Json J; TSharedPtr<dino::TestGround> Ground; TArray<FDinoAnimTestAnimal> Animals; TWeakObjectPtr<ACameraActor> Camera; FString Dir, View = TEXT("side"); double T = 0, End = 6, Every = 0, From = 0, To = 1e9, Next = 0, Zoom = 1, Fov = 30; int32 Shot = 0, Warm = 0; FVector Center = FVector::ZeroVector; bool bOver = false; double Us = 0, UsMax = 0; int32 N = 0;
};

UDinoAnimTest::UDinoAnimTest() = default;
UDinoAnimTest::~UDinoAnimTest() = default;
UDinoAnimTest::UDinoAnimTest(FVTableHelper& Helper) : Super(Helper) {}

bool UDinoAnimTest::ShouldCreateSubsystem(UObject* Outer) const
{
	FString F; const UWorld* W = Cast<UWorld>(Outer); return Super::ShouldCreateSubsystem(Outer) && W && W->IsGameWorld() && FParse::Value(FCommandLine::Get(), TEXT("DinoAnimTest="), F);
}
void UDinoAnimTest::Deinitialize() { D.Reset(); Super::Deinitialize(); }

static FString DnStr(const dino::Json& J, const char* K, const TCHAR* Def = TEXT("")) { const dino::Json* S = J.Get(K); return S ? FString(UTF8_TO_TCHAR(S->s.c_str())) : FString(Def); }

void UDinoAnimTest::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W); FString F, T; FParse::Value(FCommandLine::Get(), TEXT("DinoAnimTest="), F); F.TrimQuotesInline(); if (FPaths::IsRelative(F)) { FString R = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()); const int32 K = R.Find(TEXT("/Work/sb/")); if (K != INDEX_NONE) R.LeftInline(K); F = R / F; } D = MakeUnique<FDinoAnimTestData>(); std::string Err;
	if (!FFileHelper::LoadFileToString(T, *F) || !dino::Json::Parse(TCHAR_TO_UTF8(*T), D->J, &Err)) { UE_LOG(LogDino, Error, TEXT("[AnimTest] %s: %s"), *F, UTF8_TO_TCHAR(Err.c_str())); FPlatformMisc::RequestExit(false); return; }
	const dino::Json& J = D->J; D->End = J.Get("seconds", 6); D->Ground = MakeShared<dino::TestGround>(); D->Ground->Load(J.Get("ground")); FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(J.Get("dt", 1.0 / 60));
	if (const dino::Json* S = J.Get("shots")) { D->Dir = DnStr(*S, "dir"); D->Every = S->Get("every", 0.1); D->From = S->Get("from", 0); D->To = S->Get("to", 1e9); D->View = DnStr(*S, "view", TEXT("side")); D->Zoom = S->Get("zoom", 1); D->Fov = S->Get("fov", 30); }
	UDinoMotion::SetWorldGround(&W, D->Ground);
	// light
	FActorSpawnParameters SP; SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	if (ADirectionalLight* L = W.SpawnActor<ADirectionalLight>(FVector::ZeroVector, FRotator(-42, 150, 0), SP)) { L->GetLightComponent()->SetMobility(EComponentMobility::Movable); L->GetLightComponent()->SetIntensity(7); Cast<UDirectionalLightComponent>(L->GetLightComponent())->SetAtmosphereSunLight(true); }
	{ AActor* A = W.SpawnActor<AActor>(SP); USkyAtmosphereComponent* C = NewObject<USkyAtmosphereComponent>(A); A->SetRootComponent(C); C->RegisterComponent(); }
	if (ASkyLight* L = W.SpawnActor<ASkyLight>(SP)) { L->GetLightComponent()->SetMobility(EComponentMobility::Movable); L->GetLightComponent()->SetRealTimeCaptureEnabled(true); L->GetLightComponent()->SetIntensity(1); L->GetLightComponent()->RecaptureSky(); }
	// ground: small tiles that follow the analytic height, two greys, fixed in the world so that sliding feet would show
	if (UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")))
	{
		AActor* A = W.SpawnActor<AActor>(SP); UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial")); UInstancedStaticMeshComponent* C[2]; const float G[2] = {0.16f, 0.24f}; A->SetRootComponent(NewObject<USceneComponent>(A)); A->GetRootComponent()->RegisterComponent();
		for (int32 k = 0; k < 2; ++k) { C[k] = NewObject<UInstancedStaticMeshComponent>(A); C[k]->SetStaticMesh(Plane); UMaterialInstanceDynamic* I = UMaterialInstanceDynamic::Create(M, A); I->SetVectorParameterValue(TEXT("Color"), FLinearColor(G[k], G[k], G[k] * 0.9f)); C[k]->SetMaterial(0, I); C[k]->SetMobility(EComponentMobility::Movable); C[k]->SetupAttachment(A->GetRootComponent()); C[k]->RegisterComponent(); }
		const double S = D->Ground->t == dino::TestGround::Flat ? 100 : 50; const dino::Json* E = J.Get("extent"); const double X0 = E ? E->a[0].n * 100 : -2500, X1 = E ? E->a[1].n * 100 : 9000, Y0 = E ? E->a[2].n * 100 : -2500, Y1 = E ? E->a[3].n * 100 : 2500; TArray<FTransform> I[2];
		for (double X = X0; X < X1; X += S) for (double Y = Y0; Y < Y1; Y += S) { const double x = X + S / 2, y = Y + S / 2; const dino::V3 n = D->Ground->Normal(x, y, S / 2); const double c = 1.0 / FMath::Max(0.3, n.z); I[(FMath::FloorToInt(x / 100) + FMath::FloorToInt(y / 100)) & 1].Add(FTransform(FQuat::FindBetweenNormals(FVector::UpVector, FVector(n.x, n.y, n.z)), FVector(x, y, D->Ground->Height(x, y)), FVector(S / 100 * (std::abs(n.x) > 0.01 ? c : 1) * 1.002, S / 100 * (std::abs(n.y) > 0.01 ? c : 1) * 1.002, 1))); }
		for (int32 k = 0; k < 2; ++k) C[k]->AddInstances(I[k], false);
	}
	// animals: one described at the top level, or a list "animals"
	const dino::Json* L = J.Get("animals"); const int32 NA = L ? int32(L->a.size()) : 1;
	for (int32 i = 0; i < NA; ++i)
	{
		const dino::Json& a = L ? L->a[i] : J; const FString Sp = DnStr(a, "species", TEXT("Triceratops")); EDinoSpecies E = EDinoSpecies::Triceratops; for (int32 k = 0; k < DinoNumAnimals; ++k) if (Sp.Equals(LexToString(EDinoSpecies(k)), ESearchCase::IgnoreCase)) E = EDinoSpecies(k);
		const dino::Json* St = a.Get("start"); const dino::V3 P0 = St ? St->Vec() : dino::V3(); const FVector P(P0.x * 100, P0.y * 100, D->Ground->Height(P0.x * 100, P0.y * 100)); FDinoAnimTestAnimal N; AActor* A = W.SpawnActor<AActor>(SP); A->SetRootComponent(NewObject<USceneComponent>(A, TEXT("Root"))); A->GetRootComponent()->SetMobility(EComponentMobility::Movable); A->GetRootComponent()->RegisterComponent(); A->SetActorLocation(P);
		USkeletalMeshComponent* M = NewObject<USkeletalMeshComponent>(A, TEXT("Body")); USkeletalMesh* SM = LoadObject<USkeletalMesh>(nullptr, *DnStr(a, "mesh")); if (!SM) { UE_LOG(LogDino, Error, TEXT("[AnimTest] no mesh %s"), *DnStr(a, "mesh")); FPlatformMisc::RequestExit(false); return; }
		M->SetSkeletalMeshAsset(SM); M->SetupAttachment(A->GetRootComponent()); M->RegisterComponent(); UDinoMotion* X = NewObject<UDinoMotion>(A); X->RegisterComponent(); if (!X->Setup(E, M, a.Get("scale", 1), int32(a.Get("seed", 1)))) { FPlatformMisc::RequestExit(false); return; }
		X->Teleport(P, P0.z); N.Actor = A; N.Motion = X; N.Mesh = M; N.Script.Load(a.Get("script")); if (i == 0) D->Center = P;
		D->Animals.Add(MoveTemp(N)); const int32 Me = D->Animals.Num() - 1; X->OnEvent.AddLambda([this, Me](UDinoMotion*, const FDinoMotionEvent& e) { if (D.IsValid()) D->Animals[Me].Log.AddEvent(D->T, int32(e.Type), e.Leg, TCHAR_TO_UTF8(*e.Name.ToString()), dino::V3(e.Location.X, e.Location.Y, e.Location.Z), e.Strength); });
	}
	D->Camera = W.SpawnActor<ACameraActor>(SP); D->Camera->GetCameraComponent()->SetFieldOfView(D->Fov); D->Camera->GetCameraComponent()->bConstrainAspectRatio = false;
	D->Camera->GetCameraComponent()->PostProcessSettings.bOverride_MotionBlurAmount = true; D->Camera->GetCameraComponent()->PostProcessSettings.MotionBlurAmount = 0; UE_LOG(LogDino, Display, TEXT("[AnimTest] %s, %d animals, %.1f s"), *F, NA, D->End);
}

void UDinoAnimTest::Tick(float Dt)
{
	Super::Tick(Dt); if (D.IsValid() && D->bOver && ++D->Warm > 1000012) { D->Warm = -1000000000; FPlatformMisc::RequestExit(false); }
	if (!D.IsValid() || !D->Camera.IsValid() || D->bOver || D->Animals.Num() == 0) return; UWorld* W = GetWorld();
	if (APlayerController* PC = W->GetFirstPlayerController()) if (PC->GetViewTarget() != D->Camera.Get()) PC->SetViewTarget(D->Camera.Get());
	const int32 WarmN = D->Every > 0 ? 40 : 3;
	// this runs after all actors have ticked: the pose of this frame is ready once the parallel evaluation has ended
	for (FDinoAnimTestAnimal& A : D->Animals)
	{
		if (!A.Motion.IsValid()) return; dino::Animal& An = *A.Motion->State->A; USkeletalMeshComponent* M = A.Mesh.Get();
		if (D->Warm >= WarmN)
		{
			if (A.Bones.Num() == 0) { const auto& R = An.rig->bones; for (auto& b : R) A.Bones.Add(M->GetBoneIndex(FName(UTF8_TO_TCHAR(b.name.c_str())))); }
			TArray<float> X; X.Reserve(A.Bones.Num() * 12); for (int32 B : A.Bones) { const FMatrix Q = (B >= 0 ? M->GetBoneTransform(B) : FTransform::Identity).ToMatrixWithScale(); for (int32 r = 0; r < 3; ++r) { for (int32 c = 0; c < 3; ++c) X.Add(float(Q.M[c][r])); X.Add(float(Q.M[3][r])); } }
			A.Log.Frame(An, D->T, X.GetData(), false); D->Us += A.Motion->State->CostUs; D->UsMax = FMath::Max(D->UsMax, A.Motion->State->CostUs); ++D->N;
		}
		A.Script.Step(D->Warm >= WarmN ? D->T + Dt : -1, An);
	}
	const FDinoAnimTestAnimal& A0 = D->Animals[0]; const dino::Animal& An = *A0.Motion->State->A; const FVector Root = A0.Actor->GetActorLocation(); const double Yaw = A0.Actor->GetActorRotation().Yaw;
	const double Len = An.H * 4.2; D->Center = FMath::Lerp(Root + FRotator(0, Yaw, 0).RotateVector(FVector(An.H * 0.25, 0, 0)) + FVector(0, 0, An.H * 0.62), D->Center, D->Warm < WarmN ? 0.0 : FMath::Exp(-Dt / 0.25));
	double Az = -90, El = 4; const FString& V = D->View; if (V == TEXT("right")) Az = 90; else if (V == TEXT("front")) Az = 0; else if (V == TEXT("back")) Az = 180; else if (V == TEXT("q")) { Az = -40; El = 12; } else if (V == TEXT("q2")) { Az = 40; El = 12; } else if (V == TEXT("qb")) { Az = -145; El = 14; } else if (V == TEXT("top")) { Az = 180; El = 80; }
	const FVector Dir = FRotator(El, Yaw + Az, 0).Vector(); const double Dist = Len / D->Zoom / (2 * FMath::Tan(FMath::DegreesToRadians(D->Fov * 0.5))); const FVector Cam = D->Center + Dir * Dist; D->Camera->SetActorLocationAndRotation(Cam, (-Dir).Rotation());
	if (D->Warm < WarmN) { ++D->Warm; return; }
	if (D->Every > 0 && D->T >= FMath::Max(D->Next, D->From) && D->T <= D->To) { D->Next = FMath::Max(D->Next, D->From) + D->Every; FScreenshotRequest::RequestScreenshot(FString::Printf(TEXT("%s/%04d_%07.3f.png"), *D->Dir, D->Shot++, D->T), false, false); }
	D->T += Dt;
	if (D->T >= D->End)
	{
		D->bOver = true; const FString Out = DnStr(D->J, "out");
		for (int32 i = 0; i < D->Animals.Num() && !Out.IsEmpty(); ++i)
		{
			FDinoAnimTestAnimal& A = D->Animals[i]; const std::string H = A.Log.Header(*A.Motion->State->A, D->J.Get("dt", 1.0 / 60), D->Us / FMath::Max(1, D->N), D->UsMax); TArray<uint8> B; const uint32 HL = uint32(H.size()); B.Append(reinterpret_cast<const uint8*>(&HL), 4); B.Append(reinterpret_cast<const uint8*>(H.data()), HL); B.Append(reinterpret_cast<const uint8*>(A.Log.out.data()), int32(A.Log.out.size() * 4)); FFileHelper::SaveArrayToFile(B, *(i ? Out + FString::Printf(TEXT(".%d"), i) : Out));
		}
		UE_LOG(LogDino, Display, TEXT("[AnimTest] done, %d pictures, %.1f us per animal and frame on the worker"), D->Shot, D->Us / FMath::Max(1, D->N)); D->Warm = 1000000;
	}
}
