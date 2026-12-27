#include "Capture/DinoCameraDirector.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Capture/DinoCapture.h"
#include "Components/SkeletalMeshComponent.h"
#include "Dino/Dinosaur.h"
#include "Dino/DinoBodyModel.h"
#include "DinoHunterModule.h"
#include "Dom/JsonObject.h"
#include "Engine/World.h"
#include "World/WorldMap.h"
#include "Hunter/HunterEnv.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

/** Critically damped spring: soft start, soft stop, no overshoot. Time = seconds to come most of the way. Stable for any Dt. */
template <typename T, typename V>
static void Spring(T& X, V& Speed, const T& Goal, float Time, float Dt)
{
	const float W = 2.f / FMath::Max(Time, 0.01f), E = FMath::Exp(-W * Dt);
	const V D = X - Goal;
	const V K = (Speed + D * W) * Dt;
	Speed = (Speed - K * W) * E;
	X = Goal + (D + K) * E;
}

static float Noise(float X) { return FMath::PerlinNoise1D(X); }

UDinoCameraDirector* UDinoCameraDirector::Get(const UObject* C)
{
	const UWorld* W = C ? C->GetWorld() : nullptr;
	return W ? W->GetSubsystem<UDinoCameraDirector>() : nullptr;
}

void UDinoCameraDirector::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	FRandomStream R(P.Seed ? P.Seed : FMath::Rand());
	Phase = R.FRandRange(0.f, 500.f);
	Side = R.FRand() < 0.5f ? -1.f : 1.f;
	if (P.Scene == EDinoScene::Showcase) { FStop = 4.f; Handheld = 0.5f; }
	if (!P.CamPath.IsEmpty())
	{
		FString Error;
		if (!LoadPath(P.CamPath, Error)) UE_LOG(LogDino, Error, TEXT("[Camera] %s: %s"), *P.CamPath, *Error);
	}
	if (P.Has(TEXT("Camera"))) SetMode(P.Camera);
}

void UDinoCameraDirector::SetMode(EDinoCamera InMode)
{
	if (InMode == Mode) return;
	Mode = InMode;
	BackAt = -1;
	Restart();
}

void UDinoCameraDirector::SetModeFor(EDinoCamera InMode, float Seconds)
{
	if (InMode != Mode) { const EDinoCamera Old = BackAt >= 0 ? BackMode : Mode; SetMode(InMode); BackMode = Old; }
	BackAt = GetWorld()->GetTimeSeconds() + Seconds;
}

void UDinoCameraDirector::Restart() { bFresh = true; Time = 0; }

void UDinoCameraDirector::SetSubject(AActor* Actor)
{
	if (Subject.Get() == Actor) return;
	const bool bFirst = !Subject.IsValid();
	Subject = Actor;
	if (!Actor) return;
	FVector O, E;
	Actor->GetActorBounds(true, O, E, false);
	if (E.IsNearlyZero()) Actor->GetActorBounds(false, O, E, false);
	Radius = FMath::Clamp(float(E.Size()), 30.f, 900.f);
	if (const ADinosaur* D = Cast<ADinosaur>(Actor))
	{
		if (D->Model())
			Radius = D->Model()->LengthM * D->Who.Size * 59.f;
	}
	if (bFirst) Restart();
}

void UDinoCameraDirector::FindSubject()
{
	const EDinoSpecies Want = FDinoSceneParams::Get().Species;
	FVector Eye = FVector::ZeroVector;
	FRotator R;
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController()) PC->GetPlayerViewPoint(Eye, R);
	AActor* Best = nullptr;
	double BestScore = DBL_MAX;
	auto Consider = [&](AActor* A, bool bRight, bool bAlive)
	{
		const double Score = FVector::Dist(A->GetActorLocation(), Eye) + (bRight ? 0 : 1e8) + (bAlive ? 0 : 1e9);
		if (Score < BestScore) { BestScore = Score; Best = A; }
	};
	for (TActorIterator<ADinosaur> It(GetWorld()); It; ++It) Consider(*It, Want == EDinoSpecies::None || It->Who.Species == Want, It->IsAlive());
	if (!Best)   // test maps and props: any actor tagged with a species name
	{
		for (TActorIterator<AActor> It(GetWorld()); It; ++It)
			for (int32 i = 0; i < int32(EDinoSpecies::None); ++i)
				if (It->ActorHasTag(FName(LexToString(EDinoSpecies(i))))) Consider(*It, Want == EDinoSpecies::None || int32(Want) == i, true);
	}
	if (Best) SetSubject(Best);
}

