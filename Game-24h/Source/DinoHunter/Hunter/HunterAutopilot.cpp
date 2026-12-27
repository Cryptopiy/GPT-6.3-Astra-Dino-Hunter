#include "Hunter/HunterAutopilot.h"
#include "Core/DinoContact.h"
#include "Hunter/HunterBallistics.h"
#include "Hunter/HunterMovement.h"
#include "Capture/DinoCapture.h"
#include "Capture/DinoSceneParams.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Dino/Dinosaur.h"
#include "DinoHunterModule.h"
#include "Fx/DinoTracks.h"
#include "Foliage/DinoForest.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
#include "Engine/World.h"
#include "Misc/CommandLine.h"

static float Wrap(float A) { return FRotator::NormalizeAxis(A); }
static FVector2D AngleTo(const FVector& From, const FVector& At) { const FRotator X = (At - From).Rotation(); return FVector2D(X.Yaw, X.Pitch); }
static FVector2D Diff(FVector2D A, FVector2D B) { return FVector2D(Wrap(float(A.X - B.X)), Wrap(float(A.Y - B.Y))); }

// ---------------------------------------------------------------------------------------------------------------- mouse

void FHunterMouse::Reset(int32 Seed) { *this = FHunterMouse(); R = FDinoRandom::Stream(TEXT("mouse"), Seed); }
void FHunterMouse::Aim(FVector2D T, FVector2D D, float H, float W) { Target = T; Drift = D; Haste = H; Width = FMath::Max(.004f, W); }

FVector2D FHunterMouse::Update(float Dt, FVector2D Now, float Fov)
{
	Clock += Dt; Pause -= Dt;
	const FVector2D Err = Diff(Target, Now); const float E = float(Err.Size());
	FVector2D Out = FVector2D::ZeroVector;
	// smooth pursuit of something that moves, a little late and never quite right
	Follow += (Drift - Follow) * FMath::Min(1.f, Dt / .18f); Out += Follow * (.93f + .05f * FMath::Sin(Clock * 1.7f)) * Dt;
	if (!bPush && Pause <= 0 && E > Width)
	{
		// one push: most of the way, with an error that grows with the length, on a slightly bent path
		const float Gain = E > 6 * Width ? R.FRandRange(.86f, 1.07f) : R.FRandRange(.78f, 1.10f);
		const FVector2D Side(-Err.Y, Err.X); PushTo = Err * Gain + Side * R.FRandRange(-.05f, .05f);
		const float Difficulty = FMath::Log2(1.f + E / Width);
		PushLen = FMath::Clamp((.13f + .085f * Difficulty) * FMath::Lerp(1.9f, .75f, Haste) * R.FRandRange(.88f, 1.15f), .10f, 2.2f);
		// nobody whips the view through 180 degrees in one go: the mouse runs out of the mat
		const float MaxStep = FMath::Lerp(34.f, 95.f, Haste) * Fov / 66.f; if (PushTo.Size() > MaxStep) PushTo *= MaxStep / PushTo.Size();
		Bow = R.FRandRange(-.07f, .07f); PushT = 0; PushDone = 0; bPush = true;
	}
	if (bPush)
	{
		PushT += Dt; const float A = FMath::Min(1.f, PushT / PushLen);
		// minimum jerk with the peak a little early, as hands do
		const float X = FMath::Pow(A, .88f), S = X * X * X * (10 - 15 * X + 6 * X * X), Step = S - PushDone; PushDone = S;
		Out += PushTo * Step + FVector2D(-PushTo.Y, PushTo.X) * Bow * (FMath::Cos(PI * A) * PI * Dt / PushLen) * .5f;
		if (A >= 1) { bPush = false; Pause = R.FRandRange(.06f, .16f) * FMath::Lerp(1.8f, .8f, Haste); }
	}
	// the hand on the mouse is never dead
	const float Tr = .0016f * Fov;
	if (bPush || R.FRand() < .35f) Out += FVector2D(R.FRandRange(-1, 1), R.FRandRange(-1, 1)) * Tr * FMath::Sqrt(Dt * 60) * (bPush ? .8f : .25f);
	return Out;
}
FVector2D FHunterMouse::Counts(FVector2D Deg, float K)
{
	Rest += Deg / FMath::Max(1e-6f, K); const FVector2D N(FMath::RoundToDouble(Rest.X), FMath::RoundToDouble(Rest.Y)); Rest -= N; return N;
}

// ---------------------------------------------------------------------------------------------------------------- set-up

EDinoAutoPlay FHunterAutopilot::FromCommandLine()
{
	FString S; if (!FParse::Value(FCommandLine::Get(), TEXT("-AutoPlay="), S)) return EDinoAutoPlay::None;
	const int64 V = StaticEnum<EDinoAutoPlay>()->GetValueByNameString(S); return V == INDEX_NONE ? EDinoAutoPlay::None : EDinoAutoPlay(V);
}
FHunterAutopilot::FHunterAutopilot(EDinoAutoPlay M) : Mode(M) { R = FDinoRandom::Stream(TEXT("autopilot")); Hand.Reset(1); }
FHunterAutopilot::~FHunterAutopilot()
{
	if (UWorld* W = World.Get()) { if (UDinoStimulusSubsystem* S = W->GetSubsystem<UDinoStimulusSubsystem>()) S->OnNoise.Remove(NoiseHandle); if (UHunterBulletSubsystem* B = W->GetSubsystem<UHunterBulletSubsystem>()) B->OnHit.Remove(ShotHandle); }
}
void FHunterAutopilot::Go(EDo D, const FString& Why)
{
	if (D != Do || Mind.IsEmpty()) { FootRoute.Reset(); SteerTimer=0; Offset=0; DoTime = 0; StopFor = 0; IdleT = 0; UE_LOG(LogDino, Display, TEXT("[autopilot] %.1f s: %s"), Clock, *Why); FHunterEnv::Event(TEXT("stage"), P, P ? P->GetActorLocation() : FVector::ZeroVector, FString::Printf(TEXT("{\"autopilot\":\"%s\"}"), *Why)); }
	if (D != EDo::Shoot && D != EDo::Setup && D != EDo::Danger) bFireKey = false;
	Do = D; Mind = Why;
}
FVector2D FHunterAutopilot::View() const { const FRotator C = P->GetControlRotation(); return FVector2D(C.Yaw, Wrap(C.Pitch)); }

// ---------------------------------------------------------------------------------------------------------------- senses

bool FHunterAutopilot::ClearLine(const FVector& Eye, const FVector& Point) const
{
	UWorld* Map = P->GetWorld();
	FVector A,B; EDinoSurface Mat;
	if (FHunterEnv::Trunk(Map, Eye, Point, A, B, Mat)) return false;
	FCollisionQueryParams Query(SCENE_QUERY_STAT(AutoLine), true, P);
	for (TActorIterator<ADinosaur> It(Map); It; ++It) Query.AddIgnoredActor(*It);
	return !Map->LineTraceTestByChannel(Eye, Point, ECC_Visibility, Query);
}

float FHunterAutopilot::Screen(const FVector& E, const FVector& Pt) const
{
	if (!ClearLine(E, Pt)) return 9.f;
	const UWorld* W = P->GetWorld(); const FVector D = Pt - E; const FVector N = D.GetSafeNormal(); const double L = FMath::Min(260., D.Size());
	float C = 1.5f * FHunterEnv::Cover(W, E, Pt) + FHunterEnv::Grass(W, E, Pt) + 2.2f * FHunterEnv::Cover(W, E, E + N * L);
	for (float A : { -15.f, 15.f }) C += .7f * FHunterEnv::Cover(W, E, E + N.RotateAngleAxis(A, FVector::UpVector) * FMath::Min(L, 200.));
	return C;
}

float FHunterAutopilot::BodyScreen(const FVector& E, const FSeen& S) const
{
	const float A = Screen(E, S.Chest); if (S.Hips.IsZero()) return A;
	const float M = (FMath::Exp(-A) * .5f + FMath::Exp(-Screen(E, S.Hips)) * .25f + FMath::Exp(-Screen(E, S.Head)) * .25f); return M < 1e-3f ? 9.f : -FMath::Loge(M);
}

bool FHunterAutopilot::FindSpot(const FVector& Target, float RMin, float RMax, float EyeH, float Toward, FVector& Out, float& OutScreen, const FSeen* Whole)
{
	const UWorld* W = P->GetWorld(); const FVector Me = P->GetActorLocation(), Fwd = (Target - Me).GetSafeNormal2D(); const double FeetZ = P->Standing().bValid ? P->Standing().Point.Z : Me.Z - 88.;
	struct FPlace { FVector X; float Cost, Screen; }; TArray<FPlace> Places;
	float Best = 1e9f; OutScreen = 9.f; const float Step = FMath::Max(140.f, (RMax - RMin) / 4.f);
	for (float Rr = RMin; Rr <= RMax + 1.f; Rr += Step) for (int32 K = 0; K < 12; ++K)
	{
		const FVector D = Fwd.RotateAngleAxis(K * 30.f + R.FRandRange(-11, 11), FVector::UpVector); FVector X = Me + D * Rr;
		float Z = float(FeetZ); FHunterEnv::HeightAt(W, X, Z);
		if (FMath::Abs(Z - FeetZ) > 60.f + .55f * Rr) continue;
		float Wz, Wd; FVector Fl; if (FHunterEnv::Water(W, FVector(X.X, X.Y, Z), Wz, Wd, Fl) && Wd > .4f) continue;
		bool bDeep = false; for (float T : { .3f, .55f, .8f }) if (!bDeep && Rr > 500.f) { const FVector M = FMath::Lerp(Me, X, T); float H = Z; FHunterEnv::HeightAt(W, M, H); bDeep = FHunterEnv::Water(W, FVector(M.X, M.Y, H), Wz, Wd, Fl) && Wd > .9f; } if (bDeep) continue;
		const FVector E(X.X, X.Y, Z + EyeH); const float S = Whole ? BodyScreen(E, *Whole) : Screen(E, Target); if (S > 6.f) continue;
		float C = S + Rr * .0011f + Toward * .45f * (1.f - float(FVector::DotProduct(D, Fwd)));
		FVector A, B; EDinoSurface M; if (FHunterEnv::Trunk(W, P->EyeLocation(), E, A, B, M)) C += .35f;
		if (FHunterEnv::Trunk(W, E - D * 60., E + D * 60., A, B, M)) C += 2.f;
		if (Whole) Places.Add({ X, C, S }); else if (C < Best) { Best = C; Out = X; OutScreen = S; }
	}
	if (Whole)
	{
		// the promising ones: he leans over there in his mind, the picture tells whether the animal is open from that place
		Places.Sort([](const FPlace& A, const FPlace& B) { return A.Cost < B.Cost; }); int32 Left = FDinoCapture::IsCapturing() ? 8 : 3; ADinosaur* D = Whole->Who.Get(); TArray<FVector> Tried;
		for (const FPlace& K : Places)
		{
			if (Left <= 0) break; if (Tried.ContainsByPredicate([&K](const FVector& T) { return FVector::Dist2D(T, K.X) < 170.; })) continue;
			Tried.Add(K.X); --Left; float Z = float(FeetZ); FHunterEnv::HeightAt(W, K.X, Z);
			const float T = D && Clock - Whole->Last < 6. ? Sight.Share(P, FVector(K.X.X, K.X.Y, Z + EyeH), D) : -1.f; const float S = T < 0 ? K.Screen : -FMath::Loge(FMath::Max(.004f, T)), C = K.Cost - K.Screen + S;
			if (C < Best) { Best = C; Out = K.X; OutScreen = S; }
		}
	}
	return Best < 1e8f;
}

// The chest is behind something: a few steps to where the eye reaches it.
bool FHunterAutopilot::Sidestep(const FSeen& Target)
{
	FVector X; float Sc; const float H = P->Stance() == EHunterStance::Crouch ? 105.f : 160.f;
	if (!FindSpot(Target.Chest, 90.f, 650.f, H, .4f, X, Sc, &Target) || Sc > FMath::Min(1.3f, ScreenNow - .3f)) return false;
	Goal = X; KeyTimer = 0.f; OnTarget = 0.f; bDecidedAim = false; NextAdjust = Clock + 9.;
	Go(EDo::Adjust, TEXT("something in the way, a few steps aside"));
	return true;
}

bool FHunterAutopilot::Visible(ADinosaur* D, FVector& Part, uint8& Parts, float& Share) const
{
	Parts = 0; Share = 0.f; const UWorld* W = P->GetWorld(); const FVector Eye = P->EyeLocation(); const bool bGlass = P->Rifle().bScoped;
	const float Half = bGlass ? P->ViewFov() * .30f : P->ViewFov() * (Do == EDo::Danger ? .75f : .5f); const FVector2D V(P->ViewRotation().Yaw, P->ViewRotation().Pitch);
	const double Far = FVector::Dist(Eye, D->GetActorLocation()); if (Far > 60000.) return false;
	if (FMath::Abs(Diff(AngleTo(Eye, D->GetActorLocation()), V).X) > Half + FMath::RadiansToDegrees(FMath::Atan2(700., Far))) return false;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(AutoSee), true, P); for (TActorIterator<ADinosaur> It(W); It; ++It) Q.AddIgnoredActor(*It);
	// chest and head first: they decide where he looks and whether there is something to shoot at
	struct FPart { FVector X; float Weight; uint8 Bit; };
	const FPart Pts[] = { { D->ChestLocation(), .24f, 1 }, { D->EyeLocation(), .15f, 2 }, { D->BoneWorld(TEXT("spine_04")).GetLocation(), .13f, 0 }, { D->BoneWorld(TEXT("neck_02")).GetLocation(), .10f, 0 },
		{ D->BoneWorld(TEXT("spine_01")).GetLocation(), .12f, 4 }, { D->BoneWorld(TEXT("hips")).GetLocation(), .12f, 4 }, { D->BoneWorld(TEXT("shin_l")).GetLocation(), .05f, 0 }, { D->BoneWorld(TEXT("tail_03")).GetLocation(), .06f, 0 }, { D->BoneWorld(TEXT("tail_06")).GetLocation(), .03f, 0 } };
	const FTruth* Real = Known(D, 1.4); float In = 0.f, Best = 0.f;
	for (const FPart& K : Pts)
	{
		const FVector2D A = Diff(AngleTo(Eye, K.X), V); if (FMath::Abs(A.X) > Half || FMath::Abs(A.Y) > Half * .62f) continue;
		In += K.Weight; FHitResult H; if (W->LineTraceSingleByChannel(H, Eye, K.X, ECC_Visibility, Q)) continue;
		FVector a, b; EDinoSurface s; if (FHunterEnv::Trunk(W, Eye, K.X, a, b, s)) continue;
		const float Open = FMath::Exp(-(1.5f * FHunterEnv::Cover(W, Eye, K.X) + FHunterEnv::Grass(W, Eye, K.X))); Share += K.Weight * Open;
		if (Open > .22f) Parts |= K.Bit;
		if (Open * (K.Weight + .1f) > Best) { Best = Open * (K.Weight + .1f); Part = K.X; }
	}
	if (bGlass && In > .3f) Share /= In;       // close up only a part of a big animal fits into the lens
	if (In <= 0.f) return false;
	// the drawn picture knows better than the list of trees
	if (Real) { Share = Real->Share; if (Best <= 0.f) Part = D->ChestLocation(); }
	return Share > (Do == EDo::Danger ? .03f : .08f);
}

