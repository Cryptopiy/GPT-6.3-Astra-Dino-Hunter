#include "UI/DinoTrophyView.h"
#include "DinoHunterModule.h"
#include "Foliage/DinoForest.h"
#include "Dino/Dinosaur.h"
#include "Dino/DinoBodyModel.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "UI/DinoUIText.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

ADinoTrophyView::ADinoTrophyView()
{
	PrimaryActorTick.bCanEverTick = true; PrimaryActorTick.bTickEvenWhenPaused = true; PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Capture = CreateDefaultSubobject<USceneCaptureComponent2D>(TEXT("Inside"));
	Capture->SetupAttachment(RootComponent);
	Capture->PrimitiveRenderMode = ESceneCapturePrimitiveRenderMode::PRM_UseShowOnlyList;
	Capture->CaptureSource = ESceneCaptureSource::SCS_SceneColorHDR;   // alpha = 1 - opacity
	Capture->bCaptureEveryFrame = false; Capture->bCaptureOnMovement = false; Capture->bAlwaysPersistRenderingState = true;
	FEngineShowFlags& F = Capture->ShowFlags;
	F.SetAtmosphere(false); F.SetFog(false); F.SetVolumetricFog(false); F.SetCloud(false); F.SetLighting(false); F.SetDynamicShadows(false); F.SetGlobalIllumination(false); F.SetReflectionEnvironment(false); F.SetSkyLighting(false); F.SetPostProcessing(false); F.SetMotionBlur(false); F.SetEyeAdaptation(false); F.SetBloom(false); F.SetAntiAliasing(true); F.SetTemporalAA(true);
}

static TSharedPtr<FJsonObject> ReadJson(const FString& F)
{
	FString J; TSharedPtr<FJsonObject> O; if (!FFileHelper::LoadFileToString(J, *F)) return nullptr;
	TSharedRef<TJsonReader<>> R = TJsonReaderFactory<>::Create(J); FJsonSerializer::Deserialize(R, O); return O;
}