FVector UDinoCameraDirector::SubjectCentre() const
{
	const AActor* A = Subject.Get();
	if (!A) return Centre;
	if (const ADinosaur* D = Cast<ADinosaur>(A)) return D->ChestLocation();
	FVector O, E;
	A->GetActorBounds(true, O, E, false);
	return E.IsNearlyZero() ? A->GetActorLocation() : O;
}

static FCollisionQueryParams Trace(const AActor* Ignore)
{
	FCollisionQueryParams P(SCENE_QUERY_STAT(DinoCamera), false, Ignore);
	return P;
}

float UDinoCameraDirector::GroundZ(const FVector& At, float Default) const
{
	// from a little above the camera, so tree crowns and rock overhangs stay out of it
	FHitResult H;
	const FVector Up(0, 0, 300), Down(0, 0, 20000);
	if (GetWorld()->LineTraceSingleByObjectType(H, At + Up, At - Down, FCollisionObjectQueryParams(ECC_WorldStatic), Trace(Subject.Get())) && !H.bStartPenetrating) return H.ImpactPoint.Z;
	if (GetWorld()->LineTraceSingleByObjectType(H, At + FVector(0, 0, 20000), At - Down, FCollisionObjectQueryParams(ECC_WorldStatic), Trace(Subject.Get()))) return H.ImpactPoint.Z;
	return Default;
}

float UDinoCameraDirector::Blocked(const FVector& Cam, const FVector& Target) const
{
	const FCollisionObjectQueryParams Obj(ECC_WorldStatic);
	const FCollisionQueryParams Q = Trace(Subject.Get());
	float B = 0.f;
	if (GetWorld()->OverlapAnyTestByObjectType(Cam, FQuat::Identity, Obj, FCollisionShape::MakeSphere(70.f), Q)) B += 1.5f;
	const FVector Dir = (Target - Cam).GetSafeNormal(), Right = FVector::CrossProduct(FVector::UpVector, Dir).GetSafeNormal();
	const FVector End = Target - Dir * Radius * 0.6f;
	const float Off[] = { 0.f, -0.45f, 0.45f };
	for (int32 i = 0; i < 3; ++i)
	{
		FHitResult H;
		if (GetWorld()->LineTraceSingleByObjectType(H, Cam, End + Right * Radius * Off[i], Obj, Q)) B += i ? 0.4f : 1.f;
	}
	return B;
}

void UDinoCameraDirector::Aim(float Dt, const FVector& From, const FVector& Target, FMinimalViewInfo& V, float Softness)
{
	const FRotator Want = (Target - From).Rotation();
	if (bFresh) { AimAngles = FVector2D(Want.Pitch, Want.Yaw); AimVel = FVector2D::ZeroVector; }
	const FVector2D Goal(AimAngles.X + FRotator::NormalizeAxis(Want.Pitch - AimAngles.X), AimAngles.Y + FRotator::NormalizeAxis(Want.Yaw - AimAngles.Y));
	Spring(AimAngles, AimVel, Goal, Softness, Dt);
	V.Location = From;
	V.Rotation = FRotator(FMath::Clamp(AimAngles.X, -85.0, 85.0), AimAngles.Y, 0);
}

