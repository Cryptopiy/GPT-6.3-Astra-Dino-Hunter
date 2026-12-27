// The whole interface: quiet hints over the picture and the panels (menu, pause, settings, keys, rest, plain journal).
#pragma once

#include "CoreMinimal.h"
#include "DinoTypes.h"
#include "Fonts/SlateFontInfo.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/SLeafWidget.h"

class UDinoDirector;
class ADinoHunterCharacter;
class SBox;
enum class EDinoPanel : uint8;

namespace DinoUI
{
	/** Middle of the menu line that begins with this text, in screen space. For -Play. */
	bool FindItem(const TSharedRef<SWidget>& In, const FString& Label, FVector2D& Middle);
	/** Shared look, also for the pages of the journal. */
	DINOHUNTER_API FSlateFontInfo Font(const TCHAR* Face, int32 Size);     // "Light", "Regular", "Medium", "BoldCondensed"
	DINOHUNTER_API FSlateFontInfo BookFont(const TCHAR* Face, int32 Size); // the printed face of the journal; "Italic" and "Medium" are known
	DINOHUNTER_API extern const FLinearColor Copper, Ink, Dim, Amber, Shade;
}

/** Everything drawn over the running game. Paints only what is needed at this moment. */
class SDinoHud : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoHud) {}
	SLATE_END_ARGS()
	void Construct(const FArguments& Args, UDinoDirector* InDirector);
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(100, 100); }
	virtual void Tick(const FGeometry& Geo, const double Now, const float Dt) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& Geo, const FSlateRect& Cull, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const override;

private:
	void TickThread(float Dt);
	void PaintText(FSlateWindowElementList& Out, int32 Layer, const FGeometry& Geo, const FString& Text, const FSlateFontInfo& F, FVector2f At, float Align, const FLinearColor& C) const;
	void PaintKeys(FSlateWindowElementList& Out, int32 Layer, const FGeometry& Geo, const FString& Text, int32 Size, float Y, float Alpha) const;
	void PaintBinoculars(FSlateWindowElementList& Out, int32 Layer, const FGeometry& Geo, float Alpha) const;

	TWeakObjectPtr<UDinoDirector> Director;
	float AmmoShow = 0.f, BreathShow = 0.f, UseShow = 0.f, HintShow = 0.f, ThreadShow = 0.f, BannerShow = 0.f, GuideShow = 0.f;
	int32 LastRounds = -1, LastCarried = -1;
	FString UseText, BannerText;
	// A thread of wool on the barrel tells the wind: a small rope in world space, drawn as a line.
	TArray<FVector> Rope, RopePrev;
};

class SDinoRoot : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoRoot) : _Director(nullptr) {}
		SLATE_ARGUMENT(UDinoDirector*, Director)
	SLATE_END_ARGS()
	void Construct(const FArguments& Args);
	/** Replaces the panel. */
	void Build(EDinoPanel Panel);
	void PageTurned();
	/** The line that has the keys when a panel opens. */
	TSharedPtr<SWidget> FirstChoice();
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& Geo, const FKeyEvent& Key) override;
	virtual FReply OnMouseButtonDown(const FGeometry& Geo, const FPointerEvent& E) override { return FReply::Handled(); }

private:
	TSharedRef<SWidget> MainMenu();
	TSharedRef<SWidget> PauseMenu();
	TSharedRef<SWidget> Settings();
	TSharedRef<SWidget> Keys();
	TSharedRef<SWidget> Rest();
	TSharedRef<SWidget> PlainJournal();
	TSharedRef<SWidget> Column(const FString& Title, TSharedRef<SWidget> Body, float Width = 1150.f) const;
	void MoveFocus(int32 Dx, int32 Dy);

	TWeakObjectPtr<UDinoDirector> Director;
	TSharedPtr<SBox> Host;
	bool bPlainBook = false;
	float RestHour = 6.f;
	EDinoWeather RestWeather = EDinoWeather::Clear;
	EDinoSeason RestSeason = EDinoSeason::Spring;
};
