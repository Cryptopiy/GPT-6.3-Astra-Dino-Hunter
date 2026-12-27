// The living body: from "go there at 1.2 m/s" to a full pose. Plain C++ without UObjects.
//   FDinoBody::Step  - game thread, cheap: gait clock, footfalls, balance, acts. Moves the animal.
//   FDinoPose::Solve - any thread: trunk, neck, tail, leg IK, soft tissue from a snapshot of the body.
#pragma once

#include "CoreMinimal.h"
#include "DinoMotion.h"
#include "DinoSpeciesData.h"

/** Where the ground is. The default reads FDinoWorldMap; tests use analytic shapes. All positions in cm. */
struct DINOCREATURE_API FDinoGroundProbe
{
	enum class EMode : uint8 { Map, Flat, Slope, Ditch, Water, Bumps };
	EMode Mode = EMode::Map;
	FVector Origin = FVector::ZeroVector;
	float Param = 0.f;             // slope in degrees, water depth in cm
	bool bIce = false;

	float Height(double X, double Y) const;
	float Water(double X, double Y) const;
	EDinoSurface Surface(double X, double Y) const;
	FVector Normal(double X, double Y, float Step) const;
	float Depth(double X, double Y) const { return FMath::Max(0.f, Water(X, Y) - Height(X, Y)); }
};

/** Something round that the body cannot enter: a trunk, another animal, the hunter. */
struct FDinoObstacle { FVector2D P; float R; };

/** Numbers that an act or a mood wants from the trunk, neck, head and tail. Angles in degrees, up is positive. */
struct FDinoPosture
{
	float NeckPitch = 0, NeckYaw = 0, NeckRoll = 0;
	float HeadPitch = 0, HeadYaw = 0, HeadRoll = 0;     // of the head in the frame of the body heading
	float MuzzleW = 0, MuzzleZ = 0;                     // bring the muzzle to this world height
	float ForeDrop = 0, HindDrop = 0;                   // share of the leg length
	float TrunkPitch = 0, TrunkRoll = 0, TrunkYaw = 0, SpineArch = 0;
	float ShiftX = 0, ShiftY = 0;                       // cm
	float TailRaise = 0, TailYaw = 0, TailSwish = 0;    // swish: amplitude of the free swing
	float TailSnap = 0;                                 // 0 a tail that hangs and lags .. 1 driven by the hips and all its muscles
	float Spread = 0;                                   // forelimbs open to balance, 0..1
	float Rear = 0;                                     // 0 on all feet .. 1 upright on the hind legs
	float Down = 0;                                     // 0 standing .. 1 lying
	float HeadHz = 0;                                   // 0: normal speed
	// Not filtered:
	float Jaw = 0, Swallow = 0, Blink = 0, Breath = 1;
	float ShakeYaw = 0, ShakeRoll = 0, ShakeBody = 0;
};

struct FDinoLegState
{
	bool bSwing = false, bHeld = false;                 // held: the act keeps this foot in the air
	float S = 1.f, Dur = 0.5f;                          // progress of the swing, its length in seconds
	FVector From = FVector::ZeroVector, Target = FVector::ZeroVector, Pos = FVector::ZeroVector;   // sole on the ground, world
	float FromYaw = 0, TargetYaw = 0, Yaw = 0;          // degrees, world
	FVector FromN = FVector::UpVector, TargetN = FVector::UpVector, N = FVector::UpVector;
	float Peel = 0;                                     // degrees, toes hanging down
	float UntilPlant = 0.f;                             // time left in the current swing
	float Lift = 20.f;
	float Load = 1.f, LoadV = 0.f;
	float Since = 10.f;                                 // seconds since the last landing or lift-off
	int32 Cycle = -1;
	float Pain = 0.f;
	FVector HeldPos = FVector::ZeroVector;
	FVector LiftVelocity = FVector::ZeroVector;         // world velocity through a change in support
	float ReleaseReach = 0.f;                         // swing reach at release
	FVector PlantPos = FVector::ZeroVector;             // for the sliding test
	float Pulse = 0.f;                                  // soft tissue pulse after touch-down
};

