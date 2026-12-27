#include "Import/DmeshFile.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "SkeletalMeshAttributes.h"
#include "StaticMeshAttributes.h"
#include "BoneWeights.h"
#include "Async/ParallelFor.h"

bool FDmeshFile::Load(const FString& Path)
{
	if (!FFileHelper::LoadFileToArray(Bytes, *Path)) { Error = TEXT("cannot read file ") + Path; return false; }
	if (Bytes.Num() < 12 || FMemory::Memcmp(Bytes.GetData(), "DMESH1\0\0", 8) != 0) { Error = TEXT("not a .dmesh file: ") + Path; return false; }
	uint32 HeadLen; FMemory::Memcpy(&HeadLen, Bytes.GetData() + 8, 4);
	const int64 Base = 12 + (int64)HeadLen;
	if (Base > Bytes.Num()) { Error = TEXT("truncated header"); return false; }
	const FUTF8ToTCHAR Text(reinterpret_cast<const ANSICHAR*>(Bytes.GetData() + 12), HeadLen);
	TSharedPtr<FJsonObject> J;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(FString(Text.Length(), Text.Get())), J) || !J) { Error = TEXT("broken json header"); return false; }

	for (const auto& KV : J->GetObjectField(TEXT("arrays"))->Values)
	{
		const TSharedPtr<FJsonObject> A = KV.Value->AsObject();
		FDmeshArray R; R.Type = A->GetStringField(TEXT("dtype"));
		for (const auto& S : A->GetArrayField(TEXT("shape"))) R.Shape.Add((int64)S->AsNumber());
		const int64 Off = (int64)A->GetNumberField(TEXT("offset")), Size = (int64)A->GetNumberField(TEXT("bytes"));
		const FString Key(*KV.Key);
		if (Base + Off + Size > Bytes.Num()) { Error = TEXT("truncated array ") + Key; return false; }
		R.Data = Bytes.GetData() + Base + Off;
		const TCHAR* Want = Key == TEXT("T") ? TEXT("uint32") : (Key == TEXT("MAT") || Key == TEXT("BI")) ? TEXT("uint16") : TEXT("float32");
		if (R.Type != Want) { Error = FString::Printf(TEXT("array %s is %s, expected %s"), *Key, *R.Type, Want); return false; }
		Arrays.Add(Key, R);
	}
	for (const TCHAR* K : { TEXT("P"), TEXT("T"), TEXT("N"), TEXT("MAT") })
		if (!Arrays.Contains(K)) { Error = FString::Printf(TEXT("array %s is missing"), K); return false; }
	const int64 NV = Arrays[TEXT("P")].Rows(), NT = Arrays[TEXT("T")].Rows();
	const uint32* T = reinterpret_cast<const uint32*>(Arrays[TEXT("T")].Data);
	for (int64 i = 0; i < NT * 3; ++i) if (T[i] >= NV) { Error = TEXT("triangle index out of range"); return false; }
	const float* P = reinterpret_cast<const float*>(Arrays[TEXT("P")].Data);
	for (int64 i = 0; i < NV * 3; ++i) if (!FMath::IsFinite(P[i])) { Error = TEXT("positions contain nan"); return false; }

	J->TryGetStringArrayField(TEXT("materials"), Materials);
	J->TryGetStringArrayField(TEXT("morphs"), Morphs);
	const uint16* M = reinterpret_cast<const uint16*>(Arrays[TEXT("MAT")].Data);
	int32 MaxSlot = 0; for (int64 i = 0; i < NT; ++i) MaxSlot = FMath::Max<int32>(MaxSlot, M[i]);
	while (Materials.Num() <= MaxSlot) Materials.Add(FString::Printf(TEXT("Slot%d"), Materials.Num()));

	const TArray<TSharedPtr<FJsonValue>>* B = nullptr;
	if (J->TryGetArrayField(TEXT("bones"), B))
	{
		for (const auto& V : *B)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FDmeshBone Bone; Bone.Name = FName(*O->GetStringField(TEXT("name")));
			Bone.Parent = O->HasTypedField<EJson::Number>(TEXT("parent")) ? (int32)O->GetNumberField(TEXT("parent")) : INDEX_NONE;
			float p[3], q[4] = { 1,0,0,0 };
			const auto& JP = O->GetArrayField(TEXT("pos")); for (int k = 0; k < 3; ++k) p[k] = (float)JP[k]->AsNumber();
			const TArray<TSharedPtr<FJsonValue>>* JQ = nullptr;
			if (O->TryGetArrayField(TEXT("quat"), JQ)) for (int k = 0; k < 4; ++k) q[k] = (float)(*JQ)[k]->AsNumber();
			Bone.World = FTransform(FQuat(Rot(q)), FVector(Pos(p)));
			if (Bone.Parent >= Bones.Num()) { Error = FString::Printf(TEXT("bone %s comes before its parent"), *Bone.Name.ToString()); return false; }
			Bone.Local = Bone.Parent >= 0 ? Bone.World.GetRelativeTransform(Bones[Bone.Parent].World) : Bone.World;
			Bones.Add(Bone);
		}
	}
	const TSharedPtr<FJsonObject>* JA = nullptr;
	if (J->TryGetObjectField(TEXT("anims"), JA))
	{
		for (const auto& KV : (*JA)->Values)
		{
			FDmeshAnim A; A.Name = FString(*KV.Key);
			A.Fps = KV.Value->AsObject()->GetNumberField(TEXT("fps"));
			A.Loc = Arrays.Find(FString::Printf(TEXT("ANIM_%s_loc"), *A.Name)); A.Quat = Arrays.Find(FString::Printf(TEXT("ANIM_%s_quat"), *A.Name));
			A.Scale = Arrays.Find(FString::Printf(TEXT("ANIM_%s_scale"), *A.Name));
			if (!A.Loc || !A.Quat || A.Loc->Shape.Num() != 3 || A.Quat->Shape.Num() != 3 || A.Loc->Shape[1] != Bones.Num() || A.Quat->Shape[1] != Bones.Num() || A.Loc->Shape[0] != A.Quat->Shape[0])
			{ Error = FString::Printf(TEXT("animation %s has wrong array shapes (want frames x %d bones)"), *A.Name, Bones.Num()); return false; }
			A.Frames = (int32)A.Loc->Shape[0];
			Anims.Add(A);
		}
	}
	return true;
}

