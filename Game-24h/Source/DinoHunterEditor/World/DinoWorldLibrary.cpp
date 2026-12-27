#include "DinoWorldLibrary.h"
#include "Editor.h"
#include "EngineUtils.h"
#include "Landscape.h"
#include "LandscapeInfo.h"
#include "LandscapeEditTypes.h"
#include "LandscapeLayerInfoObject.h"
#include "LandscapeSubsystem.h"
#include "LandscapeDataAccess.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "FileHelpers.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "Materials/MaterialInterface.h"
#include "UObject/SavePackage.h"
#include "World/WorldMap.h"

DEFINE_LOG_CATEGORY_STATIC(LogDinoWorld, Log, All);

namespace
{
	bool ReadNpy(const FString& File, const TCHAR* Type, int32 ItemBytes, TArray<int32>& Shape, TArray64<uint8>& Raw, int64& Start)
	{
		if (!FFileHelper::LoadFileToArray(Raw, *File) || Raw.Num() < 16 || Raw[0] != 0x93) { FFrame::KismetExecutionMessage(*FString::Printf(TEXT("cannot read %s"), *File), ELogVerbosity::Error); return false; }
		const bool V1 = Raw[6] == 1;
		const int64 HeadLen = V1 ? (Raw[8] | (Raw[9] << 8)) : (Raw[8] | (Raw[9] << 8) | (Raw[10] << 16) | ((int64)Raw[11] << 24));
		Start = (V1 ? 10 : 12) + HeadLen;
		FString Head; for (int64 i = V1 ? 10 : 12; i < Start; ++i) Head.AppendChar((TCHAR)Raw[i]);
		if (!Head.Contains(Type) || Head.Contains(TEXT("'fortran_order': True"))) { FFrame::KismetExecutionMessage(*FString::Printf(TEXT("%s: wrong npy type, need %s in C order: %s"), *File, Type, *Head), ELogVerbosity::Error); return false; }
		FString L, R; Head.Split(TEXT("("), nullptr, &R); R.Split(TEXT(")"), &L, nullptr);
		TArray<FString> P; L.ParseIntoArray(P, TEXT(",")); int64 n = ItemBytes;
		for (FString& S : P) { S.TrimStartAndEndInline(); if (S.Len()) { Shape.Add(FCString::Atoi(*S)); n *= Shape.Last(); } }
		if (Raw.Num() < Start + n) { FFrame::KismetExecutionMessage(*FString::Printf(TEXT("%s is cut short"), *File), ELogVerbosity::Error); return false; }
		return true;
	}

	template <class T> T* FindOrMake(const FString& Path)
	{
		if (T* A = LoadObject<T>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) return A;
		UPackage* P = CreatePackage(*Path);
		T* A = NewObject<T>(P, *FPaths::GetBaseFilename(Path), RF_Public | RF_Standalone);
		FAssetRegistryModule::AssetCreated(A); P->MarkPackageDirty();
		return A;
	}

	void SaveAsset(UObject* A)
	{
		UPackage* P = A->GetOutermost(); FSavePackageArgs Args; Args.TopLevelFlags = RF_Public | RF_Standalone;
		UPackage::SavePackage(P, A, *FPackageName::LongPackageNameToFilename(P->GetName(), FPackageName::GetAssetPackageExtension()), Args);
	}
}

