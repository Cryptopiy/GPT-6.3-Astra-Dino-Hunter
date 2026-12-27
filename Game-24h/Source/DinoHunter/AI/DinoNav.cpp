#include "AI/DinoNav.h"
#include "AI/DinoAIParams.h"
#include "Async/ParallelFor.h"
#include "Algo/Reverse.h"

TAtomicStat FDinoNav::Finds{ 0 }, FDinoNav::Fallbacks{ 0 }, FDinoNav::WorstUs{ 0 };
static const int32 AiDX[8] = { 1, -1, 0, 0, 1, 1, -1, -1 }, AiDY[8] = { 0, 0, 1, -1, 1, -1, 1, -1 };
static const float AiDL[8] = { 1, 1, 1, 1, 1.4142f, 1.4142f, 1.4142f, 1.4142f };

float FDinoPath::Project(const FVector2D& Q, float Near, float Window) const
{
	float Best = Near; double BD = 1e30;
	const int32 I0 = FMath::Max(0, int32((Near - Window * 0.4f) / Step)), I1 = FMath::Min(P.Num() - 2, int32((Near + Window) / Step));
	for (int32 I = I0; I <= I1; ++I)
	{
		const FVector2D D = P[I + 1] - P[I]; const double T = FMath::Clamp(FVector2D::DotProduct(Q - P[I], D) / FMath::Max(1.0, D.SizeSquared()), 0.0, 1.0);
		const double E = FVector2D::DistSquared(Q, P[I] + D * T); if (E < BD) { BD = E; Best = (I + float(T)) * Step; }
	}
	return Best;
}

