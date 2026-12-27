#include "DinoNav.h"
#include "Algo/Reverse.h"
#include "HAL/PlatformTime.h"

FVector2f FDinoPath::Advance(const FVector2f& P, float LookM)
{
	if (!IsValid()) return P;
	const float Look = LookM * 100.f;
	// Skip points that are already reached or that lie behind a nearer one.
	int32 Best = Next;
	float BestD = UE_BIG_NUMBER;
	for (int32 i = Next; i < FMath::Min(Next + 8, Pts.Num()); ++i)
	{
		const float D = FVector2f::DistSquared(P, Pts[i]);
		if (D < BestD) { BestD = D; Best = i; }
	}
	Next = Best;
	while (Next < Pts.Num() - 1 && FVector2f::Distance(P, Pts[Next]) < Look) ++Next;
	return Pts[Next];
}

float FDinoPath::LeftM(const FVector2f& P) const
{
	if (!IsValid()) return 0.f;
	float L = FVector2f::Distance(P, Pts[Next]);
	for (int32 i = Next + 1; i < Pts.Num(); ++i) L += FVector2f::Distance(Pts[i - 1], Pts[i]);
	return L * 0.01f;
}

const FDinoNav& FDinoNav::Get()
{
	static const FDinoNav* Nav = []() { FDinoNav* X = new FDinoNav(); X->Build(); return X; }();
	return *Nav;
}

FIntPoint FDinoNav::ToCell(const FVector2f& P) const
{
	return FIntPoint(FMath::Clamp((int32)((P.X + Half) / (CellM * 100.f)), 0, N - 1), FMath::Clamp((int32)((P.Y + Half) / (CellM * 100.f)), 0, N - 1));
}

FVector2f FDinoNav::ToWorld(int32 X, int32 Y) const
{
	return FVector2f((X + 0.5f) * CellM * 100.f - Half, (Y + 0.5f) * CellM * 100.f - Half);
}

void FDinoNav::Build()
{
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	if (!Map.IsLoaded()) return;
	const double T0 = FPlatformTime::Seconds();
	Half = (float)Map.Half;
	N = FMath::FloorToInt32(2.f * Half / (CellM * 100.f));
	Cells.SetNumZeroed(N * N);
	for (int32 Y = 0; Y < N; ++Y)
	{
		for (int32 X = 0; X < N; ++X)
		{
			const FVector2f C = ToWorld(X, Y);
			float Depth = 0.f, Trail = 0.f, Under = 0.f, Canopy = 0.f;
			for (int32 k = 0; k < 9; ++k)
			{
				const float PX = C.X + (k % 3 - 1) * 260.f, PY = C.Y + (k / 3 - 1) * 260.f;
				Depth += Map.WaterDepth(PX, PY) * 0.01f;
				Trail = FMath::Max(Trail, Map.Trail(PX, PY));
				if (k % 2 == 0) { Under += Map.Undergrowth(PX, PY) * 0.2f; Canopy += Map.Canopy(PX, PY) * 0.2f; }
			}
			const float D = CellM * 50.f;
			const float SX = (Map.Height(C.X + D, C.Y) - Map.Height(C.X - D, C.Y)) / (2 * D), SY = (Map.Height(C.X, C.Y + D) - Map.Height(C.X, C.Y - D)) / (2 * D);
			FCell& Out = Cells[Y * N + X];
			Out.Slope = (uint8)FMath::Min(255.f, FMath::Sqrt(SX * SX + SY * SY) * 127.5f);
			Out.Depth = (uint8)FMath::Min(255.f, Depth / 9.f * 50.f);
			Out.Trail = (uint8)(FMath::Clamp(Trail, 0.f, 1.f) * 255.f);
			Out.Under = (uint8)(FMath::Clamp(Under, 0.f, 1.f) * 255.f);
			Out.Canopy = (uint8)(FMath::Clamp(Canopy, 0.f, 1.f) * 255.f);
		}
	}
	// Trunk crowding: 1.0 = about one thick trunk per 8 m2.
	TArray<float> Crowd;
	Crowd.SetNumZeroed(N * N);
	for (const FDinoTrunk& T : Map.Trunks)
	{
		if (T.RadiusCm < 5.f) continue;
		const FIntPoint C = ToCell(FVector2f(T.Base.X, T.Base.Y));
		Crowd[C.Y * N + C.X] += FMath::Min(1.6f, 0.6f + T.RadiusCm / 60.f);
	}
	for (int32 i = 0; i < Crowd.Num(); ++i) Cells[i].Trunks = (uint8)FMath::Min(255.f, Crowd[i] / 8.f * 255.f);

	// Largest connected area per species: goals outside of it are never chosen.
	TArray<int32> Stack;
	for (int32 S = 0; S < Dino::NumSpecies; ++S)
	{
		const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get((EDinoSpecies)S);
		TArray<int32> Label;
		Label.Init(0, N * N);
		int32 Id = 0, BestId = 0, BestCount = 0;
		for (int32 i = 0; i < Label.Num(); ++i)
		{
			if (Label[i] || !Passable(Sp, Cells[i])) continue;
			int32 Count = 0;
			++Id;
			Label[i] = Id;
			Stack.Add(i);
			while (Stack.Num())
			{
				const int32 C = Stack.Pop(EAllowShrinking::No);
				++Count;
				const int32 X = C % N, Y = C / N;
				const int32 Nb[4] = { X > 0 ? C - 1 : -1, X < N - 1 ? C + 1 : -1, Y > 0 ? C - N : -1, Y < N - 1 ? C + N : -1 };
				for (int32 k : Nb)
				{
					if (k >= 0 && !Label[k] && Passable(Sp, Cells[k])) { Label[k] = Id; Stack.Add(k); }
				}
			}
			if (Count > BestCount) { BestCount = Count; BestId = Id; }
		}
		Reach[S].SetNumUninitialized(N * N);
		for (int32 i = 0; i < Label.Num(); ++i) Reach[S][i] = BestId && Label[i] == BestId ? 1 : 0;
	}
	UE_LOG(LogDino, Display, TEXT("Animal paths: %d x %d cells in %.2f s"), N, N, FPlatformTime::Seconds() - T0);
}

