#include "AI/DinoEcosystem.h"
#include "AI/DinoAILinks.h"
#include "Capture/DinoCapture.h"
#include "Core/DinoContact.h"
#include "DinoHunterModule.h"
#include "Core/DinoRandom.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "HAL/IConsoleManager.h"
#if __has_include("Misc/PackageName.h")
#include "Misc/PackageName.h"
#endif

static bool HasAnimalMesh(EDinoSpecies Species)
{
#if __has_include("Misc/PackageName.h")
	const TCHAR* Name = DinoAI::SpeciesName(Species);
	return FPackageName::DoesPackageExist(FString::Printf(TEXT("/Game/Dinos/%s/SK_%s"), Name, Name));
#else
	return true; // Standalone AI harness
#endif
}

static TAutoConsoleVariable<int32> CVarAILog(TEXT("dino.AI.Log"), 0, TEXT("1 = decisions of the animals go to the log"));
static TAutoConsoleVariable<int32> CVarAIFreeze(TEXT("dino.AI.Freeze"), 0, TEXT("1 = the minds stand still"));
extern TAutoConsoleVariable<int32> CVarAIDebug;

UDinoEcosystem* UDinoEcosystem::Get(const UObject* Ctx)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoEcosystem>() : nullptr;
}

void UDinoEcosystem::Log(const FDinoMind& M, const TCHAR* Type, const FString& Text)
{
	if (bLog) LogLines.Add({ Now, M.Index, Type, Text, M.Pos(), M.Suspicion });
	if (M.Body && M.Body->Actor()) DinoAILinks::Tell(M, Type, Text, Man.bThere ? float(FVector2D::Distance(M.Pos(), FVector2D(Man.Feet))) * 0.01f : 1e6f);
	if (CVarAILog.GetValueOnGameThread()) UE_LOG(LogDino, Log, TEXT("[AI %7.1f] %s %d %s: %s"), Now, DinoAI::SpeciesName(M.Who.Species), M.Who.Id, Type, *Text);
}

// ================================================================================================ the world as the animals feel it
void UDinoEcosystem::BuildMap()
{
	if (Map.Z.Num() && Nav.IsReady()) return;
	const double T0 = FPlatformTime::Seconds();
	if (!FillFromWorld()) Map.FillSynthetic(1);
	const double T1 = FPlatformTime::Seconds(); Nav.Build(Map);
	Eaten.Init(0.f, FDinoAIMap::CN * FDinoAIMap::CN);
	UE_LOG(LogDino, Log, TEXT("AI map: %s, %.2f s, ways %.2f s"), Map.bSynthetic ? TEXT("synthetic stand-in") : TEXT("world map"), T1 - T0, FPlatformTime::Seconds() - T1);
}

void UDinoEcosystem::ReadSky()
{
	if (SkyProvider) SkyProvider(Sky); else ReadNature(Sky);
	WindMean = FMath::Lerp(WindMean, Sky.Wind, 0.02);
}

void UDinoEcosystem::ReadMan(float Dt)
{
	if (ManProvider) ManProvider(Man); else if (!ReadHunter(Man)) Man.bThere = false;
	bBeforeClip = FDinoCapture::IsCapturing() && FDinoCapture::Frame() < 0;
	if (!Man.bThere || !Man.bAlive) return;
	const FVector2D P(Man.Feet);
	if (ManTrail.Num() == 0 || FVector2D::Distance(ManTrail.Last().P, P) > 200.0) ManTrail.Add({ P, Now });
	if (ManTrail.Num() > 3500) { ManTrail.RemoveAt(0, 1000); for (auto& M : Minds) M->TrailIx = M->TrailIx >= 1000 ? M->TrailIx - 1000 : FMath::Min(M->TrailIx, -1); }
}

float UDinoEcosystem::Masking(const FVector& Ear) const
{
	float M = Stim ? Stim->MaskingAt(Ear) : 26.f;
	if (Stim && !Stim->MaskingProvider)
	{
		M += 14.f * Sky.Rain; const int32 C = FDinoAIMap::CellAt(FVector2D(Ear)); if (Map.Shore[C] < 250 && Map.ZoneAt(FVector2D(Ear)) != EDinoZone::OldForest && Map.Places[FDinoAIMap::PlaceAt(FVector2D(Ear))].Zone[int32(EDinoZone::Gravel)] > 0.05f) M += 6.f * (1.f - Map.Shore[C] / 250.f);
	}
	return M;
}

void UDinoEcosystem::Noise(FDinoMind* M, EDinoNoise T, const FVector& P, float Db)
{
	if (!Stim) return;
	NoiseBy = M ? M->Index : -1; Stim->EmitNoise(T, P, Db, M ? static_cast<AActor*>(M->Body->Actor()) : nullptr); NoiseBy = -1;
}
void UDinoEcosystem::Voice(FDinoMind& M, FName Name, float Db, bool bAlarm)
{
	Log(M, TEXT("voice"), Name.ToString());
	if (ADinosaur* A = M.Body->Actor()) { NoiseBy = M.Index; DinoAILinks::Voice(A, Name, Db, bAlarm); NoiseBy = -1; }
	else Noise(&M, bAlarm ? EDinoNoise::AlarmCall : EDinoNoise::Voice, M.Body->Eye(), Db);
}

void UDinoEcosystem::OnNoise(const FDinoNoiseEvent& E)
{
	int32 Src = NoiseBy; if (Src < 0 && E.Source.IsValid()) if (const int32* F = ByActor.Find(E.Source)) Src = *F;
	for (const TUniquePtr<FDinoMind>& M : Minds)
	{
		if (!M->bAlive || M->Index == Src) continue;
		const float D = FMath::Max(1.f, float(FVector::Dist(E.Location, M->Body->Pos)) * 0.01f); if (E.Loudness - 20.f * FMath::LogX(10.f, D) < M->P->HearThreshold) continue;
		M->Now = Now; M->Hear(E, Stim->LevelAt(E, M->Body->Eye()), Src);
	}
}

