#include "Fx/DinoFxSprites.h"
#include "PrimitiveSceneProxy.h"
#include "DynamicMeshBuilder.h"
#include "Materials/Material.h"
#include "MaterialDomain.h"
#include "Materials/MaterialRenderProxy.h"
#include "SceneManagement.h"
#include "SceneView.h"
#include "Engine/Engine.h"
#include "SceneInterface.h"

namespace
{
struct FDrawSprite
{
	FVector P; FVector3f Axis; float Size, Aspect, Rot, Alpha, Frame, Soft, Heat, Seed; FLinearColor Tint; uint8 Sheet;
};

class FDinoSpriteProxy final : public FPrimitiveSceneProxy
{
public:
	FDinoSpriteProxy(const UDinoSpriteComponent* C) : FPrimitiveSceneProxy(C), Mat(C->Material ? C->Material.Get() : UMaterial::GetDefaultMaterial(MD_Surface))
	{
		Relevance = Mat->GetRelevance_Concurrent(GetScene().GetShaderPlatform());
		bVerifyUsedMaterials = false;
	}
	virtual SIZE_T GetTypeHash() const override { static size_t U; return reinterpret_cast<size_t>(&U); }
	virtual uint32 GetMemoryFootprint() const override { return sizeof(*this) + Items.GetAllocatedSize(); }
	virtual FPrimitiveViewRelevance GetViewRelevance(const FSceneView* View) const override
	{
		FPrimitiveViewRelevance R; R.bDrawRelevance = IsShown(View) && Items.Num() > 0; R.bDynamicRelevance = true;
		R.bShadowRelevance = false; R.bRenderInMainPass = ShouldRenderInMainPass(); R.bUsesLightingChannels = GetLightingChannelMask() != GetDefaultLightingChannelMask();
		Relevance.SetPrimitiveViewRelevance(R); R.bVelocityRelevance = false;
		return R;
	}
	void SetItems(TArray<FDrawSprite>&& In) { Items = MoveTemp(In); }

