#pragma once
// Holds the drawing components of the effects of one world, and the simulation of the solid pieces.
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Fx/DinoFx.h"
#include "DinoFxActor.generated.h"

class UInstancedStaticMeshComponent;
class UDinoSpriteComponent;

struct FDinoPiece
{
	FVector P; FVector3f V; FQuat4f Q; FVector3f Spin; float Size; float Age, Life; FVector Floor; FVector3f FloorN; float Drag, Flutter, Seed; bool bRest = false; bool bLive = false;
};

struct FDinoSwarm { const void* Key = nullptr; FVector C, E; int32 Want = 0; };

UCLASS(NotPlaceable, Transient)
class DINOHUNTER_API ADinoFxActor : public AActor
{
	GENERATED_BODY()
public:
	ADinoFxActor();
	void Setup();
	void AddPiece(EDinoDebris Type, const FDinoPiece& P, const FLinearColor& Tint, float Cell);
	void Simulate(float Dt, const FVector& Wind, FRandomStream& R);
	void Clear();
	int32 NumPieces() const;

	UPROPERTY() TObjectPtr<UDinoSpriteComponent> Sprites;
	UPROPERTY() TArray<TObjectPtr<UInstancedStaticMeshComponent>> Meshes;
	TArray<FDinoSwarm> Swarms;

private:
	struct FPool { TArray<FDinoPiece> Items; int32 Next = 0; int32 Live = 0; bool bDirty = false; };
	FPool Pools[int32(EDinoDebris::Count)];
	struct FFlyState { const void* Key; FVector P, Target; FVector3f V; float Timer; bool bSit; float Seed; };
	TArray<FFlyState> Flies;
	void SimulateFlies(float Dt, const FVector& Wind, FRandomStream& R);
	bool bReady = false;
};