ALandscape* UDinoWorldLibrary::BuildLandscape(const FString& HeightNpy, const FString& LayersNpy, const TArray<FString>& LayerNames, float StepCm, UMaterialInterface* Material, bool bNanite)
{
	UWorld* World = GEditor->GetEditorWorldContext().World();
	TArray<int32> S, SL; TArray64<uint8> RawH, RawL; int64 PH = 0, PL = 0;
	if (!ReadNpy(HeightNpy, TEXT("<f4"), 4, S, RawH, PH) || !ReadNpy(LayersNpy, TEXT("|u1"), 1, SL, RawL, PL)) return nullptr;
	if (S.Num() != 2 || S[0] != S[1] || SL.Num() != 3 || SL[0] != LayerNames.Num() || SL[1] != S[0] || SL[2] != S[1] || (S[0] - 1) % 126 != 0)
	{
		FFrame::KismetExecutionMessage(TEXT("height must be square with 126*k+1 samples, layers must fit it"), ELogVerbosity::Error); return nullptr;
	}
	const int32 N = S[0]; const float* Hm = (const float*)(RawH.GetData() + PH);
	float Lo = 1e9f, Hi = -1e9f;
	for (int64 i = 0; i < (int64)N * N; ++i) { Lo = FMath::Min(Lo, Hm[i]); Hi = FMath::Max(Hi, Hm[i]); }
	Lo -= 1.f; Hi += 1.f;
	// world z = Z0 + (v - 32768) / 128 * ScaleZ: the 65535 steps are spread over exactly the height range of the map
	const double ScaleZ = (Hi - Lo) * 100.0 * 128.0 / 65535.0, Z0 = Lo * 100.0 + 32768.0 / 128.0 * ScaleZ;
	TArray<uint16> Height; Height.SetNumUninitialized((int64)N * N);
	for (int32 X = 0; X < N; ++X) for (int32 Y = 0; Y < N; ++Y) Height[Y * N + X] = (uint16)FMath::Clamp(FMath::RoundToInt((Hm[(int64)X * N + Y] - Lo) / (Hi - Lo) * 65535.0), 0, 65535);

	// physical materials: surface types 1.. are named in Config/DefaultEngine.ini
	static const TMap<FString, TPair<FString, int32>> Phys = { {"ForestFloor", {"Dirt", 1}}, {"Mud", {"Mud", 2}}, {"Moss", {"Moss", 3}}, {"Grass", {"Grass", 4}}, {"Gravel", {"Gravel", 5}}, {"Rock", {"Rock", 6}}, {"LakeBed", {"Silt", 9}} };
	TArray<FLandscapeImportLayerInfo> Infos;
	for (int32 l = 0; l < LayerNames.Num(); ++l)
	{
		const TPair<FString, int32> Ph = Phys.FindRef(LayerNames[l]);
		UPhysicalMaterial* PM = FindOrMake<UPhysicalMaterial>(TEXT("/Game/World/Phys/PM_") + (Ph.Key.Len() ? Ph.Key : LayerNames[l]));
		PM->SurfaceType = TEnumAsByte<EPhysicalSurface>(Ph.Value); PM->Friction = 0.9f; PM->Restitution = 0.05f; PM->MarkPackageDirty(); SaveAsset(PM);
		ULandscapeLayerInfoObject* LI = FindOrMake<ULandscapeLayerInfoObject>(TEXT("/Game/World/Layers/LI_") + LayerNames[l]);
		LI->SetLayerName(FName(*LayerNames[l]), false); LI->SetPhysicalMaterial(PM, false); LI->SetBlendMethod(ELandscapeTargetLayerBlendMethod::FinalWeightBlending, false);
		LI->MarkPackageDirty(); SaveAsset(LI);
		FLandscapeImportLayerInfo I{ FName(*LayerNames[l]) }; I.LayerInfo = LI; I.LayerData.SetNumUninitialized((int64)N * N);
		const uint8* D = RawL.GetData() + PL + (int64)l * N * N;
		for (int32 X = 0; X < N; ++X) for (int32 Y = 0; Y < N; ++Y) I.LayerData[Y * N + X] = D[(int64)X * N + Y];
		Infos.Add(MoveTemp(I));
	}
	RawL.Empty();

	for (TActorIterator<ALandscape> It(World); It; ++It)
	{
		if (!Material) Material = It->LandscapeMaterial;
		World->EditorDestroyActor(*It, true);
	}
	const double Half = (N - 1) * 0.5 * StepCm;
	ALandscape* L = World->SpawnActor<ALandscape>(FVector(-Half, -Half, Z0), FRotator::ZeroRotator);
	L->LandscapeMaterial = Material;
	L->SetActorRelativeScale3D(FVector(StepCm, StepCm, ScaleZ));
	L->StaticLightingLOD = 0;
	FindFProperty<FBoolProperty>(ALandscapeProxy::StaticClass(), TEXT("bEnableNanite"))->SetPropertyValue_InContainer(L, bNanite);
	L->CollisionMipLevel = 0; L->SimpleCollisionMipLevel = 0;
	L->bUsedForNavigation = false;
	TMap<FGuid, TArray<uint16>> HD; HD.Add(FGuid(), MoveTemp(Height));
	TMap<FGuid, TArray<FLandscapeImportLayerInfo>> LD; LD.Add(FGuid(), MoveTemp(Infos));
	L->Import(FGuid::NewGuid(), 0, 0, N - 1, N - 1, 2, 63, HD, TEXT(""), LD, ELandscapeImportAlphamapType::Additive, TArrayView<const FLandscapeLayer>());
	ULandscapeInfo* Info = L->GetLandscapeInfo();
	Info->UpdateLayerInfoMap(L);
	for (const FLandscapeImportLayerInfo& I : LD[FGuid()])
	{
		if (!L->HasTargetLayer(I.LayerName)) L->AddTargetLayer(I.LayerName, FLandscapeTargetLayerSettings(I.LayerInfo));
		const int32 k = Info->GetLayerInfoIndex(I.LayerName); if (k != INDEX_NONE) Info->Layers[k].LayerInfoObj = I.LayerInfo;
	}
	L->SetActorLabel(TEXT("Reserve_Landscape"));
	L->ForceLayersFullUpdate();
	L->MarkPackageDirty();
	UE_LOG(LogDinoWorld, Log, TEXT("landscape %dx%d, z %.2f..%.2f m, scale z %.5f, origin z %.2f"), N, N, Lo, Hi, ScaleZ, Z0);
	return L;
}

