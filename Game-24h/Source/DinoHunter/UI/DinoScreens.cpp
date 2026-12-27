// How every screen looks. Design space: 1440 high (FDinoPen).
#include "UI/DinoUI.h"
#include "UI/DinoRoot.h"
#include "UI/DinoUIText.h"
#include "UI/DinoUISettings.h"
#include "UI/DinoJournal.h"
#include "UI/DinoTrophyView.h"
#include "Dino/Dinosaur.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"
#if __has_include("Nature/NatureSubsystem.h")
#include "Nature/NatureSubsystem.h"
#define DINO_HAS_NATURE 1
#else
#define DINO_HAS_NATURE 0
#endif
using namespace DinoInk;

// ---------------------------------------------------------------------------------------------------- the widget
void SDinoRoot::Construct(const FArguments&, UDinoUISubsystem* In)
{
	UI = In; SetCanTick(false); ForceVolatile(true);
	SetVisibility(TAttribute<EVisibility>::CreateLambda([this] { return UI.IsValid() && UI->BlocksInput() ? EVisibility::Visible : EVisibility::HitTestInvisible; }));
}
int32 SDinoRoot::OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle&, bool) const
{
	if (!UI.IsValid() || G.GetLocalSize().Y < 8) return Layer;
	FDinoPen P(G, Out, Layer, 1440.f);
	UI->Paint(P);
	return Layer + 1;
}
FVector2D SDinoRoot::Design(const FGeometry& G, const FPointerEvent& E) { return FVector2D(G.AbsoluteToLocal(E.GetScreenSpacePosition())) * (1440.0 / FMath::Max(1.0, double(G.GetLocalSize().Y))); }
FReply SDinoRoot::OnKeyDown(const FGeometry&, const FKeyEvent& E) { return UI.IsValid() && UI->KeyDown(E.GetKey()) ? FReply::Handled() : FReply::Unhandled(); }
FReply SDinoRoot::OnMouseMove(const FGeometry& G, const FPointerEvent& E) { if (!UI.IsValid() || !UI->BlocksInput()) return FReply::Unhandled(); if (!E.GetCursorDelta().IsNearlyZero()) UI->MouseMove(Design(G, E)); return FReply::Handled(); }
FReply SDinoRoot::OnMouseButtonDown(const FGeometry& G, const FPointerEvent& E)
{
	if (!UI.IsValid()) return FReply::Unhandled();
	if (E.GetEffectingButton() == EKeys::RightMouseButton) return UI->KeyDown(UI->GetScreen() == EDinoScreen::Journal ? EKeys::RightMouseButton : EKeys::Escape) ? FReply::Handled() : FReply::Unhandled();
	return UI->MouseDown(Design(G, E)) ? FReply::Handled().CaptureMouse(AsShared()).SetUserFocus(AsShared()) : FReply::Unhandled();
}
FReply SDinoRoot::OnMouseButtonUp(const FGeometry&, const FPointerEvent&) { if (UI.IsValid()) UI->MouseUp(); return FReply::Handled().ReleaseMouseCapture(); }
FReply SDinoRoot::OnMouseWheel(const FGeometry&, const FPointerEvent& E) { return UI.IsValid() && UI->Wheel(E.GetWheelDelta()) ? FReply::Handled() : FReply::Unhandled(); }

// ---------------------------------------------------------------------------------------------------- frame
void UDinoUISubsystem::Paint(FDinoPen& P)
{
	Hots.Reset(); P.Hots = &Hots;
	if (Hud())
	{
		if (BlurNow > 0.4f) P.Blur(0, 0, P.W, P.H, BlurNow);
		if (Dim > 0.01f) { P.Fill(0, 0, P.W, P.H, FLinearColor(0.004f, 0.005f, 0.006f, Dim)); P.Next(); }
		const float In = FMath::SmoothStep(0.f, 0.45f, ScreenT);
		P.Alpha = In;
		switch (Screen)
		{
		case EDinoScreen::Title: PaintTitle(P); break;
		case EDinoScreen::Pause: PaintPause(P); break;
		case EDinoScreen::Settings: PaintSettings(P); break;
		case EDinoScreen::Controls: PaintControls(P); break;
		case EDinoScreen::Rest: PaintRest(P); break;
		case EDinoScreen::Trophy: PaintTrophy(P); break;
		case EDinoScreen::Journal: P.Alpha = 1.f; PaintJournal(P); break;
		default: break;
		}
		P.Alpha = 1.f;
		PaintHud(P);
	}
	P.Next();
	if (LoadA > 0.003f) PaintLoading(P, LoadA);
	P.Next();
	if (FadeA > 0.003f) P.Fill(0, 0, P.W, P.H, FLinearColor(0, 0, 0, FadeA));
}

