#include "FP/FieldStill.h"
#include "FP/FieldRifle.h"
#include "Camp/DinoCamp.h"
#include "Hunter/HunterPawn.h"
#include "Capture/DinoCameraDirector.h"
#include "Capture/DinoSceneParams.h"
#include "Game/DinoPlaces.h"
#include "DinoHunterModule.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace still
{
using JObj = TSharedPtr<FJsonObject>;
static bool Read(const FString& File, JObj& Out)
{
    FString Text;
    return FFileHelper::LoadFileToString(Text,*File) && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Out) && Out.IsValid();
}
static TArray<double> Numbers(const FJsonObject& J, const TCHAR* Key)
{
    TArray<double> V; const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
    if (J.TryGetArrayField(Key,A)) for (const auto& X : *A) V.Add(X->AsNumber());
    return V;
}
static FVector Vec(const FJsonObject& J, const TCHAR* Key, FVector Default=FVector::ZeroVector)
{
    const TArray<double> V = Numbers(J,Key);
    return V.Num()>2 ? FVector(V[0],V[1],V[2]) : Default;
}
/** "quat" [x,y,z,w] or "rot" [pitch, yaw, roll] */
static FQuat Turn(const FJsonObject& J)
{
    const TArray<double> Q = Numbers(J,TEXT("quat"));
    if (Q.Num()==4) return FQuat(Q[0],Q[1],Q[2],Q[3]).GetNormalized();
    const FVector R = Vec(J,TEXT("rot"));
    return FRotator(R.X,R.Y,R.Z).Quaternion();
}
static double Num(const FJsonObject& J, const TCHAR* Key, double Default) { double V=Default; J.TryGetNumberField(Key,V); return V; }
}

AFieldStill::AFieldStill()
{
    RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
    RootComponent->SetMobility(EComponentMobility::Movable);
}

/** {"mesh": path or "rifle" or "hand", "pos" cm, "rot" or "quat", "scale" number or [x,y,z], "material": path or "materials": {slot: path}, "ghost": casts only its shadow, "shadow": false} in the frame of the table top */
void AFieldStill::Prop(const FJsonObject& P)
{
    using namespace still;
    FString Mesh; P.TryGetStringField(TEXT("mesh"),Mesh);
    FTransform X(Turn(P),Vec(P,TEXT("pos")));
    const TArray<double> S = Numbers(P,TEXT("scale"));
    X.SetScale3D(S.Num()>2 ? FVector(S[0],S[1],S[2]) : FVector(Num(P,TEXT("scale"),1)));
    UMeshComponent* C = nullptr;
    if (Mesh==TEXT("rifle") || Mesh==TEXT("hand"))
    {
        const bool bHand = Mesh==TEXT("hand");
        USkeletalMesh* Asset = LoadObject<USkeletalMesh>(nullptr,bHand ? TEXT("/Game/Rifle/SK_Arms.SK_Arms") : TEXT("/Game/Rifle/SK_Rifle.SK_Rifle"));
        if (!Asset) { UE_LOG(LogDino,Error,TEXT("[Still] no mesh for %s"),*Mesh); return; }
        USkeletalMeshComponent* M = NewObject<USkeletalMeshComponent>(this);
        M->SetSkeletalMesh(Asset); M->SetTextureForceResidentFlag(true);
        M->SetAnimInstanceClass(UFieldPoseInstance::StaticClass());
        M->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
        C = M;
    }
    else
    {
        if (!Mesh.Contains(TEXT("."))) Mesh += TEXT(".")+FPaths::GetBaseFilename(Mesh);
        UStaticMesh* Asset = LoadObject<UStaticMesh>(nullptr,*Mesh);
        if (!Asset) { UE_LOG(LogDino,Error,TEXT("[Still] no mesh %s"),*Mesh); return; }
        UStaticMeshComponent* M = NewObject<UStaticMeshComponent>(this);
        M->SetStaticMesh(Asset); M->bForceMipStreaming = true; M->SetTextureForceResidentFlag(true); C = M;
    }
    C->SetMobility(EComponentMobility::Movable);
    C->SetupAttachment(RootComponent); C->SetRelativeTransform(X);
    C->SetCollisionEnabled(ECollisionEnabled::NoCollision); C->SetReceivesDecals(false);
    FString Material;
    if (P.TryGetStringField(TEXT("material"),Material))
        if (UMaterialInterface* I = LoadObject<UMaterialInterface>(nullptr,*Material)) for (int32 i=0; i<C->GetNumMaterials(); ++i) C->SetMaterial(i,I);
    const JObj* Slots = nullptr;
    if (P.TryGetObjectField(TEXT("materials"),Slots)) for (const auto& Pair : (*Slots)->Values)
        if (UMaterialInterface* I = LoadObject<UMaterialInterface>(nullptr,*Pair.Value->AsString())) C->SetMaterialByName(FName(FString(*Pair.Key)),I);
    bool b = false;
    if (P.TryGetBoolField(TEXT("ghost"),b) && b) { C->SetHiddenInGame(true); C->bCastHiddenShadow = true; C->bAffectDynamicIndirectLighting = false; C->bAffectDistanceFieldLighting = false; }
    if (P.TryGetBoolField(TEXT("shadow"),b)) C->SetCastShadow(b);
    C->RegisterComponent();
    if (Mesh==TEXT("rifle") || Mesh==TEXT("hand") || Mesh.Contains(TEXT("/Rifle/"))) UFieldRifle::SkyFill(*C,UFieldRifle::SkyFillAt(*C));
    if (USkeletalMeshComponent* M = Cast<USkeletalMeshComponent>(C))
    {
        if (UFieldPoseInstance* A = Cast<UFieldPoseInstance>(M->GetAnimInstance())) A->Local = M->GetSkeletalMeshAsset()->GetRefSkeleton().GetRefBonePose();
        if (Mesh==TEXT("hand"))
        {   // the arm of Scripts/fp/still_hand.py; the other one is not there
            JObj Pose; TArray<double> Key;
            if (Read(FPaths::ProjectContentDir()/TEXT("Data/fp/still.json"),Pose)) Key = Numbers(*Pose,TEXT("right"));
            if (!UFieldRifle::PoseArm(*M,Key,TEXT("_r"))) UE_LOG(LogDino,Error,TEXT("[Still] the hand has no pose"));
            M->HideBoneByName(TEXT("upperarm_l"),PBO_None);
        }
    }
}

