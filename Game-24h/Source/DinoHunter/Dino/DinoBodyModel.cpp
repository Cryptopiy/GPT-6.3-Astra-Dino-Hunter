#include "Dino/DinoBodyModel.h"
#include "DinoHunterModule.h"
#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/MemoryReader.h"

static TMap<int32, TSharedPtr<const FDinoBodyModel>> GModels;

FString FDinoBodyModel::DataDir() { return FPaths::ProjectContentDir() / TEXT("Data/dinos"); }
void FDinoBodyModel::Forget() { GModels.Empty(); }

TSharedPtr<const FDinoBodyModel> FDinoBodyModel::Get(EDinoSpecies S, bool bCalf)
{
	check(IsInGameThread());
	const int32 Id = int32(S) * 2 + (bCalf ? 1 : 0);
	if (TSharedPtr<const FDinoBodyModel>* F = GModels.Find(Id)) return *F;
	TSharedPtr<FDinoBodyModel> M = MakeShared<FDinoBodyModel>();
	if (!M->Load(S, bCalf))
	{
		if (bCalf) { TSharedPtr<const FDinoBodyModel> A = Get(S, false); GModels.Add(Id, A); return A; }
		UE_LOG(LogDino, Error, TEXT("Body data of %s is missing or broken in %s"), *M->Key, *DataDir());
		while (M->Coats.Num() < 4) M->Coats.Add(FDinoCoat());
	}
	GModels.Add(Id, M);
	return M;
}

static TSharedPtr<FJsonObject> ReadJson(const FString& File)
{
	FString S; TSharedPtr<FJsonObject> O;
	if (!FFileHelper::LoadFileToString(S, *File)) return nullptr;
	TSharedRef<TJsonReader<>> R = TJsonReaderFactory<>::Create(S);
	if (!FJsonSerializer::Deserialize(R, O)) { UE_LOG(LogDino, Error, TEXT("%s: %s"), *File, *R->GetErrorMessage()); return nullptr; }
	return O;
}
static float Num(const FJsonObject& O, const TCHAR* K, float D) { double V; return O.TryGetNumberField(K, V) ? float(V) : D; }
static bool Vec(const FJsonObject& O, const TCHAR* K, FVector3f& Out)
{
	const TArray<TSharedPtr<FJsonValue>>* A;
	if (!O.TryGetArrayField(K, A) || A->Num() < 3) return false;
	Out = FVector3f(float((*A)[0]->AsNumber()), float((*A)[1]->AsNumber()), float((*A)[2]->AsNumber()));
	return true;
}
/** file space metres -> Unreal cm */
static FVector3f Pt(const FVector3f& V) { return FVector3f(V.X * 100.f, -V.Y * 100.f, V.Z * 100.f); }

bool FDinoBodyModel::Load(EDinoSpecies S, bool bCalf)
{
	Species = S;
	Key = StaticEnum<EDinoSpecies>()->GetNameStringByValue(int64(S)).ToLower();
	const FString D = DataDir() / Key + (bCalf ? TEXT("_calf") : TEXT(""));
	const bool bSkin = LoadSkin(D + TEXT("_hit.bin"));
	const bool bOrg = bSkin && LoadOrgans(D + TEXT("_organs.json"));
	const bool bSpec = LoadSpecies(DataDir() / Key + TEXT(".json"));
	return bSkin && bOrg && bSpec;
}

