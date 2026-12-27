// Flow of the game: main menu, normal play, camp, saving, and the scenes of the command line (TASK.md section 5).
// A scene only sets the start: hour, weather, season, places of the hunter and of the animals. Then everybody lives.
#pragma once

#include "CoreMinimal.h"
#include "DinoLaunchParams.h"
#include "DinoTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoStage.h"
#include "DinoDirector.generated.h"

class ADinoCamera;
class ADinoAnimal;
class ADinoHunterCharacter;
class ADinoPlayerController;
class SDinoRoot;
struct FDinoUse;

enum class EDinoFlow : uint8 { Loading, Menu, Play, Scene };
enum class EDinoPanel : uint8 { None, Main, Pause, Settings, Keys, Rest, Journal };

UCLASS()
class DINOHUNTER_API UDinoDirector : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoDirector* Get(const UObject* WorldContext);
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableWhenPaused() const override { return true; }
	virtual TStatId GetStatId() const override;

	EDinoFlow Flow() const { return FlowNow; }
	EDinoPanel Panel() const { return PanelNow; }
	ADinoHunterCharacter* Hunter() const { return HunterPtr.Get(); }
	ADinoCamera* Cam() const { return CameraActor; }
	const FDinoLaunchParams& Params() const { return P; }
	/** Seconds since the scene or the game was let go, -1 before. */
	float SceneTime() const { return Rolling ? SceneT : -1.f; }
	bool HudAllowed() const { return P.bHUD && !bResting; }
	float Black() const;                       // full-screen fade 0..1
	bool IsBulletView() const { return bBulletView; }
	bool IsTrophyView() const { return bTrophyView; }
	ADinoAnimal* InspectedAnimal() const;
	float InspectionTime() const { return TrophyT; }
	float LoadingProgress() const { return LoadProgress; }
	const FString& Banner() const { return BannerText; }

	/** The recorder sets this before the first tick: the director prepares the scene, fires OnSceneReady and waits for Roll(). */
	bool bHoldRoll = false;
	/** The recorder ends the run itself. */
	bool bRecorderOwnsExit = false;
	FSimpleMulticastDelegate OnSceneReady;
	FSimpleMulticastDelegate OnRoll;
	FSimpleMulticastDelegate OnSceneEnd;       // -Seconds has passed
	void Roll();

	// Keys and buttons
	void KeyMenu();
	void KeyJournal();
	void KeyHints();
	void FrameReport(const FString& Name);
	bool HintsShown() const { return bHintsShown; }
	void ShowPanel(EDinoPanel New);
	void PanelBack();
	void StartNewGame();
	void ContinueGame();
	void ToMainMenu();
	void Quit();
	void StartRest(float Hour, EDinoWeather Weather, EDinoSeason Season);

	/** Places of the camp near this point. The camp marks its fire and book with the tags CampFire and CampJournal. */
	bool CampSpots(const FVector& Near, FVector& Fire, FVector& Book);

	/** The start of a command-line scene, for tests and the log. */
	FString Summary;

private:
	void FindHunter();
	void PlaceForRecorder();
	void PrepareScene();
	void ScoutObservation();
	void PrepareMenu();
	void PlaceHunter(EDinoPlace Place, float DistanceM);
	void SetWind(const FVector& FromAnimalsTo, const FVector& Animals);
	void StartPlay(bool bNew);
	void FillValley(class UDinoSave* Save, bool bNew);
	void SpawnCamera();
	void UseCamera(bool bOutside, float Blend = 0.f);
	void TickLoading(float Dt);
	void TickScene(float Dt);
	void TickShowcase(float Dt);
	void TickTimelapse(float Dt);
	void TickCameras(float Dt);
	void TickRest(float Dt);
	void TickTrophy(float Dt);
	void TickSnap(float Dt);
	void NextAct();
	void HandleUse(const FDinoUse& Use);
	void HandleDeath();
	void HandleShot(uint32 Id);
	void HandleEntry(EDinoSpecies S);
	void HandleBook();
	void SitByFire(bool bChoices = false);
	ADinoAnimal* PickSubject() const;
	bool WorldReady() const;
	FTransform ViewFrame(EDinoPlace Place) const;

	FDinoLaunchParams P;
	EDinoFlow FlowNow = EDinoFlow::Loading;
	EDinoPanel PanelNow = EDinoPanel::None;
	EDinoPanel PanelBefore = EDinoPanel::None;
	EDinoPlace PlaceNow = EDinoPlace::Lake;
	FRandomStream Rng;
	bool Rolling = false, bHintsShown = false, bPrepared = false, bEnded = false;
	float SceneT = 0.f;
	bool bFrameStats = false;
	double LastFrameWall = 0.;
	TArray<float> FrameMillis;
	FVector PartMillis = FVector::ZeroVector;
	FVector4 LateMillis = FVector4(0., 0., 0., 0.);
	int32 ReadyFrames = 0, LoadFrames = 0;
	bool bScouted = false;
	int32 StagedFlash = 0;
	float NextFlash = 3.2f;
	FDinoStage Stage;                  // composed start of a -Event=
	void StageFlash();
	uint32 PeakPrecompiles = 1;
	float LoadProgress = 0.f;
	double LoadStart = 0.0;
	float FadeNow = 1.f, FadeGoal = 1.f, FadeSpeed = 1.f;
	TFunction<void()> AtBlack;
	FString BannerText;
	float BannerLeft = 0.f;
	FVector HunterStart = FVector::ZeroVector;
	float HunterYaw = 0.f;

	UPROPERTY(Transient) TObjectPtr<ADinoCamera> CameraActor;
	UPROPERTY(Transient) TObjectPtr<ADinoAnimal> Model;
	TWeakObjectPtr<ADinoHunterCharacter> HunterPtr;
	TSharedPtr<SDinoRoot> Root;
	bool bOutsideView = false;

	// Showcase
	FVector ShowOpen = FVector::ZeroVector, ShowShore = FVector::ZeroVector;
	float ShowHeading = 0.f, ShowDrinkYaw = 0.f, ShowStationYaw = 0.f;
	bool bShowWater = false;
	int32 ActIndex = -1;
	float ActT = 0.f, ActLen = 0.f;
	int32 ActCuts = 0;

	// Rest
	bool bResting = false;
	float RestT = 0.f, RestLen = 0.f;
	FVector FirePos = FVector::ZeroVector, BookPos = FVector::ZeroVector;
	bool bFireFound = false, bBookFound = false;
	double CampScan = -100.0;

	// Trophy
	bool bTrophyView = false;
	float TrophyT = 0.f, BookT = 0.f;
	TWeakObjectPtr<ADinoAnimal> TrophyAnimal;

	// Bullet
	bool bBulletView = false;
	uint32 BulletShot = 0;
	double LastBulletView = -1000.0;
	TArray<TWeakObjectPtr<ADinoAnimal>> Slowed;
	void RestoreFlight();
	void EndBullet();

	// Timelapse
	float LapseLen = 30.f;
	int32 LapseStage = 0;

	// -Snap=folder [-SnapEvery=s] : pictures of a running scene with the interface
	FString SnapDir;
	float SnapEvery = 0.f, SnapNext = 0.f;
	int32 SnapIndex = 0;
	FDelegateHandle EntryHandle, BookHandle, ActiveHandle;
};
