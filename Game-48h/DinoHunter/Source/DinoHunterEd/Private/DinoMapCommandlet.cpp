#include "DinoMapCommandlet.h"
#include "DinoTypes.h"
#include "Editor.h"
#include "Engine/World.h"
#include "Factories/WorldFactory.h"
#include "GameFramework/PlayerStart.h"
#include "GameFramework/WorldSettings.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformMemory.h"
#include "Landscape.h"
#include "LandscapeEditTypes.h"
#include "LandscapeInfo.h"
#include "LandscapeNaniteComponent.h"
#include "LandscapeSubsystem.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Misc/ScopeExit.h"
#include "UObject/StrongObjectPtr.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"
#include "UObject/UnrealType.h"

namespace
{
	template <typename TProp, typename TVal>
	void SetProxyProp(ALandscapeProxy* Proxy, const TCHAR* Name, TVal Value)
	{
		TProp* Prop = FindFProperty<TProp>(ALandscapeProxy::StaticClass(), Name);
		checkf(Prop, TEXT("no landscape property %s"), Name);
		Prop->SetPropertyValue_InContainer(Proxy, Value);
	}

	void ReportMemory(const TCHAR* Where, double T0)
	{
		const FPlatformMemoryStats M = FPlatformMemory::GetStats();
		UE_LOG(LogDino, Display, TEXT("%s: %.0f s, memory %.1f GB (peak %.1f)"), Where, FPlatformTime::Seconds() - T0, M.UsedPhysical / 1073741824.0, M.PeakUsedPhysical / 1073741824.0);
	}
}

UDinoMapCommandlet::UDinoMapCommandlet()
{
	IsClient = false;
	IsServer = false;
	IsEditor = true;
	LogToConsole = true;
	UseCommandletResultAsExitCode = true;
}