/** Long distance smell: a plume along the mean wind of the last minute. > 1 = noticed. */
float UDinoEcosystem::Plume(const FVector2D& Src, const FVector2D& Nose, float ReachM, double Age) const
{
	const FVector2D V = (Nose - Src) * 0.01; const double D = V.Size(); if (D < 35) return 2.f * ReachM / 100.f;
	const float Near = float(FMath::Min(1.0, Age / 60.0)) * 0.075f * ReachM / float(D);      // eddies carry a little of it to every side
	const double W = WindMean.Size(); const FVector2D U = WindMean.GetSafeNormal(); const double Al = FVector2D::DotProduct(V, U), Cr = V.X * U.Y - V.Y * U.X;
	if (Al < 0 || Al > Age * W * 0.7) return Near;
	const double Sg = 14 + 0.17 * Al; return FMath::Max(Near, float(FMath::Pow(ReachM * FMath::Clamp(W / 1.4, 0.35, 1.0) * (1 - 0.5 * Sky.Rain) / D, 1.2) * FMath::Exp(-Cr * Cr / (2 * Sg * Sg))));
}
float UDinoEcosystem::CarcassSmell(const FVector2D& Nose, int32& Which, float Keen) const
{
	float Best = 0; const FDinoAICommon& C = DinoAI::Common();
	for (int32 i = 0; i < Carcasses.Num(); ++i)
	{
		const FDinoCarcassInfo& K = Carcasses[i]; if (K.Kg < 5) continue;
		const float H = float(Sky.GameHours - K.SinceHours), Fresh = FMath::Clamp(0.45f + H, 0.f, 1.f) * FMath::Clamp(1.4f - H / C.CarcassHours, 0.f, 1.f), Big = FMath::Clamp(FMath::Pow(K.Kg0 / 2500.f, 0.35f), 0.35f, 1.4f);
		const float S = Plume(K.P, Nose, C.SmellFarM * Fresh * Big * Keen, Now - K.Since); if (S > Best) { Best = S; Which = i; }
	}
	return Best;
}
float UDinoEcosystem::PreySmell(const FVector2D& Nose, int32& Which) const
{
	float Best = 0; Which = -1;
	for (const FDinoGroup& G : Groups)
	{
		if (G.Members.Num() == 0 || G.Alive == 0) continue;
		const FDinoMind& F = *Minds[G.Members[0]]; if (F.IsPredator()) continue;
		const float S = Plume(G.Centre, Nose, 520.f * FMath::Clamp(FMath::Pow(G.Alive * F.P->Mass / 9000.f, 0.3f), 0.5f, 1.5f), 1e6); if (S <= Best) continue;
		Best = S; float Bd = 1e18f; for (int32 I : G.Members) if (Minds[I]->bAlive) { const float D = float(FVector2D::DistSquared(Minds[I]->Pos(), Nose)) * (Minds[I]->bCalf ? 0.6f : 1.f); if (D < Bd) { Bd = D; Which = I; } }
	}
	return Best;
}
int32 UDinoEcosystem::TrailAt(const FVector2D& P, float RadiusM, float MaxAge) const
{
	const double R2 = FMath::Square(RadiusM * 100.0);
	for (int32 i = ManTrail.Num() - 1; i >= 0; --i) { if (Now - ManTrail[i].Time > MaxAge) return -1; if (FVector2D::DistSquared(ManTrail[i].P, P) < R2) return i; }
	return -1;
}
bool UDinoEcosystem::ManCanSee(const FVector2D& P, float HeightM) const
{
	if (!Man.bThere) return false;
	const FVector T(P, Map.HeightAt(P) + HeightM * 100.0); const double D = FVector::Dist(T, Man.Eye) * 0.01; if (D > 1100 || D > Sky.Visibility) return false;
	return Map.Sight(Man.Eye, T) > 0.02f;
}

float UDinoEcosystem::FoodAt(const FDinoMindParams& P, const FVector2D& Q) const
{
	const int32 C = FDinoAIMap::CellAt(Q); const float* F = P.Food.Find(FDinoAIMap::ZoneName(EDinoZone(Map.Zone[C]))); if (!F) return 0.f;
	const EDinoZone Z = EDinoZone(Map.Zone[C]); const float Snowed = Z == EDinoZone::Meadow || Z == EDinoZone::Marsh ? 1.f - 0.55f * Sky.Snow : 1.f - 0.2f * Sky.Snow;
	return *F * (1.f - Eaten[FDinoAIMap::PlaceAt(Q)]) * Snowed;
}

/** 1 inside a named place, falling off round it. */
static float AiInPlace(const FDinoAIMap& Map, const FString& Name, const FVector2D& Q)
{
	if (const FDinoAnchor* A = FDinoAIMap::Anchor(Name)) { const float D = float(FVector2D::Distance(Q * 0.01, FVector2D(A->X, A->Y))); return FMath::Clamp(1.4f - D / A->R, 0.f, 1.f); }
	const FDinoAIMap::FPlace& P = Map.Places[FDinoAIMap::PlaceAt(Q)]; for (int32 i = 0; i < int32(EDinoZone::Num); ++i) if (Name.Equals(FDinoAIMap::ZoneName(EDinoZone(i)), ESearchCase::IgnoreCase)) return FMath::Min(1.f, P.Zone[i] * 2.f);
	return 0.f;
}
float UDinoEcosystem::HabitPull(const FDinoMindParams& P, const FVector2D& Q, float Hour, FString* Out) const
{
	float Best = 0; for (const FDinoHaunt& H : P.Haunts) { const float W = H.Weight * DinoAI::HourWindow(Hour, H.From, H.To, 0.8f); const float In = AiInPlace(Map, H.Place, Q); if (In > 0.45f && W > 0.4f) return 0.f; if (W * (1 - In) > Best) { Best = W * (1 - In); if (Out) *Out = H.Place; } }
	return Best;
}

