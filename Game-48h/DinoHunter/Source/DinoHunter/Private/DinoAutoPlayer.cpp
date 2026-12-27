#include "DinoAutoPlayer.h"
#include "DinoStage.h"
#include "DinoAnimal.h"
#include "DinoBallistics.h"
#include "DinoDirector.h"
#include "DinoEnv.h"
#include "DinoGameUtil.h"
#include "DinoHunterCharacter.h"
#include "DinoRifle.h"
#include "DinoScatter.h"
#include "EngineUtils.h"
#include "DinoWorldFx.h"
#include "DinoWorldMap.h"
#include "Algo/Reverse.h"
#include "Camera/CameraComponent.h"
#include "Engine/World.h"

namespace
{
	// What the hunter believes about his rifle; the real numbers live in DinoRifle.
	constexpr float BelievedSpeed = 820.f, ZeroM = 150.f;
	float MoodFear(EDinoMood M)
	{
		switch (M)
		{
		case EDinoMood::Curious: return 0.5f;
		case EDinoMood::Alert: return 0.8f;
		case EDinoMood::Alarmed: return 1.f;
		default: return 0.f;
		}
	}
	bool Angry(const ADinoAnimal& A) { const EDinoMood M = A.Mood(); return M == EDinoMood::Attacking || M == EDinoMood::Threatening; }
}

void UDinoAutoPlayer::Init(ADinoHunterCharacter* In, EDinoAutoPlay InMode, int32 Seed)
{
	H = In;
	Mode = InMode;
	for (TActorIterator<ADinoScatter> It(H->GetWorld()); It; ++It) { Vegetation = *It; break; }
	Rng.Initialize(Seed * 5801 + 11);
	Skill = FMath::Clamp(0.62f + 0.2f * DinoGame::Gauss(Rng), 0.25f, 0.97f);
	Gaze = LastGaze = H->Look();
	HomeYaw = Gaze.Yaw;
	BackT = Rng.FRandRange(9.f, 14.f);
	StudyFor = Mode == EDinoAutoPlay::Shoot ? 1.f : Rng.FRandRange(6.f, 10.f);
	NextPause = Rng.FRandRange(6.f, 14.f);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(H)) NoiseHandle = Ev->OnNoise.AddUObject(this, &UDinoAutoPlayer::Hear);
	switch (Mode)
	{
	case EDinoAutoPlay::Walk: Go(EPlan::Walk); break;
	case EDinoAutoPlay::Shoot: WantShots = Rng.RandRange(2, 4); Go(EPlan::Search); break;
	case EDinoAutoPlay::Reload: Go(EPlan::Reload); break;
	default: Go(EPlan::Search); break;
	}
	UE_LOG(LogDino, Display, TEXT("autoplayer: skill %.2f"), Skill);
}

void UDinoAutoPlayer::BeginDestroy()
{
	if (H && H->GetWorld()) if (UDinoEventSubsystem* Ev = H->GetWorld()->GetSubsystem<UDinoEventSubsystem>()) Ev->OnNoise.Remove(NoiseHandle);
	Super::BeginDestroy();
}

void UDinoAutoPlayer::Say(const TCHAR* What) const { UE_LOG(LogDino, Display, TEXT("auto %.2f %s"), Clock, What); }

void UDinoAutoPlayer::Go(EPlan New)
{
	static const TCHAR* N[] = { TEXT("look"), TEXT("walk"), TEXT("search"), TEXT("approach"), TEXT("freeze"), TEXT("aim"), TEXT("after shot"), TEXT("trail"), TEXT("to the body"), TEXT("trophy"), TEXT("reload"), TEXT("escape"), TEXT("rest") };
	if (Plan == New && PlanT > 0.f) return;
	Plan = New;
	HomeYaw = H->Look().Yaw;
	if (New==EPlan::Reload) bUsedKey=false;
	PlanT = 0.f;
	if (New != EPlan::Aim) { H->InputAim(false); H->InputShift(false); H->InputFire(false); TriggerT = -1.f; }
	else { CoverT = AimT = SteadyT = HoldT = 0.f; ZoomDone = 0; RangeError = 1.f + 0.16f * (1.1f - Skill) * DinoGame::Gauss(Rng); LeadError = FMath::Clamp(1.f + 0.5f * (1.f - Skill) * DinoGame::Gauss(Rng), 0.f, 2.f); AimError = FVector(DinoGame::Gauss(Rng), DinoGame::Gauss(Rng), DinoGame::Gauss(Rng)) * (0.045f * (1.15f - Skill)); }
	Route.Reset();
	RouteAt = 0;
	ReplanT = 0.f;
	Stand();
	bRunKey = false;
	Say(N[(int32)New]);
}

// ---------------------------------------------------------------- senses

float UDinoAutoPlayer::NearbyBrush(const FVector& Eye, const FVector& Point) const
{
	// Leaves close to the lens can fill the optic even with the head visible.
	const ADinoScatter* Grove = Vegetation.Get();
	return Grove ? Grove->BrushInFrame(Eye, Eye+(Point-Eye).GetClampedToMaxSize(1600.)) : 0.f;
}

void UDinoAutoPlayer::Watch(float Dt)
{
	if (!Vegetation.IsValid()) for (TActorIterator<ADinoScatter> It(H->GetWorld()); It; ++It) { Vegetation = *It; break; }
	TArray<ADinoAnimal*> L;
	DinoGame::Animals(H->GetWorld(), L);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FDinoEnvState& E = UDinoEnvSubsystem::State(H);
	const FVector Eye = H->Eye();
	const FVector D = H->Look().Vector();
	const float Fov = H->Camera->FieldOfView * 0.5f;
	const double Now = H->GetWorld()->GetTimeSeconds();
	// Night, mist and heavy rain shorten the sight.
	// During a strike the silhouette becomes briefly legible even beyond
	// the ordinary night range. Rain, terrain, occlusion and FOV still apply.
	const float Visibility = FMath::Max(E.DayLight, 0.34f * FMath::Sqrt(FMath::Clamp(E.Flash, 0.f, 1.f)));
	const float RangeM = 700.f * FMath::Lerp(0.16f, 1.f, Visibility) * (1.f - 0.75f * E.Fog) * (1.f - 0.4f * FMath::Max(E.Rain, E.SnowFall));
	// Recognition through the optic is limited to the small circle actually
	// seen by the player. A target can remain visible there after lightning.
	const float Lens = H->Rifle ? H->Rifle->View().ScopeAlpha : 0.f;
	const float Power = H->Rifle ? H->Rifle->View().Magnification : 1.f;
	const float LensAngle = FMath::RadiansToDegrees(FMath::Atan(.175f / FMath::Max(Power,1.f)));
	const float MagnifiedM = RangeM * FMath::Lerp(1.f,FMath::Min(2.25f, FMath::Sqrt(Power)), Lens);
	for (FSeen& S : Seen) S.bNow = false;
	for (ADinoAnimal* A : L)
	{
		const FVector C = DinoGame::Center(A);
		const float Dm = (float)FVector::Dist(Eye, C) * 0.01f;
		if (Dm > MagnifiedM) continue;
		const float Ang = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp((float)FVector::DotProduct((C - Eye).GetSafeNormal(), D), -1.f, 1.f)));
		const float Side = FMath::RadiansToDegrees(FMath::Atan(DinoGame::Length(A) * 0.005f / FMath::Max(3.f, Dm)));
		if (Ang - Side > Fov || (Dm > RangeM && Ang - Side > LensAngle)) continue;
		const float Block = M.IsLoaded() ? 1.f - FMath::Max(FDinoStage::Free(Eye, C), FDinoStage::Free(Eye, DinoGame::Head(A))) : 0.f;
		if (Block > 0.9f) continue;
		const float SizeDeg = FMath::RadiansToDegrees(DinoGame::HipHeight(A) * 0.01f / FMath::Max(3.f, Dm));
		const float Zoom = 40.f / FMath::Max(1.f, Fov);
		const float Speed = (float)A->Motion().Velocity.Size() * 0.01f;
		const float Brush = FMath::Min(NearbyBrush(Eye,C), NearbyBrush(Eye,DinoGame::Head(A)));
		if (Brush > 3.8f) continue;
		const float Rate = (1.f - Block) / (1.f+Brush*1.6f) * FMath::Clamp(SizeDeg * Zoom * 0.7f, 0.f, 2.5f) * (1.f + FMath::Min(1.5f, Speed)) * (1.f - 0.6f * FMath::Clamp(Ang / Fov, 0.f, 1.f)) * FMath::Lerp(0.8f, 1.8f, Skill);
		FSeen* S = Seen.FindByPredicate([A](const FSeen& X) { return X.Animal.Get() == A; });
		if (!S) { S = &Seen.AddDefaulted_GetRef(); S->Animal = A; S->Notice = 0.f; S->bWounded = false; S->Pos = C; S->Vel = FVector::ZeroVector; S->Last = Now; }
		const bool bNew = S->Notice < 1.f;
		S->Notice += Rate * Dt;
		if (S->Notice < 1.f) continue;
		if (bNew) UE_LOG(LogDino, Display, TEXT("auto %.2f sees %s at %.0f m"), Clock, Dino::ToString(A->Species), Dm);
		S->bNow = true;
		S->Pos = C;
		S->Vel = A->Motion().Velocity;
		S->Last = Now;
	}
	Seen.RemoveAll([Now](const FSeen& S) { return !S.Animal.IsValid() || (S.Notice < 1.f && Now - S.Last > 6.0); });
}

