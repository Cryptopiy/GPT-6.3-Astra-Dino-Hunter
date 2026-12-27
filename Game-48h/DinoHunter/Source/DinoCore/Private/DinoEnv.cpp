#include "DinoEnv.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "Stats/Stats.h"

namespace
{
	// The sun path of the fictional reserve. Azimuth is measured from +X (the twin peaks) to the right. The sun rises left of
	// the peaks, stands high behind the viewer at noon, so that the peaks, the far shore and the herds are lit from the front as in
	// the daytime references, and sets to the right of the peaks (Style/01, Style/03). In winter it stays low behind the viewer,
	// the last light reaches only the peaks (Style/04).
	struct FSunSeason { float Rise, Set, MaxElev, AzRise, AzSet; };
	const FSunSeason SunTable[4] = {
		{ 5.6f, 20.2f, 52.f, -10.f, 48.f },     // spring: an hour after sunrise the sun stands in the left tree of Style/01
		{ 4.8f, 21.0f, 61.f, -14.f, 45.f },     // summer
		{ 7.0f, 18.4f, 36.f, -46.f, 20.f },     // autumn: sinks behind the slope right of the peaks, Style/03
		{ 8.2f, 16.6f, 20.f, -122.f, 128.f },   // winter
	};

	/** The daily circle through sunrise, noon and sunset, T 0..1. */
	FVector SunOnCircle(float Az0, float Az1, float MaxElev, float T)
	{
		const FVector R = FRotator(0.f, Az0, 0.f).Vector(), St = FRotator(0.f, Az1, 0.f).Vector();
		const FVector N = FRotator(MaxElev, 180.f + 0.5f * (Az0 + Az1), 0.f).Vector();
		const FVector Axis = FVector::CrossProduct(N - R, St - R).GetSafeNormal();
		const FVector C = Axis * FVector::DotProduct(Axis, R);
		const FVector U = (R - C).GetSafeNormal();
		FVector V = FVector::CrossProduct(Axis, U);
		const double Rad = (R - C).Size();
		auto Angle = [&](const FVector& P) { double A = FMath::Atan2(FVector::DotProduct(P - C, V), FVector::DotProduct(P - C, U)); return A < 0.0 ? A + UE_DOUBLE_TWO_PI : A; };
		if (Angle(N) > Angle(St)) V = -V;
		const double AN = Angle(N), AS = Angle(St);
		const double A = T < 0.5f ? FMath::Lerp(0.0, AN, T * 2.0) : FMath::Lerp(AN, AS, T * 2.0 - 1.0);
		return (C + (U * FMath::Cos(A) + V * FMath::Sin(A)) * Rad).GetSafeNormal();
	}

	float WrapSeason(float P) { P = FMath::Fmod(P, 4.f); return P < 0.f ? P + 4.f : P; }

	template <typename F>
	float SeasonLerp(float Pos, F&& Get)
	{
		const float P = WrapSeason(Pos);
		const int32 A = FMath::FloorToInt(P) & 3;
		return FMath::Lerp(Get(A), Get((A + 1) & 3), P - FMath::FloorToFloat(P));
	}

	float Curve(float Pos, float Spring, float Summer, float Autumn, float Winter)
	{
		const float V[4] = { Spring, Summer, Autumn, Winter };
		return SeasonLerp(Pos, [&](int32 i) { return V[i]; });
	}
}

UDinoEnvSubsystem* UDinoEnvSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoEnvSubsystem>() : nullptr;
}

const FDinoEnvState& UDinoEnvSubsystem::State(const UObject* WorldContext)
{
	static const FDinoEnvState Default;
	const UDinoEnvSubsystem* E = Get(WorldContext);
	return E ? E->S : Default;
}

bool UDinoEnvSubsystem::DoesSupportWorldType(const EWorldType::Type Type) const
{
	return Type == EWorldType::Game || Type == EWorldType::PIE;
}

TStatId UDinoEnvSubsystem::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoEnvSubsystem, STATGROUP_Tickables); }

