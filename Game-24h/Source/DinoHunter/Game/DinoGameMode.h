#pragma once
// Starts the game: a person's hunt with menu, or the scene asked for on the command line. Owner: coordinator. Docs/GAME.md
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "Capture/DinoSceneParams.h"
#include "DinoGameMode.generated.h"

class ADinoHunterPawn;
class ADinoShowcase;

UCLASS()
class DINOHUNTER_API ADinoGameMode : public AGameModeBase
{
	GENERATED_BODY()
public:
	ADinoGameMode();
	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual void RestartPlayer(AController* NewPlayer) override;
	virtual void StartPlay() override;
	virtual void Tick(float Dt) override;

	/** The world is loaded, planted and lit; animals live. */
	bool IsReady() const { return Stage >= EStage::Running; }
	ADinoHunterPawn* Hunter() const { return Pawn; }

private:
	enum class EStage : uint8 { Loading, Settling, Running };
	EStage Stage = EStage::Loading;
	float StageTime = 0.f, RealTime = 0.f, SettlingAt = 0.f;
	double StartedAt = 0.0;
	UPROPERTY() TObjectPtr<ADinoHunterPawn> Pawn;
	UPROPERTY() TObjectPtr<ADinoShowcase> Showcase;
	UPROPERTY() TArray<TObjectPtr<ADinoShowcase>> SetAnimals;
	UPROPERTY() TArray<TObjectPtr<AActor>> SetThings;
	UPROPERTY() TObjectPtr<class ADinoForest> SetForest;

	void SetNature();
	void Wire();
	bool WorldReady(FString& Why) const;
	void Begin();
	void BeginAnimals();
	void StartHunt();
	/** -Scene=Showcase -Set=name: a composed picture from Content/Data/sets.json: place, light, camera, animals with their actions, with or without the rifle. */
	bool BeginSet();
public:
	/** The set of this name, also in the middle of the game (console: dino.Set name). What the last set brought goes away. -SetFile=path reads another file than Content/Data/sets.json. */
	bool PlaySet(const FString& Name);
private:
	/** plants, logs, stones, prints, fires, wetness of a staged scene */
	void DressSet(const class FJsonObject& J);
	void QuitToTitle();
	void LapseTick(float Dt);
	float LapseT = -1.f; int32 LapseStep = 0;
	bool bHuntStarted = false, bFirstHunt = true;
};
