#include "Dino/Anim/DinoMotion.h"
#include "Dino/Anim/DinoAnimInstance.h"
#include "Dino/Anim/DinoSolver.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "DinoHunterModule.h"

namespace
{
	struct FDnPlaneGround : dino::Ground { double Z = 0; virtual double Height(double, double) const override { return Z; } };
	/** Parsed once per species, shared by all animals. */
	struct FDnSpeciesData { dino::Rig Rig; dino::Json RigJson, Motion; };
	TMap<FString, TSharedPtr<FDnSpeciesData>> GDnSpecies; TSharedPtr<dino::Json> GDnActions; TMap<TWeakObjectPtr<const UWorld>, TSharedPtr<const dino::Ground>> GDnGrounds;

	bool DnLoadJson(const FString& File, dino::Json& J)
	{
		FString T; if (!FFileHelper::LoadFileToString(T, *File)) { UE_LOG(LogDino, Error, TEXT("[Motion] cannot read %s"), *File); return false; }
		std::string Err; if (!dino::Json::Parse(std::string(TCHAR_TO_UTF8(*T)), J, &Err)) { UE_LOG(LogDino, Error, TEXT("[Motion] %s: %s"), *File, UTF8_TO_TCHAR(Err.c_str())); return false; } return true;
	}
	TSharedPtr<FDnSpeciesData> DnGetSpecies(EDinoSpecies S, const FString& Variant)
	{
		const FString Key = LexToString(S) + Variant; if (TSharedPtr<FDnSpeciesData>* F = GDnSpecies.Find(Key)) return *F;
		TSharedPtr<FDnSpeciesData> D = MakeShared<FDnSpeciesData>(); FString RigFile = UDinoMotion::DataFile(S, *(Variant + TEXT("_rig.json"))); if (!FPaths::FileExists(RigFile)) RigFile = UDinoMotion::DataFile(S, TEXT("_rig.json"));
		if (!DnLoadJson(RigFile, D->RigJson) || !DnLoadJson(UDinoMotion::DataFile(S, TEXT("_motion.json")), D->Motion) || !D->Rig.Load(D->RigJson)) return nullptr;
		if (!GDnActions.IsValid()) { TSharedPtr<dino::Json> A = MakeShared<dino::Json>(); if (!DnLoadJson(FPaths::ProjectContentDir() / TEXT("Data/dinos/actions_common.json"), *A)) return nullptr; GDnActions = A; }
		GDnSpecies.Add(Key, D); return D;
	}
	inline dino::V3 DnV(const FVector& P) { return dino::V3(P.X, P.Y, P.Z); }
	inline FVector DnU(const dino::V3& P) { return FVector(P.x, P.y, P.z); }
}

FDinoMotionState::FDinoMotionState() {}
FDinoMotionState::~FDinoMotionState() {}

FString UDinoMotion::DataFile(EDinoSpecies S, const TCHAR* Suffix) { return FPaths::ProjectContentDir() / TEXT("Data/dinos") / FString(LexToString(S)).ToLower() + Suffix; }

UDinoMotion::UDinoMotion() { PrimaryComponentTick.bCanEverTick = true; PrimaryComponentTick.TickGroup = TG_PrePhysics; }

void UDinoMotion::SetWorldGround(const UWorld* World, TSharedPtr<const dino::Ground> G) { for (auto It = GDnGrounds.CreateIterator(); It; ++It) if (!It.Key().IsValid()) It.RemoveCurrent(); GDnGrounds.Add(World, G); }
void UDinoMotion::SetGround(TSharedPtr<const dino::Ground> G) { if (State.IsValid()) { Finish(); State->Ground = G; } }

