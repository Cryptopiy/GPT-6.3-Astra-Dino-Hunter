#include "DinoPlay.h"
#include "DinoAnimal.h"
#include "DinoCamera.h"
#include "DinoDirector.h"
#include "DinoGameUtil.h"
#include "DinoHunterCharacter.h"
#include "DinoPopulation.h"
#include "DinoRifle.h"
#include "DinoSettings.h"
#include "DinoUI.h"
#include "DinoWorldFx.h"
#include "DinoWorldMap.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMemory.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"
#include "Widgets/SViewport.h"

bool UDinoPlay::ShouldCreateSubsystem(UObject* Outer) const
{
	FString F;
	return FParse::Value(FCommandLine::Get(), TEXT("-Play="), F, false) && Super::ShouldCreateSubsystem(Outer);
}

TStatId UDinoPlay::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDinoPlay, STATGROUP_Tickables); }

void UDinoPlay::OnWorldBeginPlay(UWorld& W)
{
	Super::OnWorldBeginPlay(W);
	FString File, Text;
	FParse::Value(FCommandLine::Get(), TEXT("-Play="), File, false);
	if (FPaths::IsRelative(File)) File = DinoGame::Root() / File;
	if (!FFileHelper::LoadFileToString(Text, *File)) { UE_LOG(LogDino, Error, TEXT("-Play: no file %s"), *File); return; }
	Out = FPaths::GetPath(File) / FPaths::GetBaseFilename(File);
	FParse::Value(FCommandLine::Get(), TEXT("-PlayOut="), Out, false);
	if (FPaths::IsRelative(Out)) Out = DinoGame::Root() / Out;
	FParse::Value(FCommandLine::Get(), TEXT("-PlayReport="), ReportEvery);
	TArray<FString> Lines;
	Text.ParseIntoArrayLines(Lines, false);
	for (int32 i = 0; i < Lines.Num(); ++i)
	{
		FString L = Lines[i];
		int32 Cut;
		if (L.FindChar(TEXT('#'), Cut)) L.LeftInline(Cut);
		FStep S;
		S.Line = i + 1;
		L.TrimStartAndEndInline();
		L.ParseIntoArrayWS(S.Words);
		if (S.Words.Num() < 2) continue;
		// "+0.5 key E" counts from the end of the line before, "3.0 key W down" from the start of the game (waits push the rest back).
		S.bAfter = S.Words[0].StartsWith(TEXT("+"));
		S.At = FCString::Atof(*S.Words[0]);
		S.Words.RemoveAt(0);
		Steps.Add(S);
	}
	UE_LOG(LogDino, Display, TEXT("play: %d lines from %s, pictures in %s"), Steps.Num(), *File, *Out);
}

FVector2D UDinoPlay::Screen(float X, float Y) const
{
	const TSharedPtr<SViewport> V = GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetGameViewportWidget() : nullptr;
	if (!V) return FVector2D(X, Y);
	const FGeometry& G = V->GetCachedGeometry();
	return FVector2D(G.LocalToAbsolute(FVector2f(X / 1280.f, Y / 720.f) * FVector2f(G.GetLocalSize())));
}

void UDinoPlay::Key(const FKey& K, bool bDown)
{
	FSlateApplication& A = FSlateApplication::Get();
	const bool bHeld = Held.Contains(K);
	if (bDown) Held.AddUnique(K); else Held.Remove(K);
	const FModifierKeysState M(Held.Contains(EKeys::LeftShift), Held.Contains(EKeys::RightShift), Held.Contains(EKeys::LeftControl), Held.Contains(EKeys::RightControl), Held.Contains(EKeys::LeftAlt), Held.Contains(EKeys::RightAlt), false, false, false);
	const FKeyEvent E(K, M, A.GetUserIndexForKeyboard(), bHeld && bDown, 0, 0);
	if (bDown) A.ProcessKeyDownEvent(E); else A.ProcessKeyUpEvent(E);
}

