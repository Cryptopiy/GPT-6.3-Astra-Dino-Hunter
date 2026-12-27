#include "FP/FieldRifle.h"
#include "DinoHunterModule.h"
#include "Hunter/HunterPawn.h"
#include "Hunter/HunterMoves.h"
#include "Fx/DinoFx.h"
#include "Nature/NatureSubsystem.h"
#include "Fx/DinoFxSprites.h"
#include "Animation/AnimNodeBase.h"
#include "BonePose.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

void FFieldPoseProxy::PreUpdate(UAnimInstance* Instance, float Dt)
{
    FAnimInstanceProxy::PreUpdate(Instance, Dt);
    Local = CastChecked<UFieldPoseInstance>(Instance)->Local;
}

bool FFieldPoseProxy::Evaluate(FPoseContext& Output)
{
    Output.Pose.ResetToRefPose();
    const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
    for (const FCompactPoseBoneIndex I : Output.Pose.ForEachBoneIndex())
    {
        const int32 M = Bones.MakeMeshPoseIndex(I).GetInt();
        if (Local.IsValidIndex(M)) Output.Pose[I] = Local[M];
    }
    return true;
}

namespace field
{
using Phase = EHunterRiflePhase;
using JObj = TSharedPtr<FJsonObject>;
constexpr int NumJoints = 23;
constexpr int NumMorphs = 5;

struct FHand
{
    FVector Shoulder = FVector::ZeroVector;
    FQuat Q[NumJoints];
    float Shape[NumMorphs] = {};
    // A view rotation changes the direction of both sleeves. Preserve the measured
    // forearm, upper-arm lengths and the complete wrist frame in rifle space.
    // The projected shoulder is below the picture even when the stock turns over.
    void FitSleeve(const FTransform& View, bool bLeft, float Blend)
    {
        if (Blend<.0001f) return;
        const FQuat Camera=View.GetRotation();
        const FQuat Upper=Camera*Q[0], Lower=Upper*Q[1];
        const FQuat Hand=Lower*Q[3];
        const FVector U=Upper.GetAxisX(), L=Lower.GetAxisX();
        const FVector Wrist=View.TransformPosition(Shoulder)+U*29.2+L*26.8;
        const FVector Aim=bLeft
            ? FVector(.31*Wrist.X,-20.,FMath::Min(-56.,-.68*Wrist.X-20.))
            : FVector(8.,34.,-46.);
        const FVector Guide=(Wrist-Aim).GetSafeNormal(UE_DOUBLE_SMALL_NUMBER,L);
        const FVector NewL=FMath::Lerp(L, Guide, (bLeft?.75:.6)*Blend).GetSafeNormal(UE_DOUBLE_SMALL_NUMBER,L);
        const FVector Elbow=Wrist-NewL*26.8;
        const FVector Target(-5.,bLeft?-19.:17.,bLeft?FMath::Min(-18., -1.4*Elbow.X-2.):FMath::Min(-30., -.55*Elbow.X-6.));
        const FVector Up=(Elbow-Target).GetSafeNormal(UE_DOUBLE_SMALL_NUMBER,U);
        const FQuat Fore=(FQuat::FindBetweenNormals(L,NewL)*Lower).GetNormalized();
        const FQuat Arm=FQuat::Slerp(Upper,(FQuat::FindBetweenNormals(U,Up)*Upper).GetNormalized(),Blend).GetNormalized();
        Shoulder=View.InverseTransformPosition(Elbow-Arm.GetAxisX()*29.2);
        Q[0]=(Camera.Inverse()*Arm).GetNormalized();
        Q[1]=(Arm.Inverse()*Fore).GetNormalized();
        Q[3]=(Fore.Inverse()*Hand).GetNormalized();
    }
    void Blend(const FHand& B, float T)
    {
        Shoulder = FMath::Lerp(Shoulder, B.Shoulder, T);
        for (int i = 0; i < NumJoints; ++i) Q[i] = FQuat::Slerp(Q[i], B.Q[i], T).GetNormalized();
        for (int i = 0; i < NumMorphs; ++i) Shape[i] = FMath::Lerp(Shape[i], B.Shape[i], T);
    }
};
struct FTrack
{
    TArray<FHand> Keys;
    FHand Sample(float T) const
    {
        const float Frame = FMath::Clamp(T, 0.f, 1.f) * (Keys.Num() - 1);
        const int I = FMath::FloorToInt(Frame);
        FHand Out = Keys[I];
        if (I + 1 < Keys.Num()) Out.Blend(Keys[I + 1], Frame - I);
        return Out;
    }
};
struct FBinding
{
    int32 Index[NumJoints];
    FName Morphs[NumMorphs];
    bool Init(const JObj& Data, USkeletalMeshComponent* Model, const FString& Suffix)
    {
        const auto& Bones = Data->GetArrayField(TEXT("bones"));
        const auto& Shapes = Data->GetArrayField(TEXT("morphs"));
        if (Bones.Num() != NumJoints || Shapes.Num() != NumMorphs) return false;
        for (int i=0; i<NumJoints; ++i)
        {
            const FName Bone(*(Bones[i]->AsString() + Suffix));
            Index[i] = Model->GetBoneIndex(Bone);
            if (Index[i] == INDEX_NONE) { UE_LOG(LogDino, Error, TEXT("[FP] missing joint %s"), *Bone.ToString()); return false; }
        }
        for (int i=0; i<NumMorphs; ++i) Morphs[i] = FName(*(Shapes[i]->AsString() + Suffix));
        return true;
    }
    void Write(const FHand& Pose, UFieldPoseInstance& Anim, USkeletalMeshComponent& Model) const
    {
        Anim.Local[Index[0]].SetTranslation(Pose.Shoulder);
        for (int i=0; i<NumJoints; ++i) Anim.Local[Index[i]].SetRotation(Pose.Q[i]);
        for (int i=0; i<NumMorphs; ++i) Model.SetMorphTarget(Morphs[i], Pose.Shape[i]);
    }
};
static float Ease(float From, float To, float A) { return FMath::SmoothStep(From, To, A); }
static void Display(USceneComponent* M, bool bVisible)
{
    if (M && M->IsVisible() != bVisible) M->SetVisibility(bVisible);
}
}

