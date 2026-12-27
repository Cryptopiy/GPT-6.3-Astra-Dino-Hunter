#include "FP/FieldDemo.h"
#include "Capture/DinoCapture.h"
#include "Capture/DinoCameraDirector.h"
#include "Capture/DinoEvents.h"
#include "DinoHunterModule.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Game/DinoPlaces.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

void FFieldDemo::Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out)
{
    using Phase = EHunterRiflePhase;
    if (bStill || (FDinoCapture::IsCapturing() && FDinoCapture::Frame()<0)) return;
    Time+=Dt; Wait+=Dt;
    const auto& R=Pawn.Mechanism();
    const auto Current=R.GetPhase();
    const bool bReady=Current==Phase::Ready;
    // -RifleDemo=Move: the same person walks, turns, runs, aims, is interrupted. Everything goes through the input struct of a player.
    static const bool bMove = [] { FString V; return FParse::Value(FCommandLine::Get(),TEXT("-RifleDemo="),V) && V==TEXT("Move"); }();
    if (bMove)
    {
        const float T=Time, Before=Time-Dt;
        auto In = [T](float A, float B) { return T>=A && T<B; };
        auto At = [T,Before](float A) { return Before<A && T>=A; };
        auto TurnBy = [&](float A, float B, float Degrees, float Pitch=0.f)
        {   // a hand on the mouse: gathers speed and stops, the sum is exact
            const auto F = [A,B](float X) { return FMath::SmoothStep(A,B,X); };
            Out.Look += FVector2D(Degrees,Pitch)*double(F(T)-F(Before))/Pawn.DegreesPerCount();
        };
        if (In(.6f,6.6f)) Out.Move.X=1.f;
        TurnBy(2.4f,3.4f,60.f); TurnBy(3.7f,4.0f,-55.f); TurnBy(5.f,5.6f,0.f,-14.f); TurnBy(5.8f,6.4f,0.f,14.f);
        if (In(6.6f,8.f)) { Out.Move.X=1.f; Out.bJog=true; }
        if (In(8.f,11.4f)) { Out.Move.X=1.f; Out.bSprint=true; } TurnBy(9.4f,10.4f,35.f);
        TurnBy(12.1f,12.4f,40.f); TurnBy(12.7f,12.95f,-40.f);
        if (In(13.4f,17.6f)) Out.bAim=true;
        TurnBy(14.5f,15.3f,5.f,1.f); if (In(15.6f,15.9f)) Out.bFire=true;               // the bolt is worked on the eye
        if (At(18.3f)) Out.bInspect=true;
        if (In(19.8f,20.9f)) Out.bAim=true;                                                // breaks off the look at the rifle
        if (At(21.6f)) Out.bLoad=true;
        if (In(22.9f,24.2f)) { Out.Move.X=1.f; Out.bSprint=true; }                         // hand on its way to the belt
        if (At(25.6f)) Out.bCrouch=true;
        if (In(25.9f,28.f)) Out.Move.X=1.f;
        return;
    }
    auto Next = [&](int32 N)
    {
        Step=N; Wait=0;
        UE_LOG(LogDino, Display, TEXT("[FP] demo %.2f step %d, loaded %d fired %d"), Time, Step, R.Loaded(), R.Fired);
        FDinoEvents::Add(TEXT("rifle_demo"), &Pawn, Pawn.GetActorLocation(),
            FString::Printf(TEXT("{\"step\":%d,\"loaded\":%d,\"fired\":%d}"),Step,R.Loaded(),R.Fired));
    };
    switch (Step)
    {
    case 0: // shoulder the rifle, on the eye, lower it, then fire at the empty hillside
        Out.bAim=Wait>.85f && Wait<2.22f;
        Out.bSprint=Wait>1.55f && Wait<2.08f;
        if (Wait>3.32f && bReady) { Out.bFire=true; Next(1); }
        break;
    case 1:
        Out.bFire=Wait<.32f;
        if (Wait>.60f && bReady && R.Fired>0 && R.ReadyToFire()) { Out.bLoad=true; Next(2); }
        break;
    case 2:
        if (Wait>.25f && bReady && R.Loaded()==R.Capacity()) { Out.bInspect=true; Next(3); }
        break;
    case 3:
        if (Wait>.5f && bReady) Next(4);
        break;
    case 4:
        if (Wait>.66f && bReady)
        {
            if (R.ReadyToFire()) { Out.bFire=true; Next(5); }
            else if (!R.Loaded()) { Out.bFire=true; Next(6); }
        }
        break;
    case 5:
        Out.bFire=Wait<.23f;
        // On the last spent case the action stays open until the user
        // presses fire once to close it. The next pull is the dry click.
        if (Current==Phase::BoltOpen && !R.Loaded() && Wait>1.12f) Out.bFire=true;
        if (Wait>.4f && bReady) Next(4);
        break;
    case 6:
        if (Wait>.8f && bReady) { Out.bLoad=true; Loaded=R.Loaded(); Next(7); }
        break;
    case 7:
        if (R.Loaded()==R.Capacity() && bReady) Next(8);
        else if (R.Loaded()>Loaded && !R.HasCartridgeInHand() && R.Loaded()<R.Capacity())
        {
            Out.bLoad=true; Loaded=R.Loaded();
        }
        break;
    case 8:
        if (Wait<.9f) { Out.Move.X=.76f; Out.bJog=true; }
        else if (Wait<1.6f) { Out.Move.X=1; Out.bSprint=true; }
        else Next(9);
        break;
    default: break;
    }
}

