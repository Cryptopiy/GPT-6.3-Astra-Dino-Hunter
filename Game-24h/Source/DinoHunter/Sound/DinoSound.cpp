#include "Sound/DinoSound.h"
#include "Sound/DinoSoundDsp.h"
#include "Sound/DinoSoundWorld.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Dino/Dinosaur.h"
#include "AudioDevice.h"
#include "Components/AudioComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/WorldSettings.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Sound/SoundSubmix.h"
#include "Sound/SoundWave.h"

DEFINE_LOG_CATEGORY_STATIC(LogDinoSound, Log, All);

namespace EDinoSoundKind { enum : uint8 { Other, Life, Step, Rifle, Voice, Body, Bed, Water, Weather, Thunder, Hunter, Camp, Ui, Music }; }
static constexpr float MakeupDb = 6.f;      // added by the output stage
static constexpr int32 MaxOneShots = 52;
static constexpr float C343 = 343.f;
static const FName N_ShotClose("rifle_shot_close"), N_ShotFar("rifle_shot_far"), N_Shot("rifle_shot");
static float Db10(float E) { return 10.f * FMath::LogX(10.f, FMath::Max(E, 1e-12f)); }
static float En(float Db) { return FMath::Pow(10.f, 0.1f * Db); }
static float Lin(float Db) { return FMath::Pow(10.f, 0.05f * Db); }
static float Ramp(float X, float A, float B) { return FMath::Clamp((X - A) / (B - A), 0.f, 1.f); }

static TAutoConsoleVariable<int32> CVarSndDebug(TEXT("dino.Sound.Debug"), 0, TEXT("1: list the voices once per second in the log"));
static TAutoConsoleVariable<FString> CVarSndSolo(TEXT("dino.Sound.Solo"), TEXT(""), TEXT("Only sounds whose name begins like this, to find a wrong one"));
static TAutoConsoleVariable<float> CVarSndLife(TEXT("dino.Sound.Life"), 1.f, TEXT("Rate of the small single sounds of the forest"));

UDinoSoundSubsystem::UDinoSoundSubsystem() {}
UDinoSoundSubsystem::UDinoSoundSubsystem(FVTableHelper& Helper) : Super(Helper) {}
UDinoSoundSubsystem::~UDinoSoundSubsystem() {}

UDinoSoundSubsystem* UDinoSoundSubsystem::Get(const UObject* Ctx)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoSoundSubsystem>() : nullptr;
}

/** One curve for the whole game. Quiet things keep nearly their real distances, loud ones are pressed together like the ear and a film mix do:
 *  20 dB SPL -> -45 LUFS, 40 -> -30, 60 -> -20, 80 -> -14, 100 -> -10, 120 -> -7, 140 -> -5. */
float UDinoSoundSubsystem::Loudness(float L)
{
	if (L < 40) return -30.f + 0.75f * (L - 40);
	if (L < 60) return -30.f + 0.5f * (L - 40);
	if (L < 80) return -20.f + 0.3f * (L - 60);
	if (L < 100) return -14.f + 0.2f * (L - 80);
	if (L < 120) return -10.f + 0.15f * (L - 100);
	return -7.f + 0.1f * (FMath::Min(L, 140.f) - 120);
}

// ---------------------------------------------------------------------------------------------------- start, table
void UDinoSoundSubsystem::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	World = MakeUnique<FDinoSoundWorld>(); World->Load();
	LifeRng = FDinoRandom::Stream(TEXT("sndlife"), 0);
	if (UDinoStimulusSubsystem* S = W.GetSubsystem<UDinoStimulusSubsystem>())
	{
		TWeakObjectPtr<UDinoSoundSubsystem> Me(this);
		S->MaskingProvider = [Me](const FVector& P) { return Me.IsValid() ? Me->BackgroundDb(P) : 26.f; };
		NoiseHandle = S->OnNoise.AddUObject(this, &UDinoSoundSubsystem::OnNoise);
	}
	const double T0 = FPlatformTime::Seconds();
	LoadTable();
	FAudioDevice* D = W.GetAudioDeviceRaw();
	if (!D || !GEngine->UseSound()) { UE_LOG(LogDinoSound, Log, TEXT("no audio device, silent; background levels still work")); return; }
	FDinoBuses& B = FDinoBuses::Get(D);
	int32 Num = 0, Bad = 0;
	for (FDinoSoundDef& Def : Defs)
	{
		for (const FString& P : Def.Paths)
		{
			USoundWave* S = LoadObject<USoundWave>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet);
			Def.Waves.Add(S); if (!S) { ++Bad; continue; } ++Num;
			S->bLooping = Def.bLoop; S->VirtualizationMode = EVirtualizationMode::PlayWhenSilent;
			S->SoundSubmixObject = B.Out; S->bEnableSubmixSends = true; S->SoundSubmixSends.Reset();
			for (USoundSubmix* E : B.Echo)
			{
				FSoundSubmixSendInfo I; I.SoundSubmix = E; I.SendLevelControlMethod = ESendLevelControlMethod::Manual; I.SendLevel = 0.f; I.DisableManualSendClamp = true;
				S->SoundSubmixSends.Add(I);
			}
		}
	}
	bReady = Num > 0;
	UE_LOG(LogDinoSound, Log, TEXT("%d sounds, %d files loaded in %.2f s, %d missing, device %s, %d voices, block %d"), Defs.Num(), Num, FPlatformTime::Seconds() - T0, Bad,
		D->IsNonRealtime() ? TEXT("offline") : TEXT("live"), D->GetMaxChannels(), D->PlatformSettings.CallbackBufferFrameSize);
	if (Bad) for (const FDinoSoundDef& Def : Defs) for (int32 i = 0; i < Def.Waves.Num(); ++i) if (!Def.Waves[i]) UE_LOG(LogDinoSound, Warning, TEXT("cannot load %s"), *Def.Paths[i]);
	if (D->IsNonRealtime()) if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(TEXT("au.ForceSyncAudioDecodes"))) V->Set(1, ECVF_SetByCode);
}

void UDinoSoundSubsystem::Deinitialize()
{
	if (UWorld* W = GetWorld()) if (UDinoStimulusSubsystem* S = W->GetSubsystem<UDinoStimulusSubsystem>()) { S->OnNoise.Remove(NoiseHandle); S->MaskingProvider = nullptr; }
	for (FDinoSoundActive& V : Active) if (V.C) V.C->DestroyComponent();
	Active.Reset(); bReady = false;
	Super::Deinitialize();
}

void UDinoSoundSubsystem::LoadTable()
{
	FString T; TSharedPtr<FJsonObject> J;
	if (!FFileHelper::LoadFileToString(T, *(FPaths::ProjectContentDir() / TEXT("Data/audio.json"))) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(T), J) || !J)
	{
		UE_LOG(LogDinoSound, Error, TEXT("Content/Data/audio.json is missing or broken: python Scripts/ue/audio_import.py")); return;
	}
	for (const auto& P : J->GetObjectField(TEXT("sounds"))->Values)
	{
		const TSharedPtr<FJsonObject>& O = P.Value->AsObject(); FDinoSoundDef D;
		D.Name = FName(*P.Key); D.Db = O->GetNumberField(TEXT("db")); D.Radius = O->GetNumberField(TEXT("size")); D.Wet = O->GetNumberField(TEXT("wet"));
		D.Prio = uint8(O->GetNumberField(TEXT("prio"))); D.Kind = uint8(O->GetNumberField(TEXT("kind")));
		D.bLoop = O->GetBoolField(TEXT("loop")); D.bStereo = O->GetBoolField(TEXT("stereo"));
		FString Far; if (O->TryGetStringField(TEXT("far"), Far)) { D.Far = FName(*Far); D.FarFrom = O->GetNumberField(TEXT("farfrom")); }
		for (const TSharedPtr<FJsonValue>& F : O->GetArrayField(TEXT("files")))
		{
			const TArray<TSharedPtr<FJsonValue>>& A = F->AsArray(); const FString N = A[0]->AsString();
			D.Paths.Add(FString::Printf(TEXT("/Game/Audio/%s.%s"), *N, *N)); D.Lufs.Add(A[1]->AsNumber()); D.Seconds.Add(A[2]->AsNumber());
		}
		Index.Add(D.Name, Defs.Num()); Defs.Add(MoveTemp(D));
	}
}

