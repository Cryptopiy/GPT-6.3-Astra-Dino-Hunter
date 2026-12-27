#include "DinoUI.h"
#include "DinoLanguage.h"
#include "DinoBook.h"
#include "DinoCamera.h"
#include "DinoDirector.h"
#include "DinoAudio.h"
#include "DinoEnv.h"
#include "DinoGameUtil.h"
#include "DinoGuide.h"
#include "DinoWorldMap.h"
#include "DinoHunterCharacter.h"
#include "DinoJournal.h"
#include "DinoRifle.h"
#include "DinoSettings.h"
#include "Engine/World.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Misc/Paths.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SSpacer.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"

namespace DinoUI
{
	const FLinearColor Copper(0.61f, 0.30f, 0.14f, 1.f), Ink(0.80f, 0.76f, 0.66f, 1.f), Dim(0.80f, 0.76f, 0.66f, 0.77f), Amber(0.75f, 0.20f, 0.06f, 1.f), Shade(0.010f, 0.012f, 0.009f, 1.f);

	/** A font of Windows itself: nothing is copied into the game, without the file the caller falls back to the engine font. */
	FString SystemFont(const TCHAR* File)
	{
		const FString Path = FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")) / TEXT("Fonts") / File;
		return FPaths::FileExists(Path) ? Path : FString();
	}

	FSlateFontInfo Font(const TCHAR* Face, int32 Size)
	{
		// Large light lines use the open light face of the system as in References/ui/menu.png, everything else the engine's own font.
		if (Size >= 26 && FCString::Stricmp(Face, TEXT("Light")) == 0)
		{
			static const FString Open = SystemFont(TEXT("segoeuil.ttf"));
			if (!Open.IsEmpty())
			{
				FSlateFontInfo F(Open, Size);
				F.LetterSpacing = 28;
				return F;
			}
		}
		return FSlateFontInfo(FPaths::EngineContentDir() / FString::Printf(TEXT("Slate/Fonts/Roboto-%s.ttf"), Face), Size);
	}

	FSlateFontInfo BookFont(const TCHAR* Face, int32 Size)
	{
		static const FString Plain = SystemFont(TEXT("cambria.ttc")), Slanted = SystemFont(TEXT("cambriai.ttf")), Strong = SystemFont(TEXT("cambriab.ttf"));
		const FString& File = FCString::Stristr(Face, TEXT("Italic")) ? Slanted : FCString::Stristr(Face, TEXT("Bold")) ? Strong : Plain;
		return File.IsEmpty() ? Font(Face, Size) : FSlateFontInfo(File, FMath::RoundToInt(Size * 1.06f));
	}

	const FSlateBrush* White() { return FCoreStyle::Get().GetBrush("WhiteBrush"); }
	FLinearColor A(const FLinearColor& C, float Al) { return FLinearColor(C.R, C.G, C.B, C.A * Al); }

	void Box(FSlateWindowElementList& Out, int32 L, const FGeometry& G, FVector2f P, FVector2f S, const FLinearColor& C)
	{
		FSlateDrawElement::MakeBox(Out, L, G.ToPaintGeometry(S, FSlateLayoutTransform(P)), White(), ESlateDrawEffect::None, C);
	}

	void Click(const UDinoDirector* D) { if (D && D->GetWorld()) if (UDinoAudioSubsystem* Au = D->GetWorld()->GetSubsystem<UDinoAudioSubsystem>()) Au->Play2D(TEXT("ui_select"), 0.4f); }
}

using namespace DinoUI;

// ---------------------------------------------------------------- small widgets

/** Dark to nothing across the width or the height. */
class SDinoShade : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoShade) : _From(0.8f), _Middle(0.4f), _To(0.f), _Vertical(false) {}
		SLATE_ARGUMENT(float, From)
		SLATE_ARGUMENT(float, Middle)
		SLATE_ARGUMENT(float, To)
		SLATE_ARGUMENT(bool, Vertical)
	SLATE_END_ARGS()
	void Construct(const FArguments& A) { F = A._From; M = A._Middle; T = A._To; bV = A._Vertical; SetVisibility(EVisibility::HitTestInvisible); }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(10, 10); }
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 L, const FWidgetStyle&, bool) const override
	{
		const FVector2f S(G.GetLocalSize());
		const FVector2f Mid = S * 0.5f;
		TArray<FSlateGradientStop> Stops;
		Stops.Add(FSlateGradientStop(FVector2f(0, 0), A(Shade, F)));
		Stops.Add(FSlateGradientStop(Mid, A(Shade, M)));
		Stops.Add(FSlateGradientStop(S, A(Shade, T)));
		// Slate names the orientation after the stripes, not after the direction of change.
		FSlateDrawElement::MakeGradient(Out, L, G.ToPaintGeometry(), Stops, bV ? Orient_Horizontal : Orient_Vertical);
		return L;
	}
private:
	float F = 0, M = 0, T = 0;
	bool bV = false;
};

/** A line of text that can be chosen. */
class SDinoItem : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoItem) : _Size(22), _Centered(false) {}
		SLATE_ATTRIBUTE(FString, Label)
		SLATE_ATTRIBUTE(bool, Active)
		SLATE_ARGUMENT(int32, Size)
		SLATE_ARGUMENT(bool, Centered)
		SLATE_EVENT(FSimpleDelegate, OnChosen)
	SLATE_END_ARGS()
	void Construct(const FArguments& Args) { Label = Args._Label; Active = Args._Active; Size = Args._Size; Chosen = Args._OnChosen; bRow = Args._Centered; SetCursor(EMouseCursor::Hand); }
	FString Shown() const { return Label.Get(); }
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Label.Get(), DinoUI::Font(TEXT("Regular"), Size)).X + (bRow ? 26.f : 60.f), Size * 2.05f); }
	virtual void Tick(const FGeometry&, const double, const float Dt) override
	{
		const bool bOn = HasKeyboardFocus() || (Active.IsSet() && Active.Get());
		const float Was = Glow;
		Glow = FMath::FInterpTo(Glow, bOn ? 1.f : 0.f, FMath::Min(Dt, 0.05f), 14.f);
		if (FMath::Abs(Was - Glow) > 1e-3f) Invalidate(EInvalidateWidgetReason::Paint);
	}
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 L, const FWidgetStyle&, bool) const override
	{
		const FVector2f S(G.GetLocalSize());
		const bool bNow = Active.IsSet() && Active.Get();
		const float X = bRow ? 0.f : 34.f * Glow;
		if (!bRow) Box(Out, L, G, FVector2f(-24.f, S.Y * 0.5f), FVector2f(42.f * Glow, 2.f), Amber);
		else if (bNow) Box(Out, L, G, FVector2f(0.f, S.Y - 5.f), FVector2f(S.X - 26.f, 2.f), Amber);
		if (bRow && HasKeyboardFocus()) Box(Out, L, G, FVector2f(-7.f, 2.f), FVector2f(S.X - 12.f, S.Y - 8.f), A(Ink, 0.13f));
		FSlateDrawElement::MakeText(Out, L + 1, G.ToPaintGeometry(S, FSlateLayoutTransform(FVector2f(X, Size * 0.35f))), Label.Get(), DinoUI::Font(TEXT("Regular"), Size), ESlateDrawEffect::None, FMath::Lerp(DinoUI::Dim, Ink, FMath::Max(Glow, bNow ? 1.f : 0.f)));
		return L + 1;
	}
	virtual void OnMouseEnter(const FGeometry& G, const FPointerEvent& E) override
	{
		SLeafWidget::OnMouseEnter(G, E);
		// One highlight for mouse and keys.
		FSlateApplication::Get().SetKeyboardFocus(SharedThis(this), EFocusCause::Mouse);
	}
	virtual FReply OnMouseButtonDown(const FGeometry&, const FPointerEvent& E) override
	{
		if (E.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
		Chosen.ExecuteIfBound();
		return FReply::Handled();
	}
	virtual FReply OnKeyDown(const FGeometry&, const FKeyEvent& K) override
	{
		if (K.GetKey() != EKeys::Enter && K.GetKey() != EKeys::SpaceBar) return FReply::Unhandled();
		Chosen.ExecuteIfBound();
		return FReply::Handled();
	}
private:
	TAttribute<FString> Label;
	TAttribute<bool> Active;
	FSimpleDelegate Chosen;
	int32 Size = 22;
	float Glow = 0.f;
	bool bRow = false;
};

