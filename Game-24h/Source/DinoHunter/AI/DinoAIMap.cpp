#include "AI/DinoAIMap.h"
#include "Async/ParallelFor.h"

const TCHAR* FDinoAIMap::ZoneName(EDinoZone Z)
{
	static const TCHAR* L[] = { TEXT("Water"), TEXT("OldForest"), TEXT("YoungForest"), TEXT("Aspen"), TEXT("Willow"), TEXT("Meadow"), TEXT("Gravel"), TEXT("Rock"), TEXT("Marsh"), TEXT("Camp") };
	return L[FMath::Clamp(int32(Z), 0, 9)];
}
const TArray<FDinoAnchor>& FDinoAIMap::Anchors()
{
	static const TArray<FDinoAnchor> A = {
		{ TEXT("Lake"), -200, -330, 260 }, { TEXT("Camp"), -120, -470, 40 }, { TEXT("River"), 640, 620, 260 }, { TEXT("OldForest"), 150, -950, 430 },
		{ TEXT("AspenSlope"), 850, -50, 320 }, { TEXT("Meadow"), 250, 900, 380 }, { TEXT("Ledges"), -650, 650, 380 }, { TEXT("Streams"), 60, -780, 420 },
		{ TEXT("RiverUp"), 1050, 950, 300 }, { TEXT("RiverDown"), 150, 330, 280 }, { TEXT("LakeEast"), -640, -30, 260 }, { TEXT("NorthWoods"), 900, -700, 380 } };
	return A;
}
const FDinoAnchor* FDinoAIMap::Anchor(const FString& Name)
{
	for (const FDinoAnchor& A : Anchors()) if (Name.Equals(A.Name, ESearchCase::IgnoreCase)) return &A;
	return nullptr;
}

// plants per zone: trees, undergrowth, height of the undergrowth in cm
struct FAiZonePlants { float Trees, Under, UnderH, Low; };
static const FAiZonePlants& AiPlantsOf(uint8 Z)
{
	static const FAiZonePlants P[] = { {0, 0, 0, 0}, {.72f, .34f, 85, .003f}, {.92f, .5f, 110, .045f}, {.42f, .42f, 100, .004f}, {.1f, .95f, 230, .02f}, {.012f, .5f, 95, 0}, {0, .04f, 40, 0}, {.08f, .1f, 60, 0}, {.05f, .6f, 130, 0}, {.02f, .1f, 30, 0} };
	return P[FMath::Min<int32>(Z, 9)];
}

void FDinoAIMap::Fill(TFunctionRef<void(int32, int32, const FVector2D&, FDinoGround&)> Sample)
{
	const int32 M = N * N;
	Z.SetNumUninitialized(M); Depth.SetNumUninitialized(M);
	for (TArray<uint8>* A : { &Slope, &Canopy, &Trees, &Under, &Zone, &Trail, &Flow, &Solid }) A->SetNumUninitialized(M);
	ParallelFor(N, [&](int32 X)
	{
		for (int32 Y = 0; Y < N; ++Y)
		{
			const int32 I = Index(X, Y);
			FDinoGround G; Sample(X, Y, Centre(I), G);
			Z[I] = G.Z; Depth[I] = G.Depth; Slope[I] = uint8(FMath::Clamp(G.Slope, 0.f, 90.f)); Canopy[I] = uint8(FMath::Clamp(G.Canopy, 0.f, 1.f) * 255);
			Zone[I] = uint8(G.Depth > 12.f ? EDinoZone::Water : G.Zone);
			const FAiZonePlants& P = AiPlantsOf(Zone[I]);
			Trees[I] = uint8(FMath::Clamp(P.Trees * (0.35f + 0.8f * G.Canopy), 0.f, 1.f) * 255);
			Under[I] = uint8(P.Under * 255);
			Trail[I] = uint8(FMath::Clamp(G.Trail * 10.f, 0.f, 255.f)); Flow[I] = uint8(FMath::Clamp(G.Flow * 50.f, 0.f, 255.f)); Solid[I] = G.bSolid;
		}
	});
	Finish();
}

