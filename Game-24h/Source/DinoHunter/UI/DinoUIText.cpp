#include "UI/DinoUIText.h"
#include "DinoHunterModule.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

static TMap<FString, TPair<FString, FString>> GText;
static bool GEnglish = false, GLoaded = false;

void FDinoText::Reload()
{
	GText.Reset(); GLoaded = true;
	FString J; const FString F = FPaths::ProjectContentDir() / TEXT("Data/strings.json");
	if (!FFileHelper::LoadFileToString(J, *F)) { UE_LOG(LogDino, Error, TEXT("UI: no %s"), *F); return; }
	TSharedPtr<FJsonObject> O; TSharedRef<TJsonReader<>> R = TJsonReaderFactory<>::Create(J);
	if (!FJsonSerializer::Deserialize(R, O) || !O) { UE_LOG(LogDino, Error, TEXT("UI: %s is broken: %s"), *F, *R->GetErrorMessage()); return; }
	for (const auto& P : O->Values)
	{
		const TArray<TSharedPtr<FJsonValue>>& A = P.Value->AsArray();
		if (A.Num() == 2) GText.Add(FString(*P.Key), TPair<FString, FString>(A[0]->AsString(), A[1]->AsString()));
	}
}
void FDinoText::SetEnglish(bool b) { GEnglish = b; }
bool FDinoText::IsEnglish() { return GEnglish; }
FString FDinoText::Get(const TCHAR* Key)
{
	if (!GLoaded) Reload();
	if (const TPair<FString, FString>* P = GText.Find(Key)) return GEnglish ? P->Value : P->Key;
	UE_LOG(LogDino, Warning, TEXT("UI: no text for %s"), Key);
	return Key;
}
FString FDinoText::Fmt(const TCHAR* Key, std::initializer_list<FString> Args)
{
	FString S = Get(Key); int32 i = 0;
	for (const FString& A : Args) S.ReplaceInline(*FString::Printf(TEXT("{%d}"), i++), *A);
	return S;
}
FString FDinoText::Number(float V, int32 Dec)
{
	FString S = FString::Printf(TEXT("%.*f"), Dec, V), Frac;
	int32 Dot; if (S.FindChar(TEXT('.'), Dot)) { Frac = S.Mid(Dot + 1); S = S.Left(Dot); }
	const bool bNeg = S.StartsWith(TEXT("-")); if (bNeg) S = S.Mid(1);
	if (S.Len() > 3) for (int32 i = S.Len() - 3; i > 0; i -= 3) S.InsertAt(i, GEnglish ? TEXT(",") : TEXT("\u00A0"));
	if (bNeg) S = TEXT("-") + S;
	return Frac.IsEmpty() ? S : S + (GEnglish ? TEXT(".") : TEXT(",")) + Frac;
}
FString FDinoText::Weight(float Kg)
{
	const float Step = Kg > 2000 ? 10.f : Kg > 200 ? 5.f : 1.f;
	return Fmt(TEXT("u.kg"), { Number(FMath::RoundToFloat(Kg / Step) * Step) });
}
FString FDinoText::Clock(float H)
{
	int32 M = FMath::RoundToInt(FMath::Fmod(H + 24.f, 24.f) * 60.f) % 1440;
	return FString::Printf(TEXT("%d:%02d"), M / 60, M % 60);
}
const TCHAR* FDinoText::SpeciesKey(EDinoSpecies S)
{
	static const TCHAR* N[] = { TEXT("Triceratops"), TEXT("Parasaurolophus"), TEXT("TRex"), TEXT("Deinonychus"), TEXT("Pachycephalosaurus"), TEXT("Ankylosaurus"), TEXT("Gallimimus") };
	return N[FMath::Clamp(int32(S), 0, 6)];
}
FString FDinoText::Species(EDinoSpecies S) { return Get(FString(TEXT("sp.")) + SpeciesKey(S)); }
// towupper/towlower of the C locale leave Cyrillic alone
static TCHAR Big(TCHAR C) { const uint32 U = uint32(C); return U >= 0x430 && U <= 0x44F ? TCHAR(U - 0x20) : U == 0x451 ? TCHAR(0x401) : FChar::ToUpper(C); }
static TCHAR Small(TCHAR C) { const uint32 U = uint32(C); return U >= 0x410 && U <= 0x42F ? TCHAR(U + 0x20) : U == 0x401 ? TCHAR(0x451) : FChar::ToLower(C); }
FString FDinoText::Upper(const FString& S) { FString R = S; if (R.Len()) R[0] = Big(R[0]); return R; }
FString FDinoText::Lower(const FString& S) { FString R = S; for (int32 i = 0; i < R.Len(); ++i) R[i] = Small(R[i]); return R; }
static int32 CoatOf(const FString& C) { return C == TEXT("dark") || C == TEXT("1") ? 1 : C == TEXT("pale") || C == TEXT("2") ? 2 : C == TEXT("rare") || C == TEXT("3") ? 3 : 0; }
FString FDinoText::Animal(const FDinoTrophy& T)
{
	// the animal team gives "male"/"female", "calf"/"subadult"/"adult"/"old", "normal"/"dark"/"pale"/"rare"
	const bool bF = T.Sex.StartsWith(TEXT("f")), bCalf = T.Age == TEXT("calf");
	const TCHAR* A = T.Age == TEXT("subadult") || T.Age == TEXT("young") ? TEXT("young") : T.Age == TEXT("old") ? TEXT("old") : TEXT("adult");
	const FString Age = bCalf ? Get(TEXT("age.calf")) : Get(FString::Printf(TEXT("age.%s.%s"), A, bF ? TEXT("f") : TEXT("m"))), Sex = Get(bF ? TEXT("sex.f") : TEXT("sex.m"));
	FString R = bCalf ? Age : GEnglish ? Age + TEXT(" ") + Sex : Age + TEXT(" ") + Sex;
	if (const int32 C = CoatOf(T.Coat)) R += TEXT(", ") + Get(FString::Printf(TEXT("coat.%d"), C));
	return Upper(R);
}
FString FDinoText::Season(float S) { return Get(FString::Printf(TEXT("season.%d"), FMath::Clamp(int32(FMath::Fmod(S + 4.f, 4.f)), 0, 3))); }
FString FDinoText::Place(const FVector& L)
{
	struct A { const TCHAR* K; double X, Y, R; };   // metres, Docs/WORLD.md; R = how far the name reaches
	static const A Places[] = { { TEXT("Camp"), -120, -470, 70 }, { TEXT("Lake"), -165, -260, 260 }, { TEXT("Lake"), -650, -400, 620 }, { TEXT("River"), 640, 620, 170 }, { TEXT("River"), 250, 260, 150 }, { TEXT("River"), 1050, 980, 200 }, { TEXT("River"), -120, 30, 150 },
		{ TEXT("OldForest"), 150, -950, 560 }, { TEXT("AspenSlope"), 850, -50, 480 }, { TEXT("Meadow"), 250, 900, 520 }, { TEXT("Ledges"), -650, 650, 560 } };
	const TCHAR* Best = TEXT("None"); double BD = 1.6;
	for (const A& P : Places) { const double D = FMath::Sqrt(FMath::Square(L.X / 100 - P.X) + FMath::Square(L.Y / 100 - P.Y)) / P.R; if (D < BD) { BD = D; Best = P.K; } }
	return Get(FString(TEXT("place.")) + Best);
}
FString FDinoText::Compass(float Yaw) { return Get(FString::Printf(TEXT("dir.%d"), FMath::RoundToInt(FRotator::ClampAxis(Yaw) / 45.f) % 8)); }
FString FDinoText::Ago(double Sec)
{
	const int32 Min = FMath::Max(1, FMath::RoundToInt(Sec / 60.0));
	auto Plural = [](int32 N, const TCHAR* One, const TCHAR* Few, const TCHAR* Many) { const int32 a = N % 100, b = N % 10; return a > 10 && a < 20 ? Many : b == 1 ? One : b >= 2 && b <= 4 ? Few : Many; };
	if (Min < 60) { const int32 M = Min < 10 ? Min : (Min + 2) / 5 * 5; return GEnglish ? FString::Printf(TEXT("%d minute%s"), M, M == 1 ? TEXT("") : TEXT("s")) : FString::Printf(TEXT("%d %s"), M, Plural(M, TEXT("минута"), TEXT("минуты"), TEXT("минут"))); }
	const int32 H = (Min + 30) / 60;
	return GEnglish ? FString::Printf(TEXT("%d hour%s"), H, H == 1 ? TEXT("") : TEXT("s")) : FString::Printf(TEXT("%d %s"), H, Plural(H, TEXT("час"), TEXT("часа"), TEXT("часов")));
}
float FDinoText::ModelLength(EDinoSpecies S) { static const float L[] = { 8.6f, 8.8f, 12.4f, 3.4f, 4.5f, 7.0f, 6.0f }; return L[FMath::Clamp(int32(S), 0, 6)]; }
FString FDinoText::Grade(float S) { return Get(S >= 88 ? TEXT("grade.3") : S >= 70 ? TEXT("grade.2") : S >= 45 ? TEXT("grade.1") : TEXT("grade.0")); }
FString FDinoText::Reason(const FDinoTrophy& T)
{
	TArray<FString> R; const float Rel = T.LengthM / ModelLength(T.Species);
	if (T.Age == TEXT("calf")) R.Add(TEXT("why.calf")); else if (Rel > 1.06f) R.Add(TEXT("why.big")); else if (Rel < 0.88f) R.Add(TEXT("why.small"));
	if (T.Age == TEXT("old")) R.Add(TEXT("why.old"));
	if (CoatOf(T.Coat) == 3) R.Add(TEXT("why.rare"));
	bool bHeart = false; for (const FDinoShotRecord& H : T.Hits) for (const FDinoShotSegment& G : H.Path) bHeart |= G.Organ == EDinoOrgan::Heart;
	if (T.Shots >= 4) R.Add(TEXT("why.many")); else if (T.Shots == 1) R.Add(bHeart ? TEXT("why.heart") : TEXT("why.clean"));
	if (T.DistanceM > 220 && R.Num() < 3) R.Add(TEXT("why.far"));
	if (R.Num() == 0) R.Add(TEXT("why.plain"));
	FString O; for (int32 i = 0; i < FMath::Min(3, R.Num()); ++i) O += (i ? TEXT(", ") : TEXT("")) + Get(R[i]);
	return Upper(O);
}