/** A thin line with a small mark: settings. */
class SDinoSlide : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoSlide) : _Min(0.f), _Max(1.f), _Step(0.01f) {}
		SLATE_ARGUMENT(float, Min)
		SLATE_ARGUMENT(float, Max)
		SLATE_ARGUMENT(float, Step)
		SLATE_ATTRIBUTE(float, Value)
	SLATE_END_ARGS()
	TFunction<void(float, bool)> Changed;
	void Construct(const FArguments& A) { Min = A._Min; Max = A._Max; Step = A._Step; Value = A._Value; SetCursor(EMouseCursor::Hand); }
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(340, 44); }
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 L, const FWidgetStyle&, bool) const override
	{
		const FVector2f S(G.GetLocalSize());
		const float U = FMath::Clamp((Value.Get() - Min) / (Max - Min), 0.f, 1.f), Y = S.Y * 0.5f;
		const bool bOn = IsHovered() || HasKeyboardFocus() || HasMouseCapture();
		Box(Out, L, G, FVector2f(0, Y - 0.5f), FVector2f(S.X, 1.f), A(Ink, 0.3f));
		Box(Out, L, G, FVector2f(0, Y - 1.f), FVector2f(S.X * U, 2.f), A(Ink, 0.8f));
		Box(Out, L + 1, G, FVector2f(S.X * U - 2.f, Y - (bOn ? 10.f : 7.f)), FVector2f(4.f, bOn ? 20.f : 14.f), bOn ? Amber : Ink);
		return L + 1;
	}
	virtual FReply OnMouseButtonDown(const FGeometry& G, const FPointerEvent& E) override { Set(G, E, false); return FReply::Handled().CaptureMouse(SharedThis(this)); }
	virtual FReply OnMouseMove(const FGeometry& G, const FPointerEvent& E) override { if (!HasMouseCapture()) return FReply::Unhandled(); Set(G, E, false); return FReply::Handled(); }
	virtual FReply OnMouseButtonUp(const FGeometry& G, const FPointerEvent& E) override { if (!HasMouseCapture()) return FReply::Unhandled(); Set(G, E, true); return FReply::Handled().ReleaseMouseCapture(); }
	virtual FReply OnKeyDown(const FGeometry&, const FKeyEvent& K) override
	{
		const float D = K.GetKey() == EKeys::Left ? -1.f : K.GetKey() == EKeys::Right ? 1.f : 0.f;
		if (D == 0.f) return FReply::Unhandled();
		if (Changed) Changed(FMath::Clamp(Value.Get() + D * Step * 5.f, Min, Max), true);
		return FReply::Handled();
	}
private:
	void Set(const FGeometry& G, const FPointerEvent& E, bool bLast)
	{
		const float U = FMath::Clamp((float)(G.AbsoluteToLocal(E.GetScreenSpacePosition()).X / FMath::Max(1.0, G.GetLocalSize().X)), 0.f, 1.f);
		if (Changed) Changed(FMath::GridSnap(FMath::Lerp(Min, Max, U), Step), bLast);
		Invalidate(EInvalidateWidgetReason::Paint);
	}
	float Min = 0.f, Max = 1.f, Step = 0.01f;
	TAttribute<float> Value;
};

/** The day as an arc: the sun over the horizon line of the chosen season. Drag it to the wanted hour. */
class SDinoDay : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoDay) {}
		SLATE_ATTRIBUTE(float, Hour)
		SLATE_ATTRIBUTE(int32, Season)
	SLATE_END_ARGS()
	TFunction<void(float)> Changed;
	void Construct(const FArguments& A) { Hour = A._Hour; Season = A._Season; SetCursor(EMouseCursor::Hand); }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(680, 62); }
	float Height(float H) const
	{
		static const float Rise[] = { 5.6f, 4.8f, 7.0f, 8.2f }, Down[] = { 20.2f, 21.f, 18.4f, 16.6f }, Top[] = { 0.9f, 1.f, 0.6f, 0.4f };
		const int32 i = Season.Get() & 3;
		if (H >= Rise[i] && H <= Down[i]) return Top[i] * FMath::Sin(UE_PI * (H - Rise[i]) / (Down[i] - Rise[i]));
		const float N = 24.f - (Down[i] - Rise[i]);
		return -0.45f * FMath::Sin(UE_PI * FMath::Fmod(H - Down[i] + 24.f, 24.f) / N);
	}
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 L, const FWidgetStyle&, bool) const override
	{
		const FVector2f S(G.GetLocalSize());
		const float Y0 = S.Y * 0.62f, R = S.Y * 0.55f;
		TArray<FVector2f> Pts;
		TArray<FLinearColor> Cols;
		for (int32 i = 0; i <= 96; ++i)
		{
			const float H = i * 0.25f, V = Height(H);
			Pts.Add(FVector2f(S.X * H / 24.f, Y0 - R * V));
			Cols.Add(V > 0.f ? A(Ink, 0.75f) : A(Ink, 0.25f));
		}
		FSlateDrawElement::MakeLines(Out, L, G.ToPaintGeometry(), Pts, Cols, ESlateDrawEffect::None, FLinearColor::White, true, 1.5f);
		Box(Out, L, G, FVector2f(0, Y0), FVector2f(S.X, 1.f), A(Ink, 0.35f));
		for (int32 H = 0; H <= 24; H += 6)
		{
			const float X = S.X * H / 24.f;
			Box(Out, L, G, FVector2f(X, Y0 - 4.f), FVector2f(1.f, 8.f), A(Ink, 0.5f));
		}
		const float H = Hour.Get(), V = Height(H);
		const FVector2f C(S.X * H / 24.f, Y0 - R * V);
		const FLinearColor Sun = V > 0.f ? Amber : A(Ink, 0.9f);
		TArray<FVector2f> Ring;
		for (int32 i = 0; i <= 24; ++i) Ring.Add(C + FVector2f(FMath::Cos(i * UE_TWO_PI / 24.f), FMath::Sin(i * UE_TWO_PI / 24.f)) * 5.f);
		FSlateDrawElement::MakeLines(Out, L + 1, G.ToPaintGeometry(), Ring, ESlateDrawEffect::None, Sun, true, 7.f);
		return L + 1;
	}
	virtual FReply OnMouseButtonDown(const FGeometry& G, const FPointerEvent& E) override { Set(G, E); return FReply::Handled().CaptureMouse(SharedThis(this)); }
	virtual FReply OnMouseMove(const FGeometry& G, const FPointerEvent& E) override { if (!HasMouseCapture()) return FReply::Unhandled(); Set(G, E); return FReply::Handled(); }
	virtual FReply OnMouseButtonUp(const FGeometry&, const FPointerEvent&) override { return FReply::Handled().ReleaseMouseCapture(); }
private:
	void Set(const FGeometry& G, const FPointerEvent& E)
	{
		const float U = FMath::Clamp((float)(G.AbsoluteToLocal(E.GetScreenSpacePosition()).X / FMath::Max(1.0, G.GetLocalSize().X)), 0.f, 0.999f);
		if (Changed) Changed(FMath::Min(23.75f, FMath::GridSnap(U * 24.f, 0.25f)));
		Invalidate(EInvalidateWidgetReason::Paint);
	}
	TAttribute<float> Hour;
	TAttribute<int32> Season;
};

namespace
{
	TSharedRef<STextBlock> Text(const FString& S, const TCHAR* Face, int32 Size, const FLinearColor& C)
	{
		return SNew(STextBlock).Text(FText::FromString(S)).Font(DinoUI::Font(Face, Size)).ColorAndOpacity(C);
	}
	template <typename E>
	TSharedRef<SWidget> Choice(std::initializer_list<E> List, TFunction<E()> Get, TFunction<void(E)> Set, TFunction<FString(E)> Name, int32 Size = 22)
	{
		TSharedRef<SHorizontalBox> Row = SNew(SHorizontalBox);
		for (E V : List)
		{
			Row->AddSlot().AutoWidth()[SNew(SDinoItem).Size(Size).Centered(true).Label(Name(V)).Active_Lambda([Get, V] { return Get() == V; }).OnChosen_Lambda([Set, V] { Set(V); })];
		}
		return Row;
	}
}

/** Middle of the line of a menu that begins with this text, for -Play. */
bool DinoUI::FindItem(const TSharedRef<SWidget>& In, const FString& Label, FVector2D& Middle)
{
	if (!In->GetVisibility().IsVisible()) return false;
	if (In->GetType() == TEXT("SDinoItem") && StaticCastSharedRef<SDinoItem>(In)->Shown().StartsWith(Label))
	{
		const FGeometry& G = In->GetCachedGeometry();
		Middle = FVector2D(G.LocalToAbsolute(FVector2f(G.GetLocalSize()) * FVector2f(0.4f, 0.5f)));
		return true;
	}
	FChildren* C = In->GetChildren();
	for (int32 i = 0; C && i < C->Num(); ++i) if (FindItem(C->GetChildAt(i), Label, Middle)) return true;
	return false;
}

