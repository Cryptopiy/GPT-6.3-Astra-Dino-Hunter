#include "Game/DinoGameMode.h"
#include "Game/DinoPlaces.h"
#include "Game/DinoShowcase.h"
#include "FP/FieldDemo.h"
#include "DinoHunterModule.h"
#include "Core/DinoRandom.h"
#include "Core/DinoStimulus.h"
#include "Capture/DinoCapture.h"
#include "Capture/DinoCameraDirector.h"
#include "Capture/DinoEvents.h"
#include "Hunter/HunterPawn.h"
#include "Hunter/HunterAutopilot.h"
#include "Nature/NatureSubsystem.h"
#include "AI/DinoEcosystem.h"
#include "Foliage/DinoForest.h"
#include "Ground/GroundCover.h"
#include "Sound/DinoSound.h"
#include "UI/DinoUI.h"
#include "Fx/DinoFire.h"
#include "Components/DecalComponent.h"
#include "Materials/MaterialInterface.h"
#include "Engine/Engine.h"
#include "Camp/DinoCamp.h"
#include "World/WorldMap.h"
#include "Engine/World.h"
#include "ContentStreaming.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/App.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/Parse.h"
#include "Serialization/JsonSerializer.h"
#include "Dom/JsonObject.h"

/** The hunter of a staged scene stands, kneels or lies still, or looks through the scope. */
class FDinoSetDriver : public IHunterDriver
{
public:
	FDinoSetDriver(const FString& InStance, bool bInAim) : Stance(InStance), bAim(bInAim) {}
	virtual void Drive(ADinoHunterPawn& Pawn, float Dt, FHunterInput& Out) override
	{
		if (!bSet) { bSet = true; if (Stance == TEXT("crouch")) Out.bCrouch = true; else if (Stance == TEXT("prone")) Out.bProne = true; }
		Out.bAim = bAim;
	}
private:
	FString Stance; bool bAim = false, bSet = false;
};

ADinoGameMode::ADinoGameMode()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = true;
	DefaultPawnClass = ADinoHunterPawn::StaticClass();
}

void ADinoGameMode::InitGame(const FString& MapName, const FString& Options, FString& Error)
{
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	FDinoRandom::SetSeed(P.Seed != 0 ? P.Seed : int32(FPlatformTime::Cycles() & 0x3fffffff) + 1);
	UE_LOG(LogDino, Display, TEXT("seed %d, %s"), FDinoRandom::GetSeed(), *P.ToString());
	Super::InitGame(MapName, Options, Error);
	FDinoCapture::Hold(TEXT("game"));
	StartedAt = FPlatformTime::Seconds();
}

void ADinoGameMode::RestartPlayer(AController* C)
{
	if (!C || C->GetPawn()) return;
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	const FDinoPlaceSpot S = FDinoPlaces::Spot(P.Place);
	const FVector Feet(S.Feet.X, S.Feet.Y, FDinoPlaces::GroundZ(this, FVector2D(S.Feet)));
	FActorSpawnParameters Sp; Sp.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	Pawn = GetWorld()->SpawnActor<ADinoHunterPawn>(ADinoHunterPawn::StaticClass(), Feet + FVector(0, 0, 95), FRotator(0, S.Yaw, 0), Sp);
	if (!Pawn) return;
	C->Possess(Pawn);
	Pawn->PlaceAt(Feet, S.Yaw);
}

void ADinoGameMode::SetNature()
{
	UNatureSubsystem* N = UNatureSubsystem::Get(this);
	if (!N) return;
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	const bool bPerson = P.Scene == EDinoScene::None;
	N->SetSeed(FDinoRandom::GetSeed());
	N->SetSeasonType(P.Has(TEXT("Season")) || !bPerson ? P.Season : EDinoSeason::Summer);
	N->SetHour(P.Has(TEXT("Hour")) || !bPerson ? P.Hour : 6.8f);
	N->SetWeather(P.Weather, 0.f);
	N->SetAutoWeather(bPerson && !P.Has(TEXT("Weather")));
}