void FDinoAIMap::Finish()
{
	const int32 M = N * N;
	// distance to water, two pass chamfer
	Shore.Init(65535, M);
	for (int32 I = 0; I < M; ++I) if (Depth[I] > 12.f) Shore[I] = 0;
	auto Relax = [&](int32 I, int32 J, int32 D) { const int32 V = int32(Shore[J]) + D; if (V < Shore[I]) Shore[I] = uint16(V); };
	for (int32 X = 0; X < N; ++X) for (int32 Y = 0; Y < N; ++Y)
	{
		const int32 I = Index(X, Y);
		if (X) { Relax(I, I - N, 30); if (Y) Relax(I, I - N - 1, 42); if (Y < N - 1) Relax(I, I - N + 1, 42); }
		if (Y) Relax(I, I - 1, 30);
	}
	for (int32 X = N - 1; X >= 0; --X) for (int32 Y = N - 1; Y >= 0; --Y)
	{
		const int32 I = Index(X, Y);
		if (X < N - 1) { Relax(I, I + N, 30); if (Y) Relax(I, I + N - 1, 42); if (Y < N - 1) Relax(I, I + N + 1, 42); }
		if (Y < N - 1) Relax(I, I + 1, 30);
	}
	Places.SetNum(CN * CN);
	ParallelFor(CN, [&](int32 CX)
	{
		for (int32 CY = 0; CY < CN; ++CY)
		{
			FPlace& P = Places[CX * CN + CY]; P = FPlace();
			float BestDrink = 1e9f, BestMud = 1e9f, BestOpen = 1e9f;
			for (int32 a = 0; a < K; ++a) for (int32 b = 0; b < K; ++b)
			{
				const int32 X = CX * K + a, Y = CY * K + b, I = Index(X, Y);
				P.Zone[Zone[I]] += 1.f / (K * K); P.Z += Z[I] / (K * K); P.Slope += Slope[I] / float(K * K); P.Trees += Trees[I] / 255.f / (K * K); P.Under += Under[I] / 255.f / (K * K);
				P.ShoreM = FMath::Min(P.ShoreM, Shore[I] * 0.1f);
				const float Mid = FMath::Abs(a - 3.5f) + FMath::Abs(b - 3.5f);
				if (Depth[I] < 5.f && !Solid[I] && Slope[I] < 25) { const float S = Mid + Slope[I] * 0.1f + Trees[I] / 60.f; if (S < BestOpen) { BestOpen = S; P.Open = I; } }
				if (X < 1 || Y < 1 || X > N - 2 || Y > N - 2 || Solid[I]) continue;
				if (Depth[I] < 5.f && Shore[I] <= 45 && Slope[I] < 16)
				{
					float Shallow = 0; for (int32 J : { I - 1, I + 1, I - N, I + N }) Shallow = FMath::Max(Shallow, Depth[J] > 12.f && Depth[J] < 90.f ? 1.f : 0.f);
					if (Shallow > 0) { const float S = Slope[I] + Trees[I] / 20.f + Mid; if (S < BestDrink) { BestDrink = S; P.Drink = I; } }
				}
				const bool bMud = (Zone[I] == uint8(EDinoZone::Marsh) && Depth[I] < 40.f) || (Depth[I] > 8.f && Depth[I] < 45.f && Flow[I] < 30) || (Depth[I] < 5.f && Shore[I] < 60 && Zone[I] == uint8(EDinoZone::OldForest));
				if (bMud && Slope[I] < 10) { const float S = Slope[I] + Mid; if (S < BestMud) { BestMud = S; P.Mud = I; } }
			}
		}
	});
}

double FDinoAIMap::HeightAt(const FVector2D& P) const
{
	const double Fx = FMath::Clamp((P.X + Half) / Cell - 0.5, 0.0, N - 1.001), Fy = FMath::Clamp((P.Y + Half) / Cell - 0.5, 0.0, N - 1.001);
	const int32 X = int32(Fx), Y = int32(Fy); const double u = Fx - X, v = Fy - Y; const int32 I = Index(X, Y);
	return FMath::Lerp(FMath::Lerp(double(Z[I]), double(Z[I + 1]), v), FMath::Lerp(double(Z[I + N]), double(Z[I + N + 1]), v), u);
}

float FDinoAIMap::Sight(const FVector& Eye, const FVector& Target) const
{
	const FVector D = Target - Eye; const double L = D.Size2D();
	if (L < 250.0) return 1.f;
	const double StepLen = L < 6000.0 ? 200.0 : (L < 20000.0 ? 400.0 : 800.0);
	const int32 S = FMath::Max(2, int32(L / StepLen)); const float Ds = float(L / S) * 0.01f; // m
	float Tau = 0.f;
	for (int32 i = 1; i < S; ++i)
	{
		const FVector Q = Eye + D * (double(i) / S);
		int32 X, Y; if (!ToCell(FVector2D(Q), X, Y)) continue;
		const int32 I = Index(X, Y);
		const float H = float(Q.Z - HeightAt(FVector2D(Q)));
		if (H < -40.f) return 0.f;
		const FAiZonePlants& P = AiPlantsOf(Zone[I]);
		if (P.UnderH > 0 && H < P.UnderH) Tau += P.Under * 0.17f * Ds * FMath::Clamp((P.UnderH - H) / 40.f, 0.f, 1.f);
		const float T = Trees[I] / 255.f;
		if (H < 900.f && !CoverProvider) Tau += T * (0.010f + P.Low) * Ds;
		if (Tau > 4.f) return 0.f;
	}
	if (CoverProvider && L < 25000.0) Tau += CoverProvider(Eye, Target);
	return FMath::Exp(-Tau);
}

