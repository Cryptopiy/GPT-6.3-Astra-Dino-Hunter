#include "DinoWorldMap.h"
#include "DinoRockTrace.h"
#include "Misc/FileHelper.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
	// Use the very same solid for a line of sight as for a bullet.
	// Only the surrounding brush can transmit part of the view.
	bool TrunkIntersection(const FDinoTrunk* Tr,const FVector& A,const FVector& D,double Len,double& Th,bool& bCap)
	{
		const FVector2D O(A.X - Tr->Base.X, A.Y - Tr->Base.Y), V(D.X, D.Y);
		const double Qa = V.SizeSquared(), Qb = FVector2D::DotProduct(O, V), Qc = O.SizeSquared() - FMath::Square(Tr->RadiusCm);
		const double Disc = Qb * Qb - Qa * Qc;
		// Intersect the interval inside the cylinder with both caps.
		// The muzzle or a substep can already lie inside its XY circle.
		Th = 0.;
		double End = Len;
		if (Qa >= 1.e-12)
		{
			if (Disc < 0.) return false;
			const double Root = FMath::Sqrt(Disc);
			Th = FMath::Max(Th,(-Qb-Root)/Qa);
			End = FMath::Min(End,(-Qb+Root)/Qa);
		}
		else if (Qc > 0.) return false;
		const double Z0 = Tr->Base.Z - 50., Z1 = Tr->Base.Z + Tr->HeightCm;
		bCap = false;
		if (FMath::Abs(D.Z) > 1.e-10)
		{
			const double T0 = (Z0-A.Z)/D.Z, T1 = (Z1-A.Z)/D.Z;
			bCap = FMath::Min(T0,T1) > Th;
			Th = FMath::Max(Th,FMath::Min(T0,T1));
			End = FMath::Min(End,FMath::Max(T0,T1));
		}
		else if (A.Z < Z0 || A.Z > Z1) return false;
		return Th <= End;
	}
}

const FDinoWorldMap& FDinoWorldMap::Get()
{
	static FDinoWorldMap* Map = []()
	{
		FDinoWorldMap* M = new FDinoWorldMap();
		M->Load();
		return M;
	}();
	return *Map;
}