struct FFieldRig
{
    field::FBinding Left, Right;
    TMap<FName, field::FTrack> Tracks;
    TMap<FName, TArray<FTransform>> Brass;
    FTransform RoundAt(FName Name, float Time) const
    {
        const auto& K = Brass.FindChecked(Name);
        const float Frame = FMath::Clamp(Time, 0.f, 1.f) * (K.Num() - 1);
        const int32 I = FMath::FloorToInt(Frame);
        if (!K.IsValidIndex(I+1)) return K[I];
        FTransform Out;
        Out.Blend(K[I], K[I+1], Frame-I);
        return Out;
    }
    int32 Shroud, Bolt, Pin, Trigger, Follower;
    FVector SpentPosition, Velocity;
    int32 Shots = 0;
    FQuat SpinStart;
    float Flight = -1.f, PreviousTime = 0.f, Transition = 0.f, Length = .14f;
    field::Phase Previous = field::Phase::Ready;
    field::FHand Last, Source;
    bool bPose = false;
    float Fill = -1.f, LightCheck = 0.f;
    bool Read(USkeletalMeshComponent* Model, USkeletalMeshComponent* Gun)
    {
        const FString File = FPaths::ProjectContentDir() / TEXT("Data/fp/performance.json");
        field::JObj Data; FString Text;
        if (!FFileHelper::LoadFileToString(Text,*File) ||
            !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Data) || !Data.IsValid()) return false;
        if (!Left.Init(Data,Model,TEXT("_l")) || !Right.Init(Data,Model,TEXT("_r"))) return false;
        const field::JObj& All = Data->GetObjectField(TEXT("clips"));
        int32 Total = 0;
        for (const TCHAR* Name : {TEXT("support"), TEXT("grip"), TEXT("release"), TEXT("turn"), TEXT("slide"),
             TEXT("reach"), TEXT("caught"), TEXT("press"), TEXT("return")})
        {
            field::FTrack& Track = Tracks.Add(FName(Name));
            for (const auto& K : All->GetArrayField(Name))
            {
                const auto& V = K->AsArray();
                if (V.Num() != 3+4*field::NumJoints+field::NumMorphs) return false;
                field::FHand& P = Track.Keys.AddDefaulted_GetRef();
                P.Shoulder = FVector(V[0]->AsNumber(),V[1]->AsNumber(),V[2]->AsNumber());
                int32 j=3;
                for (auto& Q : P.Q)
                {
                    Q = FQuat(V[j]->AsNumber(),V[j+1]->AsNumber(),V[j+2]->AsNumber(),V[j+3]->AsNumber()).GetNormalized();
                    j+=4;
                }
                for (float& M : P.Shape) M = float(V[j++]->AsNumber());
                ++Total;
            }
            if (!Track.Keys.Num()) return false;
        }
        const field::JObj* Loose = nullptr;
        if (!Data->TryGetObjectField(TEXT("loose"),Loose) || !Loose) return false;
        for (const TCHAR* Name : {TEXT("reach"), TEXT("caught"), TEXT("press")})
        {
            auto& Seq = Brass.Add(FName(Name));
            for (const auto& K : (*Loose)->GetArrayField(Name))
            {
                const auto& V = K->AsArray();
                if (V.Num()!=7) return false;
                const FVector Loc(V[0]->AsNumber(),V[1]->AsNumber(),V[2]->AsNumber());
                const FQuat Q(V[3]->AsNumber(),V[4]->AsNumber(),V[5]->AsNumber(),V[6]->AsNumber());
                Seq.Emplace(Q.GetNormalized(),Loc);
            }
            if (Seq.Num()<2) return false;
        }
        Shroud = Gun->GetBoneIndex(TEXT("shroud")); Bolt = Gun->GetBoneIndex(TEXT("bolt"));
        Pin = Gun->GetBoneIndex(TEXT("firing_pin")); Trigger = Gun->GetBoneIndex(TEXT("trigger"));
        Follower = Gun->GetBoneIndex(TEXT("follower"));
        if (Shroud<0 || Bolt<0 || Pin<0 || Trigger<0 || Follower<0) return false;
        UE_LOG(LogDino, Display, TEXT("[FP] rig ready, %d arm bones, %d rifle bones, %d keys"),
            Model->GetNumBones(), Gun->GetNumBones(), Total);
        return true;
    }
    field::FHand Get(FName Key, float T) const { return Tracks.FindChecked(Key).Sample(T); }
};