void UDinoAutoPlayer::Hear(const FDinoNoise& N)
{
	if (!H || N.Species == EDinoSpecies::None || (N.Kind != EDinoNoise::Call && N.Kind != EDinoNoise::AlarmCall && N.Kind != EDinoNoise::Step && N.Kind != EDinoNoise::Splash && N.Kind != EDinoNoise::Brush)) return;
	const float D = (float)FVector::Dist(N.Pos, H->Eye()) * 0.01f;
	// The tread of a giant is felt in the ground: he knows at once where it comes from and does not turn his back to it.
	if (N.Species == EDinoSpecies::TRex && D < N.RadiusM * 1.15f)
	{
		BigAt = H->Eye() + (N.Pos + FVector(0, 0, 250) - H->Eye()).RotateAngleAxis(4.f * DinoGame::Gauss(Rng), FVector::UpVector);
		BigTime = HeardTime = H->GetWorld()->GetTimeSeconds();
		HeardAt = BigAt;
		return;
	}
	if (D > N.RadiusM * 0.7f || H->GetWorld()->GetTimeSeconds() - BigTime < 25.0) return;
	// The ear gives a direction, not a place.
	const FVector Dir = (N.Pos - H->Eye()).RotateAngleAxis(9.f * DinoGame::Gauss(Rng), FVector::UpVector);
	HeardAt = H->Eye() + Dir * Rng.FRandRange(0.7f, 1.35f);
	HeardTime = H->GetWorld()->GetTimeSeconds();
}

UDinoAutoPlayer::FSeen* UDinoAutoPlayer::Target()
{
	if (Prey.IsValid()) if (FSeen* S = Seen.FindByPredicate([this](const FSeen& X) { return X.Animal == Prey; })) if (S->Notice >= 1.f && (Mode!=EDinoAutoPlay::None || S->bNow || Plan==EPlan::Aim) && !(Prey->IsDead() && H->FindKill(Prey.Get()) == nullptr)) return S;
	const FDinoLaunchParams& P = FDinoLaunchParams::Get();
	FSeen* Best = nullptr;
	float Bs = 1e9f;
	for (FSeen& S : Seen)
	{
		const ADinoAnimal* A = S.Animal.Get();
		if (Mode==EDinoAutoPlay::None && !S.bNow) continue;
		if (S.Notice < 1.f || !A || A->IsDead() || (P.Species != EDinoSpecies::None && A->Species != P.Species)) continue;
		// A grown animal at the near edge of the group is the natural choice.
		const float D = (float)FVector::Dist(S.Pos, H->Feet()) * (S.bNow ? 1.f : 1.6f) * (A->Traits.Age < 0.6f ? 2.2f : 1.f);
		if (D < Bs) { Bs = D; Best = &S; }
	}
	if (Best) Prey = Best->Animal;
	return Best;
}

const UDinoAutoPlayer::FSeen* UDinoAutoPlayer::Find(const ADinoAnimal* A) const { return Seen.FindByPredicate([A](const FSeen& X) { return X.Animal.Get() == A; }); }

UDinoAutoPlayer::FSeen* UDinoAutoPlayer::Danger()
{
	FSeen* Best = nullptr;
	double Bd = 4500.0;
	for (FSeen& S : Seen)
	{
		const ADinoAnimal* A = S.Animal.Get();
		if (!A || A->IsDead() || S.Notice < 1.f || !Angry(*A)) continue;
		const double D = FVector::Dist(S.Pos, H->Feet());
		if (D < Bd) { Bd = D; Best = &S; }
	}
	return Best;
}

// ---------------------------------------------------------------- hand and eyes

void UDinoAutoPlayer::GazeDir(float Yaw, float Pitch, float W, float Haste)
{
	Gaze = FRotator(FMath::Clamp(Pitch, -80.f, 70.f), Yaw, 0.f);
	GazeW = W;
	GazeHaste = Haste;
}

void UDinoAutoPlayer::GazeAt(const FVector& P, float W, float Haste)
{
	const FRotator R = (P - H->Eye()).Rotation();
	GazeDir((float)R.Yaw, (float)R.Pitch, W, Haste);
}

void UDinoAutoPlayer::MoveHand(float Dt)
{
	const FRotator Now = H->Look();
	// Speed of the goal: moving targets and own steps are followed smoothly, jumps of attention are not.
	FVector2D Gv(FRotator::NormalizeAxis(Gaze.Yaw - LastGaze.Yaw), Gaze.Pitch - LastGaze.Pitch);
	LastGaze = Gaze;
	if (Gv.Size() > 25.0 * Dt + 1.0) Gv = FVector2D::ZeroVector;
	GazeVel = FMath::Lerp(GazeVel, Gv / Dt, FMath::Min(1.f, Dt * 7.f));

	const FVector2D Err(FRotator::NormalizeAxis(Gaze.Yaw - Now.Yaw), Gaze.Pitch - Now.Pitch);
	const float E = (float)Err.Size();
	FVector2D Out = GazeVel * Dt * FMath::Lerp(0.72f, 0.96f, Skill) * (E < 25.f ? 1.f : 0.3f);
	WaitHand -= Dt;
	if (!bSub && WaitHand <= 0.f && E > GazeW)
	{
		// A new stroke of the mouse: Fitts' law for the time, a little too far or too short, slightly curved.
		bSub = true;
		SubT = 0.f;
		const float Miss = (E > 4.f ? 0.035f : 0.f) + (0.03f + 0.09f * (1.f - Skill)) * DinoGame::Gauss(Rng);
		SubD = Err * (1.0 + FMath::Clamp(Miss, -0.22f, 0.2f));
		SubSide = FVector2D(-Err.Y, Err.X) * (0.05f * DinoGame::Gauss(Rng));
		SubLen = FMath::Clamp((0.11f + 0.085f * FMath::Log2(1.f + E / FMath::Max(0.05f, GazeW))) / FMath::Max(0.2f, GazeHaste), 0.09f, 2.4f);
	}
	if (bSub)
	{
		const float A = DinoGame::MinJerk(SubT / SubLen), Sa = FMath::Sin(UE_PI * SubT / SubLen);
		SubT = FMath::Min(SubT + Dt, SubLen);
		const float B = DinoGame::MinJerk(SubT / SubLen), Sb = FMath::Sin(UE_PI * SubT / SubLen);
		Out += SubD * (B - A) + SubSide * (Sb - Sa);
		if (SubT >= SubLen) { bSub = false; WaitHand = Rng.FRandRange(0.05f, 0.16f) * (GazeW > 2.f ? 3.f : 1.f); }
	}
	// The hand is never perfectly still: slow drift and a fine tremor, stronger out of breath.
	const double T = Clock;
	const float Tr = (0.10f + 0.35f * H->Exertion()) * (H->IsAiming() ? 0.22f : 1.f) * (HoldT > 0.f ? 0.4f : 1.f);
	Out.X += Tr * (DinoGame::Noise(T * 0.9, 201) + 0.4f * DinoGame::Noise(T * 5.3, 202)) * Dt * 3.0;
	Out.Y += Tr * (DinoGame::Noise(T * 0.8, 203) + 0.4f * DinoGame::Noise(T * 5.9, 204)) * Dt * 2.4;
	H->InputLook((float)Out.X, (float)Out.Y);
}

void UDinoAutoPlayer::WanderEyes(float Dt, const FVector& Main, float Share)
{
	// Attention jumps: mostly the main thing, then the edges, the ground, the sky, an animal, a sound.
	EyeT -= Dt;
	const FVector Eye = H->Eye();
	if (EyeT <= 0.f)
	{
		const float R = Rng.FRand();
		const double Now = H->GetWorld()->GetTimeSeconds();
		if (Now - BigTime < 25.0 && R < 0.85f) { EyeWhat = 3; EyePoint = BigAt; EyeT = Rng.FRandRange(2.5f, 4.5f); }
		else if (Now - HeardTime < 1.2 && R < 0.75f) { EyeWhat = 3; EyePoint = HeardAt; EyeT = Rng.FRandRange(1.2f, 2.4f); }
		else if (R < Share) { EyeWhat = 0; EyeT = Rng.FRandRange(1.4f, 4.2f); }
		else if (R < Share + (1.f - Share) * 0.62f)
		{
			// A look aside with a stop on something that stands there.
			EyeWhat = 1;
			const float Yaw = (float)(Main - Eye).Rotation().Yaw + Rng.FRandRange(16.f, 58.f) * (Rng.FRand() < 0.5f ? -1.f : 1.f);
			const FVector D = FRotator(0.f, Yaw, 0.f).Vector();
			const float Far = Rng.FRandRange(1200.f, 7000.f);
			EyePoint = Eye + D * Far;
			EyePoint.Z = DinoGame::Ground(EyePoint.X, EyePoint.Y) + Rng.FRandRange(50.f, 260.f + Far * 0.06f);
			EyeT = Rng.FRandRange(0.8f, 2.0f);
		}
		else
		{
			EyeWhat = 2;
			const FVector D = (Main - Eye).GetSafeNormal2D();
			EyePoint = H->Feet() + D.RotateAngleAxis(Rng.FRandRange(-20.f, 20.f), FVector::UpVector) * Rng.FRandRange(260.f, 480.f);
			EyePoint.Z = DinoGame::Ground(EyePoint.X, EyePoint.Y);
			EyeT = Rng.FRandRange(0.5f, 1.1f);
		}
	}
	if (EyeWhat == 0) GazeAt(Main, 1.6f, 0.75f);
	else GazeAt(EyePoint, 3.f, EyeWhat == 2 ? 0.8f : 0.6f);
}

// ---------------------------------------------------------------- legs

void UDinoAutoPlayer::Stance(int32 Want)
{
	if (StanceT > 0.f || (int32)H->Stance() == Want) return;
	StanceT = 0.9f;
	if (Want == 1) H->InputCrouch();
	else if (Want == 2) H->InputProne();
	else if (H->Stance() == EDinoStance::Crouch) H->InputCrouch();
	else H->InputProne();
}

