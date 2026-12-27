// Built-in film recorder: -Record=Clips/name writes exact 60 fps video with synchronous sound and time-coded events.
//
// A clip run goes through these stages, one engine tick = one video frame = 800 sound samples all the time:
//   Loading   the reserve builds itself, shaders and packages finish. Do not place animals yet.
//   Preroll   OnPlace was fired: put the player and the animals into the world. The world lives for a fixed number of ticks,
//             so poses, springs, particles and exposure settle and every run with the same seed is the same.
//   Holding   the game is paused (time stands still), the picture goes on converging until all textures are loaded.
//   Rolling   OnRoll was fired: frame 0 of the clip. The autoplayer and the scene start here.
//   Done      the file is being closed, the process exits.
// Without -Record the stage is Off and MayPlace() / MayPlay() are always true.
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/EngineSubsystem.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoRecorder.generated.h"

UENUM()
enum class EDinoRecStage : uint8 { Off, Loading, Preroll, Holding, Rolling, Done };

UCLASS()
class DINOHUNTER_API UDinoRecorderSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoRecorderSubsystem* Get(const UObject* WorldContext);

	EDinoRecStage Stage() const;
	bool MayPlace() const { return Stage() == EDinoRecStage::Off || Stage() >= EDinoRecStage::Preroll; }
	bool MayPlay() const { return Stage() == EDinoRecStage::Off || Stage() >= EDinoRecStage::Rolling; }
	/** Number of the video frame of the current tick, -1 before the first one. */
	int64 Frame() const;
	/** The current tick becomes the last frame. Needed only by scenes that end earlier than -Seconds. */
	void RequestStop();

	/** Both fire at the beginning of a world tick, before any actor ticks. */
	FSimpleMulticastDelegate OnPlace;
	FSimpleMulticastDelegate OnRoll;

	/** Folder that relative paths of launch parameters are based on: the game folder, never the current directory. */
	static FString GameRoot();
	static FString ResolvePath(const FString& Path);

	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game; }
};

/** Prepares the engine for a clip before the first map is loaded: quality variables, offline sound. */
UCLASS()
class UDinoRecorderBoot : public UEngineSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
};
