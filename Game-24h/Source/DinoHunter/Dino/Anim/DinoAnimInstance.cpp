#include "Dino/Anim/DinoAnimInstance.h"
#include "Dino/Anim/DinoMotion.h"
#include "Dino/Anim/DinoSolver.h"
#include "Animation/AnimNodeBase.h"
#include "BonePose.h"
#include "Misc/ScopeLock.h"

void FDinoAnimProxy::PreUpdate(UAnimInstance* I, float Dt)
{
	FAnimInstanceProxy::PreUpdate(I, Dt); State = CastChecked<UDinoAnimInstance>(I)->State;
}

bool FDinoAnimProxy::Evaluate(FPoseContext& Output)
{
	Output.Pose.ResetToRefPose(); if (!State.IsValid() || !State->A.IsValid()) return true;
	FDinoMotionState& S = *State; FScopeLock Lock(&S.Lock);
	const uint64 T0 = FPlatformTime::Cycles64(); dino::Animal& A = *S.A;
	if (S.PendingDt > 0 || A.pose.empty()) { A.Animate(S.PendingDt, *S.Ground); S.PendingDt = 0; }
	const FBoneContainer& BC = Output.Pose.GetBoneContainer();
	for (const FCompactPoseBoneIndex B : Output.Pose.ForEachBoneIndex())
	{
		const int32 M = BC.MakeMeshPoseIndex(B).GetInt(); const int32 R = S.BoneToRig.IsValidIndex(M) ? S.BoneToRig[M] : INDEX_NONE; if (R < 0) continue;
		const dino::BoneX& X = A.pose[R]; const FCompactPoseBoneIndex PB = BC.GetParentBoneIndex(B); const FQuat Q = FQuat(X.q.x, X.q.y, X.q.z, X.q.w) * S.RefRot[M]; const FVector P(X.p.x, X.p.y, X.p.z);
		FTransform L; const int32 PM = PB.IsValid() ? BC.MakeMeshPoseIndex(PB).GetInt() : INDEX_NONE; const int32 PR = PM >= 0 ? S.BoneToRig[PM] : INDEX_NONE;
		if (PR >= 0) { const dino::BoneX& Y = A.pose[PR]; const FQuat PQ = FQuat(Y.q.x, Y.q.y, Y.q.z, Y.q.w) * S.RefRot[PM]; L.SetRotation((PQ.Inverse() * Q).GetNormalized()); L.SetTranslation(PQ.UnrotateVector(P - FVector(Y.p.x, Y.p.y, Y.p.z))); }
		else if (PM == INDEX_NONE) { L.SetRotation(Q.GetNormalized()); L.SetTranslation(P); }
		else continue; // unknown parent, keep local bind pose instead of applying an absolute transform twice
		L.SetScale3D(FVector(X.s.x, X.s.y, X.s.z)); Output.Pose[B] = L;
	}
	S.CostUs = FMath::Lerp(S.CostUs, FPlatformTime::ToMilliseconds64(FPlatformTime::Cycles64() - T0) * 1000.0, 0.05); return true;
}