bool UDinoMotion::Setup(EDinoSpecies Species, USkeletalMeshComponent* InMesh, float Size, int32 Seed, const TCHAR* Variant)
{
	const TSharedPtr<FDnSpeciesData> D = DnGetSpecies(Species, Variant); if (!D.IsValid() || !InMesh) return false;
	Finish(); TSharedPtr<FDinoMotionState> S = MakeShared<FDinoMotionState>(); S->A = MakeUnique<dino::Animal>(); std::string Err;
	if (!S->A->Init(D->Rig, D->Motion, *GDnActions, D->RigJson.Get("hull"), Size, FMath::Max(1, Seed), &Err)) { UE_LOG(LogDino, Error, TEXT("[Motion] %s: %s"), LexToString(Species), UTF8_TO_TCHAR(Err.c_str())); return false; }
	if (TSharedPtr<const dino::Ground>* G = GDnGrounds.Find(GetWorld())) S->Ground = *G; else { TSharedPtr<FDnPlaneGround> P = MakeShared<FDnPlaneGround>(); P->Z = GetOwner() ? GetOwner()->GetActorLocation().Z : 0; S->Ground = P; }
	Mesh = InMesh; State = S;
	if (const USkeletalMesh* K = Mesh->GetSkeletalMeshAsset())
	{
		// A cooked mesh has case-insensitive FNames. The first loaded package
		// sets the spelling (e.g. "Head"). A string lookup would silently
		// break the chain and transform the jaw and eyes a second time.
		TMap<FName,int32> RigIndex;
		for (int32 Index = 0; Index < int32(D->Rig.bones.size()); ++Index)
			RigIndex.Add(FName(UTF8_TO_TCHAR(D->Rig.bones[Index].name.c_str())), Index);
		const FReferenceSkeleton& R = K->GetRefSkeleton(); const int32 N = R.GetRawBoneNum(); TArray<FTransform> C; C.SetNum(N); S->BoneToRig.SetNum(N); S->RefRot.SetNum(N); double Worst = 0; int32 Missing = 0;
		for (int32 i = 0; i < N; ++i)
		{
			const int32 P = R.GetParentIndex(i); C[i] = P >= 0 ? R.GetRawRefBonePose()[i] * C[P] : R.GetRawRefBonePose()[i]; 
			const int32* Found = RigIndex.Find(R.GetBoneName(i));
			S->BoneToRig[i] = Found ? *Found : INDEX_NONE;
			S->RefRot[i] = C[i].GetRotation();
			if (S->BoneToRig[i] < 0)
			{
				++Missing;
				UE_LOG(LogDino, Warning, TEXT("[Motion] %s unmapped bone %s"), LexToString(Species), *R.GetBoneName(i).ToString());
			} else Worst = FMath::Max(Worst, FVector::Dist(C[i].GetLocation(), DnU(D->Rig.bones[S->BoneToRig[i]].p)));
		}
		if (Worst > 1.5 || Missing) UE_LOG(LogDino, Warning, TEXT("[Motion] %s: the mesh and Content/Data/dinos/*_rig.json differ (%.1f cm, %d unknown bones). Run Scripts/dinoanim/measure.py"), LexToString(Species), Worst, Missing);
	}
	Mesh->SetRelativeScale3D(FVector(Size)); Mesh->SetAnimationMode(EAnimationMode::AnimationBlueprint); Mesh->SetAnimInstanceClass(UDinoAnimInstance::StaticClass());
	if (UDinoAnimInstance* I = Cast<UDinoAnimInstance>(Mesh->GetAnimInstance())) I->State = State; else { UE_LOG(LogDino, Error, TEXT("[Motion] no animation instance")); return false; }
	Mesh->AddTickPrerequisiteComponent(this); Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones; Mesh->bEnableUpdateRateOptimizations = true; Mesh->SetBoundsScale(1.25f);
	if (AActor* O = GetOwner()) Teleport(O->GetActorLocation(), O->GetActorRotation().Yaw);
	return true;
}

/** The worker of the last frame must be done before the game thread touches the animal. */
void UDinoMotion::Finish() { if (Mesh && Mesh->IsRunningParallelEvaluation()) Mesh->HandleExistingParallelEvaluationTask(true, true); }

void UDinoMotion::Teleport(const FVector& P, float Yaw)
{
	if (!IsReady()) return; Finish(); State->A->Teleport(DnV(P), FMath::DegreesToRadians(Yaw), *State->Ground); State->PendingDt = 1e-3;
	if (AActor* O = GetOwner()) O->SetActorLocationAndRotation(DnU(State->A->root.pos), FRotator(0, Yaw, 0), false, nullptr, ETeleportType::TeleportPhysics);
}