void FDinoNav::Build(const FDinoAIMap& InMap)
{
	All = MakeShared<FAll, ESPMode::ThreadSafe>(); const FDinoAIMap& M = InMap;
	// The JSON readers use USTRUCT reflection. Populate the cache on the calling thread.
	DinoAI::Common();
	ParallelFor(7, [&](int32 Sp)
	{
		const FDinoMindParams& P = DinoAI::Params(EDinoSpecies(Sp)); FAgent& G = All->A[Sp];
		G.Cost.SetNumZeroed(N * N);
		for (int32 I = 0; I < N * N; ++I)
		{
			const int32 X = I / N, Y = I % N;
			if (X < 2 || Y < 2 || X > N - 3 || Y > N - 3) continue;
			const float Sl = M.Slope[I], D = M.Depth[I] * 0.01f, T = M.Trees[I] / 255.f, U = M.Under[I] / 255.f;
			if (M.Solid[I] || Sl > P.MaxSlope || D > P.MaxWade) continue;
			// the body needs room: next to a cliff or deep water is bad
			int32 Bad = 0; for (int32 k = 0; k < 8; ++k) { const int32 J = I + AiDX[k] * N + AiDY[k]; if (M.Solid[J] || M.Slope[J] > P.MaxSlope + 4 || M.Depth[J] * 0.01f > P.MaxWade + 0.2f) ++Bad; }
			if (Bad >= 4) continue;
			float C = 1.f + 3.f * FMath::Square(Sl / P.MaxSlope) + T * T * P.Width * 0.55f + U * 0.35f + Bad * 0.25f * P.Width;
			if (D > 0.1f) C += 0.6f + 2.2f * D / P.MaxWade;
			if (P.CoverLove > 0) C += (1.f - T) * P.CoverLove * 0.7f; else C += T * -P.CoverLove * 1.6f;
			if (M.Trail[I] < 18) C *= 0.62f;
			G.Cost[I] = uint8(FMath::Clamp(C * 16.f, 8.f, 255.f));
		}
		// connected regions
		G.Region.SetNumZeroed(N * N); TArray<int32> Stack; uint16 Id = 0; int32 BestSize = 0;
		for (int32 S = 0; S < N * N; ++S)
		{
			if (!G.Cost[S] || G.Region[S] || Id == 65535) continue;
			++Id; int32 Size = 0; Stack.Reset(); Stack.Add(S); G.Region[S] = Id;
			while (Stack.Num()) { const int32 I = Stack.Pop(EAllowShrinking::No); ++Size; for (int32 k = 0; k < 4; ++k) { const int32 J = I + AiDX[k] * N + AiDY[k]; if (J >= 0 && J < N * N && G.Cost[J] && !G.Region[J]) { G.Region[J] = Id; Stack.Add(J); } } }
			if (Size > BestSize) { BestSize = Size; G.Main = Id; }
		}
		G.Coarse.SetNumZeroed(CN * CN); G.Links.SetNumZeroed(CN * CN);
		for (int32 CX = 0; CX < CN; ++CX) for (int32 CY = 0; CY < CN; ++CY)
		{
			float Sum = 0; int32 Cnt = 0;
			for (int32 a = 0; a < K; ++a) for (int32 b = 0; b < K; ++b) { const uint8 C = G.Cost[(CX * K + a) * N + CY * K + b]; if (C) { Sum += C / 16.f; ++Cnt; } }
			if (Cnt >= 6) G.Coarse[CX * CN + CY] = Sum / Cnt * (1.f + 1.2f * (1.f - Cnt / float(K * K)));
			uint8 L = 0;
			for (int32 k = 0; k < 8; ++k)
			{
				const int32 NX = CX + AiDX[k], NY = CY + AiDY[k]; if (NX < 0 || NY < 0 || NX >= CN || NY >= CN) continue;
				bool bOk = false;
				if (k < 4) for (int32 a = 0; a < K && !bOk; ++a)
				{
					const int32 X0 = CX * K + (AiDX[k] > 0 ? K - 1 : AiDX[k] < 0 ? 0 : a), Y0 = CY * K + (AiDY[k] > 0 ? K - 1 : AiDY[k] < 0 ? 0 : a);
					bOk = G.Cost[X0 * N + Y0] && G.Cost[(X0 + AiDX[k]) * N + Y0 + AiDY[k]];
				}
				else { const int32 X0 = CX * K + (AiDX[k] > 0 ? K - 1 : 0), Y0 = CY * K + (AiDY[k] > 0 ? K - 1 : 0); bOk = G.Cost[X0 * N + Y0] && G.Cost[(X0 + AiDX[k]) * N + Y0 + AiDY[k]]; }
				if (bOk) L |= 1 << k;
			}
			G.Links[CX * CN + CY] = L;
		}
	});
}

bool FDinoNav::Snap(int32 Sp, FVector2D& P, int32 MaxCells, uint16 InRegion) const
{
	int32 X, Y; FDinoAIMap::ToCell(P, X, Y); const FAgent& G = All->A[Sp];
	auto Ok = [&](int32 I) { return G.Cost[I] != 0 && (InRegion == 0 || G.Region[I] == InRegion); };
	if (Ok(FDinoAIMap::Index(X, Y))) return true;
	for (int32 R = 1; R <= MaxCells; ++R)
	{
		int32 Best = -1; double BD = 1e30;
		for (int32 a = -R; a <= R; ++a) for (int32 b = -R; b <= R; ++b)
		{
			if (FMath::Max(FMath::Abs(a), FMath::Abs(b)) != R || X + a < 0 || Y + b < 0 || X + a >= N || Y + b >= N) continue;
			const int32 I = FDinoAIMap::Index(X + a, Y + b); if (!Ok(I)) continue;
			const double D = FVector2D::DistSquared(FDinoAIMap::Centre(I), P); if (D < BD) { BD = D; Best = I; }
		}
		if (Best >= 0) { P = FDinoAIMap::Centre(Best); return true; }
	}
	return false;
}

float FDinoNav::LineCost(int32 Sp, const FVector2D& From, const FVector2D& To) const
{
	const double L = FVector2D::Distance(From, To); const int32 S = FMath::Max(1, int32(L / 150.0)); float Sum = 0;
	for (int32 i = 0; i <= S; ++i) { const uint8 C = CostAt(Sp, FMath::Lerp(From, To, double(i) / S)); if (!C) return 0.f; Sum += C / 16.f; }
	return Sum / (S + 1);
}

