#pragma once
// What moves the animal: our side of the animation driver. FDinoMotor::Make picks the real one (Dino/Anim) or a simple stand-in.
#include "CoreMinimal.h"
#include "Dino/Dinosaur.h"

class FDinoMotor
{
public:
	virtual ~FDinoMotor() {}
	virtual void Tick(ADinosaur& D, float Dt) = 0;               // moves the actor, poses the body, reports foot falls through D.FootDown
	virtual bool PlayAction(FName, const FDinoActionParams&) { return false; }
	virtual void StopAction(FName) {}
	virtual bool IsPlaying(FName) const { return false; }
	virtual void Hit(const FVector& Dir, float Strength, const FVector& Where) {}
	virtual void Die(const FVector& Dir, bool bSlowly) {}
	virtual bool Settled() const { return true; }
	/** false: no animated skeleton, Skin matrices are identity */
	virtual bool HasPose() const { return false; }

	static TUniquePtr<FDinoMotor> Make(ADinosaur& D);
	static TUniquePtr<FDinoMotor> MakeStandin(ADinosaur& D);
	/** Can the animation use the skeleton of a young one? Otherwise a calf is a small adult. */
	static bool CalfRig();
protected:
	// the way back into the private part of the actor
	static void Foot(ADinosaur& D, int32 Leg, const FVector& P, float Yaw, float Strength, float Depth) { D.FootDown(Leg, P, Yaw, Strength, Depth); }
	static void Fell(ADinosaur& D, const FVector& P, float Strength) { D.BodyDown(P, Strength); }
	static void Event(ADinosaur& D, FName N) { D.OnActionEvent.Broadcast(&D, N); }
};
