#include "Ground/GroundCover.h"
#include "Ground/CoverMaps.h"
#include "InstancedStaticMesh/ISMInstanceUpdateChangeSet.h"
#include "InstancedStaticMesh/ISMInstanceDataManager.h"
#include "Async/ParallelFor.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialParameterCollection.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Tasks/Task.h"
#include "Camera/PlayerCameraManager.h"

DECLARE_CYCLE_STAT(TEXT("GroundCover game thread"), STAT_GroundCover, STATGROUP_Game);

namespace
{
	FORCEINLINE uint32 Mix(uint32 H) { H ^= H >> 16; H *= 0x7feb352dU; H ^= H >> 15; H *= 0x846ca68bU; return H ^ (H >> 16); }
	FORCEINLINE uint32 Hash(int32 A, int32 B, uint32 S) { return Mix((uint32)A * 0x9E3779B1U ^ Mix((uint32)B * 0x85EBCA77U + S * 0xC2B2AE3DU)); }
	FORCEINLINE float F01(uint32 H) { return (H >> 8) * (1.f / 16777216.f); }
	float Noise(float X, float Y, uint32 S)
	{
		const float Fx = FMath::FloorToFloat(X), Fy = FMath::FloorToFloat(Y); const int32 I = (int32)Fx, J = (int32)Fy; float A = X - Fx, B = Y - Fy; A = A * A * (3 - 2 * A); B = B * B * (3 - 2 * B);
		const float a = F01(Hash(I, J, S)), b = F01(Hash(I + 1, J, S)), c = F01(Hash(I, J + 1, S)), d = F01(Hash(I + 1, J + 1, S));
		return ((a * (1 - A) + b * A) * (1 - B) + (c * (1 - A) + d * A) * B) * 2 - 1;
	}
	float Fractal(float X, float Y, uint32 S, int32 Oct) { float V = 0, W = 1, T = 0; for (int32 o = 0; o < Oct; ++o) { V += W * Noise(X + 17.3f * o, Y - 9.1f * o, S + o * 101); T += W * W; W *= .55f; X *= 2.03f; Y *= 2.03f; } return V / FMath::Sqrt(T); }
	FORCEINLINE float Smooth(float A, float B, float X) { const float T = FMath::Clamp((X - A) / FMath::Max(B - A, 1e-5f), 0.f, 1.f); return T * T * (3 - 2 * T); }

	struct FRamp { float A = -1e9f, B = -1e9f, C = 1e9f, D = 1e9f; bool bOn = false; float operator()(float X) const { return Smooth(A, B, X) * (1 - Smooth(C, D, X)); } };
	struct FNearRule { float Amount = 0, Reach = 1; };
	struct FPatch { float Scale = 1, Lo = 0, Hi = 1, Floor = 0; int32 Oct = 2; };

