#include "UI/DinoJournal.h"
#include "UI/DinoUIStyle.h"
#include "UI/DinoUIText.h"
#include "DinoHunterModule.h"
#include "Capture/DinoSceneParams.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Engine/TextureRenderTarget2D.h"
#include "TextureResource.h"
#include "Engine/Texture2D.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SWindow.h"
#include "Widgets/SVirtualWindow.h"
#include "Input/HittestGrid.h"
#include "Rendering/SlateDrawBuffer.h"
#include "Modules/ModuleManager.h"
#include "Misc/App.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
// module without a public link dependency: only its virtual interface is used (the same way as UMG's FWidgetRenderer)
#include "../../SlateRHIRenderer/Public/Interfaces/ISlate3DRenderer.h"
#include "../../SlateRHIRenderer/Public/Interfaces/ISlateRHIRendererModule.h"

static const TCHAR* JournalSlot()
{
	// An offscreen QA profile must never overwrite or clear a person's journal.
	return FParse::Param(FCommandLine::Get(), TEXT("TestJournal")) ?
		TEXT("DinoJournal_CaptureQA") : TEXT("DinoJournal");
}

class SDinoSpread : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDinoSpread) {} SLATE_END_ARGS()
	void Construct(const FArguments&, UDinoJournal* J, int32 InSlot) { Journal = J; Slot = InSlot; }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(2 * UDinoJournal::PageW, UDinoJournal::PageH); }
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle&, bool) const override
	{
		FDinoPen P(G, Out, Layer, UDinoJournal::PageH);
		if (Journal.IsValid()) Journal->Paint(P, Spread, Fill, Slot);
		return Layer + 1;
	}
	TWeakObjectPtr<UDinoJournal> Journal; int32 Slot = 0, Spread = 0; float Fill = -1;
};

// ---- data ------------------------------------------------------------------------------------------------------------
void UDinoJournal::Load()
{
	if (FParse::Param(FCommandLine::Get(), TEXT("ResetJournal"))) UGameplayStatics::DeleteGameInSlot(JournalSlot(), 0);
	Data = UGameplayStatics::DoesSaveGameExist(JournalSlot(), 0) ? Cast<UDinoJournalSave>(UGameplayStatics::LoadGameFromSlot(JournalSlot(), 0)) : nullptr;
	if (!Data) Data = NewObject<UDinoJournalSave>(this);
	Data->Taken.SetNumZeroed(7);
	Data->Trophies.RemoveAll([](const FDinoTrophy& T) { return int32(T.Species) > 6; });
	// scenes for the camera do not touch the player's book
	bCanSave = !FDinoSceneParams::Get().IsCapturing() || FParse::Param(FCommandLine::Get(), TEXT("SaveJournal"));
	UE_LOG(LogDino, Display, TEXT("Journal: %d trophies"), Data->Trophies.Num());
}
void UDinoJournal::Save()
{
	if (Data && bCanSave && !UGameplayStatics::SaveGameToSlot(Data, JournalSlot(), 0)) UE_LOG(LogDino, Error, TEXT("Journal could not be saved"));
}
void UDinoJournal::Reset() { UGameplayStatics::DeleteGameInSlot(JournalSlot(), 0); Data = NewObject<UDinoJournalSave>(this); Data->Taken.SetNumZeroed(7); }
const FDinoTrophy* UDinoJournal::Find(EDinoSpecies S) const { return Data ? Data->Trophies.FindByPredicate([S](const FDinoTrophy& T) { return T.Species == S; }) : nullptr; }
bool UDinoJournal::Add(const FDinoTrophy& T)
{
	if (!Data || int32(T.Species) > 6) return false;
	Data->Taken[int32(T.Species)]++;
	FDinoTrophy* Old = Data->Trophies.FindByPredicate([&T](const FDinoTrophy& O) { return O.Species == T.Species; });
	const bool bNew = !Old || T.Score > Old->Score;
	if (!Old) Data->Trophies.Add(T); else if (bNew) *Old = T;
	Save();
	return bNew;
}

