#include "DinoBook.h"
#include "DinoLanguage.h"
#include "DinoAnimal.h"
#include "DinoDirector.h"
#include "DinoGameUtil.h"
#include "DinoHunterCharacter.h"
#include "DinoJournal.h"
#include "DinoUI.h"
#include "Engine/Texture2D.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "InputCoreTypes.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"

namespace
{
	const FLinearColor Umber(0.062f, 0.023f, 0.010f);
	const FLinearColor Sepia(0.185f, 0.072f, 0.021f);
	const FLinearColor Rule(0.21f, 0.086f, 0.025f, 0.6f);
	const FLinearColor Seal(0.46f, 0.104f, 0.022f);
	const FVector2f Spread(1672.f, 941.f);

	void ImageBrush(FSlateBrush& Brush, UTexture2D* Tex)
	{
		if (!Tex) return;
		Brush.SetResourceObject(Tex);
		Brush.ImageSize = FVector2f(Tex->GetSizeX(), Tex->GetSizeY());
		Brush.DrawAs = ESlateBrushDrawType::Image;
	}

	FString Mass(float Kg)
	{
		const int32 N = FMath::RoundToInt(Kg);
		if (N >= 1000) return DINO_MESSAGE(TEXT("%d %03d кг"), TEXT("%d %03d kg"), N / 1000, N % 1000);
		return DINO_MESSAGE(TEXT("%d кг"), TEXT("%d kg"), N);
	}

	// All positions are in the uncropped reference spread. The painting uses the same transform as hit testing.
	struct FPagePaint
	{
		FSlateWindowElementList& Out;
		const FGeometry& G;
		int32 Layer;
		float K;
		FVector2f O;
		bool bBook = true;       // the journal is set in a book face, the loading picture in the light face of the menus

		FVector2f P(float X, float Y) const { return O + K * FVector2f(X, Y); }
		void Box(float X, float Y, float W, float H, const FLinearColor& C) const
		{
			FSlateDrawElement::MakeBox(Out, Layer, G.ToPaintGeometry(FVector2f(W, H) * K, FSlateLayoutTransform(P(X,Y))),
				FCoreStyle::Get().GetBrush(TEXT("WhiteBrush")), ESlateDrawEffect::None, C);
		}
		void Line(float X1, float Y1, float X2, float Y2, float Width = 1.4f, FLinearColor Color = Rule) const
		{
			TArray<FVector2f> Points = { P(X1,Y1), P(X2,Y2) };
			FSlateDrawElement::MakeLines(Out, Layer + 1, G.ToPaintGeometry(), Points, ESlateDrawEffect::None, Color, true, FMath::Max(1.f, K * Width));
		}
		void Mark(FVector2f At, float R, FLinearColor Color) const
		{
			TArray<FVector2f> V;
			for (int32 I = 0; I <= 16; ++I)
			{
				const float Angle = UE_TWO_PI * I / 16.f;
				V.Add(P(At.X + FMath::Cos(Angle)*R, At.Y + FMath::Sin(Angle)*R));
			}
			FSlateDrawElement::MakeLines(Out, Layer + 2, G.ToPaintGeometry(), V, ESlateDrawEffect::None, Color, true, FMath::Max(1.f, K*3.f));
		}
		void Type(const FString& S, float X, float Y, int32 Pt, const FLinearColor& Ink = Umber, float Align = 0.f,
			float Limit = 0.f, const TCHAR* Face = TEXT("Regular")) const
		{
			if (S.IsEmpty()) return;
			const FSlateFontInfo F = bBook ? DinoUI::BookFont(Face, Pt) : DinoUI::Font(Face, Pt);
			const FVector2f Size(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(S, F));
			const float Fit = (Limit > 0.f && Size.X > Limit) ? Limit / Size.X : 1.f;
			const FVector2f Where = P(X - Fit*Align*Size.X, Y - Fit*0.5f*Size.Y);
			FSlateDrawElement::MakeText(Out, Layer + 3, G.ToPaintGeometry(Size, FSlateLayoutTransform(K * Fit, Where)), S, F, ESlateDrawEffect::None, Ink);
		}
		FVector2f Photo(const FSlateBrush& B, float X, float Y, float W, float H, float Alpha = 1.f) const
		{
			if (!B.GetResourceObject()) return FVector2f::ZeroVector;
			const FVector2f Size(B.ImageSize);
			const float Fit = FMath::Min(W / Size.X, H / Size.Y);
			const FVector2f Target = Size * Fit;
			const FVector2f TL = P(X - Target.X * 0.5f, Y - Target.Y * 0.5f);
			FSlateDrawElement::MakeBox(Out, Layer, G.ToPaintGeometry(Target*K, FSlateLayoutTransform(TL)), &B, ESlateDrawEffect::None, FLinearColor(1.f,1.f,1.f,Alpha));
			return Target;
		}
		void Key(const TCHAR* Label, float X, float Y, float W) const
		{
			Line(X,Y-16,X+W,Y-16,1.8f,Sepia); Line(X,Y+16,X+W,Y+16,1.8f,Sepia);
			Line(X,Y-16,X,Y+16,1.8f,Sepia); Line(X+W,Y-16,X+W,Y+16,1.8f,Sepia);
			Type(Label,X+W*0.5f,Y,17,Umber,0.5f,W-4.f,TEXT("Medium"));
		}
	};

