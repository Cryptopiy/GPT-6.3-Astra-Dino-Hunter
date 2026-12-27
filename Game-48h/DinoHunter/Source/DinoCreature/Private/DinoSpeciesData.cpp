#include "DinoSpeciesData.h"
#include "Dom/JsonObject.h"
#include "Engine/SkeletalMesh.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "ReferenceSkeleton.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

FDinoGaitKey FDinoSpeciesData::Gait(float V) const
{
	if (!Gaits.Num()) return FDinoGaitKey();
	if (V <= Gaits[0].Speed) return Gaits[0];
	for (int32 i = 1; i < Gaits.Num(); ++i)
	{
		if (V > Gaits[i].Speed) continue;
		const FDinoGaitKey &A = Gaits[i - 1], &B = Gaits[i];
		const float T = (V - A.Speed) / FMath::Max(B.Speed - A.Speed, 0.01f);
		FDinoGaitKey K;
		K.Speed = V;
		K.Stride = FMath::Lerp(A.Stride, B.Stride, T);
		K.Duty = FMath::Lerp(A.Duty, B.Duty, T);
		// The order of the feet changes quickly in the middle between two gaits, animals do not stay in between.
		const float S = FMath::SmoothStep(0.25f, 0.75f, T);
		for (int32 k = 0; k < 4; ++k) K.Off[k] = FMath::Lerp(A.Off[k], B.Off[k], S);
		K.Lift = FMath::Lerp(A.Lift, B.Lift, T);
		K.Bounce = FMath::Lerp(A.Bounce, B.Bounce, T);
		K.Sway = FMath::Lerp(A.Sway, B.Sway, T);
		K.Width = FMath::Lerp(A.Width, B.Width, T);
		K.Lean = FMath::Lerp(A.Lean, B.Lean, T);
		return K;
	}
	return Gaits.Last();
}

void FDinoSpeciesData::ReadSkeleton(const FReferenceSkeleton& R)
{
	const int32 N = R.GetRawBoneNum();
	BoneNames.SetNum(N);
	Parent.SetNum(N);
	Ref.SetNum(N);
	for (int32 i = 0; i < N; ++i)
	{
		BoneNames[i] = R.GetRawRefBoneInfo()[i].Name;
		Parent[i] = R.GetRawRefBoneInfo()[i].ParentIndex;
		Ref[i] = Parent[i] == INDEX_NONE ? R.GetRawRefBonePose()[i] : R.GetRawRefBonePose()[i] * Ref[Parent[i]];
	}
}

