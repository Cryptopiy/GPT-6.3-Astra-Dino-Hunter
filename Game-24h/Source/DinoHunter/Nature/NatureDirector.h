#pragma once
// Owns every component of sky, light, air and falling water. Spawned by UNatureSubsystem. Owner: nature team.
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Capture/DinoSceneParams.h"
#include "Nature/NatureTypes.h"
#include "NatureDirector.generated.h"

class UNatureSubsystem;
class UDirectionalLightComponent;
class USkyAtmosphereComponent;
class UVolumetricCloudComponent;
class USkyLightComponent;
class UExponentialHeightFogComponent;
class UPostProcessComponent;
class UStaticMeshComponent;
class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;

UCLASS()
class DINOHUNTER_API ANatureDirector : public AActor
{
	GENERATED_BODY()
public:
	ANatureDirector();

	/** File with mist floor height, mist amount and crown cover, relative to Content (Scripts/ue/nature_map.py writes it). */
	UPROPERTY(EditAnywhere, Category = Nature) FString NatureMap = TEXT("Data/nature_map.bin");
	/** Start values for the editor and for maps opened without command line parameters. */
	UPROPERTY(EditAnywhere, Category = Nature) float Hour = 9.f;
	UPROPERTY(EditAnywhere, Category = Nature) EDinoWeather Weather = EDinoWeather::Clear;
	UPROPERTY(EditAnywhere, Category = Nature) float Season = 1.45f;

	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UDirectionalLightComponent> Sun;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UDirectionalLightComponent> Moon;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UDirectionalLightComponent> FlashLight;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<USkyAtmosphereComponent> Atmosphere;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UVolumetricCloudComponent> Clouds;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<USkyLightComponent> SkyLight;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UExponentialHeightFogComponent> Fog;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UPostProcessComponent> Post;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> SkyDome;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> Mist;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> RainNear;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> RainFar;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> Splashes;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> SnowNear;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> SnowFar;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> Motes;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UStaticMeshComponent> Leaves;
	UPROPERTY(VisibleAnywhere, Category = Nature) TObjectPtr<UInstancedStaticMeshComponent> Bolt;

	/** Editor pictures: set the state of this world and apply it at once. SeasonIn 0..4. */
	UFUNCTION(BlueprintCallable, Category = Nature) void Preview(float HourIn, EDinoWeather WeatherIn, float SeasonIn);
	/** Exposure the scene is photographed at before the slow local adaptation (EV100). */
	UFUNCTION(BlueprintPure, Category = Nature) float GetTargetEV() const { return TargetEV; }

	void Apply(UNatureSubsystem& N);
	void BuildBolt(const FNatureStrike& S);

	virtual void PostRegisterAllComponents() override;
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	UPROPERTY(Transient) TMap<TObjectPtr<UPrimitiveComponent>, TObjectPtr<UMaterialInstanceDynamic>> Mids;
	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> CloudMid;
	bool bAssets = false;
	float TargetEV = 13.f;
	FVector RainTravel = FVector::ZeroVector, SnowTravel = FVector::ZeroVector, MoteTravel = FVector::ZeroVector, LeafTravel = FVector::ZeroVector;
	double LastFx = -1;
	FVector LastCam = FVector::ZeroVector; float Shade = 0.f, LastEV = -1000.f, Hurry = 0.f; bool bHurried = false;

	void LoadAssets();
	UStaticMeshComponent* MakeFx(const TCHAR* Name);
	UMaterialInstanceDynamic* Mid(UPrimitiveComponent* C);
};