void FDinoWorldMap::Load()
{
	FString Dir = FPaths::ProjectContentDir() / TEXT("WorldData");
	FParse::Value(FCommandLine::Get(), TEXT("-WorldDataDir="), Dir);     // tests with a stand-in world
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *(Dir / TEXT("world.json"))))
	{
		UE_LOG(LogDino, Warning, TEXT("No world data in %s"), *Dir);
		return;
	}
	TSharedPtr<FJsonObject> J;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J)
	{
		UE_LOG(LogDino, Error, TEXT("Broken world.json"));
		return;
	}
	auto LoadRaw = [&](const TCHAR* File, auto& Out, int64 Expected) -> bool
	{
		TArray64<uint8> Bytes;
		if (!FFileHelper::LoadFileToArray(Bytes, *(Dir / File))) { UE_LOG(LogDino, Error, TEXT("Missing world layer %s"), File); return false; }
		using T = typename TRemoveReference<decltype(Out[0])>::Type;
		if (Bytes.Num() != Expected * (int64)sizeof(T)) { UE_LOG(LogDino, Error, TEXT("World layer %s: %lld bytes, expected %lld"), File, Bytes.Num(), Expected * (int64)sizeof(T)); return false; }
		Out.SetNumUninitialized(Expected);
		FMemory::Memcpy(Out.GetData(), Bytes.GetData(), Bytes.Num());
		return true;
	};

	HeightRes = J->GetIntegerField(TEXT("height_res"));
	HeightStep = J->GetNumberField(TEXT("height_step_cm"));
	HeightScale = (float)J->GetNumberField(TEXT("height_scale_cm"));
	HeightOffset = (float)J->GetNumberField(TEXT("height_offset_cm"));
	Half = (HeightRes - 1) * HeightStep * 0.5;
	MaskRes = J->GetIntegerField(TEXT("mask_res"));
	MaskStep = J->GetNumberField(TEXT("mask_step_cm"));
	const int64 NH = (int64)HeightRes * HeightRes, NM = (int64)MaskRes * MaskRes;
	bool bOk = LoadRaw(TEXT("height.r16"), HeightRaw, NH);
	bOk &= LoadRaw(TEXT("water.r16"), WaterRaw, NM);
	bOk &= LoadRaw(TEXT("flow.rg8s"), FlowRaw, NM * 2);
	bOk &= LoadRaw(TEXT("surface.r8"), MaskSurface, NM);
	bOk &= LoadRaw(TEXT("canopy.r8"), MaskCanopy, NM);
	bOk &= LoadRaw(TEXT("under.r8"), MaskUnder, NM);
	bOk &= LoadRaw(TEXT("trail.r8"), MaskTrail, NM);
	for (int32 i = 0; i < Dino::NumPlaces; ++i)
	{
		bOk &= LoadRaw(*FString::Printf(TEXT("habitat_%s.r8"), Dino::ToString((EDinoPlace)i)), MaskBiome[i], NM);
	}
	if (!bOk) return;

	const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
	if (J->TryGetArrayField(TEXT("views"), Arr))
	{
		for (const TSharedPtr<FJsonValue>& V : *Arr)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			const TArray<TSharedPtr<FJsonValue>> P = O->GetArrayField(TEXT("pos")), R = O->GetArrayField(TEXT("rot"));
			FViewpoint W;
			W.Name = FName(*O->GetStringField(TEXT("name")));
			W.Pos = FVector(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber());
			W.Rot = FRotator(R[0]->AsNumber(), R[1]->AsNumber(), R[2]->AsNumber());
			W.Fov = (float)O->GetNumberField(TEXT("fov"));
			Views.Add(W);
		}
	}
	const TSharedPtr<FJsonObject>* Pl = nullptr;
	for (FVector& P : Places) P = FVector::ZeroVector;
	if (J->TryGetObjectField(TEXT("places"), Pl))
	{
		for (int32 i = 0; i < Dino::NumPlaces; ++i)
		{
			const TArray<TSharedPtr<FJsonValue>>* P = nullptr;
			if ((*Pl)->TryGetArrayField(Dino::ToString((EDinoPlace)i), P))
			{
				Places[i] = FVector((*P)[0]->AsNumber(), (*P)[1]->AsNumber(), 0.0);
				Places[i].Z = Height(Places[i].X, Places[i].Y);
			}
		}
	}

	// Trunks: 7 floats each (x, y, z, radius, height, crown radius, kind).
	TArray64<uint8> Bytes;
	if (FFileHelper::LoadFileToArray(Bytes, *(Dir / TEXT("trunks.f32"))))
	{
		const int32 N = (int32)(Bytes.Num() / (7 * sizeof(float)));
		const float* F = reinterpret_cast<const float*>(Bytes.GetData());
		// Construct FDinoTrunk so non-rock entries retain RockIndex==INDEX_NONE.
		// A zero-filled allocator page otherwise silently maps a tree to stone 0.
		Trunks.SetNum(N);
		for (int32 i = 0; i < N; ++i, F += 7)
		{
			FDinoTrunk& T = Trunks[i];
			T.Base = FVector3f(F[0], F[1], F[2]);
			T.RadiusCm = F[3];
			T.HeightCm = F[4];
			T.CrownRadiusCm = F[5];
			T.Kind = (uint8)F[6];
			T.RockIndex = INDEX_NONE;
			MaxObstacleRadius = FMath::Max(MaxObstacleRadius,T.RadiusCm);
		}
	}
	if (FPaths::FileExists(Dir / TEXT("rock_surfaces.drb")))
	{
		auto Rocks = MakeShared<FDinoRockTrace>();
		if (Rocks->Load(Dir,*this)) RockTrace = Rocks;
		else UE_LOG(LogDino, Error, TEXT("Rock trace does not match grove/trunks. Rebuild Assets/rocks/trace.py"));
	}
	// Uniform grid over the map, counting sort.
	GridRes = FMath::Max(1, FMath::CeilToInt(2.0 * Half / GridStep));
	GridStart.Init(0, GridRes * GridRes + 1);
	auto Cell = [&](const FDinoTrunk& T)
	{
		const int32 X = FMath::Clamp((int32)((T.Base.X + Half) / GridStep), 0, GridRes - 1);
		const int32 Y = FMath::Clamp((int32)((T.Base.Y + Half) / GridStep), 0, GridRes - 1);
		return Y * GridRes + X;
	};
	for (const FDinoTrunk& T : Trunks) ++GridStart[Cell(T) + 1];
	for (int32 i = 1; i < GridStart.Num(); ++i) GridStart[i] += GridStart[i - 1];
	GridItems.SetNumUninitialized(Trunks.Num());
	TArray<int32> Fill(GridStart.GetData(), GridRes * GridRes);
	for (int32 i = 0; i < Trunks.Num(); ++i) GridItems[Fill[Cell(Trunks[i])]++] = i;

	bLoaded = true;
	if (FParse::Param(FCommandLine::Get(), TEXT("CheckSolids")))
	{
		int32 Probes = 0, Errors = 0;
		TSet<int32> Checked;
		if (RockTrace)
		{
			for (const FDinoTrunk& Tr : Trunks)
			{
				if (Tr.Kind!=3 || Tr.RockIndex < 0) continue;
				const auto& Stone = RockTrace->Instances[Tr.RockIndex];
				if (Checked.Contains(Stone.Geometry)) continue;
				const FVector Axis(Tr.Base);
				const FVector Start = Axis + FVector(0.,0.,Tr.HeightCm+700.);
				const FVector End = Axis - FVector(0.,0.,20.);
				FVector Point, NormalHit;
				EDinoSurface Su;
				if (!Raycast(Start,End,Point,NormalHit,Su) || Su != EDinoSurface::Rock || NormalHit.Z < .12) continue;
				Checked.Add(Stone.Geometry);
				for (int32 SlopeIndex=-1; SlopeIndex<=1; ++SlopeIndex)
				{
					const FVector Tilt = FVector(0.35*SlopeIndex,-.21*SlopeIndex,1.).GetSafeNormal();
					const FVector A = Point+Tilt*60., B = Point-Tilt*5.;
					FVector Hit, Side;
					const bool bContact = Raycast(A,B,Hit,Side,Su);
					const bool bBlocked = SightBlock(A,B) > .99f;
					++Probes;
					if (!bContact || Su != EDinoSurface::Rock || !bBlocked || FVector::Dist(A, Hit) > 60.01) ++Errors;
				}
			}
		}
		UE_LOG(LogDino,Display,TEXT("Rock test: %d models, %d rays, %d mismatches"),Checked.Num(),Probes,Errors);
		if (!RockTrace || Checked.Num() != RockTrace->Models.Num() || Errors)
			UE_LOG(LogDino,Error,TEXT("Solid trace validation failed"));

		// Regression for the fir directly in front of a lakeside viewpoint.
		// A recognisable piece of flank around the trunk is different from
		// seeing the animal *through* it. Cover near and far, in both directions.
		int32 TreeRays=0, TreeErrors=0;
		auto ThroughWood = [&](const FVector& A, const FVector& B)
		{
			FVector P,N;
			EDinoSurface Su;
			++TreeRays;
			if (!Raycast(A,B,P,N,Su) || Su!=EDinoSurface::Wood || SightBlock(A,B)<.999f)
				++TreeErrors;
		};
		ThroughWood(FVector(47069.,-2083.,257.),FVector(48469.,-2083.,120.));
		for (const FDinoTrunk& Tr : Trunks)
		{
			if (Tr.Kind>2 || Tr.HeightCm<550.f || Tr.RadiusCm<20.f) continue;
			const FVector Core=FVector(Tr.Base)+FVector(0,0,320.);
			const FVector R(Tr.RadiusCm+8.,0.,0.);
			ThroughWood(Core-R,Core+R);
			ThroughWood(Core+R,Core-R);
			ThroughWood(Core,Core+R);
			if (TreeRays>=97) break;
		}
		UE_LOG(LogDino,Display,TEXT("Trunk test: %d rays, %d mismatches"),TreeRays,TreeErrors);
		if (TreeErrors || TreeRays<97) UE_LOG(LogDino,Error,TEXT("Wood sight and contact disagree"));
	}
	UE_LOG(LogDino, Display, TEXT("World data: height %d, masks %d, %d trunks, %d viewpoints"), HeightRes, MaskRes, Trunks.Num(), Views.Num());
}

