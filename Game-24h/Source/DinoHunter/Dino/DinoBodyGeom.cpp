// Geometry of the body: rays through organs, the posed skin. No engine beyond Core types (also built by Scripts/dino/offline).
#include "Dino/DinoBodyModel.h"
#include "Async/ParallelFor.h"

// ---------------------------------------------------------------- organs

/** Interval of a ray inside the unit sphere scaled by R. */
static bool SphereSpan(const FVector3f& P, const FVector3f& D, float R, FVector2f& O)
{
	const float a = D | D, b = P | D, c = (P | P) - R * R, q = b * b - a * c;
	if (q <= 0.f || a < 1e-12f) return false;
	const float s = FMath::Sqrt(q); O = FVector2f((-b - s) / a, (-b + s) / a);
	return true;
}

int32 FDinoOrgan::Intersect(const FVector3f& P, const FVector3f& D, FVector2f Out[2], float Inflate) const
{
	if (Shape == EShape::Capsule)
	{
		const float RR = R + Inflate; FVector2f S; bool bAny = false; FVector2f U(FLT_MAX, -FLT_MAX);
		auto Add = [&](const FVector2f& X) { U.X = FMath::Min(U.X, X.X); U.Y = FMath::Max(U.Y, X.Y); bAny = true; };
		if (SphereSpan(P - Center, D, RR, S)) Add(S);
		if (SphereSpan(P - B, D, RR, S)) Add(S);
		const FVector3f Ax = B - Center; const float L = Ax.Size();
		if (L > 1e-3f)
		{
			const FVector3f N = Ax / L, O = P - Center; const float dn = D | N, pn = O | N;
			if (SphereSpan(O - N * pn, D - N * dn, RR, S))
			{
				if (FMath::Abs(dn) > 1e-6f) { float t0 = -pn / dn, t1 = (L - pn) / dn; if (t0 > t1) Swap(t0, t1); S.X = FMath::Max(S.X, t0); S.Y = FMath::Min(S.Y, t1); }
				else if (pn < 0 || pn > L) S.Y = S.X - 1;
				if (S.Y > S.X) Add(S);
			}
		}
		if (!bAny) return 0;
		Out[0] = U; return 1;   // a capsule is convex, the union is one interval
	}
	const FVector3f A = Axes + FVector3f(Inflate);
	const FVector3f Pl = Rot.UnrotateVector(P - Center) / A, Dl = Rot.UnrotateVector(D) / A;
	if (!SphereSpan(Pl, Dl, 1.f, Out[0])) return 0;
	if (Shape == EShape::Ellipsoid) return 1;
	const FVector3f In = (Axes - FVector3f(Thickness)).ComponentMax(FVector3f(1.f));
	FVector2f I;
	if (!SphereSpan(Rot.UnrotateVector(P - Center) / In, Rot.UnrotateVector(D) / In, 1.f, I)) return 1;
	Out[1] = FVector2f(I.Y, Out[0].Y); Out[0].Y = I.X;
	return 2;
}

bool FDinoOrgan::IsRib(const FVector3f& Q) const
{
	const float U = (Q.X + Slant * Q.Z) / FMath::Max(1.f, Pitch);
	return FMath::Frac(U) < Width / FMath::Max(1.f, Pitch);
}

// ---------------------------------------------------------------- posed skin

void FDinoPosedSkin::Pose(const FDinoBodyModel& M, const TArray<FMatrix44f>& Skin)
{
	const int32 N = M.P.Num(), Chunk = 4096;
	P.SetNumUninitialized(N);
	ParallelFor(FMath::DivideAndRoundUp(N, Chunk), [&](int32 c)
	{
		for (int32 v = c * Chunk, e = FMath::Min(N, v + Chunk); v < e; ++v)
		{
			FVector3f S(0);
			for (int32 k = 0; k < 4; ++k)
			{
				const uint16 W = M.BW[v * 4 + k];
				if (W) S += FVector3f(Skin[M.BI[v * 4 + k]].TransformPosition(M.P[v])) * (W * (1.f / 65535.f));
			}
			P[v] = S;
		}
	});
}

bool FDinoPosedSkin::MayTouch(const FDinoBodyModel& M, const TArray<FMatrix44f>& Skin, const FVector3f& A, const FVector3f& Dir, float Length)
{
	for (int32 b = 0; b < M.BoneSpheres.Num(); ++b)
	{
		const FSphere3f& S = M.BoneSpheres[b];
		if (S.W < 0.f) continue;
		const FVector3f C = Skin[b].TransformPosition(S.Center);
		const float Sc = Skin[b].GetMaximumAxisScale(), t = FMath::Clamp((C - A) | Dir, 0.f, Length);
		if (FVector3f::DistSquared(A + Dir * t, C) <= FMath::Square(S.W * Sc + 2.f)) return true;
	}
	return false;
}
