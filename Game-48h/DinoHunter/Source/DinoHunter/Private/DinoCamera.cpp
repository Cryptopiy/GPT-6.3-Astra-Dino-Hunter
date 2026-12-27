#include "DinoCamera.h"
#include "DinoAnimal.h"
#include "DinoBallistics.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoLaunchParams.h"
#include "DinoGameUtil.h"
#include "DinoWorldMap.h"
#include "DinoScatter.h"
#include "EngineUtils.h"
#include "Camera/CameraComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

// ---------------------------------------------------------------- path files

bool FDinoCameraPath::Load(const FString& File, const FTransform& Frame)
{
	FString Text;
	TSharedPtr<FJsonObject> J;
	if (File.IsEmpty() || !FFileHelper::LoadFileToString(Text, *File) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J)
	{
		UE_LOG(LogDino, Error, TEXT("Cannot read the camera path '%s'"), *File);
		return false;
	}
	FString Space = TEXT("view");
	J->TryGetStringField(TEXT("space"), Space);
	J->TryGetBoolField(TEXT("loop"), bLoop);
	J->TryGetBoolField(TEXT("ease"), bEase);
	J->TryGetBoolField(TEXT("above_ground"), bAboveGround);
	double D = 0.0;
	if (J->TryGetNumberField(TEXT("handheld"), D)) Handheld = (float)D;
	const bool bView = Space.Equals(TEXT("view"), ESearchCase::IgnoreCase);
	auto Vec = [](const TSharedPtr<FJsonObject>& O, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!O->TryGetArrayField(Key, A) || A->Num() < 3) return false;
		Out = FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), (*A)[2]->AsNumber());
		return true;
	};
	Keys.Reset();
	const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
	if (!J->TryGetArrayField(TEXT("keys"), List)) return false;
	for (const TSharedPtr<FJsonValue>& V : *List)
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		FKey K{ 0.f, FVector::ZeroVector, FVector(1000, 0, 0), 60.f, 0.f, 0.f };
		if (Keys.Num()) { K = Keys.Last(); K.T += 5.f; }
		if (O->TryGetNumberField(TEXT("t"), D)) K.T = (float)D;
		FVector P;
		const bool bPos = Vec(O, TEXT("pos"), P);
		if (bPos) K.Pos = bView ? Frame.TransformPosition(P * 100.0) : P;
		if (O->TryGetNumberField(TEXT("eye"), D)) K.Pos.Z = DinoGame::Ground(K.Pos.X, K.Pos.Y) + D * (bView ? 100.0 : 1.0);
		FVector R;
		if (Vec(O, TEXT("look"), P)) K.Look = bView ? Frame.TransformPosition(P * 100.0) : P;
		else if (Vec(O, TEXT("rot"), R))
		{
			const FVector Dir = FRotator(R.X, R.Y, 0).Vector() * 5000.0;
			K.Look = K.Pos + (bView ? Frame.TransformVectorNoScale(Dir) : Dir);
			K.Roll = (float)R.Z;
		}
		if (O->TryGetNumberField(TEXT("fov"), D)) K.Fov = (float)D;
		if (O->TryGetNumberField(TEXT("focus"), D)) K.Focus = (float)D * 100.f;
		if (O->TryGetNumberField(TEXT("roll"), D)) K.Roll = (float)D;
		Keys.Add(K);
	}
	Keys.StableSort([](const FKey& A, const FKey& B) { return A.T < B.T; });
	return Keys.Num() > 0;
}

void FDinoCameraPath::Eval(float T, FVector& Pos, FVector& Look, float& Fov, float& Focus, float& Roll) const
{
	const int32 N = Keys.Num();
	const float Len = Length();
	if (bLoop && Len > 0.f) T = FMath::Fmod(T, Len);
	else if (bEase && Len > 0.f)
	{
		// Leaves the first key and reaches the last one without a jerk: quadratic ramps of up to two seconds.
		const float R = FMath::Min(2.f, Len * 0.3f), V = Len / (Len - R);
		T = FMath::Clamp(T, 0.f, Len);
		T = T < R ? 0.5f * V * T * T / R : T > Len - R ? Len - 0.5f * V * FMath::Square(Len - T) / R : V * (T - 0.5f * R);
	}
	int32 i = 0;
	while (i + 2 < N && Keys[i + 1].T <= T) ++i;
	const int32 j = FMath::Min(i + 1, N - 1);
	const FKey& A = Keys[i];
	const FKey& B = Keys[j];
	const float H = FMath::Max(1e-3f, B.T - A.T), U = FMath::Clamp((T - A.T) / H, 0.f, 1.f);
	// Hermite segments with finite-difference tangents respect uneven key times.
	auto Tangent = [&](int32 k, auto Get)
	{
		const int32 a = FMath::Max(0, k - 1), b = FMath::Min(N - 1, k + 1);
		const float Dt = FMath::Max(1e-3f, Keys[b].T - Keys[a].T);
		return (Get(Keys[b]) - Get(Keys[a])) / Dt;
	};
	auto Curve = [&](auto Get) { return FMath::CubicInterp(Get(A), Tangent(i, Get) * H, Get(B), Tangent(j, Get) * H, U); };
	Pos = Curve([](const FKey& K) { return K.Pos; });
	Look = Curve([](const FKey& K) { return K.Look; });
	Fov = Curve([](const FKey& K) { return K.Fov; });
	Focus = FMath::Lerp(A.Focus, B.Focus, U);
	Roll = Curve([](const FKey& K) { return K.Roll; });
	if (bAboveGround) Pos.Z = FMath::Max(Pos.Z, (double)DinoGame::Ground(Pos.X, Pos.Y) + 25.0);
}

// ---------------------------------------------------------------- actor

ADinoAnimal* ADinoCamera::Target() const { return Subject.Get(); }
void ADinoCamera::Retarget(ADinoAnimal* A) { Subject = A; }

ADinoCamera::ADinoCamera()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;   // after the animals have moved
	Lens = CreateDefaultSubobject<UCameraComponent>(TEXT("Lens"));
	RootComponent = Lens;
	Lens->SetConstraintAspectRatio(false);
	BulletMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Bullet"));
	BulletMesh->SetupAttachment(Lens);
	BulletMesh->SetUsingAbsoluteLocation(true);
	BulletMesh->SetUsingAbsoluteRotation(true);
	BulletMesh->SetUsingAbsoluteScale(true);
	BulletMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BulletMesh->SetVisibility(false);
}