/** Items of the current screen as a list. ValueX < 0: only labels. */
void UDinoUISubsystem::PaintList(FDinoPen& P, float X, float Y, float Step, float Px, float VX, float VW)
{
	TArray<FItem> L; Items(Screen, L); FDinoUIStyle& St = FDinoUIStyle::Get();
	float Gap = 0.f;
	for (int32 i = 0; i < L.Num(); ++i)
	{
		if (i && L[i].Value.IsEmpty() && !L[i - 1].Value.IsEmpty()) Gap += Step * 0.42f;      // actions stand apart from the values
		const float F = i < 16 ? FocusEase[i] : 0.f, In = FMath::SmoothStep(0.05f * i, 0.05f * i + 0.35f, ScreenT); const float A0 = P.Alpha; P.Alpha *= In;
		const float YY = Y + i * Step + Gap, XX = X + 12.f * F - 18.f * (1.f - In);
		const FLinearColor C = FMath::Lerp(Light.CopyWithNewOpacity(0.88f), FLinearColor(1.f, 0.955f, 0.86f, 1.f), F);
		const float W = P.Text(XX, YY, L[i].Label, EDinoFont::Print, Px, C, EDinoAlign::Left, 1.f, true);
		if (F > 0.02f) P.Rule(XX - 6, YY + Px * 1.14f, W + 12, Accent.CopyWithNewOpacity(F), F);      // a pen stroke is drawn under the chosen line
		P.Hot(i, X - 20, YY - Step * 0.12f, L[i].Value.IsEmpty() ? FMath::Max(W + 60, 420.f) : VX + VW - X + 40, Step * 0.96f);
		if (!L[i].Value.IsEmpty())
		{
			const float Mid = VX + VW * 0.5f, VPx = Px * 0.94f; const FLinearColor VC = FMath::Lerp(Light.CopyWithNewOpacity(0.92f), FLinearColor(1.f, 0.955f, 0.86f, 1.f), F);
			if (L[i].Slide >= 0.f)
			{
				const float SW = VW - 130.f, SY = YY + Px * 0.72f, V = FMath::Clamp(L[i].Slide, 0.f, 1.f);
				P.Fill(VX, SY - 1.5f, SW, 3.f, Light.CopyWithNewOpacity(0.34f)); P.Next(); P.Fill(VX, SY - 2.2f, SW * V, 4.4f, FMath::Lerp(Light.CopyWithNewOpacity(0.75f), Accent, F));
				P.Next(); P.Image(St.Brush(TEXT("T_Mark_Dot")), VX + SW * V - 14, SY - 14, 28, 28, FMath::Lerp(Light, Accent, F));
				P.Text(VX + VW, YY + Px * 0.10f, L[i].Value, EDinoFont::Print, VPx * 0.92f, VC, EDinoAlign::Right, 1.f, true);
				P.Hot(100 + i, VX, YY - 6, SW, Step * 0.9f);
			}
			else
			{
				P.Text(Mid, YY, L[i].Value, EDinoFont::Print, VPx, VC, EDinoAlign::Centre, 1.f, true);
				const float AS = Px * 0.62f; P.Image(St.Brush(TEXT("T_Mark_Left")), VX, YY + Px * 0.40f, AS * 0.8f, AS, VC.CopyWithNewOpacity(0.55f + 0.45f * F)); P.Image(St.Brush(TEXT("T_Mark_Right")), VX + VW - AS * 0.8f, YY + Px * 0.40f, AS * 0.8f, AS, VC.CopyWithNewOpacity(0.55f + 0.45f * F));
				P.Hot(200 + i, VX - 20, YY - 6, VW * 0.4f, Step * 0.9f); P.Hot(300 + i, VX + VW * 0.6f, YY - 6, VW * 0.4f + 20, Step * 0.9f);
			}
		}
		P.Alpha = A0;
	}
	P.Next();
}
void UDinoUISubsystem::Footer(FDinoPen& P, std::initializer_list<TPair<FString, FString>> Keys)
{
	float X = 172; const float Y = 1340;
	for (const TPair<FString, FString>& K : Keys) { X += P.Key(X, Y, K.Key, 23, Light) + 14; X += P.Text(X, Y + 3, K.Value, EDinoFont::Print, 27, Light.CopyWithNewOpacity(0.8f), EDinoAlign::Left, 1.f, true) + 44; }
}