	struct FCoverType
	{
		FString Name; uint32 Seed = 0; int32 Tier = 0;
		float PerM2 = 1, Near = 10, Far = 40, Fade = 4, Falloff = 1.5f, MinScale = .8f, MaxScale = 1.2f, Align = .5f, Sink = .01f, Tilt = 0, Height = .2f, Area = .05f, Shadow = 0, Wpo = 30, Clear = .02f, ScaleByDensity = 0, ScaleByLight = 0;
		bool bFloat = false; int32 Slot0 = 0;
		float Zone[CZ_Num] = { 0, 0, 0, 0, 1, .06f, .25f, .6f, .12f };
		FRamp Moisture, Light, Slope, Depth, Trail, Shore, Decid, Stream; float TrailEdge = 0, TrailAt = 1.8f, TrailWidth = .8f, StreamAdd = 0, DecidAdd = 0;
		FNearRule Trunk, Rock, Log; TArray<FPatch> Patches; TArray<float> Paint; TArray<FVector2f> SeasonCurve;
		TArray<int32> Mesh, FarMesh; TArray<float> MeshCdf, MeshScale; float Lod = 0, FarScale = 1;   // FarMesh: cheap versions beyond Lod metres
		float SeasonAt(float S) const { if (!SeasonCurve.Num()) return 1; if (S <= SeasonCurve[0].X) return SeasonCurve[0].Y; for (int32 i = 1; i < SeasonCurve.Num(); ++i) if (S <= SeasonCurve[i].X) return FMath::Lerp(SeasonCurve[i - 1].Y, SeasonCurve[i].Y, (S - SeasonCurve[i - 1].X) / FMath::Max(SeasonCurve[i].X - SeasonCurve[i - 1].X, 1e-4f)); return SeasonCurve.Last().Y; }
	};
	// Small, worn clearings. Use the same cell sampling, wind and compression as wild vegetation.
	float ClearingCover(const FCoverType& T,float X,float Y,bool bCamp,float& Scale)
	{
		float U = bCamp ? -.939693f*(X+120)-.342020f*(Y+470) : -.945519f*(X+165)-.325568f*(Y+260);
		float V = bCamp ?  .342020f*(X+120)-.939693f*(Y+470) :  .325568f*(X+165)-.945519f*(Y+260);
		float R = FMath::Sqrt(U*U+V*V);
		if (bCamp ? R>18 : U>17||U<.65f||FMath::Abs(V)>7.f) return -1;
		float Brush = Fractal(X*.60f,Y*.60f,765,2), Tex = Noise(X*2,Y*2,413);
		float Edge, Trample=0, Grass, Damp;
		if (bCamp)
		{
			float d = FMath::Abs(V) + Brush*.54f + .27f*Tex;
			float Path = 1-Smooth(.22f,.80f,FMath::Abs(V+.94f*FMath::Sin(U*.64f)+.23f*Brush));
			Trample = FMath::Max(1-Smooth(1.05f,2.7f,R+Tex*.24f),Path*.64f);
			Edge=Smooth(3.43f,4.76f,d+U*.05f);
			if(U<-.8f) Edge=FMath::Max(Edge,Smooth(1.45f,2.55f,d+(-U-1.6f)*.38f));
			if(U>3.7f) Edge=FMath::Max(Edge,Smooth(1.42f,2.89f,d));
			if(U>-1.2f&&U<2.1f&&V>.15f&&V<4.2f) Edge=0;
			float A=U-2.15f,B=V+3.15f;
			if (FMath::Abs(-.5f*A+.866025f*B)<1.50f && FMath::Abs(-.866025f*A-.50f*B)<1.46f) return 0;
			if(R<.91f || (U<-.86f && U>-2.56f && V>.63f && V<1.6f))return 0;
			if(R<5.35f && Edge<.25f) Scale=.74f+.14f*Brush;
			Grass=.95f-Trample*.68f;
			Damp=Smooth(11.9f,15.2f,U+Brush*1.52f);
		}
		else
		{
			Edge=FMath::Max(Smooth(.63f,1.34f,-V+.38f*Brush),Smooth(.86f,1.84f,V+.67f*Brush));
			Edge*=1-Smooth(8,12,U+.87f*Brush);
			Grass=Smooth(3.3f,6.f,U)-.37f*Edge;
			if(V<-.81f && U>3.15f && U<7.5f)Scale=1.28f;
			Damp=Smooth(9,12.4f,U+Brush);
			Trample=1-Smooth(.21f,.54f,FMath::Abs(V+.34f*Brush+.37f));
			Grass*=1-.56f*Trample;
		}
		float Open = 1-Edge;
		float Var = FMath::Clamp(.81f+.38f*Brush+.24f*Tex,.3f,1.f);
		const FString& S = T.Name;
		if(S==TEXT("fern_sword")) return Edge * (1-Damp);
		if(S==TEXT("fern_med")) return Edge*Var*(1-Damp);
		if(S==TEXT("bracken")) return Edge*Var*.18f;
		if(S==TEXT("blueberry")||S==TEXT("salal")) return .35f*Edge*Var;
		if(S==TEXT("fiddlehead"))return Edge*.63f;
		if(S==TEXT("grass_forest"))return FMath::Max(.16f,Grass*(.85f+.15f*Brush))*(1-Damp*.55f);
		if(S==TEXT("grass_meadow"))return .43f*Grass*Var*Open*(1-Trample);
		if(S==TEXT("turf_short"))return FMath::Max(Smooth(.40f,.92f,Grass)*(.72f+.22f*Brush)*Open,.42f*Edge)*(1-Damp*.5f)*(1-Trample*.8f);
		if(S==TEXT("turf_meadow"))return bCamp?0.f:.30f*Grass*Var*Open;
		if(S==TEXT("herbs"))return .55f*Edge*Var;
		if(S==TEXT("forest_mat"))return .30f+.60f*Var;
		if(S==TEXT("sorrel"))return (.38f+Edge*.57f)*Var*(1-.65f*Trample);
		if(S==TEXT("moss"))return (.33f+.64f*Edge)*Var;
		if(S==TEXT("flower_white"))return .12f*Open*Var;
		if(S==TEXT("leaf_litter")||S==TEXT("twigs"))return (.21f+.51f*Edge+.23f*Trample)*Var;
		if(S==TEXT("sedge"))return Damp*Smooth(-.6f,.63f,Brush);
		if(S==TEXT("reed"))return Damp*.53f*Smooth(-.2f,.47f,Tex+.4f*Brush);
		if(S==TEXT("horsetail"))return Damp*.38f;
		if(S==TEXT("shore_pebble"))return Damp*.73f;
		if(S==TEXT("pebble"))return .07f+.10f*Trample;
		if(S==TEXT("stone"))return .16f*Var;
		return 0;
	}
	struct FTier { float Cell = 8, Radius = 48; };
	struct FInst { FVector3f P; FQuat4f Q; float Scale, R; uint16 Type, Mesh, Cur; uint8 Level, Pool; int32 Slot; uint8 Rand, Tint, Lit; };
	struct FCell { TArray<FInst> I; float X, Y; };
	struct FUpdate { int32 Slot; FMatrix M; float C[4]; bool bCustom; };
	constexpr int32 LEVELS = 10;
}

struct FCoverCore
{
	FCoverMaps Maps; TArray<FTier> Tiers; TArray<FCoverType> Types; TArray<FString> MeshPaths; TArray<float> MeshShadow, MeshWpo;   // a pool = mesh * 2 + shadow
	TArray<TMap<FIntPoint, TUniquePtr<FCell>>> Cells; TArray<TArray<int32>> Free; TArray<int32> Count;                              // owned by the running job
	TArray<ADinoGroundCover::FSpot> Spots;
	TArray<TArray<FUpdate>> Out; TArray<int32> Cursor; UE::Tasks::FTask Job; bool bBusy = false, bPartial = false;
	double JobMs = 0, WorstJobMs = 0; int32 Visible = 0, Total = 0;

	bool Parse(const FString& File);
	float Density(const FCoverType& T, float X, float Y, const FCoverNear& N) const;       // plants per m2
	void Build(int32 Tier, FIntPoint C, FCell& Out) const;
	void Run(FVector2f Cam, float Season, float Dens, float Rad, bool bAll);
};

static FRamp ReadRamp(const TSharedPtr<FJsonObject>& O, const TCHAR* K)
{
	FRamp R; const TArray<TSharedPtr<FJsonValue>>* A; if (!O->TryGetArrayField(K, A)) return R; R.bOn = true; auto V = [&](int32 i) { return (float)(*A)[i]->AsNumber(); };
	if (A->Num() == 2) { R.A = V(0); R.B = V(1); } else if (A->Num() >= 4) { R.A = V(0); R.B = V(1); R.C = V(2); R.D = V(3); } return R;
}

