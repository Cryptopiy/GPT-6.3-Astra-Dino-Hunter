#include "UI/DinoUI.h"
#include "Capture/DinoEvents.h"
#include "UI/DinoRoot.h"
#include "UI/DinoUIText.h"
#include "UI/DinoUISettings.h"
#include "UI/DinoJournal.h"
#include "UI/DinoTrophyView.h"
#include "Camp/DinoCamp.h"
#include "DinoHunterModule.h"
#include "Capture/DinoSceneParams.h"
#include "Dino/Dinosaur.h"
#include "Fx/DinoTracks.h"
#include "Sound/DinoSound.h"
#include "Core/DinoStimulus.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/AudioComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "UObject/UObjectGlobals.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SWeakWidget.h"
#include "Misc/App.h"
#include "Misc/FileHelper.h"
#include "InputCoreTypes.h"
#include "UnrealClient.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#if __has_include("Hunter/HunterPawn.h")
#include "Hunter/HunterPawn.h"
#define DINO_HAS_HUNTER 1
#else
#define DINO_HAS_HUNTER 0
#endif
#if __has_include("Nature/NatureSubsystem.h")
#include "Nature/NatureSubsystem.h"
#define DINO_HAS_NATURE 1
#else
#define DINO_HAS_NATURE 0
#endif

#if __has_include("MoviePlayer.h")
#include "MoviePlayer.h"
static void PrepareLoadingPicture(const FString&)
{
	if (IsRunningCommandlet() || GIsEditor || !FSlateApplication::IsInitialized() || !IsMoviePlayerEnabled()) return;
	FLoadingScreenAttributes A; A.bAutoCompleteWhenLoadingCompletes = true; A.MinimumLoadingScreenDisplayTime = -1.f;
	A.WidgetLoadingScreen = SNew(SDinoLoading, FDinoUIStyle::Get().Brush(TEXT("T_UI_Loading")), FDinoText::Get(FString::Printf(TEXT("load.%d"), 1 + int32(FPlatformTime::Cycles() / 7 % 5))));
	GetMoviePlayer()->SetupLoadingScreen(A);
}
#else
static void PrepareLoadingPicture(const FString&) {}
#endif

UDinoUISubsystem* UDinoUISubsystem::Get(const UObject* Ctx)
{
	const UWorld* W = GEngine ? GEngine->GetWorldFromContextObject(Ctx, EGetWorldErrorMode::ReturnNull) : nullptr;
	const UGameInstance* G = W ? W->GetGameInstance() : nullptr;
	return G ? G->GetSubsystem<UDinoUISubsystem>() : nullptr;
}
FString UDinoUISubsystem::Text(const TCHAR* Key) { return FDinoText::Get(Key); }
FString UDinoUISubsystem::Text(const TCHAR* Key, std::initializer_list<FString> A) { return FDinoText::Fmt(Key, A); }
bool UDinoUISubsystem::IsEnglish() { return FDinoText::IsEnglish(); }
UWorld* UDinoUISubsystem::GetTickableGameObjectWorld() const { return GetGameInstance() ? GetGameInstance()->GetWorld() : nullptr; }
APlayerController* UDinoUISubsystem::PC() const { UWorld* W = GetTickableGameObjectWorld(); return W ? W->GetFirstPlayerController() : nullptr; }
bool UDinoUISubsystem::Hud() const { return FDinoSceneParams::Get().bHUD; }

void UDinoUISubsystem::Initialize(FSubsystemCollectionBase& C)
{
	Super::Initialize(C);
	FDinoSettings::Get().Load();
	GAreScreenMessagesEnabled = false;      // engine warnings in red never belong into the picture (they stay in the log)
	if (!FDinoSceneParams::Get().IsCapturing()) { FCoreUObjectDelegates::PreLoadMap.AddStatic(&PrepareLoadingPicture); PrepareLoadingPicture(FString()); }
	Journal = NewObject<UDinoJournal>(this); Journal->Load();
	// tests: -UiTrophies=3 fills the first pages with believable values (never saved)
	int32 N = 0; if (FParse::Value(FCommandLine::Get(), TEXT("-UiTrophies="), N) && N > 0)
	{
		Journal->bCanSave = false; Journal->Data->Trophies.Reset();
		const float Kg[] = { 7240, 3150, 7680, 78, 412, 5930, 446 }, D[] = { 143, 212, 96, 41, 178, 118, 236 }, Sc[] = { 84, 71, 96, 58, 66, 79, 47 }, Hr[] = { 17.35f, 6.2f, 22.7f, 5.1f, 8.4f, 13.1f, 11.6f }, Le[] = { 9.1f, 8.6f, 12.7f, 3.3f, 4.6f, 7.2f, 5.7f };
		const TCHAR* Pl[] = { TEXT("place.River"), TEXT("place.Lake"), TEXT("place.OldForest"), TEXT("place.OldForest"), TEXT("place.AspenSlope"), TEXT("place.Ledges"), TEXT("place.Meadow") };
		const TCHAR* Ag[] = { TEXT("old"), TEXT("adult"), TEXT("old"), TEXT("subadult"), TEXT("adult"), TEXT("adult"), TEXT("adult") }; const TCHAR* Co[] = { TEXT("normal"), TEXT("pale"), TEXT("rare"), TEXT("dark"), TEXT("normal"), TEXT("normal"), TEXT("normal") };
		for (int32 i = 0; i < FMath::Min(N, 7); ++i) { FDinoTrophy T; T.Species = EDinoSpecies(i); T.MassKg = Kg[i]; T.LengthM = Le[i]; T.DistanceM = D[i]; T.Score = Sc[i]; T.Hour = Hr[i]; T.Season = float(i % 4) + 0.5f; T.Shots = 1 + (i % 3); T.Sex = i % 3 == 1 ? TEXT("female") : TEXT("male"); T.Age = Ag[i]; T.Coat = Co[i]; T.Place = FDinoText::Get(Pl[i]); Journal->Data->Trophies.Add(T); }
	}
	FString F; if (FParse::Value(FCommandLine::Get(), TEXT("-UiScript="), F, false))
	{
		// "title;wait 2;shot Work/ui/x.png;key Down;quit"
		FString J; if (F.StartsWith(TEXT("@"))) { FFileHelper::LoadFileToString(J, *F.Mid(1)); F = J.Replace(TEXT("\r"), TEXT("")).Replace(TEXT("\n"), TEXT(";")); }
		TArray<FString> L; F.ParseIntoArray(L, TEXT(";"));
		for (FString& S : L) { S.TrimStartAndEndInline(); FStep E; if (!S.Split(TEXT(" "), &E.Cmd, &E.Arg)) E.Cmd = S; E.Cmd.ToLowerInline(); if (!E.Cmd.IsEmpty() && !E.Cmd.StartsWith(TEXT("#"))) Test.Add(E); }
		bTest = Test.Num() > 0;
	}
}
void UDinoUISubsystem::Deinitialize()
{
	if (Root && GEngine && GEngine->GameViewport) GEngine->GameViewport->RemoveViewportWidgetContent(Root.ToSharedRef());
	Root.Reset(); FDinoUIStyle::Shutdown();
	Super::Deinitialize();
}

void UDinoUISubsystem::Sound(const TCHAR* Name, float Volume) { if (UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(GetTickableGameObjectWorld())) S->Play2D(Name, Volume); }

