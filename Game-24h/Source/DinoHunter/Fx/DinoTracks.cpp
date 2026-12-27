#include "Fx/DinoTracks.h"
#include "Fx/DinoFx.h"
#include "Core/DinoRandom.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/DecalComponent.h"
#include "Materials/MaterialInterface.h"
#include "HAL/IConsoleManager.h"
#include "Algo/BinarySearch.h"

static TAutoConsoleVariable<int32> CVarTrackMax(TEXT("dino.Tracks.Max"), 700, TEXT("Footprints drawn at once"));
static TAutoConsoleVariable<float> CVarTrackDist(TEXT("dino.Tracks.Distance"), 75.f, TEXT("Metres up to which footprints are drawn"));
static constexpr int32 MaxTracks = 24000, MaxBlood = 6000;
static constexpr double CellSize = 400.0, BeatCell = 130.0;

// one row per picture of T_Fx_Prints (Scripts/fx/prints.py writes the same order). Fill = foot length / side of the picture
struct FPrintInfo { float Fill; float DepthCm; float Mass; };
enum { P_TriFore, P_TriHind, P_ParaFore, P_ParaHind, P_Rex, P_Deino, P_Pachy, P_AnkyFore, P_AnkyHind, P_Galli, P_Boot, P_Crater, P_Count };
static const FPrintInfo GPrint[P_Count] = {
#include "Fx/DinoPrintTable.inl"
};

static int32 PrintOf(const FDinoTrack& T)
{
	if (T.bHunter) return P_Boot;
	switch (T.Species)
	{
	case EDinoSpecies::Triceratops: return T.bFore ? P_TriFore : P_TriHind;
	case EDinoSpecies::Parasaurolophus: return T.bFore ? P_ParaFore : P_ParaHind;
	case EDinoSpecies::TRex: return P_Rex;
	case EDinoSpecies::Deinonychus: return P_Deino;
	case EDinoSpecies::Pachycephalosaurus: return P_Pachy;
	case EDinoSpecies::Ankylosaurus: return T.bFore ? P_AnkyFore : P_AnkyHind;
	case EDinoSpecies::Gallimimus: return P_Galli;
	default: return P_Boot;
	}
}
static FIntPoint CellOf(const FVector& P, double S) { return FIntPoint(FMath::FloorToInt32(P.X / S), FMath::FloorToInt32(P.Y / S)); }
static float Hash01(int32 I) { uint32 H = uint32(I) * 2654435761u; H ^= H >> 15; H *= 2246822519u; H ^= H >> 13; return float(H & 0xffff) / 65536.f; }

UDinoTrackSubsystem* UDinoTrackSubsystem::Get(const UObject* Ctx)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoTrackSubsystem>() : nullptr;
}
void UDinoTrackSubsystem::Deinitialize() { Holder = nullptr; Pool.Reset(); Super::Deinitialize(); }

int32 UDinoTrackSubsystem::IndexOf(int32 Id) const { const int32 i = Algo::LowerBoundBy(Tracks, Id, &FDinoTrack::Id); return Tracks.IsValidIndex(i) && Tracks[i].Id == Id ? i : INDEX_NONE; }
int32 UDinoTrackSubsystem::BloodIndexOf(int32 Id) const { const int32 i = Algo::LowerBoundBy(Blood, Id, &FDinoBloodMark::Id); return Blood.IsValidIndex(i) && Blood[i].Id == Id ? i : INDEX_NONE; }

// ------------------------------------------------------------------ adding
static float SurfaceClear(EDinoSurface S)
{
	switch (S)
	{
	case EDinoSurface::Mud: return 1.f; case EDinoSurface::Snow: return 1.f; case EDinoSurface::LakeBed: return 0.8f; case EDinoSurface::Moss: return 0.75f;
	case EDinoSurface::ForestFloor: return 0.62f; case EDinoSurface::Grass: return 0.6f; case EDinoSurface::Gravel: return 0.45f;
	default: return 0.f;     // rock, water, ice, wood keep nothing
	}
}