/** Hands: slow drift, breathing, a little tremor. In degrees of the picture, so a long lens does not shake more than a wide one. */
void UDinoCameraDirector::Shake(float, FMinimalViewInfo& V)
{
	if (Handheld <= 0.f) return;
	const float T = float(Time) + Phase, K = Handheld * V.FOV / 50.f;
	const float P = 0.42f * Noise(T * 0.23f) + 0.17f * Noise(T * 0.9f + 40.f) + 0.035f * Noise(T * 4.1f + 80.f) + 0.07f * FMath::Sin(T * 1.55f);
	const float Y = 0.50f * Noise(T * 0.19f + 120.f) + 0.18f * Noise(T * 0.8f + 160.f) + 0.035f * Noise(T * 3.7f + 200.f);
	const float R = 0.45f * Noise(T * 0.15f + 240.f) + 0.10f * Noise(T * 0.7f + 280.f);
	V.Rotation += FRotator(P * K, Y * K, R * K);
	V.Location += FRotationMatrix(V.Rotation).TransformVector(FVector(1.5f * Noise(T * 0.3f + 320.f), 2.5f * Noise(T * 0.27f + 360.f), 1.4f * Noise(T * 0.33f + 400.f) + 0.6f * FMath::Sin(T * 1.55f + 0.6f))) * Handheld;
}

bool UDinoCameraDirector::Orbit(float Dt, FMinimalViewInfo& V)
{
	if (!Subject.IsValid()) return false;
	V.FOV = 38.f;
	const ADinosaur* D = Cast<ADinosaur>(Subject.Get());
	FVector Real = SubjectCentre();
	FVector Speed = Subject->GetVelocity();
	if (D)
	{
		// Track the hips for framing: the chest alone crops a long tail.
		const FVector Pelvis = D->BoneWorld(TEXT("hips")).GetLocation();
		Real = FMath::Lerp(Real, Pelvis, 0.79);
		if (D->IsAlive()) Real.Z -= FMath::Clamp((Real.Z - D->GetActorLocation().Z) * .14, 0., 48.);
		Speed = D->IsAlive() ? D->CurrentVelocity : FVector::ZeroVector;
	}
	if (bFresh)
	{
		Centre = Real; CentreVel = Speed;
		Yaw = Subject->GetActorRotation().Yaw + Side * 40.f; YawVel = 0;
		Height = 0; HeightVel = 0;
	}
	// A conventional half-second spring lags four metres at 8 m/s.
	// Compensate its group delay with observed root speed, then bound
	// lag during abrupt direction changes to the composition margin.
	const float Lag = 0.17f;
	Spring(Centre, CentreVel, Real + Speed * FMath::Max(0.f,Lag - Dt*.5f), Lag, Dt);
	Centre = Real + (Centre - Real).GetClampedToMaxSize(Radius * .126);
	const float Start = FMath::SmoothStep(0.f, 2.5f, float(Time));
	Yaw += Side * 14.f * Start * (1.f + 0.25f * Noise(float(Time) * 0.2f + Phase)) * Dt;
	const float Dist = Radius / FMath::Tan(FMath::DegreesToRadians(V.FOV * 0.5f)) * 1.05f;
	FVector C = Centre + FRotator(0, Yaw, 0).Vector() * Dist;
	C.Z = Centre.Z + Radius * (0.29f + 0.155f * FMath::Sin(float(Time) * 0.21f + Phase));
	const float Floor = FMath::Max(0.f, GroundZ(C, C.Z - 1000.f) + 60.f - float(C.Z));
	if (bFresh) Height = Floor;
	Spring(Height, HeightVel, Floor, 0.6f, Dt);
	C.Z += FMath::Max(Height, Floor);
	Aim(Dt, C, Centre, V, 0.125f);
	return true;
}