// ---------------------------------------------------------------- over the game

void SDinoHud::Construct(const FArguments&, UDinoDirector* D)
{
	Director = D;
	SetVisibility(EVisibility::HitTestInvisible);
	SetCanTick(true);
}

void SDinoHud::TickThread(float Dt)
{
	const UDinoDirector* D = Director.Get();
	const ADinoHunterCharacter* H = D ? D->Hunter() : nullptr;
	const APlayerController* PC = D && D->GetWorld() ? D->GetWorld()->GetFirstPlayerController() : nullptr;
	const bool bOn = H && PC && D->HudAllowed() && !D->IsBulletView() && !D->IsTrophyView() && D->Params().Camera == EDinoCamera::Player && D->Panel() == EDinoPanel::None && H->BodyState() == EDinoBody::Free
		&& !H->IsAiming() && !H->IsSwimming() && H->SpeedMS() < 0.7f && H->Rifle->IsVisible() && H->Rifle->RifleState() == EDinoRifleState::Carry;
	ThreadShow = FMath::FInterpConstantTo(ThreadShow, bOn ? 1.f : 0.f, Dt, bOn ? 0.8f : 4.f);
	if (!bOn && ThreadShow <= 0.f) { Rope.Reset(); return; }
	if (!H || !PC || !PC->PlayerCameraManager) return;
	constexpr int32 N = 9;
	constexpr double Seg = 0.75;
	const FVector Pin = PC->PlayerCameraManager->GetCameraLocation() + PC->PlayerCameraManager->GetCameraRotation().RotateVector(FVector(58.0, 9.5, -8.2));
	if (Rope.Num() != N)
	{
		Rope.SetNum(N);
		for (int32 i = 0; i < N; ++i) Rope[i] = Pin - FVector(0, 0, i * Seg);
		RopePrev = Rope;
	}
	const UDinoEnvSubsystem* Env = UDinoEnvSubsystem::Get(H);
	const double T = H->GetWorld()->GetTimeSeconds();
	const FVector W = Env ? Env->WindAt(Pin, T) : FVector::ZeroVector;
	const FVector Move = Pin - Rope[0];
	if (Move.SizeSquared() > 900.0) for (int32 i = 0; i < N; ++i) { Rope[i] += Move; RopePrev[i] += Move; }
	const double H2 = FMath::Min(Dt, 0.033f) * FMath::Min(Dt, 0.033f);
	for (int32 i = 1; i < N; ++i)
	{
		const FVector Flutter = FVector(DinoGame::Noise(T * 5.0 - i * 0.35, 21), DinoGame::Noise(T * 5.4 - i * 0.35, 22), DinoGame::Noise(T * 4.6 - i * 0.4, 23)) * W.Size() * 90.0;
		const FVector Cur = Rope[i];
		Rope[i] += (Cur - RopePrev[i]) * 0.93 + (FVector(0, 0, -520.0) + W * 210.0 + Flutter) * H2;
		RopePrev[i] = Cur;
	}
	for (int32 It = 0; It < 6; ++It)
	{
		Rope[0] = Pin;
		for (int32 i = 1; i < N; ++i)
		{
			const FVector E = Rope[i] - Rope[i - 1];
			const double L = FMath::Max(1e-4, E.Size());
			const FVector C = E * ((L - Seg) / L);
			if (i == 1) Rope[i] -= C;
			else { Rope[i] -= C * 0.5; Rope[i - 1] += C * 0.5; }
		}
	}
}

void SDinoHud::Tick(const FGeometry& G, const double Now, const float RealDt)
{
	const UDinoDirector* D = Director.Get();
	if (!D || !D->GetWorld()) return;
	// Slate runs on the wall clock; recordings need the time of the world.
	const float Dt = FMath::Clamp((float)D->GetWorld()->GetDeltaSeconds(), 0.f, 0.1f);
	const ADinoHunterCharacter* H = D->Hunter();
	auto Ease = [Dt](float& V, bool bOn, float Up, float Down) { V = FMath::FInterpConstantTo(V, bOn ? 1.f : 0.f, Dt, bOn ? Up : Down); };
	const bool bPlay = H && D->HudAllowed() && !D->IsBulletView() && !D->IsTrophyView() && D->Panel() == EDinoPanel::None && D->Params().Camera != EDinoCamera::Follow && D->Params().Camera != EDinoCamera::Orbit && D->Params().Camera != EDinoCamera::Free;
	if (H)
	{
		const UDinoRifleComponent* R = H->Rifle;
		const int32 Rounds = R->RoundsInMagazine() + (R->ChamberLoaded() ? 1 : 0);
		const EDinoRifleState S = R->RifleState();
		const bool bLoad = S == EDinoRifleState::ReloadStart || S == EDinoRifleState::ReloadRound || S == EDinoRifleState::ReloadEnd || S == EDinoRifleState::DryFire;
		if (LastRounds < 0) { LastRounds = Rounds; LastCarried = R->RoundsCarried(); }
		if (Rounds != LastRounds || bLoad || R->RoundsCarried() != LastCarried) { AmmoShow = 4.f; LastRounds = Rounds; LastCarried = R->RoundsCarried(); }
		else AmmoShow = FMath::Max(0.f, AmmoShow - Dt);
		if (Rounds == 0) AmmoShow = FMath::Max(AmmoShow, 1.f);
		Ease(BreathShow, bPlay && H->IsAiming() && R->BreathLeft() < 0.97f, 5.f, 2.f);
		static const TCHAR* Verb[] = { TEXT(""), DINO_LABEL(TEXT("осмотреть трофей"), TEXT("inspect trophy")), DINO_LABEL(TEXT("отдохнуть у костра"), TEXT("rest at camp")), DINO_LABEL(TEXT("открыть журнал"), TEXT("open journal")), DINO_LABEL(TEXT("рассмотреть след"), TEXT("inspect track")), DINO_LABEL(TEXT("рассмотреть кровь"), TEXT("inspect blood")) };
		const FDinoUse& U = H->UseNow();
		if (U.Kind != FDinoUse::None) UseText = Verb[U.Kind];
		Ease(UseShow, bPlay && U.Kind != FDinoUse::None, 3.5f, 5.f);
	}
	Ease(HintShow, D->HintsShown() && bPlay, 4.f, 4.f);
	Ease(GuideShow, bPlay, 4.f, 4.f);
	if (!D->Banner().IsEmpty()) BannerText = D->Banner();
	Ease(BannerShow, !D->Banner().IsEmpty() && D->HudAllowed(), 0.8f, 0.8f);
	TickThread(Dt);
	Invalidate(EInvalidateWidgetReason::Paint);
}

void SDinoHud::PaintText(FSlateWindowElementList& Out, int32 L, const FGeometry& G, const FString& T, const FSlateFontInfo& F, FVector2f At, float Align, const FLinearColor& C) const
{
	const FVector2f S(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(T, F));
	const FVector2f P(At.X - S.X * Align, At.Y);
	// A soft shadow keeps thin letters readable over snow and water.
	for (const FVector2f& O : { FVector2f(1.f, 1.5f), FVector2f(-1.f, 1.f), FVector2f(0.f, 2.5f) })
		FSlateDrawElement::MakeText(Out, L, G.ToPaintGeometry(S, FSlateLayoutTransform(P + O)), T, F, ESlateDrawEffect::None, FLinearColor(0, 0, 0, 0.32f * C.A));
	FSlateDrawElement::MakeText(Out, L + 1, G.ToPaintGeometry(S, FSlateLayoutTransform(P)), T, F, ESlateDrawEffect::None, C);
}