bool FHunterAutopilot::CanSee(ADinosaur* D, FVector& Part, uint8& Parts, float& Opening) const
{
	Parts = 0;
	Opening = 0.f;
	const FVector Eye = P->EyeLocation();
	const float Half = P->Rifle().bScoped ? P->ViewFov() * .30f : P->ViewFov() * (Do == EDo::Danger ? .75f : .5f);    // in the scope only the lens is there
	FCollisionQueryParams Q(SCENE_QUERY_STAT(AutoSee), true, P); for (TActorIterator<ADinosaur> It(P->GetWorld()); It; ++It) Q.AddIgnoredActor(*It);
	const FVector Pts[] = { D->ChestLocation(), D->EyeLocation(), D->ChestLocation() - D->GetActorForwardVector() * 150. };
	for (int32 Index = 0; Index < 3; ++Index)
	{
		const FVector& X = Pts[Index];
		const FVector2D A = Diff(AngleTo(Eye, X), FVector2D(P->ViewRotation().Yaw, P->ViewRotation().Pitch));
		if (FMath::Abs(A.X) > Half || FMath::Abs(A.Y) > Half * .62f) continue;
		FHitResult H; if (P->GetWorld()->LineTraceSingleByChannel(H, Eye, X, ECC_Visibility, Q)) continue;
		FVector a, b; EDinoSurface s; if (FHunterEnv::Trunk(P->GetWorld(), Eye, X, a, b, s)) continue;
		const float Cover = FHunterEnv::Cover(P->GetWorld(), Eye, X);
		if (Cover > (Do == EDo::Danger ? 4.5f : 2.2f)) continue;
		if (Parts == 0) Part = X;
		Parts |= uint8(1u << Index);
		if (Mode != EDinoAutoPlay::None) return true;
		Opening += (Index == 2 ? .18f : .41f) * FMath::Max(.05f, 1.f - Cover * .47f);
	}
	return Parts != 0;
}

bool FHunterAutopilot::TakeStand()
{
	const FDinoSceneParams& Sc = FDinoSceneParams::Get(); if (Sc.Scene != EDinoScene::Hunt || int32(Sc.Species) >= DinoNumAnimals || Mode == EDinoAutoPlay::Walk || Mode == EDinoAutoPlay::Reload) return true;
	const UWorld* W = P->GetWorld(); const FVector Feet = P->Standing().bValid ? P->Standing().Point : P->GetActorLocation() - FVector(0, 0, 88);
	TArray<ADinosaur*> Herd; for (TActorIterator<ADinosaur> It(W); It; ++It) if (It->IsAlive() && It->Who.Species == Sc.Species && FVector::Dist2D(It->GetActorLocation(), Feet) < 26000.) Herd.Add(*It);
	if (!Herd.Num()) return ++StandTries > 90;
	Herd.Sort([&Feet](const ADinosaur& A, const ADinosaur& B) { return FVector::Dist2D(A.GetActorLocation(), Feet) < FVector::Dist2D(B.GetActorLocation(), Feet); }); Herd.SetNum(FMath::Min(3, Herd.Num()));
	const FVector First = Herd[0]->ChestLocation(); const double D0 = FVector::Dist2D(First, Feet);
	auto Look = [&](const FVector& F) { float M = 0; for (int32 I = 0; I < Herd.Num(); ++I) M += FMath::Max(0.f, Sight.Share(P, F + FVector(0, 0, 163), Herd[I])) * (I ? .22f : 1.f); return M / (1.f + .22f * (Herd.Num() - 1)); };
	const float Here = Look(Feet); if (Here > .62f) { UE_LOG(LogDino, Display, TEXT("[autopilot] stand: open line at the start, %.2f"), Here); return true; }
	struct FTry { FVector X; float Cost; }; TArray<FTry> Try;
	for (float Rr : { 350.f, 700.f, 1050.f, 1450.f, 1900.f }) for (int32 K = 0; K < 14; ++K)
	{
		const FVector D = FRotator(0, K * 360.f / 14 + R.FRandRange(-10, 10), 0).Vector(); FVector X = Feet + D * Rr; float Z = float(Feet.Z); if (!FHunterEnv::HeightAt(W, X, Z) || FMath::Abs(Z - Feet.Z) > 80.f + .4f * Rr) continue; X.Z = Z;
		float H1 = Z, H2 = Z; FHunterEnv::HeightAt(W, X + FVector(80, 0, 0), H1); FHunterEnv::HeightAt(W, X + FVector(0, 80, 0), H2); if (FMath::Abs(H1 - Z) > 45.f || FMath::Abs(H2 - Z) > 45.f) continue;
		float Wz, Wd; FVector Fl; if (FHunterEnv::Water(W, X, Wz, Wd, Fl) && Wd > .05f) continue; if (FVector::Dist2D(X, First) < FMath::Max(1700., D0 * .72)) continue;
		bool bRoom = true; for (int32 J = 0; J < 4 && bRoom; ++J) { const FVector S = FRotator(0, J * 45.f, 0).Vector() * 120.; FVector A, B; EDinoSurface M; if (FHunterEnv::Trunk(W, X + FVector(0, 0, 60) - S, X + FVector(0, 0, 60) + S, A, B, M)) bRoom = false; } if (!bRoom) continue;
		const FVector E = X + FVector(0, 0, 163), N = (First - E).GetSafeNormal(); Try.Add({ X, FMath::Min(5.f, Screen(E, First)) + 2.f * FHunterEnv::Cover(W, E, E + N * 350.) + Rr * .0004f });
	}
	if (Here < .3f) for (float Rr : { 2500.f, 3200.f }) for (int32 K = 0; K < 18; ++K)
	{
		const FVector X0 = Feet + FRotator(0, K * 20.f + R.FRandRange(-6, 6), 0).Vector() * Rr; float Z = float(Feet.Z), Wz, Wd; FVector Fl; if (!FHunterEnv::HeightAt(W, X0, Z) || FMath::Abs(Z - Feet.Z) > 900.f || FVector::Dist2D(X0, First) < FMath::Max(1700., D0 * .6)) continue;
		const FVector X(X0.X, X0.Y, Z); if (FHunterEnv::Water(W, X, Wz, Wd, Fl) && Wd > .05f) continue; const FVector E = X + FVector(0, 0, 163), N = (First - E).GetSafeNormal(); FVector A, B; EDinoSurface M; if (FHunterEnv::Trunk(W, E - N * 150., E + N * 250., A, B, M)) continue;
		Try.Add({ X, FMath::Min(5.f, Screen(E, First)) + 2.f * FHunterEnv::Cover(W, E, E + N * 350.) });
	}
	Try.Sort([](const FTry& A, const FTry& B) { return A.Cost < B.Cost; });
	float Best = Here; FVector To = Feet; float Open = Here;
	for (int32 I = 0; I < FMath::Min(26, Try.Num()); ++I) { const float V = Look(Try[I].X), Sx = V - float(FVector::Dist2D(Try[I].X, Feet)) * .00006f; if (Sx > Best) { Best = Sx; To = Try[I].X; Open = V; } }
	UE_LOG(LogDino, Display, TEXT("[autopilot] stand: %.2f of it open, %.1f m beside the place %.2f"), Here, FVector::Dist2D(To, Feet) * .01, Open);
	if (Best > Here + .06f) P->PlaceAt(To + FVector(0, 0, 3), float((First - To).Rotation().Yaw) + (R.FRand() < .5f ? -1 : 1) * R.FRandRange(4.f, 11.f));
	return true;
}

void FHunterAutopilot::Measure()
{
	if (Clock < NextLook) return; NextLook = Clock + (FDinoCapture::IsCapturing() ? .16 : .5);
	const FVector Eye = P->EyeLocation(); const FVector2D V(P->ViewRotation().Yaw, P->ViewRotation().Pitch); const float Half = P->ViewFov() * (P->Rifle().bScoped ? .34f : .55f);
	ADinosaur* Pick = nullptr; double Old = -1; const ADinosaur* Mine = Seen.IsValidIndex(Current) ? Seen[Current].Who.Get() : nullptr;
	for (TActorIterator<ADinosaur> It(P->GetWorld()); It; ++It)
	{
		const double D = FVector::Dist(It->GetActorLocation(), Eye); if (D > 32000.) continue;
		if (FMath::Abs(Diff(AngleTo(Eye, It->GetActorLocation()), V).X) > Half + FMath::RadiansToDegrees(FMath::Atan2(300., D))) continue;
		const FTruth* T = Truths.Find(*It); const double Age = FMath::Min(20., T ? Clock - T->At : 20.) * (*It == Mine ? 4. : 1.) * (D < 12000. ? 2. : 1.); if (Age > Old) { Old = Age; Pick = *It; }
	}
	if (!Pick) return;
	const float S = Sight.Share(P, Eye, Pick); if (S >= 0.f) { FTruth& T = Truths.FindOrAdd(Pick); T.Share = S; T.At = Clock; }
}

void FHunterAutopilot::Perceive(float Dt)
{
	if (Mode != EDinoAutoPlay::None) Measure();
	const FVector Eye = P->EyeLocation(); const float Light = FHunterEnv::Nature(P->GetWorld()).Daylight;
	for (FSeen& S : Seen) { S.bVisible = false; if (!S.Who.IsValid()) continue; }
	for (TActorIterator<ADinosaur> It(P->GetWorld()); It; ++It)
	{
		ADinosaur* D = *It; FVector Part; uint8 Parts = 0; float Opening = 0.f;
		FSeen* S = Seen.FindByPredicate([D](const FSeen& X) { return X.Who.Get() == D; });
		float Share = 1.f; const bool bSee = Mode == EDinoAutoPlay::None ? CanSee(D, Part, Parts, Opening) : Visible(D, Part, Parts, Share);
		if (!bSee) { if (S) S->Share *= .6f; if (S) S->Notice = FMath::Max(0.f, S->Notice - Dt * .1f); continue; }
		// size on the retina x light x movement; a big calm animal 300 m away in the open needs a second or two
		const float Dist = float(FVector::Dist(Eye, Part)) * .01f, Size = FMath::Clamp(float(D->GetComponentsBoundingBox(true).GetSize().Z) * .01f, .5f, 6.f);
		const float Arc = FMath::RadiansToDegrees(Size / FMath::Max(1.f, Dist)) * (P->Rifle().bScoped ? P->Magnification() : 1.f) * FMath::Lerp(.25f, 1.f, Light) * (1.f + .8f * FMath::Min(1.f, float(D->CurrentVelocity.Size()) / 200.f));
		if (!S) { FSeen N; N.Who = D; N.First = Clock; Seen.Add(N); S = &Seen.Last(); S->ErrRange = R.FRandRange(.88f, 1.12f); }
		S->Notice += Dt * FMath::Clamp(Arc * 1.3f * FMath::Min(1.f, .25f + Share * 1.5f), 0.f, 6.f) * (S->Last > 0 ? 3.f : 1.f);
		if (S->Notice < .8f) continue;
		S->Notice = FMath::Min(S->Notice, 2.f);
		if (S->Last < 0) { S->First = Clock; UE_LOG(LogDino, Display, TEXT("[autopilot] %.1f s: sees %s at %.0f m"), Clock, *D->GetName(), Dist); }
		const FVector C = D->ChestLocation();
		S->Vel = D->CurrentVelocity; S->Pos = D->GetActorLocation();
		S->Share = S->Share <= 0.f ? Share : S->Share + (Share - S->Share) * .45f; S->Hips = D->BoneWorld(TEXT("hips")).GetLocation(); S->Head = D->EyeLocation();
		S->SeenPart = Part; S->VisibleParts = Parts; S->Opening = Opening;
		if (S->bHit && D->Who.Id == WoundedId)
		{
			LastSight=S->Pos;
			if (S->Vel.Size2D()>105.) TrailAxis=S->Vel.GetSafeNormal2D();
		} S->Chest = C; S->Yaw = float(D->GetActorRotation().Yaw); S->Last = Clock; S->bVisible = true; S->bDown = !D->IsAlive(); S->Alarm = D->GetAlarm();
	}
	Heard.RemoveAll([this](const FHeard& H) { return Clock - H.Time > 12; });
}

void FHunterAutopilot::OnNoise(const FDinoNoiseEvent& N)
{
	if (!P || N.Source.Get() == P || !(N.Type == EDinoNoise::Voice || N.Type == EDinoNoise::AlarmCall || N.Type == EDinoNoise::Step || N.Type == EDinoNoise::Branch || N.Type == EDinoNoise::Splash || N.Type == EDinoNoise::Fight || N.Type == EDinoNoise::BodyFall)) return;
	const UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(P); if (!S) return;
	const float Over = S->LevelAt(N, P->EyeLocation()) - S->MaskingAt(P->EyeLocation()); if (Over < 6.f) return;
	// ears give a direction with an error of some degrees and a poor idea of the distance
	const FVector D = N.Location - P->EyeLocation(); const float Err = FMath::Clamp(14.f - Over * .4f, 4.f, 14.f);
	FHeard H; H.Dir = FRotator(0, D.Rotation().Yaw + R.FRandRange(-Err, Err), 0).Vector(); H.Dist = float(D.Size2D()) * R.FRandRange(.6f, 1.5f); H.Time = Clock; H.Type = N.Type;
	Heard.Add(H); if (Heard.Num() > 24) Heard.RemoveAt(0);
	// something moved near by, not where he looks: the head turns by itself
	if (H.Dist < 6500.f && Clock > NextHeard && FMath::Abs(Wrap(float(H.Dir.Rotation().Yaw) - float(P->GetControlRotation().Yaw))) > 24.f) { HeardAt = P->EyeLocation() + H.Dir * 3000.; HeardUntil = Clock + R.FRandRange(1.1f, 1.9f); NextHeard = Clock + R.FRandRange(5.f, 9.f); }
}