void UDinoMotion::TrackInjured()
{
	if (bTrackingInjury || !IsReady() || !Mesh) return;
	bTrackingInjury = true;
	// At a distance the pose normally sleeps out of view. Once hit even the
	// far side of the ridge must yield continuous tracks at the correct time.
	Mesh->bEnableUpdateRateOptimizations = false;
	Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
}
void UDinoMotion::UpdateLod()
{
	int32 L = ForceLod; if (L < 0) { double D = 0; if (const UWorld* W = GetWorld()) if (const APlayerController* PC = W->GetFirstPlayerController()) if (PC->PlayerCameraManager) { const double Fov = FMath::Max(2.0, double(PC->PlayerCameraManager->GetFOVAngle())); D = FVector::Dist(PC->PlayerCameraManager->GetCameraLocation(), GetOwner()->GetActorLocation()) * FMath::Tan(FMath::DegreesToRadians(Fov * 0.5)) / State->A->H * 200; } L = D < 9000 ? 0 : D < 25000 ? 1 : 2; }
	State->A->ctl.lod = L; const auto O = L == 0 || bTrackingInjury || State->A->Dead() ? EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones : EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered; if (Mesh->VisibilityBasedAnimTickOption != O) Mesh->VisibilityBasedAnimTickOption = O;
}

void UDinoMotion::TickComponent(float Dt, ELevelTick Type, FActorComponentTickFunction* Fn)
{
	Super::TickComponent(Dt, Type, Fn); if (!IsReady() || !Mesh || Dt <= 0) return; Finish(); dino::Animal& A = *State->A;
	if (A.events.size())
	{
		std::vector<dino::Event> E; E.swap(A.events);
		for (const dino::Event& e : E) { FDinoMotionEvent M; M.Type = EDinoMotionEvent(int32(e.type)); M.Leg = e.leg; M.Location = DnU(e.pos); M.Yaw = FMath::RadiansToDegrees(e.yaw); M.Strength = e.strength; M.WaterDepth = e.depth; M.Name = e.name.empty() ? NAME_None : FName(UTF8_TO_TCHAR(e.name.c_str())); OnEvent.Broadcast(this, M); }
	}
	if ((LodTimer -= Dt) <= 0) { LodTimer = 0.25f; UpdateLod(); }
	if (A.Settled()) return;
	A.Move(Dt, *State->Ground); State->PendingDt = FMath::Min(State->PendingDt + Dt, 0.5);
	if (AActor* O = GetOwner()) O->SetActorLocationAndRotation(DnU(A.root.pos), FRotator(0, FMath::RadiansToDegrees(A.root.yaw), 0));
}

