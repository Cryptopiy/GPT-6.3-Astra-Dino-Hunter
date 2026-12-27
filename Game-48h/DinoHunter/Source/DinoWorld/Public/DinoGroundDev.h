// Developer checks of the ground, switched on from the command line only:
//   -TestTerrain            compares the landscape collision with FDinoWorldMap and exits (code 0 = within 2 cm)
//   -GroundDev              plain sun, sky and fog that follow DinoEnv, for ground pictures while ADinoSky is switched off (-NoSky)
//   -TestTracks=<file.f16>  fills RT_Tracks with a raw 2048 x 2048 RGBA16f picture; -TrackWin=X,Y,Size (cm) places it
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoGroundDev.generated.h"

class UDirectionalLightComponent;
class USkyLightComponent;

UCLASS()
class DINOWORLD_API UDinoGroundDev : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

private:
	void BuildLight();
	void LoadTracks(const FString& File);
	void TestTerrain();
	int32 Frame = 0;
	bool bTest = false;
	FVector TrackWin = FVector::ZeroVector;
	UPROPERTY(Transient) TObjectPtr<UDirectionalLightComponent> Sun;
	UPROPERTY(Transient) TObjectPtr<class UTextureRenderTarget2D> Tracks;
};