// ------------------------------------------------------------------------------------------------ binding to the world and the pawn
void UDinoUISubsystem::Bind()
{
	UWorld* W = GetTickableGameObjectWorld();
	if (!Root && GEngine && GEngine->GameViewport && FSlateApplication::IsInitialized())
	{
		Root = SNew(SDinoRoot, this);
		GEngine->GameViewport->AddViewportWidgetContent(Root.ToSharedRef(), 50);
	}
	if (BoundWorld.Get() != W)
	{
		BoundWorld = W; BoundPawn = nullptr; Cam = nullptr; Trophy = nullptr; Screen = EDinoScreen::None; Stack.Reset(); View = EView::None; bResting = bOpening = bHunting = false;
		if (W) FDinoSettings::Get().Apply(W, true);
	}
#if DINO_HAS_HUNTER
	APlayerController* C = PC(); ADinoHunterPawn* H = C ? Cast<ADinoHunterPawn>(C->GetPawn()) : nullptr;
	if (H && BoundPawn.Get() != H)
	{
		BoundPawn = H;
		if (ADinoCamp* Camp = ADinoCamp::Find(W, false)) { const FTransform T = Camp->WakeSpot(); H->CampFeet = T.GetLocation(); H->CampYaw = float(T.Rotator().Yaw); }
		H->OnJournal.AddWeakLambda(this, [this] { ToggleJournal(); });
		H->OnMenu.AddWeakLambda(this, [this] { TogglePause(); });
		H->OnHints.AddWeakLambda(this, [this] { ToggleHints(); });
		H->OnExamine.AddWeakLambda(this, [this](const FHunterExamine&) { Examine(); });
		H->OnWoke.AddWeakLambda(this, [this] { WakeInCamp(); });
		H->OnWindTest.AddWeakLambda(this, [this] { if (UWorld* W2 = GetTickableGameObjectWorld()) if (UDinoStimulusSubsystem* S = UDinoStimulusSubsystem::Get(W2)) if (APlayerController* P = PC()) ShowWind(S->WindAt(P->PlayerCameraManager ? P->PlayerCameraManager->GetCameraLocation() : FVector::ZeroVector)); });
		if (BlocksInput()) H->SetControl(false);
	}
#endif
}

bool UDinoUISubsystem::BlocksInput() const { return (Screen != EDinoScreen::None && Screen != EDinoScreen::Loading) || bResting || bOpening; }

void UDinoUISubsystem::TakeInput(bool bUI)
{
	APlayerController* C = PC(); if (!C || !Root) return;
#if DINO_HAS_HUNTER
	if (ADinoHunterPawn* H = Cast<ADinoHunterPawn>(C->GetPawn())) H->SetControl(!bUI);
#endif
	if (bUI)
	{
		FInputModeUIOnly M; M.SetWidgetToFocus(Root); M.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock); C->SetInputMode(M); C->FlushPressedKeys();
		C->SetShowMouseCursor(!bResting && !bOpening);
	}
	else { C->SetInputMode(FInputModeGameOnly()); C->SetShowMouseCursor(false); }
}

// ------------------------------------------------------------------------------------------------ screens
void UDinoUISubsystem::EnterScreen(EDinoScreen S, bool bPush)
{
	if (Screen != EDinoScreen::None) LastFocus.Add(Screen, Focus);
	if (bPush && Screen != EDinoScreen::None) Stack.Push(Screen);
	const EDinoScreen Old = Screen; Screen = S; ScreenT = 0; HotOver = -1; DragItem = -1;
	Focus = LastFocus.FindRef(S); FMemory::Memzero(FocusEase); if (Focus >= 0 && Focus < 16) FocusEase[Focus] = 1.f;
	if (S == EDinoScreen::None) { Stack.Reset(); Focus = 0; }
	UWorld* W = GetTickableGameObjectWorld();
	const bool bPauseWorld = S == EDinoScreen::Pause || ((S == EDinoScreen::Settings || S == EDinoScreen::Controls) && Stack.Contains(EDinoScreen::Pause)) || (S == EDinoScreen::Journal && Stack.Contains(EDinoScreen::Pause));
	if (W && UGameplayStatics::IsGamePaused(W) != bPauseWorld && PC()) UGameplayStatics::SetGamePaused(W, bPauseWorld);
	if ((Old == EDinoScreen::None) != (S == EDinoScreen::None)) TakeInput(BlocksInput());
	OnScreen.Broadcast(S);
}
void UDinoUISubsystem::OpenScreen(EDinoScreen S)
{
	switch (S)
	{
	case EDinoScreen::Title: ShowTitle(); break;
	case EDinoScreen::Journal: OpenJournal(); break;
	case EDinoScreen::Rest: OpenRest(); break;
	case EDinoScreen::Loading: ShowLoading(true); break;
	default: EnterScreen(S, true);
	}
}
void UDinoUISubsystem::Back()
{
	if (Screen == EDinoScreen::None || Screen == EDinoScreen::Title) return;
	if (Screen == EDinoScreen::Settings) { FDinoSettings::Get().Save(); FDinoSettings::Get().Apply(GetTickableGameObjectWorld(), true); }
	if (Screen == EDinoScreen::Journal)
	{
		Sound(TEXT("journal_close")); Fill = -1; FlipTo = -1;
		if (Trophy) { Trophy->End(); Trophy->Destroy(); Trophy = nullptr; }
	}
	else Sound(TEXT("ui_back"));
	if (Screen == EDinoScreen::Trophy) { if (Trophy) { Trophy->End(); Trophy->Destroy(); Trophy = nullptr; } }
	const EDinoScreen To = Stack.Num() ? Stack.Pop() : EDinoScreen::None;
	EnterScreen(To, false);
	if (To == EDinoScreen::Title) SetView(EView::Title, 1.4f);
	else if (To == EDinoScreen::None || To == EDinoScreen::Pause) SetView(EView::None, 0.9f);
}
void UDinoUISubsystem::ShowTitle()
{
	Bind();
	ADinoCamp::Find(GetTickableGameObjectWorld());
	bOpening = bResting = false; Note = FNote(); Hints.Reset(); Stack.Reset(); Screen = EDinoScreen::None;
	EnterScreen(EDinoScreen::Title, false); SetView(EView::Title, 0.f);
	FadeA = 1.f; Fade(0.f, 2.5f);
}
void UDinoUISubsystem::StartHunt(bool bOpen)
{
	Bind(); bHunting = true; Stack.Reset(); EnterScreen(EDinoScreen::None, false);
	if (bOpen) { bOpening = true; OpeningT = 0; TakeInput(true); SetView(EView::Opening, 1.6f); }
	else { SetView(EView::None, 1.6f); HintOnce(TEXT("move"), 7.f); }
	if (Journal && Journal->Data && bOpen) { Journal->Data->bOpeningSeen = true; Journal->Save(); }
}
void UDinoUISubsystem::ToggleJournal() { if (Screen == EDinoScreen::Journal) Back(); else if (Screen == EDinoScreen::None && !BlocksInput()) OpenJournal(); }
void UDinoUISubsystem::TogglePause() { if (Screen == EDinoScreen::None && !bResting) { if (bOpening) { OpeningT = FMath::Max(OpeningT, ADinoCamp::OpeningSeconds); return; } EnterScreen(EDinoScreen::Pause, false); Sound(TEXT("ui_select")); } else if (Screen == EDinoScreen::Pause) Back(); }
void UDinoUISubsystem::ToggleHints() { bKeyList = !bKeyList; }
void UDinoUISubsystem::Fade(float To, float Sec) { FadeTo = To; FadeSpeed = Sec > 0.01f ? FMath::Abs(To - FadeA) / Sec : 1000.f; if (Sec <= 0.01f) FadeA = To; }
void UDinoUISubsystem::ShowLoading(bool b) { if (b) { LoadA = 1.f; LoadHold = 1e9f; LoadTip = int32(FPlatformTime::Cycles() % 5); } else LoadHold = 0.f; }
void UDinoUISubsystem::WakeInCamp() { Note.Head = FDinoText::Get(TEXT("wake.1")); Note.Body.Reset(); Note.T = -3.5f; Note.Len = 6.f; }

