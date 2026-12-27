#pragma once
// Terminal ballistics: the way of a soft point bullet through a posed animal. Pure function, no world. See Docs/DINO_BODY.md.
#include "CoreMinimal.h"
#include "Dino/DinoBodyModel.h"

struct FDinoShotInput
{
	FVector3f A = FVector3f::ZeroVector, Dir = FVector3f(1, 0, 0);   // component space, Dir unit
	float Length = 1000.f;                   // the entry must be nearer than this (component units)
	float Speed = 800.f;                     // m/s
	float BulletKg = 0.0117f;
	float RealScale = 1.f;                   // cm of the world per component unit
	float AnimalKg = 1000.f;
	int32 Seed = 0;
};

struct FDinoSkinPoint
{
	float T = 0.f; int32 Tri = -1; FName Bone; int32 BoneIndex = 0; uint8 Kind = 0;
	FVector3f Pos = FVector3f::ZeroVector, Normal = FVector3f(0, 0, 1);            // component space
	FVector3f BindPos = FVector3f::ZeroVector, BindNormal = FVector3f(0, 0, 1);
};

struct FDinoOrganDamage { EDinoOrgan Organ = EDinoOrgan::None; FName Name, Bone; float Energy = 0.f /*J*/, Length = 0.f /*real cm*/; bool bNear = false; };

struct FDinoShotResult
{
	bool bHit = false, bExit = false, bArmourStop = false, bRicochet = false;
	FDinoSkinPoint Entry, Exit;
	FVector3f OutDir = FVector3f(1, 0, 0); float OutSpeed = 0.f;    // after the exit or the ricochet
	TArray<FDinoShotSegment> Path;                                   // bind space cm
	TArray<FDinoOrganDamage> Damage;
	float EnergyIn = 0.f, EnergyOut = 0.f, Depth = 0.f;              // J, J, real cm inside the body
	const FDinoOrganDamage* Find(EDinoOrgan O) const { return Damage.FindByPredicate([O](const FDinoOrganDamage& D) { return D.Organ == O && !D.bNear; }); }
};

namespace DinoBallistics
{
	/** How much further a bullet gets in a giant than in an elk: so one good shot kills any species (design rule). */
	DINOHUNTER_API float BodyScale(float AnimalKg);
	DINOHUNTER_API bool Trace(const FDinoBodyModel& M, const TArray<FMatrix44f>& Skin, const FDinoPosedSkin& Posed, const FDinoShotInput& In, FDinoShotResult& Out);
}
