#include "Sound/DinoSoundWorld.h"
#include "Core/DinoStimulus.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#if __has_include("Nature/NatureSubsystem.h")
#include "Nature/NatureSubsystem.h"
#define DINO_SOUND_NATURE 1
#else
#define DINO_SOUND_NATURE 0
#endif

bool FDinoSoundWorld::Load()
{
	TArray<uint8> B;
	if (!FFileHelper::LoadFileToArray(B, *(FPaths::ProjectContentDir() / TEXT("Data/audio_world.bin")), FILEREAD_Silent) || B.Num() < 20)
	{
		UE_LOG(LogTemp, Warning, TEXT("DinoSound: Content/Data/audio_world.bin is missing, using a plain forest"));
		return false;
	}
	const uint8* P = B.GetData();
	if (FMemory::Memcmp(P, "DSW1", 4) != 0) return false;
	const int32 M = *reinterpret_cast<const int32*>(P + 4); Step = *reinterpret_cast<const float*>(P + 8); Half = *reinterpret_cast<const float*>(P + 12);
	const int32 K = *reinterpret_cast<const int32*>(P + 16); P += 20;
	const int64 M2 = int64(M) * M;
	if (B.Num() < 20 + M2 * 10 + int64(K) * 20) return false;
	auto Plane8 = [&](TArray<uint8>& A) { A.SetNumUninitialized(M2); FMemory::Memcpy(A.GetData(), P, M2); P += M2; };
	auto Plane16 = [&](TArray<int16>& A) { A.SetNumUninitialized(M2); FMemory::Memcpy(A.GetData(), P, M2 * 2); P += M2 * 2; };
	Plane8(Canopy); Plane8(Conifer); Plane8(Broad); Plane8(Grass); Plane8(Rock); Plane8(WaterDb); Plane16(Height); Plane16(LakeDist);
	Cells.SetNum(K);
	for (FDinoWaterCell& C : Cells) { const float* F = reinterpret_cast<const float*>(P); C.P = FVector3f(F[0], F[1], F[2]); C.Power = F[3]; C.Type = uint8(F[4]); P += 20; }
	N = M;
	return true;
}

bool FDinoSoundWorld::Cell(const FVector& Cm, int32& I, float& Fx, float& Fy) const
{
	if (N < 2) return false;
	const float X = FMath::Clamp((float(Cm.X) * 0.01f + Half) / Step, 0.f, N - 1.001f), Y = FMath::Clamp((float(Cm.Y) * 0.01f + Half) / Step, 0.f, N - 1.001f);
	const int32 Ix = int32(X), Iy = int32(Y); Fx = X - Ix; Fy = Y - Iy; I = Ix * N + Iy;
	return true;
}
template <class T> static float Bi(const TArray<T>& A, int32 I, int32 N, float Fx, float Fy)
{
	return FMath::Lerp(FMath::Lerp(float(A[I]), float(A[I + 1]), Fy), FMath::Lerp(float(A[I + N]), float(A[I + N + 1]), Fy), Fx);
}
FDinoSoundZone FDinoSoundWorld::ZoneAt(const FVector& Cm) const
{
	if (TestZone.IsSet()) return TestZone.GetValue();
	FDinoSoundZone Z; int32 I; float Fx, Fy;
	if (!Cell(Cm, I, Fx, Fy)) { Z.Canopy = 0.8f; Z.Conifer = 0.8f; Z.Broad = 0.2f; Z.Height = float(Cm.Z) * 0.01f - 1.6f; return Z; }
	Z.bKnown = true;
	Z.Canopy = Bi(Canopy, I, N, Fx, Fy) / 255.f; Z.Conifer = Bi(Conifer, I, N, Fx, Fy) / 255.f; Z.Broad = Bi(Broad, I, N, Fx, Fy) / 255.f;
	Z.Grass = Bi(Grass, I, N, Fx, Fy) / 255.f; Z.Rock = Bi(Rock, I, N, Fx, Fy) / 255.f;
	Z.WaterDb = bTestDry ? 0.f : Bi(WaterDb, I, N, Fx, Fy) * 0.5f; Z.Height = Bi(Height, I, N, Fx, Fy) * 0.1f; Z.LakeDist = Bi(LakeDist, I, N, Fx, Fy) * 0.1f;
	return Z;
}
float FDinoSoundWorld::TerrainLoss(const FVector& A, const FVector& B) const
{
	if (N < 2 || TestZone.IsSet()) return 0.f;
	const double D = FVector::Dist(A, B) * 0.01; if (D < 15) return 0.f;
	const int32 K = FMath::Clamp(int32(D / 8.0), 3, 90); double Best = 0;
	int32 I; float Fx, Fy;
	auto H = [&](const FVector& P) { Cell(P, I, Fx, Fy); return Bi(Height, I, N, Fx, Fy) * 0.1; };
	// the map is coarse and test cameras may float: both ends sit at least 1.2 m above the coarse ground
	const double Za = FMath::Max(A.Z * 0.01, H(A) + 1.2), Zb = FMath::Max(B.Z * 0.01, H(B) + 1.2);
	for (int32 k = 1; k < K; ++k)
	{
		const double T = double(k) / K; const FVector P = FMath::Lerp(A, B, T);
		const double Over = H(P) - FMath::Lerp(Za, Zb, T); if (Over <= 0) continue;
		const double D1 = D * T, D2 = D - D1;
		Best = FMath::Max(Best, FMath::Sqrt(D1 * D1 + Over * Over) + FMath::Sqrt(D2 * D2 + Over * Over) - D);   // detour over the ridge
	}
	return Best > 0 ? FMath::Min(24.f, 10.f * FMath::LogX(10.f, 3.f + 20.f * float(2.0 * Best / 0.68))) : 0.f;   // Maekawa
}
float FDinoSoundWorld::CoverAlong(const FVector& A, const FVector& B) const
{
	if (TestZone.IsSet()) return TestZone->Canopy;
	const int32 K = FMath::Clamp(int32(FVector::Dist(A, B) / 1500.0), 1, 24); float S = 0; int32 I; float Fx, Fy;
	if (N < 2) return 0.8f;
	for (int32 k = 0; k <= K; ++k) { Cell(FMath::Lerp(A, B, double(k) / K), I, Fx, Fy); S += Bi(Canopy, I, N, Fx, Fy); }
	return S / (255.f * (K + 1));
}
void FDinoSoundWorld::SumWater(const FVector& Ear, int32 Type, const FVector2D& Side, FWaterSum Out[2]) const
{
	Out[0] = Out[1] = FWaterSum();
	if (bTestDry) return;
	const FVector3f E(float(Ear.X) * 0.01f, float(Ear.Y) * 0.01f, float(Ear.Z) * 0.01f);
	for (const FDinoWaterCell& C : Cells)
	{
		if (C.Type != Type) continue;
		const FVector3f R = C.P - E; const float D2 = R.SizeSquared();
		if (D2 > 420.f * 420.f) continue;
		const float D = FMath::Sqrt(D2), W = C.Power / (D2 + 9.f) * FMath::Pow(10.f, -0.0018f * D) * FMath::Square(1.f - D / 420.f);
		const float S = (R.X * float(Side.X) + R.Y * float(Side.Y)) / FMath::Max(D, 3.f), R1 = 0.5f + 0.5f * FMath::Clamp(S * 2.f, -1.f, 1.f);
		for (int32 k = 0; k < 2; ++k)
		{
			const double Q = W * (k ? R1 : 1.f - R1); FWaterSum& O = Out[k];
			O.E += Q; O.D += Q * D; O.C += FVector2D(R.X, R.Y) * (Q / FMath::Max(D, 1.f)); O.Z += Q * R.Z;
		}
	}
}