FHunterAutopilot::FSeen* FHunterAutopilot::Best()
{
	FSeen* B = nullptr; float Bs = -1e9f; const FVector Eye = P->EyeLocation();
	for (int32 i = 0; i < Seen.Num(); ++i)
	{
		FSeen& S = Seen[i]; if (S.Last < 0 || S.bDown || !S.Who.IsValid() || Clock - S.Last > 40) continue;
		if (WoundedId && Clock-LastShot<110. && S.Who->Who.Id!=WoundedId) continue;
		const float D = float(FVector::Dist(Eye, S.Pos)) * .01f;
		float Sc = -D * .01f - float(Clock - S.Last) * .06f + (i == Current ? .9f : 0.f) + (S.bHit ? 3.f : 0.f) + S.Who->Who.Trophy * .006f - (S.Who->Who.Age < .6f ? 1.5f : 0.f) - (S.Alarm == EDinoAlarm::Flight ? .8f : 0.f) + (Clock - S.Last < .7 ? .5f + S.Share : 0.f);
		if (Mode == EDinoAutoPlay::None)
		{
			// A partial glimpse can be a tail behind a spruce. For observing,
			// prefer an open view of the head and chest near the line of sight.
			const float Pan = float(Diff(AngleTo(Eye,S.SeenPart),View()).Size());
			Sc += S.Opening*2.35f - .115f*FMath::Min(Pan,30.f);
			if (S.Who->Who.Species == FDinoSceneParams::Get().Species) Sc += 2.4f;
			if (!S.bVisible && Clock-S.Last > .44) Sc -= 6.f;
		}
		if (Sc > Bs) { Bs = Sc; B = &S; }
	}
	Current = B ? int32(B - Seen.GetData()) : -1; return B;
}

// ---------------------------------------------------------------------------------------------------------------- legs

float FHunterAutopilot::Steer(float Want, float Dt)
{
	SteerTimer -= Dt; if (SteerTimer > 0) return Want + Offset;
	SteerTimer = .18f;
	const UWorld* W = P->GetWorld(); const FVector Feet = P->Standing().bValid ? P->Standing().Point : P->GetActorLocation() - FVector(0, 0, 88);
	FCollisionQueryParams Q(SCENE_QUERY_STAT(AutoSteer), false, P);
	float BestCost = 1e9f, BestO = Offset;
	for (float O : { 0.f, 14.f, -14.f, 28.f, -28.f, 45.f, -45.f, 65.f, -65.f, 90.f, -90.f, 125.f, -125.f, 170.f })
	{
		const FVector D = FRotator(0, Want + O, 0).Vector(); float C = FMath::Abs(O) * (bFollowingRoute ? .031f : .012f) + FMath::Abs(FMath::FindDeltaAngleDegrees(O, Offset)) * .005f;
		// what the eyes tell: something in the way at knee and chest height, ground falling or rising, water
		FHitResult H; if (W->SweepSingleByChannel(H, Feet + FVector(0, 0, 78), Feet + FVector(0, 0, 78) + D * 260., FQuat::Identity, ECC_Pawn, FCollisionShape::MakeSphere(30), Q)) C += 3.2f * (1.f - H.Time) + .4f;
		FVector a, b; EDinoSurface s; if (FHunterEnv::Trunk(W, Feet + FVector(0, 0, 90), Feet + FVector(0, 0, 90) + D * 300., a, b, s)) C += 2.5f;
		float Last = float(Feet.Z);
		for (float L : { 90.f, 200.f, 330.f })
		{
			const FVector X = Feet + D * L; const FHunterGround G = FHunterEnv::Ground(W, FVector(X.X, X.Y, Last + 60), P);
			if (!G.bValid) { C += 1.8f; break; }
			const float Rise = float(G.Point.Z) - Last, Run = L == 90 ? 90.f : L == 200 ? 110.f : 130.f; if (Rise / Run > .75f || Rise / Run < -.9f) C += 2.2f; else C += FMath::Square(Rise / Run) * .8f;
			if (G.WaterDepth > 1.20f && L<=200.f) C+=4.5f;
			else if (G.WaterDepth>.05f) C+=bFollowingRoute ? .06f*G.WaterDepth : FMath::Min(.8f,G.WaterDepth*.85f);
			Last = float(G.Point.Z);
		}
		if (C < BestCost) { BestCost = C; BestO = O; }
	}
	Offset = BestO; return Want + Offset;
}

static float WaterDepthAt(const UWorld* W, const FVector2D& X, float Near) { float Z, D, G = Near; FVector F; FHunterEnv::HeightAt(W, FVector(X, 0), G); return FHunterEnv::Water(W, FVector(X.X, X.Y, G), Z, D, F) ? D : 0.f; }

void FHunterAutopilot::PlanCrossing(const FVector& To)
{
	const UWorld* W = P->GetWorld(); const FVector2D Me(P->GetActorLocation()), G(To), D = (G - Me).GetSafeNormal(), Side(-D.Y, D.X); const float Mz = float(P->GetActorLocation().Z);
	constexpr float Wade = .92f, Step = 150.f;
	// deepest place on a line, last dry point before the water, first dry one behind it
	auto Line = [&](const FVector2D& A, const FVector2D& B, FVector2D& In, FVector2D& Ex)
	{
		const float L = float((B - A).Size()); const FVector2D N = (B - A).GetSafeNormal(); float Deep = 0; bool bIn = false; In = A; Ex = B;
		for (float X = 0; X <= L; X += Step) { const FVector2D Q = A + N * X; const float H = WaterDepthAt(W, Q, Mz); Deep = FMath::Max(Deep, H); if (H > .08f) { if (!bIn) { bIn = true; In = A + N * FMath::Max(0.f, X - 220.f); } Ex = A + N * FMath::Min(L, X + 260.f); } }
		return Deep;
	};
	FVector2D In, Ex; const float Straight = Line(Me, G, In, Ex); CrossStage = 0; bNoWay = false; CrossTimer = 5.f; CrossFor = To;
	if (Straight <= Wade || WaterDepthAt(W, Me, Mz) > .5f) return;
	float Best = 1e9f; FVector2D BA = In, BB = Ex;
	for (int32 K = 1; K <= 16; ++K) for (float Sg : { 1.f, -1.f })
	{
		const float O = Sg * K * 500.f; FVector2D A0, B0, X0, X1; const FVector2D S = Me + Side * O;
		if (Line(Me, S, X0, X1) > Wade) continue;
		const float Deep = Line(S, G + Side * O * .5f, A0, B0); if (Deep > Wade) continue;
		const float C = FMath::Abs(O) * 1.5f + Deep * 1500.f; if (C < Best) { Best = C; BA = A0; BB = B0; }
	}
	CrossA = FVector(BA, Mz); CrossB = FVector(BB, Mz);
	if (Best < 1e8f) CrossStage = 1; else bNoWay = true;
	UE_LOG(LogDino, Display, TEXT("[autopilot] %.1f s: water %.1f m deep on the way, %s"), Clock, Straight, bNoWay ? TEXT("no ford near") : *FString::Printf(TEXT("ford %.0f m away"), FVector2D::Distance(BA, Me) * .01));
}

bool FHunterAutopilot::Travel(const FVector& Target, float Radius, FHunterInput& O, float Dt)
{
	const FVector Me = P->GetActorLocation(); FVector G = Target, D = G - Me; D.Z = 0; if (D.Size() < Radius) { Keys = FVector2D::ZeroVector; return true; }
	CrossTimer -= Dt; if (D.Size() > 700. && (FVector::Dist2D(Target, CrossFor) > 900. || (CrossTimer <= 0 && CrossStage == 0))) PlanCrossing(Target);
	if (CrossStage == 1) { G = CrossA; if (FVector::Dist2D(Me, G) < 200.) CrossStage = 2; }
	if (CrossStage == 2) { G = CrossB; if (FVector::Dist2D(Me, G) < 200.) { CrossStage = 0; CrossTimer = 6.f; G = Target; } }
	if (bNoWay) { G = CrossA; if (FVector::Dist2D(Me, G) < 260.) { Keys = FVector2D::ZeroVector; return false; } }
	D = G - Me; D.Z = 0;
	FVector Waypoint;
	bFollowingRoute = FootRoute.AimFor(P->GetWorld(),Me,G,Dt,Waypoint);
	if (bFollowingRoute) D=(Waypoint-Me).GetSafeNormal2D();
	const float Want = Steer(float(D.Rotation().Yaw), Dt); SteerYaw = Want;
	if ((Do==EDo::Trail || Do==EDo::Approach) && Clock-LastFootLog>6)
	{
		LastFootLog=Clock;
		UE_LOG(LogDino, Display, TEXT("[route] %.1f (%.1f,%.1f) to (%.1f,%.1f), path %d speed %.2f heading %+.1f, sign %d"),
			Clock, Me.X*.01,Me.Y*.01,G.X*.01,G.Y*.01,bFollowingRoute?1:0,P->Speed(),Want,TrailId);
	}
	Press(Want, O, Dt);
	return false;
}

void FHunterAutopilot::Press(float Want, FHunterInput& O, float Dt)
{
	// fingers on W A S D: the pair of keys next to the wanted way; the head may look elsewhere
	KeyTimer -= Dt;
	if (KeyTimer <= 0)
	{
		const float Rel = Wrap(Want - float(P->GetControlRotation().Yaw)); const int32 K = FMath::RoundToInt32(Rel / 45.f);
		static const FVector2D T[] = { {1,0},{1,1},{0,1},{-1,1},{-1,0},{-1,-1},{0,-1},{1,-1} }; Keys = T[((K % 8) + 8) % 8]; KeyTimer = R.FRandRange(.09f, .2f);
	}
	O.Move = Keys; O.bSprint = bRun && Keys.X > 0; O.bJog = O.bJog || bRun;
	// did not get on: step over it, else choose another side
	if (P->Speed() < .15f) StuckTime += Dt; else StuckTime = FMath::Max(0.f, StuckTime - Dt * 2);
	if (StuckTime > .8f && FMath::Fmod(StuckTime, .9f) < Dt) O.bStep = true;
	if (StuckTime > 3.f) { Offset = R.FRand() < .5f ? 120.f : -120.f; SteerTimer = 1.4f; StuckTime = 0; }
}

void FHunterAutopilot::Gaze(const FVector& X, float Haste, float Width, FVector2D Drift) { Hand.Aim(AngleTo(P->EyeLocation(), X), Drift, Haste, Width); }

void FHunterAutopilot::LookAround(float Dt, float Heading)
{
	LookTimer -= Dt;
	if (LookTimer <= 0)
	{
		// mostly the path ahead, the ground before the feet, then the sides; what was heard draws the eye
		const float X = R.FRand(); const bool bStill = P->Speed() < .2f; bLookSpot = false; LookTimer = R.FRandRange(.9f, 2.8f);
		if (Heard.Num() && R.FRand() < .6f) { const FHeard& H = Heard.Last(); LookYaw = Wrap(float(H.Dir.Rotation().Yaw) - Heading) + R.FRandRange(-6, 6); LookPitch = R.FRandRange(-4, 3); LookTimer += 1.2f; }
		else if (Seen.ContainsByPredicate([](const FSeen& Y) { return Y.bVisible; }) && R.FRand() < .6f) { for (const FSeen& Y : Seen) if (Y.bVisible) { LookYaw = Wrap(float(AngleTo(P->EyeLocation(), Y.Chest).X) - Heading); LookPitch = float(AngleTo(P->EyeLocation(), Y.Chest).Y); LookTimer += .8f; break; } }
		else if (X < .47f && !bStill) { LookYaw = R.FRandRange(-9, 9); LookPitch = R.FRandRange(-9, -1); }
		else if (X < .56f && !bStill) { LookYaw = R.FRandRange(-14, 14); LookPitch = R.FRandRange(-24, -15); LookTimer = R.FRandRange(.5f, .8f); }
		else { LookYaw = (R.FRand() < .5f ? -1 : 1) * R.FRandRange(22, bStill ? 100.f : 62.f); LookPitch = R.FRandRange(-6, 8); LookTimer += bStill ? .8f : 0.f; }
		if (R.FRand() < .07f) LookPitch = R.FRandRange(14, 30);
	}
	Hand.Aim(FVector2D(Heading + LookYaw, LookPitch), FVector2D::ZeroVector, .22f, 2.6f);
}

FVector FHunterAutopilot::StalkPoint(const FSeen& S)
{
	// closer, but with the wind in the face: come round to the side the smell does not reach
	const FVector Me = P->GetActorLocation(); FVector Away = Me - S.Pos; Away.Z = 0; const double D = Away.Size(); Away.Normalize();
	const FVector W = bWindKnown ? Wind.GetSafeNormal2D() : FVector::ZeroVector;    // blows to
	const float Bad = -float(FVector::DotProduct(W, Away));                            // > 0: the wind goes from me to him
	// In dense woods we may meet behind the same tree. A nominal 55 m
	// stand-off must not send us backwards out of sight of a nearby animal.
	const bool bNear = D < 5500.;
	const double Next = bNear ? FMath::Clamp(D * (Clock - S.Last > 2. ? .45 : S.Share < .4f ? .68 : .86), 700., 5500.) : FMath::Max(5500., D * (Bad > .3f ? .95 : .72));
	const float Start = float(Away.Rotation().Yaw);
	float Yaw = Start;
	if (Bad > -.55f && bWindKnown) Yaw = FMath::FixedTurn(Yaw, float(W.Rotation().Yaw), Bad > .3f ? 32.f : 16.f);
	if (bNear && FMath::Abs(FMath::FindDeltaAngleDegrees(Start,Yaw)) < 10.f)
	{
		const FVector Tangent = FVector::CrossProduct(FVector::UpVector,Away);
		const double ClearSide = FVector::DotProduct(Tangent,S.SeenPart-S.Chest);
		Yaw = Start + (ClearSide < 0. ? -16.f : 16.f);
	}
	return S.Pos + FRotator(0, Yaw, 0).Vector() * Next;
}

// ---------------------------------------------------------------------------------------------------------------- mind

static float BodyLength(const ADinosaur* D)
{
	static const float L[] = { 8.6f, 8.6f, 12.3f, 3.4f, 4.5f, 7.f, 6.f }; const int32 I = int32(D->Who.Species);
	return (I < UE_ARRAY_COUNT(L) ? L[I] : 6.f) * FMath::Clamp(D->Who.Size, .3f, 1.4f);
}