// ---- drawing ---------------------------------------------------------------------------------------------------------
UTextureRenderTarget2D* UDinoJournal::Render(int32 Spread, float Fill, int32 Slot)
{
	if (!FApp::CanEverRender() || !FSlateApplication::IsInitialized()) return nullptr;
	const FVector2D Size(2 * PageW, PageH);
	if (!RT[Slot])
	{
		RT[Slot] = NewObject<UTextureRenderTarget2D>(this);
		RT[Slot]->Filter = TF_Bilinear; RT[Slot]->ClearColor = FLinearColor::Black; RT[Slot]->SRGB = true; RT[Slot]->TargetGamma = 1;
		RT[Slot]->InitCustomFormat(int32(Size.X), int32(Size.Y), PF_B8G8R8A8, false);
		RT[Slot]->UpdateResourceImmediate(true);
		Widget[Slot] = SNew(SDinoSpread, this, Slot);
	}
	if (!Renderer) Renderer = FModuleManager::Get().LoadModuleChecked<ISlateRHIRendererModule>("SlateRHIRenderer").CreateSlate3DRenderer(false);
	const FDinoTrophy* T = Spread > 0 ? Find(EDinoSpecies(Spread - 1)) : nullptr;
	const FString Key = FString::Printf(TEXT("%d %.2f %d %d %.1f"), Spread, Fill, Num(), int32(FDinoText::IsEnglish()), T ? T->Score : -1.f);
	// Some UI textures arrive after the Slate draw that requested them, particularly
	// at the first open in editor -game. Refresh the static spread during its opening.
	static constexpr uint64 After[] = {1, 4, 12, 30, 65};
	if (Painted[Slot] != Key)
	{
		Painted[Slot] = Key;
		LastSpreadFrame[Slot] = GFrameCounter;
		Pass[Slot] = 0;
	}
	else
	{
		if (Pass[Slot] >= UE_ARRAY_COUNT(After) || GFrameCounter - LastSpreadFrame[Slot] < After[Pass[Slot]]) return RT[Slot];
		++Pass[Slot];
	}
	Widget[Slot]->Spread = Spread; Widget[Slot]->Fill = Fill;

	FSlateRenderer* Main = FSlateApplication::Get().GetRenderer();
	FScopeLock Lock(Main->GetResourceCriticalSection());
	TSharedRef<SVirtualWindow> Window = SNew(SVirtualWindow).Size(Size);
	Window->SetContent(Widget[Slot].ToSharedRef());
	Window->Resize(Size);
	const FGeometry Geo = FGeometry::MakeRoot(Size, FSlateLayoutTransform(1.f));
	Window->SlatePrepass(1.f);
	FHittestGrid Grid; Grid.SetHittestArea(FVector2D::ZeroVector, Size); Grid.Clear();
	FPaintArgs Args(nullptr, Grid, FVector2D::ZeroVector, FApp::GetCurrentTime(), 0.f);
	ISlate3DRenderer::FScopedAcquireDrawBuffer Buf(*Renderer, false);
	FSlateWindowElementList& List = Buf.GetDrawBuffer().AddWindowElementList(Window);
	Window->Paint(Args, Geo, Geo.GetLayoutBoundingRect(), List, 0, FWidgetStyle(), true);
	Renderer->DrawWindow_GameThread(Buf.GetDrawBuffer());
	Buf.GetDrawBuffer().ViewOffset = FVector2f::ZeroVector;
	FRenderThreadUpdateContext Ctx = { &Buf.GetDrawBuffer(), FApp::GetCurrentTime() - GStartTime, float(FApp::GetDeltaTime()), FPlatformTime::Seconds() - GStartTime, float(FApp::GetDeltaTime()), RT[Slot]->GameThread_GetRenderTargetResource(), Renderer.Get(), true };
	Main->AddWidgetRendererUpdate(Ctx, false);
	return RT[Slot];
}

void UDinoJournal::Plate(FDinoPen& P, EDinoSpecies S, float X, float Y, float W, float Ink, float Wash, float Pencil, int32 Slot)
{
	if (Plates.Num() == 0) Plates.SetNum(21);
	TObjectPtr<UMaterialInstanceDynamic>& M = Plates[int32(S) + Slot * 7];
	FDinoUIStyle& St = FDinoUIStyle::Get();
	if (!M)
	{
		UMaterialInterface* Base = Cast<UMaterialInterface>(St.Asset(TEXT("/Game/UI/M_UI_Plate.M_UI_Plate")));
		if (!Base) return;
		M = UMaterialInstanceDynamic::Create(Base, this);
		const FString N = FString(TEXT("/Game/UI/T_Plate_")) + FDinoText::SpeciesKey(S);
		auto Tex = [&St, &N](const TCHAR* Suf) { const FString F = N + Suf; return Cast<UTexture2D>(St.Asset(*(F + TEXT(".") + FPaths::GetBaseFilename(F)))); };
		UTexture2D* C = Tex(TEXT("_C")); UTexture2D* K = Tex(TEXT("_M"));
		if (C) { C->SetForceMipLevelsToBeResident(3600.f); M->SetTextureParameterValue(TEXT("Wash"), C); }
		if (K) { K->SetForceMipLevelsToBeResident(3600.f); M->SetTextureParameterValue(TEXT("Layers"), K); }
	}
	M->SetScalarParameterValue(TEXT("Ink"), Ink); M->SetScalarParameterValue(TEXT("WashT"), Wash); M->SetScalarParameterValue(TEXT("Pencil"), Pencil);
	P.Image(St.BrushOf(M, FVector2D(1536, 1024)), X, Y, W, W / 1.5f);
	P.Next();
}

