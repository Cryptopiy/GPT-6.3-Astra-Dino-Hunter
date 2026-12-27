// Manifest entry "skeletal": skinned animals from .dmesh files. Everything is described in Docs/CREATURE_IMPORT.md.
#include "DinoImportCommandlet.h"
#include "DinoTypes.h"
#include "DinoHitMesh.h"
#include "Animation/Skeleton.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "BoneWeights.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkinnedAssetCommon.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "PhysicsAssetUtils.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "PhysicsEngine/PhysicsConstraintTemplate.h"
#include "PhysicsEngine/SkeletalBodySetup.h"
#include "Rendering/NaniteResources.h"
#include "Rendering/SkeletalMeshLODModel.h"
#include "Rendering/SkeletalMeshModel.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "SkeletalMeshAttributes.h"
#include "SkinnedAssetCompiler.h"

namespace DinoImport
{
	void Fail(const FString& Text);

	namespace
	{
		struct FBoneIn { FName Name; int32 Parent = INDEX_NONE; FTransform Comp; };

		struct FLod
		{
			FDinoMeshFile F;
			const float *Pos = nullptr, *Nrm = nullptr, *W = nullptr;
			const uint32* Tri = nullptr;
			const uint16 *Mat = nullptr, *Idx = nullptr;
			const float* Uv[4] = {};
			int32 NumUv = 0, V = 0, T = 0, Inf = 0;

			bool Load(const FString& File)
			{
				if (!F.Load(File)) { Fail(FString::Printf(TEXT("cannot read mesh %s"), *File)); return false; }
				int64 NP = 0, NN = 0, NT = 0, NM = 0, NI = 0, NW = 0;
				Pos = F.Get<float>(TEXT("pos"), NP);
				Nrm = F.Get<float>(TEXT("nrm"), NN);
				Tri = F.Get<uint32>(TEXT("tri"), NT);
				Mat = F.Get<uint16>(TEXT("mat"), NM);
				Idx = F.Get<uint16>(TEXT("bone_idx"), NI);
				W = F.Get<float>(TEXT("bone_w"), NW);
				V = (int32)(NP / 3);
				T = (int32)(NT / 3);
				for (; NumUv < 4; ++NumUv)
				{
					int64 N = 0;
					Uv[NumUv] = F.Get<float>(*FString::Printf(TEXT("uv%d"), NumUv), N);
					if (!Uv[NumUv]) break;
				}
				if (!V || !T || !Idx || !W || NI != NW || NI % V || NN != NP) { Fail(FString::Printf(TEXT("%s: needs pos, nrm, tri, bone_idx and bone_w"), *File)); return false; }
				Inf = (int32)(NI / V);
				return true;
			}
			FVector3f P(int32 i) const { return FVector3f(Pos[i * 3], Pos[i * 3 + 1], Pos[i * 3 + 2]); }
		};

		bool ReadBones(const FDinoMeshFile& F, TArray<FBoneIn>& Out)
		{
			const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
			if (!F.Header->TryGetArrayField(TEXT("bones"), A) || !A->Num()) { Fail(TEXT("no bones in the mesh header")); return false; }
			for (const auto& V : *A)
			{
				const TSharedPtr<FJsonObject> O = V->AsObject();
				const auto P = O->GetArrayField(TEXT("pos")), Q = O->GetArrayField(TEXT("quat"));
				FBoneIn B;
				B.Name = FName(*O->GetStringField(TEXT("name")));
				FString ParentName;
				double ParentNum = -1;
				const TSharedPtr<FJsonValue> PV = O->TryGetField(TEXT("parent"));
				if (PV && PV->Type == EJson::Number) B.Parent = (int32)PV->AsNumber();
				else if (PV && PV->Type == EJson::String && !PV->AsString().IsEmpty())
				{
					const FName PN(*PV->AsString());
					B.Parent = Out.IndexOfByPredicate([&](const FBoneIn& X) { return X.Name == PN; });
					if (B.Parent == INDEX_NONE) { Fail(FString::Printf(TEXT("bone %s: parent %s must come first"), *B.Name.ToString(), *PN.ToString())); return false; }
				}
				if (B.Parent >= Out.Num() || (Out.Num() && B.Parent < 0)) { Fail(FString::Printf(TEXT("bone %s has a wrong parent"), *B.Name.ToString())); return false; }
				B.Comp = FTransform(FQuat(Q[0]->AsNumber(), Q[1]->AsNumber(), Q[2]->AsNumber(), Q[3]->AsNumber()).GetNormalized(), FVector(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber()));
				Out.Add(B);
			}
			if (Out.Num() >= 200) { Fail(FString::Printf(TEXT("%d bones, the limit is 199"), Out.Num())); return false; }
			return true;
		}