void UDinoUISubsystem::OpenJournal(int32 Page)
{
	Bind(); if (Page >= 0) Spread = FMath::Clamp(Page, 0, UDinoJournal::NumSpreads - 1);
	FlipTo = -1; Fill = -1; bFillWaits = false; PencilT = 0;
	// close to the table the real book is used
	bBook3D = false; APlayerController* C = PC(); ADinoCamp* Camp = ADinoCamp::Find(GetTickableGameObjectWorld(), false);
	if (Camp && C && Screen != EDinoScreen::Pause && Screen != EDinoScreen::Trophy)
	{
		const FVector Eye = C->PlayerCameraManager ? C->PlayerCameraManager->GetCameraLocation() : FVector::ZeroVector;
		bBook3D = Screen == EDinoScreen::Title || FVector::Dist(Eye, Camp->BookLocation()) < 320.0;
	}
	BookOpen = 0; EnterScreen(EDinoScreen::Journal, Screen != EDinoScreen::Trophy);
	Sound(TEXT("journal_open"));
	if (bBook3D) SetView(EView::Book, 1.5f);
}
void UDinoUISubsystem::OpenRest()
{
	Bind();
#if DINO_HAS_NATURE
	if (UNatureSubsystem* N = UNatureSubsystem::Get(GetTickableGameObjectWorld())) { RestHour = FMath::RoundToFloat(N->GetHour() * 2.f) / 2.f; RestWeather = int32(N->GetWeather()); RestSeason = int32(N->GetSeasonType()); }
#endif
	EnterScreen(EDinoScreen::Rest, true); SetView(EView::Fire, 1.8f); Sound(TEXT("ui_select"));
}
void UDinoUISubsystem::StartRest()
{
	bResting = true; RestT = 0; Stack.Reset(); Screen = EDinoScreen::None; TakeInput(true); Sound(TEXT("ui_select"));
#if DINO_HAS_NATURE
	if (UNatureSubsystem* N = UNatureSubsystem::Get(GetTickableGameObjectWorld())) N->StartTimelapse(RestHour, EDinoWeather(RestWeather), UNatureSubsystem::SeasonCentre(EDinoSeason(RestSeason)), 14.f, 0);
#endif
}

// ------------------------------------------------------------------------------------------------ menu items
void UDinoUISubsystem::Items(EDinoScreen S, TArray<FItem>& Out)
{
	FDinoSettings& O = FDinoSettings::Get(); UWorld* W = GetTickableGameObjectWorld();
	auto Item = [&Out](const TCHAR* K, TFunction<void()> F) { FItem I; I.Label = FDinoText::Get(K); I.Act = MoveTemp(F); Out.Add(MoveTemp(I)); };
	auto Pick = [&Out](const TCHAR* K, const FString& V, TFunction<void(int32)> F) { FItem I; I.Label = FDinoText::Get(K); I.Value = V; I.Step = MoveTemp(F); Out.Add(MoveTemp(I)); };
	auto Slide = [&Out](const TCHAR* K, const FString& V, float P, float StepBy, TFunction<void(float)> F) { FItem I; I.Label = FDinoText::Get(K); I.Value = V; I.Slide = P; I.Set = F; I.Step = [F, P, StepBy](int32 D) { F(FMath::Clamp(P + D * StepBy, 0.f, 1.f)); }; Out.Add(MoveTemp(I)); };
	auto YesNo = [&Pick, W](const TCHAR* K, bool& B) { bool* P = &B; Pick(K, FDinoText::Get(B ? TEXT("on") : TEXT("off")), [P, W](int32) { *P = !*P; FDinoSettings::Get().Apply(W, false); }); };
	switch (S)
	{
	case EDinoScreen::Title:
		Item(bHunting ? TEXT("menu.continue") : TEXT("menu.hunt"), [this] { Sound(TEXT("ui_select")); if (OnStartHunt.IsBound()) OnStartHunt.Broadcast(); else StartHunt(!(Journal && Journal->Data && Journal->Data->bOpeningSeen)); });
		Item(TEXT("menu.journal"), [this] { OpenJournal(0); });
		Item(TEXT("menu.settings"), [this] { Sound(TEXT("ui_select")); EnterScreen(EDinoScreen::Settings, true); });
		Item(TEXT("menu.controls"), [this] { Sound(TEXT("ui_select")); EnterScreen(EDinoScreen::Controls, true); });
		Item(TEXT("menu.quit"), [this] { UKismetSystemLibrary::QuitGame(this, PC(), EQuitPreference::Quit, false); });
		break;
	case EDinoScreen::Pause:
		Item(TEXT("menu.resume"), [this] { Back(); });
		Item(TEXT("menu.journal"), [this] { OpenJournal(); });
		Item(TEXT("menu.settings"), [this] { Sound(TEXT("ui_select")); EnterScreen(EDinoScreen::Settings, true); });
		Item(TEXT("menu.controls"), [this] { Sound(TEXT("ui_select")); EnterScreen(EDinoScreen::Controls, true); });
		Item(TEXT("menu.totitle"), [this] { Sound(TEXT("ui_back")); if (UWorld* W2 = GetTickableGameObjectWorld()) UGameplayStatics::SetGamePaused(W2, false); if (OnQuitToTitle.IsBound()) OnQuitToTitle.Broadcast(); else ShowTitle(); });
		Item(TEXT("menu.todesktop"), [this] { UKismetSystemLibrary::QuitGame(this, PC(), EQuitPreference::Quit, false); });
		break;
	case EDinoScreen::Settings:
		Pick(TEXT("set.quality"), FDinoText::Get(FString::Printf(TEXT("set.q%d"), O.Quality)), [&O](int32 D) { O.Quality = (O.Quality + D + 4) % 4; });
		Slide(TEXT("set.scale"), FString::Printf(TEXT("%d %%"), FMath::RoundToInt(O.Scale * 100)), (O.Scale - 0.5f) / 0.5f, 0.1f, [&O](float V) { O.Scale = 0.5f + 0.5f * FMath::RoundToFloat(V * 10.f) / 10.f; });
		Pick(TEXT("set.window"), FDinoText::Get(O.bFullscreen ? TEXT("set.full") : TEXT("set.wind")), [&O](int32) { O.bFullscreen = !O.bFullscreen; });
		Slide(TEXT("set.volume"), FString::Printf(TEXT("%d %%"), FMath::RoundToInt(O.Volume * 100)), O.Volume, 0.05f, [&O, W](float V) { O.Volume = FMath::RoundToFloat(V * 20.f) / 20.f; O.Apply(W, false); });
		Slide(TEXT("set.sens"), FDinoText::Number(O.Sensitivity, 1), (O.Sensitivity - 0.2f) / 1.8f, 1.f / 18.f, [&O, W](float V) { O.Sensitivity = 0.2f + FMath::RoundToFloat(V * 18.f) / 10.f; O.Apply(W, false); });
		Slide(TEXT("set.sens2"), FDinoText::Number(O.ScopeSensitivity, 1), (O.ScopeSensitivity - 0.2f) / 1.8f, 1.f / 18.f, [&O, W](float V) { O.ScopeSensitivity = 0.2f + FMath::RoundToFloat(V * 18.f) / 10.f; O.Apply(W, false); });
		YesNo(TEXT("set.invert"), O.bInvert); YesNo(TEXT("set.bullet"), O.bBulletCamera); YesNo(TEXT("set.hints"), O.bHints); YesNo(TEXT("set.ammo"), O.bAmmo);
		Pick(TEXT("set.lang"), FDinoText::Get(O.bEnglish ? TEXT("set.english") : TEXT("set.russian")), [&O, W](int32) { O.bEnglish = !O.bEnglish; O.Apply(W, false); });
		Item(TEXT("menu.back"), [this] { Back(); });
		break;
	case EDinoScreen::Controls: Item(TEXT("menu.back"), [this] { Back(); }); break;
	case EDinoScreen::Rest:
		Slide(TEXT("rest.hour"), FDinoText::Clock(RestHour), RestHour / 23.5f, 1.f / 47.f, [this](float V) { RestHour = FMath::RoundToFloat(V * 47.f) / 2.f; });
		Pick(TEXT("rest.weather"), FDinoText::Get(FString::Printf(TEXT("weather.%d"), RestWeather)), [this](int32 D) { RestWeather = (RestWeather + D + 5) % 5; });
		Pick(TEXT("rest.season"), FDinoText::Get(FString::Printf(TEXT("season.%d"), RestSeason)), [this](int32 D) { RestSeason = (RestSeason + D + 4) % 4; });
		Item(TEXT("rest.go"), [this] { StartRest(); });
		Item(TEXT("menu.back"), [this] { Back(); });
		break;
	case EDinoScreen::Trophy:
		if (Trophy && Trophy->NumShots() > 1) Item(TEXT("tv.next"), [this] { TrophyShot = (TrophyShot + 1) % Trophy->NumShots(); Trophy->ShowShot(TrophyShot); Sound(TEXT("ui_move")); });
		Item(bTrophySaved ? TEXT("tv.done") : TEXT("tv.write"), [this]
		{
			if (bTrophySaved) { Back(); return; }
			ADinosaur* A = Target.Animal.Get(); if (!A) { Back(); return; }
			const FDinoTrophy T = MakeTrophy(A); A->Tags.AddUnique(TEXT("InJournal")); AddTrophy(T, true);
		});
		break;
	default: break;
	}
}
void UDinoUISubsystem::SetFocus(int32 I, bool bSound)
{
	TArray<FItem> L; Items(Screen, L); if (!L.Num()) return;
	I = (I % L.Num() + L.Num()) % L.Num(); if (I == Focus) return;
	Focus = I; if (bSound) Sound(TEXT("ui_move"), 0.8f);
}
void UDinoUISubsystem::Activate(int32 I)
{
	TArray<FItem> L; Items(Screen, L); if (!L.IsValidIndex(I)) return;
	if (L[I].Act) L[I].Act(); else if (L[I].Step) { L[I].Step(1); Sound(TEXT("ui_mark"), 0.8f); }
}
void UDinoUISubsystem::Change(int32 I, int32 D)
{
	TArray<FItem> L; Items(Screen, L); if (L.IsValidIndex(I) && L[I].Step) { L[I].Step(D); Sound(TEXT("ui_mark"), 0.8f); }
}