bool FCoverCore::Parse(const FString& File)
{
	FString S; TSharedPtr<FJsonObject> O; if (!FFileHelper::LoadFileToString(S, *File) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(S), O) || !O) { UE_LOG(LogTemp, Error, TEXT("GroundCover: cannot read %s"), *File); return false; }
	for (const auto& V : O->GetArrayField(TEXT("tiers"))) { FTier T; T.Cell = V->AsObject()->GetNumberField(TEXT("cell")); T.Radius = V->AsObject()->GetNumberField(TEXT("radius")); Tiers.Add(T); }
	TMap<FString, int32> Index; int32 k = 0;
	for (const auto& V : O->GetArrayField(TEXT("types")))
	{
		const auto J = V->AsObject(); FCoverType T; bool bOff = false; if (J->TryGetBoolField(TEXT("off"), bOff) && bOff) continue;
		auto N = [&](const TCHAR* K, float& D) { double X; if (J->TryGetNumberField(K, X)) D = (float)X; };
		T.Name = J->GetStringField(TEXT("name")); T.Seed = FCrc::StrCrc32(*T.Name); T.Tier = J->GetIntegerField(TEXT("tier")); if (!Tiers.IsValidIndex(T.Tier)) continue; T.Far = Tiers[T.Tier].Radius;
		N(TEXT("per_m2"), T.PerM2); N(TEXT("near"), T.Near); N(TEXT("far"), T.Far); N(TEXT("fade"), T.Fade); N(TEXT("falloff"), T.Falloff); N(TEXT("align"), T.Align); N(TEXT("sink"), T.Sink); N(TEXT("tilt"), T.Tilt); N(TEXT("height"), T.Height); N(TEXT("area"), T.Area); N(TEXT("shadow"), T.Shadow); N(TEXT("wpo"), T.Wpo); N(TEXT("clear"), T.Clear);
		N(TEXT("trail_edge"), T.TrailEdge); N(TEXT("trail_at"), T.TrailAt); N(TEXT("trail_width"), T.TrailWidth); N(TEXT("stream_add"), T.StreamAdd); N(TEXT("decid_add"), T.DecidAdd); N(TEXT("scale_by_density"), T.ScaleByDensity); N(TEXT("scale_by_light"), T.ScaleByLight); J->TryGetBoolField(TEXT("float"), T.bFloat);
		const TArray<TSharedPtr<FJsonValue>>* A; if (J->TryGetArrayField(TEXT("scale"), A)) { T.MinScale = (*A)[0]->AsNumber(); T.MaxScale = (*A)[1]->AsNumber(); }
		T.Moisture = ReadRamp(J, TEXT("moisture")); T.Light = ReadRamp(J, TEXT("light")); T.Slope = ReadRamp(J, TEXT("slope")); T.Depth = ReadRamp(J, TEXT("depth")); T.Trail = ReadRamp(J, TEXT("trail")); T.Shore = ReadRamp(J, TEXT("shore")); T.Decid = ReadRamp(J, TEXT("decid")); T.Stream = ReadRamp(J, TEXT("stream"));
		if (!T.Depth.bOn) { T.Depth.C = 0.f; T.Depth.D = .03f; } if (!T.Trail.bOn) { T.Trail.A = .55f; T.Trail.B = 1.15f; } if (!T.Slope.bOn) { T.Slope.C = 38; T.Slope.D = 52; }
		const TSharedPtr<FJsonObject>* Z; const TCHAR* ZN[CZ_Num] = { TEXT("oldforest"), TEXT("youngforest"), TEXT("aspen"), TEXT("meadow"), TEXT("willow"), TEXT("gravel"), TEXT("rock"), TEXT("marsh"), TEXT("camp") };
		if (J->TryGetObjectField(TEXT("zones"), Z)) for (int32 i = 0; i < CZ_Num; ++i) { double X; if ((*Z)->TryGetNumberField(ZN[i], X)) T.Zone[i] = X; }
		auto Nr = [&](const TCHAR* K, FNearRule& R) { const TArray<TSharedPtr<FJsonValue>>* Q; if (J->TryGetArrayField(K, Q)) { R.Amount = (*Q)[0]->AsNumber(); R.Reach = (*Q)[1]->AsNumber(); } }; Nr(TEXT("trunk"), T.Trunk); Nr(TEXT("rock"), T.Rock); Nr(TEXT("log"), T.Log);
		if (J->TryGetArrayField(TEXT("patches"), A)) for (const auto& P : *A) { const auto& Q = P->AsArray(); FPatch F; F.Scale = Q[0]->AsNumber(); F.Lo = Q[1]->AsNumber(); F.Hi = Q[2]->AsNumber(); if (Q.Num() > 3) F.Floor = Q[3]->AsNumber(); T.Patches.Add(F); }
		T.Paint.Init(-1, Maps.PaintNames.Num()); if (J->TryGetObjectField(TEXT("paint"), Z)) for (int32 i = 0; i < Maps.PaintNames.Num(); ++i) { double X; if ((*Z)->TryGetNumberField(Maps.PaintNames[i].ToString(), X)) T.Paint[i] = X; }
		if (J->TryGetArrayField(TEXT("season"), A)) for (const auto& P : *A) T.SeasonCurve.Add(FVector2f(P->AsArray()[0]->AsNumber(), P->AsArray()[1]->AsNumber()));
		float Sum = 0; for (const auto& P : J->GetArrayField(TEXT("meshes")))
		{
			FString Path; float W = 1, Sc = 1; if (P->Type == EJson::String) Path = P->AsString(); else { const auto M = P->AsObject(); Path = M->GetStringField(TEXT("mesh")); double X; if (M->TryGetNumberField(TEXT("w"), X)) W = X; if (M->TryGetNumberField(TEXT("scale"), X)) Sc = X; }
			int32* I = Index.Find(Path); if (!I) { I = &Index.Add(Path, MeshPaths.Num()); MeshPaths.Add(Path); MeshShadow.Add(0); MeshWpo.Add(0); }
			MeshShadow[*I] = FMath::Max(MeshShadow[*I], T.Shadow); MeshWpo[*I] = FMath::Max(MeshWpo[*I], T.Wpo); T.Mesh.Add(*I); T.MeshScale.Add(Sc); T.MeshCdf.Add(Sum += W);
		}
		if (J->TryGetArrayField(TEXT("far_meshes"), A)) for (const auto& P : *A) { const FString Path = P->AsString(); int32* I = Index.Find(Path); if (!I) { I = &Index.Add(Path, MeshPaths.Num()); MeshPaths.Add(Path); MeshShadow.Add(0); MeshWpo.Add(0); } MeshWpo[*I] = FMath::Max(MeshWpo[*I], T.Wpo); T.Lod = T.Shadow; MeshShadow[*I] = FMath::Max(MeshShadow[*I], T.Shadow); T.FarMesh.Add(*I); }
		N(TEXT("lod"), T.Lod); if (!T.Mesh.Num()) continue; for (float& C : T.MeshCdf) C /= Sum;
		Types.Add(MoveTemp(T)); ++k;
	}
	Cells.SetNum(Tiers.Num()); Free.SetNum(MeshPaths.Num() * 2); Count.SetNumZeroed(MeshPaths.Num() * 2); Out.SetNum(MeshPaths.Num() * 2); Cursor.SetNumZeroed(MeshPaths.Num() * 2);
	UE_LOG(LogTemp, Display, TEXT("GroundCover: %d types, %d meshes"), Types.Num(), MeshPaths.Num()); return true;
}

