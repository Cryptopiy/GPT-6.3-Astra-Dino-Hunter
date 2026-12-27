#include "Dino/DinoMotor.h"
#include "Dino/DinoBodyModel.h"
#include "Dino/DinoWorld.h"
#if DINO_HAS_MOTION
#include "Dino/Anim/DinoSolver.h"
#endif
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"

/** Slides over the ground with mass, plants its feet by distance. For tests and for a build without the animation. */
class FDinoStandinMotor : public FDinoMotor
{
	float Speed = 0.f, Yaw = 0.f, Way = 0.f, Roll = 0.f, Fall = 0.f; int32 Next = 0; bool bInit = false, bDead = false, bDown = false; FName Act; float ActT = 0.f;
public:
	virtual void Tick(ADinosaur& D, float Dt) override
	{
		if (!bInit) { bInit = true; Yaw = D.GetActorRotation().Yaw; }
		const FDinoCondition& C = D.Condition(); const FDinoCommand& Cmd = D.Command; FVector P = D.GetActorLocation();
		if (bDead)
		{
			Speed = FMath::FInterpConstantTo(Speed, 0.f, Dt, 900.f); Fall = FMath::Min(1.f, Fall + Dt / 0.9f); Roll = 82.f * Fall * Fall;
			if (Fall >= 1.f && !bDown) { bDown = true; Fell(D, P, 1.f); }
		}
		else
		{
			const float Top = D.TopSpeed() * C.Speed, Want = FMath::Min(float(Cmd.Velocity.Size2D()), Top);
			const float WantYaw = Want > 5.f && !Cmd.bFace ? float(Cmd.Velocity.Rotation().Yaw) : Cmd.bFace ? Cmd.FaceYaw : Yaw;
			const float Rate = FMath::Lerp(90.f, 35.f, FMath::Min(1.f, Speed / FMath::Max(1.f, D.TopSpeed())));
			Yaw = FMath::FixedTurn(Yaw, WantYaw, Rate * Dt);
			Speed = FMath::FInterpConstantTo(Speed, Want, Dt, D.TopSpeed() * 0.5f);
		}
		const FVector Fwd = FRotator(0, Yaw, 0).Vector(); D.CurrentVelocity = Fwd * Speed; P += D.CurrentVelocity * Dt;
		const FDinoGround G = DinoWorld::GroundAt(D.GetWorld(), P, &D); if (G.bValid) P.Z = G.Z;
		D.SetActorLocationAndRotation(P, FRotator(0, Yaw, Roll));
		Way += Speed * Dt;
		const FDinoBodyModel* M = D.Model(); const float Stride = (M ? M->HipM : 1.f) * 100.f * D.Who.Size * FMath::Lerp(0.55f, 1.1f, FMath::Min(1.f, Speed / 600.f)); const int32 N = M && M->bQuadruped ? 4 : 2;
		if (!bDead && Way > Stride * 2.f / N)
		{
			Way = 0.f; static const TCHAR* Bn[4] = {TEXT("toes_l"), TEXT("finger_l"), TEXT("toes_r"), TEXT("finger_r")}; static const int32 Leg4[4] = {0, 2, 1, 3};
			const int32 k = Next++ % N; const int32 q = N == 4 ? k : k * 2; const FVector F = D.BoneWorld(Bn[q]).GetLocation(); const FDinoGround H = DinoWorld::GroundAt(D.GetWorld(), F, &D);
			Foot(D, Leg4[q], FVector(F.X, F.Y, H.Z), Yaw, 0.6f + Speed / 900.f, H.WaterDepth);
		}
		if (ActT > 0.f && (ActT -= Dt) <= 0.f) Act = NAME_None;
	}
	virtual bool PlayAction(FName N, const FDinoActionParams& A) override { if (bDead) return false; Act = N; ActT = A.Time > 0 ? A.Time : 2.f; return true; }
	virtual void StopAction(FName) override { Act = NAME_None; ActT = 0.f; }
	virtual bool IsPlaying(FName N) const override { return !Act.IsNone() && (N.IsNone() || N == Act); }
	virtual void Die(const FVector&, bool) override { bDead = true; }
	virtual bool Settled() const override { return bDown; }
};


TUniquePtr<FDinoMotor> FDinoMotor::MakeStandin(ADinosaur&) { return MakeUnique<FDinoStandinMotor>(); }
#if !DINO_HAS_MOTION
bool FDinoMotor::CalfRig() { return true; }
TUniquePtr<FDinoMotor> FDinoMotor::Make(ADinosaur& D) { return MakeStandin(D); }
UDinoMotion* ADinosaur::Motion() const { return nullptr; }
#else

// ---------------------------------------------------------------- the real one: UDinoMotion

/** The world as the animation workers feel it. */
struct FDinoWorldGround : dino::Ground
{
	TWeakObjectPtr<const UWorld> W;
	virtual double Height(double x, double y) const override { return DinoWorld::HeightAnyThread(W.Get(), x, y); }
	virtual double Water(double x, double y) const override { return DinoWorld::WaterAnyThread(W.Get(), x, y); }
};

/** Setup with the rig of the young one, as soon as the animation offers a variant argument. */
template<class M> static bool SetupMotion(M* C, EDinoSpecies S, USkeletalMeshComponent* Mesh, float Size, int32 Seed, bool bCalf)
{
	if constexpr (requires { C->Setup(S, Mesh, Size, Seed, TEXT("_calf")); }) return C->Setup(S, Mesh, Size, Seed, bCalf ? TEXT("_calf") : TEXT(""));
	else return C->Setup(S, Mesh, Size, Seed);
}
template<class M> static constexpr bool HasVariant() { return requires(M* C) { C->Setup(EDinoSpecies::TRex, (USkeletalMeshComponent*)nullptr, 1.f, 1, TEXT("_calf")); }; }