/** Areas know each other only through these small functions. */
void ADinoGameMode::Wire()
{
	UDinoStimulusSubsystem* St = UDinoStimulusSubsystem::Get(this);
	if (!St) return;
	if (!St->WindProvider) St->WindProvider = [W = TWeakObjectPtr<UNatureSubsystem>(UNatureSubsystem::Get(this))](const FVector& L) { return W.IsValid() ? W->GetWindAt(L) : FVector(1.5, 0.5, 0); };
	if (!St->MaskingProvider) St->MaskingProvider = [S = TWeakObjectPtr<UDinoSoundSubsystem>(UDinoSoundSubsystem::Get(this))](const FVector& L) { return S.IsValid() ? S->BackgroundDb(L) : 26.f; };
	if (!St->CoverProvider) St->CoverProvider = [F = TWeakObjectPtr<ADinoForest>(ADinoForest::Get(this))](const FVector& A, const FVector& B) { return F.IsValid() ? F->CoverAlong(A, B) * 3.f : 0.f; };
}

void ADinoGameMode::StartPlay()
{
	Super::StartPlay();
	SetNature();
	Wire();
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	if (UDinoUISubsystem* UI = UDinoUISubsystem::Get(this))
	{
		if (P.Scene == EDinoScene::None && !P.IsCapturing()) UI->ShowLoading(true);
		UI->OnStartHunt.AddUObject(this, &ADinoGameMode::StartHunt);
		UI->OnQuitToTitle.AddUObject(this, &ADinoGameMode::QuitToTitle);
	}
	ADinoCamp::Find(GetWorld(), true);
	if (Pawn) Pawn->SetControl(false);
}

bool ADinoGameMode::WorldReady(FString& Why) const
{
	const UWorldMapSubsystem* M = UWorldMapSubsystem::Get();
	if (!M || !M->IsLoaded()) { Why = TEXT("world map"); return RealTime > 5.f; }
	if (const ADinoForest* F = ADinoForest::Get(this)) if (!F->IsLoaded()) { Why = TEXT("forest"); return false; }
	if (IStreamingManager::Get().GetNumWantingResources() > 40 && RealTime < 25.f) { Why = TEXT("textures"); return false; }
	return true;
}

void ADinoGameMode::Tick(float Dt)
{
	Super::Tick(Dt);
	RealTime = float(FPlatformTime::Seconds() - StartedAt);
	if (static const bool bPerf = FParse::Param(FCommandLine::Get(), TEXT("PerfLog")); bPerf && Stage == EStage::Running)
	{   // -PerfLog: real frame times every ten seconds (Tools/fps_check.py)
		static TArray<float> F; static double Last = FPlatformTime::Seconds(), From = Last; const double Now = FPlatformTime::Seconds();
		F.Add(float((Now - Last) * 1000.0)); Last = Now;
		if (Now - From > 10.0) { const int32 N = F.Num(); F.Sort(); UE_LOG(LogDino, Display, TEXT("[Perf] %.0f fps, median %.1f ms, slowest 5%% %.1f ms, worst %.1f ms, %d frames"), N / (Now - From), F[N / 2], F[FMath::Min(N - 1, N * 95 / 100)], F.Last(), N); F.Reset(); From = Now; }
	}
	// The recorder holds game time near zero during streaming. Settle on wall
	// time in that phase, otherwise a 0.6 s hold costs tens of thousands of ticks.
	StageTime += Dt;
	if (Stage == EStage::Loading)
	{
		FString Why;
		if (WorldReady(Why) || RealTime > 90.f)
		{
			if (!Why.IsEmpty()) UE_LOG(LogDino, Warning, TEXT("start without: %s"), *Why);
			Stage = EStage::Settling; StageTime = 0.f; SettlingAt = RealTime;
			// ground under the feet is known only now
			if (Pawn)
			{
				const FDinoPlaceSpot S = FDinoPlaces::Spot(FDinoSceneParams::Get().Place);
				Pawn->PlaceAt(FVector(S.Feet.X, S.Feet.Y, FDinoPlaces::GroundZ(this, FVector2D(S.Feet))), S.Yaw);
			}
			Wire();
			Begin();
		}
		return;
	}
	if (Stage == EStage::Settling && (StageTime > 0.6f || (FDinoCapture::IsCapturing() && RealTime-SettlingAt>.65f) || RealTime > 95.f))
	{
		Stage = EStage::Running; StageTime = 0.f;
		FDinoCapture::Release(TEXT("game"));
		UE_LOG(LogDino, Display, TEXT("ready after %.1f s"), RealTime);
	}
	if (LapseT >= 0.f) LapseTick(Dt);
	if (SetForest) if (const ADinoForest* F = ADinoForest::Get(this); F && F != SetForest && F->GetState() != SetForest->GetState()) SetForest->SetState(F->GetState());
}

