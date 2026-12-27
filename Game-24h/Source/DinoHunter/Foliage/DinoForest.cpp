#include "Foliage/DinoForest.h"
#include "DinoHunterModule.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#include "Dom/JsonObject.h"

static const FName LeafState("leaf");
static constexpr int32 MaxCaps = 512, MaxMeshes = 128;

ADinoForest::ADinoForest()
{
	PrimaryActorTick.bCanEverTick = true; PrimaryActorTick.TickGroup = TG_PrePhysics;
	RootComponent = CreateDefaultSubobject<USceneComponent>("Root"); RootComponent->SetMobility(EComponentMobility::Static);
}

ADinoForest* ADinoForest::Get(const UObject* C)
{
	UWorld* W = C ? C->GetWorld() : nullptr;
	if (W) for (TActorIterator<ADinoForest> It(W); It; ++It) return *It;
	return nullptr;
}

void ADinoForest::BeginPlay() { Super::BeginPlay(); for (const FString& F : Files) LoadList(F); }
void ADinoForest::EndPlay(const EEndPlayReason::Type R) { Clear(); Super::EndPlay(R); }

void ADinoForest::Clear()
{
	for (FType& T : Types) { for (auto& C : T.Comps) if (C.IsValid()) C->DestroyComponent(); for (auto& C : T.NearComps) if (C.IsValid()) C->DestroyComponent(); }
	for (auto& C : CapPool) if (C) C->DestroyComponent();
	for (auto& C : MeshPool) if (C) C->DestroyComponent();
	Types.Reset(); Inst.Reset(); Solid = FGrid(); Soft = FGrid(); Pending.Reset(); CapPool.Reset(); MeshPool.Reset(); FreeCaps.Reset(); FreeMeshes.Reset(); ActiveCaps.Reset(); ActiveMeshes.Reset(); KeepAlive.Reset();
}

namespace
{
	double JNum(const FJsonObject& O, const TCHAR* K, double D) { double V = D; O.TryGetNumberField(FString(K), V); return V; }
	bool JBool(const FJsonObject& O, const TCHAR* K, bool D) { bool V = D; O.TryGetBoolField(FString(K), V); return V; }
	FVector3f JVec(const FJsonObject& O, const TCHAR* K)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		return O.TryGetArrayField(FString(K), A) && A->Num() == 3 ? FVector3f((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), (*A)[2]->AsNumber()) * 100.f : FVector3f::ZeroVector;
	}
#pragma pack(push, 1)
	struct FFileInst { float P[3]; int16 Q[4]; float S; float C; };
#pragma pack(pop)
	static_assert(sizeof(FFileInst) == 28);
}

UStaticMesh* ADinoForest::MeshFor(FType& T, FName State, bool bNear)
{
	auto& Meshes = bNear ? T.NearMeshes : T.Meshes; auto& Loaded = bNear ? T.NearLoaded : T.Loaded;
	const FName K = Meshes.Contains(State) ? State : LeafState;
	if (UStaticMesh** M = Loaded.Find(K)) return *M;
	const TSoftObjectPtr<UStaticMesh>* P = Meshes.Find(K);
	UStaticMesh* M = P && !P->IsNull() ? P->LoadSynchronous() : nullptr;
	if (P && !P->IsNull() && !M) UE_LOG(LogDino, Error, TEXT("DinoForest: %s has no mesh %s"), *T.Name.ToString(), *P->ToString());
	Loaded.Add(K, M); if (M) KeepAlive.AddUnique(M);
	return M;
}

