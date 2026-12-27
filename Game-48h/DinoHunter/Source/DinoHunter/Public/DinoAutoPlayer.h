// Plays like a person: sees only what is in front of the eyes, hears, reads tracks, moves the mouse with a human hand,
// presses the same Input* functions as the keyboard. Skill and character come from the seed.
#pragma once

#include "CoreMinimal.h"
#include "DinoEvents.h"
#include "DinoLaunchParams.h"
#include "UObject/Object.h"
#include "DinoAutoPlayer.generated.h"

class ADinoAnimal;
class ADinoHunterCharacter;

UCLASS()
class DINOHUNTER_API UDinoAutoPlayer : public UObject
{
	GENERATED_BODY()
public:
	/** None: only watches the nearest animal through the scope (Camera=Scope without AutoPlay). */
	void Init(ADinoHunterCharacter* InHunter, EDinoAutoPlay Mode, int32 Seed);
	void Think(float DeltaTime);
	virtual void BeginDestroy() override;
	float Skill = 0.6f;            // 0 beginner .. 1 master

private:
	enum class EPlan : uint8 { Look, Walk, Search, Approach, Freeze, Aim, AfterShot, Trail, GoToBody, Trophy, Reload, Escape, Rest };

	/** What he knows about one animal: only from his own eyes. */
	struct FSeen { TWeakObjectPtr<ADinoAnimal> Animal; FVector Pos; FVector Vel; double Last; float Notice; bool bNow; bool bWounded; };

	// senses
	void Watch(float Dt);
	float NearbyBrush(const FVector& Eye, const FVector& Point) const;
	void Hear(const FDinoNoise& N);
	FSeen* Target();
	const FSeen* Find(const ADinoAnimal* A) const;
	FSeen* Danger();

	// decisions
	void Go(EPlan New);
	void PlanWalk(float Dt);
	bool Wonder(float Dt);                         // something great shows itself: he stops and watches
	bool LookBack(float Dt);                       // at dusk and after a sound behind him
	bool ReadTracks(float Dt);                     // goes back to the prints of the pack
	void PlanSearch(float Dt);
	void PlanApproach(float Dt);
	void PlanFreeze(float Dt);
	void PlanAim(float Dt);
	void PlanAfterShot(float Dt);
	void PlanTrail(float Dt);
	void PlanBody(float Dt);
	void PlanEscape(float Dt);
	void PlanReload(float Dt);
	bool ChooseStand(const FSeen& S, float WantM, FVector& Out);
	void NextWalkGoal();
	void Say(const TCHAR* What) const;

	// legs
	bool RouteTo(const FVector& Goal);
	bool FollowRoute(float Dt, bool bRun);         // true when arrived
	void Steer(const FVector& Dir, float Dt);
	void Stand() { WalkDir = FVector::ZeroVector; }
	void Stance(int32 Want);                       // 0 stand 1 crouch 2 prone

	// hands
	void GazeAt(const FVector& World, float PrecisionDeg, float Haste);
	void GazeDir(float Yaw, float Pitch, float PrecisionDeg, float Haste);
	void MoveHand(float Dt);
	void WanderEyes(float Dt, const FVector& Main, float MainShare);
	FVector AimPoint(const FSeen& S);

	UPROPERTY() TObjectPtr<ADinoHunterCharacter> H;
	EDinoAutoPlay Mode = EDinoAutoPlay::None;
	EPlan Plan = EPlan::Look;
	FRandomStream Rng;
	float PlanT = 0.f, Clock = 0.f, WatchT = 0.f;

	TArray<FSeen> Seen;
	TWeakObjectPtr<ADinoAnimal> Prey;
	TWeakObjectPtr<class ADinoScatter> Vegetation;
	FVector HeardAt = FVector::ZeroVector;
	double HeardTime = -100.0;
	FVector BigAt = FVector::ZeroVector;           // the last tread of a tyrannosaur
	double BigTime = -100.0;
	FDelegateHandle NoiseHandle;

	// route
	TArray<FVector> Route;
	int32 RouteAt = 0;
	FVector Goal = FVector::ZeroVector, WalkDir = FVector::ZeroVector, SteerDir = FVector::ZeroVector;
	float SteerT = 0.f, StuckT = 0.f, ReplanT = 0.f, PauseT = 0.f, NextPause = 8.f;
	FVector StuckPos = FVector::ZeroVector;
	bool bRunKey = false;

	// eyes and hand
	FRotator Gaze = FRotator::ZeroRotator, LastGaze = FRotator::ZeroRotator;
	float GazeW = 1.f, GazeHaste = 1.f;
	float SubT = 0.f, SubLen = 0.f, WaitHand = 0.f;
	FVector2D SubD = FVector2D::ZeroVector, SubSide = FVector2D::ZeroVector, GazeVel = FVector2D::ZeroVector;
	bool bSub = false;
	float EyeT = 0.f;
	int32 EyeWhat = 0;
	FVector EyePoint = FVector::ZeroVector;

	// shooting
	float CoverT = 0.f, ObserveT = 0.f;
	float AimT = 0.f, SteadyT = 0.f, HoldT = 0.f, TriggerT = -1.f, RangeError = 1.f, LeadError = 1.f;
	FVector AimError = FVector::ZeroVector;
	int32 ShotsSeen = 0, ZoomDone = 0;
	int32 Shots = 0, WantShots = 1;
	double TrailTime = -1.0;
	FVector TrailPos = FVector::ZeroVector, FarPoint = FVector::ZeroVector;
	bool bUsedKey = false;
	TWeakObjectPtr<ADinoAnimal> Marvel;
	FVector MarvelAt = FVector::ZeroVector;
	float WonderT = 0.f, WonderLost = 0.f, AsideT = 0.f, HomeYaw = 0.f;
	double WonderEnd = -100.0;
	float BackT = 11.f, BackLeft = 0.f, BackYaw = 0.f, SeekT = 0.f, ReadT = 0.f;
	FVector TrackAt = FVector::ZeroVector;
	bool bRushing = false, bGlass = false;
	float WonderAge = 0.f, EdgeT = 4.f, BraveUntil = -1.f, MoveAgain = 0.f;
	float StudyT = 0.f, StudyFor = 7.f;
	float StanceT = 0.f;
};
