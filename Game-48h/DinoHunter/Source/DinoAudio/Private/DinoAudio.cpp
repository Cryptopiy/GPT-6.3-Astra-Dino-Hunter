#include "DinoAudio.h"
#include "DinoAmbience.h"
#include "DinoAudioTest.h"
#include "AudioDevice.h"
#include "AudioMixerDevice.h"
#include "AudioThread.h"
#include "Components/AudioComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoLaunchParams.h"
#include "DinoWorldMap.h"
#include "Dom/JsonObject.h"
#include "EffectConvolutionReverb.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/WorldSettings.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Sound/SoundSubmix.h"
#include "Sound/SoundWave.h"
#include "SubmixEffects/AudioMixerSubmixEffectDynamicsProcessor.h"
#include "SubmixEffects/SubmixEffectConvolutionReverb.h"
#include "UObject/UObjectGlobals.h"

namespace
{
	// The offline sound device of UE 5.8 (used by every recording) reports two channels but lists eight loudspeakers.
	// The mixer then drops the direction map of every sound of the world, and a clip has no steps, animals, birds or water.
	// The lists are private members; an explicit instantiation may name them.
	template <typename FTag, typename FTag::FMember Member> struct TReach { friend typename FTag::FMember Reach(FTag) { return Member; } };
	struct FSpeakerAngles { using FMember = TArray<Audio::FChannelPositionInfo> Audio::FMixerDevice::*; friend FMember Reach(FSpeakerAngles); };
	struct FDeviceInfo { using FMember = Audio::FAudioPlatformDeviceInfo Audio::FMixerDevice::*; friend FMember Reach(FDeviceInfo); };
	template struct TReach<FSpeakerAngles, &Audio::FMixerDevice::DeviceChannelAzimuthPositions>;
	template struct TReach<FDeviceInfo, &Audio::FMixerDevice::PlatformInfo>;

	void RepairOfflineDevice(FAudioDevice* Device)
	{
		Audio::FMixerDevice* Mixer = static_cast<Audio::FMixerDevice*>(Device);
		Audio::IAudioMixerPlatformInterface* Platform = Mixer ? Mixer->GetAudioMixerPlatform() : nullptr;
		if (!Platform || !Platform->IsNonRealtime()) return;
		FAudioThread::RunCommandOnAudioThread([Mixer]()
		{
			Audio::FAudioPlatformDeviceInfo& Info = Mixer->*Reach(FDeviceInfo());
			if (Info.NumChannels != 2 || Info.OutputChannelArray.Num() == 2) return;
			Info.OutputChannelArray = { EAudioMixerChannel::FrontLeft, EAudioMixerChannel::FrontRight };
			(Mixer->*Reach(FSpeakerAngles())).RemoveAll([](const Audio::FChannelPositionInfo& P) { return P.Channel != EAudioMixerChannel::FrontLeft && P.Channel != EAudioMixerChannel::FrontRight; });
			UE_LOG(LogDino, Display, TEXT("Audio: offline device set to %d loudspeakers"), (Mixer->*Reach(FSpeakerAngles())).Num());
		});
	}

	constexpr float SpeedOfSound = 340.f;   // m/s
	constexpr int32 PoolSize = 84;

	// Physical levels span 140 dB, loudspeakers perhaps 45: the ear and the film need a gentle compression.
	TAutoConsoleVariable<float> CvarSlope(TEXT("dino.Audio.Slope"), 0.62f, TEXT("Output dB per dB of sound pressure"));
	TAutoConsoleVariable<float> CvarRef(TEXT("dino.Audio.Ref"), -18.f, TEXT("Output loudness (LUFS) of a sound with 70 dB SPL at the ear"));
	TAutoConsoleVariable<float> CvarQuiet(TEXT("dino.Audio.Quiet"), 0.36f, TEXT("The same for the quiet sounds, 18..55 dB: wind, birds, water, leaves underfoot"));
	TAutoConsoleVariable<float> CvarVerb(TEXT("dino.Audio.Reverb"), 1.f, TEXT("Reverberation, 1 = natural"));
	TAutoConsoleVariable<int32> CvarFlat(TEXT("dino.Audio.Flat"), 0, TEXT("1: sounds of the world without direction"));
	TAutoConsoleVariable<int32> CvarDebug(TEXT("dino.Audio.Debug"), 0, TEXT("1: log every started sound"));

	const TCHAR* CallNames[] = { TEXT("contact"), TEXT("alarm"), TEXT("threat"), TEXT("attack"), TEXT("pain"), TEXT("death"), TEXT("breath"), TEXT("sniff"), TEXT("chew"), TEXT("drink"), TEXT("young") };

	/** Output loudness of a sound with L dB at the ear. A quiet wood stays audible on a loudspeaker (the ear outdoors
	    hears 25 dB easily, a film at that level is silent); below 18 dB a sound sinks away quickly. */
	float Loudness(float L)
	{
		const float Slope = CvarSlope.GetValueOnGameThread(), Quiet = CvarQuiet.GetValueOnGameThread();
		const float Loud = CvarRef.GetValueOnGameThread() + Slope * (FMath::Max(L, 55.f) - 70.f);
		return Loud - Quiet * FMath::Max(0.f, 55.f - FMath::Max(L, 18.f)) - 1.3f * FMath::Max(0.f, 18.f - L);
	}

	/** The ear is nearly deaf for faint low tones (ISO 226): steps of a herd half a kilometre away must not hum like a ship.
	    Voices are left alone: their overtones carry them. */
	float Heard(float L, float MidHz, bool bVoice)
	{
		const float Octaves = FMath::Clamp(FMath::Log2(160.f / FMath::Max(MidHz, 20.f)), 0.f, 2.3f);
		return bVoice ? L : L - Octaves * 13.f * FMath::Clamp((90.f - L) / 50.f, 0.f, 1.f);
	}

	/** Losses in dB per metre at f kHz: air at 12 C and 70 % humidity, and leaves and trunks (ISO 9613). */
	float AirLoss(float K) { return 0.0035f * FMath::Pow(K, 1.55f); }
	float WoodLoss(float K) { return 0.05f * FMath::Pow(K, 0.35f); }

