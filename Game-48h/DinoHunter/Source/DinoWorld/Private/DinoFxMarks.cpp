// Prints, trample and blood: the CPU lists are the truth, the texture window around the viewer is drawn from them.
#include "DinoFxImpl.h"
#include "DinoEnv.h"
#include "DinoWorldMap.h"
#include "Components/DecalComponent.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Materials/MaterialInterface.h"

namespace
{
	constexpr float WindowCm = 4096.f;
	constexpr int32 AtlasGrid = 4;
	constexpr float CellFill = 0.84f;       // part of an atlas cell that the print covers

	/** Atlas cells are filled by the larger side of a print; LengthCm is measured along the foot (see the output of Assets/fx/textures.py). */
	float Aspect(EDinoPrint P)
	{
		switch (P)
		{
		case EDinoPrint::TrikeHind: return 1.12f;
		case EDinoPrint::TrikeFront: case EDinoPrint::AnkyFront: return 1.68f;
		case EDinoPrint::ParaHind: return 1.16f;
		case EDinoPrint::ParaFront: return 1.60f;
		case EDinoPrint::AnkyHind: return 1.30f;
		default: return 1.f;
		}
	}

	/** How deep a foot sinks compared with soft wet mud, and how much of it comes up as a rim. */
	void SoilResponse(EDinoSurface S, float Wet, float& Depth, float& Rim)
	{
		switch (S)
		{
		case EDinoSurface::Mud: Depth = 0.75f + 0.35f * Wet; Rim = 0.30f; break;
		case EDinoSurface::Sand: Depth = 0.65f; Rim = 0.22f; break;
		case EDinoSurface::ForestFloor: Depth = 0.30f + 0.40f * Wet; Rim = 0.12f; break;
		case EDinoSurface::Moss: Depth = 0.45f; Rim = 0.04f; break;
		case EDinoSurface::Grass: Depth = 0.20f + 0.30f * Wet; Rim = 0.05f; break;
		case EDinoSurface::Gravel: Depth = 0.16f; Rim = 0.10f; break;
		case EDinoSurface::Snow: Depth = 1.0f; Rim = 0.14f; break;
		case EDinoSurface::ShallowWater: Depth = 0.25f; Rim = 0.05f; break;
		default: Depth = 0.f; Rim = 0.f; break;
		}
	}
}

void FDinoFxImpl::NoteTrack(const FDinoTrack& T)
{
	const FDinoEnvState& E = Env();
	const EDinoSurface S = FDinoWorldMap::Get().Surface(T.Pos.X, T.Pos.Y);
	FTrackAux& A = TrackAux.AddDefaulted_GetRef();
	float D, Rim;
	SoilResponse(S, E.Wetness, D, Rim);
	A.Rain0 = Owner->RainSeconds();
	A.Depth = T.DepthCm * D;
	A.SnowCm = 0.f;
	if (E.SnowCover > 0.15f && S != EDinoSurface::ShallowWater && S != EDinoSurface::DeepWater)
	{
		// The foot goes through the snow to the ground.
		A.SnowCm = 13.f * FMath::SmoothStep(0.1f, 0.9f, E.SnowCover) * (1.f - 0.5f * FDinoWorldMap::Get().Canopy(T.Pos.X, T.Pos.Y));
		const float Heavy = FMath::Clamp(0.55f + T.DepthCm * 0.12f, 0.f, 1.f);
		A.Depth = FMath::Max(A.Depth, A.SnowCm * Heavy);
		Rim = 0.16f;
	}
	A.Rim = A.Depth * Rim;
	NewTracks.Add(Owner->Tracks().Num() - 1);
}

void FDinoFxImpl::NoteTrample(const FVector& Pos, float Radius, float Strength)
{
	const FVector2f P((float)Pos.X, (float)Pos.Y);
	// Repeated calls from the same foot refresh the last marks instead of piling up.
	for (int32 i = Trample.Num() - 1; i >= FMath::Max(0, Trample.Num() - 40); --i)
	{
		FTrample& T = Trample[i];
		if (FVector2f::DistSquared(T.Pos, P) < FMath::Square(Radius * 0.35f) && T.Radius > Radius * 0.6f)
		{
			T.Strength = FMath::Max(T.Strength, Strength);
			T.Time = Now();
			return;
		}
	}
	if (Trample.Num() > 5000)
	{
		Trample.RemoveAt(0, 1000);
		NewTrample.Reset();
	}
	Trample.Add({ P, Radius, FMath::Clamp(Strength, 0.f, 1.f), Now() });
	NewTrample.Add(Trample.Num() - 1);
}

