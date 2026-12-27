#pragma once
// The one widget of the game: a canvas over the viewport. Everything is painted by UDinoUISubsystem::Paint.
#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"

class UDinoUISubsystem;

class SDinoRoot : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoRoot) { _Visibility = EVisibility::Visible; } SLATE_END_ARGS()
	void Construct(const FArguments& A, UDinoUISubsystem* InUI);
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& G, const FSlateRect& Cull, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& G, const FKeyEvent& E) override;
	virtual FReply OnMouseMove(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply OnMouseButtonDown(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply OnMouseButtonUp(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply OnMouseWheel(const FGeometry& G, const FPointerEvent& E) override;
	virtual FCursorReply OnCursorQuery(const FGeometry& G, const FPointerEvent& E) const override { return FCursorReply::Cursor(EMouseCursor::Default); }
private:
	TWeakObjectPtr<UDinoUISubsystem> UI;
	static FVector2D Design(const FGeometry& G, const FPointerEvent& E);
};

/** Loading picture for the movie player: shown while a map loads and the game thread is busy. */
class SDinoLoading : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoLoading) {} SLATE_END_ARGS()
	void Construct(const FArguments&, const struct FSlateBrush* InPicture, const FString& InTip) { Picture = InPicture; Tip = InTip; SetCanTick(false); ForceVolatile(true); }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& G, const FSlateRect& Cull, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const override;
	static void Draw(struct FDinoPen& P, const struct FSlateBrush* Picture, const FString& Tip, double Time);
private:
	const struct FSlateBrush* Picture = nullptr; FString Tip;
};
