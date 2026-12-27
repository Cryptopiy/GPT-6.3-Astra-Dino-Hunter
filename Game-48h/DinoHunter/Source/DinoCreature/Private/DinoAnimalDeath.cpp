// Bullets, wounds, bleeding, the fall and the carcass.
#include "DinoAnimal.h"
#include "Async/ParallelFor.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/BoxComponent.h"
#include "DinoAnimInstance.h"
#include "DinoAudio.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoHitMesh.h"
#include "DinoPopulation.h"
#include "DinoWorldFx.h"
#include "DinoWorldMap.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "PhysicsEngine/BodyInstance.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "PhysicsEngine/PhysicsSettings.h"

namespace
{
	struct FDbTriHit { float T; int32 Tri; float U, V; bool bIn; };

	/** Closest distance between segment AB and segment CD; OutS is the parameter on AB. */
	double DbSegSeg(const FVector& A, const FVector& B, const FVector& C, const FVector& E, double& OutS)
	{
		FVector P1, P2;
		FMath::SegmentDistToSegmentSafe(A, B, C, E, P1, P2);
		const FVector D = B - A;
		OutS = D.SizeSquared() > 1e-9 ? FVector::DotProduct(P1 - A, D) / D.SizeSquared() : 0.0;
		return FVector::Dist(P1, P2);
	}

	// The mind lives in the population subsystem of another branch; without it only the delegate is told.
	template <class T> void DbTellHit(T* Pop, ADinoAnimal* A, const FDinoBulletHit& H, float Severity)
	{
		if constexpr (requires { Pop->NotifyHit(A, H, Severity); }) { if (Pop) Pop->NotifyHit(A, H, Severity); }
	}
	template <class T> void DbTellDeath(T* Pop, ADinoAnimal* A, const FDinoBulletHit& H)
	{
		if constexpr (requires { Pop->NotifyDeath(A, H); }) { if (Pop) Pop->NotifyDeath(A, H); }
		else if (Pop) Pop->OnAnimalDied.Broadcast(A, H);
	}

	bool DbIsVital(EDinoHitZone Z) { return Z == EDinoHitZone::Brain || Z == EDinoHitZone::Heart || Z == EDinoHitZone::Lungs || Z == EDinoHitZone::Spine; }
}

const TArray<FVector3f>& ADinoAnimal::Skinned() const
{
	const TArray<FTransform>& Now = Body->GetComponentSpaceTransforms();
	if (SkinFrame == GFrameCounter && SkinPos.Num() == HitMesh->Pos.Num()) return SkinPos;
	SkinFrame = GFrameCounter;
	TArray<FMatrix44f> M;
	M.SetNum(HitMesh->Bones.Num());
	for (int32 i = 0; i < M.Num(); ++i)
	{
		const int32 b = D->FindBone(HitMesh->Bones[i]);
		M[i] = b >= 0 && Now.IsValidIndex(b) ? FMatrix44f((D->Ref[b].Inverse() * Now[b]).ToMatrixWithScale()) : FMatrix44f::Identity;
	}
	const int32 N = HitMesh->Pos.Num(), Chunk = 2048;
	SkinPos.SetNumUninitialized(N);
	ParallelFor((N + Chunk - 1) / Chunk, [&](int32 c)
	{
		for (int32 i = c * Chunk, e = FMath::Min(N, i + Chunk); i < e; ++i)
		{
			FVector3f P = FVector3f::ZeroVector;
			for (int32 k = 0; k < 4; ++k)
			{
				const uint8 W = HitMesh->BoneW[i * 4 + k];
				if (W) P += FVector3f(M[HitMesh->BoneIdx[i * 4 + k]].TransformPosition(HitMesh->Pos[i])) * (W / 255.f);
			}
			SkinPos[i] = P;
		}
	});
	return SkinPos;
}

