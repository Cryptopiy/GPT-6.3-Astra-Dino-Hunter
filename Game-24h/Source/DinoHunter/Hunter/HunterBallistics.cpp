#include "Hunter/HunterBallistics.h"
#include "Hunter/HunterTypes.h"
#include "Hunter/HunterEnv.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Core/DinoContact.h"
#include "Dino/Dinosaur.h"
#include "Fx/DinoFx.h"
#include "Sound/DinoSound.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/PlayerController.h"

// Mach, Cd of the standard projectiles
static const float G7[][2] = { {0,.1198f},{.1f,.1196f},{.2f,.1193f},{.3f,.1194f},{.4f,.1193f},{.5f,.1194f},{.6f,.1194f},{.65f,.1197f},{.7f,.1202f},{.725f,.1207f},{.75f,.1215f},{.775f,.1226f},{.8f,.1242f},{.825f,.1266f},
	{.85f,.1306f},{.875f,.1368f},{.9f,.1464f},{.925f,.166f},{.95f,.2054f},{.975f,.2993f},{1,.3803f},{1.025f,.4015f},{1.05f,.4043f},{1.075f,.4034f},{1.1f,.4014f},{1.125f,.3987f},{1.15f,.3955f},{1.2f,.3884f},{1.25f,.381f},{1.3f,.3732f},
	{1.35f,.3657f},{1.4f,.358f},{1.5f,.344f},{1.55f,.3376f},{1.6f,.3315f},{1.65f,.326f},{1.7f,.3209f},{1.75f,.316f},{1.8f,.3117f},{1.85f,.3078f},{1.9f,.3042f},{1.95f,.301f},{2,.298f},{2.05f,.2951f},{2.1f,.2922f},{2.15f,.2892f},
	{2.2f,.2864f},{2.25f,.2835f},{2.3f,.2807f},{2.35f,.2779f},{2.4f,.2752f},{2.45f,.2725f},{2.5f,.2697f},{2.55f,.267f},{2.6f,.2643f},{2.65f,.2615f},{2.7f,.2588f},{2.75f,.2561f},{2.8f,.2533f},{2.85f,.2506f},{2.9f,.2479f},{2.95f,.2451f},{3,.2424f} };
static const float G1[][2] = { {0,.2629f},{.1f,.2487f},{.2f,.2344f},{.3f,.2214f},{.4f,.2104f},{.5f,.2032f},{.6f,.2034f},{.7f,.2165f},{.75f,.2313f},{.8f,.2546f},{.85f,.2901f},{.9f,.3415f},{.95f,.4084f},{1,.4805f},{1.05f,.5427f},{1.1f,.5883f},
	{1.15f,.6191f},{1.2f,.6393f},{1.3f,.6589f},{1.4f,.6625f},{1.5f,.6573f},{1.6f,.6474f},{1.7f,.6347f},{1.8f,.621f},{1.9f,.6072f},{2,.5934f},{2.1f,.5804f},{2.2f,.5685f},{2.3f,.5577f},{2.4f,.5481f},{2.5f,.5397f},{2.6f,.5325f},{2.7f,.5264f},{2.8f,.5211f},{2.9f,.5168f},{3,.5133f} };

template <int32 N> static float Cd(const float (&T)[N][2], float M)
{
	if (M >= T[N - 1][0]) return T[N - 1][1];
	int32 A = 0, B = N - 1;
	while (B - A > 1) { const int32 C = (A + B) / 2; if (T[C][0] <= M) A = C; else B = C; }
	return FMath::Lerp(T[A][1], T[B][1], (M - T[A][0]) / (T[B][0] - T[A][0]));
}

float FHunterBallistics::Drag(float V, float Bc, bool bG1)
{
	const float M = V / 340.3f;
	return 1.225f * PI * V * V * (bG1 ? Cd(G1, M) : Cd(G7, M)) / (8.f * 703.07f * Bc);
}

void FHunterBallistics::Advance(FVector& P, FVector& V, const FVector& Wind, float Bc, float Dt, bool bG1)
{
	auto Acc = [&](const FVector& U) { const FVector R = U - Wind; const double S = R.Size(); return (S > .1 ? R * (-Drag(float(S), Bc, bG1) / S) : FVector::ZeroVector) + FVector(0, 0, -9.80665); };
	const FVector Vm = V + Acc(V) * (Dt * .5);
	const FVector Am = Acc(Vm);
	P += Vm * Dt; V += Am * Dt;
}