void UDinoPlay::Button(const FKey& K, bool bDown, const FVector2D& At)
{
	FSlateApplication& A = FSlateApplication::Get();
	if (bDown) Buttons.Add(K); else Buttons.Remove(K);
	const FPointerEvent E(A.GetUserIndexForMouse(), FSlateApplication::CursorPointerIndex, At, At, Buttons, K, 0.f, FModifierKeysState());
	if (bDown)
	{
		TSharedPtr<FGenericWindow> W;
		if (const TSharedPtr<SWindow> S = GEngine->GameViewport ? GEngine->GameViewport->GetWindow() : nullptr) W = S->GetNativeWindow();
		A.ProcessMouseButtonDownEvent(W, E);
	}
	else A.ProcessMouseButtonUpEvent(E);
}

void UDinoPlay::MoveTo(const FVector2D& At)
{
	FSlateApplication& A = FSlateApplication::Get();
	A.ProcessMouseMoveEvent(FPointerEvent(A.GetUserIndexForMouse(), FSlateApplication::CursorPointerIndex, At, Cursor, Buttons, EKeys::Invalid, 0.f, FModifierKeysState()));
	Cursor = At;
}

void UDinoPlay::Turn(const FVector2D& Pixels)
{
	Rest += Pixels;
	const int32 X = FMath::TruncToInt32(Rest.X), Y = FMath::TruncToInt32(Rest.Y);
	Rest -= FVector2D(X, Y);
	if (X || Y) FSlateApplication::Get().OnRawMouseMove(X, Y);
}

bool UDinoPlay::FindTarget(const TArray<FString>& W, FVector& To) const
{
	UDinoDirector* D = UDinoDirector::Get(this);
	ADinoHunterCharacter* H = D ? D->Hunter() : nullptr;
	if (!H || !W.Num()) return false;
	const FString& What = W[0];
	if (What == TEXT("nearest") || What == TEXT("dead"))
	{
		EDinoSpecies S = EDinoSpecies::None;
		if (W.Num() > 1 && !W[1].IsNumeric()) Dino::Parse(W[1], S);
		const ADinoAnimal* Best = nullptr;
		TArray<ADinoAnimal*> L;
		DinoGame::Animals(GetWorld(), L);
		for (const ADinoAnimal* A : L)
		{
			if (A->IsDead() != (What == TEXT("dead")) || (S != EDinoSpecies::None && A->Species != S)) continue;
			if (What == TEXT("dead")) if (const FDinoKill* K = H->FindKill(A); !K || K->bInspected) continue;
			if (!Best || FVector::DistSquared(DinoGame::Feet(A), H->Feet()) < FVector::DistSquared(DinoGame::Feet(Best), H->Feet())) Best = A;
		}
		if (Best) To = Best->IsDead() ? DinoGame::Center(Best) : DinoGame::Chest(Best);
		return Best != nullptr;
	}
	if (What == TEXT("use")) { To = H->UseNow().Pos; return H->UseNow().Kind != FDinoUse::None; }
	FVector Fire, Book;
	if (What == TEXT("fire") || What == TEXT("book"))
	{
		if (!D->CampSpots(FDinoWorldMap::Get().PlaceCenter(EDinoPlace::Camp), Fire, Book)) return false;
		To = What == TEXT("fire") ? Fire : Book;
		return true;
	}
	if (What == TEXT("track") || What == TEXT("blood"))
	{
		const UDinoWorldFx* Fx = GetWorld()->GetSubsystem<UDinoWorldFx>();
		double Best = 1e18;
		if (Fx && What == TEXT("track")) for (const FDinoTrack& T : Fx->Tracks()) if (const double Q = FVector::DistSquared(T.Pos, H->Feet()); T.Species != EDinoSpecies::None && Q < Best) { Best = Q; To = T.Pos; }
		if (Fx && What == TEXT("blood")) for (const FDinoBloodDrop& B : Fx->Blood()) if (const double Q = FVector::DistSquared(B.Pos, H->Feet()); Q < Best) { Best = Q; To = B.Pos; }
		return Best < 1e17;
	}
	EDinoPlace P;
	if (Dino::Parse(What, P)) { To = FDinoWorldMap::Get().PlaceCenter(P); To.Z = H->Eye().Z; return true; }
	if (What == TEXT("yaw") && W.Num() > 1) { To = H->Eye() + FRotator(0.f, FCString::Atof(*W[1]), 0.f).Vector() * 1e4; return true; }
	return false;
}