bool UDinoCameraDirector::Follow(float Dt, FMinimalViewInfo& V)
{
	AActor* A = Subject.Get();
	if (!A) return false;
	V.FOV = 46.f;
	const FVector Real = SubjectCentre();
	const ADinosaur* D = Cast<ADinosaur>(A);
	const FVector Speed = D ? (D->IsAlive() ? D->CurrentVelocity : FVector::ZeroVector) : A->GetVelocity();
	if (bFresh) { Centre = Real; CentreVel = Speed; YawVel = 0; NextLook = 0; }
	Spring(Centre, CentreVel, Real + Speed * FMath::Max(0.f,.22f - Dt*.5f), .22f, Dt);
	Centre = Real + (Centre - Real).GetClampedToMaxSize(Radius * .22);

	// where a person would like to stand: behind and beside, wandering a little
	const float Heading = Speed.Size2D() > 60.f ? Speed.Rotation().Yaw : A->GetActorRotation().Yaw;
	const float Base = Heading + 180.f - Side * (38.f + 22.f * Noise(float(Time) * 0.08f + Phase));
	const float Dist = FMath::Max(Radius * 1.9f, 220.f) * (1.f + 0.12f * Noise(float(Time) * 0.11f + Phase + 50.f)) + FMath::Min(float(Speed.Size2D()) * 0.25f, 250.f);
	const float Eye = FMath::Clamp(Radius * 0.55f, 60.f, 210.f);
	auto Spot = [&](float Y)
	{
		FVector C = Centre + FRotator(0, Y, 0).Vector() * Dist;
		C.Z = GroundZ(FVector(C.X, C.Y, Centre.Z), Centre.Z - Radius) + Eye;
		float Wz = 0, Wd = 0; FVector Wf; if (FHunterEnv::Water(GetWorld(), C, Wz, Wd, Wf)) C.Z = FMath::Max(C.Z, double(Wz) + 70.0);   // over deep water the bed is no floor for a camera
		return C;
	};
	NextLook -= Dt;
	if (bFresh || NextLook <= 0.f)
	{
		// look around: the free place nearest to the wanted one, not far from where the camera is
		float Best = FLT_MAX;
		const float From = bFresh ? Base : Yaw;
		for (int32 i = 0; i <= 14; ++i)
		{
			const float Y = Base + (i % 2 ? 1.f : -1.f) * ((i + 1) / 2) * 13.f;
			const float Cost = Blocked(Spot(Y), Centre) * 60.f + FMath::Abs(FRotator::NormalizeAxis(Y - Base)) * 0.6f + FMath::Abs(FRotator::NormalizeAxis(Y - From)) * 0.4f;
			if (Cost < Best) { Best = Cost; YawGoal = Y; }
			if (i == 0 && Cost < 12.f) break;
		}
		NextLook = 0.3f;
	}
	if (bFresh) { Yaw = YawGoal; Pos = Spot(Yaw); Vel = CentreVel; }
	const float Goal = Yaw + FRotator::NormalizeAxis(YawGoal - Yaw);
	Spring(Yaw, YawVel, Goal, 1.6f, Dt);

	FVector Next = Pos;
	Spring(Next, Vel, Spot(Yaw) + Speed * .21, 0.42f, Dt);
	// walk around trunks and rocks instead of through them
	FVector Step = Next - Pos;
	for (int32 i = 0; i < 3 && !Step.IsNearlyZero(0.01); ++i)
	{
		FHitResult H;
		if (!GetWorld()->SweepSingleByObjectType(H, Pos, Pos + Step, FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeSphere(35.f), Trace(A)) || H.bStartPenetrating) { Pos += Step; break; }
		Pos += Step * FMath::Max(0.f, H.Time - 0.02f);
		Step = FVector::VectorPlaneProject(Step * (1.f - H.Time), H.ImpactNormal);
		Vel = FVector::VectorPlaneProject(Vel, H.ImpactNormal);
	}
	Pos.Z = FMath::Max(Pos.Z, double(GroundZ(Pos, Pos.Z - 1000.f) + 45.f));

	const FVector Ahead = FRotator(0, Heading, 0).Vector() * Radius * 0.35f;
	Aim(Dt, Pos, Centre + Ahead * .48, V, 0.173f);
	return true;
}

// ---------------------------------------------------------------------------------------------------------------- path from a file

static bool ReadVec(const TSharedPtr<FJsonObject>& O, const TCHAR* Name, FVector& Out)
{
	const TArray<TSharedPtr<FJsonValue>>* A;
	if (!O->TryGetArrayField(Name, A) || A->Num() < 2) return false;
	for (int32 i = 0; i < 3; ++i) Out[i] = A->IsValidIndex(i) ? (*A)[i]->AsNumber() : 0.0;
	return true;
}

bool UDinoCameraDirector::LoadPath(const FString& File, FString& Error)
{
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *File)) { Error = TEXT("no such file"); return false; }
	TSharedPtr<FJsonObject> O;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Reader, O) || !O.IsValid()) { Error = TEXT("not a json: ") + Reader->GetErrorMessage(); return false; }
	return ReadPath(O, Error);
}

