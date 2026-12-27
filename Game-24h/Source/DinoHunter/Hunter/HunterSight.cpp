#include "Hunter/HunterSight.h"
#include "Hunter/HunterPawn.h"
#include "Dino/Dinosaur.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Misc/App.h"
#include "TextureResource.h"
#include "UObject/Package.h"

namespace hunter_sight { constexpr int32 N = 112; }

FHunterSight::~FHunterSight() { if (USceneCaptureComponent2D* C = Eye.Get()) if (UObjectInitialized()) C->DestroyComponent(); }

bool FHunterSight::Take(TArray<FFloat16Color>& Out)
{
	Eye->CaptureScene(); FTextureRenderTargetResource* R = Target->GameThread_GetRenderTargetResource();
	return R && R->ReadFloat16Pixels(Out) && Out.Num() == hunter_sight::N * hunter_sight::N;
}

float FHunterSight::Share(ADinoHunterPawn* P, const FVector& EyeAt, ADinosaur* D)
{
	if (!P || !D || !D->Body || !FApp::CanEverRender()) return -1.f;
	if (!Target)
	{
		Target.Reset(NewObject<UTextureRenderTarget2D>(GetTransientPackage())); Target->RenderTargetFormat = RTF_RGBA16f; Target->ClearColor = FLinearColor::Black; Target->bAutoGenerateMips = false;
		Target->InitAutoFormat(hunter_sight::N, hunter_sight::N); Target->UpdateResourceImmediate(true);
	}
	if (!Eye.IsValid())
	{
		USceneCaptureComponent2D* C = NewObject<USceneCaptureComponent2D>(P); C->SetUsingAbsoluteLocation(true); C->SetUsingAbsoluteRotation(true);
		C->bCaptureEveryFrame = false; C->bCaptureOnMovement = false; C->bAlwaysPersistRenderingState = false; C->CaptureSource = SCS_SceneDepth; C->TextureTarget = Target.Get();
		FEngineShowFlags& F = C->ShowFlags; F.SetAtmosphere(false); F.SetFog(false); F.SetVolumetricFog(false); F.SetCloud(false); F.SetLumenGlobalIllumination(false); F.SetLumenReflections(false); F.SetDynamicShadows(false);
		F.SetPostProcessing(false); F.SetTranslucency(false); F.SetAmbientOcclusion(false); F.SetMotionBlur(false); F.SetAntiAliasing(false); F.SetTemporalAA(false); F.SetDecals(false); F.SetParticles(false); F.SetNiagara(false); F.SetSkyLighting(false);
		C->RegisterComponentWithWorld(P->GetWorld()); Eye = C;
	}
	const FBoxSphereBounds B = D->Body->Bounds; const double Dist = FVector::Dist(EyeAt, B.Origin), Rad = FMath::Min<double>(B.SphereRadius, 900.); if (Dist < 150. || Dist > 45000.) return -1.f;
	Eye->FOVAngle = FMath::Clamp(2.f * float(FMath::RadiansToDegrees(FMath::Atan2(Rad * .9, Dist))), .8f, 110.f); Eye->SetWorldLocationAndRotation(EyeAt, (B.Origin - EyeAt).Rotation());
	TArray<FFloat16Color> Alone, All;
	Eye->PrimitiveRenderMode = ESceneCapturePrimitiveRenderMode::PRM_UseShowOnlyList; Eye->ClearShowOnlyComponents(); Eye->ShowOnlyActors.Reset(); Eye->ShowOnlyActorComponents(D, false); Eye->HiddenActors.Reset();
	if (!Take(Alone)) return -1.f;
	Eye->PrimitiveRenderMode = ESceneCapturePrimitiveRenderMode::PRM_RenderScenePrimitives; Eye->ClearShowOnlyComponents(); Eye->HiddenActors.Add(P); { TArray<AActor*> Held; P->GetAttachedActors(Held); for (AActor* A : Held) Eye->HiddenActors.Add(A); }
	if (!Take(All)) return -1.f;
	int32 Body = 0, Open = 0;
	for (int32 I = 0; I < Alone.Num(); ++I)
	{
		const float A = Alone[I].R.GetFloat(); if (!(A > 50.f) || A > float(Dist + 1500.)) continue;
		++Body; const float X = All[I].R.GetFloat(); if (FMath::Abs(X - A) < 8.f + A * .004f) ++Open;
	}
	return Body < 12 ? -1.f : float(Open) / Body;
}