void ADinoGameMode::BeginAnimals()
{
	UDinoEcosystem* E = UDinoEcosystem::Get(this);
	if (!E || E->IsRunning()) return;
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	FDinoStart S;
	const bool bAnimal = int32(P.Species) < DinoNumAnimals;
	S.bStaged = bAnimal && (P.Scene == EDinoScene::Hunt || P.Scene == EDinoScene::World || P.Scene == EDinoScene::None);
	if (bAnimal) S.Species = P.Species;
	S.Count = P.Count; S.Distance = P.Distance;
	E->Begin(S);
}

void ADinoGameMode::Begin()
{
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	UDinoUISubsystem* UI = UDinoUISubsystem::Get(this);
	UWorld* W = GetWorld();
	switch (P.Scene)
	{
	case EDinoScene::None:
		BeginAnimals();
		if (UI) { UI->ShowLoading(false); UI->ShowTitle(); }
		break;
	case EDinoScene::Showcase:
		if (BeginSet()) break;
		if (int32(P.Species) < DinoNumAnimals)
		{
			const FDinoPlaceSpot S = FDinoPlaces::Stage(P.Place);
			Showcase = W->SpawnActor<ADinoShowcase>();
			Showcase->Begin(P.Species, FVector(S.Feet.X, S.Feet.Y, FDinoPlaces::GroundZ(this, FVector2D(S.Feet))), S.Yaw);
			if (UDinoCameraDirector* C = UDinoCameraDirector::Get(this))
			{
				C->SetSubject(Showcase->Animal());
				if (!P.Has(TEXT("Camera"))) C->SetMode(EDinoCamera::Orbit);
			}
			if (Pawn) { Pawn->SetControl(false); Pawn->SetActorHiddenInGame(true); }
		}
		else
		{
			StartHunt();
			if (Pawn && P.Species==EDinoSpecies::Rifle)
			{
				const FDinoPlaceSpot S = FDinoPlaces::Spot(P.Place);
				Pawn->SceneFov = S.ViewFov;
				if (AController* C=Pawn->GetController()) C->SetControlRotation(FRotator(S.Pitch,S.Yaw,0));
				if (P.AutoPlay==EDinoAutoPlay::None) Pawn->SetDriver(MakeShared<FFieldDemo>(false));
			}
		}
		break;
	case EDinoScene::World:
	case EDinoScene::Timelapse:
		if (int32(P.Species) < DinoNumAnimals && P.Has(TEXT("Species"))) BeginAnimals();
		if (Pawn)
		{
			const bool bMoving = P.AutoPlay != EDinoAutoPlay::None;
			const bool bScope = P.Camera==EDinoCamera::Scope;
			const FDinoPlaceSpot S = FDinoPlaces::Spot(P.Place);
			Pawn->SetControl(bMoving || bScope || P.Species==EDinoSpecies::Rifle);
			if (!bMoving && bScope) Pawn->SetDriver(MakeShared<FHunterAutopilot>(EDinoAutoPlay::None));
			else if (!bMoving && P.Species==EDinoSpecies::Rifle) Pawn->SetDriver(MakeShared<FFieldDemo>(true));
			if (!bMoving && (P.Camera == EDinoCamera::Player || bScope))
			{
				Pawn->SceneFov = S.ViewFov;
				if (AController* C = Pawn->GetController()) C->SetControlRotation(FRotator(S.Pitch, S.Yaw, 0));
			}
			const bool bRifle = P.Species == EDinoSpecies::Rifle || bMoving;
			Pawn->SetActorHiddenInGame(!bScope && (P.Camera != EDinoCamera::Player || !bRifle));
		}
		if (P.Scene == EDinoScene::Timelapse) LapseT = 0.f;
		if (P.AutoPlay != EDinoAutoPlay::None && Pawn) Pawn->SetDriver(MakeShared<FHunterAutopilot>(P.AutoPlay));
		break;
	default: // Hunt, Camp
		BeginAnimals();
		StartHunt();
		if (P.Scene==EDinoScene::Camp && Pawn && P.AutoPlay==EDinoAutoPlay::None)
		{
			const FDinoPlaceSpot S=FDinoPlaces::Spot(P.Place);
			Pawn->SceneFov=S.ViewFov;
			if (AController* C=Pawn->GetController()) C->SetControlRotation(FRotator(S.Pitch,S.Yaw,0.f));
			if (FDinoCapture::IsCapturing() && P.Species!=EDinoSpecies::Rifle)
				Pawn->SetActorHiddenInGame(true);
		}
		break;
	}
}

