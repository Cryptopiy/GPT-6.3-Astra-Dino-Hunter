#include "DinoRifle.h"
#include "DinoAudio.h"
#include "DinoBallistics.h"
#include "DinoEnv.h"
#include "DinoLaunchParams.h"
#include "DinoWorldFx.h"
#include "DinoSky.h"
#include "DinoWorldMap.h"
#include "Camera/CameraTypes.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/FileHelper.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "RHIGPUReadback.h"
#include "RenderingThread.h"
#include "TextureResource.h"
#include <atomic>

namespace
{
	// The view state of the player holds the measured exposure. The list is private; an explicit instantiation may name it.
	template <typename FTag, typename FTag::FMember Member> struct TReach { friend typename FTag::FMember Reach(FTag) { return Member; } };
	struct FPlayerViews { using FMember = TArray<FSceneViewStateReference> ULocalPlayer::*; friend FMember Reach(FPlayerViews); };
	template struct TReach<FPlayerViews, &ULocalPlayer::ViewStates>;
}

namespace RifleMotion
{
	// Where the ocular glass sits and how much it grows when the eye is behind it (cm in rifle space).
	constexpr float LensCloseX=1.93f, LensCloseScale=1.27f;
	TAutoConsoleVariable<int32> CVarThrough(TEXT("dino.ScopeThrough"),1,TEXT("1: with the eye at the scope the main view is magnified; 0: the glass shows a scene capture"));

	struct FMarker { float Time; FName Name; };
	struct FClip
	{
		int32 First = 0, Count = 0;
		bool Loop = false;
		TArray<FMarker> Markers;
	};
	struct FPart
	{
		FName Name;
		FVector Pivot;
		UStaticMeshComponent* Mesh;
	};
	/** Mean luminance of the soft surroundings, read back from the graphics card. */
	struct FMeter
	{
		TUniquePtr<FRHIGPUTextureReadback> Back;      // render thread only
		std::atomic<float> Luminance{-1.f};
	};
	struct FMapping
	{
		int32 Bone, Index;
	};
	struct FArm
	{
		UPoseableMeshComponent* Mesh=nullptr;
		TArray<FMapping> Pairs;
	};
	/** A mass on a damped spring: it arrives late, swings a little past its place and settles. */
	struct FSwing
	{
		FVector X = FVector::ZeroVector, V = FVector::ZeroVector;
		void Step(const FVector& Want, float Omega, float Damping, float Dt)
		{
			const int32 N = FMath::Clamp(FMath::CeilToInt(Dt * 240.f), 1, 60);
			const double H = Dt / N;
			for (int32 I = 0; I < N; ++I)
			{
				V += ((Want - X) * double(Omega * Omega) - V * double(2.f * Damping * Omega)) * H;
				X += V * H;
			}
		}
	};
	struct FSpent
	{
		UStaticMeshComponent* Mesh=nullptr;
		FVector Pos = FVector::ZeroVector, Velocity = FVector::ZeroVector;
		FQuat Q = FQuat::Identity;
		float Age=0.f;
		bool bRest=false;
	};

	bool Read(const FString& Path, TSharedPtr<FJsonObject>& D)
	{
		FString Text;
		return FFileHelper::LoadFileToString(Text,*Path) && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),D) && D.IsValid();
	}
	FTransform Decode(const float* P)
	{
		return FTransform(FQuat(P[0],P[1],P[2],P[3]).GetNormalized(),FVector(P[4],P[5],P[6]));
	}
	float Cubic(float X)
	{
		X=FMath::Clamp(X,0.f,1.f);
		return X*X*(3.f-2.f*X);
	}
	void Sound(const UObject* Owner,FName Name,float Vol=1.f)
	{
		if (UDinoAudioSubsystem* A=UDinoAudioSubsystem::Get(Owner)) A->Play2D(Name,Vol);
	}
	void Setup(UPrimitiveComponent* C,USceneComponent* Parent)
	{
		C->SetupAttachment(Parent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetCastShadow(false);
		C->bAffectDistanceFieldLighting=false;
		C->bAffectDynamicIndirectLighting=false;
		C->bVisibleInReflectionCaptures=false;
		C->bVisibleInRealTimeSkyCaptures=false;
		C->SetHiddenInSceneCapture(true);
		C->SetReceivesDecals(false);
	}
}

using namespace RifleMotion;

struct FDinoRifleAnim
{
	FName Name;
	FClip* Playing=nullptr;
	TMap<FName,FClip> Clips;
	TArray<uint8> Binary;
	int32 Stride=0;
	double Time=0., Clock=0.;
	float FPS=60.f, Blend=.0f, Age=0.f, Move=0.f, Stance=0.f, Exertion=0.f;
	float Aim=0.f, Magnification=3.f, ZoomTo=3.f, BreathReturn=0.f, Stability=.0f, Delay=0.f;
	float FireRequest=0.f, PrevT=-1.f;
	bool bTrigger=false, bReload=false, bInspect=false, bSprint=false, bInAim=false, bShow=false, bEmptyClick=false;
	bool bOpen=false, bHadCase=false, bFeed=false, bStopLoad=false;
	int32 ShowIndex=-1, Insertions=0;
	FRotator Turn=FRotator::ZeroRotator;
	// Weight of the rifle: place (cm, camera axes) and turn (degrees: pitch, yaw, roll) beside the clip; the eye has its own small one.
	FVector BodyV=FVector::ZeroVector, BodyWas=FVector::ZeroVector;
	FSwing Place, Tilt, EyeSwing;
	double EyeZ=0., EyeVz=0.;
	bool bEyeZ=false;
	float Gaze=0.f;
	// Something solid stands before the muzzle: 0 free .. 1 rifle drawn in, muzzle up.
	float Block=0.f, BlockV=0.f, BlockWant=0.f;
	FRandomStream Random;
	FArm Arms[2];
	TArray<FPart> Parts;
	TArray<FSpent> Cases;
	TArray<FTransform> Pose, Previous;
	float Sc[12]{}, OldSc[12]{};
	USceneComponent* Rig=nullptr;
	UStaticMeshComponent* Round=nullptr;
	UStaticMeshComponent* Brass=nullptr;
	UStaticMeshComponent* Mag[4]{};
	FVector InBox[4]{};
	UMaterialInstanceDynamic* Lens=nullptr;
	UStaticMeshComponent* LensPart=nullptr;
	USceneCaptureComponent2D* Capture=nullptr;
	bool bGlassVisible=false;
	// Eye at the glass: main view magnified, a small capture for the soft surroundings.
	USceneCaptureComponent2D* Around=nullptr;
	bool bThrough=false, bViewThrough=false;
	int32 AroundFrames=0, ThroughFrames=0, LeaveFrames=1000;
	int32 LogFrames=0;
	// A capture has no Lumen of its own and takes the open sky for the shade: under old trees it is many times too bright.
	// Its mean is measured once per raise and brought to what the eye saw at that moment.
	TSharedPtr<FMeter,ESPMode::ThreadSafe> Meter;
	float LumFree=0.f, Shade=1.f;
	float EyeFree=0.f, EyeNow=0.f;      // exposure of the player's view before and behind the scope
	float Lift=0.f;
	UTextureRenderTarget2D* Picture=nullptr;
	FVector Muzzle=FVector(84,0,5.6);
	FVector Glass=FVector(30.8,0,10.15);

	const float* Frame(int32 I) const
	{
		return reinterpret_cast<const float*>(Binary.GetData())+(Playing->First+I)*Stride;
	}
	double Duration() const { return (Playing->Count - (Playing->Loop ? 0 : 1))/double(FPS); }