bool ADinoForest::LoadList(const FString& File)
{
	const double T0 = FPlatformTime::Seconds();
	const FString Path = FPaths::IsRelative(File) ? FPaths::Combine(FPaths::ProjectContentDir(), File) : File;
	TArray64<uint8> D;
	if (!FFileHelper::LoadFileToArray(D, *Path) || D.Num() < 12 || FMemory::Memcmp(D.GetData(), "DFOR1\0\0\0", 8) != 0) { UE_LOG(LogDino, Error, TEXT("DinoForest: cannot read %s"), *Path); return false; }
	const uint32 JL = *reinterpret_cast<const uint32*>(D.GetData() + 8);
	const FUTF8ToTCHAR Txt(reinterpret_cast<const ANSICHAR*>(D.GetData() + 12), JL);
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(FString(Txt.Length(), Txt.Get())), Root) || !Root.IsValid()) { UE_LOG(LogDino, Error, TEXT("DinoForest: bad header in %s"), *Path); return false; }
	const uint8* Base = D.GetData() + 12 + JL;
	const double T1 = FPlatformTime::Seconds();
	int32 NComp = 0;
	for (const TSharedPtr<FJsonValue>& V : Root->GetArrayField(TEXT("types")))
	{
		const FJsonObject& O = *V->AsObject();
		const int32 TI = Types.AddDefaulted(); FType& T = Types[TI];
		T.Name = FName(*O.GetStringField(TEXT("name")));
		for (const auto& M : O.GetObjectField(TEXT("meshes"))->Values)
		{
			FString P = M.Value->AsString();
			if (!P.IsEmpty() && !P.Contains(TEXT("."))) P += TEXT(".") + FPaths::GetBaseFilename(P);
			T.Meshes.Add(FName(M.Key.Len(), *M.Key), TSoftObjectPtr<UStaticMesh>(FSoftObjectPath(P)));
		}
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (O.TryGetArrayField(TEXT("capsules"), A)) for (const auto& C : *A) { const FJsonObject& Q = *C->AsObject(); T.Capsules.Add({ JVec(Q, TEXT("a")), JVec(Q, TEXT("b")), (float)JNum(Q, TEXT("r"), 0.3) * 100.f }); }
		const TSharedPtr<FJsonObject>* CO = nullptr;
		if (O.TryGetObjectField(TEXT("cover"), CO)) { const FJsonObject& Q = **CO; T.Cover.Radius = JNum(Q, TEXT("radius"), 1) * 100; T.Cover.Z0 = JNum(Q, TEXT("z0"), 0) * 100; T.Cover.Z1 = JNum(Q, TEXT("z1"), 1) * 100; T.Cover.Density = JNum(Q, TEXT("density"), 1); T.Cover.Bare = JNum(Q, TEXT("bare"), 1); }
		T.bMeshCollision = JBool(O, TEXT("mesh_collision"), false);
		for (const FCapsule& C : T.Capsules) T.MaxReach = FMath::Max3(T.MaxReach, FVector2f(C.A).Size() + C.R, FVector2f(C.B).Size() + C.R);
		T.First = Inst.Num(); T.Num = O.GetIntegerField(TEXT("count"));
		const int64 Off = (int64)O.GetNumberField(TEXT("offset"));
		if (Base + Off + (int64)T.Num * (int64)sizeof(FFileInst) > D.GetData() + D.Num()) { UE_LOG(LogDino, Error, TEXT("DinoForest: %s is cut off"), *Path); T.Num = 0; break; }
		const FFileInst* F = reinterpret_cast<const FFileInst*>(Base + Off);

		const float Cell = JNum(O, TEXT("cell"), 128) * 100;
		const float Cull = JNum(O, TEXT("cull"), 0) * 100 * (JBool(O, TEXT("detail"), false) ? DetailScale : 1);
		const float Keep = JBool(O, TEXT("detail"), false) ? FMath::Clamp(DetailScale, 0.f, 1.f) : 1.f;
		struct FCellData { TArray<FTransform> X; TArray<float> C; FVector Origin; };
		TMap<FIntPoint, FCellData> Cells;
		Inst.Reserve(Inst.Num() + T.Num);
		for (int32 I = 0; I < T.Num; ++I)
		{
			FInst& X = Inst.AddDefaulted_GetRef();
			X.P = FVector3f(F[I].P[0], F[I].P[1], F[I].P[2]) * 100.f; X.Q = FQuat4f(F[I].Q[0] / 32767.f, F[I].Q[1] / 32767.f, F[I].Q[2] / 32767.f, F[I].Q[3] / 32767.f); X.Q.Normalize();
			X.S = F[I].S; X.Type = TI;
			if (Keep < 1 && (uint32(I) * 2654435761u) / 4294967296.0 > Keep) { continue; }
			const FIntPoint K(FMath::FloorToInt(X.P.X / Cell), FMath::FloorToInt(X.P.Y / Cell));
			FCellData& CD = Cells.FindOrAdd(K); if (!CD.X.Num()) CD.Origin = FVector((K.X + 0.5) * Cell, (K.Y + 0.5) * Cell, X.P.Z);
			CD.X.Add(FTransform(FQuat(X.Q), FVector(X.P) - CD.Origin, FVector(X.S))); CD.C.Add(F[I].C);
		}
		const bool bShadow = JBool(O, TEXT("shadow"), true), bDF = JBool(O, TEXT("df"), true), bGI = JBool(O, TEXT("gi"), true), bWpo = JBool(O, TEXT("wind"), true);
		const int32 WpoDist = (int32)(JNum(O, TEXT("wind_dist"), 60) * 100);
		// "near" meshes (triangle foliage that can sway) inside near_dist, the normal ones (voxels far away) outside
		const TSharedPtr<FJsonObject>* NO = nullptr; const float NearDist = JNum(O, TEXT("near_dist"), 130) * 100;
		if (O.TryGetObjectField(TEXT("near"), NO)) for (const auto& M : (*NO)->Values)
		{
			FString P = M.Value->AsString(); if (!P.IsEmpty() && !P.Contains(TEXT("."))) P += TEXT(".") + FPaths::GetBaseFilename(P);
			T.NearMeshes.Add(FName(M.Key.Len(), *M.Key), TSoftObjectPtr<UStaticMesh>(FSoftObjectPath(P)));
		}
		for (int32 Near = 0; Near < (T.NearMeshes.Num() ? 2 : 1); ++Near)
		for (auto& KV : Cells)
		{
			UStaticMesh* Mesh = MeshFor(T, CurState, Near == 1);
			UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
			C->SetMobility(EComponentMobility::Static); C->SetCollisionEnabled(ECollisionEnabled::NoCollision); C->SetGenerateOverlapEvents(false); C->SetCanEverAffectNavigation(false);
			C->bDisableCollision = true;
			C->SetStaticMesh(Mesh);
			C->bEvaluateWorldPositionOffset = bWpo; C->WorldPositionOffsetDisableDistance = WpoDist;
			C->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Rigid;   // wind never redraws the shadow map
			C->SetCastShadow(bShadow); C->bAffectDistanceFieldLighting = bDF; C->bAffectDynamicIndirectLighting = bGI;
			if (Near) { C->SetCullDistances(int32(NearDist), int32(NearDist)); C->bAffectDistanceFieldLighting = false; }
			else
			{
				if (Cull > 0) C->SetCullDistances(int32(Cull * 0.85f), int32(Cull));
				if (T.NearMeshes.Num()) { C->InstanceMinDrawDistance = int32(NearDist); C->bEvaluateWorldPositionOffset = false; }
			}
			C->SetupAttachment(RootComponent); C->SetWorldLocation(KV.Value.Origin);
			C->NumCustomDataFloats = 1; C->AddInstances(KV.Value.X, false, false, false);
			if (C->PerInstanceSMCustomData.Num() == KV.Value.C.Num()) C->PerInstanceSMCustomData = KV.Value.C;
			C->RegisterComponent(); if (!Mesh) C->SetVisibility(false);
			(Near ? T.NearComps : T.Comps).Add(C); ++NComp;
		}
	}
	const double T2 = FPlatformTime::Seconds();
	Rebuild();
	UE_LOG(LogDino, Display, TEXT("DinoForest: %s, %d instances of %d types, %d components, read %.2f s, components %.2f s, grids %.2f s"), *FPaths::GetCleanFilename(Path), Inst.Num(), Types.Num(), NComp, T1 - T0, T2 - T1, FPlatformTime::Seconds() - T2);
	return true;
}