float FDinoNav::Extra(const FDinoPathQuery& Q, const FVector2D& P) const
{
	float E = 0.f;
	for (const FDinoDangerSpot& S : Q.Avoid) { const float F = 1.f - float(FVector2D::DistSquared(P, S.P)) / FMath::Square(2.f * S.R); if (F > 0) E += S.W * F * F; }
	if (Q.Wander > 0) E += Q.Wander * (0.7f + FMath::PerlinNoise2D(P / 3700.0 + FVector2D(Q.Seed * 1.37, Q.Seed * -0.73)) + 0.5f * FMath::PerlinNoise2D(P / 1300.0 + FVector2D(Q.Seed * -0.31, Q.Seed * 0.57)));
	return FMath::Max(0.f, E);
}

namespace { struct FAiNode { float F; int32 I; bool operator<(const FAiNode& B) const { return F < B.F; } }; }

bool FDinoNav::Fine(const FDinoPathQuery& Q, const TBitArray<>& Corridor, int32 Start, int32 Goal, TArray<int32>& Out) const
{
	const FAgent& G = All->A[Q.Species];
	TArray<int32> Slot; Slot.Init(-1, CN * CN); int32 Num = 0;
	for (TConstSetBitIterator<> It(Corridor); It; ++It) Slot[It.GetIndex()] = Num++;
	const int32 KK = K * K; TArray<float> Gs; Gs.Init(1e30f, Num * KK); TArray<int32> Par; Par.Init(-1, Num * KK);
	auto Loc = [&](int32 X, int32 Y) { const int32 S = Slot[(X / K) * CN + Y / K]; return S < 0 ? -1 : S * KK + (X % K) * K + Y % K; };
	const int32 GX = Goal / N, GY = Goal % N;
	auto H = [&](int32 X, int32 Y) { const float a = FMath::Abs(X - GX), b = FMath::Abs(Y - GY); return 0.62f * (FMath::Max(a, b) + 0.4142f * FMath::Min(a, b)); };
	TArray<FAiNode> Heap; Heap.Reserve(2048);
	const int32 L0 = Loc(Start / N, Start % N); if (L0 < 0 || Loc(GX, GY) < 0) return false;
	Gs[L0] = 0; Heap.HeapPush({ H(Start / N, Start % N), Start }); int32 Pops = 0;
	while (Heap.Num())
	{
		FAiNode Nd; Heap.HeapPop(Nd, EAllowShrinking::No); const int32 X = Nd.I / N, Y = Nd.I % N; const int32 L = Loc(X, Y);
		if (Nd.F > Gs[L] + H(X, Y) + 1e-3f) continue;
		if (Nd.I == Goal) { for (int32 I = Goal; I >= 0;) { Out.Add(I); I = Par[Loc(I / N, I % N)]; } Algo::Reverse(Out); return true; }
		if (++Pops > 700000) return false;
		for (int32 k = 0; k < 8; ++k)
		{
			const int32 NX = X + AiDX[k], NY = Y + AiDY[k]; if (NX < 1 || NY < 1 || NX >= N - 1 || NY >= N - 1) continue;
			const int32 J = NX * N + NY; const uint8 C = G.Cost[J]; if (!C) continue;
			if (k >= 4 && (!G.Cost[X * N + NY] || !G.Cost[NX * N + Y])) continue;
			const int32 M = Loc(NX, NY); if (M < 0) continue;
			const float Ng = Gs[L] + AiDL[k] * (C / 16.f + Extra(Q, FDinoAIMap::Centre(J)));
			if (Ng < Gs[M] - 1e-4f) { Gs[M] = Ng; Par[M] = Nd.I; Heap.HeapPush({ Ng + H(NX, NY), J }); }
		}
	}
	return false;
}

