#include "Sound/DinoSoundDsp.h"
#include "AudioDevice.h"
#include "DSP/ConvolutionAlgorithm.h"
#include "DSP/FloatArrayMath.h"
#include "Features/IModularFeatures.h"
#include "IAudioExtensionPlugin.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/DelayedAutoRegister.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Sound/SoundSubmix.h"
#include "UObject/Package.h"

// ------------------------------------------------------------------ impulse responses
struct FDinoIr { TArray<float> L, R; };
static const TArray<FDinoIr>& Irs()
{
	static TArray<FDinoIr> A;
	static FCriticalSection Cs;
	FScopeLock Lock(&Cs);
	if (A.Num()) return A;
	A.SetNum(3);
	TArray<uint8> B;
	if (FFileHelper::LoadFileToArray(B, *(FPaths::ProjectContentDir() / TEXT("Data/audio_ir.bin"))) && B.Num() > 8)
	{
		const uint8* P = B.GetData(); const uint8* End = P + B.Num();
		const int32 Count = reinterpret_cast<const int32*>(P)[1]; P += 8;
		for (int32 i = 0; i < Count && i < 3; ++i)
		{
			const int32 N = *reinterpret_cast<const int32*>(P); const float Scale = *reinterpret_cast<const float*>(P + 4); P += 8;
			if (P + int64(N) * 4 > End) break;
			const int16* S = reinterpret_cast<const int16*>(P); P += int64(N) * 4;
			A[i].L.SetNumUninitialized(N); A[i].R.SetNumUninitialized(N);
			for (int32 k = 0; k < N; ++k) { A[i].L[k] = S[2 * k] * Scale; A[i].R[k] = S[2 * k + 1] * Scale; }
		}
	}
	else UE_LOG(LogTemp, Warning, TEXT("DinoSound: Content/Data/audio_ir.bin is missing, no echo"));
	return A;
}

class IDinoConvolver { public: TUniquePtr<Audio::IConvolutionAlgorithm> A; };

FDinoEcho::FDinoEcho() {}
FDinoEcho::~FDinoEcho() {}
void FDinoEcho::Init(const FSoundEffectSubmixInitData&) { Irs(); }
void FDinoEcho::OnPresetChanged()
{
	GET_EFFECT_SETTINGS(DinoEcho);
	if (Settings.Place != Place) { Place = Settings.Place; bBuilt = false; }
}
void FDinoEcho::Build()
{
	Conv.Reset(); Fill = 0;
	const FDinoIr& I = Irs()[FMath::Clamp(Place, 0, 2)];
	InMono.Reset(); InMono.SetNumZeroed(Block); OutL.Reset(); OutL.SetNumZeroed(Block); OutR.Reset(); OutR.SetNumZeroed(Block);
	bBuilt = true;
	if (!I.L.Num()) return;
	Audio::FConvolutionSettings S;
	S.BlockNumSamples = Block; S.NumInputChannels = 1; S.NumOutputChannels = 2; S.NumImpulseResponses = 2; S.MaxNumImpulseResponseSamples = I.L.Num();
	S.bEnableHardwareAcceleration = false;
	TUniquePtr<Audio::IConvolutionAlgorithm> A = Audio::FConvolutionFactory::NewConvolutionAlgorithm(S);
	if (!A) { UE_LOG(LogTemp, Warning, TEXT("DinoSound: no convolution, no echo")); return; }
	A->SetImpulseResponse(0, I.L.GetData(), I.L.Num()); A->SetImpulseResponse(1, I.R.GetData(), I.R.Num());
	A->SetMatrixGain(0, 0, 0, 1.f); A->SetMatrixGain(0, 1, 1, 1.f);
	Conv = MakeUnique<IDinoConvolver>(); Conv->A = MoveTemp(A);
	TailFrames = I.L.Num() + 2 * Block;
}
void FDinoEcho::OnProcessAudio(const FSoundEffectSubmixInputData& In, FSoundEffectSubmixOutputData& Out)
{
	// the device may ask for any number of frames (the recorder: 800), the convolution wants a power of two: fixed blocks, one block later
	const int32 F = In.NumFrames, C = In.NumChannels, OC = Out.NumChannels;
	if (!bBuilt) Build();
	float* O = Out.AudioBuffer->GetData(); const float* X = In.AudioBuffer->GetData();
	FMemory::Memzero(O, sizeof(float) * F * OC);
	if (!Conv) return;
	for (int32 i = 0; i < F; ++i)
	{
		const float M = C > 1 ? (X[i * C] + X[i * C + 1]) * 0.70710678f : X[i * C];
		O[i * OC] = OutL[Fill]; if (OC > 1) O[i * OC + 1] = OutR[Fill];
		InMono[Fill] = M; SilentFrames = FMath::Abs(M) > 1e-7f ? 0 : FMath::Min(SilentFrames + 1, 1 << 28);
		if (++Fill < Block) continue;
		Fill = 0;
		if (SilentFrames > TailFrames) { FMemory::Memzero(OutL.GetData(), sizeof(float) * Block); FMemory::Memzero(OutR.GetData(), sizeof(float) * Block); continue; }   // nothing rings any more
		const float* Ins[1] = { InMono.GetData() }; float* Outs[2] = { OutL.GetData(), OutR.GetData() };
		Conv->A->ProcessAudioBlock(Ins, Outs);
	}
}