bool UFieldRifle::Equip(ADinoHunterPawn* Pawn, UActorComponent* After)
{
    if (!Pawn || !Pawn->RifleRoot || !GetWorld() || !GetWorld()->Scene) return false;
    auto* Weapon = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Rifle/SK_Rifle.SK_Rifle"));
    auto* Gloves = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Rifle/SK_Arms.SK_Arms"));
    auto* Shell = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Rifle/SM_Case.SM_Case"));
    auto* Round = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Rifle/SM_Cartridge.SM_Cartridge"));
    if (!Weapon || !Gloves || !Shell || !Round)
    {
        UE_LOG(LogDino, Error, TEXT("[FP] failed to load rifle kit"));
        return false;
    }
    auto Init = [&](UMeshComponent* M)
    {
        M->SetupAttachment(Pawn->RifleRoot);
        M->SetMobility(EComponentMobility::Movable);
        M->SetCanEverAffectNavigation(false);
        M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        M->SetGenerateOverlapEvents(false);
        M->SetVisibility(false);
        M->SetCastShadow(true);
        M->SetReceivesDecals(false);
    };
    auto Skin = [&](USkeletalMesh* Asset, FName Name)
    {
        USkeletalMeshComponent* M = NewObject<USkeletalMeshComponent>(Pawn,Name);
        Init(M);
        M->SetSkeletalMesh(Asset);
        // Keep the detail of the wood and glove seams when raising the rifle
        // close to the camera or returning from the magnified view.
        if (!FParse::Param(FCommandLine::Get(),TEXT("FPStream")))
            M->SetTextureForceResidentFlag(true);
        M->SetAnimInstanceClass(UFieldPoseInstance::StaticClass());
        M->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
        M->bEnableUpdateRateOptimizations = false;
        M->PrimaryComponentTick.TickGroup = TG_PostPhysics;
        M->RegisterComponent();
        M->AddTickPrerequisiteComponent(After);
        if (UFieldPoseInstance* A = Cast<UFieldPoseInstance>(M->GetAnimInstance()))
            A->Local = Asset->GetRefSkeleton().GetRefBonePose();
        return M;
    };
    Rifle = Skin(Weapon,TEXT("FieldWeapon"));
    Arms = Skin(Gloves,TEXT("FieldHands"));
    TSharedPtr<FFieldRig> R = MakeShared<FFieldRig>();
    if (!R->Read(Arms,Rifle) || !Rifle->GetAnimInstance() || !Arms->GetAnimInstance())
    {
        UE_LOG(LogDino, Error, TEXT("[FP] could not bind animation to the imported skeletons"));
        return false;
    }
    auto Brass = [&](UStaticMesh* Asset)
    {
        auto* M = NewObject<UStaticMeshComponent>(Pawn);
        Init(M);
        M->SetStaticMesh(Asset);
        M->RegisterComponent();
        return M;
    };
    for (int i=0; i<4; ++i) Rounds.Add(Brass(Round));
    Empty = Brass(Shell);
    Loose = Brass(Round);
    Spent = Brass(Shell);
    Spent->SetAbsolute(true,true,true);
    const int EyeSlot = Rifle->GetMaterialIndex(TEXT("M_Rifle_LensEye"));
    if (EyeSlot != INDEX_NONE) Ocular = Rifle->CreateDynamicMaterialInstance(EyeSlot);
    else UE_LOG(LogDino, Warning, TEXT("[FP] no eyepiece material slot"));
    Rig = MoveTemp(R);
    return true;
}