bool UDinoEcosystem::FindPlace(const FDinoMind& M, EDinoNeed Need, FVector2D& Out, float& Score, FRandomStream& R) const
{
	const FDinoMindParams& P = *M.P; const FDinoGroup& G = Groups[M.Group]; const int32 Sp = int32(M.Who.Species), CN = FDinoAIMap::CN; const FVector2D Me = M.Pos(); const uint16 Reg = Nav.Region(Sp, Me);
	FString Haunt; if (Need == EDinoNeed::Habit) { HabitPull(P, Me, Sky.Hour + 0.5f, &Haunt); if (Haunt.IsEmpty()) return false; }
	FString For; for (const FDinoHaunt& H : P.Haunts) if (H.Place == Haunt) For = H.For;
	const FVector2D Mid = G.Home; const float Reach = G.HomeR * (Need == EDinoNeed::Habit ? 2.2f : 1.25f); const int32 Rc = FMath::CeilToInt32(Reach / 24.f), X0 = FDinoAIMap::PlaceAt(Mid) / CN, Y0 = FDinoAIMap::PlaceAt(Mid) % CN;
	Score = 0; int32 Best = -1;
	for (int32 X = FMath::Max(0, X0 - Rc); X <= FMath::Min(CN - 1, X0 + Rc); ++X) for (int32 Y = FMath::Max(0, Y0 - Rc); Y <= FMath::Min(CN - 1, Y0 + Rc); ++Y)
	{
		const int32 C = X * CN + Y; const FDinoAIMap::FPlace& Pl = Map.Places[C]; if (Pl.Open < 0 || Pl.Slope > P.MaxSlope * 0.75f) continue; const FVector2D Q = FDinoAIMap::PlaceCentre(C);
		float S = 0; int32 Cell = Pl.Open; float Food = 0; for (const auto& F : P.Food) for (int32 z = 0; z < int32(EDinoZone::Num); ++z) if (Pl.Zone[z] > 0 && F.Key == FDinoAIMap::ZoneName(EDinoZone(z))) Food += F.Value * Pl.Zone[z]; Food *= (1.f - Eaten[C]) * (1.f - 0.4f * Sky.Snow * Pl.Zone[int32(EDinoZone::Meadow)]);
		const float Shelter = (P.CoverLove >= 0 ? FMath::Lerp(0.5f, FMath::Min(1.f, Pl.Trees * 1.6f), P.CoverLove) : FMath::Lerp(0.5f, 1.f - FMath::Min(1.f, Pl.Trees * 1.6f), -P.CoverLove)) * (1.f - Pl.Slope / 45.f);
		switch (Need)
		{
		case EDinoNeed::Food: S = Food; break;
		case EDinoNeed::Water: if (Pl.Drink < 0) continue; S = 0.8f + 0.2f * (1.f - Pl.Trees); Cell = Pl.Drink; break;
		case EDinoNeed::Rest: case EDinoNeed::Sleep: S = Shelter * (1.f + 0.4f * FMath::Clamp((Pl.ShoreM - 15.f) / 40.f, 0.f, 1.f)); break;
		case EDinoNeed::Bath: if (Pl.Mud < 0) continue; S = 0.8f; Cell = Pl.Mud; break;
		case EDinoNeed::Habit: S = AiInPlace(Map, Haunt, Q); if (S <= 0.05f) continue; if (For == TEXT("Drink")) { if (Pl.Drink < 0) continue; Cell = Pl.Drink; } else if (For == TEXT("Rest")) S *= 0.3f + Shelter; else S *= 0.25f + FMath::Min(1.f, Food); break;
		default: S = 0.5f; break;
		}
		const float D = float(FVector2D::Distance(Q, Me)) * 0.01f, Dh = float(FVector2D::Distance(Q, Mid)) * 0.01f;
		S *= FMath::Exp(-D / (0.75f * G.HomeR)) * FMath::Clamp(1.5f - Dh / Reach, 0.05f, 1.f) * (1.f - G.Fear(Q, Now)); if (Need == EDinoNeed::Food) S *= FMath::Lerp(FMath::Clamp(D / 35.f, 0.3f, 1.f), FMath::Clamp(D / 170.f, 0.05f, 1.f), M.Bored());
		if (Sky.Snow > 0.3f) S *= FMath::Exp(-FMath::Max(0.f, Pl.Z * 0.01f - 15.f) / 60.f * Sky.Snow);                      // snow drives them down
		if (Sky.Rain > 0.5f && (Need == EDinoNeed::Rest || Need == EDinoNeed::Sleep)) S *= 0.5f + Pl.Trees;
		for (const FDinoGroup& O : Groups) if (O.Id != G.Id && O.Alive > 0 && FVector2D::DistSquared(O.Anchor, Q) < FMath::Square(4500.0)) S *= O.Species == G.Species ? 0.45f : 0.75f;   // others are there already
		if (P.Hunts <= 0) { const FDinoBelief* T = M.Believes(EDinoWhat::Predator, 0.3f); if (T && FVector2D::DistSquared(T->Where, Q) < FMath::Square(15000.0)) S *= 0.15f; }
		S *= 0.7f + 0.6f * R.FRand(); if (S > Score && (Nav.Region(Sp, FDinoAIMap::Centre(Cell)) == Reg || Nav.CostAt(Sp, FDinoAIMap::Centre(Cell)) == 0)) { Score = S; Best = Cell; }
	}
	if (Best < 0) return false;
	Out = FDinoAIMap::Centre(Best); return Nav.Snap(Sp, Out, 8, Reg);
}

// ================================================================================================ who lives here
int32 UDinoEcosystem::AddMind(EDinoSpecies S, int32 Group, const FVector2D& At, bool bCalf, FRandomStream& R)
{
	const FDinoIndividual Who = DinoAILinks::MakeIndividual(S, NextId++, bCalf, R); const FDinoMindParams& P = DinoAI::Params(S);
	const int32 I = Minds.Add(MakeUnique<FDinoMind>(*this, Who, Minds.Num())); FDinoMind& M = *Minds[I]; M.Group = Group; M.bCalf = bCalf;
	const FVector Loc(At, Map.HeightAt(At)); const float Yaw = R.FRandRange(-180.f, 180.f);
	if (!bPoints)
	{
		FActorSpawnParameters Sp; Sp.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn; Sp.bDeferConstruction = false;
		if (ADinosaur* A = GetWorld()->SpawnActor<ADinosaur>(ADinosaur::StaticClass(), Loc, FRotator(0, Yaw, 0), Sp))
		{
			A->Setup(Who); M.Body = DinoAILinks::ActorBody(A, P);
			if (M.Body)
			{
				ShowSolid(A); ByActor.Add(A, I); const TWeakObjectPtr<UDinoEcosystem> Me(this);
				A->OnShot.AddLambda([Me, I](ADinosaur* D, const FDinoShotRecord& Rec) { if (Me.IsValid() && Rec.bHit) { Me->Minds[I]->OnHurt(FVector2D(Rec.MuzzleWorld), DinoContact::Superficial(Rec) ? 0.f : FMath::Clamp(0.3f + D->BloodLoss(), 0.3f, 1.f), -2); } });
				A->OnDeath.AddLambda([Me, I](ADinosaur* D) { if (Me.IsValid()) Me->Died(*Me->Minds[I], D->Shots().Num() > 0); });
				DinoAILinks::BindHit(A, [Me, I](AActor* V, float Sev) { if (!Me.IsValid()) return; FDinoMind& X = *Me->Minds[I]; X.bHitDone = true; Me->Log(X, TEXT("outcome"), TEXT("hits")); if (const int32* J = Me->ByActor.Find(V)) Me->Minds[*J]->OnHurt(X.Pos(), Sev, I); });
			}
			else A->Destroy();
		}
	}
	if (!M.Body)
	{
		TUniquePtr<FDinoPointBody> B = MakeUnique<FDinoPointBody>(); B->P = &P; B->Map = &Map; B->Species = int32(S); B->Scale = Who.Size; B->Pos = Loc; B->Yaw = Yaw; const FDinoNav* N = &Nav; const int32 Si = int32(S); B->Passable = [N, Si](const FVector2D& Q) { return N->Passable(Si, Q); };
		M.Body = MoveTemp(B);
	}
	if (Stim && M.Body->Actor() && P.Hunts <= 0) { Stim->UnregisterScent(M.Body->Actor()); if (P.Sneak > 0) Stim->RegisterScent(M.Body->Actor(), TEXT("SmallPredator"), 1.f); }   // herds are smelled by PreySmell, hundreds of puffs saved
	if (P.Hunts > 0 && Stim)
	{
		AActor* A = M.Body->Actor();
		if (!A) { A = GetWorld()->SpawnActor<AActor>(); USceneComponent* Rt = NewObject<USceneComponent>(A); A->SetRootComponent(Rt); Rt->RegisterComponent(); A->SetActorLocation(Loc); ProxyOf.Add(I, Proxies.Add(A)); ByActor.Add(A, I); }
		Stim->RegisterScent(A, TEXT("Predator"), 3.f);
	}
	Groups[Group].Members.Add(I); StepPhase.Add(R.FRand()); return I;
}