void UDinoPlay::StopWalk()
{
	if (!bGo) return;
	bGo = false;
	Key(EKeys::W, false);
	if (Side.IsValid()) Key(Side, false);
	Side = FKey();
	SideLeft = Slow = 0.f;
}

void UDinoPlay::Sidestep(float Dt)
{
	const ADinoHunterCharacter* H = UDinoDirector::Get(this)->Hunter();
	if (Side.IsValid())
	{
		if ((SideLeft -= Dt) > 0.f) return;
		Key(Side, false);
		Side = FKey();
		Slow = 0.f;
		return;
	}
	Slow = H && H->BodyState() == EDinoBody::Free && H->SpeedMS() < 0.35f ? Slow + Dt : 0.f;
	if (Slow < 0.5f) return;
	// The same side a few times, then the other: around a trunk, along a rock.
	Side = (++Steps2 / 3) % 2 ? EKeys::A : EKeys::D;
	SideLeft = 0.7f + 0.35f * (Steps2 % 3);
	Key(Side, true);
}

/** A hand on the mouse: speeds up, slows down before the goal, never jumps. */
void UDinoPlay::TickAim(float Dt)
{
	if (AimLeft <= 0.f) return;
	AimLeft -= Dt;
	if (bGo) Sidestep(Dt);
	if (AimLeft <= 0.f) StopWalk();
	FVector To;
	UDinoDirector* D = UDinoDirector::Get(this);
	ADinoHunterCharacter* H = D ? D->Hunter() : nullptr;
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!H || !PC || !PC->PlayerCameraManager || D->Panel() != EDinoPanel::None || Dt <= 0.f || !FindTarget(AimWords, To)) { AimSpeed = FVector2D::ZeroVector; return; }
	const FRotator Now = PC->PlayerCameraManager->GetCameraRotation(), Want = (To - PC->PlayerCameraManager->GetCameraLocation()).Rotation();
	const FVector2D Off(FRotator::NormalizeAxis(Want.Yaw - Now.Yaw), FMath::Clamp(FRotator::NormalizeAxis(Want.Pitch - Now.Pitch), -60., 60.));
	const FVector2D Goal = (Off * 4.5).GetClampedToMaxSize(150.);
	AimSpeed += (Goal - AimSpeed) * (1.f - FMath::Exp(-Dt * 9.f));
	const UDinoGameSettings* S = UDinoGameSettings::Get();
	const float Mag = FMath::Clamp(FMath::Tan(FMath::DegreesToRadians(FMath::Lerp(H->Rifle->View().FovDeg, 11.f, H->BinocularsAlpha()) * .5f)) / FMath::Tan(FMath::DegreesToRadians(37.5f)), .05f, 1.f);
	const FVector2D Px = AimSpeed * Dt / (0.075 * FMath::Max(.05f, S->MouseSensitivity) * Mag);
	Turn(FVector2D(Px.X, S->bInvertMouse ? Px.Y : -Px.Y));
}

/** Lines "wait ..." hold the script until something is true or their time is over. */
bool UDinoPlay::Waited(const FStep& S)
{
	UDinoDirector* D = UDinoDirector::Get(this);
	ADinoHunterCharacter* H = D ? D->Hunter() : nullptr;
	const FString What = S.Words.IsValidIndex(1) ? S.Words[1] : FString();
	const FString Arg = S.Words.IsValidIndex(2) ? S.Words[2] : FString();
	if (!H) return false;
	if (What == TEXT("play")) return D->Flow() == EDinoFlow::Play && D->Panel() == EDinoPanel::None && D->Black() < .05f;
	if (What == TEXT("menu")) return D->Flow() == EDinoFlow::Menu && D->Panel() == EDinoPanel::Main && D->Black() < .05f;
	if (What == TEXT("free")) return H->BodyState() == EDinoBody::Free && D->Black() < .05f && !D->IsTrophyView() && !D->IsBulletView() && D->Panel() == EDinoPanel::None;
	if (What == TEXT("ready")) return !H->Rifle->IsBusy();
	if (What == TEXT("use")) return H->UseNow().Kind != FDinoUse::None;
	if (What == TEXT("dying")) return H->BodyState() == EDinoBody::Dying || H->BodyState() == EDinoBody::Dead;
	if (What == TEXT("dead")) { FVector P; return FindTarget({ TEXT("dead") }, P); }
	if (What == TEXT("near")) { const ADinoAnimal* A = DinoGame::Nearest(GetWorld(), H->Feet()); return A && FVector::Dist2D(DinoGame::Feet(A), H->Feet()) < FCString::Atof(*Arg) * 100.; }
	if (What == TEXT("close")) { FVector P; return S.Words.IsValidIndex(3) && FindTarget({ Arg }, P) && FVector::Dist2D(P, H->Feet()) < FCString::Atof(*S.Words[3]) * 100.; }
	if (What == TEXT("sight"))
	{
		// "wait sight 90 [Species]": an animal stands free before the rifle, no bush or trunk in between.
		FVector P;
		TArray<FString> W = { TEXT("nearest") };
		if (S.Words.IsValidIndex(3) && !S.Words[3].IsNumeric()) W.Add(S.Words[3]);
		return FindTarget(W, P) && FVector::Dist2D(P, H->Feet()) < FCString::Atof(*Arg) * 100. && FDinoWorldMap::Get().SightBlock(H->Eye(), P) < .22f;
	}
	UE_LOG(LogDino, Error, TEXT("play: line %d, unknown wait %s"), S.Line, *What);
	return true;
}