bool ADinoGameMode::BeginSet()
{
	FString Name; if (!FParse::Value(FCommandLine::Get(), TEXT("-Set="), Name) || Name.IsEmpty()) return false;
	return PlaySet(Name);
}

static FAutoConsoleCommandWithWorldAndArgs CPlaySet(TEXT("dino.Set"), TEXT("dino.Set name: a staged scene of Content/Data/sets.json"), FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* W)
	{ if (ADinoGameMode* G = W ? W->GetAuthGameMode<ADinoGameMode>() : nullptr; G && A.Num()) G->PlaySet(A[0]); }));

/** "clear": [[x, y, r, "type"]] takes trees, logs, rocks away; "forest": "Data/hero/x.dfor" brings more (Scripts/hero/objects.py); "cover": [[x, y, r, amount, "kind|kind"]] small plants;
 *  "tracks": [{"species","pos","yaw","length" cm,"depth" cm,"left","water" 0..1,"wear" 0..1}]; "mud": [[x, y, strength 0..1, half size m]]; "fires": [{"pos":[x,y],"z" m,"strength","radius" cm,"light" cd}]; "surface": {"wetness","puddles"}; "cmd": [console lines] */
void ADinoGameMode::DressSet(const FJsonObject& J)
{
	const TArray<TSharedPtr<FJsonValue>>* A = nullptr; FString S; double V = 0;
	auto Num = [](const TArray<TSharedPtr<FJsonValue>>& X, int32 i, double D) { return X.IsValidIndex(i) && X[i]->Type == EJson::Number ? X[i]->AsNumber() : D; };
	auto Text = [](const TArray<TSharedPtr<FJsonValue>>& X, int32 i) { return X.IsValidIndex(i) && X[i]->Type == EJson::String ? X[i]->AsString() : FString(); };
	ADinoForest* F = ADinoForest::Get(this);
	if (F && J.TryGetArrayField(TEXT("clear"), A)) for (const auto& Q : *A)
	{
		const auto& X = Q->AsArray(); const int32 N = F->RemoveIn(FVector2D(Num(X, 0, 0), Num(X, 1, 0)) * 100., float(Num(X, 2, 1)) * 100.f, Text(X, 3));
		UE_LOG(LogDino, Display, TEXT("[Set] %d things removed at %.1f %.1f"), N, Num(X, 0, 0), Num(X, 1, 0));
	}
	if (J.TryGetStringField(TEXT("forest"), S) && !S.IsEmpty())
	{
		SetForest = GetWorld()->SpawnActor<ADinoForest>();
		if (SetForest && SetForest->LoadList(S)) { SetForest->SetState(F ? F->GetState() : FName("leaf")); UE_LOG(LogDino, Display, TEXT("[Set] %d things from %s"), SetForest->NumInstances(), *S); }
	}
	const bool bHad = ADinoGroundCover::Spots.Num() > 0; ADinoGroundCover::Spots.Reset();
	if (J.TryGetArrayField(TEXT("cover"), A)) for (const auto& Q : *A)
	{
		const auto& X = Q->AsArray(); ADinoGroundCover::FSpot K; K.X = Num(X, 0, 0); K.Y = Num(X, 1, 0); K.R = FMath::Max(.1, Num(X, 2, 1)); K.Amount = Num(X, 3, 0); K.Kind = Text(X, 4); ADinoGroundCover::Spots.Add(K);
	}
	if (bHad || ADinoGroundCover::Spots.Num()) if (ADinoGroundCover* G = ADinoGroundCover::Get(GetWorld())) G->Reload();
	const TSharedPtr<FJsonObject>* O = nullptr;
	if (UNatureSubsystem* N = UNatureSubsystem::Get(this); N && J.TryGetObjectField(TEXT("surface"), O))
	{
		FNatureSurface K = N->GetSurface(); if ((*O)->TryGetNumberField(TEXT("wetness"), V)) K.Wetness = V; if ((*O)->TryGetNumberField(TEXT("puddles"), V)) K.Puddles = V; N->SetSurface(K);
	}
	// Old prints that already hold water and trodden mud: the decals of the track system (Fx/DinoTracks.cpp PackTrack, Refresh) with fixed values, so they look the same from the first frame.
	TArray<TPair<int32, TSharedPtr<FJsonValue>>> Marks;
	if (J.TryGetArrayField(TEXT("mud"), A)) for (const auto& Q : *A) Marks.Add({ 0, Q });
	if (J.TryGetArrayField(TEXT("tracks"), A)) for (const auto& Q : *A) Marks.Add({ 1, Q });
	if (Marks.Num())
	{
		AActor* X = GetWorld()->SpawnActor<AActor>(); USceneComponent* Root = NewObject<USceneComponent>(X, TEXT("Root")); X->SetRootComponent(Root); Root->RegisterComponent(); SetThings.Add(X);
		UMaterialInterface* TrackMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fx/Tracks/M_FxTrack.M_FxTrack")); UMaterialInterface* MudMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fx/Tracks/M_FxBeaten.M_FxBeaten"));
		const UWorldMapSubsystem* M = UWorldMapSubsystem::Get(); int32 Order = 0;
		for (const auto& Mk : Marks)
		{
			FVector P = FVector::ZeroVector; float Yaw = 0, Half = 170, Deep = 60; FLinearColor Data; UMaterialInterface* Mat = MudMat; const float Seed = FMath::Frac(.37f + .618f * Order);
			if (Mk.Key == 0)
			{	// [x, y, strength 0..1, half size m]
				const auto& C = Mk.Value->AsArray(); P = FVector(Num(C, 0, 0), Num(C, 1, 0), 0) * 100.; Half = Num(C, 3, 1.7) * 100.; Yaw = Seed * 360.f; Data = FLinearColor(float(int32(EDinoSurface::Mud)) + .02f + .96f * Seed, float(Num(C, 2, 1)), 0, 0);
			}
			else
			{
				const FJsonObject& K = *Mk.Value->AsObject(); const TArray<TSharedPtr<FJsonValue>>* C = nullptr; if (!K.TryGetArrayField(TEXT("pos"), C)) continue; P = FVector(Num(*C, 0, 0), Num(*C, 1, 0), 0) * 100.;
				static const TCHAR* Who[] = { TEXT("Triceratops"), TEXT("Parasaurolophus"), TEXT("TRex"), TEXT("Deinonychus"), TEXT("Gallimimus") }; static const int32 Pic[] = { 1, 3, 4, 5, 9 }; static const float Fill[] = { .789f, .766f, .792f, .723f, .759f };
				int32 W = 2; if (K.TryGetStringField(TEXT("species"), S)) for (int32 i = 0; i < 5; ++i) if (S.Equals(Who[i], ESearchCase::IgnoreCase)) W = i;
				double Len = 66, Cm = 9, Water = 0, Y = 0, Wear = 0; bool bLeft = false; K.TryGetNumberField(TEXT("length"), Len); K.TryGetNumberField(TEXT("depth"), Cm); K.TryGetNumberField(TEXT("water"), Water); K.TryGetNumberField(TEXT("yaw"), Y); K.TryGetNumberField(TEXT("wear"), Wear); K.TryGetBoolField(TEXT("left"), bLeft);
				Yaw = Y; Half = .5f * Len / Fill[W]; Deep = FMath::Clamp(Half * .8f, 14.f, 45.f); Mat = TrackMat;
				Data = FLinearColor(float(Pic[W] + 32 * int32(EDinoSurface::Mud) + (bLeft ? 512 : 0)) + .02f + .96f * Seed, float(Cm), float(Wear), FMath::Clamp(float(Water), 0.f, .999f));
			}
			P.Z = FDinoPlaces::GroundZ(this, FVector2D(P)); const FVector N = M && M->IsLoaded() ? M->NormalAt(FVector2D(P)) : FVector::UpVector;
			UDecalComponent* D = NewObject<UDecalComponent>(X); D->SetUsingAbsoluteLocation(true); D->SetUsingAbsoluteRotation(true); D->SetUsingAbsoluteScale(true); D->FadeScreenSize = .002f; D->SortOrder = Order++; D->DecalSize = FVector(Deep, Half, Half); D->DecalColor = Data; D->SetDecalMaterial(Mat);
			const FVector Toe = FVector::VectorPlaneProject(FRotator(0, Yaw, 0).Vector(), N).GetSafeNormal(); D->SetWorldTransform(FTransform(FRotationMatrix::MakeFromXY(-N, -Toe).ToQuat(), P)); D->RegisterComponent();
		}
	}
	if (J.TryGetArrayField(TEXT("fires"), A)) for (const auto& Q : *A)
	{
		const FJsonObject& K = *Q->AsObject(); const TArray<TSharedPtr<FJsonValue>>* P = nullptr; if (!K.TryGetArrayField(TEXT("pos"), P)) continue;
		FVector At(Num(*P, 0, 0) * 100., Num(*P, 1, 0) * 100., 0); At.Z = FDinoPlaces::GroundZ(this, FVector2D(At)) + (K.TryGetNumberField(TEXT("z"), V) ? V * 100. : 8.);
		if (ADinoFire* X = GetWorld()->SpawnActor<ADinoFire>(At, FRotator::ZeroRotator))
		{
			if (K.TryGetNumberField(TEXT("strength"), V)) X->Fire->Strength = V; if (K.TryGetNumberField(TEXT("radius"), V)) X->Fire->Radius = V; if (K.TryGetNumberField(TEXT("light"), V)) X->Fire->LightCandela = V;
			K.TryGetBoolField(TEXT("smoke"), X->Fire->bSmoke); SetThings.Add(X);
		}
	}
	if (J.TryGetArrayField(TEXT("cmd"), A)) for (const auto& Q : *A) GEngine->Exec(GetWorld(), *Q->AsString());
}

