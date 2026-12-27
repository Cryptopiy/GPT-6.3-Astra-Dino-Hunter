#include "DinoAnimInstance.h"
#include "Animation/AnimNodeBase.h"

void FDinoAnimProxy::Update(float)
{
	if (!Data || bFrozen || !bFresh) return;
	bFresh = false;
	if (!Cs.Num()) Pose.Init(Data, Seed);
	Pose.Solve(Frame, Cs, bCheap);
}

bool FDinoAnimProxy::Evaluate(FPoseContext& Out)
{
	const FBoneContainer& BC = Out.Pose.GetBoneContainer();
	if (!Cs.Num()) { Out.ResetToRefPose(); return true; }
	for (const FCompactPoseBoneIndex C : Out.Pose.ForEachBoneIndex())
	{
		const int32 B = BC.MakeMeshPoseIndex(C).GetInt();
		const FCompactPoseBoneIndex P = BC.GetParentBoneIndex(C);
		if (!Cs.IsValidIndex(B)) continue;
		FTransform L = P == INDEX_NONE ? Cs[B] : Cs[B].GetRelativeTransform(Cs[BC.MakeMeshPoseIndex(P).GetInt()]);
		L.NormalizeRotation();
		Out.Pose[C] = L;
	}
	return true;
}

void UDinoAnimInstance::Push(const FDinoSpeciesData* InData, const FDinoBodyFrame& Frame, int32 InSeed, bool bInCheap)
{
	Pending = Frame;
	Data = InData;
	Seed = InSeed;
	bCheap = bInCheap;
	bFresh = true;
}

void UDinoAnimInstance::Freeze(const TArray<FTransform>& Cs) { Frozen = Cs; }

void UDinoAnimInstance::NativeUpdateAnimation(float)
{
	FDinoAnimProxy& X = GetProxyOnGameThread<FDinoAnimProxy>();
	if (Frozen.Num())
	{
		X.Cs = Frozen;
		X.bFrozen = true;
		return;
	}
	if (!bFresh) return;
	X.Frame = Pending;
	X.Data = Data;
	X.Seed = Seed;
	X.bCheap = bCheap;
	X.bFresh = true;
	bFresh = false;
}
