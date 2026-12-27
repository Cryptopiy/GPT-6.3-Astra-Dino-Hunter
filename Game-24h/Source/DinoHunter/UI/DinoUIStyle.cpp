#include "UI/DinoUIStyle.h"
#include "DinoHunterModule.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Styling/CoreStyle.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "UObject/GCObject.h"
#include "Misc/Paths.h"
#include "HAL/PlatformFileManager.h"

struct FDinoUIStyle::FKeep : public FGCObject
{
	TMap<FString, TObjectPtr<UObject>> Objects;
	TMap<FString, TSharedPtr<FSlateBrush>> Brushes;
	TMap<TWeakObjectPtr<UObject>, TSharedPtr<FSlateBrush>> Made;
	TSharedPtr<const FCompositeFont> Faces[4];
	virtual void AddReferencedObjects(FReferenceCollector& C) override { for (auto& P : Objects) C.AddReferencedObject(P.Value); }
	virtual FString GetReferencerName() const override { return TEXT("DinoUIStyle"); }
};

static TUniquePtr<FDinoUIStyle> GStyle;
FDinoUIStyle& FDinoUIStyle::Get() { if (!GStyle) GStyle.Reset(new FDinoUIStyle()); return *GStyle; }
void FDinoUIStyle::Shutdown() { GStyle.Reset(); }

FDinoUIStyle::FDinoUIStyle() : Keep(MakeShared<FKeep>())
{
	auto Face = [](const TCHAR* Ours, const TCHAR* Engine)
	{
		FString F = FPaths::ProjectContentDir() / TEXT("Data/Fonts") / Ours;
		if (!FPlatformFileManager::Get().GetPlatformFile().FileExists(*F)) F = FPaths::EngineContentDir() / TEXT("Slate/Fonts") / Engine;
		return MakeShared<FStandaloneCompositeFont>(NAME_None, F, EFontHinting::None, EFontLoadingPolicy::LazyLoad);
	};
	Keep->Faces[0] = Face(TEXT("DinoPrint.ttf"), TEXT("Roboto-Regular.ttf"));
	Keep->Faces[1] = Face(TEXT("DinoHand.ttf"), TEXT("Roboto-Italic.ttf"));
	Keep->Faces[2] = Face(TEXT("DinoText.ttf"), TEXT("Roboto-Regular.ttf"));      // key caps
	Keep->Faces[3] = Keep->Faces[2];                                             // book face for small sizes: stronger hairlines
}

// the handwriting has three variants of every letter (Scripts/ui/handfont.py): equal letters near each other differ
static FString Written(const FString& S, EDinoFont F)
{
	if (F != EDinoFont::Hand) return S;
	FString R = S;
	for (int32 i = 0; i < R.Len(); ++i)
	{
		uint32 C = uint32(R[i]); if (C <= 32 || C == 0xA0) continue;
		switch (C) { case 0x2013: C = 0x5F0; break; case 0x2014: C = 0x5F1; break; case 0x2116: C = 0x5F2; break; case 0x2019: C = 0x5F3; break; case 0x201C: C = 0x5F4; break; case 0x201D: C = 0x5F5; break; default: break; }
		if (C < 0x600) R[i] = TCHAR(0xE000 + ((uint32(i) * 7u + C) % 3u) * 0x600 + C);
	}
	return R;
}

FSlateFontInfo FDinoUIStyle::Font(EDinoFont F, float Px) const { return FSlateFontInfo(Keep->Faces[F == EDinoFont::Print && Px < 64.f ? 3 : int32(F)], Px * 0.75f); }
FVector2D FDinoUIStyle::Measure(const FString& S, EDinoFont F, float Px) const
{
	return FVector2D(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Written(S, F), Font(F, Px)));
}
UObject* FDinoUIStyle::Asset(const TCHAR* Path)
{
	if (TObjectPtr<UObject>* O = Keep->Objects.Find(Path)) return *O;
	UObject* O = StaticLoadObject(UObject::StaticClass(), nullptr, Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!O) UE_LOG(LogDino, Warning, TEXT("UI: missing asset %s"), Path);
	Keep->Objects.Add(Path, O);
	return O;
}
const FSlateBrush* FDinoUIStyle::Brush(const TCHAR* Name)
{
	if (TSharedPtr<FSlateBrush>* B = Keep->Brushes.Find(Name)) return B->Get();
	UObject* O = Asset(*FString::Printf(TEXT("/Game/UI/%s.%s"), Name, Name));
	TSharedPtr<FSlateBrush> B;
	if (O)
	{
		B = MakeShared<FSlateBrush>();
		B->SetResourceObject(O);
		if (UTexture2D* T = Cast<UTexture2D>(O)) { T->SetForceMipLevelsToBeResident(3600.f); B->ImageSize = FVector2D(T->GetSizeX(), T->GetSizeY()); }
		B->DrawAs = ESlateBrushDrawType::Image;
	}
	Keep->Brushes.Add(Name, B);
	return B.Get();
}
const FSlateBrush* FDinoUIStyle::BrushOf(UObject* R, FVector2D Size)
{
	if (!R) return nullptr;
	TSharedPtr<FSlateBrush>& B = Keep->Made.FindOrAdd(R);
	if (!B)
	{
		Keep->Objects.Add(R->GetPathName(), R);
		B = MakeShared<FSlateBrush>(); B->SetResourceObject(R); B->ImageSize = Size; B->DrawAs = ESlateBrushDrawType::Image;
	}
	return B.Get();
}

