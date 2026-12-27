#include "DinoStage.h"
#include "DinoMind.h"
#include "DinoNav.h"
#include "DinoWorldMap.h"

namespace
{
	FVector2f StageDir(float Deg) { const float R = FMath::DegreesToRadians(Deg); return FVector2f(FMath::Cos(R), FMath::Sin(R)); }
	float StageYaw(const FVector2f& D) { return FMath::RadiansToDegrees(FMath::Atan2(D.Y, D.X)); }
	float StageDist(const FVector2f& A, const FVector2f& B) { return FVector2f::Distance(A, B) * .01f; }
	FVector2f Flat(const FVector& P) { return FVector2f((float)P.X, (float)P.Y); }

	struct FEyes
	{
		FVector Eye;
		float Yaw;
		/** 0 hidden .. 1 free line from the eye to a body of this height standing at P. */
		float Open(const FVector2f& P, float UpCm) const
		{
			const FDinoWorldMap& M = FDinoWorldMap::Get();
			const float G = FMath::Max(M.Height(P.X, P.Y), M.Water(P.X, P.Y));
			return FDinoStage::Free(Eye, FVector(P.X, P.Y, G + UpCm));
		}
		float Off(const FVector2f& P) const { return FRotator::NormalizeAxis(StageYaw(P - Flat(Eye)) - Yaw); }
		float Dist(const FVector2f& P) const { return StageDist(P, Flat(Eye)); }
	};

	/** What the hunter would see of an animal walking along a path. */
	struct FWalkSeen { float SeenM = 0.f, FirstM = -1.f, Nearest = 1e9f, Hidden = 0.f; TArray<FVector2f> At; };
	FWalkSeen Follow(const FEyes& E, const TArray<FVector2f>& Pts, float Up, float HalfDeg, float MinM, float MaxM)
	{
		FWalkSeen R;
		float Along = 0.f, Next = 0.f;
		for (int32 i = 1; i < Pts.Num(); ++i)
		{
			const float L = StageDist(Pts[i - 1], Pts[i]);
			for (; Next < Along + L; Next += 2.5f)
			{
				const FVector2f P = FMath::Lerp(Pts[i - 1], Pts[i], (Next - Along) / FMath::Max(L, .01f));
				const float D = E.Dist(P);
				R.Nearest = FMath::Min(R.Nearest, D);
				if (D < MinM || D > MaxM || FMath::Abs(E.Off(P)) > HalfDeg) continue;
				const float O = E.Open(P, Up);
				if (O < .4f) continue;
				if (R.FirstM < 0.f) R.FirstM = Next;
				R.SeenM += 2.5f * O;
				R.At.Add(P);
			}
			Along += L;
		}
		return R;
	}

	bool PathOf(EDinoSpecies S, const FVector2f& A, const FVector2f& B, float Cover, uint32 Seed, FDinoPath& Out)
	{
		FDinoPathQuery Q;
		Q.From = A; Q.To = B; Q.Species = S; Q.Seed = Seed; Q.CoverLike = Cover;
		return FDinoNav::Get().FindPath(Q, Out) && Out.Pts.Num() > 1 && !Out.bPartial;
	}

	/** Mean openness of a patch where a herd grazes. */
	float Patch(const FEyes& E, const FVector2f& C, float RadiusM, float Up)
	{
		float S = 0.f;
		for (int32 k = 0; k < 7; ++k) S += E.Open(k ? C + StageDir(k * 60.f) * RadiusM * 100.f : C, Up);
		return S / 7.f;
	}