bool UDinoAutoPlayer::RouteTo(const FVector& To)
{
	Goal = To;
	Route.Reset();
	RouteAt = 0;
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FVector From = H->Feet();
	if (!M.IsLoaded()) { Route.Add(To); return true; }
	// A* over 3 m cells: trails are easy, water, steep ground and thickets are not. The way a person would pick by eye.
	constexpr double Cell = 300.0;
	constexpr int32 Max = 170;
	const FVector2D Mid((From.X + To.X) * 0.5, (From.Y + To.Y) * 0.5);
	const int32 N = FMath::Clamp(FMath::CeilToInt((FVector::Dist2D(From, To) + 9000.0) / Cell), 24, Max);
	const FVector2D Org = Mid - FVector2D(N * Cell * 0.5, N * Cell * 0.5);
	auto Idx = [&](const FVector& P) { return FIntPoint(FMath::Clamp((int32)((P.X - Org.X) / Cell), 0, N - 1), FMath::Clamp((int32)((P.Y - Org.Y) / Cell), 0, N - 1)); };
	auto At = [&](int32 X, int32 Y) { return FVector2D(Org.X + (X + 0.5) * Cell, Org.Y + (Y + 0.5) * Cell); };
	const ADinoScatter* Grove = Vegetation.Get();
	TArray<float> Cost, Best;
	Cost.Init(-1.f, N * N);
	Best.Init(1e9f, N * N);
	TArray<int32> Prev;
	Prev.Init(-1, N * N);
	auto CostOf = [&](int32 X, int32 Y)
	{
		float& C = Cost[Y * N + X];
		if (C >= 0.f) return C;
		const FVector2D P = At(X, Y);
		const float W = M.WaterDepth(P.X, P.Y), Sl = M.Slope(P.X, P.Y);
		C = 1.f + 2.8f * M.Undergrowth(P.X, P.Y) - 0.7f * M.Trail(P.X, P.Y) + 5.f * FMath::Max(0.f, Sl - 0.35f);
		if (W > 15.f) C += 2.5f;
		if (W > 70.f) C += 14.f;
		if (W > 130.f) C += 60.f;
		if (Sl > 0.95f) C += 25.f;
		if (!M.InsidePlayable(P.X, P.Y, 300.f)) C += 500.f;
		// Near him he sees the bushes themselves and goes around them.
		if (Grove && FVector2D::DistSquared(P, FVector2D(From.X, From.Y)) < FMath::Square(3000.0))
		{
			const FVector E(P.X, P.Y, M.Height(P.X, P.Y) + 150.0);
			C += 1.3f * FMath::Min(2.f, 0.5f * (Grove->BrushInFrame(E - FVector(130, 0, 0), E + FVector(130, 0, 0)) + Grove->BrushInFrame(E - FVector(0, 130, 0), E + FVector(0, 130, 0))));
		}
		// Nobody pushes his face through the boughs of a young fir when he can walk around it.
		TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
		M.QueryTrunks(P, 170.f, Near);
		for (const FDinoTrunk* T : Near) if (T->Kind == 0 && T->HeightCm < 900.f) C += 1.3f;
		return C;
	};
	const FIntPoint S = Idx(From), G = Idx(To);
	struct FNode { float F; int32 I; bool operator<(const FNode& O) const { return F < O.F; } };
	TArray<FNode> Open;
	Best[S.Y * N + S.X] = 0.f;
	Open.HeapPush({ 0.f, S.Y * N + S.X });
	int32 Guard = 0;
	while (Open.Num() && ++Guard < 40000)
	{
		FNode C;
		Open.HeapPop(C, EAllowShrinking::No);
		const int32 X = C.I % N, Y = C.I / N;
		if (X == G.X && Y == G.Y) break;
		for (int32 Dy = -1; Dy <= 1; ++Dy) for (int32 Dx = -1; Dx <= 1; ++Dx)
		{
			const int32 Nx = X + Dx, Ny = Y + Dy;
			if ((!Dx && !Dy) || Nx < 0 || Ny < 0 || Nx >= N || Ny >= N) continue;
			const float Step = (Dx && Dy ? 1.4142f : 1.f) * CostOf(Nx, Ny);
			const float V = Best[C.I] + Step;
			const int32 I = Ny * N + Nx;
			if (V >= Best[I]) continue;
			Best[I] = V;
			Prev[I] = C.I;
			Open.HeapPush({ V + 0.45f * FMath::Sqrt((float)(FMath::Square(Nx - G.X) + FMath::Square(Ny - G.Y))), I });
		}
	}
	int32 I = G.Y * N + G.X;
	if (Prev[I] < 0 && I != S.Y * N + S.X) { Route.Add(To); return false; }
	TArray<FVector> Raw;
	Raw.Add(To);
	for (I = Prev[I]; I >= 0; I = Prev[I]) { const FVector2D P = At(I % N, I / N); Raw.Add(FVector(P.X, P.Y, M.Height(P.X, P.Y))); }
	Algo::Reverse(Raw);
	// Round the corners of the grid.
	for (int32 Pass = 0; Pass < 3; ++Pass) for (int32 k = 1; k + 1 < Raw.Num(); ++k) Raw[k] = Raw[k] * 0.5 + (Raw[k - 1] + Raw[k + 1]) * 0.25;
	Route = Raw;
	RouteAt = FMath::Min(1, Route.Num() - 1);
	return true;
}

void UDinoAutoPlayer::Steer(const FVector& Want, float Dt)
{
	SteerT -= Dt;
	if (SteerT <= 0.f)
	{
		SteerT = 0.2f;
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		const FVector P = H->Feet();
		float Best = 1e9f;
		FVector Out = Want;
		for (int32 i = -6; i <= 6; ++i)
		{
			const FVector D = Want.RotateAngleAxis(i * 15.f, FVector::UpVector);
			float C = FMath::Abs(i) * 0.22f + 0.4f * (1.f - (float)FVector::DotProduct(D, SteerDir));
			for (const FDinoTrunk* T : H->NearTrunks())
			{
				const FVector2D O(T->Base.X - P.X, T->Base.Y - P.Y);
				const double Along = O.X * D.X + O.Y * D.Y;
				if (Along < -20.0 || Along > 420.0) continue;
				if ((T->Kind == 3 || T->Kind == 4) && T->HeightCm < 38.f) continue;
				const double Off = FMath::Abs(O.X * D.Y - O.Y * D.X), Need = T->RadiusCm + 45.0;
				if (Off < Need) C += (float)((1.0 - Off / Need) * (1.6 - Along / 420.0) * 4.0);
				if (T->Kind == 0 && T->HeightCm < 900.f)
				{
					const double Bough = T->CrownRadiusCm * 0.85 + 30.0;
					if (Off < Bough) C += (float)((1.0 - Off / Bough) * (1.5 - Along / 420.0) * 1.9);
				}
			}
			if (M.IsLoaded())
			{
				const FVector Q = P + D * 220.0;
				if (M.WaterDepth(Q.X, Q.Y) > 90.f) C += 3.f;
				C += 0.5f * M.Undergrowth(Q.X, Q.Y);
			}
			// Leaves at the height of the eyes: he bends his way around them.
			if (const ADinoScatter* Grove = Vegetation.Get()) C += 1.1f * FMath::Min(3.f, Grove->BrushInFrame(H->Eye(), H->Eye() + D * 340.0));
			if (C < Best) { Best = C; Out = D; }
		}
		SteerDir = Out;
	}
	WalkDir = SteerDir;
	// Stuck between things: a jump, then another way.
	StuckT += Dt;
	if (StuckT > 1.6f)
	{
		if (FVector::Dist2D(StuckPos, H->Feet()) < 28.0) { H->InputJump(); SteerDir = Want.RotateAngleAxis(Rng.FRandRange(60.f, 120.f) * (Rng.FRand() < 0.5f ? -1.f : 1.f), FVector::UpVector); SteerT = 0.9f; if (Route.Num() && StuckT < 50.f) ReplanT = 0.f; }
		StuckPos = H->Feet();
		StuckT = 0.f;
	}
}

bool UDinoAutoPlayer::FollowRoute(float Dt, bool bRun)
{
	if (!Route.Num()) { Stand(); return true; }
	const FVector P = H->Feet();
	while (RouteAt < Route.Num() - 1 && FVector::DistSquared2D(P, Route[RouteAt]) < FMath::Square(260.0)) ++RouteAt;
	const FVector To = Route[RouteAt];
	const double Left = FVector::Dist2D(P, To);
	if (RouteAt == Route.Num() - 1 && Left < 110.0) { Stand(); bRunKey = false; return true; }
	Steer((To - P).GetSafeNormal2D(), Dt);
	bRunKey = bRun;
	return false;
}

// ---------------------------------------------------------------- plans

void UDinoAutoPlayer::NextWalkGoal()
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FVector P = H->Feet();
	const float Yaw = (float)H->Look().Yaw;
	float Best = -1e9f;
	FVector G = P + FRotator(0.f, Yaw, 0.f).Vector() * 4000.0;
	for (int32 i = 0; i < 90; ++i)
	{
		const float A = Rng.FRandRange(-80.f, 80.f), D = Rng.FRandRange(2500.f, 7500.f);
		const FVector Q = P + FRotator(0.f, Yaw + A, 0.f).Vector() * D;
		if (!M.IsLoaded()) { G = Q; break; }
		if (!M.InsidePlayable(Q.X, Q.Y, 1500.f) || M.WaterDepth(Q.X, Q.Y) > 30.f) continue;
		const float S = 2.8f * M.Trail(Q.X, Q.Y) - FMath::Abs(A) / 70.f - 1.5f * M.Undergrowth(Q.X, Q.Y) - 1.5f * FMath::Max(0.f, M.Slope(Q.X, Q.Y) - 0.4f) + D / 15000.f + Rng.FRandRange(0.f, 0.4f);
		if (S > Best) { Best = S; G = Q; }
	}
	G.Z = DinoGame::Ground(G.X, G.Y);
	RouteTo(G);
}

