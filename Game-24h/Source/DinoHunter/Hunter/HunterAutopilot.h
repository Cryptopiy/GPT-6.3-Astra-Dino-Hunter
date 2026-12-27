#pragma once
// Plays like a person: eyes that must see, ears that guess, a hand on a mouse, fingers on keys. Everything goes out through FHunterInput.
#include "CoreMinimal.h"
#include "Hunter/HunterPawn.h"
#include "Hunter/HunterRoute.h"
#include "Hunter/HunterSight.h"

class ADinosaur;
struct FDinoNoiseEvent;

/** The hand on the mouse. Movements are made of short pushes that miss a little and are corrected, plus slow following and a tremor. */
class FHunterMouse
{
public:
	void Reset(int32 Seed);
	/** Turn the view to Target (yaw, pitch, deg). Haste 0 lazy .. 1 fast. Width = how exact it has to be, deg. Drift = known motion of the target, deg/s. */
	void Aim(FVector2D Target, FVector2D Drift, float Haste, float Width);
	/** Now = where the view points. Returns the wanted turn of this frame in degrees. */
	FVector2D Update(float Dt, FVector2D Now, float ViewFov);
	/** whole mouse counts; the rest is kept for the next frame */
	FVector2D Counts(FVector2D Deg, float DegPerCount);
	bool Resting() const { return !bPush; }
private:
	FVector2D Target = FVector2D::ZeroVector, Drift = FVector2D::ZeroVector, PushTo = FVector2D::ZeroVector, Rest = FVector2D::ZeroVector, Follow = FVector2D::ZeroVector;
	float Haste = .4f, Width = 1.f, PushT = 0, PushLen = 0, Bow = 0, Pause = 0, Clock = 0, PushDone = 0;
	bool bPush = false;
	FRandomStream R;
};

class DINOHUNTER_API FHunterAutopilot : public IHunterDriver
{
public:
	explicit FHunterAutopilot(EDinoAutoPlay InMode);
	virtual ~FHunterAutopilot();
	virtual void Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out) override;
	static EDinoAutoPlay FromCommandLine();
	/** What he is doing and why, for debugging and the event log. */
	const FString& Thought() const { return Mind; }

