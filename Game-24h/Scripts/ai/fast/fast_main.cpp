// Entry point and the links of the fast simulation (stands in for AI/DinoAILinks.cpp).
#include "AI/DinoAISim.h"
#include "AI/DinoEcosystem.h"
#include "AI/DinoAILinks.h"
#include "AI/DinoAIParams.h"
#include "Core/DinoRandom.h"
#include "body_gen.h"
TAutoConsoleVariable<int32> CVarAIDebug("", 0, "");
void UDinoEcosystem::DebugDraw() const {}
/** Work/ai/trunks.bin: the planted trees. */
void UDinoEcosystem::LinkForest()
{
	struct FT { float X, Y, R; }; static std::vector<FT> T; static std::vector<int32> Start, Items; static bool bDone = false; constexpr double C = 800, O = 151200; constexpr int32 N = 379;
	if (Map.bSynthetic) return;
	if (!bDone)
	{
		bDone = true; FILE* F = std::fopen((GShimRoot + "/Work/ai/trunks.bin").c_str(), "rb"); if (!F) return; std::fseek(F, 0, SEEK_END); T.resize(size_t(std::ftell(F)) / sizeof(FT)); std::rewind(F); if (std::fread(T.data(), sizeof(FT), T.size(), F) != T.size()) T.clear(); std::fclose(F);
		auto Cell = [&](const FT& t) { return FMath::Clamp(int32((t.X + O) / C), 0, N - 1) * N + FMath::Clamp(int32((t.Y + O) / C), 0, N - 1); }; Start.assign(N * N + 1, 0); for (auto& t : T) ++Start[size_t(Cell(t)) + 1]; for (size_t i = 1; i < Start.size(); ++i) Start[i] += Start[i - 1];
		Items.resize(T.size()); std::vector<int32> P = Start; for (size_t i = 0; i < T.size(); ++i) Items[size_t(P[size_t(Cell(T[i]))]++)] = int32(i);
	}
	if (T.empty()) return;
	Map.TrunkProvider = [](const FVector2D& P, double R, TArray<FDinoAITrunk>& Out)
	{
		const int32 X0 = FMath::Clamp(int32((P.X - R - 100 + O) / C), 0, N - 1), X1 = FMath::Clamp(int32((P.X + R + 100 + O) / C), 0, N - 1), Y0 = FMath::Clamp(int32((P.Y - R - 100 + O) / C), 0, N - 1), Y1 = FMath::Clamp(int32((P.Y + R + 100 + O) / C), 0, N - 1);
		for (int32 X = X0; X <= X1; ++X) for (int32 Y = Y0; Y <= Y1; ++Y) for (int32 i = Start[size_t(X * N + Y)]; i < Start[size_t(X * N + Y + 1)]; ++i) { const FT& t = T[size_t(Items[size_t(i)])]; const double D = FMath::Square(t.X - P.X) + FMath::Square(t.Y - P.Y); const float Tr = FMath::Abs(t.R); if (D < FMath::Square(R + Tr)) Out.Add({ FVector2D(t.X, t.Y), Tr, t.R < 0 }); }
	};
}
void UDinoEcosystem::ShowSolid(AActor*) {}
void UDinoEcosystem::ReadNature(FDinoSky&) {}
bool UDinoEcosystem::ReadHunter(FDinoManView&) { return false; }
/** Work/ai/ground.bin, written by Scripts/ai/ground.py from Content/Data/world.bin: the real terrain. */
bool UDinoEcosystem::FillFromWorld()
{
	FILE* F = std::fopen((GShimRoot + "/Work/ai/ground.bin").c_str(), "rb"); if (!F) return false;
	const size_t M = size_t(FDinoAIMap::N) * FDinoAIMap::N; std::vector<float> A(M * 6); std::vector<uint8> Z(M); const bool bOk = std::fread(A.data(), 4, M * 6, F) == M * 6 && std::fread(Z.data(), 1, M, F) == M; std::fclose(F); if (!bOk) return false;
	Map.Fill([&](int32 X, int32 Y, const FVector2D&, FDinoGround& G) { const size_t I = size_t(X) * FDinoAIMap::N + size_t(Y); G.Z = A[I]; G.Depth = A[M + I]; G.Slope = A[2 * M + I]; G.Canopy = A[3 * M + I]; G.Trail = A[4 * M + I]; G.Flow = A[5 * M + I]; G.Zone = EDinoZone(Z[I]); G.bSolid = G.Slope > 48.f; });
	return true;
}
/** The same animals as in the game: Dino/DinoIndividuals.cpp, the numbers of the bodies come from fast.py (body_gen.h). */
FDinoIndividual DinoAILinks::MakeIndividual(EDinoSpecies Species, int32 Id, bool bCalf, FRandomStream&)
{
	const FFastBody* M = &GFastBody[int32(Species)];
	FRandomStream R = FDinoRandom::Stream(TEXT("individual"), Id * 31 + int32(Species));
	auto Gauss = [&R] { return (R.FRand() + R.FRand() + R.FRand() - 1.5f) / 1.5f; }; auto Trait = [&](float Mid, float Spread) { return FMath::Clamp(Mid + Gauss() * Spread, 0.f, 1.f); };
	FDinoIndividual I; I.Id = Id; I.Species = Species; I.bMale = R.FRand() < 0.5f; const float u = R.FRand(); int32 K = 0;
	if (!bCalf) { float Sum = 0; for (int32 J = 1; J < 4; ++J) Sum += FMath::Max(0.f, M->AgeMix[J]); float Pick = u * Sum; for (K = 1; K < 3; ++K) { Pick -= FMath::Max(0.f, M->AgeMix[K]); if (Pick < 0.f) break; } if (Sum <= 0.f) K = 2; }
	const float w = R.FRand(); I.Age = K == 0 ? FMath::Lerp(0.03f, 0.33f, w) : K == 1 ? FMath::Lerp(0.40f, 0.78f, w) : K == 2 ? FMath::Lerp(0.85f, 1.12f, w) : FMath::Lerp(1.15f, 1.35f, w);
	const float Grown = FMath::Min(1.f, FMath::Pow(I.Age / 0.95f, 0.75f)), Big = Gauss(); I.Size = FMath::Lerp(M->CalfSize, 1.f, Grown) * (I.bMale ? M->MaleSize : M->FemaleSize) * (1.f + M->SizeSpread * Big); if (I.Age > 1.15f) I.Size *= 1.02f;
	auto AdultValue = [K](float X, float Lo, float Hi) { if (K < 2 || Lo <= 0.f || Hi <= Lo) return X; const float W = (Hi - Lo) * .16f; if (X < Lo + W) return Lo + W * std::exp((X - Lo - W) / W); if (X > Hi - W) return Hi - W * std::exp((Hi - W - X) / W); return X; };
	if (M->LengthM > 0.f && M->MaxAdultM > 0.f) I.Size = AdultValue(I.Size * M->LengthM, M->MinAdultM, M->MaxAdultM) / M->LengthM;
	I.MassKg = AdultValue(M->MassKg * FMath::Pow(I.Size, 3.f) * (1.f + 0.05f * Gauss()), M->MinAdultKg, M->MaxAdultKg);
	const float c = R.FRand(); I.Coat = c < M->RareCoat ? 3 : c < 0.22f ? 1 : c < 0.40f ? 2 : 0; I.Scars = K == 0 ? 0.f : FMath::Clamp((I.Age - 0.4f) * 0.55f + 0.35f * Gauss() + (I.bMale ? 0.1f : 0.f), 0.f, 1.f);
	I.Boldness = Trait(I.bMale ? 0.56f : 0.46f, 0.38f); I.Caution = Trait(I.Age > 1.15f ? 0.65f : 0.5f, 0.38f); I.Curiosity = Trait(bCalf ? 0.75f : I.Age < 0.8f ? 0.65f : 0.42f, 0.35f);
	I.Sociability = Trait(bCalf ? 0.85f : 0.55f, 0.35f); I.Stamina = Trait(I.Age > 1.15f ? 0.4f : 0.55f, 0.35f); I.Reaction = FMath::Clamp(0.65f + 0.45f * Gauss() + (I.Age > 1.15f ? 0.2f : 0.f), 0.2f, 1.6f);
	return I;
}
TUniquePtr<IDinoBody> DinoAILinks::ActorBody(ADinosaur*, const FDinoMindParams&) { return nullptr; }
void DinoAILinks::Voice(ADinosaur*, FName, float, bool) {}
void DinoAILinks::Eat(ADinosaur*, float) {}
void DinoAILinks::Attack(ADinosaur*, FName, AActor*) {}
void DinoAILinks::EndAttack(ADinosaur*) {}
void DinoAILinks::BindHit(ADinosaur*, TFunction<void(AActor*, float)>) {}
void DinoAILinks::Place(AActor*, const FVector&, float) {}
void DinoAILinks::Tell(const FDinoMind&, const TCHAR*, const FString&, float) {}
void DinoAILinks::Hush(const UObject*, const FVector&, float, float, float) {}
#include "Capture/DinoCapture.h"
bool FDinoCapture::IsCapturing() { return false; }   // no clip here: the man can be noticed from the first moment
int64 FDinoCapture::Frame() { return -1; }
int main(int C, char** V) { GShimRoot = V[1]; std::string P; for (int i = 2; i < C; ++i) { std::string A = V[i]; const size_t E = A.find('='); if (E != std::string::npos && A.find(' ') != std::string::npos) A = A.substr(0, E + 1) + "\"" + A.substr(E + 1) + "\""; P += " " + A; } UDinoAISimLibrary::RunAISim(FString(P)); return 0; }