int32 UDinoTrackSubsystem::AddTrack(FDinoTrack T)
{
	T.Id = NextId++; T.Time = GetWorld()->GetTimeSeconds();
	const int32 Pr = PrintOf(T);
	if (T.Length <= 0.f) { static const float Def[P_Count] = { 30, 50, 13, 50, 80, 17, 28, 28, 40, 30, 30, 16 }; T.Length = Def[Pr]; }
	T.Normal = T.Normal.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
	const FDinoFxEnv E = FDinoFxEnv::Read(GetWorld());
	if (E.SnowCover > 0.35f && T.Surface != EDinoSurface::Water && T.Surface != EDinoSurface::Ice && T.Surface != EDinoSurface::LakeBed) T.Surface = EDinoSurface::Snow;
	const float SC = SurfaceClear(T.Surface); if (SC <= 0.f) return T.Id;
	FTrackExtra X; X.Born = Clock; X.Seed = Hash01(T.Id); X.Snow = E.SnowCover; X.bCrater = false;
	if (T.Depth <= 0.f)
	{   // pressure of a foot grows with the cube root of the mass; softer when wet
		const float Mass = FMath::Pow(T.Length / 55.f, 3.f) * 4000.f;
		const float Soft = T.Surface == EDinoSurface::Snow ? 1.f : FMath::Lerp(0.62f, 1.f, FMath::Clamp(E.Wetness * 1.4f + (T.Surface == EDinoSurface::Mud ? 0.5f : 0.f), 0.f, 1.f));
		T.Depth = FMath::Clamp(SC * Soft * FMath::Pow(FMath::Clamp(Mass / 5000.f, 0.003f, 1.4f), 0.08f) * (1.f + 0.05f * FMath::Min(T.Speed, 6.f)), 0.1f, 1.f);
	}
	X.Clear = T.Depth;
	Tracks.Add(T); Extra.Add(X); Grid.FindOrAdd(CellOf(T.Location, CellSize)).Add(T.Id);

	if (!T.bHunter && T.Length > 20.f)
	{   // many feet make beaten ground
		const FIntPoint C = CellOf(T.Location, BeatCell); FBeaten& B = Ground.FindOrAdd(C);
		if (B.Weight <= 0.f) { B.P = T.Location; B.N = T.Normal; B.Seed = Hash01(C.X * 73856093 ^ C.Y * 19349663); B.Born = Clock; }
		B.P = FMath::Lerp(B.P, T.Location, 0.2); B.N = T.Normal; B.Surface = T.Surface; B.Weight = FMath::Min(24.f, B.Weight + FMath::Square(T.Length / 45.f)); B.Born = Clock;
	}
	if (FVector::DistSquared(LastView, T.Location) < FMath::Square(CVarTrackDist.GetValueOnGameThread() * 100.0)) { if (Ready() && Shown.Num() < CVarTrackMax.GetValueOnGameThread()) Show(Tracks.Num() - 1); }
	if (Tracks.Num() > MaxTracks) Prune();
	return T.Id;
}

void UDinoTrackSubsystem::AddCrater(const FVector& L, const FVector& N, float Size, EDinoSurface S)
{
	if (SurfaceClear(S) <= 0.f) return;
	FDinoTrack T; T.Id = NextId++; T.Time = GetWorld()->GetTimeSeconds(); T.bHunter = true; T.AnimalId = -2; T.Location = L; T.Normal = N; T.Yaw = Hash01(T.Id + 77) * 360.f; T.Length = Size; T.Surface = S; T.Depth = 1.f;
	FTrackExtra X; X.Born = Clock; X.Seed = Hash01(T.Id); X.bCrater = true; X.Clear = 1.f;
	Tracks.Add(T); Extra.Add(X); Grid.FindOrAdd(CellOf(L, CellSize)).Add(T.Id); bDirty = true;
}

int32 UDinoTrackSubsystem::AddBlood(FDinoBloodMark M)
{
	M.Time = GetWorld()->GetTimeSeconds(); M.Normal = M.Normal.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
	if (!M.bSmear)
	{   // runs together with the mark under it
		double Best = 1e30; int32 Hit = INDEX_NONE; const FIntPoint C0 = CellOf(M.Location, CellSize);
		for (int32 x = -1; x <= 1; ++x) for (int32 y = -1; y <= 1; ++y) if (const TArray<int32>* L = BloodGrid.Find(C0 + FIntPoint(x, y))) for (int32 Id : *L)
		{
			const int32 i = BloodIndexOf(Id); if (i == INDEX_NONE || Blood[i].bSmear || Blood[i].AnimalId != M.AnimalId) continue;
			const double D = FVector::Dist(Blood[i].Location, M.Location); const double Rch = 4.0 + 1.3 * FMath::Sqrt(double(Blood[i].Amount)); if (D < Rch && D < Best) { Best = D; Hit = i; }
		}
		if (Hit != INDEX_NONE && (Blood[Hit].Amount > 8.f || M.Amount > 8.f || Best < 2.5))
		{
			FDinoBloodMark& B = Blood[Hit]; const float A0 = B.Amount; B.Amount = FMath::Min(6000.f, A0 + M.Amount); B.Location = FMath::Lerp(B.Location, M.Location, double(M.Amount / FMath::Max(0.1f, B.Amount)) * 0.5); B.bFroth |= M.bFroth; B.Time = M.Time; if (M.Organ != EDinoOrgan::None) B.Organ = M.Organ;
			FBloodExtra& X = BloodExtra[Hit]; const double k = M.Amount / FMath::Max(0.1f, B.Amount); X.Born.Hours = FMath::Lerp(X.Born.Hours, Clock.Hours, k); X.Born.Rain = FMath::Lerp(X.Born.Rain, Clock.Rain, k); X.Born.Snow = FMath::Lerp(X.Born.Snow, Clock.Snow, k);
			X.Grown *= A0 / FMath::Max(0.1f, B.Amount); if (B.Amount > 25.f && X.Shape < 12) X.Shape = 12 + uint8(X.Seed * 3.99f);
			if (const int32* Pi = ShownBlood.Find(B.Id)) { Release(*Pi); ShownBlood.Remove(B.Id); ShowBlood(Hit); }
			return B.Id;
		}
	}
	if (FDinoFxEnv::Read(GetWorld()).SnowCover > 0.35f && !M.bSmear) M.Surface = EDinoSurface::Snow;
	M.Id = NextId++;
	FBloodExtra X; X.Born = Clock; X.Seed = Hash01(M.Id * 3 + 1);
	const uint8 V = uint8(X.Seed * 3.999f);
	if (M.bSmear) X.Shape = 11; else if (M.Amount > 25.f) X.Shape = 12 + V; else if (M.Amount > 7.f) X.Shape = 8 + V % 3; else X.Shape = M.Direction.SizeSquared() > 0.01 ? 4 + V : V;
	X.Grown = M.Amount > 25.f ? 0.25f : 0.8f;
	Blood.Add(M); BloodExtra.Add(X); BloodGrid.FindOrAdd(CellOf(M.Location, CellSize)).Add(M.Id);
	if (FVector::DistSquared(LastView, M.Location) < FMath::Square(6000.0) && Ready()) ShowBlood(Blood.Num() - 1);
	if (Blood.Num() > MaxBlood) Prune();
	return M.Id;
}