static float SrgbToLinearExact(float C) { return C <= 0.04045f ? C / 12.92f : FMath::Pow((C + 0.055f) / 1.055f, 2.4f); }

bool FDmeshFile::ToMeshDescription(FMeshDescription& Out, bool bSkeletal, TArray<int32>& OutUsedSlots, int32& OutSkippedTris) const
{
	const int32 NV = NumVerts(), NT = NumTris();
	const FDmeshArray& P = Arrays[TEXT("P")]; const FDmeshArray& N = Arrays[TEXT("N")];
	const uint32* T = reinterpret_cast<const uint32*>(Arrays[TEXT("T")].Data);
	const uint16* M = reinterpret_cast<const uint16*>(Arrays[TEXT("MAT")].Data);
	const FDmeshArray* Col = Find(TEXT("COL"));
	TArray<const FDmeshArray*> UV;
	for (int k = 0; k < 4; ++k) { const FDmeshArray* U = Find(*FString::Printf(TEXT("UV%d"), k)); if (!U) break; UV.Add(U); }
	const int32 NumUV = FMath::Max(1, UV.Num());

	FStaticMeshAttributes SA(Out); FSkeletalMeshAttributes KA(Out);
	if (bSkeletal) KA.Register(); else SA.Register();
	Out.SuspendVertexInstanceIndexing(); Out.SuspendEdgeIndexing(); Out.SuspendPolygonIndexing(); Out.SuspendPolygonGroupIndexing(); Out.SuspendUVIndexing();
	Out.ReserveNewVertices(NV); Out.ReserveNewVertexInstances(NT * 3); Out.ReserveNewTriangles(NT); Out.ReserveNewEdges(NT * 3 / 2 + 16);
	SA.GetVertexInstanceUVs().SetNumChannels(NumUV); Out.SetNumUVChannels(NumUV);

	TArray<FPolygonGroupID> Groups; Groups.Init(FPolygonGroupID(INDEX_NONE), Materials.Num());
	TArray<int32> Used; Used.Init(bSkeletal ? 1 : 0, Materials.Num());
	for (int32 i = 0; i < NT; ++i) Used[M[i]] = 1;
	auto Slots = SA.GetPolygonGroupMaterialSlotNames();
	for (int32 s = 0; s < Materials.Num(); ++s) if (Used[s]) { Groups[s] = Out.CreatePolygonGroup(); Slots.Set(Groups[s], FName(*Materials[s])); OutUsedSlots.Add(s); }

	auto VP = SA.GetVertexPositions();
	for (int32 i = 0; i < NV; ++i) { const FVertexID V = Out.CreateVertex(); VP.Set(V, Pos(P.F(i))); }

	auto VN = SA.GetVertexInstanceNormals(); auto VC = SA.GetVertexInstanceColors(); auto VU = SA.GetVertexInstanceUVs();
	TArray<FVector4f> Colors;
	if (Col)
	{
		// The material must read the same numbers as in the file. Static meshes are stored with a gamma encoding (undo it here), skeletal ones are not.
		Colors.SetNumUninitialized(NV);
		for (int32 i = 0; i < NV; ++i)
		{
			const float* c = Col->F(i); FVector4f v(FMath::Clamp(c[0], 0.f, 1.f), FMath::Clamp(c[1], 0.f, 1.f), FMath::Clamp(c[2], 0.f, 1.f), FMath::Clamp(c[3], 0.f, 1.f));
			if (!bSkeletal) v = FVector4f(SrgbToLinearExact(v.X), SrgbToLinearExact(v.Y), SrgbToLinearExact(v.Z), v.W);
			Colors[i] = v;
		}
	}
	TArray<int32> InstanceSource; InstanceSource.Reserve(NT * 3);
	OutSkippedTris = 0;
	for (int32 t = 0; t < NT; ++t)
	{
		const uint32 A = T[t * 3], B = T[t * 3 + 1], C = T[t * 3 + 2];
		if (A == B || B == C || A == C) { ++OutSkippedTris; continue; }
		FVertexInstanceID VI[3];
		for (int k = 0; k < 3; ++k)
		{
			const int32 v = (int32)T[t * 3 + k];
			VI[k] = Out.CreateVertexInstance(FVertexID(v)); InstanceSource.Add(v);
			VN.Set(VI[k], Dir(N.F(v)).GetSafeNormal(UE_SMALL_NUMBER, FVector3f::UpVector));
			if (Col) VC.Set(VI[k], Colors[v]);
			for (int32 u = 0; u < NumUV; ++u) VU.Set(VI[k], u, UV.IsValidIndex(u) ? Uv(UV[u]->F(v)) : FVector2f::ZeroVector);
		}
		Out.CreateTriangle(Groups[M[t]], VI);
	}

	if (bSkeletal)
	{
		KA.ReserveNewBones(Bones.Num());
		auto BNames = KA.GetBoneNames(); auto BPar = KA.GetBoneParentIndices(); auto BPose = KA.GetBonePoses();
		for (const FDmeshBone& Bn : Bones) { const FBoneID Id = KA.CreateBone(); BNames.Set(Id, Bn.Name); BPar.Set(Id, Bn.Parent); BPose.Set(Id, Bn.Local); }

		const FDmeshArray* BI = Find(TEXT("BI")); const FDmeshArray* BW = Find(TEXT("BW"));
		FSkinWeightsVertexAttributesRef W = KA.GetVertexSkinWeights();
		const int32 K = BI ? (int32)BI->Cols() : 0;
		for (int32 i = 0; i < NV; ++i)
		{
			TArray<UE::AnimationCore::FBoneWeight, TInlineAllocator<16>> L;
			for (int32 k = 0; k < K; ++k)
			{
				const float w = BW->F(i)[k]; const uint16 b = reinterpret_cast<const uint16*>(BI->Data)[i * K + k];
				if (w > 0.00005f) L.Add(UE::AnimationCore::FBoneWeight(b, w));
			}
			if (!L.Num()) L.Add(UE::AnimationCore::FBoneWeight(0, 1.0f));
			W.Set(FVertexID(i), UE::AnimationCore::FBoneWeights::Create(L));
		}

		if (Morphs.Num())
		{
			// Smooth normals over welded positions, so that uv seams do not open while a shape is blended in.
			TArray<int32> Weld; Weld.SetNumUninitialized(NV); TMap<FIntVector, int32> Map; Map.Reserve(NV);
			for (int32 i = 0; i < NV; ++i) { const FVector3f p = VP[FVertexID(i)]; const FIntVector Key(FMath::RoundToInt(p.X * 500), FMath::RoundToInt(p.Y * 500), FMath::RoundToInt(p.Z * 500)); Weld[i] = Map.FindOrAdd(Key, i); }
			auto Smooth = [&](const TArray<FVector3f>& Q)
			{
				TArray<FVector3f> R; R.Init(FVector3f::ZeroVector, NV);
				for (int32 t = 0; t < NT; ++t)
				{
					const FVector3f F = FVector3f::CrossProduct(Q[T[t * 3 + 2]] - Q[T[t * 3]], Q[T[t * 3 + 1]] - Q[T[t * 3]]);
					for (int k = 0; k < 3; ++k) R[Weld[T[t * 3 + k]]] += F;
				}
				for (FVector3f& r : R) r = r.GetSafeNormal();
				return R;
			};
			TArray<FVector3f> Q0; Q0.SetNumUninitialized(NV); for (int32 i = 0; i < NV; ++i) Q0[i] = VP[FVertexID(i)];
			const TArray<FVector3f> N0 = Smooth(Q0);
			for (const FString& Name : Morphs)
			{
				const FDmeshArray& D = Arrays[TEXT("MORPH_") + Name];
				KA.RegisterMorphTargetAttribute(FName(*Name), true);
				auto DP = KA.GetVertexMorphPositionDelta(FName(*Name)); auto DN = KA.GetVertexInstanceMorphNormalDelta(FName(*Name));
				TArray<FVector3f> Q1 = Q0;
				for (int32 i = 0; i < NV; ++i) { const FVector3f d = Pos(D.F(i)); DP.Set(FVertexID(i), d); Q1[i] += d; }
				const TArray<FVector3f> N1 = Smooth(Q1);
				for (int32 i = 0; i < InstanceSource.Num(); ++i)
				{
					const int32 w = Weld[InstanceSource[i]];
					// rotate the given normal by the rotation of the smooth one
					const FVector3f n = VN[FVertexInstanceID(i)];
					DN.Set(FVertexInstanceID(i), FQuat4f::FindBetweenNormals(N0[w], N1[w]).RotateVector(n) - n);
				}
			}
		}
	}
	Out.ResumeVertexInstanceIndexing(); Out.ResumeEdgeIndexing(); Out.ResumePolygonIndexing(); Out.ResumePolygonGroupIndexing(); Out.ResumeUVIndexing();
	return true;
}

bool FDmeshFile::ToReferenceSkeleton(FReferenceSkeleton& Out, FString& OutError) const
{
	if (!Bones.Num()) { OutError = TEXT("the file has no bones"); return false; }
	TSet<FName> Names;
	for (int32 i = 0; i < Bones.Num(); ++i)
	{
		if (Names.Contains(Bones[i].Name)) { OutError = TEXT("bone name used twice: ") + Bones[i].Name.ToString(); return false; }
		Names.Add(Bones[i].Name);
		if (i > 0 && Bones[i].Parent < 0) { OutError = TEXT("more than one root bone: ") + Bones[i].Name.ToString(); return false; }
	}
	Out.Empty();
	FReferenceSkeletonModifier Mod(Out, nullptr);
	for (const FDmeshBone& B : Bones) Mod.Add(FMeshBoneInfo(B.Name, B.Name.ToString(), B.Parent), B.Local);
	return true;
}