void ADinoCamera::Apply(const FVector& P, const FRotator& R, float InFov, float InFocus, float Fstop)
{
	SetActorLocationAndRotation(P, R);
	Lens->SetFieldOfView(FMath::Clamp(InFov, 1.5f, 120.f));
	FPostProcessSettings& PP = Lens->PostProcessSettings;
	const bool bDof = InFocus > 0.f && Fstop > 0.f;
	PP.bOverride_DepthOfFieldFocalDistance = PP.bOverride_DepthOfFieldFstop = PP.bOverride_DepthOfFieldSensorWidth = bDof;
	PP.DepthOfFieldFocalDistance = bDof ? InFocus : 0.f;
	PP.DepthOfFieldFstop = Fstop;
	PP.DepthOfFieldSensorWidth = 24.9f;
}

FVector2D ADinoCamera::Handheld(float Amp) const
{
	const double S = GetWorld()->GetTimeSeconds();
	return FVector2D(DinoGame::Noise(S * 0.37, 40 + NoiseSeed) + 0.35f * DinoGame::Noise(S * 1.7, 60 + NoiseSeed),
		DinoGame::Noise(S * 0.43, 80 + NoiseSeed) + 0.35f * DinoGame::Noise(S * 1.9, 100 + NoiseSeed)) * Amp;
}

FVector ADinoCamera::KeepClear(const FVector& In, float MinH) const
{
	FVector P = In;
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (!M.IsLoaded()) { P.Z = FMath::Max(P.Z, (double)MinH); return P; }
	TArray<const FDinoTrunk*, TInlineAllocator<64>> Q;
	M.QueryTrunks(FVector2D(P.X, P.Y), 60.f, Q);
	for (const FDinoTrunk* X : Q)
	{
		if (P.Z > X->Base.Z + X->HeightCm + 20.f) continue;
		FVector2D D(P.X - X->Base.X, P.Y - X->Base.Y);
		const double L = FMath::Max(1.0, D.Size()), R = X->RadiusCm + 45.0;
		if (L < R) { P.X = X->Base.X + D.X / L * R; P.Y = X->Base.Y + D.Y / L * R; }
	}
	P.Z = FMath::Max3(P.Z, (double)M.Height(P.X, P.Y) + MinH, (double)M.Water(P.X, P.Y) + 20.0);
	return P;
}

void ADinoCamera::Operate(float Dt, const FVector& At, float Freq, float Damp, float Dead)
{
	const FRotator Want = (At - Pos).Rotation();
	float Ey = FRotator::NormalizeAxis(Want.Yaw - Rot.Yaw), Ep = FRotator::NormalizeAxis(Want.Pitch - Rot.Pitch);
	auto Soft = [Dead](float E) { const float A = FMath::Abs(E); return A <= Dead ? 0.15f * E : FMath::Sign(E) * (A - 0.85f * Dead); };
	Ey = Soft(Ey);
	Ep = Soft(Ep);
	const float W = UE_TWO_PI * Freq;
	// Substeps keep the spring stable at any frame time.
	const int32 N = FMath::Max(1, FMath::CeilToInt(Dt * W * 4.f));
	const float H = Dt / N;
	const float Y0 = Rot.Yaw, P0 = Rot.Pitch;
	float Dy = 0.f, Dp = 0.f;
	for (int32 i = 0; i < N; ++i)
	{
		YawV += (W * W * (Ey - Dy) - 2.f * Damp * W * YawV) * H;
		PitchV += (W * W * (Ep - Dp) - 2.f * Damp * W * PitchV) * H;
		Dy += YawV * H;
		Dp += PitchV * H;
	}
	Rot.Yaw = FRotator::NormalizeAxis(Y0 + Dy);
	Rot.Pitch = FMath::Clamp(P0 + Dp, -88.f, 88.f);
}

void ADinoCamera::Tick(float Dt)
{
	Super::Tick(Dt);
	if (Mode == EDinoShot::None) return;
	if (Mode != EDinoShot::Showcase || !bHoldShowcase) T += Dt;
	BulletMesh->SetVisibility(Mode == EDinoShot::Bullet && !bBulletDone && BulletEnd < 0.f);
	switch (Mode)
	{
	case EDinoShot::Path: TickPath(Dt); break;
	case EDinoShot::Follow: TickFollow(Dt); break;
	case EDinoShot::Orbit: TickOrbit(Dt); break;
	case EDinoShot::Bullet: TickBullet(Dt); break;
	case EDinoShot::Trophy: TickTrophy(Dt); break;
	case EDinoShot::Showcase: TickShowcase(Dt); break;
	default: break;
	}
}

// ---------------------------------------------------------------- free path

bool ADinoCamera::StartPath(const FString& File, const FTransform& Frame, float Stretch)
{
	Path = FDinoCameraPath();
	if (!Path.Load(File, Frame)) return false;
	PathRate = Stretch > 0.1f && Path.Length() > 0.f ? Path.Length() / Stretch : 1.f;
	Mode = EDinoShot::Path;
	T = 0.f;
	bCut = true;
	TickPath(0.f);
	return true;
}

void ADinoCamera::TickPath(float Dt)
{
	FVector P, L;
	float F, Fo, Ro;
	Path.Eval(T * PathRate, P, L, F, Fo, Ro);
	FRotator R = (L - P).Rotation();
	const FVector2D S = Handheld(Path.Handheld * F / 60.f);
	R.Yaw += S.X;
	R.Pitch += S.Y;
	R.Roll = Ro;
	Apply(P, R, F, Fo, Fo > 0.f ? 4.f : 0.f);
}

// ---------------------------------------------------------------- follow

namespace
{
	ADinoAnimal* Rival(const ADinoAnimal& A)
	{
		if (A.Species!=EDinoSpecies::Pachycephalosaurus || A.IsDead() || FMath::Abs(A.Command.SidePressure)<.02f) return nullptr;
		ADinoAnimal* Other = nullptr;
		double Best = FMath::Square(385.);
		for (TActorIterator<ADinoAnimal> It(A.GetWorld()); It; ++It)
		{
			ADinoAnimal* B = *It;
			if (B==&A || B->Species!=A.Species || B->IsDead() || B->Command.SidePressure*A.Command.SidePressure>=0.f) continue;
			const double D = FVector::DistSquared(A.Motion().Pos,B->Motion().Pos);
			if (D < Best) { Other=B; Best=D; }
		}
		return Other;
	}