FDinoPathPtr FDinoNav::Find(const FDinoPathQuery& Q0) const
{
	const double T0 = FPlatformTime::Seconds(); ++Finds;
	TSharedPtr<FDinoPath, ESPMode::ThreadSafe> Out = MakeShared<FDinoPath, ESPMode::ThreadSafe>();
	FDinoPathQuery Q = Q0; const FAgent& G = All->A[Q.Species];
	FVector2D From = Q.From, To = Q.To;
	if (!Snap(Q.Species, From, 10)) return Out;
	if (!Snap(Q.Species, To, 14, Region(Q.Species, From))) return Out;
	const int32 S = FDinoAIMap::CellAt(From), T = FDinoAIMap::CellAt(To); const int32 CS = FDinoAIMap::PlaceAt(From), CT = FDinoAIMap::PlaceAt(To);
	TBitArray<> Cor(false, CN * CN);
	auto Mark = [&](int32 C, int32 R) { for (int32 a = -R; a <= R; ++a) for (int32 b = -R; b <= R; ++b) { const int32 X = C / CN + a, Y = C % CN + b; if (X >= 0 && Y >= 0 && X < CN && Y < CN) Cor[X * CN + Y] = true; } };
	// coarse level
	TArray<float> Gs; Gs.Init(1e30f, CN * CN); TArray<int32> Par; Par.Init(-1, CN * CN); TArray<FAiNode> Heap;
	auto H = [&](int32 C) { const float a = FMath::Abs(C / CN - CT / CN), b = FMath::Abs(C % CN - CT % CN); return 0.8f * (FMath::Max(a, b) + 0.4142f * FMath::Min(a, b)); };
	Gs[CS] = 0; Heap.HeapPush({ H(CS), CS }); bool bCoarse = false;
	while (Heap.Num())
	{
		FAiNode Nd; Heap.HeapPop(Nd, EAllowShrinking::No); if (Nd.F > Gs[Nd.I] + H(Nd.I) + 1e-3f) continue;
		if (Nd.I == CT) { bCoarse = true; break; }
		for (int32 k = 0; k < 8; ++k)
		{
			if (!(G.Links[Nd.I] & (1 << k))) continue;
			const int32 J = Nd.I + AiDX[k] * CN + AiDY[k]; const float C = G.Coarse[J] > 0 ? G.Coarse[J] : 6.f;
			const float Ng = Gs[Nd.I] + AiDL[k] * (C + Extra(Q, FDinoAIMap::PlaceCentre(J)));
			if (Ng < Gs[J] - 1e-4f) { Gs[J] = Ng; Par[J] = Nd.I; Heap.HeapPush({ Ng + H(J), J }); }
		}
	}
	TArray<int32> Cells; bool bOk = false;
	if (bCoarse)
	{
		TArray<int32> CP; for (int32 C = CT; C >= 0; C = Par[C]) CP.Add(C);
		for (int32 R = 1; R <= 3 && !bOk; R += 2) { for (int32 C : CP) Mark(C, R); Cells.Reset(); bOk = Fine(Q, Cor, S, T, Cells); }
	}
	if (!bOk)
	{
		// the narrow corridor was a dead end: a wide box round both ends, without taste
		++Fallbacks; Q.Wander = 0.f; Q.Avoid.Reset(); Cor.Init(false, CN * CN); const int32 X0 = FMath::Min(CS / CN, CT / CN), X1 = FMath::Max(CS / CN, CT / CN), Y0 = FMath::Min(CS % CN, CT % CN), Y1 = FMath::Max(CS % CN, CT % CN);
		for (int32 X = FMath::Max(0, X0 - 14); X <= FMath::Min(CN - 1, X1 + 14); ++X) for (int32 Y = FMath::Max(0, Y0 - 14); Y <= FMath::Min(CN - 1, Y1 + 14); ++Y) Cor[X * CN + Y] = true;
		Cells.Reset(); bOk = Fine(Q, Cor, S, T, Cells);
	}
	if (bOk) { Polish(Q, Cells, *Out); Out->bComplete = true; }
	const int32 Us = int32((FPlatformTime::Seconds() - T0) * 1e6); if (Us > WorstUs) WorstUs = Us;
	return Out;
}

