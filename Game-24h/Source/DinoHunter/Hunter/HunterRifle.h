#pragma once
#include "Hunter/HunterTypes.h"

/** Rifle as a machine: bolt, chamber, magazine, one cartridge at a time. No world, no actors, so it can be tested alone (HunterTest fuzz). */
class DINOHUNTER_API FHunterRifle
{
public:
	struct FWish
	{
		bool bFire = false;       // held
		bool bAim = false;        // held
		bool bLoad = false;       // pressed
		bool bInspect = false;    // pressed
		bool bSprint = false;     // the legs really sprint
		bool bBlocked = false;    // no room for the rifle, vaulting, dead
	};
	TFunction<void(EHunterRifleEvent)> OnEvent;

	FHunterRifle();
	void Reset(int32 InMagazine, bool bChambered);
	void Update(float Dt, const FWish& Wish);
	/** Fills the parts of the animation state that belong to the mechanism. */
	void Write(FRifleAnimState& Out) const;

	int32 Loaded() const { return Magazine + (Chamber == EHunterChamber::Live ? 1 : 0); }
	int32 Capacity() const;
	bool CanSprint() const { return Phase == EHunterRiflePhase::Ready || Phase == EHunterRiflePhase::BoltOpen || Phase == EHunterRiflePhase::Inspect; }
	bool ReadyToFire() const { return Phase == EHunterRiflePhase::Ready && Chamber == EHunterChamber::Live && bCocked; }
	EHunterRiflePhase GetPhase() const { return Phase; }
	EHunterChamber GetChamber() const { return Chamber; }
	int32 GetMagazine() const { return Magazine; }
	float Aim() const { return AimLin; }                // linear time 0..1
	bool Raising() const { return bAimWas; }
	/** bolt work shakes the rifle, 0..1 */
	float Disturbance() const;

	// book keeping: Taken - Returned == Loaded + InHand + Fired - Start   (tests)
	int32 Taken = 0, Returned = 0, Fired = 0, Start = 0;
	bool HasCartridgeInHand() const { return bInHand; }

private:
	void Go(EHunterRiflePhase P, float Length);
	void Event(EHunterRifleEvent E) { if (OnEvent) OnEvent(E); }
	void OnPhaseEnd(const FWish& W);
	bool HasRoom() const { return Loaded() + (bInHand ? 1 : 0) < Capacity(); }

	EHunterRiflePhase Phase = EHunterRiflePhase::Ready;
	EHunterChamber Chamber = EHunterChamber::Live;
	float T = 0.f, Len = 0.f, Dwell = 0.f;
	int32 Magazine = 3, LoadQueue = 0;
	bool bCocked = true, bInHand = false, bCaught = false, bFeeding = false, bLoadMode = false, bMark = false, bFireWas = false, bFireEdge = false, bCloseWish = false, bAimWas = false;
	float AimLin = 0.f, SprintBlend = 0.f, LowerBlend = 0.f, WorkBlend = 0.f, LoadBlend = 0.f, InspectBlend = 0.f, TriggerPos = 0.f;
};
