#include "DinoPlayerController.h"
#include "DinoDirector.h"
#include "DinoGameUtil.h"
#include "DinoHunterCharacter.h"
#include "DinoRifle.h"
#include "DinoSettings.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "InputAction.h"
#include "InputActionValue.h"
#include "InputKeyEventArgs.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Widgets/SWidget.h"

ADinoPlayerController::ADinoPlayerController()
{
	bShowMouseCursor = false;
	bAutoManageActiveCameraTarget = false;
}

ADinoHunterCharacter* ADinoPlayerController::Hunter() const { return Cast<ADinoHunterCharacter>(GetPawn()); }

UInputAction* ADinoPlayerController::MakeAction(const TCHAR* Name, int32 Type)
{
	UInputAction* A = NewObject<UInputAction>(this, FName(Name));
	A->ValueType = (EInputActionValueType)Type;
	A->bTriggerWhenPaused = true;
	Actions.Add(FName(Name), A);
	return A;
}

void ADinoPlayerController::MakeInput()
{
	if (Context) return;
	Context = NewObject<UInputMappingContext>(this, TEXT("DinoKeys"));
	const int32 Bool = (int32)EInputActionValueType::Boolean, Axis1 = (int32)EInputActionValueType::Axis1D, Axis2 = (int32)EInputActionValueType::Axis2D;

	UInputAction* Move = MakeAction(TEXT("Move"), Axis2);
	auto MapMove = [&](FKey K, bool bSide, bool bNeg)
	{
		FEnhancedActionKeyMapping& M = Context->MapKey(Move, K);
		if (bNeg) M.Modifiers.Add(NewObject<UInputModifierNegate>(Context));
		if (bSide)
		{
			UInputModifierSwizzleAxis* S = NewObject<UInputModifierSwizzleAxis>(Context);
			S->Order = EInputAxisSwizzle::YXZ;
			M.Modifiers.Add(S);
		}
	};
	MapMove(EKeys::W, false, false);
	MapMove(EKeys::Up, false, false);
	MapMove(EKeys::S, false, true);
	MapMove(EKeys::Down, false, true);
	MapMove(EKeys::D, true, false);
	MapMove(EKeys::Right, true, false);
	MapMove(EKeys::A, true, true);
	MapMove(EKeys::Left, true, true);

	Context->MapKey(MakeAction(TEXT("Look"), Axis2), EKeys::Mouse2D);
	Context->MapKey(MakeAction(TEXT("Zoom"), Axis1), EKeys::MouseWheelAxis);
	const struct { const TCHAR* Key; TArray<FKey> Value; } Keys[] = {
		{ TEXT("Shift"), { EKeys::LeftShift, EKeys::RightShift } }, { TEXT("Crouch"), { EKeys::C, EKeys::LeftControl } }, { TEXT("Prone"), { EKeys::Z } },
		{ TEXT("Jump"), { EKeys::SpaceBar } }, { TEXT("Fire"), { EKeys::LeftMouseButton } }, { TEXT("Aim"), { EKeys::RightMouseButton } },
		{ TEXT("Reload"), { EKeys::R } }, { TEXT("Inspect"), { EKeys::V } }, { TEXT("Use"), { EKeys::E } }, { TEXT("Journal"), { EKeys::J } },
		{ TEXT("Torch"), { EKeys::F } }, { TEXT("Binoculars"), { EKeys::Tab, EKeys::B } }, { TEXT("Menu"), { EKeys::Escape, EKeys::P } }, { TEXT("Hints"), { EKeys::H } } };
	for (const auto& P : Keys)
	{
		UInputAction* A = MakeAction(P.Key, Bool);
		for (const FKey& K : P.Value) Context->MapKey(A, K);
	}
}

void ADinoPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	MakeInput();
	UEnhancedInputComponent* C = Cast<UEnhancedInputComponent>(InputComponent);
	if (!C) { UE_LOG(LogDino, Error, TEXT("Enhanced Input is not the input class: check Config/DefaultInput.ini")); return; }
	auto Hold = [&](const TCHAR* Name, void (ADinoHunterCharacter::*Fn)(bool))
	{
		C->BindActionValueLambda(Actions[Name], ETriggerEvent::Started, [this, Fn](const FInputActionValue&) { if (ADinoHunterCharacter* H = Hunter()) (H->*Fn)(true); });
		C->BindActionValueLambda(Actions[Name], ETriggerEvent::Completed, [this, Fn](const FInputActionValue&) { if (ADinoHunterCharacter* H = Hunter()) (H->*Fn)(false); });
		C->BindActionValueLambda(Actions[Name], ETriggerEvent::Canceled, [this, Fn](const FInputActionValue&) { if (ADinoHunterCharacter* H = Hunter()) (H->*Fn)(false); });
	};
	auto Tap = [&](const TCHAR* Name, void (ADinoHunterCharacter::*Fn)())
	{
		C->BindActionValueLambda(Actions[Name], ETriggerEvent::Started, [this, Fn](const FInputActionValue&) { if (ADinoHunterCharacter* H = Hunter()) (H->*Fn)(); });
	};
	C->BindActionValueLambda(Actions[TEXT("Move")], ETriggerEvent::Triggered, [this](const FInputActionValue& V) { if (ADinoHunterCharacter* H = Hunter()) H->InputMove(V.Get<FVector2D>()); });
	C->BindActionValueLambda(Actions[TEXT("Move")], ETriggerEvent::Completed, [this](const FInputActionValue&) { if (ADinoHunterCharacter* H = Hunter()) H->InputMove(FVector2D::ZeroVector); });
	C->BindActionValueLambda(Actions[TEXT("Look")], ETriggerEvent::Triggered, [this](const FInputActionValue& V)
	{
		ADinoHunterCharacter* H = Hunter();
		if (!H) return;
		const UDinoGameSettings* S = UDinoGameSettings::Get();
		const FVector2D D = V.Get<FVector2D>();
		// Slower hand behind the scope and the binoculars, in proportion to the magnification.
		const float Fov = H->Rifle->View().FovDeg;
		const float Mag = FMath::Clamp(FMath::Tan(FMath::DegreesToRadians(FMath::Lerp(Fov, 11.f, H->BinocularsAlpha()) * 0.5f)) / FMath::Tan(FMath::DegreesToRadians(37.5f)), 0.05f, 1.f);
		const float K = 0.075f * S->MouseSensitivity * Mag;
		H->InputLook((float)D.X * K, (float)D.Y * K * (S->bInvertMouse ? -1.f : 1.f));
	});
	C->BindActionValueLambda(Actions[TEXT("Zoom")], ETriggerEvent::Triggered, [this](const FInputActionValue& V)
	{
		if (ADinoHunterCharacter* H = Hunter()) H->InputZoom(V.Get<float>() > 0.f ? 1 : -1);
	});
	Hold(TEXT("Shift"), &ADinoHunterCharacter::InputShift);
	Hold(TEXT("Aim"), &ADinoHunterCharacter::InputAim);
	Hold(TEXT("Fire"), &ADinoHunterCharacter::InputFire);
	Hold(TEXT("Binoculars"), &ADinoHunterCharacter::InputBinoculars);
	Tap(TEXT("Crouch"), &ADinoHunterCharacter::InputCrouch);
	Tap(TEXT("Prone"), &ADinoHunterCharacter::InputProne);
	Tap(TEXT("Jump"), &ADinoHunterCharacter::InputJump);
	Tap(TEXT("Reload"), &ADinoHunterCharacter::InputReload);
	Tap(TEXT("Inspect"), &ADinoHunterCharacter::InputInspect);
	Tap(TEXT("Use"), &ADinoHunterCharacter::InputUse);
	Tap(TEXT("Torch"), &ADinoHunterCharacter::InputTorch);
	auto Panel = [&](const TCHAR* Name, void (UDinoDirector::*Fn)())
	{
		C->BindActionValueLambda(Actions[Name], ETriggerEvent::Started, [this, Fn](const FInputActionValue&) { if (UDinoDirector* D = GetWorld()->GetSubsystem<UDinoDirector>()) (D->*Fn)(); });
	};
	Panel(TEXT("Menu"), &UDinoDirector::KeyMenu);
	Panel(TEXT("Journal"), &UDinoDirector::KeyJournal);
	Panel(TEXT("Hints"), &UDinoDirector::KeyHints);
}