/** "hunt [Species] 300": walks up to an animal, waits for a clear view, aims, holds the breath, shoots until one lies there. A test hand, it knows where they are. */
bool UDinoPlay::Hunt(const TArray<FString>& Prey, float Dt)
{
	UDinoDirector* D = UDinoDirector::Get(this);
	ADinoHunterCharacter* H = D->Hunter();
	FVector P;
	if (FindTarget({ TEXT("dead") }, P)) { EndHunt(); return true; }
	if (D->Panel() != EDinoPanel::None || H->BodyState() != EDinoBody::Free || D->IsBulletView()) return false;
	TArray<FString> W = { TEXT("nearest") };
	if (Prey.Num() > 1 && !Prey[1].IsNumeric()) W.Add(Prey[1]);
	if (!FindTarget(W, P)) return false;
	const double M = FVector::Dist2D(P, H->Feet()) * 0.01;
	const bool bClear = M < 115.0 && FDinoWorldMap::Get().SightBlock(H->Eye(), P) < (HuntPhase ? .4f : .25f) && !H->IsSwimming();
	HuntT += Dt;
	AimWords = W;
	AimLeft = 1.f;
	if (HuntPhase == 0)
	{
		if (!bClear || HuntT < .5f) { if (!bGo) { bGo = true; Key(EKeys::W, true); } return false; }
		StopWalk();
		Button(EKeys::RightMouseButton, true, Middle());
		HuntPhase = 1;
		HuntT = HuntLost = 0.f;
	}
	else if (HuntPhase == 1)
	{
		HuntLost = bClear ? 0.f : HuntLost + Dt;
		if (HuntT > .9f && !Held.Contains(EKeys::LeftShift)) Key(EKeys::LeftShift, true);
		const APlayerCameraManager* C = GetWorld()->GetFirstPlayerController()->PlayerCameraManager;
		const float Off = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp((float)FVector::DotProduct((P - C->GetCameraLocation()).GetSafeNormal(), C->GetCameraRotation().Vector()), -1.f, 1.f)));
		if (HuntT > 1.5f && bClear && !H->Rifle->IsBusy() && H->Rifle->View().ScopeAlpha > .9f && Off < FMath::RadiansToDegrees(FMath::Atan(.22 / FMath::Max(1., M))))
		{
			UE_LOG(LogDino, Display, TEXT("play %.2f: shot at %.0f m, %.2f degrees off"), Clock, M, Off);
			Button(EKeys::LeftMouseButton, true, Middle());
			Lift.Emplace(Clock + .09f, EKeys::LeftMouseButton);
			HuntT = .4f;
		}
		if (HuntT > 7.f || HuntLost > 1.5f || M > 125.0) { EndHunt(); HuntPhase = 2; }
	}
	else if (HuntPhase == 2)
	{
		if (HuntT > .6f && H->Rifle->RoundsInMagazine() < 3 && !H->Rifle->IsBusy()) { Key(EKeys::R, true); Key(EKeys::R, false); HuntT = -4.f; }
		if (HuntT > 1.2f) { HuntPhase = 0; HuntT = 0.f; }
	}
	return false;
}