void UDinoAutoPlayer::PlanWalk(float Dt)
{
	if (ReadTracks(Dt) || LookBack(Dt)) return;
	if (PauseT > 0.f)
	{
		// He stops and looks around: at the view, at an animal, at the tree tops.
		PauseT -= Dt;
		Stand();
		const FSeen* S = nullptr;
		for (const FSeen& X : Seen) if (X.bNow) { S = &X; break; }
		WanderEyes(Dt, S ? S->Pos : H->Eye() + FRotator(3.f, Gaze.Yaw, 0.f).Vector() * 5000.0, S ? 0.8f : 0.25f);
		if (PauseT <= 0.f) NextPause = Rng.FRandRange(8.f, 20.f);
		return;
	}
	NextPause -= Dt;
	if (NextPause <= 0.f && NearbyBrush(H->Eye(), H->Eye() + H->Look().Vector() * 1600.0) < 0.9f) { PauseT = Rng.FRandRange(2.f, 5.f); return; }
	ReplanT -= Dt;
	if (!Route.Num() || ReplanT < -60.f) { NextWalkGoal(); ReplanT = 0.f; }
	if (FollowRoute(Dt, false)) { Route.Reset(); return; }
	const int32 Ahead = FMath::Min(Route.Num() - 1, RouteAt + 4);
	FVector L = Route[Ahead] + FVector(0, 0, 120);
	const FVector D = (L - H->Feet()).GetSafeNormal2D();
	if (FVector::Dist2D(L, H->Feet()) < 900.0) L = H->Feet() + D * 900.0 + FVector(0, 0, 110);
	WanderEyes(Dt, L, 0.66f);
}

bool UDinoAutoPlayer::Wonder(float Dt)
{
	if (Mode == EDinoAutoPlay::None || Mode == EDinoAutoPlay::Shoot || Mode == EDinoAutoPlay::Reload) return false;
	const double Now = H->GetWorld()->GetTimeSeconds();
	const EDinoSpecies Wanted = FDinoLaunchParams::Get().Species;
	if (WonderT <= 0.f)
	{
		if (Plan == EPlan::Escape || Plan == EPlan::Reload || TriggerT >= 0.f || H->Rifle->IsBusy()) return false;
		const bool bShooting = Plan == EPlan::Aim || (Plan == EPlan::AfterShot && Prey.IsValid() && !Prey->IsDead());
		int32 Running = 0;
		const FSeen* Rex = nullptr, * Pack = nullptr, * Rush = nullptr;
		for (const FSeen& S : Seen)
		{
			const ADinoAnimal* A = S.Animal.Get();
			if (!A || !S.bNow || S.Notice < 1.f || A->IsDead()) continue;
			if (FDinoStage::Free(H->Eye(), DinoGame::Chest(A)) < 0.3f) continue;
			if (const ADinoScatter* Grove = Vegetation.Get()) if (FMath::Min(Grove->BrushInFrame(H->Eye(), DinoGame::Chest(A)), Grove->BrushInFrame(H->Eye(), DinoGame::Head(A))) > (A->Species == EDinoSpecies::TRex ? 4.f : 2.2f)) continue;
			const double D = FVector::Dist(S.Pos, H->Feet()) * 0.01;
			if (A->Species == EDinoSpecies::TRex && D < 130.0) Rex = &S;
			else if (A->Species == EDinoSpecies::Deinonychus && D < 75.0 && (Mode == EDinoAutoPlay::Walk || Wanted != A->Species)) Pack = &S;
			else if (S.Vel.Size2D() > 320.0 && D < 110.0) { ++Running; if (!Rush || D < FVector::Dist(Rush->Pos, H->Feet()) * 0.01) Rush = &S; }
		}
		if (Running < 3) Rush = nullptr;
		const FSeen* S = Rex ? Rex : Rush && (!bShooting || Plan == EPlan::Aim) ? Rush : bShooting ? nullptr : Pack;
		if (!S || Now - WonderEnd < (S == Rush ? 14.0 : 38.0)) return false;
		if (Angry(*S->Animal) && FVector::Dist(S->Pos, H->Feet()) < 4000.0 && S != Rush) return false;
		const float Day = UDinoEnvSubsystem::State(H).DayLight;
		if (S == Rex) WonderT = Day < 0.3f ? Rng.FRandRange(24.f, 34.f) : Wanted == EDinoSpecies::TRex ? Rng.FRandRange(4.f, 7.f) : Rng.FRandRange(15.f, 24.f);
		else WonderT = S == Rush ? Rng.FRandRange(5.f, 8.f) : Rng.FRandRange(7.f, 12.f);
		Marvel = S->Animal;
		MarvelAt = S->Pos;
		WonderLost = AsideT = 0.f;
		// A running herd is seen with the naked eye and standing; a pack far behind him through the glass.
		bRushing = S == Rush;
		WonderAge = 0.f;
		if (bRushing || FVector::Dist(S->Pos, H->Feet()) < 4500.0) H->InputAim(false);
		if (Plan == EPlan::Aim) Go(EPlan::Search);
		UE_LOG(LogDino, Display, TEXT("auto %.2f stops and watches %s at %.0f m for %.0f s"), Clock, Dino::ToString(S->Animal->Species), FVector::Dist(S->Pos, H->Feet()) * 0.01, WonderT);
	}
	const FSeen* S = Marvel.IsValid() ? Find(Marvel.Get()) : nullptr;
	const ADinoAnimal* A = Marvel.Get();
	WonderT -= Dt;
	WonderAge += Dt;
	WonderLost = S && S->bNow ? 0.f : WonderLost + Dt;
	const bool bComes = A && S && Angry(*A) && S->bNow && FVector::Dist(S->Pos, H->Feet()) < 3500.0 && A->Species != EDinoSpecies::Gallimimus;
	if (!A || A->IsDead() || bComes || WonderLost > 7.f) WonderT = 0.f;
	if (WonderT <= 0.f)
	{
		WonderEnd = Now;
		if (bGlass) { H->InputAim(false); bGlass = false; }
		if (A && A->Species == EDinoSpecies::Deinonychus && Mode == EDinoAutoPlay::Walk) SeekT = 9.f;
		Say(TEXT("goes on"));
		return false;
	}
	Stand();
	bRunKey = false;
	if (bRushing) Stance(0);
	const double Away = S ? FVector::Dist(S->Pos, H->Feet()) : 0.0;
	const bool bFar = A->Species == EDinoSpecies::Deinonychus ? Away > 2400.0 : A->Species == EDinoSpecies::TRex && Away > 4300.0 && UDinoEnvSubsystem::State(H).DayLight > 0.3f;
	if (!bGlass && !bRushing && bFar && WonderAge > 2.6f && S && S->bNow) { H->InputAim(true); bGlass = true; }
	if (S) MarvelAt = S->bNow ? FMath::Lerp(DinoGame::Chest(A), DinoGame::Head(A), 0.45) : S->Pos + S->Vel * FMath::Min(WonderLost, 2.f);
	GazeAt(MarvelAt, 1.4f, S && S->Vel.Size2D() > 400.0 ? 1.f : 0.55f);
	// A bough before his eyes: one quiet step aside.
	AsideT -= Dt;
	if (AsideT <= -1.2f)
	{
		AsideT = 0.f;
		const FVector Eye = H->Eye(), Dir = (MarvelAt - Eye).GetSafeNormal2D(), Right(-Dir.Y, Dir.X, 0.0);
		const ADinoScatter* Grove = Vegetation.Get();
		const auto Hidden = [&](double Off)
		{
			const FVector E = Eye + Right * Off;
			return 2.f * (1.f - FDinoStage::Free(E, MarvelAt)) + (Grove ? 0.7f * FMath::Min(3.f, Grove->BrushInFrame(E, MarvelAt)) : 0.f);
		};
		const float Here = Hidden(0.0);
		if (Here > 0.7f)
		{
			float Least = Here - 0.35f;
			for (double Off : { -120.0, 120.0, -260.0, 260.0, -420.0, 420.0 })
			{
				TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
				const FVector Q = H->Feet() + Right * Off;
				FDinoWorldMap::Get().QueryTrunks(FVector2D(Q.X, Q.Y), 80.f, T);
				const float C = Hidden(Off) + 0.0005f * FMath::Abs((float)Off);
				if (!T.Num() && C < Least) { Least = C; AsideT = FMath::Abs((float)Off) / 150.f; SteerDir = Off > 0.0 ? Right : -Right; }
			}
		}
	}
	if (AsideT > 0.f) WalkDir = SteerDir;
	return true;
}

bool UDinoAutoPlayer::LookBack(float Dt)
{
	const FDinoEnvState& E = UDinoEnvSubsystem::State(H);
	if (BackLeft > 0.f)
	{
		BackLeft -= Dt;
		Stand();
		WanderEyes(Dt, H->Eye() + FRotator(-2.f, BackYaw, 0.f).Vector() * 3500.0, 0.8f);
		if (BackLeft <= 0.f) { BackT = Rng.FRandRange(13.f, 24.f) * (E.DayLight > 0.9f ? 1.5f : 1.f); EyeT = 0.f; Gaze.Yaw = BackYaw + 180.f; }
		return true;
	}
	BackT -= Dt;
	const double Now = H->GetWorld()->GetTimeSeconds();
	const FVector Ear = HeardAt - H->Feet();
	const bool bSound = Now - HeardTime < 1.0 && Ear.Size2D() < 6000.0 && FVector::DotProduct(Ear.GetSafeNormal2D(), H->Look().Vector()) < 0.2 && BackT < 8.f;
	if (!bSound && BackT > 0.f) return false;
	if (WalkDir.IsNearlyZero() && !bSound) return false;
	BackYaw = bSound ? (float)Ear.Rotation().Yaw : (float)WalkDir.Rotation().Yaw + 180.f + Rng.FRandRange(-12.f, 12.f);
	BackLeft = Rng.FRandRange(5.f, 8.5f);
	EyeWhat = 0;
	EyeT = 2.5f;
	Say(bSound ? TEXT("hears something behind him") : TEXT("looks back"));
	return true;
}