// ---------------------------------------------------------------------------------------------------------------------
FDinoPen::FDinoPen(const FGeometry& G, FSlateWindowElementList& O, int32& L, float DesignHeight, float Op) : Geo(G), Out(O), Layer(L), H(DesignHeight), Alpha(Op)
{
	const FVector2D S(G.GetLocalSize());
	Scale = float(S.Y) / H;
	W = float(S.X) / FMath::Max(Scale, 1e-4f);
}
FPaintGeometry FDinoPen::At(float X, float Y, float Wd, float Ht) const
{
	return Geo.ToPaintGeometry(FVector2f(Wd, Ht), FSlateLayoutTransform(Scale, FVector2f(float(X + Shift.X) * Scale, float(Y + Shift.Y) * Scale)));
}
FPaintGeometry FDinoPen::At(float X, float Y, float Wd, float Ht, float Angle, FVector2D Pivot) const
{
	return Geo.ToPaintGeometry(FVector2f(Wd, Ht), FSlateLayoutTransform(Scale, FVector2f(float(X + Shift.X) * Scale, float(Y + Shift.Y) * Scale)), FSlateRenderTransform(FQuat2f(FMath::DegreesToRadians(Angle))), FVector2f(Pivot));
}
float FDinoPen::Text(float X, float Y, const FString& S, EDinoFont F, float Px, FLinearColor C, EDinoAlign A, float Reveal, bool bShadow)
{
	if (S.IsEmpty() || Reveal <= 0.f || C.A * Alpha <= 0.004f) return 0.f;
	FDinoUIStyle& St = FDinoUIStyle::Get();
	const FVector2D Sz = St.Measure(S, F, Px);
	if (A == EDinoAlign::Centre) X -= float(Sz.X) * 0.5f; else if (A == EDinoAlign::Right) X -= float(Sz.X);
	const FSlateFontInfo Font = St.Font(F, Px); const FString T = Written(S, F);
	const bool bClip = Reveal < 1.f;
	if (bClip) PushClip(X - Px * 0.3f, Y - Px * 0.4f, Px * 0.3f + (float(Sz.X) + Px * 0.3f) * Reveal, Px * 2.2f);
	if (bShadow)
	{
		const FLinearColor D(0.f, 0.f, 0.f, C.A * Alpha * 0.33f);
		for (const FVector2D& O : { FVector2D(0, 2), FVector2D(-1.5, 0.5), FVector2D(1.5, 0.5), FVector2D(0, 4) })
			FSlateDrawElement::MakeText(Out, Layer, At(X + float(O.X), Y + float(O.Y), float(Sz.X) + 4, float(Sz.Y)), T, Font, ESlateDrawEffect::None, D);
		++Layer;
	}
	FSlateDrawElement::MakeText(Out, Layer, At(X, Y, float(Sz.X) + 4, float(Sz.Y)), T, Font, ESlateDrawEffect::None, Fade(C));
	if (bClip) PopClip();
	return float(Sz.X);
}
void FDinoPen::Wrap(const FString& S, EDinoFont F, float Px, float Wd, TArray<FString>& L)
{
	FDinoUIStyle& St = FDinoUIStyle::Get();
	TArray<FString> Words; S.ParseIntoArray(Words, TEXT(" "));
	FString Cur;
	for (int32 i = 0; i < Words.Num(); ++i)
	{
		const FString Try = Cur.IsEmpty() ? Words[i] : Cur + TEXT(" ") + Words[i];
		if (!Cur.IsEmpty() && St.Measure(Try, F, Px).X > Wd)
		{
			// a short preposition never stays alone at the end of a line
			int32 P; if (Cur.FindLastChar(TEXT(' '), P) && Cur.Len() - P - 1 <= 2 && FChar::IsAlpha(Cur[Cur.Len() - 1])) { L.Add(Cur.Left(P)); Cur = Cur.Mid(P + 1) + TEXT(" ") + Words[i]; }
			else { L.Add(Cur); Cur = Words[i]; }
		}
		else Cur = Try;
	}
	if (!Cur.IsEmpty()) L.Add(Cur);
}
float FDinoPen::Block(float X, float Y, float Wd, const FString& S, EDinoFont F, float Px, FLinearColor C, float LH, EDinoAlign A, float Reveal, bool bShadow)
{
	TArray<FString> L; Wrap(S, F, Px, Wd, L);
	for (int32 i = 0; i < L.Num(); ++i)
	{
		const float R = FMath::Clamp(Reveal * L.Num() - i, 0.f, 1.f);
		Text(A == EDinoAlign::Left ? X : A == EDinoAlign::Centre ? X + Wd * 0.5f : X + Wd, Y + i * Px * LH, L[i], F, Px, C, A, R, bShadow);
	}
	return L.Num() * Px * LH;
}
void FDinoPen::Image(const FSlateBrush* B, float X, float Y, float Wd, float Ht, FLinearColor C, float Angle)
{
	if (!B || C.A * Alpha <= 0.002f) return;
	FSlateDrawElement::MakeBox(Out, Layer, Angle == 0.f ? At(X, Y, Wd, Ht) : At(X, Y, Wd, Ht, Angle), B, ESlateDrawEffect::None, Fade(C));
}
void FDinoPen::Fill(float X, float Y, float Wd, float Ht, FLinearColor C)
{
	if (C.A * Alpha <= 0.002f) return;
	FSlateDrawElement::MakeBox(Out, Layer, At(X, Y, Wd, Ht), FCoreStyle::Get().GetBrush("WhiteBrush"), ESlateDrawEffect::None, Fade(C));
}
void FDinoPen::Gradient(float X, float Y, float Wd, float Ht, FLinearColor A, FLinearColor B, bool bHorizontal)
{
	// smooth ease instead of a hard linear ramp
	TArray<FSlateGradientStop> Stops; const int32 N = 12;
	for (int32 i = 0; i <= N; ++i)
	{
		const float T = float(i) / N, E = T * T * (3 - 2 * T);
		Stops.Add(FSlateGradientStop(bHorizontal ? FVector2f(Wd * T, 0) : FVector2f(0, Ht * T), Fade(FMath::Lerp(A, B, E))));
	}
	FSlateDrawElement::MakeGradient(Out, Layer, At(X, Y, Wd, Ht), Stops, bHorizontal ? Orient_Vertical : Orient_Horizontal);
}
void FDinoPen::Lines(TArray<FVector2f> P, float Th, FLinearColor C)
{
	FSlateDrawElement::MakeLines(Out, Layer, At(0, 0, W, H), MoveTemp(P), ESlateDrawEffect::None, Fade(C), true, Th * Scale * Geo.Scale);
}
void FDinoPen::Blur(float X, float Y, float Wd, float Ht, float Strength)
{
	const float S = Strength * Alpha * Scale * Geo.Scale;
	if (S < 0.3f) return;
	int32 Kernel = FMath::Clamp(FMath::RoundToInt(S * 3.f), 3, 255); int32 Down = 0;
	if (S > 2.5f) { Down = S > 9.f ? 4 : 2; Kernel = FMath::Clamp(Kernel / Down, 3, 255); }
	if (Kernel % 2 == 0) ++Kernel;
	FSlateDrawElement::MakePostProcessBlur(Out, Layer, At(X, Y, Wd, Ht), FVector4f(float(Kernel), S / FMath::Max(1, Down), float(FMath::DivideAndRoundUp(FMath::RoundToInt(Wd * Scale * Geo.Scale), FMath::Max(1, Down))), float(FMath::DivideAndRoundUp(FMath::RoundToInt(Ht * Scale * Geo.Scale), FMath::Max(1, Down)))), Down);
	++Layer;
}
void FDinoPen::Side(float X1, float X2, float A)
{
	const FLinearColor D(0.004f, 0.006f, 0.008f, A), N(0.004f, 0.006f, 0.008f, 0.f);
	if (X2 >= X1) { Fill(0, 0, X1, H, D); Gradient(X1, 0, X2 - X1, H, D, N, true); }
	else { Gradient(X2, 0, X1 - X2, H, N, D, true); Fill(X1, 0, W - X1, H, D); }
	++Layer;
}
void FDinoPen::Patch(float X, float Y, float Wd, float Ht, float A)
{
	const int32 Nx = 20, Ny = 10; TArray<FVector2f> V, UV; TArray<FLinearColor> C; TArray<uint32> I;
	for (int32 j = 0; j <= Ny; ++j) for (int32 i = 0; i <= Nx; ++i)
	{
		const float U = float(i) / Nx, T = float(j) / Ny, E = FMath::SmoothStep(0.f, 0.30f, FMath::Min(U, 1.f - U)) * FMath::SmoothStep(0.f, 0.5f, FMath::Min(T, 1.f - T));
		V.Add(FVector2f(X + U * Wd, Y + T * Ht)); UV.Add(FVector2f(U, T)); C.Add(FLinearColor(0.004f, 0.006f, 0.008f, A * E));
		if (i < Nx && j < Ny) { const uint32 k = j * (Nx + 1) + i, n = k + Nx + 1; I.Append({ k, k + 1, n, n, k + 1, n + 1 }); }
	}
	Mesh(nullptr, V, UV, C, I); ++Layer;
}
void FDinoPen::Rule(float X, float Y, float Wd, FLinearColor C, float Grow)
{
	if (Grow <= 0.f) return;
	const float Ht = FMath::Clamp(Wd * 0.034f, 7.f, 13.f);
	PushClip(X - 4, Y - 4, (Wd + 8) * Grow, Ht + 8); Image(FDinoUIStyle::Get().Brush(TEXT("T_Mark_Line1")), X, Y, Wd, Ht, C); PopClip();
}
float FDinoPen::Key(float X, float Y, const FString& Name, float Px, FLinearColor C)
{
	const float T = float(FDinoUIStyle::Get().Measure(Name, EDinoFont::Small, Px).X), Hh = Px * 1.62f, Ww = FMath::Max(Hh, T + Px * 0.95f);
	// MakeBox receives the fill explicitly. Separate outline alpha keeps labels legible.
	static const FSlateRoundedBoxBrush Cap(FLinearColor::White, 6.f, FLinearColor(.86f,.79f,.65f,.78f), 1.8f);
	FSlateDrawElement::MakeBox(Out, Layer, At(X, Y, Ww, Hh), &Cap, ESlateDrawEffect::None, Fade(FLinearColor(.007f,.009f,.009f,.67f * C.A)));
	++Layer;
	Text(X + Ww * 0.5f, Y + Hh * 0.5f - Px * 0.62f, Name, EDinoFont::Small, Px, C, EDinoAlign::Centre);
	return Ww;
}
void FDinoPen::Hot(int32 Id, float X, float Y, float Wd, float Ht)
{
	if (Hots) Hots->Add({ FSlateRect(float(X + Shift.X), float(Y + Shift.Y), float(X + Shift.X) + Wd, float(Y + Shift.Y) + Ht), Id });
}
void FDinoPen::Mesh(const FSlateBrush* B, const TArray<FVector2f>& P, const TArray<FVector2f>& UV, const TArray<FLinearColor>& C, const TArray<uint32>& Idx)
{
	if (!B) B = FCoreStyle::Get().GetBrush("WhiteBrush");
	const FPaintGeometry PG = At(0, 0, W, H);
	const FSlateRenderTransform& RT = PG.GetAccumulatedRenderTransform();
	FSlateResourceHandle Handle = FSlateApplication::Get().GetRenderer()->GetResourceHandle(*B);
	// TexCoords.zw is the tiling multiplier for Slate image brushes. Keep material UVs separate.
	TArray<FSlateVertex> V; V.Reserve(P.Num());
	for (int32 i = 0; i < P.Num(); ++i) V.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, P[i], FVector4f(UV[i].X, UV[i].Y, 1.f, 1.f), UV[i], Fade(C[i]).ToFColor(true)));
	TArray<SlateIndex> I; I.Reserve(Idx.Num()); for (uint32 k : Idx) I.Add(SlateIndex(k));
	FSlateDrawElement::MakeCustomVerts(Out, Layer, Handle, V, I, nullptr, 0, 0);
}
void FDinoPen::PushClip(float X, float Y, float Wd, float Ht) { Out.PushClip(FSlateClippingZone(At(X, Y, Wd, Ht))); }
void FDinoPen::PopClip() { Out.PopClip(); }