// ---------------------------------------------------------------- grid

void ADinoForest::FGrid::Build(const TArray<FInst>& I, const TArray<int32>& Use, float InCell)
{
	Cell = InCell; Start.Reset(); Items.Reset(); NX = NY = 0; if (!Use.Num()) return;
	FVector2f Lo(FLT_MAX, FLT_MAX), Hi(-FLT_MAX, -FLT_MAX);
	for (int32 K : Use) { const FVector2f P(I[K].P.X, I[K].P.Y); Lo = FVector2f::Min(Lo, P); Hi = FVector2f::Max(Hi, P); }
	Min = Lo; NX = FMath::FloorToInt((Hi.X - Lo.X) / Cell) + 1; NY = FMath::FloorToInt((Hi.Y - Lo.Y) / Cell) + 1;
	Start.SetNumZeroed(NX * NY + 1); Items.SetNumUninitialized(Use.Num());
	auto Id = [&](int32 K) { return FMath::Min(int32((I[K].P.X - Min.X) / Cell), NX - 1) * NY + FMath::Min(int32((I[K].P.Y - Min.Y) / Cell), NY - 1); };
	for (int32 K : Use) ++Start[Id(K) + 1];
	for (int32 C = 0; C < NX * NY; ++C) Start[C + 1] += Start[C];
	TArray<int32> At(Start); for (int32 K : Use) Items[At[Id(K)]++] = K;
}