// ------------------------------------------------------------------ queries
const FDinoTrack* UDinoTrackSubsystem::NearestTrack(const FVector& P, float R, bool bAnimalsOnly) const
{
	const FDinoTrack* Best = nullptr; double BD = double(R) * R; const int32 K = FMath::CeilToInt32(R / CellSize); const FIntPoint C0 = CellOf(P, CellSize);
	auto Test = [&](const FDinoTrack& T, int32 i) { if (Extra[i].bCrater || (bAnimalsOnly && T.bHunter)) return; const double D = FVector::DistSquared(T.Location, P); if (D < BD && WearAt(i) < 0.97f) { BD = D; Best = &T; } };
	if (K > 12) { for (int32 i = 0; i < Tracks.Num(); ++i) Test(Tracks[i], i); return Best; }
	for (int32 x = -K; x <= K; ++x) for (int32 y = -K; y <= K; ++y) if (const TArray<int32>* L = Grid.Find(C0 + FIntPoint(x, y))) for (int32 Id : *L) { const int32 i = IndexOf(Id); if (i != INDEX_NONE) Test(Tracks[i], i); }
	return Best;
}
const FDinoBloodMark* UDinoTrackSubsystem::NearestBlood(const FVector& P, float R) const
{
	const FDinoBloodMark* Best = nullptr; double BD = double(R) * R;
	for (int32 i = 0; i < Blood.Num(); ++i) { const double D = FVector::DistSquared(Blood[i].Location, P); if (D < BD && BloodWearAt(i) < 0.97f) { BD = D; Best = &Blood[i]; } }
	return Best;
}
bool UDinoTrackSubsystem::NextSign(int32 AnimalId, int32 After, const FVector& P, const FVector& Heading, float Range,
    int32& Id, FVector& Spot, FVector& Direction, bool& bBlood) const
{
    if (AnimalId<=0) return false;
    Id=After; float Best=-FLT_MAX;
    auto Score=[&](int32 Key,const FVector& L,bool IsBlood)
    {
        if (Key<=After || FMath::Abs(L.Z-P.Z)>325.) return false;
        FVector Offset=L-P; Offset.Z=0.;
        const float Dist=Offset.Size();
        if (Dist>Range || (!IsBlood && Dist>Range*.79f)) return false;
        const float Ahead=Offset.Dot(Heading);
        if (Ahead<-300.f && After>0) return false;
        const float Value=FMath::Min(Dist,425.f)+Ahead*.64f+(IsBlood?185.f:0.f)+FMath::Min(15.f,(Key-After)*.04f);
        if (Value<=Best) return false;
        Best=Value; Id=Key; Spot=L; bBlood=IsBlood;
        return true;
    };
    for(int32 I=Blood.Num()-1;I>=0;--I)
    {
        const FDinoBloodMark& B=Blood[I];
        if (B.Id<=After) break;
        if (B.AnimalId!=AnimalId || B.Amount<.35f || FVector::DistSquared2D(P,B.Location)>Range*Range || BloodWearAt(I)>.82f) continue;
        if (Score(B.Id,B.Location,true)) Direction=B.Direction.GetSafeNormal2D();
    }
    for(int32 I=Tracks.Num()-1;I>=0;--I)
    {
        const FDinoTrack& T=Tracks[I];
        if (T.Id<=After) break;
        if (T.bHunter || T.AnimalId!=AnimalId || T.Depth<.12f || FVector::DistSquared2D(P,T.Location)>Range*Range || WearOf(T)>.82f) continue;
        if (Score(T.Id,T.Location,false)) Direction=FRotator(0,T.Yaw,0).Vector();
    }
    return Id>After;
}

void UDinoTrackSubsystem::TrailOf(int32 Id, TArray<FDinoTrack>& Out, int32 Max) const
{
	const int32 First = Out.Num();
	for (int32 i = Tracks.Num() - 1; i >= 0 && Out.Num() - First < Max; --i) if (Tracks[i].AnimalId == Id && !Extra[i].bCrater) Out.Add(Tracks[i]);
	for (int32 a = First, b = Out.Num() - 1; a < b; ++a, --b) Out.Swap(a, b);
}