bool UDinoCameraDirector::ReadPath(const TSharedPtr<FJsonObject>& O, FString& Error)
{
	const TArray<TSharedPtr<FJsonValue>>* List;
	if (!O->TryGetArrayField(TEXT("keys"), List) || List->IsEmpty()) { Error = TEXT("\"keys\" is missing or empty"); return false; }
	Keys.Reset();
	FString S;
	double Num;
	bPathLookSubject = O->TryGetStringField(TEXT("look_at"), S) && S == TEXT("subject");
	bPathGround = O->TryGetStringField(TEXT("height"), S) && S == TEXT("ground");
	bPathTracking = O->TryGetStringField(TEXT("space"), S) && S == TEXT("tracking");
	bPathRelative = bPathTracking || (O->TryGetStringField(TEXT("space"), S) && S == TEXT("subject"));
	bPathLoop = false; O->TryGetBoolField(TEXT("loop"), bPathLoop);
	bPathLook = false;
	if (O->TryGetNumberField(TEXT("handheld"), Num)) Handheld = float(Num);
	if (O->TryGetNumberField(TEXT("fstop"), Num)) FStop = float(Num);
	for (const TSharedPtr<FJsonValue>& V : *List)
	{
		const TSharedPtr<FJsonObject> K = V->AsObject();
		FPathKey Key = { Keys.Num() ? Keys.Last().T + 1.0 : 0.0, FVector::ZeroVector, FVector::ZeroVector, FVector::ZeroVector, Keys.Num() ? Keys.Last().Fov : 50.f };
		if (!K.IsValid() || !ReadVec(K, TEXT("pos"), Key.Pos)) { Error = FString::Printf(TEXT("key %d has no \"pos\": [x, y, z]"), Keys.Num()); Keys.Reset(); return false; }
		K->TryGetNumberField(TEXT("t"), Key.T);
		if (Keys.Num() && Key.T <= Keys.Last().T) { Error = FString::Printf(TEXT("key %d: \"t\" must grow"), Keys.Num()); Keys.Reset(); return false; }
		ReadVec(K, TEXT("rot"), Key.Rot);
		if (ReadVec(K, TEXT("look"), Key.Look)) bPathLook = true;
		if (K->TryGetNumberField(TEXT("fov"), Num)) Key.Fov = FMath::Clamp(float(Num), 2.f, 150.f);
		if (Keys.Num()) for (int32 i = 0; i < 3; ++i) Key.Rot[i] = Keys.Last().Rot[i] + FRotator::NormalizeAxis(Key.Rot[i] - Keys.Last().Rot[i]);   // the short way round
		Keys.Add(Key);
	}
	Restart();
	return true;
}

/** Hermite spline through the keys with their own times; speed is continuous, the ends start and stop softly. */
template <typename T, typename F>
static T Sample(const F& Get, int32 Num, const TArray<double>& T_, double X)
{
	if (Num == 1 || X <= T_[0]) return Get(0);
	if (X >= T_[Num - 1]) return Get(Num - 1);
	int32 i = 0;
	while (i < Num - 2 && X >= T_[i + 1]) ++i;
	auto Tangent = [&](int32 k) -> T
	{
		if (k == 0 || k == Num - 1) return Get(k) * 0.f;
		const double A = T_[k] - T_[k - 1], B = T_[k + 1] - T_[k];
		return ((Get(k) - Get(k - 1)) * float(B / A) + (Get(k + 1) - Get(k)) * float(A / B)) * float(1.0 / (A + B));
	};
	const double H = T_[i + 1] - T_[i];
	const float U = float((X - T_[i]) / H), U2 = U * U, U3 = U2 * U;
	return Get(i) * (2 * U3 - 3 * U2 + 1) + Tangent(i) * float((U3 - 2 * U2 + U) * H) + Get(i + 1) * (3 * U2 - 2 * U3) + Tangent(i + 1) * float((U3 - U2) * H);
}