float FDinoWorldMap::Height(double X, double Y) const
{
	if (!HeightRaw.Num()) return 0.f;
	const double FX = FMath::Clamp((X + Half) / HeightStep, 0.0, HeightRes - 1.001);
	const double FY = FMath::Clamp((Y + Half) / HeightStep, 0.0, HeightRes - 1.001);
	const int32 IX = (int32)FX, IY = (int32)FY;
	const float U = (float)(FX - IX), V = (float)(FY - IY);
	const uint16* P = HeightRaw.GetData() + (int64)IY * HeightRes + IX;
	const float H00 = P[0], H10 = P[1], H01 = P[HeightRes], H11 = P[HeightRes + 1];
	// Same triangle split as the landscape heightfield.
	const float H = U > V ? H00 + (H10 - H00) * U + (H11 - H10) * V : H00 + (H11 - H01) * U + (H01 - H00) * V;
	return H * HeightScale + HeightOffset;
}

FVector3f FDinoWorldMap::Normal(double X, double Y, float D) const
{
	const float DX = Height(X + D, Y) - Height(X - D, Y);
	const float DY = Height(X, Y + D) - Height(X, Y - D);
	return FVector3f(-DX, -DY, 2.f * D).GetSafeNormal();
}

float FDinoWorldMap::Slope(double X, double Y) const
{
	const FVector3f N = Normal(X, Y, 200.f);
	return FMath::Sqrt(FMath::Max(0.f, 1.f - N.Z * N.Z)) / FMath::Max(N.Z, 0.05f);
}

