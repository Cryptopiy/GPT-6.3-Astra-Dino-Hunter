#pragma once
// DSP of the sound team: spatializer (own audio plugin), convolution echo of a place, output stage. See Docs/SOUND_RUNTIME.md
#include "CoreMinimal.h"
#include "Sound/SoundEffectSubmix.h"
#include "DinoSoundDsp.generated.h"

class USoundSubmix;

/** Which impulse response of Content/Data/audio_ir.bin a reverb submix uses. */
USTRUCT()
struct FDinoEchoSettings
{
	GENERATED_BODY()
	UPROPERTY() int32 Place = 0;   // 0 forest, 1 meadow, 2 lake
};

class FDinoEcho : public FSoundEffectSubmix
{
public:
	FDinoEcho();
	virtual ~FDinoEcho();
	virtual void Init(const FSoundEffectSubmixInitData& InData) override;
	virtual void OnProcessAudio(const FSoundEffectSubmixInputData& In, FSoundEffectSubmixOutputData& Out) override;
	virtual void OnPresetChanged() override;
private:
	void Build();
	static constexpr int32 Block = 512;
	int32 Place = 0, Fill = 0, SilentFrames = 1 << 28, TailFrames = 0;
	bool bBuilt = false;
	TUniquePtr<class IDinoConvolver> Conv;
	Audio::FAlignedFloatBuffer InMono, OutL, OutR;
};

UCLASS()
class UDinoEchoPreset : public USoundEffectSubmixPreset
{
	GENERATED_BODY()
public:
	EFFECT_PRESET_METHODS(DinoEcho)
	virtual FColor GetPresetColor() const override { return FColor::Green; }
	UPROPERTY() FDinoEchoSettings Settings;
};

USTRUCT()
struct FDinoOutSettings
{
	GENERATED_BODY()
	UPROPERTY() float MakeupDb = 6.f;
	UPROPERTY() float CeilingDb = -1.f;
};

/** Make-up gain and a look-ahead limiter: whatever happens in the scene, the output never clips. */
class FDinoOut : public FSoundEffectSubmix
{
public:
	virtual void Init(const FSoundEffectSubmixInitData& InData) override;
	virtual void OnProcessAudio(const FSoundEffectSubmixInputData& In, FSoundEffectSubmixOutputData& Out) override;
	virtual void OnPresetChanged() override;
private:
	static constexpr int32 N = 240;            // 5 ms at 48 kHz
	float Makeup = 2.f, Ceiling = 0.89f, Release = 0.9998f, Env = 1.f;
	double Sum = N;
	float Delay[8][N];
	float Box[N];
	float MinVal[N * 2]; int64 MinPos[N * 2]; int32 Head = 0, Tail = 0;
	int64 Pos = 0;
};

UCLASS()
class UDinoOutPreset : public USoundEffectSubmixPreset
{
	GENERATED_BODY()
public:
	EFFECT_PRESET_METHODS(DinoOut)
	virtual FColor GetPresetColor() const override { return FColor::Orange; }
	UPROPERTY() FDinoOutSettings Settings;
};

/** The bus everything goes through, made once per process: Echo[3] -> Out -> main. */
struct FDinoBuses
{
	USoundSubmix* Out = nullptr;
	USoundSubmix* Echo[3] = {};
	static FDinoBuses& Get(class FAudioDevice* Device);
};
