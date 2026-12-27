// Builds assets from manifests written by our Python tools. Format: Docs/ASSETS.md
//   -run=DinoImport -Manifest=Assets/a/import.json[+Assets/b/import.json] [-Only=substring] [-Force] [-NoCheck]
#pragma once

#include "Commandlets/Commandlet.h"
#include "Dom/JsonObject.h"
#include "DinoImportCommandlet.generated.h"

class UMaterial;
class UMaterialInterface;

UCLASS()
class UDinoImportCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	UDinoImportCommandlet();
	virtual int32 Main(const FString& Params) override;
};

/** Raw arrays written by Tools/dmesh.py. */
struct FDinoMeshFile
{
	bool Load(const FString& File);
	TSharedPtr<FJsonObject> Header;
	TArray64<uint8> Bytes;
	/** Returns a pointer to the array or null. */
	template <typename T> const T* Get(const TCHAR* Name, int64& OutNum) const { return reinterpret_cast<const T*>(Find(Name, sizeof(T), OutNum)); }
	const uint8* Find(const TCHAR* Name, int32 ElemSize, int64& OutNum) const;
	TArray<FName> Slots;
};

namespace DinoImport
{
	extern FString Root;                                                   // game folder (the one with TASK.md)
	FString Abs(const FString& Path);
	UObject* OpenAsset(UClass* Class, const FString& Path, bool& bNew);    // loads or creates /Game/... asset
	bool Save(UObject* Asset);
	bool SetProps(UObject* Obj, const TSharedPtr<FJsonObject>& Props);
	UMaterialInterface* Material(const FString& Path);

	UObject* BuildTexture(const TSharedPtr<FJsonObject>& J);
	UObject* BuildStaticMesh(const TSharedPtr<FJsonObject>& J);
	UObject* BuildSkeletalMesh(const TSharedPtr<FJsonObject>& J);          // DinoImportSkeletal.cpp
	UObject* BuildTreePart(const TSharedPtr<FJsonObject>& J);              // DinoImportTree.cpp
	UObject* BuildTree(const TSharedPtr<FJsonObject>& J);
	UObject* BuildMaterial(const TSharedPtr<FJsonObject>& J);
	UObject* BuildInstance(const TSharedPtr<FJsonObject>& J);
	UObject* BuildCollection(const TSharedPtr<FJsonObject>& J);
	UObject* BuildSound(const TSharedPtr<FJsonObject>& J);
	UObject* BuildObject(const TSharedPtr<FJsonObject>& J);
	bool CheckMaterial(UMaterialInterface* M);
}