void AFieldStill::Lay(const FJsonObject& Def)
{
    const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
    if (Def.TryGetArrayField(TEXT("props"),A)) for (const auto& P : *A) if (const auto& O = P->AsObject()) Prop(*O);
}

bool UFieldStills::ShouldCreateSubsystem(UObject* Outer) const
{
    const UWorld* W = Cast<UWorld>(Outer);
    return W && W->IsGameWorld() && Super::ShouldCreateSubsystem(Outer);
}

/** "still": {"at": [x, y] m, "yaw": view direction of the frame, "top": height of the table top above the ground there, m, "tilt": [far side up, right side down] deg,
 *  "camera": {"pos" cm, "quat" | "rot", "fov", "fstop", "focus": [x,y,z], "move": [x,y,z] cm in "seconds"}, "props": [...]} ; "base": name of another set whose still is taken first */
bool UFieldStills::Stage(const FString& Name)
{
    using namespace still;
    FString File;
    if (!FParse::Value(FCommandLine::Get(),TEXT("-SetFile="),File) || File.IsEmpty()) File = FPaths::ProjectContentDir()/TEXT("Data/sets.json");
    JObj All; const JObj* Set = nullptr; const JObj* Own = nullptr;
    if (!Read(File,All) || !All->TryGetObjectField(Name,Set) || !(*Set)->TryGetObjectField(TEXT("still"),Own)) return false;
    JObj J = MakeShared<FJsonObject>(); FString Base;
    if ((*Own)->TryGetStringField(TEXT("base"),Base)) { const JObj* B = nullptr; const JObj* S = nullptr; if (All->TryGetObjectField(Base,B) && (*B)->TryGetObjectField(TEXT("still"),S)) J->Values.Append((*S)->Values); }
    J->Values.Append((*Own)->Values);
    if (Still) { if (Still->Focus) Still->Focus->Destroy(); Still->Destroy(); }
    const TArray<double> At = Numbers(*J,TEXT("at")), Tilt = Numbers(*J,TEXT("tilt"));
    const FVector2D P(At.Num()>1 ? At[0]*100. : 0., At.Num()>1 ? At[1]*100. : 0.);
    const FTransform Frame(FRotator(Tilt.Num() ? Tilt[0] : 0.,Num(*J,TEXT("yaw"),0),Tilt.Num()>1 ? Tilt[1] : 0.),
        FVector(P.X,P.Y,FDinoPlaces::GroundZ(this,P)+100.*Num(*J,TEXT("top"),.765)));
    FActorSpawnParameters Sp; Sp.ObjectFlags |= RF_Transient; Sp.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
    Still = GetWorld()->SpawnActor<AFieldStill>(AFieldStill::StaticClass(),Frame,Sp);
    if (!Still) return false;
    Still->SetActorTransform(Frame); Still->Lay(*J);
    const TArray<TSharedPtr<FJsonValue>>* More = nullptr;
    if ((*Own)->TryGetArrayField(TEXT("more"),More)) { FJsonObject X; X.SetArrayField(TEXT("props"),*More); Still->Lay(X); }
    const JObj* Cam = nullptr; UDinoCameraDirector* D = UDinoCameraDirector::Get(this);
    if (D && J->TryGetObjectField(TEXT("camera"),Cam))
    {
        const FJsonObject& K = **Cam; const FVector Eye = Vec(K,TEXT("pos")), Move = Vec(K,TEXT("move"));
        const FRotator R = (Frame.GetRotation()*Turn(K)).Rotator();
        auto Key = [&](double T, const FVector& L)
        {
            const FVector W = Frame.TransformPosition(L); JObj O = MakeShared<FJsonObject>();
            auto Arr = [](FVector V) { TArray<TSharedPtr<FJsonValue>> Q; for (int32 i=0; i<3; ++i) Q.Add(MakeShared<FJsonValueNumber>(V[i])); return Q; };
            O->SetNumberField(TEXT("t"),T); O->SetArrayField(TEXT("pos"),Arr(W)); O->SetArrayField(TEXT("rot"),Arr(FVector(R.Pitch,R.Yaw,R.Roll))); O->SetNumberField(TEXT("fov"),Num(K,TEXT("fov"),50));
            return MakeShared<FJsonValueObject>(O);
        };
        TArray<TSharedPtr<FJsonValue>> Keys; Keys.Add(Key(0,Eye));
        if (!Move.IsNearlyZero()) Keys.Add(Key(Num(K,TEXT("seconds"),8),Eye+Move));
        JObj Path = MakeShared<FJsonObject>(); Path->SetArrayField(TEXT("keys"),Keys);
        Path->SetNumberField(TEXT("handheld"),Num(K,TEXT("handheld"),.12)); Path->SetNumberField(TEXT("fstop"),Num(K,TEXT("fstop"),5.6));
        FActorSpawnParameters Fs; Fs.ObjectFlags |= RF_Transient;
        if (AActor* F = GetWorld()->SpawnActor<AActor>(Fs))
        {   // what the lens is set to
            USceneComponent* Root = NewObject<USceneComponent>(F); F->SetRootComponent(Root); Root->RegisterComponent();
            F->SetActorLocation(Frame.TransformPosition(Vec(K,TEXT("focus")))); Still->Focus = F; D->SetSubject(F);
        }
        FString Why; if (!D->ReadPath(Path,Why)) UE_LOG(LogDino,Error,TEXT("[Still] camera: %s"),*Why);
        if (!FDinoSceneParams::Get().Has(TEXT("Camera"))) D->SetMode(EDinoCamera::Free);
    }
    UE_LOG(LogDino,Display,TEXT("[Still] %s at %.1f %.1f, top %.0f cm"),*Name,P.X/100,P.Y/100,Frame.GetLocation().Z);
    return true;
}

