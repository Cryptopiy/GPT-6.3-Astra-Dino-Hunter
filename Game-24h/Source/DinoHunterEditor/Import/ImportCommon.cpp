#include "Import/ImportCommon.h"
#include "EditorAssetLibrary.h"
#include "Materials/Material.h"
#include "MaterialDomain.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/Stack.h"

DEFINE_LOG_CATEGORY(LogDinoImport);

bool DinoImport::Fail(const FString& M)
{
	FFrame::KismetExecutionMessage(*(TEXT("DinoImport: ") + M), ELogVerbosity::Error);
	return false;
}

bool DinoImport::ParseOptions(const FString& Json, TSharedPtr<FJsonObject>& Out)
{
	const FString S = Json.TrimStartAndEnd();
	if (S.IsEmpty()) { Out = MakeShared<FJsonObject>(); return true; }
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(S), Out) || !Out) return Fail(TEXT("the options are not a valid json object: ") + Json.Left(200));
	return true;
}

bool DinoImport::CheckKeys(const FJsonObject& O, const TSet<FString>& Known)
{
	for (const auto& KV : O.Values) if (!Known.Contains(FString(*KV.Key)))
	{
		TArray<FString> K = Known.Array(); K.Sort();
		return Fail(FString::Printf(TEXT("unknown option '%s'. Known: %s"), *FString(*KV.Key), *FString::Join(K, TEXT(", "))));
	}
	return true;
}

FString DinoImport::Resolve(const FString& File)
{
	if (!FPaths::IsRelative(File)) return File;
	FString R = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()); int32 i = R.Find(TEXT("/Work/sb/"));
	if (i != INDEX_NONE) R = R.Left(i + 1);
	return R / File;
}

bool DinoImport::Bool(const FJsonObject& O, const TCHAR* K, bool Def) { bool V = Def; O.TryGetBoolField(K, V); return V; }
float DinoImport::Num(const FJsonObject& O, const TCHAR* K, float Def) { double V = Def; O.TryGetNumberField(K, V); return (float)V; }
FString DinoImport::Str(const FJsonObject& O, const TCHAR* K, const TCHAR* Def) { FString V = Def; O.TryGetStringField(K, V); return V; }
UMaterialInterface* DinoImport::DefaultMaterial() { return UMaterial::GetDefaultMaterial(MD_Surface); }

UMaterialInterface* DinoImport::MaterialFor(const FJsonObject& O, const FString& Slot)
{
	const TSharedPtr<FJsonObject>* M = nullptr; FString Path;
	if (!O.TryGetObjectField(TEXT("materials"), M) || !((*M)->TryGetStringField(*Slot, Path) || (*M)->TryGetStringField(TEXT("*"), Path)) || Path.IsEmpty()) return nullptr;
	UMaterialInterface* R = LoadObject<UMaterialInterface>(nullptr, *Path);
	if (!R) UE_LOG(LogDinoImport, Warning, TEXT("material %s for slot %s does not exist"), *Path, *Slot);
	return R;
}

FString DinoImport::Finish(UObject* A, const FJsonObject& O, bool bNew, const FString& What, double T0)
{
	A->MarkPackageDirty();
	if (bNew) FAssetRegistryModule::AssetCreated(A);
	if (Bool(O, TEXT("save"), true) && !UEditorAssetLibrary::SaveLoadedAsset(A, false)) { Fail(TEXT("could not save ") + A->GetPathName()); return FString(); }
	UE_LOG(LogDinoImport, Display, TEXT("%s %s: %s, %.1f s"), bNew ? TEXT("created") : TEXT("updated"), *A->GetPathName(), *What, FPlatformTime::Seconds() - T0);
	return A->GetPathName();
}
