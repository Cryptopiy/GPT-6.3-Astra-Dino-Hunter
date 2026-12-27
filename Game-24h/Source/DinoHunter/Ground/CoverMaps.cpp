#include "Ground/CoverMaps.h"
#include "Dom/JsonObject.h"
#include "HAL/PlatformFileManager.h"
#include "Misc/Compression.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

void FCoverMaps::Csr(const TArray<TPair<int32, int32>>& In, int32 Cells, TArray<int32>& Start, TArray<int32>& Item)
{
	Start.SetNumZeroed(Cells + 1); Item.SetNumUninitialized(In.Num());
	for (const auto& P : In) ++Start[P.Key + 1];
	for (int32 i = 0; i < Cells; ++i) Start[i + 1] += Start[i];
	TArray<int32> At = Start; for (const auto& P : In) Item[At[P.Key]++] = P.Value;
}

bool FCoverMaps::Load(const FString& File)
{
	bValid = false;
	TArray64<uint8> B; if (!FFileHelper::LoadFileToArray(B, *File) || B.Num() < 16 || FMemory::Memcmp(B.GetData(), "DCOVER1", 8) != 0) { UE_LOG(LogTemp, Error, TEXT("CoverMaps: cannot read %s"), *File); return false; }
	const uint32 JL = *(const uint32*)(B.GetData() + 8);
	const FUTF8ToTCHAR J((const ANSICHAR*)B.GetData() + 12, JL); TSharedPtr<FJsonObject> O; const FString JS(J.Length(), J.Get());
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(JS), O) || !O) return false;
	const uint8* Base = B.GetData() + 12 + JL; Half = O->GetNumberField(TEXT("half")); H0 = O->GetNumberField(TEXT("h0")); HS = O->GetNumberField(TEXT("hs"));
	const TSharedPtr<FJsonObject> Ar = O->GetObjectField(TEXT("arrays"));
	auto Raw = [&](const TCHAR* K, void* Dst, int64 Bytes) { const auto A = Ar->GetObjectField(K); check(Bytes == (int64)A->GetNumberField(TEXT("raw")));
		return FCompression::UncompressMemory(NAME_Zlib, Dst, Bytes, Base + (int64)A->GetNumberField(TEXT("offset")), (int64)A->GetNumberField(TEXT("packed"))); };
	auto Dim = [&](const TCHAR* K, int32 I) { return (int32)Ar->GetObjectField(K)->GetArrayField(TEXT("shape"))[I]->AsNumber(); };
	bool bOk = true;
	auto Ras = [&](const TCHAR* K, FCoverRaster& R, float Scale, float Bias = 0.f) { R.N = Dim(K, 0); R.D.SetNumUninitialized((int64)R.N * R.N); R.Half = Half; R.Inv = (R.N - 1) / (2 * Half); R.Scale = Scale; R.Bias = Bias; bOk &= Raw(K, R.D.GetData(), R.D.Num()); };
	HN = Dim(TEXT("height"), 0); H.SetNumUninitialized((int64)HN * HN); HInv = (HN - 1) / (2 * Half); bOk &= Raw(TEXT("height"), H.GetData(), (int64)H.Num() * 2);
	Ras(TEXT("light"), Light, 1 / 255.f); Ras(TEXT("trail"), Trail, .1f); Ras(TEXT("shore"), Shore, .25f, -32.f); Ras(TEXT("depth"), Depth, .01f); Ras(TEXT("stream"), Stream, 1 / 255.f);
	Ras(TEXT("decid"), Decid, 1 / 255.f); Ras(TEXT("paint"), Paint, 1.f); Ras(TEXT("paint_v"), PaintV, 1 / 255.f); Ras(TEXT("moisture"), Moisture, 1 / 255.f);
	const TCHAR* ZN[CZ_Num] = { TEXT("z_oldforest"), TEXT("z_youngforest"), TEXT("z_aspen"), TEXT("z_meadow"), TEXT("z_willow"), TEXT("z_gravel"), TEXT("z_rock"), TEXT("z_marsh"), TEXT("z_camp") };
	for (int32 i = 0; i < CZ_Num; ++i) Ras(ZN[i], Zone[i], 1 / 255.f);
	PaintNames.Reset(); for (const auto& V : O->GetArrayField(TEXT("paint"))) PaintNames.Add(FName(*V->AsString()));
	Discs.SetNumUninitialized(Dim(TEXT("discs"), 0)); if (Discs.Num()) bOk &= Raw(TEXT("discs"), Discs.GetData(), (int64)Discs.Num() * 16);
	Logs.SetNumUninitialized(Dim(TEXT("logs"), 0)); if (Logs.Num()) bOk &= Raw(TEXT("logs"), Logs.GetData(), (int64)Logs.Num() * 20);
	// every item goes into all buckets it can influence (3 m around it)
	BN = FMath::CeilToInt(2 * Half / BS); TArray<TPair<int32, int32>> P; const float M = 3.f;
	for (int32 i = 0; i < Discs.Num(); ++i) { const FVector4f& D = Discs[i]; for (int32 a = Bucket(D.X - D.Z - M); a <= Bucket(D.X + D.Z + M); ++a) for (int32 b = Bucket(D.Y - D.Z - M); b <= Bucket(D.Y + D.Z + M); ++b) P.Emplace(a * BN + b, i); }
	Csr(P, BN * BN, DStart, DItem); P.Reset();
	for (int32 i = 0; i < Logs.Num(); ++i) { const FLog& L = Logs[i]; for (int32 a = Bucket(FMath::Min(L.X0, L.X1) - M); a <= Bucket(FMath::Max(L.X0, L.X1) + M); ++a) for (int32 b = Bucket(FMath::Min(L.Y0, L.Y1) - M); b <= Bucket(FMath::Max(L.Y0, L.Y1) + M); ++b) P.Emplace(a * BN + b, i); }
	Csr(P, BN * BN, LStart, LItem);
	if (!bOk) UE_LOG(LogTemp, Error, TEXT("CoverMaps: %s is damaged"), *File);
	return bValid = bOk;
}