UDinoEnvSubsystem::FTargets UDinoEnvSubsystem::TargetsFor(EDinoWeather W, EDinoSeason Season)
{
	//                        cloud  dark  fog   haze  rain  snow  storm wind
	FTargets T{};
	switch (W)
	{
	case EDinoWeather::Clear: T = { 0.28f, 0.00f, 0.10f, 0.25f, 0.0f, 0.0f, 0.0f, 2.2f }; break;
	case EDinoWeather::Fog:   T = { 0.55f, 0.05f, 1.00f, 0.70f, 0.0f, 0.0f, 0.0f, 0.6f }; break;
	case EDinoWeather::Rain:  T = { 0.92f, 0.45f, 0.30f, 0.65f, 0.6f, 0.0f, 0.0f, 4.5f }; break;
	case EDinoWeather::Storm: T = { 1.00f, 1.00f, 0.25f, 0.70f, 1.0f, 0.0f, 1.0f, 11.f }; break;
	case EDinoWeather::Snow:  T = { 0.90f, 0.15f, 0.35f, 0.75f, 0.0f, 0.8f, 0.0f, 2.5f }; break;
	default: break;
	}
	// Rain in deep winter falls as snow.
	if (Season == EDinoSeason::Winter && T.Rain > 0.f)
	{
		T.Snow = FMath::Max(T.Snow, T.Rain);
		T.Rain = 0.f;
	}
	return T;
}

void UDinoEnvSubsystem::SetNow(float Hour, EDinoWeather InWeather, EDinoSeason Season, int32 Seed)
{
	Rng.Initialize(Seed * 7919 + 17);
	S.Hour = FMath::Fmod(Hour + 24.f, 24.f);
	S.SeasonPos = SeasonFrom = SeasonTo = (float)(int32)Season;
	SeasonT = 1.f;
	Weather = InWeather;
	From = To = TargetsFor(Weather, Season);
	BlendT = 1.f;
	FastLeft = 0.f;
	ApplyWeather(To, 1.f);
	S.WindDirDeg = Rng.FRandRange(-180.f, 180.f);
	WindPhase = Rng.FRandRange(0.f, 1000.f);
	DeriveSeason();
	// What the ground remembers after such weather.
	S.Wetness = FMath::Clamp(FMath::Max(S.Rain * 1.6f, S.Fog * 0.35f), 0.f, 1.f);
	S.Puddles = FMath::Clamp(S.Rain * 1.2f, 0.f, 1.f);
	S.SnowCover = Season == EDinoSeason::Winter ? 0.85f : (S.SnowFall > 0.f ? 0.45f : 0.f);
	S.Ice = Season == EDinoSeason::Winter ? 0.7f : 0.f;
	DeriveSun();
	NextLightning = Rng.FRandRange(2.f, 6.f);
	PushParameters();
}

void UDinoEnvSubsystem::BlendWeather(EDinoWeather InWeather, float Seconds)
{
	From = { S.CloudCover, S.CloudDark, S.Fog, S.Haze, S.Rain, S.SnowFall, S.Storm, S.WindSpeed };
	To = TargetsFor(InWeather, S.Season());
	Weather = InWeather;
	BlendT = 0.f;
	BlendLen = FMath::Max(0.01f, Seconds);
}

void UDinoEnvSubsystem::BlendSeason(float SeasonPos, float Seconds)
{
	SeasonFrom = S.SeasonPos;
	SeasonTo = SeasonPos;
	SeasonT = 0.f;
	SeasonLen = FMath::Max(0.01f, Seconds);
}

void UDinoEnvSubsystem::FastForward(float ToHour, EDinoWeather InWeather, EDinoSeason Season, float RealSeconds)
{
	float Hours = FMath::Fmod(ToHour - S.Hour + 48.f, 24.f);
	if (Hours < 0.05f) Hours += 24.f;
	FastLeft = Hours;
	FastRate = Hours / FMath::Max(0.1f, RealSeconds);
	BlendWeather(InWeather, RealSeconds * 0.8f);
	float Target = (float)(int32)Season;
	while (Target < S.SeasonPos - 0.01f) Target += 4.f;
	if (FMath::Abs(Target - S.SeasonPos) > 0.01f) BlendSeason(Target, RealSeconds * 0.95f);
}

void UDinoEnvSubsystem::ApplyWeather(const FTargets& T, float A)
{
	S.CloudCover = FMath::Lerp(From.Cloud, T.Cloud, A);
	S.CloudDark = FMath::Lerp(From.Dark, T.Dark, A);
	S.Fog = FMath::Lerp(From.Fog, T.Fog, A);
	S.Haze = FMath::Lerp(From.Haze, T.Haze, A);
	// Precipitation starts late and stops early compared with the clouds.
	const float P = T.Rain + T.Snow > From.Rain + From.Snow ? FMath::SmoothStep(0.45f, 1.f, A) : FMath::SmoothStep(0.f, 0.55f, A);
	S.Rain = FMath::Lerp(From.Rain, T.Rain, P);
	S.SnowFall = FMath::Lerp(From.Snow, T.Snow, P);
	S.Storm = FMath::Lerp(From.Storm, T.Storm, P);
	S.WindSpeed = FMath::Lerp(From.Wind, T.Wind, A);
}