int32 UDinoEcosystem::AddGroup(EDinoSpecies S, int32 Count, const FVector2D& At, const FString& HomeName, FRandomStream& R)
{
	const FDinoMindParams& P = DinoAI::Params(S); const int32 Gi = Groups.AddDefaulted(); { FDinoGroup& G = Groups[Gi]; G.Id = Gi; G.Species = S; G.HomeR = P.HomeRadius; G.Home = At; if (const FDinoAnchor* A = FDinoAIMap::Anchor(HomeName)) G.Home = FVector2D(A->X, A->Y) * 100.0 + FVector2D(R.FRandRange(-1, 1), R.FRandRange(-1, 1)) * 9000.0; G.Anchor = At; G.NextPlan = Now + R.FRandRange(5, 70); G.ArrivedAt = Now - R.FRandRange(0, 600); }
	int32 Calves = 0; if (Count >= 3) for (int32 i = 0; i < Count - 1; ++i) Calves += R.FRand() < P.Calves; Calves = FMath::Min(Calves, Count / 2);
	for (int32 i = 0; i < Count; ++i) AddMind(S, Gi, At, i >= Count - Calves, R);
	FDinoGroup& G = Groups[Gi]; G.AnchorR = 14.f + P.Spacing * FMath::Sqrt(float(Count)) * 1.1f;
	if (Calves > 0)
	{
		TArray<int32> Keepers;
		int32 Best = -1;
		for (int32 J : G.Members)
		{
			const auto& M = *Minds[J];
			if (M.bCalf) continue;
			const int32 Rank = (M.Who.Age >= .8f ? 2 : 0) + (M.Who.bMale ? 0 : 1);
			if (Rank > Best) { Keepers.Reset(); Best = Rank; }
			if (Rank == Best) Keepers.Add(J);
		}
		for (int32 J : G.Members) if (Minds[J]->bCalf)
			Minds[J]->Mother = Keepers.Num() ? Keepers[R.RandHelper(Keepers.Num())] : -1;
	}
	return Gi;
}

void UDinoEcosystem::PutMembers(FDinoGroup& G, const FVector2D& At, FRandomStream& R, bool bAtCentre, bool bInView)
{
	const FDinoMindParams& P = DinoAI::Params(G.Species); const int32 Sp = int32(G.Species); TArray<FVector2D> Used; const uint16 Reg = Nav.Region(Sp, At); G.Anchor = G.Centre = At; G.Plan = FDinoGroup::FPlan();
	for (int32 I : G.Members)
	{
		FDinoMind& M = *Minds[I]; if (!M.bAlive) continue; FVector2D Best = At; float Bs = -1e9f;
		for (int32 k = 0; k < 40 && (!bAtCentre || Used.Num()); ++k)
		{
			FVector2D Q = (M.bCalf && Minds.IsValidIndex(M.Mother) && Used.Num() ? Minds[M.Mother]->Pos() + FVector2D(R.FRandRange(-6, 6), R.FRandRange(-6, 6)) * 100.0 : At + FVector2D(R.FRandRange(-1, 1), R.FRandRange(-1, 1)) * 100.0 * G.AnchorR * (0.4 + k * 0.03)); if (Nav.Region(Sp, Q) != Reg || Map.DepthAt(Q) > 25) continue;
			float S = 0; for (const FVector2D& U : Used) S -= FMath::Clamp(1.f - float(FVector2D::Distance(U, Q)) * 0.01f / (P.Length * 0.9f + 1.f), 0.f, 1.f); TArray<FDinoAITrunk> T; Map.Trunks(Q, P.Width * 60.0, T); S -= T.Num() * 0.6f; S -= 0.1f * FMath::Max(0.f, float(FVector2D::Distance(At, Q)) * 0.01f / G.AnchorR - 1.f);
			if (bInView && Map.CoverProvider) S -= 1.1f * FMath::Min(1.f, Map.CoverProvider(Man.Eye, FVector(Q, Map.HeightAt(Q) + P.Height * 65.0)) / 1.3f);   // a scene asked for on the command line begins with animals that can be seen
			if (S > Bs) { Bs = S; Best = Q; if (S > (bInView ? -0.25f : -0.02f)) break; }
		}
		Used.Add(Best); M.Body->Pos = FVector(Best, Map.HeightAt(Best)); M.Body->Vel = FVector2D::ZeroVector; M.Body->Yaw = R.FRandRange(-180, 180);
		if (AActor* A = M.Body->Actor()) DinoAILinks::Place(A, M.Body->Pos, M.Body->Yaw);
	}
}