void FDinoSpeciesData::Defaults(const TSharedPtr<FJsonObject>& J)
{
	auto F = [&](const TCHAR* S) { return FindBone(FName(S)); };
	auto Chain = [&](const TCHAR* Pre, TArray<int32>& Out)
	{
		Out.Reset();
		for (int32 i = 1; i < 40; ++i) { const int32 b = FindBone(FName(*FString::Printf(TEXT("%s_%02d"), Pre, i))); if (b == INDEX_NONE) break; Out.Add(b); }
	};
	Pelvis = F(TEXT("pelvis")); Head = F(TEXT("head")); Jaw = F(TEXT("jaw"));
	EyeL = F(TEXT("eye_l")); EyeR = F(TEXT("eye_r")); LidUpL = F(TEXT("lid_up_l")); LidUpR = F(TEXT("lid_up_r")); LidLoL = F(TEXT("lid_lo_l")); LidLoR = F(TEXT("lid_lo_r"));
	Throat = F(TEXT("throat")); Belly = F(TEXT("belly")); Chest = F(TEXT("chest"));
	// Broad pads belong to the whole hand: then the hand is planted, not the finger.
	FString Plant;
	const bool bHand = J && J->TryGetStringField(TEXT("plant_front"), Plant) && Plant == TEXT("hand");
	Chain(TEXT("spine"), Spine); Chain(TEXT("neck"), Neck); Chain(TEXT("tail"), Tail);
	for (int32 Side = 0; Side < 2; ++Side)
	{
		auto& Fan = FlightFeathers[Side];
		Fan.Reset();
		for (int32 K = 1; K <= 32; ++K)
		{
			const int32 Bone = FindBone(FName(*FString::Printf(TEXT("vane_%02d_%s"), K, Side ? TEXT("r") : TEXT("l"))));
			if (Bone == INDEX_NONE) break;
			Fan.Add(Bone);
		}
	}
	const TCHAR* Names[2][6] = { { TEXT(""), TEXT("thigh"), TEXT("shin"), TEXT("meta"), TEXT("foot"), TEXT("toe") }, { TEXT("scapula"), TEXT("humerus"), TEXT("forearm"), TEXT("hand"), TEXT("finger"), TEXT("finger_tip") } };
	for (int32 i = 0; i < 4; ++i)
	{
		FDinoLegRig& L = Leg[i];
		L.bFront = i >= 2;
		L.Side = (i & 1) ? 1.f : -1.f;
		auto G = [&](int32 k) { return FindBone(FName(*FString::Printf(TEXT("%s%s"), Names[L.bFront ? 1 : 0][k], (i & 1) ? TEXT("_r") : TEXT("_l")))); };
		L.Girdle = L.bFront ? G(0) : INDEX_NONE;
		L.A = G(1); L.B = G(2); L.C = G(3); L.End = G(4); L.Tip = G(5);
		if (L.bFront && bHand) { L.bTwo = true; L.End = L.C; L.Tip = G(4); }
		L.bValid = L.A >= 0 && L.B >= 0 && L.C >= 0 && L.End >= 0;
		if (!L.bValid) continue;
		L.Hip = Ref[L.A].GetLocation(); L.Knee = Ref[L.B].GetLocation(); L.Ankle = Ref[L.C].GetLocation(); L.Foot = Ref[L.End].GetLocation();
		L.Toe = L.Tip >= 0 ? Ref[L.Tip].GetLocation() : L.Foot + FVector(10, 0, 0);
		L.La = (float)FVector::Dist(L.Hip, L.Knee); L.Lb = (float)FVector::Dist(L.Knee, L.Ankle); L.Lc = (float)FVector::Dist(L.Ankle, L.Foot);
		L.N0 = FVector::CrossProduct(FVector::XAxisVector, L.Foot - L.Hip).GetSafeNormal(UE_SMALL_NUMBER, FVector::YAxisVector);
		const FVector D = (L.Ankle - L.Hip).GetSafeNormal();
		FVector P = L.Knee - L.Hip;
		P -= D * FVector::DotProduct(P, D);
		L.Pole = (P.GetSafeNormal() + FVector(L.bFront ? -0.3 : 0.3, 0, 0)).GetSafeNormal();
		L.SoleZ = (float)L.Foot.Z;
		L.ToeReach = 0.f;
		for (int32 b = L.End + 1; b < Ref.Num(); ++b)
		{
			int32 Up = Parent[b];
			while (Up > L.End) Up = Parent[Up];
			if (Up == L.End) L.ToeReach = FMath::Max(L.ToeReach, (float)(Ref[b].GetLocation().X - L.Foot.X));
		}
		L.ToeReach += 0.06f * (float)Ref[FindBone(TEXT("thigh_l"))].GetLocation().Z;
	}
	HipH = Leg[0].bValid ? (float)Leg[0].Hip.Z : 100.f;
	ShoulderH = HasFront() ? (float)Leg[2].Hip.Z : HipH;
	TrunkL = HasFront() ? (float)(Leg[2].Hip.X - Leg[0].Hip.X) : HipH;
	// Arms that end high above the ground do not carry weight.
	bBiped = !HasFront() || Leg[2].Foot.Z > 0.2 * HipH;
	const float H = HipH / 100.f;
	const float Fr = FMath::Sqrt(9.81f * H);      // speed at Froude number 1
	WalkSpeed = 0.26f * Fr; RunSpeed = 1.3f * Fr; MaxSpeed = 1.8f * Fr;
	Pivot = bBiped ? 0.05f : 0.42f;
	const float Big = FMath::Clamp(FMath::Loge(MassKg / 100.f) / FMath::Loge(80.f), 0.f, 1.f);   // 0 at 100 kg, 1 at 8 t
	Accel = FMath::Lerp(6.f, 2.2f, Big); Decel = FMath::Lerp(8.f, 2.8f, Big);
	TurnStand = FMath::Lerp(160.f, 42.f, Big); TurnMove = FMath::Lerp(170.f, 45.f, Big);
	LatAccel = FMath::Lerp(7.f, 3.f, Big);
	SpringHz = FMath::Lerp(2.6f, 1.15f, Big);
	HeadHz = FMath::Lerp(2.4f, 0.8f, Big);
	TailHz = FMath::Lerp(2.0f, 0.85f, Big);
	BreathPerMin = FMath::Lerp(24.f, 9.f, Big);
	BreathCm = 0.011f * HipH;
	BodyRadius = 0.42f * HipH;
	BellyClear = 0.40f * HipH;
	auto Stride = [&](float V) { return FMath::Max(0.55f, 2.3f * FMath::Pow(V * V / (9.81f * H), 0.3f)) * H; };
	Gaits.Reset();
	auto Key = [&](float Rel, float Duty, float O1, float O2, float O3, float Lift, float Bounce, float Sway, float Width, float Lean)
	{
		FDinoGaitKey K;
		K.Speed = Rel * Fr; K.Stride = Stride(K.Speed); K.Duty = Duty; K.Off[0] = 0; K.Off[1] = O1; K.Off[2] = O2; K.Off[3] = O3;
		K.Lift = Lift * HipH; K.Bounce = Bounce; K.Sway = Sway; K.Width = Width; K.Lean = Lean;
		Gaits.Add(K);
	};
	if (bBiped)
	{
		Key(0.00f, 0.74f, .5f, .5f, 1.f, 0.07f, 0.2f, 1.0f, 0.85f, 0.f);
		Key(0.26f, 0.66f, .5f, .5f, 1.f, 0.09f, 0.3f, 1.0f, 0.60f, 0.f);
		Key(0.60f, 0.57f, .5f, .5f, 1.f, 0.12f, 0.5f, 0.7f, 0.42f, -1.f);
		Key(1.10f, 0.45f, .5f, .5f, 1.f, 0.17f, 0.8f, 0.4f, 0.30f, -3.f);
		Key(1.80f, 0.36f, .5f, .5f, 1.f, 0.22f, 0.9f, 0.3f, 0.22f, -5.f);
	}
	else
	{
		Key(0.00f, 0.80f, .5f, .25f, .75f, 0.045f, 0.2f, 1.0f, 1.00f, 0.f);
		Key(0.26f, 0.70f, .5f, .23f, .73f, 0.060f, 0.3f, 1.0f, 0.92f, 0.f);
		Key(0.52f, 0.61f, .5f, .28f, .78f, 0.080f, 0.5f, 0.8f, 0.85f, 0.f);
		Key(0.80f, 0.48f, .5f, .48f, .98f, 0.110f, 0.8f, 0.5f, 0.78f, 1.f);
		Key(1.15f, 0.42f, .42f, .50f, .94f, 0.130f, 0.8f, 0.4f, 0.72f, 0.f);
		Key(1.65f, 0.35f, .18f, .54f, .72f, 0.150f, 0.8f, 0.3f, 0.66f, -1.f);
	}
	if (Head >= 0) { const FVector H0 = Ref[Head].GetLocation(); Muzzle = H0 + Ref[Head].GetRotation().GetAxisX() * 0.45 * HipH; HornTip = Muzzle; }
	PrintHindCm = 0.24f * HipH;
	PrintFrontCm = 0.19f * HipH;
	// Organs from the proportions; a species file gives better ones.
	Organs.Reset();
	if (Head >= 0 && Neck.Num() && Spine.Num())
	{
		auto Add = [&](EDinoHitZone Z, int32 Bone, const FVector& A, const FVector& B, float R) { FDinoOrgan O; O.Zone = Z; O.Bone = Bone; O.A = A; O.B = B; O.R = R; Organs.Add(O); };
		const FVector H0 = Ref[Head].GetLocation(), Eye = EyeL >= 0 && EyeR >= 0 ? 0.5 * (Ref[EyeL].GetLocation() + Ref[EyeR].GetLocation()) : H0 + FVector(0.15 * HipH, 0, 0);
		Add(EDinoHitZone::Brain, Head, FMath::Lerp(Eye, H0, 0.35) + FVector(0, 0, 0.03 * HipH), FMath::Lerp(Eye, H0, 0.7) + FVector(0, 0, 0.03 * HipH), 0.042f * HipH);
		int32 Prev = Pelvis;
		TArray<int32> Line = Spine;
		Line.Append(Neck);
		Line.Add(Head);
		for (int32 b : Line) { Add(EDinoHitZone::Spine, Prev, Ref[Prev].GetLocation(), Ref[b].GetLocation(), 0.030f * HipH); Prev = b; }
		const int32 Ch = Spine.Last(), Mid = Spine[Spine.Num() / 2];
		const float Top = (float)Ref[Ch].GetLocation().Z, Bot = 0.42f * HipH, Xs = HasFront() ? (float)Leg[2].Hip.X : (float)Ref[Ch].GetLocation().X;
		auto At = [&](float X, float K) { return FVector(X, 0, FMath::Lerp(Bot, Top, K)); };
		Add(EDinoHitZone::Heart, Ch, At(Xs - 0.06f * HipH, 0.30f), At(Xs - 0.12f * HipH, 0.40f), 0.075f * HipH);
		for (float Sd : { -1.f, 1.f }) Add(EDinoHitZone::Lungs, Ch, At(Xs + 0.02f * HipH, 0.58f) + FVector(0, Sd * 0.11 * HipH, 0), At(Xs - 0.38f * TrunkL, 0.66f) + FVector(0, Sd * 0.13 * HipH, 0), 0.105f * HipH);
		Add(EDinoHitZone::Gut, Mid, At((float)Ref[Pelvis].GetLocation().X + 0.12f * TrunkL, 0.42f), At(Xs - 0.42f * TrunkL, 0.32f), 0.19f * HipH);
	}
	Bulges.Reset();
	for (int32 i = 0; i < BoneNames.Num(); ++i)
	{
		const FString N = BoneNames[i].ToString();
		if (!N.StartsWith(TEXT("bulge_"))) continue;
		const bool bRight = N.EndsWith(TEXT("_r")), bFore = N.Contains(TEXT("triceps")) || N.Contains(TEXT("deltoid"));
		const bool bBack = N.Contains(TEXT("triceps")) || N.Contains(TEXT("ham")) || N.Contains(TEXT("calf"));
		Bulges.Add({ i, (bFore ? 2 : 0) + (bRight ? 1 : 0), FVector(bBack ? -0.7 : 0.1, bRight ? 0.7 : -0.7, 0).GetSafeNormal(), 0.012f * HipH });
	}
	Jiggles.Reset();
	if (Belly >= 0) Jiggles.Add({ Belly, FMath::Lerp(4.f, 1.9f, Big), 0.28f, 1.f, 0.035f * HipH });
	if (Chest >= 0) Jiggles.Add({ Chest, FMath::Lerp(5.f, 2.4f, Big), 0.30f, 1.f, 0.02f * HipH });
	if (Throat >= 0) Jiggles.Add({ Throat, FMath::Lerp(5.f, 2.6f, Big), 0.25f, 1.f, 0.02f * HipH });
	for (int32 i = 0; i < BoneNames.Num(); ++i)
	{
		const FString N = BoneNames[i].ToString();
		if (N.StartsWith(TEXT("mus_")) || N.StartsWith(TEXT("jig_")) || N.StartsWith(TEXT("bulge_"))) Jiggles.Add({ i, FMath::Lerp(6.f, 3.2f, Big), 0.22f, 1.f, 0.02f * HipH });
	}
}

