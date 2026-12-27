#include "Foliage/DinoFoliageLibrary.h"
#include "Policies/CondensedJsonPrintPolicy.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Animation/Skeleton.h"
#include "NaniteAssemblyDataBuilder.h"
#include "MeshDescription.h"
#include "StaticMeshAttributes.h"
#include "SkeletalMeshAttributes.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Rendering/NaniteResources.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "StaticMeshResources.h"
#include "DynamicWindSkeletalData.h"
#include "Misc/PackageName.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/SecureHash.h"
#include "HAL/FileManager.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "AssetCompilingManager.h"
#include "UObject/MetaData.h"
#include "Import/DinoEditorLibrary.h"
#include "Import/ImportCommon.h"
#include "Import/DmeshFile.h"

static FString Describe(const FMeshNaniteSettings& S, const Nanite::FResources* R)
{
	FString O;
	TArray<int32> Count; Count.SetNumZeroed(S.NaniteAssemblyData.Parts.Num());
	for (const FNaniteAssemblyNode& N : S.NaniteAssemblyData.Nodes) if (Count.IsValidIndex(N.PartIndex)) ++Count[N.PartIndex];
	for (int32 I = 0; I < Count.Num(); ++I) O += FString::Printf(TEXT("  part %s x %d\n"), *S.NaniteAssemblyData.Parts[I].MeshObjectPath.GetAssetName(), Count[I]);
	if (R) O += FString::Printf(TEXT("  nanite: input tris %u, clusters %u, root pages %u, streaming pages %d, hierarchy nodes %d, root data %d KB, streaming %lld KB, assembly transforms %d\n"),
		(uint32)R->NumInputTriangles, R->NumClusters, R->NumRootPages, R->PageStreamingStates.Num(), R->HierarchyNodes.Num(), R->RootData.Num() / 1024, (int64)R->StreamablePages.GetBulkDataSize() / 1024, R->AssemblyTransforms.Num());
	return O;
}

FString UDinoFoliageLibrary::DescribeMesh(const FString& AssetPath)
{
	UObject* A = LoadObject<UObject>(nullptr, *AssetPath);
	if (USkeletalMesh* K = Cast<USkeletalMesh>(A))
	{
		FString O = FString::Printf(TEXT("%s: skeletal, bones %d\n"), *K->GetName(), K->GetRefSkeleton().GetNum());
		const FSkeletalMeshRenderData* RD = K->GetResourceForRendering();
		O += Describe(K->GetNaniteSettings(), RD && RD->NaniteResourcesPtr.IsValid() ? RD->NaniteResourcesPtr.Get() : nullptr);
		if (UDynamicWindSkeletalData* W = Cast<UDynamicWindSkeletalData>(K->GetAssetUserDataOfClass(UDynamicWindSkeletalData::StaticClass())))
		{
			O += FString::Printf(TEXT("  wind: enabled %d ground %d gustatt %.2f\n"), W->bIsEnabled, W->bIsGroundCover, W->GustAttenuation);
			for (int32 G = 0; G < W->SimulationGroups.Num(); ++G) { const auto& S = W->SimulationGroups[G]; O += FString::Printf(TEXT("   group %d trunk %d dual %d infl %.3f min %.3f max %.3f shift %.3f bones %d\n"), G, S.bIsTrunkGroup, S.bUseDualInfluence, S.Influence, S.MinInfluence, S.MaxInfluence, S.ShiftTop, W->SimulationGroupBones.IsValidIndex(G) ? W->SimulationGroupBones[G].BoneIndices.Num() : -1); }
		}
		return O;
	}
	if (UStaticMesh* S = Cast<UStaticMesh>(A))
	{
		FString O = FString::Printf(TEXT("%s: static, fallback tris %d\n"), *S->GetName(), S->GetNumTriangles(0));
		O += Describe(S->GetNaniteSettings(), S->GetRenderData() && S->GetRenderData()->NaniteResourcesPtr.IsValid() ? S->GetRenderData()->NaniteResourcesPtr.Get() : nullptr);
		return O;
	}
	return TEXT("not a mesh");
}