/** Everything the pose solver needs; copied to the worker thread. */
struct FDinoBodyFrame
{
	FVector Pos = FVector::ZeroVector;                  // ground point under the pelvis
	float Yaw = 0.f;
	FVector Vel = FVector::ZeroVector, Acc = FVector::ZeroVector;
	float YawRate = 0.f;                                // deg/s
	float Scale = 1.f;
	double Phase = 0.0;
	float Freq = 0.f;
	FDinoGaitKey Gait;
	float SpeedRel = 0.f;                               // 0 stand, 1 walk, 2 run
	FDinoLegState Leg[4];
	float HindZ = 0, ForeZ = 0, HindRoll = 0, ForeRoll = 0;   // supporting ground, cm and slope angle
	float HindBob = 0, ForeBob = 0;                     // vertical springiness, cm
	float ShiftHind = 0, ShiftFore = 0;                 // sideways, cm
	FDinoPosture Want;
	FVector LookAt = FVector::ZeroVector;
	float LookW = 0.f;
	float Tension = 0.f, Exertion = 0.f;
	float FrontSupport = 1.f;                           // 0: fore limbs are free arms
	double BreathPhase = 0.0;
	double Time = 0.0;
	float Gone = 0.f;                                   // loss of muscle tone while dying, 0..1
	FVector Kick = FVector::ZeroVector;                 // impulse of a hit on the trunk this frame, cm/s
	bool bTeleport = true;
	float Dt = 0.f;
	FDinoGroundProbe Ground;
};

class DINOCREATURE_API FDinoBody
{
public:
	void Init(const FDinoSpeciesData* InData, const FVector& Pos, float YawDeg, float Scale, int32 Seed);
	bool IsValid() const { return D != nullptr; }
	/** Advances by any time step; internally about 1/120 s. */
	void Step(float Dt, const FDinoMotionCommand& Cmd, TConstArrayView<FDinoObstacle> Obstacles);
	void Teleport(const FVector& Pos, float YawDeg);

	FDinoBodyFrame F;
	FDinoMotionState State;
	FDinoGroundProbe Ground;
	const FDinoSpeciesData* D = nullptr;

	/** Filled by the owner from the last solved pose. */
	FVector MuzzleWorld = FVector::ZeroVector;

	/** Wounds: 0..1 per leg, general weakness 0..1. */
	void SetPain(int32 Leg, float Amount) { F.Leg[Leg].Pain = FMath::Clamp(Amount, 0.f, 1.f); }
	float Weakness = 0.f;
	/** 0 alive .. 1 no tone left: legs give way, used before the ragdoll takes over. */
	void BeginCollapse(float Seconds, int32 WeakLeg);
	bool IsCollapsing() const { return CollapseLen > 0.f; }
	float CollapseTime() const { return CollapseT; }
	void HitKick(const FVector& Impulse) { PendingKick += Impulse; }

	/** What happened in this frame besides footfalls. */
	struct FEvents { bool bLift[4]; bool bSwallow, bBite, bCallStart, bSnort, bRake, bMuzzleWater; } Ev = {};

	/** Sliding test: largest distance a planted foot moved during one stance, cm. */
	float MaxSlide = 0.f;
	int32 StepsTaken = 0;

private:
	void Sub(float H, const FDinoMotionCommand& Cmd, TConstArrayView<FDinoObstacle> Obs);
	void StepMotion(float H, const FDinoMotionCommand& Cmd, TConstArrayView<FDinoObstacle> Obs);
	void StepLegs(float H, const FDinoMotionCommand& Cmd);
	void StepSupport(float H);
	void StepAct(float Dt, const FDinoMotionCommand& Cmd);
	void StepPeck(float Dt, const FDinoMotionCommand& Cmd, FDinoPosture& Q, float Big);
	void Lift(int32 i, float Dur);
	void PlanFoot(int32 i, float Remaining);
	void Land(int32 i);
	FVector2D Neutral(int32 i, const FVector2D& InP, float YawDeg, float Width) const;
	FVector2D PivotToPelvis(const FVector2D& InP, float YawDeg) const;
	bool MayLift(int32 i, bool bCorrection) const;
	float LegLen(int32 i) const;