		FMeshDescription MakeDesc(const FLod& L, const FReferenceSkeleton& Ref, const TArray<FName>& Slots, int32& OutBad)
		{
			FMeshDescription D;
			FSkeletalMeshAttributes A(D);
			A.Register();
			A.GetVertexInstanceUVs().SetNumChannels(FMath::Max(1, L.NumUv));
			auto Pos = A.GetVertexPositions();
			auto Nrm = A.GetVertexInstanceNormals();
			auto UVs = A.GetVertexInstanceUVs();
			auto Slot = A.GetPolygonGroupMaterialSlotNames();
			FSkinWeightsVertexAttributesRef Skin = A.GetVertexSkinWeights();
			A.ReserveNewBones(Ref.GetRawBoneNum());
			for (int32 b = 0; b < Ref.GetRawBoneNum(); ++b)
			{
				const FBoneID Id = A.CreateBone();
				A.GetBoneNames().Set(Id, Ref.GetRawRefBoneInfo()[b].Name);
				A.GetBoneParentIndices().Set(Id, Ref.GetRawRefBoneInfo()[b].ParentIndex);
				A.GetBonePoses().Set(Id, Ref.GetRawRefBonePose()[b]);
			}
			for (FName S : Slots) Slot.Set(D.CreatePolygonGroup(), S);
			TArray<int32> ToVertex;
			ToVertex.SetNumUninitialized(L.V);
			TMap<FIntVector, int32> Weld;
			Weld.Reserve(L.V);
			D.ReserveNewVertices(L.V);
			UE::AnimationCore::FBoneWeightsSettings WS;
			WS.SetMaxWeightCount(FMath::Min(L.Inf, 8));
			for (int32 i = 0; i < L.V; ++i)
			{
				const FVector3f P = L.P(i);
				FIntVector Key;
				FMemory::Memcpy(&Key, &P, sizeof(Key));
				if (const int32* Old = Weld.Find(Key)) { ToVertex[i] = *Old; continue; }
				const FVertexID Id = D.CreateVertex();
				Pos.Set(Id, P);
				Skin.Set(Id, UE::AnimationCore::FBoneWeights::Create(L.Idx + (int64)i * L.Inf, L.W + (int64)i * L.Inf, L.Inf, WS));
				ToVertex[i] = Id.GetValue();
				Weld.Add(Key, Id.GetValue());
			}
			// One instance per file vertex: seams in UV and normals stay exactly as the generator made them.
			D.ReserveNewVertexInstances(L.V);
			for (int32 i = 0; i < L.V; ++i)
			{
				const FVertexInstanceID C = D.CreateVertexInstance(FVertexID(ToVertex[i]));
				Nrm.Set(C, FVector3f(L.Nrm[i * 3], L.Nrm[i * 3 + 1], L.Nrm[i * 3 + 2]));
				for (int32 u = 0; u < L.NumUv; ++u) UVs.Set(C, u, FVector2f(L.Uv[u][i * 2], L.Uv[u][i * 2 + 1]));
			}
			D.ReserveNewTriangles(L.T);
			for (int32 t = 0; t < L.T; ++t)
			{
				const uint32 a = L.Tri[t * 3], b = L.Tri[t * 3 + 1], c = L.Tri[t * 3 + 2];
				if (a >= (uint32)L.V || b >= (uint32)L.V || c >= (uint32)L.V || ToVertex[a] == ToVertex[b] || ToVertex[b] == ToVertex[c] || ToVertex[a] == ToVertex[c]) { ++OutBad; continue; }
				int32 G = L.Mat ? L.Mat[t] : 0;
				if (L.F.Slots.IsValidIndex(G)) G = Slots.IndexOfByKey(L.F.Slots[G]);
				if (G == INDEX_NONE) continue;       // a slot listed under "drop"
				D.CreateTriangle(FPolygonGroupID(FMath::Clamp(G, 0, Slots.Num() - 1)), { FVertexInstanceID(a), FVertexInstanceID(b), FVertexInstanceID(c) });
			}
			return D;
		}

		template <class T> T* Fresh(const FString& Path)
		{
			// Rebuilding inside an old skinned asset leaves stale LOD data behind, so the old object steps aside.
			const FString Name = FPackageName::GetShortName(Path);
			if (FPackageName::DoesPackageExist(Path))
			{
				if (UObject* Old = StaticLoadObject(UObject::StaticClass(), nullptr, *(Path + TEXT(".") + Name), nullptr, LOAD_NoWarn | LOAD_Quiet))
				{
					Old->ClearFlags(RF_Public | RF_Standalone);
					Old->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional | REN_DoNotDirty);
				}
			}
			UPackage* P = CreatePackage(*Path);
			P->FullyLoad();
			T* O = NewObject<T>(P, *Name, RF_Public | RF_Standalone);
			FAssetRegistryModule::AssetCreated(O);
			return O;
		}