void UDinoEnvSubsystem::DeriveSeason()
{
	const float P = WrapSeason(S.SeasonPos);
	// Leaves: fresh in spring, full in summer, gold in autumn, falling between autumn and winter, budding before spring.
	if (P <= 1.f) { S.LeafAmount = FMath::Lerp(0.85f, 1.f, P); S.LeafAge = P; }
	else if (P <= 2.f) { S.LeafAmount = FMath::Lerp(1.f, 0.88f, P - 1.f); S.LeafAge = 1.f + FMath::SmoothStep(0.35f, 1.f, P - 1.f); }
	else if (P <= 3.f) { S.LeafAmount = FMath::Lerp(0.88f, 0.f, FMath::SmoothStep(0.05f, 0.75f, P - 2.f)); S.LeafAge = 2.f + FMath::Clamp((P - 2.f) * 1.6f, 0.f, 1.f); }
	else { S.LeafAmount = FMath::Lerp(0.f, 0.85f, FMath::SmoothStep(0.35f, 1.f, P - 3.f)); S.LeafAge = 0.f; }
	S.GrassDry = Curve(P, 0.12f, 0.22f, 0.75f, 1.f);
	S.FernAge = P <= 1.f ? 0.f : P <= 2.f ? FMath::SmoothStep(0.4f, 1.f, P - 1.f) : P <= 3.f ? 1.f + (P - 2.f) * 0.7f : FMath::Lerp(1.7f, 0.f, FMath::SmoothStep(0.5f, 1.f, P - 3.f));
	S.Bloom = Curve(P, 0.75f, 1.f, 0.05f, 0.f);
	S.FallenLeaves = P <= 1.f ? 0.1f * (1.f - P) : P <= 2.f ? 0.85f * (P - 1.f) * (P - 1.f) : P <= 3.f ? FMath::Lerp(0.85f, 0.6f, P - 2.f) : FMath::Lerp(0.6f, 0.1f, P - 3.f);
	S.TemperatureC = Curve(P, 10.f, 20.f, 7.f, -6.f) + 5.f * FMath::Clamp(S.SunElevationDeg / 30.f, -1.f, 1.f) - 4.f * S.Rain;
}

void UDinoEnvSubsystem::DeriveSun()
{
	const float P = S.SeasonPos;
	const float Rise = SeasonLerp(P, [](int32 i) { return SunTable[i].Rise; });
	const float Set = SeasonLerp(P, [](int32 i) { return SunTable[i].Set; });
	const float MaxE = SeasonLerp(P, [](int32 i) { return SunTable[i].MaxElev; });
	const float Az0 = SeasonLerp(P, [](int32 i) { return SunTable[i].AzRise; });
	const float Az1 = SeasonLerp(P, [](int32 i) { return SunTable[i].AzSet; });
	const float H = S.Hour;
	if (H >= Rise && H <= Set)
	{
		S.SunDir = SunOnCircle(Az0, Az1, MaxE, (H - Rise) / (Set - Rise));
	}
	else
	{
		// Below the horizon the sun returns by the shorter way: under the peaks in summer, so that the last glow stays over the water.
		const float Night = 24.f - (Set - Rise);
		const float T = FMath::Fmod(H - Set + 24.f, 24.f) / Night;
		const float Back = Az1 - Az0 > 180.f ? Az0 + 360.f : Az0;
		S.SunDir = FRotator(-(MaxE * 0.75f + 12.f) * FMath::Sin(T * UE_PI), FMath::Lerp(Az1, Back, T), 0.f).Vector();
	}
	const float Elev = FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp((float)S.SunDir.Z, -1.f, 1.f)));
	S.SunElevationDeg = Elev;
	S.DayLight = FMath::SmoothStep(-7.f, 6.f, Elev);

	// The moon crosses the sky from left to right during the night, never exactly opposite to the sun.
	const float NightLen = 24.f - (Set - Rise) + 3.f;
	const float Tm = FMath::Fmod(H - (Set - 1.5f) + 24.f, 24.f) / NightLen;
	const float ElevM = Tm <= 1.f ? 6.f + 40.f * FMath::Sin(Tm * UE_PI) : -20.f;
	S.MoonDir = FRotator(ElevM, FMath::Lerp(-75.f, 85.f, FMath::Clamp(Tm, 0.f, 1.f)), 0.f).Vector();
}