	// Treat shrubs as an obstruction to the lens, even though their leaves
	// are not solid. A low branch or a single rock over the near eye matters
	// more to a long-lens shot than a little cover at belly height.
	float FollowCover(const FVector& P, const ADinoAnimal& A, const ADinoScatter* Brush, const FDinoWorldMap& Map)
	{
		const FVector C = DinoGame::Center(&A);
		const FVector Eye = A.Motion().EyePos.IsNearlyZero() ? DinoGame::Head(&A) : A.Motion().EyePos;
		const float Hard = .78f*Map.SightBlock(P,Eye) + .61f*Map.SightBlock(P,C);
		if (!Brush || Hard > 1.f) return Hard;
		const float Near = .56f*Brush->BrushInFrame(P,Eye) + .32f*Brush->BrushInFrame(P,C);
		return Hard + FMath::Min(2.f, Near);
	}
}

bool ADinoCamera::FindSpot(const ADinoAnimal& A, FVector& Out)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const ADinoAnimal* B = Partner.Get();
	const FVector C = B ? .5*(DinoGame::Center(&A)+DinoGame::Center(B)) : DinoGame::Center(&A);
	const FVector F = DinoGame::Feet(&A);
	const float L = DinoGame::Length(&A), H = DinoGame::HipHeight(&A);
	// During a shove the facing at the start of the closing step still
	// points at the other animal. Plan for the common tangent a second later.
	const float Face = B && A.Command.bFaceTarget ? A.Command.FaceYawDeg : (float)DinoGame::Forward(&A).Rotation().Yaw;
	const FVector Tangent = FRotator(0.f,Face,0.f).Vector();
	const FVector Meet = B ? .5*(F+DinoGame::Feet(B)) : F;
	const FVector Sun = UDinoEnvSubsystem::State(this).SunDir;
	FVector Hunter(1e9);
	if (const UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) if (Ev->Hunter.bPresent) Hunter = Ev->Hunter.Feet;
	const FVector Ahead = SubjectV.GetClampedToMaxSize(600.0) * (B ? 1.35 : 2.6);
	TActorIterator<ADinoScatter> It(GetWorld());
	const ADinoScatter* Brush = It ? *It : nullptr;
	float Best = -1e9f;
	bool bFound = false;
	for (int32 i = 0; i < (B ? 92 : 72); ++i)
	{
		const float Az = (B ? Rng.FRandRange(49.f,78.f) : Rng.FRandRange(18.f,125.f)) * (Rng.FRand()<.5f ? -1.f : 1.f);
		const float D = Rng.FRandRange(FMath::Max(640.f, 1.62f * L), FMath::Max(1350.f, (B ? 3.24f : 4.12f) * L));
		const FVector Dir = FRotator(0.f, Face + Az, 0.f).Vector();
		FVector P = (B ? Meet+Tangent*150. : F+Ahead*.5) + Dir*D;
		// In tall cover allow the field camera to look down into a clearing.
		const float Eye = i%4==0 ? Rng.FRandRange(190.f,266.f) :
			FMath::Min(Rng.FRandRange(108.f,185.f), FMath::Max(98.f,H*1.18f));
		if (M.IsLoaded() && !M.InsidePlayable(P.X,P.Y,500.f)) continue;
		P.Z = DinoGame::Ground(P.X,P.Y) + Eye;
		float S = Rng.FRandRange(0.f,.18f);
		if (M.IsLoaded())
		{
			if (M.WaterDepth(P.X,P.Y)>45.f || FVector::DistSquared2D(KeepClear(P,40.f),P)>1.) continue;
			const float Hard = M.SightBlock(P,C);
			S -= .65f*Hard + .65f*M.SightBlock(P,C+Ahead);
			S -= .50f*M.Undergrowth(P.X,P.Y) * (Eye<130.f ? 1.f : .53f);
			if (Eye>195.f) S -= .10f;
			if (B) S -= .25f*FMath::Abs(P.Z - Meet.Z - 1.05f*H)/H;
			if (S+.5f < Best) continue;
			const float Obscured = FollowCover(P,A,Brush,M);
			S -= 2.25f * Obscured;
			if (B && S+.5f>Best) S -= 1.92f * FollowCover(P,*B,Brush,M);
			if (B && S+.5f>Best)
			{
				// Look slightly across the two shoulders so both profiles
				// read independently instead of stacking one over the other.
				// Moss, rocks and the inside trunk of a fork can hide the feet
				// as both contestants step forward into their new stance.
				for (const float Advance : {35.f,212.f,392.f})
				{
					const FVector Track = Meet+Tangent*Advance;
					const FVector Toe(Track.X,Track.Y,DinoGame::Ground(Track.X,Track.Y)+H*.27f);
					const FVector Bill = Toe + FVector(0.,0.,H*.84);
					S -= .76f*M.SightBlock(P,Toe) + 1.31f*M.SightBlock(P,Bill);
					if (Brush) S -= .55f*FMath::Min(2.f,Brush->BrushInFrame(P,Bill));
				}
				const FVector Both = DinoGame::Head(&A)-DinoGame::Head(B);
				const float Separation = (float)FMath::Abs(FVector::DotProduct(Both,FVector(-Dir.Y,Dir.X,0)));
				S -= .77f * (1.f-FMath::SmoothStep(.14f*H,.47f*H,Separation));
			}
		}
		S += .35f*FMath::Cos(FMath::DegreesToRadians(FMath::Abs(Az) - (B ? 63.f : 48.f)));
		S -= .3f*FMath::Max(0.f,(float)FVector::DotProduct((C-P).GetSafeNormal2D(),-Sun.GetSafeNormal2D())-.75f);
		if (FVector::Dist2D(P,Hunter)<700.0) S -= .6f;
		if (S>Best) { Best=S; Out=P; bFound=true; }
	}
	return bFound && Best > (B ? -4.35f : -2.44f);
}

void ADinoCamera::StartFollow(ADinoAnimal* A)
{
	Subject = A;
	Mode = EDinoShot::Follow;
	T = LostT = SinceSpot = 0.f;
	Partner = A ? Rival(*A) : nullptr;
	CheckCoverAt = CoverPenalty = 0.f;
	bFramePair = false;
	SubjectV = FVector::ZeroVector;
	if (!A) return;
	LastSubject = DinoGame::Center(A);
	SubjectV = A->Motion().Velocity;
	if (!FindSpot(*A, Pos)) Pos = KeepClear(LastSubject + DinoGame::Forward(A) * DinoGame::Length(A) * 1.6 + FVector(0, 0, 60), 120.f);
	Goal = LastSubject;
	Rot = (Goal - Pos).Rotation();
	YawV = PitchV = FovV = 0.f;
	Focus = (float)FVector::Dist(Pos, Goal);
	Fov = 0.f;
	bCut = true;
	TickFollow(0.f);
}