int32 UDinoSoundSubsystem::PickWave(FDinoSoundDef& D)
{
	const int32 N = D.Waves.Num(); if (N < 1) return -1;
	int32 K = N == 1 ? 0 : FDinoRandom::Stream(TEXT("snd"), Counter++).RandRange(0, N - 1);
	if (N > 1 && K == D.Last) K = (K + 1) % N;          // never the same variant twice in a row
	for (int32 i = 0; i < N && !D.Waves[K]; ++i) K = (K + 1) % N;
	D.Last = K; return D.Waves[K] ? K : -1;
}
float UDinoSoundSubsystem::DefaultDb(FName N) const { const int32* I = Index.Find(N); return I ? Defs[*I].Db : 0.f; }

// ---------------------------------------------------------------------------------------------------- places, background
UDinoSoundSubsystem::FPlace UDinoSoundSubsystem::PlaceOf(const FDinoSoundZone& Z) const
{
	FPlace P;
	P.Forest = FMath::SmoothStep(0.15f, 0.7f, Z.Canopy);
	P.Lake = (1.f - 0.75f * P.Forest) * (1.f - FMath::SmoothStep(20.f, 260.f, Z.LakeDist));
	P.Meadow = FMath::Max(0.f, 1.f - P.Forest) * (1.f - 0.6f * P.Lake);
	const float S = P.Forest + P.Meadow + P.Lake; P.Forest /= S; P.Meadow /= S; P.Lake /= S;
	return P;
}

namespace DinoAmb
{
	// levels at the ear in dB, the same numbers feed the loops and the hearing of the animals
	static float Night(const FDinoSoundEnv& E) { return Ramp(E.SunElevation, -2.f, -9.f); }
	static float Dawn(const FDinoSoundEnv& E) { return E.bMorning ? Ramp(E.SunElevation, -8.f, -3.f) * Ramp(E.SunElevation, 12.f, 5.f) : 0.f; }
	static float LifeSeason(const FDinoSoundEnv& E)      // birds and insects: spring loud, winter nearly none
	{
		const float S = FMath::Fmod(E.Season, 4.f);
		const float K[6] = { 0.75f, 1.f, 0.8f, 0.4f, 0.08f, 0.75f };   // start of spring, summer, autumn, late autumn, mid winter
		const float X = S < 3 ? S : 3 + (S - 3) * 2; const int32 I = FMath::Min(4, int32(X));
		return FMath::Lerp(K[I], K[I + 1], X - I) * (1.f - 0.85f * Ramp(E.Rain, 0.02f, 0.5f)) * (1.f - 0.7f * Ramp(E.SnowCover, 0.1f, 0.6f));
	}
	static float Forest(const FDinoSoundEnv& E) { return 31.f + Db10(0.05f + LifeSeason(E)); }
	static float NightLife(const FDinoSoundEnv& E) { return 27.f + Db10(0.08f + LifeSeason(E)); }
	static float Meadow(const FDinoSoundEnv& E) { return 36.f + Db10(FMath::Max(0.001f, LifeSeason(E) * Ramp(E.Temperature, 9.f, 20.f))); }
	static float Chorus(const FDinoSoundEnv& E) { return 43.f + Db10(FMath::Max(0.001f, LifeSeason(E))); }
	static float Conifer(float V) { return 19.f + 31.f * FMath::LogX(10.f, FMath::Max(V, 0.7f)); }
	static float Leaves(float V, const FDinoSoundEnv& E) { return Conifer(V) + 3.f + Db10(FMath::Max(0.03f, 1.f - E.LeafFall)); }
	static float Grass(float V, const FDinoSoundEnv& E) { return Conifer(V) - 5.f + 3.f * E.GrassDry - 12.f * E.SnowCover; }
	static float Open(float V) { return 13.f + 34.f * FMath::LogX(10.f, FMath::Max(V, 0.7f)); }
	static float Rain(float I) { return 61.f + 17.f * FMath::LogX(10.f, FMath::Max(I, 1e-4f)); }
	static float Waves(float V, float LakeDist, const FDinoSoundEnv& E)
	{
		return 33.f + 3.2f * FMath::Min(V, 9.f) - 10.f * FMath::LogX(10.f, FMath::Max(FMath::Abs(LakeDist), 3.f) / 3.f) - 0.03f * FMath::Abs(LakeDist) - 40.f * Ramp(E.IceCover, 0.15f, 0.6f);
	}
}

float UDinoSoundSubsystem::BackgroundDb(const FVector& P) const
{
	if (!World) return 26.f;
	using namespace DinoAmb;
	const FDinoSoundEnv& E = World->Env; const FDinoSoundZone Z = World->ZoneAt(P); const float V = float(World->WindAt(GetWorld(), P).Size()), H = HushAt(P);
	const float N = Night(E), Open1 = FMath::Max(0.f, 1.f - Z.Canopy), Alive = 1.f - 0.93f * H;
	float S = En(17.f);
	S += Alive * ((1 - N) * (Z.Canopy * En(Forest(E)) + Open1 * Z.Grass * En(Meadow(E))) + N * En(NightLife(E)) + Dawn(E) * (0.3f + 0.7f * Z.Canopy) * En(Chorus(E)));
	S += Z.Canopy * (Z.Conifer * En(Conifer(V)) + Z.Broad * En(Leaves(V, E))) + Z.Grass * Open1 * En(Grass(V, E)) + En(Open(V)) * (0.3f + 0.7f * Open1);
	if (E.Rain > 0.01f) S += En(Rain(E.Rain));
	else S += En(30.f) * FMath::Square(FMath::Max(0.f, E.Wetness - 0.3f)) * Z.Canopy * 2.f;
	if (Z.WaterDb > 1.f) S += En(Z.WaterDb - 6.f * Ramp(E.IceCover, 0.5f, 1.f));
	if (Z.LakeDist < 400) S += En(Waves(V, Z.LakeDist, E));
	return Db10(S);
}

void UDinoSoundSubsystem::Hush(const FVector& P, float R, float A, float Seconds)
{
	if (A <= 0.01f || Seconds <= 0) return;
	for (FHush& H : Hushes)
		if (FVector::DistSquared(H.P, P) < FMath::Square(R * 0.35f) && FMath::Abs(H.R - R) < 0.5f * R)
		{
			// the same cause goes on: keep it alive, never weaken it
			const float Cur = H.A * (1.f - Ramp(float(Now - H.T0), H.Hold * 0.45f, H.Hold));
			H.P = P; H.R = FMath::Max(H.R, R); H.A = FMath::Max(Cur, A); H.Hold = FMath::Max(Seconds, H.Hold - float(Now - H.T0)); H.T0 = Now; return;
		}
	if (Hushes.Num() > 23) Hushes.RemoveAt(0);
	Hushes.Add({ P, R, FMath::Min(A, 1.f), Seconds, Now });
}
float UDinoSoundSubsystem::HushAt(const FVector& P) const
{
	float Left = 1.f;
	for (const FHush& H : Hushes)
	{
		const float D = float(FVector::Dist(H.P, P)), T = float(Now - H.T0);
		const float K = H.A * (1.f - Ramp(D, H.R * 0.6f, H.R)) * (1.f - FMath::SmoothStep(H.Hold * 0.45f, H.Hold, T)) * Ramp(T, -0.05f, 0.5f);
		Left *= 1.f - K;
	}
	return 1.f - Left;
}
void UDinoSoundSubsystem::OnNoise(const FDinoNoiseEvent& E)
{
	if (E.Type == EDinoNoise::Shot) Hush(E.Location, 70000.f, 1.f, 75.f);
	else if (E.Type == EDinoNoise::AlarmCall) Hush(E.Location, 13000.f, 0.6f, 16.f);
	else if (E.Type == EDinoNoise::Fight || E.Type == EDinoNoise::BodyFall) Hush(E.Location, 12000.f, 0.7f, 20.f);
}