float UFieldRifle::SkyFillAt(const USceneComponent& At)
{
    const UNatureSubsystem* N = UNatureSubsystem::Get(&At);
    return FMath::Lerp(.40f,.13f,FMath::Clamp(N ? N->GetCanopy(At.GetComponentLocation()) : 0.f,0.f,1.f));
}
void UFieldRifle::SkyFill(UMeshComponent& Mesh, float Amount)
{
    if (Amount>=0.f) Mesh.SetScalarParameterValueOnMaterials(TEXT("Fill"),Amount);
}

bool UFieldRifle::PoseArm(USkeletalMeshComponent& Arms, const TArray<double>& Key, const TCHAR* Suffix)
{
    using namespace field;
    JObj Data; FString Text; UFieldPoseInstance* Anim = Cast<UFieldPoseInstance>(Arms.GetAnimInstance());
    if (!Anim || Key.Num()!=3+4*NumJoints+NumMorphs || !FFileHelper::LoadFileToString(Text,*(FPaths::ProjectContentDir()/TEXT("Data/fp/performance.json")))
        || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Data) || !Data.IsValid()) return false;
    FBinding Bind; if (!Bind.Init(Data,&Arms,Suffix)) return false;
    FHand H; H.Shoulder=FVector(Key[0],Key[1],Key[2]); int32 j=3;
    for (FQuat& Q : H.Q) { Q=FQuat(Key[j],Key[j+1],Key[j+2],Key[j+3]).GetNormalized(); j+=4; }
    for (float& M : H.Shape) M=float(Key[j++]);
    Bind.Write(H,*Anim,Arms);
    return true;
}

void UFieldRifle::Eject()
{
    if (!Rig || !Rifle) return;
    const FTransform& World = Rifle->GetComponentTransform();
    Rig->SpentPosition = World.TransformPosition(FVector(13.9,1.35,4.92));
    Rig->Velocity = World.TransformVectorNoScale(FVector(-34,138,176)) + GetOwner()->GetVelocity();
    Rig->SpinStart = World.GetRotation();
    Rig->Flight = 0.f;
    // powder smoke curls out of the open action and hangs behind the case for a moment
    const ADinoHunterPawn* Shooter = Cast<ADinoHunterPawn>(GetOwner()); const float Thin = Shooter && Shooter->Rifle().bScoped ? .15f : 1.f;
    if (UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(GetOwner())) for (int32 i=0; i<6; ++i)
    {
        const bool bCase = i>=4;
        FDinoSprite S; S.Sheet=EDinoSheet::Puff; S.Variant=uint8((i+Rig->Shots)%4); S.Delay=bCase ? .03f*(i-3) : .07f*i;
        S.P=bCase ? Rig->SpentPosition+Rig->Velocity*S.Delay : World.TransformPosition(FVector(15.5-1.6*i,.9,5.6));
        S.V=FVector3f(GetOwner()->GetVelocity()+World.TransformVectorNoScale(bCase ? FVector(-6,26,34) : FVector(-4,9,15+3*i)));
        S.Size0=bCase ? 1.6f : 2.2f; S.Size1=bCase ? 7.f : 12.f+2.f*i; S.GrowPow=.7f; S.Life=bCase ? .55f : 1.1f+.22f*i; S.Alpha=(bCase ? .07f : .11f)*Thin; S.Tint=FLinearColor(.62f,.64f,.67f);
        S.Drag=1.4f; S.Lift=14.f; S.WindK=.25f; S.Turb=5.f; S.FadeIn=.12f; S.FadeOut=.2f; S.Rot=1.7f*i; S.RotV=.5f; S.Soft=2.f; S.Seed=FMath::Frac(.37f*(i+7*Rig->Shots)); Fx->Sprite(S);
    }
    ++Rig->Shots;
}