	/** The frequency that has lost 7 dB on the way: the cut-off of the low-pass. */
	float CutFor(float Metres, float WoodMetres)
	{
		float Lo = 0.12f, Hi = 20.f;
		if (Metres * AirLoss(Hi) + WoodMetres * WoodLoss(Hi) < 7.f) return 20000.f;
		for (int32 i = 0; i < 12; ++i)
		{
			const float M = FMath::Sqrt(Lo * Hi);
			(Metres * AirLoss(M) + WoodMetres * (WoodLoss(M) - WoodLoss(0.12f)) < 7.f ? Lo : Hi) = M;
		}
		return Lo * 1000.f;
	}
}

UDinoAudioSubsystem* UDinoAudioSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoAudioSubsystem>() : nullptr;
}

TStatId UDinoAudioSubsystem::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoAudioSubsystem, STATGROUP_Tickables); }
double UDinoAudioSubsystem::Now() const { return GetWorld()->GetTimeSeconds(); }

// ---------- start

void UDinoAudioSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	Setup();
}

void UDinoAudioSubsystem::Setup()
{
	if (bReady) return;
	bReady = true;
	Rng.Initialize(FDinoLaunchParams::Get().Seed * 104729 + 71);
	LoadBank();
	bAudible = GetWorld()->GetAudioDeviceRaw() != nullptr && Bank.Num() > 0;
	if (UDinoEventSubsystem* E = GetWorld()->GetSubsystem<UDinoEventSubsystem>()) E->OnNoise.AddUObject(this, &UDinoAudioSubsystem::HandleNoise);
	if (UDinoEnvSubsystem* E = GetWorld()->GetSubsystem<UDinoEnvSubsystem>()) E->OnLightning.AddUObject(this, &UDinoAudioSubsystem::HandleLightning);
	if (bAudible)
	{
		RepairOfflineDevice(GetWorld()->GetAudioDeviceRaw());
		MakeReverb();
		Voices.SetNum(PoolSize);
		for (int32 i = 0; i < PoolSize; ++i)
		{
			UAudioComponent* C = NewObject<UAudioComponent>(GetWorld()->GetWorldSettings());
			C->bAutoDestroy = false;
			C->bAutoActivate = false;
			C->bAllowSpatialization = true;
			C->bOverrideAttenuation = true;
			// Level, air and occlusion are computed here; the engine only places the sound between the loudspeakers.
			C->AttenuationOverrides.bAttenuate = false;
			C->AttenuationOverrides.bAttenuateWithLPF = false;
			C->AttenuationOverrides.bSpatialize = true;
			C->AttenuationOverrides.bEnableListenerFocus = false;
			C->AttenuationOverrides.bEnableOcclusion = false;
			C->AttenuationOverrides.bEnableReverbSend = false;
			C->AttenuationOverrides.bEnablePriorityAttenuation = false;
			C->bEnableLowPassFilter = true;
			C->LowPassFilterFrequency = 20000.f;
			C->RegisterComponentWithWorld(GetWorld());
			Pool.Add(C);
		}
	}
	Ambience = MakeShared<FDinoAmbience>(*this);
	if (FDinoAudioTest::IsRequested()) Test = MakeShared<FDinoAudioTest>(*this);
	UE_LOG(LogDino, Display, TEXT("Audio: %d sounds, %d files, %s"), Bank.Num(), Waves.Num(), bAudible ? TEXT("on") : TEXT("no audio device"));
}

void UDinoAudioSubsystem::Deinitialize()
{
	Test.Reset();
	Ambience.Reset();
	FAudioDevice* Dev = GetWorld() ? GetWorld()->GetAudioDeviceRaw() : nullptr;
	for (UAudioComponent* C : Pool) if (C) C->Stop();
	if (Dev)
	{
		for (USoundSubmix* M : VerbMix) if (M) Dev->UnregisterSoundSubmix(M, false);
		if (MainMix) Dev->UnregisterSoundSubmix(MainMix, false);
	}
	Super::Deinitialize();
}

void UDinoAudioSubsystem::LoadBank()
{
	FString Text;
	const FString File = FPaths::ProjectContentDir() / TEXT("DinoData/audio_bank.json");
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *File) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root)
	{
		UE_LOG(LogDino, Error, TEXT("Audio: cannot read %s"), *File);
		return;
	}
	const UEnum* GroupEnum = StaticEnum<EDinoSoundGroup>();
	for (const auto& KV : Root->GetObjectField(TEXT("sounds"))->Values)
	{
		const TSharedPtr<FJsonObject> J = KV.Value->AsObject();
		TUniquePtr<FDinoSound> S = MakeUnique<FDinoSound>();
		const FString Name(KV.Key);
		S->Name = FName(*Name);
		const int64 G = GroupEnum->GetValueByNameString(J->GetStringField(TEXT("group")));
		S->Group = G == INDEX_NONE ? EDinoSoundGroup::Ambience : (EDinoSoundGroup)G;
		const FString Kind = J->GetStringField(TEXT("kind"));
		S->bLoop = Kind == TEXT("loop");
		S->bTail = Kind == TEXT("tail");
		S->Spl = J->GetNumberField(TEXT("spl"));
		S->Var = J->GetNumberField(TEXT("var"));
		S->Ref = J->GetNumberField(TEXT("ref"));
		S->Verb = J->GetNumberField(TEXT("verb"));
		S->MidHz = J->GetNumberField(TEXT("mid"));
		for (const auto& V : J->GetArrayField(TEXT("lu"))) S->Lu.Add(V->AsNumber());
		for (const auto& V : J->GetArrayField(TEXT("sec"))) S->Seconds.Add(V->AsNumber());
		const TArray<TSharedPtr<FJsonValue>>* Env = nullptr;
		if (J->TryGetArrayField(TEXT("env"), Env))
		{
			for (const auto& V : *Env)
			{
				TArray<uint8>& E = S->Envelope.AddDefaulted_GetRef();
				for (TCHAR Ch : V->AsString()) E.Add((uint8)(FParse::HexDigit(Ch) * 17));
			}
		}
		for (int32 i = 0; i < S->Lu.Num(); ++i)
		{
			S->Waves.Add(WavePaths.Num());
			const FString Asset = FString::Printf(TEXT("%s_%02d"), *Name, i + 1);
			WavePaths.Add(FString::Printf(TEXT("/Game/Audio/%s.%s"), *Asset, *Asset));
		}
		Bank.Add(S->Name, MoveTemp(S));
	}
	Waves.SetNum(WavePaths.Num());
	if (!GetWorld()->GetAudioDeviceRaw()) return;
	// Everything small enough stays in memory; loading goes on in the background, whatever is needed earlier is loaded at once.
	for (int32 i = 0; i < WavePaths.Num(); ++i)
	{
		const FString Package = FPackageName::ObjectPathToPackageName(WavePaths[i]);
		TWeakObjectPtr<UDinoAudioSubsystem> Self(this);
		LoadPackageAsync(Package, FLoadPackageAsyncDelegate::CreateLambda([Self, i](const FName&, UPackage*, EAsyncLoadingResult::Type R)
		{
			if (UDinoAudioSubsystem* A = Self.Get()) if (R == EAsyncLoadingResult::Succeeded && !A->Waves[i]) A->Waves[i] = FindObject<USoundWave>(nullptr, *A->WavePaths[i]);
		}));
	}
}