// ---------------------------------------------------------------------------------------------------- title, pause, settings
void UDinoUISubsystem::PaintTitle(FDinoPen& P)
{
	FDinoUIStyle& St = FDinoUIStyle::Get(); const float Slow = FMath::SmoothStep(0.4f, 2.6f, ScreenT);
	P.Side(330, 1500, 0.70f);
	P.Gradient(0, P.H - 420, P.W, 420, FLinearColor(0, 0, 0, 0), FLinearColor(0.004f, 0.006f, 0.008f, 0.42f), false); P.Next();
	if (const FSlateBrush* T = St.Brush(TEXT("T_UI_Title")))
	{
		// Source_Assets/ui/T_UI_Title.png is NPOT. A compiling texture may report a square placeholder.
		constexpr float W = 1010, H = W * 278.f / 2048.f; const float A0 = P.Alpha; P.Alpha = Slow;
		P.Image(T, 174, 172, W, H, FLinearColor(0, 0, 0, 0.45f)); P.Next(); P.Image(T, 172, 166, W, H, FLinearColor(0.86f, 0.80f, 0.68f)); P.Next(); P.Alpha = A0;
		P.Text(174, 166 + H + 30, FDinoText::Get(TEXT("menu.sub")), EDinoFont::Print, 36, Light.CopyWithNewOpacity(0.92f * Slow), EDinoAlign::Left, 1.f, true);
	}
	else P.Text(165, 150, TEXT("DINO HUNTER"), EDinoFont::Hand, 170, Light, EDinoAlign::Left, 1.f, true);
	PaintList(P, 172, 590, 96, 58, -1, 0);
	// seven marks: what is in the journal
	const int32 N = NumTrophies(); float X = 172;
	for (int32 i = 0; i < 7; ++i) { const bool b = HasTrophy(EDinoSpecies(i)); P.Image(St.Brush(b ? TEXT("T_Mark_Dot") : TEXT("T_Mark_Ring")), X, 1300, 26, 26, b ? Accent : Light.CopyWithNewOpacity(0.7f)); X += 42; }
	P.Text(X + 16, 1294, FDinoText::Fmt(TEXT("menu.trophies"), { FString::FromInt(N) }), EDinoFont::Print, 33, Light.CopyWithNewOpacity(0.92f), EDinoAlign::Left, 1.f, true);
}
/** Heading of a screen in the book face with a pen stroke below, the same everywhere. */
static void Head(FDinoPen& P, float X, float Y, const FString& S, float T, float Px = 104.f)
{
	const float W = P.Text(X, Y, S, EDinoFont::Print, Px, Light, EDinoAlign::Left, 1.f, true);
	P.Next(); P.Rule(X + 2, Y + Px * 1.24f, FMath::Max(W * 0.92f, 380.f), Accent, FMath::SmoothStep(0.15f, 0.85f, T));
}
void UDinoUISubsystem::PaintPause(FDinoPen& P)
{
	P.Side(500, 1500, 0.55f); Head(P, 172, 170, FDinoText::Get(TEXT("menu.pause")), ScreenT);
	PaintList(P, 172, 420, 96, 58, -1, 0);
}
void UDinoUISubsystem::PaintSettings(FDinoPen& P)
{
	P.Side(1480, 2060, 0.80f); Head(P, 172, 112, FDinoText::Get(TEXT("menu.settings")), ScreenT);
	PaintList(P, 172, 318, 79, 43, 880, 560);
}
void UDinoUISubsystem::PaintControls(FDinoPen& P)
{
	P.Fill(0, 0, P.W, P.H, FLinearColor(0.004f, 0.006f, 0.008f, 0.30f)); P.Next(); Head(P, 172, 112, FDinoText::Get(TEXT("menu.controls")), ScreenT);
	struct R { const TCHAR* K; const TCHAR* T; };
	static const TArray<R> C[3] = {
		{ { TEXT("W A S D"), TEXT("key.move") }, { TEXT("k.mouse"), TEXT("key.look") }, { TEXT("Shift"), TEXT("key.sprint") }, { TEXT("Alt"), TEXT("key.jog") }, { TEXT("C"), TEXT("key.crouch") }, { TEXT("X"), TEXT("key.prone") }, { TEXT("k.space"), TEXT("key.step") } },
		{ { TEXT("k.rmb"), TEXT("key.aim") }, { TEXT("Shift"), TEXT("key.breath") }, { TEXT("k.wheel"), TEXT("key.zoom") }, { TEXT("k.lmb"), TEXT("key.fire") }, { TEXT("k.lmb"), TEXT("key.bolt") }, { TEXT("R"), TEXT("key.load") }, { TEXT("F"), TEXT("key.inspect") } },
		{ { TEXT("E"), TEXT("key.examine") }, { TEXT("Q"), TEXT("key.wind") }, { TEXT("J"), TEXT("key.journal") }, { TEXT("F1"), TEXT("key.hints") }, { TEXT("Esc"), TEXT("key.menu") } } };
	static const TCHAR* Hd[3] = { TEXT("ctl.walk"), TEXT("ctl.rifle"), TEXT("ctl.sense") };
	const float CW = (P.W - 2 * 172) / 3.f;
	for (int32 c = 0; c < 3; ++c)
	{
		const float X = 172 + c * CW; float Y = 340;
		P.Text(X, Y, FDinoText::Get(Hd[c]), EDinoFont::Print, 46, Accent, EDinoAlign::Left, 1.f, true); Y += 96;
		for (const R& r : C[c])
		{
			const FString K = FString(r.K).StartsWith(TEXT("k.")) ? FDinoText::Get(r.K) : FString(r.K);
			P.Key(X, Y, K, 28, Light); const float h = P.Block(X + 190, Y + 3, CW - 230, FDinoText::Get(r.T), EDinoFont::Print, 37, Light, 1.2f, EDinoAlign::Left, 1.f, true); Y += FMath::Max(76.f, h + 34.f);
		}
	}
	float Y = 1040; for (const TCHAR* T : { TEXT("ctl.tip1"), TEXT("ctl.tip2"), TEXT("ctl.tip3") }) { P.Text(172, Y, FDinoText::Get(T), EDinoFont::Print, 38, Light.CopyWithNewOpacity(0.90f), EDinoAlign::Left, 1.f, true); Y += 58; }
	PaintList(P, 172, 1290, 80, 50, -1, 0);
}
void UDinoUISubsystem::PaintRest(FDinoPen& P)
{
	const float X = FMath::Max(72.f, P.W - 1072.f);
	P.Side(X - 90, X - 620, 0.82f); Head(P, X, 212, FDinoText::Get(TEXT("rest.title")), ScreenT);
#if DINO_HAS_NATURE
	if (const UNatureSubsystem* N = UNatureSubsystem::Get(GetTickableGameObjectWorld()))
		P.Text(X, 384, FDinoText::Fmt(TEXT("rest.now"), { FDinoText::Clock(N->GetHour()), FDinoText::Get(FString::Printf(TEXT("weather.%d"), int32(N->GetWeather()))), FDinoText::Season(N->GetSeason()) }), EDinoFont::Print, 40, Light.CopyWithNewOpacity(0.92f), EDinoAlign::Left, 1.f, true);
#endif
	PaintList(P, X, 520, 108, 54, X + 370.f, 530);
}