bool UDinoAutoPlayer::ReadTracks(float Dt)
{
	if (ReadT > 0.f)
	{
		ReadT -= Dt;
		Stand();
		GazeAt(TrackAt, 2.f, 0.7f);
		if (ReadT <= 0.f) { Route.Reset(); BackT = Rng.FRandRange(12.f, 18.f); return false; }
		return true;
	}
	if (SeekT <= 0.f) return false;
	SeekT -= Dt;
	const UDinoWorldFx* Fx = H->GetWorld()->GetSubsystem<UDinoWorldFx>();
	if (!Fx) return false;
	if (TrackAt.IsZero())
	{
		// Prints of the pack, best those that lie on his own.
		double Best = 1e18;
		for (const FDinoTrack& T : Fx->Tracks())
		{
			if (T.Species != EDinoSpecies::Deinonychus) continue;
			const double D = FVector::Dist2D(T.Pos, H->Feet());
			if (D > 5500.0) continue;
			bool bOwn = false;
			for (const FDinoTrack& O : Fx->Tracks()) if (O.Species == EDinoSpecies::None && FVector::DistSquared2D(O.Pos, T.Pos) < FMath::Square(90.0)) { bOwn = true; break; }
			const double V = D + (bOwn ? 0.0 : 3500.0);
			if (V < Best) { Best = V; TrackAt = T.Pos; }
		}
		if (TrackAt.IsZero()) { SeekT = 0.f; return false; }
		SeekT = 48.f;
		RouteTo(TrackAt);
		Say(TEXT("goes to the prints"));
	}
	const bool bThere = FollowRoute(Dt, false) || FVector::Dist2D(TrackAt, H->Feet()) < 210.0;
	WanderEyes(Dt, FMath::Lerp(TrackAt, H->Feet() + (TrackAt - H->Feet()).GetSafeNormal2D() * 1200.0 + FVector(0, 0, 90), 0.5), 0.8f);
	if (bThere) { Say(TEXT("reads the prints")); Stand(); SeekT = 0.f; ReadT = Rng.FRandRange(4.f, 6.f); }
	else if (SeekT <= 0.f) { TrackAt = FVector::ZeroVector; Route.Reset(); return false; }
	return true;
}

void UDinoAutoPlayer::PlanSearch(float Dt)
{
	if (FSeen* S = Target())
	{
		// The first look at the animal: he needs a moment to understand what he sees.
		Stand();
		GazeAt(S->Pos, 0.7f, 0.8f);
		// A calm animal is watched for a while before he does anything; a frightened one leaves him no time.
		StudyT += Dt;
		if (PlanT < 1.0f || (Mode != EDinoAutoPlay::None && StudyT < StudyFor && S->Animal.IsValid() && MoodFear(S->Animal->Mood()) < 0.6f && !Angry(*S->Animal) && S->Animal->Mood() != EDinoMood::Fleeing)) return;
		if (Mode == EDinoAutoPlay::Shoot || Mode == EDinoAutoPlay::None) Go(EPlan::Aim);
		else Go(EPlan::Approach);
		return;
	}
	// In the dark and while something is moving out there he stays and listens.
	const float Dark = 1.f - FMath::Clamp(UDinoEnvSubsystem::State(H).DayLight * 3.f, 0.f, 1.f);
	const double Quiet = H->GetWorld()->GetTimeSeconds() - HeardTime;
	if (PlanT < 5.5f + 3.f * (1.f - Skill) + 26.f * Dark || (Quiet < 6.0 && PlanT < 40.f && Mode != EDinoAutoPlay::Shoot))
	{
		Stand();
		// Pause to take in the trail ahead before looking down for tracks.
		if (PlanT < 1.3f && H->GetWorld()->GetTimeSeconds() - HeardTime > 1.2) return;
		WanderEyes(Dt, H->Eye() + FRotator(-1.f, HomeYaw, 0.f).Vector() * 6000.0, 0.50f + 0.25f * Dark);
		return;
	}
	if (Mode == EDinoAutoPlay::Shoot && PlanT < 60.f)
	{
		// Nobody there: a practice shot at something solid far away.
		if (PlanT > 6.f && FarPoint.IsZero())
		{
			const FDinoWorldMap& M = FDinoWorldMap::Get();
			for (int32 i = 0; i < 40; ++i)
			{
				const FRotator R(Rng.FRandRange(-4.f, 1.5f), H->Look().Yaw + Rng.FRandRange(-18.f, 18.f), 0.f);
				FVector P, N;
				EDinoSurface Su;
				if (M.IsLoaded() && M.Raycast(H->Eye(), H->Eye() + R.Vector() * 22000.0, P, N, Su) && FVector::Dist(P, H->Eye()) > 2500.0) { FarPoint = P; if (Su == EDinoSurface::Wood || Su == EDinoSurface::Rock) break; }
			}
			if (FarPoint.IsZero()) FarPoint = H->Eye() + FRotator(-1.2f, H->Look().Yaw, 0.f).Vector() * 8000.0;
			Go(EPlan::Aim);
		}
		return;
	}
	// Tracks show the way; otherwise the last sound; otherwise the trail.
	const UDinoWorldFx* Fx = H->GetWorld()->GetSubsystem<UDinoWorldFx>();
	ReplanT -= Dt;
	if (!Route.Num() || ReplanT <= 0.f)
	{
		ReplanT = 9.f;
		const FDinoTrack* Tr = nullptr;
		if (Fx) for (const FDinoTrack& T : Fx->Tracks())
		{
			if (T.Species == EDinoSpecies::None || FVector::DistSquared2D(T.Pos, H->Feet()) > FMath::Square(900.0)) continue;
			if (FVector::DotProduct((T.Pos - H->Eye()).GetSafeNormal(), H->Look().Vector()) < 0.5) continue;
			if (!Tr || T.Time > Tr->Time) Tr = &T;
		}
		FVector G;
		if (Tr) G = Tr->Pos + FRotator(0.f, Tr->YawDeg, 0.f).Vector() * 2600.0;
		else if (H->GetWorld()->GetTimeSeconds() - HeardTime < 40.0) G = FMath::Lerp(H->Feet(), HeardAt, 0.6);
		else { NextWalkGoal(); return; }
		G.Z = DinoGame::Ground(G.X, G.Y);
		RouteTo(G);
	}
	if (FollowRoute(Dt, false)) Route.Reset();
	WanderEyes(Dt, H->Feet() + (WalkDir.IsNearlyZero() ? H->Look().Vector() : WalkDir) * 1500.0 + FVector(0, 0, 130), 0.5f);
}

bool UDinoAutoPlayer::ChooseStand(const FSeen& S, float WantM, FVector& Out)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FVector Me = H->Feet();
	const FVector Bear = (Me - S.Pos).GetSafeNormal2D();
	const FVector Wind = UDinoEnvSubsystem::State(H).WindVectorMS().GetSafeNormal2D();
	float Best = -1e9f;
	for (int32 i = 0; i < 44; ++i)
	{
		const float A = Rng.FRandRange(-75.f, 75.f), D = WantM * 100.f * Rng.FRandRange(0.85f, 1.25f);
		const FVector Dir = Bear.RotateAngleAxis(A, FVector::UpVector);
		FVector P = S.Pos + Dir * D;
		P.Z = DinoGame::Ground(P.X, P.Y);
		// Standing on the side the wind blows to keeps the scent away from the animal.
		float V = 1.1f * Skill * (float)FVector::DotProduct(Dir, Wind) - FMath::Abs(A) / 80.f - (float)FVector::Dist2D(P, Me) / 14000.f;
		if (M.IsLoaded())
		{
			if (M.WaterDepth(P.X, P.Y) > 40.f || !M.InsidePlayable(P.X, P.Y, 500.f)) continue;
			V -= 2.2f * M.SightBlock(P + FVector(0, 0, 110), S.Pos);
			V -= FMath::Min(2.4f, NearbyBrush(P+FVector(0,0,104),S.Pos));
			V += 0.5f * M.Undergrowth(P.X, P.Y);
			TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
			M.QueryTrunks(FVector2D(P.X, P.Y), 200.f, T);
			V += T.Num() ? 0.35f : 0.f;
			V -= M.Slope(P.X, P.Y) > 0.7f ? 1.f : 0.f;
		}
		if (V > Best) { Best = V; Out = P; }
	}
	return Best > -1e8f;
}