bool UDinoFoliageLibrary::SkeletalAssemblyToStatic(const FString& SkeletalPath, const FString& NewPath)
{
	USkeletalMesh* K = LoadObject<USkeletalMesh>(nullptr, *SkeletalPath);
	if (!K) return false;
	FMeshDescription MD; if (!K->CloneMeshDescription(0, MD)) return false;
	UPackage* P = CreatePackage(*NewPath); P->FullyLoad();
	UStaticMesh* S = NewObject<UStaticMesh>(P, *FPackageName::GetShortName(NewPath), RF_Public | RF_Standalone);
	S->InitResources(); S->SetLightingGuid();
	FStaticMeshSourceModel& SM = S->AddSourceModel();
	SM.BuildSettings.bRecomputeNormals = false; SM.BuildSettings.bRecomputeTangents = false; SM.BuildSettings.bGenerateLightmapUVs = false;
	FMeshNaniteSettings NS = K->GetNaniteSettings();
	const FNaniteAssemblyData Src = NS.NaniteAssemblyData; NS.NaniteAssemblyData = FNaniteAssemblyData();
	S->SetNaniteSettings(NS);
	FNaniteAssemblyDataBuilder B;
	for (const FSkeletalMaterial& M : K->GetMaterials()) { S->GetStaticMaterials().Add(FStaticMaterial(M.MaterialInterface, M.MaterialSlotName, M.ImportedMaterialSlotName)); B.AddMaterialSlot(FNaniteAssemblyDataBuilder::FMaterialSlot(M.MaterialInterface, M.MaterialSlotName)); }
	for (const FNaniteAssemblyPart& Pt : Src.Parts)
	{
		FString Path = Pt.MeshObjectPath.ToString().Replace(TEXT("SKM_"), TEXT(""));
		if (!LoadObject<UStaticMesh>(nullptr, *Path)) { UE_LOG(LogTemp, Error, TEXT("no static part %s"), *Path); return false; }
		const int32 I = B.AddPart(FSoftObjectPath(Path));
		for (int32 M = 0; M < Pt.MaterialRemap.Num(); ++M) B.RemapPartMaterial(I, M, Pt.MaterialRemap[M]);
	}
	for (const FNaniteAssemblyNode& N : Src.Nodes) B.AddNode(N.PartIndex, N.Transform, ENaniteAssemblyNodeTransformSpace::Local);
	*S->CreateMeshDescription(0) = MD; S->CommitMeshDescription(0);
	if (!B.ApplyToStaticMesh(*S)) return false;
	S->Build(true); S->PostEditChange();
	FAssetRegistryModule::AssetCreated(S); P->MarkPackageDirty();
	return true;
}

// ---------------------------------------------------------------- our own trees

namespace
{
	FString ToJson(const TSharedPtr<FJsonObject>& O) { FString S; FJsonSerializer::Serialize(O.ToSharedRef(), TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&S)); return S; }
	TSharedPtr<FJsonObject> Copy(const TSharedPtr<FJsonObject>& O) { TSharedPtr<FJsonObject> R = MakeShared<FJsonObject>(); if (O.IsValid()) R->Values = O->Values; return R; }
	void Default(const TSharedPtr<FJsonObject>& O, const TCHAR* K, const FString& V) { if (!O->HasField(FString(K))) O->SetStringField(K, V); }
	void Default(const TSharedPtr<FJsonObject>& O, const TCHAR* K, double V) { if (!O->HasField(FString(K))) O->SetNumberField(K, V); }

	/** Imports a .dmesh unless the asset was made from exactly the same file and options. */
	UStaticMesh* ImportIfChanged(const FString& File, const FString& Path, const TSharedPtr<FJsonObject>& Opt)
	{
		const FString Full = DinoImport::Resolve(File), J = ToJson(Opt);
		const FString Key = FMD5::HashAnsiString(*(J + LexToString(FMD5Hash::HashFile(*Full)) + TEXT("v1")));
		static const FName Tag("DinoSource");
		if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) if (M->GetPackage()->GetMetaData().GetValue(M, Tag) == Key) return M;
		const TSharedPtr<FJsonObject> O = Copy(Opt); O->SetBoolField(TEXT("save"), false);
		if (UDinoEditorLibrary::ImportStaticMesh(File, Path, ToJson(O)).IsEmpty()) return nullptr;
		UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *Path);
		if (M) { M->GetPackage()->GetMetaData().SetValue(M, Tag, *Key); FAssetCompilingManager::Get().FinishCompilationForObjects({ M }); DinoImport::Finish(M, *Opt, false, TEXT("tree part"), FPlatformTime::Seconds()); }
		return M;
	}
}

