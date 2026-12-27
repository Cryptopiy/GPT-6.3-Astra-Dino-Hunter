#include "Import/DinoEditorLibrary.h"
#include "Import/DmeshFile.h"
#include "Import/ImportCommon.h"
#include "Animation/AnimData/IAnimationDataController.h"
#include "Animation/AnimSequence.h"
#include "Animation/MorphTarget.h"
#include "Animation/Skeleton.h"
#include "AssetCompilingManager.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkinnedAssetCommon.h"
#include "Materials/Material.h"
#include "MaterialDomain.h"
#include "Misc/FileHelper.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "PhysicsAssetUtils.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "PhysicsEngine/PhysicsConstraintTemplate.h"
#include "PhysicsEngine/SkeletalBodySetup.h"
#include "Rendering/SkeletalMeshLODModel.h"
#include "Rendering/SkeletalMeshModel.h"
#include "SkeletalMeshAttributes.h"

using namespace DinoImport;

static bool SameHierarchy(const FReferenceSkeleton& A, const FReferenceSkeleton& B)
{
	if (A.GetRawBoneNum() != B.GetRawBoneNum()) return false;
	for (int32 i = 0; i < A.GetRawBoneNum(); ++i) if (A.GetBoneName(i) != B.GetBoneName(i) || A.GetRawParentIndex(i) != B.GetRawParentIndex(i)) return false;
	return true;
}

