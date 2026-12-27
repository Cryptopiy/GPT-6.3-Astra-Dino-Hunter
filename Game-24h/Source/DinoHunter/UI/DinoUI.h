#pragma once
// Interface, journal, trophy view, rest, camp visits. Owner: ui team. How to use: Docs/UI.md
// Everything here is safe to call at any time; nothing is drawn with -HUD=0.
#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "Core/DinoTypes.h"
#include "UI/DinoUIStyle.h"
#include "DinoUI.generated.h"

class ADinosaur;
class ADinoCamp;
class ADinoTrophyView;
class APlayerController;
class ACameraActor;
class APawn;
class UDinoJournal;
struct FKey;

UENUM()
enum class EDinoScreen : uint8 { None, Title, Settings, Controls, Pause, Journal, Trophy, Rest, Loading };

DECLARE_MULTICAST_DELEGATE_OneParam(FDinoOnScreen, EDinoScreen /*New*/);
DECLARE_MULTICAST_DELEGATE(FDinoOnUIEvent);

/** What the hunter looks at and could examine with E. Filled by the UI every frame. */
struct FDinoExamineTarget
{
	enum EKind : uint8 { None, Track, Blood, Prey, Journal, Fire };
	EKind Kind = None;
	FVector Location = FVector::ZeroVector;
	int32 Id = 0;                               // track or blood id
	TWeakObjectPtr<ADinosaur> Animal;
};

UCLASS()
class DINOHUNTER_API UDinoUISubsystem : public UGameInstanceSubsystem, public FTickableGameObject
{
	GENERATED_BODY()
public:
	static UDinoUISubsystem* Get(const UObject* WorldContext);

	// ---- for the game mode ------------------------------------------------------------------------------------
	/** Main menu over the living camp. Needs an ADinoCamp in the world (spawned if missing). The pawn may exist already. */
	void ShowTitle();
	/** Leaves every screen and gives the view and the input back to the pawn. bOpening = the quiet first 20 seconds at the camp. */
	void StartHunt(bool bOpening = false);
	/** Player chose "Охота" / "Выйти в меню". If nobody is bound the UI does the sensible thing itself. */
	FDinoOnUIEvent OnStartHunt;
	FDinoOnUIEvent OnQuitToTitle;
	/** The hunter has woken up in the camp (the pawn does the waking itself, ADinoHunterPawn::OnWoke is bound automatically). */
	void WakeInCamp();
	/** Full screen black 0..1, also usable by cut scenes. */
	void Fade(float ToAlpha, float Seconds);
	void ShowLoading(bool bShow);

	// ---- for the hunter ---------------------------------------------------------------------------------------
	/** True while a screen has the mouse and keyboard: the pawn must ignore its keys. */
	bool BlocksInput() const;
	void ToggleJournal();
	void TogglePause();
	void ToggleHints();
	/** E was pressed: does what the prompt says. False if there is nothing to examine. */
	bool Examine();
	const FDinoExamineTarget& GetTarget() const { return Target; }
	/** Q: a small sign shows where the wind blows for some seconds. World space, m/s. */
	void ShowWind(const FVector& WindTo);
	/** Rounds left; shown small for a moment after a change if the option is on. */
	void SetAmmo(int32 Magazine, bool bChambered);
	/** Short key hint, each id once per save game: "move", "aim", "breath", "bolt", "load", "wind", "crouch", "track", "journal", "rest". */
	void HintOnce(FName Id, float Seconds = 6.f);
	/** A quiet line of text at the lower edge (already translated). */
	void Say(const FString& Text, float Seconds = 6.f);

	// ---- trophies ---------------------------------------------------------------------------------------------
	/** Camera round the animal, path of the bullet, values, then the page in the journal fills. */
	void ExamineTrophy(ADinosaur* Animal);
	/** Straight into the book (scenes, tests). bShowPage opens the journal and lets the page fill in front of the eyes. */
	void AddTrophy(const FDinoTrophy& Trophy, bool bShowPage);
	bool HasTrophy(EDinoSpecies Species) const;
	int32 NumTrophies() const;
	const FDinoTrophy* GetTrophy(EDinoSpecies Species) const;

	// ---- screens ----------------------------------------------------------------------------------------------
	void OpenJournal(int32 Page = -1);
	void OpenRest();
	void OpenScreen(EDinoScreen S);
	void Back();
	EDinoScreen GetScreen() const { return Screen; }
	FDinoOnScreen OnScreen;

