#include "DinoImportCommandlet.h"
#include "DinoTypes.h"
#include "AssetCompilingManager.h"
#include "AssetImportTask.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetToolsModule.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/VolumeTexture.h"
#include "Factories/SoundFactory.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformFileManager.h"
#include "ImageUtils.h"
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionCollectionParameter.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "Materials/MaterialExpressionTextureObjectParameter.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "Materials/MaterialInstanceConstant.h"
#include "Materials/MaterialParameterCollection.h"
#include "MaterialShared.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "PhysicsEngine/BodySetup.h"
#include "RHIGlobals.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "ShaderCompiler.h"
#include "MaterialShaderPrecompileMode.h"
#include "Sound/SoundWave.h"
#include "StaticMeshAttributes.h"
#include "StaticMeshOperations.h"
#include "UObject/Linker.h"
#include "UObject/SavePackage.h"

namespace DinoImport
{
	FString Root;
	int32 Errors = 0;

	void Fail(const FString& Text)
	{
		++Errors;
		UE_LOG(LogDino, Error, TEXT("IMPORT %s"), *Text);
	}

	FString Abs(const FString& Path) { return FPaths::IsRelative(Path) ? FPaths::ConvertRelativePathToFull(Root / Path) : Path; }

	UObject* OpenAsset(UClass* Class, const FString& Path, bool& bNew)
	{
		const FString Name = FPackageName::GetShortName(Path);
		bNew = false;
		if (FPackageName::DoesPackageExist(Path))
		{
			UObject* Old = StaticLoadObject(UObject::StaticClass(), nullptr, *(Path + TEXT(".") + Name), nullptr, LOAD_NoWarn | LOAD_Quiet);
			if (Old && Old->GetClass() == Class) return Old;
			if (Old) { Fail(FString::Printf(TEXT("%s exists with class %s"), *Path, *Old->GetClass()->GetName())); return nullptr; }
		}
		UPackage* P = CreatePackage(*Path);
		P->FullyLoad();
		UObject* O = NewObject<UObject>(P, Class, *Name, RF_Public | RF_Standalone);
		FAssetRegistryModule::AssetCreated(O);
		bNew = true;
		return O;
	}

	bool Save(UObject* Asset)
	{
		UPackage* P = Asset->GetOutermost();
		P->MarkPackageDirty();
		const FString File = FPackageName::LongPackageNameToFilename(P->GetName(), FPackageName::GetAssetPackageExtension());
		// A running game keeps loaded packages open, and a failed move ends the whole import: wait until the file is free.
		FlushAsyncLoading();
		ResetLoaders(P);          // our own reader of the old file
		IPlatformFile& Disk = FPlatformFileManager::Get().GetPlatformFile();
		for (int32 Try = 0; Try < 900 && Disk.FileExists(*File); ++Try)
		{
			if (TUniquePtr<IFileHandle> Free{ Disk.OpenWrite(*File, true, false) }) break;
			if (Try % 30 == 0) UE_LOG(LogDino, Display, TEXT("waiting for %s, another process reads it"), *File);
			FPlatformProcess::Sleep(2.f);
		}
		FSavePackageArgs Args;
		Args.TopLevelFlags = RF_Public | RF_Standalone;
		if (UPackage::SavePackage(P, Asset, *File, Args)) return true;
		Fail(FString::Printf(TEXT("cannot save %s"), *File));
		return false;
	}

	FString AsText(const TSharedPtr<FJsonValue>& V)
	{
		if (V->Type == EJson::Number) return FString::SanitizeFloat(V->AsNumber());
		if (V->Type == EJson::Boolean) return V->AsBool() ? TEXT("True") : TEXT("False");
		return V->AsString();
	}

	/** Properties by name in Unreal text format; "A.B" goes into a struct. */
	bool SetProps(UObject* Obj, const TSharedPtr<FJsonObject>& Props)
	{
		bool bOk = true;
		for (const auto& KV : Props->Values)
		{
			const FString Key(KV.Key);
			TArray<FString> Parts;
			Key.ParseIntoArray(Parts, TEXT("."));
			UStruct* Type = Obj->GetClass();
			void* Data = Obj;
			FProperty* P = nullptr;
			for (int32 i = 0; i < Parts.Num(); ++i)
			{
				P = Type->FindPropertyByName(FName(*Parts[i]));
				if (!P) break;
				if (i + 1 < Parts.Num())
				{
					FStructProperty* S = CastField<FStructProperty>(P);
					if (!S) { P = nullptr; break; }
					Data = S->ContainerPtrToValuePtr<void>(Data);
					Type = S->Struct;
				}
			}
			FString Text = AsText(KV.Value);
			if (P && KV.Value->Type == EJson::Number && (P->IsA<FIntProperty>() || P->IsA<FByteProperty>() || P->IsA<FUInt32Property>() || P->IsA<FEnumProperty>())) Text = FString::FromInt((int32)KV.Value->AsNumber());
			if (!P || !P->ImportText_InContainer(*Text, Data, Obj, PPF_None))
			{
				Fail(FString::Printf(TEXT("%s: cannot set %s = %s"), *Obj->GetName(), *Key, *Text));
				bOk = false;
			}
		}
		return bOk;
	}

