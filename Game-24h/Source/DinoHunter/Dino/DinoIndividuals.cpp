#include "Dino/Dinosaur.h"
#include "Dino/DinoBodyModel.h"
#include "Core/DinoRandom.h"

FString DinoIndividuals::SpeciesName(EDinoSpecies S) { return StaticEnum<EDinoSpecies>()->GetNameStringByValue(int64(S)); }
FString DinoIndividuals::AgeName(float A) { return A < 0.35f ? TEXT("calf") : A < 0.8f ? TEXT("subadult") : A < 1.15f ? TEXT("adult") : TEXT("old"); }
FString DinoIndividuals::CoatName(int32 C) { static const TCHAR* N[4] = {TEXT("normal"), TEXT("dark"), TEXT("pale"), TEXT("rare")}; return N[FMath::Clamp(C, 0, 3)]; }

FDinoIndividual DinoIndividuals::Make(EDinoSpecies Species, int32 Id, EDinoAgeClass AgeClass)
{
	const TSharedPtr<const FDinoBodyModel> M = FDinoBodyModel::Get(Species);
	FRandomStream R = FDinoRandom::Stream(TEXT("individual"), Id * 31 + int32(Species));
	auto Gauss = [&R] { return (R.FRand() + R.FRand() + R.FRand() - 1.5f) / 1.5f; };           // -1..1, bell shaped
	auto Trait = [&](float Mid, float Spread) { return FMath::Clamp(Mid + Gauss() * Spread, 0.f, 1.f); };
	FDinoIndividual I; I.Id = Id; I.Species = Species; I.bMale = R.FRand() < 0.5f;
	const float u = R.FRand();
	int32 K = AgeClass == EDinoAgeClass::Any ? 0 : int32(AgeClass) - 1;
	if (AgeClass == EDinoAgeClass::Any || AgeClass == EDinoAgeClass::Independent)
	{
		// Herd composition already includes the calves. Draw the rest from the
		// conditional distribution, preserving the subadult/adult/old proportions.
		const int32 First = AgeClass == EDinoAgeClass::Independent ? 1 : 0;
		float Sum = 0;
		for (int32 J = First; J < 4; ++J) Sum += FMath::Max(0.f,M->AgeMix[J]);
		float Pick = u * Sum;
		for (K = First; K < 3; ++K)
		{
			Pick -= FMath::Max(0.f,M->AgeMix[K]);
			if (Pick < 0.f) break;
		}
		if (Sum <= 0.f) K = 2;
	}
	const float w = R.FRand();
	I.Age = K == 0 ? FMath::Lerp(0.03f, 0.33f, w) : K == 1 ? FMath::Lerp(0.40f, 0.78f, w) : K == 2 ? FMath::Lerp(0.85f, 1.12f, w) : FMath::Lerp(1.15f, 1.35f, w);
	const float Grown = FMath::Min(1.f, FMath::Pow(I.Age / 0.95f, 0.75f));
	const float Big = Gauss();
	I.Size = FMath::Lerp(M->CalfSize, 1.f, Grown) * (I.bMale ? M->MaleSize : M->FemaleSize) * (1.f + M->SizeSpread * Big);
	if (I.Age > 1.15f) I.Size *= 1.02f;
	// Smooth tails retain individual differences between the largest bulls
	// instead of piling them all up at exactly the same record weight.
	auto AdultValue = [K](float X, float Lo, float Hi)
	{
		if (K < 2 || Lo <= 0.f || Hi <= Lo) return X;
		const float W = (Hi-Lo)*.16f;
		if (X < Lo+W) return Lo+W*FMath::Exp((X-Lo-W)/W);
		if (X > Hi-W) return Hi-W*FMath::Exp((Hi-W-X)/W);
		return X;
	};
	if (M->LengthM > 0.f && M->MaxAdultM > 0.f)
		I.Size = AdultValue(I.Size * M->LengthM, M->MinAdultM, M->MaxAdultM) / M->LengthM;
	I.MassKg = AdultValue(M->MassKg * FMath::Pow(I.Size, 3.f) * (1.f + 0.05f * Gauss()), M->MinAdultKg, M->MaxAdultKg);
	const float c = R.FRand(); I.Coat = c < M->RareCoat ? 3 : c < 0.22f ? 1 : c < 0.40f ? 2 : 0;
	I.Scars = K == 0 ? 0.f : FMath::Clamp((I.Age - 0.4f) * 0.55f + 0.35f * Gauss() + (I.bMale ? 0.1f : 0.f), 0.f, 1.f);
	const bool bCalf = K == 0;
	I.Boldness = Trait(I.bMale ? 0.56f : 0.46f, 0.38f); I.Caution = Trait(I.Age > 1.15f ? 0.65f : 0.5f, 0.38f); I.Curiosity = Trait(bCalf ? 0.75f : I.Age < 0.8f ? 0.65f : 0.42f, 0.35f);
	I.Sociability = Trait(bCalf ? 0.85f : 0.55f, 0.35f); I.Stamina = Trait(I.Age > 1.15f ? 0.4f : 0.55f, 0.35f); I.Reaction = FMath::Clamp(0.65f + 0.45f * Gauss() + (I.Age > 1.15f ? 0.2f : 0.f), 0.2f, 1.6f);
	// trophy: size against the best of the species, age of the horns, sex
	I.Trophy = FMath::Clamp(18.f + 42.f * FMath::Min(1.2f, Grown) + 22.f * Big + (I.bMale ? 8.f : 0.f) + (I.Age > 1.15f ? 8.f : 0.f) + (I.Coat == 3 ? 10.f : 0.f) + 6.f * Gauss() - (bCalf ? 40.f : 0.f), 1.f, 100.f);
	return I;
}