void UFieldRifle::Follow(float Dt, const FRifleAnimState& S, bool bShow, UTextureRenderTarget2D* Target, float Zoom)
{
    using namespace field;
    if (!Rig) return;
    FFieldRig& R = *Rig;
    if (!bLensSet)
    {   // The picture round the scope is captured twice a second: its eye must take the wanted exposure at once, else it is white at night and black after a bright place.
        bLensSet = true;
        GetOwner()->ForEachComponent<USceneCaptureComponent2D>(false,[](USceneCaptureComponent2D* C)
        {
            FPostProcessSettings& Look = C->PostProcessSettings;
            Look.bOverride_AutoExposureSpeedUp = Look.bOverride_AutoExposureSpeedDown = true;
            Look.AutoExposureSpeedUp = Look.AutoExposureSpeedDown = 500.f;
        });
    }
    Display(Arms,bShow);
    Display(Rifle,bShow);
    if (bShow && (R.LightCheck-=Dt)<=0.f)
    {
        R.LightCheck=.2f;
        SkyFill(*Arms,R.Fill); SkyFill(*Rifle,R.Fill);
        R.Fill=FMath::Lerp(R.Fill,SkyFillAt(*Arms),R.Fill<0.f ? 1.f : .3f);
    }
    const Phase P = S.Phase;
    const float T = S.PhaseTime;
    float Lift = S.BoltAngle, Travel = S.BoltTravel;
    float InspectKnob = 0.f;
    if (P==Phase::Inspect) FHunterMoves::InspectHand(T,InspectKnob,Lift,Travel);
    if (UFieldPoseInstance* Gun = Cast<UFieldPoseInstance>(Rifle->GetAnimInstance()))
    {
        const auto& Bind = Rifle->GetSkeletalMeshAsset()->GetRefSkeleton().GetRefBonePose();
        auto Slide = [&](int32 I, FVector Delta){ Gun->Local[I].SetTranslation(Bind[I].GetTranslation()+Delta); };
        Slide(R.Shroud,FVector(-10.8f*Travel,0,0));
        Slide(R.Pin,FVector(S.bCocked ? 0.f : .70f*(1.f-Lift),0,0));
        Slide(R.Follower,FVector(0,0,-.98f*S.Magazine));
        Gun->Local[R.Bolt].SetRotation(FQuat(FVector::ForwardVector,FMath::DegreesToRadians(66.f*Lift)));
        Gun->Local[R.Trigger].SetRotation(FQuat(FVector::RightVector,FMath::DegreesToRadians(6.5f*S.Trigger)));
    }
    if (UFieldPoseInstance* Hands = Cast<UFieldPoseInstance>(Arms->GetAnimInstance()))
    {
        auto Grip = [&](){ return R.Get(TEXT("grip"), FMath::Max(S.AimBlend,S.Trigger)); };
        auto Turn = [&](){ return Travel>0.f ? R.Get(TEXT("slide"),Travel) : R.Get(TEXT("turn"),Lift); };
        auto Choose = [&]() -> FHand
        {
            switch(P)
            {
            case Phase::BoltUp: return T < .5f ? R.Get(TEXT("release"),T*2.f) : Turn();
            case Phase::BoltBack:
            case Phase::BoltOpen:
            case Phase::BoltForward: return Turn();
            case Phase::BoltDown: return T <= .48f ? Turn() : R.Get(TEXT("release"),(1.f-T)/.52f);
            case Phase::LoadReach: return R.Get(S.bCaughtFromChamber ? TEXT("caught") : TEXT("reach"),T);
            case Phase::LoadPress: return R.Get(TEXT("press"),T);
            case Phase::LoadReturn: return R.Get(TEXT("return"),T);
            case Phase::Inspect: return Lift>0.f ? Turn() : R.Get(TEXT("release"),InspectKnob);
            default: return Grip();
            }
        };
        FHand Hand = Choose();
        // An early return from the belt or a sudden interruption can start from
        // any point in the previous curve. Preserve the current hand as the source.
        if (R.bPose && R.Previous!=P)
        {
            const bool bInterrupt = (R.Previous==Phase::LoadReach && P!=Phase::LoadPress)
                || (R.Previous==Phase::Inspect && R.PreviousTime<.90f)
                || (P==Phase::BoltUp && S.Trigger>.1f);
            // the next cartridge: from the lips of the magazine down to the belt
            const bool bNext = R.Previous==Phase::LoadPress && P==Phase::LoadReach;
            if (bInterrupt || bNext) { R.Source = R.Last; R.Length = R.Transition = bNext ? .34f*S.PhaseLength : .16f; }
        }
        if (R.Transition>0.f)
        {
            R.Transition=FMath::Max(0.f,R.Transition-Dt);
            Hand.Blend(R.Source,Ease(0.f,R.Length,R.Transition));
        }
        R.bPose=true; R.Previous=P; R.PreviousTime=T; R.Last=Hand;
        FHand Left = R.Get(TEXT("support"),0);
        const float Show=FMath::Max(FMath::Max(S.WorkBlend,S.InspectBlend),FMath::Max(S.SprintBlend,S.LowerBlend));
        Left.FitSleeve(S.RifleInView,true,1.f);
        // with the hand on the grip the elbow stays wide of the stock
        const float OnGrip = P==Phase::BoltUp ? FMath::Max(0.f,1.f-2.f*T) : P==Phase::BoltDown ? FMath::Max(0.f,(T-.48f)/.52f)
            : P==Phase::Inspect ? 1.f-InspectKnob : P>=Phase::BoltBack && P<=Phase::LoadReturn ? 0.f : 1.f;
        Hand.FitSleeve(S.RifleInView,false,Show*(1.f-.5f*OnGrip));
        R.Left.Write(Left,*Hands,*Arms);
        R.Right.Write(Hand,*Hands,*Arms);
    }
    if (Ocular)
    {
        if (Target) Ocular->SetTextureParameterValue(TEXT("Sight"),Target);
        Ocular->SetScalarParameterValue(TEXT("Pupil"),Target ? Ease(.55f,.995f,S.AimBlend) : 0.f);
        Ocular->SetScalarParameterValue(TEXT("Zoom"),Zoom);
        Ocular->SetVectorParameterValue(TEXT("EyeOffset"),FLinearColor(S.EyeOffset.X,S.EyeOffset.Y,0));
    }


    // The magazine stack and the round against the bolt face are independent.
    // Origin of each brass mesh is the centre of its base, not its midpoint.
    for (int i=0; i<3; ++i)
    {
        const float Drop = P==Phase::LoadPress && T<.7f ? Ease(.38f,.7f,T) : 0.f;
        const float LiftStack = S.bFeeding ? 1.f-Ease(.3f,.62f,T) : 0.f;
        Rounds[i]->SetRelativeLocation(FVector(14.38f,(i%2 ? -.33f : .33f),3.55f-.98f*(i+Drop+LiftStack)));
        Display(Rounds[i],bShow && i<S.Magazine);
    }
    const bool bFeed = S.bFeeding && P==Phase::BoltForward;
    const bool bPort = S.bExtracting || (P==Phase::Inspect && Travel>0);
    const bool bLive = S.Chamber==EHunterChamber::Live;
    const FVector Face(24.68f-10.8f*Travel,0,4.5f);
    FVector Live = Face;
    if (bFeed)
        Live = FMath::Lerp(FVector(14.38f,.33f,3.55f), FVector(24.68f,0,4.5f), Ease(.3f,1.f,T));
    else if (!bPort && bLive) Live = FVector(24.68f,0,4.5f);
    Rounds[3]->SetRelativeLocation(Live);
    Empty->SetRelativeLocation(Face);
    Display(Rounds[3],bShow && bLive);
    Display(Empty,bShow && S.Chamber==EHunterChamber::Case);
    Display(Loose,bShow && S.bCartridgeInHand && (P!=Phase::LoadReach || S.bCaughtFromChamber || T>.39f));
    if (S.bCartridgeInHand)
    {
        FTransform X(FQuat::Identity,Face);
        if (P==Phase::LoadReach)
            X = R.RoundAt(S.bCaughtFromChamber ? TEXT("caught") : TEXT("reach"), T);
        else if (P==Phase::LoadPress)
            X = R.RoundAt(TEXT("press"), T);
        Loose->SetRelativeTransform(X);
    }
    if (R.Flight>=0.f)
    {
        R.Flight+=Dt;
        const FVector Acceleration(0,0,-980.f);
        R.SpentPosition+=R.Velocity*Dt+Acceleration*(.5f*Dt*Dt);
        R.Velocity+=Acceleration*Dt;
        const FQuat Spin(FVector(.32,-.86,.46).GetSafeNormal(),R.Flight*21.f);
        Spent->SetWorldLocationAndRotation(R.SpentPosition,R.SpinStart*Spin);
        if (R.Flight>.78f) R.Flight=-1.f;
    }
    Display(Spent,R.Flight>=0.f);
}