// ---------------------------------------------------------------------------------------------------- the open book, full screen
static void PageStrip(FDinoPen& P, const FSlateBrush* Tex, bool bRight, float X0, float X1, float Y, float H, float U0, float U1)
{
	// one page as strips: it rises towards the gutter and gets darker there
	const int32 N = 28; TArray<FVector2f> V, UV; TArray<FLinearColor> C; TArray<uint32> I;
	for (int32 i = 0; i <= N; ++i)
	{
		const float T = float(i) / N, G = bRight ? T : 1.f - T;            // G = 0 at the gutter
		const float Rise = 16.f * FMath::Exp(-G * 9.f) - 9.f * FMath::Exp(-FMath::Square((G - 0.22f) * 5.f));
		float S = 1.f - 0.62f * FMath::Exp(-G * 26.f) - 0.20f * FMath::Exp(-G * 7.f) + 0.05f * FMath::Exp(-FMath::Square((G - 0.30f) * 4.f)); if (!bRight) S *= 0.955f; S -= 0.07f * G * G;
		const float X = FMath::Lerp(X0, X1, T);
		V.Add(FVector2f(X, Y + Rise)); V.Add(FVector2f(X, Y + H + Rise * 0.8f)); const float U = FMath::Lerp(U0, U1, T); UV.Add(FVector2f(U, 0.f)); UV.Add(FVector2f(U, 1.f));
		C.Add(FLinearColor(S, S * 0.985f, S * 0.955f, 1)); C.Add(FLinearColor(S * 0.94f, S * 0.92f, S * 0.885f, 1));
		if (i < N) { const uint32 k = i * 2; I.Append({ k, k + 2, k + 1, k + 1, k + 2, k + 3 }); }
	}
	P.Mesh(Tex, V, UV, C, I);
}
void UDinoUISubsystem::PaintJournal(FDinoPen& P)
{
	FDinoUIStyle& St = FDinoUIStyle::Get(); const float Ease = BookOpen * BookOpen * (3 - 2 * BookOpen);
	const float H = 1270, PW = H * UDinoJournal::PageW / UDinoJournal::PageH, CX = P.W * 0.5f;
	auto Marks = [&](float A)
	{
		// quiet page arrows and keys at the lower edge
		const float A0 = P.Alpha; P.Alpha = A; const float EX = CX + PW + 62;
		if (Spread < UDinoJournal::NumSpreads - 1) P.Image(St.Brush(TEXT("T_Mark_Right")), FMath::Min(EX, P.W - 70), P.H * 0.5f - 30, 40, 60, Light.CopyWithNewOpacity(HotOver == 1001 ? 1.f : 0.75f));
		if (Spread > 0) P.Image(St.Brush(TEXT("T_Mark_Left")), FMath::Max(P.W - EX - 40, 30.f), P.H * 0.5f - 30, 40, 60, Light.CopyWithNewOpacity(HotOver == 1000 ? 1.f : 0.75f));
		// how to turn and close, in the free corner beside the book
		const float KX = P.W - 222; P.Patch(KX - 110, 1220, 420, 230, 0.8f);
		float X = KX; X += P.Key(X, 1284, TEXT("A"), 24, Light) + 8; X += P.Key(X, 1284, TEXT("D"), 24, Light) + 12; P.Text(X, 1287, FDinoText::Get(TEXT("j.hint")), EDinoFont::Print, 30, Light, EDinoAlign::Left, 1.f, true);
		X = KX; X += P.Key(X, 1346, TEXT("Esc"), 24, Light) + 12; P.Text(X, 1349, FDinoText::Get(TEXT("j.close")), EDinoFont::Print, 30, Light, EDinoAlign::Left, 1.f, true);
		P.Alpha = A0;
	};
	P.Hot(1000, 0, 0, P.W * 0.16f, P.H); P.Hot(1001, P.W * 0.84f, 0, P.W * 0.16f, P.H);
	if (bBook3D) { if (FlipTo < 0 && BookOpen > 0.98f) Marks(FMath::SmoothStep(1.8f, 2.6f, ScreenT) * 0.9f); return; }

	P.Shift = FVector2D(0, 50.f * (1 - Ease)); P.Alpha = Ease; const float Y = (P.H - H) * 0.5f;
	if (!Journal) return;
	const bool bFlip = FlipTo >= 0, bFwd = FlipTo > Spread;
	UTextureRenderTarget2D* A = Journal->Render(Spread, Fill, 0); UTextureRenderTarget2D* B = bFlip ? Journal->Render(FlipTo, -1, 1) : A;
	const FVector2D Sz(2560, 1600); const FSlateBrush* Ab = St.BrushOf(A, Sz); const FSlateBrush* Bb = St.BrushOf(B, Sz);
	// shadow, leather, page block
	for (int32 i = 0; i < 9; ++i) { const float g = 8.f + i * 9.f; static const FSlateRoundedBoxBrush Sh(FLinearColor::White, 40.f); FSlateDrawElement::MakeBox(P.Out, P.Layer, P.At(CX - PW - 40 - g, Y - 26 - g + 20, 2 * (PW + 40 + g), H + 52 + 2 * g), &Sh, ESlateDrawEffect::None, P.Fade(FLinearColor(0, 0, 0, 0.060f))); }
	P.Next();
	if (const FSlateBrush* L = St.Brush(TEXT("T_UI_Cover"))) P.Image(L, CX - PW - 40, Y - 26, 2 * PW + 80, H + 56); else P.Fill(CX - PW - 40, Y - 26, 2 * PW + 80, H + 56, FLinearColor(0.045f, 0.018f, 0.008f));
	P.Next();
	for (int32 i = 9; i >= 0; --i) for (int32 s = 0; s < 2; ++s)
	{
		const float O = i * 1.9f, T = 0.40f + 0.22f * float((i * 7 + s * 3) % 5) / 4.f - 0.012f * i; const FLinearColor C(T, T * 0.83f, T * 0.58f);
		P.Fill(s ? CX : CX - PW - O, Y + 4 + O * 0.35f, PW + O, H - 2 + O * 0.35f, C); P.Next();
	}
	const FSlateBrush* LeftT = !bFlip ? Ab : bFwd ? Ab : Bb; const FSlateBrush* RightT = !bFlip ? Ab : bFwd ? Bb : Ab;
	PageStrip(P, LeftT, false, CX - PW, CX, Y, H, 0.f, 0.5f); PageStrip(P, RightT, true, CX, CX + PW, Y, H, 0.5f, 1.f); P.Next();
	if (bFlip)
	{
		// the leaf: bends while it turns, front = right page of one spread, back = left page of the next
		const float F0 = FlipT * FlipT * (3 - 2 * FlipT), F = bFwd ? F0 : 1.f - F0; const FSlateBrush* Front = bFwd ? Ab : Bb; const FSlateBrush* Back = bFwd ? Bb : Ab;
		const int32 N = 40; TArray<FVector2f> Pt; TArray<float> Sh, Lift; float X = CX, Z = 0; const float D = PW / N;
		for (int32 i = 0; i <= N; ++i)
		{
			const float S = float(i) / N, Th = FMath::Clamp(PI * F + 1.5f * FMath::Sin(2.f * PI * F) * (S - 0.35f), 0.f, PI);
			if (i) { X += FMath::Cos(Th) * D; Z += FMath::Sin(Th) * D; }
			Pt.Add(FVector2f(X, Z)); Sh.Add(Th); 
		}
		// shadow on the page below
		{ const float SX = Pt[N].X, A0 = 0.34f * FMath::Sin(F * PI); if (SX > CX) P.Gradient(CX, Y, SX - CX + 60, H, FLinearColor(0, 0, 0, A0), FLinearColor(0, 0, 0, 0), true); else P.Gradient(SX - 60, Y, CX - SX + 60, H, FLinearColor(0, 0, 0, 0), FLinearColor(0, 0, 0, A0), true); P.Next(); }
		for (int32 Pass = 0; Pass < 2; ++Pass)
		{
			TArray<FVector2f> V, UV; TArray<FLinearColor> C; TArray<uint32> I;
			for (int32 i = 0; i <= N; ++i)
			{
				const float S = float(i) / N, K = 1.f + Pt[i].Y / PW * 0.085f, Cy = Y + H * 0.42f; const float L = 0.72f + 0.30f * FMath::Abs(FMath::Cos(Sh[i])) - 0.10f * (Pass ? 1.f : 0.f) * FMath::Sin(Sh[i]);
				const float Xs = CX + (Pt[i].X - CX) * K; V.Add(FVector2f(Xs, Cy + (Y - Cy) * K)); V.Add(FVector2f(Xs, Cy + (Y + H - Cy) * K));
				const float U = Pass ? 0.5f - 0.5f * S : 0.5f + 0.5f * S; UV.Add(FVector2f(U, 0)); UV.Add(FVector2f(U, 1)); C.Add(FLinearColor(L, L * 0.985f, L * 0.95f, 1)); C.Add(FLinearColor(L * 0.94f, L * 0.92f, L * 0.88f, 1));
				if (i < N) { const bool bFront = Pt[i + 1].X > Pt[i].X; if (bFront == (Pass == 0)) { const uint32 k = i * 2; I.Append({ k, k + 2, k + 1, k + 1, k + 2, k + 3 }); } }
			}
			if (I.Num()) { P.Mesh(Pass ? Back : Front, V, UV, C, I); P.Next(); }
		}
	}
	if (Spread == 0 && !bFlip) for (int32 i = 0; i < 7; ++i) { const FBox2D C = UDinoJournal::Cell(i); const float K = PW / UDinoJournal::PageW; P.Hot(1010 + i, CX - PW + float(C.Min.X) * K, Y + float(C.Min.Y) * K, float(C.GetSize().X) * K, float(C.GetSize().Y) * K + 60); }
	P.Shift = FVector2D::ZeroVector; Marks(Ease); P.Alpha = 1.f;
}