float FCoverCore::Density(const FCoverType& T, float X, float Y, const FCoverNear& N) const
{
	if (FMath::Min3(N.Trunk, N.Rock, N.Log) < T.Clear) return 0;
	float D = T.Depth(Maps.Depth.At(X, Y)); if (D <= .001f) return 0;
	const float Tr = Maps.Trail.At(X, Y); D *= T.Trail(Tr); if (D <= .001f) return 0;
	const float zo = Maps.Zone[CZ_Old].At(X, Y), zy = Maps.Zone[CZ_Young].At(X, Y), za = Maps.Zone[CZ_Aspen].At(X, Y), zm = Maps.Zone[CZ_Meadow].At(X, Y);
	// The zones of the terrain exclude each other: in willow, gravel, rock, marsh nothing is left of the first four, so all nine are averaged (a product was zero there and left banks and slopes bare).
	float ZoneSum = zo * T.Zone[0] + zy * T.Zone[1] + za * T.Zone[2] + zm * T.Zone[3], ZoneAll = zo + zy + za + zm;
	for (int32 i = CZ_Willow; i < CZ_Num; ++i) { const float z = Maps.Zone[i].At(X, Y); ZoneSum += z * T.Zone[i] * (i == CZ_Rock ? .6f : 1.f); ZoneAll += z; }
	D *= ZoneSum / FMath::Max(ZoneAll, .05f); if (D <= .001f && T.StreamAdd == 0) { if (Maps.Paint.Nearest(X, Y) == 0 && Maps.Stream.At(X, Y) < .04f) return 0; }
	if (T.Moisture.bOn) D *= T.Moisture(Maps.Moisture.At(X, Y));
	if (T.Light.bOn) D *= T.Light(Maps.Light.At(X, Y));
	if (T.Shore.bOn) D *= T.Shore(Maps.Shore.At(X, Y));
	if (T.Stream.bOn) D *= T.Stream(Maps.Stream.At(X, Y));
	if (T.Decid.bOn) D *= T.Decid(Maps.Decid.At(X, Y));
	for (const FPatch& P : T.Patches) D *= FMath::Lerp(P.Floor, 1.f, Smooth(P.Lo, P.Hi, Fractal(X / P.Scale, Y / P.Scale, T.Seed + (uint32)(P.Scale * 64), P.Scale > 3 ? 3 : 2)));
	float Add = 0;
	if (T.Trunk.Amount != 0) Add += T.Trunk.Amount * FMath::Exp(-FMath::Max(N.Trunk, 0.f) / T.Trunk.Reach); if (T.Rock.Amount != 0) Add += T.Rock.Amount * FMath::Exp(-FMath::Max(N.Rock, 0.f) / T.Rock.Reach); if (T.Log.Amount != 0) Add += T.Log.Amount * FMath::Exp(-FMath::Max(N.Log, 0.f) / T.Log.Reach);
	if (T.TrailEdge != 0) Add += T.TrailEdge * FMath::Exp(-FMath::Square((Tr - T.TrailAt) / T.TrailWidth)); if (T.StreamAdd != 0) Add += T.StreamAdd * Maps.Stream.At(X, Y); if (T.DecidAdd != 0) Add += T.DecidAdd * Maps.Decid.At(X, Y);
	D *= FMath::Max(0.f, 1 + Add);
	const int32 Pk = Maps.Paint.Nearest(X, Y); if (Pk > 0) { const float V = Maps.PaintV.At(X, Y); const float M = T.Paint[Pk]; D = FMath::Lerp(D, M < 0 ? D : M * FMath::Min(1.f, .4f + D), V); if (M > 0) D = FMath::Max(D, M * V * .75f * T.Trail(Tr) * T.Depth(Maps.Depth.At(X, Y))); }
	// Perennial ribbons of low plants on wet woodland banks. The centre
	// of each channel, rocks, root collars and worn paths still stay clear.
	const float WaterLine = Maps.Stream.At(X,Y);
	if (WaterLine > .04f && zo + zy > .28f && Tr > .42f)
	{
		const float Bank = Smooth(.04f, .29f, WaterLine) * Smooth(.32f,.74f,zo+zy);
		const float LightGap = Fractal(X*.34f, Y*.34f, 5891U, 2);
		const float Slot = Smooth(.54f,1.33f,Tr) * T.Depth(Maps.Depth.At(X,Y));
		float K = 0.f;
		if (T.Name==TEXT("fern_sword")) K=.25f+.53f*Smooth(-.18f,.31f,LightGap);
		else if (T.Name==TEXT("fern_med")) K=.34f+.45f*Smooth(-.26f,.24f,LightGap);
		else if (T.Name==TEXT("sorrel")) K=.49f;
		else if (T.Name==TEXT("moss")) K=.84f;
		else if (T.Name==TEXT("grass_forest")) K=.35f+.27f*Smooth(-.34f,.3f,-LightGap);
		else if (T.Name==TEXT("fiddlehead")) K=.28f;
		else if (T.Name==TEXT("sedge")) K=.54f*Smooth(.32f,.84f,WaterLine);
		else if (T.Name==TEXT("horsetail")) K=.31f;
		else if (T.Name==TEXT("pebble")) K=.84f;
		else if (T.Name==TEXT("twigs")) K=.31f;
		D = FMath::Max(D, Bank*Slot*K);
	}
	return T.PerM2 * FMath::Min(D, 1.f);
}

