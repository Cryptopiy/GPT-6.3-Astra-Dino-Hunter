#include "DinoPopulation.h"
#include "DinoAudio.h"
#include "DinoEnv.h"
#include "DinoEvents.h"
#include "DinoMind.h"
#include "DinoStage.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CpuProfilerTrace.h"

DECLARE_STATS_GROUP(TEXT("Dino"), STATGROUP_Dino, STATCAT_Advanced);
DECLARE_CYCLE_STAT(TEXT("Minds"), STAT_DinoMinds, STATGROUP_Dino);

static TAutoConsoleVariable<int32> CVarMindLog(TEXT("dino.MindLog"), 0, TEXT("1: write every event of the minds to the log and to events.json"));

UDinoPopulationSubsystem* UDinoPopulationSubsystem::Get(const UObject* WorldContext)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	return W ? W->GetSubsystem<UDinoPopulationSubsystem>() : nullptr;
}

TStatId UDinoPopulationSubsystem::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoPopulationSubsystem, STATGROUP_Tickables); }

void UDinoPopulationSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Collection.InitializeDependency<UDinoEnvSubsystem>();
	if (UDinoEventSubsystem* E = Collection.InitializeDependency<UDinoEventSubsystem>()) NoiseHandle = E->OnNoise.AddUObject(this, &UDinoPopulationSubsystem::OnNoiseHeard);
}

void UDinoPopulationSubsystem::Deinitialize()
{
	if (UDinoEventSubsystem* E = GetWorld() ? GetWorld()->GetSubsystem<UDinoEventSubsystem>() : nullptr) E->OnNoise.Remove(NoiseHandle);
	if (Mind) Mind->Reset(0);       // waits for path searches that still run
	Mind.Reset();
	List.Reset();
	Super::Deinitialize();
}

void UDinoPopulationSubsystem::OnNoiseHeard(const FDinoNoise& N)
{
	// Animals hear each other inside the simulation, with their identity; here come the hunter and the weather.
	if (Mind && !bHoldCapture && N.Species == EDinoSpecies::None) Mind->Noise(N);
}

void UDinoPopulationSubsystem::ReadWorld()
{
	const UDinoEnvSubsystem* Env = GetWorld()->GetSubsystem<UDinoEnvSubsystem>();
	const UDinoEventSubsystem* Ev = GetWorld()->GetSubsystem<UDinoEventSubsystem>();
	if (Env) Mind->SetAir(Env->S);
	if (Ev) Mind->SetHunter(Ev->Hunter, HunterHurt);
}

bool UDinoPopulationSubsystem::Installed(EDinoSpecies Species)
{
	if ((uint32)Species >= (uint32)Dino::NumSpecies) return false;
	const TCHAR* Name = Dino::ToString(Species);
	return FPackageName::DoesPackageExist(FString::Printf(TEXT("/Game/Dinos/%s/SK_%s"),Name,Name)) &&
		FPaths::FileExists(FPaths::ProjectContentDir()/TEXT("DinoData")/FString(Name)+TEXT(".json"));
}

void UDinoPopulationSubsystem::Prepare(int32 Seed)
{
	if (Mind) return;
	Mind = MakeShared<FDinoSim>();
	Mind->BodyMask=0;
	int32 Bodies=0;
	for (int32 K=0;K<Dino::NumSpecies;++K)
	{
		if (Installed((EDinoSpecies)K))
		{
			Mind->BodyMask|=(1u<<K);
			++Bodies;
		}
	}
	UE_LOG(LogDino,Display,TEXT("Population: %d of %d species installed"),Bodies,Dino::NumSpecies);
	ReadWorld();
	Mind->Reset(Seed);
}

void UDinoPopulationSubsystem::Clear()
{
	for (ADinoAnimal* A : List) if (A) A->Destroy();
	List.Reset();
	Latches.Reset();
	if (Mind) Mind->Reset(0);
	Mind.Reset();
	bHoldCapture = false;
	LastHour = -1.;
	Accum = 0.0;
}

