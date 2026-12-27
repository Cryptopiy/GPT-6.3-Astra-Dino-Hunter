#include "Fx/DinoFxTest.h"
#include "Fx/DinoFx.h"
#include "Fx/DinoTracks.h"
#include "Fx/DinoFire.h"
#include "Engine/World.h"
#include "Engine/Texture2D.h"
#include "Engine/Texture2DArray.h"
#include "EngineUtils.h"
#include "UObject/Package.h"
#include "Misc/PackageName.h"

void UDinoFxTest::Emit(const UObject* W, const FString& K, FVector P, FVector D, EDinoSurface S, float A, float B)
{
	UDinoFxSubsystem* F = UDinoFxSubsystem::Get(W); if (!F) return;
	if (K == TEXT("bullet")) F->BulletImpact(P, D, FVector(B, 0, -0.35).GetSafeNormal(), S, A);
	else if (K == TEXT("blood")) F->BloodSpray(P, D, A);
	else if (K == TEXT("foot")) F->FootFall(P, D, S, A, B);
	else if (K == TEXT("dust")) F->Dust(P, D, A, S);
	else if (K == TEXT("breath")) F->Breath(P, D, A);
	else if (K == TEXT("muzzle")) F->MuzzleBlast(FTransform(D.ToOrientationQuat(), P));
	else if (K == TEXT("debris")) F->Debris(P, D, A, false);
	else if (K == TEXT("bark")) F->Debris(P, D, A, true);
	else if (K == TEXT("pinch")) F->DryGrassPinch(P);
	else if (K == TEXT("needles")) F->FallingNeedles(P, B, A);
	else if (K == TEXT("motes")) F->Motes(P, B, int32(A), 8.f);
	else if (K == TEXT("flies")) F->SetFlies(F, P, D, int32(A));
}
void UDinoFxTest::Advance(const UObject* W, float Seconds, FVector Cam, float Step)
{
	UDinoFxSubsystem* F = UDinoFxSubsystem::Get(W); UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(W); if (!F || !T) return;
	do
	{
		const float H = FMath::Min(Step, FMath::Max(Seconds, 0.0001f));
		for (TActorIterator<ADinoFire> It(F->GetWorld()); It; ++It) It->Fire->Advance(H);
		F->Advance(H); T->Advance(H, Cam); Seconds -= Step;
	} while (Seconds > 1e-4f);
}
void UDinoFxTest::Clear(const UObject* W) { if (UDinoFxSubsystem* F = UDinoFxSubsystem::Get(W)) F->ClearAll(); if (UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(W)) T->ClearAll(); }
int32 UDinoFxTest::Track(const UObject* W, EDinoSpecies Species, bool bHunter, bool bLeft, bool bFore, FVector P, FVector N, float Yaw, float Length, float Speed, EDinoSurface Surface, int32 Animal)
{
	UDinoTrackSubsystem* S = UDinoTrackSubsystem::Get(W); if (!S) return 0;
	FDinoTrack T; T.Species = Species; T.bHunter = bHunter; T.bLeft = bLeft; T.bFore = bFore; T.Location = P; T.Normal = N; T.Yaw = Yaw; T.Length = Length; T.Speed = Speed; T.Surface = Surface; T.AnimalId = Animal; return S->AddTrack(T);
}
int32 UDinoFxTest::Blood(const UObject* W, FVector P, FVector N, FVector Dir, float Ml, bool bFroth, bool bSmear, int32 Animal, EDinoOrgan Organ, EDinoSurface Surface)
{
	UDinoTrackSubsystem* S = UDinoTrackSubsystem::Get(W); if (!S) return 0;
	FDinoBloodMark M; M.Location = P; M.Normal = N; M.Direction = Dir; M.Amount = Ml; M.bFroth = bFroth; M.bSmear = bSmear; M.AnimalId = Animal; M.Organ = Organ; M.Surface = Surface; return S->AddBlood(M);
}
void UDinoFxTest::Skip(const UObject* W, float H, float R, float Sn) { if (UDinoTrackSubsystem* S = UDinoTrackSubsystem::Get(W)) S->SkipHours(H, R, Sn); }
FString UDinoFxTest::Describe(const UObject* W, FVector P, bool bEn)
{
	UDinoTrackSubsystem* S = UDinoTrackSubsystem::Get(W); if (!S) return FString(); FString O;
	if (const FDinoTrack* T = S->NearestTrack(P, 100.f, false)) O += S->DescribeTrack(*T, bEn);
	if (const FDinoBloodMark* M = S->NearestBlood(P, 100.f)) O += TEXT(" | ") + S->DescribeBlood(*M, bEn);
	return O;
}
FString UDinoFxTest::Stats(const UObject* W)
{
	const UDinoFxSubsystem* F = UDinoFxSubsystem::Get(W); const UDinoTrackSubsystem* T = UDinoTrackSubsystem::Get(W);
	return F && T ? FString::Printf(TEXT("sprites %d pieces %d tracks %d blood %d decals %d"), F->NumSprites(), F->NumDebris(), T->CountTracks(), T->CountBlood(), T->CountShown()) : FString();
}
FVector UDinoFxTest::TremorOffset(const UObject* W, FVector P) { FVector O(0); FRotator R; if (UDinoFxSubsystem* F = UDinoFxSubsystem::Get(W)) F->TremorOffset(P, O, R); return O; }

bool UDinoFxTest::MakeTextureArray(const FString& Path, const TArray<UTexture2D*>& Slices, bool bSRGB)
{
#if WITH_EDITOR
	if (!Slices.Num()) return false;
	const FString Name = FPackageName::GetLongPackageAssetName(Path); UPackage* Pk = CreatePackage(*Path); Pk->FullyLoad();
	UTexture2DArray* A = FindObject<UTexture2DArray>(Pk, *Name); if (!A) A = NewObject<UTexture2DArray>(Pk, *Name, RF_Public | RF_Standalone);
	A->PreEditChange(nullptr); A->SourceTextures.Reset(); for (UTexture2D* T : Slices) A->SourceTextures.Add(T);
	A->AddressX = TA_Wrap; A->AddressY = TA_Wrap; A->SRGB = bSRGB; A->CompressionSettings = Slices[0]->CompressionSettings; A->MipGenSettings = TMGS_SimpleAverage;
	const bool bOk = A->UpdateSourceFromSourceTextures(true); A->SRGB = bSRGB; A->PostEditChange(); Pk->MarkPackageDirty();
	return bOk;
#else
	return false;
#endif
}
