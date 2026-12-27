#pragma once
// Playback of our synthesised sounds. Owner: sound team (this is the agreed interface, keep the signatures). How to use: Docs/SOUND_RUNTIME.md
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DinoTypes.h"
#include "DinoSound.generated.h"

class UAudioComponent;
class USoundWave;
class ADinosaur;
class FDinoSoundWorld;
struct FDinoNoiseEvent;

/** What an animal wants to say. Species that lack a sound fall back to the nearest one. */
UENUM(BlueprintType)
enum class EDinoVoice : uint8 { Idle, Contact, Alarm, Threat, Attack, Pain, Dying, Young, Flock };

/** State of the hunter's body, refreshed by the pawn every tick. The subsystem makes breath, heart and cloth from it. */
struct FDinoHunterBody
{
	float HeartBpm = 70.f;
	float Exhaustion = 0.f;      // 0 rested .. 1 after a long sprint
	bool bHoldingBreath = false;
	bool bAiming = false;
	float SpeedMs = 0.f;
	float BrushDensity = 0.f;    // 0..1 plants touching the hunter right now (ADinoGroundCover::CoverDensityAt)
	bool bActive = true;         // false: no pawn, dead, free camera
};

USTRUCT()
struct FDinoSoundDef
{
	GENERATED_BODY()
	FName Name;
	UPROPERTY() TArray<TObjectPtr<USoundWave>> Waves;
	TArray<FString> Paths;
	TArray<float> Lufs, Seconds;
	float Db = 60.f;             // level at 1 m
	float Radius = 0.3f;         // size of the source, m: no louder when nearer
	float Wet = -27.f;           // echo of the place, dB against the direct sound at 1 m; < -90 none
	uint8 Prio = 5;              // 0 rare and important .. 9
	uint8 Kind = 0;              // see EDinoSoundKind in the cpp
	bool bLoop = false, bStereo = false;
	int32 Last = -1;
	FName Far;                   // variant recorded far away
	float FarFrom = 0.f;         // m
};

USTRUCT()
struct FDinoSoundActive
{
	GENERATED_BODY()
	UPROPERTY() TObjectPtr<UAudioComponent> C;
	int32 Def = -1, Wave = 0;
	FVector Pos = FVector::ZeroVector;
	TWeakObjectPtr<AActor> Follow; FVector Offset = FVector::ZeroVector; bool bFollows = false;
	float L0 = 60.f, Pitch = 1.f, Trim = 0.f;
	bool b2D = false, bPlaced = false;   // bPlaced: L0 is already the level at the ear, Pos only gives the direction
	float PlaceDist = 10.f;              // m, for bPlaced
	bool bStarted = false, bStopping = false;
	double At = 0, End = 0;              // game seconds
	float Loss = 0, LossTo = 0, Cover = 0, Fade = 1.f, FadeTo = 1.f, FadeRate = 20.f, Out = -120.f;
	int32 Key = 0;                       // loops owned by the subsystem
	float Smooth = 0.f; int32 Seen = 0; double Quiet = 0;
	int32 Order = 0;
	float Own = 1.f;                          // gain set from outside by SetVolumeMultiplier on the component (the camp fire burning down)
	float SentVol = -1, SentFc = -1, SentEcho[3] = { 0, 0, 0 };
};