	virtual void GetDynamicMeshElements(const TArray<const FSceneView*>& Views, const FSceneViewFamily& Family, uint32 VisibilityMap, FMeshElementCollector& Collector) const override
	{
		if (!Items.Num()) return;
		for (int32 Vi = 0; Vi < Views.Num(); ++Vi)
		{
			if (!(VisibilityMap & (1 << Vi))) continue;
			const FSceneView* View = Views[Vi];
			const FVector Cam = View->ViewMatrices.GetViewOrigin();
			const FVector Fwd = View->GetViewDirection(), VR = View->GetViewRight(), VU = View->GetViewUp();
			TArray<TPair<float, int32>, SceneRenderingAllocator> Order; Order.Reserve(Items.Num());
			for (int32 i = 0; i < Items.Num(); ++i)
			{
				const float D = float((Items[i].P - Cam) | Fwd);
				if (D + Items[i].Size * (1.f + Items[i].Aspect) < 5.f) continue;
				if (View->ViewFrustum.IntersectSphere(Items[i].P, Items[i].Size * FMath::Max(1.f, Items[i].Aspect))) Order.Emplace(D, i);
			}
			if (!Order.Num()) continue;
			Order.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key > B.Key; });
			const FVector Org = GetLocalToWorld().GetOrigin();
			FDynamicMeshBuilder B(View->GetFeatureLevel(), 4);
			B.ReserveVertices(Order.Num() * 4); B.ReserveTriangles(Order.Num() * 2);
			for (const auto& O : Order)
			{
				const FDrawSprite& S = Items[O.Value];
				const FVector ToCam = (Cam - S.P).GetSafeNormal();
				FVector R, U; FVector2f Pivot(0.5f, 0.5f); float W = S.Size, H = S.Size;
				const EDinoSheet Sh = EDinoSheet(S.Sheet);
				const FVector Ax(S.Axis);
				if (Ax.IsNearlyZero())
				{   // facing the camera, upright in the world as far as possible, so that top light comes from the top
					R = FVector::CrossProduct(FVector::UpVector, -ToCam); if (R.SizeSquared() < 0.05) R = VR;
					R = R.GetSafeNormal(); U = FVector::CrossProduct(-ToCam, R).GetSafeNormal();
					if (S.Rot != 0.f) { const FVector R0 = R, U0 = U; const float C = FMath::Cos(S.Rot), N = FMath::Sin(S.Rot); R = R0 * C + U0 * N; U = U0 * C - R0 * N; }
				}
				else if (Sh == EDinoSheet::Burst || Sh == EDinoSheet::Flame)
				{   // stands on its foot
					U = Ax; R = FVector::CrossProduct(U, -ToCam).GetSafeNormal(); if (R.IsNearlyZero()) R = VR;
					// seen from above a standing sheet would become a line: lean it towards the viewer
					const double K = FMath::Abs(FVector::DotProduct(ToCam, Ax)); const FVector Face = FVector::CrossProduct(-ToCam, R).GetSafeNormal();
					U = FMath::Lerp(U, Face, FMath::Clamp((K - 0.25) * 1.3, 0.0, 1.0)).GetSafeNormal();
					Pivot = FVector2f(0.5f, 0.055f);
				}
				else if (Sh == EDinoSheet::Streak)
				{
					R = Ax; U = FVector::CrossProduct(-ToCam, R).GetSafeNormal(); W = S.Size * S.Aspect;
				}
				else
				{   // jets run along the axis, foreshortened when they come at us
					R = Ax - ToCam * (Ax | ToCam) * 0.85; const double L = R.Size(); R = L > 1e-3 ? R / L : VR;
					U = FVector::CrossProduct(-ToCam, R).GetSafeNormal(); W *= float(FMath::Max(0.45, L));
					Pivot = FVector2f(0.09f, 0.5f);
				}
				const FVector N = ToCam;
				const float Fr = S.Frame;
				const FColor Col = FLinearColor(S.Tint.R, S.Tint.G, S.Tint.B, FMath::Clamp(S.Alpha, 0.f, 1.f)).ToFColor(false);
				int32 Base = 0;
				const float CamFade = Sh == EDinoSheet::Dot || Sh == EDinoSheet::Streak ? 4.f : FMath::Clamp(S.Size * 0.35f, 8.f, 120.f);
				for (int32 k = 0; k < 4; ++k)
				{
					const FVector2f C(k == 1 || k == 2 ? 1.f : 0.f, k >= 2 ? 1.f : 0.f);   // u right, v up
					FDynamicMeshVertex Vx;
					Vx.Position = FVector3f(S.P - Org + R * ((C.X - Pivot.X) * W) + U * ((C.Y - Pivot.Y) * H));
					Vx.SetTangents(FVector3f(R), FVector3f(U), FVector3f(N));
					Vx.TextureCoordinate[0] = FVector2f(C.X, 1.f - C.Y);
					Vx.TextureCoordinate[1] = FVector2f(Fr, float(S.Sheet));
					Vx.TextureCoordinate[2] = FVector2f(S.Soft, CamFade);
					Vx.TextureCoordinate[3] = FVector2f(S.Heat, S.Seed);
					Vx.Color = Col;
					const int32 Id = B.AddVertex(Vx); if (k == 0) Base = Id;
				}
				B.AddTriangle(Base, Base + 1, Base + 2); B.AddTriangle(Base, Base + 2, Base + 3);
			}
			B.GetMesh(FTranslationMatrix(Org), Mat->GetRenderProxy(), SDPG_World, true, false, Vi, Collector);
		}
	}
private:
	UMaterialInterface* Mat;
	FMaterialRelevance Relevance;
	TArray<FDrawSprite> Items;
};
}

UDinoSpriteComponent::UDinoSpriteComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
	SetCollisionEnabled(ECollisionEnabled::NoCollision);
	SetCastShadow(false); bReceivesDecals = false; bUseAsOccluder = false; SetGenerateOverlapEvents(false); CanCharacterStepUpOn = ECB_No;
	bAffectDistanceFieldLighting = false; bAffectDynamicIndirectLighting = false;
	SetUsingAbsoluteLocation(true); SetUsingAbsoluteRotation(true); SetUsingAbsoluteScale(true);
}
FPrimitiveSceneProxy* UDinoSpriteComponent::CreateSceneProxy() { return new FDinoSpriteProxy(this); }
FBoxSphereBounds UDinoSpriteComponent::CalcBounds(const FTransform& LocalToWorld) const
{
	return FBoxSphereBounds(WorldBox.IsValid ? WorldBox : FBox(LocalToWorld.GetLocation() - FVector(10), LocalToWorld.GetLocation() + FVector(10)));
}

void UDinoSpriteComponent::Add(const FDinoSprite& S)
{
	if (Items.Num() >= MaxSprites) Items.RemoveAt(0, MaxSprites / 8);
	Items.Add(S);
}