void UDinoAudioSubsystem::MakeReverb()
{
	FAudioDevice* Dev = GetWorld()->GetAudioDeviceRaw();
	MainMix = NewObject<USoundSubmix>(this, TEXT("DinoMain"));
	MainMix->ParentSubmix = &Dev->GetMainSubmixObject();
	// Only the very loudest moments touch this limiter.
	USubmixEffectDynamicsProcessorPreset* Lim = NewObject<USubmixEffectDynamicsProcessorPreset>(this);
	FSubmixEffectDynamicsProcessorSettings L;
	L.DynamicsProcessorType = ESubmixEffectDynamicsProcessorType::Limiter;
	L.PeakMode = ESubmixEffectDynamicsPeakMode::Peak;
	L.LinkMode = ESubmixEffectDynamicsChannelLinkMode::Peak;
	L.ThresholdDb = -2.f;
	L.LookAheadMsec = 3.f;
	L.AttackTimeMsec = 1.f;
	L.ReleaseTimeMsec = 140.f;
	L.KneeBandwidthDb = 3.f;
	Lim->SetSettings(L);
	Presets.Add(Lim);
	MainMix->SubmixEffectChain.Add(Lim);
	Dev->RegisterSoundSubmix(MainMix, true);

	const TCHAR* Names[3] = { TEXT("forest"), TEXT("valley"), TEXT("lake") };
	for (const TCHAR* Name : Names)
	{
		TArray<uint8> Raw;
		const FString File = FPaths::ProjectContentDir() / FString::Printf(TEXT("DinoData/ir_%s.f32"), Name);
		USoundSubmix* M = NewObject<USoundSubmix>(this, *FString::Printf(TEXT("DinoVerb_%s"), Name));
		M->ParentSubmix = MainMix;
		if (FFileHelper::LoadFileToArray(Raw, *File))
		{
			UAudioImpulseResponse* Ir = NewObject<UAudioImpulseResponse>(this);
			Ir->ImpulseResponse.SetNumUninitialized(Raw.Num() / 4);
			FMemory::Memcpy(Ir->ImpulseResponse.GetData(), Raw.GetData(), Ir->ImpulseResponse.Num() * 4);
			Ir->NumChannels = 2;
			Ir->SampleRate = 48000;
			Ir->NormalizationVolumeDb = 0.f;
			USubmixEffectConvolutionReverbPreset* P = NewObject<USubmixEffectConvolutionReverbPreset>(this);
			P->BlockSize = ESubmixEffectConvolutionReverbBlockSize::BlockSize1024;
			P->bEnableHardwareAcceleration = true;
			FSubmixEffectConvolutionReverbSettings S;
			S.WetVolumeDb = 0.f;
			S.DryVolumeDb = -96.f;
			S.bBypass = false;
			S.bMixInputChannelFormatToImpulseResponseFormat = true;
			S.bMixReverbOutputToOutputChannelFormat = true;
			P->SetSettings(S);
			P->SetImpulseResponse(Ir);
			Presets.Add(P);
			M->SubmixEffectChain.Add(P);
		}
		else UE_LOG(LogDino, Error, TEXT("Audio: no %s"), *File);
		Dev->RegisterSoundSubmix(M, true);
		VerbMix.Add(M);
	}
}

// ---------- bank

FDinoSound* UDinoAudioSubsystem::Find(FName Name)
{
	if (TUniquePtr<FDinoSound>* S = Bank.Find(Name)) return S->Get();
	if (!Missing.Contains(Name))
	{
		Missing.Add(Name);
		UE_LOG(LogDino, Warning, TEXT("Audio: no sound '%s'"), *Name.ToString());
	}
	return nullptr;
}

/** Every variant once before any comes again, and never the same twice. */
int32 UDinoAudioSubsystem::Pick(FDinoSound& S)
{
	if (S.Lu.Num() < 2) return 0;
	if (!S.Bag.Num())
	{
		for (int32 i = 0; i < S.Lu.Num(); ++i) S.Bag.Add(i);
		for (int32 i = S.Bag.Num() - 1; i > 0; --i) S.Bag.Swap(i, Rng.RandRange(0, i));
		if (S.Bag.Last() == S.Last) S.Bag.Swap(0, S.Bag.Num() - 1);
	}
	S.Last = S.Bag.Pop(EAllowShrinking::No);
	return S.Last;
}

// ---------- playing

void UDinoAudioSubsystem::Schedule(FDinoSound* S, const FVector& Pos, float Volume, float Pitch, AActor* Follow, double ExtraDelay, int32 Variant)
{
	if (!S || !bAudible || Volume <= 0.f) return;
	UpdateListener();
	const double D = FVector::Dist(Pos, Ear) / 100.0;
	if (Pending.Num() > 400) return;
	FPending P;
	P.Time = Now() + D / SpeedOfSound + ExtraDelay;
	P.S = S;
	P.Pos = Pos;
	P.Follow = Follow;
	P.Volume = Volume;
	P.Pitch = Pitch;
	P.Variant = Variant;
	Pending.Add(P);
}

