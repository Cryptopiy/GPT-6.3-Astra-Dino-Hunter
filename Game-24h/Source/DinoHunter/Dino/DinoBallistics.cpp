#include "Dino/DinoBallistics.h"

float DinoBallistics::BodyScale(float Kg) { return FMath::Max(1.f, FMath::Pow(Kg / 300.f, 1.f / 3.f)); }

namespace
{
struct FCross { float T; int32 Tri; float U, V; bool bIn; };

void Crossings(const FDinoBodyModel& M, const TArray<FVector3f>& P, const FVector3f& A, const FVector3f& D, TArray<FCross>& Out)
{
	Out.Reset();
	for (int32 i = 0; i < M.T.Num(); ++i)
	{
		const FIntVector& T = M.T[i];
		const FVector3f &P0 = P[T.X], E1 = P[T.Y] - P0, E2 = P[T.Z] - P0, H = D ^ E2;
		const float Det = E1 | H;
		if (FMath::Abs(Det) < 1e-9f) continue;
		const float F = 1.f / Det; const FVector3f S = A - P0; const float U = F * (S | H);
		if (U < 0.f || U > 1.f) continue;
		const FVector3f Q = S ^ E1; const float V = F * (D | Q);
		if (V < 0.f || U + V > 1.f) continue;
		const float t = F * (E2 | Q);
		if (t > 1e-4f) Out.Add({t, i, U, V, false});
	}
	Out.Sort([](const FCross& X, const FCross& Y) { return X.T < Y.T; });
}

/** Outward normal of a triangle. File: counter-clockwise outside in a right handed frame. Mirroring Y and turning the winding keeps
 *  the cross product (computed with the same algebra) pointing outwards. */
FVector3f Outward(const TArray<FVector3f>& P, const FIntVector& T) { return ((P[T.Y] - P[T.X]) ^ (P[T.Z] - P[T.X])).GetSafeNormal(); }

FDinoSkinPoint SkinPoint(const FDinoBodyModel& M, const TArray<FVector3f>& P, const FVector3f& A, const FVector3f& D, const FCross& C)
{
	FDinoSkinPoint R; const FIntVector& T = M.T[C.Tri]; const float W0 = 1.f - C.U - C.V;
	R.T = C.T; R.Tri = C.Tri; R.Kind = M.Kind[C.Tri]; R.Pos = A + D * C.T; R.Normal = Outward(P, T);
	R.BindPos = M.P[T.X] * W0 + M.P[T.Y] * C.U + M.P[T.Z] * C.V; R.BindNormal = Outward(M.P, T);
	float Best = -1.f; TMap<int32, float> S;
	const int32 V[3] = {T.X, T.Y, T.Z}; const float W[3] = {W0, C.U, C.V};
	for (int32 i = 0; i < 3; ++i) for (int32 k = 0; k < 4; ++k) { float& X = S.FindOrAdd(M.BI[V[i] * 4 + k]); X += W[i] * M.BW[V[i] * 4 + k]; if (X > Best) { Best = X; R.BoneIndex = M.BI[V[i] * 4 + k]; } }
	R.Bone = M.BoneNames.IsValidIndex(R.BoneIndex) ? M.BoneNames[R.BoneIndex] : NAME_None;
	return R;
}

int32 Rank(EDinoOrgan O)
{
	switch (O)
	{
	case EDinoOrgan::Brain: return 10; case EDinoOrgan::Spine: return 9; case EDinoOrgan::Leg: return 8; case EDinoOrgan::Bone: return 7;
	case EDinoOrgan::Heart: return 6; case EDinoOrgan::Artery: return 5; case EDinoOrgan::Lung: return 4; case EDinoOrgan::Liver: return 3; case EDinoOrgan::Gut: return 2;
	default: return 1;
	}
}
FDinoTissue Tissue(const FDinoOrgan* O)
{
	FDinoTissue T;
	if (!O) return T;
	switch (O->Organ)
	{
	case EDinoOrgan::Brain: T = {1040.f, 0.2f}; break;
	case EDinoOrgan::Spine: T = {1200.f, 12.f}; break;
	case EDinoOrgan::Leg: T = {1500.f, 26.f}; break;        // hollow shaft, averaged over the section
	case EDinoOrgan::Bone: T = {1450.f, 20.f}; break;
	case EDinoOrgan::Heart: T = {1060.f, 1.2f}; break;
	case EDinoOrgan::Lung: T = {380.f, 0.2f}; break;
	case EDinoOrgan::Liver: T = {1060.f, 0.5f}; break;
	case EDinoOrgan::Gut: T = {920.f, 0.4f}; break;
	default: break;
	}
	if (O->Name == "skull") T = {1150.f, 9.f};
	if (O->Shape == FDinoOrgan::EShape::Ribs) T = {1600.f, 45.f};
	return T;
}

struct FBullet
{
	float V, Kg, Path = 0.f; float S; // speed, mass, soft tissue passed in cm (expansion), body scale
	float Energy() const { return 0.5f * Kg * V * V; }
	float Area() const { const float d = FMath::Lerp(0.0156f, 0.00782f, FMath::Exp(-Path / (5.f * S))); return PI * 0.25f * d * d; }
	/** Goes Cm centimetres through a tissue; returns what it could do before it stopped. */
	float Go(float Cm, const FDinoTissue& T, bool bHard)
	{
		float Done = 0.f;
		while (Done < Cm && V > 0.f)
		{
			const float dx = FMath::Min(1.f, Cm - Done), Ar = Area();
			const float F = 0.5f * T.Density * FMath::Lerp(0.42f, 0.30f, FMath::Exp(-Path / (5.f * S))) * Ar * V * V + T.Sigma * 1e6f * Ar;
			const float E = Energy() - F * dx * 0.01f / S;
			Done += dx; Path += bHard ? dx * 3.f : dx;
			V = E > 0.f ? FMath::Sqrt(2.f * E / Kg) : 0.f;
			if (V < 60.f) V = 0.f;
		}
		return Done;
	}
};
}