// ---------------------------------------------------------------------------------------------------- trophy view
void UDinoUISubsystem::PaintTrophy(FDinoPen& P)
{
	const ADinosaur* A = Target.Animal.Get(); if (!A) return;
	const float X = P.W - 760, In = FMath::SmoothStep(1.4f, 2.6f, ScreenT); P.Alpha *= In;
	P.Side(X - 70, X - 460, 0.78f); Head(P, X, 160, FDinoText::Species(A->Who.Species), ScreenT - 1.5f, FDinoText::Species(A->Who.Species).Len() > 14 ? 68.f : 84.f);
	const TArray<FDinoShotRecord>& S = A->Shots(); float Y = 312;
	const FDinoTrophy T = MakeTrophy(const_cast<ADinosaur*>(A));
	P.Text(X + 4, Y, FDinoText::Animal(T) + TEXT(", ") + FDinoText::Weight(T.MassKg), EDinoFont::Print, 36, Light.CopyWithNewOpacity(0.94f), EDinoAlign::Left, 1.f, true); Y += 118;
	if (S.IsValidIndex(TrophyShot))
	{
		const FDinoShotRecord& R = S[TrophyShot];
		P.Text(X, Y, S.Num() > 1 ? FDinoText::Fmt(TEXT("tv.shot"), { FString::FromInt(TrophyShot + 1), FString::FromInt(S.Num()) }) : FDinoText::Get(TEXT("tv.title")), EDinoFont::Print, 44, Accent, EDinoAlign::Left, 1.f, true); Y += 86;
		float Depth = 0, E = 0; TArray<FString> Hit; for (const FDinoShotSegment& G : R.Path)
		{
			Depth += float((G.Out - G.In).Size()); E = FMath::Max(E, G.EnergyIn);
			if (G.Organ != EDinoOrgan::Skin && G.Organ != EDinoOrgan::Muscle && G.Organ != EDinoOrgan::None) Hit.AddUnique(FDinoText::Get(TEXT("org.") + StaticEnum<EDinoOrgan>()->GetNameStringByValue(int64(G.Organ))));
		}
		if (!Hit.Num()) Hit.Add(FDinoText::Get(TEXT("org.Muscle")));
		auto Row = [&](const TCHAR* K, const FString& V)
		{
			P.Text(X, Y, FDinoText::Get(K), EDinoFont::Print, 36, Light.CopyWithNewOpacity(0.84f), EDinoAlign::Left, 1.f, true);
			const float h = P.Block(X + 280, Y - 2, 400, V, EDinoFont::Print, 39, Light, 1.2f, EDinoAlign::Left, 1.f, true); Y += FMath::Max(66.f, h + 18.f);
		};
		Row(TEXT("tv.dist"), FDinoText::Fmt(TEXT("u.m"), { FDinoText::Number(R.Distance) })); Row(TEXT("tv.flight"), FDinoText::Fmt(TEXT("u.s"), { FDinoText::Number(R.FlightTime, 2) }));
		if (E > 1) Row(TEXT("tv.energy"), FDinoText::Fmt(TEXT("u.kj"), { FDinoText::Number(E / 1000.f, 1) }));
		Row(TEXT("tv.depth"), FDinoText::Fmt(TEXT("u.cm"), { FDinoText::Number(Depth) })); Row(TEXT("tv.hit"), FString::Join(Hit, TEXT(", ")));
		P.Text(X, Y + 6, FDinoText::Get(R.bDeflected ? TEXT("tv.defl") : R.bExit ? TEXT("tv.exit") : TEXT("tv.inside")), EDinoFont::Print, 37, Light, EDinoAlign::Left, 1.f, true);
	}
	TArray<FItem> L; Items(Screen, L); PaintList(P, X, 1210 - (L.Num() - 1) * 84, 84, 48, -1, 0);
}