	int32 RowAt(FVector2f P)
	{
		if (P.X < 200.f || P.X > 765.f || P.Y < 185.f || P.Y >= 815.f) return INDEX_NONE;
		return FMath::FloorToInt((P.Y - 185.f) / 90.f);
	}
}

void SDinoBook::Construct(const FArguments&, UDinoDirector* InDirector, EDinoPage Mode)
{
	Director = InDirector;
	View = Mode;
	UDinoJournal* J = UDinoJournal::Get(InDirector);
	Journal = J;
	if (!J) return;
	if (View == EDinoPage::Loading)
	{
		ImageBrush(Paper, J->Illustration(TEXT("loading")));
		return;
	}
	ImageBrush(Paper, J->Illustration(View == EDinoPage::Journal ? TEXT("fieldbook_paper") : TEXT("inspection_paper")));
	static_assert(Dino::NumSpecies == 7);
	// Bounds measured on the alpha channel of References/ui/species_index.png, not a regular grid.
	static constexpr int32 UV[7][4] = {
		{276,25,741,235}, {291,262,738,468}, {232,486,790,714}, {284,717,762,890},
		{288,904,736,1104}, {258,1117,765,1278}, {293,1295,737,1524}
	};
	for (int32 I = 0; I < Dino::NumSpecies; ++I)
	{
		const EDinoSpecies Species = (EDinoSpecies)I;
		const FString Name = FString(TEXT("print_")) + FString(Dino::ToString(Species)).ToLower();
		ImageBrush(Print[I], J->Illustration(FName(*Name)));
		if (Species == EDinoSpecies::Deinonychus && J->Illustration(TEXT("stamp_deinonychus")))
		{
			ImageBrush(Stamp[I],J->Illustration(TEXT("stamp_deinonychus")));
			continue;
		}
		ImageBrush(Stamp[I], J->Illustration(TEXT("species_index")));
		const FVector2f A(UV[I][0],UV[I][1]), B(UV[I][2],UV[I][3]), Pixels(1024,1536);
		Stamp[I].SetUVRegion(FBox2f(A/Pixels,B/Pixels));
		Stamp[I].ImageSize = B-A;
	}
}

FVector2f SDinoBook::PageCoordinates(const FGeometry& Geo, const FPointerEvent& E) const
{
	const FVector2f S(Geo.GetLocalSize());
	const float K = FMath::Max(0.01f,FMath::Min(S.X/Spread.X,S.Y/Spread.Y));
	return (FVector2f(Geo.AbsoluteToLocal(E.GetScreenSpacePosition())) - 0.5f*S)/K + Spread*0.5f;
}