template <class F> void ADinoForest::FGrid::ForBox(const FVector2f& Lo, const FVector2f& Hi, F&& Fn) const
{
	if (!NX) return;
	const int32 X0 = FMath::Max(0, FMath::FloorToInt((Lo.X - Reach - Min.X) / Cell)), X1 = FMath::Min(NX - 1, FMath::FloorToInt((Hi.X + Reach - Min.X) / Cell));
	const int32 Y0 = FMath::Max(0, FMath::FloorToInt((Lo.Y - Reach - Min.Y) / Cell)), Y1 = FMath::Min(NY - 1, FMath::FloorToInt((Hi.Y + Reach - Min.Y) / Cell));
	for (int32 X = X0; X <= X1; ++X) for (int32 Y = Y0; Y <= Y1; ++Y)
		for (int32 K = Start[X * NY + Y]; K < Start[X * NY + Y + 1]; ++K) Fn(Items[K]);
}

/** Calls Fn(Lo, Hi) for short boxes along the segment, so long thin lines touch few cells. Fn returns false to stop. */
template <class F> static void AlongLine(const FVector2f& A, const FVector2f& B, float Step, F&& Fn)
{
	const float L = (B - A).Size(); const int32 K = FMath::Max(1, FMath::CeilToInt(L / Step));
	for (int32 I = 0; I < K; ++I) { const FVector2f P = A + (B - A) * (float(I) / K), Q = A + (B - A) * (float(I + 1) / K); if (!Fn(FVector2f::Min(P, Q), FVector2f::Max(P, Q), I)) return; }
}

void ADinoForest::Rebuild()
{
	TArray<int32> A, C; float RA = 0, RC = 0;
	for (int32 I = 0; I < Inst.Num(); ++I)
	{
		const FType& T = Types[Inst[I].Type];
		if (T.Capsules.Num() || T.bMeshCollision) { A.Add(I); RA = FMath::Max(RA, T.MaxReach * Inst[I].S); }
		if (T.Cover.Density > 0) { C.Add(I); RC = FMath::Max(RC, T.Cover.Radius * Inst[I].S); }
	}
	Solid.Build(Inst, A, 800); Solid.Reach = RA; Soft.Build(Inst, C, 800); Soft.Reach = RC;
}

FDinoTrunk ADinoForest::MakeTrunk(int32 I, const FCapsule& C) const
{
	FDinoTrunk R; R.Base = FVector(ToWorld(Inst[I], C.A)); R.Top = FVector(ToWorld(Inst[I], C.B)); R.Radius = C.R * Inst[I].S; R.Type = Types[Inst[I].Type].Name; R.Instance = I; return R;
}

void ADinoForest::TrunksInRadius(const FVector& Center, float Radius, TArray<FDinoTrunk>& Out, float MinR) const
{
	Out.Reset(); const FVector2f P(Center.X, Center.Y);
	Solid.ForBox(P - FVector2f(Radius), P + FVector2f(Radius), [&](int32 I)
	{
		for (const FCapsule& C : Types[Inst[I].Type].Capsules)
		{
			if (C.R * Inst[I].S < MinR) continue;
			const FVector3f A = ToWorld(Inst[I], C.A), B = ToWorld(Inst[I], C.B);
			const FVector Q = FMath::ClosestPointOnSegment(FVector(Center.X, Center.Y, 0), FVector(A.X, A.Y, 0), FVector(B.X, B.Y, 0));
			const float Dist = FVector2D(Q.X - Center.X, Q.Y - Center.Y).Size() - C.R * Inst[I].S;
			if (Dist <= Radius) { FDinoTrunk T = MakeTrunk(I, C); T.Distance = Dist; Out.Add(T); }
		}
	});
	Out.Sort([](const FDinoTrunk& X, const FDinoTrunk& Y) { return X.Distance < Y.Distance; });
}