class FDinoAnimMotor : public FDinoMotor
{
	TWeakObjectPtr<UDinoMotion> C; TWeakObjectPtr<ADinosaur> Owner; FDelegateHandle H; bool bRagged = false;
public:
	FDinoAnimMotor(ADinosaur& D, UDinoMotion* M) : C(M), Owner(&D)
	{
		H = M->OnEvent.AddLambda([W = TWeakObjectPtr<ADinosaur>(&D)](UDinoMotion*, const FDinoMotionEvent& E)
		{
			ADinosaur* D = W.Get(); if (!D) return;
			switch (E.Type)
			{
			case EDinoMotionEvent::FootDown: Foot(*D, E.Leg, E.Location, E.Yaw, E.Strength, E.WaterDepth); break;
			case EDinoMotionEvent::Action: Event(*D, E.Name); break;
			case EDinoMotionEvent::BodyFall: Fell(*D, E.Location, E.Strength * (E.Name == TEXT("head") ? 0.4f : 1.f)); break;
			default: break;
			}
		});
	}
	virtual ~FDinoAnimMotor() override { if (C.IsValid()) C->OnEvent.Remove(H); }
	virtual bool HasPose() const override { return true; }
	virtual void Tick(ADinosaur& D, float Dt) override
	{
		UDinoMotion* M = C.Get(); if (!M) return;
		const FDinoCondition& K = D.Condition(); const FDinoCommand& Q = D.Command;
		D.CurrentVelocity = M->GetVelocity();
		if (D.Shots().Num()) M->TrackInjured();
		if (!D.IsAlive()) return;
		const float Top = D.TopSpeed() * K.Speed; FVector V = Q.Velocity.GetClampedToMaxSize2D(Top); if (K.bCannotRise) V = FVector::ZeroVector;
		M->SetMove(V, Q.Urgency * (0.35f + 0.65f * K.Speed));
		if (Q.bFace) M->SetFacing(Q.FaceYaw); else M->ClearFacing();
		// a weak animal lets the head sink and does not follow everything with its eyes
		if (Q.bGaze) { FVector P = Q.GazePoint; if (K.HeadLow > 0.05f) P = FMath::Lerp(P, D.GetActorLocation() + D.GetActorForwardVector() * (D.Model()->LengthM * 70.f * D.Who.Size), 0.7f * K.HeadLow); M->SetGaze(P, Q.GazeWeight * (0.35f + 0.65f * K.Senses)); }
		else if (K.HeadLow > 0.12f) M->SetGaze(D.GetActorLocation() + D.GetActorForwardVector() * (D.Model()->LengthM * 65.f * D.Who.Size), FMath::Min(0.9f, K.HeadLow * 1.2f));
		else M->ClearGaze();
		M->SetAlert(Q.Alert * (1.f - 0.8f * K.HeadLow)); M->SetCrouch(FMath::Max(Q.Crouch, 0.35f * K.HeadLow)); M->SetEffort(K.Effort); M->SetEyesClosed(FMath::Max(Q.EyesClosed, FMath::Clamp((0.35f - K.Reserve) * 1.8f, 0.f, 0.6f)));
		for (int32 i = 0; i < 4; ++i) M->SetLimp(i, K.Limp[i]);
	}
	virtual bool PlayAction(FName N, const FDinoActionParams& A) override { return C.IsValid() && C->HasAction(N) && C->PlayAction(N, A); }
	virtual void StopAction(FName N) override { if (C.IsValid()) C->StopAction(N); }
	virtual bool IsPlaying(FName N) const override { return C.IsValid() && C->IsPlaying(N); }
	virtual void Hit(const FVector& Dir, float Strength, const FVector& Where) override { if (C.IsValid()) C->Hit(Dir, Strength, &Where); }
	virtual void Die(const FVector& Dir, bool bSlowly) override { if (C.IsValid()) C->Die(Dir, bSlowly); }
	virtual bool Settled() const override { return !C.IsValid() || C->IsSettled(); }
};

bool FDinoMotor::CalfRig() { return HasVariant<UDinoMotion>(); }
UDinoMotion* ADinosaur::Motion() const { return Cast<UDinoMotion>(MotionComp); }
TUniquePtr<FDinoMotor> FDinoMotor::Make(ADinosaur& D)
{
	if (!D.Body->GetSkeletalMeshAsset() || !D.GetWorld() || !D.GetWorld()->IsGameWorld()) return MakeStandin(D);
	UDinoMotion* M = D.Motion();
	if (!M) { M = NewObject<UDinoMotion>(&D, TEXT("Motion")); D.MotionComp = M; M->RegisterComponent(); }
	if (!SetupMotion(M, D.Who.Species, D.Body, D.Who.Size, D.Who.Id + 1, D.Who.Age < 0.35f)) return MakeStandin(D);
	TSharedPtr<FDinoWorldGround> G = MakeShared<FDinoWorldGround>(); G->W = D.GetWorld(); M->SetGround(G); M->Teleport(D.GetActorLocation(), D.GetActorRotation().Yaw);
	return MakeUnique<FDinoAnimMotor>(D, M);
}
#endif