bool ADinoAnimal::TraceBullet(const FVector& A, const FVector& B, float SpeedMS, float EnergyJ, FDinoBulletHit& Out) const
{
	if (!D || !HitMesh || !Body || FVector::DistSquared(A, B) < 1e-6) return false;
	FVector HitP, HitN;
	float HitT;
	const FBox Bx = BulletBounds().ExpandBy(5.0);
	if (!Bx.IsInsideOrOn(A) && !FMath::LineExtentBoxIntersection(Bx, A, B, FVector::ZeroVector, HitP, HitN, HitT)) return false;

	const FTransform W = Body->GetComponentTransform();
	const float S = (float)W.GetScale3D().X;
	// The ray goes on through the body even if the step of the bullet ends inside.
	const FVector Dw = (B - A).GetSafeNormal();
	const double StepLen = FVector::Dist(A, B), Reach = StepLen + 12.0 * D->HipH * S;
	const FVector3f O(W.InverseTransformPosition(A)), E(W.InverseTransformPosition(A + Dw * Reach));
	const FVector3f Dr = E - O;
	const TArray<FVector3f>& P = Skinned();
	const int32 NT = HitMesh->Tri.Num() / 3, Chunk = 4096;
	TArray<TArray<FDbTriHit>> Part;
	Part.SetNum((NT + Chunk - 1) / Chunk);
	ParallelFor(Part.Num(), [&](int32 c)
	{
		for (int32 t = c * Chunk, e = FMath::Min(NT, t + Chunk); t < e; ++t)
		{
			const FVector3f &V0 = P[HitMesh->Tri[t * 3]], E1 = P[HitMesh->Tri[t * 3 + 1]] - V0, E2 = P[HitMesh->Tri[t * 3 + 2]] - V0;
			const FVector3f Pv = FVector3f::CrossProduct(Dr, E2);
			const float Det = FVector3f::DotProduct(E1, Pv);
			if (FMath::Abs(Det) < 1e-8f) continue;
			const float Inv = 1.f / Det;
			const FVector3f Tv = O - V0;
			const float U = FVector3f::DotProduct(Tv, Pv) * Inv;
			if (U < 0.f || U > 1.f) continue;
			const FVector3f Qv = FVector3f::CrossProduct(Tv, E1);
			const float V = FVector3f::DotProduct(Dr, Qv) * Inv;
			if (V < 0.f || U + V > 1.f) continue;
			const float T = FVector3f::DotProduct(E2, Qv) * Inv;
			if (T < 0.f || T > 1.f) continue;
			// Outside normal is E2 x E1 in the winding of Unreal.
			Part[c].Add({ T, t, U, V, FVector3f::DotProduct(FVector3f::CrossProduct(E2, E1), Dr) < 0.f });
		}
	});
	TArray<FDbTriHit> H;
	for (auto& X : Part) H.Append(X);
	if (!H.Num()) return false;
	H.Sort([](const FDbTriHit& X, const FDbTriHit& Y) { return X.T < Y.T; });
	const int32 First = H.IndexOfByPredicate([](const FDbTriHit& X) { return X.bIn; });
	if (First == INDEX_NONE || H[First].T * Reach > StepLen) return false;
	const FDbTriHit& In = H[First];

	auto At = [&](double T) { return A + Dw * (T * Reach); };
	Out = FDinoBulletHit();
	Out.Animal = const_cast<ADinoAnimal*>(this);
	Out.Species = Species;
	Out.Entry = At(In.T);
	Out.Fraction = (float)(In.T * Reach / StepLen);
	Out.SpeedMS = SpeedMS;
	// Inverse skinning by the ray's barycentrics. The reference mesh origin is
	// at the pelvis, which can be several metres behind the centre of a long animal.
	FBox3f ProfileBox(ForceInit);
	for (const FVector3f& X : HitMesh->Pos) ProfileBox += X;
	const FVector3f Span = ProfileBox.GetSize();
	const auto Profile = [&](const FDbTriHit& Contact)
	{
		const int32 Face = Contact.Tri * 3;
		const FVector3f Local = (1.f-Contact.U-Contact.V) * HitMesh->Pos[HitMesh->Tri[Face]] +
			Contact.U * HitMesh->Pos[HitMesh->Tri[Face+1]] + Contact.V * HitMesh->Pos[HitMesh->Tri[Face+2]];
		const FVector3f Q = (Local - ProfileBox.Min) / Span.ComponentMax(FVector3f(1.f));
		return FVector(Q.X, Q.Y * 2.f - 1.f, Q.Z);
	};
	Out.bHasProfile = true;
	Out.ProfileEntry = Out.ProfileExit = Profile(In);
	{
		const FVector3f &V0 = P[HitMesh->Tri[In.Tri * 3]], &V1 = P[HitMesh->Tri[In.Tri * 3 + 1]], &V2 = P[HitMesh->Tri[In.Tri * 3 + 2]];
		Out.EntryNormal = W.TransformVectorNoScale(FVector(FVector3f::CrossProduct(V2 - V0, V1 - V0).GetSafeNormal()));
		// Dominant bone of the triangle.
		TMap<uint16, int32> Sum;
		for (int32 k = 0; k < 3; ++k) for (int32 q = 0; q < 4; ++q) Sum.FindOrAdd(HitMesh->BoneIdx[HitMesh->Tri[In.Tri * 3 + k] * 4 + q]) += HitMesh->BoneW[HitMesh->Tri[In.Tri * 3 + k] * 4 + q];
		int32 Best = -1;
		for (const auto& X : Sum) if (X.Value > Best) { Best = X.Value; Out.Bone = HitMesh->Bones[X.Key]; }
	}
	const FString Bn = Out.Bone.ToString();
	auto Is = [&](std::initializer_list<const TCHAR*> L) { for (const TCHAR* X : L) if (Bn.StartsWith(X)) return true; return false; };
	const EDinoHitZone Skin = Is({ TEXT("thigh"), TEXT("shin"), TEXT("meta"), TEXT("foot"), TEXT("toe"), TEXT("humerus"), TEXT("forearm"), TEXT("hand"), TEXT("finger") }) ? EDinoHitZone::Leg
		: Is({ TEXT("head"), TEXT("jaw"), TEXT("eye"), TEXT("lid") }) ? EDinoHitZone::Head : Is({ TEXT("neck"), TEXT("throat") }) ? EDinoHitZone::Neck : Is({ TEXT("tail") }) ? EDinoHitZone::Tail : EDinoHitZone::Flesh;

	// Horn, frill and plates: they stop or turn the bullet.
	const FName Slot = HitMesh->Slots.IsValidIndex(HitMesh->TriSlot[In.Tri]) ? HitMesh->Slots[HitMesh->TriSlot[In.Tri]] : NAME_None;
	const int32 BoneIx = D->FindBone(Out.Bone);
	float Energy = EnergyJ;
	for (const FDinoArmor& Ar : D->Armor)
	{
		if (!Ar.SlotName.IsNone() && Ar.SlotName != Slot) continue;
		if (Ar.Bone >= 0 && Ar.Bone != BoneIx) continue;
		if (Ar.SlotName.IsNone() && Ar.Bone < 0) continue;
		const float Deg = 90.f - FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp((float)FMath::Abs(FVector::DotProduct(Out.EntryNormal, Dw)), 0.f, 1.f)));
		Out.Zones.Add(Ar.Zone);
		if (Deg < Ar.GrazeDeg || Energy <= Ar.StopJ || Ar.Share > 0.6f)
		{
			Out.MainZone = Ar.Zone;
			Out.bStoppedByArmor = true;
			Out.Exit = Out.Entry + Dw * (1.5 * S);
			return true;
		}
		Energy = (Energy - Ar.StopJ) * (1.f - Ar.Share);
		break;
	}

	// Path in the flesh: from the entry through all closed shells until the energy is used up.
	double Left = 165.0 * FMath::Pow(FMath::Max(Energy, 1.f) / 6000.f, 0.7f);      // cm of muscle
	int32 Depth = 0;
	double Prev = In.T, EndT = In.T;
	bool bOut = false;
	TArray<TPair<double, double>, TInlineAllocator<4>> Inside;
	for (int32 i = First; i < H.Num(); ++i)
	{
		const double T = H[i].T;
		if (Depth > 0)
		{
			const double Len = (T - Prev) * Reach;
			if (Len >= Left) { EndT = Prev + Left / Reach; Inside.Add({ Prev, EndT }); Left = 0; bOut = false; break; }
			Left -= Len;
			Inside.Add({ Prev, T });
			EndT = T;
			bOut = true;
		}
		Depth = FMath::Max(0, Depth + (H[i].bIn ? 1 : -1));
		Prev = T;
		if ((T - In.T) * Reach > 14.0 * D->HipH * S) break;
	}
	Out.Exit = At(EndT);
	// A stopped round lies partway along a chord between two skin contacts.
	// Interpolate the same fraction in the neutral animal, before any ragdoll motion.
	for (int32 I = First+1; I < H.Num(); ++I)
	{
		const double Lo = H[I-1].T, Hi = H[I].T;
		if (EndT > Hi + 1e-8 || Hi <= Lo) continue;
		Out.ProfileExit = FMath::Lerp(Profile(H[I-1]), Profile(H[I]), FMath::Clamp((EndT-Lo)/(Hi-Lo), 0.0, 1.0));
		break;
	}
	Out.bExited = bOut && Left > 1.0;

	// Organs on the way.
	const TArray<FTransform>& Now = Body->GetComponentSpaceTransforms();
	struct FOrg { double T; EDinoHitZone Z; };
	TArray<FOrg, TInlineAllocator<8>> Org;
	for (const FDinoOrgan& G : D->Organs)
	{
		if (!Now.IsValidIndex(G.Bone)) continue;
		const FTransform M = D->Ref[G.Bone].Inverse() * Now[G.Bone] * W;
		const FVector Pa = M.TransformPosition(G.A), Pb = M.TransformPosition(G.B);
		for (const auto& Seg : Inside)
		{
			double Sx;
			if (DbSegSeg(At(Seg.Key), At(Seg.Value), Pa, Pb, Sx) > G.R * S + 0.6) continue;
			Org.Add({ FMath::Lerp(Seg.Key, Seg.Value, Sx), G.Zone });
			break;
		}
	}
	Org.Sort([](const FOrg& X, const FOrg& Y) { return X.T < Y.T; });
	Out.Zones.Add(Skin);
	for (const FOrg& X : Org) if (!Out.Zones.Contains(X.Z)) Out.Zones.Add(X.Z);
	for (EDinoHitZone Z : { EDinoHitZone::Brain, EDinoHitZone::Spine, EDinoHitZone::Heart, EDinoHitZone::Lungs, EDinoHitZone::Gut }) if (Out.Zones.Contains(Z)) { Out.MainZone = Z; return true; }
	Out.MainZone = Skin;
	return true;
}