bool FDinoBodyModel::LoadSkin(const FString& File)
{
	TArray<uint8> D;
	if (!FFileHelper::LoadFileToArray(D, *File) || D.Num() < 32 || FMemory::Memcmp(D.GetData(), "DHIT0001", 8) != 0) return false;
	FMemoryReader Ar(D); Ar.Seek(8);
	int32 NB, NV, NT, Pad; Ar << NB << NV << NT << Pad;
	for (int32 i = 0; i < NB; ++i)
	{
		int32 Par, L; Ar << Par << L;
		TArray<ANSICHAR> N; N.SetNumZeroed(L + 1); Ar.Serialize(N.GetData(), L);
		FVector3f B; Ar.Serialize(&B, 12);
		BoneNames.Add(FName(N.GetData())); Parents.Add(Par); Bind.Add(B);
	}
	P.SetNumUninitialized(NV); T.SetNumUninitialized(NT); Kind.SetNumUninitialized(NT); BI.SetNumUninitialized(NV * 4); BW.SetNumUninitialized(NV * 4);
	Ar.Serialize(P.GetData(), NV * 12); Ar.Serialize(T.GetData(), NT * 12); Ar.Serialize(Kind.GetData(), NT); Ar.Serialize(BI.GetData(), NV * 4); Ar.Serialize(BW.GetData(), NV * 8);
	if (Ar.IsError()) return false;
	bSculptedArmour = Kind.Contains(uint8(5));
	TArray<FBox3f> Box; Box.Init(FBox3f(ForceInit), NB);
	for (int32 v = 0; v < NV; ++v) for (int32 k = 0; k < 4; ++k) if (BW[v * 4 + k] > 3000) Box[BI[v * 4 + k]] += P[v];
	BoneSpheres.SetNum(NB);
	for (int32 b = 0; b < NB; ++b) BoneSpheres[b] = Box[b].IsValid ? FSphere3f(Box[b].GetCenter(), float(Box[b].GetExtent().Size())) : FSphere3f(FVector3f::ZeroVector, -1.f);
	return true;
}

bool FDinoBodyModel::LoadOrgans(const FString& File)
{
	TSharedPtr<FJsonObject> J = ReadJson(File);
	if (!J) return false;
	const UEnum* E = StaticEnum<EDinoOrgan>();
	const TArray<TSharedPtr<FJsonValue>>* A;
	if (!J->TryGetArrayField(TEXT("organs"), A)) return false;
	for (const TSharedPtr<FJsonValue>& V : *A)
	{
		const FJsonObject& O = *V->AsObject();
		FDinoOrgan G; FString S;
		G.Name = FName(O.GetStringField(TEXT("name")));
		const int64 Val = E->GetValueByNameString(O.GetStringField(TEXT("organ")));
		G.Organ = Val == INDEX_NONE ? EDinoOrgan::Muscle : EDinoOrgan(Val);
		G.Bone = Bone(FName(O.GetStringField(TEXT("bone"))));
		if (G.Bone == INDEX_NONE) { UE_LOG(LogDino, Warning, TEXT("%s: organ %s sits on an unknown bone"), *File, *G.Name.ToString()); continue; }
		S = O.GetStringField(TEXT("shape"));
		FVector3f T1;
		if (S == TEXT("capsule"))
		{
			G.Shape = FDinoOrgan::EShape::Capsule;
			Vec(O, TEXT("a"), T1); G.Center = Pt(T1); Vec(O, TEXT("b"), T1); G.B = Pt(T1); G.R = Num(O, TEXT("r"), 0.05f) * 100.f;
		}
		else
		{
			G.Shape = S == TEXT("ribs") ? FDinoOrgan::EShape::Ribs : FDinoOrgan::EShape::Ellipsoid;
			Vec(O, TEXT("center"), T1); G.Center = Pt(T1); Vec(O, TEXT("axes"), T1); G.Axes = T1 * 100.f;
			const TArray<TSharedPtr<FJsonValue>>* Q;
			if (O.TryGetArrayField(TEXT("rot"), Q) && Q->Num() == 4) // mirrored in Y: x and z of the quaternion change sign
				G.Rot = FQuat4f(-float((*Q)[1]->AsNumber()), float((*Q)[2]->AsNumber()), -float((*Q)[3]->AsNumber()), float((*Q)[0]->AsNumber()));
			G.Thickness = Num(O, TEXT("thickness"), 0.02f) * 100.f; G.Pitch = Num(O, TEXT("pitch"), 0.1f) * 100.f; G.Width = Num(O, TEXT("width"), 0.05f) * 100.f; G.Slant = Num(O, TEXT("slant"), 0.f);
		}
		Organs.Add(G);
	}
	const TSharedPtr<FJsonObject>* MO;
	if (J->TryGetObjectField(TEXT("markers"), MO)) for (const auto& KV : (*MO)->Values) { FVector3f T1; if (Vec(**MO, *FString(KV.Key), T1)) Markers.Add(FName(FString(KV.Key)), Pt(T1)); }
	if (J->TryGetObjectField(TEXT("marker_bones"), MO)) for (const auto& KV : (*MO)->Values) MarkerBones.Add(FName(FString(KV.Key)), FName(KV.Value->AsString()));
	return Organs.Num() > 0;
}