	bool Load(UDinoRifleComponent* Owner)
	{
		const FString Root=FPaths::ProjectContentDir()/TEXT("RifleData");
		TSharedPtr<FJsonObject> Meta, Asm;
		if (!Read(Root/TEXT("anims.json"),Meta) || !Read(Root/TEXT("assembly.json"),Asm) ||
			!FFileHelper::LoadFileToArray(Binary,*(Root/TEXT("anims.bin")))) return false;
		Stride=Meta->GetIntegerField(TEXT("stride"));
		FPS=Meta->GetNumberField(TEXT("fps"));
		if (Stride!=999 || FPS<=1.f) return false;
		for (const auto& Pair : Meta->GetObjectField(TEXT("clips"))->Values)
		{
			const auto& O=Pair.Value->AsObject();
			FClip& Clip=Clips.Add(FName(*Pair.Key));
			Clip.First=O->GetIntegerField(TEXT("first"));
			Clip.Count=O->GetIntegerField(TEXT("frames"));
			Clip.Loop=O->GetBoolField(TEXT("loop"));
			if (Clip.First<0 || Clip.Count<2 || int64(Clip.First+Clip.Count)*Stride*4>Binary.Num()) return false;
			for (const auto& V : O->GetArrayField(TEXT("events")))
			{
				auto E=V->AsObject();
				Clip.Markers.Add({(float)E->GetNumberField(TEXT("t")),FName(*E->GetStringField(TEXT("name")))});
			}
		}
		if (Clips.Num()<19) return false;
		Random.Initialize(FDinoLaunchParams::Get().Seed^0x2382ca17);
		AActor* Actor=Owner->GetOwner();
		Rig=NewObject<USceneComponent>(Actor);
		Rig->SetupAttachment(Owner);
		Rig->RegisterComponent();
		TMap<FName,UStaticMesh*> Models;
		auto Add = [Actor,this](UStaticMesh* M)
		{
			auto* C=NewObject<UStaticMeshComponent>(Actor);
			Setup(C,Rig);
			C->SetStaticMesh(M);
			C->RegisterComponent();
			return C;
		};
		auto V3 = [](const TArray<TSharedPtr<FJsonValue>>& A) { return FVector(A[0]->AsNumber(),A[1]->AsNumber(),A[2]->AsNumber()); };
		for (const auto& Pair : Asm->GetObjectField(TEXT("parts"))->Values)
		{
			const auto& O=Pair.Value->AsObject();
			const FName Id(*Pair.Key);
			if (Id==TEXT("bullet")) continue;
			UStaticMesh* M=LoadObject<UStaticMesh>(nullptr,*O->GetStringField(TEXT("mesh")));
			if (!M) return false;
			Models.Add(Id,M);
			if (Id==TEXT("cartridge") || Id==TEXT("case_fired")) continue;
			auto* C=Add(M);
			const FVector Pivot=V3(O->GetArrayField(TEXT("pivot")));
			C->SetRelativeLocation(Pivot);
			Parts.Add({Id,Pivot,C});
			if (Id==TEXT("scope_lens_rear")) { Lens=C->CreateDynamicMaterialInstance(0); LensPart=C; }
		}
		if (!Lens || !Models.Contains(TEXT("cartridge")) || !Models.Contains(TEXT("case_fired"))) return false;
		Round=Add(Models[TEXT("cartridge")]);
		Brass=Add(Models[TEXT("case_fired")]);
		Brass->SetVisibility(false);
		Round->SetVisibility(false);
		const auto& Box=Asm->GetArrayField(TEXT("magazine_rounds"));
		for (int I=0;I<4;++I)
		{
			InBox[I]=V3(Box[I]->AsArray());
			Mag[I]=Add(Models[TEXT("cartridge")]);
			Mag[I]->SetRelativeLocation(InBox[I]);
		}
		Pose.Init(FTransform::Identity,141);
		for (int I=0;I<2;++I)
		{
			FArm& A=Arms[I];
			USkeletalMesh* SK=LoadObject<USkeletalMesh>(nullptr,I ? TEXT("/Game/Rifle/Hands/SKM_ArmL.SKM_ArmL") : TEXT("/Game/Rifle/Hands/SKM_ArmR.SKM_ArmR"));
			if (!SK) return false;
			A.Mesh=NewObject<UPoseableMeshComponent>(Actor);
			Setup(A.Mesh,Owner);
			A.Mesh->SetSkinnedAssetAndUpdate(SK);
			A.Mesh->SetBoundsScale(3.f);
			A.Mesh->RegisterComponent();
			A.Mesh->AddTickPrerequisiteComponent(Owner);
			const auto& Names=Meta->GetArrayField(I ? TEXT("bones_l") : TEXT("bones_r"));
			for (int J=0; J<Names.Num(); ++J)
			{
				int32 Index=A.Mesh->GetBoneIndex(FName(*Names[J]->AsString()));
				if (Index==INDEX_NONE) { UE_LOG(LogDino,Error,TEXT("Arm %d: missing bone %s"),I,*Names[J]->AsString()); continue; }
				A.Pairs.Add({Index,3+69*I+J});
			}
		}
		UE_LOG(LogDino,Display,TEXT("Rifle: %d components, right/left bones %d/%d, %d clips"),Parts.Num(),Arms[0].Pairs.Num(),Arms[1].Pairs.Num(),Clips.Num());
		return true;
	}

	void Sample()
	{
		const float F=(float)(Time*FPS);
		int I=FMath::Clamp(FMath::FloorToInt(F),0,Playing->Count-1);
		int J=I+1<Playing->Count ? I+1 : Playing->Loop ? 0 : I;
		const float T=FMath::Clamp(F-I,0.f,1.f);
		const float* A=Frame(I);
		const float* B=Frame(J);
		const float W=Blend>.0001f ? Cubic(Age/Blend) : 1.f;
		for (int K=0; K<12; ++K) Sc[K]=FMath::Lerp(OldSc[K],FMath::Lerp(A[7+K],B[7+K],T),W);
		for (int K=0; K<Pose.Num(); ++K)
		{
			const int Offset=K==0 ? 0 : 19+(K-1)*7;
			FTransform X;
			X.Blend(Decode(A+Offset),Decode(B+Offset),T);
			if (W<1.f && Previous.IsValidIndex(K)) Pose[K].Blend(Previous[K],X,W);
			else Pose[K]=X;
		}
	}
};


UDinoRifleComponent::UDinoRifleComponent()
{
	PrimaryComponentTick.bCanEverTick=true;
	PrimaryComponentTick.TickGroup=TG_PrePhysics;
}