// ---------------------------------------------------------------------------------------------------- loading
void SDinoLoading::Draw(FDinoPen& P, const FSlateBrush* B, const FString& Tip, double Time)
{
	P.Fill(0, 0, P.W, P.H, FLinearColor(0.003f, 0.004f, 0.005f)); P.Next();
	if (B)
	{
		const float Asp = float(B->ImageSize.X / FMath::Max(1.f, B->ImageSize.Y)), Z = 1.035f + 0.02f * FMath::Sin(float(Time) * 0.05f); float W = P.W, H = W / Asp; if (H < P.H) { H = P.H; W = H * Asp; } W *= Z; H *= Z;
		P.Image(B, (P.W - W) * 0.5f, (P.H - H) * 0.5f, W, H); P.Next();
	}
	P.Gradient(0, P.H - 460, P.W, 460, FLinearColor(0, 0, 0, 0), FLinearColor(0, 0, 0, 0.72f), false); P.Next();
	P.Block(172, 1236, 1700, Tip, EDinoFont::Print, 46, Light, 1.25f, EDinoAlign::Left, 1.f, true);
}
int32 SDinoLoading::OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle&, bool) const
{
	if (G.GetLocalSize().Y < 8) return Layer;
	FDinoPen P(G, Out, Layer, 1440.f); Draw(P, Picture, Tip, 0.0); return Layer + 1;
}
void UDinoUISubsystem::PaintLoading(FDinoPen& P, float A)
{
	const float A0 = P.Alpha; P.Alpha = A; SDinoLoading::Draw(P, FDinoUIStyle::Get().Brush(TEXT("T_UI_Loading")), FDinoText::Get(FString::Printf(TEXT("load.%d"), 1 + LoadTip % 5)), Now); P.Alpha = A0;
}