int32 ADinoAnimal::AddWound(const FVector& World, const FVector& Dir, bool bExit, EDinoHitZone Zone, float Radius)
{
	if (!HitMesh || !D) return -1;
	const FTransform W = Body->GetComponentTransform();
	const FVector3f Q(W.InverseTransformPosition(World));
	const TArray<FVector3f>& P = Skinned();
	// Nearest triangle: the point is on the skin already.
	float Best = 1e9f;
	FDinoWound N;
	for (int32 t = 0; t < HitMesh->Tri.Num() / 3; ++t)
	{
		const FVector3f &A = P[HitMesh->Tri[t * 3]], &B = P[HitMesh->Tri[t * 3 + 1]], &C = P[HitMesh->Tri[t * 3 + 2]];
		const float Rough = FVector3f::DistSquared(A, Q);
		if (Rough > 900.f && Rough > 4.f * Best + 400.f) continue;
		const FVector X = FMath::ClosestPointOnTriangleToPoint(FVector(Q), FVector(A), FVector(B), FVector(C));
		const float Ds = (float)FVector::DistSquared(X, FVector(Q));
		if (Ds < Best) { Best = Ds; N.Tri = t; N.Bary = FVector3f(FMath::ComputeBaryCentric2D(X, FVector(A), FVector(B), FVector(C))); }
	}
	if (N.Tri < 0) return -1;
	const int32 i0 = HitMesh->Tri[N.Tri * 3], i1 = HitMesh->Tri[N.Tri * 3 + 1], i2 = HitMesh->Tri[N.Tri * 3 + 2];
	N.Ref = HitMesh->Pos[i0] * N.Bary.X + HitMesh->Pos[i1] * N.Bary.Y + HitMesh->Pos[i2] * N.Bary.Z;
	const int32 b = D->FindBone(HitMesh->Bones[HitMesh->BoneIdx[i0 * 4]]);
	if (b >= 0) N.RefDir = FVector3f((D->Ref[b].GetRotation() * Body->GetComponentSpaceTransforms()[b].GetRotation().Inverse()).RotateVector(W.InverseTransformVectorNoScale(Dir)));
	N.RadiusCm = Radius;
	N.bExit = bExit;
	N.Zone = Zone;
	N.Shot = ShotCount;
	N.Flow = Zone == EDinoHitZone::Horn || Zone == EDinoHitZone::Armor ? 0.f : DbIsVital(Zone) || Zone == EDinoHitZone::Neck ? 1.f : 0.6f;
	bWoundsDirty = true;
	return WoundList.Add(N);
}