static void FlyTable(float V0, float Bc, float Elev, float Sight, float Wind, TConstArrayView<float> Ranges, TArray<FHunterBallistics::FRow>& Out, bool bG1)
{
	FVector P(0, 0, -Sight), V(V0 * FMath::Cos(Elev), 0, V0 * FMath::Sin(Elev));
	float T = 0; int32 i = 0; const float Dt = .0005f;
	while (i < Ranges.Num() && T < 6.f)
	{
		const FVector P0 = P, V0v = V;
		FHunterBallistics::Advance(P, V, FVector(0, Wind, 0), Bc, Dt, bG1);
		while (i < Ranges.Num() && P.X >= Ranges[i])
		{
			const double F = (Ranges[i] - P0.X) / (P.X - P0.X); const FVector Q = FMath::Lerp(P0, P, F);
			Out.Add({ Ranges[i], float(Q.Z), float(Q.Y), float(FMath::Lerp(V0v, V, F).Size()), T + float(F) * Dt }); ++i;
		}
		T += Dt;
	}
}

float FHunterBallistics::SolveElevation(float V0, float Bc, float Zero, float Sight, bool bG1)
{
	float E = 0;
	for (int32 i = 0; i < 6; ++i) { TArray<FRow> R; const float Z[] = { Zero }; FlyTable(V0, Bc, E, Sight, 0, Z, R, bG1); if (R.Num()) E -= R[0].Drop / Zero; }
	return E;
}

void FHunterBallistics::Table(float V0, float Bc, float Zero, float Sight, float Wind, TConstArrayView<float> Ranges, TArray<FRow>& Out, bool bG1)
{
	Out.Reset(); FlyTable(V0, Bc, SolveElevation(V0, Bc, Zero, Sight, bG1), Sight, Wind, Ranges, Out, bG1);
}

namespace
{
	struct FOwn
	{
		float Elev = 0; TArray<FHunterBallistics::FRow> Rows;
		FOwn()
		{
			const FHunterConfig& C = FHunterConfig::Get();
			Elev = FHunterBallistics::SolveElevation(C.MuzzleVelocity, C.BcG7, C.Zero, C.SightHeight * .01f);
			TArray<float> R; for (int32 i = 0; i <= 60; ++i) R.Add(i * 10.f + .01f);
			FlyTable(C.MuzzleVelocity, C.BcG7, Elev, C.SightHeight * .01f, 0, R, Rows, false);
		}
		float Read(float Range, float FHunterBallistics::FRow::* M) const
		{
			const float X = FMath::Clamp(Range / 10.f, 0.f, float(Rows.Num()) - 1.001f); const int32 i = int32(X);
			return FMath::Lerp(Rows[i].*M, Rows[i + 1].*M, X - i);
		}
	};
	const FOwn& Own() { static FOwn O; return O; }
}
float FHunterBallistics::ZeroElevation() { return Own().Elev; }
float FHunterBallistics::DropAt(float R) { return Own().Read(R, &FRow::Drop); }
float FHunterBallistics::TimeTo(float R) { return Own().Read(R, &FRow::Time); }

// ---------------------------------------------------------------------------------------------------------------------------------

UHunterBulletSubsystem* UHunterBulletSubsystem::Get(const UObject* Ctx)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UHunterBulletSubsystem>() : nullptr;
}

FBox UHunterBulletSubsystem::BoundsOf(const ADinosaur* D)
{
	FBox B(ForceInit);
	if (D->Body && D->Body->GetSkinnedAsset()) B = D->Body->Bounds.GetBox();
	if (!B.IsValid) B = D->GetComponentsBoundingBox(true);
	return B.IsValid ? B.ExpandBy(40.) : FBox::BuildAABB(D->GetActorLocation() + FVector(0, 0, 150), FVector(500));
}

int32 UHunterBulletSubsystem::Fire(const FVector& Muzzle, const FVector& Direction, AActor* Shooter)
{
	const FHunterConfig& C = FHunterConfig::Get();
	FHunterBullet B; B.Id = NextId++; B.Pos = B.Muzzle = Muzzle; B.Shooter = Shooter; B.Mass = C.BulletMass;
	FRandomStream R = FDinoRandom::Stream(TEXT("shot"), B.Id);
	const FQuat Q = Direction.ToOrientationQuat();
	auto Gauss = [&R] { return FMath::Sqrt(-2.f * FMath::Loge(FMath::Max(1e-6f, R.FRand()))) * FMath::Cos(2 * PI * R.FRand()); };
	const FVector Dir = (Direction + (Q.GetRightVector() * Gauss() + Q.GetUpVector() * Gauss()) * C.SpreadMrad * .001f).GetSafeNormal();
	B.Vel = Dir * C.MuzzleVelocity * (1.f + .003f * Gauss()) * 100.f;
	Bullets.Add(B);
	return B.Id;
}

