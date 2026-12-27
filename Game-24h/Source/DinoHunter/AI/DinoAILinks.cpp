// The only file that knows the other areas: terrain, nature, hunter, the actor of an animal. Everything is optional, so the AI also
// compiles and runs alone (the fast simulation does).
#include "AI/DinoAILinks.h"
#include "AI/DinoEcosystem.h"
#include "Capture/DinoEvents.h"

#include "DinoHunterModule.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Sound/DinoSound.h"

#if __has_include("World/WorldMap.h")
#include "World/WorldMap.h"
#define DINO_HAS_WORLD 1
#else
#define DINO_HAS_WORLD 0
#endif
#if __has_include("Nature/NatureSubsystem.h")
#include "Nature/NatureSubsystem.h"
#define DINO_HAS_NATURE 1
#else
#define DINO_HAS_NATURE 0
#endif
#if __has_include("Dino/Anim/DinoMotion.h")
#include "Dino/Anim/DinoMotion.h"
#endif
#if __has_include("Foliage/DinoForest.h")
#include "Foliage/DinoForest.h"
#define DINO_HAS_FOREST 1
#else
#define DINO_HAS_FOREST 0
#endif
#if __has_include("Hunter/HunterPawn.h")
#include "Hunter/HunterPawn.h"
#define DINO_HAS_HUNTER 1
#else
#define DINO_HAS_HUNTER 0
#endif
#if __has_include("Dino/DinoCondition.h")
#define DINO_HAS_BODY 1
#else
#define DINO_HAS_BODY 0
#endif

bool UDinoEcosystem::FillFromWorld()
{
#if DINO_HAS_WORLD
	const UWorldMapSubsystem* W = UWorldMapSubsystem::Get(); if (!W || !W->IsLoaded()) return false;
	static const EDinoZone Zn[] = { EDinoZone::OldForest, EDinoZone::YoungForest, EDinoZone::Aspen, EDinoZone::Willow, EDinoZone::Meadow, EDinoZone::Gravel, EDinoZone::Rock, EDinoZone::Marsh, EDinoZone::Camp, EDinoZone::Meadow };
	Map.Fill([W](int32, int32, const FVector2D& P, FDinoGround& G)
	{
		const FWorldWater Wa = W->WaterAt(P); G.Z = W->HeightAt(P); G.Depth = Wa.bWater ? Wa.Depth : 0.f; G.Flow = float(Wa.Flow.Size()) * 0.01f; G.Slope = W->SlopeAt(P); G.Canopy = W->CanopyAt(P); G.Trail = W->TrailDistance(P) * 0.01f;
		G.Zone = Zn[FMath::Clamp(int32(W->ZoneAt(P)), 0, 9)]; G.bSolid = G.Slope > 48.f;
	});
	return true;
#else
	return false;
#endif
}

void UDinoEcosystem::LinkForest()
{
#if DINO_HAS_FOREST
	const TWeakObjectPtr<ADinoForest> F = ADinoForest::Get(this); if (!F.IsValid() || !F->IsLoaded()) return;
	Map.TrunkProvider = [F](const FVector2D& P, double R, TArray<FDinoAITrunk>& Out) { if (!F.IsValid()) return; static thread_local TArray<FDinoTrunk> T; T.Reset(); F->TrunksInRadius(FVector(P, 0), float(R), T, 5.f); for (const FDinoTrunk& K : T) { const FVector2D A(K.Base), D = FVector2D(K.Top) - A; const double L2 = D.SizeSquared(), S = L2 > 40000.0 ? FMath::Clamp(FVector2D::DotProduct(P - A, D) / L2, 0.0, 1.0) : 0.0; Out.Add({ A + D * S, K.Radius, L2 > 40000.0 && FMath::Abs(K.Top.Z - K.Base.Z) < FMath::Sqrt(L2) * 0.6 }); } };
	Map.Screened = [F](const FVector& A, const FVector& B) {
		FDinoTrunk T;
		return F.IsValid() && F->FirstTrunkHit(A, B, T, 6.f);
	};
	Map.CoverProvider = [F](const FVector& A, const FVector& B) { return F.IsValid() ? F->CoverAlong(A, B) : 0.f; };
#endif
}

void UDinoEcosystem::ShowSolid(AActor* A)
{
#if DINO_HAS_FOREST
	if (ADinoForest* F = ADinoForest::Get(this)) F->RegisterMover(A);
#endif
}

void UDinoEcosystem::ReadNature(FDinoSky& S)
{
#if DINO_HAS_NATURE
	if (const UNatureSubsystem* N = GetWorld()->GetSubsystem<UNatureSubsystem>())
	{
		S.GameHours = N->GetGameHours(); S.Hour = N->GetHour(); S.TimeScale = N->GetTimeScale(); S.Light = N->GetLightLevel(); S.Visibility = N->GetVisibility(); S.Rain = N->GetLook().Rain; S.Temp = N->GetTemperature();
		S.Season = N->GetSeason(); S.Snow = N->GetSurface().SnowCover; S.Wind = FVector2D(N->GetWind());
	}
#endif
}