/** Segment P + t*D (t 0..1) against a capsule. */
static bool SegCapsule(const FVector& P, const FVector& D, const FVector& A, const FVector& B, double R, double& T)
{
	const FVector BA = B - A, OA = P - A; const double BABA = BA | BA, BARD = BA | D, BAOA = BA | OA, RDOA = D | OA, OAOA = OA | OA, DD = D | D;
	if (FMath::PointDistToSegmentSquared(P, A, B) <= R * R) { T = 0; return true; }
	const double a = BABA * DD - BARD * BARD, b = BABA * RDOA - BAOA * BARD, c = BABA * OAOA - BAOA * BAOA - R * R * BABA;
	double Best = 2;
	if (FMath::Abs(a) > 1e-9) { const double h = b * b - a * c; if (h >= 0) { const double t = (-b - FMath::Sqrt(h)) / a, y = BAOA + t * BARD; if (y > 0 && y < BABA && t >= 0) Best = t; } }
	for (const FVector& E : { A, B }) { const FVector OC = P - E; const double b2 = D | OC, c2 = (OC | OC) - R * R, h = b2 * b2 - DD * c2; if (h > 0) { const double t = (-b2 - FMath::Sqrt(h)) / DD; if (t >= 0) Best = FMath::Min(Best, t); } }
	T = Best; return Best <= 1;
}

bool ADinoForest::FirstTrunkHit(const FVector& A, const FVector& B, FDinoTrunk& Out, float Inflate) const
{
	double Best = 2; int32 BI = -1; const FCapsule* BC = nullptr; const FVector D = B - A;
	const FVector2f A2(A.X, A.Y), B2(B.X, B.Y); const int32 Steps = FMath::Max(1, FMath::CeilToInt((B2 - A2).Size() / Solid.Cell));
	AlongLine(A2, B2, Solid.Cell, [&](const FVector2f& Lo, const FVector2f& Hi, int32 K)
	{
		Solid.ForBox(Lo - FVector2f(Inflate), Hi + FVector2f(Inflate), [&](int32 I)
		{
			for (const FCapsule& C : Types[Inst[I].Type].Capsules)
			{
				double T; if (SegCapsule(A, D, FVector(ToWorld(Inst[I], C.A)), FVector(ToWorld(Inst[I], C.B)), C.R * Inst[I].S + Inflate, T) && T < Best) { Best = T; BI = I; BC = &C; }
			}
		});
		return Best > double(K + 1) / Steps;   // nothing further along can be nearer
	});
	if (BI < 0) return false;
	Out = MakeTrunk(BI, *BC); Out.Hit = A + D * Best; Out.Distance = D.Size() * Best;
	Out.Normal = (Out.Hit - FMath::ClosestPointOnSegment(Out.Hit, Out.Base, Out.Top)).GetSafeNormal(); return true;
}

float ADinoForest::CoverOne(const FInst& I, const FVector3f& A, const FVector3f& B) const
{
	const FCover& C = Types[I.Type].Cover; const float R = C.Radius * I.S, Z0 = I.P.Z + C.Z0 * I.S, Z1 = I.P.Z + C.Z1 * I.S;
	const FVector2f P(A.X - I.P.X, A.Y - I.P.Y), D(B.X - A.X, B.Y - A.Y); const float DD = D.SizeSquared();
	float T0 = 0, T1 = 1;
	if (DD < 1.f) { if (P.SizeSquared() > R * R) return 0; }
	else { const float b = (P | D) / DD, c = (P.SizeSquared() - R * R) / DD, h = b * b - c; if (h <= 0) return 0; const float s = FMath::Sqrt(h); T0 = FMath::Max(0.f, -b - s); T1 = FMath::Min(1.f, -b + s); }
	const float DZ = B.Z - A.Z;
	if (FMath::Abs(DZ) > 1.f) { float Ta = (Z0 - A.Z) / DZ, Tb = (Z1 - A.Z) / DZ; if (Ta > Tb) Swap(Ta, Tb); T0 = FMath::Max(T0, Ta); T1 = FMath::Min(T1, Tb); }
	else if (A.Z < Z0 || A.Z > Z1) return 0;
	return T1 > T0 ? (T1 - T0) * (B - A).Size() * 0.01f * C.Density : 0;
}