bool FDinoNav::CanStand(EDinoSpecies Species, const FVector2f& P) const
{
	if (!N) return false;
	const FIntPoint C = ToCell(P);
	return FDinoWorldMap::Get().InsidePlayable(P.X, P.Y) && Reach[(int32)Species][C.Y * N + C.X] != 0;
}

FVector2f FDinoNav::Snap(EDinoSpecies Species, const FVector2f& P, float MaxM) const
{
	if (!N || CanStand(Species, P)) return P;
	const FIntPoint C = ToCell(P);
	const int32 R = FMath::CeilToInt32(MaxM / CellM);
	float Best = UE_BIG_NUMBER;
	FVector2f Out = P;
	for (int32 r = 1; r <= R && Best > FMath::Square((r - 1) * CellM * 100.f); ++r)
	{
		for (int32 Y = C.Y - r; Y <= C.Y + r; ++Y)
		{
			for (int32 X = C.X - r; X <= C.X + r; X += (Y == C.Y - r || Y == C.Y + r) ? 1 : 2 * r)
			{
				if (X < 0 || Y < 0 || X >= N || Y >= N) continue;
				const FVector2f W = ToWorld(X, Y);
				const float D = FVector2f::DistSquared(W, P);
				if (D < Best && CanStand(Species, W)) { Best = D; Out = W; }
			}
		}
	}
	return Out;
}

namespace
{
	/** Search memory, kept per thread because several paths may be searched at the same time. */
	struct FNavScratch
	{
		TArray<float> G;
		TArray<uint32> Stamp;
		TArray<uint8> From;       // direction we came from, 255 = start
		TArray<uint8> Closed;
		uint32 Now = 0;
		struct FNode { float F; int32 C; bool operator<(const FNode& O) const { return F < O.F; } };
		TArray<FNode> Open;
		void Begin(int32 Num)
		{
			if (G.Num() != Num) { G.SetNumUninitialized(Num); Stamp.SetNumZeroed(Num); From.SetNumUninitialized(Num); Closed.SetNumUninitialized(Num); Now = 0; }
			++Now;
			Open.Reset();
		}
	};
	const int32 NavDX[8] = { 1, 0, -1, 0, 1, -1, -1, 1 }, NavDY[8] = { 0, 1, 0, -1, 1, 1, -1, -1 };
}