	UMaterialInterface* Material(const FString& Path)
	{
		UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!M) Fail(FString::Printf(TEXT("no material %s"), *Path));
		return M;
	}

	UObject* BuildTexture(const TSharedPtr<FJsonObject>& J)
	{
		const FString Src = Abs(J->GetStringField(TEXT("src"))), Path = J->GetStringField(TEXT("path")), Kind = J->GetStringField(TEXT("kind"));
		FImage Img;
		if (!FImageUtils::LoadImage(*Src, Img)) { Fail(FString::Printf(TEXT("cannot read image %s"), *Src)); return nullptr; }
		bool bNew;
		UTexture2D* T = Cast<UTexture2D>(OpenAsset(UTexture2D::StaticClass(), Path, bNew));
		if (!T) return nullptr;
		T->PreEditChange(nullptr);
		T->Source.Init(Img);
		T->SetModernSettingsForNewOrChangedTexture();
		T->VirtualTextureStreaming = false;
		T->LODGroup = TEXTUREGROUP_World;
		T->MipGenSettings = TMGS_FromTextureGroup;
		T->CompressionSettings = TC_Default;
		T->SRGB = true;
		// color: opaque albedo; colora: albedo with alpha; hero: best quality albedo; normal: DirectX (+Y down); masks: packed linear; gray: one channel; data: exact linear
		if (Kind == TEXT("color")) {}
		else if (Kind == TEXT("colora") || Kind == TEXT("hero")) T->CompressionSettings = TC_BC7;
		else if (Kind == TEXT("normal")) { T->CompressionSettings = TC_Normalmap; T->SRGB = false; T->LODGroup = TEXTUREGROUP_WorldNormalMap; }
		else if (Kind == TEXT("masks")) { T->CompressionSettings = TC_Masks; T->SRGB = false; }
		else if (Kind == TEXT("masksbc7")) { T->CompressionSettings = TC_BC7; T->SRGB = false; }
		else if (Kind == TEXT("gray")) { T->CompressionSettings = TC_Alpha; T->SRGB = false; }
		else if (Kind == TEXT("data")) { T->CompressionSettings = TC_VectorDisplacementmap; T->SRGB = false; T->Filter = TF_Bilinear; }
		else if (Kind == TEXT("data16")) { T->CompressionSettings = TC_HDR; T->SRGB = false; }
		else if (Kind == TEXT("hdr")) { T->CompressionSettings = TC_HDR_Compressed; T->SRGB = false; }
		else if (Kind == TEXT("ui")) { T->CompressionSettings = TC_EditorIcon; T->LODGroup = TEXTUREGROUP_UI; T->MipGenSettings = TMGS_NoMipmaps; T->NeverStream = true; }
		else Fail(FString::Printf(TEXT("%s: unknown texture kind %s"), *Path, *Kind));
		FString Wrap;
		J->TryGetStringField(TEXT("wrap"), Wrap);
		T->AddressX = T->AddressY = Wrap == TEXT("clamp") ? TA_Clamp : TA_Wrap;
		double D = 0;
		T->MaxTextureSize = J->TryGetNumberField(TEXT("max"), D) ? (int32)D : 0;
		bool B = false;
		if (J->TryGetBoolField(TEXT("coverage"), B) && B) { T->bDoScaleMipsForAlphaCoverage = true; T->AlphaCoverageThresholds = FVector4(0, 0, 0, 0.5); }
		if (J->TryGetBoolField(TEXT("nomips"), B) && B) T->MipGenSettings = TMGS_NoMipmaps;
		const TSharedPtr<FJsonObject>* Props = nullptr;
		if (J->TryGetObjectField(TEXT("props"), Props)) SetProps(T, *Props);
		T->PostEditChange();
		return T;
	}

	UObject* BuildStaticMesh(const TSharedPtr<FJsonObject>& J)
	{
		const FString Src = Abs(J->GetStringField(TEXT("src"))), Path = J->GetStringField(TEXT("path"));
		FDinoMeshFile F;
		if (!F.Load(Src)) { Fail(FString::Printf(TEXT("cannot read mesh %s"), *Src)); return nullptr; }
		int64 NP = 0, NN = 0, NT = 0, NTan = 0, NC = 0, NM = 0;
		const float* Pos = F.Get<float>(TEXT("pos"), NP);
		const float* Nrm = F.Get<float>(TEXT("nrm"), NN);
		const float* Tan = F.Get<float>(TEXT("tan"), NTan);
		const uint8* Col = F.Get<uint8>(TEXT("col"), NC);
		const uint32* Tri = F.Get<uint32>(TEXT("tri"), NT);
		const uint16* Mat = F.Get<uint16>(TEXT("mat"), NM);
		const float* Uv[8] = {};
		int32 NumUv = 0;
		for (; NumUv < 8; ++NumUv)
		{
			int64 N = 0;
			Uv[NumUv] = F.Get<float>(*FString::Printf(TEXT("uv%d"), NumUv), N);
			if (!Uv[NumUv]) break;
		}
		const int32 V = (int32)(NP / 3), T = (int32)(NT / 3);
		if (!V || !T) { Fail(FString::Printf(TEXT("%s: empty mesh"), *Src)); return nullptr; }

		bool bNew;
		UStaticMesh* SM = Cast<UStaticMesh>(OpenAsset(UStaticMesh::StaticClass(), Path, bNew));
		if (!SM) return nullptr;
		SM->PreEditChange(nullptr);
		SM->SetNumSourceModels(1);
		FStaticMeshSourceModel& SMod = SM->GetSourceModel(0);
		SMod.BuildSettings.bRecomputeNormals = Nrm == nullptr;
		SMod.BuildSettings.bRecomputeTangents = Tan == nullptr;
		SMod.BuildSettings.bUseMikkTSpace = Tan == nullptr && T < 2000000;
		SMod.BuildSettings.bRemoveDegenerates = false;
		SMod.BuildSettings.bGenerateLightmapUVs = false;
		SMod.BuildSettings.bUseFullPrecisionUVs = J->HasField(TEXT("full_uv"));
		SMod.BuildSettings.bUseHighPrecisionTangentBasis = false;
		double D = 0;
		SMod.BuildSettings.DistanceFieldResolutionScale = J->TryGetNumberField(TEXT("df"), D) ? (float)D : 1.f;
		bool B = false;
		SMod.BuildSettings.bGenerateDistanceFieldAsIfTwoSided = J->TryGetBoolField(TEXT("df_two_sided"), B) && B;

		FMeshDescription Desc;
		FStaticMeshAttributes At(Desc);
		At.Register();
		At.GetVertexInstanceUVs().SetNumChannels(FMath::Max(1, NumUv));
		TVertexAttributesRef<FVector3f> VP = At.GetVertexPositions();
		TVertexInstanceAttributesRef<FVector3f> VN = At.GetVertexInstanceNormals(), VT = At.GetVertexInstanceTangents();
		TVertexInstanceAttributesRef<float> VS = At.GetVertexInstanceBinormalSigns();
		TVertexInstanceAttributesRef<FVector4f> VC = At.GetVertexInstanceColors();
		TVertexInstanceAttributesRef<FVector2f> VU = At.GetVertexInstanceUVs();
		TArray<FPolygonGroupID> Groups;
		for (int32 i = 0; i < FMath::Max(1, F.Slots.Num()); ++i)
		{
			const FPolygonGroupID G = Desc.CreatePolygonGroup();
			At.GetPolygonGroupMaterialSlotNames()[G] = F.Slots.Num() ? F.Slots[i] : FName("mat");
			Groups.Add(G);
		}
		// Weld equal positions so that Nanite sees a connected surface across UV and normal seams.
		TArray<int32> ToVertex;
		ToVertex.SetNumUninitialized(V);
		TMap<FIntVector, int32> Weld;
		Weld.Reserve(V);
		Desc.ReserveNewVertices(V);
		Desc.ReserveNewVertexInstances(V);
		Desc.ReserveNewTriangles(T);
		for (int32 i = 0; i < V; ++i)
		{
			const FVector3f P(Pos[i * 3], Pos[i * 3 + 1], Pos[i * 3 + 2]);
			FIntVector Key;
			FMemory::Memcpy(&Key, &P, sizeof(Key));
			if (const int32* Old = Weld.Find(Key)) { ToVertex[i] = *Old; continue; }
			const FVertexID Id = Desc.CreateVertex();
			VP[Id] = P;
			ToVertex[i] = Id.GetValue();
			Weld.Add(Key, Id.GetValue());
		}
		for (int32 i = 0; i < V; ++i)
		{
			const FVertexInstanceID I = Desc.CreateVertexInstance(FVertexID(ToVertex[i]));
			if (Nrm) VN[I] = FVector3f(Nrm[i * 3], Nrm[i * 3 + 1], Nrm[i * 3 + 2]);
			if (Tan) { VT[I] = FVector3f(Tan[i * 4], Tan[i * 4 + 1], Tan[i * 4 + 2]); VS[I] = Tan[i * 4 + 3]; }
			// Vertex colours are data, not pictures: they arrive in the shader exactly as written.
			VC[I] = Col ? FVector4f(FLinearColor(FColor(Col[i * 4], Col[i * 4 + 1], Col[i * 4 + 2], Col[i * 4 + 3]))) : FVector4f(1, 1, 1, 1);
			for (int32 u = 0; u < NumUv; ++u) VU.Set(I, u, FVector2f(Uv[u][i * 2], Uv[u][i * 2 + 1]));
		}
		int32 Bad = 0;
		for (int32 t = 0; t < T; ++t)
		{
			const uint32 A = Tri[t * 3], Bb = Tri[t * 3 + 1], C = Tri[t * 3 + 2];
			if (A >= (uint32)V || Bb >= (uint32)V || C >= (uint32)V || ToVertex[A] == ToVertex[Bb] || ToVertex[Bb] == ToVertex[C] || ToVertex[A] == ToVertex[C]) { ++Bad; continue; }
			const int32 G = Mat ? FMath::Clamp<int32>(Mat[t], 0, Groups.Num() - 1) : 0;
			Desc.CreateTriangle(Groups[G], { FVertexInstanceID(A), FVertexInstanceID(Bb), FVertexInstanceID(C) });
		}
		if (Bad) UE_LOG(LogDino, Display, TEXT("%s: %d degenerate triangles skipped"), *Path, Bad);

		TArray<FStaticMaterial> Mats;
		const TSharedPtr<FJsonObject>* MatMap = nullptr;
		J->TryGetObjectField(TEXT("materials"), MatMap);
		for (int32 i = 0; i < Groups.Num(); ++i)
		{
			const FName Slot = At.GetPolygonGroupMaterialSlotNames()[Groups[i]];
			FString MPath;
			UMaterialInterface* M = MatMap && ((*MatMap)->TryGetStringField(Slot.ToString(), MPath) || (*MatMap)->TryGetStringField(TEXT("*"), MPath)) ? Material(MPath) : nullptr;
			FStaticMaterial SMat(M, Slot, Slot);
			SMat.UVChannelData = FMeshUVChannelInfo(1.f);
			Mats.Add(SMat);
		}
		SM->SetStaticMaterials(Mats);
		SM->CreateMeshDescription(0, MoveTemp(Desc));
		SM->CommitMeshDescription(0);

		FMeshNaniteSettings Na;
		const TSharedPtr<FJsonObject>* NJ = nullptr;
		if (J->TryGetObjectField(TEXT("nanite"), NJ))
		{
			Na.bEnabled = true;
			for (const auto& KV : (*NJ)->Values)
			{
				const FString Key(KV.Key);
				FProperty* P = FMeshNaniteSettings::StaticStruct()->FindPropertyByName(FName(*Key));
				FString Text = AsText(KV.Value);
				if (P && KV.Value->Type == EJson::Number && P->IsA<FIntProperty>()) Text = FString::FromInt((int32)KV.Value->AsNumber());
				if (!P || !P->ImportText_InContainer(*Text, &Na, SM, PPF_None)) Fail(FString::Printf(TEXT("%s: nanite setting %s=%s"), *Path, *Key, *Text));
			}
		}
		SM->SetNaniteSettings(Na);
		SM->SetLightMapResolution(4);
		SM->bGenerateMeshDistanceField = !(J->TryGetBoolField(TEXT("no_df"), B) && B);

		SM->CreateBodySetup();
		UBodySetup* BS = SM->GetBodySetup();
		FString Coll;
		J->TryGetStringField(TEXT("collision"), Coll);
		BS->RemoveSimpleCollision();
		BS->CollisionTraceFlag = Coll == TEXT("complex") ? CTF_UseComplexAsSimple : CTF_UseDefault;
		if (Coll == TEXT("box"))
		{
			const FBox Bx = SM->GetMeshDescription(0)->ComputeBoundingBox();
			FKBoxElem E((float)Bx.GetSize().X, (float)Bx.GetSize().Y, (float)Bx.GetSize().Z);
			E.Center = Bx.GetCenter();
			BS->AggGeom.BoxElems.Add(E);
		}
		const TSharedPtr<FJsonObject>* Props = nullptr;
		if (J->TryGetObjectField(TEXT("props"), Props)) SetProps(SM, *Props);
		SM->PostEditChange();
		return SM;
	}

	const TMap<FString, EMaterialProperty>& Pins()
	{
		static const TMap<FString, EMaterialProperty> M = {
			{ TEXT("BaseColor"), MP_BaseColor }, { TEXT("Metallic"), MP_Metallic }, { TEXT("Specular"), MP_Specular }, { TEXT("Roughness"), MP_Roughness },
			{ TEXT("Anisotropy"), MP_Anisotropy }, { TEXT("Normal"), MP_Normal }, { TEXT("Tangent"), MP_Tangent }, { TEXT("EmissiveColor"), MP_EmissiveColor },
			{ TEXT("Opacity"), MP_Opacity }, { TEXT("OpacityMask"), MP_OpacityMask }, { TEXT("WorldPositionOffset"), MP_WorldPositionOffset },
			{ TEXT("Displacement"), MP_Displacement }, { TEXT("SubsurfaceColor"), MP_SubsurfaceColor }, { TEXT("ClearCoat"), MP_CustomData0 },
			{ TEXT("ClearCoatRoughness"), MP_CustomData1 }, { TEXT("CustomData0"), MP_CustomData0 }, { TEXT("CustomData1"), MP_CustomData1 },
			{ TEXT("AmbientOcclusion"), MP_AmbientOcclusion }, { TEXT("Refraction"), MP_Refraction }, { TEXT("PixelDepthOffset"), MP_PixelDepthOffset },
			{ TEXT("CustomizedUVs0"), MP_CustomizedUVs0 }, { TEXT("CustomizedUVs1"), MP_CustomizedUVs1 }, { TEXT("CustomizedUVs2"), MP_CustomizedUVs2 },
			{ TEXT("CustomizedUVs3"), MP_CustomizedUVs3 }, { TEXT("CustomizedUVs4"), MP_CustomizedUVs4 }, { TEXT("CustomizedUVs5"), MP_CustomizedUVs5 } };
		return M;
	}

	ECustomMaterialOutputType OutType(const FString& S)
	{
		return S == TEXT("float2") ? CMOT_Float2 : S == TEXT("float3") ? CMOT_Float3 : S == TEXT("float4") ? CMOT_Float4 : CMOT_Float1;
	}

	UMaterialParameterCollection* Mpc(const FString& Path)
	{
		return LoadObject<UMaterialParameterCollection>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
	}

	UObject* BuildMaterial(const TSharedPtr<FJsonObject>& J)
	{
		const FString Path = J->GetStringField(TEXT("path"));
		bool bNew;
		UMaterial* M = Cast<UMaterial>(OpenAsset(UMaterial::StaticClass(), Path, bNew));
		if (!M) return nullptr;
		M->PreEditChange(nullptr);
		TArray<UMaterialExpression*> Old;
		for (UMaterialExpression* E : M->GetExpressions()) Old.Add(E);
		for (UMaterialExpression* E : Old) UMaterialEditingLibrary::DeleteMaterialExpression(M, E);
		M->bAutomaticallySetUsageInEditor = false;
		for (int32 i = 0; i < MATUSAGE_MAX; ++i) M->SetUsageByFlag((EMaterialUsage)i, i == MATUSAGE_StaticMesh);

		const UEnum* ModelEnum = StaticEnum<EMaterialShadingModel>();
		FString S;
		if (J->TryGetStringField(TEXT("model"), S))
		{
			const int64 V = ModelEnum->GetValueByNameString(S);
			if (V == INDEX_NONE) Fail(FString::Printf(TEXT("%s: unknown shading model %s"), *Path, *S));
			else M->SetShadingModel((EMaterialShadingModel)V);
		}
		const TSharedPtr<FJsonObject>* O = nullptr;
		if (J->TryGetObjectField(TEXT("props"), O)) SetProps(M, *O);
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (J->TryGetArrayField(TEXT("usage"), A))
		{
			const UEnum* UE = StaticEnum<EMaterialUsage>();
			for (const auto& V : *A)
			{
				const int64 F = UE->GetValueByNameString(TEXT("MATUSAGE_") + V->AsString());
				if (F == INDEX_NONE) Fail(FString::Printf(TEXT("%s: unknown usage %s"), *Path, *V->AsString()));
				else M->SetUsageByFlag((EMaterialUsage)F, true);
			}
		}

		TMap<FString, UMaterialExpression*> Nodes;
		const TSharedPtr<FJsonObject> NJ = J->GetObjectField(TEXT("nodes"));
		int32 Row = 0;
		auto Make = [&](UClass* C) { return UMaterialEditingLibrary::CreateMaterialExpression(M, C, -600, 120 * Row++); };
		for (const auto& KV : NJ->Values)
		{
			const FString Id(KV.Key);
			const TSharedPtr<FJsonObject> N = KV.Value->AsObject();
			UMaterialExpression* E = nullptr;
			double D = 0;
			const TArray<TSharedPtr<FJsonValue>>* Def = nullptr;
			if (N->TryGetStringField(TEXT("texture"), S))
			{
				auto* T = CastChecked<UMaterialExpressionTextureObjectParameter>(Make(UMaterialExpressionTextureObjectParameter::StaticClass()));
				T->ParameterName = FName(*S);
				const FString DefPath = N->GetStringField(TEXT("default"));
				T->Texture = LoadObject<UTexture>(nullptr, *DefPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
				if (!T->Texture) Fail(FString::Printf(TEXT("%s: no texture %s"), *Path, *DefPath));
				T->AutoSetSampleType();
				E = T;
			}
			else if (N->TryGetStringField(TEXT("scalar"), S))
			{
				auto* T = CastChecked<UMaterialExpressionScalarParameter>(Make(UMaterialExpressionScalarParameter::StaticClass()));
				T->ParameterName = FName(*S);
				T->DefaultValue = N->TryGetNumberField(TEXT("default"), D) ? (float)D : 0.f;
				if (N->TryGetNumberField(TEXT("cpd"), D)) { T->bUseCustomPrimitiveData = true; T->PrimitiveDataIndex = (uint8)D; }
				E = T;
			}
			else if (N->TryGetStringField(TEXT("vector"), S))
			{
				auto* T = CastChecked<UMaterialExpressionVectorParameter>(Make(UMaterialExpressionVectorParameter::StaticClass()));
				T->ParameterName = FName(*S);
				if (N->TryGetArrayField(TEXT("default"), Def) && Def->Num() >= 3)
				{
					T->DefaultValue = FLinearColor((*Def)[0]->AsNumber(), (*Def)[1]->AsNumber(), (*Def)[2]->AsNumber(), Def->Num() > 3 ? (*Def)[3]->AsNumber() : 1.0);
				}
				if (N->TryGetNumberField(TEXT("cpd"), D)) { T->bUseCustomPrimitiveData = true; T->PrimitiveDataIndex = (uint8)D; }
				E = T;
			}
			else if (N->TryGetStringField(TEXT("mpc"), S))
			{
				FString CPath = TEXT("/Game/Materials/MPC_Dino.MPC_Dino");
				N->TryGetStringField(TEXT("collection"), CPath);
				UMaterialParameterCollection* C = Mpc(CPath);
				auto* T = CastChecked<UMaterialExpressionCollectionParameter>(Make(UMaterialExpressionCollectionParameter::StaticClass()));
				T->Collection = C;
				T->ParameterName = FName(*S);
				if (C) T->ParameterId = C->GetParameterId(FName(*S));
				if (!C || !T->ParameterId.IsValid()) Fail(FString::Printf(TEXT("%s: no collection parameter %s in %s"), *Path, *S, *CPath));
				E = T;
			}
			else if (N->TryGetStringField(TEXT("custom"), S))
			{
				auto* C = CastChecked<UMaterialExpressionCustom>(Make(UMaterialExpressionCustom::StaticClass()));
				C->Description = Id;
				C->Code = S;
				C->ContainsClipInstruction = S.Contains(TEXT("clip(")) ? CMCI_Yes : CMCI_No;
				FString Ot = TEXT("float3");
				N->TryGetStringField(TEXT("out"), Ot);
				C->OutputType = OutType(Ot);
				C->IncludeFilePaths.Reset();
				if (N->TryGetArrayField(TEXT("include"), A)) for (const auto& V : *A) C->IncludeFilePaths.Add(V->AsString());
				C->Inputs.Reset();
				if (N->TryGetObjectField(TEXT("in"), O)) for (const auto& P : (*O)->Values) { FCustomInput& X = C->Inputs.AddDefaulted_GetRef(); X.InputName = FName(*FString(P.Key)); }
				if (N->TryGetObjectField(TEXT("outs"), O)) for (const auto& P : (*O)->Values) { FCustomOutput& X = C->AdditionalOutputs.AddDefaulted_GetRef(); X.OutputName = FName(*FString(P.Key)); X.OutputType = OutType(P.Value->AsString()); }
				C->RebuildOutputs();
				E = C;
			}
			else if (N->TryGetStringField(TEXT("class"), S))
			{
				UClass* C = FindFirstObject<UClass>(*(TEXT("MaterialExpression") + S), EFindFirstObjectOptions::NativeFirst);
				if (!C) { Fail(FString::Printf(TEXT("%s: no node class %s"), *Path, *S)); continue; }
				E = Make(C);
				if (N->TryGetObjectField(TEXT("props"), O)) SetProps(E, *O);
			}
			if (E) Nodes.Add(Id, E);
			else Fail(FString::Printf(TEXT("%s: node %s is not understood"), *Path, *Id));
		}

		auto Resolve = [&](const FString& Ref, UMaterialExpression*& From, FString& Out) -> bool
		{
			FString Id = Ref;
			Out.Empty();
			Ref.Split(TEXT("."), &Id, &Out);
			UMaterialExpression** E = Nodes.Find(Id);
			if (!E) { Fail(FString::Printf(TEXT("%s: unknown node '%s'"), *Path, *Ref)); return false; }
			From = *E;
			return true;
		};
		for (const auto& KV : NJ->Values)
		{
			const FString Id(KV.Key);
			UMaterialExpression** To = Nodes.Find(Id);
			if (!To || !KV.Value->AsObject()->TryGetObjectField(TEXT("in"), O)) continue;
			int32 k = 0;
			for (const auto& P : (*O)->Values)
			{
				UMaterialExpression* From = nullptr;
				FString Out;
				if (!Resolve(P.Value->AsString(), From, Out)) { ++k; continue; }
				const FString InName(P.Key);
				if (UMaterialExpressionCustom* C = Cast<UMaterialExpressionCustom>(*To))
				{
					int32 Index = 0;
					if (!Out.IsEmpty())
					{
						Index = INDEX_NONE;
						for (int32 i = 0; i < From->Outputs.Num(); ++i) if (From->Outputs[i].OutputName.ToString().Equals(Out, ESearchCase::IgnoreCase)) Index = i;
						// Outputs without names (vector parameters, texture samples) are found by channel mask.
						if (Index == INDEX_NONE)
						{
							for (int32 i = 0; i < From->Outputs.Num(); ++i)
							{
								const FExpressionOutput& X = From->Outputs[i];
								FString Mask;
								if (X.MaskR) Mask += TEXT("R");
								if (X.MaskG) Mask += TEXT("G");
								if (X.MaskB) Mask += TEXT("B");
								if (X.MaskA) Mask += TEXT("A");
								if (Mask.Equals(Out, ESearchCase::IgnoreCase)) { Index = i; break; }
							}
						}
						if (Index == INDEX_NONE) { Fail(FString::Printf(TEXT("%s: node has no output %s"), *Path, *P.Value->AsString())); Index = 0; }
					}
					C->Inputs[k].Input.Connect(Index, From);
				}
				else if (!UMaterialEditingLibrary::ConnectMaterialExpressions(From, Out, *To, InName))
				{
					Fail(FString::Printf(TEXT("%s: cannot connect %s to %s.%s"), *Path, *P.Value->AsString(), *Id, *InName));
				}
				++k;
			}
		}
		for (const auto& P : J->GetObjectField(TEXT("pins"))->Values)
		{
			const EMaterialProperty* Prop = Pins().Find(FString(P.Key));
			UMaterialExpression* From = nullptr;
			FString Out;
			if (!Prop) { Fail(FString::Printf(TEXT("%s: unknown pin %s"), *Path, *FString(P.Key))); continue; }
			if (!Resolve(P.Value->AsString(), From, Out)) continue;
			if (!UMaterialEditingLibrary::ConnectMaterialProperty(From, Out, *Prop)) Fail(FString::Printf(TEXT("%s: cannot connect %s to pin %s"), *Path, *P.Value->AsString(), *FString(P.Key)));
		}
		M->PostEditChange();
		return M;
	}

	UObject* BuildInstance(const TSharedPtr<FJsonObject>& J)
	{
		const FString Path = J->GetStringField(TEXT("path"));
		UMaterialInterface* Parent = Material(J->GetStringField(TEXT("parent")));
		if (!Parent) return nullptr;
		bool bNew;
		UMaterialInstanceConstant* I = Cast<UMaterialInstanceConstant>(OpenAsset(UMaterialInstanceConstant::StaticClass(), Path, bNew));
		if (!I) return nullptr;
		I->PreEditChange(nullptr);
		I->ClearParameterValuesEditorOnly();
		UMaterialEditingLibrary::SetMaterialInstanceParent(I, Parent);
		const TSharedPtr<FJsonObject>* O = nullptr;
		if (J->TryGetObjectField(TEXT("scalars"), O)) for (const auto& P : (*O)->Values) I->SetScalarParameterValueEditorOnly(FMaterialParameterInfo(FName(*FString(P.Key))), (float)P.Value->AsNumber());
		if (J->TryGetObjectField(TEXT("vectors"), O))
		{
			for (const auto& P : (*O)->Values)
			{
				const TArray<TSharedPtr<FJsonValue>>& V = P.Value->AsArray();
				I->SetVectorParameterValueEditorOnly(FMaterialParameterInfo(FName(*FString(P.Key))), FLinearColor(V[0]->AsNumber(), V[1]->AsNumber(), V[2]->AsNumber(), V.Num() > 3 ? V[3]->AsNumber() : 1.0));
			}
		}
		if (J->TryGetObjectField(TEXT("textures"), O))
		{
			for (const auto& P : (*O)->Values)
			{
				UTexture* T = LoadObject<UTexture>(nullptr, *P.Value->AsString(), nullptr, LOAD_NoWarn | LOAD_Quiet);
				if (!T) { Fail(FString::Printf(TEXT("%s: no texture %s"), *Path, *P.Value->AsString())); continue; }
				I->SetTextureParameterValueEditorOnly(FMaterialParameterInfo(FName(*FString(P.Key))), T);
			}
		}
		if (J->TryGetObjectField(TEXT("props"), O)) SetProps(I, *O);
		I->PostEditChange();
		return I;
	}

	UObject* BuildCollection(const TSharedPtr<FJsonObject>& J)
	{
		// Only ever appended to: parameters are referenced by GUID.
		bool bNew;
		UMaterialParameterCollection* C = Cast<UMaterialParameterCollection>(OpenAsset(UMaterialParameterCollection::StaticClass(), J->GetStringField(TEXT("path")), bNew));
		if (!C) return nullptr;
		C->PreEditChange(nullptr);
		const TSharedPtr<FJsonObject>* O = nullptr;
		if (J->TryGetObjectField(TEXT("vectors"), O))
		{
			for (const auto& P : (*O)->Values)
			{
				const FName N(*FString(P.Key));
				FCollectionVectorParameter* X = C->VectorParameters.FindByPredicate([&](const FCollectionVectorParameter& Q) { return Q.ParameterName == N; });
				if (!X) { X = &C->VectorParameters.AddDefaulted_GetRef(); X->ParameterName = N; }
				const TArray<TSharedPtr<FJsonValue>>& V = P.Value->AsArray();
				X->DefaultValue = FLinearColor(V[0]->AsNumber(), V[1]->AsNumber(), V[2]->AsNumber(), V[3]->AsNumber());
			}
		}
		if (J->TryGetObjectField(TEXT("scalars"), O))
		{
			for (const auto& P : (*O)->Values)
			{
				const FName N(*FString(P.Key));
				FCollectionScalarParameter* X = C->ScalarParameters.FindByPredicate([&](const FCollectionScalarParameter& Q) { return Q.ParameterName == N; });
				if (!X) { X = &C->ScalarParameters.AddDefaulted_GetRef(); X->ParameterName = N; }
				X->DefaultValue = (float)P.Value->AsNumber();
			}
		}
		C->PostEditChange();
		return C;
	}

	UObject* BuildSound(const TSharedPtr<FJsonObject>& J)
	{
		const FString Src = Abs(J->GetStringField(TEXT("src"))), Path = J->GetStringField(TEXT("path"));
		USoundFactory* Factory = NewObject<USoundFactory>();
		Factory->bAutoCreateCue = false;
		Factory->SuppressImportDialogs();
		UAssetImportTask* Task = NewObject<UAssetImportTask>();
		Task->Filename = Src;
		Task->DestinationPath = FPackageName::GetLongPackagePath(Path);
		Task->DestinationName = FPackageName::GetShortName(Path);
		Task->bAutomated = true;
		Task->bReplaceExisting = true;
		Task->bSave = false;
		Task->Factory = Factory;
		TArray<UAssetImportTask*> Tasks = { Task };
		FModuleManager::LoadModuleChecked<FAssetToolsModule>("AssetTools").Get().ImportAssetTasks(Tasks);
		USoundWave* W = LoadObject<USoundWave>(nullptr, *(Path + TEXT(".") + FPackageName::GetShortName(Path)), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!W) { Fail(FString::Printf(TEXT("cannot import sound %s"), *Src)); return nullptr; }
		bool B = false;
		W->bLooping = J->TryGetBoolField(TEXT("loop"), B) && B;
		const TSharedPtr<FJsonObject>* Props = nullptr;
		if (J->TryGetObjectField(TEXT("props"), Props)) SetProps(W, *Props);
		W->PostEditChange();
		return W;
	}

	UObject* BuildObject(const TSharedPtr<FJsonObject>& J)
	{
		const FString CName = J->GetStringField(TEXT("class")), Path = J->GetStringField(TEXT("path"));
		UClass* C = FindFirstObject<UClass>(*CName, EFindFirstObjectOptions::NativeFirst);
		if (!C) { Fail(FString::Printf(TEXT("%s: no class %s"), *Path, *CName)); return nullptr; }
		bool bNew;
		UObject* O = OpenAsset(C, Path, bNew);
		if (!O) return nullptr;
		O->PreEditChange(nullptr);
		const TSharedPtr<FJsonObject>* Props = nullptr;
		if (J->TryGetObjectField(TEXT("props"), Props)) SetProps(O, *Props);
		// A volume texture is cut out of its 2D sheet only on request.
		if (UVolumeTexture* V = Cast<UVolumeTexture>(O); V && !V->UpdateSourceFromSourceTexture()) Fail(FString::Printf(TEXT("%s: no volume from its sheet"), *Path));
		O->PostEditChange();
		return O;
	}

	bool CheckMaterial(UMaterialInterface* MI)
	{
		FMaterialResource* R = MI->GetMaterialResource(GMaxRHIShaderPlatform);
		if (!R)
		{
			Fail(FString::Printf(TEXT("MATERIAL %s: no SM6 material resource"), *MI->GetPathName()));
			return false;
		}
		// UE 5.8 can still be fetching cached jobs or translating a material when the
		// commandlet saves its package. PreSave may cancel those jobs. Finish before saving.
		R->FinishCacheShaders();
		R->FinishCompilation();
		if (!R->IsGameThreadShaderMapComplete() && R->GetCompileErrors().IsEmpty())
		{
			R->CacheShaders(EMaterialShaderPrecompileMode::Synchronous);
			R->FinishCompilation();
		}
		bool bOk = true;
		for (const FString& E : R->GetCompileErrors()) { Fail(FString::Printf(TEXT("MATERIAL %s: %s"), *MI->GetPathName(), *E)); bOk = false; }
		if (bOk && !R->IsGameThreadShaderMapComplete()) { Fail(FString::Printf(TEXT("MATERIAL %s: shaders are not complete (see LogShaderCompilers)"), *MI->GetPathName())); bOk = false; }
		return bOk;
	}
}