bool ADinoGameMode::PlaySet(const FString& Name)
{
	for (ADinoShowcase* X : SetAnimals) if (X) X->Destroy(); SetAnimals.Reset();
	for (AActor* X : SetThings) if (X) X->Destroy(); SetThings.Reset();
	if (SetForest) { SetForest->Destroy(); SetForest = nullptr; }
	FString Text, File; TSharedPtr<FJsonObject> All; const TSharedPtr<FJsonObject>* Found = nullptr;
	if (!FParse::Value(FCommandLine::Get(), TEXT("-SetFile="), File) || File.IsEmpty()) File = FPaths::ProjectContentDir() / TEXT("Data/sets.json");
	FFileHelper::LoadFileToString(Text, *File);
	const TSharedRef<TJsonReader<>> Rd = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Rd, All) || !All || !All->TryGetObjectField(Name, Found))
	{
		TArray<FString> Names; if (All) for (const auto& Pair : All->Values) Names.Add(FString(*Pair.Key));
		UE_LOG(LogDino, Error, TEXT("[Set] no set %s in Content/Data/sets.json (%s). Valid: %s"), *Name, *Rd->GetErrorMessage(), *FString::Join(Names, TEXT(", ")));
		return false;
	}
	const TSharedPtr<FJsonObject>& J = *Found; const FDinoSceneParams& P = FDinoSceneParams::Get(); FString S; double V = 0;
	auto Index = [&](const TCHAR* Key, auto Last) -> int32 { if (J->TryGetStringField(Key, S)) for (int32 i = 0; i <= int32(Last); ++i) if (S.Equals(LexToString(decltype(Last)(i)), ESearchCase::IgnoreCase)) return i; return -1; };
	if (UNatureSubsystem* N = UNatureSubsystem::Get(this))
	{   // what the command line says wins
		if (const int32 i = Index(TEXT("season"), EDinoSeason::Winter); i >= 0 && !P.Has(TEXT("Season"))) N->SetSeasonType(EDinoSeason(i));
		if (J->TryGetNumberField(TEXT("hour"), V) && !P.Has(TEXT("Hour"))) N->SetHour(float(V));
		if (const int32 i = Index(TEXT("weather"), EDinoWeather::Snow); i >= 0 && !P.Has(TEXT("Weather"))) N->SetWeather(EDinoWeather(i), 0.f);
		const TArray<TSharedPtr<FJsonValue>>* W = nullptr;   // "weather_mix": ["Clear", "Rain", 0.6]: sun and rain together
		if (J->TryGetArrayField(TEXT("weather_mix"), W) && W->Num() > 2 && !P.Has(TEXT("Weather")))
		{
			int32 K[2] = { 0, 0 }; for (int32 k = 0; k < 2; ++k) for (int32 i = 0; i <= int32(EDinoWeather::Snow); ++i) if ((*W)[k]->AsString().Equals(LexToString(EDinoWeather(i)), ESearchCase::IgnoreCase)) K[k] = i;
			N->SetWeatherMix(EDinoWeather(K[0]), EDinoWeather(K[1]), float((*W)[2]->AsNumber()));
		}
	}
	DressSet(*J);
	const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
	if (J->TryGetArrayField(TEXT("animals"), A))
		for (int32 i = 0; i < A->Num(); ++i) { ADinoShowcase* X = GetWorld()->SpawnActor<ADinoShowcase>(); if (X && X->BeginSet((*A)[i]->AsObject(), i)) SetAnimals.Add(X); }
	// trunks, logs and boulders are solid only round registered movers: an animal on a log needs it
	for (ADinoShowcase* X : SetAnimals) if (X->Animal()) { if (ADinoForest* F = ADinoForest::Get(this)) F->RegisterMover(X->Animal()); if (SetForest) SetForest->RegisterMover(X->Animal()); }
	UDinoCameraDirector* C = UDinoCameraDirector::Get(this);
	if (C && SetAnimals.Num()) C->SetSubject(SetAnimals[0]->Animal());
	const TSharedPtr<FJsonObject>* Cam = nullptr; const TSharedPtr<FJsonObject>* H = nullptr;
	if (J->TryGetObjectField(TEXT("hunter"), H) && Pawn && (*H)->TryGetArrayField(TEXT("pos"), A) && A->Num() > 1)
	{   // through the eyes of the hunter: {"pos":[x,y] m,"yaw","pitch","fov","stance":"stand|crouch|prone","aim":true}
		const FVector2D At((*A)[0]->AsNumber() * 100.0, (*A)[1]->AsNumber() * 100.0); double Yaw = 0, Pitch = 0;
		(*H)->TryGetNumberField(TEXT("yaw"), Yaw); (*H)->TryGetNumberField(TEXT("pitch"), Pitch);
		StartHunt();
		Pawn->PlaceAt(FVector(At.X, At.Y, FDinoPlaces::GroundZ(this, At)), float(Yaw));
		if ((*H)->TryGetNumberField(TEXT("fov"), V)) Pawn->SceneFov = float(V);
		if (AController* PC = Pawn->GetController()) PC->SetControlRotation(FRotator(Pitch, Yaw, 0));
		bool bAim = false; (*H)->TryGetBoolField(TEXT("aim"), bAim);
		Pawn->SetDriver(MakeShared<FDinoSetDriver>((*H)->TryGetStringField(TEXT("stance"), S) ? S : FString(), bAim));
	}
	else if (Pawn) { Pawn->SetControl(false); Pawn->SetActorHiddenInGame(true); }
	if (C && J->TryGetObjectField(TEXT("camera"), Cam))
	{
		FString Why; if (!C->ReadPath(*Cam, Why)) UE_LOG(LogDino, Error, TEXT("[Set] camera of %s: %s"), *Name, *Why);
		if (!P.Has(TEXT("Camera"))) C->SetMode(EDinoCamera::Free);
	}
	UE_LOG(LogDino, Display, TEXT("[Set] %s: %d animals"), *Name, SetAnimals.Num());
	return true;
}

