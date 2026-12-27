#pragma once
#include "Hunter/HunterPawn.h"

/** A small input driver for the rifle turntable. Never manipulates animals or ammo. */
class FFieldDemo final : public IHunterDriver
{
public:
    explicit FFieldDemo(bool bStillFrame) : bStill(bStillFrame) {}
    virtual void Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out) override;
private:
    bool bStill;
    float Time = 0.f, Wait = 0.f;
    int32 Step = 0, Loaded = 0;
};

/** Holds the rifle as told by the console: dino.Hunter.Hold at=x,y yaw=199 pitch=-3 fov=62 aim=1 zoom=6 fire=1 (in=2.2 s) inspect=1 load=1 crouch=1 (Docs/FP_ANIM.md). For series of pictures with -LookTour. */
class FFieldHold final : public IHunterDriver
{
public:
    virtual void Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out) override;
    bool bAim = false, bCrouch = false, bLoad = false, bInspect = false; float Fire = 0.f, FireIn = -1.f;
};
