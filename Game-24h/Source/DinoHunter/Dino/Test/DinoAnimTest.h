#pragma once
// Test stand of the animal movement inside the game: -DinoAnimTest=<scenario.json> builds an analytic ground, light and camera, runs the script,
// writes pictures and a .pose file with the bone transforms the engine really used. Started by Scripts/dinoanim/game_test.py. Format: Docs/DINO_ANIM.md
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoAnimTest.generated.h"

struct FDinoAnimTestData;

UCLASS()
class UDinoAnimTest : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	UDinoAnimTest(); virtual ~UDinoAnimTest() override; UDinoAnimTest(FVTableHelper& Helper);
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& World) override;
	virtual void Tick(float Dt) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoAnimTest, STATGROUP_Tickables); }
	virtual void Deinitialize() override;
private:
	TUniquePtr<FDinoAnimTestData> D;
};