private:
	enum class EDo : uint8 { Walk, Search, Glass, Follow, Stalk, Watch, Adjust, Setup, Shoot, After, Trail, Overlook, Approach, Trophy, Hide, Danger, ReloadShow };
	/** Memory of an animal he has seen. Positions are only refreshed while he really sees it. */
	struct FSeen
	{
		TWeakObjectPtr<ADinosaur> Who; FVector Pos, Chest, Vel; float Yaw = 0; double Last = -1e9, First = 0; bool bVisible = false, bDown = false, bHit = false; EDinoAlarm Alarm = EDinoAlarm::Calm; float Notice = 0, Offset = 0;
		FVector ErrAim = FVector::ZeroVector; float ErrRange = 1.f;
		FVector SeenPart = FVector::ZeroVector;
		float Opening = 0.f;
		float Share = 0.f;              // how much of the body the eye really gets, 0..1
		FVector Hips = FVector::ZeroVector, Head = FVector::ZeroVector;
		uint8 VisibleParts = 0;
		int32 HitCount = 0;
		double WatchUntil = 0;
		bool bGlassed = false;          // has looked at it through the scope in peace
		bool bHaunch = false; const FVector& Spot() const { return bHaunch && !Hips.IsZero() ? Hips : Chest; }   // where to hold: the haunch when the shoulder is hidden
		float StalkTime = 0.f;          // seconds spent on getting closer to it
		bool Observe(double Time) const { return bVisible && !bDown && Alarm != EDinoAlarm::Attack && Time < WatchUntil; }
	};
	struct FHeard { FVector Dir; float Dist; double Time; EDinoNoise Type; };

	void Go(EDo D, const FString& Why);
	/** -AutoLog: twice a second what is really on the screen, for Scripts/hunter/auto_clips.py */
	void Report(float Dt); float ReportT = 0; bool bReport = false;
	void Perceive(float Dt);
	void OnNoise(const FDinoNoiseEvent& N);
	bool ClearLine(const FVector& Eye, const FVector& Point) const;
	bool Sidestep(const FSeen& Target);
	bool CanSee(ADinosaur* D, FVector& OutPart, uint8& Parts, float& Opening) const;
	/** Share of the body that is open to the eye: trunks, ground, leaves and tall grass taken off. */
	bool Visible(ADinosaur* D, FVector& OutPart, uint8& Parts, float& Share) const;
	/** Screen for a whole animal: 0 free, .9 = 40 % to be seen, 9 closed */
	float BodyScreen(const FVector& EyeAt, const FSeen& S) const;
	FSeen* Best();
	void Decide(float Dt);
	/** Legs: go to a place at a pace. Returns true when there. Keeps off trunks, deep water, steep ground. */
	bool Travel(const FVector& Goal, float Radius, FHunterInput& O, float Dt);
	float Steer(float WantYaw, float Dt);
	/** keys for a way in the world, whatever the head looks at; steps over things, frees itself */
	void Press(float WantYaw, FHunterInput& O, float Dt);
	/** Leaves and trunks between an eye and a point; what hangs right before the lens counts most. 9 = closed */
	float Screen(const FVector& EyeAt, const FVector& Point) const;
	/** A place to stand near by with a free view of Target. Toward: how much he wants to get nearer. */
	bool FindSpot(const FVector& Target, float RMin, float RMax, float EyeHeight, float Toward, FVector& Out, float& OutScreen, const FSeen* Whole = nullptr);
	/** Water on the way: finds a shallow place, else sets bNoWay and the point on the bank. */
	void PlanCrossing(const FVector& To);
	/** Reticle on the animal, magnification that shows the whole animal. */
	void Through(const FSeen& S, const FVector& At, float Dt, float Haste, float Fill, FHunterInput& O);
	void Danger(float Dt, FHunterInput& O, bool& bAim, bool& bFire);
	void BeginTrail();
	void LookAround(float Dt, float HeadingYaw);
	void Gaze(const FVector& P, float Haste, float Width, FVector2D Drift = FVector2D::ZeroVector);
	FVector StalkPoint(const FSeen& S);
	FVector2D View() const;
	double Now() const { return Clock; }

	EDinoAutoPlay Mode; EDo Do = EDo::Walk; FString Mind;
	ADinoHunterPawn* P = nullptr;
	FHunterMouse Hand; FRandomStream R;
	double Clock = 0; float DoTime = 0, SeeTimer = 0, ThinkTimer = 0, LookTimer = 0, SteerTimer = 0, KeyTimer = 0, StanceTimer = 0, StuckTime = 0, WindTime = -1e9f, WindTimer = 22, StopFor = 0, StopTimer = 14, SteerYaw = 0, Offset = 0, GoalTime = 0, PressDelay = 0, SqueezeAt = 0, HoldT = 0, OnTarget = 0, LoadTimer = 0, InspectTimer = 25, ZoomTimer = 0, Patience = 0;
	bool bWindKnown = false, bAimKey = false, bFireKey = false, bHoldKey = false, bRun = false, bBound = false, bExamined = false, bDecidedAim = false;
	FVector Wind = FVector::ZeroVector, Goal = FVector::ZeroVector, LastPos = FVector::ZeroVector, ShotAt = FVector::ZeroVector, TrailEnd = FVector::ZeroVector, LookSpot = FVector::ZeroVector; bool bLookSpot = false;
	FVector2D Keys = FVector2D::ZeroVector; EHunterStance WantStance = EHunterStance::Stand;
	TArray<FSeen> Seen; TArray<FHeard> Heard; int32 Current = -1; int32 ShotsTaken = 0, FollowId = 0, TrailId = 0, LastTrack = 0; float RangeGuess = 100, LookYaw = 0, LookPitch = -4;
	FHunterRoute FootRoute; FHunterSight Sight;
	/** measured shares, one animal at a time in turn */
	struct FTruth { float Share = 0; double At = -1e9; }; TMap<TWeakObjectPtr<ADinosaur>, FTruth> Truths; double NextLook = 0;
	const FTruth* Known(ADinosaur* D, double MaxAge) const { const FTruth* T = Truths.Find(D); return T && Clock - T->At < MaxAge ? T : nullptr; }
	void Measure();
	/** Hunt scenes: before the first frame he has already come to a place near by with an open line to the animal */
	bool TakeStand(); bool bStand = false; int32 StandTries = 0;
	float NoLaneT = 0; FVector AimFrom = FVector::ZeroVector; double AimFromAt = -100;
	int32 WoundedId = 0, SearchLeg = 0, ShotsBeforePull = 0;
	double LastFootLog = -20.;
	FVector TrailAxis = FVector::ZeroVector, LastSight = FVector::ZeroVector;
	bool bFollowingRoute = false;
	// first sight: a direction and a poor distance, as a noise or a track gives it
	bool bHint = false; FVector Hint = FVector::ZeroVector; float ScanT = 0; bool bGoing = false; double HintTime = 0;
	float GlassT = 0, GlassFor = 2.6f, StillT = 0, StillNeed = 1.4f, StalkFor = 7.f, ScreenNow = 0, HiddenT = 0; double NextGlass = 0, NextAdjust = 0; int32 ShotsHere = 0; float IdleT = 0;
	bool bLow = false; double AimSince = -10, AimBlock = -10, AimUp = -10;
	// water
	int32 CrossStage = 0; bool bNoWay = false; FVector CrossA = FVector::ZeroVector, CrossB = FVector::ZeroVector, CrossFor = FVector(1e9); float CrossTimer = 0;
	// danger
	TWeakObjectPtr<ADinosaur> Threat; float DangerSide = 0, CalmT = 0, ScopedT = 0, TreeTimer = 0, HearTimer = 0; bool bTree = false; FVector TreeAt = FVector::ZeroVector; float TreeR = 0;
	// short looks at something that matters
	FVector SignAt = FVector::ZeroVector; double SignUntil = -10, NextSignLook = 0, HeardUntil = -10, NextHeard = 0; FVector HeardAt = FVector::ZeroVector; bool bBloodSeen = false; double LastJog = 0;
	float SinceSign = 0, CheckSign = 0;
	double LastShot = -1e9;
	FDelegateHandle NoiseHandle, ShotHandle; TWeakObjectPtr<UWorld> World;
};