void UDinoEnvSubsystem::Accumulate(float G)
{
	// G: game seconds. Rates are per game minute at full intensity.
	const float M = G / 60.f;
	const float Cold = FMath::SmoothStep(3.f, -1.f, S.TemperatureC);
	const float Winter = FMath::Clamp(1.f - FMath::Abs(WrapSeason(S.SeasonPos) - 3.f) * 1.6f, 0.f, 1.f);
	const float Dry = (1.f - S.Rain) * (0.004f + 0.02f * S.DayLight * (1.f - S.CloudCover) + 0.002f * S.WindSpeed);
	S.Wetness = FMath::Clamp(S.Wetness + M * (S.Rain * 0.8f - Dry), S.Fog * 0.35f, 1.f);
	S.Puddles = FMath::Clamp(S.Puddles + M * (FMath::Max(0.f, S.Rain - 0.2f) * 0.25f - Dry * 0.6f), 0.f, 1.f);
	const float SnowTarget = FMath::Max(Winter * 0.85f, S.SnowFall > 0.05f ? 0.6f + 0.4f * Cold : 0.f);
	const float SnowRate = S.SnowCover < SnowTarget ? (S.SnowFall * 0.12f + Winter * 0.02f) : (0.01f + 0.05f * (1.f - Cold));
	S.SnowCover = FMath::FInterpConstantTo(S.SnowCover, SnowTarget, M, SnowRate);
	S.Ice = FMath::FInterpConstantTo(S.Ice, Winter * 0.75f, M, 0.02f);
}

FVector UDinoEnvSubsystem::WindAt(const FVector& Pos, double Time) const
{
	const float R = FMath::DegreesToRadians(S.WindDirDeg);
	const FVector2D Dir(FMath::Cos(R), FMath::Sin(R));
	// Gust fronts of about 60 m travel with the wind.
	const double Along = (Pos.X * Dir.X + Pos.Y * Dir.Y) / 6000.0 - FlowPhase;
	const float G = 0.5f + 0.5f * FMath::Sin((float)FMath::Fmod(Along, 1000.0) * UE_TWO_PI * 0.5f + 1.7f * FMath::Sin((float)(Along * 0.37)));
	const float Speed = S.WindSpeed * (0.55f + 0.9f * G * G);
	return FVector(Dir.X * Speed, Dir.Y * Speed, 0.f);
}

void UDinoEnvSubsystem::TriggerLightning(const FVector& Position, float Power)
{
	FlashT = 0.f;
	FlashPower = Power;
	S.FlashYawDeg = Position.Rotation().Yaw;
	OnLightning.Broadcast(Position, Power);
}