// ---------------------------------------------------------------------------------------------------- voices
UAudioComponent* UDinoSoundSubsystem::Start(int32 Di, const FVector& P, float L0, float Pitch, AActor* On, bool b2D, bool bPlaced, float Delay, int32 Key)
{
	if (!bReady) return nullptr;
	FDinoSoundDef& D = Defs[Di]; const int32 Wi = PickWave(D); if (Wi < 0) return nullptr;
	UWorld* W = GetWorld();
	int32 Shots = 0, Worst = -1; float WorstScore = 1e9f;
	for (int32 i = 0; i < Active.Num(); ++i)
	{
		const FDinoSoundActive& V = Active[i]; if (V.Key || Defs[V.Def].bLoop || V.bStopping) continue;
		++Shots; const float S = V.Out - 6.f * Defs[V.Def].Prio; if (V.bStarted && S < WorstScore) { WorstScore = S; Worst = i; }
	}
	if (!D.bLoop && Shots >= MaxOneShots && Worst >= 0) { FDinoSoundActive& V = Active[Worst]; V.FadeTo = 0; V.FadeRate = 25.f; V.bStopping = true; }

	UAudioComponent* C = NewObject<UAudioComponent>(W->GetWorldSettings(), NAME_None, RF_Transient);
	C->bAutoActivate = false; C->bAutoDestroy = false; C->bStopWhenOwnerDestroyed = false; C->SetSound(D.Waves[Wi]);
	C->bIsUISound = D.Kind == EDinoSoundKind::Ui || D.Kind == EDinoSoundKind::Music; C->Priority = 1.f;
	C->bAllowSpatialization = !b2D; C->bOverrideAttenuation = true;
	FSoundAttenuationSettings& A = C->AttenuationOverrides;
	A.bAttenuate = false; A.bSpatialize = !b2D; A.SpatializationAlgorithm = ESoundSpatializationAlgorithm::SPATIALIZATION_HRTF; A.bAttenuateWithLPF = false;
	A.bEnableListenerFocus = false; A.bEnableReverbSend = false; A.bApplyNormalizationToStereoSounds = false;
	if (!b2D && !D.bStereo) { A.NonSpatializedRadiusStart = FMath::Max(30.f, D.Radius * 130.f); A.NonSpatializedRadiusEnd = 1.f; }   // inside a big body there is no direction
	C->SetUsingAbsoluteLocation(true); C->RegisterComponentWithWorld(W);

	FDinoSoundActive& V = Active.AddDefaulted_GetRef();
	V.C = C; V.Def = Di; V.Wave = Wi; V.Pos = P; V.L0 = L0; V.Pitch = FMath::Clamp(Pitch, 0.3f, 3.f); V.b2D = b2D; V.bPlaced = bPlaced; V.Key = Key; V.Order = Order++;
	if (On) { V.Follow = On; V.bFollows = true; V.Offset = On->GetActorTransform().InverseTransformPosition(P); }
	V.At = Now + FMath::Max(0.f, Delay); V.End = D.bLoop ? 1e18 : V.At + D.Seconds[Wi] / V.Pitch + 0.15;
	C->SetPitchMultiplier(V.Pitch);
	if (V.At <= Now) Drive(V, 0.f);
	return C;
}

void UDinoSoundSubsystem::Drive(FDinoSoundActive& V, float Dt)
{
	const FDinoSoundDef& D = Defs[V.Def]; UAudioComponent* C = V.C; if (!C) return;
	if (AActor* A = V.bFollows ? V.Follow.Get() : nullptr) V.Pos = A->GetActorTransform().TransformPosition(V.Offset);
	if (V.Fade != V.FadeTo) V.Fade = FMath::FInterpConstantTo(V.Fade, V.FadeTo, Dt, V.FadeRate);
	float Ofs, Dry, Send[3] = { 0, 0, 0 }, Fc = 20000.f; FVector At = V.Pos;
	const bool bRing = D.Kind == EDinoSoundKind::Rifle && D.Prio == 0;    // the shot itself deafens, it is not deafened
	if (V.b2D) { Dry = V.L0; Ofs = Loudness(Dry) - Dry; }
	else if (V.bPlaced)
	{
		Dry = V.L0; Ofs = Loudness(Dry) - Dry;
		At = Ear + (V.Pos - Ear).GetSafeNormal(1e-4, EarFwd) * (V.PlaceDist * 100.f);
	}
	else
	{
		const float Dm = float(FVector::Dist(V.Pos, Ear)) * 0.01f;
		if (!V.bStarted || ((Frame + V.Order) % 8) == 0) { V.LossTo = World->TerrainLoss(V.Pos, Ear); V.Cover = World->CoverAlong(V.Pos, Ear); if (!V.bStarted) V.Loss = V.LossTo; }
		V.Loss = FMath::FInterpTo(V.Loss, V.LossTo, Dt, 4.f);
		const float Veg = FMath::Min(18.f, V.Cover * FMath::Max(0.f, Dm - 8.f) * 0.05f), Air = 0.0045f * Dm;
		const float Direct = V.L0 - 10.f * FMath::LogX(10.f, FMath::Max(0.05f, Dm * Dm + D.Radius * D.Radius)) - Air - Veg - V.Loss;
		float Sum = En(Direct);
		if (D.Wet > -90.f)
		{
			const FPlace S = PlaceOf(World->ZoneAt(V.Pos)); const float K[3] = { 0.5f * (S.Forest + EarPlace.Forest), 0.5f * (S.Meadow + EarPlace.Meadow), 0.5f * (S.Lake + EarPlace.Lake) };
			const float Ofs3[3] = { 0.f, -8.f, -5.f };          // a meadow answers least; the basin answers with a long, weaker return
			const float Base = V.L0 + D.Wet - 10.f * FMath::LogX(10.f, FMath::Max(Dm, 12.f) / 12.f) - Air - 0.4f * V.Loss - 0.4f * Veg;
			for (int32 i = 0; i < 3; ++i) { const float R = Base + Ofs3[i] + Db10(K[i]); Sum += En(R); Send[i] = FMath::Clamp(Lin(R - Direct), 0.f, 12.f); }
		}
		const float Total = Db10(Sum); Ofs = Loudness(Total) - Total; Dry = Direct;
		const float High = 1.2f * Veg + 0.9f * V.Loss;           // extra loss at 4 kHz behind leaves and hills
		if (High > 0.4f) Fc = FMath::Clamp(4000.f / FMath::Sqrt(FMath::Pow(10.f, 0.1f * High) - 1.f), 250.f, 20000.f);
	}
	float Out = Dry + Ofs + V.Trim;
	if (Deaf > 0.05f && !bRing && D.Kind < EDinoSoundKind::Ui) { Out -= Deaf; Fc = FMath::Min(Fc, 20000.f * FMath::Pow(2.f, -Deaf * 0.22f)); }
	V.Out = Out;
	float Vol = Lin(Out - D.Lufs[V.Wave] - MakeupDb) * V.Fade * (D.Kind < EDinoSoundKind::Ui ? WorldVol : 1.f);
	Vol = FMath::Clamp(Vol, 0.f, 4.f);
	if (const FString Solo = CVarSndSolo.GetValueOnGameThread(); !Solo.IsEmpty() && !D.Name.ToString().StartsWith(Solo)) Vol = 0.f;
	C->SetWorldLocation(At);
	if (V.bStarted && !C->IsPlaying()) return;                   // somebody stopped it
	// only real changes go to the audio thread; the mixer ramps between them
	auto Differs = [](float A, float B) { return FMath::Abs(A - B) > 0.012f * FMath::Max(FMath::Abs(A), FMath::Abs(B)) + 1e-5f; };
	// Somebody else has turned the knob of this component: that is a gain on top of the level at the ear, never the level itself.
	// (The camp fire did so every frame and was heard at full loudness in the whole reserve.)
	const float Knob = C->VolumeMultiplier; const bool bTurned = V.SentVol >= 0.f && FMath::Abs(Knob - V.SentVol) > 1e-5f;
	if (bTurned) V.Own = FMath::Clamp(Knob, 0.f, 1.f);
	Vol *= V.Own;
	if (bTurned || Differs(Vol, V.SentVol)) { V.SentVol = Vol; C->SetVolumeMultiplier(Vol); }
	if (Differs(Fc, V.SentFc)) { V.SentFc = Fc; C->SetLowPassFilterEnabled(Fc < 19000.f); C->SetLowPassFilterFrequency(Fc); }
	const FDinoBuses& B = FDinoBuses::Get(nullptr);
	if (D.Wet > -90.f && !V.b2D && !V.bPlaced) for (int32 i = 0; i < 3; ++i) if (Differs(Send[i], V.SentEcho[i])) { V.SentEcho[i] = Send[i]; C->SetSubmixSend(B.Echo[i], Send[i]); }
	if (!V.bStarted)
	{
		V.bStarted = true;
		const float From = D.bLoop ? LifeRng.FRand() * D.Seconds[V.Wave] * 0.95f : 0.f;
		C->Play(From);
	}
}