/** A line in the middle of the picture; words in square brackets are drawn as keys. */
void SDinoHud::PaintKeys(FSlateWindowElementList& Out, int32 L, const FGeometry& G, const FString& T, int32 Size, float Y, float Al) const
{
	const TSharedRef<FSlateFontMeasure> M = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
	const FSlateFontInfo F = DinoUI::Font(TEXT("Regular"), Size), Fk = DinoUI::Font(TEXT("Medium"), FMath::RoundToInt32(Size * 0.8f));
	struct FPart { FString S; bool bKey; float W; };
	TArray<FPart> Parts;
	FString Rest = T;
	float Sum = 0.f;
	const float Pad = Size * 0.42f, Gap = Size * 0.3f, Hk = Size * 1.62f;
	while (!Rest.IsEmpty())
	{
		int32 A0 = INDEX_NONE, B0 = INDEX_NONE;
		const bool bKey = Rest.FindChar(TEXT('['), A0) && Rest.FindChar(TEXT(']'), B0) && B0 > A0;
		const FString Before = bKey ? Rest.Left(A0) : Rest;
		if (!Before.IsEmpty()) Parts.Add({ Before, false, (float)M->Measure(Before, F).X });
		if (!bKey) break;
		const FString K = Rest.Mid(A0 + 1, B0 - A0 - 1);
		Parts.Add({ K, true, FMath::Max(Hk, (float)M->Measure(K, Fk).X + Pad * 2.f) + Gap });
		Rest = Rest.Mid(B0 + 1);
	}
	for (const FPart& P : Parts) Sum += P.W;
	const float Wide = G.GetLocalSize().X, K = FMath::Min(1.f, (Wide - 80.f) / FMath::Max(1.f, Sum));
	float X = Wide * 0.5f - Sum * 0.5f * K;
	// Readable over snow, sky and dark forest alike.
	Box(Out, L, G, FVector2f(X - 26.f, Y - 11.f), FVector2f(Sum * K + 52.f, Hk + 20.f), DinoUI::Shade.CopyWithNewOpacity(0.55f * Al));
	for (const FPart& P : Parts)
	{
		const FSlateFontInfo& Fp = P.bKey ? Fk : F;
		const float Ht = (float)M->GetMaxCharacterHeight(Fp);
		if (P.bKey)
		{
			const float W = P.W - Gap;
			Box(Out, L + 1, G, FVector2f(X, Y), FVector2f(W, Hk), Ink.CopyWithNewOpacity(0.85f * Al));
			Box(Out, L + 2, G, FVector2f(X + 1.5f, Y + 1.5f), FVector2f(W - 3.f, Hk - 3.f), FLinearColor(0.03f, 0.03f, 0.022f, Al));
			FSlateDrawElement::MakeText(Out, L + 3, G.ToPaintGeometry(FVector2f(W, Hk), FSlateLayoutTransform(FVector2f(X + (W - (float)M->Measure(P.S, Fk).X) * 0.5f, Y + (Hk - Ht) * 0.5f))), P.S, Fk, ESlateDrawEffect::None, Ink.CopyWithNewOpacity(Al));
		}
		else FSlateDrawElement::MakeText(Out, L + 3, G.ToPaintGeometry(FVector2f(P.W, Hk), FSlateLayoutTransform(FVector2f(X, Y + (Hk - Ht) * 0.5f))), P.S, F, ESlateDrawEffect::None, Ink.CopyWithNewOpacity(Al));
		X += P.W * K;
	}
}

void SDinoHud::PaintBinoculars(FSlateWindowElementList& Out, int32 L, const FGeometry& G, float Al) const
{
	// Two overlapping round fields: a ring of triangles from their common outline to beyond the screen.
	const FVector2f S(G.GetLocalSize()), C = S * 0.5f;
	const float R = S.Y * FMath::Lerp(0.95f, 0.47f, Al), Off = R * 0.62f, Far = S.Size();
	const FSlateResourceHandle Hnd = FSlateApplication::Get().GetRenderer()->GetResourceHandle(*White());
	TArray<FSlateVertex> V;
	TArray<SlateIndex> Ix;
	constexpr int32 N = 160;
	const FSlateRenderTransform& X = G.GetAccumulatedRenderTransform();
	for (int32 i = 0; i <= N; ++i)
	{
		const float T = i * UE_TWO_PI / N;
		const FVector2f D(FMath::Cos(T), FMath::Sin(T));
		// Distance from the centre to the circle on this side.
		const float Px = Off * FMath::Abs(D.X);
		const float Edge = Px + FMath::Sqrt(FMath::Max(0.f, R * R - Off * Off + Px * Px));
		const float Rr[4] = { Edge * 0.93f, Edge * 0.985f, Edge * 1.01f, Far };
		const float Aa[4] = { 0.f, 0.55f, 1.f, 1.f };
		for (int32 k = 0; k < 4; ++k) V.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(X, C + D * Rr[k], FVector2f(0.5f, 0.5f), FLinearColor(0.004f, 0.004f, 0.004f, Aa[k] * Al).ToFColor(true)));
		if (i == N) break;
		for (int32 k = 0; k < 3; ++k)
		{
			const SlateIndex A0 = (SlateIndex)(i * 4 + k), B0 = (SlateIndex)((i + 1) * 4 + k);
			Ix.Append({ A0, (SlateIndex)(A0 + 1), B0, B0, (SlateIndex)(A0 + 1), (SlateIndex)(B0 + 1) });
		}
	}
	FSlateDrawElement::MakeCustomVerts(Out, L, Hnd, V, Ix, nullptr, 0, 0);
}