void ADinoCamera::TickFollow(float Dt)
{
	ADinoAnimal* A = Subject.Get();
	if (!A) { Apply(Pos, Rot, FMath::Max(10.f, Fov), 0.f, 0.f); return; }
	const FVector C = DinoGame::Center(A);
	const FVector Hd = A->Motion().EyePos.IsNearlyZero() ? DinoGame::Head(A) : A->Motion().EyePos;
	const float L = DinoGame::Length(A), Ht = DinoGame::HipHeight(A);
	if (Dt > 0.f)
	{
		SubjectV = FMath::Lerp(SubjectV, (C - LastSubject) / Dt, FMath::Min(1.f, Dt * 3.f));
		LastSubject = C;
	}
	SinceSpot += Dt;
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (M.IsLoaded() && T>=CheckCoverAt)
	{
		CheckCoverAt = T + .18f;
		ADinoAnimal* Other = Rival(*A);
		if (Other != Partner.Get())
		{
			Partner = Other;
			bFramePair = Other!=nullptr;
		}
		TActorIterator<ADinoScatter> It(GetWorld());
		const ADinoScatter* Brush = It ? *It : nullptr;
		CoverPenalty = FollowCover(Pos,*A,Brush,M);
		if (Other)
		{
			CoverPenalty = FMath::Max(CoverPenalty,FollowCover(Pos,*Other,Brush,M));
			const FVector F = .5*(DinoGame::Feet(A)+DinoGame::Feet(Other));
			const float Front = FMath::Abs(float(FVector::DotProduct(DinoGame::Forward(A),(F-Pos).GetSafeNormal2D())));
			if (Front > .826f && SinceSpot>2.8f) CoverPenalty += .87f;
			CoverPenalty += .78f*M.SightBlock(Pos,F+FVector(0,0,.32*Ht));
		}
	}
	const ADinoAnimal* B = Partner.Get();
	const float D = (float)FVector::Dist(Pos, C);

	// Framing: the whole animal with air in front of it, now and then closer on the head and the shoulder.
	const float Cycle = FMath::Fmod(T + NoiseSeed * 1.7f, 19.f);
	const bool bClose = !B && Cycle > 11.f && SubjectV.Size2D() < 220.0;
	const FVector View = (C - Pos).GetSafeNormal();
	const FVector Right = FVector::CrossProduct(FVector::UpVector, View).GetSafeNormal();
	const float Turned = (float)FMath::Abs(FVector::DotProduct(DinoGame::Forward(A), Right));
	const float Wide = FMath::Max(L * FMath::Lerp(0.42f, 1.f, Turned), Ht * 1.7f);
	const float Need = B ? FMath::Max(1.445f*L,1.51f*Wide) : bClose ? FMath::Max(L * 0.451f, Ht * 0.91f) : Wide * 1.62f;
	const float WantFov = FMath::Clamp(FMath::RadiansToDegrees(2.f * FMath::Atan(0.5f * Need / FMath::Max(200.f, D))), 4.5f, 62.f);
	FVector At = bClose ? FMath::Lerp(C, Hd, 0.89) : FMath::Lerp(C, Hd, 0.14);
	At += DinoGame::Forward(A) * L * (bClose ? .019f : .039f);
	if (B)
	{
		// Keep the leading muzzle and both domes in frame on sloping ground.
		const FVector PairCenter = .5*(C+DinoGame::Center(B));
		const FVector PairFront = .5*(Hd+DinoGame::Head(B));
		At = FMath::Lerp(PairCenter,PairFront,.21) + DinoGame::Forward(A)*(.032f*L);
	}
	// The operator sees where the animal goes and leads it a little, always late.
	Goal = Dt > 0.f ? FMath::VInterpTo(Goal, At + SubjectV * 0.22f, Dt, 5.5f) : At;
	if (Fov <= 0.f) { Fov = WantFov; Rot = (Goal - Pos).Rotation(); }
	if (Dt > 0.f)
	{
		FMath::CriticallyDampedSmoothing(Fov, FovV, WantFov, 0.f, Dt, 0.9f);
		const float Busy = FMath::Clamp((float)SubjectV.Size2D() / FMath::Max(300.f, D * 0.12f), 0.f, 1.f);
		Operate(Dt, Goal, FMath::Lerp(B ? .65f : .42f, 1.15f, Busy), .78f, Fov * FMath::Lerp(B ? .025f : .05f, .015f, Busy));
		// A tripod head on soft ground: a very slow slide, never a rail.
		Pos += Right * (3.0f * Dt * (NoiseSeed & 1 ? 1.f : -1.f));
		Pos = KeepClear(Pos, 45.f);
	}
	const bool bLost = CoverPenalty > .69f;
	LostT = bLost ? LostT + Dt : FMath::Max(0.f, LostT - Dt * 2.f);
	const bool bTooFar = D > FMath::Max(3200.f, 7.5f * L), bTooNear = D < .99f * L;
	if (Dt > 0.f && SinceSpot > (bFramePair ? 1.2f : 3.75f) && (bFramePair || LostT > (B ? .8f : 1.33f) || bTooFar || bTooNear))
	{
		// A documentary cuts to another place instead of flying after the animal.
		bFramePair = false;
		FVector P;
		if (FindSpot(*A, P))
		{
			Pos = P;
			if (FParse::Param(FCommandLine::Get(),TEXT("FollowStats")))
				UE_LOG(LogDino,Display,TEXT("Follow cut %.2fs: cover %.2f, pair %d, distance %.2fm"),T,CoverPenalty,B!=nullptr,(float)FVector::Dist(Pos,C)*.01f);
			CheckCoverAt = T;
			SinceSpot = LostT = 0.f;
			Goal = At;
			Rot = (Goal - Pos).Rotation();
			Rot.Yaw += Rng.FRandRange(-1.f, 1.f) * 2.f;
			YawV = PitchV = FovV = 0.f;
			Fov = FMath::Clamp(FMath::RadiansToDegrees(2.f * FMath::Atan(0.5f * (B ? Need : Wide*1.62f) / FMath::Max(200.f, (float)FVector::Dist(Pos, C)))), 4.5f, 62.f);
			Focus = (float)FVector::Dist(Pos, C);
			bCut = true;
		}
		else SinceSpot = 2.f;
	}
	Focus = FMath::FInterpTo(Focus, (float)FVector::Dist(Pos, bClose ? Hd : FMath::Lerp(C, Hd, 0.4)), Dt, 2.4f);
	const FVector2D S = Handheld(0.05f + 0.006f * Fov);
	FRotator R = Rot;
	R.Yaw += S.X;
	R.Pitch += S.Y;
	Apply(Pos, R, Fov, Focus, 5.6f);
}