bool DinoBallistics::Trace(const FDinoBodyModel& M, const TArray<FMatrix44f>& Skin, const FDinoPosedSkin& Posed, const FDinoShotInput& In, FDinoShotResult& Out)
{
	Out = FDinoShotResult();
	const TArray<FVector3f>& P = Posed.P;
	TArray<FCross> X;
	auto Cast = [&](const FVector3f& A, const FVector3f& D) { Crossings(M, P, A, D, X); for (FCross& C : X) C.bIn = (Outward(P, M.T[C.Tri]) | D) < 0.f; };
	FVector3f A = In.A, D = In.Dir;
	Cast(A, D);
	int32 First = 0;
	while (First < X.Num() && !X[First].bIn) ++First;       // the way out of something open: not an entry
	if (First >= X.Num() || X[First].T > In.Length) return false;

	FRandomStream Rnd(In.Seed * 7411 + 17);
	FBullet B; B.V = In.Speed; B.Kg = In.BulletKg; B.S = BodyScale(In.AnimalKg);
	Out.bHit = true; Out.EnergyIn = B.Energy(); Out.OutDir = D;
	Out.Entry = SkinPoint(M, P, A, D, X[First]);
	const float Cos = FMath::Max(0.05f, -(Out.Entry.Normal | D));

	auto Segment = [&](EDinoOrgan O, FName Bone, const FVector3f& I, const FVector3f& E, float E0, float E1)
	{
		if (Out.Path.Num())
		{
			FDinoShotSegment& L = Out.Path.Last();
			if (L.Organ == O && L.Bone == Bone) { L.Out = FVector(E); L.EnergyOut = E1; return; }
		}
		FDinoShotSegment S; S.Organ = O; S.Bone = Bone; S.In = Out.Path.Num() ? Out.Path.Last().Out : FVector(I); S.Out = FVector(E); S.EnergyIn = E0; S.EnergyOut = E1; Out.Path.Add(S);
	};
	auto Hurt = [&](EDinoOrgan O, FName Name, FName Bone, float E, float L)
	{
		for (FDinoOrganDamage& G : Out.Damage) if (G.Name == Name && !G.bNear) { G.Energy += E; G.Length += L; return; }
		FDinoOrganDamage G; G.Organ = O; G.Name = Name; G.Bone = Bone; G.Energy = E; G.Length = L; Out.Damage.Add(G);
	};

	// hide and armour on the surface
	{
		const FVector3f I = Out.Entry.BindPos, Nb = Out.Entry.BindNormal; const float E0 = B.Energy();
		const FDinoArmour* Arm = nullptr;
		for (const FDinoArmour& G : M.Armour)
			if (M.bSculptedArmour)
			{
				if (Out.Entry.Kind == 5 && G.Bones.Contains(Out.Entry.BoneIndex)) { Arm = &G; break; }
			}
			else if (G.Bones.Contains(Out.Entry.BoneIndex) && Nb.Z >= G.MinNormalZ && I.Z >= G.MinZ)
			{
				// osteoderms in rows with soft skin between them
				const FVector2f C(I.X / G.Cell, I.Y / G.Cell); const FVector2f Q(FMath::Frac(C.X) - .5f, FMath::Frac(C.Y + 0.5f * (FMath::FloorToInt(C.X) & 1)) - .5f);
				if (FMath::Max(FMath::Abs(Q.X), FMath::Abs(Q.Y)) * 2.f <= FMath::Sqrt(G.Coverage)) { Arm = &G; break; }
			}
		if (Out.Entry.Kind == 5 && !Arm && M.Armour.Num()) Arm = &M.Armour[0];
		if (Arm)
		{
			const float Angle = FMath::RadiansToDegrees(FMath::Acos(FMath::Min(1.f, Cos)));
			if (Angle > Arm->DeflectDeg)
			{
				const FVector3f N = Out.Entry.Normal; FVector3f R = D - N * (2.f * (D | N) * 0.35f); R = (R + FVector3f(Rnd.VRand()) * 0.08f).GetSafeNormal();
				if ((R | N) < 0.05f) R = (R + N * (0.1f - (R | N))).GetSafeNormal();
				const float Keep = FMath::GetMappedRangeValueClamped(FVector2f(Arm->DeflectDeg, 85.f), FVector2f(0.35f, 0.85f), Angle);
				B.V *= Keep; Out.bRicochet = true; Out.OutDir = R; Out.OutSpeed = B.V; Out.EnergyOut = B.Energy();
				Segment(EDinoOrgan::Armour, Out.Entry.Bone, I, I - Nb * 0.8f, E0, B.Energy()); Hurt(EDinoOrgan::Armour, "osteoderm", Out.Entry.Bone, E0 - B.Energy(), 0.8f);
				return true;
			}
			const float Th = Arm->Thickness * FMath::Pow(In.AnimalKg / M.MassKg, 1.f / 3.f) / Cos;
			const float Got = B.Go(Th, FDinoTissue{2100.f, Arm->Sigma * B.S}, true);     // bone plate is not scaled with the body: it holds
			Segment(EDinoOrgan::Armour, Out.Entry.Bone, I, I - Nb * (Got * Cos / In.RealScale), E0, B.Energy()); Hurt(EDinoOrgan::Armour, "osteoderm", Out.Entry.Bone, E0 - B.Energy(), Got);
			Out.Depth += Got;
			if (B.V <= 0.f) { Out.bArmourStop = true; return true; }
		}
		else if (Out.Entry.Kind == 0 || Out.Entry.Kind == 3)
		{
			const float Th = M.HideCm * FMath::Pow(In.AnimalKg / M.MassKg, 1.f / 3.f) / FMath::Max(0.25f, Cos);
			B.Go(Th, FDinoTissue{1100.f, M.HideSigma}, false);
			Segment(EDinoOrgan::Skin, Out.Entry.Bone, I, I - Nb * (M.HideCm * 0.5f / In.RealScale), E0, B.Energy()); Hurt(EDinoOrgan::Skin, "skin", Out.Entry.Bone, E0 - B.Energy(), Th);
		}
	}

	TArray<FMatrix44f> Inv; Inv.SetNum(Skin.Num()); TBitArray<> Have(false, Skin.Num());
	auto ToBind = [&](int32 b) -> const FMatrix44f& { if (!Have[b]) { Inv[b] = Skin[b].Inverse(); Have[b] = true; } return Inv[b]; };
	struct FSpan { float T0, T1; const FDinoOrgan* O; FVector3f Pb, Db; };

	float T = Out.Entry.T; bool bInside = true; int32 Bends = 0;
	for (int32 Pass = 0; Pass < 4 && bInside && B.V > 0.f; ++Pass)
	{
		TArray<FSpan> Spans; TArray<float> Cut; Cut.Add(T);
		for (const FDinoOrgan& O : M.Organs)
		{
			const FMatrix44f& I = ToBind(O.Bone); const FVector3f Pb = I.TransformPosition(A), Db = I.TransformVector(D); FVector2f S[2];
			const int32 N = O.Intersect(Pb, Db, S);
			for (int32 i = 0; i < N; ++i) if (S[i].Y > T && S[i].Y > S[i].X) { Spans.Add({FMath::Max(T, S[i].X), S[i].Y, &O, Pb, Db}); Cut.Add(FMath::Max(T, S[i].X)); Cut.Add(S[i].Y); }
			// the pressure wave hurts what it passes closely
			if (Pass == 0 && N == 0 && (O.Organ == EDinoOrgan::Heart || O.Organ == EDinoOrgan::Brain || O.Organ == EDinoOrgan::Spine || O.Organ == EDinoOrgan::Artery))
			{
				FVector2f W[2];
				if (O.Intersect(Pb, Db, W, 2.2f * B.S / In.RealScale) && W[0].X > T) { FDinoOrganDamage G; G.Organ = O.Organ; G.Name = O.Name; G.Bone = M.BoneNames[O.Bone]; G.bNear = true; G.Length = W[0].X; Out.Damage.Add(G); }
			}
		}
		// ribs: only where the ray meets a bone of the cage
		for (const FCross& C : X) if (C.T > T) Cut.Add(C.T);
		Cut.Sort();
		int32 Depth = 0; for (const FCross& C : X) if (C.T > T + 1e-3f) Depth += C.bIn ? -1 : 1;
		if (Pass == 0) Depth = FMath::Max(1, Depth);
		// bind space position along the way: exact on the skin, blended between
		auto BindAt = [&](float t, const FDinoOrgan* O, const FSpan* S) -> FVector3f
		{
			if (O && S) return S->Pb + S->Db * t;
			const FCross* Pr = nullptr; const FCross* Nx = nullptr;
			for (const FCross& C : X) { if (C.T <= t) Pr = &C; else { Nx = &C; break; } }
			const FVector3f Q = A + D * t;
			auto At = [&](const FCross* C) { return ToBind(SkinPoint(M, P, A, D, *C).BoneIndex).TransformPosition(Q); };
			if (Pr && Nx) { const float a = (t - Pr->T) / FMath::Max(1e-3f, Nx->T - Pr->T); return FMath::Lerp(At(Pr), At(Nx), a); }
			return Pr ? At(Pr) : Nx ? At(Nx) : ToBind(Out.Entry.BoneIndex).TransformPosition(Q);
		};
		bool bBent = false;
		for (int32 i = 0; i + 1 < Cut.Num() && B.V > 0.f; ++i)
		{
			const float t0 = Cut[i], t1 = Cut[i + 1];
			for (const FCross& C : X) if (C.T > T + 1e-3f && FMath::Abs(C.T - t0) < 1e-5f) Depth += C.bIn ? 1 : -1;
			if (t1 - t0 < 1e-4f) continue;
			if (Depth <= 0)
			{
				bool bMore = false; float tn = 0; for (const FCross& C : X) if (C.T >= t1 - 1e-4f && C.bIn) { bMore = true; tn = C.T; break; }
				if (!Out.bExit) { for (const FCross& C : X) if (FMath::Abs(C.T - t0) < 1e-3f) { Out.Exit = SkinPoint(M, P, A, D, C); Out.bExit = true; } }
				if (!bMore) { bInside = false; break; }
				continue;                    // air between a leg and the chest
			}
			const float Mid = 0.5f * (t0 + t1); const FSpan* Best = nullptr;
			for (const FSpan& S : Spans) if (S.T0 <= Mid && S.T1 >= Mid)
			{
				if (S.O->Shape == FDinoOrgan::EShape::Ribs && !S.O->IsRib(S.Pb + S.Db * (0.5f * (S.T0 + S.T1)))) continue;
				if (!Best || Rank(S.O->Organ) > Rank(Best->O->Organ)) Best = &S;
			}
			const FDinoOrgan* O = Best ? Best->O : nullptr;
			FDinoTissue Ts = Tissue(O); EDinoOrgan Kind = O ? O->Organ : EDinoOrgan::Muscle; FName Bone, Name = O ? O->Name : FName("muscle");
			if (O) Bone = M.BoneNames[O->Bone];
			else
			{
				const FCross* Pr = nullptr; for (const FCross& C : X) if (C.T <= Mid) Pr = &C;
				const FDinoSkinPoint K = Pr ? SkinPoint(M, P, A, D, *Pr) : Out.Entry; Bone = K.Bone;
				if (K.Kind == 1) { Ts = {1700.f, 30.f}; Kind = EDinoOrgan::Bone; Name = "horn"; }
				else if (const auto* F = M.Fills.Find(K.BoneIndex)) { Ts = F->Value; Kind = F->Key; Name = "bone_core"; }
			}
			const bool bHard = Kind == EDinoOrgan::Bone || Kind == EDinoOrgan::Leg || Kind == EDinoOrgan::Spine;
			const float E0 = B.Energy(), Want = (t1 - t0) * In.RealScale, Got = B.Go(Want, Ts, bHard);
			const float te = Got >= Want - 1e-3f ? t1 : t0 + Got / In.RealScale;
			const bool bVital = O && O->Shape != FDinoOrgan::EShape::Ribs && Kind != EDinoOrgan::Gut;
			Segment(Kind, Bone, BindAt(t0, bVital ? O : nullptr, Best), BindAt(te, bVital ? O : nullptr, Best), E0, B.Energy());
			Hurt(Kind, Name, Bone, E0 - B.Energy(), Got); Out.Depth += Got;
			if (B.V <= 0.f) break;
			// a big bone turns the bullet a little
			if (bHard && O && O->Shape != FDinoOrgan::EShape::Ribs && Bends < 2 && O->Organ != EDinoOrgan::Spine && i + 2 < Cut.Num() && O->Name != "skull")
			{
				const float Turn = FMath::DegreesToRadians(Rnd.FRandRange(1.f, 9.f)) * FMath::Clamp((E0 - B.Energy()) / FMath::Max(1.f, E0) * 3.f, 0.f, 1.f);
				if (Turn > 0.01f)
				{
					const FVector3f Side = FVector3f(FVector::CrossProduct(FVector(D), Rnd.VRand()).GetSafeNormal());
					A = A + D * te; D = (D + Side * FMath::Tan(Turn)).GetSafeNormal(); T = 0.f; ++Bends; Cast(A, D); bBent = true; break;
				}
			}
		}
		if (!bBent)
		{
			if (bInside && B.V > 0.f && X.Num()) { Out.Exit = SkinPoint(M, P, A, D, X.Last()); Out.bExit = true; }
			break;
		}
		if (!X.Num()) break;
	}
	auto Rest = [&] { const float E = B.Energy(); if (E > 0.f) { Hurt(EDinoOrgan::Muscle, "muscle", Out.Entry.Bone, E, 0.f); if (Out.Path.Num()) Out.Path.Last().EnergyOut = 0.f; } B.V = 0.f; Out.bExit = false; };
	if (B.V > 0.f && Out.bExit)
	{
		// the last skin crossing is the real exit; it must break the hide again
		if (X.Num()) Out.Exit = SkinPoint(M, P, A, D, X.Last());
		const float E0 = B.Energy();
		B.Go(M.HideCm * FMath::Pow(In.AnimalKg / M.MassKg, 1.f / 3.f) * 1.5f, FDinoTissue{1100.f, M.HideSigma}, false);
		Hurt(EDinoOrgan::Skin, "skin", Out.Exit.Bone, E0 - B.Energy(), M.HideCm);
		Segment(EDinoOrgan::Skin, Out.Exit.Bone, Out.Exit.BindPos, Out.Exit.BindPos, E0, B.Energy());
		if (B.V < 80.f) Rest();                                                                // caught by the far hide
	}
	else { Rest(); }
	// near misses only count as far as the bullet really came
	const float Reach = Out.Entry.T + Out.Depth / In.RealScale;
	Out.Damage.RemoveAll([&](const FDinoOrganDamage& G) { return G.bNear && G.Length > Reach; });
	Out.OutDir = D; Out.OutSpeed = Out.bExit ? B.V : 0.f; Out.EnergyOut = Out.bExit ? B.Energy() : 0.f;
	return true;
}