void UFieldStills::Camp(float Dt)
{
    if ((CampCheck-=Dt)>0.f) return;
    CampCheck=.25f;
    const APlayerController* C = GetWorld()->GetFirstPlayerController(); const ADinoHunterPawn* P = C ? Cast<ADinoHunterPawn>(C->GetPawn()) : nullptr;
    if (!OnTable)
    {
        const ADinoCamp* Site = ADinoCamp::Find(GetWorld(),false); UStaticMeshComponent* Table = nullptr;
        if (Site) Site->ForEachComponent<UStaticMeshComponent>(false,[&](UStaticMeshComponent* M) { if (M->GetStaticMesh() && M->GetStaticMesh()->GetName()==TEXT("SM_Table")) Table=M; });
        if (!Table) return;
        FActorSpawnParameters Sp; Sp.ObjectFlags |= RF_Transient;
        OnTable = GetWorld()->SpawnActor<AFieldStill>(AFieldStill::StaticClass(),Table->GetComponentTransform(),Sp);
        if (!OnTable) return;
        FJsonObject R; auto Arr = [](std::initializer_list<double> L) { TArray<TSharedPtr<FJsonValue>> A; for (double V : L) A.Add(MakeShared<FJsonValueNumber>(V)); return A; };
        // on its left side along the far edge, butt to the bench end, bolt handle up
        R.SetStringField(TEXT("mesh"),TEXT("rifle")); R.SetArrayField(TEXT("pos"),Arr({-58.,-28.,76.5+2.7})); R.SetArrayField(TEXT("rot"),Arr({0.,3.,-90.}));
        OnTable->Prop(R); OnTable->AttachToComponent(Table,FAttachmentTransformRules::KeepWorldTransform);
    }
    const bool bCarried = P && !P->IsHidden() && C->GetViewTarget()==P;
    if (OnTable->IsHidden()!=bCarried) OnTable->SetActorHiddenInGame(bCarried);
}

void UFieldStills::Tick(float Dt)
{
    Super::Tick(Dt);
    Camp(Dt);
    if (bAsked) return;
    bAsked = true;
    FString Name;
    if (FParse::Value(FCommandLine::Get(),TEXT("-Set="),Name) && !Name.IsEmpty()) Stage(Name);
}

static FAutoConsoleCommandWithWorldAndArgs CStill(TEXT("dino.Still"),TEXT("dino.Still name: a still life of the sets file, read again"),
    FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W)
    { if (UFieldStills* S = W ? W->GetSubsystem<UFieldStills>() : nullptr; S && A.Num()) S->Stage(A[0]); }));
