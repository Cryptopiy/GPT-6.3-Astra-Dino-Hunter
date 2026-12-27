#pragma once
// Thin calls into other areas, implemented in DinoAILinks.cpp only.
#include "CoreMinimal.h"
#include "AI/DinoAIBody.h"
#include "Dino/Dinosaur.h"
class FDinoMind;
namespace DinoAILinks
{
	FDinoIndividual MakeIndividual(EDinoSpecies S, int32 Id, bool bCalf, FRandomStream& R);
	TUniquePtr<IDinoBody> ActorBody(ADinosaur* D, const FDinoMindParams& P);
	void Voice(ADinosaur* D, FName Name, float Db, bool bAlarm);
	void Eat(ADinosaur* D, float Kg);
	void Attack(ADinosaur* D, FName Weapon, AActor* Victim);
	void EndAttack(ADinosaur* D);
	void BindHit(ADinosaur* D, TFunction<void(AActor*, float)> Fn);
	/** Puts the actor somewhere at once, motion included. */
	void Place(AActor* A, const FVector& P, float Yaw);
	/** What an animal has just decided, for events.json: only things a viewer could see, only near the hunter or by the hunters among them. */
	void Tell(const FDinoMind& M, const TCHAR* Type, const FString& Text, float ManM);
	void Hush(const UObject* Ctx, const FVector& P, float RadiusCm, float Amount, float Seconds);
}