const FHunterBullet* UHunterBulletSubsystem::Find(int32 Id) const { return Bullets.FindByPredicate([Id](const FHunterBullet& B) { return B.Id == Id; }); }

ADinosaur* UHunterBulletSubsystem::Predict(const FVector& Muzzle, const FVector& Direction, const AActor* Shooter, FVector& OutPoint, float& OutTime) const
{
	const FHunterConfig& C = FHunterConfig::Get();
	FVector P = Muzzle * .01, V = Direction * C.MuzzleVelocity; float T = 0;
	TArray<TPair<ADinosaur*, FVector>> Near;
	for (TActorIterator<ADinosaur> It(GetWorld()); It; ++It) if (It->IsAlive()) Near.Emplace(*It, It->GetVelocity());
	FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterPredict), true, Shooter); for (const auto& N : Near) Q.AddIgnoredActor(N.Key);
	const float Dt = .004f;
	while (T < 1.2f)
	{
		const FVector A = P * 100.;
		FHunterBallistics::Advance(P, V, FHunterEnv::Wind(GetWorld(), A), C.BcG7, Dt); T += Dt;
		FVector B = P * 100.; FHitResult H; const bool bSolid = GetWorld()->LineTraceSingleByChannel(H, A, B, ECC_Visibility, Q);
		if (bSolid) B = H.ImpactPoint;
		for (const auto& N : Near)
		{
			// near the chest: that is what counts as a clean shot
			const FVector Chest = N.Key->ChestLocation() + N.Value * T;
			const FVector X = FMath::ClosestPointOnSegment(Chest, A, B);
			const float Body = FMath::Clamp(float(BoundsOf(N.Key).GetSize().Z) * .16f, 25.f, 80.f);
			if (FVector::DistSquared(X, Chest) < Body * Body) { OutPoint = X; OutTime = T; return N.Key; }
		}
		if (bSolid) return nullptr;
	}
	return nullptr;
}

void UHunterBulletSubsystem::PlayDelayed(FName Sound, const FVector& Location, float Db, float Pitch)
{
	FVector Ear = Location; FRotator R;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController()) PC->GetPlayerViewPoint(Ear, R);
	Late.Add({ Sound, Location, Db, Pitch, float(FVector::Dist(Ear, Location) / 34000.) });
}

void UHunterBulletSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	for (int32 i = Late.Num() - 1; i >= 0; --i)
	{
		Late[i].Left -= Dt;
		if (Late[i].Left > 0) continue;
		const FLate L = Late[i]; Late.RemoveAt(i);
		if (UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(this)) S->Play(L.Sound, L.Location, L.Db, L.Pitch);
	}
	for (int32 i = 0; i < Bullets.Num(); ++i) Fly(Bullets[i], Dt);
	for (int32 i = Bullets.Num() - 1; i >= 0; --i) if (Bullets[i].bDone) { const FHunterBullet B = Bullets[i]; Bullets.RemoveAt(i); OnEnd.Broadcast(B); }
}