bool FDinoMeshFile::Load(const FString& File)
{
	if (!FFileHelper::LoadFileToArray(Bytes, *File) || Bytes.Num() < 8 || FMemory::Memcmp(Bytes.GetData(), "DMS1", 4) != 0) return false;
	uint32 Len = 0;
	FMemory::Memcpy(&Len, Bytes.GetData() + 4, 4);
	const FUTF8ToTCHAR Conv(reinterpret_cast<const ANSICHAR*>(Bytes.GetData() + 8), Len);
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(FString(Conv.Length(), Conv.Get())), Header) || !Header) return false;
	const TArray<TSharedPtr<FJsonValue>>* S = nullptr;
	if (Header->TryGetArrayField(TEXT("slots"), S)) for (const auto& V : *S) Slots.Add(FName(*V->AsString()));
	return true;
}

const uint8* FDinoMeshFile::Find(const TCHAR* Name, int32 ElemSize, int64& OutNum) const
{
	OutNum = 0;
	const TSharedPtr<FJsonObject>* A = nullptr;
	if (!Header->GetObjectField(TEXT("arrays"))->TryGetObjectField(Name, A)) return nullptr;
	const int64 Off = (int64)(*A)->GetNumberField(TEXT("offset")), Size = (int64)(*A)->GetNumberField(TEXT("bytes"));
	if (Off + Size > Bytes.Num() || Size % ElemSize) { UE_LOG(LogDino, Error, TEXT("mesh array %s is damaged"), Name); return nullptr; }
	OutNum = Size / ElemSize;
	return Bytes.GetData() + Off;
}