void FDinoSpeciesData::Apply(const TSharedPtr<FJsonObject>& J)
{
	auto Num = [&](const TCHAR* K, float& V) { double D; if (J->TryGetNumberField(K, D)) V = (float)D; };
	auto Vec = [&](const TSharedPtr<FJsonObject>& O, const TCHAR* K, FVector& V) { const TArray<TSharedPtr<FJsonValue>>* A; if (O->TryGetArrayField(K, A) && A->Num() >= 3) V = FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), (*A)[2]->AsNumber()); };
	J->TryGetStringField(TEXT("mesh"), Mesh);
	bool B;
	if (J->TryGetBoolField(TEXT("biped"), B)) bBiped = B;
	struct { const TCHAR* K; float* V; } T[] = {
		{ TEXT("biped_above"), &BipedAbove }, { TEXT("pivot"), &Pivot }, { TEXT("walk_speed"), &WalkSpeed }, { TEXT("run_speed"), &RunSpeed }, { TEXT("max_speed"), &MaxSpeed },
		{ TEXT("accel"), &Accel }, { TEXT("decel"), &Decel }, { TEXT("turn_stand"), &TurnStand }, { TEXT("turn_move"), &TurnMove }, { TEXT("lat_accel"), &LatAccel },
		{ TEXT("body_radius"), &BodyRadius }, { TEXT("belly_clear"), &BellyClear }, { TEXT("wade_max"), &WadeMax }, { TEXT("spring_hz"), &SpringHz },
		{ TEXT("heel_roll"), &HeelRoll }, { TEXT("flex_share"), &FlexShare }, { TEXT("toe_peel"), &ToePeel }, { TEXT("scapula_swing"), &ScapulaSwing },
		{ TEXT("neck_up"), &NeckUp }, { TEXT("neck_down"), &NeckDown }, { TEXT("neck_yaw"), &NeckYaw }, { TEXT("head_up"), &HeadUp }, { TEXT("head_down"), &HeadDown }, { TEXT("head_yaw"), &HeadYaw }, { TEXT("head_roll"), &HeadRoll },
		{ TEXT("graze_pitch"), &GrazePitch }, { TEXT("fore_drop"), &ForeDropMax }, { TEXT("head_hz"), &HeadHz }, { TEXT("nod"), &NodDeg },
		{ TEXT("jaw_deg"), &JawDeg }, { TEXT("lid_up_deg"), &LidUpDeg }, { TEXT("lid_lo_deg"), &LidLoDeg }, { TEXT("eye_deg"), &EyeDeg },
		{ TEXT("tail_hz"), &TailHz }, { TEXT("tail_damp"), &TailDamp }, { TEXT("tail_sway"), &TailSway }, { TEXT("tail_carry"), &TailCarry }, { TEXT("tail_up"), &TailUp },
		{ TEXT("breath_per_min"), &BreathPerMin }, { TEXT("breath_cm"), &BreathCm }, { TEXT("blink_every"), &BlinkEvery }, { TEXT("attack_seconds"), &AttackSeconds }, { TEXT("toughness"), &Toughness },
		{ TEXT("print_hind_cm"), &PrintHindCm }, { TEXT("print_front_cm"), &PrintFrontCm }, { TEXT("scale_min"), &ScaleMin }, { TEXT("scale_max"), &ScaleMax } };
	for (auto& X : T) Num(X.K, *X.V);
	Vec(J, TEXT("muzzle"), Muzzle);
	Vec(J, TEXT("horn_tip"), HornTip);
	J->TryGetStringField(TEXT("attack"), Attack);
	double D;
	if (J->TryGetNumberField(TEXT("colors"), D)) Colors = (int32)D;
	FString S;
	auto Print = [&](const TCHAR* K, EDinoPrint& P)
	{
		if (!J->TryGetStringField(K, S)) return;
		const int64 V = StaticEnum<EDinoPrint>()->GetValueByNameString(S);
		if (V == INDEX_NONE) { UE_LOG(LogDino, Error, TEXT("%s: unknown print %s"), *Name, *S); }
		else P = (EDinoPrint)V;
	};
	Print(TEXT("print_hind"), PrintHind);
	Print(TEXT("print_front"), PrintFront);
	const TArray<TSharedPtr<FJsonValue>>* A;
	if (J->TryGetArrayField(TEXT("gaits"), A))
	{
		Gaits.Reset();
		for (const auto& V : *A)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FDinoGaitKey K;
			auto N = [&](const TCHAR* Key, float& X) { double Q; if (O->TryGetNumberField(Key, Q)) X = (float)Q; };
			N(TEXT("speed"), K.Speed); N(TEXT("stride"), K.Stride); N(TEXT("duty"), K.Duty); N(TEXT("lift"), K.Lift); N(TEXT("bounce"), K.Bounce); N(TEXT("sway"), K.Sway); N(TEXT("width"), K.Width); N(TEXT("lean"), K.Lean);
			const TArray<TSharedPtr<FJsonValue>>* P;
			if (O->TryGetArrayField(TEXT("phase"), P)) for (int32 i = 0; i < FMath::Min(4, P->Num()); ++i) K.Off[i] = (float)(*P)[i]->AsNumber();
			Gaits.Add(K);
		}
		Gaits.Sort([](const FDinoGaitKey& X, const FDinoGaitKey& Y) { return X.Speed < Y.Speed; });
	}
	const TSharedPtr<FJsonObject>* Tj;
	if (J->TryGetObjectField(TEXT("tune"), Tj)) for (const auto& V : (*Tj)->Values) Tune.Add(FName(*FString(V.Key)), (float)V.Value->AsNumber());
	if (J->TryGetArrayField(TEXT("organs"), A))
	{
		Organs.Reset();
		for (const auto& V : *A)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FDinoOrgan G;
			const int64 Z = StaticEnum<EDinoHitZone>()->GetValueByNameString(O->GetStringField(TEXT("zone")));
			G.Bone = FindBone(FName(*O->GetStringField(TEXT("bone"))));
			if (Z == INDEX_NONE || G.Bone < 0) { UE_LOG(LogDino, Error, TEXT("%s: bad organ %s on %s"), *Name, *O->GetStringField(TEXT("zone")), *O->GetStringField(TEXT("bone"))); continue; }
			G.Zone = (EDinoHitZone)Z;
			Vec(O, TEXT("a"), G.A);
			G.B = G.A;
			Vec(O, TEXT("b"), G.B);
			G.R = (float)O->GetNumberField(TEXT("r"));
			if (O->TryGetNumberField(TEXT("bleed_sec"), D)) G.BleedSec = (float)D;
			if (O->TryGetBoolField(TEXT("breaks"), B)) G.bBreaks = B;
			if (O->TryGetStringField(TEXT("name"), S)) G.Name = FName(*S);
			Organs.Add(G);
		}
	}
	if (J->TryGetArrayField(TEXT("armor"), A))
	{
		Armor.Reset();
		for (const auto& V : *A)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FDinoArmor G;
			if (O->TryGetStringField(TEXT("slot"), S)) G.SlotName = FName(*S);
			if (O->TryGetStringField(TEXT("bone"), S)) G.Bone = FindBone(FName(*S));
			if (O->TryGetNumberField(TEXT("stop_j"), D)) G.StopJ = (float)D;
			if (O->TryGetNumberField(TEXT("stop"), D)) G.Share = (float)D;
			if (O->TryGetNumberField(TEXT("graze_deg"), D)) G.GrazeDeg = (float)D;
			if (O->TryGetStringField(TEXT("zone"), S)) { const int64 Z = StaticEnum<EDinoHitZone>()->GetValueByNameString(S); if (Z != INDEX_NONE) G.Zone = (EDinoHitZone)Z; }
			Armor.Add(G);
		}
	}
	if (J->TryGetArrayField(TEXT("jiggles"), A))
	{
		for (const auto& V : *A)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FDinoJiggle G;
			G.Bone = FindBone(FName(*O->GetStringField(TEXT("bone"))));
			if (G.Bone < 0) continue;
			if (O->TryGetNumberField(TEXT("hz"), D)) G.Hz = (float)D;
			if (O->TryGetNumberField(TEXT("damp"), D)) G.Damp = (float)D;
			if (O->TryGetNumberField(TEXT("gain"), D)) G.Gain = (float)D;
			if (O->TryGetNumberField(TEXT("max"), D)) G.Max = (float)D;
			Jiggles.RemoveAll([&](const FDinoJiggle& X) { return X.Bone == G.Bone; });
			Jiggles.Add(G);
		}
	}
}