bool FDinoAIMap::OnSkyline(const FVector& Eye, const FVector& Target) const
{
	const FVector2D Dir = FVector2D(Target - Eye).GetSafeNormal(); const double L = FVector::Dist2D(Eye, Target);
	const double Tan = (Target.Z + 60.0 - Eye.Z) / FMath::Max(L, 100.0);
	for (double S : { 1500.0, 4000.0, 9000.0, 20000.0, 40000.0 })
	{
		const FVector2D Q = FVector2D(Target) + Dir * S; int32 X, Y; if (!ToCell(Q, X, Y)) return false;
		const double Tree = Trees[Index(X, Y)] > 60 ? 2200.0 : 0.0;
		if (HeightAt(Q) + Tree > Eye.Z + Tan * (L + S)) return false;
	}
	return true;
}

static uint32 AiHashCell(int32 X, int32 Y, uint32 S) { uint32 H = uint32(X) * 73856093u ^ uint32(Y) * 19349663u ^ S * 83492791u; H ^= H >> 13; H *= 0x5bd1e995u; H ^= H >> 15; return H; }

void FDinoAIMap::Trunks(const FVector2D& P, double R, TArray<FDinoAITrunk>& Out) const
{
	Out.Reset();
	if (TrunkProvider) { TrunkProvider(P, R, Out); return; }
	constexpr double G = 500.0; // one possible trunk per 5 x 5 m
	for (int32 X = FMath::FloorToInt32((P.X - R - 100) / G); X <= FMath::FloorToInt32((P.X + R + 100) / G); ++X)
		for (int32 Y = FMath::FloorToInt32((P.Y - R - 100) / G); Y <= FMath::FloorToInt32((P.Y + R + 100) / G); ++Y)
		{
			const uint32 H = AiHashCell(X, Y, 5);
			const FVector2D Q((X + 0.15 + 0.7 * ((H & 1023) / 1023.0)) * G, (Y + 0.15 + 0.7 * (((H >> 10) & 1023) / 1023.0)) * G);
			const int32 C = CellAt(Q);
			if (((H >> 20) & 255) >= Trees[C] * 0.75f || Depth[C] > 5.f || Trail[C] < 12) continue;
			const float Rad = (Zone[C] == uint8(EDinoZone::OldForest) ? 32.f : 14.f) * (0.6f + 1.1f * FMath::Square(((H >> 4) & 255) / 255.f));
			if (FVector2D::Distance(P, Q) < R + Rad) Out.Add({ Q, Rad });
		}
}

// ---------------------------------------------------------------------------------------------------------------- stand-in reserve
static float AiFbm(float X, float Y, float Scale, int32 Oct, float Off)
{
	float S = 0, A = 0.5f; X = X / Scale + Off; Y = Y / Scale - Off * 1.7f;
	for (int32 i = 0; i < Oct; ++i) { S += A * FMath::PerlinNoise2D(FVector2D(X, Y)); X = X * 2.03f + 7.1f; Y = Y * 2.03f - 3.7f; A *= 0.5f; }
	return S;
}
struct FAiPoly { TArray<FVector2D> P; };
static float AiPolyDist(const FAiPoly& L, const FVector2D& Q, float& Along)
{
	double Best = 1e18; double S = 0, BS = 0, Tot = 0;
	for (int32 i = 1; i < L.P.Num(); ++i) Tot += FVector2D::Distance(L.P[i - 1], L.P[i]);
	for (int32 i = 1; i < L.P.Num(); ++i)
	{
		const FVector2D A = L.P[i - 1], D = L.P[i] - A; const double T = FMath::Clamp(FVector2D::DotProduct(Q - A, D) / D.SizeSquared(), 0.0, 1.0);
		const double E = FVector2D::DistSquared(Q, A + D * T); if (E < Best) { Best = E; BS = S + T * D.Size(); } S += D.Size();
	}
	Along = float(BS / Tot); return float(FMath::Sqrt(Best));
}
static FAiPoly AiSmooth(TArray<FVector2D> P) { for (int32 k = 0; k < 3; ++k) { TArray<FVector2D> Q; Q.Add(P[0]); for (int32 i = 1; i < P.Num(); ++i) { Q.Add(FMath::Lerp(P[i - 1], P[i], 0.25)); Q.Add(FMath::Lerp(P[i - 1], P[i], 0.75)); } Q.Add(P.Last()); P = MoveTemp(Q); } FAiPoly R; R.P = P; return R; }