UAudioComponent* UDinoSoundSubsystem::PlayIn(float Delay, FName Name, const FVector& P, float LoudnessDb, float Pitch, AActor* On)
{
	if (!bReady) return nullptr;
	if (Name == N_Shot || Name == N_ShotClose) { Shot(P, On ? On->GetActorForwardVector() : EarFwd); return nullptr; }
	const int32* I = Index.Find(Name);
	if (!I) { if (!Missing.Contains(Name)) { Missing.Add(Name); UE_LOG(LogDinoSound, Warning, TEXT("no sound named %s"), *Name.ToString()); } return nullptr; }
	int32 Di = *I; const FDinoSoundDef& D = Defs[Di];
	const FString Text = Name.ToString();
	if (Text.StartsWith(TEXT("rifle_tail")) && Now - LastShot < 0.6) return nullptr;      // Shot() has already played it
	const bool bLate = Text.StartsWith(TEXT("rifle_impact"));                             // the bullet code waits for the sound itself; BulletHit() adds the delay
	const float L0 = LoudnessDb != 0.f ? LoudnessDb : D.Db, Dm = float(FVector::Dist(P, Ear)) * 0.01f;
	if (D.Kind == EDinoSoundKind::Ui || D.Kind == EDinoSoundKind::Music) return Play2DIn(Delay, Name, 1.f, Pitch);
	const float Wave = D.bLoop || bLate ? 0.f : (Dm > 6.f ? Dm / C343 : 0.f);
	// Both participants receive a mark for the same body contact. Merge
	// just this sound within the arrival window of the two shoulder poses.
	if (Name == TEXT("pachy_knock"))
		for (const FDinoSoundActive& V : Active)
			if (V.Def == Di && FVector::DistSquared(P,V.Pos) < 225.*225. && FMath::Abs(Now + Delay + Wave - V.At) < .12)
				return nullptr;
	const float AtEar = L0 - 20.f * FMath::LogX(10.f, FMath::Max(Dm, 1.f)) - 0.0045f * Dm;
	if (!D.bLoop && AtEar < FMath::Max(2.f, BackgroundDb(Ear) - 24.f)) return nullptr;       // nobody could hear it
	if (!D.Far.IsNone() && Dm > D.FarFrom) if (const int32* F = Index.Find(D.Far))
	{
		// recorded far away: air and echo are already in it, only level and direction are left to do
		const float Loss = World->TerrainLoss(P, Ear) * 0.7f + FMath::Min(16.f, World->CoverAlong(P, Ear) * Dm * 0.03f);
		return Start(*F, P, AtEar - Loss, Pitch, On, false, true, Delay + Wave);
	}
	const bool bPlaced = D.bStereo && !D.bLoop;                 // stereo recordings carry their own space
	return Start(Di, P, bPlaced ? AtEar : L0, Pitch, On, false, bPlaced, Delay + Wave);
}
UAudioComponent* UDinoSoundSubsystem::Play(FName Name, const FVector& P, float LoudnessDb, float Pitch, AActor* On) { return PlayIn(0.f, Name, P, LoudnessDb, Pitch, On); }
UAudioComponent* UDinoSoundSubsystem::Play2DIn(float Delay, FName Name, float Volume, float Pitch)
{
	if (!bReady || Volume <= 0.001f) return nullptr;
	if (Name == N_Shot || Name == N_ShotClose) { Shot(Ear + EarFwd * 60.f, EarFwd); return nullptr; }
	const int32* I = Index.Find(Name);
	if (!I) { if (!Missing.Contains(Name)) { Missing.Add(Name); UE_LOG(LogDinoSound, Warning, TEXT("no sound named %s"), *Name.ToString()); } return nullptr; }
	const FDinoSoundDef& D = Defs[*I];
	// things in the hands are half a metre from the ear
	UAudioComponent* C = Start(*I, Ear, D.Db + (D.Kind == EDinoSoundKind::Rifle ? 5.f : 0.f), Pitch, nullptr, true, false, Delay);
	if (C) { FDinoSoundActive& V = Active.Last(); V.Trim = FMath::Min(6.f, 20.f * FMath::LogX(10.f, Volume)); if (V.bStarted) Drive(V, 0.f); }
	return C;
}
UAudioComponent* UDinoSoundSubsystem::Play2D(FName Name, float Volume, float Pitch) { return Play2DIn(0.f, Name, Volume, Pitch); }

void UDinoSoundSubsystem::SetWorldVolume(float V, float S) { WorldVolTo = FMath::Clamp(V, 0.f, 1.f); WorldVolRate = 1.f / FMath::Max(S, 0.02f); }

// ---------------------------------------------------------------------------------------------------- loops
void UDinoSoundSubsystem::Loop(int32 Key, FName Name, float Db, const FVector& Dir, float Dist, float Tau, bool b2D)
{
	const int32* I = Index.Find(Name); if (!I) return;
	const float Floor = 8.f;
	for (FDinoSoundActive& V : Active) if (V.Key == Key)
	{
		V.Seen = Frame; V.Pos = Ear + Dir * 1000.f; V.PlaceDist = Dist; V.Smooth = Db;
		const float K = Frame < 2 ? 1.f : 1.f - FMath::Exp(-GetWorld()->GetDeltaSeconds() / FMath::Max(Tau, 0.01f));
		V.L0 += (FMath::Max(Db, 0.f) - V.L0) * K;
		return;
	}
	if (Db < Floor) return;
	if (Start(*I, Ear + Dir * 1000.f, Now < 0.5 ? Db : Floor - 4.f, 1.f, nullptr, b2D, !b2D, 0.f, Key)) { FDinoSoundActive& V = Active.Last(); V.Seen = Frame; V.PlaceDist = Dist; V.Smooth = Db; Drive(V, 0.f); }
}
void UDinoSoundSubsystem::LoopAt(int32 Key, FName Name, float Db1, AActor* On, const FVector& P, float Tau)
{
	const int32* I = Index.Find(Name); if (!I) return;
	for (FDinoSoundActive& V : Active) if (V.Key == Key)
	{
		V.Seen = Frame; V.Pos = P; V.Smooth = Db1; V.L0 += (Db1 - V.L0) * (1.f - FMath::Exp(-GetWorld()->GetDeltaSeconds() / Tau)); return;
	}
	if (Start(*I, P, 5.f, 1.f, nullptr, false, false, 0.f, Key)) { FDinoSoundActive& V = Active.Last(); V.Seen = Frame; V.Smooth = Db1; }
}

