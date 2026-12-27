#pragma once
// Still lifes with the hunter's things: the rifle on the old jacket, gloves, mug, table (Style/08, Style/09), camera included. Docs/FP_ANIM.md, "Still life".
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Subsystems/WorldSubsystem.h"
#include "FieldStill.generated.h"

class FJsonObject;

/** Everything of one still life. Built from the object "still" of a set in Content/Data/sets.json. */
UCLASS(NotPlaceable, Transient)
class DINOHUNTER_API AFieldStill : public AActor
{
    GENERATED_BODY()
public:
    AFieldStill();
    void Lay(const FJsonObject& Def);
    /** What the lens is set to */
    UPROPERTY() TObjectPtr<AActor> Focus;
    void Prop(const FJsonObject& P);
};

/** -Scene=Showcase -Set=name with a "still" object, or dino.Still name at any time (reads -SetFile or Content/Data/sets.json again). */
UCLASS()
class DINOHUNTER_API UFieldStills final : public UTickableWorldSubsystem
{
    GENERATED_BODY()
public:
    virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
    virtual void Tick(float Dt) override;
    virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UFieldStills, STATGROUP_Tickables); }
    bool Stage(const FString& Name);
private:
    /** The rifle waits on the camp table while the hunter does not carry it (title, journal, waking up). */
    void Camp(float Dt);
    UPROPERTY() TObjectPtr<AFieldStill> Still;
    UPROPERTY() TObjectPtr<AFieldStill> OnTable;
    bool bAsked = false;
    float CampCheck = 0.f;
};
