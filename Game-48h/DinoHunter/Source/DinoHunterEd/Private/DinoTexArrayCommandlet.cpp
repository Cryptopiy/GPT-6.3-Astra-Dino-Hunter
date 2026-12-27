#include "DinoMapCommandlet.h"
#include "DinoTypes.h"
#include "AssetCompilingManager.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Engine/Texture2DArray.h"
#include "Engine/TextureRenderTarget2D.h"
#include "ImageUtils.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/SavePackage.h"

namespace
{
	template <class T>
	T* OpenOrCreate(const FString& Path)
	{
		const FString Name = FPackageName::GetShortName(Path);
		if (T* Old = LoadObject<T>(nullptr, *(Path + TEXT(".") + Name), nullptr, LOAD_NoWarn | LOAD_Quiet)) return Old;
		UPackage* P = CreatePackage(*Path);
		P->FullyLoad();
		T* O = NewObject<T>(P, *Name, RF_Public | RF_Standalone);
		FAssetRegistryModule::AssetCreated(O);
		return O;
	}

	bool SaveIt(UObject* A)
	{
		UPackage* P = A->GetOutermost();
		P->MarkPackageDirty();
		FSavePackageArgs Args;
		Args.TopLevelFlags = RF_Public | RF_Standalone;
		return UPackage::SavePackage(P, A, *FPackageName::LongPackageNameToFilename(P->GetName(), FPackageName::GetAssetPackageExtension()), Args);
	}
}

UDinoTexArrayCommandlet::UDinoTexArrayCommandlet()
{
	IsClient = false;
	IsServer = false;
	IsEditor = true;
	LogToConsole = true;
	UseCommandletResultAsExitCode = true;
}

int32 UDinoTexArrayCommandlet::Main(const FString& Params)
{
	FString Root, Man, Only, Text;
	if (!FParse::Value(*Params, TEXT("GameRoot="), Root, false)) Root = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT(".."));
	FParse::Value(*Params, TEXT("Manifest="), Man, false);
	FParse::Value(*Params, TEXT("Only="), Only, false);
	if (FPaths::IsRelative(Man)) Man = Root / Man;
	TSharedPtr<FJsonObject> J;
	if (!FFileHelper::LoadFileToString(Text, *Man) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J)
	{
		UE_LOG(LogDino, Error, TEXT("cannot read manifest %s"), *Man);
		return 2;
	}
	TArray<FString> OnlyList;
	Only.ParseIntoArray(OnlyList, TEXT(","));
	auto Wanted = [&](const FString& P) { return !OnlyList.Num() || OnlyList.ContainsByPredicate([&](const FString& S) { return P.Contains(S); }); };
	int32 Errors = 0;
	const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
	if (J->TryGetArrayField(TEXT("arrays"), List))
	{
		for (const TSharedPtr<FJsonValue>& V : *List)
		{
			const TSharedPtr<FJsonObject> A = V->AsObject();
			const FString Path = A->GetStringField(TEXT("path")), Kind = A->GetStringField(TEXT("kind"));
			if (!Wanted(Path)) continue;
			const bool bGray = Kind == TEXT("gray");
			const TArray<TSharedPtr<FJsonValue>>& Slices = A->GetArrayField(TEXT("slices"));
			TArray64<uint8> Data;
			int32 SX = 0, SY = 0;
			bool bOk = true;
			for (const TSharedPtr<FJsonValue>& S : Slices)
			{
				FImage Raw, Img;
				const FString File = Root / S->AsString();
				if (!FImageUtils::LoadImage(*File, Raw)) { UE_LOG(LogDino, Error, TEXT("cannot read %s"), *File); bOk = false; break; }
				Raw.CopyTo(Img, bGray ? ERawImageFormat::G8 : ERawImageFormat::BGRA8, Raw.GammaSpace);
				if (!SX) { SX = Img.SizeX; SY = Img.SizeY; }
				if (Img.SizeX != SX || Img.SizeY != SY) { UE_LOG(LogDino, Error, TEXT("%s: %dx%d, expected %dx%d"), *File, Img.SizeX, Img.SizeY, SX, SY); bOk = false; break; }
				Data.Append(Img.RawData);
			}
			if (!bOk) { ++Errors; continue; }
			UTexture2DArray* T = OpenOrCreate<UTexture2DArray>(Path);
			T->PreEditChange(nullptr);
			T->bSourceGeneratedFromSourceTexturesArray = false;
			T->SourceTextures.Reset();
			T->Source.Init(SX, SY, Slices.Num(), 1, bGray ? TSF_G8 : TSF_BGRA8, Data.GetData());
			T->SRGB = Kind == TEXT("color");
			T->CompressionSettings = bGray ? TC_Alpha : TC_BC7;
			T->MipGenSettings = TMGS_FromTextureGroup;
			T->LODGroup = Kind == TEXT("color") ? TEXTUREGROUP_World : TEXTUREGROUP_WorldNormalMap;
			T->AddressX = T->AddressY = T->AddressZ = TA_Wrap;
			T->VirtualTextureStreaming = false;
			T->PostEditChange();
			FAssetCompilingManager::Get().FinishAllCompilation();
			if (!SaveIt(T)) ++Errors;
			UE_LOG(LogDino, Display, TEXT("array %s: %d x %d x %d, format %s, %d mips"), *Path, T->GetSizeX(), T->GetSizeY(), T->GetArraySize(), GetPixelFormatString(T->GetPixelFormat()), T->GetNumMips());
		}
	}
	if (J->TryGetArrayField(TEXT("targets"), List))
	{
		for (const TSharedPtr<FJsonValue>& V : *List)
		{
			const TSharedPtr<FJsonObject> A = V->AsObject();
			const FString Path = A->GetStringField(TEXT("path"));
			if (!Wanted(Path)) continue;
			const int32 Size = A->GetIntegerField(TEXT("size"));
			UTextureRenderTarget2D* T = OpenOrCreate<UTextureRenderTarget2D>(Path);
			T->PreEditChange(nullptr);
			T->RenderTargetFormat = RTF_RGBA16f;
			T->ClearColor = FLinearColor(0.f, 0.f, 0.f, 0.f);
			T->AddressX = T->AddressY = TA_Clamp;
			T->bAutoGenerateMips = false;
			T->bCanCreateUAV = true;
			T->InitAutoFormat(Size, Size);
			T->PostEditChange();
			if (!SaveIt(T)) ++Errors;
			UE_LOG(LogDino, Display, TEXT("render target %s: %d"), *Path, Size);
		}
	}
	return Errors ? 1 : 0;
}