float ADinoForest::CoverAlong(const FVector& A, const FVector& B) const
{
	const FVector3f A3(A), B3(B); const bool bBare = CurState != LeafState; double Sum = 0;
	// cells are visited once: walk them in the box of every step, count an instance only in the step that owns its projection
	const FVector2f A2(A3.X, A3.Y), B2(B3.X, B3.Y), D = B2 - A2; const float DD = FMath::Max(D.SizeSquared(), 1.f); const int32 Steps = FMath::Max(1, FMath::CeilToInt(D.Size() / Soft.Cell));
	AlongLine(A2, B2, Soft.Cell, [&](const FVector2f& Lo, const FVector2f& Hi, int32 K)
	{
		Soft.ForBox(Lo, Hi, [&](int32 I)
		{
			const float T = FMath::Clamp(((FVector2f(Inst[I].P.X, Inst[I].P.Y) - A2) | D) / DD, 0.f, 1.f);
			if (FMath::Min(int32(T * Steps), Steps - 1) != K || Types[Inst[I].Type].bHidden) return;
			const float C = CoverOne(Inst[I], A3, B3); if (C > 0) Sum += C * (bBare ? Types[Inst[I].Type].Cover.Bare : 1.f);
		});
		return Sum < 8;
	});
	FDinoTrunk H; if (Sum < 8 && FirstTrunkHit(A, B, H)) Sum += FMath::Clamp(H.Radius / 40.f, 0.2f, 3.f);
	return float(Sum);
}

float ADinoForest::CoverAt(const FVector& P, float Radius) const
{
	double S = 0; for (int32 K = 0; K < 4; ++K) { const FVector D = FRotator(0, K * 45, 0).Vector() * Radius; S += CoverAlong(P - D, P + D); }
	return float(S / 4 / (2 * Radius * 0.01));
}

// ---------------------------------------------------------------- seasons

void ADinoForest::SwapOne(int32 TI, int32 CI)
{
	FType& T = Types[TI];
	for (int32 Near = 0; Near < 2; ++Near)
	{
		auto& L = Near ? T.NearComps : T.Comps; UInstancedStaticMeshComponent* C = L.IsValidIndex(CI) ? L[CI].Get() : nullptr; if (!C) continue;
		UStaticMesh* M = T.bHidden ? nullptr : MeshFor(T, CurState, Near == 1);
		if (M && C->GetStaticMesh() != M)
		{   // a registered static component refuses a new mesh once the world plays: without this the leaves never fell in a running game
			const bool bReg = C->IsRegistered(); if (bReg) C->UnregisterComponent();
			C->SetStaticMesh(M); if (bReg) C->RegisterComponent();
		}
		const bool V = M != nullptr; if (C->IsVisible() != V) C->SetVisibility(V);
	}
}

void ADinoForest::SetState(FName State, int32 PerFrame)
{
	CurState = State; Pending.Reset(); PendingPerFrame = PerFrame;
	for (int32 T = 0; T < Types.Num(); ++T) if (Types[T].Meshes.Num() > 1) { MeshFor(Types[T], State); if (Types[T].NearMeshes.Num()) MeshFor(Types[T], State, true); for (int32 C = 0; C < Types[T].Comps.Num(); ++C) Pending.Add({ T, C }); }
	if (PerFrame <= 0) { for (auto& P : Pending) SwapOne(P.Key, P.Value); Pending.Reset(); return; }
	FVector Eye = FVector::ZeroVector; if (APlayerController* PC = GetWorld()->GetFirstPlayerController()) { FRotator R; PC->GetPlayerViewPoint(Eye, R); }
	Pending.Sort([&](const TPair<int32, int32>& A, const TPair<int32, int32>& B)
	{
		auto D = [&](const TPair<int32, int32>& P) { auto* C = Types[P.Key].Comps[P.Value].Get(); return C ? FVector::DistSquared2D(C->GetComponentLocation(), Eye) : 0; };
		return D(A) > D(B);   // popped from the end: near first
	});
}