int32 FDinoWorldMap::MaskIndex(double X, double Y) const
{
	const int32 IX = FMath::Clamp(FMath::RoundToInt32((X + Half) / MaskStep), 0, MaskRes - 1);
	const int32 IY = FMath::Clamp(FMath::RoundToInt32((Y + Half) / MaskStep), 0, MaskRes - 1);
	return IY * MaskRes + IX;
}

float FDinoWorldMap::SampleMask(const TArray64<uint8>& M, double X, double Y) const
{
	if (!M.Num()) return 0.f;
	const double FX = FMath::Clamp((X + Half) / MaskStep, 0.0, MaskRes - 1.001);
	const double FY = FMath::Clamp((Y + Half) / MaskStep, 0.0, MaskRes - 1.001);
	const int32 IX = (int32)FX, IY = (int32)FY;
	const float U = (float)(FX - IX), V = (float)(FY - IY);
	const uint8* P = M.GetData() + (int64)IY * MaskRes + IX;
	return FMath::Lerp(FMath::Lerp((float)P[0], (float)P[1], U), FMath::Lerp((float)P[MaskRes], (float)P[MaskRes + 1], U), V) / 255.f;
}

float FDinoWorldMap::Water(double X, double Y) const
{
	if (!WaterRaw.Num()) return -UE_BIG_NUMBER;
	const double FX = FMath::Clamp((X + Half) / MaskStep, 0.0, MaskRes - 1.001);
	const double FY = FMath::Clamp((Y + Half) / MaskStep, 0.0, MaskRes - 1.001);
	const int32 IX = (int32)FX, IY = (int32)FY;
	const uint16* P = WaterRaw.GetData() + (int64)IY * MaskRes + IX;
	const uint16 A = P[0], B = P[1], C = P[MaskRes], D = P[MaskRes + 1];
	if (!A || !B || !C || !D)
	{
		const uint16 M = FMath::Max(FMath::Max(A, B), FMath::Max(C, D));
		return M ? M * HeightScale + HeightOffset : -UE_BIG_NUMBER;
	}
	const float U = (float)(FX - IX), V = (float)(FY - IY);
	return FMath::Lerp(FMath::Lerp((float)A, (float)B, U), FMath::Lerp((float)C, (float)D, U), V) * HeightScale + HeightOffset;
}

FVector2f FDinoWorldMap::Flow(double X, double Y) const
{
	if (!FlowRaw.Num()) return FVector2f::ZeroVector;
	const int64 I = MaskIndex(X, Y);
	return FVector2f(FlowRaw[I * 2], FlowRaw[I * 2 + 1]) * (300.f / 127.f);
}

float FDinoWorldMap::Ground(double X, double Y, bool bIce) const
{
	const float H = Height(X, Y);
	return bIce ? FMath::Max(H, Water(X, Y)) : H;
}