void UDinoAudioSubsystem::PlayAt(FName Sound, const FVector& Pos, float Volume, float Pitch)
{
	static const FName Shot(TEXT("shot")), Mid(TEXT("shot_mid")), Far(TEXT("shot_far")), Open(TEXT("bolt_open")), Close(TEXT("bolt_close"));
	if (!bReady) Setup();
	if (Sound == Shot)
	{
		UpdateListener();
		const double D = FVector::Dist(Pos, Ear) / 100.0;
		if (D < 4.0) { PlayShot(Pos, EarFwd); return; }
		Sound = D < 130.0 ? Shot : D < 450.0 ? Mid : Far;
	}
	if (Sound == Open || Sound == Close)
	{
		Schedule(Find(Sound == Open ? TEXT("bolt_up") : TEXT("bolt_forward")), Pos, Volume, Pitch);
		Schedule(Find(Sound == Open ? TEXT("bolt_back") : TEXT("bolt_down")), Pos, Volume, Pitch, nullptr, Sound == Open ? 0.09 : 0.19);
		return;
	}
	Schedule(Find(Sound), Pos, Volume, Pitch);
}

void UDinoAudioSubsystem::Play2D(FName Sound, float Volume, float Pitch)
{
	static const FName Shot(TEXT("shot")), Open(TEXT("bolt_open")), Close(TEXT("bolt_close"));
	if (!bReady) Setup();
	if (Sound == Shot) { UpdateListener(); PlayShot(Ear, EarFwd); return; }
	if (Sound == Open || Sound == Close)
	{
		Play2D(Sound == Open ? TEXT("bolt_up") : TEXT("bolt_forward"), Volume, Pitch);
		if (FDinoSound* S = Find(Sound == Open ? TEXT("bolt_back") : TEXT("bolt_down")); S && bAudible)
		{
			FPending P;
			P.Time = Now() + (Sound == Open ? 0.09 : 0.19);
			P.S = S;
			P.Volume = Volume;
			P.Pitch = Pitch;
			P.b2D = true;
			Pending.Add(P);
		}
		return;
	}
	FDinoSound* S = Find(Sound);
	if (!S || !bAudible) return;
	StartVoice(*S, Pick(*S), Ear, true, false, S->Spl + Rng.FRandRange(-S->Var, S->Var) + 20.f * FMath::LogX(10.f, FMath::Max(Volume, 1e-4f)), Pitch, nullptr);
}

void UDinoAudioSubsystem::PlayShot(const FVector& Muzzle, const FVector& Dir)
{
	if (!bReady) Setup();
	const double T = Now();
	if (T - LastOwnShot < 0.05) return;     // rifle and events may both report the same shot
	LastOwnShot = T;
	Startle(Rng.FRandRange(45.f, 80.f), 260.f, 0.4f);
	if (!bAudible) return;
	UpdateListener();
	UpdatePlace(10.f);
	static const FName Tails[3] = { TEXT("shot_tail_forest"), TEXT("shot_tail_valley"), TEXT("shot_tail_lake") };
	if (FDinoSound* S = Find(TEXT("shot"))) StartVoice(*S, Pick(*S), Ear, true, false, S->Spl, 1.f, nullptr);
	for (int32 i = 0; i < 3; ++i)
	{
		if (Place[i] < 0.12f) continue;
		if (FDinoSound* S = Find(Tails[i])) StartVoice(*S, Pick(*S), Ear, true, false, S->Spl + 10.f * FMath::LogX(10.f, Place[i]), 1.f, nullptr);
	}
	Play2D(TEXT("ear_ring"));
}

float UDinoAudioSubsystem::PlayCall(EDinoSpecies Species, EDinoCall Call, AActor* Source, float Size, float Volume)
{
	if (!bReady) Setup();
	if (!Source || (int32)Species >= Dino::NumSpecies || Call >= EDinoCall::Count) return 0.f;
	Size = FMath::Clamp(Size, 0.15f, 1.4f);
	const bool bVoice = Call <= EDinoCall::Death;
	EDinoCall C = Call;
	float Rel = Size;
	if (Size < 0.55f && (Call == EDinoCall::Contact || Call == EDinoCall::Alarm || Call == EDinoCall::Pain)) { C = EDinoCall::Young; Rel = Size / 0.4f; }
	else if (Call == EDinoCall::Young) Rel = FMath::Max(1.f, Size / 0.4f);
	const FString Name = FString::Printf(TEXT("call_%s_%s"), *FString(Dino::ToString(Species)).ToLower(), CallNames[(int32)C]);
	FDinoSound* S = Find(FName(*Name));
	if (!S) return 0.f;
	const int32 Variant = Pick(*S);
	// A longer tract sounds lower; each animal keeps its own small deviation.
	const float Own = 1.f + 0.035f * FMath::Sin((float)(GetTypeHash(Source->GetFName()) % 1000));
	const float Pitch = FMath::Clamp(FMath::Pow(Rel, -0.55f) * Own * Rng.FRandRange(0.98f, 1.02f), 0.6f, 1.9f);
	if (bVoice) StopCall(Source, 0.10f);
	Schedule(S, Source->GetActorLocation(), Volume * FMath::Pow(FMath::Min(Rel, 1.2f), 0.6f), Pitch, Source, 0.0, Variant);
	return S->Seconds[Variant] / Pitch;
}

void UDinoAudioSubsystem::StopCall(const AActor* Source, float Fade)
{
	for (FDinoVoice& V : Voices) if (V.Comp >= 0 && V.S->Envelope.Num() && V.Follow.Get() == Source && V.FadeOut < 0.f) V.FadeOut = Fade;
	Pending.RemoveAll([Source](const FPending& P) { return P.S->Envelope.Num() && P.Follow.Get() == Source; });
}

float UDinoAudioSubsystem::CallLevel(const AActor* Source) const
{
	float Best = 0.f;
	const double T = Now();
	for (const FDinoVoice& V : Voices)
	{
		if (V.Comp < 0 || !V.S->Envelope.IsValidIndex(V.Variant) || V.Follow.Get() != Source) continue;
		// The mouth moves at the animal's own time, not when the sound reaches us; the difference is ignored below 100 m.
		const TArray<uint8>& E = V.S->Envelope[V.Variant];
		const float X = (float)(T - V.Start) * V.Pitch * 15.f;
		const int32 I = FMath::FloorToInt(X);
		if (!E.IsValidIndex(I)) continue;
		Best = FMath::Max(Best, FMath::Lerp((float)E[I], (float)(E.IsValidIndex(I + 1) ? E[I + 1] : 0), X - I) / 255.f);
	}
	return Best;
}