bool UDinoEcosystem::ReadHunter(FDinoManView& M)
{
	const APlayerController* C = GetWorld()->GetFirstPlayerController(); const APawn* P = C ? C->GetPawn() : nullptr; if (!P) return false;
	FVector E; FRotator Rt; C->GetPlayerViewPoint(E, Rt); M.bThere = true; M.Actor = const_cast<APawn*>(P); M.Eye = E; M.Look = FVector2D(Rt.Vector()); M.Vel = FVector2D(P->GetVelocity()) * 0.01;
	const FVector2D Q(P->GetActorLocation()); M.Feet = FVector(Q, Map.HeightAt(Q)); M.Height = FMath::Clamp(float(E.Z - M.Feet.Z) * 0.01f + 0.12f, 0.35f, 1.9f);
#if DINO_HAS_HUNTER
	if (const ADinoHunterPawn* H = Cast<ADinoHunterPawn>(P))
	{
		// The camera may be high above a herd or following an unrelated
		// animal. Only the hunter can be seen, smelled or faced at the start.
		M.Eye = H->EyeLocation();
		M.Look = FVector2D(H->AimDirection());
		M.Height = H->Stance() == EHunterStance::Stand ? 1.75f : H->Stance() == EHunterStance::Crouch ? 1.15f : 0.45f;
		M.bAlive = !H->IsDead();
		M.bAiming = H->IsAiming();
	}
#endif
	return true;
}

FDinoIndividual DinoAILinks::MakeIndividual(EDinoSpecies S, int32 Id, bool bCalf, FRandomStream& R)
{
#if DINO_HAS_BODY
	return DinoIndividuals::Make(S, Id, bCalf ? EDinoAgeClass::Calf : EDinoAgeClass::Independent);
#else
	return DinoAI::Invent(S, Id, bCalf, R);
#endif
}