// ---------------------------------------------------------------- orbit

void ADinoCamera::StartOrbit(ADinoAnimal* A, float StartYaw)
{
	Subject = A;
	Mode = EDinoShot::Orbit;
	T = Radius = 0.f;
	Yaw0 = StartYaw;
	Side = Rng.FRand() < 0.5f ? -1.f : 1.f;
	bCut = true;
	if (A) { Goal = DinoGame::Center(A); Yaw0 += (float)DinoGame::Forward(A).Rotation().Yaw + 40.f * Side; }
	TickOrbit(0.f);
}

void ADinoCamera::TickOrbit(float Dt)
{
	ADinoAnimal* A = Subject.Get();
	if (!A) return;
	const float L = DinoGame::Length(A), H = DinoGame::HipHeight(A);
	const FVector C = FMath::Lerp(DinoGame::Center(A), DinoGame::Head(A), 0.12);
	Goal = Dt > 0.f ? FMath::VInterpTo(Goal, C, Dt, 3.5f) : C;
	const float Yaw = Yaw0 + Side * 7.f * T;
	const FVector Dir = FRotator(0.f, Yaw, 0.f).Vector();
	const float Want = L * 0.98f + 220.f;
	float R = Want;
	const float Up = H * (0.35f + 0.22f * FMath::Sin(T * 0.21f));
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (M.IsLoaded())
	{
		// Trees between the lens and the animal: come closer, never inside of them.
		FVector Hit, N;
		EDinoSurface S;
		const FVector From = Goal + Dir * L * 0.5f;
		if (M.Raycast(From, Goal + Dir * (Want + 60.f) + FVector(0, 0, Up), Hit, N, S)) R = FMath::Clamp((float)FVector::Dist2D(Goal, Hit) - 70.f, L * 0.55f, Want);
	}
	Radius = Radius <= 0.f ? R : FMath::FInterpTo(Radius, R, Dt, R < Radius ? 3.5f : 0.8f);
	Pos = KeepClear(Goal + Dir * Radius + FVector(0, 0, Up), 35.f);
	const FRotator Look = (Goal - Pos).Rotation();
	const FVector2D S = Handheld(0.12f);
	Apply(Pos, Look + FRotator(S.Y, S.X, 0.f), 52.f, (float)FVector::Dist(Pos, Goal) - L * 0.1f, 4.f);
}

// ---------------------------------------------------------------- showcase views

void ADinoCamera::StartShowcase(ADinoAnimal* A, float Az, float Dist, float Height, int32 Part, float Drift, float InFov, bool bInCut, float Duration, bool bRear)
{
	Subject = A;
	Show = { Az, Dist, Height, Drift, InFov, Duration, Az, Part, bRear };
	T = CheckCoverAt = CoverPenalty = 0.f;
	Mode = EDinoShot::Showcase;
	if (bInCut) { bCut = true; Fov = 0.f; }
	TickShowcase(0.f);
}

void ADinoCamera::ReframeShowcase()
{
	if (Mode != EDinoShot::Showcase) return;
	T = 0.f;
	Fov = 0.f;
	Show.Az = Show.StartAz;
	bCut = true;
	TickShowcase(0.f);
}