// ------------------------------------------------------------------------------------------------ keys and mouse
bool UDinoUISubsystem::KeyDown(const FKey& K)
{
	if (bOpening) { if (K == EKeys::Escape || K == EKeys::SpaceBar || K == EKeys::Enter || K == EKeys::LeftMouseButton) OpeningT = FMath::Max(OpeningT, ADinoCamp::OpeningSeconds); return true; }
	if (bResting) return true;
	if (Screen == EDinoScreen::None) return false;
	if (Screen == EDinoScreen::Journal)
	{
		if (K == EKeys::Escape || K == EKeys::J || K == EKeys::RightMouseButton) { if (Fill >= 0 && Fill < UDinoJournal::FillSeconds) Fill = UDinoJournal::FillSeconds; else Back(); return true; }
		if (K == EKeys::Right || K == EKeys::D || K == EKeys::PageDown || K == EKeys::SpaceBar) Turn(Spread + 1);
		if (K == EKeys::Left || K == EKeys::A || K == EKeys::PageUp) Turn(Spread - 1);
		if (K == EKeys::Home || K == EKeys::Up || K == EKeys::W) Turn(0);
		return true;
	}
	if (K == EKeys::Escape) { if (Screen == EDinoScreen::Pause) Back(); else Back(); return true; }
	if (K == EKeys::E && Screen == EDinoScreen::Trophy) { TArray<FItem> L; Items(Screen, L); Activate(L.Num() - 1); return true; }
	if (K == EKeys::Up || K == EKeys::W) SetFocus(Focus - 1);
	else if (K == EKeys::Down || K == EKeys::S) SetFocus(Focus + 1);
	else if (K == EKeys::Left || K == EKeys::A) Change(Focus, -1);
	else if (K == EKeys::Right || K == EKeys::D) Change(Focus, 1);
	else if (K == EKeys::Enter || K == EKeys::SpaceBar || K == EKeys::E) Activate(Focus);
	return true;
}
// hot areas: item index; 100+i the slider of item i; 200+i / 300+i its left and right arrows; 1000.. journal
void UDinoUISubsystem::MouseMove(const FVector2D& D)
{
	if (DragItem >= 0)
	{
		TArray<FItem> L; Items(Screen, L);
		for (const FDinoHot& H : Hots) if (H.Id == 100 + DragItem && L.IsValidIndex(DragItem) && L[DragItem].Set) L[DragItem].Set(FMath::Clamp((float(D.X) - H.Rect.Left) / (H.Rect.Right - H.Rect.Left), 0.f, 1.f));
		return;
	}
	HotOver = -1;
	for (const FDinoHot& H : Hots) if (H.Rect.ContainsPoint(D)) HotOver = H.Id;
	if (HotOver >= 0 && HotOver < 400 && Screen != EDinoScreen::Journal) SetFocus(HotOver % 100);
}
bool UDinoUISubsystem::MouseDown(const FVector2D& D)
{
	if (bOpening) return KeyDown(EKeys::LeftMouseButton);
	if (Screen == EDinoScreen::None) return false;
	MouseMove(D); const int32 H = HotOver;
	if (Screen == EDinoScreen::Journal)
	{
		if (H == 1000) Turn(Spread - 1); else if (H == 1001) Turn(Spread + 1); else if (H >= 1010) Turn(H - 1010 + 1);
		return true;
	}
	if (H < 0) return true;
	if (H >= 300) Change(H - 300, 1); else if (H >= 200) Change(H - 200, -1); else if (H >= 100) { DragItem = H - 100; MouseMove(D); } else Activate(H);
	return true;
}
void UDinoUISubsystem::MouseUp() { if (DragItem >= 0) Sound(TEXT("ui_mark"), 0.8f); DragItem = -1; }
bool UDinoUISubsystem::Wheel(float D)
{
	if (Screen == EDinoScreen::Journal) { Turn(Spread + (D < 0 ? 1 : -1)); return true; }
	if (Screen != EDinoScreen::None) { SetFocus(Focus + (D < 0 ? 1 : -1)); return true; }
	return false;
}