void UDinoSpriteComponent::Simulate(float Dt, const TFunctionRef<FVector(const FVector&)>& WindAt)
{
	for (int32 i = Items.Num() - 1; i >= 0; --i)
	{
		FDinoSprite& S = Items[i];
		if (S.Delay > 0.f) { S.Delay -= Dt; continue; }
		S.Age += Dt;
		if (S.Age >= S.Life) { Items.RemoveAtSwap(i, EAllowShrinking::No); continue; }
		const float K = 1.f - FMath::Exp(-S.Drag * Dt);
		if (S.WindK > 0.f || S.V.SizeSquared() > 0.01f || S.Lift != 0.f)
		{
			FVector3f W = S.WindK > 0.f ? FVector3f(WindAt(S.P)) * S.WindK : FVector3f::ZeroVector;
			if (S.Turb > 0.f)
			{
				const float T = S.Age * 0.9f + S.Seed * 37.f;
				W += FVector3f(FMath::Sin(T * 1.7f + S.Seed * 91.f), FMath::Sin(T * 2.3f + S.Seed * 53.f), 0.6f * FMath::Sin(T * 1.3f + S.Seed * 17.f)) * S.Turb;
			}
			S.V += (W - S.V) * K; S.V.Z += S.Lift * Dt;
			S.P += FVector(S.V) * Dt;
			if (S.P.Z < S.GroundZ) { S.P.Z = S.GroundZ; S.V.Z = FMath::Abs(S.V.Z) * 0.2f; }
		}
		S.Rot += S.RotV * Dt;
	}
	Push();
}

void UDinoSpriteComponent::Push()
{
	if (!Items.Num() && bWasEmpty) return;
	bWasEmpty = Items.Num() == 0;
	WorldBox = FBox(ForceInit);
	for (const FDinoSprite& S : Items) WorldBox += FBox(S.P - FVector(FMath::Max(S.Size0, S.Size1) * 1.1), S.P + FVector(FMath::Max(S.Size0, S.Size1) * 1.1));
	if (WorldBox.IsValid) SetWorldLocation(WorldBox.GetCenter());
	UpdateBounds(); MarkRenderTransformDirty(); MarkRenderDynamicDataDirty();
}

void UDinoSpriteComponent::SendRenderDynamicData_Concurrent()
{
	Super::SendRenderDynamicData_Concurrent();
	if (!SceneProxy) return;
	TArray<FDrawSprite> Out; Out.Reserve(Items.Num());
	for (const FDinoSprite& S : Items)
	{
		if (S.Delay > 0.f) continue;
		const float T = FMath::Clamp(S.Age / S.Life, 0.f, 1.f);
		FDrawSprite& D = Out.AddDefaulted_GetRef();
		D.P = S.P; D.Axis = S.Axis; D.Rot = S.Rot; D.Seed = S.Seed; D.Sheet = uint8(S.Sheet); D.Soft = S.Soft; D.Heat = S.Heat; D.Tint = S.Tint; D.Aspect = 1.f;
		D.Size = FMath::Lerp(S.Size0, S.Size1, FMath::Pow(T, S.GrowPow));
		float A = S.Alpha;
		if (S.FadeIn > 0.f) A *= FMath::SmoothStep(0.f, S.FadeIn, T);
		if (S.FadeOut < 1.f) A *= 1.f - FMath::SmoothStep(S.FadeOut, 1.f, T);
		D.Alpha = A;
		switch (S.Sheet)
		{
		case EDinoSheet::Puff: D.Frame = float(S.Variant & 3) * 16.f + FMath::Min(T * 15.f, 14.98f); break;
		case EDinoSheet::Flame: D.Frame = FMath::Fmod(S.Age * S.FrameRate + S.Seed * 64.f, 64.f); break;
		case EDinoSheet::Streak: { const float Sp = S.V.Size(); D.Axis = Sp > 1.f ? S.V / Sp : FVector3f(0, 0, 1); D.Aspect = FMath::Clamp(Sp * 0.018f / FMath::Max(0.05f, S.Size0), 1.f, 24.f); D.Frame = 0.f; break; }
		case EDinoSheet::Dot: D.Frame = 0.f; break;
		default: D.Frame = FMath::Min(T * 63.f, 62.98f); break;
		}
	}
	FDinoSpriteProxy* Px = static_cast<FDinoSpriteProxy*>(SceneProxy);
	ENQUEUE_RENDER_COMMAND(DinoSprites)([Px, Out = MoveTemp(Out)](FRHICommandListBase&) mutable { Px->SetItems(MoveTemp(Out)); });
}