void FDinoFxImpl::NoteBlood(const FDinoBloodDrop& B, bool bAir)
{
	FBloodAux& A = BloodAux.AddDefaulted_GetRef();
	A.Rain0 = Owner->RainSeconds();
	A.Yaw = R(0.f, UE_TWO_PI);
	// Sheet rows: single drops, single drops, groups, smears.
	A.Cell = (uint8)(B.SizeCm < 3.f ? Rng.RandRange(0, 7) : B.SizeCm < 9.f ? Rng.RandRange(4, 11) : Rng.RandRange(8, 15));
	A.bAir = bAir;
	NewBlood.Add(Owner->Blood().Num() - 1);
}

bool FDinoFxImpl::MakePrint(int32 i, FDinoStamp& Out) const
{
	const FDinoTrack& T = Owner->Tracks()[i];
	const float Half = T.LengthCm * 0.5f / CellFill * Aspect(T.Print);
	const FVector2D P(T.Pos.X - TrackOrigin.X, T.Pos.Y - TrackOrigin.Y);
	if (P.X < -Half * 1.5f || P.Y < -Half * 1.5f || P.X > WindowCm + Half * 1.5f || P.Y > WindowCm + Half * 1.5f) return false;
	const FTrackAux& A = TrackAux[i];
	const float Age = (float)(Now() - T.Time), Rain = (float)(Owner->RainSeconds() - A.Rain0);
	// Dry prints stay for a very long hunt, heavy rain takes them in about a quarter of an hour.
	const float Keep = FMath::Exp(-Age / 5400.f - Rain / 700.f);
	const float Snowed = FMath::Clamp(Env().SnowFall * Age / 500.f, 0.f, 0.9f);
	const float Crisp = FMath::Clamp(1.f - Age / 2400.f - Rain / 260.f, 0.f, 1.f);
	const float D = A.Depth * Keep * (1.f - Snowed);
	const float Press = FMath::Clamp(1.f - (Age - 60.f) / 420.f, 0.f, 1.f);
	if (D < 0.05f && Press <= 0.f) return false;
	float S, C;
	FMath::SinCos(&S, &C, FMath::DegreesToRadians(T.YawDeg));
	Out.A = FVector4f((float)P.X / WindowCm, (float)P.Y / WindowCm, Half / WindowCm, Half / WindowCm);
	Out.B = FVector4f(C, S, (float)T.Print, 0.f);
	Out.C = FVector4f(D, A.Rim * Keep * Crisp, Crisp, Press * 0.9f);
	return true;
}

bool FDinoFxImpl::MakeTrample(const FTrample& T, FDinoStamp& Out) const
{
	const float X = T.Pos.X - (float)TrackOrigin.X, Y = T.Pos.Y - (float)TrackOrigin.Y;
	if (X < -T.Radius || Y < -T.Radius || X > WindowCm + T.Radius || Y > WindowCm + T.Radius) return false;
	// Stems spring back a little at once, the rest takes minutes; broken ones need longer.
	const float Age = (float)(Now() - T.Time), Len = 150.f + 330.f * T.Strength;
	const float K = T.Strength * (1.f - 0.15f * FMath::Clamp(Age / 6.f, 0.f, 1.f)) * (1.f - FMath::SmoothStep(0.25f, 1.f, Age / Len));
	if (K < 0.02f) return false;
	Out.A = FVector4f(X / WindowCm, Y / WindowCm, T.Radius / WindowCm, T.Radius / WindowCm);
	Out.B = FVector4f(1.f, 0.f, 0.f, 1.f);
	Out.C = FVector4f(K, FMath::Frac(T.Pos.X * 0.0137f), 0.f, 0.f);
	return true;
}

bool FDinoFxImpl::MakeBlood(int32 i, FDinoStamp& Out) const
{
	const FDinoBloodDrop& B = Owner->Blood()[i];
	const float X = (float)(B.Pos.X - TrackOrigin.X), Y = (float)(B.Pos.Y - TrackOrigin.Y), H = B.SizeCm * 1.2f;   // hidden under the sharper decal
	if (X < -H || Y < -H || X > WindowCm + H || Y > WindowCm + H) return false;
	const float K = FMath::Exp(-(float)(Owner->RainSeconds() - BloodAux[i].Rain0) / 150.f) * FMath::Exp(-(float)(Now() - B.Time) / 7200.f);
	if (K < 0.05f) return false;
	float S, C;
	FMath::SinCos(&S, &C, BloodAux[i].Yaw);
	Out.A = FVector4f(X / WindowCm, Y / WindowCm, H / WindowCm, H / WindowCm);
	Out.B = FVector4f(C, S, 14.f + (BloodAux[i].Cell & 1), 2.f);
	Out.C = FVector4f(K, 0.f, 0.f, 0.f);
	return true;
}