void ADinoForest::SetWindInShadows(bool bOn)
{
	auto Set = [&](UInstancedStaticMeshComponent* C)
	{
		if (!C || !C->bEvaluateWorldPositionOffset) return;
		C->ShadowCacheInvalidationBehavior = bOn ? EShadowCacheInvalidationBehavior::Auto : EShadowCacheInvalidationBehavior::Rigid;
		C->SetCustomPrimitiveDataFloat(7, bOn ? 1.f : 0.f);   // TW_ShadowWind in treewind.py
		C->MarkRenderStateDirty();
	};
	for (FType& T : Types) { for (auto& C : T.Comps) Set(C.Get()); for (auto& C : T.NearComps) Set(C.Get()); }
}

void ADinoForest::SetTypeHidden(FName Name, bool bHide)
{
	for (int32 T = 0; T < Types.Num(); ++T) if (Types[T].Name == Name && Types[T].bHidden != bHide) { Types[T].bHidden = bHide; for (int32 C = 0; C < Types[T].Comps.Num(); ++C) SwapOne(T, C); }
}

int32 ADinoForest::RemoveIn(const FVector2D& Center, float Radius, const FString& Text)
{
	int32 Num = 0;
	for (FType& T : Types)
	{
		if (!Text.IsEmpty() && !T.Name.ToString().Contains(Text)) continue;
		for (int32 I = T.First; I < T.First + T.Num; ++I)
			if (FVector2D::DistSquared(FVector2D(Inst[I].P.X, Inst[I].P.Y), Center) < Radius * Radius) { Inst[I].P.Z -= 1.0e5f; ++Num; }
		for (int32 Near = 0; Near < 2; ++Near) for (auto& W : Near ? T.NearComps : T.Comps)
		{
			UInstancedStaticMeshComponent* C = W.Get(); if (!C || FVector2D::Distance(FVector2D(C->GetComponentLocation()), Center) > Radius + 37000.) continue;
			TArray<int32> Out; FTransform X;
			for (int32 k = 0; k < C->GetInstanceCount(); ++k) if (C->GetInstanceTransform(k, X, true) && FVector2D::DistSquared(FVector2D(X.GetLocation()), Center) < Radius * Radius) Out.Add(k);
			if (Out.Num()) C->RemoveInstances(Out);
		}
	}
	CollTimer = 0; return Num;
}

// ---------------------------------------------------------------- collision around movers

void ADinoForest::RegisterMover(AActor* A, float R) { if (A) { UnregisterMover(A); Movers.Add({ A, R }); CollTimer = 0; } }
void ADinoForest::UnregisterMover(AActor* A) { Movers.RemoveAll([A](const FMover& M) { return !M.Actor.IsValid() || M.Actor == A; }); }