void UDinoSoundSubsystem::Ambience(float Dt)
{
	using namespace DinoAmb;
	const FDinoSoundEnv& E = World->Env; const FDinoSoundZone Z = World->ZoneAt(Ear);
	const float H = HushAt(Ear), Alive = Db10(1.f - 0.93f * H), N = Night(E), Day = 1.f - N, Open1 = FMath::Max(0.f, 1.f - Z.Canopy);
	const FVector X(1, 0, 0), Y(0, 1, 0);
	// a layer = the same field twice, looking north and south with different start times: a closed ring that stays fixed in the world
	auto Bed = [&](int32 Key, FName Name, float Db) { Loop(Key, Name, Db - 3.f, X, 10.f, H > 0.05f ? 0.35f : 1.2f); Loop(Key + 1, Name, Db - 3.f, -X, 10.f, H > 0.05f ? 0.35f : 1.2f); };
	static const FName Fd("bed_forest_day"), Fn("bed_forest_night"), Me("bed_meadow_insects"), Dc("bed_dawn_chorus"), Hw("bed_high_wind"), Wi("bed_winter_silence"), Ls("bed_lake_shore");
	const float Snow = Ramp(E.SnowCover, 0.15f, 0.6f);
	Bed(100, Fd, Forest(E) + Alive + Db10(Day * (0.12f + 0.88f * Z.Canopy) * (1.f - 0.9f * Snow)));
	Bed(102, Fn, NightLife(E) + Alive + Db10(N * (1.f - 0.9f * Snow)));
	Bed(104, Me, Meadow(E) + Alive + Db10(Day * Open1 * Z.Grass));
	Bed(106, Dc, Chorus(E) + Alive + Db10(Dawn(E) * (0.3f + 0.7f * Z.Canopy)));
	Bed(108, Wi, 21.f + Db10(FMath::Max(Snow, 0.5f * Ramp(H, 0.3f, 1.f))));

	// wind: one field upwind, one downwind, 25 m away, each with the wind of its own place: a gust is heard coming and leaving
	const FVector W0 = World->WindAt(GetWorld(), Ear); const FVector Wd = W0.GetSafeNormal2D(1e-3, X);
	static const FName Con("wind_leaves_conifer"), Bro("wind_leaves_broad"), Gra("wind_grass");
	for (int32 s = 0; s < 2; ++s)
	{
		const FVector Dir = s ? Wd : -Wd, P = Ear + Dir * 2500.f; const float V = float(World->WindAt(GetWorld(), P).Size()); const FDinoSoundZone Q = World->ZoneAt(P);
		Loop(120 + s, Con, Conifer(V) - 3.f + Db10(Q.Canopy * Q.Conifer), Dir, 14.f, 0.25f);
		Loop(122 + s, Bro, Leaves(V, E) - 3.f + Db10(Q.Canopy * Q.Broad), Dir, 14.f, 0.25f);
		Loop(124 + s, Gra, Grass(V, E) - 3.f + Db10(Q.Grass * FMath::Max(0.f, 1.f - Q.Canopy)), Dir, 14.f, 0.25f);
		Loop(126 + s, Hw, Open(V) - 3.f + Db10(0.3f + 0.7f * Open1), Dir, 14.f, 0.35f);
	}

	// rain
	static const FName Rl("rain_leaves"), Rs("rain_light"), Rh("rain_heavy"), Rw("rain_water"), Ho("rain_hood");
	const float R = E.Rain, Rd = Rain(R), Big = Ramp(R, 0.55f, 0.95f), Small = Ramp(R, 0.45f, 0.15f), Mid = FMath::Max(0.f, 1.f - Big - Small);
	const float Drip = R < 0.05f ? 30.f + Db10(FMath::Square(FMath::Max(0.f, E.Wetness - 0.3f)) * Z.Canopy * 2.f * (1.f - Snow)) : 0.f;
	Bed(130, Rs, FMath::Max(R > 0.01f ? Rd + Db10(Small) : -60.f, Drip));
	Bed(132, Rl, Rd + Db10(Mid) + (Z.Canopy < 0.3f ? -4.f : 0.f));
	Bed(134, Rh, Rd + Db10(Big));
	const float NearWater = FMath::Max(Ramp(Z.LakeDist, 40.f, 2.f), Ramp(Z.WaterDb, 40.f, 55.f));
	Bed(136, Rw, Rd - 3.f + Db10(NearWater));
	if (Hunter.bActive && bHunterGiven) Loop(138, Ho, Rd - 8.f + Db10(0.15f + 0.85f * Open1), EarFwd, 10.f, 0.8f, true);

	// water: the noise of all real water within 420 m, gathered into two moving emitters per kind (left and right of the nearest stretch)
	static const FName Wn[4][2] = { { "water_river_near", "water_river_far" }, { "water_riffle", "water_river_far" }, { "water_stream_forest", "water_stream_forest" }, { "water_waves_shore", "bed_lake_shore" } };
	if (!bWaterInit || Frame % 6 == 0)
		for (int32 t = 0; t < 4; ++t)
		{
			FDinoSoundWorld::FWaterSum S[2]; World->SumWater(Ear, t, WaterSide, S);
			for (int32 k = 0; k < 2; ++k)
			{
				FWaterEar& O = WaterEar[t][k]; const FDinoSoundWorld::FWaterSum& Q = S[k];
				if (Q.E < 1e-9) { O.Db = 0; continue; }
				const float D = float(Q.D / Q.E); FVector Dir(Q.C.X, Q.C.Y, 0); Dir = Dir.GetSafeNormal(1e-9, X) * D; Dir.Z = FMath::Clamp(float(Q.Z / Q.E), -D, D);
				float Db = Db10(float(Q.E)) - FMath::Min(10.f, World->CoverAlong(Ear, Ear + Dir * 100.f) * D * 0.03f);
				if (t == 3) { const float V = float(W0.Size()); Db += 3.2f * FMath::Min(V, 9.f) - 40.f * Ramp(E.IceCover, 0.15f, 0.6f); }
				else Db -= 6.f * Ramp(E.IceCover, 0.5f, 1.f) + 3.f * Snow;
				O.D = O.bInit ? FMath::Lerp(O.D, D, 0.2f) : D; O.P = O.bInit ? FMath::Lerp(O.P, Dir, 0.2) : Dir; O.Db = O.bInit ? FMath::Lerp(O.Db, Db, 0.35f) : Db; O.bInit = true;
			}
		}
	if (!bWaterInit || Frame % 6 == 0)
	{
		// the split follows the direction of the loudest water slowly, so the emitters slide and never jump
		FVector2D C(0, 0); for (int32 t = 0; t < 4; ++t) for (int32 k = 0; k < 2; ++k) if (WaterEar[t][k].Db > 0) C += FVector2D(WaterEar[t][k].P.GetSafeNormal2D()) * En(WaterEar[t][k].Db);
		if (!C.IsNearlyZero()) { C.Normalize(); const FVector2D S(-C.Y, C.X); WaterSide = bWaterInit ? (WaterSide + (S - WaterSide) * 0.08).GetSafeNormal() : S; }
	}
	bWaterInit = true;
	for (int32 t = 0; t < 4; ++t) for (int32 k = 0; k < 2; ++k)
	{
		const FWaterEar& O = WaterEar[t][k]; if (!O.bInit) continue;
		const FVector Dir = O.P.GetSafeNormal(1e-6, X); const float Far = Ramp(O.D, 25.f, 80.f);
		if (Wn[t][0] == Wn[t][1]) Loop(140 + t * 4 + k * 2, Wn[t][0], O.Db, Dir, FMath::Max(4.f, O.D), 0.5f);
		else { Loop(140 + t * 4 + k * 2, Wn[t][0], O.Db + Db10(1.f - Far), Dir, FMath::Max(4.f, O.D), 0.5f); Loop(141 + t * 4 + k * 2, Wn[t][1], O.Db + Db10(Far), Dir, FMath::Max(4.f, O.D), 0.5f); }
	}

	// thunder: the flash has been seen, the sound is on its way
	for (int32 i = World->Thunder.Num() - 1; i >= 0; --i)
	{
		const FDinoThunder T = World->Thunder[i]; if (T.In > 0) continue;
		World->Thunder.RemoveAt(i);
		static const FName Tn("thunder_near"), Tf("thunder_far"); const float Km = FMath::Max(0.12f, T.Distance * 0.001f);
		const int32* Di = Index.Find(Km < 1.7f ? Tn : Tf); if (!Di) continue;
		Start(*Di, T.Place, 101.f - 20.f * FMath::LogX(10.f, Km) - 1.5f * Km + 6.f * (T.Strength - 0.7f), FMath::Lerp(1.04f, 0.93f, LifeRng.FRand()), nullptr, false, true, 0.f);
		if (Km < 1.f) Hush(Ear, 60000.f, 0.6f, 12.f);
	}
}

