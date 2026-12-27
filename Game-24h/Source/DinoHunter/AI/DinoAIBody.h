#pragma once
// The small bridge between mind and body: wanted velocity, facing, gaze, posture and one action at a time.
// In the game FDinoActorBody drives an ADinosaur, in the fast simulation FDinoPointBody is a point with mass and a turning circle.
#include "CoreMinimal.h"
#include "Core/DinoTypes.h"

class ADinosaur;
struct FDinoMindParams;
class FDinoAIMap;

struct FDinoWish
{
	FVector2D Vel = FVector2D::ZeroVector;    // m/s, world
	bool bFace = false; float FaceYaw = 0.f;  // degrees
	float Urgency = 0.f;                      // 0 calm .. 1 panic
	bool bGaze = false; FVector Gaze = FVector::ZeroVector;
	float Alert = 0.f, Crouch = 0.f, EyesClosed = 0.f;
	EDinoAlarm Alarm = EDinoAlarm::Calm;
	float YawRate = 0.f;                      // deg/s limit, 0 = natural (charge: hardly turns)
};

enum class EDinoAct : uint8
{
	None, Graze, Browse, Drink, Chew, SniffGround, SniffAir, Listen, RearUp, Call, AlarmCall, Snort, Paw, Threat, HornThrust, TailSwing, Crouch, Shake, Scratch,
	Wallow, Lie, Sleep, GetUp, HeadPush, FlankButt, Pounce, Bite, Eat, Stretch, Stumble, Rumble, Num
};

struct FDinoActArgs { bool bTarget = false; FVector Target = FVector::ZeroVector; float Seconds = 0.f, Strength = 1.f; int32 Side = 0; };

class IDinoBody
{
public:
	virtual ~IDinoBody() {}
	FVector Pos = FVector::ZeroVector;        // cm, on the ground
	float Yaw = 0.f;                          // degrees
	FVector2D Vel = FVector2D::ZeroVector;    // m/s

	virtual void Drive(const FDinoWish& W, float Dt) = 0;
	/** Starts an action (loops for Seconds if the action loops). Replaces the running one. */
	virtual void Act(EDinoAct A, const FDinoActArgs& Args = FDinoActArgs()) = 0;
	virtual void Stop() = 0;
	EDinoAct Playing() const { return Current; }
	virtual FVector Eye() const = 0;
	/** 0 healthy .. 1 bled out; working speed 0..1. */
	virtual float BloodLoss() const { return 0.f; }
	virtual float SpeedFactor() const { return 1.f; }
	virtual float WantsToLie() const { return 0.f; }
	virtual ADinosaur* Actor() const { return nullptr; }
	float SpeedMs() const { return float(Vel.Size()); }
	static const TCHAR* ActName(EDinoAct A);
	static float ActSeconds(EDinoAct A);
	static bool Loops(EDinoAct A);
protected:
	EDinoAct Current = EDinoAct::None;
};

/** Moves like an animal of its mass, without an animation. */
class FDinoPointBody : public IDinoBody
{
public:
	const FDinoMindParams* P = nullptr; const FDinoAIMap* Map = nullptr; int32 Species = 0; float Scale = 1.f;
	TFunction<bool(const FVector2D&)> Passable;
	TArray<struct FDinoAITrunk> Near;           // set by the mind while it steers close to trees
	float Blood = 0.f, Bleed = 0.f, Factor = 1.f;
	int32 Bumps = 0;                          // how often it ran against something (statistics)
	virtual void Drive(const FDinoWish& W, float Dt) override;
	virtual void Act(EDinoAct A, const FDinoActArgs& Args) override;
	virtual void Stop() override { Current = EDinoAct::None; Left = 0; }
	virtual FVector Eye() const override;
	virtual float BloodLoss() const override { return Blood; }
	virtual float SpeedFactor() const override { return Factor * FMath::Clamp(1.15f - Blood * 1.1f, 0.15f, 1.f); }
	virtual float WantsToLie() const override { return Blood > 0.28f ? 1.f : 0.f; }
private:
	float Left = 0.f, YawVel = 0.f;
};