void UDinoAudioSubsystem::PlayStep(EDinoSurface Surface, float MassKg, const FVector& Pos, float Speed01)
{
	if (!bReady) Setup();
	if (!bAudible) return;
	const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
	const TCHAR* Kind = TEXT("soil");
	switch (Surface)
	{
	case EDinoSurface::Mud: Kind = TEXT("mud"); break;
	case EDinoSurface::Grass: Kind = TEXT("grass"); break;
	case EDinoSurface::Gravel: case EDinoSurface::Rock: Kind = TEXT("gravel"); break;
	case EDinoSurface::Snow: Kind = TEXT("snow"); break;
	case EDinoSurface::ShallowWater: case EDinoSurface::DeepWater: Kind = TEXT("water"); break;
	default: break;
	}
	const bool bWater = Surface == EDinoSurface::ShallowWater || Surface == EDinoSurface::DeepWater;
	if (E.SnowCover > 0.45f && !bWater && Surface != EDinoSurface::Rock) Kind = TEXT("snow");
	else if (Surface == EDinoSurface::ForestFloor && E.Puddles > 0.6f && Rng.FRand() < 0.35f) Kind = TEXT("mud");
	static const int32 Classes[4] = { 80, 450, 3000, 8000 };
	int32 Best = 0;
	for (int32 i = 1; i < 4; ++i) if (FMath::Abs(FMath::Loge(MassKg / Classes[i])) < FMath::Abs(FMath::Loge(MassKg / Classes[Best]))) Best = i;
	const float Rel = FMath::Clamp(MassKg / Classes[Best], 0.2f, 3.f);
	const float Force = FMath::Pow(10.f, (-9.f + 13.f * FMath::Clamp(Speed01, 0.f, 1.f)) / 20.f) * FMath::Pow(Rel, 0.45f);
	Schedule(Find(FName(*FString::Printf(TEXT("tread_%d_%s"), Classes[Best], Kind))), Pos, Force, FMath::Pow(Rel, -0.13f) * Rng.FRandRange(0.94f, 1.06f));
}

void UDinoAudioSubsystem::PlayHunterStep(EDinoSurface Surface, float Speed01)
{
	if (!bReady) Setup();
	if (!bAudible) return;
	const FDinoEnvState& E = UDinoEnvSubsystem::State(this);
	const bool bWater = Surface == EDinoSurface::ShallowWater || Surface == EDinoSurface::DeepWater;
	if (E.SnowCover > 0.45f && !bWater && Surface != EDinoSurface::Rock && Surface != EDinoSurface::Wood) Surface = EDinoSurface::Snow;
	if (Surface == EDinoSurface::Flesh) Surface = EDinoSurface::Mud;
	if (Surface == EDinoSurface::Bone) Surface = EDinoSurface::Wood;
	const TCHAR* Gait = Speed01 < 0.33f ? TEXT("slow") : Speed01 < 0.66f ? TEXT("walk") : TEXT("run");
	const float In = FMath::Frac(FMath::Min(Speed01, 0.989f) * 3.f + 0.001f);
	UpdateListener();
	// Feet are half a metre ahead and below; left and right alternate slightly.
	const FVector Pos = Ear + FVector(EarFwd.X, EarFwd.Y, 0.f) * 35.f + EarRight * ((TickNo & 1) ? 14.f : -14.f) - FVector(0.f, 0.f, 150.f);
	Schedule(Find(FName(*FString::Printf(TEXT("step_%s_%s"), *FString(Dino::ToString(Surface)).ToLower(), Gait))), Pos, FMath::Pow(10.f, (In * 5.f - 3.f) / 20.f), Rng.FRandRange(0.95f, 1.05f));
}

int32 UDinoAudioSubsystem::StartVoice(FDinoSound& S, int32 Variant, const FVector& Pos, bool b2D, bool bLoop, float SourceDb, float Pitch, AActor* Follow)
{
	if (!bAudible) return INDEX_NONE;
	int32 Free = Voices.IndexOfByPredicate([](const FDinoVoice& V) { return V.Comp < 0; });
	if (Free == INDEX_NONE)
	{
		// Everything is busy: the quietest one-shot gives way.
		float Low = 1e9f;
		for (int32 i = 0; i < Voices.Num(); ++i) if (!Voices[i].bLoop && Voices[i].HeardDb < Low) { Low = Voices[i].HeardDb; Free = i; }
		if (Free == INDEX_NONE) return INDEX_NONE;
		StopVoice(Free);
	}
	const int32 W = S.Waves[Variant];
	if (!Waves[W]) Waves[W] = LoadObject<USoundWave>(nullptr, *WavePaths[W], nullptr, LOAD_NoWarn | LOAD_Quiet);
	USoundWave* Wave = Waves[W];
	if (!Wave)
	{
		if (!Missing.Contains(S.Name)) { Missing.Add(S.Name); UE_LOG(LogDino, Warning, TEXT("Audio: %s is not imported"), *WavePaths[W]); }
		return INDEX_NONE;
	}
	Wave->SoundSubmixObject = MainMix;
	FDinoVoice& V = Voices[Free];
	V = FDinoVoice();
	V.Comp = Free;
	V.S = &S;
	V.Variant = Variant;
	V.Pos = Pos;
	V.Follow = Follow;
	V.b2D = b2D;
	V.bLoop = bLoop;
	V.SourceDb = SourceDb;
	V.Pitch = FMath::Clamp(Pitch, 0.4f, 2.5f);
	V.Start = Now();
	V.End = bLoop ? 1e18 : V.Start + S.Seconds[Variant] / V.Pitch + 0.1;
	UAudioComponent* C = Pool[Free];
	C->Stop();
	C->SetSound(Wave);
	C->bAllowSpatialization = !b2D && CvarFlat.GetValueOnGameThread() == 0;
	C->bIsUISound = S.Group == EDinoSoundGroup::Interface || S.Group == EDinoSoundGroup::Music;
	C->bReverb = false;
	C->bOverridePriority = true;
	C->Priority = bLoop ? 60.f : S.Group == EDinoSoundGroup::Weapon ? 90.f : 50.f;
	C->PitchMultiplier = V.Pitch;
	UpdateVoice(V, 0.f, true);
	C->Play(bLoop ? Rng.FRandRange(0.f, S.Seconds[Variant] * 0.95f) : 0.f);
	if (CvarDebug.GetValueOnGameThread() > 0)
	{
		UE_LOG(LogDino, Display, TEXT("AUDIO %.2f %s_%02d %s dist %.0f m, at the ear %.0f dB, gain %.1f dB, cut %.0f Hz"), Now(), *S.Name.ToString(), Variant + 1, bLoop ? TEXT("loop") : b2D ? TEXT("2D") : TEXT("3D"),
			b2D ? 0.0 : FVector::Dist(V.Pos, Ear) / 100.0, V.HeardDb, 20.f * FMath::LogX(10.f, FMath::Max(1e-5f, V.Gain)), V.Cut);
	}
	return Free;
}