FVector ADinoAnimal::WoundPos(const FDinoWound& W, FVector* OutNormal) const
{
	if (!HitMesh || W.Tri < 0) return GetActorLocation();
	const TArray<FTransform>& Now = Body->GetComponentSpaceTransforms();
	FVector V[3];
	for (int32 k = 0; k < 3; ++k)
	{
		const int32 i = HitMesh->Tri[W.Tri * 3 + k];
		V[k] = FVector::ZeroVector;
		for (int32 q = 0; q < 4; ++q)
		{
			const float X = HitMesh->BoneW[i * 4 + q] / 255.f;
			const int32 b = X > 0.f ? D->FindBone(HitMesh->Bones[HitMesh->BoneIdx[i * 4 + q]]) : INDEX_NONE;
			if (b >= 0) V[k] += Now[b].TransformPosition(D->Ref[b].InverseTransformPosition(FVector(HitMesh->Pos[i]))) * X;
		}
	}
	const FTransform C = Body->GetComponentTransform();
	if (OutNormal) *OutNormal = C.TransformVectorNoScale(FVector::CrossProduct(V[2] - V[0], V[1] - V[0]).GetSafeNormal());
	return C.TransformPosition(V[0] * W.Bary.X + V[1] * W.Bary.Y + V[2] * W.Bary.Z);
}

void ADinoAnimal::PushWounds()
{
	// Eight newest wounds as vectors of the skin material (reference pose, so they stick to the skin in any pose).
	bWoundsDirty = false;
	const int32 N = FMath::Min(8, WoundList.Num());
	for (UMaterialInstanceDynamic* M : Mids)
	{
		if (!M) continue;
		for (int32 i = 0; i < N; ++i)
		{
			const FDinoWound& W = WoundList[WoundList.Num() - N + i];
			M->SetVectorParameterValue(FName(*FString::Printf(TEXT("Wound%d"), i)), FLinearColor(W.Ref.X, W.Ref.Y, W.Ref.Z, W.RadiusCm));
			M->SetVectorParameterValue(FName(*FString::Printf(TEXT("WoundB%d"), i)), FLinearColor(W.RunCm, FMath::Clamp(W.Age / 600.f, 0.f, 1.f), W.Flow, W.bExit ? 1.f : 0.f));
		}
	}
	Body->SetCustomPrimitiveDataFloat(11, (float)N);
}

void ADinoAnimal::ApplyBullet(const FDinoBulletHit& Hit, float EnergyJ)
{
	if (!D) return;
	++ShotCount;
	const FVector Dir = (Hit.Exit - Hit.Entry).GetSafeNormal(UE_SMALL_NUMBER, FVector::XAxisVector);
	UDinoWorldFx* Fx = UDinoWorldFx::Get(this);
	UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this);
	const float Size = FMath::Max(0.6f, FMath::Pow(Traits.MassKg / 1000.f, 0.12f));
	if (!Hit.bStoppedByArmor)
	{
		AddWound(Hit.Entry, Dir, false, Hit.MainZone, 1.3f / ModelScale * Size);
		if (Hit.bExited) AddWound(Hit.Exit, Dir, true, Hit.MainZone, 2.6f / ModelScale * Size);
		if (Fx)
		{
			Fx->AddBlood(Hit.Entry, -Dir * 160.0 + FVector(0, 0, 40), 5.f, GetUniqueID(), false);
			if (Hit.bExited) Fx->AddBlood(Hit.Exit, Dir * 420.0 + FVector(0, 0, 60), 9.f, GetUniqueID(), false);
		}
	}
	else
	{
		AddWound(Hit.Entry, Dir, false, Hit.MainZone, 1.0f);
		if (Fx) Fx->AddImpact(Hit.Entry, Hit.EntryNormal, EDinoSurface::Bone, Dir);
	}
	LastHitPoint = Hit.Entry;
	LastHitBone = Hit.Bone;
	// About 20 kg m/s for a heavy rifle bullet; a little more so that small animals react visibly.
	const float Imp = FMath::Sqrt(2.f * EnergyJ * 0.03f) * 1.6f;
	LastHitImpulse = Dir * (Imp * 100.0);

	if (bRagdoll)
	{
		if (!bSettled) if (FBodyInstance* Bi = Body->GetBodyInstance(Hit.Bone)) Bi->AddImpulseAtPosition(LastHitImpulse, Hit.Entry);
		return;
	}
	if (IsDead()) return;

	// Loss of blood per second. The animal decides nothing here: it lives as long as it has blood.
	float Rate = 0.f, Severity = 0.12f;
	const float Luck = Rng.FRandRange(0.75f, 1.35f) / D->Toughness, SmallK = FMath::Clamp(FMath::Pow(1500.f / FMath::Max(Traits.MassKg, 10.f), 0.25f), 0.75f, 2.2f);
	const bool bThrough = !Hit.bStoppedByArmor;
	auto Has = [&](EDinoHitZone Z) { return bThrough && Hit.Zones.Contains(Z); };
	int32 Weak = -1;
	const FString Bn = Hit.Bone.ToString();
	if (Has(EDinoHitZone::Leg))
	{
		const bool bFront = Bn.StartsWith(TEXT("humerus")) || Bn.StartsWith(TEXT("forearm")) || Bn.StartsWith(TEXT("hand")) || Bn.StartsWith(TEXT("finger"));
		Weak = (bFront ? 2 : 0) + (Bn.EndsWith(TEXT("_r")) ? 1 : 0);
		if (!D->bBiped || !bFront)
		{
			const float P = FMath::Min(1.f, Brain.F.Leg[Weak].Pain + Rng.FRandRange(0.55f, 0.95f));
			Brain.SetPain(Weak, P);
			LegLoss = FMath::Max(LegLoss, 0.75f * P);
		}
		Rate += (Rng.FRand() < 0.18f ? 1.f / 70.f : 1.f / 620.f);
		Severity = FMath::Max(Severity, 0.45f);
	}
	if (Has(EDinoHitZone::Heart)) { Rate += 1.f / 8.f; Severity = 1.f; }
	if (Has(EDinoHitZone::Lungs)) { Rate += 1.f / 24.f; Severity = FMath::Max(Severity, 0.9f); }
	if (Has(EDinoHitZone::Gut)) { Rate += 1.f / 420.f; Severity = FMath::Max(Severity, 0.6f); }
	if (Has(EDinoHitZone::Neck)) { Rate += Rng.FRand() < 0.35f ? 1.f / 45.f : 1.f / 260.f; Severity = FMath::Max(Severity, 0.55f); }
	if (Has(EDinoHitZone::Head) && !Has(EDinoHitZone::Brain)) { Rate += 1.f / 300.f; Severity = FMath::Max(Severity, 0.5f); }
	if (Has(EDinoHitZone::Flesh) && Hit.MainZone == EDinoHitZone::Flesh) { Rate += 1.f / 800.f; Severity = FMath::Max(Severity, 0.35f); }
	if (Has(EDinoHitZone::Tail)) { Rate += 1.f / 1500.f; Severity = FMath::Max(Severity, 0.25f); }
	const float Flow = Rate * Luck * SmallK;
	BleedRate += Flow;
	if (Flow > DominantFlow)
	{
		DominantFlow = Flow;
		DeathHit = Hit;
	}
	Pain = FMath::Min(1.f, Pain + Severity);
	Knock = FMath::Clamp(0.35f * SmallK * Severity + 0.15f, 0.1f, 1.f);
	FlinchT = 0.55f;
	FlinchFrom = Hit.Entry - Dir * 300.0;
	Brain.HitKick(LastHitImpulse / FMath::Max(Traits.MassKg, 20.f));
	if (Ev) Ev->Log(TEXT("hit"), Species, Hit.Entry, StaticEnum<EDinoHitZone>()->GetNameStringByValue((int64)Hit.MainZone), Hit.DistanceM);

	const bool bNow = Has(EDinoHitZone::Brain) || Has(EDinoHitZone::Spine);
	if (bNow)
	{
		// The central nervous system: down at once, without a step more.
		const bool bHind = Bn.StartsWith(TEXT("pelvis")) || Bn.StartsWith(TEXT("tail")) || Bn.StartsWith(TEXT("thigh")) || Bn.StartsWith(TEXT("spine_01"));
		Blood = 0.f;
		Die(Hit, Has(EDinoHitZone::Brain) ? 0.16f : 0.34f, bHind ? (Rng.FRand() < 0.5f ? 0 : 1) : (Rng.FRand() < 0.5f ? 2 : 3));
	}
	else
	{
		if (UDinoAudioSubsystem* Au = UDinoAudioSubsystem::Get(this)) Au->PlayCall(Species, EDinoCall::Pain, this, Traits.Scale);
		if (bThrough) SetMood(EDinoMood::Wounded);
	}
	DbTellHit(UDinoPopulationSubsystem::Get(this), this, Hit, Severity);
}