bool FDinoBodyModel::LoadSpecies(const FString& File)
{
	TSharedPtr<FJsonObject> J = ReadJson(File);
	if (!J) return false;
	const FJsonObject& O = *J;
	MassKg = Num(O, TEXT("mass_kg"), MassKg); LengthM = Num(O, TEXT("length_m"), LengthM); HipM = Num(O, TEXT("hip_m"), HipM);
	MinAdultKg = Num(O, TEXT("adult_min_kg"), 0.f);
	MaxAdultKg = Num(O, TEXT("adult_max_kg"), 0.f);
	MinAdultM = Num(O, TEXT("adult_min_m"), 0.f);
	MaxAdultM = Num(O, TEXT("adult_max_m"), 0.f);
	TopSpeed = Num(O, TEXT("top_speed"), 8.f) * 100.f; FleeSeconds = Num(O, TEXT("flee_seconds"), FleeSeconds);
	MaleSize = Num(O, TEXT("male_size"), MaleSize); FemaleSize = Num(O, TEXT("female_size"), FemaleSize); SizeSpread = Num(O, TEXT("size_spread"), SizeSpread);
	CalfSize = Num(O, TEXT("calf_size"), CalfSize); RareCoat = Num(O, TEXT("rare_coat"), RareCoat);
	HideCm = Num(O, TEXT("hide_cm"), HideCm); HideSigma = Num(O, TEXT("hide_sigma"), HideSigma); MeatShare = Num(O, TEXT("meat_share"), MeatShare);
	FootFore = Num(O, TEXT("foot_fore"), 0.4f) * 100.f; FootHind = Num(O, TEXT("foot_hind"), 0.5f) * 100.f;
	O.TryGetStringField(TEXT("weight_class"), WeightClass); O.TryGetBoolField(TEXT("quadruped"), bQuadruped);
	const TArray<TSharedPtr<FJsonValue>>* A; const TSharedPtr<FJsonObject>* M;
	if (O.TryGetArrayField(TEXT("age_mix"), A)) for (int32 i = 0; i < FMath::Min(4, A->Num()); ++i) AgeMix[i] = float((*A)[i]->AsNumber());
	if (O.TryGetObjectField(TEXT("calf_bones"), M)) for (const auto& KV : (*M)->Values) CalfBones.Add(FName(FString(KV.Key)), float(KV.Value->AsNumber()));

	auto BonesOf = [this](const FJsonObject& X, TSet<int32>& Out)
	{
		TArray<FString> N; X.TryGetStringArrayField(TEXT("bones"), N);
		for (const FString& S : N) for (int32 b = 0; b < BoneNames.Num(); ++b)
			if (S.EndsWith(TEXT("*")) ? BoneNames[b].ToString().StartsWith(S.LeftChop(1)) : BoneNames[b] == FName(S)) Out.Add(b);
	};
	const UEnum* E = StaticEnum<EDinoOrgan>();
	if (O.TryGetArrayField(TEXT("fills"), A)) for (const auto& V : *A)
	{
		const FJsonObject& X = *V->AsObject(); TSet<int32> B; BonesOf(X, B);
		FDinoTissue T1; T1.Density = Num(X, TEXT("density"), 1300.f); T1.Sigma = Num(X, TEXT("sigma"), 10.f);
		const int64 G = E->GetValueByNameString(X.GetStringField(TEXT("organ")));
		for (int32 b : B) Fills.Add(b, {G == INDEX_NONE ? EDinoOrgan::Bone : EDinoOrgan(G), T1});
	}
	if (O.TryGetArrayField(TEXT("armour"), A)) for (const auto& V : *A)
	{
		const FJsonObject& X = *V->AsObject(); FDinoArmour R; BonesOf(X, R.Bones);
		R.MinNormalZ = Num(X, TEXT("min_normal_z"), -1.f); R.MinZ = Num(X, TEXT("min_z"), -1e6f) * 100.f; R.Thickness = Num(X, TEXT("thickness_cm"), 3.f);
		R.Sigma = Num(X, TEXT("sigma"), 600.f); R.Coverage = Num(X, TEXT("coverage"), 1.f); R.DeflectDeg = Num(X, TEXT("deflect_deg"), 50.f); R.Cell = Num(X, TEXT("cell_cm"), 14.f);
		Armour.Add(R);
	}
	if (O.TryGetArrayField(TEXT("weapons"), A)) for (const auto& V : *A)
	{
		const FJsonObject& X = *V->AsObject(); FDinoWeaponDef W;
		W.Name = FName(X.GetStringField(TEXT("name"))); W.Radius = Num(X, TEXT("radius"), 0.2f) * 100.f; W.Severity = Num(X, TEXT("severity"), 0.5f); W.MinSpeed = Num(X, TEXT("min_speed"), 1.f) * 100.f;
		const TArray<TSharedPtr<FJsonValue>>* Pts;
		if (X.TryGetArrayField(TEXT("points"), Pts)) for (const auto& Q : *Pts)
		{
			// a marker name of rig.json, or a bone name, or {"bone":..,"at":[x,y,z]}
			if (Q->Type == EJson::Object)
			{
				FVector3f T1(0); Vec(*Q->AsObject(), TEXT("at"), T1); const int32 b = Bone(FName(Q->AsObject()->GetStringField(TEXT("bone"))));
				if (b != INDEX_NONE) W.Points.Add({b, Pt(T1)});
				continue;
			}
			const FName N(Q->AsString());
			if (const FVector3f* K = Markers.Find(N)) { const FName* BN = MarkerBones.Find(N); const int32 b = Bone(BN ? *BN : FName("head")); if (b != INDEX_NONE) W.Points.Add({b, *K}); }
			else { const int32 b = Bone(N); if (b != INDEX_NONE) W.Points.Add({b, Bind[b]}); }
		}
		if (W.Points.Num()) Weapons.Add(W);
	}
	if (O.TryGetObjectField(TEXT("voice"), M)) for (const auto& KV : (*M)->Values)
	{
		const TArray<TSharedPtr<FJsonValue>>& X = KV.Value->AsArray(); FDinoVoice N;
		if (X.Num() > 1) { N.Sound = FName(X[0]->AsString()); N.Db = float(X[1]->AsNumber()); Voices.Add(FName(FString(KV.Key)), N); }
	}
	if (O.TryGetArrayField(TEXT("coats"), A)) for (const auto& V : *A)
	{
		const FJsonObject& X = *V->AsObject(); FDinoCoat C; FVector3f T1(1);
		C.Hue = Num(X, TEXT("hue"), 0.f); C.Saturation = Num(X, TEXT("saturation"), 1.f); C.Value = Num(X, TEXT("value"), 1.f); C.Contrast = Num(X, TEXT("contrast"), 1.f); C.TintAmount = Num(X, TEXT("tint_amount"), 0.f); C.Pattern = Num(X, TEXT("pattern"), 0.06f);
		Vec(X, TEXT("tint"), T1); C.Tint = FLinearColor(T1.X, T1.Y, T1.Z); Coats.Add(C);
	}
	while (Coats.Num() < 4) Coats.Add(FDinoCoat());
	return true;
}
