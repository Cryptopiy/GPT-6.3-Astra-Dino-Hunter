#pragma once
#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "Components/ActorComponent.h"
#include "Hunter/HunterTypes.h"
#include "FieldRifle.generated.h"

class ADinoHunterPawn;
class UStaticMeshComponent;
class UMeshComponent;
class USceneComponent;
class USkeletalMeshComponent;
class UMaterialInstanceDynamic;
class UTextureRenderTarget2D;
struct FFieldRig;

USTRUCT()
struct FFieldPoseProxy : public FAnimInstanceProxy
{
    GENERATED_BODY()
    FFieldPoseProxy() = default;
    FFieldPoseProxy(UAnimInstance* I) : FAnimInstanceProxy(I) {}
    TArray<FTransform> Local;
    virtual void PreUpdate(UAnimInstance* Instance, float Dt) override;
    virtual bool Evaluate(FPoseContext& Output) override;
};

UCLASS(Transient, NotBlueprintable)
class DINOHUNTER_API UFieldPoseInstance final : public UAnimInstance
{
    GENERATED_BODY()
public:
    // The animation worker gets a private copy in PreUpdate.
    TArray<FTransform> Local;
protected:
    virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FFieldPoseProxy(this); }
    virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* P) override { delete P; }
};

/** Visual counterpart of FHunterRifle. Driven by the same state as the reticle, sound and ballistics. */
UCLASS()
class DINOHUNTER_API UFieldRifle final : public UActorComponent
{
    GENERATED_BODY()
public:
    bool Equip(ADinoHunterPawn* Pawn, UActorComponent* After);
    void Follow(float Dt, const FRifleAnimState& S, bool bShow, UTextureRenderTarget2D* Target, float Zoom);
    void Eject();
    /** Puts one arm of SK_Arms into a key of Content/Data/fp (shoulder 3, turns 23 x 4, morphs 5) in rifle space. Suffix _l or _r. */
    static bool PoseArm(USkeletalMeshComponent& Arms, const TArray<double>& Key, const TCHAR* Suffix);
    /** How much of the open sky reaches things in the hands there: 0.40 in a meadow, 0.13 under closed crowns (parameter Fill of the materials). */
    static float SkyFillAt(const USceneComponent& At);
    static void SkyFill(UMeshComponent& Mesh, float Amount);
private:
    TSharedPtr<FFieldRig> Rig;
    bool bLensSet = false;
    UPROPERTY() TObjectPtr<USkeletalMeshComponent> Rifle;
    UPROPERTY() TObjectPtr<USkeletalMeshComponent> Arms;
    UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Ocular;
    UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Rounds;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Empty;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Loose;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Spent;
};