UDinoImportCommandlet::UDinoImportCommandlet()
{
	IsClient = false;
	IsServer = false;
	IsEditor = true;
	LogToConsole = true;
	UseCommandletResultAsExitCode = true;
}

int32 UDinoImportCommandlet::Main(const FString& Params)
{
	using namespace DinoImport;
	// Sources of assets are relative to the main game folder, also when a private working copy of the project runs the import.
	if (!FParse::Value(*Params, TEXT("GameRoot="), Root, false)) Root = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT(".."));
	FString Man, Only;
	FParse::Value(*Params, TEXT("Manifest="), Man, false);
	FParse::Value(*Params, TEXT("Only="), Only, false);
	const bool bForce = FParse::Param(*Params, TEXT("Force")), bCheck = !FParse::Param(*Params, TEXT("NoCheck"));
	TArray<FString> Files, OnlyList;
	Man.ParseIntoArray(Files, TEXT("+"));
	Only.ParseIntoArray(OnlyList, TEXT(","));
	if (!Files.Num()) { UE_LOG(LogDino, Error, TEXT("-Manifest= is missing")); return 2; }

	// Unchanged assets are skipped: the key is the text of the entry plus the time and size of its source file.
	const FString HashFile = FPaths::ProjectContentDir() / TEXT("import_hashes.json");
	TSharedPtr<FJsonObject> Hashes;
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *HashFile) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Hashes) || !Hashes) Hashes = MakeShared<FJsonObject>();
	TMap<FString, FString> NewHashes;

	const TCHAR* Order[] = { TEXT("mpc"), TEXT("texture"), TEXT("object"), TEXT("material"), TEXT("instance"), TEXT("mesh"), TEXT("skeletal"), TEXT("treepart"), TEXT("tree"), TEXT("sound") };
	int32 Validated = 0;
	int32 Done = 0, Skipped = 0;
	for (const FString& FileIn : Files)
	{
		TSharedPtr<FJsonObject> J;
		if (!FFileHelper::LoadFileToString(Text, *Abs(FileIn)) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J) { Fail(FString::Printf(TEXT("cannot read manifest %s"), *FileIn)); continue; }
		const TArray<TSharedPtr<FJsonValue>> List = J->GetArrayField(TEXT("assets"));
		for (const TCHAR* Type : Order)
		{
			TArray<UObject*> Batch;
			for (const TSharedPtr<FJsonValue>& V : List)
			{
				const TSharedPtr<FJsonObject> A = V->AsObject();
				if (A->GetStringField(TEXT("type")) != Type) continue;
				const FString Path = A->GetStringField(TEXT("path"));
				if (OnlyList.Num() && !OnlyList.ContainsByPredicate([&](const FString& S) { return Path.Contains(S); })) continue;
				FString Entry, Src;
				FJsonSerializer::Serialize(A.ToSharedRef(), TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&Entry));
				if (A->TryGetStringField(TEXT("src"), Src))
				{
					const FFileStatData St = IFileManager::Get().GetStatData(*Abs(Src));
					Entry += FString::Printf(TEXT("|%lld|%s"), St.FileSize, *St.ModificationTime.ToString());
				}
				// "deps": other source files whose change must rebuild this asset (twigs of a tree).
				const TArray<TSharedPtr<FJsonValue>>* Deps = nullptr;
				if (A->TryGetArrayField(TEXT("deps"), Deps)) for (const auto& Dep : *Deps) { const FFileStatData St = IFileManager::Get().GetStatData(*Abs(Dep->AsString())); Entry += FString::Printf(TEXT("|%lld|%s"), St.FileSize, *St.ModificationTime.ToString()); }
				const FString Hash = FMD5::HashAnsiString(*Entry);
				FString OldHash;
				if (!bForce && Hashes->TryGetStringField(Path, OldHash) && OldHash == Hash && FPackageName::DoesPackageExist(Path)) { ++Skipped; continue; }
				const double T0 = FPlatformTime::Seconds();
				const int32 E0 = Errors;
				UObject* O = nullptr;
				const FString Ty(Type);
				if (Ty == TEXT("mpc")) O = BuildCollection(A);
				else if (Ty == TEXT("texture")) O = BuildTexture(A);
				else if (Ty == TEXT("object")) O = BuildObject(A);
				else if (Ty == TEXT("material")) O = BuildMaterial(A);
				else if (Ty == TEXT("instance")) O = BuildInstance(A);
				else if (Ty == TEXT("mesh")) O = BuildStaticMesh(A);
				else if (Ty == TEXT("skeletal")) O = BuildSkeletalMesh(A);
				else if (Ty == TEXT("treepart")) O = BuildTreePart(A);
				else if (Ty == TEXT("tree")) O = BuildTree(A);
				else if (Ty == TEXT("sound")) O = BuildSound(A);
				if (O)
				{
					Batch.Add(O);
					if (Errors == E0) NewHashes.Add(Path, Hash);
					++Done;
					UE_LOG(LogDino, Display, TEXT("built %s %s %.1fs"), Type, *Path, FPlatformTime::Seconds() - T0);
				}
			}
			if (Batch.Num())
			{
				FAssetCompilingManager::Get().FinishAllCompilation();
				for (UObject* O : Batch)
				{
					if (bCheck && FApp::CanEverRender())
					{
						if (UMaterialInterface* Mat = Cast<UMaterialInterface>(O))
						{
							if (!CheckMaterial(Mat))
							{
								NewHashes.Remove(O->GetOutermost()->GetName());
								continue;
							}
							++Validated;
						}
					}
					if (!Save(O)) NewHashes.Remove(O->GetOutermost()->GetName());
				}
			}
		}
	}
	UE_LOG(LogDino, Display, TEXT("import: %d material resources checked before save"), Validated);
	// Other processes may have written the file meanwhile: merge.
	TSharedPtr<FJsonObject> Fresh;
	if (!FFileHelper::LoadFileToString(Text, *HashFile) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Fresh) || !Fresh) Fresh = MakeShared<FJsonObject>();
	for (const auto& P : NewHashes) Fresh->SetStringField(P.Key, P.Value);
	FString Out;
	FJsonSerializer::Serialize(Fresh.ToSharedRef(), TJsonWriterFactory<>::Create(&Out));
	FFileHelper::SaveStringToFile(Out, *HashFile);
	UE_LOG(LogDino, Display, TEXT("import: %d built, %d unchanged, %d errors"), Done, Skipped, Errors);
	return Errors ? 1 : 0;
}