/** Where such a group would be at this hour, away from the hunter and out of his sight. */
bool UDinoEcosystem::PlaceGroup(FDinoGroup& G, EDinoNeed Need, float Clear, FRandomStream& R)
{
	if (G.Members.Num() == 0) return false;
	const FDinoMind& M = *Minds[G.Members[0]]; const FDinoMindParams& P = *M.P; const int32 Sp = int32(G.Species); FVector2D H = G.Home; Nav.Snap(Sp, H, 60, Nav.MainRegion(Sp)); M.Body->Pos = FVector(H, 0); FVector2D Fallback = H; bool bFallback = false;
	for (int32 k = 0; k < 24; ++k)
	{
		FVector2D Q; float S; const EDinoNeed N = k < 8 ? Need : k < 14 ? EDinoNeed::Food : k < 19 ? EDinoNeed::Rest : EDinoNeed::Water;
		if (k > 3) { M.Body->Pos = FVector(H + FVector2D(R.FRandRange(-1, 1), R.FRandRange(-1, 1)) * G.HomeR * 60.0, 0); FVector2D T(M.Body->Pos); if (!Nav.Snap(Sp, T, 20, Nav.MainRegion(Sp))) T = H; M.Body->Pos = FVector(T, 0); }
		if (!FindPlace(M, N, Q, S, R)) continue; const float D = Man.bThere ? float(FVector2D::Distance(Q, FVector2D(Man.Feet))) * 0.01f : 1e9f; if (D < Clear) continue; Fallback = Q; bFallback = true;
		bool bTaken = false; for (const FDinoGroup& O : Groups) if (O.Id != G.Id && O.Members.Num() && FVector2D::Distance(O.Anchor, Q) < 6000 && O.Id < G.Id) bTaken = true; if (bTaken) continue;
		if (ManCanSee(Q, P.Height)) continue;
		PutMembers(G, Q, R); return true;
	}
	if (bFallback) { PutMembers(G, Fallback, R); return true; }
	PutMembers(G, H, R); return false;
}

bool UDinoEcosystem::PlaceStaged(FDinoGroup& G, const FDinoStart& S, FRandomStream& R)
{
	const int32 Sp = int32(G.Species); const FVector2D C = Man.bThere ? FVector2D(Man.Feet) : FVector2D::ZeroVector; const float B0 = S.Bearing > -900 ? S.Bearing : float(FMath::RadiansToDegrees(FMath::Atan2(Man.Look.Y, Man.Look.X))); float Bs = -1e9f; FVector2D Best = C;
	const bool bLook = !bPoints && Man.bThere && Map.CoverProvider != nullptr && S.Distance <= 100.f;   // further away they may well be hidden at first: the seeds of Docs/EVENTS.md rely on it
	const int32 Tries = bLook ? 280 : 160, Tries1 = bLook ? 110 : 60, Tries2 = bLook ? 200 : 110; const float Narrow = bLook ? 24.f : 22.f, Span = bLook ? .12f : .08f;
	for (int32 k = 0; k < Tries; ++k)
	{
		const float Sprd = k < Tries1 ? Narrow : k < Tries2 ? 60.f : 180.f, A = R.FRandRange(-Sprd, Sprd), D = S.Distance * R.FRandRange(1.f - Span, 1.f + Span); FVector2D Q = C + FVector2D(1, 0).GetRotated(B0 + A) * D * 100.0; if (!Nav.Snap(Sp, Q, 3, Nav.MainRegion(Sp))) continue;
		const auto& Species = DinoAI::Params(G.Species);
		const FVector Chest(Q, Map.HeightAt(Q) + Species.Height * 70.0);
		const float Vis = Man.bThere ? Map.Sight(Man.Eye, Chest) : 1.f;
		float V = 1.2f * FMath::Min(1.f, Vis * 2.f) - FMath::Abs(A) / 90.f + 0.3f * FMath::Min(1.f, FoodAt(DinoAI::Params(G.Species), Q)) - (Map.DepthAt(Q) > 30 ? 0.3f : 0.f) + R.FRandRange(0.f, 0.2f);
		if (bLook)
		{   // the real crowns, bushes and trunks between the eye and the animal, not only the average of the zone
			V -= 2.4f * FMath::Min(1.f, Map.CoverProvider(Man.Eye, Chest) / 1.3f) + 0.8f * FMath::Min(1.f, Map.CoverProvider(Man.Eye, FVector(Q, Map.HeightAt(Q) + Species.Height * 95.0)) / 1.3f);
			if (G.Members.Num() > 1 && Map.Screened && Map.Screened(Man.Eye, Chest)) V -= 1.f;
		}
		if (!bPoints && Man.bThere && G.Members.Num() == 1)
		{
			// A lone animal does not need space for herd mates around it.
			// Prefer a sight line wide enough for a shoulder, not a slit
			// between trunks. It is free to move away after the initial pose.
			const FVector Tangent = FVector::CrossProduct(FVector::UpVector, (Chest-Man.Eye).GetSafeNormal2D()) * (Species.Length * 15.0);
			if (Map.Screened)
			{
				if (Map.Screened(Man.Eye, Chest)) V -= 2.0f;
				if (Map.Screened(Man.Eye, Chest+Tangent)) V -= 0.34f;
				if (Map.Screened(Man.Eye, Chest-Tangent)) V -= 0.34f;
			}
			TArray<FDinoAITrunk> Adjacent;
			Map.Trunks(Q, Species.Width * 60.0, Adjacent);
			V -= Adjacent.Num() * 0.70f + 0.045f * FMath::Abs(float(FVector2D::Distance(Q,C)) * .01f - S.Distance);
			V += Vis * .4f;
			if (Map.DepthAt(Q) > 25) V -= 1.f;
		}
		if (Map.DepthAt(Q) > FMath::Min(95.f, Species.MaxWade * 100.f)) V -= 4.f;                 // a clear view over the lake is no reason to begin up to the neck in it
		if (V > Bs) { Bs = V; Best = Q; }
	}
	if (Bs < -1e8f) return false;
	G.Home = FMath::Lerp(G.Home, Best, FVector2D::Distance(G.Home, Best) > G.HomeR * 100.0 ? 1.0 : 0.3); PutMembers(G, Best, R, !bPoints && G.Members.Num() == 1, bLook);
	if (!bPoints && G.Members.Num())
	{
		const auto& A = *Minds[G.Members[0]];
		UE_LOG(LogDino, Display, TEXT("Setup %s, %d, first %.1f m, bearing %.1f, faces %.1f"), DinoAI::SpeciesName(G.Species), G.Members.Num(), .01 * FVector2D::Distance(A.Pos(), C), double(FMath::RadiansToDegrees(FMath::Atan2(A.Pos().Y-C.Y,A.Pos().X-C.X))), double(A.Body->Yaw));
	}
	return true;
}