void FHunterAutopilot::BeginTrail()
{
	// where it stood, or where the way it took comes nearest to him: there he crosses the blood
	const FVector Me = P->GetActorLocation(); TrailId = 0; SearchLeg = 0; CheckSign = 0; SinceSign = 0; bBloodSeen = false; NextSignLook = 0; bNoWay = false; CrossStage = 0; CrossFor = FVector(1e9);
	const bool bWay = !LastSight.IsNearlyZero() && FVector::Dist2D(LastSight, ShotAt) > 440.;
	if (bWay && WoundedId) TrailAxis = (LastSight - ShotAt).GetSafeNormal2D();
	if (TrailAxis.IsNearlyZero()) TrailAxis = (ShotAt - Me).GetSafeNormal2D();
	Goal = TrailEnd = bWay && WoundedId ? FMath::ClosestPointOnSegment(FVector(Me.X, Me.Y, ShotAt.Z), ShotAt, LastSight) : ShotAt;
	Go(EDo::Trail, WoundedId ? TEXT("out of sight, after it: look for blood") : TEXT("go and see whether it was hit"));
}

void FHunterAutopilot::Decide(float Dt)
{
	const bool bHunt = Mode == EDinoAutoPlay::Hunt || Mode == EDinoAutoPlay::Shoot || Mode == EDinoAutoPlay::Stalk;
	const UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(P); const FVector Eye = P->EyeLocation(), Me = P->GetActorLocation();
	const FHunterRifle& G = P->Mechanism();
	FSeen* S = Best();
	if (Do == EDo::ReloadShow) return;

	// something big close, angry or coming: this is not hunting any more
	for (FSeen& X : Seen) if (X.Who.IsValid() && !X.bDown && (X.bVisible || Clock - X.Last < .5) && X.Last > 0)
	{
		const float D = float(FVector::Dist(X.Pos, Me)) * .01f, Closing = float(FVector::DotProduct(X.Vel, (Me - X.Pos).GetSafeNormal2D())) * .01f;
		const float Miss = float(FVector::CrossProduct(X.Vel.GetSafeNormal2D(), Me - X.Pos).Size()) * .01f;
		const bool bClub = X.Who->Who.Species == EDinoSpecies::Ankylosaurus;
		const bool bAngry = X.Alarm == EDinoAlarm::Attack && (bClub ? D < 10.f : D < 70.f);
		const bool bRunsOver = X.Who->Who.MassKg > 55.f && Closing > 4.f && D < Closing * 2.2f && Miss < 3.f + (X.Who->Who.MassKg > 2000.f ? 2.f : 0.f);
		if ((bAngry || bRunsOver) && Do != EDo::Danger)
		{
			P->Frighten(.9f); Threat = X.Who; Current = int32(&X - Seen.GetData()); DangerSide = 0; CalmT = 0; ScopedT = 0; bTree = false; TreeTimer = 0;
			Go(EDo::Danger, bClub ? TEXT("the club: keep away from the tail") : Closing > 2.5f ? TEXT("it comes, face it") : bAngry ? TEXT("it threatens, face it") : TEXT("they come this way, aside"));
		}
	}
	if (Do == EDo::Danger) return;

	// a dead one
	for (FSeen& X : Seen) if (X.bDown && Do != EDo::Trophy && Do != EDo::Approach && !bExamined && Mode != EDinoAutoPlay::Walk && X.bHit) { if (DoTime < 2.8f && Do == EDo::After) return; Goal = X.Chest; Current = int32(&X - Seen.GetData()); bNoWay = false; CrossFor = FVector(1e9); Go(EDo::Approach, TEXT("it is down, go there slowly")); return; }
	if (Do == EDo::Approach || Do == EDo::Trophy) return;
	if (bFireKey) return;

	const float Light = FHunterEnv::Nature(P->GetWorld()).Daylight;
	const float Reach = Mode == EDinoAutoPlay::Shoot ? 320.f : FMath::Lerp(62.f, P->Vitals().Heart < 118 ? 175.f : 130.f, Light);
	const bool bSmall = S && S->Who.IsValid() && BodyLength(S->Who.Get()) < 5.f;
	const float D = S ? float(FVector::Dist(S->Pos, Me)) * .01f : 1e4f;
	const bool bSees = S && S->bVisible;
	ScreenNow = !bSees ? 9.f : Known(S->Who.Get(), 1.4) ? -FMath::Loge(FMath::Max(.004f, S->Share)) : BodyScreen(Eye, *S);
	// nobody shoots or stares at a tail behind a trunk: this much of the body must be open, less when nothing better came for long
	const float Need = !S ? .4f : S->bHit ? .26f : FMath::Lerp(.42f, .25f, FMath::Clamp((S->StalkTime - 12.f) / 20.f, 0.f, 1.f)); const bool bGood = bSees && S->Share >= Need;

	if (Do == EDo::After)
	{
		if (DoTime < 1.4f) return;
		const bool bSpent = S && S->Observe(Clock);        // two good hits: first look what they do
		if (bSees && G.Loaded() > 0 && !bSpent && (S->VisibleParts & 1) && bGood && !(ShotsHere >= 2 && D > 30.f && S->Share < .6f && S->Vel.Size2D() < 170.) && ScreenNow < 1.6f && D < (S->Alarm == EDinoAlarm::Flight ? 120.f : Reach))
		{ if (G.ReadyToFire()) { bDecidedAim = false; Patience = 3; Go(EDo::Setup, S->bHit ? TEXT("still up: again") : TEXT("missed: again")); } return; }
		if (bSees && (DoTime < (bGood ? 6.f : 3.2f) || (S->Alarm == EDinoAlarm::Flight && S->Vel.Size2D() > 120. && D < 135.f && DoTime < 8.5f))) return;
		if (S && !bSees && Clock - S->Last < 1.6) return;
		if (!bSees) { if (S && S->bHit) LastSight = S->Pos + S->Vel * 1.; BeginTrail(); return; }
	}
	if (Do == EDo::Adjust && DoTime < 5.5f && FVector::Dist2D(Me, Goal) > 40. && !(bSees && (S->VisibleParts & 1) && bGood && ScreenNow < .8f && DoTime > .5f)) return;
	if (Do == EDo::Trail && DoTime < 240 && !(bSees && (S->bHit || !WoundedId))) return;
	if (WoundedId && ShotsTaken && Clock-LastShot<110.)
	{
		if (S && (!S->bHit || (!S->bVisible && Clock-S->Last>6.))) S=nullptr;
		if (S && S->bVisible && S->bHit && S->Alarm==EDinoAlarm::Flight && D>150.f) S=nullptr;
	}
	if (Do == EDo::Overlook && !(S && S->bVisible)) { if (DoTime < 13.f) return; GoalTime = 0; Goal = Me; Go(EDo::Walk, TEXT("nothing over there, along the bank")); return; }
	if (Do == EDo::Search && !(S && S->Last > 0 && Clock - S->Last < 4.)) { if (DoTime < 45.f) return; }

	if (bHunt && S && S->Last > 0 && Clock - S->Last < 25)
	{
		const FVector Side = FRotator(0, S->Yaw, 0).Vector(); const float Broad = FMath::Abs(float(FVector::CrossProduct(Side, (S->Pos - Me).GetSafeNormal2D()).Z));   // 1 = broadside
		const bool bStands = S->Vel.Size() < 160, bRuns = S->Alarm == EDinoAlarm::Flight, bWakes = S->Alarm >= EDinoAlarm::Attentive;
		if (Mode == EDinoAutoPlay::Stalk)
		{
			// only looking: near enough and open, else he goes on to a place from which there is something to see
			if (Do == EDo::Glass && GlassT < GlassFor && DoTime < 7.f && bSees) return;
			if (Do == EDo::Adjust) return;
			if (bGood && !bRuns && D > 13.f && D < 90.f && Clock > NextGlass && Clock > AimBlock && ScreenNow < 1.4f) { NextGlass = Clock + R.FRandRange(9.f, 14.f); GlassT = 0; GlassFor = R.FRandRange(3.f, 5.f); Go(EDo::Glass, TEXT("look at it through the scope")); return; }
			if (bGood && (D < 15.f || (D < 34.f && !(Do == EDo::Watch && DoTime > 5.f) && !(Do == EDo::Stalk && DoTime < 5.f)))) { if (Do != EDo::Watch) Go(EDo::Watch, TEXT("close enough, watch it")); return; }
			if (Do == EDo::Watch && DoTime < 2.2f) return;
			if (Do == EDo::Stalk && Clock - S->Last > 10.) { bHint = true; Hint = S->Pos; HintTime = Clock; bGoing = false; ScanT = 0; Go(EDo::Search, TEXT("where did it go")); return; }
			if (Do != EDo::Stalk) { GoalTime = 0; Go(EDo::Stalk, bGood ? TEXT("closer, with the wind") : TEXT("only a glimpse: to where it can be seen")); }
			return;
		}
		if (Do == EDo::Setup || Do == EDo::Shoot) return;                       // the hand decides there
		if (Do == EDo::Glass && GlassT < GlassFor && DoTime < 6.f) { if (bSees || Clock - S->Last < 1.2) return; }
		if (!bSees)
		{
			// behind something: go on to where it can be seen again
			if (Clock - S->Last > (Do == EDo::Stalk ? 9. : 2.4) && Do != EDo::Stalk) Go(EDo::Stalk, TEXT("lost sight of it, find a better view"));
			else if (Do == EDo::Stalk && Clock - S->Last > 14.) { bHint = true; Hint = S->Pos; HintTime = Clock; bGoing = false; ScanT = 0; Go(EDo::Search, TEXT("where did it go")); }
			else if (Do != EDo::Stalk && Do != EDo::Watch && Do != EDo::Hide && Do != EDo::Glass) Go(EDo::Watch, TEXT("it was there"));
			return;
		}
		S->bHaunch = !(S->VisibleParts & 1) && (S->VisibleParts & 4) && (S->bHit || S->StalkTime > 5.f);
		const bool bChest = (S->VisibleParts & 1) != 0 || S->bHaunch;
		if (Do == EDo::Search && !bRuns && Clock - S->First <= .7 && D > 16.f) return;      // a moment to be sure
		// first a quiet look through the glass
		if (!S->bGlassed && Mode == EDinoAutoPlay::Hunt && !S->bHit && !bRuns && Clock - S->First > .7 && bGood && ScreenNow < 1.5f && D > 16.f && G.Loaded() > 0 && Clock > AimBlock)
		{ S->bGlassed = true; GlassT = 0; GlassFor = R.FRandRange(1.9f, 3.f); Go(EDo::Glass, TEXT("there it is, look at it through the scope")); return; }
		// how much nearer: patience of this man, less when the animal has noticed something
		const float Near = bSmall ? 26.f : FMath::Lerp(30.f, 38.f, Light), Far = bSmall ? 70.f : FMath::Lerp(62.f, 105.f, Light);
		// an open line is not given away: it walks off or stands free, so now
		const bool bLeaves = bGood && S->Share > .4f && float(FVector::DotProduct(S->Vel, (S->Pos - Me).GetSafeNormal2D())) > 55.f && S->StalkTime > .3f;
		const bool bNow = bLeaves || (bGood && S->Share > .4f && S->Share < .85f && (S->Vel.Size2D() > 90. || S->StalkTime > 1.6f));   // in the wood every step may close the line
		const bool bCloser = !S->bHit && !bWakes && !(bNow && D < Reach) && ((D > Near && S->StalkTime < (S->Share > .55f ? StalkFor * .5f : StalkFor)) || D > Far) && Mode == EDinoAutoPlay::Hunt;
		if (Do == EDo::Stalk && DoTime > 4.f) ShotsHere = 0;
		const bool bShot = (Clock - AimFromAt > 12. || FVector::Dist2D(Me, AimFrom) > 380.) && !(ShotsHere >= 2 && D > 30.f && S->Share < .6f && S->Vel.Size2D() < 170.) && D < Reach && bChest && bGood && ScreenNow < 1.25f && (bStands || S->bHit || D < 75 || (bRuns && D < 110.f && S->bGlassed)) && (Broad > .42f || D < 40 || bWakes || S->bHit || (bRuns && D < 110.f && S->bGlassed) || S->StalkTime > StalkFor + 5.f || Mode == EDinoAutoPlay::Shoot);
		if (bShot && !bCloser && G.Loaded() > 0 && Clock > AimBlock)
		{
			Patience = R.FRandRange(2.5f, 6.f); bDecidedAim = false; Go(EDo::Setup, FString::Printf(TEXT("in range, about %.0f m, get ready"), D * S->ErrRange)); return;
		}
		// a running flock is the picture: the glass goes with it
		if (bRuns && !S->bHit && !S->bGlassed && bGood && D > 30.f && D < 140.f && G.Loaded() > 0 && Clock > AimBlock) { S->bGlassed = true; GlassT = 0; GlassFor = R.FRandRange(1.2f, 2.2f); Go(EDo::Glass, TEXT("they run: follow them through the scope")); return; }
		if (bRuns && !S->bHit && D > 60) { if (Do != EDo::Watch) Go(EDo::Watch, TEXT("it runs, see where to")); else if (DoTime > 5.f) Go(EDo::Stalk, TEXT("after them")); return; }
		if (D < Reach && !bCloser && (!bChest || !bGood || ScreenNow >= 1.25f) && Do != EDo::Adjust && Clock > NextAdjust && S->Vel.Size2D() < 170. && Sidestep(*S)) return;
		if (S->Alarm == EDinoAlarm::Attentive && D > Reach && Do == EDo::Stalk) { Go(EDo::Hide, TEXT("it looks up: freeze")); return; }
		if (Do == EDo::Hide && DoTime < (S->Alarm == EDinoAlarm::Calm ? 2.f : 6.f)) return;
		if (Do != EDo::Stalk) { GoalTime = 0; Go(EDo::Stalk, S->bHit ? TEXT("hit, but not down: closer") : TEXT("closer, with the wind")); }
		return;
	}
	if (Do == EDo::Setup || Do == EDo::Shoot || Do == EDo::Hide || Do == EDo::Stalk || Do == EDo::Glass || Do == EDo::Adjust || Do == EDo::After)
	{
		if (ShotsTaken && Clock - LastShot < 90.) BeginTrail(); else Go(EDo::Watch, TEXT("lost it, look and listen"));
	}
	if (Do == EDo::Trail && (DoTime < 240 || (TrailId && SinceSign < 25.f))) return;
	if (Do == EDo::Watch && DoTime < 4) return;
	if (Do == EDo::Search && DoTime < 45.f) return;

	// tracks on the ground that he can really see: near, in view
	if (T && Mode != EDinoAutoPlay::Reload)
	{
		const FVector At = Eye + P->ViewRotation().Vector().GetSafeNormal2D() * 260.;
		if (const FDinoTrack* K = T->NearestTrack(FVector(At.X, At.Y, P->Standing().Point.Z), 260)) if (K->AnimalId != FollowId && Clock - 0 > 4 && K->Depth > .15f && R.FRand() < .5f) { FollowId = K->AnimalId; LastTrack = K->Id; Goal = K->Location; LookSpot = K->Location; if (Do != EDo::Follow) Go(EDo::Follow, TEXT("tracks: look and follow them")); return; }
	}
	if (Do == EDo::Follow && DoTime < 60) return;
	if (Do != EDo::Walk) { GoalTime = 0; Go(EDo::Walk, TEXT("walk and look")); }
}