void ADinoAnimal::TakeStrike(const FVector& Point, const FVector& Dir, float Damage01, ADinoAnimal* By)
{
	if (IsDead() || !D) return;
	Blood -= Damage01;
	BleedRate += Damage01 * 0.006f;
	Pain = FMath::Min(1.f, Pain + Damage01);
	FlinchT = 0.6f;
	Knock = FMath::Clamp(Damage01, 0.2f, 1.f);
	FlinchFrom = Point - Dir * 200.0;
	const FVector N = Dir.GetSafeNormal();
	if (HitMesh)
	{
		// A row of holes for teeth or one long tear for a horn, on the nearest skin.
		++ShotCount;
		const FVector Side = FVector::CrossProduct(N, FVector::UpVector).GetSafeNormal();
		for (int32 i = 0; i < 3; ++i) AddWound(Point + Side * ((i - 1) * 9.0) + FVector(0, 0, Rng.FRandRange(-5.f, 5.f)), N, false, EDinoHitZone::Flesh, 2.2f);
	}
	LastHitImpulse = N * (By ? By->Traits.MassKg * 0.02 : 50.0) * 100.0;
	Brain.HitKick(LastHitImpulse / FMath::Max(Traits.MassKg, 20.f));
	if (UDinoWorldFx* Fx = UDinoWorldFx::Get(this)) Fx->AddBlood(Point, N * 200.0, 9.f, GetUniqueID(), false);
	if (Blood <= 0.f) { FDinoBulletHit H; H.Animal = this; H.Species = Species; H.Entry = Point; H.MainZone = EDinoHitZone::Flesh; H.Bone = TEXT("spine_02"); Die(H, 0.8f, -1); }
	else if (UDinoAudioSubsystem* Au = UDinoAudioSubsystem::Get(this)) Au->PlayCall(Species, EDinoCall::Pain, this, Traits.Scale);
}

void ADinoAnimal::Bleed(float Dt)
{
	Pain = FMath::Max(0.f, Pain - Dt / 150.f);
	if (BleedRate <= 0.f) return;
	const float Work = 0.75f + 0.5f * Brain.F.SpeedRel;
	if (!IsDead())
	{
		Blood -= BleedRate * Work * Dt;
		// Small holes close with time, large ones do not.
		if (BleedRate < 1.f / 350.f) BleedRate *= FMath::Exp(-Dt / 420.f);
		Brain.Weakness = FMath::Clamp((0.62f - Blood) / 0.55f, 0.f, 1.f);
		if (Blood <= 0.f) { Blood = 0.f; Die(DeathHit, Rng.FRandRange(0.85f, 1.35f) * FMath::Sqrt(D->HipH * ModelScale / 230.f), Rng.RandHelper(D->bBiped ? 2 : 4)); }
	}
	// Drops fall from the wounds themselves, more of them the faster it bleeds and the faster it moves.
	DripLeft -= Dt * FMath::Clamp(BleedRate * 90.f, 0.12f, 5.f) * (0.6f + 0.6f * Brain.F.SpeedRel);
	if (DripLeft > 0.f || !WoundList.Num()) return;
	DripLeft = Rng.FRandRange(0.5f, 1.5f) * 0.55f;
	const FDinoWound& W = WoundList[Rng.RandHelper(WoundList.Num())];
	if (W.Flow <= 0.f) return;
	FVector N;
	const FVector P = WoundPos(W, &N);
	if (UDinoWorldFx* Fx = UDinoWorldFx::Get(this)) Fx->AddBlood(P + N * 2.0, State.Velocity * 0.8 + N * 25.0, FMath::Clamp(1.5f + BleedRate * 60.f, 1.5f, 7.f) * Rng.FRandRange(0.7f, 1.4f), GetUniqueID(), true);
}