bool UDinoCameraDirector::Free(float Dt, FMinimalViewInfo& V)
{
	if (Keys.IsEmpty())
	{
		// no path given: a slow walk forward from where the player stands
		APlayerController* PC = GetWorld()->GetFirstPlayerController();
		if (!PC) return false;
		if (bFresh)
		{
			UE_LOG(LogDino, Warning, TEXT("[Camera] -Camera=Free without a usable -CamPath: walking slowly forward"));
			FVector L; FRotator R;
			if (APawn* Pawn = PC->GetPawn()) { L = Pawn->GetPawnViewLocation(); R = Pawn->GetViewRotation(); } else PC->GetPlayerViewPoint(L, R);
			Pos = L; AimAngles = FVector2D(0, R.Yaw); Height = float(L.Z) - GroundZ(L, L.Z - 160.f);
		}
		Pos += FRotator(0, AimAngles.Y, 0).Vector() * 45.f * FMath::SmoothStep(0.f, 2.f, float(Time)) * Dt;
		V.Location = FVector(Pos.X, Pos.Y, Pos.Z); V.Rotation = FRotator(AimAngles.X, AimAngles.Y, 0); V.FOV = 60.f;
		return true;
	}
	if (bPathRelative && !Subject.IsValid()) return false;
	if (bFresh)
	{
		PathBase = FTransform::Identity;
		if (bPathRelative) PathBase = FTransform(FRotator(0, Subject->GetActorRotation().Yaw, 0), Subject->GetActorLocation());
	}
	// Tracking keys are offsets from the moving animal in UE cm. Follow its motion without inheriting
	// the shake of a bone socket or snapping when the animal changes course.
	if (bPathTracking)
	{
		const AActor* A = Subject.Get();
		const ADinosaur* D = Cast<ADinosaur>(A);
		const FVector Speed = D ? (D->IsAlive() ? D->CurrentVelocity : FVector::ZeroVector) : A->GetVelocity();
		const FVector Origin = A->GetActorLocation();
		FVector Anchor = PathBase.GetLocation();
		if (bFresh)
		{
			Yaw = A->GetActorRotation().Yaw;
			YawVel = 0.f;
			Vel = Speed;
		}
		const float Want = Yaw + FRotator::NormalizeAxis(float(A->GetActorRotation().Yaw) - Yaw);
		Spring(Yaw,YawVel,Want,.55f,Dt);
		Spring(Anchor,Vel,Origin + Speed * FMath::Max(0.f,.18f-.5f*Dt),.18f,Dt);
		Anchor = Origin + (Anchor-Origin).GetClampedToMaxSize(Radius*.16f);
		PathBase = FTransform(FRotator(0,Yaw,0),Anchor);
	}
	// time runs from the first recorded frame, so a clip always starts with the first key
	double T = FDinoCapture::IsCapturing() ? FMath::Max<double>(0.0, double(FDinoCapture::Frame()) / FDinoSceneParams::Get().FPS) : Time;
	TArray<double> Times;
	for (const FPathKey& K : Keys) Times.Add(K.T);
	if (bPathLoop && Times.Last() > 0) T = FMath::Fmod(T, Times.Last());
	const int32 N = Keys.Num();
	FVector L = Sample<FVector>([&](int32 i) { return Keys[i].Pos; }, N, Times, T);
	if (bPathRelative) L = PathBase.TransformPosition(L);
	if (bPathGround)
	{
		const float G = GroundZ(FVector(L.X, L.Y, bFresh ? L.Z : Pos.Z), 0.f);
		if (bFresh) { Height = G; HeightVel = 0; }
		Spring(Height, HeightVel, G, 0.5f, Dt);      // stones and bumps do not shake the camera
		if (bPathRelative) L.Z -= PathBase.GetLocation().Z;
		L.Z += Height;
	}
	// A subject-relative path may travel several metres uphill. Keep the
	// optical centre above the actual terrain with a smooth knee, while
	// preserving authored absolute paths and avoiding canopy collisions.
	const UWorldMapSubsystem* Map = UWorldMapSubsystem::Get();
	const bool bHillside = (bPathRelative || bPathGround) && Map && Map->IsLoaded();
	auto AboveFloor = [Map](FVector& P, double Gap)
	{
		const double Limit = Map->HeightAt(FVector2D(P)) + Gap;
		const double Bend = FMath::Max(0., 1. - FMath::Abs(P.Z - Limit) / 40.);
		P.Z = FMath::Max(P.Z, Limit) + 10. * Bend * Bend;
	};
	if (bHillside) AboveFloor(L, 24.);
	Pos = L;
	V.Location = L;
	V.FOV = Sample<float>([&](int32 i) { return Keys[i].Fov; }, N, Times, T);
	if (bPathLookSubject && Subject.IsValid())
	{
		if (bFresh) { Centre = SubjectCentre(); CentreVel = FVector::ZeroVector; }
		Spring(Centre, CentreVel, SubjectCentre(), 0.3f, Dt);
		Aim(Dt, L, Centre, V, 0.3f);
	}
	else if (bPathLook)
	{
		FVector Look = Sample<FVector>([&](int32 i) { return Keys[i].Look; }, N, Times, T);
		if (bPathRelative) Look = PathBase.TransformPosition(Look);
		if (bPathGround) Look.Z += Height - (bPathRelative ? PathBase.GetLocation().Z : 0.);
		if (bHillside) AboveFloor(Look, 28.);
		V.Rotation = (Look - L).Rotation();
	}
	else
	{
		const FVector R = Sample<FVector>([&](int32 i) { return Keys[i].Rot; }, N, Times, T);
		V.Rotation = FRotator(R.X, R.Y + (bPathRelative ? PathBase.Rotator().Yaw : 0.0), R.Z);
	}
	return true;
}