int32 SDinoHud::OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 L, const FWidgetStyle&, bool) const
{
	const UDinoDirector* D = Director.Get();
	const ADinoHunterCharacter* H = D ? D->Hunter() : nullptr;
	if (!H) return L;
	const FVector2f S(G.GetLocalSize());
	const bool bEye = D->Flow() != EDinoFlow::Menu && !D->IsTrophyView() && !D->IsBulletView();
	if (bEye && H->BinocularsAlpha() > 0.01f) PaintBinoculars(Out, L, G, DinoGame::MinJerk(H->BinocularsAlpha()));
	L += 1;
	if (!D->HudAllowed() || D->Flow() == EDinoFlow::Menu) return L;

	if (ThreadShow > 0.01f && Rope.Num() > 2)
	{
		const APlayerController* PC = D->GetWorld()->GetFirstPlayerController();
		TArray<FVector2f> Pts;
		const float Px = FMath::Max(0.01f, G.Scale);
		for (const FVector& W : Rope)
		{
			FVector2D Sc;
			if (PC && PC->ProjectWorldLocationToScreen(W, Sc, true)) Pts.Add(FVector2f(Sc) / Px);
		}
		const float Light = FMath::Lerp(0.10f, 1.f, UDinoEnvSubsystem::State(H).DayLight);
		if (Pts.Num() > 2)
		{
			FSlateDrawElement::MakeLines(Out, L, G.ToPaintGeometry(), Pts, ESlateDrawEffect::None, FLinearColor(0.02f, 0.015f, 0.01f, 0.5f * ThreadShow), true, 3.f);
			FSlateDrawElement::MakeLines(Out, L + 1, G.ToPaintGeometry(), Pts, ESlateDrawEffect::None, FLinearColor(0.60f * Light, 0.16f * Light, 0.09f * Light, 0.95f * ThreadShow), true, 1.7f);
		}
	}
	L += 2;

	const bool bRifle = H->Rifle->IsVisible();
	if (bRifle && AmmoShow > 0.f && bEye)
	{
		// Cartridges standing in the corner, one for each round in the rifle.
		const float Al = FMath::Min(1.f, AmmoShow);
		const int32 In = H->Rifle->RoundsInMagazine() + (H->Rifle->ChamberLoaded() ? 1 : 0);
		const float X0 = S.X - 108.f, Y0 = S.Y - 110.f, Q = 1.45f;
		for (int32 i = 0; i < 5; ++i)
		{
			const bool bFull = i < In;
			const FVector2f P(X0 - i * 13.f * Q, Y0);
			Box(Out, L, G, P + FVector2f(-1.f, 11.f) * Q, FVector2f(8.f, 27.f) * Q, FLinearColor(0, 0, 0, 0.25f * Al));
			Box(Out, L + 1, G, P + FVector2f(0.f, 12.f) * Q, FVector2f(6.f, 25.f) * Q, bFull ? FLinearColor(0.55f, 0.36f, 0.13f, 0.95f * Al) : A(Ink, 0.16f * Al));
			if (bFull) Box(Out, L + 1, G, P + FVector2f(1.f, 3.f) * Q, FVector2f(4.f, 9.f) * Q, FLinearColor(0.42f, 0.17f, 0.08f, 0.95f * Al));
		}
		PaintText(Out, L, G, FString::FromInt(H->Rifle->RoundsCarried()), DinoUI::Font(TEXT("Regular"), 24), FVector2f(X0 + 24.f, Y0 + 17.f), 0.f, A(Ink, 0.8f * Al));
	}
	if (BreathShow > 0.f)
	{
		const float W = 220.f * FMath::Clamp(H->Rifle->BreathLeft(), 0.f, 1.f);
		const FLinearColor C = H->Rifle->BreathLeft() < 0.25f ? Amber : Ink;
		Box(Out, L, G, FVector2f(S.X * 0.5f - 111.f, S.Y * 0.90f - 1.f), FVector2f(222.f, 6.f), FLinearColor(0, 0, 0, 0.35f * BreathShow));
		Box(Out, L + 1, G, FVector2f(S.X * 0.5f - W * 0.5f, S.Y * 0.90f), FVector2f(W, 4.f), A(C, 0.9f * BreathShow));
	}
	if (UseShow > 0.f)
	{
		PaintKeys(Out, L, G, TEXT("[E] ") + UseText, 23, S.Y * 0.775f, 0.96f * UseShow);
	}
	const float Na = H->NoteAlpha();
	if (Na > 0.f)
	{
		TArray<FString> Lines;
		H->NoteText().ParseIntoArrayLines(Lines);
		float Y = S.Y * 0.845f, Wide = 0.f;
		for (int32 i = 0; i < Lines.Num(); ++i) Wide = FMath::Max(Wide, (float)FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Lines[i], DinoUI::Font(TEXT("Regular"), i ? 23 : 27)).X);
		Box(Out, L, G, FVector2f((S.X - Wide) * 0.5f - 26.f, Y - 9.f), FVector2f(Wide + 52.f, Lines.Num() * 45.f + 12.f), A(Shade, 0.5f * Na));
		for (int32 i = 0; i < Lines.Num(); ++i)
		{
			PaintText(Out, L, G, Lines[i], DinoUI::Font(TEXT("Regular"), i ? 23 : 27), FVector2f(S.X * 0.5f, Y), 0.5f, i ? FLinearColor(0.84f, 0.55f, 0.33f, Na) : A(Ink, Na));
			Y += 45.f;
		}
	}
	if (BannerShow > 0.f) PaintText(Out, L, G, BannerText, DinoUI::Font(TEXT("Light"), 34), FVector2f(S.X * 0.5f, S.Y * 0.30f), 0.5f, A(Ink, BannerShow));

	if (const UDinoGuide* Guide = UDinoGuide::Get(D); Guide && GuideShow > 0.f && Guide->Alpha() > 0.f && !Guide->Text().IsEmpty())
		PaintKeys(Out, L, G, Guide->Text(), 24, S.Y * 0.085f, Guide->Alpha() * GuideShow);

	if (HintShow > 0.01f)
	{
		static const TCHAR* K[][2] = { { TEXT("W A S D"), DINO_LABEL(TEXT("идти"), TEXT("move")) }, { TEXT("Shift"), DINO_LABEL(TEXT("бег, в прицеле задержка дыхания"), TEXT("run, hold breath when aiming")) }, { TEXT("C, Ctrl"), DINO_LABEL(TEXT("пригнуться"), TEXT("crouch")) }, { TEXT("Z"), DINO_LABEL(TEXT("лечь"), TEXT("prone")) }, { DINO_LABEL(TEXT("Пробел"), TEXT("Space")), DINO_LABEL(TEXT("прыжок"), TEXT("jump")) },
			{ DINO_LABEL(TEXT("Правая кнопка"), TEXT("Right button")), DINO_LABEL(TEXT("прицел, колесо меняет кратность"), TEXT("aim, use wheel to zoom")) }, { DINO_LABEL(TEXT("Левая кнопка"), TEXT("Left button")), DINO_LABEL(TEXT("выстрел"), TEXT("fire")) }, { TEXT("R"), DINO_LABEL(TEXT("дозарядить"), TEXT("reload")) }, { TEXT("V"), DINO_LABEL(TEXT("осмотреть винтовку"), TEXT("inspect rifle")) },
			{ TEXT("Tab, B"), DINO_LABEL(TEXT("бинокль"), TEXT("binoculars")) }, { TEXT("F"), DINO_LABEL(TEXT("фонарь"), TEXT("flashlight")) }, { TEXT("E"), DINO_LABEL(TEXT("след, трофей, костёр"), TEXT("track, trophy, campfire")) }, { TEXT("J"), DINO_LABEL(TEXT("журнал"), TEXT("journal")) }, { TEXT("Esc"), DINO_LABEL(TEXT("меню"), TEXT("menu")) }, { TEXT("H"), DINO_LABEL(TEXT("скрыть подсказку"), TEXT("hide help")) } };
		const float RowH = 38.f, W = 660.f, Hh = UE_ARRAY_COUNT(K) * RowH + 44.f, X = 54.f, Y = S.Y - Hh - 54.f;
		Box(Out, L, G, FVector2f(X, Y), FVector2f(W, Hh), A(Shade, 0.74f * HintShow));
		for (int32 i = 0; i < UE_ARRAY_COUNT(K); ++i)
		{
			const float Yy = Y + 21.f + i * RowH;
			FSlateDrawElement::MakeText(Out, L + 1, G.ToPaintGeometry(FVector2f(W, RowH), FSlateLayoutTransform(FVector2f(X + 28.f, Yy))), K[i][0], DinoUI::Font(TEXT("Medium"), 19), ESlateDrawEffect::None, A(Ink, HintShow));
			FSlateDrawElement::MakeText(Out, L + 1, G.ToPaintGeometry(FVector2f(W, RowH), FSlateLayoutTransform(FVector2f(X + 235.f, Yy))), K[i][1], DinoUI::Font(TEXT("Regular"), 19), ESlateDrawEffect::None, A(Ink, 0.88f * HintShow));
		}
	}
	return L + 2;
}

// ---------------------------------------------------------------- panels

void SDinoRoot::Construct(const FArguments& Args)
{
	Director = Args._Director;
	ChildSlot
	[
		SNew(SOverlay)
		+ SOverlay::Slot()[SNew(SDinoHud, Director.Get())]
		+ SOverlay::Slot()
		[
			SNew(SImage).Image(White()).Visibility_Lambda([this] { return Director.IsValid() && Director->Black() > 0.002f ? EVisibility::HitTestInvisible : EVisibility::Collapsed; })
			.ColorAndOpacity_Lambda([this] { return FSlateColor(FLinearColor(0, 0, 0, Director.IsValid() ? Director->Black() : 1.f)); })
		]
		+ SOverlay::Slot()
		[
			SNew(SDinoBook,Director.Get(),EDinoPage::Inspection)
			.Visibility_Lambda([this] { return Director.IsValid() && Director->IsTrophyView() && Director->HudAllowed() ? EVisibility::HitTestInvisible : EVisibility::Collapsed; })
		]
		+ SOverlay::Slot()
		[
			SNew(SDinoBook,Director.Get(),EDinoPage::Loading)
			.Visibility_Lambda([this] { return Director.IsValid() && Director->SceneTime() < 0.f && (!Director->Params().IsCaptureRun() || FParse::Param(FCommandLine::Get(), TEXT("LoadSnap"))) ? EVisibility::HitTestInvisible : EVisibility::Collapsed; })
		]
		+ SOverlay::Slot()[SAssignNew(Host, SBox)]
	];
	SetVisibility(EVisibility::SelfHitTestInvisible);
}

FReply SDinoRoot::OnKeyDown(const FGeometry&, const FKeyEvent& K)
{
	UDinoDirector* D = Director.Get();
	if (!D || D->Panel() == EDinoPanel::None) return FReply::Unhandled();
	const FKey Key = K.GetKey();
	UDinoJournal* J = UDinoJournal::Get(D);
	if (D->Panel() == EDinoPanel::Journal && J)
	{
		if (Key == EKeys::J || Key == EKeys::Escape || Key == EKeys::E) { J->Close(); return FReply::Handled(); }
		if (Key == EKeys::Left || Key == EKeys::A) { J->SetPage(J->Page() - 1); return FReply::Handled(); }
		if (Key == EKeys::Right || Key == EKeys::D) { J->SetPage(J->Page() + 1); return FReply::Handled(); }
	}
	if (Key == EKeys::Escape) { DinoUI::Click(D); D->PanelBack(); return FReply::Handled(); }
	const int32 Dy = Key == EKeys::Down || Key == EKeys::S || (Key == EKeys::Tab && !K.IsShiftDown()) ? 1 : Key == EKeys::Up || Key == EKeys::W || Key == EKeys::Tab ? -1 : 0;
	const int32 Dx = Key == EKeys::Right || Key == EKeys::D ? 1 : Key == EKeys::Left || Key == EKeys::A ? -1 : 0;
	if (Dx || Dy) { MoveFocus(Dx, Dy); return FReply::Handled(); }
	if (Key == EKeys::Enter || Key == EKeys::SpaceBar) { MoveFocus(0, 1); return FReply::Handled(); }
	return FReply::Unhandled();
}

namespace
{
	void Choices(const TSharedRef<SWidget>& In, TArray<TSharedRef<SWidget>>& Out)
	{
		if (!In->GetVisibility().IsVisible()) return;
		if (In->GetType() == TEXT("SDinoItem") || In->GetType() == TEXT("SDinoSlide")) { Out.Add(In); return; }
		FChildren* C = In->GetChildren();
		for (int32 i = 0; C && i < C->Num(); ++i) Choices(C->GetChildAt(i), Out);
	}
}