void ADinoCamera::TickShowcase(float Dt)
{
	ADinoAnimal* A = Subject.Get();
	if (!A) return;
	const float L = DinoGame::Length(A), H = DinoGame::HipHeight(A);
	FVector Fw = DinoGame::Forward(A), Fe = DinoGame::Feet(A);
	const FVector Base = DinoGame::Center(A);
	if (A->IsDead() && A->Motion().bDown)
	{
		// In physics the actor origin is no longer a point on the ground.
		// Follow the new axis of the spine as the animal turns onto its flank.
		const FVector Axis = A->BonePos(TEXT("head")) - A->BonePos(TEXT("tail_04"));
		if (Axis.SizeSquared2D()>FMath::Square(.12*L)) Fw=Axis.GetSafeNormal2D();
		Fe = FVector(Base.X,Base.Y,DinoGame::Ground(Base.X,Base.Y));
	}
	FVector At = Base;
	if (Show.Part == 1) At = DinoGame::Head(A);
	else if (Show.Part == 2) At = Fe + FVector(0, 0, H * 0.22f);
	else if (Show.Part == 3) At = Fe - Fw * L * 0.38f + FVector(0, 0, H * 0.7f);
	const float Yaw = (float)Fw.Rotation().Yaw + Show.Az + Show.Drift * T;
	// Frame the full body including the frill and tail, taking the sensor aspect into account.
	const float SideOn = FMath::Abs(FMath::Sin(FMath::DegreesToRadians(Show.Az+Show.Drift*T)));
	const float LensTan = FMath::Max(.16f,FMath::Tan(FMath::DegreesToRadians(Show.Fov*.5f)));
	float Back = Show.Dist * L;
	if (!Show.Part)
	{
		const float Width = L*(.38f+.62f*SideOn);
		Back = FMath::Max3(Back, Width*.72f/LensTan+L*.30f, H*1.73f/LensTan);
		if (A->Species==EDinoSpecies::Triceratops) At += Fw*(L*.056f);
		if (A->Species==EDinoSpecies::Pachycephalosaurus && !A->IsDead() && A->Test.IsEmpty()
			&& Show.Height >= .7f && SideOn>.84f)
		{
			Back *= .877f;
			At = Fe - Fw*(.059*L) + FVector(0.,0.,.70*H);
		}
		if (A->Species==EDinoSpecies::Parasaurolophus && !A->IsDead())
		{
			// A tall crested animal can double the height of its silhouette in
			// one breath. Leave room both for the crown and the grounded toes.
			const double Top = Show.bRear ? Fe.Z + 2.44*H : FMath::Max(Fe.Z + 1.50*H, DinoGame::Head(A).Z + .38*H);
			// Aim at the hips for a stationary rise. Head travel changes the
			// silhouette, while the feet and the orbit radius stay put.
			if (Show.bRear) At = Fe - Fw*(.035*L);
			const double Bottom = Fe.Z - .09*H;
			At.Z = .5*(Top+Bottom);
			Back = FMath::Max(Back, float((Top-Bottom)*1.12 / LensTan + L*.15));
			if (!Show.bRear)
			{
				// At a head-on angle the crest is nearer to the lens than
				// the belly by almost half the body length.
				const float Front = FMath::Max(0.f,FMath::Cos(FMath::DegreesToRadians(Show.Az+Show.Drift*T)));
				Back += .33f*L*Front*Front;
				At.Z += H*.091f*Front*Front;
			}
		}
	}
	else if (Show.Part==1)
	{
		// One true detail shot, then let the viewer see the silhouette of the whole
		// skull (including horn tips and frill) when browsing and drinking.
		const bool Detail = Show.Dist <= .36f && FMath::Abs(Show.Az) > 60.f;
		const bool Browsing = Show.Height <= .46f;
		float Portrait = .96f;
		if (A->Species == EDinoSpecies::Triceratops) Portrait = Browsing ? 1.38f : 1.26f;
		if (A->Species == EDinoSpecies::Parasaurolophus) Portrait = Browsing ? 1.23f : 1.09f;
		if (A->Species == EDinoSpecies::TRex) Portrait = Browsing ? .88f : .665f;
		if (A->Species == EDinoSpecies::Ankylosaurus) Portrait = Browsing ? 1.36f : 1.12f;
		if (A->Species == EDinoSpecies::Deinonychus) Portrait = Browsing ? .88f : .54f;
		if (A->Species == EDinoSpecies::Pachycephalosaurus)
		{
			Portrait = Browsing ? .86f : .567f;
			// Aim at the centre of the cheek, not the attachment to the neck.
			if (!A->Motion().EyePos.IsNearlyZero())
				At = A->Motion().EyePos + A->Motion().HeadDir*(.027*H) - FVector(0.,0.,.022*H);
		}
		Back = FMath::Max(Back, H*(Detail ? .62f : Portrait)/LensTan);
		if (A->Species == EDinoSpecies::Parasaurolophus)
			At += Fw*(L*.012f) + FVector(0.,0.,(Browsing ? -.085f : .042f)*H);
		if (!Detail && A->Species==EDinoSpecies::Triceratops)
			At += Fw*(.03f*L) + FVector(0,0,(Browsing ? -.075f : .065f)*H);
	}
	else if (Show.Part==2) Back = FMath::Max(Back, H*2.15f);
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const bool bLowProfile = A->Species==EDinoSpecies::Pachycephalosaurus && !Show.Part && A->Test.IsEmpty()
		&& !A->IsDead() && Show.Height >= .7f;
	const float Low = Show.Part==2 ? 60.f : bLowProfile ? 66.f : 130.f;
	const auto Station = [&](float Angle)
	{
		FVector W = At + FRotator(0.f, Angle, 0.f).Vector() * Back;
		const float Clearance = Low + ((Show.Part==2 || bLowProfile) ? 45.f : 77.f)*Map.Undergrowth(W.X,W.Y);
		const double Lift = (A->IsDead() && A->Motion().bDown) ? FMath::Max(.98*H,FMath::Min(260.,1.40*H)) : H*Show.Height;
		W.Z = FMath::Max(Fe.Z + Lift,(double)Map.Water(W.X,W.Y) + Low);
		return KeepClear(W, Clearance);
	};
	FVector Want = Station(Yaw);
	if (Dt <= 0.f && Map.IsLoaded())
	{
		TActorIterator<ADinoScatter> It(GetWorld());
		const ADinoScatter* Cover = It ? *It : nullptr;
		const auto Obstruction = [&](const FVector& P)
		{
			float Score = Map.SightBlock(P,At);
			TArray<const FDinoTrunk*,TInlineAllocator<64>> NearTrees;
			// A trunk can stand well clear of a portrait while one of its
			// branches crosses both eyes. Check the entire foreground cone.
			const FVector Ray = At-P;
			const double Ray2 = FMath::Max(1.,Ray.SizeSquared2D());
			Map.QueryTrunks(FVector2D(P + Ray*.5),.5f*FMath::Sqrt(Ray2)+720.f,NearTrees);
			for (const FDinoTrunk* Tree : NearTrees)
			{
				if (Tree->HeightCm < 215.f || P.Z > Tree->Base.Z + Tree->HeightCm) continue;
				const double R = FMath::Max(125.f, .82f*Tree->CrownRadiusCm + 50.f);
				const double D = FVector::Dist2D(P,FVector(Tree->Base));
				if (D<R) Score += .7f + 2.5f*(1.f-D/R);
				if (Tree->Kind>1 || Tree->CrownRadiusCm<54.f) continue;
				const FVector Q = FVector(Tree->Base)-P;
				const double U = FMath::Clamp((Q.X*Ray.X+Q.Y*Ray.Y)/Ray2,0.,1.);
				const double Height = Ray.Z*U-Q.Z;
				const double Reach = Tree->HeightCm;
				const double Root = Tree->Kind==1 ? .28 : Tree->RadiusCm<13.f ? .055 : .10;
				if (Height < Root*Reach-105. || Height > Reach+55.) continue;
				const double Cone = FMath::Clamp((1.-Height/Reach)*1.5,.20,1.);
				const double Margin = Show.Part==1 ? FMath::Max(72.,.29*H) : 36.;
				const double Radius = Tree->CrownRadiusCm*Cone + Margin + FMath::Min(74.,U*H*.24);
				const double Overlap = 1.-(Q-U*Ray).SizeSquared2D()/FMath::Square(Radius);
				if (Overlap > 0.) Score += float(Overlap) * (Show.Part==1 ? 2.6f : 1.25f);
			}
			if (!Show.Part)
			{
				Score += .8f*Map.SightBlock(P,DinoGame::Head(A));
				Score += .55f*Map.SightBlock(P,Fe - Fw*L*.36 + FVector(0.,0.,.61*H));
				Score += .36f*Map.SightBlock(P,Fe + FVector(0.,0.,.25*H));
			}
			if (Cover)
			{
				Score += Cover->BrushInFrame(P,At);
				if (!Show.Part) Score += .5f * Cover->BrushInFrame(P,DinoGame::Head(A));
			}
			return Score + 0.15f*Map.Undergrowth(P.X,P.Y);
		};
		const auto CostOverShot = [&](float Angle)
		{
			const float Sweep = Show.Drift * Show.Duration;
			const int32 N = FMath::Clamp(FMath::CeilToInt(FMath::Abs(Sweep) / 4.f), 2, 8);
			float Worst = 0.f, Sum = 0.f;
			for (int32 I=0; I<=N; ++I)
			{
				const float Cost = Obstruction(Station(Angle + Sweep * float(I)/N));
				Sum += Cost;
				Worst = FMath::Max(Worst,Cost);
			}
			return 1.2f*Worst + Sum/(N+1);
		};
		float Penalty = CostOverShot(Yaw), Shift = 0.f;
		for (float Offset : {-7.f,7.f,-15.f,15.f,-24.f,24.f,-38.f,38.f,-55.f,55.f,80.f,-80.f,168.f})
		{
			if (Penalty < 0.18f) break;
			const FVector Alternative = Station(Yaw + Offset);
			const float Cost = CostOverShot(Yaw+Offset) + .005f*FMath::Abs(Offset);
			if (Cost < Penalty) { Penalty = Cost; Want = Alternative; Shift = Offset; }
		}
		Show.Az += Shift;
		// If a tree forced the next station to the far side of the animal,
		// a linear ease between stations would pass through it.
		if (Fov > 0.f && FVector::DotProduct((Pos-At).GetSafeNormal2D(),
			(Want-At).GetSafeNormal2D()) < .42)
		{
			bCut = true;
			Fov = 0.f;
		}
	}
	// Drift along a flank can bring a boulder between cuts. Lift clear before
	// it intersects the lens, including the first metre ignored in long sight tests.
	if (Map.IsLoaded())
	{
		TArray<const FDinoTrunk*,TInlineAllocator<64>> Rocks;
		Map.QueryTrunks(FVector2D(Want),320.f,Rocks);
		const FVector Along = (At-Want).GetSafeNormal2D();
		for (const FDinoTrunk* R : Rocks)
		{
			const FVector Delta = FVector(R->Base) - Want;
			const double Distance = FVector::DotProduct(Delta,Along);
			if (Distance < -R->RadiusCm || Distance > 290.f || R->HeightCm > 310.f) continue;
			if ((Delta-Along*Distance).SizeSquared2D() > FMath::Square(R->RadiusCm+32.f)) continue;
			Want.Z = FMath::Max(Want.Z, R->Base.Z + R->HeightCm + 50.0);
		}
	}
	// Follow translation without lag; the damped orbit should respond only
	// to changes in framing. At a gallop one quarter second is two metres.
	if (Dt>0.f && !LastSubject.IsZero())
	{
		FVector Step = Fe-LastSubject;
		Step.Z = 0.;
		Step = Step.GetClampedToMaxSize(1900.f*Dt);
		Pos += Step;
		Goal += Step;
	}
	LastSubject = Fe;
	const bool bFirst = Fov <= 0.f || Dt <= 0.f;
	if (bFirst && Fov <= 0.f) { Pos = Want; Goal = At; Fov = Show.Fov; Focus = (float)FVector::Dist(Pos, At); }
	else
	{
		const float Ease = FMath::Clamp(T / 1.2f, 0.15f, 1.f);
		Pos = FMath::VInterpTo(Pos, Want, Dt, 3.4f * Ease);
		Goal = FMath::VInterpTo(Goal, At, Dt, (Show.Part==1 ? 7.5f : 5.2f) * Ease);
		Fov = FMath::FInterpTo(Fov, Show.Fov, Dt, 1.6f * Ease);
	}
	// The place is chosen at the cut, but a walking animal carries the camera on: leaves in front of the lens end the shot.
	if (Dt > 0.f && !bRecutting && Map.IsLoaded() && T >= CheckCoverAt)
	{
		CheckCoverAt = T + .25f;
		TActorIterator<ADinoScatter> It(GetWorld());
		const auto Hidden = [&]() { return (It ? It->BrushInFrame(Pos,Goal) : 0.f) + Map.SightBlock(Pos,Goal); };
		const float Was = Hidden();
		CoverPenalty = Was > .8f ? CoverPenalty + .25f : 0.f;
		if (CoverPenalty > .45f)
		{
			CoverPenalty = 0.f;
			const FVector OldPos = Pos, OldGoal = Goal;
			const float OldFov = Fov, OldFocus = Focus, OldAz = Show.Az, OldHeight = Show.Height;
			TGuardValue<bool> Once(bRecutting, true);
			float Now = Was;
			for (float Lift : {0.f, .5f, 1.f})
			{
				if (Lift > 0.f && Show.Part) break;   // a portrait from above ends in the back of the animal
				Show.Az = OldAz;
				Show.Height = OldHeight + Lift*FMath::Max(1.f, 180.f/H);
				Fov = 0.f;
				TickShowcase(0.f);
				Now = Hidden();
				if (Now < .5f*Was) break;
			}
			if (Now < .5f*Was)
			{
				bCut = true;
				CheckCoverAt = T + 2.5f;
				UE_LOG(LogDino, Display, TEXT("Showcase recut %.2fs: cover %.2f to %.2f"), T, Was, Now);
				return;
			}
			Pos = OldPos; Goal = OldGoal; Fov = OldFov; Focus = OldFocus; Show.Az = OldAz; Show.Height = OldHeight;
			CheckCoverAt = T + 1.f;
		}
	}
	Pos = KeepClear(Pos, Low);
	Focus = FMath::FInterpTo(Focus, (float)FVector::Dist(Pos, At) - (Show.Part ? 0.f : H * 0.25f), Dt, 5.f);
	const FVector2D S = Handheld(0.08f);
	Apply(Pos, (Goal - Pos).Rotation() + FRotator(S.Y, S.X, 0.f), Fov, Focus, Show.Part ? 4.f : 5.6f);
}