void FCoverCore::Build(int32 Tier, FIntPoint C, FCell& Cell) const
{
	const float S = Tiers[Tier].Cell; Cell.X = (C.X + .5f) * S; Cell.Y = (C.Y + .5f) * S;
	for (int32 t = 0; t < Types.Num(); ++t)
	{
		const FCoverType& T = Types[t]; if (T.Tier != Tier) continue;
		const float Step = 1.f / FMath::Sqrt(T.PerM2 * 1.0f); const int32 I0 = FMath::CeilToInt(C.X * S / Step), I1 = FMath::CeilToInt((C.X + 1) * S / Step), J0 = FMath::CeilToInt(C.Y * S / Step), J1 = FMath::CeilToInt((C.Y + 1) * S / Step);
		for (int32 i = I0; i < I1; ++i) for (int32 j = J0; j < J1; ++j)
		{
			uint32 H = Hash(i, j, T.Seed); auto Rnd = [&H]() { H = Mix(H + 0x9E3779B9U); return F01(H); };
			const float X = (i + (Rnd() - .5f) * 1.5f) * Step, Y = (j + (Rnd() - .5f) * 1.5f) * Step; if (FMath::Abs(X) > Maps.Half - 2 || FMath::Abs(Y) > Maps.Half - 2) continue;
			const float U = Rnd(); if (U >= 1) continue;
			const FCoverNear N = Maps.Near(X, Y); float D = Density(T, X, Y, N) / T.PerM2;
			float ScaleLocal = 1.f;
			bool bCamp = FMath::Abs(X+120)<19 && FMath::Abs(Y+470)<19;
			if (bCamp || (FMath::Abs(X+165)<20 && FMath::Abs(Y+260)<16))
			{
				float K = ClearingCover(T,X,Y,bCamp,ScaleLocal);
				if(K >= 0.f && FMath::Min3(N.Trunk,N.Rock,N.Log) >= T.Clear)
				{
					float Cover = K*T.Depth(Maps.Depth.At(X,Y));
					D = bCamp ? Cover : FMath::Max(D,Cover);
				}
			}
			// after the hand made clearings: what a staged scene asks for wins
			for (const ADinoGroundCover::FSpot& Q : Spots)
			{
				const float q = FMath::Sqrt(FMath::Square(X - Q.X) + FMath::Square(Y - Q.Y)) / Q.R; if (q >= 1.f) continue;
				if (!Q.Kind.IsEmpty()) { bool bHit = false; TArray<FString> K; Q.Kind.ParseIntoArray(K, TEXT("|")); for (const FString& k : K) bHit |= T.Name.Contains(k); if (!bHit) continue; }
				const float In = 1.f - Smooth(.72f, 1.f, q + .2f * Noise(X * 1.7f, Y * 1.7f, 91));
				D = Q.Amount > 1.f ? FMath::Max(D, (Q.Amount - 1.f) * In) : D * FMath::Lerp(1.f, Q.Amount, In);
			}
			if (U >= D) continue;
			const FVector3f Nm = Maps.Normal(X, Y); const float Sl = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(Nm.Z, -1.f, 1.f))); if (Rnd() >= T.Slope(Sl)) continue;
			FInst P; const float Lit = Maps.Light.At(X, Y);
			float Sc = FMath::Lerp(T.MinScale, T.MaxScale, FMath::Pow(Rnd(), 1.4f)); Sc *= FMath::Lerp(1.f, FMath::Sqrt(FMath::Clamp(1 - U / FMath::Max(D, .01f), .05f, 1.f)) * .55f + .6f, T.ScaleByDensity) * FMath::Lerp(1.f, .55f + .6f * Lit, T.ScaleByLight);
			const float M = Rnd(); int32 m = 0; while (m < T.MeshCdf.Num() - 1 && M > T.MeshCdf[m]) ++m;
			const float Yaw = Rnd() * UE_TWO_PI; FVector3f Up = FMath::Lerp(FVector3f(0, 0, 1), Nm, T.Align); if (T.Tilt > 0) Up += FVector3f(Rnd() - .5f, Rnd() - .5f, 0) * T.Tilt; Up.Normalize();
			P.Q = FQuat4f::FindBetweenNormals(FVector3f(0, 0, 1), Up) * FQuat4f(FVector3f(0, 0, 1), Yaw);
			const float Z = T.bFloat ? Maps.Height(X, Y) + Maps.Depth.At(X, Y) : Maps.Height(X, Y); P.P = FVector3f(X, Y, Z - T.Sink * Sc) * 100.f; P.Scale = Sc * T.MeshScale[m] * ScaleLocal;
			const float V = Rnd(); P.R = T.Near + (T.Far - T.Near) * FMath::Pow(V, T.Falloff); P.Type = t; P.Mesh = P.Cur = T.Mesh[m]; P.Level = 0; P.Pool = 0; P.Slot = -1; P.Rand = (uint8)(Rnd() * 255); P.Tint = (uint8)(FMath::Clamp(.5f + .32f * Noise(X / 7, Y / 7, T.Seed + 5) + .25f * (Rnd() - .5f), 0.f, 1.f) * 255); P.Lit = (uint8)(FMath::Clamp(Lit, 0.f, 1.f) * 255);
			Cell.I.Add(P);
		}
		// Near the lake the sword ferns grow in overlapping rosettes at the foot of
		// the cedar. Keep them in their real cell so they react to feet and seasons.
		if (FMath::Abs(Cell.X+165)<S+18 && FMath::Abs(Cell.Y+260)<S+16 && T.Name==TEXT("fern_sword"))
		{
			static constexpr float Fronds[][3] = {
				{5.6f,-2.14f,1.52f},{6.27f,-2.32f,1.68f},{6.94f,-2.75f,1.38f},
				{6.58f,-1.47f,1.22f},{7.55f,-2.96f,1.54f},{7.82f,-2.36f,1.28f},{7.62f,-1.55f,1.42f},
				{7.15f,-3.70f,1.53f},{8.44f,-3.09f,1.33f},{8.92f,-2.47f,.97f},
				{6.8f,2.24f,1.45f},{7.9f,2.87f,1.36f},{8.63f,3.54f,1.13f},{9.14f,2.98f,1.11f}
			};
			uint32 J=0;
			for (auto& f: Fronds)
			{
				const float X=-165.f-.945519f*f[0]+.325568f*f[1], Y=-260.f-.325568f*f[0]-.945519f*f[1];
				uint32 H=Mix(T.Seed+(++J)*71U);
				if (FMath::FloorToInt(X/S)!=C.X || FMath::FloorToInt(Y/S)!=C.Y || Maps.Depth.At(X,Y)>.01f) continue;
				if (Spots.ContainsByPredicate([&](const ADinoGroundCover::FSpot& Q) { return Q.Amount < .1f && (Q.Kind.IsEmpty() || Q.Kind.Contains(TEXT("fern"))) && FMath::Square(X - Q.X) + FMath::Square(Y - Q.Y) < Q.R * Q.R; })) continue;
				FInst P;
				int32 m=H%T.Mesh.Num();
				P.P=FVector3f(X,Y,Maps.Height(X,Y)-.027f)*100;
				P.Q=FQuat4f::FindBetweenNormals(FVector3f(0,0,1),Maps.Normal(X,Y))*FQuat4f(FVector3f(0,0,1),F01(H)*UE_TWO_PI);
				P.Scale=f[2]*T.MeshScale[m];
				P.R=T.Far;P.Type=t;P.Mesh=P.Cur=T.Mesh[m];P.Level=0;P.Pool=0;P.Slot=-1;
				P.Rand=uint8(H);P.Tint=uint8(Mix(H));P.Lit=uint8(255*Maps.Light.At(X,Y));Cell.I.Add(P);
			}
		}
	}
	Cell.I.Shrink();
}