// ---------------------------------------------------------------------------------------------------------------- every tick, after the animals and before the player camera manager

void UDinoCameraDirector::Tick(float Dt)
{
	Super::Tick(Dt);
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC) return;
	if (BackAt >= 0 && GetWorld()->GetTimeSeconds() >= BackAt) SetMode(BackMode);

	const bool bNeedsSubject = Mode == EDinoCamera::Orbit || Mode == EDinoCamera::Follow || (Mode == EDinoCamera::Free && (bPathLookSubject || bPathRelative)) || FStop > 0.f;
	if (bNeedsSubject && !Subject.IsValid()) FindSubject();

	FMinimalViewInfo V;
	V.FOV = 60.f;
	V.AspectRatio = 16.f / 9.f;
	V.bConstrainAspectRatio = false;
	bool bOk = false, bOwn = false;
	if (FHook* H = Hooks.Find(Mode)) bOk = (*H)(Dt, V);
	else
	{
		bOwn = true;
		if (Mode == EDinoCamera::Free) bOk = Free(Dt, V);
		else if (Mode == EDinoCamera::Orbit) bOk = Orbit(Dt, V);
		else if (Mode == EDinoCamera::Follow) bOk = Follow(Dt, V);
	}
	if (!bOk)
	{
		if (Camera && PC->GetViewTarget() == Camera) PC->SetViewTarget(PC->GetPawn() ? static_cast<AActor*>(PC->GetPawn()) : PC);
		return;
	}
	if (bOwn) Shake(Dt, V);
	bFresh = false;
	Time += Dt;

	if (!Camera)
	{
		FActorSpawnParameters S;
		S.ObjectFlags |= RF_Transient;
		S.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		Camera = GetWorld()->SpawnActor<ACameraActor>(V.Location, V.Rotation, S);
		Camera->GetCameraComponent()->bConstrainAspectRatio = false;
	}
	UCameraComponent* C = Camera->GetCameraComponent();
	Camera->SetActorLocationAndRotation(V.Location, V.Rotation);
	C->SetFieldOfView(V.FOV);
	FPostProcessSettings& PP = C->PostProcessSettings;
	PP = V.PostProcessSettings;
	C->PostProcessBlendWeight = 1.f;
	if (bOwn && FStop > 0.f && Subject.IsValid())
	{
		const float D = FMath::Max(50.f, float(FVector::Dist(V.Location, SubjectCentre())) - Radius * 0.25f);
		Focus = Focus <= 0.f ? D : FMath::Lerp(D, Focus, FMath::Exp(-Dt / 0.25f));
		PP.bOverride_DepthOfFieldFocalDistance = true; PP.DepthOfFieldFocalDistance = Focus;
		PP.bOverride_DepthOfFieldFstop = true;         PP.DepthOfFieldFstop = FStop;
		PP.bOverride_DepthOfFieldSensorWidth = true;   PP.DepthOfFieldSensorWidth = 36.f;
	}
	if (PC->GetViewTarget() != Camera) PC->SetViewTarget(Camera);
}