bool FDinoNav::FindPath(const FDinoPathQuery& Q, FDinoPath& Out) const
{
	Out.Reset();
	if (!N) return false;
	static thread_local FNavScratch S;
	S.Begin(N * N);
	const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get(Q.Species);
	const FIntPoint A = ToCell(Q.From), B = ToCell(Snap(Q.Species, Q.To));
	const int32 Start = A.Y * N + A.X, Goal = B.Y * N + B.X;
	const float TrailGain = 0.6f * Sp.TrailLike * (1.f - Q.Hurry);
	const float MinCost = 0.40f;

	// Danger is stamped analytically, only cells near a bad place pay for it.
	auto Cost = [&](int32 I, int32 X, int32 Y) -> float
	{
		const FCell& C = Cells[I];
		const float Slope = C.Slope * (2.f / 255.f), Depth = C.Depth * 0.02f;
		if (Slope > Sp.MaxSlope || Depth > Sp.WadeM)
		{
			// An animal that already stands in a bad cell may leave it.
			if (FMath::Abs(X - A.X) > 2 || FMath::Abs(Y - A.Y) > 2) return -1.f;
			return 6.f;
		}
		float K = 1.f + 3.5f * FMath::Square(Slope / Sp.MaxSlope);
		if (Depth > 0.02f) K += 0.7f + 2.5f * Depth / Sp.WadeM;
		K += Sp.ForestCost * C.Trunks / 255.f + 0.35f * C.Under / 255.f * (Sp.RadiusM < 0.5f ? 0.3f : 1.f);
		if (Q.CoverLike != 0.f) K += 1.4f * (Q.CoverLike > 0.f ? Q.CoverLike * (1.f - FMath::Max(C.Canopy, C.Under) / 255.f) : -Q.CoverLike * C.Canopy / 255.f);
		K *= 1.f - TrailGain * C.Trail / 255.f;
		// Personal taste varies over about 50 m, so two animals choose different ways of similar length.
		K *= 0.8f + 0.5f * Dino::Hash01(X / 6, Y / 6, Q.Seed) * (1.f - 0.6f * Q.Hurry);
		for (const FDinoDanger& D : Q.Avoid)
		{
			const float R = FVector2f::Distance(ToWorld(X, Y), D.P) * 0.01f / FMath::Max(D.RadiusM, 1.f);
			if (R < 1.f) K += 7.f * D.Strength * (1.f - R);
		}
		return FMath::Max(K, MinCost);
	};
	auto H = [&](int32 X, int32 Y)
	{
		const int32 U = FMath::Abs(X - B.X), V = FMath::Abs(Y - B.Y);
		return (FMath::Max(U, V) + 0.4142f * FMath::Min(U, V)) * 0.75f;
	};
	S.G[Start] = 0.f; S.Stamp[Start] = S.Now; S.From[Start] = 255; S.Closed[Start] = 0;
	S.Open.HeapPush({ H(A.X, A.Y), Start });
	int32 Best = Start, Expanded = 0;
	float BestH = H(A.X, A.Y);
	bool bFound = Start == Goal;
	while (S.Open.Num() && !bFound && Expanded < 60000)
	{
		FNavScratch::FNode Node;
		S.Open.HeapPop(Node, EAllowShrinking::No);
		if (S.Closed[Node.C]) continue;
		S.Closed[Node.C] = 1;
		++Expanded;
		const int32 X = Node.C % N, Y = Node.C / N;
		if (Node.C == Goal) { bFound = true; break; }
		const float Hn = H(X, Y);
		if (Hn < BestH) { BestH = Hn; Best = Node.C; }
		for (int32 k = 0; k < 8; ++k)
		{
			const int32 NX = X + NavDX[k], NY = Y + NavDY[k];
			if (NX < 8 || NY < 8 || NX >= N - 8 || NY >= N - 8) continue;
			const int32 M = NY * N + NX;
			const bool bNew = S.Stamp[M] != S.Now;
			if (!bNew && S.Closed[M]) continue;
			const float K = Cost(M, NX, NY);
			if (K < 0.f) continue;
			const float G = S.G[Node.C] + K * (k < 4 ? 1.f : 1.4142f);
			if (bNew || G < S.G[M])
			{
				S.G[M] = G; S.From[M] = (uint8)k; S.Stamp[M] = S.Now; S.Closed[M] = 0;
				S.Open.HeapPush({ G + H(NX, NY), M });
			}
		}
	}
	int32 C = bFound ? Goal : Best;
	Out.bPartial = !bFound;
	TArray<FVector2f, TInlineAllocator<256>> Rev;
	while (true)
	{
		Rev.Add(ToWorld(C % N, C / N));
		const uint8 K = S.From[C];
		if (K == 255) break;
		C -= NavDY[K] * N + NavDX[K];
	}
	if (Rev.Num() < 2) { Out.Pts = { Q.From, bFound ? Q.To : Q.From }; return bFound; }
	Algo::Reverse(Rev);
	Rev[0] = Q.From;
	if (bFound && CanStand(Q.Species, Q.To)) Rev.Last() = Q.To;
	// Rounds the corners of the grid: two passes of a small kernel, ends stay.
	for (int32 Pass = 0; Pass < 2; ++Pass)
	{
		FVector2f Prev = Rev[0];
		for (int32 i = 1; i + 1 < Rev.Num(); ++i)
		{
			const FVector2f Old = Rev[i];
			Rev[i] = Old * 0.5f + (Prev + Rev[i + 1]) * 0.25f;
			Prev = Old;
		}
	}
	Out.Pts.Append(Rev);
	Out.Next = FMath::Min(1, Out.Pts.Num() - 1);
	return bFound;
}

