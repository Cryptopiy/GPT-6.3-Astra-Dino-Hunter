#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Styling/SlateBrush.h"

class UDinoDirector;
class UDinoJournal;
struct FDinoTrophy;

enum class EDinoPage : uint8 { Loading, Inspection, Journal };

/** Common paper, art and measured type for the book and its loose field card. */
class SDinoBook : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoBook) {}
	SLATE_END_ARGS()
	void Construct(const FArguments&, UDinoDirector* InDirector, EDinoPage Mode);
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(100, 100); }
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry&, const FSlateRect&, FSlateWindowElementList&, int32, const FWidgetStyle&, bool) const override;
	virtual FReply OnMouseButtonDown(const FGeometry&, const FPointerEvent&) override;
	virtual FReply OnMouseWheel(const FGeometry&, const FPointerEvent&) override;
	virtual FReply OnMouseMove(const FGeometry&, const FPointerEvent&) override;
	virtual void OnMouseLeave(const FPointerEvent&) override;
private:
	FVector2f PageCoordinates(const FGeometry&, const FPointerEvent&) const;
	TWeakObjectPtr<UDinoDirector> Director;
	TWeakObjectPtr<UDinoJournal> Journal;
	EDinoPage View = EDinoPage::Journal;
	FSlateBrush Paper;
	FSlateBrush Print[7], Stamp[7];
	int32 Hover = INDEX_NONE;
};