TSharedPtr<SWidget> SDinoRoot::FirstChoice()
{
	TArray<TSharedRef<SWidget>> L;
	if (Host) Choices(Host.ToSharedRef(), L);
	return L.Num() ? TSharedPtr<SWidget>(L[0]) : TSharedPtr<SWidget>(SharedThis(this));
}

/** Up and down go through the lines, left and right through the choices of a line; at the end it begins again. */
void SDinoRoot::MoveFocus(int32 Dx, int32 Dy)
{
	TArray<TSharedRef<SWidget>> L;
	if (Host) Choices(Host.ToSharedRef(), L);
	if (!L.Num()) return;
	auto Mid = [](const TSharedRef<SWidget>& W) { const FGeometry& G = W->GetCachedGeometry(); return FVector2f(G.LocalToAbsolute(FVector2f(0.f, G.GetLocalSize().Y * 0.5f))); };
	const int32 Now = L.IndexOfByPredicate([](const TSharedRef<SWidget>& W) { return W->HasKeyboardFocus(); });
	int32 To = 0;
	if (Now >= 0)
	{
		const FVector2f A0 = Mid(L[Now]);
		float Best = 1e9f;
		To = Now;
		for (int32 Pass = 0; Pass < 2 && To == Now; ++Pass)
			for (int32 i = 0; i < L.Num(); ++i)
			{
				const FVector2f V = Mid(L[i]) - A0;
				const float Along = Dy ? V.Y * Dy : V.X * Dx, Off = Dy ? FMath::Abs(V.X) : FMath::Abs(V.Y);
				if (i == Now || (Dx && Off > 6.f)) continue;
				// The second pass jumps to the other end.
				if (Pass == 0 ? Along < 6.f : (Dx != 0 || Along > -6.f)) continue;
				const float Cost = Along * 10.f + Off;
				if (Cost < Best) { Best = Cost; To = i; }
			}
	}
	FSlateApplication::Get().SetKeyboardFocus(L[To], EFocusCause::Navigation);
}

void SDinoRoot::Build(EDinoPanel P)
{
	SetVisibility(P == EDinoPanel::None ? EVisibility::SelfHitTestInvisible : EVisibility::Visible);
	bPlainBook = false;
	TSharedRef<SWidget> W = SNullWidget::NullWidget;
	switch (P)
	{
	case EDinoPanel::Main: W = MainMenu(); break;
	case EDinoPanel::Pause: W = PauseMenu(); break;
	case EDinoPanel::Settings: W = Settings(); break;
	case EDinoPanel::Keys: W = Keys(); break;
	case EDinoPanel::Rest:
		if (UDinoDirector* D = Director.Get())
		{
			const FDinoEnvState& S = UDinoEnvSubsystem::State(D);
			RestHour = FMath::GridSnap(FMath::Fmod(S.Hour + 8.f, 24.f), 0.25f);
			RestSeason = S.Season();
			RestWeather = EDinoWeather::Clear;
		}
		W = Rest();
		break;
	case EDinoPanel::Journal:
		if (UDinoJournal* J = UDinoJournal::Get(Director.Get()))
		{
			if (J->Illustration(TEXT("fieldbook_paper"))) W = SNew(SDinoBook, Director.Get(), EDinoPage::Journal);
			else if (UDinoJournal::MakeView) W = UDinoJournal::MakeView(*J);
			else { bPlainBook = true; W = PlainJournal(); }
		}
		break;
	default: break;
	}
	Host->SetContent(W);
}

void SDinoRoot::PageTurned() { if (bPlainBook) Host->SetContent(PlainJournal()); else Host->Invalidate(EInvalidateWidgetReason::Paint); }

TSharedRef<SWidget> SDinoRoot::Column(const FString& Title, TSharedRef<SWidget> Body, float Width) const
{
	return SNew(SOverlay)
		+ SOverlay::Slot().HAlign(HAlign_Left)[SNew(SBox).WidthOverride(Width)[SNew(SDinoShade).From(0.90f).Middle(0.72f)]]
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Center).Padding(130, 0, 0, 0)
		[
			SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 34)[Text(Title, TEXT("Light"), 59, Ink)]
			+ SVerticalBox::Slot().AutoHeight()[Body]
		];
}

TSharedRef<SWidget> SDinoRoot::MainMenu()
{
	TWeakObjectPtr<UDinoDirector> D = Director;
	const UDinoJournal* J = UDinoJournal::Get(D.Get());
	const bool bSaved = J && J->HasSave();
	TSharedRef<SVerticalBox> B = SNew(SVerticalBox);
	auto Add = [&](const FString& L, TFunction<void(UDinoDirector&)> F)
	{
		B->AddSlot().AutoHeight().Padding(0, 9)[SNew(SDinoItem).Size(30).Label(L).OnChosen_Lambda([D, F] { if (D.IsValid()) { DinoUI::Click(D.Get()); F(*D); } })];
	};
	if (bSaved) Add(DINO_MESSAGE(TEXT("Продолжить охоту, трофеев %d из 7"), TEXT("Continue hunt, %d of 7 trophies"), J->NumTaken()), [](UDinoDirector& X) { X.ContinueGame(); });
	if (!bSaved || J->NumTaken() == 0) Add(DINO_LABEL(TEXT("Новая охота"), TEXT("New hunt")), [](UDinoDirector& X) { X.StartNewGame(); });
	else
	{
		// A full journal is not thrown away by one wrong click.
		const TSharedRef<bool> Sure = MakeShared<bool>(false);
		const FString Ask = DINO_MESSAGE(TEXT("Стереть журнал (трофеев: %d) и начать заново?"), TEXT("Clear journal (%d trophies) and start over?"), J->NumTaken());
		B->AddSlot().AutoHeight().Padding(0, 9)[SNew(SDinoItem).Size(30).Label_Lambda([Sure, Ask] { return *Sure ? Ask : FString(DINO_LABEL(TEXT("Новая охота"), TEXT("New hunt"))); }).OnChosen_Lambda([D, Sure]
		{
			if (!D.IsValid()) return;
			DinoUI::Click(D.Get());
			if (*Sure) D->StartNewGame();
			*Sure = true;
		})];
	}
	Add(DINO_LABEL(TEXT("Настройки"), TEXT("Settings")), [](UDinoDirector& X) { X.ShowPanel(EDinoPanel::Settings); });
	Add(DINO_LABEL(TEXT("Управление"), TEXT("Controls")), [](UDinoDirector& X) { X.ShowPanel(EDinoPanel::Keys); });
	Add(DINO_LABEL(TEXT("Выход"), TEXT("Exit")), [](UDinoDirector& X) { X.Quit(); });
	return Column(TEXT("Dino Hunter"), B);
}

TSharedRef<SWidget> SDinoRoot::PauseMenu()
{
	TWeakObjectPtr<UDinoDirector> D = Director;
	TSharedRef<SVerticalBox> B = SNew(SVerticalBox);
	auto Add = [&](const FString& L, TFunction<void(UDinoDirector&)> F)
	{
		B->AddSlot().AutoHeight().Padding(0, 9)[SNew(SDinoItem).Size(30).Label(L).OnChosen_Lambda([D, F] { if (D.IsValid()) { DinoUI::Click(D.Get()); F(*D); } })];
	};
	Add(DINO_LABEL(TEXT("Вернуться к охоте"), TEXT("Resume hunt")), [](UDinoDirector& X) { X.ShowPanel(EDinoPanel::None); });
	Add(DINO_LABEL(TEXT("Настройки"), TEXT("Settings")), [](UDinoDirector& X) { X.ShowPanel(EDinoPanel::Settings); });
	Add(DINO_LABEL(TEXT("Управление"), TEXT("Controls")), [](UDinoDirector& X) { X.ShowPanel(EDinoPanel::Keys); });
	Add(DINO_LABEL(TEXT("Главное меню"), TEXT("Main menu")), [](UDinoDirector& X) { X.ToMainMenu(); });
	Add(DINO_LABEL(TEXT("Выход из игры"), TEXT("Quit game")), [](UDinoDirector& X) { X.Quit(); });
	const FDinoEnvState& S = UDinoEnvSubsystem::State(D.Get());
	const UDinoJournal* J = UDinoJournal::Get(D.Get());
	FString Where = DINO_MESSAGE(TEXT("Трофеев %d из 7"), TEXT("Trophies %d of 7"), J ? J->NumTaken() : 0);
	if (const ADinoHunterCharacter* H = D.IsValid() ? D->Hunter() : nullptr; H && FDinoWorldMap::Get().IsLoaded())
	{
		const FVector Camp = FDinoWorldMap::Get().PlaceCenter(EDinoPlace::Camp);
		if (const double M = FVector::Dist2D(Camp, H->Feet()) * 0.01; M > 25.0) Where += DINO_MESSAGE(TEXT(". Лагерь %s, %.0f м"), TEXT(". Camp %s, %.0f m"), *UDinoGuide::Bearing(*H, Camp, false), M);
	}
	B->AddSlot().AutoHeight().Padding(0, 30, 0, 0)[Text(Where, TEXT("Regular"), 21, DinoUI::Dim)];
	return Column(FString::Printf(TEXT("%s, %s"), *DinoGame::ClockText(S.Hour), *DinoGame::Lower(DinoGame::NameRu(S.Season()))), B);
}