FReply SDinoBook::OnMouseButtonDown(const FGeometry& Geo, const FPointerEvent& E)
{
	UDinoJournal* J = Journal.Get();
	if (!J || View != EDinoPage::Journal || E.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	const FVector2f Q = PageCoordinates(Geo,E);
	const int32 Selection = RowAt(Q);
	if (Selection >= 0) J->SetPage(Selection);
	else if (Q.Y >= 770.f && Q.Y <= 858.f)
	{
		if (Q.X >= 1260.f && Q.X < 1470.f) J->Close();
		else if (Q.X >= 875.f && Q.X < 1030.f) J->SetPage(J->Page() + (Q.X < 953.f ? -1 : 1));
	}
	return FReply::Handled();
}

FReply SDinoBook::OnMouseWheel(const FGeometry&, const FPointerEvent& E)
{
	if (!Journal.IsValid() || View != EDinoPage::Journal || E.GetWheelDelta() == 0.f) return FReply::Unhandled();
	Journal->SetPage(Journal->Page() + (E.GetWheelDelta() > 0 ? -1 : 1));
	return FReply::Handled();
}

FReply SDinoBook::OnMouseMove(const FGeometry& Geo, const FPointerEvent& E)
{
	const int32 Row = RowAt(PageCoordinates(Geo,E));
	if (Hover != Row) { Hover = Row; Invalidate(EInvalidateWidgetReason::Paint); }
	return FReply::Unhandled();
}

void SDinoBook::OnMouseLeave(const FPointerEvent& E)
{
	Hover = INDEX_NONE;
	Invalidate(EInvalidateWidgetReason::Paint);
	SLeafWidget::OnMouseLeave(E);
}


int32 SDinoBook::OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out,
	int32 Layer, const FWidgetStyle&, bool) const
{
	UDinoDirector* D = Director.Get();
	UDinoJournal* J = Journal.Get();
	if (!D || !J) return Layer;
	const FVector2f Size(G.GetLocalSize());
	const float K = FMath::Min(Size.X/Spread.X, Size.Y/Spread.Y);
	if (K <= 0.f) return Layer;
	const FVector2f Origin = (Size - Spread * K) * 0.5f;
	FPagePaint B{Out,G,Layer,K,Origin,View != EDinoPage::Loading};
	if (View == EDinoPage::Loading)
	{
		const float Fill = FMath::Max(Size.X/Spread.X, Size.Y/Spread.Y) / K;
		B.Photo(Paper,836,470.5f,Spread.X*Fill,Spread.Y*Fill);
		const TArray<FSlateGradientStop> Stops = {
			FSlateGradientStop(FVector2f(0,0), FLinearColor(0,0,0,0.f)),
			FSlateGradientStop(FVector2f(0,Size.Y*0.49f), FLinearColor(0,0,0,0.02f)),
			FSlateGradientStop(FVector2f(0,Size.Y*0.75f), FLinearColor(0.004f,0.007f,0.004f,0.68f)),
			FSlateGradientStop(Size, FLinearColor(0,0,0,0.88f))
		};
		FSlateDrawElement::MakeGradient(Out,++B.Layer,G.ToPaintGeometry(),Stops,Orient_Horizontal);
		B.Layer++;
		const FLinearColor Light(0.95f,0.86f,0.68f);
		B.Type(TEXT("Dino Hunter"),836,703,56,Light,0.5f,790,TEXT("Light"));
		B.Type(DINO_LABEL(TEXT("Долина просыпается"), TEXT("The valley stirs")),836,777,24,Light,0.5f,760,TEXT("Light"));
		const float Progress = FMath::Clamp(D->LoadingProgress(),0.f,1.f);
		B.Box(490,828,692,5,FLinearColor(0.27f,0.17f,0.08f,0.72f));
		++B.Layer;
		if (Progress > 0) B.Box(490,828,692*Progress,5,FLinearColor(1.f,0.45f,0.11f));
		B.Type(FString::Printf(TEXT("%d %%"), FMath::RoundToInt(100.f*Progress)),836,866,20,Light,0.5f,180,TEXT("Light"));
		return B.Layer+4;
	}

	if (View == EDinoPage::Inspection)
	{
		ADinoAnimal* Animal = D->InspectedAnimal();
		ADinoHunterCharacter* Hunter = D->Hunter();
		const FDinoKill* Kill = Animal && Hunter ? Hunter->FindKill(Animal) : nullptr;
		if (!Kill) return Layer;
		const FDinoTrophy T = J->Describe(*Animal, *Kill);
		const int32 Index = (int32)T.Species;
		if (Index >= Dino::NumSpecies || Index < 0) return Layer;
		// Right-aligned regardless of monitor aspect. Ease the paper in after the camera settles.
		const float Ease = FMath::SmoothStep(0.55f,1.3f,D->InspectionTime());
		B.O.X = Size.X - Spread.X*K + K * 540.f * (1.f - Ease);
		B.Photo(Paper,1397,470.5f,500,890);
		B.Layer++;
		B.Line(1210,104,1300,104); B.Line(1494,104,1584,104);
		B.Type(DINO_LABEL(TEXT("Осмотр"), TEXT("Inspect")),1397,104,24,Sepia,0.5f,170,TEXT("Italic"));
		B.Type(DinoGame::NameRu(T.Species),1397,165,33,Umber,0.5f,408,TEXT("Medium"));
		const FSlateBrush& Profile = Print[Index].GetResourceObject() ? Print[Index] : Stamp[Index];
		const FVector2f PrintSize = B.Photo(Profile,1397,321,426,205);
		// Side projection of the two measured points in the body frame at the lethal hit.
		// The standing engravings face left. Origin of body coordinates is tail, ground.
		auto Project = [&PrintSize](const FVector& Q)
		{
			return FVector2f(1397.f + PrintSize.X * FMath::Clamp(float(0.5-Q.X),-0.48f,0.48f),
				321.f + PrintSize.Y * (0.487f - 0.975f * FMath::Clamp((float)Q.Z,0.01f,0.99f)));
		};
		const FVector2f Entry = Project(T.Entry), Exit = Project(T.Exit);
		const float Drew = FMath::SmoothStep(1.3f,2.1f,D->InspectionTime());
		const FVector2f Tip = FMath::Lerp(Entry,Exit,Drew);
		if (Drew > 0.f)
		{
			B.Line(Entry.X,Entry.Y,Tip.X,Tip.Y,7.f,Umber); ++B.Layer;
			B.Line(Entry.X,Entry.Y,Tip.X,Tip.Y,3.f,FLinearColor(1.f,0.51f,0.10f));
			B.Mark(Entry,7.f,Umber); B.Mark(Entry,4.4f,FLinearColor(1.f,0.65f,0.20f));
			if (Drew > 0.97f) B.Mark(Exit,5.f,T.bExited ? Umber : Seal);
		}
		B.Line(1206,455,1588,455);
		auto Stat = [&B](int32 Y, const FString& Left, const FString& Right)
		{
			B.Type(Left,1210,Y,22,Umber,0,170);
			B.Type(Right,1584,Y,22,Umber,1,206,TEXT("Medium"));
			B.Line(1206,Y+31,1588,Y+31);
		};
		Stat(486,DINO_LABEL(TEXT("Масса"), TEXT("Weight")),Mass(T.WeightKg));
		Stat(548,DINO_LABEL(TEXT("Дистанция"), TEXT("Range")),DINO_MESSAGE(TEXT("%.0f м"), TEXT("%.0f m"),T.DistanceM));
		B.Type(T.PathText(),1210,610,22,Umber,0,374);
		B.Line(1206,641,1588,641);
		Stat(672,T.Grade(),FString::Printf(TEXT("%.1f / 100"),T.Score));
		B.Key(TEXT("E"),1224,795,39);
		B.Type(DINO_LABEL(TEXT("Записать в журнал"), TEXT("Add to journal")),1290,795,22,Umber,0,295);
		return B.Layer+4;
	}

	B.Box(-Origin.X/K,-Origin.Y/K,Size.X/K,Size.Y/K,FLinearColor(0.012f,0.006f,0.003f));
	B.Layer++;
	B.Photo(Paper,836,470.5f,1672,941);
	B.Layer++;
	B.Type(DINO_LABEL(TEXT("Полевой журнал"), TEXT("Field journal")),225,124,43,Umber,0,538);
	B.Line(210,172,775,172,2.1f);
	B.Type(FString::Printf(TEXT("%d / %d"), J->NumTaken(), Dino::NumSpecies),1448,133,25,Sepia,1);
	B.Line(884,172,1455,172,2.1f);

	for (int32 I = 0; I < Dino::NumSpecies; ++I)
	{
		const FDinoTrophy& E = J->Entry((EDinoSpecies)I);
		const bool Current = I == J->Page();
		const bool Pointed = I == Hover;
		const float Y = 230.f + 90.f*I;
		B.Photo(Stamp[I],291,Y,150,72,E.bTaken || Pointed || Current ? 1.f : 0.39f);
		B.Type(DinoGame::NameRu(E.Species),389,Y,26,Current || Pointed ? Umber : Sepia,0,382,Current ? TEXT("Medium") : TEXT("Regular"));
		B.Line(213,Y+44,766,Y+44,Current ? 3.8f : 1.15f,Current || Pointed ? Seal : Rule);
	}

	const int32 Page = J->Page();
	const FDinoTrophy& T = J->Entry((EDinoSpecies)Page);
	const bool Printed = T.bTaken && Print[Page].GetResourceObject();
	B.Photo(Printed ? Print[Page] : Stamp[Page],1170,343,589,293,Printed ? 1.f : 0.23f);
	B.Type(DinoGame::NameRu(T.Species),1170,549,44,Umber,0.5f,579);
	B.Line(889,603,1451,603,1.9f);
	if (T.bTaken)
	{
		auto Field = [&B](float X, const TCHAR* Label, const FString& Value, int32 Width)
		{
			B.Type(Label,X,635,16,Sepia,0.5f,Width-6.f);
			B.Type(Value,X,671,20,Umber,0.5f,Width-6.f,TEXT("Medium"));
		};
		Field(952,DINO_LABEL(TEXT("Масса"), TEXT("Weight")),Mass(T.WeightKg),130);
		Field(1083,DINO_LABEL(TEXT("Дистанция"), TEXT("Range")),DINO_MESSAGE(TEXT("%.0f м"), TEXT("%.0f m"),T.DistanceM),131);
		Field(1214,DINO_LABEL(TEXT("Оценка"), TEXT("Score")),FString::Printf(TEXT("%.1f"),T.Score),122);
		Field(1360,*DinoGame::NameRu(T.Place),T.Grade(),171);
		for (int32 X : {1018,1149,1273}) B.Line(X,617,X,692);
		B.Type(FString::Printf(TEXT("%s   ·   %s   ·   %s"),*DinoGame::NameRu(T.Season),*DinoGame::ClockText(T.Hour),*T.PathText()),
			1170,722,18,Sepia,0.5f,550,TEXT("Italic"));
	}
	else B.Type(DINO_LABEL(TEXT("Страница пока пуста"), TEXT("No entry yet")),1170,679,23,Sepia,0.5f,548,TEXT("Italic"));
	B.Line(889,752,1451,752);
	B.Key(TEXT("A"),899,811,39); B.Key(TEXT("D"),965,811,39);
	B.Type(DINO_LABEL(TEXT("Перелистнуть"), TEXT("Turn page")),1021,811,18,Umber,0,194);
	B.Key(TEXT("Esc"),1269,811,58); B.Type(DINO_LABEL(TEXT("Закрыть"), TEXT("Close")),1345,811,18,Umber,0,117);
	return B.Layer+4;
}