void UDinoAudioSubsystem::StopVoice(int32 I)
{
	if (!Voices.IsValidIndex(I) || Voices[I].Comp < 0) return;
	Pool[I]->Stop();
	if (Voices[I].bLoop) LoopVoice.Remove(Voices[I].Key);
	Voices[I].Comp = -1;
}

void UDinoAudioSubsystem::Loop(int32 Key, FName Name, const FVector& Pos, float Db, float CutHz, float Send, bool b2D, float Pitch)
{
	if (!bAudible) return;
	int32* Have = LoopVoice.Find(Key);
	if (!Have)
	{
		if (Db < 9.f) return;
		FDinoSound* S = Find(Name);
		if (!S) return;
		const int32 I = StartVoice(*S, 0, Pos, b2D, true, -40.f, Pitch, nullptr);    // fades in from silence
		if (I == INDEX_NONE) return;
		Voices[I].Key = Key;
		Have = &LoopVoice.Add(Key, I);
	}
	FDinoVoice& V = Voices[*Have];
	V.Pos = Pos;
	V.SourceDb = Db;
	V.BlockHz = CutHz;
	V.Send = Send;
	V.Touched = TickNo;
	if (FMath::Abs(V.Pitch - Pitch) > 0.004f)
	{
		V.Pitch = Pitch;
		Pool[V.Comp]->SetPitchMultiplier(Pitch);
	}
}

// ---------- the ear

void UDinoAudioSubsystem::UpdateListener()
{
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		FVector L, F, R;
		PC->GetAudioListenerPosition(L, F, R);
		if (!L.IsZero() || Ear.IsZero()) { Ear = L; EarFwd = F; EarRight = R; }
	}
}

void UDinoAudioSubsystem::UpdatePlace(float Dt)
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	if (!M.IsLoaded()) return;
	float Wood = 0.f, Water = 0.f;
	for (int32 i = 0; i < 16; ++i)
	{
		const float A = i * UE_TWO_PI / 16.f, R = (i & 1) ? 2600.f : 6500.f, RW = (i & 1) ? 9000.f : 20000.f;
		Wood += M.Canopy(Ear.X + FMath::Cos(A) * R, Ear.Y + FMath::Sin(A) * R) / 16.f;
		const double X = Ear.X + FMath::Cos(A) * RW, Y = Ear.Y + FMath::Sin(A) * RW;
		if (M.WaterDepth(X, Y) > 60.f && M.Flow(X, Y).SizeSquared() < 100.f) Water += 1.f / 16.f;
	}
	const float K = FMath::Clamp(Dt * 0.8f, 0.f, 1.f);
	Closed += (Wood - Closed) * K;
	const float F = FMath::SmoothStep(0.2f, 0.75f, Wood), L = (1.f - F) * FMath::SmoothStep(0.08f, 0.45f, Water);
	Place[0] += (F - Place[0]) * K;
	Place[2] += (L - Place[2]) * K;
	Place[1] = FMath::Max(0.f, 1.f - Place[0] - Place[2]);
}

/** Hills and wood between the source and the ear. */
void UDinoAudioSubsystem::CheckPath(FDinoVoice& V) const
{
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	const double D = FVector::Dist2D(V.Pos, Ear) / 100.0;
	V.BlockTarget = 0.f;
	V.BlockHz = 20000.f;
	V.Wood = 0.f;
	if (!M.IsLoaded() || D < 6.0) return;
	const int32 N = FMath::Clamp((int32)(D / 9.0), 4, 28);
	const FVector A = V.Pos + FVector(0, 0, 60.f);
	float Delta = 0.f, Trees = 0.f;
	for (int32 i = 1; i < N; ++i)
	{
		const float T = (float)i / N;
		const FVector P = FMath::Lerp(A, Ear, T);
		const float H = (M.Height(P.X, P.Y) - (float)P.Z) / 100.f;
		if (H > -22.f) Trees += FMath::Max(M.Canopy(P.X, P.Y) * 0.8f, H > -2.f ? M.Undergrowth(P.X, P.Y) * 0.5f : 0.f);
		if (H > 0.f) Delta = FMath::Max(Delta, 0.5f * H * H * (1.f / ((float)D * T) + 1.f / ((float)D * (1.f - T))));
	}
	V.Wood = Trees / FMath::Max(1, N - 1) * FMath::Min((float)D, 260.f);
	if (Delta > 0.f)
	{
		// Maekawa: how much a hill takes depends on the detour measured in wavelengths.
		const float Fresnel = 2.f * Delta * V.S->MidHz / 343.f;
		V.BlockTarget = FMath::Min(22.f, 10.f * FMath::LogX(10.f, 3.f + 20.f * Fresnel));
		V.BlockHz = FMath::Clamp(5.f * 343.f / (2.f * FMath::Max(Delta, 0.02f)), 260.f, 20000.f);
	}
}