// ------------------------------------------------------------------------------------------------ journal
void UDinoUISubsystem::Turn(int32 To)
{
	if (FlipTo >= 0 || To == Spread || To < 0 || To >= UDinoJournal::NumSpreads || BookOpen < 0.95f) return;
	if (Fill >= 0 && Fill < UDinoJournal::FillSeconds) { Fill = UDinoJournal::FillSeconds; return; }
	Fill = -1; FlipTo = To; FlipT = 0; Sound(TEXT("journal_page"));
}
void UDinoUISubsystem::TickJournal(float Dt)
{
	ADinoCamp* Camp = ADinoCamp::Find(GetTickableGameObjectWorld(), false);
	const bool bOn = Screen == EDinoScreen::Journal || (Screen == EDinoScreen::Settings && false);
	BookOpen = FMath::Clamp(BookOpen + (bOn ? Dt / (bBook3D ? 1.35f : 0.55f) * (bBook3D && ScreenT < 0.45f ? 0.f : 1.f) : -Dt / 0.8f), 0.f, 1.f);
	if (bOn)
	{
		if (FlipTo >= 0) { FlipT += Dt / 0.78f; if (FlipT >= 1.f) { Spread = FlipTo; FlipTo = -1; FlipT = 0; } }
		if (bFillWaits && BookOpen >= 1.f && ScreenT > 1.2f) { bFillWaits = false; Fill = 0; }
		if (Fill >= 0 && Fill < UDinoJournal::FillSeconds) { Fill += Dt; PencilT -= Dt; if (PencilT <= 0 && Fill < UDinoJournal::FillSeconds - 1.f) { Sound(TEXT("journal_pencil")); PencilT = 0.75f; } }
	}
	if (Camp && (bBook3D || BookOpen > 0.f))
	{
		if (BookOpen > 0.f && bBook3D && Journal)
		{
			const float E = BookOpen * BookOpen * (3 - 2 * BookOpen);
			if (FlipTo >= 0)
			{
				// forward: the leaf goes right to left, its front is the old right page, its back the new left page
				const bool bFwd = FlipTo > Spread; UTextureRenderTarget2D* Old = Journal->Render(Spread, -1, 0); UTextureRenderTarget2D* New = Journal->Render(FlipTo, -1, 1);
				const float F = FlipT * FlipT * (3 - 2 * FlipT);
				if (bFwd) Camp->SetPages(New, Old); else Camp->SetPages(Old, New);
				Camp->SetBook(E, bFwd ? F : 1.f - F);
			}
			else { UTextureRenderTarget2D* R = Journal->Render(Spread, Fill, 0); Camp->SetPages(R, R); Camp->SetBook(E); }
		}
		else { Camp->SetBook(0.f); if (!bOn) bBook3D = false; }
	}
}

// ------------------------------------------------------------------------------------------------ trophies
void UDinoUISubsystem::ExamineTrophy(ADinosaur* A)
{
	UWorld* W = GetTickableGameObjectWorld(); if (!A || !W || Screen != EDinoScreen::None) return;
	Bind(); Target.Kind = FDinoExamineTarget::Prey; Target.Animal = A; TrophyShot = 0; bTrophySaved = A->ActorHasTag(TEXT("InJournal"));
	Trophy = W->SpawnActor<ADinoTrophyView>();
	Focus = 0; EnterScreen(EDinoScreen::Trophy, false);
	SetView(EView::Trophy, 2.2f);       // makes the camera
	if (Trophy) Trophy->Begin(A, Cam);
	FDinoEvents::Add(TEXT("examine"), A, A->GetActorLocation(), FString::Printf(
		TEXT("{\"id\":%d,\"hits\":%d}"), A->Who.Id, A->Shots().Num()));
	Sound(TEXT("ui_select"));
}
FDinoTrophy UDinoUISubsystem::MakeTrophy(ADinosaur* A) const
{
	FDinoTrophy T; const FDinoIndividual& I = A->Who;
#if __has_include("Dino/DinoBodyModel.h")
	T = A->MakeTrophy();
#else
	T.Species = I.Species; T.MassKg = I.MassKg; T.LengthM = FDinoText::ModelLength(I.Species) * I.Size; T.Hits = A->Shots(); T.Shots = T.Hits.Num(); if (T.Shots) T.DistanceM = T.Hits.Last().Distance;
	T.Sex = I.bMale ? TEXT("male") : TEXT("female"); T.Age = I.Age < 0.5f ? TEXT("calf") : I.Age < 0.9f ? TEXT("subadult") : I.Age > 1.15f ? TEXT("old") : TEXT("adult"); T.Coat = FString::FromInt(I.Coat); T.Score = FMath::Clamp(I.Trophy - 6.f * FMath::Max(0, T.Shots - 1), 0.f, 100.f);
#endif
	T.Place = FDinoText::Place(A->GetActorLocation());
#if DINO_HAS_NATURE
	if (const UNatureSubsystem* N = UNatureSubsystem::Get(A)) { T.Hour = N->GetHour(); T.Season = N->GetSeason(); }
#endif
	return T;
}
void UDinoUISubsystem::AddTrophy(const FDinoTrophy& T, bool bShow)
{
	if (!Journal) return;
	const bool bWrite = Journal->Add(T);
	if (ADinosaur* D = Target.Animal.Get())
		FDinoEvents::Add(TEXT("trophy"), D, D->GetActorLocation(), FString::Printf(
			TEXT("{\"id\":%d,\"mass_kg\":%.1f,\"distance_m\":%.1f,\"score\":%.1f,\"best\":%s}"),
			D->Who.Id, T.MassKg, T.DistanceM, T.Score, bWrite ? TEXT("true") : TEXT("false")));
	if (!bShow) return;
	OpenJournal(int32(T.Species) + 1); bFillWaits = bWrite; Fill = bWrite ? 0.f : -1.f;
	if (bWrite) Fill = 0.0001f;
}
bool UDinoUISubsystem::HasTrophy(EDinoSpecies S) const { return GetTrophy(S) != nullptr; }
int32 UDinoUISubsystem::NumTrophies() const { return Journal ? Journal->Num() : 0; }
const FDinoTrophy* UDinoUISubsystem::GetTrophy(EDinoSpecies S) const { return Journal ? Journal->Find(S) : nullptr; }