void UDinoEnvSubsystem::Tick(float Dt)
{
	Dt = FMath::Min(Dt, 0.25f);
	float GameSeconds = Dt;
	if (!bFreezeTime)
	{
		float DH = HoursPerSecond * Dt;
		if (FastLeft > 0.f)
		{
			DH = FMath::Min(FastRate * Dt, FastLeft);
			FastLeft -= DH;
			if (FastLeft <= 1e-4f) FastLeft = 0.f;
			// The ground must keep up with the time-lapse.
			GameSeconds = DH * 3600.f;
		}
		S.Hour += DH;
		if (S.Hour >= 24.f) { S.Hour -= 24.f; ++S.Day; }
	}
	if (BlendT < 1.f)
	{
		BlendT = FMath::Min(1.f, BlendT + Dt / BlendLen);
		ApplyWeather(To, FMath::SmoothStep(0.f, 1.f, BlendT));
	}
	if (SeasonT < 1.f)
	{
		SeasonT = FMath::Min(1.f, SeasonT + Dt / SeasonLen);
		S.SeasonPos = FMath::Lerp(SeasonFrom, SeasonTo, SeasonT);
		if (SeasonT >= 1.f) S.SeasonPos = SeasonFrom = SeasonTo = WrapSeason(SeasonTo);
	}
	if (bAutoWeather && FastLeft <= 0.f && BlendT >= 1.f)
	{
		AutoWeatherLeft -= Dt;
		if (AutoWeatherLeft <= 0.f)
		{
			AutoWeatherLeft = Rng.FRandRange(420.f, 1100.f);
			const float R = Rng.FRand();
			const bool bWinter = S.Season() == EDinoSeason::Winter;
			const bool bMorning = S.Hour > 3.f && S.Hour < 8.f;
			EDinoWeather W = EDinoWeather::Clear;
			if (R > 0.55f) W = bWinter ? EDinoWeather::Snow : EDinoWeather::Rain;
			if (R > 0.80f) W = bMorning ? EDinoWeather::Fog : W;
			if (R > 0.90f && !bWinter) W = EDinoWeather::Storm;
			BlendWeather(W, Rng.FRandRange(60.f, 150.f));
		}
	}
	DeriveSeason();
	DeriveSun();
	Accumulate(GameSeconds);

	const double Now = GetWorld()->GetTimeSeconds();
	const float N = 0.5f + 0.5f * FMath::PerlinNoise1D((float)Now * 0.23f + WindPhase);
	S.Gust = FMath::Clamp(N * N * 1.4f, 0.f, 1.f);
	PrevFlowPhase = FlowPhase;
	PrevSwayPhase = SwayPhase;
	FlowPhase += Dt * (0.12 + 0.03 * S.WindSpeed);
	SwayPhase += Dt * (0.9 + 0.16 * S.WindSpeed);
	S.WindDirDeg += Dt * 1.5f * FMath::PerlinNoise1D((float)Now * 0.05f + WindPhase * 1.3f);

	// Lightning: a main flash and one or two restrikes.
	if (S.Storm > 0.3f)
	{
		NextLightning -= Dt * S.Storm;
		if (NextLightning <= 0.f)
		{
			NextLightning = Rng.FRandRange(5.f, 17.f);
			const float Yaw = Rng.FRandRange(-180.f, 180.f);
			const float Dist = Rng.FRandRange(500.f, 4200.f);
			const FVector Dir = FRotator(0.f, Yaw, 0.f).Vector();
			TriggerLightning(Dir * Dist * 100.f, FMath::Clamp(1.25f - Dist / 5000.f, 0.25f, 1.f));
		}
	}
	FlashT += Dt;
	const float A = FMath::Exp(-FlashT * 16.f);
	const float B = FlashT > 0.09f ? 0.8f * FMath::Exp(-(FlashT - 0.09f) * 13.f) : 0.f;
	const float C = FlashT > 0.24f ? 0.55f * FMath::Exp(-(FlashT - 0.24f) * 6.f) : 0.f;
	S.Flash = FlashT < 1.5f ? FlashPower * FMath::Max3(A, B, C) : 0.f;

	PushParameters();
}

void UDinoEnvSubsystem::PushParameters()
{
	if (!bMpcTried)
	{
		bMpcTried = true;
		Mpc = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Materials/MPC_Dino.MPC_Dino"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	}
	if (!Mpc) return;
	UMaterialParameterCollectionInstance* I = GetWorld()->GetParameterCollectionInstance(Mpc);
	if (!I) return;
	const FVector Wind = S.WindVectorMS();
	// Four-component packs keep the collection small and cheap to update. Layout is documented in Shaders/DinoEnv.ush.
	I->SetVectorParameterValue(TEXT("EnvGround"), FLinearColor(S.Wetness, S.Puddles, S.SnowCover, S.Ice));
	I->SetVectorParameterValue(TEXT("EnvLeaf"), FLinearColor(S.LeafAmount, S.LeafAge, S.GrassDry, S.FernAge));
	I->SetVectorParameterValue(TEXT("EnvMisc"), FLinearColor(S.Bloom, S.FallenLeaves, S.Rain, S.SnowFall));
	I->SetVectorParameterValue(TEXT("EnvWind"), FLinearColor(Wind.X, Wind.Y, S.WindSpeed, S.Gust));
	// Wrapped so that floats stay exact; both values are shifted by the same amount.
	const double F0 = FMath::FloorToDouble(PrevFlowPhase / 1000.0) * 1000.0, S0 = FMath::FloorToDouble(PrevSwayPhase / (200.0 * UE_DOUBLE_PI)) * (200.0 * UE_DOUBLE_PI);
	I->SetVectorParameterValue(TEXT("EnvWindPhase"), FLinearColor(FlowPhase - F0, PrevFlowPhase - F0, SwayPhase - S0, PrevSwayPhase - S0));
	I->SetVectorParameterValue(TEXT("EnvSun"), FLinearColor(S.SunDir.X, S.SunDir.Y, S.SunDir.Z, S.DayLight));
	I->SetVectorParameterValue(TEXT("EnvSky"), FLinearColor(S.CloudCover, S.CloudDark, S.Flash, S.Fog));
}