int32 UDinoMapCommandlet::Main(const FString& Params)
{
	const double T0 = FPlatformTime::Seconds();
	FString Root, Dir, PkgName = TEXT("/Game/Maps/Reserve"), MatPath = TEXT("/Game/World/M_Ground");
	if (!FParse::Value(*Params, TEXT("GameRoot="), Root, false)) Root = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT(".."));
	if (!FParse::Value(*Params, TEXT("World="), Dir, false)) Dir = FPaths::ProjectContentDir() / TEXT("WorldData");
	else if (FPaths::IsRelative(Dir)) Dir = Root / Dir;
	FParse::Value(*Params, TEXT("Map="), PkgName, false);
	FParse::Value(*Params, TEXT("Material="), MatPath, false);
	int32 NaniteLod = 0;
	FParse::Value(*Params, TEXT("NaniteLod="), NaniteLod);

	// 1. Description and heights.
	FString Text;
	TSharedPtr<FJsonObject> J;
	if (!FFileHelper::LoadFileToString(Text, *(Dir / TEXT("world.json"))) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J)
	{
		UE_LOG(LogDino, Error, TEXT("cannot read %s/world.json"), *Dir);
		return 1;
	}
	const int32 Size = J->GetIntegerField(TEXT("height_res"));
	const double Step = J->GetNumberField(TEXT("height_step_cm")), HScale = J->GetNumberField(TEXT("height_scale_cm")), HOffset = J->GetNumberField(TEXT("height_offset_cm"));
	// 4065 = 16 x 2 x 127 + 1; the smaller sizes are for quick tests.
	int32 Sub = 0, Comps = 0;
	const int32 Num = 2;
	for (int32 S : { 127, 63 }) if (!Sub && (Size - 1) % (S * Num) == 0) { Sub = S; Comps = (Size - 1) / (S * Num); }
	if (!Sub) { UE_LOG(LogDino, Error, TEXT("height_res %d does not fit landscape components"), Size); return 1; }
	TArray64<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *(Dir / TEXT("height.r16"))) || Bytes.Num() != (int64)Size * Size * 2)
	{
		UE_LOG(LogDino, Error, TEXT("height.r16: %lld bytes, expected %lld"), Bytes.Num(), (int64)Size * Size * 2);
		return 1;
	}
	TArray<uint16> Heights;
	Heights.SetNumUninitialized(Size * Size);
	FMemory::Memcpy(Heights.GetData(), Bytes.GetData(), Bytes.Num());
	Bytes.Empty();
	UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, *MatPath);
	if (!Mat) { UE_LOG(LogDino, Error, TEXT("no material %s"), *MatPath); return 2; }

	// 2. A new empty world. The old file goes first: a half-loaded package cannot be saved over.
	const FString MapFile = FPackageName::LongPackageNameToFilename(PkgName, FPackageName::GetMapPackageExtension());
	const FString Tmp = MapFile + TEXT(".old");
	if (IFileManager::Get().FileExists(*MapFile)) IFileManager::Get().Move(*Tmp, *MapFile, true, true);
	bool bCommitted = false;
	ON_SCOPE_EXIT
	{
		if (!bCommitted && IFileManager::Get().FileExists(*Tmp))
			IFileManager::Get().Move(*MapFile, *Tmp, true, true);
	};
	TStrongObjectPtr<UWorld> Previous(GEditor->GetEditorWorldContext().World());
	UPackage* Pkg = CreatePackage(*PkgName);
	UWorldFactory* Factory = NewObject<UWorldFactory>();
	Factory->WorldType = EWorldType::Editor;
	Factory->bInformEngineOfWorld = true;
	Factory->bCreateWorldPartition = false;
	UWorld* World = CastChecked<UWorld>(Factory->FactoryCreateNew(UWorld::StaticClass(), Pkg, FName(*FPackageName::GetShortName(PkgName)), RF_Public | RF_Standalone, nullptr, GWarn));
	World->AddToRoot();
	GEditor->GetEditorWorldContext().SetCurrentWorld(World);
	GWorld = World;
	ON_SCOPE_EXIT
	{
		GEditor->GetEditorWorldContext().SetCurrentWorld(Previous.Get());
		GWorld = Previous.Get();
		World->DestroyWorld(true);
	};
	World->UpdateWorldComponents(true, true);
	AWorldSettings* WS = World->GetWorldSettings();
	WS->bForceNoPrecomputedLighting = true;
	WS->KillZ = -200000.f;

	// 3. Landscape: WorldZ = ActorZ + (H - 32768) / 128 * ScaleZ must equal raw * HScale + HOffset.
	// The engine builds all Nanite meshes of one landscape at the same time, 33 million triangles at once. Several smaller
	// landscapes that share their border samples are built one after another and need a fraction of the memory.
	int32 Split = 2;
	FParse::Value(*Params, TEXT("Split="), Split);
	if (Comps % Split) { UE_LOG(LogDino, Error, TEXT("%d components cannot be split by %d"), Comps, Split); return 1; }
	const FVector Scale(Step, Step, HScale * 128.0);
	const FVector Loc(-0.5 * (Size - 1) * Step, -0.5 * (Size - 1) * Step, HOffset + 32768.0 * HScale);
	if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(TEXT("landscape.NaniteExportCacheMaxQuadCount"))) V->Set(0);

	double PX = 44000.0, PY = -9000.0;
	const TSharedPtr<FJsonObject>* Places = nullptr;
	const TArray<TSharedPtr<FJsonValue>>* CampPos = nullptr;
	if (J->TryGetObjectField(TEXT("places"), Places) && (*Places)->TryGetArrayField(TEXT("Camp"), CampPos)) { PX = (*CampPos)[0]->AsNumber(); PY = (*CampPos)[1]->AsNumber(); }
	const int32 CX = FMath::Clamp((int32)((PX - Loc.X) / Step), 0, Size - 1), CY = FMath::Clamp((int32)((PY - Loc.Y) / Step), 0, Size - 1);
	World->SpawnActor<APlayerStart>(FVector(PX, PY, Heights[CY * Size + CX] * HScale + HOffset + 100.0), FRotator::ZeroRotator);

	const int32 Part = (Size - 1) / Split, PartSize = Part + 1;
	TArray<ALandscape*> Lands;
	int32 Slots = 0;
	for (int32 TY = 0; TY < Split; ++TY)
	{
		for (int32 TX = 0; TX < Split; ++TX)
		{
			ALandscape* L = World->SpawnActor<ALandscape>(Loc + FVector(TX * Part * Step, TY * Part * Step, 0.0), FRotator::ZeroRotator);
			L->SetActorRelativeScale3D(Scale);
			L->LandscapeMaterial = Mat;
			L->CollisionMipLevel = 0;
			L->SimpleCollisionMipLevel = 0;
			L->bUsedForNavigation = false;
			SetProxyProp<FBoolProperty>(L, TEXT("bEnableNanite"), true);
			SetProxyProp<FIntProperty>(L, TEXT("NanitePositionPrecision"), 1);
			SetProxyProp<FIntProperty>(L, TEXT("NaniteLODIndex"), NaniteLod);
			TArray<uint16> H;
			H.SetNumUninitialized(PartSize * PartSize);
			for (int32 Y = 0; Y < PartSize; ++Y) FMemory::Memcpy(&H[Y * PartSize], &Heights[(TY * Part + Y) * Size + TX * Part], PartSize * sizeof(uint16));
			TMap<FGuid, TArray<uint16>> HeightMap;
			HeightMap.Add(FGuid(), MoveTemp(H));
			TMap<FGuid, TArray<FLandscapeImportLayerInfo>> LayerMap;
			LayerMap.Add(FGuid(), TArray<FLandscapeImportLayerInfo>());
			L->Import(FGuid::NewGuid(), 0, 0, Part, Part, Num, Sub, HeightMap, TEXT(""), LayerMap, ELandscapeImportAlphamapType::Additive, TArrayView<const FLandscapeLayer>());
			HeightMap.Empty();
			ReportMemory(TEXT("landscape imported"), T0);

			// 4. Nanite, blocking. Every slot gets the same material: 256 instances would be 256 raster and shading bins.
			ALandscapeProxy* Proxy = L;
			World->GetSubsystem<ULandscapeSubsystem>()->BuildNanite(UE::Landscape::EBuildFlags::WriteFinalLog, MakeArrayView(&Proxy, 1));
			TArray<ULandscapeNaniteComponent*> Nc;
			L->GetComponents(Nc);
			if (!L->IsNaniteMeshUpToDate() || !Nc.Num()) { UE_LOG(LogDino, Error, TEXT("the Nanite landscape was not built (%d components)"), Nc.Num()); return 3; }
			for (ULandscapeNaniteComponent* C : Nc) for (int32 i = 0; i < C->GetNumMaterials(); ++i, ++Slots) C->SetMaterial(i, Mat);
			Lands.Add(L);
			CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
			ReportMemory(TEXT("Nanite built"), T0);
		}
	}

	// 5. Save. Saving may rebuild Nanite when its hash changed, so look at the slots once more afterwards.
	Pkg->MarkPackageDirty();
	FSavePackageArgs Args;
	Args.TopLevelFlags = RF_Public | RF_Standalone;
	const bool bSaved = GEditor->SavePackage(Pkg, World, *MapFile, Args);
	int32 Wrong = 0;
	int32 Meshes = 0;
	for (ALandscape* L : Lands)
	{
		TArray<ULandscapeNaniteComponent*> Nc;
		L->GetComponents(Nc);
		Meshes += Nc.Num();
		for (ULandscapeNaniteComponent* C : Nc) for (int32 i = 0; i < C->GetNumMaterials(); ++i) Wrong += C->GetMaterial(i) != Mat;
	}
	if (!bSaved) { UE_LOG(LogDino, Error, TEXT("cannot save %s"), *MapFile); IFileManager::Get().Move(*MapFile, *Tmp, true, true); return 4; }
	bCommitted = Wrong == 0;
	if (bCommitted) IFileManager::Get().Delete(*Tmp, false, true, true);
	ReportMemory(TEXT("saved"), T0);
	UE_LOG(LogDino, Display, TEXT("map %s: %d samples in %d landscapes, ScaleZ %.3f, origin Z %.2f, %d Nanite meshes, %d slots (%d wrong), file %.0f MB"),
		*PkgName, Size, Lands.Num(), Scale.Z, Loc.Z, Meshes, Slots, Wrong, IFileManager::Get().FileSize(*MapFile) / 1048576.0);
	return Wrong ? 5 : 0;
}