EDinoSurface FDinoWorldMap::Surface(double X, double Y) const
{
	const float D = WaterDepth(X, Y);
	if (D > 80.f) return EDinoSurface::DeepWater;
	if (D > 4.f) return EDinoSurface::ShallowWater;
	return MaskSurface.Num() ? (EDinoSurface)MaskSurface[MaskIndex(X, Y)] : EDinoSurface::Grass;
}

float FDinoWorldMap::Canopy(double X, double Y) const { return SampleMask(MaskCanopy, X, Y); }
float FDinoWorldMap::Undergrowth(double X, double Y) const { return SampleMask(MaskUnder, X, Y); }
float FDinoWorldMap::Trail(double X, double Y) const { return SampleMask(MaskTrail, X, Y); }
float FDinoWorldMap::Habitat(EDinoPlace Place, double X, double Y) const { return SampleMask(MaskBiome[(int32)Place], X, Y); }

bool FDinoWorldMap::InsidePlayable(double X, double Y, float Margin) const
{
	const double L = Half - 6000.0 - Margin;
	return FMath::Abs(X) < L && FMath::Abs(Y) < L;
}

void FDinoWorldMap::QueryTrunks(const FVector2D& P, float R, TArray<const FDinoTrunk*, TInlineAllocator<64>>& Out) const
{
	if (!GridItems.Num()) return;
	// A large rock may straddle a cell even when its centre lies beyond the search disk.
	const double Reach = R+MaxObstacleRadius;
	const int32 X0 = FMath::Clamp((int32)((P.X - Reach + Half) / GridStep), 0, GridRes - 1), X1 = FMath::Clamp((int32)((P.X + Reach + Half) / GridStep), 0, GridRes - 1);
	const int32 Y0 = FMath::Clamp((int32)((P.Y - Reach + Half) / GridStep), 0, GridRes - 1), Y1 = FMath::Clamp((int32)((P.Y + Reach + Half) / GridStep), 0, GridRes - 1);
	for (int32 Y = Y0; Y <= Y1; ++Y)
	{
		for (int32 X = X0; X <= X1; ++X)
		{
			const int32 C = Y * GridRes + X;
			for (int32 i = GridStart[C]; i < GridStart[C + 1]; ++i)
			{
				const FDinoTrunk& T = Trunks[GridItems[i]];
				if (FMath::Square(T.Base.X - P.X) + FMath::Square(T.Base.Y - P.Y) <= FMath::Square((double)R + T.RadiusCm)) Out.Add(&T);
			}
		}
	}
}

bool FDinoWorldMap::Raycast(const FVector& A, const FVector& B, FVector& OutHit, FVector& OutNormal, EDinoSurface& OutSurface) const
{
	const double Len = FVector::Dist(A, B);
	if (Len < 1e-3) return false;
	const FVector D = (B - A) / Len;
	double Best = Len + 1.0;
	// Terrain: march by the clearance above ground, then refine by bisection.
	double T = 0.0, Prev = 0.0;
	while (T <= Len)
	{
		const FVector P = A + D * T;
		const double Clear = P.Z - Height(P.X, P.Y);
		if (Clear <= 0.0)
		{
			double Lo = Prev, Hi = T;
			for (int32 i = 0; i < 14; ++i)
			{
				const double M = (Lo + Hi) * 0.5;
				const FVector Q = A + D * M;
				(Q.Z > Height(Q.X, Q.Y) ? Lo : Hi) = M;
			}
			Best = Hi;
			break;
		}
		if (T >= Len) break;
		Prev = T;
		T = FMath::Min(Len, T+FMath::Clamp(Clear * 0.5, 25.0, 1500.0));
	}
	bool bHit = Best <= Len;
	if (bHit)
	{
		OutHit = A + D * Best;
		OutNormal = FVector(Normal(OutHit.X, OutHit.Y));
		OutSurface = Surface(OutHit.X, OutHit.Y);
	}
	// Trunks as capped cylinders, cell by cell along the ray.
	const double Step = GridStep * 0.5;
	TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
	for (double S = 0.0; S <= FMath::Min(Best, Len); S += Step)
	{
		Near.Reset();
		const FVector P = A + D * S;
		QueryTrunks(FVector2D(P.X, P.Y), (float)Step + (RockTrace ? RockTrace->ExtraRadius : 0.f), Near);
		for (const FDinoTrunk* Tr : Near)
		{
			if (Tr->Kind==3 && Tr->RockIndex != INDEX_NONE && RockTrace)
			{
				double Th = FMath::Min(Len,Best);
				FVector N;
				if (RockTrace->Trace(*Tr, A, D, Th, N) && Th < Best)
				{
					Best = Th;
					bHit = true;
					OutHit = A + D * Th;
					OutNormal = N;
					OutSurface = EDinoSurface::Rock;
				}
				continue;
			}
			double Th;
			bool bCap;
			if (!TrunkIntersection(Tr,A,D,FMath::Min(Best,Len),Th,bCap) || Th>=Best) continue;
			const FVector H = A + D * Th;
			Best = Th;
			bHit = true;
			OutHit = H;
			OutNormal = bCap ? FVector(0.,0.,D.Z > 0. ? -1. : 1.) : FVector(H.X - Tr->Base.X, H.Y - Tr->Base.Y, 0.0).GetSafeNormal();
			if (Th == 0.) OutNormal = -D;
			OutSurface = Tr->Kind == 3 ? EDinoSurface::Rock : EDinoSurface::Wood;
		}
	}
	return bHit;
}

