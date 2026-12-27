#pragma once
// How an animal feels: result of the wound model, read by AI, animation and sound.
#include "CoreMinimal.h"
#include "Core/DinoTypes.h"

struct FDinoCondition
{
	float Blood = 1.f;            // part of the blood volume left (death near 0.55)
	float LossPerSecond = 0.f;    // part of the blood volume per second, all wounds
	float ExternalMlPerS = 0.f;   // what runs out onto the skin and the ground
	float Lungs = 1.f;            // working part of the lungs
	float Heart = 1.f;            // pumping power
	float Reserve = 1.f;          // oxygen and strength left; 0 = collapse
	float Pain = 0.f;             // 0..1, fades
	float Speed = 1.f;            // highest possible speed as part of the healthy one
	float Senses = 1.f;           // alertness, falls with weakness
	float Effort = 0.f;           // breathing effort 0..1
	float HeadLow = 0.f;          // 0..1 the head sinks
	float Limp[4] = {0, 0, 0, 0}; // HL HR FL FR: 0 sound .. 1 cannot be used
	bool bGurgle = false;         // blood in the airways: gurgling breath, pink froth
	bool bWantsToLie = false;     // weak: would lie down in cover if it feels unobserved
	bool bCannotRise = false;     // broken back: down, still alive
	bool bDead = false;
	bool bDropped = false;        // fell where it stood (brain, upper spine)
	float SinceHit = 1e9f;        // seconds since the last hit
	EDinoOrgan Worst = EDinoOrgan::None;
};