	FRandomStream Rng;
	FVector2D P = FVector2D::ZeroVector;                // pivot on the ground
	FVector2D V = FVector2D::ZeroVector, A = FVector2D::ZeroVector;
	float W = 0.f, WA = 0.f;                            // yaw rate deg/s
	float GaitV = 0.f;                                  // smoothed effective foot speed, m/s at scale 1
	float Idle = 10.f, Ready = 0.f, IdleShift = 0.f, IdleShiftT = 0.f, NextIdle = 6.f;
	bool bMoving = false;
	double AccTime = 0.0;
	float HindV = 0, ForeV = 0, HindBV = 0, ForeBV = 0, HindDyn = 0, ForeDyn = 0, HRV = 0, FRV = 0, SHV = 0, SFV = 0;
	EDinoAct Act = EDinoAct::None;
	float ActT = 0.f, ActSub = 0.f, ActGoal = 0.f;
	int32 ActN = 0;
	float LieT = 0.f;
	float CollapseT = 0.f, CollapseLen = 0.f;
	int32 CollapseLeg = -1, FirstLeg = 0, HeldLeg = -1;
	float HeldT = 0.f, FreqNow = 0.f, SinceStart = 10.f;
	bool bWantMove = false;
	FVector PendingKick = FVector::ZeroVector;
	float NextSwallow = 0.f;
	float GazeYaw = 0.f, GazePitch = 0.f, GazeT = 0.f, SwishT = 3.f, Swish = 0.f, TwitchT = 2.f;
};

class DINOCREATURE_API FDinoPose
{
public:
	void Init(const FDinoSpeciesData* InData, int32 Seed);
	/** Component space, unscaled centimetres, one transform per bone. The component stands at F.Pos with F.Yaw and F.Scale. */
	void Solve(const FDinoBodyFrame& F, TArray<FTransform>& Out, bool bCheap = false);
	/** Distance between the wanted and the reached foot positions in the last solve (test). */
	float FootError = 0.f;

private:
	struct FSpring { float X = 0, V = 0; void To(float Target, float Hz, float Dt); };
	void Set(int32 b, const FQuat& DeltaQ, const FVector& Pos) { Q[b] = DeltaQ; T[b] = Pos; }
	FVector Child(int32 Parent, const FVector& RefPos) const { return T[Parent] + Q[Parent].RotateVector(RefPos - D->Ref[Parent].GetLocation()); }
	void Trunk(const FDinoBodyFrame& F, float HindDrop, float ForeDrop);
	void NeckAndHead(const FDinoBodyFrame& F);
	FVector MuzzleAt(float NeckPitch, float NeckYaw, float HeadPitch) const;
	/** Hip or shoulder joint for a foot at E; the shoulder blade glides with the leg. */
	FVector Joint(int32 i, const FVector& E, FQuat* OutGirdle = nullptr);
	void SolveLeg(const FDinoBodyFrame& F, int32 i);
	void SolveArm(const FDinoBodyFrame& F, int32 i, float Blend);
	void SolveTail(const FDinoBodyFrame& F);
	void Soft(const FDinoBodyFrame& F);

	const FDinoSpeciesData* D = nullptr;
	FRandomStream Rng;
	TArray<FQuat> Q;            // rotation from the reference pose, in the frame of the actor
	TArray<FVector> T;
	TArray<uint8> Done;
	float SteadyZ = 0.f;                                // slow height of the root of the neck
	FSpring NP, NY, NR, HP, HY, HR, FDrop, HDrop, TP, TR, TY, SX, SY, Arch, Rear, Down, TailR, TailY, GazeY, GazeP, LeanS, BendS, JawS, Wings;
	TArray<FVector> TailDir, TailVel;
	TArray<FVector> SoftPos, SoftVel, LastSoft;
	FVector LastPos = FVector::ZeroVector;
	float BlinkT = 3.f, BlinkS = 1.f, TwitchT = 4.f, TwitchA = 0.f;
	double SwishPhase = 0.0;
	bool bFirst = true;
	void Ensure(int32 b);
	float MuzzleP = 0.f, MuzzleDrop = 0.f, ReachH = 0.f, ReachF = 0.f, Align[4] = {};
};