void UHunterBulletSubsystem::Fly(FHunterBullet& B, float Dt)
{
	const FHunterConfig& C = FHunterConfig::Get();
	UWorld* W = GetWorld();
	// who can be met in this frame
	const FVector Ahead = B.Pos + B.Vel * Dt;
	TArray<ADinosaur*, TInlineAllocator<8>> Near;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(HunterBullet), true, B.Shooter.Get()); Q.bReturnPhysicalMaterial = true;
	for (TActorIterator<ADinosaur> It(W); It; ++It)
	{
		Q.AddIgnoredActor(*It);
		const FBox Box = BoundsOf(*It).ExpandBy(150.);
		if (FMath::LineBoxIntersection(Box, B.Pos, Ahead, Ahead - B.Pos) || Box.IsInside(B.Pos)) Near.Add(*It);
	}
	const FVector Wind = FHunterEnv::Wind(W, B.Pos) * .8;
	const float Leaves = FHunterEnv::Cover(W, B.Pos, Ahead);
	FRandomStream R = FDinoRandom::Stream(TEXT("leaf"), B.Id * 1000 + int32(B.Time * 100));

	const int32 Steps = FMath::Max(1, FMath::CeilToInt32(Dt / .0008f));
	const float H = Dt / Steps;
	for (int32 s = 0; s < Steps && !B.bDone; ++s)
	{
		const FVector A = B.Pos;
		FVector Pm = A * .01, Vm = B.Vel * .01;
		FHunterBallistics::Advance(Pm, Vm, Wind, C.BcG7, H);
		B.Vel = Vm * 100.;
		if (Leaves > 0.f) B.Vel += FVector(R.FRandRange(-1, 1), R.FRandRange(-1, 1), R.FRandRange(-1, 1)) * B.Vel.Size() * (.00035f * FMath::Sqrt(FMath::Min(Leaves, 6.f) / Steps));
		FVector End = Pm * 100.;

		// nearest solid thing: ground and rocks by trace, trunks by the forest, water surface by the map
		bool bSolid = false; FVector HP = End, HN = FVector::UpVector; EDinoSurface HS = EDinoSurface::Grass;
		FHitResult Hit;
		if (W->LineTraceSingleByChannel(Hit, A, End, ECC_Visibility, Q))
		{
			bSolid = true; HP = Hit.ImpactPoint; HN = Hit.ImpactNormal; HS = FHunterEnv::Ground(W, HP + HN * 2., B.Shooter.Get()).Bed;
			for (const FName& Tag : Hit.GetComponent() ? Hit.GetComponent()->ComponentTags : TArray<FName>()) { if (Tag == TEXT("Wood")) HS = EDinoSurface::Wood; else if (Tag == TEXT("Rock")) HS = EDinoSurface::Rock; }
		}
		FVector TP, TN; EDinoSurface TS;
		if (FHunterEnv::Trunk(W, A, bSolid ? HP : End, TP, TN, TS)) { bSolid = true; HP = TP; HN = TN; HS = TS; }
		float Z, D; FVector F;
		if (FHunterEnv::Water(W, bSolid ? HP : End, Z, D, F) && A.Z > Z && (bSolid ? HP : End).Z <= Z)
		{
			const double K = (A.Z - Z) / FMath::Max(1e-3, A.Z - End.Z);
			bSolid = true; HP = FMath::Lerp(A, End, K); HN = FVector::UpVector; HS = EDinoSurface::Water;
		}
		if (bSolid) End = HP;

		// animals between A and End
		for (ADinosaur* Dino : Near)
		{
			if (B.Through.Contains(Dino)) continue;
			FDinoShotRecord Rec; Rec.MuzzleWorld = B.Muzzle; Rec.Direction = B.Vel.GetSafeNormal();
			Rec.FlightTime = B.Time; Rec.Distance = float(FVector::Dist(B.Muzzle, A)) * .01f;
			const float E0 = .5f * B.Mass * float(FMath::Square(B.Vel.Size() * .01));
			const bool bWasAlive = Dino->IsAlive();
			if (!Dino->ReceiveBullet(A, End, B.Vel, B.Mass, Rec)) continue;
			B.Through.Add(Dino); B.bHitAnimal = true;
			const bool bPlate = DinoContact::Plate(Rec);
			const EDinoSurface EntrySurface = bPlate ? EDinoSurface::Armour : EDinoSurface::Flesh;
			if (!Rec.EntryWorld.IsZero()) Rec.Distance = float(FVector::Dist(B.Muzzle, Rec.EntryWorld)) * .01f; else Rec.EntryWorld = A;
			if (UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this))
			{
				Fx->BulletImpact(Rec.EntryWorld, Rec.EntryNormal, Rec.Direction, EntrySurface, E0);
				if (!DinoContact::Superficial(Rec)) Fx->BloodSpray(Rec.EntryWorld, -Rec.Direction, .35f);
				if (Rec.bExit && Rec.Path.Num()) Fx->BloodSpray(Rec.EntryWorld + Rec.Direction * 120., Rec.Direction, 1.f);
			}
			bool bBone = false; FString Organs;
			for (const FDinoShotSegment& G : Rec.Path)
			{
				bBone |= G.Organ == EDinoOrgan::Bone || G.Organ == EDinoOrgan::Spine || G.Organ == EDinoOrgan::Brain;
				Organs += (Organs.IsEmpty() ? TEXT("\"") : TEXT(",\"")) + StaticEnum<EDinoOrgan>()->GetNameStringByValue(int64(G.Organ)) + TEXT("\"");
			}
			PlayDelayed(bPlate ? TEXT("rifle_impact_armour") : bBone ? TEXT("rifle_impact_bone") : TEXT("rifle_impact_flesh"), Rec.EntryWorld);
			if (UDinoStimulusSubsystem* St = UDinoStimulusSubsystem::Get(this)) St->EmitNoise(EDinoNoise::BulletImpact, Rec.EntryWorld, 95.f, B.Shooter.Get());
			FHunterEnv::Event(bWasAlive ? TEXT("hit") : TEXT("carcass_hit"), Dino, Rec.EntryWorld, FString::Printf(TEXT("{\"shot\":%d,\"distance\":%.1f,\"time\":%.3f,\"energy\":%.0f,\"organs\":[%s],\"exit\":%s,\"deflected\":%s,\"armour_stop\":%s}"),
				B.Id, Rec.Distance, Rec.FlightTime, E0, *Organs, Rec.bExit ? TEXT("true") : TEXT("false"), Rec.bDeflected ? TEXT("true") : TEXT("false"), DinoContact::Held(Rec) ? TEXT("true") : TEXT("false")));
			if (bWasAlive) OnHit.Broadcast(Dino, Rec);
			if (B.Vel.SizeSquared() < FMath::Square(3000.)) { Finish(B, Rec.EntryWorld, EntrySurface); return; }
			// a deflected or passing bullet goes on from here in the next step
			B.Pos = Rec.EntryWorld; bSolid = false; End = B.Pos;
			break;
		}
		B.Travel += float(FVector::Dist(A, End)) * .01f; B.Time += H; B.Pos = End;
		if (bSolid) HitSolid(B, HP, HN, HS);
		if (B.Time > 5.f || B.Vel.SizeSquared() < FMath::Square(4000.)) Finish(B, B.Pos, EDinoSurface::Grass);
	}
}