void FHunterAutopilot::Through(const FSeen& S, const FVector& At, float Dt, float Haste, float Fill, FHunterInput& O)
{
	const FVector Eye = P->EyeLocation(), Dir = (At - Eye).GetSafeNormal(), Rt = FVector::CrossProduct(FVector::UpVector, Dir).GetSafeNormal(); const double Dist = FMath::Max(150., FVector::Dist(At, Eye));
	if (Haste >= 0)
	{
		const double Fresh = Clock - S.Last < .7 ? 1. : 0.; const FVector2D Drift(FMath::RadiansToDegrees(FVector::DotProduct(S.Vel, Rt) / Dist) * Fresh, 0);
		if (P->Rifle().bScoped) Hand.Aim(AngleTo(Eye, At) - FVector2D(P->Vitals().Sway) * .5, Drift, Haste, FMath::Max(.05f, P->ViewFov() * .008f)); else Hand.Aim(AngleTo(Eye, At), Drift, Haste + .1f, .8f);
	}
	if (!P->Rifle().bScoped || !S.Who.IsValid()) return;
	// the whole animal in the glass: what a man turns the ring for
	const float Broad = FMath::Abs(float(FVector::CrossProduct(FRotator(0, S.Yaw, 0).Vector(), Dir).Z)), Arc = FMath::RadiansToDegrees(BodyLength(S.Who.Get()) * (.4f + .6f * Broad) * 100.f / float(Dist));
	const float Want = FMath::Clamp(P->HipFov() * .54f * Fill / FMath::Max(.3f, Arc), 3.f, 8.5f);
	ZoomTimer -= Dt; if (ZoomTimer <= 0 && FMath::Abs(FMath::Loge(P->Magnification() / Want)) > .15f) { O.Wheel = P->Magnification() < Want ? 1 : -1; ZoomTimer = R.FRandRange(.09f, .2f); }
}

/** Face it. The rifle while there is time, a tree when there is one, the feet at the last moment, and the eyes never leave it. */
void FHunterAutopilot::Danger(float Dt, FHunterInput& O, bool& bAim, bool& bFire)
{
	FSeen* T = Threat.IsValid() ? Seen.FindByPredicate([this](const FSeen& X) { return X.Who == Threat; }) : nullptr;
	if (!T || T->bDown) { Go(EDo::Watch, TEXT("what now?")); return; }
	const FVector Me = P->GetActorLocation(), Eye = P->EyeLocation(); const FHunterRifle& G = P->Mechanism(); const FRifleAnimState& A = P->Rifle();
	WantStance = EHunterStance::Stand;
	// tons that run are heard and felt even through a bush
	HearTimer -= Dt;
	if (!T->bVisible && HearTimer <= 0 && FVector::Dist(Threat->GetActorLocation(), Me) < 4000. && Threat->SpeedNow() > 220.f)
	{
		HearTimer = .3f; const double E = FVector::Dist(Threat->GetActorLocation(), Me) * .06; T->Pos = Threat->GetActorLocation() + FVector(R.FRandRange(-1, 1) * E, R.FRandRange(-1, 1) * E, 0); T->Chest = T->Pos + FVector(0, 0, Threat->ChestLocation().Z - Threat->GetActorLocation().Z); T->Vel = Threat->CurrentVelocity; T->Last = Clock;
	}
	const FVector Ahead = T->Vel * FMath::Min(.9, Clock - T->Last), Pos = T->Pos + Ahead, Chest = T->Chest + Ahead;
	const float D = float(FVector::Dist2D(Pos, Me)) * .01f, Closing = float(FVector::DotProduct(T->Vel, (Me - Pos).GetSafeNormal2D())) * .01f, Len = BodyLength(Threat.Get());
	const float Ttc = Closing > 1.f ? FMath::Max(0.f, (D - Len * .4f) / Closing) : 99.f, Bearing = float((Pos - Me).Rotation().Yaw);
	const bool bClub = Threat->Who.Species == EDinoSpecies::Ankylosaurus, bAngry = T->Alarm == EDinoAlarm::Attack;

	CalmT = (bClub ? D > 12.5f : (!bAngry && Closing < 2.f) || (Closing < -1.5f && D > 14.f)) ? CalmT + Dt : 0.f;
	if (!bFireKey && (CalmT > (bAngry ? 2.2f : .9f) || Clock - T->Last > 5. || (D > 75.f && DoTime > 1.f)))
	{
		WoundedId = WoundedId ? WoundedId : 0; bDecidedAim = false; Patience = 2.f;
		if (T->bVisible && G.ReadyToFire() && !bClub && D < 90.f && Mode != EDinoAutoPlay::Walk) Go(EDo::Setup, TEXT("it is past: now the shot")); else Go(EDo::Watch, TEXT("where is it now?")); return;
	}

	// which side: open ground, no leaves, not down a bank or into deep water
	if (DangerSide == 0)
	{
		float C[2] = { 0, 0 }; const UWorld* W = P->GetWorld();
		for (int32 I = 0; I < 2; ++I) for (float Yw : { 75.f, 115.f })
		{
			const FVector N = FRotator(0, Bearing + (I ? 1 : -1) * Yw, 0).Vector(); FVector H, Nn; EDinoSurface M; float Z, Dp, H0 = float(Me.Z) - 88.f, H1 = H0; FVector F;
			if (FHunterEnv::Trunk(W, Me, Me + N * 500., H, Nn, M)) C[I] += .6f; C[I] += FHunterEnv::Cover(W, Eye, Eye + N * 500.) * 1.2f; FHunterEnv::HeightAt(W, Me + N * 450., H1); C[I] += FMath::Max(0.f, FMath::Abs(H1 - H0) - 90.f) * .01f; if (FHunterEnv::Water(W, Me + N * 450., Z, Dp, F)) C[I] += Dp * 2.f;
		}
		// it rarely runs quite straight at him: away from its line
		const float Lead = float(FVector::CrossProduct(T->Vel.GetSafeNormal2D(), (Me - Pos).GetSafeNormal2D()).Z); C[0] += R.FRandRange(0.f, .4f); if (FMath::Abs(Lead) > .03f && Closing > 2.f) C[Lead > 0 ? 0 : 1] += .5f;
		DangerSide = C[1] < C[0] ? 1.f : -1.f;
	}
	// a trunk or boulder to have between them
	TreeTimer -= Dt;
	if (TreeTimer <= 0 && !bTree)
	{
		TreeTimer = .5f; float Best = 1e9f;
		if (const ADinoForest* F = ADinoForest::Get(P); F && F->IsLoaded() && !bClub)
		{
			TArray<FDinoTrunk> Near; F->TrunksInRadius(Me, 900.f, Near, 24.f);
			for (const FDinoTrunk& K : Near)
			{
				if (FMath::Abs(K.Top.Z - K.Base.Z) < 170.) continue;             // lying logs stop nobody of this size
				const FVector B(K.Base.X, K.Base.Y, Me.Z), N = (B - Pos).GetSafeNormal2D(), At = B + N * (K.Radius + 125.) + FVector(-N.Y, N.X, 0) * DangerSide * (K.Radius * .8 + 20.);
				const float Go_ = float(FVector::Dist2D(At, Me)) * .01f; if (Go_ > 9.f || Go_ / 2.6f > Ttc - .3f || FVector::Dist2D(At, Pos) * .01 < D - 2.5) continue;
				const float C = Go_ + FHunterEnv::Cover(P->GetWorld(), FVector(At.X, At.Y, Eye.Z), Chest) * 2.f; if (C < Best) { Best = C; bTree = true; TreeAt = K.Base; TreeR = K.Radius; }
			}
			if (bTree) UE_LOG(LogDino, Display, TEXT("[autopilot] %.1f s: a trunk of %.0f cm to stand behind"), Clock, TreeR);
		}
	}

	// the rifle
	bool bBehind = false;
	if (bTree) { const FVector B(TreeAt.X, TreeAt.Y, Me.Z); const FVector N = (B - Pos).GetSafeNormal2D(), At = B + N * (TreeR + 125.) + FVector(-N.Y, N.X, 0) * DangerSide * (TreeR * .8 + 20.); bBehind = FVector::Dist2D(At, Me) < 170.; }
	const bool bDodge = bBehind ? D < Len * .45f + .6f : Ttc < 1.15f || (D < Len * .5f + 2.5f && (bAngry || Closing > 1.f));
	const bool bLine = T->bVisible && (T->VisibleParts & 1), bTime = Ttc > (A.AimBlend > .5f ? 1.15f : 2.f);
	bAim = (G.ReadyToFire() || bFireKey) && bLine && bTime && !bDodge && !bClub && D > 7.f && (DoTime > .25f || A.AimBlend > .4f) && Mode != EDinoAutoPlay::Walk;
	if (A.bScoped && bAim) ScopedT += Dt; else ScopedT = 0;
	const FVector Rt = FVector::CrossProduct(FVector::UpVector, (Chest - Eye).GetSafeNormal()).GetSafeNormal(); const double Dc = FMath::Max(150., FVector::Dist(Chest, Eye));
	const FVector2D Drift(FMath::RadiansToDegrees(FVector::DotProduct(T->Vel, Rt) / Dc), 0);
	if (bAim)
	{
		Through(*T, Chest, Dt, -1.f, .8f, O);
		Hand.Aim(AngleTo(Eye, Chest) + FVector2D(R.FRandRange(-.01f, .01f), 0), Drift, .85f, A.bScoped ? .22f : 1.f);
		const float Off = float(Diff(AngleTo(Eye, Chest), FVector2D(P->ViewRotation().Yaw, P->ViewRotation().Pitch)).Size()), Ok = FMath::RadiansToDegrees(34.f / float(Dc));
		if (!bFireKey && ScopedT > (Ttc < 2.2f ? .35f : bAngry && Closing > 2.f ? .8f : 1.4f) && Off < Ok && G.ReadyToFire()) { bFireKey = true; PressDelay = .22f; ShotAt = Pos; ShotsBeforePull = G.Fired; }
	}
	if (bFireKey)
	{
		PressDelay -= Dt; bFire = true;
		if (G.Fired > ShotsBeforePull && PressDelay <= 0) { LastShot = Clock; ++ShotsTaken; bFireKey = false; bFire = false; bDecidedAim = false; ScopedT = 0; }
		else if (PressDelay < -1.f) { bFireKey = false; bFire = false; }
	}

	// the legs, and the head that keeps it in the picture
	float LookOff = 0.f; const float Pitch = FMath::Clamp(float(AngleTo(Eye, Chest + FVector(0, 0, 45)).Y), -20.f, 34.f);
	if (!bAim || !A.bScoped)
	{
		bool bMove = true; float Way;
		if (bDodge) { Way = Bearing + DangerSide * 72.f; LookOff = 15.f; bRun = true; }
		else if (bTree)
		{
			const FVector B(TreeAt.X, TreeAt.Y, Me.Z), N = (B - Pos).GetSafeNormal2D(), At = B + N * (TreeR + 125.) + FVector(-N.Y, N.X, 0) * DangerSide * (TreeR * .8 + 20.);
			const float Left = float(FVector::Dist2D(At, Me)); Way = float((At - Me).Rotation().Yaw); bMove = Left > 45.f; bRun = Left > 160.f; LookOff = bMove ? 14.f : 0.f; if (Left > 1300.f) bTree = false;
			if (bMove && FMath::Abs(Wrap(Way - Bearing)) < 120.f) DangerSide = Wrap(Way - Bearing) > 0 ? 1.f : -1.f;
		}
		else if (Closing > 2.f) { Way = Bearing + DangerSide * 125.f; LookOff = 12.f; bRun = true; }
		else { Way = Bearing + 180.f - DangerSide * 25.f; bMove = D < 38.f && !bAim; LookOff = 0; }           // it only threatens: slowly backwards
		if (bMove) Press(Steer(Way, Dt), O, Dt); else O.Move = Keys = FVector2D::ZeroVector;
	}
	if (!bAim) Hand.Aim(FVector2D(Bearing + DangerSide * LookOff, Pitch), Drift, D < 25.f ? .97f : .75f, 2.f);
	if (G.Loaded() == 0 && Ttc > 2.5f) { LoadTimer -= Dt; if (LoadTimer <= 0) { O.bLoad = true; LoadTimer = R.FRandRange(.9f, 1.2f); } }
}

void FHunterAutopilot::Report(float Dt)
{
	ReportT -= Dt; if (ReportT > 0) return; ReportT = .25f;
	const FVector Eye = P->EyeLocation(); ADinosaur* N = nullptr; double Bd = 1e9; const EDinoSpecies Sp = FDinoSceneParams::Get().Species;
	for (TActorIterator<ADinosaur> It(P->GetWorld()); It; ++It) if (int32(Sp) >= DinoNumAnimals || It->Who.Species == Sp) { FVector X; uint8 Y = 0; float Z = 0; Visible(*It, X, Y, Z); const double Q = FVector::Dist2D(It->GetActorLocation(), Eye) - 1e6 * Z - (WoundedId && It->Who.Id == WoundedId ? 1e5 : 0.); if (Q < Bd) { Bd = Q; N = *It; } }
	if (!N) return;
	FVector Part; uint8 Parts = 0; float Share = 0; Visible(N, Part, Parts, Share); const FVector2D A = Diff(AngleTo(Eye, N->ChestLocation()), FVector2D(P->ViewRotation().Yaw, P->ViewRotation().Pitch));
	const FVector F = P->ViewRotation().Vector(); float Leaf = 0; for (float Yw : { -18.f, 0.f, 18.f }) Leaf += FHunterEnv::Cover(P->GetWorld(), Eye, Eye + F.RotateAngleAxis(Yw, FVector::UpVector) * 130.) / 3.f;
	UE_LOG(LogDino, Display, TEXT("[eye] %.2f do %d d %.1f yaw %.1f pitch %.1f fov %.1f share %.2f screen %.2f aim %.2f scoped %d leaf %.2f speed %.2f look %.1f alarm %d v %.1f alive %d loaded %d"), Clock, int32(Do), FVector::Dist(Eye, N->ChestLocation()) * .01, A.X, A.Y, P->ViewFov(), Share, ScreenNow, P->Rifle().AimBlend, P->Rifle().bScoped ? 1 : 0, Leaf, P->Speed(), P->ViewRotation().Pitch, int32(N->GetAlarm()), N->SpeedNow() * .01f, N->IsAlive() ? 1 : 0, P->Mechanism().Loaded());
}

