#pragma once

#include "DinoWorldMap.h"

/** Immutable solid surfaces, one hierarchy per original DMS mesh. The query
 * stays in centimetres along the original world ray, even for scaled rocks. */
struct FDinoRockTrace
{
	struct FNode
	{
		float Lo[3], Hi[3];
		int32 First, Count, Escape;
	};
	struct FFace { FVector3f A, B, C; };
	struct FGeometry
	{
		float Radius = 0.f;
		TArray<FNode> Nodes;
		TArray<FFace> Faces;
	};
	struct FStone
	{
		FVector3f Origin;
		FQuat4f Orientation;
		float Scale;
		int32 Geometry;
	};
	TArray<FGeometry> Models;
	TArray<FStone> Instances;
	float ExtraRadius = 0.f;
	bool Load(const FString& Dir, FDinoWorldMap& Map);
	bool Trace(const FDinoTrunk& Tr, const FVector& Origin, const FVector& Dir, double& Distance, FVector& Normal) const;
};