		// ---------------------------------------------------------------- physics

		struct FBodyDef { FName Bone, Parent; double Share = 1.0; double Twist = 15, Swing1 = 15, Swing2 = 15; double BendMin = 0, BendMax = 0; bool bHinge = false; double Fat = 1.0; };

		/** Default ragdoll of an animal with our bone names. Share is the relative mass; hinges bend around the bone's Y axis: for a leg bone
		 * (X down, Z forward) a positive angle swings the lower part backward. */
		void DefaultBodies(const TArray<FBoneIn>& Bones, TArray<FBodyDef>& Out)
		{
			auto Has = [&](const FString& N) { return Bones.ContainsByPredicate([&](const FBoneIn& B) { return B.Name == FName(*N); }); };
			auto Count = [&](const TCHAR* Pre) { int32 n = 0; while (Has(FString::Printf(TEXT("%s_%02d"), Pre, n + 1))) ++n; return n; };
			auto Add = [&](const FString& B, const FString& P, double Share, double Tw, double S1, double S2) -> FBodyDef*
			{
				if (!Has(B)) return nullptr;
				FBodyDef D;
				D.Bone = FName(*B); D.Parent = P.IsEmpty() ? NAME_None : FName(*P); D.Share = Share; D.Twist = Tw; D.Swing1 = S1; D.Swing2 = S2;
				return &Out.Add_GetRef(D);
			};
			Add(TEXT("pelvis"), TEXT(""), 0.20, 0, 0, 0);
			FString Prev = TEXT("pelvis");
			const int32 NS = Count(TEXT("spine")), NN = Count(TEXT("neck")), NT = Count(TEXT("tail"));
			const int32 SB = FMath::Min(NS, 3);
			for (int32 i = 0; i < SB; ++i)
			{
				const FString N = FString::Printf(TEXT("spine_%02d"), SB == NS ? i + 1 : 1 + FMath::RoundToInt((double)i * (NS - 1) / FMath::Max(1, SB - 1)));
				Add(N, Prev, 0.34 / SB, 5, 7, 7);
				Prev = N;
			}
			const FString Chest = Prev;
			const int32 NB = FMath::Min(NN, 4);
			for (int32 i = 0; i < NB; ++i)
			{
				const FString N = FString::Printf(TEXT("neck_%02d"), NB == NN ? i + 1 : 1 + FMath::RoundToInt((double)i * (NN - 1) / FMath::Max(1, NB - 1)));
				Add(N, Prev, 0.05 / NB, 14, 24, 24);
				Prev = N;
			}
			Add(TEXT("head"), Prev, 0.05, 20, 30, 30);
			if (FBodyDef* J = Add(TEXT("jaw"), TEXT("head"), 0.008, 3, 4, 14)) { J->bHinge = true; J->BendMin = -2; J->BendMax = 22; }
			Prev = TEXT("pelvis");
			const int32 TB = FMath::Min(NT, 7);
			for (int32 i = 0; i < TB; ++i)
			{
				const FString N = FString::Printf(TEXT("tail_%02d"), TB == NT ? i + 1 : 1 + FMath::RoundToInt((double)i * (NT - 1) / FMath::Max(1, TB - 1)));
				Add(N, Prev, 0.10 * FMath::Pow(0.6, i) / 2.2, 8, 16, 16);
				Prev = N;
			}
			for (const TCHAR* S : { TEXT("_l"), TEXT("_r") })
			{
				Add(FString(TEXT("thigh")) + S, TEXT("pelvis"), 0.05, 12, 14, 38);
				if (FBodyDef* D = Add(FString(TEXT("shin")) + S, FString(TEXT("thigh")) + S, 0.022, 4, 5, 45)) { D->bHinge = true; D->BendMin = -25; D->BendMax = 75; }
				if (FBodyDef* D = Add(FString(TEXT("meta")) + S, FString(TEXT("shin")) + S, 0.010, 4, 6, 40)) { D->bHinge = true; D->BendMin = -55; D->BendMax = 30; }
				if (FBodyDef* D = Add(FString(TEXT("foot")) + S, FString(TEXT("meta")) + S, 0.007, 4, 6, 40)) { D->bHinge = true; D->BendMin = -35; D->BendMax = 60; }
				Add(FString(TEXT("humerus")) + S, Chest, 0.028, 14, 18, 40);
				if (FBodyDef* D = Add(FString(TEXT("forearm")) + S, FString(TEXT("humerus")) + S, 0.014, 5, 5, 45)) { D->bHinge = true; D->BendMin = -80; D->BendMax = 20; }
				if (FBodyDef* D = Add(FString(TEXT("hand")) + S, FString(TEXT("forearm")) + S, 0.008, 5, 8, 35)) { D->bHinge = true; D->BendMin = -25; D->BendMax = 65; }
			}
		}

