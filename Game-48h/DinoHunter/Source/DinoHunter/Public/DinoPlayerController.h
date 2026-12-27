// Keyboard and mouse. Enhanced Input assets are built in code; every key ends in an Input* call of the hunter.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "DinoPlayerController.generated.h"

class UInputAction;
class UInputMappingContext;
class ADinoHunterCharacter;

UCLASS()
class DINOHUNTER_API ADinoPlayerController : public APlayerController
{
	GENERATED_BODY()
public:
	ADinoPlayerController();
	virtual void BeginPlay() override;
	virtual void SetupInputComponent() override;
	virtual void PlayerTick(float DeltaTime) override;

	/** Panels take the mouse and the keys; the game gets them back afterwards. */
	void SetPanelMode(bool bPanel, TSharedPtr<class SWidget> Focus = nullptr);
	/** Scripted key presses through the real input path: "-Keys=1.0:W:down;3:W:up;2:MouseX:40". Proves the bindings without a person. */
	void ReadKeyScript(const FString& Script);

private:
	ADinoHunterCharacter* Hunter() const;
	UInputAction* MakeAction(const TCHAR* Name, int32 ValueType);
	void MakeInput();

	UPROPERTY(Transient) TObjectPtr<UInputMappingContext> Context;
	UPROPERTY(Transient) TMap<FName, TObjectPtr<UInputAction>> Actions;
	struct FKeyStep { float T; FKey Key; int32 Kind; float Value; bool bDone; };
	TArray<FKeyStep> KeySteps;
	bool bPanelMode = false;
};