void FCoverCore::Run(FVector2f Cam, float Season, float Dens, float Rad, bool bAll)
{
	const double T0 = FPlatformTime::Seconds(); bPartial = false; Visible = Total = 0;
	TArray<float> Sea; for (const auto& T : Types) Sea.Add(T.SeasonAt(Season));
	auto Give = [&](FInst& P) { if (P.Slot < 0) return; const int32 Q = P.Cur * 2 + P.Pool; FUpdate& U = Out[Q].AddDefaulted_GetRef(); U.Slot = P.Slot; U.M = FScaleMatrix(0.0); U.M.SetOrigin(FVector(P.P)); U.bCustom = false; Free[Q].Add(P.Slot); P.Slot = -1; P.Level = 0; };
	for (int32 t = 0; t < Tiers.Num(); ++t)
	{
		const float S = Tiers[t].Cell, R = Tiers[t].Radius * Rad + S * .75f; TMap<FIntPoint, TUniquePtr<FCell>>& Map = Cells[t];
		for (auto It = Map.CreateIterator(); It; ++It) { FCell& C = *It->Value; if (FVector2f::Distance(Cam, FVector2f(C.X, C.Y)) > R + S * 1.2f) { for (FInst& P : C.I) Give(P); It.RemoveCurrent(); } }
		TArray<TPair<float, FIntPoint>> Need; const int32 K = FMath::CeilToInt(R / S) + 1; const FIntPoint O(FMath::FloorToInt(Cam.X / S), FMath::FloorToInt(Cam.Y / S));
		for (int32 a = -K; a <= K; ++a) for (int32 b = -K; b <= K; ++b) { const FIntPoint C(O.X + a, O.Y + b); const float d = FVector2f::Distance(Cam, FVector2f((C.X + .5f) * S, (C.Y + .5f) * S)); if (d < R && !Map.Contains(C)) Need.Emplace(d, C); }
		Need.Sort([](const auto& A, const auto& B) { return A.Key < B.Key; }); const int32 Max = 24; if (!bAll && Need.Num() > Max) { Need.SetNum(Max); bPartial = true; }
		TArray<TUniquePtr<FCell>> New; New.SetNum(Need.Num()); ParallelFor(Need.Num(), [&](int32 i) { New[i] = MakeUnique<FCell>(); Build(t, Need[i].Value, *New[i]); }, bAll ? EParallelForFlags::Unbalanced : EParallelForFlags::BackgroundPriority | EParallelForFlags::Unbalanced);
		for (int32 i = 0; i < Need.Num(); ++i) Map.Add(Need[i].Value, MoveTemp(New[i]));
		for (auto& KV : Map) for (FInst& P : KV.Value->I)
		{
			++Total; const FCoverType& T = Types[P.Type]; const float d = FMath::Sqrt(FMath::Square(P.P.X * .01f - Cam.X) + FMath::Square(P.P.Y * .01f - Cam.Y));
			const float s = Sea[P.Type], Ra = P.R * Rad * (s >= 1 ? 1.f : FMath::Min(1.f, s * 1.6f)); float V = FMath::Clamp((Ra - d) / T.Fade, 0.f, 1.f); if (s < 1) V *= FMath::Clamp(s * 1.8f - P.Rand / 255.f * .8f, 0.f, 1.f); if (Dens < 1 && P.Tint / 255.f * .5f + P.Rand / 510.f > Dens) V = 0;
			const float L = V * LEVELS; int32 Lv = P.Level; if (L > Lv + .75f || L < Lv - .75f || L <= 0 || L >= LEVELS) Lv = FMath::Clamp(FMath::RoundToInt(L), 0, LEVELS);
			uint8 Pool = P.Pool; if (T.Shadow > 0) { if (d < T.Shadow - 1) Pool = 1; else if (d > T.Shadow + 1) Pool = 0; }
			uint16 Cur = P.Cur; if (T.FarMesh.Num()) { if (d < T.Lod - 1) Cur = P.Mesh; else if (d > T.Lod + 1) Cur = T.FarMesh[P.Rand % T.FarMesh.Num()]; }
			if (Lv > 0) ++Visible; if (Lv == P.Level && ((Pool == P.Pool && Cur == P.Cur) || Lv == 0)) continue;
			if (Lv == 0) { Give(P); continue; }
			bool bNew = P.Slot < 0; if (!bNew && (Pool != P.Pool || Cur != P.Cur)) { Give(P); bNew = true; }
			const int32 Q = Cur * 2 + Pool; if (bNew) { P.Pool = Pool; P.Cur = Cur; P.Slot = Free[Q].Num() ? Free[Q].Pop(EAllowShrinking::No) : Count[Q]++; } P.Level = Lv;
			FUpdate& U = Out[Q].AddDefaulted_GetRef(); U.Slot = P.Slot; const float k = (float)Lv / LEVELS; const float Sc = P.Scale * (k * (2 - k)); U.M = FMatrix(FTransform3f(P.Q, P.P, FVector3f(Sc)).ToMatrixWithScale()); U.bCustom = bNew; U.C[0] = P.Rand / 255.f; U.C[1] = P.Tint / 255.f; U.C[2] = P.Lit / 255.f; U.C[3] = P.Scale;
		}
	}
	// a slot given back and taken again in one job appears twice: keep the order (stable), the later one wins
	for (auto& O : Out) O.StableSort([](const FUpdate& A, const FUpdate& B) { return A.Slot < B.Slot; });
	JobMs = (FPlatformTime::Seconds() - T0) * 1000; if (!bAll) WorstJobMs = FMath::Max(WorstJobMs, JobMs);
}