FBox2D UDinoJournal::Cell(int32 i)
{
	// left page: two in the first row, one in the second; right page: two rows of two
	const float CW = 505.f, CH = 337.f; float X, Y;
	if (i < 3) { X = (i % 2 == 0) ? 110.f : 655.f; Y = i < 2 ? 560.f : 1040.f; }
	else { const int32 k = i - 3; X = 1400.f + (k % 2) * 545.f; Y = 300.f + (k / 2) * 560.f; }
	return FBox2D(FVector2D(X, Y), FVector2D(X + CW, Y + CH));
}

void UDinoJournal::PaintContents(FDinoPen& P)
{
	using namespace DinoInk; FDinoUIStyle& St = FDinoUIStyle::Get(); const int32 N = Num();
	P.Text(640, 190, FDinoText::Get(TEXT("j.title")), EDinoFont::Hand, 104, Ink, EDinoAlign::Centre);
	P.Image(St.Brush(TEXT("T_Mark_Line2")), 330, 340, 620, 40, Sepia);
	P.Text(640, 396, FDinoText::Get(TEXT("j.seven")), EDinoFont::Print, 38, Sepia, EDinoAlign::Centre);
	for (int32 i = 0; i < 7; ++i)
	{
		const EDinoSpecies S = EDinoSpecies(i); const FBox2D B = Cell(i); const bool bHas = Find(S) != nullptr;
		Plate(P, S, B.Min.X, B.Min.Y, B.Max.X - B.Min.X, bHas ? 1.f : 0.f, bHas ? 1.f : 0.f, bHas ? 0.f : 1.f, 2);
		P.Text(B.GetCenter().X, B.Max.Y + 10, FDinoText::Species(S), EDinoFont::Hand, 50, bHas ? Ink : Pencil, EDinoAlign::Centre);
	}
	const float CX = 907.f, CY = 1130.f;
	if (N > 0) P.Text(CX, CY, FString::FromInt(N) + TEXT(" / 7"), EDinoFont::Hand, 96, Rust, EDinoAlign::Centre);
	P.Block(CX - 220, CY + (N > 0 ? 130 : 40), 440, FDinoText::Get(N == 0 ? TEXT("j.none") : N == 7 ? TEXT("j.all") : TEXT("j.taken")), EDinoFont::Hand, 50, N == 0 ? Pencil : Ink, 1.15f, EDinoAlign::Centre);
}