void FFieldHold::Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out)
{
    Out.bAim=bAim; Out.bCrouch=bCrouch; bCrouch=false;
    if (FireIn>=0.f && (FireIn-=Dt)<0.f) Fire=.25f;
    if (Fire>0.f) { Fire-=Dt; Out.bFire=true; }
    Out.bLoad=bLoad; Out.bInspect=bInspect; bLoad=bInspect=false;
}

static FAutoConsoleCommandWithWorldAndArgs CHold(TEXT("dino.Hunter.Hold"),TEXT("dino.Hunter.Hold at=x,y (m) yaw= pitch= fov= aim=0|1 zoom= fire=1 load=1 inspect=1 crouch=1"),
    FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* W)
{
    APlayerController* C = W ? W->GetFirstPlayerController() : nullptr;
    ADinoHunterPawn* P = C ? Cast<ADinoHunterPawn>(C->GetPawn()) : nullptr;
    if (!P) return;
    static TWeakPtr<FFieldHold> Known;
    TSharedPtr<FFieldHold> D = Known.Pin();
    const FString Line = FString::Join(Args,TEXT(" ")); FString S; float V=0;
    if (!D) { D = MakeShared<FFieldHold>(); Known = D; }
    P->SetActorHiddenInGame(false); P->SetControl(true); P->SetDriver(D);
    if (UDinoCameraDirector* Camera = UDinoCameraDirector::Get(W)) if (Camera->GetMode()!=EDinoCamera::Player) Camera->SetMode(EDinoCamera::Player);
    FRotator R = C->GetControlRotation();
    if (FParse::Value(*Line,TEXT("yaw="),V)) R.Yaw=V;
    if (FParse::Value(*Line,TEXT("pitch="),V)) R.Pitch=V;
    if (FParse::Value(*Line,TEXT("at="),S,false))
    {
        FString X,Y; if (S.Split(TEXT(","),&X,&Y)) { const FVector2D At(FCString::Atod(*X)*100.,FCString::Atod(*Y)*100.); P->PlaceAt(FVector(At.X,At.Y,FDinoPlaces::GroundZ(W,At)),float(R.Yaw)); }
    }
    C->SetControlRotation(R);
    if (FParse::Value(*Line,TEXT("fov="),V)) P->SceneFov=V;
    if (FParse::Value(*Line,TEXT("aim="),V)) D->bAim=V>0;
    if (FParse::Value(*Line,TEXT("zoom="),V)) P->SetMagnification(V);
    if (FParse::Value(*Line,TEXT("fire="),V) && V>0) { D->FireIn=0.f; FParse::Value(*Line,TEXT("in="),D->FireIn); }
    if (FParse::Value(*Line,TEXT("load="),V)) D->bLoad=V>0;
    if (FParse::Value(*Line,TEXT("inspect="),V)) D->bInspect=V>0;
    if (FParse::Value(*Line,TEXT("crouch="),V)) D->bCrouch=V>0;
}));
