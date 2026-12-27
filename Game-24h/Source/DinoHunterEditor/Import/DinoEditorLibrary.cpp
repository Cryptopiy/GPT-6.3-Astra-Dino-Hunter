#include "Import/DinoEditorLibrary.h"
#include "Import/DmeshFile.h"
#include "Import/ImportCommon.h"
#include "AssetCompilingManager.h"
#include "ConvexDecompTool.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshSourceData.h"
#include "Engine/CollisionProfile.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "MaterialEditingLibrary.h"
#include "MaterialShared.h"
#include "Materials/MaterialExpression.h"
#include "SceneTypes.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstance.h"
#include "PhysicsEngine/BodySetup.h"
#include "RHI.h"
#include "ShaderCompiler.h"
#include "StaticMeshAttributes.h"

int32 UDinoEditorLibrary::GetNumCompiling()
{
	return (GShaderCompilingManager ? GShaderCompilingManager->GetNumRemainingJobs() : 0) + FAssetCompilingManager::Get().GetNumRemainingAssets();
}

TArray<FString> UDinoEditorLibrary::GetMaterialErrors(UMaterialInterface* Material)
{
	TArray<FString> Out;
	if (!Material) { DinoImport::Fail(TEXT("GetMaterialErrors: no material")); return Out; }
	UMaterialInstance* Inst = Cast<UMaterialInstance>(Material);
	const FMaterialResource* R = Inst && Inst->bHasStaticPermutationResource ? Inst->GetMaterialResource(GMaxRHIShaderPlatform) : Material->GetMaterial()->GetMaterialResource(GMaxRHIShaderPlatform);
	if (!R) { Out.Add(TEXT("the material has no resource for this platform (not compiled yet)")); return Out; }
	Out = R->GetCompileErrors();
	if (!Out.Num() && !R->GetGameThreadShaderMap()) Out.Add(TEXT("no shader map (still compiling, or it failed; see the editor log)"));
	return Out;
}

bool UDinoEditorLibrary::ConnectMaterialOutput(UMaterialExpression* From, const FString& FromOutput, const FString& Property)
{
	const int64 V = StaticEnum<EMaterialProperty>()->GetValueByNameString(TEXT("MP_") + Property);
	if (V == INDEX_NONE) return DinoImport::Fail(TEXT("no material output called ") + Property);
	if (Property.StartsWith(TEXT("CustomizedUVs")))
		if (UMaterial* M = Cast<UMaterial>(From->GetOuter())) M->NumCustomizedUVs = FMath::Max(M->NumCustomizedUVs, FCString::Atoi(*Property.RightChop(13)) + 1);
	return UMaterialEditingLibrary::ConnectMaterialProperty(From, FromOutput, (EMaterialProperty)V) || DinoImport::Fail(FString::Printf(TEXT("cannot connect output '%s' of %s to %s"), *FromOutput, *From->GetName(), *Property));
}

// Extreme points of the mesh in N directions: a small vertex set whose hull hugs the shape.
static TArray<FVector> ExtremePoints(const TArray<FVector3f>& P, int32 N)
{
	TSet<int32> Pick;
	for (int32 i = 0; i < N; ++i)
	{
		const float z = 1.f - 2.f * (i + 0.5f) / N, r = FMath::Sqrt(FMath::Max(0.f, 1 - z * z)), a = 2.39996323f * i;
		const FVector3f D(r * FMath::Cos(a), r * FMath::Sin(a), z);
		int32 Best = 0; float BestD = -FLT_MAX;
		for (int32 k = 0; k < P.Num(); ++k) { const float d = FVector3f::DotProduct(P[k], D); if (d > BestD) { BestD = d; Best = k; } }
		Pick.Add(Best);
	}
	TArray<FVector> Out; for (int32 k : Pick) Out.Add(FVector(P[k]));
	return Out;
}