void UDinoAudioSubsystem::UpdateVoice(FDinoVoice& V, float Dt, bool bFirst)
{
	UAudioComponent* C = Pool[V.Comp];
	const FDinoSound& S = *V.S;
	float L = V.SourceDb, Cut = 20000.f, Send = 0.f;
	if (V.bLoop)
	{
		Cut = V.BlockHz;
		Send = V.Send;
		if (!V.b2D) C->SetWorldLocation(V.Pos);
	}
	else if (!V.b2D)
	{
		if (const AActor* A = V.Follow.Get())
		{
			V.Pos = A->GetActorLocation();
			if (const USkeletalMeshComponent* Mesh = A->FindComponentByClass<USkeletalMeshComponent>())
			{
				static const FName Head(TEXT("head"));
				if (Mesh->DoesSocketExist(Head)) V.Pos = Mesh->GetSocketLocation(Head);
			}
		}
		C->SetWorldLocation(V.Pos);
		const float D = FVector::Dist(V.Pos, Ear) / 100.f;
		if (bFirst || Now() >= V.NextCheck)
		{
			CheckPath(V);
			V.NextCheck = Now() + 0.25;
			if (bFirst) V.BlockDb = V.BlockTarget;
		}
		V.BlockDb = FMath::FInterpTo(V.BlockDb, V.BlockTarget, Dt, 5.f);
		const float K = S.MidHz / 1000.f;
		L -= 20.f * FMath::LogX(10.f, FMath::Max(D, S.Ref)) + D * AirLoss(K) + V.Wood * WoodLoss(K) * FMath::Clamp(S.MidHz / 400.f, 0.1f, 1.f) + V.BlockDb;
		Cut = FMath::Min(CutFor(D, V.Wood), V.BlockHz);
		// Behind the head the ear shadows the highs.
		const FVector Dir = (V.Pos - Ear).GetSafeNormal();
		const float Behind = FMath::Clamp(-(float)FVector::DotProduct(Dir, EarFwd), 0.f, 1.f) * FMath::Clamp(D - 0.5f, 0.f, 1.f);
		Cut = FMath::Min(Cut, FMath::Lerp(20000.f, 6500.f, Behind));
		L -= 1.5f * Behind;
		// The direct sound falls with distance, the reverberant field hardly: far voices are more echo than voice.
		Send = S.Verb * FMath::Clamp(0.10f + D / 170.f, 0.f, 0.9f);
	}
	else
	{
		L -= 20.f * FMath::LogX(10.f, FMath::Max(S.Ref, 1.f));
		Send = S.Verb * 0.12f;
	}
	V.HeardDb = L;
	// The ear after a loud event: everything quieter is pushed down and dull, and comes back in seconds.
	const bool bOwn = S.bTail || S.Group == EDinoSoundGroup::Interface || S.Group == EDinoSoundGroup::Music;
	// The bolt is felt through hands and cheek, so it stays audible.
	const float Daze = bOwn ? 0.f : FMath::Clamp((LoudDb - FMath::Max(L, 92.f)) * 0.45f, 0.f, 20.f) * (V.b2D && S.Group == EDinoSoundGroup::Weapon ? 0.25f : 1.f);
	if (Daze > 3.f) Cut = FMath::Min(Cut, 20000.f * FMath::Pow(0.86f, Daze - 3.f));
	float Out = Loudness(Heard(L, S.MidHz, S.Envelope.Num() > 0)) - Daze;
	if (Menu > 0.f && S.Group != EDinoSoundGroup::Interface && S.Group != EDinoSoundGroup::Music) Out -= 60.f * Menu;
	float Gain = FMath::Pow(10.f, (FMath::Min(Out, -4.f) - S.Lu[V.Variant]) / 20.f);
	Gain = FMath::Min(Gain, 1.f) * Groups[0] * Groups[(int32)S.Group];
	if (Out < -78.f) Gain = 0.f;
	if (V.FadeOut >= 0.f)
	{
		Gain = Dt > 0.f ? V.Gain * FMath::Max(0.f, 1.f - Dt / FMath::Max(V.FadeOut, Dt)) : V.Gain;
		V.FadeOut -= Dt;
		if (V.FadeOut <= 0.f) V.End = 0.0;
	}
	const float VerbGain = Send * CvarVerb.GetValueOnGameThread();
	if (bFirst)
	{
		V.Gain = Gain;
		V.Cut = Cut;
		C->VolumeMultiplier = Gain;
		C->LowPassFilterFrequency = Cut;
		C->bEnableLowPassFilter = true;
		for (int32 i = 0; i < VerbMix.Num(); ++i) C->SetSubmixSend(VerbMix[i], VerbGain * FMath::Sqrt(Place[i]));
		return;
	}
	if (V.bLoop) Gain = FMath::Lerp(V.Gain, Gain, FMath::Clamp(Dt * 6.f, 0.f, 1.f));
	if (FMath::Abs(Gain - V.Gain) > V.Gain * 0.01f + 1e-5f) { V.Gain = Gain; C->SetVolumeMultiplier(Gain); }
	if (FMath::Abs(Cut - V.Cut) > V.Cut * 0.02f) { V.Cut = Cut; C->SetLowPassFilterFrequency(Cut); }
	if ((TickNo + V.Comp) % 24 == 0 && S.Verb > 0.f) for (int32 i = 0; i < VerbMix.Num(); ++i) C->SetSubmixSend(VerbMix[i], VerbGain * FMath::Sqrt(Place[i]));
}

// ---------- the hunter's body

void UDinoAudioSubsystem::SetBreathing(float InExertion, bool bInHolding, float InLeft)
{
	Exertion = FMath::Clamp(InExertion, 0.f, 1.f);
	bHolding = bInHolding;
	BreathLeft = FMath::Clamp(InLeft, 0.f, 1.f);
	BreathTouched = Now();
}