TSharedRef<SWidget> SDinoRoot::Settings()
{
	TWeakObjectPtr<UDinoDirector> D = Director;
	UDinoGameSettings* S = UDinoGameSettings::Get();
	TSharedRef<SVerticalBox> B = SNew(SVerticalBox);
	auto Row = [&](const FString& L, TSharedRef<SWidget> W)
	{
		B->AddSlot().AutoHeight().Padding(0, 3)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[SNew(SBox).WidthOverride(430)[Text(L, TEXT("Regular"), 22, DinoUI::Dim)]]
			+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[W]
		];
	};
	auto Slide = [&](const FString& L, float Min, float Max, float Step, TFunction<float()> Get, TFunction<void(float, bool)> Set, TFunction<FString(float)> Show)
	{
		TSharedRef<SDinoSlide> W = SNew(SDinoSlide).Min(Min).Max(Max).Step(Step).Value_Lambda([Get] { return Get(); });
		W->Changed = Set;
		Row(L, SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().AutoWidth()[W]
			+ SHorizontalBox::Slot().AutoWidth().Padding(20, 0, 0, 0).VAlign(VAlign_Center)[SNew(STextBlock).Font(DinoUI::Font(TEXT("Regular"), 22)).ColorAndOpacity(Ink).Text_Lambda([Get, Show] { return FText::FromString(Show(Get())); })]);
	};
	auto Percent = [](float V) { return FString::Printf(TEXT("%d%%"), FMath::RoundToInt(V * 100.f)); };
	Slide(DINO_LABEL(TEXT("Чувствительность мыши"), TEXT("Mouse sensitivity")), 0.2f, 3.f, 0.05f, [S] { return S->MouseSensitivity; }, [S](float V, bool) { S->MouseSensitivity = V; }, Percent);
	Row(DINO_LABEL(TEXT("Инверсия мыши"), TEXT("Invert mouse")), Choice<bool>({ false, true }, [S] { return S->bInvertMouse; }, [S](bool V) { S->bInvertMouse = V; }, [](bool V) { return FString(V ? DINO_LABEL(TEXT("Да"), TEXT("Yes")) : DINO_LABEL(TEXT("Нет"), TEXT("No"))); }));
	Slide(DINO_LABEL(TEXT("Угол обзора"), TEXT("Field of view")), 65.f, 100.f, 1.f, [S] { return S->FieldOfView; }, [S](float V, bool) { S->FieldOfView = V; }, [](float V) { return FString::Printf(TEXT("%d°"), FMath::RoundToInt(V)); });
	// Window: 0 is the whole screen without a frame, otherwise the height of a window that fits on this screen.
	std::initializer_list<int32> Sizes = { 0, 720, 900, 1080 };
	Row(DINO_LABEL(TEXT("Экран"), TEXT("Display")), Choice<int32>(Sizes, [S] { return S->GetFullscreenMode() != EWindowMode::Windowed ? 0 : S->GetScreenResolution().Y; }, [S](int32 V)
	{
		S->SetFullscreenMode(V ? EWindowMode::Windowed : EWindowMode::WindowedFullscreen);
		S->SetScreenResolution(V ? FIntPoint(V * 16 / 9, V) : S->GetDesktopResolution());
		S->ApplyResolutionSettings(false);
	}, [](int32 V) { return V ? FString::Printf(TEXT("%d × %d"), V * 16 / 9, V) : FString(DINO_LABEL(TEXT("Весь экран"), TEXT("Fullscreen"))); }));
	Row(DINO_LABEL(TEXT("Вертикальная синхронизация"), TEXT("Vertical sync")), Choice<bool>({ false, true }, [S] { return S->IsVSyncEnabled(); }, [S](bool V) { S->SetVSyncEnabled(V); S->ApplyNonResolutionSettings(); }, [](bool V) { return FString(V ? DINO_LABEL(TEXT("Включена"), TEXT("On")) : DINO_LABEL(TEXT("Выключена"), TEXT("Off"))); }));
	Row(DINO_LABEL(TEXT("Качество графики"), TEXT("Graphics quality")), Choice<int32>({ 0, 1, 2, 3 }, [S] { return S->QualityLevel; }, [S](int32 V) { S->QualityLevel = V; S->Push(true); }, [](int32 V)
	{
		static const TCHAR* N[] = { DINO_LABEL(TEXT("Низкое"), TEXT("Low")), DINO_LABEL(TEXT("Среднее"), TEXT("Medium")), DINO_LABEL(TEXT("Высокое"), TEXT("High")), DINO_LABEL(TEXT("Эпическое"), TEXT("Epic")) };
		return FString(N[V & 3]);
	}));
	Slide(DINO_LABEL(TEXT("Масштаб разрешения"), TEXT("Resolution scale")), 50.f, 100.f, 1.f, [S] { return S->RenderScale; }, [S](float V, bool bLast) { S->RenderScale = V; if (bLast) S->Push(true); }, [](float V) { return FString::Printf(TEXT("%d%%"), FMath::RoundToInt(V)); });
	Slide(DINO_LABEL(TEXT("Громкость"), TEXT("Volume")), 0.f, 1.f, 0.01f, [S] { return S->Volume; }, [S](float V, bool) { S->Volume = V; S->Push(false); }, Percent);
	Row(DINO_LABEL(TEXT("Камера за пулей"), TEXT("Bullet camera")), Choice<bool>({ true, false }, [S] { return S->bBulletCamera; }, [S](bool V) { S->bBulletCamera = V; }, [](bool V) { return FString(V ? DINO_LABEL(TEXT("Включена"), TEXT("On")) : DINO_LABEL(TEXT("Выключена"), TEXT("Off"))); }));
	Row(DINO_LABEL(TEXT("Подсказки в игре"), TEXT("Hints")), Choice<bool>({ true, false }, [S] { return S->bHints; }, [S](bool V) { S->bHints = V; }, [](bool V) { return FString(V ? DINO_LABEL(TEXT("Показывать"), TEXT("Show")) : DINO_LABEL(TEXT("Только по H"), TEXT("H key only"))); }));
	B->AddSlot().AutoHeight().Padding(0, 24, 0, 0)[SNew(SDinoItem).Size(27).Label(FString(DINO_LABEL(TEXT("Назад"), TEXT("Back")))).OnChosen_Lambda([D] { if (D.IsValid()) D->PanelBack(); })];
	B->AddSlot().AutoHeight().Padding(0, 6, 0, 0)[SNew(SDinoItem).Size(24).Label(FString(DINO_LABEL(TEXT("Вернуть исходные"), TEXT("Restore defaults")))).OnChosen_Lambda([S] { S->SetToDefaults(); S->Push(true); })];
	return Column(DINO_LABEL(TEXT("Настройки"), TEXT("Settings")), B, 1500.f);
}