void UDinoPlay::EndHunt()
{
	StopWalk();
	if (Held.Contains(EKeys::LeftShift)) Key(EKeys::LeftShift, false);
	if (Buttons.Contains(EKeys::RightMouseButton)) Button(EKeys::RightMouseButton, false, Middle());
	AimLeft = HuntT = 0.f;
	HuntPhase = 0;
}

void UDinoPlay::Do(const FStep& S)
{
	const TArray<FString>& W = S.Words;
	UE_LOG(LogDino, Display, TEXT("play %.2f: %s"), Clock, *FString::Join(W, TEXT(" ")));
	auto Num = [&W](int32 i, float Or = 0.f) { return W.IsValidIndex(i) ? FCString::Atof(*W[i]) : Or; };
	auto Word = [&W](int32 i) { return W.IsValidIndex(i) ? W[i] : FString(); };
	const FString& C = W[0];
	if (C == TEXT("key"))
	{
		const FKey K(*Word(1));
		if (!K.IsValid()) { UE_LOG(LogDino, Error, TEXT("play: line %d, unknown key %s"), S.Line, *Word(1)); return; }
		if (Word(2) == TEXT("up")) { Key(K, false); return; }
		Key(K, true);
		if (Word(2) != TEXT("down")) Lift.Emplace(Clock + Num(2, .09f), K);
	}
	else if (C == TEXT("mouse"))
	{
		const FKey K = Word(1) == TEXT("Right") ? EKeys::RightMouseButton : Word(1) == TEXT("Middle") ? EKeys::MiddleMouseButton : EKeys::LeftMouseButton;
		if (Word(2) == TEXT("up")) { Button(K, false, Middle()); return; }
		Button(K, true, Middle());
		if (Word(2) != TEXT("down")) Lift.Emplace(Clock + .09f, K);
	}
	else if (C == TEXT("click"))
	{
		Cursor = Screen(Num(1), Num(2));
		MoveTo(Cursor);
		Button(EKeys::LeftMouseButton, true, Cursor);
		Lift.Emplace(Clock + .07f, EKeys::LeftMouseButton);
	}
	else if (C == TEXT("choose"))
	{
		// A click on the line of a menu that begins with these words.
		TArray<FString> R(W);
		R.RemoveAt(0);
		const TSharedPtr<SViewport> V = GEngine->GameViewport ? GEngine->GameViewport->GetGameViewportWidget() : nullptr;
		FVector2D At;
		if (!V || !DinoUI::FindItem(V.ToSharedRef(), FString::Join(R, TEXT(" ")), At)) { UE_LOG(LogDino, Error, TEXT("play: line %d, no menu line '%s'"), S.Line, *FString::Join(R, TEXT(" "))); return; }
		Cursor = At;
		MoveTo(At);
		Button(EKeys::LeftMouseButton, true, At);
		Lift.Emplace(Clock + .07f, EKeys::LeftMouseButton);
	}
	else if (C == TEXT("move")) MoveTo(Screen(Num(1), Num(2)));
	else if (C == TEXT("drag"))
	{
		MoveTo(Screen(Num(1), Num(2)));
		Button(EKeys::LeftMouseButton, true, Cursor);
		DragTo = Screen(Num(3), Num(4));
		DragLeft = Num(5, .5f);
	}
	else if (C == TEXT("wheel"))
	{
		FSlateApplication& A = FSlateApplication::Get();
		for (int32 i = 0; i < FMath::Abs(FMath::RoundToInt32(Num(1))); ++i)
			A.ProcessMouseWheelOrGestureEvent(FPointerEvent(A.GetUserIndexForMouse(), FSlateApplication::CursorPointerIndex, Middle(), Middle(), Buttons, EKeys::Invalid, Num(1) > 0.f ? 1.f : -1.f, FModifierKeysState()), nullptr);
	}
	else if (C == TEXT("look")) { FGlide G; G.Left = FVector2D(Num(1), Num(2)); G.Time = FMath::Max(.02f, Num(3, .3f)); Glides.Add(G); }
	else if (C == TEXT("aim") || C == TEXT("go"))
	{
		// "go" walks as well: W, and a step to the side when something solid is in the way.
		if (bGo) StopWalk();
		bGo = C == TEXT("go");
		if (bGo) Key(EKeys::W, true);
		AimWords = W;
		AimWords.RemoveAt(0);
		AimLeft = W.Last().IsNumeric() && !(Word(1) == TEXT("yaw") && W.Num() < 4) ? FCString::Atof(*W.Last()) : 1.5f;
		if (Word(1) == TEXT("off")) AimLeft = 0.f;
		if (AimLeft <= 0.f) StopWalk();
		FVector P;
		if (AimLeft > 0.f && !FindTarget(AimWords, P)) UE_LOG(LogDino, Display, TEXT("play: nothing to aim at (%s)"), *Word(1));
	}
	else if (C == TEXT("release"))
	{
		// Hands off everything.
		for (const FKey& K : TArray<FKey>(Held)) Key(K, false);
		for (const FKey& K : Buttons.Array()) Button(K, false, Middle());
		Lift.Empty(); Glides.Empty(); AimLeft = 0.f;
	}
	else if (C == TEXT("snap"))
	{
		const FString F = Out / Word(1) + TEXT(".png");
		IFileManager::Get().MakeDirectory(*FPaths::GetPath(F), true);
		IFileManager::Get().Delete(*F, false, true, true);
		FScreenshotRequest::RequestScreenshot(F, true, false);
	}
	else if (C == TEXT("console")) { TArray<FString> R(W); R.RemoveAt(0); GEngine->Exec(GetWorld(), *FString::Join(R, TEXT(" "))); }
	else if (C == TEXT("active")) FSlateApplication::Get().ProcessApplicationActivationEvent(Num(1) > 0.f);
	else if (C == TEXT("clear")) { if (UDinoDirector::Get(this)->Panel() != EDinoPanel::None && UDinoDirector::Get(this)->Flow() == EDinoFlow::Play) { Key(EKeys::Escape, true); Lift.Emplace(Clock + .09f, EKeys::Escape); } }
	else if (C == TEXT("stats")) UDinoDirector::Get(this)->FrameReport(Word(1));
	else if (C == TEXT("place"))
	{
		// Only for measuring: the hunter stands at the viewpoint of this place at once.
		if (const FDinoWorldMap::FViewpoint* V = FDinoWorldMap::Get().FindView(FName(Word(1)))) UDinoDirector::Get(this)->Hunter()->Place(V->Pos, V->Rot.Yaw);
		else UE_LOG(LogDino, Error, TEXT("play: line %d, no place %s"), S.Line, *Word(1));
	}
	else if (C == TEXT("stats")) UDinoDirector::Get(this)->FrameReport(Word(1));
	else if (C == TEXT("place"))
	{
		// Only for measuring: the hunter stands at the viewpoint of this place at once.
		if (const FDinoWorldMap::FViewpoint* V = FDinoWorldMap::Get().FindView(FName(Word(1)))) UDinoDirector::Get(this)->Hunter()->Place(V->Pos, V->Rot.Yaw);
		else UE_LOG(LogDino, Error, TEXT("play: line %d, no place %s"), S.Line, *Word(1));
	}
	else if (C == TEXT("say")) {}
	else if (C == TEXT("quit")) FPlatformMisc::RequestExitWithStatus(false, 0);
	else UE_LOG(LogDino, Error, TEXT("play: line %d, unknown command %s"), S.Line, *C);
}