void ADinoTrophyView::Begin(ADinosaur* A, ACameraActor* C)
{
	End();
	Animal = A; Cam = C; Shots = A->Shots().Num(); Age = 0; Show = 0; bOn = true;
	FBox B = A->Body ? A->Body->Bounds.GetBox() : A->GetComponentsBoundingBox(true);
	Centre = B.GetCenter(); Focus = FocusNow = Centre;
	const float Len = float(FMath::Max(B.GetSize().X, B.GetSize().Y));
	Dist = FMath::Clamp(A->Model() ? A->Model()->LengthM * 100.f * A->Who.Size : Len, 155.f, 1350.f);
	// The player may already be paused at the change of view, in which
	// case updating visibility in the next normal pawn tick is too late.
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
		if (APawn* Hunter = PC->GetPawn(); Hunter && !Hunter->IsHidden())
		{
			HiddenHunter = Hunter;
			Hunter->SetActorHiddenInGame(true);
		}
	if (A->Body && A->Body->GetBoneIndex(TEXT("hips")) != INDEX_NONE)
	{
		const FVector Hips = A->Body->GetSocketLocation(TEXT("hips"));
		// Bounds are extended for animation, the carcass can have rolled far
		// from its former root. Follow its current spine during examination.
		Centre = FMath::Lerp(Hips, B.GetCenter(), .36);
		FocusNow = Centre;
	}
	const FVector From = Cam.IsValid() ? Cam->GetActorLocation() : Centre + FVector(Dist, 0, 0);
	Yaw0 = float((From - Centre).Rotation().Yaw);

	// organs: meshes made by Scripts/ui/organs.py, one per organ and bone, vertices relative to the bone in the bind pose
	const FString Key = FString(FDinoText::SpeciesKey(A->Who.Species));
	UMaterialInterface* Solid = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/UI/Organs/M_Organ.M_Organ")); UMaterialInterface* Soft = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/UI/Organs/M_OrganSoft.M_OrganSoft"));
	if (TSharedPtr<FJsonObject> O = ReadJson(FPaths::ProjectContentDir() / TEXT("Data/organ_meshes.json")))
	{
		const TArray<TSharedPtr<FJsonValue>>* L = nullptr;
		if (A->Who.Age < 0.35f) O->TryGetArrayField(Key + TEXT("_Calf"), L);
		if (L || O->TryGetArrayField(Key, L)) for (const TSharedPtr<FJsonValue>& V : *L)
		{
			const TSharedPtr<FJsonObject> E = V->AsObject(); const FString Name = E->GetStringField(TEXT("mesh"));
			UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/UI/Organs/%s.%s"), *Name, *Name), nullptr, LOAD_NoWarn | LOAD_Quiet);
			if (!M) { UE_LOG(LogDino, Warning, TEXT("Trophy: no %s"), *Name); continue; }
			UStaticMeshComponent* K = NewObject<UStaticMeshComponent>(this); K->SetStaticMesh(M); K->SetupAttachment(RootComponent); K->SetCollisionEnabled(ECollisionEnabled::NoCollision); K->SetCastShadow(false);
			K->bVisibleInSceneCaptureOnly = true; K->SetUsingAbsoluteLocation(true); K->SetUsingAbsoluteRotation(true); K->SetUsingAbsoluteScale(true); K->bAffectDynamicIndirectLighting = false; K->bAffectDistanceFieldLighting = false;
			const TArray<TSharedPtr<FJsonValue>>& Col = E->GetArrayField(TEXT("color"));
			UMaterialInterface* OM = E->GetNumberField(TEXT("opacity")) < 0.8 ? Soft : Solid;
			if (OM) { UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(OM, this); D->SetVectorParameterValue(TEXT("Color"), FLinearColor(float(Col[0]->AsNumber()), float(Col[1]->AsNumber()), float(Col[2]->AsNumber()))); D->SetScalarParameterValue(TEXT("Opacity"), float(E->GetNumberField(TEXT("opacity")))); K->SetMaterial(0, D); Mids.Add(D); }
			else Mids.Add(nullptr);
			K->SetTranslucentSortPriority(int32(E->GetNumberField(TEXT("sort"))));
			K->RegisterComponent(); Capture->ShowOnlyComponent(K);
			Organs.Add(K); OrganBones.Add(FName(E->GetStringField(TEXT("bone")))); OrganNames.Add(FName(E->GetStringField(TEXT("organ"))));
		}
	}
	if (UMaterialInterface* LM = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/UI/Organs/M_BulletLine.M_BulletLine"))) LineMid = UMaterialInstanceDynamic::Create(LM, this);

	FVector2D V(1920, 1080); if (GEngine && GEngine->GameViewport) GEngine->GameViewport->GetViewportSize(V);
	Inside = NewObject<UTextureRenderTarget2D>(this); Inside->ClearColor = FLinearColor(0, 0, 0, 1); Inside->Filter = TF_Bilinear;
	Inside->InitCustomFormat(FMath::Max(64, int32(V.X)), FMath::Max(64, int32(V.Y)), PF_FloatRGBA, true); Inside->UpdateResourceImmediate(true);
	Capture->TextureTarget = Inside;
	if (UMaterialInterface* PM = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/UI/Organs/M_TrophyPost.M_TrophyPost")))
	{
		Post = UMaterialInstanceDynamic::Create(PM, this); Post->SetTextureParameterValue(TEXT("Inside"), Inside); Post->SetScalarParameterValue(TEXT("Show"), 0.f);
		if (Cam.IsValid()) Cam->GetCameraComponent()->PostProcessSettings.AddBlendable(Post.Get(), 1.f);
	}
	if (A->Body) { A->Body->SetRenderCustomDepth(true); A->Body->SetCustomDepthStencilValue(77); }
	PlaceOrgans();
	CameraLift = 0.f; CameraScale = 1.f; CameraArc = 13.f; bFramed = false;
	ShowShot(0);
	if (!Points.IsEmpty()) FindOpening();
	bFramed = true;
}

void ADinoTrophyView::PlaceOrgans()
{
	const ADinosaur* A = Animal.Get(); if (!A) return;
	for (int32 i = 0; i < Organs.Num(); ++i)
	{
		const USkeletalMeshComponent* B = A->Body; FTransform T = B ? B->GetComponentTransform() : A->GetActorTransform();
		if (B && B->GetBoneIndex(OrganBones[i]) != INDEX_NONE) T = B->GetSocketTransform(OrganBones[i]);
		Organs[i]->SetWorldTransform(T);
	}
}

static FVector BindWorld(const ADinosaur* A, const FVector& P, FName Bone)
{
	const USkeletalMeshComponent* B = A->Body; if (!B) return A->GetActorTransform().TransformPosition(P);
	const int32 I = B->GetBoneIndex(Bone); const USkeletalMesh* M = B->GetSkeletalMeshAsset();
	if (I == INDEX_NONE || !M) return B->GetComponentTransform().TransformPosition(P);
	const FReferenceSkeleton& R = M->GetRefSkeleton(); FTransform Ref = R.GetRefBonePose()[I]; for (int32 p = R.GetParentIndex(I); p != INDEX_NONE; p = R.GetParentIndex(p)) Ref = Ref * R.GetRefBonePose()[p];
	return B->GetSocketTransform(Bone).TransformPosition(Ref.InverseTransformPosition(P));
}

void ADinoTrophyView::ShowShot(int32 Index)
{
	ADinosaur* A = Animal.Get(); if (!A) return;
	for (UStaticMeshComponent* C : Path) if (C) { Capture->RemoveShowOnlyComponent(C); C->DestroyComponent(); }
	Path.Reset(); Points.Reset(); ShotT = 0; Shot = Index;
	if (!A->Shots().IsValidIndex(Index)) return;
	const FDinoShotRecord& R = A->Shots()[Index];
	for (const FDinoShotSegment& S : R.Path) { if (Points.Num() == 0) Points.Add(BindWorld(A, S.In, S.Bone)); Points.Add(BindWorld(A, S.Out, S.Bone)); }
	if (Points.Num() < 2) { Points = { R.EntryWorld, R.EntryWorld + R.Direction * 30.0 }; }
	FVector Dir = (Points[1] - Points[0]).GetSafeNormal(); if (Points.Num() > 2) Dir = (Points.Last() - Points[0]).GetSafeNormal();
	Focus = (Points[0] + Points.Last()) * 0.5;
	// Show the side of entry while keeping the thorax in profile. A view
	// along the incoming round hides the path behind the tail or shoulder.
	if (Index == 0 && !bFramed)
	{
		FVector Forward = A->GetActorForwardVector();
		if (A->Body && A->Body->GetBoneIndex(TEXT("spine_04")) != INDEX_NONE)
		{
			const FVector Spine = A->Body->GetSocketLocation(TEXT("spine_04")) - A->Body->GetSocketLocation(TEXT("hips"));
			if (Spine.Size2D() > 5.) Forward = Spine.GetSafeNormal2D();
		}
		FVector Facing(-Forward.Y,Forward.X,0.);
		if (FVector::DotProduct(Facing,Dir)>0.) Facing *= -1.;
		Side = FVector::CrossProduct(Forward,Facing).Z >= 0. ? -1.f : 1.f;
		Yaw0 = float(Facing.Rotation().Yaw) + Side * 19.f;
	}

	// line: one thin cylinder per stretch, plus the way it came
	UStaticMesh* Cyl = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder")); UStaticMesh* Ball = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	auto Piece = [&](UStaticMesh* M, const FTransform& T, float Order)
	{
		UStaticMeshComponent* K = NewObject<UStaticMeshComponent>(this); K->SetStaticMesh(M); K->SetupAttachment(RootComponent); K->SetCollisionEnabled(ECollisionEnabled::NoCollision); K->SetCastShadow(false); K->bVisibleInSceneCaptureOnly = true;
		K->SetUsingAbsoluteLocation(true); K->SetUsingAbsoluteRotation(true); K->SetUsingAbsoluteScale(true); if (LineMid) K->SetMaterial(0, LineMid);
		K->SetTranslucentSortPriority(50); K->RegisterComponent(); K->SetWorldTransform(T); Capture->ShowOnlyComponent(K); Path.Add(K);
	};
	const float Th = FMath::Clamp(Dist * .00094f, .29f, 1.4f);
	auto Seg = [&](const FVector& P, const FVector& Q) { const FVector D = Q - P; if (D.Size() < 0.5) return; Piece(Cyl, FTransform(FRotationMatrix::MakeFromZ(D).ToQuat(), (P + Q) * 0.5, FVector(Th / 50.f, Th / 50.f, D.Size() / 100.0)), 0); };
	Seg(Points[0] - Dir * Dist * .115f, Points[0]);
	for (int32 i = 0; i + 1 < Points.Num(); ++i) Seg(Points[i], Points[i + 1]);
	if (R.bExit) Seg(Points.Last(), Points.Last() + (Points.Last() - Points[Points.Num() - 2]).GetSafeNormal() * Dist * .055f);
	Piece(Ball, FTransform(FQuat::Identity, Points[0], FVector(Th / 50.f * 3.4f)), 0);
	if (!R.bExit) Piece(Ball, FTransform(FQuat::Identity, Points.Last(), FVector(Th / 50.f * 2.4f)), 0);
	// organs the bullet has touched are clearer
	TSet<FName> Hit; for (const FDinoShotSegment& S : R.Path) Hit.Add(FName(*StaticEnum<EDinoOrgan>()->GetNameStringByValue(int64(S.Organ))));
	for (int32 i = 0; i < Mids.Num(); ++i) if (Mids[i]) Mids[i]->SetScalarParameterValue(TEXT("Hit"), Hit.Contains(OrganNames[i]) ? 1.f : 0.f);
}

void ADinoTrophyView::End()
{
	if (AActor* H = HiddenHunter.Get()) H->SetActorHiddenInGame(false);
	HiddenHunter.Reset();
	if (ADinosaur* A = Animal.Get()) if (A->Body) A->Body->SetRenderCustomDepth(false);
	if (Cam.IsValid() && Post) Cam->GetCameraComponent()->PostProcessSettings.RemoveBlendable(Post.Get());
	for (UStaticMeshComponent* C : Path) if (C) C->DestroyComponent();
	for (UStaticMeshComponent* C : Organs) if (C) C->DestroyComponent();
	Path.Reset(); Organs.Reset(); OrganBones.Reset(); OrganNames.Reset(); Mids.Reset(); Points.Reset(); Capture->ShowOnlyComponents.Reset(); Post = nullptr; bOn = false; Animal = nullptr;
}

FDinoCampView ADinoTrophyView::Framing(float In, float Swing, const FVector& Wound,
	float Bearing, float Elevation, float Scale) const
{
	FDinoCampView V;
	// Keep the torso the same apparent size when the stand must be brought
	// closer to avoid a tree. The eye is never placed below the terrain.
	V.Fov = FMath::RadiansToDegrees(2.f * FMath::Atan(.383864f / Scale));
	const FVector Look = FMath::Lerp(Centre, Wound, .34f * In);
	const float D = Dist * FMath::Lerp(2.07f, 1.62f, In) * Scale;
	const float Pitch = FMath::Lerp(14.f, 10.f, In) + Elevation;
	const FVector Dir = FRotator(Pitch, Bearing + Side * Swing, 0).Vector();
	FVector P = Look + Dir * D;
	if (const UWorld* W = GetWorld())
	{
		FCollisionQueryParams Q(TEXT("trophy"), false, Animal.Get()); FHitResult H;
		if (HiddenHunter.IsValid()) Q.AddIgnoredActor(HiddenHunter.Get());
		if (W->LineTraceSingleByChannel(H, FVector(P.X, P.Y, Look.Z + 600), FVector(P.X, P.Y, Look.Z - 800), ECC_WorldStatic, Q)) P.Z = FMath::Max(P.Z, H.Location.Z + 70.0);
	}
	V.Rot = (Look - P).Rotation();
	V.Rot.Yaw += 6.5f / Scale;
	V.Loc = P;
	return V;
}

void ADinoTrophyView::FindOpening()
{
	// Choose once, while paused. Recomputing for every shot would jump
	// the view just as the hunter is comparing two different paths.
	ADinosaur* A = Animal.Get();
	const UWorld* W = GetWorld();
	const ADinoForest* Forest = ADinoForest::Get(W);
	if (!A || !W || !A->Body || !Forest || !Forest->IsLoaded()) return;
	struct FSample { FVector At; float Weight; };
	TArray<FSample, TInlineAllocator<6>> Targets;
	Targets.Add({Focus, 3.5f});
	for (FName Bone : { FName("hips"), FName("spine_02"), FName("spine_04"), FName("head"), FName("tail_02") })
		if (A->Body->GetBoneIndex(Bone) != INDEX_NONE)
			Targets.Add({A->Body->GetSocketLocation(Bone), Bone == TEXT("tail_02") ? .5f : 1.f});
	FCollisionQueryParams Q(TEXT("trophyOpening"), false, A);
	if (HiddenHunter.IsValid()) Q.AddIgnoredActor(HiddenHunter.Get());
	// A branch can project well beyond a solid trunk even if there is
	// only sparse leaf cover at the particular height of the eye ray.
	TArray<FDinoTrunk> Trees;
	Forest->TrunksInRadius(Centre, Dist * 2.45f + 425.f, Trees, 6.f);
	Trees.RemoveAll([](const FDinoTrunk& Tr) { return Tr.Top.Z - Tr.Base.Z < 315.; });
	auto Boughs = [&](const FVector& Eye, const FVector& End)
	{
		float Worst = 0.f;
		const FVector Ray = End - Eye;
		const double Denom = FMath::Max(1., Ray.SizeSquared2D());
		for (const FDinoTrunk& Tr : Trees)
		{
			const double U = ((Tr.Base.X-Eye.X)*Ray.X + (Tr.Base.Y-Eye.Y)*Ray.Y) / Denom;
			if (U < -.1 || U > .99) continue;
			const FVector At = Eye + Ray * FMath::Max(0., U);
			const float H = float(At.Z - Tr.Base.Z);
			const float TreeH = float(Tr.Top.Z - Tr.Base.Z);
			if (H < 25 || H > TreeH + 250) continue;
			const float R = FMath::Clamp(Tr.Radius * 8.5f + 80.f, 145.f, 360.f);
			const float Gap = float(FVector::Dist2D(At,Tr.Base));
			// Give hanging boughs extra room when they are close to
			// the lens. Close needles otherwise cover most of a shoulder.
			const float Near = FMath::Lerp(1.8f, .65f, float(FMath::Clamp(U,0.,1.)));
			const float Reach = R * FMath::Lerp(.54f, 1.f, FMath::SmoothStep(30.f,215.f,H));
			Worst = FMath::Max(Worst, Near * (1.f - FMath::SmoothStep(.3f*Reach,Reach,Gap)));
		}
		return Worst;
	};
	auto Cost = [&](const FVector& Eye)
	{
		float Loss = 0.f;
		for (const FSample& S : Targets)
		{
			FDinoTrunk Hit;
			// A lowered rib or tail joint may be just below ground.
			// Test visibility as far as the near surface, not through the carcass.
			const FVector End = S.At + (Eye-S.At).GetSafeNormal() * (Dist * .065f);
			const bool bBlocked = Forest->FirstTrunkHit(Eye, End, Hit, 15.f)
				|| W->LineTraceTestByChannel(Eye, End, ECC_Visibility, Q);
			Loss += S.Weight * (bBlocked ? 7.f : FMath::Min(5.f, Forest->CoverAlong(Eye, End) + Boughs(Eye, End)));
		}
		return Loss;
	};
	const float Preferred = Yaw0;
	float Best = TNumericLimits<float>::Max(), Initial = 0.f;
	// The swing is modest in a small gap. Evaluate the full range including
	// the return swing for a human who stays on the trophy for a minute.
	struct FArc { float Lift, Scale, Amplitude; };
	for (FArc C : { FArc{0.f, 1.f, 13.f}, FArc{6.f, .84f, 6.f},
			FArc{14.f, .69f, 4.f}, FArc{24.f, .62f, 2.f} })
	{
		for (float Delta : {0.f,-16.f,15.f,-31.f,31.f,-49.f,46.f,-67.f,114.f,136.f,152.f,169.f,185.f,204.f,218.f})
		{
			const float Bearing = Preferred + Side * Delta;
			const float Profile = FMath::Abs(FMath::Sin(FMath::DegreesToRadians(19.f + Delta)));
			const float Penalty = .009f * FMath::Abs(FMath::UnwindDegrees(Delta)) + .051f * C.Lift
				+ 3.2f * FMath::Square(FMath::Max(0.f, Profile - .38f));
			if (Penalty >= Best) continue;
			auto Stage = [&](float In, float Swing) {
				return Cost(Framing(In, Swing * C.Amplitude, Focus, Bearing, C.Lift, C.Scale).Loc);
			};
			const float Start = Stage(0,0);
			if (.5f * Start + Penalty >= Best) continue;
			const float Mid = Stage(.5f,.36f), End = Stage(1,.62f);
			const float Far = Stage(1,1), Back = Stage(1,-1);
			const float Worst = FMath::Max3(FMath::Max(Start,Mid), FMath::Max(End,Far), Back);
			const float Score = .5f*Worst + .13f*Start + .11f*Mid + .15f*End + .06f*Far + .05f*Back + Penalty;
			if (Best == TNumericLimits<float>::Max()) Initial = Score;
			if (Score < Best)
			{
				Best = Score; Yaw0 = Bearing; CameraLift = C.Lift; CameraScale = C.Scale; CameraArc = C.Amplitude;
			}
			if (Best < .025f) return;
		}
	}
	UE_LOG(LogDino, Display, TEXT("[Trophy] obstruction %.2f -> %.2f, bearing %.1f, pitch +%.1f, distance x%.2f"),
		Initial, Best, Yaw0, CameraLift, CameraScale);
}

FDinoCampView ADinoTrophyView::ViewAt(float T)
{
	return Framing(FMath::SmoothStep(1.5f, 9.f, T), CameraArc * FMath::Sin(T * .067f),
		FocusNow, Yaw0, CameraLift, CameraScale);
}

void ADinoTrophyView::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!bOn) return;
	Dt = FMath::Min(Dt, 0.05f); Age += Dt; ShotT += Dt;
	FocusNow = FMath::VInterpTo(FocusNow, Focus, Dt, 1.6f);
	Show = FMath::SmoothStep(1.2f, 3.2f, Age);
	PlaceOrgans();
	if (!Cam.IsValid() || !Inside) return;
	Capture->SetWorldLocationAndRotation(Cam->GetActorLocation(), Cam->GetActorRotation()); Capture->FOVAngle = Cam->GetCameraComponent()->FieldOfView;
	if (LineMid && Points.Num()) { LineMid->SetScalarParameterValue(TEXT("Grow"), FMath::SmoothStep(1.4f, 3.2f, Age) * FMath::SmoothStep(0.f, 1.2f, ShotT)); LineMid->SetVectorParameterValue(TEXT("Start"), FLinearColor(Points[0] - (Points.Last() - Points[0]).GetSafeNormal() * Dist * .115)); LineMid->SetScalarParameterValue(TEXT("Length"), float((Points.Last() - Points[0]).Size() + Dist * .18f)); }
	if (Post) { Post->SetScalarParameterValue(TEXT("Show"), Show); Post->SetVectorParameterValue(TEXT("Focus"), FLinearColor(FocusNow)); Post->SetScalarParameterValue(TEXT("Radius"), FMath::Max(90.f, Dist * .288f)); }
	Capture->CaptureSceneDeferred();
}