	// ---- text -------------------------------------------------------------------------------------------------
	/** Content/Data/strings.json in the current language. Args replace {0}, {1}... */
	static FString Text(const TCHAR* Key);
	static FString Text(const TCHAR* Key, std::initializer_list<FString> Args);
	static bool IsEnglish();

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableWhenPaused() const override { return true; }
	virtual bool IsTickable() const override { return !IsTemplate(); }
	virtual UWorld* GetTickableGameObjectWorld() const override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoUISubsystem, STATGROUP_Tickables); }

	// ---- used by the canvas widget (UI/DinoScreens.cpp) and by tests ------------------------------------------------
	void Paint(struct FDinoPen& Pen);
	bool KeyDown(const FKey& Key);
	void MouseMove(const FVector2D& Design);
	bool MouseDown(const FVector2D& Design);
	void MouseUp();
	bool Wheel(float Delta);
	/** Work/…png of the finished picture with the interface on it. */
	void Shot(const FString& File);

private:
	struct FItem                        // one line of a menu
	{
		FString Label, Value; float Slide = -1.f;
		TFunction<void()> Act; TFunction<void(int32)> Step; TFunction<void(float)> Set;
	};
	struct FNote { FString Head, Body; float T = 0.f, Len = 6.f; };
	struct FHint { FName Id; FString Keys; FString Text; float T = 0.f, Len = 6.f; };

	EDinoScreen Screen = EDinoScreen::None;
	TArray<EDinoScreen> Stack;
	FDinoExamineTarget Target;

	UPROPERTY() TObjectPtr<UDinoJournal> Journal;
	UPROPERTY() TObjectPtr<ACameraActor> Cam;
	UPROPERTY() TObjectPtr<ADinoTrophyView> Trophy;
	TSharedPtr<class SDinoRoot> Root;
	TWeakObjectPtr<UWorld> BoundWorld;
	TWeakObjectPtr<APawn> BoundPawn;

	double Now = 0;                     // real seconds of the interface
	float ScreenT = 0.f;                // since the screen opened
	float Dim = 0.f, BlurNow = 0.f;     // eased backdrop
	int32 Focus = 0; TMap<EDinoScreen, int32> LastFocus;
	TArray<FDinoHot> Hots; int32 HotOver = -1; int32 DragItem = -1;
	float FocusEase[16] = {};

	float FadeA = 0.f, FadeTo = 0.f, FadeSpeed = 1.f;
	float LoadA = 0.f, LoadHold = 0.f; int32 LoadTip = 0;
	FNote Note; TArray<FHint> Hints; TSet<FName> HintsThisRun;
	float PromptA = 0.f; FString PromptText;
	float WindT = 100.f; FVector Wind = FVector::ZeroVector; float WindWobble = 0.f;
	int32 AmmoMag = -1; bool bAmmoCh = false; float AmmoT = 100.f;
	float KeyListA = 0.f; bool bKeyList = false, bHunting = false; float TestPromptT = 0.f;

	// camera
	enum class EView : uint8 { None, Title, Fire, Book, Opening, Trophy, Free };
	EView View = EView::None; float ViewT = 0.f, ViewBlend = 1.f, ViewBlendLen = 1.f; FVector FromLoc; FRotator FromRot; float FromFov = 66.f;
	void SetView(EView V, float Blend);
	void TickView(float Dt);

	// journal
	int32 Spread = 0, FlipTo = -1; float FlipT = 0.f, Fill = -1.f, BookOpen = 0.f; bool bBook3D = false, bFillWaits = false; float PencilT = 0.f;
	void Turn(int32 To);
	void TickJournal(float Dt);

	// rest
	float RestHour = 8.f; int32 RestWeather = 0, RestSeason = 1; bool bResting = false; float RestT = 0.f;
	void StartRest();

	bool bOpening = false; float OpeningT = 0.f;
	int32 TrophyShot = 0; bool bTrophySaved = false;
	FDinoTrophy MakeTrophy(ADinosaur* A) const;

	void Items(EDinoScreen S, TArray<FItem>& Out);
	void SetFocus(int32 I, bool bSound = true);
	void Activate(int32 I);
	void Change(int32 I, int32 Dir);
	void EnterScreen(EDinoScreen S, bool bPush);
	void TakeInput(bool bUI);
	void Bind();
	void Sound(const TCHAR* Name, float Volume = 1.f);
	void DescribeTarget();
	void TickTarget(float Dt);
	void TickTests(float Dt);
	APlayerController* PC() const;
	bool Hud() const;

	void PaintTitle(FDinoPen& P); void PaintList(FDinoPen& P, float X, float Y, float Step, float Px, float ValueX, float ValueW);
	void PaintPause(FDinoPen& P); void PaintSettings(FDinoPen& P); void PaintControls(FDinoPen& P); void PaintRest(FDinoPen& P);
	void PaintJournal(FDinoPen& P); void PaintTrophy(FDinoPen& P); void PaintLoading(FDinoPen& P, float A); void PaintHud(FDinoPen& P);
	void Footer(FDinoPen& P, std::initializer_list<TPair<FString, FString>> Keys);

	struct FStep { FString Cmd, Arg; };
	TArray<FStep> Test; int32 TestAt = 0; float TestWait = 0.f; bool bTest = false;
};