void UDinoEcosystem::Clear()
{
	if (Stim && NoiseHandle.IsValid()) { Stim->OnNoise.Remove(NoiseHandle); NoiseHandle.Reset(); }
	for (auto& M : Minds) if (M->Body) if (ADinosaur* A = M->Body->Actor()) A->Destroy();
	for (AActor* A : Proxies) if (A) { if (Stim) Stim->UnregisterScent(A); A->Destroy(); }
	Proxies.Reset(); ProxyOf.Reset(); ByActor.Reset(); Minds.Reset(); Groups.Reset(); Carcasses.Reset(); ManTrail.Reset(); LogLines.Reset(); StepPhase.Reset(); NextId = 1; bRunning = false; Now = 0; if (Eaten.Num()) Eaten.Init(0.f, Eaten.Num());
	NextGroups = NextHush = NextArrivals = 0; FMemory::Memzero(StartCount);
}
void UDinoEcosystem::Deinitialize() { Clear(); Super::Deinitialize(); }

void UDinoEcosystem::Begin(const FDinoStart& S)
{
	Clear(); Stim = GetWorld()->GetSubsystem<UDinoStimulusSubsystem>(); BuildMap(); bPoints = S.bPoints; GRand = FDinoRandom::Stream(TEXT("ecosystem")); Now = GetWorld()->GetTimeSeconds();
	LinkForest(); ReadSky(); WindMean = Sky.Wind; ReadMan(0.f);
	if (Stim) NoiseHandle = Stim->OnNoise.AddUObject(this, &UDinoEcosystem::OnNoise);
	FRandomStream& R = GRand; const bool bStaged = S.bStaged && int32(S.Species) < 7 && (bPoints || HasAnimalMesh(S.Species));
	if (bStaged)
	{
		const FDinoMindParams& P = DinoAI::Params(S.Species);
		const int32 Requested = S.Count > 0 ? S.Count : R.RandRange(P.GroupMin, P.GroupMax);
		// A camera setup may choose a herd size. A solitary tyrannosaur
		// is the sole resident on the map in a staged hunt as well.
		const int32 N = S.Species == EDinoSpecies::TRex ? 1 : Requested;
		const int32 G = AddGroup(S.Species, N, FVector2D::ZeroVector, P.Homes.Num() ? P.Homes[0] : FString(), R);
		PlaceStaged(Groups[G], S, R);
	}
	if (!S.bOnlyThese) for (int32 Sp = 0; Sp < 7; ++Sp)
	{
		if (!bPoints && !HasAnimalMesh(EDinoSpecies(Sp))) continue;
		const FDinoMindParams& P = DinoAI::Params(EDinoSpecies(Sp));
		for (int32 g = (bStaged && Sp == int32(S.Species)) ? 1 : 0; g < P.Groups; ++g)
		{
			const int32 Gi = AddGroup(EDinoSpecies(Sp), R.RandRange(P.GroupMin, P.GroupMax), FVector2D::ZeroVector, P.Homes.Num() ? P.Homes[g % P.Homes.Num()] : FString(), R); const bool bNight = DinoAI::HourWindow(Sky.Hour, P.SleepFrom, P.SleepTo) > 0.5f;
			const EDinoNeed N = bNight ? EDinoNeed::Sleep : HabitPull(P, FVector2D(1e7, 1e7), Sky.Hour) > 0.4f ? EDinoNeed::Habit : R.FRand() < 0.65f ? EDinoNeed::Food : R.FRand() < 0.5f ? EDinoNeed::Rest : EDinoNeed::Water; PlaceGroup(Groups[Gi], P.Food.Num() || N != EDinoNeed::Food ? N : EDinoNeed::Rest, DinoAI::Common().StartClear, R);
		}
	}
	for (auto& M : Minds) { M->LastTick = Now; M->Settle(0.f); ++StartCount[int32(M->Who.Species)]; }
	for (FDinoGroup& G : Groups) TickGroup(G, 0.f);
	bRunning = true; NextArrivals = Sky.GameHours + 20; int32 C[7] = {}; FString T; for (auto& M : Minds) ++C[int32(M->Who.Species)]; for (int32 i = 0; i < 7; ++i) T += FString::Printf(TEXT("%s %d  "), DinoAI::SpeciesName(EDinoSpecies(i)), C[i]);
	UE_LOG(LogDino, Log, TEXT("Reserve: %d animals in %d groups, seed %d, hour %.1f: %s"), Minds.Num(), Groups.Num(), FDinoRandom::GetSeed(), Sky.Hour, *T);
}

void UDinoEcosystem::SkipTime(float Hours)
{
	if (!bRunning || Hours < 0.3f) return;
	ReadSky(); for (float& E : Eaten) E = FMath::Max(0.f, E - Hours * 0.01f);
	for (FDinoGroup& G : Groups)
	{
		bool bSeen = false; int32 Al = 0; for (int32 I : G.Members) if (Minds[I]->bAlive) { ++Al; bSeen |= ManCanSee(Minds[I]->Pos(), Minds[I]->P->Height); }
		if (!Al) continue;
		for (FDinoDangerSpot& D : G.Danger) D.Time -= Hours * 3600.0 / FMath::Max(1.f, Sky.TimeScale);
		if (bSeen) { for (int32 I : G.Members) if (Minds[I]->bAlive) { Minds[I]->Hunger = GRand.FRandRange(0.1f, 0.5f); Minds[I]->Thirst = GRand.FRandRange(0.1f, 0.5f); } continue; }
		const FDinoMindParams& P = DinoAI::Params(G.Species); const bool bNight = DinoAI::HourWindow(Sky.Hour, P.SleepFrom, P.SleepTo) > 0.5f; G.Trouble = -1e9; G.FleeAt = -1e9;
		PlaceGroup(G, bNight ? EDinoNeed::Sleep : HabitPull(P, FVector2D(1e7, 1e7), Sky.Hour) > 0.4f ? EDinoNeed::Habit : P.Food.Num() ? EDinoNeed::Food : EDinoNeed::Rest, DinoAI::Common().StartClear, GRand); for (int32 I : G.Members) if (Minds[I]->bAlive) Minds[I]->Settle(Hours);
	}
}