void UDinoAutoPlayer::PlanApproach(float Dt)
{
	FSeen* S = Target();
	if (!S) { Go(EPlan::Search); return; }
	ADinoAnimal* A = S->Animal.Get();
	const double Now = H->GetWorld()->GetTimeSeconds();
	const float D = (float)FVector::Dist2D(S->Pos, H->Feet()) * 0.01f;
	const float Lost = (float)(Now - S->Last);
	if (A && S->bNow && A->IsDead()) { Go(EPlan::GoToBody); return; }
	if (Lost > 14.f && D < 25.f) { Seen.RemoveAll([this](const FSeen& X) { return X.Animal == Prey; }); Prey = nullptr; Go(EPlan::Search); return; }
	const float Fear = A && S->bNow ? MoodFear(A->Mood()) : 0.f;
	if (Fear > 0.45f && D > 12.f && Clock > BraveUntil) { Go(EPlan::Freeze); return; }

	// How close he wants to be: small animals and beginners need less distance.
	const float Size = A ? DinoGame::HipHeight(A) * 0.01f : 2.f;
	const float Want = FMath::Clamp((26.f + 26.f * Size) * FMath::Lerp(0.8f, 1.25f, Skill), 24.f, 130.f) * (Mode == EDinoAutoPlay::Stalk ? 0.55f : 1.f);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const bool bClear = S->bNow && (!M.IsLoaded() || M.SightBlock(H->Eye(), S->Pos) < 0.5f)
		&& NearbyBrush(H->Eye(), A ? DinoGame::Chest(A) : S->Pos) < 1.f;
	if (D <= Want * 1.12f && bClear)
	{
		if (Mode == EDinoAutoPlay::Hunt) { Go(EPlan::Aim); return; }
		// Stalking only: watch, creep closer after a while.
		Stand();
		GazeAt(FMath::Lerp(S->Pos, A ? DinoGame::Head(A) : S->Pos, 0.4), 0.8f, 0.6f);
		if (PlanT > 7.f && D > 13.f) { ReplanT = -1.f; }
		else return;
	}
	ReplanT -= Dt;
	if (!Route.Num() || ReplanT <= 0.f || FVector::Dist2D(Goal, S->Pos) > (Want + 45.f) * 100.f)
	{
		ReplanT = Rng.FRandRange(7.f, 11.f);
		FVector G;
		if (ChooseStand(*S, FMath::Min(Want, FMath::Max(12.f, D - 6.f)), G)) RouteTo(G);
	}
	// Low near the animal or where the ground is open, upright far away.
	const float Under = M.IsLoaded() ? M.Undergrowth(H->Feet().X, H->Feet().Y) : 0.f;
	Stance(D < Want + 55.f || (D < 170.f && Under < 0.25f) ? 1 : 0);
	// Move while it feeds, stand still when its head is up: seen from the head height.
	if (PauseT > 0.f) { PauseT -= Dt; Stand(); }
	else
	{
		if (A && S->bNow && D < 120.f && DinoGame::Head(A).Z - DinoGame::Feet(A).Z > DinoGame::HipHeight(A) * 0.95f && Rng.FRand() < Dt * 0.35f * Skill) PauseT = Rng.FRandRange(1.f, 2.6f);
		if (FollowRoute(Dt, false)) ReplanT = 0.f;
	}
	const FVector Ahead = H->Feet() + (WalkDir.IsNearlyZero() ? H->Look().Vector() : WalkDir) * 900.0 + FVector(0, 0, 70);
	EyeT -= Dt;
	if (EyeT <= 0.f) { EyeWhat = EyeWhat == 0 ? 1 : 0; EyeT = EyeWhat == 0 ? Rng.FRandRange(1.6f, 3.6f) : Rng.FRandRange(0.9f, 2.0f); }
	if (PlanT < 2.2f || EyeWhat == 0 || PauseT > 0.f) GazeAt(S->Pos, 1.2f, 0.7f);
	else GazeAt(Ahead, 3.f, 0.7f);
}

void UDinoAutoPlayer::PlanFreeze(float Dt)
{
	FSeen* S = Target();
	Stand();
	if (!S || !S->Animal.IsValid()) { Go(EPlan::Search); return; }
	const ADinoAnimal& A = *S->Animal;
	GazeAt(FMath::Lerp(S->Pos, DinoGame::Head(&A), 0.6), 0.6f, 0.5f);
	const float D = (float)FVector::Dist2D(S->Pos, H->Feet()) * 0.01f;
	if (PlanT > 0.35f && H->Stance() == EDinoStance::Stand) Stance(1);
	if (A.Mood() == EDinoMood::Fleeing || A.Mood() == EDinoMood::Alarmed)
	{
		if (Mode == EDinoAutoPlay::Hunt && D < 160.f && S->bNow && PlanT > 0.3f) { Go(EPlan::Aim); return; }
	}
	// A master takes the shot at a standing alert animal; a beginner waits too long.
	if (Mode == EDinoAutoPlay::Hunt && D < 110.f && S->bNow && PlanT > FMath::Lerp(5.f, 1.6f, Skill)) { Go(EPlan::Aim); return; }
	if (MoodFear(A.Mood()) < 0.3f && PlanT > 2.2f) { Go(EPlan::Approach); return; }
	// They know of him by now: waiting longer brings nothing.
	if (PlanT > 14.f) { BraveUntil = Clock + 16.f; Go(EPlan::Approach); }
}

FVector UDinoAutoPlayer::AimPoint(const FSeen& S)
{
	const ADinoAnimal* A = S.Animal.Get();
	if (!A) return S.Pos;
	FVector C = DinoGame::Chest(A);
	if (Mode==EDinoAutoPlay::None)
	{
		// The observer can keep watching a visible head behind a tree,
		// without tracking the hidden centre of the rib cage through it.
		const FVector Face = A->Motion().EyePos.IsNearlyZero() ? DinoGame::Head(A) :
			FMath::Lerp(DinoGame::Head(A),A->Motion().EyePos,.77);
		const FDinoWorldMap& Map = FDinoWorldMap::Get();
		// Watch the expression first. Over a long observation slowly lower
		// the glass to the shoulder and then return to the eye. Use the same
		// target and input controller as ordinary play without firing.
		const float Cycle = FMath::Fmod(AimT,12.5f);
		float WatchFace = 1.f - FMath::SmoothStep(6.6f,8.2f,Cycle)*(1.f-FMath::SmoothStep(10.3f,12.4f,Cycle));
		if (Map.IsLoaded())
		{
			const FVector Eye = H->Eye();
			const float HeadCover = Map.SightBlock(Eye,Face) + .42f*NearbyBrush(Eye,Face);
			const float ChestCover = Map.SightBlock(Eye,C) + .42f*NearbyBrush(Eye,C);
			if (HeadCover > .96f && ChestCover > .96f)
			{
				C = S.Pos;
				WatchFace = 0.f;
			}
			else if (HeadCover>ChestCover+.43f || HeadCover>.96f) WatchFace=0.f;
			else if (ChestCover>HeadCover+.43f || ChestCover>.96f) WatchFace=1.f;
		}
		C = FMath::Lerp(C,Face,WatchFace);
	}
	const float Dm = (float)FVector::Dist(C, H->Eye()) * 0.01f;
	const float Guess = Dm * RangeError;
	FVector P = C + AimError * DinoGame::HipHeight(A);
	if (Mode == EDinoAutoPlay::None) return P;
	// Lead by the believed time of flight and hold over for the believed drop below the zero of the scope.
	const float Tf = Guess / BelievedSpeed * 1.08f;
	P += S.Vel * Tf * LeadError;
	const float Drop = 490.5f * Tf * Tf, ZeroT = ZeroM / BelievedSpeed * 1.08f, ZeroDrop = 490.5f * ZeroT * ZeroT;
	P.Z += Drop - ZeroDrop * Guess / ZeroM;
	return P;
}

void UDinoAutoPlayer::PlanAim(float Dt)
{
	Stand();
	const UDinoRifleComponent* R = H->Rifle;
	FSeen* S = Target();
	const double Now = H->GetWorld()->GetTimeSeconds();
	const bool bPractice = !S && !FarPoint.IsZero();
	if (!S && !bPractice) { Go(EPlan::Search); return; }
	ADinoAnimal* A = S ? S->Animal.Get() : nullptr;
	if (Mode != EDinoAutoPlay::None && A && A->IsDead()) { Go(Mode == EDinoAutoPlay::Hunt ? EPlan::GoToBody : EPlan::Look); return; }
	if (S && Mode==EDinoAutoPlay::None && !S->bNow && Now-S->Last>1.3)
	{
		Say(TEXT("lost visual contact, lowering scope"));
		Prey = nullptr;
		Go(EPlan::Search);
		return;
	}
	if (S && Now - S->Last > 3.0 && Mode != EDinoAutoPlay::None) { Go(Mode == EDinoAutoPlay::Shoot ? EPlan::Search : EPlan::Approach); return; }
	AimT += Dt;
	const FVector P = bPractice ? FarPoint : S->bNow ? AimPoint(*S) : S->Pos;
	const float Dm = (float)FVector::Dist(P, H->Eye()) * 0.01f;
	const float View = R->View().AimAlpha;
	const bool bScoped = View > 0.92f;
	const bool bCharge = A && Angry(*A) && Dm < 45.f;
	GazeAt(P, bScoped ? FMath::Lerp(0.10f, 0.045f, Skill) : 0.9f, bCharge ? 1.4f : bScoped ? 0.55f : 0.85f);
	if (AimT > (bCharge ? 0.05f : 0.35f)) H->InputAim(true);
	const bool bTrying = Mode != EDinoAutoPlay::None && S && !bPractice && !bCharge && TriggerT < 0.f;
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	auto ClearBore = [&](const FVector& Eye)
	{
		if (!Map.IsLoaded()) return true;
		FVector Impact, Normal;
		EDinoSurface Surface;
		return !Map.Raycast(Eye-FVector(0,0,5.),P,Impact,Normal,Surface);
	};
	const FVector Knee = H->Feet()+FVector(0,0,104);
	if (bTrying && AimT > .5f && Dm > 35.f && H->Stance() == EDinoStance::Stand && H->WaterDepthCm() < 40.f
		&& NearbyBrush(Knee,P) < .7f && ClearBore(Knee)) Stance(1);
	const bool bSolid = S && Mode != EDinoAutoPlay::None && TriggerT < 0.f && !ClearBore(H->Eye());
	const bool bObscured = bSolid || (bTrying && (!S->bNow || NearbyBrush(H->Eye(),P) > 1.f ||
		(Map.IsLoaded() && Map.SightBlock(H->Eye(),P) > .66f)));
	if (bObscured)
	{
		CoverT += Dt;
		SteadyT = HoldT = 0.f;
		H->InputShift(false);
		if (CoverT > .33f && H->Stance() != EDinoStance::Stand && NearbyBrush(H->Feet()+FVector(0,0,168),P) < .85f
			&& ClearBore(H->Feet()+FVector(0,0,168)))
			Stance(0);
		else if (CoverT > 1.15f)
		{
			Say(bSolid ? TEXT("solid in front, moving") : S && !S->bNow ? TEXT("lost sight, searching") : TEXT("obstructed sight, finding a gap"));
			Go(EPlan::Approach);
		}
		return;
	}
	CoverT = 0.f;
	if (bScoped && ZoomDone < 2 && AimT > 1.1f + ZoomDone * 0.35f)
	{
		++ZoomDone;
		const float WantMag = Mode==EDinoAutoPlay::None && A ?
			FMath::Clamp(.35f*Dm/FMath::Max(1.43f,DinoGame::HipHeight(A)*.013f),1.5f,6.f) :
			FMath::Clamp(Dm / 22.f, 2.f, 6.f);
		if (R->View().Magnification < WantMag * 0.8f) H->InputZoom(1);
		else if (R->View().Magnification > WantMag * 1.6f) H->InputZoom(-1);
	}
	if (Mode == EDinoAutoPlay::None) { H->InputShift(bScoped && FMath::Fmod(Clock, 9.f) > 5.5f && R->BreathLeft() > 0.2f); return; }

	// The dot in the scope is what he judges: his own look plus the sway of the rifle.
	const FRotator Real = H->Camera->GetComponentRotation(), To = (P - H->Eye()).Rotation();
	const float Err = FMath::Sqrt(FMath::Square(FRotator::NormalizeAxis(To.Yaw - Real.Yaw)) + FMath::Square(FRotator::NormalizeAxis(To.Pitch - Real.Pitch)));
	const float SizeDeg = FMath::RadiansToDegrees((A ? DinoGame::HipHeight(A) * 0.0013f : 0.15f) / FMath::Max(3.f, Dm));
	const float Good = SizeDeg * FMath::Lerp(1.7f, 0.8f, Skill) * (bCharge ? 3.f : 1.f);
	SteadyT = bScoped && Err < Good * 1.7f ? SteadyT + Dt : FMath::Max(0.f, SteadyT - Dt * 0.7f);
	const bool bMoving = S && S->Vel.Size2D() > 120.0;
	const float NeedHold = bCharge ? 0.f : bMoving ? 0.25f : FMath::Lerp(0.5f, 1.0f, Skill);
	if (SteadyT > 0.35f && !bCharge && R->BreathLeft() > 0.15f) { HoldT += Dt; H->InputShift(true); }
	else if (R->BreathLeft() < 0.08f) { H->InputShift(false); HoldT = 0.f; SteadyT = 0.f; }
	if (TriggerT < 0.f)
	{
		const bool bReady = bScoped && !R->IsBusy();
		const bool bShoot = bReady && SteadyT > (bCharge ? 0.05f : 0.45f) && HoldT >= NeedHold && Err < Good;
		if (bShoot || (bReady && AimT > (bCharge ? 1.6f : 11.f) && Err < Good * 3.f))
		{
			if (R->ChamberLoaded()) { TriggerT = 0.f; ShotsSeen = H->ShotsFired(); H->InputFire(true); }
			else { Go(EPlan::Reload); return; }
		}
	}
	else
	{
		TriggerT += Dt;
		if (TriggerT > 0.16f)
		{
			H->InputFire(false);
			++Shots;
			if (S && A) { const FDinoKill* K = H->FindKill(A); S->bWounded = K && K->Hits > 0; }
			TrailPos = S ? S->Pos : FVector::ZeroVector;
			TrailTime = -1.0;
			if (Mode == EDinoAutoPlay::Hunt) ObserveT = Rng.FRandRange(4.5f,7.5f);
			// The rifle stays at the shoulder: he keeps the scope on the animal while the bolt runs.
			Go(EPlan::AfterShot);
			H->InputAim(Rng.FRand() < 0.35f + 0.5f * Skill);
		}
	}
}