bool UDinoWorldLibrary::IsLandscapeReady(ALandscape* L)
{
	if (!L) return true;
	if (L->IsNaniteEnabled() && !L->IsNaniteMeshUpToDate()) { L->UpdateNaniteRepresentation(nullptr); return L->IsNaniteMeshUpToDate(); }
	return true;
}

TArray<FVector2D> UDinoWorldLibrary::TraceGround(ALandscape* L, const TArray<FVector2D>& Points)
{
	TArray<FVector2D> R; if (!L) return R;
	FCollisionQueryParams Q; Q.bTraceComplex = true; Q.bReturnPhysicalMaterial = true;
	for (const FVector2D& P : Points)
	{
		FHitResult H; TArray<FHitResult> Hits; FVector2D V(-1e9, -1);
		L->GetWorld()->LineTraceMultiByObjectType(Hits, FVector(P, 200000), FVector(P, -20000), FCollisionObjectQueryParams(ECC_WorldStatic), Q);
		for (const FHitResult& X : Hits) if (X.GetActor() == L) { V = FVector2D(X.ImpactPoint.Z, X.PhysMaterial.IsValid() ? (double)X.PhysMaterial->SurfaceType : -1.0); break; }
		R.Add(V);
	}
	return R;
}

TArray<FString> UDinoWorldLibrary::QueryWorldMap(const TArray<FVector2D>& Points, bool bReload)
{
	TArray<FString> R; UWorldMapSubsystem* M = UWorldMapSubsystem::Get(); if (!M) return R;
	if (bReload || !M->IsLoaded()) M->Load(FPaths::ProjectContentDir() / TEXT("Data/world.bin"));
	for (const FVector2D& P : Points)
	{
		const FWorldWater W = M->WaterAt(P);
		R.Add(FString::Printf(TEXT("%.1f %.1f %.2f %.2f %.2f %d %d %.1f %.1f %.3f"), P.X, P.Y, M->HeightAt(P), W.bWater ? W.SurfaceZ : -1e6f, W.Depth, (int32)M->SurfaceAt(P), (int32)M->ZoneAt(P), M->TrailDistance(P), M->ShoreDistance(P), M->CanopyAt(P)));
	}
	FRandomStream Rng(1); FVector V;
	for (int32 z = 0; z < 9; ++z) R.Add(M->RandomPointInZone((EWorldZone)z, Rng, V) ? FString::Printf(TEXT("zone %d %.0f %.0f %.0f now %d"), z, V.X, V.Y, V.Z, (int32)M->ZoneAt(FVector2D(V))) : FString::Printf(TEXT("zone %d none"), z));
	V = M->NearestShorePoint(FVector2D(15000, -95000)); R.Add(FString::Printf(TEXT("shore %.0f %.0f %.0f left %.0f"), V.X, V.Y, V.Z, M->ShoreDistance(FVector2D(V))));
	return R;
}