	bool Stand(const FVector& View, float Yaw, FRandomStream& R, float Side, float Back, float Front, float EyeCm, FEyes& E)
	{
		const FDinoWorldMap& M = FDinoWorldMap::Get();
		const FVector2f F = StageDir(Yaw), S(-F.Y, F.X);
		for (int32 i = 0; i < 12; ++i)
		{
			const FVector2f Q = Flat(View) + S * R.FRandRange(-Side, Side) * 100.f + F * R.FRandRange(-Back, Front) * 100.f;
			if (M.WaterDepth(Q.X, Q.Y) > 5.f || M.Slope(Q.X, Q.Y) > .55f) continue;
			TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
			M.QueryTrunks(FVector2D(Q.X, Q.Y), 110.f, T);
			if (T.Num()) continue;
			E.Eye = FVector(Q.X, Q.Y, M.Height(Q.X, Q.Y) + EyeCm);
			return true;
		}
		return false;
	}
}

float FDinoStage::Free(const FVector& Eye, const FVector& To)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	float Free = 1.f - M.SightBlock(Eye, To);
	if (Free < .02f) return 0.f;
	// The line of sight of the animals knows only trunks. For a picture the young firs and maples count with their whole crown.
	const FVector2D A(Eye.X, Eye.Y), D = FVector2D(To.X, To.Y) - A;
	const double Len = D.Size();
	const FVector2D V = D / FMath::Max(Len, 1.0);
	TArray<const FDinoTrunk*, TInlineAllocator<64>> T;
	for (double S = 0.0; S < Len; S += 1000.0)
	{
		T.Reset();
		M.QueryTrunks(A + V * (S + 500.0), 800.f, T);
		for (const FDinoTrunk* X : T)
		{
			if (X->Kind > 1) continue;
			const FVector2D B = FVector2D(X->Base.X, X->Base.Y) - A;
			const double Along = B | V;
			if (Along < FMath::Max(S, 60.0) || Along >= S + 1000.0 || Along > Len - 150.0) continue;
			const double Off = FMath::Abs(B.X * V.Y - B.Y * V.X);
			const float Up = (float)(FMath::Lerp(Eye.Z, To.Z, Along / Len) - X->Base.Z);
			const bool bYoung = X->HeightCm < (X->Kind == 0 ? 1500.f : 900.f);
			// Boughs of the old trees hang low only close to the trunk.
			const float Rad = bYoung ? X->CrownRadiusCm * FMath::Clamp(1.1f - Up / X->HeightCm, 0.f, 1.f) : X->RadiusCm + (X->Kind == 0 ? .28f : 0.f) * X->CrownRadiusCm;
			if (Off < Rad) Free *= .12f + .88f * FMath::Square((float)Off / Rad);
		}
	}
	return Free;
}