void FDinoFxImpl::TickTracks(float Dt, const FDinoView& V)
{
	if (!TrackRT) return;
	SinceRedraw += Dt;
	const float Texel = WindowCm / 2048.f;
	// A little ahead of the viewer: marks behind the back are not seen.
	const FVector2D Want(V.Pos.X + V.Dir.X * 900.0 - WindowCm * 0.5, V.Pos.Y + V.Dir.Y * 900.0 - WindowCm * 0.5);
	bool bFull = FMath::Max(FMath::Abs(Want.X - TrackOrigin.X), FMath::Abs(Want.Y - TrackOrigin.Y)) > 450.0;
	if (bFull) TrackOrigin = FVector2D(FMath::GridSnap(Want.X, (double)Texel * 64), FMath::GridSnap(Want.Y, (double)Texel * 64));
	bFull |= SinceRedraw > 2.5f;        // ageing
	TArray<FDinoStamp> Out;
	FDinoStamp S;
	if (bFull)
	{
		SinceRedraw = 0.f;
		for (int32 i = 0; i < Owner->Tracks().Num(); ++i) if (MakePrint(i, S)) Out.Add(S);
		for (const FTrample& T : Trample) if (MakeTrample(T, S)) Out.Add(S);
		for (int32 i = 0; i < Owner->Blood().Num(); ++i) if (MakeBlood(i, S)) Out.Add(S);
	}
	else
	{
		for (int32 i : NewTracks) if (Owner->Tracks().IsValidIndex(i) && MakePrint(i, S)) Out.Add(S);
		for (int32 i : NewTrample) if (Trample.IsValidIndex(i) && MakeTrample(Trample[i], S)) Out.Add(S);
		for (int32 i : NewBlood) if (Owner->Blood().IsValidIndex(i) && MakeBlood(i, S)) Out.Add(S);
	}
	NewTracks.Reset();
	NewTrample.Reset();
	NewBlood.Reset();
	if (bFull || Out.Num()) FDinoGpu::DrawTracks(TrackRT, Atlas, AtlasGrid, bFull, MoveTemp(Out));
	PushWindow(TEXT("TrackWin"), TrackOrigin, WindowCm);
}

void FDinoFxImpl::TickBloodDecals(float Dt, const FDinoView& V)
{
	SinceDecals += Dt;
	if (!BloodDecals.Num() || SinceDecals < 0.2f) return;
	SinceDecals = 0.f;
	const TArray<FDinoBloodDrop>& List = Owner->Blood();
	// The nearest drops get a decal: it also lies on leaves, stones and snow, where the ground texture does not reach.
	TArray<TPair<float, int32>> Near;
	const float Reach = 3000.f * FMath::Min(V.Zoom, 4.f);
	for (int32 i = 0; i < List.Num(); ++i)
	{
		const float D = (float)FVector::DistSquared(List[i].Pos, V.Pos);
		if (D < Reach * Reach) Near.Emplace(D / FMath::Square(List[i].SizeCm), i);
	}
	Near.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	if (Near.Num() > BloodDecals.Num()) Near.SetNum(BloodDecals.Num());
	// Keep decals that already show one of these drops, so that nothing flickers.
	TMap<double, int32> Wanted;
	for (const auto& N : Near) Wanted.Add(List[N.Value].Time + N.Value * 1e-7, N.Value);
	TArray<int32> Free;
	TSet<double> Shown;
	for (int32 k = 0; k < BloodDecals.Num(); ++k)
	{
		FDecalSlot& S = BloodDecals[k];
		if (const int32* i = S.Blood >= 0 ? Wanted.Find(S.Stamp) : nullptr) { S.Blood = *i; Shown.Add(S.Stamp); }
		else { S.Blood = -1; Free.Add(k); }
	}
	for (const auto& W : Wanted)
	{
		if (Shown.Contains(W.Key) || !Free.Num()) continue;
		FDecalSlot& S = BloodDecals[Free.Pop()];
		S.Blood = W.Value;
		S.Stamp = W.Key;
		const FDinoBloodDrop& B = List[W.Value];
		const float H = B.SizeCm * 1.7f;
		S.Comp->DecalSize = FVector(28.f, H, H);
		S.Comp->SetWorldLocationAndRotation(B.Pos + FVector(0, 0, 14.0), FRotator(-90.f, FMath::RadiansToDegrees(BloodAux[W.Value].Yaw), 0.f));
		S.Comp->SetVisibility(true);
		S.Comp->MarkRenderStateDirty();
	}
	for (int32 k : Free) if (BloodDecals[k].Blood < 0 && BloodDecals[k].Comp->IsVisible()) BloodDecals[k].Comp->SetVisibility(false);
	for (FDecalSlot& S : BloodDecals)
	{
		if (S.Blood < 0) continue;
		const float Age = (float)(Now() - List[S.Blood].Time);
		const float Washed = FMath::Exp(-(float)(Owner->RainSeconds() - BloodAux[S.Blood].Rain0) / 150.f);
		S.Comp->SetDecalColor(FLinearColor((BloodAux[S.Blood].Cell + 0.5f) / 16.f, FMath::Exp(-Age / 240.f), Washed, 1.f));
	}
}