// ------------------------------------------------------------------ age
float UDinoTrackSubsystem::WearAt(int32 i) const
{
	const FTrackExtra& X = Extra[i]; const double H = Clock.Hours - X.Born.Hours, Rn = Clock.Rain - X.Born.Rain, Sn = Clock.Snow - X.Born.Snow;
	double Life = 30, RainLife = 2.2, SnowLife = 0.9;       // game hours until it is gone: dry weather, full rain, full snowfall
	switch (Tracks[i].Surface)
	{
	case EDinoSurface::Mud: Life = 60; RainLife = 3.0; break; case EDinoSurface::LakeBed: Life = 40; RainLife = 1.6; break; case EDinoSurface::Snow: Life = 48; RainLife = 1.0; SnowLife = 1.3; break;
	case EDinoSurface::Grass: Life = 9; RainLife = 5; break; case EDinoSurface::Moss: Life = 16; RainLife = 7; break; case EDinoSurface::ForestFloor: Life = 30; RainLife = 3.2; break; case EDinoSurface::Gravel: Life = 72; RainLife = 9; break; default: break;
	}
	return float(FMath::Clamp(H / Life + Rn / RainLife + Sn / SnowLife, 0.0, 1.0));
}
float UDinoTrackSubsystem::BloodWearAt(int32 i) const
{
	const FBloodExtra& X = BloodExtra[i]; const double Big = 1.0 + 0.5 * FMath::Loge(1.0 + Blood[i].Amount * 0.1);
	return float(FMath::Clamp((Clock.Hours - X.Born.Hours) / (26.0 * Big) + (Clock.Rain - X.Born.Rain) / (0.9 * Big) + (Clock.Snow - X.Born.Snow) / 0.5, 0.0, 1.0));
}
float UDinoTrackSubsystem::WearOf(const FDinoTrack& T) const { const int32 i = IndexOf(T.Id); return i == INDEX_NONE ? 1.f : WearAt(i); }
float UDinoTrackSubsystem::HoursSince(const FDinoTrack& T) const { const int32 i = IndexOf(T.Id); return i == INDEX_NONE ? 0.f : float(Clock.Hours - Extra[i].Born.Hours); }
float UDinoTrackSubsystem::HoursSince(const FDinoBloodMark& M) const { const int32 i = BloodIndexOf(M.Id); return i == INDEX_NONE ? 0.f : float(Clock.Hours - BloodExtra[i].Born.Hours); }

void UDinoTrackSubsystem::Prune()
{
	auto Unlist = [](TMap<FIntPoint, TArray<int32>>& G, const FVector& P, int32 Id) { const FIntPoint C = CellOf(P, CellSize); if (TArray<int32>* L = G.Find(C)) { L->Remove(Id); if (!L->Num()) G.Remove(C); } };
	const int32 Over = FMath::Max(0, Tracks.Num() - MaxTracks * 9 / 10); int32 W = 0;
	for (int32 i = 0; i < Tracks.Num(); ++i)
	{
		if (i < Over || WearAt(i) >= 1.f) { Unlist(Grid, Tracks[i].Location, Tracks[i].Id); if (const int32* P = Shown.Find(Tracks[i].Id)) { Release(*P); Shown.Remove(Tracks[i].Id); } continue; }
		if (W != i) { Tracks[W] = Tracks[i]; Extra[W] = Extra[i]; } ++W;
	}
	Tracks.SetNum(W, EAllowShrinking::No); Extra.SetNum(W, EAllowShrinking::No);
	const int32 OverB = FMath::Max(0, Blood.Num() - MaxBlood * 9 / 10); W = 0;
	for (int32 i = 0; i < Blood.Num(); ++i)
	{
		if (i < OverB || BloodWearAt(i) >= 1.f) { Unlist(BloodGrid, Blood[i].Location, Blood[i].Id); if (const int32* P = ShownBlood.Find(Blood[i].Id)) { Release(*P); ShownBlood.Remove(Blood[i].Id); } continue; }
		if (W != i) { Blood[W] = Blood[i]; BloodExtra[W] = BloodExtra[i]; } ++W;
	}
	Blood.SetNum(W, EAllowShrinking::No); BloodExtra.SetNum(W, EAllowShrinking::No);
	for (auto It = Ground.CreateIterator(); It; ++It) { const double A = (Clock.Hours - It->Value.Born.Hours) / 60 + (Clock.Rain - It->Value.Born.Rain) / 5 + (Clock.Snow - It->Value.Born.Snow) / 1.3; if (A >= 1.0) { if (const int32* P = ShownGround.Find(It->Key)) { Release(*P); ShownGround.Remove(It->Key); } It.RemoveCurrent(); } }
}

// ------------------------------------------------------------------ drawing
bool UDinoTrackSubsystem::Ready()
{
	if (!TrackMat) TrackMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fx/Tracks/M_FxTrack.M_FxTrack"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!BloodMat) BloodMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fx/Blood/M_FxBlood.M_FxBlood"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!BeatenMat) BeatenMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fx/Tracks/M_FxBeaten.M_FxBeaten"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!TrackMat || !BloodMat) return false;
	if (!IsValid(Holder))
	{
		FActorSpawnParameters P; P.ObjectFlags |= RF_Transient; Holder = GetWorld()->SpawnActor<AActor>(P); if (!Holder) return false;
		USceneComponent* Root = NewObject<USceneComponent>(Holder, TEXT("Root"), RF_Transient); Holder->SetRootComponent(Root); Root->RegisterComponent(); Pool.Reset(); FreePool.Reset(); Shown.Reset(); ShownBlood.Reset(); ShownGround.Reset();
	}
	return true;
}
int32 UDinoTrackSubsystem::Take(UMaterialInterface* Mat)
{
	if (!FreePool.Num())
	{
		UDecalComponent* D = NewObject<UDecalComponent>(Holder, NAME_None, RF_Transient); D->SetUsingAbsoluteLocation(true); D->SetUsingAbsoluteRotation(true); D->SetUsingAbsoluteScale(true); D->bDestroyOwnerAfterFade = false; D->FadeScreenSize = 0.002f; D->SetVisibility(false);
		FreePool.Add(Pool.Add(D));
	}
	const int32 i = FreePool.Pop(EAllowShrinking::No); if (Pool[i]->GetDecalMaterial() != Mat) Pool[i]->SetDecalMaterial(Mat);
	return i;
}
void UDinoTrackSubsystem::Release(int32 i) { if (Pool.IsValidIndex(i) && Pool[i]) Pool[i]->SetVisibility(false); FreePool.Add(i); }