static bool SetupCollision(UStaticMesh* Mesh, const FDmeshFile& D, const FString& Mode)
{
	Mesh->CreateBodySetup();
	UBodySetup* BS = Mesh->GetBodySetup();
	BS->Modify();
	BS->RemoveSimpleCollision();
	BS->DefaultInstance.SetCollisionProfileName(Mode == TEXT("none") ? UCollisionProfile::NoCollision_ProfileName : UCollisionProfile::BlockAll_ProfileName);
	BS->CollisionTraceFlag = CTF_UseDefault;
	TArray<FVector3f> P; P.SetNumUninitialized(D.NumVerts());
	FBox3f Box(ForceInit);
	for (int32 i = 0; i < P.Num(); ++i) { P[i] = FDmeshFile::Pos(D.Arrays[TEXT("P")].F(i)); Box += P[i]; }
	FString Kind = Mode, Arg; Mode.Split(TEXT(":"), &Kind, &Arg);
	const int32 N = FCString::Atoi(*Arg);
	if (Kind == TEXT("none")) {}
	else if (Kind == TEXT("complex")) BS->CollisionTraceFlag = CTF_UseComplexAsSimple;
	else if (Kind == TEXT("box"))
	{
		FKBoxElem E((float)Box.GetSize().X, (float)Box.GetSize().Y, (float)Box.GetSize().Z); E.Center = FVector(Box.GetCenter());
		BS->AggGeom.BoxElems.Add(E);
	}
	else if (Kind == TEXT("capsule"))
	{
		const FVector3f S = Box.GetSize(); const float R = 0.25f * (S.X + S.Y);
		FKSphylElem E(R, FMath::Max(1.f, S.Z - 2 * R)); E.Center = FVector(Box.GetCenter());
		BS->AggGeom.SphylElems.Add(E);
	}
	else if (Kind == TEXT("sphere")) { FKSphereElem E(Box.GetExtent().GetMax()); E.Center = FVector(Box.GetCenter()); BS->AggGeom.SphereElems.Add(E); }
	else if (Kind == TEXT("convex"))
	{
		if (N <= 1)
		{
			FKConvexElem E; E.VertexData = ExtremePoints(P, 42); E.UpdateElemBox();
			BS->AggGeom.ConvexElems.Add(E);
		}
		else
		{
			const uint32* T = reinterpret_cast<const uint32*>(D.Arrays[TEXT("T")].Data);
			TArray<uint32> Idx(T, D.NumTris() * 3);
			DecomposeMeshToHulls(BS, P, Idx, N, 24, 100000);
		}
	}
	else return DinoImport::Fail(TEXT("unknown collision mode '") + Mode + TEXT("' (none|complex|box|capsule|sphere|convex:N)"));
	Mesh->SetCustomizedCollision(true);
	BS->InvalidatePhysicsData();
	BS->CreatePhysicsMeshes();
	return true;
}

bool DinoImport::ReadNanite(const FJsonObject& O, FMeshNaniteSettings& NS, bool bDefault)
{
	NS.bEnabled = Bool(O, TEXT("nanite"), bDefault);
	const FString Shape = Str(O, TEXT("nanite_shape"), TEXT("none"));
	if (Shape == TEXT("none")) NS.ShapePreservation = ENaniteShapePreservation::None;
	else if (Shape == TEXT("area")) NS.ShapePreservation = ENaniteShapePreservation::PreserveArea;
	else if (Shape == TEXT("voxel")) NS.ShapePreservation = ENaniteShapePreservation::Voxelize;
	else return Fail(TEXT("nanite_shape must be none, area or voxel"));
	if (O.HasField(TEXT("fallback_percent"))) { NS.FallbackTarget = ENaniteFallbackTarget::PercentTriangles; NS.FallbackPercentTriangles = Num(O, TEXT("fallback_percent"), 100) / 100.f; }
	if (O.HasField(TEXT("fallback_error"))) { NS.FallbackTarget = ENaniteFallbackTarget::RelativeError; NS.FallbackRelativeError = Num(O, TEXT("fallback_error"), 1); }
	NS.GenerateFallback = ENaniteGenerateFallback::Enabled;
	NS.KeepPercentTriangles = Num(O, TEXT("keep_percent"), 100) / 100.f;
	NS.TrimRelativeError = Num(O, TEXT("trim_error"), 0);
	NS.bExplicitTangents = Bool(O, TEXT("explicit_tangents"), false);
	NS.bLerpUVs = Bool(O, TEXT("lerp_uvs"), true);
	NS.MaxEdgeLengthFactor = Num(O, TEXT("max_edge_factor"), 0);
	if (O.HasField(TEXT("position_precision"))) NS.PositionPrecision = (int32)Num(O, TEXT("position_precision"), 0);
	NS.DisplacementUVChannel = (int32)Num(O, TEXT("displacement_uv"), 0);
	return true;
}

