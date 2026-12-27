#pragma once
// Look of the interface: colours, fonts, pictures and a small painter. Everything on screen is drawn with FDinoPen, no stock widgets.
// All coordinates are "design" units: the screen is always 1440 high, the width follows the aspect ratio.
#include "CoreMinimal.h"
#include "Fonts/SlateFontInfo.h"
#include "Rendering/DrawElements.h"
#include "Styling/SlateBrush.h"

enum class EDinoFont : uint8 { Print, Hand, Small };          // book face, handwriting, small plain text
enum class EDinoAlign : uint8 { Left, Centre, Right };

namespace DinoInk
{
	inline const FLinearColor Light(0.885f, 0.835f, 0.735f);       // text over the world (linear)
	inline const FLinearColor Dim(0.52f, 0.49f, 0.43f);
	inline const FLinearColor Accent(0.86f, 0.56f, 0.22f);         // lamp light
	inline const FLinearColor Ink(0.030f, 0.017f, 0.009f);         // iron gall ink on paper
	inline const FLinearColor Pencil(0.052f, 0.048f, 0.044f);
	inline const FLinearColor Sepia(0.125f, 0.062f, 0.028f);
	inline const FLinearColor Rust(0.300f, 0.062f, 0.020f);
}

class FDinoUIStyle
{
public:
	static FDinoUIStyle& Get();
	static void Shutdown();

	FSlateFontInfo Font(EDinoFont Face, float Px) const;
	FVector2D Measure(const FString& S, EDinoFont Face, float Px) const;

	/** Texture /Game/UI/<Name>, loaded once and kept. Missing ones give a null brush. */
	const FSlateBrush* Brush(const TCHAR* Name);
	/** Any texture or material as a brush, kept alive by the style. */
	const FSlateBrush* BrushOf(UObject* Resource, FVector2D Size);
	class UObject* Asset(const TCHAR* Path);

private:
	struct FKeep;
	TSharedPtr<FKeep> Keep;
	FDinoUIStyle();
};

/** Click area found while painting. */
struct FDinoHot { FSlateRect Rect; int32 Id = 0; };

/** Paints in design units into a Slate element list. */
struct FDinoPen
{
	FDinoPen(const FGeometry& G, FSlateWindowElementList& Out, int32& Layer, float DesignHeight, float Opacity = 1.f);

	const FGeometry& Geo;
	FSlateWindowElementList& Out;
	int32& Layer;
	float Scale = 1.f;                 // design unit -> local slate unit
	float W = 2560.f, H = 1440.f;      // design size
	float Alpha = 1.f;
	FVector2D Shift = FVector2D::ZeroVector;
	TArray<FDinoHot>* Hots = nullptr;

	FPaintGeometry At(float X, float Y, float Wd, float Ht) const;
	FPaintGeometry At(float X, float Y, float Wd, float Ht, float Angle, FVector2D Pivot = FVector2D(0.5, 0.5)) const;

	/** Returns the width. Y is the top of the line box. Reveal 0..1 writes the text from left to right. */
	float Text(float X, float Y, const FString& S, EDinoFont F, float Px, FLinearColor C, EDinoAlign A = EDinoAlign::Left, float Reveal = 1.f, bool bShadow = false);
	/** Wrapped at words. Returns the height. */
	float Block(float X, float Y, float Wd, const FString& S, EDinoFont F, float Px, FLinearColor C, float LineHeight = 1.28f, EDinoAlign A = EDinoAlign::Left, float Reveal = 1.f, bool bShadow = false);
	static void Wrap(const FString& S, EDinoFont F, float Px, float Wd, TArray<FString>& Lines);
	void Image(const FSlateBrush* B, float X, float Y, float Wd, float Ht, FLinearColor C = FLinearColor::White, float Angle = 0.f);
	void Fill(float X, float Y, float Wd, float Ht, FLinearColor C);
	/** Colour from A to B, horizontal or vertical. */
	void Gradient(float X, float Y, float Wd, float Ht, FLinearColor A, FLinearColor B, bool bHorizontal);
	void Lines(TArray<FVector2f> Points, float Thickness, FLinearColor C);
	void Blur(float X, float Y, float Wd, float Ht, float Strength);
	/** Dark side behind a list of text: full strength from the screen edge to X1, then a soft end at X2 (X2 < X1 = the right side of the screen). */
	void Side(float X1, float X2, float A);
	/** Soft dark patch without edges behind a few words over the bright world. */
	void Patch(float X, float Y, float Wd, float Ht, float A);
	/** Thin warm pen stroke under a heading or the chosen line. */
	void Rule(float X, float Y, float Wd, FLinearColor C, float Grow = 1.f);
	/** Key cap with a letter; returns its width. */
	float Key(float X, float Y, const FString& Name, float Px, FLinearColor C);
	void Hot(int32 Id, float X, float Y, float Wd, float Ht);
	FLinearColor Fade(FLinearColor C) const { C.A *= Alpha; return C; }
	/** Free quads: positions in design units, per vertex colour. */
	void Mesh(const FSlateBrush* B, const TArray<FVector2f>& P, const TArray<FVector2f>& UV, const TArray<FLinearColor>& C, const TArray<uint32>& Idx);
	void PushClip(float X, float Y, float Wd, float Ht);
	void PopClip();
	void Next() { ++Layer; }
};