float FDinoWorldMap::SightBlock(const FVector& Eye, const FVector& Target) const
{
	const double Len = FVector::Dist(Eye, Target);
	if (Len < 1.0) return 0.f;
	const FVector D = (Target - Eye) / Len;
	float Open = 1.f;
	const double Step = FMath::Clamp(Len / 60.0, 100.0, 600.0);
	for (double S = Step; S < Len - 50.0; S += Step)
	{
		const FVector P = Eye + D * S;
		const float G = Height(P.X, P.Y);
		if (P.Z < G) return 1.f;
		// Undergrowth is about 1.2 m tall and thins out upward.
		const float Above = (float)(P.Z - G);
		if (Above < 160.f) Open *= FMath::Exp(-Undergrowth(P.X, P.Y) * (1.f - Above / 160.f) * (float)Step / 900.f);
	}
	TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
	const double TStep = 900.0;
	const FVector2D E(Eye.X, Eye.Y), V = FVector2D(D).GetSafeNormal();
	const double XY = FVector::Dist2D(Eye,Target);
	for (double S = 0.0; S < FMath::Max(XY,.01); S += TStep)
	{
		Near.Reset();
		const double End = FMath::Min(S + TStep, XY);
		QueryTrunks(E + V * ((S+End)*.5), (float)((End-S)*.5) + FMath::Max(150.f, RockTrace ? RockTrace->ExtraRadius : 0.f), Near);
		for (const FDinoTrunk* T : Near)
		{
			if (T->Kind==3 && T->RockIndex != INDEX_NONE && RockTrace)
			{
				double Limit = Len;
				FVector N;
				if (RockTrace->Trace(*T,Eye,D,Limit,N)) return 1.f;
				continue;
			}
			const FVector2D O(T->Base.X - E.X, T->Base.Y - E.Y);
			const double Along = FVector2D::DotProduct(O,V);
			const double Side = FMath::Abs(O.X * V.Y - O.Y * V.X);
			if (Side >= 2. * T->RadiusCm) continue;
			if (Side <= T->RadiusCm)
			{
				double Th;
				bool bCap;
				if (TrunkIntersection(T,Eye,D,Len,Th,bCap)) return 1.f;
			}
			// A near miss through twigs should weaken detection only once,
			// even when this trunk is returned by two adjacent grid queries.
			if (Along < S || Along >= End || Along < 28. || Along > XY-35.) continue;
			const double Z = Eye.Z + (Target.Z-Eye.Z)*(Along/XY);
			if (Z >= T->Base.Z - 50. && Z <= T->Base.Z + T->HeightCm) Open *= 0.8f;
		}
		if (Open < 0.02f) return 1.f;
	}
	return 1.f - Open;
}

const FDinoWorldMap::FViewpoint* FDinoWorldMap::FindView(FName Name) const
{
	return Views.FindByPredicate([&](const FViewpoint& V) { return V.Name == Name; });
}

FVector FDinoWorldMap::PlaceCenter(EDinoPlace Place) const
{
	return (int32)Place < Dino::NumPlaces ? Places[(int32)Place] : FVector::ZeroVector;
}
