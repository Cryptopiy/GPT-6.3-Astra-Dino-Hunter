#pragma once
#include "CoreMinimal.h"
#include "Dom/JsonObject.h"
#include "Engine/EngineTypes.h"
#include "UObject/Package.h"
#include "Misc/PackageName.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Materials/MaterialInterface.h"

DECLARE_LOG_CATEGORY_EXTERN(LogDinoImport, Log, All);

namespace DinoImport
{
	/** Raises a Python exception in the calling script and logs an error. Always returns false. */
	bool Fail(const FString& Message);
	bool ParseOptions(const FString& Json, TSharedPtr<FJsonObject>& Out);
	bool CheckKeys(const FJsonObject& O, const TSet<FString>& Known);
	/** Relative paths start at the game folder (also from a sandbox). */
	FString Resolve(const FString& File);
	bool Bool(const FJsonObject& O, const TCHAR* K, bool Def);
	float Num(const FJsonObject& O, const TCHAR* K, float Def);
	FString Str(const FJsonObject& O, const TCHAR* K, const TCHAR* Def);
	UMaterialInterface* MaterialFor(const FJsonObject& O, const FString& Slot);
	UMaterialInterface* DefaultMaterial();
	bool ReadNanite(const FJsonObject& O, struct FMeshNaniteSettings& NS, bool bDefault);
	/** Marks dirty, saves (unless "save": false), logs, returns the path. */
	FString Finish(UObject* Asset, const FJsonObject& O, bool bNew, const FString& What, double T0);

	template <class T> T* FindOrCreate(const FString& Path, bool& bNew)
	{
		const FString Pkg = FPackageName::ObjectPathToPackageName(Path), Name = FPackageName::GetShortName(Pkg);
		if (!FPackageName::IsValidLongPackageName(Pkg)) { Fail(TEXT("bad asset path: ") + Path); return nullptr; }
		UObject* Any = StaticLoadObject(UObject::StaticClass(), nullptr, *(Pkg + TEXT(".") + Name), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (Any)
		{
			T* R = Cast<T>(Any); bNew = false;
			if (!R) Fail(FString::Printf(TEXT("%s exists and is a %s, not a %s"), *Pkg, *Any->GetClass()->GetName(), *T::StaticClass()->GetName()));
			return R;
		}
		bNew = true;
		UPackage* P = CreatePackage(*Pkg); P->FullyLoad();
		return NewObject<T>(P, *Name, RF_Public | RF_Standalone | RF_Transactional);
	}
}