void UDinoAutoPlayer::PlanAfterShot(float Dt)
{
	Stand();
	FSeen* S = Target();
	const FVector P = S ? S->Pos : FarPoint.IsZero() ? H->Eye() + H->Look().Vector() * 5000.0 : FarPoint;
	GazeAt(P, 0.5f, 0.8f);
	if (H->ShotsFired() == ShotsSeen && PlanT > 0.4f && PlanT < 0.5f) Say(TEXT("no shot came"));
	if (H->Rifle->IsBusy() || PlanT < 1.4f) return;
	ADinoAnimal* A = S ? S->Animal.Get() : nullptr;
	const bool bDead = A && A->IsDead();
	if (Mode == EDinoAutoPlay::Shoot)
	{
		if (bDead) { Prey = nullptr; FarPoint = FVector::ZeroVector; }
		if (H->Rifle->RoundsInMagazine() == 0) { Go(EPlan::Reload); return; }
		if (Shots >= WantShots) { Shots = 0; Go(EPlan::Reload); return; }
		if (PlanT > Rng.FRandRange(1.6f, 3.f)) Go(EPlan::Search);
		return;
	}
	if (bDead && PlanT > 2.2f) { Go(EPlan::GoToBody); return; }
	if (bDead) return;
	const float D = (float)FVector::Dist2D(P, H->Feet()) * 0.01f;
	// Keep watching a visibly wounded animal. Breaking cover or seeing
	// a charge overrides this observation, regardless of the eventual wound.
	if (S && A && S->bNow && !Angry(*A) && (S->bWounded || H->FindKill(A)) && PlanT < ObserveT) return;
	if (S && S->bNow && D < 170.f) { Go(H->Rifle->ChamberLoaded() ? EPlan::Aim : EPlan::Reload); return; }
	if (PlanT > 2.4f) Go(EPlan::Trail);
}

void UDinoAutoPlayer::PlanTrail(float Dt)
{
	// To the place where the animal stood, then from drop to drop.
	FSeen* S = Target();
	ADinoAnimal* A = S ? S->Animal.Get() : nullptr;
	if (S && S->bNow && A)
	{
		if (A->IsDead()) { Go(EPlan::GoToBody); return; }
		if (PlanT > 1.5f) { Go(EPlan::Approach); return; }
	}
	Stance(0);
	const UDinoWorldFx* Fx = H->GetWorld()->GetSubsystem<UDinoWorldFx>();
	ReplanT -= Dt;
	if (ReplanT <= 0.f)
	{
		ReplanT = 1.4f;
		const FDinoBloodDrop* Next = nullptr;
		if (Fx) for (const FDinoBloodDrop& B : Fx->Blood())
		{
			// Only drops in front of him and not older than the last one he found.
			if (B.Time <= TrailTime || FVector::DistSquared2D(B.Pos, H->Feet()) > FMath::Square(1300.0)) continue;
			if (!Next || B.Time > Next->Time) Next = &B;
		}
		if (Next) { TrailTime = Next->Time; TrailPos = Next->Pos; RouteTo(TrailPos); Say(TEXT("blood")); }
		else if (!Route.Num()) { FVector To = TrailPos; if (S) To = S->Pos + S->Vel * 3.0; To.Z = DinoGame::Ground(To.X, To.Y); RouteTo(To); }
	}
	const bool bThere = FollowRoute(Dt, false);
	if (bThere)
	{
		if (!bUsedKey && H->UseNow().Kind == FDinoUse::Blood) { H->InputUse(); bUsedKey = true; PauseT = 2.6f; }
		if (PauseT > 0.f) { PauseT -= Dt; if (PauseT <= 0.f) H->InputUse(); return; }
		if (PlanT > 6.f && ReplanT < 0.3f && FVector::Dist2D(H->Feet(), TrailPos) < 300.0) { TrailPos += (S ? S->Vel.GetSafeNormal2D() : H->Look().Vector()) * 1500.0; Route.Reset(); if (PlanT > 70.f) { Go(EPlan::Search); return; } }
	}
	const FVector G = H->Feet() + (WalkDir.IsNearlyZero() ? H->Look().Vector() : WalkDir) * 420.0;
	EyeT -= Dt;
	if (EyeT <= 0.f) { EyeWhat = EyeWhat ? 0 : 1; EyeT = EyeWhat ? Rng.FRandRange(1.f, 2.2f) : Rng.FRandRange(0.8f, 1.6f); }
	GazeAt(EyeWhat ? G : G + (G - H->Feet()) * 3.0 + FVector(0, 0, 140), 2.f, 0.8f);
}

void UDinoAutoPlayer::PlanBody(float Dt)
{
	FSeen* S = Target();
	ADinoAnimal* A = S ? S->Animal.Get() : nullptr;
	if (!A) { Go(EPlan::Search); return; }
	const FVector C = DinoGame::Center(A);
	const float D = (float)FVector::Dist2D(C, H->Feet()), Reach = 150.f + 0.4f * DinoGame::Length(A);
	Stance(0);
	if (D > Reach)
	{
		ReplanT -= Dt;
		if (!Route.Num() || ReplanT <= 0.f)
		{
			ReplanT = 4.f;
			// Leave room for FollowRoute's 110 cm stopping tolerance inside the interaction radius.
			RouteTo(C + (H->Feet() - C).GetSafeNormal2D() * FMath::Max(20.f, Reach-165.f));
			UE_LOG(LogDino,Display,TEXT("auto %.2f body %.1f m, %d waypoints, reach %.1f m"),Clock,D*.01f,Route.Num(),Reach*.01f);
		}
		if (FollowRoute(Dt, D > 4300.f && H->Exertion() < (bRunKey ? .72f : .32f))) Steer((C-H->Feet()).GetSafeNormal2D(),Dt);
		WanderEyes(Dt, C, 0.75f);
		return;
	}
	Stand();
	GazeAt(C, 1.f, 0.6f);
	const FDinoKill* K = H->FindKill(A);
	if (K && K->bInspected) { Prey = nullptr; Go(EPlan::Look); return; }
	if (PlanT > 1.f && H->UseNow().Kind == FDinoUse::Animal && StanceT <= 0.f) { StanceT = 1.f; H->InputUse(); }
}