/** One line a second: what a tester would write down. */
void UDinoPlay::Report(ADinoHunterCharacter* H)
{
	const UDinoDirector* D = UDinoDirector::Get(this);
	static const TCHAR* Flow[] = { TEXT("loading"), TEXT("menu"), TEXT("play"), TEXT("scene") };
	const FVector F = H->Feet();
	const ADinoAnimal* A = DinoGame::Nearest(GetWorld(), F);
	const FDinoWorldMap& M = FDinoWorldMap::Get();
	UE_LOG(LogDino, Display, TEXT("play state t=%.1f flow=%d panel=%d body=%d pos=%.1f,%.1f,%.1f over=%.2f depth=%.2f speed=%.2f push=%d life=%.2f tired=%.2f rounds=%d/%d rifle=%d use=%d near=%s,%.0f block=%s mem=%.2f"),
		Clock, (int32)D->Flow(), (int32)D->Panel(), (int32)H->BodyState(), F.X * .01, F.Y * .01, F.Z * .01, M.IsLoaded() ? (F.Z - M.Height(F.X, F.Y)) * .01 : 0., H->WaterDepthCm() * .01f, H->SpeedMS(),
		Held.Contains(EKeys::W) || Held.Contains(EKeys::S) || Held.Contains(EKeys::A) || Held.Contains(EKeys::D), H->Health(), H->Exertion(), H->Rifle->RoundsInMagazine() + H->Rifle->ChamberLoaded(), H->Rifle->RoundsCarried(),
		(int32)H->Rifle->RifleState(), (int32)H->UseNow().Kind, A ? Dino::ToString(A->Species) : TEXT("none"), A ? FVector::Dist2D(DinoGame::Feet(A), F) * .01 : 0., H->Pushed() ? *FString::Printf(TEXT("%s.%s"), *GetNameSafe(H->Pushed()->GetOwner()), *H->Pushed()->GetName()) : TEXT("-"), FPlatformMemory::GetStats().UsedPhysical / 1073741824.);
}