// ------------------------------------------------------------------------------------------------ actor
FBoxSphereBounds UGroundCoverISM::CalcBounds(const FTransform& T) const { return FBoxSphereBounds(FixedBox); }

void UGroundCoverISM::BuildComponentInstanceData(EShaderPlatform P, FInstanceUpdateComponentDesc& Out)
{
	Super::BuildComponentInstanceData(P, Out); auto Base = MoveTemp(Out.BuildChangeSet);
	Out.BuildChangeSet = [this, Base = MoveTemp(Base)](FISMInstanceUpdateChangeSet& C) { Base(C); if (C.Flags.bHasPerInstanceRandom) C.GeneratePerInstanceRandomIds = [R = Rand](TArray<float>& Ids) { FMemory::Memcpy(Ids.GetData(), R.GetData(), FMath::Min(Ids.Num(), R.Num()) * sizeof(float)); }; };
}

ADinoGroundCover::ADinoGroundCover()
{
	PrimaryActorTick.bCanEverTick = true; PrimaryActorTick.TickGroup = TG_PostUpdateWork; RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root")); RootComponent->SetMobility(EComponentMobility::Static);
}

ADinoGroundCover* ADinoGroundCover::Get(const UWorld* W) { if (W) for (TActorIterator<ADinoGroundCover> It(W); It; ++It) return *It; return nullptr; }
void ADinoGroundCover::BeginPlay() { Super::BeginPlay(); Setup(); }
void ADinoGroundCover::EndPlay(const EEndPlayReason::Type R) { Shutdown(); Super::EndPlay(R); }
void ADinoGroundCover::BeginDestroy() { if (Core) Core->Job.Wait(); Core.Reset(); Super::BeginDestroy(); }
void ADinoGroundCover::PostUnregisterAllComponents() { Super::PostUnregisterAllComponents(); }

TArray<ADinoGroundCover::FSpot> ADinoGroundCover::Spots;
bool ADinoGroundCover::Setup()
{
	if (Core) return true; if (bFailed) return false;
	TSharedPtr<FCoverCore> C = MakeShared<FCoverCore>(); C->Spots = Spots; const FString Dir = FPaths::IsRelative(DataFolder) ? FPaths::ProjectContentDir() / DataFolder : DataFolder;
	if (!C->Maps.Load(Dir / TEXT("cover.bin")) || !C->Parse(FPaths::ProjectContentDir() / TEXT("Data/groundcover.json"))) { bFailed = true; return false; }
	for (int32 i = 0; i < C->MeshPaths.Num() * 2; ++i)
	{
		const bool bShadow = i & 1; UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *C->MeshPaths[i / 2]); if (!M && !bShadow) UE_LOG(LogTemp, Warning, TEXT("GroundCover: no mesh %s"), *C->MeshPaths[i / 2]);
		if (!M || (bShadow && C->MeshShadow[i / 2] <= 0)) { Pools.Add(nullptr); continue; }
		UGroundCoverISM* P = NewObject<UGroundCoverISM>(this, NAME_None, RF_Transient | RF_DuplicateTransient | RF_TextExportTransient); P->SetMobility(EComponentMobility::Movable); P->SetStaticMesh(M); P->NumCustomDataFloats = 4; P->SetupAttachment(RootComponent);
		P->SetCollisionEnabled(ECollisionEnabled::NoCollision); P->SetGenerateOverlapEvents(false); P->SetCanEverAffectNavigation(false); P->bDisableCollision = true; P->SetCastShadow(bShadow); P->bAffectDynamicIndirectLighting = false; P->bAffectDistanceFieldLighting = false; P->bVisibleInRayTracing = false; P->SetReceivesDecals(false); P->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid;   // Docs/FOLIAGE_TECH.md: wind never redraws the shadow map
		P->WorldPositionOffsetDisableDistance = (int32)(C->MeshWpo[i / 2] * 100); if (C->MeshWpo[i / 2] <= 0) P->bEvaluateWorldPositionOffset = false; P->InstancingRandomSeed = 1 + i; P->bSelectable = false; P->bHasPerInstanceHitProxies = false;
		P->RegisterComponent(); Pools.Add(P);
	}
	Core = C; LastCam = FVector(1e12); return true;
}

void ADinoGroundCover::Shutdown()
{
	if (Core) { Core->Job.Wait(); Core.Reset(); }
	for (UGroundCoverISM* P : Pools) if (P) P->DestroyComponent(); Pools.Reset();
}

void ADinoGroundCover::Reload() { Shutdown(); bFailed = false; WorstMs = SumMs = 0; NumApplied = NumFrames = 0; Setup(); }

bool ADinoGroundCover::Camera(FVector& Out) const
{
	if (!CameraOverride.IsZero()) { Out = CameraOverride; return true; }
	const UWorld* W = GetWorld(); if (!W) return false;
	if (W->IsGameWorld()) if (const APlayerController* PC = W->GetFirstPlayerController()) if (PC->PlayerCameraManager) { Out = PC->PlayerCameraManager->GetCameraLocation(); return true; }
	if (W->ViewLocationsRenderedLastFrame.Num()) { Out = W->ViewLocationsRenderedLastFrame[0]; return true; } return false;
}