// ---------------------------------------------------------------- trophy

void ADinoCamera::StartTrophy(ADinoAnimal* A, const FVector& FromEye)
{
	Subject = A;
	Mode = EDinoShot::Trophy;
	T = 0.f;
	const FVector C = DinoGame::Center(A), Hd = DinoGame::Head(A);
	const float L = DinoGame::Length(A);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	// Evaluate both flanks, giving the head and the chest separate sightlines.
	// Keep the lens above the grass and leave room for the open inspection slip.
	const bool Slip = FDinoLaunchParams::Get().bHUD;
	float Best = -1e9f;
	FVector Out = (Hd - C).GetSafeNormal2D();
	if (Out.IsNearlyZero()) Out = DinoGame::Forward(A);
	TActorIterator<ADinoScatter> It(GetWorld());
	const ADinoScatter* Cover = It ? *It : nullptr;
	for (int32 i = -8; i <= 8; ++i)
	{
		if (FMath::Abs(i)<3) continue;
		const FVector D = Out.RotateAngleAxis(i * 14.f, FVector::UpVector);
		FVector P = C + D * (L * (Slip ? 1.38f : 1.02f) + 32.f);
		P.Z = FMath::Max(DinoGame::Ground(P.X, P.Y) + 184.0, FMath::Max(Hd.Z,C.Z) + 0.62 * DinoGame::HipHeight(A));
		P = KeepClear(P, 150.f);
		float S = -0.38f * FMath::Abs(FMath::Abs(i) - 5) - (i > 0 ? .35f : 0.f) - 0.00015f * (float)FVector::Dist2D(P, FromEye);
		if (Cover) S -= 1.8f * Cover->BrushInFrame(P,Hd) + Cover->BrushInFrame(P,C);
		if (M.IsLoaded())
		{
			S -= 4.5f * M.SightBlock(P, Hd) + 3.5f * M.SightBlock(P, C);
			S -= M.Undergrowth(P.X, P.Y);
			const FVector Fg = FMath::Lerp(P, Hd, 0.32);
			S -= 0.8f * M.Undergrowth(Fg.X, Fg.Y);
			if (Fg.Z < M.Height(Fg.X, Fg.Y) + 72.f) S -= 2.f;
		}
		if (S > Best) { Best = S; Pos = P; Side = i < 0 ? -1.f : 1.f; }
	}
	const FVector Right = FVector::CrossProduct(FVector::UpVector, C - Pos).GetSafeNormal();
	Goal = FMath::Lerp(Hd, C, 0.75) + Right * (Slip ? 0.245 * L : 0.);
	Focus = (float)FVector::Dist(Pos, Hd);
	TickTrophy(0.f);
}