void ADinoPlayerController::BeginPlay()
{
	Super::BeginPlay();
	MakeInput();
	if (UEnhancedInputLocalPlayerSubsystem* S = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer())) S->AddMappingContext(Context, 0);
	FString Script;
	if (FParse::Value(FCommandLine::Get(), TEXT("-Keys="), Script, false)) ReadKeyScript(Script);
}

void ADinoPlayerController::SetPanelMode(bool bPanel, TSharedPtr<SWidget> Focus)
{
	bPanelMode = bPanel;
	if (bPanel)
	{
		if (ADinoHunterCharacter* H = Hunter())
		{
			H->InputMove(FVector2D::ZeroVector);
			H->InputShift(false);
			H->InputAim(false);
			H->InputFire(false);
			H->InputBinoculars(false);
		}
		FInputModeUIOnly M;
		M.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		if (Focus) M.SetWidgetToFocus(Focus);
		SetInputMode(M);
		FlushPressedKeys();
	}
	else SetInputMode(FInputModeGameOnly());
	SetShowMouseCursor(bPanel);
}

void ADinoPlayerController::ReadKeyScript(const FString& Script)
{
	TArray<FString> Parts;
	Script.ParseIntoArray(Parts, TEXT(";"));
	for (const FString& P : Parts)
	{
		TArray<FString> F;
		P.ParseIntoArray(F, TEXT(":"));
		if (F.Num() < 3) continue;
		FKeyStep S;
		S.T = FCString::Atof(*F[0]);
		S.Key = FKey(*F[1]);
		S.Kind = F[2].Equals(TEXT("down")) ? 0 : F[2].Equals(TEXT("up")) ? 1 : 2;
		S.Value = FCString::Atof(*F[2]);
		S.bDone = false;
		if (!S.Key.IsValid()) { UE_LOG(LogDino, Error, TEXT("-Keys: unknown key %s"), *F[1]); continue; }
		KeySteps.Add(S);
	}
}

void ADinoPlayerController::PlayerTick(float Dt)
{
	if (KeySteps.Num())
	{
		const UDinoDirector* D = GetWorld()->GetSubsystem<UDinoDirector>();
		const float T = D ? D->SceneTime() : -1.f;
		for (FKeyStep& S : KeySteps)
		{
			if (S.bDone || T < 0.f || T < S.T) continue;
			S.bDone = true;
			const uint64 Stamp = FPlatformTime::Cycles64();
			UE_LOG(LogDino, Display, TEXT("key %.2f %s %s"), T, *S.Key.ToString(), S.Kind == 0 ? TEXT("down") : S.Kind == 1 ? TEXT("up") : *FString::SanitizeFloat(S.Value));
			if (bPanelMode) continue;
			if (S.Kind < 2) InputKey(FInputKeyEventArgs(nullptr, FInputDeviceId::CreateFromInternalId(0), S.Key, S.Kind == 0 ? IE_Pressed : IE_Released, Stamp));
			else InputKey(FInputKeyEventArgs(nullptr, FInputDeviceId::CreateFromInternalId(0), S.Key, S.Value, Dt, 1, Stamp));
		}
	}
	Super::PlayerTick(Dt);
}