FDinoStage FDinoStage::Find(const FString& Event, int32 Seed, EDinoPlace Force, EDinoSpecies Main, int32 Count)
{
	const double T0 = FPlatformTime::Seconds();
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const FDinoNav& Nav = FDinoNav::Get();
	FDinoStage Best;
	if (!M.IsLoaded()) return Best;
	float EyeCm = 165.f;
	enum class EKind : uint8 { None, Carcass, Rush, Trail, Storm, Chase } Kind = EKind::None;
	struct FSpot { const TCHAR* View; EDinoPlace Place; float Turn; };
	TArray<FSpot> Spots;
	if (Event.Equals(TEXT("RexCarcass"), ESearchCase::IgnoreCase))
	{
		Kind = EKind::Carcass;
		Spots = { { TEXT("River"), EDinoPlace::River, 0.f }, { TEXT("River"), EDinoPlace::River, 6.f }, { TEXT("Style05"), EDinoPlace::OldForest, 0.f } };
	}
	else if (Event.Equals(TEXT("GalliRush"), ESearchCase::IgnoreCase))
	{
		Kind = EKind::Rush;
		Spots = { { TEXT("Meadow"), EDinoPlace::Meadow, 0.f }, { TEXT("Meadow"), EDinoPlace::Meadow, 14.f }, { TEXT("Style03"), EDinoPlace::River, 0.f } };
	}
	else if (Event.Equals(TEXT("RaptorTrail"), ESearchCase::IgnoreCase))
	{
		Kind = EKind::Trail;
		Spots = { { TEXT("Style05"), EDinoPlace::OldForest, 180.f }, { TEXT("OldForest"), EDinoPlace::OldForest, 180.f }, { TEXT("Style06"), EDinoPlace::OldForest, 180.f } };
	}
	else if (Event.Equals(TEXT("StormShadow"), ESearchCase::IgnoreCase))
	{
		Kind = EKind::Storm;
		Spots = { { TEXT("Style05"), EDinoPlace::OldForest, 0.f }, { TEXT("OldForest"), EDinoPlace::OldForest, 0.f }, { TEXT("Style06"), EDinoPlace::OldForest, 0.f } };
	}
	else if (Event.Equals(TEXT("RexChase"), ESearchCase::IgnoreCase))
	{
		Kind = EKind::Chase;
		Spots = { { TEXT("Meadow"), EDinoPlace::Meadow, 0.f }, { TEXT("Style03"), EDinoPlace::River, 0.f }, { TEXT("AspenSlope"), EDinoPlace::AspenSlope, 0.f } };
	}
	if (Kind == EKind::None) return Best;
	if (Force != EDinoPlace::None) Spots = { { Dino::ToString(Force), Force, 0.f } };

	FString Tried;
	// Before a herd in the open he waits crouched, as a hunter does.
	const bool bLow = Kind == EKind::Carcass || Kind == EKind::Rush;
	if (Kind == EKind::Carcass) EyeCm = 115.f;      // over the grass of the open country he looks standing up when the herd comes
	for (int32 s = 0; s < Spots.Num(); ++s)
	{
		const FSpot& Spot = Spots[s];
		const FDinoWorldMap::FViewpoint* V = M.FindView(FName(Spot.View));
		if (!V) continue;
		// The seed prefers one of the places; a clearly better opening elsewhere still wins.
		const float Prefer = s == (Seed % Spots.Num() + Spots.Num()) % Spots.Num() ? (Kind == EKind::Rush ? 22.f : 12.f) : 0.f;
		float SpotBest = -1.f;
		int32 Why[5] = {};
		FRandomStream R(Seed * 6143 + s * 977 + (int32)Kind * 31);
		R.FRand();
		for (int32 n = 0; n < 260; ++n)
		{
			FEyes E;
			E.Yaw = (float)V->Rot.Yaw + Spot.Turn + R.FRandRange(-6.f, 6.f);
			// The views were cleared and planted for the eye: only a step or two to the side.
			if (!Stand(V->Pos, E.Yaw, R, 1.6f, 1.2f, .6f, EyeCm, E)) continue;
			const FVector2f Me = Flat(E.Eye);
			FDinoStage X;
			float Score = Prefer + R.FRandRange(0.f, 5.f);
			const float Side = R.FRand() < .5f ? -1.f : 1.f;
			auto See = [&](const FVector2f& P, float Up) { X.Sight.Add(FVector(P.X, P.Y, FMath::Max(M.Height(P.X, P.Y), M.Water(P.X, P.Y)) + Up)); };
			if (Kind == EKind::Storm)
			{
				// Thirst leads the tyrannosaur to the water in front of the hunter, out of the dark beside the view.
				const FVector2f A = Nav.Snap(EDinoSpecies::TRex, Me + StageDir(E.Yaw + Side * R.FRandRange(16.f, 80.f)) * R.FRandRange(42.f, 78.f) * 100.f, 14.f);
				FVector2f B = Me + StageDir(E.Yaw - Side * R.FRandRange(-10.f, 26.f)) * R.FRandRange(22.f, 40.f) * 100.f, Muzzle;
				if (!Nav.CanStand(EDinoSpecies::TRex, A)) continue;
				const bool bShore = Nav.FindShore(EDinoSpecies::TRex, B, 12.f, R, B, Muzzle);
				if (!bShore) B = Nav.Snap(EDinoSpecies::TRex, Me + StageDir(E.Yaw - Side * R.FRandRange(20.f, 60.f)) * R.FRandRange(45.f, 80.f) * 100.f, 14.f);
				const float Da = E.Dist(A), Db = E.Dist(B);
				if (Da < 38.f || Db < 17.f || !Nav.CanStand(EDinoSpecies::TRex, B)) continue;
				FDinoPath Path;
				if (!PathOf(EDinoSpecies::TRex, A, B, .4f, (uint32)Seed, Path)) continue;
				const FWalkSeen W = Follow(E, Path.Pts, 290.f, 17.f, 15.f, 38.f);
				if (W.SeenM < 9.f || W.Nearest < 17.f) continue;
				const float Start = FMath::Abs(E.Off(A)) > 40.f ? 0.f : E.Open(A, 290.f);
				if (Start > .25f) continue;
				Score += FMath::Min(W.SeenM, 26.f) - 14.f * Start - .35f * FMath::Max(0.f, W.FirstM - 28.f) - .5f * FMath::Max(0.f, 10.f - W.FirstM);
				Score += bShore && E.Dist(B) < 44.f && FMath::Abs(E.Off(B)) < 27.f ? 9.f * E.Open(B, 290.f) : 0.f;
				for (const FVector2f& P : W.At) See(P, 290.f);
				X.WindDirDeg = StageYaw(Me - (W.At.Num() ? W.At[W.At.Num() / 2] : A));
				FGroup G;
				G.Species = EDinoSpecies::TRex; G.Count = 1; G.P = A; G.Goal = B;
				G.Activity = bShore ? EDinoActivity::Drink : EDinoActivity::Hunt;
				G.Hunger = .16f; G.Thirst = .92f; G.Bold = .6f; G.Curious = .4f; G.StaySec = 120.f; G.ManFear = .22f; G.LeaveManSec = R.FRandRange(45.f, 75.f);
				X.Groups.Add(G);
			}
			else if (Kind == EKind::Carcass)
			{
				const FVector2f C = Nav.Snap(Main, Me + StageDir(E.Yaw + R.FRandRange(-15.f, 15.f)) * R.FRandRange(52.f, 82.f) * 100.f, 12.f);
				if (!Nav.CanStand(Main, C) || M.WaterDepth(C.X, C.Y) > 60.f) { ++Why[0]; continue; }
				const float O = Patch(E, C, 9.f, 210.f);
				if (O < .3f) { ++Why[1]; continue; }
				// The sleeper lies across the wind: neither he nor the herd smells the other. The shot and the blood reach him.
				const float Axis = StageYaw(C - Me);
				const FVector2f A = Nav.Snap(EDinoSpecies::TRex, C + StageDir(Axis + Side * R.FRandRange(40.f, 125.f)) * (Spot.Place == EDinoPlace::OldForest ? R.FRandRange(100.f, 135.f) : R.FRandRange(105.f, 180.f)) * 100.f, 20.f);
				if (!Nav.CanStand(EDinoSpecies::TRex, A) || E.Dist(A) < 80.f) { ++Why[2]; continue; }
				FEyes Herd = E;
				Herd.Eye = FVector(C.X, C.Y, M.Height(C.X, C.Y) + 330.f);
				const float Spied = Patch(Herd, A, 5.f, 330.f);
				if (Spied > .3f) { ++Why[3]; continue; }
				FDinoPath Path;
				if (!PathOf(EDinoSpecies::TRex, A, C, .6f, (uint32)Seed, Path)) { ++Why[4]; continue; }
				// The hunter will stand at the kill by then: how he sees the last part of the way.
				FEyes K = E;
				K.Eye = FVector(C.X, C.Y, M.Height(C.X, C.Y) + 165.f);
				const FWalkSeen W = Follow(K, Path.Pts, 290.f, 180.f, 12.f, 55.f);
				Score += 26.f * O + FMath::Min(W.SeenM, 24.f) - 25.f * E.Open(A, 290.f) - 40.f * Spied;
				See(C, 210.f);
				for (int32 k = 0; k < 4; ++k) See(C + StageDir(k * 90.f) * 700.f, 210.f);
				X.WindDirDeg = StageYaw(Me - C);
				FGroup G;
				G.Species = Main; G.Count = Count; G.P = C; G.Activity = EDinoActivity::Feed; G.Hunger = .6f; G.LiveSec = 15.f; G.StaySec = 150.f;
				X.Groups.Add(G);
				FGroup T;
				T.Species = EDinoSpecies::TRex; T.P = A; T.Activity = EDinoActivity::Sleep; T.Hunger = .9f; T.Bold = .88f; T.Curious = .7f; T.StaySec = 600.f;
				X.Groups.Add(T);
			}
			else if (Kind == EKind::Rush)
			{
				const FVector2f C = Nav.Snap(Main, Me + StageDir(E.Yaw + R.FRandRange(-14.f, 14.f)) * R.FRandRange(66.f, 90.f) * 100.f, 12.f);
				const float Axis = StageYaw(C - Me);
				const FVector2f A = Nav.Snap(EDinoSpecies::Deinonychus, C + StageDir(Axis + R.FRandRange(-16.f, 16.f)) * R.FRandRange(42.f, 56.f) * 100.f, 14.f);
				if (!Nav.CanStand(Main, C) || !Nav.CanStand(EDinoSpecies::Deinonychus, A)) continue;
				FEyes Herd = E;
				Herd.Eye = FVector(C.X, C.Y, M.Height(C.X, C.Y) + 190.f);
				const float Spied = Patch(Herd, A, 4.f, 80.f);
				const float O = Patch(E, C, 14.f, 170.f);
				if (O < .4f) continue;
				// The way past him must be open ground on both sides.
				float Free = 0.f;
				for (int32 k = -1; k <= 1; k += 2)
				{
					const FVector2f Q = Me + StageDir(Axis + k * 90.f) * 2200.f;
					Free += Nav.CanStand(Main, Q) ? 1.f - M.Canopy(Q.X, Q.Y) : -.5f;
				}
				Score += 26.f * O + 7.f * Free - 5.f * M.Canopy(C.X, C.Y) - 14.f * FMath::Abs(Spied - .35f);
				See(C, 170.f); See(FMath::Lerp(Me, C, .5f), 170.f);
				for (int32 k = 0; k < 4; ++k) See(C + StageDir(k * 90.f) * 1100.f, 170.f);
				X.WindDirDeg = StageYaw(C - Me) + Side * R.FRandRange(75.f, 100.f);
				FGroup G;
				G.Species = Main; G.Count = Count; G.P = C; G.Activity = EDinoActivity::Feed; G.Hunger = .6f; G.LiveSec = 15.f; G.StaySec = 150.f;
				X.Groups.Add(G);
				FGroup T;
				T.Species = EDinoSpecies::Deinonychus; T.Count = 3; T.P = A; T.Activity = EDinoActivity::Hunt; T.Hunger = .92f; T.Bold = .8f; T.StaySec = 200.f; T.bWatches = true;
				X.Groups.Add(T);
			}
			else if (Kind == EKind::Chase)
			{
				// Tyrannosaur, herd, open ground: on one line across the view of the hunter.
				const FVector2f C = Nav.Snap(Main, Me + StageDir(E.Yaw + Side * R.FRandRange(6.f, 20.f)) * R.FRandRange(60.f, 90.f) * 100.f, 12.f);
				const float Axis = StageYaw(C - Me);
				const FVector2f A = Nav.Snap(EDinoSpecies::TRex, C + StageDir(Axis + Side * R.FRandRange(45.f, 95.f)) * R.FRandRange(54.f, 72.f) * 100.f, 14.f);
				const FVector2f B = Nav.Snap(Main, C - StageDir(Axis + Side * 85.f) * 8000.f, 14.f);
				if (!Nav.CanStand(Main, C) || !Nav.CanStand(EDinoSpecies::TRex, A) || !Nav.CanStand(Main, B)) continue;
				const float O = Patch(E, C, 14.f, 230.f);
				if (O < .4f) continue;
				const FWalkSeen W = Follow(E, { A, C, B }, 260.f, 36.f, 25.f, 130.f);
				// He waits where the edge of the wood or a hollow hides him from the herd.
				FEyes Herd = E;
				Herd.Eye = FVector(C.X, C.Y, M.Height(C.X, C.Y) + 330.f);
				const float Spied = Patch(Herd, A, 3.f, 330.f);
				Score += 20.f * O + .22f * FMath::Min(W.SeenM, 110.f) - 5.f * M.Canopy(C.X, C.Y) - 30.f * Spied;
				See(C, 230.f);
				for (int32 k = 0; k < W.At.Num(); k += 4) See(W.At[k], 260.f);
				// Neither the herd nor the hunter's scent spoils the ambush.
				X.WindDirDeg = StageYaw(A - C) + Side * 25.f;
				FGroup G;
				G.Species = Main; G.Count = Count; G.P = C; G.Activity = EDinoActivity::Feed; G.Hunger = .6f; G.LiveSec = 15.f; G.StaySec = 150.f;
				X.Groups.Add(G);
				FGroup T;
				T.Species = EDinoSpecies::TRex; T.P = A; T.Activity = EDinoActivity::Hunt; T.Hunger = .97f; T.Bold = .9f; T.StaySec = 200.f; T.bWatches = true;
				X.Groups.Add(T);
			}
			else
			{
				// He has come along the trail; the pack has just found his scent there.
				const FVector2f From = Nav.Snap(EDinoSpecies::Deinonychus, Me + StageDir(E.Yaw + 180.f + R.FRandRange(-30.f, 30.f)) * R.FRandRange(70.f, 95.f) * 100.f, 14.f);
				FDinoPath Path;
				if (!Nav.CanStand(EDinoSpecies::Deinonychus, From) || !PathOf(EDinoSpecies::Deinonychus, From, Me, -.5f, (uint32)Seed, Path)) continue;
				FEyes K = E;
				K.Yaw = E.Yaw + 180.f;
				const FWalkSeen W = Follow(K, Path.Pts, 80.f, 34.f, 10.f, 60.f);
				if (W.SeenM < 13.f) continue;
				FVector2f A = From;
				float Trail = 0.f, Last = 0.f;
				FVector2f Prev = Path.Pts[0];
				for (const FVector2f& P : Path.Pts)
				{
					Trail += M.Trail(P.X, P.Y);
					const float L = StageDist(Prev, P);
					for (float U = 0.f; U < L; U += 1.f, Last += 1.f) if (FMath::Fmod(Last, 2.f) < 1.f) X.Came.Add(FMath::Lerp(Prev, P, U / FMath::Max(L, .01f)));
					Prev = P;
				}
				for (const FVector2f& P : X.Came) if (E.Dist(P) > 40.f) A = P;
				if (E.Dist(A) < 34.f) continue;
				float Ahead = 0.f;
				for (int32 k = 1; k <= 5; ++k) { const FVector2f P = Me + StageDir(E.Yaw) * k * 900.f; Ahead += M.Trail(P.X, P.Y) - M.Undergrowth(P.X, P.Y) - (M.WaterDepth(P.X, P.Y) > 40.f ? 1.f : 0.f); }
				Score += FMath::Min(W.SeenM, 30.f) + 9.f * Trail / Path.Pts.Num() + 2.f * Ahead;
				X.WindDirDeg = StageYaw(A - Me) + R.FRandRange(-30.f, 30.f);
				FGroup G;
				G.Species = EDinoSpecies::Deinonychus; G.Count = FMath::Max(3, Count); G.P = A; G.Goal = FVector2f::ZeroVector; G.Activity = EDinoActivity::Hunt;
				G.Hunger = .55f; G.Bold = .93f; G.Curious = .95f; G.StaySec = 200.f;
				X.Groups.Add(G);
			}
			SpotBest = FMath::Max(SpotBest, Score);
			if (Best.bFound && Score <= Best.Score) continue;
			X.bFound = true;
			X.Score = Score;
			X.View = FName(Spot.View);
			X.Place = Spot.Place;
			X.Feet = E.Eye - FVector(0, 0, EyeCm);
			X.bLow = bLow;
			X.YawDeg = FRotator::NormalizeAxis(E.Yaw);
			X.PitchDeg = FMath::Clamp((float)V->Rot.Pitch, -5.f, 1.f);
			if (Kind != EKind::Trail && X.Sight.Num())
			{
				FVector C = FVector::ZeroVector;
				for (const FVector& P : X.Sight) C += P;
				const FRotator L = (C / X.Sight.Num() - E.Eye).Rotation();
				X.YawDeg = (float)L.Yaw;
				X.PitchDeg = FMath::Clamp((float)L.Pitch, -7.f, 5.f);
			}
			Best = MoveTemp(X);
		}
		UE_LOG(LogDino, Verbose, TEXT("  spot %s: best %.1f"), Spot.View, SpotBest);
		Tried += FString::Printf(TEXT(" %s %.0f"), Spot.View, SpotBest);
		if (Kind == EKind::Carcass) Tried += FString::Printf(TEXT("(%d %d %d %d %d)"), Why[0], Why[1], Why[2], Why[3], Why[4]);
	}
	UE_LOG(LogDino, Display, TEXT("stage %s seed %d: %s view %s score %.1f at (%.0f %.0f) yaw %.0f, %d groups, first at %.0f m, %.2f s,%s"), *Event, Seed, Best.bFound ? TEXT("found") : TEXT("NOT FOUND"),
		*Best.View.ToString(), Best.Score, Best.Feet.X, Best.Feet.Y, Best.YawDeg, Best.Groups.Num(), Best.Groups.Num() ? StageDist(Best.Groups[0].P, Flat(Best.Feet)) : 0.f, FPlatformTime::Seconds() - T0, *Tried);
	return Best;
}

