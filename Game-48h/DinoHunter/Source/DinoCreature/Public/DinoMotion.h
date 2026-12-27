// Contract between the mind of an animal (what it wants) and its body (how it moves).
// The mind fills FDinoMotionCommand every think step; the body returns FDinoMotionState every frame.
// Nothing here is a scripted animation: the body solver plants feet on the real ground and blends acts over the gait.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"

/** Things a body can do besides walking. An act may last (Graze) or finish by itself (RearUp, Call, Attack). */
enum class EDinoAct : uint8
{
	None,
	Graze,        // head to the ground or to a bush, bites, chews
	Drink,        // muzzle to the water, swallows with the head raised
	LookAround,   // slow scanning with pauses
	Sniff,        // nose high (scent in the air) or low (reading a track), ActStrength: 1 high, 0 low
	Alert,        // freezes, raises the head, one foot may stay lifted
	RearUp,       // stands on the hind legs (Parasaurolophus) or stretches up
	Call,         // voice; the jaw, throat and ribs follow ActStrength
	Threat,       // head shake, snort, broadside display, tail raised
	PawGround,    // scrapes the ground before a charge
	Attack,       // the species' own strike: gore, bite, kick, head butt, tail club; ActTarget is the point
	Shake,        // shakes off water or snow
	Scratch,
	Eat,          // at a carcass
	LieDown, Sleep, GetUp,
	Flinch,       // short reaction to a hit or a very loud noise
	Stumble,
	Count
};

struct FDinoMotionCommand
{
	FVector MoveDir = FVector::ZeroVector;   // world, unit length, zero = stand
	float SpeedMS = 0.f;                     // desired ground speed; the body chooses the gait
	bool bFaceTarget = false;                // turn on the spot toward FaceYawDeg even while standing or side-stepping
	float FaceYawDeg = 0.f;
	float Urgency = 0.2f;                    // 0 lazy .. 1 panic: acceleration and turn rate

	EDinoAct Act = EDinoAct::None;
	float ActStrength = 1.f;
	FVector ActTarget = FVector::ZeroVector;

	FVector LookAt = FVector::ZeroVector;
	float LookWeight = 0.f;                  // head and eyes follow LookAt
	float HeadRaise = 0.f;                   // -1 to the ground .. 0 neutral .. 1 as high as possible
	float SidePressure = 0.f;               // signed effort against a neighbouring flank, right positive
	float Crouch = 0.f;                      // stalking, squeezing under branches
	float Tension = 0.f;                     // 0 relaxed .. 1 alarmed: breathing, tail, blinking, muscle tone
};

/** A foot has just taken the weight. */
struct FDinoFootfall
{
	int32 Leg = 0;                           // 0 HL, 1 HR, 2 FL, 3 FR
	FVector Pos = FVector::ZeroVector;
	float YawDeg = 0.f;
	float Impact = 1.f;                      // 1 = normal walk load
	EDinoSurface Surface = EDinoSurface::Grass;
};

struct FDinoMotionState
{
	FVector Pos = FVector::ZeroVector;       // ground point under the pelvis
	float YawDeg = 0.f;
	FVector Velocity = FVector::ZeroVector;
	float SpeedMS = 0.f;
	EDinoAct Act = EDinoAct::None;
	float ActTime = 0.f;
	bool bActDone = false;                   // the act has finished by itself
	bool bStrikeFrame = false;               // true on the frame when an Attack can hurt
	bool bBlocked = false;                   // could not move as asked
	bool bDown = false;                      // lying, falling or dead
	FVector HeadPos = FVector::ZeroVector;
	FVector HeadDir = FVector::ForwardVector;
	FVector EyePos = FVector::ZeroVector;
	TArray<FDinoFootfall, TInlineAllocator<4>> Footfalls;  // of this frame
};
