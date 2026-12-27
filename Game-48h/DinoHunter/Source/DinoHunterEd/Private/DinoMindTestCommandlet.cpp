// python Tools/ue.py --project _wt/mind/DinoHunter cmdlet DinoMindTest -Mode=Species|Day|Hunts|Bench|Json -Out=_scratch/mind/out [-Seeds=10] [-Hours=24]
//   Species  every species, several ways to approach, N seeds each: outcomes.json
//   Day      the full reserve for some hours: tracks.bin + tracks.json for the maps
//   Hunts    whole hunts in the full reserve, counts the six situations of TASK.md: hunts.json
//   Rut      optional -Mixed with background herds, -Count=5, -Season=Autumn
//   Bench    time per step
//   Json     writes the default species files to -Out
#include "DinoMindTestCommandlet.h"
#include "DinoEnv.h"
#include "DinoMind.h"
#include "DinoStage.h"
#include "DinoPopulation.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"

UDinoMindTestCommandlet::UDinoMindTestCommandlet() { IsClient = false; IsServer = false; IsEditor = true; LogToConsole = true; }

namespace
{
	enum class EStyle : uint8 { Stalk, Walk, Upwind, Run, Ambush, Shoot, Count };
	const TCHAR* StyleNames[] = { TEXT("stalk"), TEXT("walk"), TEXT("upwind"), TEXT("run"), TEXT("ambush"), TEXT("shoot") };

	/** A simulated hunter. He makes the same noises and has the same silhouette as the player. */
	struct FTestHunter
	{
		FVector2f P = FVector2f::ZeroVector, V = FVector2f::ZeroVector;
		EStyle Style = EStyle::Walk;
		float Height = 178.f, Speed = 0.f, StepLeft = 0.f, Hurt = 0.f, Closest = 1e9f, ShotRange = 110.f;
		double Pause = 0.0, NextPath = 0.0, LastShot = -1000.0;
		FDinoPath Path;
		int32 Herd = -1, Shots = 0, Kills = 0;
		bool bDead = false, bAimed = false;
		FRandomStream R;

		void Update(FDinoSim& S)
		{
			const FDinoWorldMap& Map = FDinoWorldMap::Get();
			float D = 1e9f;
			int32 Near = -1, Level = 0;
			if (Herd >= 0)
			{
				for (int32 i : S.Herds[Herd].Members)
				{
					const float X = FVector2f::Distance(S.Agents[i].Pos2(), P) * 0.01f;
					Level = FMath::Max(Level, S.Agents[i].Level);
					if (X < D) { D = X; Near = i; }
				}
			}
			Closest = FMath::Min(Closest, D);
			float Want = 0.f;
			Height = 178.f;
			switch (Style)
			{
			case EStyle::Walk: case EStyle::Upwind: Want = D > 8.f ? 1.4f : 0.f; break;
			case EStyle::Run: Want = D > 6.f ? 4.6f : 0.f; break;
			case EStyle::Ambush: Want = 0.f; Height = 105.f; break;
			case EStyle::Stalk: case EStyle::Shoot:
				Height = D < 130.f ? 110.f : 178.f;
				Want = D > 130.f ? 1.4f : D > 25.f ? 0.65f : 0.45f;
				if (Level >= 2 && S.Time > Pause + 25.0) Pause = S.Time + R.FRandRange(6.f, 18.f);       // somebody looks up: stand still
				if (R.FRand() < 0.004f) Pause = FMath::Max(Pause, S.Time + R.FRandRange(2.f, 7.f));
				if (S.Time < Pause || D < 6.f) Want = 0.f;
				break;
			default: break;
			}
			if (Style == EStyle::Shoot && Near >= 0 && D < ShotRange && S.Time - LastShot > 5.0)
			{
				const FDinoAgent& A = S.Agents[Near];
				const float Block = Map.SightBlock(FVector(P.X, P.Y, Map.Height(P.X, P.Y) + 120.f), A.Body.Pos + FVector(0, 0, A.Sp->HipM * 70.f));
				Want = 0.f;
				if (Block < 0.6f && R.FRand() < 0.03f) Shoot(S, Near, D);
				else if (Block >= 0.6f && D > 30.f) Want = 0.7f;
			}
			if (bDead) Want = 0.f;
			if (Want > 0.f && Near >= 0)
			{
				const FVector2f To = S.Agents[Near].Pos2();
				if (S.Time > NextPath || !Path.IsValid())
				{
					FDinoPathQuery Q;
					Q.From = P; Q.To = To; Q.Species = EDinoSpecies::Deinonychus;
					Q.Seed = (uint32)R.GetInitialSeed(); Q.CoverLike = Style == EStyle::Stalk || Style == EStyle::Shoot ? 0.7f : 0.f;
					FDinoNav::Get().FindPath(Q, Path);
					NextPath = S.Time + 12.0;
				}
				const FVector2f Point = D < 25.f ? To : Path.Advance(P, 4.f);
				const FVector2f Dir = (Point - P).GetSafeNormal();
				P += Dir * Want * 100.f * FDinoSim::DT;
				V = Dir * Want * 100.f;
				StepLeft -= Want * FDinoSim::DT;
				if (StepLeft <= 0.f)
				{
					StepLeft = Want > 3.f ? 1.2f : 0.75f;
					FDinoNoise N;
					N.Kind = EDinoNoise::Step;
					N.Pos = FVector(P.X, P.Y, Map.Height(P.X, P.Y));
					float Rm = Want > 3.f ? 62.f : Want > 1.f ? 27.f : 9.f;
					switch (Map.Surface(P.X, P.Y))
					{
					case EDinoSurface::Gravel: Rm *= 1.6f; break;
					case EDinoSurface::ShallowWater: Rm *= 1.9f; N.Kind = EDinoNoise::Splash; break;
					case EDinoSurface::Mud: case EDinoSurface::Grass: Rm *= 0.8f; break;
					default: break;
					}
					N.RadiusM = Rm * R.FRandRange(0.7f, 1.4f);
					N.Time = S.Time;
					S.Noise(N);
					if (R.FRand() < 0.10f * Map.Undergrowth(P.X, P.Y) * Want) { N.Kind = EDinoNoise::Brush; N.RadiusM = Rm * 1.7f; S.Noise(N); }
				}
			}
			else V = FVector2f::ZeroVector;
			for (const FDinoSim::FHurt& H : S.ManHurts) { Hurt += H.Damage; if (Hurt >= 1.f) bDead = true; }
			S.ManHurts.Reset();
			FDinoHunterInfo M;
			M.bPresent = true;
			M.bAlive = !bDead;
			M.Feet = FVector(P.X, P.Y, Map.Height(P.X, P.Y));
			M.Eye = M.Feet + FVector(0, 0, Height - 12.f);
			M.Velocity = FVector(V.X, V.Y, 0.f);
			M.HeightCm = Height;
			M.Exposure = 1.f - Map.Undergrowth(P.X, P.Y) * (Height < 130.f ? 0.75f : 0.35f);
			M.bTorch = false;
			M.LastShotTime = LastShot;
			S.SetHunter(M, FMath::Min(Hurt, 1.f));
		}

