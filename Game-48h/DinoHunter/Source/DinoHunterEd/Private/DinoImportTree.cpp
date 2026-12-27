// Trees: a Nanite assembly from a base mesh (trunk and limbs) plus instanced parts (twigs), either skinned with DynamicWind data or static.
// Manifest format: Docs/ASSETS.md, types "treepart" and "tree". Engine facts: Docs/engine/nanite_foliage.md.
#include "DinoImportCommandlet.h"
#include "DinoTypes.h"
#include "Animation/Skeleton.h"
#include "AssetCompilingManager.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "BoneWeights.h"
#include "DynamicWindSkeletalData.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Materials/Material.h"
#include "Materials/MaterialInterface.h"
#include "Misc/PackageName.h"
#include "NaniteAssemblyDataBuilder.h"
#include "ReferenceSkeleton.h"
#include "Rendering/NaniteResources.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "SkeletalMeshAttributes.h"
#include "StaticMeshAttributes.h"
#include "StaticMeshResources.h"
#include "StaticToSkeletalMeshConverter.h"

namespace DinoImport
{
	extern void Fail(const FString& Text);
	extern FString AsText(const TSharedPtr<FJsonValue>& V);
}

namespace
{
	using namespace DinoImport;

	/** The converter to skeletal meshes needs an empty object, so an older asset with this name moves out of the way. */
	template <typename T> T* Fresh(const FString& Path)
	{
		const FString Name = FPackageName::GetShortName(Path);
		UPackage* P = CreatePackage(*Path);
		P->FullyLoad();
		if (UObject* Old = StaticFindObject(UObject::StaticClass(), P, *Name))
		{
			Old->ClearFlags(RF_Public | RF_Standalone);
			Old->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional | REN_DoNotDirty);
		}
		T* O = NewObject<T>(P, *Name, RF_Public | RF_Standalone);
		FAssetRegistryModule::AssetCreated(O);
		return O;
	}

	bool FillDescription(const FDinoMeshFile& F, FMeshDescription& D, FStaticMeshAttributes& A, TVertexAttributesRef<FVector3f> VP, TArray<int32>& ToVertex, const FString& Name)
	{
		int64 NP = 0, NN = 0, NT = 0, NM = 0;
		const float* Pos = F.Get<float>(TEXT("pos"), NP);
		const float* Nrm = F.Get<float>(TEXT("nrm"), NN);
		const uint32* Tri = F.Get<uint32>(TEXT("tri"), NT);
		const uint16* Mat = F.Get<uint16>(TEXT("mat"), NM);
		const float* Uv[4] = {};
		int32 NumUv = 0;
		for (; NumUv < 4; ++NumUv)
		{
			int64 N = 0;
			Uv[NumUv] = F.Get<float>(*FString::Printf(TEXT("uv%d"), NumUv), N);
			if (!Uv[NumUv]) break;
		}
		const int32 V = (int32)(NP / 3), T = (int32)(NT / 3);
		if (!V || !T || !Nrm || !NumUv) { Fail(FString::Printf(TEXT("%s: a tree mesh needs pos, nrm, uv0 and tri"), *Name)); return false; }
		A.GetVertexInstanceUVs().SetNumChannels(NumUv);
		TVertexInstanceAttributesRef<FVector3f> VN = A.GetVertexInstanceNormals();
		TVertexInstanceAttributesRef<FVector2f> VU = A.GetVertexInstanceUVs();
		TArray<FPolygonGroupID> Groups;
		for (const FName& S : F.Slots)
		{
			const FPolygonGroupID G = D.CreatePolygonGroup();
			A.GetPolygonGroupMaterialSlotNames()[G] = S;
			Groups.Add(G);
		}
		D.ReserveNewVertices(V);
		D.ReserveNewVertexInstances(V);
		D.ReserveNewTriangles(T);
		ToVertex.SetNumUninitialized(V);
		TMap<FIntVector, int32> Weld;
		Weld.Reserve(V);
		for (int32 i = 0; i < V; ++i)
		{
			FIntVector Key;
			FMemory::Memcpy(&Key, Pos + i * 3, sizeof(Key));
			if (const int32* Old = Weld.Find(Key)) { ToVertex[i] = *Old; continue; }
			const FVertexID Id = D.CreateVertex();
			VP[Id] = FVector3f(Pos[i * 3], Pos[i * 3 + 1], Pos[i * 3 + 2]);
			ToVertex[i] = Id.GetValue();
			Weld.Add(Key, Id.GetValue());
		}
		for (int32 i = 0; i < V; ++i)
		{
			const FVertexInstanceID I = D.CreateVertexInstance(FVertexID(ToVertex[i]));
			VN[I] = FVector3f(Nrm[i * 3], Nrm[i * 3 + 1], Nrm[i * 3 + 2]);
			for (int32 u = 0; u < NumUv; ++u) VU.Set(I, u, FVector2f(Uv[u][i * 2], Uv[u][i * 2 + 1]));
		}
		for (int32 t = 0; t < T; ++t)
		{
			const uint32 X = Tri[t * 3], Y = Tri[t * 3 + 1], Z = Tri[t * 3 + 2];
			if (ToVertex[X] == ToVertex[Y] || ToVertex[Y] == ToVertex[Z] || ToVertex[X] == ToVertex[Z]) continue;
			D.CreateTriangle(Groups[Mat ? FMath::Clamp<int32>(Mat[t], 0, Groups.Num() - 1) : 0], { FVertexInstanceID(X), FVertexInstanceID(Y), FVertexInstanceID(Z) });
		}
		return true;
	}

	FMeshNaniteSettings NaniteOf(const TSharedPtr<FJsonObject>& J, UObject* Owner)
	{
		FMeshNaniteSettings N;
		N.bEnabled = true;
		N.ShapePreservation = ENaniteShapePreservation::Voxelize;
		N.FallbackTarget = ENaniteFallbackTarget::RelativeError;
		N.FallbackRelativeError = 8.f;
		const TSharedPtr<FJsonObject>* NJ = nullptr;
		if (J->TryGetObjectField(TEXT("nanite"), NJ))
		{
			for (const auto& KV : (*NJ)->Values)
			{
				const FString Key(KV.Key);
				FProperty* P = FMeshNaniteSettings::StaticStruct()->FindPropertyByName(FName(*Key));
				FString Text = AsText(KV.Value);
				if (P && KV.Value->Type == EJson::Number && P->IsA<FIntProperty>()) Text = FString::FromInt((int32)KV.Value->AsNumber());
				if (!P || !P->ImportText_InContainer(*Text, &N, Owner, PPF_None)) Fail(FString::Printf(TEXT("%s: nanite setting %s=%s"), *Owner->GetName(), *Key, *Text));
			}
		}
		return N;
	}

	bool IsSkeletal(const TSharedPtr<FJsonObject>& J)
	{
		FString Mode = TEXT("skeletal");
		J->TryGetStringField(TEXT("mode"), Mode);
		return Mode != TEXT("static");
	}

	UMaterialInterface* SlotMaterial(const TSharedPtr<FJsonObject>& J, FName Slot, bool bSkeletal)
	{
		const TSharedPtr<FJsonObject>* Map = nullptr;
		FString Path;
		if (!J->TryGetObjectField(TEXT("materials"), Map) || !((*Map)->TryGetStringField(Slot.ToString(), Path) || (*Map)->TryGetStringField(TEXT("*"), Path)))
		{
			Fail(FString::Printf(TEXT("%s: no material for slot %s"), *J->GetStringField(TEXT("path")), *Slot.ToString()));
			return nullptr;
		}
		UMaterialInterface* M = Material(Path);
		if (!M) return nullptr;
		// A missing flag silently draws the grey default material in the game.
		TArray<EMaterialUsage> Need = { MATUSAGE_Nanite, MATUSAGE_Voxels };
		if (bSkeletal) Need.Append({ MATUSAGE_SkeletalMesh, MATUSAGE_InstancedSkinnedMesh });
		else Need.Add(MATUSAGE_InstancedStaticMeshes);
		for (EMaterialUsage U : Need) if (!M->GetMaterial()->GetUsageByFlag(U)) Fail(FString::Printf(TEXT("%s: material %s lacks usage %s"), *J->GetStringField(TEXT("path")), *Path, *StaticEnum<EMaterialUsage>()->GetNameStringByValue(U)));
		return M;
	}

	struct FBoneIn { FName Name; int32 Parent; FTransform Comp; };

	bool ReadBones(const FDinoMeshFile& F, TArray<FBoneIn>& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* B = nullptr;
		if (!F.Header->TryGetArrayField(TEXT("bones"), B) || !B->Num())
		{
			Out.Add({ FName("root"), INDEX_NONE, FTransform::Identity });
			return true;
		}
		for (const auto& V : *B)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			const auto& P = O->GetArrayField(TEXT("pos"));
			const auto& Q = O->GetArrayField(TEXT("quat"));
			FQuat Rot(Q[0]->AsNumber(), Q[1]->AsNumber(), Q[2]->AsNumber(), Q[3]->AsNumber());
			Rot.Normalize();
			Out.Add({ FName(*O->GetStringField(TEXT("name"))), (int32)O->GetNumberField(TEXT("parent")), FTransform(Rot, FVector(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber())) });
			if (Out.Last().Parent >= Out.Num() - 1) { Fail(TEXT("tree bones must be sorted, parents first")); return false; }
		}
		return true;
	}

	USkeletalMesh* MakeSkinned(const TSharedPtr<FJsonObject>& J, const FDinoMeshFile& F, const FString& Path)
	{
		TArray<FBoneIn> Bones;
		if (!ReadBones(F, Bones)) return nullptr;
		// "skeleton": another tree with the same bones (its snow, for example) so that both move together.
		FString Shared;
		USkeleton* Sk = nullptr;
		if (J->TryGetStringField(TEXT("skeleton"), Shared))
		{
			Sk = LoadObject<USkeleton>(nullptr, *(Shared + TEXT(".") + FPackageName::GetShortName(Shared)), nullptr, LOAD_NoWarn | LOAD_Quiet);
			if (!Sk || Sk->GetReferenceSkeleton().GetRawBoneNum() != Bones.Num()) { Fail(FString::Printf(TEXT("%s: skeleton %s is missing or has other bones"), *Path, *Shared)); return nullptr; }
		}
		else
		{
			Sk = Fresh<USkeleton>(Path + TEXT("_Skeleton"));
			FReferenceSkeletonModifier Mod(Sk);
			for (const FBoneIn& B : Bones) Mod.Add(FMeshBoneInfo(B.Name, B.Name.ToString(), B.Parent), B.Parent == INDEX_NONE ? B.Comp : B.Comp.GetRelativeTransform(Bones[B.Parent].Comp));
		}
		FMeshDescription D;
		FSkeletalMeshAttributes A(D);
		A.Register();
		TArray<int32> ToVertex;
		if (!FillDescription(F, D, A, A.GetVertexPositions(), ToVertex, Path)) return nullptr;
		int64 NI = 0, NW = 0;
		const uint16* BI = F.Get<uint16>(TEXT("bone_idx"), NI);
		const float* BW = F.Get<float>(TEXT("bone_w"), NW);
		const int32 Per = BI ? (int32)(NI / ToVertex.Num()) : 0;
		FSkinWeightsVertexAttributesRef W = A.GetVertexSkinWeights();
		for (int32 i = 0; i < ToVertex.Num(); ++i)
		{
			FBoneIndexType Id[8] = {};
			float We[8] = { 1.f };
			int32 N = 0;
			for (int32 k = 0; k < FMath::Min(Per, 8); ++k) if (BW[i * Per + k] > 0.f) { Id[N] = BI[i * Per + k]; We[N++] = BW[i * Per + k]; }
			W.Set(FVertexID(ToVertex[i]), UE::AnimationCore::FBoneWeights::Create(Id, We, FMath::Max(1, N)));
		}
		TArray<FSkeletalMaterial> Mats;
		for (const FName& S : F.Slots) Mats.Add(FSkeletalMaterial(SlotMaterial(J, S, true), S, S));
		USkeletalMesh* M = Fresh<USkeletalMesh>(Path);
		FStaticToSkeletalMeshConverter::FInitializationParams Params;
		Params.Materials = Mats;
		const FMeshDescription* L[] = { &D };
		if (!FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(M, L, Sk->GetReferenceSkeleton(), Params)) { Fail(FString::Printf(TEXT("%s: cannot build the skeletal mesh"), *Path)); return nullptr; }
		M->SetSkeleton(Sk);
		if (Shared.IsEmpty())
		{
			Sk->MergeAllBonesToBoneTree(M);
			Sk->SetPreviewMesh(M);
		}
		return M;
	}

	/** Bones whose name says what they are: trunk_*, limb_* (group 1), sub_* (group 2). Everything else stands still. */
	void AttachWind(USkeletalMesh* M, const FDinoMeshFile& F, const TSharedPtr<FJsonObject>& J)
	{
		TArray<FBoneIn> Bones;
		ReadBones(F, Bones);
		double Trunk = 0.6, Limb = 0.6, Sub = 0.6, Att = 0.0;
		const TSharedPtr<FJsonObject>* WJ = nullptr;
		if (J->TryGetObjectField(TEXT("wind"), WJ))
		{
			(*WJ)->TryGetNumberField(TEXT("trunk"), Trunk);
			(*WJ)->TryGetNumberField(TEXT("limb"), Limb);
			(*WJ)->TryGetNumberField(TEXT("sub"), Sub);
			(*WJ)->TryGetNumberField(TEXT("gust_attenuation"), Att);
		}
		UDynamicWindSkeletalData* D = NewObject<UDynamicWindSkeletalData>(M);
		D->bIsEnabled = true;
		D->bIsGroundCover = false;
		D->GustAttenuation = (float)Att;
		const double Inf[3] = { Trunk, Limb, Sub };
		for (int32 g = 0; g < 3; ++g)
		{
			FDynamicWindSimulationGroupData& G = D->SimulationGroups.AddDefaulted_GetRef();
			G.Influence = (float)Inf[g];
			G.bIsTrunkGroup = g == 0;
			FDynamicWindSimulationGroupBoneLookup& B = D->SimulationGroupBones.AddDefaulted_GetRef();
			B.SimulationGroupIndex = g;
		}
		auto Group = [&](int32 b) { const FString N = Bones[b].Name.ToString(); return N.StartsWith(TEXT("trunk")) ? 0 : N.StartsWith(TEXT("limb")) ? 1 : N.StartsWith(TEXT("sub")) ? 2 : -1; };
		for (int32 b = 0; b < Bones.Num(); ++b)
		{
			const int32 G = Group(b);
			if (G < 0) continue;
			D->SimulationGroupBones[G].BoneIndices.Add(b);
			FDynamicWindExtraBoneData E;
			E.BoneChainOriginBoneIndex = b;
			for (int32 p = Bones[b].Parent; p != INDEX_NONE && Group(p) == G; p = Bones[p].Parent) { E.BoneChainOriginBoneIndex = p; ++E.IndexInBoneChain; }
			FDynamicWindBoneChainData& C = D->BoneChains.FindOrAdd(E.BoneChainOriginBoneIndex);
			++C.NumBones;
			// Length in component space: the shader slows long limbs down between 1 and 5 m.
			C.ChainLength = FMath::Max(C.ChainLength, (float)FVector::Dist(Bones[b].Comp.GetLocation(), Bones[E.BoneChainOriginBoneIndex].Comp.GetLocation()) * (E.IndexInBoneChain + 1.f) / FMath::Max(1.f, (float)E.IndexInBoneChain));
			D->ExtraBonesData.Add(b, E);
			const FVector X = Bones[b].Comp.GetUnitAxis(EAxis::X);
			if (G > 0 && FMath::Abs(X.Z) > 0.9998) Fail(FString::Printf(TEXT("%s: bone %s is exactly vertical, DynamicWind would produce NaN"), *M->GetName(), *Bones[b].Name.ToString()));
		}
		D->RecalculateSkeletalDataHash();
		M->AddAssetUserData(D);
	}

	void Report(const FString& Path, const Nanite::FResources* R, int32 Nodes, int32 Bones)
	{
		if (!R || !R->NumClusters) { Fail(FString::Printf(TEXT("%s: no Nanite data was built (see LogNanite)"), *Path)); return; }
		UE_LOG(LogDino, Display, TEXT("%s: %u input triangles, %u clusters, %d nodes, %d bones, %.1f MB"), *Path, R->NumInputTriangles, R->NumClusters, Nodes, Bones, (R->RootData.Num() + R->StreamablePages.GetBulkDataSize()) / 1048576.0);
	}
}