void UDinoTrackSubsystem::Place(int32 i, const FVector& P, const FVector& N, float Yaw, float Half, float HalfDepth, int32 Order, const FLinearColor& Data)
{
	// decal space: X into the ground, the picture's right = Z, the picture's down = Y. The toes point up in the picture.
	FVector F = FVector::VectorPlaneProject(FRotator(0, Yaw, 0).Vector(), N).GetSafeNormal(); if (F.IsNearlyZero()) F = FVector::VectorPlaneProject(FVector::ForwardVector, N).GetSafeNormal();
	UDecalComponent* D = Pool[i]; D->SortOrder = Order; D->DecalSize = FVector(HalfDepth, Half, Half); D->DecalColor = Data;
	const FTransform T(FRotationMatrix::MakeFromXY(-N, -F).ToQuat(), P);
	D->SetWorldTransform(T); D->SetVisibility(true);
	if (D->IsRegistered()) D->MarkRenderStateDirty(); else D->RegisterComponent();
}

float UDinoTrackSubsystem::HalfSizeOf(int32 i) const { const int32 Pr = Extra[i].bCrater ? int32(P_Crater) : PrintOf(Tracks[i]); return 0.5f * Tracks[i].Length / GPrint[Pr].Fill * (0.97f + 0.06f * Hash01(Tracks[i].Id * 7 + 3)); }

FLinearColor UDinoTrackSubsystem::PackTrack(int32 i) const
{   // R: picture + 32 * surface + 512 * left + seed, G: depth in cm, B: wear 0..1, A: water 0..1 + snow depth in whole cm * 2
	const FDinoTrack& T = Tracks[i]; const FTrackExtra& X = Extra[i]; const int32 Pr = X.bCrater ? int32(P_Crater) : PrintOf(T); const float W = WearAt(i);
	const float Scale = T.Length / FMath::Max(1.f, GPrint[Pr].Mass);
	float Cm = GPrint[Pr].DepthCm * Scale * X.Clear * (0.88f + 0.24f * Hash01(T.Id * 5 + 2));
	if (T.Surface == EDinoSurface::Snow) Cm = FMath::Min(FMath::Max(Cm * 1.6f, 3.f), 2.5f + 16.f * X.Snow);
	Cm *= 1.f - FMath::SmoothStep(0.35f, 1.f, W);
	return FLinearColor(float(Pr + 32 * int32(T.Surface) + (T.bLeft ? 512 : 0)) + 0.02f + 0.96f * X.Seed, Cm, W, FMath::Clamp(X.Water, 0.f, 0.999f));
}
void UDinoTrackSubsystem::Show(int32 i)
{
	const int32 P = Take(TrackMat); Shown.Add(Tracks[i].Id, P); const float H = HalfSizeOf(i);
	Place(P, Tracks[i].Location, Tracks[i].Normal, Tracks[i].Yaw, H, FMath::Clamp(H * 0.8f, 14.f, 45.f), Tracks[i].Id, PackTrack(i));
}
FLinearColor UDinoTrackSubsystem::PackBlood(int32 i) const
{   // R: shape + 16 * surface + seed, G: growth 0..1, B: age in hours (0..30), A: wash out 0..1 (+2 when frothy)
	const FBloodExtra& X = BloodExtra[i];
	return FLinearColor(float(X.Shape + 16 * FMath::Min(8, int32(Blood[i].Surface))) + 0.02f + 0.96f * X.Seed, X.Grown, FMath::Min(30.f, float(Clock.Hours - X.Born.Hours)), FMath::Clamp(BloodWearAt(i), 0.f, 0.999f) + (Blood[i].bFroth ? 2.f : 0.f));
}
void UDinoTrackSubsystem::ShowBlood(int32 i)
{
	const FDinoBloodMark& M = Blood[i]; const FBloodExtra& X = BloodExtra[i]; const int32 P = Take(BloodMat); ShownBlood.Add(M.Id, P);
	// 1 ml makes a spot of about 2.4 cm on the ground; the picture is about 1.6 times the spot
	float Half = 1.9f * FMath::Sqrt(FMath::Max(0.15f, M.Amount)); if (X.Shape >= 12) Half = 1.55f * FMath::Sqrt(M.Amount) + 3.f; else if (X.Shape == 11) Half = FMath::Clamp(3.5f * FMath::Sqrt(M.Amount), 5.f, 24.f); else if (X.Shape >= 8) Half *= 1.7f;
	const float Yaw = M.Direction.SizeSquared() > 0.01 ? float(M.Direction.Rotation().Yaw) : X.Seed * 360.f;
	Place(P, M.Location, M.Normal, Yaw, Half, FMath::Clamp(Half * 0.7f, M.bSmear ? 14.f : 7.f, 30.f), 0x20000000 + M.Id, PackBlood(i));
}

