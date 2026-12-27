// Sun, moon, sky, clouds, fog, exposure, colour, rain and snow in the air, lightning. Reads UDinoEnvSubsystem every frame.
// How to use and tune: Docs/status/sky.md
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Tasks/Task.h"
#include "DinoSky.generated.h"

class UDirectionalLightComponent;
class UExponentialHeightFogComponent;
class UInstancedStaticMeshComponent;
class ULocalFogVolumeComponent;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UPostProcessComponent;
class USkyAtmosphereComponent;
class USkyLightComponent;
class UStaticMeshComponent;
class UTexture2D;
class UVolumetricCloudComponent;
struct FDinoEnvState;

/** Play: about 60 fps on an RTX 5070 at 2560x1440. Record: slower than real time, for the film. */
enum class EDinoQuality : uint8 { Play, Record };

UCLASS(NotPlaceable)
class DINOWORLD_API ADinoSky : public AActor
{
	GENERATED_BODY()
public:
	ADinoSky();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaTime) override;

	static ADinoSky* Get(const UObject* WorldContext);

	/** Sets scalability and every rendering cvar of the project. Call again after anything touched sg.* groups. */
	static void SetQuality(EDinoQuality Quality);
	static EDinoQuality GetQuality();

	/** The picture is exposed for this EV100. It comes from time, weather and canopy, never from the pixels: zooming cannot change it. */
	float ExposureEV() const { return EV; }
	/** Luminance that ends up at the given display brightness (0.18 = middle grey). For unlit things: smoke, sparks, interface in the world. */
	float NitsFor(float Display) const { return Display * FMath::Pow(2.f, EV); }
	/** Direction from the ground to the light that throws the shadows now (sun or moon). */
	FVector KeyLightDir() const { return KeyDir; }
	/** 0..1 how dense the crowns are above the camera, smoothed. */
	float CanopyAtCamera() const { return Canopy; }

private:
	struct FAirLayer
	{
		TObjectPtr<UStaticMeshComponent> Mesh;
		TObjectPtr<UMaterialInstanceDynamic> Mid;
		int32 Mode = 0;            // 0 rain, 1 snow, 2 leaves, 3 splashes
		FVector Box = FVector::OneVector;
		float WidthCm = 1.f, LengthCm = 1.f, Opacity = 1.f, Share = 1.f;
		FVector Offset[4] = {};    // integrated fall of four speed classes, wrapped to the box
	};
	struct FCoverData { FVector2D Origin; TArray<FLinearColor> Texels; };

	float Tune(const TCHAR* Name, float Default) const;
	void UpdateLights(const FDinoEnvState& S, float Dt);
	void UpdateClouds(const FDinoEnvState& S, float Dt);
	void UpdateFog(const FDinoEnvState& S, float Dt);
	void UpdateLook(const FDinoEnvState& S, float Dt);
	void UpdateAir(const FDinoEnvState& S, float Dt);
	void UpdateCover();
	void UpdateLightning(const FDinoEnvState& S, float Dt);
	void AddAirLayer(const TCHAR* Name, const TCHAR* Material, bool bFew, int32 Mode, const FVector& Box, float Width, float Length, float Opacity, float Share);
	void PlaceMist();
	void OnLightning(FVector Position, float Power);
	void Strike(const FVector& Ground, const FVector& Top, FRandomStream& R, float Radius, float Bright, int32 Depth);

	UPROPERTY() TObjectPtr<UDirectionalLightComponent> Sun;
	UPROPERTY() TObjectPtr<UDirectionalLightComponent> Moon;
	UPROPERTY() TObjectPtr<UDirectionalLightComponent> Glow;        // alpenglow on the peaks
	UPROPERTY() TObjectPtr<UDirectionalLightComponent> FlashLight;
	UPROPERTY() TObjectPtr<USkyLightComponent> SkyLight;
	UPROPERTY() TObjectPtr<USkyAtmosphereComponent> Atmo;
	UPROPERTY() TObjectPtr<UVolumetricCloudComponent> Cloud;
	UPROPERTY() TObjectPtr<UExponentialHeightFogComponent> Fog;
	UPROPERTY() TObjectPtr<UPostProcessComponent> Post;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Dome;
	UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> Bolt;
	UPROPERTY() TArray<TObjectPtr<ULocalFogVolumeComponent>> Mist;
	UPROPERTY() TArray<TObjectPtr<UObject>> Keep;                   // materials and meshes of the air layers
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> CloudMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> DomeMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> BoltMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> SunMask;
	UPROPERTY() TObjectPtr<UTexture2D> CoverTex;
	UPROPERTY() TObjectPtr<UTexture2D> LookTex;

	TArray<FAirLayer> Air;
	TArray<FVector> MistHome;
	TArray<float> MistSize;
	UE::Tasks::TTask<TSharedPtr<FCoverData>> CoverTask;
	bool bCoverBusy = false, bCoverValid = false;
	FVector2D CoverOrigin = FVector2D(1e12, 1e12);

	FVector Cam = FVector::ZeroVector, KeyDir = FVector::UpVector;
	FRotator CamRot = FRotator::ZeroRotator;
	float EV = 13.f, Canopy = 0.f, Woods = 0.f, SunLux = 0.f, GroundLux = 1000.f;
	float NightW = 0.f, MistW = 0.f, GlowW = 0.f, CloudGainNow = 1.f, SkyFill = 1.f;
	bool bMoonLeads = false, bFirst = true, bFast = false, bSunMasked = false;
	FVector2D CloudShift = FVector2D::ZeroVector;
	double CloudEvolve = 0.0, AirTime = 0.0;
	FVector StrikePos = FVector::ZeroVector;
	float StrikeAge = 100.f, FlashNow = 0.f, DeckKm = 1.5f;     // light of the stroke 0..1, base of the closed deck
	bool bFlashHeld = false, bCoarseShade = false;
	FDelegateHandle LightningHandle;
	int32 StrikeCount = 0;
	double NextMeterLog = 0.0;
};