/** Now and then new animals come over the passes, far from the hunter, when a species has become rare. */
void UDinoEcosystem::Arrivals()
{
	if (Sky.GameHours < NextArrivals) return; NextArrivals = Sky.GameHours + 14;
	for (int32 Sp = 0; Sp < 7; ++Sp)
	{
		int32 N = 0; for (auto& M : Minds) N += M->bAlive && int32(M->Who.Species) == Sp; if (StartCount[Sp] == 0 || N * 2 > StartCount[Sp] || Minds.Num() > 110) continue;
		const FDinoMindParams& P = DinoAI::Params(EDinoSpecies(Sp)); const int32 First = Minds.Num(), G = AddGroup(EDinoSpecies(Sp), GRand.RandRange(P.GroupMin, P.GroupMax), FVector2D::ZeroVector, P.Homes.Num() ? P.Homes[GRand.RandHelper(P.Homes.Num())] : FString(), GRand); if (!PlaceGroup(Groups[G], EDinoNeed::Rest, 500.f, GRand)) {} for (int32 I = First; I < Minds.Num(); ++I) { Minds[I]->LastTick = Now; Minds[I]->Settle(0); } return;
	}
}

// ================================================================================================ time goes on
void UDinoEcosystem::TickGroup(FDinoGroup& G, float Dt)
{
	int32 Best = -1, Bn = 0; G.Alive = 0;
	for (int32 I : G.Members) { if (!Minds[I]->bAlive) continue; ++G.Alive; int32 n = 0; for (int32 J : G.Members) if (Minds[J]->bAlive && FVector2D::DistSquared(Minds[I]->Pos(), Minds[J]->Pos()) < FMath::Square(5500.0)) ++n; if (n > Bn) { Bn = n; Best = I; } }
	if (Best < 0) return;
	FVector2D C = FVector2D::ZeroVector; for (int32 J : G.Members) if (Minds[J]->bAlive && FVector2D::DistSquared(Minds[Best]->Pos(), Minds[J]->Pos()) < FMath::Square(5500.0)) C += Minds[J]->Pos();
	G.Centre = C / Bn; G.Spread = 0; for (int32 J : G.Members) if (Minds[J]->bAlive) { const float D = float(FVector2D::Distance(G.Centre, Minds[J]->Pos())) * 0.01f; if (D < 70) G.Spread = FMath::Max(G.Spread, D); }
	if (!G.Plan.bOn) G.Anchor = FMath::Lerp(G.Anchor, G.Centre, FVector2D::Distance(G.Anchor, G.Centre) > 8000 ? 0.3 : FMath::Min(1.0, Dt * 0.006));
	const float Hours = DinoAI::Common().ShotMemoryHours; const float H = Dt * Sky.TimeScale / 3600.f; for (int32 i = G.Danger.Num() - 1; i >= 0; --i) { G.Danger[i].W *= FMath::Exp(-H / (Hours * 0.5f)); if (G.Danger[i].W < 0.12f) G.Danger.RemoveAt(i); }
	if (G.Plan.bOn && (Now - G.Plan.Since > 1500 || !Minds[G.Plan.Leader]->bAlive || Minds[G.Plan.Leader]->Task != EDinoTask::Lead)) { G.Plan.bOn = false; G.Plan.Path.Reset(); G.NextPlan = FMath::Max(G.NextPlan, Now + 20); }
}

void UDinoEcosystem::Died(FDinoMind& M, bool bByMan)
{
	if (!M.bAlive) return;
	M.OnDead(); FDinoCarcassInfo C; C.Mind = M.Index; C.Species = M.Who.Species; C.P = M.Pos(); C.Kg = C.Kg0 = M.Who.MassKg * 0.55f; C.Since = Now; C.SinceHours = Sky.GameHours; C.bByMan = bByMan; Carcasses.Add(C); Noise(&M, EDinoNoise::BodyFall, M.Body->Pos, 72.f + 8.f * FMath::LogX(10.f, FMath::Max(10.f, M.Who.MassKg) / 100.f));
	for (int32 I : Groups[M.Group].Members) if (Minds[I]->bAlive && FVector2D::Distance(Minds[I]->Pos(), M.Pos()) < 9000) { Minds[I]->Remember(M.Pos(), 2.5f, DinoAI::Common().DangerRadius * 0.7f, 3); break; }
}

void UDinoEcosystem::Strike(FDinoMind& By, int32 Victim, float Sev)
{
	By.bHitDone = true;
	if (Victim == -2) { Log(By, TEXT("outcome"), FString::Printf(TEXT("hits the man, severity %.2f"), Sev)); OnManHit.Broadcast(By.Body->Actor(), FVector(By.Body->Vel.X, By.Body->Vel.Y, 0) * By.Who.MassKg * 100.0, Sev); return; }
	FDinoMind& V = *Minds[Victim]; Log(By, TEXT("outcome"), FString::Printf(TEXT("strikes %s %d, severity %.2f"), DinoAI::SpeciesName(V.Who.Species), V.Who.Id, Sev));
	FDinoPointBody* B = V.Body->Actor() ? nullptr : static_cast<FDinoPointBody*>(V.Body.Get()); if (!B) return;
	V.OnHurt(By.Pos(), Sev, By.Index); if (Sev > 0.85f) Died(V, false); else { B->Blood += Sev * 0.25f; B->Bleed = FMath::Max(B->Bleed, Sev * 0.0035f); B->Factor = FMath::Min(B->Factor, 1.f - 0.4f * Sev); }
	if (V.P->Defend > 0.4f && V.Adult() && V.bAlive && GRand.FRand() < 0.55f) By.OnHurt(V.Pos(), 0.35f, V.Index);
}

