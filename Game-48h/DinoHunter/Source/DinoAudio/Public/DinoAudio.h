// All sound goes through this subsystem. Names are file names from Assets/audio without extension and variant number:
// "shot", "bolt_open", "impact_flesh"... (list: Docs/status/audio.md). A missing sound is logged once and ignored.
// Levels are physical: every sound knows its sound pressure level at 1 m; distance, air, wood and hills do the rest.
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinoAudio.generated.h"

class UAudioComponent;
class USoundSubmix;
class USoundWave;
class USoundEffectSubmixPreset;
struct FDinoAmbience;
struct FDinoAudioTest;
struct FDinoNoise;

UENUM()
enum class EDinoCall : uint8 { Contact, Alarm, Threat, Attack, Pain, Death, Breath, Sniff, Chew, Drink, Young, Count UMETA(Hidden) };

UENUM()
enum class EDinoSoundGroup : uint8 { Master, Weapon, Animals, Steps, Ambience, Interface, Music, Count UMETA(Hidden) };

/** One name of the bank with its variants. */
struct FDinoSound
{
	FName Name;
	EDinoSoundGroup Group = EDinoSoundGroup::Ambience;
	bool bLoop = false, bTail = false;
	float Spl = 70.f;                 // dB at 1 m
	float Var = 1.f;                  // random level, dB
	float Ref = 1.f;                  // size of the source, m
	float Verb = 1.f;
	float MidHz = 1000.f;             // half of the energy lies below
	TArray<float> Lu;                 // loudness of each file, dBFS (K-weighted, 0.2 s)
	TArray<float> Seconds;
	TArray<TArray<uint8>> Envelope;   // voices only: 15 values a second, 0..255
	TArray<int32> Waves;              // index into UDinoAudioSubsystem::Waves
	TArray<int32> Bag;
	int32 Last = -1;
};

/** A sound that is being played. */
struct FDinoVoice
{
	int32 Comp = -1;                  // index into UDinoAudioSubsystem::Pool, -1: free
	FDinoSound* S = nullptr;
	int32 Variant = 0;
	FVector Pos = FVector::ZeroVector;
	TWeakObjectPtr<AActor> Follow;
	bool b2D = false, bLoop = false;
	int32 Key = 0;                    // loops: who drives it
	float SourceDb = 0.f;             // at 1 m; loops: at the listener
	float Pitch = 1.f;
	double Start = 0.0, End = 0.0;
	float BlockDb = 0.f, BlockTarget = 0.f, BlockHz = 20000.f, Wood = 0.f;
	double NextCheck = 0.0;
	float Gain = 0.f, Cut = 20000.f, Send = 0.f;
	float FadeOut = -1.f;             // seconds left
	float HeardDb = 0.f;              // level at the ear after all losses
	uint32 Touched = 0;
};

UCLASS()
class DINOAUDIO_API UDinoAudioSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static UDinoAudioSubsystem* Get(const UObject* WorldContext);

	/** One-shot in the world. Random variant, distance, air absorption, occlusion by terrain and forest, delay by the speed of sound. */
	void PlayAt(FName Sound, const FVector& Pos, float Volume = 1.f, float Pitch = 1.f);
	/** One-shot at the listener: rifle handling, breath, interface. Play2D("shot") is the whole shot of the hunter, see PlayShot. */
	void Play2D(FName Sound, float Volume = 1.f, float Pitch = 1.f);
	/** Voice of an animal. Size scales pitch (1 adult, below 0.55 the voice of the young); the sound follows the actor. Returns its length in seconds. */
	float PlayCall(EDinoSpecies Species, EDinoCall Call, AActor* Source, float Size = 1.f, float Volume = 1.f);
	/** Foot fall. MassKg selects the weight layer. */
	void PlayStep(EDinoSurface Surface, float MassKg, const FVector& Pos, float Speed01);
	/** The forest falls silent (0) or sings normally (1): used before the tyrannosaur arrives. */
	void SetLifeLevel(float Target, float Seconds);
	float LifeLevel() const { return FMath::Min(Life, ShotLife); }

	/** Feet of the hunter: 0..0.33 slow, ..0.66 walk, above run. */
	void PlayHunterStep(EDinoSurface Surface, float Speed01);
	/** The hunter's own shot: body of the shot, echoes of the place, dull hearing for some seconds, silence of the birds for minutes. */
	void PlayShot(const FVector& Muzzle, const FVector& Dir);
	/** Every frame by the player: breath and heart beat play by themselves. */
	void SetBreathing(float Exertion01, bool bHolding, float BreathLeft01);
	/** Camp fire and tent. Level 0 switches off. */
	void SetFire(const FVector& Pos, float Level01);
	void SetTent(const FVector& Pos, bool bOn = true);
	/** Loudness of the voice of this animal right now, 0..1: for jaw, throat and chest. */
	float CallLevel(const AActor* Source) const;
	/** Stops the voice of an animal (it was shot, it starts another call). */
	void StopCall(const AActor* Source, float FadeSeconds = 0.08f);
	/** Settings, linear 0..1. */
	void SetGroupVolume(EDinoSoundGroup Group, float Volume);
	float GroupVolume(EDinoSoundGroup Group) const { return Groups[(int32)Group]; }
	/** The quiet evening of the main menu (0 off, 1 on); nature goes down meanwhile. */
	void SetMenu(float Level01) { MenuTarget = Level01; }

	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type Type) const override { return Type == EWorldType::Game || Type == EWorldType::PIE; }

