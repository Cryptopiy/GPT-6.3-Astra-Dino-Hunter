#include "DinoRockTrace.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/Archive.h"

FQuat FDinoWorldMap::GroveRotation(float Yaw, float Tilt, const FVector3f& GroundNormal)
{
	FQuat Q(FVector::UpVector, FMath::DegreesToRadians((double)Yaw));
	if (Tilt > 0.f)
		Q = FQuat::FindBetweenNormals(FVector::UpVector,
			FMath::Lerp(FVector::UpVector, FVector(GroundNormal), (double)Tilt).GetSafeNormal()) * Q;
	return Q;
}

bool FDinoRockTrace::Load(const FString& Dir, FDinoWorldMap& Map)
{
	static_assert(sizeof(FNode) == 36 && sizeof(FFace) == 36);
	TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*(Dir / TEXT("rock_surfaces.drb"))));
	if (!File) return false;
	uint8 Magic[4];
	int32 NumTypes = 0, NumPlaced = 0, FaceCount = 0;
	File->Serialize(Magic, 4);
	*File << NumTypes << NumPlaced;
	if (File->IsError() || FMemory::Memcmp(Magic, "DRK1", 4) || NumTypes < 1 || NumTypes > 128 ||
		NumPlaced < 1 || NumPlaced > Map.Trunks.Num()) return false;
	TMap<int32, int32> ModelByType;
	for (int32 I=0; I<NumTypes; ++I)
	{
		FGeometry& Geometry = Models.AddDefaulted_GetRef();
		int32 Type = 0, NumNodes = 0, NumFaces = 0;
		*File << Type << NumNodes << NumFaces << Geometry.Radius;
		if (File->IsError() || NumNodes < 1 || NumNodes > 1000000 || NumFaces < 1 || NumFaces > 4000000 ||
			!(Geometry.Radius > 0 && Geometry.Radius < 10000) || ModelByType.Contains(Type)) return false;
		if (File->TotalSize()-File->Tell() < (int64)(NumNodes+NumFaces)*36) return false;
		Geometry.Nodes.SetNumUninitialized(NumNodes);
		Geometry.Faces.SetNumUninitialized(NumFaces);
		File->Serialize(Geometry.Nodes.GetData(), (int64)NumNodes*36);
		File->Serialize(Geometry.Faces.GetData(), (int64)NumFaces*36);
		if (File->IsError()) return false;
		for (int32 N=0; N<NumNodes; ++N)
		{
			const FNode& Node = Geometry.Nodes[N];
			if (Node.Escape <= N || Node.Escape > NumNodes || Node.Count < 0 || Node.First < 0 ||
				Node.First > NumFaces-Node.Count) return false;
		}
		ModelByType.Add(Type, I);
		FaceCount += NumFaces;
	}
	if (File->Tell() != File->TotalSize()) return false;
	// Visual records and solid obstacles are emitted in the same order within
	// each category. Check every position before exposing the acceleration data.
	TArray<uint8> Visible;
	if (!FFileHelper::LoadFileToArray(Visible, *(Dir / TEXT("grove.f32"))) || Visible.Num() % (7*sizeof(float))) return false;
	Instances.Reserve(NumPlaced);
	int32 Trunk = 0;
	const float* P = reinterpret_cast<const float*>(Visible.GetData());
	for (int32 I=0, Num=Visible.Num()/(7*sizeof(float)); I<Num; ++I, P+=7)
	{
		const int32* Model = ModelByType.Find((int32)P[5]);
		if (!Model) continue;
		while (Trunk < Map.Trunks.Num() && Map.Trunks[Trunk].Kind != 3) ++Trunk;
		if (Trunk >= Map.Trunks.Num()) return false;
		const FDinoTrunk& Obstacle = Map.Trunks[Trunk++];
		if (Obstacle.Base.X != P[0] || Obstacle.Base.Y != P[1] || !(P[4] > 0.f)) return false;
		const FVector3f N = P[6] > .001f ? Map.Normal(P[0],P[1],110.f) : FVector3f(0,0,1);
		FStone& Rock = Instances.AddDefaulted_GetRef();
		Rock.Origin = FVector3f(P[0],P[1],P[2]);
		Rock.Orientation = FQuat4f(FDinoWorldMap::GroveRotation(P[3],P[6],N));
		Rock.Scale = P[4];
		Rock.Geometry = *Model;
		ExtraRadius = FMath::Max(ExtraRadius, Rock.Scale*Models[*Model].Radius - Obstacle.RadiusCm);
	}
	if (Instances.Num() != NumPlaced) return false;
	for (int32 I=Trunk; I<Map.Trunks.Num(); ++I) if (Map.Trunks[I].Kind == 3) return false;
	int32 Index = 0;
	for (FDinoTrunk& T : Map.Trunks) if (T.Kind == 3) T.RockIndex = Index++;
	UE_LOG(LogDino, Display, TEXT("Rock trace: %d surfaces, %d faces, %d placements"), Models.Num(), FaceCount, Index);
	return true;
}