		void Shoot(FDinoSim& S, int32 Target, float D)
		{
			LastShot = S.Time;
			++Shots;
			FDinoNoise N;
			N.Kind = EDinoNoise::Shot;
			N.Pos = FVector(P.X, P.Y, FDinoWorldMap::Get().Height(P.X, P.Y) + 150.f);
			N.RadiusM = 3000.f;
			N.Time = S.Time;
			S.Noise(N);
			const float X = R.FRand(), Hit = FMath::Clamp(1.05f - D / 330.f, 0.25f, 0.95f);
			if (X > Hit) return;
			const float Z = R.FRand();
			const bool bBig = S.Agents[Target].Traits.MassKg > 1500.f;
			// The autoplayer aims at the chest: heart, lungs or spine in all of its filmed shots at a standing animal.
			const EDinoHitZone Zone = bAimed && Shots == 1 ? (Z < 0.45f ? EDinoHitZone::Heart : Z < 0.9f ? EDinoHitZone::Lungs : EDinoHitZone::Gut) : Z < 0.05f ? EDinoHitZone::Brain : Z < 0.2f ? EDinoHitZone::Heart : Z < 0.6f ? EDinoHitZone::Lungs : Z < 0.75f ? EDinoHitZone::Leg : EDinoHitZone::Gut;
			S.Hit(Target, S.Agents[Target].Species == EDinoSpecies::Ankylosaurus && Z > 0.1f ? EDinoHitZone::Armor : Zone, bBig ? 0.35f : 0.8f, N.Pos, D);
			if (S.Agents[Target].bDead) ++Kills;
		}
	};

	/** Owns a small game world only for the real environment code. */
	struct FTestWorld
	{
		UWorld* World = nullptr;
		UDinoEnvSubsystem* Env = nullptr;
		FTestWorld()
		{
			World = UWorld::CreateWorld(EWorldType::Game, false, TEXT("MindTest"));
			FWorldContext& C = GEngine->CreateNewWorldContext(EWorldType::Game);
			C.SetCurrentWorld(World);
			Env = World->GetSubsystem<UDinoEnvSubsystem>();
		}
		~FTestWorld() { GEngine->DestroyWorldContext(World); World->DestroyWorld(false); }
		void Set(float Hour, EDinoWeather W, EDinoSeason S, int32 Seed) { Env->SetNow(Hour, W, S, Seed); }
		void Tick(FDinoSim& Sim)
		{
			World->TimeSeconds += FDinoSim::DT;
			Env->Tick(FDinoSim::DT);
			Sim.SetAir(Env->S);
		}
	};

	struct FSituation { EDinoSpecies Species; EDinoPlace Place; float Hour; EDinoWeather Weather; EDinoSeason Season; float DistM; };
	const FSituation Situations[] = {
		{ EDinoSpecies::Triceratops, EDinoPlace::River, 17.f, EDinoWeather::Clear, EDinoSeason::Summer, 130.f },
		{ EDinoSpecies::Parasaurolophus, EDinoPlace::Lake, 7.f, EDinoWeather::Clear, EDinoSeason::Spring, 170.f },
		{ EDinoSpecies::TRex, EDinoPlace::OldForest, 21.f, EDinoWeather::Clear, EDinoSeason::Summer, 130.f },
		{ EDinoSpecies::Deinonychus, EDinoPlace::OldForest, 19.f, EDinoWeather::Clear, EDinoSeason::Summer, 90.f },
		{ EDinoSpecies::Pachycephalosaurus, EDinoPlace::AspenSlope, 8.f, EDinoWeather::Clear, EDinoSeason::Autumn, 130.f },
		{ EDinoSpecies::Ankylosaurus, EDinoPlace::OldForest, 12.f, EDinoWeather::Clear, EDinoSeason::Summer, 90.f },
		{ EDinoSpecies::Gallimimus, EDinoPlace::Meadow, 11.f, EDinoWeather::Clear, EDinoSeason::Summer, 190.f },
	};