UCLASS()
class DINOHUNTER_API UDinoSoundSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	UDinoSoundSubsystem();
	UDinoSoundSubsystem(FVTableHelper& Helper);
	~UDinoSoundSubsystem();
	static UDinoSoundSubsystem* Get(const UObject* WorldContext);

	/** Plays a random variant of Source_Assets/audio/<Name>_NN.wav (imported to /Game/Audio) at a place in the world.
	 *  Distance, vegetation, wind, the echo of forest or lake are handled inside. LoudnessDb = level at 1 m, 0 = the default of that sound.
	 *  The component belongs to the subsystem (volume, filter, position are driven every tick); Stop() or FadeOut() it freely. Null if inaudible or unknown. */
	UAudioComponent* Play(FName Name, const FVector& Location, float LoudnessDb = 0.f, float Pitch = 1.f, AActor* AttachTo = nullptr);
	/** In the hunter's head: breath, heartbeat, rifle handling, interface. */
	UAudioComponent* Play2D(FName Name, float Volume = 1.f, float Pitch = 1.f);
	/** Small life falls silent around a big predator or after a shot: 0 normal .. 1 silence, fades by itself. */
	void Hush(const FVector& Location, float RadiusCm, float Amount, float Seconds);
	/** Current level in dB of the background at a point (wind, rain, water): used by animal hearing too. */
	float BackgroundDb(const FVector& Location) const;

	// ---- whole events, prefer these --------------------------------------------------------------------------------
	/** Same as Play / Play2D, Delay seconds from now. For marks in an animation: delay = mark time - current time. */
	UAudioComponent* PlayIn(float Delay, FName Name, const FVector& Location, float LoudnessDb = 0.f, float Pitch = 1.f, AActor* AttachTo = nullptr);
	UAudioComponent* Play2DIn(float Delay, FName Name, float Volume = 1.f, float Pitch = 1.f);
	/** The whole shot: blast, tail of the place, ringing ears near the muzzle; the distant report with its delay and the supersonic crack elsewhere. Hushes the small life. */
	void Shot(const FVector& Muzzle, const FVector& Direction);
	/** Bullet strikes: Flesh, Bone, Armour, Wood, Rock, Water, everything else earth. Sound delay is added inside. */
	void BulletHit(EDinoSurface Surface, const FVector& Location);
	/** One step of the hunter. Stance 0 standing, 1 crouched, 2 prone. */
	void HunterStep(EDinoSurface Surface, const FVector& Location, float SpeedMs, int32 Stance = 0);
	void HunterLand(EDinoSurface Surface, const FVector& Location, float FallMs);
	/** One foot of an animal. Impact 1 = normal walk, 2 = running, 3 = landing. */
	void AnimalStep(float MassKg, EDinoSurface Surface, const FVector& Location, float Impact = 1.f);
	/** Voice of an animal with its own pitch (size, age, individual). Returns the length in seconds for the mouth. Excitement 0..1. */
	float Voice(ADinosaur* Animal, EDinoVoice What, float Excitement = 0.5f);
	/** Body comes down. */
	void BodyFall(float MassKg, const FVector& Location);
	void SetHunterBody(const FDinoHunterBody& Body) { Hunter = Body; bHunterGiven = true; }

	/** How silent the small life is at a point, 0..1. */
	float HushAt(const FVector& Location) const;
	/** Menu, death, sleeping: everything except interface and music fades to Volume within Seconds. */
	void SetWorldVolume(float Volume, float Seconds);
	/** Level at 1 m in the table, 0 if there is no such sound. */
	float DefaultDb(FName Name) const;
	bool Has(FName Name) const { return Index.Contains(Name); }

	/** The level scale: dB SPL at the ear -> LUFS of the mix. One curve for everything (Docs/SOUND_RUNTIME.md). */
	static float Loudness(float Spl);

	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;
	virtual bool DoesSupportWorldType(const EWorldType::Type T) const override { return T == EWorldType::Game || T == EWorldType::PIE; }
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoSoundSubsystem, STATGROUP_Tickables); }

private:
	friend class UDinoSoundTest;
	UPROPERTY() TArray<FDinoSoundDef> Defs;
	UPROPERTY() TArray<FDinoSoundActive> Active;
	TMap<FName, int32> Index;
	TSet<FName> Missing;
	TUniquePtr<FDinoSoundWorld> World;
	bool bReady = false, bHunterGiven = false, bOnlyAsked = false;   // bOnlyAsked: tests without ambience
	double Now = 0, LastShot = -10;
	int32 Counter = 0, Order = 0;

	FVector Ear = FVector::ZeroVector, EarFwd = FVector::ForwardVector, EarRight = FVector::RightVector;
	bool bEarKnown = false;
	struct FPlace { float Forest = 1, Meadow = 0, Lake = 0; };
	FPlace EarPlace;
	FPlace PlaceOf(const struct FDinoSoundZone& Z) const;

	struct FHush { FVector P; float R, A, Hold; double T0; };
	TArray<FHush> Hushes;
	float Deaf = 0.f;                  // dB the ears lost by a near shot, comes back
	float WorldVol = 1.f, WorldVolTo = 1.f, WorldVolRate = 1.f;

	FDinoHunterBody Hunter;
	float BeatIn = 0, ClothIn = 0, BrushIn = 0; bool bHeld = false; float HeldFor = 0;

	struct FAnimalState { TWeakObjectPtr<ADinosaur> A; FVector Last = FVector::ZeroVector; float Brush = 0; bool bInit = false; int32 Key = 0; };
	TArray<FAnimalState> Animals; int32 AnimalKeys = 0; float AnimalClock = 0, AnimalScan = 0;

	// ambience
	FRandomStream LifeRng;
	int32 LifeCount = 0;
	FVector2D WaterSide = FVector2D(1, 0);
	struct FWaterEar { FVector P = FVector::ZeroVector; float D = 0, Db = 0; bool bInit = false; };
	FWaterEar WaterEar[4][2];
	bool bWaterInit = false;
	int32 Frame = 0;

	void LoadTable();
	int32 PickWave(FDinoSoundDef& D);
	UAudioComponent* Start(int32 Def, const FVector& Location, float L0, float Pitch, AActor* AttachTo, bool b2D, bool bPlaced, float Delay, int32 Key = 0);
	void Drive(FDinoSoundActive& V, float Dt);
	/** Keeps a loop alive for this tick at a level at the ear; loops not kept fade out. */
	void Loop(int32 Key, FName Name, float DbAtEar, const FVector& Direction, float DistanceM = 10.f, float Tau = 0.6f, bool b2D = false);
	void LoopAt(int32 Key, FName Name, float Db1m, AActor* On, const FVector& Pos, float Tau = 0.4f);
	void Ambience(float Dt);
	void SmallLife(float Dt);
	void HunterSounds(float Dt);
	void AnimalSounds(float Dt);
	void OnNoise(const FDinoNoiseEvent& E);
	void ReadEar();
	FDelegateHandle NoiseHandle;
};