void UDinoAudioSubsystem::UpdateHunter(float Dt)
{
	const double T = Now();
	if (T - BreathTouched > 0.5) return;
	if (bHolding != bWasHolding)
	{
		bWasHolding = bHolding;
		if (bHolding) { Play2D(TEXT("breath_in"), 0.8f, 1.1f); NextBeat = T + 0.5; }
		else { Play2D(TEXT("breath_out"), FMath::Lerp(1.8f, 0.7f, BreathLeft)); NextBreath = T + 1.8; BreathPhase = 0; }
	}
	if (bHolding)
	{
		if (T >= NextBeat)
		{
			// The heart gets louder while the air runs out.
			Play2D(TEXT("heartbeat"), FMath::Lerp(3.2f, 0.7f, BreathLeft), FMath::Lerp(1.08f, 0.96f, BreathLeft));
			NextBeat = T + 60.0 / FMath::Lerp(96.f, 64.f, BreathLeft);
		}
		return;
	}
	if (T < NextBreath) return;
	if (Exertion > 0.45f)
	{
		Play2D(TEXT("breath_run"), FMath::Lerp(0.35f, 1.6f, (Exertion - 0.45f) / 0.55f), FMath::Lerp(0.92f, 1.08f, Exertion));
		NextBreath = T + FMath::Lerp(1.9f, 1.05f, Exertion) * Rng.FRandRange(0.94f, 1.06f);
	}
	else
	{
		const float Vol = FMath::Lerp(0.10f, 0.6f, Exertion / 0.45f);
		Play2D(BreathPhase == 0 ? TEXT("breath_in") : TEXT("breath_out"), Vol);
		NextBreath = T + (BreathPhase == 0 ? 1.35 : 2.6) * FMath::Lerp(1.f, 0.72f, Exertion / 0.45f) * Rng.FRandRange(0.9f, 1.1f);
		BreathPhase ^= 1;
	}
}

// ---------- the living world listens too

void UDinoAudioSubsystem::Startle(float Hold, float Return, float Down)
{
	ShotLife = FMath::Min(ShotLife, 1.f - Down * 2.5f);
	ShotLife = FMath::Max(0.f, ShotLife);
	ShotHold = FMath::Max(ShotHold, Hold);
	ShotRate = 1.f / FMath::Max(1.f, Return);
	if (Ambience) Ambience->OnStartle(1.f - ShotLife);
}

void UDinoAudioSubsystem::HandleNoise(const FDinoNoise& N)
{
	UpdateListener();
	const double D = FVector::Dist(N.Pos, Ear) / 100.0;
	if (N.Kind == EDinoNoise::Shot && D < 1500.0) Startle(FMath::Lerp(70.f, 25.f, (float)D / 1500.f), 240.f, 0.4f);
	else if (N.Kind == EDinoNoise::AlarmCall && D < 250.0) Startle(8.f, 70.f, 0.24f);
	else if (N.Kind == EDinoNoise::Fall && D < 150.0) Startle(6.f, 60.f, 0.2f);
}

void UDinoAudioSubsystem::HandleLightning(FVector Pos, float Power)
{
	UpdateListener();
	const double D = FVector::Dist2D(Pos, Ear) / 100.0;
	const FName Name = D < 480.0 ? TEXT("thunder_near") : D < 2300.0 ? TEXT("thunder_mid") : TEXT("thunder_far");
	// The thunder comes from the direction of the strike, from high above.
	Schedule(Find(Name), FVector(Pos.X, Pos.Y, Ear.Z + FMath::Min(D * 30.0, 60000.0)), FMath::Lerp(0.6f, 1.15f, Power), Rng.FRandRange(0.9f, 1.06f));
}

void UDinoAudioSubsystem::SetLifeLevel(float Target, float Seconds)
{
	LifeTarget = FMath::Clamp(Target, 0.f, 1.f);
	LifeRate = 1.f / FMath::Max(0.05f, Seconds);
}

void UDinoAudioSubsystem::SetGroupVolume(EDinoSoundGroup Group, float Volume)
{
	if (Group < EDinoSoundGroup::Count) Groups[(int32)Group] = FMath::Clamp(Volume, 0.f, 1.f);
}

void UDinoAudioSubsystem::SetFire(const FVector& Pos, float Level01) { FirePos = Pos; FireLevel = FMath::Clamp(Level01, 0.f, 1.f); }
void UDinoAudioSubsystem::SetTent(const FVector& Pos, bool bOn) { TentPos = Pos; bTent = bOn; }

// ---------- every frame

void UDinoAudioSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!bReady) Setup();
	++TickNo;
	Life = FMath::FInterpConstantTo(Life, LifeTarget, Dt, LifeRate);
	if (ShotHold > 0.f) ShotHold -= Dt;
	else ShotLife = FMath::Min(1.f, ShotLife + Dt * ShotRate);
	Menu = FMath::FInterpConstantTo(Menu, MenuTarget, Dt, 0.5f);
	if (!bAudible) return;

	UpdateListener();
	if (Now() >= NextPlace) { UpdatePlace(NextPlace == 0.0 ? 100.f : 0.25f); NextPlace = Now() + 0.25; }

	const double T = Now();
	for (int32 i = 0; i < Pending.Num(); ++i)
	{
		if (Pending[i].Time > T) continue;
		const FPending P = Pending[i];
		Pending.RemoveAt(i--, EAllowShrinking::No);
		const float Db = P.S->Spl + Rng.FRandRange(-P.S->Var, P.S->Var) + 20.f * FMath::LogX(10.f, FMath::Max(P.Volume, 1e-4f));
		// Not worth a voice.
		if (!P.b2D && Heard(Db - 20.f * FMath::LogX(10.f, FMath::Max(1.f, (float)FVector::Dist(P.Pos, Ear) / 100.f)), P.S->MidHz, P.S->Envelope.Num() > 0) < 8.f) continue;
		StartVoice(*P.S, P.Variant >= 0 ? P.Variant : Pick(*P.S), P.b2D ? Ear : P.Pos, P.b2D, false, Db, P.Pitch, P.Follow.Get());
	}
	UpdateHunter(Dt);
	if (Ambience) Ambience->Tick(Dt);
	Loop(900, TEXT("bed_menu"), Ear, Menu > 0.01f ? 20.f + 32.f * Menu : 0.f, 20000.f, 0.f, true);

	float Peak = 0.f;
	for (int32 i = 0; i < Voices.Num(); ++i)
	{
		FDinoVoice& V = Voices[i];
		if (V.Comp < 0) continue;
		if (V.bLoop && V.Touched != TickNo) V.SourceDb = -40.f;
		UpdateVoice(V, Dt, false);
		if (!V.S->bTail && !V.bLoop && T - V.Start < 0.35) Peak = FMath::Max(Peak, V.HeardDb);
		if (T > V.End || (V.bLoop && V.Gain < 1e-4f && V.SourceDb < 5.f && T - V.Start > 2.0)) StopVoice(i);
	}
	LoudDb = FMath::Max(Peak, LoudDb - 11.f * Dt);
	if (Test) Test->Tick(Dt);
}