// ------------------------------------------------------------------------------------------------ field
bool UDinoUISubsystem::Examine()
{
	if (BlocksInput()) return false;
	switch (Target.Kind)
	{
	case FDinoExamineTarget::Prey: ExamineTrophy(Target.Animal.Get()); return true;
	case FDinoExamineTarget::Journal: OpenJournal(); return true;
	case FDinoExamineTarget::Fire: OpenRest(); return true;
	case FDinoExamineTarget::Track: case FDinoExamineTarget::Blood: DescribeTarget(); return true;
	default: return false;
	}
}
// the fx team reads blood better (which organ, how long ago); used when that build of the subsystem is there
template <class TSub, class TMark> static FString BloodWords(TSub* S, const TMark& B, bool bEn) { if constexpr (requires { FString(S->DescribeBlood(B, bEn)); }) return FString(S->DescribeBlood(B, bEn)); else return FString(); }
void UDinoUISubsystem::DescribeTarget()
{
	UWorld* W = GetTickableGameObjectWorld(); UDinoTrackSubsystem* TS = UDinoTrackSubsystem::Get(W); if (!TS) return;
	double Scale = 12.0;
#if DINO_HAS_NATURE
	if (const UNatureSubsystem* N = UNatureSubsystem::Get(W)) Scale = FMath::Max(1.f, N->GetTimeScale());
#endif
	TArray<FString> P; FString Head;
	if (Target.Kind == FDinoExamineTarget::Track)
	{
		const FDinoTrack* T = TS->NearestTrack(Target.Location, 60.f, false); if (!T) return;
		if (T->bHunter) { Head = FDinoText::Get(TEXT("tr.you")); }
		else
		{
			Head = FDinoText::Fmt(TEXT("tr.who"), { FDinoText::Lower(FDinoText::Species(T->Species)) });
			const double Age = (W->GetTimeSeconds() - T->Time) * Scale;
			P.Add(Age < 420 ? FDinoText::Get(TEXT("tr.fresh")) : Age > 6 * 3600 ? FDinoText::Get(TEXT("tr.old")) : FDinoText::Fmt(TEXT("tr.min"), { FDinoText::Ago(Age) }));
			P.Add(FDinoText::Get(T->Speed < 0.3f ? TEXT("tr.stand") : T->Speed < 2.4f ? TEXT("tr.walk") : T->Speed < 4.5f ? TEXT("tr.trot") : TEXT("tr.run")));
			if (T->Speed >= 0.3f) P.Add(FDinoText::Fmt(TEXT("tr.dir"), { FDinoText::Compass(T->Yaw) }));
			if (T->Length > 1) P.Add(FDinoText::Fmt(TEXT("tr.size"), { FDinoText::Number(T->Length) }));
		}
	}
	else
	{
		const FDinoBloodMark* B = TS->NearestBlood(Target.Location, 60.f); if (!B) return;
		Head = FDinoText::Get(TEXT("bl.head")); const double Age = (W->GetTimeSeconds() - B->Time) * Scale;
		P.Add(FDinoText::Get(B->bFroth ? TEXT("bl.froth") : B->Amount > 25 ? TEXT("bl.much") : TEXT("bl.little")));
		P.Add(FDinoText::Get(Age < 900 ? TEXT("bl.fresh") : Age < 5400 ? TEXT("bl.dry") : TEXT("bl.old")));
	}
	Note.Head = Head; Note.Body = FDinoText::Upper(FString::Join(P, TEXT(", ")));
	if (Target.Kind == FDinoExamineTarget::Blood) if (const FDinoBloodMark* M = TS->NearestBlood(Target.Location, 60.f)) { const FString T = BloodWords(TS, *M, FDinoText::IsEnglish()); if (!T.IsEmpty()) Note.Body = T; }
	 Note.T = 0; Note.Len = 7.5f; Sound(TEXT("ui_page"), 0.7f);
}
void UDinoUISubsystem::TickTarget(float Dt)
{
	const FDinoExamineTarget::EKind Was = Target.Kind; const FVector WasAt = Target.Location;
	if (Screen == EDinoScreen::None && !BlocksInput())
	{
		Target = FDinoExamineTarget();
#if DINO_HAS_HUNTER
		if (const ADinoHunterPawn* H = Cast<ADinoHunterPawn>(BoundPawn.Get()))
		{
			const FHunterExamine& L = H->Looking(); Target.Location = L.Location; Target.Id = L.Id;
			switch (L.Kind)
			{
			case FHunterExamine::EKind::Track: Target.Kind = FDinoExamineTarget::Track; break;
			case FHunterExamine::EKind::Blood: Target.Kind = FDinoExamineTarget::Blood; break;
			case FHunterExamine::EKind::Trophy: Target.Kind = FDinoExamineTarget::Prey; Target.Animal = Cast<ADinosaur>(L.Actor.Get()); break;
			case FHunterExamine::EKind::Prop:
			{
				const ADinoCamp* C = ADinoCamp::Find(GetTickableGameObjectWorld(), false);
				if (C && L.Actor == C->JournalSpot) Target.Kind = FDinoExamineTarget::Journal; else if (C && L.Actor == C->FireSpot) Target.Kind = FDinoExamineTarget::Fire;
				break;
			}
			default: break;
			}
			if (H->IsDead()) Target.Kind = FDinoExamineTarget::None;
			if (FDinoSettings::Get().bAmmo) SetAmmo(H->Rifle().Magazine, H->Rifle().Chamber == EHunterChamber::Live);
			// hints at the first use
			if (Target.Kind == FDinoExamineTarget::Track) HintOnce(TEXT("track"));
			if (H->IsAiming()) { HintOnce(TEXT("breath")); if (H->Rifle().Phase == EHunterRiflePhase::Recoil) HintOnce(TEXT("bolt")); }
			if (H->Rifle().Magazine == 0 && H->Rifle().Chamber != EHunterChamber::Live) HintOnce(TEXT("load"));
		}
#endif
	}
	static const TCHAR* Keys[] = { TEXT(""), TEXT("do.track"), TEXT("do.blood"), TEXT("do.animal"), TEXT("do.journal"), TEXT("do.fire") };
	const bool bShow = Screen == EDinoScreen::None && !BlocksInput() && Target.Kind != FDinoExamineTarget::None && !(Note.T < Note.Len && !Note.Head.IsEmpty());
	if (bShow) PromptText = FDinoText::Get(Keys[int32(Target.Kind)]);
	if (TestPromptT > 0.f) { TestPromptT -= Dt; PromptA = 1.f; return; }
	PromptA = FMath::FInterpTo(PromptA, bShow ? 1.f : 0.f, Dt, bShow ? 7.f : 10.f);
}
void UDinoUISubsystem::ShowWind(const FVector& V) { Wind = V; WindT = 0.f; }
void UDinoUISubsystem::SetAmmo(int32 M, bool b) { if (M != AmmoMag || b != bAmmoCh) { AmmoMag = M; bAmmoCh = b; AmmoT = 0.f; } }
void UDinoUISubsystem::Say(const FString& S, float Sec) { Note.Head = S; Note.Body.Reset(); Note.T = 0; Note.Len = Sec; }
void UDinoUISubsystem::HintOnce(FName Id, float Sec)
{
	if (!FDinoSettings::Get().bHints || HintsThisRun.Contains(Id)) return;
	HintsThisRun.Add(Id);
	if (Journal && Journal->Data) { if (Journal->Data->HintsSeen.Contains(Id)) return; Journal->Data->HintsSeen.Add(Id); Journal->Save(); }
	static const TMap<FName, const TCHAR*> K = { { TEXT("move"), TEXT("W A S D") }, { TEXT("crouch"), TEXT("C") }, { TEXT("aim"), TEXT("k.rmb") }, { TEXT("breath"), TEXT("Shift") }, { TEXT("bolt"), TEXT("k.lmb") }, { TEXT("load"), TEXT("R") }, { TEXT("wind"), TEXT("Q") }, { TEXT("track"), TEXT("E") }, { TEXT("journal"), TEXT("J") }, { TEXT("rest"), TEXT("E") } };
	const TCHAR* const* F = K.Find(Id); if (!F) return;
	FHint H; H.Id = Id; H.Keys = FString(*F).StartsWith(TEXT("k.")) ? FDinoText::Get(*F) : FString(*F); H.Text = FDinoText::Get(TEXT("hint.") + Id.ToString()); H.Len = Sec; Hints.Add(H);
}