void UDinoJournal::PaintSpecies(FDinoPen& P, EDinoSpecies S, float Fill, int32 Slot)
{
	using namespace DinoInk; FDinoUIStyle& St = FDinoUIStyle::Get(); const FDinoTrophy* T = Find(S);
	const FString K = FString(TEXT("sp.")) + FDinoText::SpeciesKey(S);
	const float t = T ? (Fill < 0 ? 1000.f : Fill) : 0.f;
	auto Ease = [](float A, float B, float X) { return FMath::SmoothStep(A, B, X); };
	auto Run = [](float A, float Len, float X) { return FMath::Clamp((X - A) / Len, 0.f, 1.f); };

	// left page: name, plate, what is known
	P.Text(110, 120, FDinoText::Get(K), EDinoFont::Hand, 104, T ? Ink : Pencil);
	P.Text(116, 252, FDinoText::Get(K + TEXT(".lat")), EDinoFont::Print, 36, T ? Sepia : Pencil);
	Plate(P, S, 80, 330, 1120, T ? Run(0.4f, 3.0f, t) : 0.f, T ? Run(2.4f, 4.2f, t) : 0.f, T ? 1.f - 0.8f * Ease(3.f, 6.f, t) : 1.f, Slot);
	const float Y = 1130.f;
	const float h = P.Block(116, Y, 1040, FDinoText::Get(K + TEXT(".where")), EDinoFont::Hand, 50, Pencil, 1.2f);
	P.Block(116, Y + h + 22, 1040, FDinoText::Get(K + TEXT(".note")), EDinoFont::Hand, 50, Pencil, 1.2f);

	// right page: ruled fields
	const float X0 = 1400.f, X1 = 2440.f, VX = 1700.f, Row = 108.f; float y = 150.f;
	TArray<TPair<const TCHAR*, FString>> F;
	auto Add = [&F, T](const TCHAR* L, TFunctionRef<FString()> V) { F.Emplace(L, T ? V() : FString()); };
	Add(TEXT("j.who"), [&] { return FDinoText::Animal(*T); });
	Add(TEXT("j.weight"), [&] { return FDinoText::Weight(T->MassKg); });
	Add(TEXT("j.length"), [&] { return FDinoText::Fmt(TEXT("u.m"), { FDinoText::Number(T->LengthM, 1) }); });
	Add(TEXT("j.dist"), [&] { return FDinoText::Fmt(TEXT("u.m"), { FDinoText::Number(T->DistanceM) }); });
	Add(TEXT("j.shots"), [&] { return FString::FromInt(T->Shots); });
	Add(TEXT("j.place"), [&] { return T->Place; });
	Add(TEXT("j.time"), [&] { return FDinoText::Clock(T->Hour) + TEXT(", ") + FDinoText::Season(T->Season); });
	float When = 5.0f;
	for (const auto& L : F)
	{
		P.Text(X0, y + 50, FDinoText::Get(L.Key), EDinoFont::Print, 34, Sepia);
		float Px = 62.f; const float Mw = float(St.Measure(L.Value, EDinoFont::Hand, Px).X); if (Mw > X1 - VX) Px *= (X1 - VX) / Mw;
		const float Len = 0.25f + 0.035f * L.Value.Len();
		P.Text(VX, y + 92 - Px, L.Value, EDinoFont::Hand, Px, Ink, EDinoAlign::Left, Run(When, Len, t)); When += Len + 0.12f;
		P.Fill(X0, y + 98, X1 - X0, 1.6f, FLinearColor(Sepia.R, Sepia.G, Sepia.B, 0.42f));
		y += Row;
	}
	// score with a pen ring, reason, footprint
	y = 1010.f;
	P.Text(X0, y, FDinoText::Get(TEXT("j.score")), EDinoFont::Print, 34, Sepia);
	const float A = Run(When, 0.6f, t);
	if (A > 0.f)
	{
		P.Text(X0 + 118, y + 92, FString::FromInt(FMath::RoundToInt(T->Score)), EDinoFont::Hand, 128, Rust, EDinoAlign::Centre, A);
		P.PushClip(X0 - 20, y + 60, 280.f * Run(When + 0.6f, 0.5f, t), 260); P.Image(St.Brush(TEXT("T_Mark_Ring")), X0 - 6, y + 62, 248, 236, Rust.CopyWithNewOpacity(0.9f)); P.PopClip();
		P.Block(X0, y + 326, 600, FDinoText::Upper(FDinoText::Grade(T->Score)) + TEXT(". ") + FDinoText::Reason(*T) + TEXT("."), EDinoFont::Hand, 48, Ink, 1.16f, EDinoAlign::Left, Run(When + 1.1f, 1.3f, t));
	}
	P.Text(2270, y, FDinoText::Get(TEXT("j.track")), EDinoFont::Print, 34, Sepia, EDinoAlign::Centre);
	const FSlateBrush* Ft = St.Brush(*(FString(TEXT("T_Foot_")) + FDinoText::SpeciesKey(S)));
	if (Ft) { const float Fh = 370.f, Fw = Fh * Ft->ImageSize.X / FMath::Max(1.f, Ft->ImageSize.Y); P.Image(Ft, 2270 - Fw * 0.5f, y + 66, Fw, Fh, FLinearColor(1, 1, 1, T ? 0.35f + 0.65f * Run(4.f, 2.f, t) : 0.35f)); }
}

void UDinoJournal::Paint(FDinoPen& P, int32 Spread, float Fill, int32 Slot)
{
	FDinoUIStyle& St = FDinoUIStyle::Get();
	for (int32 i = 0; i < 2; ++i)
	{
		const FSlateBrush* B = St.Brush(i ? TEXT("T_Page_R") : TEXT("T_Page_L"));
		if (B) P.Image(B, i * PageW, 0, PageW, PageH); else P.Fill(i * PageW, 0, PageW, PageH, FLinearColor(0.68f, 0.56f, 0.38f));
	}
	P.Next();
	if (Spread <= 0) PaintContents(P); else PaintSpecies(P, EDinoSpecies(FMath::Clamp(Spread - 1, 0, 6)), Fill, Slot);
	P.Next();
	const TCHAR* No[] = { TEXT("1"), TEXT("2") };
	for (int32 i = 0; i < 2; ++i) P.Text(i ? 2470.f : 90.f, 1530, FString::FromInt(Spread * 2 + i + 1), EDinoFont::Print, 28, DinoInk::Sepia.CopyWithNewOpacity(0.7f), i ? EDinoAlign::Right : EDinoAlign::Left);
	(void)No;
}