void UDinoPopulationSubsystem::Populate(int32 Seed, EDinoSpecies Except, EDinoSpecies Reserved)
{
	if (!FDinoWorldMap::Get().IsLoaded()) { UE_LOG(LogDino, Error, TEXT("No animals: the world data are missing")); return; }
	const double T0 = FPlatformTime::Seconds();
	Clear();
	Prepare(Seed);
	// An event with both prey and a predator places the predator downwind.
	// Keep its slot free during background population, before any actor is made.
	const uint32 InstalledMask = Mind->BodyMask;
	if ((uint32)Reserved<(uint32)Dino::NumSpecies) Mind->BodyMask &= ~(1u<<(uint32)Reserved);
	Mind->Populate(Seed, Except, 150.f);
	Mind->BodyMask = InstalledMask;
	SpawnActors();
	UE_LOG(LogDino, Display, TEXT("Reserve populated: %d animals in %d groups, %.2f s"), Mind->Agents.Num(), Mind->Herds.Num(), FPlatformTime::Seconds() - T0);
}

uint32 UDinoPopulationSubsystem::AddGroup(const FDinoGroupRequest& R)
{
	if (!FDinoWorldMap::Get().IsLoaded() || R.Species == EDinoSpecies::None) return 0;
	Prepare(R.Seed);
	ReadWorld();
	const int32 H = Mind->PlaceGroup(R.Species, R.Count, FVector2f((float)R.Near.X, (float)R.Near.Y), R.DistanceM, R.SectorYawDeg, R.SectorWidthDeg, R.Place, R.Seed, 40.f);
	SpawnActors();
	UE_LOG(LogDino, Display, TEXT("Herd %s requested=%d actual=%d actors=%d distance=%.1fm"), Dino::ToString(R.Species), R.Count,
		H >= 0 ? Mind->Herds[H].Members.Num() : 0, List.Num(), R.DistanceM);
	return H >= 0 ? Mind->Herds[H].Id : 0;
}

const FDinoEventSetup* UDinoPopulationSubsystem::FindEvent(const FString& Name)
{
	using S = EDinoSpecies; using P = EDinoPlace; using W = EDinoWeather; using N = EDinoSeason;
	static const FDinoEventSetup All[] = {
		{ TEXT("RexCarcass"), TEXT("A hungry tyrannosaur is somewhere down the wind while the hunter has prey in front of him"), S::Parasaurolophus, 5, 95.f, P::OldForest, 19.8f, W::Clear, N::Summer },
		{ TEXT("TrikeCharge"), TEXT("Triceratops with a calf close to the hunter"), S::Triceratops, 4, 42.f, P::River, 17.6f, W::Clear, N::Autumn },
		{ TEXT("GalliRush"), TEXT("A flock between the hunter and another danger"), S::Gallimimus, 13, 130.f, P::Meadow, 10.f, W::Clear, N::Summer },
		{ TEXT("RaptorTrail"), TEXT("Three curious deinonychus cross the fresh track of the hunter at dusk"), S::Deinonychus, 3, 85.f, P::OldForest, 20.4f, W::Clear, N::Summer },
		{ TEXT("StormShadow"), TEXT("A thirsty tyrannosaur on its way to the stream in a thunderstorm at night"), S::TRex, 1, 44.f, P::OldForest, 22.6f, W::Storm, N::Summer },
		{ TEXT("RexChase"), TEXT("A very hungry tyrannosaur down the wind of a herd"), S::Parasaurolophus, 7, 140.f, P::Meadow, 20.f, W::Clear, N::Summer },
	};
	for (const FDinoEventSetup& E : All) if (Name.Equals(E.Name.ToString(), ESearchCase::IgnoreCase)) return &E;
	return nullptr;
}