bool FDinoNav::FindShore(EDinoSpecies Species, const FVector2f& P, float RadiusM, FRandomStream& Rng, FVector2f& Stand, FVector2f& Muzzle) const
{
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const FDinoSpeciesMind& Sp = FDinoSpeciesMind::Get(Species);
	const float Neck = Sp.LengthM * 38.f;   // pelvis to muzzle, cm
	float Best = UE_BIG_NUMBER;
	for (int32 i = 0; i < 40; ++i)
	{
		const float R = RadiusM * 100.f * FMath::Sqrt((i + Rng.FRand()) / 40.f), T = Rng.FRand() * UE_TWO_PI;
		const FVector2f W = P + FVector2f(FMath::Cos(T), FMath::Sin(T)) * R;
		const float D = Map.WaterDepth(W.X, W.Y);
		if (D < 6.f || D > 60.f) continue;
		// Stand a neck away on the shallower side.
		FVector2f Good = FVector2f::ZeroVector;
		float GoodDepth = 45.f;
		for (int32 k = 0; k < 8; ++k)
		{
			const FVector2f S = W + FVector2f(FMath::Cos(k * UE_PI / 4), FMath::Sin(k * UE_PI / 4)) * Neck;
			const float Ds = Map.WaterDepth(S.X, S.Y);
			if (Ds < GoodDepth && Map.Slope(S.X, S.Y) < Sp.MaxSlope) { GoodDepth = Ds; Good = S; }
		}
		if (Good.IsZero() || !CanStand(Species, Good)) continue;
		const float Score = FVector2f::Distance(W, P) + GoodDepth * 8.f;
		if (Score < Best) { Best = Score; Stand = Good; Muzzle = W; }
	}
	return Best < UE_BIG_NUMBER;
}

FVector2f FDinoNav::Steer(const FDinoSpeciesMind& Sp, const FVector2f& P, const FVector2f& Want, const FVector2f& Last, float SpeedMS,
	TConstArrayView<FVector3f> Others, float& OutClear)
{
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const float L = FMath::Clamp(SpeedMS * 1.5f + Sp.RadiusM * 2.f, 2.5f, 15.f) * 100.f;
	const float R = Sp.RadiusM * 100.f;
	TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
	Map.QueryTrunks(FVector2D(P.X, P.Y), L + R, Near);
	const float HereH = Map.Height(P.X, P.Y), HereD = Map.WaterDepth(P.X, P.Y);
	static const float Off[13] = { 0, 10, -10, 22, -22, 36, -36, 54, -54, 78, -78, 110, -110 };
	float BestScore = -UE_BIG_NUMBER;
	FVector2f Best = Want;
	OutClear = 1.f;
	for (float O : Off)
	{
		const float A = FMath::DegreesToRadians(O), Cs = FMath::Cos(A), Sn = FMath::Sin(A);
		const FVector2f H(Want.X * Cs - Want.Y * Sn, Want.X * Sn + Want.Y * Cs);
		float Bad = 0.f;
		for (const FDinoTrunk* T : Near)
		{
			if (T->Kind == 4 && T->RadiusCm < Sp.HipM * 25.f) continue;   // a log one can step over
			const FVector2f D(T->Base.X - P.X, T->Base.Y - P.Y);
			const float Along = FVector2f::DotProduct(D, H);
			if (Along < -R * 0.3f || Along > L + R) continue;
			const float Side = FMath::Abs(D.X * H.Y - D.Y * H.X) - T->RadiusCm - R;
			if (Side < 0.f) Bad += 1.6f * (1.f - 0.75f * FMath::Max(Along, 0.f) / (L + R));
			else if (Side < 60.f) Bad += 0.12f * (1.f - Side / 60.f);
		}
		for (const FVector3f& M : Others)
		{
			const FVector2f D(M.X - P.X, M.Y - P.Y);
			const float Along = FVector2f::DotProduct(D, H);
			if (Along < 0.f || Along > L + M.Z) continue;
			const float Side = FMath::Abs(D.X * H.Y - D.Y * H.X) - M.Z - R;
			if (Side < 0.f) Bad += 0.9f * (1.f - Along / (L + M.Z));
		}
		for (float K : { 0.5f, 1.f })
		{
			const FVector2f Q = P + H * (L * K);
			const float Rise = FMath::Abs(Map.Height(Q.X, Q.Y) - HereH) / (L * K);
			if (Rise > Sp.MaxSlope) Bad += 1.2f + (Rise - Sp.MaxSlope);
			const float Dp = Map.WaterDepth(Q.X, Q.Y);
			if (Dp > Sp.WadeM * 100.f && Dp > HereD) Bad += 1.8f;
			if (!Map.InsidePlayable(Q.X, Q.Y)) Bad += 2.f;
		}
		const float Score = Cs + 0.15f * FVector2f::DotProduct(H, Last) - Bad;
		if (Score > BestScore) { BestScore = Score; Best = H; OutClear = FMath::Clamp(1.f - Bad, 0.f, 1.f); }
	}
	return Best;
}