void FDinoAIMap::FillSynthetic(int32 Seed)
{
	bSynthetic = true;
	const FAiPoly River = AiSmooth({ {1512,1420},{1330,1180},{1090,1090},{960,900},{850,760},{640,620},{470,560},{330,390},{170,360},{40,210},{-90,190},{-180,40},{-260,-60},{-330,-110} });
	const TArray<FAiPoly> Streams = { AiSmooth({ {620,-1180},{470,-1050},{330,-900},{190,-800},{70,-660},{-60,-560},{-210,-520} }), AiSmooth({ {120,-1330},{60,-1180},{-60,-1050},{-150,-880},{-280,-740},{-380,-700} }),
		AiSmooth({ {980,-420},{760,-420},{560,-330},{330,-300},{120,-180},{-90,-150},{-220,-130} }), AiSmooth({ {-420,1120},{-430,900},{-370,650},{-300,420},{-270,150},{-260,0} }) };
	const TArray<FAiPoly> Trails = { AiSmooth({ {-120,-470},{40,-560},{120,-760},{100,-950},{260,-1120},{560,-1150} }), AiSmooth({ {-120,-470},{60,-260},{260,-60},{480,80},{560,330},{640,600} }), AiSmooth({ {640,600},{620,760},{420,860},{200,960},{-60,900},{-300,760},{-600,700} }),
		AiSmooth({ {260,-60},{520,-160},{760,-80},{980,40},{1080,300} }), AiSmooth({ {120,-760},{360,-700},{640,-620},{860,-640} }), AiSmooth({ {-600,700},{-680,420},{-640,160},{-560,60} }) };
	const float O = 17.3f; // geography is the same for every seed
	auto Lake = [&](float X, float Y) { const float U = (X + 650) * 0.97f - (Y + 400) * 0.25f, V = (X + 650) * 0.25f + (Y + 400) * 0.97f;
		const float A = FMath::Sqrt(FMath::Square(U / 475.f) + FMath::Square(V / 325.f)); return (A - 1.f) * 360.f + 70.f * AiFbm(X, Y, 260, 3, O); };   // m from the shore, < 0 inside
	Fill([&](int32, int32, const FVector2D& Pc, FDinoGround& G)
	{
		const float X = float(Pc.X * 0.01), Y = float(Pc.Y * 0.01); const FVector2D P(X, Y);
		auto Height = [&](float Xh, float Yh, float& DepthM, float& FlowM)
		{
			const FVector2D Q(Xh, Yh); float S; DepthM = 0; FlowM = 0;
			const float L = Lake(Xh, Yh), Rd = AiPolyDist(River, Q, S), Wid = 14.f + 9.f * FMath::Abs(AiFbm(Xh, Yh, 160, 2, 3.f)) * 2.f, Wz = 34.f * FMath::Square(1.f - S);
			const float Wd = FMath::Min(L, Rd - Wid);
			float H = (L < Rd ? 0.f : Wz) * FMath::Clamp(1.f - (Wd - 60) / 500.f, 0.f, 1.f) + 1.0f + FMath::Pow(FMath::Max(0.f, Wd), 0.72f) * 0.62f + 16.f * AiFbm(Xh, Yh, 330, 4, O) * FMath::Clamp(Wd / 120.f, 0.f, 1.f);
			const float E = FMath::Max(FMath::Abs(Xh), FMath::Abs(Yh)); H += 260.f * FMath::Square(FMath::Max(0.f, E - 1130.f) / 380.f) * FMath::Clamp((Rd - 40) / 160.f, 0.f, 1.f);
			const float As = FMath::Clamp(1.f - FMath::Sqrt(FMath::Square((Xh - 850) / 420.f) + FMath::Square((Yh + 90) / 330.f)), 0.f, 1.f); H += As * 85.f;
			const float Le = FMath::Clamp(1.4f - FMath::Sqrt(FMath::Square((Xh + 680) / 420.f) + FMath::Square((Yh - 680) / 380.f)), 0.f, 1.f);
			const float T = H / 9.f; H = FMath::Lerp(H, (FMath::FloorToFloat(T) + FMath::SmoothStep(0.45f, 0.9f, T - FMath::FloorToFloat(T))) * 9.f, Le * 0.8f);
			if (L < 0) { DepthM = FMath::Min(25.f, L > -25 ? -L * 0.035f : 0.87f + (-L - 25) * 0.12f); H = -DepthM; return H; }
			if (Rd < Wid) { const float M = 1.f - Rd / Wid; DepthM = FMath::Clamp(0.12f + 0.75f * M + 1.6f * AiFbm(Xh, Yh, 70, 2, 9.f), 0.f, 2.f); const float Bar = AiFbm(Xh, Yh, 95, 2, 21.f); if (Bar > 0.13f) DepthM = 0.f; FlowM = 0.9f; H = Wz - DepthM + (DepthM <= 0 ? 0.3f : 0.f); return H; }
			for (const FAiPoly& St : Streams) { float A; const float D = AiPolyDist(St, Q, A); if (D < 6) H -= 0.8f * (1.f - D / 6.f); if (D < 2.2f) { DepthM = 0.28f; FlowM = 0.5f; } }
			return H;
		};
		float Dm, Fm, D2, F2; const float H = Height(X, Y, Dm, Fm);
		const float Hx = Height(X + 3, Y, D2, F2) - Height(X - 3, Y, D2, F2), Hy = Height(X, Y + 3, D2, F2) - Height(X, Y - 3, D2, F2);
		G.Z = H * 100.f; G.Depth = Dm * 100.f; G.Flow = Fm; G.Slope = Dm > 0.05f ? 0.f : FMath::RadiansToDegrees(FMath::Atan(FMath::Sqrt(Hx * Hx + Hy * Hy) / 6.f));
		float S; const float Rd = AiPolyDist(River, P, S), L = Lake(X, Y); float Td = 1000, Sd = 1000, A;
		for (const FAiPoly& T : Trails) Td = FMath::Min(Td, AiPolyDist(T, P, A)); for (const FAiPoly& T : Streams) Sd = FMath::Min(Sd, AiPolyDist(T, P, A));
		G.Trail = Td;
		const float Nz = AiFbm(X, Y, 120, 3, 5.f) * 160.f, Np = AiFbm(X, Y, 55, 2, 31.f);
		auto Near = [&](const TCHAR* Name) { const FDinoAnchor* An = Anchor(Name); return An->R + Nz - FMath::Sqrt(FMath::Square(X - An->X) + FMath::Square(Y - An->Y)); };
		EDinoZone Zn = EDinoZone::YoungForest;
		if (Near(TEXT("OldForest")) > -140 || Near(TEXT("Streams")) > -20) Zn = EDinoZone::OldForest;
		if (Near(TEXT("Meadow")) > -30) Zn = Np > 0.22f ? EDinoZone::YoungForest : EDinoZone::Meadow;
		if (Near(TEXT("AspenSlope")) > -20) Zn = Np > 0.12f ? EDinoZone::YoungForest : (Np < -0.14f ? EDinoZone::Meadow : EDinoZone::Aspen);
		if (Near(TEXT("Ledges")) > -40) Zn = Np > 0.24f ? EDinoZone::Meadow : EDinoZone::OldForest;
		if (Zn == EDinoZone::YoungForest && Np < -0.24f) Zn = EDinoZone::Meadow;
		if (Zn == EDinoZone::OldForest && Np < -0.30f) Zn = EDinoZone::Meadow;
		if (Rd < 26 && Dm <= 0) Zn = EDinoZone::Gravel; else if (Rd < 60 && Zn != EDinoZone::OldForest) Zn = Np > 0.02f ? EDinoZone::Willow : EDinoZone::Meadow;
		if (L < 8) Zn = EDinoZone::Gravel; else if (L < 40) Zn = Np > 0.1f ? EDinoZone::Willow : (Np < -0.12f ? EDinoZone::Marsh : EDinoZone::Meadow);
		if (Sd < 7 && Np < -0.05f) Zn = EDinoZone::Marsh;
		if (G.Slope > 38) Zn = EDinoZone::Rock;
		if (FMath::Sqrt(FMath::Square(X + 120) + FMath::Square(Y + 470)) < 20) Zn = EDinoZone::Camp;
		G.Zone = Zn; G.Canopy = Zn == EDinoZone::OldForest ? 0.85f : Zn == EDinoZone::YoungForest ? 0.75f : Zn == EDinoZone::Aspen ? 0.55f : 0.15f;
		G.bSolid = G.Slope > 46 || (Zn == EDinoZone::Rock && Np > 0.2f);
	});
}