// ---------------------------------------------------------------------------------------------------- in the field
void UDinoUISubsystem::PaintHud(FDinoPen& P)
{
	FDinoUIStyle& St = FDinoUIStyle::Get(); const bool bField = Screen == EDinoScreen::None && !bResting;
	const float CX = P.W * 0.5f;
	if (PromptA > 0.01f && bField)
	{
		const float A0 = P.Alpha; P.Alpha = PromptA; const float TW = float(St.Measure(PromptText, EDinoFont::Print, 40).X), Kw = 48, X = CX - (TW + Kw + 18) * 0.5f, Y = 1130; P.Patch(X - 170, Y - 60, TW + Kw + 18 + 340, 166, 0.72f);
		P.Key(X, Y, TEXT("E"), 28, Light); P.Text(X + Kw + 18, Y - 1, PromptText, EDinoFont::Print, 40, Light, EDinoAlign::Left, 1.f, true); P.Alpha = A0;
	}
	if (Note.T >= 0 && Note.T < Note.Len && !Note.Head.IsEmpty() && (bField || bOpening))
	{
		const float A0 = P.Alpha; P.Alpha = FMath::SmoothStep(0.f, 0.6f, Note.T) * (1.f - FMath::SmoothStep(Note.Len - 1.f, Note.Len, Note.T)); const bool bOne = Note.Body.IsEmpty(); const float Y = bOne ? 1170 : 1100;
		const float Wd = FMath::Max(float(St.Measure(Note.Head, EDinoFont::Print, 62).X), bOne ? 0.f : FMath::Min(1400.f, float(St.Measure(Note.Body, EDinoFont::Print, 42).X)));
		P.Patch(CX - Wd * 0.5f - 330, Y - 110, Wd + 660, bOne ? 300 : 420, 0.86f);
		P.Text(CX, Y, Note.Head, EDinoFont::Print, 62, Light, EDinoAlign::Centre, 1.f, true);
		if (!bOne) P.Block(CX - 700, Y + 92, 1400, Note.Body, EDinoFont::Print, 42, Light, 1.25f, EDinoAlign::Centre, 1.f, true);
		P.Alpha = A0;
	}
	if (Hints.Num() && bField)
	{
		const FHint& H = Hints[0]; const float A0 = P.Alpha; P.Alpha = FMath::SmoothStep(0.f, 0.5f, H.T) * (1.f - FMath::SmoothStep(H.Len - 0.7f, H.Len, H.T)); float X = 96;
		P.Patch(X - 190, 1246, float(St.Measure(H.Keys, EDinoFont::Small, 28).X + St.Measure(H.Text, EDinoFont::Print, 40).X) + 430, 184, 0.76f);
		X += P.Key(X, 1316, H.Keys, 28, Light) + 18; P.Text(X, 1315, H.Text, EDinoFont::Print, 40, Light, EDinoAlign::Left, 1.f, true); P.Alpha = A0;
	}
	if (WindT < 6.f && bField)
	{
		// three grass blades lean with the wind, the arrow lies on the ground plane and turns with the view
		const float A0 = P.Alpha; P.Alpha = FMath::SmoothStep(0.f, 0.4f, WindT) * (1.f - FMath::SmoothStep(4.8f, 6.f, WindT)); const APlayerController* C = PC(); const float View0 = C && C->PlayerCameraManager ? float(C->PlayerCameraManager->GetCameraRotation().Yaw) : 0.f;
		const float Sp = float(Wind.Size2D()), Yaw = FMath::DegreesToRadians(float(Wind.Rotation().Yaw) - View0 + 3.f * FMath::Sin(WindWobble * 2.1f)); const float X = P.W - 470, Y = 1222, Rx = 104, Ry = 44; P.Patch(X - 330, Y - 130, 660, 330, 0.78f);
		TArray<FVector2f> Ring; for (int32 i = 0; i <= 64; ++i) { const float a = 2 * PI * i / 64; Ring.Add(FVector2f(X + Rx * FMath::Sin(a), Y - Ry * FMath::Cos(a))); } P.Lines(Ring, 2.2f, Light.CopyWithNewOpacity(0.55f)); P.Next();
		auto G = [&](float F, float S) { return FVector2f(X + Rx * (F * FMath::Sin(Yaw) + S * FMath::Cos(Yaw)), Y - Ry * (F * FMath::Cos(Yaw) - S * FMath::Sin(Yaw))); };
		if (Sp > 0.3f) { P.Lines({ G(-0.86f, 0), G(0.90f, 0) }, 4.5f, Light); P.Lines({ G(0.52f, 0.24f), G(0.92f, 0), G(0.52f, -0.24f) }, 4.5f, Light); }
		P.Text(X, Y + 58, FDinoText::Get(Sp < 0.5f ? TEXT("wind.0") : Sp < 3.5f ? TEXT("wind.1") : Sp < 8.f ? TEXT("wind.2") : TEXT("wind.3")) + (Sp < 0.5f ? FString() : TEXT(", ") + FDinoText::Fmt(TEXT("wind.ms"), { FDinoText::Number(Sp) })), EDinoFont::Print, 38, Light, EDinoAlign::Centre, 1.f, true); P.Alpha = A0;
	}
	if (AmmoMag >= 0 && AmmoT < 4.f && bField && FDinoSettings::Get().bAmmo)
	{
		const float A0 = P.Alpha; P.Alpha = 1.f - FMath::SmoothStep(3.f, 4.f, AmmoT); const FSlateBrush* B = St.Brush(TEXT("T_Mark_Round")); P.Patch(P.W - 300, 1140, 290, 300, 0.75f);
		for (int32 i = 0; i < 5; ++i) { const bool bIn = i == 0 ? bAmmoCh : i <= AmmoMag; P.Image(B, P.W - 214, 1340 - i * 30 - (i ? 12 : 0), 110, 25, bIn ? Light : Light.CopyWithNewOpacity(0.20f)); } P.Alpha = A0;
	}
	if (bResting && RestT > 1.2f)
	{
		// the clock of the passing day
#if DINO_HAS_NATURE
		if (const UNatureSubsystem* N = UNatureSubsystem::Get(GetTickableGameObjectWorld()))
		{
			const float A0 = P.Alpha; P.Alpha = FMath::SmoothStep(1.2f, 2.4f, RestT); P.Patch(CX - 380, 1190, 760, 230, 0.70f);
			P.Text(CX, 1262, FDinoText::Clock(FMath::FloorToFloat(N->GetHour() * 6.f) / 6.f), EDinoFont::Print, 62, Light, EDinoAlign::Centre, 1.f, true);
			P.Text(CX, 1336, FDinoText::Get(FString::Printf(TEXT("weather.%d"), int32(N->GetWeather()))) + TEXT(", ") + FDinoText::Season(N->GetSeason()), EDinoFont::Print, 36, Light, EDinoAlign::Centre, 1.f, true); P.Alpha = A0;
		}
#endif
	}
	if (KeyListA > 0.01f && bField)
	{
		const float A0 = P.Alpha; P.Alpha = KeyListA; P.Side(560, 1080, 0.74f); float Y = 250;
		static const TPair<const TCHAR*, const TCHAR*> K[] = { { TEXT("W A S D"), TEXT("key.move") }, { TEXT("Shift"), TEXT("key.sprint") }, { TEXT("C"), TEXT("key.crouch") }, { TEXT("X"), TEXT("key.prone") }, { TEXT("k.space"), TEXT("key.step") }, { TEXT("k.rmb"), TEXT("key.aim") }, { TEXT("k.lmb"), TEXT("key.fire") }, { TEXT("R"), TEXT("key.load") }, { TEXT("E"), TEXT("key.examine") }, { TEXT("Q"), TEXT("key.wind") }, { TEXT("J"), TEXT("key.journal") }, { TEXT("Esc"), TEXT("key.menu") } };
		for (const auto& k : K) { const FString N = FString(k.Key).StartsWith(TEXT("k.")) ? FDinoText::Get(k.Key) : FString(k.Key); P.Key(84, Y, N, 25, Light); P.Text(260, Y, FDinoText::Get(k.Value), EDinoFont::Print, 38, Light, EDinoAlign::Left, 1.f, true); Y += 68; }
		P.Alpha = A0;
	}
}
