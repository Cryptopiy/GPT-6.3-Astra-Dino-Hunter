#pragma once
#include "Hunter/HunterTypes.h"

/** The weight of the rifle. Poses, additive key tracks and impulses come from Content/Data/fp/moves.json; the attitude follows them on a spring like a
 *  thing of 3.9 kg in two hands. Scripts/fp/reel.py is the same mathematics offline: change both together. */
class DINOHUNTER_API FHunterMoves
{
public:
	struct FPose { FVector Oc = FVector::ZeroVector; FQuat Q = FQuat::Identity; };                    // centre of the ocular in the view, attitude
	struct FWalk { float Phase = 0.f, Walk = 0.f, Run = 0.f, Free = 1.f; };

	static FHunterMoves& Data();                       // tables, shared
	void Load();
	void Reset() { bStarted = false; Jolt = JoltVel = FVector6(); Lag = LagVel = FVector2D::ZeroVector; }
	/** moment of the mechanism: pushes the rifle, returns the push for the head (deg/s pitch, yaw, roll) */
	FVector Kick(EHunterRifleEvent E, float Aim, float Scale);
	/** Rifle root in view space. Extra = offset and turn of breath, sway, steps that need no weight of their own. */
	FTransform Update(float Dt, const FRifleAnimState& S, float AimTime, bool bRaising, float Prone, float HipFov, const FVector2D& TurnRate, const FWalk& Steps, const FVector& ExtraPos, const FRotator& ExtraRot, const FVector& Ocular, float EyeDistance);
	FVector2D Trail() const { return Lag; }
	/** What the right hand does while the rifle is looked over: 0..1 to the knob, handle up, bolt drawn. */
	static void InspectHand(float T, float& Knob, float& Lift, float& Travel);

	struct FVector6 { FVector P = FVector::ZeroVector, R = FVector::ZeroVector; };                     // cm; pitch, yaw, roll in degrees
private:
	struct FKeyRow { float T = 0.f; double V[6] = {}; FName Pose; };
	FVector6 Track(FName Name, float T) const;
	FPose Named(FName Name, float HipFov) const;
	TMap<FName, FVector6> Poses;
	TMap<FName, TArray<FKeyRow>> Tracks;
	TMap<FName, FVector6> Impulses; TMap<FName, FVector> Head;
	TArray<FKeyRow> Inspect;
	double Hz = 4.6, Damp = .7, HzAimed = 15, JHz = 5.2, JDamp = .3, THz = 2.7, TDamp = .5; FVector2D TurnGain = FVector2D(.04, .036), TurnMax = FVector2D(5, 4);
	double WalkSwing[6] = {}, RunSwing[6] = {};
	// state of one rifle
	bool bStarted = false; FVector X = FVector::ZeroVector, V = FVector::ZeroVector, W = FVector::ZeroVector; FQuat Q = FQuat::Identity;
	FVector6 Jolt, JoltVel; FVector2D Lag = FVector2D::ZeroVector, LagVel = FVector2D::ZeroVector, Rate = FVector2D::ZeroVector;
};