bool UDinoPopulationSubsystem::AddEvent(const FString& Name, const FVector& Hunter, float ViewYaw, int32 Seed)
{
	const FDinoEventSetup* E = FindEvent(Name);
	if (!E) { UE_LOG(LogDino, Error, TEXT("Unknown event %s"), *Name); return false; }
	Prepare(Seed);
	ReadWorld();
	FDinoSim& M = *Mind;
	const FVector2f Me((float)Hunter.X, (float)Hunter.Y);
	const FVector2f Wind = M.Air.WindDir;
	const float WindYaw = FMath::RadiansToDegrees(FMath::Atan2(Wind.Y, Wind.X));
	const FString Id = E->Name.ToString();
	float Yaw = ViewYaw, Width = 60.f;
	// The main group stands where it does not smell the hunter; the pack stands behind him on his track.
	if (Id == TEXT("RaptorTrail")) { Yaw = ViewYaw + 180.f; Width = 90.f; }
	const int32 H = M.PlaceGroup(E->Species, E->Count, Me, E->DistanceM, Yaw, Width, EDinoPlace::None, Seed, 40.f);
	if (H < 0) return false;
	const FVector2f C = M.Herds[H].Centroid;
	auto Hungry = [&](int32 Herd, float Hunger, float Bold, float Curious)
	{
		if (Herd < 0) return;
		for (int32 i : M.Herds[Herd].Members)
		{
			FDinoAgent& A = M.Agents[i];
			A.Hunger = Hunger; A.Tired = 0.05f; A.ManFear = 0.05f;
			A.Traits.Boldness = FMath::Max(A.Traits.Boldness, Bold);
			A.Traits.Curiosity = FMath::Max(A.Traits.Curiosity, Curious);
		}
	};
	if (Id == TEXT("RexCarcass")) Hungry(M.PlaceGroup(EDinoSpecies::TRex, 1, C, 270.f, WindYaw, 40.f, EDinoPlace::None, Seed + 1, 20.f), 0.85f, 0.7f, 0.6f);
	else if (Id == TEXT("RexChase")) Hungry(M.PlaceGroup(EDinoSpecies::TRex, 1, C, 110.f, WindYaw, 60.f, EDinoPlace::None, Seed + 1, 0.f), 0.95f, 0.75f, 0.5f);
	else if (Id == TEXT("GalliRush")) Hungry(M.PlaceGroup(EDinoSpecies::Deinonychus, 3, C, 85.f, ViewYaw, 70.f, EDinoPlace::None, Seed + 1, 0.f), 0.9f, 0.7f, 0.5f);
	else if (Id == TEXT("StormShadow")) Hungry(H, 0.6f, 0.65f, 0.9f);
	else if (Id == TEXT("RaptorTrail")) Hungry(H, 0.6f, 0.6f, 0.9f);
	else if (Id == TEXT("TrikeCharge")) Hungry(H, 0.4f, 0.8f, 0.3f);
	SpawnActors();
	return true;
}

bool UDinoPopulationSubsystem::AddStage(const FDinoStage& Stage, int32 Seed)
{
	if (!Stage.bFound) return false;
	Prepare(Seed);
	ReadWorld();
	const int32 H = Stage.Fill(*Mind, Seed);
	SpawnActors();
	return H >= 0;
}