TArray<FString> UDinoFoliageLibrary::BuildTree(const FString& JsonFile, const FString& AssetPath)
{
	using namespace DinoImport;
	const FString JPath = Resolve(JsonFile), Dir = FPaths::GetPath(JPath); FString Text; TSharedPtr<FJsonObject> R;
	if (!FFileHelper::LoadFileToString(Text, *JPath) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), R) || !R.IsValid()) { Fail(TEXT("cannot read tree json ") + JPath); return {}; }
	static const TSet<FString> Known = { "trunk", "parts", "instances", "materials", "variants", "df_proxy", "part_folder", "name", "meta", "near" };
	if (!CheckKeys(*R, Known)) return {};
	auto Near = [&](const FString& F) { return FPaths::FileExists(Dir / F) ? Dir / F : F; };   // files next to the json, or from the game folder
	const TSharedPtr<FJsonObject> Mats = R->HasField(TEXT("materials")) ? R->GetObjectField(TEXT("materials")) : MakeShared<FJsonObject>();
	const FString Folder = Str(*R, TEXT("part_folder"), *(FPaths::GetPath(AssetPath) + TEXT("/Parts")));

	const bool bWantNear = Bool(*R, TEXT("near"), false);   // also <path>_Near: triangles at every distance, so wind works beyond the first metres
	struct FPart { FString Name; UStaticMesh* Mesh = nullptr; UStaticMesh* Near = nullptr; };
	TArray<FPart> Parts; const TArray<TSharedPtr<FJsonValue>>* PA = nullptr;
	if (R->TryGetArrayField(TEXT("parts"), PA)) for (const auto& V : *PA)
	{
		const TSharedPtr<FJsonObject> P = V->AsObject(); FPart& X = Parts.AddDefaulted_GetRef(); X.Name = Str(*P, TEXT("name"), TEXT(""));
		if (P->HasField(TEXT("file")))
		{
			const TSharedPtr<FJsonObject> O = Copy(P->HasField(TEXT("options")) ? P->GetObjectField(TEXT("options")) : nullptr);
			Default(O, TEXT("nanite_shape"), TEXT("voxel")); Default(O, TEXT("collision"), TEXT("none")); if (!O->HasField(TEXT("materials"))) O->SetObjectField(TEXT("materials"), Mats);
			X.Mesh = ImportIfChanged(Near(P->GetStringField(TEXT("file"))), Str(*P, TEXT("asset"), *(Folder / TEXT("SM_") + X.Name)), O);
			if (bWantNear) { const TSharedPtr<FJsonObject> ON = Copy(O); ON->SetStringField(TEXT("nanite_shape"), TEXT("area")); X.Near = ImportIfChanged(Near(P->GetStringField(TEXT("file"))), Str(*P, TEXT("asset"), *(Folder / TEXT("SM_") + X.Name)) + TEXT("_Near"), ON); if (!X.Near) return {}; }
		}
		else X.Mesh = LoadObject<UStaticMesh>(nullptr, *Str(*P, TEXT("asset"), TEXT("")));
		if (!X.Mesh) { Fail(FString::Printf(TEXT("tree part %d (%s) could not be made"), Parts.Num() - 1, *X.Name)); return {}; }
		if (X.Mesh->IsNaniteAssembly()) { Fail(X.Name + TEXT(" is an assembly itself, parts must be plain meshes")); return {}; }
	}

	struct FNode { int32 Part; FTransform3f X; };
	TArray<FNode> Nodes; const TArray<TSharedPtr<FJsonValue>>* IA = nullptr;
	if (R->TryGetArrayField(TEXT("instances"), IA)) for (const auto& V : *IA)
	{
		const TArray<TSharedPtr<FJsonValue>>& A = V->AsArray(); if (A.Num() != 9 && A.Num() != 11) { Fail(TEXT("an instance is [part, x,y,z, qw,qx,qy,qz, scale] or [..., sx,sy,sz]")); return {}; }
		float F[11]; for (int32 K = 0; K < A.Num(); ++K) F[K] = (float)A[K]->AsNumber();
		if (!Parts.IsValidIndex((int32)F[0])) { Fail(TEXT("instance uses an unknown part")); return {}; }
		Nodes.Add({ (int32)F[0], FTransform3f(FDmeshFile::Rot(F + 4), FDmeshFile::Pos(F + 1), A.Num() == 9 ? FVector3f(F[8]) : FVector3f(F[8], F[9], F[10])) });
	}

	const TSharedPtr<FJsonObject> Trunk = R->GetObjectField(TEXT("trunk"));
	const TSharedPtr<FJsonObject> TO = Copy(Trunk->HasField(TEXT("options")) ? Trunk->GetObjectField(TEXT("options")) : nullptr);
	Default(TO, TEXT("nanite_shape"), TEXT("voxel")); Default(TO, TEXT("collision"), TEXT("none")); if (!TO->HasField(TEXT("materials"))) TO->SetObjectField(TEXT("materials"), Mats);
	TO->SetBoolField(TEXT("save"), false);
	UStaticMesh* DF = nullptr;
	if (R->HasField(TEXT("df_proxy"))) { const TSharedPtr<FJsonObject> O = MakeShared<FJsonObject>(); O->SetStringField(TEXT("collision"), TEXT("none")); O->SetBoolField(TEXT("nanite"), false); DF = ImportIfChanged(Near(R->GetStringField(TEXT("df_proxy"))), Folder / FPackageName::GetShortName(AssetPath) + TEXT("_DF"), O); if (!DF) return {}; }

	TArray<FString> Out;
	auto Build = [&](const FString& Path, const TSharedPtr<FJsonObject>& Var, bool bNear) -> bool
	{
		const double T0 = FPlatformTime::Seconds();
		TArray<int32> Map; for (int32 I = 0; I < Parts.Num(); ++I) Map.Add(I);
		if (Var.IsValid())
		{
			auto Index = [&](const FString& N) { return Parts.IndexOfByPredicate([&](const FPart& P) { return P.Name == N; }); };
			const TArray<TSharedPtr<FJsonValue>>* D = nullptr; if (Var->TryGetArrayField(TEXT("drop"), D)) for (const auto& V : *D) { const int32 I = Index(V->AsString()); if (I < 0) return Fail(TEXT("variant drops unknown part ") + V->AsString()); Map[I] = -1; }
			const TSharedPtr<FJsonObject>* S = nullptr; if (Var->TryGetObjectField(TEXT("replace"), S)) for (const auto& KV : (*S)->Values) { const int32 A = Index(FString(KV.Key.Len(), *KV.Key)), B = Index(KV.Value->AsString()); if (A < 0 || B < 0) return Fail(TEXT("variant replaces unknown part")); Map[A] = B; }
		}
		// an existing assembly would be rebuilt with its old parts by the import, that takes a minute: empty it first
		if (UStaticMesh* Old = LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) { FAssetCompilingManager::Get().FinishCompilationForObjects({ Old }); Old->GetNaniteSettings().NaniteAssemblyData = FNaniteAssemblyData(); }
		const TSharedPtr<FJsonObject> TOpt = Copy(TO); if (bNear) TOpt->SetStringField(TEXT("nanite_shape"), TEXT("area"));
		const FString TrunkFile = Var.IsValid() && Var->HasField(TEXT("trunk")) ? Var->GetStringField(TEXT("trunk")) : Trunk->GetStringField(TEXT("file"));
		if (UDinoEditorLibrary::ImportStaticMesh(Near(TrunkFile), Path, ToJson(TOpt)).IsEmpty()) return false;
		UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *Path); if (!M) return Fail(TEXT("no mesh ") + Path);
		FAssetCompilingManager::Get().FinishCompilationForObjects({ M });

		FNaniteAssemblyDataBuilder B; TArray<int32> PartIndex; PartIndex.Init(-1, Parts.Num());
		for (const FStaticMaterial& S : M->GetStaticMaterials()) B.AddMaterialSlot(FNaniteAssemblyDataBuilder::FMaterialSlot(S.MaterialInterface, S.MaterialSlotName));
		int32 Used = 0;
		for (const FNode& N : Nodes)
		{
			const int32 P = Map[N.Part]; if (P < 0) continue;
			if (PartIndex[P] < 0)
			{
				UStaticMesh* PMesh = bNear && Parts[P].Near ? Parts[P].Near : Parts[P].Mesh;
				PartIndex[P] = B.AddPart(FSoftObjectPath(PMesh));
				const TArray<FStaticMaterial>& PM = PMesh->GetStaticMaterials();
				for (int32 K = 0; K < PM.Num(); ++K)
				{
					int32 Slot = B.GetMaterialSlots().IndexOfByPredicate([&](const FNaniteAssemblyDataBuilder::FMaterialSlot& S) { return S.Name == PM[K].MaterialSlotName; });
					if (Slot < 0) Slot = B.AddMaterialSlot(FNaniteAssemblyDataBuilder::FMaterialSlot(PM[K].MaterialInterface, PM[K].MaterialSlotName));
					B.RemapPartMaterial(PartIndex[P], K, Slot);
				}
			}
			B.AddNode(PartIndex[P], N.X, ENaniteAssemblyNodeTransformSpace::Local); ++Used;
		}
		M->PreEditChange(nullptr);
		if (DF) M->GetSourceModel(0).BuildSettings.DistanceFieldReplacementMesh = DF;
		if (Used && !B.ApplyToStaticMesh(*M)) return Fail(TEXT("the assembly was refused: ") + Path);
		M->PostEditChange(); FAssetCompilingManager::Get().FinishCompilationForObjects({ M });
		Finish(M, *R, false, FString::Printf(TEXT("tree, %d part instances of %d parts"), Used, Parts.Num()), T0);
		Out.Add(Path); return true;
	};
	for (int32 K = 0; K <= (bWantNear ? 1 : 0); ++K) if (!Build(AssetPath + (K ? TEXT("_Near") : TEXT("")), nullptr, K == 1)) return Out;
	const TSharedPtr<FJsonObject>* VO = nullptr;
	if (R->TryGetObjectField(TEXT("variants"), VO)) for (const auto& KV : (*VO)->Values) for (int32 K = 0; K <= (bWantNear ? 1 : 0); ++K) if (!Build(AssetPath + TEXT("_") + FString(KV.Key.Len(), *KV.Key) + (K ? TEXT("_Near") : TEXT("")), KV.Value->AsObject(), K == 1)) return Out;
	return Out;
}