void UDinoRifleComponent::BeginPlay()
{
	Super::BeginPlay();
	const FDinoLaunchParams& Options=FDinoLaunchParams::Get();
	if (!Options.Shots.IsEmpty() || Options.Scene==EDinoScene::Timelapse || Options.Scene==EDinoScene::World ||
		Options.Scene==EDinoScene::Camp || (Options.Scene==EDinoScene::Showcase && !Options.bRifle && Options.Species!=EDinoSpecies::None))
	{
		SetComponentTickEnabled(false);
		return;
	}
	Anim=MakeShared<FDinoRifleAnim>();
	if (!Anim->Load(this))
	{
		UE_LOG(LogDino,Error,TEXT("Rifle: missing asset, assembly or clip data in RifleData"));
		Anim.Reset();
		SetVisibility(false,true);
		SetComponentTickEnabled(false);
		return;
	}
	// The picture of the scope is asked for now: in the uncooked game its shader is compiled on first use.
	if (UMaterialInterface* M=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Rifle/M_ScopeThrough.M_ScopeThrough")))
		ThroughMat=UMaterialInstanceDynamic::Create(M,this);
	StartClip(TEXT("idle"),EDinoRifleState::Carry,0.f);
	Pose(0.f);
}

void UDinoRifleComponent::EndPlay(const EEndPlayReason::Type Reason)
{
	if (Anim && Anim->Capture) Anim->Capture->TextureTarget=nullptr;
	Anim.Reset();
	Super::EndPlay(Reason);
}

void UDinoRifleComponent::SetTrigger(bool bDown)
{
	if (!Anim || Anim->bShow) return;
	if (bDown && !Anim->bTrigger && Anim->Block<.12f)
	{
		Anim->FireRequest=.23f;
		if (State==EDinoRifleState::ReloadStart || State==EDinoRifleState::ReloadRound) Anim->bStopLoad=true;
	}
	Anim->bTrigger=bDown;
}

void UDinoRifleComponent::RequestReload()
{
	if (Anim && !Anim->bShow && Carried>0 && Magazine<4 && State!=EDinoRifleState::ReloadRound && State!=EDinoRifleState::ReloadEnd)
	{
		Anim->bReload=true;
		Anim->bStopLoad=false;
		Anim->bInspect=false;
	}
}

void UDinoRifleComponent::RequestInspect()
{
	if (Anim && !Anim->bShow && !IsBusy()) { Anim->bInspect=true; Anim->bReload=false; }
}

void UDinoRifleComponent::Zoom(int32 Steps)
{
	if (!Anim || !Steps) return;
	const float Want=FMath::Clamp(Anim->ZoomTo+Steps*.75f,1.5f,6.f);
	if (FMath::Abs(Want-Anim->ZoomTo)>.1f) Sound(this,TEXT("scope_click"),.64f);
	Anim->ZoomTo=Want;
}

void UDinoRifleComponent::SetBodyMotion(const FVector& V,const FRotator& Rate,float Stance,float Exertion)
{
	if (!Anim) return;
	Anim->Move=(float)V.Size2D();
	Anim->BodyV=V;
	Anim->Turn=Rate;
	Anim->Stance=Stance;
	Anim->Exertion=Exertion;
}

namespace
{
	struct FTake { FName Clip; EDinoRifleState State; float Seconds; };
	const FTake Reel[]={
		{TEXT("idle"),EDinoRifleState::Carry,2.4f},{TEXT("walk"),EDinoRifleState::Carry,2.2f},
		{TEXT("raise"),EDinoRifleState::Raise,0},{TEXT("aim_hold"),EDinoRifleState::Aim,2.6f},{TEXT("fire"),EDinoRifleState::Fire,0},
		{TEXT("bolt_aim"),EDinoRifleState::BoltOpen,0},{TEXT("aim_hold"),EDinoRifleState::Aim,1.45f},{TEXT("lower"),EDinoRifleState::Lowered,0},
		{TEXT("fire_carry"),EDinoRifleState::Fire,0},{TEXT("bolt_carry"),EDinoRifleState::BoltOpen,0},
		{TEXT("reload_start"),EDinoRifleState::ReloadStart,0},{TEXT("reload_round"),EDinoRifleState::ReloadRound,0},
		{TEXT("reload_round"),EDinoRifleState::ReloadRound,0},{TEXT("reload_end"),EDinoRifleState::ReloadEnd,0},
		{TEXT("inspect"),EDinoRifleState::Inspect,0},{TEXT("scope_check"),EDinoRifleState::Inspect,0},
		{TEXT("run_in"),EDinoRifleState::Sprint,0},{TEXT("run"),EDinoRifleState::Sprint,2.25f},{TEXT("run_out"),EDinoRifleState::Sprint,0},
		{TEXT("dry_fire_carry"),EDinoRifleState::DryFire,0},{TEXT("raise"),EDinoRifleState::Raise,0},{TEXT("aim_hold"),EDinoRifleState::Aim,1.25f},
		{TEXT("dry_fire"),EDinoRifleState::DryFire,0},{TEXT("lower"),EDinoRifleState::Lowered,0}
	};
}

void UDinoRifleComponent::PlayShowcase()
{
	if (!Anim) return;
	// -Event=free: the showcase place with the rifle left to the player (or to -Keys).
	if (FDinoLaunchParams::Get().EventName.Equals(TEXT("free"),ESearchCase::IgnoreCase)) return;
	Anim->bShow=true;
	Anim->ShowIndex=-1;
	// -Event=reload_start and the like: the reel begins at that action.
	const FString& From=FDinoLaunchParams::Get().EventName;
	if (!From.IsEmpty())
		for (int32 I=0;I<UE_ARRAY_COUNT(Reel);++I)
			if (Reel[I].Clip.ToString().Equals(From,ESearchCase::IgnoreCase)) { Anim->ShowIndex=I-1; break; }
	AdvanceState();
}

void UDinoRifleComponent::StartClip(FName Clip, EDinoRifleState Next, float Blend)
{
	auto& A=*Anim;
	FClip* NewClip=A.Clips.Find(Clip);
	if (!NewClip)
	{
		UE_LOG(LogDino,Error,TEXT("Rifle clip '%s' missing"),*Clip.ToString());
		return;
	}
	A.Previous=A.Pose;
	FMemory::Memcpy(A.OldSc,A.Sc,sizeof(A.Sc));
	A.Name=Clip;
	A.Playing=NewClip;
	A.Age=A.Time=0.;
	A.PrevT=-1.f;
	A.Blend=Blend;
	State=Next;
	if (Next==EDinoRifleState::Raise || Next==EDinoRifleState::Lowered)
		Sound(this,Next==EDinoRifleState::Raise ? TEXT("rifle_raise") : TEXT("rifle_lower"));
	if (Next==EDinoRifleState::Inspect || Clip==TEXT("run_in")) Sound(this,TEXT("sling"),.6f);
	if (Next==EDinoRifleState::ReloadStart) { A.bReload=false; A.Insertions=0; }
	if (Next==EDinoRifleState::BoltOpen || Next==EDinoRifleState::ReloadEnd) A.bFeed=Magazine>0 && !bChamber;
	if (A.bShow || Next!=EDinoRifleState::Carry)
		UE_LOG(LogDino,Display,TEXT("Rifle %s, %d+%d, reserve %d"),*Clip.ToString(),Magazine,(int)bChamber,Carried);
}

void UDinoRifleComponent::FireNow(bool bScoped)
{
	auto& A=*Anim;
	A.FireRequest=0.f;
	if (!bChamber)
	{
		StartClip(bScoped?TEXT("dry_fire"):TEXT("dry_fire_carry"),EDinoRifleState::DryFire,.04f);
		return;
	}
	const FTransform Rig=A.Rig->GetComponentTransform();
	FVector Muzzle=Rig.TransformPosition(A.Muzzle);
	const FVector Bore=Rig.GetUnitAxis(EAxis::X);
	// The zero belongs to the bore, while natural sway belongs to the camera. The two move together.
	constexpr float Speed=820.f, Zero=150.f, K=.00094f;
	const float TimeToZero=(FMath::Exp(K*Zero)-1.f)/(K*Speed);
	const float Rise=(.0455f+4.905f*TimeToZero*TimeToZero)/Zero;
	FVector Direction=(Bore+Rig.GetUnitAxis(EAxis::Z)*Rise).GetSafeNormal();
	if (!bScoped)
	{
		const FVector Point=GetComponentLocation()+GetForwardVector()*4000.;
		Direction=(Point-Muzzle).GetSafeNormal();
	}
	const float Spread=bScoped ? .00034f+.00083f*FMath::Clamp(A.Move/330.f,0.f,1.f) : .016f+.012f*A.Exertion;
	Direction=A.Random.VRandCone(Direction,Spread);
	// A solid can lie between the player's eye and the first flight step.
	// Keep the start of the trajectory on the near side of the obstruction.
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const FVector Eye = GetComponentLocation();
	FVector Contact, Normal;
	EDinoSurface Surface;
	if (Map.IsLoaded() && Map.Raycast(Eye,Muzzle,Contact,Normal,Surface))
	{
		Direction = (Muzzle-Eye).GetSafeNormal();
		Muzzle = Contact - Direction*1.5;
	}
	if (FParse::Param(FCommandLine::Get(),TEXT("TraceShots")))
		UE_LOG(LogDino, Display, TEXT("Shot trace eye %s muzzle %s direction %s"), *Eye.ToString(), *Muzzle.ToString(), *Direction.ToString());
	if (UDinoBallisticsSubsystem* B=UDinoBallisticsSubsystem::Get(this))
	{
		const uint32 Id=B->Fire(Muzzle,Direction,Speed,18.5f,K);
		if (!Id) return;
		bChamber=false;
		A.bHadCase=true;
		A.bFeed=false;
		if (UDinoAudioSubsystem* Au=UDinoAudioSubsystem::Get(this)) Au->PlayShot(Muzzle,Direction);
		if (UDinoWorldFx* Fx=UDinoWorldFx::Get(this)) Fx->AddMuzzleSmoke(Muzzle,Direction);
		StartClip(bScoped?TEXT("fire"):TEXT("fire_carry"),EDinoRifleState::Fire,.015f);
		// No two shots shove alike.
		const float Side=A.Random.FRandRange(-1.f,1.f);
		A.Tilt.V+=FVector(26.f+10.f*A.Random.FRand(),9.f*Side,-22.f-14.f*Side);
		A.Place.V+=FVector(-16.f,3.f*Side,5.f);
		A.EyeSwing.V+=FVector(4.f+3.f*A.Random.FRand(),4.5f*Side,-9.f*(Side>=0.f ? 1.f : -1.f));
		OnShot.Broadcast(Muzzle,Direction,Id);
	}
}

void UDinoRifleComponent::AdvanceState()
{
	auto& A=*Anim;
	using E=EDinoRifleState;
	if (A.bShow)
	{
		A.ShowIndex=(A.ShowIndex+1)%UE_ARRAY_COUNT(Reel);
		const auto& Take=Reel[A.ShowIndex];
		A.Delay=Take.Seconds;
		if (Take.State==E::Fire) FireNow(Take.Clip==TEXT("fire"));
		else StartClip(Take.Clip,Take.State,Take.State==E::Carry ? .17f : .07f);
		return;
	}
	if (State==E::Fire)
	{
		// A calm hunter takes the rifle down to work the bolt, the case flies in full view, and he shoulders it again.
		// Who holds the breath stays behind the scope for a quick second shot.
		const bool bStay=A.Name==TEXT("fire") && bWantBreath;
		StartClip(bStay ? TEXT("bolt_aim") : TEXT("bolt_carry"),E::BoltOpen,A.Name==TEXT("fire") && !bStay ? .24f : .05f);
		return;
	}
	if (State==E::ReloadStart || State==E::ReloadRound)
	{
		if ((!A.bStopLoad || (!bChamber && Magazine==0)) && Magazine<4 && Carried>0) StartClip(TEXT("reload_round"),E::ReloadRound,.065f);
		else StartClip(TEXT("reload_end"),E::ReloadEnd,.07f);
		return;
	}
	if (A.Name==TEXT("run_in")) { StartClip(TEXT("run"),E::Sprint,.10f); return; }
	if (A.Name==TEXT("raise") || A.Name==TEXT("bolt_aim") || A.Name==TEXT("dry_fire"))
	{
		StartClip(TEXT("aim_hold"),E::Aim,.065f);
		return;
	}
	if (A.Name==TEXT("bolt_carry") && bWantAim && !bWantSprint && A.BlockWant<.05f) { StartClip(TEXT("raise"),E::Raise,.12f); return; }
	StartClip(A.Move>28.f?TEXT("walk"):TEXT("idle"),E::Carry,.14f);
}

void UDinoRifleComponent::Eject()
{
	auto& A=*Anim;
	FSpent& C=A.Cases.AddDefaulted_GetRef();
	C.Mesh=NewObject<UStaticMeshComponent>(GetOwner());
	Setup(C.Mesh,this);
	C.Mesh->SetStaticMesh(A.Brass->GetStaticMesh());
	C.Mesh->SetAbsolute(true,true,true);
	const FTransform X=A.Brass->GetComponentTransform();
	C.Pos=X.GetLocation();
	C.Q=X.GetRotation();
	C.Velocity=A.Rig->GetComponentTransform().TransformVector(FVector(-55.,210.,150.));
	C.Mesh->SetWorldTransform(X);
	C.Mesh->RegisterComponent();
	Sound(this,TEXT("case_eject"));
}

void UDinoRifleComponent::Marker(FName What)
{
	auto& A=*Anim;
	// The hands strike the rifle, the rifle answers through its weight.
	struct FKnock { const TCHAR* Name; FVector Place, Tilt, Eye; };
	static const FKnock Knocks[]={
		{TEXT("bolt_up"),FVector(0,-2.5,4),FVector(2,1.5,-13),FVector(.4,0,-1.3)},
		{TEXT("bolt_stop"),FVector(-15,1.5,-2),FVector(12,3,5),FVector(2.4,.5,.9)},
		{TEXT("bolt_forward"),FVector(13,0,-2.5),FVector(-10,-2,4),FVector(-2.,-.3,-.7)},
		{TEXT("bolt_down"),FVector(1,2,-8),FVector(-5,-2.5,16),FVector(-1.1,0,1.7)},
		{TEXT("round_touch"),FVector(1,-1,-2),FVector(-2,1,3),FVector::ZeroVector},
		{TEXT("click"),FVector(0,-1.5,-9),FVector(-8,1,8),FVector(-1.5,0,.5)},
		{TEXT("shoulder"),FVector(-9,0,2),FVector(4,0,-3),FVector(.8,0,-.8)},
		{TEXT("hand_back"),FVector(0,-3,-1.5),FVector(-1.5,-4,4),FVector::ZeroVector},
		{TEXT("pocket"),FVector(0,1,-3),FVector(-3,0,2),FVector::ZeroVector},
	};
	for (const FKnock& K:Knocks) if (What==K.Name)
	{
		const float F=A.Random.FRandRange(.8f,1.2f);
		A.Place.V+=K.Place*F; A.Tilt.V+=K.Tilt*F; A.EyeSwing.V+=K.Eye*F;
	}
	if (What==TEXT("case_out") && A.bHadCase) { Eject(); A.bHadCase=false; }
	else if (What==TEXT("round_in"))
	{
		if (State==EDinoRifleState::ReloadRound)
		{
			if (Magazine<4 && Carried>0) { ++Magazine; --Carried; ++A.Insertions; }
		}
		else if (A.bFeed && Magazine>0 && !bChamber) { --Magazine; bChamber=true; }
	}
	else if (What==TEXT("bolt_up") || What==TEXT("bolt_back") || What==TEXT("bolt_forward") || What==TEXT("bolt_down")) Sound(this,What);
	else if (What==TEXT("click")) Sound(this,State==EDinoRifleState::DryFire ? TEXT("dry_click") : TEXT("round_insert"));
	else if (What==TEXT("ring")) Sound(this,TEXT("scope_click"));
	else if (What==TEXT("cloth") || What==TEXT("pocket")) Sound(this,TEXT("cloth_move"),.6f);
	else if (What==TEXT("shoulder") || What==TEXT("hand_back")) Sound(this,TEXT("leather_creak"),.6f);
	if (What==TEXT("bolt_stop") && State==EDinoRifleState::BoltOpen) State=EDinoRifleState::BoltClose;
}


void UDinoRifleComponent::Pose(float Dt)
{
	auto& A=*Anim;
	A.Sample();
	const float* Sc=A.Sc;
	A.Rig->SetRelativeTransform(A.Pose[0]);
	for (auto& Arm:A.Arms)
	{
		for (auto& Pair:Arm.Pairs)
			if (Arm.Mesh->BoneSpaceTransforms.IsValidIndex(Pair.Bone)) Arm.Mesh->BoneSpaceTransforms[Pair.Bone]=A.Pose[Pair.Index];
		Arm.Mesh->MarkRefreshTransformDirty();
		Arm.Mesh->RefreshBoneTransforms();
	}
	const FVector Back(-10.f*Sc[1],0,0);
	const float Depths[]={0.f,1.29f,2.04f,2.78f,3.53f};
	const float Press=A.Name==TEXT("reload_round") ? Sc[4] : 0.f;
	const float Depth=FMath::Min(3.57f,Depths[Magazine]+.745f*Press);
	for (auto& Part:A.Parts)
	{
		const FName Id=Part.Name;
		FVector T=Part.Pivot;
		FQuat R=FQuat::Identity;
		FVector S=FVector::OneVector;
		if (Id==TEXT("bolt"))
		{
			T+=Back;
			R=FQuat(FVector::XAxisVector,FMath::DegreesToRadians(60.f*Sc[0]));
		}
		else if (Id==TEXT("shroud")) T+=Back;
		else if (Id==TEXT("cocking_piece")) T+=Back+FVector(.154,0,.094)*(1.f-Sc[3]);
		else if (Id==TEXT("safety"))
		{
			T+=Back;
			R=FQuat(FVector::YAxisVector,FMath::DegreesToRadians(40.f*Sc[5]));
		}
		else if (Id==TEXT("trigger")) R=FQuat(FVector::YAxisVector,FMath::DegreesToRadians(7.f*Sc[2]));
		else if (Id==TEXT("scope_mag_ring"))
			R=FQuat(FVector::XAxisVector,FMath::DegreesToRadians(160.f*((A.Magnification-1.5f)/4.5f+Sc[6])));
		else if (Id==TEXT("follower")) T.Z-=Depth;
		else if (Id==TEXT("magazine_spring")) S.Z=FMath::Max(.08f,(4.12f-Depth)/4.12f);
		else continue;
		Part.Mesh->SetRelativeTransform(FTransform(R,T,S));
	}
	const bool bPartsVisible=IsVisible() && !bHiddenInGame;
	const bool bMoving=Sc[7]>.5f && (A.bFeed || A.Name==TEXT("reload_round"));
	A.Round->SetVisibility(bPartsVisible && bMoving);
	A.Brass->SetVisibility(bPartsVisible && Sc[8]>.5f && A.bHadCase);
	A.Round->SetRelativeTransform(A.Pose[1]);
	A.Brass->SetRelativeTransform(A.Pose[2]);
	for (int I=0;I<4;++I)
	{
		const bool bLifting=I==0 && bMoving && A.bFeed && !bChamber && A.Name!=TEXT("reload_round");
		A.Mag[I]->SetVisibility(bPartsVisible && Sc[1]>.005f && I<Magazine && !bLifting);
		FVector Slot=A.InBox[I];
		Slot.Z-=.745f*Press;
		A.Mag[I]->SetRelativeLocation(Slot);
	}
	const float Progress=(float)(A.Time/A.Duration());
	if (A.Name==TEXT("raise")) A.Aim=Cubic(Progress);
	else if (A.Name==TEXT("lower")) A.Aim=1.f-Cubic(Progress);
	else
	{
		const bool bAtEye=A.Name==TEXT("aim_hold") || A.Name==TEXT("fire") || A.Name==TEXT("bolt_aim") || A.Name==TEXT("dry_fire");
		A.Aim=bAtEye ? 1.f : FMath::FInterpConstantTo(A.Aim,0.f,Dt,4.2f);
	}
	Weigh(Dt);
	// After a shot from the shoulder the head comes up behind the scope: the bolt, the hand and the flying case are seen over the action,
	// then the eye returns to the glass.
	A.Lift=A.Name==TEXT("bolt_aim") ? FMath::SmoothStep(.03f,.27f,float(A.Time))*(1.f-FMath::SmoothStep(1.05f,1.35f,float(A.Time))) : 0.f;
	const float Loose=1.f-A.Aim;
	// While the eye follows the hand, the rifle keeps about half of its place in the world instead of riding on the face.
	const bool bWork=A.Name==TEXT("reload_start") || A.Name==TEXT("reload_round") || A.Name==TEXT("reload_end");
	A.Gaze=FMath::FInterpTo(A.Gaze,bWork ? 1.f : 0.f,Dt,7.f);
	const FRotator Turned=FRotator(A.Tilt.X.X-.5f*A.Gaze*Sc[9],A.Tilt.X.Y-.5f*A.Gaze*Sc[10],A.Tilt.X.Z)*Loose+FRotator(-1.5f,2.f,-8.f)*A.Lift;
	const FVector Moved=A.Place.X*Loose+FVector(3.5f,-.8f,-6.6f)*A.Lift;
	// Turns go around the right hand, not around the eye: there lies the weight.
	const FVector Hand=A.Pose[0].GetLocation();
	const float In=A.Block*Loose;
	const FQuat Up=FRotator(61.f*In,-31.f*In,-13.f*In).Quaternion();
	const FQuat Q=Up*Turned.Quaternion();
	const FVector Pivot=FMath::Lerp(FVector(12.,Hand.Y*.6,Hand.Z),Hand,In);
	SetRelativeRotation(Q);
	SetRelativeLocation(A.Lift>.001f && In<.001f ? Moved : Moved+Pivot-Q.RotateVector(Pivot)+FVector(-15.f,-10.f,-9.f)*In);
	A.Magnification=FMath::FInterpTo(A.Magnification,A.ZoomTo,Dt,16.f);

	// Lens occlusion follows eye relief, including when the recoil and bolt take it off-axis.
	const FTransform InEye=A.Pose[0]*GetRelativeTransform();
	const FVector Rear=InEye.TransformPosition(FVector(2.85,0,10.15));
	const float Lateral=(float)FMath::Sqrt(Rear.Y*Rear.Y+Rear.Z*Rear.Z);
	const float Alignment=1.f-Cubic((Lateral-.32f)/2.75f);
	ViewOut.AimAlpha=A.Aim;
	ViewOut.ScopeAlpha=Alignment*Cubic((A.Aim-.57f)/.35f);
	ViewOut.FovDeg=75.f-25.f*A.Aim+13.f*A.Lift;
	ViewOut.LensDistance=(float)InEye.TransformPosition(FVector(FMath::Lerp(2.85f,LensCloseX,ViewOut.ScopeAlpha),0,10.15)).X;
	ViewOut.Magnification=A.Magnification;
	A.BreathReturn=FMath::Max(0.f,A.BreathReturn-Dt);
	const bool bHold=bWantBreath && A.Aim>.8f && A.BreathReturn<=0.f && Breath>0.f;
	if (bHold)
	{
		Breath=FMath::Max(0.f,Breath-Dt*(.16f+.15f*A.Exertion));
		if (Breath<=0.f) A.BreathReturn=3.5f;
	}
	else Breath=FMath::Min(1.f,Breath+Dt*.21f);
	A.Stability=FMath::FInterpTo(A.Stability,bHold?1.f:0.f,Dt,5.f);
	const float Swing=(1.f-.87f*A.Stability)*(1.f-.58f*A.Stance)*(1.f+1.35f*A.Exertion)*A.Aim;
	const float T=(float)A.Clock;
	ViewOut.CameraKick=FRotator(Sc[9]+Swing*(.086f*FMath::Sin(T*2.07f)+.024f*FMath::Sin(T*4.31f)),
		Sc[10]+Swing*(.076f*FMath::Sin(T*1.67f)+.020f*FMath::Sin(T*3.23f)),Sc[11])+FRotator(A.EyeSwing.X.X,A.EyeSwing.X.Y,A.EyeSwing.X.Z);
}

void UDinoRifleComponent::Weigh(float Dt)
{
	auto& A=*Anim;
	if (Dt<=0.f) return;
	const float Slow=1.f-.55f*A.Stance;
	// Starts, stops and steps push the rifle back into the arms; a landing drives it down.
	const FVector Acc=((A.BodyV-A.BodyWas)/Dt).GetClampedToMaxSize(1500.);
	A.BodyWas=A.BodyV;
	const double Z=GetAttachParent() ? GetAttachParent()->GetComponentLocation().Z : GetComponentLocation().Z;
	double Az=0.;
	if (A.bEyeZ && FMath::Abs(Z-A.EyeZ)<60.)
	{
		const double Vz=FMath::Lerp(A.EyeVz,(Z-A.EyeZ)/Dt,FMath::Min(1.,Dt*25.));
		Az=FMath::Clamp((Vz-A.EyeVz)/Dt,-1400.,1400.);
		A.EyeVz=Vz;
	}
	else A.EyeVz=0.;
	A.EyeZ=Z;
	A.bEyeZ=true;
	A.Place.V+=FVector(-Acc.X*.018,-Acc.Y*.018,-Az*.028)*Dt*10.*Slow;
	A.Tilt.V+=FVector(-Az*.030+Acc.X*.012,0.,Acc.Y*.020)*Dt*10.*Slow;
	// Turning: the muzzle stays behind, then swings past.
	const float Yaw=FMath::Clamp(A.Turn.Yaw,-420.,420.), Pitch=FMath::Clamp(A.Turn.Pitch,-300.,300.);
	const float T=(float)A.Clock, Life=.6f+1.3f*A.Exertion;
	const auto Wander=[T](float F,float P) { return .6f*FMath::Sin(T*F+P)+.4f*FMath::Sin(T*F*1.73f+P*2.1f+1.f); };
	const float Side=FMath::Clamp(A.BodyV.Y/330.,-1.,1.), Ahead=FMath::Clamp(A.BodyV.X/330.,-1.,1.);
	A.Tilt.Step(FVector(-Pitch*.020f+.30f*Life*Wander(1.31f,.4f)-.9f*Ahead,-Yaw*.021f+.26f*Life*Wander(.93f,2.2f),Yaw*.017f+2.2f*Side+.34f*Life*Wander(.71f,4.f)),9.5f,.48f,Dt);
	A.Place.Step(FVector(-.5f*Ahead,-Yaw*.0045f-.7f*Side+.09f*Life*Wander(.83f,1.f),Pitch*.0045f-.45f*FMath::Abs(Ahead)+.10f*Life*Wander(1.07f,3.f)),12.5f,.50f,Dt);
	A.EyeSwing.Step(FVector::ZeroVector,13.f,.42f,Dt);
	A.Tilt.X=A.Tilt.X.BoundToBox(FVector(-9.,-9.,-10.),FVector(9.,9.,10.));
	A.Place.X=A.Place.X.BoundToBox(FVector(-5.),FVector(5.));

	// A trunk, a rock or a bank before the muzzle. Bushes and grass are not in this data: the barrel goes through them.
	float Want=0.f;
	const FDinoWorldMap& Map=FDinoWorldMap::Get();
	if (const USceneComponent* Eye=GetAttachParent(); Eye && Map.IsLoaded())
	{
		const FTransform E=Eye->GetComponentTransform();
		const FVector Tip=A.Pose[0].TransformPosition(FVector(A.Muzzle.X,0,A.Muzzle.Z));
		const FVector From(0,FMath::Min(8.,A.Pose[0].GetLocation().Y*.5),-6.);
		const FVector Dir=(Tip-From).GetSafeNormal();
		const double Reach=FVector::Dist(Tip,From);
		double Free=Reach+40.;
		for (int32 I=0;I<4;++I)
		{
			const FVector O(0,I==1 ? 9. : I==2 ? -9. : 0.,I==3 ? 14. : 0.);
			FVector Hit,Normal;
			EDinoSurface Surface;
			const FVector Start=E.TransformPosition(From+O*.4), End=E.TransformPosition(From+O+Dir*(Reach+40.));
			if (Map.Raycast(Start,End,Hit,Normal,Surface)) Free=FMath::Min(Free,FVector::Dist(Start,Hit));
		}
		Want=float(FMath::Clamp((Reach+38.-Free)/88.,0.,1.));
	}
	// A hand's breadth of nearness must not make the rifle flutter.
	if (FMath::Abs(Want-A.BlockWant)>.045f || Want<=0.f || Want>=1.f) A.BlockWant=Want;
	const int32 N=FMath::Clamp(FMath::CeilToInt(Dt*120.f),1,30);
	const float H=Dt/N, Om=A.BlockWant>A.Block ? 11.f : 6.5f;
	for (int32 I=0;I<N;++I)
	{
		A.BlockV+=((A.BlockWant-A.Block)*Om*Om-2.f*.92f*Om*A.BlockV)*H;
		A.Block+=A.BlockV*H;
	}
	A.Block=FMath::Clamp(A.Block,0.f,1.04f);
}

bool UDinoRifleComponent::IsBlocked() const { return Anim && Anim->Block>.12f; }

namespace RifleMotion
{
	/** Asks the graphics card for the capture once and, frames later, takes its mean luminance the way the exposure meter of the view does (without the darkest and brightest tenth). */
	void AskMeter(const TSharedRef<FMeter,ESPMode::ThreadSafe>& M, UTextureRenderTarget2D* T)
	{
		FTextureRenderTargetResource* R=T ? T->GameThread_GetRenderTargetResource() : nullptr;
		if (!R) return;
		ENQUEUE_RENDER_COMMAND(DinoScopeMeter)([M,R](FRHICommandListImmediate& Cmd)
		{
			FRHITexture* Tex=R->GetRenderTargetTexture();
			if (!Tex) return;
			M->Back=MakeUnique<FRHIGPUTextureReadback>(TEXT("DinoScopeMeter"));
			Cmd.Transition(FRHITransitionInfo(Tex,ERHIAccess::Unknown,ERHIAccess::CopySrc));
			M->Back->EnqueueCopy(Cmd,Tex);
			Cmd.Transition(FRHITransitionInfo(Tex,ERHIAccess::CopySrc,ERHIAccess::SRVMask));
		});
	}
	void PollMeter(const TSharedRef<FMeter,ESPMode::ThreadSafe>& M, FIntPoint Size)
	{
		ENQUEUE_RENDER_COMMAND(DinoScopeMeterPoll)([M,Size](FRHICommandListImmediate&)
		{
			if (!M->Back || !M->Back->IsReady()) return;
			int32 Pitch=0;
			if (const FFloat16Color* Px=static_cast<const FFloat16Color*>(M->Back->Lock(Pitch)))
			{
				TArray<float> L;
				L.Reserve(Size.X*Size.Y/36+8);
				for (int32 Y=3;Y<Size.Y;Y+=6) for (int32 X=3;X<Size.X;X+=6)
				{
					const FFloat16Color& C=Px[Y*Pitch+X];
					const float V=.2126f*C.R.GetFloat()+.7152f*C.G.GetFloat()+.0722f*C.B.GetFloat();
					if (FMath::IsFinite(V)) L.Add(FMath::Max(V,0.f));
				}
				L.Sort();
				double Sum=0.; int32 N=0;
				for (int32 I=L.Num()/10;I<L.Num()*9/10;++I) { Sum+=L[I]; ++N; }
				M->Luminance.store(N ? float(Sum/N) : 0.f);
			}
			M->Back->Unlock();
			M->Back.Reset();
		});
	}
}

void UDinoRifleComponent::UpdateOptic()
{
	auto& A=*Anim;
	const float Alpha=IsVisible() && !bHiddenInGame ? ViewOut.ScopeAlpha : 0.f;
	A.Lens->SetScalarParameterValue(TEXT("ScopeOn"),Alpha);
	// With the eye behind the scope the round picture fills the eyepiece up to its thin rim and nearly the height of the frame (Style/10):
	// the glass comes back to the edge of the housing and covers the dark cone in front of it.
	if (A.LensPart)
	{
		const float Grow=FMath::Lerp(1.f,LensCloseScale,Alpha);
		A.LensPart->SetRelativeScale3D(FVector(1,Grow,Grow));
		A.LensPart->SetRelativeLocation(FVector(FMath::Lerp(2.85f,LensCloseX,Alpha),0,10.15));
	}
	if (!GetWorld()) return;
	const APlayerController* PC=GetWorld()->GetFirstPlayerController();
	const bool bEye=PC && PC->GetViewTarget()==GetOwner() && !A.bShow && CVarThrough.GetValueOnGameThread()>0 && !FParse::Param(FCommandLine::Get(),TEXT("ScopeRaw"));
	// The exposure of the player's view: what lies around the scope keeps the brightness it had before the eye went to the glass.
	if (const ULocalPlayer* Me=PC ? PC->GetLocalPlayer() : nullptr)
	{
		const TArray<FSceneViewStateReference>& Views=Me->*Reach(FPlayerViews());
		const FSceneViewStateInterface* V=Views.Num() ? const_cast<FSceneViewStateReference&>(Views[0]).GetReference() : nullptr;
		if (const float E=V ? V->GetLastEyeAdaptationExposure() : 0.f; E>0.f)
		{
			A.EyeNow=E;
			if (!A.bThrough && A.LeaveFrames>40)
			{
				A.EyeFree=E;
				if (const float L=V->GetLastAverageSceneLuminance(); L>0.f) A.LumFree=L;
			}
		}
	}
	if (!A.bThrough && A.Around && A.Around->TextureTarget && A.AroundFrames>0)
	{
		if (!A.Meter) A.Meter=MakeShared<FMeter,ESPMode::ThreadSafe>();
		if (A.AroundFrames==3) { A.Meter=MakeShared<FMeter,ESPMode::ThreadSafe>(); AskMeter(A.Meter.ToSharedRef(),A.Around->TextureTarget); }
		else if (A.AroundFrames>3 && A.Meter->Luminance.load()<0.f) PollMeter(A.Meter.ToSharedRef(),FIntPoint(A.Around->TextureTarget->SizeX,A.Around->TextureTarget->SizeY));
		if (const float L=A.Meter->Luminance.load(); L>1.e-6f && A.LumFree>0.f) A.Shade=FMath::Clamp(A.LumFree/L,.02f,3.f);
	}
	bool bReady=ThroughMat!=nullptr && (A.AroundFrames>16 || (A.Meter && A.Meter->Luminance.load()>=0.f));
#if WITH_EDITOR
	if (bReady) if (const UMaterialInterface* M=ThroughMat->Parent) bReady=!M->IsCompiling();
#endif
	const bool bLog=FParse::Param(FCommandLine::Get(),TEXT("EyeLog"));
	if (bLog && ++A.LogFrames%12==0)
		UE_LOG(LogDino,Display,TEXT("Eye: free %.5f now %.5f through %d mean %.4f shade %.3f sky EV %.2f"),A.EyeFree,A.EyeNow,(int)A.bThrough,A.LumFree,A.Shade,ADinoSky::Get(this) ? ADinoSky::Get(this)->ExposureEV() : 0.f);
	const bool bWas=A.bThrough;
	// Recoil moves the glass before the eye, the picture stays; only lowering the rifle or lifting the head ends it.
	A.bThrough=bEye && A.Lift<.02f && (bWas ? A.Aim>.93f : Alpha>.985f && A.AroundFrames>=5 && bReady);
	++A.ThroughFrames;
	++A.LeaveFrames;
	if (A.bThrough!=bWas)
	{
		A.ThroughFrames=0;
		if (!A.bThrough) A.LeaveFrames=0;
		// The magnified main view must not see the rifle and the gloves, they are in front of the eye.
		TArray<USceneComponent*> Own;
		GetChildrenComponents(true,Own);
		for (USceneComponent* C:Own) if (auto* P=Cast<UPrimitiveComponent>(C)) P->SetOwnerNoSee(A.bThrough);
	}
	if (bEye && (Alpha>.30f || A.LeaveFrames<14))
	{
		if (!A.Around)
		{
			A.Around=NewObject<USceneCaptureComponent2D>(GetOwner());
			A.Around->SetupAttachment(this);
			A.Around->bCaptureEveryFrame=false;
			A.Around->bCaptureOnMovement=false;
			A.Around->bAlwaysPersistRenderingState=true;
			A.Around->CaptureSource=ESceneCaptureSource::SCS_SceneColorHDR;
			A.Around->ShowFlags.SetMotionBlur(false);
			A.Around->ShowFlags.SetDepthOfField(false);
			A.Around->ShowFlags.SetLensFlares(false);
			A.Around->ShowFlags.SetBloom(false);
			A.Around->HiddenActors.Add(GetOwner());
			UTextureRenderTarget2D* T=NewObject<UTextureRenderTarget2D>(A.Around);
			T->ClearColor=FLinearColor::Black;
			T->bAutoGenerateMips=true;
			T->InitCustomFormat(640,360,PF_FloatRGBA,true);
			T->UpdateResourceImmediate(true);
			A.Around->TextureTarget=T;
			A.Around->RegisterComponent();
			if (ThroughMat) ThroughMat->SetTextureParameterValue(TEXT("Around"),T);
		}
		A.Around->FOVAngle=ViewOut.FovDeg;
		A.Around->bCameraCutThisFrame=A.AroundFrames==0;
		++A.AroundFrames;
		if (ThroughMat) A.Around->CaptureSceneDeferred(); else A.AroundFrames=0;
	}
	else A.AroundFrames=0;
	// The capture of the glass bridges the first moments, then the main view carries the picture alone.
	if (Alpha<=.001f || (A.bThrough && A.ThroughFrames>20)) { A.bGlassVisible=false; return; }
	if (!A.Capture)
	{
		A.Capture=NewObject<USceneCaptureComponent2D>(GetOwner());
		A.Capture->SetupAttachment(A.Rig);
		A.Capture->SetRelativeLocation(A.Glass);
		A.Capture->bCaptureEveryFrame=false;
		A.Capture->bCaptureOnMovement=false;
		A.Capture->bAlwaysPersistRenderingState=true;
		// Filter the magnified image before compositing it on the moving glass.
		// Keep it scene-linear. Only the player's view should expose or tone-map it.
		// Behind the glass the capture only bridges the way of the rifle to the eye: plain linear light, no second film curve.
		const bool bRaw=CVarThrough.GetValueOnGameThread()>0 || FParse::Param(FCommandLine::Get(),TEXT("ScopeRaw"));
		A.Capture->CaptureSource=bRaw ? ESceneCaptureSource::SCS_SceneColorHDR : ESceneCaptureSource::SCS_FinalColorHDR;
		A.Capture->ShowFlags.SetEyeAdaptation(!bRaw);
		A.Capture->ShowFlags.SetLocalExposure(false);
		A.Capture->ShowFlags.SetColorGrading(false);
		A.Capture->ShowFlags.SetVignette(false);
		A.Capture->ShowFlags.SetTemporalAA(!bRaw);
		A.Capture->ShowFlags.SetAntiAliasing(!bRaw);
		auto& PP=A.Capture->PostProcessSettings;
		PP.bOverride_AutoExposureMethod=true;
		PP.AutoExposureMethod=AEM_Manual;
		PP.bOverride_AutoExposureApplyPhysicalCameraExposure=true;
		PP.AutoExposureApplyPhysicalCameraExposure=false;
		PP.bOverride_AutoExposureBias=true;
		PP.AutoExposureBias=0.f;
		PP.bOverride_SceneFringeIntensity=true;
		PP.SceneFringeIntensity=0.f;
		A.Capture->PostProcessBlendWeight=1.f;
		A.Capture->HiddenActors.Add(GetOwner());
		A.Capture->ShowFlags.SetMotionBlur(false);
		A.Capture->ShowFlags.SetDepthOfField(false);
		A.Capture->ShowFlags.SetLensFlares(false);
		A.Capture->ShowFlags.SetBloom(false);
		int32 N=FDinoLaunchParams::Get().IsRecording() ? 1536 : 1024;
		FParse::Value(FCommandLine::Get(),TEXT("-ScopeSize="),N);
		N=FMath::Clamp(N,512,1664);
		UE_LOG(LogDino,Display,TEXT("Optics: %d x %d, linear HDR, temporal %d"),N,N,!bRaw);
		A.Picture=NewObject<UTextureRenderTarget2D>(A.Capture);
		A.Picture->ClearColor=FLinearColor::Black;
		A.Picture->InitCustomFormat(N,N,PF_FloatRGBA,true);
		A.Picture->UpdateResourceImmediate(true);
		A.Capture->TextureTarget=A.Picture;
		A.Capture->RegisterComponent();
		A.Lens->SetTextureParameterValue(TEXT("ScopePicture"),A.Picture);
		A.Lens->SetScalarParameterValue(TEXT("ScopeGain"),1.f);
	}
	// True magnification: the angle of the glass at the eye divided by the power.
	A.Capture->FOVAngle=FMath::RadiansToDegrees(2.f*FMath::Atan(FMath::Lerp(.1735f,1.735f*LensCloseScale/8.98f,Alpha)/A.Magnification));
	if (A.Capture->CaptureSource == ESceneCaptureSource::SCS_FinalColorHDR)
	{
		// UE's linear HDR output still passes through a finite colour LUT.
		// Bring daylight into range before the lookup, then restore scene units.
		const ADinoSky* Sky=ADinoSky::Get(this);
		const float EV=Sky ? Sky->ExposureEV() : 0.f;
		A.Capture->PostProcessSettings.AutoExposureBias=-EV;
		A.Lens->SetScalarParameterValue(TEXT("ScopeGain"),FMath::Exp2(EV));
	}
	else A.Lens->SetScalarParameterValue(TEXT("ScopeGain"),A.Shade);
	A.Capture->bCameraCutThisFrame=!A.bGlassVisible;
	A.bGlassVisible=true;
	A.Capture->CaptureSceneDeferred();
}


void UDinoRifleComponent::ThroughScope(FMinimalViewInfo& Out)
{
	if (!Anim || !Anim->LensPart || !Anim->Rig || !ThroughMat) return;
	auto& A=*Anim;
	if (A.bThrough!=A.bViewThrough)
	{
		A.bViewThrough=A.bThrough;
		if (const APlayerController* PC=GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager) PC->PlayerCameraManager->SetGameCameraCutThisFrame();
	}
	const float Leave=A.bThrough ? 1.f : 1.f-FMath::Clamp((A.LeaveFrames-3)/10.f,0.f,1.f);
	if (Leave<=0.f) return;
	float Aspect=16.f/9.f;
	if (GEngine && GEngine->GameViewport)
	{
		FVector2D Size;
		GEngine->GameViewport->GetViewportSize(Size);
		if (Size.X>1. && Size.Y>1.) Aspect=float(Size.X/Size.Y);
	}
	// The place of the glass in the unmagnified view: recoil and breath move it a little.
	const FTransform Eye(Out.Rotation,Out.Location);
	const FVector L=Eye.InverseTransformPosition(A.LensPart->GetComponentLocation());
	if (L.X<1.) return;
	const float TanH=FMath::Tan(FMath::DegreesToRadians(Out.FOV*.5f)), TanV=TanH/Aspect;
	const float R=1.735f*LensCloseScale/float(L.X)/TanV*.5f;
	const FVector2D C(.5+.5*(L.Y/L.X)/TanH,.5-.5*(L.Z/L.X)/TanV);
	float Old=0.f;
	if (A.bThrough)
	{
		// The crossing of the hairs looks exactly along the scope, wherever the glass stands in the picture.
		const float Zoom=TanH/A.Magnification;
		const FVector D=FVector(1.,(C.X-.5)*2.*Zoom,(.5-C.Y)*2.*Zoom/Aspect).GetSafeNormal();
		const FQuat Axis=FRotationMatrix::MakeFromXZ(A.Rig->GetForwardVector(),Eye.GetUnitAxis(EAxis::Z)).ToQuat();
		Out.Rotation=(Axis*FQuat::FindBetweenNormals(FVector::ForwardVector,D).Inverse()).Rotator();
		Out.Location=A.Rig->GetComponentTransform().TransformPosition(A.Glass);
		Out.FOV=FMath::RadiansToDegrees(2.f*FMath::Atan(Zoom));
		Out.DesiredFOV=Out.FOV;
		Old=1.f-FMath::SmoothStep(8.f,18.f,float(A.ThroughFrames));
		FPostProcessSettings& PP=Out.PostProcessSettings;
		PP.bOverride_DepthOfFieldFocalDistance=PP.bOverride_DepthOfFieldFstop=false;
		// A wide exit pupil gathers light: an animal in the shade of the trees is easier to make out than with the bare eye.
		PP.bOverride_AutoExposureBias=1;
		PP.AutoExposureBias=.35f;
		// The eye does not jump when it goes to the glass: it starts from what it was used to and opens or closes from there.
		if (A.EyeFree>0.f)
		{
			const float Used=PP.AutoExposureBias-FMath::Log2(1.2f*A.EyeFree), Free=FMath::Min(2.4f,.02f+A.ThroughFrames*.025f);
			PP.bOverride_AutoExposureMinBrightness=PP.bOverride_AutoExposureMaxBrightness=1;
			// The meter sees the soft surroundings too, and those are held against its own result: left alone it would climb without end.
			PP.AutoExposureMinBrightness=Used-FMath::Min(Free,.65f);
			PP.AutoExposureMaxBrightness=Used+Free;
		}
	}
	float Gain=1.f;
	if (A.Capture && A.Capture->CaptureSource==ESceneCaptureSource::SCS_FinalColorHDR)
		if (const ADinoSky* Sky=ADinoSky::Get(this)) Gain=FMath::Exp2(Sky->ExposureEV());
	if (A.Picture) ThroughMat->SetTextureParameterValue(TEXT("Picture"),A.Picture);
	ThroughMat->SetVectorParameterValue(TEXT("Lens"),FLinearColor(C.X,C.Y,R,Aspect));
	ThroughMat->SetVectorParameterValue(TEXT("Mix"),FLinearColor(Leave,Old,Gain*A.Shade,A.bThrough ? 1.f : 0.f));
	// Eye beside the axis: the dark edge of the exit pupil slides into the picture.
	// Back in the open the picture has its usual exposure at once; the readback of the measured value is a few frames late.
	const float Around=!A.bThrough ? 1.f : A.EyeFree>0.f && A.EyeNow>0.f && A.ThroughFrames>5 ? FMath::Lerp(.9f,.72f,FMath::Min(1.f,A.ThroughFrames/30.f))*FMath::Clamp(A.EyeFree/A.EyeNow,.08f,1.25f) : 1.f;
	ThroughMat->SetVectorParameterValue(TEXT("Eye"),FLinearColor(float(L.Y),float(-L.Z),Around*A.Shade,0.f));
	Out.PostProcessSettings.AddBlendable(ThroughMat,1.f);
	Out.PostProcessBlendWeight=1.f;
}

void UDinoRifleComponent::TickComponent(float DeltaTime,ELevelTick TickType,FActorComponentTickFunction* Fn)
{
	Super::TickComponent(DeltaTime,TickType,Fn);
	if (!Anim || !Anim->Playing || DeltaTime<=0.f) return;
	using E=EDinoRifleState;
	auto& A=*Anim;
	const float Dt=FMath::Min(DeltaTime,.25f);
	A.Clock+=Dt;
	if (!A.bShow && A.Playing->Loop)
	{
		if (State==E::Sprint)
		{
			if (!bWantSprint) StartClip(TEXT("run_out"),E::Sprint);
		}
		else if (State==E::Aim)
		{
			if (A.FireRequest>0.f && !bWantSprint) FireNow(true);
			else if (!bWantAim || A.BlockWant>.10f || bWantSprint || A.bReload || A.bInspect) StartClip(TEXT("lower"),E::Lowered,.055f);
		}
		else if (State==E::Carry)
		{
			if (bWantSprint) StartClip(TEXT("run_in"),E::Sprint);
			else if (A.bReload)
			{
				A.bReload=false;
				if (Carried>0 && Magazine<4) StartClip(TEXT("reload_start"),E::ReloadStart);
			}
			else if (A.bInspect)
			{
				A.bInspect=false;
				StartClip(TEXT("inspect"),E::Inspect);
			}
			else if (bWantAim && A.Block<.05f && A.BlockWant<.05f) StartClip(TEXT("raise"),E::Raise,.055f);
			else if (A.FireRequest>0.f && A.Block<.12f) FireNow(false);
			else if (A.Move>32.f && A.Name==TEXT("idle")) StartClip(TEXT("walk"),E::Carry,.26f);
			else if (A.Move<20.f && A.Name==TEXT("walk")) StartClip(TEXT("idle"),E::Carry,.32f);
		}
	}
	A.FireRequest=FMath::Max(0.f,A.FireRequest-Dt);
	A.Age+=Dt;
	const float Rate=A.bShow ? 1.f : A.Name==TEXT("walk") ? FMath::Clamp(A.Move/167.f,.55f,1.56f) :
		A.Name==TEXT("run") ? FMath::Clamp(A.Move/515.f,.15f,1.4f) : 1.f;
	A.Time+=Dt*Rate;
	const double Length=A.Duration();
	if (A.Playing->Loop && A.Time>=Length)
	{
		A.Time=FMath::Fmod(A.Time,Length);
		A.PrevT=-1.f;
	}
	else A.Time=FMath::Min(A.Time,Length);
	Pose(Dt);
	for (const auto& Ev:A.Playing->Markers)
		if (Ev.Time>A.PrevT && Ev.Time<=float(A.Time)+.00001f) Marker(Ev.Name);
	A.PrevT=float(A.Time)+.00001f;
	if (!A.bHadCase) A.Brass->SetVisibility(false);
	UpdateOptic();
	if ((A.Playing->Loop && A.bShow && A.Age>=A.Delay) || (!A.Playing->Loop && A.Time>=Length))
		AdvanceState();

	for (int32 I=A.Cases.Num()-1;I>=0;--I)
	{
		auto& C=A.Cases[I];
		C.Age+=Dt;
		if (C.Age>6.f)
		{
			C.Mesh->DestroyComponent();
			A.Cases.RemoveAtSwap(I);
			continue;
		}
		if (C.bRest) continue;
		C.Pos+=C.Velocity*Dt-FVector(0,0,490.f*Dt*Dt);
		C.Velocity.Z-=980.f*Dt;
		C.Q=FRotator(260.f*Dt,-900.f*Dt,700.f*Dt).Quaternion()*C.Q;
		const auto& Map=FDinoWorldMap::Get();
		const double Floor=Map.Height(C.Pos.X,C.Pos.Y)+.7;
		if (C.Pos.Z<Floor && C.Velocity.Z<0.)
		{
			C.Pos.Z=Floor;
			const EDinoSurface M=Map.Surface(C.Pos.X,C.Pos.Y);
			const bool bHard=M==EDinoSurface::Rock || M==EDinoSurface::Gravel || M==EDinoSurface::Ice;
			if (C.Velocity.Z<-230.) Sound(this,bHard?TEXT("case_stone"):TEXT("case_soil"),.75f);
			C.Velocity*=bHard ? .33 : .14;
			C.Velocity.Z*=-1.;
			if (C.Velocity.Z<41.)
			{
				C.bRest=true;
				C.Q=FRotator(0.,C.Q.Rotator().Yaw,0.).Quaternion();
			}
		}
		C.Mesh->SetWorldLocationAndRotation(C.Pos,C.Q);
	}
}