float ADinoGroundCover::Season() const
{
	if (SeasonOverride >= 0) return SeasonOverride; static TWeakObjectPtr<UMaterialParameterCollection> C; static bool bTried = false;
	if (!C.IsValid() && !bTried) { bTried = true; C = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Core/MPC_Nature.MPC_Nature"), nullptr, LOAD_Quiet | LOAD_NoWarn); }
	return C.IsValid() ? UKismetMaterialLibrary::GetScalarParameterValue(const_cast<ADinoGroundCover*>(this), C.Get(), TEXT("Season")) : 1.2f;
}

void ADinoGroundCover::Launch(const FVector& Cam, bool bAll)
{
	LastCam = Cam; LastSeason = Season(); LastDens = DensityScale; LastRad = RadiusScale; FCoverCore* C = Core.Get(); const FVector2f P(Cam.X * .01, Cam.Y * .01);
	if (bAll) { C->Run(P, LastSeason, LastDens, LastRad, true); return; }
	C->bBusy = true; C->Job = UE::Tasks::Launch(TEXT("GroundCover"), [C, P, S = LastSeason, D = LastDens, R = LastRad]() { C->Run(P, S, D, R, false); }, UE::Tasks::ETaskPriority::BackgroundNormal);
}

/** copy finished changes into the instance buffers; false while something is left */
bool ADinoGroundCover::Apply(double Ms)
{
	const double T0 = FPlatformTime::Seconds(); static const FMatrix Zero = FScaleMatrix(0.0); const FBox Box = FBox(LastCam - FVector(22000, 22000, 30000), LastCam + FVector(22000, 22000, 30000));
	for (int32 q = 0; q < Core->Out.Num(); ++q)
	{
		TArray<FUpdate>& O = Core->Out[q]; if (!O.Num()) continue; UGroundCoverISM* P = Pools[q]; if (!P) { O.Reset(); Core->Cursor[q] = 0; continue; }
		if (Core->Count[q] > P->GetInstanceCount()) { const int32 Want = FMath::Max(Core->Count[q] + 64, (int32)(Core->Count[q] * (Ms > 1e6 ? 1.3 : 1.12))); TArray<FTransform> A; A.Init(FTransform(FQuat::Identity, LastCam, FVector::ZeroVector), Want - P->GetInstanceCount()); P->FixedBox = Box; P->AddInstances(A, false, false, false); P->Rand.SetNumZeroed(Want); }
		if (!P->FixedBox.IsInside(FBox(LastCam - FVector(20000, 20000, 1000), LastCam + FVector(20000, 20000, 1000)))) P->FixedBox = Box;
		int32& i = Core->Cursor[q];
		while (i < O.Num())
		{
			// runs of neighbouring slots in one call
			int32 e = i + 1; while (e < O.Num() && e - i < 64 && O[e].Slot == O[e - 1].Slot + 1) ++e; FInstancedStaticMeshInstanceData D[64]; for (int32 k = i; k < e; ++k) D[k - i].Transform = O[k].M;
			P->BatchUpdateInstancesData(O[i].Slot, e - i, D, false, true); for (int32 k = i; k < e; ++k) if (O[k].bCustom) { P->Rand[O[k].Slot] = O[k].C[0]; P->SetCustomData(O[k].Slot, MakeArrayView(O[k].C, 4), false); }
			NumApplied += e - i; i = e; if ((FPlatformTime::Seconds() - T0) * 1000 > Ms) return false;
		}
		O.Reset(); i = 0;
	}
	return true;
}

void ADinoGroundCover::Tick(float Dt)
{
	Super::Tick(Dt); if (!GetWorld() || GetWorld()->WorldType == EWorldType::Inactive) return; SCOPE_CYCLE_COUNTER(STAT_GroundCover); if (!Setup()) return;
	FVector Cam; if (!Camera(Cam)) return; const double T0 = FPlatformTime::Seconds();
	if (Core->bBusy) { if (!Core->Job.IsCompleted()) return; if (FVector::Dist2D(Cam, LastCam) < 3500 || LastCam.X > 1e11) { if (!Apply(BudgetMs)) goto Done; } else Apply(1e9); Core->bBusy = false; bMore = Core->bPartial; }
	if (FVector::Dist2D(Cam, LastCam) > 3500) { Launch(Cam, true); Apply(1e9); return; }      // first frame, teleport
	if (bMore || FVector::Dist2D(Cam, LastCam) > 25 || FMath::Abs(Season() - LastSeason) > .01f || DensityScale != LastDens || RadiusScale != LastRad) Launch(Cam, false);
Done:
	const double Ms = (FPlatformTime::Seconds() - T0) * 1000; WorstMs = FMath::Max(WorstMs, Ms); SumMs += Ms; ++NumFrames;
}

void ADinoGroundCover::FlushAt(FVector L) { if (!Setup()) return; if (Core->bBusy) { Core->Job.Wait(); Apply(1e9); Core->bBusy = false; } Launch(L, true); Apply(1e9); bMore = false; }

FString ADinoGroundCover::GetStats() const
{
	if (!Core) return TEXT("not running"); FString S = FString::Printf(TEXT("visible %d of %d, job %.2f ms (worst %.2f), game thread avg %.3f ms worst %.3f ms, applied %lld in %lld frames"), Core->Visible, Core->Total, Core->JobMs, Core->WorstJobMs, NumFrames ? SumMs / NumFrames : 0., WorstMs, NumApplied, NumFrames);
	if (!Core->bBusy) { TArray<int32> N; N.SetNumZeroed(Core->Types.Num()); for (const auto& M : Core->Cells) for (const auto& KV : M) for (const FInst& P : KV.Value->I) if (P.Level) ++N[P.Type]; for (int32 i = 0; i < N.Num(); ++i) S += FString::Printf(TEXT("\n  %-18s %d"), *Core->Types[i].Name, N[i]); }
	return S;
}

float ADinoGroundCover::CoverHeightAt(double X, double Y) const
{
	const TSharedPtr<FCoverCore> C = Core; if (!C) return 0; const float x = X * .01, y = Y * .01; const FCoverNear N = C->Maps.Near(x, y); TArray<TPair<float, float>, TInlineAllocator<48>> L; const float S = LastSeason;
	for (const FCoverType& T : C->Types) if (T.Height > .04f) { const float D = C->Density(T, x, y, N) * T.SeasonAt(S) * T.Area; if (D > .01f) L.Emplace(T.Height, D); }
	L.Sort([](const auto& A, const auto& B) { return A.Key > B.Key; }); float H = 0, Open = 1; for (const auto& P : L) { const float c = 1 - FMath::Exp(-P.Value); H += Open * c * P.Key; Open *= 1 - c; } return H * 100;
}

float ADinoGroundCover::CoverDensityAt(double X, double Y, float MinH) const
{
	const TSharedPtr<FCoverCore> C = Core; if (!C) return 0; const float x = X * .01, y = Y * .01; const FCoverNear N = C->Maps.Near(x, y); float D = 0;
	for (const FCoverType& T : C->Types) if (T.Height * 100 >= MinH && T.Height > .02f) D += C->Density(T, x, y, N) * T.SeasonAt(LastSeason) * T.Area; return 1 - FMath::Exp(-D);
}

float ADinoGroundCover::GroundHeightAt(double X, double Y) { return Setup() ? Core->Maps.Height(X * .01, Y * .01) * 100 : 0.f; }