void UDinoPlay::Tick(float Dt)
{
	Super::Tick(Dt);
	const UDinoDirector* D = UDinoDirector::Get(this);
	if (!D || !D->Hunter() || !FSlateApplication::IsInitialized()) return;
	if (Clock <= 0.f && D->SceneTime() < 0.f) return;         // still loading
	Dt = FMath::Min((float)FApp::GetDeltaTime(), .25f);
	Clock += Dt;
	for (int32 i = Lift.Num() - 1; i >= 0; --i)
	{
		if (Lift[i].Key > Clock) continue;
		const FKey K = Lift[i].Value;
		Lift.RemoveAt(i);
		if (K.IsMouseButton()) Button(K, false, Cursor.IsZero() ? Middle() : Cursor); else Key(K, false);
	}
	for (int32 i = Glides.Num() - 1; i >= 0; --i)
	{
		FGlide& G = Glides[i];
		const float U = FMath::Min(1.f, Dt / G.Time);
		const FVector2D Part = G.Left * U;
		G.Left -= Part;
		G.Time -= Dt;
		Turn(Part);
		if (U >= 1.f) Glides.RemoveAt(i);
	}
	if (DragLeft > 0.f)
	{
		MoveTo(FMath::Lerp(Cursor, DragTo, FMath::Min(1.f, Dt / DragLeft)));
		DragLeft -= Dt;
		if (DragLeft <= 0.f) Button(EKeys::LeftMouseButton, false, DragTo);
	}
	TickAim(Dt);
	if (ReportEvery > 0.f && (ReportIn -= Dt) <= 0.f) { ReportIn += ReportEvery; Report(D->Hunter()); }
	while (Steps.IsValidIndex(Next))
	{
		const FStep S = Steps[Next];
		if (Clock < (S.bAfter ? LastDone + S.At : S.At + Shift)) break;
		const bool bHunt = S.Words[0] == TEXT("hunt");
		if (bHunt || S.Words[0] == TEXT("wait"))
		{
			if (WaitLeft < 0.f)
			{
				WaitLeft = S.Words.Last().IsNumeric() ? FCString::Atof(*S.Words.Last()) : 20.f;
				LastDone = Clock;
				UE_LOG(LogDino, Display, TEXT("play %.2f: %s"), Clock, *FString::Join(S.Words, TEXT(" ")));
			}
			const bool bTrue = bHunt ? Hunt(S.Words, Dt) : Waited(S);
			WaitLeft -= Dt;
			if (!bTrue && WaitLeft > 0.f) break;
			WaitLeft = -1.f;
			if (bHunt) EndHunt();
			Shift += Clock - LastDone;
			UE_LOG(LogDino, Display, TEXT("play %.2f: %s after %.1f s"), Clock, bTrue ? TEXT("true") : TEXT("NOT TRUE"), Clock - LastDone);
		}
		else Do(S);
		LastDone = Clock;
		++Next;
	}
}