// ------------------------------------------------------------------------------------------------ camera
void UDinoUISubsystem::SetView(EView V, float Blend)
{
	APlayerController* C = PC(); UWorld* W = GetTickableGameObjectWorld(); if (!C || !W) return;
	if (V == EView::None)
	{
		if (View != EView::None && C->GetPawn()) C->SetViewTargetWithBlend(C->GetPawn(), Blend, VTBlend_EaseInOut, 2.f);
		View = V; return;
	}
	const bool bFresh = !Cam || C->GetViewTarget() != Cam;
	if (!Cam)
	{
		FActorSpawnParameters P; P.ObjectFlags |= RF_Transient; P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		Cam = W->SpawnActor<ACameraActor>(ACameraActor::StaticClass(), FTransform::Identity, P);
		if (!Cam) return;
		Cam->GetCameraComponent()->bConstrainAspectRatio = false; Cam->SetActorTickEnabled(false); Cam->SetTickableWhenPaused(true);
	}
	if (bFresh && C->PlayerCameraManager) { FromLoc = C->PlayerCameraManager->GetCameraLocation(); FromRot = C->PlayerCameraManager->GetCameraRotation(); FromFov = C->PlayerCameraManager->GetFOVAngle(); }
	else { FromLoc = Cam->GetActorLocation(); FromRot = Cam->GetActorRotation(); FromFov = Cam->GetCameraComponent()->FieldOfView; }
	View = V; ViewT = 0; ViewBlendLen = Blend; ViewBlend = Blend > 0.01f ? 0.f : 1.f;
	if (Blend > 0.01f) { Cam->SetActorLocationAndRotation(FromLoc, FromRot); Cam->GetCameraComponent()->SetFieldOfView(FromFov); }
	if (bFresh) C->SetViewTarget(Cam);
	TickView(0.f);
	if (Blend <= 0.01f && C->PlayerCameraManager) C->PlayerCameraManager->SetGameCameraCutThisFrame();
}
void UDinoUISubsystem::TickView(float Dt)
{
	if (View == EView::None || !Cam) return;
	ADinoCamp* Camp = ADinoCamp::Find(GetTickableGameObjectWorld(), false); ViewT += Dt; FDinoCampView V;
	switch (View)
	{
	case EView::Title: if (!Camp) return; V = Camp->TitleView(ViewT); break;
	case EView::Fire: if (!Camp) return; V = Camp->FireView(ViewT); break;
	case EView::Book: if (!Camp) return; V = Camp->BookView(); break;
	case EView::Opening: if (!Camp) return; V = Camp->OpeningView(OpeningT); break;
	case EView::Trophy: if (!Trophy) return; V = Trophy->ViewAt(ViewT); break;
	default: return;
	}
	if (ViewBlend < 1.f)
	{
		ViewBlend = FMath::Min(1.f, ViewBlend + Dt / ViewBlendLen); const float E = ViewBlend * ViewBlend * ViewBlend * (ViewBlend * (6 * ViewBlend - 15) + 10);
		if (Camp && (View == EView::Book || (View == EView::Title && FVector::Dist(FromLoc,Camp->BookLocation()) < 145.)))
		{
			// Travel above the tabletop with a live focus on the binding as we approach.
			bool bIn = View == EView::Book;
			float U = bIn ? E : 1.f-E;
			FVector A = bIn ? FromLoc : V.Loc, B = bIn ? V.Loc : FromLoc;
			FQuat Near = (bIn ? V.Rot : FromRot).Quaternion(), Far = (bIn ? FromRot : V.Rot).Quaternion();
			V.Loc = FMath::Lerp(A,B,1.-FMath::Square(1.-U)) + FVector(0.,0.,118.*FMath::Sin(PI*U));
			FQuat Follow = (Camp->BookLocation()-V.Loc).Rotation().Quaternion();
			FQuat Turn = FQuat::Slerp(Far, Follow, FMath::SmoothStep(.0f,.57f,U));
			V.Rot = FQuat::Slerp(Turn,Near,FMath::SmoothStep(.52f,1.f,U)).Rotator();
		}
		else
		{
			V.Loc = FMath::Lerp(FromLoc, V.Loc, E);
			V.Rot = FQuat::Slerp(FromRot.Quaternion(), V.Rot.Quaternion(), E).Rotator();
		}
		V.Fov = FMath::Lerp(FromFov, V.Fov, E);
	}
	Cam->SetActorLocationAndRotation(V.Loc, V.Rot); Cam->GetCameraComponent()->SetFieldOfView(V.Fov);
}

// ------------------------------------------------------------------------------------------------ tick
void UDinoUISubsystem::Tick(float)
{
	UWorld* W = GetTickableGameObjectWorld(); if (!W || !W->IsGameWorld() || !W->HasBegunPlay()) return;
	Bind();
	const float Dt = FMath::Clamp(float(FApp::GetDeltaTime()), 0.f, 0.1f); Now += Dt; ScreenT += Dt;
	if (bTest) TickTests(Dt);
	else if (FDinoSceneParams::Get().AutoPlay == EDinoAutoPlay::Hunt && Test.IsEmpty())
	{
		// Exercise the same shot selector, write action and exit keys as a human hunter.
		if (Screen == EDinoScreen::Trophy && Trophy)
		{
			const int32 N = FMath::Max(1, Trophy->NumShots());
			const float At = 7.5f + 3.8f * float(TrophyShot);
			if (ScreenT >= At)
			{
				if (TrophyShot < N - 1) { SetFocus(0); KeyDown(EKeys::Enter); }
				else KeyDown(EKeys::E);
			}
		}
		else if (Screen == EDinoScreen::Journal && Trophy && ScreenT >= 15.f)
			KeyDown(EKeys::Escape);
	}

	FadeA = FadeTo > FadeA ? FMath::Min(FadeTo, FadeA + FadeSpeed * Dt) : FMath::Max(FadeTo, FadeA - FadeSpeed * Dt);
	if (LoadHold > 0) LoadHold -= Dt; else LoadA = FMath::Max(0.f, LoadA - Dt / 1.2f);
	if (Note.T < Note.Len) Note.T += Dt;
	if (Hints.Num()) { Hints[0].T += Dt; if (Hints[0].T > Hints[0].Len) Hints.RemoveAt(0); }
	WindT += Dt; AmmoT += Dt; WindWobble += Dt; KeyListA = FMath::FInterpTo(KeyListA, bKeyList ? 1.f : 0.f, Dt, 8.f);
	for (int32 i = 0; i < 16; ++i) FocusEase[i] = FMath::FInterpTo(FocusEase[i], i == Focus ? 1.f : 0.f, Dt, 13.f);
	const bool bPauseLike = Screen == EDinoScreen::Pause || Stack.Contains(EDinoScreen::Pause); const bool bPaper = Screen == EDinoScreen::Journal && !bBook3D;
	BlurNow = FMath::FInterpTo(BlurNow, bPaper ? 9.f : bPauseLike ? 7.f : Screen == EDinoScreen::Controls ? 7.f : 0.f, Dt, 6.f); Dim = FMath::FInterpTo(Dim, bPaper ? 0.55f : bPauseLike ? 0.42f : Screen == EDinoScreen::Controls ? 0.5f : 0.f, Dt, 6.f);

	if (bOpening)
	{
		OpeningT += Dt; static const float At[] = { 3.0f, 8.0f, 13.0f }; static const TCHAR* L[] = { TEXT("open.1"), TEXT("open.2"), TEXT("open.3") };
		for (int32 i = 0; i < 3; ++i) if (OpeningT - Dt < At[i] && OpeningT >= At[i]) Say(FDinoText::Get(L[i]), 4.4f);
		if (OpeningT >= ADinoCamp::OpeningSeconds) { bOpening = false; TakeInput(false); SetView(EView::None, 0.6f); HintOnce(TEXT("move"), 7.f); HintOnce(TEXT("journal"), 6.f); HintOnce(TEXT("wind"), 6.f); HintOnce(TEXT("crouch"), 6.f); }
	}
	if (bResting)
	{
		RestT += Dt; bool bDone = RestT > 14.8f;
#if DINO_HAS_NATURE
		if (const UNatureSubsystem* N = UNatureSubsystem::Get(W)) bDone = RestT > 2.f && !N->IsTimelapse();
#endif
		if (bDone) { bResting = false; TakeInput(false); SetView(EView::None, 1.6f); }
	}
	TickTarget(Dt); TickJournal(Dt); TickView(Dt);
}