void UDinoTrackSubsystem::Refresh(const FVector& Cam)
{
	if (!Ready()) return;
	const double Rm = CVarTrackDist.GetValueOnGameThread() * 100.0; const int32 Max = CVarTrackMax.GetValueOnGameThread(); const int32 K = FMath::CeilToInt32(Rm / CellSize); const FIntPoint C0 = CellOf(Cam, CellSize);
	struct FCand { double D; int32 Index; }; TArray<FCand> C;
	for (int32 x = -K; x <= K; ++x) for (int32 y = -K; y <= K; ++y)
	{
		if (const TArray<int32>* L = Grid.Find(C0 + FIntPoint(x, y))) for (int32 Id : *L)
		{
			const int32 i = IndexOf(Id); if (i == INDEX_NONE) continue; const double D = FVector::Dist(Tracks[i].Location, Cam); const double Lim = FMath::Min(Rm, 1500.0 + Tracks[i].Length * 130.0);   // small prints end sooner
			if (D < Lim && WearAt(i) < 0.99f) C.Add({ D, i });
		}
	}
	if (C.Num() > Max) { C.Sort([](const FCand& A, const FCand& B) { return A.D < B.D; }); C.SetNum(Max); }
	TSet<int32> Keep; Keep.Reserve(C.Num()); for (const FCand& Q : C) Keep.Add(Tracks[Q.Index].Id);
	for (auto It = Shown.CreateIterator(); It; ++It) if (!Keep.Contains(It->Key)) { Release(It->Value); It.RemoveCurrent(); }
	for (const FCand& Q : C)
	{
		if (const int32* P = Shown.Find(Tracks[Q.Index].Id))
		{
			const FLinearColor D = PackTrack(Q.Index), O = Pool[*P]->DecalColor;
			if (FMath::Abs(D.G - O.G) > 0.04f || FMath::Abs(D.B - O.B) > 0.008f || FMath::Abs(D.A - O.A) > 0.015f) Pool[*P]->SetDecalColor(D);
		}
		else Show(Q.Index);
	}
	// blood
	Keep.Reset(); const int32 Kb = 15; const FIntPoint B0 = C0;
	for (int32 x = -Kb; x <= Kb; ++x) for (int32 y = -Kb; y <= Kb; ++y) if (const TArray<int32>* L = BloodGrid.Find(B0 + FIntPoint(x, y))) for (int32 Id : *L)
	{
		const int32 i = BloodIndexOf(Id); if (i == INDEX_NONE || Keep.Num() > 500) continue; const double Lim = FMath::Min(6000.0, 1200.0 + 700.0 * FMath::Sqrt(double(Blood[i].Amount)));
		if (FVector::Dist(Blood[i].Location, Cam) > Lim || BloodWearAt(i) >= 0.99f) continue;
		Keep.Add(Id);
		if (const int32* P = ShownBlood.Find(Id)) { const FLinearColor D = PackBlood(i), O = Pool[*P]->DecalColor; if (FMath::Abs(D.G - O.G) > 0.01f || FMath::Abs(D.B - O.B) > 0.03f || FMath::Abs(D.A - O.A) > 0.01f) Pool[*P]->SetDecalColor(D); }
		else ShowBlood(i);
	}
	for (auto It = ShownBlood.CreateIterator(); It; ++It) if (!Keep.Contains(It->Key)) { Release(It->Value); It.RemoveCurrent(); }
	// beaten ground
	if (BeatenMat)
	{
		const int32 Kg = int32(FMath::Min(Rm, 6000.0) / BeatCell); const FIntPoint G0 = CellOf(Cam, BeatCell); TSet<FIntPoint> KeepG;
		for (auto& G : Ground)
		{
			if (FMath::Abs(G.Key.X - G0.X) > Kg || FMath::Abs(G.Key.Y - G0.Y) > Kg || G.Value.Weight < 5.f) continue;
			const FBeaten& B = G.Value; const float Age = float((Clock.Hours - B.Born.Hours) / 60 + (Clock.Rain - B.Born.Rain) / 5 + (Clock.Snow - B.Born.Snow) / 1.3); if (Age >= 1.f) continue;
			KeepG.Add(G.Key); const float St = FMath::Clamp((B.Weight - 4.f) / 12.f, 0.f, 1.f) * (1.f - Age);
			const FLinearColor D(float(int32(B.Surface)) + 0.02f + 0.96f * B.Seed, St, 0.f, 0.f);
			if (const int32* P = ShownGround.Find(G.Key)) { if (FMath::Abs(Pool[*P]->DecalColor.G - St) > 0.03f) Pool[*P]->SetDecalColor(D); }
			else { const int32 Pi = Take(BeatenMat); ShownGround.Add(G.Key, Pi); Place(Pi, B.P, B.N, B.Seed * 360.f, 170.f, 60.f, 0, D); }
		}
		for (auto It = ShownGround.CreateIterator(); It; ++It) if (!KeepG.Contains(It->Key)) { Release(It->Value); It.RemoveCurrent(); }
	}
}

void UDinoTrackSubsystem::ClearAll()
{
	for (auto& P : Shown) Release(P.Value); for (auto& P : ShownBlood) Release(P.Value); for (auto& P : ShownGround) Release(P.Value);
	Shown.Reset(); ShownBlood.Reset(); ShownGround.Reset(); Tracks.Reset(); Extra.Reset(); Blood.Reset(); BloodExtra.Reset(); Grid.Reset(); BloodGrid.Reset(); Ground.Reset();
}