FVector FDinoSoundWorld::WindAt(UWorld* W, const FVector& P) const
{
	if (!bTestEnv) if (const UDinoStimulusSubsystem* S = W->GetSubsystem<UDinoStimulusSubsystem>()) if (S->WindProvider) return S->WindProvider(P);
	// own gusts while there is no Nature: waves of 60..200 m that travel with the wind
	const float Yaw = FMath::DegreesToRadians(TestWindYaw); const FVector D(FMath::Cos(Yaw), FMath::Sin(Yaw), 0);
	const double X = (P | D) * 0.01 - Clock * FMath::Max(1.f, TestWind) * 1.2, Y = (P.X * -D.Y + P.Y * D.X) * 0.01;
	const double G = 0.5 * FMath::Sin(X / 21.0 + 0.7 * FMath::Sin(Y / 40.0)) + 0.3 * FMath::Sin(X / 9.3 + 1.3 + Y / 55.0) + 0.2 * FMath::Sin(Clock * 0.21 + Y / 90.0);
	return D * (TestWind * FMath::Max(0.1, 1.0 + TestGust * G));
}

void FDinoSoundWorld::Update(UWorld* W, float Dt)
{
	Clock += Dt;
	for (FDinoThunder& T : Thunder) T.In -= Dt;
	if (bTestEnv) return;
#if DINO_SOUND_NATURE
	if (const UNatureSubsystem* S = W->GetSubsystem<UNatureSubsystem>())
	{
		Env.bMorning = S->GetHour() < 12.f && S->GetHour() > 0.f;
		Env.Hour = S->GetHour(); Env.Season = S->GetSeason(); Env.Rain = S->GetLook().Rain; Env.SnowFall = S->GetLook().SnowFall;
		Env.SnowCover = S->GetSurface().SnowCover; Env.Wetness = S->GetSurface().Wetness; Env.IceCover = S->GetSurface().IceCover;
		Env.LeafFall = S->GetPlants().LeafFall; Env.GrassDry = S->GetPlants().GrassDry; Env.SunElevation = S->GetSunElevation(); Env.Temperature = S->GetTemperature();
		const float Age = S->GetStrikeAge(); const FNatureStrike& K = S->GetStrike();
		if (Age < LastAge && Age < 5.f && K.Distance > 0) Thunder.Add({ K.Ground, K.Distance, FMath::Max(0.f, K.Distance / 340.f - Age), K.Strength });
		LastAge = Age;
	}
#endif
}