/** Blows. With real bodies the animation decides what touches what, here only the weapon is armed; points are tested by distance. */
void UDinoEcosystem::Contacts(float Dt)
{
	for (auto& Mp : Minds)
	{
		FDinoMind& M = *Mp; if (!M.bAlive) continue; const bool bRush = M.Task == EDinoTask::Rush && M.Phase > 0, bCharge = M.Task == EDinoTask::Charge && M.Phase > 0, bTail = M.Task == EDinoTask::Guard && M.Body->Playing() == EDinoAct::TailSwing;
		ADinosaur* A = M.Body->Actor();
		if (A) { if (bRush || bCharge || bTail) { AActor* Vi = nullptr; if (bRush && M.Prey >= 0) Vi = Minds[M.Prey]->Body->Actor(); else Vi = Man.Actor.Get(); DinoAILinks::Attack(A, bRush ? TEXT("bite") : bCharge ? TEXT("horn") : TEXT("club"), Vi); } else DinoAILinks::EndAttack(A); continue; }
		if (M.bHitDone || !(bRush || bCharge || bTail)) continue;
		const FVector2D F = M.Forward(), Front = M.Pos() + F * M.P->Length * (bTail ? -48.0 : 44.0) * M.Who.Size; const float Reach = bTail ? 2.6f : 1.0f + M.P->Width * 0.45f;
		if (Man.bThere && Man.bAlive && (!bRush || M.Prey == -2) && FVector2D::Distance(Front, FVector2D(Man.Feet)) < Reach * 100.0) { Strike(M, -2, bTail ? GRand.FRandRange(0.5f, 1.f) : GRand.FRandRange(0.6f, 1.3f)); continue; }
		if (bTail) for (const auto& Vp : Minds) if (Vp->bAlive && Vp->IsPredator() && FVector2D::Distance(Front, Vp->Pos()) < (Reach + Vp->P->Length * 0.35f) * 100.0) { Strike(M, Vp->Index, GRand.FRandRange(0.35f, 0.8f)); break; }
		if (bRush && M.Prey >= 0) { FDinoMind& V = *Minds[M.Prey]; if (V.bAlive && FVector2D::Distance(Front, V.Pos()) < (Reach + V.P->Length * 0.22f) * 100.0) { if (M.P->Hunts > 0) Strike(M, M.Prey, GRand.FRandRange(0.3f, 1.05f) * FMath::Clamp(3300.f / V.Who.MassKg, 0.3f, 1.5f)); else M.bHitDone = true; } }
	}
}

void UDinoEcosystem::Tick(float Dt)
{
	Super::Tick(Dt); if (!bRunning || Dt <= 0.f || CVarAIFreeze.GetValueOnGameThread()) return;
	const double T0 = FPlatformTime::Seconds(); Now = GetWorld()->GetTimeSeconds(); ReadSky(); ReadMan(Dt); const FDinoAICommon& C = DinoAI::Common();
	if (Now >= NextGroups) { for (FDinoGroup& G : Groups) TickGroup(G, 1.f); NextGroups = Now + 1.0; for (float& E : Eaten) E = FMath::Max(0.f, E - Sky.TimeScale / 3600.f * 0.008f); Arrivals(); }
	FVector2D Eye(Man.Feet); bool bEye = Man.bThere; if (!bEye) if (const APlayerController* Pc = GetWorld()->GetFirstPlayerController()) { FVector L; FRotator Rt; Pc->GetPlayerViewPoint(L, Rt); Eye = FVector2D(L); bEye = true; }
	for (int32 i = 0; i < Minds.Num(); ++i)
	{
		FDinoMind& M = *Minds[i]; if (!M.bAlive) { if (M.Body->Actor()) continue; continue; }
		const float D = bEye ? float(FVector2D::Distance(M.Pos(), Eye)) * 0.01f : 1e9f; const bool bBusy = M.Task == EDinoTask::Rush || M.Task == EDinoTask::Charge || M.Task == EDinoTask::Flee || M.Task == EDinoTask::Stalk;
		M.Lod = D < C.NearM ? 0 : (D < C.MidM || bBusy) ? 1 : 2; const float Every = M.Lod == 0 ? 0.f : M.Lod == 1 ? 0.1f : 0.4f;
		if (Now >= M.NextTick) { const float Ds = FMath::Clamp(float(Now - M.LastTick), 0.001f, 1.f); M.LastTick = Now; M.NextTick = Now + Every * (0.9 + 0.2 * ((M.Index * 37) % 11) / 11.0); M.Tick(Ds); ++Ticks; }
		M.Body->Drive(M.Wish, Dt);
		if (!M.Body->Actor())
		{
			// steps of points; real bodies make their own
			const float V = M.Body->SpeedMs(); if (V > 0.25f)
			{
				float& Ph = StepPhase[i]; Ph += V * Dt / (0.6f + M.P->Length * 0.22f * FMath::Clamp(V / M.P->Walk, 0.7f, 2.f));
				if (Ph >= 1.f) { Ph = FMath::Frac(Ph); const EDinoZone Z = Map.ZoneAt(M.Pos()); Noise(&M, Map.DepthAt(M.Pos()) > 15 ? EDinoNoise::Splash : EDinoNoise::Step, M.Body->Pos, M.P->StepDb + 10.f * FMath::LogX(10.f, FMath::Max(0.05f, M.Who.Size)) * 3.f + 9.f * FMath::Log2(FMath::Max(0.5f, V / M.P->Walk)) * 0.7f - 20.f * M.Wish.Crouch + (Z == EDinoZone::Gravel ? 5.f : Z == EDinoZone::OldForest ? -3.f : 0.f)); }
			}
			if (static_cast<FDinoPointBody*>(M.Body.Get())->Blood >= 0.98f) Died(M, true);
		}
		if (const int32* Px = ProxyOf.Find(i)) if (Proxies[*Px]) Proxies[*Px]->SetActorLocation(M.Body->Pos);
	}
	Contacts(Dt);
	if (Now >= NextHush) { NextHush = Now + 3.0; for (auto& M : Minds) if (M->bAlive && M->P->Hunts > 0 && !M->Lying()) DinoAILinks::Hush(this, M->Body->Pos, 11000.f, M->Task >= EDinoTask::Track ? 1.f : 0.7f, 7.f); }
	const double Ms = (FPlatformTime::Seconds() - T0) * 1000.0; MindMs += Ms; WorstMs = FMath::Max(WorstMs, Ms);
	if (CVarAIDebug.GetValueOnGameThread()) DebugDraw();
}

ADinosaur* UDinoEcosystem::Nearest(const FVector& P, float RadiusCm, bool bAliveOnly) const
{
	ADinosaur* B = nullptr; double Bd = FMath::Square(double(RadiusCm)); for (auto& M : Minds) { if (bAliveOnly && !M->bAlive) continue; const double D = FVector::DistSquared(P, M->Body->Pos); if (D < Bd && M->Body->Actor()) { Bd = D; B = M->Body->Actor(); } } return B;
}
void UDinoEcosystem::EatFrom(ADinosaur* Dead, float Kg) { DinoAILinks::Eat(Dead, Kg); }