FString UDinoEditorLibrary::ImportSkeletalMesh(const FString& File, const FString& AssetPath, const FString& OptionsJson)
{
	const double T0 = FPlatformTime::Seconds();
	TSharedPtr<FJsonObject> O; if (!ParseOptions(OptionsJson, O)) return FString();
	static const TSet<FString> Known = { "materials","skeleton","nanite","nanite_shape","fallback_percent","fallback_error","keep_percent","trim_error","explicit_tangents","lerp_uvs","max_edge_factor","position_precision",
		"displacement_uv","lods","full_precision_uv","high_precision_tangents","high_precision_weights","influences","save","bounds_extend" };
	if (!CheckKeys(*O, Known)) return FString();
	FDmeshFile D; if (!D.Load(Resolve(File))) { Fail(D.Error); return FString(); }
	FReferenceSkeleton Ref; FString Err;
	if (!D.ToReferenceSkeleton(Ref, Err)) { Fail(Err); return FString(); }
	if (!D.Find(TEXT("BI"))) { Fail(TEXT("the file has no weights (BI, BW)")); return FString(); }

	struct FLod { TUniquePtr<FDmeshFile> File; float Percent = 100, Screen = 1; };
	TArray<FLod> Lods; Lods.AddDefaulted();
	const TArray<TSharedPtr<FJsonValue>>* JL = nullptr;
	if (O->TryGetArrayField(TEXT("lods"), JL))
		for (const auto& V : *JL)
		{
			const TSharedPtr<FJsonObject> L = V->AsObject(); FLod& X = Lods.AddDefaulted_GetRef();
			X.Screen = Num(*L, TEXT("screen"), FMath::Pow(0.5f, Lods.Num() - 1)); X.Percent = Num(*L, TEXT("percent"), 50);
			if (L->HasField(TEXT("file")))
			{
				X.File = MakeUnique<FDmeshFile>(); if (!X.File->Load(Resolve(L->GetStringField(TEXT("file"))))) { Fail(X.File->Error); return FString(); }
				if (X.File->Bones.Num() != D.Bones.Num() || X.File->Materials != D.Materials) { Fail(TEXT("a LOD file must have the same bones and the same material slot list as the main file")); return FString(); }
			}
		}

	FString SkelPath = Str(*O, TEXT("skeleton"), TEXT(""));
	const bool bOwnSkeleton = SkelPath.IsEmpty(); bool bNewSkel = false;
	if (bOwnSkeleton) SkelPath = FPackageName::ObjectPathToPackageName(AssetPath) + TEXT("_Skeleton");
	USkeleton* Skel = bOwnSkeleton ? FindOrCreate<USkeleton>(SkelPath, bNewSkel) : LoadObject<USkeleton>(nullptr, *SkelPath);
	if (!Skel) { Fail(TEXT("no skeleton ") + SkelPath); return FString(); }

	bool bNew = false;
	USkeletalMesh* Mesh = FindOrCreate<USkeletalMesh>(AssetPath, bNew); if (!Mesh) return FString();
	FMeshNaniteSettings NS = Mesh->GetNaniteSettings();
	if (!ReadNanite(*O, NS, false)) return FString();
	if (!bNew) FAssetCompilingManager::Get().FinishCompilationForObjects({ Mesh });
	int32 Skipped = 0;
	{
		FScopedSkeletalMeshPostEditChange Scope(Mesh);
		Mesh->PreEditChange(nullptr);
		if (!bNew) Mesh->UnregisterAllMorphTarget();
		Mesh->GetImportedModel()->LODModels.Empty();
		Mesh->SetNumSourceModels(0);
		Mesh->SetRefSkeleton(Ref);
		Mesh->GetRefBasesInvMatrix().Empty();
		Mesh->CalculateInvRefMatrices();
		Mesh->SetNaniteSettings(NS);

		const TArray<FSkeletalMaterial> Old = Mesh->GetMaterials(); TArray<FSkeletalMaterial> Mats;
		for (const FString& S : D.Materials)
		{
			UMaterialInterface* M = nullptr;
			for (const FSkeletalMaterial& X : Old) if (X.MaterialSlotName == FName(*S)) M = X.MaterialInterface;
			if (UMaterialInterface* W = MaterialFor(*O, S)) M = W;
			Mats.Add(FSkeletalMaterial(M ? M : DefaultMaterial(), FName(*S), FName(*S)));
		}
		Mesh->SetMaterials(Mats);
		for (const FSkeletalMaterial& M : Mats)
			if (const UMaterial* B = M.MaterialInterface ? M.MaterialInterface->GetMaterial() : nullptr; B && B != UMaterial::GetDefaultMaterial(MD_Surface))
				if (!B->bUsedWithSkeletalMesh || (D.Morphs.Num() && !B->bUsedWithMorphTargets))
					UE_LOG(LogDinoImport, Warning, TEXT("material %s lacks the usage flag skeletal mesh%s: it will show as the default material in the game"), *B->GetPathName(), D.Morphs.Num() ? TEXT(" / morph targets") : TEXT(""));

		for (int32 L = 0; L < Lods.Num(); ++L)
		{
			FSkeletalMeshLODInfo& Info = Mesh->AddLODInfo();
			Info.ScreenSize.Default = L == 0 ? 1.f : Lods[L].Screen; Info.LODHysteresis = 0.02f;
			Info.ReductionSettings.NumOfTrianglesPercentage = 1; Info.ReductionSettings.NumOfVertPercentage = 1; Info.ReductionSettings.MaxDeviationPercentage = 0;
			FSkeletalMeshBuildSettings& B = Info.BuildSettings;
			B.bRecomputeNormals = false; B.bRecomputeTangents = true; B.bUseMikkTSpace = true;
			B.bUseFullPrecisionUVs = Bool(*O, TEXT("full_precision_uv"), false);
			B.bUseHighPrecisionTangentBasis = Bool(*O, TEXT("high_precision_tangents"), true);
			B.bUseHighPrecisionSkinWeights = Bool(*O, TEXT("high_precision_weights"), false);
			B.BoneInfluenceLimit = (int32)Num(*O, TEXT("influences"), 12);
			Mesh->GetImportedModel()->LODModels.Add(new FSkeletalMeshLODModel);
			if (L > 0 && !Lods[L].File)
			{
				Info.ReductionSettings.TerminationCriterion = SMTC_NumOfTriangles; Info.ReductionSettings.NumOfTrianglesPercentage = Lods[L].Percent / 100.f;
				Info.ReductionSettings.BaseLOD = 0; Info.bHasBeenSimplified = true;
				continue;
			}
			FMeshDescription MD; TArray<int32> Used; int32 Skip = 0;
			(L == 0 ? D : *Lods[L].File).ToMeshDescription(MD, true, Used, Skip); Skipped += Skip;
			Mesh->CreateMeshDescription(L, MoveTemp(MD));
			USkeletalMesh::FCommitMeshDescriptionParams CP; CP.bForceUpdate = true;
			if (!Mesh->CommitMeshDescription(L, CP)) { Fail(TEXT("could not commit the mesh description")); return FString(); }
		}
		FBox3f Box(ForceInit); for (int32 i = 0; i < D.NumVerts(); ++i) Box += FDmeshFile::Pos(D.Arrays[TEXT("P")].F(i));
		Mesh->SetImportedBounds(FBoxSphereBounds(FBox(Box)));
		if (O->HasField(TEXT("bounds_extend"))) { const FVector E(Num(*O, TEXT("bounds_extend"), 0)); Mesh->SetPositiveBoundsExtension(E); Mesh->SetNegativeBoundsExtension(E); }

		// Skeleton: our own one follows the file exactly; a shared one only receives missing bones.
		if (bOwnSkeleton && !bNewSkel && !SameHierarchy(Skel->GetReferenceSkeleton(), Ref)) UE_LOG(LogDinoImport, Warning, TEXT("%s: the bones changed, animations and sockets made for the old ones may be wrong"), *SkelPath);
		const bool bBones = bOwnSkeleton ? Skel->RecreateBoneTree(Mesh) : Skel->MergeAllBonesToBoneTree(Mesh, false);
		if (!bBones) { Fail(TEXT("the skeleton ") + SkelPath + TEXT(" does not fit this mesh (different parents)")); return FString(); }
		Mesh->SetSkeleton(Skel);
	}
	FAssetCompilingManager::Get().FinishCompilationForObjects({ Mesh });
	if (!Skel->GetPreviewMesh()) Skel->SetPreviewMesh(Mesh);
	Finish(Skel, *O, bNewSkel, FString::Printf(TEXT("%d bones"), Skel->GetReferenceSkeleton().GetRawBoneNum()), T0);
	return Finish(Mesh, *O, bNew, FString::Printf(TEXT("%d verts, %d tris%s, %d bones, %d slots, %d morphs, %d LODs, nanite %d"), D.NumVerts(), D.NumTris(),
		Skipped ? *FString::Printf(TEXT(" (%d degenerate skipped)"), Skipped) : TEXT(""), D.Bones.Num(), D.Materials.Num(), Mesh->GetMorphTargets().Num(), Mesh->GetLODNum(), (int)NS.bEnabled), T0);
}