// ---------------------------------------------------------------------------------------------------- small life
void UDinoSoundSubsystem::SmallLife(float Dt)
{
	using namespace DinoAmb;
	const FDinoSoundEnv& E = World->Env; const FDinoSoundZone Z = World->ZoneAt(Ear);
	const float N = Night(E), Day = 1.f - N, Dw = Dawn(E), Li = LifeSeason(E), V = float(World->WindAt(GetWorld(), Ear).Size()), Calm = Ramp(V, 11.f, 4.f), Snow = Ramp(E.SnowCover, 0.1f, 0.5f);
	const float Shore = Ramp(FMath::Abs(Z.LakeDist), 160.f, 20.f), Warm = Ramp(E.Temperature, 10.f, 19.f), Dry = 1.f - Ramp(E.Rain, 0.02f, 0.3f);
	const float Birds = Li * Day * Calm * (1.f + 1.6f * Dw) * (0.25f + 0.75f * Z.Canopy);
	struct FRow { const TCHAR* Name; float Rate; float Min, Max; float Up; float Db; bool bAnimal; int32 Where; };   // Rate per minute; Where: 0 anywhere, 1 under trees, 2 near the lake edge
	const FRow T[] = {
		{ TEXT("life_whistle"), 1.5f * Birds, 25, 110, 9, 0, true, 1 }, { TEXT("life_trill"), 1.0f * Birds, 22, 80, 8, 0, true, 1 }, { TEXT("life_warble"), 1.2f * Birds, 25, 90, 7, 0, true, 1 },
		{ TEXT("life_dove"), 0.5f * Birds, 50, 170, 12, 0, true, 1 }, { TEXT("life_rasp"), 0.45f * Birds, 40, 160, 14, 0, true, 0 }, { TEXT("life_peep"), 1.6f * Birds, 14, 45, 4, 0, true, 1 },
		{ TEXT("life_owl"), 0.5f * N * Calm * FMath::Max(0.25f, Li) * Z.Canopy, 90, 300, 14, 0, true, 1 },
		{ TEXT("life_frog"), 7.f * Shore * FMath::Max(N, 0.25f * Day * Dw) * Li * Warm, 15, 90, 0, 0, true, 2 },
		{ TEXT("life_flyby"), 1.2f * Day * Li * Warm * Calm * Dry, 2, 5, 0, 0, true, 0 },
		{ TEXT("life_rustle"), 1.8f * (0.35f + 0.65f * Li) * Dry * (0.3f + 0.7f * Z.Canopy) * (1.f - 0.6f * Snow), 6, 28, 0, 0, true, 1 },
		{ TEXT("branch_break_small"), 0.16f * Dry * Z.Canopy, 35, 90, 0, 52, true, 1 },
		{ TEXT("life_cone"), 0.7f * Z.Canopy * Z.Conifer * (1.f + V * 0.25f), 6, 40, 0, 0, false, 1 },
		{ TEXT("life_creak"), Z.Canopy * FMath::Clamp((V - 2.f) * 0.7f, 0.05f, 6.f), 10, 60, 7, 0, false, 1 },
		{ TEXT("water_drip"), 26.f * Z.Canopy * Ramp(E.Wetness, 0.3f, 0.9f) * Ramp(E.Rain, 0.25f, 0.03f) * (1.f - Snow), 2, 14, 0, 38, false, 1 },
		{ TEXT("ice_creak"), 0.9f * Ramp(E.IceCover, 0.3f, 0.7f) * Ramp(FMath::Abs(Z.LakeDist), 700.f, 100.f), 60, 400, 0, 84, false, 2 },
	};
	const float Rate = CVarSndLife.GetValueOnGameThread();
	for (const FRow& R : T)
	{
		const float Dice = LifeRng.FRand(); if (Dice > R.Rate * Rate * Dt / 60.f) continue;
		// four tries to find a fitting place on a ring round the ear
		for (int32 k = 0; k < 4; ++k)
		{
			const float A = LifeRng.FRand() * 2 * PI, D = R.Min + (R.Max - R.Min) * FMath::Sqrt(LifeRng.FRand()), Pi = LifeRng.FRandRange(0.94f, 1.06f), Q = LifeRng.FRand();
			FVector P = Ear + FVector(FMath::Cos(A), FMath::Sin(A), 0) * D * 100.f; const FDinoSoundZone Zp = World->ZoneAt(P);
			if (R.Where == 1 && Zp.Canopy < 0.6f * Q) continue;
			if (R.Where == 2 && (FMath::Abs(Zp.LakeDist) > 25.f && Zp.LakeDist > 0) && !World->TestZone.IsSet()) continue;
			if (Zp.bKnown) P.Z = FMath::Max(double(Zp.Height * 100.f), Ear.Z - 30000.0) + (R.Up * (0.4f + 0.6f * Q) + 0.2f) * 100.f; else P.Z = Ear.Z - 150.f + R.Up * 60.f;
			if (R.bAnimal && LifeRng.FRand() < HushAt(P) * 1.02f) break;
			Play(FName(R.Name), P, R.Db, Pi);
			break;
		}
	}
}

// ---------------------------------------------------------------------------------------------------- hunter
static const TCHAR* StepName(EDinoSurface S, const FDinoSoundEnv& E, float& Db)
{
	const bool Soft = S != EDinoSurface::Water && S != EDinoSurface::Ice && S != EDinoSurface::Rock && S != EDinoSurface::Wood;
	if (Soft && E.SnowCover > 0.3f) { Db += 4.f; return TEXT("snow"); }
	switch (S)
	{
	case EDinoSurface::Mud: Db += 1; return TEXT("mud");
	case EDinoSurface::Moss: Db -= 6; return TEXT("moss");
	case EDinoSurface::Grass: Db -= 1; return TEXT("grass");
	case EDinoSurface::Gravel: case EDinoSurface::LakeBed: Db += 6; return TEXT("gravel");
	case EDinoSurface::Rock: case EDinoSurface::Wood: Db += 0; return TEXT("rock");
	case EDinoSurface::Water: Db += 10; return TEXT("water");
	case EDinoSurface::Snow: case EDinoSurface::Ice: Db += 4; return TEXT("snow");
	default: { const float Leaf = Ramp(FMath::Fmod(E.Season, 4.f), 2.2f, 2.8f) * (1.f - E.Wetness); Db += 4.f * Leaf - 3.f * E.Wetness; return Leaf > 0.45f ? TEXT("leaves") : TEXT("forest"); }
	}
}
void UDinoSoundSubsystem::HunterStep(EDinoSurface Su, const FVector& P, float Speed, int32 Stance)
{
	if (!World) return;
	float Db = Stance == 2 ? 24.f : Stance == 1 ? 28.f : Speed < 1.6f ? FMath::Lerp(33.f, 40.f, Ramp(Speed, 0.4f, 1.4f)) : Speed < 2.8f ? FMath::Lerp(40.f, 52.f, Ramp(Speed, 1.4f, 2.6f)) : FMath::Lerp(52.f, 60.f, Ramp(Speed, 2.6f, 5.f));
	const TCHAR* S = StepName(Su, World->Env, Db);
	FRandomStream R = FDinoRandom::Stream(TEXT("hstep"), Counter++);
	Play(FName(*FString::Printf(TEXT("step_%s_%s"), S, Speed > 2.f && Stance == 0 ? TEXT("run") : TEXT("slow"))), P, Db + R.FRandRange(-2.5f, 1.5f), R.FRandRange(0.95f, 1.05f));
	if (Su == EDinoSurface::Ice && R.FRand() < 0.25f) Play(TEXT("ice_creak"), P, 62.f, R.FRandRange(1.f, 1.2f));
	if (R.FRand() < (Speed > 2.f ? 0.8f : 0.35f)) Play2DIn(R.FRandRange(0.f, 0.15f), Speed > 2.f ? FName("gear_rustle") : FName("gear_cloth"), Speed > 2.f ? 1.f : 0.6f, R.FRandRange(0.93f, 1.07f));
}
void UDinoSoundSubsystem::HunterLand(EDinoSurface Su, const FVector& P, float Fall)
{
	if (!World) return;
	float Db = 50.f + 14.f * Ramp(Fall, 1.f, 7.f); const TCHAR* S = StepName(Su, World->Env, Db);
	Play(FName(*FString::Printf(TEXT("step_%s_land"), S)), P, Db); Play2DIn(0.04f, TEXT("gear_rustle"));
}

void UDinoSoundSubsystem::HunterSounds(float Dt)
{
	if (!bHunterGiven || !Hunter.bActive) return;
	const float X = Hunter.Exhaustion; static const FName Bc("breath_calm_loop"), Be("breath_effort_loop"), Bx("breath_exhausted_loop"), Hb("heart_beat");
	const float Hold = Hunter.bHoldingBreath ? -60.f : 0.f, Tau = Hunter.bHoldingBreath ? 0.12f : 0.5f;
	Loop(10, Bc, 25.f + Hold + Db10(Ramp(X, 0.4f, 0.2f)), EarFwd, 10.f, Tau, true);
	Loop(11, Be, 32.f + 14.f * X + Hold + Db10(FMath::Min(Ramp(X, 0.18f, 0.35f), Ramp(X, 0.85f, 0.65f))), EarFwd, 10.f, Tau, true);
	Loop(12, Bx, 36.f + 18.f * X + Hold + Db10(Ramp(X, 0.62f, 0.85f)), EarFwd, 10.f, Tau, true);
	if (Hunter.bHoldingBreath != bHeld) { bHeld = Hunter.bHoldingBreath; if (bHeld) Play2D(TEXT("breath_hold"), 0.8f); else if (HeldFor > 1.f) Play2D(TEXT("breath_release"), FMath::Clamp(HeldFor / 6.f, 0.5f, 1.4f)); HeldFor = 0; }
	if (bHeld) HeldFor += Dt;
	// the heart is heard when it is fast or when everything else is quiet
	const float Beat = FMath::Max(Ramp(Hunter.HeartBpm, 95.f, 165.f), Hunter.bHoldingBreath ? 0.25f + 0.3f * Ramp(HeldFor, 3.f, 8.f) : 0.f);
	BeatIn -= Dt;
	if (BeatIn <= 0) { BeatIn += 60.f / FMath::Clamp(Hunter.HeartBpm, 40.f, 200.f); if (BeatIn < 0) BeatIn = 0; if (Beat > 0.05f) Play2D(Hb, Lin(-20.f + 24.f * Beat)); }
	BrushIn -= Dt * Hunter.SpeedMs;
	if (Hunter.BrushDensity > 0.12f && BrushIn <= 0)
	{
		FRandomStream R = FDinoRandom::Stream(TEXT("brush"), Counter++); BrushIn = R.FRandRange(0.45f, 0.95f);
		if (Hunter.SpeedMs > 0.2f) Play(TEXT("brush_fern"), Ear + EarRight * R.FRandRange(-70.f, 70.f) - FVector(0, 0, 80), 34.f + 9.f * Hunter.BrushDensity + 5.f * Ramp(Hunter.SpeedMs, 0.8f, 4.f), R.FRandRange(0.92f, 1.08f));
	}
}