bool FDinoSpeciesData::Setup(EDinoSpecies InSpecies, const FReferenceSkeleton& R, const FString& JsonFile)
{
	Species = InSpecies;
	ReadSkeleton(R);
	TSharedPtr<FJsonObject> J;
	FString Text;
	if (FFileHelper::LoadFileToString(Text, *JsonFile) && (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J)) UE_LOG(LogDino, Error, TEXT("%s is not valid json"), *JsonFile);
	double D;
	if (J && J->TryGetNumberField(TEXT("mass"), D)) MassKg = (float)D;
	if (J && J->TryGetNumberField(TEXT("reference_scale"), D)) ReferenceScale = FMath::Clamp((float)D, .1f, 2.f);
	Defaults(J);
	if (J) Apply(J);
	bLoaded = Pelvis >= 0 && Head >= 0 && Spine.Num() && Neck.Num() && Leg[0].bValid && Leg[1].bValid;
	if (!bLoaded) UE_LOG(LogDino, Error, TEXT("%s: the skeleton lacks pelvis, spine, neck, head or hind legs"), *Name);
	return bLoaded;
}

FString FDinoSpeciesData::JsonPath(EDinoSpecies S) { return FPaths::ProjectContentDir() / TEXT("DinoData") / FString(Dino::ToString(S)) + TEXT(".json"); }

