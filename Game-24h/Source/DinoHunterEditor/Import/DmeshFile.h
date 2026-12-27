// Reader of our own mesh exchange file, see Tools/dmesh.py. Everything it returns is already converted to Unreal space
// (left handed, centimetres, Y right, V down) by the helpers at the bottom.
#pragma once
#include "CoreMinimal.h"
#include "Dom/JsonObject.h"
#include "MeshDescription.h"
#include "ReferenceSkeleton.h"

struct FDmeshArray
{
	FString Type;
	TArray<int64> Shape;
	const uint8* Data = nullptr;
	int64 Rows() const { return Shape.Num() ? Shape[0] : 0; }
	int64 Cols() const { return Shape.Num() > 1 ? Shape[1] : 1; }
	const float* F(int64 Row) const { return reinterpret_cast<const float*>(Data) + Row * Cols(); }
};

struct FDmeshBone { FName Name; int32 Parent = INDEX_NONE; FTransform World; FTransform Local; };
struct FDmeshAnim { FString Name; double Fps = 30; int32 Frames = 0; const FDmeshArray* Loc = nullptr; const FDmeshArray* Quat = nullptr; const FDmeshArray* Scale = nullptr; };

class FDmeshFile
{
public:
	TArray64<uint8> Bytes;
	TMap<FString, FDmeshArray> Arrays;
	TArray<FString> Materials, Morphs;
	TArray<FDmeshBone> Bones;
	TArray<FDmeshAnim> Anims;
	FString Error;

	bool Load(const FString& Path);
	const FDmeshArray* Find(const TCHAR* Name) const { return Arrays.Find(Name); }
	int32 NumVerts() const { return (int32)Arrays.FindChecked(TEXT("P")).Rows(); }
	int32 NumTris() const { return (int32)Arrays.FindChecked(TEXT("T")).Rows(); }

	// metres, right handed, Y left  ->  cm, left handed, Y right. The object stays the same physical object, so the winding order of the indices stays too.
	static FVector3f Pos(const float* p) { return FVector3f(p[0] * 100.f, -p[1] * 100.f, p[2] * 100.f); }
	static FVector3f Dir(const float* p) { return FVector3f(p[0], -p[1], p[2]); }
	static FQuat4f Rot(const float* q) { FQuat4f R(-q[1], q[2], -q[3], q[0]); R.Normalize(); return R; }
	static FVector2f Uv(const float* p) { return FVector2f(p[0], 1.f - p[1]); }

	/** Fills a mesh description. bSkeletal adds weights, bones and morph targets. bAllGroups makes one polygon group per slot even when unused.
	 *  OutUsedSlots: material slot of every polygon group. */
	bool ToMeshDescription(FMeshDescription& Out, bool bSkeletal, TArray<int32>& OutUsedSlots, int32& OutSkippedTris) const;
	bool ToReferenceSkeleton(FReferenceSkeleton& Out, FString& OutError) const;
};