void FHunterAutopilot::Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& O)
{
	// Loading time and camera warm-up must never advance a hunt or spend a round.
	P = &Pawn; if (!bStand) bStand = TakeStand();
	if (FDinoCapture::IsCapturing() && FDinoCapture::Frame() < 0) return;
	Clock += Dt; DoTime += Dt;
	if (!bBound)
	{
		bBound = true; World = Pawn.GetWorld(); bReport = FParse::Param(FCommandLine::Get(), TEXT("AutoLog")); Goal = Pawn.GetActorLocation() + Pawn.GetActorForwardVector() * 3000.;
		if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(P)) NoiseHandle = S->OnNoise.AddRaw(this, &FHunterAutopilot::OnNoise);
		if (UHunterBulletSubsystem* B = UHunterBulletSubsystem::Get(P)) ShotHandle = B->OnHit.AddLambda([this](ADinosaur* D, const FDinoShotRecord& Contact) {
			if (DinoContact::Superficial(Contact)) return;
			for (FSeen& X : Seen) if (X.Who.Get() == D)
		{
			X.bHit = true; WoundedId=D->Who.Id; LastSight=X.Pos;
			if (++X.HitCount >= 2 && Mode == EDinoAutoPlay::Hunt)
				X.WatchUntil = Clock + (X.HitCount == 2 ? R.FRandRange(3.5f,6) : R.FRandRange(5,8));
			TrailAxis=X.Vel.GetSafeNormal2D(); TrailId=0;
		} });
		const FDinoSceneParams& Sc = FDinoSceneParams::Get(); StalkFor = R.FRandRange(4.5f, 9.f);
		if (Sc.Scene == EDinoScene::Hunt && (Mode == EDinoAutoPlay::Hunt || Mode == EDinoAutoPlay::Stalk || Mode == EDinoAutoPlay::Shoot))
		{
			// he is here because he heard it or found its track: a direction and a poor guess of the distance, not more
			const ADinosaur* Near = nullptr; double Bd = 4e4;
			for (TActorIterator<ADinosaur> It(Pawn.GetWorld()); It; ++It) if (It->IsAlive() && (int32(Sc.Species) >= DinoNumAnimals || It->Who.Species == Sc.Species)) { const double Q = FVector::Dist2D(It->GetActorLocation(), Pawn.GetActorLocation()); if (Q < Bd) { Bd = Q; Near = *It; } }
			if (Near) { const FVector E = Pawn.GetActorLocation(), V = Near->GetActorLocation() - E; bHint = true; Hint = E + FVector(V.X, V.Y, 0).RotateAngleAxis(R.FRandRange(-6, 6), FVector::UpVector) * R.FRandRange(.8f, 1.2f); Hint.Z = Near->ChestLocation().Z; }
		}
		if (bHint) Go(EDo::Search, TEXT("something is over there, find it"));
		else Go(Mode == EDinoAutoPlay::Reload ? EDo::ReloadShow : EDo::Walk, Mode == EDinoAutoPlay::Reload ? TEXT("shoot, cycle, load") : TEXT("walk and look"));
	}
	if (Pawn.IsDead() || !Pawn.HasControl()) return;
	const float SenseStep = Mode == EDinoAutoPlay::None ? .085f : Do == EDo::Danger || Do == EDo::Shoot || Do == EDo::After || Do == EDo::Glass ? .05f : .12f;
	SeeTimer -= Dt; if (SeeTimer <= 0) { Perceive(SenseStep - SeeTimer); SeeTimer = SenseStep; }
	if (bReport) Report(Dt);
	if (Mode == EDinoAutoPlay::None)
	{
		// In the operator's scope view the hunter only observes. The ordinary
		// sight checks and input path still apply. No aiming through obstructions.
		FSeen* X=Best();
		if (X && Clock-X->Last<1.6f)
		{
			FVector Aim=X->SeenPart+X->Vel*FMath::Min(.68,Clock-X->Last);
			float CloseUp = 0.f;
			if(X->bVisible && (X->VisibleParts & 3) == 3 && X->Who.IsValid())
			{
				// Look from the shoulder up to the face, then ease back to the whole animal.
				float Lead=FMath::SmoothStep(1.6f,4.6f,float(Clock-X->First))*(1.f-FMath::SmoothStep(9.4f,12.5f,float(Clock-X->First)));
				Aim=FMath::Lerp(Aim,X->Who->EyeLocation(),.14f+Lead*.76f);
				const EDinoSpecies Kind = X->Who->Who.Species;
				if ((Kind == EDinoSpecies::Deinonychus || Kind == EDinoSpecies::Pachycephalosaurus) && X->Vel.Size2D() < 175.)
					CloseUp = Lead;
			}
			// Follow a visible moving target using the same continuous hand
			// motion as a shot. Extrapolate the last observed velocity briefly
			// during occlusion, then resume searching over the sight.
			const FVector Eye = P->EyeLocation();
			const float Memory = 1.f-FMath::SmoothStep(.11f,.61f,float(Clock-X->Last));
			FVector2D Pursuit = Diff(AngleTo(Eye,Aim+X->Vel*.085),AngleTo(Eye,Aim))*(Memory/.085);
			Pursuit = Pursuit.GetClampedToMaxSize(36.);
			const float Urgency = FMath::SmoothStep(2.f,16.f,float(Pursuit.Size()));
			Gaze(Aim,.44f+.32f*Urgency,.18f+.36f*Urgency,Pursuit);
			FVector2D Delta=Diff(AngleTo(Eye,Aim),View());
			O.bAim=Delta.Size()<6. || P->Rifle().AimBlend>.12f;
			float Wanted=FMath::Clamp(float(FVector::Dist(Aim,P->EyeLocation())/615.) * (1.f+1.12f*CloseUp),3.2f,8.5f);
			Wanted=FMath::Lerp(Wanted,FMath::Min(Wanted,3.55f),Urgency);
			ZoomTimer-=Dt;
			if (ZoomTimer<=0 && P->Rifle().bScoped && FMath::Abs(FMath::Loge(P->Magnification()/Wanted))>.12f)
			{
				O.Wheel=P->Magnification()<Wanted ? 1 : -1;
				ZoomTimer=.21f;
			}
			O.Look=Hand.Counts(Hand.Update(Dt,View(),P->ViewFov()),P->DegreesPerCount());
		}
		else if (X || LastSight.SizeSquared() > 0.)
		{
			// When an animal disappears, look over the scope and search the
			// last seen direction. No access to its new position behind cover.
			const float T = X ? float(Clock-X->Last) : 5.f;
			if (X) LastSight = X->SeenPart + X->Vel*.55;
			const FVector2D Home = AngleTo(P->EyeLocation(),Goal);
			const FVector2D Old = AngleTo(P->EyeLocation(),LastSight);
			const float Turn = FMath::SmoothStep(1.75f,4.2f,T);
			const FVector2D Scan = Old + Diff(Home,Old)*Turn +
				FVector2D(8.5*FMath::Sin(Clock*.78),1.2*FMath::Sin(Clock*1.35))*Turn;
			Hand.Aim(Scan, FVector2D::ZeroVector, .28f, .8f);
			O.Look=Hand.Counts(Hand.Update(Dt,View(),P->ViewFov()),P->DegreesPerCount());
			O.bAim=false;
		}
		else if (FDinoSceneParams::Get().Scene==EDinoScene::Hunt &&
			FDinoSceneParams::Get().Species!=EDinoSpecies::None && FDinoSceneParams::Get().Species!=EDinoSpecies::Rifle)
		{
			// A narrow optic cannot find an animal outside the glass. Search
			// from the original bearing with the naked eye before raising it.
			const FVector2D Home = AngleTo(P->EyeLocation(),Goal);
			const FVector2D Scan = Home + FVector2D(29.*FMath::Sin(Clock*.78), -3.1+2.7*FMath::Sin(Clock*1.35));
			Hand.Aim(Scan, FVector2D::ZeroVector, .48f, .8f);
			O.Look=Hand.Counts(Hand.Update(Dt,View(),P->ViewFov()),P->DegreesPerCount());
			O.bAim=false;
		}
		else O.bAim=Clock>.52f;
		return;
	}
	ThinkTimer -= Dt; if (ThinkTimer <= 0) { ThinkTimer = R.FRandRange(.2f, .4f); Decide(Dt); }
	FSeen* S = Seen.IsValidIndex(Current) ? &Seen[Current] : nullptr;
	const FVector Me = P->GetActorLocation(), Eye = P->EyeLocation(); const FHunterRifle& G = P->Mechanism(); const UWorld* W = P->GetWorld();
	bRun = false; WantStance = EHunterStance::Stand; bool bAim = false, bFire = false, bHold = false; float Head = float(P->GetControlRotation().Yaw);

	// wind: a pinch of grass now and then, when nothing is close
	WindTimer -= Dt;
	if (WindTimer <= 0 && (Do == EDo::Walk || Do == EDo::Stalk || Do == EDo::Watch || Do == EDo::Follow) && Mode != EDinoAutoPlay::Shoot && !(S && S->bVisible && S->Share > .35f)) { O.bWind = true; WindTimer = R.FRandRange(45, 100); StopFor = 2.6f; const FVector V = FHunterEnv::Wind(W, Me); Wind = V.RotateAngleAxis(R.FRandRange(-12, 12), FVector::UpVector); bWindKnown = V.Size2D() > .4; Hand.Aim(View() + FVector2D(R.FRandRange(-8, 8), -10 - View().Y), FVector2D::ZeroVector, .3f, 2.f); LookTimer = 2.4f; }

	switch (Do)
	{
	case EDo::Walk:
	{
		// along game trails when there are any, else in long easy curves
		GoalTime -= Dt; FVector D = Goal - Me; D.Z = 0;
		if (GoalTime <= 0 || D.Size() < 350)
		{
			GoalTime = R.FRandRange(9, 22); const float Yaw = D.Size() > 350 || SteerYaw != 0 ? (SteerYaw != 0 ? SteerYaw : Head) : Head; float BestC = 1e9f; FVector B = Me + FRotator(0, Yaw, 0).Vector() * 2500.;
			for (int32 i = 0; i < 14; ++i)
			{
				const float A = R.FRandRange(-75, 75); const FVector X = Me + FRotator(0, Yaw + A, 0).Vector() * R.FRandRange(1200, 3500); float C = FMath::Abs(A) * .012f + R.FRandRange(0, .5f);
				const float Tr = FHunterEnv::TrailDistance(W, X); if (Tr >= 0) C += FMath::Min(Tr, 30.f) * .09f;
				float Z, De; FVector F; if (FHunterEnv::Water(W, X, Z, De, F) && De > .4f) C += 3; float H1, H2; if (FHunterEnv::HeightAt(W, X, H1) && FHunterEnv::HeightAt(W, Me, H2)) C += FMath::Abs(H1 - H2) * .0012f;
				if (Heard.Num() && Mode != EDinoAutoPlay::Walk) C -= .8f * float(FVector::DotProduct(Heard.Last().Dir, (X - Me).GetSafeNormal2D()));
				if (C < BestC) { BestC = C; B = X; }
			}
			Goal = B;
		}
		StopTimer -= Dt; if (StopTimer <= 0) { StopFor = R.FRandRange(2.5f, 6.f); StopTimer = R.FRandRange(14, 34); }
		StopFor -= Dt; if (StopFor <= 0) Travel(Goal, 300, O, Dt); else O.Move = FVector2D::ZeroVector;
		LookAround(Dt, SteerYaw != 0 ? SteerYaw : Head);
		if (Mode == EDinoAutoPlay::Walk) { InspectTimer -= Dt; if (InspectTimer < 0 && StopFor > 2) { O.bInspect = true; InspectTimer = R.FRandRange(60, 120); StopFor = 5; } }
		else WantStance = P->Speed() > 0 && Heard.Num() > 3 ? EHunterStance::Crouch : EHunterStance::Stand;
		break;
	}
	case EDo::Follow:
	{
		const UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(P);
		if (DoTime < 2.8f) { Gaze(LookSpot, .35f, 2.f); if (FVector::Dist2D(LookSpot, Me) > 170) Travel(LookSpot, 150, O, Dt); else WantStance = EHunterStance::Crouch; if (DoTime > 2.f && DoTime < 2.f + Dt) O.bExamine = true; break; }
		// next print in the direction of the last one, within what he can see on the ground
		if (T && FVector::Dist2D(Goal, Me) < 260)
		{
			TArray<FDinoTrack> Tr; T->TrailOf(FollowId, Tr, 400); const FDinoTrack* Nx = nullptr; double Bd = 900;
			for (const FDinoTrack& K : Tr) if (K.Id > LastTrack && K.Depth > .08f) { const double D = FVector::Dist2D(K.Location, Me); if (D < Bd && D > 220) { Bd = D; Nx = &K; } }
			if (Nx) { Goal = Nx->Location; LastTrack = Nx->Id; } else { FollowId = -7; GoalTime = 0; Go(EDo::Walk, TEXT("the tracks end here")); break; }
		}
		Travel(Goal, 120, O, Dt); LookTimer -= Dt; if (LookTimer <= 0) { LookTimer = R.FRandRange(.8f, 2.2f); bLookSpot = !bLookSpot; LookYaw = R.FRandRange(-30, 30); LookPitch = R.FRandRange(-6, 2); }
		if (bLookSpot) Hand.Aim(FVector2D(SteerYaw + LookYaw * .3f, -24), FVector2D::ZeroVector, .25f, 2.5f); else Hand.Aim(FVector2D(SteerYaw + LookYaw, LookPitch), FVector2D::ZeroVector, .25f, 2.5f);
		break;
	}
	case EDo::Search:
	{
		// eyes where the sound was, a slow sweep; if something stands in the way: first to a place with a view
		const FVector2D H = AngleTo(Eye, Hint); ScanT += Dt; WantStance = EHunterStance::Stand;
		if (S && S->bVisible) { Gaze(S->Chest, .4f, 1.2f); break; }
		if (bGoing)
		{
			if (Travel(Goal, 110, O, Dt)) { bGoing = false; ScanT = 0; }
			LookTimer -= Dt; if (LookTimer <= 0) { LookTimer = R.FRandRange(1.1f, 2.2f); LookYaw = R.FRand() < .7f ? R.FRandRange(-9, 9) : Wrap(SteerYaw - float(H.X)) * .8f; LookPitch = R.FRandRange(-5, 1); }
			Hand.Aim(FVector2D(H.X + LookYaw, LookPitch), FVector2D::ZeroVector, .3f, 2.2f);
			if (ScanT > 7.f) { bGoing = false; ScanT = 0; }
		}
		else
		{
			Hand.Aim(FVector2D(H.X + 11. * FMath::Sin(ScanT * 1.5 + .4) * FMath::Min(1.f, ScanT), FMath::Clamp(H.Y, -9., 9.) - .8), FVector2D::ZeroVector, .4f, 1.8f);
			if (ScanT > 1.5f && (ScanT > 3.6f || Screen(Eye, Hint) > 1.5f))
			{
				float Sc = 9; FVector X; const double Left = FVector::Dist2D(Hint, Me);
				if (Clock - HintTime > 9. && Current < 0) for (int32 I = Heard.Num() - 1; I >= 0; --I) if (Heard[I].Dist < 9000 && FMath::Abs(Wrap(float(Heard[I].Dir.Rotation().Yaw - H.X))) < 70.f) { Hint = Eye + Heard[I].Dir * FMath::Clamp(double(Heard[I].Dist), 1500., 6000.); HintTime = Clock; break; }
				if (Left < 900.) { bHint = false; GoalTime = 0; Go(EDo::Watch, TEXT("it is not here any more")); break; }
				if (FindSpot(Hint, 250, float(FMath::Min(1500., Left * .5)), 160, 1.f, X, Sc) && Sc < 3.f) Goal = X; else Goal = Me + (Hint - Me).GetSafeNormal2D().RotateAngleAxis(R.FRandRange(-20, 20), FVector::UpVector) * FMath::Min(1100., Left * .5);
				bGoing = true; ScanT = 0; LookTimer = 0;
			}
		}
		break;
	}
	case EDo::Glass:
		if (!S) { Go(EDo::Watch, TEXT("lost it, look and listen")); break; }
		WantStance = P->Stance(); bAim = DoTime > .1f; Through(*S, S->Chest + S->Vel * FMath::Min(.6, Clock - S->Last), Dt, .4f, .72f, O);
		if (P->Rifle().bScoped) { GlassT += Dt; if (S->bVisible) StillT += Dt; }
		break;
	case EDo::Stalk:
	{
		if (!S) { Go(EDo::Watch, TEXT("lost it, look and listen")); break; }
		const float D = float(FVector::Dist2D(S->Pos, Me)) * .01f; GoalTime -= Dt; S->StalkTime += Dt;
		if (GoalTime <= 0)
		{
			// the next leg of the approach: nearer, wind in the face, and a place from which the animal is in view
			Goal = StalkPoint(*S); FVector To_ = Goal - Me; To_.Z = 0; const double L = FMath::Min(1300., To_.Size()); Goal = Me + To_.GetSafeNormal() * L; GoalTime = R.FRandRange(4, 7);
			FVector X; float Sc; if (FindSpot(S->Chest, 250, 1300, 155, S->Share < .4f ? .5f : 1.2f, X, Sc, S) && Sc < 1.6f && (S->Share < .5f || D < 55.f)) Goal = X;
		}
		StopFor -= Dt; StopTimer -= Dt; if (StopTimer <= 0) { StopTimer = R.FRandRange(6, 12); StopFor = R.FRandRange(.8f, 1.8f); }
		if (StopFor <= 0) { if (Travel(Goal, 160, O, Dt)) GoalTime = 0; IdleT = P->Speed() < .2f ? IdleT + Dt : 0.f; if (IdleT > 1.4f) { IdleT = 0; GoalTime = 0; bNoWay = false; } }
		O.bJog = (S->bHit && D > 60 && S->Alarm == EDinoAlarm::Flight) || (D > 48 && S->Share < .15f && Clock - S->Last > 1.5);
		WantStance = Clock - S->Last < 5. && (S->Alarm == EDinoAlarm::Attentive || (D < 45 && !S->bHit)) && P->Standing().Bed != EDinoSurface::Grass ? EHunterStance::Crouch : EHunterStance::Stand;
		LookTimer -= Dt; if (LookTimer <= 0) { bLookSpot = !bLookSpot || R.FRand() < .5f; LookTimer = bLookSpot ? R.FRandRange(1.8f, 3.6f) : R.FRandRange(.6f, 1.1f); LookYaw = R.FRandRange(-12, 12); LookPitch = R.FRandRange(-15, -4); }
		if (bLookSpot || StopFor > 0 || (D < 40.f && Clock-S->Last < 3.)) Gaze(S->Chest + S->Vel * FMath::Min(1.5, Clock - S->Last), .3f, 1.8f); else Hand.Aim(FVector2D(SteerYaw + LookYaw, LookPitch), FVector2D::ZeroVector, .28f, 2.5f);
		break;
	}
	case EDo::Hide: WantStance = EHunterStance::Crouch; if (S) Gaze(S->Chest, .15f, 1.4f); break;
	case EDo::Watch:
		if (S && Clock - S->Last < 20) { WantStance = P->Stance(); Gaze(S->Chest + S->Vel * FMath::Min(3., Clock - S->Last), .35f, 1.5f); }
		else LookAround(Dt, Heard.Num() ? float(Heard.Last().Dir.Rotation().Yaw) : Head);
		break;
	case EDo::Adjust:
		WantStance = P->Stance();
		if (S) Gaze(S->SeenPart, .45f, 1.25f);
		if (!S || DoTime > 5.5f || Travel(Goal,40,O,Dt)) Go(EDo::Watch, TEXT("here it should be free"));
		break;
	case EDo::Setup:
	case EDo::Shoot:
	{
		if (!S) { Go(EDo::Watch, TEXT("lost it, look and listen")); break; }
		// stays on the eye for a moment when it steps behind a trunk; then over the scope
		if (!bFireKey && !S->bVisible && Clock - S->Last > (P->Rifle().bScoped ? 2.1 : 1.2))
		{
			bDecidedAim = false;
			Go(EDo::Watch, TEXT("lost sight, check over the scope"));
			break;
		}
		const FRifleAnimState& A = P->Rifle(); const float D = float(FVector::Dist(S->Chest, Eye)) * .01f;
		const bool bSmall = S->Who.IsValid() && S->Who->Who.Species == EDinoSpecies::Deinonychus;
		const bool bPlated = S->Who.IsValid() && S->Who->Who.Species == EDinoSpecies::Ankylosaurus;
		const bool bUrgent = bPlated ? D < 10.f : S->bHit || S->Alarm >= (bSmall ? EDinoAlarm::Flight : EDinoAlarm::Alarmed) || D < (bSmall ? 9 : 16);
		if (!bDecidedAim)
		{
			// low only where the view stays free: not in tall grass, not behind a fern
			bLow = false; HiddenT = NoLaneT = 0; StillNeed = R.FRandRange(1.35f, 2.1f) * (bUrgent ? .9f : 1.f);
			if (P->Stance() == EHunterStance::Crouch) bLow = true;
			else if (!bUrgent && A.AimBlend < .2f && D > 25 && P->Standing().Bed != EDinoSurface::Grass) { const float T = S->Who.IsValid() ? Sight.Share(P, Eye - FVector(0, 0, 57), S->Who.Get()) : -1.f; bLow = T >= 0.f ? T > S->Share - .06f : Screen(Eye - FVector(0, 0, 57), S->Chest) < Screen(Eye, S->Chest) + .15f; }
			if (S->Vel.Size2D() > 150. || A.bScoped) StillNeed *= .6f;                   // it moves, or he has been looking through the glass already
		}
		WantStance = A.AimBlend > .15f || bUrgent ? P->Stance() : bLow ? EHunterStance::Crouch : EHunterStance::Stand;
		if (!bDecidedAim)
		{
			bDecidedAim = true; RangeGuess = D * S->ErrRange; OnTarget = 0; SqueezeAt = R.FRandRange(.12f, .5f);
			// the hand is not a machine: a fixed error of this shot
			const float Sig = 3.5f + D * .035f * (1.f + P->Vitals().BreathEffort() * 1.5f) + (bUrgent ? 4.f : 0.f); auto N = [&] { return (R.FRand() + R.FRand() + R.FRand() - 1.5f) * 1.15f; }; S->ErrAim = FVector(0, N(), N()) * Sig;
		}
		if ((DoTime > .5f || A.AimBlend > .3f) && G.Loaded() > 0) bAim = true;
		if (G.Loaded() == 0 && G.GetPhase() == EHunterRiflePhase::BoltOpen) { LoadTimer -= Dt; if (LoadTimer <= 0) { O.bLoad = true; LoadTimer = R.FRandRange(.9f, 1.3f); } bAim = false; }
		// point of aim: behind the shoulder, higher for a far one, ahead of a moving one
		const float Tof = FHunterBallistics::TimeTo(FMath::Clamp(RangeGuess, 0.f, 550.f)); const float Drop = -FHunterBallistics::DropAt(FMath::Clamp(RangeGuess, 0.f, 550.f)) * 100.f;
		const FVector Dir = (S->Spot() - Eye).GetSafeNormal(), Rt = FVector::CrossProduct(FVector::UpVector, Dir).GetSafeNormal();
		const double Old = Clock - S->Last; const FVector Lead = S->Vel * (Tof * (bUrgent ? .85f : 1.f) + float(Old));
		// Choose the low side of the silhouette under the scutes. Retain
		// the measured lead, visual estimation error and normal lane test.
		const double Low = bPlated ? .174*FMath::Clamp(S->Chest.Z-S->Pos.Z, 52., 139.) : 0.;
		const FVector Aim = S->Spot() + Lead + Rt * S->ErrAim.Y + FVector(0, 0, S->ErrAim.Z + FMath::Max(-6.f, Drop) - Low);
		const FVector2D Drift(FMath::RadiansToDegrees(float(FVector::DotProduct(S->Vel, Rt)) / FMath::Max(100.f, D * 100)), FMath::RadiansToDegrees(float(S->Vel.Z) / FMath::Max(100.f, D * 100)));
		const float Zone = FMath::RadiansToDegrees((bSmall ? 5.f : 9.f) / FMath::Max(500.f, D * 100));
		if (A.bScoped) { const FVector2D Sway(P->Vitals().Sway); FVector2D To_ = AngleTo(Eye, Aim); Hand.Aim(To_ - Sway * .55f, Drift, bUrgent ? .7f : .35f, FMath::Max(Zone * .8f, P->ViewFov() * .006f)); }
		else Hand.Aim(AngleTo(Eye, S->Chest), Drift, bUrgent ? .8f : .45f, .7f);
		if (A.bScoped)
		{
			if (Do != EDo::Shoot) Go(EDo::Shoot, TEXT("aims"));
			Through(*S, S->Chest, Dt, -1.f, bUrgent ? .62f : .85f, O);
			// where the reticle really is, against where he wants it: what a man sees in the glass
			const FVector2D Now2(P->ViewRotation().Yaw, P->ViewRotation().Pitch); const FVector2D Er = Diff(AngleTo(Eye, Aim), Now2); const float Off = float(Er.Size());
			const FVector Side = FRotator(0, S->Yaw, 0).Vector(); const float Broad = FMath::Abs(float(FVector::CrossProduct(Side, Dir).Z)); const bool bGoodSide = Broad > (bSmall ? .61f : .5f) || bUrgent || DoTime > Patience || Mode == EDinoAutoPlay::Shoot;
			// what the eye needs before the finger moves: pupil centred, the animal in the glass, the reticle quiet on it
			const bool bEye = P->Rifle().EyeOffset.Size() < .30f;
			HiddenT = S->bVisible && S->Share > .2f ? 0.f : HiddenT + Dt;
			StillT = S->bVisible && S->Share > .24f && Off < FMath::Max(Zone * 5.f, P->ViewFov() * .055f) ? StillT + Dt : FMath::Max(0.f, StillT - Dt * 1.2f);
			const float Settle = FDinoSceneParams::Get().Camera==EDinoCamera::Scope ? 2.95f : StillNeed;
			bHold = StillT > .35f && Off < Zone * 9 && !P->Vitals().bGasp && (HoldT < P->Vitals().HoldLimit * .85f) && G.ReadyToFire() && bGoodSide; HoldT = bHold ? HoldT + Dt : FMath::Max(0.f, HoldT - Dt * 1.5f);
			const float Accept = Zone * (bUrgent ? (bSmall ? 1.65f : 2.4f) : 1.f) * (1.f + HoldT * .12f + FMath::Max(0.f, DoTime - 4.f) * .25f);
			const bool bLane = S->bVisible && (S->VisibleParts & (S->bHaunch ? 4 : 1)) && Off < Accept && ClearLine(Eye, Aim) && FHunterEnv::Cover(W, Eye, Aim) < 1.5f;
			NoLaneT = bLane || Off > Accept * 3.f ? FMath::Max(0.f, NoLaneT - Dt) : ClearLine(Eye, Aim) && FHunterEnv::Cover(W, Eye, Aim) < 1.5f ? FMath::Max(0.f, NoLaneT - Dt) : NoLaneT + Dt;
			OnTarget = bLane ? OnTarget + Dt : FMath::Max(0.f, OnTarget - Dt * 3);
			if (bLane && !bFireKey && OnTarget > SqueezeAt * (bUrgent ? .3f : .6f) && StillT > Settle && bEye && (bGoodSide || DoTime > 8.f) && G.ReadyToFire()) { bFireKey = true; PressDelay = R.FRandRange(.35f, .8f); ShotAt = S->Pos; ShotsBeforePull=G.Fired; }
			if (!bFireKey && (DoTime > 14 || HiddenT > 2.6f || NoLaneT > 3.2f)) { HiddenT = NoLaneT = 0; AimFrom = Me; AimFromAt = Clock; S->StalkTime = 0; StalkFor = 4; Go(EDo::Stalk, TEXT("no clean shot from here")); break; }
		}
		if (bFireKey) { PressDelay -= Dt; bFire = true; bAim = true; if (PressDelay <= 0 && G.Fired>ShotsBeforePull) { LastShot=Clock; ++ShotsTaken; ++ShotsHere; bFireKey = false; bFire = false; bDecidedAim = false; StillT = 0; Go(EDo::After, TEXT("shot, look what it does")); } else if (PressDelay < -1.5f) bFireKey = false; }
		break;
	}
	case EDo::After:
	{
		// the bolt goes by itself when the button is free; the eye stays in the glass as long as there is something in it
		const double Gone = S ? Clock - S->Last : 99.; WantStance = P->Stance();
		if (S)
		{
			const FVector At = S->Chest + S->Vel * FMath::Min(1.2, Gone); const double Dist = FMath::Max(300., FVector::Dist(At, Eye));
			const float Swing = FMath::RadiansToDegrees(float(FVector::CrossProduct(S->Vel, (At - Eye).GetSafeNormal()).Size() / Dist));     // deg/s it crosses the view
			const bool bKeep = P->Rifle().AimBlend > .5f;
			bAim = Gone < 1.3 && (G.Loaded() > 0 ? Swing < (bKeep ? 17.f : 9.f) && Dist > 1800. : DoTime < 1.5f);
			Through(*S, At, Dt, .62f, .6f, O);
			if (P->Rifle().bScoped && S->bVisible) StillT += Dt;
		}
		if ((DoTime > 3.f || G.Loaded() == 0) && !bAim && G.Loaded() < G.Capacity() - 1) { LoadTimer -= Dt; if (LoadTimer <= 0) { O.bLoad = true; LoadTimer = R.FRandRange(.95f, 1.4f); } }
		break;
	}
	case EDo::Trail:
	{
		const UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(P);
		// two or three cartridges first, the eyes where it went; the rest while walking
		const bool bEmptyBreech = G.Loaded()==0 && G.GetPhase()==EHunterRiflePhase::BoltOpen;
		if (bEmptyBreech || (G.Loaded() < G.Capacity() - 1 && DoTime < 9.f))
		{
			LoadTimer -= Dt;
			if (LoadTimer <= 0 && DoTime>.4f && !G.HasCartridgeInHand())
			{ O.bLoad = true; LoadTimer = R.FRandRange(.87f,1.15f); }
			if (DoTime < (G.Loaded() < 2 ? 2.8f : 1.f)) { Gaze(LastSight.IsNearlyZero() ? ShotAt : LastSight, .3f, 2.7f); break; }
		}
		const FVector Feet = P->Standing().bValid ? P->Standing().Point : Me-FVector(0,0,85);
		CheckSign-=Dt;
		SinceSign+=Dt;
		const bool bNear = FVector::Dist2D(Goal,Me)<310;
		if (T && WoundedId>0 && CheckSign<=0)
		{
			CheckSign=.34f;
			int32 NextId; FVector Mark, Heading; bool bBlood=false;
			if (T->NextSign(WoundedId,TrailId,Feet,TrailAxis,bLookSpot?815.f:700.f,NextId,Mark,Heading,bBlood))
			{
				const bool bWrite = !TrailId || SinceSign>4 || (bBlood && NextId-TrailId>6) || NextId-TrailId>96;
				FVector To = (Mark-TrailEnd).GetSafeNormal2D();
				if (Heading.IsNearlyZero()) Heading=To;
				if (!Heading.IsNearlyZero()) TrailAxis=(Heading*.74+To*.26).GetSafeNormal2D();
				TrailId=NextId; TrailEnd=Mark;
				Goal=Mark+TrailAxis*110.; SearchLeg=0; SinceSign=0;
				if (bWrite) FHunterEnv::Event(TEXT("trail"), P, Mark,
					FString::Printf(TEXT("{\"id\":%d,\"sign\":%d,\"kind\":\"%s\"}"),WoundedId,TrailId,bBlood?TEXT("blood"):TEXT("print")));
				// the first blood deserves a stop, later marks a short look
				if (Clock > NextSignLook && (bBlood || !bBloodSeen))
				{
					SignAt = Mark; SignUntil = Clock + (bBlood && !bBloodSeen ? 2.1 : R.FRandRange(.55f, .9f)); NextSignLook = Clock + R.FRandRange(3.6f, 6.f);
					if (bBlood && !bBloodSeen) { bBloodSeen = true; StopFor = 1.5f; FHunterEnv::Event(TEXT("stage"), P, Mark, TEXT("{\"autopilot\":\"blood\"}")); }
				}
			}
		}
		if (bBloodSeen && Clock < SignUntil && P->Looking().Kind == FHunterExamine::EKind::Blood && StopFor > .2f && StopFor < .2f + Dt * 1.5f) O.bExamine = true;
		if (bNoWay && FVector::Dist2D(CrossA, Me) < 420.) { bGoing = false; ScanT = 0; if (!TrailAxis.IsNearlyZero() && FVector::Dist2D(LastSight, Me) < 1500.) LastSight = Me + TrailAxis * 7000.; Go(EDo::Overlook, TEXT("the water is too deep: look at the other bank")); break; }
		if (bNear && SinceSign>1.f)
		{
			// Water can interrupt a trail. Search the bank along the last visible
			// direction first, then cast to either side. The body is found by sight.
			if (SearchLeg==0 && !TrailId && FVector::Dist2D(LastSight,ShotAt)>440 && WoundedId)
			{
				Goal=LastSight; TrailEnd=Goal;
			}
			else
			{
				const float Arc[]={0, -19, 22, -43, 61, -82, 105, -138, 150};
				const int32 I=FMath::Clamp(SearchLeg,0,8);
				const float Dist=I==0 ? 1110.f : (I<4 ? 1710.f : 800.f);
				Goal=TrailEnd+TrailAxis.RotateAngleAxis(Arc[I]+R.FRandRange(-6,6),FVector::UpVector)*Dist;
			}
			++SearchLeg;
			if (SearchLeg>(WoundedId?8:2) || SinceSign>80.f)
			{
				ShotsTaken=0; WoundedId=0; GoalTime=0; Go(EDo::Walk,TEXT("the signs end here")); break;
			}
		}
		StopFor -= Dt;
		if (StopFor <= 0) { O.bJog = FVector::Dist2D(Goal, Me) > 1500. && G.GetPhase() == EHunterRiflePhase::Ready && SinceSign > 2.f; Travel(Goal,120,O,Dt); }
		// eyes up: the way ahead and where it ran; down only to a mark that is there
		LookTimer-=Dt;
		if (LookTimer<=0)
		{
			LookTimer=R.FRandRange(1.f,2.1f); const float Wy = !LastSight.IsNearlyZero() && FVector::Dist2D(LastSight, Me) > 1200. ? Wrap(float(AngleTo(Eye, LastSight).X) - SteerYaw) : R.FRandRange(-35, 35);
			bLookSpot = !bLookSpot; LookYaw = bLookSpot ? FMath::Clamp(Wy, -70.f, 70.f) : R.FRandRange(-14, 14); LookPitch = R.FRandRange(-8, 0);
		}
		if (Clock < SignUntil) Gaze(SignAt, .42f, 2.f); else Hand.Aim(FVector2D(SteerYaw+LookYaw, LookPitch),FVector2D::ZeroVector,.3f,2.2f);
		break;
	}
	case EDo::Overlook:
	{
		// a place with a view, then the other side: first the eyes, then the glass, slowly from one end to the other
		const FVector At = LastSight.IsNearlyZero() ? ShotAt : LastSight; const FVector2D H = AngleTo(Eye, At); ScanT += Dt;
		if (!bGoing && ScanT < 1.f && ScanT + Dt >= 1.f && Screen(Eye, At) > 1.2f) { FVector X; float Sc; if (FindSpot(At, 150, 900, 160, 0.f, X, Sc) && Sc < 3.f) { Goal = X; bGoing = true; } }
		if (bGoing) { bNoWay = false; CrossFor = Goal; CrossTimer = 99; if (Travel(Goal, 90, O, Dt) || DoTime > 6.f) { bGoing = false; ScanT = 1.f; } }
		const float Sw = FMath::Max(0.f, ScanT - 1.f); bAim = !bGoing && Sw > 1.8f && Sw < 7.8f && G.Loaded() > 0 && G.GetPhase() == EHunterRiflePhase::Ready;
		Hand.Aim(FVector2D(H.X + (bAim ? 13. : 20.) * FMath::Sin(Sw * (bAim ? .62 : 1.1)), FMath::Clamp(H.Y, -8., 8.)), FVector2D::ZeroVector, P->Rifle().bScoped ? .2f : .35f, P->Rifle().bScoped ? .8f : 2.f);
		if (!bAim && G.Loaded() < G.Capacity() - 1) { LoadTimer -= Dt; if (LoadTimer <= 0) { O.bLoad = true; LoadTimer = R.FRandRange(.95f, 1.4f); } }
		break;
	}
	case EDo::Approach:
	{
		if (G.Loaded() < G.Capacity() && DoTime < 7) { LoadTimer -= Dt; if (LoadTimer <= 0) { O.bLoad = true; LoadTimer = R.FRandRange(.95f, 1.5f); } }
		const bool bAtBody = P->Looking().Kind==FHunterExamine::EKind::Trophy &&
			P->Looking().Id==WoundedId && FVector::Dist2D(Goal, Me)<675.;
		O.bJog = FVector::Dist2D(Goal, Me) > 2500. && G.GetPhase() == EHunterRiflePhase::Ready; const bool bThere = DoTime > 1.5f && (bAtBody || Travel(Goal, 370, O, Dt)); LookTimer -= Dt; if (LookTimer <= 0) { bLookSpot = R.FRand() < .6f; LookTimer = R.FRandRange(1, 2.6f); LookYaw = R.FRandRange(-35, 35); }
		if (bLookSpot || bThere) Gaze(Goal, .3f, 1.8f); else Hand.Aim(FVector2D(SteerYaw + LookYaw, -5), FVector2D::ZeroVector, .25f, 2.5f);
		if (bNoWay && FVector::Dist2D(CrossA, Me) < 300.) { Gaze(Goal, .3f, 1.8f); if (DoTime > 14.f) { bExamined = true; GoalTime = 0; Go(EDo::Walk, TEXT("it lies beyond the water")); break; } }
		if (bThere) Go(EDo::Trophy, TEXT("stands at the animal"));
		break;
	}
	case EDo::Trophy:
		if (DoTime > .8f && DoTime < 3.f) WantStance = EHunterStance::Crouch; Gaze(Goal + FVector(0, 0, -20 + 25 * FMath::Sin(DoTime)), .25f, 1.5f);
		if (DoTime > 2.2f && !bExamined)
		{
			if(P->Looking().Kind==FHunterExamine::EKind::Trophy && P->Looking().Id==WoundedId)
			{ bExamined=true; O.bExamine=true; }
			else if (DoTime>3.1f) Travel(Goal,165,O,Dt);
		}
		if (DoTime > 9.f) { ShotsTaken = 0; GoalTime = 0; FollowId=WoundedId; WoundedId=0; Seen.RemoveAll([](const FSeen& X) { return X.bDown; }); Current = -1; bExamined = false; Go(EDo::Walk, TEXT("walk and look")); }
		break;
	case EDo::Danger: Danger(Dt, O, bAim, bFire); break;
	case EDo::ReloadShow:
	{
		// a quiet demonstration for the camera: shots, bolt, five cartridges one by one, a look at the rifle
		const float C = FMath::Fmod(DoTime, 34.f); bAim = C > 1.5f && C < 8.6f; 
		LookAround(Dt * (bAim ? 0.f : .6f), LookSpot.X != 0 ? float(LookSpot.X) : (LookSpot.X = Head, Head));
		if (bAim) Hand.Aim(FVector2D(LookSpot.X, 1.5), FVector2D::ZeroVector, .4f, .3f);
		for (float X : { 3.4f, 6.2f }) if (C > X && C < X + .55f) bFire = true;
		if (C > 10.f && C < 21.f) { LoadTimer -= Dt; if (LoadTimer <= 0 && G.Loaded() + (G.HasCartridgeInHand() ? 1 : 0) < 5) { O.bLoad = true; LoadTimer = R.FRandRange(1.15f, 1.4f); } }
		if (C > 24.f && C < 24.f + Dt) O.bInspect = true;
		break;
	}
	}

	// a branch breaks, a call: the head turns there for a moment, the legs go on
	if (Clock < HeardUntil && Clock > SignUntil && (Do == EDo::Walk || Do == EDo::Trail || Do == EDo::Follow || (Do == EDo::Search && bGoing))) Gaze(HeardAt, .5f, 3.f);
	if (O.bExamine && Do!=EDo::Trophy && P->Looking().Kind!=FHunterExamine::EKind::Track &&
		P->Looking().Kind!=FHunterExamine::EKind::Blood) O.bExamine=false;
	// stance: one key, not too often
	StanceTimer -= Dt;
	if (StanceTimer <= 0 && P->Stance() != WantStance && !P->Rifle().bScoped) { if (WantStance == EHunterStance::Crouch || P->Stance() == EHunterStance::Crouch) O.bCrouch = true; else O.bProne = true; StanceTimer = R.FRandRange(1.2f, 2.2f); }
	if (Do == EDo::Setup && P->Stance() != WantStance && P->Rifle().AimBlend < .15f) bAim = false;
	// one raise is one raise: not down again at once, not up again at once. A charge does not ask.
	if (Do != EDo::ReloadShow && Mode != EDinoAutoPlay::None)
	{
		if (bAim && !bAimKey) { if (Clock < AimBlock && Do != EDo::Danger) bAim = false; else { AimUp = Clock; StillT = 0; } }
		else if (!bAim && bAimKey) { if (Clock - AimUp < 1.1 && Do != EDo::Danger && G.Loaded() > 0) bAim = true; else AimBlock = Clock + 2.1; }
		bAimKey = bAim;
	}
	if (bAim) { O.bSprint = false; if (P->Rifle().bScoped) O.Move = FVector2D::ZeroVector; }
	O.bAim = bAim; O.bFire = bFire; if (bHold) O.bSprint = true;
	const FVector2D Deg = Hand.Update(Dt, View(), P->ViewFov());
	O.Look = Hand.Counts(Deg, P->DegreesPerCount());
}