// ---------------------------------------------------------------------------------------------------- rifle
void UDinoSoundSubsystem::Shot(const FVector& M, const FVector& Direction)
{
	if (!World) return;
	Hush(M, 70000.f, 1.f, 75.f);
	if (!bReady) return;
	LastShot = Now;
	const float D = float(FVector::Dist(M, Ear)) * 0.01f; const FVector Dir = Direction.GetSafeNormal(1e-4, EarFwd);
	static const FName Tl[3] = { "rifle_tail_forest", "rifle_tail_open", "rifle_tail_lake" };
	auto Place = [&](FName N, float L, const FVector& P, float Delay, float Trim = 0) { if (const int32* I = Index.Find(N)) if (Start(*I, P, L, FDinoRandom::Stream(TEXT("shot"), Counter++).FRandRange(0.98f, 1.02f), nullptr, false, true, Delay)) { Active.Last().Trim = Trim; if (Active.Last().bStarted) Drive(Active.Last(), 0.f); } };
	if (D < 30.f)
	{
		if (const int32* I = Index.Find(N_ShotClose)) Start(*I, Ear, 140.f - 0.5f * D, 1.f, nullptr, true, false, D / C343);
		const float K[3] = { EarPlace.Forest, EarPlace.Meadow, EarPlace.Lake }, L[3] = { 101.f, 95.f, 100.f };
		for (int32 i = 0; i < 3; ++i) if (K[i] > 0.1f) Place(Tl[i], L[i], Ear + Dir * 1000.f, D / C343, Db10(K[i]));
		Deaf = FMath::Max(Deaf, FMath::Lerp(20.f, 8.f, Ramp(D, 1.f, 30.f)));
		if (D < 6.f) Play2DIn(0.03f, TEXT("life_ear_ring"));
		return;
	}
	Place(N_ShotFar, 141.f - 20.f * FMath::LogX(10.f, D) - 0.006f * D - 0.6f * World->TerrainLoss(M, Ear), M, D / C343);
	// the bullet passes the listener: crack from the nearest point of its way, ahead of the report
	const float Along = float((Ear - M) | Dir) * 0.01f;
	if (Along > 20.f && Along < 900.f)
	{
		const FVector Q = M + Dir * Along * 100.f; const float Miss = float(FVector::Dist(Q, Ear)) * 0.01f, V = 890.f * FMath::Exp(-Along / 1500.f);
		if (Miss < 150.f && V > 400.f)
			if (const int32* I = Index.Find(TEXT("rifle_crack_supersonic"))) Start(*I, Q, Defs[*I].Db, 1.f, nullptr, false, false, Along / (0.5f * (890.f + V)) + Miss * FMath::Sqrt(1.f / (C343 * C343) - 1.f / (V * V)));
	}
}
void UDinoSoundSubsystem::BulletHit(EDinoSurface S, const FVector& P)
{
	const TCHAR* N = TEXT("rifle_impact_dirt");
	switch (S)
	{
	case EDinoSurface::Flesh: N = TEXT("rifle_impact_flesh"); break; case EDinoSurface::Bone: N = TEXT("rifle_impact_bone"); break; case EDinoSurface::Armour: N = TEXT("rifle_impact_armour"); break;
	case EDinoSurface::Wood: N = TEXT("rifle_impact_wood"); break; case EDinoSurface::Rock: case EDinoSurface::Gravel: N = TEXT("rifle_impact_rock"); break; case EDinoSurface::Water: N = TEXT("rifle_impact_water"); break; default: break;
	}
	PlayIn(float(FVector::Dist(P, Ear)) * 0.01f / C343, N, P);
}

// ---------------------------------------------------------------------------------------------------- animals
static int32 MassClass(float Kg) { return Kg > 4500 ? 0 : Kg > 1200 ? 1 : Kg > 200 ? 2 : 3; }
static const TCHAR* const ClassName4[4] = { TEXT("giant"), TEXT("large"), TEXT("medium"), TEXT("light") };
void UDinoSoundSubsystem::AnimalStep(float Kg, EDinoSurface Su, const FVector& P, float Impact)
{
	if (!bReady) return;
	const int32 C = MassClass(Kg); const FDinoSoundEnv& E = World->Env; const TCHAR* S = TEXT("soil"); float Db = 0;
	const bool Snow = E.SnowCover > 0.3f && Su != EDinoSurface::Water;
	if (Snow || Su == EDinoSurface::Snow || Su == EDinoSurface::Ice) S = TEXT("snow");
	else if (Su == EDinoSurface::Mud) S = TEXT("mud"); else if (Su == EDinoSurface::Gravel || Su == EDinoSurface::Rock || Su == EDinoSurface::LakeBed) { S = TEXT("gravel"); Db += 3; }
	else if (Su == EDinoSurface::Water) { S = TEXT("water"); Db += 4; } else if (Su == EDinoSurface::Moss) Db -= 4;
	const FName N(*FString::Printf(TEXT("dstep_%s_%s"), ClassName4[C], S)); const float Ref[4] = { 7000, 2600, 420, 75 };
	FRandomStream R = FDinoRandom::Stream(TEXT("dstep"), Counter++); const float Rel = FMath::Clamp(Kg / Ref[C], 0.2f, 4.f);
	Play(N, P, DefaultDb(N) + Db + 8.f * FMath::LogX(10.f, Rel) + 6.f * (FMath::Clamp(Impact, 0.2f, 4.f) - 1.f) + R.FRandRange(-2.f, 2.f), FMath::Pow(Rel, -0.12f) * R.FRandRange(0.94f, 1.06f));
	if (C == 0 && Su != EDinoSurface::Water && R.FRand() < 0.07f * World->ZoneAt(P).Canopy) PlayIn(R.FRandRange(0.f, 0.08f), TEXT("branch_break_small"), P, 60.f, R.FRandRange(0.8f, 1.1f));
}
void UDinoSoundSubsystem::BodyFall(float Kg, const FVector& P)
{
	Play(FName(*FString::Printf(TEXT("fall_%s"), ClassName4[MassClass(Kg)])), P);
	if (Kg > 1200 && World && World->ZoneAt(P).Canopy > 0.4f) PlayIn(0.1f, TEXT("branch_break_big"), P, 76.f);
	Hush(P, 15000.f, 0.8f, 25.f);
}