void UDinoAutoPlayer::PlanReload(float Dt)
{
	Stand();
	const UDinoRifleComponent* R = H->Rifle;
	const bool bFull = R->RoundsInMagazine() + (R->ChamberLoaded() ? 1 : 0) >= 5 || (R->RoundsInMagazine() >= 4);
	const FVector Hands = H->Eye() + FRotator(-14.f, H->Look().Yaw, 0.f).Vector() * 400.0;
	if (Mode == EDinoAutoPlay::Reload)
	{
		// A full rifle has nothing to load: first a few shots, then the reload, then a look at the rifle.
		if (bFull && Shots < 3 && !bUsedKey) { WantShots = 3; }
		if (!bUsedKey && Shots < WantShots && WantShots == 3)
		{
			const FVector Far = H->Eye() + FRotator(-2.f, LastGaze.Yaw, 0.f).Vector() * 9000.0;
			GazeAt(Far, 1.f, 0.7f);
			if (R->IsBusy()) { H->InputFire(false); PlanT = FMath::Min(PlanT, 0.6f); return; }
			if (PlanT > 1.6f) { H->InputFire(true); ++Shots; PlanT = 0.2f; }
			return;
		}
		H->InputFire(false);
		if (!bUsedKey && !R->IsBusy() && PlanT > 0.8f) { H->InputReload(); bUsedKey = true; PlanT = 0.2f; return; }
		WanderEyes(Dt, Hands, 0.7f);
		if (bUsedKey && !R->IsBusy() && PlanT > 5.f) { H->InputInspect(); PlanT = -9.f; }
		return;
	}
	// Lowering the scope and finishing the bolt are also busy states. Neither inserts a cartridge.
	if (R->IsBusy())
	{
		const auto State=R->RifleState();
		if (State==EDinoRifleState::ReloadStart || State==EDinoRifleState::ReloadRound || State==EDinoRifleState::ReloadEnd)
			bUsedKey=true;
		GazeAt(Hands + FVector(0, 0, 60), 2.f, 0.5f);
		return;
	}
	if (!bFull && R->RoundsCarried()>0 && !R->ChamberLoaded() && bUsedKey && PlanT>.4f) bUsedKey=false;
	if (!bUsedKey) { if (PlanT > 0.5f) { H->InputReload(); bUsedKey = true; PlanT = 0.f; } return; }
	if (PlanT > 0.8f) { bUsedKey = false; Go(Mode == EDinoAutoPlay::Shoot || Mode == EDinoAutoPlay::Hunt ? EPlan::Search : EPlan::Look); }
}

void UDinoAutoPlayer::PlanEscape(float Dt)
{
	FSeen* S = Danger();
	if (!S || !S->Animal.IsValid()) { if (PlanT > 2.5f) Go(EPlan::Search); else GazeAt(H->Eye() + H->Look().Vector() * 2000.0, 2.f, 1.f); return; }
	const FVector From = S->Pos;
	const float D = (float)FVector::Dist2D(From, H->Feet()) * 0.01f;
	Stance(0);
	// A thick tree between him and the horns.
	ReplanT -= Dt;
	if (ReplanT <= 0.f)
	{
		ReplanT = 1.2f;
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
		if (M.IsLoaded()) M.QueryTrunks(FVector2D(H->Feet().X, H->Feet().Y), 2600.f, T);
		float Best = -1e9f;
		FVector G = H->Feet() + (H->Feet() - From).GetSafeNormal2D() * 2500.0;
		for (const FDinoTrunk* X : T)
		{
			if (X->Kind > 1 || X->RadiusCm < 22.f) continue;
			const FVector B(X->Base);
			const FVector Behind = B + (B - From).GetSafeNormal2D() * (X->RadiusCm + 75.0);
			const float V = X->RadiusCm * 0.02f - (float)FVector::Dist2D(Behind, H->Feet()) / 600.f - (FVector::Dist2D(Behind, From) < FVector::Dist2D(H->Feet(), From) - 200.0 ? 2.f : 0.f);
			if (V > Best) { Best = V; G = Behind; }
		}
		Route = { G };
		RouteAt = 0;
		Goal = G;
	}
	const bool bThere = FollowRoute(Dt, true);
	if (bThere || D > 40.f) GazeAt(From, 2.f, 1.3f);
	else GazeAt(H->Feet() + WalkDir * 1000.0 + FVector(0, 0, 120), 4.f, 1.5f);
	if (bThere && PlanT > 1.f && Mode == EDinoAutoPlay::Hunt && H->Rifle->ChamberLoaded() && D < 40.f && Skill > 0.45f && FDinoStage::Free(H->Eye(), DinoGame::Chest(S->Animal.Get())) > 0.45f) Go(EPlan::Aim);
}

// ---------------------------------------------------------------- frame

void UDinoAutoPlayer::Think(float Dt)
{
	if (!H) return;
	const UDinoDirector* Dir = H->GetWorld()->GetSubsystem<UDinoDirector>();
	if (Dir && Dir->SceneTime() < 0.f) return;
	Clock += Dt;
	PlanT += Dt;
	StanceT -= Dt;
	WatchT -= Dt;
	if (WatchT <= 0.f) { Watch(0.1f - FMath::Min(0.f, WatchT)); WatchT = 0.1f; }
	const EDinoBody B = H->BodyState();
	if (B != EDinoBody::Free && B != EDinoBody::Kneel)
	{
		H->InputMove(FVector2D::ZeroVector);
		return;
	}
	if (Mode != EDinoAutoPlay::None && Plan != EPlan::Escape)
	{
		// Something comes for him: shoot when he is ready and cool, run when not.
		if (FSeen* S = Danger())
		{
			const ADinoAnimal* A = S->Animal.Get();
			const float D = (float)FVector::Dist2D(S->Pos, H->Feet()) * 0.01f;
			const bool bCharge = A && A->Mood() == EDinoMood::Attacking;
			if (bCharge && !(Plan == EPlan::Aim && D > 14.f) && Plan != EPlan::AfterShot)
			{
				if (Mode == EDinoAutoPlay::Hunt && H->Rifle->ChamberLoaded() && !H->Rifle->IsBusy() && D > 18.f && Rng.FRand() < Skill) { Prey = S->Animal; Go(EPlan::Aim); }
				else Go(EPlan::Escape);
			}
		}
	}
	if (!Wonder(Dt)) switch (Plan)
	{
	case EPlan::Walk: PlanWalk(Dt); break;
	case EPlan::Search: PlanSearch(Dt); break;
	case EPlan::Approach: PlanApproach(Dt); break;
	case EPlan::Freeze: PlanFreeze(Dt); break;
	case EPlan::Aim: PlanAim(Dt); break;
	case EPlan::AfterShot: PlanAfterShot(Dt); break;
	case EPlan::Trail: PlanTrail(Dt); break;
	case EPlan::GoToBody: PlanBody(Dt); break;
	case EPlan::Reload: PlanReload(Dt); break;
	case EPlan::Escape: PlanEscape(Dt); break;
	default:
		// He stays with his kill for a while, listens, and lets his eyes go round the edge of the wood.
		Stand();
		EdgeT -= Dt;
		if (EdgeT <= 0.f) { EdgeT = Rng.FRandRange(5.f, 9.f); HomeYaw += Rng.FRandRange(35.f, 75.f) * (Rng.FRand() < 0.75f ? 1.f : -1.f); EyeT = 0.f; }
		if (H->GetWorld()->GetTimeSeconds() - HeardTime < 5.0 || H->GetWorld()->GetTimeSeconds() - BigTime < 25.0)
		{
			HomeYaw = (float)(HeardAt - H->Eye()).Rotation().Yaw;
			EdgeT = FMath::Max(EdgeT, 9.f);
			// Bushes between him and the sound: a few steps to where he can see.
			if (const ADinoScatter* Grove = Vegetation.Get(); Grove && !Route.Num() && Clock > MoveAgain)
			{
				MoveAgain = Clock + 12.f;
				float Least = Grove->BrushInFrame(H->Eye(), HeardAt) - 0.8f;
				FVector G = FVector::ZeroVector;
				for (int32 k = 0; k < 16; ++k)
				{
					FVector Q = H->Feet() + FRotator(0.f, k * 45.f, 0.f).Vector() * (k < 8 ? 350.0 : 650.0);
					Q.Z = DinoGame::Ground(Q.X, Q.Y);
					TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
					FDinoWorldMap::Get().QueryTrunks(FVector2D(Q.X, Q.Y), 110.f, T);
					if (T.Num() || FDinoWorldMap::Get().WaterDepth(Q.X, Q.Y) > 40.f) continue;
					const float C = Grove->BrushInFrame(Q + FVector(0, 0, 165), HeardAt) + 2.f * (1.f - FDinoStage::Free(Q + FVector(0, 0, 165), HeardAt));
					if (C < Least) { Least = C; G = Q; }
				}
				if (!G.IsZero()) RouteTo(G);
			}
		}
		if (Route.Num() && FollowRoute(Dt, false)) Route.Reset();
		WanderEyes(Dt, H->Eye() + FRotator(1.f, HomeYaw, 0.f).Vector() * 4000.0, 0.7f);
		if (PlanT > 55.f && Mode == EDinoAutoPlay::Hunt) { bUsedKey = false; Go(H->Rifle->RoundsInMagazine() < 3 ? EPlan::Reload : EPlan::Search); }
		break;
	}
	MoveHand(Dt);

	// Eight directions, as the keys give them.
	FVector2D Key = FVector2D::ZeroVector;
	if (!WalkDir.IsNearlyZero())
	{
		const float Rel = FRotator::NormalizeAxis((float)WalkDir.Rotation().Yaw - H->Look().Yaw);
		const float Q = FMath::RoundToFloat(Rel / 45.f) * 45.f;
		Key = FVector2D(FMath::RoundToFloat(FMath::Cos(FMath::DegreesToRadians(Q)) * 1.2f), FMath::RoundToFloat(FMath::Sin(FMath::DegreesToRadians(Q)) * 1.2f));
	}
	H->InputMove(Key);
	if (Plan != EPlan::Aim) H->InputShift(bRunKey && !WalkDir.IsNearlyZero());
}
