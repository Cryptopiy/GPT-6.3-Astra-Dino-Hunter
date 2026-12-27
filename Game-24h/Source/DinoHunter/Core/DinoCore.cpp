#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Engine/World.h"
#include "Engine/Engine.h"

static int32 GDinoSeed = 1;
void FDinoRandom::SetSeed(int32 Seed) { GDinoSeed = Seed; }
int32 FDinoRandom::GetSeed() { return GDinoSeed; }
FRandomStream FDinoRandom::Stream(const TCHAR* Name, int32 Index)
{
	uint32 H = FCrc::StrCrc32(Name);
	H = HashCombineFast(H, ::GetTypeHash(GDinoSeed * 7919 + 13));
	H = HashCombineFast(H, ::GetTypeHash(Index * 104729 + 7));
	return FRandomStream(int32(H & 0x7fffffff));
}

UDinoStimulusSubsystem* UDinoStimulusSubsystem::Get(const UObject* Ctx)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoStimulusSubsystem>() : nullptr;
}

void UDinoStimulusSubsystem::EmitNoise(EDinoNoise Type, const FVector& Location, float LoudnessDb, AActor* Source)
{
	FDinoNoiseEvent E;
	E.Type = Type; E.Location = Location; E.Loudness = LoudnessDb; E.Source = Source; E.Time = GetWorld()->GetTimeSeconds();
	Recent.Add(E);
	OnNoise.Broadcast(E);
}

FVector UDinoStimulusSubsystem::WindAt(const FVector& P) const
{
	return WindProvider ? WindProvider(P) : FVector(1.5, 0.5, 0);
}

float UDinoStimulusSubsystem::LevelAt(const FDinoNoiseEvent& N, const FVector& Ear) const
{
	const FVector D = Ear - N.Location;
	const float Dist = FMath::Max(1.f, float(D.Size()) * 0.01f);
	float L = N.Loudness - 20.f * FMath::LogX(10.f, Dist) - 0.006f * Dist;
	if (CoverProvider) L -= FMath::Min(25.f, CoverProvider(N.Location, Ear));
	const FVector W = WindAt((N.Location + Ear) * 0.5);
	// downwind carries, upwind bends the sound away
	L += FMath::Clamp(float(FVector::DotProduct(W, D.GetSafeNormal())) * 0.8f * FMath::Min(1.f, Dist / 150.f), -10.f, 5.f);
	return L;
}

float UDinoStimulusSubsystem::MaskingAt(const FVector& Ear) const
{
	if (MaskingProvider) return MaskingProvider(Ear);
	return 24.f + 1.6f * float(WindAt(Ear).Size());
}

void UDinoStimulusSubsystem::RegisterScent(AActor* Actor, FName Kind, float Strength)
{
	UnregisterScent(Actor);
	FDinoScentSource S; S.Actor = Actor; S.Kind = Kind; S.Strength = Strength;
	Scents.Add(S);
}
void UDinoStimulusSubsystem::SetScentStrength(AActor* Actor, float Strength)
{
	for (FDinoScentSource& S : Scents) if (S.Actor.Get() == Actor) S.Strength = Strength;
}
void UDinoStimulusSubsystem::UnregisterScent(AActor* Actor)
{
	Scents.RemoveAll([Actor](const FDinoScentSource& S) { return !S.Actor.IsValid() || S.Actor.Get() == Actor; });
}

void UDinoStimulusSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	const double Now = GetWorld()->GetTimeSeconds();
	Recent.RemoveAll([Now](const FDinoNoiseEvent& E) { return Now - E.Time > 6.0; });

	PuffTimer += Dt;
	const bool bNew = PuffTimer >= 0.5f;
	if (bNew) PuffTimer = 0.f;
	for (int32 i = Puffs.Num() - 1; i >= 0; --i)
	{
		FPuff& P = Puffs[i];
		P.Age += Dt;
		if (P.Age > 150.f) { Puffs.RemoveAtSwap(i, EAllowShrinking::No); continue; }
		const FVector W = WindAt(P.Pos);
		P.Pos += FVector(W.X, W.Y, 0) * 70.0 * Dt; // near the ground the wind is slower than the reported speed
	}
	if (bNew)
	{
		for (int32 i = Scents.Num() - 1; i >= 0; --i)
		{
			const FDinoScentSource& S = Scents[i];
			if (!S.Actor.IsValid()) { Scents.RemoveAtSwap(i); continue; }
			FRandomStream R = FDinoRandom::Stream(TEXT("puff"), PuffCounter++);
			FPuff P;
			P.Pos = S.Actor->GetActorLocation() + FVector(R.FRandRange(-60, 60), R.FRandRange(-60, 60), 0);
			P.Age = 0; P.Strength = S.Strength; P.Kind = S.Kind; P.Actor = S.Actor;
			Puffs.Add(P);
		}
	}
}

float UDinoStimulusSubsystem::SmellAt(const FVector& Nose, FName Kind, FVector* OutUpwind, const AActor* Ignore) const
{
	float Sum = 0.f, Best = 0.f;
	for (const FPuff& P : Puffs)
	{
		if (P.Kind != Kind || (Ignore && P.Actor.Get() == Ignore)) continue;
		const float Sigma = 150.f + 38.f * P.Age;               // cm, spreads while drifting
		const float D2 = float(FVector::DistSquared2D(P.Pos, Nose));
		if (D2 > FMath::Square(3.f * Sigma)) continue;
		const float C = P.Strength * FMath::Exp(-D2 / (2.f * Sigma * Sigma)) * FMath::Square(150.f / Sigma) * 4.f;
		Sum += C;
		if (C > Best) { Best = C; if (OutUpwind) *OutUpwind = Nose - WindAt(Nose).GetSafeNormal2D() * FMath::Max(1000.f, P.Age * 100.f); }
	}
	return Sum;
}