	TSharedRef<FJsonObject> MindObj() { return MakeShared<FJsonObject>(); }
	bool MindSave(const TSharedRef<FJsonObject>& J, const FString& File)
	{
		FString Out;
		FJsonSerializer::Serialize(J, TJsonWriterFactory<>::Create(&Out));
		const bool bOk = FFileHelper::SaveStringToFile(Out, *File, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
		UE_LOG(LogDino, Display, TEXT("%s %s"), bOk ? TEXT("wrote") : TEXT("CANNOT WRITE"), *File);
		return bOk;
	}
}

// No forced activity. Measure whether a reciprocal display actually
// brings two parallel flanks together, independent of the behaviour event.
static bool RunRut(FTestWorld& W, const FString& Out, int32 FirstSeed, int32 Seeds, float Minutes, EDinoSeason Season, bool bMixed, int32 Count)
{
	const EDinoSpecies Species = EDinoSpecies::Pachycephalosaurus;
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	const FDinoWorldMap::FViewpoint* V = bMixed ? Map.FindView(TEXT("AspenSlope")) : nullptr;
	const FVector Center = V ? V->Pos : Map.PlaceCenter(EDinoPlace::AspenSlope);
	uint32 Installed = 0;
	if (bMixed)
	{
		for (int32 k = 0; k < Dino::NumSpecies; ++k)
			if (UDinoPopulationSubsystem::Installed((EDinoSpecies)k)) Installed |= (1u << k);
		if (!V || !(Installed & (1u << (uint32)Species))) return false;
	}
	TArray<TSharedPtr<FJsonValue>> Rows;
	int32 Eligible = 0, Starts = 0, Contacts = 0, Invalid = 0;
	for (int32 Seed = FirstSeed; Seed < FirstSeed + Seeds; ++Seed)
	{
		FDinoSim S;
		S.bSyncPaths = true;
		W.Set(8.f, EDinoWeather::Clear, Season, Seed);
		S.SetAir(W.Env->S);
		S.Reset(Seed);
		S.Man.bPresent = false;
		if (bMixed)
		{
			// Approximate the field conditions from the base viewpoint. The
			// game additionally scouts the nearest clear patch for the camera.
			S.BodyMask = Installed;
			S.Populate(Seed,Species,150.f);
			FDinoHunterInfo M;
			M.bPresent = true;
			M.bAlive = true;
			M.Feet = FVector(Center.X,Center.Y,Map.Height(Center.X,Center.Y));
			M.Eye = M.Feet + FVector(0,0,165.f);
			M.HeightCm = 178.f;
			M.Exposure = 1.f - .35f*Map.Undergrowth(Center.X, Center.Y);
			S.SetHunter(M,0.f);
		}
		const int32 G = S.PlaceGroup(Species, Count, FVector2f(Center.X, Center.Y), bMixed ? 130.f : 40.f, V ? V->Rot.Yaw : 0.f, bMixed ? 34.f : 360.f, EDinoPlace::AspenSlope, Seed, 40.f);
		if (G < 0) return false;
		int32 Males = 0;
		float NearM = 1.e9f;
		int32 Nearest = INDEX_NONE;
		bool bNearPair = false;
		for (const int32 i : S.Herds[G].Members)
		{
			const FDinoAgent& A = S.Agents[i];
			Males += A.Traits.bMale && !A.Young();
			const float DistM = FVector2f::Distance(A.Pos2(),FVector2f(Center.X,Center.Y))*.01f;
			if (DistM < NearM) { NearM = DistM; Nearest = i; }
		}
		Eligible += Males > 1;
		float Request = -1.f, Touch = -1.f, Duration = 0.f, Closest = 100.f;
		S.Events.Reset();
		for (int32 n = 0; n < Minutes * 60.f / FDinoSim::DT; ++n)
		{
			W.Tick(S);
			S.Step(FDinoSim::DT * FDinoSim::HoursPerSec);
			for (const int32 i : S.Herds[G].Members)
			{
				const FDinoAgent& A = S.Agents[i];
				if (A.Do != EDinoDoing::Shove) continue;
				if (!S.Agents.IsValidIndex(A.Target) || !A.Traits.bMale || A.Young() || A.bDead || Season != EDinoSeason::Autumn)
				{
					++Invalid;
					continue;
				}
				const FDinoAgent& B = S.Agents[A.Target];
				if (B.Do != EDinoDoing::Shove || B.Target != i || i < A.Target) continue;
				if (Request < 0.f) Request = n * FDinoSim::DT;
				const float Turn = FMath::Abs(FMath::FindDeltaAngleDegrees(A.Body.YawDeg, B.Body.YawDeg));
				const float Y = FMath::DegreesToRadians(A.Body.YawDeg);
				const FVector2f Axis(FMath::Cos(Y),FMath::Sin(Y));
				const FVector2f Sep = (A.Pos2()-B.Pos2())*.01f;
				const float X = FMath::Abs(FVector2f::DotProduct(Axis,Sep));
				const float Gap = FMath::Abs(Axis.X * Sep.Y - Axis.Y * Sep.X) * 2.f / (A.Traits.Scale + B.Traits.Scale);
				if (X > .62f || Turn > 17.f) continue;
				Closest = FMath::Min(Closest,Gap);
				if (Gap > 1.09f || Gap < .87f) continue;
				if (Touch < 0.f) Touch = n * FDinoSim::DT;
				bNearPair |= (i == Nearest || A.Target == Nearest);
				Duration += FDinoSim::DT;
			}
			S.Events.Reset();
			S.Voices.Reset();
			S.Bites.Reset();
		}
		Starts += Request >= 0.f;
		Contacts += Duration > .3f;
		TSharedRef<FJsonObject> Row = MindObj();
		Row->SetNumberField(TEXT("seed"), Seed);
		Row->SetNumberField(TEXT("males"), Males);
		Row->SetBoolField(TEXT("near_pair"), bNearPair);
		Row->SetNumberField(TEXT("start"), Request);
		Row->SetNumberField(TEXT("touch"), Touch);
		Row->SetNumberField(TEXT("seconds"), Duration);
		Row->SetNumberField(TEXT("closest_m"), Closest < 99.f ? Closest : -1.f);
		Rows.Add(MakeShared<FJsonValueObject>(Row));
	}
	UE_LOG(LogDino, Display, TEXT("RUT %d groups, %d eligible, %d tried, %d pairs in contact, %d invalid"), Seeds, Eligible, Starts, Contacts, Invalid);
	TSharedRef<FJsonObject> J = MindObj();
	J->SetArrayField(TEXT("runs"),Rows);
	J->SetStringField(TEXT("season"),Dino::ToString(Season));
	J->SetNumberField(TEXT("invalid"),Invalid);
	J->SetBoolField(TEXT("mixed"),bMixed);
	J->SetNumberField(TEXT("mask"),Installed);
	J->SetNumberField(TEXT("count"),Count);
	J->SetNumberField(TEXT("minutes"),Minutes);
	return MindSave(J, Out / TEXT("rut.json")) && !Invalid;
}

static void RunSpecies(FTestWorld& W, const FString& Out, int32 Seeds, const FString& Only)
{
	TArray<TSharedPtr<FJsonValue>> Runs;
	for (const FSituation& Q : Situations)
	{
		if (!Only.IsEmpty() && !Only.Contains(Dino::ToString(Q.Species))) continue;
		for (int32 St = 0; St < (int32)EStyle::Count; ++St)
		{
			for (int32 Seed = 1; Seed <= Seeds; ++Seed)
			{
				FDinoSim S;
				S.bSyncPaths = true;
				W.Set(Q.Hour, Q.Weather, Q.Season, Seed);
				S.SetAir(W.Env->S);
				S.Reset(Seed);
				FTestHunter H;
				H.Style = (EStyle)St;
				H.R.Initialize(Seed * 71 + St);
				// The same place for all seeds; the wind and the animals differ. The hunter begins on the side his style asks for.
				const FVector C = FDinoWorldMap::Get().PlaceCenter(Q.Place);
				FVector2f Home;
				FRandomStream R(Seed);
				S.FindHome(Q.Species, R, Home, FVector2f((float)C.X, (float)C.Y), 40.f, 0.f, 360.f, Q.Place);
				const int32 G = S.PlaceGroup(Q.Species, -1, Home, 0.f, 0.f, 360.f, Q.Place, Seed, 30.f);
				if (G < 0) continue;
				const FVector2f Mid = S.Herds[G].Centroid;
				const float Dist = H.Style == EStyle::Ambush ? Q.DistM * 0.4f : Q.DistM;
				// Down the wind for the careful, up the wind for the careless, across for the others.
				const float Side = H.Style == EStyle::Stalk || H.Style == EStyle::Shoot || H.Style == EStyle::Ambush ? 0.f : H.Style == EStyle::Upwind ? 180.f : 90.f;
				float BestD = 1e9f;
				for (int32 k = 0; k < 40; ++k)
				{
					const float A = FMath::DegreesToRadians(W.Env->S.WindDirDeg + Side + H.R.FRandRange(-40.f, 40.f));
					const FVector2f P = FDinoNav::Get().Snap(EDinoSpecies::Deinonychus, Mid + FVector2f(FMath::Cos(A), FMath::Sin(A)) * Dist * 100.f, 60.f);
					float D = 1e9f;
					for (int32 i : S.Herds[G].Members) D = FMath::Min(D, FVector2f::Distance(S.Agents[i].Pos2(), P) * 0.01f);
					if (FMath::Abs(D - Dist) < BestD) { BestD = FMath::Abs(D - Dist); H.P = P; }
				}
				H.Herd = G;
				const double T0 = S.Time;
				TArray<FString> Chain;
				FString First, Reason;
				float AlarmT = -1.f, AlarmD = -1.f, ReactD = -1.f;
				TMap<FString, int32> Count;
				TSharedRef<FJsonObject> J = MindObj();
				TArray<TSharedPtr<FJsonValue>> PathOut;
				int32 MaxLevel = 0;
				double Until = 420.0;
				for (int32 n = 0; n < (int32)(Until / FDinoSim::DT); ++n)
				{
					W.Tick(S);
					H.Update(S);
					S.Step(FDinoSim::DT * FDinoSim::HoursPerSec);
					for (const FDinoSimEvent& E : S.Events)
					{
						const FString T = E.Type.ToString();
						++Count.FindOrAdd(T);
						const float D = FVector2f::Distance(H.P, S.Agents[E.Agent].Pos2()) * 0.01f;
						if (T == TEXT("alarm")) { if (AlarmT < 0.f) { AlarmT = (float)(S.Time - T0); AlarmD = D; Reason = E.Text; } continue; }
						if (T == TEXT("call") || T == TEXT("rut") || T == TEXT("rut_contact")) continue;
						if (First.IsEmpty()) { First = T; ReactD = D; }
						if (Chain.Num() < 14 && (!Chain.Num() || Chain.Last() != T)) Chain.Add(T);
					}
					S.Events.Reset();
					S.Voices.Reset();
					S.Bites.Reset();
					for (int32 i : S.Herds[G].Members) MaxLevel = FMath::Max(MaxLevel, S.Agents[i].Level);
					if (n % 20 == 0 && S.Herds[G].Members.Num())
					{
						const FVector2f P = S.Herds[G].Centroid * 0.01f;
						PathOut.Add(MakeShared<FJsonValueNumber>(FMath::RoundToInt32(P.X)));
						PathOut.Add(MakeShared<FJsonValueNumber>(FMath::RoundToInt32(P.Y)));
						PathOut.Add(MakeShared<FJsonValueNumber>(FMath::RoundToInt32(H.P.X * 0.01f)));
						PathOut.Add(MakeShared<FJsonValueNumber>(FMath::RoundToInt32(H.P.Y * 0.01f)));
					}
					if (H.bDead) break;
				}
				J->SetStringField(TEXT("species"), Dino::ToString(Q.Species));
				J->SetStringField(TEXT("style"), StyleNames[St]);
				J->SetNumberField(TEXT("seed"), Seed);
				J->SetNumberField(TEXT("animals"), S.Agents.Num());
				J->SetNumberField(TEXT("alarm_s"), AlarmT);
				J->SetNumberField(TEXT("alarm_m"), AlarmD);
				J->SetStringField(TEXT("reason"), Reason);
				J->SetStringField(TEXT("first"), First);
				J->SetNumberField(TEXT("first_m"), ReactD);
				J->SetStringField(TEXT("chain"), FString::Join(Chain, TEXT(" > ")));
				J->SetNumberField(TEXT("max_level"), MaxLevel);
				J->SetNumberField(TEXT("closest_m"), H.Closest);
				J->SetNumberField(TEXT("moved_m"), FVector2f::Distance(S.Herds[G].Centroid, Mid) * 0.01f);
				J->SetNumberField(TEXT("shots"), H.Shots);
				J->SetNumberField(TEXT("dead"), S.Carcasses.Num());
				J->SetBoolField(TEXT("hunter_dead"), H.bDead);
				J->SetNumberField(TEXT("hunter_hurt"), H.Hurt);
				TSharedRef<FJsonObject> CJ = MindObj();
				for (const auto& K : Count) CJ->SetNumberField(K.Key, K.Value);
				J->SetObjectField(TEXT("count"), CJ);
				J->SetArrayField(TEXT("path"), PathOut);
				Runs.Add(MakeShared<FJsonValueObject>(J));
			}
		}
		UE_LOG(LogDino, Display, TEXT("%s done"), Dino::ToString(Q.Species));
	}
	TSharedRef<FJsonObject> Root = MindObj();
	Root->SetArrayField(TEXT("runs"), Runs);
	MindSave(Root, Out / TEXT("outcomes.json"));
}

static void RunDay(FTestWorld& W, const FString& Out, int32 Seed, float Hours, EDinoSeason Season, EDinoWeather Weather, bool bAuto)
{
	FDinoSim S;
	S.bSyncPaths = true;
	W.Set(4.f, Weather, Season, Seed);
	W.Env->bAutoWeather = bAuto;
	S.SetAir(W.Env->S);
	S.Populate(Seed, EDinoSpecies::None, 60.f);
	S.bNewcomers = false;       // the table has a fixed number of columns
	TArray<float> Rows;          // per sample: hour, then x, y, activity, doing, hunger, thirst per agent
	TArray<TSharedPtr<FJsonValue>> Ev;
	const int32 N = (int32)(Hours * 120.f / FDinoSim::DT);
	const double T0 = FPlatformTime::Seconds();
	for (int32 n = 0; n < N; ++n)
	{
		W.Tick(S);
		S.Step(FDinoSim::DT * FDinoSim::HoursPerSec);
		if (n % 50 == 0)
		{
			Rows.Add((float)(n * FDinoSim::DT * FDinoSim::HoursPerSec + 4.f));
			Rows.Add(S.Air.Rain); Rows.Add(S.Air.Wind); Rows.Add(S.Air.TempC);
			for (const FDinoAgent& A : S.Agents)
			{
				Rows.Add((float)A.Body.Pos.X * 0.01f); Rows.Add((float)A.Body.Pos.Y * 0.01f);
				Rows.Add(A.bDead ? -1.f : (float)S.Herds[A.Herd].Activity); Rows.Add((float)A.Do);
				Rows.Add(A.Hunger); Rows.Add(A.Thirst); Rows.Add(A.Body.SpeedMS); Rows.Add((float)A.Level);
			}
		}
		for (const FDinoSimEvent& E : S.Events)
		{
			if (E.Type == FName(TEXT("call"))) continue;
			TSharedRef<FJsonObject> O = MindObj();
			O->SetNumberField(TEXT("hour"), n * FDinoSim::DT * FDinoSim::HoursPerSec + 4.f);
			O->SetStringField(TEXT("type"), E.Type.ToString());
			O->SetStringField(TEXT("species"), Dino::ToString(S.Agents[E.Agent].Species));
			O->SetNumberField(TEXT("agent"), E.Agent);
			O->SetStringField(TEXT("text"), E.Text);
			O->SetNumberField(TEXT("value"), E.Value);
			O->SetNumberField(TEXT("x"), E.Pos.X * 0.01);
			O->SetNumberField(TEXT("y"), E.Pos.Y * 0.01);
			Ev.Add(MakeShared<FJsonValueObject>(O));
		}
		S.Events.Reset(); S.Voices.Reset(); S.Bites.Reset(); S.ManHurts.Reset();
	}
	const double Sec = FPlatformTime::Seconds() - T0;
	UE_LOG(LogDino, Display, TEXT("%.1f h, %d animals, %.1f s, %.1f us per step without paths, %d paths %.2f ms each"), Hours, S.Agents.Num(), Sec, (Sec - S.PathSeconds) / N * 1e6, S.PathCount, S.PathSeconds * 1000.0 / FMath::Max(1, S.PathCount));
	TArray<uint8> Bytes;
	Bytes.Append((const uint8*)Rows.GetData(), Rows.Num() * sizeof(float));
	FFileHelper::SaveArrayToFile(Bytes, *(Out / TEXT("tracks.bin")));
	TSharedRef<FJsonObject> Root = MindObj();
	TArray<TSharedPtr<FJsonValue>> Ag;
	for (const FDinoAgent& A : S.Agents)
	{
		TSharedRef<FJsonObject> O = MindObj();
		O->SetStringField(TEXT("species"), Dino::ToString(A.Species));
		O->SetNumberField(TEXT("herd"), A.Herd);
		O->SetNumberField(TEXT("age"), A.Traits.Age);
		Ag.Add(MakeShared<FJsonValueObject>(O));
	}
	Root->SetArrayField(TEXT("agents"), Ag);
	Root->SetArrayField(TEXT("events"), Ev);
	TArray<TSharedPtr<FJsonValue>> Names;
	for (int32 i = 0; i < (int32)EDinoActivity::Count; ++i) Names.Add(MakeShared<FJsonValueString>(DinoActivityName((EDinoActivity)i)));
	Root->SetArrayField(TEXT("activities"), Names);
	TArray<TSharedPtr<FJsonValue>> Dn;
	for (int32 i = 0; i < (int32)EDinoDoing::Count; ++i) Dn.Add(MakeShared<FJsonValueString>(DinoDoingName((EDinoDoing)i)));
	Root->SetArrayField(TEXT("doings"), Dn);
	MindSave(Root, Out / TEXT("tracks.json"));
}

static void RunHunts(FTestWorld& W, const FString& Out, int32 Seeds, float Minutes)
{
	// Observers only: they count what the rules produced.
	static const TCHAR* Names[] = { TEXT("rex_to_kill"), TEXT("trike_charge"), TEXT("galli_rush_past"), TEXT("raptors_on_track"), TEXT("storm_shadow"), TEXT("rex_chase") };
	TArray<TSharedPtr<FJsonValue>> Runs;
	int32 Total[6] = {}, Deaths = 0, Kills = 0, Shots = 0;
	for (int32 Seed = 1; Seed <= Seeds; ++Seed)
	{
		FDinoSim S;
		S.bSyncPaths = true;
		FTestHunter H;
		H.R.Initialize(Seed * 17);
		const float Hour = H.R.FRandRange(0.f, 24.f);
		W.Set(Hour, H.R.FRand() < 0.5f ? EDinoWeather::Clear : (EDinoWeather)H.R.RandRange(1, 3), (EDinoSeason)H.R.RandRange(0, 3), Seed);
		W.Env->bAutoWeather = true;
		S.SetAir(W.Env->S);
		FDinoHunterInfo M;
		const FVector Camp = FDinoWorldMap::Get().PlaceCenter(EDinoPlace::Camp);
		M.bPresent = true; M.Feet = Camp;
		S.SetHunter(M, 0.f);
		S.Populate(Seed, EDinoSpecies::None, 120.f);
		H.P = FVector2f((float)Camp.X, (float)Camp.Y);
		H.Style = EStyle::Shoot;
		bool bSeen[6] = {};
		float When[6] = {};
		int32 OwnSteps = 0;
		TSet<int32> Hunted;
		double NextPick = 0.0, KillTime = -1e9;
		FVector2f KillAt = FVector2f::ZeroVector;
		const double T0 = S.Time;
		TArray<FString> Lines;
		for (int32 n = 0; n < (int32)(Minutes * 60.f / FDinoSim::DT); ++n)
		{
			W.Tick(S);
			// He goes for the nearest group he does not know yet; after a kill he stays there to look at the trophy.
			if (S.Time > NextPick && S.Time - KillTime > 150.0)
			{
				float Best = 1e9f;
				H.Herd = -1;
				for (const FDinoHerd& X : S.Herds)
				{
					if (!X.Members.Num()) continue;
					const float D = FVector2f::Distance(X.Centroid, H.P) * 0.01f * (Hunted.Contains(X.Index) ? 2.5f : 1.f);
					if (D < Best) { Best = D; H.Herd = X.Index; }
				}
				if (H.Herd >= 0) Hunted.Add(H.Herd);
				H.ShotRange = H.R.FRandRange(70.f, 170.f);
				NextPick = S.Time + H.R.FRandRange(200.f, 420.f);
			}
			const int32 Before = S.Carcasses.Num();
			H.Update(S);
			S.Step(FDinoSim::DT * FDinoSim::HoursPerSec);
			if (S.Carcasses.Num() > Before && S.Carcasses.Last().bByHunter) { KillTime = S.Time; KillAt = S.Carcasses.Last().P; ++Kills; }
			auto Mark = [&](int32 k) { if (!bSeen[k]) { bSeen[k] = true; When[k] = (float)(S.Time - T0); } };
			for (const FDinoSimEvent& E : S.Events)
			{
				const FDinoAgent& A = S.Agents[E.Agent];
				const float D = FVector2f::Distance(A.Pos2(), H.P) * 0.01f;
				if (E.Type == FName(TEXT("charge")) && A.Species == EDinoSpecies::Triceratops) Mark(1);
				if (E.Type == FName(TEXT("chase")) && A.Species == EDinoSpecies::TRex && E.Text != TEXT("hunter")) { if (D < 500.f) Mark(5); }
				if (E.Type == FName(TEXT("carcass")) && A.Species == EDinoSpecies::TRex && E.Text == TEXT("hunter")) Mark(0);
				if (Lines.Num() < 60 && E.Type != TEXT("call") && D < 300.f) Lines.Add(FString::Printf(TEXT("%.0f %s %s %s %.0f @%.0f"), S.Time - T0, Dino::ToString(A.Species), *E.Type.ToString(), *E.Text, E.Value, D));
			}
			if (n % 10 == 0)
			{
				for (const FDinoAgent& A : S.Agents)
				{
					if (A.bDead) continue;
					const float D = FVector2f::Distance(A.Pos2(), H.P) * 0.01f;
					if (A.Species == EDinoSpecies::TRex && D < 90.f && S.Time - KillTime < 900.0 && FVector2f::Distance(A.Pos2(), KillAt) < 9000.f) Mark(0);
					if (A.Species == EDinoSpecies::Gallimimus && A.Do == EDinoDoing::Flee && D < 45.f && S.Time - H.LastShot < 30.0 && A.Body.SpeedMS > 7.f) Mark(2);
					if (A.Species == EDinoSpecies::Deinonychus && A.Do == EDinoDoing::Follow && A.Body.SpeedMS > 0.4f && ++OwnSteps > 12) Mark(3);
					if (A.Species == EDinoSpecies::TRex && S.Air.Storm > 0.5f && S.Air.DayLight < 0.3f && D < 110.f) Mark(4);
				}
			}
			S.Events.Reset(); S.Voices.Reset(); S.Bites.Reset();
			if (H.bDead) break;
		}
		Shots += H.Shots;
		Deaths += H.bDead;
		TSharedRef<FJsonObject> J = MindObj();
		J->SetNumberField(TEXT("seed"), Seed);
		J->SetNumberField(TEXT("hour"), Hour);
		J->SetBoolField(TEXT("dead"), H.bDead);
		J->SetNumberField(TEXT("shots"), H.Shots);
		for (int32 k = 0; k < 6; ++k) { J->SetNumberField(Names[k], bSeen[k] ? When[k] : -1.f); Total[k] += bSeen[k]; }
		TArray<TSharedPtr<FJsonValue>> L;
		for (const FString& X : Lines) L.Add(MakeShared<FJsonValueString>(X));
		J->SetArrayField(TEXT("log"), L);
		Runs.Add(MakeShared<FJsonValueObject>(J));
	}
	TSharedRef<FJsonObject> Root = MindObj();
	Root->SetArrayField(TEXT("runs"), Runs);
	Root->SetNumberField(TEXT("minutes"), Minutes);
	for (int32 k = 0; k < 6; ++k)
	{
		Root->SetNumberField(Names[k], Total[k]);
		UE_LOG(LogDino, Display, TEXT("%-18s in %d of %d hunts"), Names[k], Total[k], Seeds);
	}
	UE_LOG(LogDino, Display, TEXT("hunts of %.0f min: %d shots, %d kills, hunter died %d times"), Minutes, Shots, Kills, Deaths);
	MindSave(Root, Out / TEXT("hunts.json"));
}

// The described situations from their real starting points (DinoStage) with a hunter who behaves like the autoplayer:
// stands and watches, walks his trail, or shoots and goes to the kill. Observers only count what he could see.
static void RunEvents(FTestWorld& W, const FString& Out, int32 FirstSeed, int32 Seeds, const FString& Only)
{
	struct FCase { const TCHAR* Name; EDinoSpecies Main; int32 Count; float Hour; EDinoWeather Weather; EDinoSeason Season; float Sec; };
	const FCase Cases[] = {
		{ TEXT("RexCarcass"), EDinoSpecies::Parasaurolophus, 5, 19.8f, EDinoWeather::Clear, EDinoSeason::Summer, 190.f },
		{ TEXT("TrikeCharge"), EDinoSpecies::Triceratops, 4, 17.6f, EDinoWeather::Clear, EDinoSeason::Autumn, 90.f },
		{ TEXT("GalliRush"), EDinoSpecies::Gallimimus, 13, 10.f, EDinoWeather::Clear, EDinoSeason::Summer, 90.f },
		{ TEXT("RaptorTrail"), EDinoSpecies::Deinonychus, 3, 20.4f, EDinoWeather::Clear, EDinoSeason::Summer, 150.f },
		{ TEXT("StormShadow"), EDinoSpecies::TRex, 1, 22.6f, EDinoWeather::Storm, EDinoSeason::Summer, 90.f },
		{ TEXT("RexChase"), EDinoSpecies::Parasaurolophus, 7, 20.f, EDinoWeather::Clear, EDinoSeason::Summer, 100.f },
	};
	const FDinoWorldMap& Map = FDinoWorldMap::Get();
	TSharedRef<FJsonObject> Root = MindObj();
	for (const FCase& Case : Cases)
	{
		if (!Only.IsEmpty() && !Only.Equals(Case.Name, ESearchCase::IgnoreCase)) continue;
		const FString Name = Case.Name;
		int32 Good = 0;
		TArray<TSharedPtr<FJsonValue>> Runs;
		for (int32 Seed = FirstSeed; Seed < FirstSeed + Seeds; ++Seed)
		{
			W.Set(Case.Hour, Case.Weather, Case.Season, Seed);
			W.Env->bAutoWeather = false;
			FDinoSim S;
			S.bSyncPaths = true;
			FDinoStage Stage = FDinoStage::Find(Name, Seed, EDinoPlace::None, Case.Main, Case.Count);
			const bool bTrike = Name == TEXT("TrikeCharge");
			if (bTrike)
			{
				// The one situation without a composed stage: UDinoPopulationSubsystem::AddEvent places the herd before the view of the river.
				const FDinoWorldMap::FViewpoint* V = Map.FindView(TEXT("River"));
				Stage.View = TEXT("River"); Stage.Feet = V->Pos - FVector(0, 0, 165); Stage.YawDeg = (float)V->Rot.Yaw; Stage.WindDirDeg = Stage.YawDeg + 180.f;
			}
			W.Env->S.WindDirDeg = Stage.WindDirDeg;
			S.SetAir(W.Env->S);
			FTestHunter H;
			H.R.Initialize(Seed * 17);
			H.P = FVector2f((float)Stage.Feet.X, (float)Stage.Feet.Y);
			FDinoHunterInfo Info;
			Info.bPresent = true; Info.Feet = Stage.Feet; Info.Eye = Stage.Feet + FVector(0, 0, 165);
			S.SetHunter(Info, 0.f);
			S.Reset(Seed);
			S.BodyMask = Case.Main == EDinoSpecies::Parasaurolophus ? MAX_uint32 & ~(1u << (uint32)EDinoSpecies::TRex) : MAX_uint32;
			S.Populate(Seed, Case.Main, 150.f);
			S.BodyMask = MAX_uint32;
			H.Herd = bTrike ? S.PlaceGroup(Case.Main, Case.Count, H.P, 42.f, Stage.YawDeg, 60.f, EDinoPlace::None, Seed, 40.f) : Stage.Fill(S, Seed);
			if (bTrike) for (int32 i : S.Herds[H.Herd].Members) { FDinoAgent& A = S.Agents[i]; A.Hunger = .4f; A.Tired = A.ManFear = .05f; A.Traits.Boldness = FMath::Max(A.Traits.Boldness, .8f); }
			H.Style = bTrike ? EStyle::Walk : EStyle::Ambush;
			H.bAimed = true;
			const float Yaw0 = Stage.YawDeg;
			float Look = Yaw0, SeenS = 0.f, First = -1.f, FirstD = -1.f, Near = 1e9f, KillAt = -1.f, Tracks = 0.f, NextBack = H.R.FRandRange(11.f, 17.f), BackLeft = 0.f, Before = 0.f;
			int32 MaxCount = 0, Reactions = 0;
			FVector2f Body = FVector2f::ZeroVector;
			TArray<FString> Lines;
			const double T0 = S.Time;
			for (int32 n = 0; n < (int32)(Case.Sec / FDinoSim::DT) && !H.bDead; ++n)
			{
				const float T = (float)(S.Time - T0);
				W.Tick(S);
				if (Name == TEXT("RexCarcass"))
				{
					// Two shots with some seconds between them, then to the body.
					if (KillAt < 0.f && T > 9.f && S.Time - H.LastShot > 5.5 && H.Herd >= 0)
					{
						int32 B = -1; float Bd = 1e9f;
						for (int32 i : S.Herds[H.Herd].Members) { const float D = FVector2f::Distance(S.Agents[i].Pos2(), H.P); if (D < Bd && !S.Agents[i].Young()) { Bd = D; B = i; } }
						if (B >= 0 && Bd < 17000.f) H.Shoot(S, B, Bd * 0.01f);
					}
					if (KillAt < 0.f) for (const FDinoCarcass& C : S.Carcasses) if (C.bByHunter) { KillAt = T; Body = C.P; }
					if (KillAt >= 0.f && T > KillAt + 4.f)
					{
						const FVector2f D = Body - H.P;
						if (D.Size() > 350.f && SeenS < 1.f) { H.V = D.GetSafeNormal() * 190.f; H.P += H.V * FDinoSim::DT; } else H.V = FVector2f::ZeroVector;
					}
				}
				if (Name == TEXT("RaptorTrail"))
				{
					if (BackLeft > 0.f) { BackLeft -= FDinoSim::DT; H.V = FVector2f::ZeroVector; Look = Yaw0 + 180.f; if (BackLeft <= 0.f) NextBack = T + H.R.FRandRange(13.f, 22.f); }
					else
					{
						Look = Yaw0;
						if (!H.Path.IsValid() || H.Path.LeftM(H.P) < 5.f)
						{
							FDinoPathQuery Q;
							Q.From = H.P; Q.Species = EDinoSpecies::Deinonychus; Q.CoverLike = -0.5f;
							const float A = FMath::DegreesToRadians(Yaw0 + H.R.FRandRange(-25.f, 25.f));
							Q.To = FDinoNav::Get().Snap(EDinoSpecies::Deinonychus, H.P + FVector2f(FMath::Cos(A), FMath::Sin(A)) * 6000.f, 20.f);
							FDinoNav::Get().FindPath(Q, H.Path);
						}
						H.V = (H.Path.Advance(H.P, 4.f) - H.P).GetSafeNormal() * 135.f;
						H.P += H.V * FDinoSim::DT;
						if (T > NextBack) BackLeft = H.R.FRandRange(5.f, 9.f);
					}
				}
				const FVector2f Vel = H.V;
				H.Update(S);
				if (!bTrike) H.V = Vel;
				if (!bTrike) S.Man.Velocity = FVector(Vel.X, Vel.Y, 0.f);
				S.Step(FDinoSim::DT * FDinoSim::HoursPerSec);
				const FVector Eye(H.P.X, H.P.Y, Map.Height(H.P.X, H.P.Y) + 165.f);
				auto Sees = [&](const FDinoAgent& A, float Far, float Half)
				{
					const float D = FVector2f::Distance(A.Pos2(), H.P) * 0.01f;
					if (A.bDead || D > Far) return false;
					const FVector2f To = A.Pos2() - H.P;
					if (Half < 180.f && FMath::Abs(FRotator::NormalizeAxis(FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X)) - Look)) > Half) return false;
					return FDinoStage::Free(Eye, A.Body.Pos + FVector(0, 0, A.Sp->HipM * A.Traits.Scale * 85.f)) > 0.4f;
				};
				bool bNow = false;
				int32 Count = 0;
				for (const FDinoAgent& A : S.Agents)
				{
					const float D = FVector2f::Distance(A.Pos2(), H.P) * 0.01f;
					bool b = false;
					if (Name == TEXT("RexCarcass")) b = KillAt >= 0.f && A.Species == EDinoSpecies::TRex && Sees(A, 65.f, 180.f);
					else if (Name == TEXT("StormShadow")) b = A.Species == EDinoSpecies::TRex && Sees(A, 45.f, 28.f);
					else if (Name == TEXT("GalliRush")) b = A.Species == EDinoSpecies::Gallimimus && A.Body.SpeedMS > 5.f && Sees(A, 40.f, 180.f);
					else if (Name == TEXT("RexChase")) b = A.Species == EDinoSpecies::TRex && A.Do == EDinoDoing::Rush && A.Target >= 0 && Sees(A, 130.f, 60.f);
					else if (Name == TEXT("RaptorTrail"))
					{
						if (A.Species == EDinoSpecies::Deinonychus && !A.bDead)
						{
							b = BackLeft > 0.f && Sees(A, 65.f, 60.f);
							if (T > 5.f && A.Do == EDinoDoing::Follow && A.Body.SpeedMS > 0.3f) for (int32 c = 0; c < S.Crumbs.Num(); c += 2) if (FVector2f::Distance(S.Crumbs[c].P, A.Pos2()) < 150.f && S.Crumbs[c].Time > T0) { Tracks += FDinoSim::DT; break; }
						}
					}
					if (b) { ++Count; bNow = true; if (D < Near) Near = D; if (First < 0.f) { First = T; FirstD = D; } }
				}
				if (n % 30 == 0 && n < 400 && FParse::Param(FCommandLine::Get(), TEXT("Trace")))
				{
					FString L;
					for (const FDinoHerd& X : S.Herds) if (X.Members.Num() && X.Index >= H.Herd)
					{
						const FDinoAgent& A = S.Agents[X.Leader];
						L += FString::Printf(TEXT(" | %s n%d at %.0f m bearing %.0f, %s level %d speed %.1f lead %d %.0f m sure %.2f err %.0f"), Dino::ToString(X.Species), X.Members.Num(), FVector2f::Distance(X.Centroid, H.P) * .01f,
							FRotator::NormalizeAxis(FMath::RadiansToDegrees(FMath::Atan2(X.Centroid.Y - H.P.Y, X.Centroid.X - H.P.X)) - Yaw0), DinoDoingName(A.Do), A.Level, A.Body.SpeedMS, (int32)A.Leads[0].Kind, FVector2f::Distance(A.Leads[0].At, A.Pos2()) * .01f, A.Leads[0].Sure, A.Leads[0].ErrM);
					}
					UE_LOG(LogDino, Display, TEXT("TR %s %d t%.0f%s"), *Name, Seed, T, *L);
				}
				MaxCount = FMath::Max(MaxCount, Count);
				if (bNow) SeenS += FDinoSim::DT;
				for (const FDinoSimEvent& E : S.Events)
				{
					const FDinoAgent& A = S.Agents[E.Agent];
					const float D = FVector2f::Distance(A.Pos2(), H.P) * 0.01f;
					if (bTrike && E.Type == TEXT("charge") && A.Species == EDinoSpecies::Triceratops && D < 90.f) { SeenS = 3.f; if (First < 0.f) { First = T; FirstD = Near = D; } }
					if (E.Type == TEXT("freeze") || E.Type == TEXT("circle") || E.Type == TEXT("slip")) ++Reactions;
					if (Lines.Num() < 26 && E.Type != TEXT("call") && D < 220.f) Lines.Add(FString::Printf(TEXT("%.0f %s %s %s %.0f @%.0f"), T, Dino::ToString(A.Species), *E.Type.ToString(), *E.Text, E.Value, D));
				}
				S.Events.Reset(); S.Voices.Reset(); S.Bites.Reset();
			}
			bool bGood = SeenS >= 3.f;
			if (Name == TEXT("RexCarcass")) bGood = SeenS >= 3.f && First - KillAt > 15.f && First - KillAt < 120.f;
			if (Name == TEXT("GalliRush")) bGood = MaxCount >= 4 && Near > 4.f;
			if (Name == TEXT("RexChase")) bGood = SeenS >= 2.f;
			Good += bGood;
			TSharedRef<FJsonObject> J = MindObj();
			J->SetNumberField(TEXT("seed"), Seed);
			J->SetStringField(TEXT("view"), Stage.View.ToString());
			J->SetBoolField(TEXT("shown"), bGood);
			J->SetNumberField(TEXT("first_s"), First);
			J->SetNumberField(TEXT("first_m"), FirstD);
			J->SetNumberField(TEXT("nearest_m"), Near > 1e8f ? -1.f : Near);
			J->SetNumberField(TEXT("seen_s"), SeenS);
			J->SetNumberField(TEXT("together"), MaxCount);
			if (Name == TEXT("RexCarcass")) J->SetNumberField(TEXT("kill_s"), KillAt);
			if (Name == TEXT("RaptorTrail")) J->SetNumberField(TEXT("on_his_track_s"), Tracks);
			J->SetBoolField(TEXT("hunter_dead"), H.bDead);
			TArray<TSharedPtr<FJsonValue>> L;
			for (const FString& X : Lines) L.Add(MakeShared<FJsonValueString>(X));
			J->SetArrayField(TEXT("log"), L);
			Runs.Add(MakeShared<FJsonValueObject>(J));
			UE_LOG(LogDino, Display, TEXT("EV %-11s seed %d %-9s %s first %.0f s at %.0f m, nearest %.0f, seen %.1f s, %d together, kill %.0f, on track %.0f s%s"), *Name, Seed, *Stage.View.ToString(),
				bGood ? TEXT("yes") : TEXT("NO "), First, FirstD, Near > 1e8f ? -1.f : Near, SeenS, MaxCount, KillAt, Tracks, H.bDead ? TEXT(", hunter dead") : TEXT(""));
		}
		TSharedRef<FJsonObject> E = MindObj();
		E->SetNumberField(TEXT("shown"), Good);
		E->SetNumberField(TEXT("of"), Seeds);
		E->SetArrayField(TEXT("runs"), Runs);
		Root->SetObjectField(Name, E);
		UE_LOG(LogDino, Display, TEXT("EV %-11s shown in %d of %d"), *Name, Good, Seeds);
	}
	MindSave(Root, Out / TEXT("events.json"));
}