// ------------------------------------------------------------------------------------------------ tests: -UiScript="title;wait 2;shot Work/ui/a.png;quit"
void UDinoUISubsystem::Shot(const FString& File)
{
	const FString F = FPaths::IsRelative(File) ? FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / File) : File;
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(F), true); IFileManager::Get().Delete(*F, false, true, true);
	FScreenshotRequest::RequestScreenshot(F, true, false);
	UE_LOG(LogDino, Display, TEXT("UI shot %s"), *F);
}
void UDinoUISubsystem::TickTests(float Dt)
{
	if (TestWait > 0) { TestWait -= Dt; return; }
	UWorld* W = GetTickableGameObjectWorld();
	while (Test.IsValidIndex(TestAt))
	{
		const FStep S = Test[TestAt++]; const FString& A = S.Arg;
		if (S.Cmd == TEXT("wait")) { TestWait = FCString::Atof(*A); return; }
		if (S.Cmd == TEXT("shot")) { Shot(A); TestWait = 0.12f; return; }
		if (S.Cmd == TEXT("quit")) { FPlatformMisc::RequestExit(false); bTest = false; return; }
		if (S.Cmd == TEXT("title")) ShowTitle();
		else if (S.Cmd == TEXT("key")) KeyDown(FKey(*A));
		else if (S.Cmd == TEXT("click") || S.Cmd == TEXT("hover")) { FString X, Y; A.Split(TEXT(","), &X, &Y); const FVector2D P(FCString::Atof(*X), FCString::Atof(*Y)); if (S.Cmd == TEXT("click")) { MouseDown(P); MouseUp(); } else MouseMove(P); }
		else if (S.Cmd == TEXT("open")) { static const TMap<FString, EDinoScreen> M = { { TEXT("title"), EDinoScreen::Title }, { TEXT("settings"), EDinoScreen::Settings }, { TEXT("controls"), EDinoScreen::Controls }, { TEXT("pause"), EDinoScreen::Pause }, { TEXT("journal"), EDinoScreen::Journal }, { TEXT("rest"), EDinoScreen::Rest }, { TEXT("loading"), EDinoScreen::Loading } }; if (const EDinoScreen* E = M.Find(A)) OpenScreen(*E); }
		else if (S.Cmd == TEXT("page")) { Spread = FCString::Atoi(*A); }
		else if (S.Cmd == TEXT("back")) Back();
		else if (S.Cmd == TEXT("start")) StartHunt(A == TEXT("opening"));
		else if (S.Cmd == TEXT("lang")) { FDinoSettings::Get().bEnglish = A == TEXT("en"); FDinoText::SetEnglish(A == TEXT("en")); }
		else if (S.Cmd == TEXT("fill")) { FDinoTrophy T; const int32 i = FCString::Atoi(*A); T.Species = EDinoSpecies(i); T.MassKg = 7240; T.LengthM = 9.1f; T.DistanceM = 143; T.Score = 84; T.Hour = 17.35f; T.Season = 2.4f; T.Shots = 1; T.Sex = TEXT("male"); T.Age = TEXT("old"); T.Place = FDinoText::Get(TEXT("place.River")); Journal->bCanSave = false; Journal->Data->Trophies.RemoveAll([i](const FDinoTrophy& O) { return int32(O.Species) == i; }); AddTrophy(T, true); }
		else if (S.Cmd == TEXT("wind")) ShowWind(FVector(2.4, -1.1, 0));
		else if (S.Cmd == TEXT("ammo")) { AmmoMag = -1; FDinoSettings::Get().bAmmo = true; SetAmmo(FCString::Atoi(*A), true); }
		else if (S.Cmd == TEXT("hint")) { HintsThisRun.Reset(); if (Journal && Journal->Data) { Journal->bCanSave = false; Journal->Data->HintsSeen.Reset(); } HintOnce(FName(*A)); }
		else if (S.Cmd == TEXT("keys")) ToggleHints();
		else if (S.Cmd == TEXT("examine")) { for (TActorIterator<ADinosaur> It(W); It; ++It) if (It->Shots().Num()) { ExamineTrophy(*It); break; } }
		else if (S.Cmd == TEXT("note")) { Note.Head = FDinoText::Fmt(TEXT("tr.who"), { FDinoText::Lower(FDinoText::Species(EDinoSpecies::TRex)) }); Note.Body = FDinoText::Upper(FString::Join(TArray<FString>{ FDinoText::Fmt(TEXT("tr.min"), { FDinoText::Ago(25 * 60) }), FDinoText::Get(TEXT("tr.walk")), FDinoText::Fmt(TEXT("tr.dir"), { FDinoText::Compass(315) }), FDinoText::Fmt(TEXT("tr.size"), { TEXT("72") }) }, TEXT(", "))); Note.T = 0; Note.Len = 7; }
		else if (S.Cmd == TEXT("prompt")) { PromptText = FDinoText::Get(*A); PromptA = 1.f; TestPromptT = 3.f; }
		else if (S.Cmd == TEXT("rest")) { FString H, R; A.Split(TEXT(","), &H, &R); RestHour = FCString::Atof(*H); TArray<FString> Q; R.ParseIntoArray(Q, TEXT(",")); if (Q.Num() > 1) { RestWeather = FCString::Atoi(*Q[0]); RestSeason = FCString::Atoi(*Q[1]); } StartRest(); }
		else if (S.Cmd == TEXT("cam"))
		{
			// free camera in camp metres: from x,y,z, at x,y,z, field of view
			TArray<FString> Q; A.ParseIntoArray(Q, TEXT(",")); double V[7] = { -3, 0, 1.5, 0, 0, 0.3, 60 }; for (int32 i = 0; i < FMath::Min(7, Q.Num()); ++i) V[i] = FCString::Atod(*Q[i]);
			if (const ADinoCamp* K = ADinoCamp::Find(W, false))
			{
				if (Screen != EDinoScreen::None) EnterScreen(EDinoScreen::None, false);
				SetView(EView::Title, 0.f); View = EView::Free; const FTransform T = K->GetActorTransform(); const FVector L = T.TransformPosition(FVector(V[0], V[1], V[2]) * 100.0);
				Cam->SetActorLocationAndRotation(L, (T.TransformPosition(FVector(V[3], V[4], V[5]) * 100.0) - L).Rotation()); Cam->GetCameraComponent()->SetFieldOfView(float(V[6]));
			}
		}
#if DINO_HAS_NATURE
		else if (S.Cmd == TEXT("hour")) { if (UNatureSubsystem* N = UNatureSubsystem::Get(W)) N->SetHour(FCString::Atof(*A)); }
		else if (S.Cmd == TEXT("weather")) { if (UNatureSubsystem* N = UNatureSubsystem::Get(W)) { N->SetAutoWeather(false); N->SetWeather(EDinoWeather(FCString::Atoi(*A)), 0.f); } }
		else if (S.Cmd == TEXT("season")) { if (UNatureSubsystem* N = UNatureSubsystem::Get(W)) N->SetSeasonType(EDinoSeason(FCString::Atoi(*A))); }
#endif
#if DINO_HAS_HUNTER
		else if (S.Cmd == TEXT("hurt")) { if (APlayerController* C = PC()) if (ADinoHunterPawn* H = Cast<ADinoHunterPawn>(C->GetPawn())) H->TakeHit(nullptr, FVector(300, 0, 0), 5.f); }
#endif
		else if (S.Cmd == TEXT("exec")) { if (GEngine) GEngine->Exec(W, *A); }
		else UE_LOG(LogDino, Warning, TEXT("UiScript: unknown step %s"), *S.Cmd);
	}
	if (TestAt >= Test.Num()) bTest = false;
}