void UDinoPopulationSubsystem::SpawnActors()
{
	if (!Mind) return;
	for (int32 i = List.Num(); i < Mind->Agents.Num(); ++i)
	{
		const FDinoAgent& G = Mind->Agents[i];
		const FTransform T(FRotator(0.f, G.Body.YawDeg, 0.f), G.Body.Pos);
		ADinoAnimal* A = GetWorld()->SpawnActorDeferred<ADinoAnimal>(ADinoAnimal::StaticClass(), T, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (A)
		{
			A->Species = G.Species;
			A->Traits = G.Traits;
			A->HerdId = Mind->Herds[G.Herd].Id;
			A->State = G.Body;
			A->FinishSpawning(T);
		}
		List.Add(A);
		Latches.AddDefaulted();
	}
	int32 RexCount = 0;
	for (int32 i = 0; i < List.Num(); ++i)
	{
		Push(i);
		if (Mind->Agents[i].Species==EDinoSpecies::TRex && !Mind->Agents[i].bDead) ++RexCount;
	}
	UE_LOG(LogDino,Display,TEXT("Population actors %d, living tyrannosaurs %d"),List.Num(),RexCount);
	ensureMsgf(RexCount<=1,TEXT("Only one living TRex can occupy the reserve"));
}

/** Reads the state of a real body into the simulation. */
void UDinoPopulationSubsystem::Pull(int32 i, bool bConsume)
{
	ADinoAnimal* A = List[i];
	FDinoAgent& G = Mind->Agents[i];
	G.bOwnBody = !A || !A->bBodyDrives;
	if (G.bOwnBody) return;
	FLatch& L = Latches[i];
	// The body lives at the frame rate, the mind at 10 Hz: nothing short may be lost between two steps.
	L.bStrike |= A->State.bStrikeFrame;
	L.bBlocked |= A->State.bBlocked;
	if (!bConsume) return;
	G.PrevPos = G.Body.Pos;
	G.Moved += (float)FVector::Dist2D(A->State.Pos, G.Body.Pos) * 0.01f;
	G.Body = A->State;
	G.Body.bStrikeFrame = L.bStrike;
	G.Body.bBlocked = L.bBlocked;
	L = FLatch();
	G.bLying = A->State.bDown;
	G.Blood = A->Blood;
	G.Pain = FMath::Max(A->Pain, G.Pain - 0.001f);
	G.Leg = A->LegLoss;
	if (A->IsDead() && !G.bDead) Mind->Kill(i, true);
}

/** Hands the wish of the mind to the body, or moves the actor itself while there is no body solver. */
void UDinoPopulationSubsystem::Push(int32 i)
{
	ADinoAnimal* A = List[i];
	if (!A || A->bPuppet) return;
	const FDinoAgent& G = Mind->Agents[i];
	A->Command = G.Cmd;
	if (!G.bDead && !A->IsDead()) A->SetMood(G.Mood);
	if (A->bBodyDrives) return;
	if (G.bDead) A->SetMood(EDinoMood::Dead);
	const float K = (float)FMath::Clamp(Accum / FDinoSim::DT, 0.0, 1.0);
	const FVector P = FMath::Lerp(G.PrevPos, G.Body.Pos, K);
	const float Yaw = G.PrevYaw + FMath::FindDeltaAngleDegrees(G.PrevYaw, G.Body.YawDeg) * K;
	A->State = G.Body;
	A->State.Pos = P;
	A->State.YawDeg = Yaw;
	A->SetActorLocationAndRotation(P, FRotator(0.f, Yaw, 0.f));
}

void UDinoPopulationSubsystem::HoldForCapture(bool bHold)
{
	if (!Mind || bHoldCapture==bHold) return;
	bHoldCapture=bHold;
	LastHour=-1.;
	Accum=0.;
	// Preserve passive poses chosen in the initial simulation. Do not let a
	// cold shader cache give the hunter a head start or trigger an attack.
	for (int32 I=0; I<List.Num(); ++I)
	{
		ADinoAnimal* A = List[I];
		if (!A) continue;
		if (!bHold)
		{
			Push(I);
			continue;
		}
		A->Command.SpeedMS = 0.f;
		A->Command.MoveDir = FVector::ZeroVector;
		if (A->Command.Act==EDinoAct::Attack) A->Command.Act=EDinoAct::None;
	}
}

void UDinoPopulationSubsystem::Tick(float Dt)
{
	if (!Mind || !Mind->Agents.Num() || bHoldCapture) return;
	SCOPE_CYCLE_COUNTER(STAT_DinoMinds);
	TRACE_CPUPROFILER_EVENT_SCOPE(DinoMinds);
	UDinoEnvSubsystem* Env = GetWorld()->GetSubsystem<UDinoEnvSubsystem>();
	ReadWorld();
	const double HourNow = Env ? Env->S.Day * 24.0 + Env->S.Hour : 0.0;
	const float Passed = LastHour >= 0.0 ? (float)FMath::Clamp(HourNow - LastHour, 0.0, 6.0) : 0.f;
	LastHour = HourNow;
	const float Normal = Dt * FDinoSim::HoursPerSec;
	if (Env && Env->IsFastForwarding() && Passed > Normal * 3.f) FastForward(Passed - Normal, Mind->Man.bPresent ? Mind->Man.Eye : FVector::ZeroVector);

	Accum = FMath::Min(Accum + Dt, 0.5);
	bool bFirst = true;
	while (Accum >= FDinoSim::DT)
	{
		for (int32 i = 0; i < List.Num(); ++i) Pull(i, bFirst);
		bFirst = false;
		Mind->Step(FDinoSim::DT * FDinoSim::HoursPerSec);
		Accum -= FDinoSim::DT;
		Outputs();
		if (Mind->Agents.Num() > List.Num()) SpawnActors();      // newcomers at the edge of the map
	}
	if (bFirst) for (int32 i = 0; i < List.Num(); ++i) Pull(i, false);
	for (int32 i = 0; i < List.Num(); ++i) Push(i);

	NextLife -= Dt;
	if (NextLife <= 0.f && Mind->Man.bPresent)
	{
		NextLife = 0.5f;
		if (UDinoAudioSubsystem* Audio = UDinoAudioSubsystem::Get(this))
		{
			// Birds stop singing around a hunting giant and after a shot, and need a while to begin again.
			const double Since = GetWorld()->GetTimeSeconds() - Mind->Man.LastShotTime;
			const float Shot = Mind->Man.LastShotTime > 0.0 && Since > 0.0 ? 0.7f * FMath::Exp((float)-Since / 45.f) : 0.f;
			const float L = 1.f - FMath::Max(Dread(Mind->Man.Feet), Shot);
			Audio->SetLifeLevel(L, L < Audio->LifeLevel() ? 5.f : 25.f);
		}
	}
}

/** Camp rest: hours pass in seconds. Animals out of sight really live through them, animals in sight keep normal time. */
void UDinoPopulationSubsystem::FastForward(float Hours, const FVector& Eye)
{
	FDinoSim& M = *Mind;
	const FVector2f E((float)Eye.X, (float)Eye.Y);
	bool bAny = false;
	for (FDinoHerd& H : M.Herds)
	{
		float Near = 1e9f;
		for (int32 i : H.Members) Near = FMath::Min(Near, FVector2f::Distance(M.Agents[i].Pos2(), E) * 0.01f);
		H.bHeld = Near < 330.f;
		bAny |= !H.bHeld && H.Members.Num();
	}
	if (bAny)
	{
		M.KeepOut = E;
		M.KeepOutM = 360.f;
		const FDinoHunterInfo Keep = M.Man;
		M.Man.bPresent = false;
		const int32 N = FMath::Clamp(FMath::RoundToInt32(Hours / FDinoSim::HoursPerSec / FDinoSim::DT), 1, 160);
		TArray<bool> Own;
		for (FDinoAgent& A : M.Agents) { Own.Add(A.bOwnBody); A.bOwnBody = true; }
		for (int32 s = 0; s < N; ++s) M.Step(Hours / N);
		// Hours have passed: a new group may have come over the passes and needs its bodies.
		SpawnActors();
		for (int32 i = 0; i < Own.Num(); ++i)
		{
			FDinoAgent& A = M.Agents[i];
			A.bOwnBody = Own[i];
			if (List[i] && !M.Herds[A.Herd].bHeld && !Own[i]) List[i]->TeleportBody(A.Body.Pos, A.Body.YawDeg);
		}
		M.Man = Keep;
		M.KeepOutM = 0.f;
		M.Voices.Reset();
		M.Events.Reset();
		M.ManHurts.Reset();
		M.Bites.Reset();
	}
	for (FDinoHerd& H : M.Herds) H.bHeld = false;
}

void UDinoPopulationSubsystem::Outputs()
{
	FDinoSim& M = *Mind;
	UDinoEventSubsystem* Ev = GetWorld()->GetSubsystem<UDinoEventSubsystem>();
	static const TSet<FName> Told = { TEXT("alarm"), TEXT("alarm_call"), TEXT("flee"), TEXT("charge"), TEXT("bluff"), TEXT("charge_stopped"), TEXT("attack"), TEXT("player_hit"), TEXT("strike"), TEXT("kill"),
		TEXT("chase"), TEXT("chase_failed"), TEXT("stalk"), TEXT("follow"), TEXT("circle"), TEXT("carcass"), TEXT("tail_guard"), TEXT("face_off"), TEXT("rut"), TEXT("rut_contact"), TEXT("look_back"), TEXT("flock_past") };
	const bool bAll = CVarMindLog.GetValueOnGameThread() > 0;
	for (const FDinoSimEvent& E : M.Events)
	{
		// Far away life goes on unseen; the log of a clip holds what can matter for it.
		const bool bNear = !M.Man.bPresent || FVector::Dist(E.Pos, M.Man.Feet) < 45000.0;
		if (Ev && (bAll || (bNear && Told.Contains(E.Type)))) Ev->Log(E.Type.ToString(), M.Agents[E.Agent].Species, E.Pos, E.Text, E.Value);
	}
	M.Events.Reset();
	for (const FDinoSim::FVoice& V : M.Voices)
	{
		const FDinoAgent& A = M.Agents[V.Agent];
		if (Ev) Ev->EmitNoise(V.bAlarm ? EDinoNoise::AlarmCall : EDinoNoise::Call, A.Body.HeadPos, V.RadiusM, A.Species, A.Id);
	}
	M.Voices.Reset();
	const TArray<FDinoSim::FBite> Bites = MoveTemp(M.Bites);
	M.Bites.Reset();
	for (const FDinoSim::FBite& B : Bites)
	{
		if (List[B.Agent] && List[B.Agent]->bBodyDrives) List[B.Agent]->TakeStrike(B.Point, B.Dir, B.Damage, List[B.By]);
	}
	const TArray<FDinoSim::FHurt> Hurts = MoveTemp(M.ManHurts);
	M.ManHurts.Reset();
	for (const FDinoSim::FHurt& H : Hurts) if (List[H.Agent]) OnHunterHurt.Broadcast(List[H.Agent], H.Damage);
}

void UDinoPopulationSubsystem::NotifyHit(ADinoAnimal* Animal, const FDinoBulletHit& Hit, float Severity)
{
	const int32 I = List.IndexOfByKey(Animal);
	if (!Mind || I == INDEX_NONE) return;
	Pull(I, false);
	const FVector Dir = (Hit.Exit - Hit.Entry).GetSafeNormal();
	Mind->Hit(I, Hit.MainZone, Severity, Hit.Entry - Dir * Hit.DistanceM * 100.0, Hit.DistanceM);
}

void UDinoPopulationSubsystem::NotifyDeath(ADinoAnimal* Animal, const FDinoBulletHit& Hit)
{
	const int32 I = List.IndexOfByKey(Animal);
	if (Mind && I != INDEX_NONE && !Mind->Agents[I].bDead) Mind->Kill(I, Hit.MainZone != EDinoHitZone::None);
	OnAnimalDied.Broadcast(Animal, Hit);
}

ADinoAnimal* UDinoPopulationSubsystem::AskVoice(const FVector& From, float MaxM, FVector& At)
{
	At = FVector::ZeroVector;
	if (!Mind) return nullptr;
	int32 Best = -1;
	float Near = 1e9f;
	for (const FDinoAgent& A : Mind->Agents)
	{
		if (A.bDead || A.Young() || A.Sp->Predator > 0.f || A.Level > 1 || A.Do > EDinoDoing::Shove || A.Do == EDinoDoing::Sleep || A.Body.bDown) continue;
		const float D = FVector2f::Distance(A.Pos2(), FVector2f((float)From.X, (float)From.Y)) * 0.01f;
		if (D < Near) { Near = D; Best = A.Index; }
	}
	if (Best < 0) return nullptr;
	At = Mind->Agents[Best].Body.Pos;
	if (Near > MaxM || Near < 25.f) return nullptr;
	Mind->Voice(Mind->Agents[Best], false, 250.f);
	return List.IsValidIndex(Best) ? List[Best].Get() : nullptr;
}

float UDinoPopulationSubsystem::Dread(const FVector& Pos) const { return Mind ? Mind->Dread(Pos) : 0.f; }

FString UDinoPopulationSubsystem::Describe(const ADinoAnimal* Animal) const
{
	const int32 I = List.IndexOfByKey(Animal);
	if (!Mind || I == INDEX_NONE) return FString();
	const FDinoAgent& A = Mind->Agents[I];
	const FDinoHerd& H = Mind->Herds[A.Herd];
	return FString::Printf(TEXT("%s level %d alarm %.2f, group: %s%s, hunger %.2f thirst %.2f"), DinoDoingName(A.Do), A.Level, A.Alarm, DinoActivityName(H.Activity), H.bTravel ? TEXT(" (on the way)") : TEXT(""), A.Hunger, A.Thirst);
}

ADinoAnimal* UDinoPopulationSubsystem::Nearest(const FVector& Pos, EDinoSpecies Species, bool bAliveOnly) const
{
	ADinoAnimal* Best = nullptr;
	double D = UE_BIG_NUMBER;
	for (ADinoAnimal* A : List)
	{
		if (!A || (Species != EDinoSpecies::None && A->Species != Species) || (bAliveOnly && A->IsDead())) continue;
		const double X = FVector::DistSquared(A->GetActorLocation(), Pos);
		if (X < D) { D = X; Best = A; }
	}
	return Best;
}

bool UDinoPopulationSubsystem::TraceBullet(const FVector& A, const FVector& B, float SpeedMS, float EnergyJ, FDinoBulletHit& Out) const
{
	bool bHit = false;
	for (ADinoAnimal* X : List)
	{
		FDinoBulletHit H;
		if (X && X->TraceBullet(A, B, SpeedMS, EnergyJ, H) && (!bHit || H.Fraction < Out.Fraction)) { Out = H; bHit = true; }
	}
	return bHit;
}