int32 UDinoMindTestCommandlet::Main(const FString& Params)
{
	FString Mode = TEXT("Species"), Out = TEXT("_scratch/mind/out"), Only, Text;
	int32 Seeds = 10, Seed = 1;
	float Hours = 24.f, Minutes = 30.f;
	FParse::Value(*Params, TEXT("-Mode="), Mode);
	FParse::Value(*Params, TEXT("-Out="), Out);
	FParse::Value(*Params, TEXT("-Seeds="), Seeds);
	FParse::Value(*Params, TEXT("-Seed="), Seed);
	FParse::Value(*Params, TEXT("-Hours="), Hours);
	FParse::Value(*Params, TEXT("-Minutes="), Minutes);
	FParse::Value(*Params, TEXT("-Species="), Only);
	FString Root;
	if (FPaths::IsRelative(Out) && FParse::Value(FCommandLine::Get(), TEXT("-GameRoot="), Root)) Out = Root / Out;
	IFileManager::Get().MakeDirectory(*Out, true);
	if (Mode == TEXT("Json")) return FDinoSpeciesMind::SaveAll(Out) ? 0 : 1;
	if (!FDinoWorldMap::Get().IsLoaded()) return 1;
	EDinoSeason Season = EDinoSeason::Summer;
	EDinoWeather Weather = EDinoWeather::Clear;
	if (FParse::Value(*Params, TEXT("-Season="), Text)) Dino::Parse(Text, Season);
	if (FParse::Value(*Params, TEXT("-Weather="), Text)) Dino::Parse(Text, Weather);
	FTestWorld W;
	if (!W.Env) return 1;
	if (Mode == TEXT("Rut"))
	{
		int32 Count = 5;
		FParse::Value(*Params, TEXT("-Count="), Count);
		return RunRut(W, Out, Seed, Seeds, Minutes, Season, FParse::Param(*Params, TEXT("Mixed")), FMath::Clamp(Count,2,5)) ? 0 : 1;
	}
	if (Mode == TEXT("Species")) RunSpecies(W, Out, Seeds, Only);
	else if (Mode == TEXT("Day") || Mode == TEXT("Bench")) RunDay(W, Out, Seed, Hours, Season, Weather, FParse::Param(*Params, TEXT("AutoWeather")));
	else if (Mode == TEXT("Hunts")) RunHunts(W, Out, Seeds, Minutes);
	else if (Mode == TEXT("Events")) { FString Event; FParse::Value(*Params, TEXT("-Only="), Event); RunEvents(W, Out, Seed, Seeds, Event); }
	else { UE_LOG(LogDino, Error, TEXT("Unknown -Mode=%s"), *Mode); return 1; }
	return 0;
}