void UDinoTrackSubsystem::Advance(float Dt, const FVector& Cam)
{
	const FDinoFxEnv E = FDinoFxEnv::Read(GetWorld());
	double H = Dt * 20.0 / 3600.0;                      // without a nature clock: a game day in 72 minutes
	if (E.GameSeconds > 0.0) { H = LastGameSeconds >= 0.0 ? FMath::Clamp((E.GameSeconds - LastGameSeconds) / 3600.0, 0.0, 48.0) : 0.0; LastGameSeconds = E.GameSeconds; }
	Clock.Hours += H; Clock.Rain += H * E.Rain; Clock.Snow += H * E.SnowFall;
	// water collects in soft prints with the rain, and slowly from wet mud; dries again
	ViewAge += Dt;
	bool bGrow = false;
	for (int32 i = 0; i < BloodExtra.Num(); ++i) if (BloodExtra[i].Grown < 1.f && BloodWearAt(i) < 1.f) { FBloodExtra& X = BloodExtra[i]; X.Grown = FMath::Min(1.f, X.Grown + Dt * FMath::Lerp(1.2f, 0.09f, FMath::Clamp(Blood[i].Amount / 60.f, 0.f, 1.f))); bGrow = true; }
	if (ViewAge > 0.4f || FVector::DistSquared(LastView, Cam) > FMath::Square(250.0) || bDirty || (bGrow && ViewAge > 0.06f))
	{
		const float Dw = float(FMath::Max(H, 0.0)) ; (void)Dw;
		for (const auto& P : Shown) { const int32 i = IndexOf(P.Key); if (i != INDEX_NONE) { FTrackExtra& X = Extra[i]; const EDinoSurface S = Tracks[i].Surface;
			const float Goal = S == EDinoSurface::Mud ? FMath::Clamp(E.Puddles * 1.1f + E.Rain * 0.6f + 0.35f * E.Wetness * Hash01(Tracks[i].Id * 11), 0.f, 0.95f) : S == EDinoSurface::LakeBed ? 0.35f + 0.5f * E.Wetness : S == EDinoSurface::ForestFloor || S == EDinoSurface::Moss ? FMath::Clamp(E.Puddles * 0.55f - 0.1f, 0.f, 0.5f) : 0.f;
			const float Rate = Goal > X.Water ? 1.f - FMath::Exp(-ViewAge * (0.05f + 0.25f * E.Rain) - float(H) * 2.f) : 1.f - FMath::Exp(-ViewAge * 0.004f - float(H) * 0.5f); X.Water += (Goal - X.Water) * Rate; } }
		ViewAge = 0.f; LastView = Cam; bDirty = false; Refresh(Cam);
	}
	if (FMath::FloorToInt(Clock.Hours) != FMath::FloorToInt(Clock.Hours - H)) { Prune(); bDirty = true; }
}

void UDinoTrackSubsystem::Tick(float Dt)
{
	Super::Tick(Dt);
	FVector Cam = LastView; if (const APlayerController* PC = GetWorld()->GetFirstPlayerController()) if (PC->PlayerCameraManager) Cam = PC->PlayerCameraManager->GetCameraLocation();
	if (Cam.X < 1e11) Advance(Dt, Cam);
}