		bool BuildPhysics(const FString& Path, USkeletalMesh* M, const FLod& L, const TArray<FBoneIn>& Bones, const TSharedPtr<FJsonObject>& J)
		{
			TArray<FBodyDef> Defs;
			DefaultBodies(Bones, Defs);
			double Mass = 1000.0;
			J->TryGetNumberField(TEXT("mass"), Mass);
			const TSharedPtr<FJsonObject>* Over = nullptr;
			J->TryGetObjectField(TEXT("physics"), Over);
			TMap<FName, TSharedPtr<FJsonObject>> Shapes;
			if (Over)
			{
				for (const auto& KV : (*Over)->Values)
				{
					const FName N(*FString(KV.Key));
					const TSharedPtr<FJsonObject> O = KV.Value->AsObject();
					FBodyDef* D = Defs.FindByPredicate([&](const FBodyDef& X) { return X.Bone == N; });
					bool bOff = false;
					if (O->TryGetBoolField(TEXT("off"), bOff) && bOff) { Defs.RemoveAll([&](const FBodyDef& X) { return X.Bone == N; }); continue; }
					if (!D) { D = &Defs.AddDefaulted_GetRef(); D->Bone = N; }
					FString P;
					if (O->TryGetStringField(TEXT("parent"), P)) D->Parent = FName(*P);
					O->TryGetNumberField(TEXT("share"), D->Share);
					O->TryGetNumberField(TEXT("twist"), D->Twist);
					O->TryGetNumberField(TEXT("swing1"), D->Swing1);
					O->TryGetNumberField(TEXT("swing2"), D->Swing2);
					O->TryGetNumberField(TEXT("fat"), D->Fat);
					if (O->TryGetNumberField(TEXT("bend_min"), D->BendMin)) D->bHinge = true;
					if (O->TryGetNumberField(TEXT("bend_max"), D->BendMax)) D->bHinge = true;
					if (O->HasField(TEXT("a"))) Shapes.Add(N, O);
				}
			}
			auto BoneOf = [&](FName N) { return Bones.IndexOfByPredicate([&](const FBoneIn& X) { return X.Name == N; }); };
			// Every bone belongs to the nearest ancestor with a body: its vertices shape that body.
			TArray<int32> Owner;
			Owner.Init(INDEX_NONE, Bones.Num());
			for (int32 b = 0; b < Bones.Num(); ++b)
			{
				const int32 d = Defs.IndexOfByPredicate([&](const FBodyDef& X) { return X.Bone == Bones[b].Name; });
				Owner[b] = d != INDEX_NONE ? d : Bones[b].Parent != INDEX_NONE ? Owner[Bones[b].Parent] : INDEX_NONE;
			}
			TArray<TArray<FVector>> Pts;
			Pts.SetNum(Defs.Num());
			// A feather fan can be longer than the radius of the rib cage.
			// It folds under weight. Fit the rigid bodies to the tissue beneath.
			TBitArray<> Tissue;
			const int32 Plumes = L.F.Slots.IndexOfByKey(FName(TEXT("feathers")));
			const int32 Coverts = L.F.Slots.IndexOfByKey(FName(TEXT("coverts")));
			if (L.Mat && (Plumes >= 0 || Coverts >= 0))
			{
				Tissue.Init(false,L.V);
				for (int32 t = 0; t < L.T; ++t)
				{
					if (L.Mat[t] == Plumes || L.Mat[t] == Coverts) continue;
					for (int32 k = 0; k < 3; ++k)
					{
						const uint32 v = L.Tri[t * 3 + k];
						if (v < (uint32)L.V) Tissue[v] = true;
					}
				}
			}
			for (int32 i = 0; i < L.V; ++i)
			{
				if (Tissue.Num() && !Tissue[i]) continue;
				int32 Best = 0;
				for (int32 k = 1; k < L.Inf; ++k) if (L.W[(int64)i * L.Inf + k] > L.W[(int64)i * L.Inf + Best]) Best = k;
				const int32 b = L.Idx[(int64)i * L.Inf + Best];
				if (Owner.IsValidIndex(b) && Owner[b] != INDEX_NONE) Pts[Owner[b]].Add(Bones[BoneOf(Defs[Owner[b]].Bone)].Comp.InverseTransformPosition(FVector(L.P(i))));
			}

			UPhysicsAsset* PA = Fresh<UPhysicsAsset>(Path);
			PA->SetPreviewMesh(M);
			FPhysAssetCreateParams CP;
			double Sum = 0;
			for (const FBodyDef& D : Defs) Sum += D.Share;
			int32 NumBodies = 0;
			for (int32 d = 0; d < Defs.Num(); ++d)
			{
				const FBodyDef& D = Defs[d];
				const int32 Bi = FPhysicsAssetUtils::CreateNewBody(PA, D.Bone, CP);
				USkeletalBodySetup* S = PA->SkeletalBodySetups[Bi];
				S->AggGeom.EmptyElements();
				FKSphylElem C;
				TArray<FVector>& P = Pts[d];
				if (const TSharedPtr<FJsonObject>* O = Shapes.Find(D.Bone))
				{
					const auto A = (*O)->GetArrayField(TEXT("a")), B = (*O)->GetArrayField(TEXT("b"));      // component space of the reference pose
					const FTransform& X = Bones[BoneOf(D.Bone)].Comp;
					const FVector Pa = X.InverseTransformPosition(FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()));
					const FVector Pb = X.InverseTransformPosition(FVector(B[0]->AsNumber(), B[1]->AsNumber(), B[2]->AsNumber()));
					C.Center = (Pa + Pb) * 0.5;
					C.Rotation = FRotationMatrix::MakeFromZ((Pb - Pa).GetSafeNormal(UE_SMALL_NUMBER, FVector::XAxisVector)).Rotator();
					C.Length = (float)FVector::Dist(Pa, Pb);
					C.Radius = (float)(*O)->GetNumberField(TEXT("r"));
				}
				else if (P.Num() >= 8)
				{
					// Capsule along the longest principal direction; robust percentiles, so that horns and spikes do not inflate it.
					FVector Mean = FVector::ZeroVector;
					for (const FVector& X : P) Mean += X;
					Mean /= P.Num();
					double Cv[6] = {};
					for (const FVector& X0 : P) { const FVector X = X0 - Mean; Cv[0] += X.X * X.X; Cv[1] += X.X * X.Y; Cv[2] += X.X * X.Z; Cv[3] += X.Y * X.Y; Cv[4] += X.Y * X.Z; Cv[5] += X.Z * X.Z; }
					FVector Ax = FVector(1, 0.05, 0.03).GetSafeNormal();
					for (int32 it = 0; it < 60; ++it) Ax = FVector(Cv[0] * Ax.X + Cv[1] * Ax.Y + Cv[2] * Ax.Z, Cv[1] * Ax.X + Cv[3] * Ax.Y + Cv[4] * Ax.Z, Cv[2] * Ax.X + Cv[4] * Ax.Y + Cv[5] * Ax.Z).GetSafeNormal(UE_SMALL_NUMBER, FVector::XAxisVector);
					TArray<double> Al, Rd;
					for (const FVector& X : P) Al.Add(FVector::DotProduct(X - Mean, Ax));
					Al.Sort();
					const double Lo = Al[Al.Num() * 2 / 100], Hi = Al[FMath::Min(Al.Num() - 1, Al.Num() * 98 / 100)];
					FVector Mid = Mean;
					FVector Side = FVector::ZeroVector;
					// Centre of the cross-section box instead of the vertex mean: detail density must not move the capsule.
					const FVector U = (FMath::Abs(Ax.Z) < 0.9 ? FVector::CrossProduct(Ax, FVector::ZAxisVector) : FVector::CrossProduct(Ax, FVector::XAxisVector)).GetSafeNormal(), W = FVector::CrossProduct(Ax, U);
					double U0 = 1e9, U1 = -1e9, W0 = 1e9, W1 = -1e9;
					for (const FVector& X : P) { const double a = FVector::DotProduct(X - Mean, U), b = FVector::DotProduct(X - Mean, W); U0 = FMath::Min(U0, a); U1 = FMath::Max(U1, a); W0 = FMath::Min(W0, b); W1 = FMath::Max(W1, b); }
					Mid += U * ((U0 + U1) * 0.5) + W * ((W0 + W1) * 0.5);
					for (const FVector& X : P) { const FVector R = X - Mid; Rd.Add((R - Ax * FVector::DotProduct(R, Ax)).Size()); }
					Rd.Sort();
					const double R = FMath::Clamp(Rd[Rd.Num() * 60 / 100] * 0.98 * D.Fat, 1.0, 200.0);
					C.Center = Mid + Ax * ((Lo + Hi) * 0.5);
					C.Rotation = FRotationMatrix::MakeFromZ(Ax).Rotator();
					C.Radius = (float)R;
					C.Length = (float)FMath::Max(0.0, Hi - Lo - 2 * R);
				}
				else { C.Radius = 5.f; C.Length = 0.f; UE_LOG(LogDino, Warning, TEXT("%s: body %s has almost no vertices"), *Path, *D.Bone.ToString()); }
				S->AggGeom.SphylElems.Add(C);
				S->DefaultInstance.SetMassOverride((float)(Mass * D.Share / Sum), true);
				S->DefaultInstance.LinearDamping = 0.05f;
				S->DefaultInstance.AngularDamping = 0.8f;
				S->PhysicsType = PhysType_Default;
				S->InvalidatePhysicsData();
				S->CreatePhysicsMeshes();
				++NumBodies;
			}
			for (const FBodyDef& D : Defs)
			{
				if (D.Parent.IsNone() || PA->FindBodyIndex(D.Parent) == INDEX_NONE) continue;
				const int32 Ci = FPhysicsAssetUtils::CreateNewConstraint(PA, D.Bone);
				UPhysicsConstraintTemplate* T = PA->ConstraintSetup[Ci];
				FConstraintInstance& I = T->DefaultInstance;
				I.JointName = D.Bone;
				I.ConstraintBone1 = D.Bone;
				I.ConstraintBone2 = D.Parent;
				I.SnapTransformsToDefault(EConstraintTransformComponentFlags::All, PA);
				double S2 = D.Swing2;
				if (D.bHinge)
				{
					// Limits are symmetric around the reference pose: turn the parent frame to the middle of the range.
					S2 = (D.BendMax - D.BendMin) * 0.5;
					const FTransform F2 = I.GetRefFrame(EConstraintFrame::Frame2);
					const FQuat Mid = F2.GetRotation() * FQuat(FVector::YAxisVector, FMath::DegreesToRadians((D.BendMax + D.BendMin) * 0.5));
					I.SetRefOrientation(EConstraintFrame::Frame2, Mid.GetAxisX(), Mid.GetAxisY());
				}
				I.SetAngularTwistLimit(EAngularConstraintMotion::ACM_Limited, (float)D.Twist);
				I.SetAngularSwing1Limit(EAngularConstraintMotion::ACM_Limited, (float)D.Swing1);
				I.SetAngularSwing2Limit(EAngularConstraintMotion::ACM_Limited, (float)S2);
				I.SetAngularDriveMode(EAngularDriveMode::SLERP);
				T->SetDefaultProfile(I);
				PA->DisableCollision(PA->FindBodyIndex(D.Bone), PA->FindBodyIndex(D.Parent));
			}
			PA->UpdateBodySetupIndexMap();
			auto On = [&](const TCHAR* A, const TCHAR* B)
			{
				const int32 a = PA->FindBodyIndex(A), b = PA->FindBodyIndex(B);
				if (a != INDEX_NONE && b != INDEX_NONE) PA->EnableCollision(a, b);
			};
			On(TEXT("thigh_l"), TEXT("thigh_r")); On(TEXT("shin_l"), TEXT("shin_r")); On(TEXT("meta_l"), TEXT("meta_r")); On(TEXT("shin_l"), TEXT("meta_r")); On(TEXT("shin_r"), TEXT("meta_l"));
			On(TEXT("foot_l"), TEXT("foot_r")); On(TEXT("forearm_l"), TEXT("forearm_r")); On(TEXT("hand_l"), TEXT("hand_r"));
			On(TEXT("head"), TEXT("forearm_l")); On(TEXT("head"), TEXT("forearm_r")); On(TEXT("head"), TEXT("hand_l")); On(TEXT("head"), TEXT("hand_r"));
			PA->UpdateBoundsBodiesArray();
			M->SetPhysicsAsset(PA);
			UE_LOG(LogDino, Display, TEXT("%s: %d bodies, %d joints, %.0f kg"), *Path, NumBodies, PA->ConstraintSetup.Num(), Mass);
			return Save(PA);
		}

		bool BuildHitMesh(const FString& Path, const FLod& L, const TArray<FBoneIn>& Bones)
		{
			bool bNew;
			UDinoHitMesh* H = Cast<UDinoHitMesh>(OpenAsset(UDinoHitMesh::StaticClass(), Path, bNew));
			if (!H) return false;
			H->Pos.SetNum(L.V); H->Uv.SetNum(L.V); H->BoneIdx.Init(0, L.V * 4); H->BoneW.Init(0, L.V * 4);
			H->Tri.SetNum(L.T * 3); H->TriSlot.SetNum(L.T);
			for (int32 i = 0; i < L.V; ++i)
			{
				H->Pos[i] = L.P(i);
				H->Uv[i] = L.NumUv ? FVector2f(L.Uv[0][i * 2], L.Uv[0][i * 2 + 1]) : FVector2f::ZeroVector;
				TArray<TPair<float, uint16>, TInlineAllocator<8>> S;
				for (int32 k = 0; k < L.Inf; ++k) S.Add({ L.W[(int64)i * L.Inf + k], L.Idx[(int64)i * L.Inf + k] });
				S.Sort([](const auto& A, const auto& B) { return A.Key > B.Key; });
				float Sum = 0;
				for (int32 k = 0; k < FMath::Min(4, S.Num()); ++k) Sum += S[k].Key;
				int32 Left = 255;
				for (int32 k = FMath::Min(4, S.Num()) - 1; k >= 0; --k)
				{
					const int32 W = k == 0 ? Left : FMath::RoundToInt32(255.f * S[k].Key / FMath::Max(Sum, 1e-6f));
					H->BoneIdx[i * 4 + k] = S[k].Value;
					H->BoneW[i * 4 + k] = (uint8)FMath::Clamp(W, 0, Left);
					Left -= H->BoneW[i * 4 + k];
				}
			}
			for (int32 t = 0; t < L.T; ++t)
			{
				for (int32 k = 0; k < 3; ++k) H->Tri[t * 3 + k] = L.Tri[t * 3 + k];
				H->TriSlot[t] = L.Mat ? (uint8)L.Mat[t] : 0;
			}
			H->Slots = L.F.Slots;
			// The hit mesh of the generator tells horn, frill and hoof apart by a number in uv1.
			if (L.F.Slots.Num() <= 1 && L.NumUv > 1)
			{
				H->Slots = { TEXT("skin"), TEXT("frill"), TEXT("head"), TEXT("horn"), TEXT("beak"), TEXT("hoof"), TEXT("eye"), TEXT("mouth") };
				for (int32 t = 0; t < L.T; ++t) H->TriSlot[t] = (uint8)FMath::Clamp(FMath::RoundToInt32(L.Uv[1][L.Tri[t * 3] * 2]), 0, 7);
			}
			H->Bones.Reset();
			for (const FBoneIn& B : Bones) H->Bones.Add(B.Name);
			UE_LOG(LogDino, Display, TEXT("%s: %d triangles"), *Path, L.T);
			return Save(H);
		}
	}

	UObject* BuildSkeletalMesh(const TSharedPtr<FJsonObject>& J)
	{
		const FString Path = J->GetStringField(TEXT("path"));
		TArray<TUniquePtr<FLod>> Lods;
		TArray<FString> Files = { J->GetStringField(TEXT("src")) };
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (J->TryGetArrayField(TEXT("lods"), A)) for (const auto& V : *A) Files.Add(V->AsString());
		for (const FString& F : Files) if (!Lods.Add_GetRef(MakeUnique<FLod>())->Load(Abs(F))) return nullptr;

		TArray<FBoneIn> Bones;
		if (!ReadBones(Lods[0]->F, Bones)) return nullptr;
		for (const auto& L : Lods)
		{
			for (int64 i = 0; i < (int64)L->V * L->Inf; ++i) if (L->Idx[i] >= Bones.Num()) { Fail(FString::Printf(TEXT("%s: bone index %d out of range"), *Path, L->Idx[i])); return nullptr; }
		}
		FReferenceSkeleton Ref;
		{
			FReferenceSkeletonModifier Mod(Ref, nullptr);
			for (const FBoneIn& B : Bones)
			{
				FTransform Loc = B.Parent == INDEX_NONE ? B.Comp : B.Comp.GetRelativeTransform(Bones[B.Parent].Comp);
				Loc.NormalizeRotation();
				Mod.Add(FMeshBoneInfo(B.Name, B.Name.ToString(), B.Parent), Loc);
			}
		}
		TArray<FName> Slots = Lods[0]->F.Slots;
		if (J->TryGetArrayField(TEXT("drop"), A)) for (const auto& V : *A) Slots.Remove(FName(*V->AsString()));
		TArray<FSkeletalMaterial> Mats;
		const TSharedPtr<FJsonObject>* MatMap = nullptr;
		J->TryGetObjectField(TEXT("materials"), MatMap);
		for (FName S : Slots)
		{
			FString MPath;
			UMaterialInterface* M = MatMap && ((*MatMap)->TryGetStringField(S.ToString(), MPath) || (*MatMap)->TryGetStringField(TEXT("*"), MPath)) ? Material(MPath) : nullptr;
			FSkeletalMaterial X(M, S, S);
			X.UVChannelData = FMeshUVChannelInfo(1.f);
			Mats.Add(X);
		}

		USkeleton* Skel = Fresh<USkeleton>(Path + TEXT("_Skeleton"));
		USkeletalMesh* M = Fresh<USkeletalMesh>(Path);
		int32 Bad = 0;
		{
			FScopedSkeletalMeshPostEditChange Scope(M);
			M->PreEditChange(nullptr);
			M->SetRefSkeleton(Ref);
			M->CalculateInvRefMatrices();
			M->SetMaterials(Mats);
			FMeshNaniteSettings N;
			N.bEnabled = true;
			const TSharedPtr<FJsonObject>* NJ = nullptr;
			if (J->TryGetObjectField(TEXT("nanite"), NJ))
			{
				for (const auto& KV : (*NJ)->Values)
				{
					FProperty* P = FMeshNaniteSettings::StaticStruct()->FindPropertyByName(FName(*FString(KV.Key)));
					const FString Text = KV.Value->Type == EJson::Boolean ? (KV.Value->AsBool() ? TEXT("True") : TEXT("False")) : KV.Value->Type == EJson::Number ? FString::SanitizeFloat(KV.Value->AsNumber()) : KV.Value->AsString();
					if (!P || !P->ImportText_InContainer(*Text, &N, M, PPF_None)) Fail(FString::Printf(TEXT("%s: nanite setting %s"), *Path, *FString(KV.Key)));
				}
			}
			M->SetNaniteSettings(N);
			M->SetSupportRayTracing(true);
			M->SetRayTracingMinLOD(FMath::Min(2, Lods.Num() - 1));
			const float Screen[] = { 1.f, 0.35f, 0.15f, 0.06f, 0.03f };
			for (int32 i = 0; i < Lods.Num(); ++i)
			{
				FSkeletalMeshLODInfo& Info = M->AddLODInfo();
				Info.ReductionSettings.NumOfTrianglesPercentage = 1.f;
				Info.ReductionSettings.NumOfVertPercentage = 1.f;
				Info.ReductionSettings.MaxDeviationPercentage = 0.f;
				Info.LODHysteresis = 0.02f;
				Info.ScreenSize = FPerPlatformFloat(Screen[FMath::Min(i, 4)]);
				Info.BuildSettings.bRecomputeNormals = false;
				Info.BuildSettings.bRecomputeTangents = true;
				Info.BuildSettings.bUseMikkTSpace = true;
				Info.BuildSettings.bRemoveDegenerates = false;
				Info.BuildSettings.bUseFullPrecisionUVs = i == 0;
				Info.BuildSettings.bUseHighPrecisionTangentBasis = false;
				M->GetImportedModel()->LODModels.Add(new FSkeletalMeshLODModel());
				M->CreateMeshDescription(i, MakeDesc(*Lods[i], Ref, Slots, Bad));
				M->CommitMeshDescription(i);
			}
			M->SetSkeleton(Skel);
			Skel->MergeAllBonesToBoneTree(M, false);
			Skel->SetPreviewMesh(M);
		}
		USkinnedAsset* Wait[] = { M };
		FSkinnedAssetCompilingManager::Get().FinishCompilation(Wait);
		if (Bad) UE_LOG(LogDino, Display, TEXT("%s: %d degenerate triangles skipped"), *Path, Bad);

		// Physics and hit mesh.
		if (!BuildPhysics(Path + TEXT("_Phys"), M, *Lods.Last(), Bones, J)) return nullptr;
		FString Hit;
		TUniquePtr<FLod> HL;
		const FLod* HitLod = Lods.Last().Get();
		if (J->TryGetStringField(TEXT("hit"), Hit))
		{
			HL = MakeUnique<FLod>();
			if (!HL->Load(Abs(Hit))) return nullptr;
			HitLod = HL.Get();
		}
		else for (const auto& L : Lods) if (L->T <= 60000) { HitLod = L.Get(); break; }
		if (HitLod->T > 150000) Fail(FString::Printf(TEXT("%s: the hit mesh has %d triangles; give \"hit\" or a LOD below 60000"), *Path, HitLod->T));
		else BuildHitMesh(Path + TEXT("_Hit"), *HitLod, Bones);

		// Checks: a failed Nanite build is only a log line in the engine.
		const FSkeletalMeshRenderData* RD = M->GetResourceForRendering();
		if (!RD || RD->LODRenderData.Num() != Lods.Num()) Fail(FString::Printf(TEXT("%s: render data is missing"), *Path));
		else
		{
			const int32 S0 = RD->LODRenderData[0].RenderSections.Num();
			for (int32 i = 1; i < RD->LODRenderData.Num(); ++i) if (RD->LODRenderData[i].RenderSections.Num() != S0) Fail(FString::Printf(TEXT("%s: LOD %d has %d sections, LOD 0 has %d"), *Path, i, RD->LODRenderData[i].RenderSections.Num(), S0));
		}
		const bool bNaniteOk = RD && RD->NaniteResourcesPtr.IsValid() && RD->NaniteResourcesPtr->PageStreamingStates.Num() > 0;
		if (M->GetNaniteSettings().bEnabled && !bNaniteOk) Fail(FString::Printf(TEXT("%s: no Nanite data"), *Path));
		const FBox B = M->GetImportedBounds().GetBox();
		if (B.Min.Z < -12.0 || B.Min.Z > 12.0) UE_LOG(LogDino, Warning, TEXT("%s: the lowest point is at Z %.1f, soles should be at 0"), *Path, B.Min.Z);
		UE_LOG(LogDino, Display, TEXT("%s: %d bones, %d LODs, %d triangles, %d slots, box %.0f x %.0f x %.0f"), *Path, Bones.Num(), Lods.Num(), Lods[0]->T, Slots.Num(), B.GetSize().X, B.GetSize().Y, B.GetSize().Z);
		return Save(Skel) ? M : nullptr;
	}
}