void FDinoNav::Polish(const FDinoPathQuery& Q, const TArray<int32>& Cells, FDinoPath& Out) const
{
	// pull the string where the straight line costs no more than the found way
	TArray<FVector2D> R; TArray<float> Acc; Acc.Add(0); TArray<FVector2D> C; C.Reserve(Cells.Num());
	for (int32 I : Cells) C.Add(FDinoAIMap::Centre(I));
	C[0] = Q.From; { FVector2D E = Q.To; if (Passable(Q.Species, E) && FVector2D::Distance(E, C.Last()) < 500) C.Last() = E; }
	auto W = [&](const FVector2D& P) { const uint8 V = CostAt(Q.Species, P); return V ? V / 16.f + Extra(Q, P) : 1000.f; };
	for (int32 i = 1; i < C.Num(); ++i) Acc.Add(Acc[i - 1] + float(FVector2D::Distance(C[i], C[i - 1])) * W(C[i]));
	int32 i = 0; R.Add(C[0]);
	while (i < C.Num() - 1)
	{
		int32 Best = i + 1;
		for (int32 j = FMath::Min(i + 32, C.Num() - 1); j > i + 1; j -= FMath::Max(1, (j - i) / 6))
		{
			const double L = FVector2D::Distance(C[i], C[j]); const int32 n = FMath::Max(2, int32(L / 200.0)); float Sum = 0;
			for (int32 k = 1; k <= n && Sum < 1e5f; ++k) Sum += W(FMath::Lerp(C[i], C[j], double(k) / n)) * float(L / n);
			if (Sum <= (Acc[j] - Acc[i]) * 1.04f) { Best = j; break; }
		}
		i = Best; R.Add(C[i]);
	}
	// even spacing
	double Len = 0; for (int32 k = 1; k < R.Num(); ++k) Len += FVector2D::Distance(R[k], R[k - 1]);
	const int32 Cnt = FMath::Max(1, FMath::RoundToInt32(Len / 400.0)); const double Ds = FMath::Max(1.0, Len / Cnt);
	TArray<FVector2D>& P = Out.P; P.Add(R[0]); double Carry = 0; int32 s = 1; FVector2D A0 = R[0];
	while (P.Num() < Cnt && s < R.Num())
	{
		const double D = FVector2D::Distance(A0, R[s]);
		if (Carry + D >= Ds) { A0 = FMath::Lerp(A0, R[s], (Ds - Carry) / D); P.Add(A0); Carry = 0; }
		else { Carry += D; A0 = R[s++]; }
	}
	P.Add(R.Last());
	// relax into a curve, never into something worse
	for (int32 It = 0; It < 14; ++It) for (int32 k = 1; k < P.Num() - 1; ++k)
	{
		const FVector2D N1 = (P[k - 1] + P[k + 1]) * 0.5, T = FMath::Lerp(P[k], N1, 0.6); const uint8 C0 = CostAt(Q.Species, P[k]), C1 = CostAt(Q.Species, T);
		if (C1 && (C1 <= C0 + 10 || C1 < C0 * 1.25f)) P[k] = T;
	}
	Len = 0; for (int32 k = 1; k < P.Num(); ++k) Len += FVector2D::Distance(P[k], P[k - 1]);
	Out.Length = float(Len * 0.01); Out.Step = P.Num() > 1 ? Out.Length / (P.Num() - 1) : 4.f;
}

TSharedPtr<FDinoPathJob> FDinoNav::Request(const FDinoPathQuery& Q, double Now) const
{
	TSharedPtr<FDinoPathJob> J = MakeShared<FDinoPathJob>(); J->ReadyAt = Now + 0.2;
	J->Task = UE::Tasks::Launch(TEXT("DinoPath"), [Self = *this, Q]() { return Self.Find(Q); }, UE::Tasks::ETaskPriority::BackgroundHigh);
	return J;
}