TArray<FString> UDinoEditorLibrary::ImportAnimations(const FString& File, const FString& SkeletonPath, const FString& FolderPath, const FString& OptionsJson)
{
	TArray<FString> Out;
	TSharedPtr<FJsonObject> O; if (!ParseOptions(OptionsJson, O)) return Out;
	static const TSet<FString> Known = { "root_motion","prefix","only","additive","save","loop","interpolation" };
	if (!CheckKeys(*O, Known)) return Out;
	FDmeshFile D; if (!D.Load(Resolve(File))) { Fail(D.Error); return Out; }
	if (!D.Anims.Num()) { Fail(TEXT("the file has no animations")); return Out; }
	USkeleton* Skel = Cast<USkeleton>(StaticLoadObject(UObject::StaticClass(), nullptr, *SkeletonPath, nullptr, LOAD_NoWarn | LOAD_Quiet));
	if (!Skel) if (USkeletalMesh* M = LoadObject<USkeletalMesh>(nullptr, *SkeletonPath, nullptr, LOAD_NoWarn | LOAD_Quiet)) Skel = M->GetSkeleton();
	if (!Skel) { Fail(TEXT("no skeleton ") + SkeletonPath); return Out; }
	for (const FDmeshBone& B : D.Bones) if (Skel->GetReferenceSkeleton().FindRawBoneIndex(B.Name) == INDEX_NONE) { Fail(FString::Printf(TEXT("the skeleton %s has no bone %s"), *SkeletonPath, *B.Name.ToString())); return Out; }
	TArray<FString> Only; O->TryGetStringArrayField(TEXT("only"), Only);

	for (const FDmeshAnim& A : D.Anims)
	{
		if (Only.Num() && !Only.Contains(A.Name)) continue;
		const double T0 = FPlatformTime::Seconds();
		bool bNew = false;
		UAnimSequence* S = FindOrCreate<UAnimSequence>(FolderPath / (Str(*O, TEXT("prefix"), TEXT("")) + A.Name), bNew);
		if (!S) return Out;
		if (!bNew) FAssetCompilingManager::Get().FinishCompilationForObjects({ S });
		S->SetSkeleton(Skel);
		S->bEnableRootMotion = Bool(*O, TEXT("root_motion"), false);
		S->bLoop = Bool(*O, TEXT("loop"), false);
		S->Interpolation = Str(*O, TEXT("interpolation"), TEXT("linear")) == TEXT("step") ? EAnimInterpolationType::Step : EAnimInterpolationType::Linear;
		if (Bool(*O, TEXT("additive"), false)) { S->AdditiveAnimType = AAT_LocalSpaceBase; S->RefPoseType = ABPT_RefPose; } else S->AdditiveAnimType = AAT_None;
		IAnimationDataController& C = S->GetController();
		C.OpenBracket(FText::FromString(TEXT("dmesh import")), false);
		C.InitializeModel();
		C.RemoveAllBoneTracks(false);
		const FFrameRate Rate = FMath::IsNearlyEqual(A.Fps, FMath::RoundToDouble(A.Fps), 1e-4) ? FFrameRate((int32)FMath::RoundToInt(A.Fps), 1) : FFrameRate((int32)FMath::RoundToInt(A.Fps * 1000), 1000);
		const int32 Keys = FMath::Max(2, A.Frames);
		C.SetFrameRate(Rate, false);
		C.SetNumberOfFrames(FFrameNumber(Keys - 1), false);
		const int32 NB = D.Bones.Num();
		for (int32 b = 0; b < NB; ++b)
		{
			TArray<FVector3f> P, Sc; TArray<FQuat4f> Q; P.Reserve(Keys); Q.Reserve(Keys); Sc.Reserve(Keys);
			for (int32 f = 0; f < Keys; ++f)
			{
				const int64 i = (int64)FMath::Min(f, A.Frames - 1) * NB + b;
				P.Add(FDmeshFile::Pos(reinterpret_cast<const float*>(A.Loc->Data) + i * 3));
				FQuat4f q = FDmeshFile::Rot(reinterpret_cast<const float*>(A.Quat->Data) + i * 4);
				if (Q.Num()) q.EnforceShortestArcWith(Q.Last());
				Q.Add(q);
				const float* s = A.Scale ? reinterpret_cast<const float*>(A.Scale->Data) + i * 3 : nullptr;
				Sc.Add(s ? FVector3f(s[0], s[1], s[2]) : FVector3f::OneVector);
			}
			C.AddBoneCurve(D.Bones[b].Name, false);
			C.SetBoneTrackKeys(D.Bones[b].Name, P, Q, Sc, false);
		}
		C.NotifyPopulated();
		C.CloseBracket(false);
		S->PostEditChange();
		FAssetCompilingManager::Get().FinishCompilationForObjects({ S });
		Out.Add(Finish(S, *O, bNew, FString::Printf(TEXT("%d keys at %.2f fps, %.2f s"), Keys, A.Fps, S->GetPlayLength()), T0));
	}
	if (!Out.Num()) Fail(TEXT("none of the animations in 'only' is in the file"));
	return Out;
}