TSharedRef<SWidget> SDinoRoot::Keys()
{
	TWeakObjectPtr<UDinoDirector> D = Director;
	static const TCHAR* K[][2] = { { DINO_LABEL(TEXT("W A S D, мышь"), TEXT("W A S D, mouse")), DINO_LABEL(TEXT("идти и смотреть"), TEXT("move and look")) }, { TEXT("Shift"), DINO_LABEL(TEXT("бежать; в прицеле задержать дыхание"), TEXT("run, hold breath when aiming")) }, { DINO_LABEL(TEXT("C или Ctrl"), TEXT("C or Ctrl")), DINO_LABEL(TEXT("пригнуться"), TEXT("crouch")) }, { TEXT("Z"), DINO_LABEL(TEXT("лечь"), TEXT("prone")) },
		{ DINO_LABEL(TEXT("Пробел"), TEXT("Space")), DINO_LABEL(TEXT("перепрыгнуть, подняться"), TEXT("jump or climb")) }, { DINO_LABEL(TEXT("Правая кнопка мыши"), TEXT("Right mouse button")), DINO_LABEL(TEXT("прицелиться, колесо меняет кратность"), TEXT("aim, use the wheel to zoom")) }, { DINO_LABEL(TEXT("Левая кнопка мыши"), TEXT("Left mouse button")), DINO_LABEL(TEXT("выстрелить"), TEXT("fire")) }, { TEXT("R"), DINO_LABEL(TEXT("дозарядить по одному патрону"), TEXT("load one round")) },
		{ TEXT("V"), DINO_LABEL(TEXT("осмотреть винтовку"), TEXT("inspect rifle")) }, { TEXT("Tab, B"), DINO_LABEL(TEXT("бинокль"), TEXT("binoculars")) }, { TEXT("F"), DINO_LABEL(TEXT("фонарь"), TEXT("flashlight")) }, { TEXT("E"), DINO_LABEL(TEXT("рассмотреть след или кровь, трофей, сесть к костру"), TEXT("inspect tracks, blood or trophies, rest at camp")) }, { TEXT("J"), DINO_LABEL(TEXT("охотничий журнал"), TEXT("field journal")) }, { TEXT("Esc"), DINO_LABEL(TEXT("меню"), TEXT("menu")) }, { TEXT("H"), DINO_LABEL(TEXT("подсказка поверх игры"), TEXT("show controls")) } };
	TSharedRef<SVerticalBox> B = SNew(SVerticalBox);
	for (const auto& R : K)
	{
		B->AddSlot().AutoHeight().Padding(0, 6)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(330)[Text(R[0], TEXT("Medium"), 21, Ink)]]
			+ SHorizontalBox::Slot().AutoWidth()[Text(R[1], TEXT("Regular"), 21, DinoUI::Dim)]
		];
	}
	B->AddSlot().AutoHeight().Padding(0, 24, 0, 0)[SNew(SDinoItem).Size(27).Label(FString(DINO_LABEL(TEXT("Назад"), TEXT("Back")))).OnChosen_Lambda([D] { if (D.IsValid()) D->PanelBack(); })];
	return Column(DINO_LABEL(TEXT("Управление"), TEXT("Controls")), B, 1500.f);
}

TSharedRef<SWidget> SDinoRoot::Rest()
{
	TWeakObjectPtr<UDinoDirector> D = Director;
	TSharedRef<SDinoDay> Day = SNew(SDinoDay).Hour_Lambda([this] { return RestHour; }).Season_Lambda([this] { return (int32)RestSeason; });
	Day->Changed = [this](float H) { RestHour = H; };
	return SNew(SOverlay)
		+ SOverlay::Slot().VAlign(VAlign_Bottom)[SNew(SBox).HeightOverride(620.f)[SNew(SDinoShade).Vertical(true).From(0.f).Middle(0.62f).To(0.88f)]]
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Bottom).Padding(0, 0, 0, 34)
		[
			SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
			[
				SNew(STextBlock).Font(DinoUI::Font(TEXT("Light"), 60)).ColorAndOpacity(Ink).Text_Lambda([this] { return FText::FromString(DinoGame::ClockText(RestHour)); })
			]
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(0, 3, 0, 7)[Day]
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(26, 4, 0, 0)
			[
				Choice<EDinoWeather>({ EDinoWeather::Clear, EDinoWeather::Fog, EDinoWeather::Rain, EDinoWeather::Storm, EDinoWeather::Snow }, [this] { return RestWeather; }, [this](EDinoWeather V) { RestWeather = V; }, [](EDinoWeather V) { return DinoGame::NameRu(V); }, 27)
			]
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(26, 2, 0, 14)
			[
				Choice<EDinoSeason>({ EDinoSeason::Spring, EDinoSeason::Summer, EDinoSeason::Autumn, EDinoSeason::Winter }, [this] { return RestSeason; }, [this](EDinoSeason V) { RestSeason = V; }, [](EDinoSeason V) { return DinoGame::NameRu(V); }, 27)
			]
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().AutoWidth().Padding(20, 0)[SNew(SDinoItem).Size(30).Label(FString(DINO_LABEL(TEXT("Отдыхать"), TEXT("Rest")))).OnChosen_Lambda([this, D] { if (D.IsValid()) { DinoUI::Click(D.Get()); D->StartRest(RestHour, RestWeather, RestSeason); } })]
				+ SHorizontalBox::Slot().AutoWidth().Padding(20, 0)[SNew(SDinoItem).Size(30).Label(FString(DINO_LABEL(TEXT("Встать"), TEXT("Stand up")))).OnChosen_Lambda([D] { if (D.IsValid()) D->PanelBack(); })]
			]
		];
}

TSharedRef<SWidget> SDinoRoot::PlainJournal()
{
	// Honest text pages until the drawn book registers itself in UDinoJournal::MakeView.
	UDinoJournal* J = UDinoJournal::Get(Director.Get());
	TSharedRef<SVerticalBox> List = SNew(SVerticalBox);
	for (int32 i = 0; i < Dino::NumSpecies; ++i)
	{
		const FDinoTrophy& T = J->Entry((EDinoSpecies)i);
		const FString L = DinoGame::NameRu((EDinoSpecies)i) + (T.bTaken ? TEXT("") : DINO_LABEL(TEXT(", не добыт"), TEXT(", not collected")));
		List->AddSlot().AutoHeight().Padding(0, 2)[SNew(SDinoItem).Size(20).Label(L).Active(i == J->Page()).OnChosen_Lambda([J, i] { J->SetPage(i); })];
	}
	const FDinoTrophy& T = J->Entry((EDinoSpecies)J->Page());
	TSharedRef<SVerticalBox> Page = SNew(SVerticalBox);
	Page->AddSlot().AutoHeight().Padding(0, 0, 0, 20)[Text(DinoGame::NameRu(T.Species), TEXT("Light"), 38, Ink)];
	auto Row = [&](const FString& A0, const FString& B0)
	{
		Page->AddSlot().AutoHeight().Padding(0, 6)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(170)[Text(A0, TEXT("Regular"), 17, DinoUI::Dim)]]
			+ SHorizontalBox::Slot().AutoWidth()[SNew(SBox).MaxDesiredWidth(420)[SNew(STextBlock).AutoWrapText(true).Text(FText::FromString(B0)).Font(DinoUI::Font(TEXT("Regular"), 17)).ColorAndOpacity(Ink)]]
		];
	};
	if (T.bTaken)
	{
		Row(DINO_LABEL(TEXT("Вес"), TEXT("Weight")), T.WeightKg >= 1000.f ? DINO_MESSAGE(TEXT("%.1f т"), TEXT("%.1f t"), T.WeightKg / 1000.f) : DINO_MESSAGE(TEXT("%.0f кг"), TEXT("%.0f kg"), T.WeightKg));
		Row(DINO_LABEL(TEXT("Длина"), TEXT("Length")), DINO_MESSAGE(TEXT("%.1f м"), TEXT("%.1f m"), T.LengthM));
		Row(DINO_LABEL(TEXT("Дистанция"), TEXT("Range")), DINO_MESSAGE(TEXT("%.0f м"), TEXT("%.0f m"), T.DistanceM));
		Row(DINO_LABEL(TEXT("Оценка"), TEXT("Score")), DINO_MESSAGE(TEXT("%s, %.0f из 100"), TEXT("%s, %.0f out of 100"), *T.Grade(), T.Score));
		Row(DINO_LABEL(TEXT("Пуля"), TEXT("Bullet")), T.PathText());
		Row(DINO_LABEL(TEXT("Попаданий"), TEXT("Hits")), FString::FromInt(T.Shots));
		Row(DINO_LABEL(TEXT("Где и когда"), TEXT("When and where")), FString::Printf(TEXT("%s, %s, %s"), *DinoGame::NameRu(T.Place), *DinoGame::Lower(DinoGame::NameRu(T.Season)), *DinoGame::ClockText(T.Hour)));
		if (T.Count > 1) Row(DINO_LABEL(TEXT("Всего добыто"), TEXT("Total collected")), FString::FromInt(T.Count));
	}
	else Page->AddSlot().AutoHeight()[Text(DINO_LABEL(TEXT("Страница пуста."), TEXT("No entry yet.")), TEXT("Regular"), 18, DinoUI::Dim)];
	return SNew(SOverlay)
		+ SOverlay::Slot()[SNew(SDinoShade).From(0.9f).Middle(0.82f).To(0.72f)]
		+ SOverlay::Slot().VAlign(VAlign_Center).HAlign(HAlign_Center)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().AutoWidth().Padding(0, 0, 90, 0)[SNew(SBox).WidthOverride(360)[List]]
			+ SHorizontalBox::Slot().AutoWidth()[SNew(SBox).WidthOverride(620).MinDesiredHeight(420)[Page]]
		];
}