int32 FDinoStage::Fill(FDinoSim& M, int32 Seed) const
{
	int32 First = INDEX_NONE;
	const FVector2f Me = Flat(Feet);
	// Other hunters of the reserve begin the day farther away: two packs at one herd are one too many.
	FRandomStream R(Seed * 733 + 9);
	for (FDinoHerd& X : M.Herds)
	{
		if (!X.Members.Num()) continue;
		const float Far = StageDist(X.Centroid, Me);
		const bool bHunts = X.Sp->Predator > 0.f;
		// Neighbours belong into the background of the picture, not between the hunter and his animals.
		const float Off = FMath::Abs(FRotator::NormalizeAxis(StageYaw(X.Centroid - Me) - YawDeg));
		if (bHunts ? Far > 420.f : !(Far < 75.f || (Far < 120.f && Off < 32.f))) continue;
		FVector2f P;
		if (!M.FindHome(X.Species, R, P, Me, bHunts ? R.FRandRange(620.f, 800.f) : R.FRandRange(260.f, 420.f), R.FRandRange(-180.f, 180.f), 180.f, EDinoPlace::None)) continue;
		const FVector2f Shift = P - X.Centroid;
		for (int32 i : X.Members) M.Teleport(i, FDinoNav::Get().Snap(X.Species, M.Agents[i].Pos2() + Shift, 30.f), M.Agents[i].Body.YawDeg);
		X.Place = X.Centroid = P;
		X.bTravel = false;
		X.Path.Reset();
		X.Trail.Reset();
	}
	for (int32 g = 0; g < Groups.Num(); ++g)
	{
		const FGroup& G = Groups[g];
		if (!M.HasBody(G.Species)) continue;
		int32 H = INDEX_NONE;
		if (G.Species == EDinoSpecies::TRex)
			for (const FDinoAgent& A : M.Agents) if (!A.bDead && A.Species == G.Species) H = A.Herd;
		if (H == INDEX_NONE) H = M.AddHerd(G.Species, FMath::Max(1, G.Count), G.P, Seed + g);
		if (H < 0) continue;
		if (First == INDEX_NONE) First = H;
		const FVector2f Go = G.Goal.IsNearlyZero() ? G.P : G.Goal;
		{
			FDinoHerd& X = M.Herds[H];
			X.Activity = G.Activity;
			X.ActivityStart = M.Time;
			X.Place = G.P;
			X.bTravel = false;
			X.NextDecide = M.Time + G.LiveSec + G.StaySec;
			X.Dangers.Reset();
		}
		if (G.LiveSec > 0.f)
		{
			TArray<bool> Held;
			for (FDinoHerd& X : M.Herds) { Held.Add(X.bHeld); X.bHeld = X.Index != H; }
			M.RunAhead(G.LiveSec);
			for (int32 i = 0; i < Held.Num(); ++i) M.Herds[i].bHeld = Held[i];
		}
		FDinoHerd& X = M.Herds[H];
		bool bUneasy = false;
		for (int32 i : X.Members) bUneasy |= M.Agents[i].Level >= 2;
		if (G.LiveSec > 0.f && (bUneasy || StageDist(X.Centroid, G.P) > 14.f))
		{
			// Something has moved them on in the meantime: the scene still begins with a calm herd in its place.
			const FVector2f Shift = G.P - X.Centroid;
			for (int32 i : X.Members)
			{
				FDinoAgent& A = M.Agents[i];
				M.Teleport(i, FDinoNav::Get().Snap(G.Species, A.Pos2() + Shift, 20.f), A.Body.YawDeg);
				for (FDinoPercept& S : A.Seen) { const float Guess = S.Guess; S = FDinoPercept(); S.Guess = Guess; }
				A.Level = 0; A.Alarm = A.Excite = 0.f; A.Focus = -1;
				A.Do = EDinoDoing::Idle; A.DoStart = M.Time; A.DoEnd = M.Time + 1.0;
			}
			X.Centroid = X.Place = G.P;
			X.Activity = G.Activity;
			X.CalmAgain = X.FleeTime = -1000.0;
			X.Trail.Reset();
		}
		if (!G.Goal.IsNearlyZero())
		{
			X.Place = G.Goal;
			X.bTravel = true;
			X.TravelMS = X.Sp->BriskMS;
			X.Path.Reset();
			X.PathTime = -100.0;
		}
		for (int32 i : X.Members)
		{
			FDinoAgent& A = M.Agents[i];
			A.Hunger = G.Hunger; A.Thirst = G.Thirst; A.Tired = .05f; A.ManFear = G.ManFear; A.NextInterest = M.Time + G.LeaveManSec;
			A.Traits.Boldness = FMath::Max(A.Traits.Boldness, G.Bold);
			A.Traits.Curiosity = FMath::Max(A.Traits.Curiosity, G.Curious);
			if (X.Sp->Predator > 0.f)
			{
				A.DoEnd = M.Time;
				if (G.bWatches && First != H)
				{
					FDinoLead& L = A.Leads[0];
					L = FDinoLead();
					L.Kind = FDinoLead::Prey; L.Id = First; L.At = M.Herds[First].Centroid; L.Sure = 1.f; L.ErrM = 3.f; L.Want = .85f; L.Time = M.Time;
				}
				if (G.Activity == EDinoActivity::Sleep) { A.Do = EDinoDoing::Sleep; A.DoStart = M.Time; A.DoEnd = M.Time + 400.0; A.bLying = true; }
				if (G.LiveSec <= 0.f && G.Species == EDinoSpecies::TRex) M.Teleport(i, FDinoNav::Get().Snap(G.Species, G.P, 14.f), StageYaw(Go - G.P));
			}
		}
	}
	if (Came.Num())
	{
		M.Crumbs.Reset();
		for (int32 i = 0; i < Came.Num(); ++i) M.Crumbs.Add({ Came[i], M.Time - (Came.Num() - i) * 1.6 });
	}
	return First;
}