FString UDinoEditorLibrary::ImportStaticMesh(const FString& File, const FString& AssetPath, const FString& OptionsJson)
{
	using namespace DinoImport;
	const double T0 = FPlatformTime::Seconds();
	TSharedPtr<FJsonObject> O; if (!ParseOptions(OptionsJson, O)) return FString();
	static const TSet<FString> Known = { "materials","nanite","nanite_shape","fallback_percent","fallback_error","keep_percent","trim_error","explicit_tangents","lerp_uvs","max_edge_factor","position_precision",
		"displacement_uv","collision","df_scale","df_two_sided","lumen_cards","lods","full_precision_uv","high_precision_tangents","recompute_tangents","save","phys_material","cpu_access","bounds_extend" };
	if (!CheckKeys(*O, Known)) return FString();
	FDmeshFile D; if (!D.Load(Resolve(File))) { Fail(D.Error); return FString(); }

	struct FLod { TUniquePtr<FDmeshFile> File; float Percent = 100, Screen = 1; };
	TArray<FLod> Lods; Lods.AddDefaulted();
	const TArray<TSharedPtr<FJsonValue>>* JL = nullptr;
	if (O->TryGetArrayField(TEXT("lods"), JL))
		for (const auto& V : *JL)
		{
			const TSharedPtr<FJsonObject> L = V->AsObject(); FLod& X = Lods.AddDefaulted_GetRef();
			X.Screen = Num(*L, TEXT("screen"), FMath::Pow(0.5f, Lods.Num() - 1)); X.Percent = Num(*L, TEXT("percent"), 50);
			if (L->HasField(TEXT("file"))) { X.File = MakeUnique<FDmeshFile>(); if (!X.File->Load(Resolve(L->GetStringField(TEXT("file"))))) { Fail(X.File->Error); return FString(); } }
		}

	bool bNew = false;
	UStaticMesh* Mesh = FindOrCreate<UStaticMesh>(AssetPath, bNew); if (!Mesh) return FString();
	FMeshNaniteSettings NS = Mesh->GetNaniteSettings();
	if (!ReadNanite(*O, NS, true)) return FString();
	if (!bNew) FAssetCompilingManager::Get().FinishCompilationForObjects({ Mesh });
	Mesh->PreEditChange(nullptr);

	// Slots by name: new ones are appended, existing ones keep the material they have unless the options say otherwise.
	TArray<FStaticMaterial> Mats; const TArray<FStaticMaterial> Old = Mesh->GetStaticMaterials();
	auto SlotOf = [&](const FString& Name) -> int32
	{
		for (int32 i = 0; i < Mats.Num(); ++i) if (Mats[i].MaterialSlotName == FName(*Name)) return i;
		UMaterialInterface* M = nullptr;
		for (const FStaticMaterial& S : Old) if (S.MaterialSlotName == FName(*Name)) M = S.MaterialInterface;
		if (UMaterialInterface* W = MaterialFor(*O, Name)) M = W;
		return Mats.Add(FStaticMaterial(M ? M : DefaultMaterial(), FName(*Name), FName(*Name)));
	};
	for (const FString& S : D.Materials) SlotOf(S);

	Mesh->SetNumSourceModels(0);
	Mesh->GetSectionInfoMap().Clear(); Mesh->GetOriginalSectionInfoMap().Clear();
	Mesh->SetNumSourceModels(Lods.Num());
	Mesh->SetAutoComputeLODScreenSize(false);
	int32 Skipped = 0;
	for (int32 L = 0; L < Lods.Num(); ++L)
	{
		FStaticMeshSourceModel& SM = Mesh->GetSourceModel(L);
		SM.ScreenSize.Default = L == 0 ? 1.f : Lods[L].Screen;
		FMeshBuildSettings& B = SM.BuildSettings;
		B.bRecomputeNormals = false; B.bRecomputeTangents = Bool(*O, TEXT("recompute_tangents"), true); B.bUseMikkTSpace = true;
		B.bRemoveDegenerates = true; B.bGenerateLightmapUVs = false; B.bBuildReversedIndexBuffer = false;
		B.bUseFullPrecisionUVs = Bool(*O, TEXT("full_precision_uv"), false);
		B.bUseHighPrecisionTangentBasis = Bool(*O, TEXT("high_precision_tangents"), false);
		B.DistanceFieldResolutionScale = Num(*O, TEXT("df_scale"), 1);
		B.bGenerateDistanceFieldAsIfTwoSided = Bool(*O, TEXT("df_two_sided"), false);
		B.MaxLumenMeshCards = (int32)Num(*O, TEXT("lumen_cards"), 12);
		if (L > 0 && !Lods[L].File) { SM.ReductionSettings.PercentTriangles = Lods[L].Percent / 100.f; SM.ReductionSettings.BaseLODModel = 0; continue; }
		SM.ReductionSettings.PercentTriangles = 1; SM.ReductionSettings.MaxDeviation = 0;
		const FDmeshFile& Src = L == 0 ? D : *Lods[L].File;
		FMeshDescription* MD = Mesh->CreateMeshDescription(L);
		TArray<int32> Used; int32 Skip = 0;
		Src.ToMeshDescription(*MD, false, Used, Skip); Skipped += Skip;
		for (int32 s = 0; s < Used.Num(); ++s)
		{
			FMeshSectionInfo Info; Info.MaterialIndex = SlotOf(Src.Materials[Used[s]]);
			Mesh->GetSectionInfoMap().Set(L, s, Info); Mesh->GetOriginalSectionInfoMap().Set(L, s, Info);
		}
		Mesh->CommitMeshDescription(L);
	}
	Mesh->SetStaticMaterials(Mats);
	Mesh->SetNaniteSettings(NS);
	Mesh->SetLightingGuid(); Mesh->SetLightMapCoordinateIndex(0); Mesh->SetLightMapResolution(4);
	Mesh->SetImportVersion(EImportStaticMeshVersion::LastVersion);
	Mesh->bGenerateMeshDistanceField = true;
	Mesh->bAllowCPUAccess = Bool(*O, TEXT("cpu_access"), false);
	Mesh->bSupportRayTracing = true;
	if (O->HasField(TEXT("bounds_extend"))) { const FVector E(Num(*O, TEXT("bounds_extend"), 0)); Mesh->SetPositiveBoundsExtension(E); Mesh->SetNegativeBoundsExtension(E); }
	const FString Coll = Str(*O, TEXT("collision"), TEXT("complex"));
	const bool bColl = SetupCollision(Mesh, D, Coll);
	if (O->HasField(TEXT("phys_material"))) Mesh->GetBodySetup()->PhysMaterial = LoadObject<UPhysicalMaterial>(nullptr, *O->GetStringField(TEXT("phys_material")));
	Mesh->PostEditChange();
	if (!bColl) return FString();
	return Finish(Mesh, *O, bNew, FString::Printf(TEXT("%d verts, %d tris%s, %d slots, %d LODs, nanite %d, collision %s"), D.NumVerts(), D.NumTris(),
		Skipped ? *FString::Printf(TEXT(" (%d degenerate skipped)"), Skipped) : TEXT(""), Mats.Num(), Lods.Num(), (int)NS.bEnabled, *Coll), T0);
}