void ADinoAnimal::Die(const FDinoBulletHit& Hit, float StaggerSec, int32 WeakLeg)
{
	if (IsDead()) return;
	CurrentMood = EDinoMood::Dying;
	DeathHit = Hit;
	FlinchT = 0.f;
	Brain.BeginCollapse(StaggerSec, WeakLeg);
	if (StaggerSec > 0.5f) if (UDinoAudioSubsystem* Au = UDinoAudioSubsystem::Get(this)) Au->PlayCall(Species, EDinoCall::Death, this, Traits.Scale);
	if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->Log(TEXT("death"), Species, GetActorLocation(), StaticEnum<EDinoHitZone>()->GetNameStringByValue((int64)Hit.MainZone), Traits.MassKg);
	DbTellDeath(UDinoPopulationSubsystem::Get(this), this, Hit);
}

void ADinoAnimal::BeginRagdoll()
{
	if (bRagdoll || !Body->GetPhysicsAsset()) { if (!bRagdoll) { UE_LOG(LogDino, Error, TEXT("%s has no physics asset"), *D->Name); bSettled = true; CurrentMood = EDinoMood::Dead; } return; }
	bRagdoll = true;
	RagT = QuietT = 0.f;
	const float S = ModelScale;
	// Trunks near the fall become solid.
	if (GroundMode == 0)
	{
		TArray<const FDinoTrunk*, TInlineAllocator<64>> Near;
		FDinoWorldMap::Get().QueryTrunks(FVector2D(GetActorLocation()), (D->TrunkL * 2.f + 400.f) * S, Near);
		for (const FDinoTrunk* T : Near)
		{
			if (T->Kind == 4 || Props.Num() > 24) continue;
			UCapsuleComponent* C = NewObject<UCapsuleComponent>(this);
			C->SetUsingAbsoluteLocation(true); C->SetUsingAbsoluteRotation(true); C->SetUsingAbsoluteScale(true);
			const float Hh = FMath::Clamp(T->HeightCm * 0.5f, T->RadiusCm + 1.f, 500.f);
			C->SetCapsuleSize(T->RadiusCm, Hh);
			C->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
			C->SetCollisionObjectType(ECC_WorldStatic);
			C->SetCollisionResponseToAllChannels(ECR_Ignore);
			C->SetCollisionResponseToChannel(ECC_PhysicsBody, ECR_Block);
			C->RegisterComponent();
			C->SetWorldLocation(FVector(T->Base) + FVector(0, 0, Hh - 40.f));
			Props.Add(C);
		}
	}
	Body->SetCollisionObjectType(ECC_PhysicsBody);
	Body->SetCollisionResponseToAllChannels(ECR_Ignore);
	Body->SetCollisionResponseToChannel(ECC_WorldStatic, ECR_Block);
	Body->SetCollisionResponseToChannel(ECC_WorldDynamic, ECR_Block);
	Body->SetCollisionResponseToChannel(ECC_Pawn, ECR_Block);
	Body->SetCollisionResponseToChannel(ECC_PhysicsBody, ECR_Block);
	Body->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Body->bUpdateJointsFromAnimation = true;
	Body->SetSimulatePhysics(true);
	const float Dt = FMath::Max(PoseDt, 1.f / 240.f);
	for (FBodyInstance* B : Body->Bodies)
	{
		if (!B || !B->IsValidBodyInstance()) continue;
		B->SetOverrideIterationCounts(true);
		B->SetPositionSolverIterationCount(16);
		B->SetVelocitySolverIterationCount(4);
		B->SetMaxDepenetrationVelocity(150.f);
		B->SetMassScale(S * S * S);
		B->UpdateMassProperties();
		const int32 b = B->InstanceBoneIndex;
		if (!Cs.IsValidIndex(b) || !PrevCs.IsValidIndex(b)) continue;
		// The bodies take over the motion of the last two frames.
		const FTransform T0 = PrevCs[b] * PrevCsWorld, T1 = Cs[b] * CsWorld;
		const FVector Com = B->GetCOMPosition(), Old = T0.TransformPosition(T1.InverseTransformPosition(Com));
		FQuat Dq = T1.GetRotation() * T0.GetRotation().Inverse();
		Dq.EnforceShortestArcWith(FQuat::Identity);
		B->SetLinearVelocity(((Com - Old) / Dt).GetClampedToMaxSize(1500.0), false);
		B->SetAngularVelocityInRadians((Dq.ToRotationVector() / Dt).GetClampedToMaxSize(6.0), false);
	}
	if (!LastHitBone.IsNone()) if (FBodyInstance* H = Body->GetBodyInstance(LastHitBone)) H->AddImpulseAtPosition(LastHitImpulse, LastHitPoint);
}