void ADinoGameMode::StartHunt()
{
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	UDinoUISubsystem* UI = UDinoUISubsystem::Get(this);
	const bool bPerson = P.Scene == EDinoScene::None;
	if (Pawn)
	{
		if (bPerson && !bHuntStarted)
			if (ADinoCamp* C = ADinoCamp::Find(GetWorld(), true)) { const FTransform T = C->WakeSpot(); Pawn->PlaceAt(T.GetLocation(), float(T.Rotator().Yaw)); Pawn->CampFeet = T.GetLocation(); Pawn->CampYaw = float(T.Rotator().Yaw); }
		Pawn->SetActorHiddenInGame(false);
		Pawn->SetControl(true);
		if ((P.AutoPlay != EDinoAutoPlay::None || P.Camera==EDinoCamera::Scope) && !Pawn->GetDriver()) Pawn->SetDriver(MakeShared<FHunterAutopilot>(P.AutoPlay));
	}
	if (UI) UI->StartHunt(bPerson && !bHuntStarted);
	bHuntStarted = true;
}

void ADinoGameMode::QuitToTitle()
{
	if (Pawn) Pawn->SetControl(false);
	if (UDinoUISubsystem* UI = UDinoUISubsystem::Get(this)) UI->ShowTitle();
}

/** -Scene=Timelapse: a whole day (default) or, with -Lapse=Seasons, the year at one hour. */
void ADinoGameMode::LapseTick(float Dt)
{
	if (Stage != EStage::Running) return;
	UNatureSubsystem* N = UNatureSubsystem::Get(this);
	if (!N) return;
	const FDinoSceneParams& P = FDinoSceneParams::Get();
	const float Total = P.Seconds > 1.f ? P.Seconds : 30.f;
	FString Kind; FParse::Value(FCommandLine::Get(), TEXT("Lapse="), Kind);
	const bool bYear = Kind.StartsWith(TEXT("Season")) || Kind.StartsWith(TEXT("Year"));
	if (LapseT == 0.f)
	{
		if (bYear) N->StartTimelapse(N->GetHour() + .06f, P.Weather, N->GetSeason() + 3.97f, Total, 0);   // the hour stands, the year goes round
		else N->StartTimelapse(N->GetHour(), P.Weather, -1.f, Total, 0);
		FDinoEvents::Add(TEXT("timelapse"), this, FVector::ZeroVector, bYear ? TEXT("{\"kind\":\"year\"}") : TEXT("{\"kind\":\"day\"}"));
	}
	LapseT += Dt;
}