#define DN_READY(R) if (!IsReady()) return R; dino::Animal& A = *State->A;
void UDinoMotion::SetMove(const FVector& W, float Urgency) { DN_READY() A.ctl.vel = DnV(W); A.ctl.urgency = Urgency; }
void UDinoMotion::SetSpeed(float S) { DN_READY() const double L = dino::Len2D(A.ctl.vel); const dino::V3 D = L > 1 ? A.ctl.vel / L : dino::V3(FMath::Cos(A.root.yaw), FMath::Sin(A.root.yaw), 0); A.ctl.vel = D * FMath::Max(S, 0.01f); }
void UDinoMotion::SetFacing(float Y) { DN_READY() A.ctl.face = true; A.ctl.faceYaw = FMath::DegreesToRadians(Y); }
void UDinoMotion::ClearFacing() { DN_READY() A.ctl.face = false; }
float UDinoMotion::WalkSpeed() const { DN_READY(0) return A.P.v_walk * 100; }
float UDinoMotion::RunSpeed() const { DN_READY(0) return A.P.v_run * 100; }
float UDinoMotion::MaxSpeed() const { DN_READY(0) return A.P.v_max * 100; }
float UDinoMotion::TurnRadius(float S) const { DN_READY(0) const double W = FMath::Min(A.P.turn0 * dino::kD2R, A.P.lat_acc * 100 / FMath::Max(1.0, double(S))); return S / W; }
float UDinoMotion::BrakeDistance(float S) const { DN_READY(0) return double(S) * S / (2 * A.P.brake * 100 * 0.85) + S * A.P.jerk; }
void UDinoMotion::SetGaze(const FVector& P, float W) { DN_READY() A.ctl.gaze = true; A.ctl.gazePoint = DnV(P); A.ctl.gazeWeight = W; }
void UDinoMotion::ClearGaze() { DN_READY() A.ctl.gaze = false; }
void UDinoMotion::SetAlert(float X) { DN_READY() A.ctl.alert = X; }
void UDinoMotion::SetCrouch(float X) { DN_READY() A.ctl.crouch = X; }
void UDinoMotion::SetEffort(float X) { DN_READY() A.ctl.effort = X; }
void UDinoMotion::SetEyesClosed(float X) { DN_READY() A.ctl.eyesClosed = X; }
void UDinoMotion::SetLimp(int32 L, float X) { DN_READY() if (L >= 0 && L < 4) A.ctl.limp[L] = X; }
bool UDinoMotion::PlayAction(FName N, const FDinoActionParams& P)
{
	DN_READY(false) Finish(); dino::ActionParams Q; Q.hasTarget = P.bHasTarget; Q.target = DnV(P.Target); Q.strength = P.Strength; Q.speed = P.Speed; Q.time = P.Time; Q.side = P.Side; const bool bOk = A.PlayAction(TCHAR_TO_UTF8(*N.ToString()), Q) != 0;
	if (!bOk && !A.Dead()) UE_LOG(LogDino, Warning, TEXT("[Motion] no action '%s' for this species"), *N.ToString()); return bOk;
}
void UDinoMotion::StopAction(FName N) { DN_READY() Finish(); A.StopAction(N.IsNone() ? std::string() : std::string(TCHAR_TO_UTF8(*N.ToString()))); }
void UDinoMotion::SetActionTarget(FName N, const FVector& P) { DN_READY() Finish(); A.SetActionTarget(TCHAR_TO_UTF8(*N.ToString()), DnV(P)); }
bool UDinoMotion::IsPlaying(FName N) const { DN_READY(false) return A.Playing(N.IsNone() ? std::string() : std::string(TCHAR_TO_UTF8(*N.ToString()))); }
bool UDinoMotion::HasAction(FName N) const { DN_READY(false) return A.HasAction(TCHAR_TO_UTF8(*N.ToString())); }
void UDinoMotion::Hit(const FVector& D, float S, const FVector* W) { DN_READY() Finish(); const dino::V3 P = W ? DnV(*W) : dino::V3(); A.Hit(DnV(D), S, W ? &P : nullptr); }
void UDinoMotion::Die(const FVector& D, bool bSink, int32 Side) { DN_READY() Finish(); A.Die(DnV(D), bSink ? dino::Animal::DeathMode::Sink : dino::Animal::DeathMode::Collapse, Side); UpdateLod(); }
bool UDinoMotion::IsDead() const { DN_READY(false) return A.Dead(); }
bool UDinoMotion::IsSettled() const { DN_READY(false) return A.Settled(); }
FVector UDinoMotion::GetVelocity() const { DN_READY(FVector::ZeroVector) return DnU(A.root.vel); }
float UDinoMotion::GetSpeed() const { DN_READY(0) return A.root.speed; }
float UDinoMotion::GetEffort() const { DN_READY(0) return A.effort; }
FVector UDinoMotion::MouthLocation() const { DN_READY(FVector::ZeroVector) return DnU(A.mouthWorld); }
FVector UDinoMotion::HeadLocation() const { DN_READY(FVector::ZeroVector) return DnU(A.headWorld); }
bool UDinoMotion::IsFootDown(int32 L) const { DN_READY(false) return L >= 0 && L < A.nLegs && A.legs[L].st == dino::Leg::Stance; }
FVector UDinoMotion::FootLocation(int32 L) const { DN_READY(FVector::ZeroVector) return L >= 0 && L < A.nLegs ? DnU(A.ToWorld(A.legs[L].ballJ)) : FVector::ZeroVector; }
int32 UDinoMotion::NumLegs() const { DN_READY(0) return A.nLegs; }
const dino::Params* UDinoMotion::GetParams() const { return IsReady() ? &State->A->P : nullptr; }
const dino::Animal* UDinoMotion::GetAnimal() const { return IsReady() ? State->A.Get() : nullptr; }
#undef DN_READY