UObject* DinoImport::BuildTreePart(const TSharedPtr<FJsonObject>& J)
{
	const FString Src = Abs(J->GetStringField(TEXT("src"))), Path = J->GetStringField(TEXT("path"));
	if (!IsSkeletal(J)) return BuildStaticMesh(J);
	FDinoMeshFile F;
	if (!F.Load(Src)) { Fail(FString::Printf(TEXT("cannot read mesh %s"), *Src)); return nullptr; }
	USkeletalMesh* M = MakeSkinned(J, F, Path);
	if (!M) return nullptr;
	// Parts are copied into the assembly when it is built; they are never drawn themselves.
	M->NaniteSettings = NaniteOf(J, M);
	M->PostEditChange();
	FAssetCompilingManager::Get().FinishAllCompilation();
	Save(M->GetSkeleton());
	return M;
}

UObject* DinoImport::BuildTree(const TSharedPtr<FJsonObject>& J)
{
	const FString Src = Abs(J->GetStringField(TEXT("src"))), Path = J->GetStringField(TEXT("path"));
	const bool bSkel = IsSkeletal(J);
	FDinoMeshFile F;
	if (!F.Load(Src)) { Fail(FString::Printf(TEXT("cannot read mesh %s"), *Src)); return nullptr; }

	int64 NPart = 0, NXf = 0, NBone = 0;
	const uint16* Part = F.Get<uint16>(TEXT("node_part"), NPart);
	const float* Xf = F.Get<float>(TEXT("node_xf"), NXf);
	const uint16* Bone = F.Get<uint16>(TEXT("node_bone"), NBone);
	if (!Part || !Xf || NXf != NPart * 8 || (bSkel && NBone != NPart)) { Fail(FString::Printf(TEXT("%s: needs node_part (n), node_xf (n,8: pos, quat, scale) and node_bone (n)"), *Src)); return nullptr; }
	if (NPart > 65535) { Fail(FString::Printf(TEXT("%s: %lld nodes, the limit is 65535"), *Src, NPart)); return nullptr; }

	// Materials of the assembly: slots of the base mesh first, then those that only parts use.
	FNaniteAssemblyDataBuilder B;
	TArray<FName> Slots = F.Slots;
	const TArray<TSharedPtr<FJsonValue>>& PartNames = F.Header->GetArrayField(TEXT("parts"));
	const TSharedPtr<FJsonObject> PartMap = J->GetObjectField(TEXT("parts"));
	TArray<int32> PartIndex;
	struct FRemap { int32 Part, Local, Slot; };
	TArray<FRemap> Remaps;
	for (const auto& V : PartNames)
	{
		FString PPath;
		if (!PartMap->TryGetStringField(V->AsString(), PPath)) { Fail(FString::Printf(TEXT("%s: part %s is not in the manifest"), *Path, *V->AsString())); return nullptr; }
		UObject* O = LoadObject<UObject>(nullptr, *(PPath + TEXT(".") + FPackageName::GetShortName(PPath)), nullptr, LOAD_NoWarn | LOAD_Quiet);
		TArray<FName> Names;
		if (USkeletalMesh* S = Cast<USkeletalMesh>(O); S && bSkel) for (const FSkeletalMaterial& X : S->GetMaterials()) Names.Add(X.MaterialSlotName);
		else if (UStaticMesh* T = Cast<UStaticMesh>(O); T && !bSkel) for (const FStaticMaterial& X : T->GetStaticMaterials()) Names.Add(X.MaterialSlotName);
		if (!Names.Num()) { Fail(FString::Printf(TEXT("%s: part %s is missing or has the wrong mode"), *Path, *PPath)); return nullptr; }
		const int32 Idx = B.FindOrAddPart(FSoftObjectPath(O));
		PartIndex.Add(Idx);
		for (int32 k = 0; k < Names.Num(); ++k) Remaps.Add({ Idx, k, Slots.AddUnique(Names[k]) });
	}
	for (const FName& S : Slots) B.AddMaterialSlot(FNaniteAssemblyDataBuilder::FMaterialSlot(SlotMaterial(J, S, bSkel), S));
	for (const FRemap& R : Remaps) B.RemapPartMaterial(R.Part, R.Local, R.Slot);
	for (int64 i = 0; i < NPart; ++i)
	{
		const float* X = Xf + i * 8;
		FQuat4f Q(X[3], X[4], X[5], X[6]);
		Q.Normalize();
		FNaniteAssemblyBoneInfluence Inf;
		Inf.BoneIndex = bSkel ? Bone[i] : 0;
		Inf.BoneWeight = 1.f;
		B.AddNode(PartIndex[Part[i]], FTransform3f(Q, FVector3f(X[0], X[1], X[2]), FVector3f(X[7])), ENaniteAssemblyNodeTransformSpace::Local,
			bSkel ? TArrayView<const FNaniteAssemblyBoneInfluence>(&Inf, 1) : TArrayView<const FNaniteAssemblyBoneInfluence>());
	}

	if (!bSkel)
	{
		bool bNew;
		UStaticMesh* M = Cast<UStaticMesh>(OpenAsset(UStaticMesh::StaticClass(), Path, bNew));
		if (!M) return nullptr;
		M->PreEditChange(nullptr);
		M->SetNumSourceModels(1);
		FMeshBuildSettings& S = M->GetSourceModel(0).BuildSettings;
		S.bRecomputeNormals = false;
		S.bRecomputeTangents = true;
		S.bUseMikkTSpace = false;
		S.bRemoveDegenerates = false;
		S.bGenerateLightmapUVs = false;
		S.bGenerateDistanceFieldAsIfTwoSided = true;
		FMeshDescription D;
		FStaticMeshAttributes A(D);
		A.Register();
		TArray<int32> ToVertex;
		if (!FillDescription(F, D, A, A.GetVertexPositions(), ToVertex, Path)) return nullptr;
		TArray<FStaticMaterial> Mats;
		for (const FName& N : F.Slots) Mats.Add(FStaticMaterial(SlotMaterial(J, N, false), N, N));
		M->SetStaticMaterials(Mats);
		M->GetSectionInfoMap().Clear();
		for (int32 i = 0; i < Mats.Num(); ++i) M->GetSectionInfoMap().Set(0, i, FMeshSectionInfo(i));
		M->GetOriginalSectionInfoMap().CopyFrom(M->GetSectionInfoMap());
		M->CreateMeshDescription(0, MoveTemp(D));
		M->CommitMeshDescription(0);
		M->SetNaniteSettings(NaniteOf(J, M));
		if (!B.ApplyToStaticMesh(*M)) { Fail(FString::Printf(TEXT("%s: the assembly was not applied"), *Path)); return nullptr; }
		M->PostEditChange();
		FAssetCompilingManager::Get().FinishAllCompilation();
		const FStaticMeshRenderData* RD = M->GetRenderData();
		Report(Path, RD ? RD->NaniteResourcesPtr.Get() : nullptr, (int32)NPart, 0);
		return M;
	}

	USkeletalMesh* M = MakeSkinned(J, F, Path);
	if (!M) return nullptr;
	M->NaniteSettings = NaniteOf(J, M);
	AttachWind(M, F, J);
	if (!B.ApplyToSkeletalMesh(*M)) { Fail(FString::Printf(TEXT("%s: the assembly was not applied"), *Path)); return nullptr; }
	// The bounds come from the base mesh only: widen them to the twigs. The wind also takes the height of the tree from them.
	const TArray<TSharedPtr<FJsonValue>>* Bx = nullptr;
	if (F.Header->TryGetArrayField(TEXT("bounds"), Bx) && Bx->Num() == 6)
	{
		const FBox Box(FVector((*Bx)[0]->AsNumber(), (*Bx)[1]->AsNumber(), (*Bx)[2]->AsNumber()), FVector((*Bx)[3]->AsNumber(), (*Bx)[4]->AsNumber(), (*Bx)[5]->AsNumber()));
		M->SetImportedBounds(FBoxSphereBounds(Box));
	}
	M->PostEditChange();
	FAssetCompilingManager::Get().FinishAllCompilation();
	if (!J->HasField(TEXT("skeleton"))) Save(M->GetSkeleton());
	const FSkeletalMeshRenderData* RD = M->GetResourceForRendering();
	Report(Path, RD ? RD->NaniteResourcesPtr.Get() : nullptr, (int32)NPart, M->GetRefSkeleton().GetNum());
	return M;
}