static const TCHAR* const Sp[7] = { TEXT("tri"), TEXT("para"), TEXT("trex"), TEXT("dein"), TEXT("pachy"), TEXT("anky"), TEXT("galli") };
float UDinoSoundSubsystem::Voice(ADinosaur* A, EDinoVoice What, float X)
{
	if (!A || !bReady) return 0.f;
	const FDinoIndividual& W = A->Who; const int32 S = int32(W.Species); if (S < 0 || S > 6) return 0.f;
	const bool Young = W.Age < 0.55f; TArray<const TCHAR*, TInlineAllocator<4>> Try;
	switch (What)
	{
	case EDinoVoice::Contact: if (Young) { Try.Add(TEXT("calf")); Try.Add(TEXT("young")); } Try.Add(TEXT("contact")); break;
	case EDinoVoice::Alarm: Try.Add(TEXT("alarm")); break;
	case EDinoVoice::Threat: Try.Add(TEXT("hiss")); Try.Add(TEXT("alarm")); break;
	case EDinoVoice::Attack: Try.Add(TEXT("jaw")); Try.Add(TEXT("knock")); Try.Add(TEXT("swing")); Try.Add(TEXT("alarm")); break;
	case EDinoVoice::Pain: Try.Add(TEXT("pain")); break;
	case EDinoVoice::Dying: Try.Add(TEXT("dying")); break;
	case EDinoVoice::Young: Try.Add(TEXT("calf")); Try.Add(TEXT("young")); Try.Add(TEXT("contact")); break;
	case EDinoVoice::Flock: Try.Add(TEXT("flock")); Try.Add(TEXT("contact")); break;
	default: Try.Add(TEXT("idle")); break;
	}
	for (const TCHAR* T : Try)
	{
		const FName N(*FString::Printf(TEXT("%s_%s"), Sp[S], T)); const int32* I = Index.Find(N); if (!I) continue;
		// the voice of this one animal: size, age and a fixed personal shift
		FRandomStream Own = FDinoRandom::Stream(TEXT("voice"), W.Id * 131 + S); FRandomStream R = FDinoRandom::Stream(TEXT("call"), Counter++);
		const bool Baby = FCString::Strcmp(T, TEXT("calf")) == 0 || FCString::Strcmp(T, TEXT("young")) == 0;
		float P = FMath::Pow(FMath::Clamp(W.Size, 0.3f, 1.6f), -0.45f) * (1.f + Own.FRandRange(-0.055f, 0.055f)) * (W.bMale ? 0.98f : 1.03f);
		if (Young && !Baby) P *= 1.f + 0.35f * (0.55f - W.Age) / 0.55f;
		if (Baby) P = FMath::Clamp(P, 0.9f, 1.2f);
		P = FMath::Clamp(P * (1.f + 0.05f * (X - 0.5f)) * R.FRandRange(0.985f, 1.015f), 0.6f, 1.7f);
		const FVector Mouth = A->EyeLocation(); const FDinoSoundDef& D = Defs[*I];
		Play(N, Mouth, D.Db + 7.f * (X - 0.5f) + R.FRandRange(-1.5f, 1.5f) + 10.f * FMath::LogX(10.f, FMath::Clamp(W.Size, 0.3f, 1.5f)), P, A);
		return (D.Seconds.IsValidIndex(D.Last) ? D.Seconds[D.Last] : D.Seconds[0]) / P;
	}
	return 0.f;
}

void UDinoSoundSubsystem::AnimalSounds(float Dt)
{
	AnimalScan -= Dt;
	if (AnimalScan <= 0)
	{
		AnimalScan = 0.5f;
		for (TActorIterator<ADinosaur> It(GetWorld()); It; ++It)
		{
			const double D = FVector::DistSquared(It->GetActorLocation(), Ear);
			if (It->IsAlive() && It->Who.Species == EDinoSpecies::TRex && D < FMath::Square(25000.0)) Hush(It->GetActorLocation(), 9000.f, 0.92f, 22.f);
			if (D < FMath::Square(7000.0) && It->IsAlive() && !Animals.ContainsByPredicate([&](const FAnimalState& S) { return S.A.Get() == *It; }))
			{ FAnimalState S; S.A = *It; S.Key = 1000 + AnimalKeys++; Animals.Add(S); }
		}
		Animals.RemoveAll([&](const FAnimalState& S) { return !S.A.IsValid() || !S.A->IsAlive() || FVector::DistSquared(S.A->GetActorLocation(), Ear) > FMath::Square(9000.0); });
		Animals.StableSort([&](const FAnimalState& A, const FAnimalState& B) { return FVector::DistSquared(A.A->GetActorLocation(), Ear) < FVector::DistSquared(B.A->GetActorLocation(), Ear); });
	}
	int32 Breaths = 0;
	for (FAnimalState& S : Animals)
	{
		ADinosaur* A = S.A.Get(); if (!A) continue;
		const FVector P = A->GetActorLocation(); const float V = S.bInit && Dt > 0 ? FMath::Min(15.f, float(FVector::Dist2D(P, S.Last)) * 0.01f / Dt) : 0.f; S.Last = P; S.bInit = true;
		const int32 Si = FMath::Clamp(int32(A->Who.Species), 0, 6); const float D = float(FVector::Dist(P, Ear)) * 0.01f;
		const int32 Cl = MassClass(A->Who.MassKg); const float Near[4] = { 45, 32, 16, 9 };
		if (D < Near[Cl] && Breaths < 5)
		{
			++Breaths; const FName N(*FString::Printf(TEXT("%s_breath_loop"), Sp[Si]));
			LoopAt(S.Key, N, DefaultDb(N) + 9.f * Ramp(V, 1.5f, 7.f) + 12.f * Ramp(A->BloodLoss(), 0.1f, 0.6f), nullptr, A->EyeLocation());
		}
		// pushing through undergrowth
		S.Brush -= V * Dt;
		if (V > 0.35f && S.Brush <= 0)
		{
			FRandomStream R = FDinoRandom::Stream(TEXT("push"), Counter++); const FDinoSoundZone Z = World->ZoneAt(P);
			const float Dens = FMath::Clamp(Z.Canopy * 0.6f + Z.Broad * 0.5f - 0.7f * Z.Rock, 0.f, 1.f); const bool Big = Cl < 2; S.Brush = R.FRandRange(Big ? 2.f : 1.2f, Big ? 5.f : 4.f);
			if (R.FRand() < Dens) Play(Big ? FName("bush_push_big") : FName("bush_push_small"), A->ChestLocation(), (Big ? 60.f : 48.f) + 8.f * Ramp(V, 1.f, 8.f) + (Cl == 0 ? 3.f : 0.f), R.FRandRange(0.9f, 1.1f), A);
		}
	}
}

// ---------------------------------------------------------------------------------------------------- tick
void UDinoSoundSubsystem::ReadEar()
{
	UWorld* W = GetWorld(); FVector P, F, R;
	if (const APlayerController* C = W->GetFirstPlayerController()) { C->GetAudioListenerPosition(P, F, R); Ear = P; EarFwd = F; EarRight = R; bEarKnown = true; }
}

void UDinoSoundSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	if (!World) return;
	Now += Dt; ++Frame;
	World->Update(GetWorld(), Dt);
	Hushes.RemoveAll([this](const FHush& H) { return Now - H.T0 > H.Hold; });
	ReadEar();
	if (!bReady || !bEarKnown) return;
	const FPlace P = PlaceOf(World->ZoneAt(Ear)); const float K = Frame < 3 ? 1.f : 1.f - FMath::Exp(-Dt / 0.8f);
	EarPlace.Forest += (P.Forest - EarPlace.Forest) * K; EarPlace.Meadow += (P.Meadow - EarPlace.Meadow) * K; EarPlace.Lake += (P.Lake - EarPlace.Lake) * K;
	Deaf *= FMath::Exp(-Dt / (Deaf > 9.f ? 0.9f : 2.2f)); if (Deaf < 0.05f) Deaf = 0;
	WorldVol = FMath::FInterpConstantTo(WorldVol, WorldVolTo, Dt, WorldVolRate);

	if (!bOnlyAsked) { Ambience(Dt); SmallLife(Dt); }
	HunterSounds(Dt); AnimalSounds(Dt);

	for (int32 i = Active.Num() - 1; i >= 0; --i)
	{
		FDinoSoundActive& V = Active[i];
		bool Dead = !V.C || Now > V.End || (V.bStopping && V.Fade <= 0.f) || (V.bStarted && !V.C->IsPlaying() && Defs[V.Def].bLoop);
		if (V.Key)
		{
			// our loops: not asked for any more, or silent for two seconds
			if (V.Seen != Frame && !V.bStopping) { V.bStopping = true; V.FadeTo = 0; V.FadeRate = 1.2f; }
			V.Quiet = V.Smooth < 5.f && V.L0 < 6.f ? V.Quiet + Dt : 0.0; if (V.Quiet > 2.0) Dead = true;
		}
		if (Dead) { if (V.C) V.C->DestroyComponent(); Active.RemoveAt(i, 1, EAllowShrinking::No); }
	}
	for (FDinoSoundActive& V : Active) if (Now >= V.At) Drive(V, Dt);

	if (CVarSndDebug.GetValueOnGameThread() && Frame % 60 == 0)
	{
		FString S; for (const FDinoSoundActive& V : Active) if (V.bStarted) S += FString::Printf(TEXT(" %s:%.0f(%.0f)"), *Defs[V.Def].Name.ToString(), V.Out, V.L0);
		UE_LOG(LogDinoSound, Log, TEXT("t %.1f background %.1f hush %.2f deaf %.1f place %.2f/%.2f/%.2f voices %d%s"), Now, BackgroundDb(Ear), HushAt(Ear), Deaf, EarPlace.Forest, EarPlace.Meadow, EarPlace.Lake, Active.Num(), *S);
	}
}