void ADinoAnimal::TickRagdoll(float Dt)
{
	RagT += Dt;
	const float S = ModelScale, Unit = FMath::Sqrt(D->HipH * S / 230.f);
	// Muscles let go: joint drives fade from holding to a passive resistance.
	const float Tone = FMath::Exp(-RagT / (0.40f * Unit));
	Body->SetAllMotorsAngularPositionDrive(Tone > 0.02f, Tone > 0.02f);
	Body->SetAllMotorsAngularVelocityDrive(true, true);
	Body->SetAllMotorsAngularDriveParams(95.f / (Unit * Unit) * Tone, 14.f / Unit * Tone + 3.5f / Unit, 0.f);

	float V = 0.f, WetMass = 0.f, TotalMass = 0.f;
	const bool bHeavyBiped = Species==EDinoSpecies::TRex;
	const float GroundDrag = bHeavyBiped ? D->Tn(TEXT("impact_damping"),0.f) : 0.f;
	int32 N = 0;
	for (FBodyInstance* B : Body->Bodies)
	{
		if (!B || !B->IsValidBodyInstance()) continue;
		const FVector C = B->GetCOMPosition(), Vel = B->GetUnrealWorldVelocity();
		V += (float)Vel.Size();
		++N;
		const float M = B->GetBodyMass();
		TotalMass += M;
		// At a bank the tip of a long tail, the rib cage and the head
		// may be on three different sides of the waterline. Sample the
		// local river at each body instead of applying the root height.
		const double Water = Brain.Ground.Water(C.X,C.Y);
		float In = 0.f, Damp = 0.f;
		if (Water > -1e6 || (GroundDrag>0.f && bFellNoise))
		{
			const FBox Bounds = B->GetBodyBounds();
			const float H = FMath::Max(1.f,(float)Bounds.GetSize().Z);
			const float Fraction = FMath::Clamp((float)(Water-Bounds.Min.Z)/H,0.f,1.f);
			// A straight cylinder submerges linearly. Its rounded ends
			// displace a spherical cap. Blend the two volume fractions.
			In = FMath::Lerp(Fraction,Fraction*Fraction*(3.f-2.f*Fraction),.57f);
			if (GroundDrag>0.f && bFellNoise && In<.98f)
			{
				const double Ground = Brain.Ground.Height(C.X,C.Y);
				const float Contact = FMath::Clamp(float((Ground+44.*S-Bounds.Min.Z)/(46.*S)),0.f,1.f);
				Damp = GroundDrag*Contact*(1.f-In);
			}
		}
		if (In > 0.f)
		{
			WetMass += M*In;
			// Buoyancy and drag relative to the local current act at each
			// segment's own centre. Flexible limbs remain free to turn.
			const float Lift = FMath::Lerp(1.05f,.97f,FMath::Clamp(RagT/60.f,0.f,1.f));
			const FVector2f Fl = GroundMode==0 ? FDinoWorldMap::Get().Flow(C.X,C.Y) : FVector2f::ZeroVector;
			const FVector Rel = Vel-FVector(Fl.X,Fl.Y,0);
			const float Drag = FMath::Min(2.2f+.012f*(float)Rel.Size(),.5f/FMath::Max(Dt,.005f));
			B->AddForce((FVector(0,0,980.f*Lift)-Rel*Drag)*(M*In),true);
		}
		// A limb clear of the stream must regain its dry damping too.
		const float Angular = .8f + Damp + 1.8f*In;
		const float Linear = .05f + Damp*.20f + .60f*In;
		if (FMath::Abs(B->AngularDamping-Angular)>.032f || FMath::Abs(B->LinearDamping-Linear)>.014f)
		{
			B->LinearDamping = Linear;
			B->AngularDamping = Angular;
			B->UpdateDampingProperties();
		}
	}
	V /= FMath::Max(1, N);

	// A tall narrow runner does not sink onto its belly: once the legs are gone the trunk tips over to the side it leans to.
	if (const float Topple = D->Tn(TEXT("topple"), 0.f); Topple > 0.f && RagT < 1.5f * Unit)
	{
		const FVector Right = (BonePos(TEXT("thigh_r")) - BonePos(TEXT("thigh_l"))).GetSafeNormal(), Fwd = (BonePos(TEXT("spine_04")) - BonePos(TEXT("pelvis"))).GetSafeNormal();
		if (FMath::Abs(Right.Z) < 0.80)
		{
			const float To = FMath::Abs(Right.Z) > 0.05 ? FMath::Sign((float)Right.Z) : (Traits.Seed & 1) ? 1.f : -1.f;
			const float K = Topple / (Unit * Unit) * FMath::SmoothStep(0.f, 0.25f, RagT / Unit) * (1.f - FMath::SmoothStep(0.9f, 1.5f, RagT / Unit));
			for (const TCHAR* Bone : { TEXT("pelvis"), TEXT("spine_01"), TEXT("spine_02"), TEXT("spine_03"), TEXT("spine_04"), TEXT("spine_05") })
				if (FBodyInstance* B = Body->GetBodyInstance(FName(Bone))) B->AddTorqueInRadians(Fwd * (To * K), true, true);
		}
	}

	// The heavy moment: the trunk meets the ground.
	const FVector Hip = BonePos(TEXT("spine_02"));
	const float Above = (float)(Hip.Z - Brain.Ground.Height(Hip.X, Hip.Y));
	if (!bFellNoise && RagT > 0.12f && Above < D->Tn(TEXT("fall_height"), 0.62f) * D->HipH * S)
	{
		bFellNoise = true;
		const float T = Traits.MassKg / 1000.f;
		const EDinoSurface Sf = Brain.Ground.Surface(Hip.X, Hip.Y);
		const FVector G(Hip.X, Hip.Y, Brain.Ground.Height(Hip.X, Hip.Y));
		if (UDinoWorldFx* Fx = UDinoWorldFx::Get(this))
		{
			if (Sf == EDinoSurface::ShallowWater || Sf == EDinoSurface::DeepWater)
			{
				const FVector W(G.X,G.Y,FMath::Max(G.Z,double(Brain.Ground.Water(G.X,G.Y))));
				Fx->AddRipple(W, 1.6f * D->HipH * S, 2.f);
				for (int32 i = 0; i < 8; ++i) Fx->AddSplash(W + FRotator(0, i * 45.f, 0).Vector() * (0.5 * D->HipH * S), FRotator(0, i * 45.f, 0).Vector() * 260.0 + FVector(0, 0, 330), 0.45f * D->HipH * S);
			}
			else
			{
				for (int32 i = 0; i < 10; ++i) { const FVector R = FRotator(0, i * 36.f, 0).Vector(); Fx->AddDust(G + R * (0.45 * D->HipH * S), Sf, 0.40f * D->HipH * S, R * 170.0 + FVector(0, 0, 50)); }
				Fx->AddTrample(G, 1.1f * D->HipH * S, 1.f);
				FDinoTrack Tr;
				Tr.Print = EDinoPrint::Body; Tr.Species = Species; Tr.Pos = G; Tr.YawDeg = GetActorRotation().Yaw; Tr.LengthCm = 2.2f * D->HipH * S; Tr.DepthCm = FMath::Min(8.f, 3.f * FMath::Pow(T, 0.33f)); Tr.Time = GetWorld()->GetTimeSeconds(); Tr.SourceId = GetUniqueID();
				Fx->AddTrack(Tr);
			}
			Fx->AddGroundThump(G, T * 4.f);
		}
		if (UDinoAudioSubsystem* Au = UDinoAudioSubsystem::Get(this))
		{
			// The sound bank stores four mass classes, each with four variations.
			const TCHAR* Fall = T < .22f ? TEXT("bodyfall_100") : T < 1.15f ? TEXT("bodyfall_450")
				: T < 4.9f ? TEXT("bodyfall_3000") : TEXT("bodyfall_8000");
			Au->PlayAt(Fall,G,1.f,1.f);
		}
		if (UDinoEventSubsystem* Ev = UDinoEventSubsystem::Get(this)) Ev->EmitNoise(EDinoNoise::Fall, G, 40.f + 90.f * FMath::Pow(T, 0.4f), Species, GetUniqueID());
	}
	State.Velocity = Body->GetPhysicsLinearVelocity(TEXT("pelvis"));
	State.SpeedMS = (float)State.Velocity.Size() / 100.f;
	State.Pos = GetActorLocation();
	State.bDown = true;
	State.Footfalls.Reset();

	static const bool bFallStats = FParse::Param(FCommandLine::Get(),TEXT("FallStats"));
	if (bFallStats && (RagT<=Dt || FMath::Fmod(RagT,.25f)<Dt))
	{
		auto Up = [&](FName Bone)
		{
			FBodyInstance* B = Body->GetBodyInstance(Bone);
			return B ? B->GetUnrealWorldTransform().GetUnitAxis(EAxis::Z).Z : 0.;
		};
		UE_LOG(LogDino,Display,TEXT("Fall %s %.2fs ground %d height %.1f up %.2f %.2f %.2f speed %.1f submerged %.3f"),
			*D->Name,RagT,bFellNoise?1:0,Above,Up(TEXT("pelvis")),Up(TEXT("spine_03")),Up(TEXT("head")),V,WetMass/FMath::Max(TotalMass,.001f));
	}
	const bool bFloat = WetMass > .35f*TotalMass;
	QuietT = V < (bFloat ? 6.f : 4.f) ? QuietT + Dt : 0.f;
	if (RagT > 1.2f && (QuietT > 1.0f || !Body->IsAnyRigidBodyAwake() || RagT > (bFloat ? 90.f : 14.f))) Settle();
}