bool FDinoRockTrace::Trace(const FDinoTrunk& Tr, const FVector& Origin, const FVector& Dir, double& Distance, FVector& Normal) const
{
	const FStone& Instance = Instances[Tr.RockIndex];
	const FGeometry& Geometry = Models[Instance.Geometry];
	const FVector Relative = Origin - FVector(Instance.Origin);
	const double At = FMath::Clamp(-FVector::DotProduct(Relative, Dir), 0., Distance);
	if ((Relative + Dir * At).SizeSquared() > FMath::Square((double)Instance.Scale * Geometry.Radius)) return false;
	const FQuat Q(Instance.Orientation);
	const FVector A = Q.UnrotateVector(Relative) / Instance.Scale;
	const FVector V = Q.UnrotateVector(Dir) / Instance.Scale;
	const FVector Inv(1. / (FMath::Abs(V.X) < 1.e-14 ? 1.e-14 : V.X),
					  1. / (FMath::Abs(V.Y) < 1.e-14 ? 1.e-14 : V.Y),
					  1. / (FMath::Abs(V.Z) < 1.e-14 ? 1.e-14 : V.Z));
	bool bHit = false;
	for (int32 I=0; I<Geometry.Nodes.Num();)
	{
		const FNode& Node = Geometry.Nodes[I];
		double Min = 0., Max = Distance;
		for (int32 K=0; K<3; ++K)
		{
			const double T0 = (Node.Lo[K] - A[K] - .0001)*Inv[K];
			const double T1 = (Node.Hi[K] - A[K] + .0001)*Inv[K];
			Min = FMath::Max(Min, FMath::Min(T0,T1));
			Max = FMath::Min(Max, FMath::Max(T0,T1));
		}
		if (Min > Max) { I = Node.Escape; continue; }
		++I;
		for (int32 F=Node.First; F<Node.First+Node.Count; ++F)
		{
			const FFace& Tri = Geometry.Faces[F];
			const FVector T(Tri.A), E1 = FVector(Tri.B)-T, E2 = FVector(Tri.C)-T;
			const FVector P = FVector::CrossProduct(V,E2);
			const double Det = FVector::DotProduct(E1,P);
			if (FMath::Abs(Det) < 1.e-10) continue;
			const FVector Rel = A-T;
			const double U = FVector::DotProduct(Rel,P)/Det;
			if (U < -1.e-9 || U > 1.000000001) continue;
			const FVector Cross = FVector::CrossProduct(Rel,E1);
			const double W = FVector::DotProduct(V,Cross)/Det;
			if (W < -1.e-9 || U+W > 1.000000001) continue;
			const double Hit = FVector::DotProduct(E2,Cross)/Det;
			if (Hit < 0. || Hit > Distance) continue;
			Distance = Hit;
			Normal = Q.RotateVector(FVector::CrossProduct(E1,E2).GetSafeNormal());
			if (FVector::DotProduct(Normal,Dir) > 0.) Normal = -Normal;
			bHit = true;
		}
	}
	return bHit;
}