float FCoverMaps::Height(float X, float Y) const
{
	const float U = FMath::Clamp((X + Half) * HInv, 0.f, HN - 1.001f), V = FMath::Clamp((Y + Half) * HInv, 0.f, HN - 1.001f); const int32 I = (int32)U, J = (int32)V; const float A = U - I, B = V - J;
	const uint16* P = H.GetData() + (int64)I * HN + J; const float h00 = P[0], h01 = P[1], h10 = P[HN], h11 = P[HN + 1];
	return ((h00 * (1 - B) + h01 * B) * (1 - A) + (h10 * (1 - B) + h11 * B) * A) * HS + H0;
}

FVector3f FCoverMaps::Normal(float X, float Y) const { const float D = .55f; return FVector3f(Height(X - D, Y) - Height(X + D, Y), Height(X, Y - D) - Height(X, Y + D), 2 * D).GetSafeNormal(); }

FCoverNear FCoverMaps::Near(float X, float Y) const
{
	FCoverNear R; if (!BN) return R; const int32 C = Bucket(X) * BN + Bucket(Y);
	for (int32 k = DStart[C]; k < DStart[C + 1]; ++k) { const FVector4f& D = Discs[DItem[k]]; const float d = FMath::Sqrt(FMath::Square(X - D.X) + FMath::Square(Y - D.Y)) - D.Z; float& T = D.W > .5f ? R.Rock : R.Trunk; T = FMath::Min(T, d); }
	for (int32 k = LStart[C]; k < LStart[C + 1]; ++k) { const FLog& L = Logs[LItem[k]]; const float dx = L.X1 - L.X0, dy = L.Y1 - L.Y0, t = FMath::Clamp(((X - L.X0) * dx + (Y - L.Y0) * dy) / FMath::Max(dx * dx + dy * dy, 1e-4f), 0.f, 1.f); R.Log = FMath::Min(R.Log, FMath::Sqrt(FMath::Square(X - L.X0 - t * dx) + FMath::Square(Y - L.Y0 - t * dy)) - L.R); }
	return R;
}