void ADinoAnimal::Settle()
{
	bSettled = true;
	CurrentMood = EDinoMood::Dead;
	// The pose of the last physics frame is kept for good; the bodies stay for queries only.
	const FTransform W = Body->GetComponentTransform();
	const TArray<FTransform> Keep = Body->GetComponentSpaceTransforms();
	if (Anim) Anim->Freeze(Keep);
	Body->SetSimulatePhysics(false);
	Body->SetWorldTransform(W, false, nullptr, ETeleportType::TeleportPhysics);
	Body->bUpdateJointsFromAnimation = false;
	Cs = Keep;
	CsWorld = W;
	PrimaryActorTick.TickInterval = 0.25f;
	UE_LOG(LogDino, Display, TEXT("%s settled after %.1f s"), *D->Name, RagT);
}

void ADinoAnimal::RunTestShot()
{
	bTestShotDone = true;
	const FVector R = GetActorRightVector(), F = GetActorForwardVector();
	FVector To = OrganPos(EDinoHitZone::Lungs), Dir = -R;
	if (TestShot == TEXT("heart")) To = OrganPos(EDinoHitZone::Heart);
	else if (TestShot == TEXT("gut")) To = OrganPos(EDinoHitZone::Gut);
	else if (TestShot == TEXT("head")) To = OrganPos(EDinoHitZone::Brain);
	else if (TestShot == TEXT("spine")) To = OrganPos(EDinoHitZone::Spine);
	else if (TestShot == TEXT("leg")) To = BonePos(TEXT("forearm_r"));
	else if (TestShot == TEXT("front")) { To = OrganPos(EDinoHitZone::Heart); Dir = -F; }
	else if (TestShot == TEXT("horn")) { const FTransform& H = Cs[D->Head]; To = CsWorld.TransformPosition(H.TransformPosition(D->Ref[D->Head].InverseTransformPosition(D->HornTip))); }
	const FVector A = To - Dir * 3000.0 + FVector(0, 0, 40);
	FDinoBulletHit H;
	const double T0 = FPlatformTime::Seconds();
	const bool bHit = TraceBullet(A, To + (To - A).GetSafeNormal() * 200.0, 780.f, 5600.f, H);
	const double Ms = (FPlatformTime::Seconds() - T0) * 1000.0;
	FString Z;
	for (EDinoHitZone X : H.Zones) Z += StaticEnum<EDinoHitZone>()->GetNameStringByValue((int64)X) + TEXT(" ");
	UE_LOG(LogDino, Display, TEXT("TESTSHOT %s: %s bone %s, zones %s, main %s, path %.0f cm, %s, %.2f ms"), *TestShot, bHit ? TEXT("hit") : TEXT("MISS"), *H.Bone.ToString(), *Z,
		*StaticEnum<EDinoHitZone>()->GetNameStringByValue((int64)H.MainZone), FVector::Dist(H.Entry, H.Exit), H.bStoppedByArmor ? TEXT("stopped by armour") : H.bExited ? TEXT("went through") : TEXT("stayed inside"), Ms);
	if (bHit) { H.DistanceM = 30.f; ApplyBullet(H, 5600.f); }
}