// ------------------------------------------------------------------ output stage
void FDinoOut::Init(const FSoundEffectSubmixInitData& D)
{
	FMemory::Memzero(Delay); for (float& B : Box) B = 1.f;
	Sum = N; Env = 1.f; Head = Tail = 0; Pos = 0;
	Release = FMath::Exp(-1.f / (0.16f * FMath::Max(8000.f, D.SampleRate)));
}
void FDinoOut::OnPresetChanged()
{
	GET_EFFECT_SETTINGS(DinoOut);
	Makeup = FMath::Pow(10.f, Settings.MakeupDb / 20.f); Ceiling = FMath::Pow(10.f, Settings.CeilingDb / 20.f);
}
void FDinoOut::OnProcessAudio(const FSoundEffectSubmixInputData& In, FSoundEffectSubmixOutputData& Out)
{
	const int32 F = In.NumFrames, C = FMath::Min(In.NumChannels, 8), IC = In.NumChannels, OC = Out.NumChannels;
	const float* X = In.AudioBuffer->GetData(); float* O = Out.AudioBuffer->GetData();
	constexpr int32 Q = N * 2;
	for (int32 i = 0; i < F; ++i, ++Pos)
	{
		float Peak = 0.f, S[8];
		for (int32 c = 0; c < C; ++c)
		{
			float V = X[i * IC + c] * Makeup;
			if (!FMath::IsFinite(V)) V = 0.f;
			S[c] = V; Peak = FMath::Max(Peak, FMath::Abs(V));
		}
		// wanted gain, minimum over the look-ahead window, then a box average: reaches the wanted value exactly when the peak leaves the delay
		const float G = Peak > Ceiling ? Ceiling / Peak : 1.f;
		while (Tail != Head && MinVal[(Tail + Q - 1) % Q] >= G) Tail = (Tail + Q - 1) % Q;
		MinVal[Tail] = G; MinPos[Tail] = Pos; Tail = (Tail + 1) % Q;
		while (MinPos[Head] < Pos - N) Head = (Head + 1) % Q;
		const float M = MinVal[Head];
		Env = M < Env ? M : 1.f - (1.f - Env) * Release; if (Env > M) Env = M;
		const int32 K = int32(Pos % N);
		Sum += double(Env) - double(Box[K]); Box[K] = Env;
		const float Gain = FMath::Min(1.f, float(Sum / N));
		for (int32 c = 0; c < C; ++c)
		{
			const float D = Delay[c][K]; Delay[c][K] = S[c];
			if (c < OC) O[i * OC + c] = FMath::Clamp(D * Gain, -Ceiling, Ceiling);
		}
		for (int32 c = C; c < OC; ++c) O[i * OC + c] = 0.f;
	}
}

// ------------------------------------------------------------------ buses
FDinoBuses& FDinoBuses::Get(FAudioDevice* Device)
{
	static FDinoBuses B;
	if (!B.Out)
	{
		UPackage* P = GetTransientPackage();
		B.Out = NewObject<USoundSubmix>(P, TEXT("DinoOut")); B.Out->AddToRoot();
		UDinoOutPreset* O = NewObject<UDinoOutPreset>(P); O->AddToRoot(); O->Init();
		B.Out->SubmixEffectChain.Add(O);
		const TCHAR* Names[3] = { TEXT("DinoEchoForest"), TEXT("DinoEchoMeadow"), TEXT("DinoEchoLake") };
		for (int32 i = 0; i < 3; ++i)
		{
			B.Echo[i] = NewObject<USoundSubmix>(P, Names[i]); B.Echo[i]->AddToRoot();
			UDinoEchoPreset* E = NewObject<UDinoEchoPreset>(P); E->AddToRoot(); E->Settings.Place = i; E->Init();
			B.Echo[i]->SubmixEffectChain.Add(E);
			B.Echo[i]->ParentSubmix = B.Out; B.Out->ChildSubmixes.Add(B.Echo[i]);
		}
	}
	static TSet<uint32> Done;
	if (Device && !Done.Contains(Device->DeviceID))
	{
		Done.Add(Device->DeviceID);
		Device->RegisterSoundSubmix(B.Out, true);
		for (USoundSubmix* E : B.Echo) Device->RegisterSoundSubmix(E, true);
	}
	return B;
}