// ------------------------------------------------------------------ reading
static FString AgeText(float H, bool En)
{
	if (H < 0.08f) return En ? TEXT("just now") : TEXT("только что");
	if (H < 0.6f) return En ? TEXT("less than half an hour ago") : TEXT("меньше получаса назад");
	if (H < 1.5f) return En ? TEXT("about an hour ago") : TEXT("около часа назад");
	if (H < 4.f) return En ? TEXT("two or three hours ago") : TEXT("два-три часа назад");
	if (H < 9.f) return En ? TEXT("half a day ago") : TEXT("полдня назад");
	if (H < 20.f) return En ? TEXT("last night or earlier") : TEXT("прошлой ночью или раньше");
	return En ? TEXT("more than a day ago") : TEXT("больше суток назад");
}
static FString DirText(float Yaw, bool En)
{
	static const TCHAR* Ru[] = { TEXT("на север"), TEXT("на северо-восток"), TEXT("на восток"), TEXT("на юго-восток"), TEXT("на юг"), TEXT("на юго-запад"), TEXT("на запад"), TEXT("на северо-запад") };
	static const TCHAR* E[] = { TEXT("north"), TEXT("north-east"), TEXT("east"), TEXT("south-east"), TEXT("south"), TEXT("south-west"), TEXT("west"), TEXT("north-west") };
	const int32 i = FMath::FloorToInt(FMath::Fmod(Yaw + 720.f + 22.5f, 360.f) / 45.f) & 7; return En ? E[i] : Ru[i];
}
FString UDinoTrackSubsystem::DescribeTrack(const FDinoTrack& T, bool En) const
{
	const float H = HoursSince(T), W = WearOf(T); const bool bPoor = W > 0.72f || T.Depth < 0.2f;
	if (T.bHunter) return (En ? FString(TEXT("Your own boot print, ")) : FString(TEXT("Ваш собственный след, "))) + AgeText(H, En);
	struct FName2 { const TCHAR* Ru; const TCHAR* En; float Adult; float Walk; float Run; };   // adult hind foot in cm, m/s
	static const FName2 N[] = { { TEXT("Трицератопс"), TEXT("Triceratops"), 50, 1.7f, 4.f }, { TEXT("Паразауролоф"), TEXT("Parasaurolophus"), 50, 1.8f, 5.f }, { TEXT("Тираннозавр"), TEXT("Tyrannosaurus"), 80, 2.2f, 4.5f }, { TEXT("Дейноних"), TEXT("Deinonychus"), 17, 1.8f, 5.f }, { TEXT("Пахицефалозавр"), TEXT("Pachycephalosaurus"), 28, 1.8f, 4.5f }, { TEXT("Анкилозавр"), TEXT("Ankylosaurus"), 40, 1.3f, 2.6f }, { TEXT("Галлимим"), TEXT("Gallimimus"), 30, 2.2f, 6.f } };
	const int32 S = FMath::Clamp(int32(T.Species), 0, 6); const FName2& Q = N[S];
	float Adult = Q.Adult; if (T.bFore) Adult = T.Species == EDinoSpecies::Triceratops ? 30 : T.Species == EDinoSpecies::Ankylosaurus ? 28 : T.Species == EDinoSpecies::Parasaurolophus ? 13 : Adult;
	const float K = T.Length / Adult;
	FString Who = bPoor && W > 0.85f ? FString(En ? TEXT("An old, washed out track") : TEXT("Старый, размытый след")) : FString(En ? Q.En : Q.Ru);
	const FString Size = K < 0.55f ? (En ? TEXT("a calf") : TEXT("детёныш")) : K < 0.82f ? (En ? TEXT("a young animal") : TEXT("молодой")) : K < 1.08f ? (En ? TEXT("an adult") : TEXT("взрослый")) : (En ? TEXT("a very large animal") : TEXT("очень крупный"));
	const FString Pace = T.Speed < Q.Walk * 0.55f ? (En ? TEXT("moving slowly, feeding or listening") : TEXT("шёл медленно, кормился или прислушивался")) : T.Speed < Q.Run * 0.62f ? (En ? TEXT("walking calmly") : TEXT("шёл спокойным шагом")) : T.Speed < Q.Run ? (En ? TEXT("in a hurry") : TEXT("торопился")) : (En ? TEXT("running") : TEXT("бежал"));
	const FString Fresh = W < 0.05f ? (En ? TEXT("very fresh, edges sharp") : TEXT("совсем свежий, края острые")) : W < 0.3f ? (En ? TEXT("fresh") : TEXT("свежий")) : W < 0.65f ? (En ? TEXT("edges crumbled") : TEXT("края осыпались")) : (En ? TEXT("old, hard to read") : TEXT("старый, читается с трудом"));
	const int32 Cm = FMath::RoundToInt(T.Length);
	if (En) return FString::Printf(TEXT("%s, %s. Heading %s, %s. Print %d cm, %s, %s."), *Who, *Size, *DirText(T.Yaw, En), *Pace, Cm, *Fresh, *AgeText(H, En));
	return FString::Printf(TEXT("%s, %s. Направление: %s, %s. Отпечаток %d см, %s, %s."), *Who, *Size, *DirText(T.Yaw, En), *Pace, Cm, *Fresh, *AgeText(H, En));
}
FString UDinoTrackSubsystem::DescribeBlood(const FDinoBloodMark& M, bool En) const
{
	const float H = HoursSince(M); FString Kind;
	if (M.bFroth || M.Organ == EDinoOrgan::Lung) Kind = En ? TEXT("Bright, frothy blood: hit in the lungs, it will not go far") : TEXT("Светлая пенистая кровь: попадание в лёгкое, далеко не уйдёт");
	else if (M.Organ == EDinoOrgan::Heart || M.Organ == EDinoOrgan::Artery) Kind = En ? TEXT("Much bright red blood, thrown in spurts: a big vessel or the heart") : TEXT("Много яркой крови, выброшенной толчками: крупный сосуд или сердце");
	else if (M.Organ == EDinoOrgan::Liver) Kind = En ? TEXT("Dark, almost brown blood: probably the liver. Wait before following") : TEXT("Тёмная, почти бурая кровь: вероятно, печень. Лучше выждать");
	else if (M.Organ == EDinoOrgan::Gut) Kind = En ? TEXT("Little watery blood with bits of plants: a gut shot, a long search ahead") : TEXT("Мало водянистой крови с частицами растений: попадание в живот, поиск будет долгим");
	else if (M.Organ == EDinoOrgan::Leg) Kind = En ? TEXT("Drops beside the footprint: a wounded leg") : TEXT("Капли рядом с отпечатком: ранена нога");
	else if (M.Amount > 120.f) Kind = En ? TEXT("A pool of blood: the animal stood or lay here") : TEXT("Лужа крови: зверь здесь стоял или лежал");
	else if (M.Amount > 12.f) Kind = En ? TEXT("A lot of blood: a serious wound") : TEXT("Крови много: рана серьёзная");
	else Kind = En ? TEXT("A few drops: a flesh wound or the bleeding is stopping") : TEXT("Несколько капель: рана мышц или кровь останавливается");
	const FString State = H < 0.12f ? (En ? TEXT("still wet") : TEXT("ещё не подсохла")) : H < 0.8f ? (En ? TEXT("drying at the edges") : TEXT("подсыхает по краям")) : (En ? TEXT("dry and dark") : TEXT("сухая и тёмная"));
	return Kind + TEXT(". ") + State.Left(1).ToUpper() + State.Mid(1) + TEXT(", ") + AgeText(H, En) + TEXT(".");
}