private:
	friend struct FDinoAmbience;
	friend struct FDinoAudioTest;

	struct FPending
	{
		double Time = 0.0;
		FDinoSound* S = nullptr;
		FVector Pos = FVector::ZeroVector;
		TWeakObjectPtr<AActor> Follow;
		float Volume = 1.f, Pitch = 1.f;
		int32 Variant = -1;
		bool b2D = false;
	};

	void Setup();
	void LoadBank();
	void MakeReverb();
	FDinoSound* Find(FName Name);
	int32 Pick(FDinoSound& S);
	void Schedule(FDinoSound* S, const FVector& Pos, float Volume, float Pitch, AActor* Follow = nullptr, double ExtraDelay = 0.0, int32 Variant = -1);
	int32 StartVoice(FDinoSound& S, int32 Variant, const FVector& Pos, bool b2D, bool bLoop, float SourceDb, float Pitch, AActor* Follow);
	void StopVoice(int32 Index);
	void UpdateListener();
	void UpdatePlace(float Dt);
	void UpdateVoice(FDinoVoice& V, float Dt, bool bFirst);
	void CheckPath(FDinoVoice& V) const;
	void UpdateHunter(float Dt);
	/** Loop with a level given at the ear in dB SPL. Call it every tick; it starts and stops by itself. */
	void Loop(int32 Key, FName Name, const FVector& Pos, float Db, float CutHz = 20000.f, float Send = 0.f, bool b2D = false, float Pitch = 1.f);
	void HandleNoise(const FDinoNoise& N);
	void HandleLightning(FVector Pos, float Power);
	void Startle(float Hold, float Return, float Down);
	double Now() const;

	UPROPERTY(Transient) TArray<TObjectPtr<USoundWave>> Waves;
	UPROPERTY(Transient) TArray<TObjectPtr<UAudioComponent>> Pool;
	UPROPERTY(Transient) TObjectPtr<USoundSubmix> MainMix;
	UPROPERTY(Transient) TArray<TObjectPtr<USoundSubmix>> VerbMix;       // forest, valley, lake
	UPROPERTY(Transient) TArray<TObjectPtr<USoundEffectSubmixPreset>> Presets;

	TMap<FName, TUniquePtr<FDinoSound>> Bank;
	TSet<FName> Missing;
	TArray<FString> WavePaths;
	TArray<FDinoVoice> Voices;
	TArray<FPending> Pending;
	TMap<int32, int32> LoopVoice;      // key -> voice
	TSharedPtr<FDinoAmbience> Ambience;
	TSharedPtr<FDinoAudioTest> Test;
	FRandomStream Rng;

	bool bReady = false, bAudible = false;
	uint32 TickNo = 0;
	FVector Ear = FVector::ZeroVector, EarFwd = FVector::ForwardVector, EarRight = FVector::RightVector;
	float Place[3] = { 0.f, 1.f, 0.f };                                  // weights: forest, valley, lake
	float Closed = 0.f;                                                    // crown cover around the listener
	double NextPlace = 0.0;
	float LoudDb = 0.f;                                                    // what the ear is dazed by, dB SPL
	float Groups[(int32)EDinoSoundGroup::Count] = { 1, 1, 1, 1, 1, 1, 1 };
	float Life = 1.f, LifeTarget = 1.f, LifeRate = 1.f;
	float ShotLife = 1.f, ShotHold = 0.f, ShotRate = 1.f / 240.f;
	double LastOwnShot = -100.0;
	float Exertion = 0.f, BreathLeft = 1.f;
	bool bHolding = false, bWasHolding = false;
	double NextBreath = 0.0, NextBeat = 0.0;
	int32 BreathPhase = 0;
	double BreathTouched = -100.0;
	float FireLevel = 0.f;
	FVector FirePos = FVector::ZeroVector, TentPos = FVector::ZeroVector;
	bool bTent = false;
	float Menu = 0.f, MenuTarget = 0.f;
};