void ADinoForest::UpdateCollision()
{
	TSet<uint64> Want; TSet<uint64> WantMesh;
	for (int32 M = Movers.Num() - 1; M >= 0; --M)
	{
		AActor* A = Movers[M].Actor.Get(); if (!A) { Movers.RemoveAtSwap(M); continue; }
		const FVector P = A->GetActorLocation() + A->GetVelocity() * 0.3; const float R = Movers[M].Radius > 0 ? Movers[M].Radius : CollisionRadius; const FVector2f P2(P.X, P.Y);
		Solid.ForBox(P2 - FVector2f(R), P2 + FVector2f(R), [&](int32 I)
		{
			const FType& T = Types[Inst[I].Type]; const float Reach = R + T.MaxReach * Inst[I].S;
			if ((FVector2f(Inst[I].P.X, Inst[I].P.Y) - P2).SizeSquared() > Reach * Reach) return;
			if (T.bMeshCollision) WantMesh.Add(I); else for (int32 K = 0; K < T.Capsules.Num(); ++K) Want.Add(uint64(I) << 8 | K);
		});
	}
	for (auto It = ActiveCaps.CreateIterator(); It; ++It) if (!Want.Contains(It.Key())) { CapPool[It.Value()]->SetCollisionEnabled(ECollisionEnabled::NoCollision); FreeCaps.Add(It.Value()); It.RemoveCurrent(); }
	for (auto It = ActiveMeshes.CreateIterator(); It; ++It) if (!WantMesh.Contains(It.Key())) { MeshPool[It.Value()]->SetCollisionEnabled(ECollisionEnabled::NoCollision); FreeMeshes.Add(It.Value()); It.RemoveCurrent(); }
	for (uint64 K : Want)
	{
		if (ActiveCaps.Contains(K)) continue;
		if (!FreeCaps.Num())
		{
			if (CapPool.Num() >= MaxCaps) break;
			UCapsuleComponent* C = NewObject<UCapsuleComponent>(this); C->SetMobility(EComponentMobility::Movable); C->SetCollisionProfileName(TEXT("BlockAll")); C->SetCollisionObjectType(ECC_WorldStatic); C->SetGenerateOverlapEvents(false); C->SetCanEverAffectNavigation(false);
			C->SetHiddenInGame(true); C->ComponentTags.Add("Trunk"); C->RegisterComponent(); FreeCaps.Add(CapPool.Add(C));
		}
		const int32 S = FreeCaps.Pop(EAllowShrinking::No); const int32 I = int32(K >> 8); const FCapsule& Q = Types[Inst[I].Type].Capsules[K & 255];
		const FVector A(ToWorld(Inst[I], Q.A)), B(ToWorld(Inst[I], Q.B)); const float R = Q.R * Inst[I].S;
		UCapsuleComponent* C = CapPool[S]; C->SetCapsuleSize(R, (B - A).Size() * 0.5f + R, false);
		C->SetWorldLocationAndRotation((A + B) * 0.5, FRotationMatrix::MakeFromZ(B - A).ToQuat(), false, nullptr, ETeleportType::TeleportPhysics);
		C->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics); ActiveCaps.Add(K, S);
	}
	for (uint64 K : WantMesh)
	{
		if (ActiveMeshes.Contains(K)) continue;
		const FInst& X = Inst[K]; UStaticMesh* M = MeshFor(Types[X.Type], LeafState); if (!M) continue;
		if (!FreeMeshes.Num())
		{
			if (MeshPool.Num() >= MaxMeshes) break;
			UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this); C->SetMobility(EComponentMobility::Movable); C->SetCollisionProfileName(TEXT("BlockAll")); C->SetCollisionObjectType(ECC_WorldStatic); C->SetGenerateOverlapEvents(false); C->SetCanEverAffectNavigation(false);
			C->SetVisibility(false); C->SetCastShadow(false); C->bAffectDistanceFieldLighting = false; C->ComponentTags.Add("Rock"); C->RegisterComponent(); FreeMeshes.Add(MeshPool.Add(C));
		}
		const int32 S = FreeMeshes.Pop(EAllowShrinking::No); UStaticMeshComponent* C = MeshPool[S];
		C->SetWorldTransform(FTransform(FQuat(X.Q), FVector(X.P), FVector(X.S)), false, nullptr, ETeleportType::TeleportPhysics); C->SetStaticMesh(M); C->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics); ActiveMeshes.Add(K, S);
	}
}

void ADinoForest::Tick(float Dt)
{
	Super::Tick(Dt);
	for (int32 K = 0; K < PendingPerFrame && Pending.Num(); ++K) { const auto P = Pending.Pop(EAllowShrinking::No); SwapOne(P.Key, P.Value); }
	if ((CollTimer -= Dt) <= 0 && Movers.Num()) { CollTimer = 0.1f; UpdateCollision(); }
}

FString ADinoForest::Describe() const
{
	FString S; for (const FType& T : Types) S += FString::Printf(TEXT("%s: %d instances, %d components\n"), *T.Name.ToString(), T.Num, T.Comps.Num());
	return S + FString::Printf(TEXT("bodies: %d capsules, %d meshes, movers %d"), ActiveCaps.Num(), ActiveMeshes.Num(), Movers.Num());
}