#if DINO_HAS_BODY
/** Drives an ADinosaur. */
class FDinoActorBody : public IDinoBody
{
public:
	TWeakObjectPtr<ADinosaur> A; const FDinoMindParams* P = nullptr; float Left = 0.f; FName Name;
	static FName AnimName(EDinoAct Act, const FDinoIndividual& W);
	virtual void Drive(const FDinoWish& W, float Dt) override
	{
		ADinosaur* D = A.Get(); if (!D) return;
		if (Left > 0 && (Left -= Dt) <= 0) Current = EDinoAct::None;
		FDinoCommand& C = D->Command; const bool bDown = Current == EDinoAct::Lie || Current == EDinoAct::Sleep || Current == EDinoAct::GetUp || Current == EDinoAct::Stumble || Current == EDinoAct::Wallow;
		if (C.Alarm != W.Alarm && (C.Alarm >= EDinoAlarm::Alarmed || W.Alarm >= EDinoAlarm::Alarmed))
		{
			static const TCHAR* Levels[] = { TEXT("calm"), TEXT("attentive"), TEXT("alarmed"), TEXT("flight"), TEXT("attack") };
			FDinoEvents::Add(TEXT("alarm"), D, D->GetActorLocation(),
				FString::Printf(TEXT("{\"id\":%d,\"from\":\"%s\",\"to\":\"%s\"}"), D->Who.Id, Levels[int32(C.Alarm)], Levels[int32(W.Alarm)]));
		}
		C.Velocity = bDown ? FVector::ZeroVector : FVector(W.Vel.X, W.Vel.Y, 0) * 100.0; C.bFace = W.bFace && !bDown; C.FaceYaw = W.FaceYaw; C.Urgency = W.Urgency; C.bGaze = W.bGaze; C.GazePoint = W.Gaze; C.Alert = W.Alert; C.Crouch = W.Crouch; C.EyesClosed = W.EyesClosed; C.Alarm = W.Alarm;
		Read();
	}
	void Read() { if (ADinosaur* D = A.Get()) { Pos = D->GetActorLocation(); Yaw = D->GetActorRotation().Yaw; Vel = FVector2D(D->CurrentVelocity) * 0.01; } }
	virtual void Act(EDinoAct K, const FDinoActArgs& Q) override
	{
		ADinosaur* D = A.Get(); if (!D) return;
		if (!Name.IsNone() && Loops(Current)) D->StopAction(Name);
		Current = K; Left = Q.Seconds > 0 ? Q.Seconds : ActSeconds(K); Name = AnimName(K, D->Who); if (Name.IsNone()) return;
		FDinoActionParams X; X.bHasTarget = Q.bTarget; X.Target = Q.Target; X.Strength = Q.Strength; X.Side = Q.Side; X.Time = Loops(K) ? (Q.Seconds > 0 ? Q.Seconds : ActSeconds(K)) : 0.f;
		const bool bStarted = D->PlayAction(Name, X);
		if (bStarted && K == EDinoAct::FlankButt)
			FDinoEvents::Add(TEXT("flank_butt"), D, D->GetActorLocation(),
				FString::Printf(TEXT("{\"id\":%d,\"side\":%d,\"power\":%.3f}"), D->Who.Id, Q.Side, Q.Strength));
	}
	virtual void Stop() override { if (ADinosaur* D = A.Get()) if (!Name.IsNone()) D->StopAction(Name); Current = EDinoAct::None; Left = 0; Name = NAME_None; }
	virtual FVector Eye() const override { const ADinosaur* D = A.Get(); return D ? D->EyeLocation() : Pos; }
	virtual float BloodLoss() const override { const ADinosaur* D = A.Get(); return D ? FMath::Clamp(D->BloodLoss() / 0.45f, 0.f, 1.f) : 0.f; }
	virtual float SpeedFactor() const override { const ADinosaur* D = A.Get(); return D ? D->Condition().Speed : 1.f; }
	virtual float WantsToLie() const override { const ADinosaur* D = A.Get(); return D && (D->Condition().bWantsToLie || D->Condition().bCannotRise) ? 1.f : 0.f; }
	virtual ADinosaur* Actor() const override { return A.Get(); }
};
FName FDinoActorBody::AnimName(EDinoAct Act, const FDinoIndividual& W)
{
	if (Act == EDinoAct::Crouch && W.Species == EDinoSpecies::Ankylosaurus) return TEXT("hunker");
	if (Act == EDinoAct::AlarmCall && W.Species == EDinoSpecies::Parasaurolophus && W.Age > 0.7f) return TEXT("trumpet");
	return Act == EDinoAct::None ? FName() : FName(IDinoBody::ActName(Act));
}
TUniquePtr<IDinoBody> DinoAILinks::ActorBody(ADinosaur* D, const FDinoMindParams& P) { TUniquePtr<FDinoActorBody> B = MakeUnique<FDinoActorBody>(); B->A = D; B->P = &P; B->Read(); return B; }
void DinoAILinks::Voice(ADinosaur* D, FName Name, float Db, bool bAlarm) { D->Call(Name, Db, bAlarm); }
void DinoAILinks::Eat(ADinosaur* D, float Kg) { D->EatFrom(Kg); }
void DinoAILinks::Attack(ADinosaur* D, FName Weapon, AActor* Victim) { if (!D->IsAttacking()) D->BeginAttack(Weapon, Victim); }
void DinoAILinks::EndAttack(ADinosaur* D) { if (D->IsAttacking()) D->EndAttack(); }
void DinoAILinks::BindHit(ADinosaur* D, TFunction<void(AActor*, float)> Fn) { D->OnAttackHit.AddLambda([Fn](ADinosaur*, AActor* V, const FVector&, float S, const FVector&) { Fn(V, S); }); }
#else
TUniquePtr<IDinoBody> DinoAILinks::ActorBody(ADinosaur*, const FDinoMindParams&) { return nullptr; }
void DinoAILinks::Voice(ADinosaur*, FName, float, bool) {}
void DinoAILinks::Eat(ADinosaur*, float) {}
void DinoAILinks::Attack(ADinosaur*, FName, AActor*) {}
void DinoAILinks::EndAttack(ADinosaur*) {}
void DinoAILinks::BindHit(ADinosaur*, TFunction<void(AActor*, float)>) {}
#endif

void DinoAILinks::Place(AActor* A, const FVector& P, float Yaw)
{
	A->SetActorLocationAndRotation(P, FRotator(0, Yaw, 0), false, nullptr, ETeleportType::TeleportPhysics);
#if __has_include("Dino/Anim/DinoMotion.h")
	if (UDinoMotion* M = A->FindComponentByClass<UDinoMotion>()) M->Teleport(P, Yaw);
#endif
}
void DinoAILinks::Tell(const FDinoMind& M, const TCHAR* Type, const FString& Text, float ManM)
{
	static const TCHAR* Kinds[] = { TEXT("warn"), TEXT("charge"), TEXT("rush"), TEXT("eat"), TEXT("shadow"), TEXT("stared"), TEXT("outcome"), TEXT("track"), TEXT("slip"), TEXT("flee"), TEXT("bite"), TEXT("pass") };
	const bool bTask = FCString::Stricmp(Type, TEXT("task")) == 0; bool bKeep = bTask && M.P->Hunts > 0; for (const TCHAR* K : Kinds) bKeep |= FCString::Stricmp(Type, K) == 0;
	if (!bKeep || (ManM > 260.f && M.P->Hunts <= 0) || ManM > 900.f) return;
	FDinoEvents::Add(*FString::Printf(TEXT("mind_%s"), Type), M.Body->Actor(), M.Body->Pos, FString::Printf(TEXT("{\"id\":%d,\"what\":\"%s\",\"man_m\":%.0f}"), M.Who.Id, *Text.Replace(TEXT("\""), TEXT("'")), ManM));
}
void DinoAILinks::Hush(const UObject* Ctx, const FVector& P, float RadiusCm, float Amount, float Seconds) { if (UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(Ctx)) S->Hush(P, RadiusCm, Amount, Seconds); }