// ---------------------------------------------------------------- physics asset

static FVector ReadVec(const FJsonObject& O, const TCHAR* K, const FVector& Def)
{
	const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	return O.TryGetArrayField(K, A) && A->Num() == 3 ? FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), (*A)[2]->AsNumber()) : Def;
}
static FQuat ReadQuat(const FJsonObject& O, const TCHAR* K)
{
	const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	if (!O.TryGetArrayField(K, A) || A->Num() != 4) return FQuat::Identity;
	const float q[4] = { (float)(*A)[0]->AsNumber(), (float)(*A)[1]->AsNumber(), (float)(*A)[2]->AsNumber(), (float)(*A)[3]->AsNumber() };
	return FQuat(FDmeshFile::Rot(q));
}

FString UDinoEditorLibrary::CreatePhysicsAsset(const FString& SkeletalMeshPath, const FString& JsonFile)
{
	const double T0 = FPlatformTime::Seconds();
	USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, *SkeletalMeshPath);
	if (!Mesh) { Fail(TEXT("no skeletal mesh ") + SkeletalMeshPath); return FString(); }
	FString Text; TSharedPtr<FJsonObject> J;
	if (JsonFile.TrimStart().StartsWith(TEXT("{"))) Text = JsonFile;
	else if (!FFileHelper::LoadFileToString(Text, *Resolve(JsonFile))) { Fail(TEXT("cannot read ") + JsonFile); return FString(); }
	if (!ParseOptions(Text, J)) return FString();
	static const TSet<FString> Known = { "bodies","constraints","no_collision","self_collision","units","path","save" };
	if (!CheckKeys(*J, Known)) return FString();
	const double U = Str(*J, TEXT("units"), TEXT("cm")) == TEXT("m") ? 100.0 : 1.0;

	const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
	TArray<FTransform> World; World.SetNum(Ref.GetRawBoneNum());
	for (int32 i = 0; i < World.Num(); ++i) { const int32 p = Ref.GetRawParentIndex(i); World[i] = p >= 0 ? Ref.GetRawRefBonePose()[i] * World[p] : Ref.GetRawRefBonePose()[i]; }

	bool bNew = false;
	const FString Path = Str(*J, TEXT("path"), *(FPackageName::ObjectPathToPackageName(Mesh->GetPathName()) + TEXT("_Physics")));
	UPhysicsAsset* PA = FindOrCreate<UPhysicsAsset>(Path, bNew); if (!PA) return FString();
	PA->Modify();
	PA->SkeletalBodySetups.Empty(); PA->ConstraintSetup.Empty(); PA->CollisionDisableTable.Empty(); PA->UpdateBodySetupIndexMap(); PA->UpdateBoundsBodiesArray();

	const bool bSelf = Bool(*J, TEXT("self_collision"), true);
	FPhysAssetCreateParams Params; Params.bDisableCollisionsByDefault = !bSelf;
	const TArray<TSharedPtr<FJsonValue>>* Bodies = nullptr;
	if (!J->TryGetArrayField(TEXT("bodies"), Bodies) || !Bodies->Num()) { Fail(TEXT("no bodies")); return FString(); }
	int32 NumShapes = 0;
	for (const auto& V : *Bodies)
	{
		const FJsonObject& B = *V->AsObject(); const FString Bone = Str(B, TEXT("bone"), TEXT(""));
		const int32 BI = Ref.FindRawBoneIndex(FName(*Bone));
		if (BI == INDEX_NONE) { Fail(TEXT("body on a missing bone: ") + Bone); return FString(); }
		USkeletalBodySetup* BS = PA->SkeletalBodySetups[FPhysicsAssetUtils::CreateNewBody(PA, FName(*Bone), Params)];
		BS->CollisionTraceFlag = CTF_UseSimpleAsComplex;
		if (B.HasField(TEXT("mass"))) BS->DefaultInstance.SetMassOverride(Num(B, TEXT("mass"), 1), true);
		BS->DefaultInstance.LinearDamping = Num(B, TEXT("linear_damping"), 0.05f);
		BS->DefaultInstance.AngularDamping = Num(B, TEXT("angular_damping"), 0.2f);
		BS->DefaultInstance.InertiaTensorScale = FVector(Num(B, TEXT("inertia_scale"), 1));
		const FString Mode = Str(B, TEXT("physics"), TEXT("default"));
		BS->PhysicsType = Mode == TEXT("kinematic") ? PhysType_Kinematic : Mode == TEXT("simulated") ? PhysType_Simulated : PhysType_Default;
		if (B.HasField(TEXT("phys_material"))) BS->PhysMaterial = LoadObject<UPhysicalMaterial>(nullptr, *Str(B, TEXT("phys_material"), TEXT("")));
		const FName Profile(*Str(B, TEXT("collision_profile"), TEXT("PhysicsActor")));
		BS->DefaultInstance.SetCollisionProfileName(Profile);

		TArray<TSharedPtr<FJsonValue>> Shapes; const TArray<TSharedPtr<FJsonValue>>* SA = nullptr;
		if (B.TryGetArrayField(TEXT("shapes"), SA)) Shapes = *SA; else Shapes.Add(V);
		for (const auto& SV : Shapes)
		{
			const FJsonObject& S = *SV->AsObject(); const FString Type = Str(S, TEXT("type"), TEXT("capsule")), Space = Str(S, TEXT("space"), TEXT("bone"));
			auto P3 = [&](const FVector& v) { return FVector(v.X, -v.Y, v.Z) * U; };
			FTransform X(ReadQuat(S, TEXT("quat")), P3(ReadVec(S, TEXT("center"), FVector::ZeroVector)));
			const bool bModel = Space == TEXT("model");
			double Len = Num(S, TEXT("length"), 0) * U;
			if (S.HasField(TEXT("from")) && S.HasField(TEXT("to")))
			{
				const FVector A = P3(ReadVec(S, TEXT("from"), FVector::ZeroVector)), C = P3(ReadVec(S, TEXT("to"), FVector::ZeroVector));
				Len = (C - A).Size(); X = FTransform(FQuat::FindBetweenVectors(FVector::UpVector, C - A), (A + C) * 0.5);
			}
			if (bModel) X = X.GetRelativeTransform(World[BI]);
			const float R = Num(S, TEXT("radius"), 0) * U;
			if (Type == TEXT("capsule")) { FKSphylElem E(R, Len); E.SetTransform(X); BS->AggGeom.SphylElems.Add(E); }
			else if (Type == TEXT("sphere")) { FKSphereElem E(R); E.Center = X.GetLocation(); BS->AggGeom.SphereElems.Add(E); }
			else if (Type == TEXT("box")) { const FVector Z = ReadVec(S, TEXT("size"), FVector::ZeroVector) * U; FKBoxElem E(Z.X, Z.Y, Z.Z); E.SetTransform(X); BS->AggGeom.BoxElems.Add(E); }
			else if (Type == TEXT("convex"))
			{
				FKConvexElem E;
				for (const auto& PV : S.GetArrayField(TEXT("points"))) { const auto& Q = PV->AsArray(); E.VertexData.Add(X.TransformPosition(P3(FVector(Q[0]->AsNumber(), Q[1]->AsNumber(), Q[2]->AsNumber())))); }
				E.UpdateElemBox(); BS->AggGeom.ConvexElems.Add(E);
			}
			else { Fail(TEXT("unknown shape type ") + Type); return FString(); }
			if ((Type == TEXT("capsule") || Type == TEXT("sphere")) && R <= 0) { Fail(TEXT("shape without radius on ") + Bone); return FString(); }
			++NumShapes;
		}
		BS->InvalidatePhysicsData(); BS->CreatePhysicsMeshes();
	}

	const TArray<TSharedPtr<FJsonValue>>* Cons = nullptr;
	if (J->TryGetArrayField(TEXT("constraints"), Cons)) for (const auto& V : *Cons)
	{
		const FJsonObject& C = *V->AsObject(); const FName Child(*Str(C, TEXT("child"), TEXT(""))), Parent(*Str(C, TEXT("parent"), TEXT("")));
		const int32 CB = PA->FindBodyIndex(Child), PB = PA->FindBodyIndex(Parent);
		if (CB == INDEX_NONE || PB == INDEX_NONE) { Fail(FString::Printf(TEXT("constraint %s - %s: both bones need a body"), *Child.ToString(), *Parent.ToString())); return FString(); }
		const int32 Idx = FPhysicsAssetUtils::CreateNewConstraint(PA, Child); UPhysicsConstraintTemplate* CS = PA->ConstraintSetup[Idx]; FConstraintInstance& I = CS->DefaultInstance;
		I.ConstraintBone1 = Child; I.ConstraintBone2 = Parent;
		// Frame on the child bone: X = twist axis, swing1 turns around its Z, swing2 around its Y. "axis_quat" turns the frame, "rest_quat" moves the middle of the range.
		const FTransform F1(ReadQuat(C, TEXT("axis_quat")), FVector::ZeroVector);
		const FTransform Rel = World[Ref.FindRawBoneIndex(Child)].GetRelativeTransform(World[Ref.FindRawBoneIndex(Parent)]);
		I.SetRefFrame(EConstraintFrame::Frame1, F1);
		I.SetRefFrame(EConstraintFrame::Frame2, F1 * FTransform(ReadQuat(C, TEXT("rest_quat"))) * Rel);
		I.SetLinearLimits(LCM_Locked, LCM_Locked, LCM_Locked, 0);
		auto Motion = [](float Deg) { return Deg <= 0 ? ACM_Locked : Deg >= 179 ? ACM_Free : ACM_Limited; };
		const float S1 = Num(C, TEXT("swing1"), 25), S2 = Num(C, TEXT("swing2"), 25), Tw = Num(C, TEXT("twist"), 15);
		I.SetAngularSwing1Limit(Motion(S1), S1); I.SetAngularSwing2Limit(Motion(S2), S2); I.SetAngularTwistLimit(Motion(Tw), Tw);
		const bool bSoft = Bool(C, TEXT("soft"), true); const float St = Num(C, TEXT("stiffness"), 50), Da = Num(C, TEXT("damping"), 5);
		I.SetSoftSwingLimitParams(bSoft, St, Da, 0, 1); I.SetSoftTwistLimitParams(bSoft, St, Da, 0, 1);
		I.SetDisableCollision(true);
		I.ProfileInstance.bEnableProjection = Bool(C, TEXT("projection"), true);
		CS->SetDefaultProfile(I);
		PA->DisableCollision(CB, PB);
	}
	const TArray<TSharedPtr<FJsonValue>>* NC = nullptr;
	if (J->TryGetArrayField(TEXT("no_collision"), NC)) for (const auto& V : *NC)
	{
		const auto& P = V->AsArray(); const int32 A = PA->FindBodyIndex(FName(*P[0]->AsString())), B = PA->FindBodyIndex(FName(*P[1]->AsString()));
		if (A == INDEX_NONE || B == INDEX_NONE) { Fail(TEXT("no_collision names a bone without a body: ") + P[0]->AsString() + TEXT(", ") + P[1]->AsString()); return FString(); }
		PA->DisableCollision(A, B);
	}
	PA->UpdateBodySetupIndexMap(); PA->UpdateBoundsBodiesArray();
	PA->SetPreviewMesh(Mesh);
	if (Mesh->GetPhysicsAsset() != PA) { Mesh->SetPhysicsAsset(PA); Mesh->MarkPackageDirty(); }
	PA->RefreshPhysicsAssetChange();
	const FString R = Finish(PA, *J, bNew, FString::Printf(TEXT("%d bodies, %d shapes, %d constraints"), PA->SkeletalBodySetups.Num(), NumShapes, PA->ConstraintSetup.Num()), T0);
	Finish(Mesh, *J, false, TEXT("physics asset assigned"), T0);
	return R;
}