// ------------------------------------------------------------------ spatializer
// Mono: a point. Stereo: a front 30 m wide at the distance of the emitter (a river bank, a bed layer, a thunder cloud), so it turns with the head.
// Per ear: arrival time difference, head shadow (Brown/Duda), a mild level difference for loudspeakers; air absorption by distance; darker behind.
namespace
{
	constexpr int32 RingN = 256;           // samples, longest inter-aural delay is 32
	struct FEar { float D = 0, A = 1, G = 0, X1 = 0, Y1 = 0; };
	struct FChan { float Ring[RingN]; float Lp[4]; float Rear; float RearK; FEar E[2]; };
	struct FSrc { FChan C[2]; int32 W = 0; float AirA = 1; bool bFirst = true; };
}
class FDinoSpatial : public IAudioSpatialization
{
public:
	virtual void Initialize(const FAudioPluginInitializationParams P) override
	{
		Sr = P.SampleRate ? P.SampleRate : 48000; S.SetNum(P.NumSources); bReady = true;
		for (FSrc& X : S) Clear(X);
	}
	virtual bool IsSpatializationEffectInitialized() const override { return bReady; }
	using IAudioSpatialization::OnInitSource;
	virtual void OnInitSource(const uint32 Id, const FName&, USpatializationPluginSourceSettingsBase*) override { if (S.IsValidIndex(Id)) Clear(S[Id]); }
	virtual void OnReleaseSource(const uint32 Id) override { if (S.IsValidIndex(Id)) Clear(S[Id]); }
	virtual void ProcessAudio(const FAudioPluginSourceInputData& In, FAudioPluginSourceOutputData& Out) override
	{
		if (!S.IsValidIndex(In.SourceId) || !In.SpatializationParams) return;
		FSrc& Src = S[In.SourceId];
		const FSpatializationParams& P = *In.SpatializationParams;
		const int32 C = FMath::Clamp(In.NumChannels, 1, 2), F = In.AudioBuffer->Num() / FMath::Max(1, In.NumChannels);
		if (Out.AudioBuffer.Num() < F * 2) return;
		const float* X = In.AudioBuffer->GetData(); float* O = Out.AudioBuffer.GetData();
		FMemory::Memzero(O, sizeof(float) * F * 2);
		const float Dist = FMath::Max(1.f, P.Distance * 0.01f);
		const FVector Dir = P.EmitterPosition.GetSafeNormal(1e-6, FVector::ForwardVector);
		// four one-pole filters that together lose 0.026 dB per metre at 4 kHz (15 C, 70 % humidity)
		const float Fc = 4000.f / FMath::Sqrt(FMath::Max(1e-5f, FMath::Pow(10.f, 0.1f * 0.0065f * Dist) - 1.f));
		const float AirA = 1.f - FMath::Exp(-2.f * PI * FMath::Min(Fc, 90000.f) / Sr);
		const float DAir = Src.bFirst ? 0.f : (AirA - Src.AirA) / F; if (Src.bFirst) Src.AirA = AirA;
		const float Az0 = FMath::Atan2(float(Dir.Y), float(Dir.X)), Flat = FMath::Sqrt(FMath::Max(0.f, 1.f - float(Dir.Z * Dir.Z)));
		const float Half = C == 2 ? FMath::Atan(15.f / Dist) : 0.f, Point = 1.f - 0.9f * FMath::Clamp(P.NonSpatializedAmount, 0.f, 1.f);
		const float RearC = 1.f - FMath::Exp(-2.f * PI * 3800.f / Sr);
		for (int32 c = 0; c < C; ++c)
		{
			FChan& K = Src.C[c];
			const float Az = Az0 + (C == 2 ? (c ? Half : -Half) : 0.f);
			const float Side = FMath::Clamp(FMath::Sin(Az) * Flat * Point, -1.f, 1.f), Fwd = FMath::Cos(Az) * Flat;
			const float RearK = 0.42f * FMath::Clamp(-Fwd, 0.f, 1.f) * Point;
			float TD[2], TA[2], TG[2];
			for (int32 e = 0; e < 2; ++e)
			{
				const float Se = e ? Side : -Side;                                   // +1 = sound on the side of this ear
				const float Th = FMath::Acos(FMath::Clamp(Se, -1.f, 1.f));           // angle from the ear axis
				const float T = Se >= 0 ? -0.0875f / 343.f * Se : 0.0875f / 343.f * (Th - HALF_PI);
				TD[e] = 14.f + T * Sr;                                               // Woodworth
				const float Al = (1.05f + 0.95f * FMath::Cos(1.2f * Th)) / 0.756f;
				TA[e] = FMath::Lerp(1.f, Al, 0.7f);
				TG[e] = FMath::Sqrt(0.5f * (1.f + 0.6f * Se));
			}
			float DD[2], DA[2], DG[2];
			for (int32 e = 0; e < 2; ++e)
			{
				FEar& E = K.E[e];
				if (Src.bFirst) { E.D = TD[e]; E.A = TA[e]; E.G = TG[e]; K.RearK = RearK; }
				DD[e] = (TD[e] - E.D) / F; DA[e] = (TA[e] - E.A) / F; DG[e] = (TG[e] - E.G) / F;
			}
			const float DR = (RearK - K.RearK) / F;
			const float B = 2.f * 343.f / 0.0875f, Q = 2.f * Sr, Den = 1.f / (B + Q), A1 = (B - Q) * Den;
			float Air = Src.AirA; int32 W = Src.W;
			for (int32 i = 0; i < F; ++i)
			{
				float V = X[i * C + c] + 1e-20f;
				for (float& L : K.Lp) { L += Air * (V - L); V = L; }
				Air += DAir;
				K.Rear += RearC * (V - K.Rear); V = FMath::Lerp(V, K.Rear, K.RearK); K.RearK += DR;
				W = (W + 1) & (RingN - 1); K.Ring[W] = V;
				for (int32 e = 0; e < 2; ++e)
				{
					FEar& E = K.E[e];
					const int32 I = int32(E.D); const float T = E.D - I;
					const float Y0 = K.Ring[(W - I) & (RingN - 1)], Ym = K.Ring[(W - I + 1) & (RingN - 1)], Y1 = K.Ring[(W - I - 1) & (RingN - 1)], Y2 = K.Ring[(W - I - 2) & (RingN - 1)];
					const float C1 = 0.5f * (Y1 - Ym), C2 = Ym - 2.5f * Y0 + 2.f * Y1 - 0.5f * Y2, C3 = 0.5f * (Y2 - Ym) + 1.5f * (Y0 - Y1);
					const float R = ((C3 * T + C2) * T + C1) * T + Y0;
					const float Y = ((B + E.A * Q) * R + (B - E.A * Q) * E.X1) * Den - A1 * E.Y1;
					E.X1 = R; E.Y1 = Y; O[i * 2 + e] += Y * E.G;
					E.D += DD[e]; E.A += DA[e]; E.G += DG[e];
				}
			}
			for (int32 e = 0; e < 2; ++e) { K.E[e].D = TD[e]; K.E[e].A = TA[e]; K.E[e].G = TG[e]; }
			K.RearK = RearK;
			if (c == C - 1) { Src.W = W; }
		}
		Src.AirA = AirA; Src.bFirst = false;
	}
private:
	static void Clear(FSrc& X) { FMemory::Memzero(&X, sizeof(X)); X.bFirst = true; X.AirA = 1.f; }
	TArray<FSrc> S; float Sr = 48000.f; bool bReady = false;
};
class FDinoSpatialFactory : public IAudioSpatializationFactory
{
public:
	virtual FString GetDisplayName() override { return TEXT("DinoSpatial"); }
	virtual bool SupportsPlatform(const FString&) override { return true; }
	virtual int32 GetMaxSupportedChannels() override { return 2; }
	virtual TAudioSpatializationPtr CreateNewSpatializationPlugin(FAudioDevice*) override { return MakeShared<FDinoSpatial, ESPMode::ThreadSafe>(); }
};
static FDinoSpatialFactory GDinoSpatialFactory;
/** Runs when the module loads (before the first audio device exists): the plugin and the number of voices need no entry in the project's ini. */
static FDelayedAutoRegisterHelper GDinoSpatialRegister(EDelayedRegisterRunPhase::ObjectSystemReady, []
{
	IModularFeatures::Get().RegisterModularFeature(IAudioSpatializationFactory::GetModularFeatureName(), &GDinoSpatialFactory);
	const TCHAR* Sec = TEXT("/Script/WindowsTargetPlatform.WindowsTargetSettings");
	if (GConfig)
	{
		GConfig->SetString(Sec, TEXT("SpatializationPlugin"), TEXT("DinoSpatial"), GEngineIni);
		GConfig->SetString(Sec, TEXT("AudioMaxChannels"), TEXT("96"), GEngineIni);
	}
});