// Old versions stay alive after a reload: animals and worker threads may still look at them.
namespace { TArray<TUniquePtr<FDinoSpeciesData>> GDinoKeep; TMap<FString, const FDinoSpeciesData*> GDinoData; }

void FDinoSpeciesData::Reload() { GDinoData.Reset(); }

const FDinoSpeciesData* FDinoSpeciesData::Get(EDinoSpecies S, const FString& Variant)
{
	if ((int32)S >= Dino::NumSpecies) return nullptr;
	const FString Base = Dino::ToString(S), Key = Variant.IsEmpty() ? Base : Base + TEXT("_") + Variant;
	if (const FDinoSpeciesData** Old = GDinoData.Find(Key)) return *Old;
	const FString Path = FString::Printf(TEXT("/Game/Dinos/%s/SK_%s"), *Base, *Key);
	if (!Variant.IsEmpty() && !FPackageName::DoesPackageExist(Path)) return GDinoData.Add(Key, Get(S));

	TUniquePtr<FDinoSpeciesData> D = MakeUnique<FDinoSpeciesData>();
	D->Name = Key;
	D->Mesh = Path;
	// A variant has its own proportions and organs, but may leave the file out.
	FString File = FPaths::ProjectContentDir() / TEXT("DinoData") / Key + TEXT(".json"), Text;
	if (!FPaths::FileExists(File)) File = JsonPath(S);
	TSharedPtr<FJsonObject> J;
	if (Variant.IsEmpty() && FFileHelper::LoadFileToString(Text, *File) && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) && J) J->TryGetStringField(TEXT("mesh"), D->Mesh);
	USkeletalMesh* M = LoadObject<USkeletalMesh>(nullptr, *D->Mesh, nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!M) UE_LOG(LogDino, Error, TEXT("%s: no mesh %s"), *D->Name, *D->Mesh);
	const FDinoSpeciesData* Out = nullptr;
	if (M && D->Setup(S, M->GetRefSkeleton(), File)) { D->Mesh = M->GetOutermost()->GetName(); Out = D.Get(); GDinoKeep.Add(MoveTemp(D)); }
	return GDinoData.Add(Key, Out);
}