void ADinoCamera::TickTrophy(float Dt)
{
	ADinoAnimal* A = Subject.Get();
	if (!A) return;
	const FVector C = DinoGame::Center(A), Hd = DinoGame::Head(A);
	const FVector Right = FVector::CrossProduct(FVector::UpVector, C - Pos).GetSafeNormal();
	// Damped dolly movement stops even when the player studies the card for minutes.
	const float Drift = FMath::Exp(-T * 0.15f);
	Pos += (Right * (Side * 8.f) + FVector(0, 0, 2.4f)) * (Dt * Drift);
	Pos = KeepClear(Pos, 148.f);
	const float Margin = FDinoLaunchParams::Get().bHUD ? DinoGame::Length(A) * 0.245f : 0.f;
	const FVector Look = FMath::Lerp(Hd, C, 0.78 - 0.045 * (1.0 - Drift)) + Right * Margin;
	Goal = FMath::VInterpTo(Goal, Look, Dt, 1.2f);
	Focus = FMath::FInterpTo(Focus, (float)FVector::Dist(Pos, Hd), Dt, 2.f);
	const FVector2D S = Handheld(0.10f);
	Apply(Pos, (Goal - Pos).Rotation() + FRotator(S.Y, S.X, 0.f), 60.f, Focus, 4.5f);
}

// ---------------------------------------------------------------- bullet

void ADinoCamera::StartBullet(uint32 Id, ADinoAnimal* Victim)
{
	Subject = Victim;
	BulletId = Id;
	BulletEnd = -1.f;
	bBulletDone = false;
	Mode = EDinoShot::Bullet;
	T = 0.f;
	bCut = true;
	if (!BulletMesh->GetStaticMesh())
	{
		// The rifle's own projectile when it exists, otherwise ours.
		for (const TCHAR* P : { TEXT("/Game/Rifle/SM_Bullet.SM_Bullet"), TEXT("/Game/UI/Game/SM_Bullet.SM_Bullet") })
		{
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, P, nullptr, LOAD_NoWarn | LOAD_Quiet)) { BulletMesh->SetStaticMesh(M); break; }
		}
	}
	if (const FDinoShotRecord* S = DinoGame::Shot(this, Id)) { BulletPos = S->Muzzle; BulletDir = S->Dir; }
	Rot = BulletDir.Rotation();
	TickBullet(0.f);
}

void ADinoCamera::TickBullet(float Dt)
{
	const FDinoShotRecord* S = DinoGame::Shot(this, BulletId);
	if (!S) { bBulletDone = true; return; }
	if (S->bFlying)
	{
		BulletPos = S->Pos;
		if (S->Velocity.SizeSquared() > 1.0) BulletDir = S->Velocity.GetSafeNormal();
	}
	else if (BulletEnd < 0.f)
	{
		BulletEnd = T;
		BulletPos = S->bHitAnimal ? S->Hit.Entry : S->Pos;
	}
	const FRotator Want = BulletDir.Rotation();
	Rot = Dt > 0.f ? FMath::RInterpTo(Rot, Want, Dt, 9.f) : Want;
	const FVector F = Rot.Vector(), R = FRotationMatrix(Rot).GetUnitAxis(EAxis::Y), U = FRotationMatrix(Rot).GetUnitAxis(EAxis::Z);
	FVector P;
	float Fv = 46.f;
	if (BulletEnd < 0.f)
	{
		// Close behind and beside it; the target grows over the ogive.
		const float In = DinoGame::MinJerk(T / 0.5f);
		P = BulletPos - F * FMath::Lerp(34.f, 19.f, In) + U * 3.6f + R * 4.2f;
		Pos = P;
	}
	else
	{
		// The camera stays back when the bullet arrives and lets the animal react.
		const float E = T - BulletEnd;
		const FVector Stop = BulletPos - F * 420.f + FVector(0, 0, 35.f);
		Pos = FMath::VInterpTo(Pos, Stop, Dt, 7.f);
		P = Pos;
		Fv = FMath::Lerp(46.f, 52.f, FMath::Min(1.f, E));
		if (E > 1.15f) bBulletDone = true;
	}
	// Never through the ground, a trunk or a bush in the way of the lens.
	P.Z = FMath::Max(P.Z, (double)DinoGame::Ground(P.X, P.Y) + 14.0);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	FVector Hit, N;
	EDinoSurface Su;
	if (M.IsLoaded() && M.Raycast(BulletPos - F * 2.f, P, Hit, N, Su)) P = Hit + (BulletPos - P).GetSafeNormal() * 6.0;
	FRotator Lk = Rot;
	const FVector2D Sh = Handheld(BulletEnd < 0.f ? 0.25f : 0.12f);
	Lk.Yaw += Sh.X;
	Lk.Pitch += Sh.Y - 1.2f;
	if (BulletEnd >= 0.f) Lk = FMath::Lerp(Lk, (BulletPos - P).Rotation() + FRotator(Sh.Y, Sh.X, 0), 0.8f);
	Apply(P, Lk, Fv, BulletEnd < 0.f ? 60.f : (float)FVector::Dist(P, BulletPos), BulletEnd < 0.f ? 11.f : 5.6f);
	BulletMesh->SetWorldLocationAndRotation(BulletPos, FQuat(BulletDir.Rotation()) * FRotator(0.f, 0.f, T * 900.f).Quaternion());
}