void UHunterBulletSubsystem::HitSolid(FHunterBullet& B, const FVector& P, const FVector& N, EDinoSurface S)
{
	const FVector Dir = B.Vel.GetSafeNormal();
	const float E0 = .5f * B.Mass * float(FMath::Square(B.Vel.Size() * .01));
	if (UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this)) Fx->BulletImpact(P, N, Dir, S, E0);
	if (S == EDinoSurface::Water) FHunterEnv::WaterSplash(GetWorld(), P, 6.f, 900.f, FVector::ZeroVector);
	const TCHAR* Snd = S == EDinoSurface::Water ? TEXT("rifle_impact_water") : S == EDinoSurface::Wood ? TEXT("rifle_impact_wood") : (S == EDinoSurface::Rock || S == EDinoSurface::Gravel) ? TEXT("rifle_impact_rock") : TEXT("rifle_impact_dirt");
	PlayDelayed(Snd, P);
	if (UDinoStimulusSubsystem* St = UDinoStimulusSubsystem::Get(this)) St->EmitNoise(EDinoNoise::BulletImpact, P, S == EDinoSurface::Rock ? 100.f : 88.f, B.Shooter.Get());

	const float Graze = FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(-float(FVector::DotProduct(Dir, N)), 0.f, 1.f)));
	const float Limit = S == EDinoSurface::Rock ? 14.f : S == EDinoSurface::Water ? 5.f : S == EDinoSurface::Ice ? 9.f : 0.f;
	if (Graze < Limit && B.Bounces < 2)
	{
		++B.Bounces; B.bRicochet = true;
		FRandomStream R = FDinoRandom::Stream(TEXT("bounce"), B.Id * 10 + B.Bounces);
		FVector V = B.Vel - N * FVector::DotProduct(B.Vel, N) * R.FRandRange(1.3f, 1.9f);
		B.Vel = (V.GetSafeNormal() + FVector(R.FRandRange(-.05f, .05f), R.FRandRange(-.05f, .05f), R.FRandRange(0.f, .06f))).GetSafeNormal() * B.Vel.Size() * .45;
		B.Pos = P + N * 2.;
		return;
	}
	Finish(B, P, S);
}

void UHunterBulletSubsystem::Finish(FHunterBullet& B, const FVector& P, EDinoSurface S)
{
	B.bDone = true; B.End = P; B.EndSurface = S;
	if (!B.bHitAnimal)
		FHunterEnv::Event(TEXT("miss"), B.Shooter.Get(), P, FString::Printf(TEXT("{\"shot\":%d,\"distance\":%.1f,\"surface\":\"%s\"}"), B.Id, FVector::Dist(B.Muzzle, P) * .01, *StaticEnum<EDinoSurface>()->GetNameStringByValue(int64(S))));
}
